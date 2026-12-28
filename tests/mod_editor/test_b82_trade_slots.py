"""b82: three players and three picks a side in a person's trade (mod_editor/core/nfl2k5_trade_slots.py). Unicorn, the
game's own trade code: what it takes, what the computer thinks of it, the trade itself and the save."""
from __future__ import annotations

from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from mod_editor.core import mod_build as build
from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_trade_slots as owner
from mod_editor.core import nfl2k5_trade_value as value
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_practice_squad_screen as squads
from tests.mod_editor import test_b81_trade_value as value_tests
from tests.mod_editor.test_b81_injured_reserve_screen import HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

OFFER, OWN, MANAGER, WORD = 0xE3C27C, 15, 0x3000200, 0x3006F00


class SiteTests(unittest.TestCase):
    def test_the_replaced_getters_are_dead(self):
        """The scan of the trade value's test, over this module's run of bytes."""
        with patch.object(value_tests, "owner", owner):
            value_tests.SiteTests.test_the_replaced_routine_is_dead(self)

    def test_states(self):
        retail = retail_bytes()
        self.assertEqual(owner.status(retail), "retail")
        for base in (retail, value.apply(economy.apply(retail)[0])[0]):
            done, receipt = owner.apply(base)
            self.assertEqual((owner.status(done), receipt["status"]), ("applied", "applied"))
            self.assertEqual(owner.apply(done)[0], done)
            self.assertEqual(value.status(done), value.status(base))
            for name, at, _old, _new in owner.sites():
                with self.subTest(site=name):
                    off = owner.rdata.offset_of(done, at)
                    broken = done[:off + 1] + bytes([done[off + 1] ^ 1]) + done[off + 2:]
                    self.assertEqual(owner.status(broken), "foreign")
                    with self.assertRaises(owner.TradeSlotsError):
                        owner.apply(broken)

    def test_the_computers_own_limit_is_untouched(self):
        """The count to three and the counter-offer's call of it."""
        retail, done = retail_bytes(), owner.apply(retail_bytes())[0]
        for at, size in ((owner.LIMIT, 0x90), (0x2BC090, 0x2F0), (0x2BB7F0, 0x230)):
            self.assertEqual(XbeImage(done).read(at, size), XbeImage(retail).read(at, size))
        self.assertEqual(XbeImage(done).read(0x2BC0C6, 5), owner._call(0x2BC0C6, owner.LIMIT))

    def test_the_build_option(self):
        plan = build.BuildPlan(source="source", target="copy")
        self.assertIs(plan.trade_slots, False)
        # on only where the new player tables are on: the old trade page shows three items a side
        self.assertEqual({name for name, preset in build.PRESETS.items() if preset["trade_slots"]},
                         {name for name in ("softdrink_experimental",)
                          if build.PRESETS[name].get("roster_table") is True and "trade_slots" in build.MENUS_ON})
        data, written = retail_bytes(), []
        receipt = {"steps": [], "result": {}}
        with patch.object(build, "_xbe_bytes", side_effect=lambda _t: written[-1] if written else data), \
                patch.object(build, "_write_xbe_bytes", side_effect=lambda _t, b: written.append(b)):
            build._apply_trade_slots(plan, Path("copy"), receipt, lambda *_: None)
            self.assertEqual((written, receipt["result"]), ([], {}))
            build._apply_trade_slots(build.BuildPlan(source="source", target="copy", trade_slots=True), Path("copy"), receipt,
                                     lambda *_: None)
        self.assertEqual((written, receipt["result"]), ([owner.apply(data)[0]], {"trade_slots": "applied"}))

    def test_the_build_refuses_it_without_the_new_trade_page(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "source.iso"), Path(folder, "copy.iso")
            source.write_bytes(b"a disc")
            plan = build.BuildPlan(source=str(source), target=str(target), trade_slots=True)
            with self.assertRaisesRegex(ValueError, "need the new player tables"):
                build.build(plan)
            self.assertEqual((source.read_bytes(), target.exists()), (b"a disc", False))
            # with the page this check lets it through; plain text is no disc, so something later stops
            page = {"roster_table": True} if "roster_table" in build.BuildPlan.__dataclass_fields__ else {}
            with patch.object(build.BuildPlan, "roster_table", True, create=True), self.assertRaises(Exception) as other:
                build.build(build.BuildPlan(source=str(source), target=str(target), trade_slots=True, **page))
            self.assertNotIn("new player tables", str(other.exception))
            self.assertFalse(target.exists())


