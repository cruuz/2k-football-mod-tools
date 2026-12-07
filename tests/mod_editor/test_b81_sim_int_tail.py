"""b81 sim-int-tail (stream items I40 / I41c): the simulated interception roll's scale and season-line feedback (owner
s47int_tail, fixed page 0x1550000), the fumble dial put back to 1.35, and the in-place upgrade of every earlier disc.

Fail-first: each constant, the site, the guards, the native thunk and the recognition were written before the module
(the module did not exist, so every test failed on import), and the fumble-dial test failed on 6f83e7baa (1.25)."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import unittest
from pathlib import Path
from unittest import mock

from tests.nfl2k5_supersim_draft_fixture import retail_bytes

from mod_editor.core import nfl2k5_sim_int_tail as t
from mod_editor.core import nfl2k5_sim_realism as r
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage


def _realism_and_tail(data=None):
    data = retail_bytes() if data is None else data
    realism, _ = r.apply(data)
    return realism, t.apply(realism)[0]


class ConstantTests(unittest.TestCase):
    def test_owner_page_and_request(self):
        self.assertEqual(t.OWNER, "s47int_tail")
        self.assertEqual((t.CODE_VA, t.CODE_SIZE), (0x1550000, 0x1000))
        self.assertEqual(t.REQUESTS, (("s47int_tail", "code", 0x1000, 0x1000),))
        self.assertIn(t.OWNER, space.FIXED_PAGE_OWNERS)
        self.assertIn((t.OWNER, t.CODE_VA, t.CODE_SIZE), space.POST_SPAN_PAGES)
        # every pool owner steps past the page; the page owner lands on it in any order
        self.assertEqual(space._post_span_pages_at(t.OWNER, 0, space.PAGE, space.PAGE), t.CODE_VA - space.POOL_VA)
        at = t.CODE_VA - space.POOL_VA - 0x100
        self.assertGreaterEqual(space._post_span_pages_at("someone", at, 0x400, 16), t.CODE_VA + t.CODE_SIZE - space.POOL_VA)

    def test_calibration_constants(self):
        self.assertEqual(t.REVISION, 1)
        # chosen on 4-root KVM pre-screens (roots 79401-79404 x 10 seasons, sim-int-tail/probe/): f3
        self.assertEqual((t.SCALE, t.DAMP), (0.88, 0.25))
        self.assertEqual((t.FEEDBACK_ALLOWANCE, t.FEEDBACK_RATE_PER_1000), (2, 28))

    def test_the_site_is_the_real_interception_roll(self):
        self.assertEqual((t.SITE, t.SITE_RETAIL), (0x108D83, bytes.fromhex("d9442434d84c2410")))
        retail = XbeImage(retail_bytes())
        self.assertEqual(retail.read(t.SITE, 8), t.SITE_RETAIL)
        # the game's draw just before, the compare just after: the site is the D * q product the compare reads
        self.assertEqual(retail.read(0x108D79, 10), bytes.fromhex("b9a0fce500e80dfef3ff"))
        self.assertEqual(retail.read(0x108D8B, 12), bytes.fromhex("d8442430897c2430ded9dfe0"))
        for name, va, size, digest in t.GUARDS:
            self.assertEqual(hashlib.sha256(retail.read(va, size)).hexdigest(), digest, name)
        # the site belongs to the scheduled simulator: its play-handler table (0xA96930, dispatched at 0x105025 on the
        # simulator's play state [0xA971B8]) names the pass handler 0x108240 as entry 5, the handler this site is in
        self.assertEqual(struct.unpack("<I", retail.read(0xA96930 + 5 * 4, 4))[0], 0x108240)
        self.assertEqual(retail.read(0x105025, 7), bytes.fromhex("8b0c853069a900"))
        self.assertEqual(retail.read(0x108240, 3), bytes.fromhex("83ec30"))
        # I40's retired site 0x108D8B..0x108D92 lies outside every guard, so an I40 disc reads retail here
        for _name, va, size, _digest in t.GUARDS:
            self.assertFalse(va < 0x108D93 and 0x108D8B < va + size, _name)

    def test_the_fumble_dial_is_back_at_1_35(self):
        # b81 sim-int-tail: 0x102C83 is the fumble contest; r2's 1.25 is frozen as "b81r2"
        self.assertEqual(r.INTERCEPT_SCALE, 1.35)
        self.assertEqual(r.FROZEN_CONSTANTS["b81r2"]["INTERCEPT_SCALE"], 1.25)
        self.assertEqual(r.FROZEN_CONSTANTS["b81int"]["INTERCEPT_SCALE"], 1.35)


class PageTests(unittest.TestCase):
    def test_page_layout(self):
        page = t.code_for()
        self.assertEqual(len(page), t.CODE_SIZE)
        self.assertEqual(page[:7], b"\x83\x3d" + struct.pack("<I", t.SIM_MODE) + b"\x04")   # cmp dword [mode],4 first
        self.assertEqual(page[t.CONFIG_OFF:t.CONFIG_OFF + 4], b"S47I")
        magic, rev, scale, damp, allowance, rate = t.CONFIG.unpack_from(page, t.CONFIG_OFF)
        self.assertEqual((rev, allowance, rate), (1, 2000, 28))
        self.assertAlmostEqual(scale, 0.88, places=6)
        self.assertAlmostEqual(damp, 0.25, places=6)
        self.assertEqual(page[t.CONFIG_OFF + t.CONFIG.size:], b"\xcc" * (t.CODE_SIZE - t.CONFIG_OFF - t.CONFIG.size))
        # the only game routine called is the season stat getter, twice; the only game word written is the stat class
        if importlib.util.find_spec("capstone") is not None:
            import capstone
            md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
            insns = list(md.disasm(page[:t.CONFIG_OFF].rstrip(b"\xcc"), t.CODE_VA))
            self.assertEqual(insns[-1].mnemonic, "ret")
            calls = [i.op_str for i in insns if i.mnemonic == "call"]
            self.assertEqual(calls, [hex(t.FN_SEASON_STAT)] * 2)
            self.assertFalse([i for i in insns if i.mnemonic.startswith("j") and not i.op_str.startswith("0x155")])
        self.assertEqual(page.count(struct.pack("<I", t.STAT_CLASS)), 3)

    def test_site_calls_the_page(self):
        self.assertEqual(t.site_bytes(), b"\xe8" + struct.pack("<i", t.CODE_VA - (t.SITE + 5)) + b"\x90\x90\x90")


@unittest.skipIf(importlib.util.find_spec("unicorn") is None, "unicorn is needed")
class NativeThunkTests(unittest.TestCase):
    """The installed page run in Unicorn from a frame shaped like the caller at 0x108D83 (D at [esp+0x34], q at
    [esp+0x10], the game's draw on the x87 stack). 0x14EE40 is replaced by a stub that answers fields 6 and 10 from
    two words and records the stat class it saw and how often it was called."""

    SCRATCH, STOP = 0x5000000, 0x5001000
    ATT, INTS, SEEN, CALLS, OUT, RAND = 0x5000F00, 0x5000F04, 0x5000F08, 0x5000F0C, 0x5000F10, 0x5000F20
    PLAYER = 0x2001234

    @classmethod
    def setUpClass(cls):
        import unicorn as u
        from unicorn import x86_const as x
        cls.u, cls.x = u, x
        cls.payload = _realism_and_tail()[1]

    def machine(self):
        u, x = self.u, self.x
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        image = XbeImage(self.payload)
        pages = set()
        for s in image.sections:
            pages.update(range(s.start & ~4095, (s.end + 4095) & ~4095, 4096))
        start = None
        for page in sorted(pages) + [None]:
            if start is None:
                start = prev = page
            elif page != prev + 4096:
                uc.mem_map(start, prev + 4096 - start)
                start = prev = page
            else:
                prev = page
        for s in image.sections:
            uc.mem_write(s.start, self.payload[s.raw:s.raw + s.raw_size])
        uc.mem_map(self.SCRATCH, 0x2000)
        uc.mem_map(0x3000000, 0x10000)
        # stub 0x14EE40: [SEEN] = class; [CALLS] += 1; eax = field 6 ? [ATT] : [INTS]; ret
        stub = (b"\x8b\x0d" + struct.pack("<I", t.STAT_CLASS) + b"\x89\x0d" + struct.pack("<I", self.SEEN)
                + b"\xff\x05" + struct.pack("<I", self.CALLS)
                + b"\x83\xfa\x06\x75\x06\xa1" + struct.pack("<I", self.ATT) + b"\xc3"
                + b"\xa1" + struct.pack("<I", self.INTS) + b"\xc3")
        uc.mem_write(t.FN_SEASON_STAT, stub)
        return uc

    def run_roll(self, att, ints, *, d=1.0, q=0.04, rand=0.5, ebp=PLAYER, stat_class=0, mode=4):
        u, x = self.u, self.x
        uc = self.machine()
        f = lambda v: struct.pack("<f", v)
        uc.mem_write(self.ATT, struct.pack("<ii", att, ints))
        uc.mem_write(self.RAND, f(rand))
        uc.mem_write(t.STAT_CLASS, struct.pack("<I", stat_class))
        uc.mem_write(t.SIM_MODE, struct.pack("<I", mode))
        # At the site the game's frame is the driver's esp - 4 (the driver's call), so the game's [esp+0x34] and
        # [esp+0x10] are the driver's [esp+0x30] and [esp+0x0C].
        drv = (b"\x83\xec\x40"                                            # sub esp,0x40
               + b"\xc7\x44\x24\x30" + f(d) + b"\xc7\x44\x24\x0c" + f(q)   # D, q
               + b"\xd9\x05" + struct.pack("<I", self.RAND))              # fld rand (the game's draw)
        drv += b"\xe8" + struct.pack("<i", t.SITE - (self.SCRATCH + len(drv) + 5))   # call 0x108D83 (the patched site)
        # the site is "call page ; nop nop nop" then the game's fadd; stop at the first byte after the nops
        uc.mem_write(self.SCRATCH, drv)
        regs = dict(EBX=0x11111111, ESI=0x22222222, EDI=0x33333333, EBP=ebp, ESP=0x3008000, EAX=0x44, ECX=0x55,
                    EDX=0x66)
        for name, value in regs.items():
            uc.reg_write(getattr(x, "UC_X86_REG_" + name), value)
        uc.emu_start(self.SCRATCH, t.SITE + 8, count=10000)
        self.assertEqual(uc.reg_read(x.UC_X86_REG_EIP), t.SITE + 8)
        for name in ("EBX", "ESI", "EDI", "EBP", "EAX", "ECX", "EDX"):
            self.assertEqual(uc.reg_read(getattr(x, "UC_X86_REG_" + name)), regs[name], name)
        self.assertEqual(uc.reg_read(x.UC_X86_REG_ESP), 0x3008000 - 0x40 - 4)     # the driver's call, popped by ret
        # st0 = the product, st1 = the game's draw, untouched
        uc.mem_write(self.SCRATCH + 0x100, b"\xd9\x1d" + struct.pack("<I", self.OUT) + b"\xd9\x1d"
                     + struct.pack("<I", self.OUT + 4))
        uc.emu_start(self.SCRATCH + 0x100, self.SCRATCH + 0x10C, count=10)
        product, draw = struct.unpack("<ff", bytes(uc.mem_read(self.OUT, 8)))
        seen, calls = struct.unpack("<II", bytes(uc.mem_read(self.SEEN, 8)))
        after_class = struct.unpack("<I", bytes(uc.mem_read(t.STAT_CLASS, 4)))[0]
        return product, draw, seen, calls, after_class

    def test_scale_only_below_the_line(self):
        # the line: ints * 1000 - 28 * att > 2000. (500, 16): 16000 - 14000 = 2000, exactly on it: not over
        for att, ints in ((0, 0), (0, 2), (100, 4), (300, 10), (500, 16)):
            product, draw, seen, calls, _ = self.run_roll(att, ints, d=1.0, q=0.04)
            self.assertAlmostEqual(product, 0.04 * 0.88, places=6, msg=(att, ints))
            self.assertAlmostEqual(draw, 0.5, places=6)
            self.assertEqual(calls, 2)

    def test_damp_above_the_line(self):
        for att, ints in ((0, 3), (300, 11), (500, 17), (600, 30)):
            product, *_ = self.run_roll(att, ints, d=1.25, q=0.03)
            self.assertAlmostEqual(product, 1.25 * 0.03 * 0.88 * 0.25, places=6, msg=(att, ints))

    def test_only_franchise_simulated_games_change(self):
        """Game mode 4 is the franchise scheduled-game simulator. In any other mode (a played game never reaches the
        simulator's pass handler at all; any other simulated mode) the site leaves the retail product D * q, reads no
        season line and never applies the damp. Fail-first: the first page had no gate and scaled every mode."""
        for mode in (0, 1, 2, 3, 5, 7, 0x104):
            product, draw, _seen, calls, after = self.run_roll(600, 40, d=1.25, q=0.03, stat_class=1, mode=mode)
            self.assertAlmostEqual(product, 1.25 * 0.03, places=6, msg=mode)
            self.assertAlmostEqual(draw, 0.5, places=6)
            self.assertEqual((calls, after), (0, 1), mode)
        product, *_ = self.run_roll(600, 40, d=1.25, q=0.03, mode=4)
        self.assertAlmostEqual(product, 1.25 * 0.03 * t.SCALE * t.DAMP, places=6)

    def test_no_thrower_reads_nothing(self):
        product, _draw, _seen, calls, _ = self.run_roll(600, 40, ebp=0)
        self.assertEqual(calls, 0)
        self.assertAlmostEqual(product, 0.04 * 0.88, places=6)

    def test_the_stat_class_is_regular_season_for_the_read_and_restored(self):
        _p, _d, seen, _c, after = self.run_roll(10, 1, stat_class=1)
        self.assertEqual((seen, after), (0, 1))
        _p, _d, seen, _c, after = self.run_roll(10, 1, stat_class=0)
        self.assertEqual((seen, after), (0, 0))

    def test_negative_or_console_stack_addresses_change_nothing(self):
        # the page compares no pointer; ebp on a console-style address (0xD0xxxxxx) is only passed to the getter
        product, *_ = self.run_roll(300, 11, ebp=0xD0012340)
        self.assertAlmostEqual(product, 0.04 * 0.88 * 0.25, places=6)


def _resealed(payload, va, new):
    """payload with ``new`` written at ``va`` and the section digests recomputed (a well-formed foreign image)."""
    return t._write_sites(payload, [("x", va, XbeImage(payload).read(va, len(new)), new)])


class InstallTests(unittest.TestCase):
    def test_retail_reads_retail_and_apply_is_idempotent(self):
        realism, tail = _realism_and_tail()
        self.assertEqual(t.status(retail_bytes()), "retail")
        self.assertEqual(t.status(realism), "retail")
        self.assertEqual(t.status(tail), "applied")
        self.assertEqual(space.status(tail), "applied")
        self.assertEqual(XbeImage(tail).read(t.SITE, 8), t.site_bytes())
        self.assertEqual(XbeImage(tail).read(t.CODE_VA, t.CODE_SIZE), t.code_for())
        again, receipt = t.apply(tail)
        self.assertEqual((again, receipt["status"], receipt["already_applied"]), (tail, "already_applied", True))
        self.assertEqual(r.status(tail), "applied")               # the realism owner is untouched by the page

    def test_install_order_does_not_move_the_page(self):
        data = retail_bytes()
        first = t.apply(r.apply(data)[0])[0]
        second = r.apply(t.apply(data)[0])[0]
        for payload in (first, second):
            rows = [x for x in space.layout(payload)["allocations"] if x["owner"] == t.OWNER]
            self.assertEqual([(x["va"], x["size"]) for x in rows], [(t.CODE_VA, t.CODE_SIZE)])
        realism_rows = lambda p: [(x["va"], x["size"]) for x in space.layout(p)["allocations"] if x["owner"] == r.OWNER]
        self.assertEqual(realism_rows(first), realism_rows(second))

    def test_remove_restores_the_site(self):
        tail = _realism_and_tail()[1]
        removed, _ = t.remove(tail)
        self.assertEqual(t.status(removed), "retail")
        self.assertEqual(XbeImage(removed).read(t.SITE, 8), t.SITE_RETAIL)
        self.assertEqual(t.apply(removed)[0][:0], b"")
        self.assertEqual(t.status(t.apply(removed)[0]), "applied")

    def test_foreign_site_or_page_is_refused(self):
        tail = _realism_and_tail()[1]
        broken = _resealed(tail, t.CODE_VA + 0x58, b"\x90")
        self.assertEqual(t.status(broken), "foreign")          # (the allocator's owner seal refuses it too)
        with self.assertRaises(t.SimIntTailError):
            t.apply(broken)
        realism = _realism_and_tail()[0]
        guard = _resealed(realism, 0x108D40, bytes([XbeImage(realism).read(0x108D40, 1)[0] ^ 0xFF]))
        self.assertEqual(t.status(guard), "foreign")
        site = _resealed(realism, t.SITE, b"\xe8\x00\x00\x00\x00\x90\x90\x90")
        self.assertEqual(t.status(site), "foreign")

    def test_a_previous_revision_reads_previous_and_updates_in_place(self):
        realism = _realism_and_tail()[0]
        old_constants = dict(scale=0.9, damp=0.3, allowance=4, rate_per_1000=32)
        with mock.patch.dict(t.PREVIOUS_REVISIONS, {"r0": old_constants}):
            old = t.apply(realism, **old_constants)[0]
            self.assertEqual(t.status(old), "previous")
            new, receipt = t.apply(old)
            self.assertEqual((t.status(new), receipt["upgraded_from"]), ("applied", "previous"))
            self.assertEqual(new, t.apply(realism)[0])
        # without the frozen entry the same page is foreign: a retuned constant must freeze the old one
        self.assertEqual(t.status(old), "foreign")

    def test_an_i40_disc_reads_retail_here_and_upgrades_through_the_realism_owner(self):
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        data = retail_bytes()
        allocated = space.apply(data, r.REQUESTS, scaleout=True)[0]
        code, state = r._allocations(allocated)
        old = space.install_code(allocated, r.OWNER, r._assemble(code["va"], state["va"], frozen="b81i40")[1])[0]
        old = rdata.apply(old, r.sites(code["va"], frozen="b81i40"), r.OWNER)[0]
        self.assertEqual(r.revision(old), "b81i40")
        self.assertEqual(t.status(old), "retail")                 # 0x108D8B is outside the guards
        upgraded = t.apply(r.apply(old)[0])[0]
        self.assertEqual(upgraded, _realism_and_tail(data)[1])

    def test_the_r2_disc_reads_b81r2_and_updates_in_place(self):
        """6f83e7baa (stream-sim-realism r2) built the 0x102C83 dial at 1.25. Failing first: before the frozen entry its
        body read foreign under the restored 1.35."""
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        data = retail_bytes()
        allocated = space.apply(data, r.REQUESTS, scaleout=True)[0]
        code, state = r._allocations(allocated)
        old = space.install_code(allocated, r.OWNER, r._assemble(code["va"], state["va"], frozen="b81r2")[1])[0]
        old = rdata.apply(old, r.sites(code["va"], frozen="b81r2"), r.OWNER)[0]
        self.assertEqual((r.status(old), r.revision(old)), ("legacy", "b81r2"))
        self.assertAlmostEqual(struct.unpack("<f", XbeImage(old).read(code["va"] + r.INTERCEPT_SCALE_OFF, 4))[0], 1.25,
                               places=6)
        new = r.apply(old)[0]
        self.assertEqual((r.status(new), r.revision(new)), ("applied", "current"))
        self.assertEqual(new, r.apply(data)[0])
        self.assertAlmostEqual(struct.unpack("<f", XbeImage(new).read(code["va"] + r.INTERCEPT_SCALE_OFF, 4))[0], 1.35,
                               places=6)


class StudioRouteTests(unittest.TestCase):
    def test_the_page_rides_with_season_realism_only(self):
        from mod_editor.core import mod_build
        data = retail_bytes()
        self.assertEqual(mod_build._sim_int_tail_with_realism(data), (data, None))
        realism = r.apply(data)[0]
        patched, receipt = mod_build._sim_int_tail_with_realism(realism)
        self.assertEqual((t.status(patched), receipt["status"]), ("applied", "applied"))
        again, receipt = mod_build._sim_int_tail_with_realism(patched)
        self.assertEqual((again, receipt["already_applied"]), (patched, True))

    def test_a_foreign_page_stops_the_route(self):
        from mod_editor.core import mod_build
        broken = _resealed(_realism_and_tail()[1], t.SITE, b"\xe8\x00\x00\x00\x00\x90\x90\x90")
        self.assertEqual((r.status(broken), t.status(broken)), ("applied", "foreign"))
        with self.assertRaises(ValueError):
            mod_build._sim_int_tail_with_realism(broken)

    def test_every_route_applies_the_step(self):
        source = Path(__import__("mod_editor.core.mod_build", fromlist=["x"]).__file__).read_text()
        self.assertEqual(source.count("_apply_sim_int_tail_in_place(target, receipt, progress)"), 4)   # def + full, edit, v09
        self.assertEqual(source.count("_sim_int_tail_with_realism(final)"), 1)                          # edit-sim-qb chain
        self.assertEqual(source.count("_sim_int_tail_with_realism(expected)"), 1)                       # v09 chain
        self.assertIn('@_core_step("sim_int_tail")', source)
        from mod_editor.core import build_steps
        self.assertIn("sim_int_tail", build_steps.STEP_LABELS if hasattr(build_steps, "STEP_LABELS") else
                      Path(build_steps.__file__).read_text())


class EarlierDiscTests(unittest.TestCase):
    """The released v0.9 executable and the 9ae8a19c9 preview: realism reads legacy (never foreign), the interception
    page reads retail, and the realism update then the page give the current revision of both."""

    def check(self, path, realism_before, payload=None):
        payload = Path(path).read_bytes() if payload is None else payload
        self.assertIn((r.status(payload), r.revision(payload)), realism_before)
        self.assertEqual(t.status(payload), "retail")
        realism, _ = r.apply(payload)
        self.assertEqual((r.status(realism), r.revision(realism)), ("applied", "current"))
        tail, _ = t.apply(realism)
        self.assertEqual((t.status(tail), space.status(tail)), ("applied", "applied"))
        self.assertEqual(XbeImage(tail).read(t.SITE, 8), t.site_bytes())

    def test_v09(self):
        path = os.environ.get("NFL2K5_V09_RELEASED_XBE")
        if not path or not Path(path).is_file():
            self.skipTest("NFL2K5_V09_RELEASED_XBE not loaded (the released v0.9 default.xbe, d78088f9)")
        self.check(path, {("legacy", "beta80")})

    def test_preview_9ae8a19c9(self):
        """The 9ae8a19c9 preview: its default.xbe when NFL2K5_B81_PREVIEW_9AE8A19C9_XBE names one, else read from the
        preview disc B81/env.sh names (NFL2K5_B81_PREVIEW_DISC), as test_b81_no_code_page_writes does."""
        path = os.environ.get("NFL2K5_B81_PREVIEW_9AE8A19C9_XBE")
        if path and Path(path).is_file():
            payload = Path(path).read_bytes()
        else:
            disc = os.environ.get("NFL2K5_B81_PREVIEW_DISC")
            if not disc or not Path(disc).is_file():
                self.skipTest("neither NFL2K5_B81_PREVIEW_9AE8A19C9_XBE nor NFL2K5_B81_PREVIEW_DISC is loaded "
                              "(the 9ae8a19c9 preview, default.xbe 88c0e059)")
            from mod_editor.core import mod_build
            payload, path = mod_build._xbe_bytes(Path(disc)), disc
        self.assertEqual(hashlib.sha256(payload).hexdigest()[:16], "88c0e05912db19d2")
        self.check(path, {("legacy", "b81int"), ("legacy", "b81fb")}, payload)


if __name__ == "__main__":
    unittest.main()
