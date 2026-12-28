"""b81 rain and snow: the installed code run on the stock executable in an emulated processor (no game, no picture)."""
import dataclasses
from pathlib import Path
import struct
import unittest
from unittest import mock

from mod_editor.core import mod_build, nfl2k5_memory_budget as budget, nfl2k5_rain_snow as weather, nfl2k5_rain_snow_code as blob, nfl2k5_snow_ground as ground, nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_bump_strength import _sections
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import XBE, retail_bytes

try:
    import unicorn as uc
    from unicorn import x86_const as x86
except ImportError:
    uc = None

PRECIP, TEMP, TIME, RNG = 0xE5FFAC, 0xE5FFA4, 0xE60184, 0xE5FCA0
PROGRAM_CELL, TEXTURE, CAMERA = 0xA6C7C4, 0xB24800, 0xA6AFB4
HEAP, STACK, STOP, CAM = 0x2000000, 0x300F000, 0x3000000, 0x3001000


class Machine:
    """Allocation, the wait for the graphics chip and the draw call are stood in for; everything else is the real code."""

    def __init__(self, payload, precip=0.8, temp=60.0, memory=True):
        self.uc = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        self.uc.mem_map(0x10000, 0x1800000 - 0x10000)
        self.uc.mem_map(HEAP, 0x400000)
        self.uc.mem_map(STOP, 0x10000)
        for s in _sections(payload):
            self.uc.mem_write(s.virtual_address, bytes(payload[s.raw_offset:s.raw_offset + s.raw_size]))
        self.uc.reg_write(x86.UC_X86_REG_CR4, self.uc.reg_read(x86.UC_X86_REG_CR4) | 0x600)
        self.heap, self.draws, self.stock = HEAP, [], []
        for at in (0x48700, 0x3C9BA0, 0x3C8B00, 0x48870, 0x52970, 0x52A50, 0x54146, 0x52A86):
            self.uc.hook_add(uc.UC_HOOK_CODE, self._stand_in, memory, at, at)
        self.put(PRECIP, "f", precip), self.put(TEMP, "f", temp), self.put(TIME, "I", 2)
        self.put(0xB24820, "f", 200.0), self.put(0xB24828, "f", 80.0)
        for head in (0xA6C6E8, 0xA6C708):
            self.put(head, "II", head, head)
        self.uc.mem_write(0xB24780, bytes(self.uc.mem_read(0x4E60C0, 0x80)))
        self.put(TEXTURE, "I", 0x1234560), self.put(CAMERA, "I", CAM)
        view = struct.pack("<16f", 0.9, 0, 0, 0, 0, -1.6, 0, 0, 320 * 0.001, 240 * 0.001, 1, 0.001, 0, 1000, -20, 3)
        self.uc.mem_write(CAM + 0xF0, view), self.uc.mem_write(CAM + 0x170, view)
        self.put(CAM + 0x80, "4f", 0, 700, -2600, 1), self.put(CAM + 0x230, "8f", 0, 0, 0, 0, 640, 480, 0, 0)

    def put(self, at, form, *values):
        self.uc.mem_write(at, struct.pack("<" + form, *values))

    def word(self, at):
        return struct.unpack("<I", self.uc.mem_read(at, 4))[0]

    def random(self):
        """The game's own generator (two places and 55 numbers) with something in it."""
        self.uc.mem_write(RNG, struct.pack("<2I55Q", 54, 23, *(pow(3, 1000 + i, 1 << 64) for i in range(55))))

    def drawn(self):
        return bytes(self.uc.mem_read(RNG, 8 + 8 * 55))

    def _stand_in(self, u, at, _size, memory):
        sp = u.reg_read(x86.UC_X86_REG_ESP)
        pop, eax = 4, 0
        if at == 0x48700:
            size = u.reg_read(x86.UC_X86_REG_EDX)
            eax, self.heap = (self.heap, self.heap + ((size + 127) & ~127)) if memory else (0, self.heap)
        elif at == 0x3C9BA0:
            mesh = u.reg_read(x86.UC_X86_REG_ECX)
            start, end = self.word(mesh + 0x20), self.word(mesh + 0x24)
            self.draws.append((self.word(PROGRAM_CELL), struct.unpack(f"<{(end - start) // 4}I", u.mem_read(start, end - start))))
            pop = 8
        elif at in (0x54146, 0x52A86):         # the stock routine goes on: undo its three first instructions
            self.stock.append(at)
            sp = u.reg_read(x86.UC_X86_REG_EBP)
            u.reg_write(x86.UC_X86_REG_EBP, self.word(sp))
            sp, pop = sp + 4, 12 if at == 0x54146 else 4   # ret 8 (move), ret (draw)
        elif at in (0x52970, 0x52A50):
            self.stock.append(at)
        u.reg_write(x86.UC_X86_REG_EIP, self.word(sp))
        u.reg_write(x86.UC_X86_REG_ESP, sp + pop)
        u.reg_write(x86.UC_X86_REG_EAX, eax)

    def call(self, at, *args):
        """Call like the game does; EBX, ESI, EDI and EBP must come back.  Returns how far the stack moved."""
        self.uc.mem_write(STACK, struct.pack("<I", STOP) + b"".join(args))
        keep = (x86.UC_X86_REG_EBX, x86.UC_X86_REG_ESI, x86.UC_X86_REG_EDI, x86.UC_X86_REG_EBP)
        for i, reg in enumerate(keep):
            self.uc.reg_write(reg, 0x3004000 + 16 * i)
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK)
        self.uc.emu_start(at, STOP, 0, 400_000_000)
        assert self.uc.reg_read(x86.UC_X86_REG_EIP) == STOP
        assert [self.uc.reg_read(r) for r in keep] == [0x3004000 + 16 * i for i in range(4)], "registers changed"
        return self.uc.reg_read(x86.UC_X86_REG_ESP) - STACK

    def site(self, at):
        """Where the five-byte call or jump at this address goes."""
        return (at + 5 + struct.unpack("<i", self.uc.mem_read(at + 1, 4))[0]) & 0xFFFFFFFF

    def build(self):
        return self.call(self.site(0x5411C))

    def move(self, dt):
        return self.call(0x54140, struct.pack("<fI", dt, 0))

    def draw(self):
        return self.call(0x52A80)

    def drop(self):
        return self.call(self.site(0x5354C))


