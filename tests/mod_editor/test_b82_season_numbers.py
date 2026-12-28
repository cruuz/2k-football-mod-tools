"""Every page of ours that shows season numbers asks for the right fields, and shows what they add up to.

    python3 -m pytest -q tests/mod_editor/test_b82_season_numbers.py

Three parts: the sources (always), the game's reader against the history words of every player of a league in week 10, and the pages drawn
from that same memory. The last two need the memory of a running game and the drawing bench, which are no part of the release:
NFL2K5_WEEK10_BENCH names the folder. An owner of another page adds it to PAGES below: a function that opens it and returns (player, words).
"""
import os
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(os.environ.get("NFL2K5_WEEK10_BENCH", "/media/user/Storage/2K5-project/b82-rest/re"))
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XBE", "/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))
# The three memories (before the first week, week 10, right after the season) belong to ONE program, the one beside them: sha256 d6a89dca5584...,
# the finished Full program of 12/28. A change of MyCareer's program or its Hub needs new ones: see MemoriesOfThisProgram.
MEMORIES = "mem_final1228j"
HAVE = (BENCH / "seasonbench.py").exists() and (BENCH / MEMORIES / "mid.bin").exists()
READER = re.compile(r"0xcb240", re.I)
# Files that ask the reader. A new one belongs in here once its fields are looked through (notes: SEASON NUMBERS).
ASKS = {"tools/gamecast_live/gamecast.c", "tools/mycareer_home/home.c", "tools/mycareer_mode/runtime.c", "tools/mynfl_pages/week.c", "tools/nfl2k5_awards/runtime.c",
        "tools/nfl2k5_history/runtime.c", "tools/nfl2k5_pass_rush_stats/runtime.c", "tools/player_card/card.c", "tools/rest_pages/awards.c",
        "tools/rest_pages/career.c", "tools/rest_pages/chart.c",
        "tools/sportscenter_look/box.c"}        # its remark: 0x23 pass attempts, 0xC7 and 0xC8 field goals tried and made (35 of 36 in a saved league)
# field: (numbers in the saved history, divided by)
PARTS = {0x04: ((7,), 1), 0x23: ((6,), 1), 0x4C: ((8,), 1), 0x40: ((9,), 1), 0x16: ((10,), 1), 0x03: ((1,), 1), 0x50: ((2,), 1), 0x3F: ((3,), 1),
         0x2E: ((12,), 1), 0x4F: ((13,), 1), 0x3E: ((14,), 1), 0x32: ((18,), 1), 0xB8: ((19,), 2), 0x17: ((20,), 1), 0x48: ((55,), 1), 0x11: ((21,), 1),
         0x0A: ((23,), 1), 0x3C: ((39,), 1), 0x41: ((42,), 1), 0xD1: ((8, 2, 13), 1), 0xD5: ((9, 3, 14), 1), 0xD6: ((9, 3, 14, 23, 39, 42), 1)}
YARDS, TOUCHDOWNS, TACKLES, SACKS, INTERCEPTIONS = 0xD1, 0xD6, 0x32, 0xB8, 0x17


def code_of(path):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)


KEPT = []


def ours():
    return {n: m for n, m in sys.modules.items() if n.split(".")[0] in ("mod_editor", "tools", "tests")}


def setUpModule():
    KEPT[:] = [list(sys.path), ours()]


def tearDownModule():
    """The benches put folders of other work in front of the search path and load mod_editor from there. Whatever test comes
    after this file in the same run must get its own tree again. (pytest runs no module cleanups, so this is a tearDown.)"""
    sys.path[:] = KEPT[0]
    for name in ours():
        del sys.modules[name]
    sys.modules.update(KEPT[1])


class Sources(unittest.TestCase):
    def test_every_reader_is_known(self):
        found = {p.relative_to(ROOT).as_posix() for d in (ROOT / "tools").iterdir() if d.is_dir() for p in d.glob("*.[ch]") if READER.search(code_of(p))}
        self.assertEqual(found - ASKS, set(), "a new page asks for season numbers: look its fields through, then add it")

    def test_nobody_takes_the_touchdowns_without_the_caught_ones(self):
        for name in sorted(ASKS):
            with self.subTest(name):
                self.assertNotRegex(code_of(ROOT / name), r"(?i)(?<!\+ )\b0xd4\b", "0xD4 leaves out receiving touchdowns, 0xD6 has all")


