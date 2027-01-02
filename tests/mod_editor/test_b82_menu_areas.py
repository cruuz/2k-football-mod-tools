"""The areas of the menus (nfl2k5_menu_areas): one list, one build option each, off by default, whole or not at all."""
import dataclasses
import inspect
import os
from pathlib import Path
import unittest
from unittest import mock

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_build_settings as settings
from mod_editor.core import nfl2k5_console_memory as memory
from mod_editor.core import nfl2k5_menu_areas as areas
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_project_check as project
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

#: a finished executable of the 128 MB, 16:9 build without the areas
XBE = os.environ.get("MENU_AREAS_XBE")


class List(unittest.TestCase):
    def test_every_place_that_lists_the_options_knows_every_area(self):
        self.assertEqual(mod_build.MENU_AREAS, areas.KEYS)
        left_out = {key for _text, keys in memory.LITE_LEAVES_OUT for key in keys}
        for area in areas.AREAS:
            with self.subTest(area.key):
                self.assertIs(getattr(mod_build.BuildPlan("a", "b"), area.key), False)
                self.assertNotIn(area.key, mod_build.OPTIONAL_STEPS)      # never left out: it is on the disc or there is no disc
                self.assertIn(area.key, settings.FEATURE_KEYS)
                self.assertIn(area.key, inspect.getsource(build_steps))
                self.assertIn(area.key, project.OPTION_LABELS)
                self.assertIn(area.key, left_out)
                self.assertIn(area.key, budget.REQUIRES_128)

    def test_on_in_the_recommended_128_mb_build_only(self):
        """mod_build.MENUS_ON is the one list: Experimental has exactly these, Basic, Advanced and every 64 MB build none of them."""
        menus = ("menu_look", "field_message_look", "player_marker_look", "audible_panel_look", *areas.KEYS, "trade_slots", "new_league_settings")
        self.assertLessEqual(set(mod_build.MENUS_ON), set(menus))
        self.assertEqual(len(mod_build.MENUS_ON), len(set(mod_build.MENUS_ON)))
        self.assertTrue("trade_slots" not in mod_build.MENUS_ON or "roster_table" in mod_build.MENUS_ON)
        for name, preset in mod_build.PRESETS.items():
            on = set(mod_build.MENUS_ON) if name == "softdrink_experimental" else set()
            self.assertEqual({key for key in menus if preset[key]}, on, name)
            small = mod_build.apply_preset(mod_build.BuildPlan("a", "b", console_memory=64), name)
            self.assertEqual([key for key in (*menus, "main_menu_film") if getattr(small, key)], [], name)

    def test_the_order_is_the_allocators(self):
        mine = tuple(dict.fromkeys(row[0] for row in areas.REQUESTS))
        first = space.LATE_OWNERS.index(mine[0])
        after = space.LATE_OWNERS[first:]
        self.assertEqual(tuple(o for o in after if o in mine), mine)
        self.assertEqual([o for o in after if o not in mine], ["audible_look", "nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
                                                                         "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool"])
        source = inspect.getsource(mod_build)
        order = [source.index(text) for text in ("    _menu_areas_preflight(plan, source", "    _apply_broadcast_look(plan, target", "    _apply_menu_areas(plan, target",
                                                 "    _apply_new_league(plan, target")]
        self.assertEqual(order, sorted(order))


