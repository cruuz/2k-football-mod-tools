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
        self.assertGreaterEqual(economy.REVISION, 16)                 # revision 17 keeps economy_need16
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


FB17 = 0x386940                  # economy_fb17's window (revision 17), 288 bytes


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and the private retail XBE are needed")
class FullClubFullback(unittest.TestCase):
    """Revision 17 (the r16 probe, 12/10): revision 16's need was met only below the in-season limit. The weekly fill runs
    for a club under 53 and the native signing 0x322BB0 refuses at 53, so a club at 53 whose only fullback was on IR (the
    release roster's CLE and KC at the franchise start), or whose earlier position took the last spot in the same pass (SF
    mid-season), never signed one. Now upkeep (after the fill) gives such a computer club one smart cut and one fullback
    signing, only when a fully healthy fullback the signing could take is on the market. Nobody is freed by hand here:
    the club is filled to the limit first. Fail-first: on revision 16 the first and second tests fail (no fullback)."""

    club = FullbackOnInjuredReserve.club
    place_on_ir = FullbackOnInjuredReserve.place_on_ir
    need = FullbackOnInjuredReserve.need
    week = FullbackOnInjuredReserve.week

    def setUp(self):
        FullbackOnInjuredReserve.setUp(self)
        self.cuts = []
        m = self.m

        # revision 19: the window releases kp_pick's man itself (economy_release), not through the smart cut
        def cut(*_):
            if FB17 <= m.get(m.reg("ESP")) < FB17 + 288:
                self.cuts.append((m.reg("ECX"), m.reg("EDX")))
        m.uc.hook_add(m.u.UC_HOOK_CODE, cut, begin=code.SYMBOLS["economy_release"], end=code.SYMBOLS["economy_release"])
        for t in range(32):                                # the release roster's one linebacker position
            for p in _roster(m, m.team_base + 500 * t):
                if _pos(m, p) == 10:
                    _set_pos(m, p, 11)

    def fill_to(self, team, n):
        """Sign free agents at positions other than FB (the native CPU signing at the weekly fill's own budget, so the club
        keeps the room a real fill leaves) until the club holds n."""
        m = self.m
        for pos in [3, 4, 13, 14, 15, 16, 11, 9, 7, 5, 6, 12] * 4:
            if len(_roster(m, team)) >= n:
                break
            budget = m.call(code.SYMBOLS["economy_fill_budget"], ecx=team)
            m.call(0x322BB0, args=(team, pos, budget, 0x2000000 + 0x1A0000), budget=200_000_000)
        for pos in [3, 4, 13, 14, 15, 16, 11, 9, 7, 5, 6, 12, 10, 0, 1, 2] * 4:   # a club short of room: any budget
            if len(_roster(m, team)) >= n:
                break
            m.call(0x322BB0, args=(team, pos, 0xFFFF, 0x2000000 + 0x1A0000), budget=200_000_000)
        while len(_roster(m, team)) > n:
            surplus = self.need("economy_need16", team)
            pos = max(range(17), key=lambda q: (surplus[q] if q != FB else -99, -q))
            p = next(p for p in _roster(m, team) if _pos(m, p) == pos)
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
        self.assertEqual(len(_roster(m, team)), n)

    def affordable_fullback(self, team):
        """economy_fill_room's budget at the limit less one, from the test side: economy_fb17's market test is a fully
        healthy free-agent FB whose economy_value(p, 0, 0, 1, 0) is below it, compared as 16-bit words."""
        m = self.m
        room = m.call(code.SYMBOLS["economy_fill_room"] + 9, ecx=team, edx=m.call(code.SYMBOLS["economy_fill_budget"], ecx=team))
        out = []
        for p in _free_agents(m):
            w20, w24 = m.get(p + 0x20), m.get(p + 0x24)
            if _pos(m, p) == FB and not (w20 & 0xBFC00000) and not (w24 & 0x70000000):
                if m.call(code.SYMBOLS["economy_value"], ecx=p, edx=0, args=(0, 1, 0)) & 0xFFFF < room & 0xFFFF:
                    out.append(p)
        return out

    def full_club_fb_on_ir(self, t=3):
        """Club t with one FB, at the in-season limit 0x247AF0 (54 on this economy-only image, 53 on the release
        executable) with that FB on IR, filled at the fill's own budget: the release roster's opening-day state."""
        m = self.m
        self.limit = LIMIT = m.call(0x247AF0)
        team = self.club(t, 1)
        fb = next(p for p in _roster(m, team) if _pos(m, p) == FB)
        self.fill_to(team, LIMIT)
        self.place_on_ir(team, fb)
        self.fill_to(team, LIMIT)                     # back to 53 with the fullback on IR (the franchise start's state)
        return team, fb

    def test_a_full_club_whose_only_fullback_is_on_ir_cuts_one_and_signs_one(self):
        m = self.m
        team, fb = self.full_club_fb_on_ir()
        market = {p for p in _free_agents(m) if _pos(m, p) == FB}
        self.assertTrue(self.affordable_fullback(team), "the market holds a fit fullback this club can afford")
        before = set(_roster(m, team))
        self.week()
        signed = [p for p in _roster(m, team) if _pos(m, p) == FB]
        self.assertEqual(len(signed), 1, "a fullback for the one on IR")
        self.assertIn(signed[0], market)
        self.assertIn(fb, _ir(m, team))
        self.assertEqual(len(_roster(m, team)), self.limit)
        gone = [p for t, p in self.cuts if t == team]
        self.assertEqual(len(gone), 1, "exactly one man released")
        self.assertNotIn(_pos(m, gone[0]), (0, 1, 2, FB))
        self.assertEqual(len(before - set(_roster(m, team))), 1)

    def test_an_earlier_need_in_the_same_pass_does_not_starve_the_fullback(self):
        """At 52 with the fullback on IR and a CB below its minimum: the fill signs the CB first (position 4 before 8)
        and the club is full when the fill reaches the fullback; the fullback is signed after the fill all the same."""
        m = self.m
        team, fb = self.full_club_fb_on_ir()
        cbs = [p for p in _roster(m, team) if _pos(m, p) == 4]
        for p in cbs[:max(0, len(cbs) - 4)]:          # one CB short of the minimum of 5 after these releases
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
        self.fill_to(team, self.limit - 1)
        self.assertLess(self.need("economy_need16", team)[4], 0)
        self.week()
        self.assertEqual(len([p for p in _roster(m, team) if _pos(m, p) == FB]), 1)
        self.assertEqual(len(_roster(m, team)), self.limit)

    def test_no_fit_fullback_on_the_market_no_cut(self):
        m = self.m
        team, _ = self.full_club_fb_on_ir()
        for p in [p for p in _free_agents(m) if _pos(m, p) == FB]:
            m.put(p + 0x20, m.get(p + 0x20) | 0x80000000 | (6 << 22))   # every free-agent fullback hurt 6 weeks
        m.call(code.SYMBOLS["economy_short"], ecx=team, edx=0x2000000 + 0x1A0000, budget=400_000_000)   # this club only
        self.assertEqual(self.cuts, [])
        self.assertEqual([p for p in _roster(m, team) if _pos(m, p) == FB], [])

    def test_a_club_run_by_a_person_is_untouched(self):
        m = self.m
        team, _ = self.full_club_fb_on_ir()
        t = (team - m.team_base) // 500
        m.put(0xE5775C + 4 * t, 1)                     # the club is the user's
        m.put(0xE6013C, 1)                             # even with "CPU manages my club" on
        self.assertTrue(m.call(0x13EC30, ecx=team))
        self.week()
        self.assertEqual([c for c in self.cuts if c[0] == team], [])

    def test_full_clubs_with_an_active_fullback_or_none_ever_make_no_fullback_cut(self):
        m = self.m
        two = self.club(5, 2)
        limit = m.call(0x247AF0)
        self.fill_to(two, limit)
        self.place_on_ir(two, next(p for p in _roster(m, two) if _pos(m, p) == FB))
        self.fill_to(two, limit)
        for t in (4, 6, 7, 10, 12, 13, 14):          # a club with cap room to reach the limit (club 4 has none on this roster)
            none = self.club(t, 0)
            try:
                self.fill_to(none, limit)
                break
            except AssertionError:
                continue
        self.assertEqual(len(_roster(m, none)), limit)
        self.week()
        self.assertEqual([c for c in self.cuts if c[0] in (two, none)], [])
        self.assertEqual([p for p in _roster(m, none) if _pos(m, p) == FB], [])

    def test_the_new_window_is_unreferenced_retail_code(self):
        from tools.franchise_economy import dead_code
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        retail = retail_bytes()
        found = dead_code.references(retail, {FB17: dead_code.WINDOWS[FB17]})
        self.assertEqual(found[hex(FB17)], [])
        self.assertEqual(code.SYMBOLS["economy_short"], FB17)      # revision 19: economy_fb17's place and more


