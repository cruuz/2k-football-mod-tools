"""b82: the scores under the scorebar in MyNFL games (nfl2k5_game_ticker).

Static: install, a second install, foreign bytes, 64 MB and 4:3 refused. Unicorn (the installed code on the game's own program,
drawing calls cut off): when the strip comes, how it moves, when it waits, that the scorebar's camera is put back after every
picture, and that only games the person can know about are told."""
import struct
import unittest

from mod_editor.core import nfl2k5_game_ticker as ticker
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

try:
    import unicorn
    from unicorn import x86_const as x86
except ImportError:
    unicorn = None

STACK, STOP, HEAP, CLOCK = 0x3008000, 0x3009000, 0x3010000, 0x301F000
CALL, LINE, SET, PLAY, WHISTLE = 11, 12, 13, 14, 18    # 0xE602B8
MODEL = 0x3030000                                  # the scorebar's
WINDOW = 0xA95530 + 0x230


def installed():
    room = space.apply(retail_bytes(), (("nfl2k5_k128", "code", 64, 16),), scaleout=True)[0]
    return room, ticker.apply(room, enabled=True)


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.room, cls.done = installed()

    def test_on_twice_and_off(self):
        self.assertEqual(ticker.status(self.room), "retail")
        self.assertIs(ticker.apply(self.room), self.room)
        self.assertEqual(ticker.status(self.done), "applied")
        self.assertEqual(ticker.apply(self.done, enabled=True), self.done)
        self.assertEqual([int(r["start"], 16) for r in ticker.reservations(self.done)], [0x64DD4, 0x646BA, 0x646E2, 0xC84A6, 0x63005])
        self.assertEqual(ticker.reservations(self.room), [])

    def test_only_the_four_calls_and_the_number_of_kept_marks_change(self):
        a, b = XbeImage(self.room), XbeImage(self.done)
        for start, size in ((0x11000, 0x40F114), (0x4E3AE0, 0x585E88)):
            old, new = a.read(start, size), b.read(start, size)
            differs = {start + i for i in range(size) if old[i] != new[i]} if old != new else set()
            self.assertLessEqual(differs, {site + k for site, size in ticker.SITES.items() for k in range(size)})

    def test_no_written_word_on_a_page_with_code(self):
        rows = space.layout(self.done)["allocations"]
        words, = (r for r in rows if (r["owner"], r["kind"]) == (ticker.OWNER, "data"))
        pages = [range(r["va"] >> 12, (r["va"] + r["size"] + 0xFFF) >> 12) for r in rows if r["kind"] == "code"]
        self.assertFalse(any(words["va"] >> 12 in p for p in pages))

    def test_foreign_and_unfit_discs(self):
        for site, size in ticker.SITES.items():
            data = bytearray(self.done)
            data[XbeImage(self.done).offset(site, size) + 1] ^= 1
            self.assertEqual(ticker.status(bytes(data)), "foreign")
            with self.assertRaises(ticker.GameTickerError):
                ticker.apply(bytes(data), enabled=True)
        for wrong in (dict(widescreen=False), dict(memory_mb=64)):
            with self.assertRaises(ticker.GameTickerError):
                ticker.apply(self.room, enabled=True, **wrong)


