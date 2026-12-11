"""Economy revision 16 (integration round 3, witness row G, 12/10): a club whose only fullback goes on injured reserve
signs a fullback / H-back.

Revision 15 (stream-roster-logic) set depth_step[0][8] to -1 so a computer club with no fullback signs none. That also
stopped a club whose fullback went on IR from replacing him: on the candidate the Dolphins put FB Omar Larson on IR and
the Front Office signed guard Jalin McDaniel, leaving the FB row empty, where the beta 81 PREVIEW (revision 14) signed FB
Keith Smith. The fill's need is economy_need16 now: economy_need, then FB -1 when the club has no active fullback and one
on injured reserve (0x246EC0, the retail table or the modern IR store).

The runs below are the native weekly pass (economy_week) under Unicorn on the retail roster, every club computer-run.
"""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_franchise_economy_code as code
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE

FB, TE, G = 8, 9, 13
IR_TABLE, IR_PLACE, IR_GET = 0xE421E0, 0x246FF0, 0x246EC0
STAGE, IN_SEASON = 0xE576A4, 8
ONE = 0x3F800000                     # 1.0f: the weekly pass's chance, so the run is deterministic


def _machine():
    from tests.mod_editor.test_b778_fa2_roster_economy import machine
    return machine()


def _roster(m, team):
    return [m.get(team + 4 * i) for i in range(m.uc.mem_read(team + 0x11C, 1)[0])]


def _pos(m, p):
    return m.uc.mem_read(p + 0x35, 1)[0]


def _set_pos(m, p, pos):
    m.uc.mem_write(p + 0x35, bytes((pos,)))


def _free_agents(m):
    lst = m.get(m.root + 0x3C)
    return [m.get(lst + 4 * i) for i in range(m.get(m.root + 0x38))]


def _ir(m, team):
    out, i = [], 0
    while (p := m.call(IR_GET, ecx=team, edx=i)):
        out.append(p)
        i += 1
    return out