LOADED = {}


def setUpModule():
    LOADED.update(path=list(sys.path), modules=dict(sys.modules), memories=os.environ.get("B82_MEM"))
    os.environ["B82_MEM"] = MEMORIES                                    # the bench reads it when it is loaded


def tearDownModule():
    """The bench loads its own copies of names other tests use too (preview, build); what it brought goes with it."""
    sys.path[:] = LOADED["path"]
    os.environ.pop("B82_MEM")
    if LOADED["memories"] is not None:
        os.environ["B82_MEM"] = LOADED["memories"]
    for name, module in list(sys.modules.items()):
        place = getattr(module, "__file__", None) or "/usr/"
        if LOADED["modules"].get(name) is not module and not name.startswith("mod_editor") and not place.startswith(("/usr/", sys.prefix, str(Path.home() / ".local"))):
            del sys.modules[name]
    for name, module in LOADED["modules"].items():
        sys.modules.setdefault(name, module)


class GamesOwnTexts(unittest.TestCase):
    def test_the_letter_and_the_booth_take_all_touchdowns(self):
        """The best player's line in the results e-mail (0x27DE3B) and the number the booth speaks (0x24517F): mov edx, 0xD4 becomes 0xD6."""
        sys.path.insert(0, str(ROOT))
        from mod_editor.core import nfl2k5_menu_look as menus
        got = {va: (old, new) for name, va, old, new in menus.hooks(0x1000000) if name == "season numbers"}
        self.assertEqual(got, {va: (b"\xba\xd4\0\0\0", b"\xba\xd6\0\0\0") for va in (0x27DE3B, 0x24517F)})
        if RETAIL.exists():
            from mod_editor.core.nfl2k5_cave_oracle import XbeImage
            image = XbeImage(RETAIL.read_bytes())
            for va, (old, _) in got.items():
                self.assertEqual(bytes(image.read(va, 5)), old, hex(va))


@unittest.skipUnless(HAVE, "needs the memory of a league in week 10 and the bench that draws from it")
class MemoriesOfThisProgram(unittest.TestCase):
    """The bench lays this tree's MyCareer Hub over the memory, and the Hub calls MyCareer's program in the memory at this tree's addresses.
    With memories of an older program the call lands in the middle of an instruction and says nothing about our pages (12/27: 0x14EA10E)."""
    def test_hub_and_program_are_this_trees(self):
        sys.path.insert(0, str(ROOT))
        from mod_editor.core import nfl2k5_my_career_home as home
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        program = (BENCH / MEMORIES / "program.xbe").read_bytes()
        labels, image = home.career_labels(program), XbeImage(program)
        hub, _ = home.code_for(labels)
        advice = "take new memories from a disc with this tree's program and name their folder in MEMORIES"
        self.assertTrue(bytes(image.read(home.CONTENT_VA, len(hub))) == hub, "the program beside the memories has another MyCareer Hub: " + advice)
        page = labels["mode_handler"] & ~0xFFF
        code = bytes(image.read(page, 0x1000))
        for name in ("pre", "mid", "off"):
            with self.subTest(name):
                self.assertTrue(code in (BENCH / MEMORIES / f"{name}.bin").read_bytes(), "not a memory of the program beside it: " + advice)


