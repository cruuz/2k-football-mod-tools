"""Opt-in field art. Execute native USA XBE callbacks, stub only GPU/model
submission and live man lookup. Player coordinates are synthetic.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from b77 import pa2_play_art_draw as art
from mod_editor.core import nfl2k5_field_route_look as look
from mod_editor.core import nfl2k5_play_art_routes as routes
from mod_editor.core import nfl2k5_play_library as lib
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_play_art_routes import retail_book
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes


class Default(unittest.TestCase):
    def test_disabled_does_not_even_parse_or_allocate(self):
        payload = b"no XBE required"
        after, receipt = look.apply(payload)
        self.assertIs(after, payload)
        self.assertEqual(receipt["changed_bytes"], 0)
        self.assertEqual(len(look.code_bytes()), look.CODE_SIZE)
        self.assertLessEqual(look.TEXT_SIZE, 4096)
        self.assertLessEqual(look.CODE_SIZE - look.TEXT_SIZE, 4096)
        self.assertIs(look.apply(payload, enabled=False)[0], payload)


class Bytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = retail_bytes()
        cls.installed, _ = look.apply(cls.raw, enabled=True)

    def test_install_and_foreign_bytes(self):
        self.assertIs(look.apply(self.raw)[0], self.raw)
        self.assertEqual(look.status(self.raw), "retail")
        self.assertTrue(look.verify(self.installed))
        self.assertIs(look.apply(self.installed, enabled=False)[0], self.installed)
        self.assertEqual(look.apply(self.installed, enabled=True)[0], self.installed)
        a, b = XbeImage(self.raw), XbeImage(self.installed)
        growth = sum(s.size for s in b.sections) - sum(s.size for s in a.sections)
        self.assertLessEqual(growth, 32768)
        section = next(s for s in a.sections if s.name == ".text")
        expected = bytearray(a.read(section.start, section.raw_size))
        va = look.allocation(self.installed)["va"]
        for _, pc, _, patch in look.sites(va):
            expected[pc-section.start:pc-section.start+5] = patch
        self.assertEqual(b.read(section.start, section.raw_size), expected)
        for addr in (va, 0x180585, 0x180646, 0x164880):
            bad = bytearray(self.installed)
            bad[b.offset(addr)] ^= 1
            self.assertEqual(look.status(bytes(bad)), "foreign")
            with self.assertRaises(ValueError):
                look.apply(bytes(bad), enabled=True)

    def test_compact_plan_and_helper_integrity(self):
        row = look.allocation(self.installed)
        image = XbeImage(self.installed)
        self.assertIsNotNone(row["table_va"])
        self.assertEqual(look.code_bytes(row["va"], row["data_va"], row["table_va"]),
                         image.read(row["va"], look.CODE_SIZE))
        for va in (row["va"] + look.TEXT_SIZE, row["va"] + look.CODE_SIZE,
                   row["table_va"] + look.TABLE_SIZE - 1):
            damaged = bytearray(self.installed)
            damaged[image.offset(va)] ^= 1
            self.assertEqual(look.status(bytes(damaged)), "foreign")

    def test_audible_call_is_the_only_gap_in_walker_guard(self):
        pc = 0x18194D
        base, _ = routes.apply(self.raw)
        image = XbeImage(base)
        redirected = look._call(pc, 0x1564100)
        panel, _ = look.rdata.apply(base, [("call", pc, image.read(pc, 5), redirected)], "panel")
        installed, _ = look.apply(panel, enabled=True)
        self.assertTrue(look.verify(installed))
        self.assertEqual(XbeImage(installed).read(pc, 5), redirected)
        for i in range(-1, 6):
            old = XbeImage(installed).read(pc+i, 1)
            changed, _ = look.rdata.apply(installed, [
                ("byte", pc+i, old, bytes([old[0] ^ 1]))], "repin")
            self.assertEqual(look.verify(changed), 0 <= i < 5)

    def test_coexists_with_length_owner(self):
        base, _ = routes.apply(self.raw)
        after, _ = look.apply(base, enabled=True)
        self.assertEqual(routes.status(after), "applied")
        self.assertEqual(routes.allocation(base), routes.allocation(after))
        self.assertTrue(look.verify(after))
        self.assertLessEqual(len(after) - len(base), 32768)


class Machine(art.Machine):
    def __init__(self, payload, audit=False):
        super().__init__(payload)
        self.call(0x165760)
        self.uc.mem_write(0xBD9380, XbeImage(payload).read(0x4E60C0, 128))
        self.audit = audit
        self.bound = None
        self.is_bar = False
        self.hook(0x164AC0, self._line)
        self.saved = {}
        self.hits = set()
        self.hook(0x1649E1, self._model_end)
        self.hook(0x164F30, self._model_end)
        self.hook(0x164C00, lambda *_: self._mark(0))
        if audit:
            self.context = look.allocation(payload)["data_va"]
            self.hook(0x181A75, self.before_flush)
            self.hook(0x1819A3, self.before_flush)
            for _, pc, _, _ in look.HOOKS:
                self.hook(pc, self.before)
                self.hook(pc + 5, self.after)

    def hook(self, pc, fn):
        self.uc.hook_add(self.U.UC_HOOK_CODE, fn, begin=pc, end=pc)

    def _ret(self, n):
        # Let 164910 execute its actual pen math up to the model matrix.
        if self.uc.reg_read(self.X.UC_X86_REG_EIP) == 0x164910:
            self._model_start(self.X.UC_X86_REG_EAX)
            return
        super()._ret(n)

    def _model_start(self, reg):
        if self.audit:
            raise AssertionError("retail turn model in field mode")
        self.pen = self.uc.reg_read(reg)
        self.start = struct.unpack("<3f", self.uc.mem_read(self.pen, 12))

    def _model_end(self, uc, pc, *args):
        stop = struct.unpack("<3f", uc.mem_read(self.pen, 12))
        self.prims.append(dict(self._row("curve"), v=[self.start, stop], bar=False,
                               legs=2 if pc == 0x1649E1 else 3))
        uc.reg_write(self.X.UC_X86_REG_EIP, 0x164A86 if pc == 0x1649E1 else 0x164FB4)

    def _mark(self, n):
        if self.uc.reg_read(self.X.UC_X86_REG_EIP) == 0x164E80:
            self._model_start(self.X.UC_X86_REG_ECX)
            return
        if self.audit and self.uc.reg_read(self.X.UC_X86_REG_EIP) == 0x164C00:
            raise AssertionError("retail zone in field mode")
        # pa2 normally skips the entire bar. Execute it, including its strip.
        if self.uc.reg_read(self.X.UC_X86_REG_EIP) != 0x164DD0:
            super()._mark(n)

    def _line(self, uc, pc, *args):
        self.is_bar = self.get(uc.reg_read(self.X.UC_X86_REG_ESP)) == 0x164E6E

    def _begin(self, *args):
        super()._begin(*args)
        self.put(0xA6B2AC, 0xFFFFFFFF)  # 2D324

    def _vertex(self, *args):
        self.cur["diff"].append(self.get(0xA6B2AC))
        super()._vertex(*args)

    def _end(self, *args):
        self.bound = (self.get(0xBD9398), self.get(0xBD93F0), self.get(0xBD93E0))
        if not self.cur["v"]:
            # Native 2C980 does not submit a zero-count batch.
            self.cur = None
        elif self.audit and self.bound[1] != 0x02060203:
            raise AssertionError("field submission without blend")
        elif self.audit and self.bound[2] != 0x204F0008:
            raise AssertionError("field layer can overwrite depth")
        if self.cur and self.cur["color"] == 0xFFFFFFFF:
            self.cur["color"] = self.cur["diff"][0]
        super()._end(*args)

    def _row(self, kind):
        return dict(super()._row(kind), bar=self.is_bar, diff=[], color=self.get(0xBD9398))

    def snapshot(self):
        regs = "EAX EBX ECX EDX ESI EDI EBP ESP EFLAGS MXCSR FPCW FPSW FPTAG".split()
        regs += [f"{prefix}{i}" for prefix in ("XMM", "FP") for i in range(8)]
        return dict(material=self.get(0xBD9398), blend=self.get(0xBD93F0), mask=self.get(0xBD93E0), **{
            r: self.uc.reg_read(getattr(self.X, "UC_X86_REG_" + r)) for r in regs})

    def before(self, uc, pc, *args):
        self.bound = None
        state = self.snapshot()
        state["ESP"] += {0x165A8B: 8, 0x180711: 8, 0x180751: 8,
                         0x180793: 12, 0x1807D3: 12, 0x182672: 4}.get(pc, 0)
        self.saved[pc + 5] = state
        self.hits.add(pc)

    def before_flush(self, uc, pc, *args):
        # Compare the chain wrapper against the actual 181940 return
        # state. The native walker itself changes flags and volatile GPRs.
        if 0x182677 in self.saved and not self.get(0xBDFC44):
            state = self.snapshot()
            state["ESP"] = self.saved[0x182677]["ESP"]
            self.saved[0x182677] = state
            self.bound = None

    def after(self, uc, pc, *args):
        # The arrow, dry-run and bar gates can jump straight to the epilogue.
        # In particular 164DE3 skips the CALL at 164E69 on a direct snap.
        if pc in (0x18064B, 0x164BF6, 0x164E6E) and pc not in self.saved:
            return
        if pc == 0x182677 and self.get(self.context):
            raise AssertionError("leaked path pointer")
        expected = self.saved.pop(pc)
        if self.bound and self.bound != (expected["material"], expected["blend"], expected["mask"]):
            raise AssertionError("material was not rebound")
        differences = {r: (expected[r], v) for r, v in self.snapshot().items() if expected[r] != v}
        if differences:
            raise AssertionError((hex(pc), differences))

    def point(self, x, z, y=0):
        at = self.alloc(16)
        self.uc.mem_write(at, struct.pack("<4f", x, y, z, 1))
        return at

    def play(self, body, index):
        flags, chains = lib.play_chains(body, index)
        play = self.alloc(0x100)
        self.put(play + 4, flags)
        for i, (desc, nodes) in enumerate(chains):
            data = self.alloc(8 * len(nodes) + 8)
            self.uc.mem_write(data, b"".join(nodes))
            self.put(play + 8 + i * 8, desc)
            self.put(play + 12 + i * 8, data)
        return play

    def world(self, body, fi, pi, *, flip=0, sign=1, shift=0, override=None):
        self.prims = []
        defense = fi == 24
        form = self.alloc(0x100)
        offset = lib.FORMATION_BASE + fi * lib.FORMATION_SIZE
        self.uc.mem_write(form, body[offset:offset + lib.FORMATION_SIZE])
        self.put(form, art._name(self, body, offset))
        cat = self.alloc(32)
        offset = lib.CATEGORY_BASE + lib.formation_category(body, fi) * lib.CATEGORY_SIZE
        self.uc.mem_write(cat, body[offset:offset + lib.CATEGORY_SIZE])
        play = self.play(body, pi)
        front = self.play(body, 0) if defense else play
        alternate = self.play(body, override) if override is not None else None
        self.call(0x1807F0, (self.point(100, -300), sign, 0), ecx=int(not defense), edx=flip)
        for i, slot in enumerate(lib.formation_record(body, fi).slots):
            x = slot.x[0] * (-1 if flip else 1) + (shift if i == 7 else 0)
            pos = self.point(100 + sign * x, -300 + sign * slot.z[0])
            which = front if i < 4 else play
            chain = (alternate if i == 7 and alternate else which) + 8 + 8 * i
            self.call(0x182480, (0, cat, form, chain, pos), ecx=i, edx=which)
            if (self.uc.reg_read(self.X.UC_X86_REG_ESP) != art.STACK + 0x30000 or
                    self.uc.reg_read(self.X.UC_X86_REG_EIP) != art.STOP or self.saved):
                raise AssertionError(f"slot {i} did not return cleanly")
        return self.prims


def middle(a, b):
    return tuple((x + y) / 2 for x, y in zip(a, b))


# The layers of a line and the four strips of its head, in drawing order.
SHADE, SHADE_OUT = 0xF4090B10, 0x02090B10
GLOW, GLOW_OUT = 0x84FFD600, 0x02FFD600
EDGE, QUIET, SILVER = 0xE6090B10, 0xB4CCD4DC, 0xFFB2C2CE
GOLD, CORE = 0xFFFFF678, 0xFFFFFFE2
POINT = 1.9  # centimetres for one call screen unit without a camera
HEAD = math.degrees(math.atan2(256, 306))  # half the call screen's angle


def lines(ps):
    """Each line as slot, main route, middle band, all its layers, head."""
    rows, heads, i = [], [], 0
    while i < len(ps):
        head = ps[i:i + 4]
        if [len(p["v"]) for p in head] == [6] * 4 and head[0]["diff"] == [EDGE] * 6 == head[2]["diff"]:
            heads.append(head)
            i += 4
            continue
        first, d = i, ps[i]["diff"]
        hero = d[:2] == [GLOW, GLOW_OUT]
        i += 2 * hero
        if i + 2 < len(ps) and ps[i]["diff"][:2] == [SHADE, SHADE_OUT]:
            assert ps[i + 1]["diff"][:2] == [SHADE, SHADE_OUT]
            band = ps[i + 2]
            i += 3 + hero
            rows.append(dict(slot=band["slot"], hero=hero, head=None, band=band, layers=ps[first:i]))
        else:
            i += 1  # block, zone area
    # Heads can follow after all lines. Each belongs to the line that
    # ends inside it, 0.6 of its size behind the point.
    for head in heads:
        tip = head[3]["v"][3]
        back = [a + (b - a) * .6 / .306 for a, b in zip(tip, middle(head[3]["v"][1], head[3]["v"][5]))]
        row = min((r for r in rows if r["band"] and not r["head"]), default=None,
                  key=lambda r: math.dist(middle(*r["band"]["v"][-2:]), back))
        if row is None:
            rows.append(row := dict(slot=head[0]["slot"], hero=False, band=None, layers=[]))
        row.update(head=head, apex=head[3]["v"][3])
    return rows


@unittest.skipUnless(HAVE_UC, "Unicorn optional")
class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = retail_bytes()
        cls.book = retail_book("CHI")
        cls.patched = look.apply(cls.raw, enabled=True)[0]

    def test_native_material_commands_and_empty_rebind(self):
        m = Machine(self.patched)
        context = m.alloc(0x400)
        stream = m.alloc(0x400)
        m.put(context + 12, stream)
        m.put(0xA6B274, context)
        m.put(0xA6B294, 6)
        for enabled in (0, 1, 0):
            m.put(0xBD93F0, 0x02060201 | (enabled << 1))
            pc = m.get(context + 12)
            m.call(0x2C8A0, ecx=0xBD93F0, edx=context)
            self.assertEqual(struct.unpack("<4I", m.uc.mem_read(pc, 16)), (0x40300, 1, 0x40304, enabled))
            if enabled:
                self.assertEqual(struct.unpack("<5I", m.uc.mem_read(pc + 28, 20)),
                                 (0x100344, 0x302, 0x303, 0, 0x8006))
        end = m.get(context + 12)
        m.call(0x2C940)
        m.call(0x2C980)
        self.assertEqual(m.get(context + 12), end)

    def test_native_depth_write_off_and_rebound(self):
        m = Machine(self.patched)
        context, stream = m.alloc(0x400), m.alloc(0x80)
        m.put(context + 12, stream)
        state = 0xBD93E0
        m.uc.mem_write(context + 0x20, bytes(m.uc.mem_read(state, 16)))
        self.assertEqual(m.get(state), 0x205F0008)
        for depth_write in (0, 1):
            m.put(state, 0x204F0008 | (depth_write << 20))
            pc = m.get(context + 12)
            m.call(0x2FC80, (0,), ecx=context, edx=state)
            # This is one incrementing method packet, 0358 color
            # mask and 035C depth mask. No change to depth comparison.
            self.assertEqual(m.get(context + 12), pc+12)
            self.assertEqual(struct.unpack("<3I", m.uc.mem_read(pc, 12)),
                             (0x80358, 0x01010101, depth_write))
            m.put(context + 0x20, m.get(state))

    def test_diagrams(self):
        for fi, pi in ((23, 149), (23, 60), (24, 12)):
            for flip in (0, 1):
                a = art.draw(self.raw, self.book, fi, pi, flip=flip)
                b = art.draw(self.patched, self.book, fi, pi, flip=flip)
                self.assertEqual(a, b)
                self.assertTrue(a["prims"])

    def test_world_endpoints_and_state(self):
        before, after = Machine(self.raw), Machine(self.patched, audit=True)
        for fi, pi in ((23, 149), (23, 60), (24, 12), (34, 228)):
            for flip, sign, shift in ((0, 1, 0), (1, -1, 37)):
                with self.subTest(play=pi, flip=flip):
                    opts = dict(flip=flip, sign=sign, shift=shift)
                    a = before.world(self.book[32:], fi, pi, **opts)
                    b = after.world(self.book[32:], fi, pi, **opts)
                    self.assertLessEqual(sum(len(p["v"]) for p in b), 2500)
                    self.assertTrue(all(p["kind"] == 6 and not p["shadow"] for p in b))
                    self.assertEqual({v[1] for p in b for v in p["v"]}, {6.0})
                    colors = {p["color"] for p in b}
                    if pi in (149, 60):
                        self.assertIn(0xFFFFF678, colors)
                        self.assertIn(QUIET, colors)
                    if pi == 12:
                        self.assertTrue({0xFFFF9686, 0xFFFFFFFF, 0x50B278FF, 0x504096FF, 0x5048D68C} <= colors)
                    for slot in range(11):
                        old = [p for p in a if p["slot"] == slot and not p["shadow"]]
                        new = [p for p in b if p["slot"] == slot]
                        if not old:
                            self.assertFalse(new)
                            continue
                        if any(p["kind"] == "mark" for p in old):
                            self.assertEqual(pi, 12)
                            fill, rim, *_ = new
                            self.assertEqual((len(fill["v"]), len(rim["v"])), (24, 50))
                            x, y, z = old[-1]["v"][0]
                            self.assertLess(math.dist(middle(fill["v"][0], fill["v"][-1]), (x, 6, z)), .001)
                            self.assertEqual(rim["v"][:2], rim["v"][-2:])
                            self.assertEqual(set(rim["diff"][1::2]), {rim["diff"][0] & 0xFFFFFF | 0x02000000})
                            # The fading side lies outside.
                            for near, far in zip(rim["v"][::2], rim["v"][1::2]):
                                self.assertGreater(math.dist(far, (x, 6, z)), math.dist(near, (x, 6, z)))
                        # Native legs, destination first in each strip.
                        segments = []
                        for p in old:
                            v = p["v"]
                            if p["kind"] == "curve":
                                segments.extend([(*v, False)] * p["legs"])
                            if len(v) == 4 and math.dist(middle(v[0], v[3]), v[2]) > .01:
                                segments.append((middle(*v[2:]), middle(*v[:2]), p["bar"]))
                        drawn = [(r["band"]["v"], r) for r in lines(new) if r["band"]]
                        drawn += [(p["v"], None) for p in new if p["color"] == QUIET]
                        ends = []
                        for v, row in drawn:
                            first, last = middle(*v[:2]), middle(*v[-2:])
                            if row and row["head"]:
                                last = row["apex"]
                            ends.append((first, last))
                        stops = []
                        while segments:
                            start, stop, bar = segments.pop(0)
                            if bar:
                                # Retail bar, same centre, a little shorter.
                                hit = [e for e in ends if math.dist(middle(*e), (middle(start, stop)[0], 6, middle(start, stop)[2])) < .01
                                       and abs(math.dist(*e) - 100.584) < .02]
                                self.assertTrue(hit)
                                ends.remove(hit[0])
                                continue
                            hit = [e for e in ends if math.dist(e[0], (start[0], 6, start[2])) < 5]
                            self.assertTrue(hit, (slot, start, ends))
                            while math.dist(hit[0][1], (stop[0], 6, stop[2])) > .01:
                                self.assertTrue(segments, (slot, hit[0], stop))
                                start, stop, bar = segments.pop(0)
                            ends.remove(hit[0])
                            stops.append(hit[0][1])
                        # A man pulling to a block ends in a quiet bar.
                        self.assertFalse([e for e in ends if min(math.dist(middle(*e), t) for t in stops) > .01])
        self.assertTrue({0x182672, 0x180585, 0x164E69, 0x180646, 0x180C9F} <= after.hits)

    def test_rounded_ribbons_halo_and_arrow(self):
        m = Machine(self.patched, audit=True)
        for fi, pi, light, half in ((23, 149, GOLD, 3.3), (23, 60, GOLD, 3.3), (24, 12, 0xFFFF9686, 3.1)):
            for flip in (0, 1):
                ps = m.world(self.book[32:], fi, pi, flip=flip)
                rows = lines(ps)
                row = next(r for r in rows if r["band"] and r["band"]["color"] == light)
                band = row["band"]["v"]
                # Only the featured route of the offense glows.
                self.assertEqual([r["hero"] for r in rows if r["hero"]], [True] * (fi == 23))
                self.assertEqual(row["hero"], fi == 23)
                for p in row["layers"]:
                    self.assertEqual(len(p["v"]), len(band))
                    for k, (a, b) in enumerate(zip(p["v"][::2], p["v"][1::2])):
                        # All layers share one rounded centre line.
                        c = middle(*band[2 * k:2 * k + 2])
                        self.assertLess(math.dist(a, c), math.dist(b, c) + .001)
                        self.assertLess(abs((a[0]-c[0]) * (b[2]-c[2]) - (a[2]-c[2]) * (b[0]-c[0])), .1)
                # Same width everywhere except the rounded start.
                for a, b in zip(band[2::2], band[3::2]):
                    self.assertAlmostEqual(math.dist(a, b), 2 * half * POINT, delta=.02)
                self.assertLess(math.dist(*band[:2]), half * POINT)
                if fi == 23:
                    core = row["layers"][-1]
                    self.assertEqual(set(core["diff"]), {CORE})
                    self.assertAlmostEqual(math.dist(*core["v"][2:4]), 2 * .3 * half * POINT, delta=.02)
                self.check_head(row, lambda p: p[::2])
                self.assertFalse(any(p["color"] == 0x80000000 for p in ps))

    def check_head(self, row, project, delta=.01):
        """The call screen's chevron, pointing along the last part of the line."""
        inner, wing, notch, tip, inner2, wing2 = [project(p) for p in row["head"][3]["v"]]
        back = middle(wing, wing2)
        self.assertLess(math.dist(project(row["apex"]), tip), .001)
        forward = [a - b for a, b in zip(tip, back)]
        length = math.hypot(*forward)
        for side in (wing, wing2):
            v = [a - b for a, b in zip(side, tip)]
            angle = math.degrees(math.acos(-sum(a*b for a, b in zip(v, forward)) / length / math.hypot(*v)))
            self.assertAlmostEqual(angle, HEAD, delta=delta)
        # Arm thickness, notch and inner wing in the same proportion.
        self.assertAlmostEqual(math.dist(tip, notch) / length, 207 / 306, delta=.05 if delta > .1 else .001)
        self.assertAlmostEqual(math.dist(inner, inner2) / math.dist(wing, wing2), 174 / 256, delta=.03 if delta > .1 else .001)
        if row["band"]:
            v = row["band"]["v"]
            a, b = (middle(project(v[i]), project(v[i + 1])) for i in (-4, -2))
            d = [y - x for x, y in zip(a, b)]
            cos = sum(x*y for x, y in zip(d, forward)) / length / math.hypot(*d)
            self.assertGreater(cos, math.cos(math.radians(5 if delta > .1 else .5)))
        return math.dist(wing, wing2)

    def test_club_lookup_and_privacy(self):
        # One palette with the call screen, read from its source.
        source = (ROOT / "tools/playcall_look/diagram.c").read_text()
        source = source[source.index("clubs[]={"):]
        palette = [tuple(int(x, 16) for x in re.findall("0x(ff[0-9a-f]{6})", row))
                   for row in source[:source.index("};")].splitlines()[1:]]
        self.assertEqual(len(palette), 33)
        for base in (self.raw, routes.apply(self.raw)[0]):
            m = Machine(look.apply(base, enabled=True)[0], audit=True)
            code = m.alloc(16)
            for body, team, i in ((0xE5FC20, 0xB30864, 21), (0xE5FC60, 0xB30A58, 37)):
                m.put(0xE60280, body)
                m.put(team+0x10C, code)
                m.uc.mem_write(code, str(i).encode("utf-16-le"))
                for kind in (0, 4, 1):
                    m.put(team+0x128, kind)
                    rows = m.world(self.book[32:], 23, 149)
                    light, mid, dark = palette[32 if kind == 1 else min(i, 31)]
                    self.assertIn([dark, mid, mid, light, dark, mid], [r["diff"] for r in rows])
            for fi, pi in ((23, 149), (24, 12)):
                m.put(0xE5FE88, 1)
                for side in (1, 2, 0):
                    m.put(0xE5FE88+7*28, side)
                    self.assertEqual(bool(m.world(self.book[32:], fi, pi)), side != 2)

    def test_model_pen_and_shadow(self):
        m = Machine(self.patched, audit=True)
        for direction in (1, -1):
            m.put(0xBDFBE0, direction)
            for shadow in (0, 1):
                m.put(0xBDFC18, shadow)
                for pc in (0x180720, 0x180760, 0x1807A0):
                    for side in (1, -1):
                        m.prims = []
                        p, q = m.point(20, 70), m.point(0, 0)
                        arg = struct.unpack("<I", struct.pack("<f", float(side)))[0]
                        m.call(pc, (p, q, arg))
                        x, _, z = struct.unpack("<3f", m.uc.mem_read(p, 12))
                        if pc == 0x180720:
                            self.assertAlmostEqual(x, 20 - 335.28*side, places=3)
                            self.assertAlmostEqual(z, 70 - 30.48*direction, places=3)
                        else:
                            self.assertAlmostEqual(x, 20 + 121.92*side*direction, places=3)
                            self.assertEqual(z, 70)
                        if shadow:
                            self.assertFalse(m.prims)
                        else:
                            self.assertTrue(all(row["kind"] == 6 for row in m.prims))
                            self.assertLess(math.dist(middle(*m.prims[2]["v"][:2]), (20, 6, 70)), 5)

    def test_sweep_pen_matches_retail(self):
        old, new = Machine(self.raw), Machine(self.patched, audit=True)
        for direction in (1, -1):
            for side in (1, -1):
                pens = []
                for m in (old, new):
                    m.put(0xBDFC14, 1)
                    m.put(0xBDFBE0, direction)
                    p, q = m.point(100, 270), m.point(0, 0)
                    m.call(0x1806D0, (q, side*400, 0), ecx=p)
                    pens.append([struct.unpack("<4f", m.uc.mem_read(at, 16)) for at in (p, q)])
                for a, b in zip(*pens):
                    self.assertLess(math.dist(a, b), .001)
        self.assertIn(0x180711, new.hits)

    def test_dashes_and_nonempty_fpu(self):
        for diagram in (0, 1):
            results = []
            for payload in (self.raw, self.patched):
                m = Machine(payload, audit=not diagram and payload is self.patched)
                m.put(0xBDFBE4, diagram)
                m.put(0xBDFC14, 1)
                m.put(0xBD9398, 0xFFEEEEEE)
                stub = m.alloc(16)
                m.uc.mem_write(stub, b"\xd9\xe8\xc3")  # fld1, ret
                m.call(stub)
                m.call(0x165820, ecx=m.point(40, 340), edx=m.point(-120, -500))
                results.append(m.prims)
            a, b = results
            self.assertGreater(len(a), 5)
            if diagram:
                self.assertEqual(a, b)
            else:
                self.assertIn(0x165A8B, m.hits)
                self.assertEqual(len(b), len(a)*3)
                for u, v in zip(a, b[2::3]):
                    for i, j, gap in ((0, 0, 5), (2, 4, .001)):
                        x, _, z = middle(*u["v"][i:i+2])
                        self.assertLess(math.dist((x, 6, z), middle(*v["v"][j:j+2])), gap)
                    self.assertAlmostEqual(math.dist(*v["v"][2:4]), 2 * 2.9 * POINT, delta=.02)

    def test_player_chain_override_is_live(self):
        m = Machine(self.patched, audit=True)
        def sample(override):
            rows = m.world(self.book[32:], 23, 149, override=override)
            return [[p["v"] for p in rows if p["slot"] == i] for i in range(11)]
        normal = sample(None)
        changed = sample(126)
        self.assertEqual([i for i in range(11) if normal[i] != changed[i]], [7])
        self.assertEqual(sample(None), normal)

    def test_foreground_upright_during_play_art(self):
        # artnew5, pre-snap at the right hash. The two foreground
        # calls first write depth, then draw the same post at alpha 64.
        m = Machine(self.patched)
        camera, model = m.alloc(0x200), m.alloc(0x100)
        normal, depth, translucent = (m.alloc(64) for _ in range(3))
        for i, obj in enumerate((normal, depth, translucent)):
            m.put(0xB664A4 + i*4, obj)
        m.put(0xB66494, 1)
        draws = []
        def stub(value):
            def invoke(*_):
                m.uc.reg_write(m.X.UC_X86_REG_EAX, value)
                m._ret(0)
            return invoke
        def submit(*_):
            draws.append(m.uc.reg_read(m.X.UC_X86_REG_ECX))
            m._ret(0)
        m.hook(0x2ADB0, stub(camera))
        m.hook(0x21960, stub(model))
        m.hook(0x215A0, stub(1))
        m.hook(0x21860, submit)
        def run(phase, offense, defense, eye=6032.109375, post=5486.4):
            draws.clear()
            m.uc.mem_write(camera + 128, struct.pack("<3f", 281.94, 1517.34875, eye))
            m.uc.mem_write(model + 56, struct.pack("<f", post))
            m.put(0xE602B8, phase)
            m.put(0xE60264, offense)
            m.put(0xE60260, defense)
            m.call(0x985B0)
            self.assertEqual(m.uc.reg_read(m.X.UC_X86_REG_ESP), art.STACK + 0x30000)
            return list(draws)
        self.assertEqual(run(12, 1, 0), [], "foreground goalpost covers play art")
        self.assertEqual(run(13, 0, 1, -6032, -5486.4), [])
        self.assertEqual(run(12, 0, 0), [depth, translucent])
        self.assertEqual(run(14, 1, 0), [depth, translucent])
        self.assertEqual(run(12, 1, 0, 4600), [normal])
        self.assertEqual(run(12, 1, 0, post=-5486.4), [normal])

    def test_doubled_points_and_reversals(self):
        m = Machine(self.patched)
        m.put(0xBDFC14, 1)
        m.put(0xBD9400, 1)
        m.put(0xBD9398, 0xFF900000)
        # Substitute just the play walker. Feed absolute endpoints through
        # the native pen update and let the installed chain flush normally.
        pen = m.point(100, 320)
        code = bytearray(b"\xbe" + struct.pack("<I", pen))
        for z in (320, 500, 500, 320, 320):
            code += b"\x6a\x00\x68" + struct.pack("<f", z) + b"\x68" + struct.pack("<f", 100)
            code += bytes.fromhex("31c04089c189c2")  # eax = ecx = edx = 1
            code += b"\xe8" + struct.pack("<i", 0x180410 - (0x181940 + len(code) + 5))
        m.uc.mem_write(0x181940, bytes(code) + b"\xc2\x04\0")
        m.uc.mem_write(0x182677, b"\xc3")
        m.call(m.get(0x182673) + 0x182677, (pen,))
        self.assertEqual(len(m.prims), 6)
        for strip in m.prims:
            self.assertGreater(len(strip["v"]), 14)
            for x, y, z in strip["v"]:
                self.assertEqual(y, 6)
                self.assertLessEqual(math.hypot(x - 100, z - min(500, max(z, 320))), 91.44)

    def test_arrow_keeps_endpoint_and_facing(self):
        for image in (self.raw, self.patched):
            m = Machine(image, audit=image is self.patched)
            m.put(0xBDFC14, 1)
            m.put(0xBD9400, 1)
            m.put(0xBD9398, 0xFF900000)
            m.call(0x180610, (m.point(75, 230, 20), m.point(75, 10, 20)), eax=1)
            if image is self.raw:
                left, tip, center, right = m.prims[-1]["v"]
                self.assertLess(math.dist(middle(left, right), center), .001)
            else:
                row, = lines(m.prims)
                self.check_head(row, lambda p: p[::2])
                self.assertLess(math.dist(row["apex"], (75, 6, 230)), .001)
                self.assertGreater(row["apex"][2], row["head"][3]["v"][2][2])
                continue
            self.assertEqual(center, (75, 20, 230))
            self.assertAlmostEqual(tip[0], 75, delta=.02)
            self.assertAlmostEqual(tip[2] - 230, 120, delta=.02)

    # Composite from the zoomed-out pre-snap command packet at 031A9944.
    WIDE = (441.40741, 0., 0., 0., -130.24503, -512.46851, -6072083.5, -.36179173,
            -335.61322, -58.56006, -15646445., -.93225896,
            2083331.625, 1117515.25, 102004744192., 6132.72754)
    CLOSE = (404.65869, 0., 0., 0., -133.25171, -477.66245, -6212256.5, -.37014362,
             -334.43085, -68.02803, -15591322., -.92897457,
             1540128.125, 639715.375, 76197314560., 4595.0488)

    @staticmethod
    def pixels(m, matrix):
        m.put(0xA6AFB4, 0xA6AFC0)
        m.uc.mem_write(0xA6B0B0, struct.pack("<16f", *matrix))

        def project(p):
            q = [sum(a*b for a, b in zip((*p, 1), matrix[i::4])) for i in range(4)]
            return q[0]*1706/(720*q[3]), q[1]*2/q[3]
        return project

    def test_chevron_matches_call_screen_in_the_picture(self):
        """The camera is flat. The head must still have the call screen's angle."""
        m = Machine(self.patched, audit=True)
        m.put(0xBDFC14, 1)
        # A man in the wide view is about 35 pixels wide and 55 tall.
        for featured in (0, 1):
            m.put(0xBD9400, featured)
            m.put(0xBD9398, 0xFF900000 if featured else 0xFFEEEEEE)
            for turn in range(0, 360, 15):
                last = None
                for step in range(0, 41, 4):
                    f = step / 40
                    project = self.pixels(m, [a+f*(b-a) for a, b in zip(self.WIDE, self.CLOSE)])
                    m.prims.clear()
                    x, z = 400 * math.cos(math.radians(turn)), 400 * math.sin(math.radians(turn))
                    m.call(0x180610, (m.point(516 + x, 3100 + z), m.point(516, 3100)), eax=1)
                    row, = lines(m.prims)
                    span = self.check_head(row, project, delta=3)
                    self.assertTrue(24 < span < 60, span)
                    if not step:
                        self.assertLess(span, 36)
                    if last is not None:
                        self.assertTrue(-.5 < span - last < 6, span - last)
                    last = span

    def test_tip_responds_to_player_official_and_button(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        m.put(0xE60280, 0xE5FC60)

        def apex(slot):
            m.uc.mem_write(m.context, bytes(2048))
            rows = lines(m.world(self.book[32:], 23, 149, sign=-1))
            return next(r["apex"] for r in rows if r["slot"] == slot and r["head"])

        moved = 0
        for slot in (6, 7, 9):
            rest = apex(slot)
            for actor in (2, 26, 18):
                pos = 0xC62FD0 + 192*actor
                m.uc.mem_write(pos, struct.pack("<4f", rest[0], 95, rest[2] + 20, 1))
                delta = math.dist(apex(slot), rest)
                self.assertLessEqual(delta, 3 * 91.44)
                moved += delta > 10
                m.uc.mem_write(pos, bytes(16))
                self.assertEqual(apex(slot), rest)
        self.assertGreaterEqual(moved, 6)

    def test_camera_active_protection_and_halo(self):
        m = Machine(self.patched, audit=True)
        project = self.pixels(m, self.WIDE)
        ps = m.world(self.book[32:], 23, 149)
        caps = [p for p in ps if p["color"] == QUIET]
        self.assertTrue(caps)
        for stem, bar in zip(caps[::2], caps[1::2]):
            start, stop = middle(*stem["v"][:2]), middle(*stem["v"][2:])
            if stem["slot"] in range(1, 6):
                self.assertAlmostEqual(math.dist(start, stop), .6*91.44, delta=.01)
            center = middle(middle(*bar["v"][:2]), middle(*bar["v"][2:]))
            self.assertLess(math.dist(stop, center), .001)
        rows = lines(ps)
        self.assertEqual(sum(r["hero"] for r in rows), 1)
        self.assertGreaterEqual(len(rows), 4)
        for r in rows:
            self.assertTrue(r["head"])
            # Pictured width is constant along the whole line, in every
            # direction, up to the slow change with distance.
            v = [project(p) for p in r["band"]["v"]]
            widths = []
            for k in range(2, len(v) - 2, 2):
                a, b, c, d = v[k:k + 4]
                along = [q - p for p, q in zip(middle(a, b), middle(c, d))]
                if math.hypot(*along) > 2:
                    widths.append(abs((b[0]-a[0])*along[1] - (b[1]-a[1])*along[0]) / math.hypot(*along))
            self.assertGreater(min(widths), 4)
            self.assertLess(max(widths), 10)
            self.assertLess(max(widths) / min(widths), 1.35)

    def test_downfield_run_endpoint_wins(self):
        class RecordedRun(Machine):
            def play(self, body, index):
                p = super().play(body, index)
                # Replace only the last run node's depth and lateral
                # operands, keeping the actual assigned hole.
                node = self.get(p + 12 + 10 * 8) + 16
                self.uc.mem_write(node + 6, bytes((64 + 42, 128 - 9)))
                return p

        m = RecordedRun(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        for sign in (1, -1):
            ps = m.world(self.book[32:], 23, 60, sign=sign)
            route = next(r for r in lines(ps) if r["slot"] == 10)
            slot = lib.formation_record(self.book[32:], 23).slots[10]
            start = (100 + sign * slot.x[0], 6, -300 + sign * slot.z[0])
            self.assertTrue(30 < math.dist(start, middle(*route["band"]["v"][2:4])) < 80)
            apex = route["apex"]
            self.assertAlmostEqual((apex[2] - start[2]) * sign, 42 * 30.48, delta=.01)
            self.assertAlmostEqual((apex[0] - start[0]) * sign, -9 * 30.48, delta=.01)

    def test_run_lane_and_stalks(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        # Hole 8, negative lateral operand. Bit 1 mirrors the assignment.
        for sign in (-1, 1):
            for flip in (0, 2):
                ps = m.world(self.book[32:], 23, 60, flip=flip, sign=sign)
                apex, = [r["apex"] for r in lines(ps)]
                self.assertAlmostEqual((apex[2] + 300) * sign / 91.44, 4.95, places=3)
                self.assertGreater((apex[0] - 100) * sign * (flip - 1), 4 * 91.44)
                stubs = [p for p in ps if p["color"] == QUIET and len(p["v"]) == 4][::2]
                self.assertGreaterEqual(len(stubs), 6)
                self.assertEqual(len(stubs), len({p["slot"] for p in stubs}))
                for p in stubs:
                    v = p["v"]
                    self.assertLessEqual(math.dist(middle(*v[:2]), middle(*v[2:])), 91.441)
                    self.assertEqual(set(p["diff"]), {QUIET})

    def test_pullers_turn_and_kneel_has_no_forward_lane(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        ps = m.world(retail_book("DAL")[32:], 0, 59)
        pulls = [p for p in ps if p["color"] == QUIET and len(p["v"]) > 4]
        self.assertEqual([p["slot"] for p in pulls], [2, 5])
        for p in pulls:
            v = p["v"]
            self.assertGreater(abs(middle(*v[:2])[0] - middle(*v[-2:])[0]), 6 * 91.44)
        ps = m.world(retail_book("PHI")[32:], 31, 236)
        self.assertEqual({p["color"] for p in ps}, {QUIET})

    def test_mesh_returns_and_final_layer(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        ps = m.world(retail_book("PHI")[32:], 7, 110)
        heads = [r["slot"] for r in lines(ps) if r["head"]]
        # Slots 7 and 10 have no retail tip. Slot 8 is primary.
        self.assertEqual(heads, [6, 7, 9, 10, 8])
        self.assertTrue(lines(ps)[-1]["hero"])
        # No line crosses a head: all heads follow, the primary's last.
        self.assertEqual(ps.index(lines(ps)[0]["head"][0]), len(ps) - 20)
        self.assertIs(ps[-1], lines(ps)[-1]["head"][3])
        self.assertLessEqual(sum(len(p["v"]) for p in ps), 640)
        for p in ps:
            self.assertTrue(all(math.isfinite(q) for v in p["v"] for q in v))

    def test_outside_vertical_uses_active_record(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        ps = m.world(retail_book("DEN")[32:], 22, 163)
        hero = next(r for r in lines(ps) if r["slot"] == 7)
        slot = lib.formation_record(retail_book("DEN")[32:], 22).slots[7]
        start = (100 + slot.x[0], 6, -300 + slot.z[0])
        self.assertTrue(30 < math.dist(start, middle(*hero["band"]["v"][2:4])) < 80)
        apex = hero["apex"]
        self.assertAlmostEqual(apex[2] - start[2], 45 * 30.48, delta=.01)

    def test_through_hole_both_sides(self):
        m = Machine(self.patched, audit=True)
        body = retail_book("ARZ")[32:]
        for camera in (self.WIDE, self.CLOSE):
            self.pixels(m, camera)
            for pi in (58, 181):
                for flip in (0, 2):
                    ps = m.world(body, 0, pi, sign=-1, flip=flip)
                    hero = next(r for r in lines(ps) if r["slot"] == 10)
                    stem = hero["band"]["v"]
                    exit_x = middle(*stem[-4:-2])[0] - 100
                    x, _, z = hero["apex"]
                    self.assertGreaterEqual((x - 100 - exit_x) * math.copysign(1, exit_x), -.01)
                    self.assertTrue(4 <= (-300-z)/91.44 <= 7)

    def test_short_run_records_and_direct_snaps(self):
        m = Machine(self.patched, audit=True)
        for team, fi, pi, budget in (("TB", 3, 212, None), ("BUF", 22, 213, 520),
                                     ("TEN", 36, 239, 240), ("TEN", 37, 237, 240)):
            for camera in (self.WIDE, self.CLOSE):
                self.pixels(m, camera)
                ps = m.world(retail_book(team)[32:], fi, pi, sign=-1)
                apex = next(r["apex"] for r in lines(ps) if r["hero"])
                self.assertTrue(4 <= (-300-apex[2])/91.44 <= 7, (team, fi, pi, apex))
                if budget:
                    self.assertLessEqual(sum(len(p["v"]) for p in ps), budget)

    def test_trips_and_bubble(self):
        m = Machine(self.patched, audit=True)
        body = retail_book("MIN")[32:]
        for camera in (self.WIDE, self.CLOSE):
            project = self.pixels(m, camera)
            for fi, pi in ((6, 143), (8, 101)):
                ps = m.world(body, fi, pi, sign=-1)
                tips = []
                for row in lines(ps):
                    if not row["head"]:
                        continue
                    apex = row["apex"]
                    for other in tips:
                        self.assertGreaterEqual(math.dist(apex, other), 1.2*91.44)
                    tips.append(apex)
                self.assertEqual(len(tips), 5)
            route = next(r for r in lines(ps) if r["slot"] == 8)
            self.assertTrue(24 < self.check_head(route, project, delta=2.5) < 60)
            self.assertGreater(route["apex"][2], -300 + 91.44)
            # Behind the line from the first bend to the point.
            band = route["band"]["v"]
            self.assertTrue(all(middle(*band[k:k + 2])[2] > -300 for k in range(4, len(band), 2)))

    def test_deep_assignments_and_stop_cost(self):
        m = Machine(self.patched, audit=True)
        self.pixels(m, self.WIDE)
        for team, fi, pi, slots in (("DAL", 30, 250, (6, 7, 9)), ("DEN", 22, 163, (6, 9, 10))):
            body = retail_book(team)[32:]
            ps = m.world(body, fi, pi, sign=-1)
            for slot in slots:
                apex = next(r["apex"] for r in lines(ps) if r["slot"] == slot)
                depth = (-300 - apex[2])/91.44
                self.assertTrue(15 < depth <= 22.001, (team, slot, depth))
                if team == "DAL":
                    self.assertAlmostEqual(depth - lib.formation_record(body, fi).slots[slot].z[0]/91.44,
                                           20, delta=.001)
        ps = m.world(retail_book("SF")[32:], 21, 166)
        self.assertEqual(sum(bool(r["head"]) for r in lines(ps)), 5)
        self.assertLessEqual(sum(len(p["v"]) for p in ps), 900)

    def test_live_man_target_moves(self):
        m = Machine(self.patched, audit=True)
        player = m.alloc(64)
        matrix = m.alloc(64)
        m.put(player + 0x18, matrix)

        def lookup(*args):
            m.uc.reg_write(m.X.UC_X86_REG_EAX, player)
            m._ret(0)

        m.hook(0x1894F0, lookup)
        m.hook(0x1A0200, lookup)
        m.put(0xBD9398, 0xFFC04040)
        for x in (300, -150):
            m.uc.mem_write(matrix + 0x30, struct.pack("<4f", x, 0, -120, 1))
            m.call(0x180CB0, (0,), ecx=m.point(30, 560, 19), edx=m.point(0, 0))
            line = m.prims[-1]
            self.assertEqual(line["color"], 0xFFFFFFFF)
            self.assertLess(math.dist(middle(*line["v"][-2:]), (x, 6, -120)), .001)
            self.assertAlmostEqual(math.dist(*line["v"][2:4]), 2 * 1.5 * POINT, delta=.02)
            self.assertEqual(m.uc.reg_read(m.X.UC_X86_REG_ESP), art.STACK + 0x30000)


if __name__ == "__main__":
    unittest.main()