# the staged v10-sources-128 recipe's roster edits (assets/files/63ff847e040a84ad6aa9_roster-edits-b81-refresh-20261125.json)
ROSTER_EDITS = os.environ.get("NFL2K5_B81_ROSTER_EDITS", "")
ROSTER_EDITS_SHA = "24e45835b4983df3d919cb238a143e9afe4e0dfac03f0db2477a3cc9b964af8d"   # the staged v10-sources-128 recipe's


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
        # 12/22: the Rams' only native fullback, H-back Davis Allen, is on IR too
        self.assertEqual(all_on_ir, ["CLE", "KC", "LAR"])
        for team in all_on_ir:
            for r in fullbacks[team]:
                if r["status"] == "RES":
                    weeks = (r.get("injury_now") or {}).get("weeks") or r.get("ir_weeks") or 0   # dated rows carry injury_now
                    self.assertGreaterEqual(weeks, ir.LONG_WEEKS, (team, r["last"]))   # starts on IR
        market = [rows[i] for i in self.plan["free_agents"] if rows.get(i, {}).get("fields", {}).get("position") == FB]
        self.assertGreaterEqual(len(market), len(all_on_ir))
        # every other club that carries a fullback keeps an active one at the start
        for team, fbs in fullbacks.items():
            if team not in all_on_ir:
                self.assertTrue([r for r in fbs if r["status"] in ("ACT", "INA")], team)