@unittest.skipUnless(HAVE, "needs the memory of a league in week 10 and the bench that draws from it")
class WeekTen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(BENCH))
        # The bench's tools read their own command line when they are loaded (some only at the first card), not the test starter's.
        cls.addClassCleanup(setattr, sys, "argv", sys.argv)
        sys.argv = sys.argv[:1]
        import seasonbench
        cls.bench = seasonbench
        cls.game = seasonbench.league()

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(BENCH))

    def truth(self, player, field, game=None, ago=0):
        """The sum of the parts, from the words of his history alone; ago = seasons back."""
        g, (parts, share) = game or self.game, PARTS[field]
        at, years, total = g.u32(player + 0x2C), (g.u32(player + 0x24) >> 8 & 31) - ago, 0
        while at:
            w, = struct.unpack("<I", g.peek(at, 4))
            if not w & 0x30000000 and w >> 23 & 31 == years and w >> 16 & 127 in parts:
                total += struct.unpack("<h", struct.pack("<H", w & 0xFFFF))[0]
            if w >> 31:
                break
            at += 4
        return total / share

    def test_the_games_reader_is_the_sum_of_the_parts(self):
        wrong, some = [], {}
        for player in self.bench.players(self.game):
            for field in PARTS:
                got, want = self.bench.ask(self.game, player, field), self.truth(player, field)
                some[field] = some.get(field, 0) + bool(want)
                if abs(got - want) > .01:
                    wrong.append((self.bench.name(self.game, player), hex(field), got, want))
        self.assertEqual(wrong[:10], [], f"{len(wrong)} wrong")
        self.assertEqual([hex(f) for f in (YARDS, TOUCHDOWNS, TACKLES, SACKS, INTERCEPTIONS) if some[f] < 50], [], "the league has numbers to compare")

    def number(self, player, field):
        v = self.truth(player, field)
        return f"{int(v)}.5" if v % 1 else str(int(v))

    PASSING = ((0x4C, "YARDS"), (0x40, "TOUCHDOWNS"), (0x04, "COMPLETIONS"), (0x16, "INTERCEPTIONS"))
    RUNNING = ((0x50, "RUSHING YARDS"), (TOUCHDOWNS, "TOUCHDOWNS"), (0x03, "CARRIES"), (0x4F, "RECEIVING YARDS"))

    def men(self, memory, ago):
        """{part: name} of the 49ers: a quarterback and a running back with numbers in the season played, and a quarterback without any.
        Who plays and who is hurt differs from league to league, so the memory says it, not this file."""
        game, found = self.bench.flow(memory, glyphs=False), {}
        team = next(t for t in (game.u32(0xE5786C + 4 * i) for i in range(32)) if game.text(game.u32(t + 0x108)).upper() == "SF")
        squad = [game.u32(team + 4 * k) for k in range(game.peek(team + 0x11C, 1)[0])]
        names = [self.bench.name(game, p) for p in squad]
        for player, name in zip(squad, names):
            position = game.peek(player + 0x35, 1)[0]
            if position not in (0, 7) or names.count(name) > 1:              # the bench finds him by his last name
                continue
            values = [self.truth(player, field, game, ago) for field, _ in (self.RUNNING if position else self.PASSING)]
            if values[0] > 0:
                found.setdefault("runner" if position else "passer", name)
            elif not position and not any(values):
                found.setdefault("passer without numbers", name)
        return found

    @unittest.skipUnless((BENCH / MEMORIES / "off.bin").exists(), "needs the memory of a league right after its season")
    def test_mycareer_hub_in_the_season_and_in_the_offseason(self):
        """In the offseason the league counts the next year already and this season's numbers are empty: the page stays with the season played,
        2026. Only a man without any number in it (a reserve who never played, a new man) reads the coming one, 2027, and zeros."""
        for memory, ago in (("mid", 0), ("off", 1)):
            men = self.men(memory, ago)
            self.assertEqual(set(men), {"runner", "passer", "passer without numbers"}, f"{memory}: this league's 49ers have no such man")
            for part, who in men.items():
                game, player, words = self.bench.career_home(memory, who)
                with self.subTest(memory, part=part, who=who):
                    year = "2027 SEASON" if ago and part == "passer without numbers" else "2026 SEASON"
                    self.assertEqual([w for w in words if re.fullmatch(r"\d{4} SEASON", w)], [year])
                    box = words[words.index(year) + 1:words.index("GOALS")]
                    for field, word in self.RUNNING if part == "runner" else self.PASSING:
                        value = self.truth(player, field, game, ago)
                        shown = str(int(value)) if field != 0x04 else f"{int(value)}/{int(self.truth(player, 0x23, game, ago))}"      # completions/attempts
                        word = word[:-1] if value == 1 and field != 0x04 else word           # one of a kind: 1 INTERCEPTION
                        self.assertEqual(shown, box[box.index(word) - 1], word)

    def test_depth_chart_cards(self):
        """The line under his name, or that he has none. Four clubs whole and a fifth of the places of the others; NFL2K5_ALL_CARDS=1 takes
        every place of all 32 (half an hour on a busy machine; done for this version: all right)."""
        cards = shown = 0
        for player, position, words in self.bench.depth_cards(bool(os.environ.get("NFL2K5_ALL_CARDS"))):
            pair = ((YARDS, "YARDS"), (TOUCHDOWNS, "TOUCHDOWNS")) if position in (0, 3, 7, 8, 9) else ((TACKLES, "TACKLES"), (INTERCEPTIONS, "INTERCEPTIONS")) \
                if position in (4, 5, 6) else ((TACKLES, "TACKLES"), (SACKS, "SACKS")) if position in (10, 11, 15, 16) else ()
            if not pair or self.game.u32(player + 0x20) >> 31:       # an injured man's line names the injury
                continue
            cards += 1
            line = "   ".join(f"{self.number(player, f)} {w if self.truth(player, f) != 1 else w[:-1]}" for f, w in pair)
            some = any(self.truth(player, f) for f, _ in pair)
            shown += some
            with self.subTest(self.bench.name(self.game, player), position=position):
                self.assertIn(line if some else "NO STATS YET", words)
        self.assertGreater(shown, 150)
        self.assertGreater(cards, shown)

    @unittest.skipUnless((BENCH / "fantasybench.py").exists(), "needs the bench of FANTASY LEADERS")
    def test_fantasy_leaders(self):
        """Every row in the picture of QB, RB, WR and TE: the numbers beside his name (the page adds them up itself, it does not ask the reader)."""
        import fantasybench
        men = {}
        for p in self.bench.players(self.game):
            men.setdefault(self.game.text(self.game.u32(p + 0x10)) + " " + self.bench.name(self.game, p), []).append(p)
        passing, rushing, catching = (0x4C, 0x40, 0x16), (0x50, 0x3F), (0x2E, 0x4F, 0x3E)
        columns, rows = {"QB": passing + rushing, "RB": rushing + catching, "WR": catching + rushing, "TE": catching + rushing}, 0
        for tab, words in fantasybench.tabs(ROOT):
            for i, word in enumerate(words) if tab in columns else ():
                if word not in men or len(men[word]) != 1:
                    continue
                rows += 1
                shown = words[i + 4:i + 4 + len(columns[tab])]             # behind points, games and average
                with self.subTest(tab, who=word):
                    self.assertEqual([0 if w == "-" else int(w.replace(",", "")) for w in shown], [int(self.truth(men[word][0], f)) for f in columns[tab]])
        self.assertGreater(rows, 30)


