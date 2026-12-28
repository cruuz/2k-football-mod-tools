"""b81: the picture over the whole screen (nfl2k5_full_picture): bytes, build wiring and the game's own code run on a CPU."""
import os
from pathlib import Path
import struct
import unittest
from unittest import mock

from mod_editor.core import mod_build, nfl2k5_build_settings as settings, nfl2k5_console_memory as memory
from mod_editor.core import nfl2k5_full_picture as full, nfl2k5_widescreen as wide, nfl2k5_widescreen_menus as menus
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_nfl2k5_widescreen_polish as polish

XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE") or polish.XBE)
SHAPES = {"4:3": 4 / 3, "16:9": 16 / 9}


class OptionTests(unittest.TestCase):
    def test_build_option(self):
        self.assertIs(mod_build.BuildPlan(Path("s"), Path("t")).full_picture, False)
        for name in ("softdrink_basic", "softdrink_advanced"):
            self.assertIs(mod_build.PRESETS[name]["full_picture"], False, name)
        self.assertIs(mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=128), "softdrink_experimental").full_picture, True)
        self.assertIs(mod_build.availability()["full_picture"], True)
        self.assertTrue(mod_build.BuildPlan(Path("s"), Path("t"), full_picture=True).wants_xbe_patch())
        self.assertIn("full_picture", settings.FEATURE_KEYS)

    def test_not_for_consoles(self):
        self.assertIn("full_picture", memory.requires_128())
        lite = mod_build.apply_preset(mod_build.BuildPlan("s", "t", console_memory=64), "softdrink_experimental")
        self.assertIs(lite.full_picture, False)

    def test_the_widescreen_step_alone_keeps_its_bytes(self):
        for aspect in wide.ASPECTS:
            self.assertEqual(len(wide.cave_bytes(aspect)), wide.DATA_SIZE)
            self.assertEqual(len(wide.cave_bytes(aspect, full=True)), wide.DATA_SIZE)
            self.assertEqual(len(wide.code_bytes(aspect, full=True)), wide.CODE_CAVE_SIZE)


