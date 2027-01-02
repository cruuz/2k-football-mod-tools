"""b81 integration task 1 (SportsCenter review S2): the fixed pages above the quarterback span are stepped over by one
loop, not one step-over per lane. Synthetic requests only (no game files)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402

PAGES = space.POST_SPAN_PAGES
FIRST, LAST_END = PAGES[0][1], PAGES[-1][1] + PAGES[-1][2]


def offset(va):
    return va - space.POOL_VA


class FixedPageTable(unittest.TestCase):
    def test_the_table_holds_every_lane_page_in_address_order_above_the_span(self):
        self.assertEqual([owner for owner, _va, _size in PAGES],
                         [space.MODERN_NUMBERS_OWNER, space.AWARDS_OWNER, space.CLASSIC_CROWD_OWNER,
                          space.SPORTSCENTER_NEWS_OWNER, space.SIM_OUTCOMES_OWNER,
                          space.TEAM_BUILDING_PACE_OWNER,
                          space.SIM_OUTCOMES_STATE_OWNER, space.CPU_TRADES_STATE_OWNER,
                          space.HELMET_SIDES_STATE_OWNER, space.GADGET_STATE_OWNER,
                          space.QB_ROOM_TAIL_OWNER,
                          space.IR_SCREEN_OWNER,                                 # b81 ir-screen
                          space.ALT_FIELD_OWNER, space.CAPTAIN_PATCH_OWNER,     # b81 stream-art W3 / W2
                          space.COMP_PICKS_OWNER, space.COMP_PICKS_STATE_OWNER,   # b81 stream-comp-picks W1
                          space.PLAY_CALLING_OWNER,                             # b81-playbooks
                          space.MYNFL_CAPTAINS_OWNER,                              # b81 MyNFL captains
                          space.PRACTICE_SQUAD_PAGE_OWNER,                         # b81 ir-screen: the Practice Squad screen
                          space.STADIUM_SOUND_OWNER,                               # b81 stadium sound
                          space.SIM_INT_TAIL_OWNER])                               # b81 sim-int-tail I40
        self.assertEqual([va for _owner, va, _size in PAGES],
                         [0x1530000, 0x1531000, 0x1532000, 0x1533000, 0x1534000, 0x1535000,
                          0x153D000, 0x153E000, 0x153F000, 0x1540000, 0x1541000,
                          0x1542000, 0x1544000, 0x1545000, 0x1546000, 0x1547000, 0x154C000, 0x154D000, 0x154E000, 0x154F000, 0x1550000])
        self.assertGreaterEqual(FIRST, space.FIXED_SPAN_END)
        for (_a, va, size), (_b, next_va, _s) in zip(PAGES, PAGES[1:]):
            self.assertLessEqual(va + size, next_va)
        for owner, _va, _size in PAGES:
            self.assertIn(owner, space.FIXED_PAGE_OWNERS)

    def test_each_page_owner_gets_its_own_page(self):
        for owner, va, _size in PAGES:
            with self.subTest(owner=owner):
                self.assertEqual(space._post_span_pages_at(owner, 0, space.PAGE, space.PAGE), offset(va))


class Straddle(unittest.TestCase):
    def test_an_owner_that_straddles_every_page_lands_after_the_last(self):
        # from the span's end, an owner large enough to cover every page at once (b81 #45: six pages)
        at = space._post_span_pages_at("synthetic_straddler", offset(space.FIXED_SPAN_END), LAST_END - FIRST, 16)
        self.assertEqual(at, offset(LAST_END))

    def test_from_just_below_each_page_an_owner_steps_past_every_page_it_would_touch(self):
        for size in (64, space.PAGE, 3 * space.PAGE, 0x20000):
            for _owner, va, _psize in PAGES:
                with self.subTest(size=size, page=hex(va)):
                    at = space._post_span_pages_at("synthetic", offset(va) - 16, size, 16)
                    for _o, other, other_size in PAGES:
                        self.assertFalse(at < offset(other) + other_size and at + size > offset(other), hex(other))
                    self.assertGreaterEqual(at, offset(va) - 16)

    def test_the_result_does_not_depend_on_the_order_the_pages_are_listed_in(self):
        # the old chain was one pass in the order the lanes merged; the loop rescans until nothing overlaps
        reversed_pages = tuple(reversed(PAGES))
        for start in range(offset(space.FIXED_SPAN_END) - 0x2000, offset(LAST_END) + 0x1000, 0x800):
            for size in (16, space.PAGE + 16, 0x6000):
                with self.subTest(start=hex(start), size=size):
                    self.assertEqual(space._post_span_pages_at("synthetic", start, size, 16),
                                     space._post_span_pages_at("synthetic", start, size, 16, pages=reversed_pages))

    def test_an_owner_clear_of_every_page_does_not_move(self):
        below = offset(FIRST) - 0x100
        self.assertEqual(space._post_span_pages_at("synthetic", below, 0x100, 16), below)
        self.assertEqual(space._post_span_pages_at("synthetic", offset(LAST_END), 0x1000, 16), offset(LAST_END))

    def test_the_planner_places_a_straddler_after_every_fixed_page(self):
        filler = ("aa_synthetic_filler", "code", 0x1529000 - 0x80 - space.POOL_VA - space.PAGE, space.PAGE)
        # larger than the v3 code run holds (as in test_b81_qb_room_owner), so it goes whole to the pool after the filler,
        # reaches the span's end and covers every page above it
        size = max(0x20000, LAST_END - space.FIXED_SPAN_END + 0x1000)
        straddle = ("ab_synthetic_straddle", "code", size, 16)
        rows = space.plan([filler, straddle])["allocations"]
        placed = next(r for r in rows if r["owner"] == straddle[0])
        self.assertEqual(placed["va"], LAST_END)
        for _owner, va, size in PAGES:
            self.assertFalse(placed["va"] < va + size and placed["va"] + placed["size"] > va, hex(va))


class DormantUnion(unittest.TestCase):
    """b81 integration task 7: the reservation manifest's probe lays out dormant_union() and names each page's owner
    from that layout, so a fixed page the union lacks is reserved only as the allocator's grown pool page (modern
    numbers 0x1530000, the simulated outcomes 0x1534000 and franchise ownership 0x1528000 were)."""

    def test_the_union_carries_every_fixed_page_owner(self):
        owners = {request[0] for request in space.dormant_union()}
        self.assertEqual([owner for owner in space.FIXED_PAGE_OWNERS if owner not in owners], [])

    def test_the_union_carries_every_owner_of_the_main_image(self):
        """The manifest builder installs these on its main image, whose layout the ownership proof compares with this
        union. One the union lacks only fails at the very end of a table run of more than two hours ("new pages overlap
        another manifest owner": Majestic 13's light rig). Owners observed on their own disposable copies are exempt."""
        import ast
        import importlib
        from pathlib import Path
        from mod_editor.core import nfl2k5_cave_manifest as builder

        tree = ast.parse(Path(builder.__file__).read_text(encoding="utf-8"))
        names = {a.asname or a.name: a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 1
                 for a in n.names if a.name.startswith("nfl2k5_")}
        installed = {names[n.func.value.id] for n in ast.walk(tree) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Attribute) and n.func.attr.startswith("apply")
                     and isinstance(n.func.value, ast.Name) and n.func.value.id in names
                     and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == "final"}
        self.assertIn("nfl2k5_majestic13_rig", installed)
        self.assertGreater(len(installed), 50)
        union = {tuple(request) for request in space.dormant_union()}
        missing = {name: [r for r in map(tuple, getattr(importlib.import_module("mod_editor.core." + name), "REQUESTS", ()))
                          if r not in union and r[1] != "read_only"] for name in installed}
        self.assertEqual({name: rows for name, rows in missing.items() if rows}, {})

    def test_code_and_written_data_do_not_share_a_page(self):
        """Majestic 13's light rig, the last owner, once landed behind two written state blocks (0x153C0E0): the fault that
        test_b81_no_code_page_writes describes. One older pair stays where the released discs have it."""
        def mixed(requests):
            pages = {}
            for a in space.plan(requests)["allocations"]:
                for page in range(a["va"] // space.PAGE, (a["va"] + a["size"] - 1) // space.PAGE + 1):
                    pages.setdefault(page, set()).add((a["owner"], a["kind"]))
            return [rows for rows in pages.values() if {"code", "data"} <= {kind for _owner, kind in rows}]

        union = [tuple(request) for request in space.dormant_union()]
        old = [{("nfl2k5_champions", "code"), ("nfl2k5_star_career", "data")}]
        self.assertEqual(mixed(union), old)
        # a small build without the fixed pages, whose states follow other owners' code
        small = [r for r in union if r[0] not in space.FIXED_PAGE_OWNERS]
        self.assertEqual(mixed(small), old)
        states = [r for r in union if r[0] in (space.IR_SCREEN_STATE_OWNER, space.STADIUM_SOUND_STATE_OWNER)]
        rig = [r for r in union if r[0] == "nfl2k5_majestic13_rig"]
        self.assertTrue(len(states) == 2 and len(rig) == 1)
        # adding the rig moves nothing that was there; behind it stand only the pieces of the broadcast look, the menus
        # area by area, the audible panel, the new league settings, the open receiver's catch, the quarterback's broken tackle
        # and the hotfixes' owners: the overturn's booking of the reviewed play (81.1), the coach's suggested defense (81.2)
        from mod_editor.core import nfl2k5_broadcast_look as look, nfl2k5_menu_areas as areas, nfl2k5_new_league as league, nfl2k5_open_catch as catch, nfl2k5_qb_break as qb_break
        from mod_editor.core import nfl2k5_career_starter as starter, nfl2k5_fantasy_pool as fantasy, nfl2k5_overturn_log as overturn, nfl2k5_suggested_call as suggested
        panel = tuple(r for r in look.REQUESTS if r[0] == "audible_look")
        self.assertEqual(len(panel), 1)
        behind = (tuple(r for r in look.REQUESTS if r not in panel) + areas.REQUESTS + panel + league.REQUESTS + catch.REQUESTS + qb_break.REQUESTS
                  + overturn.REQUESTS + suggested.REQUESTS + starter.REQUESTS + fantasy.REQUESTS)
        self.assertEqual(tuple(union[-len(behind):]), behind)
        union = union[:-len(behind)]
        self.assertEqual(union[-1:], rig)
        rows = lambda requests: {(a["owner"], a["kind"], a.get("owner_offset", 0)): a["va"] for a in space.plan(requests)["allocations"]}
        without, with_rig = rows([r for r in union if r not in rig]), rows(union)
        self.assertEqual({key: with_rig[key] for key in without}, without)

    def test_each_fixed_page_owner_sits_on_its_own_page_in_the_union_layout(self):
        layout = space._scale_allocations(space.dormant_union())
        for owner, va in [(space.FRANCHISE_OWNERSHIP, space.FRANCHISE_OWNERSHIP_VA)] + [(o, v) for o, v, _s in PAGES]:
            self.assertEqual([a["va"] for a in layout if a["owner"] == owner], [va], owner)


if __name__ == "__main__":
    unittest.main()
