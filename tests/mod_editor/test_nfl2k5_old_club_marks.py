"""The scorebar's mark and colours for a team of an earlier year (beta 82): the shipped code runs against stubs of the game."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_old_club_marks as old  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402

try:
    import unicorn
    from unicorn import x86_const as x86
except ImportError:
    unicorn = None

CODE, SCENE, HOME, AWAY = 0x1560000, 0x3000100, 0xB30864, 0xB30A58
MARKS = {0xE85928: 0x5550000, 0xE85940: 0x5560000}
NONE = 0x5570000                                               # the scorebar's empty picture
QUAD = ((100, 300), (100, 200), (356, 300), (356, 200))        # x and y of the four corners
PALETTE = (0, 0xFF005C9A, 0x80002E4D, 0xE61B1D21, 0xFFF0F0F0) + (0,) * 251           # blue, its half clear shadow side, the dark rim, a light edge
WHITE = (0, 0xFFFFFFFF, 0x807F7F7F, 0xE61B1D21, 0xFFF0F0F0) + (0,) * 251
STAR = [round(228 + (x - 228) * 37 / 63) for x, _y in QUAD]


class TableTests(unittest.TestCase):
    def test_every_row_names_a_club_and_a_uniform_of_its_own(self):
        rows = old.table()
        self.assertEqual((len(rows), rows[-8:]), (8 * len(old.COLOURS) + 8, bytes(8)))
        for (club, year), colours in old.COLOURS.items():
            self.assertTrue(0 <= club <= 31 and 0 < year < 16)
            self.assertTrue(all(len(bytes.fromhex(c)) == 3 for c in colours))
        self.assertLess(len(old.program(CODE, space.DATA_VA)), 1250)


@unittest.skipIf(unicorn is None, "Unicorn is absent")
class RunTests(unittest.TestCase):
    def run_code(self, home, away, *, active=1, loaded=True, scorebar=True, empty=(), colours=None, picture=0x0B, palette=PALETTE, read=(None, None)):
        """home, away: (category, club, uniform number); empty: {side: menu colour} where the scorebar has no picture. Returns the state words and what the scene holds."""
        uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for at, size in ((0x40000, 0x10000), (0x68000, 0x1000), (0xFC000, 0x1000), (0xE3000, 0x1000), (0xA95000, 0x1000), (0xB30000, 0x1000), (0xE60000, 0x1000),
                         (space.DATA_VA & ~0xFFF, 0x1000), (CODE, 0x1000), (0x5550000, 0x1000), (0x5560000, 0x1000), (0x3000000, 0x10000), (0x7000000, 0x10000)):
            uc.mem_map(at, size)
        put = lambda at, *words: uc.mem_write(at, struct.pack(f"<{len(words)}I", *words))
        get = lambda at, n=1: struct.unpack(f"<{n}I", uc.mem_read(at, 4 * n))
        uc.mem_write(0xFCCD0, b"\xc3")
        # the uniform's number as the game reads it, home and away; ``read`` is what a hook on the reader answers
        for at, value, own in ((0xE3010, 0xE60210, read[0]), (0xE30F0, 0xE60214, read[1])):
            uc.mem_write(at, (b"\xa1" + struct.pack("<I", value) if own is None else b"\xb8" + struct.pack("<I", own)) + b"\xc3")
        uc.mem_write(0x449E0, bytes.fromhex("c20400"))         # one argument on the stack
        uc.mem_write(CODE, old.program(CODE, space.DATA_VA))
        uc.mem_write(0x68D70, b"\xc3")
        put(space.DATA_VA, SCENE, active, *(NONE if side in empty else picture for side, picture in enumerate((0x1111, 0x2222))), 1, 2, 3, 4, 5, 6)
        put(0xA95528, SCENE if scorebar else 0)
        put(SCENE + 0x20, 0x3008000)
        put(SCENE - 256 + 16512 + 20, 0x5000)
        for i, (vertex, material) in enumerate(((0, 9), (4, 5), (8, 8))):
            put(SCENE - 256 + 0x5000 + 16 * i, vertex, 0, material, 0)
            for k, (x, y) in enumerate(QUAD):
                uc.mem_write(SCENE - 256 + 0x2660 + 6 * (vertex + k), struct.pack("<3h", x, y, 7))
        for side, (team, (category, club, year)) in enumerate(((HOME, home), (AWAY, away))):
            put(team + 0x128, category)
            put(team + 0x10C, 0x3009000 + 16 * side)
            uc.mem_write(0x3009000 + 16 * side, f"{club:02d}\0".encode("utf-16le"))
            put(0xE60210 + 4 * side, year)
        asked = []
        for side, mark in enumerate(MARKS.values()):          # P8 pictures with four colours of the Giants' word, the rest empty
            put(mark + 8, 0x300C000 + 0x400 * side, 0x7710029 | picture << 8)
            put(0x300C000 + 0x400 * side, *palette)

        def hook(u, at, _size, _):
            if at == 0x449E0:
                name = u.reg_read(x86.UC_X86_REG_ECX)
                if name == 0xE614B8:                          # the scorebar's own pictures
                    at = get(u.reg_read(x86.UC_X86_REG_ESP) + 4)[0]
                    self.assertEqual(bytes(uc.mem_read(at, 14)), "sb--h0\0".encode("utf-16le"))
                    u.reg_write(x86.UC_X86_REG_EAX, NONE)
                    return
                asked.append((name, u.reg_read(x86.UC_X86_REG_EDX), get(u.reg_read(x86.UC_X86_REG_ESP) + 4)[0]))
                u.reg_write(x86.UC_X86_REG_EAX, MARKS[name] if loaded else 0)
            if at == 0x68D70:
                u.reg_write(x86.UC_X86_REG_EAX, empty[(HOME, AWAY).index(u.reg_read(x86.UC_X86_REG_ECX))])
        uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        keep = {x86.UC_X86_REG_EBX: 11, x86.UC_X86_REG_ESI: 12, x86.UC_X86_REG_EDI: 13, x86.UC_X86_REG_EBP: 14}
        for register, value in keep.items():
            uc.reg_write(register, value)
        put(0x7008000, 0x7001000)
        uc.reg_write(x86.UC_X86_REG_ESP, 0x7008000)
        uc.emu_start(CODE, 0x7001000, count=60000)
        self.assertEqual(uc.reg_read(x86.UC_X86_REG_EIP), 0x7001000)
        self.assertEqual(uc.reg_read(x86.UC_X86_REG_ESP), 0x7008004)
        self.assertEqual({r: uc.reg_read(r) for r in keep}, keep)
        self.assertTrue(all(row[1:] == (0x52545854, 0xE85934) for row in asked))
        if colours is not None:
            colours.extend(get(0x300C000 + 0x400 * side, 256) for side in (0, 1))
        corners = [[struct.unpack("<3h", uc.mem_read(SCENE - 256 + 0x2660 + 6 * (v + k), 6)) for k in range(4)] for v in (0, 4, 8)]
        return get(space.DATA_VA, 10), [get(0x3008000 + n * 128 + 0x30)[0] for n in (3, 10)], corners

    def test_two_old_clubs_get_their_marks_and_colours(self):
        state, marks, corners = self.run_code((4, 23, 1), (4, 28, 9))              # St. Louis at home, Tennessee 1999
        self.assertEqual(state[:4], (SCENE, 1, MARKS[0xE85928], MARKS[0xE85940]))
        self.assertEqual(marks, [MARKS[0xE85928], MARKS[0xE85940]])
        self.assertEqual((state[4], state[6]), (0xFF1F4A86, 0xFF8A7048))
        self.assertEqual(state[8], 0xFF000000 | ((0x1F4A86 & 0xFEFEFE) >> 1) + 0x7F7F7F)
        self.assertEqual((state[5], state[7], state[9]), (2, 4, 6))                 # Tennessee keeps today's colours
        self.assertEqual(corners[0], [(x, y, 7) for x, y in QUAD])
        for part in corners[1:]:
            for (x, y, z), (_x, y0), want in zip(part, QUAD, STAR):
                self.assertLessEqual(abs(x - want), 1)
                self.assertEqual((y, z), (y0, 7))

    def test_the_giants_blue_word_becomes_white(self):
        for home, white, options in (((4, 18, 2), 1, {}), ((4, 18, 3), 1, {}), ((4, 18, 6), 1, {}), ((4, 18, 9), 0, {}), ((4, 17, 6), 0, {}),
                                     ((4, 18, 2), 0, dict(picture=0x0C)), ((0, 18, 2), 1, {}), ((0, 18, 0), 0, {})):
            with self.subTest(home=home, **options):
                self.run_code(home, (4, 28, 9), colours=(seen := []), **options)
                self.assertEqual(seen[0], WHITE if white else PALETTE)
                self.assertEqual(seen[1], PALETTE)

    def test_the_saints_dark_lily_becomes_gold(self):
        """The gold of their 2006 uniform's own file; the white rim, the shadow and the empty ground stay."""
        dark, gold = ((body, 0xFEF9F9F9, 0xBF383838, 0x00808080) + (0,) * 252 for body in (0xFE18212F, 0xFED1B883))
        self.run_code((4, 17, 2), (0, 17, 4), colours=(seen := []), palette=dark)
        self.assertEqual(seen, [gold, gold])
        self.run_code((4, 17, 6), (4, 23, 2), colours=(seen := []), palette=dark)
        self.assertEqual(seen, [dark, dark])

    def test_a_number_the_game_reads_otherwise_counts_as_the_game_reads_it(self):
        # Redskins '87 with a 0 out of an old save: the reader answers 11, their own uniform (seen in the running game, 12/25)
        state, marks, _corners = self.run_code((0, 29, 1), (4, 29, 0), read=(None, 11))
        self.assertEqual((state[2:4], marks), ((0x1111, MARKS[0xE85940]), [0, MARKS[0xE85940]]))

    def test_a_team_without_a_picture_gets_its_loaded_mark_and_its_menu_colour(self):
        for sides, empty in (((2, 51, 0), (2, 85, 0)), {0: 0xFF2C1616, 1: 0xFFC8102E}), (((2, 51, 0), (1, 28, 0)), {0: 0xFF102080}), (((3, 40, 0), (0, 5, 0)), {0: 0xFF0A0A0A}):
            with self.subTest(sides):
                state, marks, corners = self.run_code(*sides, empty=empty)
                for side in (0, 1):
                    if side not in empty:                                       # the NFL club beside it stays as it was
                        self.assertEqual((state[2 + side], state[4 + side], state[6 + side], state[8 + side]), ((0x1111, 0x2222)[side], 1 + side, 3 + side, 5 + side))
                        self.assertEqual(corners[1 + side], [(x, y, 7) for x, y in QUAD])
                        continue
                    colour = [empty[side] >> at & 255 for at in (16, 8, 0)]
                    want = lambda top: int.from_bytes(bytes([255] + [top if max(colour) < 48 else c * top // max(colour) for c in colour]), "big")
                    self.assertEqual((state[2 + side], marks[side]), (tuple(MARKS.values())[side],) * 2)
                    self.assertEqual((state[4 + side], state[6 + side]), (want(219), want(128)))
                    self.assertEqual(state[8 + side], 0xFF000000 | ((want(219) & 0xFEFEFE) >> 1) + 0x7F7F7F)
                    self.assertLessEqual(max(abs(x - w) for (x, _y, _z), w in zip(corners[1 + side], STAR)), 1)

    def test_everything_else_stays_as_the_scorebar_made_it(self):
        plain = (SCENE, 1, 0x1111, 0x2222, 1, 2, 3, 4, 5, 6)
        for name, sides, options in (("today's clubs", ((1, 23, 1), (1, 28, 1)), {}), ("created", ((2, 23, 1), (2, 8, 1)), {}),
                                     ("today's uniform", ((4, 23, 0), (4, 25, 0)), {}),
                                     ("mark not loaded", ((4, 23, 1), (4, 28, 1)), dict(loaded=False)),
                                     ("another program's data", ((4, 23, 1), (4, 28, 1)), dict(scorebar=False))):
            with self.subTest(name):
                state, marks, corners = self.run_code(*sides, **options)
                self.assertEqual((state, marks), (plain, [0, 0]))
                self.assertEqual(corners, [[(x, y, 7) for x, y in QUAD]] * 3)
        state, _marks, _corners = self.run_code((4, 23, 1), (4, 28, 1), active=0)
        self.assertEqual(state[2:], plain[2:])


if __name__ == "__main__":
    unittest.main()
