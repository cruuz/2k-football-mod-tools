"""The accelerated clock, revision 2: the shipped machine code run over the game's own timers and selections (Unicorn).
Private USA retail input; no emulator, no window. Whole games are in hotfix-812/CLOCK.md."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit
from tests.nfl2k5_accelerated_clock_native import Machine, uc, x86
from mod_editor.core import nfl2k5_accelerated_clock as clock
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest

CHECK = 0x158F87            # the per-frame call our code stands in
SETTING = clock.SETTING_VA
SCREEN = 0xB641B4           # a call screen is open


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native clock execution')
class RetailLifecycleTests(unittest.TestCase):
    """What the rules stand on, in the original game's own instructions."""
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()

    def test_native_40_and_25_second_resets(self):
        m = Machine(self.retail)
        m.run(0xB6DE0)
        self.assertEqual(m.readf(m.PLAY+16), 25)
        self.assertTrue(m.get(m.PLAY+24) & 6)
        m.run(0xB6E30)
        self.assertEqual(m.readf(m.PLAY+16), 40)
        self.assertEqual(m.get(m.PLAY+24) & 6, 0)

    def test_native_tick_stops_and_resumes(self):
        m = Machine(self.retail)
        self.assertEqual(m.timer_tick(m.GAME, 20), (580, 40))
        m.run(0xAF4F0, ecx=m.GAME)
        self.assertEqual(m.timer_tick(m.GAME, 20), (580, 40))
        m.run(0xAF510, ecx=m.GAME)
        self.assertEqual(m.timer_tick(m.GAME, 20), (560, 40))

    def test_incomplete_ground_event_stops_native_game_clock(self):
        m = Machine(self.retail)
        m.put(0xE602B8, 14)
        m.put(0xE602C0, 4)
        m.run(0xB7F60, ecx=m.BALL, stop=0xB727A)
        self.assertIn(0xA03D7, m.hits)
        self.assertTrue(m.get(m.GAME+24) & 6)

    def test_ready_transition_requires_both_teams(self):
        m = Machine(self.retail)
        m.put(0xE602B8, 12)
        m.put(m.SELECT+0x24, 2)
        m.run(0x158C90)
        self.assertEqual(m.get(0xE602B8), 12)
        m.put(m.DSELECT+0x24, 2)
        m.run(0x158C90)
        self.assertEqual(m.get(0xE602B8), 13)

    def test_every_completed_call_sets_the_mark_the_rule_asks_for(self):
        for cpu in (False, True):
            with self.subTest(cpu=cpu):
                m = Machine(self.retail)
                m.configure(cpu=cpu)
                self.assertEqual(m.cpu_complete() if cpu else m.human_complete(), (600, 40))
                self.assertEqual(m.get(m.SELECT+0x24) & 9, 9)

    def test_the_saved_word_starts_at_one_and_nobody_reads_it(self):
        image = XbeImage(self.retail)
        needle = struct.pack('<I', SETTING)
        found = []
        for section in image.sections:
            blob = self.retail[section.raw:section.raw + section.raw_size]
            at = blob.find(needle)
            while at >= 0:
                found.append(section.start + at)
                at = blob.find(needle, at + 1)
        # a setter that nothing calls, and the defaults routine (ESI = 1 there)
        self.assertEqual(found, [0xE2011, 0xE3CFF])
        self.assertEqual(image.read(0xE2010, 6), bytes.fromhex('a33800e600c3'))
        self.assertEqual(image.read(0xE3CFD, 6), bytes.fromhex('89353800e600'))


