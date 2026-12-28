"""MyNFL's own pages: the compiled code on the game's own draft logic (Unicorn), and the installer."""
import importlib.util
import os
import re
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/mynfl_pages")]
from mod_editor.core import nfl2k5_draft_clock as clock          # noqa: E402
from mod_editor.core import nfl2k5_mynfl_pages as pages          # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space            # noqa: E402

RETAIL = os.environ.get("NFL2K5_RETAIL_XBE")
needs_retail = unittest.skipUnless(RETAIL and os.path.exists(RETAIL), "needs the original executable")


def compiler():
    """tools/mynfl_pages/build.py under a name of its own (several tools have a build.py)."""
    spec = importlib.util.spec_from_file_location("mynfl_pages_build", ROOT / "tools/mynfl_pages/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def viewer():
    """The offline viewer, or a skip where its packages, compiler or roster are missing."""
    if not RETAIL:
        raise unittest.SkipTest("needs the original executable")
    try:
        import view_draft
        return view_draft, view_draft.Draft()
    except (ImportError, OSError) as exc:
        raise unittest.SkipTest(f"the viewer's files are missing: {exc}") from exc


class Written(unittest.TestCase):
    @needs_elf32
    def test_code_file_is_what_the_sources_give(self):
        build = compiler()
        self.assertEqual(build.TARGET.read_text(), build.module())

    @needs_elf32
    def test_moved_code_is_the_code_linked_there(self):
        build = compiler()
        body = build.code(0x1564320, 0x14FEBE0, 0x14F129F)[0]
        self.assertEqual(pages.code_for(0x1564320, 0x14FEBE0, 0x14F129F)[:len(body)], body)


    def test_every_page_that_is_drawn_is_also_registered(self):
        """Every page the sources know by its definition stands in PAGES (its word +8), so none is only drawn offline."""
        import re
        here = ROOT / "tools/mynfl_pages"
        named = [int(v, 16) for name in ("hub.c", "week.c") for line in (here / name).read_text().splitlines()
                 if re.match(r"#define (DESK|OFFICE|ESPN_COM) |static const U pages|enum \{ MATCHUP", line)
                 for v in re.findall(r"0x5[0-9a-f]{5}", line)]
        self.assertEqual(len(set(named)), 16)
        self.assertEqual([hex(p) for p in named if p + 8 not in pages.PAGES], [])


@needs_retail
class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = Path(RETAIL).read_bytes()
        cls.clocked = clock.apply(cls.retail)[0]

    def test_with_the_draft_clock(self):
        new, receipt = pages.apply(self.clocked)
        self.assertEqual((pages.status(self.clocked), pages.status(new), clock.status(new), space.status(new)),
                         ("retail", "applied", "applied", "applied"))
        self.assertEqual(int(receipt["old_draw"], 16), clock.draw_entry(clock.allocation(self.clocked)["va"]))
        for va, (old, name) in pages.WORDS.items():
            self.assertEqual(struct.unpack("<I", pages.XbeImage(self.retail).read(va, 4))[0], old)
            self.assertEqual(struct.unpack("<I", pages.XbeImage(new).read(va, 4))[0],
                             int(receipt["code_va"], 16) + pages.built.LABELS[name])
        for payload, message in ((self.retail, 8), (new, 0x7F), (pages.underlying_view(new), 8)):
            self.assertEqual([struct.unpack("<I", pages.XbeImage(payload).read(va, 4))[0]
                              for va in pages._second_pictures(payload, 0)], [message] * len(pages.OVERDRAWN))
        # the old strip asks us first, and is back when the hooks are off
        rel = struct.unpack("<xi", pages.XbeImage(new).read(pages.STRIP, 5))[0]
        self.assertEqual(pages.STRIP + 5 + rel, int(receipt["code_va"], 16) + pages.built.LABELS["old_strip"])
        self.assertEqual(pages.XbeImage(pages.underlying_view(new)).read(pages.STRIP, 5), pages.RETAIL_STRIP)
        # the draft clock replays on top without touching the page
        self.assertEqual(clock.apply(new)[0], new)
        again, receipt = pages.apply(new)
        self.assertEqual((again, receipt["changed_bytes"]), (new, 0))

    def test_one_hour_of_scouting_does_not_read_1_hours(self):
        """Scouting Manager in the running game, 12/26: A. ABBOTT, TODAY "1 HOURS". The text belongs to that column alone."""
        new = pages.apply(self.clocked)[0]
        text = lambda payload: pages.XbeImage(payload).read(0xEB64BC, 22).decode("utf-16le").split("\0")[0]
        self.assertEqual([text(p) for p in (self.retail, new, pages.underlying_view(new))], ["%d hours  ", "%d hr", "%d hours  "])
        self.assertEqual(pages.XbeImage(new).read(0xEB64D4, 8), pages.XbeImage(self.retail).read(0xEB64D4, 8))      # no hours: --- as before
        users = [va for va in range(0xEB64BC, 0xEB64D2) if self.retail.count(struct.pack("<I", va))]
        self.assertEqual((users, self.retail.count(struct.pack("<I", 0xEB64BC))), ([0xEB64BC], 1))
        self.assertEqual(pages.XbeImage(self.retail).read(0x35F9DB, 5), b"\x68" + struct.pack("<I", 0xEB64BC))

    def test_run_defense_has_one_name(self):
        """The Rookie Card said RUN COVERAGE for the number the player card, the tables and Create Player call RUN DEFENSE."""
        new = pages.apply(self.clocked)[0]
        for va, (old, ours) in pages.TEXTS.items():
            for payload, text in ((self.retail, old), (new, ours), (pages.underlying_view(new), old)):
                room = pages.XbeImage(payload).read(va, 2 * len(old) + 2)
                self.assertEqual(room, text.encode("utf-16le").ljust(len(room), b"\0"), hex(va))
            inside = [hex(va + i) for i in range(1, 2 * len(old) + 2) if self.retail.count(struct.pack("<I", va + i))]
            self.assertEqual(inside, [], "something reads the text from its middle")
        self.assertEqual(self.retail.lower().count("run coverage".encode("utf-16le")), sum(old.lower() == "run coverage" for old, _ in pages.TEXTS.values()))
        self.assertEqual(self.retail.count(b"\0\0" + "RCO\0".encode("utf-16le")), sum(old == "RCO" for old, _ in pages.TEXTS.values()))

    def test_without_the_draft_clock(self):
        base = space.apply(self.retail, (space.COMP_PICKS_REQUEST,), scaleout=True)[0]
        new, receipt = pages.apply(base)
        self.assertEqual((pages.status(new), receipt["old_draw"]), ("applied", hex(pages.RETAIL_DRAW)))

    def test_refuses(self):
        with self.assertRaises(pages.MyNflPagesError):
            pages.apply(self.retail)                  # no extended space
        new = bytearray(pages.apply(self.clocked)[0])
        at = pages.XbeImage(bytes(new)).offset(pages.SLOT, 4)
        struct.pack_into("<I", new, at, 0x326254)
        self.assertEqual(pages.status(bytes(new)), "foreign")


@needs_elf32
class Phone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.preview, cls.m = viewer()
        cls.phone = cls.preview.build.code(cls.preview.build.VIEW_CODE, cls.preview.build.VIEW_STATE)[1]["phone"]

    def state(self):
        v = [self.m.get(self.phone + 4 * i) for i in range(22)]
        return dict(team=v[1], picks=v[2], count=v[3], men=v[9:15], ranks=v[15:21])

    def draw(self):
        self.m.log.clear()
        self.m.draw("phone_draw", 60_000_000)
        return self.state()

    def test_speaks_for_the_persons_club_and_leaves_the_draft_alone(self):
        m = self.m
        m.at(1, 11, 31)
        flags = [m.uc.mem_read(p + 8, 1)[0] for p in m.class_of]
        s = self.draw()
        self.assertEqual((s["team"], s["picks"], s["count"]), (m.team(m.me), 3, 6))
        self.assertEqual((m.get(0xE3C0A8), m.get(0xE3C0A4)), (0, 10))
        self.assertEqual(flags, [m.uc.mem_read(p + 8, 1)[0] for p in m.class_of])
        self.assertEqual(s["men"], [m.get(0xC95C08 + 4 * i) for i in range(6)])      # A drafts from this list
        self.assertEqual(len(set(s["men"])), 6)
        self.assertTrue(all(m.uc.mem_read(p + 8, 1)[0] & 0x10 for p in s["men"]))
        m.at(1, 14)
        self.assertEqual(self.draw()["men"], s["men"])      # what he was told while waiting still holds at his pick

    def test_the_phone_names_needs_by_the_team_and_leaves_the_suggestions_alone(self):
        """Pick 1 of round 1: the game's list starts with a quarterback for every team. The six men are still the game's own for that
        pick; the sentence and OUR NEEDS go by the roster and skip a position of one starter who is 88 or better."""
        m = self.preview.Draft()
        type(self).m, keep = m, self.m
        self.addCleanup(setattr, type(self), "m", keep)
        club = m.team(m.me)

        def order(round_, pick):
            at = m.alloc(68)
            m.call(0x31DEA0, ecx=club, edx=round_, args=(pick, at), budget=60_000_000)
            return [m.get(at + 4 * i) for i in range(17)]

        def best(code):
            men = [m.get(club + 4 * i) for i in range(m.uc.mem_read(club + 0x11C, 1)[0])]
            return max((m.call(m.labels["shown_overall"], args=(p,), budget=20_000_000) for p in men if m.uc.mem_read(p + 0x35, 1)[0] == code), default=0)
        line = list(m.uc.mem_read(0xE3C0B4, 32))
        line.remove(m.me)
        m.uc.mem_write(0xE3C0B4, bytes([m.me, *line]))                           # he picks first of all
        for round_, pick, asked in ((1, 1, (1, 0)), (3, 14, (2, 13))):
            with self.subTest(round=round_):
                m.at(round_, pick)
                s = self.draw()
                self.assertEqual((s["team"], s["count"]), (club, 6))
                left = [c for c in dict.fromkeys(11 if c == 10 else c for c in order(*asked)) if not (c in (0, 1, 2, 7, 9, 12) and best(c) >= 88)]
                self.assertEqual([m.get(self.phone + 4 * i) for i in (6, 7, 8)], left[:3])
                self.assertNotEqual(left[0], 0)
                m.call(0x324EA0, budget=400_000_000)                             # what the old page did: asks six times for the best man
                men = []
                for _ in range(6):
                    man = m.call(0x31E0F0, ecx=club, edx=0, budget=400_000_000)
                    flags = m.uc.mem_read(man + 8, 1)[0]
                    m.uc.mem_write(man + 8, bytes([flags | 0x20]))
                    men.append(man)
                m.call(0x324EA0, budget=400_000_000)
                self.assertEqual(s["men"], men)
                # The scout says it himself when none of his six plays where the team needs a man most.
                there = any({10: 11}.get(c, c) == left[0] for c in (m.uc.mem_read(man + 0x35, 1)[0] for man in men))
                said = [r[1].lower() for r in m.log if r[0] == "word" and "our biggest need" in r[1].lower()]
                more = [r[1].lower() for r in m.log if r[0] == "word" and "but we like these guys" in r[1].lower()]
                self.assertEqual((said[-1][-1], more[-1:]), (".", []) if there else (",", [f"but we like these guys at {pick}."]))

    def test_the_draft_board_is_ours_too(self):
        """The room's other four views are pages of their own; the old drawing never comes back. (No log in the message: it is huge.)"""
        self.m.at(1, 11, view=1)
        self.draw()
        old, pieces = ("old", 0) in self.m.log, len(self.m.log)
        self.assertFalse(old)
        self.assertGreater(pieces, 40)

    def test_every_view_names_only_buttons_that_act_now(self):
        """X only while another club picks and a pick of ours is still to come, A only on our own (nfl2k5_draft_clock); the board's own page
        has no START."""
        keep, m = self.m, self.preview.Draft()
        type(self).m = m
        self.addCleanup(setattr, type(self), "m", keep)
        m.at(1, 11, view=0)
        m.room()
        names = {"DRAFT", "SIM MY PICK", "NEXT PICK", "SIM TO MY PICK", "SIM TO THE END", "BACK"}
        for view in (0, 1, 4):
            for at, want in (((1, 11), {"NEXT PICK", "SIM TO MY PICK"}), ((1, 14), {"SIM MY PICK"}), ((7, 20), {"NEXT PICK"})):
                m.at(*at, view=view)
                self.draw()
                self.draw()
                said = {r[1] for r in m.log if r[0] == "word"} & names
                self.assertEqual(said - {"DRAFT"}, want | {"BACK"} | ({"SIM TO THE END"} if view != 1 else set()), (view, at))
                if view != 1:
                    self.assertEqual("DRAFT" in said, at == (1, 14), (view, at))

    def test_the_right_stick_shows_every_way_it_has_and_only_those(self):
        """The row under the title: the four pages, an arrow beside each one the game's own list (0xAE31F0) leads to from here."""
        keep, m = self.m, self.preview.Draft()
        type(self).m = m
        self.addCleanup(setattr, type(self), "m", keep)
        m.at(1, 14, view=0)
        m.room()
        pages = {2: "NEEDS", 0: "PLAYER LIST", 3: "SCOUTED", 4: "TEXT SCOUTING"}
        for view in pages:
            m.at(1, 14, view=view)
            self.draw()
            self.draw()
            ways = [m.get(0xAE31F0 + 16 * view + 4 * i) for i in range(4)]
            self.assertEqual({w for w in ways if w != view}, {0} if view else {2, 3, 4})
            said = [r[1] for r in m.log if r[0] == "word"]
            for name in pages.values():
                self.assertIn(name, said, view)
            self.assertFalse({"BOARDS"} & set(said))
        m.at(1, 11, view=1)                                      # the board comes and goes by itself
        self.draw()
        self.draw()
        self.assertNotIn("TEXT SCOUTING", [r[1] for r in m.log if r[0] == "word"])

    def test_pad_and_stick_both_choose_the_column_the_list_is_sorted_by(self):
        """The prospects have one page of columns only: left and right of the pad did nothing (seen in the running game on 12/24)."""
        m = self.preview.Draft()
        m.at(1, 14, view=0)
        m.room()
        menu, table, cursor = 0xC90A64, 0xC90FB4 + 0x65C, m.labels["roster"] + 8
        hit, click = [0], [0]
        for va, answer in ((0x709B0, lambda: int(m.reg("ECX") == 0)), (0xF3780, lambda: hit[0]), (0xF3750, lambda: click[0]), (0x70A50, lambda: click.__setitem__(0, 0) or 0)):
            m.trap(va, answer, *((4,) if va in (0xF3780, 0xF3750, 0x70A50) else ()))

        def frame(way, stick_click=0):
            hit[0], click[0] = way, stick_click
            m.call(m.labels["roster_page"], ecx=menu, edx=6, stop=0xF40F0, budget=400_000_000)
            return m.get(cursor)

        def order():
            return [m.get(m.get(table + 0x40) + 4 * i) for i in range(m.get(table + 0xA4))]
        first = m.get(cursor)
        for right, left in ((8, 4), (0x8000000, 0x4000000)):
            with self.subTest(right=hex(right)):
                self.assertEqual([frame(right), frame(right), frame(0), frame(left), frame(left)], [first + 1, first + 2, first + 2, first + 1, first])
        before, key = order(), m.get(m.labels["roster"])
        frame(8)
        frame(0, 0x40)
        page = m.get(menu)                                       # the preview leaves the refill out: the list is built as on opening (0x1749D0)
        lists = m.get(page + 20)
        m.call(0x35F140, budget=400_000_000)
        m.call(0x1749D0, ecx=table, edx=m.get(lists), args=(menu, *(m.get(lists + 4 * i) for i in (3, 4, 1, 2))), budget=400_000_000)
        m.log.clear()
        m.draw("phone_draw", 400_000_000)
        after = order()
        self.assertTrue(before != after, (key, m.get(m.labels["roster"])))
        times = [w[1] for w in m.log if w[0] == "word" and re.fullmatch(r"[45]\.\d\d", w[1])]
        self.assertEqual(times[:12:2], sorted(times[:12:2]))     # each row has the 40 yards, then the shuttle
        self.assertEqual((len(before), sorted(before) == sorted(after)), (len(after), True))

    def test_the_draft_summary_says_who_was_picked_by_whom(self):
        """White or black opens the room's list of the picks made so far. It was drawn as the person's own roster: his logo beside
        everybody's picks, no team, no round, no pick (seen in the running game on 12/26), and nothing told of the page."""
        keep, m = self.m, self.preview.Draft()
        type(self).m = m
        self.addCleanup(setattr, type(self), "m", keep)
        m.put(0xE3C0A0, m.team(m.me))
        m.at(1, 14, view=0)
        m.room()

        def words():
            self.draw()
            return [r[1].upper() for r in m.log if r[0] == "word"]
        self.assertIn("DRAFT SUMMARY", words())                  # the list of prospects names the way
        clubs = [m.uc.mem_read(0xE3C0B4 + k, 1)[0] for k in range(32)]
        nick = [m.text_at(m.get(m.team(i) + 0x104)).upper() for i in clubs]
        name = lambda p: (m.text_at(m.get(p + 0x10)) + " " + m.text_at(m.get(p + 0x14))).upper()
        m.picked(1, 5, m.class_of[0], clubs[20])                 # last year's draft is still in the league's list of moves
        m.picked(2, 5, m.class_of[1], clubs[20])
        men = m.class_of[100:145]
        for k, man in enumerate(men):
            m.picked(k // 32 + 1, k % 32 + 1, man, clubs[k % 32])
        m.at(2, 14, view=0)
        table = 0xC90FB4 + 0x65C
        for round_, first, count in ((1, 0, 12), (2, 32, 12), (None, 0, 12)):
            m.summary(round_)
            m.put(table + 0xBC, 0)
            said = words()
            with self.subTest(round=round_):
                self.assertIn("NFL DRAFT SUMMARY", said)
                self.assertTrue({"ROUND", "PICK", "TEAM", "PROSPECTS"} <= set(said))
                rows = [i for i, w in enumerate(said) if w in {name(p) for p in men}][:count]
                self.assertEqual([said[i] for i in rows], [name(p) for p in reversed(men[first:first + count])])
                self.assertEqual([said[i - 1] for i in rows], list(reversed([nick[(first + k) % 32] for k in range(count)])))
        self.assertNotIn(name(m.class_of[0]), said)
        m.summary(2)
        m.put(table + 0xBC, 30)                                  # the game counts last year's too: the cursor rests on the last real row
        said = words()
        self.assertEqual(said.count(name(men[-1])), 2)           # in his row and in the box
        for k in range(45, 67):                                  # a round with compensatory picks is longer than 32: all rounds asked for row 64 of nobody
            m.picked(2, k - 31, m.class_of[100 + k], clubs[k % 32])
        m.at(2, 36, view=0)
        self.assertEqual(m.summary(None), 67)
        self.assertEqual([m.get(m.get(table + 0x40) + 4 * k) for k in range(67)], m.class_of[100:167])
        m.summary(3)
        self.assertIn("NO PICKS IN THIS ROUND YET", words())

    def test_another_draft_at_the_same_pick_is_looked_up_anew(self):
        """Team Needs said NOBODY LEFT of the draft before, and Our Board kept a man's old place: the way in is over the desk, which forgets both."""
        keep, m = self.m, self.preview.Draft()
        type(self).m = m
        self.addCleanup(setattr, type(self), "m", keep)
        m.trap(0xF3E90, lambda: 1)
        m.at(1, 11, view=2)
        m.room()

        def words():
            self.draw()
            return [r[1] for r in m.log if r[0] == "word"]

        def desk():
            m.call(m.labels["hub_page"], ecx=m.menu, edx=1, budget=60_000_000)
        code = 1
        m.position(2, code)
        words()
        flags = {p: m.uc.mem_read(p + 8, 1)[0] for p in m.class_of}
        for p in flags:                                  # the draft before: nobody at this position any more
            if m.uc.mem_read(p + 0x35, 1)[0] == code:
                m.uc.mem_write(p + 8, bytes([flags[p] & ~0x10]))
        desk()
        self.assertIn("NOBODY LEFT AT THIS POSITION", words())
        for p, b in flags.items():
            m.uc.mem_write(p + 8, bytes([b]))
        desk()
        self.assertNotIn("NOBODY LEFT AT THIS POSITION", words())

        man = m.get(m.get(0xC90FB4 + 0x65C + 0x40) + 4 * 3)      # any of the room's list, looked at by our scouts
        m.scout(man)
        m.room()
        m.at(1, 11, view=3)
        words()
        self.assertNotIn("NO. 1", words())
        for p, b in flags.items():                       # the next class: he is the best of it
            if p != man:
                m.uc.mem_write(p + 8, bytes([b & ~0x10]))
        desk()
        self.assertIn("NO. 1", words())

    def test_few_and_nobody_left(self):
        m = self.preview.Draft()
        for p in m.class_of[2:]:                                 # all but two are gone
            m.uc.mem_write(p + 8, bytes([m.uc.mem_read(p + 8, 1)[0] & ~0x10]))
        m.at(7, 14)
        type(self).m, keep = m, self.m
        try:
            s = self.draw()
            self.assertEqual((s["count"], s["men"][2:], sorted(s["ranks"][:2])), (2, [0] * 4, [1, 2]))
            for p in m.class_of:
                m.uc.mem_write(p + 8, bytes([m.uc.mem_read(p + 8, 1)[0] & ~0x10]))
            m.at(7, 13)
            self.assertEqual(self.draw()["count"], 0)       # never a man of the own club
        finally:
            type(self).m = keep


@needs_elf32
class Hubs(unittest.TestCase):
    """The desk, the front office and ESPN.com on the disc's own row lists and the real roster."""
    @classmethod
    def setUpClass(cls):
        try:
            import view_hubs
            cls.v, cls.m = view_hubs, view_hubs.Hubs()
        except (ImportError, OSError) as exc:
            raise unittest.SkipTest(f"the viewer's files are missing: {exc}") from exc

    def words(self):
        return [r[1] for r in self.m.log if r[0] == "word"]

    def test_every_row_of_the_game_is_there(self):
        m = self.m
        for page, own in ((self.v.DESK, {}), (self.v.OFFICE, {"CONTRACTS": "ROSTER & CONTRACTS", "FRANCHISE STATUS": "MYNFL STATUS"}),
                          (self.v.ESPN, {"E-MAIL INBOX": "INBOX"})):
            m.open(page)
            shown = []
            for i in range(m.get(m.live + 8)):
                item = m.live + 0x10 + 0x2C * i
                if not m.get(item + 8):
                    name = m.text_at(m.get(item + 0x28)).upper()
                    shown.append(own.get(name, name))
            self.assertEqual(m.message(7), 1)
            drawn = [w.upper() for w in self.words()]
            self.assertEqual([n for n in shown if n not in drawn], [])

    def test_front_office_rows_other_switches_name_have_their_second_line(self):
        """The roster table renames Contracts itself, injured reserve and practice squad are rows of their own switch (seen without a line, 12/24)."""
        m = self.m
        m.open(self.v.OFFICE)
        rows = [i for i in range(m.get(m.live + 8)) if not m.get(m.live + 0x18 + 0x2C * i)]
        for name, line in (("Roster & Contracts", "SIGN, EXTEND AND RELEASE PLAYERS"), ("Injured Reserve", "INJURED PLAYERS OFF THE ACTIVE ROSTER"),
                           ("Practice Squad", "PLAYERS YOU CAN CALL UP"), ("Trades", "MAKE A DEAL WITH ANOTHER TEAM")):
            m.open(self.v.OFFICE)
            m.put(m.live + 0x38 + 0x2C * rows[1], m.string(name))
            m.message(7)
            drawn = [w.upper() for w in self.words()]
            with self.subTest(name=name):
                self.assertIn(name.upper(), drawn)
                self.assertIn(line, drawn)

    def test_only_the_drawing_is_ours(self):
        m = self.m
        m.open(self.v.DESK)
        m.old.clear()
        for msg in (1, 3, 5, 6, 0x13, 0x1B):
            m.message(msg)
        self.assertEqual(m.old, [1, 3, 5, 6, 0x13, 0x1B])
        self.assertEqual((m.message(8), m.old[6:]), (1, []))
        m.put(m.menu, 0x540650)                      # any other page keeps the old drawing
        m.message(7)
        self.assertEqual(m.old[6:], [7])

    def test_the_title_counts_the_preseasons_games_until_week_one(self):
        """The desk said 0-0 while MyNFL SCHEDULE said 1-1 (running game, 12/26): in the preseason both say PRESEASON 1-1. The division's
        table and every other record stay the season's; from week 1 the title is the season's record without a word."""
        m = self.v.Hubs()
        me = [m.team(i) for i in range(32)].index(m.get(0xE3C0A0))
        name = m.text_at(m.get(m.team(me) + 0x104)).upper()
        for w in range(18):
            for g in range(17):
                row = bytes([3 if w < 2 else 1, me, (me + 1 + w) % 32, 9, 1, 27, 6, 30]) if not g else b"\7" + bytes(7)
                m.uc.mem_write(0xE57C40 + 8 * (17 * w + g), row)
                m.uc.mem_write(0xE587F0 + 10 * (17 * w + g), bytes([7 * (1 - w), 0, 0, 0, 0, 7 * w, 0, 0, 0, 0]) if not g and w < 2 else bytes(10))
        for phase, rows, title in ((7, 4, f"{name}  PRESEASON 1-1"), (8, 18, f"{name}  1-1")):
            for va, value in ((0xE576A4, phase), (0xE576B0, rows), (0xE576B4, 2)):
                m.put(va, value)
            for page in (self.v.DESK, 0x52533C, self.v.STATUS):
                m.put(m.labels["hub"], 0)
                m.open(page)
                m.message(7)
                said = [e[1] for e in m.log if e[0] == "word"]
                with self.subTest(phase=phase, page=hex(page)):
                    self.assertIn(title, said)
                    self.assertNotIn(f"{name}  0-0", said)
                    if page == self.v.STATUS:
                        self.assertIn("1-1", said)
                        self.assertEqual("IN THE PRESEASON" in said, phase == 7)
                    if page == self.v.DESK:              # the next game's box: both teams as on the schedule, the division still at zero
                        self.assertIn("1-1", said)
                        self.assertEqual((".000" in said, ".500" in said), (True, phase == 8))

    def test_the_old_words_under_a_table_stand_in_the_clubs_color(self):
        """TRADING BLOCK's box was blue for a burgundy club (running game, 12/26)."""
        import tempfile
        import view_progress
        from PIL import Image
        for club in ("WAS", "SF"):
            m = view_progress.Progress(club)
            m.open(0x55A544)
            style = m.alloc(0x80)
            m.uc.mem_write(style + 16, struct.pack("<2f", 60, 380))
            m.call(m.labels["watch"], ecx=m.menu)
            m.call(m.labels["print_2"], ecx=style, edx=m.string(club + " OFFER"))
            m.call(m.labels["watch"], ecx=m.menu)
            m.draw("table_step", budget=60_000_000)
            with tempfile.TemporaryDirectory() as folder:
                m.paint(Path(folder) / "p.png")
                r, _, b = Image.open(Path(folder) / "p.png").convert("RGB").getpixel((76, 740))
            with self.subTest(club=club):
                self.assertIn(club + " OFFER", [e[1] for e in m.log if e[0] == "word"])
                self.assertGreater(r, 2 * b)

    def test_a_clip_of_the_stadium_music_shows_its_times_and_the_keys_the_game_takes(self):
        """The two pages kept their amplifier of 2004 (running game, 12/26). A and START go on, Y plays or stops, left and right move, B goes back
        (0x359F40, 0x35A0C0)."""
        m = self.v.Hubs()
        m.clip(0x52FD04, start=0, end=15000, length=129000)
        words = [e[1] for e in m.log if e[0] == "word"]
        for want in ("CREATE CLIP", "SELECT START POINT", "BOUNCE", "SOUNDTRACK: SELECT", "2:09", "0:15", "CLIP LENGTH", "SET START", "PREVIEW", "MOVE START", "BACK"):
            self.assertIn(want, words)
        self.assertFalse(any(m.get(m.live + 0x5AC + 4 * i) for i in range(1, 18)))          # the game would write its own prompts over the picture
        m.clip(0x52FE64, start=32000, end=47000, length=129000, playing=39000)
        words = [e[1] for e in m.log if e[0] == "word"]
        for want in ("SELECT END POINT", "0:32", "0:47", "0:39", "NAME CLIP", "STOP", "MOVE END"):
            self.assertIn(want, words)
        for start, end, length in ((0, 0, 0), (4000, 5000, 5000), (3599000, 3600000, 3600000)):         # nothing leaves the page, no division by 0
            for page in (0x52FD04, 0x52FE64):
                m.clip(page, start, end, length)
                corners = [v[0] for e in m.log if e[0] in ("shape", "glyphs") for v in e[2]]
                self.assertTrue(corners and min(corners) >= -1 and max(corners) <= 641, (start, length, min(corners), max(corners)))

    def test_player_progress_shows_a_hurt_man_as_the_healthy_man_he_is(self):
        """Purdy, hurt: 89, -3 FROM 92, while every other page said 92 (running game, 12/26)."""
        import view_progress
        p = view_progress.Progress()
        p.open(view_progress.PROGRESS)
        man = p.men()[0]
        p.look()
        words = lambda: [e[1] for e in p.log if e[0] == "word"]
        whole, calm = bytes(p.uc.mem_read(man, 84)), words()
        overall = p.call(0xE6660, ecx=man)
        for bits in range(1, 0x400):                                    # an injury that costs him something
            p.put(man + 0x28, p.get(man + 0x28) & ~0x3FF | bits)
            if p.call(0xE6660, ecx=man) < overall:
                break
        else:
            self.fail("no injury lowers him")
        hurt = bytes(p.uc.mem_read(man, 84))
        p.put(p.table + 0x64, p.get(p.table + 0x64))
        p.look()
        self.assertEqual(words(), calm)
        self.assertEqual(bytes(p.uc.mem_read(man, 84)), hurt)
        self.assertNotEqual(hurt, whole)

    def test_a_long_name_in_a_trade_offer_ends_before_position_and_rating(self):
        """J. SMITH-WILLIAMS EDGE76: the position ran into the rating (running game, 12/26). In both boxes the league's longest names,
        edge rushers first (the longest word for a position); the pictures' own corners are measured."""
        m = self.v.Hubs()
        m.offer_box()
        first, last = (lambda p: m.text_at(m.get(p + 0x10))), (lambda p: m.text_at(m.get(p + 0x14)))
        men = [p for i in range(32) for p in m.roster(m.team(i))]
        edge = sorted((p for p in men if m.uc.mem_read(p + 0x35, 1)[0] == 16), key=lambda p: (-len(last(p)), p))[:6]
        self.assertIn("Smith-Williams", [last(p) for p in edge])
        longest = sorted(men, key=lambda p: (-len(first(p) + last(p)), p))[:6]
        record, area = 0xE3C27C, m.alloc(16)
        m.uc.mem_write(area, struct.pack("<4f", 96, 510, 1610, 806))
        for six in (edge, longest):
            for side, club, three in ((8, m.club, six[:3]), (0x20, m.team(14), six[3:])):
                for i, value in enumerate((club, *three)):
                    m.put(record + side + 4 * i, value)
            m.log.clear()
            m.call(m.labels["trade_offer"], args=(area, m.team(14)), budget=60_000_000)
            rows, word = [], None
            for e in m.log:
                if e[0] == "word":
                    word = e[1]
                elif e[0] == "glyphs" and e[2]:
                    rows.append((word, min(v[0] for v in e[2]), max(v[0] for v in e[2])))
            for p in six:
                at = next(i for i, r in enumerate(rows) if last(p).upper() in r[0])
                (name, _, end), (spot, begin, stop), (rating, number, _) = rows[at:at + 3]
                with self.subTest(name=name, spot=spot):
                    self.assertTrue(rating.isdigit(), rows[at:at + 3])
                    self.assertIn(name, (f"{first(p)} {last(p)}".upper(), f"{first(p)[0]}. {last(p)}".upper()))
                    self.assertGreater(begin, end)
                    self.assertGreater(number - stop, 3)

    def test_the_week_in_the_title_is_the_old_pages_week(self):
        """0xE576B4 + 1, never past the last one (0x2C0290). 0xE576C0 is the week the schedule is turned to; it stood one behind in the running game."""
        kept = [(va, self.m.get(va)) for va in (0xE576A4, 0xE576B0, 0xE576B4, 0xE576C0)]
        try:
            for phase, week, played, words in ((8, 1, 0, "WEEK 2"), (8, 17, 17, "WEEK 18"), (8, 18, 17, "WEEK 18"), (9, 18, 17, "WILD CARD")):
                for va, value in zip((0xE576A4, 0xE576B0, 0xE576B4, 0xE576C0), (phase, 18 if phase == 8 else 22, week, played)):
                    self.m.put(va, value)
                for page in (0x522190, 0x51FEE4):
                    self.m.open(page)
                    self.m.message(7)
                    with self.subTest(phase=phase, week=week, page=hex(page)):
                        self.assertEqual(next(e[1] for e in self.m.log if e[0] == "word" and re.match("WEEK [0-9]+$|WILD CARD$", e[1])), words)
        finally:
            for va, value in kept:
                self.m.put(va, value)

    def test_every_page_says_how_to_leave_it(self):
        """MyNFL Status has no help table of its own: in the running game its foot bar was empty (12/24)."""
        for entry in pages.PAGES:
            page = entry - 8
            if page in (0x5603E4, 0x5578EC, 0x557B54, 0x557B2C, 0x557DBC):       # the draft room and the contract pages have their own tests
                continue
            with self.subTest(page=hex(page)):
                self.m.open(page)
                self.assertEqual(self.m.message(7), 1)
                self.assertIn("QUIT" if page == self.v.DESK else "BACK", self.words())      # the desk: its last row

    def instructions(self, page):
        """What the main processor does for one picture, the cheapest of six: the ticker puts one club in its place in some."""
        from unicorn import UC_HOOK_BLOCK
        m, seen = self.m, []
        m.open(page)
        m.message(7)
        hook = m.uc.hook_add(UC_HOOK_BLOCK, lambda uc, at, size, _: seen.__setitem__(-1, seen[-1] + size))
        m.uc.ctl_flush_tb()
        for _ in range(6):
            seen.append(0)
            m.message(7)
        m.uc.hook_del(hook)
        return min(seen)                             # bytes of code run through, about three to an instruction

    def test_no_page_works_everything_out_anew_in_every_picture(self):
        """Standings took 15 million instructions a picture, and the running game lost short presses (12/24)."""
        for page in (self.v.DESK, self.v.OFFICE, self.v.ESPN, self.v.STANDINGS, self.v.RANKING, self.v.STATUS):
            with self.subTest(page=hex(page)):
                self.assertLess(self.instructions(page), 5_000_000)

    def order(self, fresh=False):
        m = self.m
        if fresh:
            m.put(m.labels["places_kept"], 0)        # forget it: worked out from the start
        m.open(self.v.STANDINGS)
        m.message(7)
        words = self.words()
        return words[:next(i for i, w in enumerate(words) if w.startswith("|M_"))]       # the page; not the foot bar and the running words

    def test_the_kept_order_is_never_an_old_one(self):
        """Another league from a save, a week simulated, a new season, clubs moved: always the order worked out from the start."""
        import random
        m, rnd = self.m, random.Random(5)
        spans = ((0xE576A0, 0x13C), (0xE5786C, 0x80), (0xE57C40, 22 * 17 * 8), (0xE587F0, 22 * 17 * 10))
        kept = [bytes(m.uc.mem_read(*s)) for s in spans]
        games = [(w, g) for w in range(18) for g in range(17) if m.uc.mem_read(0xE57C40 + (w * 17 + g) * 8, 1)[0] != 7]

        def week(w):                                 # simulated: scores first, then the games are over
            for a, g in games:
                if a == w:
                    m.uc.mem_write(0xE587F0 + (a * 17 + g) * 10, bytes(rnd.choice((0, 3, 7)) for _ in range(10)))
                    m.uc.mem_write(0xE57C40 + (a * 17 + g) * 8, b"\x03")
            m.put(0xE576B4, min(w + 1, 17))

        def person():                                # the person takes over another club: the very last tie break
            table = 0xE5775C
            was = [m.get(table + 4 * i) for i in range(32)]
            for i in range(32):
                m.put(table + 4 * i, was[i - 5])

        def season():                                # a new one, only its first week played (with nothing played the ticker's old code reads week 65535)
            for w, g in games:
                m.uc.mem_write(0xE587F0 + (w * 17 + g) * 10, bytes(10))
                m.uc.mem_write(0xE57C40 + (w * 17 + g) * 8, b"\x01")
            m.put(0xE576B8, 1)
            week(0)

        def clubs():                                 # two clubs change places, in the table and in their divisions
            for table in (0xE5786C, 0xE576D4):
                x, y = m.get(table), m.get(table + 4 * 9)
                m.put(table, y)
                m.put(table + 4 * 9, x)

        def load():
            for (at, _), was in zip(spans, kept):
                m.uc.mem_write(at, was)
        try:
            first = self.order()
            for name, change in (("week 2", lambda: week(1)), ("week 3", lambda: week(2)), ("clubs", clubs), ("person", person), ("season", season), ("save", load)):
                with self.subTest(after=name):
                    change()
                    shown = self.order()
                    self.assertEqual(shown, self.order(fresh=True))
            self.assertEqual(shown, first)
        finally:
            load()

    def test_divisions_stand_as_the_game_sorts_them(self):
        """Seasons in which only a division's own games decide, so clubs beat each other in a circle: the game's own sort (0x2A7C40) says the same."""
        import random
        m, rnd = self.m, random.Random(11)
        spans = ((0xE576A0, 0x13C), (0xE57C40, 22 * 17 * 8), (0xE587F0, 22 * 17 * 10))
        kept = [bytes(m.uc.mem_read(*s)) for s in spans]
        at = m.alloc(16)
        division = {d: [m.get(0xE5786C + 4 * i) for i in range(32) if m.get(0xE576D4 + 4 * i) == d] for d in range(8)}
        index = {m.get(0xE5786C + 4 * i): i for i in range(32)}
        try:
            for season in range(12):
                where = {index[c]: (d, k) for d, clubs in division.items() for k, c in enumerate(rnd.sample(clubs, 4))}
                for w in range(18):
                    for g in range(17):
                        if m.uc.mem_read(0xE57C40 + (w * 17 + g) * 8, 1)[0] != 7:
                            x, y = m.uc.mem_read(0xE57C40 + (w * 17 + g) * 8 + 1, 2)
                            points = [0, 0]                       # all others level; in a division A beats B beats C beats A, and D loses
                            if where[x][0] == where[y][0]:
                                i, k = where[x][1], where[y][1]
                                points[k == 3 or i != 3 and (i + 1) % 3 == k] = 3
                            m.uc.mem_write(0xE587F0 + (w * 17 + g) * 10, bytes((points[0], 0, 0, 0, 0, points[1], 0, 0, 0, 0)))
                            m.uc.mem_write(0xE57C40 + (w * 17 + g) * 8, b"\x03")
                m.put(0xE576B4, 17)
                self.order(fresh=True)
                kept_at = m.labels["places_kept"]
                known = m.get(kept_at + 4)
                self.assertTrue(known)
                for d, clubs in division.items():
                    if not known >> d & 1:
                        continue
                    for k, club in enumerate(clubs):
                        m.put(at + 4 * k, club)
                    m.call(0x2A7C40, ecx=at, edx=4, budget=200_000_000)
                    self.assertEqual(list(m.uc.mem_read(kept_at + 8 + 4 * d, 4)), [index[m.get(at + 4 * k)] for k in range(4)], (season, d))
        finally:
            for (a, _), was in zip(spans, kept):
                m.uc.mem_write(a, was)

    def test_the_key_holds_everything_the_comparison_reads(self):
        from unicorn import UC_HOOK_MEM_READ
        m = self.m
        text = (ROOT / "tools/mynfl_pages/league.h").read_text()
        spans = [(0xE576A0, 0xE577DC), (0xE5786C, 0xE578EC), (0xE57C40, 0xE57C40 + 22 * 17 * 8), (0xE587F0, 0xE587F0 + 22 * 17 * 10), (0xC8AF5C, 0xC8AF64)]
        self.assertIn("{0xe576a0, 0xe577dc}, {0xe5786c, 0xe578ec}", text)
        self.assertIn("{0xe57c40, 0xe57c40 + 22 * 17 * 8}, {0xe587f0, 0xe587f0 + 22 * 17 * 10}, {0xc8af5c, 0xc8af64}", text)
        team = [m.get(0xE5786C + 4 * i) for i in range(32)]
        read = set()
        points = bytes(m.uc.mem_read(0xE587F0, 22 * 17 * 10))
        hook = m.uc.hook_add(UC_HOOK_MEM_READ, lambda uc, kind, at, size, value, _: read.add(at))
        m.uc.ctl_flush_tb()
        try:
            for level in (points, bytes(len(points))):                 # with everything equal the last tie breaks are asked too
                m.uc.mem_write(0xE587F0, level)
                for a in range(32):
                    for b in range(32):
                        if a != b and m.get(0xE576D4 + 4 * a) == m.get(0xE576D4 + 4 * b):
                            m.call(0x2A7A40, ecx=team[a], edx=team[b], args=(18,), budget=60_000_000)
        finally:
            m.uc.hook_del(hook)
            m.uc.mem_write(0xE587F0, points)
        # Below are constants and code, above our own memory and the stack. From 0x14E0000 on the mod's own words: the one read here says
        # that a game is being played live, which no menu page is drawn in.
        game = [a for a in read if 0x570000 <= a < 0x14E0000]
        self.assertTrue(game)
        self.assertEqual([hex(a) for a in game if not any(x <= a < y for x, y in spans)], [])

    def test_a_trade_shows_in_the_first_picture_after_it(self):
        """One man for one man with the same pay: neither the number of men nor the payroll says that something happened."""
        m = self.m
        m.open(self.v.OFFICE)
        m.message(7)
        first = self.words()
        men = m.roster(m.club)
        man = next(p for p in men if m.text_at(m.get(p + 0x14)).upper() in " ".join(first[first.index("PLAYER"):]) and m.get(p + 0x24) & 15 == 1)
        place = m.club + 4 * men.index(man)
        other = next(m.get(t + 4 * i) for t in [m.get(0xE5786C + 4 * 9)] for i in range(m.uc.mem_read(t + 0x11C, 1)[0]) if m.get(m.get(t + 4 * i) + 0x24) & 15 > 1)
        name = m.text_at(m.get(man + 0x14)).upper()
        self.assertTrue(any(name in w for w in first))
        try:
            m.put(place, other)
            m.message(3)                             # back from the trade page
            m.message(7)
            self.assertFalse(any(name in w for w in self.words()))
        finally:
            m.put(place, man)
            m.message(3)

    def test_the_scouting_report_forgets_a_player_who_left(self):
        """The next opponent's best man goes away while another page is open."""
        m = self.m
        m.open(self.v.REPORT, 2)
        m.message(1)
        m.message(7)
        self.addCleanup(m.message, 1)
        words = self.words()
        self.assertIn("THEIR PLAYMAKERS", words)
        club = next(m.team(t) for t in range(32) if m.team(t) != m.club and self.top(m, m.team(t)) in words)
        for _ in range(40):                              # all 32 teams stand, and the list is not due for a new look
            m.message(7)
        name, men = self.top(m, club), m.roster(club)
        place = next(club + 4 * i for i, p in enumerate(men) if self.whole(m, p) == name)
        old = m.get(place)
        self.addCleanup(m.put, place, old)
        m.put(place, min(men, key=lambda p: m.call(m.labels["shown_overall"], args=(p,), budget=20_000_000)))
        m.message(3)
        m.message(7)
        self.assertNotIn(name, self.words())

    @staticmethod
    def whole(m, p):
        return (m.text_at(m.get(p + 0x10)) + " " + m.text_at(m.get(p + 0x14))).upper()

    def top(self, m, club):
        """The first of THEIR PLAYMAKERS: the best man of the ones who carry, catch, rush or cover, and are not hurt."""
        men = [p for p in m.roster(club) if m.uc.mem_read(p + 0x35, 1)[0] not in (1, 2, 12, 13, 14) and not m.get(p + 0x20) >> 31]
        return self.whole(m, max(men, key=lambda p: m.call(m.labels["shown_overall"], args=(p,), budget=20_000_000)))

    def test_the_cap_manager_shows_the_games_own_sums(self):
        """Every year's payroll and cap, a club far over it, and the men on injured reserve, who cost as well."""
        m, page = self.m, 0x584BA8
        man = m.roster(m.club)[0]
        old = bytes(m.uc.mem_read(man, 0x54))
        to = m.alloc(64)

        def money(v):
            m.call(0x31E580, ecx=abs(v), edx=to)
            return ("-$" if v < 0 else "$") + (m.text_at(to).upper() if v else "0")
        try:
            for over in (False, True):
                if over:
                    m.uc.mem_write(man + 10, struct.pack("<H", 65000))
                    m.put(man + 0x24, m.get(man + 0x24) & ~0xF00000F | 0x3000003)
                for year in (0, 3, 5):
                    m.open(page, year)
                    m.message(1)
                    m.message(7)
                    words = self.words()
                    at = words.index("ROOM") + 1
                    for i in range(6):
                        cap, pay = m.call(0x13ECA0, ecx=m.club, edx=1, args=(i,)), m.call(0x347CA0, ecx=i, edx=m.club, args=(0, to))
                        best = m.get(to)
                        self.assertEqual(words[at + 1 + 4 * i:at + 4 + 4 * i], [money(pay), money(cap), money(cap - pay)])
                        if i == year and best:
                            self.assertIn(m.text_at(m.get(best + 0x14)).upper(), " ".join(words[at + 24:at + 28]))
        finally:
            m.uc.mem_write(man, old)

    def test_the_cap_manager_follows_the_row_of_the_games_table(self):
        """The page has no menu list: the pad moves the cursor of the game's table. The year lit is that row, whatever the menu says."""
        m = self.m
        seen = []
        for row in range(6):
            m.open(0x584BA8, row)
            m.put(m.menu + 4, 0)
            m.message(1)
            m.message(7)
            words = " ".join(self.words())
            seen.append(words)
            self.assertIn(f"HIGHEST PAID IN {2026 + row}" if m.call(0x347CA0, ecx=row, edx=m.club, args=(0, 0)) else f"NOBODY IS SIGNED FOR {2026 + row}", words)
        self.assertEqual(len(set(seen)), 6)

    def test_the_owners_second_goal_is_worked_out_once(self):
        """0x2BA3A0 adds up the statistics of the whole league: once when the page opens, never again in a picture."""
        m = self.m
        asked, answer = [], [1]
        old = bytes(m.uc.mem_read(0x2BA3A0, 4))
        m.trap(0x2BA3A0, lambda: asked.append(1) or answer[0])
        try:
            for answer[0], word in ((1, "ON TRACK"), (0, "NOT YET")):
                asked.clear()
                m.open(self.v.STATUS)
                m.message(3)
                for _ in range(3):
                    m.message(7)
                    words = self.words()
                    goal = next(i for i, w in enumerate(words) if w.startswith("BETTER "))
                    self.assertEqual(words[goal + 1], word)
                self.assertEqual(len(asked), 1)
        finally:
            m.uc.mem_write(0x2BA3A0, old)

    def letters(self, club=None, turn=None):
        """Every kind of letter, opened: (kind, words of the picture, the game's own letter)."""
        m = self.m
        club = 5 if club is None else club
        man = m.roster(m.team(club))[0]
        for kind in range(45):
            m.open(0x522A68)
            m.mail((kind, 0, club if kind == 23 else man, club))
            m.read_letter(0)
            self.assertEqual(m.message(7), 1)
            words = self.words()
            record = 0xAECD00 + 0x34 * kind
            m.uc.mem_write(0xCC1414, bytes(2))
            points = m.call(0xC6780, ecx=m.club) + m.call(0xC6720, ecx=m.club)
            said = m.call(m.get(record + 8), ecx=0, edx=m.get(record), budget=60_000_000) if m.get(record + 8) else m.call(0x360230, ecx=0xBD81059D, edx=m.get(record), eax=points)
            yield kind, words, m.text_at(said)

    def test_every_letter_is_shown_whole(self):
        """All 45 kinds, in the longest of their wordings: no word of the game's letter is left out under the table or the edge."""
        m = self.m
        old = bytes(m.uc.mem_read(0xC6780, 8))
        try:
            for turn in range(4):
                m.trap(0xC6780, lambda: turn)
                for kind, words, letter in self.letters():
                    wanted = " ".join(letter.upper().split()).replace("2004-2005", "2026-2027")
                    with self.subTest(kind=kind, turn=turn):
                        self.assertIn(wanted, " ".join(" ".join(words).upper().split()))
        finally:
            m.uc.mem_write(0xC6780, old)

    def test_the_buttons_of_a_letter_name_the_pages_the_game_opens(self):
        m = self.m
        renamed = {0x3616F0: "ROSTER & CONTRACTS", 0x3617F0: "COACHING GAMEPLAN"}
        for kind, words, _ in self.letters():
            record = 0xAECD00 + 0x34 * kind
            for slot in range(3):
                text, action = m.get(record + 0x14 + 8 * slot), m.get(record + 0x18 + 8 * slot)
                if text and action:
                    name = renamed.get(action) or m.text_at(text).split("|LINK|")[1].upper()
                    with self.subTest(kind=kind, name=name):
                        self.assertIn(name, words)
            self.assertIn("BACK", words)

    def test_looking_at_a_letter_changes_nothing(self):
        """The letter under the cursor is shown beside the list; only A marks it as read, and that is the game's own work."""
        m = self.m
        man, mine = m.roster(m.team(5))[0], m.roster(m.club)[0]
        spans = ((0xE3C000, 0x20000), (m.club, 0x200), (mine, 0x54 * 53), (0xCC0FF0, 4), (0xCC1204, 0x10))
        for first in range(0, 45, 9):
            kinds = range(first, first + 9)
            m.open(0x522A68)
            m.mail(*((k, 0, 5 if k == 23 else man, 5) for k in kinds))
            before = [bytes(m.uc.mem_read(*s)) for s in spans]
            for row in range(9):
                m.put(0xCC0FF4 + 0xBC, row)
                m.message(7)
                self.assertIn("9 NEW", self.words())
                self.assertIn("READ", self.words())
            self.assertEqual([bytes(m.uc.mem_read(*s)) for s in spans], before)

    def test_a_letter_keeps_its_own_men(self):
        """The topics of the list write into the same words as the table of a letter (the injury report named another club's man first)."""
        m = self.m
        hurt = [p for p in m.roster(m.club) if m.get(p + 0x20) >> 31]
        self.assertTrue(hurt)
        m.open(0x522A68)
        m.mail((1, 0, 0, 0), (28, 0, m.roster(m.team(5))[0], 5))
        order = [struct.unpack("<H", m.uc.mem_read(0xCC1214 + 2 * i, 2))[0] for i in range(2)]
        m.put(0xCC0FF4 + 0xBC, order.index(0))
        m.call(m.get(0xAECD00 + 0x34 + 0x10), ecx=0)
        first = m.text_at(m.get(m.get(0xCC1A18) + 0x14)).upper()
        for _ in range(3):
            m.message(7)
            self.assertIn(first, " ".join(self.words()))

    def test_an_empty_inbox(self):
        m = self.m
        m.open(0x522A68)
        m.mail()
        m.message(7)
        self.assertIn("NO MESSAGES", self.words())
        self.assertNotIn("READ", self.words())

    def test_a_unit_page_keeps_what_the_old_page_said(self):
        """Totals, four duels and the staff's advice in every club's hands, against the game's own cells."""
        m = self.m
        out = m.alloc(256)
        old = [(va, m.get(va)) for va in (0xE576CC, 0xE3C0A0)] + [(0xE5775C + 4 * i, m.get(0xE5775C + 4 * i)) for i in range(32)]
        hurt = {m.text_at(m.get(p + 0x14)).upper() for t in range(32) for p in m.roster(m.team(t)) if m.get(p + 0x20) >> 31}
        mine, seen, handler = m.club, 0, bytes(m.uc.mem_read(0xF3DA0, 8))
        m.trap(0xF3DA0, lambda: 1)

        def cell(va, i):
            m.uc.mem_write(out, bytes(200))
            m.call(va, ecx=0, edx=i, args=(out, 0, 0), budget=60_000_000)
            return " ".join(m.text_at(out).upper().split())

        def opponent():
            m.call(0x2AE910, edi=0, args=(out, out + 4, 0), budget=9_000_000)
            return m.get(out + 4) if m.get(out) == m.club else m.get(out)
        spelled = dict(PD="PASSES DEFENDED", SCK="SACKS", TKL="TACKLES", FUM="FUMBLES", COM="COMP")

        def booked(club, what):
            """This season's sum over a club's men, straight from their history words."""
            total = 0
            for p in m.roster(club):
                at, year = m.get(p + 0x2C), m.get(p + 0x24) >> 8 & 31
                while at:
                    w = m.get(at)
                    if not w & 0x30000000 and w >> 23 & 31 == year and w >> 16 & 127 == what:
                        total += w & 0xFFFF
                    if w >> 31:
                        break
                    at += 4
            return total
        try:
            for t in range(0, 32, 3):
                m.club = m.team(t)
                for i in range(32):
                    m.put(0xE5775C + 4 * i, int(i == t))
                for va in (0xE576CC, 0xE3C0A0):
                    m.put(va, m.club)
                for page, opens in ((0x51F630, 0x2B1810), (0x51F880, 0x2B1820), (0x51F758, 0x2B1830), (0x51F9A8, 0x2B1840)):
                    m.call(opens, ecx=m.menu, budget=60_000_000)
                    m.open(page)
                    m.message(3)
                    m.message(7)
                    words = [" ".join(w.upper().split()) for w in self.words()]
                    if "NO GAME TO PREPARE FOR" in words:
                        continue
                    seen += 1
                    with self.subTest(club=t, page=hex(page)):
                        at = words.index("HEAD TO HEAD")
                        self.assertIn(" ".join(cell(0x2AF2C0, i) for i in range(3)).strip(), " ".join(words))
                        totals = [w for i in range(4) for w in (cell(0x2AFBF0, 2 + i), spelled.get(cell(0x2AFBF0, 6 + i), cell(0x2AFBF0, 6 + i)))]
                        # Three of them the original adds up wrong: interceptions caught for thrown ones, and sacks without their halves.
                        if page != 0x51F758:
                            passing = page == 0x51F630
                            self.assertEqual(totals[7], "INT" if passing else "SACKS")
                            totals[6] = str(booked(opponent(), 10)) if passing else f"{booked(opponent(), 19) / 2:.1f}".removesuffix(".0")
                        elif int(totals[0]):                 # yards a carry: the original adds up the men's averages, cut to whole yards
                            tenths = (abs(int(totals[2])) * 10 + int(totals[0]) // 2) // int(totals[0])
                            totals[4] = ("-" if int(totals[2]) < 0 and tenths else "") + f"{tenths // 10}.{tenths % 10}"
                        self.assertIn(" ".join(totals), " ".join(words))
                        # under the advice: the two numbers the game compared, when the weakest duel is one between two men
                        kind, box = (0x51F630, 0x51F880, 0x51F758, 0x51F9A8).index(page), m.alloc(64)
                        compared = [[m.call(0x2AEEF0, eax=box, ecx=box, edx=m.get(0x520DF0 + 4 * (16 * kind + 4 * row + 2 * side + 1)),
                                            args=(m.club if side else opponent(),), budget=9_000_000) for side in range(2)] for row in range(4)]
                        worst = max(range(4), key=lambda k: (compared[k][0] - compared[k][1], k))
                        named = [w for w in words if re.search(r"\d [A-Z ]+ AGAINST .* \d", w)]
                        self.assertEqual(bool(named), worst > 1 and compared[worst][0] >= compared[worst][1], (named, compared))
                        if named:
                            self.assertEqual([int(n) for n in re.findall(r" (\d+) ", named[0] + " ")], compared[worst][::-1], named)
                        for row in range(4):     # drawn: his value, ours, his man, ours, VS
                            drawn = words[at + 1 + 5 * row:at + 5 + 5 * row]
                            for side in range(2):
                                name, value = cell(0x2AF1D0, 4 * row + 2 * side + 1), cell(0x2AF1D0, 4 * row + 2 * side + 2)
                                self.assertTrue(drawn[2 + side].endswith(name.split(", ")[0]), (drawn, name))
                                if drawn[side] != value:       # a hurt man: every new page shows the healthy one's overall
                                    self.assertIn(name.split(", ")[0].split(". ")[-1], hurt)
                                    self.assertGreater(int(drawn[side]), int(value))
            self.assertGreater(seen, 20)
        finally:
            m.uc.mem_write(0xF3DA0, handler)
            m.club = mine
            for va, value in old:
                m.put(va, value)

    def test_the_league_is_not_touched(self):
        m = self.m
        spans = ((0xE3C000, 0x20000), (m.club, 0x200), (m.roster(m.club)[0], 0x54 * 53))
        before = [bytes(m.uc.mem_read(*s)) for s in spans]
        for page in (self.v.DESK, self.v.OFFICE, self.v.ESPN, self.v.STANDINGS, self.v.RANKING, self.v.STATUS):
            m.open(page)
            self.assertEqual(m.message(7), 1)
        self.assertEqual([bytes(m.uc.mem_read(*s)) for s in spans], before)

    def test_a_sends_the_offer_and_only_left_and_right_change_it(self):
        """The game's own page routine 0x347B00 behind ours: A = START (message 0xB), once, and not the press that opened the page."""
        import contract_cases as cases
        m = self.m
        block = m.alloc(0x800)
        m.uc.mem_write(block, bytes(0x800))
        sent, said = [], []
        for va, answer in ((0x6E2D0, block), (0x143FC0, 0), (0x347830, None), (0x347160, None), (0x347310, None), (0x14D390, None), (0x347210, None)):
            m.trap(va, lambda answer=answer: answer)
        m.trap(0x6E4E0, lambda: sent.append(m.get(m.reg("ESP") + 4)) or 1, 4)
        man = cases.free_agents(m)[0]
        rec = cases.open_offer(m, man, 4, 1)
        m.open(cases.OFFER)
        m.put(0xCB8C40, 0)

        def press(bits, held=None, repeat=0):
            for va, v in ((0xB37A78, bits), (0xB37A7C, bits | repeat), (0xB37A88, bits if held is None else held)):
                m.put(va, v)
            before = m.get(rec + 12) & 0xFFFF
            m.call(m.labels["contract_tick"], ecx=m.menu, budget=20_000_000)
            self.assertEqual(m.get(0xB37A78), bits)              # the words are back for everybody else
            if (bits | repeat) & 0x100:
                m.call(m.labels["contract_page"], ecx=m.menu, edx=12)
            m.message(7)
            return (m.get(rec + 12) & 0xFFFF) - before
        m.call(m.labels["contract_page"], ecx=m.menu, edx=1, stop=0xF3DA0)
        self.assertEqual(press(0x100), 0)                        # the press that opened the page is still down
        self.assertEqual(press(0, held=0x100, repeat=0x100), 0)
        self.assertEqual(sent, [])
        press(0)
        self.assertEqual((press(0x800), press(0, 0x800, 0x800), sent), (0, 0, []))      # Y
        self.assertGreater(press(0x8000000), 0)
        self.assertLess(press(0x4000000), 0)
        press(0)
        self.assertEqual((press(0x100), sent), (0, [11]))        # A
        self.assertEqual((press(0, 0x100, 0x100), sent), (0, [11]))      # held: not again
        press(0)
        press(0x100)
        self.assertEqual(sent, [11, 11])

    def test_the_rankings_keep_the_last_result_in_the_offseason(self):
        """The game's own function looks back from the running week, and that is week 1 again once the season is over."""
        import view_hubs as v
        m = self.m
        m.season("SF", 18)
        kept = {a: m.get(a) for a in (0xE576A4, 0xE576B0, 0xE576B4, 0xE576B8)}
        try:
            shown = {}
            for phase, end, week, year in ((8, 18, 17, 0), (1, 1, 0, 1), (5, 1, 0, 1), (6, 1, 0, 1)):
                now = dict(zip(kept, (phase, end, week, year)))
                for a, x in now.items():
                    m.put(a, x)
                m.open(v.RANKING)
                m.message(7)
                shown[phase] = [w for w in self.words() if re.match(r"@?[A-Z]{2,3} [WLT]\d+-\d+$", w)]
                m.open(v.STATUS)
                m.message(7)
                words = self.words()
                shown[phase].append(words[words.index("LAST GAME") + 1])
                self.assertIn("THIS SEASON" if phase == 8 else "LAST SEASON", words)
                self.assertIn("HIS GOALS FOR THIS SEASON" if phase == 8 else "HIS GOALS FOR NEXT SEASON", words)
                if phase < 7:
                    self.assertEqual(words.count("NOT YET"), 3)        # they are new, the finished season can't have met them
                self.assertEqual({a: m.get(a) for a in now}, now)      # the pages give the game its own values back
            self.assertGreater(len(shown[8]), 20)
            for phase in (1, 5, 6):
                self.assertEqual(shown[phase], shown[8], phase)
        finally:
            for a, x in kept.items():
                m.put(a, x)

    def test_contracts_that_ran_out_show_what_they_paid_last(self):
        """In the offseason the game's own salary column is zero for them (seen in the running game, 12/25)."""
        m = self.m
        phase, men = m.get(0xE576A4), m.roster(m.club)[:12]
        old = {p: bytes(m.uc.mem_read(p, 0x54)) for p in men}
        try:
            m.put(0xE576A4, 2)
            paid = {}
            for p in men:
                c = m.get(p + 0x24)
                years, amount, bonus = c >> 24 & 15, m.get(p + 8) >> 16, c >> 20 & 15
                units = m.call(0xE6040, ecx=amount, edx=c >> 16 & 15, args=(bonus, years - 1, years)) + m.call(0xE6020, ecx=amount, edx=bonus, args=(years,))
                m.put(p + 0x24, c & ~15)
                to = m.alloc(64)
                m.call(0x31E580, ecx=units, edx=to)
                paid[m.text_at(m.get(p + 0x14)).upper()] = m.text_at(to).upper()
            m.open(self.v.OFFICE)
            m.put(m.labels["hub"], 0)
            m.message(7)
            words = [w.upper() for w in self.words()]
            at = words.index("CONTRACTS THAT HAVE RUN OUT")
            self.assertIn("LAST PAY", words[at:at + 6])
            rows = words[at + 5:at + 25]
            self.assertEqual(len(rows), 20)
            for i in range(0, 20, 4):
                name = next(n for n in paid if rows[i].endswith(n))
                self.assertEqual(rows[i + 3], paid[name])
        finally:
            m.put(0xE576A4, phase)
            for p, b in old.items():
                m.uc.mem_write(p, b)
            m.put(m.labels["hub"], 0)

    def test_a_team_that_only_waits_for_its_opponent_is_not_told_its_season_is_over(self):
        """49ers 13-4, first in the NFC West, week 18 played: YOUR SEASON IS OVER (running game, 12/25). All 32 teams, from the last
        week to the champion; the game's own 0x247690 fills the bracket after each playoff game."""
        m = self.v.Hubs()
        teams, weeks = [m.team(i) for i in range(32)], m.uc.mem_read(0x5151C4, 1)[0]
        self.assertEqual(weeks, 18)
        over, waits = "YOUR SEASON IS OVER", "OPPONENT TO BE DECIDED"
        lines = (over, "YOUR SCHEDULE IS COMPLETE", "IN THE PLAYOFFS", "FIRST-ROUND BYE", "DIVISIONAL ROUND", "CHAMPIONSHIP GAME", "SUPER BOWL", "SUPER BOWL CHAMPIONS", waits, "NEXT GAME")

        def said():
            out = []
            for t in teams:
                m.put(0xE3C0A0, t)
                m.put(m.labels["hub"], 0)
                m.open(self.v.DESK)
                m.message(7)
                words = {e[1].upper() for e in m.log if e[0] == "word"}
                out.append(tuple(line for line in lines if line in words and (line != "SUPER BOWL" or waits in words)))      # the title says it as well
            return out
        game, flags, points = (lambda w, g: 0xE57C40 + 8 * (17 * w + g)), (lambda w, g: 0xE57954 + 2 * (17 * w + g)), {}
        m.trap(0xC5110, lambda: points.get((m.reg("ECX"), m.reg("EDX")), (0, 0))[0])
        m.trap(0xC5150, lambda: points.get((m.reg("ECX"), m.reg("EDX")), (0, 0))[1])
        for w in range(22):
            for g in range(17):
                m.uc.mem_write(game(w, g), bytes([3 if w < weeks else 0]) + m.uc.mem_read(game(w, g) + 1, 7) if w < weeks else bytes(8))
                if w >= weeks:
                    m.uc.mem_write(flags(w, g), bytes(2))
        m.put(0xE576A4, 8)
        m.put(0xE576B4, 17)
        # Seeds 1 to 7 of both sides, teams that are not the first of the league (its number is what an empty place holds).
        afc, nfc = range(1, 8), range(11, 18)
        for t in teams:
            m.uc.mem_write(t + 0x1EA, bytes(4))
        self.assertEqual(said(), [(over,)] * 32)
        # One game of the last week is still open and nobody is marked: its two teams have a next game, no other one is out yet.
        two = tuple(m.uc.mem_read(game(17, 0) + 1, 2))
        m.uc.mem_write(game(17, 0), b"\0")
        self.assertEqual(said(), [("NEXT GAME",) if i in two else ("YOUR SCHEDULE IS COMPLETE",) for i in range(32)])
        m.uc.mem_write(game(17, 0), b"\3")
        for side in (afc, nfc):
            for seed, i in enumerate(side):
                m.uc.mem_write(teams[i] + 0x1EA, b"\x11\x11\x11\x11" if not seed else b"\x11\x11\0\0" if seed < 4 else b"\x11\0\0\0")
        want = [(over,)] * 32
        for i in (*afc, *nfc):
            want[i] = ("IN THE PLAYOFFS", "FIRST-ROUND BYE") if i in (afc[0], nfc[0]) else ("IN THE PLAYOFFS", waits)
        self.assertEqual(said(), want)
        for c, side in enumerate((afc, nfc)):
            for k in range(3):
                m.uc.mem_write(game(18, 3 * c + k), bytes([0, side[1 + k], side[6 - k], 1, 0x10, 0, 4, 0]))
                m.uc.mem_write(flags(18, 3 * c + k), b"\1\1")
            m.uc.mem_write(game(19, 2 * c), bytes([0, side[0], 0, 1, 0x10, 0, 4, 0]))
            m.uc.mem_write(flags(19, 2 * c), b"\1\0")
        m.put(0xE576A4, 9)
        m.put(0xE576B0, 22)
        alive = {*afc, *nfc}
        byes = {afc[0], nfc[0]}
        names = ("DIVISIONAL ROUND", "CHAMPIONSHIP GAME", "SUPER BOWL")
        for w, games in ((18, 6), (19, 4), (20, 2), (21, 1)):
            m.put(0xE576B4, w)
            for g in (None, *range(games)):
                if g is not None:                    # the visitors win every second game
                    home, away = m.uc.mem_read(game(w, g) + 1, 2)
                    self.assertEqual(m.get(flags(w, g)) & 0xFFFF, 0x0101)
                    points[w, g] = (20, 23) if g % 2 else (24, 17)
                    alive.discard(home if g % 2 else away)
                    m.uc.mem_write(game(w, g), b"\3")
                    m.call(0x247690, budget=100_000_000)
                known = {i for r in range(18, 22) for k in range(6) if m.get(flags(r, k)) & 0xFFFF == 0x0101 and m.uc.mem_read(game(r, k), 1)[0] != 3
                         for i in m.uc.mem_read(game(r, k) + 1, 2)}
                played = {i for r in range(18, 22) for k in range(6) if (r, k) in points for i in m.uc.mem_read(game(r, k) + 1, 2)}
                want = []
                for i in range(32):
                    rounds = sum((r, k) in points and i in m.uc.mem_read(game(r, k) + 1, 2) for r in range(18, 22) for k in range(6)) + (i in byes)
                    want.append((over,) if i not in alive else ("NEXT GAME",) if i in known else ("SUPER BOWL CHAMPIONS",) if rounds == 4 else
                                ("FIRST-ROUND BYE", waits) if i not in played else (names[rounds - 1], waits))
                with self.subTest(row=w, played=g):
                    self.assertEqual(said(), want)
        self.assertEqual(len(alive), 1)

    def test_every_part_of_the_year_has_its_own_line(self):
        """49ers, all preseason games played, week 1 still to come: YOUR SEASON IS OVER (final1228, 12/27). The desk of every team through
        the year: the finished season's six steps, the preseason the game itself makes (0x2BF8A0), then week 1."""
        m = self.v.Hubs()
        teams, first_season = [m.team(i) for i in range(32)], bytes(m.uc.mem_read(0xE57C40, 22 * 17 * 8))
        game = lambda w, g: 0xE57C40 + 8 * (17 * w + g)
        state = lambda w, g: m.uc.mem_read(game(w, g), 1)[0]
        clubs = lambda w, g: tuple(m.uc.mem_read(game(w, g) + 1, 2))
        lines = ("YOUR SEASON IS OVER", "YOUR SCHEDULE IS COMPLETE", "IN THE PLAYOFFS", "SUPER BOWL CHAMPIONS", "PRESEASON OVER", "NEXT: START THE SEASON",
                 "YOUR PRESEASON IS OVER", "OTHER GAMES STILL TO PLAY", "OPPONENT TO BE DECIDED", "NEXT GAME", "NOW", "START THE SEASON")

        def said(some=range(32)):
            out = []
            for i in some:
                m.put(0xE3C0A0, teams[i])
                m.put(m.labels["hub"], 0)
                m.open(self.v.DESK)
                m.message(7)
                words = {e[1].upper() for e in m.log if e[0] == "word"}
                out.append(tuple(line for line in lines if line in words))
            return out

        def play(weeks, but=()):
            for w in weeks:
                for g in range(17):
                    if state(w, g) != 7:
                        m.uc.mem_write(game(w, g), b"\0" if (w, g) in but else b"\3")
        play(range(22))
        for step in range(1, 7):                     # the offseason of any year, also for a coach a new team has just hired
            m.put(0xE576A4, step)
            self.assertEqual(said((0, 9, 31)), [("NOW",)] * 3, step)
        # A new preseason, made by the game from the finished season: no game of last season stays in the table.
        m.call(0x2BF8A0, budget=2_000_000_000)
        weeks = [w for w in range(22) if state(w, 0) != 7]
        self.assertEqual(weeks, [0, 1, 2, 3])
        m.put(0xE576A4, 7)
        m.put(0xE576B0, 4)
        hall = [g for g in range(17) if state(0, g) != 7]
        self.assertEqual(len(hall), 1)               # thirty teams have the first week off
        self.assertEqual(said(), [("NEXT GAME",)] * 32)
        play((0,))
        m.put(0xE576B4, 1)
        self.assertEqual(said(), [("NEXT GAME",)] * 32)
        last = next(g for g in range(17) if state(3, g) != 7)
        play(weeks, but=((3, last),))
        m.put(0xE576B4, 3)
        self.assertEqual(said(), [("NEXT GAME",) if i in clubs(3, last) else ("YOUR PRESEASON IS OVER", "OTHER GAMES STILL TO PLAY") for i in range(32)])
        play(weeks)
        for week in (3, 4):
            m.put(0xE576B4, week)
            self.assertEqual(said(), [("PRESEASON OVER", "NEXT: START THE SEASON", "START THE SEASON")] * 32)
        # Week 1, after a preseason or with Preseason Games off: 0x2BFD60 goes on to it by itself then, a preseason desk is never seen.
        m.uc.mem_write(0xE57C40, b"".join((b"\0" if first_season[k] != 7 else b"\7") + first_season[k + 1:k + 8] for k in range(0, len(first_season), 8)))
        m.put(0xE576A4, 8)
        m.put(0xE576B0, 18)
        m.put(0xE576B4, 0)
        self.assertEqual(said(), [("NEXT GAME",)] * 32)

    def test_no_table_of_ours_loses_one_of_the_games_addresses(self):
        """Set Schedule wrote its headings over the ADDRESS of the game's own list at table + 0x48, which the game gives back when the
        page closes (0x170802): leaving the page would have stopped the game. All its lists, +0x38 to +0x4C, on every table of ours."""
        import view_progress as progress
        p = progress.Progress()
        for page in (0x52071C, progress.PROGRESS, progress.PREPARED):
            with self.subTest(page=hex(page)):
                p.open(page)
                lists = [p.get(p.table + at) for at in range(0x38, 0x50, 4)]
                self.assertTrue(p.get(p.table + 0x48))
                p.log.clear()
                p.look(3)
                self.assertEqual([p.get(p.table + at) for at in range(0x38, 0x50, 4)], lists)
                if page == 0x52071C:
                    heads = [p.text_at(p.get(p.get(p.table + 0x48) + 4 * i)) for i in range(5)]
                    self.assertEqual(heads, ["WEEKLY", "DRILL", "SETS", "WHO", "DETAILS"])
                    self.assertTrue(set(heads) <= {e[1] for e in p.log if e[0] == "word"})

    def test_back_stands_in_the_bar_only_where_the_page_listens_to_b(self):
        """0xF3A53 takes B only with bit 0x10 of the page's word at +0x28; the desk hasn't got it, its way out is QUIT."""
        m, v = self.m, self.v
        for page in (v.DESK, v.OFFICE, v.ESPN, 0x51FEE4, 0x5203C4, 0x52054C, 0x51FCE4, 0x51FADC, v.STANDINGS, v.RANKING, v.STATUS, 0x584BA8):
            with self.subTest(hex(page)):
                m.open(page)
                m.message(7)
                self.assertEqual("BACK" in self.words(), bool(m.get(page + 0x28) & 0x10))
        self.assertFalse(m.get(v.DESK + 0x28) & 0x10)

    def test_b_leaves_the_draft_room_from_every_view(self):
        """The room's pages lack that bit, but the room itself reads B in its own step (0x325000) and closes: BACK is right there."""
        m = self.v.Hubs()
        seen, key = [], [0]
        for va, answer, pop in ((0x6E2D0, lambda: m.get(m.reg("ECX") + 0x10C), 0), (0x709B0, lambda: int(m.reg("ECX") == 0), 0),
                                (0x70A10, lambda: key[0], 0), (0x6E4E0, lambda: seen.append(m.get(m.reg("ESP") + 4)), 4),
                                (0x6E400, lambda: seen.append("closed"), 0)):
            m.trap(va, answer, pop)
        menu, live = m.alloc(0x200), m.alloc(0xB00)
        m.put(menu + 0x10C, live)
        m.uc.mem_write(0x324F00, bytes([0xB8]) + struct.pack("<I", menu) + bytes([0xE9]) + struct.pack("<i", 0x325000 - 0x324F0A))
        for view in range(5):
            m.put(0xC90A50, view)
            for key[0], result in ((0, []), (0x200, [10, "closed"])):
                seen.clear()
                m.call(0x324F00)
                self.assertEqual(seen, result)

    def test_the_schedule_row_says_so_when_only_the_playoffs_are_left(self):
        m = self.m
        phase, done, code = m.get(0xE576A4), bytes.fromhex("b801000000c3"), bytes(m.uc.mem_read(0xC6E00, 6))
        try:
            m.put(0xE576A4, 8)
            for body, line in ((code, False), (done, True)):
                m.uc.mem_write(0xC6E00, body)
                m.uc.ctl_remove_cache(0xC6E00, 0xC6E06)
                m.open(self.v.DESK)
                m.message(7)
                self.assertEqual("START THE PLAYOFFS" in self.words(), line)
        finally:
            m.uc.mem_write(0xC6E00, code)
            m.uc.ctl_remove_cache(0xC6E00, 0xC6E06)
            m.put(0xE576A4, phase)

    def test_the_schedule_row_after_the_super_bowl_and_after_the_preseason(self):
        """Seen on 12/26: SUPER BOWL, PLAY OR SIMULATE THE GAME, while the Lions had already won it."""
        m, done, code = self.m, bytes.fromhex("b801000000c3"), bytes(self.m.uc.mem_read(0xC6E00, 6))
        season = m.uc.mem_read(0x5151C4, 1)[0] or 17
        final = 0xE57C40 + (season + 3) * 17 * 8
        phase, week, state = m.get(0xE576A4), m.get(0xE576B4), bytes(m.uc.mem_read(final, 1))
        try:
            m.uc.mem_write(0xC6E00, done)
            m.uc.ctl_remove_cache(0xC6E00, 0xC6E06)
            for stage, sb, line in ((9, 0, None), (9, 3, "START THE OFFSEASON"), (7, 0, "START THE SEASON")):
                with self.subTest(stage=stage, sb=sb):
                    m.put(0xE576A4, stage)
                    m.put(0xE576B4, season + 3 if stage == 9 else 0)
                    m.uc.mem_write(final, bytes([sb]))
                    m.open(self.v.DESK)
                    m.message(7)
                    self.assertEqual([w for w in self.words() if w.startswith("START THE")], [line] if line else [])
        finally:
            m.uc.mem_write(0xC6E00, code)
            m.uc.ctl_remove_cache(0xC6E00, 0xC6E06)
            m.put(0xE576B4, week)
            m.uc.mem_write(final, state)
            m.put(0xE576A4, phase)

    def test_the_player_to_watch_has_his_own_yards_and_touchdowns(self):
        """Weekly Preparation had them swapped, and the game's field 0xD4 leaves out receiving touchdowns. Every man gets the same season
        written into his history here (number of the statistic in bits 16 to 22, his year in the league above it), so the sums are known."""
        import view_hubs as v
        m = self.m
        men = [p for t in range(32) for p in m.roster(m.team(t))]
        kept = {p: m.get(p + 0x2C) for p in men}
        units = {"pass_o": 0x2B1810, "pass_d": 0x2B1820, "run_o": 0x2B1830, "run_d": 0x2B1840}
        full = {10: 6, 8: 1000, 2: 200, 13: 30, 9: 4, 3: 1, 14: 2, 23: 1, 39: 1, 42: 1, 18: 44, 19: 5, 20: 3}
        ones = {10: 1, 8: 0, 2: 0, 13: 1, 9: 0, 3: 0, 14: 1, 18: 1, 19: 2, 20: 1}
        seen = set()
        try:
            for season, want in ((full, {("1230", "YARDS"), ("10", "TOUCHDOWNS"), ("44", "TACKLES"), ("2.5", "SACKS"), ("3", "INTERCEPTIONS")}),
                                 (ones, {("1", "YARD"), ("1", "TOUCHDOWN"), ("1", "TACKLE"), ("1", "SACK"), ("1", "INTERCEPTION")})):
                books = {}                                            # one for every year in the league, not one for every man
                for p in men:
                    year = m.get(p + 0x24) >> 8 & 31
                    if year not in books:
                        books[year] = m.alloc(4 * len(season))
                        for k, (what, value) in enumerate(season.items()):
                            m.put(books[year] + 4 * k, value | what << 16 | year << 23 | (k == len(season) - 1) << 31)
                    m.put(p + 0x2C, books[year])
                several = {(n, w if w.endswith("S") else w + "S") for n, w in want}      # PLAYMAKERS is a table, its headings don't change
                for name in (*units, "primetime"):
                    right = several if name == "primetime" else want
                    names = {w for _, w in right}
                    if name in units:
                        m.call(units[name], ecx=m.menu, budget=60_000_000)
                    m.open(v.WEEK[name])
                    m.put(m.labels["duels"], 0)                       # as after opening: what the page kept is asked anew
                    m.message(7)
                    words = self.words()
                    # The four pages write the number first, PLAYMAKERS the word first.
                    pairs = {(words[i + (1 if name == "primetime" else -1)], w) for i, w in enumerate(words) if w in names}
                    # The unit's own line counts the whole team: half sacks included, interceptions thrown and not caught.
                    if name in ("pass_o", "pass_d", "run_d"):
                        squad = next(len(m.roster(t)) for t in map(m.team, range(32)) if words[1].startswith(m.text_at(m.get(t + 0x104)).upper() + " "))
                        for value, word in {"pass_o": [(season[10], "INT")], "pass_d": [(season[19] / 2, "SACKS")],
                                            "run_d": [(season[19] / 2, "SACKS"), (season[18], "TACKLES")]}[name]:
                            total = (f"{squad * value:.1f}".removesuffix(".0"), word)
                            self.assertIn(total, list(zip(words, words[1:])), name)
                            pairs.discard(total)
                    self.assertLessEqual(pairs, right, name)
                    seen |= pairs
        finally:
            for p, at in kept.items():
                m.put(p + 0x2C, at)
        for number, word in (("1230", "YARDS"), ("10", "TOUCHDOWNS"), ("44", "TACKLES"), ("1", "TOUCHDOWN")):
            self.assertIn((number, word), seen)

    def test_the_cap_room_after_an_offer_is_what_the_club_has_after_signing(self):
        """The game signs our own men for real: the room the page promised beside the room there is then, dead money of the old deal included."""
        import contract_cases as cases
        m = self.m
        tried = over = moved = 0
        cap, phase = m.get(0xE3C278), m.get(0xE576A4)
        self.addCleanup(m.put, 0xE576A4, phase)
        self.addCleanup(m.put, 0xE3C278, cap)
        m.trap(0x14E520, lambda: 0)

        def room():
            return m.call(0x13ECA0, ecx=m.club, edx=1, args=(0,)) - m.call(0x347CA0, ecx=0, edx=m.club, args=(0, 0))

        def signed(v):
            return v - (1 << 32) if v >> 31 else v
        to = m.alloc(64)

        def money(v):
            m.call(0x31E580, ecx=abs(v), edx=to)
            return m.text_at(to).upper() if v else "0"
        men = sorted(m.roster(m.club), key=lambda p: -m.uc.mem_read(p + 0x3B, 1)[0])
        for i, man in enumerate(men[:8]):
            word = m.get(man + 0x24)
            years, left, bonus = 5 - i % 3, 3 - i % 3, (0, 3, 6)[i % 3]          # the old deal: with and without a bonus still owed
            m.put(man + 0x24, word & ~0xFF0000F & ~0xF00000 | years << 24 | bonus << 20 | left)
            m.call(0xC3F00, ecx=m.club, budget=20_000_000)
            rec = cases.open_offer(m, man, 1, 0)
            if not rec:
                continue
            m.put(0xE3C278, cap)
            if i % 2:                                        # not a dollar left before he signs
                m.put(0xE3C278, cap - signed(room() & 0xFFFFFFFF))
            with self.subTest(man=i, years=years, left=left, bonus=bonus):
                m.put(0xE576A4, 6)
                m.open(cases.SIGN)
                m.message(7)
                early = self.words()
                m.put(0xE576A4, 8)
                m.open(cases.SIGN)
                m.message(7)
                words = self.words()
                at = words.index("CAP ROOM AFTER THIS")
                before = signed(room() & 0xFFFFFFFF)
                ok = m.call(0x323D80, ecx=rec, edx=m.alloc(4), args=(1,), budget=40_000_000)
                self.assertEqual("NOT ENOUGH CAP ROOM FOR THIS OFFER" in words, not ok)
                if not ok:
                    continue
                now = signed(room() & 0xFFFFFFFF)
                moved += now != before                      # the same flat pay again, no bonus: nothing to move
                self.assertEqual(words[at + 1], ("-$" if now < 0 else "$") + money(now).lstrip("$"))
                self.assertEqual("YOUR TEAM WILL BE OVER THE CAP" in words, now < 0)
                self.assertEqual("OVER THE CAP: MAKE ROOM BEFORE THE SEASON" in early, now < 0)
                over += now < 0
                tried += 1
        self.assertGreater(tried, 4)
        self.assertGreater(moved, tried - 2)
        self.assertTrue(0 < over < tried, (over, tried))

    def test_cap_management_from_an_offer_shows_all_six_years_as_they_are_after_signing(self):
        """FINANCIALS on the contract page (right stick click, 0x347990) opens Cap Management: payroll, cap and room of every year
        before the signing, ROOM AFTER beside the room there is once the game has signed him."""
        import contract_cases as cases
        m = self.m
        page, phase, cap = 0x584BA8, m.get(0xE576A4), m.get(0xE3C278)
        self.addCleanup(m.put, 0xE576A4, phase)
        self.addCleanup(m.put, 0xE3C278, cap)
        m.trap(0x14E520, lambda: 0)
        m.put(0xE576A4, 6)
        to = m.alloc(64)

        def signed(v):
            return v - (1 << 32) if v >> 31 else v

        def money(v):
            m.call(0x31E580, ecx=abs(v), edx=to)
            return ("-$" if v < 0 else "$") + (m.text_at(to).upper() if v else "0")

        def truth():
            return [(signed(m.call(0x347CA0, ecx=y, edx=m.club, args=(0, 0))), signed(m.call(0x13ECA0, ecx=m.club, edx=1, args=(y,)))) for y in range(6)]

        def rows(offer):
            m.open(page, 0)
            if offer:
                for at, v in ((0x100, 1), (0, cases.SIGN), (8, page), (12, 0)):
                    m.put(m.menu + at, v)
            m.message(1)
            m.message(7)
            words = self.words()
            at = words.index("ROOM AFTER" if offer else "ROOM") + 1
            return [words[at + 4 * k:at + 4 * k + 4] for k in range(6)]
        men = sorted(m.roster(m.club), key=lambda p: -m.uc.mem_read(p + 0x3B, 1)[0])
        over = 0
        for i, man in enumerate(men[:4]):
            m.put(man + 0x24, m.get(man + 0x24) & ~0xFF0000F & ~0xF00000 | (5 - i % 3) << 24 | (0, 3, 6)[i % 3] << 20 | 3 - i % 3)
            m.call(0xC3F00, ecx=m.club, budget=20_000_000)
            rec = cases.open_offer(m, man, 1, 0)
            self.assertTrue(rec)
            pay, limit = truth()[0]
            m.put(0xE3C278, m.get(0xE3C278) - (limit - pay) if i == 3 else cap)      # the last one signs without a dollar left
            before, promised = truth(), rows(True)
            if not m.call(0x323D80, ecx=rec, edx=m.alloc(4), args=(1,), budget=40_000_000):
                self.assertEqual(i, 3)
                continue
            after = truth()
            with self.subTest(man=i):
                self.assertNotEqual(before, after)
                self.assertEqual([r[1:3] for r in promised], [[money(a), money(b)] for a, b in before])
                self.assertEqual([r[3] for r in promised], [money(b - a) for a, b in after])
                self.assertEqual([r[1:] for r in rows(False)], [[money(a), money(b), money(b - a)] for a, b in after])
            over += after[0][1] < after[0][0]
        self.assertEqual(over, 1)


if __name__ == "__main__":
    unittest.main()
