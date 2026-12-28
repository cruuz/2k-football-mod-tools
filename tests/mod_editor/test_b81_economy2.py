"""b81 economy2 (franchise economy revision 14): KP1, QB1, QB5, EC1, KN4, MN2, EC4.

Unicorn, the retail executable with the current economy (the K/P cover tests' fixture, CoverMachine) unless a test says
otherwise; MN2 runs on the kept 2027 preseason image of the qb34 lane with its executable and every current economy site
(the squads tests' fixture), where the practice squad runtime is installed.

Fail-first: every test class but the regression guards named in its docstring fails on c6c32e654 (economy revision 13, the
squads head this revision stacks on): the release adds a man whose remove was refused to free agency (KP1), the trim, the
smart cut and the cap release name the last fit quarterback (QB1), the gate refuses a camp quarterback signing at 54+ and a
camp full to 65 releases nobody (QB5), the prove-it pass signs nobody for a full club (EC1), the playoff pass only covers K
and P (KN4), a squad signing keeps a club-mate's number (MN2), and decline_age is the old years-pro rule (EC4).
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_b81_kp_cover import CoverMachine, STAGE
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes, retail_roster

QB, K, P, HB, WR = 0, 1, 2, 7, 3
CAP, WEEK = 0xE3C278, 0xE576B4
RELEASE, REMOVE, REMOVE_AT, SIGN, SMART_CUT = 0x2BD900, 0xC3EB0, 0xC3A90, 0x322BB0, 0x2BF9A0
MENU_OFFSET = 0x1A0000
CONSOLE_STACK = 0xD001F000                  # the console's stack is at 0xD00xxxxx (negative as a signed word)


def unfit(m, p):
    """Not fully healthy (economy_unfit's test)."""
    return bool((m.get(p + 0x20) & 0xBFC00000) or (m.get(p + 0x24) & 0x70000000))


def on_console_stack(m):
    m.uc.mem_map(0xD0000000, 0x20000)
    m.STACK = CONSOLE_STACK


def hurt(m, p, weeks=2):
    m.put(p + 0x20, (m.get(p + 0x20) & 0x003FFFFF) | 0x80000000 | (weeks << 22))


def row(m, p, r):
    word = struct.unpack("<H", bytes(m.uc.mem_read(p + 0x28, 2)))[0]
    m.uc.mem_write(p + 0x28, struct.pack("<H", (word & ~0x1C00) | (r << 10)))


def one_year(m, p, value=30):
    raw = bytearray(m.uc.mem_read(p, 84))
    raw[0x27] = (raw[0x27] & 0xF0) | 1
    raw[0x24] = (raw[0x24] & 0xF0) | 1
    struct.pack_into("<H", raw, 10, value)
    m.uc.mem_write(p, bytes(raw))


def rate(m, low_men, value=0.01):
    """0x246D80 returns `value` for each man in `low_men` (both flags), the retail rating for everyone else."""
    stub, low = m.STOP + 0x200, 0x3000180
    m.uc.mem_write(low, struct.pack("<f", value))
    code = b""
    for p in low_men:
        code += b"\x81\xf9" + struct.pack("<I", p) + b"\x75\x07\xd9\x05" + struct.pack("<I", low) + b"\xc3"
    code += b"\x52\x0f\xb6\x51\x35"                                     # the displaced push edx; movzx edx, [ecx+0x35]
    code += b"\xe8" + struct.pack("<i", 0x246D60 - (stub + len(code) + 5)) + b"\xc3"
    m.uc.mem_write(stub, code)
    m.uc.mem_write(0x246D80, b"\xe9" + struct.pack("<i", stub - 0x246D85))
    m.uc.ctl_flush_tb()


class Sites(unittest.TestCase):
    def test_revision_and_the_release_remove_call(self):
        """KP1: 0x2BD906's `call 0xC3EB0` (retail, pinned) calls economy_remove_guard; nothing else at 0x2BD900."""
        self.assertEqual(economy.REVISION, 19)   # integration round 3: 14 -> 15 (roster_n fullback step), 16 (fullback on IR), 17 (the full club's fullback; test_b81_economy_revision_pins)
        retail = retail_bytes()
        self.assertEqual(XbeImage(retail).read(0x2BD906, 5), bytes.fromhex("e8a565e0ff"))
        applied = XbeImage(economy.apply(retail)[0])
        call = applied.read(0x2BD906, 5)
        self.assertEqual(call[0], 0xE8)
        self.assertEqual(0x2BD906 + 5 + struct.unpack_from("<i", call, 1)[0], economy.SYMBOLS["economy_remove_guard"])
        self.assertEqual(applied.read(0x2BD900, 6), XbeImage(retail).read(0x2BD900, 6))
        self.assertIn(economy.KP1_SITE, economy.REVISION_14_NEW)
        self.assertEqual(economy.PINS[economy.KP1_SITE], hashlib.sha256(bytes.fromhex("e8a565e0ff")).hexdigest())

    def test_the_new_windows_are_unreferenced_retail_functions(self):
        from tools.franchise_economy import dead_code
        retail = retail_bytes()
        windows = {va: dead_code.WINDOWS[va] for va in economy.R14_WINDOW_PINS}
        self.assertTrue(windows)
        image = XbeImage(retail)
        for va, (size, digest) in windows.items():
            self.assertEqual(hashlib.sha256(image.read(va, size)).hexdigest(), digest)
            self.assertEqual(economy.R14_WINDOW_PINS[va], digest)
        self.assertEqual({k: v for k, v in dead_code.references(retail, windows).items() if v}, {})

    def test_a_revision_13_image_upgrades_in_place(self):
        """An image with every revision-13 window and the new windows and site retail reads "legacy" and upgrades."""
        retail = retail_bytes()
        applied = economy.apply(retail)[0]
        image, out = XbeImage(applied), bytearray(applied)
        from tests.franchise_economy_revision13 import WINDOWS as R13
        for va, code in R13.items():
            at = image.offset(va, len(code))
            out[at:at + len(code)] = code
        for site in economy.sites():
            if site.va in economy.REVISION_14_NEW or site.va in getattr(economy, "REVISION_17_NEW", ()):   # r17's window too
                at = image.offset(site.va, len(site.patched))
                out[at:at + len(site.patched)] = XbeImage(retail).read(site.va, len(site.patched))
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        for section in _sections(bytes(out)):
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
        self.assertEqual(economy.status(bytes(out)), "legacy")
        upgraded = economy.apply(bytes(out))[0]
        self.assertEqual(economy.status(upgraded), "applied")
        self.assertEqual(upgraded, applied)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class KP1(CoverMachine, unittest.TestCase):
    """The native release 0x2BD900 ignored its remove's result: with the remove refused (the arena's or the squad's slot
    remove refuses a roster without the squad marker, or with an unreadable reserve block; a stub here, `xor eax, eax; ret`
    at 0xC3A90) the man went to free agency and lost his contract while his club still listed him."""

    def refuse(self, m):
        m.uc.mem_write(REMOVE_AT, b"\x31\xc0\xc3")
        m.uc.ctl_flush_tb()

    def snapshot(self, m, team, p):
        return (self.members(m, team), p in self.free(m), bytes(m.uc.mem_read(p, 84)), len(self.free(m)))

    def refused(self, console):
        m, team = self.league(kicker="ok", size=52)
        if console:
            on_console_stack(m)
        p = self.members(m, team)[7]
        before = self.snapshot(m, team, p)
        self.assertFalse(before[1])
        self.refuse(m)
        result = m.call(RELEASE, ecx=team, edx=p, args=(1, 1), budget=50_000_000)
        self.assertEqual(result, 0)
        self.assertEqual(self.snapshot(m, team, p), before)          # still listed once, not a free agent, contract kept

    def test_a_refused_remove_releases_nobody(self):
        self.refused(console=False)

    def test_a_refused_remove_releases_nobody_on_a_console_stack(self):
        self.refused(console=True)

    def test_the_economy_release_with_a_refused_remove(self):
        m, team = self.league(kicker="ok", size=52)
        p = self.members(m, team)[9]
        before = self.snapshot(m, team, p)
        self.refuse(m)
        m.call(economy.SYMBOLS["economy_release"], ecx=team, edx=p, budget=50_000_000)
        self.assertEqual(self.snapshot(m, team, p), before)

    def test_a_release_still_releases(self):
        """Regression guard (passes on c6c32e654 too): a man the remove takes off goes to free agency with no contract."""
        for console in (False, True):
            with self.subTest(console=console):
                m, team = self.league(kicker="ok", size=52)
                if console:
                    on_console_stack(m)
                p = self.members(m, team)[7]
                m.call(RELEASE, ecx=team, edx=p, args=(1, 1), budget=50_000_000)
                self.assertNotIn(p, self.members(m, team))
                self.assertIn(p, self.free(m))
                self.assertEqual(m.uc.mem_read(p + 0x24, 1)[0] & 15, 0)

    def test_a_man_off_the_active_list_still_goes_to_free_agency(self):
        """Regression guard: the ownership guard detaches an injured-reserve or squad man, then lets the release run with
        him off the active list (0xC3EB0 finds nobody); the release still puts him in free agency."""
        for console in (False, True):
            with self.subTest(console=console):
                m, team = self.league(kicker="ok", size=52)
                if console:
                    on_console_stack(m)
                p = self.members(m, team)[7]
                self.assertTrue(m.call(REMOVE, ecx=team, edx=p))
                m.call(RELEASE, ecx=team, edx=p, args=(1, 1), budget=50_000_000)
                self.assertIn(p, self.free(m))
                self.assertEqual(m.uc.mem_read(p + 0x24, 1)[0] & 15, 0)

    def test_the_pro_bowl_roster_case(self):
        """76001: a Pro Bowl roster (team slot 49, the same records as their clubs' lists) whose slot remove refuses: the
        man stays on both lists and is no free agent."""
        m, team = self.league(kicker="ok", size=52)
        pro = m.team_base + 500 * 49
        men = [m.get(m.team_base + 500 * c + 4 * 3) for c in range(1, 11)]
        for i, p in enumerate(men):
            m.put(pro + 4 * i, p)
        m.uc.mem_write(pro + 0x11C, bytes([len(men)]))
        self.refuse(m)
        m.call(RELEASE, ecx=pro, edx=men[0], args=(1, 1), budget=50_000_000)
        self.assertEqual(self.members(m, pro), men)
        self.assertIn(men[0], self.members(m, m.team_base + 500))
        self.assertNotIn(men[0], self.free(m))


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class QB1(CoverMachine, unittest.TestCase):
    """No economy release names the club's last quarterback fit to play. Club 0 with three QBs: A hurt at depth row 0 (the
    smart cut never takes him), B hurt at row 1, C fit to play and the lowest rated. On c6c32e654 the smart cut, the trim
    and the cap release each take C, leaving no fit quarterback."""

    def room(self, qbs=3):
        from tests.mod_editor.test_b81_kp_cover import SmartCut
        m, team = SmartCut.club_with(self, QB, qbs)
        men = sorted(self.at(m, team, QB), key=lambda p: -self.rating(m, p))
        a, b, c = men[0], men[1], men[-1]
        hurt(m, a); row(m, a, 0)
        hurt(m, b); row(m, b, 1)
        row(m, c, 2)
        m.uc.ctl_flush_tb()
        return m, team, a, b, c

    KEEP = (2, 1, 1, 6, 6, 2, 2, 3, 1, 3, 0, 5, 2, 3, 4, 4, 4)

    def test_the_smart_cut_keeps_the_last_fit_qb(self):
        for console in (False, True):
            with self.subTest(console=console):
                m, team, a, b, c = self.room()
                if console:
                    on_console_stack(m)
                n = self.count(m, team)
                m.call(SMART_CUT, ecx=team, edx=n - 1, budget=400_000_000)
                self.assertIn(c, self.members(m, team))
                self.assertEqual(self.count(m, team), n - 1)
                self.assertNotIn(b, self.members(m, team))                # the hurt backup goes instead

    def test_a_fit_qb_beside_another_may_go(self):
        """Regression guard: with two fit QBs the lowest-rated one is the cut's, as before."""
        m, team, a, b, c = self.room()
        m.put(b + 0x20, m.get(b + 0x20) & 0x003FFFFF)                     # B fit again
        rate(m, [c])
        n = self.count(m, team)
        m.call(SMART_CUT, ecx=team, edx=n - 1, budget=400_000_000)
        self.assertNotIn(c, self.members(m, team))

    def test_the_trim_keeps_the_last_fit_qb(self):
        m, team, a, b, c = self.room()
        rate(m, [c])                                                      # C is the lowest-rated man of the club
        for p in self.members(m, team):
            if not m.uc.mem_read(p + 0x24, 1)[0] & 15:
                one_year(m, p)
        one_year(m, c, value=3000)                     # paid over twice the minimum: the trim at the floor may take him
        m.call(0xC3F00, ecx=team)
        n = self.count(m, team)
        m.put(CAP, m.get(team + 0x124) - 20000)                           # far over the cap: restructures cannot clear it,
        m.call(economy.SYMBOLS["economy_reconcile"], ecx=team, budget=4_000_000_000)   # the trim releases by rating
        self.assertLess(self.count(m, team), n - 1)                       # it did release men
        self.assertIn(c, self.members(m, team))

    def test_the_cap_release_keeps_the_last_fit_qb(self):
        """economy_vet_pick (the stage-6 veteran cut, economy_clear_cap): C's charge alone clears the overage."""
        m, team, a, b, c = self.room()
        raw = bytearray(m.uc.mem_read(c, 84))
        raw[0x27] = (raw[0x27] & 0xF0) | 3
        raw[0x24] = (raw[0x24] & 0xF0) | 3
        struct.pack_into("<H", raw, 10, 60000)
        m.uc.mem_write(c, bytes(raw))
        m.call(0xC3F00, ecx=team)
        pick = m.call(economy.SYMBOLS["economy_vet_pick"], ecx=team, edx=9000, budget=200_000_000)
        self.assertNotEqual(pick, 0)
        self.assertNotEqual(pick, c)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class QB5(CoverMachine, unittest.TestCase):
    """In camp and the preseason a club with no quarterback fit to play signs one past the gate's 53 (to 65), and a camp
    full to 65 makes room. On c6c32e654 the gate refuses at 54+ and nobody is released."""

    def camp(self, size, *, fit_qb=False, stage=7):
        m, team = self.league(kicker="ok", size=52, stage=stage, room=40000)
        lst = m.root + 0x38
        for p in self.free(m):
            if self.count(m, team) >= size:
                break
            if m.uc.mem_read(p + 0x35, 1)[0] in (QB, K, P) or m.uc.mem_read(p + 0x35, 1)[0] >= 17:
                continue
            one_year(m, p)
            m.call(0x2425C0, ecx=lst, edx=p)
            self.assertTrue(m.call(0xC3EE0, ecx=team, edx=p))
        for i, q in enumerate(self.at(m, team, QB)):
            if not (fit_qb and i == 0):
                hurt(m, q, weeks=4)
        m.call(0xC3F00, ecx=team)
        m.put(CAP, m.get(team + 0x124) + 40000)
        m.uc.ctl_flush_tb()
        return m, team

    def sign(self, m, team, pos):
        return m.call(SIGN, args=(team, pos, 0xFFFF, m.ARENA + MENU_OFFSET), budget=400_000_000)

    def test_a_camp_club_with_no_fit_qb_signs_one_past_53(self):
        for size in (54, 60, 64):
            with self.subTest(size=size):
                m, team = self.camp(size)
                self.assertTrue(self.sign(m, team, QB))
                self.assertEqual(self.count(m, team), size + 1)

    def test_a_club_with_a_fit_qb_keeps_the_count_test(self):
        """Regression guard: a fit quarterback on the list, the gate refuses at 54+ as before."""
        m, team = self.camp(58, fit_qb=True)
        self.assertFalse(self.sign(m, team, QB))
        self.assertEqual(self.count(m, team), 58)

    def test_in_season_the_count_test_stays(self):
        """Regression guard: in stage 8 a club at 54 (never in practice) with no fit QB is refused, as before."""
        m, team = self.camp(54, stage=8)
        self.assertFalse(self.sign(m, team, QB))

    def test_a_camp_full_to_65_makes_room_for_the_floor(self):
        """The after-stage pass (economy_clubs, upkeep) releases one non-starter (never a QB, K or P) from a camp (stage 6)
        or preseason (stage 7) roster full to 65 with no fit QB, so the floor's signing then passes the gate."""
        for stage in (6, 7):
            with self.subTest(stage=stage):
                m, team = self.camp(65, stage=stage)
                self.assertEqual(self.count(m, team), 65)
                for t in range(1, 32):
                    m.put(0xE5775C + 4 * t, 1)                            # only club 0 is the computer's
                before = self.members(m, team)
                m.call(economy.SYMBOLS["economy_clubs"], ecx=m.ARENA + MENU_OFFSET, edx=0, budget=4_000_000_000)
                gone = [p for p in before if p not in self.members(m, team)]
                self.assertTrue(gone)
                self.assertTrue(all(m.uc.mem_read(p + 0x35, 1)[0] not in (QB, K, P) for p in gone))
                self.assertLessEqual(self.count(m, team), 64)
                self.assertTrue(self.sign(m, team, QB))


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class EC1(CoverMachine, unittest.TestCase):
    """In season a long-unsigned starter-grade man no club below 53 can sign goes to a full computer club he would start for,
    which cuts to 52 first: once per club every four weeks ((week + club) % 4 == 0). On c6c32e654 he stays unsigned."""

    def league_full(self, week):
        m, team = self.league(kicker="ok", size=53, stage=8, room=40000)
        for t in range(1, 32):
            m.put(0xE5775C + 4 * t, 1)                                    # only club 0 is the computer's
        m.put(WEEK, week)
        # a fit free agent rated over 0.70 who would start for club 0 (fewer men at least as good at his position than
        # its minimum: the native table + the modern steps), unsigned 3 weeks; every other free agent unsigned 0 weeks,
        # so he is the only prove-it man this week
        steps = {5: 1, 6: 1, 9: 1}
        best = None
        for p in self.free(m):
            pos = m.uc.mem_read(p + 0x35, 1)[0]
            raw = bytearray(m.uc.mem_read(p, 84))
            raw[0x25] &= 31
            m.uc.mem_write(p, bytes(raw))
            if pos in (QB, K, P) or pos >= 17 or unfit(m, p) or not self.rating(m, p) > 0.70:
                continue
            better = sum(self.rating(m, q) >= self.rating(m, p) for q in self.at(m, team, pos))
            if better < m.get(0x521C68 + 4 * pos) + steps.get(pos, 0) and (best is None or self.rating(m, p) > self.rating(m, best)):
                best = p
        self.assertIsNotNone(best)
        raw = bytearray(m.uc.mem_read(best, 84))
        raw[0x25] = (raw[0x25] & 31) | (3 << 5)
        m.uc.mem_write(best, bytes(raw))
        return m, team, best

    def week(self, m):
        m.call(economy.SYMBOLS["economy_week"], ecx=m.ARENA + MENU_OFFSET, edx=0, args=(0, 0), budget=4_000_000_000)

    def test_a_full_club_cuts_and_signs_in_its_week(self):
        m, team, man = self.league_full(week=4)
        self.week(m)
        self.assertIn(man, self.members(m, team))
        self.assertLessEqual(self.count(m, team), 53)

    def test_not_in_the_clubs_other_weeks(self):
        """Regression guard (passes on c6c32e654 too): weeks 5, 6 and 7 are not club 0's."""
        for week in (5, 6, 7):
            with self.subTest(week=week):
                m, team, man = self.league_full(week=week)
                self.week(m)
                self.assertNotIn(man, self.members(m, team))
                self.assertEqual(self.count(m, team), 53)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class KN4(CoverMachine, unittest.TestCase):
    """After a playoff week's games a computer club under 50 (injured-reserve moves) refills to the 50-player floor
    (stage 8's upkeep). On c6c32e654 the playoff pass only covers K and P, and the club stays at 47."""

    def test_a_playoff_club_under_50_refills(self):
        m, team = self.league(kicker="ok", size=47, stage=9, room=40000)
        for t in range(1, 32):
            m.put(0xE5775C + 4 * t, 1)
        m.call(economy.SYMBOLS["economy_cover_all"], ecx=m.ARENA + MENU_OFFSET, budget=4_000_000_000)
        self.assertGreaterEqual(self.count(m, team), 50)

    def test_a_full_playoff_club_is_left_alone(self):
        """Regression guard: a club at 53 with room and enough fit men everywhere keeps its list. The retail roster splits
        the linebackers; the release roster has them all at one position, and revision 19 counts them there."""
        m, team = self.league(kicker="ok", size=53, stage=9, room=40000)
        for p in self.members(m, team):
            if m.uc.mem_read(p + 0x35, 1)[0] == 10:
                m.uc.mem_write(p + 0x35, bytes([11]))
        for t in range(1, 32):
            m.put(0xE5775C + 4 * t, 1)
        before = self.members(m, team)
        m.call(economy.SYMBOLS["economy_cover_all"], ecx=m.ARENA + MENU_OFFSET, budget=4_000_000_000)
        self.assertEqual(self.members(m, team), before)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class MN2(unittest.TestCase):
    """The squad fill on the kept 2027 preseason image (stage 7, the practice squad runtime installed) with every current
    economy site: no squad man wears a number an active club-mate wears. On c6c32e654 the fill kept the free agent's
    number, so some did."""

    from tests.mod_editor import test_b81_squads_economy as _squads
    from tests.mod_editor import test_b81_practice_squad_fill as _fill
    setUpClass = classmethod(_fill.KeptPreseasonImage.setUpClass.__func__)
    machine = _squads.SixteenAndPromotion.machine
    state = staticmethod(_fill.KeptPreseasonImage.state)
    gate = _fill.KeptPreseasonImage.gate

    def test_no_squad_man_shares_an_active_club_mates_number(self):
        m = self.machine()
        self._squads.reserves_on(m)
        before, _ = self.state(m)
        after, _ = self.gate(m)
        number = lambda p: (m.get(p + 0x20) >> 3) & 0x7F
        clashes, added = [], 0
        for c, club in enumerate(after):
            if club["human"]:
                continue
            worn = {number(p) for p in club["active"]}
            new = [p for p in club["squad"] if p not in set(before[c]["squad"])]
            added += len(new)
            clashes += [(c, number(p)) for p in new if number(p) in worn]
        self.assertGreater(added, 200)
        self.assertEqual(clashes, [])


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class LA8(CoverMachine, unittest.TestCase):
    """Halfback depth: the economy's HB minimum is 3 (fills, the draft need, club_level; the keep target stays 3: a keep
    target of 4 carried 3.48 HBs a club in the pilot). On c6c32e654 the minimum was the native 2."""

    def test_the_tables(self):
        from mod_editor.core.nfl2k5_franchise_economy_code import WINDOWS
        at = WINDOWS[0x3C0920].index(bytes((3, 30, 30, 30, 30, 30, 30, 30, 2)))   # cut_rows row 0 (the maxima)
        self.assertEqual(at, 0x1D2)                                        # cut_rows keeps its revision-7 address
        rows, steps = WINDOWS[0x3C0920][at:at + 68], WINDOWS[0x3C0920][at - 34:at]   # cut_rows[4][17]; depth_step[2][17] before it
        self.assertEqual(rows[17 + HB], 3)                                 # keep (unchanged)
        self.assertEqual(rows[34 + HB], 3)                                 # minimum (unchanged)
        self.assertEqual(steps[HB], 1)                                     # depth_step[0]: retail minimum 2 + 1
        self.assertEqual(steps[8], 0xFF)                                   # FB: retail minimum 1 - 1 = 0 = cut_min
        self.assertEqual(steps[:17], bytes((0, 0, 0, 0, 0, 1, 1, 1, 0xFF, 1, 0, 0, 0, 0, 0, 0, 0)))
        self.assertEqual(economy.SYMBOLS["economy_draft_min"], 0x264AC0)   # roster_o: reads depth_step at its old address
        kp = WINDOWS[0x357960]
        keep = bytes((30, 30, 30, 6, 6, 2, 2, 3, 1, 3, 3, 5, 2, 3, 4, 4, 4))
        self.assertIn(keep, kp)

    def test_a_club_with_two_halfbacks_signs_a_third(self):
        m, team = self.league(kicker="ok", size=52, stage=8, room=40000)
        for t in range(1, 32):
            m.put(0xE5775C + 4 * t, 1)                                    # only club 0 is the computer's
        while len(self.at(m, team, HB)) > 2:
            m.call(RELEASE, ecx=team, edx=self.at(m, team, HB)[-1], args=(1, 0))
        m.call(0xC3F00, ecx=team)
        m.put(CAP, m.get(team + 0x124) + 40000)
        one = struct.unpack("<I", struct.pack("<f", 1.0))[0]
        m.call(economy.SYMBOLS["economy_week"], ecx=m.ARENA + MENU_OFFSET, edx=0, args=(one, 0), budget=4_000_000_000)
        self.assertGreaterEqual(len(self.at(m, team, HB)), 3)


class EC4(unittest.TestCase):
    """decline_age (the price's aging, the cap casualties' "past his position's age") is the league-aging lane's turning
    age less one (league-aging/TURNING_AGES.txt), so the decline starts at the turning age. On c6c32e654 it was the old
    years-pro rule (QB 33, K/P 35, WR/CB 28, ...)."""

    TURNING = {QB: 29, K: 33, P: 33, WR: 26, 4: 26, 5: 26, 6: 26, HB: 25, 8: 27, 9: 26, 10: 26, 11: 26,
               12: 27, 13: 27, 14: 27, 15: 26, 16: 26}

    def test_decline_age_is_the_turning_age_less_one(self):
        data = json.loads((_REPO_ROOT / "data/nfl2k5_franchise_economy.json").read_text())
        self.assertEqual(data["revision_10"]["aging"]["decline_age"], [self.TURNING[p] - 1 for p in range(17)])

    def test_the_built_table_carries_it(self):
        from tools.franchise_economy.assemble import r10_tables
        data = json.loads((_REPO_ROOT / "data/nfl2k5_franchise_economy.json").read_text())
        header = r10_tables(data)
        line = next(x for x in header.splitlines() if " decline_age[]" in x)
        self.assertIn("{" + ",".join(str(self.TURNING[p] - 1) for p in range(17)) + "}", line)

    @unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
    def test_aging_curve_starts_at_turning_age_without_deflating_prime_veterans(self):
        """b81 economy2 fix round (A1/A2/E1/E3): with decline_age moved ~3.8 years earlier to turning_age - 1, a linear
        20/256 (7.8%/yr) slope slashed 28-32 year old veterans by 25-40% (panel-7430f2639: E1 room 21.36%, E3 p99 9.03%,
        A2 30+ payroll share -7.1 pts). The quadratic curve starts falling right at turning_age, reaches the 25% floor
        for deep-30s veterans, and keeps prime/30-year-old star valuations near the revision-10 market level."""
        from tools.franchise_economy.probe import start
        patched, _ = economy.apply(retail_bytes())
        m = start(retail_roster(), patched)
        m.put(CAP, economy.GAME_CAP)
        m.put(0xE576B8, 0)
        m.put(0xE576A4, 2)
        p = m.ARENA + 0x190000
        season = m.get(0x247AC7) + 1

        def price_at(pos, age, aging=1):
            b = bytearray(84)
            b[8] = 4
            b[0x24:0x28] = bytes((2, 6, 2, 2))
            b[0x35] = pos
            b[0x38:] = bytes([99] * (84 - 0x38))
            struct.pack_into("<I", b, 24, ((season - age) % 100) << 21)
            m.uc.mem_write(p, bytes(b))
            return m.call(0x2BD440, ecx=p, edx=0, args=(0, aging, 0), budget=50_000_000) & 0xFFFF

        # WR (turning age 26, decline_age 25) and QB (turning age 29, decline_age 28):
        # 1) strictly starts falling at turning_age
        wr_base, wr_turn = price_at(WR, 25), price_at(WR, 26)
        qb_base, qb_turn = price_at(QB, 28), price_at(QB, 29)
        self.assertEqual(wr_base, price_at(WR, 25, aging=0))
        self.assertEqual(qb_base, price_at(QB, 28, aging=0))
        self.assertLess(wr_turn, wr_base)
        self.assertLess(qb_turn, qb_base)
        # 2) prime and age-30 stars keep >= 90% (WR at 30, over=5) and >= 95% (QB at 31, over=3);
        #    fails on 7430f2639 where linear 20/256 gave 60.9% for a 30yo WR and 76.6% for a 31yo QB
        wr_30, qb_31 = price_at(WR, 30), price_at(QB, 31)
        self.assertGreaterEqual(wr_30 / wr_base, 0.90, (wr_30, wr_base))
        self.assertGreaterEqual(qb_31 / qb_base, 0.95, (qb_31, qb_base))
        # 3) monotonically declines and reaches the 25% floor in deep 30s/40s
        wr_35, wr_42 = price_at(WR, 35), price_at(WR, 42)
        self.assertLess(wr_35, wr_30)
        self.assertLess(wr_42, wr_35)
        self.assertAlmostEqual(wr_42 / wr_base, 0.25, places=2)

    @unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
    def test_price_scale_108_applied_in_native_price_of(self):
        """b81 economy2 last-mile tune (A1-E1): 8f1c49b1c at price_scale 1.05 left E1_room_all at 5.0112% (> 5.0%)
        because EC4's 5-year earlier OL/DT decline_age plus LA8's +0.37 HBs/club lowered 2028-35 payroll by 1.34% of cap.
        Raising price_scale to 1.08 brings E1_room_all cleanly to ~4.3% (every year 2027-35 < 4.7%). Fails on 8f1c49b1c."""
        from tools.franchise_economy.probe import start
        data = json.loads((_REPO_ROOT / "data/nfl2k5_franchise_economy.json").read_text())
        self.assertEqual(data["revision_10"]["price"]["price_scale"], 1.08)
        patched, _ = economy.apply(retail_bytes())
        m = start(retail_roster(), patched)
        m.put(CAP, economy.GAME_CAP)
        m.put(0xE576B8, 0)
        m.put(0xE576A4, 2)
        p = m.ARENA + 0x190000
        season = m.get(0x247AC7) + 1
        b = bytearray(84)
        b[8] = 4
        b[0x24:0x28] = bytes((2, 6, 2, 2))
        b[0x35] = QB
        b[0x38:] = bytes([99] * (84 - 0x38))
        struct.pack_into("<I", b, 24, ((season - 26) % 100) << 21)
        m.uc.mem_write(p, bytes(b))
        top_qb = m.call(0x2BD440, ecx=p, edx=0, args=(0, 1, 0), budget=50_000_000) & 0xFFFF
        # Rank-1 QB curve = 24.5% of GAME_CAP (75300): 2450 * (75300 // 100) // 100 * 108 // 100 = 19923
        self.assertEqual(top_qb, 2450 * (economy.GAME_CAP // 100) // 100 * 108 // 100)


class BuildRouteRbRollTests(unittest.TestCase):
    """b81 economy2 fix round (F2): the real in-place routes (edit-sim-qb and edit-gadget; update-v09 already upgrades
    through _sportscenter_news_upgrade) must upgrade an earlier 2% RB carry rotation (nfl2k5_sim_rb_injuries_b81) to
    the current 8% rotation in place. Fails on 7430f2639, where edit-sim-qb left rb status 'previous'."""

    def test_edit_sim_qb_and_edit_gadget_upgrade_previous_rb_roll(self):
        from unittest import mock
        from mod_editor.core import (
            mod_build,
            nfl2k5_gadget_play as gadget,
            nfl2k5_k128 as k128,
            nfl2k5_lineup_roles as lineup,
            nfl2k5_sim_qb_injuries as sim_qb,
            nfl2k5_sim_rb_injuries as rb,
            nfl2k5_sim_rb_injuries_b81 as rb_b81,
            nfl2k5_sim_realism as sim_real,
            nfl2k5_xbe_space as space,
        )
        base, _ = space.apply(
            retail_bytes(),
            k128.REQUESTS + sim_real.REQUESTS + sim_qb.REQUESTS + rb_b81.REQUESTS,
            scaleout=True,
        )
        base, _ = k128.apply(base, require=True, early=True, roster_heap=True)
        base, _ = rb_b81.apply(base)
        base, _ = sim_real.apply(base)
        base, _ = sim_qb.apply(base, "realistic")
        self.assertEqual((rb.status(base), rb.previous_revision(base)), ("previous", "b81"))

        seen_qb = []
        orig_verify = mod_build._verify_sim_qb_injuries

        def capture_qb(plan, module, payload):
            seen_qb.append(payload)
            return orig_verify(plan, module, payload)

        receipt_qb = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_verify_sim_qb_injuries", side_effect=capture_qb), \
                mock.patch.object(mod_build, "_sim_qb_stability", return_value=(None, None)), \
                mock.patch.object(mod_build, "_qb_room_plan", return_value=(None, None, None)), \
                mock.patch.object(mod_build, "_cpu_trades_plan", return_value=(None, None)):
            ok = mod_build._edit_installed_sim_qb(
                mod_build.sim_qb_disc_edit("s.iso", "t.iso", "realistic"),
                Path("s.iso"), Path("t.iso"), base, receipt_qb, lambda *_: None,
                preflight=True, consume=False, reference=None,
            )
        self.assertTrue(ok)
        self.assertEqual(rb.status(seen_qb[-1]), "applied")
        self.assertTrue(receipt_qb["sim_qb_source_update"].get("sim_rb_injuries_upgraded"))

        # edit-gadget route as well
        gbase = base
        receipt_g = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_gadget_resources", return_value={}), \
                mock.patch.object(lineup, "status", return_value="applied"), \
                mock.patch.object(gadget, "preflight", return_value=None), \
                mock.patch.object(gadget, "apply", side_effect=lambda p, _b: (p, {"status": "applied"})), \
                mock.patch.object(gadget, "status", return_value="retail"):
            ok_g = mod_build._edit_installed_gadget(
                mod_build.gadget_disc_edit("s.iso", "t.iso", enabled=True),
                Path("s.iso"), Path("t.iso"), gbase, receipt_g, lambda *_: None,
                preflight=True, consume=False, reference=None,
            )
        self.assertTrue(ok_g)
        self.assertTrue(receipt_g["gadget_source_update"].get("sim_rb_injuries_upgraded"))
        # Verify the actual upgraded bytes match rb.apply(gbase) (8% carry rotation)
        expected_rb, _ = rb.apply(gbase)
        self.assertEqual(rb.status(expected_rb), "applied")
        self.assertEqual(receipt_g["gadget_source_update"]["result_sha256"],
                         hashlib.sha256(expected_rb).hexdigest())


if __name__ == "__main__":
    unittest.main()
