"""b778 fa2: restructures, a 50-player floor, minimum-salary depth and one-year prove-it deals
(franchise economy revision 3; PROVED OFFLINE in Unicorn on the pinned retail executable and roster).

Noah (10/22): "We should allow contract restructures if possible, as well as hold teams to a minimum of 50
players. They should never have less than 50. We should make it so lower level players usually accept a
veteran minimum ... players shouldn't just sit as a free agent with a high overall because nobody can afford
them ... they'd probably just sign a one-year deal".
"""
from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import struct
import unittest

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_franchise_economy_code as code
from mod_editor.core import nfl2k5_practice_squad as squad
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import retail_bytes, retail_roster, HAVE_UC
from tests.franchise_economy_legacy import release_caller  # noqa: E402

MENU = 0x2000000 + 0x1A0000


class Revision3ImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.current, cls.receipt = economy.apply(cls.retail)

    def test_revision_three_sites(self):
        self.assertIn(economy.REVISION, (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19))   # b779 rc1 revision 4 / b780 revision 5 / hunt1 6 keep every revision-3 site; b81 to 14 (squads + economy2)
        image = XbeImage(self.current)
        self.assertEqual(image.read(economy.USER_FLOOR, 7), bytes.fromhex("80b91c01000032"))
        text = image.read(0xE891F0, 120).decode("utf-16-le").split("\0")[0]
        self.assertEqual(text, "The %s %s must have at least 50 players.")
        self.assertEqual(image.read(economy.OFFER_DAYS_SEED, 13), bytes.fromhex("5fc6460900") + b"\x90" * 8)
        self.assertEqual(struct.unpack("<I", image.read(economy.STAGE6_CASE, 4))[0], code.SYMBOLS["economy_stage6"])
        for site, symbol in ((economy.AFTER_STAGE, "economy_after"), (economy.EXPIRING_RELEASE, "economy_expire"),
                             (economy.FA_RETIREMENT, "economy_fa_retire")):
            call = image.read(site, 5)
            self.assertEqual(site + 5 + struct.unpack("<i", call[1:])[0], code.SYMBOLS[symbol])
        self.assertEqual(code.SYMBOLS["economy_week"], 0x323870)
        self.assertEqual(code.SYMBOLS["economy_fill_gate"], 0x31E605)   # the practice-squad chain target
        for va, window in code.WINDOWS.items():
            self.assertEqual(image.read(va, len(window)), window)

    def test_retired_library_functions_are_unreferenced(self):
        from tools.franchise_economy import dead_code
        report = dead_code.verify(self.retail)
        self.assertEqual(report["references"], 0)
        self.assertEqual(report["tls_callbacks"], [])
        self.assertTrue(report["kernel_imports_all_ordinals"])
        self.assertGreater(report["kernel_imports"], 100)
        self.assertEqual(sorted(int(k, 16) for k in report["windows"]),
                         sorted(va for va in code.WINDOWS if va in dead_code.WINDOWS))
        for va, (size, digest) in dead_code.WINDOWS.items():
            self.assertEqual(len(code.WINDOWS[va]), size)
            self.assertEqual(economy.PINS[va], digest)

    def test_revisions_one_and_two_read_legacy_and_upgrade_to_the_same_bytes(self):
        from tests.franchise_economy_legacy import legacy_image
        for revision in (1, 2):
            legacy = legacy_image(self.retail, revision)
            self.assertEqual(economy.status(legacy), "legacy", revision)
            upgraded, receipt = economy.apply(legacy)
            self.assertEqual(upgraded, self.current, revision)
            self.assertEqual(receipt.get("upgraded_from"), "legacy")
            combined = squad.apply(legacy)[0]
            self.assertEqual((economy.status(combined), squad.status(combined)), ("legacy", "applied"))
            self.assertEqual(economy.apply(combined)[0], squad.apply(self.current)[0])
            self.assertEqual(economy.revert(combined, self.retail)[0], squad.apply(self.retail)[0])

    def test_a_partial_revision_three_is_foreign(self):
        from tests.franchise_economy_legacy import legacy_image
        out = bytearray(legacy_image(self.retail, 2))
        image = XbeImage(bytes(out))
        site = next(s for s in economy.sites() if s.va == economy.USER_FLOOR)
        offset = image.offset(site.va, len(site.patched))
        out[offset:offset + len(site.patched)] = site.patched
        self.assertEqual(economy.status(bytes(out)), "foreign")

    @needs_elf32
    @unittest.skipUnless(platform.system() == "Linux",
                         "the template generator needs GNU i386 tools")
    def test_template_reproduces(self):
        from tools.franchise_economy import assemble
        self.assertEqual(assemble.generate(), Path(assemble.TARGET).read_text())