class StockMachine(Machine):
    """The stock weather runs too, for a comparison with it."""

    def _stand_in(self, u, at, size, memory):
        if at in (0x52970, 0x52A50, 0x54146, 0x52A86):
            self.stock.append(at)
        else:
            super()._stand_in(u, at, size, memory)


@unittest.skipUnless(XBE.exists(), "needs the retail executable")
class RainSnowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.new, cls.receipt = weather.apply(cls.retail)
        cls.state = int(cls.receipt["state_va"], 16)

    def test_installs_once_and_only_where_it_says(self):
        self.assertEqual((weather.status(self.retail), weather.status(self.new)), ("retail", "applied"))
        again, receipt = weather.apply(self.new)
        self.assertEqual((again, receipt["changed_bytes"]), (self.new, 0))
        spaced, _ = space.apply(self.retail, weather.REQUESTS, scaleout=True)
        a, b = XbeImage(spaced), XbeImage(self.new)
        for s in _sections(self.retail):       # every stock section but the four hooks is untouched
            old, new = bytearray(a.read(s.virtual_address, s.raw_size)), bytearray(b.read(s.virtual_address, s.raw_size))
            for _label, va, stock, _name, _op in weather.HOOKS:
                if s.virtual_address <= va < s.virtual_address + s.raw_size:
                    at = va - s.virtual_address
                    self.assertEqual(old[at:at + len(stock)], stock)
                    self.assertNotEqual(new[at:at + len(stock)], stock)
                    new[at:at + len(stock)] = stock
            self.assertEqual(old, new, hex(s.virtual_address))

    def test_state_shares_no_page_with_code_and_starts_empty(self):
        code, tables = int(self.receipt["code_va"], 16), int(self.receipt["tables_va"], 16)
        pages = {p for va, size in ((code, weather.CODE_SIZE), (tables, weather.TABLES_SIZE)) for p in range(va >> 12, ((va + size - 1) >> 12) + 1)}
        self.assertFalse(pages & {self.state >> 12, (self.state + weather.STATE_SIZE - 1) >> 12})
        self.assertEqual(XbeImage(self.new).read(self.state, weather.STATE_SIZE), bytes(weather.STATE_SIZE))

    def test_addresses_move_with_the_allocation(self):
        """Every address in the code and tables belongs to one of our three blocks or to the game itself."""
        a, b = weather.contents(0x1100000, 0x1200000, 0x1300000), weather.contents(0x1110000, 0x1230000, 0x1370000)
        moved = {"code": 0x10000, "tables": 0x30000, "state": 0x70000}
        for part, at, target, relative in blob.FIXUPS:
            self.assertFalse(relative)
            old, new = struct.unpack_from("<I", a[part], at)[0], struct.unpack_from("<I", b[part], at)[0]
            self.assertEqual((new - old) & 0xFFFFFFFF, moved[target])
        spots = {(part, at + i) for part, at, _t, _r in blob.FIXUPS for i in range(4)}
        for part in (0, 1):
            self.assertEqual([i for i in range(len(a[part])) if a[part][i] != b[part][i] and (part, i) not in spots], [])

    def test_refuses_a_changed_weather_routine(self):
        s = next(s for s in _sections(self.retail) if s.virtual_address <= 0x53000 < s.virtual_address + s.raw_size)
        for at in (0x53000, 0x54140):
            other = bytearray(self.retail)
            other[s.raw_offset + at - s.virtual_address] ^= 0xFF
            self.assertEqual(weather.status(bytes(other)), "foreign")
            with self.assertRaises(ValueError):
                weather.apply(bytes(other))

    @unittest.skipUnless(uc, "needs unicorn")
    def test_rain_and_snow_draw_and_put_everything_back(self):
        for temp in (60.0, 28.0):
            m = Machine(self.new, temp=temp)
            m.put(PROGRAM_CELL, "I", 0xA6C540)
            rng = bytes(m.uc.mem_read(RNG, 0x100))
            self.assertEqual(m.build(), 4)
            self.assertLess(m.heap - HEAP, 90 * 1024)
            for _ in range(30):
                self.assertEqual(m.move(1 / 60), 12)
            self.assertEqual(m.draw(), 4)
            self.assertIn(len(m.draws), (5, 6))
            self.assertEqual({cell for cell, _ in m.draws}, {self.state + 0x70}, "drawn with the new program")
            self.assertEqual(m.word(PROGRAM_CELL), 0xA6C540, "the game's own program is back")
            self.assertEqual(bytes(m.uc.mem_read(RNG, 0x100)), rng, "the game's random numbers are untouched")
            self.assertEqual(m.stock, [])
            m.drop()
            self.assertEqual((m.stock, m.word(self.state + 0x64)), ([0x52A50], 0))

    @unittest.skipUnless(uc, "needs unicorn")
    def test_the_game_draws_the_same_random_numbers_as_with_the_stock_weather(self):
        """Plays use the same generator: after loading, live weather and a replay it must stand where it always stood."""
        for temp in (60.0, 28.0):
            seen = []
            for payload in (self.retail, self.new):
                m, states = StockMachine(payload, precip=0.3, temp=temp), []
                m.random()
                for i in range(0x320):
                    m.put(0xB24960 + 4 * i, "f", i * 0.37 % 1.0)
                m.build(), m.call(0x53C90), m.call(0x52CB0)       # the three steps of the stock loader
                states.append(m.drawn())
                for _ in range(40):
                    m.call(0x54600, struct.pack("<f", 1 / 30))    # the whole weather update of a live frame
                for _ in range(10):
                    m.call(0x54140, struct.pack("<fI", -1 / 30, 1))
                states.append(m.drawn())
                self.assertEqual(bool(m.stock), payload is self.retail)
                seen.append(states)
            self.assertEqual(seen[0], seen[1])

    def test_code_and_tables_may_lie_on_both_sides_of_the_state(self):
        """The code still fits below the state's page and the tables do not (review of 12/22): fine, no page is shared."""
        va, tables, state = (int(self.receipt[k], 16) for k in ("code_va", "tables_va", "state_va"))
        for vas, fine in (((0x1549000, 0x1551000, 0x1550000), True), ((0x1549000, 0x154A000, 0x1549E00), False),
                          ((0x1549000, 0x154A000, 0x154A800), False), ((va, tables, state), True)):
            self.assertEqual(weather.pages_apart(*vas), fine, [hex(v) for v in vas])

    @unittest.skipUnless(uc, "needs unicorn")
    def test_no_more_work_than_the_stock_weather(self):
        """Corners times program steps at full strength; the stock blocks have 40000 and 80000 corners of 13 steps."""
        for temp, stock in ((60.0, 40000 * 13), (28.0, 80000 * 13)):
            m = Machine(self.new, precip=1.0, temp=temp)
            m.build(), m.move(1 / 60), m.draw()
            corners = 0
            for _cell, words in m.draws:
                self.assertEqual((words[:2], words[-2:]), ((0x417FC, 5), (0x417FC, 0)), "separate triangles, closed")
                at = 0
                for command, piece in zip(words[2:-2:2], words[3:-2:2]):
                    self.assertEqual((command, piece & 0xFFFFFF), (0x41810, at))
                    at += (piece >> 24) + 1
                self.assertEqual(at % 3, 0)
                corners += at
            self.assertLessEqual(corners * m.word(self.state + 0x70 + 20), stock)

    @unittest.skipUnless(uc, "needs unicorn")
    def test_dry_game_and_no_memory_keep_the_stock_weather(self):
        for options in (dict(precip=0.0), dict(memory=False)):
            m = Machine(self.new, **options)
            m.build(), m.move(1 / 60), m.draw()
            self.assertEqual((m.stock, m.draws), ([0x52970, 0x54146, 0x52A86], []), options)

    @unittest.skipUnless(uc, "needs unicorn")
    def test_pause_holds_and_rewind_returns(self):
        m = Machine(self.new, temp=28.0)
        m.build()
        place = lambda: struct.unpack("<24f", m.uc.mem_read(self.state, 96))
        for _ in range(20):
            m.move(1 / 60)
        first = place()
        m.move(0.0)
        self.assertEqual(place(), first)
        for _ in range(40):
            m.move(1 / 60)
        self.assertNotEqual(place(), first)
        for _ in range(40):
            m.move(-1 / 60)
        for a, b in zip(place(), first):
            self.assertAlmostEqual(a, b, delta=0.2)

    def test_option(self):
        self.assertFalse(mod_build.BuildPlan("s", "t").rain_snow)
        on = {name for name, preset in mod_build.PRESETS.items() if preset["rain_snow"]}
        self.assertEqual(on, {"softdrink_advanced", "softdrink_experimental"})
        plan = mod_build.BuildPlan("s", "t", console_memory=64)
        self.assertFalse(mod_build.apply_preset(plan, "softdrink_experimental").rain_snow)
        receipt = {"steps": [], "result": {}}
        with self.assertRaisesRegex(ValueError, "128 MB"):
            mod_build._apply_rain_snow(dataclasses.replace(plan, rain_snow=True), Path("t.iso"), receipt, lambda *_: None)
        with mock.patch.object(mod_build, "_xbe_bytes", return_value=self.retail):
            mod_build._apply_rain_snow(plan, Path("t.iso"), receipt, lambda *_: None)
            mod_build._apply_snow_ground(plan, Path("t.iso"), receipt, lambda *_: None)
        self.assertEqual(receipt, {"steps": [], "result": {}})
        with mock.patch.object(mod_build, "_xbe_bytes", return_value=self.new), self.assertRaisesRegex(ValueError, "original game disc"):
            mod_build._apply_rain_snow(plan, Path("t.iso"), receipt, lambda *_: None)     # a source that already has it
        self.assertEqual(sum(size for _o, kind, size, _a in weather.REQUESTS if kind == "code"), budget.BUILD_OWNER_BYTES["rain_snow"][0])
        self.assertIn("rain_snow", budget.REQUIRES_128)


