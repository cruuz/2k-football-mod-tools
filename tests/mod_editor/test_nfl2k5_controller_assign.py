"""Controller Assign: installing, places, the stored program. No console."""
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_controller_assign as assign
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe")
RATINGS = (0x1506600, 0x1506620, 0x1506640)


def owners():
    """The place in the common list, also before the branch that adds it is in."""
    have = space.LATE_OWNERS
    return have if assign.OWNER in have else have[:-2] + (assign.OWNER,) + have[-2:]


class Module(unittest.TestCase):
    def test_off_is_the_same_file(self):
        self.assertEqual((b"anything", {"state": "off", "changed": False}), assign.apply(b"anything"))

    @needs_elf32
    def test_stored_program_is_the_source(self):
        run = subprocess.run([sys.executable, str(ROOT / "tools/controller_assign/make.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(0, run.returncode, run.stderr[-600:])

    @unittest.skipUnless(shutil.which("gcc"), "needs gcc")
    def test_orange_clubs_stay_orange(self):
        """The page darkens the scorebar's light reds, which read as pink on a large surface. It took the orange of the Bears, Bengals
        and Browns (and the second colour of the Broncos and Dolphins) for a light red too: red here, orange on all other pages."""
        colours = (ROOT / "tools/menu_look/bar_colors.h").read_text()
        rows = {int(n): [int(c, 16) for c in pair] for n, *pair in
                re.findall(r"\[ ?(\d+)\] = \{(0x\w+), 0x\w+, (0x\w+|0),", colours)}
        shown = sorted({c for pair in rows.values() for c in pair if c})
        bodies = []
        for name in ("assign.c", "pieces.h"):                # Controller Assign's own and Team Select's
            source = (ROOT / "tools/controller_assign" / name).read_text()
            bodies.append(source[source.index("static U clean"):source.index("// The pad: half")])
        self.assertEqual(*bodies)                            # a club has one colour on both pages
        body = bodies[0]
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            (place / "t.c").write_text("#include <stdio.h>\ntypedef unsigned U;\n" + body + "int main(void) {\n" + "".join(
                f'  printf("%x ", clean({c:#x}));\n' for c in shown) + "  return 0;\n}\n")
            subprocess.run(["gcc", "-o", str(place / "t"), str(place / "t.c")], check=True)
            out = subprocess.run([str(place / "t")], capture_output=True, text=True, check=True).stdout.split()
        page = dict(zip(shown, (int(c, 16) for c in out)))
        for club in (5, 6, 30):                              # Bears, Bengals, Browns
            self.assertEqual(rows[club][0], page[rows[club][0]], hex(rows[club][0]))
        for club in (8, 14):                                 # Broncos, Dolphins as the visitor who changes
            self.assertEqual(rows[club][1], page[rows[club][1]], hex(rows[club][1]))
        for c, seen in page.items():                         # red, green and blue keep their order; reds are still darkened
            order = lambda v: sorted(range(3), key=lambda i: v >> 8 * i & 255)
            if max(c >> 8 * i & 255 for i in range(3)) - min(c >> 8 * i & 255 for i in range(3)) > 60:
                self.assertEqual(order(c)[-1], order(seen)[-1], hex(c))
        self.assertEqual(0xFFDF1316, page[rows[25][0]])      # 49ers
        self.assertEqual(0xFFDE1526, page[rows[3][1]])       # Bills, second colour

    @unittest.skipUnless(shutil.which("gcc"), "needs gcc")
    def test_a_moments_teams_have_the_season_of_the_game(self):
        """January and February belong to the season before; another way to the page keeps the disc's own years."""
        source = (ROOT / "tools/controller_assign/assign.c").read_text()
        body = source[source.index("static U season_of"):source.index("static void club_panel")]
        self.assertEqual(1, body.count("(Text)V(CHOSEN + 0xc)"))
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            (place / "t.c").write_text("""#include <stdio.h>
typedef unsigned U; typedef __CHAR16_TYPE__ W; typedef const W *Text; static Text date;
""" + body.replace("(Text)V(CHOSEN + 0xc)", "date") + """
static void name(const W *from, U season) {
  W b[40]; int i = 0;
  do b[i] = from[i]; while (from[i++]);
  of_season(b, season);
  for (i = 0; b[i]; i++) putchar(b[i]);
  putchar(';');
}
int main(void) {
  static const Text dates[] = {u"December 19, 2010", u"January 10, 1982", u"February 3, 2008", u"June 1, 1990", u"October 2, 1983", u""};
  U m[66] = {0};
  m[64] = 5; m[8] = 0x529d48;
  for (int i = 0; i < 6; i++) { date = dates[i]; printf("%u ", season_of(m)); }
  date = dates[0];
  m[8] = 0x515660; printf("%u ", season_of(m));
  m[64] = 0; printf("%u ", season_of(m));
  m[64] = 5; m[8] = 0x529d48; date = 0; printf("%u;", season_of(m));
  name(u"CHARGERS '80", 1981); name(u"49ERS '99", 2003); name(u"BEARS", 1985); name(u"X'", 1985);
}
""")
            subprocess.run(["gcc", "-o", str(place / "t"), str(place / "t.c")], check=True)
            self.assertEqual("2010 1981 2007 1990 1983 0 0 0 0;CHARGERS '81;49ERS '03;BEARS;X';",
                             subprocess.run([str(place / "t")], capture_output=True, text=True).stdout)

    def test_program_moves_and_holds_the_discs_ratings(self):
        a, b = assign.program(0x1564000, 0x14FE000, RATINGS), assign.program(0x1574000, 0x14FF000, RATINGS)
        self.assertEqual((assign.CODE_SIZE,) * 2, (len(a), len(b)))
        self.assertNotEqual(a, b)
        self.assertEqual(RATINGS, struct.unpack_from("<3I", a, assign.LABELS["rating_calls"]))


@unittest.skipUnless(RETAIL.exists(), "the game's own files are absent")
class Game(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        cls.plain = RETAIL.read_bytes()
        cls.wide, _ = widescreen.apply(cls.plain, widescreen.DEFAULT_ASPECT)

    def setUp(self):
        for patch in (mock.patch.object(space, "LATE_OWNERS", owners()),
                      mock.patch.object(assign.team_ratings, "allocations", return_value={"code": 1}),
                      mock.patch.object(assign.team_ratings, "entrypoints", return_value=RATINGS)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_games_places(self):
        image = XbeImage(self.plain)
        read = lambda va: struct.unpack("<I", image.read(va, 4))[0]
        for name, va, old, new in assign.hooks(0x1577000):
            self.assertEqual((old, 4), (image.read(va, 4), len(new)), name)
        # each page's own list of actions: messages 7 and 8 are what drew the old page, one action each, and no 9
        for page, places in assign.PAGES.items():
            found, row = [], read(page + 4)
            while read(row):
                if read(row) in (7, 8, 9):
                    action = read(row + 4)
                    self.assertEqual((1, 0), (read(action), read(action + 0x24)))
                    found.append(action + 4)
                row += 8
            self.assertEqual(list(places), found)

    def test_only_128_mb_and_wide(self):
        self.assertEqual("retail", assign.status(self.plain))
        for payload, memory, reason in ((self.plain, 128, "128 MB"), (self.wide, 64, "128 MB"),
                                        (space.apply(self.plain, assign.REQUESTS, scaleout=True)[0], 128, "16:9")):
            with self.assertRaisesRegex(ValueError, reason):
                assign.apply(payload, enabled=True, memory_mb=memory)

    def test_without_the_modern_ratings_the_page_prints_the_games_own(self):
        """Modern team ratings are an option (and go off with the one-pool positions): the page then asks the game's own three
        functions. It used to stop the build at its end, "Display ratings are not allocated" (a2468, 12/25)."""
        self.doCleanups()
        with mock.patch.object(space, "LATE_OWNERS", owners()):
            room, _ = space.apply(self.wide, assign.REQUESTS, scaleout=True)
            self.assertEqual({}, assign.team_ratings.allocations(room))
            on, _ = assign.apply(room, enabled=True)
            self.assertEqual("applied", assign.status(on))
            self.assertEqual((0xC4830, 0xC4860, 0xC48A0),
                             struct.unpack("<3I", XbeImage(on).read(assign._where(on)[0] + assign.LABELS["rating_calls"], 12)))

    def test_on_again_and_broken(self):
        room, _ = space.apply(self.wide, assign.REQUESTS, scaleout=True)
        on, _ = assign.apply(room, enabled=True)
        self.assertEqual("applied", assign.status(on))
        self.assertEqual(on, assign.apply(on, enabled=True)[0])
        image, base = XbeImage(on), assign._where(on)[0]
        for page in assign.PAGES:
            self.assertEqual(base + assign.LABELS["assign_page"], struct.unpack("<I", image.read(page + 8, 4))[0])
        broken = bytearray(on)
        broken[image.offset(base + 5000, 1)] ^= 1
        self.assertEqual("foreign", assign.status(bytes(broken)))
        with mock.patch.object(assign.team_ratings, "entrypoints", return_value=(1, 2, 3)):       # other numbers than the disc prints
            self.assertEqual("foreign", assign.status(on))

    def test_with_the_last_plain_pages(self):
        from mod_editor.core import nfl2k5_rest_pages as rest
        both, _ = space.apply(self.wide, rest.REQUESTS + assign.REQUESTS, scaleout=True)
        for order in ((rest, assign), (assign, rest)):
            out = both
            for module in order:
                out, _ = module.apply(out, enabled=True)
            self.assertEqual(("applied", "applied"), (rest.status(out), assign.status(out)))


if __name__ == "__main__":
    unittest.main()
