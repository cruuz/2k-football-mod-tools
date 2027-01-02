"""b81: an accepted free agent offer, and a trade in the 64 MB edition, are no longer refused without a word
(mod_editor/core/nfl2k5_roster_refusals.py). Unicorn, the game's own code on both layouts."""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_practice_squad as squad
from mod_editor.core import nfl2k5_roster_refusals as owner
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_practice_squad_screen as squad_tests
from tests.mod_editor.test_b81_injured_reserve_screen import HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes, retail_roster

ME, THEM = 15, 8
OFFER, DESK, FULL = 0xE3C600, 0x3000200, "Your roster is at maximum size. Cannot sign player without making a cut."


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class SiteTests(unittest.TestCase):
    def test_every_run_is_unreachable_retail_padding(self):
        image = XbeImage(retail_bytes())
        for va, size in owner.OFFER_PADS + owner.TRADE_PADS:
            self.assertEqual((image.read(va, size), (va + size) % 16), (b"\x90" * size, 0))
            before = image.read(va - 5, 5)
            self.assertTrue(before[4] == 0xC3 or before[2] == 0xC2 or before[0] == 0xE9, hex(va))
        self.assertEqual(image.read(owner.ACCEPT, 6), owner.ACCEPT_HEAD)

    def test_states(self):
        retail = retail_bytes()
        self.assertEqual(owner.status(retail), "not_needed")
        self.assertEqual(owner.apply(retail)[0], retail)
        small = squad.apply(retail)[0]
        self.assertEqual(owner.status(small), "retail")
        done, receipt = owner.apply(small)
        self.assertEqual((owner.status(done), len(receipt["sites"]), squad.status(done)), ("applied", 14, "applied"))
        self.assertEqual(owner.apply(done)[0], done)
        # hf812: an executable of beta 81 or 81.1 has all but the depth chart's two sites
        released = owner.rdata.apply(small, owner.offer_sites() + owner.trade_sites(owner._checked(XbeImage(small))), "beta 81")[0]
        self.assertEqual(owner.status(released), "previous")
        upgraded, receipt = owner.apply(released)
        self.assertEqual((upgraded, [s["label"] for s in receipt["sites"]]), (done, ["chart_check", "chart_leave"]))
        at = owner.rdata.offset_of(done, owner.OFFER_PADS[2][0])
        self.assertEqual(owner.status(done[:at] + b"\xcc" + done[at + 1:]), "foreign")


