"""Step 6 of the offseason: one's own draft picks sign by themselves, the page lists the undrafted of this class. The game's own functions offline."""
import struct
import unittest

from tests.mod_editor import test_nfl2k5_roster_table as tables
from tests.mod_editor._elf32 import needs_elf32

RING, OFFERS, SCHEDULE, CONTRACTS = 0xE3F070, 0xE3C600, 0x522828, 0x540650
SIM, YOU = 0, 1


@needs_elf32
@unittest.skipUnless(tables.HAVE, "needs unicorn")
class Undrafted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.missing = None                                                    # said by every single case, so a run counts them as skipped
        try:
            cls.p = tables.load()
            for path in (cls.p.menus.XBE, cls.p.menus.ROSTER, cls.p.menus.FONTS):
                if not path.exists():
                    cls.missing = f"{path.name} is absent"
                    return
            cls.m = m = cls.p.Tables(cls.p.install, built=True)
        except ImportError as exc:
            cls.missing = str(exc)
            return
        m.season("MIN", 8)
        m.put(0xE576B8, 1)
        m.put(0xB72808, 0xCA000)                                             # the 128 MB roster's room, as the game's start leaves it
        cls.me = m.team(tables.MIN)
        for i in range(32):
            m.put(0xE5775C + 4 * i, int(i == tables.MIN))
        for va, v in {0xE576A4: 6, 0xE3C0A0: cls.me, 0xC177EC: 2, 0xE60134: 0, 0xE5A240 + 24: YOU}.items():
            m.put(va, v)
        cls.list = m.get(0xB72918) + 0x38
        for i in range(600):
            m.uc.mem_write(RING + 12 * i, bytes(12))
        for i in range(100):
            m.uc.mem_write(OFFERS + 16 * i, bytes(16))
        cls.told, cls.pages = [], []
        m.trap(0x14E520, lambda: cls.told.append(m.text_at(m.reg("EDX"))))
        m.trap(0x6E390, lambda: cls.pages.append(m.reg("EDX")))
        for _ in range(20):                                                  # the roster of the disc is a full one: down to 53
            n = m.uc.mem_read(cls.me + 0x11C, 1)[0]
            if n > 53:
                cls.release(cls.me, m.get(cls.me + 4 * (n - 1)))
        cls.areas = [(a, b + 1 - a) for a, b, _p in m.uc.mem_regions()]
        cls.kept = [bytes(m.uc.mem_read(a, n)) for a, n in cls.areas]

    @classmethod
    def release(cls, club, man):
        """The game's own release, as the roster page calls it."""
        n = cls.m.uc.mem_read(club + 0x11C, 1)[0]
        cls.m.call(0x2BD900, ecx=club, edx=man, args=(1, 1), budget=50_000_000)
        if cls.m.uc.mem_read(club + 0x11C, 1)[0] != n - 1:
            raise AssertionError(f"release refused at {n} men")

    def setUp(self):
        if self.missing:
            self.skipTest(self.missing)
        for (a, _n), data in zip(self.areas, self.kept):
            self.m.uc.mem_write(a, data)
        self.told.clear()
        self.pages.clear()

    def free(self):
        return [self.m.call(0x242500, ecx=self.list, edx=i) for i in range(self.m.call(0x2424F0, ecx=self.list))]

    def men(self):
        return [self.m.get(self.me + 4 * i) for i in range(self.m.uc.mem_read(self.me + 0x11C, 1)[0])]

    def years_pro(self, p, n):
        w = self.m.get(p + 0x24)
        self.m.put(p + 0x24, w & ~0x1F00 | n << 8)

    def klass(self, n=40, drafted=2):
        """The first n free agents are this year's class; the first ones of them were drafted and let go."""
        out = self.free()
        for i, p in enumerate(out):
            self.years_pro(p, 1 if i < n else 4)
        for i, p in enumerate(out[:drafted]):
            self.m.uc.mem_write(RING + 12 * (30 + i), struct.pack("<3I", 4 | i << 5, p, self.me))
        return out[drafted:n]

    def fill(self):
        """The club gets free agents until it takes no more."""
        for p in reversed(self.free()):
            n = len(self.men())
            self.m.call(0xC3EE0, ecx=self.me, edx=p)
            if len(self.men()) == n:
                break
            self.m.call(0x2425C0, ecx=self.list, edx=p)
        self.assertIn(len(self.men()), range(54, 66))

    def pending(self, n):
        """n picks of the club that couldn't sign, as the original leaves them: an offer of kind 0, the contract in his record, no club."""
        out = self.free()[-n:]
        for i, p in enumerate(out):
            self.years_pro(p, 1)
            self.m.call(0x2425C0, ecx=self.list, edx=p)
            self.assertTrue(self.m.call(0x323140, ecx=p, edx=self.me, args=(0, 0, 0, 0, i << 5 | 9), budget=5_000_000))
        return out

    def deal(self, p):
        return self.m.get(p + 0x24) & ~0xE000, struct.unpack("<H", self.m.uc.mem_read(p + 10, 2))[0]

    def waiting(self):
        return [self.m.get(OFFERS + 16 * i) for i in range(100) if self.m.get(OFFERS + 16 * i + 8) & 0x3000000]

    def leave(self):
        """What the game asks first when step 6 is to end: 1 = it stays."""
        return self.m.call(self.m.labels["step_stays"], ecx=self.m.menu, budget=400_000_000)

    def page(self):
        m = self.m
        m.open(CONTRACTS, tables.MIN)
        m.put(m.menu, SCHEDULE)
        m.put(m.menu + 8, CONTRACTS)
        m.put(m.menu + 0x100, 1)
        m.message(1)
        m.message(3)

    def test_the_page_lists_the_undrafted_of_this_class_and_nobody_else(self):
        want = self.klass()
        self.page()
        self.assertEqual(set(self.m.men()), set(want))
        self.m.log.clear()
        self.m.message(7)
        words = [k[1] for k in self.m.log if k[0] == "word"]
        for text in ("UNDRAFTED FREE AGENTS", "MAKE OFFER", "ASKS FOR", "OF 38", "PLAYERS", "CAP ROOM"):
            self.assertTrue(any(text in w for w in words), (text, words[:80]))

    def test_positions_buttons_and_the_offer(self):
        want, m = self.klass(), self.m
        self.page()
        for place in {bytes(m.uc.mem_read(p + 0x35, 1))[0] for p in want}:
            m.position(place)
            self.assertEqual(set(m.men()), {p for p in want if m.uc.mem_read(p + 0x35, 1)[0] == place})
        m.position(tables.ALL if hasattr(tables, "ALL") else 17)
        before = m.men()
        for button in ("WHITE", "BLACK"):                                    # no other team's list in here
            m.press(button)
            self.assertEqual(m.men(), before)
        p = before[0]
        m.put(m.table + 0xBC, 0)
        self.pages.clear()
        m.call(m.labels["options"], ecx=m.menu, edx=m.table, args=(0,), budget=50_000_000)
        self.assertEqual(self.pages, [0x557B2C])                             # the game's own page to sign a contract
        self.assertEqual([m.get(OFFERS + i) for i in (0, 4)], [p, self.me])
        self.assertEqual(m.get(OFFERS + 8) >> 26 & 7, 3)
        self.assertNotIn(p, self.free())
        m.call(0x322AA0, ecx=OFFERS, edx=0, budget=5_000_000)                # the way back without an agreement
        self.assertIn(p, self.free())

    def test_picks_who_wait_sign_when_the_page_opens_with_the_contract_of_their_pick(self):
        self.klass()
        picks = self.pending(3)
        deals = {p: self.deal(p) for p in picks}
        self.assertEqual({d[0] & 15 for d in deals.values()}, {4})
        self.page()
        self.assertEqual(self.waiting(), [])
        self.assertTrue(set(picks) <= set(self.men()))
        self.assertEqual({p: self.deal(p) for p in picks}, deals)
        self.assertFalse(set(picks) & set(self.m.men()))

    def test_a_full_club_keeps_the_step_until_there_is_room_and_nobody_is_lost(self):
        picks = self.pending(3)
        deals = {p: self.deal(p) for p in picks}
        self.fill()
        self.assertEqual(self.leave(), 1)
        self.assertEqual(self.told, ["Your roster is full. Release 3 players to make room for your draft picks."])
        self.assertEqual(self.pages, [CONTRACTS])
        self.assertEqual(sorted(self.waiting()), sorted(picks))
        gone = [p for p in self.men() if p not in picks][:3]
        for i, p in enumerate(gone):
            self.release(self.me, p)
            self.assertEqual(self.leave(), int(i < 2))
        self.assertEqual(self.told[-1], "Your roster is full. Release 1 player to make room for your draft pick.")
        self.assertTrue(set(picks) <= set(self.men()))
        self.assertEqual({p: self.deal(p) for p in picks}, deals)

    def test_sim_and_front_office_never_stay(self):
        for box, flag in ((SIM, 0), (YOU, 1)):                               # 0xE60134 = 1: the front office does it
            with self.subTest(box=box, flag=flag):
                self.setUp()
                self.m.put(0xE5A240 + 24, box)
                self.m.put(0xE60134, flag)
                picks = self.pending(4)
                deals = {p: self.deal(p) for p in picks}
                self.fill()
                self.assertEqual(self.leave(), 0)
                self.assertEqual((self.told, self.pages, self.waiting()), ([], [], []))
                self.assertTrue(set(picks) <= set(self.men()))
                self.assertEqual({p: self.deal(p) for p in picks}, deals)

    def test_a_club_over_the_cap_keeps_its_picks_when_the_front_office_cuts(self):
        """AUTO SIGN AND CUT: the weakest contracts for the money go, a few, and nobody of this year's class. Without it nobody goes."""
        m = self.m
        picks = self.pending(4)
        self.assertEqual(self.leave(), 0)
        m.call(0xC3F00, ecx=self.me)
        cap = m.call(0x13ECA0, ecx=self.me, edx=1, args=(0,))
        old = max((p for p in self.men() if p not in picks), key=lambda p: m.call(0xE6380, ecx=p))
        m.uc.mem_write(old + 10, struct.pack("<H", 0xFFF0))                  # one dear man: far over the cap
        m.call(0xC3F00, ecx=self.me)
        self.assertGreater(m.get(self.me + 0x124), cap)
        before = self.men()
        for flag in (0, 1):
            m.put(0xE6013C, flag)
            m.call(m.labels["draft_over"], budget=400_000_000)
            gone = [p for p in before if p not in self.men()]
            self.assertFalse(set(gone) & set(picks))
            if not flag:
                self.assertEqual(gone, [])
        m.call(0xC3F00, ecx=self.me)
        self.assertGreater(len(gone), 0)
        self.assertTrue(m.get(self.me + 0x124) <= cap or len(gone) >= 5, (m.get(self.me + 0x124), cap, len(gone)))

    def test_other_owners_accept_these_places_only_with_the_whole_program(self):
        """MyCareer seals the same functions (check_context): it takes the ten words from here, on a sound program only."""
        from mod_editor.core import nfl2k5_my_career_mode as career, nfl2k5_roster_table as owner
        plain = self.p.menus.XBE.read_bytes()
        self.assertEqual(owner.step_edits(plain, plain), [])
        x = owner.apply(plain, enabled=True)[0]
        rows = owner.step_edits(x, x)
        self.assertEqual({r[1] for r in rows}, set(owner.STEP_WORDS))
        image = owner.XbeImage(x)
        broken = bytearray(x)
        broken[image.offset(0x325BE6, 1)] ^= 1
        with self.assertRaises(ValueError):
            owner.step_edits(bytes(broken), bytes(broken))
        self.assertIn("player_tables.step_edits(payload, companions)", open(career.__file__, encoding="utf-8").read())

    def test_who_signs_the_picks(self):
        """The two places that ask: a person's club signs at once while it has room; a full one still picks, a computer's club doesn't."""
        m = self.m
        m.put(0xE3C0A8, 2)
        m.put(0xE3C0A4, 0)
        m.uc.mem_write(0xE3C0B4 + 64, bytes([tables.MIN]))                   # whose pick it is
        on = m.call(0x3254D0)
        self.assertEqual(on, self.me)
        other = m.team(3) if on != m.team(3) else m.team(4)
        for i in range(32):
            m.put(0xE5775C + 4 * i, int(m.team(i) == on))
        self.assertNotEqual(m.call(m.labels["pick_signs"]), 0)               # both callers ask "test eax, eax"
        men = m.uc.mem_read(on + 0x11C, 1)[0]
        m.uc.mem_write(on + 0x11C, bytes([65]))
        self.assertEqual(m.call(m.labels["pick_signs"]), 0)
        self.assertEqual(m.call(m.labels["full_clock"], stop=0x325BAB), m.reg("EAX"))
        m.call(m.labels["full_own"], stop=0x326552)
        for i in range(32):
            m.put(0xE5775C + 4 * i, int(m.team(i) == other))
        m.call(m.labels["full_clock"], stop=0x325CF6)
        m.call(m.labels["full_own"], stop=0x3265F8)
        m.uc.mem_write(on + 0x11C, bytes([men]))


if __name__ == "__main__":
    unittest.main()
