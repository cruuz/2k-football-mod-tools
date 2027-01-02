"""Hotfix 81.2: a playbook takes at most 50 saved substitutions, the newest ones (nfl2k5_substitution_limit).

The end of the game's own playbook loader (0xE0EF3, with its own name hash 0x38600) runs from the pinned USA retail default.xbe
(skipped when absent) in Unicorn, over a list of saved substitutions as the game keeps it and a book with its 50 places at +0x6C
and its first formation at +0x134.
"""
from pathlib import Path
import hashlib
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_memory_budget, nfl2k5_rdata_sites as rdata, nfl2k5_substitution_limit as limit
from tests.mod_editor.test_hf811_overturn_log import Machine as Base
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    x86 = None

WORK = 0x4000000
BOOK, NAME, ROOT_AT, LIST, STACK, STOP = WORK, WORK + 0x2000, WORK + 0x3000, WORK + 0x4000, WORK + 0xF000, WORK + 0xFF00
FILL = 0xA5                       # what the book holds before the loader runs
OURS, OTHER = "Bills", "Bears"


class Machine(Base):
    def __init__(self, payload):
        super().__init__(payload)
        self.uc.mem_map(WORK, 0x10000)

    def hash(self, name):
        self.uc.mem_write(NAME, name.encode("utf-16le") + b"\0\0")
        self.u32(STACK, STOP)
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK)
        self.uc.reg_write(x86.UC_X86_REG_ECX, NAME)
        self.uc.emu_start(limit.NAME_HASH, STOP, count=10000)
        return self.uc.reg_read(x86.UC_X86_REG_EAX)

    def load(self, entries):
        """The book's bytes from its 50 places on after the loader's last part, with ENTRIES = [(playbook, change)] saved."""
        hashes = {name: self.hash(name) for name, _ in entries}
        self.uc.mem_write(NAME, OURS.encode("utf-16le") + b"\0\0")
        self.uc.mem_write(BOOK, bytes((FILL,)) * 0x2000)
        self.u32(BOOK + 0x30, NAME)
        self.u32(limit.ROOT, ROOT_AT)
        self.u32(ROOT_AT + 0x60, len(entries))
        self.u32(ROOT_AT + 0x64, LIST)
        saved = b"".join(struct.pack("<II", hashes[name], change) for name, change in entries)
        self.uc.mem_write(LIST, saved + b"\xee" * 64)
        for k, value in enumerate((0x11, 0x22, 0x33, 0x44, STOP)):               # edi, esi, ebp, ebx, the return address
            self.u32(STACK - 0x40 + 4 * k, value)
        self.uc.reg_write(x86.UC_X86_REG_ESP, STACK - 0x40)
        self.uc.reg_write(x86.UC_X86_REG_ESI, BOOK)
        self.uc.emu_start(limit.SITE_VA, STOP, count=20000)
        self.assert_return()
        assert bytes(self.uc.mem_read(LIST, len(saved))) == saved and self.u32(ROOT_AT + 0x60) == len(entries)
        return bytes(self.uc.mem_read(BOOK + limit.FIRST_PLACE, 0x1000))

    def assert_return(self):
        names = ("EIP", "EAX", "ESP", "EDI", "ESI", "EBP", "EBX")
        got = tuple(self.uc.reg_read(getattr(x86, "UC_X86_REG_" + n)) for n in names)
        assert got == (STOP, 1, STACK - 0x40 + 20, 0x11, 0x22, 0x33, 0x44), dict(zip(names, map(hex, got)))


def book(changes):
    return b"".join(struct.pack("<I", c) for c in changes).ljust(0x1000, bytes((FILL,)))


def saved(count, others=0):
    """COUNT changes of our playbook, oldest first, with OTHERS of another one among them."""
    out = [(OURS, 0x1000 + k) for k in range(count)]
    for k in range(others):
        out.insert((k * 7) % (len(out) + 1), (OTHER, 0x9000 + k))
    return out


