"""b81 ir-screen: the Practice Squad screen of MyNFL (tools/nfl2k5_injured_reserve_screen/squad.c).

Unicorn, the game's own code: retail, the capacity arena with its practice squads, modern injured reserve, this owner,
the retail roster in the grown arena (its
free agents as squads: 16 men at three clubs, reaching into the sealed overflow block, 4 elsewhere, none at one). One elevation from every club and, in every refusal, a league that is unchanged byte for
byte: never 54 men, never over the cap, no player on two lists or on none.

The Player Trade screen (tools/nfl2k5_injured_reserve_screen/trade.c): a user's trade that fits goes through whatever the
order of its rows, a computer club above 53 cuts its roster, and the user above 53 is told."""
from __future__ import annotations

import itertools
import struct
import unittest
import zlib
from unittest import mock

from mod_editor.core import nfl2k5_injured_reserve as ir
from mod_editor.core import nfl2k5_injured_reserve_screen as screen
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from tests.mod_editor import test_b81_injured_reserve_screen as screen_tests
from tests.mod_editor.test_b81_injured_reserve_screen import A, HAVE_UC, LEFT, RIGHT, X
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes, retail_roster

ME, EMPTY, CLUBS = 15, 23, 32
SEASONS = 0xE576B8                                                          # seasons finished in this franchise


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class PracticeSquadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        screen_tests.GameTests.setUpClass()
        payload = growth.apply(retail_bytes(), capacity=True, reserves_16=False)[0]
        cls.payload = screen.apply(ir.apply(payload, "modern")[0])[0]
        cls.body = arena.migrate(retail_roster(), reserves_16=False, capacity_records=612)[0]
        cls.at = {n: 0x1542000 + o for n, o in screen.runtime.LABELS.items()}
        cls.state = screen.allocations(cls.payload)["data"]["va"]

    def setUp(self):
        def load(machine, _body):
            machine.uc.mem_write(machine.ARENA + 0x300, self.body)
            machine.fixup_roster(machine.ARENA + 0x340)
            machine.put(0xB72808, len(self.body) - 0x40)
        self.s = s = screen_tests.GameTests("test_a_no_changes_nothing_and_the_question_names_the_returns_left")
        s.payload = self.payload
        s.enter, s.draw = self.at["irs_squad_enter"], self.at["irs_squad_draw"]
        s.store_va = ir.store_va(self.payload)
        with mock.patch.object(Machine, "load_retail_roster", load):
            self.m = m = s.mine(ME)
        m.picked, m.agree = 0, 1
        m.leaf(0x2BC380, lambda: m.ret(m.agree, pop=8), reason="the other club agrees to every trade")
        m.leaf(0x6E2D0, lambda: m.ret(0x3000200), reason="the trade screen's object")
        self.root = m.get(0xB72918)
        self.block = self.root + m.get(0xB72808) - 0x400
        self.assertEqual(self.read(self.block, 4), b"2K5R")
        for c in range(CLUBS):
            while len(self.active(c)) > 53:
                self.release(c)
            self.fill(c, 0 if c == EMPTY else 16 if c in (4, 5, ME) else 4)
        self.whole()

    # ------------------------------------------------------------ helpers
    def read(self, va, n):
        return bytes(self.m.uc.mem_read(va, n))

    def club(self, c):
        return self.s.club(self.m, c)

    def active(self, c):
        return self.s.roster(self.m, c)

    def agents(self):
        at = self.m.get(self.root + 0x3C)
        return [self.m.get(at + 4 * i) for i in range(self.m.get(self.root + 0x38))]

    def release(self, c):
        before = len(self.active(c))
        self.m.call(0x2BD900, ecx=self.club(c), edx=self.active(c)[-1], args=(0, 0), budget=200_000_000)
        self.assertEqual(len(self.active(c)), before - 1)

    def seal(self):
        self.m.put(self.block + 20, self.crc())

    def crc(self):
        return zlib.crc32(self.read(self.block, 20) + bytes(4) + self.read(self.block + 24, 328)) & 0xFFFFFFFF

    def put_slot(self, c, i, p):
        if i < 65:
            self.m.put(self.club(c) + 4 * i, p)
        else:
            index = (p - self.m.get(self.root + 4)) // 84
            self.m.uc.mem_write(self.block + 32 + 10 * c + 2 * (i - 65), struct.pack("<H", index))

    def squad(self, c):
        club, out = self.club(c), []
        a = len(self.active(c))
        for i in range(a, a + self.read(club + 0x1F2, 1)[0]):
            if i < 65:
                out.append(self.m.get(club + 4 * i))
            else:
                index = struct.unpack("<H", self.read(self.block + 32 + 10 * c + 2 * (i - 65), 2))[0]
                out.append(self.m.get(self.root + 4) + 84 * index)
        return out

    def fill(self, c, want):
        """Free agents become this club's practice squad, stored as the roster arena stores it."""
        agents, table = self.agents(), self.m.get(self.root + 0x3C)
        take = [p for p in agents if not self.m.get(p + 0x20) >> 31][:want]
        rest = [p for p in agents if p not in take]
        self.assertEqual(len(take), want)
        self.m.put(self.root + 0x38, len(rest))
        for i, p in enumerate(rest):
            self.m.put(table + 4 * i, p)
        a = len(self.active(c))
        for i, p in enumerate(take):
            self.put_slot(c, a + i, p)
        self.m.uc.mem_write(self.club(c) + 0x19B, b"\x02")
        self.m.uc.mem_write(self.club(c) + 0x1F2, bytes([want, 0xA5]))
        self.seal()

    def league(self):
        return self.read(self.m.ARENA, 0x200000), self.read(0xE3C000, 0x20000), self.read(self.s.store_va, 5312)

    def whole(self):
        """Nobody is on two lists; the block's checksum is right. Returns player -> list."""
        where = {}
        lists = [((kind, c), men) for c in range(CLUBS) for kind, men in
                 (("53", self.active(c)), ("squad", self.squad(c)), ("ir", [e[0] for e in self.s.store(self.m, c)[2]]))]
        for name, men in lists + [(("agents", 0), self.agents())]:
            for p in men:
                self.assertNotIn(p, where, (name, where.get(p)))
                where[p] = name
        self.assertEqual(self.crc(), self.m.get(self.block + 20))
        return where

    def goto(self, c, pick):
        self.m.put(self.state + 4, c)
        self.m.put(self.state + 8, pick)
        self.m.put(self.state + 12, max(0, pick - 6))
        self.m.asked.clear()
        self.m.told.clear()

    def room(self):
        k = self.club(ME)
        return self.m.call(0x13ECA0, ecx=k, edx=1, args=(0,), budget=9_000_000) - self.m.get(k + 0x124)

    def pay(self, p, tens):
        self.m.uc.mem_write(p + 10, struct.pack("<H", tens))

    def make_room(self):
        """A place on my roster, and cap room: the squad's rules are tested here, not the economy."""
        while len(self.active(ME)) >= 53:
            self.release(ME)
        for p in self.active(ME):
            self.pay(p, 60)
        self.m.call(0xC3F00, ecx=self.club(ME))
        self.assertGreater(self.room(), 2000)

    def refused(self, text):
        before = self.league()
        self.s.press(self.m, A)
        self.assertIn(text, self.m.told[-1])
        self.assertEqual(self.league(), before)

    # ------------------------------------------------------------ tests
    def test_every_club_s_man_can_be_elevated_and_only_he_moves(self):
        m, spilled, paid = self.m, 0, set()
        for turn, c in enumerate([*range(CLUBS), ME]):
            men = self.squad(c)
            if not men:
                self.assertEqual(c, EMPTY)
                continue
            self.make_room()
            i = (0, len(men) - 1, turn % len(men))[turn % 3]
            p, before = men[i], self.whole()
            rosters = {x: (self.active(x), self.squad(x)) for x in range(CLUBS)}
            m.put(SEASONS, turn % 6)
            self.goto(c, i)
            room = self.room()
            self.s.press(m, A)
            self.assertEqual((len(m.asked), m.told), (1, []))
            cost = struct.unpack("<H", self.read(p + 10, 2))[0] * 10        # what the contract holds, in units of 4,000 dollars
            self.assertEqual(room - self.room(), cost, (c, i))
            self.assertIn(f"One year at {cost * 4 // 10 / 100:.2f}M,", m.asked[0].replace("$", ""))
            paid.add(cost)
            self.assertIn("Elevate this player" if c == ME else "practice squad?", m.asked[0])
            after = self.whole()
            self.assertEqual((before.pop(p), after.pop(p)), (("squad", c), ("53", ME)))
            self.assertEqual(before, after)
            rosters[c] = (rosters[c][0], men[:i] + men[i + 1:])
            rosters[ME] = (rosters[ME][0] + [p], rosters[ME][1])
            for x in range(CLUBS):
                self.assertEqual(sorted(self.active(x)), sorted(rosters[x][0]), (c, x))
                self.assertEqual(self.squad(x), rosters[x][1], (c, x))
            numbers = [(m.get(q + 0x20) >> 3) & 127 for q in self.active(ME)]
            self.assertEqual(numbers.count((m.get(p + 0x20) >> 3) & 127), 1)
            self.assertEqual(m.get(p + 0x24) & 0x0FFF000F, 0x01020001)
            self.assertLessEqual(len(self.active(ME)), 53)
            self.assertGreaterEqual(self.room(), 0)
            spilled += len(rosters[c][0]) + i >= 65 and c != ME
        self.assertGreater(spilled, 0)
        self.assertGreater(len(paid), 4)

    def test_a_full_roster_no_cap_room_no_and_a_refused_append_change_nothing(self):
        m = self.m
        while len(self.active(ME)) < 53:                                    # the retail clubs are not all full
            m.call(0xC3EE0, ecx=self.club(ME), edx=self.agents()[0])
        self.goto(4, 2)
        self.refused("Release a player first to make room.")
        self.assertIn("RELEASE A PLAYER FIRST", str(self.s.show(m)))
        stage = m.get(0xE576A4)
        for now in (7, 8):                                                  # the squad's code asks for a spot under 53 in the preseason too
            m.put(0xE576A4, now)
            self.assertIn("YOUR ROSTER 53 OF 53", str(self.s.show(m)))
        m.put(0xE576A4, stage)
        self.make_room()
        m.answer = 0
        self.goto(4, 2)
        before = self.league()
        self.s.press(m, A)
        self.assertEqual((len(m.asked), m.told, self.league()), (1, [], before))
        m.answer = 1
        last = 53 + 16 - 1 - (53 - len(self.active(5)))                       # a damaged league: he is on two squads
        other = self.squad(5)[-1]
        self.put_slot(5, last, self.squad(4)[2])
        self.seal()
        self.goto(4, 2)
        self.refused("He cannot be moved now.")
        self.put_slot(5, last, other)
        self.seal()
        dear, value = self.active(ME)[0], 60
        while self.room() >= 250:                                          # one dear contract takes the room, step by step
            value += max(1, (self.room() - 100) // 10)
            self.pay(dear, value)
            m.call(0xC3F00, ecx=self.club(ME))
        self.goto(4, 2)
        self.refused("no cap room")
        self.assertEqual(m.asked, [])

    def test_a_damaged_block_is_never_written(self):
        self.make_room()
        self.m.put(self.block + 20, self.crc() ^ 1)
        self.goto(4, 2)
        self.refused("He cannot be moved now.")

    def test_all_clubs_can_be_looked_at_and_an_empty_squad_is_no_trap(self):
        m, s = self.m, self.s
        self.goto(ME, 0)
        for key, step in ((RIGHT, 1), (LEFT, -1)):
            for _ in range(CLUBS):
                c = m.get(self.state + 4)
                self.assertIn(f"PRACTICE SQUAD {len(self.squad(c))} OF 17", str(s.show(m)))
                s.press(m, key)
                self.assertEqual(m.get(self.state + 4), (c + step) % CLUBS)
                self.assertEqual(m.get(0xA84494), self.club((c + step) % CLUBS))      # logo and background follow
        leave = m.get(screen.OWN_COLOURS + 12)                              # what the screen's list calls when it closes
        self.assertEqual((m.get(screen.OWN_COLOURS), m.get(screen.OWN_COLOURS + 36), leave), (3, 0, 0x69E50))
        s.press(m, RIGHT)
        m.call(leave)
        self.assertEqual(m.get(0xA84494), self.club(ME))
        self.goto(EMPTY, 0)
        before = self.league()
        s.press(m, A, X)
        self.assertEqual((m.asked, m.told, m.cards, self.league()), ([], [], [], before))
        self.assertIn("NOBODY IS ON THE PRACTICE SQUAD.", str(s.show(m)))
        self.goto(4, 3)
        s.press(m, X)
        self.assertEqual(m.cards[-1][0], self.squad(4)[3])

    # ------------------------------------------------------------ the Player Trade screen
    OFFER, THEM = 0xE3C27C, 8

    def full(self, c):
        while len(self.active(c)) < 53:
            self.m.call(0xC3EE0, ecx=self.club(c), edx=self.agents()[0])

    def trade(self, give, get):
        """Rows of the trade screen, "p" a player and a number a pick of that round. The other club agrees to all."""
        m, o = self.m, self.OFFER
        m.uc.mem_write(o, bytes(60))
        m.put(o, 1)
        for c, side, rows in ((ME, 8, give), (self.THEM, 0x20, get)):
            m.put(o + side, self.club(c))
            for i, row in enumerate(rows):
                if row == "p":
                    m.put(o + side + 4 + 4 * i, self.active(c)[20 + i])
                elif row:
                    m.uc.mem_write(o + side + 16 + 2 * i, struct.pack("<H", row | c << 6))
        m.uc.mem_write(0xCB8C61, b"\0")
        m.told.clear()
        before = self.active(ME), self.active(self.THEM)
        m.call(0x348150, ecx=0x3000200, budget=400_000_000)
        after = self.active(ME), self.active(self.THEM)
        self.whole()
        return [len(set(b) - set(a)) for a, b in zip(before, after)], [len(a) for a in after]

    def reset(self):
        """The league as it was, for the next trade."""
        if not hasattr(self, "kept"):
            for r in range(1, 15):                                          # every club owns its picks
                self.m.uc.mem_write(0xE3C094 + 32 * r, bytes(range(32)))
            self.kept = [(va, self.read(va, n)) for va, n in ((self.m.ARENA, 0x200000), (0xE3C000, 0x40000), (self.s.store_va, 5312))]
        for va, data in self.kept:
            self.m.uc.mem_write(va, data)

    def test_a_trade_goes_through_in_any_order_of_its_rows(self):
        """A sample of the 676 orders of three rows a side (none, a pick, a player), all run by hand on 12/22. Practice squads
        of 16 stand behind both 53s: they must be the same afterwards. A club that gets more than it gives cuts its roster."""
        self.full(ME)
        self.full(self.THEM)
        self.fill(self.THEM, 16)
        squads = self.squad(ME), self.squad(self.THEM)
        orders = [(give, get) for give in itertools.product((0, 3, "p"), repeat=3) for get in itertools.product((0, 4, "p"), repeat=3)
                  if any(give) and any(get) and get.count("p") <= give.count("p")]
        orders = orders[::17] + [((3, "p"), ("p",)), (("p", "p", "p"), (0, 0, "p"))]
        for give, get in orders:
            self.reset()
            moved, sizes = self.trade(give, get)
            cut = give.count("p") - get.count("p")
            self.assertEqual(sizes, [53 - cut, 53], (give, get, self.m.told))
            self.assertEqual(moved[0], get.count("p"))
            self.assertEqual(self.m.told, ["The trade has been accepted."], (give, get))
            self.assertEqual((self.squad(ME), self.squad(self.THEM)), squads)
            self.assertEqual(self.read(0xE3C094 + 32 * 3 + ME, 1)[0], self.THEM if 3 in give else ME)
            self.assertEqual(self.read(0xE3C094 + 32 * 4 + self.THEM, 1)[0], ME if 4 in get else self.THEM)
            self.assertEqual(self.m.get(self.state + 60), 0)

    def test_no_man_is_lost_when_a_roster_is_at_65_before_the_season(self):
        """The exchange gives a man to the other club before that club's man leaves: at 65 there is no place for him yet."""
        self.m.put(0xE576A4, 7)
        self.empty_squad()
        self.fill(ME, 5)                                                    # past the 65th slot, in the block of its own
        self.sign(65 - len(self.active(ME)))
        self.sign(65 - len(self.active(self.THEM)), self.THEM)
        squads = self.squad(ME), self.squad(self.THEM)
        self.assertEqual(list(map(len, squads)), [5, 4])
        self.whole()
        rows = [(("p",), ("p",)), (("p", "p"), ("p", "p")), (("p", "p", "p"), ("p", "p", "p")), ((0, 0, "p"), ("p",)),
                (("p",), (0, 0, "p")), (("p", 3), (4, "p")), ((0, "p", "p"), ("p", 0, "p"))]
        for sizes in ((65, 65), (65, 64), (64, 65)):
            for give, get in rows:
                with self.subTest(sizes=sizes, give=give, get=get):
                    self.reset()
                    for c, n in zip((ME, self.THEM), sizes):
                        if n < 65:
                            self.release(c)
                    before = set(self.whole())
                    men = {c: set(self.active(c)) for c in (ME, self.THEM)}
                    moved, after = self.trade(give, get)
                    self.assertEqual((moved, after), ([get.count("p"), give.count("p")], list(sizes)))
                    self.assertEqual(set(self.whole()), before)             # every man still has one place
                    self.assertEqual((self.squad(ME), self.squad(self.THEM)), squads)
                    self.assertEqual(self.m.told, ["The trade has been accepted."])
                    for c in (ME, self.THEM):
                        worn = [self.m.get(p + 0x20) >> 3 & 127 for p in self.active(c)]
                        for p in set(self.active(c)) - men[c]:                 # nobody wears a new man's number
                            self.assertEqual(worn.count(self.m.get(p + 0x20) >> 3 & 127), 1)
                        paid = self.m.get(self.club(c) + 0x124)
                        self.m.call(0xC3F00, ecx=self.club(c))
                        self.assertEqual(self.m.get(self.club(c) + 0x124), paid)

    def test_a_man_who_joins_late_gets_a_number_nobody_took_meanwhile(self):
        self.m.put(0xE576A4, 7)
        self.empty_squad()
        self.sign(65 - len(self.active(ME)))
        self.sign(65 - len(self.active(self.THEM)), self.THEM)
        two = self.active(ME)[20:22]
        number = lambda p: self.m.get(p + 0x20) >> 3 & 127
        free = min(set(range(20, 50)) - set(map(number, self.active(self.THEM))))
        for p in two:                                                       # one position, one number, free at the other club
            self.m.uc.mem_write(p + 0x35, b"\x07")
            self.m.put(p + 0x20, self.m.get(p + 0x20) & ~0x3F8 | free << 3)
        self.assertEqual(self.trade(("p", "p"), ("p", "p")), ([2, 2], [65, 65]))
        worn = list(map(number, self.active(self.THEM)))
        self.assertEqual([worn.count(number(p)) for p in two], [1, 1])

    def test_a_trade_that_does_not_fit_says_why_and_changes_nothing(self):
        self.full(ME)
        self.full(self.THEM)
        for more, get in ((1, ("p", "p")), (2, ("p", "p", "p"))):
            self.assertEqual(self.trade(("p",), get), ([0, 0], [53, 53]))
            self.assertEqual(self.m.told, [f"This trade puts you at {53 + more} players. Release or place someone on Injured Reserve first."])
        self.m.put(0xE576A4, 7)                                             # before the season nobody cuts: the squad leaves 54
        self.fill(self.THEM, 16)
        self.assertEqual(self.trade(("p", "p", "p"), ("p",)), ([0, 0], [53, 53]))
        self.assertRegex(self.m.told[0], r"^This trade puts the .+ at 55 players\.$")
        self.m.put(0xE576A4, 8)
        self.release(ME)
        self.assertEqual(self.trade(("p",), ("p", "p"))[1], [53, 52])        # one place free: now it goes through

    def test_a_no_of_the_other_club_changes_nothing(self):
        self.full(ME)
        self.full(self.THEM)
        self.m.agree = 0
        before = self.league()
        self.assertEqual(self.trade(("p", "p"), ("p",)), ([0, 0], [53, 53]))
        offer = self.OFFER - 0xE3C000
        a, b = self.league(), before
        self.assertEqual((a[0], a[2], a[1][:offer], a[1][offer + 60:]), (b[0], b[2], b[1][:offer], b[1][offer + 60:]))

    def test_a_return_from_injured_reserve_beside_a_full_practice_squad(self):
        """The active count at the moment of the move: 53 in the season, 65 before it, never 66; the squad men behind the
        roster are neither overwritten nor listed twice (Practice holds 65 a side)."""
        m, enter = self.m, self.at["irs_enter"]

        def back(p):
            m.told.clear()
            m.call(enter, ecx=0x3000200, budget=200_000_000)
            m.put(self.state, 0)
            self.s.press(m, A)
            self.whole()
            return p in self.active(ME)
        self.full(ME)
        squad, p = self.squad(ME), self.active(ME)[7]
        self.assertEqual((len(self.active(ME)), len(squad)), (53, 16))
        self.s.hurt(m, p, 6)
        m.call(enter, ecx=0x3000200, budget=200_000_000)
        m.put(self.state, 1)
        m.picked = p
        shown = [q for q in self.active(ME) if m.get(q + 0x20) >> 31]
        while self.s.store(m, ME)[0] == 0 and shown:                         # the injured, one after another, until he is placed
            m.put(self.state + 8, 0)
            for q in shown:
                if q != p:
                    self.s.heal(m, q)
            self.s.press(m, A)
            shown = shown[:-1]
        self.assertEqual((self.s.store(m, ME)[2][0][0], len(self.active(ME)), self.squad(ME)), (p, 52, squad))
        self.whole()
        self.s.heal(m, p)
        self.s.play(m, ME, 4)
        kept = self.league()
        self.assertTrue(back(p))                                            # 52 and 16: he is the 53rd
        self.assertEqual((len(self.active(ME)), self.squad(ME), self.s.store(m, ME)[0]), (53, squad, 0))
        for va, data in ((m.ARENA, kept[0]), (0xE3C000, kept[1]), (self.s.store_va, kept[2])):
            m.uc.mem_write(va, data)
        self.sign(1)
        before = self.active(ME), self.squad(ME)
        self.assertEqual(len(before[0]), 53)
        self.assertFalse(back(p))                                           # 53 and 16: told, nobody moves
        self.assertEqual(((self.active(ME), self.squad(ME)), self.s.store(m, ME)[0]), (before, 1))
        self.assertIn("roster", " ".join(m.told).lower())
        m.put(0xE576A4, 7)                                                  # before the season, with an empty squad
        m.uc.mem_write(self.s.store_va + 64 + 164 * ME + 8, struct.pack("<h", -4))
        self.empty_squad()
        self.sign(12)
        self.assertEqual(len(self.active(ME)), 65)
        self.assertFalse(back(p))
        self.assertEqual((len(self.active(ME)), self.s.store(m, ME)[0]), (65, 1))
        self.release(ME)
        self.assertTrue(back(p))
        self.assertEqual((len(self.active(ME)), self.s.store(m, ME)[0]), (65, 0))

    def test_the_card_asks_for_the_kit_of_the_club_it_was_opened_from(self):
        """0x241D10 is the player card's question for his club. Practice squad and injured reserve men are on no active roster."""
        m, card = self.m, self.state + 16
        clubs = [self.club(c) for c in range(CLUBS)]
        m.leaf(0x779E0, lambda: m.ret(CLUBS), reason="the clubs of this list")
        m.leaf(0x77A10, lambda: m.ret(clubs[m.reg("EDX")]), reason="a club of this list")

        def ask(p):
            saved = [m.reg(r) for r in ("EBX", "ESI", "EDI", "EBP")]
            found = m.call(0x241D10, ecx=p, budget=10**7)
            self.assertEqual([m.reg(r) for r in ("EBX", "ESI", "EDI", "EBP")], saved)
            return found
        for c in (4, 5, ME):
            man, mate = self.squad(c)[0], self.active(c)[3]
            m.put(self.state + 4, c)
            m.put(card, 1)
            self.assertEqual((ask(man), ask(mate)), (self.club(c), self.club(c)))
            self.assertEqual(ask(self.active(9)[0]), self.club(9))          # a man with a club keeps it
            m.pad = 0
            m.call(self.at["irs_input"], ecx=0x3000200, budget=200_000_000)
            self.assertEqual((m.get(card), m.get(self.state + 4), ask(man)), (0, c, 0))    # the page has the buttons again: over
            m.put(card, 1)
            m.call(self.at["irs_squad_enter"], ecx=0x3000200, budget=200_000_000)          # from the menu: his own club, no card
            self.assertEqual((m.get(card), m.get(self.state + 4)), (0, ME))

    def test_a_card_from_these_pages_shows_the_healthy_ratings(self):
        """0xE6620 gives the card its numbers: the overall and the skills, as a string of getters by position."""
        m, card, p = self.m, self.state + 16, self.active(ME)[9]
        pos = self.read(p + 0x35, 1)[0]
        big = screen.OVERALL_VA + 5 + struct.unpack("<i", self.read(screen.OVERALL_VA + 1, 4))[0]

        def numbers():
            return [m.call(0xE6620, ecx=p, edx=pos, args=(i,), budget=10**7) for i in range(12)] + [
                m.call(big, ecx=p, edx=0, budget=10**7)]
        healthy = numbers()
        self.assertEqual(healthy[-1], m.call(0x246D90, ecx=p, edx=0, budget=10**7))
        self.s.hurt(m, p, 17)
        m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | 0x187)                   # an injury that lowers skills
        lowered = numbers()                                                 # every other card: as before
        self.assertEqual(lowered[-1], m.call(0xE6660, ecx=p, budget=10**7))
        self.assertLess(lowered[-1], healthy[-1])
        m.put(card, 1)
        self.assertEqual(numbers(), healthy)
        m.put(card, 0)
        self.assertEqual(numbers(), lowered)

    def sign(self, n, c=ME):
        """n healthy free agents join a club's active roster by the game's own add."""
        for _ in range(n):
            table, count = self.m.get(self.root + 0x3C), self.m.get(self.root + 0x38)
            i, p = next((i, q) for i, q in enumerate(self.agents()) if not self.m.get(q + 0x20) >> 31)
            self.m.put(table + 4 * i, self.m.get(table + 4 * (count - 1)))
            self.m.put(self.root + 0x38, count - 1)
            before = len(self.active(c))
            self.m.call(0xC3EE0, ecx=self.club(c), edx=p, budget=200_000_000)
            self.assertEqual(len(self.active(c)), before + 1)

    def empty_squad(self):
        men, table, count = self.squad(ME), self.m.get(self.root + 0x3C), self.m.get(self.root + 0x38)
        a = len(self.active(ME))
        for i, p in enumerate(men):
            if a + i < 65:
                self.m.put(self.club(ME) + 4 * (a + i), 0)
            else:
                self.m.uc.mem_write(self.block + 32 + 10 * ME + 2 * (a + i - 65), b"\xff\xff")
            self.m.put(table + 4 * (count + i), p)
        self.m.put(self.root + 0x38, count + len(men))
        self.m.uc.mem_write(self.club(ME) + 0x1F2, b"\0")
        self.seal()


if __name__ == "__main__":
    unittest.main()
