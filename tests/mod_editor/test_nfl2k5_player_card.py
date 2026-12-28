"""The full screen player card: built program, installation beside its neighbours, and the page run offline on the real roster."""
import importlib.util
import os
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest import mock

from mod_editor.core import nfl2k5_player_card as card
from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386

ROOT = Path(__file__).resolve().parents[2]
FEEDBACK = ROOT.parent.parent / "beta81-feedback-1222"
TOOLS = (not gnu_ld_elf_i386("-Oz") and not gnu_as_elf32()
         and all(shutil.which(t) for t in ("nm", "objcopy", "objdump")))
HAVE = TOOLS and importlib.util.find_spec("unicorn")
VIEWS = ("ratings", "season", "career", "awards", "contract", "progress")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Program(unittest.TestCase):
    def test_fits_and_moves(self):
        a, la = card.program(0x1500000, 0x1600000, 1, 2)
        b, lb = card.program(0x1510000, 0x1600000, 1, 2)
        self.assertEqual(card.CODE_SIZE, len(a))
        self.assertEqual({k: v + 0x10000 for k, v in la.items()}, lb)
        for place, kind, target in card.FIXES:
            x, y = (struct.unpack_from("<I", p, place)[0] for p in (a, b))
            moved = 0 if isinstance(target, str) and kind == 0 else 0x10000 if kind == 0 else -0x10000 if kind == 2 or isinstance(target, str) else 0
            self.assertEqual((x + moved) & 0xFFFFFFFF, y, hex(place))

    @unittest.skipUnless(TOOLS, "needs gcc and ld")
    def test_is_what_the_sources_give(self):
        build = load("player_card_build", "tools/player_card/build.py")
        body, labels, fixes = build.program()
        self.assertEqual((card.BODY, card.LABELS, list(card.FIXES), card.STATE), (body, labels, fixes, build.WORDS))


class Installed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(os.getenv("NFL2K5_B82_XBE", FEEDBACK / "roster6/work/disc/rosterv6_disc.xbe"))
        if not path.is_file():
            raise unittest.SkipTest("the finished executable is absent")
        # The program is older than the widescreen step of 60c5f31f8: bring it to this tree's state (a build writes that step itself).
        cls.disc = load("test_program_current", "tools/roster_table/current.py").current(path.read_bytes())

    def test_off_changes_nothing(self):
        self.assertEqual(self.disc, card.apply(self.disc)[0])

    def test_neighbours_keep_their_places(self):
        from mod_editor.core import (nfl2k5_defensive_try, nfl2k5_history_screen, nfl2k5_honors, nfl2k5_my_career_mode,
                                     nfl2k5_pass_rush_stats, nfl2k5_player_progress_screen, nfl2k5_team_column,
                                     nfl2k5_xbe_space)
        owners = (nfl2k5_xbe_space, nfl2k5_honors, nfl2k5_history_screen, nfl2k5_defensive_try, nfl2k5_team_column,
                  nfl2k5_pass_rush_stats, nfl2k5_player_progress_screen, nfl2k5_my_career_mode)
        before = [m.status(self.disc) for m in owners]
        done, receipt = card.apply(self.disc, enabled=True)
        self.assertEqual("applied", receipt["state"])
        self.assertEqual("applied", card.status(done))
        self.assertEqual(before, [m.status(done) for m in owners])
        self.assertEqual(done, card.apply(done, enabled=True)[0])
        self.assertEqual(card.links(self.disc), card.links(done))
        # The program at hand is of 12/23. MyCareer has another version since 47bb9c7e8, and the league file's footer and the pressures are
        # known through it: no link to them here, with or without the card. In a program of this tree (NFL2K5_B82_XBE) all three must be there.
        if nfl2k5_my_career_mode.status(self.disc) == "applied":
            self.assertTrue(all(card.links(done)))

    def test_the_64_mb_edition_and_4_to_3_keep_the_old_card(self):
        from mod_editor.core import nfl2k5_k128, nfl2k5_widescreen, nfl2k5_widescreen_menus
        self.assertEqual("", card.why_not(self.disc))
        small = Path(os.getenv("NFL2K5_B82_XBE_64", FEEDBACK / "lf/lite.xbe"))
        if small.is_file():                                    # the real 64 MB edition; it has the same extra code space
            data = small.read_bytes()
            self.assertEqual(data, card.apply(data)[0])
            with self.assertRaisesRegex(card.NotHere, "128 MB"):
                card.apply(data, enabled=True)
        for module, word in ((nfl2k5_k128, "128 MB"), (nfl2k5_widescreen, "16:9"), (nfl2k5_widescreen_menus, "16:9")):
            with mock.patch.object(module, "status", return_value="retail"), self.assertRaisesRegex(card.NotHere, word):
                card.apply(self.disc, enabled=True)

    def test_a_foreign_call_is_refused(self):
        from mod_editor.core.nfl2k5_rdata_sites import offset_of
        bad = bytearray(self.disc)
        bad[offset_of(self.disc, card.ORDER) + 1] ^= 1
        with self.assertRaises(ValueError):
            card.apply(bytes(bad), enabled=True)


