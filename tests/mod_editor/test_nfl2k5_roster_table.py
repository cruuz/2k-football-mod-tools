"""Player tables: the game's own table engine with our columns, on the real roster, offline. No drawing on a console."""
import datetime
import importlib.util
from pathlib import Path
import re
import struct
import unittest

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
HAVE = importlib.util.find_spec("unicorn")
MIN, PHI = 31, 13


def load():
    spec = importlib.util.spec_from_file_location("roster_preview", ROOT / "tools/roster_table/preview.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class RosterTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.p = load()
            for path in (cls.p.menus.XBE, cls.p.menus.ROSTER, cls.p.menus.FONTS):
                if not path.exists():
                    raise unittest.SkipTest(f"{path.name} is absent")
            cls.m = cls.p.Tables(cls.p.install, built=True)
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        cls.m.season("MIN", 8)
        cls.m.put(0xE576B8, 0)
        cls.before = bytes(cls.m.uc.mem_read(cls.m.ARENA, 0x200000))

    def tearDown(self):
        self.assertEqual(self.before[:0x1A0000], bytes(self.m.uc.mem_read(self.m.ARENA, 0x1A0000)), "a player's record was written")

    def raw(self, p):
        return bytes(self.m.uc.mem_read(p, 0x54))

    def sort(self, column):
        """Cursor on the column, then Y, as the pad does it."""
        self.m.put(self.m.roster + 8, column)
        self.m.call(self.m.labels["sort_column"], ecx=self.m.table, budget=200_000_000)
        return [self.raw(p) for p in self.m.men()]

    def born(self, r):
        w = struct.unpack_from("<I", r, 0x18)[0]
        yy = w >> 21 & 127
        return datetime.date((2000 if yy <= 26 else 1900) + yy, w >> 12 & 15, max(1, w >> 16 & 31))

    def test_every_fixed_column_sorts_both_ways(self):
        self.m.open(self.p.PAGES["contracts"], MIN)
        self.assertEqual(60, len(self.m.men()))
        keys = {0: (lambda r: struct.unpack_from("<I", r, 0x20)[0] >> 3 & 127, False), 3: (self.born, False)}
        for column, (key, falling) in keys.items():
            first, second = ([key(r) for r in self.sort(column)] for _ in range(2))
            self.assertEqual(sorted(first, reverse=falling), first)
            self.assertEqual(sorted(second, reverse=not falling), second)

    def test_names(self):
        self.m.open(self.p.PAGES["contracts"], MIN)
        self.sort(1)
        names = [self.m.text_at(self.m.get(p + 0x14)).upper()[:6] for p in self.m.men()]
        letters = [[ord(c) & 31 for c in n.ljust(6, "\0")] for n in names]
        self.assertEqual(sorted(letters), letters)

    def test_every_rating_and_contract_column(self):
        self.m.open(self.p.PAGES["contracts"], MIN)
        at = {"SPD": 0x36, "AGL": 0x37, "STR": 0x3C, "PAC": 0x42}
        for i, name in enumerate(at):
            got = [r[at[name]] for r in self.sort(5 + i)]
            self.assertEqual(sorted(got, reverse=True), got, name)
        years = [struct.unpack_from("<I", r, 0x24)[0] >> 8 & 31 for r in self.sort(5 + 26)]
        self.assertEqual(sorted(years, reverse=True), years)          # as numbers: 10 before 9
        for i, key in ((1, lambda r: r[0x27] & 15), (4, lambda r: struct.unpack_from("<H", r, 0x0A)[0])):
            got = [key(r) for r in self.sort(5 + 26 + i)]
            self.assertEqual(sorted(got, reverse=True), got, i)

    def test_shown_numbers_are_the_healthy_man(self):
        call, seen = self.m.call, 0
        table = __import__("mod_editor.core.nfl2k5_roster_table", fromlist=["x"])
        self.assertIn("shown_overall", table.LABELS)
        for club in range(32):
            t = self.m.team(club)
            for i in range(self.raw_byte(t + 0x11C)):
                p = self.m.get(t + 4 * i)
                shown, now = (call(self.m.labels[k], ecx=0, args=(p,)) for k in ("shown_overall", "overall_now"))
                if self.raw(p)[0x23] >> 7:
                    seen += shown > now
                else:
                    self.assertEqual(shown, now)
                self.assertGreaterEqual(shown, now)
        self.assertGreater(seen, 100)

    def raw_byte(self, va):
        return self.m.uc.mem_read(va, 1)[0]

    def test_all_clubs_at_one_position(self):
        m = self.m
        m.open(self.p.PAGES["contracts"], MIN)
        m.message(0x11)
        self.assertEqual(0, m.own(4), "no all clubs with every position")
        m.open(self.p.PAGES["contracts"], MIN)
        m.position(0)
        one = len(m.men())
        m.message(0x11)
        men = m.men()
        want = [p for c in range(32) for i in range(self.raw_byte(m.team(c) + 0x11C))
                if self.raw_byte((p := m.get(m.team(c) + 4 * i)) + 0x35) == 0]
        self.assertEqual(sorted(want), sorted(men))
        cells = m.get(m.table + 0x3C)
        for row, p in enumerate(men):
            club = m.get(m.get(cells + 4 * row) + 0x28)
            self.assertIn(p, [m.get(m.team(club) + 4 * i) for i in range(self.raw_byte(m.team(club) + 0x11C))])
        m.message(0x10)
        self.assertEqual((MIN, one), (m.get(0xACECD4), len(m.men())))
        m.message(0x11)
        m.message(0x11)
        self.assertEqual(MIN - 1, m.get(0xACECD4))

    def test_pages_of_columns(self):
        m = self.m
        m.open(self.p.PAGES["contracts"], MIN)
        pages = [m.own(3)]
        for _ in range(3):
            m.message(6, 8)
            pages.append(m.own(3))
        self.assertEqual([0, 1, 2, 0], pages)
        for _ in range(40):
            m.message(6, 0x8000000)
        self.assertEqual((5 + 26 + 7 - 1, 2), (m.own(2), m.own(3)))
        for _ in range(60):
            m.message(6, 0x4000000)
        self.assertEqual(0, m.own(2))

    def test_every_list_opens_with_all_positions(self):
        m = self.m
        for page, club, want in (("contracts", MIN, 60), ("rosters", MIN, 60), ("trade", MIN, 60), ("block", MIN, 60)):
            m.uc.mem_write(0xCB8C60, bytes([club]))        # a trade page has its own club
            m.open(self.p.PAGES[page], club)
            self.assertEqual(17, m.get(m.get(m.get(m.table + 0x5C)) + 32), page)
            self.assertEqual(want, len(m.men()), page)
            m.position(0)
            self.assertEqual(4, len(m.men()), page)

    def test_depth_chart_shows_the_games_men(self):
        m = self.m
        layout = m.get(0x533088 + 20)
        for va, v in ((m.menu + 0x100, 0), (m.menu, 0x533088), (0xC1749C, m.team(MIN)), (0xC174B8, 0), (m.live + 0x658, 1)):
            m.put(va, v)
        m.call(0x1749D0, ecx=m.table, edx=m.get(layout), args=(m.menu, *(m.get(layout + 4 * i) for i in (3, 4, 1, 2))), budget=200_000_000)
        m.log.clear()
        self.assertEqual(1, m.call(m.labels["depth_page"], ecx=m.menu, edx=7, budget=200_000_000))
        drawn = sum(len(i[2]) for i in m.log if i[0] == "glyphs") // 4
        self.assertGreater(drawn, 400)                 # eleven places with three men each
        self.assertLess(drawn, 1500)

    def test_picks_go_to_the_game(self):
        m = self.m
        m.open(self.p.PAGES["trade"], PHI)
        m.position(0xFFFFFFFF)
        self.assertNotEqual(m.labels["column"], m.get(m.get(m.get(m.table + 0x5C)) + 0x9C))

    def offer(self, own, other, give, get):
        """The game's trade record: our man (and theirs) in the first place."""
        m = self.m
        m.uc.mem_write(0xE3C27C, bytes(60))
        m.put(0xE3C0A0, m.team(own))
        m.put(0xE3C27C + 8, m.team(own))
        m.put(0xE3C27C + 12, give)
        if get:
            m.put(0xE3C27C + 0x20, m.team(other))
            m.put(0xE3C27C + 0x24, get)

    def test_offer_box_with_any_club_in_sight(self):
        """From the start of a trade, whichever club's men are shown. A wrong reading of the club ends here as in the game."""
        m = self.m
        for own, shown in ((0, 0), (0, 31), (31, 0), (31, 31)):
            for both in (0, 1):
                m.open(self.p.PAGES["trade"], shown)
                other = shown if shown != own else 1
                self.offer(own, other, m.get(m.team(own)), both and m.get(m.team(other)))
                m.asked = []
                m.message(7)
                self.assertTrue(any(kind == "word" and what == "CAP AFTER" for kind, what, *_ in m.log if kind == "word"), (own, shown, both))
        m.uc.mem_write(0xE3C27C, bytes(60))

    def test_cap_after_is_what_the_trade_leaves(self):
        """The number in the offer box against the game's own trade steps, in the game's order, on copies put back afterwards."""
        m, checked = self.m, 0
        own, other, number = m.team(0), m.team(31), m.labels["room_after"]
        everything = bytes(m.uc.mem_read(m.ARENA, 0x1A0000))
        self.addCleanup(m.uc.mem_write, m.ARENA, everything)
        kept = {t: bytes(m.uc.mem_read(t, 0x1F4)) for t in (own, other)}
        words = {va: m.get(va) for va in (0xE5775C, 0xE5775C + 4 * 31)}
        for va, v in ((0xE5775C, 1), (0xE5775C + 4 * 31, 0)):  # the first club is a person's, the other the computer's
            m.put(va, v)
        bonus = lambda t: [p for i in range(50) if (p := m.get(t + 4 * i)) and m.get(p + 0x24) >> 20 & 15 and m.get(p + 0x24) & 15]
        room = lambda t: m.call(0x13ECA0, ecx=t, edx=1, args=(0,)) - m.get(t + 0x124)
        signed = lambda v: ((v & 0xFFFFFFFF) ^ (1 << 31)) - (1 << 31)
        for a, b in zip(bonus(own)[:4], bonus(other)[:4]):
            for t in (own, other):
                m.call(0xC3F00, ecx=t)
            saved = {p: self.raw(p) for p in (a, b)}
            m.uc.mem_write(0xE3C27C, bytes(60))
            m.put(0xE3C27C + 12, a)
            m.put(0xE3C27C + 0x24, b)
            told = [signed(m.call(number, ecx=t, edx=out, args=(get,))) for t, out, get in
                    ((own, 0xE3C288, 0xE3C2A0), (other, 0xE3C2A0, 0xE3C288))]
            self.assertEqual(saved, {p: self.raw(p) for p in saved}, "the real record was touched")
            for man, old, new in ((a, own, other), (b, other, own)):
                m.call(0x13ED30, ecx=old, edx=man, args=(0,))                  # the bonus still open, charged to a person's club
                # The bonus leaves the contract. This function takes the man in ESI: mov esi, man; mov eax, 2BB360; jmp eax
                at = m.STOP + 0x300 + 16 * (man == b) + 32 * checked
                m.uc.mem_write(at, b"\xbe" + struct.pack("<I", man) + b"\xb8" + struct.pack("<I", 0x2BB360) + b"\xff\xe0")
                m.call(at)
                i = next(i for i in range(60) if m.get(old + 4 * i) == man)
                m.put(old + 4 * i, b if man == a else a)                      # the two change places
            for t in (own, other):
                m.call(0xC3F00, ecx=t)
            self.assertEqual([signed(room(t)) for t in (own, other)], told)
            penalty = [struct.unpack("<H", m.uc.mem_read(t + 0x19C, 2))[0] for t in (own, other)]
            self.assertTrue(penalty[0] > 0 and penalty[1] == 0, penalty)       # only the person's club pays
            checked += 1
            for p, r in saved.items():
                m.uc.mem_write(p, r)
            for t, r in kept.items():
                m.uc.mem_write(t, r)
        self.assertGreaterEqual(checked, 3)
        m.uc.mem_write(m.ARENA, everything)
        for va, v in words.items():
            m.put(va, v)

    def test_every_stop_of_every_page_is_ours(self):
        """L and R through all lists, draft picks and targets too: no word may come from the game's old drawer."""
        m, p = self.m, self.p
        old = []
        hook = m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: old.append(m.text_at(m.reg("ECX"))), begin=0x6BC30, end=0x6BC30)
        m.uc.ctl_flush_tb()
        fonts, kept = dict(m.fonts), m.get(0xC8F7EC)
        m.put(0xC8F7EC, m.team(20))                                            # the team being made
        try:
            for name, stops in (("contracts", 17), ("rosters", 17), ("agents", 18), ("trade", 18), ("block", 18),
                                *((n, 16) for n in self.NEEDS), ("choose", 16)):
                m.uc.mem_write(0xCB8C60, bytes([31]))
                m.open(p.PAGES[name], 31)
                for i in range(stops):
                    m.press("R")
                    self.assertEqual([], old, (name, i))
        finally:
            m.uc.hook_del(hook)
            m.put(0xC8F7EC, kept)
        self.assertEqual(fonts, m.fonts)

    def test_ages_of_every_player_in_three_seasons(self):
        """Age on September 1 from the birth date in the record; the game's own count (0x1B6CB0, what its retirements use)
        is year + 1 - birth year, so 1 more, or 2 for a birthday after September 1. A season later everybody is one older."""
        m, p = self.m, self.p
        self.assertEqual(2026, struct.unpack("<I", m.uc.mem_read(0x247AC7, 4))[0])      # the year the game itself shows and counts with
        self.assertEqual(0, m.get(0xE576B8))
        men, ages = [m.get(m.team(c) + 4 * k) for c in range(32) for k in range(m.uc.mem_read(m.team(c) + 0x11C, 1)[0])], {}
        self.assertGreater(len(men), 1700)
        cell = m.alloc(0x40)
        for season in (0, 1, 5):
            m.put(0xE576B8, season)
            m.open(p.PAGES["needs"], 31)
            self.sort(3)
            m.put(m.roster + 4, 0)
            for q in men:
                born = self.born(self.raw(q))
                late = (born.month, born.day) > (9, 1)
                key = m.call(m.labels["sort_value"], ecx=q, edx=31, args=(cell,))          # years * 512 less the birthday: the oldest day first
                self.assertEqual((2026 + season - born.year) * 512 - born.month * 32 - born.day, key, m.name(q))
                got = 2026 + season - born.year - late
                self.assertEqual(got + 1 + late, m.call(0x1B6CB0, args=(q,)), m.name(q))
                self.assertEqual(ages.setdefault(q, got) + season, got)
            for club in range(32):                                                # and the number that is drawn, first rows of every club
                m.open(p.PAGES["rosters"], club, 0)
                words, seen = self.words(), 0
                for q in m.men():
                    at = [i for i, w in enumerate(words[:-2]) if w.upper() == m.name(q).upper() and words[i + 2].isdigit()]
                    if at:
                        self.assertEqual(str(ages[q] + season), words[at[0] + 2], (season, m.name(q)))
                        seen += 1
                self.assertGreater(seen, 9)
        m.put(0xE576B8, 0)
        self.assertTrue(20 <= min(ages.values()) and max(ages.values()) < 46, (min(ages.values()), max(ages.values())))

    NEEDS = ("needs", "needs_draft", "combine", "wire")

    def words(self):
        self.m.log.clear()
        self.m.message(7)
        return [k[1] for k in self.m.log if k[0] == "word"]

    def test_team_needs_box_says_what_the_old_page_counted(self):
        """The numbers under every position are the game's own two (0x36FCA0): men the club has, men it should have."""
        m, p = self.m, self.p
        m.uc.mem_write(0xCB8C60, bytes([31]))
        for club in (31, 0, 13, 22):
            m.put(0xE3C0A0, m.team(club))
            for name in self.NEEDS:
                m.open(p.PAGES[name], club)
                strip = {"combine": 0x35F3E0, "wire": 0x362E80}.get(name)        # the page's own part of message 4: hangs its neighbours in
                if strip:
                    m.call(strip, ecx=m.menu)
                words = self.words()
                self.assertEqual(name in ("combine", "wire"), "CHANGE PAGE" in words, name)
                self.assertEqual(name != "needs_draft", "BACK" in words, name)       # B is dead on the draft pages (0x10 of +0x28)
                have = [m.call(0xC3CB0, ecx=m.team(club), edx=c) or m.reg("EAX") for c in range(17)]
                want = [((m.call(0x2BD400, ecx=c) or m.reg("EAX")) + (m.call(0x2BD410, ecx=c) or m.reg("EAX"))) // 2 for c in range(17)]
                order = (0, 7, 8, 3, 9, 14, 13, 12, 16, 15, 11, 10, 4, 5, 6, 1, 2)
                old = [f"{have[c]}/{want[c]}" for c in order if want[c] or have[c]]
                self.assertEqual(old, [w for w in words if re.fullmatch(r"\d+/\d+", w)], (name, club))
                men = m.uc.mem_read(m.team(club) + 0x11C, 1)[0]
                self.assertEqual(str(men), words[words.index("ROSTER") + 1])
                self.assertIn("TEAM NEEDS", words)
                self.assertIn("HAVE / NEED", words)
        m.put(0xE3C0A0, m.team(31))

    def test_choose_players(self):
        """Create Team's list: A is the game's own check mark, the box counts marked men, START and the sort are ours to show."""
        m, p = self.m, self.p
        kept = m.get(0xC8F7EC)
        m.put(0xC8F7EC, m.team(20))
        m.put(0xC8F654, 0)
        m.open(p.PAGES["choose"], 20, 0)
        men = m.uc.mem_read(m.team(20) + 0x11C, 1)[0]
        count = lambda w: int(w[w.index("ROSTER") + 1])
        self.assertEqual(men, count(self.words()))
        three = [m.men()[i] for i in (0, 3, 7)]
        for man in three:
            m.call(0x31AC20, ecx=m.menu, edx=man, budget=200_000_000)
        self.assertEqual((three, 3), ([m.get(0xC8F658 + 4 * i) for i in range(3)], m.get(0xC8F654)))
        words = self.words()
        self.assertEqual(men + 3, count(words))
        self.assertIn("SIGN PLAYERS", words)
        self.assertEqual("|M_PREVSUBPAGE|", words[words.index("TEAM") - 1])            # the white button opens his roster
        m.put(m.table + 0xBC, 3)
        self.assertIn("REMOVE", self.words())
        m.call(0x31AC20, ecx=m.menu, edx=three[1], budget=200_000_000)
        self.assertEqual({three[0], three[2]}, {m.get(0xC8F658 + 4 * i) for i in range(m.get(0xC8F654))})
        words = self.words()
        self.assertEqual(men + 2, count(words))
        self.assertIn("CHOOSE", words)
        self.assertEqual(sorted(m.men()), sorted((self.sort(1), m.men())[1]))          # by name: the same men, in the order of their names
        names = [m.text_at(m.get(q + 0x14)).upper() for q in m.men()]
        self.assertEqual(sorted(names), names)
        m.put(0xC8F654, 0)
        self.assertIn("FINISH TEAM", self.words())
        m.put(0xC8F7EC, kept)

    def depth(self, chart, row, club=31):
        """One chart of the depth chart as drawn, cursor on `row`: its words, and how many rows it has."""
        m, page = self.m, 0x533088
        first = m.get(page + 20)
        m.put(m.menu + 0x100, 0)
        m.put(m.menu, page)
        m.put(m.live + 0x658, 1)
        m.put(0xC1749C, m.team(club))
        m.put(0xC174B8, chart)
        m.call(0x1749D0, ecx=m.table, edx=m.get(first), args=(m.menu, *(m.get(first + 4 * i) for i in (3, 4, 1, 2))), budget=200_000_000)
        m.put(m.table + 0xBC, row)
        m.log.clear()
        m.call(m.labels["depth_page"], ecx=m.menu, edx=7, budget=200_000_000)
        return [e[1] for e in m.log if e[0] == "word"], m.call(0x243AA0)

    def test_the_depth_chart_has_todays_slot_names(self):
        old = {"LDE", "RDE", "ROLB", "LOLB", "OLB", "ILB", "LILB", "RILB", "HB", "F/H", "FL", "SE", "SNAPPER", "LGUN", "RGUN", "NCB", "DCB",
               "SLWR", "GAD", "3DRB", "PWRB"}
        want = {0: ("QB", "RB", "FB", "X", "Z", "TE", "LT", "LG", "C", "RG", "RT"),
                3: ("KR", "PR", "K", "P", "LS", "L GUNNER", "R GUNNER", "NICKEL", "DIME", "SLOT", "GADGET", "3RD DOWN", "POWER RB")}
        kept = {a: self.m.get(a) for a in (0xC1749C, 0xC174B8)}
        try:
            for chart in range(4):
                words, rows = self.depth(chart, 0)
                self.assertEqual(set(), old & set(words), chart)
                if chart in want and self.m.get(0x242C13) != 0x5140D8:
                    self.assertEqual(want[chart][:rows], tuple(w for w in words if w in want[chart])[:rows])
                self.assertTrue(any(w.startswith("AGE ") for w in words), chart)
            for chart, row, plate in ((0, 3, "X RECEIVER"), (1, 5, "MIKE"), (2, 0, "LEFT END"), (2, 1, "NOSE TACKLE"), (3, 0, "KICK RETURNER"), (3, 4, "LONG SNAPPER")):
                if self.m.get(0x242C13) != 0x5140D8:
                    self.assertIn(plate, self.depth(chart, row)[0])
        finally:
            for a, v in kept.items():
                self.m.put(a, v)

    def test_contracts_are_there_after_a_look_at_the_free_agents(self):
        """0xACECD4 keeps the list looked at last; with the free agents in it the game writes "-" for every contract."""
        kept = {a: self.m.get(a) for a in (0xC1749C, 0xC174B8, 0xACECD4, 0xacecd0)}
        try:
            self.m.put(0xacecd0, 2)                                             # a MyNFL: the panel has the contract
            shown = []
            for last in (31, self.m.get(0xACED60)):
                self.m.put(0xACECD4, last)
                shown.append(next(w for w in self.depth(0, 0)[0] if " YEAR" in w and ", " in w))
            self.assertEqual(shown[0], shown[1])
            self.assertTrue(shown[1].endswith("M"), shown)
        finally:
            for a, v in kept.items():
                self.m.put(a, v)

    def test_the_two_backs_are_spelled_out_in_the_title(self):
        """The game's own filter words are RBS and FB / H-BACKS between QUARTERBACKS and WIDE RECEIVERS."""
        m = self.m
        m.open(self.p.PAGES["contracts"], MIN)
        sheet = m.get(m.get(m.table + 0x5C))
        kept = m.get(sheet + 32)
        try:
            for code, title in ((7, "RUNNING BACKS"), (8, "FULLBACKS")):
                m.put(sheet + 32, code)
                m.log.clear()
                m.message(7)
                self.assertIn(title, [e[1] for e in m.log if e[0] == "word"])
        finally:
            m.put(sheet + 32, kept)

    def test_the_change_list_calls_no_lower_number_higher(self):
        """The plan weighs what a hurt man can do today, the list shows him healthy (seen in the running game: 68 > 65, "HIGHER RATING")."""
        m = self.m
        mine, said = m.team(31), set()
        men = [p for p in (m.get(mine + 4 * i) for i in range(53)) if p]
        def restore():
            m.uc.mem_write(m.ARENA, self.before[:0x1A0000])
        for hurt in range(0, 53, 4):
            restore()
            for p in men[hurt:hurt + 4]:                                       # a light injury: he can play, with lower numbers
                m.put(p + 0x20, m.get(p + 0x20) & ~0x3FC00000 | 1 << 31 | 2 << 22)
                m.put(p + 0x24, m.get(p + 0x24) & ~0x70000000 | 1 << 28)
                word = m.get(p + 0x28) & ~0x3FF
                def today(v):
                    m.put(p + 0x28, word | v)
                    return m.call(0xE6660, ecx=p)
                m.put(p + 0x28, word | min(range(0, 0x400, 37), key=today))
            self.depth(0, 3)
            m.call(0x243790, ecx=mine)
            m.call(m.labels["depth_page"], ecx=m.menu, edx=1, budget=400_000_000)
            m.call(m.labels["depth_page"], ecx=m.menu, edx=0xD, budget=400_000_000)
            m.log.clear()
            m.call(m.labels["depth_page"], ecx=m.menu, edx=7, budget=400_000_000)
            words = [e[1] for e in m.log if e[0] == "word"]
            for i, w in enumerate(words):
                if w in ("HIGHER RATING", "STARTER HURT", "PLAYER HURT") and words[i - 5].isdigit():
                    before, after = int(words[i - 5]), int(words[i - 1])       # number, name, age, overall of the new man stand between
                    if w == "HIGHER RATING":
                        self.assertGreater(after, before, words[i - 9:i + 1])
                    said.add((w, after > before))
        m.call(m.labels["depth_page"], ecx=m.menu, edx=0xA, budget=400_000_000)             # the list closes
        restore()
        self.assertIn(("HIGHER RATING", True), said)
        self.assertIn(("STARTER HURT", False), said)

    def test_auto_reorder(self):
        """Y lists the changes and writes nothing; only A does; then Y takes it back exactly, until the page is opened again.
        Never for another club, outside a MyNFL, while a game is running or for a club the computer runs."""
        m = self.m
        mine = m.team(31)
        self.depth(0, 3)

        went = []                                                              # the game's own A (open the row) and B (its question)
        for va in (0x243A70, 0x243B50):
            m.trap(va, lambda va=va: went.append(va))

        def message(n):
            """As the game's 0x6E4E0 sends it: first the actions of the page's own list, then the step function."""
            row = m.get(0x533088 + 4)
            while event := m.get(row):
                if event == n and n in (0xA, 0xC):
                    m.call(m.get(m.get(row + 4) + 4), ecx=m.menu)
                row += 8
            return m.call(m.labels["depth_page"], ecx=m.menu, edx=n, budget=400_000_000)

        def words():
            m.log.clear()
            message(7)
            return [e[1] for e in m.log if e[0] == "word"]

        def order():
            men = [m.get(mine + 4 * i) for i in range(53)]
            return b"".join(bytes(m.uc.mem_read(p + 0x28, 0x2C)) for p in men if p) + bytes(m.uc.mem_read(mine + 0x190, 16))

        found = order()
        m.call(0x243790, ecx=mine)                                             # the page's opening step 0x2439B0 tidies the rows first
        first = order()
        message(1)
        self.assertIn("AUTO REORDER", words())
        message(0xD)
        shown = words()
        self.assertTrue({"APPLY", "KEEP MY ORDER", "WHY"} <= set(shown))
        self.assertEqual(2, shown.count("AGE"))
        count = next(w for w in shown if w.endswith(" CHANGES"))
        for n in (0xE, 0xF, 0xB, 0x10, 0x11, 0xD, 0x12):
            message(n)
        self.assertIn("KEEP MY ORDER", words())
        m.put(m.live + 0xA84, 0)
        message(0xA)
        self.assertEqual((first, 1, 3, 0), (order(), m.get(m.live + 0xA84), m.get(m.table + 0xBC), m.get(0xC174B8)))   # B: the list closes, the page stays
        m.put(m.live + 0xA84, 0)
        self.assertNotIn("KEEP MY ORDER", words())
        message(0xD)
        words()
        message(0xC)
        done = order()
        self.assertNotEqual(first, done)
        self.assertTrue({"UNDO", count + " MADE"} <= set(words()))
        message(0xD)
        self.assertEqual(first, order())
        self.assertIn("AUTO REORDER", words())
        message(0xD)
        words()
        message(0xC)
        message(1)                                                             # the page was left: no UNDO any more, and nothing to do
        self.assertNotIn("UNDO", words())
        message(0xD)
        self.assertTrue({"NO CHANGES NEEDED", "BACK"} <= (nothing := set(words())))
        self.assertNotIn("APPLY", nothing)
        message(0xC)
        self.assertEqual(done, order())
        self.assertEqual([], went)                                             # A and B were the list's alone
        self.depth(0, 3)
        for n, va in ((0xC, 0x243A70), (0xA, 0x243B50)):                       # without the list they are the game's again
            m.call(m.get(m.get(next(row for row in range(m.get(0x533088 + 4), m.get(0x533088 + 4) + 80, 8) if m.get(row) == n) + 4) + 4), ecx=m.menu)
            self.assertEqual(va, went.pop())
        m.uc.mem_write(m.ARENA, self.before[:0x1A0000])                       # the records as they were
        message(0xA)
        self.assertEqual(found, order())
        for va, other in ((0xE3C0A0, m.team(3)), (0xE576A0, 0), (0xA83A10, 1), (0xE5775C + 4 * 31, 0)):
            kept = m.get(va)
            m.put(va, other)
            self.assertNotIn("AUTO REORDER", words(), hex(va))
            message(0xD)
            self.assertNotIn("KEEP MY ORDER", words(), hex(va))
            m.put(va, kept)
        self.assertEqual(found, order())

    def test_ratings_have_the_words_of_the_player_card(self):
        """One rating, one name: the tables, the player card and Create Player, each in its own order."""
        def words(path, name):
            text = (ROOT / path).read_text(encoding="utf-8")
            body = re.search(re.escape(name) + r"\[\] = \{(.*?)\};", text, re.S).group(1)
            return [w or None for w in re.findall(r'u"([^"]*)"|\b0\b', body)]
        ours = words("tools/roster_table/roster.c", "Text ratings")
        # the byte of the player's record behind every place of the game's list; the card goes by the byte
        at = [0x36, 0x37, 0x3C, 0x3D, 0x38, 0x39, 0x51, 0x50, 0x3A, 0x4B, 0x3B, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46,
              0x47, 0x48, 0x49, 0x4A, 0x4C, 0x4E, 0x4F]
        card = words("tools/player_card/card.c", "Text name")
        self.assertEqual({"KICKING STYLE": None}, {w: card[b - 0x36] for w, b in zip(ours, at, strict=True) if w != card[b - 0x36]})
        self.assertEqual({"KICKING STYLE"}, set(ours) - set(words("tools/create_pages/native.c", "Text rating_names")))
        said, _ = self.depth(1, 5)
        self.assertIn("RUN DEFENSE", said)

    def test_teams_stands_in_the_foot_only_where_it_leads_somewhere(self):
        m, p = self.m, self.p
        for name in ("contracts", "rosters", "agents", "trade", "block"):
            for step in ((), ("R",)):                              # all positions, and one chosen
                m.open(p.PAGES[name], 31)
                for key in step:
                    m.press(key)
                m.log.clear()
                m.message(7)
                says = any(e[0] == "word" and e[1] in ("TEAMS", "ALL TEAMS") for e in m.log)
                club, men = m.get(m.table + 0x68), m.men()
                m.press("WHITE")
                self.assertEqual(says, (club, men) != (m.get(m.table + 0x68), m.men()), (name, step))

    def test_the_ring_of_teams_ends_with_the_free_agents(self):
        """32 teams, then everybody without one, and round again, both ways; with a position chosen ALL TEAMS stands before
        the team the page was opened with, also when that is the first one."""
        m, p = self.m, self.p
        for name in ("contracts", "rosters"):
            for home in (31, 0):
                for key in ("WHITE", "BLACK"):
                    for position in (False, True) if name == "contracts" else (home == 0,):      # the two share their code
                        m.open(p.PAGES[name], home)
                        if position:
                            m.press("R")
                        seen = []
                        for _ in range(33 + position):
                            m.press(key)
                            if m.get(m.table + 0x68) not in (30, 31, 32, 0):
                                seen.append(m.get(m.table + 0x68))             # one of thirty alike: not drawn
                                continue
                            m.log.clear()
                            m.message(7)
                            words = [e[1] for e in m.log if e[0] == "word"]
                            self.assertTrue({"TEAMS", "ALL TEAMS"} & set(words), (name, home, key, seen))
                            head = " ".join(words[:6])
                            seen.append("ALL" if "ALL TEAMS, " in head else m.get(m.table + 0x68))
                            self.assertEqual(seen[-1] == 32, "FREE AGENTS, " in head, (name, home, key, seen))
                        step = 1 if key == "WHITE" else -1
                        want = [(home + step * k) % 33 for k in range(1, 34)]
                        if position:
                            want.insert(32 if step == 1 else 0, "ALL")
                        self.assertEqual(want, seen, (name, home, key, position))

    def test_the_money_of_the_49ers_is_what_the_old_page_says(self):
        """The old page in the running game, first week of the league on this roster: salary 251.82M, cap room 49.37M."""
        m, p = self.m, self.p
        club = [t.abbreviation for t in m.doc.teams[:32]].index("SF")
        for name in ("contracts", "trade"):
            m.open(p.PAGES[name], club)
            m.log.clear()
            m.message(7)
            self.assertEqual({"251.82M", "49.37M"}, {"251.82M", "49.37M"} & set(re.findall(r"-?\d+\.\d\dM", str(m.log))), name)

    def test_the_players_and_the_games_own_limit(self):
        """65 may be on a team before the season and 53 from its first week on, read from the game's own function 0x247AF0."""
        m, p = self.m, self.p
        stage = m.get(0xE576A4)
        club = m.team(31) + 0x11C
        men = m.uc.mem_read(club, 1)[0]
        try:
            for now, most in ((7, 65), (8, 53), (9, 53)):
                m.put(0xE576A4, now)
                self.assertEqual(most, m.call(0x247AF0))
                m.open(p.PAGES["contracts"], 31)
                m.log.clear()
                m.message(7)
                self.assertIn(f"{men} OF {most}", str(m.log))
        finally:
            m.put(0xE576A4, stage)

    def test_the_preview_hides_nothing(self):
        """Every value a page reads is filled with what the game has there: an empty one can hide a fault, as the club of
        the table did on 12/24 (the game stopped as soon as the offer box met another club)."""
        m, p = self.m, self.p
        kept, trader = bytes(m.uc.mem_read(0xE3C274, 1)), m.get(0xE3C0A0)
        m.put(0xE3C0A0, m.team(31))                                            # who opened the trade page
        m.uc.mem_write(0xE3C274, bytes([45]))                                  # days left on the free agent wire
        m.uc.mem_write(0xCB8C60, bytes([31]))
        for name in ("contracts", "rosters", "agents", "trade", "block", *self.NEEDS):      # the draft room has its own module
            m.open(p.PAGES[name], 31)
            self.assertEqual({}, {hex(a): hex(b) for a, b in m.empty().items()}, name)
        m.put(m.table + 0x68, 0)                                               # and the check does see one
        self.assertEqual([m.table + 0x68], list(m.empty()))
        m.put(m.table + 0x68, 31)
        cap = m.get(0xE3C278)
        m.put(0xE3C278, 0)                                                     # read by the game's own function for us
        self.assertEqual([0xE3C278], list(m.empty()))
        m.put(0xE3C278, cap)
        m.uc.mem_write(0xE3C274, kept)
        m.put(0xE3C0A0, trader)

    def test_buttons_in_changing_order(self):
        """Every button of a page once, shuffled, twice over; a fault names the presses before it."""
        for name, seed in (("agents", 3), ("block", 4), ("needs", 5), ("wire", 6)):
            self.m.uc.mem_write(0xCB8C60, bytes([31]))
            self.m.open(self.p.PAGES[name], 31)
            self.assertEqual(26, len(self.m.storm(2, seed)))

    def test_only_old_processor_instructions(self):
        import subprocess
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".bin") as f:
            f.write(self.m.uc.mem_read(self.p.menus.CODE, self.m.size))
            f.flush()
            text = subprocess.check_output(["objdump", "-D", "-b", "binary", "-m", "i386", f.name], text=True)
        for word in ("pd ", "sd ", "movdq", "pshufd", "cvtdq", "cvttps2dq"):
            self.assertFalse([l for l in text.splitlines() if f"{word}" in l and "\txor" not in l and "(bad)" not in l and "%xmm" in l], word)


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class OffSeasonLists(unittest.TestCase):
    """RETIREMENTS and RE-SIGNINGS of MyNFL's offseason: the two first steps open their own list, not the plain roster page."""

    MARK, CONTRACTS, SCHEDULE, TALK = 8, 0x540650, 0x522828, 0x557B2C

    def setUp(self):
        try:
            self.p = load()
            for path in (self.p.menus.XBE, self.p.menus.ROSTER, self.p.menus.FONTS):
                if not path.exists():
                    raise unittest.SkipTest(f"{path.name} is absent")
            self.m = self.p.Tables(self.p.install, built=True)
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        self.m.season("MIN", 8)
        self.m.put(0xE576B8, 0)
        self.men = {c: [self.m.get(self.m.team(c) + 4 * k) for k in range(self.m.uc.mem_read(self.m.team(c) + 0x11C, 1)[0])] for c in range(32)}
        for club in self.men.values():
            for p in club:
                self.byte(p + 8, self.m.uc.mem_read(p + 8, 1)[0] & ~self.MARK)

    words = RosterTable.words

    def byte(self, at, value):
        self.m.uc.mem_write(at, bytes([value]))

    def retire(self, *men):
        for p in men:
            self.byte(p + 8, self.m.uc.mem_read(p + 8, 1)[0] | self.MARK)

    def expire(self, *men):
        for p in men:
            self.m.put(p + 0x24, self.m.get(p + 0x24) & ~15)

    def opened(self, phase, below=None):
        m = self.m
        for va, v in ((0xACECD0, 2), (0xACECD4, MIN), (0xACED60, 32), (0xACED94, 0), (0xE576A4, phase), (0xC177EC, 2), (m.menu + 0x100, 1),
                      (m.menu, below or self.SCHEDULE), (m.menu + 8, self.CONTRACTS), (m.live + 0x658, 0), (m.live + 0xA80, 0)):
            m.put(va, v)
        first, keep = m.get(self.CONTRACTS + 20), bytes(m.uc.mem_read(0xF40F0, 8))
        m.uc.mem_write(0xF40F0, b"\xb8\1\0\0\0\xc3")                          # no pad in the drawer
        m.message(1)
        m.message(3)
        m.uc.mem_write(0xF40F0, keep)
        m.uc.ctl_flush_tb()
        m.put(m.live + 0x658, 1)
        m.call(0x1749D0, ecx=m.table, edx=m.get(first), args=(m.menu, *(m.get(first + 4 * i) for i in (3, 4, 1, 2))), budget=2_000_000_000)
        m.put(m.table + 0x68, MIN)
        return self.shown()

    def shown(self):
        self.m.log.clear()
        self.m.message(7, budget=2_000_000_000)
        return self.words()

    def test_retirements_are_the_whole_leagues_and_ones_own_men_come_first(self):
        own, others = self.men[MIN][5], [self.men[c][3] for c in (0, 4, 13)]
        self.retire(own, *others)
        words = self.opened(1)
        self.assertEqual({own, *others}, set(self.m.men()))
        self.assertEqual(own, self.m.men()[0])
        for word in ("RETIREMENTS", "4 WANT TO RETIRE", "WANTS TO RETIRE", "RETIRING", "TALK HIM OUT OF IT"):
            self.assertIn(word, words)
        self.assertNotIn("ROSTER & CONTRACTS", words)
        self.m.press("DOWN")
        words = self.words()
        self.assertIn("PLAYER CARD", words)
        self.assertNotIn("TALK HIM OUT OF IT", words)
        # He stays: the row says so, the head counts him no longer.
        self.byte(own + 8, self.m.uc.mem_read(own + 8, 1)[0] & ~self.MARK)
        words = self.shown()
        self.assertIn("STAYING", words)
        self.assertIn("3 WANT TO RETIRE", words)

    def test_nobody_retires_is_said_and_the_same_page_from_the_office_is_the_old_one(self):
        words = self.opened(1)
        self.assertEqual([], self.m.men())
        self.assertIn("RETIREMENTS", words)
        self.assertTrue([w for w in words if w.startswith("NOBODY")], words)
        self.retire(self.men[MIN][5])
        words = self.opened(1, below=0x5225E8)
        self.assertIn("ROSTER & CONTRACTS", words)
        self.assertEqual(len(self.men[MIN]), len(self.m.men()))

    def test_every_team_stop_draws_also_a_free_agent_who_never_had_a_contract(self):
        """Seen in the running game: the game's own salary column divides by the length of a contract, a free agent's is 0."""
        self.retire(self.men[MIN][5], self.men[0][3])
        self.opened(1)
        agents = self.m.get(0xB72918) + 0x38
        n = self.m.call(0x2424F0, ecx=agents)
        self.assertGreater(n, 0)
        free = [self.m.call(0x242500, ecx=agents, edx=k) for k in range(min(n, 3))]
        self.retire(*free)
        for p in (*free, self.men[0][3]):
            self.m.put(p + 0x24, self.m.get(p + 0x24) & 0xF0FFFFF0)
        seen = set()
        for _ in range(40):
            self.m.message(0x11, budget=3_000_000_000)
            self.shown()
            seen |= {tuple(self.m.men())}
        self.assertIn(set(free), [set(x) for x in seen])

    def test_the_depth_charts_list_of_changes_is_left_alone_after_one_of_the_lists(self):
        """What the men ask for is kept in the depth chart's list of changes, which is empty while a list of the offseason is open."""
        m = self.m
        self.retire(self.men[MIN][5])

        def changes():
            RosterTable.depth(self, 0, 3)
            m.call(0x243790, ecx=m.team(31))
            seen = []
            for n in (1, 0xD, 7, 0x12, 7, 0xE, 7):
                m.log.clear()
                m.call(m.labels["depth_page"], ecx=m.menu, edx=n, budget=400_000_000)
                if n == 7:
                    seen.append([k[1] for k in m.log if k[0] == "word"])
            m.call(m.labels["depth_page"], ecx=m.menu, edx=0xA, budget=400_000_000)
            return seen

        m.put(0xACECD4, 31)
        self.opened(8)
        clean = changes()
        self.assertIn("KEEP MY ORDER", clean[0])
        self.assertTrue([w for w in clean[0] if w.endswith((" CHANGES", " CHANGE"))])
        self.assertIn("RETIREMENTS", self.opened(1))                              # the list, back, the depth chart
        self.assertEqual(clean, changes())

    def test_re_signings_are_ones_own_men_whose_contract_is_up(self):
        up = self.men[MIN][2:6]
        self.expire(*up, *self.men[3][:2])
        words = self.opened(2)
        self.assertEqual(set(up), set(self.m.men()))
        for word in ("RE-SIGNINGS", "4 CONTRACTS UP", "CONTRACT UP", "TALK CONTRACT", "CAP ROOM"):
            self.assertIn(word, words)
        self.m.put(up[0] + 0x24, self.m.get(up[0] + 0x24) | 3)
        words = self.shown()
        self.assertEqual(set(up), set(self.m.men()))                              # he stays on the list as re-signed
        self.assertIn("RE-SIGNED", words)
        self.assertIn("3 CONTRACTS UP", words)

    def test_start_on_the_finished_first_step_shows_who_retired_while_the_log_has_them(self):
        """Seen in the running game: the re-signings at the end of step 2 push the retired out of the game's log of 600 moves."""
        went = []
        self.m.trap(0x6E390, lambda: went.append(self.m.reg("EDX")) or 0)
        self.m.trap(0x24CD20, lambda: went.append("game") or 0, 4)
        for phase, row, want in ((1, 0, "game"), (2, 0, self.CONTRACTS), (3, 0, "game"), (5, 0, "game"), (3, 2, "game")):
            self.m.put(0xE576A4, phase)
            self.m.put(0xC177EC, 2)
            self.m.put(0xC177F0 + 0xBC, row)
            went.clear()
            self.m.call(self.m.labels["task_start"], args=(self.m.menu,))
            self.assertEqual([want], went, (phase, row))


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class ScoresAtTheFoot(unittest.TestCase):
    """The strip is the installed menus' own: its program is asked to draw it, with its own words, which nobody has prepared for us."""

    @classmethod
    def setUpClass(cls):
        try:
            p = load()
            for path in (p.menus.XBE, p.menus.ROSTER, p.menus.FONTS):
                if not path.exists():
                    raise unittest.SkipTest(f"{path.name} is absent")
            cls.p, cls.pages, cls.now = p, p.PAGES, False
            cls.with_it, cls.without = (p.Tables(p.install, built=True, scores=k, ring=True) for k in (True, False))
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        for m in (cls.with_it, cls.without):
            m.season("MIN", 8)
            m.put(0xE576A4, 8)
            m.trap(0x64BE0, lambda: int(cls.now))                              # is a game loaded?

    def shapes(self, m, page):
        """What stands above the strip, and how many pieces the strip itself has. A plain area's texture point is a leftover."""
        depth = page == 0x533088
        if depth:
            first = m.get(page + 20)
            for va, v in ((m.menu + 0x100, 0), (m.menu, page), (m.live + 0x658, 1), (0xC1749C, m.team(MIN)), (0xC174B8, 0)):
                m.put(va, v)
            m.call(0x1749D0, ecx=m.table, edx=m.get(first), args=(m.menu, *(m.get(first + 4 * i) for i in (3, 4, 1, 2))), budget=200_000_000)
        elif page > 1:
            m.open(page, MIN)
        else:
            m.reserve_open(page, MIN)
        m.log.clear()
        if page > 1:
            m.call(m.labels["depth_page" if depth else "roster_page"], ecx=m.menu, edx=7, budget=400_000_000)
        else:
            m.reserve_show()
        all_of = [(what if isinstance(what, str) else type(what).__name__, tuple(v[:3] for v in rows)) for kind, what, rows in
                  (x for x in m.log if x[0] in ("shape", "glyphs") and x[2])]
        strip = [x for x in all_of if min(v[1] for v in x[1]) >= 900 * 448 / 960 - .01]
        return [x for x in all_of if x not in strip], len(strip)

    def test_every_page_of_a_mynfl_has_it_and_no_other_page(self):
        pages = [v for k, v in self.pages.items() if k != "choose"] + [0x533088, 0, 1]
        try:
            for league, game in ((2, 0), (0, 0), (2, 1)):
                type(self).now = game
                for m in (self.with_it, self.without):
                    m.put(0xE576A0, league)
                for page in pages:
                    ours, strip = self.shapes(self.with_it, page)
                    before, none = self.shapes(self.without, page)
                    with self.subTest(page=hex(page), league=league, game=game):
                        if league == 2 and not game:
                            self.assertGreater(len(ours) + strip, len(before) + none + 5)
                        else:                                                  # as on a disc without the menus' program, piece by piece
                            self.assertEqual((ours, strip), (before, none))
        finally:
            type(self).now = False
            for m in (self.with_it, self.without):
                m.put(0xE576A0, 2)

    def test_whatever_page_of_the_menus_came_before(self):
        import random
        m, dice = self.with_it, random.Random(1)
        self.shapes(m, self.pages["contracts"])
        spec = importlib.util.spec_from_file_location("menus_make", ROOT / "tools/menu_look/make.py")
        make = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(make)
        _body, labels, _places = make.build.code(make.BASE, make.STATE, make.SOURCES, (0, 0, 0), relocations=True, entries=make.LABELS)
        state, ticker = (labels[k] - make.STATE + m.NEAR_STATE for k in ("state", "ticker_state"))
        kept, words = bytes(m.uc.mem_read(ticker, 384)), bytes(m.uc.mem_read(state, 256))
        self.assertLessEqual(state + 256, ticker)
        first = self.shapes(m, self.pages["contracts"])
        try:
            for _ in range(8):
                m.uc.mem_write(state, dice.randbytes(256))
                m.uc.mem_write(ticker, kept)
                self.assertEqual(self.shapes(m, self.pages["contracts"]), first)
        finally:
            m.uc.mem_write(state, words)

    def test_the_overall_is_a_ring_only_with_the_menus_program(self):
        """The same page twice: the ring, or the number over OVERALL as before. Every other word stays."""
        from collections import Counter
        plain = self.p.Tables(self.p.install, built=True)
        plain.season("MIN", 8)
        plain.put(0xE576A4, 8)
        plain.trap(0x64BE0, lambda: 0)
        def lists(m, page):
            if page > 1:
                m.open(page, MIN)
                m.log.clear()
                m.message(7)
            else:
                state, store = m.reserve()[1:]
                man = m.get(m.team(MIN))
                m.put(man + 0x20, m.get(man + 0x20) & ~(255 << 22) | 1 << 31 | 5 << 22)
                m.uc.mem_write(store + 64 + 164 * MIN, struct.pack("<BBHIhBB", 1, 0, 0, man, 0, 0, 2))
                m.reserve_open(page, MIN)
                m.reserve_show()
            return Counter(e[1] for e in m.log if e[0] == "word"), sum(e[0] == "shape" for e in m.log)
        for page in (self.pages["contracts"], self.pages["agents"], self.pages["trade"], self.pages["block"], 0):
            with self.subTest(page=hex(page)):
                (ring, shapes), (number, before) = lists(self.without, page), lists(plain, page)
                gone = number - ring                                       # the menus' program writes OVR and the number itself
                self.assertEqual((1, 2), (gone.pop("OVERALL"), gone.total() + 1), gone)
                self.assertTrue(next(iter(gone)).isdigit())
                self.assertEqual([page == 0] * len(ring - number), [w.endswith(" TODAY") for w in ring - number])      # new on INJURED RESERVE
                self.assertGreater(shapes, before)

    def test_the_address_is_the_installed_programs(self):
        from mod_editor.core import nfl2k5_menu_look as menus, nfl2k5_roster_table as table
        payload = load().menus.XBE.read_bytes()
        word = lambda done: int.from_bytes(table.XbeImage(done).read(table._places(done)[0] + table.LABELS["ticker_place"], 4), "little")
        self.assertIsNone(menus._places(payload))
        ring = lambda done: int.from_bytes(table.XbeImage(done).read(table._places(done)[0] + table.LABELS["ring_place"], 4), "little")
        plain = table.apply(payload, enabled=True)[0]
        self.assertEqual((0, 0), (word(plain), ring(plain)))
        with_menus = menus.apply(payload, enabled=True)[0]
        done = table.apply(with_menus, enabled=True)[0]
        self.assertEqual(menus._places(done)[0] + menus.LABELS["ticker_draw"], word(done))
        self.assertEqual(menus._places(done)[0] + menus.LABELS["ring_for"], ring(done))
        self.assertEqual(("applied", "applied"), (table.status(done), menus.status(done)))


