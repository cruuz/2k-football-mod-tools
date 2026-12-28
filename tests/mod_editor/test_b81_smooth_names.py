"""Last names without stripes (nfl2k5_smooth_names): bytes, build wiring and the game's own level loop in Unicorn.

The native test runs the loop at 0x90C60 over a material list with every name the table knows and others beside them, with
the original's own text compare and rounding.  No boot is claimed here.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_build_settings as build_settings
from mod_editor.core import nfl2k5_smooth_names as sn
from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    import unicorn  # noqa: F401
    HAVE_UNICORN = True
except ImportError:  # pragma: no cover
    HAVE_UNICORN = False

NAMES = ("PLAYERNAME", "PLAYERNAME_long", "NECKROLL123_PLAYERNAME", "NECKROLL123_PLAYERNAME_long", "NECKROLL4_PLAYERNAME",
         "NECKROLL4_PLAYERNAME_long")
SKIN = ("SKIN_face", "SKIN_eyegloss", "SKIN_skull")
OTHER = ("NUMBER_L", "NUMBER_M", "NUMBER_R", "UNIF_jersey", "NECKROLL4_NUMBER_M", "CAPTAIN_patch", "LOGO_helmet")


def retail_bytes():
    from tests.nfl2k5_supersim_draft_fixture import retail_bytes as _retail
    return _retail()


class BytesTests(unittest.TestCase):
    def test_apply_replay_digest_and_scope(self):
        retail = retail_bytes()
        self.assertEqual(sn.status(retail), "retail")
        patched, receipt = sn.apply(retail)
        self.assertEqual((sn.status(patched), receipt["code_bytes"], receipt["writable_bytes"]), ("applied", 0, 0))
        image, old = XbeImage(patched), XbeImage(retail)
        rows = [struct.unpack("<If", image.read(sn.TABLE + 8 * i, 8)) for i in range(sn.ROWS)]
        self.assertEqual([r[1] for r in rows], [-2.5] * 3 + [sn.BIAS] * 6)
        self.assertEqual([r[0] for r in rows], [struct.unpack("<I", old.read(sn.TABLE + 8 * i, 4))[0] for i in range(sn.ROWS)])
        allowed = {old.offset(va, 4) + k for va in sn.value_offsets() for k in range(4)}
        allowed |= {old.offset(va, 1) + k for va, before, _ in sn.CODE_EDITS for k in range(len(before) // 2)}
        for va in (sn.TABLE, sn.WIDTH):
            section = _section_for_offset(_sections(patched), old.offset(va, 4))
            self.assertEqual(section_digest(patched, section), section.stored_digest)
            allowed |= set(range(section.header_offset + 36, section.header_offset + 56))
        self.assertLessEqual({i for i, (a, b) in enumerate(zip(retail, patched)) if a != b}, allowed)
        self.assertEqual(len(patched), len(retail))
        self.assertEqual(sn.apply(patched)[0], patched)
        self.assertNotIn("\u2014", sn.BUILD_CAPTION + sn.HELP_TEXT)
        self.assertLessEqual(len(sn.BUILD_CAPTION), 60)

    def test_foreign_refuses(self):
        for base in (retail_bytes(), sn.apply(retail_bytes())[0]):
            for va in (sn.TABLE, sn.TABLE + 4, sn.value_offsets()[0], sn.value_offsets()[-1] + 3, sn.CODE,
                       sn.CODE + sn.CODE_SIZE - 1, sn.GLOBAL + 1, sn.WIDTH, sn.WIDTH + 0x34, 0x1C21E5, 0x1C2241, 0x1C2280,
                       sn.LETTERS + sn.LETTERS_SIZE - 1):
                bad = bytearray(base)
                bad[XbeImage(base).offset(va, 1)] ^= 0xFF
                self.assertEqual(sn.status(bytes(bad)), "foreign", hex(va))
                with self.assertRaises(sn.SmoothNamesError):
                    sn.apply(bytes(bad))

    def test_build_option(self):
        self.assertIs(mod_build.BuildPlan(Path("s"), Path("t")).smooth_names, False)
        for name, preset in mod_build.PRESETS.items():
            on = name in ("softdrink_advanced", "softdrink_experimental")
            self.assertIs(preset["smooth_names"], on, name)
            small = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), name)
            self.assertIs(small.smooth_names, on, name)                                     # it costs no memory
        self.assertIn("smooth_names", build_settings.FEATURE_KEYS)
        self.assertIs(mod_build.availability()["smooth_names"], True)
        on = mod_build.BuildPlan(Path("s"), Path("t"), smooth_names=True)
        self.assertTrue(on.wants_xbe_patch())
        self.assertIs(build_settings.to_plan(build_settings.from_plan(on), "s", "t").smooth_names, True)


@unittest.skipUnless(HAVE_UNICORN, "unicorn is not installed")
class NativeTests(unittest.TestCase):
    def levels(self, payload):
        """Level offset of every material after the game's own loop, in sizes."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from unicorn.x86_const import UC_X86_REG_ESI, UC_X86_REG_ESP
        m = Machine(payload, trace_writes=False)
        model, mats, text = (Machine.ARENA + o for o in (0x101000, 0x102000, 0x110000))
        names = NAMES + SKIN + OTHER
        for i, name in enumerate(names):
            m.uc.mem_write(text + 0x80 * i, name.encode("utf-16-le") + b"\0\0")
            m.uc.mem_write(mats + 0x80 * i, struct.pack("<I", text + 0x80 * i) + b"\xEE" * 0x3C + struct.pack("<I", 0x02062000) +
                           b"\xEE" * 0x3C)
        m.uc.mem_write(model + 0x1C, struct.pack("<II", len(names), mats))
        m.uc.mem_write(0xB01814, struct.pack("<f", sn.GAME_WIDE))
        esp = m.uc.reg_read(UC_X86_REG_ESP) or Machine.ARENA + 0x100000
        m.uc.reg_write(UC_X86_REG_ESP, esp - 0x200)
        m.uc.reg_write(UC_X86_REG_ESI, model)
        m.uc.emu_start(0x90C60, 0x90D2C, count=2_000_000)
        out = {}
        for i, name in enumerate(names):
            row = bytes(m.uc.mem_read(mats + 0x80 * i, 0x80))
            word = struct.unpack_from("<I", row, 0x40)[0]
            self.assertEqual(word & ~0x1FFF, 0x02062000 & ~0x1FFF, name)                    # the filter itself stays
            self.assertEqual((row[4:0x40], row[0x44:]), (b"\xEE" * 0x3C, b"\xEE" * 0x3C), name)
            out[name] = ((word & 0x1FFF) - (0x2000 if word & 0x1000 else 0)) / 256
        return out

    def test_the_games_own_loop(self):
        retail = retail_bytes()
        old, new = self.levels(retail), self.levels(sn.apply(retail)[0])
        self.assertEqual({old[n] for n in NAMES}, {-2.0})
        self.assertEqual({new[n] for n in NAMES}, {sn.GAME_WIDE + sn.BIAS})
        self.assertEqual({n: new[n] for n in SKIN + OTHER}, {n: old[n] for n in SKIN + OTHER})
        self.assertEqual({old[n] for n in SKIN}, {-3.5})

    def name(self, payload, text, widths):
        """The three sizes of a name (rows of columns) from the game's own routine, with the start and end it reports."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
        m = Machine(payload, trace_writes=False)
        base = Machine.ARENA + 0x100000
        dst, strip, metrics, string, start, end, dpal, spal, dpix, spix = (
            base + o for o in (0, 0x40, 0x100, 0x200, 0x300, 0x304, 0x400, 0x800, 0x1000, 0x10000))
        colours = bytes(i for i in range(256) for _ in range(4))        # entry 0 is the clear one
        m.uc.mem_write(spal, colours)
        guard = b"\xEE" * 0x100
        m.uc.mem_write(dpix - 0x100, guard + b"\xAA" * 10752 + guard)
        m.uc.mem_write(dst, bytes.fromhex("00000000") + struct.pack("<II", dpix, dpal) + bytes.fromhex("290b8305") +
                       bytes.fromhex("0000000000000080ffff010000000000"))
        m.uc.mem_write(strip, bytes.fromhex("00000000") + struct.pack("<II", spix, spal) +
                       bytes.fromhex("297f06002000000400040000ffff010000000000"))
        at = spix
        for level in range(6):
            m.uc.mem_write(at, bytes(self.texel(level, x, y) for y in range(32 >> level) for x in range(1024 >> level)))
            at += (1024 >> level) * (32 >> level)
        m.uc.mem_write(metrics, b"".join(struct.pack("<HH", 32 * (i % 31), w) for i, w in enumerate(widths)))
        m.uc.mem_write(string, text.encode("utf-16-le") + b"\0\0")
        esp = Machine.STACK
        m.uc.mem_write(esp, struct.pack("<6I", Machine.STOP, metrics, dst, start, end, 0))
        for reg, value in ((UC_X86_REG_ESP, esp), (UC_X86_REG_ECX, string), (UC_X86_REG_EDX, strip), (UC_X86_REG_EBX, 0x1234)):
            m.uc.reg_write(reg, value)
        m.uc.emu_start(sn.LETTERS, Machine.STOP, count=5_000_000)
        self.assertEqual((m.uc.reg_read(UC_X86_REG_ESP), m.uc.reg_read(UC_X86_REG_EBX)), (esp + 24, 0x1234))
        self.assertEqual(bytes(m.uc.mem_read(dpal, 1024)), colours)
        raw = bytes(m.uc.mem_read(dpix - 0x100, 10752 + 0x200))
        self.assertEqual((raw[:0x100], raw[-0x100:]), (guard, guard), text)                 # nothing beside the picture
        levels, at = [], 0x100
        for level in range(3):
            w, h = 256 >> level, 32 >> level
            levels.append([[raw[at + self.swizzle(x, y, w, h)] for x in range(w)] for y in range(h)])
            at += w * h
        return levels, struct.unpack("<ff", m.uc.mem_read(start, 8))

    @staticmethod
    def texel(level, x, y):
        return 1 + (x * 7 + y * 31 + level * 85) % 250

    @staticmethod
    def swizzle(x, y, w, h):
        out = bit = 0
        k = 1
        while k < w or k < h:
            if k < w:
                out |= bool(x & k) << bit
                bit += 1
            if k < h:
                out |= bool(y & k) << bit
                bit += 1
            k <<= 1
        return out

    @staticmethod
    def glyph(char):
        return {"'": 0, "-": 1, " ": 1}.get(char, ord(char) - 63)

    def expected(self, text, widths, new):
        ws = [widths[self.glyph(c)] for c in text]
        step = [(w | 1) + 1 if new else w + 1 for w in ws]
        total = sum(step) - 1
        left = x = ((256 - total + 7) // 4 * 2) if new else (256 - total) // 2
        levels = [[[0] * (256 >> n) for _ in range(32 >> n)] for n in range(3)]
        for char, w, s in zip(text, ws, step):
            if char != " ":
                cell, take = 32 * self.glyph(char), (w + 3) // 4 * 4 if new else w
                for n, rows in enumerate(levels):
                    for y, row in enumerate(rows):
                        for i in range(take >> n):
                            if (x >> n) + i < len(row):
                                row[(x >> n) + i] = self.texel(n, (cell >> n) + i, y)
            x += s
        return levels, (left / 256, (x - 4 if new else x) / 256)

    def test_the_games_own_name_routine(self):
        retail = retail_bytes()
        patched = sn.apply(retail)[0]
        sets = ([8, 7] + [11, 14, 11, 11, 11, 11, 11, 11, 4, 11, 11, 11, 13] * 2 + [5], [9, 8] + list(range(1, 27)) + [6])
        for widths in sets:
            for text in ("NABERS", "LI", "O'HARA", "SMITH-NJIGBA", "ST BROWN", "VALDES-SCANTLING", "WILLIAMS III"):
                if sum(widths[self.glyph(c)] + 2 for c in text) > 256:
                    continue
                for payload, new in ((retail, False), (patched, True)):
                    with self.subTest(text=text, new=new, widths=widths[2]):
                        got, want = self.name(payload, text, widths), self.expected(text, widths, new)
                        self.assertEqual(got[1], want[1])
                        self.assertTrue(got[0] == want[0], "letters differ")

    def test_a_name_stands_over_the_seam_of_the_back(self):
        """The seam is at column 129.9 of the name surfaces (U .5074 at X 0); a letter's last column is empty."""
        patched = sn.apply(retail_bytes())[0]
        widths = [6, 8, 16, 13, 13, 13, 12, 12, 13, 13, 5, 12, 14, 12, 18, 15, 13, 13, 13, 14, 13, 13, 13, 15, 20, 16, 15, 13, 10]
        for text in ("LEE", "NIX", "DART", "WILSON", "RUDOLPH", "LAWRENCE", "HUTCHINSON", "SMITH-NJIGBA"):
            row = self.name(patched, text, widths)[0][0][5]
            drawn = [x for x, v in enumerate(row) if v]
            last = widths[self.glyph(text[-1])]
            end = drawn[-1] + 1 - ((last + 3) // 4 * 4 - last) - 1      # the copy is rounded up; the last column is empty
            self.assertLessEqual(abs((drawn[0] + end) / 2 - 129.9), 1.5, text)

    def test_a_name_wider_than_the_picture_stays_inside(self):
        self.name(sn.apply(retail_bytes())[0], "WWWWWWWWWWWWWWWWWWWWWWWW", [16] * 29)       # the guards are checked there


if __name__ == "__main__":
    unittest.main()