class SiteTests(unittest.TestCase):
    def test_the_code_fits_and_ends_where_the_loader_returns(self):
        self.assertEqual(len(limit.CODE), len(limit.RETAIL))
        self.assertEqual(limit.SITE_END - limit.SITE_VA, 78)
        self.assertEqual(limit.CODE.rstrip(b"\x90").hex(),
                         "8b4e30e80577f5ff8b3d1829b7008b4f608b7f648d1ccf8beb6a325a3bef760b83ed0839450075f44a75f1"
                         "3beb7313394500750" + "98b4d04894e6c83c60483c508ebe9")

    def test_every_preset_and_the_64_mb_profile_have_it(self):
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["substitution_limit"], True, name)
        self.assertIs(nfl2k5_memory_budget.profile_64_plan(None).get("substitution_limit"), True)
        self.assertIs(mod_build.BuildPlan.__dataclass_fields__["substitution_limit"].default, False)


@unittest.skipIf(x86 is None, "unicorn is not installed")
class LoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.patched, cls.receipt = limit.apply(cls.retail)
        cls.before, cls.after = Machine(cls.retail), Machine(cls.patched)

    def test_status_and_a_second_run(self):
        self.assertEqual((limit.status(self.retail), limit.status(self.patched)), ("retail", "applied"))
        self.assertEqual(len(self.patched), len(self.retail))
        self.assertEqual(self.receipt["owner"], limit.OWNER)
        again, receipt = limit.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertTrue(receipt["already_applied"])

    def test_only_the_loop_changes(self):
        at = rdata.offset_of(self.retail, limit.SITE_VA)
        rest = bytearray(self.patched)
        rest[at:at + 78] = limit.RETAIL
        changed = [i for i in range(len(rest)) if rest[i] != self.retail[i]]
        self.assertLessEqual(len(changed), 20)                                    # the section's SHA-1
        self.assertTrue(all(i < 0x1000 for i in changed))

    def test_an_unknown_loader_is_refused(self):
        for va in (limit.SITE_VA + 20, 0xE0DA0, 0xE0F44):
            strange = bytearray(self.retail)
            strange[rdata.offset_of(self.retail, va)] ^= 1
            self.assertEqual(limit.status(bytes(strange)), "foreign")
            with self.assertRaises(rdata.RdataSiteError):
                limit.apply(bytes(strange))

    def test_the_starters_call_in_the_same_loader_is_accepted(self):
        va, native = limit.STARTER_SITE
        both = bytearray(self.retail)
        at = rdata.offset_of(self.retail, va)
        self.assertEqual(bytes(both[at:at + 5]), native)
        both[at:at + 5] = b"\xe8\x10\x20\x30\x00"
        self.assertEqual(limit.status(bytes(both)), "retail")

    def test_up_to_50_the_book_is_filled_as_before(self):
        for count, others in ((0, 0), (0, 5), (1, 0), (1, 3), (2, 0), (49, 0), (49, 60), (50, 0), (50, 150)):
            with self.subTest(count=count, others=others):
                entries = saved(count, others)
                expected = book([change for name, change in entries if name == OURS])
                self.assertEqual(self.before.load(entries), expected)
                self.assertEqual(self.after.load(entries), expected)

    def test_the_2004_loader_writes_over_the_first_formation(self):
        room = limit.FORMATIONS - limit.FIRST_PLACE
        for count, words in ((51, 1), (60, 10), (200, 150)):
            behind = self.before.load(saved(count))[room:]
            self.assertEqual(sum(behind[4 * k:4 * k + 4] != bytes((FILL,)) * 4 for k in range(200)), words)

    def test_the_newest_50_are_kept_in_their_order_and_nothing_behind_them_is_written(self):
        for count, others in ((51, 0), (51, 20), (60, 0), (120, 80), (200, 0)):
            with self.subTest(count=count, others=others):
                entries = saved(count, others)
                newest = [change for name, change in entries if name == OURS][-50:]
                self.assertEqual(self.after.load(entries), book(newest))


if __name__ == "__main__":
    unittest.main()
