"""Fantasy Leaders: the stored program, the table of the real seasons, the row on ESPN.com with and without Team History. No console."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_fantasy_leaders as fantasy
from mod_editor.core import nfl2k5_history_screen as history
from mod_editor.core import nfl2k5_menu_areas as areas
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe")


def rows(payload):
    """The names of ESPN.com's rows in their order."""
    image = XbeImage(payload)
    word = lambda va: struct.unpack("<I", image.read(va, 4))[0]
    at, out = word(fantasy.ROWS_WORD), []
    while word(at) != 3:
        name = image.read(word(at + 4), 64).decode("utf-16le")
        out.append(name.split("\0")[0])
        at += fantasy.ROW
    return out


class Files(unittest.TestCase):
    @unittest.skipUnless(shutil.which("gcc"), "needs gcc")
    def test_points_of_a_game(self):
        """tools/fantasy_leaders/points.h, the one place of the scoring, as another page would call it."""
        text = """#include <stdio.h>
typedef unsigned U; typedef unsigned short W;
static W *put_number(W *at, int n) { if (n > 9) at = put_number(at, n / 10); *at++ = '0' + n % 10; return at; }
#include "%s"
static void line(const int (*n)[2], int count, U kicker) {
  int sum = 0; W b[16], *e; for (int i = 0; i < count; i++) sum += ppr_points(n[i][0], n[i][1], kicker);
  e = ppr_text(b, sum); for (W *c = b; c < e; c++) putchar(*c); putchar(' ');
}
int main(void) {
  static const int back[][2] = {{2, 87}, {3, 1}, {12, 6}, {13, 48}, {72, 1}, {5, 1}, {61, 9}}, passer[][2] = {{8, 301}, {9, 3}, {10, 2}, {2, 11}},
    kicker[][2] = {{25, 3}, {63, 1}, {65, 1}, {67, 1}, {2, 90}}, bad[][2] = {{10, 1}, {8, 3}};
  line(back, 7, 0); line(passer, 4, 0); line(kicker, 5, 1); line(bad, 2, 0); return 0;
}""".replace("%s", str(ROOT / "tools/fantasy_leaders/points.h"))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.c").write_text(text)
            subprocess.run(["gcc", "-o", f"{folder}/a", f"{folder}/a.c"], check=True)
            out = subprocess.run([f"{folder}/a"], capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(["25.5", "21.1", "15.0", "-1.9"], out)

    @unittest.skipUnless(shutil.which("gcc"), "needs gcc")
    def test_after_the_super_bowl(self):
        """The game counts a new season right after the Super Bowl. Until the preseason Fantasy Leaders keeps the finished one and the
        menus' strip shows the Super Bowl, not week 1 of last September. Both functions as they stand in their source."""
        take = lambda text, first, last: text[text.index(first):text.index(last, text.index(first))]
        page = (ROOT / "tools/fantasy_leaders/fantasy.c").read_text()
        strip = (ROOT / "tools/league_ticker/ticker.c").read_text()
        text = """#include <stdio.h>
typedef unsigned U; typedef unsigned short W;
static U memory[64][2], used;
static U *word(U a) { for (U i = 0; i < used; i++) if (memory[i][0] == a) return &memory[i][1]; memory[used][0] = a; return &memory[used++][1]; }
#define V(a) (*word(a))
#define B(a) V(a)
#define PPR_COUNT_ONLY
#include "%s"
enum {K = 5};
%s
%s
#define STAGE V(0xe576a4)
#define LAST 18u
#define NONE 0xffffffffu
#define WEEK V(0xe576b4)
static U done[22];
static U played(U w, U g) { return g == 1 && done[w]; }
%s
int main(void) {                                   // a man in his 4th season: 2026 with 100 yards, the new one with 30
  U man = 0x1000, at = 0x2000;
  V(0xb72918) = 0x3000; V(0x3044) = at; V(0x3040) = 2; V(man + 0x2c) = at; V(0x3204ad) = 2037;
  V(at) = 4u << 23 | 2 << 16 | 100; V(at + 4) = 1u << 31 | 5 << 23 | 2 << 16 | 30;
  for (U w = 0; w < 22; w++) done[w] = 1;
  static const U when[][4] = {{8, 0, 4, 17}, {9, 0, 4, 17}, {1, 1, 5, 0}, {6, 1, 5, 0}, {7, 1, 5, 0}, {8, 1, 5, 2}};
  for (U i = 0; i < 6; i++) {
    V(0xe576a4) = when[i][0]; V(0xe576b8) = when[i][1]; V(man + 0x25) = when[i][2]; WEEK = when[i][3];
    if (when[i][0] == 7) for (U w = 0; w < 22; w++) done[w] = 0;
    if (when[i][0] == 8 && when[i][1]) done[0] = done[1] = 1;
    printf("%%u %%d %%d ", this_year(), season_line(man, 1, 0) / 50, (int)scores_week());
  }
  return 0;
}""" % (ROOT / "tools/fantasy_leaders/points.h", take(page, "static U season_over", "static const unsigned char *real_row"),
                take(page, "static U this_year", "\n"), take(strip, "static U scores_week", "static U person"))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.c").write_text(text)
            subprocess.run(["gcc", "-o", f"{folder}/a", f"{folder}/a.c"], check=True)
            out = subprocess.run([f"{folder}/a"], capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual("2026 10 17 2026 10 17 2026 10 21 2026 10 21 2027 3 -1 2027 3 1".split(), out)

    @unittest.skipUnless(shutil.which("gcc"), "needs gcc")
    def test_the_longest_words_of_the_season_line_fit(self):
        """In 2028 the line of the newest real season says 2026 TO 2027 ARE NOT KEPT; MyCareer's playoffs say MYCAREER, REGULAR SEASON."""
        take = lambda text, first, last: text[text.index(first):text.index(last, text.index(first))]
        page = (ROOT / "tools/fantasy_leaders/fantasy.c").read_text()
        text = """#include <stdio.h>
typedef unsigned U; typedef unsigned short W; typedef const W *Text;
enum {QUIET, NORMAL, LEFT, RIGHT};
static struct {U year;} fan; static U now, stage, mine; static float x, y, x1;
static U this_year(void) { return now; }
static U career(void) { return mine; }
static U league_week(void) { return 17; }
__attribute__((noinline)) W *put(W *at, Text s) { while (*s) *at++ = *s++; *at = 0; return at; }
__attribute__((noinline)) W *put_number(W *at, int n) { if (n >= 10) at = put_number(at, n / 10); *at++ = '0' + n %% 10; *at = 0; return at; }
static W *week_put(W *at, U w) { return put_number(put(at, u"WEEK "), w + 1); }
static void text(float a, float b, Text s, int h, int r, int c, int side) { while (*s) putchar(*s++); putchar('\\n'); }
static void line(U year) {
%s
%s}
int main(void) {
  fan.year = 1; now = 2028; line(2025); now = 2027; line(2025);
  fan.year = 0; mine = 1; for (stage = 6; stage < 10; stage++) line(2028);
  return 0;
}""" % (take(page, "  W s[64], fact[", "\n"), take(page, "  if (fan.year == 1 && this_year()", "  } else {                                   // a red line") + "}\n")
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.c").write_text(text)
            if subprocess.run(["gcc", "-fsanitize=address", "-fshort-wchar", "-w", "-o", f"{folder}/a", f"{folder}/a.c"], capture_output=True).returncode:
                self.skipTest("this gcc has no address checker")
            run = subprocess.run([f"{folder}/a"], capture_output=True, text=True)
        self.assertEqual(0, run.returncode, run.stderr[:600])
        self.assertEqual(["2026 TO 2027 ARE NOT KEPT", "2026 IS NOT KEPT", "MYCAREER, OFFSEASON", "MYCAREER, PRESEASON", "MYCAREER, WEEK 18",
                          "MYCAREER, REGULAR SEASON"], run.stdout.splitlines())

    def test_off_is_the_same_file(self):
        self.assertEqual((b"anything", {"state": "off", "changed": False}), fantasy.apply(b"anything"))

    @needs_elf32
    def test_stored_program_is_the_source(self):
        run = subprocess.run([sys.executable, str(ROOT / "tools/fantasy_leaders/make.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(0, run.returncode, run.stderr[-600:])

    def test_the_real_seasons(self):
        raw, note = fantasy.YEARS.read_bytes(), json.loads(fantasy.YEARS.with_suffix(".json").read_text())
        self.assertEqual({fantasy.YEARS_SHA256}, {hashlib.sha256(raw).hexdigest(), note["sha256"]})
        years, newest, others = struct.unpack_from("<3H", raw)
        self.assertEqual((27, 2025), (years, newest))
        self.assertEqual([str(y) for y in range(2025, 1998, -1)], list(note["sources"]))
        names = raw[6 + years * 1800 + others * 6:].split(b"\0")
        for year in range(years):
            for first, count in ((0, 40), (40, 40), (80, 40), (120, 40), (160, 20)):
                line = [struct.unpack_from("<2H", raw, 6 + year * 1800 + 10 * (first + i)) for i in range(count)]
                self.assertEqual([p for _who, p in line], sorted((p for _who, p in line), reverse=True))
                self.assertTrue(all(names[who & 2047] for who, _p in line))
        who, points = struct.unpack_from("<2H", raw, 6 + 19 * 1800 + 400)              # 2006, the first back
        self.assertEqual((b"LaDainian Tomlinson", 481.1), (names[who & 2047], points / 50))


@unittest.skipUnless(RETAIL.exists(), "the game's own files are absent")
class Game(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        cls.plain = RETAIL.read_bytes()
        wide, _ = widescreen.apply(cls.plain, widescreen.DEFAULT_ASPECT)
        cls.wide = wide
        cls.room, _ = space.apply(wide, history.REQUESTS + fantasy.REQUESTS, scaleout=True)

    def test_only_128_mb_and_wide(self):
        for payload, memory, reason in ((self.plain, 128, "128 MB"), (self.wide, 64, "128 MB"),
                                        (space.apply(self.plain, fantasy.REQUESTS, scaleout=True)[0], 128, "16:9")):
            with self.assertRaisesRegex(ValueError, reason):
                fantasy.apply(payload, enabled=True, memory_mb=memory)

    def test_without_team_history(self):
        self.assertEqual("retail", fantasy.status(self.room))
        on, _ = fantasy.apply(self.room, enabled=True)
        self.assertEqual("applied", fantasy.status(on))
        self.assertEqual(on, fantasy.apply(on, enabled=True)[0])
        before, after = rows(self.room), rows(on)
        self.assertEqual("Statistics", before[3])
        self.assertEqual(before[:4] + ["Fantasy Leaders"] + before[4:], after)
        self.assertEqual("retail", history.status(on))

    def test_with_team_history(self):
        with_history, _ = history.install(self.room)
        on, _ = fantasy.apply(with_history, enabled=True)
        self.assertEqual(("applied", "applied"), (history.status(on), fantasy.status(on)))
        self.assertEqual(rows(with_history)[:4] + ["Fantasy Leaders"] + rows(with_history)[4:], rows(on))
        self.assertEqual("Team History", rows(on)[-1])
        self.assertEqual(on, history.install(on)[0])
        one, two = XbeImage(with_history), XbeImage(on)                               # the card's game log finds its record
        word = lambda image: struct.unpack("<I", image.read(fantasy.ROWS_WORD, 4))[0]
        self.assertEqual(one.read(word(one) - 16, 16), two.read(word(two) - 16, 16))
        self.assertEqual((word(two) - 16) >> 12, word(two) >> 12)
        self.assertEqual(word(one), struct.unpack("<I", XbeImage(areas.underlying_view(on)).read(fantasy.ROWS_WORD, 4))[0])

    def test_broken_or_foreign(self):
        on, _ = fantasy.apply(self.room, enabled=True)
        code, _data, table = fantasy._where(on)
        for va in (code + 5000, table + 3000, fantasy.ROWS_WORD):
            broken = bytearray(on)
            broken[XbeImage(on).offset(va, 1)] ^= 1
            self.assertEqual("foreign", fantasy.status(bytes(broken)), hex(va))
        other = bytearray(self.room)
        struct.pack_into("<I", other, XbeImage(self.room).offset(fantasy.ROWS_WORD, 4), 0x561910)
        self.assertEqual("foreign", fantasy.status(bytes(other)))


if __name__ == "__main__":
    unittest.main()
