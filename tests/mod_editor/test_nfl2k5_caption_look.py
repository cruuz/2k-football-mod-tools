"""CPU replay using retail FONT 7, including its glyph walker and vertex writes.

The resource manager and NV2A strip begin/end are stand-ins. Native projection,
camera copy, team colour selection, text measurement and glyph strips run in x86.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from functools import lru_cache

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"tools")]
from mod_editor.core import nfl2k5_caption_look as look
from mod_editor.core.nfl2k5_cave_oracle import XbeImage, RETAIL_SHA256

GAME = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ROOT/"extracted"/"ESPN NFL 2K5 (USA)"))
if (GAME/"ESPN NFL 2K5 (USA)").is_dir():       # the release's test starter names the folder above
    GAME = GAME/"ESPN NFL 2K5 (USA)"
TIMERS, DISABLED = 0xBD7FB0, 0xBF800000
TITLES = ("HOT ROUTE", "LB SHIFT", "DB ADJUSTMENTS", "FAIR CATCH",
          "INTERCEPTION", "TWO MINUTE WARNING", "FUMBLE")
PROMPTS = ("ADJUST LINE", "ADJUST LINEBACKERS", "ADJUST SECONDARY")
PRODUCERS = (0x14F9E0, 0x14FA10, 0x14FA30, 0x14FA50, 0x14FA70, 0x14FA90, 0x14FAB0)
HOME, AWAY = 0xE5FC20, 0xE5FC60
FONT, BUFFER = 0x1100000, 0x1200000


@lru_cache(None)
def retail():
    if not (GAME/"default.xbe").is_file():
        raise unittest.SkipTest("USA Xbox extraction absent")
    payload = (GAME/"default.xbe").read_bytes()
    if hashlib.sha256(payload).hexdigest() != RETAIL_SHA256:
        raise unittest.SkipTest("Expected USA retail XBE")
    return payload


@lru_cache(None)
def resource(index):
    from nfl2k5_playbook_position_recode import OuterImage, PACK_FOLDER
    packs = GAME / PACK_FOLDER if (GAME / PACK_FOLDER).is_dir() else GAME
    if not GAME.is_file() and not (packs / "0").is_file():
        raise unittest.SkipTest("USA Xbox extraction absent")
    with OuterImage(GAME) as archive:
        return archive.read_entry(index)


@lru_cache(None)
def font():
    from mod_editor.core import nfl2k5_scorebug_ingame as ig, nfl2k5_scorebug_fonts as fonts
    at, size, _, _, sha = fonts.SOURCE_PINS[7]
    _, data, _ = ig.decode(resource(3)[at:at+32+size])
    assert hashlib.sha256(data).hexdigest() == sha
    return data


def bits(n):
    return struct.unpack("<I", struct.pack("<f", n))[0]


class Replay:
    def __init__(self, wide=True, payload=None):
        if not importlib.util.find_spec("unicorn"):
            raise unittest.SkipTest("needs unicorn")
        import unicorn as uc
        from unicorn import x86_const as reg
        self.reg = reg
        self.wide = wide
        self.cpu = u = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        u.mem_map(0, 0x1400000)
        data = payload if payload is not None else look.apply_parts(retail(), captions=True, widescreen=wide)
        for sec in XbeImage(data).sections:
            u.mem_write(sec.start, data[sec.raw:sec.raw+sec.raw_size])
        u.mem_write(FONT, font())
        self.put(FONT+56, FONT+240)
        self.put(FONT+244, FONT+256)
        self.put(0xA90EE8, FONT+48)
        self.put(0xA6AFB4, 0xA6AFC0)
        self.put(0xE60280, HOME)
        self.put(0xE60288, HOME)
        self.put(0xE60284, AWAY)
        self.put(0xE60190, 1)
        self.put(0xE602B4, 4)
        for record, club in ((0xB30864, 3), (0xB30A58, 19)):
            self.put(record+0x10C, self.get(0x4E7FE0+28*club))
        self.strips, self.labels, self.cameras = [], [], []
        self.logos = True
        for va in (0x28110, 0x449E0, 0x2D2A0, 0x2CA00, 0x47420, 0x2AC80):
            u.hook_add(uc.UC_HOOK_CODE, self.hook, begin=va, end=va)
        self.call(0x14F620)

    def put(self, addr, n):
        self.cpu.mem_write(addr, struct.pack("<I", n))

    def get(self, addr):
        return struct.unpack("<I", self.cpu.mem_read(addr, 4))[0]

    def hook(self, u, va, size, _):
        r = self.reg
        sp, cx, dx = (u.reg_read(i) for i in (r.UC_X86_REG_ESP, r.UC_X86_REG_ECX, r.UC_X86_REG_EDX))
        pop = 0
        if va == 0x47420:
            self.labels.append(u.mem_read(dx, 64).decode("utf16").split("\0")[0])
            return
        if va == 0x2AC80:
            self.cameras.append(cx)
            return
        if va == 0x28110:
            u.reg_write(r.UC_X86_REG_EAX, 0)
        elif va == 0x449E0:
            assert dx == 0x52545854 and self.get(sp+4) == 0xE85934
            assert cx in (0xE85928, 0xE85940)
            u.reg_write(r.UC_X86_REG_EAX, cx if self.logos else 0)
            pop = 4
        elif va == 0x2D2A0:
            assert cx == dx == 0 and self.get(sp+4) == 6
            mat, matrix = self.get(sp+8), self.get(sp+12)
            assert mat % 16 == matrix % 16 == 0 and matrix
            self.texture = 'font' if mat == FONT+48+64 else self.get(mat+48)
            self.matrix = struct.unpack("<16f", u.mem_read(matrix, 64))
            self.put(0xA6B27C, BUFFER)
            self.put(0xA6B280, BUFFER)
            self.put(0xA6B2AC, 0xFFFFFFFF)
            pop = 12
        elif va == 0x2CA00:
            assert self.get(0xA6B27C) == BUFFER+4*28
            m = self.matrix
            vertices = []
            for i in range(4):
                x, y, z, _, c, s, t = struct.unpack("<3fII2f", u.mem_read(BUFFER+i*28, 28))
                assert z == 20 and m[10] == m[15] == 1
                # HUD camera target (40,16)..(680,464). Wide Studio corrects the inset ortho.
                px = (853 if self.wide else 640)+(x*m[0]+m[12]-320)*(2 if self.wide else 1280/720)
                py = 2*(16+y*m[5]+m[13])
                vertices.append((px, py, c, s, t))
            self.strips.append((self.texture, vertices))
        u.reg_write(r.UC_X86_REG_ESP, sp+4+pop)
        u.reg_write(r.UC_X86_REG_EIP, self.get(sp))

    def call(self, entry, cx=0, *args):
        u, r = self.cpu, self.reg
        regs = [getattr(r, "UC_X86_REG_E"+n) for n in ("BX", "SI", "DI", "BP", "AX", "CX", "DX")]
        vals = [0x55110000+i for i in range(len(regs))]
        vals[5] = cx
        for reg, v in zip(regs, vals):
            u.reg_write(reg, v)
        stack = 0x1300000
        u.reg_write(r.UC_X86_REG_ESP, stack)
        u.mem_write(stack, struct.pack("<"+"I"*(len(args)+1), 0x10100, *args))
        u.emu_start(entry, 0x10100, count=200000)
        assert u.reg_read(r.UC_X86_REG_EIP) == 0x10100
        assert u.reg_read(r.UC_X86_REG_ESP) == stack+4+4*len(args)
        n = 7 if entry in (0x14F740, look.J) else 4
        assert [u.reg_read(i) for i in regs[:n]] == vals[:n]
        assert u.reg_read(r.UC_X86_REG_FPSW) & 0x3800 == 0

    def start(self, i):
        if i < 7:
            self.call(PRODUCERS[i], 1)
        else:
            self.call(0x119770, i-7)
            self.call(0x119760, 1)

    def tick(self, seconds):
        self.call(0x14F690, 0, bits(seconds))

    def frame(self):
        self.strips.clear()
        self.labels.clear()
        self.cameras.clear()
        self.call(look.J)
        self.call(0x14F740)
        return self.labels.copy()


class Captions(unittest.TestCase):
    def test_all(self):
        for wide in (True, False):
            m = Replay(wide)
            for i, label in enumerate(TITLES+PROMPTS):
                with self.subTest(wide=wide, label=label):
                    m.call(0x14F620)
                    m.start(i)
                    m.tick(.15)
                    self.assertEqual(m.frame(), [label])
                    self.assertEqual(len(m.cameras), 2)
                    plate = m.strips[0][1]
                    x0, y0 = plate[0][:2]
                    x1, y1 = plate[3][:2]
                    big = 3 <= i < 7
                    self.assertAlmostEqual((x0+x1)/2, 853 if wide else 640, places=3)
                    self.assertEqual(y1-y0, 50 if big else 34)
                    self.assertGreaterEqual(815-y1, 14)
                    glyphs = [v for tex, quad in m.strips if tex == 'font' for v in quad]
                    self.assertEqual(len(glyphs), 4*len(label.replace(" ", "")))
                    ys = [v[1] for v in glyphs]
                    self.assertAlmostEqual(max(ys)-min(ys), 26 if big else 16, delta=1.4)
                    for x, y, *_ in glyphs:
                        self.assertTrue(x0 < x < x1 and y0 < y < y1)
                    if not big:
                        tex, corners = m.strips[4]
                        self.assertEqual(tex, 0xE85928 if not i else 0xE85940)
                        self.assertAlmostEqual(corners[3][0]-corners[0][0], corners[3][1]-corners[0][1])
                        self.assertGreater(min(v[0] for v in glyphs), corners[3][0]+6)
                    if i == 5:
                        self.assertEqual(m.strips[3][1][0][2], 0xFFCC0000)

    def test_retail_gates_and_clocks(self):
        m = Replay()
        m.put(0xE60190, 0)
        for i in range(7):
            m.start(i)
        self.assertFalse(m.frame() or m.strips or m.cameras)
        m.start(9)  # J has its own enable and is independent of the T setting
        self.assertEqual(m.frame(), [PROMPTS[2]])
        m.call(0x119760, 0)
        m.put(0xE60190, 1)
        m.put(0xE602B4, 2)
        for i in (1, 2, 4, 5, 6):
            m.start(i)
        self.assertFalse(m.frame())
        m.start(0)
        m.tick(6)
        self.assertEqual(m.frame(), [TITLES[0]])
        m.call(PRODUCERS[0], 0)
        m.start(3)
        m.tick(2.5)
        m.start(3)
        self.assertEqual(m.frame(), [TITLES[3]])
        m.tick(.01)
        m.frame()
        self.assertFalse(m.frame())
        m.put(0xE602B4, 4)
        m.start(2)
        m.put(0xA82D30, 4)
        m.tick(1.6)
        self.assertFalse(m.frame())
        self.assertNotEqual(m.get(TIMERS+8), DISABLED)
        m.put(0xA82D30, 0)
        self.assertEqual(m.frame(), [TITLES[2]])
        self.assertFalse(m.frame())

    def test_conflicts(self):
        m = Replay()
        m.start(1)
        m.tick(.2)
        m.start(6)
        m.tick(.15)
        m.start(7)
        self.assertEqual(m.frame(), [PROMPTS[0], TITLES[6]])
        backings = [q for _, q in m.strips if q[0][2] == 0xFF060608]
        self.assertEqual(len(backings), 2)
        self.assertLess(backings[0][-1][1], backings[1][0][1])
        for addr in (0xBA3178, 0xBA31C4, 0xB70B2C, 0xB71840, 0xB38C30, 0xB61B54, 0xB62A74):
            m.put(addr, 1)
            self.assertFalse(m.frame() or m.strips or m.cameras)
            m.put(addr, 0)
        # A penalty card is one of the two pop-ups above. Closed early it leaves its own flag set for the rest of the game (seen 12/26).
        m.put(0xBA7FF4, 1)
        self.assertEqual(m.frame(), [PROMPTS[0], TITLES[6]])
        m.tick(2)
        m.frame()
        self.assertEqual(m.frame(), [PROMPTS[0]])

    def test_motion_possession_and_loose_ball(self):
        m = Replay()
        m.start(6)
        samples = []
        for _ in range(5):
            m.frame()
            samples.append(m.strips[0][1][0][0])
            m.tick(.05)
        self.assertLess(samples[0], samples[1])
        self.assertLess(samples[1], samples[2])
        self.assertEqual(samples[2:], [samples[2]]*3)
        self.assertEqual(m.strips[3][1][0][2], m.get(0x4E7FE8+28*3))
        m.put(0xE60280, AWAY)
        m.put(0xE60284, HOME)
        m.frame()
        self.assertEqual(m.strips[3][1][0][2], m.get(0x4E7FE8+28*19))
        m.put(0xE5FC00, 0x1180000)
        m.put(0x1180014, 0x1180100)
        for i in range(4):
            m.put(0xA82940+0xF0+20*i, bits(1))
        m.put(0x1180104, bits(385))
        m.frame()
        self.assertLess(m.strips[0][1][3][1], 250)
        m.put(0x1180104, bits(310))
        m.frame()
        self.assertLess(m.strips[0][1][3][1], 250)
        m.put(0x1180104, bits(220))
        m.frame()
        self.assertGreater(m.strips[0][1][0][1], 720)

    def test_it_rises_with_the_scorebar(self):
        """The league strip lifts the scorebar and writes how far, of 480 lines, next to the lane's flag."""
        for i in range(10):
            m = Replay()
            self.assertEqual(m.get(0xBD7FF0), 0)
            m.start(i)
            m.frame()
            plain = [v for _, v in m.strips]
            for up in (23, 9, 0):
                m.cpu.mem_write(0xBD7FF1, bytes([up]))
                m.frame()
                self.assertEqual([[(x, y+2*up, *rest) for x, y, *rest in v] for _, v in m.strips], plain)

    def test_clubs_and_missing_assets(self):
        m = Replay()
        m.start(3)
        receiving = m.get(0x4E7FE8+19*28)
        m.frame()
        self.assertEqual(m.strips[3][1][0][2], receiving)
        m.put(0xE60280, AWAY)
        m.put(0xE60284, HOME)
        m.frame()
        self.assertEqual(m.strips[3][1][0][2], receiving)
        m.start(4)
        m.frame()
        self.assertEqual(m.strips[3][1][0][2], receiving)
        m.start(0)
        m.logos = False
        self.assertEqual(m.frame(), [TITLES[0]])
        self.assertEqual(m.strips[4][0], 'font')
        m.put(0xE60280, 0)
        m.frame()
        self.assertEqual(m.strips[3][1][0][2], 0xFF444852)
        m.put(0xA90EE8, 0)
        self.assertFalse(m.frame() or m.strips or m.cameras)

    def test_switch_and_integrity(self):
        raw = retail()
        self.assertIs(look.apply_parts(raw), raw)
        self.assertTrue(look.verify(raw))
        applied = look.apply_parts(raw, captions=True)
        self.assertEqual(len(applied), len(raw))
        self.assertTrue(look.verify(applied, captions=True))
        self.assertIs(look.apply_parts(applied, captions=True), applied)
        self.assertFalse(look.verify(applied, captions=True, widescreen=False))
        image = XbeImage(raw)
        damaged = bytearray(applied)
        damaged[image.offset(look.J, 1)] ^= 1
        self.assertEqual(look.status(damaged), "foreign")
        with self.assertRaises(ValueError):
            look.apply_parts(damaged, captions=True)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"default.xbe"
            f.write_bytes(raw)
            self.assertEqual(look.apply(f)["changed_bytes"], 0)
            self.assertEqual(f.read_bytes(), raw)
            self.assertGreater(look.apply(f, captions=True)["changed_bytes"], 0)
            self.assertEqual(f.read_bytes(), applied)
            self.assertTrue(look.verify(f, captions=True))
            self.assertEqual(look.apply(f, captions=True)["changed_bytes"], 0)

    def test_disc_with_the_classic_seamen(self):
        """Their jump at the primary colour's reader is another option's work; anything else there is still refused."""
        from mod_editor.core import nfl2k5_classic_crowd as crowd
        raw = bytearray(retail())
        image = XbeImage(bytes(raw))
        text = image.section(look.T)

        def seal(data):
            data[text.header+36:text.header+56] = look._digest(bytes(data), text)
            return bytes(data)
        fields = [f for f in crowd.shared_guard_fields() if f[0] == 0x68D70]
        self.assertEqual(len(fields), 1)
        for va, before, after, _label in fields:
            off = image.offset(va, len(after))
            self.assertEqual(bytes(raw[off:off+len(before)]), before)
            raw[off:off+len(after)] = after
        disc = seal(raw)
        self.assertEqual(look.status(disc), "retail")
        done = look.apply_parts(disc, captions=True)
        self.assertTrue(look.verify(done, captions=True))
        self.assertEqual(done[off:off+len(after)], after)
        raw[off+1] ^= 1
        self.assertEqual(look.status(seal(raw)), "foreign")

    def test_patch_order(self):
        from mod_editor.core import (nfl2k5_audible_legend as panel,
                                     nfl2k5_scorebug_runtime as bar,
                                     nfl2k5_widescreen as screen)
        path = ROOT.parent/"ref"/"nfl2k5_last_play_look.py"
        if not path.exists():
            path = ROOT/"mod_editor"/"core"/path.name
        if not path.exists():
            self.skipTest("needs last-play reference")
        spec = importlib.util.spec_from_file_location("mod_editor.core.last_play_reference", path)
        last = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(last)
        spans = {key: resource(outer)[at:at+size] for key, (outer, at, size, _) in last.SCENES.items()}
        # Reserve the real owners together, as in a combined build. No caption reservation.
        base, _ = bar.space.apply(retail(), (*bar.REQUESTS, *panel.REQUESTS, *last.REQUESTS), scaleout=True)

        def compose(order):
            exe, art = base, spans
            for step in order:
                if step == 'C':
                    exe = look.apply_parts(exe, captions=True)
                elif step == 'S':
                    exe, _ = bar.apply(exe)
                elif step == 'A':
                    exe, _ = panel.apply(exe)
                elif step == 'W':
                    exe, _ = screen.apply(exe)
                elif step == 'L':
                    exe, art = last.apply_parts(exe, art, cards=True, field=True)
            self.assertEqual(bar.status(exe), 'applied')
            self.assertEqual(panel.status(exe), 'applied')
            self.assertTrue(bar.playcall_layout.valid(exe, applied=True))
            self.assertEqual(last._states(exe, art, True), dict(cards='applied', field='applied'))
            self.assertTrue(look.verify(exe, captions=True))
            return hashlib.sha256(exe).digest(), art

        self.assertEqual(compose('CWSLA'), compose('ASLWC'))

    def test_same_tick_latest_in_both_orders(self):
        m = Replay()
        for events in ((1,2), (2,1), (4,6), (6,4), (0,1), (1,0), (4,5,2)):
            m.call(0x14F620)
            for i in events:
                m.start(i)
            self.assertEqual(m.frame(), [TITLES[events[-1]]])

    def test_producers_match_retail(self):
        patched, stock = Replay(), Replay(payload=retail())
        for setting in (0, 1):
            for phase in (0, 1, 2, 3, 4, 5):
                for m in (patched, stock):
                    m.call(0x14F620)
                    m.put(0xE60190, setting)
                    m.put(0xE602B4, phase)
                for i in (0,1,2,3,4,5,6,3,0):
                    for m in (patched, stock):
                        m.start(i)
                        m.tick(.1)
                    self.assertEqual(stock.cpu.mem_read(TIMERS, 28), patched.cpu.mem_read(TIMERS, 28))
                for m in (patched, stock):
                    m.call(0x14F9E0, 0)
                self.assertEqual(stock.get(TIMERS), patched.get(TIMERS))

    def test_assembly_matches_template(self):
        import shutil
        import subprocess
        from tests.mod_editor._gnu_elf32_as import gnu_elf32_as
        if not gnu_elf32_as() or not all(shutil.which(t) for t in ("ld", "objcopy")):
            self.skipTest("requires GNU ELF32 binutils")
        with tempfile.TemporaryDirectory() as temp:
            def run(*argv):
                subprocess.run(argv, cwd=temp, check=True)
            run("as", "--32", ROOT/"tools/nfl2k5_caption_look.s", "-o", "caption.o")
            run("ld", "-m", "elf_i386", "--section-start=.j=0x1196b0", "--section-start=.t=0x14f5d0",
                "-e", "transients", "caption.o", "-o", "caption")
            for name, code in ((".t", look._T), (".j", look._J)):
                run("objcopy", "-j", name, "-O", "binary", "caption", "section")
                self.assertEqual((Path(temp)/"section").read_bytes().ljust(len(code), b"\x90"), code)

    def test_xiso_and_rollback(self):
        from mod_editor.core import platform_compat as io
        from unittest.mock import patch
        raw = retail()
        prefix = bytearray(34*2048)
        prefix[65536:65556] = prefix[33*2048-20:33*2048] = b"MICROSOFT*XBOX*MEDIA"
        struct.pack_into("<II", prefix, 65556, 33, 28)
        struct.pack_into("<HHIIBB11s", prefix, 33*2048, 0, 0, 34, len(raw), 32, 11, b"default.xbe")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"game.iso"
            path.write_bytes(prefix+raw)
            self.assertTrue(look.verify(path))
            write, writes = io.pwrite, []

            def short(fd, data, offset):
                writes.append(offset)
                return write(fd, data[:4] if len(writes) == 2 else data, offset)

            with patch.object(io, 'pwrite', short):
                with self.assertRaisesRegex(ValueError, "short caption write"):
                    look.apply(path, captions=True)
            self.assertEqual(path.read_bytes(), prefix+raw)
            look.apply(path, captions=True, widescreen=False)
            self.assertTrue(look.verify(path, captions=True, widescreen=False))
            self.assertEqual(path.read_bytes(), prefix+look.apply_parts(raw, captions=True, widescreen=False))


if __name__ == "__main__":
    unittest.main()
