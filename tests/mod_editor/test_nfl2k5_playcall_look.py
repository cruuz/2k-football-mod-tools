"""CPU witnesses for the play selection patch. No disc or emulator writes."""
import os
import re
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from mod_editor.core import nfl2k5_playcall_look as look
from nfl2k5_playbook_position_recode import OuterImage
from nfl2k5_scorebug_projection import StaticMachine

GAME = Path(os.getenv("NFL2K5_GAME_DIR", ROOT / "extracted/ESPN NFL 2K5 (USA)"))
PACK = GAME / "vc_53450030"


def machine(payload):
    m = StaticMachine(payload)
    m.record = False
    return m


def board(m):
    scene = m.alloc(0x5000) + 256
    m.put(0xa95528, scene)
    m.put(scene-160, 0x35525053)
    m.put(scene+0x3f98, 0x400)
    tail = scene+0x3f74+0x400
    m.put(tail, 0x35544e54)
    m.put(tail+4, 32)
    m.put(tail+8, 0x40c0)
    for i in range(32):
        row = scene+0x3fc0+20*i
        m.uc.mem_write(row, f"{i:02}".encode("utf-16le"))
        m.put(row+16, 0xff000000 | (0xc4182e if i == 27 else 0x112200+i))


def relocate(m, decoded):
    base = m.alloc(len(decoded))
    m.uc.mem_write(base, decoded)
    desc = base+256
    m.run(0x2f140, ecx=desc, limit=500000)
    for i in range(m.get(desc+36)):
        node = m.get(desc+40)+96*i
        m.run(0xaa440, eax=m.get(node), edi=desc)
        m.float(node+84, 186)
    m.run(0x2f010, (0x3f800000,), ecx=desc, limit=500000)
    return desc


