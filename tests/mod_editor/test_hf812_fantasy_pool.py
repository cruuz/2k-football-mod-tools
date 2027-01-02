"""Hotfix 81.2: a fantasy draft keeps every man of the league (nfl2k5_fantasy_pool).

The pinned USA retail default.xbe (skipped when absent) gets the three routines; then Unicorn runs the draft page's own loops over the
32 clubs (0x36F450, its calls into the free agent list and all) on a league as large as the 2026 roster, and the draft's end. Counted in
the running game on v0.10.1: 1,098 free agents and 1,689 men on clubs before the draft, 287 of them in no list when it opened.
"""
from collections import Counter
from pathlib import Path
import random
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_fantasy_pool as pool, nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
from tests.mod_editor.test_hf811_overturn_log import Machine as Base
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    x86 = None

WORK = 0x4000000
LEAGUE, LIST, MEN, STACK, STOP = WORK, WORK + 0x1000, WORK + 0x10000, WORK + 0xE0000, WORK + 0xFFF00
LEAGUE_AT = 0xB72918                                       # the game's pointer to the league
QB, K, P = 0, 1, 2


class League(Base):
    """MEN = [(position, skill)]; the first FREE of them are free agents, CLUBS are the next ones in order."""
    def __init__(self, payload, men, free):
        super().__init__(payload)
        self.uc.mem_map(WORK, 0x100000)
        self.men, self.count = men, len(men)
        self.uc.mem_write(MEN, b"".join(bytes([skill]) * 0x35 + bytes([position]) + bytes([skill]) * 30 for position, skill in men))
        self.u32(LEAGUE_AT, LEAGUE)
        for at, value in ((0, len(men)), (4, MEN), (0x38, free), (0x3C, LIST)):
            self.u32(LEAGUE + at, value)
        self.uc.mem_write(LIST, b"".join(struct.pack("<I", MEN + 84 * k) for k in range(free)) + b"\xee" * 16)
        self.uc.mem_write(pool.TITLE, b"\xc3")               # the page's title is not this test's business
        self.u32(pool.NEXT_PAGE, STOP)                        # what follows the draft

    def run(self, at, ecx=0, edx=0):
        keep = dict(EBX=0x11, EBP=0x22, ESI=0x33, EDI=0x44)
        self.u32(STACK, STOP)
        for name, value in dict(keep, ESP=STACK, ECX=ecx, EDX=edx).items():
            self.uc.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        self.uc.emu_start(at, STOP, count=40_000_000)
        reg = lambda name: self.uc.reg_read(getattr(x86, "UC_X86_REG_" + name))
        assert reg("EIP") == STOP and {name: reg(name) for name in keep} == keep
        return reg("EAX"), reg("ESP") - STACK

    def site(self, at):
        """Where the call or jump of a site goes."""
        return at + 5 + struct.unpack("<i", self.uc.mem_read(at + 1, 4))[0]

    def open(self):
        self.run(self.site(pool.OPEN_SITE))

    def add(self, man, site=pool.CLUB_SITE):
        return self.run(self.site(site), LEAGUE + 0x38, MEN + 84 * man)[0]

    def draft(self, picks, rng):
        """PICKS men of the list go to a club; the others keep their order."""
        left = self.listed()
        for _ in range(picks):
            left.pop(rng.randrange(len(left)))
        self.u32(LEAGUE + 0x38, len(left))
        self.uc.mem_write(LIST, b"".join(struct.pack("<I", MEN + 84 * man) for man in left))

    def close(self):
        self.run(pool.CLOSE_SITE)

    def listed(self):
        count = self.u32(LEAGUE + 0x38)
        assert bytes(self.uc.mem_read(LIST + 4 * pool.CAPACITY, 16)).strip(b"\0\xee") == b""
        return [(at - MEN) // 84 for at in struct.unpack(f"<{count}I", self.uc.mem_read(LIST, 4 * count))]

    def rating(self, man):
        """The game's own rating of a man, as the routine reads it."""
        self.uc.mem_write(STACK + 0x100, b"\xe8" + struct.pack("<i", pool.RATING - STACK - 0x105) + b"\xd9\x1d" + struct.pack("<I", STACK + 0x200) + b"\xc3")
        self.run(STACK + 0x100, MEN + 84 * man)
        return struct.unpack("<f", self.uc.mem_read(STACK + 0x200, 4))[0]


class RegistrationTests(unittest.TestCase):
    def test_last_late_owner_for_every_build(self):
        self.assertEqual(space.LATE_OWNERS[-1], pool.OWNER)
        self.assertEqual(space.dormant_union()[-2:], pool.REQUESTS)
        needs = {row[0]: row[2] for row in mod_build._LATE_OWNER_OPTIONS}[pool.OWNER]
        for on in (False, True):
            self.assertIs(needs(type("Plan", (), {"fantasy_pool": on})), on)
        self.assertIn("fantasy_pool", budget.PROFILE_64_ON)
        self.assertEqual(mod_build._V09_CATCH_UP[-1], ("fantasy_pool", pool.OWNER, "previous", "apply"))

    def test_the_code_fits(self):
        code = pool.code_for(0x1676120, 0x1677000)
        self.assertEqual(len(code), pool.CODE_SIZE)
        self.assertEqual(len(code.rstrip(b"\xcc")), 287)
        self.assertEqual(pool.DATA_SIZE, 4 + pool.MAX_MEN // 8 + 12)


@unittest.skipIf(x86 is None, "unicorn is not installed")
class DraftTests(unittest.TestCase):
    FREE, CLUBS = 1098, 1689                                 # v0.10.1 Full

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.before = space.apply(cls.retail, (("nfl2k5_overturn_log", "code", 112, 16), ("nfl2k5_overturn_log", "data", 16, 16)), scaleout=True)[0]
        cls.after, cls.receipt = pool.apply(cls.retail)

    def league(self, payload, free=FREE, clubs=CLUBS, seed=1):
        rng = random.Random(seed)
        # in every 32 men a passer, a kicker, a punter and a fullback, the others by turns, as in the game's own rosters
        kinds = [0, 1, 2, 8] + [3, 4, 5, 6, 7, 9, 11, 12, 13, 14, 15, 16] * 2 + [3, 4, 15, 16]
        men = [(kinds[k % 32], rng.randrange(20, 70) if k < free else rng.randrange(40, 99)) for k in range(free + clubs)]
        return League(payload, men, free)

    def fill(self, game, free, clubs):
        answers = Counter()
        for man in range(free, free + clubs):
            answers[game.add(man, pool.CLUB_SITE if man % 7 else pool.EXTRA_SITE)] += 1
        return answers

    def waiting(self, game):
        state = int(self.receipt["data_va"], 16)
        bits = bytes(game.uc.mem_read(state + 4, pool.MAX_MEN // 8))
        return [k for k in range(pool.MAX_MEN) if bits[k >> 3] >> (k & 7) & 1]

    def test_status(self):
        self.assertEqual([pool.status(p) for p in (self.retail, self.before, self.after)], ["retail", "previous", "applied"])
        self.assertEqual(pool.apply(self.after)[1]["status"], "already_applied")
        in_place, receipt = pool.apply(self.before)
        self.assertEqual((pool.status(in_place), receipt["status"]), ("applied", "applied"))

    def test_a_foreign_site_or_code_is_refused(self):
        code = int(self.receipt["code_va"], 16)
        for va in (pool.OPEN_SITE + 1, pool.CLUB_SITE + 1, pool.EXTRA_SITE + 1, pool.CLOSE_SITE, code + 40, 0x36F4B8, 0x242582, pool.RATING):
            strange = bytearray(self.after)
            strange[rdata.offset_of(self.after, va)] ^= 1
            self.assertEqual(pool.status(bytes(strange)), "foreign", hex(va))
            with self.assertRaises(pool.FantasyPoolError):
                pool.apply(bytes(strange))

    def test_the_2004_game_loses_the_last_men(self):
        game = self.league(self.retail)
        answers = self.fill(game, self.FREE, self.CLUBS)
        self.assertEqual(answers, {1: 1402, 0: 287})
        self.assertEqual(game.listed(), list(range(2500)))    # the last clubs are in no list

    def test_every_man_stays_and_the_weakest_free_agents_wait(self):
        game = self.league(self.after)
        everybody = set(range(self.FREE + self.CLUBS))
        game.open()
        self.assertEqual(self.fill(game, self.FREE, self.CLUBS), {1: self.CLUBS})
        listed, waits = game.listed(), self.waiting(game)
        self.assertEqual((len(listed), len(waits)), (2500, 287))
        self.assertEqual(sorted(listed + waits), sorted(everybody))
        self.assertTrue(all(man < self.FREE for man in waits), "a club's man waits")
        self.assertEqual([m for m in listed if m >= self.FREE], list(range(self.FREE, self.FREE + self.CLUBS)))
        in_pool = Counter(game.men[m][0] for m in listed)
        whole = Counter(position for position, _ in game.men)
        for position, count in in_pool.items():
            self.assertGreaterEqual(count, min(whole[position], pool.KEEP_PER_POSITION), position)
        for position in (QB, K, P, 8):                         # 88 of each in this league: nobody of them waits
            self.assertEqual(in_pool[position], whole[position])
        worst = {p: min(game.rating(m) for m in listed if m < self.FREE and game.men[m][0] == p) for p in {game.men[m][0] for m in waits}}
        self.assertTrue(all(game.rating(m) <= worst[game.men[m][0]] for m in waits), "a better man waits than one who stays")
        # 48 rounds, then the end
        game.draft(48 * 32, random.Random(7))
        left = game.listed()
        game.close()
        after = game.listed()
        self.assertEqual(after, left + waits)
        self.assertEqual(len(after), 2787 - 48 * 32)
        self.assertEqual(self.waiting(game), [])
        game.close()                                           # twice is harmless
        self.assertEqual(game.listed(), after)

    def test_a_roster_that_fits_is_the_2004_pool(self):
        for free in (402, 800, 811):                            # LITE's own free agents, and the last one that fits
            old, new = self.league(self.retail, free), self.league(self.after, free)
            new.open()
            self.assertEqual(self.fill(old, free, self.CLUBS), self.fill(new, free, self.CLUBS))
            self.assertEqual(old.listed(), new.listed())
            self.assertEqual(self.waiting(new), [])
            new.close()
            self.assertEqual(old.listed(), new.listed())

    def test_a_draft_left_half_way_leaves_nobody_for_the_next_league(self):
        game = self.league(self.after)
        game.open()
        self.fill(game, self.FREE, self.CLUBS)
        self.assertEqual(len(self.waiting(game)), 287)
        game.u32(LEAGUE + 0x38, 500)                            # the game throws the league away and makes a new one
        game.open()
        self.assertEqual(self.waiting(game), [])
        game.close()
        self.assertEqual(len(game.listed()), 500)

    def test_more_free_agents_than_the_guard_allows(self):
        """A pool full of passers and a roster with a full list: somebody always waits, nobody is lost and it always ends."""
        for free, clubs, positions in ((2500, 12, (0,)), (2500, 20, tuple(range(10)) + tuple(range(11, 17))), (20, 2510, (3, 1))):
            men = [(positions[k % len(positions)], 30 + k % 60) for k in range(free + clubs)]
            game = League(self.after, men, free)
            game.open()
            self.assertEqual(self.fill(game, free, clubs), {1: clubs})
            listed = game.listed()
            self.assertEqual((len(listed), sorted(listed + self.waiting(game))), (2500, list(range(free + clubs))))


if __name__ == "__main__":
    unittest.main()