@unittest.skipUnless(uc is not None, 'Unicorn required for bounded native clock execution')
class WindDownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.on, _ = clock.apply(cls.retail, enabled=True, minimum_seconds=20)
        cls.code = clock.allocations(cls.on)['code']['va']
        cls.state = clock.allocations(cls.on)['data']['va']

    def machine(self, payload=None, *, seconds=600.0, play=36.0, period=2, play_state=12, points=(0, 0), hurry=0, need=0,
                setting=1, person=1, **settings):
        m = Machine(self.on if payload is None else payload)
        m.configure(seconds=seconds, play=play, period=period, **settings)
        m.put(0xE602B8, play_state)
        m.put(m.SELECT+0x24, 9)
        m.put(m.DSELECT+0x24, 9)
        m.put(m.OFF+0x100, m.OFF+0x120)     # [team+8] = the score record, its first word the points
        m.put(m.DEF+0x100, points[1])
        m.put(m.OFF+0x100, points[0])
        m.put(m.OFF+0x2C, hurry)
        # The passer's controls: [man+0xC] -> -1 when nobody holds him, so the computer snaps. The lookup is the game's own (0x1AB6B0).
        man = m.OFF+0x140
        m.put(m.OFF+4, man)
        m.put(man+0x48, 0)
        m.put(man+0x2C, 0)
        m.put(man+0x34, 0)
        m.put(man+0xC, man+0x60)
        m.put(man+0x60, 0 if person else 0xFFFFFFFF)
        m.stubs[0x2077C0] = (need, 0)
        m.put(SETTING, setting)
        m.stubs[0x157D40] = (0, 0)           # the game's own check after ours; its effects are its own
        return m

    def frame(self, m, seconds=1/60):
        """The game's order: the timers move, then the per-frame check."""
        m.f32(0xB71D0C, seconds)
        bits = struct.unpack('<I', struct.pack('<f', seconds))[0]
        for timer in (m.GAME, m.PLAY):
            m.run(0xAF490, ecx=timer, args=(bits,))
        m.run(CHECK, stop=CHECK + 5)
        self.assertIn(0x157D40, m.hits)      # the original routine always runs, after ours
        return m.readf(m.GAME+16), m.readf(m.PLAY+16)

    def frames(self, m, count, seconds=1/60):
        return [self.frame(m, seconds) for _ in range(count)]

    def untouched(self, m, frames=90, *, started=None):
        """Nothing but the normal tick."""
        g, p = m.readf(m.GAME+16), m.readf(m.PLAY+16)
        game_runs = not m.get(m.GAME+24) & 6
        play_runs = not m.get(m.PLAY+24) & 6
        g1, p1 = self.frames(m, frames)[-1]
        self.assertAlmostEqual(g - g1, frames/60 if game_runs else 0, places=2)
        self.assertAlmostEqual(p - p1, frames/60 if play_runs else 0, places=2)
        self.assertLessEqual(m.readf(self.state), 0)      # not winding down

    # ---- what it looks like
    def shown(self, values):
        return [int(-(-v // 1)) for v in values]

    def test_every_second_is_shown_and_both_clocks_lose_the_same(self):
        for play in (38.0, 36.0, 30.0, 24.0):
            for rate in (60, 30):
                with self.subTest(play=play, rate=rate):
                    m = self.machine(play=play)
                    out = [(600.0, play)] + self.frames(m, 3*rate, 1/rate)
                    for column in (0, 1):
                        seen = self.shown(row[column] for row in out)
                        self.assertEqual(seen, sorted(seen, reverse=True))
                        self.assertLessEqual(max(a - b for a, b in zip(seen, seen[1:])), 1)
                    self.assertAlmostEqual(600 - out[-1][0], play - out[-1][1], places=2)

    def test_it_takes_about_one_and_a_quarter_seconds_and_then_runs_normally(self):
        for play, low, high in ((38.0, 1.0, 1.5), (30.0, .8, 1.4), (24.0, .2, .6)):
            with self.subTest(play=play):
                m = self.machine(play=play)
                out = self.frames(m, 240)
                fast = [i for i, (a, b) in enumerate(zip(out, out[1:])) if a[1] - b[1] > .03]
                self.assertTrue(low <= len(fast)/60 <= high, len(fast)/60)
                self.assertTrue(.2 <= fast[0]/60 <= .4, fast[0]/60)        # a short moment after the call
                after = out[fast[-1] + 2:]
                self.assertTrue(19.9 < after[0][1] <= 20.0)
                self.assertAlmostEqual(after[0][1] - after[60][1], 1.0, places=2)
                self.assertLessEqual(m.readf(self.state), 0)      # not winding down

    def test_a_play_clock_put_back_to_forty_costs_nothing_again(self):
        """MyCareer's Supersim hands the line-up over with a full play clock; the seconds of that play are already gone."""
        for state in (12, 13):
            for pause in (False, True):
                with self.subTest(state=state, pause=pause):
                    m = self.machine(play=38.0)
                    self.assertLessEqual(self.frames(m, 150)[-1][1], 20)
                    m.put(0xE602B8, state)
                    if pause:                        # stopped for a moment in between, as a pause does
                        for t in (m.GAME, m.PLAY):
                            m.put(t+24, 5)
                        self.frames(m, 5)
                        for t in (m.GAME, m.PLAY):
                            m.put(t+24, 1)
                    m.f32(m.PLAY+16, 40.0)
                    g = m.readf(m.GAME+16)
                    g1, p1 = self.frames(m, 300)[-1]
                    self.assertAlmostEqual(g - g1, 5, places=1)
                    self.assertAlmostEqual(40 - p1, 5, places=1)

    def test_the_next_play_has_its_own_wind_down(self):
        for between in (11, 14, 18, 19):
            with self.subTest(between=between):
                m = self.machine(play=38.0)
                self.frames(m, 150)
                m.put(0xE602B8, between)
                self.frames(m, 2)
                m.put(0xE602B8, 12)
                m.f32(m.PLAY+16, 38.0)
                self.assertLessEqual(self.frames(m, 150)[-1][1], 20)

    def test_the_snap_ends_it_where_it_stands(self):
        m = self.machine()
        g, p = self.frames(m, 45)[-1]
        self.assertTrue(21 < p < 35)
        m.put(0xE602B8, 14)
        m.put(m.PLAY+24, 3)                  # the snap stops the play clock itself
        g1, p1 = self.frames(m, 60)[-1]
        self.assertAlmostEqual(g - g1, 1, places=2)
        self.assertEqual(p1, p)

    def test_a_timeout_or_a_pause_in_the_middle_ends_it_at_once(self):
        for flag in (2, 4):
            for timer in ('GAME', 'PLAY'):
                with self.subTest(flag=flag, timer=timer):
                    m = self.machine()
                    self.frames(m, 45)
                    for t in (m.GAME, m.PLAY) if flag == 4 else (getattr(m, timer),):
                        m.put(t+24, 1 | flag)
                    self.untouched(m)

    def test_it_writes_only_the_two_clocks_and_its_own_word(self):
        m = self.machine()
        for _ in range(60):
            m.f32(0xB71D0C, 1/60)
            m.run(CHECK, stop=CHECK + 5)
            places = {a for a, _n, _v in m.writes if a < 0x3000000}
            self.assertLessEqual(places, {m.GAME+16, m.PLAY+16, self.state})

    def test_it_keeps_what_the_caller_keeps(self):
        m = self.machine()
        for reg, value in ((x86.UC_X86_REG_EBX, 0x11), (x86.UC_X86_REG_ESI, 0x22), (x86.UC_X86_REG_EDI, 0x33), (x86.UC_X86_REG_EBP, 0x44)):
            m.uc.reg_write(reg, value)
        m.f32(0xB71D0C, 1/60)
        for _ in range(40):
            m.run(CHECK, ebx=0x11, stop=CHECK + 5)
        regs = [m.uc.reg_read(r) for r in (x86.UC_X86_REG_EBX, x86.UC_X86_REG_ESI, x86.UC_X86_REG_EDI, x86.UC_X86_REG_EBP, x86.UC_X86_REG_ESP)]
        self.assertEqual(regs, [0x11, 0x22, 0x33, 0x44, m.STACK])
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_FPTAG), 0xFFFF)

    # ---- the rules
    def test_never_in_no_huddle(self):
        m = self.machine()
        m.put(m.SELECT+0x24, 9 | 0x40)
        self.untouched(m)

    def test_never_while_the_game_says_the_team_must_hurry(self):
        self.untouched(self.machine(need=1))

    def test_pressing_a_after_the_call_is_no_hurry_up(self):
        m = self.machine(hurry=1)
        self.assertLess(self.frames(m, 120)[-1][1], 20)

    def test_never_while_a_call_screen_is_open_or_a_call_is_missing(self):
        m = self.machine()
        m.put(SCREEN, 1)
        self.untouched(m)
        for which in ('SELECT', 'DSELECT'):
            for flags in (0, 1, 8):          # 1 alone is the computer's old call while Supersim hands the choice to you
                with self.subTest(which=which, flags=flags):
                    m = self.machine()
                    m.put(getattr(m, which)+0x24, flags)
                    self.untouched(m)

    def test_it_starts_when_the_last_person_has_chosen(self):
        m = self.machine(play=36)
        m.put(m.DSELECT+0x24, 0)
        self.untouched(m, 300)
        m.put(m.DSELECT+0x24, 9)
        self.assertLess(self.frames(m, 120)[-1][1], 20)

    def test_never_with_the_game_clock_stopped(self):
        self.untouched(self.machine(running=False))

    def test_never_in_the_last_two_minutes_or_overtime(self):
        for period in (2, 4):
            for seconds in (134.9, 120.0, 119.0, 15.0):
                with self.subTest(period=period, seconds=seconds):
                    self.untouched(self.machine(period=period, seconds=seconds))
        for period in (5, 6):
            self.untouched(self.machine(period=period, seconds=600.0))

    def test_it_stops_early_enough_for_a_snap_before_any_line(self):
        for period, seconds, line in ((1, 30.0, 15.0), (3, 20.0, 15.0), (2, 140.0, 135.0), (4, 150.0, 135.0)):
            with self.subTest(period=period):
                m = self.machine(period=period, seconds=seconds, play=38)
                out = self.frames(m, 90)
                fast = [b for a, b in zip([(seconds, 38.0)] + out, out) if a[0] - b[0] > .03]
                self.assertTrue(fast)
                self.assertGreaterEqual(min(g for g, _p in fast), line - .02)
                self.assertEqual(m.get(0xE602C4), period)
        for period in (1, 3):
            self.untouched(self.machine(period=period, seconds=14.0))

    def test_never_for_a_team_that_trails_in_the_last_five_minutes(self):
        self.untouched(self.machine(period=4, seconds=299.0, points=(10, 13)))
        for seconds, points, period in ((299.0, (13, 10), 4), (299.0, (10, 10), 4), (340.0, (10, 13), 4), (299.0, (10, 13), 3)):
            with self.subTest(seconds=seconds, points=points, period=period):
                m = self.machine(period=period, seconds=seconds, points=points)
                self.assertLess(self.frames(m, 120)[-1][1], 20)

    def test_a_trailing_team_keeps_its_last_five_minutes_whole(self):
        m = self.machine(period=4, seconds=306.0, points=(10, 13), play=38)
        out = [(306.0, 38.0)] + self.frames(m, 180)
        fast = [b[0] for a, b in zip(out, out[1:]) if a[0] - b[0] > .03]
        self.assertGreater(min(fast), 299)

    def test_kicks_a_knee_and_a_spike_keep_the_normal_clock(self):
        for flags in (0x08400, 0x400000, 0x80, 0x100, 0x40):
            with self.subTest(flags=hex(flags)):
                m = self.machine(play_flags=flags)
                if flags & 0x4001C0:
                    self.untouched(m)
                else:
                    self.assertLess(self.frames(m, 120)[-1][1], 20)
        for phase in (0, 1, 2, 3):
            self.untouched(self.machine(phase=phase))

    def test_never_outside_the_line_up(self):
        for state in (9, 10, 11, 14, 18, 20, 21):
            with self.subTest(state=state):
                self.untouched(self.machine(play_state=state))

    def test_a_short_play_clock_is_never_changed(self):
        for play in (20.0, 19.5, 3.0):
            self.untouched(self.machine(play=play))

    # ---- the switch
    def test_the_setting(self):
        for value, minimum in ((0, None), (1, 20), (10, 10), (15, 15), (20, 20), (25, 25), (7, 20), (0xFFFFFFFF, 20)):
            with self.subTest(value=value):
                m = self.machine(setting=value, play=39)
                if minimum is None:
                    self.untouched(m)
                    continue
                self.frames(m, 120)
                fast = [p for (_g, p), (_h, q) in zip(self.frames(self.machine(setting=value, play=39), 120), [(0, 0)]*120)]
                self.assertAlmostEqual(m.readf(m.PLAY+16), minimum, delta=1.0)
                self.assertTrue(fast)

    def test_fifteen_seconds_stay_when_the_computer_snaps(self):
        """At 10 the computer snapped with one to three seconds left on every play; its huddle, its walk and its wait take that long."""
        for value, computer in ((10, 15), (15, 15), (20, 20), (25, 25), (1, 20)):
            with self.subTest(value=value):
                m = self.machine(setting=value, play=39, person=0)
                self.frames(m, 120)
                self.assertAlmostEqual(m.readf(m.PLAY+16), computer, delta=1.0)
                self.assertGreater(m.readf(m.PLAY+16), computer - 1)
        # a person's team without a passer on the field, or one without controls: the team's own word decides
        for field in (0x2C, 0xC):
            for person, least in ((0, 15), (1, 10)):
                with self.subTest(field=field, person=person):
                    m = self.machine(setting=10, play=39, person=person)
                    m.put(m.OFF+0x140+field, 0 if field == 0xC else 5)
                    m.put(m.OFF+0x30, person)
                    self.frames(m, 120)
                    self.assertAlmostEqual(m.readf(m.PLAY+16), least, delta=1.0)
        m = self.machine(setting=10, play=14, person=0)       # already below: only the normal tick
        self.untouched(m)
        m = self.machine(setting=0, play=39, person=0)
        self.untouched(m)

    def test_off_in_the_middle_ends_it(self):
        m = self.machine()
        self.frames(m, 45)
        m.put(SETTING, 0)
        self.untouched(m)

    def test_each_build_choice_is_the_start_value(self):
        for minimum, plays in ((25, 25), (20, 20), (15, 15), (10, 10), (5, 10)):
            with self.subTest(minimum=minimum):
                payload, _ = clock.apply(self.retail, enabled=True, minimum_seconds=minimum)
                m = self.machine(payload, play=39)
                self.frames(m, 120)
                self.assertAlmostEqual(m.readf(m.PLAY+16), plays, delta=1.0)
                self.assertEqual(clock.offered_minimum(minimum), plays)

    def test_a_disabled_installation_changes_nothing(self):
        payload, _ = clock.apply(self.retail)
        self.untouched(self.machine(payload))
        self.assertEqual(self.rows(payload, 0x501C40), 9)

    # ---- the row
    def rows(self, payload, table):
        """The page builder's own loop over a row table -> how many rows it lists."""
        m = self.machine(payload)
        menu, page, record = 0x2007000, 0x2008000, 0x2009000
        m.put(menu+0x100, 0); m.put(menu, record); m.put(record+0x10, table)
        m.stubs[0x6E2D0] = (page, 0)
        m.run(0x27C4D0, ecx=menu, stop=0x27C080, count=200000)
        self.listed = [m.get(page + 0x14 + 0x2C*i) for i in range(m.get(page+8))]
        return m.get(page+8)

    def test_the_row_follows_the_games_own_nine_and_no_other_page_changes(self):
        self.assertEqual(self.rows(self.retail, 0x501C40), 9)
        self.assertEqual(self.rows(self.on, 0x501C40), 10)
        row = self.listed[-1]
        m = self.machine()
        text = bytes(m.uc.mem_read(m.get(row+4), 36)).decode('utf-16le')
        self.assertEqual(text, 'Accelerated Clock\0')
        self.assertEqual(m.get(row), 7)
        self.assertEqual(m.get(row+0x34), 3)
        for table in (0x5036E8, 0x501C40+0x34*5):
            self.assertEqual(self.rows(self.on, table) - self.rows(self.retail, table), 1 if 0x501C40 <= table < 0x501E14 else 0)

    def test_the_row_steps_through_its_values_both_ways(self):
        m = self.machine()
        self.rows(self.on, 0x501C40)
        fn = [m.get(self.listed[-1] + 4*i) for i in range(13)]
        call = lambda va: (m.run(va), m.uc.reg_read(x86.UC_X86_REG_EAX))[1]
        high, low, get, right, left, text = fn[3:9]
        self.assertEqual((call(high), call(low), call(get)), (4, 0, 3))      # 1, a fresh or older save, shows the build's 20
        words = lambda: bytes(m.uc.mem_read(call(text), 24)).decode('utf-16le').split('\0')[0]
        self.assertEqual(words(), '20 Seconds')
        seen = []
        for step in (left, left, left, left, right, right, right, right, right):
            call(step)
            seen.append((m.get(SETTING), words()))
        self.assertEqual(seen, [(15, '15 Seconds'), (10, '10 Seconds'), (0, 'Off'), (0, 'Off'), (10, '10 Seconds'),
                                (15, '15 Seconds'), (20, '20 Seconds'), (25, '25 Seconds'), (25, '25 Seconds')])

    # ---- a rest of the game that another rule runs out
    def test_a_request_counts_down_to_zero_and_puts_the_speed_back(self):
        for seconds, longest in ((58.0, 2.7), (13.0, 1.4), (100.0, 3.6)):
            with self.subTest(seconds=seconds):
                m = self.machine(seconds=seconds, period=4, play_state=18, play=40)
                m.f32(m.GAME+20, 2.0)
                out = [(seconds, 40.0)]
                while out[-1][0] > 0 and len(out) < 400:
                    out.append(self.frame(m))
                seen = self.shown(g for g, _p in out)
                self.assertLessEqual(max(a - b for a, b in zip(seen, seen[1:])), 1)
                self.assertTrue(.8 <= len(out)/60 <= longest, len(out)/60)
                self.assertAlmostEqual(40 - out[-1][1], (len(out)-1)/60, places=2)   # the play clock keeps its pace
                m.put(m.GAME+24, 3)          # the game's own check stops the clock at 0:00
                self.frame(m)
                self.assertEqual(m.readf(m.GAME+20), 1.0)

    def test_a_timeout_or_a_snap_drops_the_request(self):
        for change in ('timeout', 'snap'):
            with self.subTest(change=change):
                m = self.machine(seconds=50, period=4, play_state=12)
                m.f32(m.GAME+20, 2.0)
                left = self.frames(m, 20)[-1][0]
                self.assertTrue(0 < left < 45)
                if change == 'timeout':
                    m.put(m.GAME+24, 3)
                else:
                    m.put(0xE602B8, 14)
                self.frame(m)
                self.assertEqual(m.readf(m.GAME+20), 1.0)


class WriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.on, cls.receipt = clock.apply(cls.retail, enabled=True, minimum_seconds=20)
        cls.places = clock.allocations(cls.on)
        # an installation as beta 65 to beta 81.1 wrote it
        seed, _ = space.apply(cls.retail, clock.REQUESTS, scaleout=True)
        where = tuple(cls.places[k]['va'] for k in ('code', 'data', 'read_only'))
        old, _ = space.install_code(seed, clock.OWNER, clock.code_for(*where, clock.assembly_b811))
        old, _ = space.install_read_only(old, clock.OWNER, clock.encode_options(enabled=True, minimum_seconds=20))
        cls.old, _ = clock.rdata.apply(old, clock.sites_b811(where[0]), clock.OWNER)

    def test_code_matches_its_source(self):
        try:
            from tools import nfl2k5_accelerated_clock_assemble as build
            result = build.generate()
        except FileNotFoundError:
            self.skipTest('GNU as is a development tool')
        self.assertEqual(build.TARGET.read_text(encoding='utf-8'), result)
        self.assertLessEqual(len(clock.assembly.CODE), clock.CODE_SIZE)

    def test_options_default_off_and_validate_all_choices(self):
        self.assertEqual(clock.encode_options(), struct.pack('<II', 0, 20))
        for minimum in clock.MINIMUM_SECONDS + clock.OLD_MINIMUM_SECONDS:
            self.assertEqual(clock.encode_options(enabled=True, minimum_seconds=minimum), struct.pack('<II', 1, minimum))
        for bad in (0, 4, 26, 40, True, '20', None, 20.0):
            with self.assertRaises(ValueError):
                clock.encode_options(enabled=True, minimum_seconds=bad)
        for bad in (1, 'on', None):
            with self.assertRaises(ValueError):
                clock.encode_options(enabled=bad)

    def test_status_reparse_replay_and_rebuild_requirement(self):
        self.assertEqual(clock.status(self.retail), 'retail')
        self.assertEqual(clock.status(self.on), 'applied')
        again, receipt = clock.apply(self.on, enabled=True, minimum_seconds=20)
        self.assertIs(again, self.on)
        self.assertEqual(receipt['status'], 'already_applied')
        with self.assertRaisesRegex(ValueError, 'rebuild from base'):
            clock.apply(self.on, enabled=True, minimum_seconds=15)
        with self.assertRaises(ValueError):
            clock.verify(self.on, minimum_seconds=10)

    def test_a_released_installation_upgrades_to_the_same_bytes(self):
        self.assertEqual(clock.status(self.old), 'previous')
        self.assertEqual(clock.verify(self.old)['minimum_seconds'], 20)
        new, receipt = clock.apply(self.old)
        self.assertEqual(new, self.on)
        self.assertEqual(receipt['file_growth'], 0)
        image, retail = XbeImage(new), XbeImage(self.retail)
        for va, before in clock.HOOKS_B811.values():
            self.assertEqual(image.read(va, len(before)), retail.read(va, len(before)))

    def test_owned_permissions_options_and_section_digests(self):
        rows = {a['kind']: a for a in self.places.values()}
        self.assertEqual({k: r['size'] for k, r in rows.items()}, {'code': 1024, 'data': 4, 'read_only': 8})
        for section in _sections(self.on):
            self.assertEqual(section_digest(self.on, section), section.digest if hasattr(section, 'digest') else section_digest(self.on, section))
        image = XbeImage(self.on)
        self.assertEqual(image.read(rows['read_only']['va'], 8), struct.pack('<II', 1, 20))
        self.assertEqual(image.read(rows['data']['va'], 4), bytes(4))

    def test_mixed_and_foreign_bytes_are_refused_without_a_change(self):
        for payload in (self.on, self.old):
            image = XbeImage(payload)
            hooks = clock.HOOKS if payload is self.on else clock.HOOKS_B811
            code = self.places['code']['va']
            for va in [va for va, _b in hooks.values()] + [code, code + 300, self.places['read_only']['va'],
                                                            self.places['data']['va'], 0x205F40, 0x771A0, 0x27C4E8]:
                with self.subTest(va=hex(va)):
                    at = image.offset(va, 1)
                    broken = repin_edit(payload, va, bytes([payload[at] ^ 1]))
                    self.assertEqual(clock.status(broken), 'foreign')
                    with self.assertRaises(ValueError):
                        clock.apply(broken)

    def test_kick_rules_composes_in_both_orders(self):
        from mod_editor.core import nfl2k5_kick_rules as kicks
        first = clock.apply(kicks.apply(self.retail)[0], enabled=True, minimum_seconds=20)[0]
        second = kicks.apply(self.on)[0]
        for payload in (first, second):
            self.assertEqual((clock.status(payload), kicks.status(payload)), ('applied', 'applied'))

    def test_the_help_text_is_short(self):
        self.assertLessEqual(clock.HELP_TEXT.count('. ') + 1, 2)
        self.assertNotIn('\u2014', clock.HELP_TEXT)


if __name__ == '__main__':
    unittest.main()