@unittest.skipUnless((GAME / "default.xbe").exists() and (PACK / "0").exists(), "retail resources")
class Playcall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (GAME / "default.xbe").read_bytes()
        with OuterImage(PACK) as archive:
            cls.data = archive.read_entry(346)
        cls.p, cls.d = look.apply(cls.raw, cls.data, enabled=True)
        cls.base = look._allocation(cls.p)["va"]

    def setUp(self):
        self.m = machine(self.p)
        self.addCleanup(self.m.close)

    def test_patch(self):
        self.assertEqual(look.apply(self.raw, self.data), (self.raw, self.data))
        self.assertEqual(look.apply(self.p, self.d, enabled=True), (self.p, self.d))
        self.assertTrue(look.verify(self.p, self.d))
        self.assertEqual(look.status(self.p, self.data), "foreign")
        self.assertEqual(len(self.d), len(self.data))
        self.assertEqual(look.status(self.raw, self.data), "retail")
        row = look._allocation(self.p)
        self.assertEqual(row["size"], 24*1024)
        self.assertEqual(look.requests(), ((look.OWNER, "code", 24*1024, 16),))
        self.assertEqual(len(look.code_for(row["va"])), row["size"])
        self.assertIn(len(self.p), look.space.accepted_file_sizes())
        self.assertFalse(look.space.is_scaleout(self.p))

        def mapped(payload):
            return sum((r.size+4095)//4096*4096 for r in look.XbeImage(payload).sections)
        self.assertLessEqual(mapped(self.p)-mapped(self.raw), 65536)
        damaged = bytearray(self.p)
        damaged[row["raw"]+22] ^= 1
        with self.assertRaises(ValueError):
            look.verify(bytes(damaged), self.d)
        for (_, at, span), (_, _, old) in zip(look._spans(self.d), look._spans(self.data)):
            self.assertEqual(span[:32], old[:32])
            self.assertEqual(len(span), len(old))

    def test_console_processor_has_every_instruction(self):
        """The Xbox has a Pentium III: SSE1, no SSE2. On it 66 0F 6E is the MMX move, which leaves XMM alone and
        marks the whole x87 stack as used. Unicorn and the PC emulators run the SSE2 form, so no run shows it."""
        from capstone import CS_ARCH_X86, CS_MODE_32, Cs
        body = look.code_for(self.base)
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        found = []
        for at in range(len(look.BODY)):
            if body[at] in (0x66, 0xF2) and body[at+1] == 0x0F or body[at:at+2] == b"\xf3\x0f":
                i = next(md.disasm(body[at:at+15], self.base+at), None)
                single = body[at] == 0xF3 and body[at+2] not in (0x5B, 0x6F, 0x70, 0x7E, 0x7F, 0xE6)
                if i and "xmm" in i.op_str and not single:
                    found.append(f"{at:#x} {i.mnemonic} {i.op_str}")
        self.assertEqual(found, [])

    def test_sides(self):
        m = self.m
        board(m)
        header = (ROOT / 'tools/ui_look/band_colors.h').read_text()
        colors = {int(k): int(v, 16) for k, v in re.findall(r'\[ *([0-9]+)\] = (0x[0-9a-f]+)', header)}
        self.assertEqual(set(colors), {*range(31), 37})
        teams = [m.alloc(512), m.alloc(512)]
        for va, value in ((0x61c50, teams[0]), (0x61c60, teams[1]), (0x77b00, 0), (0x77b40, 0),
                          (0xc4b90, 0), (0x6b5b0, 0xff222222)):
            m.uc.mem_write(va, b"\xb8"+struct.pack("<I", value)+b"\xc3")
        # TXTR resolver returns HOME or AWAY name pointer as an observable handle.
        m.uc.mem_write(0x449e0, bytes.fromhex("89c8 c20400"))
        frame = m.alloc(128)
        for index, at, span in look._spans(self.d):
            if index == 86:
                continue
            menu = 0xb70b2c if index == 83 else 0xb71840
            desc = relocate(m, look._open(span, index).decoded)
            head = m.get(desc+32)+(3 if index == 83 else 2)*128
            m.put(menu+0x64, head)
            m.put(frame+16, menu+20)
            team = teams[index-83]
            m.put(menu+28, team)
            for i, color in colors.items():
                pane = menu+0x88+48*(i%4)
                foot = head+(1, 6, 7, 9)[i%4]*128
                m.put(pane+32, foot)
                m.put(team+268, m.string(f"{i:02}"))
                m.run(self.base+look.LABELS["pane"], ebp=frame, esi=pane, edi=82, ebx=21)
                self.assertEqual((m.get(head+24), m.get(foot+24)), (color, color))
                self.assertEqual(m.read_string(m.get(head+384+48)), "HOME" if index == 83 else "AWAY")
                for reg, expected in [(m.x.UC_X86_REG_EBX, 21), (m.x.UC_X86_REG_ESI, pane),
                                      (m.x.UC_X86_REG_EDI, 82), (m.x.UC_X86_REG_EBP, frame)]:
                    self.assertEqual(m.uc.reg_read(reg), expected)
        m.put(0xa95528, 0)
        m.run(0xab880, esi=menu)
        self.assertEqual(m.get(head+24), colors[37])
        m.put(team+268, m.string("31"))
        m.run(0xab880, esi=menu)
        self.assertEqual(m.get(head+24), 0xff222222)

    def test_package_letters_whole_and_apart(self):
        """CHOOSE PACKAGE: every set of positions of the 32 books, in all three boxes: no letter left out.

        The page is the offense's only (AD6C0 passes its menu), so only there two texts must stand apart: on defense no page calls
        this routine, and the original puts a sixth DL and a third deep DB on another man's place."""
        # (category code, {role: men}) as the books of 12/24 store them
        offense = [(0, {5: 2, 6: 1, 7: 2, 8: 3, 10: 1, 11: 1}), (1, {5: 2, 6: 1, 7: 2, 8: 3, 9: 1, 10: 1}),
                   (2, {5: 2, 6: 1, 7: 2, 8: 2, 9: 1, 10: 1, 11: 1}), (3, {5: 2, 6: 1, 7: 2, 8: 2, 9: 2, 10: 1}),
                   (4, {5: 2, 6: 1, 7: 2, 8: 1, 9: 2, 10: 1, 11: 1}), (5, {5: 2, 6: 1, 7: 2, 8: 1, 9: 3, 10: 1}),
                   (6, {5: 2, 6: 1, 7: 2, 8: 1, 9: 3, 10: 1}), (7, {5: 2, 6: 1, 7: 2, 9: 3, 10: 1, 11: 1}),
                   (7, {5: 2, 6: 1, 7: 2, 9: 3, 10: 2}), (9, {5: 2, 6: 1, 7: 2, 8: 1, 9: 3, 10: 1}),
                   (9, {5: 2, 6: 1, 7: 2, 9: 4, 10: 1}), (10, {5: 2, 6: 1, 7: 2, 9: 5})]
        defense = [(11, {12: 2, 13: 3, 14: 3, 16: 1, 18: 2}), (11, {12: 2, 13: 3, 14: 3, 17: 1, 18: 2}),
                   (11, {12: 2, 13: 4, 14: 2, 16: 1, 18: 2}), (11, {12: 2, 13: 4, 14: 2, 17: 1, 18: 2}),
                   (12, {12: 2, 13: 3, 14: 2, 16: 1, 17: 1, 18: 2}), (13, {12: 2, 13: 2, 14: 3, 16: 1, 17: 1, 18: 2}),
                   (13, {12: 2, 13: 3, 14: 2, 16: 1, 17: 1, 18: 2}), (14, {12: 2, 13: 2, 14: 2, 16: 1, 17: 1, 18: 3}),
                   (14, {12: 2, 13: 3, 14: 1, 16: 1, 17: 1, 18: 3}), (15, {12: 2, 13: 2, 14: 1, 16: 1, 17: 1, 18: 4}),
                   (15, {12: 2, 13: 2, 14: 1, 16: 2, 18: 4}), (15, {12: 2, 13: 3, 16: 1, 17: 1, 18: 4}),
                   (16, {12: 2, 13: 1, 14: 1, 16: 2, 17: 1, 18: 4}), (16, {12: 2, 13: 1, 14: 1, 16: 2, 17: 2, 18: 3})]

        def draw(payload, code, roles, left):
            import unicorn
            m = machine(payload)
            m.load_fonts(list(fonts(PACK)))
            m.uc.mem_write(0x2d2a0, bytes.fromhex("c20c00"))
            m.uc.mem_write(0x2cbe0, b"\xc3")
            for va in (0x2ca70, 0x2ca00):
                m.uc.mem_write(va, b"\xc3")
            for va, code_ in ((0x2cb90, "c20800"), (0x2cb50, "c20c00")):
                m.uc.mem_write(va, bytes.fromhex(code_))
            texts, reg = [], lambda n: m.uc.reg_read(getattr(m.x, "UC_X86_REG_" + n))

            def text(u, va, *_):
                at = reg("ECX") + 16
                texts.append([m.read_string(reg("EDX")), *m.floats(at, 2), ""])

            def letter(u, va, *_):
                texts[-1][3] += chr(reg("EAX") & 0xffff)
            m.uc.hook_add(unicorn.UC_HOOK_CODE, text, begin=0xf1c70, end=0xf1c70)
            m.uc.hook_add(unicorn.UC_HOOK_CODE, letter, begin=0xefe26, end=0xefe26)      # a letter that is kept
            men = [r for r, n in roles.items() for _ in range(n)]
            self.assertEqual(len(men), 11 - (code <= 10 and 0 not in roles))
            category = m.alloc(64)
            m.uc.mem_write(category + 4, bytes([code, *([0] * (11 - len(men))), *men]))
            m.run(0x144620, ecx=xyz(m, left, 340), edx=category, eax=int(code > 10), limit=3000000)
            return texts

        lost = set()
        # the third box of the wide picture starts at about 474; 485 leaves room for a wider one
        for code, roles in offense + defense:
            for left in (12.5, 243.5, 474.5, 485):
                with self.subTest(code=code, roles=roles, left=left):
                    got = draw(self.p, code, roles, left)
                    want = roles.get(8, 0) + roles.get(9, 0) + roles.get(10, 0) + roles.get(11, 0) if code <= 10 else 11
                    self.assertEqual(len(got), want)
                    for word, _, _, kept in got:
                        self.assertEqual(kept, word)
                    for i, (_, x, y, _) in enumerate(got):
                        self.assertTrue(left + 4 <= x <= left + 186, (x, left))
                        for _, x2, y2, _ in got[:i] if code <= 10 else ():
                            self.assertTrue(abs(x-x2) >= 30 or abs(y-y2) >= 25, (got, x, x2))
                    if left == 474.5:
                        lost.add(any(a != b for a, _, _, b in draw(self.raw, code, roles, left)))
        self.assertEqual(lost, {True})       # the original leaves letters out there in every set

    def test_bar_waits_for_the_panel(self):
        """The bar is away exactly while the moving offense panel would lie over it, and back once the panel rests."""
        m = self.m
        index, _, span = next(look._spans(self.d))
        desc = relocate(m, look._open(span, index).decoded)
        site, = [va for va, old, _ in look.program(self.base) if va == 0x646dd]
        self.assertEqual(look.XbeImage(self.raw).read(site, 5), look._call(site, 0xfc360))
        flag = m.alloc(16)
        m.uc.mem_write(0xfc360, b"\xff\x05" + struct.pack("<I", flag) + b"\xc3")     # inc [flag]; ret

        def drawn():
            m.put(flag, 0)
            m.run(self.base+look.LABELS["bar_draw"])
            return m.get(flag)
        nodes = [m.get(desc+40)+96*i for i in range(m.get(desc+36))]
        m.put(0xb70b30, 0)
        m.put(0xb70c74, desc)
        self.assertEqual(drawn(), 1)                               # settled
        seen = []
        for step in range(0, 121):
            m.run(0x2f010, (struct.unpack("<I", struct.pack("<f", step/120/6))[0],), ecx=desc, limit=500000)
            y = [16+m.floats(m.get(node+20)+52, 1)[0] for node in nodes]
            self.assertLess(max(y)-min(y), .01)
            over = y[0]-175 < 454 and y[0]-3 > 407                 # the panel's top and foot, the bar's [407, 454)
            m.put(0xb70b30, 0)
            shown = drawn()
            self.assertFalse(over and shown, y[0])
            if not over and not 408 < y[0] < 632:
                self.assertEqual(shown, 1, y[0])
            seen.append(shown)
            m.put(0xb70b30, 1)                                     # the window is closed: always drawn
            self.assertEqual(drawn(), 1)
        self.assertEqual((seen[0], seen[-1]), (1, 1))
        self.assertGreater(seen.count(0), 20)
        self.assertEqual(sum(a != b for a, b in zip(seen, seen[1:])), 2)
        m.put(0xb70b30, 0)
        m.put(0xb70c74, 0)
        self.assertEqual(drawn(), 1)

    def test_letters_and_buttons(self):
        m = self.m
        batches, strings = capture(m)
        frame = menu_frame(m, 0xb70b2c)
        for name in ("Inside Zone Split Wk", "W"*63, "Singleback Doubles Tight"):
            batches.clear()
            m.run(self.base+look.LABELS["footer"], (2, 0, 0), ebp=frame,
                  edi=xyz(m, 40.5, 375), edx=m.string(name))
            self.assertEqual(strings[-1], (name.upper(), m.get(0xa90ecc+28), 0xfffcfcfc))
            xs = [v[0] for _, pts in batches for v in pts]
            self.assertTrue(40 <= min(xs) and max(xs) <= 209)
            self.assertEqual(len(batches), len(name.replace(" ", "")))
        for i in range(6):
            m.put(frame+16, xyz(m, 26.5, 375))
            token = m.get(0xaa2484+4*i)
            m.run(self.base+look.LABELS["button"], ebp=frame, edx=token)
            self.assertEqual(strings[-1][0], m.read_string(token))
            self.assertEqual(len(batches[-1][1]), 4)

    def test_pages(self):
        m = self.m
        batches, strings = capture(m)
        index, _, span = next(look._spans(self.d))
        desc = relocate(m, look._open(span, index).decoded)
        node = m.get(desc+40)+3*96
        menu = 0xb70b2c
        for offset in (104, 108):
            m.put(menu+offset, m.alloc(128))
        m.put(menu+76, m.alloc(32))
        m.put(menu+80, m.alloc(8))
        m.run(0x219a0, ecx=node, edx=0xe672d8)
        key = m.uc.reg_read(m.x.UC_X86_REG_EAX)
        for n in (1, 6, 19, 30):
            for form in (False, True):
                batches.clear()
                strings.clear()
                m.put(menu+48, ((n-1)*256+n//2) << (16*form))
                m.put(m.get(menu+(76 if form else 80)), m.string("SHOTGUN" if n == 19 else "W"*63))
                m.run(self.base+look.LABELS["pages"], (menu, int(form)), eax=node, edx=key)
                if not form:
                    m.run(0xab180, eax=node, edx=key, ebx=menu)
                self.assertEqual(len(strings), 1)
                boxes = [p for _, p in batches if p and p[0][-1] is None]
                if n == 1:
                    self.assertFalse(boxes)
                    self.assertTrue(all(m.get(m.get(menu+off)+8)&1 for off in (104,108)))
                    continue
                self.assertEqual(len(boxes), n + int(not form))
                if not form:
                    pair = boxes.pop()
                    self.assertEqual(len(pair), 8)
                    self.assertEqual({v[3] for v in pair}, {0xffa0a5ab})
                    self.assertGreater(min(v[0] for v in pair), boxes[-1][1][0])
                self.assertLess(max(x[0] for _, p in batches for x in p if x[-1]), boxes[0][0][0])
                self.assertLess(boxes[-1][1][0], 423)
                self.assertEqual([i for i, box in enumerate(boxes) if box[0][3] == 0xffffed00], [n//2])
                for a, b in zip(boxes, boxes[1:]):
                    self.assertLess(a[1][0], b[0][0])
                for j in (0, 1):
                    self.assertEqual(m.get(m.get(menu+108-4*j)+8) & 1, 1)
        batches.clear()
        strings.clear()
        m.uc.mem_write(m.get(menu+76)+5, bytes([0,5,5,6,7,7,8,9,9,9,10]))
        m.put(menu+48, 29*256)
        m.run(self.base+look.LABELS["pages"], (menu, 0), eax=node, edx=key)
        m.run(0xab180, eax=node, edx=key, ebx=menu)
        self.assertEqual(strings[-1][0], "1 RB   1 TE   3 WR")
        boxes = [p for _, p in batches if p and p[0][-1] is None]
        self.assertEqual(len(boxes), 31)
        self.assertEqual(len(boxes.pop()), 8)
        self.assertLess(max(v[0] for _,p in batches for v in p if v[-1]), boxes[0][0][0])
        self.assertLess(boxes[-1][1][0], 580)
        batches.clear()
        # During the transition a stale last-page index must not leave a
        # dash beside the name of a single-page kick return.
        m.put(m.get(menu+80)+4,0x12400900)
        m.put(menu+48,0x100)
        m.run(0xab180,eax=node,edx=key,ebx=menu)
        self.assertFalse(any(p and p[0][-1] is None for _,p in batches))
        batches.clear()
        m.put(menu+64, 1)
        m.run(self.base+look.LABELS["pages"], (menu, 1), eax=node, edx=key)
        m.run(0xab180, eax=node, edx=key, ebx=menu)
        self.assertFalse(batches)

        # The trim follows the animated page even with every label hidden.
        for index, _, span in look._spans(self.d):
            if index == 86:
                continue
            desc = relocate(m, look._open(span, index).decoded)
            menu = 0xb70b2c if index == 83 else 0xb71840
            m.put(menu+64, 1)
            for wide in (0, 1):
                node = m.get(desc+40)+(2+wide)*96
                batches.clear()
                m.run(self.base+look.LABELS["panel"], (menu, wide), eax=node)
                self.assertEqual(len(batches), 1)
                pts = batches[0][1]
                left = min(v[0] for v in pts)
                top = min(v[1] for v in pts)
                self.assertAlmostEqual(left, 10, places=1)
                self.assertAlmostEqual(top, 215 if index == 83 else 34.5, places=1)
                self.assertAlmostEqual(min(v[0] for v in pts if v[1] == top)-left, 4, places=2)

    def test_flip_rim(self):
        m = self.m
        batches, strings = capture(m)
        anchor = m.alloc(128)
        m.uc.mem_write(anchor+48, struct.pack("<3f", 620, 159.5, 680))
        m.run(self.base+look.LABELS["flip"], (2, 3, 0xe675fc), esi=anchor)
        self.assertIn("FLIP", strings[-1][0])
        radii = []
        for color in (0xffeef4fa, 0xff0a0b0c):
            x = [v[0] for _, p in batches for v in p if v[3] == color]
            radii.append(max(x)-min(x))
        self.assertTrue(0 < radii[0]-radii[1] <= 2.2)
        self.assertGreaterEqual(radii[0], 16)
        self.assertEqual(strings[-2][0], "|R2|")
        m.run(self.base+look.LABELS["coach"], (2, 3, 0xe67628), esi=anchor)
        self.assertEqual([x[0] for x in strings[-2:]], ["|L1|", "COACH'S PICK"])

    def test_tags(self):
        m = self.m
        batches, strings = capture(m)
        menu = 0xb70b2c
        frame = menu_frame(m, menu)
        play = m.alloc(16)
        m.put(frame+32, play)
        for flags, tag, fill in ((0, "RUN", 0xfffcfcfc), (8192, "PASS", 0xffffed00),
                                 (4096, None, 0), (64, None, 0)):
            for hidden in (0, 1):
                m.put(menu+64, hidden)
                m.put(play+4, flags)
                batches.clear()
                strings.clear()
                obj = m.alloc(128)
                m.float(obj+16, 17.5)
                m.float(obj+20, 253)
                m.float(obj+24, 686)
                name = "W"*40+" #88"
                m.run(self.base+look.LABELS["receiver"], ebp=frame, ecx=obj, edx=m.string(name))
                if tag and not hidden:
                    self.assertEqual(batches[0][1][0][3], fill)
                    pts = batches[0][1]
                    self.assertEqual(len(pts), 28)
                    self.assertAlmostEqual(pts[0][0]-min(v[0] for v in pts), 2.5)
                    self.assertEqual(strings[0], (tag, m.get(0xa90ecc+28), 0xff0e0e10))
                else:
                    self.assertEqual(len(strings), 1)
                self.assertEqual(strings[-1][0], name)
                self.assertLess(max(v[0] for _, pts in batches for v in pts), 213)

    def test_diagram(self):
        m = self.m
        batches, _ = capture(m)
        frame = menu_frame(m, 0xb70b2c)
        m.put(frame+44, 1)
        m.put(m.play+4, 3)
        m.float(0xbdfbf8, -600)
        for line in (-142.8, -1057.2):
            m.float(m.play+40, line)
            batches.clear()
            m.run(self.base+look.LABELS["field"], ebp=frame)
            self.assertEqual(len(batches), 1)
            for color, z in [(0xebffed00, line), (0xeb3a8cff, -600)]:
                pts = [p for p in batches[0][1] if p[3] == color]
                self.assertEqual(len(pts), 4)
                self.assertAlmostEqual(sum(p[2] for p in pts)/4, z, places=3)
                fade = [p for p in batches[0][1] if p[3] == color & 0xffffff]
                self.assertEqual(len(fade), 4)
                self.assertAlmostEqual(min(v[2] for v in fade), z-16.5, places=3)
                self.assertAlmostEqual(max(v[2] for v in fade), z+16.5, places=3)
        batches.clear()
        m.put(frame+44, 0)
        m.run(self.base+look.LABELS["field"], ebp=frame)
        self.assertFalse(any(p[3] == 0xebffed00 for _, vs in batches for p in vs))

    def test_streaming_portraits(self):
        import unicorn
        self.assertEqual(look.requests(heads=True, memory_mb=64), look.REQUESTS)
        self.assertFalse(look.heads_enabled(self.p))
        self.assertEqual(look.apply(self.p, self.d, enabled=True, heads=True, memory_mb=64),
                         (self.p, self.d))
        p, d = look.apply(self.raw, self.data, enabled=True, heads=True, memory_mb=128)
        self.assertTrue(look.heads_enabled(p))
        self.assertTrue(look.verify(p, d))
        base = look._allocation(p)["va"]
        m = machine(p)
        self.addCleanup(m.close)
        batches, _ = capture(m)
        m.put(0xbe4e20, 0x521078)
        menu = 0xb70b2c
        frame = menu_frame(m, menu)
        cat, form, play, roster = [m.alloc(256) for _ in range(4)]
        for i, addr in enumerate((cat, form, play, roster)):
            m.put(frame+24+4*i, addr)
        m.put(play+4, 0x400220e)
        m.put(frame+44, 1)
        m.put(play+8, 0xb12d14)
        node = m.alloc(32)
        m.put(play+12, node)
        m.uc.mem_write(node, bytes.fromhex('0100000001044080 0300000000000000 0404000000003180 0602000010350200'))
        guy, anchor = m.alloc(128), xyz(m, 41, 367)
        m.put(roster+6*4,guy)
        requests = []
        resident = set()
        def lookup(u, address, *_):
            sp = u.reg_read(m.x.UC_X86_REG_ESP)
            self.assertEqual(u.reg_read(m.x.UC_X86_REG_ECX), 0xe85868)
            name = m.read_string(m.get(sp+4))
            if address == 0x42ff0:
                result = int(name != "7100")
            else:
                requests.append(name)
                result = int(name)+10000 if name in resident else 0
            u.reg_write(m.x.UC_X86_REG_EAX, result)
        for va in (0x42ff0, 0x449e0):
            m.uc.mem_write(va, bytes.fromhex("c20400"))
            m.uc.hook_add(unicorn.UC_HOOK_CODE, lookup, begin=va, end=va)
        def poll(tick, photo):
            batches.clear()
            m.put(guy+6,photo)
            m.put(0xb09574,tick)
            m.run(base+look.LABELS['head'],edi=anchor,ebp=frame)
            if not batches:
                return None
            self.assertEqual(len(batches),1)
            mat, vs = batches[0]
            self.assertEqual(mat,photo+10000)
            self.assertEqual([v[-1] for v in vs], [[0,0],[1,0],[1,1],[0,1]])
            self.assertEqual(vs[2][1]-vs[0][1],42 if m.get(frame+44) else 33)
            return vs[0][3]>>24
        self.assertIsNone(poll(1, 167))
        self.assertIsNone(poll(1, 167))
        self.assertEqual(requests, ["0167"])
        resident.update(["0167","1360","2795"])
        for tick in range(2,12):
            for photo in (167,1360,1360,2795):
                self.assertEqual(poll(tick,photo),min(255,32*(tick-1)))
        self.assertEqual(len(requests),31)
        resident.update(["0781", "2556", "3952"])
        for photo in (781,2556,3952):
            self.assertIsNone(poll(11,photo))
        self.assertEqual(len(requests),31)
        self.assertEqual(poll(11,167),255)
        for tick in range(12,150):
            self.assertIsNone(poll(tick, 30000+tick))
            self.assertIsNone(poll(tick, 7100))
            self.assertIsNone(poll(tick, 65535))
        self.assertEqual(poll(150,1360),32)
        m.put(menu+64,1)
        self.assertIsNone(poll(151,1360))
        m.put(m.get(frame)+16,0xb71840+20)
        m.put(frame+44,0)
        m.put(play+4,0x904045)
        m.uc.mem_write(cat+5,bytes([12,12,13,13,14,14,18,16,17,18,18]))
        self.assertIsNone(poll(152,167))
        for slot in (6,7):
            m.put(play+8+8*slot,0xb11022)
            m.put(play+12+8*slot,node)
            m.uc.mem_write(node,bytes.fromhex('1b00000000004080 0b06000002000038'))
            self.assertEqual(poll(153+slot,167),32 if slot==6 else None)

        # The full-bust build records rejected cutouts, preserving their
        # other uses and skipping them here before they consume a cache slot.
        prepared = look.code_for(base, look._head_va(p), [167, 30000])
        m.uc.mem_write(base, prepared)
        m.uc.ctl_remove_cache(base, base+len(prepared))
        m.put(play+8+8*7, 0)  # restore the single-blitzer call
        before = len(requests)
        self.assertIsNone(poll(170, 167))
        self.assertEqual(len(requests), before)
        m.put(guy+6,1360)
        m.run(base+look.LABELS['head'],edi=anchor,ebp=frame)
        self.assertEqual(len(batches), 1)
        vs = batches[0][1]
        self.assertAlmostEqual(vs[2][1]-vs[0][1],39.6,places=4)
        self.assertAlmostEqual(vs[2][0]-vs[0][0],39.6,places=4)

    def test_scorebars(self):
        from mod_editor.core import nfl2k5_scorebug_runtime as bar
        p, _ = look.space.apply(self.raw, (*bar.REQUESTS, *look.REQUESTS), scaleout=True)
        p, _ = bar.apply(p)
        patched, d = look.apply(p, self.data, enabled=True)
        self.assertTrue(look.verify(patched, d))
        self.assertEqual(bar.status(patched), "applied")
        site, _ = look.layout.HOOK
        image = look.XbeImage(p)
        target = site+5+struct.unpack("<i", image.read(site+1, 4))[0]
        for addr in (site, target+24, 0x4e9664):
            bad = bytearray(p)
            bad[image.offset(addr, 1)] ^= 1
            with self.assertRaisesRegex(ValueError, "foreign"):
                look.apply(bytes(bad), self.data, enabled=True)

    def test_diagram_draws(self):
        m = self.m
        batches, words = capture(m)
        m.uc.mem_write(0x2ac80, b"\xc3")
        m.put(0xbe4e20, 0x521078)
        frame = menu_frame(m, 0xb70b2c)
        cat, form, play = [m.alloc(256) for _ in range(3)]
        m.put(frame+24, cat)
        m.put(frame+32, play)
        m.put(frame+44, 1)
        m.uc.mem_write(cat+5, bytes([0,5,5,6,7,7,8,9,9,9,10]))
        for i, x in enumerate([0,302,-302,0,155,-155,457,1463,-823,-1554,-229]):
            m.uc.mem_write(form+27+14*i, b"\xb0")
            m.uc.mem_write(form+28+14*i, struct.pack("<h4xh", x, -482 if i in (0,10) else 0))
        def chain(i, raw, desc):
            b = bytes.fromhex(raw)
            m.put(play+8+8*i, desc)
            addr = m.alloc(len(b))
            m.uc.mem_write(addr, b)
            m.put(play+12+8*i, addr)
        def draw(off, flags):
            batches.clear()
            m.put(play+4, flags)
            m.put(0xbdfc14, off)
            m.run(self.base+look.LABELS['diagram'], (form,play,play,off,0,0,0,1),
                  ebp=frame, edx=cat, ebx=9, esi=17, edi=31, limit=900000)
            for k,v in (('EBP',frame),('EBX',9),('ESI',17),('EDI',31)):
                self.assertEqual(m.uc.reg_read(getattr(m.x, 'UC_X86_REG_'+k)), v)
            return [v for _,vs in batches for v in vs]
        chain(0, '0100000001044080 0300000000000000 0404000000003180 0602000010350200', 0xb12d14)
        chain(1, '0100000001034080 110600003c00437d', 0xb140d2)
        chain(6, '0100000001034080 120400000000f052 120200000800f043', 0x1b11013)
        vs = draw(1, 0x400220e)
        yellow = [v for v in vs if v[3]==0xffffea00]
        self.assertEqual(len(yellow), 4)
        self.assertTrue({0x00ffd600,0xffffffe2,0xffffc400,0xfffff678} <= {v[3] for v in vs})
        self.assertEqual(vs[-8],vs[-1])  # both halves share the tip
        self.assertEqual([v[3] for v in vs[-8:]], [0xffffffff,0xffe2e9ef,0xffb2c2ce,0xffe2e9ef,
                                                 0xffe2e9ef,0xffb2c2ce,0xffe2e9ef,0xffffffff])
        grey = [v for v in vs if v[3]==0xff969fa8]
        self.assertLessEqual(max(v[1] for v in grey)-min(v[1] for v in grey), 10)
        chain(0, '0110000001044080 0310000000000000 131600000a000000', 0xb12913)
        chain(10,'0110000001034080 1614000001000050 150200005f844081',0xb10113)
        for flip in (0,2):
            m.put(0xbdfc10,flip)
            vs = draw(1,0x2000820e)
            y = [v for v in vs if v[3]==0xffffffe2]+[vs[-1]]
            self.assertGreater(y[0][1], 15)
            self.assertLess(y[-1][1], -25)
            # Hole 5 is right of the snap, as the line's 0x7d blocks; FLIP turns it.
            self.assertEqual(y[-1][0]>0, not flip)
        m.put(0xbdfc10,0)
        # Sweep passes behind a QB under the snap. Units here are half pixels.
        chain(10,'0110000001034080 1614000001000010 150200000f023d9b',0xb10113)
        vs = draw(1,0x2000820e)
        y = [v for v in vs if v[3]==0xffffffe2]+[vs[-1]]
        self.assertTrue(any(abs(v[0])<30 and 21<v[1]<27 for v in y))
        self.assertLess(y[-1][0], -60)  # hole 1, outside on the left
        self.assertLess(y[-1][1], -25)
        # A downfield vector retains the authored endpoint, relative to the runner.
        chain(10,'0110000001034080 1614000001000050 150200000f025980',0xb10113)
        vs = draw(1,0x2000820e)
        y = [v for v in vs if v[3]==0xffffffe2]+[vs[-1]]
        self.assertAlmostEqual(y[-1][0]*2,229*.19,places=2)
        self.assertAlmostEqual(y[-1][1]*2,13.8+482*.104-25*3.9,places=2)
        m.put(m.get(frame)+16,0xb71840+20)
        m.put(frame+44,0)
        m.uc.mem_write(cat+5,bytes([12,12,13,13,14,14,18,16,17,18,18]))
        team = m.alloc(512)
        m.put(0xb71840+28, team)
        m.put(team+268, m.string("29"))
        for tag, tail in (("ZONE","0d06000078045880"), ("MAN","0e06000090040000"),
                          ("BLITZ","0b06000002000038")):
            for i in range(4,11):
                chain(i,'1b00000000004080 '+tail,0xb102a2)
            chain(9,'1b00000000004080 0d0600009a0976ad',0xb102a2)
            chain(10,'1b00000000004080 0d060000a905589e',0xb102a2)
            vs = draw(0,0x904445)
            self.assertGreater(min(v[1] for v in vs), -84)
            colors = {v[3] for v in vs}
            self.assertTrue({0x60b278ff,0x6048d68c,0xffb2c2ce} <= colors)
            self.assertFalse(colors & {0xffdc6060, 0xffa72525, 0xff711919})
            self.assertEqual(0xffff4038 in colors, tag == "BLITZ")
            self.assertIn(0xffdbbbff, colors)
            self.assertIn(0xff98ffbb, colors)
            self.assertIn({'ZONE':0x604096ff,'MAN':0xffffffff,'BLITZ':0x00ff2721}[tag],colors)
            m.run(self.base+look.LABELS['footer'],(2,0,0),ebp=frame,edi=xyz(m,41,179),edx=m.string("Test"))
            self.assertEqual(words[-2][0],tag)

    def test_route_palette_and_short_clearance(self):
        import math
        from player_star.shape import CLUBS, COLOURS
        import json
        tones = json.loads(COLOURS.read_text())
        m = self.m
        batches, _ = capture(m)
        m.uc.mem_write(0x2ac80, b"\xc3")
        m.put(0xbe4e20, 0x521078)
        menu = 0xb70b2c
        frame = menu_frame(m, menu)
        cat, form, play, node, team = [m.alloc(512) for _ in range(5)]
        m.put(menu+28, team)
        m.put(0xbdfc14, 1)
        m.put(frame+44, 1)
        m.put(play+4, 0x400220e)
        m.uc.mem_write(cat+5, bytes([0,5,5,6,7,7,8,9,9,9,10]))
        for i,x in enumerate([0,302,-302,0,155,-155,457,1463,-823,-1554,-229]):
            m.uc.mem_write(form+28+14*i, struct.pack("<h4xh", x, -482 if i in (0,10) else 0))
        m.put(play+8+7*8, 0x1b11012)
        m.put(play+12+7*8, node)
        m.uc.mem_write(node, bytes.fromhex('0100000001034080 120400000000f044'))
        tip_sizes = []
        for code, name in enumerate(CLUBS):
            m.put(team+268, m.string(f"{37 if code == 31 else code:02}"))
            for distance in (4, 24):
                m.uc.mem_write(node+15, bytes([64+distance]))
                batches.clear()
                m.run(self.base+look.LABELS['diagram'], (form,play,play,1,0,0,0,1),
                      ebp=frame, edx=cat, limit=400000)
                self.assertEqual(len(batches), 1)
                vs = batches[0][1]
                rear = vs[-24:-16]
                self.assertEqual(rear[0], rear[-1])
                self.assertEqual(len({v[3] for v in rear}), 3)
                if name != 'PHI':  # menu uses the supplied brighter Eagles shades
                    self.assertEqual(rear[0][3], 0xff000000 | int(tones[name]['light'][1:], 16))
                else:
                    self.assertEqual(rear[0][3], 0xff20b5c8)
                # The origin is the midpoint of the two sides at the start.
                origin = vs[0][:2]
                self.assertGreater(min(math.dist(v[:2], origin) for v in vs[-32:]), 14)
                tip_sizes.append(max(v[0] for v in rear)-min(v[0] for v in rear))
            self.assertLess(tip_sizes[-2], tip_sizes[-1])

    def test_screen_release_shows_and_a_faking_back_stays_a_block(self):
        m = self.m
        batches, _ = capture(m)
        m.uc.mem_write(0x2ac80, b"\xc3")
        m.put(0xbe4e20, 0x521078)
        frame = menu_frame(m, 0xb70b2c)
        cat, form, play, node, stay = [m.alloc(256) for _ in range(5)]
        m.uc.mem_write(stay, bytes.fromhex('0100000001034080 110600003c00437d'))
        m.put(frame+24, cat)
        m.put(frame+32, play)
        m.put(frame+44, 1)
        m.put(0xbdfc14, 1)
        m.put(play+4, 0x400220e)
        m.uc.mem_write(cat+5, bytes([0,5,5,6,7,7,8,9,9,9,10]))
        # node: op 18, kind in byte 4, distance + 64 in byte 7. The books hold 33 feet to either side for kind 9.
        def draw(slot, kind, distance, flip):
            for i in range(11):
                m.put(play+8+8*i, 0xb140d2)
                m.put(play+12+8*i, stay)
            m.put(play+8+8*slot, 0x1b11012)
            m.put(play+12+8*slot, node)
            m.uc.mem_write(node, bytes.fromhex('0100000001034080') + bytes([18,4,0,0,kind,0,0xf0,64+distance]))
            m.put(0xbdfc10, flip)
            batches.clear()
            m.run(self.base+look.LABELS['diagram'], (form,play,play,1,flip,0,0,1), ebp=frame, edx=cat, limit=900000)
            return [v for _,vs in batches for v in vs]
        for i, x in enumerate([0,302,-302,0,155,-155,457,1463,-823,-1554,229]):
            m.uc.mem_write(form+27+14*i, b"\xb0")         # no partner to change places with
            m.uc.mem_write(form+28+14*i, struct.pack("<h4xh", x, -482 if i in (0,10) else 0))
        for slot in (10, 6):                             # a back, a tight end on the line
            for flip in range(4):
                with self.subTest(slot=slot, flip=flip):
                    # The arrow's last point is its tip, white.
                    tips = [draw(slot, 9, distance, flip)[-1] for distance in (33, -33)]
                    self.assertEqual([v[3] for v in tips], [0xffffffff]*2)
                    self.assertTrue(all(15 < v[1] < 45 for v in tips), tips)     # behind the line, never beyond it
                    # A stored positive is the picture's left; FLIP (bit 1) turns it.
                    apart = tips[1][0]-tips[0][0]
                    self.assertGreater(-apart if flip & 2 else apart, 15)
            self.assertNotIn(0xffffffff, {v[3] for v in draw(slot, 10, 33, 0)})
        # A back behind the passer is moved over to be seen, but his route starts from his place in the book.
        # The game's own side test (17FF40) on that place says which way an out (5) and an in (4) go.
        m.uc.mem_write(0xbdfbe0, b"\x01")
        for column in (0, 10, -10, 20, -20, 229):
            m.uc.mem_write(form+28+14*10, struct.pack("<h4xh", column, -482))
            for flip in range(4):
                with self.subTest(column=column, flip=flip):
                    out, into = [draw(10, kind, 30, flip)[-1][0] for kind in (5, 4)]
                    m.uc.mem_write(0xbdfc00, struct.pack("<f", struct.unpack("<f", m.uc.mem_read(0xbdfbf0, 4))[0]+column))
                    m.run(0x17ff40, (0,))
                    left = m.uc.reg_read(m.x.UC_X86_REG_EAX)     # 1: his own side is the stored positive one, the picture's left
                    self.assertGreater(into-out if left else out-into, 60)
        m.put(0xbdfc10, 0)

    def test_formation_clearance_and_linked_kick_return(self):
        import math
        m = self.m
        batches, strings = capture(m)
        menu = 0xb71840
        frame = menu_frame(m, menu)
        book, form, aux, play, cat, roster = [m.alloc(512) for _ in range(6)]
        m.put(menu+100,m.alloc(128))
        m.put(m.get(menu+100)+24,0xff115d67)
        m.put(frame+28,form)
        m.put(frame+20,book)
        for off,val in ((0x34,1),(0x38,1),(0x44,form),(0x48,aux),(0x60,play)):
            m.put(book+off, val)
        m.uc.mem_write(0x1451e5, bytes.fromhex('83c404'))
        m.uc.mem_write(0x1451ed, b'\xc3')
        m.uc.mem_write(0xbd7280, struct.pack('<8f', 12, 61, .5, 1, 627, 181, 1, 1))
        m.uc.mem_write(0xbd7120, struct.pack(
            '<16f', -.23,0,0,0, 0,0,0,0, 0,-.07,0,0, 320,148,1,1))
        m.run(0x1807f0, (m.alloc(16),1,1), edx=0, ecx=0)
        m.put(0xbe4e20,0x521078)
        m.put(form, m.string("Kick Return"))
        m.put(form+4,0x12400900)
        m.put(play+4,0x88005c9)
        m.uc.mem_write(cat+5,bytes([4,68,101,133,70,103,135,43,42,104,72]))
        for i,x in enumerate([-400,400,-2000,-1330,-670,0,670,-1000,1000,1330,2000]):
            m.uc.mem_write(form+28+14*i, struct.pack("<h4xh",x,5852 if i<2 else 2743))
            player = m.alloc(128)
            m.put(roster+i*4,player)
            m.put(player+32,(i+14)*8)
            m.put(player+83,1)
            node = m.alloc(32)
            m.put(play+8+8*i,2)
            m.put(play+12+8*i,node)
            m.uc.mem_write(node, bytes.fromhex('0100000001034080') + bytes.fromhex(
                '150200000f402280' if i<2 else '1106000020804080'))
        for kick in (True,False):
            if not kick:
                m.put(form+4,0x100)
                # Stack the quarterback, back and several neighbours.
                for i in range(11):
                    m.uc.mem_write(form+28+14*i,struct.pack('<h4xh', (i%4)*96, (i//4)*140))
            batches.clear()
            strings.clear()
            m.run(0x1451e5, (0,roster,1,0xbd7030,m.alloc(16),0x41200000,m.STOP),
                  ebp=frame,ecx=cat,edx=form,limit=1200000)
            self.assertEqual([s[0] for s in strings], [str(i+14) for i in range(11)])
            if kick:
                # No selected play on this page, so no gold lane or blocking commands.
                self.assertFalse(any(v[3]==0xffffea00 for _,vs in batches for v in vs))
                bodies = [v for _,v in batches if len(v)>=40]
                self.assertEqual([len(v) for v in bodies], [76,108]+[40]*9)
                self.assertEqual(bodies[0][0][3],0xff115d67)
                centers = [(sum(p[0] for p in v)/len(v),sum(p[1] for p in v)/len(v))
                           for v in bodies[2:]]
                self.assertEqual(len({round(y,2) for x,y in centers}),1)
                self.assertEqual(sorted(range(2,11),key=lambda i:centers[i-2][0]),
                                 [2,3,7,4,5,6,8,9,10])
                xs = sorted(x for x,y in centers)
                for x,y in zip(xs,xs[1:]):
                    self.assertAlmostEqual(y-x,59,places=3)
                self.assertLess(bodies[0][0][0],bodies[1][0][0])
                self.assertGreater(bodies[0][0][1],centers[0][1]+35)
                continue
            bodies = [v for _,v in batches if len(v)==76]
            self.assertEqual(len(bodies),11)
            circles = []
            for body in bodies:
                x,y = body[0][:2]
                r = (x-body[18][0])*.5
                circles.append(((x-r,y),r/.70))
            for i,(a,r) in enumerate(circles):
                for b,s in circles[:i]:
                    self.assertGreater(math.dist(a,b),r+s)

    def test_scrimmage_trick_play(self):
        # Outside punt and field goal sets the fake flag still requests the
        # original trick-play renderer with its original book in ECX.
        m = self.m
        frame = menu_frame(m,0xb70b2c)
        cat, form, play, book = [m.alloc(256) for _ in range(4)]
        m.put(form+4,0x100)
        m.put(play+4,0x1000)
        m.uc.mem_write(0x182700,bytes.fromhex('89c8 c22000'))
        m.run(self.base+look.LABELS['diagram'],(form,play,play,1,0,0,0,1),
              ebp=frame,edx=cat,ecx=book)
        self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_EAX),book)

    def test_kick_phase_prompt(self):
        m = self.m
        batches, strings = capture(m)
        at = m.alloc(128)
        m.uc.mem_write(at+48, struct.pack('<3f',620,159.5,680))
        for phase in (1,2,3,4):
            m.put(0xe602b4,phase)
            batches.clear()
            strings.clear()
            m.run(self.base+look.LABELS['flip'], (2,3,0xe675fc), esi=at)
            self.assertEqual([x[0] for x in strings], [] if phase<3 else ['|R2|','FLIP'])
            self.assertEqual(bool(batches),phase>=3)

    def return_book(self, lanes, punt=False):
        """Three non-sequential formation links. Reverse the labels on purpose."""
        m = self.m
        menu = 0xb71840
        frame = menu_frame(m, menu)
        batches, _ = capture(m)
        cat, form, roster = [m.alloc(256) for _ in range(3)]
        m.put(menu+100, m.alloc(128))
        club = 0xff115d67
        m.put(m.get(menu+100)+24, club)
        m.put(form, m.string('Punt Return' if punt else 'Kick Return'))
        m.put(form+4, 0x12400b00 if punt else 0x12400900)
        m.put(0xe602b4,4 if punt else 2)
        book, aux, base = m.alloc(128), m.alloc(80), m.alloc(96*3)
        m.put(frame+20,book)
        for off,val in ((0x34,1),(0x38,3),(0x44,form),(0x48,aux),(0x60,base)):
            m.put(book+off,val)
        m.uc.mem_write(aux,struct.pack('<4H',2,0,1,511))
        calls = [base+192,base,base+96]
        for play, byte, name in zip(calls, lanes, ('Right','Middle','Left')):
            m.put(play,m.string(('PR ' if punt else 'Return ')+name))
            m.put(play+4,0x88008cb if punt else 0x88005c9)
            for slot in range(1,6) if punt else [0]:
                nodes = m.alloc(32)
                m.put(play+8+slot*8,0xb11083 if punt else 0xb14184)
                m.put(play+12+slot*8,nodes)
                raw = ('1b00000000004080 0c04000010010068 1002000001007c' if punt else
                       '0100000001034080 0904000031004080 150200000f402280 11030000208040')
                m.uc.mem_write(nodes,bytes.fromhex(raw)+bytes([byte]))
        m.put(frame+28, form)
        m.uc.mem_write(0xbd7280, struct.pack('<8f', 0, 0, .5, 1, 204, 120, 1, 1))
        m.float(0xbd7150, 102)
        m.float(0xbd7154, 100)
        for i in range(11):
            player = m.alloc(128)
            m.put(roster+4*i, player)
            m.put(player+83, int(i > 0))  # stars on everyone except the carrier

        def draw(index, flip):
            batches.clear()
            m.put(0xbdfc10,flip)
            m.put(frame+32,calls[index])
            m.run(self.base+look.LABELS['icon_pass'], (calls[index],roster,1,0xbd7030,0,0),
                  ebp=frame, ecx=cat, edx=form, limit=500000)
            self.assertEqual(len(batches),1)
            return batches[0][1]
        return draw, calls, roster, club

    def test_neutral_returns(self):
        draw, calls, _, club = self.return_book([0x80]*3)
        neutral = draw(0,0)
        self.assertNotIn(0xffffea00,{v[3] for v in neutral})
        self.assertIn(club,{v[3] for v in neutral})
        for i in range(3):
            for flip in range(4):
                self.assertEqual(draw(i,flip),neutral)
        # Both named wings determine availability, even if the middle differs.
        m = self.m
        m.uc.mem_write(m.get(calls[1]+12)+31,b'\x9e')
        self.assertEqual(draw(1,0),neutral)
        m.uc.mem_write(m.get(calls[0]+12)+31,b'\x62')
        self.assertNotEqual(draw(1,0),neutral)
        m.put(0xe5ff80,8)
        self.assertEqual(draw(0,0),neutral)

    def test_short_or_wrong_return_chain(self):
        draw, calls, _, _ = self.return_book([0x62,0x80,0x9e])
        m = self.m
        m.put(calls[0]+8,3)
        m.uc.mem_write(m.get(calls[2]+12)+24,b'\x10')
        for i in range(3):
            self.assertNotIn(0xffffea00,{v[3] for v in draw(i,0)})

    def test_punt_targets_and_native_flip(self):
        m = self.m
        targets = [0x71,0x80,0x8f]
        draw, calls, _, _ = self.return_book(targets,True)
        decoded = m.alloc(128)
        for i,byte in enumerate(targets):
            for flip in range(4):
                m.run(0x2b5ba0,(flip,),edx=(byte<<24)|0x7c0001,ecx=decoded)
                x = m.floats(decoded,5)[4]
                self.assertEqual(x,(i-1)*(-457 if flip&2 else 457))
                tips = [v[0] for v in draw(i,flip) if v[3]==0xffffea00]
                self.assertAlmostEqual(sum(tips)/len(tips),102+46*x/457,places=3)
        # A single inconsistent target invalidates the directional claim.
        m.uc.mem_write(m.get(calls[0]+12+5*8)+23,b'\x8f')
        self.assertEqual(draw(0,0),draw(1,0))

    def test_return_art(self):
        m = self.m
        draw, _, roster, club = self.return_book([0x62,0x80,0x9e])
        for flip in range(4):
            for lane in (-1,0,1):
                pts = draw(lane+1,flip)
                self.assertFalse(any(v[3] == 0xfffafbfd for v in pts))
                tips = [v[0] for v in pts if v[3] == 0xffffea00]
                self.assertEqual(len(tips), 4)
                self.assertAlmostEqual(sum(tips)/4, 102+46*lane, places=3)
                self.assertEqual(sum(v[3] == club for v in pts), 36)
                self.assertEqual(sum(v[3] == 0xffb2c2ce for v in pts), 9*8+2)
                # The partner dot can precede the row.
                start = next(i for i,v in enumerate(pts) if v[3]==0xffb2c2ce)
                xs = []
                for i in range(9):
                    line = pts[start+i*12:start+i*12+8]
                    man = pts[start+i*12+8:start+i*12+12]
                    self.assertEqual({v[3] for v in man}, {0xff969fa8})
                    x = sum(v[0] for v in man)/4
                    xs.append(x)
                    self.assertTrue(all(abs(v[1]-55.5) < 3 for v in man))
                    self.assertGreater((line[1][0]-x)*(x-102-46*lane), 0)
                self.assertGreaterEqual(min(b-a for a,b in zip(sorted(xs),sorted(xs)[1:])), 15)
                self.assertEqual(sum(x < 102+46*lane for x in xs), {-1:2,0:5,1:7}[lane])
                # Compare unique positions by colour, including glow, caps and ball.
                # Fan tessellation repeats a different vertex after reflection.
                if lane:
                    shape = {(round((x-102)*lane,3),round(y,3),c) for x,y,_,c,_ in pts}
                    if lane < 0:
                        left = shape
                    else:
                        self.assertEqual(left, shape)
        m.put(m.get(roster)+83, 1)
        self.assertEqual(sum(v[3]==0xfffafbfd for v in draw(0,3)),40)

    def test_special_formation_titles_and_name_widths(self):
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not (directory/'PHI.play').is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        m = self.m
        batches, strings = capture(m)
        nodes = {}
        for index, _, span in look._spans(self.d):
            if index in (83,84):
                desc = relocate(m,look._open(span,index).decoded)
                nodes[index] = m.get(desc+40)+3*96
        calls = list(special_records(directory/'PHI.play'))
        self.assertEqual(len(calls),25)
        for title, _, name, raw, _, _, _ in calls:
            off = int(raw[5]&63 in (8,10,12))
            menu = 0xb70b2c if off else 0xb71840
            frame = menu_frame(m,menu)
            m.put(frame+44,off)
            form = m.alloc(256)
            m.uc.mem_write(form,raw)
            m.put(form,m.string(title))
            m.put(menu+80,form)
            for offset in (76,104,108):
                m.put(menu+offset,m.alloc(128))
            m.put(m.get(menu+76),m.string('Choose Play'))
            node = nodes[84-off]
            key = m.string('text_page_'+('o' if off else 'd')+'_form')
            m.run(0x219a0,ecx=node,edx=key)
            m.run(self.base+look.LABELS['pages'],(menu,1),eax=node,
                  edx=m.uc.reg_read(m.x.UC_X86_REG_EAX))
            self.assertEqual(strings[-1][0],title.upper())
            batches.clear()
            m.run(self.base+look.LABELS['footer'],(2,0,0),edi=xyz(m,40.5,375),
                  ebp=frame,edx=m.string(name))
            self.assertEqual(strings[-1][0],name.upper())
            xs = [v[0] for _,vs in batches for v in vs]
            self.assertTrue(40 <= min(xs) and max(xs) < 216,name)

    def test_entry_outside_the_book_keeps_the_plain_title(self):
        """The opening kick return page passes an entry the book does not own (E0990 gives -1, E0830 then 0). E1A80 read through the empty
        result there and the game stopped, seen in a running game on 12/23."""
        m = self.m
        _, strings = capture(m)
        _, _, span = next(r for r in look._spans(self.d) if r[0] == 84)
        node = m.get(relocate(m, look._open(span, 84).decoded)+40)+3*96
        menu = 0xb71840
        menu_frame(m, menu)
        m.put(menu+80, 0)
        m.put(menu+76, 0)
        m.put(menu+32, m.alloc(256))
        for offset in (104, 108):
            m.put(menu+offset, m.alloc(128))
        m.run(0x219a0, ecx=node, edx=m.string('text_page_d_form'))
        edx = m.uc.reg_read(m.x.UC_X86_REG_EAX)
        stub, pages = m.alloc(32), self.base+look.LABELS['pages']
        code = b'\x6a\x01\x68'+struct.pack('<I', menu)+b'\x68'+struct.pack('<I', 0xad9e1)+b'\xe9'
        m.uc.mem_write(stub, code+struct.pack('<i', pages-(stub+len(code)+4)))
        m.uc.mem_write(0xad9e1, b'\xc3')
        m.run(stub, eax=node, edx=edx, ebx=m.alloc(256))
        self.assertTrue(strings)

    def test_special_books(self):
        """Walk every link. Replay duplicate byte-identical inputs only once."""
        from nfl2k5_playbook_position_recode import BOOK_ENTRIES
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not directory.exists():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        self.assertEqual({p.stem for p in directory.glob('*.play')},
                         set(BOOK_ENTRIES) - {'reference','GEN','PRACTICE','WCO','Editor'})
        m = self.m
        batches, strings = capture(m)
        m.uc.mem_write(0x182700, b'\x0f\x0b')  # trap any fallback to retail art
        m.uc.mem_write(0x2ac80, b'\xc3')
        m.put(0xbe4e20, 0x521078)
        roster = m.alloc(48)
        for i in range(11):
            player = m.alloc(128)
            m.put(roster+4*i,player)
            m.put(player+32,8*(i+10))
        seen = set()
        for book in sorted(directory.glob('*.play')):
            calls = list(special_records(book))
            self.assertEqual(len(calls), 25, book)
            for formation, index, name, raw, roles, flags, chains in calls:
                key = (name,raw[4:],roles[4:],flags,tuple((d,tuple(c)) for d,c in chains))
                if key in seen:
                    continue
                seen.add(key)
                kind = raw[5]&63
                off = int(kind in (8,10,12))
                menu = 0xb70b2c if off else 0xb71840
                frame = menu_frame(m,menu)
                m.put(menu+100,m.alloc(128))
                m.put(m.get(menu+100)+24,0xff115d67)
                cat, form, play = [m.alloc(256) for _ in range(3)]
                m.uc.mem_write(cat,roles)
                m.uc.mem_write(form,raw)
                m.put(form,m.string(formation))
                m.put(play+4,flags)
                for i,(desc,nodes) in enumerate(chains):
                    addr = m.alloc(len(nodes)*8+8)
                    m.uc.mem_write(addr,b''.join(nodes))
                    m.put(play+8+8*i,desc)
                    m.put(play+12+8*i,addr)
                for i,val in enumerate((cat,form,play,roster,0,off)):
                    m.put(frame+24+4*i,val)
                height = 97 if off else 120
                m.uc.mem_write(0xbd7280,struct.pack('<8f',0,0,.5,1,204,height,1,1))
                m.float(0xbd7150,102)
                m.float(0xbd7154,44.88 if off else 100)      # the pane's own line of scrimmage
                variants = [name]
                if name == 'Field Goal':
                    variants.append('Extra Point')
                if name == 'Kickoff Middle':
                    variants.append('Squib Kick')
                for variant in variants:
                    m.put(play,m.string(variant))
                    for flip in (0,3):
                        m.run(0x1807f0,(m.alloc(16),1,1),edx=flip,ecx=off)
                        m.put(0xbdfc10,flip)
                        batches.clear()
                        strings.clear()
                        m.run(self.base+look.LABELS['diagram'],(form,play,play,off,flip,0,0,1),
                              ebp=frame,edx=cat,limit=1000000)
                        fake = name.startswith('Fake') or name in ('FG Sweep','FG Pass')
                        self.assertEqual(bool(batches),fake,variant)
                        m.run(self.base+look.LABELS['icon_pass'],(play,roster,1-off,0xbd7030,m.alloc(16),0x41200000),
                              ebp=frame,ecx=cat,edx=form,limit=1000000)
                        pts = [v for _,vs in batches for v in vs]
                        self.assertTrue(pts)
                        for x,y,*_ in pts:
                            self.assertTrue(0 < x < 204 and 0 < y < height,(book,variant,flip,x,y))
                        colors = {v[3] for v in pts}
                        block = kind == 13 or variant == 'Punt Block'
                        if formation=='Kick Return':
                            # These isolated records have no linked sibling data.
                            self.assertNotIn(0xffffea00,colors)
                            continue
                        self.assertIn(0xffff4038 if block else 0xffffea00,colors,(variant,flip))
                        if variant == 'Squib Kick':
                            self.assertGreater(min(v[1] for v in pts),20)
                        if variant.split()[-1] in ('Left','Middle','Right'):
                            tip = min((v for v in pts if v[3] == 0xffffffff),key=lambda v:v[1])
                            direction = {'Left':-1,'Middle':0,'Right':1}[variant.split()[-1]]
                            if kind==11 and flip&2:
                                direction *= -1
                            self.assertAlmostEqual(tip[0],102+46*direction,places=3)

    def test_viewports_and_spot(self):
        # Execute 1450A3's call with the ball in 144BA0's actual stack slot.
        # Use both possession directions and separate play/formation windows.
        m = self.m
        m.uc.mem_write(0x1450a8, b'\xc3')
        m.put(0xa6a9d0, 720)
        m.put(0xa6a9d4, 480)
        cam = 0xbd7030
        rect = m.alloc(32)
        for side, menu in enumerate((0xb70b2c, 0xb71840)):
            frame = menu_frame(m, menu)
            m.put(frame+44, 1-side)
            for play in (0, 1):
                m.put(frame+32, play)
                width = 204 if play else 615
                height = (102 if side else 97) if play else 120
                m.uc.mem_write(rect, struct.pack('<8f', 0, 0, .5, 1, width, height, 1, 1))
                for direction in (-1, 1):
                    ball = -2300.0
                    m.float(m.STACK+0xf000+40, ball)
                    m.uc.mem_write(cam+64, struct.pack('<16f', -direction, 0, 0, 0, 0, 0,
                                   1, 0, 0, direction, 0, 0, 0, 0, -1850, 1))
                    m.float(cam+0x238, -1750)
                    m.float(cam+0x248, -11850)
                    m.run(0x1450a3, ebp=frame, ecx=cam, edx=rect)
                    mat = m.floats(cam+0xf0, 16)
                    y = mat[13]+ball*mat[9]
                    self.assertAlmostEqual(mat[12], width/2, places=3)
                    self.assertTrue(height*.4 < y < height*.85)
                    self.assertTrue(0 < y+direction*457.2*mat[9] < y)
                    if play and not side:
                        self.assertTrue(height-y > 44)

    def test_bound_player_label(self):
        m = self.m
        menu = 0xb70b2c
        frame = menu_frame(m, menu)
        head, play, obj = m.alloc(128), m.alloc(128), m.alloc(128)
        m.put(menu+100, head)
        m.put(head+24, 0xff004c54)
        m.put(frame+32, play)
        batches, strings = capture(m)
        for flags, text in ((0, "Barkley #26"), (8192, "Cooper #80")):
            m.put(play+4, flags)
            m.uc.mem_write(obj+16, struct.pack("<3f", 17.5, 251, 686))
            batches.clear()
            m.run(self.base+look.LABELS["receiver"], ebp=frame, ecx=obj, edx=m.string(text))
            self.assertEqual(strings[-1], (text.upper(), m.get(0xa90ecc+28), 0xffc0d3d5))
            # Check visible geometry as well as the formatted string. A colour
            # written over the offset and width can push every glyph offscreen.
            ink = [v for _, vs in batches for v in vs if v[3] == 0xffc0d3d5]
            self.assertEqual(len(ink), 4*len(text.replace(" ", "")))
            self.assertAlmostEqual(min(v[0] for v in ink), 40.5, delta=1)
            self.assertTrue(85 < max(v[0] for v in ink) < 162)
            self.assertTrue(all(369 < v[1] < 388 for v in ink))

    def test_native_player_format(self):
        m = self.m
        args, buf = m.alloc(16), m.alloc(256)
        m.put(args, m.string("Irving"))
        m.put(args+4, 7)
        m.run(self.base+look.LABELS["player_format"], ebp=menu_frame(m, 0xb70b2c))
        m.run(0x4a400, (args,), ecx=buf, edx=m.uc.reg_read(m.x.UC_X86_REG_EDX))
        self.assertEqual(m.read_string(buf), "Irving #7")
        m.run(self.base+look.LABELS["player_format"], ebp=menu_frame(m, 0x123456))
        self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_EDX), 0xe7cb8c)

    def test_marker_pipeline(self):
        # Execute 181010 with its real return site. Fixtures stand in for
        # the formation record and the eleven pointers returned by 18A5D0.
        m = self.m
        batches, strings = capture(m)
        camera = 0xbd7030
        m.uc.mem_write(camera+0x250, struct.pack('<8f', 12, 244, .5, 1, 627, 364, 1, 1))
        m.uc.mem_write(camera+0xf0, struct.pack(
            '<16f', -.23, 0, 0, 0, 0, 0, 0, 0, 0, -.07, 0, 0, 320, 300, 1, 1))
        m.uc.mem_write(0x1451e5, bytes.fromhex('83c404'))
        m.uc.mem_write(0x1451ed, b'\xc3')
        m.run(0x1807f0, (m.alloc(16), 1, 1), edx=0, ecx=1)
        cat, form, play, roster = [m.alloc(256) for _ in range(4)]
        m.put(form, m.string('Test doubles'))
        m.uc.mem_write(cat+5, bytes([0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10]))
        m.uc.mem_write(form+8, bytes([10, 7, 6, 9, 8]))
        m.put(play+4, 0x2000)
        numbers = [6, 78, 67, 62, 68, 69, 88, 14, 17, 100, 7]
        for i, num in enumerate(numbers):
            record = m.alloc(128)
            m.put(roster+4*i, record)
            m.put(record+32, num*8)
            m.put(record+83, int(num in (78, 14)))
        for side, menu in enumerate((0xb70b2c, 0xb71840)):
            frame = menu_frame(m, menu)
            m.put(menu+100, m.alloc(128))
            club = 0xffc4182e if not side else 0xff63192c
            m.put(m.get(menu+100)+24, club)
            for passing in (False, True):
                batches.clear()
                strings.clear()
                m.run(0x1451e5, (play if passing else 0, roster, side, camera,
                      m.alloc(16), 0x41200000, m.STOP), ebp=frame, ecx=cat, edx=form,
                      esi=88, edi=99, ebx=22, limit=900000)
                for reg, val in [(m.x.UC_X86_REG_EBP, frame), (m.x.UC_X86_REG_EDI, 99),
                                 (m.x.UC_X86_REG_ESI, 88), (m.x.UC_X86_REG_EBX, 22)]:
                    self.assertEqual(m.uc.reg_read(reg), val)
                labels = [s[0] for s in strings]
                mesh = [pts for _, pts in batches if pts and pts[0][-1] is None]
                stars = [pts for pts in mesh if len(pts) == 76]
                self.assertEqual(len(stars), 2)
                # The first glyph follows every body, even on a two-star page.
                drawn = [pts[0][-1] is not None for _, pts in batches if pts]
                self.assertEqual(drawn, sorted(drawn))
                for star in stars:
                    self.assertEqual({v[3] for v in star[:36]}, {0xff0c1112})
                    self.assertEqual([v[3] for v in star[36:]], [0xfffafbfd]*40)
                if passing:
                    self.assertEqual(labels, ['78', '|SQUARE|', '|CIRCLE|', '|L1|',
                                              '|TRIANGLE|', '|CROSS|'])
                else:
                    self.assertEqual(labels, ['00' if n == 100 else str(n) for n in numbers])
                    neutral = 0xff242529
                    discs = [pts for pts in mesh if len(pts) == 108]
                    self.assertEqual([d[-1][3] for d in discs], [neutral]*5+[club]*4)
                    for disc in discs:
                        x, y = zip(*[v[:2] for v in disc])
                        self.assertAlmostEqual(max(x)-min(x), max(y)-min(y), places=3)

    def test_two_formation_records(self):
        m = self.m
        owner, menu = m.alloc(512), 0xb70b2c
        decoded = {i: look._open(s, i).decoded for i, _, s in look._spans(self.d)}
        desc = relocate(m, decoded[83])
        coach = relocate(m, decoded[86])
        m.put(menu+100, m.get(desc+32)+384)
        m.put(menu+76, m.alloc(32))
        records = [m.alloc(192) for _ in range(2)]
        choice_list(m, owner, menu, records, 0xacc72)
        roots, calls = menu_columns(m, desc, coach, menu, owner, 'formation')
        self.assertEqual([c['form'] for c in calls], records)
        self.assertEqual([c['button'] for c in calls], [1, 2])
        self.assertEqual(set(roots), {'o_1', 'o_2'})
        for c, centre in zip(calls, (165.75, 474.25)):
            self.assertAlmostEqual((c['ul'][0]+c['lr'][0])/2, centre, delta=1/6)

        menu = 0xb71840
        desc = relocate(m, decoded[84])
        m.put(menu+100, m.get(desc+32)+256)
        m.put(menu+12, 1)
        choice_list(m, owner, menu, records, 0xad0fd)
        roots, calls = menu_columns(m, desc, coach, menu, owner, 'defense_form')
        self.assertEqual([c['record'] for c in calls], records)
        self.assertEqual([c['button'] for c in calls], [1, 2])
        self.assertEqual(set(roots), {'d_1', 'd_2'})
        for c, centre in zip(calls, (165.75, 474.25)):
            self.assertAlmostEqual((c['ul'][0]+c['lr'][0])/2, centre, delta=1/6)

    def test_header_alignment(self):
        m = self.m
        batches, _ = capture(m)
        for index, _, span in look._spans(self.d):
            if index == 86:
                continue
            resource = look._open(span, index)
            desc = relocate(m, resource.decoded)
            for wide in (0, 1):
                # Read the actual logo quad, including quantization and
                # the animated root. Its heading may live on another node.
                shape = resource.scene['shapes'][3 if wide else 0]
                part = next(q for q in resource.scene['submeshes']
                            if q['shape_name']==shape['name'] and q['material_name']=='button_icon')
                data = resource.decoded
                first, = struct.unpack_from('<H', data, part['command_offset']+12)
                bias, _, _, scale = struct.unpack_from('<4f', data, shape['record_offset']+4)
                at = shape['vertex_streams'][0]['offset']
                ys = [bias+scale*struct.unpack_from('<h', data, at+6*i+2)[0]/32767
                      for i in range(first, first+4)]
                nodes = m.get(desc+40)
                root = m.get(nodes+96*(3 if wide else 0)+20)
                matrix = m.floats(root, 16)
                logo = matrix[13]+matrix[5]*sum(ys)/4
                node = nodes+96*(3 if wide else 2)
                suffix = ('o' if index==83 else 'd')+('_form' if wide else '')
                m.run(0x219a0, ecx=node, edx=m.string('text_page_'+suffix))
                key = m.uc.reg_read(m.x.UC_X86_REG_EAX)
                m.run(0x23710, ecx=m.get(node+8), edx=key)
                anchor = m.get(node+20)+64*m.uc.reg_read(m.x.UC_X86_REG_EAX)+48
                batches.clear()
                m.run(self.base+look.LABELS['label'], eax=self.base+look.LABELS['heading'],
                      ecx=anchor, edx=m.string('TRIPS'))
                ys = [v[1] for _, vs in batches for v in vs]
                title = (min(ys)+max(ys))/2
                self.assertLess(6*abs(logo-title), 1)
                pages = m.alloc(4)
                m.put(pages, 29*256+16)
                batches.clear()
                m.run(self.base+look.LABELS['marks'], esi=anchor, edx=pages, eax=0x43000000)
                self.assertEqual(len(batches), 31)
                for _, vs in batches:
                    self.assertLess(6*abs(sum(v[1] for v in vs)/len(vs)-title), 1)

    def test_snap_axis(self):
        m = self.m
        dest, cat, form, native = m.alloc(192), m.alloc(32), m.alloc(192), m.alloc(32)
        m.uc.mem_write(cat+5, bytes((0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10)))
        m.put(0xbdfc14, 1)
        m.put(form+4, 0x100100)
        m.uc.mem_write(0x1451a0, bytes.fromhex('83c404') +
                       look._call(0x1451a3, self.base+look.LABELS['placement_limits']) +
                       bytes.fromhex('83c414c3'))
        # A tight QB and uneven wideouts. Include the Clock guard split.
        for split in ((302, 155, -155), (230, 117, -113)):
            t, g, h = split
            for i, x in enumerate((0, t, -t, 0, g, h, 520, 1550, -750, 920, -100)):
                m.uc.mem_write(form+28+14*i, struct.pack('<h4xh', x, {0: -50, 10: -480}.get(i, 0)))
                m.uc.mem_write(form+27+14*i, bytes((i << 4,)))
            for flip in range(4):
                m.put(0xbdfc10, flip)
                for width, play in ((615, 0), (203.67, 0), (203.67, 1)):
                    m.uc.mem_write(0xbd7280, struct.pack('<8f', 0, 0, 0, 1, width, 120, 1, 1))
                    mid = width/2
                    m.float(0xbd7150, mid)
                    m.float(0xbd7154, 55.5)
                    m.run(0x1451a0, (dest, cat, form, play, 0, m.STOP))
                    x = m.floats(dest, 22)[::2]
                    for axis in (x[3], (x[1]+x[2])/2, (x[4]+x[5])/2):
                        self.assertLess(6*abs(axis-mid), 2)
                    self.assertTrue(all(0 < a < width for a in x))
                    # Same side as the game's own menu: 17FE60 gives the stored
                    # column, the menu matrix (BD7120) scales it by -0.2421.
                    for i in range(11):
                        m.run(0x17fe60, (flip & 1,), edx=form, ecx=i, esi=0, eax=native)
                        column = m.floats(native, 1)[0]
                        if abs(column) >= 100:
                            self.assertGreater((x[i]-mid)*column*-.2421, 0, (split, flip, width, i))

    def centred(self, off, flip, ball, side, wide, play=0):
        """One pane through the game's whole 144BA0. Return the men's places, the drawn hash marks and the ball, all in pixels from the
        pane's middle, plus the room left at the narrower edge by everything drawn solid."""
        import unicorn
        m, base = self.m, self.base
        # The ball's record, the direction of play and the active viewport, as the game keeps them.
        m.uc.mem_write(self.spot+16, struct.pack('<4f', ball, 0, -1000, 1))
        m.put(0xe602ec, self.spot)
        m.put(0xe60280, self.spot+64)
        m.put(self.spot+72, self.spot+96)
        m.put(self.spot+108, self.spot+128)
        m.float(self.spot+132, side)
        for camera in (0xbd72e0, 0xa6afc0):
            m.uc.mem_write(camera+0x250, struct.pack('<8f', 0, 0, 0, 1, 640, 480, 1, 1))
        menu, parent, sp = 0xb70b2c if off else 0xb71840, m.STACK+0xf400, m.STACK+0xf000
        m.put(parent+16, menu+20)
        left, right = (12.5, 627.5) if wide else (218.17, 421.84)
        top, bottom = (242, 361.5) if wide and off else (260, 357) if off else (79.5, 181.5)
        for i, (x, y) in enumerate(((left, top), (right, bottom), (left+15, bottom+12), (left+29, bottom+12), (0, 0))):
            m.uc.mem_write(self.spot+160+16*i, struct.pack('<4f', x, y, 680, 1))
        at = [self.spot+160+16*i for i in range(5)]
        args = (0x1454dd, *at[:3], 0, self.cat, self.form, play, self.roster, 0, int(off), flip, int(not off), 1, 0, 0x3f800000,
                at[4], 0x41200000)
        m.uc.mem_write(sp, struct.pack('<17I', *args[:16], args[16]).ljust(72, b'\0'))
        self.batches.clear()
        self.places.clear()
        for name, value in (('ESP', sp), ('EBP', parent), ('EAX', at[3])):
            m.uc.reg_write(getattr(m.x, 'UC_X86_REG_'+name), value)
        m.uc.emu_start(0x144ba0, m.STOP, count=6000000)
        self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_EIP), m.STOP)
        middle, camera = (left+right)/2, m.floats(0xbd7120, 16)
        drawn = [v[0] for _, vs in self.batches[self.places[1]:] for v in vs if v[3] >> 24 > 0x60]
        x = [a-middle for a in self.places[2]]
        # The field is drawn in its own units and goes through the pane's camera.
        marks = [v[0]*camera[0]+camera[12]-middle for _, vs in self.batches[self.places[0]:self.places[1]] for v in vs]
        marks = sorted({round(q, 2) for q in marks if abs(q) < (right-left)/2-5})
        return x, marks, camera[12]+camera[0]*ball-middle, min(min(drawn)-left, right-max(drawn))

    def assert_line(self, x):
        """Five men shoulder to shoulder, the snapper in the middle."""
        for a, b in zip(sorted(x[1:6]), (-52, -26, 0, 26, 52)):
            self.assertAlmostEqual(a, b, places=2)

    def pane_rig(self):
        import unicorn
        m = self.m
        self.batches, _ = capture(m)
        m.put(0xbe4e20, 0x521078)
        m.put(0xa6a9d0, 720)
        m.put(0xa6a9d4, 480)
        for va, code in ((0x1454dd, b'\xe9'+struct.pack('<i', m.STOP-0x1454e2)), (0x37290, bytes.fromhex('b802000000c3')),
                         (0x28110, bytes.fromhex('31c0c3'))):
            m.uc.mem_write(va, code)
        for menu in (0xb70b2c, 0xb71840):
            m.put(menu+100, m.alloc(128))
            team = m.alloc(512)
            m.put(menu+28, team)
            m.put(team+268, m.string('21'))
        self.spot, self.cat, self.form, self.play, self.roster = [m.alloc(512) for _ in range(5)]
        for i in range(11):
            man = m.alloc(128)
            m.put(self.roster+4*i, man)
            m.put(man+20, m.string('Name'))
            m.put(man+6, 0xffff)
            m.uc.mem_write(man+83, b'\1')
        self.places = []
        # Everything after the field is art or a man; PREPARE's output is on the stack at SUBMIT_MEN.
        for name in ('field', 'diagram'):
            at = self.base+look.LABELS[name]
            m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: self.places.append(len(self.batches)), begin=at, end=at)
        at = self.base+look.LABELS['submit_men']
        m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: self.places.append(
            m.floats(m.uc.reg_read(m.x.UC_X86_REG_ESP), 22)[::2]), begin=at, end=at)

    def test_centred_formations(self):
        """The snapper stands in the exact middle of the window with the line around him, the hashes always at the same distance from
        him, whatever hash the ball is on. An empty side stays empty."""
        self.pane_rig()
        m = self.m
        m.uc.mem_write(self.cat+5, bytes((0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10)))
        m.put(self.form, m.string('Trips'))
        m.put(self.form+4, 0x100100)
        # Three receivers on one side, the fourth close to the line on the other.
        for i, x in enumerate((0, 302, -302, 0, 155, -155, -457, 1463, 1100, 1800, 100)):
            m.uc.mem_write(self.form+27+14*i, bytes((i << 4,)))
            m.uc.mem_write(self.form+28+14*i, struct.pack('<h4xh', x, -482 if i in (0, 10) else 0))
        for wide in (True, False):
            sides = []
            for flip in (0, 3):
                first = hashes = None
                for ball in (-284, 0, 284):
                    for side in (-1, 1):
                        x, marks, spot, edge = self.centred(True, flip, ball, side, wide)
                        self.assertGreater(edge, 6)
                        self.assertAlmostEqual(spot, 0, places=2)
                        self.assertAlmostEqual(x[3], 0, places=2)
                        if wide:
                            self.assert_line(x)
                        first, hashes = first or x, hashes or marks
                        self.assertEqual(marks, hashes)
                        self.assertEqual(len(marks), 4, marks)
                        for a, b in zip(marks, marks[::-1]):
                            self.assertAlmostEqual(a, -b, delta=.02)
                        for a, b in zip(x, first):
                            self.assertAlmostEqual(a, b, places=2)
                sides.append(first)
            # FLIP turns the picture over, it does not move it.
            for a, b in zip(*map(sorted, (sides[0], [-v for v in sides[1]]))):
                self.assertAlmostEqual(a, b, delta=3)

    def test_every_formation_is_centred(self):
        """Every formation of the 32 books, its own page and its first play, through the game's whole pane code."""
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not (directory/'PHI.play').is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
        self.pane_rig()
        m = self.m
        nodes, title = m.alloc(11*128), m.string('Name')
        seen = set()
        for path in sorted(directory.glob('*.play')):
            data = path.read_bytes()
            body = data[32:]
            for f in ins.parse_playbook_resource(data).formations:
                at = lib.FORMATION_BASE+f.index*lib.FORMATION_SIZE
                raw = body[at:at+lib.FORMATION_SIZE]
                co = lib.CATEGORY_BASE+lib.formation_category(body, f.index)*lib.CATEGORY_SIZE
                roles = body[co:co+lib.CATEGORY_SIZE]
                kind = raw[5] & 63
                if kind >= 8 or (raw[4:], roles[4:]) in seen:
                    continue
                seen.add((raw[4:], roles[4:]))
                m.uc.mem_write(self.form, raw)
                m.uc.mem_write(self.cat, roles)
                m.put(self.form, title)
                m.put(self.cat, title)
                flags, chains = lib.play_chains(body, f.play_links[0].play_index)
                m.put(self.play, title)
                m.put(self.play+4, flags)
                for i, (desc, steps) in enumerate(chains):
                    m.uc.mem_write(nodes+128*i, b''.join(steps)[:128].ljust(128, b'\0'))
                    m.put(self.play+8+8*i, desc)
                    m.put(self.play+12+8*i, nodes+128*i)
                n = len(seen)
                for play in (0, self.play):
                    x, _, spot, edge = self.centred(kind < 4, 3*(n % 2), (-284, 0, 284)[n % 3], 1-2*(n//2 % 2), not play, play)
                    self.assertAlmostEqual(spot, 0, places=2, msg=(path.stem, f.name))
                    if kind < 4:
                        self.assertAlmostEqual(x[3], 0, places=2, msg=(path.stem, f.name))
                        if not play:
                            self.assert_line(x)
                    self.assertGreater(edge, 2.5 if play else 20, (path.stem, f.name))
                    if play and kind < 4:
                        # Receivers beyond the tackle, side by side: the outermost man of the book is the outermost here.
                        turned = n % 2 and raw[6] & 0x10
                        wide = []
                        for i in range(6, 11):
                            j = raw[27+14*i] >> 4
                            j = j if turned and j < 11 else i
                            a = struct.unpack_from('<h', raw, 28+14*j)[0]*(1 if turned else -1)
                            if abs(a) > 302:
                                wide.append((a, x[i]-x[3]))
                        for a, p in wide:
                            for b, q in wide:
                                if a*b > 0 and abs(a) > abs(b) and p*a > 0 and q*b > 0:
                                    self.assertGreater(abs(p), abs(q)-.01, (path.stem, f.name, a, b))
                    if play or kind >= 4:
                        continue
                    # Tackles, guards and snapper in the game's own order, man by man, FLIP or not: two partners change
                    # places in the book and are then turned over, so each of them keeps his side.
                    turned = n % 2 and raw[6] & 0x10
                    column = []
                    for i in range(1, 6):
                        j = raw[27+14*i] >> 4
                        j = j if turned and j < 11 else i
                        column.append(struct.unpack_from('<h', raw, 28+14*j)[0]*(1 if turned else -1))
                    for i in range(5):
                        for j in range(5):
                            if column[i] < column[j]-60:
                                self.assertLess(x[i+1], x[j+1], (path.stem, f.name, i+1, j+1))
        self.assertGreater(len(seen), 200)

    def test_every_man_stands_on_the_games_own_side(self):
        """All formations of the 32 books, all FLIP states, both picture widths: each man is drawn on the side where the game's own
        column function (17FE60) and its negative menu scale put him. The whole screen was mirrored until 12/23."""
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not (directory/'PHI.play').is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
        m = self.m
        dest, cat, form, native = m.alloc(192), m.alloc(64), m.alloc(256), m.alloc(32)
        m.uc.mem_write(0x1451a0, bytes.fromhex('83c404') +
                       look._call(0x1451a3, self.base+look.LABELS['placement_limits']) + bytes.fromhex('83c414c3'))
        seen, wrong = set(), []
        for path in sorted(directory.glob('*.play')):
            data = path.read_bytes()
            body = data[32:]
            for f in ins.parse_playbook_resource(data).formations:
                at = lib.FORMATION_BASE+f.index*lib.FORMATION_SIZE
                raw = body[at:at+lib.FORMATION_SIZE]
                co = lib.CATEGORY_BASE+lib.formation_category(body, f.index)*lib.CATEGORY_SIZE
                roles = body[co:co+lib.CATEGORY_SIZE]
                kind = raw[5] & 63
                # The return unit is drawn from behind the returner, in rank order; kick pages have their own rows.
                if kind in (8,9) or (raw[4:],roles[4:]) in seen:
                    continue
                seen.add((raw[4:],roles[4:]))
                m.uc.mem_write(form, raw)
                m.uc.mem_write(cat, roles)
                m.put(0xbdfc14, int(kind < 4 or kind in (10,12)))
                for flip in range(4):
                    m.put(0xbdfc10, flip)
                    columns = []
                    for i in range(11):
                        m.run(0x17fe60, (flip & 1,), edx=form, ecx=i, esi=0, eax=native)
                        columns.append(m.floats(native, 1)[0])
                    for width, play in ((615, 0), (203.67, 1)):
                        m.uc.mem_write(0xbd7280, struct.pack('<8f', 0, 0, 0, 1, width, 120, 1, 1))
                        m.float(0xbd7150, width/2)
                        m.float(0xbd7154, 55.5)
                        m.run(0x1451a0, (dest, cat, form, play, 0, m.STOP), limit=5000000)
                        x = m.floats(dest, 22)[::2]
                        wrong += [(path.stem, f.name, flip, width, i, columns[i], x[i]-width/2) for i in range(11)
                                  if abs(columns[i]) >= 100 and (x[i]-width/2)*columns[i]*-.2421 <= 0]
        self.assertGreater(len(seen), 900)
        self.assertEqual(wrong, [])

    def test_every_card_lines_up_as_the_book_does(self):
        """All formations of the 32 books, all FLIP states, the drawn places on a play's card against the book's own numbers: side of
        the ball, the ball's column, order from left to right, order from front to back, no two symbols on each other. Until 12/28 a
        back behind the passer was drawn beside him (647 of 975 offensive line-ups were wrong)."""
        import math
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not (directory/'PHI.play').is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
        m = self.m
        dest, cat, form = m.alloc(192), m.alloc(64), m.alloc(256)
        # The camera of the test: half a HUD unit to one unit of the drawing, the ball at zero.
        m.uc.mem_write(0xbd7120, bytes(64))
        m.uc.mem_write(0xbd7150, bytes(8))

        def faults(places, book, codes, off):
            """places: (sideways in the book's direction, away from the line); book: the same two in centimetres."""
            skill = [not off or 8 <= c <= 11 for c in codes]
            for i, ((x, y), (a, z)) in enumerate(zip(places, book)):
                if abs(a) <= 15:
                    if abs(x) > .01:
                        yield 'beside the ball', i, i
                elif x*a <= 0 or abs(x) < 3:
                    yield 'wrong side', i, i
                if abs(x) > 172:
                    yield 'outside', i, i
                for j, ((u, v), (b, w)) in enumerate(zip(places, book)):
                    if b-a > 15 and u < x-.01 or b-a > 45 and u < x+2.5:
                        yield 'left and right', i, j
                    if w-z > 15 and v < y-.01 or w-z > 75 and v < y+3:
                        yield 'front and back', i, j
                    # Half widths: a button or disc eleven, a lineman's square nine.
                    if j < i and math.dist((x, y), (u, v)) < (21 if skill[i] and skill[j] else 19.5 if skill[i] or skill[j] else 17):
                        yield 'on each other', i, j

        def drawn(raw, roles, flip):
            off = raw[5] & 63 < 4 or raw[5] & 63 in (10, 12)
            m.uc.mem_write(form, raw)
            m.uc.mem_write(cat, roles)
            m.put(0xbdfc10, flip)
            m.put(0xbdfc14, int(off))
            sp = m.STACK+0xf000                                              # a C function: the caller takes the arguments off
            m.uc.mem_write(sp, struct.pack('<4I', m.STOP, dest, cat, form))
            m.uc.reg_write(m.x.UC_X86_REG_ESP, sp)
            m.uc.emu_start(self.base+look.LABELS['positions'], m.STOP, count=5000000)
            self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_EIP), m.STOP)
            p = m.floats(dest, 22)
            return [(-2*p[2*i], 2*p[2*i+1]*(1 if off else -1)) for i in range(11)], off

        def lined_up(raw, flip):
            turned, men = flip & 1 and raw[6] & 0x10, []
            for i in range(11):
                j = raw[27+14*i] >> 4
                j = j if turned and j < 11 else i
                x, z = (struct.unpack_from('<h', raw, at+14*j)[0] for at in (28, 34))
                men.append((-x if turned else x, abs(z)))
            return men

        # The owner's case and its relatives, typed in: (quarterback, back or backs) in centimetres.
        line = [(302, 0), (-302, 0), (0, 0), (155, 0), (-155, 0)]
        for back, codes in (([(0, 185), (0, 640)], (0, 10)), ([(0, 366), (0, 640)], (0, 10)), ([(0, 482), (-229, 482)], (0, 10)),
                            ([(0, 185), (0, 411), (0, 640)], (0, 11, 10)), ([(0, 185), (0, 366), (0, 594)], (0, 11, 10))):
            men = back[:1]+line+[(457, 0), (1463, 137), (-1463, 137), (-457, 0)][:6-len(back)]+back[1:]
            roles = [0, 5, 5, 6, 7, 7]+[8, 9, 9, 8][:6-len(back)]+list(codes[1:])
            raw = bytearray(lib.FORMATION_SIZE)
            raw[5] = 1
            for i, (x, z) in enumerate(men):
                raw[27+14*i] = i << 4
                struct.pack_into('<h', raw, 28+14*i, x)
                struct.pack_into('<h', raw, 34+14*i, -z)
            places, _ = drawn(bytes(raw), bytes(5)+bytes(roles), 0)
            self.assertEqual(list(faults(places, men, roles, True)), [], back)
            behind = [p for p in zip(places, men) if p[1][0] == 0][1:]      # the quarterback first, the snapper left out
            self.assertEqual({p[0] for p, _ in behind}, {0})

        seen, wrong = set(), []
        for path in sorted(directory.glob('*.play')):
            data = path.read_bytes()
            body = data[32:]
            for f in ins.parse_playbook_resource(data).formations:
                at = lib.FORMATION_BASE+f.index*lib.FORMATION_SIZE
                raw = body[at:at+lib.FORMATION_SIZE]
                co = lib.CATEGORY_BASE+lib.formation_category(body, f.index)*lib.CATEGORY_SIZE
                roles = body[co:co+lib.CATEGORY_SIZE]
                # Kicks have their own rows; their fakes (10 punt, 12 field goal) are drawn like any play.
                if raw[5] & 63 in (8, 9, 11, 13) or (raw[4:], roles[5:]) in seen:
                    continue
                seen.add((raw[4:], roles[5:]))
                for flip in range(4):
                    places, off = drawn(raw, roles, flip)
                    book = lined_up(raw, flip)
                    wrong += [(path.stem, f.name, flip, *w, book[w[1]], book[w[2]]) for w in
                              faults(places, book, [c & 31 for c in roles[5:]], off) if book[w[1]] != book[w[2]] or w[1] == w[2]]
        self.assertGreater(len(seen), 900)
        self.assertEqual(wrong, [])

    def test_every_front_is_drawn_as_it_rushes(self):
        """A lineman's line ends in the gap his play sends him to, a stunt's looper goes round behind the others, and two plays with
        another rush never share a picture. Until 12/28 every front had the same four short lines."""
        directory = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))
        if not (directory/'PHI.play').is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        from mod_editor.core import nfl2k5_play_codec as codec, nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
        self.pane_rig()
        m, nodes, title = self.m, self.m.alloc(11*128), self.m.string('Name')
        solid = {0xffffffff, 0xffe2e9ef, 0xffb2c2ce, 0xffeef1f4}
        twists, fronts, books = 0, 0, {}
        for path in sorted(directory.glob('*.play')):
            data = path.read_bytes()
            books[path.stem] = data[32:], ins.parse_playbook_resource(data)
        done = set()
        for name, (body, book) in books.items():
            for f in book.formations:
                at = lib.FORMATION_BASE+f.index*lib.FORMATION_SIZE
                raw = body[at:at+lib.FORMATION_SIZE]
                co = lib.CATEGORY_BASE+lib.formation_category(body, f.index)*lib.CATEGORY_SIZE
                roles = body[co:co+lib.CATEGORY_SIZE]
                if not 4 <= raw[5] & 63 < 8 or (raw[4:], roles[5:]) in done or len(done) >= 14:
                    continue
                done.add((raw[4:], roles[5:]))
                m.uc.mem_write(self.form, raw)
                m.uc.mem_write(self.cat, roles)
                m.put(self.form, title)
                m.put(self.cat, title)
                pictures = {}
                for link in f.play_links:
                    flags, chains = lib.play_chains(body, link.play_index)
                    rush = []
                    for i, (_, steps) in enumerate(chains):
                        step = next((s for s in reversed(steps) if s[0] in (11, 13, 14, 16)), None)
                        if step and step[0] == 11 and roles[5+i] & 31 in (12, 13):
                            rush.append((i, step[4] & 15, step[7] >> 3, step[4] >> 4 | (step[5] & 3) << 4))
                    if len(rush) < 3 or any(s[0] in (13, 14, 16) for _, steps in chains for s in steps):
                        continue
                    fronts += 1
                    m.put(self.play, title)
                    m.put(self.play+4, flags)
                    for i, (desc, steps) in enumerate(chains):
                        m.uc.mem_write(nodes+128*i, b''.join(steps)[:128].ljust(128, b'\0'))
                        m.put(self.play+8+8*i, desc)
                        m.put(self.play+12+8*i, nodes+128*i)
                    gaps = {i: codec.LANE_TABLE_CM[lane] for i, _, lane, _ in rush if lane < 17}
                    self.centred(False, 3, 0, 1, False, self.play)
                    turned = [v[0]-320 for _, vs in self.batches[self.places[1]:] for v in vs if v[3] in solid and v[1] > 166]
                    for gap in gaps.values():
                        gap = min(abs(gap)*.135, 35+abs(gap)*.09)/2*(1 if gap > 0 else -1)
                        self.assertLess(min(abs(x-gap) for x in turned), 3.5, (name, f.name, book.plays[link.play_index].name, gap))
                    self.centred(False, 0, 0, 1, False, self.play)
                    art = [v for _, vs in self.batches[self.places[1]:] for v in vs if v[3] in solid]
                    line = 164                          # the drawn line of scrimmage, the test's camera
                    tips = [v[0]-320 for v in art if v[1] > line+2]
                    where = name, f.name, book.plays[link.play_index].name
                    for i, _, lane, late in rush:
                        gap = codec.LANE_TABLE_CM[lane]
                        gap = -min(abs(gap)*.135, 35+abs(gap)*.09)/2*(1 if gap > 0 else -1)
                        self.assertLess(min(abs(x-gap) for x in tips), 3.5, (where, i, lane))
                        if late:
                            twists += 1
                            z = struct.unpack_from('<h', raw, 34+14*i)[0]
                            behind = line-(14+abs(z)*.09)/2-3.5
                            self.assertTrue(any(v[1] < behind and abs(v[0]-320-gap) < 45 for v in art if v[3] != 0xffffffff), (where, i))
                    # Heads point into the backfield: a rusher's white head is lowest at its apex, not at its two wings. Two heads
                    # in one place hide each other, so every play may keep one gap that cannot be read.
                    turned = 0
                    for _, _, lane, _ in rush:
                        gap = codec.LANE_TABLE_CM[lane]
                        gap = -min(abs(gap)*.135, 35+abs(gap)*.09)/2*(1 if gap > 0 else -1)
                        head = [(v[1], abs(v[0]-320-gap)) for v in art if abs(v[0]-320-gap) < 4 and v[1] > line+1]
                        turned += bool(head) and max(head)[1] > 1.6
                    self.assertLess(turned, 2, where)
                    # What the drawing tells apart: gap, the kind of rush and whether he waits.
                    key = tuple(sorted((round(v[0]*4), round(v[1]*4), v[3]) for v in art))
                    told = tuple((i, min(mode, 5), lane, late > 0) for i, mode, lane, late in rush)
                    self.assertEqual(pictures.setdefault(key, (told, where))[0], told, (where, pictures[key][1]))
        self.assertGreater(fronts, 60)
        self.assertGreater(twists, 5)

    def test_a_flat_route_at_the_sideline_keeps_its_line(self):
        """Y Cross: the widest receiver stands at the card's edge and runs flat to the sideline. He had no line at all until 12/28."""
        path = Path(os.getenv('NFL2K5_PLAYBOOK_DIR', ROOT.parent/'out/final'))/'NYG.play'
        if not path.is_file():
            self.skipTest('set NFL2K5_PLAYBOOK_DIR to the 32 composed PLAY files')
        from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
        self.pane_rig()
        m, nodes, data = self.m, self.m.alloc(11*128), path.read_bytes()
        body, book = data[32:], ins.parse_playbook_resource(data)
        f = next(f for f in book.formations if f.name == 'Singleback Doubles')
        link = next(q for q in f.play_links if book.plays[q.play_index].name == 'Y Cross')
        at, co = lib.FORMATION_BASE+f.index*lib.FORMATION_SIZE, lib.CATEGORY_BASE+lib.formation_category(body, f.index)*lib.CATEGORY_SIZE
        m.uc.mem_write(self.form, body[at:at+lib.FORMATION_SIZE])
        m.uc.mem_write(self.cat, body[co:co+lib.CATEGORY_SIZE])
        flags, chains = lib.play_chains(body, link.play_index)
        for row in (self.form, self.cat, self.play):
            m.put(row, m.string('Name'))
        m.put(self.play+4, flags)
        for i, (desc, steps) in enumerate(chains):
            m.uc.mem_write(nodes+128*i, b''.join(steps)[:128].ljust(128, b'\0'))
            m.put(self.play+8+8*i, desc)
            m.put(self.play+12+8*i, nodes+128*i)
        for flip in (0, 3):
            x = self.centred(True, flip, 0, 1, False, self.play)[0]
            wide = max(x, key=lambda a: a*(1 if flip else -1))
            tips = [v[0]-320 for _, vs in self.batches[self.places[1]:] for v in vs if v[3] == 0xffe2e9ef]
            self.assertTrue(any(abs(a) > abs(wide)+7 and a*wide > 0 for a in tips), (flip, wide))
            # The apex, the white head's outermost point, lies between the two wings and farther out than they do.
            out = [(abs(v[0]-320), v[1]) for _, vs in self.batches[self.places[1]:] for v in vs
                   if v[3] == 0xffffffff and (v[0]-320)*wide > 0 and abs(v[0]-320) > abs(wide)+7]
            apex, low, high = max(out), min(out, key=lambda q: q[1]), max(out, key=lambda q: q[1])
            self.assertLess(low[1]+1, apex[1])
            self.assertLess(apex[1], high[1]-1)
            self.assertTrue(low[0] < apex[0]-1 and high[0] < apex[0]-1, (flip, apex, low, high))

    def test_native_short_lists(self):
        m = self.m
        # AA8F0's built-in synthetic input path runs the same AAA20
        # pressed-button and bounds checks as physical controllers.
        state, owner = m.alloc(128), m.alloc(512)
        m.put(state+56, 1)
        for addr in (0xe60280, 0xe60284):
            m.put(addr, state)
        decoded = {i: look._open(s, i).decoded for i, _, s in look._spans(self.d)}
        coach = relocate(m, decoded[86])
        for mode, site in (('category', 0xacc72), ('attack', 0xacde7),
                           ('defend', 0xacfee), ('defend', 0xad0fd)):
            defense = mode == 'defend'
            menu = 0xb71840 if defense else 0xb70b2c
            desc = relocate(m, decoded[84 if defense else 83])
            m.put(menu+100, m.get(desc+32)+(2 if defense else 3)*128)
            m.put(menu+80, m.alloc(256))
            m.put(menu+32, m.alloc(128))
            m.put(menu+76, m.alloc(64))
            m.put(menu+12, int(defense))
            for n in (3, 2, 1, 2, 3):
                with self.subTest(site=hex(site), count=n):
                    records = [m.alloc(128) for _ in range(n)]
                    items = choice_list(m, owner, menu, records, site)
                    self.assertEqual(m.get(items+8), n)
                    pick = records[-1] if mode != "category" else 0
                    roots, calls = menu_columns(m, desc, coach, menu, owner, mode, pick)
                    self.assertEqual([c['record'] for c in calls], records)
                    self.assertEqual([c['button'] for c in calls], [2] if n==1 else list(range(1,n+1)))
                    side = 'd' if defense else 'o'
                    for i, c in enumerate(calls):
                        centre = 11.5+(i+.5)*617/n
                        self.assertAlmostEqual((c['ul'][0]+c['lr'][0])/2, centre, delta=1/6)
                        self.assertAlmostEqual(c['lr'][0]-c['ul'][0], 617/n-(2 if n==3 else 1), delta=.02)
                        self.assertAlmostEqual(c['name'][0]-c['icon'][0], 14, delta=.01)
                        # Offense has two text lines centred on the button.
                        rise = 4 if mode == 'attack' else 0
                        self.assertAlmostEqual(c['icon'][1]-c['name'][1], rise, delta=.01)
                        self.assertAlmostEqual(c['icon'][0], centre-617/6+15, delta=.02)
                        if i:
                            self.assertAlmostEqual(roots[f'{side}_{i+1}'][0]+11.5+i*617/3-(213,410)[i-1],
                                                   11.5+i*617/n, delta=.02)
                    if pick:
                        x, y = roots[f'coach_pick_{side}_{n}']
                        self.assertAlmostEqual(x+(-.5,1.17,9.83)[n-1], calls[-1]['icon'][0], delta=.02)
                        self.assertAlmostEqual(y+(16.5 if defense else -1), calls[-1]['icon'][1], delta=.02)
                    # Every button in turn: the ring as drawn, round the shape's second
                    # centre (local +Y is up), stands on the button of the same pane.
                    for j, picked in enumerate(records if mode != 'category' else ()):
                        rings, again = menu_columns(m, desc, coach, menu, owner, mode, picked)
                        name = f'coach_pick_{side}_{j+1}'
                        self.assertEqual([r for r in rings if r.startswith('coach_pick')], [name])
                        node = m.get(coach+40)+96*(j if defense else j+3)
                        self.assertEqual(m.read_string(m.get(node)), name)
                        first, drawn = m.floats(m.get(node+8), 3), m.floats(m.get(node+8)+32, 3)
                        self.assertEqual(first, drawn)
                        x, y = rings[name]
                        self.assertAlmostEqual(x+drawn[0], again[j]['icon'][0], delta=.02)
                        self.assertAlmostEqual(y-drawn[1], again[j]['icon'][1], delta=.02)
                    for button, mask in enumerate((0x400, 0x100, 0x200), 1):
                        m.put(menu+0x14c, mask)
                        m.run(0xaaa20, eax=owner)
                        slot = m.uc.reg_read(m.x.UC_X86_REG_EAX)
                        shown = next((c['record'] for c in calls if c['button']==button), 0)
                        self.assertEqual(m.get(slot) if slot else 0, shown)

    def test_coach_and_placement(self):
        m = self.m
        self.assertTrue(look.layout.valid(self.p, applied=True))
        for idx, _, span in look._spans(self.d):
            d = relocate(m, look._open(span, idx).decoded)
            if idx == 86:
                for i in range(6):
                    node = m.get(d+40)+96*i
                    matrix = m.get(node+20)
                    x, y = m.floats(matrix+48, 2)
                    dx, dy = m.floats(m.get(node+8), 2)
                    self.assertAlmostEqual(x+dx, (26.5, 232.17, 437.83)[i % 3], places=1)
                    self.assertAlmostEqual(y-dy, 192.5 if i < 3 else 371, places=1)
                    # The ring is drawn round the centre at +32 (12/28: it was
                    # left at zero, the ring stood beside its button).
                    shape = m.get(node+8)
                    self.assertEqual(m.floats(shape+32, 4), [*m.floats(shape, 3), 1])
                    # Its reach from the root covers every corner drawn.
                    corner = ((abs(dx)+10.6)**2 + (abs(dy)+10.6)**2)**.5
                    self.assertGreaterEqual(m.floats(shape+72, 1)[0], corner)

    def test_every_corner_drawn_hangs_on_the_root(self):
        """A page with two plays moves its divider by the root of the second pane alone (columns in look.s). A corner on
        another node stays behind: until 12/28 a dotted slope stood there on the defense's page, field goal block too.
        All panes of both sides, so pages with 1, 2 and 3 plays, kicks and formations, which use these same ones."""
        for index, _, span in look._spans(self.d):
            res = look._open(span, index)
            for part in res.scene['submeshes']:
                shape = next(h for h in res.scene['shapes'] if h['name']==part['shape_name'])
                attr = shape['vertex_streams'][1]['offset']
                corners = (range(shape['vertex_count']) if index == 86 else      # the ring's are not indexed
                           set(struct.unpack_from(f"<{part['index_element_count']}H", res.decoded, part['command_offset']+12)))
                for i in corners:
                    self.assertEqual(struct.unpack_from('<H', res.decoded, attr+10*i+8), (0,), (index, part['shape_name'], i))
                if part['material_name'] == 'black' and part['shape_name'][-1] in '23':       # the divider: upright, one straight line
                    pos = shape['vertex_streams'][0]['offset']
                    k, = struct.unpack_from('<H', res.decoded, part['command_offset']+12)
                    (a, b, _), (c, d, _), (e, f, _), (g, h, _) = (struct.unpack_from('<3h', res.decoded, pos+6*(k+n)) for n in range(4))
                    self.assertEqual((a, c, b, f), (e, g, d, h))

    def test_shaded_footer_and_untinted_logo(self):
        for index, _, span in look._spans(self.d):
            if index == 86:
                continue
            res = look._open(span, index)
            for part in res.scene['submeshes']:
                mat = part['material_name']
                if 'NameBar' not in mat and mat != 'button_icon' and not mat.startswith('toggle_arrow'):
                    continue
                shape = next(h for h in res.scene['shapes'] if h['name']==part['shape_name'])
                at = shape['vertex_streams'][1]['offset']
                indices = struct.unpack_from(f"<{part['index_element_count']}H", res.decoded,
                                             part['command_offset']+12)
                if 'NameBar' in mat:  # Non-indexed six-vertex strip.
                    first, = struct.unpack_from('<H', res.decoded, part['command_offset']+12)
                    strip = [struct.unpack_from('<I', res.decoded, at+10*i)[0]
                             for i in range(first, first+6)]
                    self.assertEqual(strip, [0xec404040, 0xecffffff]*3)
                    continue
                colors = {struct.unpack_from('<I', res.decoded, at+10*i)[0] for i in indices}
                self.assertEqual(colors, {0 if mat.startswith('toggle_arrow') else 0xffffffff})

    def test_twenty_pages_and_substitution_gaps(self):
        m = self.m
        batches, strings = capture(m)
        i, _, span = next(look._spans(self.d))
        node = m.get(relocate(m, look._open(span, i).decoded)+40)+3*96
        menu, owner = 0xb70b2c, m.alloc(512)
        for off in (76, 96, 104, 108):
            m.put(menu+off, m.alloc(128))
        m.put(m.get(menu+76), m.string('W'*60))
        m.uc.mem_write(0xf36e0, bytes.fromhex('31c0c3'))
        m.run(0x219a0, ecx=node, edx=m.string('text_page_o_form'))
        page = m.uc.reg_read(m.x.UC_X86_REG_EAX)
        origins = []
        for last, vertical in ((19, 0), (0, 1), (19, 1)):
            batches.clear()
            m.put(menu+48, (last << 24) | (vertical << 8))
            m.run(self.base+look.LABELS['pages'], (menu, 1), eax=node, edx=page)
            origins.append(batches[0][1][0][0])
            solids = [v for _, v in batches if v and v[0][-1] is None]
            self.assertEqual([len(v) for v in solids], [4]*(20 if last else 0)+[8]*vertical)
            if last and vertical:
                self.assertGreater(min(v[0] for v in solids[-1]), solids[-2][1][0])
        self.assertEqual(len(set(origins)), 1)
        end = max(v[0] for _, vs in batches for v in vs)
        batches.clear()
        m.run(0x219a0, ecx=node, edx=0xe67340)
        key = m.uc.reg_read(m.x.UC_X86_REG_EAX)
        m.run(0xab130, (key,), eax=menu, edi=node)
        # The black button texture has a transparent border outside the rim.
        stick = min(p[0] for _, vs in batches for p in vs if p[-1] is None)
        for left in (0, 1, 2):
            for right in (0, 1, 2):
                # Return the requested two native indices based on EDX.
                m.uc.mem_write(0x221f10, bytes.fromhex(f'b8{left:02x}00000085d27405b8{right:02x}000000c20800'))
                m.uc.ctl_remove_cache(0x221f10, 0x221f28)
                for skip in (None, 0, 1):
                    m.put(menu+20, left if skip==0 else 3)
                    m.put(menu+24, right if skip==1 else 3)
                    batches.clear()
                    strings.clear()
                    m.run(0xab230, (owner, key), eax=menu, ecx=node)
                    self.assertEqual(len(strings), 2 if skip is None else 1)
                    glyphs = sorted((min(p[0] for p in vs), max(p[0] for p in vs), mat)
                                    for mat, vs in batches if vs)
                    self.assertGreater(glyphs[0][0], end)
                    # The controller atlas leaves 2 units clear inside
                    # the quad. End glyphs have up to one clear texel.
                    for j, (x, _, mat) in enumerate(glyphs):
                        if j and mat == 0xa90840:
                            self.assertAlmostEqual(2*(x+2-glyphs[j-1][1]), 34, delta=1)
                    self.assertAlmostEqual(2*(stick-glyphs[-1][1]), 34, delta=1)

    def test_short_out_and_block(self):
        # PHI Pistol Deuce Close, Z Hitch Seam. Isolate the L assignment
        # with the same neighbouring markers on either side of the field.
        m = self.m
        batches, _ = capture(m)
        frame = menu_frame(m, 0xb70b2c)
        m.uc.mem_write(0x2ac80, b"\xc3")
        m.put(0xbe4e20, 0x521078)
        m.put(frame+44, 1)
        m.put(0xbdfc14, 1)
        cat, form, play, chain = [m.alloc(256) for _ in range(4)]
        m.uc.mem_write(cat+5, bytes([0,5,5,6,7,7,8,9,9,8,10]))
        m.put(play+4, 0x400220e)
        m.put(play+8+9*8, 0x1b11013)
        m.put(play+12+9*8, chain)
        for sign in (1, -1):
            for i, x in enumerate([0,302,-302,0,155,-155,594,732,-732,-594,0]):
                z = {0:-366, 6:-91, 9:-91, 10:-640}.get(i, 0)
                m.uc.mem_write(form+28+14*i, struct.pack('<h4xh', x*sign, z))
            for block in (False, True):
                batches.clear()
                op = '1106000021503d80' if block else '120400000600f049'
                m.uc.mem_write(chain, bytes.fromhex('0100000001034080 '+op+' 120200000500f05e'))
                if block:
                    m.put(play+8+9*8, 0xb140d2)
                else:
                    m.put(play+8+9*8, 0x1b11013)
                m.run(self.base+look.LABELS['diagram'], (form,play,play,1,0,0,0,1),
                      ebp=frame, edx=cat, limit=400000)
                vs = batches[0][1]
                if block:
                    self.assertEqual(len(vs), 16)
                    self.assertEqual({v[3] for v in vs}, {0xff969fa8, 0xb0090b10})
                else:
                    tip = vs[-32:]
                    self.assertEqual(tip[-1], tip[-8])
                    self.assertGreater((tip[-1][0]-vs[0][0])*sign*2, 35)
                    self.assertGreater(2*(max(v[1] for v in tip)-min(v[1] for v in tip)), 16)
                    self.assertTrue(all(abs(v[0])*2 < 203 for v in tip))

    def test_field_scale_on_short_lists(self):
        m = self.m
        batches, _ = capture(m)
        frame = menu_frame(m, 0xb71840)
        m.put(frame+32, 1)
        m.put(0xa6a9d0, 720)
        m.put(0xa6a9d4, 480)
        cam, rect = 0xbd7030, 0xbd7280
        m.uc.mem_write(cam+64, struct.pack('<16f', 1,0,0,0, 0,0,1,0, 0,-1,0,0, 0,0,-1850,1))
        m.float(cam+0x238, -1750)
        m.float(cam+0x248, -11850)
        for width in (617/3-2, 307.5, 616):
            m.uc.mem_write(rect, struct.pack('<8f', 0,0,.5,1, width,102,1,1))
            m.float(m.STACK+0xf000+44, 0)
            m.run(self.base+look.LABELS['lens'], ebp=frame, ecx=cam, edx=rect)
            mat = m.floats(cam+0xf0, 16)
            self.assertAlmostEqual(mat[12], width/2, places=3)
            self.assertAlmostEqual(abs(mat[0]), (617/3-2)/2300, places=5)
            batches.clear()
            m.run(self.base+look.LABELS['field'], ebp=frame)
            xs = [v[0]*mat[0]+mat[12] for v in batches[0][1] if v[3] == 0x5096a6a2]
            self.assertLess(min(xs), 0)
            self.assertGreater(max(xs), width)

    def test_real_sub_anchor(self):
        m = self.m
        ba, _ = capture(m)
        idx, _, span = next(look._spans(self.d))
        menu = 0xb70b2c
        desc = relocate(m, look._open(span, idx).decoded)
        node = m.get(desc+40)+3*96
        # AD821 passes the flip joint again as AB230's second argument.
        m.run(0x219a0, ecx=node, edx=0xe67340)
        key = m.uc.reg_read(m.x.UC_X86_REG_EAX)
        m.put(menu+76, m.alloc(64))
        m.put(menu+20, 3)
        m.put(menu+24, 3)
        m.put(menu+96, m.alloc(128))
        m.uc.mem_write(0xf36e0, bytes.fromhex('31c0c3'))
        m.uc.mem_write(0x221f10, bytes.fromhex('31c0c20800'))
        m.run(0xab230, (m.alloc(512), key), eax=menu, ecx=node)
        xs = [p[0] for _, vs in ba for p in vs]
        self.assertGreater(min(xs), 397+10)  # Formation marks plus the vertical pair.
        ba.clear()
        m.run(0xab130, (key,), eax=menu, edi=node)
        self.assertLess(max(xs), min(p[0] for _, vs in ba for p in vs))
        self.assertLessEqual(max(p[0] for _, vs in ba for p in vs), 621)
        m.put(menu+64, 1)
        ba.clear()
        m.run(0xab230, (m.alloc(512), key), eax=menu, ecx=node)
        m.run(0xab130, (key,), eax=menu, edi=node)
        self.assertFalse(ba)


