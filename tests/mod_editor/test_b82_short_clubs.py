"""Economy revision 19 (12/28): a computer club short of men fit to play calls one up or signs one.

A wide receiver led his club in carries in a simulated playoff game: the weekly signing counted hurt men as men and reached
only clubs below 53, so a full club with its halfbacks out for a week or two played without one.

The runs are the native weekly pass (economy_week) under Unicorn on the retail roster, every club computer-run.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_franchise_economy_code as code
from tests.mod_editor import test_b81_fb_on_ir as fb
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, XBE

HB, TE, WINDOW, KP_PICK = 7, 9, 0x97930, 0x256120
WANT = (0, 0, 0, 4, 4, 1, 1, 2, 1, 2, 0, 4, 1, 3, 3, 3, 3)      # runtime.c short_want
_roster, _pos, _free_agents = fb._roster, fb._pos, fb._free_agents


def _fit(m, p):
    return not (m.get(p + 0x20) & 0xBFC00000 or m.get(p + 0x24) & 0x70000000)


def _hurt(m, p, weeks=2):
    m.put(p + 0x20, m.get(p + 0x20) & 0x3FFFFF | 0xC0000000 | weeks << 22)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and the private retail XBE are needed")
class ShortClubs(unittest.TestCase):
    need = fb.FullbackOnInjuredReserve.need
    week = fb.FullbackOnInjuredReserve.week
    fill_to = fb.FullClubFullback.fill_to

    def setUp(self):
        fb.FullbackOnInjuredReserve.setUp(self)
        m = self.m
        self.released = []
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: self.released.append((m.reg("ECX"), m.reg("EDX"))), begin=0x2BD900, end=0x2BD900)

    def full_club(self, t=3):
        """Club t at 53, everybody fit, two halfbacks, every other position with the men a game needs (the retail roster's
        outside linebackers join the one linebacker position, as the release roster has them)."""
        m, team = self.m, self.m.team_base + 500 * t
        self.fill_to(team, 53)
        for p in _roster(m, team):
            m.put(p + 0x20, m.get(p + 0x20) & 0x3FFFFF)
            m.put(p + 0x24, m.get(p + 0x24) & 0x8FFFFFFF)
            if _pos(m, p) == 10:
                fb._set_pos(m, p, 11)
        backs = [p for p in _roster(m, team) if _pos(m, p) == HB]
        for p in backs[2:]:
            fb._set_pos(m, p, TE)
        while short := [q for q in range(3, 17) if self.count(team, q) < WANT[q]]:
            deep = max((q for q in range(3, 17) if q != HB), key=lambda q: self.count(team, q) - WANT[q])
            fb._set_pos(m, [p for p in _roster(m, team) if _pos(m, p) == deep][-1], short[0])
        self.assertEqual(self.count(team, HB), 2)
        self.released.clear()
        return team, backs[:2]

    def short(self, team):
        self.m.call(code.SYMBOLS["economy_short"], ecx=team, edx=0x2000000 + 0x1A0000, budget=400_000_000)

    def count(self, team, pos):
        return sum(_pos(self.m, p) == pos and _fit(self.m, p) for p in _roster(self.m, team))

    def of(self, team):
        return [p for t, p in self.released if t == team]

    def test_both_halfbacks_hurt_for_two_weeks_two_men_come(self):
        m = self.m
        team, backs = self.full_club()
        for p in backs:
            _hurt(m, p)
        before = set(_roster(m, team))
        self.week()
        self.assertEqual(self.count(team, HB), 2)
        self.assertLessEqual(len(_roster(m, team)), m.call(0x247AF0))    # the season's limit
        self.assertTrue(set(backs) <= set(_roster(m, team)), "the hurt men stay")
        gone = self.of(team)
        self.assertEqual(len(gone), 2)
        self.assertEqual(len(set(_roster(m, team)) - before), 2 + len(_roster(m, team)) - len(before))   # the fill's own man
        for p in gone:                                   # surplus backups, never a kicker, a punter or a quarterback
            self.assertGreaterEqual(_pos(m, p), 3)
            self.assertGreaterEqual(self.count(team, _pos(m, p)), WANT[_pos(m, p)])

    def test_the_next_week_nobody_comes_or_goes(self):
        team, backs = self.full_club()
        for p in backs:
            _hurt(self.m, p, 3)
        self.short(team)
        after = _roster(self.m, team)
        self.released.clear()
        self.short(team)
        self.assertEqual(sorted(_roster(self.m, team)), sorted(after))
        self.assertEqual(self.of(team), [])

    def test_enough_fit_men_nothing_happens(self):
        team, _backs = self.full_club()
        before = sorted(_roster(self.m, team))
        self.short(team)
        self.assertEqual((sorted(_roster(self.m, team)), self.of(team)), (before, []))

    def linebackers(self, outside, inside):
        """The full club with so many fit linebackers of each kind, as a roster that keeps the two apart has them."""
        team, _backs = self.full_club()
        m, men = self.m, [p for p in _roster(self.m, team) if _pos(self.m, p) == 11]
        while len(men) < outside + inside:
            deep = max((q for q in range(3, 17) if q not in (HB, 11)), key=lambda q: self.count(team, q) - WANT[q])
            men.append([p for p in _roster(m, team) if _pos(m, p) == deep][-1])
        for i, p in enumerate(men):                      # more than asked for: receivers
            fb._set_pos(m, p, 10 if i < outside else 11 if i < outside + inside else 3)
        self.assertEqual((self.count(team, 10), self.count(team, 11)), (outside, inside))
        self.assertTrue(all(self.count(team, q) >= WANT[q] for q in range(3, 17) if q not in (10, 11)))
        self.released.clear()
        return team

    def test_outside_and_inside_linebackers_are_one_need(self):
        team = self.linebackers(4, 2)
        before = sorted(_roster(self.m, team))
        self.short(team)
        self.assertEqual((sorted(_roster(self.m, team)), self.of(team)), (before, []))

    def test_three_linebackers_of_both_kinds_one_comes(self):
        team = self.linebackers(2, 1)
        self.short(team)
        self.assertEqual((self.count(team, 10), self.count(team, 11), len(self.of(team))), (2, 2, 1))

    def test_with_one_linebacker_position_the_league_is_the_same_byte_for_byte(self):
        """The release roster has nobody at the outside position: a week with the step that counts them and without it."""
        step = economy.WINDOWS[WINDOW].index(bytes.fromhex("80fa0a7501"))   # cmp $10, %dl; jne +1
        images = []
        for off in (False, True):
            self.setUp()
            m = self.m
            for t in range(32):
                for p in _roster(m, m.team_base + 500 * t):
                    if _pos(m, p) == 10:
                        fb._set_pos(m, p, 11)
            for p in _free_agents(m):
                if _pos(m, p) == 10:
                    fb._set_pos(m, p, 11)
            team, backs = self.full_club()
            for p in backs:
                _hurt(m, p)
            if off:
                m.uc.mem_write(WINDOW + step + 2, b"\xff")
                m.uc.ctl_flush_tb()
            self.week()
            self.assertTrue(self.of(team))
            if off:
                m.uc.mem_write(WINDOW + step + 2, b"\x0a")
            images.append([(a, b, bytes(m.uc.mem_read(a, b - a + 1))) for a, b, _ in sorted(m.uc.mem_regions())])
        self.assertEqual([(a, b) for a, b, _ in images[0]], [(a, b) for a, b, _ in images[1]])
        for (a, _b, one), (_a, _b2, two) in zip(*images):
            self.assertTrue(one == two, hex(a))

    def test_at_most_two_men_a_week(self):
        m = self.m
        team, backs = self.full_club()
        for p in backs + [p for p in _roster(m, team) if _pos(m, p) in (3, 4, 9)]:
            _hurt(m, p, 3)
        self.short(team)
        self.assertEqual(len(self.of(team)), 2)

    def test_a_club_a_person_runs_is_left_alone(self):
        m = self.m
        team, backs = self.full_club()
        for p in backs:
            _hurt(m, p)
        m.put(0xE5775C + 4 * ((team - m.team_base) // 500), 1)
        for manages in (0, 1):
            m.put(0xE6013C, manages)
            self.short(team)
            self.assertEqual((self.count(team, HB), self.of(team)), (0, []))

    def test_no_halfback_on_the_market_nobody_is_released(self):
        m = self.m
        team, backs = self.full_club()
        for p in backs + [p for p in _free_agents(m) if _pos(m, p) == HB]:
            _hurt(m, p, 6)
        self.short(team)
        self.assertEqual(self.of(team), [])

    def test_a_first_year_man_with_an_early_pick_s_deal_is_never_the_one_released(self):
        m = self.m
        team, backs = self.full_club()
        for p in backs:
            _hurt(m, p)
        self.short(team)
        first = self.of(team)[0]
        self.setUp()                                     # the same club again; the man who went is now such a rookie
        m = self.m
        team, backs = self.full_club()
        for p in backs:
            _hurt(m, p)
        m.uc.mem_write(first + 0x25, bytes((m.uc.mem_read(first + 0x25, 1)[0] & 0xE0 | 1,)))
        cap = m.get(0xE3C278)
        for deal, goes in ((cap // 448, True), (cap // 448 + 1, False)):
            m.uc.mem_write(first + 10, deal.to_bytes(2, "little"))
            self.assertEqual(self.pick(team) == first, goes, deal)

    def pick(self, team):
        """kp_pick as economy_short calls it: with that window's return address."""
        m = self.m
        window = economy.WINDOWS[0x386940]
        at = next(i for i in range(len(window) - 4) if window[i] == 0xE8 and
                  0x386940 + i + 5 + struct.unpack_from("<i", window, i + 1)[0] == KP_PICK)
        return m.call(0x386940 + at, ecx=team, stop=0x386940 + at + 5, budget=2_000_000)

    def test_the_new_window_is_unreferenced_retail_code(self):
        import hashlib
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from tools.franchise_economy import dead_code
        retail = retail_bytes()
        size, digest = dead_code.WINDOWS[WINDOW]
        self.assertEqual(hashlib.sha256(XbeImage(retail).read(WINDOW, size)).hexdigest(), digest)
        self.assertEqual(economy.PINS[WINDOW], digest)
        self.assertEqual(dead_code.references(retail, {WINDOW: dead_code.WINDOWS[WINDOW]})[hex(WINDOW)], [])


if __name__ == "__main__":
    unittest.main()