class OfferTests(squad_tests.PracticeSquadTests):
    """The standard edition."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payload = owner.apply(cls.payload)[0]
        assert owner.status(cls.payload) == "applied" and squad_tests.screen.status(cls.payload) == "applied"

    def offer(self, c):
        """A healthy free agent likes the offer of club c."""
        m = self.m
        man = next(p for p in self.agents() if not m.get(p + 0x20) >> 31)
        m.uc.mem_write(OFFER, bytes(1600))
        m.uc.mem_write(OFFER, struct.pack("<IIIHH", man, self.club(c), 0x01020100, 60, 0))
        m.leaf(0x3232A0, lambda: (m.put(m.reg("EDX"), 0x60), m.ret(4, pop=4)), reason="how he likes it")
        return man

    def answer(self, at):
        self.m.call(at, eax=OFFER, budget=200_000_000)
        return self.m.get(OFFER + 8) >> 24 & 3

    def next_day(self):
        self.m.told.clear()
        self.m.call(0x324060, args=(DESK,), budget=400_000_000)

    def test_the_user_hears_of_an_accepted_offer_with_a_full_roster(self):
        self.full(ME)
        man, before = self.offer(ME), self.active(ME)
        self.assertEqual(self.answer(owner.ACCEPT), 1)                      # before: "Considering", day after day
        self.assertEqual(self.answer(owner.OFFER_PADS[0][0]), 2)            # "Accepts your offer"
        self.next_day()
        self.assertEqual((self.m.told, self.active(ME)), ([FULL], before))
        self.assertIn(man, self.agents())
        self.whole()

    def test_after_a_cut_the_man_is_signed(self):
        self.make_room()
        self.full(ME)
        man = self.offer(ME)
        self.assertEqual(self.answer(owner.OFFER_PADS[0][0]), 2)
        self.release(ME)
        self.next_day()
        self.assertEqual((self.m.told, len(self.active(ME))), ([], 53))
        self.assertIn(man, self.active(ME))
        self.whole()

    def test_the_computer_still_never_signs_for_a_full_roster(self):
        for c, setting in ((ME, 1), (THEM, 0)):
            self.full(c)
            self.m.put(owner.COMPUTER_SIGNS, setting)
            man, before = self.offer(c), self.active(c)
            self.assertEqual(self.answer(owner.OFFER_PADS[0][0]), 1)
            self.assertEqual(self.active(c), before)
            self.assertIn(man, self.agents())


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class SmallTradeTests(unittest.TestCase):
    """The 64 MB edition: no screen owner, the practice squad's own check."""

    def setUp(self):
        self.m = m = Machine(owner.apply(squad.apply(retail_bytes())[0])[0])
        m.load_retail_roster(retail_roster())
        self.root = m.get(0xB72918)
        self.told = []
        text = lambda at: bytes(m.uc.mem_read(at, 600)).decode("utf-16-le", "replace").split("\0")[0]
        m.leaf(0x14E520, lambda: (self.told.append(text(m.reg("EDX"))), m.ret()), reason="message: recorded")
        m.leaf(0x2BC380, lambda: m.ret(1, pop=8), reason="the other club agrees")
        m.leaf(0x6E2D0, lambda: m.ret(DESK), reason="the trade screen's object")
        m.leaf(0x174C70, lambda: m.ret(), reason="screen refresh only")
        for va, value in ((0xE576A0, 1), (0xE576A4, 8), (0xE3C0A0, self.club(ME))):
            m.put(va, value)
        for c in (ME, THEM):
            while len(self.men(c)) > 53:
                m.call(0x2BD900, ecx=self.club(c), edx=self.men(c)[-1], args=(0, 0), budget=200_000_000)
            while len(self.men(c)) < 53:
                m.call(0xC3EE0, ecx=self.club(c), edx=m.get(m.get(self.root + 0x3C)))

    def club(self, c):
        return self.m.get(self.root + 0x1C) + 500 * c

    def men(self, c):
        at = self.club(c)
        return [self.m.get(at + 4 * i) for i in range(self.m.uc.mem_read(at + 0x11C, 1)[0])]

    def trade(self, give, get):
        o = 0xE3C27C
        self.m.uc.mem_write(o, bytes(60))
        self.m.put(o, 1)
        for c, side, n in ((ME, 8, give), (THEM, 0x20, get)):
            self.m.put(o + side, self.club(c))
            for i in range(n):
                self.m.put(o + side + 4 + 4 * i, self.men(c)[20 + i])
        self.m.uc.mem_write(0xCB8C61, b"\0")
        self.told.clear()
        self.m.call(0x348150, ecx=DESK, budget=400_000_000)
        return len(self.men(ME)), len(self.men(THEM))

    def test_a_trade_above_a_limit_is_told_and_changes_nothing(self):
        for give, get in ((1, 2), (2, 1), (1, 3)):
            before = self.men(ME), self.men(THEM)
            self.assertEqual(self.trade(give, get), (53, 53))
            self.assertEqual((self.told, (self.men(ME), self.men(THEM))), ([owner.TEXT], before))

    def test_a_trade_that_fits_goes_through(self):
        mine, theirs = self.men(ME)[20], self.men(THEM)[20]
        self.assertEqual(self.trade(1, 1), (53, 53))
        self.assertEqual(self.told, ["The trade has been accepted."])
        self.assertIn(theirs, self.men(ME))
        self.assertIn(mine, self.men(THEM))


for _name in [n for n in dir(squad_tests.PracticeSquadTests) if n.startswith("test_") and n not in vars(OfferTests)]:
    setattr(OfferTests, _name, None)                                        # only the machine is shared, not its tests


if __name__ == "__main__":
    unittest.main()
