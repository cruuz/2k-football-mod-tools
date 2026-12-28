"""MyPlayer sees the kick meter (b82). 2004 draws it only when a person runs one of the two teams (the words at +0x30), and in a
career neither word is set: he kicked blind. A kicker with a controller is now asked for his own layout alone (14 = he aims).

Native (Unicorn, pinned USA XBE): the whole routine 0xBA8F0 before and after, with its replay test answered. No match or display."""
from pathlib import Path
import itertools
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

ROUTINE, REPLAY = 0xBA8F0, 0x63810
READY, METER, PORT = 0xB72690, 0xB72694, 0xB726E0
HOME, AWAY, LAYOUT = 0xE5FC50, 0xE5FC90, 0xA9B960
STACK, BACK, AIMS = 0x4000000, 0x4001000, 14


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class KickMeterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.image = XbeImage(cls.retail)
        cls.code = cls.image.section(0x20000)
        cls.machines = {patched: cls.machine(patched) for patched in (False, True)}

    @classmethod
    def machine(cls, patched):
        import unicorn as u
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(0x10000, 0x1500000)
        uc.mem_map(STACK, 0x10000)
        uc.mem_write(cls.code.start, cls.image.read(cls.code.start, cls.code.raw_size))
        _, va, before, after = mode.kick_meter_site()
        assert bytes(uc.mem_read(va, len(before))) == before
        if patched:
            uc.mem_write(va, after)
        uc.mem_write(REPLAY, b'\xa1' + struct.pack('<I', STACK) + b'\xc3')         # the replay test answers what STACK holds
        return uc

    def drawn(self, patched, *, port, layout, teams=(0, 0), ready=1, meter=1, replay=0):
        import unicorn.x86_const as x
        uc = self.machines[patched]
        put = lambda va, value: uc.mem_write(va, struct.pack('<I', value & 0xFFFFFFFF))
        for at, value in ((STACK, replay), (READY, ready), (METER, meter), (PORT, port), (HOME, teams[0]), (AWAY, teams[1]),
                          (STACK + 0x8000, BACK)):
            put(at, value)
        for i in range(4):
            put(LAYOUT + 0x2C * i, layout if i == port else 0)
        saved = (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP)
        for i, reg in enumerate(saved):
            uc.reg_write(reg, 0x1111 * (i + 1))
        uc.reg_write(x.UC_X86_REG_ESP, STACK + 0x8000)
        uc.emu_start(ROUTINE, BACK, count=200)
        self.assertEqual((uc.reg_read(x.UC_X86_REG_EIP), uc.reg_read(x.UC_X86_REG_ESP)), (BACK, STACK + 0x8004))
        self.assertEqual([uc.reg_read(reg) for reg in saved], [0x1111 * (i + 1) for i in range(4)])
        return uc.reg_read(x.UC_X86_REG_EAX)

    def test_his_kick_draws_the_meter(self):
        for port in range(4):
            self.assertEqual(self.drawn(False, port=port, layout=AIMS), 0)       # 2004: blind
            self.assertEqual(self.drawn(True, port=port, layout=AIMS), 1)

    def test_a_kick_he_does_not_aim_draws_nothing(self):
        for port, layout in ((-1, 0), (0, 0), (0, 13), (0, 15), (3, 1)):         # a computer's kicker of either team, Supersim
            self.assertEqual(self.drawn(True, port=port, layout=layout), 0, (port, layout))

    def test_a_replay_and_a_meter_that_is_put_away_draw_nothing(self):
        for state in (dict(replay=1), dict(meter=0), dict(ready=0)):
            self.assertEqual(self.drawn(True, port=0, layout=AIMS, **state), 0, state)

    def test_with_a_person_on_a_team_every_answer_is_the_one_of_2004(self):
        seen = set()
        for port, layout, teams, ready, meter, replay in itertools.product(
                range(-1, 4), (0, 1, 13, AIMS, 15), ((1, 0), (0, 1), (1, 1), (2, 0)), (0, 1), (0, 1), (0, 1)):
            case = dict(port=port, layout=layout, teams=teams, ready=ready, meter=meter, replay=replay)
            old = self.drawn(False, **case)
            self.assertEqual(self.drawn(True, **case), old, case)
            seen.add(old)
        self.assertEqual(seen, {0, 1})

    def test_without_a_person_only_a_kick_that_is_aimed_differs(self):
        for port, layout in itertools.product(range(-1, 4), range(20)):
            differs = self.drawn(True, port=port, layout=layout) != self.drawn(False, port=port, layout=layout)
            self.assertEqual(differs, port >= 0 and layout == AIMS, (port, layout))

    def test_the_drawing_and_the_wind_ask_it_and_the_installed_program_carries_it(self):
        raw = self.image.read(self.code.start, self.code.raw_size)
        calls = [self.code.start + i for i in range(len(raw) - 5) if raw[i] in (0xE8, 0xE9)
                 and struct.unpack_from('<i', raw, i + 1)[0] + self.code.start + i + 5 == ROUTINE]
        self.assertEqual(calls, [0xBB11A, 0xBB2C3])
        payload = mode.apply(mode.space.apply(self.retail, mode.REQUESTS, scaleout=True)[0])[0]
        self.assertEqual(mode.status(payload), 'applied')
        rows = [r for r in mode.installed_sites(payload) if r[0] == 'kick_meter']
        self.assertEqual(rows, [mode.kick_meter_site()])
        _, va, before, after = rows[0]
        self.assertEqual(self.image.read(va, len(before)), before)
        self.assertEqual(XbeImage(payload).read(va, len(after)), after)
        foreign = bytearray(payload)
        foreign[XbeImage(payload).offset(va, 1)] ^= 1
        self.assertEqual(mode.status(bytes(foreign)), 'foreign')


if __name__ == '__main__':
    unittest.main()
