"""The card of a penalty says what the coach decided (b82). 2004 leaves it out when a controller sits on the team that chooses,
because that team was asked before. In MyCareer nobody is asked (the team's human flag stays clear), so neither question nor card
came. In a career the card now always comes; outside a career every decision is the one of 2004.

Native (Unicorn, pinned USA XBE): the beginning of 0x118310 with its test 0x117BF0, before and after. No match, disc or display."""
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

CARD, SHOW, SKIP = 0x118310, 0x118353, 0x1185CE
HOME, AWAY, PADS = 0xE5FC20, 0xE5FC60, 0xE5FE88
STATE, STACK, RECORD, PLAY = 0x3000000, 0x4000000, 0x5000000, 0x5001000


@unittest.skipUnless(HAVE_UC and XBE.is_file(), 'pinned USA XBE and Unicorn required')
class PenaltyCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.image = XbeImage(cls.retail)
        cls.edits = mode.penalty_card_sites(STATE)

    def decide(self, patched, *, fouled, pads, officials=0, record=0):
        """'show' with ESI, EDI and EBX as the card reads them, or 'skip'."""
        import unicorn as u
        import unicorn.x86_const as x
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(0x10000, 0x1500000)
        for base in (STATE, STACK, RECORD):
            uc.mem_map(base, 0x10000)
        code = self.image.section(0x20000)
        uc.mem_write(code.start, self.image.read(code.start, code.raw_size))
        for _, va, before, after in self.edits:
            self.assertEqual(bytes(uc.mem_read(va, len(before))), before)
            if patched:
                uc.mem_write(va, after)
        put = lambda va, value: uc.mem_write(va, struct.pack('<I', value))
        put(STATE + 2560, record)
        put(RECORD + 0x1C, officials)
        put(RECORD + 0x48, fouled)
        for i in range(8):
            put(PADS + i * 0x1C, pads[i] if i < len(pads) else 0)
        uc.reg_write(x.UC_X86_REG_ESP, STACK + 0x8000)
        uc.reg_write(x.UC_X86_REG_ECX, RECORD)
        uc.reg_write(x.UC_X86_REG_EDX, PLAY)
        ends = []
        uc.hook_add(u.UC_HOOK_CODE, lambda m, at, size, _: at in (SHOW, SKIP) and (ends.append(at), m.emu_stop()))
        uc.emu_start(CARD, 0, count=5000)
        self.assertEqual(len(ends), 1)
        if ends[0] == SKIP:
            return 'skip'
        return ('show', *(uc.reg_read(r) for r in (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI)),
                uc.reg_read(x.UC_X86_REG_ESP))

    def cases(self):
        pads = [(), (1,), (2,), (1, 2), (0, 0, 0, 0, 0, 0, 0, 1), (0, 0, 0, 0, 0, 0, 0, 2), (2, 2, 1)]
        return itertools.product((HOME, AWAY), pads, (0, 1))

    def test_outside_a_career_every_decision_is_the_one_of_2004(self):
        seen = set()
        for fouled, pads, officials in self.cases():
            old = self.decide(False, fouled=fouled, pads=pads, officials=officials)
            self.assertEqual(self.decide(True, fouled=fouled, pads=pads, officials=officials), old, (fouled, pads, officials))
            chooser = 2 if fouled == HOME else 1
            self.assertEqual(old == 'skip', not officials and chooser in pads)
            seen.add(old == 'skip')
        self.assertEqual(seen, {True, False})

    def test_in_a_career_the_card_always_comes(self):
        shown = self.decide(False, fouled=HOME, pads=())
        self.assertEqual(shown[1:4], (RECORD, 0xE72128, PLAY))
        for fouled, pads, officials in self.cases():
            self.assertEqual(self.decide(True, fouled=fouled, pads=pads, officials=officials, record=0xA00000), shown)

    def test_the_place_has_one_caller_and_the_installed_program_carries_it(self):
        code = self.image.section(0x20000)
        raw = self.image.read(code.start, code.raw_size)
        calls = [code.start + i for i in range(len(raw) - 5) if raw[i] in (0xE8, 0xE9)
                 and struct.unpack_from('<i', raw, i + 1)[0] + code.start + i + 5 == 0x117BF0]
        self.assertEqual(calls, [0x118342])
        payload = mode.apply(mode.space.apply(self.retail, mode.REQUESTS, scaleout=True)[0])[0]
        self.assertEqual(mode.status(payload), 'applied')
        image, rows = XbeImage(payload), [r for r in mode.installed_sites(payload) if r[0].startswith('penalty_card')]
        self.assertEqual(len(rows), 2)
        for _, va, before, after in rows:
            self.assertEqual(self.image.read(va, len(before)), before)
            self.assertEqual(image.read(va, len(after)), after)


if __name__ == '__main__':
    unittest.main()