CLE, KC = 5, 9                       # the release roster's clubs whose only fullback starts on IR
USER = 15                            # the person's club in these runs (not CLE or KC)
ROSTER_LIMIT, ADVANCE, STAGE_ADVANCE, FRANCHISE_START = 0x247AF0, 0x247D40, 0x2480B0, 0x13EE10


RELEASE_XBE = os.environ.get("NFL2K5_B81_RELEASE_XBE", "")
RELEASE_ROST = os.environ.get("NFL2K5_B81_RELEASE_ROST", "")


class ReleaseWeeks(unittest.TestCase):
    """The game's own franchise start and weekly advance on the release executable and roster (nothing freed)."""

    @classmethod
    def setUpClass(cls):
        if not HAVE_UC:
            raise unittest.SkipTest("Unicorn is needed")
        if not (RELEASE_XBE and Path(RELEASE_XBE).is_file() and RELEASE_ROST and Path(RELEASE_ROST).is_file()):
            raise unittest.SkipTest("NFL2K5_B81_RELEASE_XBE / NFL2K5_B81_RELEASE_ROST (a release build's default.xbe and "
                                    "rost.body) are not set")
        payload = Path(RELEASE_XBE).read_bytes()
        state = economy.status(payload)
        if state == "legacy":                   # an older economy revision: the Studio's in-place upgrade
            payload = economy.apply(payload)[0]
        elif state != "applied":
            raise unittest.SkipTest(f"the release executable's economy reads {state}")
        cls.payload, cls.body = payload, Path(RELEASE_ROST).read_bytes()

    def start(self, *, preseason):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        m = Machine(self.payload, trace_writes=False)
        roster = m.ARENA + 0x300
        size = len(self.body) - 0x40
        m.uc.mem_write(roster, self.body)
        m.put(0xB72804, roster)
        m.put(0xB72808, size if size in (0xB0000, 0xCA000) else 0x91000)
        m.put(0xB7280C, size)
        m.fixup_roster(roster + 0x40)
        m.configure_fresh_franchise(seed=76001, quarter_minutes=5, preseason=preseason)
        m.call(FRANCHISE_START, budget=2_000_000_000)
        m.finish_franchise_team_selection(USER)
        m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress display")
        m.leaf(0x14E520, lambda: m.ret(), reason="acknowledge informational dialog")
        self.m, self.menu = m, m.ARENA + 0x1A0000
        self.signed = []                          # (club, position) of every native CPU signing that took a man
        return m

    def team(self, t):
        return self.m.team_base + 500 * t

    def roster(self, t):
        m, tp = self.m, self.team(t)
        return [m.get(tp + 4 * i) for i in range(m.uc.mem_read(tp + 0x11C, 1)[0])]

    def pos(self, p):
        return self.m.uc.mem_read(p + 0x35, 1)[0]

    def ir(self, t):
        out, i = [], 0
        while i < 64 and (p := self.m.call(IR_GET, ecx=self.team(t), edx=i)):
            out.append(p)
            i += 1
        return out

    def fbs(self, t):
        return [p for p in self.roster(t) if self.pos(p) == FB]

    def advance(self):
        """One step as the game takes it: the weekly advance 0x247D40 inside a stage's weeks, the stage advance 0x2480B0 at its
        end (the preseason's last week -> the cut to 53 and the regular season)."""
        stage, week = self.stage()
        if stage in (7, 8, 9) and week < self.m.get(0xE576B0):
            self.m.call(ADVANCE, ecx=self.menu, budget=20_000_000_000)
        else:
            self.m.call(STAGE_ADVANCE, ecx=self.menu, budget=20_000_000_000)

    def stage(self):
        return self.m.get(0xE576A4), self.m.get(0xE576B4)

    def never_fb_clubs(self):
        return [t for t in range(32) if t != USER and not self.fbs(t) and not [p for p in self.ir(t) if self.pos(p) == FB]]

    def test_preseason_start_signs_cle_and_kc_fullbacks_and_they_survive_the_cut(self):
        self.start(preseason=True)
        self.assertEqual(self.stage()[0], 7)
        for t in (CLE, KC):
            self.assertEqual(self.fbs(t), [], t)                                         # the only FB starts on IR
            self.assertTrue([p for p in self.ir(t) if self.pos(p) == FB], t)
        full = {t: len(self.roster(t)) > 53 for t in (CLE, KC)}                           # since b82 the longest injuries get the shared IR slots; a four week one can stay on the 53: 54 men, the first pass cuts one
        self.advance()                                                                    # preseason week 1
        first = {t: self.fbs(t) for t in (CLE, KC)}
        for t in (CLE, KC):
            if full[t] and not first[t]:
                self.assertEqual(len(self.roster(t)), 53, f"club {t} started above 53: week 1 brings it back to 53")
            else:
                self.assertEqual(len(first[t]), 1, f"club {t} signs one FB / H-back in preseason week 1")
        if not all(first.values()):
            self.advance()                                                                # preseason week 2
        signed = {t: first[t] or self.fbs(t) for t in (CLE, KC)}
        for t in (CLE, KC):
            self.assertEqual(len(signed[t]), 1, f"club {t} has one FB / H-back after preseason week 2 at the latest")
        guard = 0
        while self.stage()[0] == 7 and guard < 8:                                         # through the cut to 53
            self.advance()
            guard += 1
        self.assertEqual(self.stage()[0], 8)
        limit = self.m.call(ROSTER_LIMIT)
        self.assertEqual(limit, 53)
        for t in (CLE, KC):
            self.assertLessEqual(len(self.roster(t)), limit, t)
            fullbacks = self.fbs(t)
            self.assertIn(signed[t][0], fullbacks, f"club {t} keeps the signed fullback through the cut")
            # An open preseason place may go to one more fullback: the weekly fill also signs up to the wanted depth. Never above it.
            wanted = self.m.ARENA + 0x1F0000
            self.m.call(code.SYMBOLS["economy_need16"], args=(wanted, self.team(t), 1))
            spare = struct.unpack("<17i", bytes(self.m.uc.mem_read(wanted, 68)))[FB]
            self.assertLessEqual(spare, 0, f"club {t} has no more fullbacks than the wanted depth")

    def test_a_53_man_club_whose_fullback_goes_on_ir_mid_season_signs_one(self):
        """Revision 17: every 53-man club whose only fullback goes on IR in a week ends that week with a fullback, even
        when an earlier position takes the spot the IR move opened (revision 16 starved 2 of 4: SF signed a CB, another
        club a HB)."""
        self.start(preseason=False)
        self.assertEqual(self.stage(), (8, 0))
        limit = self.m.call(ROSTER_LIMIT)
        clubs = [t for t in range(32) if t not in (USER, CLE, KC) and len(self.roster(t)) == limit
                 and len(self.fbs(t)) == 1 and not [p for p in self.ir(t) if self.pos(p) == FB]][:4]
        self.assertEqual(len(clubs), 4)
        hurt = {}
        for club in clubs:
            fb = self.fbs(club)[0]
            w = self.m.get(fb + 0x20) & ~(0xFF << 22)                                     # 10 weeks out: the IR pass places him
            self.m.put(fb + 0x20, w | 0x80000000 | 0x40000000 | (10 << 22))
            hurt[club] = fb
        self.advance()
        for club, fb in hurt.items():
            self.assertIn(fb, self.ir(club), club)
            new = self.fbs(club)
            self.assertEqual(len(new), 1, f"club {club} (53, FB to IR) ends the week with one FB / H-back")
            self.assertNotEqual(new[0], fb)
            self.assertLessEqual(len(self.roster(club)), limit)

    def test_a_full_club_at_a_regular_season_start_cuts_one_and_signs_a_fullback(self):
        """Revision 17: CLE and KC open the regular season at 53 with their only fullback on IR; the first weekly pass's
        upkeep gives each one a place (one smart cut, two for a club that starts at 54) and one fullback signing. A club that
        never carried a fullback signs none for need: a full one signs none and cuts nobody. One with an open place may fill it at any
        position below the wanted depth (the game's own depth pass, by chance), so at most one fullback, and only in such a place
        (12/26: Philadelphia, 51 men with eight on injured reserve)."""
        self.start(preseason=False)
        limit = self.m.call(ROSTER_LIMIT)
        never = self.never_fb_clubs()
        before = {t: self.roster(t) for t in never}
        for t in (CLE, KC):
            self.assertIn(len(self.roster(t)), (limit, limit + 1), t)                     # 54: a man out four weeks for whom the league had no shared IR slot
            self.assertEqual(self.fbs(t), [], t)
        self.advance()
        for t in (CLE, KC):
            self.assertEqual(len(self.fbs(t)), 1, f"club {t} cut one and signed one FB / H-back")
            self.assertLessEqual(len(self.roster(t)), limit, t)
        self.assertTrue([t for t in never if len(before[t]) == limit])
        for t in never:
            if len(before[t]) >= limit:
                self.assertEqual(self.fbs(t), [], f"club {t} is full, never carried a fullback and signs none in the season")
            else:
                self.assertLessEqual(len(self.fbs(t)), 1, f"club {t} never carried a fullback: at most one, in an open place")
                if self.fbs(t):
                    self.assertEqual(set(before[t]) - set(self.roster(t)), set(), f"club {t} released nobody for him")


if __name__ == "__main__":
    unittest.main()