class Judge(value_tests.ValueTests):
    """The original roster with the franchise economy and the trade values, in the off-season."""

    LOW, HIGH = .6, 1.12             # offered / asked where the interest is not yet at its ends (0 and 1)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.before, cls.after = cls.payload, owner.apply(cls.payload)[0]

    def setUp(self):
        self.payload = self.after
        super().setUp()
        self.men = [p for p in self.league if self.league[p][1] not in value_tests.KICKERS and self.m.get(p + 0x24) & 15
                    and not self.m.get(p + 0x20) >> 31 and self.m.get(p + 0x24) & 0x70000000 != 0x40000000
                    and not self.m.uc.mem_read(p + 8, 1)[0] & 8]
        self.price = {p: self.worth(p) for p in self.men}

    def old(self, on):
        """The same machine with the sums as they were (they have not run yet, so nothing is cached)."""
        self.m.uc.mem_write(owner.SUMS, dict((n, new if on else old) for n, _at, old, new in owner.sites())["sums"])
        self.m.uc.ctl_remove_cache(owner.SUMS - 0x40, owner.SUMS + 0x40)

    def pick(self, word):
        self.m.uc.mem_write(WORD, struct.pack("<H", word))
        return self.m.call(0x2BAB20, args=(WORD,), budget=10**6)

    def answer(self, give, picks, get, their_picks=()):
        """The computer's interest, with picks in the record as well."""
        m = self.m
        m.uc.mem_write(OFFER, bytes(60))
        m.put(OFFER, 1)
        for side, men, words, club in ((8, give, picks, OWN), (0x20, get, their_picks, self.league[get[0]][0])):
            m.put(OFFER + side, self.club(club))
            for i, p in enumerate(men):
                m.put(OFFER + side + 4 + 4 * i, p)
            for i, w in enumerate(words):
                m.uc.mem_write(OFFER + side + 16 + 2 * i, struct.pack("<H", w))
        m.uc.mem_write(value_tests.REASON, bytes(400))
        m.call(0x2BB760, ecx=OFFER, edx=value_tests.REASON, budget=10**9)
        self.assertEqual(bytes(m.uc.mem_read(value_tests.REASON, 2)), b"\0\0")
        m.uc.mem_write(0x347897, b"\xd9\x1d" + struct.pack("<I", value_tests.REASON + 0x900) + b"\xc3")
        m.call(0x347897)
        return m.f32(value_tests.REASON + 0x900)

    def pile(self, limit, club):
        """The three dearest men of three positions whose price is at most ``limit``."""
        out, seen = [], set()
        for p in sorted(self.men, key=lambda p: -self.price[p]):
            pos = self.league[p][1]
            if self.price[p] <= limit and pos not in seen and self.league[p][0] != club:
                out.append(p)
                seen.add(pos)
        return out[:3]

    def test_a_pile_of_small_items_buys_no_star(self):
        """Six items whose sum is above the star's price, the best three far below it: a yes before, a no now."""
        limit = self.m.f32(value_tests.YES)
        picks = [2 | OWN << 6, 3 | OWN << 6, 4 | OWN << 6]
        words = [self.pick(w) for w in picks]
        tried = 0
        for star in sorted((p for p in self.men if self.league[p][2] >= 90 and self.league[p][0] != OWN),
                           key=lambda p: self.price[p])[::6]:
            men = self.pile(self.price[star] // 5, self.league[star][0])
            items = sorted([self.price[p] for p in men] + words, reverse=True)
            if len(men) < 3 or sum(items) < 1.05 * self.price[star] or 1.05 * sum(items[:3]) > .95 * self.price[star]:
                continue
            tried += 1
            self.old(True)
            self.assertLess(self.answer(men, picks, [star]), limit)
            self.old(False)
            self.assertGreaterEqual(self.answer(men, picks, [star]), limit)
        self.assertGreaterEqual(tried, 3)

    def test_the_sum_is_the_best_three_and_little_of_the_rest(self):
        """Interest = 2.5 * (offered - asked) / (offered + asked) + 0.8, so the offered sum can be read from it. What the
        other side gives beyond its best three counts one for one."""
        def sums(star, rounds, words):
            """The six items' prices, what the club is asked for, and what the offer should count as."""
            club = self.league[star][0]
            items = sorted([self.price[p] for p in self.pile(self.price[star] // 4, club)]
                           + [self.pick(r | OWN << 6) for r in rounds], reverse=True)
            asked = sorted([self.price[star]] + [self.pick(r | club << 6) for r in words], reverse=True)
            free = min(sum(items[3:]), sum(asked[3:]))
            return items, asked, sum(items[:3]) + free + min((sum(items[3:]) - free) / 8, sum(items[:3]) / 20)

        cases = 0
        for star in sorted((p for p in self.men if self.league[p][2] >= 88 and self.league[p][0] != OWN), key=lambda p: self.price[p]):
            club = self.league[star][0]
            men = self.pile(self.price[star] // 4, club)
            for rounds, words in (((3, 4, 5), ()), ((4, 5, 6), ()), ((3, 4, 5), (5, 6, 7)), ((4, 5, 6), (5, 6, 7))):
                items, asked, want = sums(star, rounds, words)
                if len(men) < 3 or not self.LOW < want / sum(asked) < self.HIGH or (words and not sum(asked[3:])):
                    continue
                got = (self.answer(men, [r | OWN << 6 for r in rounds], [star], [r | club << 6 for r in words]) - .8) / 2.5
                self.assertAlmostEqual((1 + got) / (1 - got) * sum(asked) / want, 1, delta=.004)
                cases |= 1 if not words else 2
            if cases == 3:
                break
        self.assertEqual(cases, 3)

    def spare(self, club, pos):
        """Men of a club at a position above the number it keeps, the table of the club's own refusal (0x2BC380)."""
        self.m.call(0x2BD880, ecx=0x3007200, edx=self.club(club), budget=10**7)
        return struct.unpack("<17i", self.m.uc.mem_read(0x3007200, 68))[pos]

    def test_a_cheap_man_at_the_stars_position_takes_one_of_the_three_places(self):
        """Only where the club would refuse without him: it gives up its last spare man there."""
        seen = set()
        for star in sorted((p for p in self.men if self.league[p][2] >= 85 and self.league[p][0] != OWN), key=lambda p: self.price[p]):
            club, pos, _rating = self.league[star]
            needed = self.spare(club, pos) <= 0
            if needed in seen:
                continue
            cheap = min((p for p in self.men if self.league[p][1] == pos and self.league[p][0] != club), key=lambda p: self.price[p])
            others = [p for p in self.pile(self.price[star] // 3, club) if self.league[p][1] != pos][:2]
            for first in (1, 2, 3, 4, 5):
                picks = [r | OWN << 6 for r in (first, first + 1, first + 2)]
                items = sorted([self.price[p] for p in others] + [self.pick(w) for w in picks], reverse=True)
                three = self.price[cheap] + sum(items[:2]) if needed else sum(items[:3])
                left = self.price[cheap] + sum(items) - three
                want = three + min(left / 8, three / 20)
                if len(others) == 2 and self.price[cheap] < items[2] and self.LOW < want / self.price[star] < self.HIGH:
                    break
            else:
                continue
            seen.add(needed)
            got = (self.answer([cheap, *others], picks, [star]) - .8) / 2.5
            self.assertAlmostEqual((1 + got) / (1 - got) * self.price[star] / want, 1, delta=.006)
            if len(seen) == 2:
                break
        self.assertEqual(seen, {False, True})

    def test_three_items_and_even_trades_are_judged_as_before(self):
        a, b = [], []
        for p in sorted((p for p in self.men if self.league[p][0] == OWN), key=lambda p: -self.price[p]):
            q = min((q for q in self.men if self.league[q][0] == 8 and self.league[q][1] == self.league[p][1] and q not in b),
                    key=lambda q: abs(self.price[q] - self.price[p]), default=None)
            if q and self.league[p][1] not in [self.league[x][1] for x in a]:
                a.append(p)
                b.append(q)
        mine, theirs = [2 | OWN << 6, 4 | OWN << 6, 6 | OWN << 6], [2 | 8 << 6, 4 | 8 << 6, 6 | 8 << 6]
        cases = [(a[:3], [], b[:3], []), (a[3:4], mine[:2], b[4:5], []), (a[5:7], mine[1:2], b[5:8], theirs[:1]),
                 (a[2:3], [], b[2:5], theirs), (a[4:5], mine[:1], b[4:7], theirs[1:])]
        self.old(True)
        new = [self.answer(*case) for case in cases]
        even = self.answer(a[:3], mine, b[:3], theirs)
        self.old(False)
        self.assertEqual([self.answer(*case) for case in cases], new)
        self.assertGreater(len(set(new)), 2)
        self.assertAlmostEqual(self.answer(a[:3], mine, b[:3], theirs), even, delta=.06)


for _name in [n for n in dir(Judge) if n.startswith("test_") and n in dir(value_tests.ValueTests)]:
    setattr(Judge, _name, None)                                          # its own file runs those
JudgeTests = unittest.skipUnless(HAVE_UC, "unicorn is needed")(Judge)
del Judge


class Trades(squads.PracticeSquadTests):
    """The Player Trade screen's own calls, in the season, with the squads of 16 and the Injured Reserve screen's trade."""

    YES = ["The trade has been accepted."]                               # the game's own words after any trade that went through

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payload = owner.apply(cls.payload)[0]

    def record(self, give, get):
        m = self.m
        m.uc.mem_write(OFFER, bytes(60))
        m.put(OFFER, 1)
        for club, side, (men, picks) in ((squads.ME, 8, give), (self.THEM, 0x20, get)):
            m.put(OFFER + side, self.club(club))
            for i in range(men):
                m.put(OFFER + side + 4 + 4 * i, self.active(club)[20 + i])
            for i, r in enumerate(picks):
                m.uc.mem_write(OFFER + side + 16 + 2 * i, struct.pack("<H", r | club << 6))
        m.uc.mem_write(0xCB8C61, b"\0")
        m.told.clear()

    def confirm(self, give, get):
        self.full(squads.ME)
        self.full(self.THEM)
        self.reset()
        self.record(give, get)
        before = [self.active(c) for c in (squads.ME, self.THEM)] + [self.squad(c) for c in (squads.ME, self.THEM)]
        rows = self.m.get(0xE3F06C)
        self.m.call(0x348150, ecx=MANAGER, budget=900_000_000)
        self.whole()
        after = [self.active(c) for c in (squads.ME, self.THEM)] + [self.squad(c) for c in (squads.ME, self.THEM)]
        self.assertEqual(before[2:], after[2:])
        owners = lambda club, rounds: {self.read(0xE3C094 + 32 * r + club, 1)[0] for r in rounds}
        return before, after, owners, self.m.get(0xE3F06C) - rows

    def test_a_side_takes_three_players_and_three_picks(self):
        """In any order; the fourth of a kind is refused, and the words say so for a player."""
        m = self.m
        self.record((0, ()), (0, ()))
        got = []
        for i in range(4):
            got.append(bool(m.call(0x2BBF40, ecx=1, edx=OFFER, args=(self.club(squads.ME), self.active(squads.ME)[20 + i], MANAGER),
                                   budget=10**8)))
        self.assertEqual(m.told, ["This trade's slots are full."])
        for r in range(1, 5):
            m.uc.mem_write(WORD, struct.pack("<H", r | squads.ME << 6))
            got.append(bool(m.call(0x2BBE80, ecx=1, edx=OFFER, args=(self.club(squads.ME), WORD), budget=10**8)))
        self.assertEqual(got, [True] * 3 + [False] + [True] * 3 + [False])
        self.assertEqual([m.get(OFFER + 12 + 4 * i) for i in range(3)], self.active(squads.ME)[20:23])
        self.assertEqual(struct.unpack("<3H", self.read(OFFER + 0x18, 6)), tuple(r | squads.ME << 6 for r in (1, 2, 3)))
        # the save's 34 bytes and back
        m.uc.mem_write(0x3007000, bytes(0x180))
        m.call(0x2D0610, ebx=OFFER, esi=0x3007000, budget=10**7)
        m.call(0x2D06D0, esi=0x3007100, edi=0x3007000, budget=10**7)
        for at, size in ((0, 4), (8, 22), (0x20, 22)):
            self.assertEqual(self.read(0x3007100 + at, size), self.read(OFFER + at, size))

    def test_three_and_three_for_three_and_three(self):
        before, after, owners, rows = self.confirm((3, (1, 2, 3)), (3, (4, 5, 6)))
        self.assertEqual(self.m.told, self.YES)
        self.assertEqual(set(after[0]) - set(before[0]), set(before[1][20:23]))
        self.assertEqual(set(after[1]) - set(before[1]), set(before[0][20:23]))
        self.assertEqual((owners(squads.ME, (1, 2, 3)), owners(self.THEM, (4, 5, 6))), ({self.THEM}, {squads.ME}))
        self.assertEqual(rows, 12)                                       # the transaction list has a row for each

    def test_a_roster_too_full_is_told_and_nothing_moves(self):
        before, after, owners, rows = self.confirm((1, ()), (3, (1, 2, 3)))
        self.assertEqual(self.m.told, ["This trade puts you at 55 players. Release or place someone on Injured Reserve first."])
        self.assertEqual((after, rows, owners(self.THEM, (1, 2, 3))), (before, 0, {self.THEM}))

    def test_six_for_one_and_six_for_a_pick_keep_the_limits(self):
        for get, sizes in (((1, ()), (51, 53)), ((0, (1,)), (50, 53))):
            with self.subTest(get=get):
                before, after, owners, _rows = self.confirm((3, (1, 2, 3)), get)
                self.assertEqual((self.m.told, tuple(map(len, after[:2]))), (self.YES, sizes))
                self.assertEqual(owners(squads.ME, (1, 2, 3)), {self.THEM})


for _name in [n for n in dir(Trades) if n.startswith("test_") and n in dir(squads.PracticeSquadTests)]:
    setattr(Trades, _name, None)
TradeTests = unittest.skipUnless(HAVE_UC, "unicorn is needed")(Trades)
del Trades


if __name__ == "__main__":
    unittest.main()
