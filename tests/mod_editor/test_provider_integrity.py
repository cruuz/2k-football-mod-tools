"""Adversarial integrity gates for the provider execution boundary."""

from __future__ import annotations

# Standalone invocation must not depend on a caller's PYTHONPATH.
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[1])]

import ast
import copy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mod_editor.core.capabilities import CapabilityRegistryLoader, Classification
from mod_editor.core.providers import (
    Apf2k8HelmetColorProvider,
    Apf2k8JerseyColorProvider,
    Apf2k8PantsColorProvider,
    Apf2k8ShoulderColorProvider,
    Nfl2k5ScorebugProvider,
    Nfl2k5UnifiedVisualProvider,
    ProviderError,
    _pinned_execution_bundle,
)
from tests.mod_editor.test_providers import (
    PINNED_SOURCE_SHA,
    apf_request,
    request,
    scorebug_request,
    clean_provider_workspace,
)


WORKSPACE = Path(__file__).resolve().parents[2]


_DEFERRED_BACKEND_IMPORT_SITES = frozenset({
    (
        "mod_editor/core/nfl2k5_audio_catalog.py",
        "replacement_provider",
        "mod_editor.core.nfl_audio_provider",
    ),
})


def _local_module_path(name: str) -> str | None:
    """Resolve a product-package or legacy bare-tools module without init files."""

    product = WORKSPACE.joinpath(*name.split(".")).with_suffix(".py")
    if product.is_file():
        return product.relative_to(WORKSPACE).as_posix()
    if "." not in name:
        tool = WORKSPACE / "tools" / f"{name}.py"
        if tool.is_file():
            return tool.relative_to(WORKSPACE).as_posix()
    return None


def _is_type_checking(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.Name) and test.id == "TYPE_CHECKING"
    ) or (
        isinstance(test, ast.Attribute)
        and isinstance(test.value, ast.Name)
        and test.value.id == "typing"
        and test.attr == "TYPE_CHECKING"
    )


class _RuntimeImportVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.functions: list[str] = []
        self.rows: list[tuple[ast.Import | ast.ImportFrom, str | None]] = []

    def visit_If(self, node: ast.If) -> None:  # noqa: N802
        if _is_type_checking(node.test):
            for item in node.orelse:
                self.visit(item)
            return
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self.functions.append(node.name)
        self.generic_visit(node)
        self.functions.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        self.rows.append((node, self.functions[-1] if self.functions else None))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        self.rows.append((node, self.functions[-1] if self.functions else None))


def _module_name(relative: str) -> str:
    path = Path(relative)
    if path.parts[0] == "mod_editor":
        return ".".join(path.with_suffix("").parts)
    return path.stem


def _absolute_import_names(
    relative: str,
    node: ast.Import | ast.ImportFrom,
) -> tuple[str, ...]:
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    if node.level == 0:
        if node.module is None:
            return ()
        return (node.module,) + tuple(
            f"{node.module}.{alias.name}"
            for alias in node.names
            if alias.name != "*"
        )

    package = _module_name(relative).rpartition(".")[0]
    parts = package.split(".") if package else []
    keep = len(parts) - (node.level - 1)
    if keep < 0:
        return ()
    base = ".".join(parts[:keep])
    if node.module is not None:
        return ((f"{base}.{node.module}").strip("."),)
    return tuple(
        (f"{base}.{alias.name}").strip(".")
        for alias in node.names
        if alias.name != "*"
    )


def local_import_closure(
    *entries: str,
    exact_path_entries: frozenset[str] = frozenset(),
) -> set[str]:
    """Return the recursive executable local closure, intentionally init-free."""

    pending = [(relative, relative in exact_path_entries) for relative in entries]
    closure: set[str] = set()
    visited: set[tuple[str, bool]] = set()
    while pending:
        relative, exact_path_mode = pending.pop()
        if (relative, exact_path_mode) in visited:
            continue
        visited.add((relative, exact_path_mode))
        closure.add(relative)
        tree = ast.parse((WORKSPACE / relative).read_text(encoding="utf-8"))
        visitor = _RuntimeImportVisitor()
        visitor.visit(tree)
        for node, function in visitor.rows:
            if exact_path_mode and isinstance(node, ast.ImportFrom) and node.level:
                # These four adapters are loaded with a top-level synthetic
                # module name. Their guarded relative product imports cannot
                # resolve; each file's reviewed standalone fallback executes.
                continue
            for name in _absolute_import_names(relative, node):
                if (relative, function, name) in _DEFERRED_BACKEND_IMPORT_SITES:
                    continue
                parts = name.split(".")
                for count in range(len(parts), 0, -1):
                    candidate = _local_module_path(".".join(parts[:count]))
                    if candidate is not None:
                        if (candidate, False) not in visited:
                            pending.append((candidate, False))
                        break
    return closure


class ProviderIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.provider_workspace = clean_provider_workspace(cls)
        cls.registry = CapabilityRegistryLoader().load(
            allow_sample_fallback=False, check_files=False
        )

    def test_colour_and_uniform_resources_load_inside_the_isolated_provider_bundle(self):
        import subprocess
        import sys
        provider = Nfl2k5UnifiedVisualProvider()
        with _pinned_execution_bundle(self.provider_workspace, {**provider.module_pins, **provider.data_pins},
                                      provider.backend_module, "colour settings") as module:
            result = subprocess.run([sys.executable, "-I", "-c",
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from mod_editor.core.nfl2k5_build_settings import build_settings; "
                "from mod_editor.core.nfl2k5_modern_color import default_settings; "
                "from mod_editor.core.nfl2k5_unc_bowl_uniforms import PINS; "
                "import json; assert json.loads(PINS.read_text())['schema'] == 'nfl2k5_unc_bowl_uniforms/v1'; "
                "from mod_editor.core.nfl2k5_era_kits import pins as era_pins; assert len(era_pins()['kits']) == 10; "
                "from mod_editor.core.nfl2k5_moment_kits import pins as kit_pins; assert len(kit_pins()['packages']) == 30; "
                "from mod_editor.core.nfl2k5_nyg_numbers import pins; assert len(pins()['digits']) == 10; "
                "from mod_editor.core.nfl2k5_kit_fixes_2026 import spec; assert len(spec()['textures']) == 58; "   # b81-retail-free-art: dead rows deleted by ruling
                "from mod_editor.core.nfl2k5_kit_fixes_2026 import alternates; assert len(alternates()['textures']) == 534; "
                "from mod_editor.core.nfl2k5_kit_fixes_2026 import finish; assert len(finish()['textures']) > 0; "
                "from mod_editor.core.nfl2k5_pants_hem_2026 import spec as hem; assert len(hem()['textures']) == 491; "
                "assert build_settings({'modern_color_settings': default_settings()})['modern_color_settings']['values']['turf.value_lift'] == 2.8",
                str(module.parents[1])], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_external_writer_and_verifier_import_closures_are_exactly_pinned(self) -> None:
        providers = (
            Nfl2k5UnifiedVisualProvider(),
            Nfl2k5ScorebugProvider(),
            Apf2k8JerseyColorProvider(),
            Apf2k8PantsColorProvider(),
            Apf2k8HelmetColorProvider(),
            Apf2k8ShoulderColorProvider(),
        )
        self.assertEqual(
            [len(provider.module_pins) for provider in providers],
            # The reviewed closure includes the original visual adapters and
            # the integrated music, scorebug, animation and gameplay compilers.
            # The unified visual provider includes standalone/SCNE Crib
            # textures, bounded Crib/Stadium geometry, stock PLAY route copy,
            # formation/play clone writer, fixed-slot audio, the fail-closed
            # AUDO family-label loader, package-local equipment, and every
            # local module in those exact import closures.
            # Number of imported writer and verifier modules for each real provider.
            [822, 10, 9, 10, 9, 10]      # hf812 after the last join, 15 new: build_choices, nfl2k5_accelerated_clock_code_b811, nfl2k5_career_starter, nfl2k5_coin_defer_code_b81, nfl2k5_coin_toss, nfl2k5_coin_toss_code, nfl2k5_decided_clock_code_b811, nfl2k5_espn_cards_b811, nfl2k5_fantasy_pool, nfl2k5_my_career_mode_code_b81, nfl2k5_softdrink_roster, nfl2k5_substitution_limit, nfl2k5_suggested_call, nfl2k5_weekly_prep_code_b811, web_access; hf812: + 1, the switches of hotfix 81.2 (build_choices); + 1, v0.10.1's MyCareer code (brought up to date in place); hf812: + 1, build_choices (what can still be taken out of the release); + 1, the fantasy draft that keeps every man (nfl2k5_fantasy_pool); hf812 after the last join, 13 new: nfl2k5_accelerated_clock_code_b811, nfl2k5_career_starter, nfl2k5_coin_defer_code_b81, nfl2k5_coin_toss, nfl2k5_coin_toss_code, nfl2k5_decided_clock_code_b811, nfl2k5_espn_cards_b811, nfl2k5_my_career_mode_code_b81, nfl2k5_softdrink_roster, nfl2k5_substitution_limit, nfl2k5_suggested_call, nfl2k5_weekly_prep_code_b811, web_access; hf812: + 1, the weekly preparation code of beta 81.1 (upgraded in place); hf812 after the last join, 12 new: nfl2k5_accelerated_clock_code_b811, nfl2k5_coin_defer_code_b81, nfl2k5_coin_toss, nfl2k5_coin_toss_code, nfl2k5_decided_clock_code_b811, nfl2k5_espn_cards_b811, nfl2k5_my_career_mode_code_b81, nfl2k5_softdrink_roster, nfl2k5_substitution_limit, nfl2k5_suggested_call, nfl2k5_weekly_prep_code_b811, web_access; hf812: + 2, whose roster goes on the disc (nfl2k5_softdrink_roster) and the one way to the web (web_access); hf812: + 1, the saved substitutions' limit (nfl2k5_substitution_limit); hf812: + 4, the coin toss (nfl2k5_coin_toss and its code), the deferral of v0.10 and the coin toss card of v0.10 (both renewed in place); hf812: + 1, the suggested call (nfl2k5_suggested_call); hf811: + 1, the overturn routine (nfl2k5_overturn_log); + 1, the v0.10 score strip code (upgraded in place); b81: + 2, the quarterback's broken tackle and its generated code; + 2, the open receiver's catch and its generated code; b82: + 1, the small y of MyNFL; + 1, the room for an older league; b81: + 1, the trade story at 64 MB; + 1, the stadium places; b82: + 38 of the menus, the field messages and the career history; b81 as below
            # b81 APF textures: one more in each of the four APF color providers, apf_room (a picture that needs more room moves).
            # b81 the hall's gear: 751 = 747 + shield_everywhere and the three modules it loads (title_shield,
            # uniform_art_2026, uniform_far_2026).
            # b81 one-button install: 747 = 746 + softdrink_pack (the 64 MB texts read the release's name there).
            # b81 NFL Moments: 746 = 745 + nfl2k5_moments_name (the mode's name).
            # b82 menus: 748 = 745 + nfl2k5_menu_look, nfl2k5_menu_marks and the logo reader nfl2k5_jaguars_logo_2026.
            # b82 new league settings: 747 = 745 + nfl2k5_new_league and its generated code.
            # b82: 747 = 745 + nfl2k5_trade_slots and its generated code (three players and three picks a side; in place).
            # b81 broadcast look: 741 = 732 + nfl2k5_broadcast_look, its four pieces (playcall, last_play, pause, field_route) and
            # what they import: nfl2k5_presentation_scenes, nfl2k5_espn_wipes_boards, _espn_panels and _espn_cards.
            # b82 old clubs on the scorebar: 746 = 745 + nfl2k5_old_club_marks.
            # b81 rain and snow: 745 = 741 + nfl2k5_rain_snow, nfl2k5_snow_ground and the code of each.
            # b81: 732 = 731 + nfl2k5_full_picture (the picture without the black border; in place).
            # b81 rain and snow: 736 = 732 + nfl2k5_rain_snow, nfl2k5_snow_ground and the code of each.
            # b81 career: 731 = 730 + nfl2k5_my_career_creator.
            # b81 helmets: 730 = 729 + nfl2k5_helmet_types (the SpeedFlex, loaded by name through nfl2k5_player_scenes).
            # b81-playbooks: 729 = 728 + nfl2k5_run_lane (the CPU's reading of outside runs; mod_build and play_scoring import it).
            # b81 practice: 728 = 725 + nfl2k5_late_page, nfl2k5_practice_club_lock and nfl2k5_two_minute_drill.
            # b81 Super Bowl patches: 725 = 724 + nfl2k5_super_bowl_patch (loaded by name through nfl2k5_player_scenes).
            # b81 small c: 724 = 723 + nfl2k5_name_small_c (the small c of Mc names on jerseys; in place)
            # b81-playbooks: 723 = 721 + nfl2k5_coach_pick + nfl2k5_coach_pick_code (Coach's Pick for a person).
            # b81 practice places: 721 = 718 + nfl2k5_practice_hall, nfl2k5_practice_places and the nfl2k5_real_surfaces the hall uses.
            # b81 rookie caps: 718 = 716 + nfl2k5_rookie_caps and its generated code.
            # b81: 716 = 715 + nfl2k5_smooth_names (sharpness table of the last names on jerseys; in place).
            # b81: 715 = 714 + nfl2k5_field_line_stripes (coloured yard lines of the field art).
            # b81: 714 = 713 + nfl2k5_player_gear (the 2026 gear, the last roster step of a build).
            # b81: 713 = 711 + nfl2k5_person_runs and its generated code (easier running).
            # b81 merge7: 711 = 707 + nfl2k5_champion_props, nfl2k5_menu_helmet_fixes, nfl2k5_super_bowl_sites and its code template.
            # b81: 707 = 705 + nfl2k5_start_screen_code and nfl2k5_title_any_button (both in place).
            # b81-playbooks: 705 = 703 + nfl2k5_play_calling + nfl2k5_play_calling_code (the pistol handoff).
            # b81 MetLife (12/22): 703 = 702 + nfl2k5_board_kit_parts.
            # b81 player pieces (12/22): 702 = 695 + nfl2k5_player_parts, nfl2k5_player_scenes, nfl2k5_guardian_cap_nxt,
            # nfl2k5_equipment_pieces, nfl2k5_hair_pieces, nfl2k5_mynfl_captains and nfl2k5_mynfl_captains_code.
            # b81 line play: 695 = 693 + nfl2k5_line_play and its generated code.
            # b81: 693 = 689 + nfl2k5_cpu_passer_rules, nfl2k5_carrier_burst and their two code templates.
            # b81 career fixes: 689 = 688 + nfl2k5_modern_numbers_code_b81a (modern numbers before 00; read "previous", upgraded in place)
            # b81 stadium sound: 688 = 685 + nfl2k5_stadium_sound, its code template and its clip library (mod_build)
            # b81 field paint: 683 = 682 + nfl2k5_playoff_field_art (nfl2k5_super_bowl_hosts imports it).
            # b81 integration: 679 = 674 + the three Injured Reserve modules below + nfl2k5_pack_inputs (mod_build checks the
            # stadium art folder with it) + nfl2k5_stadium_room (full-size stadium scenes; its pin was missing).
            # b81 forward pass line: 676 = 675 + nfl2k5_forward_pass_line (the illegal forward pass ruling; in place)
            # b81 slider default: 675 = 674 + nfl2k5_slider_default (fresh profiles start on our Custom sliders; in place)
            # b81 stadium light (12/22): 675 = 674 + nfl2k5_stadium_sun (nfl2k5_modern_color, nfl2k5_majestic13_xbe and
            # nfl2k5_majestic13_rig read its state: they share three places of the executable).
            # b82 Majestic 13 light rig (7c): 674 = 673 + nfl2k5_majestic13_rig (nfl2k5_modern_color's selector companion and
            # nfl2k5_memory_budget import it).
            # b82 Majestic 13 (rebased onto beta 81 5f1937ea1): 673 = 672 + nfl2k5_majestic13_xbe (the venue's executable owner; nfl2k5_my_career_mode
            # imports it to accept its call site inside the pinned per-frame update routine, 0x64CD0).
            # b81 ir-screen: 675 = 674 + nfl2k5_injured_reserve_code_b81_pre_best_first (the injured reserve rules before the
            # CPU's best-first returns; read "previous" and upgraded in place).
            # b81 ir-screen: 674 = 672 + nfl2k5_injured_reserve_screen + nfl2k5_injured_reserve_screen_code (MyNFL's
            # Injured Reserve screen; MyCareer's guard of the franchise start imports it).
            # b81 heavy neck: 673 = 672 + nfl2k5_heavy_neck (neck values of the weight table; in place)
            # b81 Test fix (12/10): 672 = 671 + nfl2k5_awards_code_b81v8 (the award page's frozen revision 8, which every
            # 12/02-12/06 build carries; read "previous" and upgraded in place to revision 9, I41a's OROY rule).
            # b81 sim-int-tail (merged at merge round 3): 671 = 670 + nfl2k5_sim_int_tail (the simulated interception
            # roll's page; mod_build imports it for the sim_int_tail step and the disc report; 667 on its own base).
            # b81 stream-redskins W4 (merged at merge round 3): 670 = 669 + nfl2k5_keep_redskins (the kit and venue
            # layers import it; 656 = 655 + 1 on its own base).
            # merge round 3: 669 = 668 + nfl2k5_resign_speech (stream-ui-text's resign speech rescale, imported
            # by the visual provider; the ui-text merge counted only nfl2k5_b81_text_fit).
            # b81 stream-edge-badge (merged at merge round 3): 668 = 667 + nfl2k5_edge_badge (EDGE inside the
            # position badge chip, applied by nfl2k5_throw_tuning right after the EDGE rename).
            # b81 stream-ui-text (merged at merge round 3): 667 = 666 + nfl2k5_b81_text_fit (the always-on I24/I26
            # fixed-text sites); on its own base the lane counted 657 = 655 + 1 + 1 (a prior lane's pinned module the
            # count had missed, already in the 666 below).
            # b81 stream-franchise (merged at merge round 3): 666 = 663 + 3 (below).
            # b81 stream-art (12/03): 663 = 662 + nfl2k5_captain_patch (W2 per-player captain patches, imported by
            # nfl2k5_hair_styles.collection_status for outer-3 commutation; 656 = 655 + 1 on its own base).
            # b81 W1 stream-comp-picks (12/03): 662 = 660 + nfl2k5_comp_picks + nfl2k5_comp_picks_code
            # (compensatory draft picks Rounds 3-7, W^X fixed pages 0x1546000/0x1547000; 657 = 655 + 2 on its own base).
            # b81 stream-career (12/03): 660 = 659 + 1 (frozen nfl2k5_pass_rush_stats_code_b81prev for in-place
            # upgrade from the 12/02 beta 81 preview disc; merged by merge round 3 onto stream-yards' 659).
            # b81 stream-yards W^X (12/03): 659 = 655 + 4 (frozen preview 9ae8a19c9 modules read "previous" and upgraded
            # in place: nfl2k5_sim_qb_injuries_code_b81_v5, nfl2k5_qb_room_code_b81_r1bonus,
            # nfl2k5_cpu_trades_code_b81_ledger, nfl2k5_sim_outcomes_b81_r4).
            # b81 stream-franchise FIX-FIRST (12/03): 3 on its own base (658 = 655 + 3): the Front Office owner (I18 delegation, I12 ledger,
            # I07 locked-starter pass; mod_build loads it by name, throw_tuning imports it) and the frozen runtimes
            # nfl2k5_injured_reserve_code_b81_pre_sf and nfl2k5_franchise_autosave_code_b81_pre_sf ("previous").
            # b81 combined #47k3 + def-credit rev 6b + DPOY rev 8 (12/02): 655 = 648 + 7 (the frozen award page
            # revisions 1..7, nfl2k5_awards_code_b81v1.._b81v7, read "previous" and upgraded in place to rev 8).
            # b81 economy2 (12/02): 648 = 647 + the frozen 2%-rotation RB injury owner nfl2k5_sim_rb_injuries_b81
            # b81 sim kickoff R3-1..R3-3 (12/02): 647 = 646 + the late-pool helper nfl2k5_sim_outcomes_r3 riding with
            # nfl2k5_sim_outcomes (PAT-from-2 try guard, touchback net record, onside sync, ko_map floor clamp).
            # b81 scoring2 (12/02): 646 = 645 + the frozen simulated-outcomes page, revision 3,
            # nfl2k5_sim_outcomes_b81_r3 (pages built with the kick rules before revision 4's goal-line runs read
            # "previous").
            # b81 squads (12/01): 645 = 644 + the frozen pre-squads roster capacity runtime nfl2k5_roster_arena_code_b81
            # (imported by nfl2k5_roster_arena_growth to recognize and upgrade it, as _b78).
            # b81 qb2 (R1 contract-value D1 bonus): 644 = 643 + the frozen cb688cea9 room page template
            # nfl2k5_qb_room_code_b81_f1 (pages built before QB2 read "previous").
            # b81 sim kickoff (SC3b): 643 = 640 + 3 (nfl2k5_cpu_long_fg, nfl2k5_cpu_kick_range, and the frozen
            # simulated-outcomes page revision 2 nfl2k5_sim_outcomes_b81_r2; prior pages read "previous").
            # b81 trades-ledger (12/01): 640 = 638 + the two frozen CPU trades page templates the integrated Studio
            # wrote before the phase record, nfl2k5_cpu_trades_code_b81_36 and _b81_46b (they read "previous").
            # b81 history (HP1b): 638 = 637 + 1 (the frozen pre-HP1b franchise history template
            # mod_editor/core/nfl2k5_history_code_b780.py, read to upgrade b780/cb688cea9 installs in place).
            # b81 integration (#49 + strict totals merge, 11/29): 637 = 636 (#49) + 1 (strict totals' frozen
            # simulated-outcomes page revision 1, below; that lane counted 634 = 633 + 1).
            # b81 #49 ruling (pre-existing): 636 = 635 + the frozen revision 4 QB bank before the combined levers
            # nfl2k5_sim_qb_injuries_code_b81_v4a (the 11/20-11/22 discs, the rehearsal bbf2235f7 included).
            # b81 #49 (the picker fix): 635 = 634 + the frozen C24 trades page template nfl2k5_qb_trades_code_b81_c24.
            # b81 #49 (QB floor F1): 634 = 633 + the frozen trades-era room page template nfl2k5_qb_room_code_b81_383
            # (pages built before the fix read "previous").
            # b81 strict totals: 634 = 633 + the frozen simulated-outcomes page, revision 1, nfl2k5_sim_outcomes_b81_r1
            # (pages built before the kickoff and blocked-punt fixes read "previous").
            # b81 integration (#40 merge): 633 = 632 + 1 (that lane counted 610 = 609 + 1).
            # b81 integration (#35 merge): 632 = 630 + 2 (that lane counted 611 = 609 + 2).
            # b81 integration (#38 merge): 630 = 628 + 2 (that lane counted 611 = 609 + 2).
            # b81 integration (#37 merge): 628 = 625 + 3 (that lane counted 612 = 609 + 3).
            # b81 integration (#36 merge): 625 = 621 + 4 (that lane counted 613 = 609 + 4).
            # b81 integration (#33 merge): 621 = 617 + 4 (that lane counted 613 = 609 + 4).
            # b81 integration (#32 merge): 617 = 614 + 3 (that lane counted 612 = 609 + 3).
            # b81 integration (#31 merge): 614 = 611 + 3 (that lane counted 612 = 609 + 3).
            # b81 integration (#22 + #23 merge): 611 = 609 + the show block guard owner (#22) + the honors
            # owner's frozen earlier runtime (#23); each lane counted 610 = 609 + its own module.
            # b81 ot-crash: 610 = 609 + the show block guard owner (loaded by name, imported by throw_tuning for the cave
            # manifest recorder).
            # b81 sb-ir-honors: 610 = 609 + the honors owner's frozen earlier runtime (nfl2k5_honors_code_b779, the
            # "previous" revision it upgrades in place).
            # b81 team building: 612 = 609 + the team-building owner (loaded by name; the draft AI's status reads it),
            # its generated code template and the shared team-need mirror it imports.
            # b81 modern numbers: 612 = 609 + the modern numbers owner and its generated page (loaded by name, imported
            # by throw_tuning for the cave manifest recorder) + modern IR's frozen pre-numbers revision ("previous").
            # b81-seamen: 613 = 611 + the classic crowd owner (its fixed page; throw_tuning imports it for the cave
            # manifest recorder) and the 2026 fans writer it refits its spans with.
            # b81-seamen: 611 = 609 + the frozen revision 18 scorebug engine (the owner's recognition of 18 and 17) and
            # the abilities editor (its tier capacities check the classic teams' authored player tags).
            # b81 trades lane (ownership refusal fix): 613 = 612 + the frozen previous ownership page template
            # nfl2k5_franchise_ownership_code_b81_prev (the owner reads such a page as its previous revision).
            # b81 trades-all (R6) + 4b revision (M1/N6): 612 = 609 + the frozen 383 trades page template
            # nfl2k5_qb_trades_code_b81_383 + the computer trades owner and its generated page template (mod_build
            # loads the owner by name, right after the quarterback room step).
            # b81 sportscenter: 612 = 609 + SportsCenter news (MyCareer's guard and the cave manifest import it), the
            # SportsCenter lines owner (loaded by name) and the frozen pre-news-row halfback roll (imported by the roll).
            # b81 awards: 611 = 609 + the award vote owner and its generated page (nfl2k5_awards, nfl2k5_awards_code), imported
            # by the honors owner that installs them.
            # b81 game outcomes: 611 = 609 + the simulated-outcomes owner (mod_build loads it by name with sim_realism)
            # + the frozen revision 4 quarterback/position bank (read to upgrade a QBMEDv4 install to v5).
            # b81 league-aging (review M2): 610 = 609 + star_career's frozen previous code (nfl2k5_star_career_code_b780).
            # b81 helmet-sides: 609 = 607 + the helmet side numbers owner (loaded by name, imported by throw_tuning for
            # the cave manifest recorder) + Number kerning, whose state the owner reads.
            # b81 integration (qb34 trades merge): 607 = 605 (next lines) + the quarterback trades owner and its generated
            # page template (the room owner loads it for stage bit 16; the lane counted 604 = 602 + those two).
            # b81 integration (qb34 E head merge): 605 = 604 (art merge, next lines) + qb34 C21's frozen floor + D1 + D2
            # hand-over page template (a fifth "previous" revision; the lane counted 602 = 601 + 1).
            # b81 integration (retail-free art merge): 604 = 601 + the build-time kit rules the kit fixes import by name
            # (nfl2k5_kit_rule_emblem, _fill, _recolour; the lane counted 593 = 590 + 3 on 3a789811e).
            # b81 combined + qb34 merge: 601 = 598 (qb34's merge, next line) + the combined branch's three (stability's
            # frozen slice 3 module, scoring's simulated scoring module and CPU kick aim owner; see 595 below).
            # b81 merge (qb34 + slices 2 and 3): 598 = 592 (slices 2 and 3, below) + qb34's six (above).
            # b81 qb34: 596 = 595 + the frozen floor review page template (66d8a7e1b; a fourth "previous" revision).
            # b81 qb34: 595 = 594 + the frozen D1 + D2 handover page template (a third "previous" revision).
            # b81 qb34: 594 = 592 + the room owner's two frozen earlier page templates (pages it reads as "previous").
            # b81 qb34: 592 = 590 + the quarterback room owner and its generated page template (loaded by name).
            # b81 slice 2: 591 = 590 + the frozen slice 1 quarterback code module (the settings module reads and
            # reverses a slice 1 install through it). b81 slice 3: 592 = 591 + the frozen slice 2 code module (read to
            # reverse a slice 2 install). b81 stability: + the frozen slice 3 code module (read to reverse a slice 3 install).
            # b81 scoring: + the in-place simulated scoring module (imported by the simulator option) and the CPU kick aim
            # owner (imported by throw_tuning). 595 = 592 + 1 + 2.
            # b778-ss2: 482 = 481 + the classic kit art module (atlas finishing and authored facemask words, imported by the moment kit composer); b778-sd4: 481 = 480 + the LED clock owner; b778-cb1: 480 = 479 + the cornerback tackle owner; b778-cr1: 479 = 478 + the Contracts null-college guard; b778-pg2: 478 = 475 + the Player Progress screen, its progression codec and the trophy-room module; b778-pg1: 477 = 475 + the Player Progress screen and its progression codec; b778-pg1: 476 = 475 + the Player Progress screen owner; b778-pg1: 475 = 474 + the weekly progression owner; b778-dr1: 474 = 473 + the franchise draft clock owner; b778-sc2: 473 = 472 + the SportsCenter identity lookup (in place); b778-st2: 472 = 470 + the star career owner and its generated code (imported by throw_tuning); b778-ai5: 470 = 469 + the CPU ball-carrier owner (imported by throw_tuning); b778-pi1: 469 = 468 + the practice injuries owner (imported by throw_tuning); b778-fa1: 468 = 467 + the star retention owner (imported by throw_tuning); b778-uf2: 467 = 466 + the 2026 nameplate fixes module; b778-ss1: 466 = 463 + the classic art, classic face and classic field modules; b778-pc3: 463 = + the inbox standings owner and its club-history helper (pointer-only build edit); b778-xs1: 462 = + the module loader prototype and the Crib Trophy Room cut (imported by the Crib rebuild) (imported by MyCareer and the Contracts editor guards); b778-fo1: 460 = + the modern sideline catch owner (imported by throw_tuning); b777-int7 (tp1 merge): 459 = rb2 + tp1 together; b777-tp1: + the formation art spacing owner (imported by throw_tuning); b777-rb2: 458 = + the RB rename owner (imported by throw_tuning); b777-int7: 457 = ar1 + ol1 + qb3 + st1 together; b777-st1: + the loader wake-up owner (imported by throw_tuning; st1 did not update this count); b777-qb3: + the QB accuracy owner and its generated code (imported by throw_tuning; qb3 did not update this count); b777-ol1: + the run blocking owner and its generated code (imported by throw_tuning); b777-ar1: + the midfield centring module the modern venues and the Anniversary field compiler import; b776-int2: + pb1 (b776-pb1: + the modern offense catalog the concept engine imports); + ns1 (b776-ns1: + the per-kit jersey number size owner, a late xbe_space owner); + pa2 (b776-pa2: + the play art routes owner, imported by throw_tuning); + ku1 (b776-ku1: + the Chiefs menu card palette module); + ai2 (b776-ai2: + the CPU QB reads and defender ball-play owners and their generated code, imported by throw_tuning); fn2 + fs1 + pb2 + de2 together (pb2: + the coach ring diversity module nfl2k5_vip imports; de2: + the front schemes module the roster passes import); b776-fs1: + the moment face scans module; b776-fn2: + the 2026 glyph fixes module (Bears/Chiefs nameplate letters, Titans 7); b775-int1: sb1 + mo2 + ek1 + ui1 + ct1 + hs1 + fast2 together; b775-fast2: + the late-steps worker/cache module; b775-hs1: + the hair styles owner (imported by throw_tuning so the cave manifest recorder observes it); b775-ct1: + the classic teams module (an allocator owner the space union imports); b775-ui1: + the MyCareer Career Home module and its generated code (imported by throw_tuning); b775-ek1: + the Anniversary moment kits stage (new game-accurate kit slots); b775-mo2: + the moment context owner; b775-sb1: + the Super Bowl field flank module the Anniversary field compiler imports and the franchise Super Bowl hosts module the build calls after Broadcast greens; b773-i4: + the Anniversary era kits stage (a5k compiler) before the Unc Bowl finish; b773-gr1: + the Broadcast greens module the build calls after the last field writer; b773-me1: + the Super Bowl event walls module the Anniversary field compiler imports and the era ball module the moment-venue owner imports; b772-vt1: + the automatic coach AI owner, its generated code template and the coach VIP profile module; b772-sp1: + the ordinary tap-burst module the abilities runtime imports; b77-st1: + the stadium shadow module the MetLife model imports; b772-ny1: + the Giants shoulder-number module; b772-uf1: + the 2026 kit art fixes module; b77-f5: + the honors page module and its history module; b77-v1b: + the period goalposts module (an allocator owner imported by throw_tuning); b77-p48d: + the defense formation linter the pack checker imports (stage 5); b77-p48o: + the modern offense concept engine the play library imports; b77-q1: + the QB Throw Power roster-edits step; b77-h1: + the punter holder module (imported by throw_tuning); b77-a4: + the moment shotgun-weight module; b77-f4b: + the progression row module; b77-p13: + the playbook execution linter imported by the complete-offense compiler; b77-k1: + the player-name keyboard patch module; dn: + the resource load guard module; cl: + the college references module; mk2: + the official marks module (its catalog is a data pin); ht: + the historic season-roster module and its phase-2 import; b75: + the Edit Player elbow-pad and lineman-rating option patches.
            # b773-sp2: + the human tap-burst compiler imported by the abilities runtime.
            # b773-ic1: + the exact pinned menu-icon orientation repair.
            # b773-mo1: + moment coaches and its newly reached scenarios and modern-coaches dependencies.
            # b775-mo2: + the Anniversary moment context (Super Bowl game type and moment stats), imported by the moment coaches.
            # b773-hu1: + Washington menu helmet compiler.
            # b773-uf3: + the exact pinned Pittsburgh miniature correction.
            # b773-pa1: + the 2026 pants hem pass (its kit document is a data pin).
            # b771-v1g: + the Unc Bowl compiler and its archive helper; the owned-span document is a data pin.
            # b765 integration: + fixed-size spare-capacity owner for dated FA/historic composition.
            # b765-a1: + the Anniversary archive pack, field compiler and their 38 existing venue-tool dependencies.
            # b765-s2: + two explicitly selected field owners and their complete reviewed 38-module source closure.
            # b76-pk3: + the file-pack reader/writer imported by modpack.
            # b77-f4: + the letter grades owner and its generated code template (a late allocator owner, imported by the build).
            # b77-f5: + the honors owner and its generated code template (a late allocator owner, imported by the build; the honors history writer is loaded by name, like the other roster steps).
            # b76-sd2: + the finite lineup iterator and final disc-extent guard.
            # b76-e2p3: + the historic moment venue names.
            # b76 p1: + the GAMEDATA presentation inventory (typed p8:346 marks).
            # b76-z2: + the xemu display-list stability fix.
            # b76-h1: + historic teams in Quick Game and its generated code.
            # b76-m1: + 25 more Anniversary moments, its generated code and the One-pool reclassify it reuses.
            # b76-vb3: + the 25th Anniversary kickoff gate and the two readers of the disc's retail special-teams
            # data it imports (the core return-play module and the kickoff alignment tool).
            # b76-k1: + 128 MB memory (K128) and the roster block in the extra heap.
            # b76-vb3 E1: + the kickoff return blocking rule the gate carries.
            # b76-vb3 D2: + the 4:3 widescreen menus owner.
            # b76-u3 A: + the 2026 team names module (the scorebug guard recognizes its colour rows).
            # b76-hm: + Modern helmets (the Guardian collection and the historic rosters read its states).
            # DESIGN: fc adds the guarded economy owner and its original generated code.
            # b76-pb (ig): + the complete-offense compiler, the authored-screen D pins and the native play-scoring gate.
            # b76-fc3 (ig): + the roster-fill composition module the economy and the practice squad share.
            # b76-pf P1: + the team-logo swap owner (the field swap's eighth pair).
            # b76 G (ig): pc + the play-call layout the scorebug runtime imports; ed2 + the roster snapshot reader and the
            # save writer it imports; fr + the franchise history owner and the career-stats module it imports; ed1 + the
            # project manifest budget/recovery reader the project archive imports.
        )
        for provider in providers:
            entries = [provider.backend_module]
            verifier = getattr(provider, "verifier_module", None)
            if verifier:
                entries.append(verifier)
            expected_closure = local_import_closure(*entries)
            if isinstance(provider, Nfl2k5UnifiedVisualProvider):
                # The backend directly imports reviewed product audio modules
                # and dynamically loads the reviewed adapters by exact path.
                # Both package init files stay absent so their unrelated eager
                # GUI/provider imports cannot escape the finite pin closure.
                adapters = frozenset({
                    "mod_editor/core/nfl2k5_menu_icon_orientation.py",
                    "mod_editor/core/nfl2k5_menu_icon_uf3.py",
                    "mod_editor/core/nfl2k5_pants_hem_2026.py",
                    "mod_editor/core/nfl2k5_glyph_fixes_2026.py",
                    "mod_editor/core/nfl2k5_nameplate_fixes_2026.py",
                    "mod_editor/core/nfl2k5_menu_chiefs_2026.py",
                    "mod_editor/core/nfl2k5_menu_helmet_w2026.py",
                    "mod_editor/core/nfl2k5_era_kits.py",
                    "mod_editor/core/nfl2k5_moment_kits.py",
                    "mod_editor/core/nfl2k5_unc_bowl_uniforms.py",
                    "mod_editor/core/nfl2k5_nyg_numbers.py",
                    "mod_editor/core/nfl2k5_kit_fixes_2026.py",
                    # b81-retail-free-art: build-time rules nfl2k5_kit_fixes_2026.paint imports by name
                    "mod_editor/core/nfl2k5_kit_rule_emblem.py",
                    "mod_editor/core/nfl2k5_kit_rule_fill.py",
                    "mod_editor/core/nfl2k5_kit_rule_recolour.py",
                    "mod_editor/core/nfl2k5_relief_2026.py",
                    "mod_editor/core/nfl2k5_anniversary_pack.py",
                    # Studio dynamically selects these reviewed field owners after surface compilation.
                    "mod_editor/core/nfl2k5_midfield_art.py",
                    "mod_editor/core/nfl2k5_split_endzone_art.py",
                    # b773-gr1: the last field pass, called after every field writer.
                    "mod_editor/core/nfl2k5_broadcast_greens.py",
                    # b775-sb1: the franchise Super Bowl hosts, called after Broadcast greens.
                    "mod_editor/core/nfl2k5_super_bowl_hosts.py",
                    "mod_editor/core/nfl2k5_momentum.py",
                    "mod_editor/core/nfl2k5_momentum_code.py",
                    "mod_editor/core/nfl2k5_defensive_try.py",
                    "mod_editor/core/nfl2k5_zone_drop.py",

                    "mod_editor/core/nfl2k5_guardian_cap.py",
                    "mod_editor/core/nfl2k5_animation.py",
                    "mod_editor/core/nfl2k5_animation_math.py",
                    "mod_editor/core/nfl2k5_scorebug_runtime.py",
                    "mod_editor/core/nfl2k5_scorebug_resources.py",
                    "mod_editor/core/nfl2k5_scorebug_ingame.py",
                    "mod_editor/core/nfl2k5_music_policy.py",
                    "mod_editor/core/nfl2k5_music_catalog.py",
                    "mod_editor/core/nfl2k5_music_build.py",
                    "mod_editor/core/nfl2k5_music_banks.py",
                    "mod_editor/core/nfl2k5_music_metadata.py",
                    "mod_editor/core/nfl2k5_music_storage.py",
                    "mod_editor/core/nfl2k5_music_archive.py",
                    "mod_editor/core/nfl2k5_xbe_space.py",
                    "mod_editor/core/nfl2k5_dynamic_kickoff_relocated.py",
                    "mod_editor/core/nfl2k5_season_cap.py",
                    "mod_editor/core/nfl2k5_screen_timing.py",
                    # sc2: mod_build selects this reviewed late writer by module name.
                    "mod_editor/core/nfl2k5_sportscenter_lineup.py",
                    # b81 sportscenter: mod_build selects the SportsCenter lines owner by name (director data only).
                    "mod_editor/core/nfl2k5_sportscenter_lines.py",
                    # b81 qb34: mod_build selects the quarterback room owner by name; it imports its page template.
                    "mod_editor/core/nfl2k5_qb_room.py",
                    "mod_editor/core/nfl2k5_qb_room_code.py",
                    # b81 trades-all: mod_build selects the computer trades owner by name; it imports its page template.
                    "mod_editor/core/nfl2k5_cpu_trades.py",
                    "mod_editor/core/nfl2k5_cpu_trades_code.py",
                    # b81 game outcomes: mod_build selects the simulated-outcomes owner by name (with sim_realism).
                    "mod_editor/core/nfl2k5_sim_outcomes.py",
                    # b81 helmets: mod_build writes all player model parts through this step, which loads its owners by name.
                    "mod_editor/core/nfl2k5_player_scenes.py",
                    "mod_editor/core/nfl2k5_guardian_cap_nxt.py",
                    "mod_editor/core/nfl2k5_equipment_pieces.py",
                    "mod_editor/core/nfl2k5_helmet_types.py",
                    "mod_editor/core/nfl2k5_super_bowl_patch.py",
                    "mod_editor/core/nfl2k5_hair_pieces.py",

                    "mod_editor/core/nfl2k5_audo_fixed_slots.py",
                    "mod_editor/core/nfl2k5_safe_text_banks.py",
                    "mod_editor/core/nfl2k5_scorebug_unified_adapter.py",
                    "mod_editor/core/nfl2k5_stadium_texture_writer.py",
                    "mod_editor/core/nfl2k5_p8_texture_writer.py",
                    "mod_editor/core/nfl2k5_unif_color_writer.py",
                    "mod_editor/core/nfl2k5_uniform_equipment_writer.py",
                    # b778-pc3: the inbox standings setup the build calls (pointer-only edit).
                    "mod_editor/core/nfl2k5_inbox_standings.py",
                    # b778-cr1: the Contracts null-college guard the build calls.
                    "mod_editor/core/nfl2k5_contract_college_guard.py",
                    # b81: the Super Bowl winner's scenes the build calls.
                    "mod_editor/core/nfl2k5_champion_props.py",
                })
                expected_closure.update(local_import_closure(
                    *adapters, exact_path_entries=frozenset({
                        "mod_editor/core/nfl2k5_audo_fixed_slots.py",
                        "mod_editor/core/nfl2k5_safe_text_banks.py",
                        "mod_editor/core/nfl2k5_scorebug_unified_adapter.py",
                        "mod_editor/core/nfl2k5_stadium_texture_writer.py",
                        "mod_editor/core/nfl2k5_p8_texture_writer.py",
                        "mod_editor/core/nfl2k5_unif_color_writer.py",
                        "mod_editor/core/nfl2k5_uniform_equipment_writer.py",
                    })
                ))
                self.assertNotIn("mod_editor/__init__.py", expected_closure)
                self.assertNotIn("mod_editor/core/__init__.py", expected_closure)
                self.assertNotIn("mod_editor/core/providers.py", expected_closure)
                self.assertEqual(len(provider.module_pins), len(expected_closure))
            self.assertEqual(set(provider.module_pins), expected_closure)
            for relative, expected in provider.module_pins.items():
                path = WORKSPACE / relative
                self.assertFalse(path.is_symlink())
                self.assertEqual(path.stat().st_nlink, 1)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)

        unified = providers[0]
        self.assertEqual(
            unified.data_pins,
            {
                # b81 modern numbers: retired and legacy numbers, read when the owner module is imported
                "data/nfl2k5_modern_numbers/numbers.json": "847e027758b39f0981403d8a2f0c643c5956dd6bada06fab8820acd6c7f27492",
                # b81 player and prospect heads: the list of reviewed bank files that come with the pack
                "data/nfl2k5_head_banks.json": "f6db0f0296ccdee24263e817a8e175305c6e55d844e821e6e342eaa3c96702e3",
                # merge round 3 item 4 (5c111199f): real 2026 opening-day IR injuries, read by the roster refresh
                "data/nfl2k5_ir_injuries_2026.json": "cb5c0fd274d9f201b29d14287df95c9d9ef2111ab67ff8117f8b8c56dda4f3ae",
                "data/nfl2k5_my_career_archetypes.json": "e7c4b05db6abba3edeb043a4b621ad6d6e8fc1cebb9c02199e8317274d0a602b",
                "data/nfl2k5_modern_venues_2026/numbers/manifest.json": "5ef4883aa61d6b2644f68318996d39e6bde8624e339b950df2b0a1b96445ec7d",
                "data/nfl2k5_modern_venues_2026/numbers/block.png": "1a6e2517c6f5f745a0a98712c4f19870ae964c8f81563d99351f2a1948d56718",
                "data/nfl2k5_super_bowl_logos/manifest.json": "562cd33f14a37bd50eaebbd8f2d0c402c58aed9d679c78320391c9ad8e101600",
                "data/nfl2k5_super_bowl_logos/brands/abc.png": "40089deda13e1be30afd5c0c7d07dccc5c9918507541497c6575f2d67c71896a",
                "data/nfl2k5_super_bowl_logos/brands/cbs.png": "7b7b3482fcfbe90b783800457d85404949d717a6ff8ba1534576015609193ccc",
                "data/nfl2k5_super_bowl_logos/brands/espn.png": "89dc92e83232b12e19e0efcac3d44e2ed61c3a38b4f06d82384a8802cb430679",
                "data/nfl2k5_super_bowl_logos/brands/fox.png": "845daec20b134a879a8e9e1662c4e909277271d0814810907e788e3ae928ac6b",
                "data/nfl2k5_super_bowl_logos/brands/nbc.png": "79763cd0c5f72ea741875e3c6e353b79dc67e5a4f8a05f90e7caff08a7afaba4",
                "data/nfl2k5_super_bowl_logos/events/NFL_DRAFT.png": "2afc6ea3ba5bf206ac81102013bcee3ceeca2be1f1085e0bc231b157e97fd204",
                "data/nfl2k5_super_bowl_logos/events/PRO_BOWL.png": "0a3acb9fd97cbe6b3338c559febe0bfde4857c0ebd1a5d95a55372b393866a73",
                "data/nfl2k5_super_bowl_logos/events/PRO_BOWL_2005.png": "de50114765f78e660256571857c0c1e922fc60b75d2eebe10f233483c2796d85",
                "data/nfl2k5_super_bowl_logos/league/NFLPA.png": "21add877e5fe1ee71ee26f8a45c69721821735511e143a518bbe7a6f5b4259c1",
                "data/nfl2k5_super_bowl_logos/league/NFL_FLAG.png": "0489eef7714bf7de5db7b32401cfa541287a8d5dd15066837cbf46bdadb1eaa0",
                "data/nfl2k5_super_bowl_logos/league/NFL_NETWORK.png": "787103a5dc8e5d71a3f96a35031149c1cd6976379558182081c6f95b35d78e77",
                "data/nfl2k5_super_bowl_logos/league/NFL_PLUS.png": "a041bfa252e88eaa9a1221d669390776aeb44ed205b58183317930ca5eb5e86a",
                "data/nfl2k5_super_bowl_logos/league/PLAY_60.png": "8dcfc189db939ece2cf5bd5b0d8369b218dca23888af8207f3e350f08dd49312",
                "data/nfl2k5_super_bowl_logos/super_bowl/LI.png": "35d9ceb588c55bcdb5b01a1e8d86e0b1c82df1d5d765299a11833b628a772cda",
                "data/nfl2k5_super_bowl_logos/super_bowl/LII.png": "4d29dc721ef89c2557c5fd5d6827d6daca27ec9197bd50fe67cba496f31e7f33",
                "data/nfl2k5_super_bowl_logos/super_bowl/LIV.png": "5fd1a4ea668e38570f7659a6ab2944b9234d227728c0b90180cef39e113a5a82",
                "data/nfl2k5_super_bowl_logos/super_bowl/LVI.png": "97fc8e02cc63059aaeac49deab4281da5bc96a8eba9fa506e250323fd67fa28d",
                "data/nfl2k5_super_bowl_logos/super_bowl/LVIII.png": "0e581e17c81fff5aca3d796155e6bf51ba485a9bd3806c1d33f89c1577b6f46a",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXI.png": "4f4e9838fd5237d4bce501485234ee6f8319760e0e4b4c6ec2eaa5e83d7b64ec",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXII.png": "7b5a95034580bbfbd5449296dc5dd6fd86c637087d42dbe3de5ef49e56a1d657",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXIII.png": "0bc0e48bf9c547becfe5ce1089d93bfc9e77700f2f00fb37a970e910bd918b50",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXIV.png": "163ec5c9e554e295e3973054ea283679aeafd37adb866e605f25e83340cac681",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXIX.png": "2dd919210ba6827fbe2d94511084911dbc5272caac7a2d904bf7711f203a9853",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXV.png": "db1f051d0b548f766701f8eacf0588cc5d16f92d128518b7e37052dac03c9022",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXVI.png": "029e8ba7ca5ba83e0a775d9a389a27290c050d188271093c1397800aef48805d",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXVII.png": "919252a74f14ffc6fabf7672b7f1d72bc8a9f98d7f5044674121d65dd4edc46a",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXVIII.png": "40ab53fea25febb9c39b242963ab9acd49500213175a5d944e33d2e27eb66549",
                "data/nfl2k5_super_bowl_logos/super_bowl/LXX.png": "51bfae5e02fdc6c678b49559483ce37c15e1bd5d8fa8d04f200154b371237b6b",
                "data/nfl2k5_super_bowl_logos/super_bowl/SUPER_BOWL.png": "1bf4fcf3d05bbdf4927ae74ccba26580d3ef27de4596c5e5e4eda70ee7e8e403",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLII.png": "16f8f8a31110b95ff134e38b850246fe234e96fc2df9a63ae004ad31d9acd4a8",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLIII.png": "7dd945a696a03d435f48ba52f6731c938ffc55f5d891eae31af104d73ace7e94",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLIV.png": "260a7d63a99f1aab41a29a90918afd37a2d64843a579a11ea47771c5b0056c82",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLIX.png": "b19dfb80f755903da9f2eef5fb21eb13628364b0e98849d41de7e515659eca9c",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLVI.png": "04c1f3e83de84cd8710ae35eb9d1feec0bd77c2089c2c2e4ae0fe5fc7b7f0ffe",
                "data/nfl2k5_super_bowl_logos/super_bowl/XLVII.png": "2d54985087ffe8ebb8133db8760ab1daab8762eddc20ec6ae20b2d66dab4fac5",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXIII.png": "130f5e2405c2c23789e1810f7650dec47b7a31e2b64eb01d88365d9aa87c16f3",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXV.png": "85f2451c355d842f98eaace1a02d708856a644e620b40e0481c6de78baff1c88",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXXII.png": "586fd00562b4b45113cd222b0ae441927f067850b5ec1a88dc2ed15e37a82f93",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXXIV.png": "c91c8271e7df7dd5dce4d3288297ea472af6a40e67d07749f75d056fd276688c",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXXVI.png": "093d7b1f9ebce0986bcc4a769245d4344537f02ee52bcf4fb3b59ca132763b57",
                "data/nfl2k5_super_bowl_logos/super_bowl/XXXVIII.png": "2052155591d82ec975db0e8555a1657a4fce1726a88a99c2963dbe0a714cfe2a",
                "data/nfl2k5_super_bowl_logos/teams/CAR_2003.png": "ef44e460818125fd1a2197c5a6779271d2a818ef53d596b254e4b3100e4f6bc1",
                "data/nfl2k5_super_bowl_logos/teams/CIN_1988.png": "6d382e567a2188ae78de7520b1dcccd14e4a858af27f085bb91064a41216c636",
                "data/nfl2k5_super_bowl_logos/teams/NYG_1990.png": "a43168ac74d9a9cf8e04f739a331086f3797aeeeafe2652b2cd2d4373d9ee0e2",
                "data/nfl2k5_super_bowl_logos/teams/STL_1999.png": "ed4fbc293ede71dc5f39fa7f9db6c4928c117e8abd1faaeb7cba19b2cacd566a",
                "data/nfl2k5_super_bowl_logos/teams/STL_2001.png": "8bfd3de6c9c804ccfca5b356359e7125475b4040d0730b53da4f47e21ffad1dd",
                "data/nfl2k5_super_bowl_logos/teams/TEN_1999.png": "34ce439c958ffc44f9402d48e4a4ff8f2056bda02933e946a42c634afbc6717e",
                "data/nfl2k5_front_schemes.json": "fcde8b621ccc96a92aaf5fedee5f6c4de979aff10b2f7fcf944639b23a541027",
                "data/nfl2k5_moment_era_kits.json": "6f7095e05cc31ece037aa40cf2d5b315c45566482f7b4a1a6a855067d087ac76",
                "data/nfl2k5_era_kits_pins.json": "de18bdf5f1b32067b286c72c275641a6e3498791f852b6bbe48ea2c80ad0db90",
                "data/nfl2k5_moment_kits.json": "5fe6779f61798a5de9d5bdcffd308d4012505671259b8e562495e859f91a4a2f",
                "data/nfl2k5_moment_kits_pins.json": "1534bb71b95b0eb6f3cbb71f3594d7893e20409fbdfe3aa0f49d78748d1da561",
                "data/nfl2k5_release_gates.json": "547bd69c2e5aaf02a9af59fe9d1f6e84ff40e483c3d1ae492d5b7da7dfceeeb6",
                "data/nfl2k5_unc_bowl_uniforms_pins.json": "84dc131eebe5188fbfc18eee5187abc8ac5aba572b3796a35d2cd905a2769fe0",
                "data/nfl2k5_nyg_numbers_pins.json": "e1d34f4a340820f6569f362a91e7a1a5f5f96fd74c3a46644d656500a392f2da",
                "data/nfl2k5_kit_fixes_2026.json": "d33818434feb3f30e5d2515eaae1b186f97bfc6344bd477298550885bce96156",
                "data/nfl2k5_kit_fixes_2026_alts.json": "23bd5cc123072931182a0df242abdf4e1c6b36c3ce57335cebb15f720e5b56fe",
                "data/nfl2k5_kit_fixes_2026_uf3.json": "8850133ecf6e856f59294b0229364ced1d48a6c7c7bafd3d739d1dc9262d391a",
                "data/nfl2k5_kit_fixes_2026_sea1.json": "6769c2d5de88e82564e877e29949666d24734a5b9e4953df8b8b796f1170b8a1",
                "data/nfl2k5_kit_fixes_2026_ov1.json": "506d9592290de13e4aeb17a23a0febf147e4392b985646ef9c0df5e15765c9c4",
                "data/nfl2k5_pants_hem_2026.json": "c85ecadefb53337ab7b97996b36b9c36d2119e4745f64e1bab34e321162aa9ca",
                "data/nfl2k5_glyph_fixes_2026.json": "a709d39b5fb5ab4a6f6793e6626d36771197c6a196c410b8057e58f899148387",
                "data/nfl2k5_nameplate_fixes_2026.json": "7355d418763d422acf76a0156db40f31fdb9587024529df646bd8fdb71ce2aa3",
                "data/nfl2k5_glyph_fixes_2026/TEN_28A0_digit_arm_7.png": "01252bae05b33caa13780327eafd8add37303d54bc27d46429cef61230a292d5",
                "data/nfl2k5_glyph_fixes_2026/TEN_28A0_digit_jersey_7.png": "5da1a357b81632f469e23f506155ff43af10b2fad036a3de285145e7b694c713",
                "data/nfl2k5_glyph_fixes_2026/TEN_28H0_digit_arm_7.png": "078b28a7a0ae54e18d08b4580155ba6fa49fe566932305c7decd795a96f6d17b",
                "data/nfl2k5_glyph_fixes_2026/TEN_28H0_digit_jersey_7.png": "25727ec3a92a703131e11766c4da6a781a63855be44d10a0a961e451cad02de6",
                "data/nfl2k5_kit_fixes_2026_ku1.json": "f7cfa948464bfee5082df3fedb580ecc143662aab745dfdb4741a80ec2ecc531",
                "data/nfl2k5_kit_fixes_2026_sw1.json": "a71b20265b39f25c97d518979f8cd2736ad97368f2b190ac1487fed1b036fe0d",
                "data/nfl2k5_kit_fixes_2026_names.json": "cb354c62aa6b6e8de0ff01e9f25937f0a2e54169bfc37932bd689599529693fb",
                "data/nfl2k5_glyph_fixes_2026_b81u.json": "64190ffa33e28a842e1cbb413100c6f4e4473869be672dd285a6a759f6c49361",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_0.png": "26d9a687f3d5b42b484cee12564b93815034384654dcc5e137e69957f89e20c9",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_1.png": "6388edb77bb69daddeebda1b96d96b2cf0532b7314a02492ea5f78290cff195c",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_2.png": "5dc0b5217b5df5da541acb6e87b9a9bbe4d953d7c505db3753f09124901b9ca8",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_3.png": "06b923bbc3f0ef44f2e3a87e2d0c69bd5a33d8f9e5a63fd6fb2812224827118f",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_4.png": "ec60757a89eec56eb4cb51296d1279dcb48165d981a8e4390712dd65490d971e",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_5.png": "0007ea69c17c4aa5f5ea826527de17280ca9e0716855d2161d01f5262857b3ed",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_6.png": "0c8ebbb3b2fdde5db4d21ef558cb1f44c8137a3acafcbcc3b6a91e8281f115c8",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_7.png": "aea9b035bc6002a1fc8edacbd90bf92efbbe7d45f89a78431abdf2dc1cfa14ac",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_8.png": "af14b2106f6660fa732d7f81db9f527a9cd9391bdd13b76b2ef3dbc26887b88d",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_9.png": "1ae468d59da7633fb677373729d2df4a2f31cb5701d5799893e8cf4dd20e38a8",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_names.png": "e1c023ca9337dac48af99103accceb54e1d1b62c24ba5318a99e08d6feed63c9",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_0.png": "09f227a1463e3d3e07c0b8ed96383c16e40c575f7772d452643eeebc6acd2acd",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_1.png": "c08191d18d99abe876117a12253c73623b5fd9f30688e6c2f1db9523cf5842ee",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_2.png": "322d2a8d0cfa36059ccb5cc40e429d44dc1efe0926b1903640ae9512ce4ad208",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_3.png": "033230579b3a60ff8f05a0a8bbd28e2e99280935d3156feaf29763e815a814c5",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_4.png": "080799f8c2149dff351d098c735dbcd420aaeb49e5cbe61c75ca4d17f3ac4162",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_5.png": "8ca26204d08dea440b6df16e9c799a4bad70a9be9130bc6fbb8a1cedf2c1a4ef",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_6.png": "3c4724ac12b20e524f19d6a85479c88bf1537b7f56602a4f7869283b49eb1300",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_7.png": "fa0712421aaac076cdd7e2b118c02e4e072a9473226b657de435889c0670251f",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_8.png": "02644868de5a98b9cfbfc0664ed438f933acc44fe514900a0af51fa5a78fa12e",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_9.png": "14692c0b48a2dd55dfab879ec17e4a77da77a324996e2fcd35d9e4a289f88126",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_0.png": "a6d6bda51977a867ec996d373a2cfcb87a3e580062acda7652ac63ab3cf6d695",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_1.png": "9584deda3afb984cade02e04c98498d48b74d1896afd788a5b8bf4113227eaba",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_2.png": "1f39c157d2b84aa27315a1764f102bfa4bda9e134f1289183b2d8159a97087b6",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_3.png": "aa67380b3dbb2f7c8fb4ca650329725b455cc867d01b9a6da0282530d77d026b",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_4.png": "ee8e48efc1c022b6a39f6044f66fc497e8d17813301790d33651640719c21db5",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_5.png": "3d58a4e266b667414390fb816e4224ad68e840d4083c9b8cfcbdc8851eb06537",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_6.png": "5e283dc43f81aae07001535dc0a9f378c11f60207d36080055bc62020adef510",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_7.png": "169bcb26af7ee1616ca306329781145a2fc8ea8e7c878bd9ebd271a1aec7e745",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_8.png": "cad9475458bb6594dad79becfac37dbb71f80bcf58c5ec38f879802d4da4622a",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_9.png": "2111dbed90563a3c2b5743ecdae254795d0c6ad223d726a8198a718803b48400",
                "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_names.png": "8af95febd15b64ce4b8239da3c0654059f4d840584c96f62e8aea01bdddddff3",
                "data/nfl2k5_glyph_fixes_2026_b81u/ATL_01A9_names.png": "dbf9f1a5ffc148c8bb6f7d5643b793c7a8257fcbe58178fbe6bfa637bdb8b17a",
                "data/nfl2k5_glyph_fixes_2026_b81u/BAL_02H0_names.png": "8b5bfff28269d2c5352d157e5d0211a74ebce98ee9fe0dd154475582346bc816",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_0.png": "4e1b612ff355170a68ad41dcc67571a3921ff4632bec0b41c13033543d27e88d",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_1.png": "1be4533843283c071646b6bda9fbaa01877b9b0c85b1fdce602d48f5f411888b",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_2.png": "f2cec0e12d01030ee2fd3e3a3315951199ff0f283a9c97e9652df8af01e41452",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_3.png": "50f1a9f41ba822befda6bc32d3b2a56b5ef3d06da71988ef8f5bd2efca7f6808",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_4.png": "b20b49da83f608e1ac31bf47b7ec0da89f0f2b1b2742bbbfea555a5696897be8",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_5.png": "886899f8fb796bc1c1fa4553caad08b4e78381d570eccc1766fa9d384c150150",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_6.png": "5c01afdb3d453b2b4bfd62245965d776579a1db6ec640253a1f34d01b9a42b7a",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_7.png": "2fc24d8e51628b1fabc14e536b7dab94fa52772b89ee4b31e3a20ecc2cacca00",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_8.png": "e8e71c700598ba45cdf07efde346cbaa67fbab2b013fb59939bfddf345d870ff",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_9.png": "f6e2900abf01fd4b1a3982812c53e55c999b48513f2a1d89e51abbe0bc9c6c25",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_0.png": "64f073fa8987707e40703d62ad08b59d1c62384fefc8bc589acc0dc4f9b780ae",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_1.png": "e9c0161b60d67905cd1754b2720358c12f981b445b264343585614703a94ebda",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_2.png": "9d8896c96bcb9b13a30c82065f184d584c8aa9a2d9e922ec311ecc7f3f14a2d2",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_3.png": "b4568658ae1a3f944bc8eea526d78f4cdb53c19352b58f121c0ff5c63696c8ec",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_4.png": "45f54bb77475f2fe03342173a7f3fab40b307ecde333b11cbc22d127fcd74cf3",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_5.png": "c57f268ffa400a958223ba388f28a9cc000bca5e2859ebae99baceac7e72d8cd",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_6.png": "89544f3a907f1358c878323e7f2f978b9c51f1281072d9649aeb8808787787ca",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_7.png": "69ea06ceab43d66134c038844baed2b5e4caf41ed2c6d30582f7fdc1323d74ed",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_8.png": "b0a52e487df2780e63f4b3f272ca6836c396e968bef6af4ba1af8fa9a43ad289",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_9.png": "d2bb58a7d7480c43eb5513a460aa4047323928c6d5b035ca15ec1addac368455",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_0.png": "67e88d4aba890f79449c760999a720d507f84d35c738d2a1445f8cf6730e25a0",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_1.png": "f70a4694990db70a8594d5ca35b81f4bf431d3fe8caf695f1cdbbf434418e4fa",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_2.png": "ef4deb36ede2cf2fb0bbb4967bc3aa077fd5451aa231e66fa7d4da5dc66dc840",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_3.png": "ff22e18643a1a2e325e469fcf51c40652f3f862f0c545e222d1e6f16e4a7dc20",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_4.png": "1e1548bad01ae08eca3e4b158e7a27365309e89f0063e491af7a7fe0b366ef45",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_5.png": "9da49f2b6e6c8feff90c2cb9af1b82c806548aee815adeac8a39e61b97e42ca5",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_6.png": "453b0afdc536ff0b1f0fe6cb1366fb0296d2bcd13e8374ec7e3afe49dc65f9d8",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_7.png": "7d5e3613ecc953c611ba0d9ee5b861b5e39f258a0c12812e0bedcf62bef4d39b",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_8.png": "8002666a08c4c4fca048d162b1bba4def6eb9cb54624c16553b07ef0f91e791f",
                "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_9.png": "ecc60d06a059712845203465143fdf2bdddff409aca391996427c00ea6e14556",
                "data/nfl2k5_glyph_fixes_2026_b81u/CLE_30A0_names.png": "984e38cefdb74e6f2d3f2813bcc53f1c60ac682cb7b98a9fb0b262da4c6b80a4",
                "data/nfl2k5_glyph_fixes_2026_b81u/CLE_30A4_names.png": "878203c70a53f773abe4d498d902aeb29c656506af095ef2c4e82d5c55957a3d",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_0.png": "f90a52f074f8eabc78d24ef2fcc908358c1761d938783afa6d2e82a29b22728c",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_1.png": "22e360031f7b86a7d062e4211a3888e60e28cef6f89d114cae6743a92add0c50",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_2.png": "8982eba2316206eb3646bd92072ef4527fd35848e42df2c58c5ea514e3d9c309",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_3.png": "45977a8720abbfcc031582e0e974435bdc8ff72223ae03d4987ce409948c80c7",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_4.png": "83f897256eac0ee6224cdf76a9552e0d6cda1ccf4dca407cacb80a74fd1d29fa",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_5.png": "5464f2adfd2c239573c8baa4450c421b99c08d1b03834c3bb173f3513578b5e3",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_6.png": "4fcae551d99890b51b29ed6c759984af84819ca11da473c37e94550e998d1bb9",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_7.png": "e92b3c715797cf18b7103a4292f33af0c3ca3ccd53416628d368899a4d935de2",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_8.png": "d6b344c48be9fdab22c0ef42c677125b77a75b9edead0a35a52c4cd8db823ca3",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_9.png": "fe2b01056596363b0d94903b61c50106b42833144a6e4b81f261b1d53c29edc9",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_0.png": "cb41b4bc2dee5bcbe3b99ea1b1baf358fd5675a17ce78cd59a850fdd67a29e8d",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_1.png": "5f90d02ee52de8451e7e533ed1cf79b3a5ae7f20a788854432e9a99b3ec65b21",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_2.png": "e280eb6b4732a86fbb0f85627b8f3e5be235f75400fa887c131a4605942c3fff",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_3.png": "fb9c1737a110128637bc11c9fb1db5ffd5832cda669d9eed417587c7889144d5",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_4.png": "b3d647bedfa451c1e30d9cfd5c942e59f63be452f21624591f6fbadcf9578eb4",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_5.png": "94315f0e8891a0524772e63324560b572ffcaa3be691baf2095e1b58ea101f78",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_6.png": "a333d402986396a7e87c94de6d40211343445d62026c7f065675c34e0f6913af",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_7.png": "6328121511c2e0cd5dcf890771b09c8d0efd95ae6d5e1e974bfe4649b57ebf99",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_8.png": "ed6227aec8297228d3aefba71fb064ccbbcde1f49797e4a7fb3e6159f364b48e",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_9.png": "eca7b850edd4756b0806f69cee7e2f972bac1cd915aec37f38b40cda564eb830",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_0.png": "efa81f56a2e92cf563a3630e6d064533c4af84971474f54f8f6ca160789ff265",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_1.png": "aa0c44cc91698e05aa5b008e9f7e0e3dd6d1637a0c7bf94975f06952588d5789",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_2.png": "2073a2aef87fbf0f06ef7efda1ff6d978a788877a0f215f13fa985c4b9fca1b2",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_3.png": "75f684ca4ff90e14c5c38dd44df87d4ec3fe6a5a34843cff79d7c8d70f57f33a",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_4.png": "1b52f6529fa25e26c8cfe50e890249db3c8e88064961da80e7a62a635dabc91e",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_5.png": "c1d6b4750b1f72185291aef4695a4398cb318f4c3fcce7c4462039465828935c",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_6.png": "8bd786a68260915a67236a8ca2500583b0317f12234bbee49c5bfaca9ccf7033",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_7.png": "3b403075cd67327b5f6e25aa0bce3e7a858ae0fd360efaae1bb8c27d71900bbb",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_8.png": "98d841237d395c4248b555fc57910452d034da9f43a66ce71e5a4ef892a77094",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_9.png": "455b8d996d1b7e555857c69c23c04c466668acbf4d55d0d60686e31cc8387839",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09H2_digit_arm_7.png": "e8aa701b948e5668cab133fce6dfd4566ebaeb77ad7d5e9d480e16363d7dcde8",
                "data/nfl2k5_glyph_fixes_2026_b81u/DET_09H2_digit_jersey_7.png": "a772a53be2788b16a985c59a95f68ad1f7f6c4d849dafa3f4462c9d0241bca18",
                "data/nfl2k5_glyph_fixes_2026_b81u/GB_10H5_names.png": "bf0f5c4ea308593f3f0bf223e3de2c4cf85cb2d8da2e35a79e71be7e62e8b537",
                "data/nfl2k5_glyph_fixes_2026_b81u/IND_11A0_names.png": "c149e9477a02f091dcc561a878e6cf6560821bddac59e13fdbf88309c4a341fa",
                "data/nfl2k5_glyph_fixes_2026_b81u/IND_11A3_names.png": "a14b2f73bec7000d1eccc4bad36be3036b76fe23ef91061a52de6f1b55205306",
                "data/nfl2k5_glyph_fixes_2026_b81u/JAX_12H0_names.png": "888a4b693598b11afbaa94248b2aa20e796058e65fd52bd49526268fd2809f98",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_0.png": "9700cbc5867fbc92c2d74b48a7d763f6a2bd6f8d81c355966b6ff74fb3f4827f",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_1.png": "b8dc64a931a02383abb9a0e45522e1f68186ad8280ff3bd1aea9b1451154a1c4",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_2.png": "82bcba6a69f5b775752f5f8e48bd61b8f9155bc09adf59cb374077914e564f5f",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_3.png": "68a06a0660b228d8c6c3969d40d054d5c13c034a20ca0a54b666f4019f816705",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_4.png": "2317bbd2aa2ba68c1c4400eaef3b58cbb735a90f19719854a7660b77a99dfc26",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_5.png": "a81b815ee12ccca17b56ddbf0ce7511f542c4d348c89b21370298ba7b9856f5d",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_6.png": "caf9193b8a2d2e13cf8485ca6f435863eda9c50c77085e48e5c5c2f4821b8fb9",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_7.png": "09aeb69a77161ded4a8b62a080f0a83d6c7aa6a82f74b276ba8e5ae0df9b32e0",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_8.png": "abe397d895eee5396a1f5b140d68f93fb643a4efcf82d2da0d517b90ea441954",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_9.png": "9bf8bf05148f104274356037d6acb1953aa43526f2d203a05b9aef4bf86f926c",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_names.png": "5cd5717d3ba95745824c37a872d9e6b067f8ca1958c57077045da31b10f19113",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_0.png": "88a51bd17650b4e3096a98a1de87d68ad9b0f37b864c66b7c2c08ec3fd5f1367",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_1.png": "1bb55a0e58f39f8625b183d1c5f0b95f63ef792dcb60741145b03eccf6ace5bf",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_2.png": "d88d0f7a742a441d859a5ee59fea72f6b814a982b25b184a2c5bf684838a40b2",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_3.png": "63183997f7a4d0f09ba48df20596b65fe6cd2bb172929ce4ecc10a66d043981a",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_4.png": "3edbf07fced3e963099f46d31a08b355e9b62ba537cce0aaf49a14358ffe7273",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_5.png": "b2637bbf5dd851cc61d038f74a057ae4d820e51b699b5760fa43a110b5992cf7",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_6.png": "8e9a85c5c5ef395aabc8b5215b72e2db77a8fc9a4e54e006fa7512988ead0211",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_7.png": "6daa94efb9631b3ef17d568e2e3f937e91719b480f722238eddc97e566297135",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_8.png": "30e73d1bf7cbdfc04861e8a67901f80c7b3a76e506c66de2bd0a3ea9223dad73",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_9.png": "cf1f91c2b811ceb12bcad08a10f9de47ce7796e63c473f618cb59bda81fe3708",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_0.png": "90bd565b16ec8194249784bfbc111290973d794f318c0b8504d7f4f35f98988f",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_1.png": "ebd174dea9b315978f63f55db1551d56bcceeae04d3f2067160c4a8666f229f2",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_2.png": "ee4ac50208c7a4ea1291d10da1e293ef4a49799aa39f0e3be5e7236e388af67b",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_3.png": "0aded205b3432e7be583851342b8d9536e91d2214a60993caa1689ecdc227795",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_4.png": "47fa972193f97cb841cd363f699c27cee58637f589a0988f5a580b875db73880",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_5.png": "88e4ca4928506c1b88db51c878ba335c2f217ab57d9715da3c41c9d727fe8456",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_6.png": "9aed328b17c7906baaa03df72b10c05598c676e7f88e31ac6f42bc9b885e3826",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_7.png": "7595f88660ba16a4c1d1dafcdb2fe1461824eea04763ea572c5a593a8a6895c9",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_8.png": "e67f840185a86ccf86dace33391a7f1c983f18fedb8471c43614a474d15032fd",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_9.png": "407be29cfa6347ca09cfb4a553b2aefa44e877de11bfe680eb080cc1da003ead",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_0.png": "7454e424721defc3d66b2604e27565dbdc919899b1c599b42e72eb626ebe3a92",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_1.png": "f75309cc844030d515a6c7daa183761be73a56660153f08ed0f4399dcb51a3bc",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_2.png": "97c028d788958cbcb88c01cabb61810c28f018a53cefdfc737b67987daa8b0cc",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_3.png": "e55bfe2476f6365484b7cab21ec647e183f27d67ea9262e74f364f8da17b2756",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_4.png": "3e0b987ec89e57e21d637d4b3141a48058f95d1334c274460e0115d277160d90",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_5.png": "7beb2e583862bb74ec9fb34cb9ba782803b1946cf900c6f8e69140a68e927c31",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_6.png": "39c3ce203899b25c93fa799284a7bb8cf95882bc23dfdcbf4efda5ccf558bf7a",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_7.png": "5e47ea14159581e34e5287ebd340fdbe220def8765926e08c494c7817ff48102",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_8.png": "940a092d5a2776bce8eb123f504939288d12a6d6727b23d0a72a961468fbf4b4",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_9.png": "4d0cb29b471686cb30b899348b2ef9dc545efbde6408b8c7c3d4338db68d94ad",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_names.png": "323d2609029d68d62ece815aa74e487fa2c59158ab4eadcc78d66d269b976437",
                "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H10_names.png": "e493e766fbd84850691547c1afe195402544b56039cb45a1879dc0e9e2cccc3d",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_0.png": "14d7bc9ce2ea84c8274f883b9bf3df7dce7d0dfca44c65c1c11edb81b5ad3de0",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_1.png": "84c16129ffa3dd301bb4a68ef1f05929d68366e2cbc6ea354ad58e9346203827",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_2.png": "6a63705c0dcc114305620b11b55cc28a1d617a68826c986f7588adb4306cf35e",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_3.png": "28af6973adb17015e752a575428959703d01d1afdda7dcec3d9940067f3da860",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_4.png": "749b78896bff567c55b52ae43ba4b926795bb379e5077c54756c6352b76b4f50",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_5.png": "07a45a13455ba19e7d663eacbdd87ce9fafe74261e883a2a55362589c804a3bb",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_6.png": "cd505b51852c91e35cdb71778b65330c3037ddb64a429723515d1a4ffaf66639",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_7.png": "34f8248e262c4ea3d8874fcdeb9f7d71762e39f899ef9c5b03983578a650bedf",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_8.png": "07e3e0203bbf73b75875ed36daef65ad62ceb272f3551d74e5cf225c3a77bb3d",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_9.png": "e4850068561851c9d088231c9dcabe4b1e1500a38321256a0a052bfca4002ed8",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_0.png": "9221970ed7e83c00c7421d0114de9ed4fe70c3b4db51cd2fc63c1dd0c9dce112",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_1.png": "6169a54d73b6b63a555cb50b48dd668b2e8469cd12903f44f75b52750809df03",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_2.png": "7814d5955592bac35b85edb8c962a469e500bd24bde2917e0d3fda5a851142bf",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_3.png": "6e36e970cefe6520cc8e8932627e0314ddd13c30e6354ae03cb5a3a0a2dc4b53",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_4.png": "38c6f937ed0194d60fb47a73632b206b6de3bb66ebf9464936b03eba620f2346",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_5.png": "5d863be30d5ac25da79ccce5525a8f6a6f1f6b640acbb9ec9f94c8eab9c3414b",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_6.png": "cb9899775442c027c9b93d7e93cfb94a828d9d4284f72d537d2a2fbeae1156eb",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_7.png": "8e536f6829a6a0d526df94191c8d45886932685fbf8ef19215df19e26a6918e7",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_8.png": "8eafecc103bccdc8eae30914dcbd2407b05211f718f41dcccf8a22f48630cfff",
                "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_9.png": "e75452eb6951aae52b7bc894efdee112bf105534f98a42d9b4a22a03d8e35887",
                "data/nfl2k5_glyph_fixes_2026_b81u/NO_17A1_names.png": "5c7fd7414db7941ea7f5fdc3a31d5567f87d2d4978c70a03773626aeb140ee17",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYG_18A7_names.png": "e555d92e4fda290d6a90736c46d5a7101c57659d123fead6fc8328ddedf0c243",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_digit_arm_2.png": "d0fed3bb15c042590817430138497a70df7ace7c56163d32044afcf503ad2fef",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_digit_jersey_2.png": "8e472e5e68e0aefbff4aff04c3e75cb3439d9e40af6a8ae3e7ba797308954ff5",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_names.png": "77d3bd88536a23960be6ef0ee1505e58246d925b631dab8be6bbe6b096231657",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A2_digit_arm_2.png": "30b5d5c522f0c98bd5a08fc32e77f1b6fd73597bdcb9ad22523b03ce4debac3d",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A7_digit_arm_2.png": "4f028b55a539218e791db196e5e96b89f183f24a1336f83e220f2db61f0da4c5",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19H0_digit_arm_2.png": "bd2db48b4fee62302330357d048cedb586a12d8b647ccfd8d140bf93c9884f2f",
                "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19H0_digit_jersey_2.png": "65bbaf358df77e73d73665ff23c3783a74af3d57c0b7c868265cf7245de5402f",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_0.png": "4e1b612ff355170a68ad41dcc67571a3921ff4632bec0b41c13033543d27e88d",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_1.png": "1be4533843283c071646b6bda9fbaa01877b9b0c85b1fdce602d48f5f411888b",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_2.png": "f2cec0e12d01030ee2fd3e3a3315951199ff0f283a9c97e9652df8af01e41452",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_3.png": "50f1a9f41ba822befda6bc32d3b2a56b5ef3d06da71988ef8f5bd2efca7f6808",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_4.png": "b20b49da83f608e1ac31bf47b7ec0da89f0f2b1b2742bbbfea555a5696897be8",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_5.png": "886899f8fb796bc1c1fa4553caad08b4e78381d570eccc1766fa9d384c150150",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_6.png": "5c01afdb3d453b2b4bfd62245965d776579a1db6ec640253a1f34d01b9a42b7a",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_7.png": "2fc24d8e51628b1fabc14e536b7dab94fa52772b89ee4b31e3a20ecc2cacca00",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_8.png": "e8e71c700598ba45cdf07efde346cbaa67fbab2b013fb59939bfddf345d870ff",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_9.png": "f6e2900abf01fd4b1a3982812c53e55c999b48513f2a1d89e51abbe0bc9c6c25",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_0.png": "64f073fa8987707e40703d62ad08b59d1c62384fefc8bc589acc0dc4f9b780ae",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_1.png": "e9c0161b60d67905cd1754b2720358c12f981b445b264343585614703a94ebda",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_2.png": "9d8896c96bcb9b13a30c82065f184d584c8aa9a2d9e922ec311ecc7f3f14a2d2",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_3.png": "b4568658ae1a3f944bc8eea526d78f4cdb53c19352b58f121c0ff5c63696c8ec",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_4.png": "45f54bb77475f2fe03342173a7f3fab40b307ecde333b11cbc22d127fcd74cf3",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_5.png": "c57f268ffa400a958223ba388f28a9cc000bca5e2859ebae99baceac7e72d8cd",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_6.png": "89544f3a907f1358c878323e7f2f978b9c51f1281072d9649aeb8808787787ca",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_7.png": "69ea06ceab43d66134c038844baed2b5e4caf41ed2c6d30582f7fdc1323d74ed",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_8.png": "b0a52e487df2780e63f4b3f272ca6836c396e968bef6af4ba1af8fa9a43ad289",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_9.png": "d2bb58a7d7480c43eb5513a460aa4047323928c6d5b035ca15ec1addac368455",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_0.png": "88a51bd17650b4e3096a98a1de87d68ad9b0f37b864c66b7c2c08ec3fd5f1367",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_1.png": "1bb55a0e58f39f8625b183d1c5f0b95f63ef792dcb60741145b03eccf6ace5bf",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_2.png": "d88d0f7a742a441d859a5ee59fea72f6b814a982b25b184a2c5bf684838a40b2",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_3.png": "63183997f7a4d0f09ba48df20596b65fe6cd2bb172929ce4ecc10a66d043981a",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_4.png": "3edbf07fced3e963099f46d31a08b355e9b62ba537cce0aaf49a14358ffe7273",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_5.png": "b2637bbf5dd851cc61d038f74a057ae4d820e51b699b5760fa43a110b5992cf7",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_6.png": "8e9a85c5c5ef395aabc8b5215b72e2db77a8fc9a4e54e006fa7512988ead0211",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_7.png": "6daa94efb9631b3ef17d568e2e3f937e91719b480f722238eddc97e566297135",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_8.png": "30e73d1bf7cbdfc04861e8a67901f80c7b3a76e506c66de2bd0a3ea9223dad73",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_9.png": "cf1f91c2b811ceb12bcad08a10f9de47ce7796e63c473f618cb59bda81fe3708",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_0.png": "90bd565b16ec8194249784bfbc111290973d794f318c0b8504d7f4f35f98988f",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_1.png": "ebd174dea9b315978f63f55db1551d56bcceeae04d3f2067160c4a8666f229f2",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_2.png": "ee4ac50208c7a4ea1291d10da1e293ef4a49799aa39f0e3be5e7236e388af67b",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_3.png": "0aded205b3432e7be583851342b8d9536e91d2214a60993caa1689ecdc227795",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_4.png": "47fa972193f97cb841cd363f699c27cee58637f589a0988f5a580b875db73880",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_5.png": "88e4ca4928506c1b88db51c878ba335c2f217ab57d9715da3c41c9d727fe8456",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_6.png": "9aed328b17c7906baaa03df72b10c05598c676e7f88e31ac6f42bc9b885e3826",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_7.png": "7595f88660ba16a4c1d1dafcdb2fe1461824eea04763ea572c5a593a8a6895c9",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_8.png": "e67f840185a86ccf86dace33391a7f1c983f18fedb8471c43614a474d15032fd",
                "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_9.png": "407be29cfa6347ca09cfb4a553b2aefa44e877de11bfe680eb080cc1da003ead",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_0.png": "36c444dd9dee827e1a4ad72922ca182cf1fc0c60ea6f6bbab59a20e12e221661",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_1.png": "786873650107e86a357e5fde7149e73db3ac587f92be6b5e653f61841e75803d",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_2.png": "6f33559ab0101c6fb0147cd94dea94cc878f55a4c8a33561d3f125d2a80d34b3",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_3.png": "4a03284b68b1c91892c05a596e24bd966fb4657c3278a886f9f344920493f71e",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_4.png": "91819b14b493e34e36fdd971bd7b91ee7da549a87a30cfbad3bdec749210ba73",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_5.png": "6a528b873cdd0dd91fa47222eab1166b1201b592fb2501439582e579b3a2f9f5",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_6.png": "7e595fe39327990de270b3231e5912a50e02fa341b2c5b577eceab1cb0f289e0",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_7.png": "356ebb00828c98c969615dd02290557a598babe442efdd3832ef8a497663aadf",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_8.png": "0a4d10272792cd4756481b07aef25e045981fb294e7222ae763d8ff5b2cb6bbb",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_9.png": "f1fa6f3aeab6ca2ee77a12cba075895e3dcfd6fe636ad48da30d7dab570e7c89",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_0.png": "224ce36677900dbf90ab78013556b0536a3537ea1ef9d90bfa54a249a0e14a83",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_1.png": "97b4bf9f589ed85809d424521373e8aa89c15abe2d9ddc86f3f5c46bd3f34124",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_2.png": "ce5f1fa3ef3da744297e0f1274e6a56c44491dee6e6e8270008e6739c8d20e3e",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_3.png": "13aa5e89bfeda627116cc3cb637af7ca92b90c0e4fc0738f313b847de5a3fb95",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_4.png": "0307e749f20043c7d6b5748449d41ac8d537e8128d0d032f690709ae7b0fbfc4",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_5.png": "c3fd8bb3460a502fd27f89dcb82a2ad7838998feab3c486331d4f7ecaf7f70ba",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_6.png": "417f6bfafbf4ddcc019b73b641ffbacbcfa602a0522eb755ee8a73154ae39ad9",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_7.png": "8f961d4ab6b4f32793ea9edb50573b88487b582c1570fa2ab21098240e0fbaf4",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_8.png": "f3870c1edff1a13a764d4af4f899e41829fa0d043d2971120169de9bfe1eca0d",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_9.png": "ecfeab28195b27c20219bd9353e55be58560f28222f085b3ef52d894dbfb84bb",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_0.png": "870c5077665b98ecce85397c0dba3aa535b084783c7215f1befc32de01e8d17a",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_1.png": "7267a141252287db2eb74d74765d50660f029bf973da824e9ca2d3a5f0090f20",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_2.png": "16c30f2dc2721cfdc8807d3d23e0b96ab9b462f6af96582a1fbbdf4f1b325680",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_3.png": "b0a1a10761de725fd7545b9c6a2036431982a67e22e5fb57c0b3473113b029e1",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_4.png": "61c64a0e049b40738abfdd149db30f072af80e4b42e2ba75c6a7e6cc2d667168",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_5.png": "b610938935dc9192539eda31c702ee07d92552bf223c9320d06065927295f183",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_6.png": "f1d8c583dc504e16588f54637635b85b41d0d511c27ce42af777ca51925a05e1",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_7.png": "afd6bec10604815964c6b5116777ce817a33afdf1ae2b2b9cb772693623bc35a",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_8.png": "15c6dd24d30a9009e167b8bd1ff0fb5334529e68179bc1a3ca5787dac0e72035",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_9.png": "cd521c36555ca7490df18b18d9c63fdb33d014ff405e865633c617f0a3092d8d",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_0.png": "b799cd20012a45628ee4c2c1a1373bc30c09bdbfbceac9ae0e1ebed1e7a5995e",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_1.png": "8760526e4751c50e04ac1ac2573ed39ad5b2c53f8905bb519c62be6d860f7b7a",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_2.png": "7fe000e44b8ddfd418f8b8579f9cb5ba1c87099c53fd50f521e701316799d1c7",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_3.png": "f85f6f478150c37cf8f9c3ae1eb029e9492287a52c1765a81cca51d0e7d49606",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_4.png": "dfa888c450f1b963d9d17ec33dd57f8eb685b1584e31511d801652dd4e53a7fe",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_5.png": "7adedb21664547504fa4eba995b821799bffb1626c664d6721364659f83b3277",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_6.png": "b7fd5476540dc9e194f4fcd9eb60e14629e93675e82140733fdaae545e42457f",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_7.png": "96893120593042089f6ad2a2e97c5739ee5f53f6a5d65a7e92dee4029667febc",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_8.png": "5834598c952b7258eaca3aba78f21a54fb191fc3e5cc92f7212edf3700c681d1",
                "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_9.png": "cfc4e6fdc39e8101c77ec81dd524665e3909772d77d8e572c4a65a1bf58dbaf0",
                "data/nfl2k5_glyph_fixes_2026_b81u/SF_25A0_names.png": "3381f6c3bd0ac0c90bf0d88eeeedc6d52f176640b683c60c4881fa66cac2d867",
                "data/nfl2k5_glyph_fixes_2026_b81u/SF_25H0_names.png": "4b3468ca6509a142d0ddd8a009746c0c255fa6abd4eac9b492ec26941a877f8e",
                "data/nfl2k5_glyph_fixes_2026_b81u/TB_27A0_names.png": "0b711b205cff5be9cb953d4fedeaf0f360261d47de302516c4368467acc968e2",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_0.png": "6aa01acc5a56e677cdbcdc72da1b28ea516c97e1a9ced5d245702016edf8ebb7",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_1.png": "64fd06af6bb93bc40b7df2bb5fd1054b9944e7c0ae25be42f1eadab0d8ad94d1",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_2.png": "94af7fef0df5af8927e649ff0cad3cdeb9eed269fe668c1d32f9203cad2f6bc2",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_3.png": "c8c0247de22449de33370d03979984b72bf14633ce771b6824d29dd4c8476135",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_4.png": "6940c97d59e6afbc359cb3b5160450884d9f5b473ccf522a76b2ef9dbd80bcad",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_5.png": "1714febcf1e12de93c7deb92f2c1314077d41e46a12a0325261b6b45033317ad",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_6.png": "3c24484eaee1593bd3816fb7b3b6b92d84ac5a06c12bd705d7881dd934f41c1b",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_7.png": "05f6edd7aa8ac85aa00a958f4103eac28cfe7e04871cd7c9ffbe07e11eabde83",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_8.png": "82a45cb22b7d7da34afeacc1497ee048ce170325b878ceb3f89d9e18a7e24c5a",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_9.png": "7ada4d852ee5b84106294425387973457f13cc02311802e0a2a05478798353d3",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_0.png": "a2d641093d145247f216de24083b7d1438dc871ed27dd577e9181c042c043914",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_1.png": "83a530465269c88986635f3e7ee0713332148ad16094628d299b952f9f70f9b4",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_2.png": "e1aad4fad0034f4e42c14d16add8f09b5626bf9a47b49b489456ee5ef45cc4dd",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_3.png": "8742d99fb28cdb9a73be8c26a46175d95572c5ef08a2ff75874f94cc8036422e",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_4.png": "1d1fa9e4d5bc779add22fdb6730a570787ba54ce29e8a9efe025920a891aea63",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_5.png": "ab86fb70d41064d0c01a74a491b4116def644e5d65bbef6593ab0dbde424afde",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_6.png": "c13bf9cddb161ab75bdbfa1375969d55b8ea0acc370b34db63c40eaa4da01ed4",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_7.png": "34fc69d02c88c01d0d63d01821885e4e8ce5387e44378169ff72166c596dc87f",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_8.png": "5c1385b458f26e11bc5d04bf9884ca1936f74fbe42144c0a0f7a03c4fdeb93ec",
                "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_9.png": "c75073a37930a06be156832835ba4c8bf6821a5cb4342f3514b288d40c316add",
                "data/nfl2k5_glyph_fixes_2026_b81u/WAS_29A0_names.png": "fe37715925ed8facc6605323a2349b4d8fc44a125f07bad5637f864e695c3846",
                "data/nfl2k5_glyph_fixes_2026_b81u/WAS_29H0_names.png": "30b8c99b2ddedb85d80472bd4bb3a35effaf7fe0b9d7de5c6a1c4a0264ae016d",
                "data/nfl2k5_kit_fixes_2026_b81.json": "d2a9e3239050947bc69a4ade58491b3578e3859d841831749dfd163ef24d2da7",
                "data/nfl2k5_kit_fixes_2026_b81u.json": "00ae98ee0de67671e95fe3a18f3f693afc897784c71e450e2b0ce983609aff58",
                "data/nfl2k5_sideline_2026_b81u.json": "e0f7e75031f6d6aac9aee5c066d59617b8e3001b3321b5986b408481eee3571d",
                "data/nfl2k5_relief_2026_b81u.json": "1c02b28b166e5792c6ffd74b7c14ba79a045f9fa4569d222a1310448b80eb81f",
                "data/nfl2k5_relief_2026_b81u/difference_jersey.png": "f4d24e2c69457b2b08c9ffb9fd9e3c023bea9d41e342842907b8286323f28387",
                "data/nfl2k5_relief_2026_b81u/difference_sleeve.png": "31bb10e5979ee53b022816f1311b4d53d949c606d888186ac85103104b1a7983",
                "data/nfl2k5_relief_2026_b81u/jersey_0b8d56aabd0f8354.png": "f446e07f1392406683bba1a1f3534580d9b3a1d55001695bd8f09a0093bcf03a",
                "data/nfl2k5_relief_2026_b81u/jersey_0ba7a3e6d1c29068.png": "fd95bef1d517f2ba2050407639c5f27c37cac2293f55044a43ee2af9d6a3355f",
                "data/nfl2k5_relief_2026_b81u/jersey_0dda0041b9df8486.png": "76cb097dd2d6ed9e528630c92f96949feb0d7881ce4b8db5ed09bd7f86f93db3",
                "data/nfl2k5_relief_2026_b81u/jersey_16826bc7e52e00a4.png": "4ca77721612f2103e2ddf4183f5b63c16a1e80c2168c8a8357605c7e60580d22",
                "data/nfl2k5_relief_2026_b81u/jersey_18516cd4b1a96ca6.png": "2089b8550fa77fe11a7e44c5969924e99a368052a13f371eebb73578f74460dd",
                "data/nfl2k5_relief_2026_b81u/jersey_19b9ed41c01633f8.png": "fefb8748276e57e2dcf56197a26dad1d7888bd650d0e8e716e2818c0bfd8a3ff",
                "data/nfl2k5_relief_2026_b81u/jersey_1ef55d30f6acf6d9.png": "74acaaf643fadf7702f967c636cb10824b8e193fb1fbd3a0fd29a02e2956ada4",
                "data/nfl2k5_relief_2026_b81u/jersey_2bdb3c7877f35ca4.png": "e7ed5afb0a24e984165079f43b4aebeeaa2028c75b8869457a1c07ab11eb9c7b",
                "data/nfl2k5_relief_2026_b81u/jersey_2cf31cd760243619.png": "de99bae4696466b925dc80ae32f83acf2f1d09915c6c38adbf4d8c7a10249b5a",
                "data/nfl2k5_relief_2026_b81u/jersey_34ddadc25741aa77.png": "51c454f313aba86be26722c1b8ec521489c17591e75c9588abc3924e60bfd6a9",
                "data/nfl2k5_relief_2026_b81u/jersey_3e713ba1b55e838d.png": "6e6cbdc2dbc0374c877b473de87d13a8f5b0cba2eca6dddc2f6ce0b3cd34474a",
                "data/nfl2k5_relief_2026_b81u/jersey_3f688c5cb497a7c1.png": "49bcd117e62ce20fec9a4e91f9dccbfa1ddf92158a4a6d9ac2bd1f45c3cbf42c",
                "data/nfl2k5_relief_2026_b81u/jersey_4726bbd20e019079.png": "8520f633dbc33e55e42ad1177eee8f6ac13f00c74ecf3dbe32f93126e01e0182",
                "data/nfl2k5_relief_2026_b81u/jersey_4e3f98ad6752ed93.png": "7b6ec108b66081d0f4e3221dca40093a86dce120597b353b2389de8144a69869",
                "data/nfl2k5_relief_2026_b81u/jersey_5082c749b41055eb.png": "77874c83d059678ccad5c5aedd3c6b668c3ddcce76b3e411d72d8621ff62cced",
                "data/nfl2k5_relief_2026_b81u/jersey_56b26f56d393a711.png": "b53c136190494d85ddacbb38287bbc6521a08b0bfd15ec7326f1024b1fa3e0b2",
                "data/nfl2k5_relief_2026_b81u/jersey_594c65f4a3b7cce3.png": "1c4b7fb485948fe067f00543627e04cb906c5b084fb96a071a5dcfc787282aca",
                "data/nfl2k5_relief_2026_b81u/jersey_5b38ed2ffbee73b2.png": "1c575bd7faa68f8605346fd908dc42f311e7a7452181c1ef0e0188aebcb39072",
                "data/nfl2k5_relief_2026_b81u/jersey_5e48e191aea80550.png": "b4737607b7e543e476fa79c1113463a83af2e8f016030ab980f4ee35ee71409d",
                "data/nfl2k5_relief_2026_b81u/jersey_6a4aee5601cff50c.png": "adadefd3126c107458e3c9859e03eeb7791ee3cfee64fa6ed324bcfa9d69569b",
                "data/nfl2k5_relief_2026_b81u/jersey_6d0cdd7cec29664f.png": "e6c6659617d28f0b0fd8c93c29eabbcbace996b3752cbdab3b634250e59a473f",
                "data/nfl2k5_relief_2026_b81u/jersey_71200c5c85c8dac5.png": "086be913a2687d685d28233c93a6a834a801f2a9a90c8e2c11d12264df331098",
                "data/nfl2k5_relief_2026_b81u/jersey_7b41ddd869297400.png": "a760fec25172752548bce8e802b3b47d51f198fbb0ff9a697abc94fbd7464ac3",
                "data/nfl2k5_relief_2026_b81u/jersey_7dac4c8f52308717.png": "9f7ff021d258c1f5c226c2e30f68060d19f2d6f610b8366741283426ded3c50c",
                "data/nfl2k5_relief_2026_b81u/jersey_858f6896600d2f0b.png": "4a1d3c876358f1b311238bcf55f46c9620816f37ebfa4d20364bbdc9734b05e5",
                "data/nfl2k5_relief_2026_b81u/jersey_88cc1952947faaa7.png": "1c0adb06c2169f20583532bab12681aab431b77dd0581830345be67fd7e87414",
                "data/nfl2k5_relief_2026_b81u/jersey_8b222bbd9dc9783d.png": "e53a9bcf4a3acf363bfeeffe4c1345aaa5b521da31e81f55f548cd071ce52c27",
                "data/nfl2k5_relief_2026_b81u/jersey_8c564671b7b541b8.png": "7c1dd45aa94b4fde006a06d9b082242cc10aaa28b3af522e694dd1248184ae61",
                "data/nfl2k5_relief_2026_b81u/jersey_8d553998cf5f8e57.png": "f299fda2657be8def15a0eeab84b45d18c369754e771293840d7f53327ba294e",
                "data/nfl2k5_relief_2026_b81u/jersey_92d27871d7a6867f.png": "ec83d1bd95dcdd1fe22d85de030d7e9283b0b15fbc076672473ef3be2e7e7513",
                "data/nfl2k5_relief_2026_b81u/jersey_9dcaf7ebd3674e85.png": "95318cf2429790141183eb45e63a6147b1cbf5347a1e2a312bb4571bd0f9c203",
                "data/nfl2k5_relief_2026_b81u/jersey_a332940513b9691a.png": "be4766802bff60b2bbae7735a54d5c4fa3348707d29a9c6d2942b99e0a84e702",
                "data/nfl2k5_relief_2026_b81u/jersey_af59448ec91c9f16.png": "35dc1a939225bdb5690c12eb986e5f894eac481b6229b43c1b43ca20750c4768",
                "data/nfl2k5_relief_2026_b81u/jersey_b02670b9359e56e2.png": "7995ac3e08c65ee8089786c69268f690517d42902693637e3a13fcd8944da52d",
                "data/nfl2k5_relief_2026_b81u/jersey_b154879c850ece81.png": "8bccbbf0af99e9f51c1064ba5b3df256798f672adb8244250d51e3b5448ba49f",
                "data/nfl2k5_relief_2026_b81u/jersey_b3b835b3b6b37e88.png": "95563673e21586f0df5066dbbaea2fe4a0b78b1ba5035593a28153dede69ffe5",
                "data/nfl2k5_relief_2026_b81u/jersey_b9a0b54d2b8eedfb.png": "70a08bffab19669f7be88030aa2cfb6085c0d6c1d96b11090b3f2730e912505e",
                "data/nfl2k5_relief_2026_b81u/jersey_bf95f005f2aae3fa.png": "ec93099d2ac9918237b7b31cd500586dea6baabaa1c440746aac6a4d5bb73d78",
                "data/nfl2k5_relief_2026_b81u/jersey_c080279fb66c2095.png": "878af510dc3fa3637c9d01a30a2f3ccc3a7227bbaaee34e8bc0ce88076efa32c",
                "data/nfl2k5_relief_2026_b81u/jersey_c08af40747c8c390.png": "98d4a4c199d77011fd69dc2f09b51332209bd456534a4404db5ab6065dc058d4",
                "data/nfl2k5_relief_2026_b81u/jersey_c14a4086aaecddc0.png": "47ded3ee3b31d059f60a166d0e3b1df1cd24e6759bd58027eb35eed914c19c32",
                "data/nfl2k5_relief_2026_b81u/jersey_c5b48a2b739f255e.png": "9961edbfe85cafe81ada97eb1de6cd193f790687dcdcf2a91b40e8126eaa6f28",
                "data/nfl2k5_relief_2026_b81u/jersey_c7b03b0cb0be2e02.png": "6e7039395a291f390bc8635e28eaebd2f5bbcab7ebaaf238dd635557109abec3",
                "data/nfl2k5_relief_2026_b81u/jersey_ca8aaaffe1438cc0.png": "07045c04d428cf956665559e76beb9c93de5bdecc2fbcc51c30718f893d4c88c",
                "data/nfl2k5_relief_2026_b81u/jersey_cda2033cea659c2d.png": "5ddf74cf733b2a3dc6c171094997797ff5e0763c6f0614aa18dbba4f26b0e3ee",
                "data/nfl2k5_relief_2026_b81u/jersey_d6bd4fcd200880b9.png": "9aea6a2fd005871d7a3ccbd7bca1f8a434e6576f8482ec7fb35635a72c91c8bf",
                "data/nfl2k5_relief_2026_b81u/jersey_d7892f3ec43f37ae.png": "5c7bbe83e05c839b08acf114ef17d8aa1458e53da907973adda8ecbabebd3258",
                "data/nfl2k5_relief_2026_b81u/jersey_da9e396ab9e4aab2.png": "9b66f4fdb0e72ba66c9ee6d8fa2a744fd8d1b6d0bed85b7409e48ac5ced7e2ad",
                "data/nfl2k5_relief_2026_b81u/jersey_dabc0ecf69e73826.png": "902046f7975b9bebcaff78ba0b77059c91b36cec27c41f7a0430a674689fa1ed",
                "data/nfl2k5_relief_2026_b81u/jersey_df00cf5771c47901.png": "33f3d263e9305eadcc18cabc567e0e7fc7d66fb5dcbfa2bdb87267ebe5ef13d2",
                "data/nfl2k5_relief_2026_b81u/jersey_ee4c9c816a41df4e.png": "8db3b1fd5d457138d5110d8f57d1ff24321a1c11a6783e70762c44a850774b32",
                "data/nfl2k5_relief_2026_b81u/pants_1411994e5bb854ab.png": "4edc24bad262bcc187f52aff21b6e293734396ce7532652e462977857bb3d286",
                "data/nfl2k5_relief_2026_b81u/pants_1555626dd3db073a.png": "14f903d96d3536f5fa261972f771ec1160d79cf01d4e3f1c61a58b41c43519ac",
                "data/nfl2k5_relief_2026_b81u/pants_178fc03d1e379755.png": "d6cf2577a89ffede5c0ef93bcd569c18987bcbf26db0bd2ccc0a9577694e7db4",
                "data/nfl2k5_relief_2026_b81u/pants_1ef2c1a114131279.png": "898f5a24c0ca1bb58741c5163bcdf1769ae6a79736a957e056313dd7919cc4b6",
                "data/nfl2k5_relief_2026_b81u/pants_2dcb91c3595d2845.png": "e26ba83403bdbd76cdc929bfa4d04005b6a391ab921ecaa563824d0ef5085128",
                "data/nfl2k5_relief_2026_b81u/pants_30e2233a0551b7c9.png": "8f140260a106ca8e8f4b15178610f7b631e9283d773581d060b68e77164df0e1",
                "data/nfl2k5_relief_2026_b81u/pants_322f9f8e9370e3fe.png": "361b2876826eeb2c7d28aefa9ec1acd38dd9908cf0efa048847c2b3a409efe00",
                "data/nfl2k5_relief_2026_b81u/pants_3cdf334575f2f3e4.png": "9f43da6d77dd86674b4d2691636f995a58aa8592b35e2a491d78583e18e6d5d0",
                "data/nfl2k5_relief_2026_b81u/pants_4b7536c685a24068.png": "bb074af332d5097b9c0161a908ccc3246cd4c3f38544f37b66ebbc6dea35f787",
                "data/nfl2k5_relief_2026_b81u/pants_4ba635e1366c75e3.png": "02471ff26e88ec3b6b53fd231808a5cf32a1c7a146852243548eac5666b8b104",
                "data/nfl2k5_relief_2026_b81u/pants_4cd526126a2c14be.png": "ac76ba8a7a68f677a92fd4e279a804faef897116a59b90eee10bc2b36f75c21d",
                "data/nfl2k5_relief_2026_b81u/pants_6000ee94ca2bbeea.png": "b410cfb8e520db1b9ff931e304592b1f549c9e120f3378b3ca88007199058c67",
                "data/nfl2k5_relief_2026_b81u/pants_6de22667d7875b69.png": "14d9ad6e3562569a9e4301b61aaf963a969aaf54b17385cde1f42a3093f13f94",
                "data/nfl2k5_relief_2026_b81u/pants_75847d3c3f0471b6.png": "a439456941fc4fa9e6149561d91da2bd4ebfafc04865c8e57ae188c0cdd8679e",
                "data/nfl2k5_relief_2026_b81u/pants_7d969eeb03d6ff88.png": "ad61cf9b090dfcf55a38a3ea3183e1273d297ccba94292111c5c13dd5b9bf03a",
                "data/nfl2k5_relief_2026_b81u/pants_8daa16090c56086a.png": "a0632bcc9d71a5dab06955ac87f2f84e98c2842b304648eeb33b77d7f794490c",
                "data/nfl2k5_relief_2026_b81u/pants_8e504d76ee1e5bc8.png": "57c8e518fb5a1e275771000920b41d45ff76ed3ba979818263afb2f5e7a0e5fe",
                "data/nfl2k5_relief_2026_b81u/pants_9ab60e414e773e37.png": "1e39171df921f20abd69b92bd7ad6b73aa0eb1eff9456dc2d466381df8d7b8b5",
                "data/nfl2k5_relief_2026_b81u/pants_b2e21f26231984e8.png": "63cf6bfa7295966cb032e24cf2570bcaf7d32df8236e331705dc810e87ccb76d",
                "data/nfl2k5_relief_2026_b81u/pants_b5aeecfdf31c47aa.png": "0eca9baa66d6126f8afbad78ea414d5f9bdc060201a0f0b547118d06e5c6acaf",
                "data/nfl2k5_relief_2026_b81u/pants_c3d724c12f92c711.png": "bb5070622c73a161eb03f6e61e3eb55708c73589c5b945b5c93f613963f5612c",
                "data/nfl2k5_relief_2026_b81u/pants_c9af6728914a8540.png": "108568b5e45ae068b78ffd78f6fa2efbfd3177d2cf16178a5a943fd804cbad91",
                "data/nfl2k5_relief_2026_b81u/pants_cf6f939940d9ea82.png": "42577622dc0a9ac719feef112d87e8f570112fe121a09dc46dac6ae72b3ed0aa",
                "data/nfl2k5_relief_2026_b81u/pants_d0ac9f3e4c4460d1.png": "fbe19ae66ad2200871bd3542ba5a486d39051690f85da28993ff300243c43061",
                "data/nfl2k5_relief_2026_b81u/pants_d5af3eb466a3449c.png": "86f3f7f88c38cd5f81661125b7df988a9bc77ed8c16912bdcd40e91d584fa3f7",
                "data/nfl2k5_relief_2026_b81u/pants_e53d20841b96af46.png": "ca314ad7679a9facd251c47dc16d249fafb1475820f80d96318987ac75aa8012",
                "data/nfl2k5_relief_2026_b81u/pants_e5ee9c2b46eb8b5f.png": "b87a79f444aa8f72682f5c064d15f9ef498feb7faf546c4a09ed128d89e7adf4",
                "data/nfl2k5_relief_2026_b81u/pants_e99b20458c7d11c1.png": "58e145d937021a174139fca407be147be0321786529abd0f617d296e945de6db",
                "data/nfl2k5_relief_2026_b81u/pants_edbd8e96194309ff.png": "1cac0f863bc703b46553157ee05a76d94d03da0cada27f345bb80a5c170f801d",
                "data/nfl2k5_relief_2026_b81u/pants_ee4e23ee718e55b2.png": "82be4befd5611d799c2910f4c883149ab849ee7f2cbfe9c53d056ad46170cbaf",
                "data/nfl2k5_relief_2026_b81u/pants_f13e4152edb77a81.png": "01ec9cbfe6a44063739ed5195ad20d266f6c749e6f2a68c182a0fcefebd6b9e2",
                "data/nfl2k5_relief_2026_b81u/pants_f7c5c027a600889c.png": "0c03f1c01e24c185b151e8640d25ac7e6dd0b22233e006e81ef2f4b34fce9972",
                "data/nfl2k5_relief_2026_b81u/pants_fc27aaf9d3d32732.png": "d88f83bc34e39bf68fd7c1cee098a47b1da28f29bbe6a71e69cea0cc1131f6b5",
                "data/nfl2k5_relief_2026_b81u/pants_fd2661399a5a3975.png": "3da5c7fe008508fdf14075acf716eb001acf0669be3dd622659d289dd8eeba76",
                "data/nfl2k5_relief_2026_b81u/sleeve_0374b17fa6b479b5.png": "ce0a86ddd2e2f385996001b90b9d8ec8c2083dd81db7eeb12c43df9d503d7794",
                "data/nfl2k5_relief_2026_b81u/sleeve_06b001fe812417ec.png": "4982979d5061a6dd9665ba5f446a276a1cc4972f955a09f3edea6373f776a30b",
                "data/nfl2k5_relief_2026_b81u/sleeve_0e6d36cef11d7159.png": "b506e5ab7bd9245f1c55e2b694d731b0799aa31ff68a998a29af984c8b103220",
                "data/nfl2k5_relief_2026_b81u/sleeve_15588b6385bc81ae.png": "71b9833c7578039d2eea3ad469975424d49e486a5f1085880842dc8a137474dd",
                "data/nfl2k5_relief_2026_b81u/sleeve_1df3946b035dda95.png": "e2d8675428a81af6a08ca855780eac7c762dcb310984d7f2b79353db608eb610",
                "data/nfl2k5_relief_2026_b81u/sleeve_200d8e8367a0146f.png": "e53ec4546ec9ccaa8cb6c41bcd65fdedb756d8788b4b3d2bf80b25ab3dbfd194",
                "data/nfl2k5_relief_2026_b81u/sleeve_22c90837bcadc014.png": "ead529284e3e8d201df63ee9a90350da09ca9c874cf7cdc12eb0491f733b4a58",
                "data/nfl2k5_relief_2026_b81u/sleeve_29b7fd4cf3620e37.png": "73a6ba72452973d72c30fec38791d2df7e0b1a059262d8c295eb09d586210fb3",
                "data/nfl2k5_relief_2026_b81u/sleeve_2aec78fbfeb2c42c.png": "12ba8aefb7c79278ad632e70fc74f73965bf8e1e73bf14fdd005d2a55e41bae2",
                "data/nfl2k5_relief_2026_b81u/sleeve_2c78421966796bf3.png": "1d741e9397b7055444ec629f1b173dbfc9915684449a85917c8e83446dec4b17",
                "data/nfl2k5_relief_2026_b81u/sleeve_2e2bdfcd2b9fa4e0.png": "a0544b7f86f1136312384b3ca247d4221b3e46a390d5067bc2a3734ab5aee86b",
                "data/nfl2k5_relief_2026_b81u/sleeve_328542b5fa0732e4.png": "014ad1d8d1f461edbfbaef8cae1eeb9f230b9b864976c5d2d581b4254773cb43",
                "data/nfl2k5_relief_2026_b81u/sleeve_365f9e8b34144293.png": "5747dad6a339d46b4f2e5e3d7cb4e8f751ef87a53c58cd27f64dc7d8873b5500",
                "data/nfl2k5_relief_2026_b81u/sleeve_429a6a56bf7d3df0.png": "9bbef24ef8fec5d1e0ccebc4581e9e0780dfaf6d50d2212644779270adfbd0fe",
                "data/nfl2k5_relief_2026_b81u/sleeve_4bfa3798950163ae.png": "c1e02bfe5b6c03038f4bc1e7c2f3f7da659bd1c5cbfcdf4b3bc0b2b607b1f06c",
                "data/nfl2k5_relief_2026_b81u/sleeve_53384b6d9a5b69ab.png": "56bbbfd1042409c843751f3844b7f717578133f3949c4d582860b5232b44e151",
                "data/nfl2k5_relief_2026_b81u/sleeve_5382dc400af82759.png": "b85429cdb63a0fd9298f1bca77f3d619d53e39565d9b4ff3ed366d93548a42f2",
                "data/nfl2k5_relief_2026_b81u/sleeve_62d4b9fa3ccf148d.png": "de3d0a63f2c5ec032db6d241e01bcd0209a5e0821c29e7c530749c5959000d3a",
                "data/nfl2k5_relief_2026_b81u/sleeve_6517468adcd14d22.png": "3414e36a8e53dda7e715212568fb63469c55d3e9b9faf3f3c1c21bf1acfa746b",
                "data/nfl2k5_relief_2026_b81u/sleeve_6e7effa6c8b39225.png": "ceff763ce695f90b3cd11944be4ce533a0f28e438195099be952fb70ccb7ebcd",
                "data/nfl2k5_relief_2026_b81u/sleeve_74c7c58def38dff9.png": "7fe1c2efba015bef4d387646d54557de7f0d561492b9b34f7b0dfc7fc59bb4e3",
                "data/nfl2k5_relief_2026_b81u/sleeve_74d9657986425b1c.png": "f6d9bc1a2b98da2fca1872b40281c2f8426d01188d243054df77b0131f048c21",
                "data/nfl2k5_relief_2026_b81u/sleeve_7b6b08c8e6e3c055.png": "b27da50b47561df98044a332304bf263b58afd94b86da0765d785a5ef28a087b",
                "data/nfl2k5_relief_2026_b81u/sleeve_7f1b32680917c24d.png": "56854a284495a4a3143baf3efddd794cf9d5f05a5262fcdeabf1dd9d8b20ae4e",
                "data/nfl2k5_relief_2026_b81u/sleeve_7f83136b57c7abe7.png": "cbfcaca4823478ea8656a977d892e5034911b73152e53888e88147303c6993f4",
                "data/nfl2k5_relief_2026_b81u/sleeve_80e4c41a1801acc8.png": "3c1229f4727f1d442f24ce45a0f2cb87f70030e37183a171affb8332f1aa2c72",
                "data/nfl2k5_relief_2026_b81u/sleeve_822277a56abc893d.png": "63867c1c3f9cec3dff0a077a18ddc49a8d2906c321e08b5e79ca2f2651f358dd",
                "data/nfl2k5_relief_2026_b81u/sleeve_8aa068792cbdc938.png": "bed3acfc165e1177fd008986f7d3354c03e034ab6810bbf9e6432fc9499f8b22",
                "data/nfl2k5_relief_2026_b81u/sleeve_8b7e97f46cb08dea.png": "2750f75feb6697f5a5fdf6f0cb1204d13b9cc3710d8d1c6782d3a1dc775c9377",
                "data/nfl2k5_relief_2026_b81u/sleeve_98a9dede00e9ed4c.png": "50979e8f30eb36228eb8dc2405723372a8dd319cd957d2b73d7f47ebbcdbd0d4",
                "data/nfl2k5_relief_2026_b81u/sleeve_9bd420e7c6d65afe.png": "9e85a454d43242c24589f63530c9964328b9d16a6ca0f9f5ed92a374a431e2ff",
                "data/nfl2k5_relief_2026_b81u/sleeve_9e9c776715b753fc.png": "82250273f2fe30b1a37d744cc904b7a1cef7e9dbbe33643568076243aae4e038",
                "data/nfl2k5_relief_2026_b81u/sleeve_9f592450f5eb6bce.png": "40238067245141fb1573c546704d6f64669f2e87cb85ff039fce8494e1f66cb6",
                "data/nfl2k5_relief_2026_b81u/sleeve_b120292b43434f44.png": "13bece19827a67fd9af08292bd8b08ad71d0222363523ab91449788de55f2e57",
                "data/nfl2k5_relief_2026_b81u/sleeve_b2c8073364d2aecc.png": "88ce801ee83b4e2c70ae55b8c090903250a7b241c15f275aca7f96605b3fb2ca",
                "data/nfl2k5_relief_2026_b81u/sleeve_b6ec2037734e17b9.png": "2f9986c9b7ad3e555665872b513b963d84bbf06197ac984f585c67883b0a6486",
                "data/nfl2k5_relief_2026_b81u/sleeve_b6ed000ce8e2ff15.png": "6d2fd67c617a58c03c33662f889fe897fae1ca7d47b31f4c422cb94f0aa5b704",
                "data/nfl2k5_relief_2026_b81u/sleeve_ba2fee4a8e704c12.png": "199eef4bd0742da40a6b327f702f1f79742983cdc9bda63ace359f028ea7dd65",
                "data/nfl2k5_relief_2026_b81u/sleeve_c1b6f676977ae3ac.png": "8d2d89ba13f9f81361476028b0c9cfd4bc93af86a1358cb1bb881728c1678ed5",
                "data/nfl2k5_relief_2026_b81u/sleeve_d490ad9edd64e09a.png": "22785bbe474caa6d02f3625234fa99f287619872a1fdb11e76a6c38269ddab35",
                "data/nfl2k5_relief_2026_b81u/sleeve_d9b6713e78834c46.png": "5328adc70700200e01aec715ca20e590fd366a5b26f14257891a8e6bc6f453a4",
                "data/nfl2k5_relief_2026_b81u/sleeve_dbeb4d4c33395d88.png": "3f0f3d35518ce2c38d94853ae6d684d0f815e4867c8d26c4af92460e052859e2",
                "data/nfl2k5_relief_2026_b81u/sleeve_fe7ac4493adbb86b.png": "2610141f77841fd82db42b850072f47ce4df7c8790ad3656be88c0b07f34a92e",
                "data/nfl2k5_relief_2026_e.json": "d5e453bb2b8f089250d480b6b9344c97ddda9d6cf191e27f217ec3be2f4be41a",
                "data/nfl2k5_relief_2026_e/difference_jersey.png": "96bb4859bce6aee92deadc3253db251214f31820b1e976eae9827631c96bddd8",
                "data/nfl2k5_relief_2026_e/difference_sleeve.png": "a8c024f693db2b0ec86ff37a7bda758e8e1e1967bda99a0808fe149fd99ab8f4",
                "data/nfl2k5_relief_2026_e/jersey_050652490f0b4da4.png": "d5258e5d5e0aa7a9293b87b1324fec65a326f526eee5a8b142199cfad4d0bf90",
                "data/nfl2k5_relief_2026_e/jersey_06adb9078d591cab.png": "dab9ae7f98084ddb511860117fc4c53e47a0c6da97d20912148b4b38662c0f42",
                "data/nfl2k5_relief_2026_e/jersey_074fee13613a1241.png": "96a0ce0e9a0390d0b1baffcd7b43c89c05d6047e7076864c47ab55e8c259ec8e",
                "data/nfl2k5_relief_2026_e/jersey_07881de6dec4d116.png": "823dbf4aec94f58a5fc2e152068fd47236c373d4cfe636b93d8a51a064cfd2e1",
                "data/nfl2k5_relief_2026_e/jersey_1315d78bca52de69.png": "bc4e55e2df1b1e7517a4813be67279ec75a53b969a374c5975ec65ad6ddd0eff",
                "data/nfl2k5_relief_2026_e/jersey_16344b582d1abef1.png": "58b61d8e7b1a288ebd91ed2cbc7d388c71886c06c0d2fd2407f8bc745596a0d4",
                "data/nfl2k5_relief_2026_e/jersey_181f0a1cf5b6b04c.png": "8ed9c1044801c3855c79b50dcb73a5689e8cba11e03aff5926ad25f058eff887",
                "data/nfl2k5_relief_2026_e/jersey_18320441bf711371.png": "83027d75f8eb1ce5cedaa1cd7252b589b685a729a9d685571de18f1fc1c715e5",
                "data/nfl2k5_relief_2026_e/jersey_1a60c9c4e4e3aefb.png": "31bb36e968a16a7191f4183a49bd58063d1f55650be80086244be6945337893e",
                "data/nfl2k5_relief_2026_e/jersey_28711357a1bc8884.png": "335c1b26ff04682fffbfba860768d5473af388242c16242db6d28efbd523ad8f",
                "data/nfl2k5_relief_2026_e/jersey_2a082a9dbc13b052.png": "264c2f21aae0ff713e6b924ab6aac6ce8186cf5d9c69d5e47b9884cbdeadb86f",
                "data/nfl2k5_relief_2026_e/jersey_2b89de67a345c987.png": "6b650c5298ad7967a72090db08752c6b7c00244b1172d9c52630fe3dd43b377a",
                "data/nfl2k5_relief_2026_e/jersey_30ba50a3e7c86310.png": "b69ded180c266ace1331ef9e06f393e443d07af874500702b8bea1489338c747",
                "data/nfl2k5_relief_2026_e/jersey_32447fafffa85286.png": "2fed27a6af9747b162d6baa1bfeccf01e1e6adb0d6a6c27985e7023dc92b429b",
                "data/nfl2k5_relief_2026_e/jersey_3430831a16d670b5.png": "92678fd51085a9efcbab11873dd4feed7966fdaaf031a5882c565afa89ae68f6",
                "data/nfl2k5_relief_2026_e/jersey_3570b6edc52a70aa.png": "7f659e85f30ca30946e6f0fba1f2c65f9dbc7384d281e9d701d3e4a8020d9e0f",
                "data/nfl2k5_relief_2026_e/jersey_36209d279a8b0179.png": "dccbfc19c9c737ac99dac9614366395024edb24a86947354fe76f07bf3ad1916",
                "data/nfl2k5_relief_2026_e/jersey_3ddb22ac8c076913.png": "78bd7b312f188b9990eda938361ca56ee48b987ed3bab34c8a051132100a4278",
                "data/nfl2k5_relief_2026_e/jersey_3e1974d99d35244b.png": "c5f0aaac0e00e75fd50a6911f8ebe691e5a10c24c588fd7baf2453b65291df1b",
                "data/nfl2k5_relief_2026_e/jersey_44ac8c45efe11886.png": "e78324cc4d39d98a3923c5e04dc2a25ed781ded983b7d28d77431dfd5b9c51ea",
                "data/nfl2k5_relief_2026_e/jersey_45d14ecd3439537e.png": "47bf248802412bcf2f93d28570ac5d597851c1bf09218c71d39ffeb63ee819a4",
                "data/nfl2k5_relief_2026_e/jersey_484ae6c5d643595e.png": "99bed6b6ab03decef5a142c599ea4684e70a66a0dc543fb6cdfeb95aa7cab4ed",
                "data/nfl2k5_relief_2026_e/jersey_4a76978f37be4fdf.png": "119c44202824fc34b7791f47df8dbf78e1f4e8d9fccad10343e262fb85b86c26",
                "data/nfl2k5_relief_2026_e/jersey_505f8227337b56f9.png": "11469c83085bca88c0b7d3e066f9bfca6fd529c15d4136e4125a1f3de98b96c3",
                "data/nfl2k5_relief_2026_e/jersey_5f3c01e7e3b1b2b3.png": "01980ef7269a20a53df0517fe19597df6d281184eb9401bb3cc07c992695533a",
                "data/nfl2k5_relief_2026_e/jersey_60c0650d55e929c5.png": "2bb6dac71235f66904675a09abac207917e273a6c1f9fae04fec71a35753184c",
                "data/nfl2k5_relief_2026_e/jersey_809d22216dfce963.png": "abb4cddb902d458fbf603186ee8296333fe814854e44dec70c072186535d32d6",
                "data/nfl2k5_relief_2026_e/jersey_82d094a95cec2adf.png": "e5b462ac1e38961ae38811982a966584e7c4efca8187e11cf0aeecaa5f4facc6",
                "data/nfl2k5_relief_2026_e/jersey_909c4410880805d0.png": "1beac74fc138e8f314fb2f9a4c21042a3bfa942e42e239a100eabaa46acbe898",
                "data/nfl2k5_relief_2026_e/jersey_92b8410399514422.png": "f8f2aa1cf84a2b32de1f830ef7c9ffc3b7e6cbe011793e4b68e24b57a76795fd",
                "data/nfl2k5_relief_2026_e/jersey_95bf51f48e95351e.png": "f682b7efabcdc0c86d5f9a85f0a39b2ad4d9bcc24f3593d599cfbed025fbd5cc",
                "data/nfl2k5_relief_2026_e/jersey_96004107f2bf3b54.png": "5e84ffc20cf359e563948361ee9240cf79391b7ecbb17e892e36d776512fcc7c",
                "data/nfl2k5_relief_2026_e/jersey_97e38d16d39041a9.png": "0ac9f527595f2e1ed3f38911b57de3fe04719b2c1419f67934d7c96dfd48e5c7",
                "data/nfl2k5_relief_2026_e/jersey_9bf21a9bdd47195b.png": "06d785e14b4fc6089e498a40651c1cfc72c2bcecf99de9eee19a1711b8aa1664",
                "data/nfl2k5_relief_2026_e/jersey_9eb869385488db56.png": "89faec0fb3f4959c2350b9da517587c436c041270155ad3a2a36173ed3b224bb",
                "data/nfl2k5_relief_2026_e/jersey_9fd248052cd3f998.png": "095ea7178f907b2c66e53fb10d0e0d1f34b15d08b7649b2dabb609c348450a18",
                "data/nfl2k5_relief_2026_e/jersey_a52c8412c096e163.png": "2660688837c608fc644abc002479d11553697caa412368961a07c9f6bc00fd56",
                "data/nfl2k5_relief_2026_e/jersey_a56236a491eb603b.png": "371b0027568b8fa0f4dd4e4c74cfbb331d1348729c856fd16801d9b95e5b45aa",
                "data/nfl2k5_relief_2026_e/jersey_a609f6ad53c5e44b.png": "ee3ee962868dba4df9f1c045a5f89348f797bc28a376a3783f497408d5ac4f0b",
                "data/nfl2k5_relief_2026_e/jersey_bc9b48c55ab5bf15.png": "a01eb07e8b2b80b167f6b865f7a18a31e29caecfaf47e00c9015d2fd376ce33e",
                "data/nfl2k5_relief_2026_e/jersey_c3b2cbec1a8f47a7.png": "a736d38e48c19adbfb1f09211e8d3b8c94d44a2dc4a8167270a2f543e8e580c4",
                "data/nfl2k5_relief_2026_e/jersey_c3e700c1ad9249d0.png": "c93fe3f52069c63bced805bd5923cb16d8c29b3f3988f60b6dd4ab3fabe39c49",
                "data/nfl2k5_relief_2026_e/jersey_cf7136b386e495fd.png": "f7fbd817f13ee206b4abdc80d08e3cae2c54f6f64413884bce1480048521451f",
                "data/nfl2k5_relief_2026_e/jersey_d07dd8607856ce4f.png": "71e50e47ff802b22aa7614b963870761fa7a5c54e6923939435b008bed22b437",
                "data/nfl2k5_relief_2026_e/jersey_d4ddfa793a90cb84.png": "289e7fcdf0e7216e2103480573e10d0a0642c2915bf7fb665298039c952f7f83",
                "data/nfl2k5_relief_2026_e/jersey_d74c0316fd686fdf.png": "a5d9d495acdcf259859b665b945d87e5648a8765906f1b6b6ae717f6a5f48dab",
                "data/nfl2k5_relief_2026_e/jersey_d9d625d916bcbe31.png": "de666f51316b7d94b7ad1184831adce072f14b023284fd62dca4bc58a88ae5a5",
                "data/nfl2k5_relief_2026_e/jersey_da4e1733eef94d87.png": "fb6630efcdc64d7aaebe0f32efd19fd06cd06cb7a90be302394766570267d98a",
                "data/nfl2k5_relief_2026_e/jersey_dcb922fcc8e8f324.png": "7e9f94889ee2b969751e2b31dcfcb3ea871170357d209c5338dfcae5653db093",
                "data/nfl2k5_relief_2026_e/jersey_eb9b1f117209a109.png": "928c6c780297321432f5b780449d90dc3b1c06238b56d8695857914df0141ae0",
                "data/nfl2k5_relief_2026_e/jersey_ed3d27ea6a182c26.png": "ffd266b33c8a65b18882fc7df9065ae7939cc82b8ac7794043d9f9ebb41a9986",
                "data/nfl2k5_relief_2026_e/jersey_f8dde6579f9f4d9c.png": "36d4c934002ae1f5e49421cdadfd8f667dcb8a23fd9429d2678b22748239f365",
                "data/nfl2k5_relief_2026_e/jersey_fe1078a8bfeec3fe.png": "1cd32f2cf444d8a96c766d6a4bac110f3a528ef4d7eb28f712f493b882685879",
                "data/nfl2k5_relief_2026_e/pants_1411994e5bb854ab.png": "4edc24bad262bcc187f52aff21b6e293734396ce7532652e462977857bb3d286",
                "data/nfl2k5_relief_2026_e/pants_1555626dd3db073a.png": "14f903d96d3536f5fa261972f771ec1160d79cf01d4e3f1c61a58b41c43519ac",
                "data/nfl2k5_relief_2026_e/pants_178fc03d1e379755.png": "d6cf2577a89ffede5c0ef93bcd569c18987bcbf26db0bd2ccc0a9577694e7db4",
                "data/nfl2k5_relief_2026_e/pants_1ef2c1a114131279.png": "898f5a24c0ca1bb58741c5163bcdf1769ae6a79736a957e056313dd7919cc4b6",
                "data/nfl2k5_relief_2026_e/pants_2dcb91c3595d2845.png": "e26ba83403bdbd76cdc929bfa4d04005b6a391ab921ecaa563824d0ef5085128",
                "data/nfl2k5_relief_2026_e/pants_30e2233a0551b7c9.png": "8f140260a106ca8e8f4b15178610f7b631e9283d773581d060b68e77164df0e1",
                "data/nfl2k5_relief_2026_e/pants_322f9f8e9370e3fe.png": "361b2876826eeb2c7d28aefa9ec1acd38dd9908cf0efa048847c2b3a409efe00",
                "data/nfl2k5_relief_2026_e/pants_3cdf334575f2f3e4.png": "9f43da6d77dd86674b4d2691636f995a58aa8592b35e2a491d78583e18e6d5d0",
                "data/nfl2k5_relief_2026_e/pants_4b7536c685a24068.png": "bb074af332d5097b9c0161a908ccc3246cd4c3f38544f37b66ebbc6dea35f787",
                "data/nfl2k5_relief_2026_e/pants_4ba635e1366c75e3.png": "02471ff26e88ec3b6b53fd231808a5cf32a1c7a146852243548eac5666b8b104",
                "data/nfl2k5_relief_2026_e/pants_4cd526126a2c14be.png": "ac76ba8a7a68f677a92fd4e279a804faef897116a59b90eee10bc2b36f75c21d",
                "data/nfl2k5_relief_2026_e/pants_6000ee94ca2bbeea.png": "b410cfb8e520db1b9ff931e304592b1f549c9e120f3378b3ca88007199058c67",
                "data/nfl2k5_relief_2026_e/pants_6de22667d7875b69.png": "14d9ad6e3562569a9e4301b61aaf963a969aaf54b17385cde1f42a3093f13f94",
                "data/nfl2k5_relief_2026_e/pants_75847d3c3f0471b6.png": "a439456941fc4fa9e6149561d91da2bd4ebfafc04865c8e57ae188c0cdd8679e",
                "data/nfl2k5_relief_2026_e/pants_7d969eeb03d6ff88.png": "ad61cf9b090dfcf55a38a3ea3183e1273d297ccba94292111c5c13dd5b9bf03a",
                "data/nfl2k5_relief_2026_e/pants_8daa16090c56086a.png": "a0632bcc9d71a5dab06955ac87f2f84e98c2842b304648eeb33b77d7f794490c",
                "data/nfl2k5_relief_2026_e/pants_8e504d76ee1e5bc8.png": "57c8e518fb5a1e275771000920b41d45ff76ed3ba979818263afb2f5e7a0e5fe",
                "data/nfl2k5_relief_2026_e/pants_9ab60e414e773e37.png": "1e39171df921f20abd69b92bd7ad6b73aa0eb1eff9456dc2d466381df8d7b8b5",
                "data/nfl2k5_relief_2026_e/pants_b2e21f26231984e8.png": "63cf6bfa7295966cb032e24cf2570bcaf7d32df8236e331705dc810e87ccb76d",
                "data/nfl2k5_relief_2026_e/pants_b5aeecfdf31c47aa.png": "0eca9baa66d6126f8afbad78ea414d5f9bdc060201a0f0b547118d06e5c6acaf",
                "data/nfl2k5_relief_2026_e/pants_c3d724c12f92c711.png": "bb5070622c73a161eb03f6e61e3eb55708c73589c5b945b5c93f613963f5612c",
                "data/nfl2k5_relief_2026_e/pants_c9af6728914a8540.png": "108568b5e45ae068b78ffd78f6fa2efbfd3177d2cf16178a5a943fd804cbad91",
                "data/nfl2k5_relief_2026_e/pants_cf6f939940d9ea82.png": "42577622dc0a9ac719feef112d87e8f570112fe121a09dc46dac6ae72b3ed0aa",
                "data/nfl2k5_relief_2026_e/pants_d0ac9f3e4c4460d1.png": "fbe19ae66ad2200871bd3542ba5a486d39051690f85da28993ff300243c43061",
                "data/nfl2k5_relief_2026_e/pants_d5af3eb466a3449c.png": "86f3f7f88c38cd5f81661125b7df988a9bc77ed8c16912bdcd40e91d584fa3f7",
                "data/nfl2k5_relief_2026_e/pants_e53d20841b96af46.png": "ca314ad7679a9facd251c47dc16d249fafb1475820f80d96318987ac75aa8012",
                "data/nfl2k5_relief_2026_e/pants_e5ee9c2b46eb8b5f.png": "b87a79f444aa8f72682f5c064d15f9ef498feb7faf546c4a09ed128d89e7adf4",
                "data/nfl2k5_relief_2026_e/pants_e99b20458c7d11c1.png": "58e145d937021a174139fca407be147be0321786529abd0f617d296e945de6db",
                "data/nfl2k5_relief_2026_e/pants_edbd8e96194309ff.png": "1cac0f863bc703b46553157ee05a76d94d03da0cada27f345bb80a5c170f801d",
                "data/nfl2k5_relief_2026_e/pants_ee4e23ee718e55b2.png": "82be4befd5611d799c2910f4c883149ab849ee7f2cbfe9c53d056ad46170cbaf",
                "data/nfl2k5_relief_2026_e/pants_f13e4152edb77a81.png": "01ec9cbfe6a44063739ed5195ad20d266f6c749e6f2a68c182a0fcefebd6b9e2",
                "data/nfl2k5_relief_2026_e/pants_f7c5c027a600889c.png": "0c03f1c01e24c185b151e8640d25ac7e6dd0b22233e006e81ef2f4b34fce9972",
                "data/nfl2k5_relief_2026_e/pants_fc27aaf9d3d32732.png": "d88f83bc34e39bf68fd7c1cee098a47b1da28f29bbe6a71e69cea0cc1131f6b5",
                "data/nfl2k5_relief_2026_e/pants_fd2661399a5a3975.png": "3da5c7fe008508fdf14075acf716eb001acf0669be3dd622659d289dd8eeba76",
                "data/nfl2k5_relief_2026_e/sleeve_039cf2d847140f5c.png": "2b8dd71a2788c7d511bb4c4bc5ef8a89234e63397a7fa277eac7d9b1ace1325a",
                "data/nfl2k5_relief_2026_e/sleeve_0cc8a7425c704e7e.png": "abb6afaeedeee888fedc0c8a8b08f0422f9b49eede0a20eb6153cedba7cdc78f",
                "data/nfl2k5_relief_2026_e/sleeve_0fdfb7899c3d1b90.png": "779d18780f2fde787ca7a623485634a6b8e7ee5a1f85d5f85d03036660b8e17c",
                "data/nfl2k5_relief_2026_e/sleeve_102ed79c11f1ec48.png": "96bb24fa4e5a04ad5a98508b280071af46af7792e564a5679d5e244bd8012575",
                "data/nfl2k5_relief_2026_e/sleeve_1607ae9b451e0249.png": "80a84acd5415fe9b632bbf495186e0a4ab50a9fc8757b7afdce56bfbb61f284f",
                "data/nfl2k5_relief_2026_e/sleeve_1a1265da81ca465b.png": "4d5710798fd8b3bd2a4c619866ecb9657f147fb17371a68ccae9a12ad9920f0a",
                "data/nfl2k5_relief_2026_e/sleeve_1b417c300fbb4e75.png": "fcb090601066c136f1108794a7f9a413eb455ba7dd53ff75a44298b2e5d7f8eb",
                "data/nfl2k5_relief_2026_e/sleeve_1c3f3d0483cbcd09.png": "75c860d4ed6444aa53cd2fd357d79e9223f3551965c6aa6b805067e9b793f5fd",
                "data/nfl2k5_relief_2026_e/sleeve_1d2e9085f6aef89d.png": "4f001c5ac10c914fae15c39621413ef233de4365a8ad5053be8b74c6affdeeda",
                "data/nfl2k5_relief_2026_e/sleeve_1ec87ce6301da50b.png": "68112d12f91a77b9cb04cbdec516c8234bbc305ccc502c67098ffeb4d98f0e84",
                "data/nfl2k5_relief_2026_e/sleeve_1f32aa106106ebff.png": "4825de19ab1686e04c0251e85ebaab7ef6edd45e1ed0a7e06fcc48b3fae5dff2",
                "data/nfl2k5_relief_2026_e/sleeve_204338b961b3848a.png": "ae9db43f22ccc3200ae55f144363ce379d4eaafa324c5cbfe86ecb6f2016f026",
                "data/nfl2k5_relief_2026_e/sleeve_2866c437149d4508.png": "cba17a9c73526efd42c5fad5e8f69d125b9641a13325805f420d700afa324d41",
                "data/nfl2k5_relief_2026_e/sleeve_2977438bd6ccf27a.png": "225324b340116bbff4dacb5aed970e0ea8222dbd2d32c86ce46dbe0e406dc1e7",
                "data/nfl2k5_relief_2026_e/sleeve_352ac08eeff82860.png": "b911413ef20533171900f245906ee32de1e09d37e59cf4afe1e37d97191b5344",
                "data/nfl2k5_relief_2026_e/sleeve_36940f5c844209c9.png": "e9957e0bf7b961bb61e66f8149d1f90fadd5e77769bdbf805c457c42401cb977",
                "data/nfl2k5_relief_2026_e/sleeve_37ecaaac491bbd5e.png": "40aab79d247b49fb54b6600c90bb734b4a19e92c9ef60dcaf29993d6a56bb700",
                "data/nfl2k5_relief_2026_e/sleeve_41e029daa15a20ea.png": "1bc147c77c9e26db8fed788f920f9420e43ebbca88fff8a12d9efe463f958878",
                "data/nfl2k5_relief_2026_e/sleeve_44fcbdc7226979ba.png": "22ad896812c8ec830e17d4a315d296331ff5cee4dabfc34be68a2070975587bc",
                "data/nfl2k5_relief_2026_e/sleeve_4d3bf8fb7a5c99ae.png": "a30de9b90336c1e5483ff9cfb806b5b7acc5a0c71958f234faf4c6b9c9b5e1f9",
                "data/nfl2k5_relief_2026_e/sleeve_51ece677e74458e8.png": "93a757b4c642ec8ac254fe3bb0ee47627c161a01904fa9d1bd440b57cf5fa087",
                "data/nfl2k5_relief_2026_e/sleeve_5390677fc5dc91ac.png": "1e8f20e14524d0279cd633bfe69f783ac956a42c7ba307a977d23cf013a36ffa",
                "data/nfl2k5_relief_2026_e/sleeve_540e8d8dbf2245bf.png": "64b90325c0372a3525fd3df1030b2cc0a010256535c0771edd5e878a31056131",
                "data/nfl2k5_relief_2026_e/sleeve_63d25734d5b18492.png": "09e5e1d408aa3d235fbc3660ad1425dad16a61835a3b0439a6cc384269ee9448",
                "data/nfl2k5_relief_2026_e/sleeve_6889e8ea087d9b5c.png": "8eca80dac5df37218a6bee574aaa00ba04c25be0c637502cd4b3ba00f12d8925",
                "data/nfl2k5_relief_2026_e/sleeve_7bf2a63f31672ca9.png": "11327f0569a60b0775903a2cbc76d7a04e303d484abcd65515b5fca5f012e781",
                "data/nfl2k5_relief_2026_e/sleeve_825046abf92a2dcd.png": "5a50cc66fdc96bd1cd5495292e439af520bced6e83a67b6fb35032899536023e",
                "data/nfl2k5_relief_2026_e/sleeve_92301c590841e73a.png": "365ecdcc163a8e6f997be477e99bab6343c85e132e3ae9e62fb7112894664220",
                "data/nfl2k5_relief_2026_e/sleeve_a0bc3d97c8f098eb.png": "f020f84eb1c5bda139db036bdf86453a29a7dc6d40cff26d5f822dff55f61faf",
                "data/nfl2k5_relief_2026_e/sleeve_a80fcaa2b14ba27a.png": "0ab246125ca02800af7697d04deb6dab62837c7222123cef7ded3b79c67c1a74",
                "data/nfl2k5_relief_2026_e/sleeve_aa46efe840a35584.png": "4edac6ac351746bc8ce8c5744187b996e54473791c73bda90db4bc0d650e4720",
                "data/nfl2k5_relief_2026_e/sleeve_add6691999a282a8.png": "f9b7ed24189567a114f656ec994894d1d2c083a02d01aa7352b9b3e2bb067ad4",
                "data/nfl2k5_relief_2026_e/sleeve_b3fcb27cdc1eceaf.png": "c6c8ea1e32106d62fb757cbe186bb6934c0625bcb52bb41e8e930477a3781ac9",
                "data/nfl2k5_relief_2026_e/sleeve_b598c36d8fdebcb4.png": "8f114937eb39f722ba3da02e4fbe9cd6872a48b01a9859ebd4427b63f789c4c9",
                "data/nfl2k5_relief_2026_e/sleeve_b64cc01bc97011a6.png": "8847c6dc83b5534ef43a8b3740a3c4b2f5238a72d8005c1d0f0d5715eb674137",
                "data/nfl2k5_relief_2026_e/sleeve_b8cd76a1846eb65f.png": "7a9f4e15ba62409c5dc112494361efa35c8ddc8b9ae836f67b83cca70d7fae47",
                "data/nfl2k5_relief_2026_e/sleeve_b9ab64980154d67d.png": "625ee2849a4963a87c34995c5b2ca442612b6efc83d7b5cc4b6614cd660ba919",
                "data/nfl2k5_relief_2026_e/sleeve_c1ea3ad6a0f6ce2b.png": "112093c1c44ccd767e47ee47985d0e52b7d6a56be6227c7998c82bd22ae50393",
                "data/nfl2k5_relief_2026_e/sleeve_c1ff6ac968f9d259.png": "de31ed2a4954691b9caf040202b579f5f870279a689db273700280244070d7da",
                "data/nfl2k5_relief_2026_e/sleeve_c76e46a0b8fbcbf9.png": "cc7d3ae20b19fb38127dc6a0529a7c32bb9c6cbcbb58c9253b7c36e607498598",
                "data/nfl2k5_relief_2026_e/sleeve_ddcf648bdcbf9ed8.png": "04bf5802d8a377770f02b2d964997d014ec60c6d100a0188d2e99cbd60a88616",
                "data/nfl2k5_relief_2026_e/sleeve_ef1e3be672096ebe.png": "e9b4f92e99a622767e06a0b1b0a97e6f172f76b4bf07dd7f2c0f93bc4841758a",
                "data/nfl2k5_relief_2026_e/sleeve_f457ccd918453622.png": "9ace7a18352702a029194305111f159f7949fff003965a958daaa7d76fbb6ec7",
                "data/nfl2k5_relief_2026_e/sleeve_fc0888f346fca37d.png": "75c5ca1368819b9090bb473e5558f4917ebebd30ce02c3542628ffbc0835ad16",
                "data/nfl2k5_menu_chiefs_2026.json": "8b4a86d2bb6893d6e23546ebddc3ff1626e029fcf3b8ed4a14fbee6fd1748eb2",
                "data/nfl2k5_menu_helmet_w2026.json": "ae19a9a2d032d25312fea3114ae530b137a0f437629f56c5ff484f08ac5626b6",
                "data/nfl2k5_indicator_names/atlas.png": "2693d6044962f9f59f4390b3e578d3575d9d3f0c081ae668510c83399c3197f7",
                "data/nfl2k5_indicator_names/metrics.json": "2bebe47d2fb50e36a5c3a736d95677c06c780addf88463c2b5b266111af4a129",
                "mod_editor/data/nfl2k5_free_agents_2026.v1.json": "39cf9602756dcf8742e90654a43fecf10c86f24db61a915074ccef094a6f7ad8",
                "mod_editor/data/nfl2k5_refresh_appearance_2026.v1.json": "867624f428dad0d32eba16b6e05d4d2f104266c5fe37c3c0d9ab43ce7797e204",
                "data/espn25_previews_2026.json": "a8f860e3c9552e7333a1478026e9952ed948c6e00cf780bf6d6c65dfbf8294ee",
                "data/nfl2k5_moment_venues.json": "960f1f61f5395ce65117b32840f38f28dcb31fbbc1e793eda9dc39c7853b5fb0",
                "data/nfl2k5_moment_goalposts.json": "d4da6dc020ec1b6e46a973f3e8d8be121b05c234b9f7641eccd989d38c112246",  # b77-v1b
                "data/nfl2k5_era_rules.json": "fab269783f2f4524b01e031a15de8156629a6728d86249b9402822594778d1e4",
                "data/nfl2k5_stock_books.json": "87d779bb2be3c4b20b901c4afa0a620bb4b0aae29ef833bc4440a38c396417fd",
                "data/nfl2k5_moment_coaches.json": "3b38c524f4a861ac100e96f847939f8d12ffe62c6eef3aba93e7f33144e9148b",
                "data/nfl2k5_moment_stats.json": "1aea510df6cd581b7d992b640f3c0be0b07a89308592f691cda6c87dde052cc2",
                "data/nfl2k5_moment_playbook_eras.json": "756d99acac597ceb86026264c23e67ab038fd765de19692ccfdbdc65f3ca61c9",
                "data/nfl2k5_modern_color_pins.json": "063afffb13de4972a96adf2bfe18646f6a0d403feda765f6c4ef4fe8669b5f52",
                "data/nfl2k5_modern_helmets/geometry.json": "8f620862b01b289f2032d14fac2589bf32b1ec9d4e83b5d3da6c4c9f5ff8684a",
                "data/nfl2k5_modern_helmets/pins.json": "abea0717c88aa103defbc3d6199a3047e6c8cd9106959f6d9a0ff95ec880b655",
                "data/nfl2k5_guardian_cap_nxt/detail.png": "4933042dbdfbad3ba8600a09413f1265eaf0af49063f44460daddfa313a2a8ff",
                "data/nfl2k5_guardian_cap_nxt/geometry.json": "5c5b60eb9ff96e5ebdd7837e5fd4a9b05026b068107387aea0807c848b3bf91b",
                "data/nfl2k5_guardian_cap_nxt/rams.png": "1397d5a63d1dbd86cfb1256b448d3837566b89680266bfc27a8f05cd7912e1fb",
                "data/nfl2k5_helmet_types/detail.png": "a1fb197d73c8e7ddfe53d3ddb3c27e78c3fd362b7254444fd29d98fad2c5c9ed",
                "data/nfl2k5_helmet_types/geometry.json": "8a06eb0735e6fc47e4b0cc1656e55f666663c5f01845d176aa07b720b5d24cd7",
                "data/nfl2k5_super_bowl_patch/geometry.json": "c831d59412734ec9456c4af9e18bb69520cf6eb50ab736d201ce38eea4f5f457",
                "data/nfl2k5_super_bowl_patch/logos.json": "bd92372671cd38ad24688cbe1d0b09ff59070c23ce48189dbbd8d7485f6237cc",
                "data/nfl2k5_modern_helmets/reused_masks.json": "c08c65c9ba9916f62be98b04ad3b1f7d51a24429c410ebc773341b8a08e15e68",
                "data/nfl2k5_player_parts/census.json": "16228739ac713f32759b902ea2fe45621b4661b193df14e93bca20c2abaf28d4",
                "data/nfl2k5_presentation_standalone.json": "69e6589ffbdda17fc3a5f3b9201ffc206bd0c347e54596b38a88cfeb1d454f36",
                "data/nfl2k5_official_marks_catalog.json": "f9c06282de3b882a6c3047ad4f388dfb2171ef6a4ea32c89063ad40891364619",
                "data/nfl2k5_pack_inputs.json": "f33f9dd118b5d191f26739818a7048e50f577670d5a2dcb45108d9aaffeba9a3",
                "mod_editor/data/nfl2k5_crib_catalog.v1.json": "c78801144df2f070e003ba458c5affa15a52cc00221cc1a3d9983f1fbf172cd8",
                "mod_editor/data/nfl2k5_equipment_chain_pins.v1.json": "1057ef17a6680edf64d83ce563f168e5c6850c63c7b212423d70486838591295",
                "mod_editor/data/nfl2k5_uniform_equipment_export_catalog.v1.json": "fa2c9ca9bcc267b6981735347bf6daf6243d6ab8b83fba268804c280cfd94173",
                "reports/specs/nfl2k5_stadium_static_target_catalog.v1.json": "f44472856044a5d8a50d18476a4c7af18ef98bcc3f7cf1d567db2b33d5336bfa",
                "reports/specs/nfl2k5_crib_static_position_targets.v1.json": "90f955166c8582f7041bd0d936bacbef1f44b3869487f71535acec1caeb44b4f",
                "data/nfl2k5_ratings_forty_sources.json": "39cc65634bfafab8b37817129be309e85f73f35ef7eb5f1f0b2472e5632d5817",
                "data/nfl2k5_espn25_more_teams/teams.json": "511f3e4c1c466b48edab1573c10c86f0af47fe704955a872836c0b0555adc366",
                "data/vip/coach_sources_2026.json": "54fac5e396a2d76c574d63b94217261c58ef2dbfa4f1906fbbade6e7951c9b63",
                "data/vip/coach_portraits_2026.json": "aa398aa7b0e695c73b4a809ba5886bb7df95d1c4173adb00f542d6fd0ccfebe1",
                "data/vip/defense_identity_2026.json": "12e2bcc1b7ede02dcac2d2f43351c7985e88ab4a62ad908d900168b4009a55e7",  # b779 dp1
                "data/vip/coaches/ARI.json": "7e3ff3fa8feb8cfc173f8798cf0cc909a67ed88bc42c9de7b59ffc5bcdf2bc5f",
                "data/vip/coaches/ATL.json": "1262bea79652c84003bc5378ba96664ecf6ac33118ed1cef9b8de0d08e1cb500",
                "data/vip/coaches/BAL.json": "61b71afaff430add317ec41e784fb7762e6655a2b6ab5ce0daef0db182c34018",
                "data/vip/coaches/BUF.json": "b5cd60a02870e94356142bf513ec3c33c3473416d27bd5d604fed91a527e3a29",
                "data/vip/coaches/CAR.json": "b1945c20a5100be2d85dcf485bfaa60f8eeb3aa97933a1d52b6921a98a0a41e1",
                "data/vip/coaches/CHI.json": "ad8752a59855ff9944e2904d186d1d65a6ffadbf924ece4fed678288762eadf2",
                "data/vip/coaches/CIN.json": "daaa8fcf41e90c628b473372cce9a138457602fbf76a7daf6faae2cf9f73c33d",
                "data/vip/coaches/CLE.json": "d2cb2b9d15206ff0b347130c8dd15c8267225e368b50402b318cde9107e64043",
                "data/vip/coaches/DAL.json": "84ead6762d7183cbb703283666d1c0acaf29481a982b1cf67ae86a97cb8c6265",
                "data/vip/coaches/DEN.json": "36d19250d8064cf7f3d21cf219ff8f74a56b157bd14b04185111a945aec71e14",
                "data/vip/coaches/DET.json": "e5f079b8ec60c1f28488b945b66aa8fbe647099fc0c6f2318e99e913cff172df",
                "data/vip/coaches/GB.json": "fcb7b198ba302dfcc986aa4015d741b418cb848eb6828bd60da577a4c6576360",
                "data/vip/coaches/HOU.json": "980620b956358f2b673b89331bdc9f9ba68aa35ab8b2edb60008a288bd313fee",
                "data/vip/coaches/IND.json": "ab2e96b36b9cae224e2021fd16e19c23fe1c28be5168e5e133eeb0fc1d72835d",
                "data/vip/coaches/JAX.json": "9b12badc922ff00d4ddc314a6edd35ca8e30eddf6c94d852560fff9e790a7c0e",
                "data/vip/coaches/KC.json": "a7cb10880ec66f57e7fff3024c98da5560db790b99086e16304b3fcf32926bce",
                "data/vip/coaches/LAC.json": "b09be445f9c815da1359758555a8fe00ab7a18e48c706b087d17eeff0afa4b92",
                "data/vip/coaches/LAR.json": "596517242c22cf75d831bbc39d7b4ffc81ec21409ad071c4dec7895d71ebb081",
                "data/vip/coaches/LV.json": "4ce20808afd74b5c3bbf2557be98c422973fd65ba7826705d76448185092c660",
                "data/vip/coaches/MIA.json": "bd1eaaaab49097dcb0e4ebdd60c6e0c6b524d2fce3174b008df7fbf7a10bd976",
                "data/vip/coaches/MIN.json": "95549689bcaea6039e337331d2f261ea61b4fae5d92ab1256ae9384eacfe5a62",
                "data/vip/coaches/NE.json": "fcd77368c040a016f263afbb469058d38ac61ecff17e57f7cf692f9d55950e4f",
                "data/vip/coaches/NO.json": "d3ba88d51dcf8e94684ed76f83ac3fa893696cd6d8be946ec2e022a5b68b3b4c",
                "data/vip/coaches/NYG.json": "62fbc2767a898d28066ae69fad481e0d70fb9768d55211a353a0c84be3bc5d37",
                "data/vip/coaches/NYJ.json": "8d027c5fe60c096e61330557aaf3647c93d10da57505e2b507f5e28d1b237caf",
                "data/vip/coaches/PHI.json": "949d9a6276bc0cd5275c1b710ee98dd8d2884699f594b7f383c38429bb119bc2",
                "data/vip/coaches/PIT.json": "454f34a191a37c7520836ae3f44867c597424f129737286f3f6e6bd198377600",
                "data/vip/coaches/SEA.json": "5dc07e1715109163c82beb8a3554ad3519f4e72687d8fa5874cd4a12d618546c",
                "data/vip/coaches/SF.json": "fa3032fe0dd344b817f4816c1790a99a6e05e13caa807780c87eca5648a65534",
                "data/vip/coaches/TB.json": "a96f1f201e15f97d61d958775a65551e4eb73033e00ccb06b7f63a84fb516959",
                "data/vip/coaches/TEN.json": "30382110516a5567f88a2c14d638fd6527149b7b1827ff0a3f90155321d8ee3e",
                "data/vip/coaches/WAS.json": "db33b129f903102087998eb27a320969333c30e6a1d8e98d265ed4c5cf6330bb",
                "data/nfl2k5_espn25_more_teams/manifest.json": "05d51db7a9c698faed32c445d937c72b695d76e9c5024979d581394c521d8cd5",
                "data/nfl2k5_espn25_more_moments_appearance.json": "d129d17eb71eac0f2bb5a5c3bbcec3a82ff256437dc06a104f14e60afae7232c",
                "data/nfl2k5_moment_scans.json": "57f92711091484174f7586923979fbbd08b34e14c3d70dae7ddc2f4a756c8202",
                "data/nfl2k5_espn25_moment_rosters/appearance.json": "2349e073097edced764fe790d449ef8223f444363711494cfe9996a19678296c",
                "data/nfl2k5_classic_teams/teams.json": "f2c31017b9dbba99684529100e8175b864abb03bf8a820a244402340b9e1c28c",
                "data/nfl2k5_classic_teams/manifest.json": "92e3e9d6c55d39b00c5216456ad935544da03d93bdd327f084f41a4efc729309",
                "data/nfl2k5_classic_teams/appearance.json": "0f9c9e68f3c4f32276b326d8ebdf0e23602ff6ae120fede0140fad4b4b8ba7be",
                "data/nfl2k5_classic_teams/classic.json": "2c9e0cef3803aaa7a0347344c90f750bceb34b55b5fc61377e335b94397783f5",
                "data/nfl2k5_classic_teams/honours.json": "9430c474ede71ea59077476a01c051fc2675a032e864e84cf77312d25d52d184",
                "data/nfl2k5_espn25_more_moments.json": "f0cbdbf875a7ded8a19bb97be194393a91c3e107d4747831b5158803c43052ae",
                "data/nfl2k5_espn25_fields/source/nfl_2008.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/source/nfl_2008_source.png": "6b8162747a0a58998b342a3a351ba5efbe70cb6ce1350889db9656e74514b119",
                "data/nfl2k5_espn25_fields/source/manifest.json": "2488836fc0cc3fbab7c352f0c2cd4bf5f7271d4bf7ec0d40bdda8a0b8ed20e0d",
                "data/nfl2k5_espn25_fields/source/den_wordmark_1968_1996.png": "45249c2c87f229cd89d513a5e009d0a0a967dbb15f076637e8a1343257ad833c",
                "data/nfl2k5_espn25_fields/source/den_1968_1996.png": "4e8cd3f37ee15539b086f157a6835b9986e648f8124fac4a8368579a11777030",
                "data/nfl2k5_espn25_fields/row51/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row51/endzone_S.png": "77bb1afaa4a9298cb0cbe028e65d78d1af56e15f803ba463acc0decd97a2c258",
                "data/nfl2k5_espn25_fields/row51/endzone_N.png": "25e740e1c59c35285b9965d1a43ae193d7c8eb6a83977173d68a446a9a39c907",
                "data/nfl2k5_espn25_fields/row51/center_logo.png": "a6d032e22a0b8fc577f10248af104750365f9aa6697118c92503264aa6fa310b",
                "data/nfl2k5_espn25_fields/row50/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row50/endzone_S.png": "4ed08bb918c5e4d5befc80daa01a1c02cd05a6079fda62bfb1a9e4f3673c2b4c",
                "data/nfl2k5_espn25_fields/row50/endzone_N.png": "d89dcd76989b2b4e9cc6bb7979792c8a520ee6fc782c922d2c234be28bfd09b5",
                "data/nfl2k5_espn25_fields/row50/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row49/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row49/endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
                "data/nfl2k5_espn25_fields/row49/endzone_N.png": "eb402ca93147538e60b80a888cf1e2b6f4fa804a2abb324d08035df87cd42623",
                "data/nfl2k5_espn25_fields/row49/center_logo.png": "7b0b9bfd168c22f023133e6def7c0140d335a6c45ed099d00586235b78ee0d32",
                "data/nfl2k5_espn25_fields/row48/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row48/endzone_S.png": "eb56a607901e953e46572495a459a6aa3cd04d4fbc714d765ca6c7c5be2b454d",
                "data/nfl2k5_espn25_fields/row48/endzone_N.png": "34db04daa29357d7c721ecb9660be14a7876089865853c273da11f148a5ce858",
                "data/nfl2k5_espn25_fields/row48/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row47/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row47/endzone_S.png": "98b3df7b70d0a7400bb10729fd7c30867b34799526802dc41a756e1840ce431b",
                "data/nfl2k5_espn25_fields/row47/endzone_N.png": "986fe3acf9b0c33d534777a4921493332d3e1a441a6b8caf1d0182884a284e84",
                "data/nfl2k5_espn25_fields/row47/center_logo.png": "4d4f617af92995f9d93102a1f572419d6738763ac0376070f08ebceb17da8e0b",
                "data/nfl2k5_espn25_fields/row46/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row46/endzone_S.png": "c6f45e948b263d9f1a56adaeada3e9eee1423b49668a2061f2908400f35e6b4d",
                "data/nfl2k5_espn25_fields/row46/endzone_N.png": "04506096d1572bf3d50530112f1dc350576fd8cad95f94b41fba01cc10299687",
                "data/nfl2k5_espn25_fields/row46/center_logo.png": "bfd5767069f69c04b555887d732437a4bffa4b53d23e01710fbe4d4083b2ce54",
                "data/nfl2k5_espn25_fields/row45/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row45/endzone_S.png": "cd6a8f7635f25138d5480611ff22be8c0991c44e369d7d0a2bdc2be4b4332705",
                "data/nfl2k5_espn25_fields/row45/endzone_N.png": "85489d4c31b9f26425f7383f55d770feef60a68e5fc4839fbd0a24beafe8a6af",
                "data/nfl2k5_espn25_fields/row45/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row44/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row44/endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
                "data/nfl2k5_espn25_fields/row44/endzone_N.png": "4e4661971cd64681949952bfb1ff57a63cdeca0cc2de3ecc20af193edb754ec1",
                "data/nfl2k5_espn25_fields/row44/center_logo.png": "7b0b9bfd168c22f023133e6def7c0140d335a6c45ed099d00586235b78ee0d32",
                "data/nfl2k5_espn25_fields/row43/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row43/endzone_S.png": "9fcc9dcdf1737516ab5ad7806d8978b7fe6be99c65c6a3628f6cd544e1d5d0bb",
                "data/nfl2k5_espn25_fields/row43/endzone_N.png": "92dab7e9bf90ecc2ea703bbeb6944f89789833aa03a4be9fb94dfa4e545d3da3",
                "data/nfl2k5_espn25_fields/row43/center_logo.png": "9cd5ea7ba0253be1e11979352894c8b7236d84665b0890908177dd3d00cae381",
                "data/nfl2k5_espn25_fields/row42/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row42/endzone_S.png": "b3d9ba5b1952650b626cbd126a0c23a6c19a517019bfe9deadd06dc7256cebe3",
                "data/nfl2k5_espn25_fields/row42/endzone_N.png": "c482b0268b2d50eb23b79bad3784f317b0c15efe40a66fa3fc1988e25a1cf61a",
                "data/nfl2k5_espn25_fields/row42/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row41/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row41/endzone_S.png": "4f606310f3c609262e1b1ef669582d1c6f14960181460a70880961672f5baec0",
                "data/nfl2k5_espn25_fields/row41/endzone_N.png": "14b9053243a8f29cf842060c7043755ff1dfc429ce7e364399deb36aa9444ea7",
                "data/nfl2k5_espn25_fields/row41/center_logo.png": "aed62678947760b4fb75e7803438bfc6f9122fded5ad86913cbd32da49e6314e",
                "data/nfl2k5_espn25_fields/row40/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row40/endzone_S.png": "ac94bd4cc7f94a67140ea6374a25b746582515a66c5d8f1a83f3cae8886587c7",
                "data/nfl2k5_espn25_fields/row40/endzone_N.png": "0fe7d225092a06ecefa80e0600d1d16007e058e7dfb555290528f3664b27fafd",
                "data/nfl2k5_espn25_fields/row40/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row39/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row39/endzone_S.png": "7ea319b4e0773728b73e05a66a7e127fab2c17d7cfe706dc019d1778cfc472e8",
                "data/nfl2k5_espn25_fields/row39/endzone_N.png": "7fb87c3f9a933db72a187b6e559d359647fcee89e9c43e1c014f6be7bd65932e",
                "data/nfl2k5_espn25_fields/row39/center_logo.png": "1a9a1b499ada786b67122e7e54b1d71cacc1e11693f2848d9e652c389877fc77",
                "data/nfl2k5_espn25_fields/row38/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row38/endzone_S.png": "f19a451819f9bc001856ec44e322d3b6f2f8284f42e8b124d054b4b03b3ad1d5",
                "data/nfl2k5_espn25_fields/row38/endzone_N.png": "a451f164a68acea09b6e384543a4b9afed6a899a0f6387e2221362a27e9aa22d",
                "data/nfl2k5_espn25_fields/row38/center_logo.png": "6d6c95a7a16b664da3797b20985352ea06a7e1ffe10dbb35b7a74b0cfcd8ca02",
                "data/nfl2k5_espn25_fields/row37/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row37/endzone_S.png": "9cdc8783001d8bd3e95758afd5615171226d70931270b91160bb88dc47f582c7",
                "data/nfl2k5_espn25_fields/row37/endzone_N.png": "c8cdbe4a702794bdafd923eb2571d90110b277c96b8bb97f3a573cda74b7b7fb",
                "data/nfl2k5_espn25_fields/row37/center_logo.png": "7af240a25946d4a37cf71d6156313d672f72db0150074796d8126be937cc0305",
                "data/nfl2k5_espn25_fields/row36/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row36/endzone_S.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
                "data/nfl2k5_espn25_fields/row36/endzone_N.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
                "data/nfl2k5_espn25_fields/row36/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row35/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row35/endzone_S.png": "46e3496e30ea71ced0fac9730154d37e067d074557835f8bdae0991383c4db76",
                "data/nfl2k5_espn25_fields/row35/endzone_N.png": "70948ad31e56ddadb0f7d94be14fee0cf6b8fddd364e1ec43944e7e6bd4d2d4a",
                "data/nfl2k5_espn25_fields/row35/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row34/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row34/endzone_S.png": "65928caa45d20e55f84079f3867eedb5a31564df07e093fd8e8e9e652c579e41",
                "data/nfl2k5_espn25_fields/row34/endzone_N.png": "882cf3f7425af957839e3245ab69f9721ac225ada548fc9283ac006ff4f109ea",
                "data/nfl2k5_espn25_fields/row34/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
                "data/nfl2k5_espn25_fields/row33/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row33/endzone_S.png": "9ce33fb27005df9209e329d4858c64043777cc93e64c0a67a213c6e4c5d0ab96",
                "data/nfl2k5_espn25_fields/row33/endzone_N.png": "4c55fcad6beed6e7e41edebb4c7a8ad0e4d30583e69c4c5d7bd67fa916f988cc",
                "data/nfl2k5_espn25_fields/row33/center_logo.png": "ee725a47f32d9127a24b7bfd8414a20aabe0ace5ead9f266d2b5330fe2c76bc2",
                "data/nfl2k5_espn25_fields/row32/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row32/endzone_S.png": "c9de0ade61edee5af91f58151bfcf0e566fa6ff3cfa1686b03e6d1941fc57027",
                "data/nfl2k5_espn25_fields/row32/endzone_N.png": "7bfc13d7fa1ea34f311073effd7385e4831c1bdc277c574d5173660adbc014c6",
                "data/nfl2k5_espn25_fields/row32/center_logo.png": "55aa40132861d6989f6ff507bf13431c0f96955fa53cbcef571db8f46a579bec",
                "data/nfl2k5_espn25_fields/row31/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row31/endzone_S.png": "350c98592ee4ca2623ef4bf8be449abbc0a073da3a61c2d81b0446748b16a28f",
                "data/nfl2k5_espn25_fields/row31/endzone_N.png": "fd4a7fefe9374bc2db829a71b4ea0917cbf6a2007179d1bd6f09d7815efe1953",
                "data/nfl2k5_espn25_fields/row31/center_logo.png": "4cc83cb4a3d044a48cd48693936d119c2a94c606a7d677c8663d54b66f565678",
                "data/nfl2k5_espn25_fields/row30/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row30/endzone_S.png": "f2116f6992cb3763428ff3f73e659d6b2056bcfadd506ed3cbf83fdb7f9db4bd",
                "data/nfl2k5_espn25_fields/row30/endzone_N.png": "0f6f6ae630a17caef8d89e15d63d5cdf501527800ddeac0eb435ba6069ae8282",
                "data/nfl2k5_espn25_fields/row30/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row29/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row29/endzone_S.png": "e6026a3153056dbac86964658e1fbc8e421ee885bd9ed99feb7106f63f4253e9",
                "data/nfl2k5_espn25_fields/row29/endzone_N.png": "86c07e75c9d9d796b6991afac9407ff7eebd2a8fc301c63896a3bf7cde60b970",
                "data/nfl2k5_espn25_fields/row29/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row28/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row28/endzone_S.png": "eea331024e4ea23ab2d80705bb5cd6890b76b57298d943f683b8c69f8f45eef8",
                "data/nfl2k5_espn25_fields/row28/endzone_N.png": "4bffc5b345138f576be09d77517394cbcccae2e87a9e1ce378922a2446d0eedf",
                "data/nfl2k5_espn25_fields/row28/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
                "data/nfl2k5_espn25_fields/row27/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row27/endzone_S.png": "cfdfddf43028f7f7aba959bcb66fbf07073cde0c37265a3fc61f308dcab6f01e",
                "data/nfl2k5_espn25_fields/row27/endzone_N.png": "baf5ea9b72edb0fdbf83b31b12fb213cb5b5b3b104638b7fe710735e35fb2c81",
                "data/nfl2k5_espn25_fields/row27/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
                "data/nfl2k5_espn25_fields/row26/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row26/endzone_S.png": "4d185a08b61df223f3c2754564aebf2179b7c93fa8f35013920c7aaa691547b7",
                "data/nfl2k5_espn25_fields/row26/endzone_N.png": "bb75ce3b63769003750306d5d5b9fad8db076cb66a6b6090b73c3514b6e80709",
                "data/nfl2k5_espn25_fields/row26/center_logo.png": "c448b5f0215c1a0de3923e0a5c5a2a0fdb395155d2e50df069b4bb0c1dcf2fb5",
                "data/nfl2k5_espn25_fields/row25/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row25/endzone_S.png": "9666ca8ddcca4e7d7a4d0225050c8789d296b4a9b1ed5f815efc880cd6050ba5",
                "data/nfl2k5_espn25_fields/row25/endzone_N.png": "f5bd6372664743ae7907044575b4418177aabb8e799b8709159b72d5192afc4a",
                "data/nfl2k5_espn25_fields/row25/center_logo.png": "57ea26c2da7f99078e685686a8ff6fb983739abe7616d1fe3ea014cc4615fedb",
                "data/nfl2k5_espn25_fields/row24/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row24/endzone_S.png": "e26a76e8e17a1bbb24ba48b21ff43735b7cace78c1da0efd59197bb9fe6a50e6",
                "data/nfl2k5_espn25_fields/row24/endzone_N.png": "80623fc0e8567dde77933cc4b67c49f2a58515cabd7a572a5231f14c77326171",
                "data/nfl2k5_espn25_fields/row24/center_logo.png": "ed7cd5b42b5086f534372ae6baf10e8ca58d428d61a61000513a6faf9f563b9e",
                "data/nfl2k5_espn25_fields/row23/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row23/endzone_S.png": "aee003fdc22ccfce183c2d70d1fc13a421a89fe7f94f05f1bb53f07c5cd6dc10",
                "data/nfl2k5_espn25_fields/row23/endzone_N.png": "139801489a1c75449854f39fc600af8d74556dc55de8fe71c4dc0980c22c317a",
                "data/nfl2k5_espn25_fields/row23/center_logo.png": "b0a399867722701660ff7d4d6f05355b2ff30d56efc7332732bac632e18c32d2",
                "data/nfl2k5_espn25_fields/row22/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row22/endzone_S.png": "06bd7a51e1e2b756c94acfe66e7d79f8ae941dd81f37d5a99c6bb27ec69163d2",
                "data/nfl2k5_espn25_fields/row22/endzone_N.png": "8f3b7b4391d48b08895202ca8a5caf39063ccf3f567179ba687bec5d4d991315",
                "data/nfl2k5_espn25_fields/row22/center_logo.png": "a1f01845890bef0a5758d1a00e573a330b43696c8a9e95e6f6f53f20e88e8079",
                "data/nfl2k5_espn25_fields/row21/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row21/endzone_S.png": "9f3cc24078d2f887bb0202f4f0b447b1c544ed6d2e7a1d4b197d23bdd5231a69",
                "data/nfl2k5_espn25_fields/row21/endzone_N.png": "17a20dacdc3dfe58f6f9aa17bc03ac7443c01b99891faa0e5f402ad252d0f17e",
                "data/nfl2k5_espn25_fields/row21/center_logo.png": "330d7d303ae587d7a10d7ad5463e0788aaf8ca13020aa4c3a408e50ca0d4ac60",
                "data/nfl2k5_espn25_fields/row20/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row20/endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
                "data/nfl2k5_espn25_fields/row20/endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
                "data/nfl2k5_espn25_fields/row20/center_logo.png": "a0dd61b71b6b968c2195d3f634c75876ccaa8b17b1965113cfeb930663332fe2",
                "data/nfl2k5_espn25_fields/row19/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row19/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row19/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row19/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
                "data/nfl2k5_espn25_fields/row18/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row18/endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
                "data/nfl2k5_espn25_fields/row18/endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
                "data/nfl2k5_espn25_fields/row18/center_logo.png": "a0dd61b71b6b968c2195d3f634c75876ccaa8b17b1965113cfeb930663332fe2",
                "data/nfl2k5_espn25_fields/row17/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row17/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row17/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row17/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
                "data/nfl2k5_espn25_fields/row16/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row16/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row16/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
                "data/nfl2k5_espn25_fields/row16/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
                "data/nfl2k5_espn25_fields/row15/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row15/endzone_S.png": "189f7398b6914f2a7a6e6975a4048f22f0534bfc97b9429ec0ae4943c4cfb3d0",
                "data/nfl2k5_espn25_fields/row15/endzone_N.png": "210945d0f66ec639f15c57d7240901a1d62a962f5b3203b73bf6f8407dd01e6f",
                "data/nfl2k5_espn25_fields/row15/center_logo.png": "f46332abc80f26f14d839ed0bf637c78144f28b88a365f96b16ad2a5f7aeaf07",
                "data/nfl2k5_espn25_fields/row14/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
                "data/nfl2k5_espn25_fields/row14/endzone_S.png": "f610d031bdf462c65f1ed587b9734343871a944ea849b4f4c02da56c378a43dd",
                "data/nfl2k5_espn25_fields/row14/endzone_N.png": "068a2e1c3ef6dc8475292197284e0c18aaed8b7bf89a3a4bf55bc244e96e3079",
                "data/nfl2k5_espn25_fields/row14/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
                "data/nfl2k5_espn25_fields/row13/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row13/endzone_S.png": "94f9d868b85b78746e176b47fbc476422df63f0a05be559629f46d3bd91d33b6",
                "data/nfl2k5_espn25_fields/row13/endzone_N.png": "94f9d868b85b78746e176b47fbc476422df63f0a05be559629f46d3bd91d33b6",
                "data/nfl2k5_espn25_fields/row13/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row12/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row12/endzone_S.png": "14a115bdaa4d5957b4c5ffeefb17733de3ecdfa67e845e8f6db753379d58b844",
                "data/nfl2k5_espn25_fields/row12/endzone_N.png": "14a115bdaa4d5957b4c5ffeefb17733de3ecdfa67e845e8f6db753379d58b844",
                "data/nfl2k5_espn25_fields/row12/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row11/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row11/endzone_S.png": "ce4a504bf78e88fa05d5a876b02aa9655fa34558b7b53110d0c1d84efdcde196",
                "data/nfl2k5_espn25_fields/row11/endzone_N.png": "4efe89b9888ad0480fb364fabd316a0b755370deeb46cccaa5dc25550566548f",
                "data/nfl2k5_espn25_fields/row11/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row10/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row10/lettering.png": "7baf59cda0fde5793f976ff484008341da764cc8dfac96c26e875c44d2d731e2",
                "data/nfl2k5_espn25_fields/row10/endzone_S.png": "ef01cb09f101c5d36b67d907721827958eabfe107604525d991dc50bbf48c199",
                "data/nfl2k5_espn25_fields/row10/endzone_N.png": "ef01cb09f101c5d36b67d907721827958eabfe107604525d991dc50bbf48c199",
                "data/nfl2k5_espn25_fields/row10/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row09/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row09/endzone_S.png": "12035d2642a8a83d3cd25e45bf03376e52d13ab1bf4e1f7a8b047f5f5886acd6",
                "data/nfl2k5_espn25_fields/row09/endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
                "data/nfl2k5_espn25_fields/row09/center_logo.png": "a1f01aef80ec63102ea53d4b5e6382a361e54c8d0d89b229d44ce38731fd2cd7",
                "data/nfl2k5_espn25_fields/row08/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row08/endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/row08/endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/row08/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row07/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row07/endzone_S.png": "d5f54f8de360a0901186ad894d54d72c3b1c79f39f32e80a965c3fb3b9fc9239",
                "data/nfl2k5_espn25_fields/row07/endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
                "data/nfl2k5_espn25_fields/row07/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row06/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row06/endzone_S.png": "5611f8a622b92cf5f76e56a34b1b042f52199bbcac1c7f2cef8a6db83f22b121",
                "data/nfl2k5_espn25_fields/row06/endzone_N.png": "e3dd866a75ff9eab4052228b7dfbe5047354b8a8d11fc102ef75d79159df8ef8",
                "data/nfl2k5_espn25_fields/row06/center_logo.png": "ecc30de08c0e60d31cd036461666d827e7161a1d8aca36240eb09b5c5540a92a",
                "data/nfl2k5_espn25_fields/row05/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row05/lettering.png": "0aac0ba56ad51c2107386e06a8fc727527be93eff31e5662505834d89a6d28ed",
                "data/nfl2k5_espn25_fields/row05/endzone_S.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
                "data/nfl2k5_espn25_fields/row05/endzone_N.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
                "data/nfl2k5_espn25_fields/row05/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row04/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row04/endzone_S.png": "5be9a3471a5afd4fca5ea8a5439cf5bd14ffca206321f4e998b0545ec170f24c",
                "data/nfl2k5_espn25_fields/row04/endzone_N.png": "ec3f59ace34172a8617d911805683d27d29689aff958d88dd98eb758c26fe9a4",
                "data/nfl2k5_espn25_fields/row04/center_logo.png": "5ffa488ffa945e7f94ce51b1cde105b9fecb7adf7319f3c003c8eae4534c53c9",
                "data/nfl2k5_espn25_fields/row03/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row03/endzone_S.png": "7ed906a5ba19709d242eb77993066c39fee4a7e39317be7096de46927af01948",
                "data/nfl2k5_espn25_fields/row03/endzone_N.png": "c863938e5ae252233194ff94d764f08f284361d9fbf436d2fbd72b9331693e9a",
                "data/nfl2k5_espn25_fields/row03/center_logo.png": "806362a994f3639f2a1d8a5f690bfeefe80101645e05462221a03e3b4cc18af8",
                "data/nfl2k5_espn25_fields/row02/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row02/lettering.png": "0aac0ba56ad51c2107386e06a8fc727527be93eff31e5662505834d89a6d28ed",
                "data/nfl2k5_espn25_fields/row02/endzone_S.png": "cb09f5b9a788b61412dec608a36bb97ce997455fcd30b803ee218d92cc6d2c8d",
                "data/nfl2k5_espn25_fields/row02/endzone_N.png": "cb09f5b9a788b61412dec608a36bb97ce997455fcd30b803ee218d92cc6d2c8d",
                "data/nfl2k5_espn25_fields/row02/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/row01/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
                "data/nfl2k5_espn25_fields/row01/endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/row01/endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/row01/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
                "data/nfl2k5_espn25_fields/manifest.json": "6459402282081d93a7b230346df84a74f5c8d427190e8e17bf27afe94a468750",
                "data/nfl2k5_espn25_fields/source/nfl100.png": "e5492f431984e885ba5e927e747a6716f39755ae3f078e3ac3714ca84b3dd41b",
                "data/nfl2k5_espn25_fields/source/nfl100_liv.png": "d8ac4c405868b10b9b241647971a1f1fda1f4917d66c1a7e72c7e7470953d602",
                "data/nfl2k5_espn25_fields/source/row03_center.png": "add4deaffc840b722d98c7bd91cb6286a165a8de922d160c601823e556f6f53e",
                "data/nfl2k5_espn25_fields/source/row03_endzone_N.png": "c863938e5ae252233194ff94d764f08f284361d9fbf436d2fbd72b9331693e9a",
                "data/nfl2k5_espn25_fields/source/row03_endzone_S.png": "7ed906a5ba19709d242eb77993066c39fee4a7e39317be7096de46927af01948",
                "data/nfl2k5_espn25_fields/source/row04_center.png": "b86a10f3569bd9f91f0ceed8c3a1a4ded49e5e3323ab25a19037d482b9cd4d3b",
                "data/nfl2k5_espn25_fields/source/row04_endzone_N.png": "ec3f59ace34172a8617d911805683d27d29689aff958d88dd98eb758c26fe9a4",
                "data/nfl2k5_espn25_fields/source/row04_endzone_S.png": "5be9a3471a5afd4fca5ea8a5439cf5bd14ffca206321f4e998b0545ec170f24c",
                "data/nfl2k5_espn25_fields/source/row06_endzone_N.png": "e3dd866a75ff9eab4052228b7dfbe5047354b8a8d11fc102ef75d79159df8ef8",
                "data/nfl2k5_espn25_fields/source/row06_endzone_S.png": "5611f8a622b92cf5f76e56a34b1b042f52199bbcac1c7f2cef8a6db83f22b121",
                "data/nfl2k5_espn25_fields/source/row09_center.png": "0dcf00e16a79fdac977df59358af2a6b4dbca194a4bb969694f84e419ee42fe4",
                "data/nfl2k5_espn25_fields/source/row09_endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
                "data/nfl2k5_espn25_fields/source/row09_endzone_S.png": "12035d2642a8a83d3cd25e45bf03376e52d13ab1bf4e1f7a8b047f5f5886acd6",
                "data/nfl2k5_espn25_fields/source/row11_endzone_N.png": "4efe89b9888ad0480fb364fabd316a0b755370deeb46cccaa5dc25550566548f",
                "data/nfl2k5_espn25_fields/source/row11_endzone_S.png": "ce4a504bf78e88fa05d5a876b02aa9655fa34558b7b53110d0c1d84efdcde196",
                "data/nfl2k5_espn25_fields/source/row14_endzone_N.png": "dd69cc073bec1f05027b508c8cbf9c6af937f3c33f35b78a3430ddc40e148f97",
                "data/nfl2k5_espn25_fields/source/row14_endzone_S.png": "887a4dff5d12f3573c79f8b62f791fe838bc650f7306712340715a2002f6fe0e",
                "data/nfl2k5_espn25_fields/source/row15_endzone_N.png": "dc0f4c49783ffa62b5bfb43999a78b618af6b9c0b3734d401ea6383a3b738dc0",
                "data/nfl2k5_espn25_fields/source/row15_endzone_S.png": "a7e2700cd933518560624b003da064559db86b688be21c1fa8a768440f965f86",
                "data/nfl2k5_espn25_fields/source/row18_center.png": "834a0e19d205eee21a07031c0c4b91243f362972fdc5ec06aeebf18da330c148",
                "data/nfl2k5_espn25_fields/source/row18_endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
                "data/nfl2k5_espn25_fields/source/row18_endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
                "data/nfl2k5_espn25_fields/source/row20_center.png": "834a0e19d205eee21a07031c0c4b91243f362972fdc5ec06aeebf18da330c148",
                "data/nfl2k5_espn25_fields/source/row20_endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
                "data/nfl2k5_espn25_fields/source/row20_endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
                "data/nfl2k5_espn25_fields/source/row21_endzone_N.png": "84da5c9e01dad05dcb7083ee951aae63ed160c1e6c48526e11edd7fe3fa750bb",
                "data/nfl2k5_espn25_fields/source/row21_endzone_S.png": "21822f04efc28392230ee99ab305747bd3e5f09a45860c5f21a3bed9c331ee21",
                "data/nfl2k5_espn25_fields/source/row22_endzone_N.png": "79bb6f7a6f7e16e5823e383f874ba8dc3544baba4ea539f8a012f30da4d0f0fd",
                "data/nfl2k5_espn25_fields/source/row22_endzone_S.png": "4eb6c71c40a82a1f8f5d5210322217bf02ab6d8ff6c2bb90045596c24816ee37",
                "data/nfl2k5_espn25_fields/source/row23_endzone_N.png": "e40eb7d509c65bb693583eda0b341634e05ed7b38513c3d5f3ed43dbac95c375",
                "data/nfl2k5_espn25_fields/source/row23_endzone_S.png": "355ccf53e403c233f397e94a49c000216f476fc28875c865ac5ddf291e38dbb6",
                "data/nfl2k5_espn25_fields/source/row26_center.png": "f2c0011ee24b63ff23aaa1460852f890a6c08dccac9f2408f8c9975dba329add",
                "data/nfl2k5_espn25_fields/source/row26_endzone_N.png": "bb75ce3b63769003750306d5d5b9fad8db076cb66a6b6090b73c3514b6e80709",
                "data/nfl2k5_espn25_fields/source/row26_endzone_S.png": "4d185a08b61df223f3c2754564aebf2179b7c93fa8f35013920c7aaa691547b7",
                "data/nfl2k5_espn25_fields/source/row27_endzone_N.png": "25c5d80fb696442ebe0b1eb115310a757498a650d50e0289bae602f09ef7715b",
                "data/nfl2k5_espn25_fields/source/row27_endzone_S.png": "a200be78183df8f5aa9e6c17df604e18106af3e5887d5d4cf5209a652c1fea6c",
                "data/nfl2k5_espn25_fields/source/row28_endzone_N.png": "55c4045010eb808020dbff51edea7b6deae3fe2e7f69d9141579a1013db5dc0a",
                "data/nfl2k5_espn25_fields/source/row28_endzone_S.png": "24a23f2cd6f329346803a7df853d189b714cf493b4c7e219cf9dd44bbb381b2a",
                "data/nfl2k5_espn25_fields/source/row29_endzone_N.png": "3373f4fd5ec434312fb8f77eff46c98421947283bb873afceeefb6cbc86cbe16",
                "data/nfl2k5_espn25_fields/source/row29_endzone_S.png": "01014a66dfa53906922f29425d29919ae1c1ad616a15733059f49f48f0d62e7f",
                "data/nfl2k5_espn25_fields/source/row30_endzone_N.png": "73e68031a0ca11ed0239e4d25bb6f983718ecaf5511f861c2312e766bda78b4b",
                "data/nfl2k5_espn25_fields/source/row30_endzone_S.png": "8405405495d3995a5c44ac12f75ce5bc0ea77477f248fa89f76a2848650171e7",
                "data/nfl2k5_espn25_fields/source/row32_endzone_N.png": "7bfc13d7fa1ea34f311073effd7385e4831c1bdc277c574d5173660adbc014c6",
                "data/nfl2k5_espn25_fields/source/row32_endzone_S.png": "c9de0ade61edee5af91f58151bfcf0e566fa6ff3cfa1686b03e6d1941fc57027",
                "data/nfl2k5_espn25_fields/source/row33_endzone_N.png": "30fe1ae29857d9e2995fed755ad70567d004765240f5e1c8dd1b51198cbab870",
                "data/nfl2k5_espn25_fields/source/row33_endzone_S.png": "93c8fd44276757b1369f9b68ff8addbfcd658ac2658917b6b884fd43e12f0f1a",
                "data/nfl2k5_espn25_fields/source/row34_endzone_N.png": "4093e5d072c13de93b9452aa7217b834ee79f2808eab7084bad63d372de1bceb",
                "data/nfl2k5_espn25_fields/source/row34_endzone_S.png": "b14bb4d9937ee223cbe74eb4bd1c5970a7a183bb68c4f0a0880a91a7399e5999",
                "data/nfl2k5_espn25_fields/source/row35_endzone_N.png": "3581dc024173ed9158a1ce5048bf27d449e0c989535d60151588aca8bfa82186",
                "data/nfl2k5_espn25_fields/source/row35_endzone_S.png": "cb0c520d40447e951262695d4de67fc20cba5d96c3abea47634c859f27a7ccb7",
                "data/nfl2k5_espn25_fields/source/row38_endzone_N.png": "a451f164a68acea09b6e384543a4b9afed6a899a0f6387e2221362a27e9aa22d",
                "data/nfl2k5_espn25_fields/source/row38_endzone_S.png": "f19a451819f9bc001856ec44e322d3b6f2f8284f42e8b124d054b4b03b3ad1d5",
                "data/nfl2k5_espn25_fields/source/row39_endzone_N.png": "7fb87c3f9a933db72a187b6e559d359647fcee89e9c43e1c014f6be7bd65932e",
                "data/nfl2k5_espn25_fields/source/row39_endzone_S.png": "7ea319b4e0773728b73e05a66a7e127fab2c17d7cfe706dc019d1778cfc472e8",
                "data/nfl2k5_espn25_fields/source/row40_endzone_N.png": "8a614473dc7da4b2e809c6c301612d1ca0214132b22f628b7fd21029896cd049",
                "data/nfl2k5_espn25_fields/source/row40_endzone_S.png": "a651c098b6b7af3d8d0db5a002ba2a3f9b934cb321657125ca3017c51e155c6d",
                "data/nfl2k5_espn25_fields/source/row41_endzone_N.png": "14b9053243a8f29cf842060c7043755ff1dfc429ce7e364399deb36aa9444ea7",
                "data/nfl2k5_espn25_fields/source/row41_endzone_S.png": "4f606310f3c609262e1b1ef669582d1c6f14960181460a70880961672f5baec0",
                "data/nfl2k5_espn25_fields/source/row42_endzone_N.png": "bea9dc2c556e35af2d313e9d072b797dc683d18084c70e83f87d6bcc62202930",
                "data/nfl2k5_espn25_fields/source/row42_endzone_S.png": "098412ad8aa221c03fa2d17feba8a6efb17cf57feff85ad1439fa4ea72b9a56b",
                "data/nfl2k5_espn25_fields/source/row44_endzone_N.png": "4e4661971cd64681949952bfb1ff57a63cdeca0cc2de3ecc20af193edb754ec1",
                "data/nfl2k5_espn25_fields/source/row44_endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
                "data/nfl2k5_espn25_fields/source/row45_endzone_N.png": "e993ec613694f9e76b4dc2bd7410d344e663639b301d62220fa581a67f81d7dd",
                "data/nfl2k5_espn25_fields/source/row45_endzone_S.png": "627fae2596925204839560e340a51f554ebd51e67c3aaee94df0a9165004f903",
                "data/nfl2k5_espn25_fields/source/row46_endzone_N.png": "14b19a35816552db46fe53291fbf8ac12b7c9ca04b4b0cb01a6f7176ccd341f9",
                "data/nfl2k5_espn25_fields/source/row46_endzone_S.png": "da1222e48ac1ae391c83c26ca863edfe9229b4dcf60da785d0920fb163b77283",
                "data/nfl2k5_espn25_fields/source/row47_endzone_N.png": "986fe3acf9b0c33d534777a4921493332d3e1a441a6b8caf1d0182884a284e84",
                "data/nfl2k5_espn25_fields/source/row47_endzone_S.png": "98b3df7b70d0a7400bb10729fd7c30867b34799526802dc41a756e1840ce431b",
                "data/nfl2k5_espn25_fields/source/row48_endzone_N.png": "ba7f05ccb064912713b70ca999210eb0e7f9e8be360a79e5515073de8eab8ad2",
                "data/nfl2k5_espn25_fields/source/row48_endzone_S.png": "2c8d077c83bd3363a8daee06565fe409024fd0412bc3fd77afc58cd28cab4a16",
                "data/nfl2k5_espn25_fields/source/row50_endzone_N.png": "a947362a380a50c70925e07f7041ce6e594fe1010703cbdd38e2e5ce2db25725",
                "data/nfl2k5_espn25_fields/source/row50_endzone_S.png": "911e23977aee3d90823857449ccd7238850cab4771c26b84ef53a0289c686048",
                "data/nfl2k5_espn25_fields/source/sb25.png": "19e1ded7316192392eeb993a8ce0f74a0801cc50d1d4ed433b3d9f9c3cf4d130",
                "data/nfl2k5_espn25_fields/source/sb25.svg": "da93e4a9d1bd685d8b1aab9fc7a90150e9e9e8a3c9fe2f4413338f78c7ba3442",
                "data/nfl2k5_espn25_fields/source/sb32.png": "5e25faaf1d4cb612ca3c21aaa6081c56baa98d25d2bcfb5b9036697d5bf83280",
                "data/nfl2k5_espn25_fields/source/sb34.png": "9aeea8a326ed302273d9c5d97cb5024a6ea2b73dd5b9a146a58440ed888ccfee",
                "data/nfl2k5_espn25_fields/source/sb36.png": "3f861a3253574e4d0f447365ee34c487fc1e493a74e08abd95330599a8c798e0",
                "data/nfl2k5_espn25_fields/source/row01_endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/source/row01_endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/source/row05_endzone_N.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
                "data/nfl2k5_espn25_fields/source/row05_endzone_S.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
                "data/nfl2k5_espn25_fields/source/row07_endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
                "data/nfl2k5_espn25_fields/source/row07_endzone_S.png": "d5f54f8de360a0901186ad894d54d72c3b1c79f39f32e80a965c3fb3b9fc9239",
                "data/nfl2k5_espn25_fields/source/row08_endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/source/row08_endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
                "data/nfl2k5_espn25_fields/source/row24_endzone_N.png": "80623fc0e8567dde77933cc4b67c49f2a58515cabd7a572a5231f14c77326171",
                "data/nfl2k5_espn25_fields/source/row24_endzone_S.png": "e26a76e8e17a1bbb24ba48b21ff43735b7cace78c1da0efd59197bb9fe6a50e6",
                "data/nfl2k5_espn25_fields/source/row25_endzone_N.png": "f5bd6372664743ae7907044575b4418177aabb8e799b8709159b72d5192afc4a",
                "data/nfl2k5_espn25_fields/source/row25_endzone_S.png": "9666ca8ddcca4e7d7a4d0225050c8789d296b4a9b1ed5f815efc880cd6050ba5",
                "data/nfl2k5_espn25_fields/source/row31_endzone_N.png": "fd4a7fefe9374bc2db829a71b4ea0917cbf6a2007179d1bd6f09d7815efe1953",
                "data/nfl2k5_espn25_fields/source/row31_endzone_S.png": "350c98592ee4ca2623ef4bf8be449abbc0a073da3a61c2d81b0446748b16a28f",
                "data/nfl2k5_espn25_fields/source/row36_endzone_N.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
                "data/nfl2k5_espn25_fields/source/row36_endzone_S.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
                "data/nfl2k5_espn25_fields/source/row37_endzone_N.png": "c8cdbe4a702794bdafd923eb2571d90110b277c96b8bb97f3a573cda74b7b7fb",
                "data/nfl2k5_espn25_fields/source/row37_endzone_S.png": "9cdc8783001d8bd3e95758afd5615171226d70931270b91160bb88dc47f582c7",
                "data/nfl2k5_espn25_fields/source/row43_endzone_N.png": "92dab7e9bf90ecc2ea703bbeb6944f89789833aa03a4be9fb94dfa4e545d3da3",
                "data/nfl2k5_espn25_fields/source/row43_endzone_S.png": "9fcc9dcdf1737516ab5ad7806d8978b7fe6be99c65c6a3628f6cd544e1d5d0bb",
                "data/nfl2k5_espn25_fields/source/row49_endzone_N.png": "eb402ca93147538e60b80a888cf1e2b6f4fa804a2abb324d08035df87cd42623",
                "data/nfl2k5_espn25_fields/source/row49_endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
                "data/nfl2k5_espn25_fields/source/row51_endzone_N.png": "25e740e1c59c35285b9965d1a43ae193d7c8eb6a83977173d68a446a9a39c907",
                "data/nfl2k5_espn25_fields/source/row51_endzone_S.png": "77bb1afaa4a9298cb0cbe028e65d78d1af56e15f803ba463acc0decd97a2c258",
                "data/nfl2k5_espn25_more_teams/steelers_2025.csv": "518c1cdb418ce402f6cab0e4c42532c0dfa55c991d4eef9724649fe6a7e2521a",
                "data/nfl2k5_espn25_more_teams/bengals_2025.csv": "23211f988adc97ea41c377f8c3c7bc2fe5f3f12e9d92ce42352dfdce0960a5db",
                "data/nfl2k5_espn25_v04_profile.json": "3f1f60561c14a2a09fd23dae09d0fad6dbc5f2b49cf14cc171c4cb1a3ad5351d",
                "data/nfl2k5_espn25_unc_bowl.json": "a75c6c3e561337fdf5d0f7f6cc7ba50ad7b349f3f0487844c9a0991f239168ba",
                "data/nfl2k5_espn25_fields.json": "a1d6955de42f6a06c08cf159eab53473f700da49c48d18f47d05a88fd7d3dc78"
            },
        )
        for relative, expected in unified.data_pins.items():
            path = WORKSPACE / relative
            self.assertLess(path.stat().st_size, 8 * 1024 * 1024)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)

        for provider in providers[1:]:
            schema = WORKSPACE / provider.recipe_schema_file
            self.assertEqual(
                hashlib.sha256(schema.read_bytes()).hexdigest(),
                provider.recipe_schema_file_sha256,
            )

    def test_unified_bundle_is_init_free_and_executes_help_and_visual_validate(self) -> None:
        provider = Nfl2k5UnifiedVisualProvider()
        environment = {
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PATH": os.defpath,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }
        with tempfile.TemporaryDirectory() as temporary:
            job = request(Path(temporary))
            with _pinned_execution_bundle(
                self.provider_workspace,
                {**provider.module_pins, **provider.data_pins},
                provider.backend_module,
                "NFL unified visual backend",
            ) as entry:
                bundle_root = entry.parents[1]
                self.assertFalse((bundle_root / "mod_editor/__init__.py").exists())
                self.assertFalse((bundle_root / "mod_editor/core/__init__.py").exists())
                help_result = subprocess.run(
                    (sys.executable, "-B", os.fspath(entry), "--help"),
                    cwd=Path("/"),
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    shell=False,
                    check=False,
                )
                self.assertEqual(help_result.returncode, 0, help_result.stderr)
                self.assertIn("{validate,build,verify}", help_result.stdout)

                validate_result = subprocess.run(
                    (
                        sys.executable,
                        "-B",
                        os.fspath(entry),
                        "validate",
                        "--project",
                        os.fspath(job.backend_project),
                    ),
                    cwd=Path("/"),
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    shell=False,
                    check=False,
                )
                self.assertEqual(
                    validate_result.returncode, 0, validate_result.stderr
                )
                report = json.loads(validate_result.stdout)
                self.assertEqual(report["kind_counts"], {"team_identity": 1})
                self.assertTrue(report["schema_and_png_pins_valid"])

    def test_unified_registry_authorization_is_an_exact_contract(self) -> None:
        provider = Nfl2k5UnifiedVisualProvider()
        capability = self.registry.get("nfl2k5.uniforms.all_visual")
        with tempfile.TemporaryDirectory() as temporary:
            job = request(Path(temporary))
            provider._validate_capability(job, capability)
            provider._validate_capability(
                replace(job, capability_id="nfl2k5.crib.assets"),
                self.registry.get("nfl2k5.crib.assets"),
            )
            provider._validate_capability(
                replace(job, capability_id="nfl2k5.audio.fixed_audo_wav"),
                self.registry.get("nfl2k5.audio.fixed_audo_wav"),
            )
            provider._validate_capability(
                replace(
                    job, capability_id="nfl2k5.audio.ausb_fixed_range_wav"
                ),
                self.registry.get("nfl2k5.audio.ausb_fixed_range_wav"),
            )

            mutations = []
            raw = copy.deepcopy(capability.raw)
            raw["backend"]["command"] += " --unreviewed"
            mutations.append(replace(capability, raw=raw))
            raw = copy.deepcopy(capability.raw)
            raw["backend"]["extra"] = True
            mutations.append(replace(capability, raw=raw))
            raw = copy.deepcopy(capability.raw)
            raw["source_container"]["hash_pins"].append("0" * 64)
            mutations.append(replace(capability, raw=raw))
            raw = copy.deepcopy(capability.raw)
            raw["selectors"]["fields"].append(
                {"allowed": "anything", "name": "raw_offset", "required": False}
            )
            mutations.append(replace(capability, raw=raw))
            raw = copy.deepcopy(capability.raw)
            raw["classification"] = Classification.RUNTIME_PROVED.value
            mutations.append(replace(capability, raw=raw))
            mutations.append(
                replace(capability, classification=Classification.RUNTIME_PROVED)
            )

            for altered in mutations:
                with self.subTest(altered=altered):
                    with self.assertRaisesRegex(ProviderError, "does not authorize"):
                        provider._validate_capability(job, altered)

    def test_unified_source_record_identity_is_exact(self) -> None:
        provider = Nfl2k5UnifiedVisualProvider(
            source_hasher=lambda path, progress: (PINNED_SOURCE_SHA, path.stat().st_size)
        )
        capability = self.registry.get("nfl2k5.uniforms.all_visual")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            job = request(root)
            forged = (
                replace(job.source, fingerprint_id="another-retail-disc"),
                replace(job.source, kind="directory"),
                replace(job.source, inspected_path=str(root / "missing.iso")),
            )
            for source in forged:
                with self.subTest(source=source):
                    with self.assertRaises(ProviderError):
                        provider.preflight(
                            replace(job, source=source), capability, lambda event: None
                        )

    def test_provider_owned_inputs_reject_hardlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            unified = request(root)
            os.link(unified.backend_project, root / "project-alias.json")
            with self.assertRaisesRegex(ProviderError, "singly-linked"):
                Nfl2k5UnifiedVisualProvider()._read_project_header(
                    unified.backend_project
                )

            scorebug = scorebug_request(root)
            scorebug_provider = Nfl2k5ScorebugProvider()
            project = scorebug_provider._read_project(scorebug.backend_project)
            scorebug_png = root / "score_buga.png"
            os.link(scorebug_png, root / "scorebug-alias.png")
            with self.assertRaises(ProviderError):
                scorebug_provider._pin_project_pngs(project)

            apf_root = root / "apf"
            apf_root.mkdir()
            apf = apf_request(apf_root)
            os.link(apf.backend_project, apf_root / "recipe-alias.json")
            with self.assertRaisesRegex(ProviderError, "singly-linked"):
                Apf2k8JerseyColorProvider()._read_recipe(apf.backend_project)

            source = root / "source.bin"
            source.write_bytes(b"source")
            os.link(source, root / "source-alias.bin")
            with self.assertRaisesRegex(ProviderError, "singly-linked"):
                Nfl2k5UnifiedVisualProvider._regular_non_symlink(source, "source")

    def test_every_provider_program_starts_from_its_private_folder(self) -> None:
        # The programs run from a folder that holds only the pinned files. A module that is missing there is not
        # noticed when the same program is started from the source tree, so start each one the way a build does.
        from mod_editor.core.apf_digital_font_provider import Apf2k8DigitalFontProvider
        from mod_editor.core.providers import ProviderStage

        search = os.environ.pop("PYTHONPATH", None)   # it would find a missing module in the source tree after all
        if search is not None:
            self.addCleanup(os.environ.__setitem__, "PYTHONPATH", search)
        for provider in (
            Nfl2k5UnifiedVisualProvider(), Nfl2k5ScorebugProvider(), Apf2k8JerseyColorProvider(),
            Apf2k8PantsColorProvider(), Apf2k8HelmetColorProvider(), Apf2k8ShoulderColorProvider(),
        ):
            pins = {**provider.module_pins, **getattr(provider, "data_pins", {})}
            for entry in sorted({provider.backend_module, getattr(provider, "verifier_module", provider.backend_module)}):
                with self.subTest(provider=provider.provider_id, program=entry), tempfile.TemporaryDirectory() as away:
                    with _pinned_execution_bundle(self.provider_workspace, pins, entry, "start test") as program:
                        result = subprocess.run((sys.executable, "-B", os.fspath(program), "--help"), cwd=away,
                                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
                    self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        font = Apf2k8DigitalFontProvider()  # stages its programs itself
        for entry in (font.backend_module, font.verifier_module):
            with self.subTest(provider=font.provider_id, program=entry):
                font._run_pinned_module(entry, ("--help",), ProviderStage.BUILD, lambda event: None)

    def test_private_bundle_executes_hashed_bytes_after_workspace_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            tools = workspace / "tools"
            tools.mkdir()
            main = tools / "main.py"
            dependency = tools / "dependency.py"
            main.write_text("import dependency\nprint(dependency.VALUE)\n", encoding="utf-8")
            dependency.write_text("VALUE = 'PINNED'\n", encoding="utf-8")
            pins = {
                "tools/main.py": hashlib.sha256(main.read_bytes()).hexdigest(),
                "tools/dependency.py": hashlib.sha256(dependency.read_bytes()).hexdigest(),
            }

            with _pinned_execution_bundle(
                workspace, pins, "tools/main.py", "test backend"
            ) as staged:
                main.write_text("print('FORGED MAIN')\n", encoding="utf-8")
                dependency.write_text("VALUE = 'FORGED DEPENDENCY'\n", encoding="utf-8")
                result = subprocess.run(
                    (sys.executable, os.fspath(staged)),
                    cwd=workspace,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    shell=False,
                    check=False,
                )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "PINNED\n")

    def test_private_bundle_rejects_hardlinked_modules_and_post_stage_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            tools = workspace / "tools"
            tools.mkdir()
            module = tools / "main.py"
            module.write_text("print('safe')\n", encoding="utf-8")
            digest = hashlib.sha256(module.read_bytes()).hexdigest()
            os.link(module, tools / "alias.py")
            with self.assertRaisesRegex(ProviderError, "singly-linked"):
                with _pinned_execution_bundle(
                    workspace, {"tools/main.py": digest}, "tools/main.py", "test backend"
                ):
                    pass

        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            tools = workspace / "tools"
            tools.mkdir()
            module = tools / "main.py"
            module.write_text("print('safe')\n", encoding="utf-8")
            digest = hashlib.sha256(module.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ProviderError, "bundle changed"):
                with _pinned_execution_bundle(
                    workspace, {"tools/main.py": digest}, "tools/main.py", "test backend"
                ) as staged:
                    staged.chmod(0o600)
                    staged.write_text("print('forged')\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