@unittest.skipUnless(unicorn, "needs unicorn")
class Running(unittest.TestCase):
    """A league of 32 clubs, four to a division; a person runs club 0. Week 6 (5 from 0) is played, he is in game 5."""
    TODAY = 5
    # game: (home, away, known up to, points home, points away)
    GAMES = {0: (20, 21, 6, 24, 17), 1: (9, 10, 3, 31, 28), 2: (4, 5, 0, 13, 3), 3: (2, 1, 6, 20, 23), 4: (12, 28, 6, 9, 6)}

    @classmethod
    def setUpClass(cls):
        cls.payload = installed()[1]
        cls.code, cls.state = (r["va"] for r in ticker._places(cls.payload))

    def setUp(self):
        self.uc = uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        uc.mem_map(0x10000, 0x1700000)
        image = XbeImage(self.payload)
        for s in image.sections:
            uc.mem_write(s.start, image.read(s.start, min(s.size, s.raw_size)))
        uc.mem_map(0x3000000, 0x20000)
        self.flags = dict(between=1, replay=0, menu=0, card=0, look=0)
        self.words, self.known, self.cameras, self.asked, self.marks = [], [], [], [], []
        self.replies = {}
        self.stub(0x100370, lambda: self.flags["between"])
        self.stub(0xBACE0, lambda: self.flags["replay"])
        self.stub(0xABE90, lambda: self.flags["menu"])
        self.stub(0x8AA10, lambda: self.flags["card"])
        self.stub(0xFF340, lambda: self.flags["look"])
        self.stub(0x100580, lambda: self.GAMES[self.arg(1)][2], 4)
        self.stub(0xC4FD0, lambda: uc.mem_read(self.cell(self.reg("ECX"), self.reg("EDX")), 1)[0])
        self.stub(0xC6920, lambda: 0 if self.reg("EDX") == 7 else 0xFFFF)              # he is off next week, then game 0
        self.stub(0x2A7A40, lambda: self.asked.append(self.arg(1)) or self.reg("ECX") < self.reg("EDX"), 4)
        self.stub(0x449E0, lambda: self.marks.append((self.text(self.reg("ECX")), self.text(self.arg(1)))) or 1, 4)
        self.stub(0x100720, lambda: self.known.append((self.arg(1), self.arg(2))) or 7, 8)
        self.stub(0x1006E0, lambda: 10, 8)
        points = lambda k: self.GAMES[self.reg("EDX")][k] if self.reg("ECX") == self.TODAY else 21 - 7 * (k - 3)
        self.stub(0xC5110, lambda: points(3))
        self.stub(0xC5150, lambda: points(4))
        self.stub(0xC5C60, lambda: 0)
        self.stub(0x246EC0, lambda: 0)                                    # nobody on injured reserve
        for va, pop in ((0x306A0, 0), (0x2D2A0, 12), (0x2CBE0, 0), (0x2CA70, 0), (0x2CA00, 0), (0x46920, 0), (0x469B0, 0), (0x30F20, 0),
                        (0x2AD80, 0), (0x2B510, 0)):
            self.stub(va, lambda: 0, pop)
        self.stub(0x2AC80, lambda: self.cameras.append(self.reg("ECX")) or 0)
        self.stub(0xEF850, lambda: 0x3018000)
        self.stub(0xF1C70, lambda: self.words.append(self.text(self.reg("EDX"))) or 0)
        uc.mem_write(0xF1C77, b"\x83\xc4\x08\xeb\xf4")           # signs come in here (look.s, game_signs) with two words on the stack
        uc.mem_write(0xF1C90, b"\xd9\xe8\xc2\x04\x00")        # width: 1
        for i in range(32):
            club = HEAP + 0x200 * i
            uc.mem_write(club + 0x104, struct.pack("<I", club + 0x140))
            uc.mem_write(club + 0x10C, struct.pack("<I", club + 0x180))
            uc.mem_write(club + 0x140, f"Club{i}\0".encode("utf-16le"))
            uc.mem_write(club + 0x180, f"{i:02}\0".encode("utf-16le"))
            self.put(0xE5786C + 4 * i, club)
            self.put(0xE576D4 + 4 * i, i // 4)
            self.put(0xE5775C + 4 * i, i == 0)
        for w in range(22):
            for g in range(17):
                uc.mem_write(self.cell(w, g), b"\7" + bytes(7))
        for w in range(self.TODAY):                               # the first of each pair won all five weeks
            for g in range(16):
                uc.mem_write(self.cell(w, g), bytes([3, 2 * g, 2 * g + 1]))
        for g, (home, away, *_rest) in self.GAMES.items():
            uc.mem_write(self.cell(self.TODAY, g), bytes([3, home, away]))
        uc.mem_write(self.cell(self.TODAY, 5), bytes([0, 0, 3]))
        uc.mem_write(self.cell(7, 0), bytes([0, 14, 0, 11, 1]))
        self.put(0xE576A4, 8)
        self.put(0xE576B4, self.TODAY)
        for va, v in ((0xE576A0, 2), (0xE5FF80, 7), (0xA95520, 1), (0xA95524, 1), (0xE576BC, 5), (0xE602C4, 3), (0xE602B8, LINE), (0xE6028C, CLOCK)):
            self.put(va, v)
        self.putf(CLOCK + 0x10, 300)
        self.putf(WINDOW, -320, 240, -.95, 0, 320, -240, -1000, 0)

    @staticmethod
    def cell(w, g):
        return 0xE57C40 + (w * 17 + g) * 8

    def plays(self, n):
        for _ in range(n):
            for at in (SET, PLAY, WHISTLE, CALL, LINE):
                self.put(0xE602B8, at)
                self.frames()

    def round(self, frames=4000):
        """One time up and down again, a play every six seconds; every word once, in the order they came."""
        told, self.pairs, self.table, self.at_once = [], {}, [], {}
        for k in range(frames):
            self.put(0xE602B8, (LINE, SET, PLAY, PLAY, PLAY, WHISTLE)[k // 10 % 6] if k > 9 else LINE)
            words = self.frames(1, .1)[0][2]
            told += [w for k, w in enumerate(words) if w not in told[:] and w not in words[:k]]
            self.at_once.update({w: max(words.count(w), self.at_once.get(w, 0)) for w in words})
            for a, b in zip(words, words[1:]):
                if a.startswith("Club") and "-" in b:
                    self.pairs.setdefault(a, set()).add(b)
            if "NFC WEST" in words:
                self.table = [w for w in words if w.startswith("Club")] if len([w for w in words if w.startswith("Club")]) == 4 else self.table
            if self.lift == 0:
                self.put(0xE602B8, LINE)
                return told
        self.fail("it never went")

    def again(self):
        self.plays(8)
        self.frames(21)
        self.assertEqual(self.lift, 1)

    def stub(self, va, answer, pop=0):
        self.uc.mem_write(va, b"\xc2" + struct.pack("<H", pop))
        self.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: self.uc.reg_write(x86.UC_X86_REG_EAX, answer() & 0xFFFFFFFF), begin=va, end=va)

    def reg(self, name):
        return self.uc.reg_read(getattr(x86, "UC_X86_REG_" + name))

    def arg(self, n):
        return struct.unpack("<I", self.uc.mem_read(self.reg("ESP") + 4 * n, 4))[0]

    def text(self, at):
        return bytes(self.uc.mem_read(at, 128)).decode("utf-16le", "replace").split("\0")[0]

    def put(self, va, v):
        self.uc.mem_write(va, struct.pack("<I", v))

    def putf(self, va, *v):
        self.uc.mem_write(va, struct.pack(f"<{len(v)}f", *v))

    def floats(self, va, n):
        return struct.unpack(f"<{n}f", self.uc.mem_read(va, 4 * n))

    @property
    def lift(self):
        return self.floats(self.state, 1)[0]

    def call(self, name, *args):
        self.uc.mem_write(STACK, struct.pack(f"<{1 + len(args)}I", STOP, *args))
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK)
        self.uc.reg_write(x86.UC_X86_REG_FPTAG, 0xFFFF)
        self.uc.emu_start(self.code + ticker.LABELS[name], STOP, count=5_000_000)
        self.assertEqual(self.reg("EIP"), STOP)
        self.assertEqual(self.reg("ESP"), STACK + 4 + 4 * len(args), name)
        return self.reg("EAX")

    def frames(self, n=1, dt=1 / 60):
        out = []
        for _ in range(n):
            self.call("game_update", struct.unpack("<I", struct.pack("<f", dt))[0])
            before = self.floats(WINDOW, 8)
            self.words.clear()
            self.call("game_draw")
            during = self.floats(WINDOW, 8)
            self.assertEqual(self.call("game_after"), self.flags["menu"])
            self.assertEqual(self.floats(WINDOW, 8), before)               # the scorebar's camera is as it was
            out.append((self.lift, before[1] - during[1], list(self.words)))
        return out

    def start(self):
        self.plays(7)
        for at in (SET, PLAY, WHISTLE, CALL):
            self.put(0xE602B8, at)
            self.frames()
        self.put(0xE602B8, LINE)
        return self.frames(21)

    def test_nothing_before_eight_plays_or_without_a_league(self):
        self.plays(7)
        self.assertEqual(self.frames(5)[-1], (0, 0, []))
        for va, v in ((0xE576A0, 0), (0xE576A0, 1), (0xE5FF80, 4), (0xE5FF80, 5), (0xE602C4, 0)):     # no league; an exhibition with one loaded; the coin toss
            self.setUp()
            self.put(va, v)
            self.assertEqual(self.start()[-1], (0, 0, []))

    def test_it_comes_in_the_first_quarter_of_a_franchise_game(self):
        """The original counts the week's games from the second quarter on; a franchise's week is known before."""
        self.put(0xE602C4, 1)
        self.put(0xBA3808, 0)
        self.assertEqual(self.start()[-1][0], 1)

    def test_it_glides_up_in_a_third_of_a_second_and_no_step_is_a_jump(self):
        way = self.start()
        self.assertEqual(way[-1][0], 1)
        self.assertAlmostEqual(way[-1][1], 480 * 45 / 960, places=3)      # 45 of 960 lines
        steps = [b[1] - a[1] for a, b in zip(way, way[1:])]
        self.assertTrue(all(0 <= s < 1.8 for s in steps), steps)
        self.assertLess(way[0][1], .3)
        self.assertIn("SCORES", way[-1][2])

    def test_it_waits_for_everything_else_on_the_picture(self):
        for name in ("replay", "menu", "card", "look", "challenge"):
            self.setUp()
            on = lambda v: self.put(0xBA5D98, v) if name == "challenge" else self.flags.update({name: v})
            on(1)
            self.assertEqual(self.start()[-1][0], 0, name)
            on(0)
            self.frames(21)
            self.assertEqual(self.lift, 1, name)
            on(1)                                                         # comes up while the strip is there: down, no jump
            way = self.frames(21)
            self.assertEqual(way[-1][0], 0)
            self.assertTrue(all(a[1] >= b[1] and a[1] - b[1] < 1.8 for a, b in zip(way, way[1:])), name)

    def test_it_comes_when_the_teams_walk_to_the_line_and_never_later(self):
        for at in (SET, PLAY, 15, WHISTLE, CALL):
            self.setUp()
            self.plays(7)
            for state in (SET, PLAY, WHISTLE, at):
                self.put(0xE602B8, state)
                self.frames(30)
                self.assertEqual(self.lift, 0, at)

    def test_nothing_moves_between_the_snap_and_the_whistle(self):
        self.start()
        self.put(0xE602B8, PLAY)
        for name in ("replay", "menu", "card", "look"):
            self.flags[name] = 1
            self.assertEqual({f[0] for f in self.frames(30)}, {1}, name)
            self.flags[name] = 0
        self.putf(CLOCK + 0x10, 90)
        self.put(0xE602C4, 4)
        self.assertEqual({f[0] for f in self.frames(30)}, {1})
        for _ in range(1500):                                             # the round ends during the play: it goes on telling
            (lift, _, words), = self.frames(1, .1)
            self.assertEqual(lift, 1)
        self.assertGreater(len(words), 1)
        self.put(0xE602B8, WHISTLE)
        self.assertEqual(self.frames(21)[-1][0], 0)

    def test_a_glide_that_has_begun_goes_to_its_end(self):
        self.start()
        self.flags["card"] = 1
        self.frames(8)
        self.put(0xE602B8, PLAY)
        self.flags["card"] = 0
        self.assertEqual(self.frames(21)[-1][0], 0)

    def test_the_words_stand_still_in_a_pause(self):
        self.start()
        self.put(0xE602B8, PLAY)
        self.frames(20, .1)
        at = self.uc.mem_read(self.state + 44, 4)
        self.put(0xA83A14, 1)
        self.frames(20, .1)
        self.assertEqual((self.lift, self.uc.mem_read(self.state + 44, 4)), (1, at))

    def scorebar(self, setting):
        """A model of the scorebar as it lies in memory: three pieces, the last one the mark in the corner."""
        model = MODEL
        if not any(a == model for a, *_ in self.uc.mem_regions()):
            self.uc.mem_map(model, 0x5000)
        self.uc.mem_write(model, bytes(0x5000))
        for at, v in ((0x60, 0x35525053), (0x64, 16512), (16512 + 16, 3), (16512 + 20, 0x4800), (0x4800 + 4, 1), (0x4810 + 8, 9),
                      (0x4820, 60), (0x482C, 0x4900), (0x4900, setting)):
            self.put(model + at, v)
        self.put(0xA95528, model + 256)
        return lambda: struct.unpack("<I", self.uc.mem_read(model + 0x4900, 4))[0], bytes(self.uc.mem_read(model, 0x5000))

    def test_the_corner_mark_is_away_as_long_as_the_strip_is_up(self):
        for setting in (0, 1, 2):                                         # by itself, Monday night, never
            self.setUp()
            mode, model = self.scorebar(setting)
            self.plays(7)
            self.assertEqual((self.lift, mode()), (0, setting))
            seen = set()
            self.again()
            for k in range(4000):                                         # up, a whole round, and down again
                self.put(0xE602B8, (LINE, SET, PLAY, PLAY, PLAY, WHISTLE)[k // 10 % 6])
                self.frames(1, .1)
                self.assertEqual(mode(), 2 if self.lift > 0 else setting)
                seen.add(self.lift > 0)
                if not self.lift:
                    break
            self.assertEqual(seen, {True, False})
            self.assertEqual(bytes(self.uc.mem_read(MODEL, 0x5000)), model)      # nothing else in the model is touched
            self.again()                                                  # up once more, and then the game is over
            self.assertEqual(mode(), 2)
            self.put(0xE602C4, 0)
            self.frames()
            self.assertEqual(mode(), setting)
        foreign = self.scorebar(0)[0]                                      # a scorebar that is not ours stays as it is
        self.put(MODEL + 0x64, 16508)
        self.put(0xE602C4, 3)
        self.again()
        self.assertEqual(foreign(), 0)

    def test_the_field_messages_are_told_how_high_the_scorebar_stands(self):
        from mod_editor.core import nfl2k5_caption_look as look
        self.assertNotEqual(self.uc.mem_read(look.T, 4), look._T[:4])     # the shipped game's own messages: nothing is written
        self.uc.mem_write(0xBD7FF0, b"\1\7\0\0")
        self.start()
        self.assertEqual((self.lift, bytes(self.uc.mem_read(0xBD7FF0, 4))), (1, b"\1\7\0\0"))
        self.setUp()
        self.uc.mem_write(look.T, look._T[:5])
        self.uc.mem_write(0xBD7FF0, b"\1\7\0\0")
        self.plays(8)
        self.put(0xE602B8, LINE)
        steps = set()
        for _ in range(25):
            (_lift, moved, _words), = self.frames()
            flag, up, *rest = self.uc.mem_read(0xBD7FF0, 4)
            self.assertEqual((flag, rest), (1, [0, 0]))
            self.assertAlmostEqual(up, moved, delta=.51)                  # the camera's window is 480 lines high
            steps.add(up)
        self.assertGreater(len(steps), 8)
        self.assertEqual(max(steps), 23)
        self.put(0xE602C4, 0)
        self.frames()
        self.assertEqual(self.uc.mem_read(0xBD7FF1, 1), b"\0")

    def test_never_late_in_a_half_or_in_overtime(self):
        for quarter, clock, there in ((1, 60, 1), (2, 121, 1), (2, 119, 0), (3, 60, 1), (4, 119, 0), (5, 400, 0), (6, 400, 0)):
            self.setUp()
            self.put(0xE602C4, quarter)
            self.putf(CLOCK + 0x10, clock)
            self.assertEqual(self.start()[-1][0], there, (quarter, clock))
            if there and quarter == 2:                                    # the two minutes begin: down before the next snap
                self.putf(CLOCK + 0x10, 118)
                self.assertEqual(self.frames(21)[-1][0], 0)

    def test_it_rests_for_eight_plays(self):
        self.start()
        self.round()
        self.plays(7)
        self.assertEqual(self.frames(21)[-1][0], 0)
        self.plays(1)
        self.assertEqual(self.frames(21)[-1][0], 1)

    def test_the_games_that_matter_come_first_and_nothing_unknown_is_told(self):
        self.start()
        told = self.round()
        order = [int(w[4:]) for w in told if w.startswith("Club")]
        # own division, own conference (one of them still runs), the others; game 2 isn't known, game 5 is his own
        self.assertEqual(order[:8], [1, 2, 10, 9, 28, 12, 21, 20])
        self.assertLess(told.index("Club9"), told.index("3RD"))
        self.assertLess(told.index("3RD"), told.index("Club12"))
        self.assertEqual(set(self.known), {(1, 2)})                       # the running game: as it stood after the 3rd quarter
        self.assertNotIn("13", told)
        self.assertNotIn("31", told)
        self.assertEqual(self.frames(30)[-1][0], 0)                       # not again at once

    def test_level_clubs_that_beat_each_other_in_a_circle_stand_as_the_game_sorts_them(self):
        """Nobody has played yet and the comparison goes round in circles: then the order hangs on the way of sorting. The
        game's own sort (0x2A7C40) runs beside it on the same clubs: each division, the four winners, the other twelve."""
        for w in range(self.TODAY + 1):
            for g in range(17):
                if self.uc.mem_read(self.cell(w, g), 1) == b"\3":
                    self.uc.mem_write(self.cell(w, g), b"\0")
        number = lambda club: (club - HEAP) // 0x200

        def ahead():
            a, b = number(self.reg("ECX")), number(self.reg("EDX"))
            return (b - a) % 5 in (1, 3) or (a % 5 == b % 5 and a < b)
        self.stub(0x2A7A40, ahead, 4)

        def by_the_game(clubs):
            self.uc.mem_write(HEAP + 0xE000, struct.pack(f"<{len(clubs)}I", *(HEAP + 0x200 * i for i in clubs)))
            self.uc.mem_write(HEAP + 0xD000, struct.pack("<I", STOP))
            for name, v in (("ESP", HEAP + 0xD000), ("ECX", HEAP + 0xE000), ("EDX", len(clubs))):
                self.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), v)
            self.uc.emu_start(0x2A7C40, STOP, count=1_000_000)
            return [number(v) for v in struct.unpack(f"<{len(clubs)}I", self.uc.mem_read(HEAP + 0xE000, 4 * len(clubs)))]
        divisions = [by_the_game(range(4 * d, 4 * d + 4)) for d in (3, 0, 1, 2)]
        winners = by_the_game([d[0] for d in divisions])
        order = winners + by_the_game([i for i in range(16) if i not in winners])
        self.assertNotEqual(divisions[1], sorted(divisions[1]))
        self.frames(200)
        state = bytes(self.uc.mem_read(self.state, ticker.STATE_SIZE))
        self.assertIn(bytes(order), state)
        self.assertIn(bytes(divisions[1]), state.replace(bytes(order), b""))         # his own division, as it stands by itself

    def test_the_record_counts_a_final_and_not_a_running_game(self):
        self.start()
        self.round()
        self.assertEqual(self.pairs["Club1"], {"1-5"})                    # won today
        self.assertEqual(self.pairs["Club2"], {"5-1"})                    # lost today
        self.assertEqual(self.pairs["Club10"], {"5-0"})                   # still at it

    def test_one_short_thing_follows_and_another_one_the_next_time(self):
        self.start()
        first = self.round()
        self.assertIn("NFC WEST", first)
        self.assertEqual(self.table, ["Club0", "Club2", "Club1", "Club3"])
        self.assertLessEqual(set(self.asked), {self.TODAY, self.TODAY + 1})       # ties are broken with games he knows about
        self.put(0xE3F068, 700)                                           # no injuries to tell
        self.again()
        second = self.round()
        self.assertIn("NEXT GAME", second)
        self.assertIn("BYE WEEK", second)
        self.assertIn("AT", second)
        self.assertIn("Club14", second)

    def test_injuries_the_own_men_and_only_big_ones_of_others(self):
        men = ((0, 60, 1, "OWNMAN"), (9, 91, 5, "STAR"), (9, 91, 2, "SOONBACK"), (12, 70, 9, "BACKUP"))
        rated = {}
        for k, (club, rating, weeks, name) in enumerate(men):
            man, text = HEAP + 0x8000 + 0x100 * k, HEAP + 0x9000 + 0x40 * k
            self.uc.mem_write(text, (name + "\0").encode("utf-16le"))
            self.put(man + 0x10, text)
            self.put(man + 0x14, text)
            self.put(man + 0x20, 1 << 31 | weeks << 22)
            self.uc.mem_write(0xE3F070 + 12 * k, struct.pack("<3I", 10 | 1 << 31, man, HEAP + 0x200 * club))
            rated[man] = rating
            if club == 0:                                                 # the own men are read from the roster
                self.put(HEAP, man)
                self.uc.mem_write(HEAP + 0x11C, b"\1")
        # two days later the star goes on injured reserve: a second row for the same man
        self.uc.mem_write(0xE3F070 + 12 * len(men), struct.pack("<3I", 12 | 1 << 31, HEAP + 0x8100, HEAP + 0x200 * 9))
        self.put(0xE3F06C, len(men) + 1)
        self.stub(0x246D90, lambda: rated[self.reg("ECX")])
        self.stub(0x247110, lambda: 0)
        self.stub(0xE66F0, lambda: 0xE6A2F8)
        self.start()
        self.round()                                                      # the scores and the division
        self.again()
        told = self.round()
        self.assertIn("INJURIES", told)
        self.assertIn("OWNMAN", told)
        self.assertIn("STAR", told)
        self.assertEqual(self.at_once["STAR"], self.at_once["OWNMAN"], "one line for one man")
        self.assertNotIn("SOONBACK", told)
        self.assertNotIn("BACKUP", told)

    def test_an_own_man_who_is_gone_while_his_line_runs(self):       # the strip keeps his place and not him: 12/25, MyCareer
        man, text = HEAP + 0x8000, HEAP + 0x9000
        self.uc.mem_write(text, "OWNMAN\0".encode("utf-16le"))
        self.put(man + 0x10, text), self.put(man + 0x14, text)
        self.put(man + 0x20, 1 << 31 | 1 << 22)
        self.put(HEAP, man)
        self.uc.mem_write(HEAP + 0x11C, b"\1")
        self.stub(0x247110, lambda: 0)
        self.stub(0xE66F0, lambda: 0xE6A2F8)
        self.start()
        self.round()
        self.again()
        for _ in range(600):
            if "OWNMAN" in self.frames(1, .1)[0][2]:
                break
        else:
            self.fail("he was never named")
        self.put(HEAP, 0)
        self.uc.mem_write(HEAP + 0x11C, b"\0")
        self.assertNotIn("OWNMAN", self.frames(1, .1)[0][2])

    def week(self, games, flags=None, number=0):
        """MyNFL goes on with the week (the program's own 0xC84A0 up to the start of a game; only the playing of one game is cut
        off). Returns the games in the order they are played, by home club, and the number his game is started with."""
        self.played, self.menus, self.starts = [], set(), []
        def one():
            w, g = self.reg("ECX"), self.reg("EDX")
            self.assertEqual(w, self.TODAY)
            self.put(0xE576BC, g)                                         # as the program does it
            self.put(0xE576A8, 1)
            self.menus.add(self.arg(1))
            at = self.cell(w, g)
            if g == self.fails:
                return 0
            if self.uc.mem_read(at, 1)[0] != 3:
                self.played.append(self.uc.mem_read(at + 1, 1)[0])
                self.uc.mem_write(at, b"\3")
            return 1
        if not self.cut:
            self.stub(0xC7A20, one, 4)
            self.stub(0xC6060, lambda: 0)
            self.stub(0xC73B0, lambda: self.starts.append(self.uc.mem_read(0xE576BC, 1)[0]) or 1, 4)
            self.cut = True
        self.put(0xE576AC, 32)                                            # clubs in the league
        self.put(0xE576A8, 0)
        self.put(0xE576BC, number)
        for g in range(17):
            c = games[g] if g < len(games) else None
            self.uc.mem_write(self.cell(self.TODAY, g), bytes([c[6] if len(c) > 6 else 0, c[4], c[5], c[0], c[1], 26, c[2], c[3]]) if c else b"\7" + bytes(7))
            self.uc.mem_write(0xE57954 + (self.TODAY * 17 + g) * 2, bytes([1, 1]) if not flags else bytes(flags[g] if g < len(flags) else (0, 0)))
        keep = lambda: [bytes(self.uc.mem_read(0xE57C40 + 8 * k + 1, 7)) for k in range(22 * 17)] + [bytes(self.uc.mem_read(0xE57954, 22 * 17 * 2))]
        before = keep()
        self.uc.reg_write(x86.UC_X86_REG_ECX, 1)
        self.uc.reg_write(x86.UC_X86_REG_EDX, 0x3017000)                  # the menu
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK)
        self.put(STACK, STOP)
        self.uc.emu_start(0xC84A0, STOP, count=2_000_000)
        self.assertEqual(self.uc.reg_read(x86.UC_X86_REG_EIP), STOP)
        self.assertEqual(before, keep())                                  # the saved schedule: only what is played changes
        self.assertLessEqual(self.menus, {0x3017000})
        return self.played, self.starts

    fails, cut = None, False
    WEEK = [(9, 10, 8, 35, 20, 21), (9, 13, 1, 0, 9, 10), (9, 13, 4, 25, 0, 1), (9, 13, 4, 5, 4, 5), (9, 13, 4, 25, 6, 7), (9, 13, 8, 20, 8, 11),
            (9, 14, 8, 15, 12, 13), (9, 13, 9, 30, 16, 17), (9, 9, 8, 20, 14, 15)]

    def test_games_behind_his_that_kick_off_no_later_are_played_before_it(self):
        self.assertEqual(self.week(self.WEEK), ([20, 9, 4, 6, 16], [2]))  # 8:20 and Monday stay open; 14's is the last number, which closes the week
        self.assertEqual(self.week([(*g, 3) if g[4] in (20, 9, 4, 6) else g for g in self.WEEK], number=2), ([16], [2]))       # he comes back to it
        behind = [(*g, 3) if g[4] in (20, 9, 4, 6, 16, 0) else g for g in self.WEEK]
        self.assertEqual(self.week(behind, number=3)[0], [8, 12, 14])     # after his game the rest, each game once, the last number last

    def test_what_stays_as_it_was(self):
        self.assertEqual(self.week([self.WEEK[2], *self.WEEK[3:]]), ([], [0]))                  # his is the first of the list
        flags = [(1, 1)] * len(self.WEEK)
        flags[2] = (0, 1)                                                 # his game is simulated: the whole week in its own order
        self.assertEqual(self.week(self.WEEK, flags)[0], [20, 9, 0, 4, 6, 8, 12, 16, 14])
        self.put(0xE5775C + 4 * 6, 1)                                     # a second person's game of the same minute waits for him
        self.assertEqual(self.week(self.WEEK), ([20, 9, 4, 16], [2]))
        self.put(0xE5775C + 4 * 6, 0)
        self.fails = 7                                                    # broken off in a game: his number stands all the same
        self.assertEqual(self.week(self.WEEK), ([20, 9, 4, 6], [2]))
        self.fails = None
        for stage in (7, 9):
            self.put(0xE576A4, stage)
            self.assertEqual(self.week(self.WEEK), ([20, 9], [2]))

    def test_jumping_into_his_game_from_gamecast_leaves_the_week_as_the_program_does(self):
        """Hotfix 81.1 (adon 12/29, allanaustin5475 12/30): the jump into his game from GameCast (0xEBC2F) runs the same 0xC84A0.
        His game is under way in the program's one simulation then; another game played there would be the one he is put into."""
        menus = 0x3017000                                                 # the list of open pages: +0x100 how many, page k at +8k
        def pages(*descriptors):
            self.uc.mem_write(menus, bytes(0x108))
            for k, page in enumerate(descriptors, 1):
                self.put(menus + 8 * k, page)
            self.put(menus + 0x100, len(descriptors))
        try:
            for under in ((0x51C460,), (0x51A000, 0x51C460), (0x51C460, 0x4F6410)):     # GameCast's page on top or below a question
                pages(*under)
                self.assertEqual(self.week(self.WEEK), ([20, 9], [2]))   # only what the program itself plays before his game
            for week_page in ((0x51A000,), (0x51A000, 0x51B908), ()):       # the week's own Play: the games of his minute go first
                pages(*week_page)
                self.assertEqual(self.week(self.WEEK), ([20, 9, 4, 6, 16], [2]))
            pages(0x51A000)
            self.put(menus + 0x100, 0xFFFFFFFF)                           # a count the game never keeps (at most 32): read no further
            self.uc.mem_write(menus + 0x108, struct.pack("<I", 0x51C460))
            self.assertEqual(self.week(self.WEEK)[0], [20, 9, 4, 6, 16])
        finally:
            self.uc.mem_write(menus, bytes(0x108))

    def test_a_morning_game_is_over_when_the_early_games_begin(self):
        self.uc.mem_write(self.cell(self.TODAY, 5) + 3, bytes([10, 4, 26, 1, 0]))
        self.uc.mem_write(self.cell(self.TODAY, 1) + 3, bytes([10, 4, 26, 9, 30]))
        self.start()
        told = self.round()
        self.assertIn("31", told)                                                 # its final score, not the one of a quarter
        self.assertNotIn("3RD", told)

    def test_the_marks_come_from_the_file_a_game_has_open(self):
        self.start()
        self.frames(200, .1)
        self.assertEqual({name for name, _ in self.marks}, {"MINI"})
        self.assertIn("logo_s01_0", {name for _, name in self.marks})


if __name__ == "__main__":
    unittest.main()
