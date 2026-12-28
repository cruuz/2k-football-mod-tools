"""b81 ir-screen: the Injured Reserve screen of MyNFL (nfl2k5_injured_reserve_screen).

Static: status, install, refusal without modern injured reserve, the cloned Front Office menu, the texts, the 64 MB edition,
the build wiring, MyCareer's check of the franchise start. Unicorn (the game's own code: retail, modern injured reserve, this
owner, the retail roster, the franchise start 0x13EE10): the preseason weeks at the franchise start, both of the user's moves
compared with the Injuries screen's button byte for byte, and every line the screen draws."""
from __future__ import annotations

import struct
import subprocess
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_injured_reserve as ir
from mod_editor.core import nfl2k5_injured_reserve_screen as screen
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_nfl2k5_injured_reserve as rules   # the module: its classes must not be collected here twice
from tests.mod_editor.test_nfl2k5_injured_reserve import HAVE_UC
from tests.nfl2k5_supersim_draft_fixture import retail_bytes

ROOT = Path(__file__).resolve().parents[2]
A, X, BLACK, WHITE, LEFT, RIGHT, UP, DOWN = 0x100, 0x400, 0x1000, 0x2000, 0x4000, 0x8000, 0x1000000, 0x2000000
HAMSTRING = 18 | 20 << 5


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.rules = ir.apply(cls.retail, "modern")[0]
        cls.payload, cls.receipt = screen.apply(cls.rules)

    def test_install_status_and_idempotence(self):
        self.assertEqual([screen.status(p) for p in (self.retail, self.rules, self.payload)], ["retail", "retail", "applied"])
        self.assertEqual(ir.status(self.payload), "applied")
        again, receipt = screen.apply(self.payload)
        self.assertEqual((again, receipt["status"]), (self.payload, "already_applied"))
        self.assertEqual(self.receipt["code_va"], "0x1542000")

    def test_it_needs_modern_injured_reserve(self):
        for payload in (self.retail, ir.apply(self.retail, "guard")[0]):
            with self.assertRaises(screen.InjuredReserveScreenError):
                screen.apply(payload)

    def test_a_damaged_install_reads_foreign(self):
        for va in (space.IR_SCREEN_VA + 0x40, screen.START_VA + 1, screen.DESK_VA + 1, screen.TRADE_VA + 1, screen.TRADE_LIMIT_VA + 1, screen.CARD_VA + 1, screen.SKILL_VA + 1, screen.OVERALL_VA + 1, screen.NAME_VA + 16, screen.SEEN_VA + 1, screen.FRONT_OFFICE_ROWS_FIELD, screen.FOOTER_VAS[0]):
            data = bytearray(self.payload)
            data[XbeImage(self.payload).offset(va, 1)] ^= 1
            self.assertEqual(screen.status(bytes(data)), "foreign", hex(va))

    def test_the_menu_keeps_every_row_and_adds_ours_below_contracts(self):
        before, after = XbeImage(self.retail), XbeImage(self.payload)
        old = before.read(screen.FRONT_OFFICE_ROWS, 0x34 * 9)
        at = struct.unpack("<I", after.read(screen.FRONT_OFFICE_ROWS_FIELD, 4))[0]
        new = after.read(at, 0x34 * 11)
        self.assertTrue(space.PRACTICE_SQUAD_PAGE_VA <= at < space.PRACTICE_SQUAD_PAGE_VA + 0x1000)
        self.assertEqual(new[:0x68] + new[0xD0:0x208], old[:0x1A0])
        self.assertEqual(struct.unpack_from("<I", new, 0x208)[0], 3)
        for row, name in ((0x68, "Injured Reserve\0"), (0x9C, "Practice Squad\0")):
            kind, title, descriptor = struct.unpack_from("<3I", new, row)
            self.assertEqual(kind, 0)
            self.assertEqual(after.read(title, 2 * len(name)).decode("utf-16-le"), name)
            fields = struct.unpack("<11I", after.read(descriptor, 44))
            self.assertEqual((fields[0], fields[2], fields[6]), (title, screen.HANDLER, screen.LAYOUT))

    def test_the_injuries_button_text_is_true_for_both_cases(self):
        image = XbeImage(self.payload)
        self.assertEqual(len(screen.FOOTER_NEW), len(screen.FOOTER_OLD))
        for va in screen.FOOTER_VAS:
            self.assertEqual(image.read(va, 56).decode("utf-16-le"), "for Injured Reserve options\0")

    def test_the_64_mb_edition_has_no_screen(self):
        for preset in ("softdrink_advanced", "softdrink_experimental"):
            plan = {"preset": preset, "overrides": {"modern_injured_reserve": True}}
            self.assertIn("injured_reserve_screen", budget.owners(budget.options(plan), 128))
            self.assertNotIn("injured_reserve_screen", budget.owners(budget.options(plan), 64))
        same, receipt = mod_build._injured_reserve_screen_with_ir(self.rules)      # no 128 MB marker: not installed
        self.assertIsNone(receipt)
        self.assertIs(same, self.rules)

    def test_build_wiring(self):
        self.assertIn("injured_reserve_screen", build_steps.STEP_LABELS if hasattr(build_steps, "STEP_LABELS")
                      else Path(build_steps.__file__).read_text(encoding="utf-8"))
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count("_apply_injured_reserve_screen_in_place(target, receipt, progress)"), 3)
        for request in screen.REQUESTS:
            self.assertIn(request, space.dormant_union())

    @needs_elf32
    def test_runtime_template_is_reproducible(self):
        out = subprocess.run(["python3", str(ROOT / "tools/nfl2k5_injured_reserve_screen_build.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_the_store_layout_is_the_rules_owners(self):
        def layout(path):
            text = (ROOT / path).read_text(encoding="utf-8")
            return text[text.index("struct entry {"):text.index("struct club c[CLUBS];")]
        self.assertEqual(layout("tools/injured_reserve/runtime.c"), layout("tools/nfl2k5_injured_reserve_screen/runtime.h"))


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class GameTests(rules.GameTests):
    """The game's own code with the screen installed. The rules owner's tests run again here too, on this executable."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payload = screen.apply(cls.payload)[0]
        at = {name: space.IR_SCREEN_VA + off for name, off in screen.runtime.LABELS.items()}
        cls.desk = at["irs_desk"]
        cls.enter, cls.input, cls.draw = at["irs_enter"], at["irs_input"], at["irs_draw"]

    # ------------------------------------------------------------ helpers
    def mine(self, c=4, *, week=0):
        m = self.boot(human=c)
        m.put(0xE3C0A0, self.club(m, c))
        m.put(0xE576A4, 8)
        m.put(0xE576B4, week)
        m.pad, m.asked, m.cards, m.lines, m.answer = 0, [], [], [], 1

        def text(at):
            return bytes(m.uc.mem_read(at, 600)).decode("utf-16-le", "replace").split("\0")[0]

        def ask():
            m.asked.append(text(m.reg("EDX")))
            m.ret(m.answer)

        def card():
            m.cards.append((m.get(0xC90248), m.get(0xC902A4), m.get(m.reg("ESP") + 4)))
            m.ret(pop=4)

        def place():
            m.at = (m.f32(m.reg("ESP") + 4), m.f32(m.reg("ESP") + 8))
            m.ret(pop=12)

        def draw():
            m.lines.append((round(m.at[1]), round(m.at[0]), text(m.reg("EDX"))))
            m.ret()

        for address, action, reason in (
                (0x14E540, ask, "yes/no dialog: its text is recorded, the test answers"),
                (0x320B90, card, "player card: its player and the way back are recorded"),
                (0x709B0, lambda: m.ret(1 if m.reg("ECX") == 0 else 0), "one pad"),
                (0x70A10, lambda: m.ret(m.pad), "the pad's fresh buttons"),
                (0x70A30, lambda: m.ret(m.pad), "the pad's repeating buttons"),
                (0x70A50, lambda: m.ret(pop=4), "button consumed"),
                (0x14D390, lambda: m.ret(), "menu sound"),
                (0xF3250, lambda: m.ret(m.picked), "the Injuries screen's selected player"),
                (0xF31B0, lambda: m.ret(0), "screen refresh only"), (0x174C70, lambda: m.ret(), "screen refresh only"),
                (0x46920, lambda: m.ret(), "text context"), (0x469B0, lambda: m.ret(), "text context"),
                (0x46A00, lambda: m.ret(), "text context"), (0x46B50, lambda: m.ret(), "text context"),
                (0x46B60, lambda: m.ret(), "text context"), (0x46A70, place, "text position"),
                (0x46C50, lambda: m.ret(9 * len(text(m.reg("EDX")))), "9 pixels a character"),
                (0xF1C70, draw, "text: recorded"), (0xEF850, lambda: m.ret(1), "font handle"),
                (0x6BBE0, lambda: m.ret(pop=20), "bar"), (0x6BC30, lambda: m.ret(pop=32), "club bar")):
            m.leaf(address, action, reason=reason)
        m.put(0x300010C + 0x200, 0)
        m.call(self.enter, ecx=0x3000200)
        return m

    def press(self, m, *buttons):
        for m.pad in buttons:
            m.call(self.input, ecx=0x3000200, budget=200_000_000)
        m.pad = 0

    def show(self, m):
        m.lines = []
        m.call(self.draw, ecx=0x3000200, budget=20_000_000)
        rows = {}
        for y, x, text in m.lines:
            rows.setdefault(y, []).append((x, text))
        return [[text for _x, text in sorted(rows[y])] for y in sorted(rows)]

    @staticmethod
    def weeks(m, p):
        return (m.get(p + 0x20) >> 22) & 0xFF if m.get(p + 0x20) >> 31 else 0

    @staticmethod
    def career_type(m, limit):
        for t in range(23):
            table, n = m.get(0x4FDC08 + 0x80 * t), m.uc.mem_read(0x4FDC08 + 0x80 * t + 12, 1)[0]
            for k in range(n):
                word = m.get(table + 16 * k)
                if word & 0x20000 and word >> 26 == limit:
                    return t | ((word >> 5) & 31) << 5
        raise AssertionError(limit)

    # ------------------------------------------------------------ the franchise start
    def start(self, preseason, weeks, kind=HAMSTRING):
        """A franchise start with one hurt man in club 3; his weeks after it."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        put = Machine.put

        def hurt(m, p, value):
            rules.GameTests.hurt(m, p, value)
            m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | (kind if isinstance(kind, int) else self.career_type(m, kind[0])))
        self.hurt = hurt
        Machine.put = lambda m, address, value: put(m, address, int(preseason) if address == 0xE60120 else value)
        try:
            m = self.boot(human=None, injure=((3, 1, weeks),))
        finally:
            Machine.put = put
            del self.hurt
        return m

    def test_the_preseason_weeks_are_added_once_and_only_with_a_preseason(self):
        for preseason, weeks, kind, expected in ((True, 7, HAMSTRING, 11), (False, 7, HAMSTRING, 7),
                                                 (True, 18, HAMSTRING, 22), (False, 18, HAMSTRING, 18),
                                                 (True, 14, (16,), 16), (True, 16, (16,), 16), (True, 18, (26,), 22)):
            with self.subTest(preseason=preseason, weeks=weeks, kind=kind):
                m = self.start(preseason, weeks, kind)
                preseason_weeks = m.uc.mem_read(0x5151B4, 1)[0]                 # 5 in the retail game, 4 in our builds
                n, _returns, entries = self.store(m, 3)
                self.assertEqual((n, m.get(0xE576A4)), (1, 7 if preseason else 8))
                p = entries[0][0]
                if preseason and kind == HAMSTRING:
                    expected += preseason_weeks - 4
                elif kind == (26,):
                    expected = min(26, weeks + preseason_weeks)
                self.assertEqual(self.weeks(m, p), expected)
                self.assertEqual(m.call(0x13E3A0, ecx=p), 0)                    # never career-ending by the addition
                buf, _ = self.office(m)                                         # a save and a load add nothing
                m.call(0x2D0CE0, ecx=buf, budget=400_000_000)
                self.assertEqual(self.weeks(m, p), expected)
                m.call(0x246F90, budget=400_000_000)                            # nor does the season rollover
                self.assertEqual(self.weeks(m, p), expected)

    def test_a_repeated_start_never_adds_the_weeks_twice(self):
        # MyCareer calls 0x13EE10 itself and may call it again after a refused sign-up (tools/mycareer_mode/runtime.c)
        m = self.start(True, 7)
        p, added = self.store(m, 3)[2][0][0], self.weeks(m, self.store(m, 3)[2][0][0])
        m.put(0xE60120, 1)
        m.call(0x13EE10, budget=2_000_000_000)
        self.assertEqual(self.weeks(m, p), added)

    def test_a_short_injury_is_not_lengthened(self):
        m = self.start(True, 3)
        self.assertEqual(self.store(m, 3)[0], 0)
        self.assertEqual(max(self.weeks(m, p) for p in self.roster(m, 3)), 3)

    # ------------------------------------------------------------ the user's moves, as the Injuries screen makes them
    def test_both_moves_leave_the_same_league_as_the_injuries_button(self):
        def league(m):
            return (bytes(m.uc.mem_read(m.ARENA, 0x200000)), bytes(m.uc.mem_read(0xE3C000, 0x20000)),
                    bytes(m.uc.mem_read(self.store_va, ir.STORE_SIZE)))
        found = []
        for ours in (False, True):
            m = self.mine()
            c, p = 4, self.roster(m, 4)[7]
            m.picked = p
            self.hurt(m, p, 6)

            def act():
                if ours:
                    m.put(screen.allocations(self.payload)["data"]["va"], act.page)
                    self.press(m, A)
                else:
                    m.call(0x247070, ecx=0x3000200, budget=200_000_000)
            act.page = 1
            act()
            self.assertEqual(self.store(m, c)[0], 1)
            placed = league(m)
            self.heal(m, p)
            self.play(m, c, 4)
            act.page = 0
            act()
            self.assertEqual(self.store(m, c)[:2], (0, 1))
            self.assertIn(p, self.roster(m, c))
            found.append((placed, league(m)))
        self.assertEqual(found[0][0], found[1][0])
        self.assertEqual(found[0][1], found[1][1])

    def test_a_no_changes_nothing_and_the_question_names_the_returns_left(self):
        m = self.mine()
        p = self.roster(m, 4)[3]
        self.hurt(m, p, 6)
        m.answer = 0
        self.press(m, BLACK, A)
        self.assertIn("at least 4 games", m.asked[-1])
        self.assertEqual(self.store(m, 4)[0], 0)
        m.answer = 1
        self.press(m, A)
        self.heal(m, p)
        self.play(m, 4, 4)
        m.uc.mem_write(self.store_va + 64 + 164 * 4 + 1, b"\3")
        m.answer = 0
        self.press(m, BLACK, A)
        self.assertTrue(m.asked[-1].endswith("Uses 1 of 5 returns left this season."), m.asked[-1])
        self.assertEqual(self.store(m, 4)[:2], (1, 3))

    def test_every_refusal_says_why(self):
        m = self.mine()
        p = self.roster(m, 4)[3]
        self.hurt(m, p, 6)
        self.press(m, BLACK, A, BLACK, A)
        self.assertEqual(m.told[-1], "He cannot return yet. He is still injured for 6 more weeks.")
        self.play(m, 4, 3)
        self.heal(m, p)
        self.press(m, A)
        self.assertTrue(m.told[-1].endswith("1 more game to go."))
        self.play(m, 4, 1)
        returns = self.store_va + 64 + 164 * 4 + 1
        m.uc.mem_write(returns, b"\x08")
        self.press(m, A)
        self.assertIn("no returns from injured reserve left", m.told[-1])
        m.uc.mem_write(returns, b"\0")
        agents = m.get(m.root + 0x3C)
        for i in range(53 - len(self.roster(m, 4))):
            m.call(0xC3EE0, ecx=self.club(m, 4), edx=m.get(agents + 4 * i))
        self.press(m, A)
        self.assertIn("roster is full", m.told[-1])
        self.assertEqual(self.store(m, 4)[:2], (1, 0))

    def test_a_league_without_a_free_slot_says_so_before_the_question(self):
        m = self.mine()
        p = self.roster(m, 4)[3]
        self.hurt(m, p, 6)
        for c, n in [(4, 5)] + [(c, 20) for c in range(10, 16)] + [(16, 17)]:          # 6 x 15 + 12 = all 102 shared slots
            m.uc.mem_write(self.store_va + 64 + 164 * c, bytes([n]))
        for c in range(10, 17):                                                        # and none of these clubs has a roster spot
            m.uc.mem_write(self.club(m, c) + 0x11C, bytes([53]))
        self.press(m, BLACK, A)
        self.assertEqual((m.told, m.asked), (["The league has no free injured reserve slot this week."], []))
        self.assertIn(p, self.roster(m, 4))

    def test_another_club_can_be_seen_but_not_managed(self):
        m = self.mine()
        p = self.roster(m, 5)[0]
        self.hurt(m, p, 9)
        m.call(0x246FF0, ecx=p, edx=self.club(m, 5))
        self.press(m, RIGHT, A)
        self.assertEqual((m.told, m.asked, self.store(m, 5)[0]), ([], [], 1))
        self.press(m, X)
        self.assertEqual(m.cards, [(p, 0x3000200, 0x3000200)])
        self.assertEqual(m.get(0xA84494), self.club(m, 5))                      # the card in his club's colours
        mark = screen.allocations(self.payload)["data"]["va"] + 16
        self.assertEqual(m.get(mark), 1)
        self.press(m, 0)                                                        # back from the card, seen in the game: only buttons,
        self.assertEqual(m.get(mark), 0)                                        # no second enter; the same place, the card is over
        self.assertEqual(self.show(m)[-1], ["X: CARD   BLACK/WHITE: LIST   L/R: TEAM   B: BACK"])
        self.press(m, X)
        m.call(self.enter, ecx=0x3000200)                                       # opened again from the menu: the user's club
        self.assertEqual(m.get(mark), 0)
        self.assertEqual(self.show(m)[-1], ["BLACK/WHITE: LIST   L/R: TEAM   B: BACK"])
        self.press(m, *[RIGHT] * 32, *[LEFT] * 33)
        self.assertEqual(m.get(screen.allocations(self.payload)["data"]["va"] + 4), 3)

    # ------------------------------------------------------------ the message at the Coach's Desk
    def test_the_desk_names_a_player_who_can_return_once(self):
        m = self.mine()
        c, club, men = 4, self.club(m, 4), self.roster(m, 4)[:4]
        m.natives = []
        m.leaf(0x24BF80, lambda: (m.natives.append(m.reg("ECX")), m.ret()), reason="the desk's own last step: recorded")

        def desk():
            m.told.clear()
            m.call(self.desk, ecx=0x3000200, budget=20_000_000)
            return list(m.told)
        for p in men:
            self.hurt(m, p, 9)
            m.call(0x246FF0, ecx=p, edx=club)
        other = self.roster(m, 5)[0]                                            # another club's player is never named
        self.hurt(m, other, 9)
        m.call(0x246FF0, ecx=other, edx=self.club(m, 5))
        self.heal(m, other)
        self.assertEqual(desk(), [])
        self.play(m, 5, 4)
        self.play(m, c, 4 - sum(1 for i in range(374) if (cell := bytes(m.uc.mem_read(0xE57C40 + 8 * i, 3)))[0] == 3
                                and c in cell[1:]))
        self.assertEqual(desk(), [])                                            # 4 games missed, still hurt
        self.heal(m, men[1])
        told = desk()
        self.assertEqual(len(told), 1)
        self.assertRegex(told[0], r"^\S.* can return from injured reserve now\. Go to Front Office, then Injured Reserve\.$")
        self.assertEqual(desk(), [])                                            # once
        m.put(0xE576B4, 5)
        self.assertEqual(desk(), [])                                            # not again a week later
        self.heal(m, men[0])
        self.heal(m, men[2])
        self.assertTrue(desk()[0].startswith("2 players can return "))          # only the new ones are counted
        m.put(0xE576B4, 4)                                                      # an earlier save was loaded
        self.assertTrue(desk()[0].startswith("3 players can return "))
        m.uc.mem_write(self.store_va + 64 + 164 * c + 1, b"\x08")               # no returns left: nobody can return
        m.put(0xE576B4, 6)
        self.assertEqual(desk(), [])
        m.uc.mem_write(self.store_va + 64 + 164 * c + 1, b"\0")
        m.put(0xE576A4, 7)                                                      # preseason
        self.assertEqual(desk(), [])
        self.assertEqual(set(m.natives), {0x3000200})                           # the desk's own step always runs

    def test_the_desk_names_the_nineteenth_and_the_twentieth_too(self):
        m = self.mine()
        c, club, men = 4, self.club(m, 4), self.roster(m, 4)[:20]
        m.leaf(0x24BF80, lambda: m.ret(), reason="the desk's own last step")
        for i, p in enumerate(men):
            self.hurt(m, p, i + 1)
            self.assertEqual(m.call(0x246FF0, ecx=p, edx=club), 1, i)
        self.play(m, c, 4)

        def desk():
            m.told.clear()
            m.call(self.desk, ecx=0x3000200, budget=20_000_000)
            return list(m.told)
        self.assertEqual(desk(), [])
        asked = m.get(screen.allocations(self.payload)["data"]["va"] + 60)      # the word behind the names: a trade question
        for p in men[18:]:
            self.heal(m, p)
            told = desk()
            self.assertEqual(len(told), 1)
            self.assertIn(" can return from injured reserve now.", told[0])
            self.assertEqual(desk(), [])                                        # once
        self.heal(m, men[0])
        self.assertEqual(len(desk()), 1)                                        # one in front of them: still only the new one
        self.assertEqual(desk(), [])
        for p in men:
            self.heal(m, p)
        self.assertTrue(desk()[0].startswith("16 players can return "))         # 18 at once are remembered, two of them were named
        self.assertEqual(m.get(screen.allocations(self.payload)["data"]["va"] + 60), asked)

    # ------------------------------------------------------------ what it draws
    def test_a_full_list_scrolls_and_shows_every_man(self):
        m = self.mine()
        club = self.club(m, 4)
        men = self.roster(m, 4)[:20]
        for i, p in enumerate(men):
            self.hurt(m, p, i + 1)
            self.assertEqual(m.call(0x246FF0, ecx=p, edx=club), 1)
        seen = set()
        for i in range(20):
            rows = self.show(m)
            self.assertEqual(len(rows), 12)                      # summary, headings, 7 men, his line, tabs, buttons
            seen.update(row[4] for row in rows[2:9])
            self.assertIn("RETURNS USED 0 OF 8", rows[0])
            self.press(m, DOWN)
        self.assertEqual(seen, {str(i) for i in range(1, 21)})
        self.assertEqual(rows[0][0], "14-20 OF 20 PLAYERS")
        self.assertIn("INJURED RESERVE (20)", rows[10])
        self.press(m, *[UP] * 30)
        self.assertEqual(self.show(m)[0][0], "1-7 OF 20 PLAYERS")

    def test_weeks_games_and_the_week_he_is_back(self):
        m = self.mine(week=0)
        c, club, men = 4, self.club(m, 4), self.roster(m, 4)[:4]
        for p, weeks in zip(men, (2, 7, 17, 18)):
            self.hurt(m, p, weeks)
            m.call(0x246FF0, ecx=p, edx=club)
        m.uc.mem_write(0x5151C4, b"\x12")                                       # the 2026 season: 18 weeks
        games = [row for row in range(22) if any(
            c in (cell[1], cell[2]) for cell in (bytes(m.uc.mem_read(0xE57C40 + 8 * (17 * row + i), 3)) for i in range(17))
            if cell[1] != cell[2])]
        rows = self.show(m)
        self.assertEqual([row[4:] for row in rows[2:6]],
                         [["2", "0/4", f"WK {games[3] + 2}"], ["7", "0/4", "WK 8"], ["17", "0/4", "WK 18"], ["18", "0/4", "OUT"]])
        self.assertIn(": MUST MISS 4 MORE GAMES. INJURED 2 MORE WEEKS.", rows[-3][0])   # the 4 games decide
        self.press(m, DOWN)
        self.assertTrue(self.show(m)[-3][0].endswith(": INJURED 7 MORE WEEKS."))         # the injury decides: nothing else
        self.press(m, UP)
        self.heal(m, men[0])
        self.play(m, c, 4)
        m.put(0xE576B4, games[3] + 1)
        rows = self.show(m)
        self.assertEqual(rows[2][3:], ["HEALTHY", "-", "4/4", "NOW"])
        self.assertTrue(rows[-3][0].endswith("CAN RETURN NOW."))
        self.assertTrue(rows[-1][0].startswith("A: BRING BACK "))
        self.assertTrue(rows[2][2].isdigit())                                   # the overall is a number
        self.press(m, DOWN)
        self.assertTrue(self.show(m)[-1][0].startswith("A: WHY NOT YET "))
        # the preseason: Week 1 is 4 weeks away, and he must still miss 4 games of the season
        m.uc.mem_write(0x5151B4, b"\x04")
        m.put(0xE576A4, 7)
        m.put(0xE576B4, 0)
        self.assertEqual([row[-1] for row in self.show(m)[2:6]], ["WK 5", "WK 5", "WK 14", "WK 15"])

    def test_the_overall_is_the_games_own_for_every_player_of_every_club(self):
        """The number other screens show (0xE6660) for the same man when he is healthy, never the injury's penalty."""
        m = self.mine()
        state, seen, lowered = screen.allocations(self.payload)["data"]["va"], 0, 0
        for c in range(32):
            men = self.roster(m, c)
            for p in men:
                if self.weeks(m, p):
                    self.heal(m, p)
            native = [m.call(0xE6660, ecx=p) for p in men]
            for p in men:
                self.hurt(m, p, 7)
                m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | HAMSTRING)
            lowered += sum(m.call(0xE6660, ecx=p) != n for p, n in zip(men, native))
            m.put(state, 1)
            m.put(state + 4, c)
            drawn = []
            for top in range(0, len(men), 7):
                m.put(state + 8, min(top + 6, len(men) - 1))
                m.put(state + 12, top)
                drawn += [int(row[2]) for row in self.show(m)[2:-3]][-min(7, len(men) - top):]
            self.assertEqual(drawn, native, c)
            seen += len(men)
        self.assertGreater(seen, 1500)
        self.assertGreater(lowered, 1000)                                       # 0xE6660 itself lowers the injured

    def test_the_injured_on_the_roster_and_an_empty_list(self):
        m = self.mine()
        for p in self.roster(m, 4):
            if self.weeks(m, p):
                self.heal(m, p)
        rows = self.show(m)
        self.assertEqual(rows[2], ["NOBODY IS ON INJURED RESERVE."])
        p = self.roster(m, 4)[2]
        self.hurt(m, p, 1)
        self.press(m, WHITE)
        rows = self.show(m)
        self.assertEqual(rows[2][4:], ["1", "WK 2"])
        self.assertIn(": OUT 1 MORE WEEK.", rows[3][0])
        self.assertIn("INJURED ON ROSTER (1)", rows[4])
        self.assertTrue(rows[5][0].startswith("A: PLACE ON IR "))

    def test_an_injury_the_game_has_no_name_for_reads_undisclosed(self):
        """Hurt men of the v0.9 roster carry body part 0, kind 0; the game's own name for that is three spaces."""
        m = self.mine()
        for p in self.roster(m, 4):
            if self.weeks(m, p):
                self.heal(m, p)
        blank, named = self.roster(m, 4)[2:4]
        self.hurt(m, blank, 6)
        self.hurt(m, named, 5)
        for p, kind in ((blank, 0), (named, HAMSTRING)):
            m.uc.mem_write(p + 0x28, struct.pack("<H", struct.unpack("<H", m.uc.mem_read(p + 0x28, 2))[0] & 0xFC00 | kind))
        before = bytes(m.uc.mem_read(blank, 84))
        self.press(m, WHITE)
        rows = self.show(m)[2:4]
        weeks = {row[4]: row[3] for row in rows}
        self.assertEqual(weeks["6"], "UNDISCLOSED")
        self.assertTrue(weeks["5"].strip() and weeks["5"] != "UNDISCLOSED", weeks)
        self.assertEqual(bytes(m.uc.mem_read(blank, 84)), before)           # the injury itself is not touched

    def test_no_page_makes_up_an_injury(self):
        """On injured reserve, from an old league (nothing stored) and from a new one, with and without the Front Office fixes:
        the Injuries page's line and the name function; status and duration are the ones without this screen's change."""
        from mod_editor.core import nfl2k5_front_office_delegation as front_office
        reserve, healthy, blank = 0xE7A94C, 0xE7A92C, 0xE7A9B4
        for fixes in (False, True):
            if fixes:
                self.payload = screen.apply(ir.apply(front_office.apply(self.retail)[0], "modern")[0])[0]
                self.store_va = ir.store_va(self.payload)
            self.assertEqual(screen.status(self.payload), "applied")
            m = self.mine()
            word = lambda at: bytes(m.uc.mem_read(at, 80)).decode("utf-16-le", "replace").split("\0")[0]
            old, new, hurt_today, well = self.roster(m, 4)[3:7]
            for p, kind in ((old, HAMSTRING), (new, HAMSTRING)):
                m.put(p + 0x28, m.get(p + 0x28) & ~0x3FF | kind)
                self.hurt(m, p, 6)
                m.put(screen.allocations(self.payload)["data"]["va"], 1)
                m.picked = p
                m.call(0x247070, ecx=0x3000200, budget=200_000_000)              # the Injuries page's own button places him
                self.assertEqual(m.call(0x247110, ecx=p, edx=0), 1)
            m.put(old + 0x28, m.get(old + 0x28) & ~0x3FF)                          # as a league begun on v0.9 has him
            m.put(old + 0x20, m.get(old + 0x20) & ~0x40000000)
            self.hurt(m, hurt_today, 2)
            m.put(hurt_today + 0x28, m.get(hurt_today + 0x28) & ~0x3FF)
            m.put(hurt_today + 0x20, m.get(hurt_today + 0x20) & ~0x40000000)
            before = bytes(m.uc.mem_read(old, 84))
            for diagnosed in (0, 0x40000000):                                    # the training staff has seen him or not
                m.put(old + 0x20, m.get(old + 0x20) | diagnosed)
                with self.subTest(front_office=fixes, diagnosed=bool(diagnosed)):
                    self.assertEqual([word(m.call(at, ecx=old)) for at in (0xE66F0, 0xE66D0)], ["Undisclosed"] * 2)
                    self.assertEqual(m.call(0x13E4C0, ecx=old), reserve if fixes else healthy)
                    (self.assertNotEqual if fixes else self.assertEqual)(m.call(0x13E550, ecx=old, edx=0, budget=2_000_000), blank)
            m.uc.mem_write(old, before)
            with self.subTest(front_office=fixes, league="new"):
                named = [word(m.call(at, ecx=new)) for at in (0xE66F0, 0xE66D0)]
                self.assertEqual(named[0], named[1])
                self.assertNotIn(named[0].strip(), ("", "Undisclosed"))
                self.assertEqual(m.call(0x13E4C0, ecx=new), reserve)
            with self.subTest(front_office=fixes, man="hurt in this game or not hurt"):
                self.assertEqual(word(m.call(0xE66F0, ecx=hurt_today)), "Being looked at by the training staff")
                m.put(well + 0x20, 0x40000000)
                m.put(well + 0x28, m.get(well + 0x28) & ~0x3FF)
                self.assertEqual([word(m.call(at, ecx=well)) for at in (0xE66F0, 0xE66D0)], [" ", " "])

    def test_the_front_office_fixes_and_this_screen_in_either_order(self):
        from mod_editor.core import nfl2k5_front_office_delegation as front_office
        room = space.apply(self.retail, front_office.REQUESTS + ir.REQUESTS, scaleout=True)[0]
        rules_only = ir.apply(room, "modern")[0]
        for payload in (front_office.apply(screen.apply(rules_only)[0])[0], screen.apply(front_office.apply(rules_only)[0])[0]):
            self.assertEqual((front_office.status(payload), screen.status(payload)), ("applied", "applied"))
            for va in (screen.NAME_VA + 30, screen.SEEN_VA + 1):
                data = bytearray(payload)
                data[XbeImage(payload).offset(va, 1)] ^= 1
                self.assertEqual((front_office.status(bytes(data)), screen.status(bytes(data))), ("foreign", "foreign"), hex(va))


if __name__ == "__main__":
    unittest.main()
