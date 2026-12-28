"""A big trade in words (running game, 12/26: three players and three picks a side). TRANSACTIONS squeezed the whole sentence into one
line, cut it after 255 letters and blew the club's mark up over the row; the offer box printed three picks of next year into each other.
The game's own table and sentences on the real save, the page's program compiled from source."""
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

HERE = Path(__file__).resolve().parents[2]
TOOLS = HERE / "tools/mynfl_pages"
TRANSACTIONS, MOVES = 0x5623C0, 0xE3F070
SENTENCE = 0xCC2688
AGREED, RETIRED, RESIGNED, SIGNED, TRADE, WAIVED, ENDED, RESERVE = 1, 2, 5, 3, 7, 8, 9, 12


def _load(name):
    sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    view = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(view)
    return view


def lines(log):
    """[(words, left, right, top, bottom)] of a picture, in its own units (640 x 448)."""
    out, word = [], None
    for e in log:
        if e[0] == "word":
            word = e[1]
        elif e[0] == "glyphs" and e[2] and word is not None:
            xs, ys = [v[0] for v in e[2]], [v[1] for v in e[2]]
            out.append((word, min(xs), max(xs), min(ys), max(ys)))
            word = None
    return out


@needs_elf32
class LongTrades(unittest.TestCase):
    def test_every_move_stands_there_in_full_and_a_tall_row_is_only_as_tall_as_its_words(self):
        try:
            m = _load("view_progress").Progress("SF")
        except (FileNotFoundError, ImportError) as exc:
            raise unittest.SkipTest(f"private game data is not here: {exc}")
        m.trap(0xEF940, lambda: 112)               # the row's height as the game measures it with its old letters: seven lines, for every row
        me, other = m.club, m.team(3)

        def word(at):
            s = ""
            while c := int.from_bytes(m.uc.mem_read(at, 2), "little"):
                s, at = s + chr(c), at + 2
            return s

        def men(club):
            found = [p for i in range(50) if (p := m.get(club + 4 * i)) > 0x100000]
            return sorted(found, key=lambda p: (-len(word(m.get(p + 0x10)) + word(m.get(p + 0x14))), p))
        mine, theirs = men(me), men(other)

        def trade(n, picks):
            return [(TRADE, p, me, 0) for p in mine[:n]] + [(TRADE, 0, me, r) for r in picks] + \
                   [(TRADE, p, other, 0) for p in theirs[:n]] + [(TRADE, 0, other, r) for r in picks]
        long = trade(3, (5, 6, 7))
        moves = [[(AGREED, mine[5], me, 0)], [(WAIVED, mine[6], me, 0)], trade(1, ()), long, [(SIGNED, mine[7], me, 0)], [(RESERVE, mine[8], me, 0)],
                 [(ENDED, mine[9], me, 0)], [(RETIRED, mine[10], me, 0)], long, [(WAIVED, mine[11], me, 0)], [(RESIGNED, mine[12], me, 0)], trade(2, (1,))]
        rows = [(kind | r << 5 | (i == len(g) - 1) << 31, man, club) for g in moves for i, (kind, man, club, r) in enumerate(g)]
        m.uc.mem_write(MOVES, bytes(7200))
        m.uc.mem_write(MOVES, b"".join(struct.pack("<3I", *r) for r in rows))
        m.put(MOVES - 4, len(rows))
        m.open(TRANSACTIONS)
        n = m.get(m.table + 0xA4)
        self.assertEqual(n, len(moves))
        said = []
        for row in range(n):
            m.call(0x3690D0, ecx=m.get(m.table + 0x64), edx=m.get(m.table + 0x68), args=(row,))
            said.append(word(SENTENCE).upper())
        self.assertGreater(max(map(len, said)), 330)
        seen = set()
        for cursor in range(n):
            m.put(m.table + 0xBC, cursor)
            for _ in range(3):
                m.draw("table_step", budget=60_000_000)
            page = lines(m.log)
            head = next(i for i, l in enumerate(page) if l[0] == "TRANSACTION")
            left, shown, high = page[head][1], [], None
            for w, x0, x1, y0, y1 in page[head + 1:]:
                if abs(x0 - left) > 3:
                    break
                self.assertLess(x1, 606, w)
                self.assertLess(y1, 390, w)
                if shown:
                    self.assertGreater(y0, shown[-1][1] - 1, w)          # under the line before
                shown.append((w, y1))
            text, first = " ".join(w for w, _ in shown), None
            for i in range(n):                      # the picture is a run of whole sentences, the lit one among them
                for j in range(i + 1, n + 1):
                    if " ".join(said[i:j]) == text:
                        first = (i, j)
            self.assertIsNotNone(first, (cursor, text))
            self.assertTrue(first[0] <= cursor < first[1], (first, cursor))
            seen |= set(range(*first))
            self.assertGreaterEqual(first[1] - first[0], 3, "a tall row leaves the others their usual height")
        self.assertEqual(seen, set(range(n)))

    def test_three_picks_of_next_year_stand_apart_in_the_offer(self):
        try:
            m = _load("view_hubs").Hubs()
        except (FileNotFoundError, ImportError) as exc:
            raise unittest.SkipTest(f"private game data is not here: {exc}")
        m.offer_box()
        record, area = 0xE3C27C, m.alloc(16)
        m.uc.mem_write(area, struct.pack("<4f", 96, 510, 1610, 806))
        men = [m.roster(m.team(k))[:3] for k in (0, 14)]
        for side, club, three in ((8, m.club, men[0]), (0x20, m.team(14), men[1])):
            for i, value in enumerate((club, *three)):
                m.put(record + side + 4 * i, value)
        for phase in (8, 3):                        # in the season; in the offseason this year's picks have a number
            m.put(0xE576A4, phase)
            for words, picks in ((("NEXT R7", "NEXT R6", "NEXT R5"), (0x1007, 0x1006, 0x1005)),
                                 (("ROUND 4", "NEXT R1", "ROUND 7") if phase == 8 else ("R4, PICK 32", "NEXT R1", "R7, PICK 30"), (4 | 31 << 6, 0x1001, 7 | 29 << 6))):
                for side in (8, 0x20):
                    m.uc.mem_write(record + side + 16, struct.pack("<3H", *picks))
                m.log.clear()
                m.call(m.labels["trade_offer"], args=(area, m.team(14)), budget=60_000_000)
                shown = [l for l in lines(m.log) if l[0] in words]
                with self.subTest(phase=phase, words=words):
                    self.assertEqual([l[0] for l in shown], list(words) * 2)
                    for k in (0, 1, 3, 4):
                        self.assertGreater(shown[k + 1][1] - shown[k][2], 3)       # 8 units of the page


if __name__ == "__main__":
    unittest.main()