@unittest.skipUnless(XBE.is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class ByteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.wide = wide.apply(cls.retail)[0]
        cls.menus = menus.apply(cls.wide)[0]

    def test_an_older_widescreen_disc_is_brought_up_to_date(self):
        from tests.mod_editor.test_b81_widescreen_shape import v3
        for name, old, new in (("alone", v3(self.retail), self.wide),
                               ("with the 4:3 menus", menus.apply(v3(self.retail))[0], self.menus)):
            with self.subTest(name):
                self.assertNotEqual(old, new)
                self.assertEqual(full.status(old), "retail")
                self.assertEqual(full.apply(old)[0], full.apply(new)[0])

    def test_the_widescreen_step_leaves_a_full_picture_source_alone(self):
        patched = full.apply(self.wide)[0]
        self.assertEqual(wide.apply(patched)[0], patched)
        self.assertEqual(full.restore(wide.apply(patched)[0])[0], self.wide)

    def test_apply_replay_and_restore(self):
        for name, source in (("retail", self.retail), ("16:9", self.wide), ("16:9 and 4:3 menus", self.menus),
                             ("21:9", wide.apply(self.retail, "21:9")[0] if "21:9" in wide.ASPECTS else self.wide)):
            with self.subTest(name):
                patched, receipt = full.apply(source)
                self.assertEqual((full.status(source), full.status(patched)), ("retail", "applied"))
                self.assertEqual(wide.status(patched), wide.status(source))
                self.assertEqual(wide.applied_aspect(patched), wide.applied_aspect(source))
                self.assertEqual(menus.status(patched), menus.status(source))
                self.assertEqual(receipt["widescreen"], wide.applied_aspect(source))
                again, receipt = full.apply(patched)
                self.assertEqual(again, patched)
                self.assertTrue(receipt["already_applied"])
                self.assertEqual(full.restore(patched)[0], source)

    def test_the_routine_replaces_a_function_nobody_calls(self):
        image = XbeImage(self.retail)
        size = 33
        self.assertEqual(image.read(full.ROUTINE_VA + size, 15), b"\x90" * 15)
        text = next(s for s in image.sections if s.name == ".text")
        code = image.read(text.start, text.raw_size)
        for at in range(len(code) - 5):
            if code[at] in (0xE8, 0xE9):
                goal = text.start + at + 5 + struct.unpack_from("<i", code, at + 1)[0]
                self.assertFalse(full.ROUTINE_VA <= goal < full.ROUTINE_VA + size, hex(text.start + at))
        self.assertEqual(self.retail.count(struct.pack("<I", full.ROUTINE_VA)), 0)

    def test_the_intro_steps_still_read_a_disc_with_wide_films(self):
        # The Build page read "startup movies not retail" on every finished disc with the full picture: no other intro on it.
        from mod_editor.core import nfl2k5_intro_videos as intro
        patched = full.apply(self.wide)[0]
        self.assertEqual((intro.status(self.wide), intro.status(patched)), ("retail", "retail"))
        self.assertEqual(intro.status(intro.apply(patched)[0]), "applied")
        self.assertEqual(full.status(intro.apply(patched)[0]), "applied")
        for _label, va, _old, new in full.WIDE_SITES[1:3]:
            broken = bytearray(patched)
            broken[XbeImage(patched).offset(va, 4)] ^= 0x55
            self.assertEqual(intro.status(bytes(broken)), "foreign")

    @staticmethod
    def earlier(patched):
        """The same disc from a version before the places in LATER, checksums included."""
        from mod_editor.core.nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
        out = bytearray(patched)
        for label, va, old, _new in full.WIDE_SITES:
            if label in full.LATER:
                at = XbeImage(patched).offset(va, len(old))
                out[at:at + len(old)] = old
                section = _section_for_offset(_sections(bytes(out)), at)
                out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
        return bytes(out)

    def test_a_disc_from_an_earlier_version_is_brought_up_to_date(self):
        for source in (self.wide, self.menus):
            patched = full.apply(source)[0]
            old = self.earlier(patched)
            self.assertNotEqual(old, patched)
            self.assertEqual(full.status(old), "applied")
            fresh, receipt = full.apply(old)
            self.assertEqual(fresh, patched)
            self.assertEqual({e["label"] for e in receipt["edits"]}, set(full.LATER))
            self.assertEqual(full.restore(old)[0], source)

    def test_later_places_need_the_full_picture_and_widescreen(self):
        """One without the other keeps the original bytes there."""
        only_full, only_wide, both = full.apply(self.retail)[0], self.menus, full.apply(self.menus)[0]
        for label, va, old, new in full.WIDE_SITES:
            if label in full.LATER:
                with self.subTest(label):
                    self.assertEqual([XbeImage(x).read(va, len(old)) for x in (self.retail, only_full, only_wide, both)], [old, old, old, new])

    def test_foreign_and_older_widescreen_refuse(self):
        broken = []
        for _label, va, _old, _new in (*full.SITES, *full.WIDE_SITES):
            payload = bytearray(self.retail)
            payload[XbeImage(self.retail).offset(va, 4)] ^= 0x55
            broken.append(bytes(payload))
        older = bytearray(self.wide)
        older[XbeImage(self.wide).offset(wide.CODE_VA, 4) + 40] ^= 0x55
        for payload in (*broken, bytes(older)):
            self.assertEqual(full.status(payload), "foreign")
            for write in (full.apply, full.restore):
                with self.assertRaises(full.FullPictureError):
                    write(payload)

    def test_build_step_applies_and_off_restores(self):
        disc = {"xbe": self.menus}
        with mock.patch.object(mod_build, "_xbe_bytes", lambda path: disc["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda path, data: disc.update(xbe=data)):
            for on, before, wanted in ((False, {}, None), (True, {}, "applied"), (False, {}, "retail"),
                                       # an ordinary build's result starts as the inspection of the disc, this state included
                                       (False, {"full_picture": "retail"}, "retail"), (True, {"full_picture": "retail"}, "applied"),
                                       (False, {"full_picture": "applied"}, "retail")):
                receipt = {"steps": [], "result": dict(before)}
                mod_build._apply_full_picture(mod_build.BuildPlan(Path("s"), Path("t"), full_picture=on), Path("t"), receipt,
                                              lambda *a: None)
                self.assertEqual(receipt["result"].get("full_picture"), wanted)
        self.assertEqual(disc["xbe"], self.menus)


@unittest.skipUnless(polish.XBE.is_file() and polish.u, "needs the retail default.xbe and unicorn")
class CameraTests(polish.RetailExecutionTests):
    """The game's own camera set-up (0x66930 for 2D, 0x66B20 for 3D) and activation, run on the finished bytes."""

    @classmethod
    def setUpClass(cls):
        cls.retail = polish.XBE.read_bytes()
        cls.patched = {a: full.apply(wide.apply(cls.retail, a)[0])[0] for a in wide.ASPECTS}

    def prepared(self, payload, setup, flag=0):
        uc = self.load(payload)
        uc.mem_write(0xA6A9C4, struct.pack("<I", 0))                      # 480i
        uc.mem_write(0xA6A9F8, struct.pack("<I", flag))                   # the console's own widescreen setting
        self.execute(uc, 0x66900)                                         # the game reads it
        self.execute(uc, setup, ecx=self.SRC)
        return uc

    def picture(self, payload, setup, flag=0):
        """(pixels across, pixels up, x offset, y offset) per unit of the active camera."""
        uc = self.prepared(payload, setup, flag)
        self.activate(uc)
        m = self.f(uc, wide.ACTIVE_CAMERA_VA, 16)
        window = self.f(uc, wide.ACTIVE_CAMERA_VA + 0x250, 2) + self.f(uc, wide.ACTIVE_CAMERA_VA + 0x260, 2)
        clip = struct.unpack("<4H", uc.mem_read(wide.ACTIVE_CAMERA_VA + 0x200, 8))
        return m, window, clip

    def test_a_circle_is_round_in_the_game_world(self):
        retail4 = full.apply(self.retail)[0]
        for name, payload, flag, display in (("4:3", retail4, 0, "4:3"), ("16:9 step", self.patched["16:9"], 0, "16:9"),
                                             ("16:9 console setting", retail4, 1, "16:9"),
                                             ("both", self.patched["16:9"], 1, "16:9")):
            with self.subTest(name):
                m, window, clip = self.picture(payload, 0x66B20, flag)
                self.assertAlmostEqual(abs(m[0] / m[5]) * SHAPES[display] / 1.5, 1.0, delta=0.001)
                self.assertEqual(window, (full.LEFT_EDGE, 0.0, 720.0, 480.0))
                self.assertEqual(clip, (0, 719, 0, 479))

    def test_the_2d_layout_covers_the_frame(self):
        m, window, clip = self.picture(full.apply(self.retail)[0], 0x66930)
        left, right, top, bottom = m[12] - 320 * m[0], m[12] + 320 * m[0], m[13] + 224 * m[5], m[13] - 224 * m[5]
        for value, wanted in ((left, 0), (right, 720), (top, 0), (bottom, 480)):
            self.assertAlmostEqual(value, wanted, delta=0.1)
        self.assertEqual(clip, (0, 719, 0, 479))

    def test_the_layouts_corners_land_on_the_frames_corners(self):
        """Through view and projection: every overlay counts 0..640 x 0..448 from the upper left corner."""
        for name, payload, box in (("retail", self.retail, (40, 16, 680, 464)), ("4:3", full.apply(self.retail)[0], (0, 0, 720, 480)),
                                   ("16:9", self.patched["16:9"], (360 - 360 / 1.244444, 0, 360 + 360 / 1.244444, 480))):
            uc = self.prepared(payload, 0x66930)
            m = struct.unpack_from("<16f", self.activate(uc), 0xF0)
            for x, y, wx, wy in ((0, 0, box[0], box[1]), (640, 448, box[2], box[3]), (320, 224, 360, 240)):
                with self.subTest(name, corner=(x, y)):
                    self.assertAlmostEqual(x * m[0] + y * m[4] + m[12], wx, delta=0.1)
                    self.assertAlmostEqual(x * m[1] + y * m[5] + m[13], wy, delta=0.1)

    def test_the_bare_cameras_are_the_same_in_the_retail_picture(self):
        """Panel beside the call screen's live picture, its second frame, music editor: 0x2BC60 -> 0x66930 moves nothing."""
        bare, layout = (self.picture(self.retail, setup)[0] for setup in (0x2BC60, 0x66930))
        for at in (0, 5, 12, 13):
            self.assertAlmostEqual(bare[at], layout[at], delta=0.01)
        for va in (0x71BED, 0xAC3EE, 0x359A05):
            for payload, target in ((self.retail, 0x2BC60), (self.patched["16:9"], 0x66930)):
                raw = XbeImage(payload).read(va, 5)
                self.assertEqual((raw[0], va + 5 + struct.unpack("<i", raw[1:])[0]), (0xE8, target))

    def test_the_call_screen_layout_still_knows_its_functions(self):
        from mod_editor.core import nfl2k5_playcall_layout as layout
        self.assertTrue(layout.valid(self.retail, applied=False))
        self.assertTrue(layout.valid(full.apply(self.retail)[0], applied=False))

    def test_the_2d_layout_keeps_its_shape_in_widescreen(self):
        m, window, clip = self.picture(self.patched["16:9"], 0x66930)
        self.assertAlmostEqual(-m[0] / m[5] * SHAPES["16:9"] / 1.5, 1.0, delta=0.001)
        self.assertAlmostEqual(m[12], 360, delta=0.1)
        self.assertAlmostEqual(m[13] + 224 * m[5], 0, delta=0.1)
        self.assertAlmostEqual(m[13] - 224 * m[5], 480, delta=0.1)

    def test_labels_and_markers_land_on_their_player(self):
        """The five places that turn a point of the game world into a place on the screen (names, passing letters, player and
        catch markers): the label's own camera must put it on the very pixel where the world camera draws that point."""
        for name, payload in (("4:3", full.apply(self.retail)[0]), ("16:9", self.patched["16:9"])):
            uc = self.prepared(payload, 0x66B20)
            world = self.activate(uc)
            uc.mem_write(self.DST, world)
            self.execute(uc, 0x66950, ecx=self.SRC, edx=self.DST)          # the pixel camera of the labels
            self.activate(uc, source=self.SRC)
            for point in ((0, 0, -100), (30, 9, -100), (-41, -20, -100), (52, 25, -100), (-12, 3, -40)):
                uc.mem_write(self.AUX, struct.pack("<4f", *point, 1))
                self.execute(uc, wide.PROJECT_VA, ecx=self.DST, edx=self.AUX, args=(self.POINT,))
                drawn = self.f(uc, self.POINT, 2)
                self.consume_reciprocal(uc)
                for site in wide.HUD_PROJECT_CALLS:
                    with self.subTest(aspect=name, point=point, site=hex(site)):
                        self.execute(uc, site, ecx=self.DST, edx=self.AUX, args=(self.POINT,), at_call=True, stop=site + 5)
                        self.consume_reciprocal(uc)
                        uc.mem_write(self.POINT + 8, struct.pack("<2f", 0, 1))
                        self.execute(uc, wide.PROJECT_VA, ecx=wide.ACTIVE_CAMERA_VA, edx=self.POINT, args=(self.OUT,))
                        label = self.f(uc, self.OUT, 2)
                        self.consume_reciprocal(uc)
                        self.assertAlmostEqual(label[0], drawn[0], delta=0.1)
                        self.assertAlmostEqual(label[1], drawn[1], delta=0.1)

    def test_play_diagrams_follow_their_panel(self):
        """The call screen adds the frame's origin to a diagram's corners itself: they must land where the 2D layout puts them."""
        for name, payload in (("4:3", self.retail), ("4:3 full", full.apply(self.retail)[0])):
            wanted = (40.0, 16.0, 1.0, 1.0) if name == "4:3" else (full.LEFT_EDGE, 0.0, full.ACROSS, full.UP)
            uc = self.load(payload)
            first, second, frame = self.AUX, self.POINT, self.OUT
            uc.mem_write(first, struct.pack("<2f", 38, 120))
            uc.mem_write(second, struct.pack("<2f", 214.5, 301))
            before = self.regs(uc, first, second, frame, wanted[:2])
            uc.emu_start(full.DIAGRAM_VA, full.DIAGRAM_VA + len(full.RETAIL_DIAGRAM))
            for at, corner in ((first, (38, 120)), (second, (214.5, 301))):
                got = self.f(uc, at, 2)
                self.assertAlmostEqual(got[0], corner[0] * wanted[2] + wanted[0], places=3)
                self.assertAlmostEqual(got[1], corner[1] * wanted[3] + wanted[1], places=3)
            from unicorn import x86_const as x
            self.assertEqual([uc.reg_read(r) for r in (x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EBP, x.UC_X86_REG_ESP)],
                             [first, second] + before)

    def regs(self, uc, first, second, frame, origin):
        from unicorn import x86_const as x
        stack = uc.reg_read(x.UC_X86_REG_ESP) & ~15
        stack = (stack or self.STACK) - 0x800
        uc.mem_write(stack + 0x30, struct.pack("<2f", *origin))
        uc.mem_write(stack + 0x40C, struct.pack("<I", second))            # [ebp+0Ch]
        for register, value in ((x.UC_X86_REG_ESP, stack), (x.UC_X86_REG_EBP, stack + 0x400), (x.UC_X86_REG_EBX, first)):
            uc.reg_write(register, value)
        return [stack + 0x400, stack]

    def test_a_dissolve_lays_the_old_frame_exactly_over_the_new_one(self):
        from unicorn import UC_HOOK_CODE, x86_const as x
        skipped = {0x2AD80: 0, 0x306A0: 0, 0x2D2A0: 12, 0x2CA00: 0, 0xFABC0: 16}      # drawing calls; arguments they take away
        for name, payload, origin, size in (("retail", self.retail, (40.0, 16.0), (720, 480)),
                                            ("full", full.apply(self.retail)[0], (full.LEFT_EDGE, 0.0), (640, 448))):
            uc, places, corners = self.prepared(payload, 0x66930), [], []
            self.execute(uc, 0x66930, ecx=0xA95250)                                       # the dissolve's camera
            uc.mem_write(self.AUX, bytes(0x40))
            uc.mem_write(self.AUX + 0x10, struct.pack("<HHI", 480, 720, 1))               # the frame as a picture
            uc.mem_write(0xA95240, struct.pack("<Iff", 1, 0.5, 1))
            uc.mem_write(0xA95500, struct.pack("<I", self.AUX))
            uc.mem_write(0xACB0D0, struct.pack("<2f", 720, 480))

            def hook(machine, address, _size, _data):
                stack = machine.reg_read(x.UC_X86_REG_ESP)
                if address in (0x2CB90, 0x2CB50):
                    (places if address == 0x2CB90 else corners).append(struct.unpack("<2f", machine.mem_read(stack + 4, 8)))
                    taken = 8 if address == 0x2CB90 else 12
                elif address in skipped:
                    taken = skipped[address]
                else:
                    return
                machine.reg_write(x.UC_X86_REG_EIP, struct.unpack("<I", machine.mem_read(stack, 4))[0])
                machine.reg_write(x.UC_X86_REG_ESP, stack + 4 + taken)

            uc.hook_add(UC_HOOK_CODE, hook)
            self.execute(uc, 0xFAE40)
            with self.subTest(name):
                self.assertEqual(places, [(origin[0] + a, origin[1] + b) for a, b in ((0, 0), (720, 0), (0, 480), (720, 480))])
                self.assertEqual(corners, [(0, 0), (size[0], 0), (0, size[1]), size])

    def test_the_windows_counted_in_pixels_grow_with_the_layout(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(full.apply(self.retail)[0])
        pushes = image.read(full.MODEL_VA, 20)
        height, width, top, left = (struct.unpack_from("<f", pushes, n * 5 + 1)[0] for n in range(4))
        halves = [struct.unpack("<f", image.read(struct.unpack("<I", image.read(va + 2, 4))[0], 4))[0] for va in full.MODEL_HALVES]
        self.assertAlmostEqual(left / 720, 333 / 640, places=5)
        self.assertAlmostEqual(top / 480, 86 / 448, places=5)
        for size, half, retail in ((width, halves[0], 282), (height, halves[1], 323), (width, halves[2], 282), (height, halves[3], 323)):
            self.assertAlmostEqual(size * half, retail / 2, places=3)     # the model's own coordinates stay
        self.assertAlmostEqual(struct.unpack("<f", image.read(full.LIST_TOP_VA, 4))[0] / 480, 121 / 448, places=5)

    def film(self, payload, name):
        """The player's camera and corners for one film: [(x, y in the frame, u, v)], and what the stack kept."""
        from unicorn import UC_HOOK_CODE, x86_const as x
        uc, places, corners = self.prepared(payload, 0x66930), [], []
        stack = (self.STACK & ~15) - 0x4000
        uc.mem_write(stack, bytes(0x700))
        uc.mem_write(stack + 0x1E0, (name + ".mov").encode("utf-16le") + b"\0\0")
        uc.mem_write(stack + 0x148, struct.pack("<2I", 640, 480))
        uc.mem_write(stack + 0x18, struct.pack("<f", 1.0))
        for register, value in ((x.UC_X86_REG_ESP, stack), (x.UC_X86_REG_EBX, 0), (x.UC_X86_REG_ESI, 0), (x.UC_X86_REG_EDI, 0)):
            uc.reg_write(register, value)
        uc.emu_start(full.FILM_SETUP_VA - 7, full.FILM_SETUP_END)         # with its lea ecx,[esp+3E0h]
        self.assertEqual(uc.reg_read(x.UC_X86_REG_ESP), stack)
        self.assertNotEqual(struct.unpack("<f", uc.mem_read(stack + 0x18, 4))[0], 1.0)      # the player then sets the loudness once
        self.activate(uc, source=stack + 0x3E0)
        m = self.f(uc, wide.ACTIVE_CAMERA_VA + 0xF0, 16)
        clip = struct.unpack("<4H", uc.mem_read(wide.ACTIVE_CAMERA_VA + 0x200, 8))
        uc.mem_write(stack + 0x4C, struct.pack("<4f", 480 / 512, 0.0, 640 / 1024, 0.0))      # v1, v0, u1, u0
        for register, value in ((x.UC_X86_REG_ESP, stack), (x.UC_X86_REG_EBX, 0), (x.UC_X86_REG_EDI, 7)):
            uc.reg_write(register, value)

        def hook(machine, address, _size, _data):
            at = machine.reg_read(x.UC_X86_REG_ESP)
            if address == 0x2CB90:
                places.append(struct.unpack("<2f", machine.mem_read(at + 4, 8)))
                taken = 8
            elif address == 0x2CA70:
                corners.append(struct.unpack("<2f", machine.mem_read(machine.reg_read(x.UC_X86_REG_ECX), 8)))
                taken = 0
            else:
                return
            machine.reg_write(x.UC_X86_REG_EIP, struct.unpack("<I", machine.mem_read(at, 4))[0])
            machine.reg_write(x.UC_X86_REG_ESP, at + 4 + taken)

        uc.hook_add(UC_HOOK_CODE, hook)
        uc.emu_start(full.FILM_DRAW_VA, full.FILM_DRAW_END)
        self.assertEqual([uc.reg_read(r) for r in (x.UC_X86_REG_ESP, x.UC_X86_REG_EBX, x.UC_X86_REG_EDI)], [stack, 0, 7])
        rows = [(a * m[0] + m[12], b * m[5] + m[13], u * 1024, v * 512) for (a, b), (u, v) in zip(corners, places)]
        return rows, clip

    def test_films_cover_the_frame_in_their_true_shape(self):
        def place(rows, across, up):                    # frame place of a film pixel, from the strip's own corners
            left, right = rows[1], rows[0]
            for above, below in zip(rows[::2], rows[2::2]):
                if above[3] <= up <= below[3]:
                    return (left[0] + (right[0] - left[0]) * across / 640,
                            above[1] + (below[1] - above[1]) * (up - above[3]) / (below[3] - above[3]))
            raise AssertionError(up)

        for name in ("espn_videogames", "espn_game_sound", "intro", "all_games", "vc"):
            with self.subTest(name):
                rows, clip = self.film(self.patched["16:9"], name)
                self.assertEqual(clip, (0, 719, 0, 479))
                for across, up, wx, wy in ((0, 100, 0, None), (640, 380, 720, None), (320, 240, 360, 240)):
                    x, y = place(rows, across, up)
                    self.assertAlmostEqual(x, wx, delta=0.1)
                    if wy is not None:
                        self.assertAlmostEqual(y, wy, delta=0.1)
                (x0, y0), (x1, y1) = place(rows, 200, 140), place(rows, 400, 340)
                self.assertAlmostEqual((x1 - x0) / (y1 - y0) * SHAPES["16:9"] / 1.5, 1.0, delta=0.02 if name == "vc" else 0.001)
                self.assertLessEqual(rows[0][1], 0)
                self.assertGreaterEqual(rows[-1][1], 480)
        rows, _clip = self.film(self.patched["16:9"], "intro")
        self.assertAlmostEqual(place(rows, 0, 60)[1], 0, delta=0.1)       # our own wide film: exactly its picture
        self.assertAlmostEqual(place(rows, 0, 420)[1], 480, delta=0.1)
        rows, _clip = self.film(self.patched["16:9"], "vc")
        self.assertTrue(all(90 <= row[3] <= 390 for row in rows))        # never its black rows

    def test_training_films_keep_their_whole_picture(self):
        for name in ("tips_offense", "tips_defense"):
            rows, _clip = self.film(self.patched["16:9"], name)
            half = 360 / (stretch := 32 / 27 * 1.05)
            self.assertAlmostEqual(rows[1][0], 360 - half, delta=0.1)
            self.assertAlmostEqual(rows[0][0], 360 + half, delta=0.1)
            self.assertAlmostEqual((rows[0][0] - rows[1][0]) / (rows[-1][1] - rows[0][1]) * SHAPES["16:9"] / 1.5, 4 / 3, delta=0.001)
            self.assertLess(stretch, 1.25)

    def test_replays_fill_the_wide_picture(self):
        def view(payload, number):
            uc = self.prepared(payload, 0x66930)
            self.execute(uc, 0x5F710)                        # the game's own preparation, then the wanted view
            self.execute(uc, 0x5F460, ecx=number)
            self.activate(uc, source=0xA82940)
            chosen = struct.unpack("<I", uc.mem_read(0xA82934, 4))[0]
            return (struct.unpack("<I", uc.mem_read(chosen, 4))[0], self.f(uc, wide.ACTIVE_CAMERA_VA + 0xF0, 16),
                    struct.unpack("<4H", uc.mem_read(wide.ACTIVE_CAMERA_VA + 0x200, 8)))

        normal, replay = view(self.patched["16:9"], 0), view(self.patched["16:9"], 1)
        self.assertEqual((normal[0], replay[0]), (0, 1))
        self.assertEqual(replay[2], (0, 719, 0, 479))
        self.assertEqual(replay[1:], normal[1:])
        old = view(full.apply(self.retail)[0], 1)            # 4:3 keeps the strips and the same width and height of a thing
        self.assertEqual(old[2][2:], (60, 419))

    def helmet(self, payload):
        """First Person Football's own set-up of its two cameras: (memory of the helmet afterwards, ebx, esp)."""
        uc = self.load(payload)
        uc.reg_write(polish.r.UC_X86_REG_EBX, 0)
        self.execute(uc, full.HELMET_VA, at_call=True, stop=full.HELMET_VA + len(full.RETAIL_HELMET))
        return uc, bytes(uc.mem_read(0xB5E000, 0x2000)), [uc.reg_read(x) for x in (polish.r.UC_X86_REG_EBX, polish.r.UC_X86_REG_ESP)]

    def test_first_persons_helmet_covers_the_wide_picture(self):
        new = self.patched["16:9"]
        old = ByteTests.earlier(new)
        (was, before, regs), (now, after, regs2) = self.helmet(old), self.helmet(new)
        self.assertEqual(regs, regs2)
        # the same set-up but for the left edge of the two windows
        differ = {0xB5E000 + i & ~3 for i, (a, b) in enumerate(zip(before, after)) if a != b}
        self.assertEqual(differ, {camera + 0x250 for camera in full.HELMET_CAMERAS})
        for camera in full.HELMET_CAMERAS:
            with self.subTest(hex(camera)):
                shape = []
                for uc in (was, now):
                    self.activate(uc, source=camera)
                    m = self.f(uc, wide.ACTIVE_CAMERA_VA, 16)
                    shape.append((m[0], m[5], m[12], m[13], struct.unpack("<4H", uc.mem_read(wide.ACTIVE_CAMERA_VA + 0x200, 8))))
                boxed, whole = shape
                self.assertEqual(boxed[4], (71, 648, 0, 479))              # the fault: 578 of 720 columns
                self.assertEqual(whole[4], (0, 719, 0, 479))
                self.assertAlmostEqual(whole[0] / boxed[0], full._wide().stretch() * full._wide().FULL_2D, delta=0.001)
                self.assertAlmostEqual(whole[0] * 640, 720, delta=0.1)     # its 640 units reach both edges
                self.assertEqual(whole[1], boxed[1])                       # as high as before, same middle
                self.assertAlmostEqual(whole[2], 360, delta=0.1)
                self.assertAlmostEqual(boxed[2], 360, delta=0.1)
                self.assertEqual(whole[3], boxed[3])

    def arrows(self, payload):
        """The three marks for an opponent at the side, drawn by the game's own code: corners from the picture's lower left corner."""
        uc, _memory, _regs = self.helmet(payload)
        stack = self.STACK
        uc.mem_write(stack, bytes(0x80))
        self.execute(uc, 0x7CBC1, at_call=True, stop=0x7CBDD)                    # the window's size, as the game reads it
        uc.mem_write(stack + 0x24, struct.pack("<2f", 48.0, 64.0))               # height and width of the mark's picture
        for address, taken in ((0x2D2A0, 12), (0x2CBE0, 0), (0x2CB90, 8), (0x2CB50, 12), (0x2CA00, 0), (0x77DD0, 4)):
            uc.mem_write(address, b"\xc2" + struct.pack("<H", taken))            # the drawing itself: ret n
        points = []
        def corner(machine, _address, _size, _data):
            sp = machine.reg_read(polish.r.UC_X86_REG_ESP)
            points.append(self.f(machine, sp + 4, 2))
        hook = uc.hook_add(polish.u.UC_HOOK_CODE, corner, begin=0x2CB50, end=0x2CB50)
        self.execute(uc, 0x7D0A6, at_call=True, stop=0x7D44B)
        uc.hook_del(hook)
        self.assertEqual(len(points), 12)
        return [(min(x for x, _ in q) + 320, max(x for x, _ in q) + 320, min(y for _, y in q) + 224, max(y for _, y in q) + 224)
                for q in (points[:4], points[4:8], points[8:])]

    def test_first_persons_arrows_stand_inside_the_picture(self):
        retail, new = self.arrows(self.retail), self.arrows(self.patched["16:9"])
        self.assertEqual([tuple(round(v, 1) for v in box) for box in retail],
                         [(10, 58, 35, 99), (288, 352, 30, 78), (582, 630, 35, 99)])
        for was, now in zip(retail, new):
            for a, b in zip(was, now):
                self.assertAlmostEqual(a, b, delta=0.1)
        left, _behind, right = self.arrows(ByteTests.earlier(self.patched["16:9"]))
        self.assertLess(left[0], -29)                                            # the fault: 30 of 640 units outside
        self.assertGreater(right[1], 669)

    def test_first_persons_helmet_is_set_up_only_with_the_option_on(self):
        """The set-up begins with the question for First Person Football and leaves at once without it."""
        start = XbeImage(self.retail).read(0x7BB56, 13)
        self.assertEqual(start, b"\xe8" + struct.pack("<i", 0x627C0 - 0x7BB5B) + b"\x85\xc0\x0f\x84" + struct.pack("<i", 0x7C20F - 0x7BB63))

    def test_films_without_the_widescreen_step_are_untouched(self):
        old, new = XbeImage(self.retail), XbeImage(full.apply(self.retail)[0])
        for _label, va, before, after in full.WIDE_SITES:
            self.assertEqual((old.read(va, len(before)), new.read(va, len(before))), (before, before))
            self.assertEqual(len(before), len(after))

    def test_cameras_that_always_covered_the_frame_stay(self):
        old, new = wide.apply(self.retail)[0], self.patched["16:9"]
        raw = self.camera(perspective=False, target=(0, 0, 720, 480))
        a, b = (self.activate(self.load(p), raw) for p in (old, new))
        self.assertEqual(a, b)

    def test_the_stadium_board_reads_the_whole_frame(self):
        board = XbeImage(self.patched["16:9"]).read(full.BOARD_VA, 28)
        across, up, left, top = (struct.unpack_from("<f", board, 7 * i + 3)[0] for i in range(4))
        self.assertEqual((left, top), (0, 0))
        self.assertAlmostEqual(across * 640 / 1024, 720, places=3)
        self.assertAlmostEqual(up * 448 / 512, 480, places=3)


# only the helpers of the widescreen test class are used here, not its tests (they pin the bordered numbers)
for _name in [n for n in dir(polish.RetailExecutionTests) if n.startswith("test_")]:
    if _name not in CameraTests.__dict__:
        setattr(CameraTests, _name, None)

if __name__ == "__main__":
    unittest.main()