TEX, PIXELS, CLOCK, TEXELS = 0x2100000, 0x2101000, 0x2180000, 131072


@unittest.skipUnless(XBE.exists(), "needs the retail executable")
class SnowGroundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.new, cls.receipt = ground.apply(cls.retail)

    def test_installs_once_and_only_where_it_says(self):
        self.assertEqual((ground.status(self.retail), ground.status(self.new)), ("retail", "applied"))
        self.assertEqual(ground.apply(self.new)[0], self.new)
        both, _ = ground.apply(weather.apply(self.retail)[0])
        self.assertEqual((ground.status(both), weather.status(both)), ("applied", "applied"))
        a, b = XbeImage(space.apply(self.retail, ground.REQUESTS, scaleout=True)[0]), XbeImage(self.new)
        for s in _sections(self.retail):
            old, new = bytearray(a.read(s.virtual_address, s.raw_size)), bytearray(b.read(s.virtual_address, s.raw_size))
            for _label, va, stock, *_rest in ground.HOOKS:
                if s.virtual_address <= va < s.virtual_address + s.raw_size:
                    new[va - s.virtual_address:va - s.virtual_address + len(stock)] = stock
            at = ground.SWEEP_VA - s.virtual_address
            if 0 <= at < s.raw_size:
                size = 8 * (ground.LINES + ground.NUMBERS)
                self.assertEqual(new[at:at + size], ground.sweep_table(bytes(old[at:at + size])))
                new[at:at + size] = old[at:at + size]
            self.assertEqual(old, new, hex(s.virtual_address))

    def game(self, precip, payload=None):
        m = Machine(payload or self.new, precip=precip, temp=28.0)
        m.random()
        m.uc.reg_write(x86.UC_X86_REG_FPCW, 0x27F)
        m.put(0xA873F0, "I", TEX), m.put(TEX, "4I", 0, PIXELS, PIXELS + TEXELS, 0x08910B29)
        m.put(0xA87330, "I", 1), m.put(0xA87354, "I", 1), m.put(0xA87360, "3I", 0x1A803, 0xA3, 0xF02E)
        m.put(0xA8735C, "f", 2097152 / (1800 - 1080 * precip))        # flakes per second, as the stock loader sets it
        m.put(0xE6028C, "I", CLOCK), self.clock(m, 1, 900.0)
        m.uc.mem_write(PIXELS, bytes([9]) * TEXELS), m.call(0x9BE70)
        lines = self.depth(m) <= 5                         # at least about half cleared by the crew
        m.uc.reg_write(x86.UC_X86_REG_ECX, TEX), m.uc.reg_write(x86.UC_X86_REG_EDX, 6)
        m.call(m.site(0x9C590)), m.call(0x9BE70)          # the stock code shovels the lines after the fill
        return m, lines

    @staticmethod
    def clock(m, period, left, length=900.0):
        m.put(0xE602B0, "f", length), m.put(0xE602C4, "I", period), m.put(CLOCK + 0x10, "f", left)

    @staticmethod
    def depth(m):
        import numpy as np
        return np.frombuffer(bytes(m.uc.mem_read(PIXELS, TEXELS)), np.uint8).copy()

    def step(self, m, times=1, dt=0.05):
        for _ in range(times):
            self.assertEqual(m.call(0x9CAF0, struct.pack("<f", dt)), 8)

    @unittest.skipUnless(uc, "needs unicorn")
    def test_a_whole_game(self):
        import numpy as np
        for precip, end in ((0.2, 8.0), (1.0, 11.0)):
            m, lines = self.game(precip)
            cleared = self.depth(m)[lines]
            self.assertLess(cleared.mean(), 1.5)
            means = [self.depth(m)[~lines].mean()]
            for period in (1, 2, 3, 4):
                for left in (600.0, 300.0, 0.0):
                    self.clock(m, period, left)
                    self.step(m, 220)
                    self.assertTrue((self.depth(m)[lines] == cleared).all(), "no flake stays on yard lines, hash rows, numbers, side lines")
                means.append(self.depth(m)[~lines].mean())
            self.assertTrue(3.3 <= means[0] <= 5.5, means)
            self.assertEqual(means, sorted(means))
            last = self.depth(m)
            self.assertAlmostEqual(float(np.median(last[~lines])), end, delta=0.8)
            self.assertLessEqual(last.max(), 13, "never the solid white levels")
            self.assertLess(last[lines].mean(), 0.45 * last[~lines].mean(), "the lines stay readable")
            self.clock(m, 5, 600.0), self.step(m, 50)
            self.assertTrue((self.depth(m) == last).all(), "overtime keeps the last depth")
            self.clock(m, 1, 900.0), self.step(m)
            self.assertAlmostEqual(self.depth(m)[~lines].mean(), means[0], delta=0.1, msg="the next game starts with a dusting")

    @unittest.skipUnless(uc, "needs unicorn")
    def test_plays_get_the_same_random_numbers_as_with_the_stock_snow(self):
        seen = []
        for payload in (self.retail, self.new):
            m, _lines = self.game(0.8, payload)
            start = m.drawn()
            self.clock(m, 2, 400.0)
            for dt in (1 / 60, 0.0, 0.05, 1 / 30) * 5:
                self.step(m, dt=dt)
            self.assertNotEqual(m.drawn(), start)
            seen.append(m.drawn())
        self.assertEqual(seen[0], seen[1])

    @unittest.skipUnless(uc, "needs unicorn")
    def test_a_pause_adds_no_flake_that_was_still_due(self):
        m, _lines = self.game(0.8)
        self.clock(m, 3, 400.0), self.step(m, 5)
        before = self.depth(m)
        self.step(m, 30, dt=0.0)
        self.assertTrue((self.depth(m) == before).all())
        self.step(m)
        self.assertFalse((self.depth(m) == before).all())

    @unittest.skipUnless(uc, "needs unicorn")
    def test_quarter_length_does_not_matter_and_a_stopped_clock_adds_nothing(self):
        seen = []
        for length in (60.0, 900.0):
            m, lines = self.game(0.8)
            for period, left in ((1, 0.5), (1, 0.0), (2, 0.5)):
                self.clock(m, period, left * length, length), self.step(m, 340)
            seen.append(self.depth(m))
            self.step(m, 50)
            self.assertTrue((self.depth(m) == seen[-1]).all())
        self.assertTrue((seen[0] == seen[1]).all())

    @unittest.skipUnless(uc, "needs unicorn")
    def test_tracks_fill_again(self):
        m, lines = self.game(0.8)
        self.clock(m, 2, 900.0), self.step(m, 700)
        snow = self.depth(m)
        spot = [i for i in range(5000, 5200) if not lines[i]]
        for i in spot:
            m.uc.mem_write(PIXELS + i, bytes([max(0, snow[i] - 2)]))
        self.clock(m, 2, 0.0), self.step(m, 700)
        self.assertGreater(self.depth(m)[spot].mean(), snow[spot].mean())

    def test_option(self):
        self.assertFalse(mod_build.BuildPlan("s", "t").snow_ground)
        self.assertEqual({name for name, preset in mod_build.PRESETS.items() if preset["snow_ground"]},
                         {"softdrink_advanced", "softdrink_experimental"})
        self.assertEqual(budget.BUILD_OWNER_BYTES["snow_ground"][0], ground.CODE_SIZE)


if __name__ == "__main__":
    unittest.main()
