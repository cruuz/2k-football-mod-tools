"""mcs: the Career Home Schedule screen (Noah 2026-10-18: "it would be nice if we had a schedule we could look at").

Static: the Schedule row and descriptor, the week rows for both season lengths, every label address independent of
the season length (MyCareer's Apartment words included), the section geometry and MyCareer's spare.
Native (Unicorn, pinned USA XBE, retail ROST/FONT/LAYT/MRKS): Schedule opens from Career Home with the cursor on
this week, the cards follow the native list's scrolling, results and scores come from the league grid (a natively
simulated week and exact written results), bye / no game / TBD rows, A stays, B returns, Play next game still
reaches Team Select. No game boot, display, xemu or controller.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_my_career_home as home
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

TEAM_SELECT = 0x51B908
DOWN, UP, A, B = 0x02000000, 0x01000000, 0x100, 0x200
GRID, SCORES, KNOWN = 0xE57C40, 0xE587F0, 0xE57954   # KNOWN: two bytes a game, is the home club / the visitor known
PLAYOFFS = ['Wild Card', 'Divisional', 'Conference', 'Super Bowl']
CARDS = (290, 72, 620, 358)   # x0, y0, x1, y1 of the cards and scroll bar (HUD text space)


def weeks(n):
    return [f'Week {i}' for i in range(1, n + 1)] + PLAYOFFS


@unittest.skipUnless(XBE.is_file(), 'pinned USA XBE required')
class ScheduleStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_season_length as season
        cls.career17 = mode.apply(retail_bytes())[0]
        cls.p17 = home.apply(cls.career17)[0]
        cls.p18 = home.apply(mode.apply(season.apply(retail_bytes())[0])[0])[0]

    def test_rows_follow_the_season_length(self):
        for payload, n in ((self.p17, 17), (self.p18, 18)):
            with self.subTest(weeks=n):
                self.assertEqual(home.season_weeks(payload), n)
                self.assertEqual(home.status(payload), 'applied')
                receipt = home.check_static(payload)
                self.assertEqual(receipt['rows']['home_schedule'], weeks(n))
                self.assertEqual(receipt['descriptors']['home_schedule'], 'Season Schedule')
                self.assertEqual(receipt['rows']['apartment'][:2], ['Play next game', 'Schedule'])
                self.assertEqual(len(receipt['rows']['apartment']), home.MAX_VISIBLE_ROWS)
                self.assertGreaterEqual(receipt['mycareer_spare_bytes'], 0)
                # the same reserve as in test_nfl2k5_my_career_home, 32 for this release; 17 weeks leave 54, 18 weeks 38
                self.assertGreater(receipt['spare_bytes'], 32)      # the reason: test_nfl2k5_my_career_home
                self.assertEqual(home.apply(payload)[0], payload)

    def test_every_label_address_is_independent_of_the_season_length(self):
        """The week-dependent bytes (row contents and week labels) are the last ones in the section, so the three
        Apartment words MyCareer's template names, and every other label, are the same for 17 and 18 weeks (and for
        MyCareer's own recognizer, which builds the label map without the season length)."""
        career = home.career_labels(self.p17)
        a = home.code_for({**career, 'season_weeks': 17})
        b = home.code_for({**career, 'season_weeks': 18})
        c = home.code_for({k: v for k, v in career.items() if k != 'season_weeks'})
        shared = lambda labels: {k: v for k, v in labels.items() if not k.startswith('home_week_') and k != 'content_end'}
        self.assertEqual(shared(a[1]), shared(b[1]))
        self.assertEqual(shared(a[1]), shared(c[1]))
        self.assertEqual(home.apartment_fields(a[1]), home.apartment_fields(b[1]))
        rows = a[1]['home_schedule_rows'] - home.CONTENT_VA
        self.assertEqual(a[0][:rows], b[0][:rows])
        with self.assertRaises(ValueError):
            home.code_for({**career, 'season_weeks': 19})

    def test_section_geometry_and_mycareer_code(self):
        p = self.p18
        section = XbeImage(p).section(home.VA)
        self.assertEqual((section.start, section.raw, section.raw_size, section.flags, home.SIZE),
                         (home.VA, home.RAW, home.SIZE, home.FLAGS, 0xD000))
        # Still inside the extra section slot's zero file gap and its unmapped VA hole (the music slot's 64 KB).
        self.assertLessEqual(home.RAW + home.SIZE, space.CODE2_RAW)
        self.assertLessEqual(home.VA + home.SIZE, space.DATA_VA + space.PAGE + 0x10000)
        self.assertFalse(any(p[home.RAW + home.SIZE:space.CODE2_RAW]))
        # MyCareer's code is the owner's own build with Career Home's three Apartment words, nothing else.
        code, data = mode.legacy.allocations(p)
        fields = home.apartment_fields(home.code_for(home.career_labels(p))[1])
        self.assertEqual(XbeImage(p).read(code['va'], mode.legacy.CODE_SIZE),
                         mode.code_for(code['va'], data['va'], home=fields)[0])

    def test_schedule_costs_mycareer_no_byte(self):
        """MyCareer's compressed RW template carries the Apartment's three Career Home addresses; with the layout pad
        they cost 6 bytes of the 20,463-byte code budget (ui1 measured 13 spare without Career Home, 7 with it).
        b778 mc6 spends 4 of them on the identity fix (primary +2, inline_stage/inline_decode +2 after alignment).
        The spare bytes follow the generated MyCareer runtime: the beta-78 ship left them at 32 / 26 (the pin of
        9 / 3 was stale), and b779 ag1 (the 0xCA000 capacity arena and the 128-byte block reader, commits ddf823673 and
        e957bda25) shrank the runtime by 12 bytes: 20 / 14 on this retail-length image. b780 b8-mycareer adds the draft need
        gate (club_needs, the starter table and a longer draft tick) and moves the 25 Upgrades attribute names from the code
        into the M3 ASCII pool, which leaves 71 / 65; b780 j23-footer's footer hooks in the save/load paths cost 30 more
        (41 / 35); b780 n1 (the defensive camera read, 36 bytes, less five byte-identical runtime.S rewrites worth 30) 7 more
        after alignment (34 / 28); and b780 n2 adds the kick check to the Supersim hand-back and the 3-second play-clock limit
        on the snap hold (32 bytes) and moves the ticker's "Waiting for the next play" into the M3 ASCII pool (26 bytes
        back): 35 / 29 on the merged beta-80 runtime (b780-int, b8 + j23 + n1 + n2; the M3 scratch buffer moved to +3248).
        b780 mc1 spends 28 more: Play next game opens Choose team / Sign over Career Home for a MyPlayer without a club,
        a loaded free-agent career opens Career Home, only a rookie in his own draft resumes the draft screen (never
        reading through a lost career's empty identity), an injured MyPlayer is not made the starter, and the career
        club has CPU depth management on (7 / 1). The beta-81 menu layout left 35 / 26 before the revised D11
        Settings footer. With that text it leaves 23 / 14 on both schedule lengths. The extra week lives in
        Career Home's own section."""
        for n, payload in ((17, self.p17), (18, self.p18)):
            with self.subTest(weeks=n):
                code, data = mode.legacy.allocations(payload)
                _, labels = mode.code_for(code['va'], data['va'])
                alone = code['va'] + mode.TAG_OFFSET - labels['content_end']
                receipt = home.check_static(payload)
                with_home = receipt['mycareer_spare_bytes']
                # merge round 3: stream-ui-text's I27 MyCareer runtime (346522a08; its lane head 7d6e9075b gives the
                # same) is 124 bytes smaller, so 147 / 136 were left on both schedule lengths (was 23 / 14). The beta 81
                # MyCareer fixes (the draft stops at his pick, number 00, simulated tries, menu labels) spend 126 of them
                # The next game asks whether a playoff club is known yet, which gives 24 bytes back (was 21 / 10).
                # MyPlayer's line in a game is handed to Career Home's strip (home_line): 28 bytes (was 45 / 36).
                # resolve_team asks the injured reserve for a MyPlayer it finds nowhere, and says 3 or 5 shorter: 4 back.
                # The Supersim's quarter end that counts once needs 4 (was 21 / 12).
                # The Supersim's sentence goes to Career Home's bar together with its header: 2 (was 17 / 8).
                # His own A leaves a scene on the bench with Supersim Off: the code is 16 bytes shorter (7916856a1; was 15 / 6).
                # Sim to Next Appearance keeps the first man first, and a new player's first place is a real one: 6 (815cdb1c1).
                # After Supersim MyPlayer kicks himself: 2 back beside Career Home (e47d784c9).
                # A drafted career plays its first preseason: mode_draft sets the league's choice for it, 14 (def1aa5fd; was 25 / 16).
                self.assertEqual((alone, with_home), (11, 2))
                # The three Career Home addresses in the compressed menu: 9 bytes before stream-ui-text's I27 menu rework,
                # 11 after (its lane head gives the same); still the same for 17 and 18 weeks, which is what this test pins.
                # 9 again with the smaller next-game search: the addresses compress differently.
                # 11 again after that change, for the same reason. 9 since MyPlayer kicks himself after Supersim (e47d784c9), likewise.
                self.assertEqual(alone - with_home, 9)
                self.assertLessEqual(home.HEADER + receipt['content_bytes'], home.SIZE)

    def test_runtime_reads_the_same_season_byte(self):
        """The runtime counts rows from the stage table's Season row byte +4, the byte the builder read."""
        from mod_editor.core import nfl2k5_season_length as season
        self.assertEqual(home.SEASON_WEEKS_VA, season.SEASON_WEEKS_VA)
        source = (ROOT / 'tools/mycareer_home/home.c').read_text()
        self.assertIn('#define WEEKS (*(const u8 *)0x5151C4)', source)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST, FONT and Unicorn required')
class ScheduleNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_my_career_navigation_fixture import resources
        from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
        from nfl2k5_scorebug_projection import read_fonts
        cls.payload = home.apply(mode.apply(retail_bytes())[0])[0]
        cls.labels = home.code_for(home.career_labels(cls.payload))[1]
        cls.roster, cls.evidence = retail_roster(), resources()
        try:
            cls.fonts = read_fonts(XBE.parent / 'vc_53450030/0')
        except (OSError, ValueError) as exc:
            raise unittest.SkipTest(f'pinned retail FONT evidence unavailable: {exc}') from exc

    def machine(self, club=15):
        from tests.nfl2k5_my_career_home_fixture import Machine
        m = Machine(self.payload)
        m.create(self.roster, club=club, position=0, preseason=False)
        m.capture(self.fonts, self.evidence)
        m.put(m.manager + 8 * m.depth() + 4, 0)
        return m

    @staticmethod
    def cursor(m):
        return m.get(m.manager + 8 * m.depth() + 4)

    @staticmethod
    def own(m, row):
        """(slot, cell bytes) of the career club's game in a grid row, else None."""
        team = m.get(m.state + 56)
        for slot in range(17):
            cell = bytes(m.uc.mem_read(GRID + 8 * (17 * row + slot), 8))
            if cell[0] == 7:
                return None
            if team in cell[1:3]:
                return slot, cell
        return None

    def result(self, m, row, own_score, other_score):
        """Write a played result for the club's game in this row (state 3, five quarter bytes per side)."""
        slot, cell = self.own(m, row)
        team = m.get(m.state + 56)
        home_score, away_score = (own_score, other_score) if cell[1] == team else (other_score, own_score)
        m.uc.mem_write(GRID + 8 * (17 * row + slot), b'\x03')
        m.uc.mem_write(SCORES + 10 * (17 * row + slot), bytes((home_score, 0, 0, 0, 0, away_score, 0, 0, 0, 0)))

    def open_schedule(self, m):
        m.select(1)
        self.assertEqual(m.top(), self.labels['home_schedule'])
        # The game draws every frame: the native list learns its window size (0xC8E1D0) in the first draw and the
        # next update keeps the cursor in view (0xC8E1CC). The fixture draws only when asked.
        m.frame(0)
        m.event(7, budget=20000000)
        m.frame(0)

    def cards(self, shot):
        return [t['text'] for t in shot['texts']]

    def inside(self, shot):
        x0, y0, x1, y1 = CARDS
        for q in shot['quads']:
            for x, y, *_ in q['verts']:
                self.assertTrue(x0 <= x <= x1 and y0 <= y <= y1, (x, y))
        for g in shot['glyphs']:
            for x, y, *_ in g['verts']:
                self.assertTrue((x0 <= x <= x1 and y0 - 4 <= y <= y1) or 380 <= y <= 440, (x, y))

    def test_preseason_list_cursor_scroll_a_b_and_play_next_game(self):
        m = self.machine()
        with m:
            shot = m.screen()
            self.assertEqual(shot['rows'][:2], ['Play next game', 'Schedule'])
            nick = lambda i: m.string(m.get(m.get(0xE5786C + 4 * i) + 0x104))
            team = m.get(m.state + 56)
            self.open_schedule(m)
            self.assertEqual(self.cursor(m), m.call('mode_next_fixture') // 17)
            shot = m.screen()
            self.assertEqual(shot['rows'], weeks(17)[:7])
            self.assertEqual(shot['selected'], ['Week 1'])
            texts = self.cards(shot)
            # Week 1: the club's game from the grid, with "@" away / "vs" home, date and kickoff, THIS WEEK tag.
            slot, cell = self.own(m, 0)
            other = cell[2] if cell[1] == team else cell[1]
            self.assertEqual(texts[0], ('vs ' if cell[1] == team else '@ ') + nick(other))
            self.assertEqual(texts[1], 'THIS WEEK')
            self.assertEqual(texts[2], f'{cell[3]}/{cell[4]}/{2000 + cell[5]} at {cell[6]}:{cell[7]:02d}')
            # Every visible week has a card; the bye week says so; footer: club and 0-0, the way back.
            for row in range(7):
                if self.own(m, row) is None:
                    self.assertIn('BYE WEEK', texts)
            self.assertEqual(texts[-2:], ['New York Giants  0-0', 'B: back to MyCareer Hub'])
            self.inside(shot)
            # The first card (this week) is the club gradient from the retail colour accessors.
            club = m.get(m.state + 2588)
            primary = m.call(0x68D70, ecx=club) & 0xFFFFFF
            self.assertEqual(shot['quads'][0]['verts'][0][4] & 0xFFFFFF, primary)
            # Scroll: the cursor moves through the native list and the cards follow its first visible row.
            for _ in range(20):
                m.frame(DOWN)
            self.assertEqual((self.cursor(m), m.get(0xC8E1CC)), (20, 14))
            shot = m.screen()
            self.assertEqual(shot['rows'], weeks(17)[14:])
            self.assertEqual(shot['selected'], ['Super Bowl'])
            self.assertEqual(self.cards(shot)[-6:-2], ['TBD'] * 4)   # playoff rounds not set yet
            self.inside(shot)
            bar = [q for q in shot['quads'] if q['verts'][0][0] == 613]
            self.assertEqual(len(bar), 2)                              # track and thumb
            self.assertEqual(max(v[1] for v in bar[1]['verts']), 358)  # thumb at the bottom
            for _ in range(20):
                m.frame(UP)
            self.assertEqual((self.cursor(m), m.get(0xC8E1CC)), (0, 0))
            # A does nothing; B returns to Career Home; Play next game still launches Team Select.
            m.frame(A)
            self.assertEqual((m.top(), self.cursor(m)), (self.labels['home_schedule'], 0))
            m.frame(B)
            self.assertEqual(m.top(), m.labels['apartment'])
            self.assertEqual(m.screen()['rows'][1], 'Schedule')
            m.select(0)
            self.assertEqual(m.top(), TEAM_SELECT)

    def test_results_scores_record_and_this_week(self):
        m = self.machine()
        with m:
            # Giants (retail 2004 grid): weeks 1-5 played, week 6 bye, week 7 is next.
            for row, (own, other) in enumerate(((27, 20), (17, 24), (21, 21), (30, 10), (3, 13))):
                self.result(m, row, own, other)
            self.assertIsNone(self.own(m, 5))
            m.put(0xE576B4, 6)
            self.assertEqual(m.call('mode_next_fixture') // 17, 6)
            self.open_schedule(m)
            self.assertEqual((self.cursor(m), m.get(0xC8E1CC)), (6, 0))
            shot = m.screen()
            self.assertEqual(shot['selected'], ['Week 7'])
            texts = self.cards(shot)
            results = [t for t in texts if t[:2] in ('W ', 'L ', 'T ')]
            self.assertEqual(results, ['W 27-20', 'L 17-24', 'T 21-21', 'W 30-10', 'L 3-13'])
            colours = {t['text']: t['tint'] for t in shot['texts']}
            self.assertEqual((colours['W 27-20'], colours['L 17-24'], colours['T 21-21']),
                             (0xFF30C050, 0xFFE03838, 0xFFC8C8C8))
            self.assertEqual(texts.count('BYE WEEK'), 1)
            self.assertEqual(texts.count('THIS WEEK'), 1)
            self.assertEqual(texts[-2], 'New York Giants  2-2-1')
            # Result accents: green, red, grey bars beside the played weeks.
            accents = [q['verts'][0][4] for q in shot['quads'] if q['verts'][1][0] - q['verts'][0][0] == 3]
            self.assertEqual(accents[:5], [0xFF30C050, 0xFFE03838, 0xFFC8C8C8, 0xFF30C050, 0xFFE03838])
            self.inside(shot)

    def test_playoff_rows_no_game_and_scheduled(self):
        m = self.machine()
        with m:
            team = m.get(m.state + 56)
            others = [t for t in range(32) if t != team]
            # Wild Card (row 17 at 17 weeks) has a game without the club; the Divisional round has the club at home.
            for row, cell in ((17, bytes((0, others[0], others[1], 1, 15, 5, 1, 0))),
                              (18, bytes((0, team, others[2], 1, 22, 0, 4, 30)))):
                self.assertEqual(m.uc.mem_read(GRID + 8 * 17 * row, 1), b'\x07')
                m.uc.mem_write(GRID + 8 * 17 * row, cell)
                m.uc.mem_write(KNOWN + 2 * 17 * row, b'\1\1')
            self.open_schedule(m)
            for _ in range(20):
                m.frame(DOWN)
            texts = self.cards(m.screen())
            nick = m.string(m.get(m.get(0xE5786C + 4 * others[2]) + 0x104))
            self.assertIn('NO GAME', texts)
            self.assertIn(f'vs {nick}', texts)
            # A postseason record has no year byte: it takes the year of the club's last dated game (1/2/2005).
            self.assertIn('1/22/2005 at 4:30', texts)
            self.assertEqual(texts.count('TBD'), 2)
            # Before the Wild Card is over nobody knows the visitor; the grid then says number 0, the 49ers.
            m.uc.mem_write(GRID + 8 * 17 * 18 + 2, b'\0')
            m.uc.mem_write(KNOWN + 2 * 17 * 18, b'\1\0')
            m.frame()
            texts = self.cards(m.screen())
            self.assertIn('vs TBD', texts)
            self.assertNotIn('vs 49ers', texts)

    def test_a_natively_simulated_week_shows_real_results(self):
        """One real league week (0x247D40, the game's own advance). Declared boundary: while it runs, MyCareer's fixture
        guard (career_fixture, which makes its C7A20 hook refuse to whole-game simulate a MyPlayer-team fixture) says
        "not a career fixture", so the native sim plays the club's game too; in game the user plays it. The card
        shows the native cell scores (C5110 home, C5150 away) from the club's side."""
        m = self.machine()
        with m:
            team = m.get(m.state + 56)
            m.live_league_prng()
            m.replace_stub(0x177990, lambda: m.ret(pop=4))  # league-advance progress renderer only
            m.replace_stub(m.labels['career_fixture'], lambda: m.ret(0))
            scores = self.advance_week(m)
            m.replace_stub(m.labels['career_fixture'], None)
            slot, cell = self.own(m, 0)
            self.assertEqual(cell[0], 3)
            home_score, away_score = scores[slot]
            own, other = (home_score, away_score) if cell[1] == team else (away_score, home_score)
            mark = 'W' if own > other else 'L' if own < other else 'T'
            self.open_schedule(m)
            self.assertEqual(self.cursor(m), m.call('mode_next_fixture') // 17)
            for _ in range(self.cursor(m)):   # the native list wraps, so exactly back to Week 1
                m.frame(UP)
            self.assertEqual((self.cursor(m), m.get(0xC8E1CC)), (0, 0))
            texts = self.cards(m.screen())
            self.assertIn(f'{mark} {own}-{other}', texts)
            record = {'W': '1-0', 'L': '0-1', 'T': '0-0-1'}[mark]
            self.assertEqual(texts[-2], f'New York Giants  {record}')

    def advance_week(self, m, phase_budget=500_000_000):
        """Resume the native week across each game and history write, preserving the original call stack."""
        simulate, commit = 0xC7A20, 0x1356D0
        grid = bytearray(m.uc.mem_read(GRID, 8 * 17))
        scores = bytearray(m.uc.mem_read(SCORES, 10 * 17))
        self.assertEqual(list(grid[::8]), [0] * 16 + [7])
        self.assertEqual((m.get(0xE6000C), m.get(0xE60010)), (15, 15))
        self.assertEqual(m.get(0xE576B4), 0)
        m.call(0x247D40, ecx=m.manager, stop=simulate, budget=500_000_000)
        for slot in range(16):
            self.assertEqual((m.reg('ECX'), m.reg('EDX')), (0, slot))
            for target in (commit, simulate if slot < 15 else m.STOP):
                # The same address is reached for every game. Stop on its native callback even when
                # Unicorn already translated that block under an earlier emulation endpoint.
                hook = None
                if target != m.STOP:
                    hook = m.uc.hook_add(m.u.UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(), begin=target, end=target)
                try:
                    m.uc.emu_start(m.reg('EIP'), m.STOP, count=phase_budget)
                finally:
                    if hook is not None:
                        m.uc.hook_del(hook)
                pc = m.reg('EIP')
                self.assertEqual(pc, target, f'week 1 slot {slot} stopped at {pc:#x} before {target:#x}')
                if target == commit:
                    self.assertEqual((m.get(0xE576B4), m.get(0xE576BC)), (0, slot))
            grid[slot * 8] = 3
            self.assertEqual(m.uc.mem_read(GRID, len(grid)), grid)
            start = slot * 10
            scores[start:start + 10] = m.uc.mem_read(SCORES + start, 10)
            self.assertEqual(m.uc.mem_read(SCORES, len(scores)), scores)
        self.assertEqual((m.get(0xE576B4), m.reg('ESP')), (1, m.STACK + 4))
        totals = []
        for slot in range(16):
            periods = scores[slot * 10:(slot + 1) * 10]
            game = m.call(0xC5110, ecx=0, edx=slot), m.call(0xC5150, ecx=0, edx=slot)
            self.assertEqual(game, (sum(periods[:5]), sum(periods[5:])), f'week 1 slot {slot}')
            totals.append(game)
        return totals

    def test_week_advance_rejects_a_game_that_never_commits(self):
        with self.machine() as m:
            m.live_league_prng()
            m.replace_stub(0x177990, lambda: m.ret(pop=4))
            m.replace_stub(m.labels['career_fixture'], lambda: m.ret(0))
            m.uc.mem_write(0xC7A20, b'\xeb\xfe')  # the test machine spins at the first game
            with self.assertRaisesRegex(AssertionError, 'slot 0 stopped at 0xc7a20'):
                self.advance_week(m, phase_budget=1000)
            self.assertEqual(m.get(0xE576B4), 0)
            self.assertEqual(list(m.uc.mem_read(GRID, 8 * 17)[::8]), [0] * 16 + [7])

    def test_preseason_stage_cards_say_preseason(self):
        """With the franchise Preseason setting on, the grid holds the preseason games (stage 7) in its first rows; the
        cards say so and the rows the preseason does not use are TBD."""
        from tests.nfl2k5_my_career_home_fixture import Machine
        m = Machine(self.payload)
        m.create(self.roster, club=15, position=0, preseason=True)
        m.capture(self.fonts, self.evidence)
        m.put(m.manager + 8 * m.depth() + 4, 0)
        with m:
            self.assertEqual(m.get(0xE576A4), 7)
            self.open_schedule(m)
            texts = self.cards(m.screen())
            games = sum(self.own(m, row) is not None for row in range(7))
            self.assertGreater(games, 0)
            self.assertEqual(texts.count('PRESEASON'), games)
            self.assertIn('TBD', texts)

    def test_missing_font_skips_without_faulting(self):
        m = self.machine()
        with m:
            self.open_schedule(m)
            m.put(0xA90ECC, 0)  # font slot 0 (the quads' material and the card font) absent
            shot = m.screen()
            self.assertEqual(shot['quads'], [])
            self.assertEqual(m.top(), self.labels['home_schedule'])
            m.frame(B)
            self.assertEqual(m.top(), m.labels['apartment'])


if __name__ == '__main__':
    unittest.main()