class OnTheDisc(unittest.TestCase):
    @needs_elf32
    def test_program_matches_its_source(self):
        """The bytes in the module are what tools/roster_table/make.py writes from today's source."""
        spec = importlib.util.spec_from_file_location("roster_make", ROOT / "tools/roster_table/make.py")
        make = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(make)
        from mod_editor.core import nfl2k5_roster_table as table
        body, labels, places, words = make.program()
        self.assertEqual((table.BODY, table.LABELS, table.PLACES, table.WORDS), (body, labels, places, words))

    def test_on_and_foreign(self):
        from mod_editor.core import nfl2k5_roster_table as table, nfl2k5_rdata_sites as sites
        xbe = load().menus.XBE if HAVE else None
        if not xbe or not xbe.exists():
            self.skipTest("a 128 MB executable is absent")
        payload = xbe.read_bytes()
        self.assertEqual("retail", table.status(payload))
        self.assertIs(payload, table.apply(payload)[0])                       # off by default
        done, receipt = table.apply(payload, enabled=True)
        self.assertEqual(("applied", True), (table.status(done), receipt["changed"]))
        self.assertIs(done, table.apply(done, enabled=True)[0])
        at = sites.offset_of(done, table.PAGES["trade"] + 8)
        self.assertEqual("foreign", table.status(done[:at] + b"\0" + done[at + 1:]))
        other = table.apply(payload, enabled=True, season_base=2027)[0]
        self.assertEqual("foreign", table.status(other))
        self.assertEqual("applied", table.status(other, season_base=2027))

    def test_fits_with_and_without_the_position_pools(self):
        """Without the pools every list still has its page of outside linebackers: more original words to keep."""
        from mod_editor.core import nfl2k5_position_pools as pools, nfl2k5_roster_table as table
        xbe = load().menus.XBE if HAVE else None
        if not xbe or not xbe.exists():
            self.skipTest("a 128 MB executable is absent")
        words = {}
        for want in ("applied", "retail"):
            payload = xbe.read_bytes()                                         # has the pools; sites renews the section's checksum
            if want == "retail":
                back = [("table", site.va, site.after, site.befores[0])
                        for site in pools.filter_list_sites(probowl_ordered=pools._probowl_ordered(payload))]
                payload = table.sites.apply(payload, back, "test")[0]
            self.assertEqual(want, pools.filter_list_status(payload))
            done, receipt = table.apply(payload, enabled=True)
            words[want] = receipt["words"]
            self.assertEqual(("applied", want), (table.status(done), pools.filter_list_status(done)))
            image = table.XbeImage(done)
            read, on = table._original(done, image, table._places(done)[0])
            changes = table._wanted(done, 2026)[2]
            before = table._word(table.XbeImage(payload))
            self.assertTrue(on)
            self.assertEqual([], [hex(va) for va, _old, _new in changes if read(va) != before(va)])
            self.assertLess(len(table._pack(sorted((va, old) for va, old, _new in changes))), table.SAVED - 256)       # room for more lists
        self.assertGreater(words["retail"], words["applied"])

    def test_refused_in_four_by_three_and_with_64_mb(self):
        from mod_editor.core import nfl2k5_roster_table as table, nfl2k5_widescreen as widescreen
        xbe = load().menus.XBE if HAVE else None
        if not xbe or not xbe.exists():
            self.skipTest("a 128 MB executable is absent")
        payload = xbe.read_bytes()
        narrow = bytearray(payload)
        at = table.XbeImage(payload).offset(widescreen.HOOK_VA, 5)
        narrow[at:at + 5] = widescreen.RETAIL_HOOK
        self.assertNotEqual("applied", widescreen.status(bytes(narrow)))
        with self.assertRaisesRegex(ValueError, "16:9"):
            table.apply(bytes(narrow), enabled=True)
        retail = ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe"
        if retail.exists():                                                   # the game as sold: 64 MB
            with self.assertRaisesRegex(ValueError, "128 MB"):
                table.apply(retail.read_bytes(), enabled=True)


if __name__ == "__main__":
    unittest.main()
