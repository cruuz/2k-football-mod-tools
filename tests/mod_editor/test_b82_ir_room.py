"""b82: injured reserve slots for the team a person runs.

Beyond five a club the league shares the 102 slots the save has room for. The franchise start could use all of them, so a person
could place nobody. Here, with the game's own code: the computer clubs stop where every person's club can still fill its own 20,
the longest injuries get the shared slots first, slots opened by returns are filled in the same week, a league that is already full
gives a slot back when a person asks, and the refusal comes before the question."""
from __future__ import annotations

import unittest

from mod_editor.core import nfl2k5_injured_reserve as ir
from tests.mod_editor import test_nfl2k5_injured_reserve as rules   # the module: its tests must not be collected here again

SHARED, OWN, CAP = ir.EXTENDED_CAP, ir.LEGACY_SLOTS, ir.CAP
REFUSED = "The league has no free injured reserve slot this week."


@unittest.skipUnless(rules.HAVE_UC, "unicorn is not installed")
class RoomTests(unittest.TestCase):
    setUpClass = classmethod(rules.GameTests.setUpClass.__func__)
    boot, roster, store = rules.GameTests.boot, rules.GameTests.roster, rules.GameTests.store
    week = rules.GameTests.week
    heal = staticmethod(rules.GameTests.heal)
    hurt, club = staticmethod(rules.GameTests.hurt), staticmethod(rules.GameTests.club)

    def counts(self, m):
        return [self.store(m, c)[0] for c in range(32)]

    def shared(self, m):
        return sum(max(0, n - OWN) for n in self.counts(m))

    def weeks(self, m, p):
        word = m.get(p + 0x20)
        return (word >> 22) & 0xFF if word >> 31 else 0

    def place(self, m, c, p):
        return m.call(0x246FF0, ecx=p, edx=self.club(m, c), budget=80_000_000)

    def fill(self, m, c, most=CAP):
        """Hurt and place men of club c until its list holds ``most`` or a placement is refused."""
        while self.store(m, c)[0] < most:
            p = self.roster(m, c)[-1]
            self.hurt(m, p, 6)
            if not self.place(m, c, p):
                break
        return self.store(m, c)[0]

    def person(self, m, c, on=1):
        m.call(0xC4D30, ecx=self.club(m, c), edx=on)

    def test_the_start_keeps_one_clubs_share_and_takes_the_longest_injuries(self):
        injure = [(c, slot, 4 + (7 * c + 5 * slot) % 23) for c in range(32) for slot in range(10)]
        m = self.boot(human=0, injure=injure)
        self.assertEqual(self.shared(m), SHARED - (CAP - OWN))
        slots = [self.weeks(m, p) for c in range(32) for p, *_ in self.store(m, c)[2][OWN:]]
        stayed = [self.weeks(m, p) for c in range(32) for p in self.roster(m, c)]
        self.assertGreaterEqual(min(slots), max(stayed))
        self.assertGreaterEqual(max(stayed), 4)                           # there was more demand than room
        self.assertGreaterEqual(min(self.counts(m)), OWN)                  # every club has at least its own five

    def test_every_person_can_fill_twenty_after_the_computer_clubs_weeks(self):
        for persons in ((0,), (0, 9)):
            with self.subTest(persons=persons):
                m = self.boot(human=None)
                for c in persons:
                    self.person(m, c)
                for c in range(32):
                    if c not in persons:
                        for p in self.roster(m, c)[:9]:
                            self.hurt(m, p, 9)
                self.week(m)
                self.assertEqual(self.shared(m), SHARED - (CAP - OWN) * len(persons))
                self.assertEqual([self.fill(m, c) for c in persons], [CAP] * len(persons))
                self.assertEqual(self.shared(m), SHARED)
                before = self.counts(m)
                self.week(m)                                              # a full league stays full, nothing is written past it
                self.assertEqual(self.counts(m), before)

    def test_a_slot_opened_by_a_return_is_filled_in_the_same_week(self):
        m = self.boot(human=0)
        for c in range(1, 8):                                             # 87 shared slots: all the computer clubs may use
            for p in self.roster(m, c)[:CAP]:
                self.hurt(m, p, 9)
        self.week(m)
        self.assertEqual(self.shared(m), SHARED - (CAP - OWN))
        back = self.store(m, 1)[2][-1][0]
        rules.GameTests.play(self, m, 1, 4)
        self.heal(m, back)
        late = self.roster(m, 20)[:OWN + 1]
        for p in late:
            self.hurt(m, p, 12)                                           # longer than everybody still waiting
        self.week(m)
        self.assertIn(back, self.roster(m, 1))
        self.assertEqual(self.store(m, 20)[0], OWN + 1)
        self.assertEqual(self.shared(m), SHARED - (CAP - OWN))

    def full(self):
        """A league filled by the version before: every shared slot taken, club 0 a person's with nothing on its list."""
        m = self.boot(human=None)
        for c in range(1, 8):
            self.person(m, c)
        for c in range(1, 8):
            self.fill(m, c, OWN + min(CAP - OWN, SHARED - self.shared(m)))
        self.assertEqual(self.shared(m), SHARED)
        for c in range(1, 8):
            self.person(m, c, 0)
        self.person(m, 0)
        m.put(0xE576A4, 8)
        self.assertEqual(self.fill(m, 0, OWN), OWN)
        return m

    def test_a_full_league_gives_back_the_player_closest_to_his_return(self):
        m = self.full()
        soon = self.store(m, 3)[2][2][0]
        self.hurt(m, soon, 2)
        returns = self.store(m, 3)[1]
        p = self.roster(m, 0)[0]
        self.hurt(m, p, 8)
        self.assertEqual(self.place(m, 0, p), 1)
        self.assertEqual(self.store(m, 0)[2][-1][0], p)
        self.assertNotIn(p, self.roster(m, 0))
        self.assertIn(soon, self.roster(m, 3))
        self.assertNotIn(soon, [e[0] for e in self.store(m, 3)[2]])
        self.assertEqual(self.store(m, 3)[1], returns)                     # it costs that club none of its returns
        self.assertEqual(self.shared(m), SHARED)
        self.assertEqual(self.fill(m, 0), CAP)                             # and so on up to his 20

    def test_the_refusal_comes_before_the_question(self):
        m = self.full()
        for c in range(1, 8):                                             # no computer club has a spot for anybody
            m.uc.mem_write(self.club(m, c) + 0x11C, bytes([53]))
        p = self.roster(m, 0)[0]
        self.hurt(m, p, 8)
        asked = []
        m.leaf(0x14E540, lambda: (asked.append(1), m.ret(1)), reason="yes/no dialog: counted, answered yes")
        m.leaf(0xF3250, lambda: m.ret(p), reason="the screen's selected player")
        m.put(0xE3C0A0, self.club(m, 0))
        m.call(0x247070, ecx=0x3000200, budget=80_000_000)
        self.assertEqual((m.told, asked), ([REFUSED], []))
        self.assertIn(p, self.roster(m, 0))

    def test_asking_changes_nothing(self):
        m = self.full()
        def picture():
            return bytes(m.uc.mem_read(self.store_va + 64, 32 * 164)), [self.roster(m, c) for c in range(32)]
        before = picture()
        self.assertEqual(m.call(0x246FF0, ecx=0, edx=self.club(m, 0), budget=80_000_000), 1)
        self.assertEqual(picture(), before)


if __name__ == "__main__":
    unittest.main()