def menu_columns(m, desc, coach, menu, owner, mode, selected=0):
    """Run the retail list loop and ABDB0 through 145230. Capture the
    submitted scene roots and the actual arguments passed to 144BA0.
    The caller supplies a populated retail list. No layout math here.
    """
    import unicorn
    start, end = {"defense_form": (0xad950, 0xad9c4),
                  "formation": (0xad790, 0xad7bd), "category": (0xad6c0, 0xad72e), "attack": (0xad850, 0xad8c4),
                  "defend": (0xada60, 0xadae2)}[mode]
    defense = menu == 0xb71840
    side = 'd' if defense else 'o'
    m.put(menu+44, selected)
    for i in range(3):
        node = m.get(desc+40)+96*i
        pane = menu+136+48*i
        m.put(pane, node)
        m.put(pane+4, m.get(coach+40)+96*(i if defense else i+3))
        suffix = f'{side}_{i+1}'
        names = (f'text_playname_{suffix}', f'playarea_{suffix}_UL',
                 f'playarea_{suffix}_LR', f'icon_{suffix}', f'text_receivername_{suffix}')
        for j, name in enumerate(names):
            key = 0
            if not defense or j != 4:
                m.run(0x219a0, ecx=node, edx=m.string(name))
                key = m.uc.reg_read(m.x.UC_X86_REG_EAX)
            m.put(pane+12+4*j, key)
        m.put(pane+32, m.get(menu+100)+128*(1, 6, 7)[i])
    roots, calls = {}, []
    def trace(u, va, *_):
        if va == 0x21860:
            node = u.reg_read(m.x.UC_X86_REG_ECX)
            roots[m.read_string(m.get(node))] = m.floats(m.get(node+20)+48, 2)
        else:
            sp = u.reg_read(m.x.UC_X86_REG_ESP)
            def point(offset):
                return m.floats(m.get(sp+offset), 3)
            calls.append(dict(button=m.get(sp+52), record=m.get(sp+(20 if mode in ('category', 'defense_form') else 28)),
                              pane=m.get(u.reg_read(m.x.UC_X86_REG_EBP)+68),
                              form=m.get(sp+24), name=m.floats(u.reg_read(m.x.UC_X86_REG_EAX), 3),
                              ul=point(4), lr=point(8), icon=point(12),
                              tag=point(56) if m.get(sp+56) else None))
    hooks = [m.uc.hook_add(unicorn.UC_HOOK_CODE, trace, begin=va, end=va)
             for va in (0x21860, 0x144ba0)]
    # Stop after the loop. Stub roster assembly, logo lookup and GPU submission.
    stubs = {end: '5f5e5b59c3' if mode=='formation' else '5f5e5b83c408c3', 0x18a5d0: 'c21800', 0x1c0f20: 'c20400',
             0x21860: 'c3', 0x144ba0: 'c24400'}
    restore = {}
    for va, code in stubs.items():
        raw = bytes.fromhex(code)
        restore[va] = bytes(m.uc.mem_read(va, len(raw)))
        m.uc.mem_write(va, raw)
        m.uc.ctl_remove_cache(va, va+16)
    try:
        m.run(start, ecx=owner, limit=500000)
    finally:
        for hook in hooks:
            m.uc.hook_del(hook)
        for va, raw in restore.items():
            m.uc.mem_write(va, raw)
            m.uc.ctl_remove_cache(va, va+16)
    return roots, calls


