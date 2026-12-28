"""INJURED RESERVE and PRACTICE SQUAD as wide pages (tools/roster_table/reserve.c, reserve_facts.c).

The page before is the measure: the module's own drawing (nfl2k5_injured_reserve_screen) and our program run in one league,
and every word and number of every man has to be the same. Then the pages themselves, drawn without a console, and the two
owners on one disc: the module still reads "applied" while our tables draw for it."""
import struct
import unittest

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_injured_reserve_screen as screen
from mod_editor.core import nfl2k5_roster_table as table
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_injured_reserve_screen as old
from tests.mod_editor import test_b81_practice_squad_screen as squads
from tests.mod_editor.test_nfl2k5_roster_table import HAVE, load

CODE, STATE, OUT = 0x5000000, 0x5018000, 0x5020000
HAVE_UC = old.HAVE_UC


class Facts:
    """Our program in the machine of the module's own tests."""

    def __init__(self, m, payload):
        self.m = m
        m.uc.mem_map(CODE, 0x40000)
        body, self.at, _changes = table._image(CODE, STATE, m.get, 2026, reserve=table._reserve(payload))
        m.uc.mem_write(CODE, body)
        self.state = screen.allocations(payload)["data"]["va"]

    def call(self, name, *args):
        return self.m.call(self.at[name], args=args, budget=50_000_000)

    def words(self, at):
        return bytes(self.m.uc.mem_read(at, 400)).decode("utf-16-le", "replace").split("\0")[0]

    def page(self):
        """(now, [(man, weeks, missed, can, salary, back)], line of the chosen man)"""
        m = self.m
        self.call("reserve_now", OUT)
        now = dict(zip(("page", "club", "user", "pick", "top", "men", "most", "returns", "returns_most", "squad_most"),
                       struct.unpack("<10I", m.uc.mem_read(OUT, 40))))
        n = self.call("reserve_men", now["page"], OUT)
        men, rows = struct.unpack(f"<{n}I", m.uc.mem_read(OUT, 4 * n)), []
        for i, man in enumerate(men):
            self.call("reserve_row", now["page"], i, OUT)
            rows.append((man, *struct.unpack("<IiII", m.uc.mem_read(OUT, 16)), self.words(OUT + 16) if now["page"] < 2 else ""))
        m.uc.mem_write(OUT, bytes(4))
        if n:
            self.call("reserve_line", now["page"], now["pick"], OUT)
        return now, rows, self.words(OUT)

    def plays(self, man):
        """Hurt, but not listed as out (4) and not for good: he can play on Sunday, as MyNFL's desk says."""
        m = self.m
        return bool(m.get(man + 0x20) >> 31 and m.get(man + 0x24) >> 28 & 7 != 4 and not m.call(0x13E3A0, ecx=man))

    def number(self, name, man):
        return self.m.call(self.at[name], args=(man,), budget=5_000_000)


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class SameAsThePageBefore(unittest.TestCase):
    def compare_reserve(self, s, m, facts, c, page):
        """One club, one list: every row of the page before, scrolled through, and ours."""
        for i, v in enumerate((page, c, 0, 0)):
            m.put(facts.state + 4 * i, v)
        now, rows, _ = facts.page()
        self.assertEqual((now["page"], now["club"]), (page, s.club(m, c)))
        for pick in range(max(1, len(rows))):
            m.put(facts.state + 8, pick)
            shown = s.show(m)
            now, rows, line = facts.page()
            self.assertEqual(shown[0], [shown[0][0], f"RETURNS USED {now['returns']} OF {now['returns_most']}", f"ROSTER {now['men']} OF {now['most']}"])
            self.assertTrue(shown[0][0].endswith(f"{len(rows)} PLAYER" + "S" * (len(rows) != 1)), shown[0])
            if not rows:
                self.assertEqual(shown[2], ["NOBODY ON THE ROSTER IS INJURED." if page else "NOBODY IS ON INJURED RESERVE."])
                return 0
            top = m.get(facts.state + 12)
            for i, words in enumerate(shown[2:-3]):
                man, weeks, missed, _can, _salary, back = rows[top + i]
                want = [m.call(0xE66D0, ecx=man), facts.number("shown_overall", man)]
                injury = facts.words(want[0]).upper() if m.get(man + 0x20) >> 31 else "HEALTHY"
                if page and facts.plays(man):                            # the page before knows no difference: it writes the week he is healed
                    self.assertEqual(back, "NOW")
                    back = words[-1]
                self.assertEqual(words[2:], [str(want[1]), *([injury] if injury else []), str(weeks) if weeks else "-", *([f"{missed}/4"] if missed >= 0 else []), back])
            ours, theirs = line, shown[-3][0].split(": ", 1)[1].rstrip()
            if page:
                self.assertEqual(ours.startswith("CAN PLAY HURT, "), facts.plays(rows[pick][0]), ours)
                ours = ours.replace("CAN PLAY HURT, ", "OUT ")            # and it says OUT of everybody
            self.assertTrue(ours == theirs or ours.startswith(theirs) and len(theirs) > 8, (ours, theirs))      # it leaves the second sentence out where it has no room
        return len(rows)

    def test_every_man_of_both_lists_at_every_club(self):
        old.GameTests.setUpClass()
        s = old.GameTests("test_a_no_changes_nothing_and_the_question_names_the_returns_left")
        m = s.mine()
        facts = Facts(m, s.payload)
        seen = [0, 0]
        for c in range(32):                                                 # every club has hurt men on both lists
            men = s.roster(m, c)
            for i in range(c % 6):
                s.hurt(m, men[2 + 3 * i], 1 + 3 * i + c)
                if i % 2:
                    m.call(0x246FF0, ecx=men[2 + 3 * i], edx=s.club(m, c))
        before = bytes(m.uc.mem_read(m.ARENA, 0x200000)), bytes(m.uc.mem_read(s.store_va, 5312))
        for c in range(32):
            for page in (0, 1):
                seen[page] += self.compare_reserve(s, m, facts, c, page)
        self.assertEqual(before, (bytes(m.uc.mem_read(m.ARENA, 0x200000)), bytes(m.uc.mem_read(s.store_va, 5312))))
        self.assertGreater(min(seen), 25)
        # my club through a season: hurt men on the roster, games played, a man who can return, all returns used, playoffs
        c = 4
        men = s.roster(m, c)
        for i, weeks in enumerate((1, 2, 6, 17, 40)):
            s.hurt(m, men[3 + i], weeks)
        for man in men[4:7]:
            m.call(0x246FF0, ecx=man, edx=s.club(m, c))
        seen = [self.compare_reserve(s, m, facts, c, page) for page in (0, 1)]
        self.assertTrue(min(seen) > 1, seen)
        for games in (1, 2, 1, 3):
            s.play(m, c, games)
            m.put(0xE576B4, m.get(0xE576B4) + games)
            for page in (0, 1):
                self.compare_reserve(s, m, facts, c, page)
        s.heal(m, men[4])
        self.compare_reserve(s, m, facts, c, 0)
        self.assertIn("NOW", [r[5] for r in facts.page()[1]])
        for returns, stage, week in ((8, 8, 6), (8, 9, 0), (10, 9, 1), (0, 7, 1)):
            m.uc.mem_write(s.store_va + 64 + 164 * c + 1, bytes([returns]))
            m.put(0xE576A4, stage)
            m.put(0xE576B4, week)
            for page in (0, 1):
                self.compare_reserve(s, m, facts, c, page)

    def test_every_practice_squad(self):
        squads.PracticeSquadTests.setUpClass()
        q = squads.PracticeSquadTests("test_all_clubs_can_be_looked_at_and_an_empty_squad_is_no_trap")
        q.setUp()
        m, s = q.m, q.s
        facts, seen = Facts(m, q.payload), 0
        for full in (0, 1):
            if full:
                q.full(squads.ME)
            else:
                q.make_room()
            user = q.club(squads.ME)
            for c in range(squads.CLUBS):
                q.goto(c, 0)
                m.put(facts.state, 2)
                for top in (0, 7, 14):
                    n = len(q.squad(c))
                    if top and top >= n:
                        break
                    m.put(facts.state + 8, top)
                    shown = s.show(m)
                    now, rows, line = facts.page()
                    self.assertEqual([r[0] for r in rows], q.squad(c))
                    text = " ".join(shown[0])
                    self.assertIn(f"PRACTICE SQUAD {n} OF {now['squad_most']}", text)
                    self.assertIn(f"{'YOUR ROSTER' if q.club(c) != user else 'ROSTER'} {now['men']} OF {now['most']}", text)
                    if not n:
                        self.assertIn("NOBODY IS ON THE PRACTICE SQUAD.", str(shown))
                        break
                    first = m.get(facts.state + 12)
                    for i, words in enumerate(w for w in shown[2:] if len(w) == 6):
                        man, _weeks, _missed, _can, salary, _back = rows[first + i]
                        self.assertEqual([words[2], words[4]], [str(facts.number("shown_overall", man)), str(m.get(man + 0x24) >> 8 & 31)])
                        self.assertEqual(words[5].lstrip("$"), f"{salary * 4 // 10 / 100:.2f}M")       # units of 4,000 dollars; a full build's own 0x31E580 writes them so
                        self.assertEqual(salary % 10, 0)                       # contracts are stored in steps of 40,000 dollars
                        seen += 1
                    self.assertEqual(line, "YOUR ROSTER IS FULL. RELEASE A PLAYER FIRST." if full else "")
        self.assertGreater(seen, 100)


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class ThePages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load()
        if not cls.p.menus.XBE.exists():
            raise unittest.SkipTest("a 128 MB executable is absent")
        cls.m = m = cls.p.Tables(cls.p.install, built=True)
        m.season("MIN", 8)
        m.put(0xE576A4, 8)
        cls.state, cls.store = m.reserve()[1:]
        for c in range(32):
            t = m.team(c)
            men = [m.get(t + 4 * i) for i in range(m.uc.mem_read(t + 0x11C, 1)[0])]
            for i, man in enumerate(men[: c % 21]):                          # 0 to 20 men on the list
                m.put(man + 0x20, m.get(man + 0x20) & ~(255 << 22) | 1 << 31 | (i % 5 + 1) << 22)
                m.uc.mem_write(cls.store + 64 + 164 * c + 4 + 8 * i, struct.pack("<IhBB", man, 0, 0, 2))
            m.uc.mem_write(cls.store + 64 + 164 * c, bytes([c % 21, 0]))
            m.uc.mem_write(t + 0x1F2, bytes([min(c % 18, 65 - len(men)), 0xA5]))
            for i in range(min(c % 18, 65 - len(men))):
                m.put(t + 4 * (len(men) + i), men[-1 - i])

    def words(self):
        self.m.reserve_show()
        return [e[1] for e in self.m.log if e[0] == "word"]

    def test_every_club_every_list_and_the_ends(self):
        m, longest = self.m, 0
        for c in range(32):
            for squad, on_roster in ((0, 0), (0, 1), (1, 0)):
                m.reserve_open(squad, c, 0, 0, on_roster)
                n = self.m.call(m.labels["reserve_men"], args=(2 if squad else on_roster, 0x3009000), budget=9_000_000)
                for pick in {0, max(0, n - 1)}:
                    top = max(0, pick - 6)
                    m.reserve_open(squad, c, pick, top, on_roster)
                    words = self.words()
                    longest = max(longest, n)
                    self.assertIn("BACK", words)
                    self.assertEqual(n > 0, "CARD" in words, (c, squad, on_roster))
                    self.assertEqual(squad, "INJURED ON ROSTER" not in str(words), (c, squad))
                    if n:
                        man = m.get(0x3009000 + 4 * pick)
                        self.assertGreaterEqual(sum(w == m.name(man).upper() for w in words), 2, (c, squad, pick))       # his row and his box
                    else:
                        self.assertTrue(any(w.startswith("NOBODY") for w in words))
        self.assertGreater(longest, 11)

    def test_who_can_play_hurt_is_not_out(self):
        """Bosa, Evans and Williams: 84 TODAY, CAN PLAY HURT on the desk, and here OUT 2 MORE WEEKS, WEEKS OUT and the week he is healed
        (final1228, 12/27). Every grade of the game's injury report once, a season's injury and a career's, in my team and in another one."""
        m, mine = self.m, 31
        self.assertEqual(m.get(0xE3C0A0), m.team(mine))
        table = lambda t: (m.get(0x4FDC08 + 0x80 * t), m.uc.mem_read(0x4FDC08 + 0x80 * t + 12, 1)[0])
        career = next((t | (m.get(table(t)[0] + 16 * k) >> 5 & 31) << 5, m.get(table(t)[0] + 16 * k) >> 26) for t in range(23) for k in range(table(t)[1])
                      if m.get(table(t)[0] + 16 * k) & 0x20000)
        for club in (mine, 13):
            man = next(p for i in range(53) if (p := m.get(m.team(club) + 4 * i)) and not m.get(p + 0x20) >> 31)
            kept = [m.get(man + at) for at in (0x20, 0x24, 0x28)]
            try:
                for name, grade, weeks, kind, line in (("probable", 1, 1, 0, "CAN PLAY HURT, 1 MORE WEEK."), ("questionable", 2, 2, 0, "CAN PLAY HURT, 2 MORE WEEKS."),
                                                       ("doubtful", 3, 40, 0, "CAN PLAY HURT, 40 MORE WEEKS."), ("out", 4, 2, 0, "OUT 2 MORE WEEKS."),
                                                       ("season", 4, 40, 0, "OUT 40 MORE WEEKS."), ("career", 4, career[1] + 1, career[0], "CAREER-ENDING INJURY.")):
                    m.put(man + 0x20, kept[0] & ~(255 << 22) | 1 << 31 | weeks << 22)
                    m.put(man + 0x24, kept[1] & ~(7 << 28) | grade << 28)
                    m.put(man + 0x28, kept[2] & ~0x3FF | kind)
                    m.reserve_open(0, club, 0, 0, 1)
                    n = m.call(m.labels["reserve_men"], args=(1, 0x3009000), budget=9_000_000)
                    pick = [m.get(0x3009000 + 4 * i) for i in range(n)].index(man)
                    m.reserve_open(0, club, pick, max(0, pick - 6), 1)
                    words, plays = self.words(), grade < 4
                    with self.subTest(club=club, injury=name):
                        self.assertIn(line, words)
                        self.assertEqual("INJURED RESERVE: AT LEAST 4 GAMES." in words, club == mine and name != "career")
                        self.assertEqual(("WEEKS HURT" in words, "WEEKS OUT" in words), (plays, not plays))
                        box = words[words.index("WEEKS HURT" if plays else "WEEKS OUT"):]
                        self.assertEqual(box[1], str(weeks))
                        back = box[box.index("BACK") + 1]
                        self.assertEqual(back == "NOW", plays, back)
                        self.assertEqual(back == "OUT", name in ("season", "career"), back)
                        self.assertEqual("BRING BACK" in words, False)     # NOW is no offer here: that button belongs to the other list
            finally:
                for at, word in zip((0x20, 0x24, 0x28), kept):
                    m.put(man + at, word)

    def test_the_first_button_says_what_it_does(self):
        m, mine = self.m, self.p.names.index("MIN") if hasattr(self.p, "names") else 31
        for club, squad, on_roster, word in ((mine, 0, 1, "PLACE ON INJURED RESERVE"), (mine, 1, 0, "ELEVATE"), (13, 1, 0, "SIGN"),
                                             (mine, 0, 0, "WHY NOT YET"), (13, 0, 0, None)):
            m.reserve_open(squad, club, 0, 0, on_roster)
            words, every = self.words(), {"PLACE ON INJURED RESERVE", "ELEVATE", "SIGN", "WHY NOT YET", "BRING BACK"}
            self.assertEqual({word} - {None}, every & set(words), (club, squad, on_roster))

    def test_all_other_messages_stay_the_modules(self):
        """Our step function draws on message 7; every other one goes to the game's own, as it did."""
        m, seen = self.m, []
        hook = m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: seen.append(m.reg("EDX")), begin=screen.HANDLER, end=screen.HANDLER)
        try:
            for msg in range(1, 29):
                if msg != 7:
                    seen.clear()
                    try:
                        m.call(m.labels["reserve_page"], ecx=m.menu, edx=msg, budget=1000)
                    except Exception:                                      # what the game does with it is not asked here
                        pass
                    self.assertEqual([msg], seen[:1])
        finally:
            m.uc.hook_del(hook)


