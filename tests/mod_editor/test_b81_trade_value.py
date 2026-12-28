"""b81: what a man is worth in a trade (mod_editor/core/nfl2k5_trade_value.py). Unicorn, the game's own trade code."""
from __future__ import annotations

import json
from pathlib import Path
import re
import struct
import unittest

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_trade_value as owner
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_b81_injured_reserve_screen import HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes, retail_roster

ROOT = Path(__file__).resolve().parents[2]
OFFER, REASON, YES = 0xE3C27C, 0x3006000, 0x5156A4
WORTH = (300, 320, 340, 430, 600, 1000, 2000, 4200, 6500, 7800, 9000)
KICKERS = {1, 2, 8}


class SiteTests(unittest.TestCase):
    def test_the_replaced_routine_is_dead(self):
        """No call, jump or pointer into it anywhere in the original executable, and code ends right in front of it."""
        payload = retail_bytes()
        image = XbeImage(payload)
        low, high = owner.VA, owner.VA + owner.DEAD_SIZE
        self.assertIn(image.read(low - 1, 1), (b"\x90", b"\xc3"))
        self.assertLessEqual(len(owner.CODE), owner.DEAD_SIZE)
        self.assertEqual((len(owner.RETAIL), image.read(low, len(owner.RETAIL))), (len(owner.CODE), owner.RETAIL))
        base = struct.unpack_from("<I", payload, 0x104)[0]
        count, table = struct.unpack_from("<II", payload, 0x11C)
        found = []
        for i in range(count):
            va, _size, raw, length = struct.unpack_from("<4I", payload, table - base + 56 * i + 4)
            data = payload[raw:raw + length]
            for hit in re.finditer(rb"[\xe8\xe9]|\x0f[\x80-\x8f]", data):
                end = hit.end() + 4
                if end <= len(data) and not low <= va + hit.start() < high:
                    if low <= (va + end + struct.unpack_from("<i", data, hit.end())[0]) & 0xFFFFFFFF < high:
                        found.append(hex(va + hit.start()))
            for at in range(len(data) - 3):
                if data[at + 2] == low >> 16 and data[at + 3] == 0 and low <= int.from_bytes(data[at:at + 4], "little") < high:
                    found.append("pointer " + hex(va + at))
        self.assertEqual(found, [])

    def test_states(self):
        retail = retail_bytes()
        self.assertEqual((owner.status(retail), owner.apply(retail)[0]), ("not_needed", retail))
        base = economy.apply(retail)[0]
        self.assertEqual(owner.status(base), "retail")
        done, receipt = owner.apply(base)
        self.assertEqual((owner.status(done), economy.status(done), receipt["status"]), ("applied", "applied", "applied"))
        self.assertEqual(owner.apply(done)[0], done)
        at = owner.rdata.offset_of(done, owner.CALLS[1][1])
        self.assertEqual(owner.status(done[:at + 1] + b"\0" + done[at + 2:]), "foreign")
        for _name, at, old, new in owner.BLOCK:
            self.assertEqual((XbeImage(base).read(at, 5), XbeImage(done).read(at, 5)), (owner._call(at, old), owner._call(at, new)))

    def test_the_turning_ages_are_the_economys(self):
        ages = json.loads((ROOT / "data/nfl2k5_franchise_economy.json").read_text())["revision_10"]["aging"]["decline_age"]
        self.assertTrue(bytes(ages) in owner.CODE and struct.pack("<11H", *WORTH) in owner.CODE)


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class ValueTests(unittest.TestCase):
    """The original roster in a league with the franchise economy, in the off-season (no roster limit in the way)."""

    @classmethod
    def setUpClass(cls):
        cls.payload = owner.apply(economy.apply(retail_bytes())[0])[0]
        assert owner.status(cls.payload) == "applied"

    def setUp(self):
        m = self.m = Machine(self.payload)
        m.load_retail_roster(retail_roster())
        for va, value in ((0xE576A0, 2), (0xE576A4, 1), (0xE576B4, 1), (0xE3C278, 75300), (0xE3C0A0, self.club(15))):
            m.put(va, value)
        self.league = {}
        for c in range(32):
            m.put(self.club(c) + 0x124, 0)                               # no payroll: the cap refuses nothing here
            for i in range(m.uc.mem_read(self.club(c) + 0x11C, 1)[0]):
                p = m.get(self.club(c) + 4 * i)
                self.league[p] = (c, m.uc.mem_read(p + 0x35, 1)[0], m.call(0x246D90, ecx=p, edx=0, budget=10**7))

    def club(self, c):
        return self.m.team_base + 500 * c

    def worth(self, p, at=owner.VA):
        return self.m.call(at, ecx=p, edx=0, args=(1, 1, self.m.get(p + 0x24) & 15), budget=10**9) & 0xFFFF

    def frame(self, p):
        """Rating and age alone."""
        _c, pos, rating = self.league[p]
        step = min(max(rating, 50), 99) - 50
        base = WORTH[step // 5] + (WORTH[step // 5 + 1] - WORTH[step // 5]) * (step % 5) // 5
        ages = json.loads((ROOT / "data/nfl2k5_franchise_economy.json").read_text())["revision_10"]["aging"]["decline_age"]
        over = max(0, self.m.call(0x1B6CB0, args=(p,), ecx=p, budget=10**7) - ages[pos])
        return base * (256 - min(192, (3 * over * over + 3) // 4)) >> 8

    def interest(self, give, get):
        m = self.m
        m.uc.mem_write(OFFER, bytes(60))
        m.put(OFFER, 1)
        for side, rows in ((8, give), (0x20, get)):
            m.put(OFFER + side, self.club(self.league[rows[0]][0]))
            for i, p in enumerate(rows):
                m.put(OFFER + side + 4 + 4 * i, p)
        m.uc.mem_write(REASON, bytes(400))
        m.call(0x2BB760, ecx=OFFER, edx=REASON, budget=10**9)
        self.assertEqual(bytes(m.uc.mem_read(REASON, 2)), b"\0\0")       # no other reason than the value
        m.uc.mem_write(0x347897, b"\xd9\x1d" + struct.pack("<I", REASON + 0x900) + b"\xc3")
        m.call(0x347897)
        return m.f32(REASON + 0x900)

    def test_rating_and_age_frame_price_and_contract(self):
        some = sorted(self.league, key=lambda p: -self.league[p][2])[::40]
        self.assertGreater(len(some), 30)
        for p in some:
            old, new, base = self.worth(p, owner.VALUE), self.worth(p), self.frame(p)
            low, high = base * 220 >> 8, base * 320 >> 8
            if self.league[p][1] in KICKERS:
                self.assertEqual(new, old)                               # the economy's price of a kicker, punter or fullback
                continue
            want = low - (low - old >> 3) if old < low else high + (old - high >> 3) if old > high else old
            self.assertEqual(new, max(1, want))
            self.assertGreaterEqual(new, base * 3 // 4 - 1)          # never less than three quarters of rating and age

    def test_a_bad_contract_no_longer_makes_a_star_worthless(self):
        m = self.m
        star = max((p for p in self.league if self.league[p][1] not in KICKERS), key=lambda p: self.league[p][2])
        m.uc.mem_write(star + 10, struct.pack("<H", 60000))
        m.uc.mem_write(star + 0x24, bytes([m.uc.mem_read(star + 0x24, 1)[0] & 0xF0 | 4]))
        m.uc.mem_write(star + 0x27, bytes([m.uc.mem_read(star + 0x27, 1)[0] & 0xF0 | 4]))
        self.assertEqual(self.worth(star, owner.VALUE), 1)
        self.assertGreaterEqual(self.worth(star), self.frame(star) * 3 // 4 - 1)

    def test_no_star_for_one_solid_starter(self):
        """The cheapest stars against the most valuable starters. The two oldest stars, Rod Woodson (40) and Aeneas Williams
        (37), can be had for one, in the original game as well (86 of 37,687 pairs there, 88 here, the same two men)."""
        men = [p for p in self.league if self.league[p][1] not in KICKERS and self.m.get(p + 0x24) & 15
               and not self.m.get(p + 0x20) >> 31]
        age = {p: self.m.call(0x1B6CB0, args=(p,), ecx=p, budget=10**7) for p in men if self.league[p][2] >= 90}
        self.assertEqual(sorted(a for a in age.values() if a >= 37), [37, 40])
        stars = sorted((p for p in age if age[p] < 37), key=self.worth)[:3]
        solid = sorted((p for p in men if 74 <= self.league[p][2] <= 80), key=self.worth)[-3:]
        limit = self.m.f32(YES)
        for star in stars:
            for man in solid:
                if self.league[star][0] != self.league[man][0]:
                    self.assertLess(self.interest([man], [star]), limit)
        self.assertGreaterEqual(self.interest(stars[-1:], [p for p in solid if self.league[p][0] != self.league[stars[-1]][0]][:1]),
                                limit)                                 # and a star for him is welcome

    def test_a_kicker_punter_or_fullback_buys_no_starter(self):
        """12/26: rated by number alone a fullback rated 91 at 36 bought an edge rusher rated 81, a punter rated 97 even more."""
        limit = self.m.f32(YES)
        fit = [p for p in self.league if self.m.get(p + 0x24) & 15]
        for pos in sorted(KICKERS):
            best = max((p for p in fit if self.league[p][1] == pos), key=lambda p: self.league[p][2])
            self.assertEqual(self.worth(best), self.worth(best, owner.VALUE))
            for end in sorted((p for p in fit if self.league[p][1] == 16 and 80 <= self.league[p][2] <= 84
                               and self.league[p][0] != self.league[best][0]), key=self.worth)[-3:]:
                self.assertLess(self.interest([best], [end]), limit)

    def block(self, man, club, person):
        """One computer club looks at one man on the block; the offers it makes, as (men, sum of their worth)."""
        m, slot = self.m, OFFER + 60
        m.put(0xE3C0A0, self.club(person))
        m.put(0xE576AC, 32)                                              # the league's clubs, and which one a person has
        for c in range(32):
            m.put(0xE5786C + 4 * c, self.club(c))
            m.put(0xE5775C + 4 * c, c == person)
        m.uc.mem_write(0xACEDA8, struct.pack("<f", 2.0))                 # it always looks
        m.uc.mem_write(OFFER, bytes(60 * 15))
        m.put(slot, 1)
        m.put(slot + 8, self.club(self.league[man][0]))
        m.put(slot + 12, man)
        m.uc.mem_write(slot + 0x36, b"\xfe" * 3)
        m.call(0x2BBA70, args=(self.club(club),), budget=10**9)
        for k in range(1, 15):
            at = OFFER + 60 * k
            if m.get(at) == 2:
                return at, [p for p in (m.get(at + 0x24 + 4 * i) for i in range(3)) if p]
        return None, []

    def test_a_club_takes_the_offer_it_made(self):
        """For the person's block each offer is worth less than his man and passes the game's own judgment on acceptance."""
        m, seen = self.m, 0
        limit = m.f32(YES)
        men = sorted((p for p in self.league if self.league[p][0] == 15 and self.league[p][1] not in KICKERS
                      and m.get(p + 0x24) & 15), key=self.worth)[-6:]
        for man in men[::2]:
            for club in (3, 9, 20, 27):
                at, got = self.block(man, club, 15)
                if not at:
                    continue
                seen += 1
                total = sum(map(self.worth, got))
                self.assertGreaterEqual(total, self.worth(man) * 5 // 8)
                self.assertLess(total, self.worth(man))
                self.assertGreaterEqual(self.interest([man], got), limit)
        self.assertGreater(seen, 4)

    def test_a_computer_clubs_block_works_as_before(self):
        """Same dice, same offers as the executable without the three calls."""
        man = max((p for p in self.league if self.league[p][0] == 15 and self.league[p][1] not in KICKERS), key=self.worth)
        def offers():
            found = []
            for club in (3, 9, 20):
                self.m.uc.mem_write(0xE5FCA0, dice)
                at, _got = self.block(man, club, 4)
                found.append(bytes(self.m.uc.mem_read(at, 60)) if at else None)
            return found
        dice = bytes(self.m.uc.mem_read(0xE5FCA0, 0x100))
        now = offers()
        for _name, at, old, _new in owner.BLOCK:
            self.m.uc.mem_write(at, owner._call(at, old))
        self.m.uc.ctl_flush_tb()
        self.assertEqual(now, offers())
        self.assertTrue(any(now))


if __name__ == "__main__":
    unittest.main()
