"""b82: MyNFL with a small y in the game's own menus (nfl2k5_small_y): the letter, the seven texts, the disc and the build's hook."""
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

from mod_editor.core import mod_build, nfl2k5_first_person_helmet as helmet, nfl2k5_historic_styles as styles
from mod_editor.core import nfl2k5_modern_naming as naming, nfl2k5_small_y as small_y
from mod_editor.core import nfl2k5_rdata_sites as rdata, platform_compat
from tests.mod_editor import test_nfl2k5_widescreen_polish as polish

XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or polish.XBE)
DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", "ESPN NFL 2K5 (USA).xiso.iso"))


class LetterTests(unittest.TestCase):
    def test_the_same_letter_on_every_computer(self):
        found = {name: hashlib.sha256(b"".join(small_y.draw(font[4]))).hexdigest()[:16] for name, font in small_y.FONTS.items()}
        self.assertEqual(found, LETTERS)

    def test_a_small_letter_with_its_tail_under_the_line(self):
        for name, font in small_y.FONTS.items():
            rows = small_y.draw(font[4])
            self.assertEqual(len(rows), small_y.TALL)
            self.assertTrue(rows[0][0] and rows[0][-1] and not rows[0][len(rows[0]) // 2], name)       # two arms, open at the top
            self.assertTrue(all(any(row) for row in rows), name)                                      # to the end of the tail
            self.assertFalse(any(row[-1] for row in rows[6:]), name)


@unittest.skipUnless(XBE.is_file(), "set NFL2K5_RETAIL_XBE to the original default.xbe")
class TextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.plain = naming.apply(cls.retail)[0]

    def test_seven_texts_and_nothing_else(self):
        self.assertEqual((small_y.texts_status(self.retail), small_y.texts_status(self.plain)), ("foreign", "plain"))
        new = small_y.set_texts(self.plain, True)
        self.assertEqual((small_y.texts_status(new), naming.status(new)), ("applied", "applied"))
        self.assertEqual(small_y.set_texts(new, False), self.plain)
        self.assertEqual(small_y.set_texts(new, True), new)
        changed = {i for i, (a, b) in enumerate(zip(self.plain, new)) if a != b}
        names = {rdata.offset_of(new, va) + 2 * text.index("y") for va, text in (
            (0xE7D5B0, "MyNFL"), (0xE7DACC, "MyNFL"), (0xE7DFE4, "MyNFL"), (0xE7F954, "Save My"), (0xE9ACF4, "MyNFL"), (0xE9CD18, "MyNFL"), (0xEB98D0, "MyNFL"))}
        self.assertTrue(names <= changed)
        self.assertLessEqual(len(changed - names), 20)                      # the section's own checksum
        self.assertEqual(naming.apply(new)[0], self.plain)                  # the names' own step puts its plain ones back
        self.assertEqual(naming.apply(new, enabled=False, original=self.retail)[0], self.retail)

    def test_a_strange_name_is_refused(self):
        strange = bytearray(self.plain)
        strange[rdata.offset_of(self.plain, 0xE7D5B0) + 2] = ord("i")
        self.assertEqual(small_y.texts_status(strange), "foreign")
        with self.assertRaises(small_y.SmallYError):
            small_y.set_texts(bytes(strange), True)


@unittest.skipUnless(DISC.is_file() and XBE.is_file(), "set NFL2K5_RETAIL_XISO and NFL2K5_RETAIL_XBE to the original game")
class DiscTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with styles.Source(DISC) as disc:
            cls.outer = disc.get(helmet.FONTS)
        cls.plain = naming.apply(XBE.read_bytes())[0]
        cls.changes = small_y.font_changes(cls.outer)
        new = bytearray(cls.outer)
        for at, _before, after in cls.changes:
            new[at:at + len(after)] = after
        cls.new = bytes(new)

    def test_four_fonts_one_letter_more_and_every_other_as_it_was(self):
        from nfl_txtr import unswizzle_2d
        self.assertEqual((small_y.fonts_status(self.outer), small_y.fonts_status(self.new)), ("retail", "applied"))
        self.assertEqual((len(self.changes), small_y.font_changes(self.new)), (4, []))
        old, new = small_y._fonts(self.outer), small_y._fonts(self.new)
        for name, (_digest, width, height, (left, top), pen) in small_y.FONTS.items():
            a, b = old[name][1], new[name][1]
            self.assertEqual(len(a), len(b))
            system = len(a) - 1024 - width * height
            _head, _ranges, letters = small_y._places(b)
            self.assertEqual(a[letters:letters + 94 * 96], b[letters:letters + 94 * 96])              # ! to ~
            record = letters + 94 * 96
            self.assertEqual(struct.unpack_from("<I", b, record), struct.unpack_from("<I", b, letters + (ord("v") - 0x21) * 96))
            corner = lambda sign: struct.unpack_from("<16f", b, letters + (ord(sign) - 0x21) * 96 + 16)
            (x0, y0), (x1, y1) = corner("v")[:2], corner("v")[12:14]          # the four corners in the order of the font's own letters
            self.assertEqual([(x == x1, y == y1) for x, y in zip(corner("v")[::4], corner("v")[1::4])],
                             [(x == x0 + len(small_y.draw(pen)[0]), y == 29) for x, y in zip(corner("\x7f")[::4], corner("\x7f")[1::4])])
            self.assertEqual({(x, y) for x, y in zip(corner("\x7f")[::4], corner("\x7f")[1::4])},
                             {(x, y) for x in (x0, x0 + len(small_y.draw(pen)[0])) for y in (10, 29)})
            before, after = (unswizzle_2d(x[system:system + width * height], width, height, 1) for x in (a, b))
            rows = small_y.draw(pen)
            for y in range(height):
                line = bytearray(before[y * width:(y + 1) * width])
                if top <= y < top + small_y.TALL:
                    line[left:left + len(rows[0])] = rows[y - top]
                self.assertEqual(bytes(line), after[y * width:(y + 1) * width], (name, y))
            self.assertEqual(a[-1024:], b[-1024:])

    def test_the_narrow_font_shows_its_own_y(self):
        a, b = (small_y._fonts(outer)["font3"][1] for outer in (self.outer, self.new))
        _head, _ranges, letters = small_y._places(b)
        y, sign = letters + (ord("y") - 0x21) * 96, letters + 94 * 96
        self.assertEqual(b[sign:sign + 96], a[y:y + 96])
        changed = [i for i, (p, q) in enumerate(zip(a, b)) if p != q]
        self.assertEqual([i for i in changed if not sign <= i < sign + 96], [0x32, 0xF2])         # the last sign, twice: no picture
        self.assertEqual([c.offset for c, _d in small_y._fonts(self.new).values()], [c.offset for c, _d in small_y._fonts(self.outer).values()])
        others = [at for at, _before, _after in self.changes]
        self.assertEqual(others, sorted(others))
        kept = bytearray(self.new)
        for at, before, _after in self.changes:
            kept[at:at + len(before)] = before
        self.assertEqual(bytes(kept), self.outer)                                                  # and not a byte beside the four

    def disc(self, outer, xbe, times=1):
        """apply_to_image over a file of global.iff and the program behind it; (its answer, global.iff, the program) after it"""
        size = len(outer)

        class Archive:
            entries = [None, None, None, mock.Mock(virtual_offset=0, size=size)]

            def __init__(self, path, writable=False):
                self.file = open(path, "r+b" if writable else "rb", buffering=0)
                self._fd = self.file.fileno()

            def __enter__(self): return self

            def __exit__(self, *_): self.file.close()

            def read(self, at, n): return platform_compat.pread(self._fd, n, at)

            def write(self, at, data): return platform_compat.pwrite(self._fd, data, at)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "disc"
            path.write_bytes(outer + xbe)
            from mod_editor.core import nfl2k5_roster_records as records, nfl2k5_throw_tuning as tuning
            with mock.patch.object(records, "_outer_image", lambda: Archive), \
                    mock.patch.object(tuning, "image_xbe_extent", lambda fd, end: (size, len(xbe))):
                answers = [small_y.apply_to_image(path) for _ in range(times)]
                state = small_y.image_status(path)
            data = path.read_bytes()
        return answers, state, data[:size], data[size:]

    def test_the_disc(self):
        answers, state, outer, xbe = self.disc(self.outer, self.plain, 2)
        self.assertEqual((state, outer == self.new, naming.status(xbe), small_y.texts_status(xbe)), ("applied", True, "applied", "applied"))
        self.assertEqual([(a["state"], a["changed_spans"]) for a in answers], [("applied", 11), ("applied", 0)])

    def test_the_new_menus_and_mycareer_go_without_it(self):
        from mod_editor.core import nfl2k5_menu_look as menu_look, nfl2k5_my_career as my_career, nfl2k5_my_career_mode as mode
        self.assertEqual(mode.GAP, small_y.SIGN)                            # why: in MyCareer's labels the sign is a gap between words
        signed = small_y.set_texts(self.plain, True)
        self.assertTrue(small_y.wanted(self.plain) and small_y.wanted(signed))
        for owner in (menu_look, my_career):
            for found in ("applied", "previous", "foreign"):
                with mock.patch.object(owner, "status", return_value=found):
                    self.assertFalse(small_y.wanted(self.plain))
            with mock.patch.object(owner, "status", return_value="applied"):
                answers, _state, outer, xbe = self.disc(self.outer, self.plain)     # such a disc stays byte for byte
                self.assertEqual((answers[0]["state"], outer == self.outer, xbe == self.plain), ("left", True, True))
                answers, state, outer, xbe = self.disc(self.new, signed, 2)         # one made of a disc with the sign: all back
                self.assertEqual((answers[0]["state"], answers[1]["state"], state, xbe == self.plain), ("plain", "left", "plain", True))
                self.assertEqual({n: d for n, (_c, d) in small_y._fonts(outer).items()}, {n: d for n, (_c, d) in small_y._fonts(self.outer).items()})
                self.assertEqual((small_y.fonts_status(outer), len(outer)), ("retail", len(self.outer)))

    def test_other_fonts_or_names_stay(self):
        strange = bytearray(self.new)
        at, before, after = self.changes[0]
        strange[at:at + len(after)] = self.outer[at:at + len(before)]       # one font without the letter
        answers, _state, outer, xbe = self.disc(bytes(strange), self.plain)
        self.assertEqual((answers[0]["state"], outer == strange, xbe == self.plain), ("left", True, True))
        answers, _state, outer, xbe = self.disc(self.outer, XBE.read_bytes())
        self.assertEqual((answers[0]["state"], outer == self.outer, xbe == XBE.read_bytes()), ("left", True, True))
        answers, _state, _outer, xbe = self.disc(bytes(strange), small_y.set_texts(self.plain, True))
        self.assertEqual((answers[0]["state"], xbe == self.plain), ("plain", True))                 # no sign without its letter


class BuildTests(unittest.TestCase):
    def test_the_step(self):
        for texts, called in (("foreign", False), ("plain", True), ("applied", True)):
            receipt = {"steps": [], "result": {}}
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(mod_build, "_xbe_bytes", return_value=b"x"), \
                    mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), \
                    mock.patch.object(small_y, "texts_status", return_value=texts), \
                    mock.patch.object(small_y, "apply_to_image", return_value=dict(state="applied")) as apply:
                target = Path(folder) / "t"
                target.write_bytes(b"0")
                mod_build._apply_small_y(target, receipt, lambda *a: None)
            self.assertEqual((apply.called, receipt["result"]), (called, {"small_y": "applied"} if called else {}))


LETTERS = {"font5": "dc0021fb66a80618", "font6": "91bfb579b3007075", "font7": "18c66a2be17d8c89"}

if __name__ == "__main__":
    unittest.main()
