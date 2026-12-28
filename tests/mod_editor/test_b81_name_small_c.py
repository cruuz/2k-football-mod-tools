"""Small c of Mc names on the jersey (nfl2k5_name_small_c): bytes, build wiring and the game's own code in Unicorn.

The native tests run the letter routine FUN_001C20B0 over whole texts, the name width FUN_001C20F0 with a width table,
and the drawing FUN_001C2140 with only the picture copy (0x3D0820) and the picture set-up replaced.  No boot is claimed.

``NFL2K5_NAME_BODIES`` (paths of roster bodies, ``:`` between them) runs every name of those rosters as well.
"""
import os
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_build_settings as build_settings
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_name_small_c as sc
from mod_editor.core import nfl2k5_smooth_names as smooth
from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UNICORN = True
except ImportError:  # pragma: no cover
    HAVE_UNICORN = False

CHANGED = ("McMillan", "McCaffrey", "McBride", "McDonald", "McGlinchey", "McGlinchey Jr.", "McCrary-Ball", "McNeil-Warren",
           "Smith-McCoy", "O'McCarthy", "McC", "Mc\u00c9McA")
SAME = ("", "M", "Mc", "c", "cM", "Mack", "MACK", "MacDonald", "MCMILLAN", "Mclaughlin", "Mcleod", "mcCoy", "mCCoy", "Jackson",
        "O'Connell", "St. Brown", "Smith-Njigba", "Mc Coy", "Mc'Coy", "Mc-Coy", "Mc\u00c9", "\u014dcA", "M\u0163A", "Mc\u0141a",
        "Smith Jr.", "Kinley")


def retail_bytes():
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes as _retail
    return _retail()


def letter(text, i, small_c):
    """The letter number of character ``i``: the retail rule and, with ``small_c``, the new one."""
    c = ord(text[i])
    if small_c and i and text[i] == "c" and text[i - 1] == "M" and "A" <= text[i + 1:i + 2] <= "Z":
        return 28
    if c in (0x27, 0x2D):
        return c == 0x2D
    return c - 0x3F if 0x41 <= c <= 0x5A else c - 0x5F if 0x61 <= c <= 0x7A else -1


def roster_names(body):
    """Every zero ended UTF-16 text of a roster body, on both alignments."""
    out = set()
    for shift in (0, 1):
        text = body[shift:len(body) - (len(body) - shift) % 2].decode("utf-16-le", "replace")
        out |= set(re.findall("[ -~\u00c0-\u017f]{2,40}(?=\0)", text))
    return out


class BytesTests(unittest.TestCase):
    def test_apply_replay_digest_and_scope(self):
        retail = retail_bytes()
        self.assertEqual(sc.status(retail), "retail")
        patched, receipt = sc.apply(retail)
        self.assertEqual((sc.status(patched), receipt["code_bytes"], len(sc.site())), ("applied", 0, 64))
        off = XbeImage(retail).offset(sc.SITE, sc.SITE_SIZE)
        section = _section_for_offset(_sections(patched), off)
        self.assertEqual(section_digest(patched, section), section.stored_digest)
        allowed = set(range(off, off + sc.SITE_SIZE)) | set(range(section.header_offset + 36, section.header_offset + 56))
        self.assertLessEqual({i for i, (a, b) in enumerate(zip(retail, patched)) if a != b}, allowed)
        self.assertEqual(sc.apply(patched)[0], patched)
        self.assertNotIn("\u2014", sc.BUILD_CAPTION + sc.HELP_TEXT)
        self.assertLessEqual(len(sc.BUILD_CAPTION), 60)

    def test_together_with_the_whole_letters(self):
        """Both name options are on in the 128 MB sets: either order gives the same bytes, and each still reads as applied."""
        retail = retail_bytes()
        first = sc.apply(smooth.apply(retail)[0])[0]
        self.assertEqual(first, smooth.apply(sc.apply(retail)[0])[0])
        self.assertEqual((sc.status(first), smooth.status(first)), ("applied", "applied"))

    def test_foreign_refuses(self):
        for base in (retail_bytes(), sc.apply(retail_bytes())[0], sc.apply(smooth.apply(retail_bytes())[0])[0]):
            for va in (sc.SITE, sc.SITE + sc.SITE_SIZE - 1, sc.CALLER, sc.CALLER + sc.CALLER_SIZE - 1, sc.DRAW_CALL + 3):
                bad = bytearray(base)
                bad[XbeImage(base).offset(va, 1)] ^= 0xFF
                self.assertEqual(sc.status(bytes(bad)), "foreign", hex(va))
                with self.assertRaises(sc.NameSmallCError):
                    sc.apply(bytes(bad))

    def test_only_the_two_known_callers(self):
        """Nothing else calls the routine or jumps into its 64 bytes."""
        retail = retail_bytes()
        found = []
        for section in _sections(retail):
            code = retail[section.raw_offset:section.raw_offset + section.raw_size]
            for match in re.finditer(rb"[\xe8\xe9]|\x0f[\x80-\x8f]", code):
                end = match.end()
                if end + 4 <= len(code):
                    target = section.virtual_address + end + 4 + struct.unpack_from("<i", code, end)[0]
                    if sc.SITE <= target < sc.SITE + sc.SITE_SIZE:
                        found.append((section.virtual_address + match.start(), target))
        self.assertEqual(found, [(0x1C2115, sc.SITE), (sc.DRAW_CALL + 2, sc.SITE)])
        self.assertEqual(retail.count(struct.pack("<I", sc.SITE)), 0)      # and no pointer to it

    def test_build_option(self):
        plan = mod_build.BuildPlan(Path("s"), Path("t"))
        self.assertIs(plan.name_small_c, False)
        for name, preset in mod_build.PRESETS.items():
            self.assertIs(preset["name_small_c"], name in ("softdrink_advanced", "softdrink_experimental"), name)
            small = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
            self.assertIs(small.name_small_c, False, name)
        self.assertIn("name_small_c", build_settings.FEATURE_KEYS)
        self.assertIs(mod_build.availability()["name_small_c"], True)
        on = mod_build.BuildPlan(Path("s"), Path("t"), name_small_c=True)
        self.assertTrue(on.wants_xbe_patch())
        self.assertIs(build_settings.to_plan(build_settings.from_plan(on), "s", "t").name_small_c, True)
        self.assertIs(budget.recommended_64_profile(on)["name_small_c"], False)
        self.assertNotIn("name_small_c", budget.recommended_64_profile(plan))


