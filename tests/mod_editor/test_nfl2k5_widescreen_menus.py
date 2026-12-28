"""vb3 D2 (2026-09-23): widescreen menus stay 4:3 while gameplay keeps hor+.

Noah's recording [v1 1:17]: "the game's in widescreen now it's not perfect but as you can see it spills over the left
and right". The owner nfl2k5_widescreen_menus enters the camera activation call at 0x2ACA1 before the widescreen cave
and, in the front end (PLAY_STATE [0xE602B8] == 0, measured in the lab, and no game loaded, [0xA83A10] == 0), stamps a full-width perspective camera's
active copy 'DIAG', which the widescreen cave pillarboxes. The native tests activate cameras through the real
FUN_0002AC80 and the real widescreen cave under Unicorn and compare the active camera with the widescreen-only
executable. Offline evidence; retail-backed classes skip without the private USA XBE.
"""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import nfl2k5_widescreen as w  # noqa: E402
from mod_editor.core import nfl2k5_widescreen_menus as menus  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

XBE = ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe"
HAVE_UC = importlib.util.find_spec("unicorn") is not None


class ContractTests(unittest.TestCase):
    """Retail-free."""

    def test_requests_and_constants(self):
        self.assertEqual(menus.REQUESTS, ((menus.OWNER, "code", 128, 16),))
        self.assertEqual(menus.STAMP_DIAGRAM, w.STAMP_DIAGRAM)
        self.assertEqual(menus.STAMP_NONE, w.STAMP_NONE)
        self.assertEqual(menus.ACTIVE_CAMERA_VA, w.ACTIVE_CAMERA_VA)
        self.assertEqual(menus.STAMP_VA, w.ACTIVE_CAMERA_VA + w.STAMP_OFFSET)
        self.assertEqual(struct.unpack("<f", struct.pack("<I", menus.X0_MAX))[0], 40.0)
        self.assertEqual(struct.unpack("<f", struct.pack("<I", menus.X1_MIN))[0], 680.0)
        self.assertEqual(struct.unpack("<f", struct.pack("<I", menus.X1_MAX))[0], 720.0)

    def test_the_code_without_the_wide_studio_is_pinned(self):
        self.assertEqual("dd357cd4e31503be474ddf0f00b22acbb7996aaa735f02d97cf0ef5e96d07ee5",
                         hashlib.sha256(menus.code_for(0x1000000, w.CODE_VA)[0]).hexdigest())

    def test_the_code_forwards_every_path_to_the_cave(self):
        for studio in (False, True):
            with self.subTest(studio=studio):
                self.forwards(*menus.code_for(0x1000000, w.CODE_VA, studio), studio)

    def forwards(self, code, entry, studio):
        self.assertEqual(struct.unpack_from("<I", code, 0)[0], w.CODE_VA)
        self.assertEqual(entry, 0x1000004)
        used = code.rstrip(b"\xcc")
        own = used[:menus.transition_entry(0x1000000, w.CODE_VA, studio) - 0x1000000]
        for part, target in ((own, w.CODE_VA), (used, menus.CAMERA_SWITCH_VA)):
            self.assertEqual(part[-5], 0xE9)
            self.assertEqual(0x1000000 + len(part) + struct.unpack_from("<i", part, len(part) - 4)[0], target)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "the private USA XBE and Unicorn are required")
