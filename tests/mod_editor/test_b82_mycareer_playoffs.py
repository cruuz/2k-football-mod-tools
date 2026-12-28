"""MyCareer in the playoffs: a club nobody knows yet is stored as number 0 in the league's table of games, and number 0 is the
49ers. A 49ers MyPlayer on a bye was told of a game he does not have, and knocked out one press of Play next game ran through
the rest of the playoffs. MyCareer now asks whether the club is known, as the game's own 0xC4F90 and 0xC4FB0 do.

Native (Unicorn, pinned USA XBE, retail ROST): the bracket is the game's own (0x2A7E50 seeds it, 0x247690 fills the next round).
Supplied: the results, and a league week that writes them (0x247D40 itself simulates every game) and the turn
to the off-season (0x2480B0), which is only counted. No match, disc or display."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_my_career_mode as mode
from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

GRID, KNOWN, SCORES = 0xE57C40, 0xE57954, 0xE587F0
WEEK, STAGE, ROWS = 0xE576B4, 0xE576A4, 0xE576B0
TEAM_SELECT, NOTICE = 0x51B908, 'No game pending. Advancing.'
NINERS, SHIP, NEVER = 0, 11, 9


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE, ROST and Unicorn required')
class Playoffs(unittest.TestCase):
    FIRST, SEASON = 17, False           # row of the first round, and whether the season of 18 weeks and 14 playoff teams is installed

    @classmethod
    def setUpClass(cls):
        from tests.mod_editor.test_nfl2k5_my_career_frontend import retail_roster
        from tests.nfl2k5_my_career_played_fixture import Machine
        payload = retail_bytes()
        if cls.SEASON:
            from mod_editor.core import nfl2k5_season_length as season
            payload = season.apply(payload)[0]
        cls.Machine, cls.payload, cls.roster, cls.saves = Machine, mode.apply(payload)[0], retail_roster(), {}

    def save(self, club):
        if club not in self.saves:
            with self.Machine(self.payload) as m:
                m.create(self.roster, club=club, position=3, preseason=False)
                self.saves[club] = m.native_save(budget=500000000)
        return self.saves[club]

    @staticmethod
    def game(m, i):
        """state, home, visitor, home known, visitor known"""
        return bytes(m.uc.mem_read(GRID + 8 * i, 3)) + bytes(m.uc.mem_read(KNOWN + 2 * i, 2))

    @staticmethod
    def result(m, i, home_wins):
        m.uc.mem_write(GRID + 8 * i, b'\3')
        m.uc.mem_write(SCORES + 10 * i, bytes((7, 0, 0, 0, 0) + (0,) * 5 if home_wins else (0,) * 5 + (7, 0, 0, 0, 0)))

    def his(self, m, club, rows=range(22)):
        """The first open game of a known club in the table, read here byte by byte; 374 = none."""
        for row in rows:
            for i in range(17 * row, 17 * row + 17):
                g = self.game(m, i)
                if g[0] < 2 and ((g[1] == club and g[3]) or (g[2] == club and g[4])):
                    return i
        return 374

    def snap(self, m):
        return [(a, bytes(m.uc.mem_read(a, b - a + 1))) for a, b, _ in m.uc.mem_regions()], m.uc.context_save(), m.heap_next

    def play(self, m, club, tag):
        """PLAY NEXT GAME from here, checked, then everything as it was."""
        regions, context, heap = self.snap(m)
        week, slot, before = m.get(WEEK), self.his(m, club), len(m.events)
        self.weeks = []
        with self.subTest(club=club, at=tag):
            self.assertEqual(m.call('mode_next_fixture'), slot)
            m.select(0, budget=20000000)
            notices = [e[1] for e in m.events[before:] if isinstance(e, tuple)]
            if slot == 374:             # no game: he is told so, one week passes and he is back on his page
                self.assertEqual((notices, self.weeks, m.top()), ([NOTICE], [week], m.labels['apartment']))
            else:                       # his game, after the weeks before it
                self.assertEqual((notices, self.weeks, m.top()), ([], list(range(week, slot // 17)), TEAM_SELECT))
        for at, data in regions:
            m.uc.mem_write(at, data)
        m.uc.context_restore(context)
        m.heap_next = heap
        return slot

    def playoffs(self, club, rank, out):
        """rank: his club's place among all clubs in the season; out: the round he loses (4: none). Returns the rounds he played."""
        played = []
        with self.Machine(self.payload) as m:
            m.cold(self.roster, self.save(club))
            order = [c for c in (*range(1, 32), 0) if c != club]      # the 49ers last: unbeaten too, they could take his bye
            order.insert(rank, club)
            for i in range(17 * self.FIRST):
                g = self.game(m, i)
                if g[0] != 7:
                    self.assertEqual(g[3:], b'\1\1')      # every game of the season has both flags: asking changes nothing there
                    self.result(m, i, order.index(g[1]) < order.index(g[2]))
            m.put(WEEK, self.FIRST)
            m.call(0x2A7E50, ecx=0, budget=2000000000)
            for va, value in ((STAGE, 9), (ROWS, 22), (WEEK, self.FIRST), (0xE576BC, 0)):
                m.put(va, value)

            def week():
                row = m.get(WEEK)
                self.weeks.append(row)
                for i in range(17 * row, 17 * row + 17):
                    if self.game(m, i)[0] < 2:
                        self.result(m, i, True)
                m.put(WEEK, row + 1)
                if row < self.FIRST + 4:
                    m.uc.reg_write(m.x.UC_X86_REG_EIP, 0x247690)      # as after every playoff game
                else:
                    m.ret()
            m.replace_stub(0x247D40, week)

            def stage():                # the season is over: the real one simulates the off-season's first steps
                self.weeks.append(m.get(WEEK))
                m.ret()
            m.replace_stub(0x2480B0, stage)
            for turn in range(4):
                row = self.FIRST + turn
                self.play(m, club, f'round {turn}')
                mine = self.his(m, club, [row])
                if mine != 374:
                    played.append(turn)
                    self.result(m, mine, (self.game(m, mine)[1] == club) == (turn != out))
                    m.call(0x247690)
                    self.play(m, club, f'round {turn}, his game played, the others open')
                for i in range(17 * row, 17 * row + 17):
                    if self.game(m, i)[0] < 2:
                        self.result(m, i, True)
                        m.call(0x247690)
                m.put(WEEK, row + 1)
            self.play(m, club, 'after the final')
        return played

    def test_49ers_with_a_bye_win_the_super_bowl(self):
        self.assertEqual(self.playoffs(NINERS, 0, 4), [1, 2, 3])

    def test_49ers_with_a_bye_out_in_the_second_round(self):
        self.assertEqual(self.playoffs(NINERS, 0, 1), [1])

    def test_49ers_out_in_the_first_round(self):
        self.assertEqual(self.playoffs(NINERS, 9, 0), [0])

    def test_49ers_out_in_the_conference_final(self):
        self.assertEqual(self.playoffs(NINERS, 9, 2), [0, 1, 2])

    def test_49ers_lose_the_super_bowl(self):
        self.assertEqual(self.playoffs(NINERS, 9, 3), [0, 1, 2, 3])

    def test_49ers_miss_the_playoffs(self):
        self.assertEqual(self.playoffs(NINERS, 31, NEVER), [])

    def test_another_club(self):
        self.assertEqual(self.playoffs(SHIP, 0, 4), [1, 2, 3])


class Playoffs14(Playoffs):
    FIRST, SEASON = 18, True


if __name__ == '__main__':
    unittest.main()
