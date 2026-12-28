"""MyNFL's off-season list: the installed drawing over the game's own list, its own statuses and a real save (tools/mynfl_pages/offseason.c)."""
from pathlib import Path
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/mynfl_pages"), str(ROOT / "tools/menu_look"), str(ROOT / "tools"), str(ROOT)]
TASKS = ["RETIREMENT PERIOD", "RE-SIGNING PERIOD", "FREE AGENCY", "NFL COMBINE", "NFL DRAFT", "UNDRAFTED FREE AGENTS"]
DOORS = ["RETIREMENTS", "RE-SIGNINGS", "FREE AGENCY", "COMBINE", "DRAFT", "UNDRAFTED FREE AGENTS"]


@needs_elf32
class OffSeasonPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import view_offseason as v
            cls.v, cls.m = v, v.OffSeason()
        except (ImportError, FileNotFoundError) as exc:
            raise unittest.SkipTest(f"the disc, the save or the emulator library is not on this machine: {exc}")

    def setUp(self):
        self.m.put(self.v.SIMULATING, 0)
        self.m.put(0xC177EC, 2)
        self.m.boxes()

    def status(self, step):
        return self.m.text_at(self.m.call(0x24C120, ecx=step)).upper()

    def test_every_task_with_the_games_own_status_and_setting_at_every_step_and_row(self):
        m = self.m
        m.put(0xE3C274, 7)
        m.put(0xE3F060, 2)
        for phase in range(1, 7):
            for row in range(6):
                m.boxes(mine=(1, 3, 5), office=(2, 6))
                m.put(0xE3C0A8, row)
                with self.subTest(phase=phase, row=row):
                    self.assertEqual(m.step(phase, row, frames=1), 1)
                    words, at = m.words(), 0
                    for step, task in enumerate(TASKS, 1):
                        at = words.index(task, at)
                        mode = m.call(0x24C080, ecx=step)
                        want = {0: ["SIM"], 1: ["YOU"], 2: ["FRONT OFFICE"], 3: []}[mode]
                        near = words[at - 1:at + 2 + len(want)]
                        self.assertIn(self.status(step), near)
                        self.assertEqual([w for w in words[at - 1:at + 1] if w in ("SIM", "YOU", "FRONT OFFICE")], want)
                        at += 1
                    self.assertEqual(words[words.index(TASKS[row], at) - 1], "DONE" if row + 1 < phase else "NOW" if row + 1 == phase else "COMING UP")

    def test_buttons_say_what_they_do(self):
        m = self.m
        for phase, row, mine, office, a, start in (
                (1, 0, (1,), (), "SET TO SIM", "GO TO RETIREMENTS"), (1, 0, (), (), "DO IT YOURSELF", "SIM RETIREMENTS"),
                (2, 4, (5,), (), "SET TO SIM", "GO TO DRAFT"), (2, 4, (), (), "DO IT YOURSELF", "SIM DRAFT"),
                (2, 1, (), (2,), None, None), (2, 0, (1,), (), None, "RETIREMENTS"), (3, 0, (), (), None, None),
                (5, 0, (1,), (), None, None), (2, 5, (), (6,), None, "SIM UNDRAFTED FREE AGENTS"), (6, 1, (2,), (), None, None)):
            with self.subTest(phase=phase, row=row, mine=mine, office=office):
                m.boxes(mine, office)
                m.step(phase, row, frames=1)
                words = m.words()
                for button, want in (("|M_PRIMARY|", a), ("|M_ADVANCE|", start), ("|M_BACK|", "BACK")):
                    self.assertEqual(words[words.index(button) + 1] if button in words else None, want)
                self.assertIn("MYNFL OPTIONS", words)
                self.assertIn("SPORTSCENTER", words)
        m.put(m.live + 0x5AC + 4 * 11, 0)                                        # the game takes the line away when there is no show
        self.addCleanup(m.put, m.live + 0x5AC + 4 * 11, 0xE8ADD8)
        m.step(6, 5, frames=1)
        self.assertNotIn("SPORTSCENTER", m.words())

    def test_a_turns_the_box_over_and_the_page_follows(self):
        m = self.m
        for step in range(1, 7):
            for want in ("YOU", "SIM"):
                m.call(0xC6990, ecx=step)                                        # what A calls through the game's list (0x53780C)
                m.step(1, step - 1, frames=1)
                words = m.words()
                self.assertIn(want, words[words.index(TASKS[step - 1]) - 1:words.index(TASKS[step - 1]) + 1])

    def test_money_and_players_are_the_teams(self):
        m = self.m
        to = m.alloc(64)
        before = m.get(m.club + 0x124)
        self.addCleanup(m.put, m.club + 0x124, before)
        for payroll in (before, 90_000):                                         # with room, and over the cap
            m.put(m.club + 0x124, payroll)
            room = m.call(0x13ECA0, ecx=m.club, edx=1, args=(0,)) - payroll
            m.step(3, 2, frames=1)
            words = m.words()
            m.call(0x31E580, ecx=abs(room), edx=to)
            self.assertEqual(words[words.index("CAP ROOM") + 1], ("-$" if room < 0 else "$") + m.text_at(to).upper())
            m.call(0x31E580, ecx=payroll, edx=to)
            self.assertEqual(words[words.index("PAYROLL") + 1], "$" + m.text_at(to).upper())
            self.assertEqual(words[words.index("PLAYERS") + 1], str(m.uc.mem_read(m.club + 0x11C, 1)[0]))

    def test_the_year_is_the_games_and_a_tie_stands_only_when_there_is_one(self):
        """The game counts the season on when it is over (0x247B40): after 2026 the running game's own list said 2027 DRAFT."""
        m = self.m
        for phase, task in enumerate(TASKS, 1):
            m.step(phase, frames=1)
            self.assertIn(f"{m.text_at(m.call(0x247AC0))} {task}", m.words())
            self.assertIn(f"{2026 + m.get(0xE576B8)} {task}", m.words())
        wins, losses, ties = (m.call(va, ecx=m.club) for va in (0xC7720, 0xC7750, 0xC7780))
        self.assertEqual(ties, 0)
        self.assertIn(f"49ERS  {wins}-{losses}", m.words())
        me = [m.team(t) for t in range(32)].index(m.club)
        for i in range(18 * 17):                                                 # the lost game becomes a tie in the game's own table
            state, home, away = m.uc.mem_read(0xE57C40 + 8 * i, 3)
            if state == 3 and me in (home, away):
                at, keep = 0xE587F0 + 10 * i, bytes(m.uc.mem_read(0xE587F0 + 10 * i, 10))
                self.addCleanup(m.uc.mem_write, at, keep)
                m.uc.mem_write(at + 5, keep[:5])
        wins, losses, ties = (m.call(va, ecx=m.club) for va in (0xC7720, 0xC7750, 0xC7780))
        self.assertGreater(ties, 0)
        m.step(6, frames=1)
        self.assertIn(f"49ERS  {wins}-{losses}-{ties}", m.words())

    def test_draft_needs_go_by_the_team_and_not_by_the_first_overall_pick(self):
        """Asked for round 1, pick 1, the game puts a quarterback first for every team; the page asks for the list that looks at the
        roster, and never names a position of one starter whose best man there is 88 or better."""
        m = self.m
        short = ["QB", "K", "P", "WR", "CB", "FS", "SS", "RB", "FB", "TE", "LB", "LB", "C", "G", "T", "DT", "EDGE"]

        def order(round_, pick):
            at = m.alloc(68)
            m.call(0x31DEA0, ecx=m.club, edx=round_, args=(pick, at), budget=60_000_000)
            return [m.get(at + 4 * i) for i in range(17)]

        def best(code):
            men = [m.get(m.club + 4 * i) for i in range(m.uc.mem_read(m.club + 0x11C, 1)[0])]
            return max((m.call(m.labels["shown_overall"], args=(p,), budget=20_000_000) for p in men if m.uc.mem_read(p + 0x35, 1)[0] == code), default=0)
        self.assertEqual(order(0, 0)[0], 0)
        skipped = 0
        for phase, now, asked in ((3, 0, 1), (5, 0, 1), (5, 4, 4)):
            m.put(0xE3C0A8, now)
            m.put(0xE3C0A4, 9)
            m.step(phase, frames=1)
            words = m.words()
            full = list(dict.fromkeys(order(asked, 9 if asked > 1 else 0)))
            left = [c for c in full if not (c in (0, 1, 2, 7, 9, 12) and best(c) >= 88)]
            skipped += full[:3] != left[:3]
            self.assertEqual(words[words.index("DRAFT NEEDS") + 1], ", ".join(list(dict.fromkeys(short[c] for c in left))[:3]))
        self.assertGreater(skipped, 0)                                           # the 49ers have such a back: the rule was used

    def test_drawing_changes_nothing_of_the_league(self):
        m = self.m
        m.boxes((1, 5), (6,))
        m.put(self.v.PHASE, 5)
        keep = [(0xE3C000, 0x4000), (0xE40000, 0x20000), (m.club, 0x200)]
        m.step(5, 4, frames=1)
        before = [bytes(m.uc.mem_read(a, n)) for a, n in keep]
        m.step(5, 4, frames=3)
        self.assertEqual(before, [bytes(m.uc.mem_read(a, n)) for a, n in keep])

    def test_while_days_go_by_the_cursor_follows_and_preseason_opens_the_schedule(self):
        m, moved, left = self.m, [], []
        code = {va: bytes(m.uc.mem_read(va, 4)) for va in (0x1707C0, 0x174C70, 0x24C440, 0x24C3C0)}
        self.addCleanup(lambda: [m.uc.mem_write(va, b) for va, b in code.items()])
        m.trap(0x1707C0, lambda: moved.append(m.reg("EDX")))
        m.trap(0x174C70, lambda: None)
        m.trap(0x24C440, lambda: left.append("out"))
        m.trap(0x24C3C0, lambda: (left.append("in"), m.put(0xC177EC, 0))[0])
        m.put(self.v.SIMULATING, 1)
        for phase in range(1, 7):
            self.assertEqual(m.step(phase, 0, frames=1), 1)
        self.assertEqual(moved, list(range(6)))
        self.assertEqual(left, [])
        m.put(self.v.SIMULATING, 1)
        m.trap(0x327690, lambda: 7)
        m.step(7, 0, frames=1)
        self.assertEqual(left, ["out", "in"])
        self.assertEqual(m.get(0xC177EC), 0)

    def test_a_league_loaded_in_the_offseason_opens_our_page_with_the_persons_team(self):
        # 0xE576CC is only the schedule's own choice: 0 after loading, perhaps another team after looking around (running game, 12/25)
        m = self.m
        other = next(m.team(i) for i in range(32) if m.team(i) != m.club)
        for chosen in (0, other):
            m.put(0xE576CC, chosen)
            m.step(1)
            self.assertIn("MYNFL OFFSEASON", m.words())
            self.assertIn(f"{m.get(m.club + 0x11C) & 0xFF}", m.words())

    def test_a_playoff_game_is_no_part_of_the_record(self):
        # running game, 12/25: 13-4 on the desk, 13-5 here, because the game's own count goes on into the playoffs
        m = self.m
        m.step(1)
        nick = m.text_at(m.get(m.club + 0x104)).upper()
        before = next(w for w in m.words() if w.startswith(nick + "  "))
        me = next(i for i in range(32) if m.team(i) == m.club)
        length = m.uc.mem_read(0x5151C4, 1)[0]
        # any finished game of his, once more in the first week after the season
        week, game = next((w, g) for w in range(length) for g in range(17)
                          if (b := m.uc.mem_read(0xE57C40 + (w * 17 + g) * 8, 3))[0] == 3 and me in b[1:])
        at = 0xE57C40 + length * 17 * 8
        kept = bytes(m.uc.mem_read(at, 8))
        self.addCleanup(m.uc.mem_write, at, kept)
        m.uc.mem_write(at, bytes(m.uc.mem_read(0xE57C40 + (week * 17 + game) * 8, 8)))
        won = m.call(0xC7720, ecx=m.club), m.call(0xC7750, ecx=m.club), m.call(0xC7780, ecx=m.club)
        m.step(1)
        self.assertNotEqual(sum(won), sum(int(n) for n in before.split()[-1].split("-")), "the game's own count must include the added game")
        self.assertIn(before, m.words())


@needs_elf32
class CompiledPage(unittest.TestCase):
    def test_the_discs_program_has_the_page_and_not_the_stand_in(self):
        """schedule.c carries a weak offseason() that draws nothing, for viewers without this page."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("menu_look_build", ROOT / "tools/menu_look/build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        _, labels = build.code(0x4000000, 0x4000000 + build.ROOM, history=(1, 2, 3, 4))
        at = labels["offseason"]
        self.assertGreater(min(v for v in labels.values() if v > at) - at, 1000)


if __name__ == "__main__":
    unittest.main()
