"""Creator pages, Create Team and keyboard: installing, and the drawing on the real roster offline. No console."""
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_create_pages as pages
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools/create_pages"
RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe")
HAVE = importlib.util.find_spec("unicorn")


def load(name):
    spec = importlib.util.spec_from_file_location("create_pages_" + name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Module(unittest.TestCase):
    def test_off_is_the_same_file(self):
        payload = b"anything"
        self.assertEqual((payload, {"state": "off", "changed": False}), pages.apply(payload))

    @unittest.skipUnless(RETAIL.exists(), "the game's program is absent")
    def test_the_game_itself_is_refused_and_unchanged(self):
        payload = RETAIL.read_bytes()
        self.assertEqual("retail", pages.status(payload))
        with self.assertRaisesRegex(ValueError, "128 MB"):          # a 64 MB build never gets them
            pages.apply(payload, enabled=True)
        self.assertEqual(payload, pages.apply(payload)[0])

    @unittest.skipUnless(RETAIL.exists(), "the game's program is absent")
    def test_a_full_list_of_made_players_leaves_room_for_the_biggest_squads(self):
        """The one constant is where we think, nothing but the list's row count asks for it, and twice the biggest squad fits."""
        at, old, new = pages.FREE_FOR_TEAMS
        image = XbeImage(RETAIL.read_bytes())
        self.assertEqual((old, bytes.fromhex("6bc937")), (image.read(at, 3), new))      # imul ecx, ecx, 54 -> 55
        code = image.read(0x11000, 0x3E0000)
        callers = [0x11000 + i for i in range(len(code) - 5) if code[i] in (0xE8, 0xE9)
                   and 0x11000 + i + 5 + struct.unpack_from("<i", code, i + 1)[0] == 0x343C80]
        self.assertEqual([0x346188], callers)                                           # inside the list's row count, 0x346180
        squads = json.loads((ROOT / "data/nfl2k5_historic_rosters/manifest.json").read_text())["teams"]
        self.assertLessEqual(max(len(t["players"]) for t in squads), new[2])

    def test_every_page_once(self):
        self.assertEqual(43, len(pages.EDITOR_PAGES))
        self.assertEqual(43, len(set(pages.EDITOR_PAGES) - {pages.PLAYER_LIST}))

    def test_last_owner(self):
        self.assertIn(pages.OWNER, space.LATE_OWNERS)
        self.assertLessEqual(len(pages.BODY), pages.CODE_SIZE)

    def test_the_faces_stand_as_the_cursor_walks(self):
        ours = re.search(r"#define ACROSS (\d+)", (TOOLS / "create.c").read_text())[1]
        self.assertEqual(re.search(r"#define TILES (\d+)", (ROOT / "tools/mycareer_home/creator.c").read_text())[1], ours)

    @needs_elf32
    def test_stored_program_is_the_source(self):
        run = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import make\n"
                              "from mod_editor.core import nfl2k5_create_pages as p\n"
                              "b, l, f = make.program(); assert (b, l, tuple(f)) == (p.BODY, p.LABELS, tuple(map(tuple, p.FIXES)))", str(TOOLS)],
                             cwd=ROOT, capture_output=True, text=True, env={**__import__("os").environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(0, run.returncode, run.stderr[-600:])


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.p = load("preview")
            for path in (cls.p.base.XBE, cls.p.base.ROSTER, cls.p.base.FONTS):
                if not Path(path).exists():
                    raise unittest.SkipTest(f"{path} is absent")
            cls.m = cls.p.Pages()
        except ImportError as exc:
            raise unittest.SkipTest(str(exc))
        cls.m.put(cls.m.menu + 0x100, 0)

    def men(self, n=6):
        team = self.m.team(15)
        return [self.m.get(team + 4 * k) for k in range(n)]

    def draw(self, page, man, sheet=None, cursor=0, editing=1):
        m, t = self.m, self.m.live + 0x65C
        m.put(m.menu, page); m.put(t + 0xBC, cursor); m.put(0xCB8B14, man); m.put(0xCB8BA0, editing)
        if sheet:
            m.put(t + 0x5C, m.words(sheet))
        m.log.clear()
        m.call(m.labels["create_native"], ecx=m.menu, edx=7, budget=40_000_000)

    def test_original_places(self):
        image = XbeImage(self.p.base.XBE.read_bytes())
        read = lambda va: struct.unpack("<I", image.read(va, 4))[0]
        changes = pages.edits(read, {name: 1 for name in pages.LABELS})
        self.assertEqual(53, len(changes))
        self.assertIn((0x571940 + 12, pages.DRAW_MAN, 1), changes)      # the logo page has its live man in another word than the rest
        for va, old in pages.JUMPS.values():
            self.assertEqual(old, image.read(va, len(old)))

    def test_each_rating_stands_beside_its_own_name(self):
        """All 26 numbers of men from every club: drawn value = what the game's own row says for the row of that name."""
        m, rows = self.m, 0x5639F0
        game = [m.text_at(m.get(rows + 0xB0 * k + 0x70)) for k in range(26)]
        short = {"Pass Accuracy": "ACCURACY", "Pass Arm Strength": "ARM STRENGTH", "Pass Read Coverage": "READ COVERAGE", "Hold On To Ball": "BALL SECURITY",
                 "Run Blocking": "RUN BLOCK", "Pass Blocking": "PASS BLOCK", "Run Route": "ROUTE RUNNING", "Run Coverage": "RUN DEFENSE"}
        seen = set()
        for club in range(0, 32, 3):
            team = m.team(club)
            for man in (m.get(team + 4 * k) for k in range(0, m.get(team + 0x11C) & 255, 7)):
                place = m.uc.mem_read(man + 0x35, 1)[0]
                page = 0x56A760 + 0x400 * place
                sheet = m.get(m.get(m.get(page + 0x14)) + 0xF4)
                self.draw(page, man, sheet)
                words = [k[1] for k in m.log if k[0] == "word"]
                for k in range(26):
                    m.call(m.get(rows + 0xB0 * k + 8))
                    name = short.get(game[k], game[k].upper())
                    self.assertEqual(str(m.reg("EAX")), words[len(words) - 2 - words[::-1].index(name)], f"{name} of a man in place {place}")
                seen.add(place)
        self.assertGreater(len(seen), 12)

    def test_every_choice_is_still_there(self):
        """Each row once around with the game's own step to the right: the page shows the very word the game has for it."""
        m, rows, man = self.m, 0x5624A0, self.men()[0]
        before, counts, cut = bytes(m.uc.mem_read(man, 0x54)), {}, []
        for i in (k for k in range(31) if k not in (3, 4)):                 # the two names are typed
            row = rows + 0xB0 * i
            sheet = m.alloc(0xA8)
            m.put(sheet + 0x9C, row); m.put(sheet + 0xA0, 0)
            m.uc.mem_write(man, before)
            seen = []
            for _ in range(400):
                self.draw(0x56FAA0, man, sheet)
                m_words = [k[1] for k in m.log if k[0] == "word"]
                m.call(m.get(row + 8))
                game = str(m.reg("EAX")) if m.get(row) == 5 else m.text_at(m.reg("EAX"))
                state = bytes(m.uc.mem_read(man, 0x54))
                if state in seen:
                    break
                seen.append(state)
                if len(game) > 25:
                    cut.append((i, game))
                self.assertIn(game.upper(), [w.upper() for w in m_words], f"row {i}, choice {len(seen)}")
                m.call(m.get(row + 0x20), budget=5_000_000)
            else:
                self.fail(f"row {i} never comes around")
            counts[m.text_at(m.get(row + 0x70))] = len(seen)
        m.uc.mem_write(man, before)
        self.assertEqual([], cut)
        self.assertGreater(min(counts.values()), 1, counts)
        type(self).counts = counts

    def test_a_new_man_has_no_rating_yet(self):
        """Before his type is set the game counts 0: no "0 OVR" on the first page; with ratings the number stands there."""
        m, man = self.m, self.men()[0]
        before = bytes(m.uc.mem_read(man, 0x54))
        sheet = m.get(m.get(m.get(0x56F050 + 0x14)) + 0xF4)
        rate = lambda: [k[1] for k in m.log if k[0] == "word" and str(k[1]).endswith(" OVR")]
        self.draw(0x56F050, man, sheet, editing=0)
        self.assertEqual(1, len(rate()))
        m.uc.mem_write(man + 0x34, b"\0" + bytes([before[0x35]]) + bytes(0x54 - 0x36))
        m.call(0x246D90, ecx=man, edx=0)
        self.assertEqual(0, m.reg("EAX"))
        self.draw(0x56F050, man, sheet, editing=0)
        self.assertEqual([], rate())
        m.uc.mem_write(man, before)

    def test_only_who_has_other_types_is_offered_them(self):
        """A kicker's and a punter's three ready-made types are one and the same: L and R do nothing there, so nobody says so."""
        m, man, hint = self.m, self.men()[0], "L AND R: ANOTHER TYPE, SETS ALL RATINGS"
        before = bytes(m.uc.mem_read(man, 0x54))
        for place in range(17):
            page = 0x56A560 + 0x400 * place
            m.uc.mem_write(man + 0x35, bytes([place]))
            words = []
            sheet = m.get(m.get(m.get(page + 0x14)) + 0xF4)
            self.draw(page, man, sheet, editing=0)
            words = [k[1] for k in m.log if k[0] == "word"]
            self.assertEqual(place not in (1, 2), hint in words, place)
            self.assertEqual(place not in (1, 2), "TYPE" in words, place)
        m.uc.mem_write(man, before)

    def test_the_logo_page_dresses_the_best_receiver(self):
        """The game asks for Terrell Owens by name. Ours: the league's best receiver on any roster, in the team's own kit."""
        m, dressed = self.m, []
        for va, pop in ((0x35B840, 4), (0x66AE0, 0), (0x35B9A0, 0), (0x35B930, 4), (0x35B940, 0), (0x35B950, 0), (0x91940, 0)):
            m.trap(va, (lambda: dressed.append((m.reg("ECX"), m.reg("EDX")))) if va in (0x35B840, 0x91940) else (lambda: None), pop)
        kit = m.team(20)
        m.put(0xC8F7EC, kit)
        catchers = [m.get(m.team(c) + 4 * k) for c in range(32) for k in range(m.uc.mem_read(m.team(c) + 0x11C, 1)[0])]
        catchers = [q for q in catchers if m.uc.mem_read(q + 0x35, 1)[0] == 3]
        rate = {q: m.call(0x246D90, ecx=q, edx=0) or m.reg("EAX") for q in catchers}
        league = m.uc.mem_read(0xE5786C, 128)                      # from the main menu no league is open and its list is empty
        self.addCleanup(m.uc.mem_write, 0xE5786C, bytes(league))
        m.uc.mem_write(0xE5786C, bytes(128))

        def star():
            m.put(0xC8F7E8, 0)
            dressed.clear()
            m.call(m.labels["create_team_star"], budget=60_000_000)
            man = m.get(0xC8F7E8)
            self.assertEqual([(man, kit)] * 2, dressed)                 # the one who is drawn and the one whose kit is loaded
            return man
        first = star()
        self.assertEqual(max(rate.values()), rate[first])
        kept = {q: bytes(m.uc.mem_read(q + 0x35, 1)) for q in catchers}         # another season: the ten best are gone
        for q in sorted(catchers, key=rate.get)[-10:]:
            m.uc.mem_write(q + 0x35, b"\4")
        left = [q for q in catchers if m.uc.mem_read(q + 0x35, 1)[0] == 3]
        self.assertEqual(max(rate[q] for q in left), rate[star()])
        for q, old in kept.items():
            m.uc.mem_write(q + 0x35, old)

    def test_the_man_on_the_logo_page_is_lit_and_no_captain(self):
        """His own light around his drawing, the menus' own after it; the C is off for the drawing only."""
        m, man, seen = self.m, self.men()[0], []
        light = lambda: struct.unpack("<f", m.uc.mem_read(m.reg("ECX") + 0x10, 4))[0]
        for va in (0x2BAD0, 0x2BB00, 0x2BDF0):
            m.trap(va, lambda: None, 0)
        m.trap(0xFDBC0, lambda: seen.append(("shine", round(light(), 2))), 0)
        m.trap(0xF2360, lambda: seen.append(("lamps", round(light(), 2))), 0)
        m.trap(0x35B9C0, lambda: seen.append(("man", m.uc.mem_read(man + 0x0D, 1)[0] >> 4)), 0)
        before = bytes(m.uc.mem_read(man, 0x54))
        m.put(0xC8F7E8, man)
        one = [("lamps", .42), ("man", 15), ("lamps", .26)]
        for ready, wanted in ((0, []), (1, [("shine", .42), *one]), (None, one)):       # not loaded; a new kit; the next picture
            if ready is not None:
                m.put(0xC8F650, ready)
            seen.clear()
            m.call(m.labels["create_team_man"])
            self.assertEqual(wanted, seen)
            self.assertEqual(before, bytes(m.uc.mem_read(man, 0x54)))

    def test_b_on_the_first_mycareer_page_leaves_nobody_to_look_at(self):
        """B there goes back to MyCareer's menu, which throws the unfinished man away (0xCB8B14 = 0). The page then still placed
        its camera on him: access violation at 0x34336D, the console stood still (mnfull2, 12/25)."""
        m, look = self.m, 0x343330
        handler = m.career["career_handler"] if "career_handler" in m.career else m.career["creator_handler"]
        kept = {va: bytes(m.uc.mem_read(va, 16)) for va in (handler, look, 0x3431D0, 0x2BDF0, m.menu, m.menu + 0x100, m.menu + 0x104, 0xCB8B14, 0xCB8828)}
        seen = []
        hook = m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: seen.append(m.get(0xCB8B14)), begin=look, end=look)
        try:
            after = m.alloc(4)                                  # the man the released handler leaves behind
            for va, code in ((handler, b"\xa1" + struct.pack("<I", after) + b"\xa3" + struct.pack("<I", 0xCB8B14) + b"\xc3"), (look, b"\xc3"), (0x3431D0, b"\xc2\x04\x00"), (0x2BDF0, b"\xc2\x04\x00")):
                m.uc.mem_write(va, code)
            m.put(0xCB8828, 0xA52888); m.put(m.menu + 0x100, 0); m.put(m.menu, m.career["home_build"]); m.put(m.menu + 0x104, 0)
            man = self.men(1)[0]
            for left, looks in ((man, [man]), (0, [])):
                with self.subTest(thrown_away=not left):
                    m.put(0xCB8B14, man); m.put(after, left); seen.clear()
                    self.assertEqual(1, m.call(m.labels["create_career"], ecx=m.menu, edx=6, budget=1_000_000))
                    self.assertEqual((looks, left), (seen, m.get(0xCB8B14)))
        finally:
            m.uc.hook_del(hook)
            for va, old in kept.items():
                m.uc.mem_write(va, old)

    def test_the_mycareer_look_page_says_his_position_in_full(self):
        """RUNNING BACK, not RB: the same words as on every other page."""
        m, man = self.m, self.men()[0]
        before = bytes(m.uc.mem_read(man, 0x54))
        words = ("QUARTERBACK", "KICKER", "PUNTER", "WIDE RECEIVER", "CORNERBACK", "FREE SAFETY", "STRONG SAFETY", "RUNNING BACK", "FULLBACK",
                 "TIGHT END", "LINEBACKER", "LINEBACKER", "CENTER", "GUARD", "TACKLE", "DEFENSIVE TACKLE", "EDGE RUSHER")
        m.uc.mem_write(m.career["home_creator"], bytes(164))
        m.put(m.menu + 0x100, 0); m.put(m.menu, m.career["home_look"]); m.put(0xCB8B14, man)
        for code, word in enumerate(words):
            m.uc.mem_write(man + 0x35, bytes([code])); m.log.clear()
            m.call(m.labels["create_career"], ecx=m.menu, edx=7, budget=40_000_000)
            self.assertIn(word, [k[1] for k in m.log if k[0] == "word"], code)
        m.uc.mem_write(man, before)

    def test_a_free_place_for_a_team_has_nothing_to_delete(self):
        m, kept = self.m, bytes(self.m.uc.mem_read(0xC0010, 16))
        t = m.live + 0x65C
        m.put(m.menu + 0x100, 0); m.put(m.menu, pages.TEAM_LIST); m.put(t + 0xA4, 1); m.put(t + 0xBC, 0)
        here = m.alloc(4)
        m.uc.mem_write(0xC0010, b"\xa1" + struct.pack("<I", here) + b"\xc3")            # the team of the chosen place
        try:
            for team in (m.team(15), 0):
                m.put(here, team); m.log.clear()
                m.prompts(s7="ADD / EDIT", s8="DELETE")
                m.call(m.labels["create_team"], ecx=m.menu, edx=7, budget=40_000_000)
                words = [k[1] for k in m.log if k[0] == "word"]
                self.assertEqual((bool(team), not team), ("DELETE" in words, "CREATE" in words), words)
        finally:
            m.uc.mem_write(0xC0010, kept)

    def test_drawing_never_writes_the_player(self):
        sheet = lambda page: self.m.get(self.m.get(self.m.get(page + 0x14)) + 0xF4)
        for man in self.men():
            before = bytes(self.m.uc.mem_read(man, 0x54))
            place = before[0x35]
            for page in (0x56F6E0, 0x56FAA0, 0x56F8C0, 0x56A760 + 0x400 * place):
                self.draw(page, man, sheet(page))
            self.assertEqual(before, bytes(self.m.uc.mem_read(man, 0x54)))


if __name__ == "__main__":
    unittest.main()
