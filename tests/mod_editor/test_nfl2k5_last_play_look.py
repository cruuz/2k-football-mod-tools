"""Offline USA disc checks. No GPU, network or live emulator needed."""
from itertools import permutations
from pathlib import Path
from types import ModuleType
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from mod_editor.core import nfl2k5_last_play_look as lp
from nfl2k5_playcall_projection import DEFAULT_XBE, DEFAULT_PACK, OuterImage, pc, wide, word
from nfl2k5_scorebug_projection import StaticMachine, read_fonts


def band_colors():
    import re
    header = (ROOT/'tools/ui_look/band_colors.h').read_text()
    rows = re.findall(r'\[\s*(\d+)\]\s*=\s*(0x[\da-f]+)u', header)
    result = {f'{int(k):02}': int(v, 16) for k, v in rows}
    assert len(rows) == len(result) == 32
    return result


def image_fixture(xbe, spans):
    # Small XDVDFS partition with one pack and only the three live spans.
    sector = 2048
    sectors = 400
    pack = bytearray(sectors*sector)
    struct.pack_into('<4I', pack, 0, 347, 0, 1, sectors)
    cursor = 3
    for i in range(347):
        length = 0
        for name, (outer, off, size, _) in lp.SCENES.items():
            if outer == i:
                a = cursor*sector + off
                pack[a:a+size] = spans[name]
                length = max(length, off+size)
        struct.pack_into('<3I', pack, 156+12*i, i, length, cursor)
        cursor += (length+sector-1)//sector
    start = 36+sectors
    iso = bytearray(start*sector)
    magic = b'MICROSOFT*XBOX*MEDIA'
    iso[32*sector:32*sector+20] = iso[33*sector-20:33*sector] = magic
    struct.pack_into('<II', iso, 32*sector+20, 33, 64)
    for at, link, pos, size, attr, name in (
            (33*sector, 8, start, len(xbe), 32, b'default.xbe'),
            (33*sector+32, 0, 34, 16, 16, b'vc_53450030'),
            (34*sector, 0, 36, len(pack), 32, b'0')):
        struct.pack_into('<HHIIBB', iso, at, 0, link, pos, size, attr, len(name))
        iso[at+14:at+14+len(name)] = name
    iso[36*sector:] = pack
    return iso+xbe


class Disabled(unittest.TestCase):
    def test_no_open_or_allocation(self):
        self.assertEqual(lp.apply(None)['changed_bytes'], 0)
        self.assertEqual(lp.apply_parts(b'opaque', {}), (b'opaque', {}))


