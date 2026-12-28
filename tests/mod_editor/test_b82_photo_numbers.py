"""Every photo number counts. The real headshots of this disc have the numbers from 30000 up, the generated rookies' faces those from
10000 up; our pages refused every number above 9999 and showed the team's mark (running game, 12/26: a player of the practice squad
had his photo on his card and none on PRACTICE SQUAD). Now they ask the game's own question, 0xE7240."""
import json
import re
import struct
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/menu_look"), str(ROOT / "tools/mynfl_pages")]
from tests.mod_editor.test_nfl2k5_roster_table import HAVE, load

ASK, LOOKUP, FETCH, ARCHIVE = 0xE7240, 0x42FF0, 0xE7170, 0xE6A3A0


def real_numbers():
    """All portrait numbers of the shipped headshots, wherever they stand in the manifest."""
    out = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("id", "portrait_id", "photo_id") and isinstance(x, int):
                    out.add(x)
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(json.loads((ROOT / "data/nfl2k5_real_portraits/portraits.json").read_text()))
    return out


def before(n, archive):
    """The check our pages had until 12/26."""
    return bool(n) and n <= 9999 and f"{n:04d}" in archive


class Archive:
    """Answers the game's lookup by the name it is asked for, for the photos' archive only, and notes whose photo is fetched."""

    def __init__(self, m, names):
        self.m, self.names, self.asked, self.fetched, self.open = m, names, [], [], True
        m.uc.hook_add(m.u.UC_HOOK_CODE, self.lookup, begin=LOOKUP, end=LOOKUP)      # after the bench's own answer, 1 for everything
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: self.fetched.append(m.reg("EDX")), begin=FETCH, end=FETCH)

    def lookup(self, *_):
        m = self.m
        if m.reg("ECX") != ARCHIVE:
            return
        name = m.text_at(m.get(m.reg("ESP") + 4))
        self.asked.append(name)
        m.reg("EAX", int(self.open and name in self.names))