def choice_list(m, owner, menu, records, site):
    """Finish list construction at the real minimum-count instruction."""
    items = m.alloc(0x700)
    m.put(owner+0x10c, items)
    m.put(items+0x654, menu)
    m.put(items+8, len(records))
    for i, entry in enumerate(records):
        m.put(items+16+44*i, entry)
    # Invoke the minimum and ABB70 with their normal stack argument.
    thunk = m.alloc(32)
    m.uc.mem_write(thunk, b'\x57'+bytes(m.uc.mem_read(site, 5))+look._call(thunk+6, 0xabb70)+b'\xc3')
    m.run(thunk, esi=owner, edi=menu)
    return items


def special_records(path):
    from mod_editor.core import nfl2k5_play_library as lib, nfl2k5_playbook_inspector as ins
    data = path.read_bytes()
    book = ins.parse_playbook_resource(data)
    body = data[32:]
    for formation in book.formations:
        at = lib.FORMATION_BASE + formation.index * lib.FORMATION_SIZE
        raw = body[at:at+lib.FORMATION_SIZE]
        if (raw[5] & 63) < 8:
            continue
        co = lib.CATEGORY_BASE + lib.formation_category(body,formation.index)*lib.CATEGORY_SIZE
        roles = body[co:co+lib.CATEGORY_SIZE]
        for link in formation.play_links:
            i = link.play_index
            yield (formation.name,i,book.plays[i].name,raw,roles,*lib.play_chains(body,i))