class OnTheDisc(unittest.TestCase):
    def setUp(self):
        xbe = load().menus.XBE if HAVE else None
        if not xbe or not xbe.exists():
            self.skipTest("a 128 MB executable is absent")
        self.payload = xbe.read_bytes()                                    # brought to this tree's state by tools/roster_table/current.py

    def test_both_owners_read_applied_and_each_sees_damage(self):
        self.assertEqual("applied", screen.status(self.payload), screen.refusal(self.payload))
        pages = screen.pages(self.payload)
        done = table.apply(self.payload, enabled=True)[0]
        self.assertEqual(("applied", "applied"), (table.status(done), screen.status(done)), screen.refusal(done))
        self.assertEqual(pages, screen.pages(done))
        self.assertEqual("already_applied", screen.apply(done)[1]["status"])
        image = XbeImage(done)
        word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
        start = table._places(done)[0]
        for step, event in pages:
            self.assertEqual((start + table.LABELS["reserve_page"], screen.EVENT_NONE), (word(step), word(event)))
            for va in (step, event, step + 4):
                bad = bytearray(done)
                bad[image.offset(va, 4) + 2] ^= 0x55
                self.assertEqual("foreign", screen.status(bytes(bad)), hex(va))
        self.assertEqual([word(start + table.LABELS[k]) for k in ("reserve_state", "reserve_store")],
                         [screen.allocations(done)["data"]["va"], screen.rules.store_va(done)])

    def test_the_list_of_original_words_comes_back_whole(self):
        rows = [(0x10000 + 4 * i * i, (i * 7919) % 97 * 0x10001) for i in range(490)]
        self.assertEqual(dict(rows), table._unpack(table._pack(rows) + b"\xcc" * 9))
        done = table.apply(self.payload, enabled=True)[0]
        image, now = XbeImage(done), XbeImage(self.payload)
        saved = table._unpack(image.read(table._places(done)[0] + table.CODE_SIZE - table.SAVED, table.SAVED))
        self.assertGreater(len(saved), 400)
        self.assertEqual({va: struct.unpack("<I", now.read(va, 4))[0] for va in saved}, saved)


if __name__ == "__main__":
    unittest.main()
