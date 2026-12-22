"""One build plan → one patched copy → one receipt.

Every patch the studio can make today is a byte-level edit of a COPY of the user's disc image:
the throw curve tables, the executable caves (Catching/Interception sliders, acceleration ramp,
franchise draft AI), the DE→EDGE strings, the ESPN scorebug bar with its textures, commentary
line swaps.  Until now each lived behind its own panel and its own copy step.  ``build`` applies a
whole :class:`BuildPlan` to one copy in a fixed order, streams progress, and returns a receipt
that the mod-pack exporter can store as the pack's recipe.

The modules that are still being written by other work streams (EDGE rename, commentary swap)
are imported lazily and reported as "unavailable" when absent, so this file never breaks the
studio while they land.
"""

from __future__ import annotations

import copy
import importlib
import json
import os
import struct

from mod_editor.core import platform_compat
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from . import nfl2k5_throw_tuning as tt
from . import nfl2k5_official_marks as official
from . import build_steps

ProgressSink = Callable[[str, int, int], None]
# b791-h3: every step says its name. ``_step`` marks the next step of ``_build`` (an error from it reads "During <step>:
# ..."), ``_core_step`` does the same for a late-owner helper, ``_optional`` wraps a visual step that is left out (with
# its bytes restored exactly and a note) instead of stopping the build. Labels: build_steps.STEP_LABELS.
_step = build_steps.begin
_core_step = build_steps.scoped
_optional = build_steps.optional
#: The receipt step names ``_build`` wraps with ``_optional(receipt, target, progress, "<name>")``: when one fails,
#: Build restores what it wrote, names it in the summary and keeps going (the project doctor reads this to call such
#: a failure a note, not a stop). test_b791_h3_build_steps checks it against the call sites, both ways.
OPTIONAL_STEPS = frozenset({
    # uniforms, kits and their menu pictures
    "era_kits", "unc_bowl_uniforms", "nyg_shoulder_numbers", "kit_fixes_2026", "kit_fixes_2026_alts",
    "kit_fixes_2026_uf3", "kit_fixes_2026_sea1", "kit_fixes_2026_ov1", "glyph_fixes_2026", "menu_icon_uf3",
    "menu_helmet_w2026", "menu_chiefs_2026", "pants_hem_2026", "kit_fixes_2026_ku1", "kit_fixes_2026_sw1",
    "kit_fixes_2026_names", "sideline_2026", "moment_kits", "nameplate_fixes_2026", "team_sleeves",
    "kit_fixes_2026_b81", "kit_fixes_2026_b81u", "glyph_fixes_2026_b81u", "sideline_2026_b81u", "relief_2026_b81u",
    "relief_2026_classic", "kit_fixes_2026_b81s",
    "classic_crowd",       # b81-seamen: the Seamen's own crowd (people in the stands)
    # stadiums, fields and their colour
    "modern_color_bundles", "modern_arrowhead", "modern_metlife", "modern_venues_2026", "modern_metlife_model",
    "modern_sofi", "modern_highmark", "modern_att", "modern_levis", "modern_allegiant", "modern_mercedes_benz",
    "modern_usbank", "modern_lucas_oil", "modern_state_farm", "modern_hard_rock", "modern_gillette",
    "modern_lambeau", "modern_everbank", "modern_board_kit", "modern_practice_field", "stadium_shadows",
    "modern_surfaces", "missing_midfield",
    # broadcast art, people on the field, late visual passes
    "espn_marks_2026", "espn_wipes_boards_2026", "kick_meter_2026", "modern_goalposts", "modern_coaches",
    "modern_fans", "modern_officials", "modern_helmets", "menu_icon_orientation", "espn25_fields", "era_ball",
    "broadcast_greens", "super_bowl_hosts", "super_bowl_booth", "stadium_welcome", "stale_speech",
    # b82: the Majestic 13 venue (stadium row 48, nine new bundles, its menu picture, the clubs' end zones, six
    # same-length executable sites)
    "majestic13",
    # b81 sportscenter: SportsCenter news (executable) and its playoff-picture lines (director)
    "sportscenter_news", "sportscenter_lines",
    # b81 W1: compensatory draft picks (128 MB scale-out)
    "compensatory_picks",
    "player_faces_b81",
})
ROOT = Path(__file__).resolve().parents[2]
PACK0_SIZE = 193_710_080   # vc_53450030/0 (retail); the schedule template lives in its ROST resource


def softdrink_book_paths(teams: Iterable[str]) -> list[Path]:
    """Bundled modern pairs in retail team order, offenses before defenses.

    Keys are the game's abbreviations (ARZ, OAK, SD, STL). Duplicates
    are ignored; unknown keys are refused rather than silently omitted.
    """
    from .nfl2k5_playbook_pack import TEAM_BOOKS

    selected = set()
    for team in teams:
        if not isinstance(team, str) or team not in TEAM_BOOKS:
            raise ValueError(f"Unknown SOFTDRINK team key: {team!r}")
        selected.add(team)
    ordered = [team for team in TEAM_BOOKS if team in selected]
    folder = ROOT / "data" / "playbooks"
    return [folder / f"softdrink_{'giants' if team == 'NYG' else team.lower()}_modern.2k5book"
            for team in ordered] + [folder / f"softdrink_{team.lower()}_defense.2k5book"
                                    for team in ordered]


def plan_playbook_packs(
    paths: Iterable[Path | str],
) -> tuple[list[Path], list[Path], list[Path], list[Path]]:
    """Partition packs and refuse offensive overlaps before any build writes.

    Returns complete offenses, options, defenses, then community offenses.
    """
    # Defense v2 recipes require native personnel fingerprints before the pool recode.
    # Keep offense recipes in their original later position relative to other PLAY writers.
    defense_packs: list[Path] = []
    option_packs: list[Path] = []
    offense_packs: list[Path] = []
    complete_offense_packs: list[Path] = []
    if paths:
        packs = _core_module("nfl2k5_playbook_pack")
        if packs is None:
            raise RuntimeError("the playbook pack module is not available in this build")
        for path in dict.fromkeys(Path(p) for p in paths):
            pack = packs.load_pack(path)
            (complete_offense_packs if pack.schema == packs.OFFENSE_SCHEMA else
             option_packs if any(p.option_intent for p in pack.plays) else
             defense_packs if pack.schema == packs.DEFENSE_SCHEMA else offense_packs).append(path)

    for complete_path in complete_offense_packs:
        complete = packs.load_pack(complete_path)
        for other_path in (*complete_offense_packs, *option_packs, *offense_packs):
            if other_path == complete_path:
                continue
            other = packs.load_pack(other_path)
            overlap = set(complete.book.resolved_targets()) & set(other.book.resolved_targets())
            if overlap:
                raise ValueError("A complete offense owns every ordinary offensive play for "
                                 + ", ".join(sorted(overlap))
                                 + "; select one offensive pack for each of those teams")

    if option_packs and (offense_packs or complete_offense_packs):
        for option_path in option_packs:
            option = packs.load_pack(option_path)
            protected_plays = {p.replace_index for p in option.plays}
            protected_formations = {p.link_formation for p in option.plays}
            for other_path in (*complete_offense_packs, *offense_packs):
                other = packs.load_pack(other_path)
                if option.book.team == other.book.team and (
                        protected_plays & {p.replace_index for p in other.plays}
                        or protected_formations & {f.replace_index for f in other.formations}):
                    raise ValueError("Option and Modern Gun Core replacements overlap in " + option.book.team +
                                     "; select one stock seed or author a reviewed combined pack")

    return complete_offense_packs, option_packs, defense_packs, offense_packs


def _tools_module(name: str):
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    try:
        return importlib.import_module(name)
    except Exception:  # noqa: BLE001 - optional module not present yet
        return None


def _core_module(name: str):
    try:
        return importlib.import_module(f"mod_editor.core.{name}")
    except Exception:  # noqa: BLE001
        return None


def _scorebug_art_available() -> bool:
    module = _core_module("nfl2k5_scorebug_source_art")
    if module is None:
        return False
    try:
        return bool(module.available())
    except Exception:  # noqa: BLE001
        return False


UNIFORM_CHOICE_MODES = ("", "rule", "choice")


#: b780-int: the first-pass writer's own requests (``tt.write_copy`` keyword arguments that ask it for work). Every other
#: key of the kwargs ``_build`` passes it is listed in ``_FIRST_PASS_PLUMBING``; test_b780_int_first_pass checks that
#: the two lists together are exactly the keys ``_build`` passes, so a new first-pass option cannot be missed here.
_FIRST_PASS_FLAGS = (
    "catch_slider", "accel_ramp", "forward_pass_ruling", "draft_ai", "edge_rename", "returner_fix", "progression",
    "franchise_economy", "scheme_labels", "camera", "kick_rules", "kick_power", "widescreen", "overtime", "team_column",
    "seven_on_seven", "position_row", "probowl_order", "elbow_options", "the1wam_lineman_rating", "xemu_display_list_fix",
    "resource_load_guard", "loader_wakeup_fix", "rb_rename", "trophy_room", "name_keyboard", "flatter_deep_ball",
    "chop_block_toggle", "penalties", "uniform_choice", "kick_laces", "punter_holder", "franchise_practice",
    "practice_squad", "depth_locks", "season_cap", "music_unlock", "music_userlist", "prospect_names", "player_star",
    "modern_naming", "crib_reclaim", "dynamic_kickoff",
)
_FIRST_PASS_PLUMBING = ("overwrite", "progress", "_defer_image_resources", "dynamic_kickoff_settings", "music_policy",
                        "settings")


def _first_pass_requested(kwargs: Mapping[str, Any]) -> bool:
    """True when the first-pass writer has something of its own to write (the throw curves, a non-retail music policy
    or one of ``_FIRST_PASS_FLAGS``); False for a plan whose executable work is all in-place or late owners."""
    return (kwargs.get("settings") is not None or kwargs.get("music_policy", "retail") != "retail"
            or any(kwargs.get(name) for name in _FIRST_PASS_FLAGS))


def uniform_choice_mode(value: object) -> str:
    """``BuildPlan.uniform_choice`` normalised: a bare checkbox True means the in-game choice form."""

    if value is True:
        return "choice"
    if not value:
        return ""
    mode = str(value)
    if mode not in UNIFORM_CHOICE_MODES:
        raise ValueError(f"uniform_choice must be one of {UNIFORM_CHOICE_MODES}, not {value!r}")
    return mode


@dataclass
class CommentarySwap:
    stream: str            # bank/stream id as the commentary tool names it
    wav: str               # path to the replacement WAV


# b81 scoring2 (simulated scoring revision 2): the simulated breakaway stop, yards to goal, 48 (was 68 since the combined
# calibration 2026-11-21, scoring's 72 before); a recipe names it only when it differs from this.
SIM_BREAKAWAY_STOP_DEFAULT = 48


@dataclass
class BuildPlan:
    source: str
    target: str
    overwrite: bool = False
    # gameplay
    throw: bool = False
    max_deep_yards: float = 55.0
    arc: float = 0.0
    realistic_flight: bool = False
    arc_by_distance: bool = False   # retail through 40 yd, realistic deep flight with extra touch
    catch_slider: bool = False
    accel_ramp: bool = False
    draft_ai: bool = False
    returner_fix: bool = False
    progression: bool = False
    franchise_economy: bool = False  # DESIGN: requires the matching 1:4 contract fragment
    scheme_labels: bool = False   # depth-chart slot labels by scheme: 4-3 SAM/MIKE/WILL, 3-4 EDGE/MIKE/WILL/NT
    camera: bool = False          # Standard default, Far and Broadcast session choices; experimental
    kick_rules: bool = False      # kickoff 35 / touchback 35 (2026) / PAT 15, FG ceiling ~70 yd for elite legs
    kick_power: bool = False      # FG ceiling ~70 yd for elite legs ONLY (retail kick spots) - the BASIC preset's kicking fix
    # dynamic-kickoff alignment (2024+ rule, PHASE 1 = data only): coverage on the receiving 40, return
    # setup zone 35-30 with two returners deep, 5-yd kicker run-up; rewrites the Kickoff / Kick Return
    # formations of the 36 kicking playbooks; needs a disc image; opt-in until witnessed
    kickoff_alignment: bool = False
    # the full 2024/2025 dynamic kickoff (executable, EXPERIMENTAL, unwitnessed): coverage and setup blockers hold until the
    # ball touches the ground or a player, first contact is latched, landing zone then end zone = the 20, direct touchback =
    # touchback_yard (35, or 30 for 2024), short / out = the 40, the CPU kicker aims for the landing zone and the CPU returner
    # takes the touchback with the given probabilities; implies kick_rules + kickoff_alignment (and never kick_power)
    xbe_space: bool = False  # opt-in witness disc only, experimental and unwitnessed
    kickoff_relocated: bool = False
    momentum: int = 0  # experimental and unwitnessed; 0 is Retail
    momentum_contact: bool = False
    momentum_collisions: bool = False
    momentum_collision_level: int = 0
    read_option_runtime: bool = False
    franchise_2026_rules: bool = False
    senior_bowl: bool = False
    senior_bowl_settings: dict[str, object] = field(default_factory=lambda: {
        "scheme": "retail", "away": {"bank": 50, "side": "A", "era": 0},
        "home": {"bank": 51, "side": "H", "era": 0}})
    senior_bowl_seed: int = 1
    guardian_overlay: bool = False
    guardian_everyone_practice: bool = True
    guardian_players: list[dict] | None = None
    my_career: bool = False
    my_career_setup: str | None = None
    franchise_autosave: bool = False
    trim_intro_videos: bool = False  # output-only boot movie cut; off in every preset
    # b76-i1: path of a Sofdec movie made by tools/nfl2k5_intro_encode.py that replaces the boot
    # intro (outer 4296); "" = off.  Output-only, in no preset, EXPERIMENTAL / UNWITNESSED.
    custom_intro: str = ""
    crib_reclaim: bool = False
    screen_hooks: bool = False
    coverage_trail: bool = False
    coverage_hitch_brake: bool = False   # b780 cv1: man-coverage spin brake inside coverage_trail's reservation (needs coverage_trail); on wherever the presets turn coverage_trail on
    weekly_prep: bool = False             # Weekly Preparation: safeties in DB drills; owner for the two suboptions; experimental, off in every preset
    weekly_prep_cpu: bool = False         # CPU teams run weekly prep before their games (needs weekly_prep)
    weekly_prep_remember: bool = False    # keep and reapply the human plan (needs weekly_prep)
    deep_zone_facing: bool = False        # deep-zone corners keep facing the QB on a slower drop; experimental, off in every preset
    deep_zone_bail: bool = False          # three-deep press start with a directional bail (ends at seven yards alone); experimental, off in every preset
    deep_zone_bail_calls: tuple = ()      # staged press-bail authoring calls (asset selector + formation/front/coverage indices); staging is not wired yet, must stay empty
    coach_ai: bool = False  # bare plans stay neutral; the SOFTDRINK release preset enables this
    playbook_pair: bool = False           # separate offensive and defensive playbooks (pregame Options rows); composes with read option / QB spy since beta 66 (paired-root contract); experimental, off in every preset
    cpu_money_downs: str = "retail"      # CPU fourth downs, two-point tries and overtime: retail / modern / aggressive / modern2; experimental; Basic is retail, Advanced and Experimental use modern2 (b77 p9)
    coin_defer: bool = False
    decided_clock: bool = False
    decided_clock_margin: int = 17
    decided_clock_seconds: int = 60
    cpu_scrambles: str = "retail"
    historic_teams_quick_game: bool = False  # b76-h1: Quick Game Team Select steps on into the 75 historic teams; experimental
    classic_teams: bool = False  # b775-ct1: with historic teams in Quick Game, the list runs on into every Anniversary team-season and 25 classic teams; experimental
    # b81-seamen (the owner 11/25: "fans also wearing dolphins gear"): the classic Seamen's own crowd. Fourteen files drawn
    # from the user's own Dolphins crowd files (teal and black, no Dolphins marks) and a redirect in one fixed allocator
    # page (nfl2k5_classic_crowd) that loads them for the Seamen. Needs the classic teams. EXPERIMENTAL / UNWITNESSED.
    classic_crowd: bool = False
    kickoff_return_blocking: bool = False  # b76-vb3 E1: return blockers claim distinct men after the catch (Noah's feel test)
    espn25_era_rules: bool = False  # e2: season-specific live rules for each moment
    historic_stock_books: bool = False  # e2: isolated retail bank and per-side resolver
    espn25_named_previews: bool = False  # named previews, period field aliases and historic venue profile
    # b773-sb2, sb3: the Super Bowl logos folder (super_bowl/<NUMERALS>.png, brands/<name>.png, teams/<CODE>.png).
    # "" uses the bundled real logos (data/nfl2k5_super_bowl_logos, Noah 2026-10-28); a non-empty folder is used
    # instead and overrides file by file. Empty in every preset (the bundled set is the default).
    super_bowl_user_art: str = ""
    espn25_more_moments: bool = False  # Anniversary collection with its own team-seasons; experimental, needs an image
    # b76-k1: 128 MB memory on stock xemu (K128, R1's late form: a 226-byte startup patch that teaches xemu's
    # Xbox kernel to manage 128 MB after the game built its arena; asleep at 64 MB and on any other kernel; needs
    # xemu System memory 128 MB) and, with it, the roster block in the game's >64 MB extra heap. Experimental.
    k128_memory: bool = False
    k128_roster_heap: bool = False
    k128_early: bool = False              # b76-k1: the early form (pages at the entry: the graphics memory grows by 14.9 MB)
    # b77-f4: letter grades in Franchise (Noah's 2K scale: 95+ A+ ... 0-49 F-) for the player overall and the team
    # offense / defense / overall; display only, lists still sort on the number, attributes stay numbers.
    # An allocator owner (late, after K128). Off in Basic (2004 numbers), on in Modern and Experimental.
    letter_grades: bool = False
    # Modern displayed unit ratings; native simulation and AI formulas stay intact.
    team_ratings: bool = False
    # b77-f5: Player Card honors page: the bumpers (Black/White) and triggers flip a Franchise Player Card to the award
    # history (MVP, OPOY, DPOY, ROY, Super Bowls, SB MVP, Pro Bowls, All-Pro, rushing titles, with years); the game adds
    # each season's winners itself. An allocator owner (late, after the letter grades). Off in Basic.
    honors_page: bool = False
    # ui1 (Noah 10/17 test menu): with MyCareer, its Apartment becomes Career Home (five sections and Quit, a live
    # MyPlayer panel in club colours; the old Apartment stays as "Classic Apartment"). On by default for the test disc;
    # off keeps the Apartment exactly as before. It takes the extra section slot, so not with a jukebox music library.
    my_career_home: bool = True
    # b77-f5: real award history for the players on the roster: "" = none, "builtin" = data/nfl2k5_honors_2026.json
    # (the 2026 rosters; every honor cited), or a path to an edited honors JSON or CSV. Disc images only; written into the
    # career-stat history after the career and TEAM history.
    honors_history: str = ""
    accelerated_clock: bool = False      # Madden-style accelerated clock; ADVANCED classification, off in every preset until witnessed
    accelerated_clock_minimum_seconds: int = 20   # minimum play clock after the huddle break: 25 / 20 / 15 / 10 / 5
    franchise_edit_player: bool = False   # Edit Player on Franchise Player Contracts (needs Position row + allocator); experimental, off in every preset
    reserves_16: bool = False
    created_teams_extra: int = 0
    defensive_try: bool = False
    zone_drop_cap: bool = False
    all_stadiums: bool = False
    music_shuffle: bool = False  # shared playlist shuffle (experimental, unwitnessed); the Music page's choices ride along
    music_shuffle_selection: dict | None = None  # MusicPanel.playlist_options() document, schema 1, or None = 66 core songs
    practice_squad_screen: bool = False  # native Coach's Desk Practice Squad screen (experimental, unwitnessed)
    abilities: bool = False  # player abilities rules v1 (experimental, unwitnessed)
    abilities_off_week: int | None = None  # zero-based regular-season row 0..17 with abilities off, or None
    abilities_lock_right_stick: bool = False   # opt-in restriction; base moves stay available by default
    abilities_lock_special_moves: bool = False # opt-in restriction; abilities normally add bonuses only
    abilities_lock_speedster: bool = True      # rules v2: Speed above 99 needs Speedster
    abilities_right_stick_stars_only: bool = False   # b77-g2: right-stick moves (the stick flicks and the click hurdle) only for players with the roster star tag; CPU carriers follow the same rule
    abilities_charge_stars_only: bool = False   # b77-g2: the charge-up meter of live ball carriers needs the star's charge-up access (non-carriers keep retail charge)
    abilities_star_access: tuple[str, ...] = ("flicks_charge", "stick_charge", "full", "full")  # b77-g2: access level of a starred player with no ability tier / Star / Superstar / X-Factor tier
    abilities_button_moves_stars_only: bool = False  # b77-g2: spin, truck, stiff-arm and button jukes only for starred players (a separate switch, off everywhere)
    qb_spy: bool = False  # zone, man and rush QB spy runtime (experimental, unwitnessed)
    calendar_engine: bool = False  # the complete 128-season calendar (implementation half of the 128-season option)
    coverage_slider: bool = False
    scramble_tuning: bool = False
    flatter_deep_ball: bool = False
    chop_block_toggle: bool = False
    dynamic_kickoff: bool = False
    # b81 sim kickoff (11/29): the CPU aim and touchback choice are nflverse 2025's decision rates (72/65; they were 90/90,
    # which returned 57 of 64 kickoffs in a played witness: nfl2k5_dynamic_kickoff.CPU_LANDING_PROBABILITY and its note)
    dynamic_kickoff_settings: dict[str, object] = field(default_factory=lambda: {
        "touchback_yard": 35, "cpu_landing_probability": 72, "cpu_target_yards": (5, 15), "cpu_touchback_probability": 65})
    # one EDGE / one LB / one interior pool across 4-3 and 3-4 (XBE pools + playbook recode + ROST
    # reclassification; needs a disc image; implies scheme_labels)
    position_pools: bool = False
    # compatibility: keep the empty Outside Linebackers filter row for existing or custom saves
    position_pools_keep_olb: bool = False
    # Thirteen SPECIAL rows, with eleven on offense/defense and unit * 11 + slot indexing.
    # Experimental/unwitnessed; needs one-pool positions and X / Z / SLWR playbook roles.
    depth_chart_rows: bool = False
    # 2026 season: real 2026 schedule template in pack 0 (17 games, 18 weeks, one bye; the real 3-game
    # preseason after it) + year/calendar/season-length/14-team-playoffs/preseason executable patches
    # (draft/CAP birth years, CAP limits and the DOB line follow the year); needs a disc image
    season_cap: bool = False  # combined 128-season franchise option; experimental/unwitnessed
    season_2026: bool = False
    team_names_2026: bool = False
    # b81 stream-redskins W4 (Noah 12/3): leave Washington's retail Redskins name, colours, art, stadium and booth
    # routing as they are while the other clubs still take the 2026 conversion. Off = today's Commanders build.
    keep_washington_redskins: bool = False
    modern_naming: bool = False
    # hor+ 16:9: the 3D view widens, HUD/menus/scorebug stay 4:3-proportioned; needs xemu [display.ui]
    # aspect_ratio = '16x9'. Experimental preset only; unwitnessed in game.
    widescreen: bool = False
    overtime: bool = False        # 2025+ NFL overtime: both teams possess, 10-min regular season w/ ties, playoffs to a winner
    # TEAM column on the franchise Player Card's season-by-season stats (which team each season was played for;
    # a UI fix, no gameplay change; past seasons of an older franchise save read "--" until their next rollover).
    # b780 b2: on the original 2004 roster this ONE option also writes the roster's past seasons (the shipped real team
    # history below, applied for you when ``team_history`` is empty); the 2026 SOFTDRINK roster carries its own history.
    team_column: bool = False
    # 7-on-7 practice: a fifth Practice Type (Practice -> Scrimmage -> Practice Type -> 7-On-7) that plays as
    # Full Scrimmage with the practice book loaded for both teams, plus the 7-on-7 sets/plays written into
    # PRACTICE-pb.iff (linemen parked at the sideline, a 4-second timer rusher); needs a disc image; unwitnessed
    seven_on_seven: bool = False  # held until repaired; old opt-ins are ignored while the release gate is off
    # real team history for the roster's past seasons on the Player Card: "retail" = the shipped nflverse CSV
    # (data/nfl2k5_retail_team_history.csv), a path = a user CSV, "" = off; disc images only; shows in franchises
    # CREATED from the copy; costs one pool dword per season row (the game folds the oldest seasons a bit earlier).
    # Seasons the CSV does not cover are filled with the player's own 2004 club (receipt: "seasons_inferred"), so
    # 5,746 of the 5,838 rows the card can show name a team; only the 2004 free agents still read "--".
    # b780 b2: "" with ``team_column`` on is NOT off any more: the built-in data is applied to an original roster
    # anyway (a TEAM column whose past seasons all read "--" was SharkMagick's "Team Card still empty"); a path here
    # only swaps in your own CSV.  The history always maps against the roster's own 2004 epoch (see RETAIL_ROSTER_EPOCH).
    team_history: str = ""
    # real per-season career counters for the roster's past seasons (passing / rushing / receiving / defence /
    # kicking) from a user CSV (schema in docs/mod_editor/career_stats.md; export the roster's own counters first
    # with tools/nfl2k5_career_stats.py to get the identity pins); "" = off; disc images only; runs right after
    # the team history because both rebuild the stat pool; refuses to overrun the pool or invent counters
    career_stats: str = ""
    # Position row on the first page of Edit Player (roster mode and Franchise); the descriptor exists for
    # Create Player, the Edit Player lists just never listed it. Depth Chart -> Auto after a change.
    position_row: bool = False
    # Pro Bowl Votes tabs in football order, K and P last (one pointer list; nothing else reads it)
    probowl_order: bool = False
    # the game's own Edit Player cycles all sixteen elbow pads, not the first ten (four .text spans,
    # eight bytes: the two cycle caps and the two backward wraps). Unwitnessed in game.
    elbow_options: bool = False
    # the1wam's lineman rating adjustment: while the game computes a C/G/T overall, 326 lb and up
    # counts as 294 lb and 325 lb and down as 317 lb (one retargeted call plus a 47-byte cave).
    # The stored weight and every gameplay reader of it are untouched. Unwitnessed in game.
    the1wam_lineman_rating: bool = False
    # b76-z2 xemu display-list stability fix: the frame display list's release callback (a NOP 7
    # software method) is raised from the D3D ring right after the list returns, not from the end
    # of the list, so xemu's pusher never waits inside a buffer the game is already rewriting
    # (the pregame-intro "Reserved pb command" abort, retail included). Same GPU methods in the
    # same order; two pinned .text spans, 94 changed bytes with the section digest, no growth.
    xemu_display_list_fix: bool = False
    resource_load_guard: bool = False
    loader_wakeup_fix: bool = False
    # b777-rb2: Halfback/HB display text reads Running Back/RB (in-place UTF-16 strings, no codes or caves).
    rb_rename: bool = False
    # b778-pg2: "The Crib" reads "Trophy Room" (in-place UTF-16 strings, no codes or caves).
    trophy_room: bool = False
    # b77-k1: First/Last Name keyboards also accept space, period, apostrophe and hyphen (data only, no code).
    name_keyboard: bool = False
    # penalties at NFL rates + a working Chop Block toggle: "" = off, "nfl" = the ESTIMATED first-cut profile
    # (seven .rdata slider->factor curve tables re-knotted in place, incidental face mask 5 -> 15 yd, the dead
    # Chop Block toggle wired through a 10-byte stub); room for a user .json profile path later; unwitnessed
    penalties: str = ""
    # home/away jerseys at any stadium: "rule" = home always dark, visitor always white (no Cowboys exception);
    # "choice" = the retail default plus a per-side colour flip on the same up/down that picks the era on
    # Controller Assign / Team Select (past the last era: flip and restart); "" = retail. Unwitnessed.
    uniform_choice: str = ""
    # b778-sl1 (Noah 10/22: "Team colored sleeves would be sick"): the black undershirt sleeve
    # style is rebound to each side's own uniform package and recoloured per kit. Data-only XBE
    # table flip plus package palettes; needs a disc image; on in every SOFTDRINK preset.
    team_sleeves: bool = False
    helmet_finish: str = "glossy"  # ADVANCED (beta 66, maumau78): "matte" zeroes both helmet LODs' shell reflection weight; off in every preset
    # laces to the posts on FG/PAT holds: one 6-byte hook on the held-ball join point + a 143-byte cave in a
    # dead routine that rolls the ball 180 degrees about its long axis on live Field Goal formation plays
    # (the game's own quaternion product; kickoff tee, punts and carries untouched). Opt-in until witnessed.
    kick_laces: bool = False
    punter_holder: bool = False
    # Free Practice inside Franchise: a Practice row on the Coach's Desk (the freed hook-list slot at
    # 0x521eec) opening a cloned Scrimmage Settings screen whose enter stub puts the team you coach on
    # BOTH sides at Practice Type = Full Scrimmage, and whose START pops once so a rep returns to the
    # Coach's Desk. UI addition, no gameplay effect; ~350-byte cave, no retail instruction changed.
    franchise_practice: bool = False
    # practice squads: 53 active + up to 12 team-owned reserves (the CPU's 65 -> 53 season cut keeps them; zero cap cost;
    # they survive saves, imports and the rollover; no in-game reserve screen yet); EXPERIMENTAL, unwitnessed
    practice_squad: bool = False
    # depth-chart locks: a player moved on the depth chart (T/G rank or side) or confirmed as KR/PR keeps that spot
    # through the weekly auto-depth (per-player lock bits in the record); EXPERIMENTAL, unwitnessed
    depth_locks: bool = False
    # modern draft-prospect names: "" = off, "modern" = the shipped nflverse list (data/nfl2k5_modern_names.csv),
    # a path = a user CSV (first,last; 485 rows). Rewrites the generated-player name pool in pack 0's roster
    # template (433 recorded surnames keep their index and call-out, 52 + every first name go modern) and
    # hooks the generator so replacement surnames are announced by number; disc images only; new franchises
    prospect_names: str = ""
    # the retail controller star (``icon_controller_star``) under the players named in ``player_tags``:
    # an 80-byte in-place rewrite of the retail predicate FUN_00075d40 that keeps its answer and ORs in
    # "this player's roster record has byte +0x53 bit 0 set", clamped to the game's 9-entry star list.
    # Off in BASIC, on in ADVANCED/EXPERIMENTAL: with no tags it draws nothing.  Unwitnessed.
    player_star: bool = False
    # who gets one: primary-roster indices (17) or "last,first,birth_date" keys ("Vick,Michael,1980-06-28"),
    # written into the ROST resource; disc images only, and the tag reaches franchises CREATED from the copy
    player_tags: list[str] = field(default_factory=list)
    # ★ Rosters edits: "" = off, otherwise the path of a roster-edits JSON document
    # (``2k5_mod_studio_roster_edits/v1``, written by the ★ Rosters page).  Applied to the ROST
    # resource of the copy LAST, after every other roster pass: it writes named record fields
    # (ratings, appearance, equipment, contract, position, depth, names through the shared pool)
    # and leaves +0x2C, the season-stat pool, the generated-name pool and the +0x53 star bit alone,
    # so all four of their digest gates stay intact.  Disc images only.
    roster_edits: str = ""
    # ESPN 25th Anniversary setup and shared historic roster edits: "" = off, otherwise the path of a
    # saved ``nfl2k5.espn25.plan.v1`` JSON plan written by Rosters > ESPN Anniversary.  A fixed-span
    # resource plan (SITU outer 22 + the shared historic ROSTs), no executable owner; it is applied
    # LAST on the disposable copy, after every relocation and roster pass, and resolved through the
    # copy's own XDVDFS/outer tables.  Never enabled by a preset.  EXPERIMENTAL / UNWITNESSED.
    espn25_plan: str = ""
    weather_plan: str = ""  # Saved nfl2k5.weather.edits.v1 JSON; EXPERIMENTAL, OFF
    weather_haze: bool = False  # Existing dry-weather coefficient; EXPERIMENTAL, OFF
    # b76-k2: a jersey 1 inside a two-digit number moves toward the other digit (the number binder rewritten in
    # place); EXPERIMENTAL / UNWITNESSED, off in every preset
    number_kerning: bool = False
    modern_color: bool = False  # Broadcast light rigs and grass re-grade; EXPERIMENTAL, OFF
    modern_color_settings: dict = field(default_factory=dict)  # Project recipe; {} means v2.1
    modern_arrowhead: bool = False  # Kansas City home packages toward the 2026 look; EXPERIMENTAL, OFF
    modern_metlife: bool = False  # Giants/Jets packages become MetLife Stadium; EXPERIMENTAL, OFF
    # b76-u4: folder of 2026 team venue art (<team>/venue/manifest.json, metlife_team_art/v1, plus _league marks)
    # written into every team's home stadium packages; "" = off. EXPERIMENTAL / UNWITNESSED, off in every preset
    modern_venues_2026: str = ""
    modern_metlife_model: bool = False  # b76-u5: MetLife Stadium as a new model (needs the skin); EXPERIMENTAL, OFF
    # b76-hm: modern helmets and facemasks (the Revolution helmet C with the modern Riddell details, 15 modern Riddell
    # masks in slots 12-26; the Standard shell and masks 0-11 stay retail for the classic scenarios). EXPERIMENTAL, OFF
    # in every preset
    modern_helmets: bool = False
    modern_sofi: bool = False  # b76-u6: SoFi Stadium for the Rams (s23) and Chargers (s24); EXPERIMENTAL, OFF
    modern_highmark: bool = False  # b76-st: the new Highmark Stadium for the Bills (s03); EXPERIMENTAL, OFF
    modern_att: bool = False  # b76-st2: AT&T Stadium for the Cowboys (s07); EXPERIMENTAL, OFF
    modern_levis: bool = False  # b76-st2: Levi's Stadium for the 49ers (s25); EXPERIMENTAL, OFF
    modern_allegiant: bool = False  # b76-st2: Allegiant Stadium for the Raiders (s20); EXPERIMENTAL, OFF
    modern_mercedes_benz: bool = False  # b76-st2: Mercedes-Benz Stadium for the Falcons (s01); EXPERIMENTAL, OFF
    modern_usbank: bool = False  # b76-st3: U.S. Bank Stadium for the Vikings (s15); EXPERIMENTAL, OFF
    modern_lucas_oil: bool = False  # b76-st3: Lucas Oil Stadium for the Colts (s11); EXPERIMENTAL, OFF
    modern_state_farm: bool = False  # b76-st3: State Farm Stadium for the Cardinals (s00); EXPERIMENTAL, OFF
    modern_hard_rock: bool = False  # b76-st4: Hard Rock Stadium for the Dolphins (s14); EXPERIMENTAL, OFF
    modern_gillette: bool = False  # b76-st4: Gillette Stadium for the Patriots (s16); EXPERIMENTAL, OFF
    modern_lambeau: bool = False  # b76-st4: Lambeau Field for the Packers (s10); EXPERIMENTAL, OFF
    modern_everbank: bool = False  # b76-st4: EverBank Stadium for the Jaguars (s12); EXPERIMENTAL, OFF
    #: b76-st4: its 2026 construction (on by default: the season as it stands; off: the 2025 stadium); only read
    #: when modern_everbank is on
    modern_everbank_construction: bool = True
    #: b76-st5: the modern stadium boards (the tier 2 board kit) on the retail stadiums the teams still play in
    #: (Superdome, NRG, Huntington Bank Field, Empower Field); EXPERIMENTAL, OFF
    modern_board_kit: bool = False
    # b76-pf: a modern outdoor NFL practice facility in the practice field every practice mode loads (s32); EXPERIMENTAL,
    # OFF in every preset
    modern_practice_field: bool = False
    # b76-pf P1: with the practice facility, the practicing team's logo at midfield (the field's midfield material named
    # teamlogo and the executable's field swap given an eighth pair, an allocator owner); EXPERIMENTAL, OFF in every
    # preset
    modern_practice_field_team_logo: bool = False
    # b76-tf: every home field gets its 2026 surface (modern synthetic turf or natural grass), repainted after every
    # stadium writer; the turf word stays retail. EXPERIMENTAL / UNWITNESSED, off in every preset
    modern_surfaces: bool = False
    # four standalone GAMEDATA marks (shield_espn, nfl_chiclet, espnLogo1, z_ESPN_bug) redrawn from the 2026
    # MNF broadcast stills and refit in their retail spans; EXPERIMENTAL / UNWITNESSED, off in every preset
    official_marks_pack: str = ""
    espn_marks_2026: bool = False
    # b76-p2: the replay transition, two wipes, the pause scoreboard, the helmet bumper monitor and the player card
    # shield repainted to the 2026 MNF package in their retail allocations; EXPERIMENTAL / UNWITNESSED, off in every preset
    espn_wipes_boards_2026: bool = False
    # b76-km: the kick meter, its aim arrow and the wind arrow redrawn in the 2026 ESPN bar's look (data only, three
    # gamedata.iff scenes refit in their retail spans); EXPERIMENTAL / UNWITNESSED, off in every preset
    kick_meter_2026: bool = False
    # b77-v1: the shared goalpost (every venue) with its uprights 35 ft above the crossbar (NFL since 2014): two
    # gamedata.iff scenes refit in their retail spans plus three in-place executable operands (the upright lines and
    # the ball/upright collision top); scoring unchanged. EXPERIMENTAL / UNWITNESSED, off in every preset
    modern_goalposts: bool = False
    # b77-co1: the 2026 head coaches: every club's coach model (cNN.iff chunk 0) refit in its retail span with his 2026
    # sideline look (club colours, 2026 chest logo, unbranded headset) and his face from his official headshot, plus
    # Dallas and Washington's Coach Matchup pictures (two free portrait slots and two coach-record photo ids).
    # EXPERIMENTAL / UNWITNESSED: on only in the experimental preset (the SOFTDRINK 2K28 recipe's preset)
    modern_coaches: bool = False
    # b775-hs1: hair styles: seven new hair models (long locs, short twists, long flowing hair, afro puff, braids, bun,
    # mullet) and nine hair textures ADDED to the player models next to the retail dreads, plus a late executable owner
    # that shows the one a player's roster hair style (record +0x0D, Studio field hair_style) asks for. Style 0 keeps
    # every player exactly as retail. EXPERIMENTAL / UNWITNESSED: on only in the experimental preset
    hair_styles: bool = False
    # b81 helmet-sides (owner 11/22, "Scope it for this release"): the 2026 Chargers wear their number on both sides of
    # the helmet. Hair styles' player-model growth carries helmet number set E (nfl2k5_hair_styles numbers.json); this
    # option installs the late owner that makes kit helmet-number route 5 bind set E (nfl2k5_helmet_side_numbers) and
    # gives the Chargers' home and road kits (24H0, 24A0) route 5. Needs Hair styles. EXPERIMENTAL / UNWITNESSED: on only
    # in the experimental preset.
    helmet_side_numbers: bool = False
    # b81 modern numbers (owner 11/25: "make sure new additions can use modern position numbers"): players who join a
    # club (draft, signings, trades) get today's NFL numbers and never a number a club-mate already wears (owner
    # nfl2k5_modern_numbers: one fixed page and the jersey routine's entry). None follows season_2026 (modern where the
    # 2026 season is applied); True or "modern" installs it; "retail" takes it out; False (the Build tab box left clear)
    # leaves the source as it is. EXPERIMENTAL / UNWITNESSED.
    modern_numbers: bool | str | None = None
    # b776-ai2: CPU AI, two late executable owners installed after every other executable writer.
    # nfl2k5_cpu_qb_reads: cpu_qb_zone_windows (the covered-window curve 0x50C51C: a defender who reaches the catch
    # point with or before the ball now closes the window) and cpu_qb_recheck (the CPU QB only weighs receivers he read
    # recently, stays on the one he picked and pulls the throw, at most twice a play, when that window closed).
    # nfl2k5_db_ball_play: db_ball_play (a defender reacting to the throw runs at full speed to the stored catch point).
    # EXPERIMENTAL / UNWITNESSED: off in every preset; a test recipe turns them on.
    cpu_qb_zone_windows: bool = False
    cpu_qb_recheck: bool = False
    # b779-gp1: cpu_qb_tiers (nfl2k5_cpu_qb_reads, data only, needs cpu_qb_zone_windows and turns it on): the CPU QB's pass
    # threshold follows his Pass Read Coverage the other way round from retail (elite readers wait for a clear window,
    # weak readers still throw at covered receivers). EXPERIMENTAL / UNWITNESSED: on in Advanced and Experimental.
    cpu_qb_tiers: bool = False
    # b780 a-passer: cpu_passer_iq (nfl2k5_cpu_passer_iq, a late executable owner): the CPU QB's short-throw penalty
    # (0x50C494) fades once he has been through his reads or two seconds after the snap, and drops at once under pocket
    # pressure, so an open back or tight end underneath becomes a target; a pump fake blocks his throw 0.6 s instead of
    # 1.5 s and comes 1 in 60 QB ticks under pressure instead of 1 in 20; every QB reads receivers faster (dwell curve
    # 0x50C548). Targets 15 yd or more from the QB and human play are unchanged. EXPERIMENTAL / UNWITNESSED: on in the
    # Advanced and Experimental presets, off in Basic.
    cpu_passer_iq: bool = False
    db_ball_play: bool = False
    # b780-cv3: nfl2k5_dive_window, a late executable owner in the ball-play decision 0x1F52C0 (before its 1-yard and
    # 3-yard tests): a CPU defender reacting to a throw leaps, dives or tries the catch (action 0x61) only for a ball he can
    # reach: not from more than 1.5 yd beside its path (retail 3 yd), and never at a ball the receiver catches first.
    # Works with or without db_ball_play.
    # EXPERIMENTAL / UNWITNESSED: off in every preset.
    db_dive_window: bool = False
    # b777-qb3: nfl2k5_qb_accuracy, a late executable owner hooked where the pass accuracy routine stores the miss
    # distance: a miss on a throw under 40 yd shrinks with the passer's Pass Accuracy and falls behind the receiver as
    # often as ahead (short drags/outs/slants/digs on the run were always overthrown and ignored the rating).
    # EXPERIMENTAL / UNWITNESSED: on only in the experimental preset (the SOFTDRINK 2K28 recipe's preset)
    qb_accuracy: bool = False
    # b780-c-release: quicker deep and rollout throws. Constants only, in place, no allocation (nfl2k5_quick_long_release):
    # the throw start sets the clip playback rate from the clip's type. The two very long bomb clips start at 2.0 (retail
    # 1.5), the rate cap of every throw on the run rises from 1.2 to 1.6, the restart rate goes 1.5 to 2.0 and a lob eases
    # down to 1.5 instead of 1.0. A pocket throw keeps its exact 1/3 s release; ratings, ball flight and catching are
    # untouched. Human and CPU passers share the routines. EXPERIMENTAL / UNWITNESSED: on in the Advanced and Experimental
    # presets (the SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps the retail rates.
    quick_long_release: bool = False
    # b776-pa2: play art routes at their real length: the play-art filter no longer cuts a chain's last route segment
    # (go, drag, flat, out, post/corner break) to 10 ft; it is drawn at its authored length, kept inside the play-call
    # panel. Only how the art is drawn changes. A late executable owner. EXPERIMENTAL / UNWITNESSED in game
    play_art_routes: bool = False
    # b777-ol1: run blocking: on running plays a defender sheds a block after a rating-based delay (Run Blocking of the
    # blocker against Run Coverage of the defender, 0.08-0.60 s instead of retail's 0.05 s for everyone), sheds far less
    # often once a controlled carrier's run has declared, and wins the first contact a little less often. Pass
    # protection keeps every retail byte. The last late executable owner (nfl2k5_run_blocking). EXPERIMENTAL: on in
    # the Advanced and Experimental presets (Noah 10/20: "my offensive line just does not block very well").
    run_blocking: bool = False
    # b778-pr1: pass protection: on pass plays a beaten blocker holds his rusher for a rating-based delay (Pass
    # Blocking of the blocker against Pass Rush of the defender, 0.08-0.60 s instead of retail's zero, which ends
    # the block on the first tick the heading test passes). Run blocking and every pass-roll byte are untouched.
    # A late executable owner (nfl2k5_pass_protection). EXPERIMENTAL: on in the Advanced and Experimental presets
    # (holtbolt 10/24: "pass rush incredibly easy ... even when you have great guards").
    pass_protection: bool = False
    # b779-st1: pass rush stats: pressures and QB hits for defenders, pressures / QB hits / sacks allowed for
    # offensive linemen (counted in played games, drawn from NFL rates in simulated games), saved as history
    # fields 106-110, plus Player Card columns (TGT for backs and receivers, PRS/QBH on the defensive sheet, a new
    # PA/HA/SA sheet for linemen). A late executable owner (nfl2k5_pass_rush_stats). EXPERIMENTAL: on in the
    # Advanced and Experimental presets (Noah 10/28: "if you could include pressures as a stat...").
    pass_rush_stats: bool = False
    # b780 p1-slide: protection calls: at the line, L / R in the offense's audible menu slide the whole pass protection
    # 3 yd to the left / right for the next snap (the same button again: the game's own read). Retail recomputes the
    # slide 0xC16BAC every tick (0x23BC40 -> 0x23B6E0) from the box count; the owner (nfl2k5_protection_calls, a late
    # allocator owner) replaces that value for the offense that made the call, on that play only. CPU offenses keep the
    # automatic read; L / R keep their audibles on the five-play menus. EXPERIMENTAL: on in the Experimental preset.
    protection_calls: bool = False
    # b780-mem1: the pregame intro skips itself when its director (DIR_INTRO) could not load, instead of looping on the
    # stadium flyover until A is pressed (nfl2k5_intro_autoskip, a late tail owner: the game's own A skip, only then).
    # On in every SOFTDRINK preset and the pack.
    intro_autoskip: bool = False
    # b778-fo1: modern sideline catches: no force-out credit. Retail rules a receiver carried out of bounds by a
    # defender (contact state) a catch without his feet down, the pre-2008 force-out rule; from the 2008 season a
    # receiver must get both feet down in bounds. A late executable owner (nfl2k5_force_out) hooks the credit read at
    # 0x15799B; Anniversary moments of seasons before 2008 keep the credit. EXPERIMENTAL: on in the Advanced and
    # Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps the 2004 rule.
    modern_force_out: bool = False
    # b81 I18: retail's offseason Front Office delegation overwrites [0xE60138] (Auto Sign) and [0xE6013C] (Auto Sign
    # and Cut / Free Agency) and never restores them. A small late owner (nfl2k5_front_office_delegation) wraps the
    # four branches and restores the user's setting after the stage advance. A retail bug fix, on in every preset.
    front_office_delegation: bool = False
    # b778-xs1: on-demand modules prototype: Career Home is not read at boot; the module loader (a late allocator
    # owner, nfl2k5_module_loader) reads its section with the kernel's XeLoadSection when a MyCareer screen opens.
    # EXPERIMENTAL and OFF in every preset until Noah's witnessed MyCareer session (docs/mod_editor/overlay_modules.md).
    module_loader: bool = False
    # b778-xs1: the Crib keeps only the Trophy Room side (Noah 10/22): the catalog popup and the Catalogs / Crib Items
    # shops are cut (nfl2k5_crib_trophy_room, three in-place edits). On in the SOFTDRINK presets.
    crib_trophy_room: bool = False
    # b778-pc3: retail inbox story 23 omits its single-row standings setup.
    inbox_standings: bool = False
    # b778-fa1: CPU clubs keep their stars. The retail stage-6 veteran cap cut (0x2BFAF0) releases 10+ year
    # veterans on cap savings alone (Noah's MyNFL3 lost Mahomes, Kittle and Stanley before the 2027 preseason). A late
    # executable owner (nfl2k5_star_retention) hooks its value call at 0x2BFB67 so a player rated over 85, or a QB
    # over 75, is never its target. EXPERIMENTAL: on in the Advanced and Experimental presets (the SOFTDRINK 2K28
    # recipe builds from Experimental); Basic keeps the retail rule.
    star_retention: bool = False
    # b81 team building (lane team-building, coordinator rulings of 2026-11-25): CPU clubs draft and sign to their
    # weakest starters (the shared team-need rule, tools/common/team_need.h). The owner nfl2k5_team_building retargets
    # two draft-AI branches into its own code (29 proven-unreferenced retail functions), so it needs the draft AI
    # and the franchise economy; without them it is left out with a note. A stock preset turns it on only where the
    # economy is on (none today); the SOFTDRINK 2K28 release recipe turns on both.
    team_building: bool = False
    # b778-pi1: Franchise practice: injured players sit out. Retail heals every match copy for practice (0x61540: keeps
    # injuries only in league games, modes 5..7), so a starter who is out for weeks lines up in the Coach's Desk
    # Practice. A late executable owner (nfl2k5_practice_injuries) hooks 0x61550 so practice (modes 0..2) with a
    # season or franchise loaded keeps the copies' injuries; the native lineup check then benches them, as on game day.
    # On in the Advanced and Experimental presets (the ones with the Coach's Desk Practice row).
    practice_injuries: bool = False
    # b778-ai5: CPU ball carriers stay in bounds and CPU quarterbacks slide only past the sticks (or when a defender
    # reaches them first). A late executable owner (nfl2k5_ball_carrier_ai) hooks the carrier's sideline filter at
    # 0x2E29E6 and the slide decision at 0x2E340E; human carriers and late-half clock urgency keep retail. EXPERIMENTAL:
    # on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental).
    cpu_ball_carriers: bool = False
    # b780 cv2-runner: CPU ball carriers read where defenders are going (cutbacks, less sideline drift). A late
    # executable owner (nfl2k5_runner_vision) hooks the carrier task's push call at 0x2E3072: CPU carriers on a calm
    # clock use an owner copy of the push routine 0x2E2260 (made from the source's own retail bytes) that takes each
    # defender's push side from their closest approach and its strength from his bearing now, and
    # nfl2k5_ball_carrier_ai installs its wider outward taper (from 9 yards). Needs
    # cpu_ball_carriers. Human carriers and urgent clocks keep retail. EXPERIMENTAL.
    cpu_runner_vision: bool = False
    # b778-kr1: kick and punt return coverage takes pursuit angles. The far chase task 0x2E8F20 steers at the
    # carrier's current position; a late executable owner (nfl2k5_return_coverage) replaces only that bearing call
    # (0x2E9148) with a bounded intercept point, gated on the game's play kind [0xE602BC] in {1 safety kick, 2 kickoff,
    # 6 punt} so scrimmage and field-goal pursuit is byte-for-byte retail. CPU defenders only; human defenders
    # keep the retail aim. On in the Advanced and Experimental presets (the SOFTDRINK recipe builds from Experimental).
    return_coverage: bool = False
    # b780-cv4: CPU defenders cannot slide to the ball for a pick. The retail catch alignment (0x1A8940) adds a share of
    # a planned correction of up to nearly a yard straight to a defender's position, outside his running speed (the
    # pick "warp"). A late executable owner (nfl2k5_catch_snap_limit) hooks the catch selector's success exit (0x1E7B02):
    # a CPU defender's forward-pass catch that would slide him more than half a yard is answered the way retail answers
    # "no aligned catch from here" (nothing slides, the AI tasks take their no-catch exit), and lowers the plan setup's
    # reach cap (0x1E5CCB) to half a yard so a plan that reaches the setup anyway cannot store a longer slide. Receivers,
    # human-controlled defenders, kicks and dive clips keep retail. EXPERIMENTAL and off in every preset until it has an
    # emulator witness.
    catch_snap_limit: bool = False
    # b780-cv5: speed separation on deep routes (Noah's X_Ray/Ju3tin/THE1WAM "speed barely matters" reports). A late
    # executable owner (nfl2k5_speed_threshold) hooks the speed mapper's epilogue (0x2381B1) and takes
    # strength x Speed gap / 10,000 off a slower CPU man defender's straight running speed once his faster receiver is
    # 8 to 12 yards past the line (gap capped at 25 points). Strength is a whole number 0..100; 0 installs nothing.
    # EXPERIMENTAL: 35 in the Experimental preset (the SOFTDRINK 2K28 recipe builds from it); Basic and Advanced keep 0.
    speed_threshold: int = 0
    # b780-cv7: receivers and backs block for a quarterback who carries the ball past the line. A late executable owner
    # (nfl2k5_scramble_blocking) hooks the AI tick 0x214FC0: once a QB holder is half a yard past the line on a play with
    # no forward pass, his CPU tight ends, receivers and backs who are not blocking get the game's drive block (the way
    # 0x23A010 converts a blocker mid-play), one blocker per man. Human and CPU quarterbacks alike. EXPERIMENTAL: off in
    # every preset until Noah plays it (a feel test).
    scramble_blocking: bool = False

    # b778-st2: rookie stars and stars earned or lost over a career. The draft-class generator's 3..5 best prospects
    # (the draft-AI key) and 1..2 later-round gems (a top development archetype) get the Star tier; every offseason,
    # before the Preseason aging, players gain a star for a top-tier overall/production season or lose it after a down
    # year (an 85..89 hysteresis band and pg1's veteran-QB rule keep the league total near today's). Right-stick moves
    # stay star-only. A late executable owner (nfl2k5_star_career). EXPERIMENTAL: on in the Advanced and Experimental
    # presets (the SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps retail draft classes and tags.
    star_career: bool = False
    # b778-rh1: rookie faces: a bank of new fictional draft headshots for generated prospects, chosen by the prospect's
    # skin tone (from his position and name odds), build (his weight) and never a face an active player wears; his
    # skin, generic head and Dreads bit follow the face. New Portrai2.iff / portrai2.cdf outers (every existing portrait
    # plus the bank) and the class generator's skin/portrait code rewritten in place (nfl2k5_rookie_faces). Images
    # only. EXPERIMENTAL: on in the Experimental preset (the SOFTDRINK 2K28 recipe builds from it).
    rookie_faces: bool = False
    # b778-ee1/ee2: the once-in-a-century gray alien prospect: one draft class in 150 (never the first, never again in
    # that franchise once he appeared) makes one prospect a 7'11", 150 lb gray alien: portrait 1947, a new live face
    # (igface2.iff / .cdf, pf1947.iff), gray arms/hands/neck/far-face/sideline-skin textures in outer 3, the class
    # generator's coin blocks compacted in place to hold the roll and five texture lookups (nfl2k5_alien_prospect).
    # Needs rookie_faces. Images only. EXPERIMENTAL: on in the Experimental preset (the SOFTDRINK 2K28 recipe builds
    # from it).
    alien_prospect: bool = False
    # b82 (Noah 12/10: "go with b"): Majestic 13, a stadium station in space, as a venue of its own. Stadium row 48
    # (retail's Alien Arena, a fantasy dome no club calls home) becomes Majestic 13 under the new asset code s49: nine
    # new bundles composed from the retail disc's s44 bundles and the authored deltas in data/nfl2k5_majestic13, its
    # menu picture over the row's own picture slot, the 32 clubs' neutral-site end zones made see-through around their
    # art, and six same-length executable sites (the stadium scenes' slow animation clock and the open-roof light
    # rule's name; nfl2k5_majestic13_venue, nfl2k5_majestic13_xbe). Listed in every stadium list (no Crib unlock).
    # The second created-team slot (USER2), whose home is row 48, plays there. Dragon Dome and Firecracker Dome keep
    # s51. Images only. EXPERIMENTAL: on in the Experimental preset (the SOFTDRINK recipe's base); off in Basic and,
    # until it has been played without the 128 MB memory option, in Advanced.
    majestic13: bool = False
    # b82: also play the fifth franchise Super Bowl (season index 4, retail's s44 "Super Bowl Future") at Majestic 13:
    # one more executable site, the season's venue code. Needs majestic13. UNWITNESSED; off in every preset.
    majestic13_super_bowl: bool = False
    # b778-sc2: in-place SportsCenter featured-player lookup; no cave request.
    sportscenter_lineup: bool = False
    # b778-dr1: franchise draft on a broadcast clock. Retail makes every CPU pick before the user's in one frame ("it
    # goes super fast straight to your pick", Noah 10/22). A late executable owner (nfl2k5_draft_clock) hooks the draft
    # screen's step (call at 0x326DBC): each CPU club is on the game's own draft clock for 60 s; Y = Advance to Next
    # Pick / Simulate My Pick (on the user's clock), X = Advance to Next User Pick. No state bytes. On in
    # the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental).
    franchise_draft_clock: bool = False
    # b778-pg1: franchise in-season weekly progression: after each franchise regular-season game a young player with a
    # good game gains a point on his key ratings every other good game, an older player who sat out or played poorly
    # loses a point of speed one week in four. A late executable owner (nfl2k5_weekly_progression) wraps the
    # per-player stat merge at 0x134E05 (after the game's weekly-prep cleanup). EXPERIMENTAL: off in every preset until
    # the second scale-out (job xs1) gives the combined build its 608 code bytes.
    weekly_progression: bool = False
    # b778-pg2: the Front Office Player Progress screen stays available every week of the regular season and
    # playoffs, compares each rating with the season-opening baseline, and a toggle shows last week's change.
    # The snapshot record is a 5,232-byte PPG2 table in the roster arena tail (no save growth). A late executable
    # owner (nfl2k5_player_progress_screen) that needs the growable pool from b778-xs1. EXPERIMENTAL: on in the
    # Advanced and Experimental presets; Basic keeps the retail offseason-only screen.
    player_progress: bool = False
    # b778-pg3: the safe visibility-only half of the Player Progress screen. The Front Office row is
    # available in every regular-season and playoff week (retail showed it only in the offseason); no
    # snapshot, no save growth and no roster-arena tail. This can ship without nfl2k5_player_progress.
    player_progress_visible: bool = False
    # b780 j23: franchise history and records. One versioned franchise footer (2K5XTND1, nfl2k5_franchise_extension)
    # after the native save, written and read by the game's own save transaction through a late executable owner
    # (nfl2k5_franchise_footer, which also owns the one save-list check for every franchise footer and hosts the
    # Player Progress footer), and the history capture at the game commit and the season close (nfl2k5_history,
    # J3). On a build with the 128 MB roster heap the history lives in the extra memory; otherwise in the
    # executable's own memory (98 KB). EXPERIMENTAL: off in every preset until its emulator gates pass.
    franchise_history: bool = False
    # b778-cr1: the Player Contracts panel reads the player's college word without a null check (0x6E11F). One late
    # executable owner (nfl2k5_contract_college_guard) hooks it and uses the panel's own N/A fallback, so an existing
    # franchise with a null college opens without a roster repair. On in every SOFTDRINK preset (a crash fix).
    contract_college_guard: bool = False
    # b780 mc1 (EMU1 crash_load): a Franchise save with no human-controlled club leaves the user team 0 after a load
    # (the FO deserializer 0x2D0D53 takes the first human club), and the Desk crashes on it (0x142BBD). Three in-place
    # sites (nfl2k5_load_user_team_guard: the call and a 17-byte routine in the user-team accessors' alignment padding)
    # fall back to club 0 there. A retail crash path: on in every preset and in the 64 MB profile (no allocation).
    load_user_team_guard: bool = False
    # b780 mc1 (EMU1 crash_boot): a saved game whose stored type string is absent stops the game at the title while the
    # boot save browser lists saves (the type matcher 0x16A600 hands 0x30C40 a NULL string). A real save reaches it: a
    # released MyPlayer after a week under modern injured reserve. Two in-place sites (nfl2k5_save_list_type_guard: the
    # matcher prologue and a 15-byte routine in retail .text padding) return no match for a NULL string. A retail crash
    # path shared with v0.8: on in every preset and in the 64 MB profile (no allocation).
    save_list_type_guard: bool = False
    # b81 ot-crash (played wild card witness, 2026-11-24): the halftime/postgame show loader 0xDA4D0 and the replay
    # system 0x83F10 share one 0x148000-byte block and never check that 0xF6070 gave it to them; after an overtime score
    # the show was asked for while the block was taken and built its heap at address 0 (bugcheck 0x1E at 0x4865C).
    # Five in-place sites (nfl2k5_show_block_guard: the loader, the show release, the show task, the period start and
    # the replay setup, each within its own extent) skip the show or the replay zones without the block, give back only
    # a block they hold, and release a show still loaded when a period starts (continued playoff overtime periods).
    # A retail crash path: on in every preset and in the 64 MB profile (no allocation).
    show_block_guard: bool = False
    # beta 81 review (M1): the compact 64 MB game lists a franchise saved by the standard 128 MB edition as Damaged
    # and offers to delete it. Text only, in place (nfl2k5_edition_save_notes): the Delete confirmation and the load
    # error say a 128 MB save shows as Damaged there and still loads on the standard edition. On only in the 64 MB
    # profile (memory_budget.PROFILE_64_ON); every preset leaves it off, so the standard edition is unchanged.
    edition_save_notes: bool = False
    # b780 c1-coachdata (wired at b780-int): the season rollover adds one Super Bowl trip to a head coach's record
    # (+0x32) for every winning season. One in-place site (0x247CD6, inc -> nop) stops it so a coach's Super Bowl
    # count only changes when his own numbers do (nfl2k5_coach_career_fix). A pure bug fix: on in every preset.
    coach_career_fix: bool = False
    # b780 hist1: the franchise career-history pool (a 2004 bug). When the 50,000-word pool fills, retail collects on
    # every stat write and folds old seasons into one signed 16-bit cell with no overflow check (a long QB career's
    # passing yards wrap). An in-place rewrite of the engine's collection (nfl2k5_history_pool): the fold never wraps
    # and a full pool frees 6,000 words at a time. A pure bug fix: on in every preset and in the 64 MB profile.
    history_pool: bool = False
    # b778-cb1: cornerback tackle credit in the post-game merge. A late executable owner draws a starting corner's
    # tackle line from the NFL per-game distribution through the game's own RNG, with lower nickel and dime
    # distributions, so simulated RCBs stop reading as low-tackle/high-INT outliers. Played games use the same
    # record. EXPERIMENTAL: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from
    # Experimental).
    sim_cb_tackles: bool = False
    # b779-sim2: short running-back injuries in simulated franchise weeks. A late executable owner draws 1.48
    # one-to-two-week and 0.21 three-plus-week RB injuries a team season from the game's own league RNG at the tail
    # of the franchise week's injury tick, and the scheduled simulator's carrier selection returns the next healthy
    # back in place of an injured one. Played games are untouched. EXPERIMENTAL: on in the Advanced and
    # Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental).
    sim_rb_injuries: bool = False
    # b779-sim2 r4: scheduled-sim season realism (play mix, targets, QB runs, interceptions, tackles).
    # A late executable owner plus 16 bytes of hand-off state; EXPERIMENTAL and on in Advanced/Experimental.
    sim_realism: bool = False
    # None keeps the source as it was. Explicit Retail can undo an installed QB option.
    sim_qb_injuries: str | None = None
    sim_qb_injury_rate: float = 0.310
    # b81 scoring: simulated breakaways from beyond this many yards to goal stop at the 10 (the one adjustable value
    # of the simulator scoring change; whole yards 20-99; only written to a recipe when it differs from the default).
    sim_breakaway_stop: int = SIM_BREAKAWAY_STOP_DEFAULT
    # b81 qb34: the quarterback room rules (who starts the season, the kid's turn, benched for poor play, the returning
    # starter). None follows sim_qb_injuries (Realistic or Custom -> Realistic, Retail -> Retail, None keeps the
    # source), and a followed Realistic is installed only where its needs are met (128 MB standard, depth chart locks,
    # SPECIAL rows); otherwise the build leaves it out with a note. An explicit "realistic" or "retail" wins and an
    # explicit Realistic without its needs is refused (qb34 DESIGN_CHANGES C1, lead 2026-11-20). No Custom level.
    qb_room: str | None = None
    # b81 trades-all (ruling R6): computer trades at every position (nfl2k5_cpu_trades). None follows the quarterback
    # option: Realistic where the quarterback room plan includes (or wanted) its quarterback trades (stage bit 16), Retail
    # where the room plan is Retail or leaves those trades out by choice, None keeps the source. An explicit "realistic"
    # or "retail" wins. Realistic is installed only where the owner's needs are met (in the executable when one is given,
    # else in the plan); otherwise it is left out with the owner's LEFT_OUT note, never a refused build.
    cpu_trades: str | None = None
    # b780-c6: the coaching carousel (EXPERIMENTAL): at Advance to offseason CPU clubs may fire their head coach and hire
    # one from the hiring pool the build writes into the roster (real people) or a coach another club let go. The game's
    # Owner Firing option becomes Off / CPU Teams / All Teams. A late executable owner plus the roster's pool block.
    coach_carousel: bool = False
    # b780-j4: the franchise History screen (ESPN.com > TEAM HISTORY: seasons, records, leaders, record book, awards,
    # Hall of Fame, from the seeded real history and the franchise footer), box scores from the Schedule (X) and the
    # Player Card game log. A late executable owner (nfl2k5_history_screen); EXPERIMENTAL, on in Advanced/Experimental.
    history_screen: bool = False
    # b780-j1: ESPN.com > Team Standings gains division and conference records, and home, road and streak columns.
    # A late executable owner (nfl2k5_standings_records) hooks the screen's draw, legend and input: White and Black
    # turn the columns W L T / DIV CONF / HOME ROAD STRK; the page opens on W L T and the realignment screen that
    # shares the code is untouched. DIV and CONF are worked out from the season's schedule (regular season only), so
    # nothing is saved. EXPERIMENTAL: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds
    # from Experimental), off in Basic.
    standings_records: bool = False
    # b780 b-clock: modern CPU clock management (nfl2k5_cpu_clock2, a late executable owner): a team down two scores
    # (9+) hurries from 10:00 of Q4, a leading CPU offense runs the play clock down from 5:00 (four-minute offense), a
    # trailing CPU defense calls timeouts before the two-minute warning when it needs the ball back, the CPU kneels at
    # the end of the first half when backed up, and any Take Knee runs the clock out when the remaining kneels would.
    # cpu_clock2_overtime also makes the end of overtime count as late where it can end the game (needs cpu_clock2).
    # EXPERIMENTAL: on in the Advanced and Experimental presets (r1-cpu research, Noah 11/02 ideas).
    cpu_clock2: bool = False
    cpu_clock2_overtime: bool = False
    # b780-p3: the at-line audible panel shows what its other buttons do (browse, back, flip play, flip routes, last
    # play, and the line slide with protection calls), drawn with the game's own text and button icons; rows follow
    # the native button gates. One late executable owner (nfl2k5_audible_legend). The same owner also lifts the panel
    # 54 units clear of the bottom score bar whenever a build has the bar (scorebug / scorebug_runtime), legend or not.
    audible_legend: bool = False
    # b780 IR1 (Q66): the CPU's weekly injured reserve pass also walks the two Pro Bowl clubs in the postseason, and a
    # placement there would write past the 32-club IR table. HUNT6's 34-byte rewrite of 0x246FF0's head places nobody
    # for a league index of 32 or more. In place, no allocation; on in every preset (also under modern IR).
    injured_reserve_guard: bool = False
    # b780 IR1 (Noah 11/03: "Do the full modern IR now"): modern franchise injured reserve. IR players stay with their
    # club off the 53 (up to 20 a club), a 4-game minimum, 8 returns a club a season, the CPU's long-injury rule and
    # returns, IR salaries in the cap, the save extension in the IR block's spare halves (older builds load the first 5
    # a club). One late executable owner (nfl2k5_injured_reserve); not at 64 MB (the legacy layout has no room).
    modern_injured_reserve: bool = False
    # b778-sim1: the simulated franchise game's clock pace. The simulator's per-event clock decrement came from
    # sqrt(300 / (Sim. Quarter Length * 60)) * 0.03, so a 15-minute setting produced about 1.7x the plays, points and
    # yards of a 5-minute setting. One in-place patch at 0x10B89C fixes the decrement (nfl2k5_sim_stats), so a
    # simulated game lands on NFL totals at every Sim. Quarter Length. Revision 2 also credits Games Played to
    # substitutes with recorded statistics in scheduled regular-season games. On in the Advanced and Experimental presets (the
    # SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps the retail pace.
    sim_stats: bool = False
    # b779-df1: best-experience defaults for a FRESH profile (and Reset to defaults): Quarter Length 7 minutes,
    # Franchise Settings > Sim. Quarter Length 15 minutes (kept at the retail 5 unless sim_stats is also on, because a
    # 15-minute sim quarter inflates simulated games without it) and the Chop Block penalty On when chop_block_toggle is on.
    # One in-place owner (nfl2k5_option_defaults) edits the options-defaults routine at 0x77CAE and 0xE2CBE. A saved
    # Settings or franchise file keeps its stored values: no load path is hooked. Off in Basic; on in Advanced and
    # Experimental (the SOFTDRINK 2K28 recipe builds from Experimental).
    option_defaults: bool = False
    default_quarter_minutes: int = 7          # Game Options > Quarter Length, 1..15 (retail 5)
    default_sim_quarter_minutes: int = 15     # Franchise Settings > Sim. Quarter Length, 3..15 (retail 5); needs sim_stats
    # b778-sd4: modern clock digits: the stadium loader's generated 6x7 bulb font for the play clock, game clock and
    # scores is rewritten in place as a solid warm-white LED matrix. A late executable owner (nfl2k5_clock_led) hooks
    # the end of the clock-font lookup loop at 0x9999A. Every stadium and weather variant uses the same atlas.
    # EXPERIMENTAL: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental).
    modern_clock_led: bool = False
    # b776-ns1: per-kit jersey number size: {"13H0": 1.1, ...} (kit = team code, H or A, variant) -> the chest and back
    # numbers of that uniform package draw S times larger (a late executable owner hooked after the jersey-number
    # selector; every other kit, helmet and shoulder number binds as retail). {} = off, the executable keeps its bytes.
    # EXPERIMENTAL / UNWITNESSED; set per recipe (Noah 10/19: the Chiefs only)
    team_number_scale: dict = field(default_factory=dict)
    # b77-fr1: the 2026 fans of the crowd-reaction cutaways: every club's crowd texture sets (four archive families)
    # refit in their retail spans with 2025-26 fan wear, the 2026 logos and new signs. EXPERIMENTAL / UNWITNESSED: on
    # only in the experimental preset (the SOFTDRINK 2K28 recipe's preset)
    modern_fans: bool = False
    # b77-rf1: the 2025-26 NFL officials: the referee scene (shirt, pants, a UV-only plan that retires the 2004
    # front-chest number patch and moves the collar off the back-number swatch), the caps TSET and the seven number
    # textures of gamedata.iff (HL drawn as DJ), refit in their retail spans. EXPERIMENTAL / UNWITNESSED: on only in
    # the experimental preset (the SOFTDRINK 2K28 recipe's preset)
    modern_officials: bool = False
    # opt-in data patch: real historic players in the 35 shared historic roster files of the 25 moments
    espn25_rosters: bool = False
    historic_rosters_2026: bool = False  # source-gated season roster work; incomplete data must refuse
    # community playbook packs (.2k5book recipes) installed into the copy's team books.
    # A recipe, not retail bytes: the same formation/play/link rows the designers stage, so
    # Build compiles them against the user's own disc.  Never in a preset -- a community book
    # is a user choice like commentary, and a curated official one belongs in EXPERIMENTAL first.
    playbook_packs: tuple[str, ...] = ()
    # X / Z / SLOT receivers and nickel / dime corners: the personnel-group ordinals of every PLAY book normalised so
    # the innermost receiver is WR ordinal 2 (the 3rd receiver on the depth chart) and the inside corners are CB
    # ordinals 2 / 3; twelve shared groups that disagree by > 2 yd are refused and reported; disc images only;
    # ADVANCED (it changes who lines up, not physics); no depth-chart rows (those are the Tier 2 executable patch)
    screen_timing: str | None = None  # PLAY resources only; experimental A/B/C/D
    depth_roles: bool = False
    # text
    edge_rename: bool = False
    # presentation
    hires_pack: bool = False
    hires_folder: str = ""
    hires_scale: int = 2
    hires_target: str = "xemu-64"
    hires_families: tuple[str, ...] = ("helmets", "field_logos", "stock_fields", "scorebug", "numbers", "jerseys")
    guardian_cap: bool = False  # helmet C resource trial, experimental and unwitnessed
    scorebug: bool = False
    scorebug_runtime: bool = False
    scorebug_watermark: str = "auto"  # NFL, switching to MNF only for franchise Monday night; mnf / off overrides
    scorebug_folder: str = ""      # optional repaintable ESPN scorebar artwork folder (docs/scorebug_template layout); blank = shipped art
    indicator_names_folder: str = ""  # optional private indicator atlas; empty preserves the native FONT
    # nl1: controlled-player name label: "retail" (default, the old indicator), "retail_persistent" (old look,
    # stays on) or "scorebug" (nm1's label from indicator_names_folder). See nfl2k5_indicator_names.STYLES.
    indicator_names_style: str = "retail"
    music_policy: str = "retail"
    music_unlock: bool = False
    music_userlist: bool = False
    music_project: str | None = None
    music_library: str | None = None
    commentary: list[CommentarySwap] = field(default_factory=list)
    # free-form description carried into receipts / packs
    name: str = ""
    author: str = ""
    notes: str = ""
    # b780-m64b (Noah 11/03: "an option in the editor to limit a few things to allow the 64 MB option for Xbox and
    # Android"): the console memory the disc is made for. 128 = xemu at 128 MB, the full SOFTDRINK build with every
    # option (the default; old projects and recipes have no key and read 128). 64 = an original Xbox or the Android
    # emulator hakuX, EXPERIMENTAL and untested on both: validate_plan refuses the options that need 128 MB or the real
    # Xbox kernel and a selection the memory model says will not fit (nfl2k5_console_memory). A 128 plan's recipe has
    # no console_memory key, so it is byte for byte what it was before the option existed.
    console_memory: int = 128
    stock_age_policy: str = "preserve_age"
    backfield_cards: bool = False
    # Beta 81 (Q62 redo): the SPECIAL GAD player on gadget plays (needs the SPECIAL rows' situational lineup owner).
    gadget_play: bool = False

    def wants_xbe_patch(self) -> bool:
        return (self.sim_qb_injuries is not None or self.qb_room is not None or self.cpu_trades is not None or self.throw or self.catch_slider or self.accel_ramp or self.draft_ai or self.returner_fix
                or self.quick_long_release  # b780-c-release: constants only, in place
                or self.modern_numbers not in (None, False)  # b81 modern numbers (an explicit choice)
                or self.progression or self.franchise_economy or self.scheme_labels or self.camera or self.kick_rules or self.kick_power or self.position_pools or self.xbe_space or self.kickoff_relocated or self.dynamic_kickoff or self.depth_chart_rows or self.practice_squad or self.depth_locks
                or self.season_cap or self.season_2026 or self.widescreen or self.overtime or self.team_column or self.seven_on_seven
                or self.position_row or self.probowl_order or self.elbow_options or self.the1wam_lineman_rating or self.xemu_display_list_fix or self.resource_load_guard or self.loader_wakeup_fix or self.rb_rename or self.name_keyboard or bool(self.penalties) or bool(self.uniform_choice) or self.team_sleeves or self.helmet_finish == "matte"
                or self.position_row or self.probowl_order or self.elbow_options or self.the1wam_lineman_rating or self.xemu_display_list_fix or self.resource_load_guard or self.loader_wakeup_fix or self.rb_rename or self.trophy_room or self.name_keyboard or bool(self.penalties) or bool(self.uniform_choice) or self.helmet_finish == "matte"
                or self.kick_laces or self.punter_holder or self.franchise_practice or bool(self.prospect_names) or self.player_star
                or self.position_row or self.probowl_order or self.elbow_options or self.the1wam_lineman_rating or self.xemu_display_list_fix or self.resource_load_guard or self.loader_wakeup_fix or self.rb_rename or self.name_keyboard or bool(self.penalties) or bool(self.uniform_choice) or self.helmet_finish == "matte"
                or self.kick_laces or self.punter_holder or self.franchise_practice or bool(self.prospect_names) or self.player_star or self.star_career
                or self.modern_naming or self.crib_reclaim or self.read_option_runtime or self.franchise_2026_rules or self.senior_bowl
                or self.guardian_overlay or self.my_career or self.screen_hooks or self.coverage_trail or self.franchise_edit_player or self.cpu_money_downs != "retail" or self.accelerated_clock or self.coin_defer or self.decided_clock or self.cpu_scrambles == "modern" or self.weather_haze or self.number_kerning or self.modern_color or self.weekly_prep or self.weekly_prep_cpu or self.weekly_prep_remember or self.coach_ai or self.playbook_pair or self.deep_zone_facing or self.deep_zone_bail or self.reserves_16 or bool(self.created_teams_extra) or self.franchise_autosave or self.historic_teams_quick_game or self.espn25_more_moments or self.historic_stock_books or self.espn25_era_rules or self.k128_memory or self.team_ratings or self.play_art_routes or self.letter_grades or self.honors_page
                or self.sportscenter_lineup or self.backfield_cards or self.gadget_play or self.momentum_collisions or self.scorebug_runtime or self.indicator_names_style != "retail" or self.momentum > 0 or self.momentum_contact or self.defensive_try or self.zone_drop_cap or self.all_stadiums or self.music_shuffle or self.practice_squad_screen or self.abilities or self.qb_spy or self.calendar_engine or self.coverage_slider or self.scramble_tuning or self.flatter_deep_ball or self.chop_block_toggle or self.music_policy != "retail" or self.music_unlock or self.music_userlist
                or self.guardian_overlay or self.my_career or self.screen_hooks or self.coverage_trail or self.franchise_edit_player or self.cpu_money_downs != "retail" or self.accelerated_clock or self.coin_defer or self.decided_clock or self.cpu_scrambles == "modern" or self.weather_haze or self.number_kerning or self.modern_color or self.weekly_prep or self.weekly_prep_cpu or self.weekly_prep_remember or self.coach_ai or self.playbook_pair or self.deep_zone_facing or self.deep_zone_bail or self.reserves_16 or bool(self.created_teams_extra) or self.franchise_autosave or self.historic_teams_quick_game or self.espn25_more_moments or self.historic_stock_books or self.espn25_era_rules or self.k128_memory or self.team_ratings or self.play_art_routes or self.letter_grades or self.honors_page or self.contract_college_guard or self.coach_career_fix or self.history_pool
                or self.guardian_overlay or self.my_career or self.screen_hooks or self.coverage_trail or self.franchise_edit_player or self.cpu_money_downs != "retail" or self.accelerated_clock or self.coin_defer or self.decided_clock or self.cpu_scrambles == "modern" or self.weather_haze or self.number_kerning or self.modern_color or self.weekly_prep or self.weekly_prep_cpu or self.weekly_prep_remember or self.coach_ai or self.playbook_pair or self.deep_zone_facing or self.deep_zone_bail or self.reserves_16 or bool(self.created_teams_extra) or self.franchise_autosave or self.historic_teams_quick_game or self.espn25_more_moments or self.historic_stock_books or self.espn25_era_rules or self.k128_memory or self.team_ratings or self.play_art_routes or self.letter_grades or self.honors_page or self.sim_cb_tackles or self.sim_stats or self.option_defaults or self.sim_rb_injuries or self.sim_realism or self.coach_carousel or self.history_screen
                or self.momentum_collisions or self.scorebug_runtime or self.indicator_names_style != "retail" or self.momentum > 0 or self.momentum_contact or self.defensive_try or self.zone_drop_cap or self.all_stadiums or self.music_shuffle or self.practice_squad_screen or self.abilities or self.qb_spy or self.calendar_engine or self.coverage_slider or self.scramble_tuning or self.flatter_deep_ball or self.chop_block_toggle or self.music_policy != "retail" or self.music_unlock or self.music_userlist
                or bool(self.music_library and _music_library_document(self.music_library)["bank"] == "cribmusic")
                or self.pass_protection or self.pass_rush_stats or self.standings_records or self.cpu_passer_iq or self.cpu_clock2 or self.scramble_blocking or self.protection_calls or self.audible_legend or self.intro_autoskip or self.modern_injured_reserve or self.load_user_team_guard or self.save_list_type_guard or self.show_block_guard or self.edition_save_notes)  # b778-pr1, b779-st1, b780-j1, b780 mc1, b81 M1

    def to_recipe(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("source"); d.pop("target"); d.pop("overwrite")
        if self.sim_qb_injuries is None:
            d.pop("sim_qb_injuries")
        if self.sim_qb_injuries != "custom":
            d.pop("sim_qb_injury_rate")
        if self.sim_qb_injuries not in ("realistic", "custom") or self.sim_breakaway_stop == SIM_BREAKAWAY_STOP_DEFAULT:
            d.pop("sim_breakaway_stop")
        if self.qb_room is None:  # b81 qb34: a recipe without the key follows sim_qb_injuries
            d.pop("qb_room")
        if self.modern_numbers is None:  # b81 modern numbers: a recipe without the key follows season_2026
            d.pop("modern_numbers")
        if self.cpu_trades is None:  # b81 trades-all (R6): a recipe without the key follows the quarterback option
            d.pop("cpu_trades")
        if d.get("console_memory") == 128:  # b780-m64b: a 128 MB recipe stays exactly the recipe it always was
            d.pop("console_memory")
        return d


class _ReleasedV09Update(BuildPlan):
    """An explicit update of selected options on the published 128 MB disc."""


V09_UPDATE_CHOICES = ("save_list_type_guard", "modern_injured_reserve", "backfield_cards", "gadget_play",
                      "team_building")   # b81 team building (coordinator 11/25: v0.9 users who update in place get it)


def v09_disc_update(source, target, *, save_list_type_guard=False, modern_injured_reserve=False, backfield_cards=False,
                    gadget_play=False, team_building=False, sim_qb_injuries=None, custom_rate=BuildPlan.sim_qb_injury_rate,
                    breakaway_stop=BuildPlan.sim_breakaway_stop, qb_room=None, cpu_trades=None,
                    overwrite=False, name="", author="", notes=""):
    """b81 trades-all (R6): ``cpu_trades`` None follows the quarterback option, as ``qb_room`` does."""
    from .nfl2k5_build_settings import validate_cpu_trades, validate_qb_room, validate_sim_qb_injuries
    validate_sim_qb_injuries(sim_qb_injuries, custom_rate)
    validate_qb_room(qb_room)
    validate_cpu_trades(cpu_trades)
    choices = (save_list_type_guard, modern_injured_reserve, backfield_cards, gadget_play, team_building)
    if any(type(choice) is not bool for choice in choices):
        raise ValueError("The v0.9 update choices must be on or off.")
    if not any(choices) and sim_qb_injuries is None and qb_room is None and cpu_trades is None:
        raise ValueError("Select a v0.9 update for the boot save list, modern injured reserve, starting backfield cards, "
                         "the gadget player on gadget plays, CPU team building or simulated quarterback injuries.")
    needs_simulator = sim_qb_injuries in ("realistic", "custom")
    # b81 qb34 (coordinator's rule): injuries above zero bring modern injured reserve, the floor's one need the released
    # v0.9 disc lacks (it has the economy and the practice squad), so a club is never left without a quarterback.
    if sim_qb_injuries == "realistic" or (sim_qb_injuries == "custom" and custom_rate > 0):
        modern_injured_reserve = True
    return _ReleasedV09Update(str(source), str(target), overwrite=overwrite, name=name, author=author,
                              notes=notes, save_list_type_guard=save_list_type_guard, modern_injured_reserve=modern_injured_reserve,
                              backfield_cards=backfield_cards, sim_qb_injuries=sim_qb_injuries,
                              gadget_play=gadget_play, team_building=team_building, sim_qb_injury_rate=custom_rate,
                              sim_breakaway_stop=breakaway_stop,
                              sim_realism=needs_simulator, k128_memory=needs_simulator, qb_room=qb_room,
                              cpu_trades=cpu_trades)


def released_disc_name(source, executable: bytes | None = None) -> str | None:
    """b81 owner pass W1 (review): the published SOFTDRINK release this disc image is, or None. Named only when the WHOLE
    image is that release: its size and default.xbe pick the candidates (no hashing for any other disc), then the image's
    SHA-256 must equal the release's image_sha256 (data/nfl2k5_released_discs.json; the hash the v0.9 route checks
    before it writes). A same-size copy with one member changed, or a disc the v0.9 update produced, is not a release.
    Nothing is cached (review re-check: each inspection runs in its own process, and a size and timestamp cannot tell a
    rewrite in place from the original). Only the Build page's label line reads it; it changes no box or state."""
    import hashlib
    try:
        path = Path(source)
        candidates = released_disc_candidates(path, executable)
        name = None
        if candidates:
            image = hashlib.sha256()
            with open(path, "rb") as handle:
                for block in iter(lambda: handle.read(8 << 20), b""):
                    image.update(block)
            name = next((entry["name"] for entry in candidates if entry["image_sha256"] == image.hexdigest()), None)
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return None
    return name


def released_disc_candidates(source, executable: bytes | None = None) -> list[dict]:
    """The published releases whose image size and default.xbe match ``source`` (cheap: no whole-image hash). Only these
    can be named by released_disc_name, which then hashes the whole image."""
    from .nfl2k5_disc_check import load_releases
    import hashlib
    try:
        path = Path(source)
        stat = path.stat()
        candidates = [entry for entry in load_releases()
                      if entry.get("image_size") == stat.st_size and entry.get("image_sha256")]
        if candidates:
            digest = hashlib.sha256(executable if executable is not None else _xbe_bytes(path)).hexdigest()
            candidates = [entry for entry in candidates
                          if entry.get("files", {}).get("default.xbe", {}).get("sha256") == digest]
        return candidates
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return []


#: Set by the Studio's inspection child (studio_inspection._main): the whole-image release hash is left to the parent,
#: outside the child's time limit (reviewer 1, 12/10: on a USB 2.0 drive the 6.3 GB hash alone could reach 15 minutes).
DEFER_RELEASE_HASH = False


def finish_release_identity(out: dict, source) -> dict:
    """Name the release (whole-image hash) and decide the v0.9 update offer: the last part of the inspection. Runs inside
    _inspect, or in the Studio's parent process after the timed child when DEFER_RELEASE_HASH was set there."""
    pending = out.pop("softdrink_release_pending", None)
    if out.get("container") == "xiso" and (pending is None or pending):
        out["softdrink_release"] = released_disc_name(source)
    else:
        out["softdrink_release"] = None
    # b81 owner pass (coordinator 11/28): the v0.9 update (and the Build page's "On this v0.9 standard disc ...") is
    # offered only when the whole image is the released v0.9 disc, the rule the label uses; a same-size copy with one
    # member changed keeps v0.9's executable, and the update would refuse it at its image check anyway
    out["v09_standard_update"] = bool(
        out.get("container") == "xiso" and out.get("modern_injured_reserve") == "previous"
        and out.get("backfield_cards") == "retail" and (out.get("k128_settings") or {}).get("require_128")
        and out.get("softdrink_release") == "SOFTDRINK 2K28 v0.9")
    return out


def _v09_reference(source, executable):
    from .nfl2k5_disc_check import load_releases
    import hashlib
    release = next((entry for entry in load_releases() if entry["name"] == "SOFTDRINK 2K28 v0.9"), None)
    if (release and source.stat().st_size == release["image_size"]
            and hashlib.sha256(executable).hexdigest() == release["files"]["default.xbe"]["sha256"]):
        return release
    return None


class _InstalledSimQbEdit(BuildPlan):
    """An explicit single-setting edit. Full project recipes always use BuildPlan."""


def sim_qb_disc_edit(source, target, mode, *, custom_rate=BuildPlan.sim_qb_injury_rate,
                     breakaway_stop=BuildPlan.sim_breakaway_stop, qb_room=None, cpu_trades=None,
                     overwrite=False, name="", author="", notes=""):
    """b81 qb34: ``qb_room`` None follows ``mode`` (the quarterback room rules ride with Realistic and Custom).
    b81 trades-all (R6): ``cpu_trades`` None follows the quarterback option too; the copy carries an explicit level."""
    from .nfl2k5_build_settings import validate_cpu_trades, validate_qb_room, validate_sim_qb_injuries
    if mode is None:
        raise ValueError("Choose Retail, Realistic or Custom for this disc copy.")
    validate_sim_qb_injuries(mode, custom_rate)
    validate_qb_room(qb_room)
    validate_cpu_trades(cpu_trades)
    enabled = mode in ("realistic", "custom")
    return _InstalledSimQbEdit(str(source), str(target), sim_qb_injuries=mode,
                               sim_qb_injury_rate=custom_rate, sim_breakaway_stop=breakaway_stop,
                               sim_realism=enabled, k128_memory=enabled, qb_room=qb_room, cpu_trades=cpu_trades,
                               overwrite=overwrite, name=name, author=author, notes=notes)


_QB_ROOM_NEEDS = ("The who-starts quarterback rules need the 128 MB target, 128 MB memory (K128), depth chart locks "
                  "and the SPECIAL depth chart rows (all on in the Experimental preset). Turn those on, or choose Retail "
                  "for these rules.")
_QB_ROOM_LEFT_OUT = ("The who-starts quarterback rules need the 128 MB standard edition, depth chart locks and SPECIAL "
                     "rows, so they were not added.")


def _qb_room_resolution(plan, payload=None):
    """b81 qb34: (level, note) for a plan. An explicit level wins. A level that follows sim_qb_injuries is Realistic
    only when the room's needs are met: in the plan for a full build, in the source executable (``payload``) for the
    in-place edit and the v0.9 update; otherwise None (nothing changes) with one plain note. Without ``payload`` an
    in-place plan reports what it asks for (callers that write always pass the executable)."""
    from .nfl2k5_build_settings import qb_room_level, qb_room_needs_met
    level = qb_room_level(plan.qb_room, plan.sim_qb_injuries)
    if plan.qb_room is not None or level != "realistic" or not _piece3_bits():
        return level, None  # with no piece 3 bit handed over there is nothing to leave out
    if isinstance(plan, (_InstalledSimQbEdit, _ReleasedV09Update)):
        if payload is None:
            return level, None
        room = _core_module("nfl2k5_qb_room")
        ready = room is not None and not room.requirements(payload, _piece3_bits())
    else:
        ready = qb_room_needs_met(lambda name: getattr(plan, name))
    return (level, None) if ready else (None, _QB_ROOM_LEFT_OUT)


def _piece3_bits():
    """b81 qb34: piece 3's bits the Studio installs (REALISTIC_STAGES); 0 while none is handed over."""
    room = _core_module("nfl2k5_qb_room")
    return room.REALISTIC_STAGES & room.PIECE3_BITS if room is not None else 0


def _qb_room_level(plan, payload=None):
    return _qb_room_plan(plan, payload)[0]


def _note_qb_room_left_out(receipt, note):
    if note and note not in receipt.setdefault("user_notes", []):
        receipt["user_notes"].append(note)


# Coordinator's product rule (2026-11-20): quarterback injuries above zero are never installed without the floor (the
# quarterback room's stage bit 64, nfl2k5_qb_room.FLOOR_STUDIO_STAGES). A full build pulls in what the floor
# needs; an in-place edit adds modern IR when it can and refuses otherwise; the v0.9 update ticks modern IR.
_QB_FLOOR_NEEDS = (("modern_injured_reserve", "modern injured reserve"), ("franchise_economy", "the franchise economy"),
                   ("practice_squad", "reserve save compatibility (the practice squad)"))
_QB_FLOOR_WHY = "so a club is never left without a quarterback"


def _qb_injuries_above_zero(plan):
    return plan.sim_qb_injuries == "realistic" or (plan.sim_qb_injuries == "custom" and plan.sim_qb_injury_rate > 0)


def _join_words(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _with_qb_floor_needs(plan):
    """A full build with quarterback injuries above zero gets the floor's needs; returns (plan, note or None)."""
    if (isinstance(plan, (_InstalledSimQbEdit, _ReleasedV09Update)) or not _qb_injuries_above_zero(plan)
            or plan.console_memory != 128):
        return plan, None
    added = [label for field, label in _QB_FLOOR_NEEDS if not getattr(plan, field)]
    if not added:
        return plan, None
    plan = replace(plan, **{field: True for field, _label in _QB_FLOOR_NEEDS})
    return plan, (f"Simulated quarterback injuries: added {_join_words(added)} {_QB_FLOOR_WHY}. "
                  "Choose Retail or Custom 0 percent to build without them.")


def _qb_trades_wanted(plan, payload, room):
    """b81 qb34 (the trades review's F1, coordinator 11/21): 4b trades ride with E1/E2 wherever their five needs are
    installed: in the executable when one is named (the room step passes the written one), else in the plan (the 2026
    season brings the NFL week 9 trade deadline; the floor's needs bring the economy, the practice squad, modern IR and
    the ownership page). Returns (trades, note): never a refusal, one plain note when they are left out."""
    if payload is not None:
        ok = room.trade_needs_met(payload)
    else:
        ok = all(bool(getattr(plan, name, False)) for name in ("season_2026", "franchise_economy", "practice_squad",
                                                                 "modern_injured_reserve"))
    return ok, (None if ok else room.TRADES_LEFT_OUT)


def _qb_room_plan(plan, payload=None):
    """b81 qb34: (level, stages, note). The floor's bits whenever injuries are above zero; piece 3's bits where rule
    C1a allows them; E1/E2 with both; 4b trades with those where their needs are installed; Retail when neither applies
    but the plan names a quarterback setting; None keeps the source."""
    piece3_level, note = _qb_room_resolution(plan, payload)
    injuries = _qb_injuries_above_zero(plan)
    stages = 0
    if injuries or piece3_level == "realistic":
        room = _core_module("nfl2k5_qb_room")
        if room is None:
            raise ValueError("The quarterback room rules are unavailable in this Studio installation.")
        trades = False
        if injuries and piece3_level == "realistic" and hasattr(room, "trade_needs_met"):
            trades, trades_note = _qb_trades_wanted(plan, payload, room)
            note = note or trades_note
        stages = room.studio_stages(injuries, piece3_level == "realistic", trades) if trades else \
            room.studio_stages(injuries, piece3_level == "realistic")
    if stages:
        return "realistic", stages, note
    if piece3_level is not None or plan.sim_qb_injuries is not None:
        return "retail", 0, note
    return None, 0, note


_CPU_TRADES_UNAVAILABLE = ("Computer trades at every position are unavailable in this Studio installation, so they were "
                           "not added.")
_CPU_TRADES_OCCUPIED = ("Computer trades at every position need executable space that an option of this disc already "
                        "uses, so they were not added. Build from your retail disc to add them.")


def _cpu_trades_plan(plan, payload=None):
    """b81 trades-all (ruling R6): (level, note) for computer trades at every position (nfl2k5_cpu_trades); level is
    "realistic", "retail" or None (nothing changes). An explicit plan.cpu_trades wins. Unnamed, it follows the
    quarterback option: Realistic where the quarterback room plan includes its quarterback trades (stage bit 16) or
    wanted them (injuries above zero with the room's who-starts rules), Retail where the room plan is otherwise Retail or
    Realistic, None where the plan names no quarterback setting. Realistic is judged on the executable when one is given
    (the step passes the one it writes), else on the plan with the floor's needs a full build adds; where the owner's
    needs are missing it is left out with the owner's LEFT_OUT note, never refused."""
    from .nfl2k5_build_settings import cpu_trades_needs_met, validate_cpu_trades
    validate_cpu_trades(plan.cpu_trades)
    effective = _with_qb_floor_needs(plan)[0] if payload is None else plan
    level = plan.cpu_trades
    if level is None:
        room_level, room_stages, _note = _qb_room_plan(effective, payload)
        if room_level is None:
            return None, None
        trade_bit = getattr(_core_module("nfl2k5_qb_room"), "STUDIO_TRADE_BITS", 16)
        wanted = _qb_injuries_above_zero(effective) and _qb_room_resolution(effective, payload)[0] == "realistic"
        level = "realistic" if room_stages & trade_bit or wanted else "retail"
    owner = _core_module("nfl2k5_cpu_trades")
    if level == "retail":
        return ("retail", None) if owner is not None else (None, None)
    if owner is None:
        return None, _CPU_TRADES_UNAVAILABLE
    if payload is not None:
        ready = owner.needs_met(payload)
        # An earlier build may have placed another option in the pages' range; the owner refuses to install over it
        # (its unowned_problem, where the owner has one), so the step leaves them out instead of refusing the build.
        occupied = getattr(owner, "unowned_problem", None)
        if ready and occupied is not None and owner.status(payload) == "retail" and occupied(payload):
            return None, _CPU_TRADES_OCCUPIED
    else:
        ready = cpu_trades_needs_met(lambda name: getattr(effective, name))
    return ("realistic", None) if ready else (None, owner.LEFT_OUT)


def _cpu_trades_preflight(plan, payload):
    """b81 trades-all: before any write, refuse an executable whose computer trades bytes are foreign, where the plan
    names a quarterback or computer trades setting (a plan without one never touches them)."""
    from .nfl2k5_build_settings import qb_room_level
    if plan.cpu_trades is None and qb_room_level(plan.qb_room, plan.sim_qb_injuries) is None:
        return
    owner = _core_module("nfl2k5_cpu_trades")
    if owner is not None and owner.status(payload) == "foreign":
        raise ValueError("Unrecognized computer trades data. Choose a verified source disc.")


def inspect_cpu_trades(payload):
    """b81 trades-all: the inspection rows for computer trades at every position (status and settings)."""
    owner = _core_module("nfl2k5_cpu_trades")
    settings = owner.read_settings(payload) if owner is not None else {"status": "unavailable"}
    return {"cpu_trades": settings["status"], "cpu_trades_settings": settings}


class _InstalledGadgetEdit(BuildPlan):
    """Beta 81 Q62: an explicit single-setting edit of the gadget rule on an already-built standard disc."""


def gadget_disc_edit(source, target, *, enabled=True, overwrite=False, name="", author="", notes=""):
    """Add (or take out) the gadget player on gadget plays on a new copy of a built 128 MB standard disc that has the
    SPECIAL rows: only default.xbe changes; the rule's table comes from the books already on that disc."""
    if type(enabled) is not bool:
        raise ValueError("The gadget player on gadget plays must be Off or On.")
    return _InstalledGadgetEdit(str(source), str(target), gadget_play=enabled, overwrite=overwrite,
                                name=name, author=author, notes=notes)


class _InstalledCpuDecisionsEdit(BuildPlan):
    """Beta 81 fake kicks: an explicit single-setting update of CPU decisions (Modern 2) on an already-built disc."""


def cpu_decisions_disc_edit(source, target, *, overwrite=False, name="", author="", notes=""):
    """Bring CPU decisions (Modern 2) of a built 128 MB standard disc to this Studio's template on a new copy: only
    default.xbe changes, inside the owner's own allocations and routines (beta 81: the late-trailing rule on fourth down
    only; fake punts and fake field goals only on fourth and 1 or 2, at league rates)."""
    return _InstalledCpuDecisionsEdit(str(source), str(target), cpu_money_downs="modern2", overwrite=overwrite,
                                      name=name, author=author, notes=notes)


# ---------------------------------------------------------------------------------------------
# SOFTDRINK patch presets (Noah, 9/3): one click to start from a known-good set, then customise.
#   basic    = gameplay/logic fixes only, stock feel — what an official update would have shipped
#   advanced = basic + every modern tweak (presentation, feel, era)
# Each maps BuildPlan field -> value; fields not listed keep the plan's defaults.  Patches that do
# not exist yet in this build are simply absent (availability() says which are missing).
PRESETS: dict[str, dict[str, Any]] = {
    # BASIC keeps the game in 2004: only the fixes a 2K5 update would have shipped.
    "softdrink_basic": {
        "scorebug_runtime": False, "scorebug_watermark": "auto",
        "momentum": 0, "momentum_contact": False, "momentum_collisions": False, "momentum_collision_level": 0,
        "read_option_runtime": False, "franchise_2026_rules": False, "senior_bowl": False,
        "guardian_overlay": False, "my_career": False, "my_career_setup": None, "crib_reclaim": False, "trim_intro_videos": False, "franchise_autosave": False,
        "screen_hooks": False, "coverage_trail": False, "franchise_edit_player": False, "cpu_money_downs": "retail", "accelerated_clock": False, "accelerated_clock_minimum_seconds": 20, "weekly_prep": False, "weekly_prep_cpu": False, "weekly_prep_remember": False, "coach_ai": False, "playbook_pair": False, "deep_zone_facing": False, "deep_zone_bail": False, "deep_zone_bail_calls": (), "reserves_16": False, "created_teams_extra": 0, "modern_naming": False, "defensive_try": False, "zone_drop_cap": False, "all_stadiums": False,
        "music_shuffle": False, "music_shuffle_selection": None, "practice_squad_screen": False,
        "abilities": False, "abilities_off_week": None, "abilities_lock_right_stick": False, "abilities_lock_special_moves": False, "abilities_lock_speedster": True, "abilities_right_stick_stars_only": False, "abilities_charge_stars_only": False, "abilities_button_moves_stars_only": False, "abilities_star_access": ("flicks_charge", "stick_charge", "full", "full"), "qb_spy": False, "calendar_engine": False, "coverage_slider": False, "scramble_tuning": False, "flatter_deep_ball": False, "chop_block_toggle": False, "team_names_2026": False, "hires_pack": False,
        "music_policy": "retail", "music_unlock": False, "music_userlist": False,
        "throw": True, "max_deep_yards": 80.0, "arc": 0.0, "realistic_flight": True, "arc_by_distance": False,
        "catch_slider": True, "accel_ramp": False, "draft_ai": True, "returner_fix": True, "progression": False, "franchise_economy": False,
        "edge_rename": False, "scorebug": False, "guardian_cap": False, "scheme_labels": False, "camera": False,
        "kick_rules": False, "kick_power": True, "kickoff_alignment": False, "dynamic_kickoff": False, "xbe_space": False, "kickoff_relocated": False,
        "position_pools": False, "position_pools_keep_olb": False, "season_cap": False, "season_2026": False, "widescreen": False, "overtime": False, "team_column": True, "seven_on_seven": False, "team_history": "", "career_stats": "", "screen_timing": None, "depth_roles": False, "depth_chart_rows": False, "position_row": True, "probowl_order": True, "penalties": "", "uniform_choice": "", "team_sleeves": True, "helmet_finish": "glossy", "kick_laces": False, "punter_holder": False, "franchise_practice": False, "practice_squad": False, "depth_locks": False, "prospect_names": "", "player_star": False,
        "espn25_plan": "", "espn25_rosters": False,
        "weather_plan": "", "weather_haze": False, "modern_color": False, "modern_arrowhead": False, "modern_metlife": False, "modern_metlife_model": False, "modern_sofi": False, "modern_highmark": False, "modern_att": False, "modern_levis": False, "modern_allegiant": False, "modern_mercedes_benz": False, "modern_surfaces": False, "modern_helmets": False, "modern_usbank": False, "modern_lucas_oil": False, "modern_state_farm": False, "modern_hard_rock": False, "modern_gillette": False, "modern_lambeau": False, "modern_everbank": False, "modern_everbank_construction": True, "modern_board_kit": False, "modern_practice_field": False, "modern_practice_field_team_logo": False,
        "coin_defer": False, "decided_clock": False,
        "decided_clock_margin": 17, "decided_clock_seconds": 60,
        "cpu_scrambles": "retail",
    },
    # ADVANCED = basic + everything that modernises the game (Noah's tweaks and breakthroughs).
    "softdrink_advanced": {
        "scorebug_runtime": False, "scorebug_watermark": "auto",
        "momentum": 0, "momentum_contact": False, "momentum_collisions": False, "momentum_collision_level": 0,
        "read_option_runtime": False, "franchise_2026_rules": False, "senior_bowl": False,
        "guardian_overlay": False, "my_career": False, "my_career_setup": None, "crib_reclaim": False, "trim_intro_videos": False, "franchise_autosave": True,
        "screen_hooks": False, "coverage_trail": True, "franchise_edit_player": True, "cpu_money_downs": "retail", "accelerated_clock": False, "accelerated_clock_minimum_seconds": 20, "weekly_prep": False, "weekly_prep_cpu": False, "weekly_prep_remember": False, "coach_ai": False, "playbook_pair": False, "deep_zone_facing": False, "deep_zone_bail": False, "deep_zone_bail_calls": (), "reserves_16": False, "created_teams_extra": 0, "modern_naming": False, "defensive_try": False, "zone_drop_cap": False, "all_stadiums": False,
        "music_shuffle": False, "music_shuffle_selection": None, "practice_squad_screen": False,
        "abilities": False, "abilities_off_week": None, "abilities_lock_right_stick": False, "abilities_lock_special_moves": False, "abilities_lock_speedster": True, "abilities_right_stick_stars_only": True, "abilities_charge_stars_only": True, "abilities_button_moves_stars_only": False, "abilities_star_access": ("flicks_charge", "stick_charge", "full", "full"), "qb_spy": False, "calendar_engine": False, "coverage_slider": False, "scramble_tuning": False, "flatter_deep_ball": False, "chop_block_toggle": False, "team_names_2026": False, "hires_pack": False,
        "music_policy": "retail", "music_unlock": False, "music_userlist": False,
        "throw": True, "max_deep_yards": 80.0, "arc": 0.0, "realistic_flight": True, "arc_by_distance": True,
        "catch_slider": True, "accel_ramp": True, "draft_ai": True, "returner_fix": True, "progression": True, "franchise_economy": False,
        "edge_rename": True, "scorebug": False, "guardian_cap": False, "scheme_labels": True, "camera": True,
        "kick_rules": True, "kick_power": False, "kickoff_alignment": False, "dynamic_kickoff": False, "xbe_space": False, "kickoff_relocated": False,
        "position_pools": True, "position_pools_keep_olb": False, "season_cap": False, "season_2026": True, "widescreen": False, "overtime": True, "team_column": True, "seven_on_seven": False, "team_history": "retail", "career_stats": "", "screen_timing": None, "depth_roles": True, "depth_chart_rows": False, "position_row": True, "probowl_order": True, "penalties": "nfl", "uniform_choice": "", "team_sleeves": True, "helmet_finish": "glossy", "kick_laces": False, "punter_holder": True, "franchise_practice": True, "practice_squad": False, "depth_locks": False, "prospect_names": "modern", "player_star": True,
        "espn25_plan": "", "espn25_rosters": False,
        "weather_plan": "", "weather_haze": False, "modern_color": False, "modern_arrowhead": False, "modern_metlife": False, "modern_metlife_model": False, "modern_sofi": False, "modern_highmark": False, "modern_att": False, "modern_levis": False, "modern_allegiant": False, "modern_mercedes_benz": False, "modern_surfaces": False, "modern_helmets": False, "modern_usbank": False, "modern_lucas_oil": False, "modern_state_farm": False, "modern_hard_rock": False, "modern_gillette": False, "modern_lambeau": False, "modern_everbank": False, "modern_everbank_construction": True, "modern_board_kit": False, "modern_practice_field": False, "modern_practice_field_team_logo": False,
        "coin_defer": False, "decided_clock": False,
        "decided_clock_margin": 17, "decided_clock_seconds": 60,
        "cpu_scrambles": "retail",
    },
    # EXPERIMENTAL = advanced + widescreen and anything still rough (dynamic-kickoff line-up).
    "softdrink_experimental": {
        "scorebug_runtime": False, "scorebug_watermark": "auto",
        "momentum": 0, "momentum_contact": False, "momentum_collisions": False, "momentum_collision_level": 0,
        "read_option_runtime": False, "franchise_2026_rules": False, "senior_bowl": False,
        "guardian_overlay": False, "my_career": False, "my_career_setup": None, "crib_reclaim": False, "trim_intro_videos": False, "franchise_autosave": True,
        "screen_hooks": False, "coverage_trail": True, "franchise_edit_player": True, "cpu_money_downs": "retail", "accelerated_clock": False, "accelerated_clock_minimum_seconds": 20, "weekly_prep": False, "weekly_prep_cpu": False, "weekly_prep_remember": False, "coach_ai": False, "playbook_pair": False, "deep_zone_facing": False, "deep_zone_bail": False, "deep_zone_bail_calls": (), "reserves_16": False, "created_teams_extra": 0, "modern_naming": False, "defensive_try": False, "zone_drop_cap": False, "all_stadiums": False,
        "music_shuffle": False, "music_shuffle_selection": None, "practice_squad_screen": False,
        "abilities": False, "abilities_off_week": None, "abilities_lock_right_stick": False, "abilities_lock_special_moves": False, "abilities_lock_speedster": True, "abilities_right_stick_stars_only": True, "abilities_charge_stars_only": True, "abilities_button_moves_stars_only": False, "abilities_star_access": ("flicks_charge", "stick_charge", "full", "full"), "qb_spy": False, "calendar_engine": True, "coverage_slider": False, "scramble_tuning": False, "flatter_deep_ball": False, "chop_block_toggle": False, "team_names_2026": False, "hires_pack": False,
        "music_policy": "retail", "music_unlock": False, "music_userlist": False,
        "guardian_cap": True,
        "throw": True, "max_deep_yards": 80.0, "arc": 0.0, "realistic_flight": True, "arc_by_distance": True,
        "catch_slider": True, "accel_ramp": True, "draft_ai": True, "returner_fix": True, "progression": True, "franchise_economy": False,
        "edge_rename": True, "scorebug": True, "scheme_labels": True, "camera": True,
        "kick_rules": True, "kick_power": False, "kickoff_alignment": True, "dynamic_kickoff": True, "xbe_space": False, "kickoff_relocated": False,
        "position_pools": True, "position_pools_keep_olb": False, "season_cap": True, "season_2026": True, "widescreen": True, "overtime": True, "team_column": True, "seven_on_seven": False, "team_history": "retail", "career_stats": "", "screen_timing": "D", "depth_roles": True, "depth_chart_rows": True, "position_row": True, "probowl_order": True, "penalties": "nfl", "uniform_choice": "", "team_sleeves": True, "helmet_finish": "glossy", "kick_laces": True, "punter_holder": True, "franchise_practice": True, "practice_squad": True, "depth_locks": True, "prospect_names": "modern", "player_star": True,
        "espn25_plan": "", "espn25_rosters": False,
        "weather_plan": "", "weather_haze": False, "modern_color": False, "modern_arrowhead": False, "modern_metlife": False, "modern_metlife_model": False, "modern_sofi": False, "modern_highmark": False, "modern_att": False, "modern_levis": False, "modern_allegiant": False, "modern_mercedes_benz": False, "modern_surfaces": False, "modern_helmets": False, "modern_usbank": False, "modern_lucas_oil": False, "modern_state_farm": False, "modern_hard_rock": False, "modern_gillette": False, "modern_lambeau": False, "modern_everbank": False, "modern_everbank_construction": True, "modern_board_kit": False, "modern_practice_field": False, "modern_practice_field_team_logo": False,
        "coin_defer": False, "decided_clock": False,
        "decided_clock_margin": 17, "decided_clock_seconds": 60,
        "cpu_scrambles": "retail",
    },
}
PRESETS["softdrink_experimental"]["modern_naming"] = tt.modern_naming_patch.preset_enabled("experimental")
# b81 stream-redskins W4: keeping Washington's retail identity is a build choice, off in every preset.
for _preset in PRESETS.values():
    _preset.setdefault("keep_washington_redskins", False)
del _preset
# b76 p1: ESPN presentation marks (2026) are experimental and unwitnessed: off in every preset.
for _preset in PRESETS.values():
    _preset["espn_marks_2026"] = False
del _preset
# b76-p2: ESPN 2026 wipes and boards are experimental and unwitnessed: off in every preset.
for _preset in PRESETS.values():
    _preset["espn_wipes_boards_2026"] = False
# b76-km: the 2026 kick meter is experimental and unwitnessed: off in every preset.
for _preset in PRESETS.values():
    _preset["kick_meter_2026"] = False
del _preset
# b77-v1: modern goalposts are experimental and unwitnessed: off in every preset.
for _preset in PRESETS.values():
    _preset["modern_goalposts"] = False
del _preset
# b77-co1: the 2026 head coaches are experimental and unwitnessed: on only in the experimental preset, the one the
# SOFTDRINK 2K28 recipe builds from (job's choice, recorded in the co1 report; Noah asked for them in the shortcut build).
for _preset in PRESETS.values():
    _preset["modern_coaches"] = False
PRESETS["softdrink_experimental"]["modern_coaches"] = True
del _preset
# b775-hs1: hair styles are experimental and unwitnessed: on only in the experimental preset, the one the SOFTDRINK
# 2K28 recipe builds from (Noah 10/17: "Hairstyles ... This goes in his next test disc").
for _preset in PRESETS.values():
    _preset["hair_styles"] = False
PRESETS["softdrink_experimental"]["hair_styles"] = True
del _preset
# b81 helmet-sides: the Chargers' side numbers ride the experimental preset with the hair styles growth they need.
for _preset in PRESETS.values():
    _preset["helmet_side_numbers"] = False
PRESETS["softdrink_experimental"]["helmet_side_numbers"] = True
del _preset
# b81 modern numbers: every preset that applies the 2026 season names it (SOFTDRINK: modern); the others leave it out.
for _preset in PRESETS.values():
    _preset["modern_numbers"] = "modern" if _preset.get("season_2026") else None
del _preset
# b776-ai2: the CPU AI options are off in every preset (retail bytes); only a test recipe turns them on.
for _preset in PRESETS.values():
    _preset["cpu_qb_zone_windows"] = False
    _preset["cpu_qb_recheck"] = False
    _preset["cpu_qb_tiers"] = False
    _preset["db_ball_play"] = False
    _preset["db_dive_window"] = False  # b780-cv3: off in every preset (the report recommends the values)
# b779-gp1: CPU QB skill tiers (elite readers wait for clear windows, weak readers force throws): Noah 10/28 "I want the CPU
# to be more challenging ... Elite quarterbacks should be able to pick zones apart ... rookie quarterbacks are more likely to
# throw picks". EXPERIMENTAL / UNWITNESSED: on in Advanced and Experimental, off in Basic.
PRESETS["softdrink_advanced"]["cpu_qb_tiers"] = True
PRESETS["softdrink_experimental"]["cpu_qb_tiers"] = True
# b780 a-passer: CPU quarterbacks throw on time and check down (Ju3tinYT 10/14 and 10/29, PGaither84 9/04: backs in the
# flat, quicker CPU decisions, fewer coverage sacks). EXPERIMENTAL / UNWITNESSED: on in Advanced and Experimental (r1-cpu
# research recommendation), off in Basic.
for _preset in PRESETS.values():
    _preset["cpu_passer_iq"] = False
PRESETS["softdrink_advanced"]["cpu_passer_iq"] = True
PRESETS["softdrink_experimental"]["cpu_passer_iq"] = True
# b780 cv1: the man-coverage spin brake (coverage_trail's moving arrival brake) is on wherever Close pursuit recovery is
# on: Advanced and Experimental, the SOFTDRINK recipe's base (r5 research default; the spins are coverage_trail's own).
for _preset in PRESETS.values():
    _preset["coverage_hitch_brake"] = bool(_preset["coverage_trail"])
del _preset
# b777-qb3: QB accuracy is experimental and unwitnessed: on only in the experimental preset, the one the SOFTDRINK 2K28
# recipe builds from (Noah 10/20 asked for it in the next build).
for _preset in PRESETS.values():
    _preset["qb_accuracy"] = False
PRESETS["softdrink_experimental"]["qb_accuracy"] = True
# b776-pa2: full-length play art routes: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds
# from Experimental; Noah 10/18: "drags ... all the way across the screen ... go routes ... 20 plus yards").
for _preset in PRESETS.values():
    _preset["play_art_routes"] = False
PRESETS["softdrink_advanced"]["play_art_routes"] = True
PRESETS["softdrink_experimental"]["play_art_routes"] = True
del _preset
# b777-ol1: run blocking: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from
# Experimental; Noah 10/20 asked for better run blocking and more chunk runs); Basic keeps the retail bytes.
for _preset in PRESETS.values():
    _preset["run_blocking"] = False
PRESETS["softdrink_advanced"]["run_blocking"] = True
PRESETS["softdrink_experimental"]["run_blocking"] = True
del _preset
# b778-pr1: pass protection: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds from
# Experimental; holtbolt 10/24 reported the pass rush); Basic keeps the retail zero-delay bytes.
for _preset in PRESETS.values():
    _preset["pass_protection"] = False
PRESETS["softdrink_advanced"]["pass_protection"] = True
PRESETS["softdrink_experimental"]["pass_protection"] = True
del _preset
# b779-st1: pass rush stats: on in the Advanced and Experimental presets (with the honors page, whose fold rule
# should cover fields 96-127); Basic keeps the retail stats.
for _preset in PRESETS.values():
    _preset["pass_rush_stats"] = False
PRESETS["softdrink_advanced"]["pass_rush_stats"] = True
PRESETS["softdrink_experimental"]["pass_rush_stats"] = True
del _preset
# b780 p1-slide: protection calls: on in the Experimental preset (the SOFTDRINK 2K28 recipe builds from Experimental, so
# Noah plays it on the test disc first); Basic and Advanced keep the game's automatic slide (and L / R closing the menu).
for _preset in PRESETS.values():
    _preset["protection_calls"] = False
PRESETS["softdrink_experimental"]["protection_calls"] = True
# b780-mem1 (Noah 11/03: "I want everything we've found fixed in 80"): the intro skips itself when its director could not
# load (64 MB, and 128 MB without the early form), in every preset.
for _preset in PRESETS.values():
    _preset["intro_autoskip"] = True
del _preset
# b778-fo1: modern sideline catches (no force-out from 2008): a modern rule like overtime and the kick rules, so on in
# the Advanced and Experimental presets; Basic keeps the game in 2004 (the force-out catch of its time).
for _preset in PRESETS.values():
    _preset["modern_force_out"] = False
PRESETS["softdrink_advanced"]["modern_force_out"] = True
PRESETS["softdrink_experimental"]["modern_force_out"] = True
# b81 I18: the Front Office delegation flag restore is a retail bug fix with no rule change, so every preset gets it.
for _preset in PRESETS.values():
    _preset["front_office_delegation"] = True
del _preset
for _preset in PRESETS.values():  # b778-pg1: weekly progression is off until the combined layout has room (xs1)
    _preset["weekly_progression"] = False
del _preset
# b778-xs1: the Crib, Trophy Room only (Noah 10/22: "The only thing I want in the crib is the trophy room"): on in
# every SOFTDRINK preset; retail-style builds keep the Crib whole.
for _preset in PRESETS.values():
    _preset["crib_trophy_room"] = False
for _name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
    PRESETS[_name]["crib_trophy_room"] = True
del _preset, _name
# b778-pc3: the last-undefeated inbox story's standings setup.
for _name, _preset in PRESETS.items():
    _preset["inbox_standings"] = _name.startswith("softdrink_")
del _name, _preset
# b778-st2: rookie stars and career stars: a modern NFL feature like progression, so on in the Advanced and
# Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps retail draft classes.
for _preset in PRESETS.values():
    _preset["star_career"] = False
PRESETS["softdrink_advanced"]["star_career"] = True
PRESETS["softdrink_experimental"]["star_career"] = True
del _preset
# b778-rh1: rookie faces are experimental: on only in the Experimental preset (the SOFTDRINK 2K28 recipe builds from it).
for _preset in PRESETS.values():
    _preset["rookie_faces"] = False
PRESETS["softdrink_experimental"]["rookie_faces"] = True
del _preset
# b778-fa1: CPU clubs keep their stars when clearing cap room (franchise AI), on in Advanced and Experimental.
for _preset in PRESETS.values():
    _preset["star_retention"] = False
PRESETS["softdrink_advanced"]["star_retention"] = True
PRESETS["softdrink_experimental"]["star_retention"] = True
# b81 team building: needs-based CPU drafts and signings. It needs the draft AI and the franchise economy, so a stock
# preset turns it on only where the economy is on (coordinator 11/25, review N1: no stock build carries the "left out"
# note; none today). A recipe that turns the economy on names team building too (the release recipe turns on both).
for _preset in PRESETS.values():
    _preset["team_building"] = bool(_preset.get("franchise_economy")) and bool(_preset.get("draft_ai"))
# b778-pi1: franchise practice keeps injuries: on wherever the Coach's Desk Practice row (franchise_practice) is on.
for _preset in PRESETS.values():
    _preset["practice_injuries"] = bool(_preset.get("franchise_practice"))
del _preset
# b778-ai5: CPU ball carriers stay in bounds / QBs slide past the sticks (gameplay AI, like run blocking).
for _preset in PRESETS.values():
    _preset["cpu_ball_carriers"] = False
PRESETS["softdrink_advanced"]["cpu_ball_carriers"] = True
PRESETS["softdrink_experimental"]["cpu_ball_carriers"] = True
# b780 cv2-runner: CPU ball carrier vision rides on CPU ball carriers (gameplay AI); off in every preset until its
# emulator gate passes (see b77_session/reports/b780_cv2-runner_REPORT.md for the recommended preset values).
for _preset in PRESETS.values():
    _preset["cpu_runner_vision"] = False
# b778-kr1: return coverage pursuit angles (gameplay AI, like ball carriers).
for _preset in PRESETS.values():
    _preset["return_coverage"] = False
PRESETS["softdrink_advanced"]["return_coverage"] = True
PRESETS["softdrink_experimental"]["return_coverage"] = True
del _preset
# b780-cv5: speed separation on deep routes. b780-int (the coordinator's call for Noah, r5's rule): its emulator gate
# saw no live reductions in three tries, so every preset keeps 0 (installs nothing) until the gate passes; the slider
# stays in the Build tab, where 35 (``SOFTDRINK``, the strength the gate tests) is the suggested setting.
for _preset in PRESETS.values():
    _preset["speed_threshold"] = 0
# b780-cv7: receivers block for a scrambling QB: off in every preset until Noah plays it.
for _preset in PRESETS.values():
    _preset["scramble_blocking"] = False
del _preset
# b778-ee1: the alien prospect rides on rookie faces: the same preset.
for _preset in PRESETS.values():
    _preset["alien_prospect"] = False
PRESETS["softdrink_experimental"]["alien_prospect"] = True
# b82: Majestic 13 is on in the Experimental preset only (the SOFTDRINK 2K28 recipe builds from it). Off in Basic, which
# stays the 2004 game with gameplay fixes only (Noah, 9/16). Off in Advanced FOR NOW (coordinator 12/10, a holding
# position): Advanced has no 128 MB memory option, so its games run in the retail-size main heap, where the memory model
# counts a game at Majestic 13 in the two heaviest kits 60,800 bytes over the heaviest retail game and cannot say
# whether that fits; every game played there so far was on a build with the 128 MB memory option. It turns ON in
# Advanced once it passes in the game (an Advanced build with it ticked: the pregame intro in the two heaviest
# alternate kits, then a quarter of play, day and night). It can be ticked by hand in any preset; the Build tab says
# "untested without the 128 MB memory option" there. The franchise Super Bowl switch is off everywhere.
for _preset in PRESETS.values():
    _preset["majestic13"] = False
    _preset["majestic13_super_bowl"] = False
PRESETS["softdrink_experimental"]["majestic13"] = True
# b778-sc2: repair featured-player identity lookup in every SOFTDRINK preset.
for _preset in PRESETS.values():
    _preset["sportscenter_lineup"] = True
    _preset["backfield_cards"] = True
# integration round 3 (coordinator 12/10, preset byte-identity gate): Basic stays the 2004 game with retail presentation
# and only gameplay / logic fixes (Noah 9/16); the starting backfield cards are a presentation feature, so they leave
# Basic (no record of Noah asking for them there) and stay in Advanced and Experimental.
PRESETS["softdrink_basic"]["backfield_cards"] = False
# Beta 81 (Q62 redo, Noah 11/03 "Rest looks good"): the GAD player on gadget plays rides with the SPECIAL rows, which only
# the Experimental (standard 128 MB) preset turns on. Coordinator 11/20: on in that preset only when the full proof is
# clean, otherwise off there too (still selectable on the Build tab as an experimental option). This flag is that choice.
GADGET_PLAY_IN_STANDARD_PRESET = True
for _preset in PRESETS.values():
    _preset["gadget_play"] = GADGET_PLAY_IN_STANDARD_PRESET and bool(_preset.get("depth_chart_rows"))
# b778-dr1: the broadcast-paced franchise draft, on with the other SOFTDRINK franchise features (Advanced, Experimental).
for _preset in PRESETS.values():
    _preset["franchise_draft_clock"] = False
PRESETS["softdrink_advanced"]["franchise_draft_clock"] = True
PRESETS["softdrink_experimental"]["franchise_draft_clock"] = True
del _preset
# b778-pg2: the Player Progress screen is OFF in every preset. The native screen and weekly capture work, but the
# provisional save host (roster arena tail 0x8FCF4) is used by the running Front Office: the emulator froze the Front
# Office after the record was written (the same save decodes correctly offline and stays 720,044 bytes). A versioned
# franchise footer or an owned arena reserve is required before this can ship. The option stays available for tests.
for _preset in PRESETS.values():
    _preset["player_progress"] = False
# b778-pg3: the visibility-only half is safe (it is the pg2 control run): on in Advanced and
# Experimental, off in Basic. The snapshot half stays off until its footer has emulator proof.
for _preset in PRESETS.values():
    _preset["player_progress_visible"] = False
PRESETS["softdrink_advanced"]["player_progress_visible"] = True
PRESETS["softdrink_experimental"]["player_progress_visible"] = True
del _preset
# b780 j23 / b81 stream-history I08: franchise_history is derived from history_screen right below it
# (on in every preset that installs Team History: softdrink_advanced and softdrink_experimental; off in Basic
# and cleared at 64 MB by apply_preset).
# b778-cr1: the Player Contracts null-college crash guard is a safety fix, not a taste option: on in every preset.
for _preset in PRESETS.values():
    _preset["contract_college_guard"] = True
    _preset["load_user_team_guard"] = True  # b780 mc1: Franchise load with no human club (a retail crash path)
    _preset["save_list_type_guard"] = True  # b780 mc1: boot save list with a NULL save type (a retail crash path)
    _preset["show_block_guard"] = True  # b81 ot-crash: the show and the replay share one block (a retail crash path)
    # b780 c1 (wired at b780-int): the coach career counter fix is a records bug fix: on in every preset
    _preset["coach_career_fix"] = True
    # b780 hist1: the history pool fix is a 2004 bug fix (wrapped career totals, a stalled full pool): on in every preset
    _preset["history_pool"] = True
del _preset
# b778-cb1: cornerback tackle credit: on in the Advanced and Experimental presets (the SOFTDRINK 2K28 recipe builds
# from Experimental); Basic keeps the retail merge byte for byte.
for _preset in PRESETS.values():
    _preset["sim_cb_tackles"] = False
PRESETS["softdrink_advanced"]["sim_cb_tackles"] = True
PRESETS["softdrink_experimental"]["sim_cb_tackles"] = True
del _preset
# b779-sim2: short RB injuries in simulated franchise weeks, with the next healthy back taking the carries.
for _preset in PRESETS.values():
    _preset["sim_rb_injuries"] = False
PRESETS["softdrink_advanced"]["sim_rb_injuries"] = True
PRESETS["softdrink_experimental"]["sim_rb_injuries"] = True
del _preset
# b779-sim2 r4: scheduled-sim season realism, with a 16-byte hand-off state.
for _preset in PRESETS.values():
    _preset["sim_realism"] = False
PRESETS["softdrink_advanced"]["sim_realism"] = True
PRESETS["softdrink_experimental"]["sim_realism"] = True
del _preset
# b780-c6: the coaching carousel. EXPERIMENTAL: off in every preset until its emulator gate passes (see the c6 report).
for _preset in PRESETS.values():
    _preset["coach_carousel"] = False
# b780-j4: the franchise History screen, box scores and game log: on in Advanced and Experimental (with the honors
# option the Player Card gains the game log page); Basic keeps the retail ESPN.com and Schedule.
for _preset in PRESETS.values():
    _preset["history_screen"] = False
PRESETS["softdrink_advanced"]["history_screen"] = True
PRESETS["softdrink_experimental"]["history_screen"] = True
# b780 j23 / b81 stream-history I08: live franchise history and records (the extension footer) are ON in every
# preset that installs Team History (softdrink_advanced and softdrink_experimental; the SOFTDRINK 2K28 recipe builds
# from softdrink_experimental with the 128 MB roster heap), and OFF in Basic and 64 MB builds (apply_preset clears it).
for _preset in PRESETS.values():
    _preset["franchise_history"] = bool(_preset.get("history_screen"))
# b780-j1: Team Standings DIV / CONF / HOME / ROAD / STRK views (White and Black on the page): a late executable owner
# that changes nothing until the player presses a button, so Advanced and Experimental (the SOFTDRINK 2K28 recipe builds
# from Experimental) turn it on; Basic keeps the retail page byte for byte.
for _preset in PRESETS.values():
    _preset["standings_records"] = False
PRESETS["softdrink_advanced"]["standings_records"] = True
PRESETS["softdrink_experimental"]["standings_records"] = True
del _preset
# b780 b-clock: modern CPU clock management and its overtime window: on in the Advanced and Experimental presets (the
# SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps the retail clock decisions.
for _preset in PRESETS.values():
    _preset["cpu_clock2"] = False
    _preset["cpu_clock2_overtime"] = False
for _name in ("softdrink_advanced", "softdrink_experimental"):
    PRESETS[_name]["cpu_clock2"] = True
    # b780-int (coordinator's call for Noah): the overtime piece is censused and Unicorn-probed but never witnessed in
    # game, so it stays off in every preset until its emulator gate; the option itself is available in the Build tab.
    PRESETS[_name]["cpu_clock2_overtime"] = False
del _preset, _name
# b780-cv4: the defender catch snap limit is opt-in everywhere: it has Unicorn proof of the game's own selector but no
# emulator witness yet, so no preset turns it on (the report recommends Experimental once a witness passes).
for _preset in PRESETS.values():
    _preset["catch_snap_limit"] = False
# b780-p3: the audible panel button legend: off in Basic and Advanced, on in Experimental (the SOFTDRINK recipe).
for _preset in PRESETS.values():
    _preset["audible_legend"] = False
PRESETS["softdrink_experimental"]["audible_legend"] = True
del _preset
# b780 IR1: the Pro Bowl injured reserve guard (Q66) in every preset; modern injured reserve in Experimental (the
# SOFTDRINK 2K28 recipe builds from Experimental) and Advanced (both already take the scale-out; MEMORY below).
for _preset in PRESETS.values():
    _preset["injured_reserve_guard"] = True
    _preset["modern_injured_reserve"] = False
PRESETS["softdrink_advanced"]["modern_injured_reserve"] = True
PRESETS["softdrink_experimental"]["modern_injured_reserve"] = True
del _preset
# b778-sim1: the simulated-game pace fix is a stat correction, not a taste option: on in the Advanced and Experimental
# presets (the SOFTDRINK 2K28 recipe builds from Experimental). Basic keeps retail for purists.
for _preset in PRESETS.values():
    _preset["sim_stats"] = False
PRESETS["softdrink_advanced"]["sim_stats"] = True
PRESETS["softdrink_experimental"]["sim_stats"] = True
del _preset
# b780-c-release: quicker deep and rollout throws (a 10/29 player report: "Quicker QB release/throw time"; the short and
# medium release is already 1/3 s, so only the bomb and throw-on-the-run clips are sped up): on in the Advanced and
# Experimental presets (the SOFTDRINK 2K28 recipe builds from Experimental); Basic keeps the retail rates.
for _preset in PRESETS.values():
    _preset["quick_long_release"] = False
PRESETS["softdrink_advanced"]["quick_long_release"] = True
PRESETS["softdrink_experimental"]["quick_long_release"] = True
del _preset
# b779-df1: SOFTDRINK default options (7:00 quarters, 15:00 sim quarters, Chop Block on): Basic keeps the retail defaults.
for _preset in PRESETS.values():
    _preset["option_defaults"] = False
PRESETS["softdrink_advanced"]["option_defaults"] = True
PRESETS["softdrink_experimental"]["option_defaults"] = True
del _preset
# b778-sd4: modern LED clock digits are a presentation fix like the modern goalposts and the 2026 boards, so on in the
# Advanced and Experimental presets; Basic keeps the retail bulbs.
for _preset in PRESETS.values():
    _preset["modern_clock_led"] = False
PRESETS["softdrink_advanced"]["modern_clock_led"] = True
PRESETS["softdrink_experimental"]["modern_clock_led"] = True
del _preset
# b77-fr1: the 2026 fans are experimental and unwitnessed: on only in the experimental preset, the one the SOFTDRINK
# 2K28 recipe builds from (job's choice, recorded in the fr1 report; Noah asked for them on 2026-10-12).
for _preset in PRESETS.values():
    _preset["modern_fans"] = False
PRESETS["softdrink_experimental"]["modern_fans"] = True
del _preset
# b77-rf1: the 2025-26 officials are experimental and unwitnessed: on only in the experimental preset, the one the
# SOFTDRINK 2K28 recipe builds from (job's choice, recorded in the rf1 report; Noah: "the refs need updated").
for _preset in PRESETS.values():
    _preset["modern_officials"] = False
PRESETS["softdrink_experimental"]["modern_officials"] = True
del _preset
# b76-h1: historic teams in Quick Game are off in basic and advanced (a 2004 game keeps its menus).
for _preset in PRESETS.values():
    _preset["historic_teams_quick_game"] = False
    _preset["historic_rosters_2026"] = False
del _preset
# b775-ct1: classic teams (Noah 10/17: "add a few more classic teams ... with their proper stadium, uniforms, rosters,
# depth charts", for his next test disc): on in the experimental preset, the one the SOFTDRINK 2K28 recipe builds from.
# They only act where historic teams in Quick Game is on (the recipe turns that on).
for _preset in PRESETS.values():
    _preset["classic_teams"] = False
PRESETS["softdrink_experimental"]["classic_teams"] = True
del _preset
# b81-seamen: the Seamen's own crowd rides the preset that carries the classic teams.
for _preset in PRESETS.values():
    _preset["classic_crowd"] = False
PRESETS["softdrink_experimental"]["classic_crowd"] = True
del _preset
# b76-vb3 E1: the return blocking rule is Noah's feel test; off in every preset.
for _preset in PRESETS.values():
    _preset["kickoff_return_blocking"] = False
del _preset
# b76-m1: 25 more Anniversary moments are off in every preset until witnessed (the ultimate recipe turns them on).
for _preset in PRESETS.values():
    _preset["espn25_more_moments"] = False
    _preset["historic_stock_books"] = False
    _preset["espn25_named_previews"] = False
    _preset["espn25_era_rules"] = False
del _preset
# b76-k2: the jersey number kerning is experimental and unwitnessed: off in every preset.
for _preset in PRESETS.values():
    _preset["number_kerning"] = False
del _preset
# Only the standard SOFTDRINK simulator needs the expanded console heap.
for _preset in PRESETS.values():
    _preset["k128_memory"] = False
    _preset["k128_roster_heap"] = False
    _preset["k128_early"] = False
    _preset["sim_qb_injuries"] = None
    _preset["qb_room"] = None  # b81 qb34
    _preset["cpu_trades"] = None  # b81 trades-all (R6): unnamed in every preset, so it follows the quarterback option
del _preset
# b81 relrev M4: with 128 MB memory the Experimental preset takes the early form and the roster heap, as the standard release
# recipe (v10-sources-128 overrides) and every release build since beta 80 do. The late form alone is the setup Check my
# project warns about (nfl2k5_project_check "k128.early_off": the pregame intro's camera script no longer fits at
# retail-model stadiums), and a Build-tab Experimental disc would differ from the SOFTDRINK disc in memory layout.
PRESETS["softdrink_experimental"].update(k128_memory=True, k128_early=True, k128_roster_heap=True, sim_qb_injuries="realistic")
# b81 qb34 (C1): the Experimental preset leaves qb_room unnamed, so the room follows the injury option: Realistic
# where its needs are met, left out with a note where they are not (the 64 MB set, BN style) instead of refusing.
# b77-f4: letter grades in Franchise (Noah, 2026-10-07): Basic keeps the 2004 numbers; Modern and Experimental grade.
for _preset in PRESETS:
    PRESETS[_preset]["team_ratings"] = _preset in ("softdrink_advanced", "softdrink_experimental")

PRESETS["softdrink_basic"]["letter_grades"] = False
PRESETS["softdrink_advanced"]["letter_grades"] = True
PRESETS["softdrink_experimental"]["letter_grades"] = True
# b77 p9: the modern presets use the CPU decisions level Modern 2 (sourced fourth-down table, overtime branch, two-point chart,
# defensive coverage variety); Basic stays retail. Experimental and unwitnessed.
for _preset in (PRESETS["softdrink_advanced"], PRESETS["softdrink_experimental"]):
    _preset["cpu_money_downs"] = "modern2"
del _preset
# b77-f5: the Player Card honors page and the sourced award history: on in the modern presets (Modern and
# Experimental) like the other b77 Franchise features (the f4 and p9 briefs); Basic stays retail. F5's own brief
# names no preset, so this is the job's choice, not a recorded Noah decision.
PRESETS["softdrink_basic"]["honors_page"] = False
PRESETS["softdrink_advanced"]["honors_page"] = True
PRESETS["softdrink_experimental"]["honors_page"] = True
PRESETS["softdrink_basic"]["honors_history"] = ""
PRESETS["softdrink_advanced"]["honors_history"] = "builtin"
PRESETS["softdrink_experimental"]["honors_history"] = "builtin"
# vt1: the SOFTDRINK release includes the 2026 coach profiles; the Build toggle remains editable.
PRESETS["softdrink_experimental"]["coach_ai"] = True
# i4: hu1 authored the alphabet consumed by nm1; resolve it inside each installed bundle.
for _preset_values in PRESETS.values():
    _preset_values["indicator_names_folder"] = ""
    # nl1 (Noah, 2026-10-17: "let's go back to the old player name indicator"): every preset keeps the
    # retail label. The nm1 label stays available as indicator_names_style "scorebug" (add, don't replace).
    _preset_values["indicator_names_style"] = "retail"
# b776-sm1 (Noah, 2026-10-18, after the b775 video: "R1 last names: go back to retail"): every preset, advanced and
# experimental included, keeps the retail label. b775-int1 had put the SOFTDRINK presets on "retail_persistent", whose
# CONTROL edit at 0x7604A labels only human-controlled players, so R1's show-names stopped drawing everyone else.
# "retail_persistent" and "scorebug" stay selectable styles (add, don't replace).
# (The loop above already sets "retail" for every preset; nothing below overrides it.)
PRESETS["softdrink_experimental"]["indicator_names_folder"] = str(ROOT / "data/nfl2k5_indicator_names")
# The private FONT occupies the appended sprite scene, which the runtime pass creates.
PRESETS["softdrink_experimental"]["scorebug_runtime"] = True
PRESET_TITLES = {"softdrink_basic": "SOFTDRINK patch: basic (2004 game, just the 2K5 fixes)",
                 "softdrink_advanced": "SOFTDRINK patch: advanced (everything modern)",
                 "softdrink_experimental": "SOFTDRINK patch: experimental (advanced + widescreen + rough edges)"}


# b76-i1: Custom intro video is in no preset; choosing a preset clears a chosen movie.
for _preset_values in PRESETS.values():
    _preset_values.setdefault("custom_intro", "")
# b76-u4: the 2026 venue art is in no preset; choosing a preset clears a chosen art folder.
for _preset_values in PRESETS.values():
    _preset_values.setdefault("modern_venues_2026", "")
# b773-sb2: the user's Super Bowl logos folder is in no preset either; sb3: empty means the bundled real logos.
for _preset_values in PRESETS.values():
    _preset_values.setdefault("super_bowl_user_art", "")

# b76-z2: the xemu display-list stability fix is on in all three presets. It changes no gameplay
# and no picture: the GPU receives the same methods in the same order, only the place where
# xemu's pusher waits for the list-release callback moves into the ring. It fits "basic" (the
# fixes a 2K5 update would have shipped) as a crash fix for the runtime most players use.
for _preset_values in PRESETS.values():
    _preset_values["xemu_display_list_fix"] = True
    # b76-dn: allocation failure is a skipped resource, not an asynchronous read into NULL.
    _preset_values["resource_load_guard"] = True
    # b777-st1: the retail disc loader thread could suspend itself just after a read was posted and never wake
    # (endless LOADING card). Its idle now waits 1 ms and re-checks instead; same states, same reads.
    _preset_values["loader_wakeup_fix"] = True
    # b777-rb2 (Noah 10/20: "rename halfback to running back (RB) everywhere"): display text only.
    _preset_values["rb_rename"] = True
    # b778-pg2 (Noah 10/22: "the crib in my NFL should be renamed to Trophy Room"): display text only.
    _preset_values["trophy_room"] = True
    # b77-k1: typing space, period, apostrophe and hyphen in player names changes no gameplay; it is a Create/Edit Player
    # fix that every build should carry (real rosters already hold all four).
    _preset_values["name_keyboard"] = True


def apply_preset(plan: BuildPlan, name: str) -> BuildPlan:
    """Return a copy of ``plan`` with the named preset's toggles set (source/target/name kept)."""

    if name not in PRESETS:
        raise KeyError(f"unknown preset {name!r}; choose from {sorted(PRESETS)}")
    values = dict(asdict(plan))
    values["commentary"] = list(plan.commentary)
    values.update(PRESETS[name])
    if plan.console_memory == 64:
        values["backfield_cards"] = False
        values["gadget_play"] = False
        values["sim_qb_injuries"] = None
        values["qb_room"] = None  # b81 qb34: 128 MB standard only
        values["modern_numbers"] = False  # b81 modern numbers (review M1): its page is in the 128 MB scale-out pool
        values["helmet_side_numbers"] = False  # b81 #43 ruling 2: its fixed page tops the 128 MB scale-out pool
        values["classic_crowd"] = False        # b81 #43 ruling 2: likewise (the two cost 356 KB at 64 MB, NRG s37)
        values["team_building"] = False        # b81 #45 F1: its seven resident pages top the 128 MB scale-out pool
        values["franchise_history"] = False    # b81 stream-history I08: live history footer needs the 128 MB heap
        values["front_office_delegation"] = False   # integrator r3: I18's owner forces the scale-out at 64 MB (+196 KB)
        # b82 (coordinator 12/10): Majestic 13 has not been run at 64 MB, so a 64 MB preset, and a 64 MB recipe that
        # does not name it, leave it off; a recipe or the user can still turn it on (nfl2k5_console_memory.UNTESTED_64)
        values["majestic13"] = False
        values["majestic13_super_bowl"] = False
        values["cpu_trades"] = None  # b81 trades-all: 128 MB standard only
        values["k128_memory"] = False
        values["k128_early"] = False         # b81 relrev M4: both need 128 MB memory
        values["k128_roster_heap"] = False
    values["modern_naming"] = tt.modern_naming_patch.preset_enabled(name.removeprefix("softdrink_"))
    if not values.get("name"):
        values["name"] = PRESET_TITLES[name]
    return BuildPlan(**values)


def _espn25_rosters_available() -> bool:
    module = _core_module("nfl2k5_espn25_rosters")
    if module is None:
        return False
    try:
        module.dataset()  # a missing or changed manifest/CSV disables the row
    except Exception:  # noqa: BLE001
        return False
    return True


def _team_names_available() -> bool:
    module = _core_module("nfl2k5_team_names_2026")
    try:
        return module is not None and bool(module.manifest()["teams"])
    except (OSError, ValueError):
        return False


def _espn_marks_available(marks_pack=None) -> bool:
    module = _core_module("nfl2k5_espn_marks")
    return module is not None and module.available(marks_pack)  # the pins and the shipped art must agree


def _espn_wipes_boards_available(marks_pack=None) -> bool:  # b76-p2
    module = _core_module("nfl2k5_espn_wipes_boards")
    return module is not None and module.available(marks_pack)  # the pins and the shipped art must agree


def _kick_meter_available() -> bool:  # b76-km
    module = _core_module("nfl2k5_kick_meter_2026")
    return module is not None and module.available()  # the pins, the art and the geometry must agree


def _cpu_ai_preflight(plan: "BuildPlan", source: Path, progress) -> None:
    """b776-ai2: refuse a source whose CPU AI sites are foreign or carry a different selection, before any write."""
    reads, ball = _core_module("nfl2k5_cpu_qb_reads"), _core_module("nfl2k5_db_ball_play")
    if (plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers) and reads is None or plan.db_ball_play and ball is None:
        raise ValueError("The CPU AI options are not available in this installation.")
    progress("Checking the CPU passing and coverage code for the CPU AI options", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The CPU AI options cannot read default.xbe: {exc}") from exc
    if plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers:
        settings = reads.read_settings(payload)
        wanted = (plan.cpu_qb_zone_windows or plan.cpu_qb_tiers, plan.cpu_qb_recheck, plan.cpu_qb_tiers)
        if settings["status"] == "foreign" or (settings["status"] == "applied"
                                               and (settings["zone_windows"], settings["recheck"], settings["tiers"]) != wanted):
            raise ValueError("The CPU quarterback code in this source is not retail or this selection of the CPU QB "
                             "options. Turn them off or rebuild from a supported USA source.")
    if plan.db_ball_play and ball.status(payload) == "foreign":
        raise ValueError("The pass-reaction code in this source is not retail or Defenders break on the thrown ball. "
                         "Turn it off or rebuild from a supported USA source.")


@_core_step("cpu_ai")
def _apply_cpu_ai(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b776-ai2: install the selected CPU AI owners on the built default.xbe and read them back."""
    reads, ball = _core_module("nfl2k5_cpu_qb_reads"), _core_module("nfl2k5_db_ball_play")
    progress("CPU AI: quarterback reads and defenders playing the ball", 0, 0)
    payload = _xbe_bytes(target)
    if plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers:
        payload, qb_receipt = reads.apply(payload, zone_windows=plan.cpu_qb_zone_windows or plan.cpu_qb_tiers,
                                          recheck=plan.cpu_qb_recheck, tiers=plan.cpu_qb_tiers)
        receipt["steps"].append({"step": "cpu_qb_reads", **{k: v for k, v in qb_receipt.items() if k != "reservations"}})
    if plan.db_ball_play:
        payload, ball_receipt = ball.apply(payload)
        receipt["steps"].append({"step": "db_ball_play", **{k: v for k, v in ball_receipt.items() if k != "reservations"}})
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload:
        raise RuntimeError("CPU AI: the written default.xbe does not read back")
    if plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers:
        settings = reads.read_settings(final)
        if (settings["status"], settings.get("zone_windows"), settings.get("recheck"), settings.get("tiers")) != (
                "applied", plan.cpu_qb_zone_windows or plan.cpu_qb_tiers, plan.cpu_qb_recheck, plan.cpu_qb_tiers):
            raise RuntimeError("CPU QB reads: the output does not read back as the selected options")
        receipt["result"]["cpu_qb_zone_windows"] = "applied" if plan.cpu_qb_zone_windows or plan.cpu_qb_tiers else "retail"
        receipt["result"]["cpu_qb_recheck"] = "applied" if plan.cpu_qb_recheck else "retail"
        receipt["result"]["cpu_qb_tiers"] = "applied" if plan.cpu_qb_tiers else "retail"
    if plan.db_ball_play:
        if ball.status(final) != "applied":
            raise RuntimeError("Defenders break on the thrown ball: the output does not read back as applied")
        receipt["result"]["db_ball_play"] = "applied"


def _qb_accuracy_preflight(source: Path, progress) -> None:
    """b777-qb3: refuse a source whose pass accuracy routine is foreign, before any write."""
    accuracy = _core_module("nfl2k5_qb_accuracy")
    if accuracy is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Accurate short throws is not available in this installation.")
    progress("Checking the pass accuracy code for accurate short throws", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Accurate short throws cannot read default.xbe: {exc}") from exc
    if accuracy.status(payload) == "foreign":
        raise ValueError("The pass accuracy code in this source is not retail or Accurate short throws. Turn it off or "
                         "rebuild from a supported USA source.")


def _run_blocking_preflight(source: Path, progress) -> None:
    """fx1 (review pr68 nit): refuse a source whose run-blocking sites are foreign, before any write (as qb3 does)."""
    module = _core_module("nfl2k5_run_blocking")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Run blocking is not available in this installation.")
    progress("Checking the blocking code for run blocking", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Run blocking cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The blocking code in this source is not retail or Run blocking. Turn it off or "
                         "build from your unmodified retail dump.")


def _pass_protection_preflight(source: Path, progress) -> None:
    """b778-pr1: refuse a source whose pass-protection site is foreign, before any write."""
    module = _core_module("nfl2k5_pass_protection")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Pass protection is not available in this installation.")
    progress("Checking the blocking code for pass protection", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Pass protection cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The blocking code in this source is not retail or Pass protection. Turn it off or "
                         "build from your unmodified retail dump.")


def _cpu_passer_iq_preflight(source: Path, progress) -> None:
    """b780 a-passer: refuse a source whose CPU passer code is foreign, before any write."""
    module = _core_module("nfl2k5_cpu_passer_iq")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("CPU quarterbacks throw on time is not available in this installation.")
    progress("Checking the CPU passing code for CPU quarterbacks throw on time", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"CPU quarterbacks throw on time cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The CPU passing code in this source is not retail or CPU quarterbacks throw on time. Turn it "
                         "off or build from your unmodified retail dump.")


def _intro_autoskip_preflight(source: Path, progress) -> None:
    """b780-mem1: refuse a source whose pregame intro update or skip code is foreign, before any write."""
    module = _core_module("nfl2k5_intro_autoskip")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("The intro auto-skip is not available in this installation.")
    progress("Checking the pregame intro code for the intro auto-skip", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The intro auto-skip cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The pregame intro code in this source is not retail or the intro auto-skip. Turn it off "
                         "or build from your unmodified retail dump.")


def _protection_calls_preflight(source: Path, progress) -> None:
    """b780 p1-slide: refuse a source whose slide call or at-line audible code is foreign, before any write."""
    module = _core_module("nfl2k5_protection_calls")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Protection calls are not available in this installation.")
    progress("Checking the blocking and audible code for protection calls", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Protection calls cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The blocking or audible code in this source is not retail or Protection calls. Turn it off "
                         "or build from your unmodified retail dump.")


def _pass_rush_stats_preflight(source: Path, progress) -> None:
    """b779-st1: refuse a source whose pass rush, sack log, commit or Player Card sites are foreign, before any write."""
    module = _core_module("nfl2k5_pass_rush_stats")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Pass rush stats is not available in this installation.")
    progress("Checking the pass rush and Player Card code for pass rush stats", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Pass rush stats cannot read default.xbe: {exc}") from exc
    state = module.status(payload)
    if state == "previous":
        raise ValueError("Pass rush stats on this disc need a new build from your unmodified retail disc.")
    if state == "foreign":
        raise ValueError("The pass rush or Player Card code in this source is not retail or Pass rush stats. Turn it "
                         "off or build from your unmodified retail dump.")


def _force_out_preflight(source: Path, progress) -> None:
    """b778-fo1: refuse a source whose sideline catch ruling is foreign, before any write (as qb3 does)."""
    module = _core_module("nfl2k5_force_out")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Modern sideline catches is not available in this installation.")
    progress("Checking the sideline catch ruling for modern sideline catches", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Modern sideline catches cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The sideline catch code in this source is not retail or Modern sideline catches. Turn it off "
                         "or build from your unmodified retail dump.")


def _front_office_delegation_preflight(source: Path, progress) -> None:
    """b81 I18: refuse a source whose Front Office delegation branches are foreign, before any write."""
    module = _core_module("nfl2k5_front_office_delegation")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Front Office delegation restore is not available in this installation.")
    progress("Checking the Front Office delegation branches", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Front Office delegation restore cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The Front Office delegation code in this source is not retail or the restore owner. Turn it "
                         "off or build from your unmodified retail dump.")


def _practice_injuries_preflight(source: Path, progress) -> None:
    """b778-pi1: refuse a source whose practice injury handling is foreign, before any write (as fo1 does)."""
    module = _core_module("nfl2k5_practice_injuries")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Franchise practice injuries is not available in this installation.")
    progress("Checking the practice injury handling", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Franchise practice injuries cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The practice injury code in this source is not retail or Franchise practice injuries. Turn "
                         "it off or build from your unmodified retail dump.")
def _draft_clock_preflight(source: Path, progress) -> None:
    """b778-dr1: refuse a source whose franchise draft step is foreign, before any write (as fo1 does)."""
    module = _core_module("nfl2k5_draft_clock")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("The franchise draft clock is not available in this installation.")
    progress("Checking the franchise draft screen for the draft clock", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The franchise draft clock cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The franchise draft code in this source is not retail or the draft clock. Turn it off or "
                         "build from your unmodified retail dump.")


# fx1: plan options that append a late allocator owner (nfl2k5_xbe_space.LATE_OWNERS) to an installed executable.
_LATE_OWNER_OPTIONS = (
    ("nfl2k5_letter_grades", "Letter grades", lambda p: p.letter_grades),
    ("nfl2k5_letter_grades_progress", "Letter grades", lambda p: p.letter_grades),
    ("nfl2k5_honors", "Honors page", lambda p: p.honors_page),
    ("nfl2k5_champions", "Honors page", lambda p: p.honors_page),  # b779-hn1: installed with the honors owner
    ("nfl2k5_awards", "Honors page", lambda p: p.honors_page),  # b81 awards: installed with the honors owner (fixed page)
    ("nfl2k5_coach_ai", "Automatic coach AI", lambda p: p.coach_ai),
    ("nfl2k5_moment_coaches", "25 more Anniversary moments", lambda p: p.espn25_more_moments),
    ("nfl2k5_moment_context", "25 more Anniversary moments", lambda p: p.espn25_more_moments),
    ("nfl2k5_team_ratings", "Modern team ratings", lambda p: p.team_ratings),
    ("nfl2k5_modern_numbers", "Modern jersey numbers", lambda p: _modern_numbers_level(p) == "modern"),  # b81
    ("nfl2k5_classic_teams", "Classic teams", lambda p: p.classic_teams and p.historic_teams_quick_game),
    ("nfl2k5_classic_crowd", "Classic team crowds",   # b81-seamen: its fixed page
     lambda p: p.classic_crowd and p.classic_teams and p.historic_teams_quick_game),
    ("nfl2k5_hair_styles", "Hair styles", lambda p: p.hair_styles),
    ("nfl2k5_helmet_side_numbers", "Helmet side numbers", lambda p: p.helmet_side_numbers),  # b81 helmet-sides
    ("nfl2k5_cpu_qb_reads", "CPU QB reads", lambda p: p.cpu_qb_zone_windows or p.cpu_qb_recheck or p.cpu_qb_tiers),
    ("nfl2k5_db_ball_play", "Defender ball play", lambda p: p.db_ball_play),
    ("nfl2k5_dive_window", "Defenders leap only for balls they can reach", lambda p: p.db_dive_window),  # b780-cv3
    ("nfl2k5_play_art_routes", "Play art: full-length routes", lambda p: p.play_art_routes),
    ("nfl2k5_team_number_scale", "Jersey number sizes", lambda p: bool(p.team_number_scale)),
    ("nfl2k5_run_blocking", "Run blocking", lambda p: p.run_blocking),
    ("nfl2k5_pass_protection", "Pass protection", lambda p: p.pass_protection),  # b778-pr1
    ("nfl2k5_pass_rush_stats", "Pass rush stats", lambda p: p.pass_rush_stats),  # b779-st1
    ("nfl2k5_protection_calls", "Protection calls", lambda p: p.protection_calls),  # b780 p1-slide
    ("nfl2k5_intro_autoskip", "Intro auto-skip", lambda p: p.intro_autoskip),  # b780-mem1
    ("nfl2k5_qb_accuracy", "Accurate short throws", lambda p: p.qb_accuracy),
    ("nfl2k5_formation_art_spacing", "Play art: icon spacing", lambda p: p.play_art_routes),  # b777-tp1
    ("nfl2k5_force_out", "Modern sideline catches", lambda p: p.modern_force_out),  # b778-fo1
    ("nfl2k5_front_office_delegation", "Front Office flag restore", lambda p: p.front_office_delegation),  # b81 I18
    ("nfl2k5_module_loader", "On-demand Career Home", lambda p: p.module_loader),  # b778-xs1
    ("nfl2k5_practice_injuries", "Franchise practice injuries", lambda p: p.practice_injuries),  # b778-pi1
    ("nfl2k5_ball_carrier_ai", "CPU ball carriers", lambda p: p.cpu_ball_carriers),  # b778-ai5
    ("nfl2k5_star_retention", "CPU clubs keep their stars", lambda p: p.star_retention),  # b778-fa1
    ("nfl2k5_team_building", "CPU team building", lambda p: p.team_building),  # b81 team building
    ("nfl2k5_star_career", "Rookie and career stars", lambda p: p.star_career),  # b778-st2
    ("nfl2k5_draft_clock", "Franchise draft clock", lambda p: p.franchise_draft_clock),  # b778-dr1
    ("nfl2k5_weekly_progression", "Weekly player progression", lambda p: p.weekly_progression),  # b778-pg1
    ("nfl2k5_player_progress_screen", "Player Progress screen", lambda p: p.player_progress or p.player_progress_visible),  # b778-pg2/pg3
    ("nfl2k5_sim_cb_tackles", "Cornerback tackle credit", lambda p: p.sim_cb_tackles),  # b778-cb1
    ("nfl2k5_sim_rb_injuries", "Simulated RB short injuries", lambda p: p.sim_rb_injuries),  # b779-sim2
    ("nfl2k5_sim_realism", "Simulated season realism", lambda p: p.sim_realism),  # b779-sim2 r4
    ("nfl2k5_sim_outcomes", "Simulated season realism", lambda p: p.sim_realism),  # b81 game outcomes (fixed page)
    ("nfl2k5_sim_outcomes_r3", "Simulated season realism", lambda p: p.sim_realism),  # b81 R3-1..R3-3 late-pool helper
    ("nfl2k5_sim_qb_injuries", "Simulated injuries (all positions)", lambda p: p.sim_qb_injuries in ("realistic", "custom")),
    ("nfl2k5_qb_room", "Quarterback room rules", lambda p: _qb_room_level(p) == "realistic"),  # b81 qb34
    ("nfl2k5_cpu_trades", "Computer trades at every position",
     lambda p: _cpu_trades_plan(p)[0] == "realistic"),  # b81 trades-all (R6)
    ("nfl2k5_coach_carousel", "Coaching carousel", lambda p: p.coach_carousel),  # b780-c6
    ("nfl2k5_history_screen", "Franchise History screen", lambda p: p.history_screen),  # b780-j4
    ("nfl2k5_standings_records", "Team Standings records", lambda p: p.standings_records),  # b780-j1
    ("nfl2k5_cpu_clock2", "Modern CPU clock management", lambda p: p.cpu_clock2),  # b780 b-clock
    ("nfl2k5_audible_legend", "Audible panel legend", lambda p: _audible_panel_choice(p) is not None),  # b780-p3
    ("nfl2k5_lineup_roles", "SPECIAL situational roles (3DRB, GAD, fullback)", lambda p: p.depth_chart_rows),  # b780 sub1
    ("nfl2k5_injured_reserve", "Modern injured reserve", lambda p: p.modern_injured_reserve or p.injured_reserve_guard),  # b780 IR1
    ("nfl2k5_clock_led", "Modern clock digits", lambda p: p.modern_clock_led),  # b778-sd4
    ("nfl2k5_return_coverage", "Return coverage pursuit angles", lambda p: p.return_coverage),  # b778-kr1
    ("nfl2k5_catch_snap_limit", "Defender catch snap limit", lambda p: p.catch_snap_limit),  # b780-cv4
    ("nfl2k5_preseason_warning", "2026 franchise economy", lambda p: p.franchise_economy),  # b779-rc1: the warned flag
    ("nfl2k5_franchise_footer", "Franchise history and records", lambda p: p.franchise_history),  # b780 j23
    ("nfl2k5_history", "Franchise history and records", lambda p: p.franchise_history),  # b780 j23
    ("nfl2k5_cpu_passer_iq", "CPU quarterbacks throw on time", lambda p: p.cpu_passer_iq),  # b780 a-passer
    ("nfl2k5_runner_vision", "CPU ball carrier vision", lambda p: p.cpu_runner_vision),  # b780 cv2-runner
    ("nfl2k5_speed_threshold", "Speed separation", lambda p: bool(p.speed_threshold)),  # b780-cv5
    ("nfl2k5_scramble_blocking", "Receivers block for a scrambling QB", lambda p: p.scramble_blocking),  # b780-cv7
)
_REBUILD_HINT = " Build from your unmodified retail dump instead."



def _star_career_preflight(source: Path, progress) -> None:
    """b778-st2: refuse a source whose class generator, aging loop or overall/stat code is foreign, before any write."""
    module = _core_module("nfl2k5_star_career")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Rookie and career stars is not available in this installation.")
    progress("Checking the draft class generator and offseason code for stars", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Rookie and career stars cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The draft class generator, the Preseason aging loop or the overall/stat code in this source "
                         "is not retail or Rookie and career stars. Turn it off or rebuild from a supported USA source.")


def _ball_carrier_preflight(source: Path, progress) -> None:
    """b778-ai5: refuse a source whose ball-carrier AI code is foreign, before any write."""
    module = _core_module("nfl2k5_ball_carrier_ai")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("CPU ball carriers is not available in this installation.")
    progress("Checking the ball-carrier AI for CPU ball carriers", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"CPU ball carriers cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The ball-carrier AI code in this source is not retail or CPU ball carriers. Turn it off "
                         "or build from your unmodified retail dump.")


def _runner_vision_preflight(source: Path, progress) -> None:
    """b780 cv2-runner: refuse a source whose ball-carrier push routine or its call is foreign, before any write."""
    module = _core_module("nfl2k5_runner_vision")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("CPU ball carrier vision is not available in this installation.")
    progress("Checking the ball-carrier steering for CPU ball carrier vision", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"CPU ball carrier vision cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The ball-carrier steering code in this source is not retail or CPU ball carrier vision. Turn "
                         "it off or build from your unmodified retail dump.")


def _scramble_blocking_preflight(source: Path, progress) -> None:
    """b780-cv7: refuse a source whose AI tick or block installer code is foreign, before any write."""
    module = _core_module("nfl2k5_scramble_blocking")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Receivers block for a scrambling QB is not available in this installation.")
    progress("Checking the blocking AI for scramble blocking", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Scramble blocking cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The AI tick or the block installer in this source is not retail or scramble blocking. "
                         "Turn it off or build from your unmodified retail dump.")


def _return_coverage_preflight(source: Path, progress) -> None:
    """b778-kr1: refuse a source whose return-coverage AI code is foreign, before any write."""
    module = _core_module("nfl2k5_return_coverage")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Return coverage pursuit angles is not available in this installation.")
    progress("Checking the pursuit AI for return coverage", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Return coverage cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The pursuit AI code in this source is not retail or return coverage. Turn it off "
                         "or build from your unmodified retail dump.")


def _speed_threshold_preflight(plan: "BuildPlan", source: Path, progress) -> None:
    """b780-cv5: refuse, before any write, a source whose speed code is foreign or that already carries another strength."""
    module = _core_module("nfl2k5_speed_threshold")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Speed separation is not available in this installation.")
    progress("Checking the speed code for speed separation", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Speed separation cannot read default.xbe: {exc}") from exc
    state = module.status(payload)
    if state == "foreign":
        raise ValueError("The speed code in this source is not retail or Speed separation. Turn it off "
                         "or build from your unmodified retail dump.")
    if state == "applied":
        installed = module.verify(payload)["value"]
        if installed != plan.speed_threshold:
            raise ValueError(f"This disc already has Speed separation set to {installed}. The strength cannot be "
                             f"changed in place: build from your unmodified retail dump to use {plan.speed_threshold}.")



def _star_retention_preflight(source: Path, progress) -> None:
    """b778-fa1: refuse a source whose veteran cap cut is foreign, before any write (as fo1 does)."""
    module = _core_module("nfl2k5_star_retention")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("CPU clubs keep their stars is not available in this installation.")
    progress("Checking the CPU veteran cap cut for CPU clubs keep their stars", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"CPU clubs keep their stars cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The CPU veteran cap cut in this source is not retail or CPU clubs keep their stars. Turn it "
                         "off or build from your unmodified retail dump.")





def _alien_prospect_preflight(plan, source: Path, is_image: bool, progress) -> None:
    """b778-ee1: the alien prospect needs rookie faces (his portrait joins its record), a disc image, the art and the
    retail generator, builder and face-record bytes."""
    if not plan.rookie_faces:
        raise ValueError("The alien prospect needs Rookie faces (his draft headshot joins its portrait record). Turn on "
                         "Rookie faces or turn off the alien prospect.")
    if not is_image:
        raise ValueError("The alien prospect adds face files to the disc archive: build from a disc image (.iso).")
    if not _alien_prospect_available():
        raise ValueError("The alien prospect is not available in this installation (its art is missing).")
    module = _core_module("nfl2k5_alien_prospect")
    progress("Checking the draft class generator for the alien prospect", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The alien prospect cannot read default.xbe: {exc}") from exc
    if module.xbe_status(payload) != "retail":
        raise ValueError("The draft class generator or the player builder in this source is not retail (an earlier "
                         "build added the alien prospect or something else changed it)." + _REBUILD_HINT)


def _rookie_faces_preflight(source: Path, is_image: bool, progress) -> None:
    """b778-rh1: rookie faces need a disc image, the bank data and the retail class-generator bytes."""
    if not is_image:
        raise ValueError("Rookie faces adds portrait files to the disc archive: build from a disc image (.iso).")
    if not _rookie_faces_available():
        raise ValueError("Rookie faces is not available in this installation (its face bank is missing).")
    module = _core_module("nfl2k5_rookie_faces")
    progress("Checking the draft class generator for rookie faces", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Rookie faces cannot read default.xbe: {exc}") from exc
    if module.xbe_status(payload) != "retail":
        raise ValueError("The draft class generator in this source is not retail (an earlier build added rookie faces "
                         "or something else changed it)." + _REBUILD_HINT)




def _rebuild_refusals(plan: "BuildPlan", source: Path, is_image: bool, progress) -> None:
    """fx1 (reviews pr67 #4, pr68 #1-#3, #5): refuse, before any write, a source that an earlier Studio build made
    when this release would only refuse it after every step had run. A retail dump never reaches a check: its
    executable is not a sealed scale-out image."""
    space = _core_module("nfl2k5_xbe_space")
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError):
        return
    if space is None or not space.is_scaleout(payload):
        return
    progress("Checking what an earlier build left on this disc", 0, 0)
    if plan.letter_grades:
        grades, attributes = _core_module("nfl2k5_letter_grades"), _core_module("nfl2k5_letter_grades_attributes")
        if (grades is not None and attributes is not None and grades.status(payload) == "applied"
                and attributes.status(payload) == "foreign"):
            raise ValueError("This disc carries an older Letter grades revision (rating screens graded) that this "
                             "release cannot update in place." + _REBUILD_HINT)
    if plan.espn25_named_previews:
        venues = _core_module("nfl2k5_moment_venues")
        if venues is not None and venues.status(payload) in ("previous", "legacy"):
            raise ValueError("This disc carries an older Historical Anniversary venue names revision." + _REBUILD_HINT)
        ball = _core_module("nfl2k5_era_ball")
        if is_image and ball is not None and not ball.enabled() and ball.image_status(source) != "retail":
            raise ValueError("This disc was built with the era ball, which this release no longer installs and "
                             "cannot take out again." + _REBUILD_HINT)
    try:
        _grown, _special, current = space._validate(payload)
        taken = {(owner, kind) for owner, kind, _size, _align in current}
        new, names = [], []
        for owner, label, wanted in _LATE_OWNER_OPTIONS:
            module = _core_module(owner)
            if not wanted(plan) or module is None:
                continue
            rows = [r for r in getattr(module, "REQUESTS", ()) if r[0] == owner and (r[0], r[1]) not in taken]
            if rows:
                new.extend(rows)
                taken.update((r[0], r[1]) for r in rows)
                names.append(label)
        if not new:
            return
        before = space._scale_allocations(current)
        after = space._scale_allocations(space._requests(list(current) + new))
    except (ValueError, KeyError, TypeError, AttributeError):
        return  # the owners' own checks report anything else, as before
    moved = sorted({row["owner"] for row in before if row not in after and row["owner"] != space.DIRECTORY_OWNER})
    if moved:
        raise ValueError(f"This disc was built earlier without {', '.join(dict.fromkeys(names))}; adding it now "
                         f"would move code an earlier build placed ({', '.join(moved)})." + _REBUILD_HINT)


@_core_step("qb_accuracy")
def _apply_qb_accuracy(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b777-qb3: install the QB accuracy owner, the last late allocator owner, and read it back."""
    if not plan.qb_accuracy:
        return
    accuracy = _core_module("nfl2k5_qb_accuracy")
    if accuracy is None:
        raise RuntimeError("Accurate short throws needs nfl2k5_qb_accuracy.")
    progress("Passing: accurate short throws and throws on the run", 0, 0)
    payload, accuracy_receipt = accuracy.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or accuracy.status(final) != "applied":
        raise RuntimeError("Accurate short throws: the output does not read back as applied")
    receipt["steps"].append({"step": "qb_accuracy", **{k: v for k, v in accuracy_receipt.items() if k != "reservations"}})
    receipt["result"]["qb_accuracy"] = "applied"


@_core_step("formation_art_spacing")
def _apply_formation_art_spacing(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b777-tp1: the play-call formation art icon spacing owner (part of the play art option), the last late
    allocator owner; only how the diagrams draw the icons changes."""
    if not plan.play_art_routes:
        return
    module = _core_module("nfl2k5_formation_art_spacing")
    if module is None:
        raise RuntimeError("Play art icon spacing needs nfl2k5_formation_art_spacing.")
    progress("Play art: spacing the formation icons", 0, 0)
    payload, spacing_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Play art icon spacing: the output does not read back as applied")
    receipt["steps"].append({"step": "formation_art_spacing", **{k: v for k, v in spacing_receipt.items()
                                                                 if k not in ("reservations", "edits")}})
    receipt["result"]["formation_art_spacing"] = "applied"


@_core_step("inbox_standings")
def _apply_inbox_standings(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    if not plan.inbox_standings:
        return
    module = _core_module("nfl2k5_inbox_standings")
    if module is None:
        raise RuntimeError("Inbox standings needs nfl2k5_inbox_standings.")
    progress("Repairing the inbox standings table", 0, 0)
    patched, detail = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, patched)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Inbox standings did not read back as applied")
    receipt["steps"].append({"step": "inbox_standings", **detail})
    receipt["result"]["inbox_standings"] = "applied"


@_core_step("force_out")
def _apply_force_out(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-fo1: the modern sideline catch owner (no force-out from 2008), a late allocator owner."""
    if not plan.modern_force_out:
        return
    module = _core_module("nfl2k5_force_out")
    if module is None:
        raise RuntimeError("Modern sideline catches needs nfl2k5_force_out.")
    progress("Rules: modern sideline catches (no force-out)", 0, 0)
    payload, force_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Modern sideline catches: the output does not read back as applied")
    receipt["steps"].append({"step": "modern_force_out", **{k: v for k, v in force_receipt.items() if k != "reservations"}})
    receipt["result"]["modern_force_out"] = "applied"


@_core_step("front_office_delegation")
def _apply_front_office_delegation(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b81 I18: restore Auto Sign / Auto Sign and Cut after Front Office delegation, a late allocator owner."""
    if not plan.front_office_delegation:
        return
    module = _core_module("nfl2k5_front_office_delegation")
    if module is None:
        raise RuntimeError("Front Office delegation restore needs nfl2k5_front_office_delegation.")
    progress("Franchise: Front Office delegation restores your Auto Sign settings", 0, 0)
    payload, detail = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Front Office delegation restore: the output does not read back as applied")
    receipt["steps"].append({"step": "front_office_delegation", **{k: v for k, v in detail.items() if k != "reservations"}})
    receipt["result"]["front_office_delegation"] = "applied"


def _injured_reserve_preflight(source: Path, progress) -> None:
    """b780 IR1: refuse a source whose injured reserve routines are foreign, before any write."""
    module = _core_module("nfl2k5_injured_reserve")
    if module is None:
        raise ValueError("Modern injured reserve is not available in this installation.")
    progress("Checking the franchise injured reserve", 0, 0)
    if module.status(_xbe_bytes(source)) not in ("retail", "guard", "previous", "applied"):
        raise ValueError("The franchise injured reserve routines in this source are not retail. Build from an "
                         "unmodified retail dump.")


def _sim_rb_injuries_preflight(source: Path, progress) -> None:
    """b779-sim2: refuse a source whose week tick or carrier site is foreign, before any write."""
    module = _core_module("nfl2k5_sim_rb_injuries")
    if module is None:
        raise ValueError("Simulated RB short injuries is not available in this installation.")
    progress("Checking the franchise week for simulated RB injuries", 0, 0)
    state = module.status(_xbe_bytes(source))
    if state not in ("retail", "applied", "previous"):  # b780 hunt1: a v0.8 install is upgraded in place
        raise ValueError("The franchise week injury tick or the scheduled carrier site in this source is not "
                         "retail. Build from an unmodified retail dump.")


def _history_screen_preflight(source: Path, progress) -> None:
    """b780-j4: refuse a source whose ESPN.com rows, Schedule input or menu code is foreign, before any write."""
    module = _core_module("nfl2k5_history_screen")
    if module is None:
        raise ValueError("The franchise History screen is not available in this installation.")
    progress("Checking ESPN.com and the Schedule for the History screen", 0, 0)
    payload = _xbe_bytes(source)
    state = module.status(payload)
    if state == "previous":
        raise ValueError("This disc has an older Franchise History screen. Rebuild from your unmodified retail disc.")
    if state not in ("retail", "applied"):
        # b780 n8: name the first check that failed (for example an older MyCareer whose hook sits on the screen push)
        reason = module.refusal(payload) if hasattr(module, "refusal") else None
        raise ValueError("The ESPN.com menu, the Schedule input or the menu code in this source is not retail"
                         + (f" ({reason})" if reason else "") + ". Turn the History screen off or build from your "
                         "unmodified retail dump.")


def _dive_window_preflight(source: Path, progress) -> None:
    """b780-cv3: refuse a source whose ball-play decision is foreign, before any write."""
    module = _core_module("nfl2k5_dive_window")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Defenders leap only for balls they can reach is not available in this installation.")
    progress("Checking the defenders' ball-play decision for the dive window", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Defenders leap only for balls they can reach cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The defenders' ball-play decision in this source is not retail or this option. Turn it off "
                         "or build from your unmodified retail dump.")


def _sim_realism_preflight(source: Path, progress) -> None:
    """b779-sim2 r4: refuse a source whose sim realism sites are foreign, before any write."""
    module = _core_module("nfl2k5_sim_realism")
    if module is None:
        raise ValueError("Simulated season realism is not available in this installation.")
    progress("Checking the franchise simulator for season realism", 0, 0)
    state = module.status(_xbe_bytes(source))
    if state not in ("retail", "applied", "legacy"):
        raise ValueError("A scheduled-simulation site for season realism in this source is not retail. "
                         "Build from an unmodified retail dump.")


def _standings_records_preflight(source: Path, progress) -> None:
    """b780-j1: refuse a source whose Team Standings screen code is foreign, before any write."""
    module = _core_module("nfl2k5_standings_records")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Team Standings records is not available in this installation.")
    progress("Checking the Team Standings screen", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Team Standings records cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The Team Standings screen or a game routine it uses in this source is not retail or Team "
                         "Standings records. Turn it off or build from your unmodified retail dump.")


def _cpu_clock2_preflight(source: Path, progress) -> None:
    """b780 b-clock: refuse a source whose CPU clock routines are foreign, before any write."""
    module = _core_module("nfl2k5_cpu_clock2")
    if module is None:
        raise ValueError("Modern CPU clock management is not available in this installation.")
    progress("Checking the CPU clock decisions for modern clock management", 0, 0)
    state = module.status(_xbe_bytes(source))
    if state not in ("retail", "applied"):
        raise ValueError("A CPU clock routine (time needed, urgency, timeouts, snap timing, kneel or the late window) "
                         "in this source is not retail. Build from an unmodified retail dump.")


@_core_step("cpu_clock2")
def _apply_cpu_clock2(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 b-clock: modern CPU clock management, after every b779 late owner (LATE_OWNERS order)."""
    if not plan.cpu_clock2:
        return
    module = _core_module("nfl2k5_cpu_clock2")
    if module is None:
        raise RuntimeError("Modern CPU clock management needs nfl2k5_cpu_clock2.")
    progress("CPU clock management: modern clock rules", 0, 0)
    payload, clock_receipt = module.apply(_xbe_bytes(target), overtime=bool(plan.cpu_clock2_overtime))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.read_settings(final) != {"overtime": bool(plan.cpu_clock2_overtime)}:
        raise RuntimeError("Modern CPU clock management: the output does not read back as applied")
    receipt["steps"].append({"step": "cpu_clock2", **{k: v for k, v in clock_receipt.items() if k != "reservations"}})
    receipt["result"]["cpu_clock2"] = "applied"


def _catch_snap_limit_preflight(source: Path, progress) -> None:
    """b780-cv4: refuse a source whose catch selector code is foreign, before any write."""
    module = _core_module("nfl2k5_catch_snap_limit")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("The defender catch snap limit is not available in this installation.")
    progress("Checking the catch selector for the defender catch snap limit", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The defender catch snap limit cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The catch selector code in this source is not retail or the defender catch snap limit. "
                         "Turn it off or build from your unmodified retail dump.")


@_core_step("practice_injuries")
def _apply_practice_injuries(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-pi1: franchise practice keeps injuries, the last late allocator owner."""
    if not plan.practice_injuries:
        return
    module = _core_module("nfl2k5_practice_injuries")
    if module is None:
        raise RuntimeError("Franchise practice injuries needs nfl2k5_practice_injuries.")
    progress("Franchise: injured players sit out of practice", 0, 0)
    payload, injury_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Franchise practice injuries: the output does not read back as applied")
    receipt["steps"].append({"step": "practice_injuries", **{k: v for k, v in injury_receipt.items() if k != "reservations"}})
    receipt["result"]["practice_injuries"] = "applied"


@_core_step("ball_carriers")
def _apply_ball_carriers(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-ai5: CPU ball carriers stay in bounds / QBs slide past the sticks, the last late allocator owner."""
    if not plan.cpu_ball_carriers:
        return
    module = _core_module("nfl2k5_ball_carrier_ai")
    if module is None:
        raise RuntimeError("CPU ball carriers needs nfl2k5_ball_carrier_ai.")
    progress("CPU AI: ball carriers stay in bounds, QBs slide past the sticks", 0, 0)
    # b780 cv2-runner: with CPU ball carrier vision the outward taper is the wider one (full room 9 yards in)
    payload, carrier_receipt = module.apply(_xbe_bytes(target), wide_sideline=bool(plan.cpu_runner_vision))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("CPU ball carriers: the output does not read back as applied")
    receipt["steps"].append({"step": "cpu_ball_carriers", **{k: v for k, v in carrier_receipt.items() if k != "reservations"}})
    receipt["result"]["cpu_ball_carriers"] = "applied"


@_core_step("return_coverage")
def _apply_return_coverage(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-kr1: return coverage pursuit angles, the last late allocator owner."""
    if not plan.return_coverage:
        return
    module = _core_module("nfl2k5_return_coverage")
    if module is None:
        raise RuntimeError("Return coverage pursuit angles needs nfl2k5_return_coverage.")
    progress("Return coverage: pursuit angles", 0, 0)
    payload, coverage_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Return coverage: the output does not read back as applied")
    receipt["steps"].append({"step": "return_coverage",
                             **{k: v for k, v in coverage_receipt.items() if k != "reservations"}})
    receipt["result"]["return_coverage"] = "applied"



@_core_step("star_retention")
def _apply_star_retention(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-fa1: CPU clubs keep their stars (veteran cap cut), the last late allocator owner."""
    if not plan.star_retention:
        return
    module = _core_module("nfl2k5_star_retention")
    if module is None:
        raise RuntimeError("CPU clubs keep their stars needs nfl2k5_star_retention.")
    progress("Franchise: CPU clubs keep their stars", 0, 0)
    payload, star_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("CPU clubs keep their stars: the output does not read back as applied")
    receipt["steps"].append({"step": "star_retention", **{k: v for k, v in star_receipt.items() if k != "reservations"}})
    receipt["result"]["star_retention"] = "applied"


def _team_building_preflight(source: Path, progress) -> None:
    """b81 team building: refuse a source whose code windows or draft-AI branches are foreign, before any write."""
    module = _core_module("nfl2k5_team_building")
    if module is None:
        raise ValueError("CPU team building is not available in this installation.")
    progress("Checking the draft AI's need call and wish routine for CPU team building", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"CPU team building cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The draft AI's need call or wish routine in this source is not retail, the draft AI's or CPU "
                         "team building. Turn it off or build from your unmodified retail dump.")


TEAM_BUILDING_LEFT_OUT = ("CPU team building was left out: it needs the draft AI and the 2026 franchise economy. Turn "
                          "both on to include it.")


def _has_rank_memo(economy):
    """b81 triage T: the economy module carries the rank memo (a stand-in module without it is left alone)."""
    return economy is not None and isinstance(getattr(economy, "MEMO_DAY_VA", None), int)


def _without_economy_rank_memo(payload):
    """b81 triage T: the executable with the economy's rank memo taken off, before CPU team building is installed (its
    pace page does the same job and calls the day routine the memo hooks), so the result is byte for byte the executable
    built with team building from the start. Unchanged without the memo."""
    economy = _core_module("nfl2k5_franchise_economy")
    if not _has_rank_memo(economy) or economy.rank_memo_status(payload) != "applied":
        return payload
    return economy.without_rank_memo(payload)


def _economy_rank_memo(payload):
    """b81 triage T (12/12): an executable whose franchise economy reads applied and which has no CPU team building gets
    the economy's rank memo (nfl2k5_franchise_economy.with_rank_memo: the free-agency day's ratings memoized, as team
    building's pace page does when that owner is installed; stage 3 -> 4 on the released v0.9 with this economy fell from
    21.4e9 emulated instructions). An executable with team building (the v0.10 release disc) or without this economy is
    returned unchanged. Returns (payload, receipt or None)."""
    economy, team_building = _core_module("nfl2k5_franchise_economy"), _core_module("nfl2k5_team_building")
    if not _has_rank_memo(economy) or economy.status(payload) != "applied":
        return payload, None
    if team_building is not None and team_building.status(payload) in ("applied", "previous"):
        return payload, None
    if economy.rank_memo_status(payload) != "absent":
        return payload, None
    patched, receipt = economy.with_rank_memo(payload)
    return patched, {k: v for k, v in receipt.items() if k != "edits"}


def _apply_economy_rank_memo(target: Path, receipt: dict, progress) -> None:
    """b81 triage T: _economy_rank_memo on the build's executable (where team building is left out)."""
    original = _xbe_bytes(target)
    patched, memo = _economy_rank_memo(original)
    if memo is None:
        return
    progress("Franchise: free agency's player ratings kept for each day (economy)", 0, 0)
    _write_xbe_bytes(target, patched)
    final = _xbe_bytes(target)
    economy = _core_module("nfl2k5_franchise_economy")
    if final != patched or economy.rank_memo_status(final) != "applied" or economy.status(final) != "applied":
        raise RuntimeError("Franchise economy: the rank memo does not read back as applied")
    receipt["steps"].append({"step": "economy_rank_memo", **memo})


@_core_step("team_building")
def _apply_team_building(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b81 team building: after the draft AI and the economy (the xbe step) and the late owners. b81 #45: it reserves its
    pace page (one fixed late page, nfl2k5_team_building_pace) when the executable has none. b81 triage T: where team
    building is not installed, the economy's rank memo (_economy_rank_memo) takes its place."""
    if not plan.team_building:
        # only a build that installs the economy (the plan, or the v0.9 update's economy upgrade just before this step)
        # has ratings to memoize; any other build goes on without reading the disc here, as it did before triage T
        if getattr(plan, "franchise_economy", False) or receipt.get("result", {}).get("franchise_economy") == "applied":
            _apply_economy_rank_memo(target, receipt, progress)
        return
    if getattr(plan, "console_memory", None) == 64:   # b81 #45 F1, as helmet side numbers and the crowd (#43 ruling 2)
        raise ValueError(TEAM_BUILDING_NEEDS_128)
    module = _core_module("nfl2k5_team_building")
    if module is None:
        raise RuntimeError("CPU team building needs nfl2k5_team_building.")
    original = _xbe_bytes(target)
    if module.status(original) == "applied":
        receipt["result"]["team_building"] = "applied"
        return
    if not module.needs_met(original):
        if TEAM_BUILDING_LEFT_OUT not in receipt.setdefault("user_notes", []):
            receipt["user_notes"].append(TEAM_BUILDING_LEFT_OUT)
        receipt["steps"].append({"step": "team_building", "status": "left_out"})
        receipt["result"]["team_building"] = "left_out"
        _apply_economy_rank_memo(target, receipt, progress)   # b81 triage T
        return
    progress("Franchise: CPU clubs draft and sign to their weakest starters", 0, 0)
    payload, tb_receipt = module.apply(_without_economy_rank_memo(original))   # b81 triage T: the memo off first
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("CPU team building: the output does not read back as applied")
    receipt["steps"].append({"step": "team_building", **{k: v for k, v in tb_receipt.items() if k != "edits"}})
    receipt["result"]["team_building"] = "applied"


@_core_step("star_career")
def _apply_star_career(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-st2: the rookie/career star owner, after the last b778 late owner (nfl2k5_star_career)."""
    if not plan.star_career:
        return
    module = _core_module("nfl2k5_star_career")
    if module is None:
        raise RuntimeError("Rookie and career stars needs nfl2k5_star_career.")
    progress("Stars: rookie classes and career gains and losses", 0, 0)
    payload, star_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Rookie and career stars: the output does not read back as applied")
    receipt["steps"].append({"step": "star_career", **{k: v for k, v in star_receipt.items() if k != "reservations"}})
    receipt["result"]["star_career"] = "applied"


@_core_step("crib_trophy_room")
def _apply_crib_trophy_room(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-xs1: the Crib keeps the Trophy Room side; its shop is cut (in-place edits, no allocation)."""
    if not plan.crib_trophy_room:
        return
    module = _core_module("nfl2k5_crib_trophy_room")
    if module is None:
        raise RuntimeError("The Crib Trophy Room cut needs nfl2k5_crib_trophy_room.")
    progress("The Crib: Trophy Room only", 0, 0)
    payload, crib_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The Crib Trophy Room cut: the output does not read back as applied")
    receipt["steps"].append({"step": "crib_trophy_room", **crib_receipt})
    receipt["result"]["crib_trophy_room"] = "applied"


@_core_step("module_loader")
def _apply_module_loader(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-xs1: the on-demand Career Home prototype, after Career Home and every other late allocator owner."""
    if not plan.module_loader:
        return
    module = _core_module("nfl2k5_module_loader")
    if module is None:
        raise RuntimeError("On-demand Career Home needs nfl2k5_module_loader.")
    progress("MyCareer: Career Home loaded on demand (experimental)", 0, 0)
    payload, loader_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("On-demand Career Home: the output does not read back as applied")
    receipt["steps"].append({"step": "module_loader", **loader_receipt})
    receipt["result"]["module_loader"] = "applied"
def _sportscenter_lineup_preflight(source: Path, progress) -> None:
    module = _core_module("nfl2k5_sportscenter_lineup")
    if module is None:
        raise ValueError("SportsCenter highlight lineups is unavailable in this installation.")
    progress("Checking SportsCenter highlight lineups", 0, 0)
    if module.status(_xbe_bytes(source)) == "foreign":
        raise ValueError("Foreign SportsCenter lineup code. Turn this option off or use an unmodified USA source.")


@_core_step("sportscenter_lineup")
def _apply_sportscenter_lineup(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    if not plan.sportscenter_lineup:
        return
    module = _core_module("nfl2k5_sportscenter_lineup")
    if module is None:
        raise RuntimeError("SportsCenter highlight lineups needs nfl2k5_sportscenter_lineup.")
    progress("Repairing SportsCenter highlight lineups", 0, 0)
    payload, step = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    if _xbe_bytes(target) != payload or module.status(payload) != "applied":
        raise RuntimeError("SportsCenter highlight lineup output failed verification")
    receipt["steps"].append({"step": "sportscenter_lineup", **step})
    receipt["result"]["sportscenter_lineup"] = "applied"
@_core_step("draft_clock")
def _apply_draft_clock(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-dr1: the broadcast-paced franchise draft, the last late allocator owner."""
    if not plan.franchise_draft_clock:
        return
    module = _core_module("nfl2k5_draft_clock")
    if module is None:
        raise RuntimeError("The franchise draft clock needs nfl2k5_draft_clock.")
    progress("Franchise: draft on a broadcast clock", 0, 0)
    payload, clock_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The franchise draft clock: the output does not read back as applied")
    receipt["steps"].append({"step": "franchise_draft_clock", **{k: v for k, v in clock_receipt.items() if k != "reservations"}})
    receipt["result"]["franchise_draft_clock"] = "applied"
def _weekly_progression_preflight(source: Path, progress) -> None:
    """b778-pg1: refuse a source whose post-game merge call is foreign, before any write (as fo1 does)."""
    module = _core_module("nfl2k5_weekly_progression")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Weekly player progression is not available in this installation.")
    progress("Checking the post-game stat merge for weekly progression", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Weekly player progression cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The post-game stat merge in this source is not retail or Weekly player progression. Turn it "
                         "off or build from your unmodified retail dump.")


@_core_step("weekly_progression")
def _apply_weekly_progression(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-pg1: franchise in-season weekly progression, the last late allocator owner."""
    if not plan.weekly_progression:
        return
    module = _core_module("nfl2k5_weekly_progression")
    if module is None:
        raise RuntimeError("Weekly player progression needs nfl2k5_weekly_progression.")
    progress("Franchise: weekly player progression", 0, 0)
    payload, weekly_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Weekly player progression: the output does not read back as applied")
    receipt["steps"].append({"step": "weekly_progression", **{k: v for k, v in weekly_receipt.items() if k != "reservations"}})
    receipt["result"]["weekly_progression"] = "applied"
def _player_progress_preflight(source: Path, progress) -> None:
    """b778-pg2: refuse a source whose Player Progress bytes are foreign, before any write."""
    module = _core_module("nfl2k5_player_progress_screen")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("The Player Progress screen is not available in this installation.")
    progress("Checking the Player Progress screen bytes", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The Player Progress screen cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The Player Progress screen bytes in this source are not retail or this owner. Turn it off "
                         "or build from your unmodified retail dump.")


def _franchise_history_preflight(source: Path, progress) -> None:
    """b780 j23: refuse a source whose franchise save path bytes are foreign, before any write."""
    module = _core_module("nfl2k5_franchise_footer")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Franchise history and records is not available in this installation.")
    progress("Checking the franchise save code for history and records", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Franchise history and records cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The franchise save code in this source is not retail or this release's history footer. "
                         "Turn Franchise history and records off or build from your unmodified retail dump.")


def _player_progress_hosted(plan: "BuildPlan") -> bool:
    """b780 j23: with franchise history on, the full Player Progress screen is installed hosted (the history footer
    host saves and loads its footer as the last 34,320 bytes of the save, exactly where v0.8 kept it)."""
    return bool(plan.player_progress and plan.franchise_history)


@_core_step("franchise_history")
def _apply_franchise_history(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 j23: the franchise extension footer host (after Player Progress and every other save-path owner)."""
    if not plan.franchise_history:
        return
    module = _core_module("nfl2k5_franchise_footer")
    if module is None:
        raise RuntimeError("Franchise history and records needs nfl2k5_franchise_footer.")
    progress("Franchise: history and records footer", 0, 0)
    # K128 with the roster heap: the body comes from the extra memory above 64 MB; otherwise it is owned memory
    static_body = not (plan.k128_memory and plan.k128_roster_heap)
    payload, footer_receipt = module.apply(_xbe_bytes(target), static_body=static_body)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Franchise history and records: the output does not read back as applied")
    receipt["steps"].append({"step": "franchise_history_footer", **{k: v for k, v in footer_receipt.items()
                                                                     if k not in ("allocation", "code_install")}})
    history = _core_module("nfl2k5_history")
    if history is None:
        raise RuntimeError("Franchise history and records needs nfl2k5_history.")
    progress("Franchise: history and records capture", 0, 0)
    # j6-hof's real retirees (deduped against the v0.8 roster) seed the Hall of Fame on a 2026-season build only
    seeds = history.real_retiree_seeds() if plan.season_2026 else ()
    payload, history_receipt = history.apply(_xbe_bytes(target), seeds=seeds)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or history.status(final) != "applied" or module.status(final) != "applied":
        raise RuntimeError("Franchise history and records: the capture does not read back as applied")
    receipt["steps"].append({"step": "franchise_history_capture", **{k: v for k, v in history_receipt.items()
                                                                      if k not in ("allocation", "code_install")}})
    receipt["result"]["franchise_history"] = "applied"


@_core_step("player_progress")
def _apply_player_progress(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-pg2/pg3: install the Player Progress owner (full snapshot or visibility-only; b780 j23: hosted when
    franchise history is on)."""
    if not (plan.player_progress or plan.player_progress_visible):
        return
    module = _core_module("nfl2k5_player_progress_screen")
    if module is None:
        raise RuntimeError("The Player Progress screen needs nfl2k5_player_progress_screen.")
    visible_only = not plan.player_progress
    hosted = _player_progress_hosted(plan)
    progress("Franchise: Player Progress row" if visible_only else "Franchise: Player Progress screen", 0, 0)
    payload, progress_receipt = module.apply(_xbe_bytes(target), visible_only=visible_only, hosted=hosted)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    expected = "visible" if visible_only else "hosted" if hosted else "applied"
    if final != payload or module.status(final) != expected:
        raise RuntimeError(f"The Player Progress screen: the output does not read back as {expected}")
    receipt["steps"].append({"step": "player_progress", **{k: v for k, v in progress_receipt.items()
                                                            if k not in ("reservations", "edits")}})
    receipt["result"]["player_progress"] = expected
@_core_step("contract_college_guard")
def _apply_contract_college_guard(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-cr1: the Player Contracts null-college screen guard, after every other late owner."""
    if not plan.contract_college_guard:
        return
    module = _core_module("nfl2k5_contract_college_guard")
    if module is None:
        raise RuntimeError("The Player Contracts college guard needs nfl2k5_contract_college_guard.")
    progress("Screens: Player Contracts null-college guard", 0, 0)
    payload, guard_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The Player Contracts college guard: the output does not read back as applied")
    receipt["steps"].append({"step": "contract_college_guard", **{k: v for k, v in guard_receipt.items() if k != "reservations"}})
    receipt["result"]["contract_college_guard"] = "applied"


@_core_step("coach_career_fix")
def _apply_coach_career_fix(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 c1-coachdata (wired at b780-int): stop the rollover counting winning seasons as coach Super Bowl trips."""
    if not plan.coach_career_fix:
        return
    module = _core_module("nfl2k5_coach_career_fix")
    if module is None:
        raise RuntimeError("The coach career counter fix needs nfl2k5_coach_career_fix.")
    progress("Coach records and Owner Firing", 0, 0)
    payload, fix_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The coach career counter fix: the output does not read back as applied")
    receipt["steps"].append({"step": "coach_career_fix", **{k: v for k, v in fix_receipt.items()
                                                            if k not in ("reservations", "log")}})
    receipt["result"]["coach_career_fix"] = "applied"


@_core_step("history_pool")
def _apply_history_pool(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 hist1: the career-history pool's collection rewritten in place (no wrapped career totals, no full-pool
    collection on every write)."""
    if not plan.history_pool:
        return
    module = _core_module("nfl2k5_history_pool")
    if module is None:
        raise RuntimeError("The career history pool fix needs nfl2k5_history_pool.")
    progress("Franchise: career history keeps whole totals", 0, 0)
    # b81 round 5: the club variant (a folded TEAM word keeps a real club) only when the build carries franchise history.
    # Round 6 (review R6.4): one rule for every path, the executable's own state: the plan installs franchise history
    # later in this build, and a build never removes it, so either one means the finished executable carries it
    # (checked at the end, _verify_history_pool_final).
    payload = _xbe_bytes(target)
    history = _core_module("nfl2k5_history")
    club = bool(plan.franchise_history) or (history is not None and history.status(payload) in ("applied", "previous"))
    payload, fix_receipt = module.apply(payload, club=True) if club else module.apply(payload)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The career history pool fix: the output does not read back as applied")
    receipt["steps"].append({"step": "history_pool", **{k: v for k, v in fix_receipt.items()
                                                        if k not in ("reservations", "log")}})
    receipt["result"]["history_pool"] = "applied"
@_core_step("sim_cb_tackles")
def _apply_sim_cb_tackles(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-cb1: the cornerback tackle credit owner, the last late allocator owner."""
    if not plan.sim_cb_tackles:
        return
    module = _core_module("nfl2k5_sim_cb_tackles")
    if module is None:
        raise RuntimeError("Cornerback tackle credit needs nfl2k5_sim_cb_tackles.")
    progress("Stats: cornerback tackle credit", 0, 0)
    payload, cb_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Cornerback tackle credit: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_cb_tackles", **{k: v for k, v in cb_receipt.items() if k != "reservations"}})
    receipt["result"]["sim_cb_tackles"] = "applied"


@_core_step("sim_rb_injuries")
def _apply_sim_rb_injuries(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b779-sim2: the weekly RB injury roll and the scheduled-sim carrier guard, the last late allocator owner."""
    if not plan.sim_rb_injuries:
        return
    module = _core_module("nfl2k5_sim_rb_injuries")
    if module is None:
        raise RuntimeError("Simulated RB short injuries needs nfl2k5_sim_rb_injuries.")
    progress("Simulated games: running-back injuries", 0, 0)
    payload, injury_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Simulated RB short injuries: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_rb_injuries", **{k: v for k, v in injury_receipt.items() if k != "reservations"}})
    receipt["result"]["sim_rb_injuries"] = "applied"


@_core_step("db_dive_window")
def _apply_dive_window(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-cv3: defenders leap only for balls they can reach, after every other late owner (LATE_OWNERS order)."""
    if not plan.db_dive_window:
        return
    module = _core_module("nfl2k5_dive_window")
    if module is None:
        raise RuntimeError("Defenders leap only for balls they can reach needs nfl2k5_dive_window.")
    progress("CPU AI: defenders leap only for balls they can reach", 0, 0)
    payload, dive_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Defenders leap only for balls they can reach: the output does not read back as applied")
    receipt["steps"].append({"step": "db_dive_window", **{k: v for k, v in dive_receipt.items() if k != "reservations"}})
    receipt["result"]["db_dive_window"] = "applied"


@_core_step("sim_realism")
def _apply_sim_realism(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b779-sim2 r4: scheduled-sim season realism, after the RB injury owner (LATE_OWNERS order)."""
    if not plan.sim_realism:
        return
    module = _core_module("nfl2k5_sim_realism")
    if module is None:
        raise RuntimeError("Simulated season realism needs nfl2k5_sim_realism.")
    progress("Simulated games: season realism", 0, 0)
    payload, realism_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Simulated season realism: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_realism", **{k: v for k, v in realism_receipt.items() if k != "reservations"}})
    receipt["result"]["sim_realism"] = "applied"
    _apply_sim_outcomes_in_place(target, receipt, progress)


def _sim_outcomes_with_realism(payload):
    """b81 game outcomes (coordinator R7: the same Studio option as Simulated season realism): home field, game-day form,
    the simulator's Modern 2 two-point chart and its tie roll ride with nfl2k5_sim_realism, so a full build and every
    in-place copy (update-v09, edit-sim-qb) that carries the realism owner carry them too. Returns (payload, receipt or
    None when the executable has no realism owner)."""
    module = _core_module("nfl2k5_sim_outcomes")
    realism = _core_module("nfl2k5_sim_realism")
    if module is None or realism is None or realism.status(payload) != "applied":
        return payload, None
    if module.status(payload) == "foreign":
        raise ValueError("The simulated game outcomes on this disc are not recognized by this Studio." + _REBUILD_HINT)
    return module.apply(payload)                 # idempotent; a fixed page, so it moves nothing


def _apply_sim_outcomes_in_place(target, receipt, progress):
    patched, outcomes = _sim_outcomes_with_realism(_xbe_bytes(target))
    if outcomes is None:
        return
    progress("Simulated games: home field, form, two-point chart and ties", 0, 0)
    if not outcomes.get("already_applied"):
        _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched or _core_module("nfl2k5_sim_outcomes").status(patched) != "applied":
            raise RuntimeError("Simulated game outcomes: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_outcomes", **{k: v for k, v in outcomes.items() if k != "reservations"}})
    receipt["result"]["sim_outcomes"] = "applied"


def _sim_outcomes_r3_with_outcomes(payload):
    """b81 sim kickoff R3-1..R3-3: late-pool helper riding with nfl2k5_sim_outcomes, installed last after SC3b so
    LATE_OWNERS order matches every build and in-place route. Returns (payload, receipt or None when sim_outcomes is
    not applied)."""
    module = _core_module("nfl2k5_sim_outcomes")
    if module is None or module.status(payload) != "applied":
        return payload, None
    from . import nfl2k5_sim_outcomes_r3 as r3           # (static import: module is in the provider closure)
    if r3.status(payload) == "foreign":
        raise ValueError("The simulated game outcomes R3 helper on this disc is not recognized by this Studio."
                         + _REBUILD_HINT)
    return r3.apply(payload)


@_core_step("sim_outcomes_r3")
def _apply_sim_outcomes_r3_in_place(target, receipt, progress):
    patched, r3_receipt = _sim_outcomes_r3_with_outcomes(_xbe_bytes(target))
    if r3_receipt is None:
        return
    progress("Simulated games: try-play, touchback net and onside R3 fixes", 0, 0)
    if not r3_receipt.get("already_applied"):
        _write_xbe_bytes(target, patched)
        from . import nfl2k5_sim_outcomes_r3 as r3
        if _xbe_bytes(target) != patched or r3.status(patched) != "applied":
            raise RuntimeError("Simulated game outcomes R3: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_outcomes_r3",
                             **{k: v for k, v in r3_receipt.items() if k != "reservations"}})
    receipt["result"]["sim_outcomes_r3"] = "applied"


def _sim_int_tail_with_realism(payload):
    """b81 sim-int-tail (I40): the simulated interception roll's scale and season-line feedback (owner s47int_tail, one
    fixed page) ride with Simulated season realism, so a full build and every in-place copy (update-v09, edit-sim-qb)
    that carries the realism owner carry them too. Returns (payload, receipt or None without the realism owner); an
    earlier revision of the page is updated in place."""
    realism = _core_module("nfl2k5_sim_realism")
    if realism is None or realism.status(payload) != "applied":
        return payload, None
    from . import nfl2k5_sim_int_tail as tail           # (static import: module is in the provider closure)
    if tail.status(payload) == "foreign":
        raise ValueError("The simulated interception roll on this disc is not recognized by this Studio." + _REBUILD_HINT)
    return tail.apply(payload)                          # idempotent; a fixed page, so it moves nothing


@_core_step("sim_int_tail")
def _apply_sim_int_tail_in_place(target, receipt, progress):
    patched, tail_receipt = _sim_int_tail_with_realism(_xbe_bytes(target))
    if tail_receipt is None:
        return
    progress("Simulated games: interceptions", 0, 0)
    if not tail_receipt.get("already_applied"):
        _write_xbe_bytes(target, patched)
        from . import nfl2k5_sim_int_tail as tail
        if _xbe_bytes(target) != patched or tail.status(patched) != "applied":
            raise RuntimeError("Simulated interceptions: the output does not read back as applied")
    receipt["steps"].append({"step": "sim_int_tail",
                             **{k: v for k, v in tail_receipt.items() if k != "reservations"}})
    receipt["result"]["sim_int_tail"] = "applied"


@_core_step("majestic13_rig")
def _apply_majestic13_rig_in_place(target, receipt, progress):
    """Majestic 13's own light tables, after every other owner of the scale-out sections: their page goes behind
    everything placed so far, and an owner the pool places in front of it could not be appended afterwards. The venue's
    step asked can_install before it wrote anything, so a refusal here is an error, never a venue lit by the old rule."""
    from . import nfl2k5_majestic13_rig as rig
    progress("Majestic 13: its light tables", 0, 0)
    patched, rig_receipt = rig.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or rig.status(patched) != "applied":
        raise RuntimeError("Majestic 13's light tables did not read back as applied")
    step = next(s for s in receipt["steps"] if s.get("step") == "majestic13")
    step["xbe"]["light_rig"] = {k: v for k, v in rig_receipt.items() if k != "reservations"}


def _verify_sim_qb_injuries(plan, module, payload):
    settings = module.read_settings(payload)
    expected_status = "retail" if plan.sim_qb_injuries == "retail" else "applied"
    if (settings["status"] != expected_status or settings["mode"] != plan.sim_qb_injuries
            or (plan.sim_qb_injuries == "custom" and settings["custom_rate"] != plan.sim_qb_injury_rate)):
        raise ValueError("Simulated quarterback injuries did not read back with the chosen settings.")
    # b81 slice 2: Realistic and Custom always leave the current revision (a slice 1 install is upgraded in place).
    if plan.sim_qb_injuries != "retail" and settings.get("revision") != module.REVISION:
        raise ValueError("Simulated injuries did not read back as the current revision.")
    kicking = _core_module("nfl2k5_sim_scoring")
    if kicking is not None and kicking.status(payload) != expected_status:
        raise ValueError("Simulated kicking did not read back with the chosen simulator setting.")
    return settings


def _disc_roster(disc):
    """The main roster of a disc image or pack folder (read only); None for a bare executable."""
    disc = Path(disc)
    if not (disc.is_dir() or tt.is_disc_image(disc)):
        return None
    from . import nfl2k5_roster_records as rosters
    return rosters.load_image(disc)


# b81 stability (fail safe, coordinator 2026-11-20 22:1x; wording after the review rev-pos3/REVIEW_REFS.md finding 5): the
# one sentence a build report gets when the frozen calibrated references were installed instead of the disc roster's.
SIM_QB_STABILITY_NOTES = {
    "unreadable": "Simulated injuries: the roster on this disc could not be read for the long-franchise injury balance, "
                  "so from a franchise's third season injury rates follow the standard roster's level and may step up "
                  "or down at that point on this roster.",
    "out_of_range": "Simulated injuries: the roster on this disc is too far from the standard roster for the "
                    "long-franchise injury balance, so from a franchise's third season injury rates follow the standard "
                    "roster's level and may step up or down at that point on this roster.",
}


def _sim_qb_stability(plan, module, disc):
    """b81 stability references for the roster on this disc (stability review, Medium finding): (reference, record).

    Realistic and Custom on a disc image (or a pack folder) measure the disc's own main roster with the game's starter
    rule (module.roster_stability), so the season-3 factor corrects drift, not a roster difference. Fail safe: when
    the roster cannot be read (an unreadable roster or club list, any exception in the replica) or a derived reference
    is outside the accepted range, the build goes on with the frozen calibrated references and the record carries the
    matching sentence of SIM_QB_STABILITY_NOTES for the build report. A bare executable (no disc, no roster) and Custom
    0 percent (the stage is off) get the frozen references without a sentence. Retail measures nothing: (None, None).
    """
    if plan.sim_qb_injuries not in ("realistic", "custom"):
        return None, None
    try:
        document = _disc_roster(disc)
        if document is None:
            kind, why = "bare_executable", "no roster beside a bare executable"
        else:
            starters, reference = module.roster_stability(document)
            reference = tuple(float(value) for value in reference)
            module._reference32(reference)
            return reference, {"source": "disc roster", "roster_sha256": sha256(bytes(document.body)).hexdigest(),
                               "starters": [list(row) for row in starters], "reference": list(reference)}
    except module.StabilityRosterOutOfRange as exc:
        kind, why = "out_of_range", str(exc)
    except Exception as exc:  # noqa: BLE001 - never fail the build here and never install a doubtful measurement
        kind, why = "unreadable", f"{type(exc).__name__}: {exc}"
    from . import nfl2k5_sim_qb_injuries_code as code
    frozen = tuple(code.STABILITY_REFERENCE)
    record = {"source": "frozen calibration references", "kind": kind, "reason": why, "reference": list(frozen)}
    stage_on = not (plan.sim_qb_injuries == "custom" and float(plan.sim_qb_injury_rate) == 0)
    if stage_on and kind in SIM_QB_STABILITY_NOTES:
        record["note"] = SIM_QB_STABILITY_NOTES[kind]
    return frozen, record


SIM_QB_STABILITY_NOT_UPDATED = ("Simulated injuries: this copy's long-franchise injury balance could not be updated for "
                                "the edited roster; run the Simulated injuries update on this copy.")


def restabilize_sim_qb_disc(disc) -> dict | None:
    """b81 stability (review rev-pos3/REVIEW_REFS.md finding 1): after a disc copy's roster changed (the roster editor's
    Save disc copy), measure the copy's roster again and rewrite only the thirteen references of its installed
    Simulated injuries option, with the same measurement and fail safe as the build routes. Returns the record for
    the save's receipt and message, or None when the copy has no current Simulated injuries option (nothing to do).
    The executable keeps its size; nothing else in it changes."""
    from types import SimpleNamespace
    module = _core_module("nfl2k5_sim_qb_injuries")
    if module is None:
        return None
    disc = Path(disc)
    try:
        payload = _xbe_bytes(disc)
    except (OSError, ValueError):
        # An executable this release cannot read (another tool's disc, a damaged image) has no Simulated injuries
        # option to update; the roster copy is saved as before.
        return None
    settings = module.read_settings(payload)
    if settings.get("status") != "applied" or settings.get("revision") != module.REVISION:
        return None
    plan = SimpleNamespace(sim_qb_injuries=settings["mode"], sim_qb_injury_rate=settings["custom_rate"])
    references, record = _sim_qb_stability(plan, module, disc)
    try:
        updated = module.restabilize(payload, references)
    except module.ERRORS as exc:
        return {"source": "unchanged", "reason": str(exc), "note": SIM_QB_STABILITY_NOT_UPDATED}
    if updated != payload:
        _write_xbe_bytes(disc, updated)
        if _xbe_bytes(disc) != updated:
            raise ValueError("The simulated injury references did not read back on the disc copy.")
    return {**record, "changed": updated != payload}


@_core_step("sim_qb_injuries")
def _apply_sim_qb_injuries(plan, target, receipt, progress, *, prepared=None):
    if plan.sim_qb_injuries is None:
        return
    module = _core_module("nfl2k5_sim_qb_injuries")
    progress("Applying simulated quarterback injuries", 0, 0)
    original = _xbe_bytes(target)
    if prepared is None:
        references, stability = _sim_qb_stability(plan, module, target)
        payload, patch = module.apply(original, plan.sim_qb_injuries, custom_rate=plan.sim_qb_injury_rate,
                                      breakaway_stop=plan.sim_breakaway_stop, reference=references)
        if stability is not None:
            patch = {**patch, "stability_reference": stability}
    else:
        source, payload, patch = prepared
        if original != source:
            raise ValueError("The source executable changed while the Studio was copying it.")
    if payload != original:
        _write_xbe_bytes(target, payload)
    written = _xbe_bytes(target)
    if written != payload:
        raise ValueError("The written quarterback simulator data differs from the requested update.")
    settings = _verify_sim_qb_injuries(plan, module, written)
    step = {"step": "sim_qb_injuries", **{k: v for k, v in patch.items() if k != "reservations"}, "settings": settings}
    note = (patch.get("stability_reference") or {}).get("note")
    if note:                      # the frozen references were installed (fail safe): one sentence in the build report
        progress(note, 0, 0)
        step["user_notes"] = [note]
        receipt.setdefault("user_notes", []).append(note)
    receipt["steps"].append(step)
    receipt["result"]["sim_qb_injuries"] = settings["mode"]


def _verify_qb_room(plan, module, payload):
    """b81 qb34: the executable holds exactly the level the plan asks for."""
    (level, stages, _note), settings = _qb_room_plan(plan, payload), module.read_settings(payload)
    if level == "realistic":
        ok = (settings["status"] == "applied" and settings["stages"] == stages
              and settings["shadow"] == module.SHADOW_DEFAULT)
    else:
        ok = level is None or settings["status"] == "retail"
    if not ok:
        raise ValueError("The quarterback room rules did not read back with the chosen setting.")
    return settings


@_core_step("qb_room")
def _apply_qb_room(plan, target, receipt, progress, *, prepared=None):
    """b81 qb34: right after the simulated quarterback injuries step, the last executable writer before compaction.
    The owner places its fixed pages itself (nfl2k5_xbe_space.QB_ROOM_VA), so no earlier owner can move."""
    from .nfl2k5_build_settings import qb_room_level
    if qb_room_level(plan.qb_room, plan.sim_qb_injuries) is None:
        return
    original = _xbe_bytes(target)
    # A prepared copy (the in-place edit) was judged on the executable it writes, with the floor's needs added: its
    # trades decision and note come from there (the trades review's F1).
    level, stages, note = _qb_room_plan(plan, original if prepared is None else prepared[1])
    if level is None:
        _note_qb_room_left_out(receipt, note)
        if note:
            receipt["steps"].append({"step": "qb_room", "status": "left_out", "user_notes": [note]})
            receipt["result"]["qb_room"] = "left_out"
        return
    module = _core_module("nfl2k5_qb_room")
    if module is None:
        raise ValueError("The quarterback room rules are unavailable in this Studio installation.")
    progress("Applying the quarterback room rules" if level == "realistic" else "Removing the quarterback room rules", 0, 0)
    if prepared is None:
        payload, patch = module.apply(original, level, stages=stages) if level == "realistic" else module.apply(original, level)
    else:
        source, payload, patch = prepared
        if original != source:
            raise ValueError("The source executable changed while the Studio was copying it.")
    if payload != original:
        _write_xbe_bytes(target, payload)
    written = _xbe_bytes(target)
    if written != payload:
        raise ValueError("The written quarterback room data differs from the requested update.")
    _note_qb_room_left_out(receipt, note)
    settings = _verify_qb_room(plan, module, written)
    receipt["steps"].append({"step": "qb_room", **{k: v for k, v in patch.items() if k != "allocation"},
                              "allocated": "allocation" in patch, "settings": settings})
    receipt["result"]["qb_room"] = settings["mode"]


def _verify_cpu_trades(plan, module, payload):
    """b81 trades-all: the executable holds exactly the level the plan asks for (Realistic: the Studio's stage set,
    chances and shadow flag; Retail: the site retail and the pages empty or not reserved)."""
    level, _note = _cpu_trades_plan(plan, payload)
    if module is None:
        if level is not None:
            raise ValueError("Computer trades at every position are unavailable in this Studio installation.")
        return {"status": "unavailable"}
    settings = module.read_settings(payload)
    if level == "realistic":
        ok = (settings["status"] == "applied" and settings["stages"] == module.REALISTIC_STAGES
              and settings["shadow"] == module.SHADOW_DEFAULT and settings["p8_ppm"] == module.P8_PPM
              and settings["p7_ppm"] == module.P7_PPM)
    else:
        ok = level is None or settings["status"] == "retail"
    if not ok:
        raise ValueError("Computer trades at every position did not read back with the chosen setting.")
    return settings


@_core_step("cpu_trades")
def _apply_cpu_trades(plan, target, receipt, progress, *, prepared=None):
    """b81 trades-all (ruling R6): right after the quarterback room step in the full build, the in-place quarterback
    copy and the v0.9 update. The owner places its two fixed pages itself (nfl2k5_xbe_space.CPU_TRADES_VA), so no
    earlier owner can move. ``prepared`` (the in-place copy) is (executable the room step writes, result, receipt),
    judged on that executable."""
    from .nfl2k5_build_settings import qb_room_level
    if plan.cpu_trades is None and qb_room_level(plan.qb_room, plan.sim_qb_injuries) is None:
        return  # nothing named: the source is kept and the executable is not read
    original = _xbe_bytes(target)
    level, note = _cpu_trades_plan(plan, original if prepared is None else prepared[0])
    if level is None:
        _note_qb_room_left_out(receipt, note)
        if note:
            receipt["steps"].append({"step": "cpu_trades", "status": "left_out", "user_notes": [note]})
            receipt["result"]["cpu_trades"] = "left_out"
        return
    module = _core_module("nfl2k5_cpu_trades")
    progress("Adding computer trades at every position" if level == "realistic"
             else "Removing computer trades at every position", 0, 0)
    if prepared is None:
        payload, patch = module.apply(original, level)
    else:
        source, payload, patch = prepared
        if original != source:
            raise ValueError("The source executable changed while the Studio was copying it.")
    if payload != original:
        _write_xbe_bytes(target, payload)
    written = _xbe_bytes(target)
    if written != payload:
        raise ValueError("The written computer trades data differs from the requested update.")
    settings = _verify_cpu_trades(plan, module, written)
    receipt["steps"].append({"step": "cpu_trades", **{k: v for k, v in patch.items() if k != "allocation"},
                             "allocated": "allocation" in patch, "settings": settings})
    receipt["result"]["cpu_trades"] = settings["mode"]


def _only_sim_qb_changes(plan):
    if not isinstance(plan, _InstalledSimQbEdit) or plan.console_memory != 128 or plan.sim_qb_injuries is None:
        return False
    expected = sim_qb_disc_edit(plan.source, plan.target, plan.sim_qb_injuries, custom_rate=plan.sim_qb_injury_rate,
                                breakaway_stop=plan.sim_breakaway_stop, qb_room=plan.qb_room,
                                cpu_trades=plan.cpu_trades,
                                overwrite=plan.overwrite, name=plan.name, author=plan.author, notes=plan.notes)
    return plan == expected


def _qb_floor_in_place(payload):
    """b81 qb34: an existing build gets what the floor needs where an in-place edit can add it (modern injured reserve
    and its ownership page); the franchise economy and the practice squad cannot be added in place.

    b81 integration (practice squad merge): an earlier revision of the economy (v0.8, v0.9, beta 80 and every beta 81
    build before revision 8 read "legacy") is upgraded in place to the current one first, as the v0.9 update does
    (R60): the floor authenticates the current economy's routines, and a build's economy must match a full build's."""
    economy, squad = _core_module("nfl2k5_franchise_economy"), _core_module("nfl2k5_practice_squad")
    ir, ownership = _core_module("nfl2k5_injured_reserve"), _core_module("nfl2k5_franchise_ownership")
    notes = []
    if economy is not None and economy.status(payload) == "legacy":
        payload, _receipt = economy.apply(payload)
        if economy.status(payload) != "applied":
            raise ValueError("The franchise economy did not update to this release's version.")
        notes.append("Simulated quarterback injuries: updated the franchise economy to this release's version "
                     f"(practice squads refilled each preseason) {_QB_FLOOR_WHY}.")
    absent = [label for module, label in ((economy, "the franchise economy"), (squad, "the practice squad"))
              if module is None or module.status(payload) != "applied"]
    if absent:
        raise ValueError(f"Simulated quarterback injuries above 0 percent need {_join_words(absent)} {_QB_FLOOR_WHY}, "
                         "and this disc does not have it. Choose Retail or Custom 0 percent, or rebuild from your "
                         "retail disc with the SOFTDRINK standard preset.")
    if ir is None or ownership is None:
        raise ValueError("Modern injured reserve is unavailable in this Studio installation. Choose Retail or Custom 0 percent.")
    if ir.status(payload) == "applied" and ownership.status(payload, ir.store_va(payload) or 0) == "applied":
        store = ir.store_va(payload) or 0
        if getattr(ownership, "revision", None) is not None and ownership.revision(payload, store) == "previous":
            # b81 trades lane: the earlier ownership page left a refused trade listing on the board every week
            payload, _receipt = ownership.apply(payload, store)
            notes.append("Simulated quarterback injuries: updated the franchise ownership safeguards to this release's "
                         "version (a refused trade listing is now withdrawn).")
        return payload, notes
    if ir.status(payload) == "previous":
        # b81 integration (#32 modern numbers): an earlier modern IR revision is updated in place, not added; the update
        # also brings its franchise ownership page to the current revision, and the notes say what changed
        store = ir.store_va(payload) or 0
        older_page = getattr(ownership, "revision", None) is not None and ownership.revision(payload, store) == "previous"
        upgraded, _receipt = ir.apply(payload, "modern", standard_guard=True)
        notes.append("Simulated quarterback injuries: updated modern injured reserve to this release's version (a returning "
                     "player keeps his number or gets a free one).")
        if older_page and ownership.revision(upgraded, ir.store_va(upgraded) or 0) == "current":
            notes.append("Simulated quarterback injuries: updated the franchise ownership safeguards to this release's "
                         "version (a refused trade listing is now withdrawn).")
        return upgraded, notes
    upgraded, _receipt = ir.apply(payload, "modern", standard_guard=True)
    return upgraded, [f"Simulated quarterback injuries: added modern injured reserve and its roster safeguards {_QB_FLOOR_WHY}."] + notes


def _edit_installed_sim_qb(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """A single option on an already-built standard disc retains every other installed setting."""
    settings = tt.k128_patch.read_settings(original)
    simulator = _core_module("nfl2k5_sim_realism")
    if (settings["status"] != "applied" or not settings["require_128"] or simulator is None
            or (plan.k128_early and not settings["early"])
            or (plan.k128_roster_heap and not settings["roster_heap"])):
        return False
    simulator_state = simulator.status(original)
    if simulator_state not in ("applied", "legacy"):
        return False
    module = _core_module("nfl2k5_sim_qb_injuries")
    if module is None:
        raise ValueError("The simulated quarterback injury option is unavailable.")
    # The sealed copy may have many more installed owners than the two selected dependencies.
    # Only this owner can extend its named bank on that layout and verify the shared sites.
    receipt["installed_sim_qb_only"] = True
    simulator_input = original
    dependency = None
    if simulator_state == "legacy" and plan.sim_qb_injuries in ("realistic", "custom"):
        simulator_input, dependency = simulator.apply(original)
    pressure = None
    if plan.sim_qb_injuries in ("realistic", "custom"):
        simulator_input, pressure = _upgrade_legacy_pass_protection(simulator_input)
    # The copy keeps this disc's roster. (`reference` here is the compaction's reference disc: do not reuse the name.)
    references, stability = _sim_qb_stability(plan, module, source)
    patched, patch = module.apply(simulator_input, plan.sim_qb_injuries, custom_rate=plan.sim_qb_injury_rate,
                                  breakaway_stop=plan.sim_breakaway_stop, reference=references)
    if stability is not None:
        patch = {**patch, "stability_reference": stability}
    # b81 game outcomes: the copy carries the simulated-game outcomes with the realism owner, as a full build does.
    outcomes = None
    if plan.sim_realism:
        patched, outcomes = _sim_outcomes_with_realism(patched)
        if outcomes is not None:
            patch = {**patch, "sim_outcomes": {k: v for k, v in outcomes.items() if k != "reservations"}}
    # b81 scoring: an in-place copy gets the same kicking as a full build of a disc with the kicking fixes.
    patched, aim_receipt = _cpu_kick_aim_with_kicking(patched)
    if aim_receipt is not None:
        patch = {**patch, "cpu_kick_aim": aim_receipt}
    # b81 rookie-faces: the copy carries rookie faces' current revision (rare homely and ugly prospect faces).
    patched, faces_upgrade = _rookie_faces_upgrade(patched)
    if faces_upgrade is not None:
        patch = {**patch, "rookie_faces": {k: v for k, v in faces_upgrade.items() if k != "edits"}}
    # b81 league-aging: the copy carries player development's current revision (aging, retirement, weekly step).
    patched, aging_upgrade = _league_aging_upgrade(patched)
    if aging_upgrade is not None:
        patch = {**patch, "league_aging": aging_upgrade}
    # b81 history-pool: the copy carries the career history pool's current revision, as a full build does.
    patched, history_upgrade = _history_pool_upgrade(patched)
    if history_upgrade is not None:
        patch = {**patch, "history_pool": history_upgrade}
    # b81 squads: the copy carries the 16-man practice squads (roster capacity runtime, economy), as a full build does.
    patched, squads_upgrade = _squads_upgrade(patched)
    if squads_upgrade is not None:
        patch = {**patch, "practice_squads": squads_upgrade}
    # b81 economy2 (LA8): the copy carries the halfback carry rotation's current revision (8%), as a full build does.
    patched, rb_upgrade = _sim_rb_injuries_upgrade(patched)
    if rb_upgrade is not None:
        patch = {**patch, "sim_rb_injuries": {k: v for k, v in rb_upgrade.items() if k != "reservations"}}
    # b81 ot-crash review D3: the copy carries the playoff overtime crash fix, as a full build does.
    patched, crash_fix = _overtime_crash_fix_upgrade(patched)
    if crash_fix is not None:
        patch = {**patch, "overtime_crash_fix": {k: {kk: vv for kk, vv in v.items() if kk not in ("edits", "reservations")}
                                                 for k, v in crash_fix.items()}}
    settings = _verify_sim_qb_injuries(plan, module, patched)
    # b81 qb34: the quarterback room rules ride with this option (DESIGN_CHANGES C1) on the same executable.
    room_level, room_stages, room_note = _qb_room_plan(plan, patched)
    room_prepared, staged, floor_notes = None, patched, []
    if room_level is not None:
        room = _core_module("nfl2k5_qb_room")
        if room is None:
            raise ValueError("The quarterback room rules are unavailable in this Studio installation.")
        if room_stages & room.FLOOR_STUDIO_STAGES:
            staged, floor_notes = _qb_floor_in_place(staged)
            # The trades review's F1: 4b's needs are judged on the copy with the floor's needs added (modern IR and
            # its ownership page), the executable the room step writes and the final check reads.
            room_level, room_stages, room_note = _qb_room_plan(plan, staged)
        if room_level == "realistic":
            missing = room.requirements(staged, room_stages)
            if missing:
                raise ValueError(" ".join(missing))
            roomed, room_patch = room.apply(staged, room_level, stages=room_stages)
        else:
            roomed, room_patch = room.apply(staged, room_level)
        room_prepared = (patched, roomed, room_patch)
        for note in floor_notes:
            _note_qb_room_left_out(receipt, note)
    _note_qb_room_left_out(receipt, room_note)
    final = room_prepared[1] if room_prepared else patched
    # b81 trades-all (R6): computer trades at every position on the same copy, judged and written on the executable the
    # room step leaves (the floor's needs included), as the full build's step does.
    cpu_level, cpu_note = _cpu_trades_plan(plan, final)
    cpu, cpu_prepared = _core_module("nfl2k5_cpu_trades"), None
    if cpu_level is not None:
        traded, cpu_patch = cpu.apply(final, cpu_level)
        cpu_prepared = (final, traded, cpu_patch)
    _note_qb_room_left_out(receipt, cpu_note)
    receipt["sim_qb_source_update"] = {
        "source_sha256": sha256(original).hexdigest(), "result_sha256": sha256(patched).hexdigest(),
        "source_simulator": simulator_state, "simulator_upgraded": dependency is not None, "settings": settings,
        "pass_protection_upgraded": pressure is not None,
        "rookie_faces_upgraded": faces_upgrade is not None,
        "league_aging_upgraded": aging_upgrade is not None,
        "history_pool_upgraded": history_upgrade is not None,
        "sim_rb_injuries_upgraded": rb_upgrade is not None,
        "overtime_crash_fix": sorted(crash_fix) if crash_fix else [],
        # b81 game outcomes: whether the copy gained the simulated-outcomes page (it rides with season realism)
        "sim_outcomes_added": bool(outcomes) and not outcomes.get("already_applied"),
        "stability_reference": stability,
    }
    if room_level is not None or room_note:
        # b81 qb34: the quarterback room on the same copy, after the quarterback option above.
        receipt["qb_room_source_update"] = {
            "level": room_level, "stages": room_stages, "result_sha256": sha256(final).hexdigest(),
            "settings": _verify_qb_room(plan, room, final) if room_prepared else None,
            **({"added": floor_notes} if floor_notes else {}),
            **({"user_notes": [room_note]} if room_note else {}),
        }
    if cpu_level is not None or cpu_note:
        receipt["cpu_trades_source_update"] = {
            "level": cpu_level, "result_sha256": sha256(cpu_prepared[1] if cpu_prepared else final).hexdigest(),
            "settings": _verify_cpu_trades(plan, cpu, cpu_prepared[1]) if cpu_prepared else None,
            **({"user_notes": [cpu_note]} if cpu_note else {}),
        }
    if cpu_prepared:
        final = cpu_prepared[1]
    # b81 sim kickoff (SC3 + SC3b): CPU kicker range and CPU fourth-down long field goal decision helper are late pool
    # owners, so they go after this route's last allocator owner (the injured reserve of the QB floor, the room, trades)
    final, range_receipt = _cpu_kick_range_with_kicking(final)
    if range_receipt is not None:
        receipt["cpu_kick_range_source_update"] = {"result_sha256": sha256(final).hexdigest(), **range_receipt}
    final, long_fg_receipt = _cpu_long_fg_with_kicking(final)
    if long_fg_receipt is not None:
        receipt["cpu_long_fg_source_update"] = {"result_sha256": sha256(final).hexdigest(), **long_fg_receipt}
    final, r3_receipt = _sim_outcomes_r3_with_outcomes(final)   # b81 R3-1..R3-3: last pool owner after SC3b
    if r3_receipt is not None:
        receipt["sim_outcomes_r3_source_update"] = {"result_sha256": sha256(final).hexdigest(), **r3_receipt}
    final, tail_receipt = _sim_int_tail_with_realism(final)    # b81 sim-int-tail: fixed page, after R3 as everywhere
    if tail_receipt is not None:
        receipt["sim_int_tail_source_update"] = {"result_sha256": sha256(final).hexdigest(),
                                                 **{k: v for k, v in tail_receipt.items() if k != "reservations"}}
    final, kickoff_retune = _dynamic_kickoff_cpu_current(final)   # b81 sim kickoff: the played kickoff's CPU settings
    if kickoff_retune is not None:
        receipt["dynamic_kickoff_cpu_source_update"] = {"result_sha256": sha256(final).hexdigest(), **kickoff_retune}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    if dependency is not None:
        receipt["steps"].append({"step": "sim_realism", **{k: v for k, v in dependency.items() if k != "reservations"}})
    if pressure is not None:
        receipt["steps"].append({"step": "pass_protection", **{k: v for k, v in pressure.items() if k != "reservations"}})
    _apply_sim_qb_injuries(plan, target, receipt, progress, prepared=(original, patched, patch))
    _apply_qb_room(plan, target, receipt, progress, prepared=room_prepared)
    _apply_cpu_trades(plan, target, receipt, progress, prepared=cpu_prepared)  # b81 trades-all (R6)
    _apply_cpu_kick_range_in_place(target, receipt, progress)  # b81 sim kickoff (SC3): after the last allocator owner
    _apply_cpu_long_fg_in_place(target, receipt, progress)  # b81 sim kickoff (SC3b): right after SC3
    _apply_sim_outcomes_r3_in_place(target, receipt, progress)  # b81 R3-1..R3-3: right after SC3b
    _apply_sim_int_tail_in_place(target, receipt, progress)  # b81 sim-int-tail: the expected chain's order
    _apply_dynamic_kickoff_cpu_in_place(target, receipt, progress)  # b81 sim kickoff: the played kickoff's CPU settings
    _apply_class_templates_in_place(target, receipt, progress)  # b81 league-aging (review S2), as a full build
    _apply_squads_roster_in_place(target, receipt, progress)  # b81 squads: the main roster's 16-reserve layout
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    _verify_sim_qb_injuries(plan, module, _xbe_bytes(target))
    if room_prepared:
        _verify_qb_room(plan, room, _xbe_bytes(target))
    if cpu_prepared:
        _verify_cpu_trades(plan, cpu, _xbe_bytes(target))
    if (room_prepared or cpu_prepared or range_receipt is not None or long_fg_receipt is not None
            or kickoff_retune is not None or tail_receipt is not None) and _xbe_bytes(target) != final:
        raise ValueError("The quarterback edit did not read back as the prepared executable.")
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


def _only_gadget_changes(plan):
    if not isinstance(plan, _InstalledGadgetEdit) or plan.console_memory != 128:
        return False
    return plan == gadget_disc_edit(plan.source, plan.target, enabled=plan.gadget_play, overwrite=plan.overwrite,
                                    name=plan.name, author=plan.author, notes=plan.notes)


def _only_cpu_decisions_changes(plan):
    if not isinstance(plan, _InstalledCpuDecisionsEdit) or plan.console_memory != 128:
        return False
    return plan == cpu_decisions_disc_edit(plan.source, plan.target, overwrite=plan.overwrite, name=plan.name,
                                           author=plan.author, notes=plan.notes)


def _edit_installed_cpu_decisions(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """Beta 81 fake kicks: CPU decisions alone on an already-built standard disc (an installed Modern 2 with the late
    rule upgrades in place to the current template); every other installed setting is kept."""
    money = tt.cpu_money_downs_patch
    before = money.read_settings(original) or {}
    if (tt.k128_patch.read_settings(original).get("require_128") is not True or not space_is_scaleout(original)
            or before.get("level") != "modern2" or not before.get("late_policy")):
        raise ValueError("Updating CPU decisions needs a built 128 MB standard disc with CPU decisions at Modern 2.")
    patched, patch = money.apply(original, level="modern2")
    receipt["installed_cpu_decisions_only"] = True
    receipt["cpu_decisions_source_update"] = {"source_sha256": sha256(original).hexdigest(),
                                              "result_sha256": sha256(patched).hexdigest(),
                                              "from_variant": before.get("variant")}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    _step("cpu_decisions")
    progress("CPU decisions: Modern 2", 0, 0)
    if _xbe_bytes(target) != original:
        raise ValueError("The copied image's executable differs from the source.")
    if patched != original:
        _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise RuntimeError("CPU decisions: the output does not read back as written")
    receipt["steps"].append({"step": "cpu_money_downs", **{k: v for k, v in patch.items() if k != "reservations"}})
    receipt["result"]["cpu_money_downs"] = "modern2"
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    final = money.read_settings(_xbe_bytes(target)) or {}
    if final.get("variant") != money.CURRENT_LATE:
        raise ValueError(f"CPU decisions did not survive the final archive pass ({final.get('variant')})")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


class _InstalledTeamBuildingEdit(BuildPlan):
    """b81 team building: CPU team building alone on an already-built standard disc (coordinator 11/25)."""


def team_building_disc_edit(source, target, *, overwrite=False, name="", author="", notes=""):
    """Add CPU team building (needs-based CPU drafts and signings) to a new copy of a built 128 MB standard disc with the
    draft AI and the franchise economy; an older economy revision is brought to the current one first, as a full build
    has it. Only default.xbe changes; every other installed setting is kept."""
    return _InstalledTeamBuildingEdit(str(source), str(target), team_building=True, overwrite=overwrite, name=name,
                                      author=author, notes=notes)


def _only_team_building_changes(plan):
    if not isinstance(plan, _InstalledTeamBuildingEdit) or plan.console_memory != 128:
        return False
    return plan == team_building_disc_edit(plan.source, plan.target, overwrite=plan.overwrite, name=plan.name,
                                           author=plan.author, notes=plan.notes)


def _team_building_edit_payload(original):
    """(executable, economy receipt or None, owner receipt) for the single-setting edit: the economy to its current
    revision when it reads legacy, then the owner; refuses a disc without the needs."""
    module, economy = _core_module("nfl2k5_team_building"), _core_module("nfl2k5_franchise_economy")
    if module is None or economy is None:
        raise ValueError("CPU team building is unavailable in this Studio installation.")
    if (tt.k128_patch.read_settings(original).get("require_128") is not True or not space_is_scaleout(original)):
        raise ValueError("CPU team building edits a built 128 MB standard disc.")
    state = module.status(original)
    if state == "foreign":
        raise ValueError("The draft AI's need call or wish routine on this disc is not one CPU team building knows.")
    payload, economy_receipt = original, None
    # b81 #45: a disc with the previous team-building template ("previous") upgrades in place like a retail one
    if state in ("retail", "previous") and economy.status(payload) == "legacy":
        payload, economy_receipt = economy.apply(payload)
    if state in ("retail", "previous") and not module.needs_met(payload):
        draft = _core_module("nfl2k5_draft_ai")
        if draft is not None and draft.status(module.as_draft_ai(payload)) == "legacy":
            raise ValueError("This disc's draft AI is older than CPU team building needs. Build a new disc with CPU team "
                             "building on (a released v0.9 disc takes it through the v0.9 update).")
        raise ValueError(TEAM_BUILDING_NEEDS_ECONOMY)
    payload, receipt = module.apply(_without_economy_rank_memo(payload))   # b81 triage T: the memo off first
    return payload, economy_receipt, receipt


# b81 #46 merge (coordinator ruling (a), 11/27): reached by a 128 MB standard disc built without the draft AI or the 2026
# franchise economy (a player's own build with them off), or with an economy this Studio does not know (an internal beta 81
# build from before #46): it says what to do.
TEAM_BUILDING_NEEDS_ECONOMY = ("CPU team building needs a disc built with the draft AI and the 2026 franchise economy. Build "
                               "a new disc with the franchise economy and CPU team building on (a released v0.9 disc takes "
                               "it through the v0.9 update).")
TEAM_BUILDING_V09_USE_UPDATE = ("This disc's game file (default.xbe) is the released SOFTDRINK 2K28 v0.9's. Add CPU team "
                                "building through the v0.9 update instead (update-v09 --team-building): it also brings "
                                "the disc's CPU decisions, kick aim and history storage current, as a full build has them.")
TEAM_BUILDING_ECONOMY_NOTE = ("CPU team building needs the current 2026 franchise economy, so this copy's franchise "
                              "economy was brought up to date first, as a full build would have it.")


def _edit_installed_team_building(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """b81 team building: the owner alone on an already-built standard disc (the economy upgraded first if older). The
    released v0.9 disc is refused with a pointer to the v0.9 update (review S7: the update brings the rest current)."""
    if _v09_reference(Path(source), original) is not None:
        raise ValueError(TEAM_BUILDING_V09_USE_UPDATE)
    patched, economy_receipt, patch = _team_building_edit_payload(original)
    if economy_receipt is not None:
        receipt.setdefault("user_notes", []).append(TEAM_BUILDING_ECONOMY_NOTE)
    receipt["installed_team_building_only"] = True
    receipt["team_building_source_update"] = {"source_sha256": sha256(original).hexdigest(),
                                              "result_sha256": sha256(patched).hexdigest(),
                                              "economy_upgraded": economy_receipt is not None}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    _step("team_building")
    progress("Franchise: CPU clubs draft and sign to their weakest starters", 0, 0)
    if _xbe_bytes(target) != original:
        raise ValueError("The copied image's executable differs from the source.")
    if patched != original:
        _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise RuntimeError("CPU team building: the output does not read back as written")
    if economy_receipt is not None:
        receipt["steps"].append({"step": "franchise_economy_upgrade",
                                 **{k: v for k, v in economy_receipt.items() if k != "edits"}})
        receipt["result"]["franchise_economy"] = "applied"
    receipt["steps"].append({"step": "team_building", **{k: v for k, v in patch.items() if k != "edits"}})
    receipt["result"]["team_building"] = "applied"
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    module = _core_module("nfl2k5_team_building")
    if module.status(_xbe_bytes(target)) != "applied":
        raise ValueError("CPU team building did not survive the final archive pass")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


class _InstalledModernNumbersEdit(BuildPlan):
    """b81 modern numbers: the modern jersey numbers alone on an already-built disc (any release that has the
    allocator: v0.9, beta 80, beta 81)."""


def modern_numbers_disc_edit(source, target, *, mode="modern", overwrite=False, name="", author="", notes=""):
    """Set modern jersey numbers ("modern" or "retail") on a new copy of a built disc. Every other installed setting is
    kept; the owner's fixed page is added in place (nothing moves) or, for Retail, emptied with its reservation kept."""
    if mode not in ("modern", "retail"):
        raise ValueError("Modern jersey numbers must be Modern or Retail.")
    return _InstalledModernNumbersEdit(str(source), str(target), modern_numbers=mode, overwrite=overwrite, name=name,
                                       author=author, notes=notes)


def _only_modern_numbers_changes(plan):
    if not isinstance(plan, _InstalledModernNumbersEdit):
        return False
    return plan == modern_numbers_disc_edit(plan.source, plan.target, mode=plan.modern_numbers, overwrite=plan.overwrite,
                                            name=plan.name, author=plan.author, notes=plan.notes)


def _edit_installed_modern_numbers(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """b81 modern numbers: on an already-built disc, the owner's page and site (or Retail); nothing else changes."""
    numbers = _core_module("nfl2k5_modern_numbers")
    if numbers is None:
        raise ValueError("Modern jersey numbers are unavailable in this Studio installation.")
    if not space_is_scaleout(original):
        raise ValueError("Modern jersey numbers edit a built disc (its executable carries the allocator).")
    if tt.k128_patch.read_settings(original).get("require_128") is not True:   # review M1: never a 64 MB disc
        raise ValueError("Modern jersey numbers edit a built 128 MB standard disc; a 64 MB disc keeps the game's own "
                         "jersey numbers.")
    state = numbers.status(original)
    if state == "foreign":
        raise ValueError("The jersey routine or the modern jersey numbers page on this disc is not recognized by this "
                         "Studio." + _REBUILD_HINT)
    patched, patch = numbers.set_mode(original, plan.modern_numbers)
    receipt["installed_modern_numbers_only"] = True
    receipt["modern_numbers_source_update"] = {"source_sha256": sha256(original).hexdigest(),
                                               "result_sha256": sha256(patched).hexdigest(), "source_state": state,
                                               "mode": plan.modern_numbers}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    if _xbe_bytes(target) != original:
        raise ValueError("The copied image's executable differs from the source.")
    _step("modern_numbers")
    progress("Franchise: modern jersey numbers" if plan.modern_numbers == "modern" else "Franchise: retail jersey numbers",
             0, 0)
    if patched != original:
        _write_xbe_bytes(target, patched)
    want = "applied" if plan.modern_numbers == "modern" else "retail"
    if _xbe_bytes(target) != patched or numbers.status(_xbe_bytes(target)) != want:
        raise RuntimeError("Modern jersey numbers: the output does not read back as written")
    receipt["steps"].append({"step": "modern_numbers", **{k: v for k, v in patch.items() if k != "code_install"}})
    receipt["result"]["modern_numbers"] = want
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    if numbers.status(_xbe_bytes(target)) != want:
        raise ValueError("Modern jersey numbers did not survive the final archive pass")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


class _InstalledHelmetSidesEdit(BuildPlan):
    """b81 helmet-sides: the Chargers' helmet side numbers alone on an already-built standard disc."""


def helmet_sides_disc_edit(source, target, *, overwrite=False, name="", author="", notes=""):
    """Add the helmet side numbers (number set E in the player models, the route-5 owner, the Chargers' 24H0/24A0 on
    route 5) to a new copy of a built 128 MB standard disc that has Hair styles. Every other installed setting is kept."""
    return _InstalledHelmetSidesEdit(str(source), str(target), hair_styles=True, helmet_side_numbers=True,
                                     overwrite=overwrite, name=name, author=author, notes=notes)


def _only_helmet_sides_changes(plan):
    if not isinstance(plan, _InstalledHelmetSidesEdit) or plan.console_memory != 128:
        return False
    return plan == helmet_sides_disc_edit(plan.source, plan.target, overwrite=plan.overwrite, name=plan.name,
                                          author=plan.author, notes=plan.notes)


def _edit_installed_helmet_sides(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """b81 helmet-sides: on an already-built standard disc with Hair styles, regrow the player models with set E (a
    disc grown before b81 is recognised and regrown; the hair cave is upgraded in place), install the route-5 owner
    last, and give the Chargers' two kits route 5. Nothing else changes."""
    hair = _core_module("nfl2k5_hair_styles")
    sides = _core_module("nfl2k5_helmet_side_numbers")
    if hair is None or sides is None:
        raise ValueError("Helmet side numbers are unavailable in this Studio installation.")
    if tt.k128_patch.read_settings(original).get("require_128") is not True or not space_is_scaleout(original):
        raise ValueError("Helmet side numbers edit a built 128 MB standard disc.")
    hair_state = hair.image_status(source)
    if hair_state not in ("applied", "previous"):
        raise ValueError(f"Helmet side numbers need a disc built with Hair styles (this one reads {hair_state}).")
    receipt["installed_helmet_sides_only"] = True
    receipt["helmet_sides_source"] = {"source_xbe_sha256": sha256(original).hexdigest(), "hair_state": hair_state,
                                      "sides_state": sides.image_status(source)}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    if _xbe_bytes(target) != original:
        raise ValueError("The copied image's executable differs from the source.")
    _step("hair_styles")
    progress("Hair styles: player models with helmet number set E", 0, 0)
    hair_receipt = hair.apply_to_image(target, progress=progress)
    hair_xbe, hair_xbe_receipt = hair.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, hair_xbe)
    if hair.image_status(target) != "applied":
        raise RuntimeError("Hair styles: the output image does not read back as applied")
    receipt["steps"].append({"step": "hair_styles", **{k: v for k, v in hair_receipt.items() if k != "scenes"},
                             "scenes": [{k: v for k, v in r.items() if k in ("key", "growth", "added_vertices")}
                                        for r in hair_receipt.get("scenes", [])],
                             "xbe": {k: v for k, v in hair_xbe_receipt.items() if k != "edits"}})
    receipt["result"]["hair_styles"] = "applied"
    _apply_helmet_side_numbers(plan, target, receipt, progress)
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    for label, module in (("hair styles", hair), ("helmet side numbers", sides)):
        if module.image_status(target) != "applied":
            raise ValueError(f"The {label} did not survive the final archive pass")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


def _edit_installed_gadget(plan, source, target, original, receipt, progress, *, preflight, consume, reference):
    """Beta 81 Q62: the gadget rule alone on an already-built standard disc; every other installed setting is kept.
    The code goes into the fixed gadget slots (reserved by the cards on every standard build, or appended there)."""
    gadget = _core_module("nfl2k5_gadget_play")
    lineup = _core_module("nfl2k5_lineup_roles")
    if gadget is None or lineup is None:
        raise ValueError("The gadget player on gadget plays is unavailable.")
    if (tt.k128_patch.read_settings(original).get("require_128") is not True or not space_is_scaleout(original)
            or lineup.status(original) != "applied"):
        raise ValueError("The gadget player on gadget plays needs a built 128 MB standard disc with the SPECIAL rows.")
    gadget.preflight(original)
    books = _gadget_resources(source)
    if plan.gadget_play:
        patched, patch = gadget.apply(original, books)
    else:
        patched, patch = gadget.remove(original)
    patched, faces_upgrade = _rookie_faces_upgrade(patched)  # b81 rookie-faces: as a full build
    patched, aging_upgrade = _league_aging_upgrade(patched)  # b81 league-aging: as a full build
    patched, history_upgrade = _history_pool_upgrade(patched)  # b81 history-pool: as a full build
    patched, crash_fix = _overtime_crash_fix_upgrade(patched)  # b81 ot-crash review D3: as a full build
    patched, squads_upgrade = _squads_upgrade(patched)  # b81 squads: as a full build
    patched, rb_upgrade = _sim_rb_injuries_upgrade(patched)  # b81 economy2 (LA8): as a full build
    receipt["installed_gadget_only"] = True
    receipt["gadget_source_update"] = {"source_sha256": sha256(original).hexdigest(),
                                       "result_sha256": sha256(patched).hexdigest(),
                                       "source_state": gadget.status(original, books),
                                       "rookie_faces_upgraded": faces_upgrade is not None,
                                       "league_aging_upgraded": aging_upgrade is not None,
                                       "history_pool_upgraded": history_upgrade is not None,
                                       "sim_rb_injuries_upgraded": rb_upgrade is not None,
                                       "overtime_crash_fix": sorted(crash_fix) if crash_fix else []}
    if preflight:
        return True
    _copy_private_build_source(source, target, receipt, progress, consume)
    receipt["result"] = {}
    _step("gadget_play")
    progress("Depth chart: gadget player on gadget plays", 0, 0)
    if _xbe_bytes(target) != original:
        raise ValueError("The copied image's executable differs from the source.")
    if patched != original:
        _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise RuntimeError("Gadget player on gadget plays: the output does not read back as written")
    receipt["steps"].append({"step": "gadget_play", **{k: v for k, v in patch.items() if k != "books"}})
    receipt["result"]["gadget_play"] = "applied" if plan.gadget_play else "retail"
    if faces_upgrade is not None:
        receipt["steps"].append({"step": "rookie_faces", **{k: v for k, v in faces_upgrade.items() if k != "edits"}})
        receipt["result"]["rookie_faces"] = "applied"
    if aging_upgrade is not None:
        receipt["steps"].append({"step": "league_aging", **aging_upgrade})
        receipt["result"]["league_aging"] = "applied"
    if history_upgrade is not None:
        receipt["steps"].append({"step": "history_pool", **{k: v for k, v in history_upgrade.items() if k != "edits"}})
        receipt["result"]["history_pool"] = "applied"
    if squads_upgrade is not None:
        receipt["steps"].append({"step": "practice_squads", **squads_upgrade})
        receipt["result"]["practice_squads"] = "applied"
    if rb_upgrade is not None:
        receipt["steps"].append({"step": "sim_rb_injuries", **{k: v for k, v in rb_upgrade.items() if k != "reservations"}})
        receipt["result"]["sim_rb_injuries"] = "applied"
    _apply_class_templates_in_place(target, receipt, progress)  # b81 league-aging (review S2), as a full build
    _apply_squads_roster_in_place(target, receipt, progress)  # b81 squads: the main roster's 16-reserve layout
    _compact_build_disc(target, reference, receipt, progress)
    _step("final_checks")
    final_state = gadget.read_settings(_xbe_bytes(target), _gadget_resources(target))["status"]
    if final_state != ("applied" if plan.gadget_play else "retail"):
        raise ValueError(f"The gadget player on gadget plays did not survive the final archive pass ({final_state})")
    inspection = inspect(target, screen_timing=plan.screen_timing)
    receipt["result"] = {**inspection, **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return True


def space_is_scaleout(payload):
    space = _core_module("nfl2k5_xbe_space")
    return space is not None and space.is_scaleout(payload)


def _coach_carousel_preflight(source: Path, progress, roster_edits=None) -> None:
    """b780-c6: refuse a source whose Advance to offseason, owner check or Owner Firing row is foreign, before any write."""
    module = _core_module("nfl2k5_coach_carousel")
    if module is None:
        raise ValueError("The coaching carousel is not available in this installation.")
    progress("Checking Advance to offseason for the coaching carousel", 0, 0)
    if module.status(_xbe_bytes(source)) not in ("retail", "applied"):
        raise ValueError("Advance to offseason, the owner goal check or the Owner Firing option in this source is not "
                         "retail. Build from an unmodified retail dump.")
    if tt.is_disc_image(source):
        progress("Checking the hiring pool against the selected roster", 0, 0)
        with module._outer_image()(source) as archive:
            body = module._main_roster(archive)[2]
        if roster_edits:
            from . import nfl2k5_roster_records as records
            document = records.read_edits(Path(roster_edits))
            if document.get("coaches") or document.get("staff"):
                working = bytearray(body)
                records.apply_coach_edits(working, records.RosterDocument(body).teams, document, [])
                body = bytes(working)
        try:
            module.apply_body(body)
        except ValueError as exc:
            raise ValueError(f"Coaching carousel: the selected roster cannot fit the hiring pool ({exc}). "
                             "Choose roster edits with space in the coach biographies, or turn off Coaching carousel.") from exc


@_core_step("coach_carousel")
def _apply_coach_carousel(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-c6: the coaching carousel, after season realism (the last late allocator owner, LATE_OWNERS order)."""
    if not plan.coach_carousel:
        return
    module = _core_module("nfl2k5_coach_carousel")
    if module is None:
        raise RuntimeError("The coaching carousel needs nfl2k5_coach_carousel.")
    progress("Franchise: coaching carousel at Advance to offseason", 0, 0)
    payload, carousel_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Coaching carousel: the output does not read back as applied")
    receipt["steps"].append({"step": "coach_carousel", **{k: v for k, v in carousel_receipt.items() if k != "reservations"}})
    receipt["result"]["coach_carousel"] = "applied"


@_core_step("coach_carousel_pool")
def _apply_coach_carousel_pool(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-c6: the hiring pool in the free tail of the roster's coach strings, after the last main-roster writer."""
    if not plan.coach_carousel:
        return
    module = _core_module("nfl2k5_coach_carousel")
    if not tt.is_disc_image(target):
        note = ("Coaching carousel: this build writes no disc roster, so it has no hiring pool; franchises change "
                "coaches only after Franchise > Upgrade gives them one.")
        progress(note, 0, 0)
        receipt["steps"].append({"step": "coach_carousel_pool", "status": "no_roster", "user_notes": [note]})
        receipt["result"]["coach_carousel_pool"] = "no_roster"
        return
    progress("Coaching carousel: writing the hiring pool into the roster", 0, 0)
    try:
        pool_receipt = module.apply_image(target)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Coaching carousel: the hiring pool could not be written into the roster ({exc}); "
                           "the build stops here") from exc
    receipt["steps"].append({"step": "coach_carousel_pool", **pool_receipt})
    receipt["result"]["coach_carousel_pool"] = "applied"


@_core_step("history_screen")
def _apply_history_screen(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-j4: the History screen owner, the last late allocator owner (LATE_OWNERS order): the seeded real history
    (data/nfl2k5_history_2026.json when the build carries it) and the franchise footer host's body word when that
    owner is installed (nfl2k5_history_screen.footer_pointer_va)."""
    if not plan.history_screen:
        return
    module = _core_module("nfl2k5_history_screen")
    if module is None:
        raise RuntimeError("The franchise History screen needs nfl2k5_history_screen.")
    progress("Franchise History screen, box scores and game logs", 0, 0)
    current = _xbe_bytes(target)
    seed = module.load_seed()
    payload, history_receipt = module.install(current, seed=seed, xtnd_ptr_va=module.footer_pointer_va(current))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Franchise History screen: the output does not read back as applied")
    receipt["steps"].append({"step": "history_screen", **{k: v for k, v in history_receipt.items()
                                                          if k not in ("edits", "reservations", "code_install",
                                                                       "read_only_install")}})
    receipt["result"]["history_screen"] = "applied"
    if not seed:
        receipt.setdefault("user_notes", []).append(
            "Franchise History screen: this build carries no real-history seed, so it shows only what your franchise "
            "makes (seasons, records and awards start empty).")


@_core_step("standings_records")
def _apply_standings_records(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-j1: Team Standings division / conference / home / road records, the last late allocator owner."""
    if not plan.standings_records:
        return
    module = _core_module("nfl2k5_standings_records")
    if module is None:
        raise RuntimeError("Team Standings records needs nfl2k5_standings_records.")
    progress("ESPN.com: Team Standings records", 0, 0)
    payload, records_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Team Standings records: the output does not read back as applied")
    receipt["steps"].append({"step": "standings_records", **{k: v for k, v in records_receipt.items() if k != "reservations"}})
    receipt["result"]["standings_records"] = "applied"


@_core_step("cpu_passer_iq")
def _apply_cpu_passer_iq(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 a-passer: the CPU passer's checkdown factor, pump holdoff and read dwell, the last late allocator owner."""
    if not plan.cpu_passer_iq:
        return
    module = _core_module("nfl2k5_cpu_passer_iq")
    if module is None:
        raise RuntimeError("CPU quarterbacks throw on time needs nfl2k5_cpu_passer_iq.")
    progress("CPU quarterbacks: throw on time and check down", 0, 0)
    payload, passer_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("CPU quarterbacks throw on time: the output does not read back as applied")
    receipt["steps"].append({"step": "cpu_passer_iq", **{k: v for k, v in passer_receipt.items() if k != "reservations"}})
    receipt["result"]["cpu_passer_iq"] = "applied"


@_core_step("cpu_runner_vision")
def _apply_runner_vision(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 cv2-runner: CPU ball carrier vision, after the b779 late owners (LATE_OWNERS order)."""
    if not plan.cpu_runner_vision:
        return
    module = _core_module("nfl2k5_runner_vision")
    if module is None:
        raise RuntimeError("CPU ball carrier vision needs nfl2k5_runner_vision.")
    progress("CPU AI: ball carriers see where defenders are going", 0, 0)
    payload, vision_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("CPU ball carrier vision: the output does not read back as applied")
    receipt["steps"].append({"step": "cpu_runner_vision", **{k: v for k, v in vision_receipt.items() if k != "reservations"}})
    receipt["result"]["cpu_runner_vision"] = "applied"


@_core_step("catch_snap_limit")
def _apply_catch_snap_limit(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-cv4: CPU defenders cannot slide to the ball for a pick, the last late allocator owner."""
    if not plan.catch_snap_limit:
        return
    module = _core_module("nfl2k5_catch_snap_limit")
    if module is None:
        raise RuntimeError("The defender catch snap limit needs nfl2k5_catch_snap_limit.")
    progress("Defenders: catch snap limit", 0, 0)
    payload, snap_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The defender catch snap limit: the output does not read back as applied")
    receipt["steps"].append({"step": "catch_snap_limit", **{k: v for k, v in snap_receipt.items() if k != "reservations"}})
    receipt["result"]["catch_snap_limit"] = "applied"


@_core_step("speed_threshold")
def _apply_speed_threshold(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-cv5: speed separation on deep routes, the last late allocator owner (LATE_OWNERS order). Strength 0 does nothing."""
    if not plan.speed_threshold:
        return
    module = _core_module("nfl2k5_speed_threshold")
    if module is None:
        raise RuntimeError("Speed separation needs nfl2k5_speed_threshold.")
    progress("CPU AI: faster receivers pull away on deep routes", 0, 0)
    payload, speed_receipt = module.apply(_xbe_bytes(target), value=plan.speed_threshold)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Speed separation: the output does not read back as applied")
    module.verify(final, value=plan.speed_threshold)
    receipt["steps"].append({"step": "speed_threshold", **{k: v for k, v in speed_receipt.items() if k != "reservations"}})
    receipt["result"]["speed_threshold"] = "applied"
    receipt["result"]["speed_threshold_value"] = plan.speed_threshold


@_core_step("scramble_blocking")
def _apply_scramble_blocking(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-cv7: receivers block for a scrambling QB, the last late allocator owner (LATE_OWNERS order)."""
    if not plan.scramble_blocking:
        return
    module = _core_module("nfl2k5_scramble_blocking")
    if module is None:
        raise RuntimeError("Receivers block for a scrambling QB needs nfl2k5_scramble_blocking.")
    progress("CPU AI: receivers block for a scrambling QB", 0, 0)
    payload, blocking_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Scramble blocking: the output does not read back as applied")
    receipt["steps"].append({"step": "scramble_blocking",
                             **{k: v for k, v in blocking_receipt.items() if k != "reservations"}})
    receipt["result"]["scramble_blocking"] = "applied"


def _audible_panel_choice(plan: "BuildPlan"):
    """b780-p3: (lift, legend, slide) for nfl2k5_audible_legend, or None when the build needs neither part.

    The lift follows the bottom score bar (it exists to clear it); the legend is its own option; the slide row is shown
    only when the slide-call owner (b780 p1-slide, plan field ``protection_calls``) is in the same build."""
    lift = bool(plan.scorebug_runtime or plan.scorebug)
    legend = bool(plan.audible_legend)
    if not (lift or legend):
        return None
    return lift, legend, bool(legend and getattr(plan, "protection_calls", False))


@_core_step("injured_reserve")
def _apply_injured_reserve(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 IR1: modern injured reserve (the last late allocator owner), or the Pro Bowl guard alone (in place)."""
    if not (plan.modern_injured_reserve or plan.injured_reserve_guard):
        return
    module = _core_module("nfl2k5_injured_reserve")
    if module is None:
        raise RuntimeError("Modern injured reserve needs nfl2k5_injured_reserve.")
    mode = "modern" if plan.modern_injured_reserve else "guard"
    progress("Franchise injured reserve" if mode == "modern" else "Franchise injured reserve: the Pro Bowl guard", 0, 0)
    payload, ir_receipt = module.apply(_xbe_bytes(target), mode, standard_guard=plan.console_memory == 128)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) not in (("applied",) if mode == "modern" else ("guard", "previous", "applied")):
        raise RuntimeError("Modern injured reserve: the output does not read back as applied")
    receipt["steps"].append({"step": "injured_reserve", **{k: v for k, v in ir_receipt.items() if k != "reservations"}})
    receipt["result"]["injured_reserve"] = mode


def _apply_backfield_cards(target, receipt, progress):
    cards = _core_module("nfl2k5_backfield_cards")
    _step("backfield_cards")
    progress("Updating the starting backfield cards", 0, 0)
    native, card_receipt = cards.apply(_xbe_bytes(target))
    if not card_receipt["already_applied"]:
        _write_xbe_bytes(target, native)
    receipt["steps"].append({"step": "backfield_cards", **card_receipt})
    receipt["result"]["backfield_cards"] = "applied"


def _upgrade_legacy_pass_protection(payload):
    """b81 combined calibration: Realistic and Custom simulated injuries are calibrated at this release's simulated
    pass-pressure centre, which the pass-protection owner holds (nfl2k5_pass_protection.SIM_CENTRE). An install of that
    owner from v0.8, v0.9 or beta 80 reads "legacy" and is updated in place; a disc without it (or with any other state)
    is returned unchanged, so a single-setting route never adds pass protection. Returns (payload, receipt or None).

    b81 I38 (the pass start bonus) and the preset gate (coordinator 2026-12-05): a disc that already carries pass protection
    chose it (a full build writes the owner only for ``plan.pass_protection``, on in Advanced and Experimental), so its
    in-place update ends up like a fresh build of that preset and also writes the start bonus. That covers a "legacy"
    install and an "applied" one whose start roll is still retail (beta 80 and the preview discs); an install that already
    has the bonus, and a disc without pass protection, return unchanged and get no bonus."""
    module = _core_module("nfl2k5_pass_protection")
    if module is None:
        return payload, None
    state = module.status(payload)
    if state == "legacy" or (state == "applied" and module.start_bonus_state(payload) == "retail"):
        return module.apply(payload)
    return payload, None


@_core_step("pass_protection")
def _upgrade_pass_protection_in_place(plan, target, receipt, progress):
    """The in-place routes' half of _upgrade_legacy_pass_protection: Realistic and Custom only (Retail keeps the disc's
    simulated sacks as they are, like the simulator, which Retail does not update either)."""
    if plan.sim_qb_injuries not in ("realistic", "custom"):
        return
    payload, upgrade = _upgrade_legacy_pass_protection(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Pass protection: updating the simulated pass-pressure centre", 0, 0)
    _write_xbe_bytes(target, payload)
    module = _core_module("nfl2k5_pass_protection")
    if _xbe_bytes(target) != payload or module.status(payload) != "applied":
        raise RuntimeError("Pass protection: the executable does not read back as applied")
    receipt["steps"].append({"step": "pass_protection", **{k: v for k, v in upgrade.items() if k != "reservations"}})
    receipt["result"]["pass_protection"] = "applied"


def _cpu_kick_aim_with_kicking(payload):
    """b81 scoring: the CPU place-kick aim repair travels with the kicking fixes, so an in-place copy of a built disc
    (update-v09, edit-sim-qb) gets the same kicking bytes as a full build of the same choices."""
    aim = _core_module("nfl2k5_cpu_kick_aim")
    kick_rules = _core_module("nfl2k5_kick_rules")
    if aim is None or kick_rules is None or kick_rules.status(payload) not in ("applied", "power_only"):
        return payload, None
    if aim.status(payload) == "applied":
        return payload, {"owner": aim.OWNER, "already_applied": True, "changed_bytes": 0}
    return aim.apply(payload)            # refuses bytes that are neither retail nor the repair


def _cpu_decisions_current(payload):
    """Beta 81 fake kicks: an installed Modern 2 with the late rule (the v0.8 and v0.9 releases carry b778_late) is brought
    to the current template, so an in-place update of a built disc (update-v09) gets the CPU decisions of a full build
    (no fake kick before fourth down). Anything else is left alone: (payload, None)."""
    money = tt.cpu_money_downs_patch
    settings = money.read_settings(payload) or {}
    if settings.get("level") != "modern2" or not settings.get("late_policy"):
        return payload, None
    if settings.get("variant") == money.CURRENT_LATE:
        return payload, {"owner": money.OWNER, "already_applied": True, "changed_bytes": 0}
    return money.apply(payload, level="modern2")      # upgrade_to_modern2: refuses foreign or mixed bytes


def _apply_cpu_decisions_in_place(target, receipt, progress):
    patched, decisions = _cpu_decisions_current(_xbe_bytes(target))
    if decisions is None:
        return
    progress("CPU decisions: no fake kicks before fourth down", 0, 0)
    if decisions.get("changed_bytes"):
        _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched:
            raise ValueError("The CPU decisions update did not read back.")
    receipt["steps"].append({"step": "cpu_money_downs", **{k: v for k, v in decisions.items() if k != "reservations"}})
    receipt["result"]["cpu_money_downs"] = "modern2"


def _apply_cpu_kick_aim_in_place(target, receipt, progress):
    patched, aim_receipt = _cpu_kick_aim_with_kicking(_xbe_bytes(target))
    if aim_receipt is None:
        return
    progress("Repairing CPU place-kick aim", 0, 0)
    if aim_receipt["changed_bytes"]:
        _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched:
            raise ValueError("The CPU place-kick aim repair did not read back.")
    receipt["steps"].append({"step": "cpu_kick_aim", **aim_receipt})
    receipt["result"]["cpu_kick_aim"] = "applied"


def _cpu_kick_range_with_kicking(payload):
    """b81 sim kickoff (SC3, coordinator ruling 11/29): the CPU kicker range helper travels with the kicking fixes and the
    CPU aim repair (CPU kickers of CPU teams only; a person's kicks are untouched). It is a late pool owner, so every
    route installs it after its last allocator owner. (payload, None) when the image has no kicking fixes."""
    from . import nfl2k5_cpu_kick_range as kick_range   # (a static import: the module is in the provider closure)
    aim = _core_module("nfl2k5_cpu_kick_aim")
    kick_rules = _core_module("nfl2k5_kick_rules")
    if aim is None or kick_rules is None or aim.status(payload) != "applied" \
            or kick_rules.status(payload) not in ("applied", "power_only") or not space_is_scaleout(payload):
        return payload, None                            # (its pool page needs the sealed 128 MB scale-out image)
    patched, result = kick_range.apply(payload)        # refuses bytes that are neither retail nor this owner's
    return patched, {k: v for k, v in result.items() if k not in ("reservations", "allocation")}


PREVIOUS_DYNAMIC_KICKOFF_CPU = (90, 90)   # the CPU aim / touchback choice every build wrote before 11/29


def _dynamic_kickoff_cpu_current(payload):
    """b81 sim kickoff: an in-place copy of a built disc gets the dynamic kickoff's current CPU aim and touchback choice
    (nflverse 2025's decision rates), as a full build of the same choices writes them, when the disc carries the previous
    defaults (90/90); a disc built with its own values keeps them. (payload, None) when nothing changes."""
    from . import nfl2k5_dynamic_kickoff as kickoff
    if kickoff.status(payload) != "applied":
        return payload, None
    have = kickoff.read_settings(payload)
    if (have["cpu_landing_probability"], have["cpu_touchback_probability"]) != PREVIOUS_DYNAMIC_KICKOFF_CPU:
        return payload, None
    patched, result = kickoff.retune_cpu(payload, cpu_landing_probability=kickoff.CPU_LANDING_PROBABILITY,
                                         cpu_touchback_probability=kickoff.CPU_TOUCHBACK_PROBABILITY)
    return patched, {k: v for k, v in result.items() if k != "edits"}


def _apply_dynamic_kickoff_cpu_in_place(target, receipt, progress):
    patched, retune = _dynamic_kickoff_cpu_current(_xbe_bytes(target))
    if retune is None:
        return
    progress("Dynamic kickoff: CPU aim and touchback choice", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise ValueError("The dynamic kickoff settings did not read back.")
    receipt["steps"].append({"step": "dynamic_kickoff_cpu", **retune})
    receipt["result"]["dynamic_kickoff_cpu"] = "applied"


def _build_has_kicking_for_late_owners(target) -> bool:
    """Payload-aware guard for modded-source rebuilds with kicking unchecked: True when target already carries
    kicking fixes + CPU kick aim + scale-out (so SC3/SC3b replay/upgrade instead of being silently skipped); False
    on synthetic/unreadable images or sources without kicking installed."""
    try:
        payload = _xbe_bytes(target)
        aim = _core_module("nfl2k5_cpu_kick_aim")
        kick_rules = _core_module("nfl2k5_kick_rules")
        return (aim is not None and kick_rules is not None
                and aim.status(payload) == "applied"
                and kick_rules.status(payload) in ("applied", "power_only")
                and space_is_scaleout(payload))
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return False


def _build_has_sim_outcomes(target) -> bool:
    """Payload-aware guard for modded-source rebuilds with sim_realism unchecked: True when target already carries
    nfl2k5_sim_outcomes (so sim_outcomes_r3 replays/upgrades); False on synthetic/unreadable images."""
    try:
        payload = _xbe_bytes(target)
        outcomes = _core_module("nfl2k5_sim_outcomes")
        return outcomes is not None and outcomes.status(payload) == "applied"
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return False


@_core_step("cpu_kick_range")
def _apply_cpu_kick_range_in_place(target, receipt, progress):
    patched, range_receipt = _cpu_kick_range_with_kicking(_xbe_bytes(target))
    if range_receipt is None:
        return
    progress("CPU kicker range", 0, 0)
    if range_receipt.get("changed_bytes"):
        _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched:
            raise ValueError("The CPU kicker range did not read back.")
    receipt["steps"].append({"step": "cpu_kick_range", **range_receipt})
    receipt["result"]["cpu_kick_range"] = "applied"


def _cpu_long_fg_with_kicking(payload):
    """b81 sim kickoff (SC3b, coordinator ruling 11/30): CPU fourth-down long field goal decision helper travels right
    after SC3 with the kicking fixes and the CPU aim repair (CPU clubs only; a person's club is untouched). Late pool
    owner appended after CPU kicker range. (payload, None) when the image lacks the kicking fixes or scale-out."""
    from . import nfl2k5_cpu_long_fg as long_fg       # (static import: module is in the provider closure)
    aim = _core_module("nfl2k5_cpu_kick_aim")
    kick_rules = _core_module("nfl2k5_kick_rules")
    if aim is None or kick_rules is None or aim.status(payload) != "applied" \
            or kick_rules.status(payload) not in ("applied", "power_only") or not space_is_scaleout(payload):
        return payload, None
    patched, result = long_fg.apply(payload)
    return patched, {k: v for k, v in result.items() if k not in ("reservations", "allocation")}


@_core_step("cpu_long_fg")
def _apply_cpu_long_fg_in_place(target, receipt, progress):
    patched, long_fg_receipt = _cpu_long_fg_with_kicking(_xbe_bytes(target))
    if long_fg_receipt is None:
        return
    progress("CPU long field goals", 0, 0)
    if long_fg_receipt.get("changed_bytes"):
        _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched:
            raise ValueError("The CPU long field goals helper did not read back.")
    receipt["steps"].append({"step": "cpu_long_fg", **long_fg_receipt})
    receipt["result"]["cpu_long_fg"] = "applied"


def _verify_history_pool_final(target, receipt) -> None:
    """b81 round 6 (review R6.4): on the finished executable, the career history pool fix is applied, its site D form is
    the club form exactly when franchise history is installed, and the rollover's retail `call 0x14ED90` at 0x247C7D
    (which the completion knows the rollover by) is intact."""
    if receipt["result"].get("history_pool") != "applied":
        return
    module = _core_module("nfl2k5_history_pool")
    payload = _xbe_bytes(target)
    if module.status(payload) != "applied":
        raise ValueError("The career history pool fix did not survive the final archive pass.")
    if not module.rollover_call_intact(payload):
        raise ValueError("The career history pool fix needs the game's own season-rollover call at 0x247C7D, and "
                         "another change replaced it. The franchise's early-folded seasons would not be finished.")
    history = _core_module("nfl2k5_history")
    want = "club" if history is not None and history.status(payload) in ("applied", "previous") else "sum"
    if module.variant(payload) != want:
        raise ValueError(f"The career history pool fix has the {module.variant(payload)} form, but this disc "
                         f"{'carries' if want == 'club' else 'does not carry'} franchise history.")


def _season_awards_upgrade(payload):
    """b81 awards (review M1): the released v0.9 executable carries the beta-80 honors and champions owners and no award
    vote, so its honors owner reads "previous"; the v0.9 update upgrades it in place to this release's (honors.apply:
    the champions links and the award vote's fixed page appended at 0x1531000; no existing allocation moves), as a full
    build has it. Any other state is returned unchanged: the update never adds the honors page to a disc without it.
    Returns (payload, receipt or None)."""
    honors = _core_module("nfl2k5_honors")
    if honors is None or honors.status(payload) != "previous":
        return payload, None
    return honors.apply(payload)


def _apply_season_awards_in_place(target, receipt, progress):
    """The v0.9 update's write of _season_awards_upgrade, at the same point of its chain."""
    patched, upgrade = _season_awards_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise: modern season award vote and All-Pro team", 0, 0)
    _write_xbe_bytes(target, patched)
    honors, awards = _core_module("nfl2k5_honors"), _core_module("nfl2k5_awards")
    if _xbe_bytes(target) != patched or honors.status(patched) != "applied" or awards.status(patched) != "applied":
        raise RuntimeError("The season award vote update did not read back as applied.")
    receipt["steps"].append({"step": "season_awards", **{k: v for k, v in upgrade.items()
                                                         if k not in ("edits", "reservations")}})
    receipt["result"]["season_awards"] = "applied"


def _history_pool_upgrade(payload):
    """b81 history-pool ("fix the history storage for franchise now"): an in-place copy of a built disc (update-v09,
    edit-sim-qb, edit-gadget) carries the career-history pool's current revision, as a full build of it does. An earlier
    revision (beta-80 / v0.9, or a b81 one) reads "previous" and is upgraded in place (the engine sites that changed,
    the same bytes a full build writes); a disc without the fix, or with this release's, is returned unchanged: a
    single-setting route never adds it. Returns (payload, receipt or None).
    b81 HP1b: the variant follows the executable: the club variant (folded TEAM words pack Boyer-Moore club + season
    count) when it carries franchise history (nfl2k5_history applied or previous), the default otherwise. When
    nfl2k5_history itself is at its earlier b780 revision ("previous"), it is upgraded in place alongside the pool so
    writer and reader stay matched."""
    module = _core_module("nfl2k5_history_pool")
    state = None if module is None else module.status(payload)
    if state not in ("previous", "applied"):
        return payload, None
    history = _core_module("nfl2k5_history")
    hist_state = None if history is None else history.status(payload)
    club = hist_state in ("applied", "previous")
    prs = _core_module("nfl2k5_pass_rush_stats")
    prs_upgrade = prs is not None and prs.can_upgrade_in_place(payload)
    if state == "applied" and (module.variant(payload) == "club") == club and hist_state != "previous" and not prs_upgrade:
        return payload, None
    hist_receipt = None
    if hist_state == "previous":
        payload, hist_receipt = history.apply(payload)
    if state == "previous" or (module.variant(payload) == "club") != club:
        payload, pool_receipt = module.apply(payload, club=True) if club else module.apply(payload)
    else:
        pool_receipt = {"owner": module.OWNER, "status": "applied", "variant": module.variant(payload),
                        "already_applied": True, "edits": [], "changed_bytes": 0}
    if hist_receipt is not None:
        pool_receipt = {**dict(pool_receipt), "history_upgraded": True}
    if prs_upgrade:
        payload, _prs_receipt = prs.apply(payload)
        pool_receipt = {**dict(pool_receipt), "pass_rush_stats_upgraded": True}
    return payload, pool_receipt


def _rookie_faces_upgrade(payload):
    """b81 rookie-faces (the owner, 11/25: "The ugly faces should be very rare"): an in-place copy of a built disc
    (update-v09, edit-sim-qb, edit-gadget) carries rookie faces' current revision, as a full build does. The released
    v0.9 revision (b780 GEN1, "previous") is upgraded in place by nfl2k5_rookie_faces.upgrade_xbe (the code and table a
    full build writes, from the disc's own name tables and the bank; the rookie hair pointer is kept); any other state
    is returned unchanged: a single-setting route never adds rookie faces. Returns (payload, receipt or None)."""
    module = _core_module("nfl2k5_rookie_faces")
    if module is None:
        return payload, None
    return module.upgrade_xbe(payload)


def _league_aging_upgrade(payload):
    """b81 league-aging: an in-place copy of a built disc (update-v09, edit-sim-qb, edit-gadget) carries the current
    revision of player development, as a full build does: nfl2k5_progression (aging clock and tables, retirement, the
    class generator's rookie birth base) and nfl2k5_weekly_progression (young producers' weekly step), each only when it
    reads "legacy" (an earlier release of that owner). A retail owner stays retail: a single-setting route never adds
    one. Review M1 (11/26): nfl2k5_star_career holds a table built from the aging curves progression rewrites, so an
    installed star_career (applied or its "previous" revision) is read before and re-derived in place after, by the same
    rule a full build uses (its gem threshold ranked from the new table, review M2). Returns (payload, receipt or None)."""
    receipt = {}
    star = _core_module("nfl2k5_star_career")
    star_body = star.installed_body(payload) if star is not None else None
    progression = _core_module("nfl2k5_progression")
    if progression is not None and progression.status(payload) == "legacy":
        payload, step = progression.apply(payload)
        receipt["progression"] = {k: step.get(k) for k in ("changed_bytes", "upgraded_from_legacy", "rookie_birth")}
    weekly = _core_module("nfl2k5_weekly_progression")
    if weekly is not None and weekly.status(payload) == "legacy":
        payload, step = weekly.apply(payload)
        receipt["weekly_progression"] = {k: step.get(k) for k in ("status", "upgraded_from_legacy", "changed_bytes",
                                                                   "young_step")}
    depth_locks = _core_module("nfl2k5_depth_locks")
    if depth_locks is not None and depth_locks.status(payload) == "legacy":
        payload, step = depth_locks.apply(payload)
        receipt["depth_locks"] = {k: step.get(k) for k in ("status", "revision", "upgraded_from", "changed_bytes")}
    if star_body is not None:
        payload, step = star.refresh(payload, star_body)
        if step is not None:
            receipt["star_career"] = {k: step.get(k) for k in ("status", "changed_bytes", "gem_potential", "gem_rows")}
    return payload, (receipt or None)


def _apply_league_aging_in_place(target, receipt, progress):
    """The v0.9 update's write of _league_aging_upgrade, after rookie faces and before the history pool."""
    patched, upgrade = _league_aging_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise: player development update (aging, retirement, draft-class ages)", 0, 0)
    _write_xbe_bytes(target, patched)
    if (_xbe_bytes(target) != patched
            or ("progression" in upgrade and _core_module("nfl2k5_progression").status(patched) != "applied")
            or ("weekly_progression" in upgrade
                and _core_module("nfl2k5_weekly_progression").status(patched) != "applied")
            or ("depth_locks" in upgrade and _core_module("nfl2k5_depth_locks").status(patched) != "applied")
            or ("star_career" in upgrade and _core_module("nfl2k5_star_career").status(patched) != "applied")):
        raise RuntimeError("The player development update did not read back as applied.")
    receipt["steps"].append({"step": "league_aging", **upgrade})
    receipt["result"]["league_aging"] = "applied"


def _squads_upgrade(payload):
    """b81 squads (PS5, PS2; the owner's 11/29 ruling "Go with recs"): an in-place copy (update-v09, edit-sim-qb, edit-gadget) carries
    the 16-man practice squads as a full build does: the roster capacity runtime of beta 79 to the beta 81 previews
    (nfl2k5_roster_arena_growth "previous", pre-squads) is upgraded in place to the one that turns the 16 reserves and the
    international 17th on when an arena loads, and the franchise economy, when it reads "legacy", to its current
    revision (the 16-man fill, promotion before a free-agent signing). Returns (payload, receipt or None)."""
    receipt = {}
    growth = _core_module("nfl2k5_roster_arena_growth")
    if growth is not None and growth.status(payload) == "previous" and growth.read_settings(payload).get("pre_squads"):
        settings = growth.read_settings(payload)
        payload, step = growth.apply(payload, reserves_16=False, created_teams_extra=settings["created_teams_extra"],
                                     capacity=True)
        receipt["roster_arena"] = {k: step.get(k) for k in ("upgraded", "previous_revision", "changed_bytes",
                                                            "reserve_limit", "eligible_reserve_limit")}
    economy = _core_module("nfl2k5_franchise_economy")
    if economy is not None and economy.status(payload) == "legacy":
        payload, step = economy.apply(payload)
        receipt["franchise_economy"] = {k: step.get(k) for k in ("revision", "upgraded_from", "changed_bytes")}
    payload, memo = _economy_rank_memo(payload)   # b81 triage T: an in-place copy without team building, as a full build
    if memo is not None:
        receipt["economy_rank_memo"] = memo
    return payload, (receipt or None)


def _sim_rb_injuries_upgrade(payload):
    """b81 economy2 (LA8): an in-place copy (edit-sim-qb, edit-gadget; update-v09 already upgrades it through
    _sportscenter_news_upgrade) carries the halfback carry rotation's current revision (8%, upgrading an earlier 2%
    beta-81, beta-80 or beta-79 install in place). Returns (payload, receipt or None)."""
    roll = _core_module("nfl2k5_sim_rb_injuries")
    if roll is not None and roll.status(payload) == "previous":
        return roll.apply(payload)
    return payload, None


def _apply_squads_in_place(target, receipt, progress):
    """The in-place routes' write of _squads_upgrade (the executable), after the route's own writers."""
    patched, upgrade = _squads_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise: practice squads of 16 (roster capacity runtime, economy)", 0, 0)
    _write_xbe_bytes(target, patched)
    if (_xbe_bytes(target) != patched
            or ("roster_arena" in upgrade and _core_module("nfl2k5_roster_arena_growth").status(patched) != "applied")
            or ("franchise_economy" in upgrade
                and _core_module("nfl2k5_franchise_economy").status(patched) != "applied")):
        raise RuntimeError("The practice squads update did not read back as applied.")
    if set(upgrade) == {"economy_rank_memo"}:     # b81 triage T: only the economy's rank memo was added
        receipt["steps"].append({"step": "economy_rank_memo", **upgrade["economy_rank_memo"]})
        return
    receipt["steps"].append({"step": "practice_squads", **upgrade})
    receipt["result"]["practice_squads"] = "applied"


# b81 v09-update (coordinator 12/10, reviewer 3's table B1b): executable owners a full build installs whose released v0.9
# form the owner's own apply() upgrades in place, so the update brings them as a full build has them. Each row: the
# receipt key, the module, the state the released v0.9 executable reads (the update refuses any other before it copies),
# and the call. Every row rides EVERY v0.9 update (V09_UPDATE_TRUTH says why, by the features that depend on it). Order:
# the full build's late-owner order among them; none moves an allocation (each rewrites its own sites or its own space).
_V09_CATCH_UP = (
    ("sim_stats", "nfl2k5_sim_stats", "previous", "apply"),
    ("returner_fix", "nfl2k5_returner_fix", "legacy", "apply"),
    ("coin_defer", "nfl2k5_coin_defer", "previous", "apply"),
    ("coach_career_fix", "nfl2k5_coach_career_fix", "previous", "apply"),
    ("load_user_team_guard", "nfl2k5_load_user_team_guard", "previous", "apply"),
    ("modern_clock_led", "nfl2k5_clock_led", "legacy", "apply"),
    ("modern_numbers", "nfl2k5_modern_numbers", "retail", "modern"),
    ("resign_speech", "nfl2k5_resign_speech", "retail", "apply"),
)


# b81 v09-update (coordinator 12/10, task 4): what each v0.9 update choice brings, checkable against the code. One row
# per receipt step of _update_v09_disc ("v09_update"): (step, when, owners, what the player sees). "when" is "every"
# (every v0.9 update) or the choice it rides with (_v09_update_when). "owners" are the inspect() keys the step moves on
# the executable (test_b81_v09_update_catch_up pins them on the Studio's own preflight chain). Steps without a receipt key
# are named with a leading "+" (the update has always written them without one).
V09_UPDATE_TRUTH = (
    ("autosave_notices", "every", (), "Auto Save's three notices say MyNFL (the earlier Auto Save code stays)"),
    ("text_fit_xbe", "every", (), "clipped menu text fixes in the game executable"),
    ("text_fit_pack", "every", (), "clipped menu text fixes in the disc's text pack"),
    ("draft_clock", "every", ("franchise_draft_clock",), "draft clock help line"),
    ("save_list_type_guard", "save_list_type_guard", ("save_list_type_guard",), "boot save-list repair"),
    ("modern_injured_reserve", "modern_injured_reserve", ("injured_reserve", "modern_injured_reserve"),
     "modern injured reserve (also with Simulated injuries above zero)"),
    ("backfield_cards", "backfield_cards", ("backfield_cards",), "starting backfield cards"),
    ("franchise_economy", "every", ("franchise_economy",), "this release's franchise economy (practice squads, contracts)"),
    ("team_building", "team_building", ("team_building",), "CPU team building"),
    ("sim_qb_injuries", "sim_qb_injuries", (), "the Simulated injuries setting (Retail keeps the released simulation)"),
    ("+sim_simulator", "sim_simulator", ("sim_qb_injuries", "sim_realism", "sim_realism_revision", "sim_outcomes",
                                         "sim_scoring", "pass_protection"),
     "Realistic or Custom: injuries at every position, the simulated-season realism, game outcomes, simulated kicking "
     "and pass protection"),
    ("+cpu_kick_aim", "every", ("cpu_kick_aim",), "CPU kick aim with the kicking fixes"),
    # qb_room and cpu_trades are receipt steps only when they write bytes (fbcedb4ac): Retail on the released v0.9
    # changes nothing and is listed under v09_update_kept instead
    ("qb_room", "qb_room_realistic", (), "the quarterback room setting (Realistic; Retail keeps the released rules)"),
    ("+qb_room_realistic", "qb_room_realistic", ("qb_room",), "the quarterback room rules (Realistic or Custom, or the "
                                                              "quarterback room setting on Realistic)"),
    ("+qb_floor", "qb_floor", ("qb_floor",), "the quarterback floor (Simulated injuries above zero)"),
    ("cpu_trades", "cpu_trades_realistic", (), "the computer trades setting (Realistic; Retail keeps the released "
                                                 "trades)"),
    ("+cpu_trades_realistic", "cpu_trades_realistic", ("cpu_trades",), "computer trades at every position"),
    ("cpu_decisions", "every", (), "CPU fourth-down and fake-kick decisions"),
    ("season_awards", "every", ("honors_page",), "the season award vote, All-Pro team and defensive credit"),
    ("gadget_play", "gadget_play", ("gadget_play",), "the gadget player on gadget plays"),
    ("rookie_faces", "every", ("rookie_faces",), "draft prospect face draw"),
    ("league_aging", "every", ("progression", "weekly_progression", "depth_locks", "draft_class"),
     "player development: aging, retirement, draft-class ages, depth locks"),
    ("class_templates", "every", (), "draft class templates in the main roster"),
    ("history_pool", "every", ("history_pool",), "career history pool"),
    ("overtime", "every", ("overtime",), "playoff overtime crash fix"),
    ("show_block_guard", "every", ("show_block_guard",), "show block guard"),
    ("injury_season_end", "every", (), "season-ending injury reports"),
    ("sim_rb_injuries", "every", ("sim_rb_injuries",), "halfback carry rotation"),
    ("sportscenter_news", "every", (), "SportsCenter news"),
    ("playoff_picture", "every", ("playoff_picture",), "the playoff picture's \"Missed Playoffs\" label (in place of the "
                                                    "clipped \"Better Luck Next Year\")"),
    ("compensatory_picks", "every", ("compensatory_picks",), "compensatory draft picks"),
    ("edge_badge", "every", (), "EDGE badge"),
    ("cpu_kick_range", "every", ("cpu_kick_range",), "CPU kicker range"),
    ("cpu_long_fg", "every", ("cpu_long_fg",), "CPU long field goals"),
    ("sim_outcomes_r3", "sim_simulator", ("sim_outcomes_r3",), "simulated game outcomes, third revision"),
    ("sim_int_tail", "sim_simulator", ("sim_int_tail",), "simulated interception tail"),
    ("dynamic_kickoff_cpu", "every", (), "played kickoff CPU settings"),
    ("practice_squads", "every", ("roster_arena_growth", "reserves_16"), "practice squads of 16"),
    ("practice_squads_roster", "every", (), "the main roster in the 16-man practice squad layout"),
    ("+sportscenter_lines", "every", (), "SportsCenter's playoff picture, sign-off and Primetime Players lines (17 bytes "
                                         "of the wrapup director on the disc)"),
    ("sim_stats", "every", ("sim_stats",), "Games Played for substitutes in simulated games (the award vote's 12-game "
                                           "floor reads it)"),
    ("returner_fix", "every", ("returner_fix",), "SPECIAL returner display and the kick/punt returner choice"),
    ("coin_defer", "every", ("coin_defer",), "CPU opening-toss deferral (each game starts with none; the loser's menu "
                                             "starts on Receive)"),
    ("coach_career_fix", "every", ("coach_career_fix",), "coach records and Owner Firing"),
    ("load_user_team_guard", "every", ("load_user_team_guard",), "Franchise load guard for saved coaching gameplans"),
    ("modern_clock_led", "every", ("modern_clock_led",), "modern stadium LED clock digits"),
    ("modern_numbers", "every", ("modern_numbers",), "modern jersey numbers for players who join a club"),
    ("resign_speech", "every", (), "the SportsCenter re-signing speech reads the economy's real dollars"),
)
# The owners a full build installs that the v0.9 update leaves as they are on the released disc, and why (task 1
# classes: "rebuild" = this release refuses the v0.9 form in place (layout grew, an allocation would move, or it is
# linked to the earlier MyCareer), "disc data" = needs roster, art, audio or text data an executable update does not
# write). Keys are inspect() keys, else the module's name after "nfl2k5_". Besides these, everything a full build puts in
# the disc's data (2026 rosters and portraits, uniforms and helmets, stadium art, the retail Gillette Stadium, prospect
# cutouts) comes only with a build from the retail disc.
V09_UPDATE_STAYS = (
    ("pass_rush_stats", "rebuild", "Pass rush stats: the beta 80 layout is smaller than this release's (Offensive Line "
                                   "League Leaders games floor, line pressure rates); its defender pressures and QB hits, "
                                   "which the award vote reads, use the same rates as this release"),
    ("franchise_autosave", "rebuild", "Auto Save: the earlier code is linked to the earlier MyCareer"),
    ("my_career", "rebuild", "MyCareer (beta 80)"),
    ("my_career_home", "rebuild", "Career Home (beta 80, linked to MyCareer)"),
    ("history_screen", "rebuild", "Franchise History screen (beta 80)"),
    ("franchise_history", "rebuild", "Team History footer: Player Progress keeps its own footer on v0.9"),
    ("player_progress", "rebuild", "Player Progress keeps its own footer (hosted by Team History in a full build)"),
    ("scorebug_runtime", "rebuild", "scorebug effects: the native menu hook cannot be updated in place"),
    ("front_office_delegation", "rebuild", "Front Office delegation: adding it would move an existing allocation"),
    ("guardian_overlay", "rebuild", "Guardian overlay: needs the complete owner union of a full build"),
    ("punter_holder", "disc data", "kick holder: the released disc keeps the beta 77 punter override (the punter holds); "
                                   "a full build sets the holder in the roster instead"),
    ("history", "rebuild", "folded career history (club with most seasons): needs the Team History footer host"),
    ("offset_toss", "rebuild", "offset shotgun pitch flip: adding it would move an existing allocation"),
    ("hair_styles", "disc data", "hair styles set E: the new meshes are in the player models on the disc"),
    ("helmet_side_numbers", "disc data", "helmet side numbers: the kits' helmet-number route is disc data"),
    ("captain_patch", "disc data", "captain patches: chest decal geometry and textures on the disc"),
    ("alt_fields", "disc data", "alternate field art: field textures in the uniform packages"),
)
# Requirements the update enforces before it copies anything (_v09_update_missing): (step, needs, when it applies).
V09_UPDATE_REQUIRES = (
    ("season_awards", "sim_stats", "always: the vote's defensive peers need 12 games, credited by sim_stats revision 2"),
    ("team_building", "franchise_economy", "always: team building reads this release's economy"),
    ("qb_room", "modern_injured_reserve", "injuries above zero: the floor needs modern injured reserve"),
    ("cpu_trades", "modern_injured_reserve", "Realistic trades: the owner's needs include modern injured reserve"),
    ("sim_outcomes_r3", "sim_qb_injuries", "always: a pool owner over the simulated-season realism"),
    ("sim_int_tail", "sim_qb_injuries", "always: over the simulated-season realism"),
    ("practice_squads", "franchise_economy", "always: the 16-man fill is the economy's"),
    ("franchise_economy", "resign_speech", "always: the speech getters must read the economy's units (a full build "
                                           "installs them together)"),
)


def _v09_update_when(plan, when):
    """Whether a V09_UPDATE_TRUTH row's choice is in this v0.9 update plan."""
    simulator = plan.sim_qb_injuries in ("realistic", "custom")
    if when == "every":
        return True
    if when in V09_UPDATE_CHOICES:
        return bool(getattr(plan, when))
    if when == "sim_qb_injuries":
        return plan.sim_qb_injuries is not None
    if when == "sim_simulator":
        return simulator
    room_level, cpu_level = _v09_room_and_trades(plan)
    if when == "qb_room":
        return room_level is not None
    if when == "qb_room_realistic":
        return room_level == "realistic"
    if when == "qb_floor":
        return _qb_injuries_above_zero(plan)
    if when == "cpu_trades":
        return cpu_level is not None
    if when == "cpu_trades_realistic":
        return cpu_level == "realistic"
    raise ValueError(f"unknown v0.9 update choice {when!r}")


def _v09_room_and_trades(plan):
    """(quarterback room level, computer trades level) the v0.9 update writes, by the rules of _qb_room_plan and
    _cpu_trades_plan with the released disc's needs: the room's piece 3 needs are met there (the economy and the
    practice squad); the room's quarterback trades and computer trades at every position also need modern injured
    reserve, which the disc has only when this update adds it (test_b81_v09_update_catch_up pins this on the writer)."""
    from .nfl2k5_build_settings import qb_room_level
    piece3 = qb_room_level(plan.qb_room, plan.sim_qb_injuries)
    injuries = _qb_injuries_above_zero(plan)
    room = "realistic" if injuries or piece3 == "realistic" else ("retail" if piece3 is not None or
                                                                 plan.sim_qb_injuries is not None else None)
    level = plan.cpu_trades
    if level is None:
        if room is None:
            return room, None
        level = "realistic" if injuries and piece3 == "realistic" else "retail"
    if level == "realistic" and not plan.modern_injured_reserve:
        return room, None
    return room, level


def v09_update_steps(plan):
    """The receipt steps (V09_UPDATE_TRUTH) a v0.9 update plan brings, in the table's order (no "+" rows)."""
    return [step for step, when, _owners, _what in V09_UPDATE_TRUTH
            if not step.startswith("+") and _v09_update_when(plan, when)]


def _v09_update_missing(plan, steps):
    """V09_UPDATE_REQUIRES rows this update would break: [(step, needs)]."""
    injuries = _qb_injuries_above_zero(plan)
    missing = []
    for step, needs, _why in V09_UPDATE_REQUIRES:
        if step not in steps or needs in steps:
            continue
        if step == "qb_room" and not injuries:
            continue
        if step == "cpu_trades" and _v09_room_and_trades(plan)[1] != "realistic":
            continue
        missing.append((step, needs))
    return missing


def _v09_catch_up_upgrade(payload):
    """b81 v09-update: the _V09_CATCH_UP owners upgraded in place, after every other executable step of the update.
    Returns (payload, receipt or None)."""
    receipt = {}
    for key, name, state, how in _V09_CATCH_UP:
        module = _core_module(name)
        if module is None:   # as the neighbouring steps: an installation without the owner leaves it as it is
            continue
        found = module.status(payload)
        if found != state:
            raise ValueError(f"The v0.9 update expected {key} to read {state} on the released v0.9 executable; it reads "
                             f"{found}. Build from your retail disc.")
        payload, step = module.set_mode(payload, "modern") if how == "modern" else module.apply(payload)
        if module.status(payload) != "applied":
            raise RuntimeError(f"The v0.9 update of {key} did not read back as applied.")
        receipt[key] = {"from": state, "changed_bytes": step.get("changed_bytes"),
                        **{k: step.get(k) for k in ("revision", "upgraded_from") if step.get(k) is not None}}
    return payload, (receipt or None)


def _apply_v09_catch_up_in_place(target, receipt, progress):
    """The v0.9 update's write of _v09_catch_up_upgrade, at the same point of its chain (after the practice squads)."""
    patched, upgrade = _v09_catch_up_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise and game fixes: this release's revisions of the v0.9 owners", 0, 0)
    _write_xbe_bytes(target, patched)
    final = _xbe_bytes(target)
    if final != patched or any(_core_module(name).status(final) != "applied"
                               for key, name, _state, _how in _V09_CATCH_UP if key in upgrade):
        raise RuntimeError("The v0.9 owner updates did not read back as applied.")
    receipt["steps"].append({"step": "v09_catch_up", **upgrade})
    for key in upgrade:
        receipt["result"][key] = "applied"


def _squads_roster(raw):
    """b81 squads (PS5): the main roster resource (ROST) in the 16-reserve capacity layout (nfl2k5_roster_arena
    capacity_layout, in place: the reserve block's flag and every club's international bit, the clubs' metadata), keeping
    the extra created teams it has; unchanged when it is not a capacity arena or already in the layout."""
    arena = _core_module("nfl2k5_roster_arena")
    from .nfl2k5_save_rost import decode
    document = decode(raw)
    if arena is None or arena.capacity_descriptor(raw, document.layout) is None or document.overflow is None:
        return raw
    return arena.capacity_layout(raw, created_teams_extra=document.overflow.extra_teams)[0]


def _squads_roster_pending(source):
    """Whether the in-place routes will write the 16-reserve capacity layout into this disc's main roster: a capacity
    roster whose block has its reserves off, on a disc whose roster capacity runtime turns them on (or will, once the
    route's executable writes run)."""
    growth = _core_module("nfl2k5_roster_arena_growth")
    if growth is None or not growth.read_settings(_xbe_bytes(source)).get("capacity"):
        return False
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(source) as archive:
        entry = archive.entries[5]
        raw = archive.read(entry.virtual_offset, entry.size)
    return _squads_roster(raw) != raw


def _apply_squads_roster_in_place(target, receipt, progress):
    """b81 squads (PS5): an in-place copy's main roster in the 16-reserve capacity layout, as a full build writes it, so a
    new franchise on the updated disc starts with it (the arena runtime would turn it on at load anyway; this keeps the
    disc's executable and roster paired). Existing franchise saves get it from the runtime when they load. Only on a disc
    whose roster capacity runtime reads applied after the route's executable writes."""
    growth = _core_module("nfl2k5_roster_arena_growth")
    if growth is None or growth.status(_xbe_bytes(target)) != "applied" or not _squads_roster_pending(target):
        return
    progress("Franchise: practice squads of 16 (main roster)", 0, 0)
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(target, writable=True) as archive:
        entry = archive.entries[5]
        before = archive.read(entry.virtual_offset, entry.size)
        after = _squads_roster(before)
        if len(after) != len(before):
            raise RuntimeError("The practice squads layout changed the main roster's size.")
        if archive.write(entry.virtual_offset, after) != len(after) or \
                archive.read(entry.virtual_offset, entry.size) != after:
            raise RuntimeError("The practice squads layout did not read back.")
    if _squads_roster_pending(target):
        raise RuntimeError("The practice squads layout did not read back.")
    receipt["steps"].append({"step": "practice_squads_roster", "bytes_changed": sum(a != b for a, b in zip(before, after)),
                             "sha256_before": sha256(before).hexdigest(), "sha256_after": sha256(after).hexdigest()})
    receipt["result"]["practice_squads_roster"] = "applied"


def _class_templates_roster(raw):
    """b81 league-aging (review S2): the main roster resource (ROST) with the class generator's templates as a full
    build's rookie faces step writes them (nfl2k5_rookie_faces.apply_templates); unchanged when they already match."""
    faces = _core_module("nfl2k5_rookie_faces")
    out = bytearray(raw)
    for at, _old, new in faces.template_writes(bytes(raw)):
        out[at] = new
    return bytes(out)


def _class_templates_pending(source):
    """How many template bytes the in-place routes will write into this disc's main roster (0: none, or the disc has
    no rookie faces, the only owner a full build writes them with)."""
    faces = _core_module("nfl2k5_rookie_faces")
    if faces is None or faces.xbe_status(_xbe_bytes(source)) not in ("applied", "previous"):
        return 0
    from . import nfl2k5_roster_records as rr
    with rr._outer_image()(source) as archive:
        entry = archive.entries[faces.MAIN_ROST_OUTER]
        return len(faces.template_writes(archive.read(entry.virtual_offset, entry.size)))


def _apply_class_templates_in_place(target, receipt, progress):
    """b81 league-aging (review S2): an in-place copy (update-v09, edit-sim-qb, edit-gadget) gets the class generator
    templates the merged grade roll was tuned with, as a full build's rookie faces step writes them, so a new franchise
    on the updated disc has a full build's classes. Only on a disc whose rookie faces read applied after the routes'
    executable writes; existing franchise saves keep their own roster copy (as for a full build)."""
    faces = _core_module("nfl2k5_rookie_faces")
    if faces is None or faces.xbe_status(_xbe_bytes(target)) != "applied":
        return
    if not _class_templates_pending(target):
        return
    progress("Draft classes: rookie templates update", 0, 0)
    written = faces.apply_templates(target)
    if _class_templates_pending(target):
        raise RuntimeError("The rookie templates update did not read back.")
    receipt["steps"].append({"step": "class_templates", **written})
    receipt["result"]["class_templates"] = "applied"


def _apply_rookie_faces_in_place(target, receipt, progress):
    """The v0.9 update's write of _rookie_faces_upgrade, after the route's own writers and before the history pool."""
    patched, upgrade = _rookie_faces_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Draft classes: rookie faces update (homely and ugly prospect faces made rare)", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_rookie_faces").xbe_status(patched) != "applied":
        raise RuntimeError("The rookie faces update did not read back as applied.")
    receipt["steps"].append({"step": "rookie_faces", **{k: v for k, v in upgrade.items() if k != "edits"},
                             "edits": upgrade.get("edits", [])})
    receipt["result"]["rookie_faces"] = "applied"


def _apply_history_pool_in_place(target, receipt, progress):
    """The in-place routes' write of _history_pool_upgrade, after the route's own writers."""
    patched, upgrade = _history_pool_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise: career history pool update", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_history_pool").status(patched) != "applied":
        raise RuntimeError("The career history pool update did not read back as applied.")
    receipt["steps"].append({"step": "history_pool", **{k: v for k, v in upgrade.items() if k != "edits"},
                             "edits": upgrade.get("edits", [])})
    receipt["result"]["history_pool"] = "applied"


def _sportscenter_news_upgrade(payload):
    """b81 sportscenter: the v0.9 update carries what a full build of this release writes for SportsCenter: the
    halfback roll's earlier revision (beta-80 / v0.9, or beta-79) is upgraded in place to the one that posts its news
    row, the 18-week calendar's injury return boundary is repaired (nfl2k5_season_length.repair_injury_season_end, as
    the build's season step does), and SportsCenter news is installed, or its mode switched, on a 128 MB scale-out
    executable (its fixed page goes in place after every other owner). Returns (payload, receipt or None)."""
    receipt = {}
    roll = _core_module("nfl2k5_sim_rb_injuries")
    if roll is not None and roll.status(payload) == "previous":
        payload, receipt["sim_rb_injuries"] = roll.apply(payload)
    # review N3: the calendar owner's injury return boundary (SportsCenter's Injured Reserve page reads its class)
    season = _core_module("nfl2k5_season_length")
    if season is not None and season.group_status(payload, "season_length") == "applied":
        repaired, boundary = season.repair_injury_season_end(payload)
        if not boundary["already_applied"]:
            payload, receipt["injury_season_end"] = repaired, boundary
    news = _core_module("nfl2k5_sportscenter_news")
    if (news is not None and tt.k128_patch.read_settings(payload).get("require_128") is True
            and space_is_scaleout(payload)):
        patched, news_receipt = news.apply(payload)
        if not news_receipt.get("already_applied"):
            payload, receipt["sportscenter_news"] = patched, news_receipt
    return payload, (receipt or None)


def _apply_sportscenter_news_in_place(target, receipt, progress):
    """The v0.9 update's write of _sportscenter_news_upgrade, after the route's own writers."""
    patched, upgrade = _sportscenter_news_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("SportsCenter news", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise RuntimeError("The SportsCenter news update did not read back as written.")
    for step, step_receipt in upgrade.items():
        receipt["steps"].append({"step": step, **{k: v for k, v in step_receipt.items() if k != "reservations"}})
        receipt["result"][step] = "applied"


def _apply_playoff_picture_in_place(target, receipt, progress):
    """The v0.9 update's write of _playoff_picture_upgrade (the "Missed Playoffs" label), in the expected chain's place."""
    patched, upgrade = _playoff_picture_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Showing the seven-seed playoff picture and previews", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched:
        raise RuntimeError("The playoff picture's bubble status label did not read back as written.")
    receipt["steps"].append({"step": "playoff_picture", **{k: v for k, v in upgrade.items() if k not in ("edits", "reservations")}})
    receipt["result"]["playoff_picture"] = "applied"


def _edge_badge_upgrade(payload):
    """b81 stream-edge-badge (Noah 12/5: "redraw" the position badges for EDGE): an executable whose EDGE rename is
    applied gets the condensed badge chip and its two badge tables on EDGE (nfl2k5_edge_badge), as a full build has it
    right after the rename. Any other executable (no rename, a synthetic or reduced image, already applied) is returned
    unchanged. Returns (payload, receipt or None)."""
    badge = _core_module("nfl2k5_edge_badge")
    if badge is None or not badge.wanted(payload) or badge.status(payload) != "retail":
        return payload, None
    return badge.apply(payload)


@_core_step("edge_badge")
def _apply_edge_badge_in_place(target, receipt, progress):
    """The v0.9 update's write of _edge_badge_upgrade (and any in-place copy of a disc built before it)."""
    patched, upgrade = _edge_badge_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("EDGE inside the position badge", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_edge_badge").status(patched) != "applied":
        raise RuntimeError("The EDGE badge update did not read back as applied.")
    receipt["steps"].append({"step": "edge_badge", **{k: v for k, v in upgrade.items() if k != "reservations"}})
    receipt["result"]["edge_badge"] = "applied"


def _autosave_notices_upgrade(payload, *, released=False):
    """b81 integration round 3 (coordinator: "franchise's design stands"): a released v0.9 disc keeps its earlier Franchise
    Auto Save code (it reads "previous"; the new Auto Save comes only with a build from retail), but its three notices are
    data in the owner's own read-only span, so the update rewrites that span to this release's "MyNFL" wording
    (nfl2k5_franchise_autosave.upgrade_notices) and nothing else. Any other executable (no Auto Save, notices already
    current) is returned unchanged. ``released``: the caller has proved by hash that ``payload`` is the released v0.9
    executable (the update's first step), so the Auto Save's own bytes are checked instead of the whole companion check
    (about 100 s each, twice an update). Returns (payload, receipt or None)."""
    autosave = _core_module("nfl2k5_franchise_autosave")
    if autosave is None or not autosave.notices_are_previous(payload):
        return payload, None
    return autosave.upgrade_notices(payload, released_previous=released)


@_core_step("autosave_notices")
def _apply_autosave_notices_in_place(target, receipt, progress, *, released=False):
    """The v0.9 update's write of _autosave_notices_upgrade (``released``: the copy was just read back as the released executable)."""
    patched, upgrade = _autosave_notices_upgrade(_xbe_bytes(target), released=released)
    if upgrade is None:
        return
    progress("Franchise Auto Save: MyNFL wording", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_franchise_autosave").notices_are_previous(patched):
        raise RuntimeError("The Auto Save wording update did not read back.")
    receipt["steps"].append({"step": "autosave_notices", **upgrade})
    receipt["result"]["franchise_autosave_notices"] = "applied"


def _draft_clock_upgrade(payload):
    """b81 integration round 3 (coordinator: "upgrade the draft clock in place to the I28 code"): the released v0.9's draft
    clock (it reads "previous" since stream-ui-text's I28 changed the cave's draw handler: HUD camera, z, y and pill of
    the help line) is rewritten in place to the current cave, as a full build has it. Same allocation, same hooks. Any
    other executable (no draft clock, already current) comes back unchanged. Returns (payload, receipt or None)."""
    clock = _core_module("nfl2k5_draft_clock")
    if clock is None or clock.status(payload) != "previous":
        return payload, None
    return clock.apply(payload)


@_core_step("draft_clock_upgrade")
def _apply_draft_clock_upgrade_in_place(target, receipt, progress):
    """The v0.9 update's write of _draft_clock_upgrade."""
    patched, upgrade = _draft_clock_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Franchise: draft help line", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_draft_clock").status(patched) != "applied":
        raise RuntimeError("The draft clock update did not read back as applied.")
    receipt["steps"].append({"step": "draft_clock_upgrade", **{k: v for k, v in upgrade.items() if k != "reservations"}})
    receipt["result"]["franchise_draft_clock"] = "applied"


def _text_fit_upgrade(payload):
    """b81 integration round 3 (coordinator A, "a v0.9 user who updates in place must get the text fixes too"): the
    executable half of the always-on text fit (nfl2k5_b81_text_fit: the fitted .string_ lines, the Injuries title, the
    penalty banner's distance) that a full build gets in its first pass and the released v0.9 executable lacks. An executable
    with nothing left to fit (applied, or a reduced image) comes back unchanged. Returns (payload, receipt or None)."""
    fit = _core_module("nfl2k5_b81_text_fit")
    if fit is None or fit.status(payload) not in ("retail", "partial"):
        return payload, None
    return fit.apply(payload)


@_core_step("text_fit_xbe")
def _apply_text_fit_xbe_in_place(target, receipt, progress):
    """The v0.9 update's write of _text_fit_upgrade."""
    patched, upgrade = _text_fit_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Fitting clipped text in the game file", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_b81_text_fit").status(patched) != "applied":
        raise RuntimeError("The text fit update did not read back as applied.")
    receipt["steps"].append({"step": "text_fit_xbe", **{k: v for k, v in upgrade.items() if k != "sites"},
                             "sites": [site["label"] for site in upgrade.get("sites", [])]})
    receipt["result"]["text_fit_xbe"] = "applied"


@_core_step("text_fit_pack")
def _apply_text_fit_pack_in_place(target, receipt, progress):
    """b81 integration round 3 (coordinator A): the five pack 0 text fixes (the owner's welcome mail, the two scouting lines,
    the two box-score header widths) on an in-place copy, as a full build writes them. The sites are found through the
    disc's own archive table (a modded disc moves them), so the released v0.9 disc, the previews and every earlier update
    take them where they are; text that is neither retail's nor already fitted refuses."""
    fit = _core_module("nfl2k5_b81_text_fit")
    if fit is None:
        raise ValueError("The text fit is unavailable in this Studio installation.")
    progress("Fitting clipped text on the disc", 0, 0)
    descriptor = os.open(target, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        entries, _directory = tt._xdvdfs_module().parse_xdvdfs(descriptor, os.fstat(descriptor).st_size)
        result = fit.apply_disc(descriptor, entries, platform_compat.pwrite)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    receipt["steps"].append({"step": "text_fit_pack", **result})
    receipt["result"]["text_fit_pack"] = result["after"]


def _verify_text_fit_pack(target, receipt):
    """The pack 0 text fixes survived every later disc writer (the compaction). Only when the step reported them applied."""
    if receipt["result"].get("text_fit_pack") != "applied":
        return
    fit = _core_module("nfl2k5_b81_text_fit")
    descriptor = os.open(target, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        entries, _directory = tt._xdvdfs_module().parse_xdvdfs(descriptor, os.fstat(descriptor).st_size)
        state = fit.disc_status(descriptor, entries)
    finally:
        os.close(descriptor)
    if state != "applied":
        raise ValueError(f"The clipped-text fixes on the disc did not survive the final passes (they read {state}).")


def _apply_sportscenter_news(plan, target, receipt, progress):
    """b81 sportscenter: SportsCenter news (nfl2k5_sportscenter_news), after every other executable owner: its fixed
    page is at 0x1533000 (nfl2k5_xbe_space.SPORTSCENTER_NEWS_VA). Franchise builds with the 2026 season (the presets
    and the standard recipe) or modern injured reserve (which R2 serves; a Custom plan may choose it without the 2026
    season), 128 MB scale-out only (the page grows the pool; modern injured reserve is 128 MB only); any other build is
    left as its own options make it. Optional: a failure leaves it out with a note."""
    if plan.console_memory != 128 or not (plan.season_2026 or plan.modern_injured_reserve):
        return
    _step("sportscenter_news")
    news = _core_module("nfl2k5_sportscenter_news")
    if news is None or not space_is_scaleout(_xbe_bytes(target)):
        return
    with _optional(receipt, target, progress, "sportscenter_news"):
        progress("SportsCenter news", 0, 0)
        patched, news_receipt = news.apply(_xbe_bytes(target))
        if not news_receipt.get("already_applied"):
            _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched or news.status(patched) != "applied":
            raise RuntimeError("SportsCenter news: the output does not read back as applied")
        receipt["steps"].append({"step": "sportscenter_news", **news_receipt})
        receipt["result"]["sportscenter_news"] = "applied"


def _comp_picks_upgrade(payload):
    """b81 W1: install compensatory draft picks (Rounds 3-7) on a 128 MB scale-out executable
    during update-v09, matching a full build. Returns (payload, receipt or None).

    Integration round 3: the draft screen's other owner comes along. An earlier franchise draft clock (the released v0.9's
    cave, "previous" since stream-ui-text's I28) is brought to the current cave first, in place (the update does it as its own
    early step too; this makes the compensatory-picks upgrade alone leave both draft owners "applied", as its test reads)."""
    from . import nfl2k5_comp_picks as comp_picks  # static import: keeps provider closure complete
    payload, _clock = _draft_clock_upgrade(payload)
    if (tt.k128_patch.read_settings(payload).get("require_128") is True
            and space_is_scaleout(payload) and comp_picks.status(payload) == "retail"):
        patched, comp_receipt = comp_picks.apply(payload)
        if comp_receipt.get("status") == "applied":
            return patched, comp_receipt
    return payload, None


def _apply_comp_picks_in_place(target, receipt, progress):
    """The v0.9 update's write of _comp_picks_upgrade, after the route's own writers."""
    patched, upgrade = _comp_picks_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    _step("compensatory_picks")
    progress("Franchise: compensatory draft picks (Rounds 3-7)", 0, 0)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or _core_module("nfl2k5_comp_picks").status(patched) != "applied":
        raise RuntimeError("The compensatory draft picks update did not read back as applied.")
    receipt["steps"].append({"step": "compensatory_picks", **{k: v for k, v in upgrade.items() if k != "reservations"}})
    receipt["result"]["compensatory_picks"] = "applied"


def _apply_comp_picks(plan, target, receipt, progress):
    """b81 W1: compensatory draft picks (nfl2k5_comp_picks, fixed W^X pages 0x1546000/0x1547000)
    for 128 MB scale-out franchise builds. Guarded behind plan flags and scale-out check so
    64 MB and synthetic fake-disc builds are untouched."""
    if plan.console_memory != 128 or not (plan.season_2026 or plan.franchise_economy or plan.franchise_draft_clock):
        return
    _step("compensatory_picks")   # optional step: marked with _step, never also @_core_step (test_b791_h3_build_steps)
    from . import nfl2k5_comp_picks as comp_picks  # static import: keeps provider closure complete
    if not space_is_scaleout(_xbe_bytes(target)):
        return
    with _optional(receipt, target, progress, "compensatory_picks"):
        progress("Franchise: compensatory draft picks (Rounds 3-7)", 0, 0)
        patched, comp_receipt = comp_picks.apply(_xbe_bytes(target))
        if comp_receipt.get("status") != "already_applied":
            _write_xbe_bytes(target, patched)
        if _xbe_bytes(target) != patched or comp_picks.status(patched) != "applied":
            raise RuntimeError("Compensatory draft picks: the output does not read back as applied")
        receipt["steps"].append({"step": "compensatory_picks", **{k: v for k, v in comp_receipt.items() if k != "reservations"}})
        receipt["result"]["compensatory_picks"] = "applied"


def _apply_sportscenter_lines(target, receipt, progress):
    """b81 sportscenter: SportsCenter's playoff picture, sign-off and Primetime Players lines (nfl2k5_sportscenter_lines,
    17 bytes of the wrapup director on the disc) for an executable with 18 regular weeks and seven seeds; the retail calendar keeps
    the retail lines. Full builds (with the 2026 season) and the v0.9 update. Optional: a failure leaves it out."""
    _step("sportscenter_lines")
    lines = _core_module("nfl2k5_sportscenter_lines")
    if lines is None:
        raise ValueError("the SportsCenter lines step is unavailable")
    if not lines.wanted(_xbe_bytes(target)):
        receipt["result"]["sportscenter_lines"] = "skipped (not 18 weeks with seven seeds)"
        return
    with _optional(receipt, target, progress, "sportscenter_lines"):
        progress("SportsCenter playoff picture, sign-off and Primetime Players lines", 0, 0)
        lines_receipt = lines.apply_to_image(target, progress=lambda message: progress(message, 0, 0))
        receipt["steps"].append({"step": "sportscenter_lines", **lines_receipt})
        receipt["result"]["sportscenter_lines"] = lines_receipt["state"]


def _verify_sportscenter_lines(target, receipt):
    """b81 sportscenter: the SportsCenter lines' director bytes survived every later disc writer (the compaction and
    any pass after the step). Only when the step reported them applied; nfl2k5_sportscenter_lines.check_image lists
    every site still holding other bytes."""
    if receipt["result"].get("sportscenter_lines") != "applied":
        return
    left = _core_module("nfl2k5_sportscenter_lines").check_image(target)
    if left:
        raise ValueError("SportsCenter's playoff picture, sign-off and Primetime Players lines did not survive the "
                         f"final passes: {', '.join(site['label'] for site in left)}")


def _gadget_play_preflight(source, progress):
    """Beta 81 Q62: refuse, before any write, a source whose gadget sites or slot another build changed."""
    gadget = _core_module("nfl2k5_gadget_play")
    if gadget is None:
        raise RuntimeError("The gadget player on gadget plays needs nfl2k5_gadget_play.")
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError):
        return
    progress("Checking the gadget-play sites", 0, 0)
    gadget.preflight(payload)


def _gadget_resources(target):
    from . import nfl2k5_depth_roles as depth
    resources = depth._resources(target)
    gadget = _core_module("nfl2k5_gadget_play")
    return {key: resources[key] for key in gadget.BOOK_ASSETS if key in resources}


def _apply_gadget_play(plan, target, receipt, progress):
    """Beta 81 Q62: the SPECIAL GAD player on gadget plays, with its table compiled from the books on the finished
    disc. Like every other installed owner, a rule already on the source is replayed (the Build tab shows it greyed
    out): its table is refreshed for this disc's books and the current gate. Turning it off means building again
    from the retail disc."""
    gadget = _core_module("nfl2k5_gadget_play")
    if gadget is None:
        if plan.gadget_play:
            raise RuntimeError("The gadget player on gadget plays needs nfl2k5_gadget_play.")
        return
    original = None
    if not plan.gadget_play:
        try:
            original = _xbe_bytes(target)
            installed = gadget.status(original) in ("applied", "stale")
        except (OSError, ValueError, KeyError, IndexError):
            installed = False
        if not installed or not tt.is_disc_image(target):
            return  # an executable-only build has no books to refresh the installed table from: kept as it is
    _step("gadget_play")
    if not tt.is_disc_image(target):
        raise ValueError("The gadget player on gadget plays reads the disc's play books; build a disc image.")
    progress("Depth chart: gadget player on gadget plays", 0, 0)
    original = _xbe_bytes(target) if original is None else original
    payload, patch = gadget.apply(original, _gadget_resources(target))
    if payload != original:
        _write_xbe_bytes(target, payload)
    if _xbe_bytes(target) != payload:
        raise RuntimeError("Gadget player on gadget plays: the output does not read back as written")
    receipt["steps"].append({"step": "gadget_play", **{k: v for k, v in patch.items() if k != "books"},
                              "replayed_installed_option": not plan.gadget_play,
                              "books": [{k: b[k] for k in ("asset", "name", "eligible_links")} for b in patch["books"]]})
    receipt["result"]["gadget_play"] = "applied"
    receipt.setdefault("user_notes", []).extend(patch.get("user_notes", []))


def _verify_gadget_play(plan, target, receipt):
    """Beta 81 Q62: the finished disc's executable and books agree (after the last archive pass)."""
    gadget = _core_module("nfl2k5_gadget_play")
    if gadget is None or receipt.get("result", {}).get("gadget_play") != "applied":
        return
    settings = gadget.read_settings(_xbe_bytes(target), _gadget_resources(target))
    if settings["status"] != "applied":
        raise ValueError(f"The gadget player on gadget plays did not survive the final archive pass ({settings})")


def _note_v09_step(receipt, step, level, changed):
    """The v0.9 update's receipt says what happened (coordinator 12/10): "v09_update" lists the steps that wrote bytes,
    "v09_update_kept" the ones that ran at their level and found nothing to change (Retail on the released v0.9)."""
    if changed:
        receipt["v09_update"].append(step)
    else:
        receipt.setdefault("v09_update_kept", []).append({"step": step, "level": level, "changed_bytes": 0})


def _playoff_picture_upgrade(payload):
    """b81 I24: an install of the seven-seed playoff presentation from before the bubble status label (the released v0.9)
    reads "previous"; every v0.9 update writes that one text cell ("Missed Playoffs" in place of the clipped "Better Luck
    Next Year"), as a full build has it. Any other state is returned unchanged. Returns (payload, receipt or None)."""
    picture = _core_module("nfl2k5_playoff_picture")
    if picture is None or picture.status(payload) != "previous":
        return payload, None
    patched, receipt = picture.apply(payload)
    if picture.status(patched) != "applied":
        raise RuntimeError("The playoff picture's bubble status label did not read back as applied.")
    return patched, receipt


def _overtime_crash_fix_upgrade(payload):
    """b81 ot-crash review D3: an in-place copy (update-v09, edit-sim-qb, edit-gadget) carries the playoff overtime crash
    fix, as a full build does. The overtime owner's earlier revision ("previous": beta-79 .. v0.9, whose continued
    playoff overtime period loads the postgame show into play) is upgraded in place first, then the show block guard is
    added where it reads retail. Disjoint bytes from every other route writer (overtime main cave 0x1AFDF0..0x1AFF1B;
    guard 0x83F10, 0x9F940, 0xDA4D0..0xDA72F); each recomputes the .text digest. A disc without the overtime owner is
    returned unchanged: retail never continues an overtime period with different scores, and a single-setting route
    never adds an option. A foreign guard is left as it is. Returns (payload, receipt or None)."""
    receipt = {}
    overtime = _core_module("nfl2k5_overtime")
    state = None if overtime is None else overtime.status(payload)
    if state not in ("applied", "previous"):
        return payload, None
    if state == "previous":
        payload, receipt["overtime"] = overtime.apply(payload)
    guard = _core_module("nfl2k5_show_block_guard")
    if guard is not None and guard.status(payload) == "retail":
        payload, receipt["show_block_guard"] = guard.apply(payload)
    return payload, (receipt or None)


def _apply_overtime_crash_fix_in_place(target, receipt, progress):
    """The in-place routes' write of _overtime_crash_fix_upgrade, after the route's own writers."""
    patched, upgrade = _overtime_crash_fix_upgrade(_xbe_bytes(target))
    if upgrade is None:
        return
    progress("Playoff overtime crash fix", 0, 0)
    _write_xbe_bytes(target, patched)
    written = _xbe_bytes(target)
    if written != patched:
        raise RuntimeError("The playoff overtime crash fix did not read back as written.")
    if "overtime" in upgrade and _core_module("nfl2k5_overtime").status(written) != "applied":
        raise RuntimeError("The overtime rules update did not read back as applied.")
    if "show_block_guard" in upgrade and _core_module("nfl2k5_show_block_guard").status(written) != "applied":
        raise RuntimeError("The show block guard did not read back as applied.")
    for step, value in upgrade.items():
        receipt["steps"].append({"step": step, **{k: v for k, v in value.items() if k not in ("edits", "reservations")}})


def _update_v09_disc(plan, progress, *, preflight, project):
    if project or plan != v09_disc_update(
            plan.source, plan.target, save_list_type_guard=plan.save_list_type_guard,
            modern_injured_reserve=plan.modern_injured_reserve, backfield_cards=plan.backfield_cards,
            gadget_play=plan.gadget_play, team_building=plan.team_building,
            sim_qb_injuries=plan.sim_qb_injuries, custom_rate=plan.sim_qb_injury_rate,
            breakaway_stop=plan.sim_breakaway_stop, qb_room=plan.qb_room, cpu_trades=plan.cpu_trades,
            overwrite=plan.overwrite, name=plan.name, author=plan.author, notes=plan.notes):
        raise ValueError("Use your retail disc to build a project with additional v0.9 changes.")
    source, target = Path(plan.source), Path(plan.target)
    if not tt.is_disc_image(source):
        raise ValueError("Choose the released SOFTDRINK 2K28 v0.9 standard disc image.")
    original = _xbe_bytes(source)
    release = _v09_reference(source, original)
    ir = _core_module("nfl2k5_injured_reserve")
    cards = _core_module("nfl2k5_backfield_cards")
    if not (release and ir and cards and ir.status(original) == "previous" and cards.status(original) == "retail"
            and (tt.k128_patch.read_settings(original).get("require_128") is True)):
        raise ValueError("Choose the released SOFTDRINK 2K28 v0.9 standard disc image.")
    gadget = _core_module("nfl2k5_gadget_play")
    if plan.gadget_play and (gadget is None or gadget.status(original) != "retail"
                             or _core_module("nfl2k5_lineup_roles").status(original) != "applied"):
        raise ValueError("The gadget player on gadget plays needs the released v0.9 situational lineup roles.")

    # Apply the same title, injured-reserve and card writers in the order of a standard Build.
    expected = original
    # integration r3: the earlier Auto Save's notices (data only) come first, while the executable is exactly the released
    # one (proved above by hash): its Auto Save is then checked on its own bytes, not by the whole companion check
    expected, notices_upgrade = _autosave_notices_upgrade(expected, released=True)
    # integration r3 (coordinator A): the executable half of the text fit, as a full build's first pass has it (the disc
    # half is written in place below)
    expected, text_fit_upgrade = _text_fit_upgrade(expected)
    expected, clock_upgrade = _draft_clock_upgrade(expected)   # integration r3: the I28 help line, in place
    if plan.save_list_type_guard:
        guard = _core_module("nfl2k5_save_list_type_guard")
        if guard is None or guard.status(original) != "previous":
            raise ValueError("The boot save-list guard on this disc differs from the released v0.9 version.")
        expected, _ = guard.apply(expected)
    if plan.modern_injured_reserve:
        expected, _ = ir.apply(expected, "modern", standard_guard=True)
    if plan.backfield_cards:
        expected, _ = cards.apply(expected)
    receipt = {"plan": plan.to_recipe(), "source": str(source), "target": str(target), "steps": [],
               "result": {}, "v09_update": [key for key in V09_UPDATE_CHOICES if getattr(plan, key)]}
    if notices_upgrade is not None:
        receipt["v09_update"].append("autosave_notices")
    receipt["v09_update"] += ["text_fit_xbe", "text_fit_pack"] if text_fit_upgrade is not None else ["text_fit_pack"]
    if clock_upgrade is not None:
        receipt["v09_update"].append("draft_clock")
    # beta 81 (R60, coordinator 11/20: "A player who upgrades a v0.9 disc in the Studio must get the same franchise as a
    # full build"): every v0.9 update also upgrades the released 2026 franchise economy (revision 7) in place to the
    # current revision (practice squads refilled each preseason and released at the season's end), as a full build has it.
    economy = _core_module("nfl2k5_franchise_economy")
    if economy is None or economy.status(original) not in ("legacy", "applied"):
        raise ValueError("The 2026 franchise economy on this disc differs from the released v0.9 version.")
    upgrade_economy = economy.status(original) == "legacy"
    if upgrade_economy:
        expected, _ = economy.apply(expected)
        receipt["v09_update"].append("franchise_economy")
    if plan.team_building:   # b81 team building: over the economy just upgraded (revision 9) and the disc's draft AI
        team_building = _core_module("nfl2k5_team_building")
        if team_building is None or not team_building.needs_met(expected):
            raise ValueError("CPU team building needs the draft AI and the franchise economy on this disc.")
        expected, _ = team_building.apply(_without_economy_rank_memo(expected))
    expected, _ = _economy_rank_memo(expected)   # b81 triage T: without team building (as _apply_team_building writes it)
    if plan.sim_qb_injuries is not None:
        if plan.sim_realism:
            expected, _ = _core_module("nfl2k5_sim_realism").apply(expected)
            expected, _ = _sim_outcomes_with_realism(expected)  # b81 game outcomes: as _apply_sim_realism writes it
        if plan.sim_qb_injuries in ("realistic", "custom"):
            expected, _ = _upgrade_legacy_pass_protection(expected)
        medical = _core_module("nfl2k5_sim_qb_injuries")
        # The released disc's own roster; _apply_sim_qb_injuries measures the same roster again on the copy.
        references, receipt["v09_stability_reference"] = _sim_qb_stability(plan, medical, source)
        expected, _ = medical.apply(expected, plan.sim_qb_injuries, custom_rate=plan.sim_qb_injury_rate,
                                    breakaway_stop=plan.sim_breakaway_stop, reference=references)
        _verify_sim_qb_injuries(plan, medical, expected)
        receipt["v09_update"].append("sim_qb_injuries")
    expected, _ = _cpu_kick_aim_with_kicking(expected)  # b81 scoring: as a full build with the kicking fixes
    room_level, room_stages, room_note = _qb_room_plan(plan, expected)  # b81 qb34: rides with the QB option (C1)
    _note_qb_room_left_out(receipt, room_note)
    if _qb_injuries_above_zero(plan):
        _note_qb_room_left_out(receipt, "Simulated quarterback injuries: modern injured reserve is part of this update "
                                        f"{_QB_FLOOR_WHY}.")
    if room_level is not None:
        room = _core_module("nfl2k5_qb_room")
        if room is None:
            raise ValueError("The quarterback room rules are unavailable in this Studio installation.")
        before_room = expected
        if room_level == "realistic":
            missing = room.requirements(expected, room_stages)
            if missing:
                raise ValueError(" ".join(missing))
            expected, _ = room.apply(expected, room_level, stages=room_stages)
        else:
            expected, _ = room.apply(expected, room_level)
        _verify_qb_room(plan, room, expected)
        _note_v09_step(receipt, "qb_room", room_level, expected != before_room)
    # b81 trades-all (R6): computer trades at every position right after the room, in this chain and the one below.
    cpu_level, cpu_note = _cpu_trades_plan(plan, expected)
    _note_qb_room_left_out(receipt, cpu_note)
    if cpu_level is not None:
        cpu = _core_module("nfl2k5_cpu_trades")
        before_cpu = expected
        expected, _ = cpu.apply(expected, cpu_level)
        _verify_cpu_trades(plan, cpu, expected)
        _note_v09_step(receipt, "cpu_trades", cpu_level, expected != before_cpu)
    # beta 81 fake kicks (review 11/22), after the quarterback steps (they stay adjacent): every v0.9 update also brings CPU decisions to the current Modern 2 template,
    # as a full build has it (the released b778_late ran fake field goals before fourth down).
    expected, decisions = _cpu_decisions_current(expected)
    if decisions is not None and decisions.get("changed_bytes"):
        receipt["v09_update"].append("cpu_decisions")
    # b81 awards (review M1): every v0.9 update also brings the season awards to this release's vote (the released
    # champions rule could name a 15-interception linebacker MVP), as a full build has it; before the gadget and
    # history-pool steps (the bytes are the same in either order with the history pool).
    expected, awards_upgrade = _season_awards_upgrade(expected)
    if awards_upgrade is not None:
        receipt["v09_update"].append("season_awards")
    if plan.gadget_play:
        # After every other v0.9 update, as in a standard Build; the books are the released disc's own.
        expected, _ = gadget.apply(expected, _gadget_resources(source))
    expected, faces_upgrade = _rookie_faces_upgrade(expected)  # b81 rookie-faces: every v0.9 update, as a full build
    if faces_upgrade is not None:
        receipt["v09_update"].append("rookie_faces")
    expected, aging_upgrade = _league_aging_upgrade(expected)  # b81 league-aging: every v0.9 update, as a full build
    if aging_upgrade is not None:
        receipt["v09_update"].append("league_aging")
    if _class_templates_pending(source):  # b81 league-aging (review S2): the main roster's class templates, as a full build
        receipt["v09_update"].append("class_templates")
    expected, history_upgrade = _history_pool_upgrade(expected)  # b81 history-pool: every v0.9 update, as a full build
    if history_upgrade is not None:
        receipt["v09_update"].append("history_pool")
    # b81 ot-crash review D3: the released v0.9 disc carries the playoff overtime crash trigger; every v0.9 update gets
    # the overtime rule's current revision and the show block guard, as a full build has them
    expected, crash_fix = _overtime_crash_fix_upgrade(expected)
    if crash_fix is not None:
        receipt["v09_update"] += [step for step in ("overtime", "show_block_guard") if step in crash_fix]
    expected, news_upgrade = _sportscenter_news_upgrade(expected)  # b81 sportscenter: every v0.9 update, as a full build
    if news_upgrade is not None:
        receipt["v09_update"].extend(sorted(news_upgrade))
    expected, picture_upgrade = _playoff_picture_upgrade(expected)  # b81 I24: the "Missed Playoffs" label, as a full build
    if picture_upgrade is not None:
        receipt["v09_update"].append("playoff_picture")
    expected, comp_upgrade = _comp_picks_upgrade(expected)  # b81 W1: compensatory draft picks on 128 MB update-v09
    if comp_upgrade is not None:
        receipt["v09_update"].append("compensatory_picks")
    expected, badge_upgrade = _edge_badge_upgrade(expected)  # b81 stream-edge-badge: every v0.9 update, as a full build
    if badge_upgrade is not None:
        receipt["v09_update"].append("edge_badge")
    expected, range_upgrade = _cpu_kick_range_with_kicking(expected)  # b81 sim kickoff (SC3): pool owner
    if range_upgrade is not None:
        receipt["v09_update"].append("cpu_kick_range")
    expected, long_fg_upgrade = _cpu_long_fg_with_kicking(expected)  # b81 sim kickoff (SC3b): pool owner
    if long_fg_upgrade is not None:
        receipt["v09_update"].append("cpu_long_fg")
    expected, r3_upgrade = _sim_outcomes_r3_with_outcomes(expected)  # b81 R3-1..R3-3: the last pool owner
    if r3_upgrade is not None:
        receipt["v09_update"].append("sim_outcomes_r3")
    expected, tail_upgrade = _sim_int_tail_with_realism(expected)  # b81 sim-int-tail: fixed page, after R3
    if tail_upgrade is not None:
        receipt["v09_update"].append("sim_int_tail")
    expected, kickoff_retune = _dynamic_kickoff_cpu_current(expected)  # b81 sim kickoff: the played kickoff's CPU settings
    if kickoff_retune is not None:
        receipt["v09_update"].append("dynamic_kickoff_cpu")
    expected, squads_upgrade = _squads_upgrade(expected)  # b81 squads: every v0.9 update, as a full build
    if squads_upgrade is not None:
        receipt["v09_update"].append("practice_squads")
    if _squads_roster_pending(source):  # b81 squads: the main roster's 16-reserve layout, as a full build
        receipt["v09_update"].append("practice_squads_roster")
    expected, catch_up = _v09_catch_up_upgrade(expected)  # b81 v09-update: the last executable step (B1b)
    if catch_up is not None:
        receipt["v09_update"].extend(catch_up)
    # b81 v09-update: an owner never runs against an older one it was not built with (V09_UPDATE_REQUIRES), checked
    # before anything is copied
    broken = _v09_update_missing(plan, receipt["v09_update"])
    if broken:
        raise ValueError("This v0.9 update would leave " + _join_words([f"{step} without {needs}" for step, needs in broken])
                         + ". Build from your retail disc.")
    if preflight:
        from .modpack import hash_file
        if hash_file(source, progress=progress) != release["image_sha256"]:
            raise ValueError("This image differs from the released SOFTDRINK 2K28 v0.9 standard disc.")
        return receipt
    _copy_private_build_source(source, target, receipt, progress, False)
    if receipt.get("source_sha256") != release["image_sha256"] or _xbe_bytes(target) != original:
        raise ValueError("The copied image differs from the released SOFTDRINK 2K28 v0.9 standard disc.")
    _apply_autosave_notices_in_place(target, receipt, progress, released=True)   # integration r3 (the expected chain's first step)
    _apply_text_fit_xbe_in_place(target, receipt, progress)                      # integration r3 (the expected chain's second)
    _apply_draft_clock_upgrade_in_place(target, receipt, progress)               # integration r3 (the expected chain's third)
    _apply_save_list_type_guard(plan, target, receipt, progress)
    _apply_injured_reserve(plan, target, receipt, progress)
    if plan.backfield_cards:
        _apply_backfield_cards(target, receipt, progress)
    if upgrade_economy:
        _upgrade_v09_economy(economy, target, receipt, progress)
    _apply_team_building(plan, target, receipt, progress)   # b81 team building (the expected chain's order)
    if plan.sim_qb_injuries is not None:
        _apply_sim_realism(plan, target, receipt, progress)
        _upgrade_pass_protection_in_place(plan, target, receipt, progress)
        _apply_sim_qb_injuries(plan, target, receipt, progress)
    _apply_cpu_kick_aim_in_place(target, receipt, progress)
    _apply_qb_room(plan, target, receipt, progress)  # b81 qb34
    _apply_cpu_trades(plan, target, receipt, progress)  # b81 trades-all (R6): the expected chain's order
    _apply_cpu_decisions_in_place(target, receipt, progress)  # beta 81 fake kicks (the expected chain's order)
    _apply_season_awards_in_place(target, receipt, progress)  # b81 awards (review M1)
    if plan.gadget_play:
        _apply_gadget_play(plan, target, receipt, progress)
    _apply_rookie_faces_in_place(target, receipt, progress)  # b81 rookie-faces (before the history pool, as above)
    _apply_league_aging_in_place(target, receipt, progress)  # b81 league-aging (same order as the expected chain)
    _apply_history_pool_in_place(target, receipt, progress)  # b81 history-pool
    _apply_overtime_crash_fix_in_place(target, receipt, progress)  # b81 ot-crash review D3 (the expected chain's order)
    _apply_sportscenter_news_in_place(target, receipt, progress)  # b81 sportscenter (the expected chain's order)
    _apply_playoff_picture_in_place(target, receipt, progress)  # b81 I24: the bubble status label (the expected chain's order)
    _apply_comp_picks_in_place(target, receipt, progress)  # b81 W1: compensatory draft picks (expected chain's order)
    _apply_edge_badge_in_place(target, receipt, progress)  # b81 stream-edge-badge (the expected chain's order)
    _apply_cpu_kick_range_in_place(target, receipt, progress)  # b81 sim kickoff (SC3): the expected chain's order
    _apply_cpu_long_fg_in_place(target, receipt, progress)  # b81 sim kickoff (SC3b): the expected chain's order
    _apply_sim_outcomes_r3_in_place(target, receipt, progress)  # b81 R3-1..R3-3: the expected chain's order
    _apply_sim_int_tail_in_place(target, receipt, progress)  # b81 sim-int-tail: the expected chain's order
    _apply_dynamic_kickoff_cpu_in_place(target, receipt, progress)  # b81 sim kickoff: the expected chain's order
    _apply_sportscenter_lines(target, receipt, progress)  # b81 sportscenter: director data, not the executable
    _apply_text_fit_pack_in_place(target, receipt, progress)  # integration r3 (A): pack 0 text, found through the archive table
    _apply_squads_in_place(target, receipt, progress)  # b81 squads (the expected chain's order)
    _apply_v09_catch_up_in_place(target, receipt, progress)  # b81 v09-update (B1b): the expected chain's last step
    _apply_class_templates_in_place(target, receipt, progress)  # b81 league-aging (review S2): roster data, after the xbe
    _apply_squads_roster_in_place(target, receipt, progress)  # b81 squads: roster data, after the xbe
    _compact_build_disc(target, source, receipt, progress)
    _step("final_checks")
    if _xbe_bytes(target) != expected:
        raise ValueError("The v0.9 disc update did not read back with the selected changes.")
    _verify_gadget_play(plan, target, receipt)
    _verify_sportscenter_lines(target, receipt)  # b81 sportscenter: after the compaction
    _verify_text_fit_pack(target, receipt)  # integration r3 (A): after the compaction
    receipt["result"] = {**inspect(target), **receipt["result"], "path": str(target)}
    _verify_finished_game_disc(target, receipt, progress)
    return receipt


def _upgrade_v09_economy(economy, target: Path, receipt: dict, progress) -> None:
    """beta 81 (R60): the released v0.9 economy (revision 7) upgraded in place to the current revision."""
    progress("Franchise: practice squads refilled each preseason (economy update)", 0, 0)
    xbe, result = economy.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if economy.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Franchise economy: the executable does not read back as applied")
    receipt["steps"].append({"step": "franchise_economy_upgrade", **{k: v for k, v in result.items() if k != "edits"},
                             "edits": result.get("edits", [])})
    receipt["result"]["franchise_economy"] = "applied"


@_core_step("audible_legend")
def _apply_audible_legend(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-p3: the audible panel lift and/or button legend, the last late allocator owner (LATE_OWNERS order)."""
    choice = _audible_panel_choice(plan)
    if choice is None:
        return
    module = _core_module("nfl2k5_audible_legend")
    if module is None:
        raise RuntimeError("The audible panel legend needs nfl2k5_audible_legend.")
    lift, legend, slide = choice
    progress("Pre-play: audible panel " + ("legend" if legend else "position"), 0, 0)
    payload, legend_receipt = module.apply(_xbe_bytes(target), lift=lift, legend=legend, slide=slide)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    settings = module.read_settings(final)
    if final != payload or (settings["status"], settings["audible_panel_lift"], settings["audible_legend"],
                            settings["audible_legend_slide"]) != ("applied", lift, legend, slide):
        raise RuntimeError("The audible panel legend: the output does not read back as applied")
    receipt["steps"].append({"step": "audible_legend", **{k: v for k, v in legend_receipt.items() if k != "reservations"}})
    receipt["result"]["audible_legend"] = "applied"


@_core_step("lineup_roles")
def _apply_lineup_roles(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 sub1: the SPECIAL 3DRB on obvious passing downs and RB2 at a missing fullback, with the SPECIAL rows (whose
    3DRB row it reads); the last late allocator owner (nfl2k5_xbe_space.LATE_OWNERS order)."""
    if not plan.depth_chart_rows:
        return
    module = _core_module("nfl2k5_lineup_roles")
    if module is None:
        raise RuntimeError("The SPECIAL situational roles need nfl2k5_lineup_roles.")
    progress("Depth chart: third-down back, gadget player and fullback fallback", 0, 0)
    payload, roles_receipt = module.apply(_xbe_bytes(target), third_down=True)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.read_settings(final) != {"status": "applied", "third_down": True}:
        raise RuntimeError("Situational lineup roles: the output does not read back as applied")
    receipt["steps"].append({"step": "lineup_roles", **roles_receipt})
    receipt["result"]["lineup_roles"] = "applied"


def _sim_stats_preflight(source: Path, progress) -> None:
    """Check the simulator pace and appearance-recording instructions before writing."""
    module = _core_module("nfl2k5_sim_stats")
    if module is None:
        raise ValueError("The franchise sim pace and Games Played fix is not available in this installation.")
    progress("Checking franchise sim pace and Games Played", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The franchise sim pace and Games Played fix cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("This source has unrecognized franchise simulator or Games Played instructions. Turn the fix off or "
                         "rebuild from a supported USA source.")

@_core_step("load_user_team_guard")
def _apply_load_user_team_guard(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """Restore the front-office club and the saved coaching rows in place."""
    if not plan.load_user_team_guard:
        return
    module = _core_module("nfl2k5_load_user_team_guard")
    if module is None:
        raise RuntimeError("The Franchise load guard needs nfl2k5_load_user_team_guard.")
    progress(module.BUILD_CAPTION, 0, 0)
    payload, guard_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The Franchise load guard: the output does not read back as applied")
    receipt["steps"].append({"step": "load_user_team_guard", **{k: v for k, v in guard_receipt.items() if k != "reservations"}})
    receipt["result"]["load_user_team_guard"] = "applied"

@_core_step("show_block_guard")
def _apply_show_block_guard(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b81 ot-crash: the show loader, release and task, the period start and the replay setup check the show block,
    in place (five sites)."""
    if not plan.show_block_guard:
        return
    module = _core_module("nfl2k5_show_block_guard")
    if module is None:
        raise RuntimeError("The show block guard needs nfl2k5_show_block_guard.")
    progress(module.BUILD_CAPTION, 0, 0)
    payload, guard_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The show block guard: the output does not read back as applied")
    receipt["steps"].append({"step": "show_block_guard", **{k: v for k, v in guard_receipt.items() if k != "reservations"}})
    receipt["result"]["show_block_guard"] = "applied"

@_core_step("save_list_type_guard")
def _apply_save_list_type_guard(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780 mc1: the boot save-list type guard (two in-place sites, no allocation)."""
    if not plan.save_list_type_guard:
        return
    module = _core_module("nfl2k5_save_list_type_guard")
    if module is None:
        raise RuntimeError("The boot save-list guard needs nfl2k5_save_list_type_guard.")
    progress("Boot: save-list type guard", 0, 0)
    payload, guard_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The boot save-list guard: the output does not read back as applied")
    receipt["steps"].append({"step": "save_list_type_guard", **guard_receipt})
    receipt["result"]["save_list_type_guard"] = "applied"

@_core_step("edition_save_notes")
def _apply_edition_save_notes(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """beta 81 review (M1): the 64 MB edition's save messages for a 128 MB save (two strings, in place)."""
    if not plan.edition_save_notes:
        return
    module = _core_module("nfl2k5_edition_save_notes")
    if module is None:
        raise RuntimeError("The 64 MB save messages need nfl2k5_edition_save_notes.")
    progress("Save browser: messages for a save made on the 128 MB edition", 0, 0)
    payload, notes_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The 64 MB save messages: the output does not read back as applied")
    receipt["steps"].append({"step": "edition_save_notes", **notes_receipt})
    receipt["result"]["edition_save_notes"] = "applied"

@_core_step("sim_stats")
def _apply_sim_stats(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """Apply native franchise sim pace and regular-season Games Played accounting."""
    if not plan.sim_stats:
        return
    module = _core_module("nfl2k5_sim_stats")
    if module is None:
        raise RuntimeError("The franchise sim pace and Games Played fix needs nfl2k5_sim_stats.")
    progress("Applying franchise sim pace and Games Played", 0, 0)
    payload, sim_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The franchise sim pace and Games Played fix did not read back as applied")
    receipt["steps"].append({"step": "sim_stats", **{k: v for k, v in sim_receipt.items()
                                                    if k not in ("reservations", "edits")},
                             "edits": sim_receipt.get("edits", [])})
    receipt["result"]["sim_stats"] = "applied"
def _quick_long_release_preflight(source: Path, progress) -> None:
    """b780-c-release: refuse a source whose throw routines are foreign, before any write."""
    module = _core_module("nfl2k5_quick_long_release")
    if module is None:
        raise ValueError("Quicker deep and rollout throws are not available in this installation.")
    progress("Checking the throw routines for quicker deep and rollout throws", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Quicker deep and rollout throws cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The quarterback throw routines in this source are not retail or the quicker deep and rollout "
                         "throws. Turn it off or rebuild from a supported USA source.")


@_core_step("quick_long_release")
def _apply_quick_long_release(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b780-c-release: faster bomb and throw-on-the-run clips (constants only, no allocator request)."""
    if not plan.quick_long_release:
        return
    module = _core_module("nfl2k5_quick_long_release")
    if module is None:
        raise RuntimeError("Quicker deep and rollout throws needs nfl2k5_quick_long_release.")
    progress("Throws: quicker deep and rollout releases", 0, 0)
    payload, release_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Quicker deep and rollout throws: the output does not read back as applied")
    receipt["steps"].append({"step": "quick_long_release", **{k: v for k, v in release_receipt.items()
                                                             if k not in ("reservations", "edits")},
                             "edits": release_receipt.get("edits", [])})
    receipt["result"]["quick_long_release"] = "applied"
def _option_defaults_preflight(source: Path, progress) -> None:
    """b779-df1: refuse a source whose options-defaults routine is foreign, before any write."""
    module = _core_module("nfl2k5_option_defaults")
    if module is None:
        raise ValueError("The SOFTDRINK default options are not available in this installation.")
    progress("Checking the options-defaults routine for the SOFTDRINK default options", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"The SOFTDRINK default options cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The options-defaults routine in this source is not retail or the SOFTDRINK default options. "
                         "Turn it off or rebuild from a supported USA source.")
def _option_defaults_values(plan: "BuildPlan") -> dict:
    """The values this plan installs: Sim. Quarter Length only leaves 5 when the simulator pace fix is in the build."""
    module = _core_module("nfl2k5_option_defaults")
    return {"quarter_minutes": plan.default_quarter_minutes,
            "sim_minutes": plan.default_sim_quarter_minutes if plan.sim_stats else module.RETAIL_MINUTES,
            "chop_block": bool(plan.chop_block_toggle)}
@_core_step("option_defaults")
def _apply_option_defaults(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b779-df1: fresh-profile defaults (in place, no allocator request, no load path hooked)."""
    if not plan.option_defaults:
        return
    module = _core_module("nfl2k5_option_defaults")
    if module is None:
        raise RuntimeError("The SOFTDRINK default options need nfl2k5_option_defaults.")
    progress("Options: SOFTDRINK default options", 0, 0)
    wanted = _option_defaults_values(plan)
    payload, od_receipt = module.apply(_xbe_bytes(target), **wanted)
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("The SOFTDRINK default options: the output does not read back as applied")
    receipt["steps"].append({"step": "option_defaults", **{k: v for k, v in od_receipt.items()
                                                          if k not in ("reservations", "edits")},
                             "edits": od_receipt.get("edits", [])})
    receipt["result"]["option_defaults"] = "applied"
def _clock_led_preflight(source: Path, progress) -> None:
    """b778-sd4: refuse a source whose stadium-loader clock-font loop is foreign, before any write."""
    module = _core_module("nfl2k5_clock_led")
    if module is None or _core_module("nfl2k5_xbe_space") is None:
        raise ValueError("Modern clock digits are not available in this installation.")
    progress("Checking the clock-font loader for modern clock digits", 0, 0)
    try:
        payload = _xbe_bytes(source)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Modern clock digits cannot read default.xbe: {exc}") from exc
    if module.status(payload) == "foreign":
        raise ValueError("The clock-font loader in this source is not retail or Modern clock digits. Turn it off "
                         "or build from your unmodified retail dump.")


@_core_step("clock_led")
def _apply_clock_led(plan: "BuildPlan", target: Path, receipt: dict, progress) -> None:
    """b778-sd4: the modern LED clock digits owner, after modern sideline catches in the late-owner order."""
    if not plan.modern_clock_led:
        return
    module = _core_module("nfl2k5_clock_led")
    if module is None:
        raise RuntimeError("Modern clock digits need nfl2k5_clock_led.")
    progress("Presentation: modern LED clock digits", 0, 0)
    payload, led_receipt = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, payload)
    final = _xbe_bytes(target)
    if final != payload or module.status(final) != "applied":
        raise RuntimeError("Modern clock digits: the output does not read back as applied")
    receipt["steps"].append({"step": "modern_clock_led", **{k: v for k, v in led_receipt.items() if k != "reservations"}})
    receipt["result"]["modern_clock_led"] = "applied"


def _hair_styles_available() -> bool:  # b775-hs1
    module = _core_module("nfl2k5_hair_styles")
    return module is not None and module.available()  # the geometry, art, pointer census and pins must agree


def _rookie_faces_available() -> bool:  # b778-rh1
    module = _core_module("nfl2k5_rookie_faces")
    return (module is not None and module.BANK_JSON.is_file() and module.NAMES_JSON.is_file()
            and _core_module("nfl2k5_historic_styles") is not None)


def _alien_prospect_available() -> bool:  # b778-ee1
    module = _core_module("nfl2k5_alien_prospect")
    return module is not None and module.available() and _rookie_faces_available()


def _modern_coaches_available() -> bool:  # b77-co1
    module = _core_module("nfl2k5_modern_coaches")
    return module is not None and module.available()  # the pins and the shipped art must agree


def _modern_fans_available() -> bool:  # b77-fr1
    module = _core_module("nfl2k5_modern_fans")
    return module is not None and module.available()  # the pins and the shipped art must agree


def _modern_officials_available() -> bool:  # b77-rf1
    module = _core_module("nfl2k5_modern_officials")
    return module is not None and module.available()  # the pins and the shipped art must agree


def _modern_goalposts_available() -> bool:  # b77-v1
    module = _core_module("nfl2k5_modern_goalposts")
    return module is not None and module.available()  # the shipped pins must load


def availability(official_marks_pack=None) -> dict[str, bool]:
    """Which optional patch modules are present in this build."""

    return {
        "throw": True, "catch_slider": True, "accel_ramp": True, "draft_ai": True,
        "helmet_finish": _core_module("nfl2k5_helmet_finish") is not None,
        "weather_plan": _core_module("nfl2k5_weather") is not None,
        "weather_haze": _core_module("nfl2k5_weather_haze") is not None,
        "number_kerning": _core_module("nfl2k5_number_kerning") is not None,  # b76-k2
        "modern_color": _core_module("nfl2k5_modern_color") is not None,
        "modern_arrowhead": _core_module("nfl2k5_modern_arrowhead") is not None,
        "modern_metlife": _core_module("nfl2k5_modern_metlife") is not None,
        "modern_venues_2026": _core_module("nfl2k5_modern_venues_2026") is not None,  # b76-u4
        "modern_metlife_model": _core_module("nfl2k5_metlife_model") is not None,
        "modern_helmets": _core_module("nfl2k5_modern_helmets") is not None,  # b76-hm
        "modern_sofi": _core_module("nfl2k5_sofi_model") is not None,  # b76-u6
        "modern_highmark": _core_module("nfl2k5_highmark_model") is not None,  # b76-st
        "modern_att": _core_module("nfl2k5_att_model") is not None,  # b76-st2
        "modern_levis": _core_module("nfl2k5_levis_model") is not None,  # b76-st2
        "modern_allegiant": _core_module("nfl2k5_allegiant_model") is not None,  # b76-st2
        "modern_mercedes_benz": _core_module("nfl2k5_mercedes_benz_model") is not None,  # b76-st2
        "modern_usbank": _core_module("nfl2k5_usbank_model") is not None,  # b76-st3
        "modern_lucas_oil": _core_module("nfl2k5_lucas_oil_model") is not None,  # b76-st3
        "modern_state_farm": _core_module("nfl2k5_state_farm_model") is not None,  # b76-st3
        "modern_hard_rock": _core_module("nfl2k5_hard_rock_model") is not None,  # b76-st4
        "modern_gillette": _core_module("nfl2k5_gillette_model") is not None,  # b76-st4
        "modern_lambeau": _core_module("nfl2k5_lambeau_model") is not None,  # b76-st4
        "modern_everbank": _core_module("nfl2k5_everbank_model") is not None,  # b76-st4
        "modern_everbank_construction": _core_module("nfl2k5_everbank_model") is not None,  # b76-st4
        "modern_board_kit": _core_module("nfl2k5_board_kit") is not None,  # b76-st5
        "modern_practice_field": _core_module("nfl2k5_practice_field_model") is not None,  # b76-pf
        "modern_practice_field_team_logo": (_core_module("nfl2k5_practice_field_model") is not None
                                            and _core_module("nfl2k5_team_logo_swap") is not None),  # b76-pf P1
        "modern_surfaces": _core_module("nfl2k5_modern_surfaces") is not None,  # b76-tf
        "espn_marks_2026": _espn_marks_available(official_marks_pack),
        "espn_wipes_boards_2026": _espn_wipes_boards_available(official_marks_pack),  # b76-p2
        "kick_meter_2026": _kick_meter_available(),  # b76-km
        "modern_goalposts": _modern_goalposts_available(),  # b77-v1
        "modern_coaches": _modern_coaches_available(),  # b77-co1
        "rookie_faces": _rookie_faces_available(),  # b778-rh1
        "alien_prospect": _alien_prospect_available(),  # b778-ee1
        "majestic13": (_core_module("nfl2k5_majestic13_venue") is not None
                       and _core_module("nfl2k5_majestic13_xbe") is not None),  # b82
        "majestic13_super_bowl": (_core_module("nfl2k5_majestic13_venue") is not None
                                  and _core_module("nfl2k5_majestic13_xbe") is not None),  # b82
        "hair_styles": _hair_styles_available(),  # b775-hs1
        "helmet_side_numbers": _hair_styles_available() and _core_module("nfl2k5_helmet_side_numbers") is not None,  # b81
        "modern_numbers": _core_module("nfl2k5_modern_numbers") is not None and _core_module("nfl2k5_xbe_space") is not None,
        # b776-ai2: the CPU AI owners need only their modules and the allocator
        **{key: _core_module(module) is not None and _core_module("nfl2k5_xbe_space") is not None
           for key, module in (("cpu_qb_zone_windows", "nfl2k5_cpu_qb_reads"), ("cpu_qb_recheck", "nfl2k5_cpu_qb_reads"),
                               ("cpu_qb_tiers", "nfl2k5_cpu_qb_reads"),
                               ("db_ball_play", "nfl2k5_db_ball_play"), ("qb_accuracy", "nfl2k5_qb_accuracy"),
                               ("db_dive_window", "nfl2k5_dive_window"))},  # b780-cv3
        "team_number_scale": _core_module("nfl2k5_team_number_scale") is not None
                             and _core_module("nfl2k5_xbe_space") is not None,  # b776-ns1
        "modern_fans": _modern_fans_available(),  # b77-fr1
        "modern_officials": _modern_officials_available(),  # b77-rf1
        **{key: _core_module(module) is not None and _core_module("nfl2k5_xbe_space") is not None
           for key, module in (("momentum", "nfl2k5_momentum"), ("momentum_contact", "nfl2k5_momentum"),
                               ("momentum_collisions", "nfl2k5_momentum"),
                               ("read_option_runtime", "nfl2k5_read_option_runtime"),
                               ("guardian_overlay", "nfl2k5_guardian_resources"),
                               ("my_career", "nfl2k5_my_career"),
                               ("my_career_home", "nfl2k5_my_career_home"),
                               ("franchise_autosave", "nfl2k5_franchise_autosave"),
                               ("screen_hooks", "nfl2k5_screen_hooks"),
                               ("coverage_trail", "nfl2k5_coverage_trail"),
                               ("coverage_hitch_brake", "nfl2k5_coverage_trail"),  # b780 cv1: same owner
                               ("franchise_edit_player", "nfl2k5_franchise_edit_player"),
                               ("cpu_money_downs", "nfl2k5_cpu_money_downs"),
                               ("accelerated_clock", "nfl2k5_accelerated_clock"),
                               ("coin_defer", "nfl2k5_coin_defer"),
                               ("decided_clock", "nfl2k5_decided_clock"),
                               ("cpu_scrambles", "nfl2k5_cpu_scrambles"),
                               ("historic_teams_quick_game", "nfl2k5_historic_teams_quick_game"),
                               ("kickoff_return_blocking", "nfl2k5_kickoff_blocking"),
                               ("espn25_more_moments", "nfl2k5_espn25_more_moments"),
                               ("historic_stock_books", "nfl2k5_stock_books"),
                               ("espn25_era_rules", "nfl2k5_era_rules"),
                               ("k128_memory", "nfl2k5_k128"), ("k128_roster_heap", "nfl2k5_k128"), ("k128_early", "nfl2k5_k128"),
                               ("team_ratings", "nfl2k5_team_ratings"),
                               ("play_art_routes", "nfl2k5_play_art_routes"),  # b776-pa2
                               ("run_blocking", "nfl2k5_run_blocking"),  # b777-ol1
                               ("pass_protection", "nfl2k5_pass_protection"),  # b778-pr1
                               ("pass_rush_stats", "nfl2k5_pass_rush_stats"),  # b779-st1
                               ("cpu_passer_iq", "nfl2k5_cpu_passer_iq"),  # b780 a-passer
                               ("protection_calls", "nfl2k5_protection_calls"),  # b780 p1-slide
                               ("intro_autoskip", "nfl2k5_intro_autoskip"),  # b780-mem1
                               ("modern_force_out", "nfl2k5_force_out"),  # b778-fo1
                               ("front_office_delegation", "nfl2k5_front_office_delegation"),  # b81 I18
                               ("module_loader", "nfl2k5_module_loader"),  # b778-xs1
                               ("crib_trophy_room", "nfl2k5_crib_trophy_room"),  # b778-xs1
                               ("inbox_standings", "nfl2k5_inbox_standings"),  # b778-pc3; no allocation
                               ("star_retention", "nfl2k5_star_retention"),  # b778-fa1
                               ("team_building", "nfl2k5_team_building"),  # b81 team building (#45: its pace pages, nfl2k5_team_building_pace)
                               ("practice_injuries", "nfl2k5_practice_injuries"),  # b778-pi1
                               ("cpu_ball_carriers", "nfl2k5_ball_carrier_ai"),  # b778-ai5
                               ("cpu_runner_vision", "nfl2k5_runner_vision"),  # b780 cv2-runner
                               ("return_coverage", "nfl2k5_return_coverage"),  # b778-kr1
                               ("speed_threshold", "nfl2k5_speed_threshold"),  # b780-cv5
                               ("scramble_blocking", "nfl2k5_scramble_blocking"),  # b780-cv7
                               ("sportscenter_lineup", "nfl2k5_sportscenter_lineup"),
                               ("backfield_cards", "nfl2k5_backfield_cards"),
                               ("gadget_play", "nfl2k5_gadget_play"),  # beta 81 Q62
                               ("franchise_draft_clock", "nfl2k5_draft_clock"),  # b778-dr1
                               ("weekly_progression", "nfl2k5_weekly_progression"),  # b778-pg1
                               ("player_progress", "nfl2k5_player_progress_screen"),  # b778-pg2
                               ("contract_college_guard", "nfl2k5_contract_college_guard"),  # b778-cr1
                               ("coach_career_fix", "nfl2k5_coach_career_fix"),  # b780 c1 (wired at b780-int)
                               ("history_pool", "nfl2k5_history_pool"),  # b780 hist1
                               ("sim_cb_tackles", "nfl2k5_sim_cb_tackles"),  # b778-cb1
                               ("sim_rb_injuries", "nfl2k5_sim_rb_injuries"),  # b779-sim2
                               ("sim_realism", "nfl2k5_sim_realism"),  # b779-sim2 r4
                               ("sim_qb_injuries", "nfl2k5_sim_qb_injuries"),
                               ("qb_room", "nfl2k5_qb_room"),  # b81 qb34
                               ("cpu_trades", "nfl2k5_cpu_trades"),  # b81 trades-all (R6)
                               ("coach_carousel", "nfl2k5_coach_carousel"),  # b780-c6
                               ("history_screen", "nfl2k5_history_screen"),  # b780-j4
                               ("standings_records", "nfl2k5_standings_records"),  # b780-j1
                               ("cpu_clock2", "nfl2k5_cpu_clock2"),  # b780 b-clock
                               ("cpu_clock2_overtime", "nfl2k5_cpu_clock2"),  # b780 b-clock
                               ("catch_snap_limit", "nfl2k5_catch_snap_limit"),  # b780-cv4
                               ("audible_legend", "nfl2k5_audible_legend"),  # b780-p3
                               ("lineup_roles", "nfl2k5_lineup_roles"),  # b780 sub1
                               ("modern_injured_reserve", "nfl2k5_injured_reserve"), ("injured_reserve_guard", "nfl2k5_injured_reserve"),  # b780 IR1
                               ("load_user_team_guard", "nfl2k5_load_user_team_guard"),  # b780 mc1
                               ("save_list_type_guard", "nfl2k5_save_list_type_guard"),  # b780 mc1
                               ("show_block_guard", "nfl2k5_show_block_guard"),  # b81 ot-crash
                               ("edition_save_notes", "nfl2k5_edition_save_notes"),  # beta 81 review M1
                               ("modern_clock_led", "nfl2k5_clock_led"),  # b778-sd4
                               ("letter_grades", "nfl2k5_letter_grades"),
                               ("honors_page", "nfl2k5_honors"), ("honors_history", "nfl2k5_honors_history"),
                               ("weekly_prep", "nfl2k5_weekly_prep"), ("weekly_prep_cpu", "nfl2k5_weekly_prep"), ("weekly_prep_remember", "nfl2k5_weekly_prep"),
                               ("coach_ai", "nfl2k5_coach_ai"),
                               ("playbook_pair", "nfl2k5_playbook_pair"),
                               ("deep_zone_facing", "nfl2k5_deep_zone"), ("deep_zone_bail", "nfl2k5_deep_zone"),
                               ("reserves_16", "nfl2k5_roster_arena_image"),
                               ("created_teams_extra", "nfl2k5_roster_arena_image"),
                               ("defensive_try", "nfl2k5_defensive_try"), ("zone_drop_cap", "nfl2k5_zone_drop"), ("all_stadiums", "nfl2k5_roster_storage"),
                               ("coverage_slider", "nfl2k5_coverage_slider"), ("scramble_tuning", "nfl2k5_scramble_tuning"),
                               ("music_shuffle", "nfl2k5_music_playlist"), ("practice_squad_screen", "nfl2k5_practice_squad_screen"),
                               ("abilities", "nfl2k5_abilities_runtime"), ("qb_spy", "nfl2k5_qb_spy_runtime"),
                               ("calendar_engine", "nfl2k5_calendar_engine"))},
        "sim_stats": _core_module("nfl2k5_sim_stats") is not None,  # b778-sim1; in place, no allocator
        "quick_long_release": _core_module("nfl2k5_quick_long_release") is not None,  # b780-c-release; in place, no allocator
        "option_defaults": _core_module("nfl2k5_option_defaults") is not None,  # b779-df1; in place, no allocator
        "franchise_2026_rules": bool(tt.franchise_2026_patch.RUNTIME_READY),
        "senior_bowl": bool(tt.senior_bowl_patch.NATIVE_EVENT_AVAILABLE),
        "trim_intro_videos": _core_module("nfl2k5_intro_videos") is not None,
        "custom_intro": (_core_module("nfl2k5_custom_intro") is not None
                         and _core_module("nfl2k5_sofdec") is not None),
        "crib_reclaim": _core_module("nfl2k5_crib_reclaim") is not None,
        "modern_naming": tt.modern_naming_patch.all_strings_fit(),
        "xbe_space": _core_module("nfl2k5_xbe_space") is not None,
        "kickoff_relocated": (_core_module("nfl2k5_dynamic_kickoff_relocated") is not None
                              and _core_module("nfl2k5_xbe_space") is not None
                              and _tools_module("nfl2k5_kickoff_alignment") is not None),
        "screen_timing": (all(_core_module(name) is not None for name in (
            "nfl2k5_screen_timing", "nfl2k5_formation_play_writer", "nfl2k5_playbook_pack"))
            and _tools_module("nfl2k5_playbook_position_recode") is not None),
        "guardian_cap": (all(_core_module(name) is not None for name in (
            "nfl2k5_guardian_cap", "nfl2k5_models", "nfl2k5_p8_texture_writer"))
            and all(_tools_module(name) is not None for name in (
                "nfl_outer", "nfl_scene_probe", "nfl_scne_inventory", "nfl_scne_gltf", "nfl_txtr",
                "nfl_vc_lz_fill", "nfl_live_helmet_txtr_png_import", "nfl_live_helmet_txtr_targets",
                "nfl_tset_png_import", "nfl_all_texture_xiso_workflow"))),
        "flatter_deep_ball": _core_module("nfl2k5_throw_arc") is not None,
        "chop_block_toggle": _core_module("nfl2k5_penalties") is not None,
        "hires_pack": all(_core_module(name) is not None for name in (
            "nfl2k5_hires_pack", "nfl2k5_hires_texture", "nfl2k5_music_archive", "nfl2k5_music_banks",
            "nfl2k5_hires_layouts", "nfl2k5_hires_catalog", "nfl2k5_hires_budget", "nfl2k5_hires_evidence")),
        "team_names_2026": _team_names_available(),
        "keep_washington_redskins": True,
        "season_cap": all(_core_module(name) is not None for name in ("nfl2k5_season_cap", "nfl2k5_calendar_engine", "nfl2k5_xbe_space")),
        "returner_fix": _core_module("nfl2k5_returner_fix") is not None,
        "progression": _core_module("nfl2k5_progression") is not None,
        "franchise_economy": _core_module("nfl2k5_franchise_economy") is not None,
        "scheme_labels": _core_module("nfl2k5_modern_positions") is not None,
        "camera": _core_module("nfl2k5_camera") is not None,
        "kick_rules": _core_module("nfl2k5_kick_rules") is not None,
        "kickoff_alignment": _tools_module("nfl2k5_kickoff_alignment") is not None,
        "dynamic_kickoff": (_core_module("nfl2k5_dynamic_kickoff") is not None and _core_module("nfl2k5_kick_rules") is not None
                            and _tools_module("nfl2k5_kickoff_alignment") is not None
                            and _tools_module("nfl2k5_kickoff_returns") is not None),
        "widescreen": _core_module("nfl2k5_widescreen") is not None,
        "overtime": _core_module("nfl2k5_overtime") is not None,
        "team_history": (_core_module("nfl2k5_team_history") is not None
                         and (ROOT / "data" / "nfl2k5_retail_team_history.csv").exists()),
        "career_stats": _core_module("nfl2k5_career_stats") is not None,
        "team_column": _core_module("nfl2k5_team_column") is not None,
        "position_row": _core_module("nfl2k5_position_row") is not None,
        "probowl_order": _core_module("nfl2k5_probowl_order") is not None,
        "elbow_options": _core_module("nfl2k5_elbow_options") is not None,
        "the1wam_lineman_rating": _core_module("nfl2k5_lineman_rating") is not None,
        "xemu_display_list_fix": _core_module("nfl2k5_display_list_stability") is not None,
        "resource_load_guard": _core_module("nfl2k5_resource_load_guard") is not None,
        "loader_wakeup_fix": _core_module("nfl2k5_loader_wakeup") is not None,
        "rb_rename": _core_module("nfl2k5_rb_rename") is not None,
        "trophy_room": _core_module("nfl2k5_trophy_room") is not None,
        "name_keyboard": _core_module("nfl2k5_name_keyboard") is not None,
        "penalties": _core_module("nfl2k5_penalties") is not None,
        "uniform_choice": _core_module("nfl2k5_uniform_choice") is not None,
        "team_sleeves": _core_module("nfl2k5_team_sleeves") is not None,
        "kick_laces": _core_module("nfl2k5_kick_laces") is not None,
        "punter_holder": _core_module("nfl2k5_punter_holder") is not None,
        "franchise_practice": _core_module("nfl2k5_franchise_practice") is not None,
        "practice_squad": _core_module("nfl2k5_practice_squad") is not None,
        "depth_locks": _core_module("nfl2k5_depth_locks") is not None,
        "prospect_names": (_core_module("nfl2k5_prospect_names") is not None
                           and (ROOT / "data" / "nfl2k5_modern_names.csv").exists()),
        "player_star": _core_module("nfl2k5_player_star") is not None,
        "player_tags": _core_module("nfl2k5_player_tags") is not None,
        "star_career": _core_module("nfl2k5_star_career") is not None,  # b778-st2
        "roster_edits": _core_module("nfl2k5_roster_records") is not None,
        # the plan-dependent status function is never called without a selected plan; Build probes
        # the image with Catalog.load and reports available / foreign (a bare XBE: requires image)
        "espn25_plan": _core_module("nfl2k5_espn25_scenarios") is not None,
        "espn25_rosters": _espn25_rosters_available(),
        "historic_rosters_2026": _core_module("nfl2k5_historic_rosters") is not None,
        "classic_teams": _core_module("nfl2k5_classic_teams") is not None,  # b775-ct1
        "classic_crowd": (_core_module("nfl2k5_classic_crowd") is not None
                          and _core_module("nfl2k5_classic_teams") is not None),  # b81-seamen
        "seven_on_seven": (SEVEN_ON_SEVEN_RELEASED
                           and _core_module("nfl2k5_seven_on_seven") is not None
                           and _core_module("nfl2k5_seven_on_seven_book") is not None),
        "season_2026": (_core_module("nfl2k5_season_length") is not None
                        and _core_module("nfl2k5_trade_deadline") is not None
                        and _tools_module("nfl2k5_franchise_schedule") is not None
                        and (ROOT / "data" / "nfl_2026_schedule.json").exists()),
        "position_pools": (_core_module("nfl2k5_position_pools") is not None
                           and _tools_module("nfl2k5_playbook_position_recode") is not None
                           and _tools_module("nfl2k5_roster_reclassify") is not None
                           and callable(getattr(_tools_module("nfl2k5_roster_reclassify"), "olb_filter_policy", None))),
        "position_pools_keep_olb": (_core_module("nfl2k5_position_pools") is not None
                                    and callable(getattr(_tools_module("nfl2k5_roster_reclassify"), "olb_filter_policy", None))),
        # The scorebug used to be gated on two developer-only files (our repaint of the ESPN
        # mark, and an intermediate glTF that only the CLI mockup ever reads), so every install
        # but this workstation reported "Not available in this build" and the ADVANCED preset
        # skipped it silently.  Both retail-derived inputs and the derived art now come from
        # the user's own disc image at build time (nfl2k5_scorebug_source_art), so the step is
        # available whenever the writer and the generator are: the source is checked when the
        # build runs, where a non-image source is already refused with its own message.
        "scorebug_runtime": all(_core_module(name) is not None for name in (
            "nfl2k5_scorebug_runtime", "nfl2k5_scorebug_ingame", "nfl2k5_scorebug_resources", "nfl2k5_xbe_space")),
        **{key: _core_module("nfl2k5_music_policy") is not None for key in
           ("music_policy", "music_unlock", "music_userlist")},
        "music_project": all(_core_module(name) is not None for name in (
            "nfl2k5_music_build", "nfl2k5_music_catalog")),
        "music_library": _core_module("nfl2k5_music_banks") is not None,
        "scorebug": (_tools_module("nfl2k5_scorebug_layout") is not None
                     and _core_module("nfl2k5_scorebug_source_art") is not None
                     and _core_module("nfl2k5_scorebar_v3") is not None
                     and _scorebug_art_available()),
        "edge_rename": _core_module("nfl2k5_edge_rename") is not None,
        "commentary": _tools_module("nfl2k5_commentary_swap") is not None,
        "playbook_packs": (_core_module("nfl2k5_playbook_pack") is not None
                           and _tools_module("nfl2k5_playbook_position_recode") is not None),
        "depth_roles": (_core_module("nfl2k5_depth_roles") is not None
                        and _tools_module("nfl2k5_playbook_position_recode") is not None),
        "depth_chart_rows": (_core_module("nfl2k5_depth_chart_rows") is not None and _core_module("nfl2k5_position_pools") is not None
                             and _core_module("nfl2k5_modern_positions") is not None and _core_module("nfl2k5_depth_roles") is not None
                             and _tools_module("nfl2k5_playbook_position_recode") is not None and _tools_module("nfl2k5_roster_reclassify") is not None),
    }


def inspect_screen_timing(source: Path | str, level: str = "D") -> dict[str, Any]:
    module = _core_module("nfl2k5_screen_timing")
    if module is None:
        return {"status": "unavailable", "level": level, "books": []}
    try:
        return module.inspect_image(Path(source), level=level)
    except Exception as exc:  # noqa: BLE001 - preserve the refusal for the source status display
        return {"status": "foreign", "level": level, "books": [], "reason": str(exc)}


def inspect_scheme_states(source: Path | str) -> dict[str, Any]:
    """``position_pools``, ``edge_rename``, ``edge_rename_disc`` and ``scheme_labels`` of ``source``, as ``inspect`` reports them.

    These four are all the Rosters page needs to name a disc's position scheme, and ``inspect`` (about 150 status functions)
    took 50 s on a retail disc and over 3 minutes on a SOFTDRINK one, on the window's own thread. This reads the executable
    once and runs only these (b780 studio1). tests/mod_editor/test_b780_studio1_scheme_states.py holds it to ``inspect`` on a
    real executable and a real disc image."""

    source = Path(source)
    report = tt.read_scheme_states(source)
    out: dict[str, Any] = {
        "position_pools": "n/a", "edge_rename": report.get("edge_rename", "unknown"),
        "edge_rename_disc": report.get("edge_rename_disc"), "scheme_labels": report.get("scheme_labels", "unknown"),
    }
    if report.get("container") == "xiso":
        pools = _core_module("nfl2k5_position_pools")
        if pools is not None:
            try:
                out["position_pools"] = pools.status(_xbe_bytes(source))
            except Exception:  # noqa: BLE001 - the same fallback inspect() takes
                out["position_pools"] = "foreign"
    return out


def _names_and_keep_state(names_2026, source, xbe) -> tuple[str, str, bool, str]:
    """(ROST state, XBE state, Washington kept, state of the Keep Washington Redskins box) of one source.

    b81 stream-redskins: a source built with Washington kept reads "foreign" against the full 2026 manifest (every
    other club converted, Washington retail), so that form is recognised as the installed option and reported
    "applied". The box is offered ("retail") only where it is true: Washington's ROST names and XBE key paths are
    both the untouched retail set. A disc that already took the Commanders conversion (ROST "applied", or "foreign"
    beside an "applied" XBE once other roster edits are on it) cannot be reverted by ticking the box, so it reads
    "foreign": the panel disables it and says why."""
    rost_state = names_2026.image_status(source)
    xbe_state = names_2026.xbe_status(xbe)
    # A 128 MB Studio build grows the main ROST (the 2026 free agents ride in the arena's capacity records) and the
    # byte-exact reader refuses that layout, so it says "foreign" for every such disc. The identity strings of the
    # clubs read the same in any layout: use them to tell the three forms apart there (never to widen a state the
    # exact reader gave a verdict on).
    identity = getattr(names_2026, "image_identity_status", None)
    kept = False
    if not (rost_state == xbe_state and rost_state in ("retail", "applied")):
        kept_rost = names_2026.image_status(source, keep_washington=True)
        kept_xbe = names_2026.xbe_status(xbe, keep_washington=True)
        if kept_rost == "foreign" and kept_xbe == "applied" and identity is not None:
            kept_rost = identity(source, keep_washington=True)
        if kept_rost == kept_xbe == "applied":
            rost_state, xbe_state, kept = kept_rost, kept_xbe, True
    retail_names = rost_state == "retail"
    if rost_state == "foreign" and xbe_state == "retail" and identity is not None:
        retail_names = identity(source) == "retail"          # a grown 128 MB disc built without the 2026 names
    if kept:
        keep_state = "applied"
    elif retail_names and xbe_state == "retail":
        keep_state = "retail"
    else:
        keep_state = "foreign"
    return rost_state, xbe_state, kept, keep_state


def _refuse_to_convert_a_kept_disc(source) -> None:
    """Fail closed (b81 W4): a build WITHOUT Keep Washington Redskins from a disc that carries the kept form would run
    the uniform, nameplate and art passes on Washington's still-retail kits and convert the Redskins the disc keeps.
    The panels tick and lock the box on such a disc; a plan that arrives without it (a recipe, a script, a panel
    whose state read failed) is refused here instead of being built with the Redskins converted.

    Evidence of the kept form is either half: the key paths in default.xbe (``xbe_status(keep_washington=True)`` reads
    "applied" only for the kept form) or the clubs' identity strings (any ROST layout, including the grown 128 MB
    arena the byte-exact reader refuses). A disc whose names cannot be read at all gives no evidence and is built as
    asked; it is not a disc these readers know."""
    names = _core_module("nfl2k5_team_names_2026")
    if names is None:
        return
    try:
        evidence = names.xbe_status(_xbe_bytes(source), keep_washington=True) == "applied"
        if not evidence and hasattr(names, "image_identity_status"):
            evidence = names.image_identity_status(source, keep_washington=True) == "applied"
    except (OSError, ValueError, KeyError, struct.error):
        return
    if evidence:
        raise ValueError("This disc keeps Washington as the Redskins. Tick Keep Washington Redskins to build from it: "
                         "without it the uniform, nameplate and art steps would convert the Redskins' kits.")


def _inspect(source: Path | str, *, screen_timing: str | None = None) -> dict[str, Any]:
    """Current state of every patch in ``source`` (a default.xbe or a disc image)."""

    source = Path(source)
    report = tt.read_any(source)
    kept_washington_disc = False  # b81 W4: set when the names step finds Washington kept; the board and fan reads follow it
    out: dict[str, Any] = {
        "path": str(source), "container": report.get("container"),
        "throw": report["settings"], "catch_slider": report.get("catch_slider"),
        "accel_ramp": report.get("accel_ramp"), "draft_ai": report.get("draft_ai"),
        "draft_class": report.get("draft_class", "unknown"),  # b780 b1-draft
        "returner_fix": report.get("returner_fix", "unknown"), "progression": report.get("progression", "unknown"),
        "franchise_economy": report.get("franchise_economy", "unknown"),
        "scheme_labels": report.get("scheme_labels", "unknown"), "camera": report.get("camera", "unknown"),
        "kick_rules": report.get("kick_rules", "unknown"), "cpu_kick_aim": report.get("cpu_kick_aim", "unknown"), "dynamic_kickoff": report.get("dynamic_kickoff", "unknown"), "dynamic_kickoff_settings": report.get("dynamic_kickoff_settings"), "playoff_picture": report.get("playoff_picture", "unknown"), "depth_chart_rows": report.get("depth_chart_rows", "unknown"), "kick_power": report.get("kick_power", "unknown"), "widescreen": report.get("widescreen", "unknown"),
        "overtime": report.get("overtime", "unknown"), "team_column": report.get("team_column", "unknown"),
        "position_row": report.get("position_row", "unknown"), "probowl_order": report.get("probowl_order", "unknown"),
        "elbow_options": report.get("elbow_options", "unknown"),
        "the1wam_lineman_rating": report.get("the1wam_lineman_rating", "unknown"),
        "xemu_display_list_fix": report.get("xemu_display_list_fix", "unknown"),
        "resource_load_guard": report.get("resource_load_guard", "unknown"),
        "loader_wakeup_fix": report.get("loader_wakeup_fix", "unknown"),
        "rb_rename": report.get("rb_rename", "unknown"),
        "trophy_room": report.get("trophy_room", "unknown"),
        "name_keyboard": report.get("name_keyboard", "unknown"),
        "penalties": report.get("penalties", "unknown"),
        "uniform_choice": report.get("uniform_choice", "unknown"),
        "uniform_choice_mode": report.get("uniform_choice_mode"),
        "kick_laces": report.get("kick_laces", "unknown"),
        "punter_holder": report.get("punter_holder", "unknown"),
        "franchise_practice": report.get("franchise_practice", "unknown"),
        "practice_squad": report.get("practice_squad", "unknown"),
        "practice_reserves": report.get("practice_reserves", "unknown"),
        "depth_locks": report.get("depth_locks", "unknown"),
        "season_cap": report.get("season_cap", "unknown"),
        "modern_practice_field_team_logo": report.get("team_logo_swap", "unknown"),  # b76-pf P1: the executable's table
        **{key: report.get(key, "unknown") for key in
           ("momentum", "momentum_contact", "momentum_collisions", "momentum_settings",
            "read_option_runtime", "read_option_runtime_settings", "screen_hooks", "screen_hooks_settings", "coverage_trail", "coverage_hitch_brake", "franchise_edit_player", "cpu_money_downs", "cpu_money_downs_settings", "accelerated_clock", "accelerated_clock_settings", "coin_defer", "coin_defer_settings", "decided_clock", "decided_clock_settings", "cpu_scrambles", "cpu_scrambles_settings", "weekly_prep", "weekly_prep_cpu", "weekly_prep_remember", "weekly_prep_settings", "coach_ai", "playbook_pair", "deep_zone_facing", "deep_zone_bail", "deep_zone_settings",
            "guardian_overlay", "guardian_overlay_settings", "guardian_overlay_resources",
            "franchise_2026_rules", "franchise_2026_kernel", "franchise_2026_runtime_enforced",
            "senior_bowl", "senior_bowl_native_available", "my_career", "crib_reclaim", "franchise_autosave",
            "historic_teams_quick_game", "kickoff_return_blocking", "espn25_more_moments", "historic_stock_books", "espn25_named_previews", "espn25_era_rules", "k128_memory", "k128_roster_heap", "k128_early", "k128_settings", "letter_grades", "letter_grades_settings", "honors_page", "honors_page_settings", "my_career_home",
            "reserves_16", "created_teams_extra", "roster_arena_growth", "roster_arena_settings", "roster_arena_resource", "defensive_try", "zone_drop_cap", "zone_drop_settings", "all_stadiums", "coverage_slider", "scramble_tuning",
            "flatter_deep_ball", "chop_block_toggle", "chop_block_evidence",
            "music_shuffle", "music_shuffle_state", "practice_squad_screen", "abilities", "abilities_settings", "qb_spy", "calendar_engine")},
        "xbe_space": report.get("xbe_space", "unknown"),
        "kickoff_relocated": report.get("kickoff_relocated", "unknown"),
        "kickoff_relocated_settings": report.get("kickoff_relocated_settings"),
        # the executable half alone is never "applied": the name pool lives in pack 0 (both halves below for images)
        "prospect_names": ("partial" if report.get("prospect_names") == "applied" else report.get("prospect_names", "unknown")),
        "player_star": report.get("player_star", "unknown"), "player_tags": "n/a", "roster_edits": "n/a",
        "weather_plan": "requires image",
        "espn25_plan": "requires image", "espn25_rosters": "requires image",
        "seven_on_seven": report.get("seven_on_seven", "unknown"), "seven_on_seven_book": "n/a", "team_history": "n/a",
        "position_pools": "n/a", "position_pool_filters": "n/a", "season_2026": "n/a",
        "trade_deadline": report.get("trade_deadline", "unknown"), "kickoff_alignment": "n/a",
        "guardian_cap": report.get("guardian_cap", "n/a"),
        "screen_timing": "n/a", "modern_naming": "requires image", "team_names_2026": "n/a",
        "keep_washington_redskins": "n/a", "hires_pack": "requires image",
        **{key: report.get(key, "foreign") for key in (
            "scorebug_runtime", "scorebug_xbe", "music_policy", "music_unlock",
            "music_userlist", "music_state", "music_metadata_patch")},
        "scorebug_runtime_resources": "n/a", "music_project": "n/a", "music_library": "n/a",
        "scorebug": "n/a", "edge_rename": "unknown", "commentary": "unknown",
        # a pack is a recipe compiled into the books; there is no single site to read back,
        # so the receipt (not inspect) is the record of which packs went in
        "playbook_packs": "n/a",
        "depth_roles": "n/a",
    }
    ratings = _core_module("nfl2k5_team_ratings")
    out["team_ratings"] = ratings.status(_xbe_bytes(source)) if ratings is not None else "unavailable"
    play_art = _core_module("nfl2k5_play_art_routes")  # b776-pa2
    out["play_art_routes"] = play_art.status(_xbe_bytes(source)) if play_art is not None else "unavailable"
    spacing = _core_module("nfl2k5_formation_art_spacing")  # b777-tp1
    out["formation_art_spacing"] = spacing.status(_xbe_bytes(source)) if spacing is not None else "unavailable"
    run_blocking = _core_module("nfl2k5_run_blocking")  # b777-ol1
    out["run_blocking"] = run_blocking.status(_xbe_bytes(source)) if run_blocking is not None else "unavailable"
    pass_protection = _core_module("nfl2k5_pass_protection")  # b778-pr1
    out["pass_protection"] = pass_protection.status(_xbe_bytes(source)) if pass_protection is not None else "unavailable"
    pass_rush_stats = _core_module("nfl2k5_pass_rush_stats")  # b779-st1
    out["pass_rush_stats"] = pass_rush_stats.status(_xbe_bytes(source)) if pass_rush_stats is not None else "unavailable"
    passer_iq = _core_module("nfl2k5_cpu_passer_iq")  # b780 a-passer
    out["cpu_passer_iq"] = passer_iq.status(_xbe_bytes(source)) if passer_iq is not None else "unavailable"
    protection_calls = _core_module("nfl2k5_protection_calls")  # b780 p1-slide
    out["protection_calls"] = protection_calls.status(_xbe_bytes(source)) if protection_calls is not None else "unavailable"
    intro_autoskip = _core_module("nfl2k5_intro_autoskip")  # b780-mem1
    out["intro_autoskip"] = intro_autoskip.status(_xbe_bytes(source)) if intro_autoskip is not None else "unavailable"
    force_out = _core_module("nfl2k5_force_out")  # b778-fo1
    out["modern_force_out"] = force_out.status(_xbe_bytes(source)) if force_out is not None else "unavailable"
    delegation = _core_module("nfl2k5_front_office_delegation")  # b81 I18
    out["front_office_delegation"] = delegation.status(_xbe_bytes(source)) if delegation is not None else "unavailable"
    inbox = _core_module("nfl2k5_inbox_standings")
    out["inbox_standings"] = inbox.status(_xbe_bytes(source)) if inbox is not None else "unavailable"
    rookie_faces = _core_module("nfl2k5_rookie_faces")  # b778-rh1
    out["rookie_faces"] = rookie_faces.xbe_status(_xbe_bytes(source)) if rookie_faces is not None else "unavailable"
    from . import nfl2k5_cpu_kick_range as kick_range   # b81 sim kickoff (SC3; review G-1): reported like the kicking fixes
    out["cpu_kick_range"] = kick_range.status(_xbe_bytes(source))
    from . import nfl2k5_cpu_long_fg as long_fg         # b81 sim kickoff (SC3b): fourth-down CPU long field goal choice
    out["cpu_long_fg"] = long_fg.status(_xbe_bytes(source))
    alien = _core_module("nfl2k5_alien_prospect")  # b778-ee1
    out["alien_prospect"] = alien.xbe_status(_xbe_bytes(source)) if alien is not None else "unavailable"
    majestic_xbe = _core_module("nfl2k5_majestic13_xbe")  # b82: the fifth franchise Super Bowl's venue code
    out["majestic13_super_bowl"] = (majestic_xbe.franchise_status(_xbe_bytes(source)) if majestic_xbe is not None
                                    else "unavailable")
    team_sleeves = _core_module("nfl2k5_team_sleeves")  # b778-sl1
    out["team_sleeves"] = team_sleeves.status(_xbe_bytes(source)) if team_sleeves is not None else "unavailable"
    star_retention = _core_module("nfl2k5_star_retention")  # b778-fa1
    out["star_retention"] = star_retention.status(_xbe_bytes(source)) if star_retention is not None else "unavailable"
    team_building = _core_module("nfl2k5_team_building")  # b81 team building
    out["team_building"] = team_building.status(_xbe_bytes(source)) if team_building is not None else "unavailable"
    practice_injuries = _core_module("nfl2k5_practice_injuries")  # b778-pi1
    out["practice_injuries"] = (practice_injuries.status(_xbe_bytes(source)) if practice_injuries is not None
                                else "unavailable")
    ball_carriers = _core_module("nfl2k5_ball_carrier_ai")  # b778-ai5
    out["cpu_ball_carriers"] = ball_carriers.status(_xbe_bytes(source)) if ball_carriers is not None else "unavailable"
    runner_vision = _core_module("nfl2k5_runner_vision")  # b780 cv2-runner
    out["cpu_runner_vision"] = runner_vision.status(_xbe_bytes(source)) if runner_vision is not None else "unavailable"
    return_coverage = _core_module("nfl2k5_return_coverage")  # b778-kr1
    out["return_coverage"] = return_coverage.status(_xbe_bytes(source)) if return_coverage is not None else "unavailable"
    cards = _core_module("nfl2k5_backfield_cards")
    out["backfield_cards"] = cards.status(_xbe_bytes(source)) if cards is not None else "unavailable"
    gadget = _core_module("nfl2k5_gadget_play")  # beta 81 Q62
    out["gadget_play"] = gadget.status(_xbe_bytes(source)) if gadget is not None else "unavailable"
    sportscenter = _core_module("nfl2k5_sportscenter_lineup")
    out["sportscenter_lineup"] = sportscenter.status(_xbe_bytes(source)) if sportscenter is not None else "unavailable"
    draft_clock = _core_module("nfl2k5_draft_clock")  # b778-dr1
    out["franchise_draft_clock"] = draft_clock.status(_xbe_bytes(source)) if draft_clock is not None else "unavailable"
    comp_picks = _core_module("nfl2k5_comp_picks")  # b81 W1
    out["compensatory_picks"] = comp_picks.status(_xbe_bytes(source)) if comp_picks is not None else "unavailable"
    weekly = _core_module("nfl2k5_weekly_progression")  # b778-pg1
    out["weekly_progression"] = weekly.status(_xbe_bytes(source)) if weekly is not None else "unavailable"
    player_progress = _core_module("nfl2k5_player_progress_screen")  # b778-pg2/pg3
    out["player_progress"] = player_progress.status(_xbe_bytes(source)) if player_progress is not None else "unavailable"
    out["player_progress_visible"] = out["player_progress"]
    franchise_footer = _core_module("nfl2k5_franchise_footer")  # b780 j23
    out["franchise_history"] = (franchise_footer.status(_xbe_bytes(source)) if franchise_footer is not None
                                else "unavailable")
    college_guard = _core_module("nfl2k5_contract_college_guard")  # b778-cr1
    out["contract_college_guard"] = college_guard.status(_xbe_bytes(source)) if college_guard is not None else "unavailable"
    career_fix = _core_module("nfl2k5_coach_career_fix")  # b780 c1 (wired at b780-int)
    out["coach_career_fix"] = career_fix.status(_xbe_bytes(source)) if career_fix is not None else "unavailable"
    history_pool = _core_module("nfl2k5_history_pool")  # b780 hist1
    out["history_pool"] = history_pool.status(_xbe_bytes(source)) if history_pool is not None else "unavailable"
    numbers = _core_module("nfl2k5_modern_numbers")  # b81 modern numbers (the executable alone)
    out["modern_numbers"] = numbers.status(_xbe_bytes(source)) if numbers is not None else "unavailable"
    cb_tackles = _core_module("nfl2k5_sim_cb_tackles")  # b778-cb1
    out["sim_cb_tackles"] = cb_tackles.status(_xbe_bytes(source)) if cb_tackles is not None else "unavailable"
    rb_injuries = _core_module("nfl2k5_sim_rb_injuries")  # b779-sim2
    out["sim_rb_injuries"] = rb_injuries.status(_xbe_bytes(source)) if rb_injuries is not None else "unavailable"
    sim_realism = _core_module("nfl2k5_sim_realism")  # b779-sim2 r4
    out["sim_realism"] = sim_realism.status(_xbe_bytes(source)) if sim_realism is not None else "unavailable"
    if sim_realism is not None and hasattr(sim_realism, "revision"):  # b81 #49 ruling: which revision a disc carries
        out["sim_realism_revision"] = sim_realism.revision(_xbe_bytes(source))
    outcomes = _core_module("nfl2k5_sim_outcomes")  # b81 game outcomes
    out["sim_outcomes"] = outcomes.status(_xbe_bytes(source)) if outcomes is not None else "unavailable"
    from . import nfl2k5_sim_outcomes_r3 as outcomes_r3  # b81 R3-1..R3-3 late-pool helper
    out["sim_outcomes_r3"] = outcomes_r3.status(_xbe_bytes(source))
    from . import nfl2k5_sim_int_tail as int_tail  # b81 sim-int-tail: the interception roll's page
    out["sim_int_tail"] = int_tail.status(_xbe_bytes(source))
    qb_injuries = _core_module("nfl2k5_sim_qb_injuries")
    qb_settings = qb_injuries.read_settings(_xbe_bytes(source)) if qb_injuries is not None else {"status": "unavailable"}
    out["sim_qb_injuries"] = qb_settings["status"]
    out["sim_qb_injury_settings"] = qb_settings
    sim_scoring = _core_module("nfl2k5_sim_scoring")  # b81 scoring: simulated kicking, part of the option above
    out["sim_scoring"] = sim_scoring.status(_xbe_bytes(source)) if sim_scoring is not None else "unavailable"
    qb_room = _core_module("nfl2k5_qb_room")  # b81 qb34
    room_settings = qb_room.read_settings(_xbe_bytes(source)) if qb_room is not None else {"status": "unavailable"}
    out["qb_room"] = room_settings["status"]
    out["qb_room_settings"] = room_settings
    out.update(inspect_cpu_trades(_xbe_bytes(source)))  # b81 trades-all (R6)
    # b81 qb34 (coordinator's rule): a build whose quarterback injuries are above zero must carry the floor.
    injuries = (qb_settings.get("status") == "applied" and (qb_settings.get("mode") == "realistic"
                or (qb_settings.get("mode") == "custom" and (qb_settings.get("custom_rate") or 0) > 0)))
    floor_bit = getattr(qb_room, "STAGE_FLOOR", 64)
    # An earlier revision's page ("previous") still carries its floor; a Realistic edit upgrades it in place.
    out["qb_floor"] = ("applied" if room_settings.get("status") in ("applied", "previous")
                       and room_settings.get("stages", 0) & floor_bit
                       else "missing" if injuries else "not_needed")
    coach_carousel = _core_module("nfl2k5_coach_carousel")  # b780-c6
    out["coach_carousel"] = coach_carousel.status(_xbe_bytes(source)) if coach_carousel is not None else "unavailable"
    history_screen = _core_module("nfl2k5_history_screen")  # b780-j4
    out["history_screen"] = history_screen.status(_xbe_bytes(source)) if history_screen is not None else "unavailable"
    standings_records = _core_module("nfl2k5_standings_records")  # b780-j1
    out["standings_records"] = standings_records.status(_xbe_bytes(source)) if standings_records is not None else "unavailable"
    cpu_clock2 = _core_module("nfl2k5_cpu_clock2")  # b780 b-clock
    out["cpu_clock2"] = cpu_clock2.status(_xbe_bytes(source)) if cpu_clock2 is not None else "unavailable"
    out["cpu_clock2_overtime"] = out["cpu_clock2"]
    catch_snap = _core_module("nfl2k5_catch_snap_limit")  # b780-cv4
    out["catch_snap_limit"] = catch_snap.status(_xbe_bytes(source)) if catch_snap is not None else "unavailable"
    speed_threshold = _core_module("nfl2k5_speed_threshold")  # b780-cv5
    out["speed_threshold"] = speed_threshold.status(_xbe_bytes(source)) if speed_threshold is not None else "unavailable"
    out["speed_threshold_settings"] = (speed_threshold.verify(_xbe_bytes(source))
                                       if out["speed_threshold"] == "applied" else None)
    scramble_blocking = _core_module("nfl2k5_scramble_blocking")  # b780-cv7
    out["scramble_blocking"] = (scramble_blocking.status(_xbe_bytes(source)) if scramble_blocking is not None
                                else "unavailable")
    audible_legend = _core_module("nfl2k5_audible_legend")  # b780-p3
    out["audible_legend"] = audible_legend.status(_xbe_bytes(source)) if audible_legend is not None else "unavailable"
    lineup_roles = _core_module("nfl2k5_lineup_roles")  # b780 sub1
    out["lineup_roles"] = lineup_roles.status(_xbe_bytes(source)) if lineup_roles is not None else "unavailable"
    injured_reserve = _core_module("nfl2k5_injured_reserve")  # b780 IR1: retail, guard, applied (modern) or foreign
    out["injured_reserve"] = injured_reserve.status(_xbe_bytes(source)) if injured_reserve is not None else "unavailable"
    # b780 IR1: the two options' own states (the panel reads inspect()[option]): the guard is in both installs
    out["injured_reserve_guard"] = {"guard": "applied", "previous": "applied", "applied": "applied"}.get(out["injured_reserve"], out["injured_reserve"])
    out["modern_injured_reserve"] = {"guard": "retail"}.get(out["injured_reserve"], out["injured_reserve"])
    load_guard = _core_module("nfl2k5_load_user_team_guard")  # b780 mc1
    out["load_user_team_guard"] = load_guard.status(_xbe_bytes(source)) if load_guard is not None else "unavailable"
    save_list_guard = _core_module("nfl2k5_save_list_type_guard")  # b780 mc1
    out["save_list_type_guard"] = save_list_guard.status(_xbe_bytes(source)) if save_list_guard is not None else "unavailable"
    show_guard = _core_module("nfl2k5_show_block_guard")  # b81 ot-crash
    out["show_block_guard"] = show_guard.status(_xbe_bytes(source)) if show_guard is not None else "unavailable"
    edition_notes = _core_module("nfl2k5_edition_save_notes")  # beta 81 review M1
    out["edition_save_notes"] = edition_notes.status(_xbe_bytes(source)) if edition_notes is not None else "unavailable"
    sim_stats = _core_module("nfl2k5_sim_stats")  # b778-sim1
    out["sim_stats"] = sim_stats.status(_xbe_bytes(source)) if sim_stats is not None else "unavailable"
    quick_release = _core_module("nfl2k5_quick_long_release")  # b780-c-release
    out["quick_long_release"] = quick_release.status(_xbe_bytes(source)) if quick_release is not None else "unavailable"
    option_defaults = _core_module("nfl2k5_option_defaults")  # b779-df1
    out["option_defaults"] = option_defaults.status(_xbe_bytes(source)) if option_defaults is not None else "unavailable"
    clock_led = _core_module("nfl2k5_clock_led")  # b778-sd4
    out["modern_clock_led"] = clock_led.status(_xbe_bytes(source)) if clock_led is not None else "unavailable"
    # b778-bd2: these three are in the Modern preset but were missing from this report, so the
    # Build page disabled them and silently left them out of every UI build of that preset.
    crib_trophy = _core_module("nfl2k5_crib_trophy_room")
    out["crib_trophy_room"] = (crib_trophy.status(_xbe_bytes(source))
                               if crib_trophy is not None else "unavailable")
    star_career = _core_module("nfl2k5_star_career")
    out["star_career"] = star_career.status(_xbe_bytes(source)) if star_career is not None else "unavailable"
    module_loader = _core_module("nfl2k5_module_loader")
    out["module_loader"] = (module_loader.status(_xbe_bytes(source))
                            if module_loader is not None else "unavailable")
    # The award history is a roster-pool write with no executable site to read back; its
    # own writer skips honors already present, so a disc image can always take it.
    out["honors_history"] = "retail" if report.get("container") == "xiso" else "n/a"
    if report.get("container") == "xiso":
        moments = _core_module("nfl2k5_espn25_more_moments")
        stock = _core_module("nfl2k5_stock_books")
        try:
            out["espn25_named_previews"] = moments.named_image_status(source)
            if out["espn25_named_previews"] != report.get("espn25_named_previews"):
                out["espn25_named_previews"] = "foreign"
            bank_state = stock.image_status(source)
            if bank_state != out["historic_stock_books"]:
                out["historic_stock_books"] = "foreign"
        except (OSError, ValueError):
            out["espn25_named_previews"] = "foreign"
            out["historic_stock_books"] = "foreign"
        out["modern_naming"] = tt.modern_naming_patch.image_status(source)
        try:
            out["modern_naming_details"] = tt.modern_naming_patch.image_preview(source)
        except (OSError, ValueError) as exc:
            out["modern_naming_details"] = {"reason": str(exc)}
        hires = _core_module("nfl2k5_hires_pack")
        if hires is not None:
            try:
                out["hires_pack_details"] = hires.inspect_image(source)
                out["hires_pack"] = out["hires_pack_details"]["status"]
            except Exception as exc:  # preserve malformed resource evidence for display
                out["hires_pack"] = "foreign"
                out["hires_pack_details"] = {"status": "foreign", "reason": str(exc)}
        names_2026 = _core_module("nfl2k5_team_names_2026")
        if names_2026 is not None:
            try:
                xbe = _xbe_bytes(source)
                rost_state, xbe_state, kept, keep_state = _names_and_keep_state(names_2026, source, xbe)
                kept_washington_disc = kept
                # u3: the names (ROST) and their engine key paths (XBE) are one option: both or neither
                out["team_names_2026"] = rost_state if rost_state == xbe_state else "foreign"
                out["team_names_2026_xbe"] = xbe_state
                out["keep_washington_redskins"] = keep_state
                manifest = names_2026.manifest(keep_washington=kept)
                out["team_names_2026_details"] = {"teams": manifest["teams"], "strg_audit": manifest["strg_audit"]}
            except (OSError, ValueError):
                out["team_names_2026"] = "foreign"
                out["keep_washington_redskins"] = "foreign"
        runtime = _core_module("nfl2k5_scorebug_ingame")
        if runtime is not None:
            out["scorebug_runtime_resources"] = runtime.runtime_image_status(source)
        try:
            archive = _core_module("nfl2k5_music_archive")
            with archive.Disc(source) as disc:
                out["music_library"] = "available"
                out["music_library_counts"] = {k: len(v.boundaries) - 1 for k, v in disc.banks.items()}
            music = _core_module("nfl2k5_music_build")
            with music._banks_module().DiscBanks(source) as disc:
                out["music_project"] = "available"
        except (ValueError, OSError):
            pass
        screen = inspect_screen_timing(source, screen_timing or "D")
        out["screen_timing"] = screen["status"]
        out["screen_timing_details"] = screen
        roles = _core_module("nfl2k5_depth_roles")
        if roles is not None:
            try:
                role_state = roles.status(source)
                out["depth_roles"] = role_state["status"]
                out["depth_roles_books"] = role_state["books"]
            except Exception:  # noqa: BLE001
                out["depth_roles"] = "foreign"
        align = _tools_module("nfl2k5_kickoff_alignment")
        if align is not None:
            try:
                out["kickoff_alignment"] = align.status(source)["status"]
            except Exception:  # noqa: BLE001
                out["kickoff_alignment"] = "foreign"
        returns = _tools_module("nfl2k5_kickoff_returns")
        if returns is not None:
            try:
                out["kickoff_returns"] = returns.status(source)["status"]
            except Exception:  # noqa: BLE001
                out["kickoff_returns"] = "foreign"
        pools = _core_module("nfl2k5_position_pools")
        if pools is not None:
            try:
                pools_xbe = _xbe_bytes(source)
                out["position_pools"] = pools.status(pools_xbe)
                out["position_pool_lineup"] = pools.lineup_status(pools_xbe)
                out["position_pool_filters"] = pools.filter_list_status(pools_xbe)
            except Exception:  # noqa: BLE001
                out["position_pools"] = "foreign"
                out["position_pool_filters"] = "foreign"
        season = _core_module("nfl2k5_season_length")
        if season is not None:
            try:
                out["season_2026"] = season.simple_status(_xbe_bytes(source))
            except Exception:  # noqa: BLE001
                out["season_2026"] = "foreign"
        deadline = _core_module("nfl2k5_trade_deadline")
        if deadline is not None:
            try:
                out["trade_deadline"] = deadline.status(_xbe_bytes(source))
            except Exception:  # noqa: BLE001
                out["trade_deadline"] = "foreign"
        sbl = _tools_module("nfl2k5_scorebug_layout")
        if sbl is not None:
            try:
                out["scorebug"] = sbl.status(source)
            except Exception:  # noqa: BLE001
                out["scorebug"] = "foreign"
        book = _core_module("nfl2k5_seven_on_seven_book")
        if book is not None:
            try:
                out["seven_on_seven_book"] = book.status(source)
            except Exception:  # noqa: BLE001
                out["seven_on_seven_book"] = "foreign"
        history = _core_module("nfl2k5_team_history")
        if history is not None:
            try:
                out["team_history"] = history.status(source)
            except Exception:  # noqa: BLE001
                out["team_history"] = "foreign"
        names = _core_module("nfl2k5_prospect_names")
        if names is not None:
            try:
                out["prospect_names"] = names.image_status(source)
            except Exception:  # noqa: BLE001
                out["prospect_names"] = "foreign"
        tags = _core_module("nfl2k5_player_tags")
        if tags is not None:
            try:
                out["player_tags"] = tags.status(source)
            except Exception:  # noqa: BLE001
                out["player_tags"] = "foreign"
        records = _core_module("nfl2k5_roster_records")
        if records is not None:
            try:
                out["roster_edits"] = records.status(source)
            except Exception:  # noqa: BLE001
                out["roster_edits"] = "foreign"
        espn = _core_module("nfl2k5_espn25_scenarios")
        if espn is not None:
            # the fixed SITU / historic ROST layout of a USA disc: available, else foreign (never a
            # plan status: that needs the selected plan, which inspect does not have)
            try:
                espn.Catalog.load(source)
                out["espn25_plan"] = "available"
            except Exception:  # noqa: BLE001
                out["espn25_plan"] = "foreign"
        weather = _core_module("nfl2k5_weather")
        if weather is None:
            out["weather_plan"] = "unavailable"
        else:
            try:
                weather.load_resource(source)  # Parses bounded ROST + resolved 82-row table.
                out["weather_plan"] = "available"
            except (OSError, ValueError):
                out["weather_plan"] = "foreign"
        rosters = _core_module("nfl2k5_espn25_rosters")
        if rosters is not None:
            try:
                out["espn25_rosters"] = rosters.image_status(source)
            except Exception:  # noqa: BLE001
                out["espn25_rosters"] = "foreign"
        seasons = _core_module("nfl2k5_historic_rosters")
        if seasons is not None:
            out["historic_rosters_2026"] = seasons.image_status(source)
        classic = _core_module("nfl2k5_classic_teams")  # b775-ct1: the executable half (the files need the retail source)
        if classic is not None:
            try:
                out["classic_teams"] = classic.xbe_status(rosters.read_xbe(source)) if rosters is not None else "foreign"
            except Exception:  # noqa: BLE001
                out["classic_teams"] = "foreign"
        crowd = _core_module("nfl2k5_classic_crowd")  # b81-seamen: the executable half (the files need the retail source)
        if crowd is not None:
            try:
                out["classic_crowd"] = crowd.xbe_status(rosters.read_xbe(source)) if rosters is not None else "foreign"
            except Exception:  # noqa: BLE001
                out["classic_crowd"] = "foreign"
    if "edge_rename" in report:
        out["edge_rename"] = report.get("edge_rename")
        out["edge_rename_disc"] = report.get("edge_rename_disc")
    # Which disc this is decides whether Build will work at all, so the panel can say it
    # before anyone presses the button rather than after a step has refused.
    if report.get("container") == "xiso":
        identity = disc_identity(source)
        out["disc_identity"] = identity.as_json() if identity is not None else None
        out["disc_identity_line"] = identity.line() if identity is not None else ""
        out["disc_identity_headline"] = identity.headline if identity is not None else ""
    else:
        out["disc_identity"] = None
        out["disc_identity_line"] = ""
        out["disc_identity_headline"] = ""
    haze = _core_module("nfl2k5_weather_haze")
    if haze is None:
        out["weather_haze"] = "unavailable"
    else:
        try:
            out["weather_haze"] = haze.status(_xbe_bytes(source))
        except (OSError, ValueError):
            out["weather_haze"] = "unknown"
    kerning = _core_module("nfl2k5_number_kerning")  # b76-k2
    if kerning is None:
        out["number_kerning"] = "unavailable"
    else:
        try:
            out["number_kerning"] = kerning.status(_xbe_bytes(source))
        except (OSError, ValueError):
            out["number_kerning"] = "unknown"
    modern = _core_module("nfl2k5_modern_color")
    if modern is None:
        out["modern_color"] = "unavailable"
    else:
        try:
            colour_receipt = modern.read_image_receipt(source)
            colour_settings = colour_receipt["settings"] if colour_receipt else None
            out["modern_color"] = modern.xbe_status(_xbe_bytes(source), colour_settings)
            if colour_receipt is not None:
                bundles = modern.image_status(source, receipt=colour_receipt)
                if bundles != out["modern_color"]:
                    out["modern_color"] = "foreign"
                else:
                    out["modern_color_settings"] = colour_settings
        except (OSError, ValueError):
            out["modern_color"] = "unknown"
    arrowhead = _core_module("nfl2k5_modern_arrowhead")
    if arrowhead is None:
        out["modern_arrowhead"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_arrowhead"] = "needs_image"
    else:
        try:
            out["modern_arrowhead"] = arrowhead.image_status(source)
        except (OSError, ValueError):
            out["modern_arrowhead"] = "unknown"
    metlife = _core_module("nfl2k5_modern_metlife")
    if metlife is None:
        out["modern_metlife"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_metlife"] = "needs_image"
    else:
        try:
            out["modern_metlife"] = metlife.image_status(source)
        except (OSError, ValueError):
            out["modern_metlife"] = "unknown"
    venues26 = _core_module("nfl2k5_modern_venues_2026")  # b76-u4
    if venues26 is None:
        out["modern_venues_2026"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_venues_2026"] = "needs_image"
    else:
        try:
            out["modern_venues_2026"] = venues26.image_status(source, keep_washington=kept_washington_disc)
        except (OSError, ValueError):
            out["modern_venues_2026"] = "unknown"
    helmets = _core_module("nfl2k5_modern_helmets")  # b76-hm
    if helmets is None:
        out["modern_helmets"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_helmets"] = "needs_image"
    else:
        try:
            out["modern_helmets"] = helmets.image_status(source)
        except (OSError, ValueError):
            out["modern_helmets"] = "unknown"
    metlife_model = _core_module("nfl2k5_metlife_model")
    if metlife_model is None:
        out["modern_metlife_model"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_metlife_model"] = "needs_image"
    else:
        try:
            out["modern_metlife_model"] = metlife_model.image_status(source)
        except (OSError, ValueError):
            out["modern_metlife_model"] = "unknown"
    sofi = _core_module("nfl2k5_sofi_model")  # b76-u6
    if sofi is None:
        out["modern_sofi"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_sofi"] = "needs_image"
    else:
        try:
            out["modern_sofi"] = sofi.image_status(source)
        except (OSError, ValueError):
            out["modern_sofi"] = "unknown"
    highmark = _core_module("nfl2k5_highmark_model")  # b76-st
    if highmark is None:
        out["modern_highmark"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_highmark"] = "needs_image"
    else:
        try:
            out["modern_highmark"] = highmark.image_status(source)
        except (OSError, ValueError):
            out["modern_highmark"] = "unknown"
    att = _core_module("nfl2k5_att_model")  # b76-st2
    if att is None:
        out["modern_att"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_att"] = "needs_image"
    else:
        try:
            out["modern_att"] = att.image_status(source)
        except (OSError, ValueError):
            out["modern_att"] = "unknown"
    levis = _core_module("nfl2k5_levis_model")  # b76-st2
    if levis is None:
        out["modern_levis"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_levis"] = "needs_image"
    else:
        try:
            out["modern_levis"] = levis.image_status(source)
        except (OSError, ValueError):
            out["modern_levis"] = "unknown"
    allegiant = _core_module("nfl2k5_allegiant_model")  # b76-st2
    if allegiant is None:
        out["modern_allegiant"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_allegiant"] = "needs_image"
    else:
        try:
            out["modern_allegiant"] = allegiant.image_status(source)
        except (OSError, ValueError):
            out["modern_allegiant"] = "unknown"
    mercedes_benz = _core_module("nfl2k5_mercedes_benz_model")  # b76-st2
    if mercedes_benz is None:
        out["modern_mercedes_benz"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_mercedes_benz"] = "needs_image"
    else:
        try:
            out["modern_mercedes_benz"] = mercedes_benz.image_status(source)
        except (OSError, ValueError):
            out["modern_mercedes_benz"] = "unknown"
    usbank = _core_module("nfl2k5_usbank_model")  # b76-st3
    if usbank is None:
        out["modern_usbank"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_usbank"] = "needs_image"
    else:
        try:
            out["modern_usbank"] = usbank.image_status(source)
        except (OSError, ValueError):
            out["modern_usbank"] = "unknown"
    lucas_oil = _core_module("nfl2k5_lucas_oil_model")  # b76-st3
    if lucas_oil is None:
        out["modern_lucas_oil"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_lucas_oil"] = "needs_image"
    else:
        try:
            out["modern_lucas_oil"] = lucas_oil.image_status(source)
        except (OSError, ValueError):
            out["modern_lucas_oil"] = "unknown"
    state_farm = _core_module("nfl2k5_state_farm_model")  # b76-st3
    if state_farm is None:
        out["modern_state_farm"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_state_farm"] = "needs_image"
    else:
        try:
            out["modern_state_farm"] = state_farm.image_status(source)
        except (OSError, ValueError):
            out["modern_state_farm"] = "unknown"
    hard_rock = _core_module("nfl2k5_hard_rock_model")  # b76-st4
    if hard_rock is None:
        out["modern_hard_rock"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_hard_rock"] = "needs_image"
    else:
        try:
            out["modern_hard_rock"] = hard_rock.image_status(source)
        except (OSError, ValueError):
            out["modern_hard_rock"] = "unknown"
    gillette = _core_module("nfl2k5_gillette_model")  # b76-st4
    if gillette is None:
        out["modern_gillette"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_gillette"] = "needs_image"
    else:
        try:
            out["modern_gillette"] = gillette.image_status(source)
        except (OSError, ValueError):
            out["modern_gillette"] = "unknown"
    lambeau = _core_module("nfl2k5_lambeau_model")  # b76-st4
    if lambeau is None:
        out["modern_lambeau"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_lambeau"] = "needs_image"
    else:
        try:
            out["modern_lambeau"] = lambeau.image_status(source)
        except (OSError, ValueError):
            out["modern_lambeau"] = "unknown"
    everbank = _core_module("nfl2k5_everbank_model")  # b76-st4
    if everbank is None:
        out["modern_everbank"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_everbank"] = "needs_image"
    else:
        try:
            out["modern_everbank"] = everbank.image_status(source)
        except (OSError, ValueError):
            out["modern_everbank"] = "unknown"
    majestic = _core_module("nfl2k5_majestic13_venue")  # b82: the row, the nine bundles and the menu picture
    if majestic is None:
        out["majestic13"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["majestic13"] = "needs_image"
    else:
        try:
            out["majestic13"] = majestic.status(source)
        except (OSError, ValueError):
            out["majestic13"] = "unknown"
    if everbank is None:  # b76-st4: the construction sub-option: retail (still to choose), on, off, mixed or foreign
        out["modern_everbank_construction"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_everbank_construction"] = "needs_image"
    else:
        try:
            out["modern_everbank_construction"] = everbank.construction_status(source)
        except (OSError, ValueError):
            out["modern_everbank_construction"] = "unknown"
    board_kit = _core_module("nfl2k5_board_kit")  # b76-st5
    if board_kit is None:
        out["modern_board_kit"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_board_kit"] = "needs_image"
    else:
        try:
            # its own name: this used to overwrite ``report`` (tt.read_any's), so the intro rows below read "requires
            # image" on every disc image since beta 77 (reviewer 1, 12/10)
            kit_report = board_kit.image_report(source, brief=True,  # one reading: the state and the stadiums that stay as they are
                                                keep_washington=kept_washington_disc)
            out["modern_board_kit"] = kit_report["state"]
            if kit_report["skipped"]:
                out["modern_board_kit_skips"] = [row["stadium"] for row in kit_report["skipped"]]
        except (OSError, ValueError):
            out["modern_board_kit"] = "unknown"
    practice = _core_module("nfl2k5_practice_field_model")  # b76-pf
    if practice is None:
        out["modern_practice_field"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_practice_field"] = "needs_image"
    else:
        try:
            out["modern_practice_field"] = practice.image_status(source)
        except (OSError, ValueError):
            out["modern_practice_field"] = "unknown"
    surfaces = _core_module("nfl2k5_modern_surfaces")  # b76-tf
    if surfaces is None:
        out["modern_surfaces"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_surfaces"] = "needs_image"
    else:
        try:
            out["modern_surfaces"] = surfaces.image_status(source)
        except (OSError, ValueError):
            out["modern_surfaces"] = "unknown"
    marks = _core_module("nfl2k5_espn_marks")
    if marks is None:
        out["espn_marks_2026"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["espn_marks_2026"] = "needs_image"
    else:
        try:
            out["espn_marks_2026"] = marks.image_status(source)
        except (OSError, ValueError):
            out["espn_marks_2026"] = "unknown"
    # b76-p2: ESPN 2026 wipes and boards (six scene resources in wipe.cdf and the menu and bumper scenes)
    wipes = _core_module("nfl2k5_espn_wipes_boards")
    if wipes is None:
        out["espn_wipes_boards_2026"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["espn_wipes_boards_2026"] = "needs_image"
    else:
        try:
            out["espn_wipes_boards_2026"] = wipes.image_status(source)
        except (OSError, ValueError):
            out["espn_wipes_boards_2026"] = "unknown"
    # b76-km: the 2026 kick meter (KickArrow, KickMeter and windmeter in gamedata.iff)
    kick_meter = _core_module("nfl2k5_kick_meter_2026")
    if kick_meter is None:
        out["kick_meter_2026"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["kick_meter_2026"] = "needs_image"
    else:
        try:
            out["kick_meter_2026"] = kick_meter.image_status(source)
        except (OSError, ValueError):
            out["kick_meter_2026"] = "unknown"
    # b77-v1: modern goalposts (the two shared goalpost scenes in gamedata.iff and three executable operands)
    goalposts = _core_module("nfl2k5_modern_goalposts")
    if goalposts is None:
        out["modern_goalposts"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_goalposts"] = "needs_image"
    else:
        try:
            out["modern_goalposts"] = goalposts.image_status(source)
        except (OSError, ValueError):
            out["modern_goalposts"] = "unknown"
    # b775-hs1: hair styles (the two player scenes, nine hair textures in outer 3 and the executable owner)
    hair = _core_module("nfl2k5_hair_styles")
    if hair is None:
        out["hair_styles"] = "unavailable"
    elif not tt.is_disc_image(source):
        out["hair_styles"] = "needs_image"
    else:
        try:
            out["hair_styles"] = hair.image_status(source)
        except (OSError, ValueError):
            out["hair_styles"] = "unknown"
    sides = _core_module("nfl2k5_helmet_side_numbers")  # b81 helmet-sides
    if sides is None:
        out["helmet_side_numbers"] = "unavailable"
    elif not tt.is_disc_image(source):
        out["helmet_side_numbers"] = "needs_image"
    else:
        try:
            out["helmet_side_numbers"] = sides.image_status(source)
        except (OSError, ValueError):
            out["helmet_side_numbers"] = "unknown"
    # b776-ai2: the CPU AI owners (executable only, so a bare default.xbe reads too)
    reads, ball = _core_module("nfl2k5_cpu_qb_reads"), _core_module("nfl2k5_db_ball_play")
    dive = _core_module("nfl2k5_dive_window")  # b780-cv3
    try:
        xbe = _xbe_bytes(source) if reads is not None or ball is not None or dive is not None else b""
    except (OSError, ValueError):
        xbe = None
    for key, module, read in (("cpu_qb_zone_windows", reads, lambda m, x: m.component_status(x, "zone_windows")),
                              ("cpu_qb_recheck", reads, lambda m, x: m.component_status(x, "recheck")),
                              ("cpu_qb_tiers", reads, lambda m, x: m.component_status(x, "tiers")),
                              ("db_ball_play", ball, lambda m, x: m.status(x)),
                              ("db_dive_window", dive, lambda m, x: m.status(x))):
        out[key] = "unavailable" if module is None else "unknown" if xbe is None else read(module, xbe)
    accuracy = _core_module("nfl2k5_qb_accuracy")  # b777-qb3
    if accuracy is None:
        out["qb_accuracy"] = "unavailable"
    else:
        try:
            out["qb_accuracy"] = accuracy.status(_xbe_bytes(source))
        except (OSError, ValueError):
            out["qb_accuracy"] = "unknown"
    # b776-ns1: the per-kit jersey number size (the executable's table)
    number_scale = _core_module("nfl2k5_team_number_scale")
    if number_scale is None:
        out["team_number_scale"] = "unavailable"
    else:
        try:
            out["team_number_scale"] = number_scale.status(_xbe_bytes(source))
        except (OSError, ValueError):
            out["team_number_scale"] = "unknown"
    # b77-co1: the 2026 head coaches (32 coach models, two portrait slots, two coach-record photo ids)
    coaches = _core_module("nfl2k5_modern_coaches")
    if coaches is None:
        out["modern_coaches"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_coaches"] = "needs_image"
    else:
        try:
            out["modern_coaches"] = coaches.image_status(source)
        except (OSError, ValueError):
            out["modern_coaches"] = "unknown"
    # b77-fr1: the 2026 fans (the 32 clubs' crowd texture sets of the crowd-reaction cutaways)
    fans = _core_module("nfl2k5_modern_fans")
    if fans is None:
        out["modern_fans"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_fans"] = "needs_image"
    else:
        try:
            out["modern_fans"] = fans.image_status(source, keep_washington=kept_washington_disc)
        except (OSError, ValueError):
            out["modern_fans"] = "unknown"
    # b77-rf1: the 2025-26 officials (the referee scene, the caps and the number textures of gamedata.iff)
    officials = _core_module("nfl2k5_modern_officials")
    if officials is None:
        out["modern_officials"] = "unavailable"
    elif not (source.is_dir() or tt.is_disc_image(source)):
        out["modern_officials"] = "needs_image"
    else:
        try:
            out["modern_officials"] = officials.image_status(source)
        except (OSError, ValueError):
            out["modern_officials"] = "unknown"
    finish = _core_module("nfl2k5_helmet_finish")
    if finish is None:
        out["helmet_finish"] = "unavailable"
    else:
        try:
            out["helmet_finish"] = finish.status(_xbe_bytes(source))
        except (OSError, ValueError):  # a synthetic or foreign image without a readable executable
            out["helmet_finish"] = "unknown"
    intro = _core_module("nfl2k5_intro_videos")
    out["trim_intro_videos"] = (intro.image_status(source) if intro is not None and report.get("container") == "xiso"
                                else "requires image")
    custom_intro = _core_module("nfl2k5_custom_intro")
    out["custom_intro"] = (custom_intro.image_status(source)
                           if custom_intro is not None and report.get("container") == "xiso" else "requires image")
    if DEFER_RELEASE_HASH and out.get("container") == "xiso":   # b81 owner pass W1; the parent hashes (reviewer 1)
        out["softdrink_release_pending"] = [entry["name"] for entry in released_disc_candidates(source)]
        out["softdrink_release"] = None
        out["v09_standard_update"] = False
        return out
    return finish_release_identity(out, source)


def inspect(source: Path | str, *, screen_timing: str | None = None) -> dict[str, Any]:
    """Current state of every patch in ``source`` (a default.xbe or a disc image).

    The read asks ~150 status functions about one executable, and each re-ran its scale-out structure checks; they run
    once per executable inside the memo (``studio_inspection.memoised_validation``), which is dropped when this returns."""

    from .studio_inspection import memoised_validation
    with memoised_validation():
        return _inspect(source, screen_timing=screen_timing)


def _check_playbook_menus(target: Path, progress: Callable[..., Any]) -> dict[str, Any] | None:
    """Refuse unsafe labels or formation menus in every PLAY book on the image.

    Includes the native label slot and no-argument printf contract, duplicate
    links that hang the list, selection groups and unreachable/out-of-range
    links. Returns None when the modules are not part of this build.
    """
    inspector = _core_module("nfl2k5_playbook_inspector")
    packs = _core_module("nfl2k5_playbook_pack")
    if inspector is None or packs is None or not hasattr(inspector, "playcall_ui_problems"):
        return None
    progress("Checking every playbook's names and play menus", 0, 0)
    books, problems = 0, []
    recode = packs._outer_image()
    names = {index: name for name, index in getattr(recode, "BOOK_ENTRIES", {}).items()}
    with recode.OuterImage(target) as archive:
        for entry in archive.entries_with_head(b"PLAY"):
            books += 1
            raw = archive.read_entry(entry.index)
            issues = inspector.playcall_ui_problems(raw)
            if not issues:
                issues = inspector.category_menu_problems(raw)
            if not issues and hasattr(packs, "audible_table_problems"):
                # b779 au1: the header audibles (offense No Huddle, defense audibles at the line) must name a play the
                # native panel can show; a defensive audible left on a front crashed the v0.7 game when browsed.
                issues = packs.audible_table_problems(raw, book_name=names.get(entry.index))
            problems += [f"book {entry.index}: {problem}"
                         for problem in issues]
    if problems:
        raise RuntimeError("A playbook on this build has unsafe play-call names or menus: " + "; ".join(problems[:4])
                           + (f"; and {len(problems) - 4} more" if len(problems) > 4 else ""))
    return {"books": books, "problems": 0}


def _xbe_bytes(source: Path) -> bytes:
    source = Path(source)  # fx1 (review pr67): BuildPlan.source is a str; a bare default.xbe raised AttributeError
    if tt.is_disc_image(source):
        fd = os.open(source, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            size = os.fstat(fd).st_size
            off, length = tt.image_xbe_extent(fd, size)
            return platform_compat.pread(fd, length, off)
        finally:
            os.close(fd)
    return source.read_bytes()


def _check_playbook_scoring(target: Path, progress: Callable[..., Any]) -> dict[str, Any]:
    """Fail closed on every final PLAY, after all book writers, before publication."""
    from . import nfl2k5_play_scoring as scoring
    packs = _core_module("nfl2k5_playbook_pack")
    if packs is None:
        raise RuntimeError("Native PLAY scoring requires the playbook archive reader")
    payload = _xbe_bytes(target)
    with packs._outer_image().OuterImage(target) as archive:
        books = [(entry.index, archive.read_entry(entry.index)) for entry in archive.entries_with_head(b"PLAY")]
    # The books are scored in worker processes and consumed in book order (nfl2k5_play_scoring.require_safe_many).
    rows = scoring.require_safe_many(
        books, payload, progress=lambda index, done, total: progress(
            f"Checking native play scoring: book {index}", done, total))
    if not rows:
        raise RuntimeError("Native PLAY scoring found no books in the build")
    progress("Native play scoring complete", len(rows), len(books))
    return {"status": "applied", "schema": scoring.SCHEMA, "books": len(rows), "faults": 0, "results": rows}


def _copy_private_build_source(source, target, receipt, progress, consume):
    _step("copy")
    progress("Copying the image", 0, 0)
    if target.exists():
        target.unlink()
    if consume:
        os.replace(source, target)
    else:
        from .build_io import copy_image
        import hashlib
        # Hashed as it is copied; the measured outcome never reads the
        # source again (beta 74).
        source_hasher = hashlib.sha256()
        copy_image(source, target, progress, source_hasher)
        receipt["source_sha256"] = source_hasher.hexdigest()
        build_steps.fact("source_sha256", receipt["source_sha256"])
    receipt["steps"].append({"step": "copy"})


def _compact_build_disc(target, original, receipt, progress):
    _step("disc_compaction")
    # DESIGN: all growth writers have finished. Compact only this disposable
    # build copy, then run the publication gates through its new directory.
    from .xdvdfs_compact import finish_private
    compacted = finish_private(target, original=original, progress=progress)
    receipt["disc_compaction"] = compacted
    receipt["result"]["image_size"] = compacted["output_bytes"]
    receipt["result"].pop("image_sha256", None)
    return compacted


def _refresh_readback(receipt, target, taken, screen_timing=None):
    """b81 #43 (coordinator ruling 3): a full build takes its readback (inspect) at verify_composed, before the late
    owner steps (team building, injured reserve, the quarterback room, CPU trades, SportsCenter news, ...). Those steps
    write only their own result key, so a readback key derived from their owner kept its earlier state: the combined
    B build's receipt read modern injured reserve "retail" on a disc that carries it. Read the finished build again
    after the last step: every key still holding the earlier readback's value takes the fresh one, a key the fresh
    readback adds is added, and a key a step set itself since (a level, a mode, "left_out") keeps the step's value.
    ``taken`` is a copy of the earlier readback; None (the hires-pack path, verified by identity) leaves the result."""
    if taken is None:
        return
    fresh = inspect(target, screen_timing=screen_timing)
    result, missing = receipt["result"], object()
    for key, value in fresh.items():
        if key not in result or result[key] == taken.get(key, missing):
            result[key] = value


def _verify_finished_game_disc(target, receipt, progress):
    from .nfl2k5_disc_extents import validate_image
    receipt["disc_extents"] = validate_image(target)
    receipt["playbook_scoring"] = _check_playbook_scoring(target, progress)


def _pack0_extent(descriptor: int) -> tuple[int, int]:
    """(absolute byte offset, size) of vc_53450030/0 in the open image, from its XDVDFS directory."""

    xc = tt._xdvdfs_module()
    try:
        offset, size = xc.pack_extent(descriptor, os.fstat(descriptor).st_size, "0")
    except xc.PatchError as exc:
        raise ValueError(f"cannot locate the schedule template pack: {exc}") from exc
    if size != PACK0_SIZE:
        raise ValueError(f"vc_53450030/0 in this image is {size} bytes, not the retail {PACK0_SIZE}")
    return offset, size


def _write_xbe_bytes(target: Path, payload: bytes) -> None:
    if tt.is_disc_image(target):
        fd = os.open(target, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            size = os.fstat(fd).st_size
            off, length = tt.image_xbe_extent(fd, size)
            if len(payload) != tt.EXPECTED_XBE_SIZE:
                # The generalized writer validates growth and rolls back same-size replays too.
                from . import nfl2k5_depth_chart_storage as storage
                storage.write_image_xbe(fd, payload)
            else:
                platform_compat.pwrite(fd, payload, off)
            os.fsync(fd)
        finally:
            os.close(fd)
    else:
        target.write_bytes(payload)


#: Held after the practice playtest: keep the implementation for future repair.
#: Old recipes cannot opt in, and builds retire an already installed menu entry.
SEVEN_ON_SEVEN_RELEASED = False


def retire_seven_on_seven(target: Path) -> dict[str, Any]:
    """Studio's fixed-size retirement pass, also usable on an extracted XBE."""
    before = _xbe_bytes(target)
    patched, removal = tt.seven_on_seven_patch.remove(before)
    if patched != before:
        _write_xbe_bytes(target, patched)
    return {"step": "seven_on_seven_removed", **removal}


IMAGE_SUFFIXES = (".iso", ".xiso", ".img")


def image_target_path(chosen: str) -> str:
    """A user-typed save name for a patched disc image, given the suffix xemu's file picker looks for.

    A Discord user built a disc, got "a file that wasn't a .iso", and could not load it: the save
    dialog accepted a bare name. Anything without a disc-image suffix gets ``.xiso.iso``."""

    text = chosen.strip()
    if not text:
        return text
    lowered = text.casefold()
    if any(lowered.endswith(suffix) for suffix in IMAGE_SUFFIXES):
        return text
    return text + ".xiso.iso"


def disc_identity(source: Path | str, *, pack0: bytes | None = None):
    """What kind of disc image ``source`` is, or None when it cannot be told."""

    module = _core_module("nfl2k5_disc_identity")
    if module is None:
        return None
    try:
        return module.identify(source, pack0=pack0)
    except Exception:  # noqa: BLE001 -- an identity is a courtesy, never a gate
        return None


def _identity_note(source: Path | str, *, pack0: bytes | None = None) -> str:
    identity = disc_identity(source, pack0=pack0)
    return f"This image is: {identity.line()}" if identity is not None else ""


def _with_identity(exc: ValueError, source: Path, is_image: bool) -> ValueError:
    """Name the disc in a refusal, when the disc is the reason.

    "pack-0 schedule template is foreign: ROST stored size is not retail" is
    true and useless: it is the same sentence for a repacked image, a disc that
    already carries somebody's roster mod, and a dump of another game.  Which
    one it is decides whether the user re-dumps, rebuilds, or starts over, so
    every refusal on a disc image says which -- unless the image's game files
    are retail, in which case the disc is not the reason and naming it only
    misleads (beta 63: "outer 5: ROST preamble ... Build & Share works" sent a
    tester to repack a dump that was never the problem).
    """

    text = str(exc)
    if not is_image or "This image is:" in text:
        return exc
    identity = disc_identity(source)
    if identity is None or identity.can_build:
        return exc
    note = f"This image is: {identity.line()}"
    joiner = " " if text.rstrip().endswith((".", "!", "?", ":")) else ". "
    return ValueError(f"{text.rstrip()}{joiner}{note}")


def _music_library_document(path):
    return _core_module("nfl2k5_music_banks")._load(path)


def _prepare_music_project(source, project, directory, progress, *, library_result=None):
    from .nfl2k5_source_cache import Nfl2k5SourceCache
    from .nfl2k5_audio_catalog import Nfl2k5AudioCatalog, Nfl2k5AudioService
    from .nfl2k5_audio_origin_preparation import Nfl2k5AudioOriginPreparation
    from mod_editor.studio.session import StudioSession
    from mod_editor.studio.music_service import MusicService
    cache = Nfl2k5SourceCache(directory / "cache").index(source, progress)
    audio = Nfl2k5AudioService(cache, Nfl2k5AudioCatalog(cache))
    preparation = Nfl2k5AudioOriginPreparation()
    if not preparation.is_ready(cache):
        preparation.prepare(cache, progress)
    audio.load_private_origin_inventories()
    session = StudioSession(cache, object(), root=directory / "sessions")
    session.attach_audio_service(audio)
    service = MusicService(session)
    try:
        service.load_project(project, progress=progress)
        if service.library_recipe_path() is not None:
            if library_result is None:
                raise ValueError("This Music project includes added songs; use the complete music build path.")
            library_result.append(service.library_recipe_path())
        return service.encoded_edits(progress=progress)
    finally:
        service.invalidate()


PLAYBOOK_OPTION_LABELS = {
    "coach_ai": "Automatic 2026 CPU coach profiles (experimental)",
    "playbook_pair": "Separate offensive and defensive playbooks (experimental)",
    "read_option_runtime": "Read option mesh controls (experimental)",
    "qb_spy": "QB spy for zone, man and rush (experimental)",
}


#: Packaged files a build step reads, by the plan field that turns the step on: (field, what reads it, paths relative to
#: the Studio folder). The build's first checks (validate_plan, so the Build page too) refuse a plan whose step would
#: find one missing, before anything is written (coordinator 12/10: the Setup shipped without jax.png and every SOFTDRINK
#: build died 20-30 minutes in). The release allowlist check reads this table as well. Add a row next to any step that
#: reads a packaged file.
PACKAGED_STEP_ASSETS = (
    # season_cap and calendar_engine turn season_2026 on inside _build, after validate_plan (Gemini review 12/10)
    (("season_2026", "season_cap", "calendar_engine"), "the 2026 season's Jaguars 2013+ logo step (nfl2k5_jaguars_logo_2026)",
     ("data/nfl2k5_scorebug_assets/logos/jax.png",)),
)
#: The manifest lines a build can read: only these are checked (the release allowlist also ships tests, docs and reports,
#: whose absence must never refuse a build).
RUNTIME_PREFIXES = ("data/", "reports/assets/", "mod_editor/", "tools/")


#: The installed app's list of shipped files (packaging writes it from release-allowlist.txt): one relative POSIX path
#: per line, "#" comments and blank lines ignored. Absent in a git checkout, where only the declared rows apply.
INSTALL_MANIFEST = "install-manifest.txt"
_MANIFEST_CACHE: dict = {}


def _missing_installed_files(*, fresh: bool = False) -> list[str]:
    """Every file the install manifest lists that this installation lacks (existence only, no hashing), or []."""
    import time as _time
    manifest = ROOT / INSTALL_MANIFEST
    try:
        stamp = manifest.stat()
    except OSError:
        return []
    key = (str(manifest), stamp.st_mtime_ns, stamp.st_size)
    cached = _MANIFEST_CACHE.get("value")
    if not fresh and cached is not None and cached[0] == key and _time.monotonic() - cached[1] < 30:
        return list(cached[2])
    missing = []
    try:
        text = manifest.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []          # an unreadable manifest is no evidence of a missing file; the declared rows still apply
    for line in text.splitlines():
        relative = line.strip()
        if not relative or relative.startswith("#") or not relative.startswith(RUNTIME_PREFIXES):
            continue
        path = ROOT / relative
        try:
            present = path.is_file() and os.access(path, os.R_OK)
        except OSError:
            present = False
        if not present:
            missing.append(relative)
    _MANIFEST_CACHE["value"] = (key, _time.monotonic(), tuple(missing))
    return missing


def missing_packaged_asset(plan: BuildPlan, *, fresh: bool = False) -> str:
    """One plain sentence naming the first packaged file this installation lacks, or "": any file the install manifest
    lists (when the app carries one), else a file a declared step of this plan reads (PACKAGED_STEP_ASSETS)."""
    missing = _missing_installed_files(fresh=fresh)
    if missing:
        relative = missing[0]
        what = next((what for _field, what, paths in PACKAGED_STEP_ASSETS if relative in paths), None)
        reader = f", which {what} reads" if what else ""
        more = f" ({len(missing) - 1} more files are missing too)" if len(missing) > 1 else ""
        return (f"This Studio installation is missing {relative}{reader}{more}. Reinstall the 2K5 Mod Studio (run its "
                "Setup again), then make the disc again. Nothing was written.")
    for fields, what, paths in PACKAGED_STEP_ASSETS:
        if not any(getattr(plan, name, False) for name in fields):
            continue
        for relative in paths:
            path = ROOT / relative
            try:
                readable = path.is_file() and os.access(path, os.R_OK)
            except OSError:
                readable = False
            if not readable:
                return (f"This Studio installation is missing {relative}, which {what} reads. Reinstall the 2K5 Mod "
                        "Studio (run its Setup again), then make the disc again. Nothing was written.")
    return ""


# b81 L2: the number kerning owner rewrites the number binder (0x8E8D0, 0x8E910) and the practice-field team logo owner
# the field logo binder (0x9C5DE) that the Hi-res numbers / field logos families pin as their consumers.
HIRES_NUMBERS_KERNING = ("Jersey number kerning changes the number drawing code that the Hi-res numbers family pins; "
                         "turn one of the two options off")
HIRES_FIELD_LOGOS_TEAM_LOGO = ("The practicing team's logo at midfield changes the field logo table that the Hi-res "
                               "field logos family pins; turn one of the two options off")
# b81 L4: the 2026 season repaints the playoff logos inside every home stadium's field scene (nfl2k5_playoff_field_art),
# the same scenes the Hi-res stock fields family rewrites with almost no spare room.
HIRES_STOCK_FIELDS_SEASON = ("The 2026 Franchise season repaints the playoff logos in the stadium field scenes that the "
                             "Hi-res stock midfield logos family replaces; turn one of the two options off")
# b81 L5: two more writers of the same field scenes after the Hi-res step, and the player name label in the scorebug
HIRES_STOCK_FIELDS_CLASSIC = ("Classic teams paint the Seamen's field into the stadium field scenes that the Hi-res stock "
                              "midfield logos family replaces; turn one of the two options off")
HIRES_STOCK_FIELDS_SURFACES = ("Modern playing surfaces repaint the stadium field scenes that the Hi-res stock midfield "
                               "logos family replaces; turn one of the two options off")
HIRES_SCOREBUG_NAME_LABEL = ("The scorebug player name label draws into the scorebug scene that the Hi-res scorebug "
                             "replaces; turn one of the two options off")
# b81 L3: options whose step runs after the Hi-res step and edits outers through historic_styles.rewrite_archive, whose
# plan requires every edited outer to lie inside one pack (season_2026: alternate fields, captain patches, 2026 player
# faces; classic_teams; espn25_more_moments: the moment kits). With one of them the Hi-res step lays the archive out
# pack by pack (no outer changes packs, as in a build without the pack); otherwise it keeps its sliding layout.
# Steps that only append files (classic crowd, rookie faces, stock books, historic rosters) have no such rule.
HIRES_PER_PACK_FOLLOWERS = ("season_2026", "classic_teams", "espn25_more_moments")
# b82 (coordinator ruling 12/11, HANDOFF_B82 section 12): Majestic 13's own light rig (nfl2k5_majestic13_rig) is a late
# allocator owner appended to the scale-out sections, and it never turns the allocator on by itself. A plan whose
# executable has no scale-out would build the venue lit by the old open-roof light, so such a plan is refused here
# (the Build page, Check my project and recipes, through validate_plan), in _build's first checks and, if an executable
# still reaches the venue step without it, by the step itself: the same sentence each time. Forcing the allocator
# instead was ruled out (it adds up to 212,992 resident bytes, and at 128 MB with the 2026 season or modern injured
# reserve the build then installs SportsCenter news too, mod_build._apply_sportscenter_news).
MAJESTIC13_NEEDS_SCALEOUT = (
    "Majestic 13 needs the extended executable space (the scale-out allocator) for its own light tables, and this plan "
    "does not turn it on, so the stadium would get the old open-roof light. Start from a preset (Basic, Advanced and "
    "Experimental all build that space: up to 212,992 bytes more resident, and with the 2026 season at 128 MB it also "
    "turns on SportsCenter news), or turn Majestic 13 off.")
# Plan fields known to give the executable the scale-out: the first executable pass's scale-out set
# (nfl2k5_throw_tuning._xbe_space_adapter; the same list as nfl2k5_memory_budget.SCALEOUT_FIELDS without its two
# roster-document spills, which this check does not read; test_b82_majestic13_requirement keeps the two lists equal),
# then two options whose own step applies the allocator with the scale-out on a still-retail executable
# (nfl2k5_contract_college_guard, nfl2k5_intro_autoskip; measured alone on retail 12/12; the Basic preset has both).
# Kept here, not imported: validate_plan works without the memory model (nfl2k5_console_memory's rule).
MAJESTIC13_SCALEOUT_FIELDS = (
    "camera", "franchise_autosave", "weekly_prep", "weekly_prep_cpu", "weekly_prep_remember", "coach_ai", "playbook_pair",
    "deep_zone_facing", "deep_zone_bail", "momentum_collisions", "accelerated_clock", "coin_defer", "decided_clock",
    "cpu_scrambles", "sim_rb_injuries", "sim_realism", "coach_carousel", "standings_records", "history_screen",
    "franchise_history", "speed_threshold", "cpu_clock2", "cpu_runner_vision", "catch_snap_limit", "scramble_blocking",
    "audible_legend", "team_ratings", "modern_injured_reserve", "backfield_cards",
    "contract_college_guard", "intro_autoskip")


def _majestic13_without_scaleout(plan) -> bool:
    """True when Majestic 13 is ticked and nothing in the plan is known to give the executable the scale-out its light
    rig is appended to (MAJESTIC13_SCALEOUT_FIELDS, read the way the memory model reads them, and the ownership guard
    at 128 MB: the first pass's ownership_guard). Sufficient, not exhaustive: a plan whose only scale-out comes from
    another owner is refused too (HANDOFF_B82 section 13), and the venue step refuses with the same sentence whatever
    this says. Cheap: no game file is read."""
    if getattr(plan, "majestic13", False) is not True:
        return False
    if getattr(plan, "console_memory", 128) == 128 and getattr(plan, "injured_reserve_guard", False):
        return False
    for name in MAJESTIC13_SCALEOUT_FIELDS:
        value = getattr(plan, name, None)
        if name == "cpu_scrambles":
            on = value == "modern"
        elif name == "momentum_collisions":
            on = bool(value) and bool(getattr(plan, "momentum_collision_level", 0))
        else:
            on = bool(value) and value != "retail"
        if on:
            return False
    return True


def _hires_per_pack(plan) -> bool:
    return bool(getattr(plan, "hires_pack", False) is True
                and any(getattr(plan, name, False) is True for name in HIRES_PER_PACK_FOLLOWERS))


def _hires_later_full_copy(plan) -> bool:
    """b81 L4: a step after the Hi-res step that writes a whole second copy of the image (archive.transactional_copy):
    roster arena growth, the Crib cut, the intro trim, the custom intro."""
    return bool(plan.reserves_16 or plan.created_teams_extra or plan.crib_reclaim or plan.trim_intro_videos
                or plan.custom_intro or _roster_capacity_records(plan))


def _hires_build_image(hires, plan, target, destination, progress):
    """The Hi-res step's writer call: the per-pack keyword only with a later single-pack step (b81 L3)."""
    per_pack = _hires_per_pack(plan)
    rec = hires.build_image(target, destination, plan.hires_folder,
                            scale=plan.hires_scale, target=plan.hires_target, families=plan.hires_families, progress=progress,
                            **({"per_pack": True} if per_pack else {}))
    return rec, ("per_pack" if per_pack else "slide")


def _option_rule_problems(plan: BuildPlan) -> list[str]:
    """The option-compatibility refusals of ``_build``'s first checks that depend only on the plan (and, for two, on
    whether the source is a disc image), with the same sentences, so the Build page can block on them before "Make my
    disc?" (reviewer 1, 12/10: the page showed no blocker, then the engine refused). ``_build`` keeps its own checks; for
    every plan these rules refuse, ``_build`` refused with the same sentence. Cheap: no game file is read."""

    out: list[str] = []
    families = plan.hires_families if isinstance(plan.hires_families, (tuple, list)) else ()
    hires_scorebug = bool(plan.hires_pack) and "scorebug" in families
    if plan.abilities_charge_stars_only and (plan.abilities_lock_right_stick or plan.abilities_lock_special_moves):
        out.append("Charge-ups: stars only replaces the charge policy of the two move locks: turn both locks off")
    if plan.abilities_off_week is not None and not plan.abilities:
        out.append("abilities_off_week needs abilities")
    if plan.position_pools_keep_olb:
        out.append("The EDGE-only pools build requires reclassified rosters; rebuild an old compatibility "
                   "project with Keep Outside Linebackers off")
    if plan.modern_helmets and plan.guardian_cap:
        out.append("Modern helmets add details to helmet C; turn the Guardian helmet C trial off (the Guardian "
                   "overlay works with Modern helmets).")
    if plan.espn_marks_2026 and hires_scorebug:
        out.append("ESPN presentation marks (2026) and the Hi-res scorebug family cannot be combined: both "
                   "rewrite shield_espn, and the Hi-res scorebug re-lays GAMEDATA, which moves the marks off "
                   "their retail positions. Select one.")
    if plan.indicator_names_style == "scorebug" and not plan.indicator_names_folder:
        out.append("The scorebug player name label needs its indicator atlas folder.")
    if plan.module_loader and not (plan.my_career and plan.my_career_home and not plan.music_library):
        out.append("On-demand Career Home needs MyCareer with Career Home (and no jukebox music library).")
    if plan.gadget_play and plan.console_memory != 128:
        out.append("The gadget player on gadget plays needs the 128 MB standard edition.")
    if plan.hair_styles and plan.guardian_overlay:
        out.append("Hair styles and the Guardian cap overlay cannot be combined yet: both grow the player models "
                   "and the overlay pins their retail positions. Turn one of them off.")
    if plan.kick_meter_2026 and hires_scorebug:
        out.append("Kick meter (2026 ESPN style) and the Hi-res scorebug family cannot be combined: the Hi-res "
                   "scorebug re-lays GAMEDATA, which moves the kick meter scenes off their retail positions. "
                   "Select one.")
    if plan.historic_rosters_2026 and not plan.historic_teams_quick_game:
        out.append("Historic season rosters require historic local Team Select")
    if plan.espn25_rosters and str(plan.espn25_plan or "").strip():
        out.append("Choose Historic moment rosters or a saved ESPN Anniversary plan, not both")
    if plan.historic_stock_books and plan.playbook_pair:
        out.append("Stock historical books cannot be combined with separate offensive and defensive book selections")
    if plan.espn25_era_rules and not (plan.espn25_more_moments and plan.dynamic_kickoff and plan.defensive_try
                                      and plan.overtime):
        out.append("Era rules require the expanded Anniversary collection, dynamic kickoff, defensive tries and modern "
                   "overtime as the base")
    if plan.espn25_named_previews and not plan.espn25_more_moments:
        out.append("Named Anniversary previews require the expanded Anniversary collection")
    if plan.espn25_more_moments and str(plan.espn25_plan or "").strip():
        out.append("Choose the expanded Anniversary collection or a saved ESPN Anniversary plan, not both")
    if plan.flatter_deep_ball and (plan.arc or plan.realistic_flight or plan.arc_by_distance):
        out.append("Flatter flight must be selected on its own; choose one flight option")
    if str(plan.scorebug_folder or "").strip() and not plan.scorebug:
        out.append("A scorebar artwork folder needs the ESPN scorebar option")
    if plan.team_sleeves and plan.hires_pack and "jerseys" in families:
        out.append("Team-coloured sleeves change the player texture binding table that the Hi-res "
                   "jerseys family pins; turn one of the two options off")
    # b81 L2: like the sleeves, these two owners rewrite code inside a Hi-res family's pinned consumer window, so the
    # pack's late check on the composed executable refused them after the whole build (the reader does not accept them)
    if plan.number_kerning and plan.hires_pack and "numbers" in families:
        out.append(HIRES_NUMBERS_KERNING)
    if (plan.modern_practice_field_team_logo and plan.modern_practice_field and plan.hires_pack
            and "field_logos" in families):
        out.append(HIRES_FIELD_LOGOS_TEAM_LOGO)
    if plan.season_2026 is True and plan.hires_pack and "stock_fields" in families:
        out.append(HIRES_STOCK_FIELDS_SEASON)
    if plan.classic_teams is True and plan.historic_teams_quick_game is True and plan.hires_pack and "stock_fields" in families:
        out.append(HIRES_STOCK_FIELDS_CLASSIC)
    if plan.modern_surfaces is True and plan.hires_pack and "stock_fields" in families:
        out.append(HIRES_STOCK_FIELDS_SURFACES)
    if plan.hires_pack and not families:
        out.append("Select at least one Hi-res family")
    # reached by full builds only (the in-place helmet sides edit adds set E beside an installed growth)
    if (type(plan) is BuildPlan and plan.helmet_side_numbers and not plan.hair_styles
            and not _only_helmet_sides_changes(plan)):
        out.append("Helmet side numbers need Hair styles: number set E is part of its player-model growth.")
    if type(plan) is BuildPlan and plan.alien_prospect and not plan.rookie_faces:     # full builds (b778-ee1)
        out.append("The alien prospect needs Rookie faces (his draft headshot joins its portrait record). Turn on "
                   "Rookie faces or turn off the alien prospect.")
    if _majestic13_without_scaleout(plan):                # b82 (coordinator ruling 12/11)
        out.append(MAJESTIC13_NEEDS_SCALEOUT)
    return out


def validate_plan(plan: BuildPlan, *, fresh_install_check: bool = False) -> list[str]:
    """Report incompatible choices before reading game inputs or copying a disc. The engine's own first check passes
    ``fresh_install_check=True`` (the install manifest is re-read; the page may use a 30 s old reading)."""
    from .nfl2k5_build_settings import validate_sim_breakaway_stop, validate_sim_qb_injuries
    if type(plan.keep_washington_redskins) is not bool:
        raise ValueError("keep_washington_redskins must be boolean")
    try:
        validate_sim_qb_injuries(plan.sim_qb_injuries, plan.sim_qb_injury_rate)
        validate_sim_breakaway_stop(plan.sim_breakaway_stop)
    except ValueError as exc:
        return [str(exc)]
    if plan.sim_qb_injuries in ("realistic", "custom"):
        if plan.console_memory != 128 or not plan.k128_memory or not plan.sim_realism:
            return ["Simulated quarterback injuries require the 128 MB target, 128 MB memory (K128) and Simulated season realism."]
    from .nfl2k5_build_settings import qb_room_needs_met, validate_cpu_trades, validate_qb_room
    try:
        validate_qb_room(plan.qb_room)
        validate_cpu_trades(plan.cpu_trades)  # b81 trades-all: never refused for its needs (left out with a note)
    except ValueError as exc:
        return [str(exc)]
    if (plan.qb_room == "realistic" and _piece3_bits() and not isinstance(plan, (_InstalledSimQbEdit, _ReleasedV09Update))
            and not qb_room_needs_met(lambda name: getattr(plan, name))):
        # b81 qb34: only a named Realistic is refused; a followed one is left out with a note. The in-place edits
        # check the executable instead (nfl2k5_qb_room.requirements).
        return [_QB_ROOM_NEEDS]
    if _qb_injuries_above_zero(plan) and not isinstance(plan, (_InstalledSimQbEdit, _ReleasedV09Update)):
        unmet = [(field, label) for field, label in _QB_FLOOR_NEEDS if not getattr(plan, field)]
        offered = availability() if unmet else {}     # availability() takes ~0.5 s: only when a need is not ticked
        missing = [label for field, label in unmet if not offered.get(field)]
        if missing or _core_module("nfl2k5_qb_room") is None:
            return [f"Simulated quarterback injuries above 0 percent need {_join_words(missing or ['the quarterback room rules'])} "
                    f"{_QB_FLOOR_WHY}, and this Studio installation cannot add it. Choose Retail or Custom 0 percent."]
    if plan.stock_age_policy not in ("preserve_age", "keep_birthdates"):
        return ["Choose a supported stock roster age policy."]
    if type(plan.official_marks_pack) is not str:
        return ["official_marks_pack must be a folder path (text)"]
    if plan.historic_rosters_2026:
        from . import nfl2k5_historic_rosters
        try:
            nfl2k5_historic_rosters.require_build_ready()
        except nfl2k5_historic_rosters.HistoricRostersError as exc:
            return [str(exc)]
    # b76-f2: the Crib movie cut composes with Trim intro videos and with the Custom
    # intro video: a shrink larger than the movie archive's final pack spills into
    # the packs before it (nfl2k5_music_archive.pack_sizes).
    if plan.custom_intro and plan.trim_intro_videos:
        return ["Choose Custom intro video or Trim intro videos. The trim skips every startup movie, "
                "so the custom intro would never play."]
    # b76-u3: both rewrite the jersey colour rule at 0x6160F (when the Cowboys wear white).
    if plan.team_names_2026 and plan.uniform_choice:
        return ["Choose 2026 team names or Uniform choice. Both rewrite the game's jersey colour rule "
                "(when the Cowboys wear white), so one would undo the other."]
    # b76-pf P1: the eighth field swap pair only reaches the practice facility's field (its midfield named teamlogo).
    if plan.modern_practice_field_team_logo is True and plan.modern_practice_field is not True:
        return ["The practicing team's logo at midfield needs the Modern practice facility: turn it on too."]
    # b780 b-clock: the overtime window extends the modern clock rules, so it needs them.
    if plan.cpu_clock2_overtime is True and plan.cpu_clock2 is not True:
        return ["Modern CPU clock management in overtime needs Modern CPU clock management: turn it on too."]
    # b780 cv2-runner: CPU ball carrier vision's wider sideline limit is the CPU ball carriers owner's taper.
    if plan.cpu_runner_vision is True and plan.cpu_ball_carriers is not True:
        return ["CPU ball carrier vision needs \"CPU ball carriers stay in bounds\": turn that on too, or turn "
                "CPU ball carrier vision off."]
    missing = missing_packaged_asset(plan, fresh=fresh_install_check)
    if missing:
        return [missing]
    if not isinstance(plan, _ReleasedV09Update):     # the v0.9 update never reached these checks in _build
        problems = _option_rule_problems(plan)
        if problems:
            return problems[:1]
    # b780-m64b: the console memory target. 128 (every older plan) checks nothing more; 64 refuses what needs 128 MB or
    # the real Xbox kernel, roster edits that grow the roster file, and a selection the memory model says will not fit.
    memory = getattr(plan, "console_memory", 128)
    if plan.edition_save_notes is True and memory == 128:
        # reviewer 1 (12/10): the box went into a 128 MB plan and the disc got the 64 MB Delete/Damaged wording
        return ["\"64 MB: warn before deleting a 128 MB save\" is for the 64 MB edition: turn it off, or set Console "
                "memory to 64 MB."]
    if memory != 128:
        from . import nfl2k5_console_memory as console_memory
        try:
            console_memory.normalize(memory)
        except ValueError as exc:
            return [str(exc)]
        return console_memory.problems(plan, records=_requested_capacity_records(plan))
    return []


def require_build_source(source: Path | str) -> Path:
    """Name a vanished build source in words, before any build work starts.

    A beta 72.1 tester built a disc, renamed the copy, and built again. The
    Build page hands each finished copy to the next build, so the plan still
    named the old name, and the first read of it raised the platform's own
    file-not-found from inside the copy step: "[WinError 2] The system cannot
    find the file specified: ...(modded).xiso.iso", a path he had not chosen in
    that build and an error this module never turned into a sentence (the
    refusal wrapper below catches ValueError, not OSError).

    Nothing about the new output was wrong, so the refusal says which file is
    gone and stops before the temporary directory, the preflights, the project
    compile and any write. The earlier copy is never required or written to; a
    build to a fresh target reads only the source named here.
    """

    source = platform_compat.io_path(source)
    try:
        found = source.is_file()
    except OSError:  # an unreadable parent, a dead network share
        found = False
    if found:
        return source
    if source.is_dir():
        raise ValueError(f"The file to build from is a folder, not a game file: {source}")
    raise ValueError(
        f"The file to build from is no longer on this computer: {source}. "
        "It was renamed, moved or deleted after it was chosen."
    )


#: The prefix of the private folder ``build`` makes beside the chosen output.
STAGE_PREFIX = ".studio-build-"
#: Working room a disc-image build needs beyond the copy itself (b778-bd2).
STAGE_SPACE_MARGIN = 512 * 1024 * 1024
#: b81 L2: the Hi-res step writes a second full copy beside the staged one (nfl2k5_hires_pack.build_image asks
#: archive.transactional_copy for the image size plus 64 MiB on the same folder) before it replaces the first.
HIRES_SPACE_MARGIN = 64 * 1024 * 1024


def output_space_problem(source: Path | str, target: Path | str, *, hires_pack: bool = False,
                         hires_per_pack: bool = False, later_full_copy: bool = False) -> str:
    """Why this disc copy cannot be written safely, in one actionable sentence, or "".

    The build stages a complete copy in the output folder before publishing it. A full drive
    therefore fails after the copy has already run for a long time, and Windows reports only
    the platform's raw "not enough space" sentence. Checking the same figure the build needs
    first turns that into an instruction before any work starts (b778-bd2, tinpanalley's
    build that ran over an hour and failed). Only disc images are measured: an executable
    copy is tiny.
    """

    if not tt.is_disc_image(source):
        return ""
    try:
        source_size = Path(source).stat().st_size
    except OSError:
        return ""  # require_build_source names a vanished source in its own words
    folder = platform_compat.io_path(target).parent
    required = source_size + STAGE_SPACE_MARGIN
    try:
        free = platform_compat.available_bytes(folder)
    except OSError as exc:
        return (f"The output folder cannot be checked for free space: {folder} ({exc}). "
                "Choose another folder, then make the disc again. Nothing was written.")
    if hires_pack:
        required += source_size + HIRES_SPACE_MARGIN
        if hires_per_pack:
            # b81 L3: the per-pack layout rewrites each grown pack at the end of the second copy (its old extent is
            # dead space until compaction); the packs are files of the source, so at most one more source size
            required += source_size
            if later_full_copy:
                # b81 L4: a later step that copies the whole (still uncompacted) image once more
                required += source_size
    if free >= required:
        return ""
    shortfall = required - free
    if hires_pack and hires_per_pack:
        return (f"The output folder does not have enough free space for the build: {folder} has "
                f"{free / 1024**3:.2f} GiB free; writing the disc copy and the Hi-res pack's second copy with its moved "
                f"archive packs needs at least {required / 1024**3:.2f} GiB (the {source_size / 1024**3:.2f} GiB source "
                f"{'four' if later_full_copy else 'three'} times plus {STAGE_SPACE_MARGIN // 1024**2} MiB of working room and "
                f"{HIRES_SPACE_MARGIN // 1024**2} MiB for the Hi-res pack). Free another {shortfall / 1024**3:.2f} GiB "
                f"or choose another folder. Nothing was written.")
    if hires_pack:
        return (f"The output folder does not have enough free space for the build: {folder} has "
                f"{free / 1024**3:.2f} GiB free; writing the disc copy and the Hi-res pack's second copy needs at "
                f"least {required / 1024**3:.2f} GiB (the {source_size / 1024**3:.2f} GiB source twice plus "
                f"{STAGE_SPACE_MARGIN // 1024**2} MiB of working room and {HIRES_SPACE_MARGIN // 1024**2} MiB for the "
                f"Hi-res pack). Free another {shortfall / 1024**3:.2f} GiB or choose another folder. Nothing was written.")
    return (f"The output folder does not have enough free space for the build: {folder} has "
            f"{free / 1024**3:.2f} GiB free; writing the disc copy needs at least "
            f"{required / 1024**3:.2f} GiB (the {source_size / 1024**3:.2f} GiB source plus "
            f"{STAGE_SPACE_MARGIN // 1024**2} MiB of working room). Free another "
            f"{shortfall / 1024**3:.2f} GiB or choose another folder. Nothing was written.")


def local_output_problem(target: Path | str) -> str:
    """Why writing beside ``target`` is unsafe on this computer, or "".

    OneDrive uploads and scans every byte written to a synced folder. A 6 GB disc copy
    there can crawl for over an hour and then fail when the sync client holds one of the
    build's files, so the Build tab and the core build both refuse it up front with the
    folder and a plain replacement (b778-bd2; the texture-project builder has refused the
    same folder since beta 74).
    """

    if not platform_compat.IS_WINDOWS:
        return ""
    from .nfl2k5_build_service import _cloud_synced_root
    folder = platform_compat.io_path(target).parent
    found = _cloud_synced_root(folder)
    if found is None:
        return ""
    root, how = found
    return (f"The disc copy would be written inside OneDrive ({how}, {root}): {folder}. "
            "OneDrive uploads and scans the whole 6 GB disc while it is written, which can make a "
            "build crawl or fail. Choose a plain folder such as C:\\2K5 (Choose…), then make the disc "
            "again. Nothing was written.")


def _private_stage_role(path: Path) -> str | None:
    """What a file inside the Studio's own build folder is for, or None.

    ``.studio-build-aqijzioj`` is a random name that exists only while a build
    runs, so printing it tells the user nothing and reads like a folder they
    were supposed to know about ("a directory I never set", Smuzz 2026-09-21).
    The role is the part that means something.
    """

    for parent in path.parents:
        if parent.name.startswith(STAGE_PREFIX):
            if path.parent.name == "project":
                return "the project build's private copy of the disc"
            return "the build's private copy of the disc"
    return None


def require_step_source(source: Path | str, step: str) -> Path:
    """Name the step and the file's role when a step's input disc is gone.

    Steps that read the source after the copy pass must say which step wanted
    the file and what the file was, not hand the platform's own sentence about
    a temporary path to the user.
    """

    source = Path(source)
    try:
        if source.is_file():
            return source
    except OSError:  # an unreadable parent, a dead network share
        pass
    role = _private_stage_role(source)
    if role is None:
        raise ValueError(f"{step} could not read the file to build from: {source} is no longer on this "
                         "computer. Nothing was written to your chosen output.")
    raise ValueError(f"{step} could not read {role}: it is no longer there. "
                     "Nothing was written to your chosen output.")


def _private_stage_refusal(exc: OSError, stage: Path | None, step: str) -> ValueError | None:
    """Words for a build that lost one of its own private files, or None.

    Only files inside this build's own ``.studio-build-*`` folder are reworded.
    A refusal about the user's own file, the output folder or the disk keeps
    the platform's sentence, which is the useful one there.
    """

    if stage is None:
        return None
    try:
        roots = {stage, stage.resolve()}
    except OSError:  # pragma: no cover - the folder is already gone
        roots = {stage}
    named = [Path(str(name)) for name in (getattr(exc, "filename", None), getattr(exc, "filename2", None)) if name]
    for path in named:
        role = _private_stage_role(path)
        try:
            inside = any(path.is_relative_to(root) for root in roots)
        except (OSError, ValueError):  # pragma: no cover - a malformed name
            inside = False
        if role is None or not inside:
            continue
        what = step if step and step != "preflight" else "The build"
        reason = exc.strerror or str(exc)
        return ValueError(f"{what}: {role} could not be read ({reason}). This is a fault inside the "
                          "Studio's own build folder, not in the files you chose. Nothing was published.")
    return None


def build(plan: BuildPlan, progress: ProgressSink | None = None, *, _project_builder=None,
          require_change: bool = False) -> dict[str, Any]:
    """Apply the plan to a copy; archive rebuilds publish only a complete result.

    ``require_change`` is the Build & Share contract (b778-bd2): a disc whose selected
    changes are all already installed, or were all skipped, must not be published as a
    successful "retail copy". The page raises a clear refusal instead, so Play latest
    can never start the unchanged source by accident. Other callers keep the historical
    verified-copy behaviour.

    b791-h3: the build runs inside ``build_steps.track``. An error that stops it reads "During <step> (<resource>):
    <message>" (``.step``, ``.resource``, ``.original``; same exception family as before), and a visual step that
    fails is left out with its bytes restored and a note (``receipt["left_out"]``) instead of stopping the build.
    """
    with build_steps.track(progress) as session:
        return _build_and_publish(plan, session.progress, _project_builder=_project_builder,
                                  require_change=require_change)


def _build_and_publish(plan: BuildPlan, progress: ProgressSink | None = None, *, _project_builder=None,
                       require_change: bool = False) -> dict[str, Any]:
    """The body of :func:`build` (one tracked build): checks, the private copy, ``_build``, the hash and the publish."""
    from .build_io import StageProgress
    progress = StageProgress(progress)
    build_steps.fact("plan", plan)
    build_steps.fact("source", str(plan.source))
    build_steps.fact("target", str(plan.target))
    stage: Path | None = None
    try:
        if isinstance(plan, _ReleasedV09Update) and _project_builder is not None:
            raise ValueError("Use your retail disc to include project changes with these v0.9 updates.")
        blockers = validate_plan(plan, fresh_install_check=True)
        if blockers:
            raise ValueError("\n".join(blockers))
        platform_compat.validate_output_path(plan.target)
        require_build_source(plan.source)
        source, target = (platform_compat.io_path(platform_compat.absolute_path(p)) for p in (plan.source, plan.target))
        if platform_compat.paths_alias(source, target):
            raise ValueError("target must not be the source")
        # b778-bd2: refuse a folder the long build cannot finish in, before it starts.
        problem = local_output_problem(target)
        if problem:
            raise ValueError(problem)
        problem = output_space_problem(source, target, hires_pack=plan.hires_pack is True,
                                       hires_per_pack=_hires_per_pack(plan),
                                       later_full_copy=_hires_per_pack(plan) and _hires_later_full_copy(plan))
        if problem:
            raise ValueError(problem)
        plan, coach_ai_skip = _coach_ai_decision(plan, progress)
        if require_change and _project_builder is None and coach_ai_skip and coach_ai_skip["status"] == "skipped":
            empty = BuildPlan(plan.source, plan.target, overwrite=plan.overwrite, name=plan.name, author=plan.author,
                              notes=plan.notes, console_memory=plan.console_memory, stock_age_policy=plan.stock_age_policy)
            if plan == empty:
                raise ValueError("Nothing was written: the only selected change was left out. " + coach_ai_skip["user_notes"][0])
        preflight_board_source(plan, progress)
        r62 = _validated_r62_plan_options(plan)
        from .image_use import check_image_destination, receipt_states, publish_image_with_receipts, recover_image_publication
        from .xdvdfs_compact import STUDIO_RECEIPTS
        recover_image_publication(target, STUDIO_RECEIPTS)
        previous_target = check_image_destination(target, overwrite=plan.overwrite)
        previous_receipts = receipt_states(target, STUDIO_RECEIPTS)
        if previous_target is None and not plan.overwrite and any(previous_receipts.values()):
            raise ValueError("The destination already has Studio receipts. Choose a new output filename.")
        with tempfile.TemporaryDirectory(prefix=STAGE_PREFIX, dir=target.parent) as folder:
            directory = Path(folder)
            stage = directory
            edits = None
            project_result = None
            effective_source = source
            if _project_builder is not None or plan.music_project:
                preflight_plan(plan, progress)
            if _project_builder is not None:
                # All plan refusals run before materializing project textures or
                # creating the first disc copy. Revalidate against the staged
                # resources below before consuming that private intermediate.
                project_directory = directory / "project"
                project_directory.mkdir()
                effective_source = project_directory / "source.iso"
                _step("project")
                project_result = _project_builder(effective_source)
                if getattr(project_result, "source_sha256", ""):
                    build_steps.fact("source_sha256", project_result.source_sha256)
                if effective_source.is_symlink() or effective_source.stat().st_nlink != 1:
                    raise ValueError("Project builder did not produce a private image")
                from . import nfl2k5_modern_color as colour
                original_colour_receipt = colour.read_image_receipt(source)
                if original_colour_receipt is not None:
                    colour._save_image_receipt(effective_source, original_colour_receipt)
            if plan.music_project:
                if not tt.is_disc_image(source):
                    raise ValueError("Music replacements need a disc image")
                project_library = []
                _step("music_project_prepare")
                edits = _prepare_music_project(effective_source, plan.music_project, directory,
                    progress or (lambda *_: None), library_result=project_library)
                if project_library:
                    if plan.music_library:
                        raise ValueError("Choose the Music project or the separate music library, then build again.")
                    plan = replace(plan, music_library=project_library[0])
            receipt = _build(replace(plan, source=str(effective_source), target=str(directory / target.name), overwrite=False), progress,
                             music_edits=edits, r62_options=r62, _consume_source=project_result is not None,
                             _retail_source=source)
            if project_result is not None:
                receipt["steps"].insert(0, {"step": "shared_project", **asdict(project_result)})
                receipt["source"] = str(source)
            if coach_ai_skip is not None:
                receipt["steps"].append(coach_ai_skip)
                receipt["coach_ai_clubs" if coach_ai_skip.get("status") == "partial"
                        else "coach_ai_skipped"] = coach_ai_skip["user_notes"][0]
            if plan.music_shuffle or plan.music_library:
                _step("music_check")
                library = _core_module("nfl2k5_music_banks")
                expected = (plan.music_shuffle_selection or tt.music_playlist_patch.default_options()) if plan.music_shuffle else None
                checked = library.revalidate_playlist(directory / target.name, expected=expected)
                receipt["music_shuffle_validation"] = checked
                for step in receipt["steps"]:
                    preflight = step.get("music_shuffle_preflight")
                    if preflight is not None:
                        preflight.update(checked)
            _step("hash")
            progress("Hashing the verified disc", 0, 0)
            from .build_feedback import measure, compare, _digest
            # One read of the output. The source's hash comes from the pass
            # that copied it (the project builder's receipt, or this build's
            # own copy); beta 73 read the 6 GB source again here to get it.
            source_sha256 = (project_result.source_sha256
                             if project_result is not None and getattr(project_result, "source_sha256", "")
                             else receipt.get("source_sha256"))
            if source_sha256:
                receipt["outcome"] = compare(
                    {"sha256": source_sha256, "size": source.stat().st_size},
                    _digest(directory / target.name))
            else:
                receipt["outcome"] = measure(source, directory / target.name)
            compacted = receipt.get("disc_compaction", {})
            if require_change and receipt["outcome"]["status"] == "changed" and compacted.get("files"):
                from .xdvdfs_compact import game_files_changed
                if not game_files_changed(source, compacted["files"], progress):
                    receipt["outcome"].update(status="unchanged", message="Only the disc layout changed. The game files are identical.")
            if require_change and receipt["outcome"].get("status") == "unchanged":
                # b778-bd2: the step writers ran but every selected change was already on
                # the source (or kept as it was). Publishing this would hand the user a
                # disc indistinguishable from what they started with; say why instead.
                left = build_steps.left_out_rows(receipt)
                if left:
                    # b791-h3: the selected changes were left out (named), not "already installed".
                    raise ValueError(
                        "Nothing was written: every selected change that would have changed this disc was left out ("
                        + "; ".join(row["user_notes"][0] for row in left) + "). Its game files are identical "
                        "to the source game files. Nothing was written to your chosen output.")
                raise ValueError(
                    "Nothing was written: every selected change is already installed on this disc or was "
                    "left as it is, so the finished game files would be identical to the source. Choose your "
                    "unmodified retail disc as the source, or select different changes, then make the disc "
                    "again. Nothing was written to your chosen output.")
            # The public digest describes the final compact image, including when
            # an earlier resource pass recorded its own intermediate digest.
            if "disc_compaction" in receipt:
                receipt["result"].update(image_size=receipt["outcome"]["output"]["size"],
                                        image_sha256=receipt["outcome"]["output"]["sha256"])
            if progress:
                progress(receipt["outcome"]["message"], 0, 0)
            _step("publish")
            progress("Publishing the verified disc", 0, 0)
            from . import nfl2k5_modern_color as colour
            staged = directory / target.name
            colour.read_image_receipt(staged)
            for module_name in ("nfl2k5_modern_venues_2026", "nfl2k5_modern_surfaces"):
                reader = _core_module(module_name)
                if reader is not None:
                    reader.read_receipt(staged)
            greens = _core_module("nfl2k5_broadcast_greens")
            if greens is not None and greens.receipt_path(staged).exists():
                json.loads(greens.receipt_path(staged).read_bytes())
            publish_image_with_receipts(staged, target, previous_target, previous_receipts)
            receipt["stage_seconds"] = progress.finish()
            receipt["target"] = str(target)
            receipt["result"]["path"] = str(target)
            return receipt
    except ValueError as exc:
        source = Path(plan.source)
        raise _with_identity(exc, source, tt.is_disc_image(source)) from exc
    except OSError as exc:
        # The user never chose anything inside the private build folder, so the
        # platform's own sentence about a file in it is unreadable as a report
        # and unusable as an instruction. Everything else keeps its own words.
        worded = _private_stage_refusal(exc, stage, progress.stage)
        if worded is None:
            raise
        raise worded from exc


def preflight_plan(plan: BuildPlan, progress: ProgressSink | None = None):
    """Run configuration and source preflights without creating a disc output (beta 66, job B)."""
    plan, coach_ai_skip = _coach_ai_decision(plan, progress)
    receipt = _build(plan, progress, _preflight_only=True)
    if coach_ai_skip is not None and isinstance(receipt, dict):
        receipt.setdefault("steps", []).append(coach_ai_skip)
        receipt["coach_ai_clubs" if coach_ai_skip.get("status") == "partial"
                else "coach_ai_skipped"] = coach_ai_skip["user_notes"][0]
    return receipt


def _coach_ai_decision(plan, progress=None):
    """b77 co3 / b780 c2-staff: decide, before any write, which clubs of the rosters this build ends with get a 2026
    CPU coach profile.

    A profile needs a 2026 head coach (his name and picture; ``nfl2k5_coach_ai.roster_readiness``, which applies the
    roster edits' coach names and coaching staff in memory). Since b780 this is per club: a club whose coach has no
    profile (a 2004 coach, a created coach without a play-calling style) plays with its coach's own tendencies and the
    other clubs keep theirs; one plain line names those clubs in the build log, the receipt's user notes and the Build
    summary. Only when no club has a 2026 head coach (a plain retail dump) is the whole option skipped, executable
    kernel and profiles alike (as if it were off; nothing partial). Returns (plan, the receipt step or None)."""
    if not plan.coach_ai or not tt.is_disc_image(plan.source):
        return plan, None
    readiness = tt.coach_ai_patch.roster_readiness(plan.source, roster_edits=plan.roster_edits or None)
    if readiness.get("all_ready", readiness["ready"]):
        return plan, None
    if readiness["ready"]:
        message = tt.coach_ai_patch.partial_message(readiness["mismatches"], len(readiness["ready_clubs"]))
        if progress is not None:
            progress(message, 0, 0)
        return plan, {"step": "coach_ai_clubs", "status": "partial", "requested": True, "applied": True,
                      "decided": "before any write", "checked": readiness["checked"],
                      "ready_clubs": readiness["ready_clubs"], "native_clubs": readiness["native_clubs"],
                      "mismatches": readiness["mismatches"], "user_notes": [message]}
    message = tt.coach_ai_patch.SKIP_MESSAGE
    if progress is not None:
        progress(message, 0, 0)
    step = {"step": "coach_ai_resources", "status": "skipped", "requested": True, "applied": False,
            "decided": "before any write", "checked": readiness["checked"],
            "mismatches": readiness["mismatches"], "user_notes": [message]}
    return replace(plan, coach_ai=False), step


def _install_coach_table(target, rows, receipt, progress) -> None:
    """b780 n8: c2-staff's club table (each club's head coach) into the coach AI kernel, right after the patch space
    step installed that kernel. The PLAY resources were written (and checked against these rows) at the coach profile
    step; the table could not go in there, before the kernel existed."""
    _step("coach_ai_resources", "the CPU coaches' club table")
    progress("Writing the CPU coaches' club table into the executable", 0, 0)
    table_receipt = tt.coach_ai_patch.install_table_to_image(target, rows)
    step = next(s for s in reversed(receipt["steps"]) if s.get("step") == "coach_ai_resources")
    step["kernel_table"] = table_receipt
    step["changed_bytes"] = step.get("changed_bytes", 0) + table_receipt["changed_bytes"]


def _coach_staff_document(plan):
    """b780 c2-staff: the roster edits' coaching staff (``nfl2k5_coach_staff``), or None."""
    if not plan.roster_edits:
        return None
    records = _core_module("nfl2k5_roster_records")
    staff = _core_module("nfl2k5_coach_staff")
    if records is None or staff is None:
        return None
    value = records.read_edits(Path(plan.roster_edits)).get("staff")
    return None if not value or staff.is_empty(value) else value


def _coach_staff_plan(plan, source):
    """b780 c2-staff: check the coaching staff on the SOURCE roster (with the roster edits' coach names) before any
    write, so a vacancy or an unknown name stops the build at its first second, in plain words. Returns the plan
    (``nfl2k5_coach_staff.StaffPlan``) or None when the roster edits change no coach."""
    if _coach_staff_document(plan) is None:
        return None
    staff = _core_module("nfl2k5_coach_staff")
    records = _core_module("nfl2k5_roster_records")
    result = staff.source_plan(source, records.read_edits(Path(plan.roster_edits)))
    if not result.ok:
        raise ValueError("Coaching staff (Rosters > Coaches): " + " ".join(result.errors))
    return result


@_core_step("coach_staff_playbooks")
def _apply_coach_staff_playbooks(staff_plan, target: Path, receipt: dict, progress) -> None:
    """b780 c2-staff: "bring his playbook": after the last playbook writer, before the 2026 profiles compile."""
    if staff_plan is None or not _core_module("nfl2k5_coach_staff").playbook_copies(staff_plan):
        return
    progress("Coaching staff: copying the playbooks the new head coaches bring", 0, 0)
    books = _core_module("nfl2k5_coach_staff").apply_playbooks_to_image(
        target, staff_plan, progress=lambda message: progress(message, 0, 0))
    receipt["steps"].append({"step": "coach_staff_playbooks", **books})


def _board_kit_options(plan):
    """What the modern stadium boards must know about the rest of the plan: the stadiums another selected option
    writes in this very build. Modern Arrowhead rewrites all nine Kansas City bundles, so the boards leave that one
    stadium to it (before b77 e4 the build failed there, after hours of work, with "foreign" stadium scenes)."""
    options = {"owned": {"s13": "Modern Arrowhead"}} if plan.modern_arrowhead else {}
    if plan.keep_washington_redskins:
        options["keep_washington"] = True
    return options


def _announce_board_skips(result, progress):
    """Say, before the long work starts, which stadiums the boards will leave as they are."""
    skipped = (result or {}).get("skipped") if isinstance(result, dict) else None
    if skipped:
        names = ", ".join(str(row.get("stadium") or row.get("venue")) for row in skipped)
        progress(f"Modern stadium boards: {names} will be left as {'it is' if len(skipped) == 1 else 'they are'}", 0, 0)


def preflight_board_source(plan, progress=None):
    """Check the selected scene bytes before texture compilation or other preflights."""
    if not plan.modern_board_kit:
        return
    boards = _core_module("nfl2k5_board_kit")
    if boards is None or not tt.is_disc_image(plan.source):
        raise ValueError("Modern stadium boards need a disc image. Choose your unmodified USA retail image.")
    progress = progress or (lambda *_: None)
    progress("Checking Modern stadium boards source scenes", 0, 0)
    try:
        result = boards.check_request(Path(plan.source), **_board_kit_options(plan))
    except (OSError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    _announce_board_skips(result, progress)


def preflight_project_options(plan, document):
    """Reject known scene/board conflicts while the project is still only a recipe."""
    if not plan.modern_board_kit:
        return
    import re
    boards = _core_module("nfl2k5_board_kit")
    if boards is None:
        raise ValueError("Modern stadium boards are unavailable. Update Studio and try again.")
    bundles = {int(pin["outer"]): pin["name"]
               for venue in boards.pinned_venues()
               for pin in boards._venue_pins(venue).values()}
    conflicts = []
    for edit in document["edits"]:
        if edit["kind"] not in {"stadium_texture", "stadium_geometry"}:
            continue
        target = str(edit.get("target", ""))
        match = re.match(r"nfl2k5\.stadium\.o(\d+)\.", target)
        if match and int(match[1]) in bundles:
            conflicts.append(bundles[int(match[1])])
    if conflicts:
        raise ValueError("Modern stadium boards conflict with this project's stadium scene edits: "
                         + ", ".join(sorted(set(conflicts))[:6]) + ". "
                         "Turn off Modern stadium boards to keep your artwork, or remove these "
                         "stadium edits and build the boards from an unmodified retail image.")


def build_with_project(plan, service, cache, session, progress=None, *, require_change=False):
    """One private project copy, then gameplay, then one final publication (b791-h3: tracked like :func:`build`)."""
    with build_steps.track(progress) as tracked:
        return _build_with_project(plan, service, cache, session, tracked.progress, require_change=require_change)


def project_fingerprint(document) -> dict[str, Any]:
    """What a build log may say about a project: edit counts by kind and a hash of its recipe (no texture data)."""
    import hashlib
    from collections import Counter
    edits = list((document or {}).get("edits") or ())
    kinds = Counter(str(edit.get("kind", "?")) for edit in edits if isinstance(edit, dict))
    try:
        canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()
    except (TypeError, ValueError):
        digest = ""
    return {"edits": len(edits), "kinds": dict(sorted(kinds.items())), "manifest_sha256": digest}


def _keep_project_note(dropped, total) -> dict[str, Any]:
    """The receipt step that says what Keep Washington Redskins left out of the open project's artwork."""
    if dropped:
        text = (f"{dropped} Washington identity edit{'s' if dropped != 1 else ''} of your open project "
                "(names, colours, logos, uniforms and helmet art) "
                + ("were" if dropped != 1 else "was") + " left out so Washington stays the retail Redskins.")
        if total is not None and dropped == total:
            text += " Nothing else was in the project, so only the gameplay options were built."
    else:
        text = "Washington's identity edits in your open project (if any) were left out so Washington stays the retail Redskins."
    return dict(step="keep_washington_project_edits", state="filtered", dropped=dropped, user_notes=["Keep Washington Redskins: " + text])


def _build_with_project(plan, service, cache, session, progress=None, *, require_change=False):
    from .nfl2k5_model_project import plan_rows, validate_build_plan
    from . import nfl2k5_keep_redskins as keep_redskins
    document = None
    preflight = getattr(service, "preflight_project", None)
    if callable(preflight):
        _step("artwork_recipe")
        (progress or (lambda *_: None))("Checking the artwork recipe", 0, 0)
        document = preflight(session)
        build_steps.fact("project", project_fingerprint(document))
        preflight_project_options(plan, document)
        if not document["edits"]:
            return build(plan, progress, require_change=require_change)
        if keep_redskins.plan_edit_filter(plan) is not None and all(
                keep_redskins.is_washington_edit(edit) for edit in document["edits"]):
            # b81 W4: every edit of the open project is Washington's identity; with Washington kept none is left for the
            # project builder (it refuses an empty edit list), so the gameplay build runs alone and says so.
            receipt = build(plan, progress, require_change=require_change)
            receipt.setdefault("steps", []).append(_keep_project_note(len(document["edits"]), len(document["edits"])))
            return receipt
        # b779-ce1: the quick "Check my project" findings come first, so a build that cannot finish stops now with
        # the list of what to change (the source-disc preflights follow inside build(), before any texture work).
        if callable(getattr(session, "iter_project_png_edits", None)):
            _step("project_check")
            from . import nfl2k5_project_check as project_check
            from .equipment_staging import cached_equipment_fit_rows
            quick = project_check.check(plan, asset_ids=project_check.assets_from_session(session), document=document,
                                        fit_rows=cached_equipment_fit_rows(session), progress=progress,
                                        run_preflight=False,
                                        asset_paths=project_check.paths_from_session(session),
                                        source_index=getattr(cache, "pack0", None))
            if not quick.ok:
                raise ValueError(quick.text())
            (progress or (lambda *_: None))(
                f"Project check passed ({len(quick.notes)} note{'s' if len(quick.notes) != 1 else ''}; nothing to change)",
                0, 0)
    validate_build_plan(plan, session)
    models = plan_rows(session)
    report = progress or (lambda *_: None)
    def project_progress(event):
        report(event.message, event.completed, event.total)
    project_progress.cancelled = getattr(progress, 'cancelled', None)
    # b791 h4: "never silently drop a user edit": the digests of every edited kit piece right after the texture
    # stage, compared with the finished disc once it is published (nfl2k5_edit_survival; Build summary notes).
    survival = {}

    # b81 W4: with Keep Washington Redskins the open project's Washington identity edits are left out of the private
    # project copy, exactly as the SOFTDRINK league project's are (modpack_sources); the receipt says how many.
    keep_filter = keep_redskins.plan_edit_filter(plan)
    keep_options = {"edit_filter": keep_filter} if keep_filter is not None else {}
    dropped_for_keep = (sum(1 for edit in (document or {}).get("edits", ()) if keep_filter(edit))
                        if keep_filter is not None and document is not None else None)

    def project_builder(output):
        result = service.build(cache, session, output, project_progress, **keep_options)
        survival["snapshot"] = _edit_survival_snapshot(output, session, plan, report)
        return result
    receipt = build(plan, progress, _project_builder=project_builder, require_change=require_change)
    if models:
        receipt["project_models"] = models
    if keep_filter is not None:
        receipt.setdefault("steps", []).append(_keep_project_note(dropped_for_keep, None))
    if survival.get("snapshot") is not None:
        from . import nfl2k5_edit_survival as edit_survival
        # b780 rev1: the disc is published by now, so a Cancel (pressed while the publish waited for Windows to let go
        # of the new image, or during this check) only skips the check; it used to raise here and the Build tab said
        # "Build cancelled; no output was published" about a finished disc.
        after_publish = _after_publish_progress(report)
        try:
            after_publish("Checking that every edit is on the finished disc", 0, 0)
        except _CancelAfterPublish:
            step = dict(step=edit_survival.STEP, state="not_checked", reason=LATE_CANCEL,
                        user_notes=[f"Your edits: the check that every edit is on the finished disc did not run "
                                    f"({LATE_CANCEL})."])
        else:
            step = edit_survival.audit_step(survival["snapshot"], receipt.get("target") or plan.target,
                                            progress=after_publish)
        receipt.setdefault("steps", []).append(step)
    return receipt


#: What the end-of-build edit check says when Cancel came after the disc was published (b780 rev1).
LATE_CANCEL = "Cancel was pressed after the disc was published"


class _CancelAfterPublish(Exception):
    """A Cancel that arrived once the disc was published: it stops only the report that was running (b780 rev1)."""


def _after_publish_progress(report):
    """``report`` for work that runs after the disc is published: a Cancel there cannot un-make the disc, so it raises
    :class:`_CancelAfterPublish` (which the edit check turns into a "did not run" note) instead of ``BuildCancelled``."""
    from .nfl2k5_project_fit import BuildCancelled

    def after_publish(message, done=0, total=0):
        try:
            return report(message, done, total)
        except BuildCancelled as exc:
            raise _CancelAfterPublish(LATE_CANCEL) from exc
    return after_publish


def _edit_survival_snapshot(output, session, plan, progress):
    """The edit-survival snapshot of the texture stage's private copy, or None (a snapshot never fails a build;
    cancelling still cancels)."""
    from .nfl2k5_project_fit import BuildCancelled
    try:
        from . import nfl2k5_edit_survival as edit_survival
        ids = [edit.asset_id for edit in session.iter_project_png_edits()]
        if not ids:
            return None
        progress("Recording your edits for the end-of-build check", 0, 0)
        return edit_survival.snapshot(output, ids, source=plan.source, progress=progress)
    except BuildCancelled:
        raise
    except Exception:  # noqa: BLE001 - the audit is a report, never a reason to stop a build
        return None


def _preview_play_intents(source, paths, progress=None):
    """Install ``paths`` in order onto an in-memory copy of ``source``'s books; ``progress`` hears each team.

    Compiling every team's complete offense takes minutes; without a message per team the status line sat on
    the last source check for the whole preview and the build looked hung."""
    if not paths:
        return []
    packs = _core_module("nfl2k5_playbook_pack")
    recode = packs._outer_image()
    pairs = []
    with recode.OuterImage(source) as archive:
        class PreviewArchive:
            entries = archive.entries
            pending = {}

            def read_entry(self, index):
                return self.pending[index] if index in self.pending else archive.read_entry(index)

            def write(self, offset, payload):
                index = next(i for i, entry in enumerate(self.entries) if entry.virtual_offset == offset)
                self.pending[index] = bytes(payload)
                return len(payload)

        packs.apply_packs_to_archive(PreviewArchive(), [(str(path), packs.load_pack(path)) for path in paths],
                                     (lambda message: progress(message, 0, 0)) if progress else None,
                                     book_entries=recode.BOOK_ENTRIES, collector=pairs, xbe=_xbe_bytes(source))
    return pairs


def check_playbook_pack_fit(source, pack_paths, progress=None):
    """Install ONE team's complete offense and defense pack on ``source`` in memory, before any long work.

    A custom defense pack records the SHA-256 of the book it was authored on: that team's retail book with its
    complete offense already compiled. When this Studio compiles the offense differently from the release the pack
    came from (beta 76.5's deep-back flat repair did), every such pack is refused. Without this check the refusal
    comes only when the packs are installed: minutes into the preview, or, when no preview runs, after the whole
    project build has finished. The 32 packs of a set come out of one compile, so one team is a faithful canary.
    Returns the team that was checked, or None when no team has both packs. Nothing is written."""

    packs = _core_module("nfl2k5_playbook_pack")
    if packs is None:
        return None
    offense_by_team: dict[str, Path] = {}
    defenses: list[tuple[Path, Any]] = []
    for path in dict.fromkeys(Path(p) for p in pack_paths):
        pack = packs.load_pack(path)
        if pack.schema == packs.OFFENSE_SCHEMA:
            offense_by_team.setdefault(pack.book.team, path)
        elif pack.schema == packs.DEFENSE_SCHEMA and not any(p.option_intent or p.preset_recipe for p in pack.plays):
            # a built-in preset recipe is regenerated for whatever book it meets, so it cannot be out of date
            defenses.append((path, pack))
    for path, defense in defenses:
        offense = offense_by_team.get(defense.book.team)
        if offense is None:
            continue
        (progress or (lambda *_: None))(f"Checking that {defense.book.team}'s defense pack fits its offense book", 0, 0)
        try:
            _preview_play_intents(source, [offense, path], progress=progress)
        except packs.PlaybookPackError as exc:
            if not str(exc).startswith(("Custom defense source changed", "Defense source fingerprint changed")):
                raise ValueError(str(exc)) from exc
            raise ValueError(
                f"The playbook packs in this build do not fit each other: {defense.book.team}'s defense pack "
                f"{defense.book.name!r} was written for a different compile of that team's complete offense "
                "than this Studio makes. This happens when the packs come from an older Studio or an older "
                "SOFTDRINK pack. Use the SOFTDRINK pack released with this Studio version, or remove the "
                "packs from the Playbook packs list on the Build tab, then build again. "
                f"Nothing was written. (Detail: {exc})") from exc
        return defense.book.team
    return None


def _verify_play_intents(source, pairs):
    """Reject a later PLAY pass that invalidates a retained compiler report."""
    if not pairs:
        return
    packs = _core_module("nfl2k5_playbook_pack")
    recode = packs._outer_image()
    with recode.OuterImage(source) as archive:
        for resource, report in pairs:
            if not (report.get("spy_intent", {}).get("records") or report.get("option_intent", {}).get("records")):
                continue
            asset_id = report.get("asset_id", "")
            team = asset_id.removeprefix("book:")
            if team not in recode.BOOK_ENTRIES or archive.read_entry(recode.BOOK_ENTRIES[team]) != resource:
                raise ValueError("Paired PLAY resource changed after compilation; recompile the authored intents against the final book")


def _r62_plan_options(plan, frozen_setup=None):
    # b76-vb3: the 25th Anniversary gate is decided per build (it rides with the dynamic kickoff on disc images).
    derived = {"read_option_intent_table", "anniversary_kickoff", "anniversary_kickoff_tables", "widescreen_menus",
               "team_logo_swap", "period_goalposts", "sim_qb_standard"}
    options = {key: (None if key in derived else frozen_setup if key == "my_career_setup"
                     else False if key == "roster_capacity" else getattr(plan, key))
               for key in tt.R62_RUNTIME_KEYS}
    options["sim_qb_standard"] = plan.sim_qb_injuries in ("realistic", "custom")
    # ui1: Career Home and a jukebox music library (installed after this stack) need the same extra section slot;
    # the music library wins and MyCareer keeps its Classic Apartment.
    options["my_career_home"] = bool(plan.my_career_home and not plan.music_library)
    return options


def _user_lines_streams(plan) -> frozenset[int]:
    """b81 sb-booth (review S2): the ``lines`` streams the user's own commentary replaced (plan.commentary, "lines:N");
    the booth steps leave them reachable."""
    out = set()
    for swap in plan.commentary:
        bank, _sep, number = str(swap.stream).rpartition(":")
        if bank == "lines" and number.isdigit():
            out.add(int(number))
    return frozenset(out)


def _commentary_final_wanted(plan, loaded_espn25_plan):
    """b77-c2: builds that write rosters end with the final commentary pass (nfl2k5_commentary_final)."""
    return bool(plan.roster_edits or plan.prospect_names or plan.espn25_rosters or plan.espn25_more_moments
                or plan.historic_rosters_2026 or loaded_espn25_plan is not None)


def _anniversary_kickoff_wanted(plan, is_image):
    """b76-vb3: the ESPN 25th Anniversary moments keep the retail kickoff whenever the 2026 kickoff is built into a
    disc image (the gate is an allocator owner and reads the disc's retail special-teams data)."""
    return bool(plan.dynamic_kickoff and is_image and _core_module("nfl2k5_anniversary_kickoff") is not None)


def _widescreen_menus_wanted(plan, is_image):
    """b76-vb3 D2: widescreen builds keep 4:3 menus whenever the disc image can carry the small allocator owner."""
    return bool(plan.widescreen and is_image and _core_module("nfl2k5_widescreen_menus") is not None)


def _period_goalposts_wanted(plan, is_image):
    """b77-v1b: the 30 ft uprights of the pre-2014 Anniversary moments ride with the modern goalposts on disc images (a small
    allocator owner: the cave that picks the height when a stadium loads)."""
    return bool(plan.modern_goalposts and is_image and _core_module("nfl2k5_period_goalposts") is not None)


def _team_logo_swap_wanted(plan, is_image):
    """b76-pf P1: the field swap's eighth pair rides with the practice facility's team-logo sub-option on disc images."""
    return bool(plan.modern_practice_field and plan.modern_practice_field_team_logo and is_image
                and _core_module("nfl2k5_team_logo_swap") is not None)


def _validated_r62_plan_options(plan):
    r62 = _r62_plan_options(plan)
    tt._validate_r62_options(**r62)
    if plan.coach_ai:
        r62["cpu_money_downs"] = "modern2"
    tt._validate_lever_flags(plan.season_cap)
    tt.senior_bowl_patch.Settings.from_dict(plan.senior_bowl_settings)
    if type(plan.senior_bowl_seed) is not int or not 0 <= plan.senior_bowl_seed <= 2147483647:
        raise ValueError("Senior Bowl seed must be an integer from 0 to 2147483647")
    if plan.guardian_overlay and plan.guardian_cap:
        raise ValueError("Choose Guardian overlay or the helmet C trial, not both")
    if plan.guardian_players is not None and not plan.guardian_overlay:
        raise ValueError("Guardian player selections need guardian_overlay")
    if plan.my_career:
        # No setup selects the generic in-game creation format (MyPlayer is created in the game, careers save
        # inline); an explicit MyCareer.json keeps the legacy prepared-save route.
        if plan.my_career_setup:
            r62["my_career_setup"] = tt.my_career_patch.read_setup(plan.my_career_setup)
            tier = int.from_bytes(r62["my_career_setup"][212:216], "little")
            if plan.the1wam_lineman_rating and tier:
                # The Studio rates a prepared prospect tier against the retail overall. the1wam's lineman
                # rating changes a C/G/T overall, so a prepared lineman could miss its floor in the game.
                from . import nfl2k5_my_career_prospects as prospects
                goal = prospects.TIERS[tier][1]
                shown = prospects.prepared_overall(r62["my_career_setup"], lineman=True)
                if shown != goal:
                    raise ValueError(f"The prepared MyCareer prospect was rated to overall {goal} "
                                     f"({prospects.TIERS[tier][0]}) without the1wam's lineman rating; with it he "
                                     f"reads {shown}. Create MyPlayer in the game (leave the MyCareer setup empty), "
                                     "or build without the lineman rating.")
        else:
            r62["my_career_setup"] = None
    elif plan.my_career_setup is not None:
        raise ValueError("MyCareer setup needs my_career")
    return r62


# The original roster's own current season: its players' season slots count back from it, whatever year the franchise
# starts in (the 2026 option moves the calendar, not a retail player's seasons).
RETAIL_ROSTER_EPOCH = 2004


def _apply_implied_team_history(target, receipt, progress):
    """b780 b2 (SharkMagick, "Team Card still empty"): the TEAM column, with its past seasons, on an original roster.

    The column names a season's club only where the roster carries one, and the 2004 roster carries none: before this
    step every past row read "--" unless a second option ("Past teams in Player Card stats") was also on, which Basic
    never turned on.  Turning the column on now brings the built-in real history with it.  Never fatal: a roster that
    is not the original one (the 2026 roster owns its history; an edited, imported or already patched roster has another
    pool) keeps what it carries, and the build log, the receipt and the finished-disc notice say why nothing was written."""
    step = {"step": "team_history", "implied_by": "team_column"}

    def skipped(reason: str, why_for_the_player: str) -> None:
        progress(f"Past teams for the TEAM column: skipped ({reason})", 0, 0)
        receipt["steps"].append({**step, "status": "skipped", "reason": reason,
                                 "user_notes": [f"The TEAM column was added, but its past seasons were not filled: {why_for_the_player}"]})

    history = _core_module("nfl2k5_team_history")
    if history is None:
        return skipped("the team history module is not available in this build",
                       "this build cannot write them, so past seasons read \"--\".")
    if not tt.is_disc_image(target):
        return skipped("needs a disc image",
                       "the roster lives on the disc, so past seasons read \"--\" until you build a disc.")
    try:
        state = history.status(target)
    except Exception as exc:  # noqa: BLE001 - a cosmetic column never stops a build
        return skipped(f"the roster could not be read ({str(exc)[:160]})",
                       "the roster could not be read, so past seasons read \"--\".")
    if state in ("applied", "applied-custom"):
        receipt["steps"].append({**step, "status": state, "already_applied": True})
        return
    if state != "retail":
        return skipped(f"the roster's history is {state}, not the original 2004 roster's",
                       "the roster on this disc is not the original 2004 roster (the 2026 roster brings its own history), "
                       "so only seasons the game records from now on show a team.")
    try:
        history.load_rows("retail")         # the shipped CSV and its pin: a broken install is a note, not a dead build
    except Exception as exc:  # noqa: BLE001
        return skipped(f"the built-in team history could not be read ({str(exc)[:160]})",
                       "the built-in team history file could not be read, so past seasons read \"--\".")
    progress("Writing the real past teams for the TEAM column", 0, 0)
    try:
        result = history.apply(target, "retail", base_year=RETAIL_ROSTER_EPOCH, progress=lambda msg: progress(msg, 0, 0))
    except ValueError as exc:       # the writer's own refusals (TeamHistoryError); every one of them comes before its write
        if history.status(target) != "retail":
            raise                   # something was written: that is not a cosmetic note
        return skipped(f"the history could not be written ({str(exc)[:160]})",
                       "the roster would not take it, so past seasons read \"--\".")
    receipt["steps"].append({**step, **{k: v for k, v in result.items() if k != "log"},
                             "log_lines": len(result.get("log", []))})


@_core_step("roster_history")
def _apply_roster_history(plan, target, receipt, progress):
    """Apply identities, counters, then TEAM, with one history owner."""
    epoch = 2026 if plan.season_2026 else 2004
    modern_history = None
    if plan.roster_edits:
        # Replacement identities and their owned history precede optional history imports.
        records = _core_module("nfl2k5_roster_records")
        if records is None:
            raise RuntimeError("the roster records module is not available in this build")
        edits_document = records.read_edits(Path(plan.roster_edits))
        # Dated refreshes own final membership and depth. Defer them until all
        # historic imports, player tags and QB rating adjustments have run.
        refresh_follows = "roster_refresh" in edits_document
        if refresh_follows:
            # b779 fh1: created-player history waits for the refresh pass that creates the rest of the identities
            edits_document = {k: v for k, v in edits_document.items() if k not in ("roster_refresh", "created_history")}
        modern_history = edits_document.get("franchise_history")
        from . import nfl2k5_free_agents
        if plan.season_2026 and plan.position_pools and nfl2k5_free_agents.is_pack_input(edits_document):
            edits_document = dict(edits_document, modern_free_agents="2026-10-05")
        if edits_document.get("modern_free_agents"):
            edits_document = dict(edits_document, restore_historic_spare_capacity=True)
        if modern_history:
            if modern_history.get("base_year") != epoch:
                raise ValueError("franchise history epoch differs from the build season")
            if plan.career_stats:
                raise ValueError("embedded franchise history and a career CSV have conflicting ownership")
        progress("Applying the roster edits", 0, 0)
        # the reclassify pass above retires the OLB code, so an edit authored on a retail roster
        # must not write it back: tell the writer which scheme the disc it is landing on is on
        edits_receipt = records.apply(target, edits_document,
                                      progress=lambda msg: progress(msg, 0, 0),
                                      scheme="one_pool" if plan.position_pools else None,
                                      refresh_follows=refresh_follows)
        receipt["steps"].append({"step": "roster_edits", "source": plan.roster_edits,
                                 "scheme": "one_pool" if plan.position_pools else "auto",
                                 **{k: v for k, v in edits_receipt.items() if k != "log"},
                                 "log_lines": len(edits_receipt.get("log", []))})
    if plan.career_stats:
        if modern_history:
            raise ValueError("embedded franchise history and a career CSV have conflicting ownership")
        career = _core_module("nfl2k5_career_stats")
        career_receipt = career.apply(target, plan.career_stats, base_year=epoch,
                                      progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "career_stats", **career_receipt})
    if plan.team_history and not modern_history:
        history = _core_module("nfl2k5_team_history")
        # b780 b2: the roster this writer accepts is the original one, whose season slots count back from ITS current
        # season (2004) whatever year the franchise starts in; passing the franchise's 2026 here made every real row
        # "outside the record" and left only the player's own club in every season (Advanced and Experimental)
        history_receipt = history.apply(target, plan.team_history, base_year=RETAIL_ROSTER_EPOCH,
                                        progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "team_history", **{k: v for k, v in history_receipt.items() if k != "log"},
                                 "log_lines": len(history_receipt.get("log", []))})
    elif modern_history:
        receipt["steps"].append({"step": "team_history", "status": "owned_by_franchise_history",
                                 "base_year": epoch, "retail_fallback": False})
    elif getattr(plan, "team_column", False):
        _apply_implied_team_history(target, receipt, progress)
    if plan.honors_history:
        # b77-f5: sourced award history (the honors page reads it); last, after every history owner has written.
        honors_history = _core_module("nfl2k5_honors_history")
        if honors_history is None:
            raise RuntimeError("the honors history module is not available in this build")
        honors_receipt = honors_history.apply(target, plan.honors_history, base_year=epoch,
                                              progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "honors_history", **honors_receipt})


@_core_step("draft_pick_ownership")
def _apply_draft_pick_ownership(plan, target, receipt, progress):
    if not plan.roster_edits:
        return
    if _roster_fit_applies(plan):
        return   # b780-m64b: the 64 MB roster fit drops this section (its XBE step takes the allocator's scale-out)
    document = _core_module("nfl2k5_roster_records").read_edits(Path(plan.roster_edits))
    pick_plan = document.get("draft_pick_ownership")
    if pick_plan is not None:
        progress("Setting draft picks for new franchises", 0, 0)
        pick_module = _core_module("nfl2k5_draft_picks")
        xbe, pick_receipt = pick_module.apply(_xbe_bytes(target), pick_plan)
        _write_xbe_bytes(target, xbe)
        receipt["steps"].append({"step": "draft_pick_ownership", **pick_receipt})


@_core_step("hback_roles")
def _apply_hback_roles(plan, target, receipt, progress):
    if not plan.roster_edits:
        return
    if _roster_fit_applies(plan):
        return   # b780-m64b: the 64 MB roster fit drops this section (its XBE step takes the allocator's scale-out)
    document = _core_module("nfl2k5_roster_records").read_edits(Path(plan.roster_edits))
    roles = document.get("hback_roles")
    if roles is not None:
        progress("Setting team backfield role labels", 0, 0)
        xbe, result = _core_module("nfl2k5_hback").apply(_xbe_bytes(target), roles)
        _write_xbe_bytes(target, xbe)
        receipt["steps"].append({"step": "hback_roles", **result})


@_core_step("team_ratings")
def _apply_team_ratings(plan, target, receipt, progress):
    if not plan.team_ratings:
        return
    module = _core_module("nfl2k5_team_ratings")
    if module is None:
        raise RuntimeError("The team ratings module is not available in this build")
    progress("Recalculating dynamic modern team ratings", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    receipt["steps"].append({"step": "team_ratings", **result})


# b81 #43 (coordinator ruling 2, 11/27): two fixed pages at the top of the 128 MB scale-out pool, 128 MB only like
# modern numbers (review M1) and the gadget plays: a 64 MB plan clears them (apply_preset), the memory model refuses
# them (REQUIRES_128) and their steps refuse them in place.
HELMET_SIDES_NEED_128 = ("Helmet side numbers need the 128 MB standard build: their code is on a fixed page at the top of "
                         "the extra executable sections, which a 64 MB build has no room to map. Clear the option for a "
                         "64 MB build.")
TEAM_BUILDING_NEEDS_128 = ("CPU team building needs the 128 MB standard build: its code and resident tables are on seven "
                           "pages at the top of the extra executable sections, which a 64 MB build has no room to map. "
                           "Clear the option for a 64 MB build.")
CLASSIC_CROWD_NEEDS_128 = ("The classic Seamen's crowd needs the 128 MB standard build: its code is on a fixed page at the "
                           "top of the extra executable sections, which a 64 MB build has no room to map. Clear the option "
                           "for a 64 MB build.")


@_core_step("helmet_side_numbers")
def _apply_helmet_side_numbers(plan, target, receipt, progress):
    """b81 helmet-sides: after every other executable writer (its late owner is the last in LATE_OWNERS) and after
    every kit writer: the route-5 owner, then the Chargers' two kits. Needs the hair styles growth (set E)."""
    if not plan.helmet_side_numbers:
        return
    if getattr(plan, "console_memory", None) == 64:   # b81 #43 ruling 2, as modern numbers (review M1)
        raise ValueError(HELMET_SIDES_NEED_128)
    sides = _core_module("nfl2k5_helmet_side_numbers")
    if sides is None:
        raise ValueError("Helmet side numbers are unavailable in this Studio installation.")
    progress("Helmet side numbers (Chargers)", 0, 0)
    sides_receipt = sides.apply_to_image(target, _xbe_bytes, _write_xbe_bytes)
    if sides.image_status(target) != "applied":
        raise RuntimeError("Helmet side numbers: the output does not read back as applied")
    receipt["steps"].append({"step": "helmet_side_numbers", **sides_receipt})
    receipt["result"]["helmet_side_numbers"] = "applied"


def _modern_numbers_level(plan):
    """b81 modern numbers: "modern" (install or update), "retail" (take out) or None (leave the source as it is).
    None follows season_2026 (modern where the 2026 season is applied); False is the Build tab's box left clear."""
    value = getattr(plan, "modern_numbers", None)
    small = getattr(plan, "console_memory", None) == 64   # review M1: the page needs the 128 MB scale-out pool
    if value is None:
        return "modern" if getattr(plan, "season_2026", False) and not small else None
    if value is True or value == "modern":
        if small:
            raise ValueError("Modern jersey numbers need the 128 MB standard build: their page is in the extra executable "
                             "sections, which the 64 MB layout does not have. Clear the option for a 64 MB build.")
        return "modern"
    if value == "retail":
        return "retail"
    if value is False:
        return None
    raise ValueError("Modern jersey numbers must be Modern or Retail.")


@_core_step("modern_numbers")
def _apply_modern_numbers(plan, target, receipt, progress):
    """b81 modern numbers: its fixed page and the jersey routine's entry (nfl2k5_modern_numbers). The page is fixed, so
    it is added in any order, in place, and moves nobody."""
    level = _modern_numbers_level(plan)
    if level is None:
        return
    numbers = _core_module("nfl2k5_modern_numbers")
    if numbers is None:
        raise ValueError("Modern jersey numbers are unavailable in this Studio installation.")
    payload = _xbe_bytes(target)
    state = numbers.status(payload)
    if state == "foreign":
        raise ValueError("The jersey routine or the modern jersey numbers page in this source is not recognized by this "
                         "Studio, so modern jersey numbers cannot be set here." + _REBUILD_HINT)
    want = "applied" if level == "modern" else "retail"
    if state == want:
        receipt["result"]["modern_numbers"] = want
        return
    progress("Franchise: modern jersey numbers" if level == "modern" else "Franchise: retail jersey numbers", 0, 0)
    patched, patch = numbers.set_mode(payload, level)
    _write_xbe_bytes(target, patched)
    if _xbe_bytes(target) != patched or numbers.status(patched) != want:
        raise RuntimeError("Modern jersey numbers: the output does not read back as written")
    receipt["steps"].append({"step": "modern_numbers", **{k: v for k, v in patch.items() if k != "code_install"}})
    receipt["result"]["modern_numbers"] = want


def _apply_player_faces_b81(plan, target, receipt, progress):
    """b81 stream-faces I23: Fernando Mendoza (1782) live face + Patrick Mahomes (0214) face refresh. Optional step
    (marked with _step, as SportsCenter news: an optional step is never also a core step)."""
    if not getattr(plan, "season_2026", False) or not tt.is_disc_image(target):
        return
    _step("player_faces_b81")
    mod = _core_module("nfl2k5_player_faces_b81")
    if mod is None or not mod.available():
        return
    with _optional(receipt, target, progress, "player_faces_b81"):
        progress("Beta 81 player faces (Mendoza 1782, Mahomes 0214)", 0, 0)
        pf_receipt = mod.apply_to_image(
            target, _xbe_bytes, _write_xbe_bytes,
            progress=lambda message: progress(message, 0, 0),
        )
        receipt["steps"].append({"step": "player_faces_b81", **pf_receipt})
        receipt["result"]["player_faces_b81"] = pf_receipt["state"]


def _verify_modern_numbers_final(plan, target, receipt):
    """b81 modern numbers: on the finished executable, the state the plan asked for survived the final passes."""
    level = _modern_numbers_level(plan)
    numbers = _core_module("nfl2k5_modern_numbers")
    if level is None or numbers is None:
        return
    want = "applied" if level == "modern" else "retail"
    if numbers.status(_xbe_bytes(target)) != want:
        raise ValueError(f"modern jersey numbers did not survive the final passes (expected {want})")


@_core_step("washington_alt_logos")
def _apply_washington_alt_logos(plan, target, receipt, progress):
    """b81 I29: Washington Commanders logos on non-historic styles 1..9 and 29H9/29A9, gated on keep_washington_redskins."""
    if not getattr(plan, "season_2026", False) or not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_washington_alt_logos")
    if mod is None:
        return
    keep_w = bool(getattr(plan, "keep_washington_redskins", False))
    if not keep_w:
        progress("Washington Commanders logos on alternate style slots", 0, 0)
    wa_receipt = mod.apply_to_image(target, keep_washington=keep_w, progress=progress)
    receipt["steps"].append({"step": "washington_alt_logos", **wa_receipt})
    receipt["result"]["washington_alt_logos"] = wa_receipt.get("state", "applied")


def _moment_kits_after_intro(target, receipt, retail):
    """moments_after_intro: the Anniversary moment kits read back on the finished copy, after the intro passes.

    b779-int1: the packages must still be the bytes the moment kits stage wrote and read back on this copy (its receipt
    rows). The shipped pins only describe the shipped donors: b779-vk2's sideline pass repaints three donor kits before
    that stage, and the team-coloured sleeves repaint donors after it, so neither a fresh composition nor stale pins can
    stand for "survived the intro pass". Integrator round 3: and the card members it wrote (stream-art I29 later
    repaints Washington's donor cards). b81 kits-1210: without rows (a receipt from before them) the status falls back to
    the shipped pins of each on its own. ``retail``: a callable returning the retail source (asked only by a fallback)."""
    steps = [step for step in receipt["steps"] if step.get("step") == "moment_kits"]
    installed = {row["file"]: row["sha256"] for step in steps for row in step.get("kits", ())}
    installed_members = {f'{row["aggregate"]}/{row["name"]}': row["sha256"] for step in steps
                         for row in step.get("member_rows", ())}
    kits_state = _core_module("nfl2k5_moment_kits").image_status(
        target, retail=retail, installed=installed or None, installed_members=installed_members or None)
    if (kits_state != "applied" and (kits_state, receipt["result"].get("moment_kits")) != ("retail", "retail")
            and not build_steps.left_out(receipt, "moment_kits")):  # b791-h3: left out = nothing of its own to keep
        raise ValueError("the Anniversary moment kits did not survive the intro video pass on the copy")
    return kits_state


@_core_step("jaguars_logo_2026")
def _apply_jaguars_logo_2026(plan, target, receipt, progress):
    """b81 I35(a): modern 2013+ Jaguars primary mark on all style-0 menu cards, franchise logos, and 12H0/12A0 helmets."""
    if not getattr(plan, "season_2026", False) or not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_jaguars_logo_2026")
    if mod is None:
        return
    progress("Jaguars 2013+ logo across menu cards and helmets", 0, 0)
    jax_receipt = mod.apply_to_image(target, progress=progress)
    if jax_receipt.get("written") or jax_receipt.get("state") == "applied":
        receipt["steps"].append({"step": "jaguars_logo_2026", **jax_receipt})
        receipt["result"]["jaguars_logo_2026"] = jax_receipt.get("state", "applied")


@_core_step("uniform_fixes_b81s")
def _apply_uniform_fixes_b81s(plan, target, receipt, progress):
    """b81 I35(b/c): Falcons shoulder-cap Nike swoosh and Ravens smooth digits (the Vikings keep their digits)."""
    if not getattr(plan, "season_2026", False) or not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_uniform_fixes_b81s")
    if mod is None:
        return
    progress("Falcons swoosh, Ravens smooth numbers", 0, 0)
    uf_receipt = mod.apply_to_image(target, progress=progress)
    if uf_receipt.get("written") or uf_receipt.get("state") == "applied":
        receipt["steps"].append({"step": "uniform_fixes_b81s", **uf_receipt})
        receipt["result"]["uniform_fixes_b81s"] = uf_receipt.get("state", "applied")
    if uf_receipt.get("skipped_hires"):
        # b81 L4: the Hi-res pack's own art for these textures is kept as supplied
        skipped = uf_receipt["skipped_hires"]
        if not any(step.get("step") == "uniform_fixes_b81s" for step in receipt["steps"]):
            receipt["steps"].append({"step": "uniform_fixes_b81s", **uf_receipt})
        note = (f"Falcons swoosh / Ravens numbers: {len(skipped)} texture(s) from the Hi-res pack kept as supplied "
                f"({', '.join(skipped)}).")
        receipt.setdefault("user_notes", []).append(note)
        progress(note, 0, 0)


@_core_step("menu_helmet_fixes")
def _apply_menu_helmet_fixes(plan, target, receipt, progress):
    """b81 I33: smooth cutout edges & remove black vent blotches on SportsCenter / Team Select helmet cards."""
    if not getattr(plan, "season_2026", False) or not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_menu_helmet_fixes")
    if mod is None:
        return
    progress("SportsCenter and menu helmet card cleanup", 0, 0)
    hf_receipt = mod.apply_to_image(
        target,
        keep_washington=bool(getattr(plan, "keep_washington_redskins", False)),
        progress=progress,
    )
    if hf_receipt.get("written") or hf_receipt.get("state") == "applied":
        receipt["steps"].append({"step": "menu_helmet_fixes", **hf_receipt})
        receipt["result"]["menu_helmet_fixes"] = hf_receipt.get("state", "applied")


@_core_step("playoff_field_art")
def _apply_playoff_field_art(plan, target, receipt, progress):
    """b81 I34: modern 2026 NFL Playoffs sideline and conference championship field art across all 32 home venues."""
    if not getattr(plan, "season_2026", False) or not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_playoff_field_art")
    if mod is None:
        return
    progress("Modern playoff field art (32 venues)", 0, 0)
    art_receipt = mod.apply_image(target, progress=progress)
    receipt["steps"].append({"step": "playoff_field_art", **art_receipt})
    receipt["result"]["playoff_field_art"] = art_receipt["status"]


@_core_step("alt_fields")
def _apply_alt_fields(plan, target, receipt, progress):
    """b81 W3: table-driven alternate field art per selected uniform (fixed page 0x1544000 + alt_* TXTRs on kits)."""
    if not getattr(plan, "season_2026", False) or getattr(plan, "console_memory", None) == 64:
        return
    if not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_alt_fields")
    if mod is None:
        return
    progress("Alternate field art per selected uniform", 0, 0)
    af_receipt = mod.apply_image(target, read_xbe=_xbe_bytes, write_xbe=_write_xbe_bytes, progress=progress)
    receipt["steps"].append({"step": "alt_fields", **af_receipt})
    receipt["result"]["alt_fields"] = af_receipt["status"]


@_core_step("captain_patches")
def _apply_captain_patches(plan, target, receipt, progress):
    """b81 W2: per-player NFL captain patches (o3c114/o3c113 chest decal + captain_c_1..5 TXTRs + 0x8F5E6 hook)."""
    if (not getattr(plan, "season_2026", False)
            or getattr(plan, "console_memory", None) == 64
            or getattr(plan, "guardian_overlay", False)):
        return
    if not (target.is_dir() or tt.is_disc_image(target)):
        return
    mod = _core_module("nfl2k5_captain_patch")
    if mod is None or not mod.available():
        return
    progress("Per-player NFL captain patches", 0, 0)
    cp_receipt = mod.apply_to_image(target, read_xbe=_xbe_bytes, write_xbe=_write_xbe_bytes, progress=progress)
    receipt["steps"].append({"step": "captain_patches", **cp_receipt})
    receipt["result"]["captain_patches"] = cp_receipt["status"]


@_core_step("play_art_routes")
def _apply_play_art_routes(plan, target, receipt, progress):
    """b776-pa2: the late play-art owner, after every other allocator owner (hair styles included)."""
    if not plan.play_art_routes:
        return
    module = _core_module("nfl2k5_play_art_routes")
    if module is None:
        raise RuntimeError("The play art routes module is not available in this build")
    progress("Drawing play art routes at their real length", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Play art routes: the executable does not read back as applied")
    receipt["steps"].append({"step": "play_art_routes", **{k: v for k, v in result.items() if k != "edits"}})
    receipt["result"]["play_art_routes"] = "applied"


@_core_step("run_blocking")
def _apply_run_blocking(plan, target, receipt, progress):
    """b777-ol1: the run-blocking owner, the last allocator owner (after the per-kit jersey number size)."""
    if not plan.run_blocking:
        return
    module = _core_module("nfl2k5_run_blocking")
    if module is None:
        raise RuntimeError("The run blocking module is not available in this build")
    progress("Run blocking: blocks hold longer on running plays", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Run blocking: the executable does not read back as applied")
    receipt["steps"].append({"step": "run_blocking", **{k: v for k, v in result.items() if k not in ("edits", "reservations")},
                             "edits": result.get("edits", [])})
    receipt["result"]["run_blocking"] = "applied"


@_core_step("pass_protection")
def _apply_pass_protection(plan, target, receipt, progress):
    """b778-pr1: the pass-protection owner, after run blocking (its run path stays untouched)."""
    if not plan.pass_protection:
        return
    module = _core_module("nfl2k5_pass_protection")
    if module is None:
        raise RuntimeError("The pass protection module is not available in this build")
    progress("Pass protection: blocks hold longer on pass plays", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Pass protection: the executable does not read back as applied")
    receipt["steps"].append({"step": "pass_protection", **{k: v for k, v in result.items() if k not in ("edits", "reservations")},
                             "edits": result.get("edits", [])})
    receipt["result"]["pass_protection"] = "applied"


@_core_step("preseason_warning")
def _apply_preseason_warning(plan, target, receipt, progress):
    """b779-rc1: with the franchise economy, warn once in the last preseason week that the gate will cut to 53."""
    if not plan.franchise_economy:
        return
    module = _core_module("nfl2k5_preseason_warning")
    if module is None:
        raise RuntimeError("The pre-season roster warning module is not available in this build")
    progress("Franchise: pre-season roster warning", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Pre-season roster warning: the executable does not read back as applied")
    receipt["steps"].append({"step": "preseason_warning", **result})
    receipt["result"]["preseason_warning"] = "applied"


@_core_step("pass_rush_stats")
def _apply_pass_rush_stats(plan, target, receipt, progress):
    """b779-st1: the pass rush stats owner, right after pass protection (nfl2k5_xbe_space.LATE_OWNERS order)."""
    if not plan.pass_rush_stats:
        return
    module = _core_module("nfl2k5_pass_rush_stats")
    if module is None:
        raise RuntimeError("The pass rush stats module is not available in this build")
    progress("Pass rush stats: pressures, QB hits and allowed stats", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Pass rush stats: the executable does not read back as applied")
    receipt["steps"].append({"step": "pass_rush_stats", **{k: v for k, v in result.items() if k not in ("edits", "reservations")},
                             "edits": result.get("edits", [])})
    receipt["result"]["pass_rush_stats"] = "applied"


@_core_step("intro_autoskip")
def _apply_intro_autoskip(plan, target, receipt, progress):
    """b780-mem1: the intro auto-skip owner, a late tail owner (nfl2k5_xbe_space.LATE_OWNERS / TAIL_OWNERS)."""
    if not plan.intro_autoskip:
        return
    module = _core_module("nfl2k5_intro_autoskip")
    if module is None:
        raise RuntimeError("The intro auto-skip module is not available in this build")
    progress("Intro auto-skip: the pregame intro skips itself when it cannot load", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Intro auto-skip: the executable does not read back as applied")
    receipt["steps"].append({"step": "intro_autoskip", **{k: v for k, v in result.items() if k not in ("edits", "reservations")},
                             "edits": result.get("edits", [])})
    receipt["result"]["intro_autoskip"] = "applied"


@_core_step("protection_calls")
def _apply_protection_calls(plan, target, receipt, progress):
    """b780 p1-slide: the protection-calls owner, the last late allocator owner (nfl2k5_xbe_space.LATE_OWNERS order)."""
    if not plan.protection_calls:
        return
    module = _core_module("nfl2k5_protection_calls")
    if module is None:
        raise RuntimeError("The protection calls module is not available in this build")
    progress("Protection calls: slide the line with L and R in the audible menu", 0, 0)
    xbe, result = module.apply(_xbe_bytes(target))
    _write_xbe_bytes(target, xbe)
    if module.status(_xbe_bytes(target)) != "applied":
        raise RuntimeError("Protection calls: the executable does not read back as applied")
    receipt["steps"].append({"step": "protection_calls", **{k: v for k, v in result.items() if k not in ("edits", "reservations")},
                             "edits": result.get("edits", [])})
    receipt["result"]["protection_calls"] = "applied"


def _roster_capacity_records(plan):
    """b778 fa4: records the paired arena writer must reserve for the dated free-agent plan. b780-m64b: none for a 64 MB
    build: it fits roster edits that ask for capacity growth to the original roster size instead (no arena growth, no
    K128), in the dated refresh pass (_apply_roster_refresh)."""
    if getattr(plan, "console_memory", 128) == 64:
        return 0
    return _requested_capacity_records(plan)


def _roster_fit_applies(plan) -> bool:
    """b780-m64b: a 64 MB build whose roster edits ask for capacity growth: they are fitted to the retail roster size."""
    return getattr(plan, "console_memory", 128) == 64 and _requested_capacity_records(plan) > 0


def _requested_capacity_records(plan):
    """The capacity growth the plan's roster edits ask for (free_agent_capacity.records), whatever the target."""
    if not plan.roster_edits:
        return 0
    records = _core_module("nfl2k5_roster_records")
    if records is None:
        return 0
    try:
        document = records.read_edits(Path(plan.roster_edits))
    except (OSError, ValueError):
        return 0
    request = document.get("free_agent_capacity")
    if not isinstance(request, dict):
        return 0
    value = request.get("records", 0)
    return value if type(value) is int and value > 0 else 0


def _champions_history_plan(plan, capacity_records=None) -> dict[str, Any]:
    """b779 ch2 (release review R2, BLOCKER 1 / MAJOR 1): what this build does with the champions history.

    The history (the Player Card's third page, part of the honors option) lives in the spare bytes after the arena's
    reserve block, which only the arena growth writes (16 reserves, the two extra created teams, or the roster capacity
    a roster-edits document asks for, as the SOFTDRINK pack does). ``seed``: a grown 2026 build with the built-in award
    history gets Super Bowls XXXIX to LX after its last main-roster writer, and the build fails if they do not land.
    ``empty``: a grown build without the built-in 2026 history starts empty and the game fills it from its first Super
    Bowl. ``no_room``: without growth there are no bytes for it; the build does not grow the roster for it (that would
    change every save's size and the roster capacity), it says so in the log and the Build summary instead.
    """
    if not plan.honors_page:
        return {"status": "off"}
    if capacity_records is None:
        capacity_records = _roster_capacity_records(plan)
    grows = bool(plan.reserves_16 or plan.created_teams_extra or capacity_records)
    wanted = bool(plan.season_2026 and plan.honors_history and plan.honors_history.strip() == "builtin")
    if not grows:
        return {"status": "no_room", "grows_arena": False, "seed_requested": wanted,
                "note": _core_module("nfl2k5_champions_history").NO_ROOM_NOTE}
    return {"status": "seed" if wanted else "empty", "grows_arena": True, "seed_requested": wanted}


@_core_step("champions_history")
def _apply_champions_history(plan, target, receipt, progress, capacity_records):
    """b779 ch2: seed Super Bowls XXXIX to LX into the main roster, or say why the champions history has no seeds."""
    decision = _champions_history_plan(plan, capacity_records)
    if decision["status"] == "off":
        return
    module = _core_module("nfl2k5_champions_history")
    if module is None:
        raise RuntimeError("the champions history module is not available in this build")
    if not tt.is_disc_image(target):
        # an executable-only build carries no roster; the history goes wherever the user's own disc roster has room
        receipt["steps"].append({"step": "champions_history", "status": "no_roster", "seeded": False,
                                 "reason": "this build writes no disc roster"})
        return
    try:
        room = module.image_has_room(target)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Champions history: the main roster could not be read ({exc})") from exc
    if not room:
        if decision["grows_arena"]:
            raise RuntimeError("Champions history: the roster arena was grown but the main roster has no reserve "
                               "block, so the champions history has no room; the build stops here")
        note = decision["note"]
        progress(note, 0, 0)
        receipt.setdefault("user_notes", []).append(note)
        # the step's own user_notes reach the finished-disc dialog (build_feedback); the receipt-level list, the summary
        receipt["steps"].append({"step": "champions_history", "status": "no_room", "seeded": False,
                                 "seed_requested": decision["seed_requested"], "reason": note, "user_notes": [note]})
        receipt["result"]["champions_history"] = "no_room"
        return
    if not decision["seed_requested"]:
        receipt["steps"].append({"step": "champions_history", "status": "empty", "seeded": False,
                                 "reason": "no built-in 2026 award history: the game fills it from its first Super Bowl"})
        receipt["result"]["champions_history"] = "empty"
        return
    progress("Writing Super Bowls XXXIX to LX into the champions history", 0, 0)
    try:
        champions_receipt = module.apply_image(target)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Champions history: Super Bowls XXXIX to LX could not be written ({exc}); "
                           "the build stops here") from exc
    if (champions_receipt.get("status") != "applied" or champions_receipt.get("seasons_read_back") != 22
            or (champions_receipt.get("oldest_super_bowl"), champions_receipt.get("newest_super_bowl")) != (39, 60)):
        raise RuntimeError("Champions history: the seeded seasons do not read back as Super Bowls XXXIX to LX")
    receipt["steps"].append({"step": "champions_history", **champions_receipt, "seeded": True})
    receipt["result"]["champions_history"] = "applied"


@_core_step("roster_refresh")
def _apply_roster_refresh(plan, target, receipt, progress):
    if not plan.roster_edits:
        return
    records = _core_module("nfl2k5_roster_records")
    document = records.read_edits(Path(plan.roster_edits))
    if "roster_refresh" not in document:
        return
    if not plan.position_pools:
        raise ValueError("Dated roster refresh requires modern position pools")
    refresh = document["roster_refresh"]
    if _roster_fit_applies(plan):
        # b780-m64b (coordinator 11/03: a 64 MB build keeps the 2026 rosters): the refresh is fitted to the retail roster
        # size with M64A's retail fit, on the main roster this build has made from the user's own disc so far.
        from . import nfl2k5_console_memory as console_memory
        progress("Fitting the roster edits to the original game's roster size (64 MB)", 0, 0)
        base = records.load_image(target).to_body()
        try:
            import hashlib
            source_sha256 = hashlib.sha256(Path(plan.roster_edits).read_bytes()).hexdigest()
            fitted, fit_receipt = console_memory.fit_roster_edits(document, base, source_sha256=source_sha256)
        except (OSError, ValueError) as exc:
            raise ValueError(f"The 64 MB build could not fit the roster edits to the original game's roster size: {exc}. "
                             "Choose Console memory 128 MB, or roster edits that do not grow the roster file.") from exc
        refresh = fitted["roster_refresh"]
        receipt["steps"].append({"step": "roster_retail_fit", **fit_receipt})
        note = console_memory.roster_fit_note(fit_receipt)
        progress(note, 0, 0)
        receipt.setdefault("user_notes", []).append(note)
    progress("Applying the dated roster refresh", 0, 0)
    directive = {"schema": records.EDITS_SCHEMA, "edits": [], "roster_refresh": refresh}
    if document.get("created_history"):
        directive["created_history"] = document["created_history"]       # b779 fh1: after every identity exists
    if plan.espn25_more_moments or plan.historic_teams_quick_game:
        # b775 (Noah 10/17: both sides of a moment were the home team): the refresh's new players use vacant
        # records; keep the two-team import floor, as the historic spare capacity does for the dated free agents.
        directive["restore_import_floor"] = True
    result = records.apply(target, directive, scheme="one_pool", progress=lambda msg: progress(msg, 0, 0))
    receipt["steps"].append({"step": "roster_refresh", **result})


@official.build_scope
def _build(plan: BuildPlan, progress: ProgressSink | None = None, *, music_edits=None, r62_options=None, _consume_source=False, _preflight_only=False, _retail_source=None) -> dict[str, Any]:
    progress = progress or (lambda *_a: None)
    _step("preflight")
    if isinstance(plan, _ReleasedV09Update):
        return _update_v09_disc(plan, progress, preflight=_preflight_only,
                                project=bool(music_edits) or _consume_source)
    plan, qb_floor_note = _with_qb_floor_needs(plan)  # b81 qb34: injuries above zero never without the floor
    if qb_floor_note:
        progress(qb_floor_note, 0, 0)
    sim_qb_only = _only_sim_qb_changes(plan)
    gadget_only = _only_gadget_changes(plan)  # beta 81 Q62
    cpu_decisions_only = _only_cpu_decisions_changes(plan)  # beta 81 fake kicks
    helmet_sides_only = _only_helmet_sides_changes(plan)  # b81 helmet-sides
    team_building_only = _only_team_building_changes(plan)  # b81 team building
    modern_numbers_only = _only_modern_numbers_changes(plan)  # b81 modern numbers
    seven_held = bool(plan.seven_on_seven and not SEVEN_ON_SEVEN_RELEASED)
    if seven_held:
        progress("7-on-7 practice is unavailable until repaired; ignoring the saved opt-in", 0, 0)
        plan = replace(plan, seven_on_seven=False)
    blockers = validate_plan(plan)
    if blockers:
        raise ValueError("\n".join(blockers))
    if plan.helmet_finish not in ("glossy", "matte"):
        raise ValueError("Helmet finish must be glossy or matte")
    if plan.helmet_finish == "matte" and _core_module("nfl2k5_helmet_finish") is None:
        raise RuntimeError("Helmet finish writer is not available in this build")
    if plan.screen_timing is not None and (
            not isinstance(plan.screen_timing, str) or plan.screen_timing not in ("A", "B", "C", "D")):
        raise ValueError("screen_timing must be None or A, B, C, D")
    if (plan.music_policy not in ("retail", "jukebox_menus") or type(plan.music_unlock) is not bool
            or type(plan.music_userlist) is not bool or (plan.music_userlist and plan.music_policy != "jukebox_menus")):
        raise ValueError("Music policies require retail or jukebox_menus, boolean switches, and jukebox menus for UserList")
    r62 = _validated_r62_plan_options(plan) if r62_options is None else dict(r62_options)
    capacity_records = _roster_capacity_records(plan)
    # b81 squads (PS5): capacity growth carries 16 reserves a club (and the international 17th) and composes with the two
    # extra created teams (nfl2k5_roster_arena.capacity_layout)
    if capacity_records and not plan.k128_memory:
        raise ValueError("Capacity growth needs the 128 MB memory option (K128)")
    if capacity_records:
        r62["roster_capacity"] = True
    if plan.reserves_16 or plan.created_teams_extra or capacity_records:
        plan = replace(plan, xbe_space=True, practice_squad=True, franchise_practice=True,
                       practice_squad_screen=plan.practice_squad_screen or plan.reserves_16)
    tt.momentum_patch._settings(plan.momentum, plan.momentum_contact, plan.momentum_collisions, plan.momentum_collision_level)
    momentum_on = plan.momentum > 0 or (plan.momentum_collisions and plan.momentum_collision_level > 0)
    if type(plan.defensive_try) is not bool or type(plan.zone_drop_cap) is not bool or type(plan.all_stadiums) is not bool:
        raise ValueError("experimental switches must be boolean")
    tt._validate_lever_flags(plan.music_shuffle, plan.practice_squad_screen, plan.abilities, plan.qb_spy, plan.calendar_engine, plan.season_cap)
    tt.abilities_patch._week(plan.abilities_off_week)
    tt.abilities_patch._locks(lock_right_stick=plan.abilities_lock_right_stick, lock_special_moves=plan.abilities_lock_special_moves,
                              lock_speedster=plan.abilities_lock_speedster)
    tt.abilities_patch._stars(right_stick_stars_only=plan.abilities_right_stick_stars_only,
                              button_moves_stars_only=plan.abilities_button_moves_stars_only,
                              charge_stars_only=plan.abilities_charge_stars_only, star_access=plan.abilities_star_access)
    if plan.abilities_charge_stars_only and (plan.abilities_lock_right_stick or plan.abilities_lock_special_moves):
        raise ValueError("Charge-ups: stars only replaces the charge policy of the two move locks: turn both locks off")
    if plan.abilities_off_week is not None and not plan.abilities:
        raise ValueError("abilities_off_week needs abilities")
    if plan.music_shuffle_selection is not None and not isinstance(plan.music_shuffle_selection, dict):
        raise ValueError("music_shuffle_selection must be the Music page's playlist document or None")
    if plan.music_shuffle_selection is not None:
        tt.music_playlist_patch.from_options(plan.music_shuffle_selection)  # refuse a stale or foreign document early
    if plan.practice_squad_screen:
        plan = replace(plan, practice_squad=True, franchise_practice=True, xbe_space=True)
    if plan.season_cap or plan.calendar_engine:
        # the public 128-season option is the complete repair: cap gate + calendar + 2026 templates on the allocator
        plan = replace(plan, season_cap=True, calendar_engine=True, season_2026=True, xbe_space=True)
    if type(plan.position_pools_keep_olb) is not bool:
        raise ValueError("position_pools_keep_olb must be boolean")
    if plan.position_pools_keep_olb:
        raise ValueError("The EDGE-only pools build requires reclassified rosters; rebuild an old compatibility "
                         "project with Keep Outside Linebackers off")
    if type(plan.team_names_2026) is not bool:
        raise ValueError("team_names_2026 must be boolean")
    if type(plan.keep_washington_redskins) is not bool:
        raise ValueError("keep_washington_redskins must be boolean")
    if type(plan.weather_plan) is not str:
        raise ValueError("Choose a saved weather plan JSON file, or leave climate edits off.")
    if type(plan.weather_haze) is not bool:
        raise ValueError("Existing dry-weather haze response must be Off or On.")
    if type(plan.modern_color) is not bool:
        raise ValueError("Modern colour and lighting must be Off or On.")
    from . import nfl2k5_modern_color as colour
    colour.normalize_settings(plan.modern_color_settings)
    if type(plan.trim_intro_videos) is not bool:
        raise ValueError("Trim intro videos must be Off or On.")
    if type(plan.custom_intro) is not str:
        raise ValueError("Custom intro video must be the path of a movie file, or empty.")
    plan = replace(plan, custom_intro=plan.custom_intro.strip())
    if type(plan.modern_arrowhead) is not bool:
        raise ValueError("Modern Arrowhead must be Off or On.")
    if type(plan.modern_metlife) is not bool:
        raise ValueError("Modern MetLife Stadium must be Off or On.")
    if type(plan.modern_venues_2026) is not str:
        raise ValueError("2026 venue art must be the folder of team venue art, or empty.")
    plan = replace(plan, modern_venues_2026=plan.modern_venues_2026.strip())
    if type(plan.super_bowl_user_art) is not str:
        raise ValueError("Your Super Bowl logos must be a folder, or empty.")
    plan = replace(plan, super_bowl_user_art=plan.super_bowl_user_art.strip())
    if type(plan.modern_metlife_model) is not bool:
        raise ValueError("Modern MetLife model must be Off or On.")
    if type(plan.modern_helmets) is not bool:
        raise ValueError("Modern helmets must be Off or On.")
    if plan.modern_helmets and plan.guardian_cap:
        raise ValueError("Modern helmets add details to helmet C; turn the Guardian helmet C trial off (the Guardian "
                         "overlay works with Modern helmets).")
    if type(plan.modern_sofi) is not bool:
        raise ValueError("SoFi Stadium must be Off or On.")
    if type(plan.modern_highmark) is not bool:
        raise ValueError("Highmark Stadium must be Off or On.")
    if type(plan.modern_att) is not bool:
        raise ValueError("AT&T Stadium must be Off or On.")
    if type(plan.modern_levis) is not bool:
        raise ValueError("Levi's Stadium must be Off or On.")
    if type(plan.modern_allegiant) is not bool:
        raise ValueError("Allegiant Stadium must be Off or On.")
    if type(plan.modern_mercedes_benz) is not bool:
        raise ValueError("Mercedes-Benz Stadium must be Off or On.")
    if type(plan.modern_usbank) is not bool:
        raise ValueError("U.S. Bank Stadium must be Off or On.")
    if type(plan.modern_lucas_oil) is not bool:
        raise ValueError("Lucas Oil Stadium must be Off or On.")
    if type(plan.modern_state_farm) is not bool:
        raise ValueError("State Farm Stadium must be Off or On.")
    if type(plan.modern_hard_rock) is not bool:
        raise ValueError("Hard Rock Stadium must be Off or On.")
    if type(plan.modern_gillette) is not bool:
        raise ValueError("Gillette Stadium must be Off or On.")
    if type(plan.majestic13) is not bool:  # b82
        raise ValueError("Majestic 13 must be Off or On.")
    if type(plan.majestic13_super_bowl) is not bool:
        raise ValueError("The franchise Super Bowl at Majestic 13 must be Off or On.")
    if plan.majestic13_super_bowl and not plan.majestic13:
        raise ValueError("The franchise Super Bowl at Majestic 13 needs Majestic 13.")
    if _majestic13_without_scaleout(plan):                # b82 (as in _option_rule_problems)
        raise ValueError(MAJESTIC13_NEEDS_SCALEOUT)
    if type(plan.modern_lambeau) is not bool:
        raise ValueError("Lambeau Field must be Off or On.")
    if type(plan.modern_everbank) is not bool:
        raise ValueError("EverBank Stadium must be Off or On.")
    if type(plan.modern_everbank_construction) is not bool:
        raise ValueError("EverBank Stadium's 2026 construction must be Off or On.")
    if type(plan.modern_board_kit) is not bool:
        raise ValueError("Modern stadium boards must be Off or On.")
    if type(plan.modern_practice_field) is not bool:
        raise ValueError("Modern practice facility must be Off or On.")
    if type(plan.modern_practice_field_team_logo) is not bool:
        raise ValueError("The practicing team's logo at midfield must be Off or On.")
    if plan.modern_practice_field_team_logo and not plan.modern_practice_field:
        raise ValueError("The practicing team's logo at midfield needs the Modern practice facility.")
    if type(plan.modern_surfaces) is not bool:
        raise ValueError("Modern playing surfaces must be Off or On.")
    if type(plan.espn_marks_2026) is not bool:
        raise ValueError("ESPN presentation marks (2026) must be Off or On.")
    if (plan.espn_marks_2026 and plan.hires_pack and isinstance(plan.hires_families, (tuple, list))
            and "scorebug" in plan.hires_families):
        # b76 c1: still a real conflict. The family rewrites shield_espn (one of the four marks) and score_buga
        # (chunk 53); the Hi-res writer re-lays gamedata.iff around the new score_buga, which moves z_ESPN_bug
        # (chunk 57) and changes the outer's size even at 1x, while the marks are pinned to the retail layout.
        raise ValueError("ESPN presentation marks (2026) and the Hi-res scorebug family cannot be combined: both "
                         "rewrite shield_espn, and the Hi-res scorebug re-lays GAMEDATA, which moves the marks off "
                         "their retail positions. Select one.")
    if type(plan.espn_wipes_boards_2026) is not bool:  # b76-p2
        raise ValueError("ESPN 2026 wipes and boards must be Off or On.")
    if type(plan.kick_meter_2026) is not bool:  # b76-km
        raise ValueError("Kick meter (2026 ESPN style) must be Off or On.")
    if type(plan.indicator_names_folder) is not str:
        raise ValueError("Indicator names folder must be a path or empty.")
    if plan.indicator_names_style not in ("retail", "retail_persistent", "scorebug"):
        raise ValueError("Player name label must be retail, retail_persistent or scorebug.")
    if plan.indicator_names_style != "retail":
        if not tt.is_disc_image(plan.source):
            raise ValueError("The player name label styles need a disc image.")
    if plan.indicator_names_style == "scorebug":
        if not plan.indicator_names_folder:
            raise ValueError("The scorebug player name label needs its indicator atlas folder.")
        from . import nfl2k5_indicator_names as indicator_names
        indicator_names.compile_font(plan.indicator_names_folder)
    if type(plan.modern_goalposts) is not bool:  # b77-v1
        raise ValueError("Modern goalposts must be Off or On.")
    if type(plan.modern_coaches) is not bool:  # b77-co1
        raise ValueError("2026 head coaches must be Off or On.")
    if type(plan.hair_styles) is not bool:  # b775-hs1
        raise ValueError("Hair styles must be Off or On.")
    if type(plan.play_art_routes) is not bool:  # b776-pa2
        raise ValueError("Full-length play art routes must be Off or On.")
    if type(plan.run_blocking) is not bool:  # b777-ol1
        raise ValueError("Run blocking must be Off or On.")
    if type(plan.pass_protection) is not bool:  # b778-pr1
        raise ValueError("Pass protection must be Off or On.")
    if type(plan.audible_legend) is not bool:  # b780-p3
        raise ValueError("The audible panel legend must be Off or On.")
    if type(plan.injured_reserve_guard) is not bool or type(plan.modern_injured_reserve) is not bool:  # b780 IR1
        raise ValueError("Modern injured reserve and the Pro Bowl injured reserve guard must be Off or On.")
    if type(plan.pass_rush_stats) is not bool:  # b779-st1
        raise ValueError("Pass rush stats must be Off or On.")
    if type(plan.history_screen) is not bool:  # b780-j4
        raise ValueError("The franchise History screen must be Off or On.")
    if type(plan.cpu_passer_iq) is not bool:  # b780 a-passer
        raise ValueError("CPU quarterbacks throw on time must be Off or On.")
    if type(plan.cpu_clock2) is not bool or type(plan.cpu_clock2_overtime) is not bool:  # b780 b-clock
        raise ValueError("Modern CPU clock management and its overtime choice must be Off or On.")
    if type(plan.protection_calls) is not bool:  # b780 p1-slide
        raise ValueError("Protection calls must be Off or On.")
    if type(plan.intro_autoskip) is not bool:  # b780-mem1
        raise ValueError("The intro auto-skip must be Off or On.")
    if type(plan.weekly_progression) is not bool:  # b778-pg1
        raise ValueError("Weekly player progression must be Off or On.")
    if type(plan.modern_force_out) is not bool:  # b778-fo1
        raise ValueError("Modern sideline catches must be Off or On.")
    if type(plan.front_office_delegation) is not bool:  # b81 I18
        raise ValueError("The Front Office delegation restore must be Off or On.")
    if type(plan.crib_trophy_room) is not bool:  # b778-xs1
        raise ValueError("The Crib Trophy Room cut must be Off or On.")
    if type(plan.module_loader) is not bool:  # b778-xs1
        raise ValueError("On-demand Career Home must be Off or On.")
    if plan.module_loader and not (plan.my_career and plan.my_career_home and not plan.music_library):  # b778-xs1
        raise ValueError("On-demand Career Home needs MyCareer with Career Home (and no jukebox music library).")
    if type(plan.inbox_standings) is not bool:
        raise ValueError("Inbox standings must be Off or On.")
    if type(plan.rookie_faces) is not bool:  # b778-rh1
        raise ValueError("Rookie faces must be Off or On.")
    if type(plan.alien_prospect) is not bool:  # b778-ee1
        raise ValueError("The alien prospect must be Off or On.")
    if type(plan.star_retention) is not bool:  # b778-fa1
        raise ValueError("CPU clubs keep their stars must be Off or On.")
    if type(plan.team_building) is not bool:  # b81 team building
        raise ValueError("CPU team building must be Off or On.")
    if type(plan.practice_injuries) is not bool:  # b778-pi1
        raise ValueError("Franchise practice injuries must be Off or On.")
    if type(plan.cpu_ball_carriers) is not bool:  # b778-ai5
        raise ValueError("CPU ball carriers must be Off or On.")
    if type(plan.cpu_runner_vision) is not bool:  # b780 cv2-runner
        raise ValueError("CPU ball carrier vision must be Off or On.")
    if type(plan.return_coverage) is not bool:  # b778-kr1
        raise ValueError("Return coverage pursuit angles must be Off or On.")
    if type(plan.catch_snap_limit) is not bool:  # b780-cv4
        raise ValueError("The defender catch snap limit must be Off or On.")
    if type(plan.speed_threshold) is not int or not 0 <= plan.speed_threshold <= 100:  # b780-cv5
        raise ValueError("Speed separation must be a whole number from 0 to 100.")
    if type(plan.scramble_blocking) is not bool:  # b780-cv7
        raise ValueError("Receivers block for a scrambling QB must be Off or On.")
    if type(plan.backfield_cards) is not bool:
        raise ValueError("Starting backfield cards must be Off or On.")
    if type(plan.gadget_play) is not bool:  # beta 81 Q62
        raise ValueError("The gadget player on gadget plays must be Off or On.")
    if plan.gadget_play and not plan.depth_chart_rows and not isinstance(plan, (_ReleasedV09Update, _InstalledGadgetEdit)):
        # (The released v0.9 standard disc already carries the SPECIAL rows; its update checks them on the disc.)
        raise ValueError("The gadget player on gadget plays needs the SPECIAL depth chart rows (its GAD row).")
    if plan.gadget_play and plan.console_memory != 128:
        raise ValueError("The gadget player on gadget plays needs the 128 MB standard edition.")
    if type(plan.sportscenter_lineup) is not bool:
        raise ValueError("SportsCenter highlight lineups must be Off or On.")
    if type(plan.franchise_draft_clock) is not bool:  # b778-dr1
        raise ValueError("The franchise draft clock must be Off or On.")
    if type(plan.player_progress) is not bool:  # b778-pg2
        raise ValueError("The Player Progress screen must be Off or On.")
    if type(plan.player_progress_visible) is not bool:  # b778-pg3
        raise ValueError("The Player Progress row must be Off or On.")
    if type(plan.franchise_history) is not bool:  # b780 j23
        raise ValueError("Franchise history and records must be Off or On.")
    if type(plan.contract_college_guard) is not bool:  # b778-cr1
        raise ValueError("The Player Contracts college guard must be Off or On.")
    if type(plan.coach_career_fix) is not bool:  # b780 c1 (wired at b780-int)
        raise ValueError("The coach career counter fix must be Off or On.")
    if type(plan.history_pool) is not bool:  # b780 hist1
        raise ValueError("The career history pool fix must be Off or On.")
    _modern_numbers_level(plan)  # b81 modern numbers: refuses anything but None, True, False, "retail", "modern"
    if type(plan.load_user_team_guard) is not bool:  # b780 mc1
        raise ValueError("The Franchise load user-team guard must be Off or On.")
    if type(plan.save_list_type_guard) is not bool:  # b780 mc1
        raise ValueError("The boot save-list type guard must be Off or On.")
    if type(plan.show_block_guard) is not bool:  # b81 ot-crash
        raise ValueError("The show block guard must be Off or On.")
    if type(plan.edition_save_notes) is not bool:  # beta 81 review M1
        raise ValueError("The 64 MB save messages must be Off or On.")
    if type(plan.sim_cb_tackles) is not bool:  # b778-cb1
        raise ValueError("Cornerback tackle credit must be Off or On.")
    if type(plan.sim_stats) is not bool:  # b778-sim1
        raise ValueError("The franchise sim pace fix must be Off or On.")
    if type(plan.quick_long_release) is not bool:  # b780-c-release
        raise ValueError("Quicker deep and rollout throws must be Off or On.")
    if type(plan.option_defaults) is not bool:  # b779-df1
        raise ValueError("The SOFTDRINK default options must be Off or On.")
    if (type(plan.default_quarter_minutes) is not int or not 1 <= plan.default_quarter_minutes <= 15
            or type(plan.default_sim_quarter_minutes) is not int or not 3 <= plan.default_sim_quarter_minutes <= 15):
        raise ValueError("Default Quarter Length must be 1 to 15 minutes and default Sim. Quarter Length 3 to 15 minutes.")
    if type(plan.modern_clock_led) is not bool:  # b778-sd4
        raise ValueError("Modern clock digits must be Off or On.")
    if type(plan.standings_records) is not bool:  # b780-j1
        raise ValueError("Team Standings records must be Off or On.")
    if plan.hair_styles and plan.guardian_overlay:  # b775-hs1
        raise ValueError("Hair styles and the Guardian cap overlay cannot be combined yet: both grow the player models "
                         "and the overlay pins their retail positions. Turn one of them off.")
    for key, label in (("cpu_qb_zone_windows", "CPU QB respects zone defenders"),  # b776-ai2
                       ("cpu_qb_recheck", "CPU QB re-checks his read before throwing"),
                       ("cpu_qb_tiers", "CPU QB skill tiers"),  # b779-gp1
                       ("db_ball_play", "Defenders break on the thrown ball"),
                       ("db_dive_window", "Defenders leap only for balls they can reach"),  # b780-cv3
                       ("qb_accuracy", "Accurate short throws and throws on the run")):  # b777-qb3
        if type(getattr(plan, key)) is not bool:
            raise ValueError(f"{label} must be Off or On.")
    if type(plan.modern_fans) is not bool:  # b77-fr1
        raise ValueError("2026 fans must be Off or On.")
    if plan.team_number_scale:  # b776-ns1
        number_scale = _core_module("nfl2k5_team_number_scale")
        if number_scale is None:
            raise ValueError("The per-kit jersey number size needs nfl2k5_team_number_scale.")
        plan.team_number_scale = number_scale.normalize(plan.team_number_scale)
    elif not isinstance(plan.team_number_scale, dict):
        raise ValueError("Jersey number sizes must be an object of kit: scale.")
    if type(plan.modern_officials) is not bool:  # b77-rf1
        raise ValueError("2025-26 officials must be Off or On.")
    if (plan.kick_meter_2026 and plan.hires_pack and isinstance(plan.hires_families, (tuple, list))
            and "scorebug" in plan.hires_families):
        # The Hi-res scorebug family re-lays gamedata.iff around a larger score_buga (chunk 53), which moves the
        # three kick meter scenes (chunks 75 to 77) off the retail positions their pins name.
        raise ValueError("Kick meter (2026 ESPN style) and the Hi-res scorebug family cannot be combined: the Hi-res "
                         "scorebug re-lays GAMEDATA, which moves the kick meter scenes off their retail positions. "
                         "Select one.")
    plan = replace(plan, weather_plan=plan.weather_plan.strip())
    if type(plan.espn25_plan) is not str:
        raise ValueError("espn25_plan must be text: the path of a saved ESPN Anniversary plan, or empty")
    plan = replace(plan, espn25_plan=plan.espn25_plan.strip())
    if type(plan.espn25_rosters) is not bool:
        raise ValueError("espn25_rosters must be boolean")
    if type(plan.historic_rosters_2026) is not bool:
        raise ValueError("historic_rosters_2026 must be boolean")
    if plan.historic_rosters_2026:
        from . import nfl2k5_historic_rosters
        nfl2k5_historic_rosters.require_build_ready()
        if not plan.historic_teams_quick_game:
            raise ValueError('Historic season rosters require historic local Team Select')
    if plan.espn25_rosters and plan.espn25_plan:
        raise ValueError("Choose Historic moment rosters or a saved ESPN Anniversary plan, not both")
    if type(plan.espn25_era_rules) is not bool:
        raise ValueError("espn25_era_rules must be boolean")
    if type(plan.team_ratings) is not bool:
        raise ValueError("team_ratings must be boolean")
    if plan.team_ratings and not plan.position_pools:
        pools = _core_module("nfl2k5_position_pools")
        if pools is None or pools.status(_xbe_bytes(plan.source)) != "applied":
            raise ValueError("Modern team ratings require modern position pools")
    if type(plan.coach_ai) is not bool:
        raise ValueError("coach_ai must be boolean")
    if plan.coach_ai and not tt.is_disc_image(plan.source):
        raise ValueError("Automatic coach AI needs a disc image so profiles can match the final playbooks")
    if plan.historic_stock_books and plan.playbook_pair:
        raise ValueError("Stock historical books cannot be combined with separate offensive and defensive book selections")
    if plan.espn25_era_rules and not (plan.espn25_more_moments and plan.dynamic_kickoff and plan.defensive_try and plan.overtime):
        raise ValueError("Era rules require the expanded Anniversary collection, dynamic kickoff, defensive tries and modern overtime as the base")
    if type(plan.historic_stock_books) is not bool or type(plan.espn25_named_previews) is not bool:
        raise ValueError("historical book and preview options must be boolean")
    if plan.espn25_named_previews and not plan.espn25_more_moments:
        raise ValueError("Named Anniversary previews require the expanded Anniversary collection")
    if type(plan.espn25_more_moments) is not bool:
        raise ValueError("espn25_more_moments must be boolean")
    if plan.espn25_more_moments and plan.espn25_plan:
        raise ValueError("Choose the expanded Anniversary collection or a saved ESPN Anniversary plan, not both")
    tt._validate_lever_flags(plan.coverage_slider, plan.scramble_tuning, plan.flatter_deep_ball, plan.chop_block_toggle)
    if plan.flatter_deep_ball:
        if plan.arc or plan.realistic_flight or plan.arc_by_distance:
            raise ValueError("Flatter flight must be selected on its own; choose one flight option")
        plan = replace(plan, throw=True, max_deep_yards=plan.max_deep_yards if plan.throw else 80.0)
    if plan.throw:
        tt.TuningSettings(plan.max_deep_yards, plan.arc,
                          plan.realistic_flight, plan.arc_by_distance).validated()
    uniform_choice_mode(plan.uniform_choice)
    if type(plan.team_sleeves) is not bool:
        raise ValueError("team_sleeves must be boolean")
    if plan.team_sleeves and not tt.is_disc_image(plan.source):
        raise ValueError("Team-coloured sleeves need a disc image (the sleeve textures live in the uniform packages)")
    if plan.team_sleeves and _core_module("nfl2k5_team_sleeves") is None:
        raise ValueError("The team-coloured sleeves writer is not available in this installation")
    if type(plan.hires_pack) is not bool:
        raise ValueError("hires_pack must be boolean")
    if type(plan.hires_scale) is not int or plan.hires_scale not in (1, 2):
        raise ValueError("hires_scale must be the integer 1 or 2")
    if not isinstance(plan.hires_folder, str) or not isinstance(plan.hires_target, str):
        raise ValueError("Hi-res folder and target must be text")
    if plan.scorebug_watermark not in ("auto", "mnf", "off"):
        raise ValueError("ESPN watermark must be auto, mnf or off")
    if not isinstance(plan.scorebug_folder, str):
        raise ValueError("The scorebar artwork folder must be text")
    plan = replace(plan, scorebug_folder=plan.scorebug_folder.strip())
    if plan.scorebug or plan.scorebug_runtime:
        from .runtime_dependencies import require_numpy
        require_numpy("Scorebug build")
    if plan.scorebug_folder:
        if not plan.scorebug:
            raise ValueError("A scorebar artwork folder needs the ESPN scorebar option")
        if plan.scorebug_runtime:
            sprite = _core_module("nfl2k5_scorebug_sprite")
            if sprite is None:
                raise ValueError("The sprite scorebug compiler is missing; update this installation")
            sprite.compile_folder(plan.scorebug_folder,watermark=plan.scorebug_watermark)
        if not tt.is_disc_image(plan.source):
            raise ValueError("A scorebar artwork folder needs a disc image source")
    if not isinstance(plan.hires_families, (tuple, list)) or any(type(x) is not str for x in plan.hires_families):
        raise ValueError("Hi-res families must be a list of family names")
    families = tuple(plan.hires_families)
    hires_module = _core_module("nfl2k5_hires_pack")
    known_families = set(hires_module.FAMILIES) if hires_module is not None else set(families)
    if len(set(families)) != len(families) or set(families) - known_families:
        raise ValueError("Unknown or duplicate Hi-res family selection")
    if plan.hires_pack and hires_module is None:
        raise ValueError("The Hi-res pack is not available in this installation")
    if plan.team_sleeves and plan.hires_pack and "jerseys" in families:
        # The Hi-res jerseys family pins the complete 768-byte player texture binding table; row 36's
        # context-first word is exactly what the sleeve change edits, so the two cannot both be checked.
        raise ValueError("Team-coloured sleeves change the player texture binding table that the Hi-res "
                         "jerseys family pins; turn one of the two options off")
    if plan.number_kerning and plan.hires_pack and "numbers" in families:
        raise ValueError(HIRES_NUMBERS_KERNING)                  # b81 L2 (as in _option_rule_problems)
    if ((plan.modern_practice_field_team_logo and plan.modern_practice_field) or r62.get("team_logo_swap")) \
            and plan.hires_pack and "field_logos" in families:
        raise ValueError(HIRES_FIELD_LOGOS_TEAM_LOGO)            # also a direct caller's r62 team_logo_swap
    if plan.season_2026 is True and plan.hires_pack and "stock_fields" in families:
        raise ValueError(HIRES_STOCK_FIELDS_SEASON)              # b81 L4 (as in _option_rule_problems)
    if plan.classic_teams is True and plan.historic_teams_quick_game is True and plan.hires_pack and "stock_fields" in families:
        raise ValueError(HIRES_STOCK_FIELDS_CLASSIC)             # b81 L5 (as in _option_rule_problems)
    if plan.modern_surfaces is True and plan.hires_pack and "stock_fields" in families:
        raise ValueError(HIRES_STOCK_FIELDS_SURFACES)            # b81 L5
    if plan.hires_pack and not families:
        raise ValueError("Select at least one Hi-res family")
    plan = replace(plan, hires_families=families)
    if plan.coach_ai:
        plan = replace(plan, cpu_money_downs="modern2", xbe_space=True)
    legacy_disabled = momentum_on and plan.accel_ramp
    if momentum_on:
        plan = replace(plan, accel_ramp=False)
    if (momentum_on or plan.read_option_runtime or plan.guardian_overlay or plan.my_career or plan.screen_hooks or plan.coverage_trail or plan.franchise_edit_player or plan.cpu_money_downs != "retail" or plan.accelerated_clock or plan.coin_defer or plan.decided_clock or plan.cpu_scrambles == "modern" or plan.weekly_prep or plan.weekly_prep_cpu or plan.weekly_prep_remember or plan.coach_ai or plan.playbook_pair or plan.deep_zone_facing or plan.deep_zone_bail or plan.reserves_16 or plan.created_teams_extra or plan.defensive_try or plan.zone_drop_cap or plan.all_stadiums or plan.coverage_slider or plan.scramble_tuning
            or plan.music_shuffle or plan.practice_squad_screen or plan.abilities or plan.qb_spy or plan.calendar_engine or plan.franchise_autosave
            or plan.historic_teams_quick_game or plan.espn25_more_moments or plan.historic_stock_books or plan.espn25_era_rules or plan.k128_memory or plan.letter_grades or plan.honors_page):
        plan = replace(plan, xbe_space=True)
    if plan.franchise_edit_player:
        plan = replace(plan, position_row=True, xbe_space=True)
    if plan.weekly_prep_cpu or plan.weekly_prep_remember:
        plan = replace(plan, weekly_prep=True, xbe_space=True)
    if plan.my_career and plan.my_career_setup is None:
        plan = replace(plan, draft_ai=True, depth_locks=True)  # generic MyCareer (M3 draft) reuses the draft-AI implementation
    if plan.my_career and plan.my_career_setup:
        # Tiered prepared careers carry initial rank/side locks. Keep those
        # locks through native depth sorting; ordinary creation is unchanged.
        if struct.unpack_from("<I", r62["my_career_setup"], 212)[0]:
            plan = replace(plan, depth_locks=True)
    if type(plan.deep_zone_bail_calls) not in (tuple, list) or plan.deep_zone_bail_calls:
        raise ValueError("Press corner bail authoring calls are not staged by this build; leave deep_zone_bail_calls empty "
                         "(the runtime bail option serves an already authored press call)")
    if plan.deep_zone_facing or plan.deep_zone_bail:
        plan = replace(plan, xbe_space=True)
    if plan.scorebug_runtime:
        plan = replace(plan, scorebug=True, xbe_space=True)
    if plan.kickoff_relocated:
        plan = replace(plan, xbe_space=True, dynamic_kickoff=True)
    if plan.dynamic_kickoff:
        # record the effective dependencies in the recipe: the modern spots, never the power-only variant, the line-up
        plan = replace(plan, kick_rules=True, kick_power=False, kickoff_alignment=True)
    source, target = require_build_source(plan.source), platform_compat.io_path(plan.target)
    if platform_compat.paths_alias(target, source):
        raise ValueError("target must not be the source")
    if target.exists() and not plan.overwrite:
        raise FileExistsError(f"{target} exists")
    receipt: dict[str, Any] = {"plan": plan.to_recipe(), "steps": [], "source": str(source), "target": str(target)}
    if qb_floor_note:
        receipt["user_notes"] = [qb_floor_note]
    receipt["seven_on_seven_opt_in_ignored"] = seven_held
    receipt["legacy_accel_ramp_disabled_by_momentum_profile"] = bool(legacy_disabled)
    is_image = tt.is_disc_image(source)
    # coordinator 12/10: the first checks ran 7-35 minutes with no progress line, and Cancel waited for the first line
    # after them. One line per group of checks (n of m); the Studio's progress sink raises BuildCancelled on Cancel.
    progress("Checks before the build (1 of 14): the playbook packs", 1, 14)  # coordinator 12/10: progress and Cancel
    if plan.playbook_packs and is_image:
        # First, while it costs seconds: the checks below run for minutes before the packs are installed.
        check_playbook_pack_fit(source, plan.playbook_packs, progress)
    try:
        installed_xbe = _xbe_bytes(source)
    except (OSError, ValueError):
        # The selected writer owns malformed/missing executable refusal.
        installed_xbe = None
    if sim_qb_only:
        if is_image and installed_xbe is not None and _edit_installed_sim_qb(
                plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                consume=_consume_source, reference=_retail_source or source):
            return receipt
        raise ValueError("A single-setting disc update needs a built 128 MB disc with a supported version of simulated season realism.")
    if helmet_sides_only:
        if not (is_image and installed_xbe is not None):
            raise ValueError("Helmet side numbers edit a built 128 MB standard disc image.")
        _edit_installed_helmet_sides(plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                                     consume=_consume_source, reference=_retail_source or source)
        return receipt
    if modern_numbers_only:
        if not (is_image and installed_xbe is not None):
            raise ValueError("Modern jersey numbers edit a built disc image.")
        _edit_installed_modern_numbers(plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                                       consume=_consume_source, reference=_retail_source or source)
        return receipt
    if gadget_only:
        if not (is_image and installed_xbe is not None):
            raise ValueError("The gadget player on gadget plays edits a built 128 MB standard disc image.")
        _edit_installed_gadget(plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                               consume=_consume_source, reference=_retail_source or source)
        return receipt
    if team_building_only:
        if not (is_image and installed_xbe is not None):
            raise ValueError("CPU team building edits a built 128 MB standard disc image.")
        _edit_installed_team_building(plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                                      consume=_consume_source, reference=_retail_source or source)
        return receipt
    if cpu_decisions_only:
        if not (is_image and installed_xbe is not None):
            raise ValueError("Updating CPU decisions edits a built 128 MB standard disc image.")
        _edit_installed_cpu_decisions(plan, source, target, installed_xbe, receipt, progress, preflight=_preflight_only,
                                      consume=_consume_source, reference=_retail_source or source)
        return receipt
    retire_holder = installed_xbe is not None and tt.punter_holder_patch.build_status(installed_xbe) == "previous"
    holder_inherited = None
    progress("Checks before the build (2 of 14): the game executable and its installed options", 2, 14)  # coordinator 12/10: progress and Cancel
    if plan.punter_holder and is_image:
        records = _core_module("nfl2k5_roster_records")
        holder_inherited = tt.punter_holder_patch.inherited_holder_ids(records.load_image(source))
    retire_seven = False
    if not SEVEN_ON_SEVEN_RELEASED and installed_xbe is not None:
        seven = tt.seven_on_seven_patch
        # Recognize any installed span, then demand a complete, digest-valid
        # installation before copying. This also refuses mixed old installs.
        try:
            retire_seven = any(installed_xbe[off:off + len(after)] == after
                               for _label, off, _before, after in seven._located(installed_xbe))
        except (ValueError, struct.error):
            # As above, malformed executable refusal belongs to the selected
            # writer; retirement must not mask unrelated plan preflight errors.
            retire_seven = False
        if retire_seven:
            seven.remove(installed_xbe)
    if r62.get("anniversary_kickoff") is None:
        r62["anniversary_kickoff"] = _anniversary_kickoff_wanted(plan, is_image)
    if r62["anniversary_kickoff"]:
        if not (plan.dynamic_kickoff and is_image):
            raise ValueError("The 25th Anniversary retail kickoff gate needs the dynamic kickoff and a disc image")
        gate = tt.anniversary_kickoff_patch
        try:
            # A source whose executable already carries the gate keeps its tables (a rebuild over a built disc);
            # otherwise the retail Kickoff/Kick Return records and return chains are read once from the source
            # (never distributed).
            tables = gate.installed_tables(installed_xbe) if installed_xbe is not None else None
            r62["anniversary_kickoff_tables"] = tables if tables is not None else gate.disc_tables(source)
        except Exception as exc:  # noqa: BLE001 - a source without retail special-teams data builds as before
            # e.g. a built disc as the source (its return plays already carry the 2026 chains): the 25th Anniversary
            # then keeps the 2026 kickoff, exactly as before this gate existed, and the receipt says why.
            r62["anniversary_kickoff"], r62["anniversary_kickoff_tables"] = False, None
            receipt["anniversary_kickoff"] = {"status": "skipped", "reason": f"{type(exc).__name__}: {exc}"}
            progress(f"25th Anniversary retail kickoff not installed: {exc}", 0, 0)
    if r62.get("widescreen_menus") is None:
        r62["widescreen_menus"] = _widescreen_menus_wanted(plan, is_image)
    if r62.get("team_logo_swap") is None:
        r62["team_logo_swap"] = _team_logo_swap_wanted(plan, is_image)
    if r62.get("period_goalposts") is None:
        r62["period_goalposts"] = _period_goalposts_wanted(plan, is_image)
    if plan.modern_practice_field_team_logo and not r62["team_logo_swap"]:
        raise ValueError("The practicing team's logo at midfield needs the Modern practice facility on a disc image.")
    if plan.kickoff_return_blocking and not r62.get("anniversary_kickoff"):
        # E1 lives in the 25th Anniversary gate's allocation: the dynamic kickoff on a disc image from a retail source.
        raise ValueError("Return blockers claiming distinct men need the dynamic kickoff on a disc image built from "
                         "the retail disc (the rule rides with the 25th Anniversary kickoff gate)")
    if installed_xbe is not None:
        if plan.k128_memory and not r62["sim_qb_standard"]:
            r62["sim_qb_standard"] = tt._has_qb_reservation(installed_xbe)
        tt._check_installed_runtime_settings(installed_xbe, r62)
    if (plan.xbe_space or plan.kickoff_relocated) and not is_image:
        raise ValueError("experimental extra patch space needs a disc image")
    naming_digest = None
    if plan.modern_naming and not is_image:
        raise ValueError("Modern mode names need a disc image")
    if is_image:
        naming_digest = tt._naming_source_preflight(source, plan.modern_naming)
    progress("Checks before the build (3 of 14): intro movies and Hi-res art", 3, 14)  # coordinator 12/10: progress and Cancel
    if plan.trim_intro_videos:
        if not is_image:
            raise ValueError("Trim intro videos needs a disc image")
        intro = _core_module("nfl2k5_intro_videos")
        if intro is None:
            raise RuntimeError("Trim intro videos is unavailable in this build")
        intro.plan(source)
    if plan.crib_reclaim:
        if not is_image:
            raise ValueError("Crib movie cut needs a disc image")
        tt.crib_reclaim_patch.plan(source)
    if plan.custom_intro:
        if not is_image:
            raise ValueError("Custom intro video needs a disc image")
        custom_intro = _core_module("nfl2k5_custom_intro")
        if custom_intro is None:
            raise RuntimeError("Custom intro video is unavailable in this build")
        custom_intro.preflight(source, plan.custom_intro)
    if plan.hires_pack:
        if plan.hires_target != "xemu-64":
            raise ValueError("128 MiB support has not been proved")
        if not is_image:
            raise ValueError("Hi-res packs need a disc image")
        hires = _core_module("nfl2k5_hires_pack")
        if hires is None:
            raise RuntimeError("Hi-res packs are unavailable in this build")
        receipt["hires_budget"] = hires.preflight_budget(plan.hires_folder, scale=plan.hires_scale,
                                                       target=plan.hires_target, families=plan.hires_families)
        preview = hires.inspect_image(source, plan.hires_folder, scale=plan.hires_scale, target=plan.hires_target,
                                      families=plan.hires_families)
        if any(row["family"] == "scorebug" for row in preview["assets"]) and (plan.scorebug or plan.scorebug_runtime):
            raise ValueError("The Hi-res scorebug conflicts with the ESPN scorebar or scorebug effects; select one")
        if any(row["family"] == "scorebug" for row in preview["assets"]) and plan.indicator_names_style == "scorebug":
            raise ValueError(HIRES_SCOREBUG_NAME_LABEL)          # b81 L5: same folder condition as the line above
        receipt["hires_preflight"] = preview
    if plan.scorebug and not plan.scorebug_runtime and tt.is_disc_image(source):
        # beta 62: check every template PNG, its palette, the fixed-span fit and the source identity
        # before a multi-gigabyte copy; the output-side transaction preflights again on the composed bytes.
        # Plan-level refusals such as the Hi-res scorebug conflict come first; this one parses the image.
        scorebar = _core_module("nfl2k5_scorebug_ingame")
        if scorebar is not None and hasattr(scorebar, "image_plan"):
            with open(source, "rb") as stream:
                scorebar.image_plan(stream.fileno(), os.fstat(stream.fileno()).st_size,
                                    scorebug_folder=plan.scorebug_folder or None)

    progress("Checks before the build (4 of 14): historic rosters and Anniversary moments", 4, 14)  # coordinator 12/10: progress and Cancel
    if plan.espn25_rosters:
        if not is_image:
            raise ValueError("Historic moment rosters need a disc image")
        # e1 (2026-09-23): One-pool positions no longer conflict. The pools step reclassifies the historic ROSTs
        # before the final roster pass, and that pass compiles onto the reclassified layout (pinned per resource).
        module = _core_module("nfl2k5_espn25_rosters")
        if module is None:
            raise RuntimeError("Historic moment rosters are unavailable in this build")
        module.require_build_ready()
        _, roster_preview = module.apply(module.read_resources(source))
        receipt["espn25_rosters_preflight"] = roster_preview
    if is_image and (plan.espn25_rosters or plan.espn25_more_moments or (plan.classic_teams and plan.historic_teams_quick_game)):
        # b776-fs1: every moment face scan must read from this retail source and fit its unused head id.
        scans_module = _core_module("nfl2k5_moment_scans")
        if scans_module is None:
            raise RuntimeError("The moment face scans module is unavailable in this build")
        # b776-disc2: in a project build `source` is the project-built image (2026 faces already written), so read the
        # user's retail game here, as the moment_scans step does.
        scans_retail = source if _retail_source is None else _retail_source
        planned = scans_module.plan(scans_retail, scans_retail, photos=frozenset())
        receipt["moment_scans_preflight"] = {"spans": len(planned), "pairs": len(scans_module.load())}
    if is_image and not plan.keep_washington_redskins:
        _refuse_to_convert_a_kept_disc(source)
    progress("Checks before the build (5 of 14): team names, music and Guardian caps", 5, 14)  # coordinator 12/10: progress and Cancel
    if plan.team_names_2026:
        names = _core_module("nfl2k5_team_names_2026")
        if names is None:
            raise RuntimeError("The 2026 team-name module is unavailable")
        if not is_image:
            raise ValueError("2026 team names need a disc image; existing saves keep their names")
        if names.image_status(source, keep_washington=plan.keep_washington_redskins) not in ("retail", "applied"):
            raise ValueError("2026 team names need the original names or this exact grouped patch")
        if names.xbe_status(_xbe_bytes(source), keep_washington=plan.keep_washington_redskins) not in ("retail", "applied"):
            raise ValueError("2026 team names need the original team lookups in default.xbe or this exact patch")
    if plan.music_library:
        if not is_image:
            raise ValueError("Music libraries need a disc image")
        library = _core_module("nfl2k5_music_banks")
        library.plan(source, plan.music_library)  # refuse missing assets before any ordinary writes
    if plan.screen_timing is not None and not is_image:
        raise ValueError("screen timing needs a disc image (the timing lives in PLAY resources)")
    if plan.guardian_cap:
        cap = _core_module("nfl2k5_guardian_cap")
        if cap is None:
            raise RuntimeError("Guardian caps are not available in this build")
        if not is_image or cap.image_status(source) not in {"retail", "applied"}:
            raise ValueError("Guardian caps need a disc image with the original player models and Detroit away helmet, or this exact cap trial.")
    if plan.scorebug and not is_image:
        raise ValueError("the ESPN scorebug needs a disc image (the mesh lives in the field pack)")
    if plan.position_pools and not is_image:
        raise ValueError("one-pool positions need a disc image (playbooks and rosters live on the disc)")
    if plan.season_2026 and not is_image:
        raise ValueError("the 2026 season needs a disc image (the schedule template lives in pack 0)")
    if plan.kickoff_alignment and not is_image:
        raise ValueError("the dynamic-kickoff alignment needs a disc image (the formations live in the playbooks)")
    if plan.seven_on_seven and not is_image:
        raise ValueError("7-on-7 practice needs a disc image (the 7-on-7 sets live in the practice playbook)")
    if plan.team_history and not is_image:
        raise ValueError("the team history needs a disc image (the roster template lives in pack 0)")
    if plan.career_stats and not is_image:
        raise ValueError("career stats need a disc image (the roster template lives in pack 0)")
    if plan.honors_history and not is_image:
        raise ValueError("the award history needs a disc image (the roster template lives in pack 0)")
    if plan.prospect_names and not is_image:
        raise ValueError("modern prospect names need a disc image (the name pool lives in the roster template in pack 0)")
    if plan.player_tags and not is_image:
        raise ValueError("star tags need a disc image (the roster records live in pack 0)")
    if plan.roster_edits and not is_image:
        raise ValueError("roster edits need a disc image (the roster records live in pack 0)")
    if plan.roster_edits and not plan.position_pools:
        # fx1 (review pr67 #3): this refusal was only reached after every image writer had run
        records = _core_module("nfl2k5_roster_records")
        if records is not None and "roster_refresh" in records.read_edits(Path(plan.roster_edits)):
            raise ValueError("Dated roster refresh requires modern position pools")
    progress("Checks before the build (6 of 14): roster edits and coaching staff", 6, 14)  # coordinator 12/10: progress and Cancel
    staff_plan = _coach_staff_plan(plan, source) if plan.roster_edits and is_image else None
    loaded_espn25_plan = None
    if plan.espn25_plan:
        espn = _core_module("nfl2k5_espn25_scenarios")
        if espn is None:
            raise RuntimeError("the ESPN Anniversary module is not available in this build")
        if not is_image:
            raise ValueError("ESPN Anniversary edits need a disc image (the scenarios and historic rosters live in pack 0)")
        if plan.reserves_16 or plan.created_teams_extra:
            # the plan pins the current (retail) main-roster wrapper geometry; the version-18 arena
            # growth rewrites it, so the two are refused together rather than resolved by guesswork
            raise ValueError("ESPN Anniversary edits cannot be combined with the roster arena growth "
                             "(16 reserves or extra created teams): the plan pins the current main roster geometry")
        if plan.position_pools:
            # the pool reclassify recodes every historic ROST too; this editor reads historic positions
            # as retail only, so a conflicting recode is refused instead of reinterpreted
            raise ValueError("ESPN Anniversary edits cannot be combined with the merged position pools: "
                             "the reclassify recodes the shared historic rosters this plan pins")
        espn_path = Path(plan.espn25_plan)
        if not espn_path.is_file():
            raise ValueError(f"the ESPN Anniversary plan is missing: {espn_path}")
        try:
            # loaded exactly once (bounded, duplicate-key-rejecting reader); the detached value is
            # kept for the final pass, and the plan is resolved against the source before any copy
            loaded_espn25_plan = espn.read_json(espn_path)
            progress("Checking the ESPN Anniversary plan against the source", 0, 0)
            espn.resolve_plan(espn.Catalog.load(source), loaded_espn25_plan)
        except ValueError as exc:
            raise ValueError(f"ESPN Anniversary plan refused: {exc}. Re-author the plan in Rosters > ESPN "
                             "Anniversary against this source (its scenario text and historic rosters must "
                             "match the plan)") from exc
    loaded_weather_plan = None
    progress("Checks before the build (7 of 14): weather and colour", 7, 14)  # coordinator 12/10: progress and Cancel
    if plan.weather_plan:
        weather = _core_module("nfl2k5_weather")
        if weather is None:
            raise ValueError("Climate editing is not included in this release. Turn it off or install a complete release.")
        if not is_image:
            raise ValueError("Climate edits need a full game disc. Choose your disc instead of default.xbe.")
        if plan.reserves_16 or plan.created_teams_extra:
            raise ValueError("Climate edits support the version-17 roster table. Turn off 16 reserves and extra created teams, then build again.")
        try:
            loaded_weather_plan = weather.read_json(Path(plan.weather_plan))
            if not isinstance(loaded_weather_plan, dict) or not loaded_weather_plan.get("changes"):
                raise ValueError("The saved plan has no climate changes")
            progress("Checking saved climate edits against the source", 0, 0)
            weather.apply(weather.load_resource(source), loaded_weather_plan)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Climate edits cannot be used: {exc}. Open Weather editor on this source and save the edits again.") from exc
    if plan.weather_haze:
        haze = _core_module("nfl2k5_weather_haze")
        if haze is None or haze.status(_xbe_bytes(source)) not in ("retail", "applied"):
            raise ValueError("The dry-weather haze reader is not recognized. Turn this option off or rebuild from a supported USA source.")
    if plan.number_kerning:  # b76-k2
        kerning = _core_module("nfl2k5_number_kerning")
        if kerning is None or kerning.status(_xbe_bytes(source)) not in ("retail", "applied"):
            raise ValueError("The jersey number binder is not recognized. Turn number kerning off or rebuild from a supported USA source.")
    if plan.modern_color:
        modern = _core_module("nfl2k5_modern_color")
        if modern is None or not is_image:
            raise ValueError("Modern colour and lighting needs a disc image (the stadium bundles live in the archive packs).")
        previous_colour = modern.read_image_receipt(source)
        previous_settings = previous_colour["settings"] if previous_colour else None
        if modern.xbe_status(_xbe_bytes(source), previous_settings) not in ("retail", "applied", "applied (custom)"):
            raise ValueError("The light rigs are not recognized. Choose the original retail source.")
        progress("Checking the stadium bundles for Colour & lighting", 0, 0)
        modern.check_image_request(source, plan.modern_color_settings, receipt=previous_colour)
    elif is_image:
        modern = _core_module("nfl2k5_modern_color")
        if modern is not None:
            previous_colour = modern.read_image_receipt(source)
            previous_settings = previous_colour["settings"] if previous_colour else None
            try:
                source_colour_state = modern.xbe_status(_xbe_bytes(source), previous_settings)
            except (OSError, ValueError):
                source_colour_state = "unknown"
            if previous_colour is not None or source_colour_state == "applied":
                raise ValueError("This disc already has a colour grade. Choose the original retail disc as the source to turn it off or reset it.")
    progress("Checks before the build (8 of 14): stadium art", 8, 14)  # coordinator 12/10: progress and Cancel
    if plan.modern_arrowhead:
        arrowhead = _core_module("nfl2k5_modern_arrowhead")
        if arrowhead is None or not is_image:
            raise ValueError("Modern Arrowhead needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Arrowhead packages", 0, 0)
        try:
            arrowhead_state = arrowhead.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern Arrowhead cannot read the stadium packages: {exc}") from exc
        if arrowhead_state not in ("retail", "applied"):
            raise ValueError("The Arrowhead packages are not the supported retail or already-modern set. Turn Modern Arrowhead off or rebuild from a supported USA source.")
    if plan.modern_metlife:
        metlife = _core_module("nfl2k5_modern_metlife")
        if metlife is None or not is_image:
            raise ValueError("Modern MetLife Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Giants Stadium and Jets Stadium packages", 0, 0)
        try:
            metlife_state = metlife.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern MetLife Stadium cannot read the stadium packages: {exc}") from exc
        if metlife_state not in ("retail", "applied"):
            raise ValueError("The Giants Stadium and Jets Stadium packages are not the supported retail or already-MetLife set. Turn Modern MetLife Stadium off or rebuild from a supported USA source.")
    if plan.modern_venues_2026:
        venues26 = _core_module("nfl2k5_modern_venues_2026")
        if venues26 is None or not is_image:
            raise ValueError("2026 venue art needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the 2026 venue art and the home stadium packages", 0, 0)
        try:
            venues26.check_request(source, plan.modern_venues_2026, modern_arrowhead=plan.modern_arrowhead,
                                   sofi=plan.modern_sofi, highmark=plan.modern_highmark, att=plan.modern_att,
                                   levis=plan.modern_levis, allegiant=plan.modern_allegiant,
                                   mercedes_benz=plan.modern_mercedes_benz,
                                   usbank=plan.modern_usbank,
                                   lucas_oil=plan.modern_lucas_oil, state_farm=plan.modern_state_farm,
                                   hard_rock=plan.modern_hard_rock, gillette=plan.modern_gillette,
                                   lambeau=plan.modern_lambeau, everbank=plan.modern_everbank,
                                   keep_washington=plan.keep_washington_redskins)
        except (OSError, ValueError) as exc:
            raise ValueError(f"2026 venue art: {exc}") from exc
    if plan.modern_metlife_model:
        # b76-u5: the model is written over the skin's stadium scene, so the skin runs first in the same build
        # (or the source already carries it).
        metlife_model = _core_module("nfl2k5_metlife_model")
        if metlife_model is None or not is_image:
            raise ValueError("Modern MetLife model needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the MetLife model's packages", 0, 0)
        try:
            model_state = metlife_model.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern MetLife model cannot read the stadium packages: {exc}") from exc
        if model_state == "retail" and not plan.modern_metlife:
            raise ValueError("Modern MetLife model needs Modern MetLife Stadium in the same build.")
        if model_state not in ("retail", "skin", "applied"):
            raise ValueError("The Giants and Jets packages are not a supported retail, MetLife or MetLife model set. Turn Modern MetLife model off or rebuild from a supported USA source.")
    progress("Checks before the build (9 of 14): helmets", 9, 14)  # coordinator 12/10: progress and Cancel
    if plan.modern_helmets:
        # b76-hm: same-size writes in the common player group (outer 3) and the historic team files; the Guardian
        # overlay may be on the source already or come in the same build (the two edits commute).
        helmets = _core_module("nfl2k5_modern_helmets")
        if helmets is None or not is_image:
            raise ValueError("Modern helmets needs a disc image (the player models live in the archive packs).")
        progress("Checking the player models for Modern helmets", 0, 0)
        helmets_state = helmets.image_status(source)
        if helmets_state not in ("retail", "applied"):
            raise ValueError("The player models are not a supported retail, Modern helmets or Guardian overlay set. "
                             "Turn Modern helmets off or rebuild from a supported USA source.")
    if plan.modern_sofi:
        # b76-u6: SoFi Stadium writes the Rams and Chargers packages whole (field, stadium, cameras) and their two
        # stadium rows; the 2026 venue art leaves those two venues to it.
        sofi = _core_module("nfl2k5_sofi_model")
        if sofi is None or not is_image:
            raise ValueError("SoFi Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Rams and Chargers stadium packages", 0, 0)
        try:
            sofi.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"SoFi Stadium: {exc}") from exc
    if plan.modern_highmark:
        # b76-st: Highmark Stadium writes the Bills' nine packages whole (field, stadium, cameras, cityscape) and the
        # s03 stadium row; the 2026 venue art leaves s03 to it and lends it the Bills' field art from its folder.
        highmark = _core_module("nfl2k5_highmark_model")
        if highmark is None or not is_image:
            raise ValueError("Highmark Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Bills' stadium packages", 0, 0)
        try:
            highmark.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Highmark Stadium: {exc}") from exc
    if plan.modern_att:
        # b76-st2: AT&T Stadium writes the Cowboys' nine packages whole (field, stadium, cameras) and the s07 stadium
        # row; the 2026 venue art leaves s07 to it and lends it the Cowboys' field art from its folder.
        att = _core_module("nfl2k5_att_model")
        if att is None or not is_image:
            raise ValueError("AT&T Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Cowboys' stadium packages", 0, 0)
        try:
            att.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"AT&T Stadium: {exc}") from exc
    if plan.modern_levis:
        # b76-st2: Levi's Stadium writes the 49ers' nine packages whole (field, collapsed cityscape, stadium, cameras)
        # and the s25 stadium row; the 2026 venue art leaves s25 to it and lends it the 49ers' field art from its folder.
        levis = _core_module("nfl2k5_levis_model")
        if levis is None or not is_image:
            raise ValueError("Levi's Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the 49ers' stadium packages", 0, 0)
        try:
            levis.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Levi's Stadium: {exc}") from exc
    if plan.modern_allegiant:
        # b76-st2: Allegiant Stadium writes the Raiders' nine packages whole (field, collapsed cityscape, stadium, cameras)
        # and the s20 stadium row; the 2026 venue art leaves s20 to it and lends it the Raiders' field art.
        allegiant = _core_module("nfl2k5_allegiant_model")
        if allegiant is None or not is_image:
            raise ValueError("Allegiant Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Raiders' stadium packages", 0, 0)
        try:
            allegiant.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Allegiant Stadium: {exc}") from exc
    if plan.modern_mercedes_benz:
        # b76-st2: Mercedes-Benz Stadium writes the Falcons' nine packages whole (field, stadium, cameras)
        # and the s01 stadium row; the 2026 venue art leaves s01 to it and lends it the Falcons' field art.
        mercedes_benz = _core_module("nfl2k5_mercedes_benz_model")
        if mercedes_benz is None or not is_image:
            raise ValueError("Mercedes-Benz Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Falcons' stadium packages", 0, 0)
        try:
            mercedes_benz.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Mercedes-Benz Stadium: {exc}") from exc
    if plan.modern_usbank:
        # b76-st3: U.S. Bank Stadium writes the Vikings' nine packages whole (field, stadium, cameras) and the s15
        # stadium row; the 2026 venue art leaves s15 to it and lends it the Vikings' field art from its folder.
        usbank = _core_module("nfl2k5_usbank_model")
        if usbank is None or not is_image:
            raise ValueError("U.S. Bank Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Vikings' stadium packages", 0, 0)
        try:
            usbank.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"U.S. Bank Stadium: {exc}") from exc
    if plan.modern_lucas_oil:
        # b76-st3: Lucas Oil Stadium writes the Colts' nine packages whole (field, stadium, cameras) and the s11 stadium
        # row; the 2026 venue art leaves s11 to it and lends it the Colts' field art from its folder.
        lucas_oil = _core_module("nfl2k5_lucas_oil_model")
        if lucas_oil is None or not is_image:
            raise ValueError("Lucas Oil Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Colts' stadium packages", 0, 0)
        try:
            lucas_oil.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Lucas Oil Stadium: {exc}") from exc
    if plan.modern_state_farm:
        # b76-st3: State Farm Stadium writes the Cardinals' nine packages whole (field, collapsed cityscape, stadium,
        # cameras) and the s00 stadium row; the 2026 venue art leaves s00 to it and lends it the Cardinals' field art.
        state_farm = _core_module("nfl2k5_state_farm_model")
        if state_farm is None or not is_image:
            raise ValueError("State Farm Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Cardinals' stadium packages", 0, 0)
        try:
            state_farm.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"State Farm Stadium: {exc}") from exc
    if plan.modern_hard_rock:
        # b76-st4: Hard Rock Stadium writes the Dolphins' nine packages whole (field, collapsed cityscape, stadium,
        # cameras) and the s14 stadium row; the 2026 venue art leaves s14 to it and lends it the Dolphins' field art.
        hard_rock = _core_module("nfl2k5_hard_rock_model")
        if hard_rock is None or not is_image:
            raise ValueError("Hard Rock Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Dolphins' stadium packages", 0, 0)
        try:
            hard_rock.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Hard Rock Stadium: {exc}") from exc
    if plan.modern_gillette:
        # b76-st4: Gillette Stadium writes the Patriots' nine packages whole (field, collapsed cityscape, stadium,
        # cameras) and the s16 stadium row; the 2026 venue art leaves s16 to it and lends it the Patriots' field art.
        gillette = _core_module("nfl2k5_gillette_model")
        if gillette is None or not is_image:
            raise ValueError("Gillette Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Patriots' stadium packages", 0, 0)
        try:
            gillette.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Gillette Stadium: {exc}") from exc
    if plan.modern_lambeau:
        # b76-st4: Lambeau Field writes the Packers' nine packages whole (field, collapsed cityscape, stadium,
        # cameras) and the s10 stadium row; the 2026 venue art leaves s10 to it and lends it the Packers' field art.
        lambeau = _core_module("nfl2k5_lambeau_model")
        if lambeau is None or not is_image:
            raise ValueError("Lambeau Field needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Packers' stadium packages", 0, 0)
        try:
            lambeau.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Lambeau Field: {exc}") from exc
    if plan.modern_everbank:
        # b76-st4: EverBank Stadium writes the Jaguars' nine packages whole (field, collapsed cityscape, stadium,
        # cameras) and the s12 stadium row; the 2026 venue art leaves s12 to it and lends it the Jaguars' field art.
        everbank = _core_module("nfl2k5_everbank_model")
        if everbank is None or not is_image:
            raise ValueError("EverBank Stadium needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the Jaguars' stadium packages", 0, 0)
        try:
            everbank.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"EverBank Stadium: {exc}") from exc
    if plan.modern_board_kit:
        # b76-st5: the modern stadium boards renovate the stadium scenes of the teams still in their 2004 buildings
        board_kit = _core_module("nfl2k5_board_kit")
        if board_kit is None or not is_image:
            raise ValueError("Modern stadium boards need a disc image (the stadium packages live in the archive packs).")
        progress("Checking the renovated stadiums' packages", 0, 0)
        try:
            board_kit.check_request(source, **_board_kit_options(plan))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern stadium boards: {exc}") from exc
    if plan.modern_practice_field:
        # b76-pf: the practice facility writes the nine practice field packages (s32): the field, the detail normal and
        # divots, the collapsed cityscape, the stadium and camera stretch; the row stays retail.
        practice = _core_module("nfl2k5_practice_field_model")
        if practice is None or not is_image:
            raise ValueError("Modern practice facility needs a disc image (the stadium packages live in the archive packs).")
        progress("Checking the practice field packages", 0, 0)
        try:
            practice.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern practice facility: {exc}") from exc
    if plan.modern_surfaces:
        # b76-tf: repaints the playing surface of all 288 home-venue packages after every stadium writer
        surfaces = _core_module("nfl2k5_modern_surfaces")
        if surfaces is None or not is_image:
            raise ValueError("Modern playing surfaces need a disc image (the stadium packages live in the archive packs).")
        progress("Checking the home-venue field packages", 0, 0)
        try:
            surfaces.check_request(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern playing surfaces: {exc}") from exc
    progress("Checks before the build (10 of 14): presentation art", 10, 14)  # coordinator 12/10: progress and Cancel
    if plan.espn_marks_2026:
        marks = _core_module("nfl2k5_espn_marks")
        if marks is None or not is_image:
            raise ValueError("ESPN presentation marks (2026) need a disc image (the marks live in the archive packs).")
        progress("Checking the ESPN presentation marks", 0, 0)
        try:
            marks.validate_art(plan.official_marks_pack)
            # b76 c1: a source that already carries the sprite scorebug reads through its appended resources
            marks_state = marks.image_status(source, sprite_folder=(plan.scorebug_folder or None) if plan.scorebug_runtime else None)
        except (OSError, ValueError) as exc:
            raise ValueError(f"ESPN presentation marks (2026) cannot read the GAMEDATA marks: {exc}") from exc
        if marks_state not in ("retail", "applied"):
            raise ValueError("The four GAMEDATA marks are not the supported retail or already-2026 set, or GAMEDATA carries resources other than the sprite scorebug's. Turn ESPN presentation marks (2026) off or rebuild from a supported USA source.")
    if plan.espn_wipes_boards_2026:  # b76-p2
        wipes = _core_module("nfl2k5_espn_wipes_boards")
        if wipes is None or not is_image:
            raise ValueError("ESPN 2026 wipes and boards need a disc image (the wipes and boards live in the archive packs).")
        progress("Checking the ESPN wipes and boards", 0, 0)
        try:
            wipes.validate_art(plan.official_marks_pack)
            wipes_state = wipes.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"ESPN 2026 wipes and boards cannot read the presentation scenes: {exc}") from exc
        if wipes_state not in ("retail", "applied"):
            raise ValueError("The replay wipe, the pause scoreboard and the other four scenes are not the supported retail or already-2026 set. Turn ESPN 2026 wipes and boards off or rebuild from a supported USA source.")
    if plan.kick_meter_2026:  # b76-km
        kick_meter = _core_module("nfl2k5_kick_meter_2026")
        if kick_meter is None or not is_image:
            raise ValueError("Kick meter (2026 ESPN style) needs a disc image (the kick meter lives in the archive packs).")
        progress("Checking the kick meter scenes", 0, 0)
        try:
            # a source that already carries the sprite scorebug reads through its appended resources
            kick_state = kick_meter.image_status(source, sprite_folder=(plan.scorebug_folder or None) if plan.scorebug_runtime else None)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Kick meter (2026 ESPN style) cannot read the kick meter scenes: {exc}") from exc
        if kick_state not in ("retail", "applied"):
            raise ValueError("The kick meter, its aim arrow and the wind arrow are not the supported retail or already-2026 set, or GAMEDATA carries resources other than the sprite scorebug's. Turn Kick meter (2026 ESPN style) off or rebuild from a supported USA source.")
    if plan.modern_goalposts:  # b77-v1
        goalposts = _core_module("nfl2k5_modern_goalposts")
        if goalposts is None or not is_image:
            raise ValueError("Modern goalposts need a disc image (the goalpost lives in the archive packs).")
        progress("Checking the goalpost scenes", 0, 0)
        try:
            goal_state = goalposts.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Modern goalposts cannot read the goalpost scenes: {exc}") from exc
        if goal_state not in ("retail", "applied"):
            raise ValueError("The goalpost, its shadow and the executable's goalpost sites are not the supported retail or already-modern set. Turn Modern goalposts off or rebuild from a supported USA source.")
    if plan.team_number_scale:  # b776-ns1: the source executable's jersey-number block must be retail
        number_scale = _core_module("nfl2k5_team_number_scale")
        try:
            number_state = number_scale.status(_xbe_bytes(source))
        except (OSError, ValueError) as exc:
            raise ValueError(f"The per-kit jersey number size cannot read the executable: {exc}") from exc
        if number_state != "retail":
            raise ValueError("The executable's jersey-number block is not the supported retail code (or already carries "
                             "a number-size table). Clear the jersey number sizes or rebuild from a supported USA source.")
    progress("Checks before the build (11 of 14): player models", 11, 14)  # coordinator 12/10: progress and Cancel
    if plan.hair_styles:  # b775-hs1
        hair = _core_module("nfl2k5_hair_styles")
        if hair is None or not is_image:
            raise ValueError("Hair styles need a disc image (the player models live in the archive packs).")
        progress("Checking the player models for hair styles", 0, 0)
        try:
            hair_state = hair.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Hair styles cannot read the player models: {exc}") from exc
        if hair_state not in ("retail", "applied", "previous"):   # b81: "previous" = grown before set E, regrown
            raise ValueError("The player models, hair textures or the executable's hair hook are not the supported "
                             "retail or already-styled set. Turn Hair styles off or rebuild from a supported USA source.")
    if plan.helmet_side_numbers and not plan.hair_styles:  # b81 helmet-sides: set E rides the hair styles growth
        raise ValueError("Helmet side numbers need Hair styles: number set E is part of its player-model growth.")
    progress("Checks before the build (12 of 14): gameplay code", 12, 14)  # coordinator 12/10: progress and Cancel
    if plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers or plan.db_ball_play:  # b776-ai2
        _cpu_ai_preflight(plan, source, progress)
    if plan.qb_accuracy:  # b777-qb3: the pass accuracy routine must be retail or this owner, before any write
        _qb_accuracy_preflight(source, progress)
    if plan.run_blocking:  # fx1: like qb3, before any write
        _run_blocking_preflight(source, progress)
    if plan.pass_protection:  # b778-pr1: like run blocking, before any write
        _pass_protection_preflight(source, progress)
    if plan.pass_rush_stats:  # b779-st1: before any write
        _pass_rush_stats_preflight(source, progress)
    if plan.cpu_passer_iq:  # b780 a-passer: before any write
        _cpu_passer_iq_preflight(source, progress)
    if plan.protection_calls:  # b780 p1-slide: before any write
        _protection_calls_preflight(source, progress)
    if plan.intro_autoskip:  # b780-mem1: before any write
        _intro_autoskip_preflight(source, progress)
    if plan.modern_force_out:  # b778-fo1: like qb3, before any write
        _force_out_preflight(source, progress)
    progress("Checks before the build (13 of 14): franchise code", 13, 14)  # coordinator 12/10: progress and Cancel
    if plan.front_office_delegation:  # b81 I18: before any write
        _front_office_delegation_preflight(source, progress)
    if plan.inbox_standings:
        inbox = _core_module("nfl2k5_inbox_standings")
        if inbox is None or inbox.status(_xbe_bytes(source)) == "foreign":
            raise ValueError("Inbox standings needs a supported last-undefeated story and its retail callbacks.")
    if plan.star_career:  # b778-st2: like qb3, before any write
        _star_career_preflight(source, progress)
    if plan.rookie_faces:  # b778-rh1: before any write
        _rookie_faces_preflight(source, is_image, progress)
    if plan.alien_prospect:  # b778-ee1: before any write
        _alien_prospect_preflight(plan, source, is_image, progress)
    if plan.star_retention:  # b778-fa1: like fo1, before any write
        _star_retention_preflight(source, progress)
    if plan.team_building:  # b81 team building: before any write
        _team_building_preflight(source, progress)
    if plan.practice_injuries:  # b778-pi1: like fo1, before any write
        _practice_injuries_preflight(source, progress)
    if plan.sim_rb_injuries:  # b779-sim2: like pi1, before any write
        _sim_rb_injuries_preflight(source, progress)
    if plan.modern_injured_reserve or plan.injured_reserve_guard:  # b780 IR1: like sim2, before any write
        _injured_reserve_preflight(source, progress)
    if plan.sim_realism:  # b779-sim2 r4: like pi1, before any write
        _sim_realism_preflight(source, progress)
    if plan.sim_qb_injuries is not None:
        qb_injuries = _core_module("nfl2k5_sim_qb_injuries")
        if qb_injuries is None:
            raise ValueError("Simulated quarterback injuries are unavailable in this Studio installation.")
        if qb_injuries.status(_xbe_bytes(source)) == "foreign":
            raise ValueError("Unrecognized simulated quarterback injury data. Choose a verified source disc.")
    # b81 qb34: before any write; read the source only when the plan names a quarterback setting (a plan without one
    # leaves the room as it is and never needs the executable here).
    if (plan.qb_room is not None or plan.sim_qb_injuries is not None) and _qb_room_level(plan, _xbe_bytes(source)) is not None:
        qb_room = _core_module("nfl2k5_qb_room")
        if qb_room is None:
            raise ValueError("The quarterback room rules are unavailable in this Studio installation.")
        if qb_room.status(_xbe_bytes(source)) == "foreign":
            raise ValueError("Unrecognized quarterback room data. Choose a verified source disc.")
    if plan.cpu_trades is not None or plan.qb_room is not None or plan.sim_qb_injuries is not None:
        _cpu_trades_preflight(plan, _xbe_bytes(source))  # b81 trades-all: before any write
    if plan.coach_carousel:  # b780-c6: before any write
        _coach_carousel_preflight(source, progress, plan.roster_edits)
    if plan.history_screen:  # b780-j4: before any write
        _history_screen_preflight(source, progress)
    if plan.standings_records:  # b780-j1: like pi1, before any write
        _standings_records_preflight(source, progress)
    if plan.cpu_clock2:  # b780 b-clock: before any write
        _cpu_clock2_preflight(source, progress)
    if plan.db_dive_window:  # b780-cv3: like sim realism, before any write
        _dive_window_preflight(source, progress)
    if plan.catch_snap_limit:  # b780-cv4: before any write
        _catch_snap_limit_preflight(source, progress)
    if plan.cpu_ball_carriers:  # b778-ai5: before any write
        _ball_carrier_preflight(source, progress)
    if plan.cpu_runner_vision:  # b780 cv2-runner: before any write
        _runner_vision_preflight(source, progress)
    if plan.return_coverage:  # b778-kr1: before any write
        _return_coverage_preflight(source, progress)
    if plan.speed_threshold:  # b780-cv5: before any write
        _speed_threshold_preflight(plan, source, progress)
    if plan.scramble_blocking:  # b780-cv7: before any write
        _scramble_blocking_preflight(source, progress)
    if plan.backfield_cards:
        cards = _core_module("nfl2k5_backfield_cards")
        if cards is None or cards.status(_xbe_bytes(source)) not in ("retail", "applied"):
            raise ValueError("Starting backfield cards needs a supported Coach Matchup player lineup on the source.")
    if plan.gadget_play:  # beta 81 Q62: before any write
        _gadget_play_preflight(source, progress)
    if plan.sportscenter_lineup:
        _sportscenter_lineup_preflight(source, progress)
    if plan.franchise_draft_clock:  # b778-dr1: like fo1, before any write
        _draft_clock_preflight(source, progress)
    if plan.weekly_progression:  # b778-pg1: like fo1, before any write
        _weekly_progression_preflight(source, progress)
    if plan.player_progress or plan.player_progress_visible:  # b778-pg2/pg3: like qb3, before any write
        _player_progress_preflight(source, progress)
    if plan.franchise_history:  # b780 j23: before any write
        _franchise_history_preflight(source, progress)
    if plan.sim_stats:  # b778-sim1: like qb3, before any write
        _sim_stats_preflight(source, progress)
    if plan.quick_long_release:  # b780-c-release: like sim1, before any write
        _quick_long_release_preflight(source, progress)
    if plan.option_defaults:  # b779-df1: like sim1, before any write
        _option_defaults_preflight(source, progress)
    if plan.modern_clock_led:  # b778-sd4: like qb3, before any write
        _clock_led_preflight(source, progress)
    _rebuild_refusals(plan, source, is_image, progress)  # fx1: late refusals of earlier-built discs, before any write
    if is_image and plan.espn25_plan:  # b778-bd1: the Unc Bowl kits are pinned; a foreign source stops here, not hours in
        unc = _core_module("nfl2k5_unc_bowl_uniforms")
        if unc is not None:
            progress("Checking the Unc Bowl kits on the source disc", 0, 0)
            try:
                unc.preflight_source(source if _retail_source is None else _retail_source)
            except (OSError, KeyError, IndexError):
                pass  # an image this check cannot read is judged by the owners' own checks, as before
    if plan.modern_coaches:  # b77-co1
        coaches = _core_module("nfl2k5_modern_coaches")
        if coaches is None or not is_image:
            raise ValueError("2026 head coaches need a disc image (the coach models live in the archive packs).")
        progress("Checking the coach models", 0, 0)
        try:
            coach_state = coaches.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"2026 head coaches cannot read the coach models: {exc}") from exc
        if coach_state not in ("retail", "applied", "mixed"):
            raise ValueError("A coach model or coach picture is not the supported retail or already-2026 bytes. Turn 2026 head coaches off or rebuild from a supported USA source.")
    if plan.modern_fans:  # b77-fr1
        fans = _core_module("nfl2k5_modern_fans")
        if fans is None or not is_image:
            raise ValueError("2026 fans need a disc image (the crowd texture sets live in the archive packs).")
        progress("Checking the crowd texture sets", 0, 0)
        try:
            fan_state = fans.image_status(source, keep_washington=plan.keep_washington_redskins)
        except (OSError, ValueError) as exc:
            raise ValueError(f"2026 fans cannot read the crowd texture sets: {exc}") from exc
        if fan_state not in ("retail", "applied", "mixed"):
            raise ValueError("A crowd texture is not the supported retail or already-2026 bytes. Turn 2026 fans off or rebuild from a supported USA source.")
    if plan.modern_officials:  # b77-rf1
        officials = _core_module("nfl2k5_modern_officials")
        if officials is None or not is_image:
            raise ValueError("2025-26 officials need a disc image (the referee model lives in the archive packs).")
        progress("Checking the officials", 0, 0)
        try:
            official_state = officials.image_status(source)
        except (OSError, ValueError) as exc:
            raise ValueError(f"2025-26 officials cannot read the referee model: {exc}") from exc
        if official_state not in ("retail", "applied", "mixed"):
            raise ValueError("The referee model, the caps or a number texture is not the supported retail or already-2025-26 bytes. Turn 2025-26 officials off or rebuild from a supported USA source.")
    if plan.playbook_packs and not is_image:
        raise ValueError("playbook packs need a disc image (the books live in the archive packs)")
    if plan.depth_chart_rows:
        if not is_image:
            raise ValueError("depth-chart rows need a disc image (they build on the one-pool positions and the playbook roles)")
        rows = _core_module("nfl2k5_depth_chart_rows")
        pools = _core_module("nfl2k5_position_pools")
        roles = _core_module("nfl2k5_depth_roles")
        if rows is None or pools is None or roles is None:
            raise RuntimeError("the depth-chart row dependencies are not available in this build")
        source_xbe = _xbe_bytes(source)
        if rows.status(source_xbe) == "foreign":
            raise ValueError("the depth-chart row sites are neither retail nor this patch; refusing")
        pool_state = pools.status(source_xbe)
        if pool_state not in ("retail", "applied", "needs_fix"):
            raise ValueError("the position-pool sites are neither retail nor this patch; refusing")
        if pool_state != "applied" and not plan.position_pools:
            raise ValueError("depth-chart rows need the one-pool positions (tick them, or build on a disc that has them)")
        if not plan.depth_roles and roles.status(source)["status"] != "applied":
            raise ValueError("depth-chart rows need the X / Z / SLWR playbook roles (tick them, or build on a disc that has them)")
    if plan.depth_roles and not is_image:
        raise ValueError("depth roles need a disc image (the personnel groups live in the PLAY books)")
    if plan.depth_roles:
        roles = _core_module("nfl2k5_depth_roles")
        if roles is None:
            raise RuntimeError("the depth-role module is not available in this build")
        role_states = roles.status(source)["books"]
        if not role_states or any(state == "foreign" for state in role_states.values()):
            raise ValueError("the source disc's playbooks carry foreign personnel data; depth roles refuse to guess")

    stock_bank, stock_receipt = None, None
    if plan.historic_stock_books:
        retail = require_step_source(source if _retail_source is None else _retail_source, "Stock historical books")
        stock_bank, stock_receipt = _core_module("nfl2k5_stock_books").preserve(retail, one_pool=plan.position_pools)

    complete_offense_packs, option_packs, defense_packs, offense_packs = (
        plan_playbook_packs(plan.playbook_packs)
    )
    if plan.playbook_packs:
        packs = _core_module("nfl2k5_playbook_pack")

    progress("Checks before the build (14 of 14): playbook intents", 14, 14)  # coordinator 12/10: progress and Cancel
    if plan.read_option_runtime or plan.qb_spy:
        progress("Checking every playbook pack together, team by team (several minutes)", 0, 0)
        preview_pairs = _preview_play_intents(source, [*complete_offense_packs, *option_packs, *defense_packs, *offense_packs],
                                              progress=progress)
        if plan.read_option_runtime:
            _, read_preview = tt.read_option_patch.compile_intent_table(preview_pairs)
            if not read_preview["count"]:
                raise ValueError("Read option mesh controls need at least one paired authored read recipe")
            receipt["read_option_preflight"] = read_preview
        if plan.qb_spy:
            tt.qb_spy_patch.compile_intent_table(preview_pairs)

    # Availability is a plan refusal, not a reason to discard a copied disc.
    for enabled, module, tool in (
        (plan.scorebug and not plan.scorebug_runtime, "nfl2k5_scorebug_layout", True),
        (plan.position_pools, "nfl2k5_position_pools", False),
        (plan.position_pools, "nfl2k5_playbook_position_recode", True),
        (plan.position_pools, "nfl2k5_roster_reclassify", True),
        (plan.kickoff_alignment, "nfl2k5_kickoff_alignment", True),
        (plan.dynamic_kickoff, "nfl2k5_kickoff_returns", True),
        (plan.seven_on_seven, "nfl2k5_seven_on_seven_book", False),
        (plan.screen_timing is not None, "nfl2k5_screen_timing", False),
        (plan.team_history, "nfl2k5_team_history", False),
        (plan.career_stats, "nfl2k5_career_stats", False),
        (plan.honors_history, "nfl2k5_honors_history", False),
        (plan.prospect_names, "nfl2k5_prospect_names", False),
        (plan.player_tags, "nfl2k5_player_tags", False),
        (plan.roster_edits, "nfl2k5_roster_records", False),
        (plan.season_2026, "nfl2k5_season_length", False),
        (plan.season_2026, "nfl2k5_franchise_schedule", True),
        (plan.season_2026, "nfl2k5_playoff_picture", False),
        (plan.commentary, "nfl2k5_commentary_swap", True),
        (plan.guardian_cap, "nfl2k5_guardian_cap", False),
        (plan.read_option_runtime or plan.qb_spy, "nfl2k5_play_intents", False),
    ):
        if enabled and (_tools_module(module) if tool else _core_module(module)) is None:
            raise RuntimeError(f"{module} is not available in this build")
    # Parse user-authored documents before any expensive project preparation or
    # image copy. The later writers still resolve them against composed bytes.
    for document, module in ((plan.team_history, "nfl2k5_team_history"),
                             (plan.career_stats, "nfl2k5_career_stats"),
                             (plan.prospect_names, "nfl2k5_prospect_names")):
        if document:
            _core_module(module).load_rows(document)
    if plan.roster_edits:
        _core_module("nfl2k5_roster_records").read_edits(plan.roster_edits)
    if plan.honors_history and plan.honors_history.strip() != "builtin":
        _core_module("nfl2k5_honors_history").resolve(plan.honors_history, 2026 if plan.season_2026 else 2004)
    if plan.music_project and not Path(plan.music_project).is_file():
        raise ValueError(f"The Music project is missing: {plan.music_project}")
    if _preflight_only:
        receipt["champions_history"] = _champions_history_plan(plan)   # b779 ch2
        return receipt

    # 1. copy + executable and text patches through the proven writer (throw tables, caves, EDGE rename
    #    including its disc text spans when the source is an image)
    # the rows run after the pools step below (their cave and stride depend on it), so they never ride the first pass
    # the 2026 season step patches the executable itself, so a season-only plan is copy-first too
    first_pass_kwargs: dict[str, Any] | None = None
    if replace(plan, helmet_finish="glossy", weather_haze=False, depth_chart_rows=False, season_2026=False, xbe_space=False, kickoff_relocated=False, scorebug_runtime=False, indicator_names_folder="", indicator_names_style="retail", momentum=0, momentum_contact=False, defensive_try=False, zone_drop_cap=False, all_stadiums=False, coverage_slider=False, scramble_tuning=False, music_library=None,
               music_shuffle=False, music_shuffle_selection=None, practice_squad_screen=False, abilities=False, abilities_off_week=None, qb_spy=False, calendar_engine=False,
               momentum_collisions=False, momentum_collision_level=0, read_option_runtime=False,
               franchise_2026_rules=False, senior_bowl=False, guardian_overlay=False, my_career=False,
               my_career_setup=None, screen_hooks=False, coverage_trail=False, franchise_edit_player=False, cpu_money_downs="retail", accelerated_clock=False, coin_defer=False, decided_clock=False, cpu_scrambles="retail", weekly_prep=False, weekly_prep_cpu=False, weekly_prep_remember=False, coach_ai=False, playbook_pair=False, deep_zone_facing=False, deep_zone_bail=False, reserves_16=False, created_teams_extra=0, camera=False, franchise_autosave=False, historic_teams_quick_game=False, espn25_more_moments=False, historic_stock_books=False, espn25_era_rules=False, k128_memory=False, k128_roster_heap=False, k128_early=False, letter_grades=False, honors_page=False, sportscenter_lineup=False, backfield_cards=False, gadget_play=False, sim_qb_injuries=None).wants_xbe_patch() or retire_holder or plan.edge_rename or complete_offense_packs or plan.contract_college_guard:
        _step("xbe")
        settings = tt.TuningSettings(plan.max_deep_yards, plan.arc, plan.realistic_flight, plan.arc_by_distance) if plan.throw else None
        kwargs: dict[str, Any] = {"overwrite": plan.overwrite, "progress": progress,
                                  "catch_slider": plan.catch_slider, "accel_ramp": plan.accel_ramp,
                                  "forward_pass_ruling": bool(complete_offense_packs),
                                  "draft_ai": plan.draft_ai, "edge_rename": plan.edge_rename,
                                  "returner_fix": plan.returner_fix, "progression": plan.progression, "franchise_economy": plan.franchise_economy,
                                  "scheme_labels": plan.scheme_labels or plan.position_pools,
                                  "camera": plan.camera if not tt.is_disc_image(source) else False, "kick_rules": plan.kick_rules, "kick_power": plan.kick_power, "widescreen": plan.widescreen,
                                  "overtime": plan.overtime, "team_column": plan.team_column, "seven_on_seven": plan.seven_on_seven,
                                  "position_row": plan.position_row, "probowl_order": plan.probowl_order,
                                  "elbow_options": plan.elbow_options,
                                  "the1wam_lineman_rating": plan.the1wam_lineman_rating,
                                  "xemu_display_list_fix": plan.xemu_display_list_fix,
                                  "resource_load_guard": plan.resource_load_guard, "loader_wakeup_fix": plan.loader_wakeup_fix, "rb_rename": plan.rb_rename,
                                  "trophy_room": plan.trophy_room,
                                  "name_keyboard": plan.name_keyboard,
                                  "flatter_deep_ball": plan.flatter_deep_ball, "chop_block_toggle": plan.chop_block_toggle,
                                  "penalties": plan.penalties, "uniform_choice": uniform_choice_mode(plan.uniform_choice),
                                  "kick_laces": plan.kick_laces, "punter_holder": plan.punter_holder or retire_holder, "franchise_practice": plan.franchise_practice, "practice_squad": plan.practice_squad,
                                  "depth_locks": plan.depth_locks, "season_cap": plan.season_cap,
                                  "music_policy": plan.music_policy, "music_unlock": plan.music_unlock, "music_userlist": plan.music_userlist,
                                  "prospect_names": plan.prospect_names,
                                  "player_star": plan.player_star, "modern_naming": plan.modern_naming, "crib_reclaim": plan.crib_reclaim, "_defer_image_resources": True,
                                  "dynamic_kickoff": plan.dynamic_kickoff, "dynamic_kickoff_settings": plan.dynamic_kickoff_settings}
        if settings is not None:
            kwargs["settings"] = settings
        # b780-int (c-release's open bug, reproduced with sim_stats): the first-pass writer runs only when it has work of
        # its own. A plan whose only executable changes belong to in-place or late owners (quick_long_release,
        # sim_stats, the contract college guard, the b779/b780 late owners) copies the image here and lets those steps
        # patch the copy, instead of stopping in the first-pass writer with "nothing requested".
        if _first_pass_requested(kwargs):
            first_pass_kwargs = kwargs
    if first_pass_kwargs is not None:
        kwargs = first_pass_kwargs
        progress("Copying and patching default.xbe", 0, 0)
        if _consume_source:
            kwargs["_consume_source"] = True
        step = tt.write_copy(source, target, **kwargs)
        receipt["source_sha256"] = step.get("source_sha256")
        if receipt["source_sha256"]:
            build_steps.fact("source_sha256", receipt["source_sha256"])
        receipt["steps"].append({"step": "xbe", **{k: step.get(k) for k in ("forward_pass_ruling_patch", "modern_naming_patch", "crib_reclaim_patch", "catch_slider", "accel_ramp", "draft_ai", "draft_class", "edge_rename", "edge_rename_disc", "returner_fix", "progression", "franchise_economy", "franchise_economy_patch", "scheme_labels", "camera", "kick_rules", "kick_power", "dynamic_kickoff", "dynamic_kickoff_settings", "dynamic_kickoff_patch", "depth_chart_rows", "practice_squad", "practice_reserves", "depth_locks", "season_cap", "season_cap_patch", "widescreen", "widescreen_patch", "overtime", "team_column", "seven_on_seven", "position_row", "probowl_order", "elbow_options", "the1wam_lineman_rating", "xemu_display_list_fix", "resource_load_guard", "resource_load_guard_patch", "loader_wakeup_fix", "loader_wakeup_fix_patch", "rb_rename", "rb_rename_patch", "trophy_room", "trophy_room_patch", "name_keyboard_patch", "penalties", "flatter_deep_ball", "flatter_deep_ball_patch", "chop_block_toggle", "chop_block_toggle_patch", "chop_block_evidence", "uniform_choice", "kick_laces", "punter_holder", "punter_holder_patch", "franchise_practice", "prospect_names", "player_star", "music_policy", "music_unlock", "music_userlist", "music_state", "music_policy_patch", "scorebug_xbe", "changed_byte_count")}})
    else:
        _copy_private_build_source(source, target, receipt, progress, _consume_source)

    if retire_seven:
        _step("retire_seven_on_seven")
        progress("Removing unavailable 7-on-7 practice from the menu", 0, 0)
        receipt["steps"].append(retire_seven_on_seven(target))

    # 3. presentation on the copy
    if plan.scorebug and not plan.scorebug_runtime:
        _step("scorebug")
        sbl = _tools_module("nfl2k5_scorebug_layout")
        if sbl is None:
            raise RuntimeError("scorebug layout tool is not available in this build")
        progress("Re-laying the scorebug (mesh, placement, textures)", 0, 0)
        try:
            rec = sbl.apply_in_place(target, scorebug_folder=plan.scorebug_folder or None)
        except SystemExit as exc:
            # the layout writer reports refusals as SystemExit (it is also a CLI). A build runs on
            # a Qt worker thread whose runner catches Exception, so a SystemExit there would kill
            # the thread silently and leave the panel waiting for a result that never comes.
            raise RuntimeError(f"the ESPN scorebug could not be written: {exc}") from exc
        receipt["steps"].append({"step": "scorebug", **rec})
    spy_pairs: list = []  # (exact PLAY replacement, compiler report) pairs for the QB spy lookup
    if complete_offense_packs:
        _step("playbook_packs")
        # PROVED OFFLINE: v4 pins the original full resource. Install before
        # defensive personnel/kickoff writers; those compose on its stable IDs.
        progress("Installing complete offensive playbooks", 0, 0)
        rec = packs.apply_packs_to_image(target, complete_offense_packs,
                                        progress=lambda msg: progress(msg, 0, 0), collector=spy_pairs)
        receipt["steps"].append({"step": "playbook_packs", **rec})
    if option_packs:
        _step("option_playbook_packs")
        progress("Installing experimental option playbook packs", 0, 0)
        rec = packs.apply_packs_to_image(target, option_packs, progress=lambda msg: progress(msg, 0, 0), collector=spy_pairs)
        receipt["steps"].append({"step": "option_playbook_packs", **rec, "experimental": True, "witnessed": False})
    if defense_packs:
        _step("defense_playbook_packs")
        progress("Installing experimental native defense playbook packs", 0, 0)
        pack_receipt = packs.apply_packs_to_image(
            target, defense_packs, progress=lambda msg: progress(msg, 0, 0), collector=spy_pairs)
        receipt["steps"].append({"step": "defense_playbook_packs", **pack_receipt,
                                 "experimental": True, "witnessed": False})
    if plan.position_pools:
        _step("position_pools")
        pools = _core_module("nfl2k5_position_pools")
        recode = _tools_module("nfl2k5_playbook_position_recode")
        roster = _tools_module("nfl2k5_roster_reclassify")
        if pools is None or recode is None or roster is None:
            raise RuntimeError("one-pool position modules are not available in this build")
        progress("Merging the EDGE / LB / interior pools in the executable", 0, 0)
        # The early pass always keeps the Outside Linebackers rows (retained profile); the final pass below
        # decides the removal after the last roster writer has run. apply() replays and refuses foreign bytes.
        xbe, pools_receipt = pools.apply(_xbe_bytes(target), roster_has_olb=True)
        _write_xbe_bytes(target, xbe)
        progress("Recoding the 37 playbooks' defensive categories", 0, 0)
        book_receipt = recode.apply(target, progress=lambda msg: progress(msg, 0, 0))
        progress("Reclassifying rosters into the merged pools", 0, 0)
        roster_receipt = roster.apply(target, progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "position_pools", "xbe": pools_receipt,
                                 "playbooks": {k: v for k, v in book_receipt.items() if k not in ("books", "rows")},
                                 "rosters": {k: v for k, v in roster_receipt.items() if k not in ("moves", "teams")}})
    if plan.depth_chart_rows:
        _step("depth_chart_rows")
        # after the pools (the rows reuse their third-starter cave and their stride-aware table) and before the book
        # writers; the executable rows never touch a book
        progress("Adding the 13 SPECIAL depth-chart rows", 0, 0)
        xbe, row_step = tt._apply_all(_xbe_bytes(target), None, catch_slider=False, arc_table=False, depth_chart_rows=True)
        _write_xbe_bytes(target, xbe)
        rows = _core_module("nfl2k5_depth_chart_rows")
        if rows is None or rows.status(_xbe_bytes(target)) != "applied":
            raise ValueError("the depth-chart rows failed their read-back")
        receipt["steps"].append({"step": "depth_chart_rows", "status": "applied", "xbe": row_step.get("depth_chart_rows_patch"),
                                 "changed_byte_count": row_step.get("changed_byte_count")})
    if plan.kickoff_alignment:
        _step("kickoff_alignment")
        align = _tools_module("nfl2k5_kickoff_alignment")
        if align is None:
            raise RuntimeError("the kickoff alignment tool is not available in this build")
        progress("Lining up the dynamic kickoff (coverage on the 40, setup zone 35-30)", 0, 0)
        align_receipt = align.apply(target, progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "kickoff_alignment",
                                 **{k: align_receipt[k] for k in ("status", "kicker_depth_yd", "changed_bytes", "books")}})
    if plan.dynamic_kickoff:
        _step("kickoff_returns")
        # beta 62: the three normal return plays get close blocking assignments (drive blocks for the
        # setup zone, lead blocks for the deep non-carrier) in every book; planned and validated for
        # all 36 resources before the first write, idempotent on replay.
        returns = _tools_module("nfl2k5_kickoff_returns")
        if returns is None:
            raise RuntimeError("the kickoff returns tool is not available in this build")
        progress("Giving the kickoff return blockers close assignments", 0, 0)
        returns_receipt = returns.apply(target, progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "kickoff_returns", **returns_receipt})
    if plan.seven_on_seven:
        _step("seven_on_seven_book")
        book = _core_module("nfl2k5_seven_on_seven_book")
        if book is None:
            raise RuntimeError("the 7-on-7 practice book module is not available in this build")
        progress("Writing the 7-on-7 sets into the practice playbook", 0, 0)
        book_receipt = book.apply(target, progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "seven_on_seven_book", **{k: v for k, v in book_receipt.items() if k != "formations"}})
    if offense_packs:
        _step("community_playbook_packs")
        # Offensive packs retain their order after the position recode and practice writers.
        packs = _core_module("nfl2k5_playbook_pack")
        if packs is None:
            raise RuntimeError("the playbook pack module is not available in this build")
        progress("Installing the community playbook packs", 0, 0)
        pack_receipt = packs.apply_packs_to_image(
            target, offense_packs,
            progress=lambda msg: progress(msg, 0, 0),
            collector=spy_pairs,
        )
        receipt["steps"].append({"step": "playbook_packs", **pack_receipt})
    if plan.depth_roles:
        _step("depth_roles")
        # last of the playbook writers: a pack or the 7-on-7 / kickoff writers change formations and shared-group
        # usage, and the role pass must see the final books (it validates every play before and after)
        roles = _core_module("nfl2k5_depth_roles")
        if roles is None:
            raise RuntimeError("the depth-role module is not available in this build")
        progress("Assigning X / Z / SLOT receivers and nickel / dime corners in the playbooks", 0, 0)
        role_receipt = roles.apply(target, allow_custom=bool(plan.playbook_packs or plan.seven_on_seven or plan.kickoff_alignment),
                                   progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": "depth_roles", **role_receipt})
    for level, module, key, label in (
        (plan.screen_timing, _core_module("nfl2k5_screen_timing"),
         "screen_timing", "Screen pass timing (experimental)"),
    ):
        if level is None:
            continue
        if module is None:
            raise RuntimeError("The screen timing module is not available in this build")
        _step("screen_timing")
        progress(label, 0, 0)
        step = module.apply_to_image(target, level=level,
                                     progress=lambda msg: progress(msg, 0, 0))
        receipt["steps"].append({"step": key, **step})
    if (complete_offense_packs or option_packs or defense_packs or offense_packs or plan.position_pools or plan.kickoff_alignment
            or plan.dynamic_kickoff or plan.seven_on_seven or plan.depth_roles or plan.screen_timing is not None):
        # After the last playbook writer: every book's formation play menus must be ones the play call can walk to
        # the end. A play listed twice in one formation hangs the game when that formation is picked (vb2,
        # 2026-09-23, Noah's Practice hang on the modern_gun_core book); no writer may ship one.
        _step("playbook_menus")
        menus = _check_playbook_menus(target, progress)
        if menus is not None:
            receipt["playbook_menus"] = menus
    if plan.season_2026:
        _step("season_2026")
        season = _core_module("nfl2k5_season_length")
        fs = _tools_module("nfl2k5_franchise_schedule")
        if season is None or fs is None:
            raise RuntimeError("2026 season modules are not available in this build")
        progress("Setting the franchise to 2026 (year, calendar, 18-week season)", 0, 0)
        xbe = _xbe_bytes(target)
        state = season.simple_status(xbe)
        if state == "retail":
            xbe, season_receipt = season.apply(
                xbe, super_bowl_venue=season.SOFI_SB_VENUE if plan.modern_sofi else "s44_los_angeles")
            # b81 sportscenter (review N3): the injury duration class's after-the-Super-Bowl boundary
            xbe, injury_receipt = season.repair_injury_season_end(xbe)
            season_receipt = {**season_receipt, "injury_season_end": injury_receipt}
            _write_xbe_bytes(target, xbe)
        elif state == "applied":
            # Upgrade v0.6's missed annual-awards comparison even though its
            # existing calendar and 18-week installation already validate.
            xbe, awards_receipt = season.repair_awards_timing(xbe)
            # b81 sportscenter (review N3): and the injury duration class's after-the-Super-Bowl boundary
            xbe, injury_receipt = season.repair_injury_season_end(xbe)
            season_receipt = {"already_applied": True, "awards_timing": awards_receipt,
                              "injury_season_end": injury_receipt}
            if not awards_receipt["already_applied"] or not injury_receipt["already_applied"]:
                _write_xbe_bytes(target, xbe)
        else:
            raise ValueError(f"season-length sites are {state}; refusing")
        # b778-tr1: retail hides the Front Office trade rows from displayed Week 7 and the
        # Player Trade screen blocks from Week 8. Keep the native gate, wording and menu; move
        # the boundary to the modern NFL deadline, displayed Week 9.
        deadline = _core_module("nfl2k5_trade_deadline")
        if deadline is None:
            raise RuntimeError("the trade-deadline module is not available in this build")
        deadline_state = deadline.status(xbe)
        if deadline_state == "retail":
            progress("Keeping in-season trades open through NFL Week 9", 0, 0)
            xbe, deadline_receipt = deadline.apply(xbe)
            _write_xbe_bytes(target, xbe)
        elif deadline_state == "applied":
            # b780-season1: the pending-trade purge and the deadline inbox story still read the retail week on
            # images moved by a two-site version (v0.7 to v0.9); move both to Week 9 as well (idempotent)
            xbe, followups = deadline.repair_followups(xbe)
            deadline_receipt = {"already_applied": True,
                                "followups": {k: v for k, v in followups.items() if k != "edits"}}
            if not followups["already_applied"]:
                _write_xbe_bytes(target, xbe)
        else:
            raise ValueError(f"trade-deadline sites are {deadline_state}; refusing")
        season_receipt = {**season_receipt,
                          "trade_deadline": {k: v for k, v in deadline_receipt.items() if k != "edits"}}
        # the seven-seed presentation (Playoff Picture, Playoff Tree, SportsCenter previews) rides with the bracket:
        # a disc with the fourteen-team playoffs must never show the old six-seed picture
        picture = _core_module("nfl2k5_playoff_picture")
        if picture is None:
            raise RuntimeError("the playoff presentation module is not available in this build")
        pstate_xbe = picture.status(xbe)
        if pstate_xbe == "retail":
            progress("Showing the seven-seed playoff picture and previews", 0, 0)
            xbe, picture_receipt = picture.apply(xbe)
            _write_xbe_bytes(target, xbe)
            if picture.status(_xbe_bytes(target)) != "applied":
                raise ValueError("the seven-seed playoff presentation failed its read-back")
        elif pstate_xbe == "previous":   # b81 I24: an earlier install gets the bubble status label in place
            progress("Showing the seven-seed playoff picture and previews", 0, 0)
            xbe, picture_receipt = picture.apply(xbe)
            _write_xbe_bytes(target, xbe)
            if picture.status(_xbe_bytes(target)) != "applied":
                raise ValueError("the seven-seed playoff presentation failed its read-back")
        elif pstate_xbe == "applied":
            picture_receipt = {"already_applied": True}
        else:
            # the executable has no recognisable presentation sites (e.g. a non-retail base); the
            # fourteen-team bracket the season patch just applied is the gate for these same bytes,
            # so record the skip rather than refuse the whole season build
            picture_receipt = {"skipped": pstate_xbe}
        season_receipt = {**season_receipt, "playoff_picture": {k: v for k, v in picture_receipt.items() if k != "edits"}}
        progress("Writing the real 2026 schedule into the franchise template", 0, 0)
        doc = json.loads((ROOT / "data" / "nfl_2026_schedule.json").read_text(encoding="utf-8"))
        template, info = fs.encode_schedule(doc)
        # the 3-game preseason block goes right after the regular-season records (read by the
        # rewritten generator of the season patch's ``preseason`` group)
        preseason_block, preseason_info = fs.encode_preseason(doc) if hasattr(fs, "encode_preseason") else (b"", {"games": 0})
        fd = os.open(target, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            # Pack 0 is found through the image's own XDVDFS directory, never at a remembered byte.
            # The first public report of the Advanced preset failing was a legal USA retail .iso whose
            # packs sit at other sectors than the rip this was developed on: the executable patches
            # worked (default.xbe was resolved) while this step read 193 MB from the wrong place and
            # reported the schedule template as "foreign".
            pack_offset, pack_size = _pack0_extent(fd)
            pack = platform_compat.pread(fd, pack_size, pack_offset)
            pstate = fs.pack_status(pack)
            if pstate["state"] == "retail":
                patched, pack_receipt = fs.apply_pack(pack, template, preseason=preseason_block)
                written = 0
                start = None
                for i in range(len(pack)):
                    if pack[i] != patched[i]:
                        if start is None:
                            start = i
                    elif start is not None:
                        platform_compat.pwrite(fd, patched[start:i], pack_offset + start)
                        written += i - start
                        start = None
                if start is not None:
                    platform_compat.pwrite(fd, patched[start:], pack_offset + start)
                    written += len(pack) - start
                os.fsync(fd)
                pack_receipt = {**{k: v for k, v in pack_receipt.items() if k != "records"}, "written_bytes": written,
                                "pack0_byte_offset": pack_offset}
            elif pstate.get("state") == "applied":
                pack_receipt = {"already_applied": True}
            else:
                note = _identity_note(target, pack0=pack)
                raise ValueError(f"pack-0 schedule template is {pstate.get('state')}: "
                                 f"{pstate.get('reason', '')}. {note}".rstrip())
        finally:
            os.close(fd)
        receipt["steps"].append({"step": "season_2026", "xbe": {k: v for k, v in season_receipt.items() if k != "edits"},
                                 "schedule": {"weeks": info["validation"]["weeks"], "games": len(template) // 8,
                                              "preseason_games": preseason_info.get("games", 0), **pack_receipt}})
    if plan.modern_sofi:
        _step("sofi_super_bowl_route")
        # u6's neutral LXI model lives in s40. Also repair the older s44 calendar when reusing a build.
        season = _core_module("nfl2k5_season_length")
        xbe, route_receipt = season.route_sofi_super_bowl(_xbe_bytes(target))
        if not route_receipt["already_applied"]:
            _write_xbe_bytes(target, xbe)
        receipt["steps"].append({"step": "sofi_super_bowl_route", **route_receipt})
    if plan.prospect_names:
        _step("prospect_names")
        # after every other roster pass: the name pool (entry array + string span) is outside what the
        # reclassify, schedule and team-history gates hash, and none of them writes it. The executable half
        # (the cave with the layout's boundary) went in with the XBE step above; both must agree.
        names = _core_module("nfl2k5_prospect_names")
        if names is None:
            raise RuntimeError("the prospect names module is not available in this build")
        progress("Writing the modern prospect names into the roster's name pool", 0, 0)
        names_receipt = names.apply(target, plan.prospect_names, progress=lambda msg: progress(msg, 0, 0))
        baked = names.xbe_boundary(_xbe_bytes(target))
        if baked != names_receipt["boundary"]:
            raise ValueError(f"the executable's prospect-names cave carries boundary {baked}, the name pool needs {names_receipt['boundary']}")
        receipt["steps"].append({"step": "prospect_names", **{k: v for k, v in names_receipt.items() if k != "log"},
                                 "log_lines": len(names_receipt.get("log", []))})
    if plan.player_tags:
        _step("player_tags")
        # last of the roster passes: the star bit is the record's trailing pad byte +0x53, which sits
        # outside everything the reclassify, schedule, team-history and prospect-name gates hash or
        # write, so running it here leaves all four of their digests intact.
        tags = _core_module("nfl2k5_player_tags")
        if tags is None:
            raise RuntimeError("the star tag module is not available in this build")
        progress("Tagging the star players in the roster", 0, 0)
        tags_receipt = tags.apply(target, plan.player_tags, progress=lambda msg: progress(msg, 0, 0))
        if not plan.player_star:
            tags_receipt = {**tags_receipt, "note": "player_star is off: the tags are written but nothing draws them"}
        receipt["steps"].append({"step": "player_tags", **{k: v for k, v in tags_receipt.items() if k != "log"},
                                 "log_lines": len(tags_receipt.get("log", []))})
    _apply_roster_history(plan, target, receipt, progress)
    _apply_coach_staff_playbooks(staff_plan, target, receipt, progress)
    if plan.team_names_2026:
        _step("team_names_2026")
        module = _core_module("nfl2k5_team_names_2026")
        if module is None:
            raise RuntimeError("The 2026 team-name module is unavailable")
        names_receipt = module.apply_to_image(target, progress=lambda message: progress(message, 0, 0),
                                             keep_washington=plan.keep_washington_redskins)
        # u3: the renamed abbreviation and nickname keep working as keys through the in-place XBE key paths
        # (schedule, Thanksgiving hosts, saved playbooks, ESPN25 moments); old saves use the same paths.
        progress("Team lookups for the 2026 names", 0, 0)
        # The 2026 menu colour rows go in with them; the scorebug's guard on the team colour table (scorebar v3
        # reads it) recognizes these rows, so the scorebug runtime installs over them in either order.
        keyed, keys_receipt = module.apply_xbe(_xbe_bytes(target),
                                               keep_washington=plan.keep_washington_redskins)
        _write_xbe_bytes(target, keyed)
        if module.xbe_status(_xbe_bytes(target),
                             keep_washington=plan.keep_washington_redskins) != "applied":
            raise RuntimeError("2026 team-name key paths did not read back")
        receipt["steps"].append({"step": "team_names_2026", **names_receipt, "xbe": keys_receipt})
    for swap in plan.commentary:
        _step("commentary", f"the commentary replacement for stream {swap.stream}")
        cs = _tools_module("nfl2k5_commentary_swap")
        if cs is None:
            raise RuntimeError("commentary swap tool is not available in this build")
        progress(f"Replacing commentary stream {swap.stream}", 0, 0)
        rec = cs.replace_in_place(target, swap.stream, Path(swap.wav)) if hasattr(cs, "replace_in_place") else {"unsupported": True}
        receipt["steps"].append({"step": "commentary", "stream": swap.stream, "wav": swap.wav, **rec})

    if plan.guardian_cap:
        cap = _core_module("nfl2k5_guardian_cap")
        if cap is None:
            raise RuntimeError("Guardian caps are not available in this build")
        _step("guardian_cap")
        progress("Adding guardian caps to helmet C", 0, 0)
        cap_receipt = cap.apply_to_image(target)
        receipt["steps"].append({"step": "guardian_cap", **cap_receipt})

    if music_edits is not None:
        _step("music_project")
        with tempfile.TemporaryDirectory(prefix=".music-fixed-", dir=target.parent) as folder:
            destination = Path(folder) / target.name
            rec = _core_module("nfl2k5_music_build").build_copy(target, destination, music_edits, progress=progress)
            os.replace(destination, target)
        receipt["steps"].append({"step": "music_project", "project": plan.music_project, **rec})

    coach_table_rows = None
    if plan.coach_ai:
        _step("coach_ai_resources")
        progress("Compiling automatic CPU coach profiles for the final playbooks", 0, 0)
        # b780 n8: the PLAY resources go in here; the kernel's club table (c2-staff) waits for the kernel itself, which
        # the patch space step below installs (_install_coach_table)
        coach_receipt = tt.coach_ai_patch.apply_profiles_to_image(
            target, progress=lambda message: progress(message, 0, 0), staff=_coach_staff_document(plan),
            defer_table=True)
        coach_table_rows = coach_receipt.pop("kernel_table_rows", None)
        receipt["steps"].append({"step": "coach_ai_resources", **coach_receipt})

    _step("xbe_space")
    all_requests = tt._selected_space_requests(
        with_kickoff=plan.kickoff_relocated, runtime=plan.scorebug_runtime, momentum=plan.momentum,
        defensive_try=plan.defensive_try, zone_drop_cap=plan.zone_drop_cap, all_stadiums=plan.all_stadiums,
        coverage_slider=plan.coverage_slider, scramble_tuning=plan.scramble_tuning,
        music_shuffle=plan.music_shuffle, practice_squad_screen=plan.practice_squad_screen,
        abilities=plan.abilities, qb_spy=plan.qb_spy, calendar_engine=plan.calendar_engine,
        **tt._r62_space_options(r62), camera=plan.camera,
        hair_styles=plan.hair_styles, cpu_qb_reads=bool(plan.cpu_qb_recheck),
        db_ball_play=plan.db_ball_play, db_dive_window=plan.db_dive_window, play_art_routes=plan.play_art_routes,
        team_number_scale=bool(plan.team_number_scale), run_blocking=plan.run_blocking, pass_protection=plan.pass_protection, pass_rush_stats=plan.pass_rush_stats, return_coverage=plan.return_coverage,
        qb_accuracy=plan.qb_accuracy, modern_force_out=plan.modern_force_out,
        practice_injuries=plan.practice_injuries, cpu_ball_carriers=plan.cpu_ball_carriers,
        cpu_runner_vision=plan.cpu_runner_vision,  # b780 cv2-runner
        star_retention=plan.star_retention, star_career=plan.star_career,
        franchise_draft_clock=plan.franchise_draft_clock, weekly_progression=plan.weekly_progression,
        player_progress=bool(plan.player_progress or plan.player_progress_visible), contract_college_guard=plan.contract_college_guard,
        sim_cb_tackles=plan.sim_cb_tackles, modern_clock_led=plan.modern_clock_led,
        module_loader=plan.module_loader, classic_teams=plan.classic_teams,
        sim_rb_injuries=plan.sim_rb_injuries, sim_realism=plan.sim_realism, preseason_warning=plan.franchise_economy,
        coach_carousel=plan.coach_carousel,
        standings_records=plan.standings_records, history_screen=plan.history_screen, franchise_history=plan.franchise_history, franchise_history_static_body=not (plan.k128_memory and plan.k128_roster_heap), speed_threshold=plan.speed_threshold,
        cpu_passer_iq=plan.cpu_passer_iq,
        cpu_clock2=plan.cpu_clock2,
        catch_snap_limit=plan.catch_snap_limit,
        scramble_blocking=plan.scramble_blocking, protection_calls=plan.protection_calls,
        audible_legend=_audible_panel_choice(plan) is not None,  # b780-p3
        lineup_roles=plan.depth_chart_rows,  # b780 sub1: the SPECIAL third-down back rides with the SPECIAL rows
        intro_autoskip=plan.intro_autoskip,  # b780-mem1
        injured_reserve=plan.modern_injured_reserve,
        ownership_guard=plan.console_memory == 128 and plan.injured_reserve_guard)  # b780 IR1
    # b81 I18: a late owner after force-out, in the first pass. integrator round 3: throw_tuning's executable-space step
    # asks for the same set (_apply_all front_office_delegation=...), and appending it later would move every later owner
    if plan.front_office_delegation:
        all_requests += tuple(_core_module("nfl2k5_front_office_delegation").REQUESTS)  # one ast.Assign of all_requests (test_b780_int_first_pass)
    if plan.read_option_runtime or plan.qb_spy:
        _step("play_intents")
        resolver = _core_module("nfl2k5_play_intents")
        if resolver is None:
            raise RuntimeError("The final playbook pairing module is not available in this build")
        spy_pairs = resolver.resolve_final_pairs(
            target, spy_pairs, progress=lambda msg: progress(msg, 0, 0))
    read_table, read_receipt = (tt.read_option_patch.compile_intent_table(spy_pairs)
                                if plan.read_option_runtime else (None, None))
    spy_table, spy_table_receipt = (tt.qb_spy_patch.compile_intent_table(spy_pairs)
                                    if plan.qb_spy else (None, None))
    if plan.read_option_runtime and not read_receipt["count"]:
        raise ValueError("Read option mesh controls need at least one paired authored read recipe")
    if plan.read_option_runtime or plan.qb_spy:
        _verify_play_intents(target, spy_pairs)
        receipt["play_intents_final"] = {
            **resolver.resolution_receipt(spy_pairs),
            "read_option_count": read_receipt["count"] if read_receipt else 0,
            "qb_spy_count": spy_table_receipt["count"] if spy_table_receipt else 0,
        }
        counts = receipt["play_intents_final"]
        receipt["play_intents_summary"] = (
            f"Final playbooks paired: {counts['read_option_count']} read option plays, "
            f"{counts['qb_spy_count']} QB spy assignments. EXPERIMENTAL / UNWITNESSED.")
    if plan.scorebug_runtime:
        _step("scorebug_runtime")
        progress("Installing team logos and scorebug effects (unwitnessed)", 0, 0)
        rec = _core_module("nfl2k5_scorebug_ingame").runtime_apply_in_place(target, with_kickoff=plan.kickoff_relocated, scorebug_folder=plan.scorebug_folder or None,
            widescreen=bool(plan.widescreen), watermark=plan.scorebug_watermark,
            keep_washington=plan.keep_washington_redskins,
            extra_requests=tuple(row for row in all_requests if row[0] not in {
                tt.scorebug_runtime_patch.OWNER, tt.kickoff_relocated_patch.OWNER}))
        receipt["steps"].append({"step": "scorebug_runtime", **rec})
    if plan.guardian_overlay:
        _step("guardian_overlay")
        rec = tt.guardian_resources.apply_to_image(
            target, guardian_everyone_practice=plan.guardian_everyone_practice, guardian_players=plan.guardian_players,
            extra_requests=tuple(row for row in all_requests if row[0] != tt.guardian_overlay_patch.OWNER))
        receipt["steps"].append({"step": "guardian_overlay", **rec})
    if ((plan.xbe_space or plan.kickoff_relocated) and not plan.scorebug_runtime
            or momentum_on or plan.read_option_runtime or plan.guardian_overlay or plan.my_career or plan.screen_hooks or plan.coverage_trail or plan.franchise_edit_player or plan.cpu_money_downs != "retail" or plan.accelerated_clock or plan.coin_defer or plan.decided_clock or plan.cpu_scrambles == "modern" or plan.weekly_prep or plan.weekly_prep_cpu or plan.weekly_prep_remember or plan.coach_ai or plan.playbook_pair or plan.deep_zone_facing or plan.deep_zone_bail
            or plan.reserves_16 or plan.created_teams_extra or plan.defensive_try or plan.zone_drop_cap or plan.all_stadiums or plan.coverage_slider or plan.scramble_tuning
            or plan.music_shuffle or plan.practice_squad_screen or plan.abilities or plan.qb_spy or plan.calendar_engine or plan.camera or plan.franchise_autosave
            or plan.historic_teams_quick_game or plan.espn25_more_moments or plan.historic_stock_books or plan.espn25_era_rules or r62.get("anniversary_kickoff") or r62.get("widescreen_menus") or r62.get("team_logo_swap") or r62.get("period_goalposts") or plan.k128_memory or plan.letter_grades or plan.honors_page
            or plan.return_coverage or plan.pass_protection or plan.pass_rush_stats or plan.cpu_passer_iq or plan.catch_snap_limit or plan.protection_calls or plan.audible_legend
            or plan.depth_chart_rows  # b780 sub1: the lineup roles owner rides with the SPECIAL rows
            or plan.history_screen or plan.franchise_history or bool(plan.speed_threshold) or plan.intro_autoskip):  # b780-int: reserved up front too
        _step("xbe_space")
        progress("Adding experimental extra patch space", 0, 0)
        playlist_selection, playlist_preflight = None, None
        if plan.music_shuffle:
            playlist = tt.music_playlist_patch
            playlist_selection = playlist.from_options(plan.music_shuffle_selection) if plan.music_shuffle_selection else playlist.Selection()
            library = _core_module("nfl2k5_music_banks")
            preview = library.plan(target, plan.music_library) if plan.music_library else None
            playlist_selection, playlist_preflight = library.playlist_preflight(
                target, plan.music_shuffle_selection, library_plan=preview)
        patched, space_receipt = tt._apply_all(
            _xbe_bytes(target), wanted=None, catch_slider=False, arc_table=False,
            xbe_space=plan.xbe_space, kickoff_relocated=plan.kickoff_relocated,
            scorebug_runtime=plan.scorebug_runtime, momentum=plan.momentum, momentum_contact=plan.momentum_contact,
            defensive_try=plan.defensive_try, zone_drop_cap=plan.zone_drop_cap, all_stadiums=plan.all_stadiums, coverage_slider=plan.coverage_slider, scramble_tuning=plan.scramble_tuning,
            music_shuffle=plan.music_shuffle, music_shuffle_selection=playlist_selection, practice_squad_screen=plan.practice_squad_screen,
            abilities=plan.abilities, abilities_off_week=plan.abilities_off_week, abilities_lock_right_stick=plan.abilities_lock_right_stick,
            abilities_lock_special_moves=plan.abilities_lock_special_moves, abilities_lock_speedster=plan.abilities_lock_speedster,
            abilities_right_stick_stars_only=plan.abilities_right_stick_stars_only,
            abilities_button_moves_stars_only=plan.abilities_button_moves_stars_only,
            abilities_charge_stars_only=plan.abilities_charge_stars_only, abilities_star_access=plan.abilities_star_access,
            qb_spy=plan.qb_spy, qb_spy_intent_table=spy_table,
            calendar_engine=plan.calendar_engine, camera=plan.camera, season_cap=plan.season_cap, practice_squad=plan.practice_squad, franchise_practice=plan.franchise_practice,
            dynamic_kickoff_settings=plan.dynamic_kickoff_settings,
            hair_styles=plan.hair_styles, cpu_qb_reads=bool(plan.cpu_qb_recheck),
            db_ball_play=plan.db_ball_play, db_dive_window=plan.db_dive_window, play_art_routes=plan.play_art_routes,
            team_number_scale=bool(plan.team_number_scale), run_blocking=plan.run_blocking, pass_protection=plan.pass_protection, pass_rush_stats=plan.pass_rush_stats, return_coverage=plan.return_coverage,
            qb_accuracy=plan.qb_accuracy, modern_force_out=plan.modern_force_out,
            practice_injuries=plan.practice_injuries, cpu_ball_carriers=plan.cpu_ball_carriers,
            cpu_runner_vision=plan.cpu_runner_vision,  # b780 cv2-runner
            star_retention=plan.star_retention, star_career=plan.star_career,
            franchise_draft_clock=plan.franchise_draft_clock, weekly_progression=plan.weekly_progression,
            player_progress=bool(plan.player_progress or plan.player_progress_visible), contract_college_guard=plan.contract_college_guard,
            sim_cb_tackles=plan.sim_cb_tackles, modern_clock_led=plan.modern_clock_led,
            module_loader=plan.module_loader, classic_teams=plan.classic_teams,
            sim_rb_injuries=plan.sim_rb_injuries, sim_realism=plan.sim_realism, preseason_warning=plan.franchise_economy,
            coach_carousel=plan.coach_carousel,
            standings_records=plan.standings_records, history_screen=plan.history_screen, franchise_history=plan.franchise_history, franchise_history_static_body=not (plan.k128_memory and plan.k128_roster_heap), speed_threshold=plan.speed_threshold,
            cpu_passer_iq=plan.cpu_passer_iq,
            cpu_clock2=plan.cpu_clock2,
            catch_snap_limit=plan.catch_snap_limit,
            scramble_blocking=plan.scramble_blocking, protection_calls=plan.protection_calls,
            audible_legend=_audible_panel_choice(plan) is not None,  # b780-p3
            lineup_roles=plan.depth_chart_rows,  # b780 sub1
            intro_autoskip=plan.intro_autoskip,  # b780-mem1
            injured_reserve=plan.modern_injured_reserve,  # b780 IR1
            ownership_guard=plan.console_memory == 128 and plan.injured_reserve_guard,
            front_office_delegation=plan.front_office_delegation,  # b81 I18 (integrator round 3): the same first-pass set as all_requests
            **{**r62, "read_option_intent_table": read_table, "modern_naming": False, "crib_reclaim": False})
        _write_xbe_bytes(target, patched)
        receipt["steps"].append({"step": "xbe_space", **space_receipt,
                                 **tt._grown_status_fields(patched),
                                 "read_option_intent_table": read_receipt, "qb_spy_intent_table": spy_table_receipt, "music_shuffle_preflight": playlist_preflight,
                                 "play_intents_final": receipt.get("play_intents_final"),
                                 "xbe_space": tt.xbe_space_patch.status(patched),
                                 "kickoff_relocated": tt.kickoff_relocated_patch.status(patched),
                                 "kickoff_relocated_settings": tt.kickoff_relocated_patch.read_settings(patched)})

    if coach_table_rows is not None:
        _install_coach_table(target, coach_table_rows, receipt, progress)

    if plan.music_library:
        _step("music_library")
        library = _core_module("nfl2k5_music_banks")
        progress("Planning your music library on the working image", 0, 0)
        preview = library.plan(target, plan.music_library)
        progress(f"Music output: {preview['layout']['image_size']:,} bytes; scratch: {preview['scratch_bytes']:,} bytes", 0, 0)
        with tempfile.TemporaryDirectory(prefix=".music-library-", dir=target.parent) as folder:
            destination = Path(folder) / target.name
            rec = library.rebuild(target, destination, plan.music_library, expected_plan=preview, progress=progress)
            os.replace(destination, target)
        receipt["steps"].append({"step": "music_library", "library": plan.music_library, **rec})

    # beta 66 (maumau78): the helmet finish is the final executable pass, after every allocator owner and a
    # possible music image rebuild, so Matte survives them and Glossy restores an already-Matte input.
    finish = _core_module("nfl2k5_helmet_finish")
    if finish is not None:
        try:
            current = _xbe_bytes(target)
        except (OSError, ValueError):
            # a synthetic or foreign image without a readable executable: nothing to restore; Matte still needs one
            if plan.helmet_finish == "matte":
                raise
            current = None
        if current is not None and (plan.helmet_finish == "matte" or finish.status(current) == "applied"):
            _step("helmet_finish")
            progress(f"Helmet finish: {plan.helmet_finish}", 0, 0)
            patched, finish_receipt = finish.apply(current, finish=plan.helmet_finish)
            _write_xbe_bytes(target, patched)
            finish.verify(_xbe_bytes(target), finish=plan.helmet_finish)
            receipt["steps"].append({"step": "helmet_finish", **finish_receipt})

    haze = _core_module("nfl2k5_weather_haze")
    if haze is not None:
        try:
            current = _xbe_bytes(target)
        except (OSError, ValueError):
            if plan.weather_haze:
                raise
            current = None
        if current is not None and (plan.weather_haze or haze.status(current) == "applied"):
            _step("weather_haze")
            progress("Applying existing dry-weather haze response", 0, 0)
            patched, haze_receipt = haze.apply(current, enabled=plan.weather_haze)
            _write_xbe_bytes(target, patched)
            haze.verify(_xbe_bytes(target), enabled=plan.weather_haze)
            receipt["steps"].append({"step": "weather_haze", **haze_receipt})
    # b76-k2: the number binder rewritten in place (no allocation), after the other executable owners
    kerning = _core_module("nfl2k5_number_kerning")
    if kerning is not None:
        try:
            current = _xbe_bytes(target)
        except (OSError, ValueError):
            if plan.number_kerning:
                raise
            current = None
        # Off leaves an already-kerned source as it is (the retail routine is not stored).
        if current is not None and plan.number_kerning:
            _step("number_kerning")
            progress("Jersey numbers: kerning the 1 in two-digit numbers", 0, 0)
            patched, kerning_receipt = kerning.apply(current, enabled=True)
            _write_xbe_bytes(target, patched)
            kerning.verify(_xbe_bytes(target), enabled=True)
            receipt["steps"].append({"step": "number_kerning", **kerning_receipt})
    modern = _core_module("nfl2k5_modern_color")
    if modern is not None:
        try:
            current = _xbe_bytes(target)
        except (OSError, ValueError):
            if plan.modern_color:
                raise
            current = None
        previous_colour = modern.read_image_receipt(source)
        previous_settings = previous_colour["settings"] if previous_colour else None
        if current is not None and (plan.modern_color or modern.xbe_status(current, previous_settings) in ("applied", "applied (custom)")):
            _step("modern_color_xbe")
            progress("Modern colour and lighting: light rigs", 0, 0)
            patched, modern_receipt = modern.apply(current, enabled=plan.modern_color, settings=plan.modern_color_settings, previous_settings=previous_settings)
            _write_xbe_bytes(target, patched)
            modern.verify(_xbe_bytes(target), enabled=plan.modern_color, settings=plan.modern_color_settings)
            receipt["steps"].append({"step": "modern_color_xbe", **modern_receipt})
    _step("verify_composed")
    progress("Verifying the composed disc", 0, 0)
    inspection = inspect(target, screen_timing=plan.screen_timing)
    readback_taken = None  # b81 #43 ruling 3: the readback the receipt carries, until the last step refreshes it
    if plan.hires_pack:
        _step("hires_pack")
        # Retain fixed-offset inspector results only with their pre-remap scope.
        receipt["pre_remap_inspection"] = inspection
        hires = _core_module("nfl2k5_hires_pack")
        with tempfile.TemporaryDirectory(prefix=".hires-", dir=target.parent) as folder:
            destination = Path(folder).resolve() / "image.iso"
            rec, layout_form = _hires_build_image(hires, plan, target, destination, progress)
            os.replace(destination, target)
        receipt["steps"].append({"step": "hires_pack", "layout_form": layout_form, **rec})
        receipt["result"] = {"path": str(target), "container": "xiso",
                             "hires_pack": rec["verification"]["status"], "hires_pack_details": rec,
                             "image_size": target.stat().st_size,
                             "image_sha256": rec["verification"]["output_sha256"],
                             "inspection_scope": "Final archive and XBE verified by identity; earlier patch states are in pre_remap_inspection"}
    else:
        receipt["result"] = inspection
        readback_taken = copy.deepcopy(inspection)  # b81 #43 ruling 3: refreshed after the last step
    if plan.modern_naming:
        _step("modern_naming")
        rec = tt._finish_naming_image(target, naming_digest, progress)
        receipt["steps"].append({"step": "modern_naming", **rec})
    if plan.reserves_16 or plan.created_teams_extra or capacity_records:
        _step("roster_arena_growth")
        rec = tt._finish_roster_arena_image(target, plan.reserves_16, plan.created_teams_extra, progress,
                                            capacity_records=capacity_records)
        receipt["steps"].append({"step": "roster_arena_growth", **rec})
    # b778-xs1: the Crib Trophy Room cut goes in before the Crib rebuild, which then also drops the four arcade game
    # files (nothing can open them any more); in place, no allocation.
    _apply_crib_trophy_room(plan, target, receipt, progress)
    if plan.crib_reclaim:
        _step("crib_reclaim")
        rec = tt._finish_crib_image(target, progress)
        receipt["steps"].append({"step": "crib_reclaim", **rec})
    # Outside Linebackers filter rows: decided after the LAST roster mutation (team names, imports, historic edits,
    # prospect names, user roster edits, arena growth) from a complete scan of every disc roster.
    olb_filtered = False
    pools_final = _core_module("nfl2k5_position_pools")
    run_olb_filter = bool(plan.position_pools) and pools_final is not None and is_image
    if not run_olb_filter and pools_final is not None and is_image:
        # A source that already carries the pools gets the same final decision; an executable that
        # cannot be read here was never patched by this build, so the rows are left alone.
        try:
            run_olb_filter = pools_final.status(_xbe_bytes(target)) == "applied"
        except Exception:  # noqa: BLE001
            run_olb_filter = False
    if run_olb_filter:
        _step("position_pool_filters")
        roster_scan = _tools_module("nfl2k5_roster_reclassify")
        if roster_scan is None or not callable(getattr(roster_scan, "olb_filter_policy", None)):
            raise RuntimeError("the roster scan for the Outside Linebackers rows is not available in this build")
        progress("Scanning every disc roster for outside linebackers", 0, 0)
        scan = roster_scan.olb_filter_policy(target)
        # Only the literal False from a complete scan certifies absence. Beta 65 ships the EDGE-only
        # product profile: an uncertified roster refuses the build instead of keeping OLB rows.
        if scan["roster_has_olb"] is not False:
            raise ValueError("The EDGE-only position build still contains enum-10 players or an incomplete "
                             "roster scan; reclassify every selectable roster before building")
        xbe, filter_receipt = pools_final.apply(_xbe_bytes(target), roster_has_olb=False)
        _write_xbe_bytes(target, xbe)
        overview_receipt = pools_final.apply_team_needs_image(target)
        receipt["steps"].append({"step": "position_pool_filters", "scan": scan,
                                 "compatibility_override": plan.position_pools_keep_olb,
                                 "xbe": filter_receipt, "team_needs_overview": overview_receipt,
                                 "experimental": True, "witnessed": False})
        olb_filtered = True
    if plan.rb_rename and is_image:
        _step("rb_rename_scenes")
        # b777-rb2: the two screen scenes that keep their own HB label (Roster Breakdown, TRAINING RESULTS),
        # same length in place, after the Team Needs overview rewrite above.
        progress("Renaming HB to RB on the roster and training screens", 0, 0)
        receipt["steps"].append({"step": "rb_rename_scenes", **_core_module("nfl2k5_rb_rename").apply_image(target)})
    if plan.modern_naming or plan.reserves_16 or plan.created_teams_extra or plan.crib_reclaim or olb_filtered:
        _step("verify_composed")
        if plan.hires_pack:
            # Preserve the archive verifier's final scope; do not rerun fixed-offset inspectors.
            receipt["result"].update(tt._grown_status_fields(_xbe_bytes(target)))
            receipt["result"]["image_size"] = target.stat().st_size
            receipt["result"]["image_sha256"] = _core_module("nfl2k5_music_archive").file_hash(target)
        else:
            receipt["result"] = inspect(target, screen_timing=plan.screen_timing)
            readback_taken = copy.deepcopy(receipt["result"])  # b81 #43 ruling 3
    if plan.espn25_rosters:
        _step("espn25_rosters")
        # Historic resource pass plus the guarded native reload repair, on the copy after relocations.
        progress("Applying historic moment rosters", 0, 0)
        module = _core_module("nfl2k5_espn25_rosters")
        historic_receipt = module.apply_to_image(target)
        receipt["steps"].append({"step": "espn25_rosters", **historic_receipt})
        if historic_receipt.get("moment_scan_ids_in_use"):
            # fx1 (review pr69 #2): this used to be a receipt key only. Say it in the build log and the receipt's
            # user notes; the data is unchanged (a hard refusal would stop every non-2026 main roster).
            note = ("Historic moment rosters: the main roster already uses head ids "
                    + ", ".join(map(str, historic_receipt["moment_scan_ids_in_use"]))
                    + ", so four moment players wear those players' heads. The SOFTDRINK 2026 roster leaves them free.")
            progress(note, 0, 0)
            receipt.setdefault("user_notes", []).append(note)
        receipt["result"]["espn25_rosters"] = module.image_status(target)
        if receipt["result"]["espn25_rosters"] != "applied":
            raise ValueError("the historic moment rosters failed their read-back on the copy")
    if plan.espn25_more_moments:
        _step("espn25_more_moments")
        # b765-a1: rows 26 to 51 and their team-season files, after every relocating pass; the executable half was
        # installed with the allocator owners. On a One-pool positions build the new files get the same historic
        # 4-3 reclassification the pools option gave the retail 75.
        progress("Adding historic Anniversary moments", 0, 0)
        module = _core_module("nfl2k5_espn25_more_moments")
        pools_now = _core_module("nfl2k5_position_pools")
        one_pool = bool(pools_now is not None and pools_now.status(_xbe_bytes(target)) == "applied")
        moments_receipt = module.apply_to_image(target, one_pool=one_pool, named=plan.espn25_named_previews)
        receipt["steps"].append({"step": "espn25_more_moments", **moments_receipt})
        receipt["result"]["espn25_more_moments"] = module.image_status(target)
        if receipt["result"]["espn25_more_moments"] != "applied" or module.status(_xbe_bytes(target)) != "applied":
            raise ValueError("the historic Anniversary moments failed their read-back on the copy")
        if plan.espn25_named_previews:
            receipt["result"]["espn25_named_previews"] = module.named_image_status(target)
            if (receipt["result"]["espn25_named_previews"] != "applied"
                    or _core_module("nfl2k5_moment_venues").status(_xbe_bytes(target)) != "applied"):
                raise ValueError("the named Anniversary previews failed their read-back")
            receipt["steps"].append({"step": "espn25_named_previews", "status": "applied", "rows": 51})
        # b76-m1: historic and moment teams on style 0 move to a spare style holding the RETAIL style-0 art, so the
        # 2026 art a project writes to style 0 (the project copy runs before these steps) shows on the current teams
        # only. The copies come from the retail source, never from the copy.
        _step("historic_styles")
        progress("Keeping the historic teams' retail uniforms and logos", 0, 0)
        styles = _core_module("nfl2k5_historic_styles")
        retail = require_step_source(source if _retail_source is None else _retail_source, "Historic team styles")
        styles_receipt = styles.apply_to_image(target, retail)
        receipt["steps"].append({"step": "historic_styles", **styles_receipt})
        for note in styles_receipt.get("user_notes", ()):    # b779-ce1: a replaced kit of the user's is said, not dropped
            progress(note, 0, 0)
            receipt.setdefault("user_notes", []).append(note)
        receipt["result"]["historic_styles"] = styles.image_status(target, retail)
        if receipt["result"]["historic_styles"] != "applied":
            raise ValueError("the historic team styles failed their read-back on the copy")
    if stock_bank is not None:
        _step("historic_stock_books")
        progress("Preserving stock books for historic teams", 0, 0)
        module = _core_module("nfl2k5_stock_books")
        bank_receipt = module.apply_to_image(target, stock_bank)
        receipt["steps"].append({"step": "historic_stock_books", **stock_receipt, **bank_receipt})
        receipt["result"]["historic_stock_books"] = module.image_status(target, stock_bank)
        if module.status(_xbe_bytes(target)) != "applied":
            raise ValueError("stock book resolver failed its read-back")
    if plan.historic_rosters_2026:
        _step("historic_rosters_2026")
        seasons = _core_module("nfl2k5_historic_rosters")
        progress("Writing the 75 historic season rosters", 0, 0)
        season_receipt = seasons.apply_to_image(target)
        receipt["steps"].append({"step": "historic_rosters_2026", **season_receipt})
        receipt["result"]["historic_rosters_2026"] = seasons.image_status(target)
    if loaded_espn25_plan is not None:
        _step("espn25_plan")
        # last of all: the music, hi-res, naming, arena and crib passes above may have relocated packs,
        # so the plan resolves SITU and the historic ROSTs through the copy's own XDVDFS/outer tables
        # here, after final resource relocation and before build() publishes the disposable output
        espn = _core_module("nfl2k5_espn25_scenarios")
        progress("Applying ESPN Anniversary edits", 0, 0)
        espn_receipt = espn.apply_to_image(target, loaded_espn25_plan)
        receipt["steps"].append({"step": "espn25_plan", **espn_receipt})
        receipt["result"]["espn25_plan"] = espn.status(target, loaded_espn25_plan)
        if receipt["result"]["espn25_plan"] != "applied":
            raise ValueError("the ESPN Anniversary edits failed their read-back on the copy")
    if is_image:
        # b773-i4: the five Anniversary era kits (a5k trades NE 11, PHI 14, NO 6, BAL 1, PIT 4) composed from their
        # donor kits as the v0.6 native repair did, after the roster labels and the historic spares (donors) exist.
        # The Unc Bowl finish below starts from the composed PIT 22A4; a Studio build used to leave it retail.
        era_kits = _core_module("nfl2k5_era_kits")
        if era_kits is not None:
            with _optional(receipt, target, progress, "era_kits"):
                progress("Composing the Anniversary era kits", 0, 0)
                era_receipt = era_kits.apply_to_image(target, lambda: require_step_source(
                    source if _retail_source is None else _retail_source, "Anniversary era kits"))
                if era_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "era_kits", **era_receipt})
        uniforms = _core_module("nfl2k5_unc_bowl_uniforms")
        if uniforms is None:
            raise RuntimeError("the Unc Bowl uniform repair module is not available in this build")
        with _optional(receipt, target, progress, "unc_bowl_uniforms"):
            uniforms_receipt = uniforms.apply_to_image(target)
            receipt["steps"].append({"step": "unc_bowl_uniforms", **uniforms_receipt})
            for note in uniforms_receipt.get("user_notes", ()):  # b778-bd1: a kit left as it is is said, not a late failure
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
        # b772-ny1: finish the known NYG home art after the project's uniform
        # layers. The native shoulder anNN textures use the plain jersey mips.
        numbers = _core_module("nfl2k5_nyg_numbers")
        if numbers is None:
            raise RuntimeError("the Giants shoulder-number repair module is not available in this build")
        with _optional(receipt, target, progress, "nyg_shoulder_numbers"):
            number_receipt = numbers.apply_to_image(target)
            if number_receipt["state"] == "applied":
                receipt["steps"].append({"step": "nyg_shoulder_numbers", **number_receipt})
        # b772-uf1: the 2026 home/away kit art the in-game uniform review found wrong (sleeve stacks, chest bands,
        # pants stripes, patches, helmet marks, Giants style 7 shoulder digits), pinned to the known kit spans.
        kit_fixes = _core_module("nfl2k5_kit_fixes_2026")
        if kit_fixes is None:
            raise RuntimeError("the 2026 kit art repair module is not available in this build")
        with _optional(receipt, target, progress, "kit_fixes_2026"):
            kit_receipt = kit_fixes.apply_to_image(target, keep_washington=plan.keep_washington_redskins)
            if kit_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026", **{k: v for k, v in kit_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"} for kit in kit_receipt["kits"]]})
        # b772-uf2: the 2026 alternate, throwback and Rivalries kit art the same review found wrong (second data file,
        # same compiler), pinned to the known kit spans after the home/away pass.
        with _optional(receipt, target, progress, "kit_fixes_2026_alts"):
            alt_receipt = kit_fixes.apply_alternates(target, keep_washington=plan.keep_washington_redskins)
            if alt_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_alts",
                                         **{k: v for k, v in alt_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"} for kit in alt_receipt["kits"]]})
        # b773-uf3: the uniform elements judged against the 2026 game highlights (the Washington helmet W, the Unc
        # Bowl Steelers nameplates and arm numbers, ...), a third pinned layer after the alternates.
        with _optional(receipt, target, progress, "kit_fixes_2026_uf3"):
            uf3_receipt = kit_fixes.apply_finish(target, keep_washington=plan.keep_washington_redskins)
            if uf3_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_uf3",
                                         **{k: v for k, v in uf3_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"} for kit in uf3_receipt["kits"]]})
        # b773-sea1: the Seattle helmet (logo fragment off the crown stripe, the helmet back's lines whole) and the
        # wolf-grey shoulder digits, a fourth pinned layer after uf3.
        with _optional(receipt, target, progress, "kit_fixes_2026_sea1"):
            sea1_receipt = kit_fixes.apply_seattle(target, keep_washington=plan.keep_washington_redskins)
            if sea1_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_sea1",
                                         **{k: v for k, v in sea1_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"} for kit in sea1_receipt["kits"]]})
        with _optional(receipt, target, progress, "kit_fixes_2026_ov1"):
            overlap_receipt = kit_fixes.apply_overlaps(target, keep_washington=plan.keep_washington_redskins)
            if overlap_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_ov1",
                                         **{k: v for k, v in overlap_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in overlap_receipt["kits"]]})
        # b776-fn2: the 2026 Bears and Chiefs nameplate letters (retail letter structure read from the source disc, in
        # the kit colours: the I, the W/M/N counters and the small c come back) and the redrawn 2026 Titans 7.
        # The runtime package check lists the module, so a release cannot ship without it (as pants_hem below).
        glyph_fixes = _core_module("nfl2k5_glyph_fixes_2026")
        if glyph_fixes is not None:
            with _optional(receipt, target, progress, "glyph_fixes_2026"):
                glyph_receipt = glyph_fixes.apply_to_image(target, lambda: require_step_source(
                    source if _retail_source is None else _retail_source, "2026 nameplate letters"))
                if glyph_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "glyph_fixes_2026",
                                             **{k: v for k, v in glyph_receipt.items() if k != "kits"},
                                             "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                      for kit in glyph_receipt["kits"]]})
        # b773-uf3: the 2026 Pittsburgh road miniature (schedule screens) with its Steelmark the right way up; only the
        # exact known art changes, retail and user art are left alone.
        uf3_icon = _core_module("nfl2k5_menu_icon_uf3")
        if uf3_icon is not None:
            with _optional(receipt, target, progress, "menu_icon_uf3"):
                icon_receipt = uf3_icon.apply_to_image(target)
                if icon_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "menu_icon_uf3", **icon_receipt})
        # b773-hu1: Washington's Team Select helmet cards and schedule miniatures carry the 2026 helmet W uf3 drew in
        # game; only the exact known card art changes, retail and user art are left alone.
        helmet_w = _core_module("nfl2k5_menu_helmet_w2026")
        if helmet_w is not None and not plan.keep_washington_redskins:
            with _optional(receipt, target, progress, "menu_helmet_w2026"):
                helmet_receipt = helmet_w.apply_to_image(target)
                if helmet_receipt["written"] or helmet_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "menu_helmet_w2026", **helmet_receipt})
        # b776-ku1: the Chiefs Team Select cards and schedule miniatures in the 2026 red (palette only, pinned slots).
        chiefs_menu = _core_module("nfl2k5_menu_chiefs_2026")
        if chiefs_menu is not None:
            with _optional(receipt, target, progress, "menu_chiefs_2026"):
                menu_receipt = chiefs_menu.apply_to_image(target)
                if menu_receipt["written"] or menu_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "menu_chiefs_2026", **menu_receipt})
        _apply_menu_helmet_fixes(plan, target, receipt, progress)
        # b773-pa1: the modern above-the-knee pants hem on every current-season kit (texture only: the pants, their
        # bump map and the sideline player), compiled after the uf3 finish; throwbacks keep their era hem.
        pants_hem = _core_module("nfl2k5_pants_hem_2026")
        if pants_hem is not None:
            with _optional(receipt, target, progress, "pants_hem_2026"):
                hem_receipt = pants_hem.apply_to_image(target, keep_washington=plan.keep_washington_redskins)
                if hem_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "pants_hem_2026",
                                             **{k: v for k, v in hem_receipt.items() if k != "kits"},
                                             "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                      for kit in hem_receipt["kits"]]})
        # b776-ku1 (Noah 10/18): the 2026 Chiefs home and road kits redone to the current look (red that reads as
        # Chiefs red through the in-game colour pipeline, Nike-era sleeve bands, socks, pants stripes, AFL patch,
        # arm numbers on the shoulder tops); after the pants hem, the last writer of 13H0/13A0. Pinned spans only.
        with _optional(receipt, target, progress, "kit_fixes_2026_ku1"):
            chiefs_receipt = kit_fixes.apply_chiefs(target, keep_washington=plan.keep_washington_redskins)
            if chiefs_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_ku1",
                                         **{k: v for k, v in chiefs_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in chiefs_receipt["kits"]]})
        # b777-sw1 (Noah 10/20): the sleeve swoosh centred on the sleeve on every 2026 kit, over the arm number where
        # the number sits on the sleeve, clear of numbers, stripes and logos; the last kit writer. Pinned spans only.
        with _optional(receipt, target, progress, "kit_fixes_2026_sw1"):
            swoosh_receipt = kit_fixes.apply_swooshes(target, keep_washington=plan.keep_washington_redskins)
            if swoosh_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_sw1",
                                         **{k: v for k, v in swoosh_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in swoosh_receipt["kits"]]})
        # b778-uf1 (SWeaR 10/21: Dallas Alternate 1 last names glitched): a nameplate takes the glyph metrics of the
        # letter atlas it carries (07H7/07A7 wear 07A0's letters), only when its measured atlas has that layout.
        with _optional(receipt, target, progress, "kit_fixes_2026_names"):
            names_fix_receipt = kit_fixes.apply_nameplates(target, keep_washington=plan.keep_washington_redskins)
            if names_fix_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_names",
                                         **{k: v for k, v in names_fix_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in names_fix_receipt["kits"]]})
        # b779-vk1 (SWeaR 10/27: the Vikings 2026 Alternate 2 is right on the field but wrong on the sideline):
        # the bench and far players are drawn from the kit's own chunk 51 splayer atlas, and the retail style slot
        # the alternate reused left its pants (and, for some slots, sleeve or helmet) in that atlas. The pass takes
        # the pinned 2026 alternates and repaints only the listed parts from the field colours (and, where the retail
        # slot's part is another design, the 2026 primary atlas). Pinned selectors and parts only.
        with _optional(receipt, target, progress, "sideline_2026"):
            sideline_receipt = kit_fixes.apply_sideline(target, keep_washington=plan.keep_washington_redskins)
            if sideline_receipt["state"] == "applied" and sideline_receipt["kits"]:
                receipt["steps"].append({"step": "sideline_2026",
                                         **{k: v for k, v in sideline_receipt.items() if k != "kits"},
                                         "kits": sideline_receipt["kits"]})
        if plan.espn25_more_moments:
            # b775-ek1 (Noah 10/17): every Anniversary side wears the uniform of its game. Missing looks become NEW
            # style indexes composed from kits already on the copy (read after every uniform writer above), labelled
            # only in the moments' team files so modern Team Select never offers them; then the 51 rows' selections.
            moment_kits = _core_module("nfl2k5_moment_kits")
            if moment_kits is None:
                raise RuntimeError("the Anniversary moment kits module is not available in this build")
            with _optional(receipt, target, progress, "moment_kits"):
                progress("Dressing the Anniversary teams in their game uniforms", 0, 0)
                # b779-ce1: a kit the user's own artwork cannot be composed into takes the retail chunk (or is left out)
                # and is named below; it used to stop the build hours in (Coach Edwards' project).
                kits_retail = lambda: require_step_source(source if _retail_source is None else _retail_source,
                                                          "Anniversary moment kits")
                kits_receipt = moment_kits.apply_to_image(target, retail=kits_retail)
                receipt["steps"].append({"step": "moment_kits", **kits_receipt})
                for note in kits_receipt.get("user_notes", ()):
                    progress(note, 0, 0)
                    receipt.setdefault("user_notes", []).append(note)
                receipt["result"]["moment_kits"] = moment_kits.image_status(target, retail=kits_retail)
                if receipt["result"]["moment_kits"] != "applied" and kits_receipt.get("state") != "skipped_all":
                    raise ValueError("the Anniversary moment kits failed their read-back on the copy")
        # b778-uf2 (Noah 10/22): the 2026 Jaguars nameplates on the retail letter structure (white letters with the
        # black outline on the teal home kit, black letters with their counters on the road and Bold City kits), then
        # every kit's nameplate hyphen solid; after the Anniversary moment kits, which copy kit packages.
        nameplate_fixes = _core_module("nfl2k5_nameplate_fixes_2026")
        if nameplate_fixes is None:
            raise RuntimeError("the 2026 nameplate fixes module is not available in this build")
        with _optional(receipt, target, progress, "nameplate_fixes_2026"):
            nameplate_receipt = nameplate_fixes.apply_to_image(
                target, lambda: require_step_source(source if _retail_source is None else _retail_source,
                                                    "Jaguars nameplates"))
            receipt["steps"].append({"step": "nameplate_fixes_2026", **nameplate_receipt})
    if is_image and plan.team_sleeves:
        # b778-sl1: after every uniform writer (the last is the Anniversary moment kits above), so the
        # Team palette a package carries is the final art. Data only: one .rdata flag and package palettes.
        sleeves = _core_module("nfl2k5_team_sleeves")
        if sleeves is None:
            raise RuntimeError("the team-coloured sleeves module is not available in this build")
        with _optional(receipt, target, progress, "team_sleeves"):
            progress("Making the long sleeves team-coloured", 0, 0)
            xbe, xbe_receipt = sleeves.apply(_xbe_bytes(target))
            _write_xbe_bytes(target, xbe)
            sleeves.verify(_xbe_bytes(target))
            keep = ()
            if plan.espn25_more_moments:
                # b778 bd3: the historic team styles pin their spares to the retail style-0 art; the Eagles' spare is the
                # retail era-9 package, which this pass would otherwise rewrite (the build's last read-back refused it).
                keep = _core_module("nfl2k5_historic_styles").retail_spare_selectors(
                    target, require_step_source(source if _retail_source is None else _retail_source, "Historic team styles"))
            sleeve_receipt = sleeves.apply_to_image(target, keep=keep)
            receipt["steps"].append({"step": "team_sleeves", "xbe": xbe_receipt, **sleeve_receipt})
            receipt["result"]["team_sleeves"] = "applied"
            if sleeve_receipt.get("skipped"):
                note = (f"Team-coloured sleeves: left {len(sleeve_receipt['skipped'])} uniform package(s) "
                        "with their own long-sleeve artwork.")
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
    _apply_roster_refresh(plan, target, receipt, progress)
    if plan.roster_edits:
        _step("qb_throw_power")
        # b77 q1: a roster-edits document may carry a qb_throw_power directive (the amount is its "add"). It runs after
        # every other roster writer (free agents, Anniversary imports, ESPN25 plans) so no later step overwrites a QB.
        # b81 rc review 3 (M16): after the dated roster refresh too, which creates quarterbacks (and may move a player to
        # or from QB): run before it, the 24 quarterbacks the refresh rates itself never got the curve (Dillon Gabriel
        # arm 37, Joe Milton 80, while Daniel Jones went 78 -> 91).
        qb_module = _core_module("nfl2k5_qb_throw_power")
        if qb_module is None:
            raise RuntimeError("the QB Throw Power module is not available in this build")
        qb_directive = qb_module.directive_of(_core_module("nfl2k5_roster_records").read_edits(Path(plan.roster_edits)))
        if qb_directive is not None:
            progress("Raising every quarterback's Throw Power", 0, 0)
            qb_receipt = qb_module.apply_image(target, qb_directive, progress=lambda message: progress(message, 0, 0))
            receipt["steps"].append({"step": "qb_throw_power", **qb_receipt})
    _apply_draft_pick_ownership(plan, target, receipt, progress)
    _apply_hback_roles(plan, target, receipt, progress)
    _apply_team_ratings(plan, target, receipt, progress)
    if holder_inherited is not None:
        edits = records.read_edits(Path(plan.roster_edits)) if plan.roster_edits else {}
        holders = tt.punter_holder_patch.apply_roster_defaults(
            target, holder_inherited, tt.punter_holder_patch.authored_holder_clubs(edits))
        receipt["steps"].append({"step": "holder_defaults", **holders})
        for note in holders["user_notes"]:
            progress(note, 0, 0)
            receipt.setdefault("user_notes", []).append(note)
    if plan.classic_teams and plan.historic_teams_quick_game and is_image:
        _step("classic_teams")
        # b775-ct1: last of the executable and roster writers: it reads the season route, the historic styles' spares,
        # the moment table, the final main roster (own faces, colleges) and appends its files after theirs.
        classic = _core_module("nfl2k5_classic_teams")
        if classic is None:
            raise RuntimeError("the classic teams module is not available in this build")
        progress("Adding the classic teams to Quick Game", 0, 0)
        retail = require_step_source(source if _retail_source is None else _retail_source, "Classic teams")
        classic_receipt = classic.apply_to_image(target, retail)
        receipt["steps"].append({"step": "classic_teams", **classic_receipt})
        for note in (classic_receipt.get("authored_kits") or {}).get("user_notes", ()):   # b779-ce1
            progress(note, 0, 0)
            receipt.setdefault("user_notes", []).append(note)
        receipt["result"]["classic_teams"] = classic.image_status(target, retail)
        if receipt["result"]["classic_teams"] != "applied":
            raise ValueError("the classic teams failed their read-back on the copy")
        if plan.classic_crowd and getattr(plan, "console_memory", None) == 64:   # b81 #43 ruling 2: refused, not left out
            raise ValueError(CLASSIC_CROWD_NEEDS_128)
        if plan.classic_crowd:
            # b81-seamen (the owner 11/25: "fans also wearing dolphins gear"): the Seamen's own crowd, right after the
            # classic teams: fourteen files from the user's own Dolphins crowd files and the redirect in its fixed page
            with _optional(receipt, target, progress, "classic_crowd"):
                crowd = _core_module("nfl2k5_classic_crowd")
                if crowd is None:
                    raise RuntimeError("the classic crowd module is not available in this build")
                progress("Classic teams: the Seamen's own crowd", 0, 0)
                crowd_receipt = crowd.apply_to_image(target, retail)
                receipt["steps"].append({"step": "classic_crowd", **crowd_receipt})
                receipt["result"]["classic_crowd"] = crowd.image_status(target, retail)
                if receipt["result"]["classic_crowd"] != "applied":
                    raise ValueError("the Seamen's crowd failed its read-back on the copy")
    if plan.classic_crowd and not (plan.classic_teams and plan.historic_teams_quick_game and is_image):
        # b81-seamen review N4: the option rides the classic teams; say why it did nothing
        note = ("The Seamen's own crowd was skipped: it is built only with Classic teams in Quick Game "
                "(and historic teams in Quick Game) on a disc image.")
        progress(note, 0, 0)
        receipt.setdefault("user_notes", []).append(note)
    if is_image and (plan.espn25_rosters or plan.espn25_more_moments or (plan.classic_teams and plan.historic_teams_quick_game)):
        _step("moment_scans")
        # b776-fs1 (Noah 10/18): after every roster writer, the retail face scans the 2026 league overwrote are copied
        # into unused head ids; the Anniversary and classic rosters above already point at them.
        scans = _core_module("nfl2k5_moment_scans")
        if scans is None:
            raise RuntimeError("the moment face scans module is not available in this build")
        progress("Copying retail face scans for the Anniversary and classic teams", 0, 0)
        scans_source = require_step_source(source if _retail_source is None else _retail_source, "Moment face scans")
        scans_receipt = scans.apply_to_image(target, scans_source)
        receipt["steps"].append({"step": "moment_scans", **scans_receipt})
        receipt["result"]["moment_scans"] = scans.image_status(target, scans_source)
        if receipt["result"]["moment_scans"] != "applied":
            raise ValueError("the moment face scans failed their read-back on the copy")
    if is_image:
        # b81-art (Noah 11/18: "Helmets also have duplicate holes/spots for the modernized design", and the old logo
        # showing beside the new one): the finished 2026 helmets lose the 2004 Revolution vents painted beside the
        # modern shell's own vents, the 2004 flag's outline and the old-logo pieces. The last uniform writer: the
        # Anniversary and classic kits above have read their donor kits, so nothing else sees the cleaned textures.
        # Pinned to the known finished spans; any other art (a user's own helmet) is left alone.
        b81_helmets = _core_module("nfl2k5_kit_fixes_2026")
        if b81_helmets is None:
            raise RuntimeError("the 2026 kit art repair module is not available in this build")
        with _optional(receipt, target, progress, "kit_fixes_2026_b81"):
            # b81 retail-free: the fill rules read the blank retail shell's painted vents from the user's own disc
            b81_receipt = b81_helmets.apply_helmets_b81(target, lambda: require_step_source(
                source if _retail_source is None else _retail_source, "2026 helmet cleanup"),
                keep_washington=plan.keep_washington_redskins)
            if b81_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_b81",
                                         **{k: v for k, v in b81_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in b81_receipt["kits"]]})
        # b81 stream-art (Noah 12/5: "the top of the seahawk logo above the eye has a stray line"): the 2004-logo
        # stroke above the eye on both logos of the Seahawks 2026 helmet, painted out in the Design Lab. Right after
        # the helmet cleanup above, whose finished helmets it was painted on; pinned to that art, so a user's own
        # helmet is left alone. (Its Team Select cards are touched up in the menu helmet card step.)
        sea_touchup = _core_module("nfl2k5_menu_helmet_fixes")
        if sea_touchup is not None:
            with _optional(receipt, target, progress, "kit_fixes_2026_b81s"):
                sea_receipt = sea_touchup.apply_helmet_touchups(target)
                if sea_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "kit_fixes_2026_b81s", **sea_receipt})
        # b81-uniforms (Noah 11/18: "some uniforms need work to look better and closer to irl ... goal is to match irl
        # as close as possible"): jersey, pants, sleeve, sock and digit textures corrected against this season's
        # game-highlight frames. After the helmet cleanup, for the same reason it runs last: no other kit reads these
        # textures any more. Pinned to the known finished spans; a user's own kit art is left alone.
        with _optional(receipt, target, progress, "kit_fixes_2026_b81u"):
            b81u_receipt = b81_helmets.apply_uniforms_b81(target,
                                                        keep_washington=plan.keep_washington_redskins)
            if b81u_receipt["state"] == "applied":
                receipt["steps"].append({"step": "kit_fixes_2026_b81u",
                                         **{k: v for k, v in b81u_receipt.items() if k != "kits"},
                                         "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                  for kit in b81u_receipt["kits"]]})
        # b81-uniforms: jersey digits redrawn against this season's frames (the Chargers' numbers stand upright), from
        # authored PNGs through the Studio's own digit route; pinned to the finished digits, so a user's own stay.
        b81u_digits = _core_module("nfl2k5_glyph_fixes_2026")
        if b81u_digits is not None:                 # as the first glyph pass: a build without the module goes on
            with _optional(receipt, target, progress, "glyph_fixes_2026_b81u"):
                b81u_digit_receipt = b81u_digits.apply_digits_b81(target, keep_washington=plan.keep_washington_redskins)
                if b81u_digit_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "glyph_fixes_2026_b81u",
                                             **{k: v for k, v in b81u_digit_receipt.items() if k != "kits"},
                                             "kits": [{k: v for k, v in kit.items() if k != "parts"}
                                                      for kit in b81u_digit_receipt["kits"]]})
        # b81-uniforms R54 (beta 81): the far-player atlas (chunk 51 splayer) pants and sleeves of each kit the uniform
        # pass changed, composed from the kit's own finished field texture by the sideline step's compose. After the
        # uniform pass, whose finished textures each rule pins; pinned to the atlas spans a v0.10 build holds here.
        with _optional(receipt, target, progress, "sideline_2026_b81u"):
            far_receipt = b81_helmets.apply_sideline_b81u(target,
                                                          keep_washington=plan.keep_washington_redskins)
            if far_receipt["state"] == "applied" and far_receipt["kits"]:
                receipt["steps"].append({"step": "sideline_2026_b81u",
                                         **{k: v for k, v in far_receipt.items() if k != "kits"},
                                         "kits": far_receipt["kits"]})
        # b81-uniforms (Noah 11/19, of the three strengths drawn from this season's close-ups: "B. Keep new."): the
        # jersey, sleeve and pants relief of every 2026 kit package, this season's construction at level B. Retail-free
        # (b81-retail-free-art): the base (the 2004 folds softened, the 2004 construction lifted out) is derived here
        # from the user's own disc (the retail 18H0 maps; each kit's own pants map), and only the authored differences
        # ship. Pinned to the bump spans a v0.10 build holds here; a user's own relief art stays.
        relief = _core_module("nfl2k5_relief_2026")
        if relief is not None:                      # as the glyph passes: a build without the module goes on
            with _optional(receipt, target, progress, "relief_2026_b81u"):
                relief_receipt = relief.apply_relief_b81u(target, lambda: require_step_source(
                    source if _retail_source is None else _retail_source, "2026 jersey relief"), progress=progress,
                    keep_washington=plan.keep_washington_redskins)
                if relief_receipt["state"] == "applied":
                    receipt["steps"].append({"step": "relief_2026_b81u",
                                             **{k: v for k, v in relief_receipt.items() if k != "kits"}})
            # b81-seamen (the owner 11/25: "seamen have a dolphins bump texture in their jersey, have them use a cleaner one"):
            # the classic Seamen kits (composed above from the Dolphins kits before any relief) take the 2026 relief with
            # no marks: plain fabric with this season's seams. Pinned spans only; a user's own relief art stays.
            if plan.classic_teams and plan.historic_teams_quick_game:
                with _optional(receipt, target, progress, "relief_2026_classic"):
                    classic_relief = relief.apply_relief_classic(target, lambda: require_step_source(
                        source if _retail_source is None else _retail_source, "classic Seamen jersey relief"),
                        progress=progress)
                    if classic_relief["state"] == "applied":
                        receipt["steps"].append({"step": "relief_2026_classic", **classic_relief})
        _apply_jaguars_logo_2026(plan, target, receipt, progress)
        _apply_uniform_fixes_b81s(plan, target, receipt, progress)
        _apply_washington_alt_logos(plan, target, receipt, progress)
    if loaded_weather_plan is not None:
        _step("weather_plan")
        weather = _core_module("nfl2k5_weather")
        progress("Applying saved stadium climate edits", 0, 0)
        climate_receipt = weather.apply_to_image(target, loaded_weather_plan)
        weather.verify(weather.load_resource(target), loaded_weather_plan)
        receipt["steps"].append({"step": "weather_plan", **climate_receipt})
        receipt["result"]["weather_plan"] = "applied"
    if plan.modern_color:
        with _optional(receipt, target, progress, "modern_color_bundles"):
            modern = _core_module("nfl2k5_modern_color")
            progress("Modern colour and lighting: stadium bundles", 0, 0)
            # b778 bd3 (from bf1): the classic teams paint the Seamen field on the unused s48 venue's nine bundles
            # before this step (classic_field). The grade leaves exactly those bundles ungraded; its receipt pins them
            # at their current, read-back classic bytes and records the narrower scope, so the 2026 venue art and every
            # later colour-aware writer still recognize them.
            excluded = ()
            if plan.classic_teams and plan.historic_teams_quick_game and is_image:
                from . import nfl2k5_classic_field as classic_field
                classic_retail = require_step_source(source if _retail_source is None else _retail_source, "Classic teams")
                if classic_field.status(target, classic_retail) != "applied":
                    raise ValueError("the classic teams' field is not in place before the colour grade")
                excluded = classic_field.BUNDLES
            bundle_receipt = modern.apply_to_image(target, progress=progress, settings=plan.modern_color_settings,
                                                   source_receipt=modern.read_image_receipt(source), exclude=excluded)
            receipt["steps"].append({"step": "modern_color_bundles", **{k: v for k, v in bundle_receipt.items() if k != "edits"}})
            for note in bundle_receipt.get("user_notes", ()):    # b791: textures kept retail are said, not only receipted
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
            receipt["result"]["modern_color"] = bundle_receipt["state"]
            receipt["result"]["modern_color_settings"] = bundle_receipt["settings"]
    if plan.modern_arrowhead:
        with _optional(receipt, target, progress, "modern_arrowhead"):
            arrowhead = _core_module("nfl2k5_modern_arrowhead")
            progress("Modern Arrowhead: stadium packages", 0, 0)
            # On a colour build this reads the RETAIL stadium bundles again, to
            # compose the arrowhead art with the graded field before writing. Those
            # bytes belong to the disc the user chose, never to ``plan.source``: on
            # a project build that is the project's private copy, which the copy
            # step above consumed (beta 74 moves it onto the output rather than
            # copying it 6 GB at a time), and the retail bundles in it may carry
            # the project's own texture edits besides. Reported by Smuzz on
            # 2026-09-21 as "[Errno 2] No such file or directory:
            # ...\.studio-build-aqijzioj\project\source.iso".
            retail = require_step_source(source if _retail_source is None else _retail_source, "Modern Arrowhead")
            arrowhead_receipt = arrowhead.apply_to_image(target, progress=progress, retail_source=retail)
            receipt["steps"].append({"step": "modern_arrowhead", **{k: v for k, v in arrowhead_receipt.items() if k != "edits"}})
            for note in arrowhead_receipt.get("user_notes", ()):    # b791: a field kept by the fallback is said, not a stop
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
            receipt["result"]["modern_arrowhead"] = "applied"
    if plan.modern_metlife:
        with _optional(receipt, target, progress, "modern_metlife"):
            # Same source rule as Arrowhead: a colour build composes the MetLife field art with the retail field
            # read from the disc the user chose. The venue name is written into the copy's own main ROST after
            # every roster owner above.
            metlife = _core_module("nfl2k5_modern_metlife")
            progress("Modern MetLife Stadium: Giants and Jets packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Modern MetLife Stadium")
            metlife_receipt = metlife.apply_to_image(target, progress=progress, retail_source=retail)
            receipt["steps"].append({"step": "modern_metlife", **{k: v for k, v in metlife_receipt.items() if k != "edits"}})
            receipt["result"]["modern_metlife"] = "applied"
    if plan.modern_venues_2026:
        with _optional(receipt, target, progress, "modern_venues_2026"):
            # b76-u4: every team's 2026 field and wall art in its home stadium. Same source rule as Arrowhead and
            # MetLife: on a colour build the field art is composed with the retail field read from the disc the user
            # chose; the Giants and Jets packages stay MetLife's, and Kansas City needs Modern Arrowhead off.
            venues26 = _core_module("nfl2k5_modern_venues_2026")
            progress("2026 venue art: home stadium packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "2026 venue art")
            venues_receipt = venues26.apply_to_image(target, plan.modern_venues_2026, progress=progress, retail_source=retail,
                                                     modern_arrowhead=plan.modern_arrowhead, sofi=plan.modern_sofi,
                                                     highmark=plan.modern_highmark, att=plan.modern_att,
                                                     levis=plan.modern_levis, allegiant=plan.modern_allegiant,
                                                     mercedes_benz=plan.modern_mercedes_benz,
                                                     usbank=plan.modern_usbank,
                                                     lucas_oil=plan.modern_lucas_oil, state_farm=plan.modern_state_farm,
                                                     hard_rock=plan.modern_hard_rock, gillette=plan.modern_gillette,
                                                     lambeau=plan.modern_lambeau, everbank=plan.modern_everbank,
                                                     keep_washington=plan.keep_washington_redskins)
            receipt["steps"].append({"step": "modern_venues_2026", **venues_receipt})
            receipt["result"]["modern_venues_2026"] = "applied"
    if plan.modern_metlife_model:
        with _optional(receipt, target, progress, "modern_metlife_model") as optional_step:
            optional_step.require("modern_metlife")
            # b76-u5: after the skin: the model stretch (stadium and intro cameras) of the eighteen bundles and the
            # 2026 superfans, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            metlife_model = _core_module("nfl2k5_metlife_model")
            progress("Modern MetLife model: Giants and Jets packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Modern MetLife model")
            model_receipt = metlife_model.apply_to_image(target, progress=progress, retail_source=retail)
            receipt["steps"].append({"step": "modern_metlife_model", **{k: v for k, v in model_receipt.items()
                                                                        if k not in ("bundles", "crowd")}})
            receipt["result"]["modern_metlife_model"] = "applied"
    if plan.modern_sofi:
        with _optional(receipt, target, progress, "modern_sofi"):
            # b76-u6: after Modern colour and the 2026 venue art: the eighteen Rams and Chargers packages (the field art
            # composed before the colour grade, the stadium, cameras and cityscape stretch) and the two stadium rows,
            # same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            sofi = _core_module("nfl2k5_sofi_model")
            progress("SoFi Stadium: Rams and Chargers packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "SoFi Stadium")
            sofi_receipt = sofi.apply_to_image(target, progress=progress, retail_source=retail,
                                                 art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_sofi", **sofi_receipt})
            receipt["result"]["modern_sofi"] = "applied"
    if plan.modern_highmark:
        with _optional(receipt, target, progress, "modern_highmark"):
            # b76-st: after Modern colour and the 2026 venue art: the nine Bills packages (the field composed before the
            # colour grade with the venue art folder's Bills end zones and midfield, the stadium, cameras and cityscape
            # stretch) and the s03 row, same-size writes compiled from the retail disc the user chose (the Arrowhead source
            # rule).
            highmark = _core_module("nfl2k5_highmark_model")
            progress("Highmark Stadium: Bills packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Highmark Stadium")
            highmark_receipt = highmark.apply_to_image(target, progress=progress, retail_source=retail,
                                                       art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_highmark", **highmark_receipt})
            receipt["result"]["modern_highmark"] = "applied"
    if plan.modern_att:
        with _optional(receipt, target, progress, "modern_att"):
            # b76-st2: after Modern colour and the 2026 venue art: the nine Cowboys packages (the field composed before the
            # colour grade with the venue art folder's Cowboys end zones and midfield, the stadium and camera stretch) and the
            # s07 row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            att = _core_module("nfl2k5_att_model")
            progress("AT&T Stadium: Cowboys packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "AT&T Stadium")
            att_receipt = att.apply_to_image(target, progress=progress, retail_source=retail,
                                             art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_att", **att_receipt})
            receipt["result"]["modern_att"] = "applied"
    if plan.modern_levis:
        with _optional(receipt, target, progress, "modern_levis"):
            # b76-st2: after Modern colour and the 2026 venue art: the nine 49ers packages (the field composed before the
            # colour grade with the venue art folder's 49ers end zones and midfield, the collapsed cityscape, the stadium and
            # camera stretch) and the s25 row, same-size writes compiled from the retail disc the user chose.
            levis = _core_module("nfl2k5_levis_model")
            progress("Levi's Stadium: 49ers packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Levi's Stadium")
            levis_receipt = levis.apply_to_image(target, progress=progress, retail_source=retail,
                                                 art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_levis", **levis_receipt})
            receipt["result"]["modern_levis"] = "applied"
    if plan.modern_allegiant:
        with _optional(receipt, target, progress, "modern_allegiant"):
            # b76-st2: after Modern colour and the 2026 venue art: the nine Raiders packages (the field composed before the
            # colour grade with the venue art folder's Raiders end zones and midfield, the stadium and camera stretch) and
            # the s20 row, same-size writes compiled from the retail disc the user chose.
            allegiant = _core_module("nfl2k5_allegiant_model")
            progress("Allegiant Stadium: Raiders packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Allegiant Stadium")
            allegiant_receipt = allegiant.apply_to_image(target, progress=progress, retail_source=retail,
                                                         art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_allegiant", **allegiant_receipt})
            receipt["result"]["modern_allegiant"] = "applied"
    if plan.modern_mercedes_benz:
        with _optional(receipt, target, progress, "modern_mercedes_benz"):
            # b76-st2: after Modern colour and the 2026 venue art: the nine Falcons packages (the field composed before the
            # colour grade with the venue art folder's Falcons end zones and midfield, the stadium and camera stretch) and
            # the s01 row, same-size writes compiled from the retail disc the user chose.
            mercedes_benz = _core_module("nfl2k5_mercedes_benz_model")
            progress("Mercedes-Benz Stadium: Falcons packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Mercedes-Benz Stadium")
            mercedes_benz_receipt = mercedes_benz.apply_to_image(target, progress=progress, retail_source=retail,
                                                                 art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_mercedes_benz", **mercedes_benz_receipt})
            receipt["result"]["modern_mercedes_benz"] = "applied"
    if plan.modern_usbank:
        with _optional(receipt, target, progress, "modern_usbank"):
            # b76-st3: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Vikings packages (the
            # field composed before the colour grade with the venue art folder's Vikings end zones and midfield head, its
            # turf and apron on the Modern surfaces palette; the stadium and camera stretch) and the s15 row, same-size
            # writes compiled from the retail disc the user chose (the Arrowhead source rule).
            usbank = _core_module("nfl2k5_usbank_model")
            progress("U.S. Bank Stadium: Vikings packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "U.S. Bank Stadium")
            usbank_receipt = usbank.apply_to_image(target, progress=progress, retail_source=retail,
                                                   art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_usbank", **usbank_receipt})
            receipt["result"]["modern_usbank"] = "applied"
    if plan.modern_lucas_oil:
        with _optional(receipt, target, progress, "modern_lucas_oil"):
            # b76-st3: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Colts packages (the field
            # composed before the colour grade with the venue art folder's Colts end zones and midfield, its turf and apron on
            # the Modern surfaces palette; the stadium and camera stretch) and the s11 row, same-size writes compiled from the
            # retail disc the user chose (the Arrowhead source rule).
            lucas_oil = _core_module("nfl2k5_lucas_oil_model")
            progress("Lucas Oil Stadium: Colts packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Lucas Oil Stadium")
            lucas_oil_receipt = lucas_oil.apply_to_image(target, progress=progress, retail_source=retail,
                                                         art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_lucas_oil", **lucas_oil_receipt})
            receipt["result"]["modern_lucas_oil"] = "applied"
    if plan.modern_state_farm:
        with _optional(receipt, target, progress, "modern_state_farm"):
            # b76-st3: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Cardinals packages (the
            # field composed before the colour grade with the venue art folder's Cardinals end zones and midfield, its grass
            # and apron on the Modern surfaces palette; the collapsed cityscape, the stadium and camera stretch) and the s00
            # row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            state_farm = _core_module("nfl2k5_state_farm_model")
            progress("State Farm Stadium: Cardinals packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "State Farm Stadium")
            state_farm_receipt = state_farm.apply_to_image(target, progress=progress, retail_source=retail,
                                                           art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_state_farm", **state_farm_receipt})
            receipt["result"]["modern_state_farm"] = "applied"
    if plan.modern_hard_rock:
        with _optional(receipt, target, progress, "modern_hard_rock"):
            # b76-st4: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Dolphins packages (the
            # field composed before the colour grade with the venue art folder's Dolphins end zones and midfield, its grass
            # and apron on the Modern surfaces palette; the collapsed cityscape, the stadium and camera stretch) and the s14
            # row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            hard_rock = _core_module("nfl2k5_hard_rock_model")
            progress("Hard Rock Stadium: Dolphins packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Hard Rock Stadium")
            hard_rock_receipt = hard_rock.apply_to_image(target, progress=progress, retail_source=retail,
                                                         art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_hard_rock", **hard_rock_receipt})
            receipt["result"]["modern_hard_rock"] = "applied"
    if plan.modern_gillette:
        with _optional(receipt, target, progress, "modern_gillette"):
            # b76-st4: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Patriots packages (the
            # field composed before the colour grade with the venue art folder's Patriots end zones and midfield, its grass
            # and apron on the Modern surfaces palette; the collapsed cityscape, the stadium and camera stretch) and the s16
            # row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            gillette = _core_module("nfl2k5_gillette_model")
            progress("Gillette Stadium: Patriots packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Gillette Stadium")
            gillette_receipt = gillette.apply_to_image(target, progress=progress, retail_source=retail,
                                                       art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_gillette", **gillette_receipt})
            receipt["result"]["modern_gillette"] = "applied"
    if plan.modern_lambeau:
        with _optional(receipt, target, progress, "modern_lambeau"):
            # b76-st4: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Packers packages (the
            # field composed before the colour grade with the venue art folder's Packers end zones and midfield, its grass
            # and apron on the Modern surfaces palette; the collapsed cityscape, the stadium and camera stretch) and the s10
            # row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule).
            lambeau = _core_module("nfl2k5_lambeau_model")
            progress("Lambeau Field: Packers packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Lambeau Field")
            lambeau_receipt = lambeau.apply_to_image(target, progress=progress, retail_source=retail,
                                                     art_root=plan.modern_venues_2026 or None)
            receipt["steps"].append({"step": "modern_lambeau", **lambeau_receipt})
            receipt["result"]["modern_lambeau"] = "applied"
    if plan.modern_everbank:
        with _optional(receipt, target, progress, "modern_everbank"):
            # b76-st4: after Modern colour and the 2026 venue art, before Modern surfaces: the nine Jaguars packages (the
            # field composed before the colour grade with the venue art folder's Jaguars end zones and midfield, its grass
            # and apron on the Modern surfaces palette; the collapsed cityscape, the stadium and camera stretch) and the s12
            # row, same-size writes compiled from the retail disc the user chose (the Arrowhead source rule); the 2026
            # construction (modern_everbank_construction, on by default) or the 2025 stadium.
            everbank = _core_module("nfl2k5_everbank_model")
            progress("EverBank Stadium: Jaguars packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "EverBank Stadium")
            everbank_receipt = everbank.apply_to_image(target, progress=progress, retail_source=retail,
                                                       art_root=plan.modern_venues_2026 or None,
                                                       construction=plan.modern_everbank_construction)
            receipt["steps"].append({"step": "modern_everbank", **everbank_receipt})
            receipt["result"]["modern_everbank"] = "applied"
            # The construction sub-option is read back from the copy now: the build's inspection ran before this step, on
            # the retail Jaguars packages, so the receipt (and the summary) said "retail" for a disc built with the 2026
            # construction on (candidate E, 2026-09-28; the disc itself reads on).
            receipt["result"]["modern_everbank_construction"] = everbank.construction_status(target)
    if plan.modern_board_kit:
        with _optional(receipt, target, progress, "modern_board_kit"):
            # b76-st5: after Modern colour and the 2026 venue art (which may repaint these stadium scenes' textures): the
            # stadium scenes of the kit's venues renovated in place (geometry only; every texture keeps its index and
            # bytes), and both options' receipts take the new bundle hashes
            board_kit = _core_module("nfl2k5_board_kit")
            progress("Modern stadium boards", 0, 0)
            board_receipt = board_kit.apply_to_image(target, progress=progress, **_board_kit_options(plan))
            receipt["steps"].append({"step": "modern_board_kit", **board_receipt})
            receipt["result"]["modern_board_kit"] = "applied"
            if board_receipt.get("skipped"):  # the Build page names the stadiums that stayed as they were
                receipt["result"]["modern_board_kit_skips"] = [row["stadium"] for row in board_receipt["skipped"]]
    if plan.modern_practice_field:
        with _optional(receipt, target, progress, "modern_practice_field"):
            # b76-pf: after Modern colour and before Modern playing surfaces (which leaves s32 alone): the nine practice
            # field packages (s32): the stadium, cityscape and camera stretch compiled from the retail disc the user chose,
            # the practice field composed on the retail field (its art, then Modern colour's grade, then job tf's G-A surface
            # with tf's detail normal and divots), the 2026 venue art folder's current NFL shield at midfield when that
            # folder is given (league marks never ship), the colour receipt kept reading applied. Same-size writes; the row
            # is not written.
            practice = _core_module("nfl2k5_practice_field_model")
            progress("Modern practice facility: practice field packages", 0, 0)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Modern practice facility")
            practice_receipt = practice.apply_to_image(target, progress=progress, retail_source=retail,
                                                       art_root=plan.modern_venues_2026 or None,
                                                       team_logo=plan.modern_practice_field_team_logo)
            receipt["steps"].append({"step": "modern_practice_field", **practice_receipt})
            for note in practice_receipt.get("user_notes", ()):    # b791: kept divots are said, not a stop
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
            receipt["result"]["modern_practice_field"] = "applied"
    stadium_shadow = _core_module("nfl2k5_stadium_shadow")
    # b791-h3: a stadium that was left out keeps its retail bundles, so it gets no modern stadium's shadow either.
    shadow_venues = sorted({p for key, venues in (stadium_shadow.OPTION_VENUES.items() if stadium_shadow else ())
                            if getattr(plan, key, False) is True and not build_steps.left_out(receipt, key)
                            for p in venues})
    if shadow_venues:
        with _optional(receipt, target, progress, "stadium_shadows"):
            # b77 st1: after every stadium writer and before Modern playing surfaces: each modern stadium's afternoon field
            # shadow is cast from the stadium its bundle now carries, under the retail venue's sun (a closed roof casts
            # none, as retail's domes); the shadow texture's fixed span only, and Modern colour's and the 2026 venue art's
            # receipts take the new bundle hashes.
            progress("Stadium shadows", 0, 0)
            shadow_receipt = stadium_shadow.apply_to_image(target, shadow_venues, progress=progress)
            receipt["steps"].append({"step": "stadium_shadows", **shadow_receipt})
            receipt["result"]["stadium_shadows"] = shadow_receipt["state"]
    if plan.modern_surfaces:
        with _optional(receipt, target, progress, "modern_surfaces"):
            # b76-tf: LAST of the stadium writers (after Modern colour, Arrowhead, MetLife and its model, the 2026 venue art,
            # SoFi and Highmark): repaints each home field's surface over whatever they left, refits every field in its
            # fixed span and keeps their receipts reading applied. Same-size writes on the copy; no retail source needed.
            surfaces = _core_module("nfl2k5_modern_surfaces")
            progress("Modern playing surfaces: home-venue fields", 0, 0)
            surface_options = {}
            # b791-h3: the loans only exist when the 2026 venue art was written (not left out).
            if plan.modern_venues_2026 and not build_steps.left_out(receipt, "modern_venues_2026"):
                venues = _core_module("nfl2k5_modern_venues_2026")
                full_normals = venues.field_prefix_loan_prefixes(plan.modern_venues_2026,
                                                                 keep_washington=plan.keep_washington_redskins)
                if full_normals:
                    surface_options["preserve_full_normal_prefixes"] = full_normals
                normal_loans = venues.field_normal_loan_prefixes(plan.modern_venues_2026,
                                                                 keep_washington=plan.keep_washington_redskins)
                if normal_loans:
                    surface_options["field_normal_loan_prefixes"] = normal_loans
                # gr3: PIT's late midfield compresses the surfaced normal for its loan, so it takes the tiled art
                midfield_loans = venues.midfield_normal_loan_prefixes(plan.modern_venues_2026)
                if midfield_loans:
                    surface_options["tiled_normal_prefixes"] = midfield_loans
            surfaces_receipt = surfaces.apply_to_image(target, progress=progress, **surface_options)
            receipt["steps"].append({"step": "modern_surfaces", **surfaces_receipt})
            for note in surfaces_receipt.get("user_notes", ()):    # b791: a kept divot layer or bundle is said, not a stop
                progress(note, 0, 0)
                receipt.setdefault("user_notes", []).append(note)
            receipt["result"]["modern_surfaces"] = surfaces_receipt["state"]
    if plan.modern_venues_2026:
        with _optional(receipt, target, progress, "missing_midfield") as optional_step:
            optional_step.require("modern_venues_2026")
            # s2: PIT borrows losslessly from the completed field detail-normal map.
            # Keep this after surfaces so its full-resolution normal art is retained.
            midfield = _core_module("nfl2k5_midfield_art")
            midfield_receipt = midfield.apply_late_to_image(target, plan.modern_venues_2026, progress=progress)
            if midfield_receipt is not None:
                receipt["steps"].append({"step": "missing_midfield", **midfield_receipt})
    _apply_playoff_field_art(plan, target, receipt, progress)
    if plan.espn_marks_2026:
        with _optional(receipt, target, progress, "espn_marks_2026"):
            # Four fixed-span GAMEDATA resources, compiled from the copy's own retail spans and resolved through
            # its own XDVDFS and outer tables, so a relocating pass above cannot misplace them.
            # b76 c1: with the sprite scorebug (installed above) the marks accept its appended resources and it accepts
            # the marks; the layout folder lets the marks recognize a scorebug built from the user's own layout.
            marks = _core_module("nfl2k5_espn_marks")
            progress("ESPN presentation marks (2026)", 0, 0)
            marks_receipt = marks.apply_to_image(target, progress=progress, marks_pack=plan.official_marks_pack,
                                                 sprite_folder=(plan.scorebug_folder or None) if plan.scorebug_runtime else None)
            receipt["steps"].append({"step": "espn_marks_2026", **marks_receipt})
            receipt["result"]["espn_marks_2026"] = marks_receipt["state"]
    if plan.espn_wipes_boards_2026:  # b76-p2
        with _optional(receipt, target, progress, "espn_wipes_boards_2026"):
            # Six fixed-span scene resources (three raw MRKS wipes, three VC-LZ scenes), compiled from the copy's own
            # retail spans and resolved through its own XDVDFS and outer tables after every relocating pass above.
            wipes = _core_module("nfl2k5_espn_wipes_boards")
            progress("ESPN 2026 wipes and boards", 0, 0)
            wipes_receipt = wipes.apply_to_image(target, progress=progress, marks_pack=plan.official_marks_pack)
            receipt["steps"].append({"step": "espn_wipes_boards_2026", **wipes_receipt})
            receipt["result"]["espn_wipes_boards_2026"] = wipes_receipt["state"]
    if plan.kick_meter_2026:  # b76-km
        with _optional(receipt, target, progress, "kick_meter_2026"):
            # Three fixed-span gamedata.iff scenes (KickArrow, KickMeter, windmeter), compiled from the copy's own retail
            # spans and resolved through its own XDVDFS and outer tables after every relocating pass above. With the
            # sprite scorebug (installed above) they accept its appended resources and it accepts them.
            kick_meter = _core_module("nfl2k5_kick_meter_2026")
            progress("Kick meter (2026 ESPN style)", 0, 0)
            kick_receipt = kick_meter.apply_to_image(target, progress=progress,
                                                     sprite_folder=(plan.scorebug_folder or None) if plan.scorebug_runtime else None)
            receipt["steps"].append({"step": "kick_meter_2026", **kick_receipt})
            receipt["result"]["kick_meter_2026"] = kick_receipt["state"]
    if plan.modern_goalposts:  # b77-v1
        with _optional(receipt, target, progress, "modern_goalposts"):
            # Two fixed-span gamedata.iff scenes (goalpost_shadow, goalpost), found through the copy's own XDVDFS, outer and
            # chunk tables after every relocating pass above and compiled from their own retail spans, then three in-place
            # executable operands with the .text digest re-sealed (after every executable writer above). Composes with the
            # sprite scorebug, the ESPN presentation marks and the kick meter (their gamedata.iff rule accepts these spans).
            goalposts = _core_module("nfl2k5_modern_goalposts")
            progress("Modern goalposts", 0, 0)
            goal_receipt = goalposts.apply_to_image(target, progress=progress)
            receipt["steps"].append({"step": "modern_goalposts", **goal_receipt})
            receipt["result"]["modern_goalposts"] = goal_receipt["state"]
    if plan.modern_coaches:  # b77-co1
        with _optional(receipt, target, progress, "modern_coaches"):
            # 32 fixed-span coach scenes (cNN.iff chunk 0), two raw portrait spans in Portrait.iff and two 16-bit coach-record
            # photo ids in the main roster, found through the copy's own outer table after every relocating pass and every
            # roster writer above (a roster whose Dallas or Washington coach names another picture keeps it).
            coaches = _core_module("nfl2k5_modern_coaches")
            progress("2026 head coaches", 0, 0)
            coach_receipt = coaches.apply_to_image(target, progress=progress)
            receipt["steps"].append({"step": "modern_coaches", **coach_receipt})
            receipt["result"]["modern_coaches"] = coach_receipt["state"]
    if plan.modern_fans:  # b77-fr1
        with _optional(receipt, target, progress, "modern_fans"):
            # the 32 clubs' crowd texture sets (four families of 85 outers, standalone TXTR chunks), fixed spans found
            # through the copy's own outer and chunk tables after every relocating pass
            fans = _core_module("nfl2k5_modern_fans")
            progress("2026 fans", 0, 0)
            fan_receipt = fans.apply_to_image(target, progress=progress,
                                              keep_washington=plan.keep_washington_redskins)
            receipt["steps"].append({"step": "modern_fans", **fan_receipt})
            receipt["result"]["modern_fans"] = fan_receipt["state"]
    if plan.modern_officials:  # b77-rf1
        with _optional(receipt, target, progress, "modern_officials"):
            # the referee scene, the caps TSET and the seven number TXTR chunks of gamedata.iff: fixed spans found by kind
            # and name through the copy's own outer and chunk tables after every pass that re-lays gamedata.iff
            officials = _core_module("nfl2k5_modern_officials")
            progress("2025-26 officials", 0, 0)
            official_receipt = officials.apply_to_image(target, progress=progress)
            receipt["steps"].append({"step": "modern_officials", **official_receipt})
            receipt["result"]["modern_officials"] = official_receipt["state"]
    if plan.modern_helmets:
        with _optional(receipt, target, progress, "modern_helmets"):
            # b76-hm: after every relocating pass, the historic rosters, One-pool positions and the Guardian overlay (the
            # historic fix is field level, the player scenes commute with the overlay's shell B).
            helmets = _core_module("nfl2k5_modern_helmets")
            progress("Modern helmets and facemasks", 0, 0)
            helmets_receipt = helmets.apply_to_image(target, progress=progress)
            receipt["steps"].append({"step": "modern_helmets", **helmets_receipt})
            receipt["result"]["modern_helmets"] = helmets_receipt["status"]
    if plan.hair_styles:
        _step("hair_styles")
        # b775-hs1: after Modern helmets (its in-place scene writes are judged under the hair growth) and after every
        # executable writer: the two player scenes grow, nine hair textures are appended to outer 3 (pack 0 is
        # rewritten at the end of the copy), then the late allocator owner and its hook go into default.xbe.
        hair = _core_module("nfl2k5_hair_styles")
        progress("Hair styles: player models and hair textures", 0, 0)
        hair_receipt = hair.apply_to_image(target, progress=progress)
        hair_xbe, hair_xbe_receipt = hair.apply(_xbe_bytes(target))
        _write_xbe_bytes(target, hair_xbe)
        # the 2026 assignments (data/nfl2k5_hair_styles_2026_roster_edits.json, sourced per player) go into the main
        # roster here, after every roster writer, and only when it is the 2026 league roster they were made on
        hair_roster = hair.apply_assignments(target)
        if hair.image_status(target) != "applied":
            raise RuntimeError("Hair styles: the output image does not read back as applied")
        receipt["steps"].append({"step": "hair_styles", **{k: v for k, v in hair_receipt.items() if k != "scenes"},
                                 "scenes": [{k: v for k, v in r.items() if k in ("key", "growth", "added_vertices")}
                                            for r in hair_receipt.get("scenes", [])],
                                 "xbe": {k: v for k, v in hair_xbe_receipt.items() if k != "edits"},
                                 "roster": hair_roster})
        receipt["result"]["hair_styles"] = "applied"
    if plan.cpu_qb_zone_windows or plan.cpu_qb_recheck or plan.cpu_qb_tiers or plan.db_ball_play:
        # b776-ai2: the CPU AI owners are the last executable writers. Their allocations are late owners placed after
        # hair_styles (nfl2k5_xbe_space.LATE_OWNERS), so this step must follow it and nothing else moves.
        _apply_cpu_ai(plan, target, receipt, progress)
    _apply_play_art_routes(plan, target, receipt, progress)  # b776-pa2: the last allocator owner
    if _commentary_final_wanted(plan, loaded_espn25_plan):
        # b77-c2: the last roster writer has run (main roster, historic and Anniversary files, the user's Anniversary
        # edits, the historic helmets). The final commentary pass gives every other ROST resource the play-by-play
        # ids the main roster's final pass gives its own, and retires the recorded "double zero" cue that older
        # saves and highlights still carry. Only pbp_id words and one cue-table byte change; see
        # nfl2k5_commentary_final.
        final = _core_module("nfl2k5_commentary_final")
        if final is not None:
            _step("commentary_final")
            progress("Final commentary pass: historic rosters and the double-zero cue", 0, 0)
            final_receipt = final.apply(target, progress=lambda message: progress(message, 0, 0))
            receipt["steps"].append({"step": "commentary_final", **final_receipt})
    # Repair only the byte-pinned 2026 Denver miniature after project imports.
    # Retail and custom art do not match the pin and remain untouched.
    if is_image:
        icons = _core_module("nfl2k5_menu_icon_orientation")
        with _optional(receipt, target, progress, "menu_icon_orientation"):
            icon_receipt = icons.apply_to_image(target)
            receipt["steps"].append({"step": "menu_icon_orientation", **icon_receipt})
    if plan.rookie_faces and is_image:
        _step("rookie_faces")
        # b778-rh1: after every portrait and roster writer above (project art, coaches, moment scans, classic teams,
        # the final commentary pass): the new aggregate copies every portrait as it now stands, and the bank ids are
        # checked against every roster on the copy.
        faces = _core_module("nfl2k5_rookie_faces")
        progress("Rookie faces: new draft headshots", 0, 0)
        alien = _core_module("nfl2k5_alien_prospect") if plan.alien_prospect else None  # b778-ee1
        extras = {} if alien is None else dict(extra_faces=[alien.portrait_face()], extra_appended=alien.appended(target))
        # b779-pt1: the real free agents' official-headshot portraits ride the same record (ids 30000..30999)
        real = _core_module("nfl2k5_real_portraits")
        real_faces = [] if real is None else real.prepare(target)
        if real_faces:
            extras["extra_faces"] = [*extras.get("extra_faces", []), *real_faces]
        faces_receipt = faces.apply_to_image(target, _xbe_bytes, _write_xbe_bytes,
                                             progress=lambda message: progress(message, 0, 0), **extras)
        receipt["steps"].append({"step": "rookie_faces", **faces_receipt})
        receipt["result"]["rookie_faces"] = faces_receipt["state"]
        if real_faces:
            real_receipt = real.apply_assignments(target)
            receipt["steps"].append({"step": "real_portraits", "faces": len(real_faces), **real_receipt})
            receipt["result"]["real_portraits"] = real_receipt["status"]
        if alien is not None:
            # b778-ee1: his portrait and face outers rode the rookie-faces rewrite above; now the gray skin textures
            # (outer 3, before any hair-style textures) and the executable (in place, zero allocator bytes).
            progress("Alien prospect", 0, 0)
            alien_receipt = alien.apply_to_image(target, _xbe_bytes, _write_xbe_bytes,
                                                 progress=lambda message: progress(message, 0, 0))
            receipt["steps"].append({"step": "alien_prospect", **alien_receipt})
            receipt["result"]["alien_prospect"] = alien_receipt["state"]
    if is_image:
        _apply_player_faces_b81(plan, target, receipt, progress)
    # Last resource pass, still inside build()'s disposable output transaction.
    if plan.trim_intro_videos:
        _step("trim_intro_videos")
        intro = _core_module("nfl2k5_intro_videos")
        progress("Trimming intro videos", 0, 0)
        cut = intro.finish_output(target, progress)
        receipt["steps"].append({"step": "trim_intro_videos", **cut})
        receipt["intro_video_disc_bytes_freed"] = cut["plan"]["disc_bytes_reclaimed"]
        receipt["intro_video_payload_bytes_freed"] = cut["plan"]["archive_bytes_reclaimed"]
        receipt["intro_video_gamedata_memory_credit"] = 0
        receipt["result"].update(trim_intro_videos="applied",
            image_size=cut["verification"]["output_bytes"],
            image_sha256=cut["verification"]["output_sha256"])
    if plan.custom_intro:
        _step("custom_intro")
        custom_intro = _core_module("nfl2k5_custom_intro")
        progress("Writing the custom intro video", 0, 0)
        intro = custom_intro.finish_output(target, plan.custom_intro, progress)
        planned = {k: v for k, v in intro["plan"].items() if k != "layout"}
        planned["layout_packs"] = intro["plan"]["layout"]["packs"]
        receipt["steps"].append({"step": "custom_intro", **{k: v for k, v in intro.items() if k != "plan"},
                                 "plan": planned})
        receipt["custom_intro_before"] = intro["plan"]["before"]
        receipt["custom_intro_after"] = intro["plan"]["after"]
        receipt["custom_intro_archive_delta_bytes"] = intro["plan"]["archive_delta_bytes"]
        receipt["result"].update(custom_intro="applied",
            image_size=intro["verification"]["output_bytes"],
            image_sha256=intro["verification"]["output_sha256"])
    if plan.espn25_more_moments and (plan.trim_intro_videos or plan.custom_intro):
        _step("moments_after_intro")
        # b76-m1: the intro passes lay the outer archive out again after the moments step (the new team files are
        # outer entries in the last pack), so read the moments back once more on the finished copy.
        if _core_module("nfl2k5_espn25_more_moments").image_status(target) != "applied":
            raise ValueError("the extra Anniversary moments did not survive the intro video pass on the copy")
        retail = require_step_source(source if _retail_source is None else _retail_source, "Historic team styles")
        if _core_module("nfl2k5_historic_styles").image_status(target, retail) != "applied":
            raise ValueError("the historic team styles did not survive the intro video pass on the copy")
        _moment_kits_after_intro(target, receipt, lambda: require_step_source(
            source if _retail_source is None else _retail_source, "Anniversary moment kits"))
    if plan.espn25_more_moments:
        _step("moment_coaches")
        progress("Restoring historical Anniversary coaches", 0, 51)
        historical_coaches = _core_module("nfl2k5_moment_coaches")
        coach_source = require_step_source(_retail_source or source, "Historical Anniversary coaches")
        coach_receipt = historical_coaches.apply_to_image(target, coach_source)
        receipt["steps"].append({"step": "moment_coaches", **coach_receipt})
        receipt["result"]["moment_coaches"] = "applied"
        # b775 mo2: the Super Bowl game type and the moment stats readers (the stats blocks rode in the coach SITU).
        _step("moment_context")
        progress("Adding Super Bowl context and historical moment stats", 0, 0)
        moment_context = _core_module("nfl2k5_moment_context")
        context_receipt = moment_context.apply_to_image(target)
        receipt["steps"].append({"step": "moment_context", **context_receipt})
        receipt["result"]["moment_context"] = "applied"
        # b776 sbc: the 17 Super Bowl moments open with the booth's "welcome to the Super Bowl" line.
        _step("moment_booth")
        progress("Adding the Super Bowl booth welcome to the Super Bowl moments", 0, 0)
        moment_booth = _core_module("nfl2k5_moment_booth")
        booth_receipt = moment_booth.apply_to_image(target)
        receipt["steps"].append({"step": "moment_booth", **booth_receipt})
        receipt["result"]["moment_booth"] = "applied"
    # Use the completed venue models and edited SITU, after all other resource passes.
    field_receipt = None  # b791-h3: stays None when the period fields are off or left out
    if plan.espn25_named_previews:
        from . import nfl2k5_super_bowl_walls as super_bowl_walls  # sb3: bundled real Super Bowl logos by default
        progress("Building period Anniversary fields", 0, 51)
        field_pack = _core_module("nfl2k5_anniversary_pack")
        if field_pack is None:
            raise ValueError("the Anniversary field compiler is unavailable")
        with _optional(receipt, target, progress, "espn25_fields"):
            field_receipt = field_pack.apply_fields_to_image(
                target, retail, progress=lambda i, n, name: progress("Building period Anniversary fields: " + name, i, n),
                user_art=super_bowl_walls.effective_user_art(plan.super_bowl_user_art), log=lambda line: progress(line, 0, 0))
            receipt["steps"].append({"step": "espn25_fields", **field_receipt})
            receipt["result"]["espn25_fields"] = "applied"
        # b773-me1: the second ball palette the moment-venue selector picks for moments before 2006. b777 ar1: the
        # era ball is switched off in data/nfl2k5_era_ball/manifest.json (Noah: the football looks as it did before),
        # so the ball scene stays the user's own and no selector is installed; the step runs again when it is on.
        era_ball = _core_module("nfl2k5_era_ball")
        if era_ball is None:
            raise ValueError("the era ball compiler is unavailable")
        if era_ball.enabled():
            with _optional(receipt, target, progress, "era_ball"):
                progress("Giving modern games the modern ball", 0, 0)
                ball_receipt = era_ball.apply_to_image(target)
                receipt["steps"].append({"step": "era_ball", **ball_receipt})
                receipt["result"]["era_ball"] = ball_receipt["state"]
        else:
            receipt["steps"].append({"step": "era_ball", "state": "off", "reason": "switched off in the era ball manifest"})
            receipt["result"]["era_ball"] = "off"
    if plan.modern_surfaces:
        # gr1: every field writer, including the period aliases, has finished.
        # Palette RGB only, preserving painted assets and st1's lighting.
        greens = _core_module("nfl2k5_broadcast_greens")
        if greens is None:
            raise ValueError("the Broadcast greens compiler is unavailable")
        with _optional(receipt, target, progress, "broadcast_greens") as optional_step:
            optional_step.require("modern_surfaces")
            greens_receipt = greens.apply_to_image(
                target, progress=progress, anniversary_receipt=field_receipt if plan.espn25_named_previews else None)
            receipt["steps"].append({"step": "broadcast_greens", **greens_receipt})
            receipt["result"]["broadcast_greens"] = greens_receipt["state"]
    if plan.season_2026 and tt.is_disc_image(target):
        # sb1: the announced Super Bowl hosts (LXII Atlanta, LXIII Las Vegas, LXIV Nashville) for franchise seasons 1
        # to 3: new bundles copied from the finished host bundles after every field and colour pass, with Super Bowl
        # fields; the neutral rows and the executable's season codes point at them. sb3: bundled real logos by default.
        from . import nfl2k5_super_bowl_walls as super_bowl_walls
        hosts = _core_module("nfl2k5_super_bowl_hosts")
        if hosts is None:
            raise ValueError("the Super Bowl hosts step is unavailable")
        with _optional(receipt, target, progress, "super_bowl_hosts"):
            progress("Super Bowl hosts for the franchise", 0, 0)
            hosts_receipt = hosts.apply_to_image(target, user_art=super_bowl_walls.effective_user_art(plan.super_bowl_user_art),
                                                 progress=progress, xbe=_xbe_bytes(target))
            executable = hosts_receipt.pop("executable", None)
            if executable is not None:
                _write_xbe_bytes(target, executable)
            for line in hosts_receipt.get("log", ()):
                progress(line, 0, 0)
            receipt["steps"].append({"step": "super_bowl_hosts", **hosts_receipt})
            receipt["result"]["super_bowl_hosts"] = hosts_receipt["state"]
        # b81 sportscenter: SportsCenter's playoff picture, sign-off and Primetime Players (wrapup director, 16 bytes)
        # follow the 18-week calendar and drop the six-seed 2- and 7-seed lines; only with 18 weeks and seven seeds
        _apply_sportscenter_lines(target, receipt, progress)
        # sb-booth (b81): on the 2026 calendar the booth's retail Super Bowl welcome, coin toss and sign-off name Super
        # Bowls XXXIX to XLII and their cities ("here in Jacksonville" at the first franchise Super Bowl), and Berman's
        # sign-offs celebrate ESPN's 25th year; 18 bytes in three director entries point them at the game's own lines
        # without a city, a number or the anniversary.
        booth = _core_module("nfl2k5_super_bowl_booth")
        if booth is None:
            raise ValueError("the Super Bowl booth step is unavailable")
        with _optional(receipt, target, progress, "super_bowl_booth"):
            progress("Super Bowl booth lines for the 2026 calendar", 0, 0)
            booth_receipt = booth.apply_to_image(target, keep_streams=_user_lines_streams(plan),
                                                 progress=lambda line: progress(line, 0, 0))
            receipt["steps"].append({"step": "super_bowl_booth", **booth_receipt})
            receipt["result"]["super_bowl_booth"] = booth_receipt["state"]
    if plan.majestic13 and tt.is_disc_image(target):
        # b82 (Noah 12/10: "go with b"): Majestic 13 as a venue of its own, after every field, colour and team-package
        # pass and after the Super Bowl hosts' append: the 32 clubs' neutral-site end zones cut see-through round their
        # art, nine new s49 bundles composed from the retail disc the user chose, the menu picture over the stadium_s51
        # slot, stadium row 48 (Alien Arena) renamed and re-coded in place, and the venue's six same-length executable
        # sites. Before the pregame welcome and the stale booth lines, which skip the two Alien Arena recordings once
        # the row shows another name.
        majestic = _core_module("nfl2k5_majestic13_venue")
        if majestic is None or _core_module("nfl2k5_majestic13_xbe") is None:
            raise ValueError("the Majestic 13 step is unavailable")
        with _optional(receipt, target, progress, "majestic13"):
            progress("Majestic 13", 0, 0)
            # b82 (coordinator ruling 12/11): never the venue without its own light rig. The plan check above is
            # sufficient, not exhaustive, so the executable itself is asked before anything is written: a normal build
            # leaves the venue out with this sentence as its note, a strict build stops.
            rig = _core_module("nfl2k5_majestic13_rig")
            current = _xbe_bytes(target)
            if rig is None or not (rig.status(current) == "applied" or rig.can_install(current)):
                raise ValueError(MAJESTIC13_NEEDS_SCALEOUT)
            retail = require_step_source(source if _retail_source is None else _retail_source, "Majestic 13")
            majestic_receipt = majestic.apply_to_image(target, retail_source=retail, progress=progress,
                                                       xbe=_xbe_bytes(target),
                                                       franchise_super_bowl=plan.majestic13_super_bowl,
                                                       light_rig=False)   # after the last allocator owner, below
            executable = majestic_receipt.pop("executable", None)
            if executable is not None:
                _write_xbe_bytes(target, executable)
            for line in majestic_receipt.pop("log", ()):
                progress(line, 0, 0)
            receipt["steps"].append({"step": "majestic13", **majestic_receipt})
            receipt["result"]["majestic13"] = majestic_receipt["state"]
    if tt.is_disc_image(target):
        # sb-booth (b81, audit finding 1): the pregame welcome (key 14039) names each stadium's 2004 building; for every
        # stadium row this build renamed away from a recorded name, the welcome is skipped instead of naming it wrong.
        # Data-driven: a disc without the venue renames is left alone.
        welcome = _core_module("nfl2k5_stadium_welcome")
        if welcome is None:
            raise ValueError("the pregame welcome step is unavailable")
        with _optional(receipt, target, progress, "stadium_welcome"):
            progress("Pregame welcome for renamed stadiums", 0, 0)
            welcome_receipt = welcome.apply_to_image(target, keep_streams=_user_lines_streams(plan),
                                                     progress=lambda line: progress(line, 0, 0),
                                                     keep_washington=plan.keep_washington_redskins)
            receipt["steps"].append({"step": "stadium_welcome", **welcome_receipt})
            receipt["result"]["stadium_welcome"] = welcome_receipt["state"]
        # sb-booth (b81, audit part 2, review fixes): per-team and per-stadium booth lines that name a moved building,
        # a relocated club's old city, Washington's old name, a 2004 head coach or (with the 2026 season) a dated
        # line take the game's own fallback (the generic line, the home/visiting team line) or are dropped, by the
        # same context-list edit; each rule holds only when the built disc shows the change. Every booth step leaves
        # the user's own commentary recordings reachable.
        stale = _core_module("nfl2k5_stale_speech")
        if stale is None:
            raise ValueError("the stale booth lines step is unavailable")
        # b81 stream-ui-text I29 (audio side): the stream-redskins lane owns the keep/convert choice; when its plan says
        # to keep the old name, Washington's nickname booth lines stay (getattr: this base predates the field).
        keep_washington = bool(getattr(plan, "keep_washington_redskins", False))
        with _optional(receipt, target, progress, "stale_speech"):
            progress("Stale team and stadium booth lines", 0, 0)
            stale_receipt = stale.apply_to_image(target, season_2026=bool(plan.season_2026),
                                                 keep_streams=_user_lines_streams(plan),
                                                 progress=lambda line: progress(line, 0, 0),
                                                 keep_washington=keep_washington)
            receipt["steps"].append({"step": "stale_speech", **{k: v for k, v in stale_receipt.items() if k != "edits"},
                                     "edit_count": len(stale_receipt.get("edits", ()))})
            receipt["result"]["stale_speech"] = stale_receipt["state"]
            for note in stale_receipt.get("user_notes", ()):     # b81 SN1/SN4 review F4: a take left alone, named
                if note not in receipt.setdefault("user_notes", []):
                    receipt["user_notes"].append(note)
    if plan.team_number_scale:
        _step("team_number_scale")
        # b776-ns1: after every executable writer (the hair styles' late owner and the Super Bowl hosts' season codes): a late
        # allocator owner and its hook after the jersey-number selector call (0x8F580).
        number_scale = _core_module("nfl2k5_team_number_scale")
        progress("Jersey numbers: per-kit size", 0, 0)
        scaled_xbe, number_receipt = number_scale.apply(_xbe_bytes(target), plan.team_number_scale)
        _write_xbe_bytes(target, scaled_xbe)
        if number_scale.read_settings(_xbe_bytes(target)) != {"status": "applied", "scales": plan.team_number_scale}:
            raise RuntimeError("Jersey number sizes: the output executable does not read back as applied")
        receipt["steps"].append({"step": "team_number_scale", **{k: v for k, v in number_receipt.items()
                                                                 if k not in ("edits", "code_install")},
                                 "edits": number_receipt.get("edits", [])})
        receipt["result"]["team_number_scale"] = number_receipt["scales"]
    # b777 (int7 order, nfl2k5_xbe_space.LATE_OWNERS): after the per-kit jersey number size come ol1's run blocking,
    # then qb3's QB accuracy, the last late allocator owner, so nothing else moves.
    _apply_run_blocking(plan, target, receipt, progress)
    _apply_pass_protection(plan, target, receipt, progress)  # b778-pr1: after run blocking
    _apply_pass_rush_stats(plan, target, receipt, progress)  # b779-st1: after pass protection (LATE_OWNERS order)
    _apply_qb_accuracy(plan, target, receipt, progress)
    # b777-tp1: the formation art icon spacing (with play_art_routes) is the last late allocator owner
    _apply_formation_art_spacing(plan, target, receipt, progress)
    # b778-fo1: modern sideline catches (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_force_out(plan, target, receipt, progress)
    # b81 I18: Front Office delegation flag restore, after force-out (LATE_OWNERS order)
    _apply_front_office_delegation(plan, target, receipt, progress)
    # b778-pi1: franchise practice injuries, after force-out (LATE_OWNERS order)
    _apply_practice_injuries(plan, target, receipt, progress)
    # No cave or allocator request. Integration must keep this after pi1's
    # nfl2k5_practice_injuries writer, which is not on this job's base.
    _apply_sportscenter_lineup(plan, target, receipt, progress)
    # b778-ai5: CPU ball carriers, after the practice injuries owner (LATE_OWNERS order)
    _apply_ball_carriers(plan, target, receipt, progress)
    # b778-fa1: CPU clubs keep their stars, after the other late allocator owners (LATE_OWNERS order)
    _apply_star_retention(plan, target, receipt, progress)
    # b778-st2: rookie stars and career stars, after the last b778 late owner
    _apply_star_career(plan, target, receipt, progress)
    # b81 team building: retargets two draft-AI branches into its own proven-unreferenced windows (no allocation)
    _apply_team_building(plan, target, receipt, progress)
    # b778-dr1: the franchise draft clock, the last late allocator owner (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_draft_clock(plan, target, receipt, progress)
    # b778-pg1: franchise weekly progression, the last late allocator owner (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_weekly_progression(plan, target, receipt, progress)
    # b778-pg2: the Player Progress screen, after weekly progression (LATE_OWNERS order)
    _apply_player_progress(plan, target, receipt, progress)
    # b778-cr1: the Contracts null-college guard, after the other non-allocating writers
    _apply_contract_college_guard(plan, target, receipt, progress)  # b778-cr1: after the other late owners
    # b780 c1 (wired at b780-int): the coach career counter fix, one in-place site in the season rollover
    _apply_coach_career_fix(plan, target, receipt, progress)
    # b780 hist1: the history pool fix, in place inside the history engine (honors and defensive_try accept it)
    _apply_history_pool(plan, target, receipt, progress)
    # b780 mc1: the Franchise load user-team guard, in place (the deserializer call and the accessors' padding)
    _apply_load_user_team_guard(plan, target, receipt, progress)
    # b780 mc1: the boot save-list type guard, in place (the matcher prologue and its .text padding)
    _apply_save_list_type_guard(plan, target, receipt, progress)
    # b81 ot-crash: the show block guard, in place (loader, release, show task, period start, replay setup)
    _apply_show_block_guard(plan, target, receipt, progress)
    # beta 81 review M1: the 64 MB edition's save messages (two strings in place; 64 MB profile only)
    _apply_edition_save_notes(plan, target, receipt, progress)
    # b778-cb1: cornerback tackle credit, after the Contracts guard (LATE_OWNERS order)
    _apply_sim_cb_tackles(plan, target, receipt, progress)
    # b778-sim1: the simulated-game pace fix is in place and touches no allocator owner
    _apply_sim_stats(plan, target, receipt, progress)
    # b780-c-release: the quicker deep and rollout throws are constants in the throw routines, no allocator owner
    _apply_quick_long_release(plan, target, receipt, progress)
    # b779-df1: the fresh-profile default options are in place and touch no allocator owner or load path
    _apply_option_defaults(plan, target, receipt, progress)
    # b778-sd4: the LED clock, after the cornerback tackle owner (LATE_OWNERS order)
    _apply_clock_led(plan, target, receipt, progress)
    # b778-pc3: pointer-only final executable edit; integration places this after
    # pi1's nfl2k5_practice_injuries. No allocator owner or cave is required.
    _apply_inbox_standings(plan, target, receipt, progress)
    # b778-xs1: the on-demand Career Home gate, after every other late allocator owner (it is last in LATE_OWNERS)
    _apply_module_loader(plan, target, receipt, progress)
    # b778-kr1: return coverage, after the module loader (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_return_coverage(plan, target, receipt, progress)
    # b779-rc1: the pre-season roster warning (with the franchise economy), the last late allocator owner
    _apply_preseason_warning(plan, target, receipt, progress)
    # b779-sim2: the weekly RB injury roll and carrier guard, the last late allocator owner (LATE_OWNERS order)
    _apply_sim_rb_injuries(plan, target, receipt, progress)
    # b779-sim2 r4: scheduled-sim season realism, after the RB injury owner (LATE_OWNERS order)
    _apply_sim_realism(plan, target, receipt, progress)
    # b780-c6: the coaching carousel, after season realism (the last late allocator owner, LATE_OWNERS order)
    _apply_coach_carousel(plan, target, receipt, progress)
    # b780 j23: the franchise history footer host, after every other save-path owner (MyCareer, Player Progress)
    _apply_franchise_history(plan, target, receipt, progress)
    # b780-j4: the franchise History screen, after season realism (LATE_OWNERS order); after the footer host when both
    _apply_history_screen(plan, target, receipt, progress)
    # b780-j1: Team Standings records, after the sim owners (LATE_OWNERS order: the last late allocator owner)
    _apply_standings_records(plan, target, receipt, progress)
    # b780 a-passer: CPU quarterbacks throw on time, the last late allocator owner (LATE_OWNERS order)
    _apply_cpu_passer_iq(plan, target, receipt, progress)
    # b780 b-clock: modern CPU clock management, after every b779 late owner (LATE_OWNERS order)
    _apply_cpu_clock2(plan, target, receipt, progress)
    # b780 cv2-runner: CPU ball carrier vision, after every b779 late owner (LATE_OWNERS order)
    _apply_runner_vision(plan, target, receipt, progress)
    # b780-cv3: defenders leap only for balls they can reach, the last late allocator owner (LATE_OWNERS order)
    _apply_dive_window(plan, target, receipt, progress)
    # b780-cv4: the defender catch snap limit, the last late allocator owner (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_catch_snap_limit(plan, target, receipt, progress)
    # b780-cv5: speed separation on deep routes, after the last other late owner (nfl2k5_xbe_space.LATE_OWNERS order)
    _apply_speed_threshold(plan, target, receipt, progress)
    # b780-cv7: receivers block for a scrambling QB, the last late allocator owner (LATE_OWNERS order)
    _apply_scramble_blocking(plan, target, receipt, progress)
    # b780 p1-slide: protection calls, the last late allocator owner (LATE_OWNERS order)
    _apply_protection_calls(plan, target, receipt, progress)
    # b780-p3: the audible panel lift / button legend, the last late allocator owner (LATE_OWNERS order)
    _apply_audible_legend(plan, target, receipt, progress)
    # b780 sub1: the SPECIAL third-down back and the fullback fallback (LATE_OWNERS order: lineup roles, then intro auto-skip)
    _apply_lineup_roles(plan, target, receipt, progress)
    # b780-mem1: the intro auto-skip (after the audible legend in LATE_OWNERS; its code sits in a legacy RX tail)
    _apply_intro_autoskip(plan, target, receipt, progress)
    # b780 IR1: modern injured reserve (or the Pro Bowl guard alone) (LATE_OWNERS order)
    _apply_injured_reserve(plan, target, receipt, progress)
    # b778-pg2: the Player Progress screen and weekly snapshot (a late allocator owner after force_out)
    # b778-cb1: cornerback tackle credit, after force_out
    # b778-sd4: modern clock digits, after modern sideline catches
    if plan.indicator_names_style != "retail":
        # Final HUD writer: compresses the existing sprite scene losslessly and
        # fits its private FONT in that same span, after all other HUD owners.
        # retail_persistent writes only the two collector sites (native FONT).
        _step("indicator_names")
        from . import nfl2k5_indicator_names as indicator_names
        progress("Installing the player name label", 0, 0)
        names_receipt = indicator_names.apply_to_image(target, folder=plan.indicator_names_folder or None,
                                                       style=plan.indicator_names_style)
        receipt["steps"].append({"step": "indicator_names", **names_receipt})
        receipt["result"]["indicator_names"] = names_receipt["state"]
    # b779 ch2 (review R2, BLOCKER 1): the champions history lives after the arena's reserve block, which the arena
    # growth wrote above; seeded here, after the last main-roster writer, so no later pass rewrites those bytes.
    _apply_champions_history(plan, target, receipt, progress, capacity_records)
    # b780-c6: the carousel's hiring pool goes into the coach strings after every other main-roster writer
    _apply_coach_carousel_pool(plan, target, receipt, progress)
    if plan.season_2026 and plan.progression and tt.is_disc_image(target):
        age_receipt = {"policy": plan.stock_age_policy}
        if plan.stock_age_policy == "preserve_age":
            from . import nfl2k5_roster_ages
            progress("Preserving stock players’ playing ages for 2026", 0, 0)
            age_receipt.update(nfl2k5_roster_ages.apply_image(target))
            age_receipt["user_notes"] = [f"2026 stock player ages: adjusted {age_receipt['changed']} birthdays. "
                                         "Modern and already-adjusted players keep their dates."]
        elif plan.stock_age_policy != "keep_birthdates":
            raise ValueError("Unknown stock roster age policy")
        else:
            age_receipt["user_notes"] = ["2026 stock player ages: kept historical birthdays as selected."]
        receipt["steps"].append({"step": "stock_roster_ages", **age_receipt})
        receipt["result"]["stock_roster_ages"] = age_receipt
    if plan.playbook_packs and any(packs.load_pack(path).book.offset_toss_flip for path in plan.playbook_packs):
        from . import nfl2k5_offset_toss
        _step("offset_toss_flip")
        progress("Keeping offset shotgun pitches together on a route flip", 0, 0)
        native, toss_receipt = nfl2k5_offset_toss.apply(_xbe_bytes(target))
        if not toss_receipt["already_applied"]:
            _write_xbe_bytes(target, native)
        if _xbe_bytes(target) != native:
            raise ValueError("The offset toss control did not read back on the final disc")
        receipt["steps"].append({"step": "offset_toss_flip", **toss_receipt})
        receipt["result"]["offset_toss_flip"] = "applied"

    if plan.backfield_cards:
        _apply_backfield_cards(target, receipt, progress)
    _apply_sim_qb_injuries(plan, target, receipt, progress)
    _apply_qb_room(plan, target, receipt, progress)  # b81 qb34: right after the quarterback injury step
    _apply_cpu_trades(plan, target, receipt, progress)  # b81 trades-all (R6): right after the quarterback room
    _apply_helmet_side_numbers(plan, target, receipt, progress)  # b81 helmet-sides: the last allocator owner
    _apply_sportscenter_news(plan, target, receipt, progress)  # b81 sportscenter: its fixed page after helmet sides
    _apply_comp_picks(plan, target, receipt, progress)  # b81 W1: compensatory draft picks (fixed W^X pages)
    # Beta 81 Q62: after every play-book writer and every other owner, so its table matches the books on the disc and
    # its gate call is the final one. Its code and table sit in the fixed gadget slots ahead of the cards.
    _apply_gadget_play(plan, target, receipt, progress)
    _apply_modern_numbers(plan, target, receipt, progress)  # b81 modern numbers: its fixed page (any order)
    _apply_alt_fields(plan, target, receipt, progress)  # b81 W3: fixed page 0x1544000 + uniform alt_* field TXTRs
    _apply_captain_patches(plan, target, receipt, progress)  # b81 W2: fixed page 0x1545000 + outer-3 chest decal
    if plan.kick_rules or plan.kick_power or _build_has_kicking_for_late_owners(target):
        _apply_cpu_kick_range_in_place(target, receipt, progress)  # b81 sim kickoff (SC3): pool owner
        _apply_cpu_long_fg_in_place(target, receipt, progress)  # b81 sim kickoff (SC3b): pool owner
    if plan.sim_realism or _build_has_sim_outcomes(target):
        _apply_sim_outcomes_r3_in_place(target, receipt, progress)  # b81 R3-1..R3-3: the last pool owner
        _apply_sim_int_tail_in_place(target, receipt, progress)  # b81 sim-int-tail: fixed page (any order), after R3
    if receipt["result"].get("majestic13") == "applied":
        # b81 (12/22): the last allocator owner of all. No allocation may follow it.
        _apply_majestic13_rig_in_place(target, receipt, progress)

    if tt.is_disc_image(target):
        compacted = _compact_build_disc(target, _retail_source or source, receipt, progress)
        if plan.trim_intro_videos:
            # The final 64 KiB alignment can consume some staged trim savings.
            # Keep the step plan intact, but report the finished disc reduction.
            receipt["intro_video_disc_bytes_freed"] = cut["plan"]["source_bytes"] - compacted["output_bytes"]
    _step("final_checks")
    _verify_history_pool_final(target, receipt)
    if receipt["result"].get("majestic13") == "applied":  # b82: the row, the nine bundles, the picture and the sites
        _core_module("nfl2k5_majestic13_venue").verify(target)
        try:
            _core_module("nfl2k5_majestic13_xbe").verify(_xbe_bytes(target), franchise_super_bowl=plan.majestic13_super_bowl)
        except ValueError as exc:
            raise ValueError("Majestic 13's executable sites did not survive the final archive pass") from exc
        try:                                                  # b82 7c: never the venue without its own light rig
            _core_module("nfl2k5_majestic13_rig").verify(_xbe_bytes(target))
        except ValueError as exc:
            raise ValueError("Majestic 13's light rig did not survive the final archive pass") from exc
    if plan.backfield_cards and cards.status(_xbe_bytes(target)) != "applied":
        raise ValueError("Starting backfield cards did not survive the final archive pass")
    _verify_gadget_play(plan, target, receipt)
    if receipt["result"].get("offset_toss_flip") == "applied" and nfl2k5_offset_toss.status(_xbe_bytes(target)) != "applied":
        raise ValueError("The offset toss control did not survive the final archive pass")
    # Publication gate: inspect the actual finished archive and executable,
    # including full archive rewrites and the last paired owner updates.
    if stock_bank is not None:
        receipt["result"]["historic_stock_books"] = _core_module("nfl2k5_stock_books").image_status(target, stock_bank)
        if receipt["result"]["historic_stock_books"] != "applied":
            raise ValueError("stock books did not survive the final resource passes")
    if plan.team_number_scale and _core_module("nfl2k5_team_number_scale").read_settings(_xbe_bytes(target)) != {
            "status": "applied", "scales": plan.team_number_scale}:  # b776-ns1
        raise ValueError("the jersey number sizes did not survive the final passes")
    if plan.pass_protection and _core_module("nfl2k5_pass_protection").status(_xbe_bytes(target)) != "applied":  # b778-pr1
        raise RuntimeError("Pass protection: the output does not read back as applied")
    if plan.pass_rush_stats and _core_module("nfl2k5_pass_rush_stats").status(_xbe_bytes(target)) != "applied":  # b779-st1
        raise RuntimeError("Pass rush stats: the output does not read back as applied")
    if plan.cpu_passer_iq and _core_module("nfl2k5_cpu_passer_iq").status(_xbe_bytes(target)) != "applied":  # b780 a-passer
        raise RuntimeError("CPU quarterbacks throw on time: the output does not read back as applied")
    if plan.protection_calls and _core_module("nfl2k5_protection_calls").status(_xbe_bytes(target)) != "applied":  # b780 p1-slide
        raise RuntimeError("Protection calls: the output does not read back as applied")
    if plan.intro_autoskip and _core_module("nfl2k5_intro_autoskip").status(_xbe_bytes(target)) != "applied":  # b780-mem1
        raise RuntimeError("Intro auto-skip: the output does not read back as applied")
    if plan.run_blocking and _core_module("nfl2k5_run_blocking").status(_xbe_bytes(target)) != "applied":  # b777-ol1
        raise ValueError("run blocking did not survive the final passes")
    if plan.qb_accuracy and _core_module("nfl2k5_qb_accuracy").status(_xbe_bytes(target)) != "applied":  # b777-qb3
        raise ValueError("accurate short throws did not survive the final passes")
    if plan.play_art_routes and _core_module("nfl2k5_formation_art_spacing").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the play art icon spacing did not survive the final passes")  # b777-tp1
    if plan.modern_force_out and _core_module("nfl2k5_force_out").status(_xbe_bytes(target)) != "applied":  # b778-fo1
        raise ValueError("modern sideline catches did not survive the final passes")
    if plan.front_office_delegation and _core_module("nfl2k5_front_office_delegation").status(_xbe_bytes(target)) != "applied":  # b81 I18
        raise ValueError("the Front Office delegation flag restore did not survive the final passes")
    if plan.crib_trophy_room and _core_module("nfl2k5_crib_trophy_room").status(_xbe_bytes(target)) != "applied":  # b778-xs1
        raise ValueError("the Crib Trophy Room cut did not survive the final passes")
    if plan.module_loader and _core_module("nfl2k5_module_loader").status(_xbe_bytes(target)) != "applied":  # b778-xs1
        raise ValueError("the on-demand Career Home gate did not survive the final passes")
    if plan.return_coverage and _core_module("nfl2k5_return_coverage").status(_xbe_bytes(target)) != "applied":  # b778-kr1
        raise ValueError("return coverage pursuit angles did not survive the final passes")
    if plan.inbox_standings and _core_module("nfl2k5_inbox_standings").status(_xbe_bytes(target)) != "applied":
        raise ValueError("inbox standings did not survive the final passes")
    if plan.star_retention and _core_module("nfl2k5_star_retention").status(_xbe_bytes(target)) != "applied":  # b778-fa1
        raise ValueError("CPU clubs keep their stars did not survive the final passes")
    if plan.practice_injuries and _core_module("nfl2k5_practice_injuries").status(_xbe_bytes(target)) != "applied":
        raise ValueError("franchise practice injuries did not survive the final passes")  # b778-pi1
    if plan.cpu_ball_carriers and _core_module("nfl2k5_ball_carrier_ai").status(_xbe_bytes(target)) != "applied":  # b778-ai5
        raise ValueError("CPU ball carriers did not survive the final passes")
    if plan.cpu_runner_vision and _core_module("nfl2k5_runner_vision").status(_xbe_bytes(target)) != "applied":  # b780 cv2-runner
        raise ValueError("CPU ball carrier vision did not survive the final passes")
    if plan.rookie_faces and is_image and _core_module("nfl2k5_rookie_faces").image_status(
            target, _xbe_bytes) != "applied":  # b778-rh1
        raise ValueError("rookie faces did not survive the final passes")
    if plan.alien_prospect and is_image and _core_module("nfl2k5_alien_prospect").image_status(
            target, _xbe_bytes) != "applied":  # b778-ee1
        raise ValueError("the alien prospect did not survive the final passes")
    if plan.sportscenter_lineup and _core_module("nfl2k5_sportscenter_lineup").status(_xbe_bytes(target)) != "applied":
        raise ValueError("SportsCenter highlight lineups did not survive the final passes")
    if plan.franchise_draft_clock and _core_module("nfl2k5_draft_clock").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the franchise draft clock did not survive the final passes")  # b778-dr1
    if plan.weekly_progression and _core_module("nfl2k5_weekly_progression").status(_xbe_bytes(target)) != "applied":
        raise ValueError("weekly player progression did not survive the final passes")  # b778-pg1
    if plan.player_progress and _core_module("nfl2k5_player_progress_screen").status(_xbe_bytes(target)) != (
            "hosted" if _player_progress_hosted(plan) else "applied"):  # b778-pg2, b780 j23
        raise ValueError("the Player Progress screen did not survive the final passes")
    if plan.franchise_history and (_core_module("nfl2k5_franchise_footer").status(_xbe_bytes(target)) != "applied"
                                   or _core_module("nfl2k5_history").status(_xbe_bytes(target)) != "applied"):
        raise ValueError("franchise history and records did not survive the final passes")  # b780 j23
    if plan.contract_college_guard and _core_module("nfl2k5_contract_college_guard").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the Player Contracts college guard did not survive the final passes")  # b778-cr1
    if plan.coach_career_fix and _core_module("nfl2k5_coach_career_fix").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the coach career counter fix did not survive the final passes")  # b780 c1
    if plan.history_pool and _core_module("nfl2k5_history_pool").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the career history pool fix did not survive the final passes")  # b780 hist1
    _verify_modern_numbers_final(plan, target, receipt)  # b81 modern numbers
    if receipt["result"].get("sportscenter_news") == "applied" and _core_module(
            "nfl2k5_sportscenter_news").status(_xbe_bytes(target)) != "applied":
        raise ValueError("SportsCenter news did not survive the final passes")  # b81 sportscenter
    if receipt["result"].get("compensatory_picks") == "applied" and _core_module(
            "nfl2k5_comp_picks").status(_xbe_bytes(target)) != "applied":
        raise ValueError("Compensatory draft picks did not survive the final passes")  # b81 W1
    _verify_sportscenter_lines(target, receipt)  # b81 sportscenter: the director bytes, after every later disc writer
    if plan.load_user_team_guard and _core_module("nfl2k5_load_user_team_guard").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the Franchise load user-team guard did not survive the final passes")  # b780 mc1
    if plan.save_list_type_guard and _core_module("nfl2k5_save_list_type_guard").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the boot save-list type guard did not survive the final passes")  # b780 mc1
    if plan.show_block_guard and _core_module("nfl2k5_show_block_guard").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the show block guard did not survive the final passes")  # b81 ot-crash
    if plan.edition_save_notes and _core_module("nfl2k5_edition_save_notes").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the 64 MB save messages did not survive the final passes")  # beta 81 review M1
    if plan.sim_rb_injuries and _core_module("nfl2k5_sim_rb_injuries").status(_xbe_bytes(target)) != "applied":
        raise ValueError("simulated RB short injuries did not survive the final passes")  # b779-sim2
    if plan.catch_snap_limit and _core_module("nfl2k5_catch_snap_limit").status(_xbe_bytes(target)) != "applied":  # b780-cv4
        raise RuntimeError("The defender catch snap limit is not in the built executable.")
    if _audible_panel_choice(plan) is not None and _core_module("nfl2k5_audible_legend").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the audible panel legend did not survive the final passes")  # b780-p3
    if plan.sim_qb_injuries is not None:
        _verify_sim_qb_injuries(plan, _core_module("nfl2k5_sim_qb_injuries"), _xbe_bytes(target))
    if (plan.qb_room is not None or plan.sim_qb_injuries is not None) and _qb_room_level(plan, _xbe_bytes(target)) is not None:  # b81 qb34
        _verify_qb_room(plan, _core_module("nfl2k5_qb_room"), _xbe_bytes(target))
    if plan.cpu_trades is not None or plan.qb_room is not None or plan.sim_qb_injuries is not None:  # b81 trades-all
        _verify_cpu_trades(plan, _core_module("nfl2k5_cpu_trades"), _xbe_bytes(target))
    if plan.sim_realism and _core_module("nfl2k5_sim_realism").status(_xbe_bytes(target)) != "applied":
        raise ValueError("simulated season realism did not survive the final passes")  # b779-sim2 r4
    if plan.coach_carousel and _core_module("nfl2k5_coach_carousel").status(_xbe_bytes(target)) != "applied":
        raise ValueError("the coaching carousel did not survive the final passes")  # b780-c6
    if plan.standings_records and _core_module("nfl2k5_standings_records").status(_xbe_bytes(target)) != "applied":
        raise ValueError("Team Standings records did not survive the final passes")  # b780-j1
    if plan.cpu_clock2 and _core_module("nfl2k5_cpu_clock2").read_settings(_xbe_bytes(target)) != {  # b780 b-clock
            "overtime": bool(plan.cpu_clock2_overtime)}:
        raise ValueError("modern CPU clock management did not survive the final passes")
    if plan.speed_threshold:  # b780-cv5
        _speed = _core_module("nfl2k5_speed_threshold")
        if _speed.status(_xbe_bytes(target)) != "applied" or _speed.verify(_xbe_bytes(target))["value"] != plan.speed_threshold:
            raise ValueError("speed separation did not survive the final passes")
    if plan.scramble_blocking and _core_module("nfl2k5_scramble_blocking").status(_xbe_bytes(target)) != "applied":
        raise ValueError("scramble blocking did not survive the final passes")  # b780-cv7
    if plan.sim_cb_tackles and _core_module("nfl2k5_sim_cb_tackles").status(_xbe_bytes(target)) != "applied":  # b778-cb1
        raise ValueError("cornerback tackle credit did not survive the final passes")
    if plan.sim_stats and _core_module("nfl2k5_sim_stats").status(_xbe_bytes(target)) != "applied":  # b778-sim1
        raise ValueError("franchise sim pace and Games Played did not survive the final passes")
    if plan.quick_long_release and _core_module("nfl2k5_quick_long_release").status(_xbe_bytes(target)) != "applied":
        raise ValueError("quicker deep and rollout throws did not survive the final passes")  # b780-c-release
    if plan.option_defaults and _core_module("nfl2k5_option_defaults").settings(_xbe_bytes(target)) != {  # b779-df1
            "state": "applied", "quarter_minutes": _option_defaults_values(plan)["quarter_minutes"],
            "sim_minutes": _option_defaults_values(plan)["sim_minutes"], "chop_block": _option_defaults_values(plan)["chop_block"]}:
        raise ValueError("the SOFTDRINK default options did not survive the final passes")
    if plan.modern_clock_led and _core_module("nfl2k5_clock_led").status(_xbe_bytes(target)) != "applied":  # b778-sd4
        raise ValueError("modern clock digits did not survive the final passes")
    if receipt["result"].get("champions_history") == "applied":  # b779 ch2
        seasons = [row["super_bowl"] for row in _core_module("nfl2k5_champions_history").read_image(target)]
        if seasons != list(range(60, 38, -1)):
            raise ValueError("the champions history (Super Bowls XXXIX to LX) did not survive the final passes")
    # b81 sb-booth (review S5): the booth lines, the pregame welcome and the stale team/stadium lines are late data
    # owners of their own; check them on the finished disc like the other late steps.
    if receipt["result"].get("super_bowl_booth") == "applied":
        _booth = _core_module("nfl2k5_super_bowl_booth")
        _keep = _user_lines_streams(plan)
        if (_booth.image_state(target) != ("partial" if _booth.kept_keys(_keep) else "applied")
                or _booth.check_image(target, _keep)):
            raise ValueError("the Super Bowl booth lines did not survive the final passes")
    if receipt["result"].get("stadium_welcome") == "applied":
        _welcome = _core_module("nfl2k5_stadium_welcome").status(
            target, _user_lines_streams(plan), keep_washington=plan.keep_washington_redskins)
        if _welcome["skipped"] != _welcome["expected"]:
            raise ValueError("the pregame welcome for renamed stadiums did not survive the final passes")
    if receipt["result"].get("stale_speech") == "applied" and _core_module("nfl2k5_stale_speech").pending_bytes(
            target, season_2026=bool(plan.season_2026), keep_streams=_user_lines_streams(plan),
            keep_washington=bool(getattr(plan, "keep_washington_redskins", False))):
        raise ValueError("the stale team and stadium booth lines did not survive the final passes")
    if plan.hair_styles and is_image:  # b778-hr3: scenes, textures, owner + hook and the 2026 roster bytes
        hair_step = next((s for s in receipt["steps"] if s.get("step") == "hair_styles"), {})
        receipt["result"]["hair_styles_final"] = _core_module("nfl2k5_hair_styles").verify_final(
            target, hair_step.get("roster"))
    if plan.espn25_named_previews:
        if field_receipt is not None:  # b791-h3: period fields left out: nothing of theirs to verify
            receipt["result"]["espn25_fields"] = field_pack.verify_fields_on_image(target, field_receipt)["status"]
        receipt["result"]["espn25_named_previews"] = _core_module("nfl2k5_espn25_more_moments").named_image_status(target)
        if (receipt["result"]["espn25_named_previews"] != "applied"
                    or _core_module("nfl2k5_moment_venues").status(_xbe_bytes(target)) != "applied"):
            raise ValueError("named previews did not survive the final resource passes")
        _ball = _core_module("nfl2k5_era_ball")
        if not build_steps.left_out(receipt, "era_ball"):
            receipt["result"]["era_ball"] = _ball.image_status(target) if _ball.enabled() else "off"
            if receipt["result"]["era_ball"] != ("applied" if _ball.enabled() else "off"):
                raise ValueError("the era ball did not survive the final resource passes")
        if not _ball.enabled() and _ball.image_status(target) != "retail":
            raise ValueError("the era ball is off but the ball scene is not the user's own")
    _refresh_readback(receipt, target, readback_taken, plan.screen_timing)  # b81 #43 ruling 3: after the last step
    if is_image:
        _verify_finished_game_disc(target, receipt, progress)
    return receipt


def save_receipt(receipt: dict[str, Any], path: Path | str) -> None:
    Path(path).write_text(json.dumps(receipt, indent=1, default=str), encoding="utf-8", newline="\n")


__all__ = ["validate_plan", "PLAYBOOK_OPTION_LABELS", "BuildPlan", "CommentarySwap", "PRESETS", "PRESET_TITLES", "apply_preset", "availability", "build", "sim_qb_disc_edit", "inspect", "save_receipt"]