# retail_bytes() raises SkipTest when the executable is absent; called here it aborted the module import on the hosted
# runners (no test summary). The machine setup still checks the pin through retail_bytes().
@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and the private retail XBE are needed")
class FullbackOnInjuredReserve(unittest.TestCase):
    def setUp(self):
        self.m = m = _machine()
        from tests.mod_editor.test_b778_fa2_roster_economy import clear_free_agent_weeks
        clear_free_agent_weeks(m)
        m.uc.mem_write(IR_TABLE, bytes(32 * 20))           # nobody on injured reserve
        # the market holds healthy fullbacks (the retail list's own, or two backs made fullbacks for the run)
        fbs = [p for p in _free_agents(m) if _pos(m, p) == FB]
        for p in [p for p in _free_agents(m) if _pos(m, p) in (7, TE)][:max(0, 2 - len(fbs))]:
            _set_pos(m, p, FB)
        self.assertGreaterEqual(sum(_pos(m, p) == FB for p in _free_agents(m)), 2)
        m.put(STAGE, IN_SEASON)

    def club(self, t, fullbacks):
        """Club t with exactly `fullbacks` fullbacks (extras made tight ends; a tight end made one when short)."""
        m = self.m
        team = m.team_base + 500 * t
        have = [p for p in _roster(m, team) if _pos(m, p) == FB]
        for p in have[fullbacks:]:
            _set_pos(m, p, TE)
        for p in [p for p in _roster(m, team) if _pos(m, p) == TE][:max(0, fullbacks - len(have))]:
            _set_pos(m, p, FB)
        self.assertEqual(sum(_pos(m, p) == FB for p in _roster(m, team)), fullbacks)
        return team

    def make_room(self, team, n=4):
        """Release n players from the club's deepest positions (above their minimum), so the pass's other needs (it
        fills positions in code order, FB late) cannot take the last open spots before the fullback's turn."""
        m = self.m
        for _ in range(n):
            surplus = self.need("economy_need16", team)
            pos = max(range(17), key=lambda q: (surplus[q], -q))
            self.assertGreater(surplus[pos], 0)
            p = next(p for p in _roster(m, team) if _pos(m, p) == pos)
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))

    def place_on_ir(self, team, p):
        self.m.call(IR_PLACE, ecx=p, edx=team)
        self.assertNotIn(p, _roster(self.m, team))
        self.assertIn(p, _ir(self.m, team))

    def need(self, symbol, team, want=0):
        buf = self.m.ARENA + 0x1F0000
        self.m.call(code.SYMBOLS[symbol], args=(buf, team, want))
        return struct.unpack("<17i", bytes(self.m.uc.mem_read(buf, 68)))

    def week(self):
        self.m.call(code.SYMBOLS["economy_week"], ecx=0x2000000 + 0x1A0000, edx=0, args=(ONE, 0), budget=2_000_000_000)

    def test_revision_16(self):
        self.assertEqual(economy.REVISION, 16)
        self.assertIn("economy_need16", code.SYMBOLS)

    def test_the_need_asks_for_a_fullback_only_when_one_is_on_ir(self):
        m = self.m
        hurt_club = self.club(3, 1)
        fb = next(p for p in _roster(m, hurt_club) if _pos(m, p) == FB)
        none_club = self.club(4, 0)
        # before IR: one active FB, no need either way
        self.assertEqual(self.need("economy_need16", hurt_club)[FB], self.need("economy_need", hurt_club)[FB])
        self.assertGreaterEqual(self.need("economy_need16", hurt_club)[FB], 0)
        self.place_on_ir(hurt_club, fb)
        self.assertEqual(self.need("economy_need", hurt_club)[FB], 0)          # revision 15: no fullback wanted
        self.assertEqual(self.need("economy_need16", hurt_club)[FB], -1)       # revision 16: replace him
        self.assertEqual(self.need("economy_need16", none_club)[FB], 0)        # never had one: still none
        # every other cell is revision 15's, and the wanted-depth pass is unchanged
        self.assertEqual(self.need("economy_need16", hurt_club)[:FB], self.need("economy_need", hurt_club)[:FB])
        self.assertEqual(self.need("economy_need16", hurt_club)[FB + 1:], self.need("economy_need", hurt_club)[FB + 1:])
        self.assertEqual(self.need("economy_need16", hurt_club, 1), self.need("economy_need", hurt_club, 1))

    def test_a_club_whose_only_fullback_goes_on_ir_signs_a_fullback(self):
        m = self.m
        team = self.club(3, 1)
        fb = next(p for p in _roster(m, team) if _pos(m, p) == FB)
        market = {p for p in _free_agents(m) if _pos(m, p) == FB}
        self.make_room(team)
        self.place_on_ir(team, fb)
        self.assertEqual([p for p in _roster(m, team) if _pos(m, p) == FB], [])
        self.week()
        signed = [p for p in _roster(m, team) if _pos(m, p) == FB]
        self.assertEqual(len(signed), 1, "one FB / H-back signed for the one on IR")
        self.assertIn(signed[0], market)
        self.assertIn(fb, _ir(m, team))                                          # he stays on IR

    def test_a_club_that_never_carried_a_fullback_signs_none(self):
        m = self.m
        team = self.club(4, 0)
        self.make_room(team)
        self.week()
        self.assertEqual([p for p in _roster(m, team) if _pos(m, p) == FB], [])

    def test_a_club_with_a_second_fullback_active_signs_none(self):
        m = self.m
        team = self.club(5, 2)
        fbs = [p for p in _roster(m, team) if _pos(m, p) == FB]
        self.place_on_ir(team, fbs[0])
        self.week()
        self.assertEqual([p for p in _roster(m, team) if _pos(m, p) == FB], fbs[1:])

    def test_no_club_with_a_fullback_ends_the_week_without_one(self):
        """Every club that carried a fullback has his only one go on IR at once; after one weekly pass every one of them
        has an active fullback again (the market holds enough), and the clubs with none still have none."""
        m = self.m
        fbs = [p for p in _free_agents(m) if _pos(m, p) in (7, TE)]
        carried, without = [], []
        for t in range(32):
            team = m.team_base + 500 * t
            if any(_pos(m, p) == FB for p in _roster(m, team)) and t % 4:
                self.club(t, 1)
                carried.append(team)
            else:
                self.club(t, 0)
                without.append(team)
        while sum(_pos(m, p) == FB for p in _free_agents(m)) < len(carried) + 2 and fbs:
            _set_pos(m, fbs.pop(), FB)
        for team in carried + without:
            self.make_room(team)
        for team in carried:
            self.place_on_ir(team, next(p for p in _roster(m, team) if _pos(m, p) == FB))
        self.week()
        empty = [(team - m.team_base) // 500 for team in carried
                 if not any(_pos(m, p) == FB for p in _roster(m, team))]
        self.assertEqual(empty, [], "clubs left with an empty FB row")
        self.assertEqual([(t - m.team_base) // 500 for t in without if any(_pos(m, p) == FB for p in _roster(m, t))], [])

    def test_the_fill_calls_economy_need16(self):
        window = economy.WINDOWS[0x396F50]
        calls = [i for i in range(len(window) - 4) if window[i] == 0xE8 and
                 0x396F50 + i + 5 + struct.unpack_from("<i", window, i + 1)[0] == code.SYMBOLS["economy_need16"]]
        self.assertEqual(len(calls), 1)
        self.assertFalse([i for i in range(len(window) - 4) if window[i] == 0xE8 and
                          0x396F50 + i + 5 + struct.unpack_from("<i", window, i + 1)[0] == code.SYMBOLS["economy_need"]])


# the staged v10-sources-128 recipe's roster edits (assets/files/63ff847e040a84ad6aa9_roster-edits-b81-refresh-20261125.json)
ROSTER_EDITS = os.environ.get("NFL2K5_B81_ROSTER_EDITS", "")
ROSTER_EDITS_SHA = "3e3048e0ebe6562844986ef0d285c0ec128feecc32267d997dba31b6b2fdaf94"   # the staged v10-sources-128 recipe's


class OpeningDayFullbacks(unittest.TestCase):
    """The 2026 refresh (the staged recipe's roster edits, 11/25): at the franchise start modern IR places every rejoined
    player with 4 or more weeks out on injured reserve (nfl2k5_injured_reserve: the franchise start). Cleveland's Michael
    Burton and Kansas City's Ben VanSumeren are their clubs' only fullbacks and both start on IR, so under revision 15
    those clubs began week 1 with an empty FB row. Revision 16's need (above, under Unicorn) signs one for each in the
    first weekly pass, from the free-agent fullbacks; this checks the real roster gives it what that needs."""

    @classmethod
    def setUpClass(cls):
        import hashlib
        import json
        path = Path(ROSTER_EDITS)
        if not ROSTER_EDITS or not path.is_file():
            raise unittest.SkipTest(f"private roster edits absent: {path}")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != ROSTER_EDITS_SHA:
            raise unittest.SkipTest("roster edits pin differs")
        cls.plan = json.loads(raw)["roster_refresh"]

    def test_every_club_that_carries_a_fullback_has_one_after_the_first_weekly_pass(self):
        from mod_editor.core import nfl2k5_injured_reserve as ir
        rows = {r["index"]: r for r in self.plan["players"]}
        fullbacks: dict[str, list] = {}
        for r in rows.values():
            if r["fields"].get("position") == FB and r.get("team") and r["status"] in ("ACT", "INA", "RES", "DEV"):
                fullbacks.setdefault(r["team"], []).append(r)
        all_on_ir = sorted(team for team, fbs in fullbacks.items()
                           if all(r["status"] == "RES" for r in fbs if r["status"] != "DEV"))
        self.assertEqual(all_on_ir, ["CLE", "KC"])
        for team in all_on_ir:
            for r in fullbacks[team]:
                if r["status"] == "RES":
                    self.assertGreaterEqual(r.get("ir_weeks") or 0, ir.LONG_WEEKS, (team, r["last"]))   # starts on IR
        market = [rows[i] for i in self.plan["free_agents"] if rows.get(i, {}).get("fields", {}).get("position") == FB]
        self.assertGreaterEqual(len(market), len(all_on_ir))
        # every other club that carries a fullback keeps an active one at the start
        for team, fbs in fullbacks.items():
            if team not in all_on_ir:
                self.assertTrue([r for r in fbs if r["status"] in ("ACT", "INA")], team)


if __name__ == "__main__":
    unittest.main()
