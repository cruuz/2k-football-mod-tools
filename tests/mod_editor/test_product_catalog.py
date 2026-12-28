"""Focused tests for the registry-driven 2K5 Mod Studio navigation model."""

from __future__ import annotations

# Standalone invocation must not depend on a caller's PYTHONPATH.
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[1])]

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mod_editor.core.capabilities import CapabilityRegistryLoader, Classification
from mod_editor.core.product_catalog import (
    PRODUCT_CATEGORY_ORDER,
    FindingsContext,
    ProductCatalogError,
    ProductCategory,
    ProductStatus,
    build_nfl2k5_product_catalog,
    product_status,
)


class ProductCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = CapabilityRegistryLoader().load(
            allow_sample_fallback=False, check_files=False
        )

    def test_complete_sidebar_is_present_in_mandated_order(self) -> None:
        catalog = build_nfl2k5_product_catalog(self.registry)

        self.assertEqual(
            tuple(section.category for section in catalog.sections),
            PRODUCT_CATEGORY_ORDER,
        )
        self.assertEqual(
            tuple(section.title for section in catalog.sections),
            (
                "Uniforms & Equipment",
                "Rosters & Players",
                "Team Identity",
                "Field Art & Create-Team Art",
                "Stadiums",
                "Presentation",
                "Menus & UI",
                "The Crib",
                "Audio",
                "Gameplay",
                "Playbooks & Plays",
                "All Textures",
            ),
        )

    def test_every_nfl_capability_is_assigned_exactly_once(self) -> None:
        first = build_nfl2k5_product_catalog(self.registry)
        second = build_nfl2k5_product_catalog(self.registry)
        expected = {
            'nfl2k5.mode.my_career_prospects',
            'nfl2k5.mode.my_career_playcalling',
            'nfl2k5.gameplay.coin_defer',
            'nfl2k5.gameplay.decided_clock',
            'nfl2k5.gameplay.cpu_scrambles',
            'nfl2k5.weather.climate_editor',
            'nfl2k5.weather.haze_coefficient',
            'nfl2k5.textures.hires_pack',
            'nfl2k5.players_rosters.filled_star',   # beta 65
            'nfl2k5.gameplay.accelerated_clock',    # beta 65
            'nfl2k5.camera.broadcast_v6',           # beta 66
            'nfl2k5.uniforms.helmet_finish',        # beta 66
            'nfl2k5.uniforms.colour_choice',       # beta 70
            'nfl2k5.presentation.modern_color_lighting',  # beta 70
            'nfl2k5.stadiums_fields.modern_arrowhead',  # beta 71
            'nfl2k5.stadiums_fields.modern_metlife',  # beta 76 (u2)
            'nfl2k5.stadiums_fields.modern_metlife_model',  # beta 76 (u5)
            'nfl2k5.stadiums_fields.modern_sofi',  # beta 76 (u6)
            'nfl2k5.stadiums_fields.modern_highmark',  # beta 76 (st)
            'nfl2k5.stadiums_fields.modern_att',  # beta 76 (st2)
            'nfl2k5.stadiums_fields.modern_levis',  # beta 76 (st2)
            'nfl2k5.stadiums_fields.modern_allegiant',  # beta 76 (st2)
            'nfl2k5.stadiums_fields.modern_mercedes_benz',  # beta 76 (st2)
            'nfl2k5.stadiums_fields.modern_usbank',  # beta 76 (st3)
            'nfl2k5.stadiums_fields.modern_lucas_oil',  # beta 76 (st3)
            'nfl2k5.stadiums_fields.modern_state_farm',  # beta 76 (st3)
            'nfl2k5.stadiums_fields.modern_hard_rock',  # beta 76 (st2, st4)
            'nfl2k5.stadiums_fields.modern_gillette',  # beta 76 (st2, st4)
            'nfl2k5.stadiums_fields.modern_lambeau',  # beta 76 (st2, st4)
            'nfl2k5.stadiums_fields.modern_everbank',  # beta 76 (st2, st4)
            'nfl2k5.stadiums_fields.modern_board_kit',  # beta 76 (st3, st5)
            'nfl2k5.stadiums_fields.modern_goalposts',  # beta 77 (v1)
            'nfl2k5.stadiums_fields.modern_practice_field',  # beta 76 (pf)
            'nfl2k5.stadiums_fields.modern_surfaces',  # beta 76 (tf)
            'nfl2k5.uniforms.modern_helmets',  # beta 76 (hm)
            'nfl2k5.stadiums_fields.modern_venues_2026',  # beta 76 (u4)
            'nfl2k5.rosters.historic_season_audit',  # beta 76 (ig)
            'nfl2k5.franchise.economy_2026',  # beta 76 (ig)
            'nfl2k5.boot.custom_intro',             # beta 76
            'nfl2k5.scorebug_presentation.espn_marks_2026',  # beta 76
            'nfl2k5.scorebug_presentation.espn_wipes_boards_2026',  # beta 76 (p2)
            'nfl2k5.scorebug_presentation.kick_meter_2026',  # beta 76 (km)
            'nfl2k5.menus.historic_teams_quick_game',  # beta 76 (h1)
            'nfl2k5.espn25.more_moments',           # beta 76 (m1)
            'nfl2k5.gameplay.k128_memory',          # beta 76 (k1)
            'nfl2k5.gameplay.kickoff_return_blocking',  # beta 76 (vb3)
            'nfl2k5.gameplay.letter_grades',  # beta 77 (f4)
            'nfl2k5.gameplay.honors_page',  # beta 77 (f5)
            'nfl2k5.rosters.save_to_disc',
            'nfl2k5.rosters.espn25_real_rosters',
            'nfl2k5_xbox.position_pool_filters',
            'nfl2k5.espn25.scenarios_rosters',
            'nfl2k5.gameplay.franchise_autosave',
            'nfl2k5.colors.unif_words',
            'nfl2k5.logos.team_select_cards',
            'nfl2k5.uniforms.all_visual',
            'nfl2k5.uniforms.bump_textures',   # beta 68: uniform + shoe relief bump maps
            'nfl2k5.uniforms.detroit_away_runtime',
            'nfl2k5.players.team_names_2026',
            'nfl2k5.equipment.guardian_overlay',
            'nfl2k5.rosters.abilities_v2',
            'nfl2k5.rosters.arena_growth',
            'nfl2k5.players.disc_roster',
            'nfl2k5.portraits_faces.live_textures',
            'nfl2k5.portraits_faces.roster_portraits',
            'nfl2k5.players.age_shift',
            'nfl2k5.stadiums.create_team_field_art',
            'nfl2k5.stadiums_fields.all_stadiums',
            'nfl2k5.animations.inspect_export',
            'nfl2k5.stadiums_fields.blender_textures',
            'nfl2k5.models.guardian_cap_c_trial',
            'nfl2k5.models.scne_gltf',
            'nfl2k5.stadiums.geometry',
            'nfl2k5.cross_title_model_conversion.to_apf',
            'nfl2k5.models.scne_same_count_position',
            'nfl2k5.models.scne_same_footprint_geometry',
            'nfl2k5.models.scne_upper_deck_source_subset',
            'nfl2k5.scorebug_presentation.inventory',
            'nfl2k5.scorebug_presentation.runtime',
            'nfl2k5.scorebug_presentation.score_buga_runtime',
            'nfl2k5.scorebug_presentation.shield_espn_runtime',
            'nfl2k5.scorebug_presentation.runtime_probes',
            'nfl2k5.scorebug_presentation.template',
            'nfl2k5.scorebug_presentation.studio',
            'nfl2k5.menus.modern_naming',
            'nfl2k5.menus.historic_teams_quick_game',
            'nfl2k5.mode.my_career',
            'nfl2k5.mode.my_career_inline',
            'nfl2k5.gameplay.coverage_trail',
            'nfl2k5.gameplay.cpu_money_downs',
            'nfl2k5.gameplay.deep_zone_tiers',
            'nfl2k5.gameplay.franchise_edit_player',
            'nfl2k5.gameplay.playbook_pair',
            'nfl2k5.gameplay.coach_ai',
            'nfl2k5.gameplay.speed_separation',  # b780-cv5
            'nfl2k5.franchise.practice_squad_screen',
            'nfl2k5.franchise.weekly_preparation',
            'nfl2k5.menus.layouts',
            'nfl2k5.mode_state_routing.state_graph',
            'nfl2k5.crib.movie_reclaim',
            'nfl2k5.crib.assets',
            'nfl2k5.music.fixed_slot',
            'nfl2k5.music.bank_rebuild',
            'nfl2k5.music.policy',
            'nfl2k5.audio.ausb_fixed_range_wav',
            'nfl2k5.audio.menu_back_wav',
            'nfl2k5.audio.fixed_audo_wav',
            'nfl2k5.music.playlist',
            'nfl2k5.audio.audo_wav',
            'nfl2k5.schedules_franchise.calendar_engine',
            'nfl2k5.schedules_franchise.season_cap',
            'nfl2k5.gameplay.zone_drop_cap',
            'nfl2k5.gameplay.coverage_slider',
            'nfl2k5.gameplay_tuning_sliders.defensive_try',
            'nfl2k5.gameplay.flatter_deep_ball',
            'nfl2k5.gameplay.kickoff_relocated',
            'nfl2k5.gameplay.abilities_runtime',
            'nfl2k5.gameplay.momentum',
            'nfl2k5.gameplay.qb_spy',
            'nfl2k5.gameplay.read_option_runtime',
            'nfl2k5.gameplay.chop_block_toggle',
            'nfl2k5.gameplay.screen_hooks',
            'nfl2k5.gameplay.scramble_tuning',
            'nfl2k5.cpu_ai_draft.logic',
            'nfl2k5.schedules_franchise.database',
            'nfl2k5.gameplay_tuning_sliders.rating_view',
            'nfl2k5.saves.dashboard',
            'nfl2k5.franchise.senior_bowl_preview',
            'nfl2k5.schedules_franchise.rules_2026_inspection',
            'nfl2k5.catching_drops.behavior',
            'nfl2k5.franchise_restoration_cross_title.port',
            'nfl2k5.gameplay.xbe_space',
            'nfl2k5.scripts.director_playbook',
            'nfl2k5.scripts.match_coverage',
            'nfl2k5.scripts.play_rules',
            'nfl2k5.screens.timing',
            'nfl2k5.textures.all_p8',
            'nfl2k5.rosters.player_csv',
            'nfl2k5.franchise.coach_carousel',  # b780 wave (b780-int)
            'nfl2k5.franchise.history_screen',  # b780 wave (b780-int)
            'nfl2k5.franchise.standings_records',  # b780 wave (b780-int)
            'nfl2k5.gameplay.cpu_clock2',  # b780 wave (b780-int)
            'nfl2k5.gameplay.cpu_passer_iq',  # b780 wave (b780-int)
            'nfl2k5.gameplay.dive_window',  # b780 wave (b780-int)
            'nfl2k5.gameplay.franchise_history',  # b780 wave (b780-int)
            'nfl2k5.gameplay.protection_calls',  # b780 wave (b780-int)
            'nfl2k5.gameplay.runner_vision',  # b780 wave (b780-int)
            'nfl2k5.gameplay.scramble_blocking',  # b780 wave (b780-int)
            'nfl2k5.gameplay.charged_rush', 'nfl2k5.gameplay.line_reach',  # b81 line play
            'nfl2k5.rosters.coach_staff',  # b780 wave (b780-int)
            'nfl2k5.saves.franchise_coach_moves',  # b780 wave (b780-int)
            'nfl2k5.scorebug_presentation.audible_legend',  # b780 wave (b780-int)
            'nfl2k5.gameplay.intro_autoskip',  # b780-mem1
        }
        first_ids = [binding.capability_id for binding in first.capabilities]
        second_ids = [binding.capability_id for binding in second.capabilities]

        self.assertEqual(len(first_ids), 153)  # b81 line play: + charged rush, tackles' reach; b780-mem1: + intro auto-skip; b780-cv5: + speed separation; beta 77 f5: + honors page; beta 77 v1: + modern goalposts; beta 76: + custom intro video, ESPN presentation marks (2026), wipes and boards, historic teams in Quick Game, MetLife, 25 more moments (m1), 128 MB memory (k1), kickoff return blocking (vb3), 2026 venue art (u4), the MetLife model (u5), SoFi Stadium (u6), Highmark Stadium (st), Modern playing surfaces (tf), beta 76 km: + kick meter, modern helmets (hm), the practice facility (pf), Hard Rock, Gillette, Lambeau and EverBank (st4), the modern stadium boards (st5), letter grades in Franchise (b77-f4)
        self.assertEqual(len(first_ids), len(set(first_ids)))
        self.assertEqual(set(first_ids), expected)
        self.assertEqual(first_ids, second_ids)

    def test_classification_maps_to_product_language(self) -> None:
        self.assertEqual(
            product_status(Classification.RUNTIME_PROVED),
            ProductStatus.EDITABLE,
        )
        self.assertEqual(
            product_status(Classification.OFFLINE_WRITER_PROVED),
            ProductStatus.EDITABLE,
        )
        self.assertEqual(
            product_status(Classification.READ_ONLY_MAPPED),
            ProductStatus.PREVIEW,
        )
        self.assertEqual(
            product_status(Classification.EXTRACT_ONLY),
            ProductStatus.EXPORT_ONLY,
        )
        self.assertEqual(
            product_status(Classification.UNKNOWN),
            ProductStatus.COMING_SOON,
        )
        self.assertEqual(
            product_status(Classification.UNSAFE_DEFERRED),
            ProductStatus.COMING_SOON,
        )

    def test_category_and_global_counts_match_the_registry(self) -> None:
        catalog = build_nfl2k5_product_catalog(self.registry)
        expected = {
            ProductCategory.UNIFORMS_EQUIPMENT: (8, 7, 0, 0, 0, 1, 0),  # beta 70: + jersey colour choice
            ProductCategory.ROSTERS_PLAYERS: (17, 16, 1, 0, 0, 0, 0),  # beta 76 m1: + 25 more Anniversary moments
            ProductCategory.TEAM_IDENTITY: (0, 0, 0, 0, 0, 0, 0),
            ProductCategory.FIELD_ART_CREATE_TEAM: (1, 1, 0, 0, 0, 0, 0),
            ProductCategory.STADIUMS: (34, 30, 1, 0, 0, 3, 0),  # beta 77 v1: + modern goalposts; beta 76: + Modern MetLife, 2026 venue art, the MetLife model, SoFi Stadium, Highmark Stadium, Modern playing surfaces, AT&T Stadium, Levi's Stadium, Allegiant Stadium, Mercedes-Benz Stadium, U.S. Bank Stadium, Lucas Oil Stadium, State Farm Stadium, the practice facility, Hard Rock Stadium, Gillette Stadium, Lambeau Field, EverBank Stadium, the modern stadium boards
            ProductCategory.SCOREBUG_PRESENTATION: (11, 8, 0, 0, 0, 3, 0),  # beta 76: + ESPN presentation marks, wipes and boards, kick meter
            ProductCategory.MENUS_UI: (10, 5, 2, 0, 0, 3, 0),  # beta 76: + custom intro video, historic teams in Quick Game
            ProductCategory.CRIB: (2, 2, 0, 0, 0, 0, 0),
            ProductCategory.AUDIO: (8, 7, 0, 1, 0, 0, 0),
            ProductCategory.SLIDERS_GAMEPLAY: (56, 48, 5, 0, 0, 0, 3),  # b81 line play: + charged rush, tackles' reach; b780-mem1: + intro auto-skip; b780-cv5: + speed separation; b77-vp2: + automatic CPU coach profiles
            ProductCategory.PLAYBOOKS_PLAYS: (5, 5, 0, 0, 0, 0, 0),
            ProductCategory.TEXTURES: (1, 1, 0, 0, 0, 0, 0),
        }
        for category, values in expected.items():
            with self.subTest(category=category.value):
                counts = catalog.section(category).counts
                self.assertEqual(
                    (
                        counts.total,
                        counts.editable,
                        counts.preview,
                        counts.export_only,
                        counts.coming_soon,
                        counts.evidence,
                        counts.research,
                    ),
                    values,
                )
        self.assertEqual(
            (
                catalog.counts.total,
                catalog.counts.editable,
                catalog.counts.preview,
                catalog.counts.export_only,
                catalog.counts.coming_soon,
                catalog.counts.evidence,
                catalog.counts.research,
            ),
            (153, 130, 9, 1, 0, 10, 3),  # b81 line play: + charged rush, tackles' reach; b780-mem1: + intro auto-skip; b780-cv5: + speed separation; beta 77 f5: + honors page; beta 77 v1: + modern goalposts; beta 76: + custom intro video, ESPN presentation marks (2026), wipes and boards, historic teams in Quick Game, MetLife, 25 more moments (m1), 128 MB memory (k1), kickoff return blocking (vb3), 2026 venue art, the MetLife model (u5), SoFi Stadium (u6), Highmark Stadium (st), Modern playing surfaces (tf), beta 76 km: + kick meter, modern helmets (hm), beta 76: pf: + the practice facility, Hard Rock, Gillette, Lambeau and EverBank (st4), st5: + the modern stadium boards, b77-f4: + letter grades in Franchise
        )

    def test_ambiguous_stadium_surface_and_team_identity_are_explicit(self) -> None:
        catalog = build_nfl2k5_product_catalog(self.registry)
        field_art = catalog.binding("nfl2k5.stadiums.create_team_field_art")
        geometry = catalog.binding("nfl2k5.stadiums.geometry")
        team_identity = catalog.section(ProductCategory.TEAM_IDENTITY)

        self.assertEqual(
            field_art.category, ProductCategory.FIELD_ART_CREATE_TEAM
        )
        self.assertEqual(geometry.category, ProductCategory.STADIUMS)
        self.assertEqual(team_identity.counts.total, 0)
        self.assertEqual(
            team_identity.related_capability_ids,
            ("nfl2k5.uniforms.all_visual",),
        )
        self.assertIn("team_identity", team_identity.findings_notes[0])

    def test_crib_capability_is_owned_only_by_the_crib(self) -> None:
        catalog = build_nfl2k5_product_catalog(self.registry)
        crib = catalog.binding("nfl2k5.crib.assets")
        roster_ids = {
            binding.capability_id
            for binding in catalog.section(
                ProductCategory.ROSTERS_PLAYERS
            ).capabilities
        }

        self.assertEqual(crib.category, ProductCategory.CRIB)
        self.assertEqual(crib.status, ProductStatus.EDITABLE)
        self.assertNotIn(crib.capability_id, roster_ids)

    def test_findings_hooks_add_normalized_deduplicated_notes_only(self) -> None:
        seen: list[FindingsContext] = []

        def first(context: FindingsContext):
            seen.append(context)
            if context.capability.capability_id == "nfl2k5.audio.audo_wav":
                return "  850   AUDO records mapped  "
            return None

        def second(context: FindingsContext):
            if context.capability.capability_id == "nfl2k5.audio.audo_wav":
                return ("850 AUDO records mapped", "Export stays local")
            return ()

        catalog = build_nfl2k5_product_catalog(
            self.registry, findings_note_hooks=(first, second)
        )
        binding = catalog.binding("nfl2k5.audio.audo_wav")

        self.assertEqual(len(seen), 153)  # b81 line play: + charged rush, tackles' reach; b780-mem1: + intro auto-skip; b780-cv5: + speed separation; beta 77 (f5: + honors page; v1: + modern goalposts); beta 76 (km: + kick meter), pf: + the practice facility), st4: + Hard Rock, Gillette, Lambeau and EverBank, st5: + the modern stadium boards; b77-f4: + letter grades
        self.assertEqual(
            binding.findings_notes,
            ("850 AUDO records mapped", "Export stays local"),
        )
        self.assertEqual(binding.status, ProductStatus.EXPORT_ONLY)

    def test_findings_hooks_reject_non_string_notes(self) -> None:
        def invalid(_context: FindingsContext):
            return ("valid", 7)

        with self.assertRaisesRegex(ProductCatalogError, "must return strings"):
            build_nfl2k5_product_catalog(
                self.registry,
                findings_note_hooks=(invalid,),
            )

    def test_streaming_audio_blocker_preserves_complete_research_boundary(self) -> None:
        required = (
            "Recover external music/commentary cue identities and directories, "
            "loop points, gain, pan, priority, and runtime routing before semantic "
            "presets or any whole-bank repacker."
        )
        stale = (
            "Recover external music/commentary bank codecs, cue directories, "
            "loop points, gain, pan, priority, and rebuild rules before any bank "
            "writer."
        )
        menu_back = self.registry.get("nfl2k5.audio.menu_back_wav")
        all_portme = tuple(
            note
            for capability in self.registry.capabilities
            for note in capability.raw["portme"]
        )

        self.assertIn(required, menu_back.raw["portme"])
        self.assertEqual(all_portme.count(required), 1)
        self.assertNotIn(stale, all_portme)


if __name__ == "__main__":
    unittest.main()