def machine():
    from tools.franchise_economy.probe import start
    m = start(retail_roster(), economy.apply(retail_bytes())[0])
    m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
    m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
    for team in range(32):          # every club CPU-run (a user club follows the native "CPU manages" flag)
        m.call(0xC4D30, ecx=m.team_base + 500 * team, edx=0)
    return m


def roster(m, team):
    return [m.get(team + 4 * i) for i in range(m.uc.mem_read(team + 0x11C, 1)[0])]


def charges(m, p):
    raw = bytes(m.uc.mem_read(p, 84))
    value, left, kind, bonus, length = struct.unpack_from("<H", raw, 10)[0], raw[0x24] & 15, raw[0x26] & 15, raw[0x26] >> 4, raw[0x27] & 15
    out = []
    for i in range(length - left, length):
        out.append(m.call(0xE6040, ecx=value, edx=kind, args=(bonus, i, length)) + m.call(0xE6020, ecx=value, edx=bonus, args=(length,)))
    return out


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class NativeRosterEconomyTests(unittest.TestCase):
    def test_restructure_keeps_the_money_and_moves_it_to_later_years(self):
        m = machine()
        team = m.team_base
        restructure = code.SYMBOLS["economy_restructure"]
        p = max((p for p in roster(m, team) if m.uc.mem_read(p + 0x24, 1)[0] & 15 >= 3),
                key=lambda p: struct.unpack("<i", struct.pack("<I", m.call(restructure, ecx=p, edx=0)))[0])
        before = charges(m, p)
        saving = m.call(code.SYMBOLS["economy_restructure"], ecx=p, edx=0)
        self.assertGreater(saving, 0)
        self.assertEqual(charges(m, p), before)                      # evaluation is read-only
        m.call(code.SYMBOLS["economy_restructure"], ecx=p, edx=1)
        after = charges(m, p)
        raw = bytes(m.uc.mem_read(p, 84))
        self.assertEqual((raw[0x26], raw[0x27] & 15), (0x26, len(before)))   # back-loaded, 20% bonus, years left
        self.assertEqual(before[0] - after[0], saving)
        self.assertLessEqual(abs(sum(after) - sum(before)), 10 * len(before))   # the same money (rounding)
        self.assertGreater(after[-1], before[-1])
        self.assertLessEqual(struct.unpack("<i", struct.pack("<I", m.call(code.SYMBOLS["economy_restructure"], ecx=p, edx=0)))[0], 0)

    def test_an_over_the_cap_club_restructures_before_it_releases_anyone(self):
        m = machine()
        team = m.team_base
        m.call(0xC3F00, ecx=team)
        count, payroll = m.uc.mem_read(team + 0x11C, 1)[0], m.get(team + 0x124)
        m.put(0xE3C278, payroll - 1500)                           # 6 million real dollars over
        released = []
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: released.append(m.reg("EDX")), begin=0x2BD900, end=0x2BD900)
        m.call(code.SYMBOLS["economy_reconcile"], ecx=team, budget=200_000_000)
        self.assertEqual(released, [])
        self.assertEqual(m.uc.mem_read(team + 0x11C, 1)[0], count)
        m.call(0xC3F00, ecx=team)
        self.assertLessEqual(m.get(team + 0x124), m.call(0x13ECA0, ecx=team, edx=1, args=(0,)))

    def test_clubs_are_filled_to_fifty_with_minimum_salaries(self):
        m = machine()
        clear_free_agent_weeks(m)
        team = m.team_base
        for p in sorted(roster(m, team), key=lambda p: m.call(0xE6380, ecx=p))[:8]:
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
        self.assertEqual(m.uc.mem_read(team + 0x11C, 1)[0], 45)
        before = set(roster(m, team))
        m.put(0xE576A4, 8)
        m.call(code.SYMBOLS["economy_week"], ecx=MENU, edx=0, args=(0, 0), budget=2_000_000_000)
        self.assertEqual(m.reg("ESP"), m.STACK + 4 + 8)
        self.assertGreaterEqual(m.uc.mem_read(team + 0x11C, 1)[0], 50)
        least = (885 + 3) // 4
        for p in set(roster(m, team)) - before:
            self.assertLessEqual(m.call(0xE6380, ecx=p), 2 * least)
        for t in range(32):
            self.assertGreaterEqual(m.uc.mem_read(m.team_base + 500 * t + 0x11C, 1)[0], 50)

    def test_the_user_club_gate_is_fifty(self):
        m = machine()
        team = m.team_base
        for n in (49, 50):
            m.uc.mem_write(team + 0x11C, bytes((n,)))
            self.assertEqual(m.call(0x2BF990, ecx=team), int(n >= 50))

    def test_an_unsigned_star_takes_a_one_year_deal_after_two_weeks(self):
        m = machine()
        clear_free_agent_weeks(m)
        team = m.team_base + 500 * 5
        star = max(roster(m, team), key=lambda p: (m.uc.mem_read(p + 0x35, 1)[0] == 0, m.call(0xE6380, ecx=p)))
        m.call(0x2BD900, ecx=team, edx=star, args=(1, 1))
        raw = bytearray(m.uc.mem_read(star, 84))
        raw[0x24] &= 0xF0
        raw[0x27] &= 0xF0
        m.uc.mem_write(star, bytes(raw))
        market = m.call(code.SYMBOLS["economy_value"], ecx=star, edx=0, args=(0, 1, 1)) & 0xFFFF
        m.put(0xE576A4, 8)
        m.call(code.SYMBOLS["economy_week"], ecx=MENU, edx=0, args=(0, 0), budget=2_000_000_000)
        self.assertEqual([t for t in range(32) if star in roster(m, m.team_base + 500 * t)], [])
        self.assertEqual(m.uc.mem_read(star + 0x25, 1)[0] >> 5, 1)
        # Two weeks unsigned: he asks no more than the best room on the table, never below his minimum.
        m.uc.mem_write(star + 0x25, bytes((m.uc.mem_read(star + 0x25, 1)[0] | 0x40,)))
        best = m.call(code.SYMBOLS["economy_best_room"], ecx=star, edx=0)
        ask = m.call(code.SYMBOLS["economy_value"], ecx=star, edx=0, args=(0, 1, 1)) & 0xFFFF
        self.assertEqual(ask, max(min(market, best), (1300 + 3) // 4))
        m.uc.mem_write(star + 0x25, bytes((m.uc.mem_read(star + 0x25, 1)[0] & 0x3F | 0x20,)))
        m.call(code.SYMBOLS["economy_week"], ecx=MENU, edx=0, args=(0, 0), budget=2_000_000_000)
        owners = [t for t in range(32) if star in roster(m, m.team_base + 500 * t)]
        self.assertEqual(len(owners), 1)
        raw = bytes(m.uc.mem_read(star, 84))
        self.assertEqual((raw[0x24] & 15, raw[0x27] & 15), (1, 1))
        self.assertLessEqual(m.call(0xE6380, ecx=star), market + 10)


class HurtProveIt(unittest.TestCase):
    """b81 #49 (economy revision 12): the prove-it deal never signs a hurt man. The quarterback room's page makes the
    native signing pass hurt men by, and the deal names its man only through the budget (his ask + 1), so it would sign
    another man in his place; revision 11 signed him hurt (76004, 2034, week 17: the Rams re-signed hurt 1255)."""

    @unittest.skipUnless(HAVE_UC, "Unicorn is required")
    def test_a_hurt_unsigned_star_takes_no_deal(self):
        m = machine()
        clear_free_agent_weeks(m)
        team = m.team_base + 500 * 5
        star = max(roster(m, team), key=lambda p: (m.uc.mem_read(p + 0x35, 1)[0] == 0, m.call(0xE6380, ecx=p)))
        m.call(0x2BD900, ecx=team, edx=star, args=(1, 1))
        raw = bytearray(m.uc.mem_read(star, 84))
        raw[0x24] &= 0xF0
        raw[0x27] &= 0xF0
        raw[0x25] = (raw[0x25] & 31) | 0x20                   # one week unsigned: this week's pass makes it two
        m.uc.mem_write(star, bytes(raw))
        m.put(star + 0x20, (m.get(star + 0x20) & 0x003FFFFF) | 0x80000000 | 3 << 22)
        m.put(0xE576A4, 8)
        m.call(code.SYMBOLS["economy_week"], ecx=MENU, edx=0, args=(0, 0), budget=2_000_000_000)
        self.assertEqual(m.uc.mem_read(star + 0x25, 1)[0] >> 5, 2)
        self.assertEqual([t for t in range(32) if star in roster(m, m.team_base + 500 * t)], [])


def clear_free_agent_weeks(m):
    lst = m.get(m.root + 0x3C)
    for i in range(m.get(m.root + 0x38)):
        p = m.get(lst + 4 * i)
        m.uc.mem_write(p + 0x25, bytes((m.uc.mem_read(p + 0x25, 1)[0] & 31,)))


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class ExpiringContractsAtTheFloorTests(unittest.TestCase):
    """The re-signing stage (0x323720) with one CPU club at 50 players, six of them lower-level players on
    expiring contracts that the retail renewal draw declines."""

    def run_resign(self, payload):
        from tools.franchise_economy.probe import start
        m = start(retail_roster(), payload)
        m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
        m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
        for t in range(32):
            m.call(0xC4D30, ecx=m.team_base + 500 * t, edx=0)
        team = m.team_base
        for p in roster(m, team)[50:]:
            m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
        members = roster(m, team)
        self.assertEqual(len(members), 50)
        cheap = sorted(members, key=lambda p: m.call(code.SYMBOLS["economy_value"] if "economy_value" in code.SYMBOLS
                                                     else 0x2BD440, ecx=p, edx=0, args=(0, 1, 0)) & 0xFFFF)[:6]
        for t in range(1, 32):                       # every other contract runs on: only this club re-signs
            for p in roster(m, m.team_base + 500 * t):
                raw = bytearray(m.uc.mem_read(p, 84))
                if not raw[0x24] & 15:
                    raw[0x24] |= 1
                    raw[0x27] = (raw[0x27] & 0xF0) | max(raw[0x27] & 15, 1)
                    m.uc.mem_write(p, bytes(raw))
        for p in members:
            raw = bytearray(m.uc.mem_read(p, 84))
            if p in cheap:
                raw[0x24] &= 0xF0                    # expiring
            elif not raw[0x24] & 15:
                raw[0x24] |= 1
                raw[0x27] = (raw[0x27] & 0xF0) | max(raw[0x27] & 15, 1)
            m.uc.mem_write(p, bytes(raw))
        m.call(0xC3F00, ecx=team)
        m.put(0xE3C278, m.get(team + 0x124) + 5000)
        m.put(0xE576A4, 2)
        # Narrower claim: the retail renewal draw (0x322790) declines every expiring player here.
        m.leaf(0x322790, lambda: m.ret(pop=4), reason="renewal draw declines (test scenario)")
        m.call(0x323720, ecx=MENU, budget=2_000_000_000)
        return [p in roster(m, team) for p in cheap], len(roster(m, team))

    def test_revision_two_releases_them(self):
        from tests.franchise_economy_legacy import legacy_image
        kept, count = self.run_resign(legacy_image(retail_bytes(), 2))
        self.assertEqual((kept, count), ([False] * 6, 44))

    def test_revision_three_keeps_the_club_at_fifty(self):
        kept, count = self.run_resign(economy.apply(retail_bytes())[0])
        self.assertEqual(kept, [True] * 6)
        self.assertEqual(count, 50)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class FreeAgentsSurviveTheNewLeagueYearTests(unittest.TestCase):
    """The retail retirement pass 0x2BDB00 with every free agent unsigned (contract value 0)."""

    def marked(self, payload):
        from tools.franchise_economy.probe import start
        m = start(retail_roster(), payload)
        m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
        lst, n = m.get(m.root + 0x3C), m.get(m.root + 0x38)
        agents = [m.get(lst + 4 * i) for i in range(n)]
        for p in agents:
            m.uc.mem_write(p + 10, b"\0\0")
        m.call(0x2BDB00, budget=2_000_000_000)
        retired = [p for p in agents if m.uc.mem_read(p + 8, 1)[0] & 8]
        return len(agents), retired, [m.uc.mem_read(p + 10, 2) for p in agents]

    def test_revision_two_retires_every_free_agent(self):
        from tests.franchise_economy_legacy import legacy_image
        n, retired, values = self.marked(legacy_image(retail_bytes(), 2))
        self.assertGreater(n, 100)
        self.assertEqual(len(retired), n)

    def test_revision_three_retires_them_on_age_and_rating_only(self):
        # The pass still retires the lowest-rated free agents (0x2BD0E0) when the roster file needs free
        # records for the draft class, so the pool keeps its best players instead of none.
        # b779 rc1: measured on the revision-3 bytes. Revision 4 no longer counts the create vacancies as class
        # records, so on this 241-agent retail roster the class needs every free agent (as retail does); the
        # 879-agent v0.7 roster keeps most of them (test_b779_rc1_roster_capacity).
        from tests.mod_editor.test_b779_rc1_roster_capacity import _revision_three
        current = economy.apply(retail_bytes())[0]
        n, retired, values = self.marked(_revision_three(current, retail_bytes()))
        self.assertLess(len(retired), n - 50)
        self.assertEqual(set(bytes(v) for v in values), {b"\0\0"})   # the lent unit is returned
        n4, retired4, values4 = self.marked(current)
        self.assertEqual(set(bytes(v) for v in values4), {b"\0\0"})


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class RestructureBeforeTheVeteranCutTests(unittest.TestCase):
    """Stage 6 near the cap: a 12-year veteran paid far over 2.1 x his market value (the retail cut's target) and a
    star quarterback on a 6-year deal that a restructure can lower; every other contract has one year left."""

    def run_stage_six(self, payload):
        from tools.franchise_economy.probe import start
        from tests.franchise_economy_legacy import no_restructure_room
        m = start(retail_roster(), payload)
        m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
        m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
        team = m.team_base
        vet, star = roster(m, team)[:2]
        m.put(0xE576B8, 1)
        raw = bytearray(m.uc.mem_read(star, 84))
        struct.pack_into("<H", raw, 10, 40000)                 # 6 years, 400M real: 16,667 game a season
        raw[0x24] = (raw[0x24] & 0xF0) | 6
        raw[0x25] = (raw[0x25] & 0xE0) | 6
        raw[0x26] = 2
        raw[0x27] = (raw[0x27] & 0xF0) | 6
        raw[0x35] = 0
        raw[0x36:0x52] = bytes([99]) * 28
        m.uc.mem_write(star, bytes(raw))
        raw = bytearray(m.uc.mem_read(vet, 84))
        raw[0x24] = (raw[0x24] & 0xF0) | 3
        raw[0x25] = (raw[0x25] & 0xE0) | 12
        raw[0x26] = 2
        raw[0x27] = (raw[0x27] & 0xF0) | 4
        struct.pack_into("<H", raw, 10, 40000)                  # 100M real a season: far over 2.1 x market
        m.uc.mem_write(vet, bytes(raw))
        no_restructure_room(m, team, {vet, star})
        m.call(0xC3F00, ecx=team)
        # b780 econ3 (revision 7, Q45): the stage-6 restructures and cut act only while the club cannot fit two
        # league-minimum signings (was: within 6000 of the cap); revision 2's retail gate still sees 6000 here
        m.put(0xE3C278, m.get(team + 0x124) + 100)
        m.put(0xE576A4, 6)
        m.put(0xE576B4, 0)
        released = []
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: released.append((m.reg("EDX"), release_caller(m))),
                      begin=0x2BD900, end=0x2BD900)
        m.call(0x247D40, ecx=m.ARENA + 0x1A0000, budget=2_000_000_000)
        self.assertEqual(m.reg("ESP"), m.STACK + 4)
        return (vet, 0x2BFBC2) in released, bytes(m.uc.mem_read(star, 84))

    def test_revision_two_cuts_the_veteran(self):
        from tests.franchise_economy_legacy import legacy_image
        cut, star = self.run_stage_six(legacy_image(retail_bytes(), 2))
        self.assertTrue(cut)
        self.assertEqual(star[0x26], 2)

    def test_revision_three_restructures_first_and_cuts_nobody(self):
        cut, star = self.run_stage_six(economy.apply(retail_bytes())[0])
        self.assertFalse(cut)
        self.assertEqual((star[0x26], star[0x24] & 15, star[0x27] & 15), (0x26, 6, 6))


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class WeeklyFillPortTests(unittest.TestCase):
    """The rebuilt weekly pass signs exactly what retail 0x323870 signs when no club is short or over
    the cap and no free agent is eligible for a prove-it deal. Economy revision 19 adds one thing: a full club
    with too few fit men at a position releases its lowest spare backup and signs one (SHORT_CLUBS)."""

    # club: (released record, his position, fit men there before and after, signed record). Each of the three clubs of
    # the retail roster has 2 fit defensive tackles (position 15) where revision 19 wants 3; every other club must
    # stay exactly as retail leaves it.
    DT = 15
    SHORT_CLUBS = {22: (1072, 8, 2, 1, 1912), 28: (1207, 14, 6, 5, 1714), 29: (1666, 7, 4, 3, 1749)}

    def fit(self, m):
        """club -> how many healthy men it has at each position"""
        out = {}
        for t in range(32):
            c = out[t] = [0] * 17
            for p in roster(m, m.team_base + 500 * t):
                if not (m.get(p + 0x20) & 0xBFC00000 or m.get(p + 0x24) & 0x70000000):
                    c[m.uc.mem_read(p + 0x35, 1)[0]] += 1
        return out

    def run_week(self, payload):
        from tools.franchise_economy.probe import start
        m = start(retail_roster(), payload)
        m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
        m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
        for t in range(32):
            m.call(0xC4D30, ecx=m.team_base + 500 * t, edx=0)
            team = m.team_base + 500 * t
            for p in roster(m, team):
                if m.uc.mem_read(p + 0x35, 1)[0] in (1, 2) and t % 3 == 0:   # open a kicker or punter slot
                    m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
                    break
            # b81 #46a: in season the economy's K/P cover now releases a club's second healthy kicker or punter (a club
            # carries one); the retail roster has clubs with two, so both arms start with one of each at most and the
            # comparison stays about the fill port.
            seen = set()
            for p in list(roster(m, team)):
                pos = m.uc.mem_read(p + 0x35, 1)[0]
                if pos in (1, 2) and pos in seen:
                    m.call(0x2BD900, ecx=team, edx=p, args=(1, 1))
                seen.add(pos)
        clear_free_agent_weeks(m)
        m.put(0xE3C278, 100000)          # every club under the cap: the rebuilt pass has nothing else to do
        m.put(0xE576A4, 8)
        before = sum(m.uc.mem_read(m.team_base + 500 * t + 0x11C, 1)[0] for t in range(32))
        kept = {p for t in range(32) for p in roster(m, m.team_base + 500 * t)}
        fit = self.fit(m)
        m.call(0x323870, ecx=MENU, args=(0x3F800000, 0x3E4CCCCD), budget=2_000_000_000)
        self.first, self.before, self.after = m.get(m.get(0xB72918) + 4), fit, self.fit(m)
        self.assertGreaterEqual(sum(m.uc.mem_read(m.team_base + 500 * t + 0x11C, 1)[0] for t in range(32)) - before, 10)
        # b81 economy r10: a man signed this week is priced by economy_value (the market curve by rank) and given
        # economy_years' length, where revision 2 used q^3 and the native years, so for the signings only who signed
        # where is compared (test_b81_economy_r10 covers the prices and lengths); every other contract byte for byte.
        return {t: sorted((p, bytes(m.uc.mem_read(p + 10, 2)) + bytes((m.uc.mem_read(p + 0x24, 1)[0],)) +
                           bytes(m.uc.mem_read(p + 0x26, 2)) if p in kept else b"signed")
                          for p in roster(m, m.team_base + 500 * t)) for t in range(32)}

    def test_same_signings_as_retail(self):
        from tests.franchise_economy_legacy import legacy_image
        retail = retail_bytes()
        ours = self.run_week(economy.apply(retail)[0])
        first, before, after = self.first, self.before, self.after
        expected = self.run_week(modern_depth(legacy_image(retail, 2)))
        self.assertEqual((first, before), (self.first, self.before))       # both passes start from the same clubs
        for t, (released, position, had, left, signed) in self.SHORT_CLUBS.items():
            with self.subTest(club=t):
                self.assertEqual((before[t][self.DT], self.after[t][self.DT], after[t][self.DT]), (2, 2, 3))
                self.assertEqual((before[t][position], after[t][position]), (had, left))
            men = dict(expected[t])
            self.assertIn(first + 84 * released, men)
            del men[first + 84 * released]
            men[first + 84 * signed] = b"signed"
            expected[t] = sorted(men.items())
        self.assertEqual(ours, expected)


def modern_depth(payload: bytes) -> bytes:
    """b780 econ3 (economy revision 7): the rebuilt pass reads the native depth tables with the modern cells (FS and SS
    minimum 2, TE minimum 3, QB wanted 3; nfl2k5_franchise_economy depth_step), so for the comparison retail's own pass
    gets the same cells in its tables (the economy itself never writes them)."""
    from mod_editor.core import nfl2k5_position_pools as pools
    from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    image, out = XbeImage(payload), bytearray(payload)
    cells = [(pools.ROSTER_TARGETS_VA, 5, 2), (pools.ROSTER_TARGETS_VA, 6, 2),
             (pools.ROSTER_TARGETS_VA, 9, 3), (pools.ROSTER_MAXIMA_VA, 0, 3)]
    if economy.REVISION >= 14:                         # b81 economy2 (LA8): HB minimum 3 (retail 2)
        cells.append((pools.ROSTER_TARGETS_VA, 7, 3))
    for va, pos, value in cells:
        at = image.offset(va + 4 * pos, 4)
        out[at:at + 4] = struct.pack("<I", value)
    for section in _sections(bytes(out)):
        out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


if __name__ == "__main__":
    unittest.main()