class Step(unittest.TestCase):
    def _step(self, wide=True, disc=True, state=("retail", "applied"), fault=None, men="applied", **options):
        plan = mod_build.BuildPlan("a", "b", **{"console_memory": 128, **options})
        receipt, written, states = {"steps": [], "result": {}}, [], iter(state * len(areas.KEYS))

        def put(payload, key):
            if fault:
                raise ValueError(fault)
            return payload + key.encode(), {"state": "applied"}

        sides = [mock.patch.object(area.module, "apply_to_image", return_value={}) for area in areas.AREAS if hasattr(area.module, "apply_to_image")]
        sides.append(mock.patch.object(areas.helmets, "apply_to_image", return_value={}))      # the shared helmet pictures
        sides.append(mock.patch.object(areas.manual, "apply_to_image", return_value={}))       # the Game Manual and the player trophies
        sides.append(mock.patch.object(areas.trophies, "install", return_value={"status": men}))
        with mock.patch.object(areas, "apply_xbe", put), mock.patch.object(areas, "status", side_effect=lambda *_a: next(states)), \
                mock.patch.object(areas, "_archive", mock.MagicMock()), mock.patch.object(areas, "_small_mark", return_value=[]), \
                mock.patch.object(mod_build, "_xbe_bytes", return_value=b"XBEH"), \
                mock.patch.object(mod_build, "_write_xbe_bytes", side_effect=lambda _t, data: written.append(data)), \
                mock.patch.object(mod_build, "_broadcast_wide", return_value=wide), \
                mock.patch.object(mod_build.tt, "is_disc_image", return_value=disc):
            for side in sides:
                side.start()
            try:
                with build_steps.track(lambda *_a: None) as session:
                    mod_build._apply_menu_areas(plan, Path("out.iso"), Path("in.iso"), receipt, session.progress)
            except ValueError as exc:
                return str(exc), receipt, written
            finally:
                for side in sides:
                    side.stop()
        return None, receipt, written

    def test_nothing_is_written_without_an_option(self):
        self.assertEqual(self._step(), (None, {"steps": [], "result": {}}, []))

    def test_each_alone_and_all_in_their_order(self):
        for key in areas.KEYS:
            error, receipt, written = self._step(**{key: True})
            self.assertEqual((error, receipt["result"], len(written)), (None, {key: "applied"}, int(areas.BY_KEY[key].program)))
        error, receipt, _written = self._step(**dict.fromkeys(areas.KEYS, True))
        self.assertEqual((error, tuple(receipt["result"]), tuple(row["step"] for row in receipt["steps"])), (None, areas.KEYS, areas.KEYS))

    def test_64_mb_the_4_3_picture_and_a_program_file_are_refused(self):
        for key in areas.KEYS:
            for changes, words in (({"console_memory": 64}, "128 MB"), ({"wide": False}, "16:9"), ({"disc": False}, "disc image")):
                error, receipt, written = self._step(**{key: True}, **changes)
                self.assertIn(words, error)
                self.assertIn("No disc was made.", error)
                self.assertEqual((written, receipt["steps"]), ([], []))

    def test_a_fault_or_a_bad_read_back_stops_the_build(self):
        for key in areas.KEYS:
            if areas.BY_KEY[key].program:
                self.assertIn("not as expected", self._step(fault="the page is not as expected", **{key: True})[0])
            self.assertIn("read back", self._step(state=("retail", "mixed"), **{key: True})[0])
            self.assertIn("other changes", self._step(state=("foreign",), **{key: True})[0])

    def test_a_release_build_stops_when_a_man_of_the_player_trophies_is_gone(self):
        self.assertEqual(self._step(men="left_out", profile_pages=True)[0], None)
        with mock.patch.object(build_steps, "strict", return_value=True):
            self.assertIn("not on the finished roster", self._step(men="left_out", profile_pages=True)[0])
            self.assertEqual(self._step(profile_pages=True)[0], None)

    def test_a_foreign_source_is_refused_before_any_write(self):
        for key in areas.KEYS:
            plan = dataclasses.replace(mod_build.BuildPlan("a", "b", console_memory=128, k128_memory=True, widescreen=True), **{key: True})
            with mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), mock.patch.object(mod_build, "_xbe_bytes", return_value=b"XBEH"), \
                    mock.patch.object(areas, "status", return_value="foreign"), self.assertRaisesRegex(ValueError, "other changes in the same places"):
                mod_build._menu_areas_preflight(plan, Path("in.iso"), lambda *_a: None)

    def test_what_the_menus_need_is_asked_before_any_write(self):
        """12/25: with the Advanced preset, which leaves the 128 MB start-up off, a build stopped at the player card after most of its steps."""
        from mod_editor.core import nfl2k5_k128 as k128, nfl2k5_widescreen as wide
        right = dict(console_memory=128, k128_memory=True, widescreen=True)
        cases = (({}, None), ({"console_memory": 64}, "Full version"), ({"k128_memory": False}, "128 MB memory"), ({"widescreen": False}, "16:9"))
        for key in ("menu_look", *areas.KEYS):
            for change, words in cases:
                plan = mod_build.BuildPlan("a", "b", **{**right, **change, key: True})
                for state in ("retail", "applied"):      # an option the source already has counts
                    with mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), \
                            mock.patch.object(mod_build, "_xbe_bytes", return_value=b"XBEH"), \
                            mock.patch.object(areas, "status", return_value="retail"), \
                            mock.patch.object(k128, "status", return_value=state), mock.patch.object(wide, "status", return_value=state):
                        if words is None or state == "applied" and "console_memory" not in change:
                            mod_build._menu_areas_preflight(plan, Path("in.iso"), lambda *_a: None)
                            continue
                        with self.assertRaisesRegex(ValueError, words + ".*No disc was made"):
                            mod_build._menu_areas_preflight(plan, Path("in.iso"), lambda *_a: None)
        mod_build._menu_areas_preflight(mod_build.BuildPlan("a", "b"), Path("in.iso"), lambda *_a: None)      # nothing chosen, nothing asked