class NativeTests(unittest.TestCase):
    STACK = 0x7FF00000
    AREA = 0x0F00000
    STOP = 0x0BADF00D

    @classmethod
    def setUpClass(cls):
        retail = XBE.read_bytes()
        cls.wide, _ = w.apply(retail, w.DEFAULT_ASPECT)
        cls.gated, cls.receipt = menus.apply(cls.wide)
        cls.studio = menus.widen_studio(cls.gated)

    def load(self, payload, play_state, loaded=0):
        import unicorn as u
        from unicorn import x86_const as r
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        image = XbeImage(payload)
        pages = sorted({p for s in image.sections for p in range(s.start & -4096, (s.end + 4095) & -4096, 4096)}
                       | set(range(image.base, image.base + image.headers_size + 4095, 4096)))
        runs = []
        for p in pages:
            if runs and runs[-1][1] == p:
                runs[-1][1] += 4096
            else:
                runs.append([p, p + 4096])
        for start, end in runs:
            uc.mem_map(start, end - start)
        uc.mem_write(image.base, payload[:image.headers_size])
        for s in image.sections:
            if s.raw_size:
                uc.mem_write(s.start, payload[s.raw:s.raw + min(s.raw_size, s.size)])
        uc.mem_map(self.STACK - 0x10000, 0x20000)
        uc.mem_map(self.AREA, 0x10000)
        uc.mem_map(self.STOP & ~0xFFF, 0x1000)
        uc.mem_write(0xA6A9D0, struct.pack("<II", 720, 480))
        uc.mem_write(0xA6AFB4, struct.pack("<I", w.ACTIVE_CAMERA_VA))
        uc.mem_write(menus.PLAY_STATE_VA, struct.pack("<I", play_state))
        uc.mem_write(menus.GAME_LOADED_VA, struct.pack("<I", loaded))
        uc.reg_write(r.UC_X86_REG_FPCW, 0x37F)
        return uc

    def activate(self, payload, camera, play_state, loaded=0, at=AREA):
        import unicorn as u
        from unicorn import x86_const as r
        uc = self.load(payload, play_state, loaded)
        uc.mem_write(at, camera)
        uc.mem_write(self.STACK, struct.pack("<I", self.STOP))
        uc.reg_write(r.UC_X86_REG_ESP, self.STACK)
        uc.reg_write(r.UC_X86_REG_ECX, at)
        hit = []

        def check(machine, address, _size, _data):
            if address == w.RENDER_LIST_VA:
                hit.append(address)
                machine.emu_stop()
        uc.hook_add(u.UC_HOOK_CODE, check)
        uc.emu_start(0x2AC80, 0, count=20000)
        self.assertEqual(hit, [w.RENDER_LIST_VA])
        self.assertEqual(bytes(uc.mem_read(at, w.CAMERA_SIZE)), camera)   # the source is never written
        return bytes(uc.mem_read(w.ACTIVE_CAMERA_VA, w.CAMERA_SIZE))

    @staticmethod
    def camera(*, perspective=True, target=(40, 16, 680, 464), stamp=0):
        b = bytearray(w.CAMERA_SIZE)
        struct.pack_into("<16f", b, 0x40, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
        struct.pack_into("<I", b, 0x220, int(perspective))
        struct.pack_into("<8f", b, 0x230, -320, 224, -1, 0, 320, -224, -1000, 0)
        struct.pack_into("<I", b, w.STAMP_OFFSET, stamp)
        x0, y0, x1, y1 = target
        struct.pack_into("<8f", b, 0x250, x0, y0, 0, 0, x1, y1, 1, 0)
        struct.pack_into("<f", b, 0x270, 35 / 18)
        return bytes(b)

    def test_install_replay_and_views(self):
        self.assertEqual(menus.status(self.gated), "applied")
        self.assertEqual(w.status(self.gated), "applied")
        self.assertEqual(w.applied_aspect(self.gated), w.DEFAULT_ASPECT)
        self.assertEqual(menus.apply(self.gated)[0], self.gated)
        self.assertEqual(menus.views(self.gated), {w.HOOK_VA: w.PATCHED_HOOK})
        self.assertEqual(menus.status(self.wide), "retail")
        with self.assertRaises(menus.WidescreenMenusError):
            menus.apply(XBE.read_bytes())                       # no widescreen, no menus owner

    def test_front_end_full_width_perspective_is_pillarboxed(self):
        full = self.camera()
        front = self.activate(self.gated, full, play_state=0)
        pillar = self.activate(self.wide, self.camera(stamp=w.STAMP_DIAGRAM), play_state=0)
        horplus = self.activate(self.wide, full, play_state=0)
        self.assertEqual(front, pillar)
        self.assertNotEqual(front, horplus)

    def test_gameplay_keeps_hor_plus(self):
        full = self.camera()
        for state in (5, 0xB, 0xD, 0xE, 0x12):
            with self.subTest(play_state=state):
                self.assertEqual(self.activate(self.gated, full, play_state=state),
                                 self.activate(self.wide, full, play_state=state))

    def test_a_normal_game_is_byte_for_byte_the_widescreen_picture(self):
        """The same code runs in every game: each camera kind, before and after the game counts as loaded."""
        cameras = (self.camera(), self.camera(target=(0, 0, 720, 480)), self.camera(target=(100, 100, 300, 300)),
                   self.camera(perspective=False), self.camera(target=(40, 16, 760, 464)),
                   self.camera(stamp=w.STAMP_NONE), self.camera(stamp=w.STAMP_DIAGRAM), self.camera(stamp=w.STAMP_PIXELS))
        for index, camera in enumerate(cameras):
            for state, loaded in ((5, 0), (5, 1), (0xE, 1), (0x12, 1)):
                with self.subTest(camera=index, play_state=state, loaded=loaded):
                    self.assertEqual(self.activate(self.gated, camera, state, loaded),
                                     self.activate(self.wide, camera, state, loaded))

    def test_practice_without_a_play_state_keeps_hor_plus(self):
        """Special Move practice: the game is loaded and the play state never leaves 0."""
        full = self.camera()
        practice = self.activate(self.gated, full, play_state=0, loaded=1)
        self.assertEqual(practice, self.activate(self.wide, full, play_state=0, loaded=1))
        self.assertNotEqual(practice, self.activate(self.gated, full, play_state=0, loaded=0))   # the menus stay 4:3

    def test_the_dissolve_keeps_the_full_width(self):
        """The previous frame is drawn where it was; every other camera of the same kind stays a HUD camera."""
        pixels = self.camera(perspective=False)
        for state, loaded in ((0, 0), (0, 1), (0xB, 1), (0xE, 1)):
            with self.subTest(play_state=state, loaded=loaded):
                got = self.activate(self.gated, pixels, state, loaded, at=menus.DISSOLVE_CAMERA_VA)
                retail = self.activate(self.wide, self.camera(perspective=False, stamp=w.STAMP_NONE), state, loaded)
                self.assertEqual(got, retail)
                before = self.activate(self.wide, pixels, state, loaded, at=menus.DISSOLVE_CAMERA_VA)
                self.assertNotEqual(got, before)                                              # the fault it repairs
                for at in (menus.DISSOLVE_CAMERA_VA - w.CAMERA_SIZE, menus.DISSOLVE_CAMERA_VA + 0x10, self.AREA):
                    self.assertEqual(self.activate(self.gated, pixels, state, loaded, at=at), before)

    def test_the_studio_before_a_game_is_wide(self):
        """The desk and the wall with the helmets get the field's wide camera; the menus' own studio stays 4:3."""
        full = self.camera()
        wide = self.activate(self.wide, full, 0)
        self.assertEqual(self.activate(self.studio, full, 0, at=menus.STUDIO_CAMERA_VA), wide)
        self.assertNotEqual(self.activate(self.gated, full, 0, at=menus.STUDIO_CAMERA_VA), wide)
        for at in (menus.STUDIO_CAMERA_VA - w.CAMERA_SIZE, menus.STUDIO_CAMERA_VA + w.CAMERA_SIZE, self.AREA):
            self.assertEqual(self.activate(self.studio, full, 0, at=at), self.activate(self.gated, full, 0, at=at))
            self.assertNotEqual(self.activate(self.studio, full, 0, at=at), wide)

    def test_the_wide_studio_is_an_exchange_in_place(self):
        self.assertEqual(["narrow", "wide", None], [menus.studio(p) for p in (self.gated, self.studio, self.wide)])
        self.assertEqual(["applied"] * 2, [menus.status(self.studio), w.status(self.studio)])
        self.assertEqual(self.studio, menus.widen_studio(self.studio))
        self.assertEqual(self.studio, menus.apply(self.studio)[0])
        self.assertEqual(len(self.gated), len(self.studio))
        with self.assertRaisesRegex(ValueError, "first"):
            menus.widen_studio(self.wide)

    def test_the_retail_code_that_draws_the_studio(self):
        image = XbeImage(XBE.read_bytes())
        self.assertEqual(image.read(0xF4C72, 5), b"\xb9" + struct.pack("<I", menus.STUDIO_CAMERA_VA))
        self.assertEqual(0xF4C7C + struct.unpack("<i", image.read(0xF4C78, 4))[0], 0x2AC80)

    def test_the_lightning_keeps_the_full_width(self):
        """The bright sky in the rain is one rectangle through a camera of the dissolve's kind: whole, in every play state."""
        image, camera = XbeImage(XBE.read_bytes()), struct.pack("<I", menus.LIGHTNING_CAMERA_VA)
        self.assertEqual(image.read(0x54073, 5), b"\xb9" + camera)                           # built like the dissolve's
        self.assertEqual(0x5407D + struct.unpack("<i", image.read(0x54079, 4))[0], 0x66930)
        self.assertEqual(image.read(0x5348E, 5), b"\xb9" + camera)                           # activated for the rectangle
        self.assertEqual(0x53498 + struct.unpack("<i", image.read(0x53494, 4))[0], 0x2AC80)
        pixels = self.camera(perspective=False)
        for state, loaded, payload in [(a, 1, p) for a in (0, 0xB, 0xC, 0xE) for p in (self.gated, self.studio)]:
            with self.subTest(play_state=state, studio=payload is self.studio):
                got = self.activate(payload, pixels, state, loaded, at=menus.LIGHTNING_CAMERA_VA)
                self.assertEqual(got, self.activate(self.wide, self.camera(perspective=False, stamp=w.STAMP_NONE), state, loaded))
                before = self.activate(self.wide, pixels, state, loaded, at=menus.LIGHTNING_CAMERA_VA)
                self.assertNotEqual(got, before)                                              # the fault it repairs
                self.assertEqual(self.activate(payload, pixels, state, loaded, at=menus.LIGHTNING_CAMERA_VA + 0x10), before)

    def test_the_copy_loop_leaves_its_end_in_eax(self):
        """The hook uses that value instead of loading an address."""
        image = XbeImage(XBE.read_bytes())
        self.assertEqual(image.read(0x2AC97, 10), b"\x83\xc0\x10\x3d" + struct.pack("<I", menus.COPY_END_VA) + b"\x72\xef")
        self.assertEqual(w.HOOK_VA, 0x2ACA1)

    def test_the_retail_dissolve_and_colour_fade(self):
        image = XbeImage(XBE.read_bytes())
        camera = struct.pack("<I", menus.DISSOLVE_CAMERA_VA)
        self.assertEqual(image.read(0x2AC80, 7), bytes.fromhex("b8c0afa6002bc8"))           # ecx = source - active
        self.assertEqual(image.read(0xFADBF, 5), b"\xb9" + camera)                           # built as a 40..680 camera
        self.assertEqual(0xFADC9 + struct.unpack("<i", image.read(0xFADC5, 4))[0], 0x66930)
        self.assertEqual(image.read(0xFAED1, 5), b"\xb9" + camera)                           # activated by the dissolve
        self.assertEqual(0xFAEDB + struct.unpack("<i", image.read(0xFAED7, 4))[0], 0x2AC80)
        self.assertEqual(image.read(0xFA648, 5), b"\xb9" + struct.pack("<I", 0xBA2930))      # the fade: a whole-frame camera
        self.assertEqual(0xFA652 + struct.unpack("<i", image.read(0xFA64E, 4))[0], 0x2BC60)

    def switch(self, payload, camera):
        """The transition's own camera switch at 0x57DC5, run in place with a full set of live registers."""
        import unicorn as u
        from unicorn import x86_const as r
        uc = self.load(payload, 5, 1)
        uc.reg_write(r.UC_X86_REG_CR4, 0x600)
        uc.reg_write(r.UC_X86_REG_FPTAG, 0xFFFF)                 # the x87 stack is empty at a call, as in the game
        uc.mem_write(self.AREA, camera)
        uc.reg_write(r.UC_X86_REG_ESP, self.STACK)
        for reg, value in ((r.UC_X86_REG_EAX, 0x11), (r.UC_X86_REG_EBX, 0x22), (r.UC_X86_REG_ECX, self.AREA), (r.UC_X86_REG_EDX, 0x33),
                           (r.UC_X86_REG_ESI, 0x44), (r.UC_X86_REG_EDI, 0x55), (r.UC_X86_REG_EBP, self.STACK + 64),
                           (r.UC_X86_REG_EFLAGS, 0x8D7), (r.UC_X86_REG_XMM3, 0x123456789ABCDEF), (r.UC_X86_REG_MXCSR, 0x1F80)):
            uc.reg_write(reg, value)
        names = ("EAX EBX ECX EDX ESI EDI EBP ESP EFLAGS FPCW FPTAG MXCSR " + " ".join(f"XMM{i}" for i in range(8))).split()
        seen = {}

        def check(machine, address, _size, _data):
            if address in (menus.CAMERA_SWITCH_VA, w.RENDER_LIST_VA):
                seen[address] = {n: machine.reg_read(getattr(r, f"UC_X86_REG_{n}")) for n in names}
                seen[address]["return"] = bytes(machine.mem_read(machine.reg_read(r.UC_X86_REG_ESP), 4))
                if address == w.RENDER_LIST_VA:
                    machine.emu_stop()
        uc.hook_add(u.UC_HOOK_CODE, check)
        uc.emu_start(menus.TRANSITION_HOOK_VA, 0, count=20000)
        return seen, bytes(uc.mem_read(self.AREA, w.CAMERA_SIZE)), bytes(uc.mem_read(w.ACTIVE_CAMERA_VA, w.CAMERA_SIZE))

    def test_a_transition_keeps_its_original_edges(self):
        """Left and right as in the original across the full width, the shape true, on every picture form."""
        retail, camera = XBE.read_bytes(), self.camera()
        lens = lambda c: struct.unpack_from("<f", c, menus.LENS_OFFSET)[0]
        from mod_editor.core import nfl2k5_full_picture as full
        for name, wide, gated in (("frame", self.wide, self.gated),
                                  ("wide studio", self.wide, self.studio),
                                  ("full picture", full.apply(self.wide)[0], full.apply(self.gated)[0])):
            with self.subTest(form=name):
                factor = struct.unpack("<f", XbeImage(gated).read(w.STRETCH_WORLD_VA, 4))[0]
                self.assertGreater(factor, 1.3)
                before = self.switch(retail, camera)[0]
                original = self.switch(wide, self.camera(stamp=w.STAMP_NONE))[2]                              # the game's own matrix
                _seen, _source, fault = self.switch(wide, camera)
                after, source, got = self.switch(gated, camera)
                x = lambda c: struct.unpack_from("<f", c, 0)[0]
                y = lambda c: struct.unpack_from("<f", c, 0x14)[0]
                self.assertAlmostEqual(x(got), x(original), delta=abs(x(original)) * 1e-5)
                self.assertAlmostEqual(x(fault) * factor, x(original), delta=abs(x(original)) * 1e-5)       # it showed more than the frame
                self.assertAlmostEqual(y(got), y(fault) * factor, delta=abs(y(fault)) * 1e-4)               # true shape: both ways alike
                self.assertAlmostEqual(lens(source), lens(camera) * factor, delta=1e-5)
                self.assertEqual(source[:menus.LENS_OFFSET] + source[menus.LENS_OFFSET + 4:],
                                 camera[:menus.LENS_OFFSET] + camera[menus.LENS_OFFSET + 4:])                 # nothing else written
                self.assertEqual(after[menus.CAMERA_SWITCH_VA], before[menus.CAMERA_SWITCH_VA])                # registers, flags, x87, SSE

    def test_a_foreign_transition_call_is_refused(self):
        broken = bytearray(self.wide)
        broken[XbeImage(self.wide).offset(menus.TRANSITION_HOOK_VA, 5) + 1] ^= 1
        with self.assertRaises(menus.WidescreenMenusError):
            menus.apply(bytes(broken))

    def test_the_retail_code_behind_the_loaded_word(self):
        image = XbeImage(XBE.read_bytes())
        word = struct.pack("<I", menus.GAME_LOADED_VA)
        self.assertEqual(image.read(0x649A5, 10), b"\xc7\x05" + word + struct.pack("<I", 1))    # end of the game setup
        self.assertEqual(image.read(0x64B03, 10), b"\xc7\x05" + word + struct.pack("<I", 0))    # end of the teardown
        # the per-frame update returns at once in game mode 0, so no play state is ever set there
        self.assertEqual(image.read(0xE9213, 13), bytes.fromhex("a180ffe50085c00f849b000000"))

    def test_other_front_end_cameras_are_untouched(self):
        for camera in (self.camera(target=(100, 100, 300, 300)),         # sub-window: already pillarboxed
                       self.camera(target=(0, 0, 720, 480)),             # full frame at the edge (x0 0 <= 40)
                       self.camera(perspective=False),                    # ortho menu frame
                       self.camera(target=(40, 16, 760, 464)),           # outside the frame (x1 > 720)
                       self.camera(stamp=w.STAMP_NONE)):                 # the fade tint's exemption
            with self.subTest(target=struct.unpack_from("<f", camera, 0x260)[0],
                              perspective=struct.unpack_from("<I", camera, 0x220)[0]):
                expected = self.activate(self.wide, camera, play_state=0)
                got = self.activate(self.gated, camera, play_state=0)
                x0, x1 = struct.unpack_from("<f", camera, 0x250)[0], struct.unpack_from("<f", camera, 0x260)[0]
                persp = struct.unpack_from("<I", camera, 0x220)[0]
                stamp = struct.unpack_from("<I", camera, w.STAMP_OFFSET)[0]
                if persp and x0 <= 40 and 680 <= x1 <= 720 and stamp != w.STAMP_NONE:
                    self.assertEqual(got, self.activate(self.wide, camera[:w.STAMP_OFFSET]
                                                        + struct.pack("<I", w.STAMP_DIAGRAM)
                                                        + camera[w.STAMP_OFFSET + 4:], play_state=0))
                else:
                    self.assertEqual(got, expected)

    def test_a_foreign_owner_body_is_foreign_for_both(self):
        alloc = next(a for a in menus.space.layout(self.gated)["allocations"] if a["owner"] == menus.OWNER)
        broken = bytearray(self.gated)
        broken[alloc["raw"] + 10] ^= 0xFF
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        for section in _sections(broken):
            broken[section.header_offset + 36:section.header_offset + 56] = section_digest(broken, section)
        self.assertEqual(menus.status(bytes(broken)), "foreign")
        self.assertEqual(w.status(bytes(broken)), "foreign")


if __name__ == "__main__":
    unittest.main()
