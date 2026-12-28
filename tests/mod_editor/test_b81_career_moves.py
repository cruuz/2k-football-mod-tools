"""b81: MyCareer Request Trade and Request Release.

Unicorn runs the installed code: MyCareer creation, the Career Home rows, the trade evaluator and executor, the release,
contract, number, append, cut, cap and depth routines, the week advance and the four save serializers. Device, scene and
dialog drawing are the fixtures' named seams; a dialog's text is read and its answer supplied. Three rosters: the
retail one, the 53-man practice squad one, and the grown arena. No game boot, display, xemu or controller.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_practice_squad as ps
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_my_career_signing import Machine as SigningMachine
from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

if HAVE_UC:
    from unicorn import UC_HOOK_CODE

STAGE, WEEK, WEEKS, YEAR, DEADLINE_OPTION = 0xE576A4, 0xE576B4, 0xE576B0, 0xE576B8, 0xE60124
PICKS, LEDGER, CURSOR, GRID = 0xE3C094, 0xE3F070, 0xE3F06C, 0xE57C40
TEAMS = 0xE5786C
LONG = 2_000_000_000
TRADE, RELEASE, BACK = 0, 1, 2
QB = 0


class Machine(SigningMachine):
    def career(self, roster, *, club=2, position=QB, stage=None):
        self.player = self.create(roster, club=club, position=position)
        self.live_league_prng()
        self.own = home.code_for(home.career_labels(self.payload))[1]
        self.texts, self.answers = [], []
        self.events.clear()

        def ask():
            text = self.string(self.reg('EDX'), 400)
            self.texts.append(text)
            answer = self.answers.pop(0) if self.answers else 1
            answer = answer() if callable(answer) else answer
            self.ret(answer)
        self.replace_stub(0x14E540, ask)

        def notice():
            self.texts.append(self.string(self.reg('EDX'), 400))
            self.ret()
        self.replace_stub(0x14E520, notice)
        if stage is not None:
            self.put(STAGE, stage)
        return self.player

    def string(self, pointer, limit=128):
        out = bytearray()
        for i in range(limit):
            pair = bytes(self.uc.mem_read(pointer + 2 * i, 2))
            if pair == b'\0\0':
                return out.decode('utf-16le').replace('\x7f', ' ')
            out += pair
        raise AssertionError('unterminated text')

    # ---- reading the league
    def s(self, offset):
        return self.get(self.state + offset)

    def team(self, i):
        return self.get(TEAMS + 4 * i)

    def byte(self, va):
        return self.uc.mem_read(va, 1)[0]

    def active(self, i):
        t = self.team(i)
        return [self.get(t + 4 * k) for k in range(self.byte(t + 0x11C))]

    def free_agents(self):
        base = self.get(self.root + 0x3C)
        return [self.get(base + 4 * i) for i in range(self.get(self.root + 0x38))]

    def rating(self, p):
        return self.call(0x246D90, ecx=p, edx=0)

    def owners(self):
        return bytes(self.uc.mem_read(PICKS + 32, 14 * 32))

    def rows(self):
        cursor = self.get(CURSOR)
        return cursor, bytes(self.uc.mem_read(LEDGER, 600 * 16))

    def nickname(self, i):
        return self.string(self.get(self.team(i) + 0x104))

    def offers(self):
        n = self.get(self.own['home_offer_count'])
        raw = [struct.unpack('<3I4HI', self.uc.mem_read(self.own['home_offer'] + 24 * i, 24)) for i in range(n)]
        return [(r[0], [p for p in r[1:3] if p], [w for w in r[3:7] if w & 63], r[7]) for r in raw]

    # ---- moving through the menus
    def open_moves(self):
        self.select([r[0] for r in home.HOME_ROWS].index('home_text_moves'))
        if self.top() != self.own['home_moves']:
            raise AssertionError('Trade + Release did not open')

    def ask_trade(self):
        self.open_moves()
        self.select(TRADE, budget=LONG)
        return self.top() == self.own['home_offers']

    def ask_release(self):
        self.open_moves()
        self.select(RELEASE, budget=LONG)
        return self.top() == self.own['home_clubs']


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'Unicorn and the pinned USA XBE/ROST required')
class CareerMoveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = retail_bytes()
        cls.roster = retail_roster()
        allocated = mode.space.apply(retail, mode.REQUESTS + growth.REQUESTS, scaleout=True)[0]
        payloads = dict(retail=(mode.apply(retail)[0], None),
                        squad=(mode.apply(ps.apply(retail)[0])[0], None),
                        grown=(mode.apply(growth.apply(allocated, created_teams_extra=2)[0])[0],
                               arena.migrate(cls.roster, created_teams_extra=2)[0]))
        cls.payloads = {k: (home.apply(p)[0], grown) for k, (p, grown) in payloads.items()}

    def machine(self, kind='grown', **options):
        payload, grown = self.payloads[kind]
        m = Machine(payload, grown)
        m.payload = payload
        self.addCleanup(m.close)
        m.career(self.roster, **options)
        return m

    def check_league(self, m, club, *moved):
        """MyPlayer once, on `club`; nobody twice; clubs `moved` have sound caps, numbers and depth rows."""
        seen = [p for i in range(32) for p in m.active(i)] + m.free_agents()
        self.assertEqual(len(seen), len(set(seen)), 'a player is listed twice')
        self.assertEqual(seen.count(m.player), 1)
        self.assertIn(m.player, m.active(club))
        self.assertNotIn(0, seen)
        m.call('resolve_team', budget=LONG)
        self.assertEqual((m.s(24), m.s(56), m.s(2588)), (3, club, m.team(club)))
        for i in {club, *moved}:
            t, men = m.team(i), m.active(i)
            before = m.get(t + 0x124)
            m.call(0xC3F00, ecx=t, budget=LONG)
            self.assertEqual(m.get(t + 0x124), before, f'club {i} payroll is stale')
            self.assertLessEqual(len(men), 65)
            for position in {m.byte(p + 0x35) for p in men}:
                ranks = sorted(m.byte(p + 41) >> 2 & 7 for p in men if m.byte(p + 0x35) == position)
                self.assertEqual(ranks, [min(k, 7) for k in range(len(ranks))], f'club {i} position {position} depth')
        numbers = [m.get(p + 0x20) >> 3 & 127 for p in m.active(club)]
        self.assertEqual(numbers.count(m.get(m.player + 0x20) >> 3 & 127), 1, 'jersey number clash')
        users = [i for i in range(32) if m.get(0xE5775C + 4 * i) == 1]
        self.assertEqual(users, [club], 'the user club')

    def snapshot(self, m):
        return bytes(m.uc.mem_read(m.root, m.capacity)), m.owners(), m.rows()

    def salary(self, m):
        return m.call(0xE6380, ecx=m.player)

    def room(self, m, club):
        t = m.team(club)
        cap = m.call(0x13ECA0, ecx=t, edx=1, args=(0,))
        return cap - m.get(t + 0x124)

    def test_request_trade_offers_clubs_where_he_starts_and_moves_him(self):
        for kind in self.payloads:
            for position in (QB, 3, 16):
                with self.subTest(kind=kind, position=position):
                    m = self.machine(kind, position=position)
                    mine, old = m.rating(m.player), 2
                    self.assertTrue(m.ask_trade(), m.texts)
                    offers = m.offers()
                    self.assertTrue(1 <= len(offers) <= 3)
                    self.assertEqual([o[3] for o in offers], sorted((o[3] for o in offers), reverse=True))
                    for club, men, picks, _edge in offers:
                        self.assertNotEqual(club, old)
                        ahead = [p for p in m.active(club) if m.byte(p + 0x35) == position and m.rating(p) >= mine]
                        self.assertLess(len(ahead), {0: 1, 3: 3, 16: 2}[position])
                        self.assertTrue(men or picks)
                        self.assertLessEqual(set(men), set(m.active(club)))
                        for word in picks:
                            row = 7 * (word >> 12) + (word & 63) - 1
                            self.assertEqual(m.owners()[32 * row + (word >> 6 & 63)], club)
                    # No first: nothing at all has changed.
                    before = bytes(m.uc.mem_read(m.root, m.capacity)), m.owners(), m.rows()
                    m.answers = [0]
                    m.select(0, budget=LONG)
                    self.assertEqual(m.top(), m.own['home_offers'])
                    self.assertEqual((bytes(m.uc.mem_read(m.root, m.capacity)), m.owners(), m.rows()), before)
                    club, men, picks, _edge = offers[0]
                    counts = len(m.active(old)), len(m.active(club))
                    owners = m.owners()
                    m.select(0, budget=LONG)
                    self.assertEqual(m.top(), m.labels['apartment'])
                    self.check_league(m, club, old)
                    self.assertEqual((len(m.active(old)), len(m.active(club))),
                                     (counts[0] - 1 + len(men), counts[1] + 1 - len(men)))
                    self.assertLessEqual(set(men), set(m.active(old)))
                    expected = bytearray(owners)
                    for word in picks:
                        expected[32 * (7 * (word >> 12) + (word & 63) - 1) + (word >> 6 & 63)] = old
                    self.assertEqual(m.owners(), bytes(expected))
                    self.assertEqual(m.byte(m.player + 41) & 0x1C, 0)      # first on the depth chart
                    self.assertIn(m.nickname(club), m.texts[-1])
                    self.assertIn(m.nickname(old), m.texts[-1])
                    self.assertEqual(m.byte(m.player + 0x53) & 1, 1)       # still star protected

    # ---- practice of a backup
    def depth_state(self, m):
        """Everything start_player writes: the depth byte of every man of all clubs, his rank lock, MyCareer's words."""
        return ([[m.byte(p + 41) for p in m.active(i)] for i in range(32)], m.byte(m.player + 82),
                [m.s(o) for o in (180, 184, 2744, 2748)])

    def backup(self, m, tier):
        """MyPlayer as the last man of his position, with a new career's Third string (or Backup) in MyCareer's words."""
        m.child_services()                                      # Practice opens a native screen
        position = m.byte(m.player + 0x35)
        men = sorted((p for p in m.active(2) if m.byte(p + 0x35) == position and p != m.player),
                     key=lambda p: m.byte(p + 41) >> 2 & 7) + [m.player]
        self.assertGreater(len(men), 1 if position in (QB, 1, 2, 5) else 3)        # two kickers, two punters
        for rank, p in enumerate(men):
            chains = (0x40, 0x04, 0x28)[rank] if 0x1EC18 >> position & 1 and rank < 3 else 36 * min(rank, 7)
            m.uc.mem_write(p + 41, bytes([m.byte(p + 41) & 3 | chains]))
        self.assertTrue(m.byte(m.player + 41) & 0x1C and m.byte(m.player + 41) & 0xE0)
        m.put(m.state + 2744, tier)
        m.uc.mem_write(m.player + 82, bytes([m.byte(m.player + 82) & ~3]))

    def test_a_backup_practises_first_at_his_position_and_the_depth_chart_comes_back(self):
        for kind in self.payloads:
            for position in ((QB, 3, 7, 16) if kind == 'grown' else (QB,)):
                for classic in ((False, True) if position == QB else (False,)):
                    with self.subTest(kind=kind, position=position, classic=classic):
                        m = self.machine(kind, position=position)
                        self.backup(m, 2)
                        before = self.depth_state(m)
                        if classic:
                            m.call(m.own['home_classic_open'], ecx=m.manager, budget=LONG)
                            self.assertEqual(m.top(), m.own['home_classic'])
                            m.frame(budget=LONG)
                        practice = 1 if classic else [r[1] for r in home.HOME_ROWS].index('home_practice_open')
                        for _ in range(2):                      # once more straight after the first
                            m.select(practice, budget=LONG)
                            self.assertEqual(m.top(), m.labels['practice_menu'])
                            self.assertEqual(m.byte(m.player + 41) & 0x1C, 0)
                            ranks = sorted(m.byte(p + 41) >> 2 & 7 for p in m.active(2)
                                           if m.byte(p + 0x35) == position)
                            self.assertEqual(ranks, [min(k, 7) for k in range(len(ranks))])
                            m.frame(0x200, budget=LONG)
                            if classic:
                                self.assertEqual(m.top(), m.own['home_classic'])
                                m.frame(budget=LONG)
                                self.assertEqual(self.depth_state(m), before)
                                continue
                            self.assertEqual(m.top(), m.labels['apartment'])
                            m.frame(budget=LONG)
                            self.assertEqual(self.depth_state(m), before)

    def test_every_way_out_of_practice_puts_the_order_back_before_anything_can_save(self):
        """The three practice kinds, every way back to Career Home. Watched while the order is changed: the serializer
        and the signed write are never entered; Auto Save (its only entry for a career is mode_autosave) sees the old
        order, and a career saved afterwards has the same bytes as one saved before."""
        ways = ('back', 'team select', 'quit', 'ended', 'restart')
        for kind, modes in (('grown', (0, 1, 2)),):
            for mode_word in modes:
                m = self.machine(kind)
                self.backup(m, 2)
                m.frame(budget=LONG)
                before, saved = self.depth_state(m), m.native_save(budget=LONG)
                m.child_services()
                seen = []

                def watch(name):
                    seen.append((name, m.get(m.own['home_practice']) != 0, self.depth_state(m) == before))
                for name, va in (('serializer', 0x16E3F0), ('write', 0x16C2F0), ('autosave', m.labels['mode_autosave'])):
                    m.stubs.append(m.uc.hook_add(UC_HOOK_CODE, lambda *_, n=name: watch(n), begin=va, end=va))
                for way in ways:
                    with self.subTest(kind=kind, mode=mode_word, way=way):
                        del seen[:]
                        m.select([r[1] for r in home.HOME_ROWS].index('home_practice_open'), budget=LONG)
                        self.assertEqual(m.top(), m.labels['practice_menu'])
                        self.assertNotEqual(self.depth_state(m), before)
                        self.assertEqual([s for s in seen if s != ('autosave', False, True)], [])
                        del seen[:]
                        m.put(0xE5FF80, mode_word)
                        if way == 'back':
                            m.frame(0x200, budget=LONG)
                        else:
                            m.frame(0x10, budget=LONG)
                            self.assertEqual(m.top(), 0x5275F8)
                            if way == 'team select':
                                m.frame(0x200, budget=LONG)
                                self.assertEqual(m.top(), m.labels['practice_menu'])
                                m.frame(0x200, budget=LONG)
                            else:
                                m.frame(0x10, budget=LONG)
                                self.assertEqual((m.top(), m.get(m.manager + 8 * (m.depth() - 1))),
                                                 (0x4E7EC0, m.labels['apartment']))
                                for _ in range(2 if way == 'restart' else 1):   # a new drill copies the club again
                                    m.call(0x617E0, budget=LONG)
                                    his = m.s(2564)
                                    self.assertTrue(his)
                                    self.assertEqual(m.byte(his + 41) & 0x1C, 0)
                                if way == 'ended':
                                    m.call(0x64B60, ecx=2)              # as 0x65732 does at the end of a match
                                    m.call(0x6E390, ecx=m.manager, edx=0x4E935C)
                                    self.assertEqual(m.top(), 0x4E935C)
                                    m.select(4)
                                else:
                                    m.frame(0x10, budget=LONG)
                                    self.assertEqual(m.top(), 0x4E9078)
                                    m.select(12)
                                    self.assertEqual(m.top(), 0x4E8D70)
                                    m.select(2)
                                self.assertEqual(seen, [])
                                self.assertNotEqual(self.depth_state(m), before)
                                for _ in range(3):
                                    if m.top() != m.labels['apartment']:
                                        m.frame(budget=LONG)
                        self.assertEqual(m.top(), m.labels['apartment'])
                        m.frame(budget=LONG)
                        m.frame(budget=LONG)
                        self.assertEqual(self.depth_state(m), before)
                        self.assertGreaterEqual(len(seen), 1)
                        self.assertEqual(set(seen), {('autosave', False, True)})
                # Any practice leaves two settings behind, a starter's too: the kind of game (0xE5FF80) and 0xE601D4.
                now = m.native_save(budget=LONG)
                self.assertEqual(len(now), len(saved))
                self.assertLessEqual({i for i, (a, b) in enumerate(zip(now, saved)) if a != b}, {0, 0x254})

    def test_practice_does_not_touch_a_first_man_or_an_only_man(self):
        row = [r[1] for r in home.HOME_ROWS].index('home_practice_open')
        m = self.machine('squad', position=2)                   # the only punter
        m.child_services()
        for p in m.active(2):
            if m.byte(p + 0x35) == 2 and p != m.player:
                m.uc.mem_write(p + 0x35, b'\x03')
        m.call('start_player', budget=LONG)
        m.put(m.state + 2744, 2)
        self.assertEqual([p for p in m.active(2) if m.byte(p + 0x35) == 2], [m.player])
        before = self.depth_state(m)
        m.select(row, budget=LONG)
        self.assertEqual((m.top(), m.get(m.own['home_practice'])), (m.labels['practice_menu'], 0))
        self.assertEqual(self.depth_state(m), before)
        for position in (QB, 3, 16):                            # first in either of the two chains
            m = self.machine('squad', position=position)
            m.child_services()
            m.call('start_player', budget=LONG)
            before = self.depth_state(m)
            m.select(row, budget=LONG)
            self.assertEqual((m.top(), m.get(m.own['home_practice'])), (m.labels['practice_menu'], 0))
            self.assertEqual(self.depth_state(m), before)

    def test_practice_leaves_an_injured_man_and_a_loaded_career_alone(self):
        row = [r[1] for r in home.HOME_ROWS].index('home_practice_open')
        m = self.machine('squad')                               # injured: he stays where he is
        self.backup(m, 2)
        m.uc.mem_write(m.player + 0x23, bytes([m.byte(m.player + 0x23) | 0x80]))
        m.select(row, budget=LONG)
        self.assertEqual(m.get(m.own['home_practice']), 0)
        for change in ('token', 'list'):                        # another save was loaded meanwhile: its bytes are its own
            m = self.machine('squad')
            self.backup(m, 2)
            m.select(row, budget=LONG)
            self.assertNotEqual(m.get(m.own['home_practice']), 0)
            if change == 'token':
                m.put(m.state + 40, m.s(40) ^ 1)
            else:
                t = m.team(2)
                a, b = m.get(t), m.get(t + 4)
                m.put(t, b)
                m.put(t + 4, a)
            now = self.depth_state(m)
            m.call(m.own['home_frame'], budget=LONG)
            self.assertEqual((m.get(m.own['home_practice']), self.depth_state(m)), (0, now))

    # ---- told to start
    def weeks_ahead(self, m, weeks, bye=False):
        """His next game is `weeks` weeks after the league's week. A week is the real depth pass every simulated week
        begins with (0x2BDCF0) and the week's number; its games are left out."""
        from mod_editor.core.nfl2k5_my_career_progression import FIELDS
        now, run = m.get(WEEK), []
        for week in range(now, now + weeks):
            for i in range(17):
                game = GRID + 8 * (17 * week + i)
                if 2 in (m.byte(game + 1), m.byte(game + 2)):
                    m.uc.mem_write(game, b'\x07' if bye else b'\x03')
        for field, _, _ in FIELDS:
            m.uc.mem_write(m.player + field, b'\x28')            # the depth pass puts him last

        def week():
            run.append((m.byte(m.player + 41) & 0x1C) == 0)
            m.put(WEEK, m.get(WEEK) + 1)
            m.reg('EIP', 0x2BDCF0)
        m.replace_stub(0x247D40, week)
        return run

    def bench(self, m):
        self.backup(m, 3)
        asked = []
        m.replace_stub(0x14E440, lambda: (asked.append(1), m.ret(m.dialog_answer, pop=24)))
        self.starts = []
        m.stubs.append(m.uc.hook_add(UC_HOOK_CODE, lambda *_: self.starts.append(1),
                                     begin=m.labels['mode_start'], end=m.labels['mode_start']))
        return asked

    def second(self, m):
        return bool(m.byte(m.player + 41) & 0x1C and m.byte(m.player + 41) & 0xE0)

    def test_a_man_told_to_start_starts_after_weeks_are_simulated(self):
        yes, no, back = 2, 3, 0xFFFFFFFF
        for told, weeks, bye in (('row', 1, False), ('row', 1, True), ('row', 3, False), ('question', 1, False),
                                 ('question', 2, True), ('question', 0, False), ('old apartment', 1, False)):
            with self.subTest(told=told, weeks=weeks, bye=bye):
                m = self.machine('squad', position=3)
                asked = self.bench(m)
                run = self.weeks_ahead(m, weeks, bye)
                m.dialog_answer = yes
                if told != 'question':
                    m.call('mode_start', ecx=m.manager, budget=LONG)
                    self.assertFalse(self.second(m))
                if told == 'old apartment':
                    m.call(m.own['home_classic_open'], ecx=m.manager, budget=LONG)
                    m.frame(budget=LONG)
                m.select(0, budget=LONG)
                self.assertEqual((len(asked), len(run)), (told == 'question', weeks))
                self.assertEqual(m.top(), 0x51B908)
                self.assertFalse(self.second(m))
                self.assertEqual(m.s(2708), 0)
                self.assertEqual(len(self.starts), 1 + bool(weeks))
                ranks = sorted(m.byte(p + 41) >> 2 & 7 for p in m.active(2) if m.byte(p + 0x35) == 3)
                self.assertEqual(ranks, [min(k, 7) for k in range(len(ranks))])
                m.frame(0x10, budget=LONG)
                m.call(0x617E0, budget=LONG)
                self.assertEqual(m.byte(m.s(2564) + 41) & 0x1C, 0)      # and in the match
        for answer, weeks, hurt in ((no, 0, False), (no, 2, False), (back, 1, False), (yes, 0, True), (yes, 1, True)):
            with self.subTest(answer=answer, weeks=weeks, hurt=hurt):
                m = self.machine('squad', position=3)
                asked = self.bench(m)
                run = self.weeks_ahead(m, weeks)
                if hurt:
                    m.uc.mem_write(m.player + 0x23, bytes([m.byte(m.player + 0x23) | 0x80]))
                m.dialog_answer = answer
                m.put(m.state + 2696, 1)                       # Supersim: Off
                m.select(0, budget=LONG)
                # a hurt man is not asked (his Yes changed nothing): the game opens at once, with the Supersim of a No
                self.assertEqual((len(asked), len(run)), (int(not hurt), 0 if answer == back else weeks))
                self.assertEqual(m.top(), m.labels['apartment'] if answer == back else 0x51B908)
                self.assertTrue(self.second(m))
                self.assertEqual(m.s(2708), int(answer == no or hurt))
                self.assertEqual(m.s(2696), 2 if answer == no or hurt else 1)
                self.assertEqual(self.starts, [])
                if answer == back:
                    continue
                # his own setting comes back with Career Home's first frame, before anything is saved
                m.call(m.own['home_frame'], budget=LONG)
                self.assertEqual((m.s(2696), m.get(m.own['home_practice'])), (1, 0))
                rows = m.labels['settings_rows'] + 52 + 4
                self.assertEqual(m.get(rows), m.labels['m3_supersim_off_text'])

    def test_his_own_supersim_setting_comes_back(self):
        """After a No and for a hurt man: Skip and Off come back, Fast stays, a change made during the game stays, and another
        career's setting is not touched."""
        for was, change, token, end in ((0, None, 0, 0), (1, None, 0, 1), (2, None, 0, 2), (0, 1, 0, 1), (1, None, 2, 2)):
            with self.subTest(was=was, change=change, token=token):
                m = self.machine('squad', position=3)
                self.bench(m)
                m.dialog_answer = 3
                m.put(m.state + 2696, was)
                m.select(0, budget=LONG)
                self.assertEqual((m.top(), m.s(2708), m.s(2696)), (0x51B908, 1, 2))
                if change is not None:
                    m.put(m.state + 2696, change)
                m.put(m.state + 40, m.s(40) + token)
                m.call(m.own['home_frame'], budget=LONG)
                self.assertEqual((m.s(2696), m.get(m.own['home_practice']), m.s(2708)), (end, 0, 0))

    def test_a_no_taken_back_leaves_nothing_waiting(self):
        """No, B on Team Select, then Yes: he starts with his own Supersim setting and nobody waits for his snaps any more."""
        for was in (0, 1, 2):
            with self.subTest(was=was):
                m = self.machine('squad', position=QB)
                asked = self.bench(m)
                m.put(m.state + 2696, was)
                m.dialog_answer = 3
                m.select(0, budget=LONG)
                self.assertEqual((m.top(), m.s(2708), m.s(2696)), (0x51B908, 1, 2))
                m.put(m.manager + 0x100, m.get(m.manager + 0x100) - 2)      # B: Team Select and the page under it are gone
                self.assertEqual(m.top(), m.labels['apartment'])
                m.frame(budget=LONG)
                self.assertEqual((m.s(2708), m.s(2696)), (0, was))
                m.dialog_answer = 2
                m.select(0, budget=LONG)
                self.assertEqual((len(asked), m.top(), m.s(2708), m.s(2696)), (2, 0x51B908, 0, was))
                self.assertEqual(m.byte(m.player + 41) & 0x1C, 0)

    def test_a_lost_place_counts_at_a_position_with_one_starter_too(self):
        """The weekly order writes the second chain only for positions the game lines up twice. A quarterback, safety, back or
        tight end who had started and lost his place keeps 0 there: he is a backup all the same. Put first again when he was told
        to start, asked in the next week, first in practice."""
        practice = [r[1] for r in home.HOME_ROWS].index('home_practice_open')
        for position in (QB, 5, 7, 9):
            with self.subTest(position=position):
                m = self.machine('squad', position=position)
                asked = self.bench(m)
                m.call('mode_start', ecx=m.manager, budget=LONG)
                m.call(0x2BDCF0, budget=LONG)                           # the game's own weekly order
                left = m.byte(m.player + 41)
                self.assertTrue(left & 0x1C)
                self.assertFalse(left & 0xE0, 'the case of this test')
                m.select(practice, budget=LONG)
                self.assertEqual((m.top(), m.byte(m.player + 41) & 0x1C), (m.labels['practice_menu'], 0))
                m.frame(0x200, budget=LONG)
                m.frame(budget=LONG)
                self.assertEqual(m.byte(m.player + 41) & 0x1F, left)
                m.dialog_answer = 0xFFFFFFFF
                m.select(0, budget=LONG)
                self.assertEqual((len(asked), m.top(), m.byte(m.player + 41) & 0x1F), (1, m.labels['apartment'], left & 0x1F))
                m.dialog_answer = 2
                self.weeks_ahead(m, 1)
                m.select(0, budget=LONG)
                self.assertEqual((len(asked), m.top()), (2, 0x51B908))
                self.assertFalse(m.byte(m.player + 41) & 0x1C)

    def test_sim_to_next_appearance_keeps_the_first_man_first(self):
        """SETTINGS + SAVE > SIM TO NEXT APPEARANCE does not go through Play Next Game. Weeks before his game put the first man
        second there too: he is first again when his game opens. A backup stays the backup he is, and nobody is asked."""
        for position, first, weeks in ((QB, True, 1), (1, True, 2), (2, True, 1), (3, True, 1), (3, True, 0),
                                       (QB, False, 1), (1, False, 1), (3, False, 1)):
            with self.subTest(position=position, first=first, weeks=weeks):
                m = self.machine('squad', position=position)
                asked = self.bench(m)
                if first:
                    m.call('mode_start', ecx=m.manager, budget=LONG)
                self.assertEqual(not m.byte(m.player + 41) & 0x1C, first)
                run = self.weeks_ahead(m, weeks)
                m.call('mode_sim_appearance', ecx=m.manager, budget=LONG)
                self.assertEqual((asked, len(run), m.top(), m.s(2708), m.s(2696)), ([], weeks, 0x51B908, 1, 2))
                self.assertEqual(not m.byte(m.player + 41) & 0x1C, first)

    def test_no_game_ahead_asks_nothing(self):
        """Offseason, or no game of his left: a backup is not asked whether he starts, and stays where the coach has him."""
        for stage in (8, 3):
            with self.subTest(stage=stage):
                m = self.machine('squad', position=3)
                asked = self.bench(m)
                m.dialog_answer = 2                                     # Yes, if anybody asked
                for i in range(374):
                    if 2 in (m.byte(GRID + 8 * i + 1), m.byte(GRID + 8 * i + 2)):
                        m.uc.mem_write(GRID + 8 * i, b'\x03')
                m.put(0xE576A4, stage)
                told, steps = [], []
                m.replace_stub(0x14E520, lambda: (told.append(1), m.ret()))
                for step in (0x247D40, 0x2480B0):
                    m.replace_stub(step, lambda: (steps.append(1), m.ret()))
                m.select(0, budget=LONG)
                self.assertEqual((asked, len(told), len(steps)), ([], 1, 1))
                self.assertTrue(self.second(m))
                self.assertEqual((self.starts, m.top()), ([], m.labels['apartment']))

    def test_his_club_never_runs_out_of_quarterbacks(self):
        """With MyPlayer gone the old club keeps two quarterbacks who can play, or takes one back in the trade."""
        m = self.machine('squad')
        others = [p for p in m.active(2) if m.byte(p + 0x35) == QB and p != m.player]
        for p in others[1:]:
            m.uc.mem_write(p + 0x35, b'\x03')
        self.assertTrue(m.ask_trade(), m.texts)
        for club, men, picks, _edge in m.offers():
            self.assertTrue(any(m.byte(p + 0x35) == QB for p in men), (club, men, picks))
            left = [p for p in m.active(club) if m.byte(p + 0x35) == QB and p not in men]
            self.assertTrue(left or m.byte(m.player + 0x35) == QB)

    def test_return_is_near_the_native_value_and_no_club_gives_a_specialist(self):
        """Star, average and low ratings at three positions: 80% to 125% of the game's own value for MyPlayer; only a
        star nobody can match goes for 60%."""
        for position in (QB, 3, 16):
            for rating in (97, 86, 74):
                with self.subTest(position=position, rating=rating):
                    m = self.machine('squad', position=position)
                    m.uc.mem_write(m.player + 0x36, bytes([rating]) * 0x18)
                    worth = m.call(0x2BD440, ecx=m.player, args=(1, 1, m.byte(m.player + 0x24) & 15)) & 0xFFFF
                    if not m.ask_trade():
                        self.assertLess(rating, 86)
                        self.assertIn('No team fits', m.texts[-1])
                        continue
                    for club, men, picks, _edge in m.offers():
                        record = m.own['home_record']
                        m.uc.mem_write(record, bytes(60))
                        for offset, value in ((0, 2), (8, m.team(2)), (12, m.player), (32, m.team(club))):
                            m.put(record + offset, value)
                        for i, p in enumerate(men):
                            m.put(record + 36 + 4 * i, p)
                            self.assertFalse(m.byte(p + 0x35) in (0, 1, 2) and m.byte(p + 0x35) != position)
                        for i, word in enumerate(picks):
                            m.uc.mem_write(record + 48 + 2 * i, struct.pack('<H', word))
                        out = m.STOP + 0x800
                        self.assertEqual(m.call(0x2BAE90, eax=record, args=(out, out + 4, 0), budget=LONG), 1)
                        gets, gives = m.get(out), m.get(out + 4)
                        self.assertGreaterEqual(5 * gives, (3 if worth > 10000 else 4) * gets - 5)
                        self.assertLessEqual(4 * gives, 5 * gets + 44)

    def test_his_value_comes_from_the_routine_the_trade_code_calls(self):
        """Another owner may send the trade code's value call (0x2BACCE) to its own routine: MyPlayer and the men he is
        traded for must be weighed on the same scale, or no return ever adds up to a star's old value."""
        m = self.machine('squad', position=QB)
        m.uc.mem_write(m.player + 0x36, bytes([97]) * 0x18)
        own = m.STOP + 0x900
        m.uc.mem_write(own, bytes.fromhex('b884030000c20c00'))         # everybody is worth 900
        m.uc.mem_write(0x2BACCF, struct.pack('<i', own - 0x2BACD3))
        asked = []
        m.stubs.append(m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: asked.append(m.reg('ECX')), begin=own, end=own))
        self.assertTrue(m.ask_trade())
        self.assertIn(m.player, asked)
        self.assertTrue(any(p != m.player for p in asked))
        self.assertTrue(m.offers())

    def test_request_release_signs_with_any_club(self):
        for kind in self.payloads:
            with self.subTest(kind=kind):
                m = self.machine(kind)
                self.assertTrue(m.ask_release(), m.texts)
                self.assertEqual(m.texts, ['Ask your team to release you? You then choose any team. You stay with your '
                                           'team until you sign.'])
                before = self.snapshot(m)
                m.answers = [0]
                m.select(9, budget=LONG)                       # No to the club: nothing changed
                self.assertEqual((m.top(), self.snapshot(m)), (m.own['home_clubs'], before))
                m.frame(0x200)                                 # B out: still his old club
                self.assertEqual(m.top(), m.own['home_moves'])
                m.select(BACK)
                self.check_league(m, 2)
                # As the captains module's hook in the native number routine does.
                m.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.mem_write(
                    m.player + 13, bytes([m.byte(m.player + 13) & 15])), begin=0x2BD260, end=0x2BD260)
                for club in (9, 9, 31, 0, 2):
                    old, cursor = m.s(56), m.rows()[0]
                    counts = len(m.active(old)), len(m.active(club))
                    marks = m.byte(m.player + 13)
                    m.uc.mem_write(m.player + 13, bytes([marks & 15 | 0x90]))
                    self.assertTrue(m.ask_release(), m.texts)
                    m.select(club, budget=LONG)
                    # Captain marks: a new club's number routine takes them, his own club's new deal does not.
                    self.assertEqual(m.byte(m.player + 13), marks & 15 | (0x90 if old == club else 0))
                    self.assertEqual(m.top(), m.labels['apartment'], m.texts)
                    self.check_league(m, club, old)
                    self.assertEqual((len(m.active(old)), len(m.active(club))),
                                     counts if old == club else (counts[0] - 1, counts[1] + 1))
                    self.assertIn(m.nickname(club), m.texts[-1])
                    self.assertIn(m.byte(m.player + 0x24) & 15, (2, 3, 4))
                    self.assertGreaterEqual(self.room(m, club), 0)
                    now, ledger = m.rows()                     # one release row and one signing row
                    self.assertEqual((now - cursor) % 600, 2)
                    # MyPlayer never went through the free-agent list or a teamless save.
                    self.assertNotIn(m.player, m.free_agents())

    def test_a_tight_club_pays_what_its_cap_allows(self):
        m = self.machine('squad')
        m.uc.mem_write(m.player + 0x36, b'\x5f' * 0x18)
        self.assertTrue(m.ask_release())
        m.call(0xC3F00, ecx=m.team(9), budget=LONG)
        payroll = m.get(m.team(9) + 0x124)
        m.put(0xE3C278, payroll + 600)
        m.select(9, budget=LONG)
        self.check_league(m, 9, 2)
        self.assertLessEqual(self.salary(m), 600)
        self.assertGreater(self.salary(m), 200)   # still a real contract
        self.assertGreaterEqual(self.room(m, 9), 0)
        self.assertIn('tight under the cap', m.texts[-1])

    def test_a_full_club_cuts_one_man(self):
        m = self.machine('squad')
        club = next(i for i in range(32) if i != 2 and len(m.active(i)) >= 53)
        m.put(STAGE, 8)
        self.assertTrue(m.ask_release(), m.texts)
        before = set(m.active(club))
        m.select(club, budget=LONG)
        self.assertIn('They cut one player to make room.', m.texts[-2])
        self.check_league(m, club, 2)
        self.assertEqual(len(m.active(club)), 53)
        gone = before - set(m.active(club))
        self.assertEqual(len(gone), len(before) - 52)

    def test_a_refused_signing_leaves_him_where_he_was(self):
        m = self.machine('squad')
        self.assertTrue(m.ask_release())
        team, record = m.team(9), bytes(m.uc.mem_read(m.player, 84))
        men = m.active(2)

        def corrupt():            # as the signing suite does: the real append must refuse this metadata
            if m.reg('ECX') == m.player:
                m.uc.mem_write(team + 0x19B, b'\x03')
        m.stub(0x3228A0, corrupt)
        m.select(9, budget=LONG)
        self.assertIn('could not make room', m.texts[-1])
        self.assertIn(m.player, m.active(2))
        self.assertEqual(sorted(m.active(2)), sorted(men))
        now = bytes(m.uc.mem_read(m.player, 84))
        self.assertEqual([i for i in range(84) if now[i] != record[i] and i != 41], [])   # only the depth byte may move
        self.assertNotIn(m.player, m.free_agents())
        m.uc.mem_write(team + 0x19B, b'\0')
        self.check_league(m, 2)

    def test_a_free_agent_signs_without_a_release(self):
        """His club already let him go (MyCareer state 4): no trade, and any club may sign him."""
        m = self.machine('squad')
        m.call(0x2BD900, ecx=m.team(2), edx=m.player, args=(1, 1), budget=LONG)
        m.call('resolve_team', budget=LONG)
        self.assertEqual((m.s(24), m.free_agents().count(m.player)), (4, 1))
        self.assertFalse(m.ask_trade())
        self.assertIn('You have no team', m.texts[-1])
        m.texts.clear()
        m.select(RELEASE, budget=LONG)
        self.assertEqual((m.top(), m.texts), (m.own['home_clubs'], []))
        m.select(5, budget=LONG)
        self.check_league(m, 5)
        self.assertNotIn('release', m.texts[0])

    def test_trades_refuse_with_the_reason(self):
        m = self.machine('squad')
        def refused(text):
            self.assertFalse(m.ask_trade())
            self.assertEqual(m.top(), m.own['home_moves'])
            self.assertIn(text, m.texts[-1])
            m.select(BACK)
        medical = m.get(m.player + 0x20)
        m.put(m.player + 0x20, medical | 4 << 22)
        refused('You are injured')
        m.put(m.player + 0x20, medical)
        attributes = bytes(m.uc.mem_read(m.player + 0x36, 0x18))
        m.uc.mem_write(m.player + 0x36, b'\x14' * 0x18)
        refused('No team fits right now')
        m.uc.mem_write(m.player + 0x36, attributes)
        m.put(STAGE, 8)
        m.put(WEEK, 14)
        refused('The trade deadline has passed')
        self.assertTrue(m.ask_release())                       # a release has no deadline
        m.frame(0x200)
        m.select(BACK)
        m.put(STAGE, 7)
        m.put(WEEK, 0)
        self.assertTrue(m.ask_trade(), m.texts)

    def test_a_half_played_week_finishes_first(self):
        """His club played, others did not: a move now could give him two games in one week."""
        m = self.machine('squad')
        week = GRID + 136 * m.get(WEEK)
        for i in range(17):
            game = week + 8 * i
            if m.byte(game) != 7 and 2 in (m.byte(game + 1), m.byte(game + 2)):
                m.uc.mem_write(game, b'\x03')
        before, weeks = self.snapshot(m), []
        m.answers = [0]
        self.assertFalse(m.ask_release())
        self.assertIn('already played this week', m.texts[-1])
        self.assertEqual(self.snapshot(m), before)

        def advance():
            weeks.append(m.get(WEEK))
            m.put(WEEK, m.get(WEEK) + 1)
            m.ret()
        m.replace_stub(0x247D40, advance)
        m.texts.clear()
        m.select(RELEASE, budget=LONG)
        self.assertEqual((m.top(), len(weeks)), (m.own['home_clubs'], 1))

    def test_everything_follows_him_through_match_save_and_reload(self):
        for kind in ('retail', 'squad'):   # the fixture's save stream is the retail-size arena; the grown one is played
            with self.subTest(kind=kind):
                m = self.machine(kind)
                self.assertTrue(m.ask_trade(), m.texts)
                club = m.offers()[0][0]
                m.select(0, budget=LONG)
                self.assertTrue(m.ask_release())
                m.select(31 if club != 31 else 30, budget=LONG)
                club = m.s(56)
                slot = m.call('mode_next_fixture', budget=LONG)
                game = GRID + 8 * slot
                self.assertIn(club, (m.byte(game + 1), m.byte(game + 2)))
                xp = bytes(m.uc.mem_read(m.state + 24, 200))
                saved = m.native_save(budget=LONG)
                payload, grown = self.payloads[kind]
                cold = Machine(payload, grown)
                cold.payload = payload
                self.addCleanup(cold.close)
                cold.capacity = m.capacity
                cold.cold(self.roster, saved)
                cold.player = cold.call('primary', budget=LONG)
                cold.own = m.own
                self.assertEqual(cold.top(), cold.labels['apartment'])
                self.assertEqual(cold.player - cold.root, m.player - m.root)
                self.check_league(cold, club)
                self.assertEqual(cold.owners(), m.owners())
                self.assertEqual(cold.rows(), m.rows())
                self.assertEqual(cold.uc.mem_read(cold.state + 40, 16), xp[16:32])
                # The next game is his new club's and he is in it.
                match = cold.launch(budget=LONG)
                self.assertNotEqual(match, 0)
                self.assertEqual(cold.s(56), club)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'Unicorn and the pinned USA XBE/ROST required')
