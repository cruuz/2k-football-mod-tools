"""b81 (12/22): Majestic 13's light tables are the last allocation of a build. The address-table regeneration of 75957ed93
stopped at "During CPU kicker range: appending the owner would move an existing allocation": the venue's step had placed
them before the kicker range, the fourth-down field goal and the simulated-outcomes owners."""
import ast
import inspect
import os
from pathlib import Path
import sys
import textwrap
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
from mod_editor.core import mod_build, nfl2k5_broadcast_look as look, nfl2k5_majestic13_rig as rig, nfl2k5_majestic13_venue as venue
from mod_editor.core import nfl2k5_majestic13_xbe as sites, nfl2k5_xbe_space as space

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE") or "/nonexistent")


class Order(unittest.TestCase):
    def test_no_executable_owner_is_installed_after_the_light_tables(self):
        source = inspect.getsource(mod_build._build)
        at = source.index("_apply_majestic13_rig_in_place(target")
        self.assertEqual(source.count("_apply_majestic13_rig_in_place("), 1)
        self.assertLess(source.index('_optional(receipt, target, progress, "majestic13")'), at)
        self.assertIn("light_rig=False", source[:at])
        self.assertLess(at, source.index("_compact_build_disc(target", at))
        later = [word for word in source[at + 10:].split() if word.startswith("_apply_") and "(" in word]
        # b81: the broadcast look's owners stand behind the light rig by design; b82: so do the main menu's page (it exchanges bytes inside
        # the menu look's own place), the areas of the menus, Team Select's pictures (numbers written inside
        # the page's own program, nothing allocated) and the new league. b82 (12/26): the broadcast look runs a second time behind the
        # areas, for the audible panel alone. The small y of MyNFL changes letters of seven names in place, nothing more. The tests
        # below hold them all to it with addresses.
        # Hotfix 81.1: the overturn log of the score fix stands behind the QB break; its code and state come after every other owner's.
        # Hotfix 81.2: the suggested call's three routines stand behind that.
        self.assertEqual(later, ["_apply_broadcast_look(plan,", "_apply_main_menu_page(plan,", "_apply_menu_areas(plan,",
                                 "_apply_broadcast_look(plan,", "_apply_team_select_pictures(target,", "_apply_new_league(plan,", "_apply_open_catch(plan,", "_apply_qb_break(plan,", "_apply_overturn_log(plan,", "_apply_suggested_call(plan,", "_apply_career_starter(plan,", "_apply_fantasy_pool(plan,", "_apply_small_y(target,"],
                         "an install step runs after Majestic 13's light tables")
        self.assertNotIn("_write_xbe_bytes(", source[at:])

    def test_the_second_run_of_the_broadcast_look_brings_the_audible_panel_and_nothing_else(self):
        calls = [node for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(mod_build._build))))
                 if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_apply_broadcast_look"]
        self.assertEqual([[(k.arg, ast.literal_eval(k.value)) for k in c.keywords] for c in sorted(calls, key=lambda c: c.lineno)],
                         [[], [("late", True)]])
        self.assertEqual((mod_build._LATE_BROADCAST_PIECES, look.LATE_PIECES), (("audible_panel_look",),) * 2)
        self.assertEqual([r[0] for r in look.requests("audible_panel_look")], ["audible_look"])
        order = space.LATE_OWNERS.index
        self.assertLess(order(rig.OWNER), order("audible_look"))
        self.assertEqual(space.LATE_OWNERS[order("audible_look") + 1:], ("nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
                                                                         "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool"))


