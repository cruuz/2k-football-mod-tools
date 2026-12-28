"""Empty player places for NFL Moments and historic games (12/25).

An NFL Moment or a historic game loads two team files of 53 men into empty records of the main roster. A 64 MB disc had
47 of them left after the roster refresh: the game refused both files and read on from nothing. The build now counts the
places after the last step that signs players, adds the missing ones and stops when it cannot.

NFL2K5_FINISHED_DISC names a finished disc (128 or 64 MB, read only): its own program opens every Moment it has and,
where historic teams are in Quick Game, two of them. NFL2K5_B81_STANDARD_SOURCES / NFL2K5_B81_LITE_SOURCES name the
release recipe folders, NFL2K5_RETAIL_XISO the original disc.
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor"), str(ROOT / "tools")]

from mod_editor.core import build_steps, mod_build  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_spare_capacity as spare  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "") or "missing")
DISC = Path(os.environ.get("NFL2K5_FINISHED_DISC", "") or "missing")
SOURCES = {128: os.environ.get("NFL2K5_B81_STANDARD_SOURCES", ""), 64: os.environ.get("NFL2K5_B81_LITE_SOURCES", "")}
HEAD = rr.RESOURCE_HEADER_SIZE


class Disc:
    """The one roster entry of a disc, in memory."""

    def __init__(self, resource):
        self.data, self.writes = bytes(resource), 0

    @contextmanager
    def __call__(self, _path, writable=False):
        yield self

    def read(self, _offset, _size):
        return self.data

    def write(self, _offset, data):
        self.data, self.writes = bytes(data), self.writes + 1
        return len(data)

    def run(self, quick=False):
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(rr, "_outer_image", lambda: self), \
                mock.patch.object(rr, "_entry", lambda _a: SimpleNamespace(virtual_offset=0, size=len(self.data))):
            mod_build._apply_import_places(SimpleNamespace(historic_teams_quick_game=quick), "disc", receipt, lambda *_a: None)
        return receipt.get("import_places")


class GuardTests(unittest.TestCase):
    """The build's step with a stand-in roster: enough places, too few, and too few with no room for more."""

    def step(self, have, restored=None, quick=False):
        disc = Disc(bytes(HEAD) + b"old")

        def count(body):
            return have if body == b"old" else restored

        def restore(_body, *, floor):
            if restored is None:
                raise ValueError("no unused name space")
            return b"new", {"added_records": restored - have}
        with mock.patch.object(rr, "resource_status", lambda _r: "edited"), \
                mock.patch.object(spare, "import_vacancies", count), mock.patch.object(spare, "restore_import_floor", restore):
            return disc, disc.run(quick)

    def test_enough_places_write_nothing(self):
        disc, found = self.step(spare.IMPORT_FLOOR)
        self.assertEqual((disc.writes, found), (0, {"places": 106, "needed": 106, "added": 0}))

    def test_missing_places_are_added(self):
        disc, found = self.step(47, 116)
        self.assertEqual((disc.writes, disc.data[HEAD:], found), (1, b"new", {"places": 116, "needed": 106, "added": 69}))

    def test_season_squads_in_quick_game_need_110_places(self):
        """The largest season squad has 55 men."""
        self.assertEqual(self.step(106, 116, quick=True)[1], {"places": 116, "needed": 110, "added": 10})
        self.assertEqual(self.step(110, quick=True)[1], {"places": 110, "needed": 110, "added": 0})

    def test_a_disc_without_a_readable_roster_is_named_not_passed(self):
        disc = Disc(b"")
        with mock.patch.object(rr, "resource_status", lambda _r: "foreign"):
            found = disc.run()
        self.assertEqual((disc.writes, found["places"], found["reason"]), (0, None, "main roster: foreign"))

    def test_a_roster_with_no_room_stops_the_build_with_one_plain_sentence(self):
        for restored in (None, 80):
            with self.subTest(restored=restored), self.assertRaises(ValueError) as caught:
                self.step(47, restored)
            text = str(caught.exception)
            self.assertIn("NFL Moment or a historic game needs 106", text)
            self.assertIn("Use roster edits with fewer new players", text)

    def test_the_step_follows_every_roster_writer_and_has_a_name(self):
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        place = source.index("        _apply_import_places(plan, target, receipt, progress)\n")
        for writer in ("    _apply_roster_refresh(plan, target, receipt, progress)\n", ".apply_final_ratings_image(target",
                       "    _apply_draft_pick_ownership(plan, target, receipt, progress)\n",
                       "    _apply_hback_roles(plan, target, receipt, progress)\n"):
            self.assertLess(source.rindex(writer), place, writer)
        self.assertIn("import_places", build_steps.STEP_LABELS)