class PassTargetTests(unittest.TestCase):
    """tools/mycareer_home/target.c through the CPU passer's own instructions 0x19B2F5..0x19B2FE. The two units, the
    target grid and the pad word are inputs."""
    ROWS, PLANS, CLOCK, UNITS, PAD = 0xBE4820, 0xC16590, 0x36F0000, 0x36F1000, 0xB37A78
    SIDE = UNITS + 0x7000                      # his team; its +8 +0xC +4 is the goal line it plays for

    @classmethod
    def setUpClass(cls):
        cls.payload = home.apply(mode.apply(retail_bytes())[0])[0]
        cls.roster = retail_roster()

    def setUp(self):
        self.m = m = Machine(self.payload, None)
        m.payload = self.payload
        self.addCleanup(m.close)
        m.career(self.roster)
        m.uc.mem_map(0x36F0000, 0x10000)
        self.me, self.mate = self.UNITS, self.UNITS + 0x1000
        m.put(0xE6029C, self.CLOCK)
        self.f(self.CLOCK + 0x10, 2.0)
        for k, unit in enumerate((self.mate, self.me)):
            m.put(unit + 0xC, unit + 0x200)
            m.put(unit + 0x200, 0xFFFFFFFF if unit == self.mate else 0)
            m.put(unit + 0x18, unit + 0x300)
            m.put(unit + 0x20, unit + 0x400)
            m.put(self.PLANS + 0x98 * k, unit)
            row = self.ROWS + 0xA0 * k
            m.put(row, unit); m.put(row + 4, 0); m.put(row + 8, 2); m.put(row + 0x10, 1)
        m.put(0xBE480C, 2)
        m.put(0xBE4810, 0)
        self.f(0xBE47C8, 2.1)
        m.uc.mem_write(m.labels['mode_unit_present'], b'\xa1' + struct.pack('<I', self.UNITS + 0x3000) + b'\xc3')
        self.put_present(self.me)
        self.entered = 0
        m.replace_stub(0x70A10, None)          # the native pad word
        # a live play, the ball in the quarterback's hands; home_target runs once a frame
        self.passer, self.pick, self.record, self.die = self.UNITS + 0x2000, self.UNITS + 0x2800, self.UNITS + 0x2C00, 99
        m.put(0xE602B8, 14); m.put(0xE602C0, 2); m.put(0xE60280, self.SIDE)
        m.put(self.passer + 0x18, self.passer + 0x300)
        self.f(self.passer + 0x338, -600.0)
        m.put(self.SIDE + 8, self.SIDE + 0x100); m.put(self.SIDE + 0x10C, self.SIDE + 0x200); self.f(self.SIDE + 0x204, 5486.4)
        for unit in (self.me, self.mate, self.passer):
            m.put(unit + 0x38, self.SIDE)
            m.put(unit + 0x3C, self.record)
        m.uc.mem_write(self.record + 0x35, bytes([3]))
        m.put(0xE5FC00, self.UNITS + 0x3004); m.put(self.UNITS + 0x3004, self.passer)
        m.put(self.passer + 0x20, self.passer + 0x400); m.put(self.passer + 0x400 + 0x310, self.pick)
        m.replace_stub(0x48BC0, lambda: m.ret(self.die))
        # the passer's arm (0x17B010 reads a rating through live game tables): 0.8, returned in st(0)
        self.f(self.UNITS + 0x3300, .8)
        m.uc.mem_write(0x17B010, b'\xd9\x05' + struct.pack('<I', self.UNITS + 0x3300) + b'\xc2\x04\x00')
        m.uc.hook_add(m.u.UC_HOOK_CODE, self._enter, begin=m.own['home_plan'], end=m.own['home_plan'])

    def _enter(self, *_args):
        self.entered += 1

    def f(self, va, *values):
        self.m.uc.mem_write(va, struct.pack(f'<{len(values)}f', *values))

    def floats(self, va, n=1):
        return struct.unpack(f'<{n}f', self.m.uc.mem_read(va, 4 * n))

    def tick(self, clock=None, call=False):
        if clock is not None:
            self.f(self.CLOCK + 0x10, clock)
        self.m.put(self.PAD + 0x244 * self.m.s(32), 0x200 if call else 0)
        self.m.call(self.m.own['home_target'])

    def settle(self, clock):
        """The play is under way, one of those on which he is not in the passer's reads."""
        self.rated(90)
        self.tick(clock - 0.1)
        for _ in range(8):
            self.tick(clock)
        self.assertEqual(self.m.get(0xBE4810), 0)

    def put_present(self, unit):
        # the binder's answer (which body is MyPlayer) is an input here
        self.m.put(self.UNITS + 0x3000, unit)

    def ask(self, row):
        """The passer's question for one row: EAX at 0x19B2FC, with EDI, EBX, ESI kept."""
        m = self.m
        kept = (0x11223344, 0x55667788)
        m.reg('EDI', self.ROWS + 0xA0 * row); m.reg('EBX', kept[0]); m.reg('ESI', kept[1])
        before = m.reg('ESP')
        m.uc.emu_start(0x19B2F5, 0x19B2FC, count=200000)
        self.assertEqual((m.reg('EDI'), m.reg('EBX'), m.reg('ESI'), m.reg('ESP')), (self.ROWS + 0xA0 * row, *kept, before))
        return m.reg('EAX')

    def test_myplayer_is_scored_where_he_is_and_the_others_on_their_routes(self):
        m = self.m
        self.assertEqual(self.ask(0), self.PLANS + 0xC, 'a team mate keeps his planned route')
        self.f(self.me + 0x330, 500.0, 0.0, 1000.0)
        self.f(self.me + 0x340, -200.0, 0.0, 600.0)
        m.put(m.own['home_call'] + 40, 2)          # drawn: a play that is not his
        plan = self.ask(1)
        self.assertEqual(plan, m.own['home_call'])
        t0, x0, z0 = self.floats(plan, 3)
        t1, x1, z1 = self.floats(plan + 16, 3)
        self.assertTrue(m.get(plan + 12) & 0x20, 'the first point opens the catch segment')
        t0, t1 = t0 - 2.0, t1 - 2.0
        self.assertAlmostEqual(t0, self.throw_time(x0, z0) + .02, delta=.03, msg='when a ball thrown now arrives')
        self.assertAlmostEqual(t1, t0 + .4, places=3)
        for t, x, z in ((t0, x0, z0), (t1, x1, z1)):
            lead = max(0.0, min(t + .12, 1.4 * t - .45))
            self.assertAlmostEqual(x, 500 - 200 * lead, delta=.1)
            self.assertAlmostEqual(z, 1000 + 600 * lead, delta=.1)
        self.assertEqual(m.get(self.ROWS + 0xA0 + 8), 1, 'his four points are computed again on every pass')
        self.assertEqual(m.get(self.ROWS + 8), 2, 'nobody else is recomputed')

    def throw_time(self, x, z):
        """The game's own seconds for a throw from the passer to a point."""
        m = self.m
        self.f(self.UNITS + 0x3100, x, 0.0, z, 1.0)
        esp = m.reg('ESP')
        m.reg('ESP', esp - 4); self.f(esp - 4, 0.75)
        m.reg('ESI', self.passer); m.reg('ECX', self.UNITS + 0x3100)
        m.uc.mem_write(self.UNITS + 0x3200, b'\xe8' + struct.pack('<i', 0x1995A0 - (self.UNITS + 0x3205))
                       + b'\xd9\x1d' + struct.pack('<I', self.UNITS + 0x3110) + b'\x90')
        m.uc.emu_start(self.UNITS + 0x3200, self.UNITS + 0x320B, count=200000)
        m.reg('ESP', esp)
        return self.floats(self.UNITS + 0x3110)[0]

    def test_the_lead_grows_with_the_distance_and_a_standing_man_gets_the_ball_at_his_body(self):
        m = self.m
        leads = []
        self.f(self.passer + 0x338, 0.0)
        for yards in (3, 12, 25, 40):
            self.f(self.me + 0x330, 0.0, 0.0, 91.44 * yards)
            self.f(self.me + 0x340, 100.0, 0.0, 0.0)      # slow, so his own way does not make the throw longer
            _t, x, _z = self.floats(self.ask(1), 3)
            leads.append(x / 100)
        self.assertEqual(leads, sorted(leads))
        self.assertLess(leads[0], .5, 'a short throw comes to his body')
        self.assertGreater(leads[2], 1.2)
        self.assertLessEqual(leads[3], 2.321)
        self.f(self.me + 0x340, 0.0, 0.0, 0.0)
        plan = self.ask(1)
        for point in (plan, plan + 16):
            self.assertEqual(self.floats(point + 4, 2), self.floats(self.me + 0x330) + self.floats(self.me + 0x338))
        self.f(self.me + 0x330, 2200.0, 0.0, 5300.0)
        self.f(self.me + 0x340, 800.0, 0.0, 800.0)
        plan = self.ask(1)
        for point in (plan, plan + 16):
            self.assertEqual(self.floats(point + 4, 2), (2330.0, 5390.0), 'never past the sideline or the back line')

    def test_nobody_throws_to_him_out_of_bounds(self):
        self.settle(2.0)
        for x, speed, want in ((2400.0, 0.0, .9), (2500.0, 0.0, -1.0), (-2500.0, 0.0, -1.0), (2300.0, 800.0, -1.0),
                               (2500.0, -800.0, .9)):
            self.f(self.me + 0x330, x, 0.0, 0.0)
            self.f(self.me + 0x340, speed, 0.0, 0.0)
            for k in range(4):
                self.f(self.ROWS + 0xA0 + 0x34 + 32 * k, .9)
            self.tick(2.1)
            for k in range(4):
                self.assertAlmostEqual(self.floats(self.ROWS + 0xA0 + 0x34 + 32 * k)[0], want, places=5)

    def test_nobody_throws_backward_to_him(self):
        m = self.m
        self.settle(2.0)
        # where he is and how he runs, seen from the passer toward the goal line (yards, yards a second); both ways of the field
        for way in (1, -1):
            self.f(self.SIDE + 0x204, 5486.4 * way); self.f(self.passer + 0x338, -300.0 * way)
            for ahead, speed, want in ((3.0, 0.0, .9), (1.0, 0.0, -1.0), (-4.0, 6.0, -1.0), (3.0, 6.0, .9), (3.0, -6.0, -1.0), (15.0, -8.0, .9)):
                for looks, taken in ((0x19BB60, want < 0), (0x19BAE0, False)):
                    with self.subTest(way=way, ahead=ahead, speed=speed, looks=hex(looks)):
                        self.f(self.me + 0x330, 0.0, 0.0, (91.44 * ahead - 300) * way)
                        self.f(self.me + 0x340, 0.0, 0.0, 91.44 * speed * way)
                        m.put(self.pick, looks); m.put(self.pick + 0x40, self.me)
                        for k in range(4):
                            self.f(self.ROWS + 0xA0 + 0x34 + 32 * k, .9)
                        self.tick(2.1)
                        self.assertEqual([round(v, 4) for v in self.open_at(1)], [want] * 4)
                        self.assertEqual(m.get(self.pick + 0x40), 0 if taken else self.me)

    def test_the_release_flag_is_raised_for_myplayer_after_the_snap_or_on_his_call(self):
        m = self.m
        flag = lambda unit: m.get(unit + 0x400 + 0x420)  # noqa: E731
        self.tick(0.5)
        self.assertEqual((flag(self.me), flag(self.mate)), (0, 0), 'not at the snap')
        off_route = lambda unit: m.get(unit + 0x400 + 0x584) & 1  # noqa: E731
        self.assertEqual(off_route(self.me), 0)
        self.tick(1.5)
        self.assertEqual((off_route(self.me), off_route(self.mate)), (1, 0), 'led by his run, not by his route')
        m.put(self.me + 0x400 + 0x420, 0)
        m.put(self.me + 0x400 + 0x420, 0x4000)
        self.tick(1.1)
        self.assertEqual((flag(self.me), flag(self.mate)), (0x24000, 0))
        m.put(self.me + 0x400 + 0x420, 0)
        self.tick(0.5, call=True)
        self.assertEqual((flag(self.me), flag(self.mate)), (0x20000, 0))

    def rated(self, rating):
        self.m.replace_stub(0x246D90, lambda: self.m.ret(rating, pop=0))

    def plays(self, frm, to, mine, others=0.95):
        """Frames of one play; the passer's grid scores the row he reads. The clock of the first throw to MyPlayer."""
        m, clock, seen = self.m, frm, 0
        while clock < to:
            if m.get(0xBE4810) == 1:
                self.scores(mine, others)
                seen += 1
            self.tick(clock)
            if self.open_at(1)[0] > 1.29 and m.get(0xBE4810) == 1:
                return clock, seen
            clock = round(clock + 1 / 30, 4)
        return None, seen

    def test_the_passer_glances_at_him_and_goes_on_where_he_was(self):
        m = self.m
        self.rated(90)
        self.die = 9                               # one of his plays, but he is not clearly open
        self.scores((-1.0,) * 4)
        self.tick(0.1)
        got, seen = self.plays(0.2, 3.0, (0.65,) * 4)
        self.assertIsNone(got)
        self.assertGreaterEqual(seen, 20)
        self.assertLess(seen, 60)
        for _ in range(8):
            self.tick(3.0)
        self.assertEqual(m.get(0xBE4810), 0)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [0.65] * 4, 'his score is the native one')

    def test_on_the_other_plays_he_is_read_in_his_turn(self):
        m = self.m
        self.rated(90)
        self.die = 99
        self.scores((-1.0,) * 4)
        self.tick(0.1)
        self.assertEqual(self.plays(0.2, 3.0, (0.95,) * 4), (None, 0), 'no glance')
        self.scores((0.95, 0.2, float('-inf'), 1.5))
        self.tick(3.0)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [0.95, 0.2, float('-inf'), 1.5],
                         'his native score stays')
        self.assertEqual([round(v, 4) for v in self.open_at(0)], [0.8] * 4)
        # until he calls: then he is looked at like on his own plays
        for clock in (3.01, 3.04):
            self.tick(clock, call=True)
        self.assertEqual(m.get(0xBE4810), 1)

    def test_an_open_man_gets_the_ball_on_the_plays_that_are_his(self):
        m = self.m
        for position, rating, share in ((3, 90, 30), (3, 60, 10), (3, 99, 30), (7, 90, 15), (8, 90, 12), (9, 90, 19), (9, 75, 12),
                                        (0, 99, 0), (14, 99, 0)):
            m.uc.mem_write(self.record + 0x35, bytes([position]))
            self.rated(rating)
            for die, his in ((share - 1, True), (share, False)):
                if die < 0:
                    continue
                self.die = die
                m.put(0xBE4810, 0)
                self.tick(0.1)
                got, _ = self.plays(0.2, 2.2, (1.1, 0.2, 0.0, 0.0))
                self.assertEqual(got is not None, his, (position, rating, die))
                if got:
                    self.assertGreater(got, 1.1 + .1 * (die & 7))
        # not open enough, on a play that is his
        self.die = 0
        m.uc.mem_write(self.record + 0x35, bytes([3]))
        m.put(0xBE4810, 0)
        self.tick(0.1)
        self.assertIsNone(self.plays(0.2, 2.5, (0.95,) * 4)[0])

    def test_a_man_who_is_covered_again_loses_the_ball(self):
        m = self.m
        self.rated(90)
        self.die = 0
        self.tick(0.1)
        got, _ = self.plays(0.2, 2.5, (1.1,) * 4)
        self.assertIsNotNone(got)
        self.scores((0.3,) * 4)
        for i in range(8):
            self.tick(got + 0.02 * i)
        self.assertTrue(all(v <= 0.3 for v in self.open_at(1)), self.open_at(1))

    def flight(self, stick=0.0, command=0, ball=(0.0, 0.0), spot=(0.0, 0.0), flags=0, target=None, due=.3, run=(0.0, 0.0)):
        """One frame with a pass in the air: (stick, command, AI flags) of MyPlayer's control block afterwards. Yards from
        where he stands: the ball, and where it will be in `due` seconds; he runs `run` yards a second."""
        m, control, ball_at = self.m, self.me + 0x200, self.UNITS + 0x3100
        m.put(0xE602C0, 4)
        m.put(0xE3C000, self.me if target is None else target)
        m.put(0xE537F0, self.UNITS + 0x3080); m.put(self.UNITS + 0x3080 + 0x14, ball_at)
        self.f(self.me + 0x300 + 0x30, 100.0, 0.0, 200.0)
        self.f(self.me + 0x300 + 0x40, 91.44 * run[0], 0.0, 91.44 * run[1])
        self.f(ball_at, 100 + 91.44 * ball[0], 200.0, 200 + 91.44 * ball[1])
        self.f(ball_at + 0x10, 91.44 * (spot[0] - ball[0]) / due, 0.0, 91.44 * (spot[1] - ball[1]) / due)
        m.put(0xBF0E08, 0)              # the game's own catch point is given up while the stick is held
        m.put(control + 8, flags); self.f(control + 0x10, stick); m.put(control + 0x1C, command)
        self.tick(3.0)
        return round(self.floats(control + 0x10)[0], 3), m.get(control + 0x1C), m.get(control + 8)

    def test_with_the_stick_let_go_the_game_runs_him_to_the_ball(self):
        self.assertEqual(self.flight(ball=(20, 5), spot=(4, 4)), (0.0, 0, 4))
        # under the stick the play stays his, with or without a button
        self.assertEqual(self.flight(stick=0.9, ball=(20, 5), spot=(4, 4)), (0.9, 0, 0))
        self.assertEqual(self.flight(stick=0.9, command=0x67, ball=(20, 5), spot=(4, 4)), (0.9, 0x67, 0))
        self.assertEqual(self.flight(command=0x67, ball=(20, 5), spot=(4, 4)), (0.0, 0, 4), 'nor does a button alone')
        # the last moment, the ball passes near him: the catch needs no button, the stick held or not
        self.assertEqual(self.flight(stick=1.0, ball=(5, 5), spot=(1, 1)), (0.0, 0, 4))
        self.assertEqual(self.flight(stick=1.0, ball=(5, 5), spot=(1, 1), due=.8), (1.0, 0, 0), 'too early')
        self.assertEqual(self.flight(stick=1.0, ball=(5, 9), spot=(4, -4)), (1.0, 0, 0), 'it passes four yards away')
        self.assertEqual(self.flight(stick=1.0, ball=(2, 9), spot=(2.5, 0), run=(8.0, 0.0)), (0.0, 0, 4), 'he runs under it')
        self.assertEqual(self.flight(stick=1.0, ball=(2, 9), spot=(2.5, 0), run=(-8.0, 0.0)), (1.0, 0, 0), 'he runs away from it')
        self.assertEqual(self.flight(stick=1.0, ball=(5, 5), spot=(9, 9)), (1.0, 0, 0), 'it is past him')
        # and a button, pressed then, does not take it away
        self.assertEqual(self.flight(stick=1.0, command=0x67, ball=(5, 5), spot=(1, 1)), (0.0, 0, 4))
        self.assertEqual(self.flight(stick=1.0, command=0x67, ball=(5, 9), spot=(4, -4)), (1.0, 0x67, 0))

    def test_the_game_lets_go_of_him_when_the_ball_is_down_or_not_his(self):
        m, control = self.m, self.me + 0x200
        self.assertEqual(self.flight(target=self.mate), (0.0, 0, 0))
        self.assertEqual(self.flight(target=self.mate, flags=4)[2], 4, 'a flag the game set stays')
        self.assertEqual(self.flight(ball=(20, 5))[2], 4)
        m.put(0xE602C0, 2)                           # caught
        self.tick(3.1)
        self.assertEqual(m.get(control + 8), 0)
        m.put(control + 8, 4)
        self.tick(3.2)
        self.assertEqual(m.get(control + 8), 4, 'only what this put there is taken away')
        # his own pass, and the game had already set the flag itself
        self.assertEqual(self.flight(ball=(20, 5), flags=4)[2], 4)
        m.put(0xE602C0, 2)
        self.tick(3.3)
        self.assertEqual(m.get(control + 8), 4)
        # a pass of the other team, or a man the computer plays: nothing
        m.put(0xE60280, 0x78)
        self.assertEqual(self.flight(ball=(3, 1)), (0.0, 0, 0))
        m.put(0xE60280, self.SIDE); m.put(control, 0xFFFFFFFF)
        self.assertEqual(self.flight(ball=(3, 1)), (0.0, 0, 0))

    def at_the_line(self, phase=13, kind=4, wait=9.5, play=0x11, kneel=0x22, caller=0, situation=4):
        """One frame before the snap: (seconds the passer still waits, may he change the play)."""
        m, selector, task = self.m, self.SIDE + 0x300, self.pick
        m.put(self.SIDE + 0xC, selector)
        m.put(selector + 0xC, play); m.put(selector + 0x30, kneel); m.put(selector + 0x24, 0x40)
        m.put(0xB3EF60 + 0x50 * 3 + 0x38, self.SIDE)           # the passer's entry of the 22 men
        m.put(0xB3EF60 + 0x50 * 3 + 0x20, self.passer + 0x400)
        m.put(task, 0x2D38F0); self.f(task + 0x60, wait)
        m.put(0xE602B8, phase); m.put(0xE602BC, kind); m.put(0xE602B4, situation); m.put(m.state + 2736, caller)
        self.tick(1.0)
        self.assertEqual(m.get(selector + 0x24) & ~0x400, 0x40)
        # the game's own audible question (0x2D2B4A, EBX the selector): does it go on to look for another play?
        m.reg('EBX', selector); m.reg('EDI', self.SIDE)
        m.uc.emu_start(0x2D2B4A, 0x2D2B52, count=3) if not m.get(selector + 0x24) & 0xC00 else m.uc.emu_start(0x2D2B4A, 0x2D2B96, count=3)
        self.assertIn(m.reg('EIP'), (0x2D2B52, 0x2D2B96))
        return round(self.floats(task + 0x60)[0], 2), m.reg('EIP') == 0x2D2B52

    def test_the_passer_runs_the_play_he_called_and_snaps_it(self):
        self.assertEqual(self.at_the_line(), (4.0, False))
        self.assertEqual(self.at_the_line(phase=12, kind=5), (4.0, False))
        self.assertEqual(self.at_the_line(wait=1.75), (1.75, False), 'an ordinary wait stays')
        self.assertEqual(self.at_the_line(kind=6), (9.5, False), 'a kick keeps its wait')
        self.assertEqual(self.at_the_line(play=0x22), (9.5, False), 'so does the kneel')
        # not his call: the coach calls, the other club has the ball, the play is live, he is not on the field
        self.assertEqual(self.at_the_line(caller=2), (9.5, True))
        self.assertEqual(self.at_the_line(phase=14), (9.5, True))
        self.assertEqual(self.at_the_line(phase=11), (9.5, True))
        self.m.put(0xE60280, self.SIDE + 0x600)      # the other club
        self.assertEqual(self.at_the_line(), (9.5, True))
        self.m.put(0xE60280, self.SIDE)
        self.put_present(0)
        self.assertEqual(self.at_the_line(), (9.5, True))

    def test_the_points_stay_inside_the_field(self):
        self.f(self.me + 0x330, 2400.0, 0.0, 5400.0)
        self.f(self.me + 0x340, 900.0, 0.0, 900.0)
        plan = self.ask(1)
        self.assertEqual(self.floats(plan + 4, 2), (2330.0, 5390.0))
        self.assertEqual(self.floats(plan + 20, 2), (2330.0, 5390.0))

    def test_without_a_stick_a_match_or_a_career_the_plan_is_native(self):
        m = self.m
        m.put(self.me + 0x200, 0xFFFFFFFF)
        self.assertEqual(self.ask(1), self.PLANS + 0x98 + 0xC, 'the CPU runs his route')
        m.put(self.me + 0x200, 0)
        self.put_present(0)
        self.assertEqual(self.ask(1), self.PLANS + 0x98 + 0xC)
        self.put_present(self.me)
        for phase in (0, 2, 4):
            m.put(m.state + 24, phase)
            self.entered = 0
            self.assertEqual(self.ask(1), self.PLANS + 0x98 + 0xC)
            self.assertEqual(self.ask(0), self.PLANS + 0xC)
            m.put(self.PLANS, 1)
            self.assertEqual(self.ask(0), 0, 'a receiver without a route has no plan')
            m.put(self.PLANS, self.mate)
            self.assertEqual(self.entered, 0, 'this section may not be in memory without a career')

    def test_the_receiver_code_keeps_the_planned_route(self):
        m = self.m
        self.assertEqual(m.call(0x224CF0, ecx=self.me), self.PLANS + 0x98 + 0xC)
        self.assertEqual(m.call(0x224CF0, ecx=self.mate), self.PLANS + 0xC)
        self.assertEqual(m.call(0x224CF0, ecx=0x1234), 0)

    def scores(self, mine, others=0.8):
        for i, score in enumerate(mine):
            self.f(self.ROWS + 0xA0 + 0x34 + 32 * i, score)
            self.f(self.ROWS + 0x34 + 32 * i, others)

    def open_at(self, row):
        return [self.floats(self.ROWS + 0xA0 * row + 0x34 + 32 * i)[0] for i in range(4)]

    def test_calling_for_the_ball_moves_the_read_and_opens_him(self):
        m = self.m
        self.settle(2.0)
        self.scores((0.9, 0.1, 1.5, float('-inf')), 1.9)
        self.tick(2.0)
        self.assertEqual(m.get(0xBE4810), 0, 'no call, no change')
        self.assertAlmostEqual(self.open_at(1)[0], 0.9, places=5)
        self.scores((0.9, 0.1, 1.5, float('-inf')), 1.9)
        m.put(self.ROWS + 0xA0 + 4, 3)
        self.tick(2.0, call=True)
        self.assertEqual((m.get(0xBE4810), m.get(self.ROWS + 0xA0 + 4)), (1, 0), 'the read goes to MyPlayer')
        self.assertAlmostEqual(self.floats(0xBE47C8)[0], 2.3, places=4)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [1.3, 0.1, 1.5, float('-inf')])
        self.assertEqual([round(v, 4) for v in self.open_at(0)], [1.2] * 4, 'nobody ranks above him')
        # the call lasts to the throw, however long he was covered, and never into the next play
        for clock, scores, read in ((3.9, 0.9, 1), (4.5, 0.2, 0), (6.5, 0.9, 1), (0.5, 0.9, 0)):
            self.scores((scores,) * 4, 1.9)
            m.put(m.own['home_call'] + 52, 0x42C80000)      # no glance at a covered man in this frame
            m.put(0xBE4810, 0)
            self.tick(clock)
            self.assertEqual(m.get(0xBE4810), read, (clock, scores))

    def test_a_call_is_answered_when_he_is_half_open_his_own_plays_want_more(self):
        m = self.m
        self.settle(2.0)
        m.put(m.own['home_call'] + 40, 1)                   # one of his own plays (drawn, wants), from the start
        m.put(m.own['home_call'] + 44, 1)
        m.put(m.own['home_call'] + 48, 0)
        m.put(m.own['home_call'] + 52, 0x42C80000)          # no glances here
        self.scores((0.5, 0.96, 0.4, 0.0))
        self.tick(2.0)
        self.assertEqual(m.get(m.own['home_call'] + 68), 0, 'without a call .96 is not open')
        self.scores((0.5, 1.1, 0.4, 0.0))
        self.tick(2.02)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [0.5, 1.3, 0.4, 0.0], 'only his good points are raised')
        self.scores((0.3, 0.78, 0.4, 0.0))
        self.tick(2.04, call=True)
        self.assertEqual(m.get(m.own['home_call'] + 68), 0, 'covered')
        self.scores((0.3, 0.82, 0.4, 0.0))
        self.tick(2.06)
        self.assertEqual(m.get(m.own['home_call'] + 68), 1)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [0.3, 1.3, 0.4, 0.0])

    def test_a_call_from_a_covered_man_opens_nothing(self):
        self.settle(2.0)
        self.scores((0.4, 0.2, 0.78, 0.0))
        self.tick(2.0, call=True)
        self.assertEqual(self.m.get(0xBE4810), 1, 'a glance at the man who calls')
        for _ in range(6):
            self.tick(2.0)
        self.assertEqual(self.m.get(0xBE4810), 0, 'the passer does not wait for a covered man')
        self.assertAlmostEqual(self.floats(0xBE47C8)[0], 2.1, places=4)
        self.assertEqual([round(v, 4) for v in self.open_at(1)], [0.4, 0.2, 0.78, 0.0])
        self.assertEqual([round(v, 4) for v in self.open_at(0)], [0.8] * 4)

    def test_a_call_from_between_two_men_changes_nothing(self):
        m, units = self.m, 0xB3EF60
        self.f(self.me + 0x330, 100.0, 0.0, 1000.0)
        for i, (side, dx) in enumerate(((self.SIDE, 50.0), (0x88, 300.0), (0x88, 330.0))):
            body = self.UNITS + 0x5000 + 0x100 * i
            m.put(units + 0x50 * i + 0x18, body)
            m.put(units + 0x50 * i + 0x38, side)
            self.f(body + 0x30, 100.0 + dx, 0.0, 1000.0)
        self.settle(2.0)
        self.scores((0.9,) * 4)
        self.tick(2.0, call=True)
        self.assertEqual(m.get(0xBE4810), 1, 'one opponent and a team mate near him')
        m.put(0xBE4810, 0)
        self.f(self.UNITS + 0x5230, 100.0, 0.0, 1310.0)
        self.scores((0.9,) * 4)
        self.tick(2.1)
        self.assertEqual(m.get(0xBE4810), 0)
        self.assertEqual(self.open_at(1), [-1.0] * 4, 'he is scored again before anybody throws to him')
        # the same with the two men there from the start, no call accepted before
        self.settle(3.0)
        m.put(0xBE4810, 0)
        self.scores((0.9,) * 4)
        for i in range(8):
            self.tick(3.0 + 0.02 * i, call=not i)
            self.assertEqual(m.get(0xBE4810), 0, 'no glance either')
            self.assertEqual(self.open_at(1), [-1.0] * 4)

    def test_no_long_throw_with_a_man_at_his_hip(self):
        m, units, thrower = self.m, 0xB3EF60, self.UNITS + 0x6000
        self.f(self.me + 0x330, 0.0, 0.0, 1000.0)
        m.put(units + 0x18, self.UNITS + 0x5000); m.put(units + 0x38, 0x88)
        m.put(0xE5FC00, thrower); m.put(thrower, thrower + 0x100); m.put(thrower + 0x118, thrower + 0x200)
        m.put(thrower + 0x100 + 0x38, self.SIDE); m.put(thrower + 0x120, thrower + 0x400)      # no throw picked yet
        for yards, step, taken in ((25, 1.0, 0), (25, 2.0, 1), (12, 1.0, 1)):
            self.f(self.UNITS + 0x5030, 91.44 * step, 0.0, 1000.0)
            self.f(thrower + 0x230, 0.0, 0.0, 1000.0 - 91.44 * yards)
            m.put(0xBE4810, 0)
            self.settle(2.0)
            self.scores((0.9,) * 4)
            self.tick(2.0, call=True)
            self.assertEqual((yards, step, m.get(0xBE4810)), (yards, step, taken))

    def test_a_deep_ball_only_to_a_man_who_is_free(self):
        m, units, thrower = self.m, 0xB3EF60, self.UNITS + 0x6000
        m.put(units + 0x18, self.UNITS + 0x5000); m.put(units + 0x38, 0x88)
        m.put(0xE5FC00, thrower); m.put(thrower, thrower + 0x100); m.put(thrower + 0x118, thrower + 0x200)
        m.put(thrower + 0x100 + 0x38, self.SIDE); m.put(thrower + 0x120, thrower + 0x400)
        self.f(self.me + 0x330, 0.0, 0.0, 1000.0)
        # yards to the catch point, yards to the nearest opponent; the second point is the one an older play left behind
        for yards, near, fresh, taken in ((33, 4.5, True, 0), (33, 5.5, True, 1), (28, 4.5, True, 1), (33, 4.5, False, 1)):
            self.f(self.UNITS + 0x5030, 91.44 * near, 0.0, 1000.0)
            self.f(thrower + 0x230, 0.0, 0.0, -1000.0)
            m.put(0xBE4810, 0)
            self.settle(2.0)
            self.f(m.own['home_call'], 3.2 if fresh else 1.5, 0.0, -1000.0 + 91.44 * yards)
            self.scores((1.2,) * 4)
            self.tick(2.0, call=True)
            self.assertEqual((yards, near, fresh, m.get(0xBE4810)), (yards, near, fresh, taken))

    def test_a_pick_is_taken_back_only_while_the_passer_still_looks(self):
        """0x19BAE0, the throwing motion, reads the picked receiver again: taking him away there stopped the game."""
        m = self.m
        self.settle(2.0)
        for routine, kept in ((0x19BB60, 0), (0x19BAE0, self.mate)):
            self.scores((0.9, 0.9, 0.9, 0.9))
            m.put(self.pick, routine)
            m.put(self.pick + 0x40, self.mate)
            self.tick(2.0, call=True)
            self.assertEqual(m.get(self.pick + 0x40), kept, hex(routine))
        m.put(self.pick, 0x19BB60)
        m.put(self.pick + 0x40, self.me)
        self.tick(2.0, call=True)
        self.assertEqual(m.get(self.pick + 0x40), self.me, 'a pass to him stays')

    def test_a_blocking_myplayer_has_no_row_to_call_for(self):
        m = self.m
        m.put(self.ROWS + 0xA0 + 0x10, 0)
        self.tick(2.0, call=True)
        self.assertEqual(m.get(0xBE4810), 0)

    def test_the_rewritten_lookup_is_owned_and_a_changed_one_is_refused(self):
        image = XbeImage(self.payload)
        self.assertNotEqual(image.read(home.PLAN_VA, 48), home.PLAN_RETAIL)
        self.assertEqual(XbeImage(mode.apply(retail_bytes())[0]).read(home.PLAN_VA, 48), home.PLAN_RETAIL)
        broken = bytearray(self.payload)
        broken[image.offset(home.PLAN_VA, 48) + 47] ^= 1
        self.assertEqual(home.status(bytes(broken)), 'foreign')


if __name__ == '__main__':
    unittest.main()