class MenusBehind(unittest.TestCase):
    def test_the_menus_move_neither_the_light_tables_nor_anything_before_them(self):
        union = list(space.dormant_union())
        late = [r[0] for r in union]
        first = late.index("nfl2k5_majestic13_rig") + 1
        menus = [r for r in union[first:] if r[0] not in ("playcall_look", "nfl2k5_last_play_look", "pause_look", "nfl2k5_field_route_look")]
        self.assertTrue(all(r[0] not in late[:first] for r in menus))
        place = lambda rows: {(a["owner"], a["kind"], a.get("owner_offset", 0)): (a["va"], a["size"]) for a in space.plan(rows)["allocations"]}
        without, whole = place([r for r in union if r not in menus]), place(union)
        moved = {k: (v, whole.get(k)) for k, v in without.items() if k[0] != space.DIRECTORY_OWNER and whole.get(k) != v}
        self.assertFalse(moved)
        rows = sorted(whole.values())
        self.assertFalse([(hex(a), hex(b)) for (a, n), (b, _m) in zip(rows, rows[1:]) if a + n > b], "two owners overlap")


@unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe: set NFL2K5_RETAIL_XBE")
class Placement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_cpu_kick_range as kick_range
        cls.late = kick_range.REQUESTS
        cls.base = space.apply(RETAIL.read_bytes(), (), scaleout=True)[0]

    def test_the_old_order_is_refused_and_the_new_one_moves_nothing(self):
        early = rig.apply(sites.apply(self.base)[0])[0]
        with self.assertRaisesRegex(ValueError, "would move an existing allocation"):
            space.extend_scaleout(early, self.late)
        full = space.extend_scaleout(self.base, self.late)[0]
        before = [r for r in space.layout(full)["allocations"] if r["owner"] != space.DIRECTORY_OWNER]
        done = rig.apply(sites.apply(full)[0])[0]
        self.assertTrue(all(r in space.layout(done)["allocations"] for r in before))

    def test_the_broadcast_look_and_the_audible_panel_leave_the_tables_and_all_before_them_alone(self):
        done = rig.apply(sites.apply(space.extend_scaleout(self.base, self.late)[0])[0])[0]
        first = [r for piece in look.PIECES if piece not in look.LATE_PIECES for r in look.requests(piece)]
        panel = look.requests("audible_panel_look")
        for asked, owners in ((first, {r[0] for r in first}), (panel, {"audible_look"})):
            before = [r for r in space.layout(done)["allocations"] if r["owner"] != space.DIRECTORY_OWNER]
            grown = space.extend_scaleout(done, asked)[0]
            now = [r for r in space.layout(grown)["allocations"] if r["owner"] != space.DIRECTORY_OWNER]
            self.assertTrue(all(r in now for r in before), "a place moved")
            self.assertEqual({r["owner"] for r in now if r not in before}, owners)
            self.assertFalse([r["owner"] for r in before if done[r["raw"]:r["raw"] + r["size"]] != grown[r["raw"]:r["raw"] + r["size"]]])
            self.assertEqual((rig.status(grown), sites.status(grown)), ("applied", "applied"))
            done = grown

    def test_the_audible_panel_before_the_tables_is_refused(self):
        early = space.extend_scaleout(sites.apply(self.base)[0], look.requests("audible_panel_look"))[0]
        with self.assertRaisesRegex(ValueError, "would move an existing allocation"):
            rig.apply(early)

    def test_the_venue_step_leaves_the_tables_for_later(self):
        executable, receipt = venue.executable_edits(self.base, light_rig=False)
        self.assertEqual((receipt["light_rig"]["state"], rig.status(executable), sites.status(executable)),
                         ("later", "retail", "applied"))
        disc = {"xbe": executable}
        log = {"steps": [{"step": "majestic13", "xbe": dict(receipt)}]}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda target: disc["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", side_effect=lambda target, data: disc.update(xbe=data)):
            mod_build._apply_majestic13_rig_in_place("disc", log, lambda *a: None)
        self.assertEqual(rig.status(disc["xbe"]), "applied")
        self.assertEqual(log["steps"][0]["xbe"]["light_rig"]["state"], "applied")
        self.assertEqual(disc["xbe"], venue.executable_edits(self.base)[0])


if __name__ == "__main__":
    unittest.main()