def fonts(pack):
    from nfl_main_menu_font import FONT_NAMES, parse_font
    from nfl_scene_probe import ResourceRecord
    from nfl_txtr import parse_chunks, decode_chunk
    with OuterImage(pack) as archive:
        data = archive.read_entry(3)
    chunks = parse_chunks(data)
    for slot in (0, 3, 6, 7):
        c = chunks[slot]
        d = decode_chunk(data, c)[0]
        record = ResourceRecord(3, "entry3", len(data), slot, c.offset, c.kind, c.stored_size,
                                c.system_bytes, c.video_bytes, c.compression_magic, c.overlap_scratch_bytes)
        yield parse_font(slot, FONT_NAMES[slot], record, d, look.scenes.digest(d))


def capture(m):
    """Execute font layout, glyph lookup, controller parsing and gradient strips.
    Replace immediate GPU dispatch only. Each draw carries real world XY and UV.
    """
    import unicorn
    m.load_fonts(list(fonts(PACK)))
    batches, strings = [], []
    x = m.x
    state = {}
    def trace(u, va, size, data):
        sp = u.reg_read(x.UC_X86_REG_ESP)
        ecx, edx = u.reg_read(x.UC_X86_REG_ECX), u.reg_read(x.UC_X86_REG_EDX)
        if va == 0xf1c70:
            strings.append((m.read_string(edx), m.get(ecx), m.get(ecx+32)))
        if va == 0x2d2a0:
            matrix = m.get(sp+12)
            state.update(mat=m.floats(matrix, 16) if matrix else None, uv=None,
                         color=m.get(0xbd9398) if m.get(sp+8) == 0xbd9380 else None)
            material = m.get(sp+8)
            texture = m.get(material+48) if m.STACK <= material < m.STACK+0x10000 else 0
            batches.append((texture or material, []))
        if va == 0x2cbe0:
            state["color"] = ecx
        if va == 0x2cb90:
            state["uv"] = m.floats(sp+4, 2)
        if va == 0x2cb50:
            batches[-1][1].append((*m.floats(sp+4, 3), state["color"], state["uv"]))
        if va == 0x2ca70:
            p = m.floats(ecx, 4)
            mat = state["mat"]
            if mat:
                p[3] = 1
                p = [sum(p[j]*mat[j*4+i] for j in range(4)) for i in range(4)]
            batches[-1][1].append((*p[:3], state["color"], state["uv"]))
    for va, code in ((0x2d2a0, "c20c00"), (0x2cb90, "c20800"), (0x2cbe0, "c3"),
                     (0x2ca70, "c3"), (0x2cb50, "c20c00"), (0x2ca00, "c3"), (0xf1c70, "")):
        if code:
            m.uc.mem_write(va, bytes.fromhex(code))
        m.uc.hook_add(unicorn.UC_HOOK_CODE, trace, begin=va, end=va)
    return batches, strings


def xyz(m, x, y, z=680):
    a = m.alloc(64)
    m.uc.mem_write(a, struct.pack("<3f", x, y, z))
    return a


def menu_frame(m, menu):
    frame, parent = m.alloc(128), m.alloc(128)
    m.put(frame, parent)
    m.put(frame+4, 0x1454dd)
    m.put(parent+16, menu+20)
    return frame


if __name__ == "__main__":
    unittest.main()
