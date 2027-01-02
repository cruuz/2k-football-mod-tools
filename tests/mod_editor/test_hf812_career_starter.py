"""Hotfix 81.2: a healthy MyPlayer who is first on the depth chart starts, whatever he saved before (nfl2k5_career_starter).

The pinned USA retail default.xbe (skipped when absent) gets MyCareer and the rule; then the game's own playbook loader runs in
Unicorn from the site (0xE0E8D) to its end, with its own question for a man's place (0xE8150), over a league's saved changes as
the Substitutions screen writes them. Seen in the running game on v0.10.1: the second quarterback put himself in, START MyPlayer
made him the first, and the next game began with the other one.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_career_starter as starter, nfl2k5_my_career as career, nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_rdata_sites as rdata, nfl2k5_substitution_limit as limit, nfl2k5_xbe_space as space
from tests.mod_editor.test_hf811_overturn_log import Machine as Base
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    x86 = None

WORK = 0x4000000
BOOK, NAME, ROOT_AT, LIST, MAN, STACK, STOP = WORK, WORK + 0x2000, WORK + 0x3000, WORK + 0x4000, WORK + 0x8000, WORK + 0xF000, WORK + 0xFF00
QB, WR, HB, T = 0, 3, 7, 14                                # a player's position (+0x35)
PLACE_TABLE = 0x4F5930                                     # pairs (left list, right list) of the chart
OTHER_BOOK = 0x12345678


def entry(frm, to, swap=False, kind=1, index=2):
    """A saved change: the man of place TO (position, place) for the man of place FRM, in a personnel group or a formation."""
    code = lambda place: place[0] | place[1] << 5
    return 2 | code(frm) << 2 | code(to) << 10 | kind << 18 | index << 20 | (1 << 30 if swap else 0)


class Machine(Base):
    def __init__(self, payload):
        super().__init__(payload)
        self.uc.mem_map(WORK, 0x10000)
        self.state = career.allocations(payload)[1]["va"]
        self.uc.mem_write(NAME, "Bears\0".encode("utf-16le"))
        self.u32(STACK, STOP)
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK)
        self.uc.reg_write(x86.UC_X86_REG_ECX, NAME)
        self.uc.emu_start(limit.NAME_HASH, STOP, count=10000)
        self.book = self.uc.reg_read(x86.UC_X86_REG_EAX)

    def chart(self, position):
        """The chart's number of a position: the low five bits of his place."""
        return self.u32(0x510208 + 4 * position)

    def load(self, entries, position=QB, place=0, side=1, hurt=False, status=0, active=2, phase=3, man=MAN):
        """(the changes that stay saved, the changes in the book) after the loader ran with ENTRIES = [change or (book, change)]."""
        rows = [e if isinstance(e, tuple) else (self.book, e) for e in entries]
        self.uc.mem_write(BOOK, bytes(0x2000))
        self.u32(BOOK + 0x30, NAME)                          # its name; no formations (+0x34)
        record = bytearray(84)
        struct.pack_into("<I", record, 0x20, 0x80000000 if hurt else 0)
        struct.pack_into("<I", record, 0x24, status << 28)
        struct.pack_into("<H", record, 0x28, place << 10 | side << 13)
        record[0x35] = position
        self.uc.mem_write(MAN, bytes(record))
        self.u32(limit.ROOT, ROOT_AT)
        self.u32(ROOT_AT + 0x60, len(rows))
        self.u32(ROOT_AT + 0x64, LIST)
        self.uc.mem_write(LIST, b"".join(struct.pack("<II", *row) for row in rows) + b"\xee" * 16)
        for offset, value in ((starter.ACTIVE, active), (starter.PHASE, phase), (starter.PLAYER, man)):
            self.u32(self.state + offset, value)
        for k, value in enumerate((0x11, 0x22, 0x33, 0x44, STOP)):
            self.u32(STACK - 0x40 + 4 * k, value)
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK - 0x40)
        self.uc.reg_write(x86.UC_X86_REG_ESI, BOOK)
        self.uc.emu_start(starter.SITE, STOP, count=40000)
        regs = tuple(self.uc.reg_read(getattr(x86, "UC_X86_REG_" + n)) for n in ("EIP", "EAX", "ESP", "EDI", "ESI", "EBP", "EBX"))
        assert regs == (STOP, 1, STACK - 0x40 + 20, 0x11, 0x22, 0x33, 0x44), [hex(r) for r in regs]
        assert bytes(self.uc.mem_read(MAN, 84)) == bytes(record)
        assert bytes(self.uc.mem_read(LIST + 8 * len(rows), 16)) == b"\xee" * 16
        left = [struct.unpack("<II", self.uc.mem_read(LIST + 8 * k, 8)) for k in range(self.u32(ROOT_AT + 0x60))]
        places = struct.unpack("<50I", self.uc.mem_read(BOOK + limit.FIRST_PLACE, 200))
        assert bytes(self.uc.mem_read(BOOK + limit.FORMATIONS, 0x400)) == bytes(0x400)
        mine = [change for book, change in left if book == self.book]
        assert list(places) == (mine[-50:] + [0] * 50)[:50]
        return [change if book == self.book else (book, change) for book, change in left]


