"""b82: today's helmet in First Person Football (nfl2k5_first_person_helmet): file, program and build wiring."""
import hashlib
import os
from pathlib import Path
import struct
import unittest
from unittest import mock

import numpy as np

from mod_editor.core import mod_build, nfl2k5_build_settings as settings, nfl2k5_first_person_helmet as helmet
from mod_editor.core import nfl2k5_historic_styles as styles
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_nfl2k5_widescreen_polish as polish

XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or polish.XBE)
DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", "ESPN NFL 2K5 (USA).xiso.iso"))
#: the scorebar with its league ticker up, 1706 x 960 picture, in the helmet's units (left, right, bottom, top)
BAR_BOX = ((408 - 853) / 853 * 320, (1297 - 853) / 853 * 320, 240 - 937 / 2, 240 - (836 - 45) / 2)


class OptionTests(unittest.TestCase):
    def test_build_option(self):
        self.assertIs(mod_build.BuildPlan("s", "t").first_person_helmet, False)
        for name in ("softdrink_basic", "softdrink_advanced"):
            self.assertIs(mod_build.PRESETS[name]["first_person_helmet"], False, name)
        full = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=128), "softdrink_experimental")
        lite = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_experimental")
        self.assertEqual((full.first_person_helmet, lite.first_person_helmet), (True, False))
        self.assertTrue(mod_build.BuildPlan("s", "t", first_person_helmet=True).wants_xbe_patch())
        self.assertIs(mod_build.availability()["first_person_helmet"], True)
        self.assertIn("first_person_helmet", settings.FEATURE_KEYS)

    def test_off_touches_nothing(self):
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=AssertionError("read")):
            mod_build._apply_first_person_helmet(mod_build.BuildPlan("s", "t"), Path("t"), receipt, lambda *a: None)
        self.assertEqual(receipt, {"steps": [], "result": {}})

    def test_the_picture_is_dark_and_plain_where_the_name_stands(self):
        image = helmet.picture()
        self.assertEqual((image.shape, image.dtype), ((128, 256), np.uint8))
        self.assertLess(image.max(), 125)
        rows = slice(int((320 - 242) / 186 * 128), int((320 - 200) / 186 * 128))
        self.assertLess(np.ptp(image[rows, :int(110 / 384 * 256)].astype(int)), 12)


