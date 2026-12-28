"""MyPlayer is never cut by his own club (b82). In a career his club counts as a computer club. The 2026 economy brings those down
to the roster limit, makes room under the cap, and lets every kicker and punter but the best go, each week from the preseason on. It
did not know MyPlayer: a created kicker behind a better one was a free agent after the first week of his first preseason, and the
Hub showed "0 YEARS LEFT" (the release ends the contract). Now he stays; where he was to make room, another man goes in his place
and the club still comes down to its limit. A contract that has ended still ends.

Native (Unicorn, pinned USA XBE, retail ROST): the economy, MyCareer and Career Home. Supplied: ratings, and free agents to fill the
club. No match, disc or display."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_qb_room as qb_room
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_career_moves as moves
from tests.mod_editor.test_b81_career_moves import LONG, STAGE, WEEK, Machine
from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

QB, K, P, WR, G = 0, 1, 2, 3, 13
SYMBOLS = economy.SYMBOLS
CLUB, RELEASE, CUT, GATE_LIMIT = 2, 0x2BD900, 0x2BF9A0, 0x2BF978
CASUALTIES, CAMP_KEEP, CAMP_COVER = 0x5DE10, 0x25CC20, 0x1646E0           # windows r10_5de10, r10_25cc20, r10_1646e0 of the economy
CUT_ROWS = 0x3C0B14 - 34                                     # three rows of 17: the most, what a club keeps, the least
ECONOMY_RELEASE, RETIREMENT, DEPTH_PASS, AGE = 0x6F45C, 0x2BD980, 0x2BDCF0, 0x1B6CB0
GATE = SYMBOLS['economy_preseason_gate']


def build(economy_first=True):
    payload = mode.space.apply(retail_bytes(), mode.REQUESTS, scaleout=True)[0]
    if economy_first:
        payload = economy.apply(payload)[0]
    payload = home.apply(mode.apply(payload)[0])[0]
    return payload if economy_first else economy.apply(payload)[0]


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST and Unicorn required')
class RosterCutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = retail_roster()
        cls.payload = build()
        cls.before = economy.without_career_pick(cls.payload)        # the program before this repair

    def machine(self, position, *, men=None, payload=None):
        """An untouched career in the last week of the preseason; MyPlayer is the weakest man of his club."""
        payload = payload or self.payload
        m = Machine(payload, None)
        m.payload = payload
        self.addCleanup(m.close)
        m.career(self.roster, club=CLUB, position=position)
        m.began = m.get(STAGE), m.get(WEEK)
        m.put(STAGE, 7)
        m.put(WEEK, 3)
        self.assertEqual(m.get(0xE6013C), 0)                         # nobody else signs and releases for this club
        self.assertEqual(m.get(m.state + economy.CAREER_PLAYER), m.player)
        self.rate(m, m.player, 1)
        men = men or m.byte(GATE_LIMIT) + 1
        while len(m.active(CLUB)) > men:                              # the last ones, never a specialist or a quarterback
            p = next(p for p in reversed(m.active(CLUB)) if p != m.player and m.byte(p + 0x35) not in (QB, K, P))
            m.call(RELEASE, ecx=m.team(CLUB), edx=p, args=(1, 1), budget=LONG)
        free = [p for p in m.free_agents() if m.byte(p + 0x35) not in (QB, K, P)]
        while len(m.active(CLUB)) < men:
            p = free.pop()
            self.sign(m, p)
        self.released = []
        m.stubs.append(m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: self.released.append(m.reg('EDX')), begin=RELEASE, end=RELEASE))
        return m

    def sign(self, m, p):
        """A free agent on his club, with a year of contract as every man on a club has one: a release divides by its length."""
        for at, keep, value in ((0x24, 0xF0, 1), (0x26, 0, 0), (0x27, 0xF0, 1)):
            m.uc.mem_write(p + at, bytes([m.byte(p + at) & keep | value]))
        m.uc.mem_write(p + 10, struct.pack('<H', 90))
        m.call(0x2425C0, ecx=m.root + 0x38, edx=p)
        self.assertTrue(m.call(0xC3EE0, ecx=m.team(CLUB), edx=p))

    @staticmethod
    def rate(m, p, value):
        m.uc.mem_write(p + 0x36, bytes([value] * 0x1D))

    @staticmethod
    def at(m, position):
        return [p for p in m.active(CLUB) if m.byte(p + 0x35) == position]

    def worth(self, m, p):
        """The number the cut compares (economy_cut_rating): the healthy rating, and 1 more for a first year man with a first
        round deal in the preseason."""
        pad = 0x7E000000
        if not getattr(m, 'padded', False):
            m.uc.mem_map(pad, 0x1000)
            m.padded = True
        code = b'\xe8' + struct.pack('<i', SYMBOLS['economy_cut_rating'] - (pad + 5)) + b'\xd9\x1d' + struct.pack('<I', pad + 64) + b'\xc3'
        m.uc.mem_write(pad, code)                                       # call it; fstp [pad + 64]; ret
        m.call(pad, ecx=p, edx=0, budget=LONG)
        return struct.unpack('<f', m.uc.mem_read(pad + 64, 4))[0]

    def expected(self, m, target, spared=0):
        """Who goes, by the cut's own rule written down a second time (runtime.c, economy_smart_cut and cut_pick): the lowest rated
        man at a position above its most, then above what a club keeps, then above its least, at last above one. A hurt first man
        stays, and the last fit quarterback, healthy kicker or punter; MyPlayer is not one who could stand in for them."""
        men, rows = m.active(CLUB), [list(m.uc.mem_read(CUT_ROWS + 17 * k, 17)) for k in range(3)]
        if not any(m.byte(p + 0x35) == 10 for club in range(32) for p in m.active(club)):
            for row in rows:
                row[11], row[10] = row[11] + row[10], 0
        rows.append([1] * 17)
        place, worth = {p: m.byte(p + 0x35) for p in men}, {p: self.worth(m, p) for p in men}
        hurt = {p for p in men if m.byte(p + 0x23) & 0x80}
        fit = {p for p in men if p not in hurt and (place[p] != QB or not m.get(p + 0x24) & 0x70000000)}

        def stays(p):
            if p == spared or p in hurt and not struct.unpack('<H', m.uc.mem_read(p + 0x28, 2))[0] & 0x1C00:
                return True
            others = [q for q in men if q not in (p, spared) and place[q] == place[p] and q in fit]
            return place[p] in (QB, K, P) and (place[p] != QB or p in fit) and not others

        gone = []
        while len(men) > target:
            for row in rows:
                free = [p for p in men if sum(place[q] == place[p] for q in men) > row[place[p]] and not stays(p)]
                if free:
                    break
            else:
                return gone
            gone.append(min(free, key=worth.get))                       # the first of equal ones
            men.remove(gone[-1])
        return gone

    def gate(self, m):
        return m.call(GATE, ecx=m.team(CLUB), budget=LONG)

    def test_he_was_cut_before(self):
        for position in (QB, G):
            with self.subTest(position=position):
                m = self.machine(position, payload=self.before)
                goes = self.expected(m, m.byte(GATE_LIMIT))
                self.gate(m)
                self.assertEqual((self.released, goes), ([m.player], [m.player]))
                self.assertIn(m.player, m.free_agents())
                self.assertEqual(m.byte(m.player + 0x24) & 15, 0)      # the contract the Hub then read as 0 years left
                self.assertEqual((m.s(24), m.s(56)), (3, CLUB))        # beside the club he no longer had

    def test_a_kicker_or_punter_behind_a_better_one_was_cut_too(self):
        for position in (K, P):
            with self.subTest(position=position):
                m = self.machine(position, payload=self.before)
                for _ in range(12):
                    if m.player in self.released:
                        break
                    m.call(CUT, ecx=m.team(CLUB), edx=len(m.active(CLUB)) - 1, budget=LONG)
                self.assertIn(m.player, self.released)

    def test_he_stays_at_every_position_and_the_club_reaches_its_limit(self):
        for position in range(17):
            with self.subTest(position=position):
                m = self.machine(position)
                limit, had = m.byte(GATE_LIMIT), m.active(CLUB)
                goes = self.expected(m, limit, m.player)
                self.gate(m)
                self.assertEqual(len(m.active(CLUB)), limit)
                self.assertIn(m.player, m.active(CLUB))
                self.assertEqual(m.byte(m.player + 0x24) & 15, 1)
                self.assertEqual((self.released, len(goes)), (goes, len(had) - limit))
                self.gate(m)                                            # asked twice: nobody else goes
                self.assertEqual(len(self.released), len(had) - limit)

    def test_from_a_full_camp_roster(self):
        for position in (QB, K, P, G):
            with self.subTest(position=position):
                m = self.machine(position, men=65)
                first = max((p for p in self.at(m, position) if p != m.player), key=lambda p: self.worth(m, p))
                goes = self.expected(m, m.byte(GATE_LIMIT), m.player)
                self.gate(m)
                self.assertEqual((self.released, len(goes)), (goes, 65 - m.byte(GATE_LIMIT)))
                self.assertEqual(len(m.active(CLUB)), m.byte(GATE_LIMIT))
                self.assertIn(m.player, m.active(CLUB))
                self.assertIn(first, m.active(CLUB))                    # and the first man at his position keeps his job
                self.assertNotIn(m.player, m.free_agents())

    # ---- what a computer club does by itself: a career's club counts as one
    def weeks(self, m, stage, n=3):
        m.put(STAGE, stage)
        for week in range(1, n + 1):
            m.put(WEEK, week)
            m.call(SYMBOLS['economy_cover14'], ecx=m.team(CLUB), edx=0, budget=10 * LONG)

    def test_a_careers_club_counts_as_a_computer_club(self):
        m = self.machine(K)
        self.assertFalse(m.call(0x13EC30, ecx=m.team(CLUB)))

    def test_the_weekly_kicker_cover(self):
        """The cause of the created kicker's cut: the best kicker and punter stay, every other one goes."""
        for payload, stays in ((self.before, False), (self.payload, True)):
            for position in (K, P):
                for stage in (7, 8, 9):
                    with self.subTest(stays=stays, position=position, stage=stage):
                        m = self.machine(position, men=54 if stage == 7 else 53, payload=payload)
                        first = next(p for p in self.at(m, position) if p != m.player)
                        had = len(m.active(CLUB))
                        self.weeks(m, stage)
                        self.assertEqual(m.player in m.active(CLUB), stays)
                        self.assertEqual(m.player in m.free_agents(), not stays)
                        self.assertIn(first, m.active(CLUB))
                        self.assertEqual(len(m.active(CLUB)), had if stays else had - 1)     # nobody else goes for him
                        self.assertEqual(self.released, [m.player] * (3 if stays else 1))    # asked once a week, no more

    def test_when_he_is_the_better_kicker_the_other_goes_as_before(self):
        m = self.machine(K)
        other = next(p for p in self.at(m, K) if p != m.player)
        self.rate(m, m.player, 99)
        self.weeks(m, 7, 1)
        self.assertEqual((self.at(m, K), self.released), ([m.player], [other]))

    def test_a_third_kicker_of_the_club_goes_and_he_stays(self):
        m = self.machine(K)
        third = next(p for p in m.free_agents() if m.byte(p + 0x35) == K)
        first = next(p for p in self.at(m, K) if p != m.player)
        self.rate(m, first, 99)
        self.sign(m, third)
        self.weeks(m, 7, 1)
        self.assertCountEqual(self.at(m, K), [first, m.player])

    def test_a_club_without_a_kicker_still_finds_room_for_one(self):
        """At 53 the cover lets its weakest backup go for the kicker it signs. That was MyPlayer; now it is another man."""
        for payload, stays in ((self.before, False), (self.payload, True)):
            with self.subTest(stays=stays):
                m = self.machine(WR, men=53, payload=payload)
                m.uc.mem_write(m.player + 0x29, bytes([m.byte(m.player + 0x29) | 0x1C]))        # last on the chart
                for p in self.at(m, K):
                    m.uc.mem_write(p + 0x23, bytes([m.byte(p + 0x23) | 0x80]))                  # their kicker is hurt
                self.weeks(m, 8, 1)
                self.assertEqual(m.player in m.active(CLUB), stays)
                self.assertEqual(len(m.active(CLUB)), 53)
                self.assertEqual((len(self.released), m.player in self.released), (1, not stays))
                self.assertTrue([p for p in self.at(m, K) if not m.byte(p + 0x23) & 0x80])

    def test_a_better_kicker_signed_in_camp(self):
        """camp_keep: a better kicker is signed in camp; the club keeps him and MyPlayer."""
        m = self.machine(K)
        better = next(p for p in m.free_agents() if m.byte(p + 0x35) == K)
        self.rate(m, better, 99)
        self.sign(m, better)
        m.put(STAGE, 6)
        m.call(CAMP_KEEP, ecx=m.team(CLUB), edx=m.player, budget=LONG)
        self.assertCountEqual([m.player, better], [p for p in self.at(m, K) if p in (m.player, better)])

    def overpaid(self, m, *men):
        """The stage before free agency, the club at the cap: `men` are 34 and dear, the dearest first; everybody else is young and
        cheap. Two more men play their position, so the club has enough there without them."""
        m.put(STAGE, 1)
        born = lambda p, age: m.put(p + 0x18, m.get(p + 0x18) & ~(127 << 21) | (m.get(p + 0x18) >> 21 & 127) + self.age(m, p) - age << 21)
        spare = [p for p in m.active(CLUB) if p not in men and m.byte(p + 0x35) not in (QB, K, P, WR)][-2:]
        for p in spare:
            m.uc.mem_write(p + 0x35, bytes([WR]))
        for p in m.active(CLUB):
            pay = 6000 - 1000 * men.index(p) if p in men else 20
            born(p, 34 if p in men else 23)
            m.uc.mem_write(p + 10, struct.pack('<H', pay))
            for at, keep, value in ((0x25, 0xE0, 12 if p in men else 1), (0x24, 0xF0, 2), (0x27, 0xF0, 2)):
                m.uc.mem_write(p + at, bytes([m.byte(p + at) & keep | value]))
        m.call(0xC3F00, ecx=m.team(CLUB), budget=LONG)
        m.put(0xE3C278, m.get(m.team(CLUB) + 0x124))                   # at the cap: short of the reserve
        m.put(m.STACK + 4, m.team(CLUB))                               # its one argument stays on the stack
        m.call(CASUALTIES, budget=10 * LONG)

    @staticmethod
    def age(m, p):
        m.put(m.STACK + 4, p)
        return m.call(AGE, budget=LONG)

    def test_an_old_overpaid_man_before_free_agency(self):
        for payload, stays in ((self.before, False), (self.payload, True)):
            with self.subTest(stays=stays):
                m = self.machine(WR, men=53, payload=payload)
                self.overpaid(m, m.player)
                self.assertEqual(self.released, [] if stays else [m.player])
                self.assertEqual(m.player in m.active(CLUB), stays)
                self.assertEqual(len(m.active(CLUB)), 53 if stays else 52)

    def test_the_next_overpaid_man_goes_instead_of_him(self):
        m = self.machine(WR, men=53)
        other = next(p for p in self.at(m, WR) if p != m.player)
        self.overpaid(m, m.player, other)
        self.assertEqual(self.released, [other])
        self.assertEqual(len(m.active(CLUB)), 52)

    def test_room_for_a_specialist_in_camp(self):
        """64 men in camp and no healthy kicker: the lowest-rated backup goes for one. That was MyPlayer."""
        for payload, stays in ((self.before, False), (self.payload, True)):
            with self.subTest(stays=stays):
                m = self.machine(WR, men=64, payload=payload)
                m.put(STAGE, 6)
                m.uc.mem_write(m.player + 0x29, bytes([m.byte(m.player + 0x29) | 0x1C]))
                for p in self.at(m, K):
                    m.uc.mem_write(p + 0x23, bytes([m.byte(p + 0x23) | 0x80]))
                m.call(CAMP_COVER, ecx=m.team(CLUB), edx=K, args=(0,), budget=10 * LONG)
                self.assertEqual((len(self.released), m.player in self.released), (1, not stays))
                self.assertEqual(m.player in m.active(CLUB), stays)

    def test_the_gate_and_then_weeks_of_the_season(self):
        """At the game's limit of 53: the gate brings the club there, the real weekly pass of all clubs keeps it there."""
        m = self.machine(K, men=54)
        m.uc.mem_write(GATE_LIMIT, bytes([53]))                    # the released disc's limit
        self.gate(m)
        self.assertEqual((len(m.active(CLUB)), len(self.released)), (53, 1))
        first = next(p for p in self.at(m, K) if p != m.player)
        m.put(STAGE, 8)
        for week in (0, 1):
            m.put(WEEK, week)
            m.call(SYMBOLS['economy_clubs'], budget=60 * LONG)
            self.assertLessEqual(len(m.active(CLUB)), 53)
            self.assertTrue({first, m.player} <= set(m.active(CLUB)))
            self.assertNotIn(m.player, m.free_agents())

    def test_a_kicker_told_to_start_still_starts_after_the_weeks(self):
        """The weeks before his game: the cover and the game's own depth pass, which puts the better kicker first."""
        for position in (K, P):
            with self.subTest(position=position):
                m = self.machine(position, men=53)
                for word, value in zip((STAGE, WEEK), m.began):
                    m.put(word, value)
                first = next(p for p in self.at(m, position) if p != m.player)
                run = moves.CareerMoveTests.weeks_ahead(self, m, 2)
                pad = 0x7F000000
                m.uc.mem_map(pad, 0x1000)

                def week():
                    run.append(moves.CareerMoveTests.second(self, m))
                    m.put(WEEK, m.get(WEEK) + 1)
                    cover = SYMBOLS['economy_cover14']
                    code = b'\x60\xb9' + struct.pack('<I', m.team(CLUB)) + b'\x31\xd2'                # pushad; the club; no menu
                    code += b'\xe8' + struct.pack('<i', cover - (pad + len(code) + 5)) + b'\x61'
                    m.uc.mem_write(pad, code + b'\xe9' + struct.pack('<i', DEPTH_PASS - (pad + len(code) + 5)))
                    m.reg('EIP', pad)
                m.replace_stub(0x247D40, week)
                m.child_services()
                m.dialog_answer = 2
                m.call('mode_start', ecx=m.manager, budget=LONG)
                self.assertFalse(moves.CareerMoveTests.second(self, m))
                m.select(0, budget=10 * LONG)
                self.assertEqual(len(run), 2)
                self.assertEqual(self.released, [m.player] * 2)
                self.assertCountEqual(self.at(m, position), [first, m.player])
                self.assertEqual(m.top(), 0x51B908)
                self.assertFalse(moves.CareerMoveTests.second(self, m))
                self.assertTrue(m.byte(first + 41) & 0x1C)

    OFFER = 0xE3C27C + 60 * 3

    def scan(self, m, a, b):
        """The pending scan of the trade pass with one offer of the computer: a man of his club for a man of another one."""
        done = []
        m.uc.mem_write(self.OFFER, bytes(60))
        for at, word in ((0, 2), (8, m.team(CLUB)), (0x10, a), (0x20, m.team(5)), (0x28, b), (0x24, b)):
            m.put(self.OFFER + at, word)
        m.stub(0x2BC670, lambda: (done.append((m.reg('ECX'), m.reg('EDX'), m.get(m.reg('ESP') + 4))), m.ret(1, pop=4)))
        m.call(0x2BC900, args=(0x1234,), budget=LONG)
        return done

    def test_no_trade_between_computer_clubs_moves_him(self):
        carried = [(self.OFFER, 0, 0x1234)]
        m = self.machine(WR, payload=self.before)
        self.assertEqual(self.scan(m, m.player, m.active(5)[3]), carried)                     # before: carried out
        m = self.machine(WR)
        mate = next(p for p in m.active(CLUB) if p != m.player)
        self.assertEqual(self.scan(m, mate, m.active(5)[3]), carried)                         # his team mates may go
        self.assertEqual(m.get(self.OFFER), 2)
        m = self.machine(WR)
        self.assertEqual(self.scan(m, m.player, m.active(5)[3]), [])
        self.assertNotEqual(m.get(self.OFFER), 2)                                              # off the board
        self.assertNotIn(m.player, [m.get(self.OFFER + 4 * i) for i in range(15)])
        m = self.machine(WR)
        self.assertEqual(self.scan(m, m.active(CLUB)[2], m.player), [])                        # on the other side of the offer too
        m = self.machine(WR)
        m.put(m.state + economy.CAREER_PLAYER, 0)
        self.assertEqual(self.scan(m, m.player, m.active(5)[3]), carried)

    def release(self, m, caller, to_list=1):
        """0x2BD900 as somebody calls it: the caller's return address decides nothing but the end of a contract."""
        m.call(RELEASE, ecx=m.team(CLUB), edx=m.player, args=(to_list, 1), stop=caller, return_to=caller, budget=LONG)

    def test_what_still_takes_him_off_the_club(self):
        for caller, to_list, goes in ((0x322B97, 1, True), (0x2BC723, 0, True), (0x6F475, 1, False), (0x3DBC91, 1, False),
                                      (0x152A000, 1, False)):
            with self.subTest(caller=hex(caller), to_list=to_list):
                m = self.machine(K)
                years = m.byte(m.player + 0x24) & 15
                self.release(m, caller, to_list)
                self.assertEqual(m.player not in m.active(CLUB), goes)
                self.assertEqual(m.player in m.free_agents(), goes and bool(to_list))
                if not goes:
                    self.assertEqual(m.byte(m.player + 0x24) & 15, years)
                self.assertEqual(m.reg('ESP'), m.STACK + 12)

    def test_a_refused_release_changes_nothing(self):
        """No news line, no money, no free agent, no contract, no depth row: the whole league stays byte for byte, the board of
        offers too. Through the game's own release and through the economy's."""
        for position in (K, G, QB):
            m = self.machine(position, men=53)
            m.call(0xC3F00, ecx=m.team(CLUB), budget=LONG)
            before = moves.CareerMoveTests.snapshot(self, m), bytes(m.uc.mem_read(0xE3C27C, 60 * 15))
            for entry, args in ((RELEASE, (1, 1)), (ECONOMY_RELEASE, ())):
                with self.subTest(position=position, entry=hex(entry)):
                    m.call(entry, ecx=m.team(CLUB), edx=m.player, args=args, budget=LONG)
                    self.assertEqual((moves.CareerMoveTests.snapshot(self, m), bytes(m.uc.mem_read(0xE3C27C, 60 * 15))), before)

    def test_he_can_still_retire(self):
        m = self.machine(K, men=53)
        m.uc.mem_write(m.player + 8, bytes([m.byte(m.player + 8) | 8]))
        m.call(RETIREMENT, budget=LONG)
        self.assertNotIn(m.player, m.active(CLUB))
        self.assertEqual(len(m.active(CLUB)), 52)

    def test_the_better_kicker_does_not_go_in_his_place(self):
        """The first kicker is the weakest man but MyPlayer. The club has two and needs one: neither goes."""
        for position in (K, P):
            with self.subTest(position=position):
                m = self.machine(position)
                other = next(p for p in self.at(m, position) if p != m.player)
                self.rate(m, other, 2)
                m.call(CUT, ecx=m.team(CLUB), edx=45, budget=LONG)
                self.assertEqual(len(m.active(CLUB)), 45)
                self.assertCountEqual(self.at(m, position), [other, m.player])

    def test_a_third_quarterback_of_the_club_goes_as_before(self):
        m = self.machine(K)
        for p in self.at(m, QB):
            self.rate(m, p, 2)
        had = len(self.at(m, QB))
        self.assertGreater(had, 2)
        self.gate(m)
        self.assertEqual(len(self.at(m, QB)), had - 1)

    def test_the_cut_ends_when_nobody_else_is_left(self):
        """Every man but MyPlayer is a hurt starter, whom the cut leaves alone: it ends and releases nobody."""
        m = self.machine(G)
        for p in m.active(CLUB):
            if p != m.player:
                m.uc.mem_write(p + 0x23, bytes([m.byte(p + 0x23) | 0x80]))
                m.uc.mem_write(p + 0x29, bytes([m.byte(p + 0x29) & ~0x1C]))
        had = m.active(CLUB)
        self.gate(m)
        self.assertEqual((m.active(CLUB), self.released), (had, []))

    def test_the_trim_at_the_change_of_year_passes_him_by(self):
        for payload, stays in ((self.before, False), (self.payload, True)):
            with self.subTest(stays=stays):
                m = self.machine(G, payload=payload)
                w = struct.unpack('<H', m.uc.mem_read(m.player + 10, 2))[0]
                m.uc.mem_write(m.player + 10, struct.pack('<H', max(w, 3000)))         # paid enough to bring room
                m.call(0xC3F00, ecx=m.team(CLUB), budget=LONG)
                m.put(0xE3C278, m.get(m.team(CLUB) + 0x124) - 20000)                   # far over the cap
                m.call(SYMBOLS['economy_rollover_reconcile'], ecx=m.team(CLUB), budget=40 * LONG)
                self.assertTrue(self.released)
                self.assertEqual(m.player in m.active(CLUB), stays)

    def test_without_an_open_career_the_choice_is_the_old_one(self):
        gone = []
        for payload in (self.before, self.payload):
            m = self.machine(G, men=65, payload=payload)
            m.put(m.state + economy.CAREER_PLAYER, 0)                   # what leaving a career writes
            goes = self.expected(m, m.byte(GATE_LIMIT))
            self.gate(m)
            self.assertEqual(self.released, goes)
            gone.append(list(self.released))
        self.assertEqual(gone[0], gone[1])
        self.assertTrue(gone[0])