@unittest.skipUnless(HAVE and (BENCH / "newman.py").exists(), "the drawing bench is not here")
class NewPlayer(unittest.TestCase):
    """A new player chooses his team before a league exists: the league's own table of teams is still empty then."""
    def test_he_sees_all_teams_with_their_players_and_no_record(self):
        sys.path.insert(0, str(BENCH))
        import newman
        page = newman.before("team_menu", glyphs=False)
        words = [w[2] for w in page.show() if isinstance(w[2], str)]
        self.assertIn("NO TEAM CHOSEN YET", words)
        self.assertFalse([w for w in words if "SEASON" in w.upper() or "RELEASE" in w.upper()])
        newman.cur(page, 0)
        page.press(newman.A)                                            # Choose team
        self.assertEqual(page.descriptor(), newman.NAMES["club_menu"])
        sides = set()
        for i in range(32):
            newman.cur(page, i)
            words = [w[2] for w in page.show() if isinstance(w[2], str)]
            with self.subTest(i):
                self.assertTrue([w for w in words if "ROOM FOR YOU" in w or "CUT FOR YOU" in w])
                self.assertIn("YOU", words)
                self.assertFalse([w for w in words if "RECORD" in w])
                self.assertFalse(page.faults or page.end)
            sides.add(tuple(words))
        self.assertEqual(len(sides), 32)
        page.press(newman.A)
        self.assertEqual((page.descriptor(), page.S(2684)), (newman.NAMES["team_menu"], 31))
        self.assertNotIn("NO TEAM CHOSEN YET", [w[2] for w in page.show()])


if __name__ == "__main__":
    unittest.main()