@unittest.skipUnless(DEFAULT_XBE.is_file() and DEFAULT_PACK.is_dir(), 'local USA game required')
class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xbe = DEFAULT_XBE.read_bytes()
        with OuterImage(DEFAULT_PACK) as ar:
            cls.spans = {name: ar.read(ar.entries[i].virtual_offset+off, n)
                         for name, (i, off, n, _) in lp.SCENES.items()}
        cls.fonts = read_fonts(DEFAULT_PACK/'0')

    def test_image_transaction_and_switches(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder)/'trial.xiso'
            original = image_fixture(self.xbe, self.spans)
            path.write_bytes(original)
            self.assertTrue(lp.verify(path))
            lp.apply(path)
            self.assertEqual(path.read_bytes(), original)
            write = OuterImage.write
            calls = []

            def fail_once(ar, at, data):
                calls.append(at)
                if len(calls) == 2:
                    raise IOError('injected')
                return write(ar, at, data)

            with mock.patch.object(OuterImage, 'write', fail_once), self.assertRaises(IOError):
                lp.apply(path, cards=True, field=True)
            self.assertEqual(path.read_bytes(), original)
            lp.apply(path, field=True)
            self.assertTrue(lp.verify(path, field=True))
            field_only = path.read_bytes()
            with mock.patch('mod_editor.core.nfl2k5_depth_chart_storage.write_image_xbe',
                            side_effect=IOError('growth failed')), self.assertRaises(IOError):
                lp.apply(path, cards=True)
            self.assertTrue(path.read_bytes() == field_only)
            receipt = lp.apply(path, cards=True)
            self.assertEqual(receipt['memory_growth'], 3 * lp.space.PAGE)
            self.assertEqual(receipt['file_growth'], lp.space.EXT_FILE_SIZE - len(self.xbe))
            self.assertTrue(lp.verify(path, field=True, cards=True))
            self.assertEqual(lp.apply(path, cards=True, field=True)['changed_bytes'], 0)

    def test_changed_ranges(self):
        # Start at the allocator boundary. A second owner before us shifts
        # the page and catches any dependency on the first available VA.
        space = lp.space
        plan = (('another_owner', 'code', 1024, 16), *lp.REQUESTS)
        before, _ = space.apply(self.xbe, plan, scaleout=True)
        row = lp._allocation(before)
        self.assertEqual(row['size'], 4096)
        image = lp.XbeImage(before)
        self.assertTrue(image.section(row['va'], row['size']).executable)
        original = image_fixture(before, self.spans)
        start = len(original) - len(before)
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder)/'ranges.xiso'
            path.write_bytes(original)
            receipt = lp.apply(path, cards=True, field=True)
            self.assertTrue(lp.verify(path, cards=True, field=True))
            updated = path.read_bytes()
        self.assertEqual(len(updated), len(original))
        self.assertEqual(receipt['memory_growth'], 0)
        after = updated[start:]
        self.assertEqual(lp.XbeImage(after).read(0xCE910, 42*16), image.read(0xCE910, 42*16))
        self.assertEqual(space.layout(before)['allocations'], space.layout(after)['allocations'])

        # Independent list of approved hook lengths. The only metadata edits
        # in v3 are three section digests and the two content seals.
        hooks = {0x71CA1: 6, 0x71FEF: 8, 0xADDEF: 5, 0x723B8: 5, 0xAA5C0: 5,
                 0x7269B: 5, 0x71F5E: 5, 0xADF70: 5, lp.PAGE_DRAW: 5, lp.PAGE_WORDS: 5,
                 0x7233C: 10, 0x71C11: 15, 0x71C3E: 82, 0x71F84: 92, 0x647E0: 5}
        allowed = [(image.offset(va, n), n, f'hook {va:#x}') for va, n in hooks.items()]
        allowed += [(row['raw'], 4096, 'last play page'),
                    (space.DIRECTORY+20, 32, 'directory SHA256'),
                    (space.SCALE_DIRECTORY+12, 32, 'code SHA256')]
        for va in (lp.BODY, row['va'], space.SCALE_DIRECTORY_VA):
            section = image.section(va)
            self.assertEqual(after[section.header+36:section.header+56], lp._digest(after, section))
            allowed.append((section.header+36, 20, section.name+' SHA1'))
        allowed = [(start+at, n, name) for at, n, name in allowed]
        pack = 36*2048
        for name, (index, off, size, _) in lp.SCENES.items():
            sector, = struct.unpack_from('<I', original, pack+156+index*12+8)
            allowed.append((pack+sector*2048+off, size, name))

        # Scan the entire fixture independently of the production writer.
        runs = []
        for at, (x, y) in enumerate(zip(original, updated)):
            if x != y:
                if runs and runs[-1][1] == at:
                    runs[-1][1] += 1
                else:
                    runs.append([at, at+1])
        print('Exclusive ends. Archive offsets relative to XISO, executable offsets relative to XBE.')
        for lo, hi in runs:
            labels = [name for at, n, name in allowed if at <= lo and hi <= at+n]
            origin, kind = (start, 'XBE ') if lo >= start else (0, 'XISO')
            print(f'{kind} {lo-origin:#010x}..{hi-origin:#010x}', *labels)
            self.assertEqual(len(labels), 1, (lo, hi))
        self.assertEqual(receipt['changed_bytes'], sum(hi-lo for lo, hi in runs))
        self.assertEqual(list(lp._changed_ranges(before, after)),
                         [(lo-start, hi-start) for lo, hi in runs if lo >= start])
        print(len(runs), 'ranges,', receipt['changed_bytes'], 'changed bytes')

    def test_private_page_guard(self):
        space = lp.space
        reserved, _ = space.apply(self.xbe, lp.REQUESTS, scaleout=True)
        row = lp._allocation(reserved)
        # Even valid allocator seals cannot legitimize a different lookup.
        page = bytearray(lp._program(row['va'])[0])
        page[4] ^= 1
        foreign, _ = space.install_code(reserved, lp.OWNER, bytes(page))
        with self.assertRaises(ValueError):
            lp.apply_parts(foreign, self.spans, cards=True)
        patched, spans = lp.apply_parts(reserved, self.spans, cards=True)
        damaged = bytearray(patched)
        damaged[row['raw']] ^= 1
        self.assertEqual(lp._states(bytes(damaged), spans, True)['cards'], 'foreign')
        with self.assertRaises(ValueError):
            lp.apply_parts(bytes(damaged), spans, cards=True)

    def test_install_orders_128mb_heads(self):
        # Read source directly to avoid writing bytecode into either sibling.
        def sibling(name):
            core = ROOT.parents[1]/f'b81-{name}/wt/mod_editor/core'
            path = core/f'nfl2k5_{name}_look.py'
            if not path.is_file():
                self.skipTest(f'missing sibling worktree {path}')
            module = ModuleType('mod_editor.core.' + path.stem)
            module.__file__ = str(path)
            module.__package__ = 'mod_editor.core'
            source = path.read_bytes()
            print(name, lp._sha(source))
            exec(compile(source, str(path), 'exec'), module.__dict__)
            return module

        call, pause = sibling('playcall'), sibling('pause')
        options = dict(heads=True, memory_mb=128)
        plan = (*lp.REQUESTS, *pause.REQUESTS, *call.requests(**options))
        base, _ = lp.space.apply(self.xbe, plan, scaleout=True)
        with OuterImage(DEFAULT_PACK) as ar:
            original = ar.read_entry(346)

        def spans(game, last):
            result = {lp.LAST: last}
            for name, (index, at, size, _) in lp.SCENES.items():
                if index == 346:
                    result[name] = game[at:at+size]
            return result

        reference = None
        for order in permutations(('last', 'playcall', 'pause')):
            with self.subTest(order=order):
                xbe, game, last = base, original, self.spans[lp.LAST]
                for owner in order:
                    if owner == 'playcall':
                        xbe, game = call.apply(xbe, game, enabled=True, **options)
                    elif owner == 'pause':
                        xbe, game = pause.apply(xbe, game, enabled=True)
                    else:
                        xbe, edited = lp.apply_parts(xbe, spans(game, last), cards=True, field=True)
                        last = edited[lp.LAST]
                        buf = bytearray(game)
                        for name, (index, at, size, _) in lp.SCENES.items():
                            if index == 346:
                                buf[at:at+size] = edited[name]
                        game = bytes(buf)
                self.assertTrue(call.verify(xbe, game))
                self.assertTrue(call.heads_enabled(xbe))
                self.assertTrue(pause.verify(xbe, game, widescreen=True))
                self.assertEqual(lp._states(xbe, spans(game, last), True),
                                 dict(cards='applied', field='applied'))
                result = (xbe, game, last)
                if reference is None:
                    reference = result
                self.assertTrue(result == reference, order)
                print(' -> '.join(order), 'verified', lp._sha(xbe), flush=True)

    def test_compose_and_refuse(self):
        a = lp.apply_parts(self.xbe, self.spans, cards=True)
        self.assertEqual(lp._states(*a, True), dict(cards='applied', field='retail'))
        b = lp.apply_parts(self.xbe, self.spans, field=True)
        self.assertEqual(b[1], self.spans)
        both = lp.apply_parts(*b, cards=True)
        self.assertEqual(both, lp.apply_parts(*a, field=True))
        self.assertTrue(pc.valid(both[0], applied=False))
        self.assertEqual(len(both[0]), len(a[0]))
        self.assertEqual(len(b[0]), len(self.xbe))
        self.assertEqual(lp._allocation(both[0])["size"], lp.space.PAGE)
        for key, span in self.spans.items():
            self.assertEqual(span[:32], a[1][key][:32])
            self.assertEqual(len(span), len(a[1][key]))
        for replacement in (a[1][lp.LAST], b'x'*6176):
            with self.assertRaises(ValueError):
                lp.apply_parts(self.xbe, {**self.spans, lp.LAST: replacement}, cards=True)
        with self.assertRaises(ValueError):
            lp.apply_parts(*both, cards=True, widescreen=False)

    def machine(self, wide_screen, field=True, cards=True):
        payload = wide.apply(self.xbe)[0] if wide_screen else self.xbe
        payload, spans = lp.apply_parts(payload, self.spans, cards=cards, field=field, widescreen=wide_screen)
        m = StaticMachine(payload)
        if cards:
            m.card_labels = lp._program(lp._allocation(payload)["va"])[1]
        self.addCleanup(m.close)
        m.record = False
        m.put(0xA6A9D0, 720)
        m.put(0xA6A9D4, 480)
        m.uc.mem_write(0x28110, b'\xc3')  # GPU submission
        m.uc.mem_write(0x627C0, bytes.fromhex('31c0 c3'))  # standard near plane
        for va, _, new, _ in pc.edits():
            m.uc.mem_write(va, new)
        m.run(0x5F460, ecx=0)
        return m, spans

    def run_saved(self, m, at, args=(), **regs):
        saved = dict(esi=0x11110000, edi=0x22220000, ebx=0x33330000, ebp=0x44440000)
        saved.update(regs)
        top = m.uc.reg_read(m.x.UC_X86_REG_FPSW) & 0x3800
        m.run(at, args, limit=4000000, **saved)  # also asserts exact ESP after RET
        for name in ('esi', 'edi', 'ebx', 'ebp'):
            self.assertEqual(m.uc.reg_read(getattr(m.x, 'UC_X86_REG_'+name.upper())), saved[name], name)
        self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_FPSW) & 0x3800, top)

    def test_interpolation_and_full_camera(self):
        for aspect in (True, False):
            for field in (True, False):
                m, _ = self.machine(aspect, field)
                # Execute actual interpolation, all seven setters and mapper.
                m.uc.mem_write(0x72346, bytes.fromhex('83c440 c3'))
                m.run(0x2ac80, ecx=0xA82940)
                lens = m.floats(wide.ACTIVE_CAMERA_VA, 16)
                for mode in (1, 2, 0):
                    m.put(0xB38C38, mode)
                    for fraction in (0., .5, 1., .5, 0.):
                        m.float(0xB38C34, fraction)
                        m.put(0xB38C30, 1)
                        # Provide the caller's 64 bytes of aligned locals.
                        stub = 0x5100000
                        if not hasattr(m, 'entry'):
                            m.uc.mem_map(stub, 4096)
                            m.uc.mem_write(stub, b'\x83\xec\x40\xe9'+struct.pack('<i', 0x7225d-stub-8))
                            m.entry = stub
                        self.run_saved_camera(m, stub)
                        m.run(0x2ac80, ecx=0xA82940)
                        rect = m.floats(0xA82940+0x250, 8)
                        if field or not mode:
                            self.assertEqual(rect, [40,16,0,0,680,464,1,0])
                            self.assertEqual(m.floats(wide.ACTIVE_CAMERA_VA, 16), lens)
                        elif fraction == 1:
                            target = (315.2,26.064,648,217.36) if mode == 1 else (65.6,212.88,398.4,410)
                            for a, b in zip(rect[:2]+rect[4:6], target):
                                self.assertAlmostEqual(a, b, places=3)

    def run_saved_camera(self, m, stub):
        # ESI is the aspect output of the original instruction sequence.
        m.run(stub, ebx=57, edi=97, ebp=81)
        for reg, value in ((m.x.UC_X86_REG_EBX,57), (m.x.UC_X86_REG_EDI,97), (m.x.UC_X86_REG_EBP,81)):
            self.assertEqual(m.uc.reg_read(reg), value)
        self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_ESI), m.get(0xA839F8))

    def relocate(self, m, span):
        base = m.alloc(len(span))
        m.uc.mem_write(base, span[32:])
        desc = base+1792
        m.run(0x151650, ecx=base+32, limit=500000)  # MRKS relocator includes 2F140
        self.assertEqual(m.get(base+32), desc)
        self.assertEqual(m.get(base+40), base+80)
        m.run(0x71870, edi=desc)
        m.run(0x71960, (word(1.),), edi=desc)
        m.run(0x71630, edi=desc)
        return base

    def test_the_card_stands_on_the_call_screen(self):
        """The bright rims of the card and of the call screen begin at the same place, through the game's own cameras."""
        from nfl2k5_playcall_projection import project
        from mod_editor.core import nfl2k5_playcall_look as call_screen
        rim = call_screen.left_rim()
        self.assertAlmostEqual(rim, 410-396-3.4, places=4)           # look.s: rim_left, rim_r
        for aspect in (True, False):
            (left, _, right, _), (ox, _) = lp.layout(lp.LAST, aspect)
            bright = left+(right-left)/640
            self.assertAlmostEqual(bright-360, rim-320, places=4)
            layers, _ = lp._art(lp.LAST, aspect)
            self.assertAlmostEqual(min(p[0] for p in layers[2][2])+left, bright, places=4)       # the strip that is the rim
            self.assertAlmostEqual(right-left, 640*720/1706 if aspect else 360, places=4)        # as wide as before
        m, _ = self.machine(False)
        m.run(0x69030)
        places = []
        for camera, x in ((0xA83F20, rim), (0xB38C50, bright-360)):
            if camera == 0xB38C50:
                m.run(0x2BC60, ecx=camera)
                m.run(0x2BA10, (0x4E9650, 0x4E9640, 0x4E9630), ecx=camera, edx=0x4E9660)
            m.run(0x2AC80, ecx=camera)
            places.append(project(m.floats(wide.ACTIVE_CAMERA_VA+0xF0, 16), (x, 100, 0))[0])
        self.assertAlmostEqual(*places, places=3)

    def test_opening_phase(self):
        from nfl2k5_playcall_projection import scene_sources
        m, _ = self.machine(True)
        _, _, source = scene_sources(DEFAULT_PACK)[0]
        base = m.alloc(len(source))
        m.uc.mem_write(base, source)
        desc = base+256
        m.run(0x2f140, ecx=desc, limit=500000)
        nodes = [m.get(desc+40)+96*j for j in range(4)]
        for node in nodes:
            m.run(0xaa440, eax=m.get(node), edi=desc)
            m.float(node+84, 240-pc.SHIFT)
        for phase, y in ((.155, 427), (1/6, 406), (.5, 406), (1., 406)):
            m.run(0x2f010, (word(phase),), ecx=desc, limit=500000)
            for node in nodes:
                self.assertAlmostEqual(16+m.floats(m.get(node+20)+52, 1)[0], y, delta=.1)

    def test_native_cards(self):
        import unicorn
        for aspect in (True, False):
            m, spans = self.machine(aspect)
            m.load_fonts(self.fonts)
            lines = []

            def draw(u, addr, size, _):
                lines.append((m.read_string(0xAA28F0), m.floats(0xAA2830, 16)))

            m.uc.mem_write(0xF1D50, bytes.fromhex('c20c00'))
            m.uc.hook_add(unicorn.UC_HOOK_CODE, draw, begin=0xF1D50, end=0xF1D50)
            for name, span in spans.items():
                base = self.relocate(m, span)
                desc = base+1792
                mat = m.get(desc+32)
                self.assertEqual(m.read_string(m.get(mat+128)), 'clubmark')
                (l,t,r,b), (ox,oy) = lp.layout(name, aspect)
                self.assertTrue(40 <= l < r <= 680)
                self.assertTrue((16 <= t < b < 217) if name == lp.LAST else (205 < t < b < 406))
                shape = m.get(desc+48)
                points = m.get(shape+212)
                coords = [struct.unpack('<3h', m.uc.mem_read(points+6*i, 6)) for i in range(m.get(shape+76))]
                xs, ys, _ = zip(*coords)
                scale = m.floats(shape+28, 1)[0]
                box = (ox+min(xs)*scale/32767, oy-max(ys)*scale/32767,
                       ox+max(xs)*scale/32767, oy-min(ys)*scale/32767)
                for got, expected in zip(box, (l,t,r,b)):
                    self.assertAlmostEqual(got, expected, delta=.02)
                if name != lp.LAST:
                    if aspect:
                        self.assertEqual([round(l*1706/720),2*t,round(r*1706/720),2*b],
                                         [1030,590,1470,800])
                    self.assertGreaterEqual(815-2*b, 14)
                    # Alpha alone produced the solid blue block. Check the
                    # relocated material flag AND every submitted tint pair.
                    self.assertTrue(m.get(mat+112) & 2)
                    row = m.get(shape+112)+128
                    self.assertEqual(m.get(row)&65535, 0)
                    cmd = m.get(row+120)
                    n = (m.get(cmd+8)>>18 & 2047)*2
                    indices = struct.unpack(f'<{n}H',m.uc.mem_read(cmd+12,n*2))
                    self.assertGreaterEqual(n, 4)
                    for j, index in enumerate(indices):
                        self.assertEqual(m.get(m.get(shape+216)+10*index)>>24, 0 if j%2 else 255)
                        self.assertTrue(t < oy-coords[index][1]*scale/32767 < t+26)
                    continue
                for msg in ('Kickoff returned by Britain Covey (PHI) for 23 yards (Phillips)',
                            'W'*255, 'A |R2|\nB', 'short'):
                    lines.clear()
                    record = base+80
                    old = bytes(m.uc.mem_read(record, 144))
                    self.run_saved(m, m.card_labels['wrap'], ecx=record, edx=m.string(msg))
                    self.assertEqual(bytes(m.uc.mem_read(record, 144)), old)
                    self.assertTrue(1 <= len(lines) <= 3)
                    if msg.startswith('Kickoff'):
                        self.assertEqual(' '.join(s for s, _ in lines), msg.upper())
                    if msg.startswith('W'):
                        self.assertEqual(len(lines), 3)
                        self.assertEqual(''.join(s for s, _ in lines), msg)
                    for i, (s, matrix) in enumerate(lines):
                        self.assertNotIn('|', s)
                        self.assertAlmostEqual(186-matrix[13], t+(34+i*10 if len(lines)==3 else 37+i*13), delta=.1)
                        width = sum(next((g.advance for g in self.fonts[7].glyphs if g.codepoint == ord(c)),
                                         self.fonts[7].space_advance) for c in s)
                        self.assertLessEqual(360+matrix[12]+matrix[0]*width, r-2)

    def last_frame(self, aspect=True, field=True, cards=True, *, events=None):
        """Capture MRKS, gradient vertices and FONT calls at submission.
        Use real play type dispatch, stat labels, number and full-name formatting.
        The game log, roster, season totals and texture service are fixtures.
        """
        import unicorn
        m, spans = self.machine(aspect, field, cards)
        m.load_fonts(self.fonts)
        base = self.relocate(m, spans[lp.LAST])
        desc = base+1792
        m.put(0xB38C3C, base+32)
        home, away = 0xE5FC20, 0xE5FC60
        m.put(0xE60280, home)
        m.put(0xE60284, away)
        m.put(home+56, 1)
        m.put(away+56, 0)
        m.put(home+0x1C, 0xB30864)
        m.put(0xE53804, 1)
        m.put(0xB38C30, 2)
        m.put(0xB38C38, 1)
        m.float(0xB38C34, 1.)
        m.run(0x2bc60, ecx=0xB38C50)
        m.run(0x2ba10, (0x4e9650,0x4e9640,0x4e9630), ecx=0xB38C50, edx=0x4e9660)
        color = m.alloc(4)
        play, man, stats = m.alloc(128), m.alloc(256), m.alloc(4096)
        for address, code in {
                0x2DE60: 'c3', 0xAE810: 'c3', 0x2CB90: 'c20800',
                0x2D2A0: 'c20c00', 0x2CBE0: 'c3', 0x2CA70: 'c3', 0x2CA00: 'c3',
                0x449E0: 'b834120000 c20400', 0x6B410: 'a1'+lp._u(color)+' c3',
                0x719C0: '31c0 c3', 0xCCF80: 'b8'+lp._u(play)+' c3',
                0x150620: 'c3', 0xBBA60: 'b8'+lp._u(man)+' c3',
                0xCB240: 'd90495'+lp._u(stats)+' c20400',
                0xBBE30: '31c0 c3', 0xABE90: 'b801000000 c3',
                0xAE740: 'c20400', 0x128C70: '31c0 c3', 0x771F0: '31c0 c3',
                0x8A4B0: 'c3', 0xE7170: 'c3'}.items():
            m.uc.mem_write(address, bytes.fromhex(code))
        if events is None:
            events = []
        primitive = {}

        def capture(u, address, size, _):
            ecx = u.reg_read(m.x.UC_X86_REG_ECX)
            if address == 0x150620:
                u.mem_write(ecx, (message+'\0').encode('utf-16le'))
            elif address == 0xE7170:
                u.reg_write(m.x.UC_X86_REG_EAX, portrait)
            elif address == 0x1513D0:
                # The retail multi-line report bypasses F1D50.
                events.append(('retail', m.get(ecx+128), []))
            elif address == 0x2D2A0:
                mat = m.get(m.uc.reg_read(m.x.UC_X86_REG_ESP)+12)
                primitive['mat'] = m.floats(mat, 16) if mat else None
            elif address == 0x2CB90:
                primitive['uv'] = m.floats(m.uc.reg_read(m.x.UC_X86_REG_ESP)+4, 2)
            elif address == 0x2CBE0:
                primitive['color'] = ecx
            elif address == 0x2CA70:
                point = m.floats(ecx, 3)+[1]
                mat = primitive['mat']
                if mat:
                    pos = [sum(point[j]*mat[4*j+i] for j in range(4)) for i in range(3)]
                    events[-1][-1].append((pos, primitive['uv'], primitive['color']))
                else:
                    events.append(('vertex', point[:3], primitive['color']))
            elif address == 0x2DE60:
                events.append(('scene', ecx))
            else:
                rec = u.reg_read(m.x.UC_X86_REG_EBX)
                events.append(('text', m.read_string(0xAA28F0), m.floats(0xAA2830,16),
                               m.floats(rec+96,3), []))

        for address in (0x150620, 0xE7170, 0x2D2A0, 0x2CB90, 0x2CBE0, 0x2CA70, 0x2DE60, 0xF1D50 if cards else 0x1513D0):
            m.uc.hook_add(unicorn.UC_HOOK_CODE, capture, begin=address, end=address)

        m.put(0xB30864+0x138, m.string('Tampa Bay'))
        m.put(0xB30864+0x104, m.string('Buccaneers'))
        message = ''
        portrait = 0
        def render(kind, first, last, sentence, totals, photo=0x5678, tint=0xffc4182e):
            nonlocal message, portrait
            message, portrait = sentence, photo
            events.clear()
            m.put(color, tint)
            m.put(play, kind)
            m.put(man+16, m.string(first))
            m.put(man+20, m.string(last))
            m.put(man+52, 1)
            for index, value in totals.items():
                m.float(stats+4*index, value)
            self.run_saved(m, 0x721D0, (word(.016),))
            self.run_saved(m, 0x71C20)
            return list(events)
        return m, desc, render

    def test_club_bands(self):
        for aspect in (True, False):
            m, desc, render = self.last_frame(aspect)
            mat = m.get(desc+32)
            for key, expected in band_colors().items():
                m.put(0xB30864+0x10C, m.string(key))
                render(11, '', '', 'Penalty.', {})
                self.assertEqual(m.get(mat+24), expected, key)
                self.assertEqual(m.get(mat+512+24), 0xffffffff)
            for key in ('31', '32', '33', '34', '35', '36', '38', '99', '100', '00X', 'XX', None):
                m.put(0xB30864+0x10C, m.string(key) if key else 0)
                render(11, '', '', 'Penalty.', {}, tint=0xff123456)
                self.assertEqual(m.get(mat+24), 0xff123456, key)

    def test_submitted_frame(self):
        # One machine per aspect, cycling between man, team and man again.
        cases = (
            (1, 'Leonard', 'Fournette', 'Runs up the middle for 5 yards. Tackle by Bobby Wagner.',
             {3:5,80:23}, ['5','23','YDS','CAR']),
            (0x19, 'Zane', 'Gonzalez', 'Makes a 47-yard field goal. Washington takes the lead.',
             {200:2,199:3}, ['2','3','ATT','FG']),
            (5, 'John', 'Smith', 'Penalty. Holding on the offense. Ten yards.', {}, []),
            (11, '', '', 'False start on Tampa Bay. Five-yard penalty. Replay third down.', {}, []),
            (4, 'Jeremiah', 'Owusu-Koramoah',
             'Intercepts the pass at the Cleveland 12 and returns it 88 yards for a touchdown. '
             'The ruling on the field stands after review.', {50:12,23:1}, ['12','1','INT','TKL']),
            (1, 'Montgomery-Williams', 'Washington-Worthington', 'W'*255,
             {3:123,80:1234}, ['123','1234','YDS','CAR']),
        )
        for aspect in (True, False):
            m, desc, render = self.last_frame(aspect)
            # Exercise arbitrary legacy tints using an unassigned asset code.
            m.put(0xB30864+0x10C, m.string("31"))
            mat = m.get(desc+32)
            (l,t,r,b),_ = lp.layout(lp.LAST, aspect)
            if aspect:
                self.assertEqual([2*t,round((r-l)*1706/720),2*b], [62,640,212])
            for i,(kind,first,last,msg,stats,expected) in enumerate(cases):
                with self.subTest(wide=aspect, kind=kind, first=first):
                    tint = 0xffc4182e-i*0x010101
                    photo = 0 if i==2 else 0x5678
                    events = render(kind,first,last,msg,stats,photo,tint)
                    self.assertEqual(m.get(mat+24), tint)
                    # Check the actual gradient primitives before the mesh.
                    self.assertEqual(events[8], ('scene',desc))
                    self.assertEqual([(x+360,186-y,c>>24) for tag,(x,y,z),c in events[:8]],
                                     [(x,y,a) for y,a in ((150,0),(16,110),(464,120),(210,0))
                                      for x in (-45,765)])                  # beyond both edges of the wide picture
                    from mod_editor.core import nfl2k5_widescreen as wide
                    self.assertEqual(m.get(0xB38C50+wide.STAMP_OFFSET), wide.STAMP_PIXELS, "not cut at 4:3")
                    self.assertTrue(all(e[0]=='text' for e in events[9:]))
                    self.assertEqual([m.get(mat+j*128+48) for j in (1,3,4)],
                                     [0x1234,photo,0] if first and photo else [0,0,0x1234])
                    draws = [e for e in events[9:] if e[1]]
                    strings = [e[1] for e in draws]
                    split = strings.index('LAST PLAY')
                    self.assertIn(split,(1,2,3))
                    self.assertEqual(('' if msg.startswith('WW') else ' ').join(strings[:split]), msg.upper())
                    self.assertEqual(strings[split+1:], [(first+' '+last).strip().upper() or 'TAMPA BAY BUCCANEERS', *expected])
                    if i==0:
                        self.assertEqual(strings[0], 'RUNS UP THE MIDDLE FOR 5 YARDS.')
                    if first == 'Jeremiah':
                        self.assertEqual(split, 3)
                        normal = .35 * (.78 if aspect else 1.04) * .875
                        for row in draws[:split]:
                            self.assertAlmostEqual(abs(row[2][5])*40, 14, delta=.01)
                            self.assertGreaterEqual(row[2][0]/normal, .8)
                    boxes = []
                    for _,s,matrix,_,vertices in draws:
                        self.assertEqual(len(vertices), 4*len(s.replace(' ','')))
                        xs = [360+p[0] for p,_,_ in vertices]
                        ys = [186-p[1] for p,_,_ in vertices]
                        self.assertTrue(l < min(xs) <= max(xs) < r, s)
                        self.assertTrue(t < min(ys) <= max(ys) < b, s)
                        for a0,b0,a1,b1 in boxes:
                            self.assertTrue(max(xs)<=a0 or min(xs)>=a1 or max(ys)<=b0 or min(ys)>=b1, s)
                        boxes.append((min(xs),min(ys),max(xs),max(ys)))
            # A camera cut can leave no MRKS or zero entries. Never draw
            # the previous team's card or enter the record loop in that case.
            mrks = m.get(0xB38C3C)
            m.put(mrks, 0)
            self.run_saved(m, 0x71C20)
            m.put(mrks, desc)
            m.put(mrks+4, 0)
            self.run_saved(m, 0x71C20)
            m.put(0xB38C3C, 0)
            self.run_saved(m, 0x71C20)

    def test_club_heading(self):
        for aspect in (True, False):
            m, _, render = self.last_frame(aspect)
            def headings():
                events = render(11, '', '', 'Penalty.', {})
                return [e[1] for e in events if e[0] == 'text' and e[1]]

            self.assertEqual(headings(), ['PENALTY.', 'LAST PLAY', 'TAMPA BAY BUCCANEERS'])
            # Switch the play side at BBE30. Keep the retail 150680 and both
            # context getters, then rename the away club in place.
            m.uc.mem_write(0xBBE30, bytes.fromhex('b801000000 c3'))
            m.uc.ctl_remove_cache(0xBBE30, 0xBBE36)
            for city, nickname in [('Cleveland', 'Browns'), ('New Anchorage', 'Mountain Lions')]:
                m.put(0xB30A58+0x138, m.string(city))
                m.put(0xB30A58+0x104, m.string(nickname))
                self.assertEqual(headings(), ['PENALTY.', 'LAST PLAY', (city+' '+nickname).upper()])
            m.put(0xB30A58+0x104, 0)
            self.assertEqual(headings(), ['PENALTY.', 'LAST PLAY'])
            m.uc.mem_write(0x61C60, bytes.fromhex('31c0 c3'))
            m.uc.ctl_remove_cache(0x61C60, 0x61C66)
            self.assertEqual(headings(), ['PENALTY.', 'LAST PLAY'])

    def test_report_width(self):
        for aspect in (True, False):
            m, _, render = self.last_frame(aspect)
            unit = (.78 if aspect else 1.04)*.875
            # A word fits at 80% until one more glyph pushes it over.
            width = next(g.advance for g in self.fonts[7].glyphs if g.codepoint == ord('W'))
            room = 428*(720/1706 if aspect else 360/640)
            count = int(room/(width*.4*unit*.8))
            for n, height in ((count, 16), (count+1, 14), (count, 16)):
                message = 'W'*n+' '+'W'*n
                events = render(11, '', '', message, {})
                rows = events[9:next(i for i,e in enumerate(events) if e[0]=='text' and e[1]=='LAST PLAY')]
                self.assertEqual(len(rows), 2 if height==16 else 3)
                self.assertEqual(''.join(e[1] for e in rows).replace(' ', ''), 'W'*(n*2))
                for row in rows:
                    self.assertAlmostEqual(abs(row[2][5])*40, height, delta=.01)
                    self.assertGreaterEqual(row[2][0]/(height/40*unit), .8)

    def test_field_without_cards(self):
        _,desc,render = self.last_frame(cards=False)
        events = render(1,'Leonard','Fournette','Touchdown!',{3:6,80:28})
        self.assertEqual(events[8], ('scene',desc))
        self.assertEqual(len([e for e in events if e[0]=='vertex']), 8)
        self.assertEqual([e[1] for e in events[9:12]], [lp.SENTENCE, 0x0F5ECD3D, 0x2F24BA28])
        self.assertEqual(len([e for e in events if e[0]=='retail']), 11)

    def check_rush_heading(self, payload, expected_code):
        from mod_editor.core.nfl2k5_espn_wipes_boards import _outer_image
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder)/'rush.xiso'
            path.write_bytes(image_fixture(payload, self.spans))
            lp.apply(path, cards=True, widescreen=False)
            self.assertTrue(lp.verify(path, cards=True, widescreen=False))
            with path.open('rb') as stream, _outer_image()(path) as ar:
                self.xbe, self.spans, _, _ = lp._read(stream, ar)
        image = lp.XbeImage(self.xbe)
        self.assertEqual(image.read(0xE9A4B4, 8), expected_code.encode('utf-16le').ljust(8, b'\0'))
        _, _, render = self.last_frame(aspect=False, field=False)
        events = render(1, 'Leonard', 'Fournette', 'Touchdown!', {3:6, 80:28})
        self.assertEqual(events[-1][1], 'CAR')

    def test_rush_heading_retail(self):
        self.check_rush_heading(self.xbe, 'CAR')

    def test_rush_heading_new_club_names(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        self.check_rush_heading(names.apply_xbe(self.xbe)[0], '04')

    def test_cards_without_field(self):
        _,desc,render = self.last_frame(field=False)
        events = render(1,'Leonard','Fournette','Touchdown!',{3:6,80:28})
        self.assertEqual(events[0], ('scene',desc))
        self.assertEqual([e[1] for e in events[1:]],
                         ['TOUCHDOWN!', 'LAST PLAY', 'LEONARD FOURNETTE', '6','28','YDS','CAR'])

    def test_update_draw_and_team_binding(self):
        for aspect in (True, False):
            with self.subTest(widescreen=aspect):
                self.check_draw(aspect)

    def test_gamecast_page(self):
        """MyNFL's GameCast Live draws the same scene: right size, right words, no white boxes; other boxes as before."""
        import unicorn
        for aspect in (True, False):
            with self.subTest(widescreen=aspect):
                m, spans = self.machine(aspect)
                m.load_fonts(self.fonts)
                scene = self.relocate(m, spans[lp.LAST]) + 32
                box, page, camera = m.alloc(0x100), m.alloc(0x40), m.alloc(0x400)
                m.put(box+0x50, scene)
                m.put(page+0xC, 0xA90480)              # the page's own list of words

                def place(name):
                    m.put(box+0xC, name)
                    m.run(0x66930, ecx=camera)
                    m.run(0x2BA10, (0x4FF220, 0x4FF210, 0x4FF200), ecx=camera, edx=0x4FF230)
                    before = m.floats(camera+0x40, 16)
                    self.run_saved(m, m.card_labels['page'], ecx=camera, ebx=box)
                    self.assertEqual(m.floats(wide.ACTIVE_CAMERA_VA+0x40, 16), m.floats(camera+0x40, 16))
                    return before, m.floats(camera+0x40, 16)

                before, other = place(0x154AD14F)
                self.assertEqual(before, other)
                x, y, wide_by, high_by = lp.PAGE_PLACE[aspect]
                x += (lp.PAGE_HOME[aspect]-lp.layout(lp.LAST, aspect)[0][0])*wide_by
                before, ours = place(lp.PAGE_CARD)
                rows = [before[i:i+4] for i in range(0, 16, 4)]
                want = [[q*wide_by for q in rows[0]], [q*high_by for q in rows[1]], rows[2],
                        [d+x*p+y*q for p, q, d in zip(rows[0], rows[1], rows[3])]]
                for got, value in zip(ours, sum(want, [])):
                    self.assertAlmostEqual(got, value, places=3)
                # true proportions: a 4:3 page of 640 against the camera of 720 in the game
                (left, _, right, _), (ox, _) = lp.layout(lp.LAST, aspect)
                shape = (right-left)*wide_by / (75*high_by)
                self.assertAlmostEqual(shape, 640/150 if aspect else 320/75, delta=.02)
                # the page's card stays where it was when the call screen's card moved to the left (2026-12-24)
                self.assertAlmostEqual((left-ox)*wide_by+x, -22.5423 if aspect else -22.4672, places=3)
                self.assertLess((left-ox+(right-left))*wide_by+x, 249)     # the little field begins there
                outputs = []
                m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: outputs.append(m.read_string(0xAA28F0)),
                              begin=0x150F20, end=0x150F20)
                for address, code in {0x150F20: 'c3', 0x150490: 'c70131000000 c20800',
                                      0x150620: 'c70161000000 c3', 0x150650: 'c70162000000 c3'}.items():
                    m.uc.mem_write(address, bytes.fromhex(code))
                m.run(0x2ac80, ecx=0xA82940)
                self.run_saved(m, 0x143450, (page, 0, box, 0))
                self.assertEqual([t for t in outputs if t], ['A', 'LAST PLAY', 'B', '1', '1', '1', '1'])
                # the report without the tacklers, but with a club in brackets
                for told, want in (('ran left for 7 yards (Uche, Anderson)', 'ran left for 7 yards'), ('for 0 yards (Key)', 'for 0 yards'),
                                   ('deflected by J. Bradberry (MIA)', 'deflected by J. Bradberry (MIA)'),
                                   ('pass to D. Robinson (SF) for 2 yards. TOUCHDOWN!', 'pass to D. Robinson (SF) for 2 yards. TOUCHDOWN!'),
                                   ('', ''), (')', ')')):
                    m.uc.mem_write(0x150620, b'\xc3')
                    m.uc.ctl_remove_cache(0x150620, 0x150630)
                    text = m.string(told)
                    self.run_saved(m, m.card_labels['page_words'], ecx=text, edx=1)
                    self.assertEqual(m.read_string(text), want)
                # the call screen puts its own size back
                record = m.get(scene+8)
                size = lambda: [round(m.floats(record+at, 1)[0], 3) for at in (0, 0x14, 0x58, 0x44)]
                self.assertAlmostEqual(size()[1], struct.unpack_from('<f', spans[lp.LAST], 32+100)[0]*.85, places=3)
                want = [struct.unpack_from('<f', spans[lp.LAST], 32+80+at)[0] for at, _ in lp._report(aspect)]
                for (_, value), scene_value in zip(lp._report(aspect), want):
                    self.assertAlmostEqual(value, scene_value, places=3)
                rows = m.get(scene+1792)
                self.assertEqual([m.get(rows+128*i+8) & 1 for i in range(5)], [0, 1, 0, 0, 1])

    def check_draw(self, aspect):
        import unicorn
        m, spans = self.machine(aspect)
        m.load_fonts(self.fonts)
        outputs, requests, baselines = [], [], {}
        key = lp.LAST

        def capture(u, addr, size, _):
            if addr == 0x449E0:
                requests.append((m.read_string(u.reg_read(m.x.UC_X86_REG_ECX)),
                                 m.read_string(m.get(u.reg_read(m.x.UC_X86_REG_ESP)+4))))
            else:
                outputs.append(m.read_string(0xAA28F0))
                matrix = m.floats(0xAA2830, 16)
                baselines[outputs[-1]] = 186-matrix[13]
                (l,t,r,b), _ = lp.layout(key, aspect)
                self.assertTrue(l < 360+matrix[12] < r)
                self.assertTrue(t < 186-matrix[13] < b)

        for address in (0xF1D50, 0x449E0):
            m.uc.hook_add(unicorn.UC_HOOK_CODE, capture, begin=address, end=address)
        # Keep game camera setup, role choice, animation, material walk, MRKS
        # dispatch, timer, formatting, FONT 7 width, alignment and restore.
        # Replace only external services and the selected play/stat sources.
        for address, code in {
                0x69880: 'c21c00', 0x2DE60: 'c3', 0xAE810: 'c3', 0xF1D50: 'c20c00',
                0x449E0: 'b834120000 c20400', 0x6B410: 'b8665544ff c3',
                0x719C0: '31c0 c3', 0x71A00: '31c0 c3', 0x150400: '31c0 c3',
                0x150680: 'b86408b300 c3', 0x150490: 'c70131000000 c20800',
                0x150620: 'c70161000000 c3', 0xCCF80: '31c0 c3',
                0xABE90: 'b801000000 c3', 0xAE740: 'c20400', 0x128C70: '31c0 c3',
                0x771F0: '31c0 c3', 0x8A4B0: 'c3'}.items():
            m.uc.mem_write(address, bytes.fromhex(code))
        home, away = 0xE5FC20, 0xE5FC60
        m.put(0xE60280, home)
        m.put(0xE60284, away)
        m.put(home+0x1C, 0xB30A58)
        m.put(0xE53804, 1)
        m.put(0xB719C0, 1)
        m.float(0xB719C4, 2.)
        m.put(0xB38F00, m.string('Gun Doubles'))
        m.put(0xB38F04, 3)
        m.put(0xB38F08, 1)
        m.put(0xB38F0C, 1)
        m.run(0x2bc60, ecx=0xB38C50)
        m.run(0x2ba10, (0x4e9650,0x4e9640,0x4e9630), ecx=0xB38C50, edx=0x4e9660)
        # A synthetic scorebar with the real layout signature, one team and
        # a distinct plate. Without a matching code the 6B410 colour wins.
        m.put(0xB30864+0x10C, m.string("31"))
        m.put(0xB30A58+0x10C, m.string("36"))
        score = m.alloc(0x5000)+256
        m.put(0xA95528, score)
        m.put(score-160, 0x35525053)
        m.put(score+0x3F98, 512)
        note = score+0x3F74+512
        m.put(note, 0x35544E54)
        m.put(note+4, 1)
        m.put(note+8, 0x4500)
        m.put(score+0x4400, m.get(m.get(0xB30864+0x10c)))
        m.put(score+0x4410, 0xFF114477)
        for mode, key in ((1,lp.LAST), (2,lp.CHOSE)):
            base = self.relocate(m, spans[key])
            m.put(0xB38C38+4*mode, base+32)
            m.put(home+56, mode == 1)
            m.put(away+56, mode == 2)
            m.put(0xB38C30, 2)
            m.put(0xB38C38, mode)
            self.run_saved(m, 0x721D0, (word(.016),))
            self.assertEqual(m.get(0xB38C30), 2)
            self.assertEqual(m.get(m.get(base+1792+32)+(512 if mode == 1 else 128)+48), 0x1234)
            self.assertEqual(m.get(m.get(base+1792+32)+24), 0xFF114477 if mode == 1 else 0xFF445566)
            m.run(0x2ac80, ecx=0xa82940)
            previous = m.floats(wide.ACTIVE_CAMERA_VA+0xf0, 16)
            outputs.clear()
            self.run_saved(m, 0x71C20)
            self.assertEqual(m.floats(wide.ACTIVE_CAMERA_VA+0xf0, 16), previous)
            if mode == 1:
                self.assertEqual(outputs[:2], ['A', 'LAST PLAY'])
                self.assertEqual(outputs[2:], ['1']*4)
            else:
                self.assertEqual(outputs, ['2', 'DEFENSE SELECT PLAY', '3', '1', '1', 'SECONDS',
                                           'WR', 'RB', 'TE', 'GUN DOUBLES', 'OFFENSE CHOSE'])
                timed = baselines['GUN DOUBLES']
                m.float(0xB719C4, -1.)
                outputs.clear()
                self.run_saved(m, 0x71C20)
                self.assertEqual(outputs, ['', '', '3', '1', '1', '', 'WR', 'RB', 'TE',
                                           'GUN DOUBLES', 'OFFENSE CHOSE'])
                self.assertAlmostEqual(baselines['GUN DOUBLES']-timed, 8, delta=.01)
                m.put(0xB38F00, 0)
                m.put(0xB719C0, 0)
                outputs.clear()
                self.run_saved(m, 0x71C20)
                self.assertFalse(any('SECOND' in s or 'SELECT' in s for s in outputs))
                self.assertNotIn('GUN DOUBLES', outputs)
        self.assertEqual(requests, [('HOME','logo'), ('AWAY','logo')])
        # The card band must win even with a different matching TNT5 plate.
        m.put(0xB30A58+0x10C, m.string("22"))
        m.put(score+0x4400, m.get(m.get(0xB30A58+0x10C)))
        self.run_saved(m, 0x721D0, (word(.016),))
        self.assertEqual(m.get(m.get(base+1792+32)+24), band_colors()['22'])
        # In the separate choose state, AA490 animates the other MRKS at t=0.
        key = lp.CHOOSE
        choose = self.relocate(m, spans[lp.CHOOSE])
        m.put(0xB719BC, choose+32)
        m.put(0xB719C0, 1)
        m.float(0xB719C4, 4.)
        m.put(away+0x1C, 0xB30864)
        m.put(0xB30864+0x10C, m.string("37"))
        self.run_saved(m, 0xAA490, (word(.016),))
        self.assertEqual(m.get(m.get(choose+1792+32)+128+48), 0x1234)
        self.assertEqual(m.floats(m.get(m.get(choose+1792+40)+20)+48, 2), [0., -140.])
        mat = m.get(choose+1792+32)
        self.assertEqual(m.get(mat+24), band_colors()['37'])
        self.run_saved(m, m.card_labels['colour'], ecx=0, esi=mat)
        self.assertEqual(m.get(mat+128+48), 0)
        self.assertEqual(m.get(mat+128+24), 0)
        # Standalone chooser has its own formation source and visibility bit.
        m.run(0x2bc60, ecx=0xB719D0)
        m.run(0x2ba10, (0x4f0e10,0x4f0e00,0x4f0df0), ecx=0xB719D0, edx=0x4f0e20)
        m.put(0xB38C30, 0)
        m.float(0xB719C8, -.016)
        context, formation = m.alloc(16), m.alloc(32)
        m.put(home+12, context)
        m.put(context+4, formation)
        m.put(formation, m.string('I Form'))
        # Retail exposes counts even when the name is masked. Compare
        # all submitted text for two different hidden formations.
        m.uc.mem_write(formation+5, bytes([8,8,9,9,9,10]+[0]*5))
        m.put(home+56, 1)
        for flags in (0, 0x40):
            m.uc.mem_write(formation+4, bytes([flags]))
            outputs.clear()
            self.run_saved(m, 0xADBB0)
            self.assertIn('OFFENSE CHOSE', outputs)
            self.assertEqual('I FORM' in outputs, flags == 0)
            self.assertEqual(outputs[2:5], ['3','1','2'])
            self.assertIn('SECONDS', outputs)
        hidden = outputs.copy()
        m.put(formation, m.string('Secret formation'))
        outputs.clear()
        self.run_saved(m, 0xADBB0)
        self.assertEqual(outputs, hidden)
        m.float(0xB719C4, 1.)
        outputs.clear()
        self.run_saved(m, 0xADBB0)
        self.assertIn('SECOND', outputs)
        self.assertNotIn('SECRET FORMATION', outputs)
        m.put(0xB38C30, 2)
        # Both players now call. The original mismatch gate tears down the
        # preview before touching a scene, even with no valid scene left.
        m.put(home+56, 1)
        m.put(0xB38C40, 0)
        self.run_saved(m, 0x721D0, (word(.016),))
        self.assertEqual(m.get(0xB38C30), 0)
        self.assertEqual(m.floats(0xA82940+0x250, 8), [40,16,0,0,680,464,1,0])


if __name__ == '__main__':
    unittest.main()