@unittest.skipUnless(HAVE_UNICORN, "unicorn is not installed")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        cls.retail = retail_bytes()
        cls.machines = {False: Machine(cls.retail, trace_writes=False), True: Machine(sc.apply(cls.retail)[0], trace_writes=False)}
        cls.CODE, cls.TEXT, cls.OUT = 0x3200000, Machine.ARENA + 0x101000, Machine.ARENA + 0x140000
        for m in cls.machines.values():
            m.uc.mem_map(cls.CODE, 0x1000)

    def letters(self, text, small_c):
        """The routine's answer for every character of ``text`` (a list of 16-bit units).

        The loop stops on an int3 when EDX changed, and the other registers are checked after it."""
        m = self.machines[small_c]
        answers = []
        for start in range(0, len(text), 20_000):
            part = text[start:start + 20_000]
            stub = bytes.fromhex("bd") + struct.pack("<I", len(part)) + b"\xbe" + struct.pack("<I", self.TEXT) + b"\xbf" + \
                struct.pack("<I", self.OUT) + bytes.fromhex("33db 8bcb 8bc6 ba78563412".replace(" ", ""))
            call = self.CODE + len(stub)
            stub += b"\xe8" + struct.pack("<i", sc.SITE - call - 5)
            stub += bytes.fromhex("81fa78563412 7509 89049f 43 3bdd 72e2 c3 cc".replace(" ", ""))
            m.uc.mem_write(self.CODE, stub)
            m.uc.ctl_flush_tb()
            m.uc.mem_write(self.TEXT, struct.pack(f"<{len(part)}H", *part) + b"\0\0")
            m.call(self.CODE, budget=40 * len(part) + 1000)
            self.assertEqual((m.reg("EBX"), m.reg("ESI"), m.reg("EDI"), m.reg("EBP")),
                             (len(part), self.TEXT, self.OUT, len(part)))
            answers += struct.unpack(f"<{len(part)}i", m.uc.mem_read(self.OUT, 4 * len(part)))
        return answers

    def check(self, names):
        text = "\0".join(names)
        for small_c in (False, True):
            got = self.letters([ord(c) for c in text], small_c)
            want = [int(letter(text, i, small_c)) for i in range(len(text))]
            self.assertEqual(got, want)

    def test_every_character_and_every_neighbour(self):
        units = [u for u in range(1, 0x10000)]
        self.assertEqual(self.letters(units, True), self.letters(units, False))      # every character on its own
        edge = sorted({0, 0x20, 0x27, 0x2D, 0x4C, 0x4D, 0x4E, 0x6D, 0x14D, 0x4D00, 0x63, 0x43, 0x40, 0x41, 0x5A, 0x5B, 0x61, 0x7A,
                       0x141, 0x15A, 0x4100, 0xC1, 0xFFFF} | set(range(0x20, 0x7F)))
        cells = [(a, c, b) for a in edge for c in (0x63, 0x43, 0x163, 0x6300, 0x64) for b in edge]
        got = self.letters([u for cell in cells for u in cell], True)[1::3]
        old = self.letters([u for cell in cells for u in cell], False)[1::3]
        for (a, c, b), new, was in zip(cells, got, old):
            self.assertEqual(new, 28 if (a, c) == (0x4D, 0x63) and 0x41 <= b <= 0x5A else was, (hex(a), hex(c), hex(b)))

    def test_the_drawing_with_whole_letters_asks_for_the_same_letters(self):
        """With nfl2k5_smooth_names in both callers every letter of the name is still copied from its own cell, in order."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        table = b"".join(struct.pack("<HH", 32 * i, w) for i, w in enumerate([5, 6] + [10 + i % 7 for i in range(26)] + [8]))
        base = smooth.apply(self.retail)[0]
        for small_c, payload in ((False, base), (True, sc.apply(base)[0])):
            m, copies = Machine(payload, trace_writes=False), []
            m.leaf(0x34940, lambda: m.ret(), reason="picture set-up")
            m.leaf(0x3CF620, lambda: m.ret(), reason="picture clear")
            m.leaf(0x3D0820, lambda: (copies.append(struct.unpack("<I", m.uc.mem_read(m.reg("ECX") + 4, 4))[0]), m.ret())[1],
                   reason="one letter's picture copy")
            for name in ("McMillan", "McCaffrey", "Mack", "Smith-Njigba", "O'Connell"):
                copies.clear()
                m.uc.mem_write(self.TEXT, name.encode("utf-16-le") + b"\0\0")
                m.uc.mem_write(self.OUT, table)
                picture = self.OUT + 0x1000
                m.uc.mem_write(picture, bytes(0x40))
                m.uc.mem_write(picture + 0xC, struct.pack("<I", 8 << 20))              # 256 columns
                m.call(0x1C2140, args=(self.OUT, picture, 0, 0, 0), ecx=self.TEXT, edx=self.OUT + 0x2000, budget=100_000)
                self.assertEqual(copies, [32 * int(letter(name, i, small_c)) for i in range(len(name))], (name, small_c))

    def test_the_first_letter_never_looks_back(self):
        """An M in memory before the name does not make a name that starts with c a Mc name."""
        m = self.machines[True]
        m.uc.mem_write(self.TEXT, "McAdoo\0".encode("utf-16-le"))
        self.assertEqual(m.call(sc.SITE, eax=self.TEXT + 2, ecx=0) & 0xFFFFFFFF, 4)
        self.assertEqual(m.call(sc.SITE, eax=self.TEXT, ecx=1) & 0xFFFFFFFF, 28)

    def test_names(self):
        self.check(CHANGED + SAME)
        for name in CHANGED + SAME:
            differs = self.letters([ord(c) for c in name], True) != self.letters([ord(c) for c in name], False) if name else False
            self.assertEqual(differs, name in CHANGED, name)

    def test_every_name_of_the_rosters(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_roster
        bodies = [retail_roster()] + [Path(p).read_bytes() for p in filter(None, os.environ.get("NFL2K5_NAME_BODIES", "").split(":"))]
        for body in bodies:
            names = sorted(roster_names(body))
            self.assertGreater(len(names), 1000)
            self.check(names)

    def test_width_and_drawing_use_the_same_letters(self):
        """The name's width, its start and every copied letter follow the new letter; the name stays centred."""
        widths = [5, 6] + [10 + i % 7 for i in range(26)] + [8]                      # small c: 8 columns, capital C: 12
        table = b"".join(struct.pack("<HH", 32 * i, w) for i, w in enumerate(widths))
        for name in ("McMillan", "McCaffrey", "Mack", "Smith-Njigba", "O'Connell"):
            total = {}
            for small_c, m in self.machines.items():
                numbers = [n for n in (letter(name, i, small_c) for i in range(len(name))) if n >= 0]
                m.uc.mem_write(self.TEXT, name.encode("utf-16-le") + b"\0\0")
                m.uc.mem_write(self.OUT, table)
                copies = []
                if not hasattr(m, "small_c_leaves"):
                    m.small_c_leaves = True
                    m.leaf(0x34940, lambda m=m: m.ret(), reason="picture set-up")
                    m.leaf(0x3CF620, lambda m=m: m.ret(), reason="picture clear")
                    m.leaf(0x3D0820, lambda m=m: (m.copies.append(struct.unpack("<5I", m.uc.mem_read(m.reg("ECX") + 4, 20)) +
                                                  struct.unpack("<I", m.uc.mem_read(m.reg("ECX") + 0x18, 4))), m.ret())[1],
                           reason="one letter's picture copy")
                m.copies = copies
                picture = self.OUT + 0x1000
                m.uc.mem_write(picture, bytes(0x40))
                m.uc.mem_write(picture + 0xC, struct.pack("<I", 8 << 20))              # 256 columns
                m.call(0x1C2140, args=(self.OUT, picture, 0, 0, 0), ecx=self.TEXT, edx=self.OUT + 0x2000, budget=100_000)
                source = [c[0] for c in copies]
                self.assertEqual(source, [32 * n for n in numbers])
                self.assertEqual([c[2] for c in copies], [widths[n] for n in numbers])
                left = copies[0][5]
                right = left + sum(widths[n] for n in numbers) + (len(numbers) - 1)
                self.assertLessEqual(abs(left - (256 - right)), 1, name)               # centred in the 256 columns
                self.assertEqual(copies[-1][5] + widths[numbers[-1]], right)
                total[small_c] = right - left
            self.assertEqual(total[False] - total[True], widths[4] - widths[28] if name.startswith("Mc") else 0, name)


if __name__ == "__main__":
    unittest.main()
