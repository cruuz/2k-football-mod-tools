"""Player Progress and Preparation Results in the menus' look: every number is the old page's own answer, and nothing in the
league changes by looking. Runs the program compiled from source against the game's own table and the real save."""
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

HERE = Path(__file__).resolve().parents[2]
TOOLS = HERE / "tools/mynfl_pages"


def _view():
    sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location("view_progress", TOOLS / "view_progress.py")
    view = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(view)
    return view


@needs_elf32
class ProgressPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.v = _view()
            cls.p = cls.v.Progress("SF")
        except (FileNotFoundError, ImportError) as exc:
            raise unittest.SkipTest(f"private game data is not here: {exc}")

    def club(self, i):
        p = self.p
        p.club = p.team(i)
        for va in (0xE576CC, 0xE3C0A0):
            p.put(va, p.club)
        for k in range(32):
            p.put(0xE5775C + 4 * k, int(k == i))

    def answers(self, i):
        """What the old page says about the man of this row: [before], [now]."""
        p = self.p
        at, man = p.get(p.table + 0xBC), p.men()[i]
        p.put(p.table + 0xBC, i)
        hurt = bytes(p.uc.mem_read(man, 0x54))
        injury = struct.unpack_from("<I", hurt, 0x28)[0] & 0x3FF
        whole = hurt[:0x28] + struct.pack("<I", struct.unpack_from("<I", hurt, 0x28)[0] - injury) + hurt[0x2C:]     # ours asks as if he was healthy
        p.uc.mem_write(man, whole)

        def ask(what, k):
            value = p.call(0x365B20, ecx=p.menu, args=(what, k, 0), budget=100_000_000) & 0xFF
            p.uc.mem_write(man, whole)                   # the old page itself loses a point at the ends of the scale
            return value
        was, now = [ask(0, k) for k in range(27)], [ask(1, k) for k in range(27)]
        p.put(p.table + 0xBC, at)
        rookie = not p.get(man + 0x24) >> 8 & 31 and not now[0]
        healthy = p.call(0xE6660, ecx=man) & 0xFF
        p.uc.mem_write(man, hurt)
        if was[1:] == now[1:]:
            was[0] = now[0]                              # only the overall moved: he was hurt when the week was written down
        return was, now, rookie, healthy

    def kept(self, i):
        p = self.p
        raw = bytes(p.uc.mem_read(p.labels["moved"] + 4 + 60 * (i % 20), 60))
        return struct.unpack_from("<I", raw)[0], list(raw[4:31]), list(raw[31:58]), raw[58]

    def league(self):
        return bytes(self.p.uc.mem_read(self.p.team(0) & ~0xFFFF, 0x60000)), bytes(self.p.uc.mem_read(0xE3C000, 0x1C000))

    def check(self, page, sheets):
        p = self.p
        for club, sheet in sheets:
            self.club(club)
            p.open(page, sheet)
            n = len(p.men())
            before = self.league()
            p.look(n + 2)
            after = self.league()
            changed = [i for a, b in zip(before, after) for i in range(len(a)) if a[i] != b[i]] if before != after else []
            self.assertEqual(changed, [], "looking changed the league")
            for i, man in enumerate(p.men()):
                with self.subTest(club=club, sheet=sheet, row=i):
                    was, now, rookie, healthy = self.answers(i)
                    his = self.kept(i)
                    self.assertEqual(his[0], man)
                    if rookie:
                        self.assertEqual((his[1], his[3]), (his[2], 1))
                        self.assertEqual(his[2][0], healthy)
                    else:
                        self.assertEqual((his[1], his[2]), (was, now))
        return p

    def test_every_club_against_the_old_page(self):
        self.check(self.v.PROGRESS, [(c, (c * 5 + k * 4) % 17) for c in range(32) for k in range(2)])

    def test_the_training_against_the_old_page(self):
        self.check(self.v.PREPARED, [(31, 0), (31, 9), (0, 4), (12, 16)])

    def test_the_words_of_the_page(self):
        p = self.p
        self.club(31)
        p.open(self.v.PROGRESS, 3, 1)
        p.put(p.table + 0xC0, 4)
        p.look(9)
        words = [w[1] for w in p.log if w[0] == "word"]
        self.assertIn("PLAYER PROGRESS", words)
        self.assertEqual(words.count("SPEED"), 2)                  # over the list and in his ratings
        self.assertEqual(sum(w in words for w in ("CATCH", "RUN ROUTE", "KICK ACCURACY", "LEADERSHIP", "RATING")), 5)

    def test_every_drill_with_its_settings(self):
        """Define Exercise: every row the game shows for a drill stands there with the game's own word for its value."""
        p, rows = self.p, 0x520868
        for i in range(1, 173, 3):
            p.drill(i, 3)
            words = [w[1] for w in p.log if w[0] == "word"]
            self.assertEqual(words[:2], ["DEFINE EXERCISE", "WIDE RECEIVERS"])
            shown = 0
            for k in range(p.get(p.live + 8)):
                item = p.live + 0x10 + 0x2C * k
                if p.get(item + 8):
                    continue
                shown += 1
                row = rows + 0x34 * k
                self.assertIn(p.text_at(p.get(row + 4)).upper(), words)
                self.assertIn(p.text_at(p.call(p.get(row + 0x20))).upper(), words, (i, k))
            self.assertGreater(shown, 0)
            for word in ("HOURS OF THE DAY", "TEAM MORALE", "TEAM FOCUS"):          # the old page's two arrows are not lost
                self.assertIn(word, words)

    def test_who_trains_and_what(self):
        """The men beside a drill are the ones the game's own rule (0x2AB610) takes, the ratings those of the game's table."""
        p, view = self.p, self.v
        self.club([p.team(i) for i in range(32)].index(p.club))
        men = [p.get(p.club + 4 * i) for i in range(p.uc.mem_read(p.club + 0x11C, 1)[0])]
        names = {m: p.text_at(p.call(0x145BE0, ecx=m)).upper() for m in men}
        for i in [*range(1, 37, 3), *range(37, 90, 2), 129, 133, 91, 94, 97, 100, 103, 105, 140]:
            kind, group = p.get(0x51D35C + 32 * i), i % 17
            p.drill(i, group)
            words = [w[1] for w in p.log if w[0] == "word"]
            record = p.get(0xC8B234)
            his = [m for m in men if p.call(0x2AB610, ebx=record, edi=m, args=(p.club,)) & 0xFF]
            if kind == 3:                                          # it does nothing for a sound man (0x2AA290)
                his = [m for m in his if p.get(m + 0x28) & 0x3E0]
            shown = [w for w in words if w in names.values()]
            with self.subTest(drill=i, kind=kind, group=group):
                if kind < 5 or kind == 6:
                    self.assertEqual(shown, [names[m] for m in his][:len(shown)])
                    self.assertTrue(len(shown) == len(his) or len(shown) >= 9, (len(shown), len(his)))
                    self.assertEqual("NOBODY IS HURT" in words, kind == 3 and not his)
                else:
                    self.assertEqual(shown, [])
                    squad = {15: "THE 1ST TEAM", 16: "THE 2ND TEAM", 17: "THE 3RD TEAM"}
                    want = "EVERYONE BUT THE LINEMEN" if kind == 7 else squad[p.get(0x51D360 + 32 * i)] if kind == 8 else "THE WHOLE TEAM"
                    self.assertIn(want, words)
                    self.assertEqual(len(his) == len(men), kind not in (7, 8))
                mask = p.get(0x51D36C + 32 * i) | {0: 4, 1: 0x200}.get(kind, 0)
                table = p.labels["trained"]
                trained = [p.text_at(p.get(table + 8 * k + 4)) for k in range(28) if mask >> k & 1 and p.get(table + 8 * k + 4)]
                for word in trained[:6]:
                    self.assertIn(word, words)

    def test_the_names_of_the_ratings(self):
        """Every bit of a drill's mask stands for the rating the game changes with it (0xACD764)."""
        p = self.p
        for k in range(28):
            at, name = p.uc.mem_read(p.labels["trained"] + 8 * k, 1)[0], p.get(p.labels["trained"] + 8 * k + 4)
            code = bytes(p.uc.mem_read(p.get(0xACD764 + 8 * k), 5))
            self.assertEqual(code[:3], b"\x0f\xbe\x41")            # movsx eax, byte [ecx + rating]
            if name:
                self.assertEqual(code[3], at, k)


if __name__ == "__main__":
    unittest.main()
