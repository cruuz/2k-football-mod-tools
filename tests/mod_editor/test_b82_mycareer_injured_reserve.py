"""MyPlayer is never put on injured reserve (b82). MyCareer looks for him on the clubs' lists and practice squads. The computer's
weekly pass put a MyPlayer who was out four or more weeks on injured reserve like anybody else: he had no club then (Play next
game asked for a new one, and nobody could sign him), so his career was over. He now keeps his place on the 53 while he is hurt,
and a career saved while he was on injured reserve gets him back on load or at Play next game, without using up a return.

A build without the modern injured reserve has the one of 2004, which could do the same after a played game: TheReserveOf2004.

Native (Unicorn, pinned USA XBE, retail ROST): MyCareer, Career Home, modern injured reserve and either the released list or the
grown one with practice squads. Supplied: his injury. No match, disc or display."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_injured_reserve as ir
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_practice_squad as ps
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from tests.mod_editor.test_b81_career_moves import LONG, STAGE, WEEK, Machine
from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

WEEKLY, FIND, COUNT, PLACE, CUT_DOWN, TEAM_SELECT = 0x2BE020, 0x247110, 0x246E50, 0x246FF0, 0x2BF9A0, 0x51B908
CLUB = 2


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST and Unicorn required')
class InjuredReserveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = retail_bytes()
        cls.roster = retail_roster()
        allocated = mode.space.apply(retail, mode.REQUESTS + growth.REQUESTS, scaleout=True)[0]
        base = dict(released=(retail, None), grown=(growth.apply(allocated, created_teams_extra=2)[0],
                                                    arena.migrate(cls.roster, created_teams_extra=2)[0]))
        cls.payloads = {k: (ir.apply(home.apply(mode.apply(p)[0])[0])[0], g) for k, (p, g) in base.items()}

    def machine(self, kind, week=3):
        payload, grown = self.payloads[kind]
        m = Machine(payload, grown)
        m.payload = payload
        self.addCleanup(m.close)
        m.career(self.roster, club=CLUB)
        m.put(STAGE, 8)
        m.put(WEEK, week)
        self.word = ir.allocations(payload)['code']['va'] + ir.CONFIG_AT + 16      # where the injured reserve reads MyCareer's address
        m.replace_stub(0xED5E0, lambda: m.ret(pop=4))                              # the pictures of Team Select
        m.call('resolve_team', budget=LONG)
        self.assertEqual((m.s(24), m.s(56), m.get(0xE60140) & 0xFF), (3, CLUB, 1))      # his depth chart is the computer's
        self.assertEqual(m.get(self.word), m.state)
        return m

    @staticmethod
    def hurt(m, p, weeks):
        m.put(p + 0x20, (m.get(p + 0x20) & ~(0xFF << 22) & 0xFFFFFFFF) | 0xC0000000 | (weeks << 22))

    def where(self, m, p):
        return p in m.active(CLUB), m.call(FIND, ecx=p, edx=0), p in m.free_agents()

    def lose(self, m, weeks=6):
        """What the program before this repair did: the injured reserve does not know whose career it is."""
        self.hurt(m, m.player, weeks)
        m.put(self.word, 0)
        m.call(WEEKLY, budget=LONG)
        self.assertEqual(self.where(m, m.player), (False, 1, False))

    def test_injured_reserve_installed_before_mycareer_knows_its_address(self):
        payload = ir.apply(mode.space.apply(retail_bytes(), mode.REQUESTS, scaleout=True)[0])[0]
        for step in (payload, mode.apply(payload)[0]):
            self.assertEqual(ir.status(step), 'applied')
            at = ir.allocations(step)['code']['va'] + ir.CONFIG_AT + 16
            self.assertEqual(struct.unpack('<I', ir.XbeImage(step).read(at, 4))[0], mode.legacy.allocations(step)[1]['va'])

    def test_without_the_repair_his_career_is_over(self):
        for kind in self.payloads:
            with self.subTest(kind=kind):
                m = self.machine(kind)
                self.lose(m)
                m.select(0, budget=LONG)                        # Play next game
                self.assertEqual((m.s(24), m.s(56)), (4, 0xFFFFFFFF))
                self.assertEqual(m.top(), m.labels['team_menu'])    # he is asked for a new club, and nobody can sign him
                self.assertEqual(m.call('mode_next_fixture'), 374)
                self.assertEqual(self.where(m, m.player), (False, 1, False))

    def test_he_stays_on_the_53_and_his_club_mate_goes_as_before(self):
        for kind in self.payloads:
            for weeks in (3, 4, 255):
                with self.subTest(kind=kind, weeks=weeks):
                    m = self.machine(kind)
                    mate = next(p for p in m.active(CLUB) if p != m.player)
                    self.hurt(m, m.player, weeks)
                    self.hurt(m, mate, 6)
                    had = len(m.active(CLUB))
                    m.call(WEEKLY, budget=LONG)
                    self.assertEqual(self.where(m, m.player), (True, 0, False))
                    self.assertEqual(self.where(m, mate), (False, 1, False))
                    self.assertEqual(len(m.active(CLUB)), had - 1)
                    self.assertEqual(m.call(PLACE, ecx=m.player, edx=m.team(CLUB)), 0)       # nor when a person asks for it
                    m.select(0, budget=LONG)
                    self.assertEqual((m.s(24), m.s(56), m.top()), (3, CLUB, TEAM_SELECT))

    def test_a_career_saved_on_injured_reserve_gets_him_back(self):
        for kind in self.payloads:
            for full in (False, True):
                with self.subTest(kind=kind, full=full):
                    m = self.machine(kind)
                    self.lose(m)
                    m.call('resolve_team', budget=LONG)
                    self.assertEqual((m.s(24), m.s(56)), (4, 0xFFFFFFFF))
                    if full:                                    # his place is taken: 53 men without him
                        while len(m.active(CLUB)) < 53:
                            p = m.free_agents()[0]
                            self.assertTrue(m.call(0xC3EE0, ecx=m.team(CLUB), edx=p))
                            m.call(0x2425C0, ecx=m.root + 0x38, edx=p)
                    else:
                        m.call(CUT_DOWN, ecx=m.team(CLUB), edx=50, budget=LONG)
                    men = len(m.active(CLUB))
                    m.put(self.word, m.state)                   # the repaired program loads that save
                    m.select(0, budget=LONG)                    # Play next game
                    self.assertEqual((m.s(24), m.s(56), m.top()), (3, CLUB, TEAM_SELECT))
                    self.assertEqual(self.where(m, m.player), (True, 0, False))
                    self.assertEqual(len(m.active(CLUB)), 53 if full else men + 1)
                    self.assertEqual(m.call(COUNT, ecx=m.team(CLUB)), 0)
                    store = ir.store_va(m.payload) + 64 + 164 * CLUB
                    self.assertEqual(bytes(m.uc.mem_read(store, 2)), b'\0\0')         # no return used up
                    seen = [p for i in range(32) for p in m.active(i)] + m.free_agents()
                    self.assertEqual((len(seen), seen.count(m.player)), (len(set(seen)), 1))
                    m.call(WEEKLY, budget=LONG)                 # and he stays
                    self.assertEqual(self.where(m, m.player), (True, 0, False))

    def test_another_club_man_is_only_looked_up(self):
        m = self.machine('grown')
        mate = next(p for p in m.active(CLUB) if p != m.player)
        self.hurt(m, mate, 6)
        m.call(WEEKLY, budget=LONG)
        for _ in range(2):
            self.assertEqual(self.where(m, mate), (False, 1, False))

    def test_a_hurt_man_on_the_practice_squad_keeps_his_club(self):
        """The final cuts may put him on the practice squad (0x3DCBE8): his club, its games and the league's weeks go on."""
        m = self.machine('grown')
        self.hurt(m, m.player, 6)
        self.assertEqual(m.call(ps.SYMBOLS['ps_demote'], ecx=m.team(CLUB), edx=m.player, budget=LONG), 1)
        m.call(WEEKLY, budget=LONG)
        self.assertEqual(self.where(m, m.player), (False, 0, False))
        m.select(0, budget=LONG)
        self.assertEqual((m.s(24), m.s(56), m.s(80), m.top()), (5, CLUB, 1, TEAM_SELECT))
        m.call(CUT_DOWN, ecx=m.team(CLUB), edx=50, budget=LONG)
        self.assertEqual(m.call(ps.SYMBOLS['ps_promote'], ecx=m.team(CLUB), edx=m.player, budget=LONG), 1)
        m.call('resolve_team', budget=LONG)
        self.assertEqual((m.s(24), m.s(56), m.s(80)), (3, CLUB, 0))

    def test_no_career_no_exception(self):
        """The same man in a Franchise: MyCareer's words are zero, he is placed like anybody."""
        m = self.machine('grown')
        self.hurt(m, m.player, 6)
        m.put(m.state, 0)
        m.call(WEEKLY, budget=LONG)
        self.assertEqual(self.where(m, m.player), (False, 1, False))


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST and Unicorn required')
class TheReserveOf2004(unittest.TestCase):
    """A build without the modern injured reserve. The game of 2004 puts a man away who was hurt in a played game (bits 5 to 9 of
    +0x28, which its simulation does not set) for longer than the season still lasts; MyPlayer had no club then, either."""
    SPENT, TABLE, BUTTON_STAGE = 1 << 5, 0xE421E0, 8

    @classmethod
    def setUpClass(cls):
        retail, cls.roster = retail_bytes(), retail_roster()
        base = mode.space.apply(retail, mode.REQUESTS, scaleout=True)[0]
        cls.payloads = {}
        for guard in (False, True):
            p = ir.apply(base, mode='guard')[0] if guard else base
            cls.payloads[guard] = home.apply(mode.apply(p)[0])[0]

    def machine(self, guard, week, fenced=True):
        payload = self.payloads[guard]
        m = Machine(payload, None)
        m.payload = payload
        self.addCleanup(m.close)
        m.career(self.roster, club=CLUB)
        m.put(STAGE, 8)
        m.put(WEEK, week)
        m.replace_stub(0xED5E0, lambda: m.ret(pop=4))
        if not fenced:
            _, at, before, _ = mode.reserve_2004_site(m.state)
            m.uc.mem_write(at, before)
        m.call('resolve_team', budget=LONG)
        self.assertEqual((m.s(24), m.s(56), m.get(0xE60140) & 0xFF), (3, CLUB, 1))
        return m

    def hurt(self, m, p, weeks, played=True):
        InjuredReserveTests.hurt(m, p, weeks)
        m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | (self.SPENT if played else 0))

    def reserve(self, m, club=CLUB):
        return [m.get(self.TABLE + 20 * club + 4 * i) for i in range(5)]

    def test_without_the_fence_his_career_is_over(self):
        for week, weeks, lost in ((3, 6, False), (3, 19, False), (3, 20, True), (12, 10, False), (12, 11, True)):
            with self.subTest(week=week, weeks=weeks):
                m = self.machine(True, week, fenced=False)
                self.hurt(m, m.player, weeks)
                m.call(WEEKLY, budget=LONG)
                self.assertEqual((m.player in m.active(CLUB), m.player in self.reserve(m)), (not lost, lost))
                m.select(0, budget=LONG)
                self.assertEqual((m.s(24), m.s(56)), (4, 0xFFFFFFFF) if lost else (3, CLUB))

    def test_he_stays_and_five_club_mates_go_as_before(self):
        for guard in (False, True):
            for week, weeks in ((3, 30), (12, 11), (12, 255)):
                with self.subTest(guard=guard, week=week, weeks=weeks):
                    m = self.machine(guard, week)
                    mates = [p for p in m.active(CLUB) if p != m.player][:6]
                    for p in (*mates, m.player):
                        self.hurt(m, p, weeks)
                    for _ in range(9):                          # the pass skips the man behind one it takes; week after week
                        m.call(WEEKLY, budget=LONG)
                    self.assertIn(m.player, m.active(CLUB))
                    self.assertEqual(sorted(self.reserve(m)), sorted(set(self.reserve(m)) & set(mates)))
                    self.assertEqual(len(set(self.reserve(m))), 5)
                    m.select(0, budget=LONG)
                    self.assertEqual((m.s(24), m.s(56), m.top()), (3, CLUB, TEAM_SELECT))

    def test_placing_answers_as_in_2004(self):
        """The routine itself, as the weekly pass and the front office's button call it: 1 and the next free place, 0 when the five are
        taken; 0 for MyPlayer, nothing changed. Without a career there is no exception."""
        m, old = self.machine(True, 5), self.machine(True, 5, fenced=False)
        for x in (m, old):
            men = [p for p in x.active(CLUB) if p != x.player][:6]
            if x is m:
                had = x.active(CLUB)
                self.assertEqual(x.call(PLACE, ecx=x.player, edx=x.team(CLUB), budget=LONG), 0)
                self.assertEqual((x.active(CLUB), self.reserve(x)), (had, [0] * 5))
            x.answers = [x.call(PLACE, ecx=p, edx=x.team(CLUB), budget=LONG) & 0xFF for p in men]
            self.assertEqual([men.index(p) for p in self.reserve(x)], [0, 1, 2, 3, 4])
        self.assertEqual(m.answers, old.answers)
        self.assertEqual((bool(m.answers[0]), m.answers[5]), (True, 0))
        free = self.machine(False, 5)
        free.put(free.state + 2560, 0)                          # no career
        self.assertTrue(free.call(PLACE, ecx=free.player, edx=free.team(CLUB), budget=LONG))
        self.assertIn(free.player, self.reserve(free))


if __name__ == '__main__':
    unittest.main()