@unittest.skipUnless(XBE.is_file(), 'pinned USA XBE required')
class InstallTests(unittest.TestCase):
    def test_only_beside_mycareer_and_in_either_order(self):
        alone = economy.apply(retail_bytes())[0]
        self.assertEqual(economy.career_pick_status(alone), 'absent')
        self.assertEqual(economy.with_career_pick(alone), alone)
        for site in economy.sites():
            if site.va in economy.WINDOWS:
                self.assertEqual(XbeImage(alone).read(site.va, len(site.patched)), site.patched)
        one, two = build(), build(economy_first=False)
        self.assertEqual(one, two)
        self.assertEqual((economy.career_pick_status(one), economy.status(one), mode.status(one)), ('applied',) * 3)
        self.assertIsNone(qb_room.picker_problem(one))
        self.assertEqual(economy.apply(one)[0], one)
        self.assertEqual(mode.apply(one)[0], one)
        plain = economy.without_career_pick(one)
        self.assertEqual((economy.career_pick_status(plain), economy.status(plain), mode.status(plain)),
                         ('absent', 'applied', 'applied'))
        self.assertEqual(economy.with_career_pick(plain), one)
        self.assertEqual(sum(a != b for a, b in zip(plain, one)) > 0, len(plain) == len(one))

    def test_a_part_of_them_alone_is_not_ours(self):
        one = build()
        state = mode.legacy.allocations(one)[1]['va']
        for va, before, _after in economy.career_pick_sites(state):
            half = economy._rewrite(one, [(va, before)])
            self.assertEqual((economy.career_pick_status(half), economy.status(half)), ('foreign', 'foreign'))
        named = 0
        for (va, _before, after), ours in zip(economy.career_pick_sites(state + 16), economy.career_pick_sites(state)):
            if after != ours[2]:                                      # it names MyPlayer's word: somebody else's address
                named += 1
                self.assertEqual(economy.status(economy._rewrite(one, [(va, after)])), 'foreign')
        self.assertEqual(named, 7)

    def test_it_comes_off_with_the_economy(self):
        one = build()
        retail = retail_bytes()
        off = economy.revert(one, retail)[0]
        self.assertEqual(economy.status(off), 'retail')
        for va, before, _after in economy.career_pick_sites(0):
            self.assertEqual(XbeImage(off).read(va, len(before)), XbeImage(retail).read(va, len(before)))


if __name__ == '__main__':
    unittest.main()