@unittest.skipUnless(XBE.is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class ProgramTests(unittest.TestCase):
    def test_apply_restore_and_refusal(self):
        old = XBE.read_bytes()
        self.assertEqual(helmet.status(old), "retail")
        new, receipt = helmet.apply(old)
        self.assertEqual((helmet.status(new), len(new), receipt["code_bytes"]), ("applied", len(old), 0))
        self.assertEqual(helmet.apply(new)[0], new)
        self.assertEqual(helmet.restore(new)[0], old)
        one = bytearray(old)
        one[XbeImage(old).offset(helmet.NAME_VA, 1)] ^= 1
        self.assertEqual(helmet.status(bytes(one)), "foreign")
        with self.assertRaises(helmet.HelmetError):
            helmet.apply(bytes(one))

    def test_a_new_pair_of_eyes_gets_the_same_strength_as_the_fade(self):
        """FUN_0007A230 writes the visor's color without a fade behind it (seen in the game: 44 percent after a change of player)."""
        old = XbeImage(XBE.read_bytes())
        new = XbeImage(helmet.apply(XBE.read_bytes())[0])
        for va, before, after in ((0x7A352, 0x70101818, 0x38101818), (0x7A365, 0x70586060, 0x1A586060)):
            self.assertEqual((old.read(va, 3), struct.unpack("<I", old.read(va + 3, 4))[0]), (b"\xc7\x40\x18", before))
            self.assertEqual((new.read(va, 3), struct.unpack("<I", new.read(va + 3, 4))[0]), (b"\xc7\x40\x18", after))

    @unittest.skipUnless(polish.u, "needs unicorn")
    def test_the_fade_on_a_processor(self):
        """FUN_00079610 for a visor and a bar at three strengths: only the visor's strength differs from the original."""
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL
        from unicorn.x86_const import UC_X86_REG_ESP
        old = XBE.read_bytes()

        def run(payload, visor, fade):
            cpu, image = Uc(UC_ARCH_X86, UC_MODE_32), XbeImage(payload)
            cpu.mem_map(0x10000, 0xC00000, UC_PROT_ALL)
            for va, size in ((0x77000, 0x3000), (0x4E4000, 0xA000)):
                cpu.mem_write(va, image.read(va, size))
            cpu.mem_map(0x2000000, 0x10000, UC_PROT_ALL)
            scene, table, stack, end = 0x2000000, 0x2001000, 0x2008000, 0x2000F00
            cpu.mem_write(scene + 0x1C, struct.pack("<II", 2, table))
            cpu.mem_write(table + 8, bytes((0, 0xFF)))
            cpu.mem_write(table + 0x18, struct.pack("<I", 0x70586060))
            cpu.mem_write(table + 0x80 + 0x18, struct.pack("<I", 0xFF828282))
            cpu.mem_write(0xB5EB30, struct.pack("<I", scene))
            cpu.mem_write(0xB5EB40, struct.pack("<I", visor))
            cpu.mem_write(stack, struct.pack("<If", end, fade))
            cpu.reg_write(UC_X86_REG_ESP, stack)
            cpu.emu_start(0x79610, end, count=2000)
            self.assertIn(cpu.reg_read(UC_X86_REG_ESP), (stack + 4, stack + 8))
            return [struct.unpack("<I", cpu.mem_read(table + k + 0x18, 4))[0] for k in (0, 0x80)], bytes(cpu.mem_read(0xB5F390, 4))

        new = helmet.apply(old)[0]
        for fade in (1.0, .5, 0.0):
            for visor, full in ((1, helmet.CLEAR), (2, helmet.DARK)):
                (before, bar), name = run(old, visor, fade)
                (after, bar_after), name_after = run(new, visor, fade)
                self.assertEqual((before >> 24, after >> 24), (int(112 * fade), int(full * fade)))
                self.assertEqual((before & 0xFFFFFF, bar, name), (after & 0xFFFFFF, bar_after, name_after))


@unittest.skipUnless(DISC.is_file(), "set NFL2K5_RETAIL_XISO to the original disc")
class FileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with styles.Source(DISC) as disc:
            cls.old, cls.fonts = disc.get(helmet.FILE), disc.get(helmet.FONTS)
        cls.new, cls.receipt = helmet.build_file(cls.old, cls.fonts)
        cls.scenes, cls.tx = helmet._tools()

    def piece(self, data, index):
        chunk = self.tx.parse_chunks(data, allow_trailing=True)[index]
        return chunk, self.tx.decode_chunk(data, chunk)[0]

    def test_size_memory_and_the_other_pieces(self):
        self.assertEqual((helmet.file_status(self.old), helmet.file_status(self.new)), ("retail", "applied"))
        self.assertEqual(len(self.new), len(self.old))
        self.assertLess(self.receipt["memory_after"], self.receipt["memory_before"])
        a, b = (self.tx.parse_chunks(d, allow_trailing=True) for d in (self.old, self.new))
        for i, (x, y) in enumerate(zip(a, b)):
            self.assertEqual((x.kind, x.offset, x.end_offset), (y.kind, y.offset, y.end_offset))
            if i not in (helmet.SCENE, helmet.CHARGE, helmet.FONT):
                self.assertEqual(self.old[x.offset:x.end_offset], self.new[y.offset:y.end_offset], i)
        self.assertEqual(helmet.build_file(self.old, self.fonts)[0], self.new)
        with self.assertRaises(helmet.HelmetError):
            helmet.build_file(self.new, self.fonts)

    def test_beside_the_scoreboard_art_of_the_espn_boards(self):
        """That step rewrites piece 5 at its fixed place, before or after this one."""
        five = self.tx.parse_chunks(self.old, allow_trailing=True)[5]
        art = bytearray(self.old)
        art[five.offset + 40:five.end_offset] = bytes(five.end_offset - five.offset - 40)
        self.assertEqual(helmet.file_status(bytes(art)), "retail")
        new = helmet.build_file(bytes(art), self.fonts)[0]
        self.assertEqual(helmet.file_status(new), "applied")
        self.assertEqual(new[:five.offset] + new[five.end_offset:], self.new[:five.offset] + self.new[five.end_offset:])

    def test_shapes_keep_their_points_and_materials(self):
        before, after = (self.scenes.parse(raw, chunk.system_bytes) for chunk, raw in (self.piece(d, helmet.SCENE) for d in (self.old, self.new)))
        self.assertEqual([bytes(m.record[4:]) for m in before.materials], [bytes(m.record[4:]) for m in after.materials])
        for name in ("faceshield", "pad", "bar"):
            x, y = before.shape(name), after.shape(name)
            self.assertEqual([len(s or b"") for s in x.streams], [len(s or b"") for s in y.streams], name)
            self.assertEqual([s.words for s in x.submeshes], [s.words for s in y.submeshes], name)
        self.assertEqual(before.shape("faceshield").streams, after.shape("faceshield").streams)

    def test_the_bars_leave_the_scorebar_free_and_reach_the_edge(self):
        chunk, raw = self.piece(self.new, helmet.SCENE)
        bar = self.scenes.parse(raw, chunk.system_bytes).shape("bar")
        points = helmet._points(bar, "bar")[0]
        left, right, low, high = BAR_BOX
        inside = 0
        for sub in bar.submeshes:
            for _mode, index in self.scenes.decode_words(sub.words):
                for k in range(len(index) - 2):
                    if len(set(map(tuple, points[index[k:k + 3]].tolist()))) < 3:
                        continue                                    # the empty triangles that join two strips
                    corner = points[index[k:k + 3]][:, :2]
                    for u in np.linspace(0, 1, 9):
                        for v in np.linspace(0, 1 - u, 9):
                            x, y = corner[0] * (1 - u - v) + corner[1] * u + corner[2] * v
                            inside += left < x < right and low < y < high
        self.assertEqual(inside, 0)
        self.assertLess(points[:, 0].min(), -320)
        self.assertGreater(points[:, 0].max(), 320)

    def test_the_edge_over_the_field_is_one_curve_and_hides_nothing_more(self):
        """Edge between pads and field, from the middle to the side: no step beside the brow, nowhere lower than with the plain lift."""
        def edge(rim):
            decoded, chunk = self.piece(self.old, helmet.SCENE)[1], self.piece(self.old, helmet.SCENE)[0]
            with mock.patch.object(helmet, "_rim", rim):
                shape = helmet._scene(decoded, chunk.system_bytes).shape("pad")
            points = helmet._points(shape, "pad")[0]
            low = np.full(321, 999.0)
            for sub in shape.submeshes:
                for _mode, index in self.scenes.decode_words(sub.words):
                    for k in range(len(index) - 2):
                        if len(set(index[k:k + 3])) < 3:
                            continue
                        corner = points[index[k:k + 3]][:, :2]
                        for (ax, ay), (bx, by) in zip(corner, np.roll(corner, -1, axis=0)):
                            if ax != bx:
                                at = np.arange(max(0, np.ceil(min(ax, bx))), min(320, np.floor(max(ax, bx))) + 1).astype(int)
                                low[at] = np.minimum(low[at], ay + (by - ay) * (at - ax) / (bx - ax))
            return low
        old, new = edge(lambda q, piece: None), edge(helmet._rim)
        self.assertGreater((new - old).min(), -.75)
        self.assertGreater(np.diff(old).max(), .05)                 # the old edge went up again beside the brow
        self.assertLess(np.diff(new).max(), .05)

    def test_the_charge_bar(self):
        """Colors and the rim's width only; the game finds its fill by the material's name and moves the fill's picture."""
        before, after = (self.scenes.parse(raw, chunk.system_bytes) for chunk, raw in (self.piece(d, helmet.CHARGE) for d in (self.old, self.new)))
        self.assertEqual([m.name for m in after.materials], ["blueback", "shadow", "red_yellow_bar", "blue_bar"])
        for x, y, (_name, old, new) in zip(before.materials, after.materials, helmet.CHARGE_COLORS):
            self.assertEqual((bytes(x.record[4:24]), bytes(x.record[28:])), (bytes(y.record[4:24]), bytes(y.record[28:])))
            self.assertEqual((struct.unpack_from("<I", x.record, 24)[0], struct.unpack_from("<I", y.record, 24)[0]), (old, new))
        x, y = before.shape("blue_icon"), after.shape("blue_icon")
        self.assertEqual([s.words for s in x.submeshes], [s.words for s in y.submeshes])
        self.assertEqual(x.streams[1:], y.streams[1:])
        a, b = (np.frombuffer(s.streams[0], "<i2").reshape(-1, 3).astype(int) for s in (x, y))
        self.assertTrue((abs(b) <= abs(a) + 1).all())               # nothing grows
        self.assertTrue((a[196:] == b[196:]).all())                 # the fill stays where it is

    def test_letters(self):
        chunk, font = self.piece(self.new, helmet.FONT)
        _old_chunk, old = self.piece(self.old, helmet.FONT)
        self.assertEqual(font[32:66], (helmet.FONT_NAME + "\0").encode("utf-16le"))
        self.assertAlmostEqual(helmet._middle(font), helmet._middle(old), places=3)
        _at, records, first = helmet._glyphs(font)
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ'-. ":
            self.assertGreater(struct.unpack_from("<I", font, records[ord(letter) - first])[0], 0, letter)
        self.assertLessEqual(chunk.end_offset, len(self.new))

    def disc(self, store):
        """The archive's reader and writer over two files: FirstPerson.iff at 0, global.iff behind it."""
        fonts, size = self.fonts, len(self.old)

        class Archive:
            entries = [mock.Mock(name_id=styles.name_id(helmet.FILE), virtual_offset=0, size=size),
                       mock.Mock(name_id=styles.name_id(helmet.FONTS), virtual_offset=size, size=len(fonts))]

            def __init__(self, *_a, **_k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return None

            def read(self, at, count):
                return bytes((bytes(store) + fonts)[at:at + count])

            def write(self, at, data):
                store[at:at + len(data)] = data
                return len(data)
        return mock.patch("tools.nfl2k5_playbook_position_recode.OuterImage", Archive)

    def test_a_disc_is_written_and_read_back(self):
        store = bytearray(self.old)
        with self.disc(store):
            done = helmet.apply_to_image("disc")
            again = helmet.apply_to_image("disc")
        self.assertEqual((bytes(store), done["state"], again["changed_bytes"]), (self.new, "applied", 0))
        self.assertEqual(done["sha256"], hashlib.sha256(self.new).hexdigest())

    @unittest.skipUnless(XBE.is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
    def test_the_build_step(self):
        """Program and file together, a second time the same bytes, and a disc with only one of the two is refused."""
        store, program = bytearray(self.old), {"xbe": XBE.read_bytes()}
        plan = mod_build.BuildPlan("s", "t", first_person_helmet=True)
        with self.disc(store), mock.patch.object(mod_build, "_xbe_bytes", lambda path: program["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda path, data: program.update(xbe=data)), \
                mock.patch.object(mod_build.tt, "is_disc_image", return_value=True):
            for _ in range(2):
                receipt = {"steps": [], "result": {}}
                mod_build._first_person_helmet_preflight(Path("s"), lambda *a: None)
                mod_build._apply_first_person_helmet(plan, Path("t"), receipt, lambda *a: None)
                self.assertEqual(receipt["result"], {"first_person_helmet": "applied"})
                self.assertEqual((bytes(store), helmet.status(program["xbe"])), (self.new, "applied"))
            program["xbe"] = XBE.read_bytes()
            with self.assertRaisesRegex(ValueError, "is not the one this option knows"):
                mod_build._first_person_helmet_preflight(Path("s"), lambda *a: None)
        with mock.patch.object(mod_build.tt, "is_disc_image", return_value=False), self.assertRaisesRegex(ValueError, "disc image"):
            mod_build._first_person_helmet_preflight(Path("s"), lambda *a: None)


if __name__ == "__main__":
    unittest.main()
