"""beta 81: practice in MyNFL is your club against your club (nfl2k5_practice_club_lock), run in Unicorn."""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    import unicorn
    from unicorn import x86_const as x86
except Exception:  # noqa: BLE001
    unicorn = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", "") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")
MANAGER, STACK, CLUBS, END = 0x2000000, 0x2100000, 0x2010000, 0x2020000
MINE, SECOND, OTHER = CLUBS, CLUBS + 0x400, CLUBS + 0x800
MYCAREER_SETTINGS = 0x1600400


@unittest.skipUnless(RETAIL_XBE.is_file() and unicorn, "needs the retail default.xbe and unicorn")
class PracticeClubLock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import (nfl2k5_contract_college_guard as small_owner, nfl2k5_franchise_practice as desk,
                                     nfl2k5_practice_club_lock as lock, nfl2k5_xbe_space as space)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.lock, cls.desk, cls.space, cls.Image = lock, desk, space, XbeImage
        cls.retail = RETAIL_XBE.read_bytes()
        cls.scaled = space.apply(cls.retail, small_owner.REQUESTS, scaleout=True)[0]
        cls.base = desk.apply(cls.scaled)[0]
        cls.applied, cls.receipt = lock.apply(cls.base)

    def machine(self, payload):
        image = self.Image(payload)
        mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for lo, size in ((0x6B000, 0x1000), (0x77000, 0x1000), (0x128000, 0x1000), (0x2C0000, 0x3000), (0xACF000, 0x1000), (0xE3C000, 0x1000),
                         (0xE57000, 0x1000), (0xE5F000, 0x1000), (MANAGER, 0x21000), (STACK, 0x10000)):
            mu.mem_map(lo, size)
        for lo, size in ((0x77000, 0x1000), (0x2C0000, 0x3000)):
            mu.mem_write(lo, image.read(lo, size))
        page = self.lock.PAGE.allocation(payload)
        if page is not None:
            mu.mem_map(page & ~0xFFF, 0x1000)
            mu.mem_write(page, image.read(page, self.lock.CODE_SIZE))
        # the set-up, the two handlers and the Xbox Live question are stood in for: each leaves a mark
        self.calls = []

        def step(uc, at, _size, _):
            name = {0x2C1950: "setup", 0x2C2240: "next", 0x2C2310: "previous", 0x128C70: "online",
                    0x6BC30: "text"}.get(at)
            if name is None:
                return
            sp = uc.reg_read(x86.UC_X86_REG_ESP)
            self.calls.append((name, uc.reg_read(x86.UC_X86_REG_EAX), uc.reg_read(x86.UC_X86_REG_ESI)))
            if name == "text":
                self.beside = (uc.reg_read(x86.UC_X86_REG_ECX), uc.reg_read(x86.UC_X86_REG_EDX))
            if name == "setup":
                uc.mem_write(0xACF66C, struct.pack("<I", 1))
            uc.reg_write(x86.UC_X86_REG_EAX, 0)
            uc.reg_write(x86.UC_X86_REG_EIP, struct.unpack("<I", uc.mem_read(sp, 4))[0])
            uc.reg_write(x86.UC_X86_REG_ESP, sp + {"next": 12, "previous": 12, "text": 36}.get(name, 4))
        mu.hook_add(unicorn.UC_HOOK_CODE, step)
        return mu

    def enter(self, mu, parent, *, league=2, menu=SECOND, before=(MINE, MINE)):
        word = lambda va, v: mu.mem_write(va, struct.pack("<I", v))   # noqa: E731
        rd = lambda va: struct.unpack("<I", mu.mem_read(va, 4))[0]    # noqa: E731
        word(MANAGER + 0x100, 5); word(MANAGER + 5 * 8, 0x5275F8); word(MANAGER + 4 * 8, parent)
        word(0xE576A0, league); word(0xE3C0A0, menu)
        word(0xE5FE68, before[0]); word(0xE5FE6C, before[1]); word(0xACF66C, 0)
        for club in (MINE, SECOND, OTHER):
            word(club + 0x110, club + 0x200)
        mu.reg_write(x86.UC_X86_REG_ESP, STACK + 0x8000); word(STACK + 0x8000, END)
        mu.reg_write(x86.UC_X86_REG_ECX, MANAGER); mu.reg_write(x86.UC_X86_REG_ESI, 77)
        mu.emu_start(0x2C21C0, END, count=400)
        self.assertEqual((mu.reg_read(x86.UC_X86_REG_EIP), mu.reg_read(x86.UC_X86_REG_ESI)), (END, 77))
        self.assertEqual(mu.reg_read(x86.UC_X86_REG_ESP), STACK + 0x8004)
        self.assertEqual(self.calls, [("setup", 3, MANAGER)]); self.calls.clear()
        return rd(0xE5FE68), rd(0xE5FE6C), rd(0xACF66C)

    def press(self, mu, at):
        """One pass over the call of the button loop at ``at``; (what ran, eax, the stack balance)."""
        mu.reg_write(x86.UC_X86_REG_ESP, STACK + 0x8000)
        mu.emu_start(at, at + 5, count=40)
        ran = [c[0] for c in self.calls]; self.calls.clear()
        return ran, mu.reg_read(x86.UC_X86_REG_EAX), mu.reg_read(x86.UC_X86_REG_ESP) - STACK - 0x8000

    def names(self, mu):
        """What stands beside the two team names: 1 = L and R with their arrows, 0 = nothing."""
        out = []
        for at in (0x2C13BA, 0x2C13FD):
            mu.reg_write(x86.UC_X86_REG_ECX, 55); mu.reg_write(x86.UC_X86_REG_EDX, 1)
            self.assertEqual(self.press(mu, at), (["text"], 0, 32))
            self.assertEqual(self.beside[0], 55); out.append(self.beside[1])
        return out

    def test_from_the_coachs_desk_both_sides_are_the_club_of_the_menus_and_stay_it(self):
        mu = self.machine(self.applied)
        self.assertEqual(self.enter(mu, self.desk.CAVE_DESCRIPTOR_VA), (SECOND, SECOND, 0))
        self.assertEqual(self.press(mu, 0x2C2503), ([], 0, 8))
        self.assertEqual(self.press(mu, 0x2C252F), ([], 0, 8))
        self.assertEqual(self.press(mu, 0x2C16B8), ([], 1, 0))           # no "for Random Team"
        self.assertEqual(self.names(mu), [0, 0])

    def test_without_an_open_club_the_first_coached_club_stays(self):
        mu = self.machine(self.applied)
        self.assertEqual(self.enter(mu, self.desk.CAVE_DESCRIPTOR_VA, menu=0), (MINE, MINE, 0))
        self.assertEqual(self.enter(mu, self.desk.CAVE_DESCRIPTOR_VA, league=1), (MINE, MINE, 0))   # a season has no such word

    def test_mycareer_keeps_its_two_clubs_and_is_locked(self):
        mu = self.machine(self.applied)
        self.assertEqual(self.enter(mu, MYCAREER_SETTINGS, before=(MINE, OTHER)), (MINE, OTHER, 0))
        self.assertEqual(self.press(mu, 0x2C2503), ([], 0, 8))

    def test_practice_from_the_main_menu_is_unchanged(self):
        mu = self.machine(self.applied)
        self.assertEqual(self.enter(mu, 0x501834, before=(MINE, OTHER)), (MINE, OTHER, 1))
        self.assertEqual(self.press(mu, 0x2C2503), (["next"], 0, 8))
        self.assertEqual(self.press(mu, 0x2C252F), (["previous"], 0, 8))
        self.assertEqual(self.press(mu, 0x2C16B8), (["online"], 0, 0))
        self.assertEqual(self.names(mu), [1, 1])
        self.assertEqual(self.enter(mu, 0x5015CC, before=(MINE, OTHER)), (MINE, OTHER, 1))   # straight from Game Modes
        plain = self.machine(self.base)
        self.assertEqual(self.enter(plain, 0x501834, before=(MINE, OTHER)), (MINE, OTHER, 1))
        self.assertEqual(self.press(plain, 0x2C2503), (["next"], 0, 8))

    def test_the_game_reads_the_switch_it_is_given(self):
        """0xACF66C at 0 leaves the draw of the random wheel and the reading of its buttons at once."""
        image = self.Image(self.retail)
        self.assertEqual(image.read(0x2C0F10, 13), bytes.fromhex("a16cf6ac0085c00f84fe000000"))
        self.assertEqual(image.read(0x2C1B63, 7), bytes.fromhex("a16cf6ac0085c0"))

    def test_install_remove_and_refusals(self):
        lock = self.lock
        with self.assertRaises(ValueError):
            lock.apply(self.scaled)                                       # no Practice row on the Coach's Desk
        with self.assertRaises(ValueError):
            lock.apply(self.desk.apply(self.retail)[0])                   # no scale-out allocator
        self.assertEqual((lock.status(self.retail), lock.status(self.applied)), ("retail", "applied"))
        self.assertEqual(lock.apply(self.applied)[0], self.applied)
        back = lock.revert(self.applied)[0]
        self.assertEqual((lock.status(back), lock.apply(back)[0] == self.applied), ("retail", True))
        bad = bytearray(self.applied)
        bad[self.Image(self.applied).offset(lock.PAGE.allocation(self.applied) + 9, 1)] ^= 1
        self.assertEqual(lock.status(bytes(bad)), "foreign")
        self.assertEqual(self.desk.status(self.applied), "applied")

    def test_the_memory_budget_counts_it_only_where_the_builder_installs_it(self):
        from mod_editor.core import nfl2k5_memory_budget as mb
        plan = dict(franchise_practice=True, sportscenter_news=True, **{mb.SCALEOUT_FIELDS[0]: True})
        self.assertIn("practice_club_lock", mb.owners(plan, 128))
        self.assertNotIn("practice_club_lock", mb.owners(plan, 64))
        self.assertNotIn("practice_club_lock", mb.owners(dict(plan, sportscenter_news=False), 128))
        self.assertNotIn("practice_club_lock", mb.owners(dict(plan, franchise_practice=False), 128))

    def test_beside_the_historic_teams_and_the_practice_places(self):
        from mod_editor.core import nfl2k5_historic_teams_quick_game as historic, nfl2k5_practice_places as places
        both = self.lock.apply(places.apply(self.base)[0])[0]
        self.assertEqual((places.status(both), self.lock.status(both), historic.status(both)), ("applied", "applied", "retail"))


if __name__ == "__main__":
    unittest.main()