class RegistrationTests(unittest.TestCase):
    def test_last_late_owner_with_mycareer(self):
        self.assertEqual(space.LATE_OWNERS[-2], starter.OWNER)         # behind it only the fantasy draft (nfl2k5_fantasy_pool)
        self.assertEqual(space.dormant_union()[-3:-2], starter.REQUESTS)
        needs = {row[0]: row[2] for row in mod_build._LATE_OWNER_OPTIONS}[starter.OWNER]
        for on in (False, True):
            self.assertIs(needs(type("Plan", (), {"my_career": on})), on)

    def test_the_code_fits(self):
        code = starter.code_for(0x1700000, 0x14F24B0)
        self.assertEqual(len(code), starter.CODE_SIZE)
        self.assertEqual(len(code.rstrip(b"\xcc")), 147)


@unittest.skipIf(x86 is None, "unicorn is not installed")
class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.before = mode.apply(cls.retail)[0]
        cls.after, cls.receipt = starter.apply(cls.before)
        cls.old, cls.new = Machine(cls.before), Machine(cls.after)

    def test_status(self):
        self.assertEqual([starter.status(p) for p in (self.retail, self.before, self.after)], ["retail", "previous", "applied"])
        self.assertEqual(mode.status(self.after), "applied")
        self.assertEqual(limit.status(self.after), "retail")
        again, receipt = starter.apply(self.after)
        self.assertEqual((again, receipt["status"]), (self.after, "already_applied"))
        with self.assertRaises(starter.CareerStarterError):
            starter.apply(self.retail)                       # no MyCareer: nothing to add

    def test_together_with_the_limit_in_either_order(self):
        both = limit.apply(self.after)[0]
        self.assertEqual(both, starter.apply(limit.apply(self.before)[0])[0])
        self.assertEqual((starter.status(both), limit.status(both), mode.status(both)), ("applied", "applied", "applied"))

    def test_a_foreign_site_or_code_is_refused(self):
        code = int(self.receipt["code_va"], 16)
        for va in (starter.SITE + 1, code + 20, 0xE8160, 0xE0DA0):
            strange = bytearray(self.after)
            strange[rdata.offset_of(self.after, va)] ^= 1
            self.assertEqual(starter.status(bytes(strange)), "foreign", hex(va))

    def test_left_and_right_positions_are_the_games_own(self):
        pairs = 0
        for position in range(17):
            left, right = struct.unpack("<II", self.old.uc.mem_read(PLACE_TABLE + 8 * self.old.chart(position), 8))
            pairs |= (left != right) << position
        self.assertEqual(pairs, starter.PAIRED)

    def test_the_first_quarterback_is_no_longer_taken_out(self):
        q = self.new.chart(QB)
        out, other = entry((q, 0), (q, 1)), entry((6, 1), (6, 3), index=9)
        self.assertEqual(self.old.load([out, other]), [out, other])              # v0.10.1: the backup is put in again
        self.assertEqual(self.new.load([out, other]), [other])
        third, formation = entry((q, 0), (q, 2)), entry((q, 0), (q, 1), kind=2, index=40)
        self.assertEqual(self.new.load([out, other, third, formation, out]), [other])
        self.assertEqual(self.new.load([(OTHER_BOOK, out), (OTHER_BOOK, other)]), [(OTHER_BOOK, other)])
        self.assertEqual(self.new.load([]), [])

    def test_an_exchange_of_his_place_goes_too_but_not_a_second_job(self):
        h, w = self.new.chart(HB), self.new.chart(WR)
        exchange, job = entry((w, 0), (h, 0), swap=True), entry((w, 0), (h, 0))
        self.assertEqual(self.new.load([exchange, job], position=HB), [job])     # the halfback as a receiver, his own place untouched

    def test_as_a_backup_his_changes_stay(self):
        q = self.new.chart(QB)
        entries = [entry((q, 0), (q, 1)), entry((q, 0), (q, 2)), entry((q, 1), (q, 0))]
        for place in (1, 2, 3):
            self.assertEqual(self.new.load(entries, place=place), entries)

    def test_hurt_or_not_active_or_no_career_nothing_changes(self):
        q = self.new.chart(QB)
        entries = [entry((q, 0), (q, 1))]
        for case in (dict(hurt=True), dict(status=1), dict(status=4), dict(active=0), dict(active=1), dict(phase=1), dict(phase=6), dict(man=0)):
            with self.subTest(case):
                self.assertEqual(self.new.load(entries, **case), entries)

    def test_left_and_right_starters(self):
        t = self.new.chart(T)
        left, right, third = entry((t, 0), (t, 2)), entry((t, 1), (t, 2)), entry((t, 2), (t, 3))
        self.assertEqual(self.new.load([left, right, third], position=T, place=0, side=7), [right, third])
        self.assertEqual(self.new.load([left, right, third], position=T, place=7, side=0), [left, third])
        self.assertEqual(self.new.load([left, right, third], position=T, place=1, side=7), [left, right, third])

    def test_the_third_down_back_is_not_the_first_halfback(self):
        h = self.new.chart(HB)
        at = PLACE_TABLE + 8 * h + 4
        native = self.new.u32(at)
        self.new.u32(at, 15)                                                     # our builds: the halfbacks' second row
        try:
            entries = [entry((h, 0), (h, 1)), entry((h, 1), (h, 2))]
            self.assertEqual(self.new.load(entries, position=HB, place=1, side=0), entries)
            self.assertEqual(self.new.load(entries, position=HB, place=0, side=1), entries[1:])
        finally:
            self.new.u32(at, native)

    def test_a_full_list_keeps_its_order(self):
        q = self.new.chart(QB)
        entries = [entry((q, 0), (q, 1), index=k) if k % 4 == 0 else entry((6, k % 7), (6, 7), index=k) for k in range(66)]
        self.assertEqual(self.new.load(entries), [e for k, e in enumerate(entries) if k % 4])


if __name__ == "__main__":
    unittest.main()