@unittest.skipUnless(RETAIL.is_file(), "NFL2K5_RETAIL_XISO (the original disc) is not set")
class RosterTests(unittest.TestCase):
    """Real rosters: the original one (Basic and the presets without roster edits), and the release documents."""

    @classmethod
    def setUpClass(cls):
        with rr._outer_image()(RETAIL) as archive:
            entry = rr._entry(archive)
            cls.retail = archive.read(entry.virtual_offset, entry.size)

    def disc(self, body):
        return Disc(self.retail[:HEAD] + body)

    def test_the_original_roster_is_left_alone(self):
        disc = Disc(self.retail)
        self.assertEqual(disc.run(), {"places": 155, "needed": 106, "added": 0})
        self.assertEqual(disc.data, self.retail)

    def test_the_presets_bring_no_roster_edits_of_their_own(self):
        for name, plan in mod_build.PRESETS.items():
            self.assertFalse(plan.get("roster_edits"), name)

    def test_own_new_players_on_the_original_roster_stop_the_build_when_too_many(self):
        """A user's own men take empty records too; the original roster has no room for more of them."""
        doc = rr.load_body(self.retail[HEAD:])
        blanks = [p for p in doc.by_pool("primary") if self.retail[HEAD + p.offset + 8] & 5 == 1 and p.group == "pool"]
        for used, stops in ((49, False), (50, True)):
            body = bytearray(self.retail[HEAD:])
            for player in blanks[:used]:
                body[player.offset + 8] |= 4
            disc = self.disc(bytes(body))
            if stops:
                with self.assertRaises(ValueError) as caught:
                    disc.run()
                self.assertIn("leaves only 105 empty player places", str(caught.exception))
                self.assertEqual(disc.writes, 0)
            else:
                self.assertEqual(disc.run()["places"], 106)

    def release(self, edition):
        folder = Path(SOURCES[edition] or "missing")
        if not (folder / "recipe.json").is_file():
            self.skipTest(f"the {edition} MB release recipe folder is not set")
        names = [p for p in (folder / "assets/files").glob("*_roster-edits-*.json")]
        self.assertEqual(len(names), 1)
        return json.loads(names[0].read_text(encoding="utf-8"))

    def release_body(self, edition):
        from tools.franchise_economy import release_contracts as rc
        with mock.patch.object(rc, "RETAIL", RETAIL):
            return rc.written_body(self.release(edition), edition)

    def test_the_release_rosters_have_the_places_after_every_signing(self):
        for edition in (64, 128):
            with self.subTest(edition=edition):
                disc = self.disc(self.release_body(edition))
                found = disc.run()
                self.assertGreaterEqual(found["places"], 106)
                self.assertGreaterEqual(spare.import_vacancies(disc.data[HEAD:]), 106)
                again = Disc(disc.data)
                self.assertEqual(again.run()["added"], 0)
                self.assertEqual(again.writes, 0)

    def test_a_64_mb_refresh_asks_for_the_places_without_the_moment_options(self):
        seen = {}
        document = {"free_agent_capacity": {"records": 612}, "roster_refresh": {"players": []}}
        plan = mod_build.BuildPlan("s", "t", console_memory=64, roster_edits=__file__, position_pools=True)
        from mod_editor.core import nfl2k5_console_memory as memory
        with mock.patch.object(mod_build, "_roster_fit_applies", lambda _p: True), \
                mock.patch.object(rr, "read_edits", lambda _p: document), \
                mock.patch.object(rr, "load_image", lambda _p: SimpleNamespace(to_body=lambda: b"")), \
                mock.patch.object(memory, "fit_roster_edits", lambda d, b, **k: (d, {})), \
                mock.patch.object(memory, "roster_fit_note", lambda r: "fit"), \
                mock.patch.object(rr, "apply", lambda t, d, **k: seen.update(d) or {}):
            mod_build._apply_roster_refresh(plan, "disc", {"steps": []}, lambda *_a: None)
        self.assertIs(seen["restore_import_floor"], True)


