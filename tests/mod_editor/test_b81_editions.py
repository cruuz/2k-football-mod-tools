"""b81: the two editions, Full (128 MB) and LITE (64 MB): the text says what LITE leaves out, and a suggested name shows the edition."""
from __future__ import annotations

import dataclasses
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_console_memory as cm

ROOT = Path(__file__).resolve().parents[2]


class LeavesOutTests(unittest.TestCase):
    named = {key for _text, keys in cm.LITE_LEAVES_OUT for key in keys}

    def test_every_locked_option_is_named_and_nothing_else(self):
        # what the 64 MB build can carry but the edition leaves off, too: the untested ones and the switched off officials
        # (b82: and the Crib movie cut, which Experimental takes only for the film of the main menu)
        chosen_off = set(cm.UNTESTED_64) | {"modern_officials", "stadium_sound_songs", "name_small_c", "crib_reclaim"}
        self.assertEqual(self.named - chosen_off, set(cm.requires_128()))
        self.assertLessEqual(self.named, {field.name for field in dataclasses.fields(mod_build.BuildPlan)})

    def test_whatever_a_preset_loses_at_64_mb_is_named(self):
        for name in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
            full, lite = (mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=size), name) for size in (128, 64))
            lost = {f.name for f in dataclasses.fields(full) if getattr(full, f.name) != getattr(lite, f.name)} - {"console_memory"}
            self.assertEqual(lost - self.named, set(), name)

    def test_the_note_and_the_help_page_carry_the_whole_list(self):
        faq = (ROOT / "docs/mod_editor/2k5_mod_studio_faq.md").read_text(encoding="utf-8")
        for text, _keys in cm.LITE_LEAVES_OUT:
            self.assertIn(text, cm.NOTE_64)
            self.assertIn("- " + text + "\n", faq)

    #: What the LITE pack leaves off by choice: the FAQ's words, with the options behind them.
    pack_keeps_off = {
        "3D heads": ("player_heads_bank", "prospect_heads_bank"), "hairstyles": ("hair_styles",),
        "MyCareer": ("my_career", "my_career_home", "module_loader"), "career stars": ("star_career",),
        "score bar": ("scorebug", "scorebug_runtime"), "kick meter": ("kick_meter_2026",),
        "historic teams in Quick Game": ("classic_teams", "historic_rosters_2026", "historic_stock_books", "historic_teams_quick_game"),
        "26 added NFL Moments": ("espn25_more_moments", "espn25_named_previews", "espn25_era_rules"),
        "new kickoff": ("dynamic_kickoff",), "two-point returns": ("defensive_try",), "winning the toss": ("coin_defer",),
        "accelerated clock": ("accelerated_clock",), "clock management": ("cpu_clock2", "decided_clock"),
        "coverage rules": ("coverage_trail", "coverage_hitch_brake", "deep_zone_bail", "deep_zone_facing", "zone_drop_cap"),
        "QB spy": ("qb_spy",), "screen pass timing": ("screen_hooks",), "coach profiles": ("coach_ai",),
        "momentum": ("momentum", "momentum_collisions", "momentum_collision_level", "momentum_contact"),
        "Auto Save": ("franchise_autosave",), "Edit Player": ("franchise_edit_player",),
        "weekly preparation": ("weekly_prep", "weekly_prep_cpu", "weekly_prep_remember"),
        "Player Progress": ("player_progress", "player_progress_visible"), "history screen": ("history_screen",),
        "honors page": ("honors_page",), "standings records": ("standings_records",), "pass rush stats": ("pass_rush_stats",),
        "team ratings": ("team_ratings",), "simulated games": ("sim_realism", "sim_rb_injuries"), "cameras": ("camera",),
        "82 stadiums": ("all_stadiums",), "goalposts": ("modern_goalposts",),
        "clock digits": ("modern_clock_led",), "practice field": ("modern_practice_field_team_logo",),
        "jersey numbers sized per team": ("team_number_scale",), "depth chart rows": ("depth_chart_rows",), "play art": ("play_art_routes",),
        "audibles": ("audible_legend",)}

    def test_what_the_lite_pack_leaves_off_by_choice_is_in_the_help_page(self):
        # the recommended 64 MB set has the pack's switches; the head folders come with the Full pack only
        from mod_editor.core import nfl2k5_memory_budget as budget
        full = mod_build.apply_preset(mod_build.BuildPlan("s", "t"), "softdrink_experimental")
        profile = budget.recommended_64_profile()
        off = {key for key, value in profile.items() if not value and getattr(full, key)}
        listed = {key for keys in self.pack_keeps_off.values() for key in keys}
        # the first removes an unfinished screen; the second comes back with season_cap, which LITE has
        silent = {"practice_squad_screen", "calendar_engine"}
        self.assertEqual(off - self.named - listed - silent, set())
        faq = (ROOT / "docs/mod_editor/2k5_mod_studio_faq.md").read_text(encoding="utf-8")
        part = faq.split("The LITE pack also keeps these off", 1)[1].split("\n## ", 1)[0]
        for words in self.pack_keeps_off:
            self.assertIn(words, part)

    def test_nothing_claims_a_test_on_android_or_a_console(self):
        for text in (cm.NOTE_64, cm.HELP_TEXT, cm.NEXT_STEPS_64, cm.SHARE_NOTE):
            self.assertIn("we have not tested it on a real Xbox or on Android", text)


class NameTests(unittest.TestCase):
    def test_a_suggested_name_carries_the_edition(self):
        from mod_editor.gui.ux_text import suggest_copy_name
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "ESPN NFL 2K5 (USA).iso"
            for size, name in ((128, "ESPN NFL 2K5 (USA) (modded).xiso.iso"), (64, "ESPN NFL 2K5 (USA) (modded)_LITE_64MB.xiso.iso")):
                self.assertEqual(Path(suggest_copy_name(source, edition=cm.FILE_NAME_ENDING[size])).name, name)
            (Path(folder) / "ESPN NFL 2K5 (USA) (modded)_LITE_64MB.xiso.iso").touch()
            self.assertEqual(Path(suggest_copy_name(source, edition="_LITE_64MB")).name, "ESPN NFL 2K5 (USA) (modded 2)_LITE_64MB.xiso.iso")


if __name__ == "__main__":
    unittest.main()