@unittest.skipUnless(HAVE, "needs unicorn, gcc and ld")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load("player_card_preview", "tools/player_card/preview.py")
        if not cls.p.base.XBE.is_file():
            raise unittest.SkipTest("the finished executable is absent")
        if not all(p.is_file() for p in (cls.p.ROSTER, cls.p.base.FONTS, cls.p.base.GAMES)):
            raise unittest.SkipTest("the roster, fonts or schedule are absent")
        cls.c = cls.p.Card()
        cls.c.season("KC", 8)
        cls.c.put(0xE576B8, 0)
        cls.c.put(0xE576A0, 0)
        cls.state = cls.c.labels["card_state"]
        cls.league = bytes(cls.c.uc.mem_read(cls.c.ARENA, 0x1A0000))
        cls.first = cls.c.labels["card_way"] - card.LABELS["card_way"]
        cls.code = bytes(cls.c.uc.mem_read(cls.first, len(card.BODY)))

    def tearDown(self):
        self.c.event(2)
        self.assertEqual(self.league, bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000)), "the league was written to")
        self.assertEqual(self.code, bytes(self.c.uc.mem_read(self.first, len(card.BODY))), "the card wrote over its own program")

    def shown(self, view):
        self.c.view(VIEWS.index(view))
        with tempfile.TemporaryDirectory() as tmp:
            self.c.picture_of(Path(tmp) / "p.png")
        return self.c.steps

    def drawn(self, view):
        """every text of a view: line, x, words, size, side (1 to 3: LEFT, RIGHT, MIDDLE of menu.h)"""
        lines, text = [], self.c.labels["text"]
        real = lambda a: struct.unpack("<f", bytes(self.c.uc.mem_read(a, 4)))[0]
        def seen(*a):
            sp = self.c.reg("ESP")
            lines.append((round(real(sp + 8)), real(sp + 4), self.c.text_at(self.c.get(sp + 12)), real(sp + 16), self.c.get(sp + 28)))
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, seen, begin=text, end=text)
        try:
            self.shown(view)
        finally:
            self.c.uc.hook_del(hook)
        return lines

    def width(self, what, size):
        at = self.c.ARENA + 0x1B0000
        self.c.uc.mem_write(at, (what + "\0").encode("utf-16-le"))
        return self.answer(self.c.labels["text_width"], args=(at, struct.unpack("<I", struct.pack("<f", size))[0]))

    def answer(self, function, **how):
        """what a function gives back as a decimal number"""
        from unicorn import x86_const as r
        self.c.call(function, **how)
        top = self.c.uc.reg_read(r.UC_X86_REG_FPSW) >> 11 & 7
        mantissa, exponent = self.c.uc.reg_read(r.UC_X86_REG_FP0 + top)
        self.c.uc.reg_write(r.UC_X86_REG_FPTAG, 0xFFFF), self.c.uc.reg_write(r.UC_X86_REG_FPSW, 0)
        return mantissa * 2.0 ** ((exponent & 0x7FFF) - 16383 - 63)

    def test_every_view_of_every_position(self):
        most = 0
        for name in ("Patrick Mahomes", "Travis Kelce", "Harrison Butker", "Creed Humphrey", "Chris Jones", "Xavier Worthy"):
            self.c.open(*name.split(" ", 1), honours=False)
            for view in VIEWS:
                most = max(most, self.shown(view))
        self.assertLess(most, 800_000)               # the career of a passer with ten seasons, 200 words: 764,000 steps

    def test_next_and_previous_walk_the_list(self):
        team, man = self.c.open("Patrick", "Mahomes", honours=False)
        row = self.c.get(self.c.list + 0xBC)
        self.c.press(0x1000)
        self.assertEqual(self.c.get(team + 4 * (row + 1)), self.c.get(0xC90248))
        self.assertEqual(row + 1, self.c.get(0xC902B4))
        self.c.press(0x2000)
        self.assertEqual(man, self.c.get(0xC90248))

    def test_little_free_memory_opens_the_old_card(self):
        old = []
        self.c.trap(0x320B90, lambda: old.append(self.c.reg("EIP")), 4)
        for free, game, times in ((0x9FFFFF, 0, 1), (0xA00000, 0, 0), (0x0FFFFF, 1, 1), (0x100000, 1, 0)):   # no live player in a game
            old.clear()
            self.c.open("Patrick", "Mahomes", honours=False)
            self.c.put(0xB04EAC, free), self.c.put(0xA83A10, game)
            try:
                self.c.call(self.c.labels["card_way"], args=(self.c.menu,), budget=60_000_000)
            finally:
                self.c.put(0xA83A10, 0)
            self.assertEqual(times, len(old), (hex(free), game))

    def test_in_a_game_todays_numbers_count_and_no_model_is_loaded(self):
        def numbers():
            at = self.state
            return struct.unpack("<694I", self.c.uc.mem_read(at, 2776))
        club, man = self.c.open("Myles", "Garrett", honours=False)
        before = numbers()
        live = self.c.game("Myles", "Garrett", tackles=3, half_sacks=2, ours=(7, 5))
        try:
            for given in (man, live):             # the pause pages hand over the man or his copy in the game
                self.c.put(0xC90248, given)
                self.c.call(self.c.labels["card_open"], ecx=self.c.menu, budget=60_000_000)
                now = numbers()
                self.assertEqual((man, club, live), (now[0], now[1], now[6]))
                self.assertIn(412, before)
                self.assertIn(415, now)
                self.assertNotIn(412, now)
                self.assertEqual(251 + 2, now[before.index(251)])            # 125.5 sacks, kept as halves
                self.assertEqual(before[before.index(412) + 4], now[before.index(412) + 4])        # forced fumbles: none today
                row = now.index(415)
                self.assertEqual((7, 5), now[row + 2:row + 4])                # pressures, QB hits
                self.c.event(7), self.c.event(6), self.c.event(8)
                self.assertIn("logo_s" + self.c.text_at(self.c.get(club + 0x10c)) + "_0", self.c.asked)        # his club's mark
                self.c.press(0x800)
                self.assertEqual(0, self.c.get(self.c.labels["player_pose"] + 4))                  # no helmet to take off
                self.assertEqual(0, self.c.get(self.c.labels["player_state"]))
        finally:
            self.c.game_over()
        self.c.put(0xC90248, man)
        self.c.call(self.c.labels["card_open"], ecx=self.c.menu, budget=60_000_000)
        self.assertEqual(before[12:], numbers()[12:])       # the stored numbers again

    def test_progress_reads_the_record_the_way_the_module_writes_it(self):
        """Season and week count from 0 there (0xE576B8, 0xE576B4); after a game a hurt man has his lowered overall in it."""
        said = []
        text = self.c.labels["text"]
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, lambda *a: said.append(self.c.text_at(self.c.get(self.c.reg("ESP") + 12))), begin=text, end=text)
        kept = [(at, self.c.get(at)) for at in (0xE576A0, 0xE576CC, 0xE576B8, self.c.FOOTER)]
        try:
            self.c.open("Patrick", "Mahomes", made_up=True, honours=False)
            self.league = bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000))
            self.shown("progress"), said.clear(), self.shown("progress")
            self.assertIn("GAME", said)
            row = said[said.index("OVERALL") + 1:][:18]
            self.assertEqual([str(n) for n in range(1, 10)], row[::2])
            self.assertNotIn("40", row[1::2])
            self.assertEqual((1, 1), (len(set(row[1:8:2])), len(set(row[9::2]))))        # four games as at the start, then as now
            self.c.put(0xE576B8, 1)                           # the next season: last season's record is not his progress
            said.clear(), self.c.event(7)
            self.assertNotIn("SEASON START", said)
        finally:
            self.c.uc.hook_del(hook)
            self.c.event(2)
            self.league = type(self).league                   # the invented season goes out again, the other tests read his real one
            self.c.uc.mem_write(self.c.ARENA, self.league)
            for at, was in kept:
                self.c.put(at, was)

    def test_the_foot_names_the_way_to_the_awards_and_drops_no_button(self):
        said = []
        text = self.c.labels["text"]
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, lambda *a: said.append(self.c.text_at(self.c.get(self.c.reg("ESP") + 12))), begin=text, end=text)
        try:
            for who, honours, view, words in (("Dak Prescott", True, "career", ("STATS / AWARDS", "MORE YEARS")), ("Dak Prescott", True, "ratings", ("STATS / AWARDS",)),
                                              ("Christian Kirk", False, "ratings", ("VIEW",))):
                _, _, man = self.c.man(*who.split(" ", 1))
                old = self.c.get(man + 0x2C)
                try:
                    self.c.open(*who.split(" ", 1), honours=honours)
                    self.shown(view), said.clear(), self.shown(view)                 # the second drawing knows how many years there are
                finally:
                    self.c.put(man + 0x2C, old)
                self.assertNotIn("ALL SUPER BOWLS", said)            # that list stands in Team History
                for word in words + ("HELMET", "PLAYER", "TURN", "BACK"):
                    self.assertIn(word, said, who + " " + view)
        finally:
            self.c.uc.hook_del(hook)

    def test_nobody_without_awards_is_told_more_than_is_known(self):
        said = []
        text = self.c.labels["text"]
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, lambda *a: said.append(self.c.text_at(self.c.get(self.c.reg("ESP") + 12))), begin=text, end=text)
        try:
            for who, born, words in (("Christian Kirk", 0, "NO AWARDS"), ("Romello Height", 0, "NO AWARDS YET"), ("Christian Kirk", 68, "NO AWARDS ON FILE")):
                _, _, man = self.c.man(*who.split(" ", 1))
                birth = self.c.get(man + 0x18)
                if born:                                 # one of the players of 2004 who are still in the file
                    self.c.put(man + 0x18, birth & ~(127 << 21) | born << 21)
                try:
                    self.c.open(*who.split(" ", 1), honours=False)
                    said.clear(), self.shown("awards")
                finally:
                    self.c.put(man + 0x18, birth)
                self.assertEqual([words], [s for s in said if s.startswith("NO AWARDS")])
        finally:
            self.c.uc.hook_del(hook)

    def test_a_returned_two_point_try_has_its_column(self):
        """The old card's column of the option "defensive try" (history field 59), only for a man who has one."""
        said = []
        text = self.c.labels["text"]
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, lambda *a: said.append(self.c.text_at(self.c.get(self.c.reg("ESP") + 12))), begin=text, end=text)
        try:
            for who, heads in (("Chris Jones", 1), ("Xavier Worthy", 1), ("Patrick Mahomes", 0)):
                _, _, man = self.c.man(*who.split(" ", 1))
                old, words = self.c.get(man + 0x2C), []
                while not (words and words[-1] >> 31):
                    words.append(self.c.get(old + 4 * len(words)))
                self.c.open(*who.split(" ", 1), honours=False)
                said.clear(), self.shown("career")
                self.assertNotIn("D2PT", said)
                before = list(said)
                last = max(w >> 23 & 31 for w in words if w >> 16 & 127 == 0)       # his newest season on file
                at = self.c.alloc(4 * len(words) + 4)
                self.c.uc.mem_write(at, struct.pack(f"<{len(words) + 1}I", last << 23 | 59 << 16 | 3, *words))
                self.c.put(man + 0x2C, at)
                try:
                    self.c.open(*who.split(" ", 1), honours=False)
                    said.clear(), self.shown("career")
                finally:
                    self.c.put(man + 0x2C, old)
                self.assertEqual(heads, said.count("D2PT"), who)
                if heads:
                    self.assertGreaterEqual(said.count("3"), before.count("3") + 2)      # his season and the total
        finally:
            self.c.uc.hook_del(hook)

    def test_a_man_of_the_squad_or_injured_reserve_has_his_club(self):
        """He is on no roster. The squad module hangs its answer on the end of the game's search (0x241D61); a free agent has none."""
        c, state = self.c, self.c.labels["card_state"]
        club, row, man = c.man("Christian", "Kirk")
        end = bytes(c.uc.mem_read(0x241D61, 7))
        other, keep, page = c.get(club), c.get(club + 4 * row), c.alloc(0x100)
        code = c.alloc(32)
        c.uc.mem_write(code, b"\x5e\x5d\x5f\x5b\xb8" + struct.pack("<I", club) + b"\xc3")          # pops, eax = the club, ret
        answer = b"\xe9" + struct.pack("<i", code - 0x241D61 - 5) + b"\x90\x90"

        def put_code(b):
            c.uc.mem_write(0x241D61, b), c.uc.ctl_remove_cache(0x241D00, 0x241E00)          # it has run before

        def opened():
            c.put(0xC90248, man)
            c.call(c.labels["card_open"], ecx=c.menu, budget=60_000_000)
            return c.get(state + 4)
        try:
            self.assertEqual(opened(), club)
            c.put(club + 4 * row, other)                                         # off the roster: nobody's
            self.assertEqual(opened(), 0)
            put_code(answer)
            self.assertEqual(opened(), club)
            for flag in (0xA83A10, 0xB9C28C):                                     # there the search names the visitors for everybody
                c.put(flag, 1)
                try: self.assertEqual(opened(), 0, hex(flag))
                finally: c.put(flag, 0)
        finally:
            c.put(club + 4 * row, keep), put_code(end)

    def test_the_contract_is_what_roster_and_contracts_says(self):
        """The game's own column functions of ROSTER & CONTRACTS beside the card: money, years, cost of a release, status."""
        c, said = self.c, []
        text, key, pick = c.labels["text"], c.alloc(64), 0xE3C600                        # the first draft pick on the game's list
        hook = c.uc.hook_add(c.u.UC_HOOK_CODE, lambda *a: said.append(c.text_at(c.get(c.reg("ESP") + 12))), begin=text, end=text)
        plain = lambda t: t.upper().replace("$", "").replace("NONE", "0K")
        try:
            for who in ("Patrick Mahomes", "Christian Kirk", "Harrison Butker"):
                for case, status in (("", None), ("last", "LAST YEAR"), ("none", "EXPIRING"), ("retires", "RETIRING"), ("pick", "NOT SIGNED")):
                    club, _, man = c.man(*who.split(" ", 1))
                    keep = {at: c.get(at) for at in (man + 8, man + 0x24, pick, pick + 8)}
                    try:
                        if case == "last": c.put(man + 0x24, keep[man + 0x24] & ~15 | 1)
                        if case == "none": c.put(man + 0x24, keep[man + 0x24] & ~15)
                        if case == "retires": c.put(man + 8, keep[man + 8] | 8)
                        if case == "pick": c.put(pick, man), c.put(pick + 8, 0x01000000)
                        old = [c.text_at(c.call(f, ecx=man, edx=club, args=(key,))) for f in (0x2B9CC0, 0x2B9D40, 0x2B9DA0, 0x2B9EE0, 0x2B9E00)]
                        c.open(*who.split(" ", 1), honours=False)
                        self.shown("contract"), said.clear(), self.shown("contract")
                    finally:
                        for at, was in keep.items(): c.put(at, was)
                    years = said.index("YEARS LEFT")
                    new = [said[said.index(h) + 1] for h in ("THIS SEASON", "TOTAL VALUE", "COST IF RELEASED")] + [said[years + 1]]
                    self.assertEqual([plain(t) for t in new], [plain(t) for t in old[:4]], who + " " + case)
                    if status:
                        self.assertEqual(said[years + 2], status, who)
                        if case != "last": self.assertEqual(old[4].upper(), status, who)
        finally:
            c.uc.hook_del(hook)

    def test_the_ring_runs_as_far_as_the_rating(self):
        """ring.c, the piece all pages share: inside its size, clockwise as far as the rating, faint beyond today's worth, cheap."""
        import math
        c = self.c
        bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
        for radius in (26, 60, 74):
            for rating, second in ((0, -1), (30, -1), (45, 31), (78, -1), (78, 66), (99, -1), (99, 84), (100, -1)):
                c.log.clear()
                c.call(c.labels["rating_ring"], args=(bits(853), bits(400), bits(radius), rating, second & 0xFFFFFFFF))
                shapes = [q[2] for q in c.log if q[0] == "shape"]
                self.assertEqual(len(shapes), 5 if rating else 2)
                self.assertLess(sum(map(len, shapes)), 350)
                at = [[(x * 1706 / 640 - 853, 400 - y * 960 / 448, k) for x, y, k, _ in v] for v in shapes]
                self.assertLess(max(math.hypot(x, y) for v in at for x, y, _ in v), radius + 2.2)
                if not rating:
                    continue
                full = [(math.atan2(x, y) / math.tau % 1, k >> 24) for x, y, k in at[3] if k >> 24]
                end = max(p for p, _ in full if p < (.95 if rating < 95 else 1))   # behind .95 lies the round start
                self.assertAlmostEqual(end, min(rating, 97 if second >= 0 else 100) / 100, delta=.045)
                if second >= 0:
                    self.assertTrue(all((o == 255) == (p < second / 100 + .002) for p, o in full if .02 < p < rating / 100 - .04), (rating, second))
                else:
                    self.assertEqual({o for _, o in full}, {255})

    def test_another_program_calls_the_menus_ring(self):
        """ring_for of the installed menu program at a place of its own draws exactly what the linked one draws, at the caller's level."""
        from mod_editor.core import nfl2k5_menu_look as look
        c, near, words = self.c, 0x7000000, 0x7100000
        c.uc.mem_map(near, 0x200000)
        c.uc.mem_write(near, look.program(near, words, look.GAME_RATINGS))
        bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
        for radius, rating, second in ((26, 45, -1), (60, 78, 66), (60, 99, -1)):
            seen = []
            for va, more in ((c.labels["rating_ring"], ()), (near + look.LABELS["ring_for"], (0,)), (near + look.LABELS["ring_for"], (1,))):
                c.log.clear()
                c.call(va, args=(bits(500), bits(400), bits(radius), rating, second & 0xFFFFFFFF, *more))
                seen.append([[(x, y, k) for x, y, k, _ in q[2]] for q in c.log if q[0] == "shape"])
            self.assertEqual(len(seen[0]), 5)
            self.assertEqual(seen[0], seen[1])
            self.assertEqual(seen[0], seen[2])

    def test_x_does_nothing_since_the_super_bowls_moved_to_team_history(self):
        self.c.open("Patrick", "Mahomes")                    # the preview writes his honours into the league itself
        self.league = bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000))
        for view in ("career", "awards"):
            self.c.view(VIEWS.index(view))
            self.c.press(0x400)
            self.assertEqual(view, VIEWS[self.c.get(self.state + 8)])

    def test_the_columns_of_a_career_never_touch(self):
        """A single season can be wider than the total row: 100.0 of a kicker over 90.1 (seen in the running game, 12/25)."""
        self.assertTrue(35 < self.width("100.0", 19) < 75, self.width("100.0", 19))
        for who in ("Eddy Pineiro", "Brandon Aubrey", "Brock Purdy", "Patrick Mahomes", "Christian McCaffrey", "Deebo Samuel", "Fred Warner", "Corliss Waitman"):
            self.c.open(*who.split(" ", 1), honours=False)
            rows = {}
            for y, x, what, size, side in self.drawn("career"):
                if side == 2 and y > 400:                    # RIGHT of menu.h
                    rows.setdefault(y, []).append((x, what, size))
            self.assertGreater(len(rows), 2, who)
            for row in rows.values():
                row.sort()
                for (x, left, _), (end, what, size) in zip(row, row[1:]):
                    self.assertGreater(end - self.width(what, size) - x, 11, f"{who}: {left} and {what} touch")

    def test_touchdowns_are_all_he_scored(self):
        """A back's 12 left out the 3 he caught (seen in the running game, 12/25). The game's own total is 0xD6, with the passes he threw (0x40)."""
        for who in ("Christian McCaffrey", "Deebo Samuel", "George Kittle", "Kyle Juszczyk"):
            _, _, man = self.c.man(*who.split(" ", 1))
            old, words = self.c.get(man + 0x2C), []
            while not (words and words[-1] >> 31):
                words.append(self.c.get(old + 4 * len(words)))
            self.c.open(*who.split(" ", 1), honours=False)
            year = max(w >> 23 & 31 for w in words if w >> 16 & 127 == 0) + 1          # after his newest season on file
            new = [year << 23 | field << 16 | value for field, value in ((0, 17), (9, 5), (3, 12), (14, 3), (39, 2), (42, 1), (23, 4))]
            at = self.c.alloc(4 * (len(words) + len(new)))
            self.c.uc.mem_write(at, struct.pack(f"<{len(words) + len(new)}I", *new, *words))
            self.c.put(man + 0x2C, at)
            try:
                self.c.open(*who.split(" ", 1), honours=False)
                self.shown("season")
                drawn = self.drawn("season")
                (x, y), = [(x, y) for y, x, what, *_ in drawn if what == "TOUCHDOWNS"]
                big, = [what for y2, x2, what, size, _ in drawn if x2 == x and size > 40 and 0 < y - y2 < 60]
                last, = [what for y2, x2, what, size, _ in drawn if 0 < x2 - x < 200 and size == 20 and 0 < y - y2 < 60]
                for shown, row in ((big, 11), (last, 12)):
                    self.assertEqual(self.answer(0xCB240, ecx=man, edx=0xD6, args=(row,)) - self.answer(0xCB240, ecx=man, edx=0x40, args=(row,)), int(shown), (who, row))
                self.assertEqual("22", big, who)
            finally:
                self.c.put(man + 0x2C, old)

    def test_the_game_log_says_one_sack_not_one_sacks(self):
        """Seen in the running game, 12/26: "10 TACKLES 1 SACKS". The league file keeps sacks as halves."""
        kept = [(at, self.c.get(at)) for at in (0xE576A0, 0xE576CC, 0xE576B8, self.c.FOOTER)]
        try:
            self.c.open("Myles", "Garrett", made_up=True, honours=False)
            self.league = bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000))
            games = self.c.get(self.c.FOOTER) + 0x200 + 16
            for g, (tackles, halves) in enumerate(((1, 2), (2, 1), (0, 0), (10, 4), (1, 3))):
                self.c.uc.mem_write(games + 512 * (4 + g) + 147, struct.pack("<B4h", 4, tackles, halves, 0, 1))
            self.league = bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000))
            log = [" ".join(what.split()) for _, _, what, *_ in self.drawn("season") if " INT" in what and " FF" in what]
            self.assertEqual({"1 TACKLE 1 SACK 0 INT 1 FF", "2 TACKLES 0.5 SACKS 0 INT 1 FF", "0 TACKLES 0 SACKS 0 INT 1 FF",
                              "10 TACKLES 2 SACKS 0 INT 1 FF", "1 TACKLE 1.5 SACKS 0 INT 1 FF"}, set(log))
        finally:
            self.c.event(2)
            self.league = type(self).league
            self.c.uc.mem_write(self.c.ARENA, self.league)
            for at, was in kept:
                self.c.put(at, was)

    def test_ratings_of_100_stay_in_their_columns(self):
        """READ COVERAGE beside a 100 ran over the edge of its box (Brock Purdy in the second season, running game, 12/25)."""
        for who in ("Brock Purdy", "Christian McCaffrey", "Mike Evans", "George Kittle", "Trent Williams", "Nick Bosa", "Fred Warner", "Deommodore Lenoir", "Eddy Pineiro"):
            man = self.c.man(*who.split(" ", 1))[2]
            kept = bytes(self.c.uc.mem_read(man + 0x36, 28))
            try:
                self.c.uc.mem_write(man + 0x36, bytes([100]) * 28)
                self.c.open(*who.split(" ", 1), honours=False)
                drawn = [(y, x - (0, wide, wide / 2)[side - 1], wide, what) for y, x, what, size, side in self.drawn("ratings")
                         if x < 1010 and 430 < y < 880 for wide in (self.width(what, size),)]
                self.assertGreaterEqual(sum(what == "100" for *_, what in drawn), 25, who)
                step = (1000 - 96 + 36) / 3                           # three columns, a thin line 18 before each
                for y, left, wide, what in drawn:
                    line = 96 + step * (int((left - 90) // step) + 1) - 18
                    self.assertLess(left + wide, line - 7, f"{who}: {what} at {y} runs over the line at {line}")
            finally:
                self.c.uc.mem_write(man + 0x36, kept)

    def test_the_progress_of_a_man_at_100_never_touches(self):
        """100 beside 100 ran together, and OVERALL NOW reached the second number (seen in the running game, 12/25)."""
        kept = [(at, self.c.get(at)) for at in (0xE576A0, 0xE576CC, 0xE576B8, self.c.FOOTER)]
        try:
            self.c.open("Trent", "Williams", made_up=True, honours=False)
            self.league = bytes(self.c.uc.mem_read(self.c.ARENA, 0x1A0000))
            self.shown("progress")
            rows = {}
            for y, x, what, size, side in self.drawn("progress"):
                if x < 1150 and 420 < y < 880:                       # the view, without the bar of its names and the foot
                    wide = self.width(what, size)
                    left = x - (0, wide, wide / 2)[side - 1]
                    rows.setdefault(y, []).append((left, left + wide, what))
            self.assertGreater(sum(what == "100" for row in rows.values() for _, _, what in row), 4, rows)
            tall = [part for y, row in rows.items() if y < 500 for part in row]          # the two big numbers and their words stand on three lines
            for row in (*rows.values(), [t for t in tall if t[2] in ("100", "OVERALL NOW", "SEASON START")]):
                row.sort()
                for (_, end, one), (start, _, two) in zip(row, row[1:]):
                    self.assertGreater(start - end, 7, f"{one} and {two} touch: {row}")
        finally:
            self.c.event(2)
            self.league = type(self).league
            self.c.uc.mem_write(self.c.ARENA, self.league)
            for at, was in kept:
                self.c.put(at, was)

    def test_the_punter_turns_his_ball_to_us(self):
        """From the front the ball in his hands shows its tip and looks like a basketball (seen in the running game, 12/25)."""
        draw, seen = self.c.labels["player_draw"], []
        hook = self.c.uc.hook_add(self.c.u.UC_HOOK_CODE, lambda *a: seen.append(struct.unpack("<f", bytes(self.c.uc.mem_read(self.c.get(self.c.reg("ESP") + 4) + 28, 4)))[0]), begin=draw, end=draw)
        try:
            for who, turn in (("Corliss Waitman", .52), ("Eddy Pineiro", 0), ("Brock Purdy", 0)):
                self.c.open(*who.split(" ", 1), honours=False)
                seen.clear(), self.c.event(8)
                self.assertEqual([turn], [round(x, 3) for x in seen], who)
        finally:
            self.c.uc.hook_del(hook)

    def test_triggers_skip_the_empty_views(self):
        for who, want in (("Patrick Mahomes", ["career", "awards", "contract", "ratings"]),      # no game this season yet
                          ("Romello Height", ["contract", "ratings", "contract", "ratings"])):   # a rookie
            self.c.open(*who.split(" ", 1), honours=False)
            seen = []
            for _ in want:
                self.c.press(0x8000)
                seen.append(VIEWS[self.c.get(self.state + 8)])
            self.assertEqual(want, seen, who)

    def test_uniform_is_loaded_once_and_given_back(self):
        self.c.open("Patrick", "Mahomes", honours=False)
        self.c.seen.clear()
        for _ in range(4):
            self.c.event(6)
        self.shown("ratings")
        self.assertEqual(["kit", "lights", "man"], [e[0] for e in self.c.seen])
        self.c.event(2)
        self.assertIn(("free",), self.c.seen)


if __name__ == "__main__":
    unittest.main()