@unittest.skipUnless(DISC.is_file(), "NFL2K5_FINISHED_DISC (a finished 128 or 64 MB disc) is not set")
class FinishedDiscTests(unittest.TestCase):
    """The finished disc's own program and files, bounded and offline; nothing is written."""

    @classmethod
    def setUpClass(cls):
        try:
            from nfl2k5_espn25_in_game import evidence
        except ImportError as exc:
            raise unittest.SkipTest(f"Unicorn unavailable: {exc}")
        from mod_editor.core import nfl2k5_espn25_rosters as rosters
        cls.payload = rosters.read_xbe(DISC)
        cls.evidence = evidence(DISC)

    def test_the_disc_has_the_places_for_two_teams(self):
        self.assertGreaterEqual(spare.import_vacancies(self.evidence[0][5][HEAD:]), spare.IMPORT_FLOOR)

    def test_every_moment_opens_with_two_different_full_teams(self):
        from mod_editor.core import nfl2k5_espn25_more_moments as mm
        if mm.status(self.payload) == "applied":
            from test_b775_moment_import_floor import native_select
            rows, found = range(1, len(mm.display_order(mm.Data.load())) + 1), {}
            for at in range(0, len(rows), 25):      # the harness allows 100 archive events per machine
                found.update(native_select(DISC, self.evidence[0][5], rows[at:at + 25]))
        else:
            from nfl2k5_espn25_in_game import LiveCPU
            cpu, found = LiveCPU(self.payload, *self.evidence), {}
            for row in range(25):
                before = len(cpu.imports)
                cpu.select(row)
                sides = cpu.selected()
                found[row] = ([i["result"] for i in cpu.imports[before:]], sides["away"]["name"], sides["home"]["name"])
                cpu.run(0x20C3C0)
        self.assertIn(len(found), (25, 51))
        for row, (imports, away, home) in found.items():
            with self.subTest(moment=row):
                self.assertEqual(imports, [1, 1])
                self.assertNotEqual(away, home)
        print(f"{len(found)} NFL Moments opened with two teams")

    def test_the_largest_historic_season_squads_meet_in_quick_game(self):
        """Quick Game loads the season squads (33 to 55 men); the two largest one after the other must both fit."""
        from mod_editor.core import nfl2k5_historic_teams_quick_game as quick
        if quick.status(self.payload) != "applied":
            self.skipTest("this disc has no historic teams in Quick Game (they are open in the 128 MB edition only)")
        import nfl2k5_historic_quick_game_native as native
        with mock.patch("tests.nfl2k5_retail_fixtures.require_nfl_retail_packs", lambda _s: None):
            resources, context, ids = native.disc_evidence(DISC)
        men = {d["filename"]: len(rr.RosterDocument(resources[d["season_outer"]][HEAD:]).players)
               for d in context["descriptors"] if "season_outer" in d}
        self.assertEqual(max(men.values()), mod_build.LARGEST_SEASON_SQUAD)
        largest = max(men, key=men.get)
        cpu = native.TeamSelectCPU(self.payload, resources, context, ids)
        cpu.team_select(cpu.last_resident(), cpu.last_resident())
        for side in ("home", "away"):
            for steps in range(len(men) + 40):
                if steps and steps % 40 == 0:
                    cpu.events.clear()              # the harness' own budget of archive events
                step = cpu.press(side, +1)
                if [n.removeprefix("HTS-") for n in step["loaded"]] == [largest]:
                    break
            else:
                self.fail(f"{largest} never came up for the {side} side")
        self.assertEqual((step["home"]["players"], step["away"]["players"]), (men[largest],) * 2)
        self.assertNotEqual(step["home"]["index"], step["away"]["index"])
        self.assertEqual(step["pool"]["used"], 2 * men[largest])
        self.assertGreaterEqual(step["pool"]["records"], 2 * mod_build.LARGEST_SEASON_SQUAD)


if __name__ == "__main__":
    unittest.main()