@needs_elf32
@unittest.skipUnless(HAVE, "needs unicorn")
class PhotoNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = load()
        if not p.menus.XBE.exists():
            raise unittest.SkipTest("a 128 MB executable is absent")
        cls.m = m = p.Tables(p.install, built=True)
        m.season("MIN", 8)
        m.put(0xE576A4, 8)
        cls.state, cls.store = m.reserve()[1:]
        cls.real = real_numbers()
        cls.men = sorted({m.get(m.team(c) + 4 * i) for c in range(32) for i in range(m.uc.mem_read(m.team(c) + 0x11C, 1)[0])})
        cls.number = {man: struct.unpack("<H", m.uc.mem_read(man + 6, 2))[0] for man in cls.men}
        cls.a = Archive(m, {f"{n:04d}" for n in cls.real} | {f"{n:04d}" for n in range(1000, 10040, 7)} | {f"{n:04d}" for n in range(10000, 21696, 3)} | {"0000"})      # as on the disc: 0000 is a stranger's face

    def tearDown(self):
        self.a.open = True
        for man, n in self.number.items():
            self.m.uc.mem_write(man + 6, struct.pack("<H", n))

    def ask(self, man, n):
        self.m.uc.mem_write(man + 6, struct.pack("<H", n))
        return self.m.call(ASK, ecx=ARCHIVE, edx=man, budget=100_000)

    def test_old_against_new_for_every_number(self):
        """The roster's own numbers, all rookies' faces, all headshots, and the numbers of men without a photo."""
        self.assertGreater(len([n for n in self.real if n > 9999]), 1000)
        man, names, gained = self.men[0], self.a.names, 0
        for n in sorted({*self.number.values(), *range(10000, 21696), *range(30000, 32000), *self.real, 0, 7100, 9999, 22324, 65535}):
            self.a.asked.clear()
            now, was = bool(self.ask(man, n)), before(n, names)
            self.assertEqual(self.a.asked, [f"{n:04d}"])              # one lookup by the whole number
            self.assertEqual(now, f"{n:04d}" in names, n)
            self.assertFalse(was and not now, n)                      # nobody loses his photo
            if 0 < n <= 9999:                                         # number 0 is held back by our pages, see the pages' test
                self.assertEqual(now, was, n)
            gained += now and not was
        self.assertGreater(gained, 5000)
        for n in (22324, 65535):
            self.assertFalse(self.ask(man, n), n)
        self.a.open = False                                           # the archive is not open yet
        self.assertFalse(self.ask(man, max(self.real)))

    def test_five_digits_keep_their_first_one_and_have_room(self):
        """10123 is not 0123, another man's photo (the schedule's check asked so); and five letters with their closing 0 fit the
        game's own 16 bytes: nothing of the caller's stack or of the registers that must stay is written over."""
        m, man, names = self.m, self.men[0], self.a.names
        self.a.names = {"0123", "0000", "1000", "5535", "30000"}
        keep = ("EBX", "ESI", "EDI", "EBP")
        try:
            for n, there in ((10123, False), (123, True), (11000, False), (1000, True), (30000, True), (65535, False), (0, True)):
                m.uc.mem_write(man + 6, struct.pack("<H", n))
                self.a.asked.clear()
                was, seen = [m.reg(r) for r in keep], []
                hooks = [m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: seen.append((m.reg("ESP"), bytes(m.uc.mem_read(m.reg("ESP"), 64)))), begin=at, end=at)
                         for at in (ASK, ASK + 0x36)]                 # its first command and its last, "ret"
                try:
                    self.assertEqual(bool(m.call(ASK, ecx=ARCHIVE, edx=man, budget=100_000)), there, n)
                finally:
                    for hook in hooks:
                        m.uc.hook_del(hook)
                self.assertEqual(self.a.asked, [f"{n:04d}"])
                self.assertEqual(len(seen), 2)
                self.assertEqual(*seen)                               # return address and everything above it
                self.assertEqual(was, [m.reg(r) for r in keep])
        finally:
            self.a.names = names

    def test_the_question_is_cheap(self):
        steps = [0]
        hook = self.m.uc.hook_add(self.m.u.UC_HOOK_CODE, lambda *_: steps.__setitem__(0, steps[0] + 1))
        try:
            self.ask(self.men[0], 31104)
        finally:
            self.m.uc.hook_del(hook)
        self.assertLess(steps[0], 1500)                               # without the table search itself, which was there before

    def test_practice_squad_and_injured_reserve_show_him(self):
        m, headshot = self.m, max(self.real)
        t = m.team(0)
        man = m.get(t)
        n = m.uc.mem_read(t + 0x11C, 1)[0]
        m.put(man + 0x20, m.get(man + 0x20) & ~(255 << 22) | 1 << 31 | 2 << 22)
        m.uc.mem_write(self.store + 64, bytes([1, 0]))
        m.uc.mem_write(self.store + 64 + 4, struct.pack("<IhBB", man, 0, 0, 2))
        m.uc.mem_write(t + 0x1F2, bytes([1, 0xA5]))
        m.put(t + 4 * n, man)
        for squad in (0, 1):
            for number, photo in ((headshot, True), (10000, True), (1000, True), (22324, False), (0, False), (65535, False)):
                with self.subTest(squad=squad, number=number):
                    m.uc.mem_write(man + 6, struct.pack("<H", number))
                    self.a.fetched.clear()
                    self.a.asked.clear()
                    m.reserve_open(squad, 0)
                    m.reserve_show()
                    self.assertEqual(self.a.fetched.count(man), int(photo))
                    self.assertEqual(len(self.a.asked), int(number > 0))            # once a picture, and never for number 0

    def test_no_source_builds_the_number_itself(self):
        """These four files go into the menus, the player tables, the MyNFL pages and the rest pages."""
        for name in ("tools/menu_look/player_box.c", "tools/menu_look/schedule.c", "tools/roster_table/reserve.c", "tools/mynfl_pages/league.h"):
            text = (ROOT / name).read_text()
            self.assertIn("0xe7240", text, name)
            self.assertIsNone(re.search(r"n > 9999|n /= 10", text), name)
            line = next(row for row in text.splitlines() if "0xe7240)(" in row)
            self.assertRegex(line, r"\(man \+ 6\)( &&| \?)", name)          # and never for number 0


if __name__ == "__main__":
    unittest.main()