@unittest.skipUnless(XBE and os.path.exists(XBE), "needs MENU_AREAS_XBE, a finished 128 MB executable")
class Program(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = Path(XBE).read_bytes()

    def test_the_films_condition_stands_with_the_new_trophy_room(self):
        from mod_editor.core import nfl2k5_crib_reclaim as crib, nfl2k5_profile_pages as profile
        self.assertEqual(dict(crib.LATER), profile.OLD_TITLE)
        cut = crib.apply(self.before)[0]
        self.assertEqual(crib.status(areas.apply_xbe(cut, "profile_pages")[0]), "applied")

    def _game(self, payload):
        image = XbeImage(payload)
        return {s.start: image.read(s.start, s.raw_size) for s in image.sections if s.start < space.CODE_VA}

    def test_each_alone_changes_only_its_own_places_and_the_view_beneath_is_the_old_program(self):
        game = self._game(self.before)
        for area in areas.AREAS:
            if not area.program:
                continue
            with self.subTest(area.key):
                built, _receipt = areas.apply_xbe(self.before, area.key)
                self.assertEqual(area.module.status(built), "applied")
                image, rows = XbeImage(built), areas.places(built, area.key)
                self.assertTrue(rows)
                for va, _old, new in rows:
                    self.assertEqual(image.read(va, len(new)), new, hex(va))
                if area.key != "loading_show":            # its camera is a change of its own, proven in its own test
                    self.assertEqual(self._game(areas.underlying_view(built)), game)

    def test_all_together_and_the_other_owners_still_know_themselves(self):
        from mod_editor.core import (nfl2k5_champions, nfl2k5_defensive_try, nfl2k5_depth_locks, nfl2k5_franchise_autosave, nfl2k5_hback, nfl2k5_honors,
                                     nfl2k5_music_playlist, nfl2k5_my_career, nfl2k5_my_career_home, nfl2k5_my_career_mode, nfl2k5_pass_rush_stats,
                                     nfl2k5_player_star, nfl2k5_position_pools, nfl2k5_practice_squad_screen, nfl2k5_standings_records)
        owners = (nfl2k5_champions, nfl2k5_defensive_try, nfl2k5_depth_locks, nfl2k5_franchise_autosave, nfl2k5_hback, nfl2k5_honors, nfl2k5_music_playlist,
                  nfl2k5_my_career, nfl2k5_my_career_home, nfl2k5_my_career_mode, nfl2k5_pass_rush_stats, nfl2k5_player_star, nfl2k5_position_pools,
                  nfl2k5_practice_squad_screen, nfl2k5_standings_records)
        payload, was = self.before, {m.__name__: m.status(self.before) for m in owners}
        for area in areas.AREAS:
            if area.program:
                payload, _receipt = areas.apply_xbe(payload, area.key)
        self.assertEqual({a.key: a.module.status(payload) for a in areas.AREAS if a.program}, {a.key: "applied" for a in areas.AREAS if a.program})
        self.assertEqual({m.__name__: m.status(payload) for m in owners}, was)


def final_reads():
    """[(module, function)] of the build's last step that read the finished program alone, taken from mod_build itself, so a new
    check is on the list the day it is written."""
    import re
    text = Path(mod_build.__file__).read_text(encoding="utf-8")
    start = text.index('_step("final_checks")', text.index("_apply_new_league(plan, target, receipt, progress)"))
    end = start + re.search(r"\n(?:def|class) ", text[start:]).start()
    local = {short: name for short, name in re.findall(r'(\w+) = _core_module\("(\w+)"\)', text[:end])}
    text = text[start:end]
    local.update((short, name) for name, short in re.findall(r"from \. import (nfl2k5_\w+) as (\w+)", text))
    rows = re.findall(r'(?:_core_module\(\s*"(\w+)"\)|\b(\w+))\.(\w+)\(\s*_xbe_bytes\(target\)', text)
    found = {(module or local.get(short, short), name) for module, short, name in rows}
    return sorted((module, name) for module, name in found if module.startswith("nfl2k5_"))


@unittest.skipUnless(XBE and os.path.exists(XBE), "needs MENU_AREAS_XBE, a finished 128 MB executable")
class FinalChecks(unittest.TestCase):
    """12/24: with NFL Moments on, the 2-Minute Drill's own check refused the finished disc after two and a half hours. Every check of the
    last step has to say of the program with the menus what it said before them: with all areas, and with each one alone."""

    @classmethod
    def setUpClass(cls):
        cls.before = Path(XBE).read_bytes()
        cls.reads = [(name, call) for name, call in final_reads() if name not in ("nfl2k5_new_league", "nfl2k5_trade_slots")]
        cls.was = cls._read(cls.before)

    @classmethod
    def _read(cls, payload):
        from importlib import import_module
        out = {}
        for name, call in cls.reads:
            try:
                out[name, call] = getattr(import_module("mod_editor.core." + name), call)(payload)
            except (TypeError, KeyError) as exc:
                out[name, call] = type(exc).__name__                     # not on this program, or a call with more to say
            except (ValueError, RuntimeError, IndexError) as exc:
                out[name, call] = f"{type(exc).__name__}: {exc}"
        return out

    def _same(self, payload, what):
        now = self._read(payload)
        self.assertEqual({key: (self.was[key], now[key]) for key in now if now[key] != self.was[key]
                          and self.was[key] != "foreign"}, {}, what)     # a check that knew nothing here before may know it now

    def test_the_list_is_read_from_the_build(self):
        self.assertGreater(len(self.reads), 60)
        self.assertIn(("nfl2k5_two_minute_drill", "verify"), self.reads)
        self.assertIn(("nfl2k5_backfield_cards", "status"), self.reads)

    def test_with_every_area(self):
        payload = self.before
        for area in areas.AREAS:
            if area.program:
                payload, _receipt = areas.apply_xbe(payload, area.key)
        self._same(payload, "all")

    def test_with_each_area_alone(self):
        for area in areas.AREAS:
            if area.program:
                with self.subTest(area.key):
                    self._same(areas.apply_xbe(self.before, area.key)[0], area.key)


if __name__ == "__main__":
    unittest.main()
