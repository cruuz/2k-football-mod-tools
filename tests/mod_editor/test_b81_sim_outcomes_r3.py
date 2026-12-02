"""b81 sim kickoff R3-1..R3-3 late-pool helper (nfl2k5_sim_outcomes_r3), stacked after scoring2 rev 4 freeze.

Covers:
- 0 SSE/SSE2/MMX/AVX instruction audit (Pentium III Xbox target);
- allocator registration (LATE_OWNERS, dormant_union), RX section flags, apply/idempotency/remove, foreign refusal,
  and stacking after nfl2k5_cpu_long_fg without moving any existing allocation or adding pool pages;
- fail-first vs fixed Unicorn native tests for all three defects:
  * R3-1: OT FG shortcut (0x106B7B) and end-of-half situation-1 FG shortcut (0x106C23) skip on try state [0xA971C0]==4
    when kick rules are on, while normal FGs and gate-off images keep retail behavior;
  * R3-2: kickoff touchback net yards record [esi+4] writes 30 (TB35) / 45 (TB20) under kick rules (also tested on
    0xD0060000 console stack), keeping 60 on free kicks and 50/60 when kick rules are off;
  * R3-3: onside kick state sync (0x1072CB) sets S_FROM35/S_TB_LINE on moved onside kicks (including two in a row) and
    clears them on unmoved kicks; ko_map floor clamp (0x10A67E) consumes S_TRUE_LINE and clamps synthetic reference
    start 0.5 to >= own 1.0 while leaving normal returns and non-mapped returns untouched.
"""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_sim_outcomes as so
from mod_editor.core import nfl2k5_sim_outcomes_r3 as r3
from mod_editor.core import nfl2k5_xbe_space as space
from tests.nfl2k5_retail_fixtures import read_nfl_retail_xbe

try:
    import unicorn
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import (
        UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EBP,
        UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
    )
    HAVE_UC = True
except ImportError:          # pragma: no cover
    HAVE_UC = False


def f32_val(b: bytes) -> float:
    return struct.unpack("<f", b)[0]


_IMAGES: dict[str, bytes] = {}


def _images() -> dict[str, bytes]:
    if not _IMAGES:
        from mod_editor.core import nfl2k5_kick_rules as kr
        retail = read_nfl_retail_xbe()
        rules, _ = kr.apply(retail)
        old_img, _ = so.apply(rules)
        new_img, _ = r3.apply(old_img)
        gate_off_old, _ = so.apply(retail)
        gate_off_new, _ = r3.apply(gate_off_old)
        _IMAGES.update(
            retail=retail,
            rules=rules,
            old=old_img,
            new=new_img,
            gate_off_old=gate_off_old,
            gate_off_new=gate_off_new,
        )
    return _IMAGES


class _UcRunner:
    """Minimal Unicorn x86 runner mapping every XBE section plus scratch RAM and stack (including 0xD0xxxxxx)."""

    def __init__(self, payload: bytes, *, stack_top: int = 0x03008000):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.payload = payload
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        mapped: set[int] = set()

        def ensure(addr: int, size: int) -> None:
            start = addr & ~0xFFF
            end = (addr + size + 0xFFF) & ~0xFFF
            for page in range(start, end, 0x1000):
                if page not in mapped:
                    self.uc.mem_map(page, 0x1000)
                    mapped.add(page)

        for sec in XbeImage(payload).sections:
            ensure(sec.start, max(sec.size, sec.raw_size))
            if sec.raw_size:
                self.uc.mem_write(sec.start, payload[sec.raw:sec.raw + sec.raw_size])
        ensure(0x00A97000, 0x2000)
        ensure(0x02000000, 0x4000)
        ensure(stack_top - 0x4000, 0x8000)
        self.stack_top = stack_top
        self.uc.reg_write(UC_X86_REG_ESP, stack_top)

    def write_u32(self, va: int, val: int) -> None:
        self.uc.mem_write(va, struct.pack("<I", val & 0xFFFFFFFF))

    def read_u32(self, va: int) -> int:
        return struct.unpack("<I", self.uc.mem_read(va, 4))[0]

    def write_f32(self, va: int, val: float) -> None:
        self.uc.mem_write(va, struct.pack("<f", val))

    def read_f32(self, va: int) -> float:
        return struct.unpack("<f", self.uc.mem_read(va, 4))[0]

    def write_bytes(self, va: int, data: bytes) -> None:
        self.uc.mem_write(va, data)

    def read_bytes(self, va: int, n: int) -> bytes:
        return bytes(self.uc.mem_read(va, n))

    def run_until(self, start: int, stops: set[int], *, max_insns: int = 500) -> int:
        def hook(uc, address, size, user_data):
            if address in stops:
                uc.emu_stop()
        h = self.uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        try:
            self.uc.emu_start(start, 0xFFFFFFFF, count=max_insns)
        finally:
            self.uc.hook_del(h)
        return self.uc.reg_read(UC_X86_REG_EIP)


class StaticAndLayoutTests(unittest.TestCase):
    def test_zero_sse_or_mmx_instructions(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        from capstone.x86 import (
            X86_GRP_AVX, X86_GRP_MMX, X86_GRP_SSE1, X86_GRP_SSE2,
            X86_GRP_SSE3, X86_GRP_SSE41, X86_GRP_SSE42, X86_GRP_SSSE3,
        )
        forbidden = {X86_GRP_MMX, X86_GRP_SSE1, X86_GRP_SSE2, X86_GRP_SSE3,
                     X86_GRP_SSSE3, X86_GRP_SSE41, X86_GRP_SSE42, X86_GRP_AVX}
        blob = r3.code_for(0x014F1C80)
        code = blob[:r3.C_100].rstrip(b"\xcc")
        self.assertGreater(len(code), 180)
        self.assertLessEqual(len(code), r3.C_100)
        self.assertEqual(f32_val(blob[r3.C_100:r3.C_100 + 4]), 100.0)
        self.assertEqual(f32_val(blob[r3.C_99:r3.C_99 + 4]), 99.0)
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        md.detail = True
        for ins in md.disasm(code, 0x014F1C80):
            self.assertFalse(set(ins.groups) & forbidden, f"forbidden SIMD insn at {ins.address:#x}: {ins.mnemonic}")

    def test_allocator_registration(self):
        self.assertEqual(r3.REQUESTS, (space.SIM_OUTCOMES_R3_REQUEST,))
        self.assertIn(r3.OWNER, space.LATE_OWNERS)
        self.assertEqual(space.dormant_union()[-1], space.SIM_OUTCOMES_R3_REQUEST)


class OwnerLifecycleTests(unittest.TestCase):
    def test_apply_idempotent_remove_and_section_flags(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        im = _images()
        self.assertEqual(r3.status(im["old"]), "retail")
        self.assertEqual(r3.status(im["new"]), "applied")
        again, rec = r3.apply(im["new"])
        self.assertEqual((again, rec["already_applied"], rec["changed_bytes"]), (im["new"], True, 0))

        allocs = r3.allocations(im["new"])
        img = XbeImage(im["new"])
        c_sec = img.section(allocs["code"]["va"], r3.CODE_SIZE)
        self.assertTrue(c_sec.flags & 4, "code block must be executable")

        back, rem = r3.remove(im["new"])
        self.assertEqual((r3.status(back), rem["status"]), ("retail", "retail"))
        back_img = XbeImage(back)
        for label, va, retail_bytes, _after in r3.sites(0):
            self.assertEqual(back_img.read(va, len(retail_bytes)), retail_bytes, label)
        reapplied, _ = r3.apply(back)
        self.assertEqual(reapplied, im["new"])

    def test_foreign_tamper_refused(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        im = _images()
        buf = bytearray(im["new"])
        off = XbeImage(im["new"]).offset(r3.OT_FG_SITE, 6)
        buf[off:off + 6] = b"\x90" * 6
        self.assertEqual(r3.status(bytes(buf)), "foreign")
        with self.assertRaises(r3.SimOutcomesR3Error):
            r3.apply(bytes(buf))

    def test_stacks_after_cpu_long_fg_without_moving_allocations(self):
        from mod_editor.core import nfl2k5_cpu_kick_range as ck, nfl2k5_cpu_long_fg as lf
        im = _images()
        with_sc3b, _ = lf.apply(ck.apply(im["old"])[0])
        before_rows = space.layout(with_sc3b)["allocations"]
        stacked, _ = r3.apply(with_sc3b)
        after_rows = space.layout(stacked)["allocations"]
        self.assertEqual((r3.status(stacked), lf.status(stacked), ck.status(stacked)), ("applied", "applied", "applied"))
        for row in before_rows:
            self.assertIn(row, after_rows)


@unittest.skipUnless(HAVE_UC, "unicorn is required for native R3 tests")
class NativeR3FailFirstAndFixTests(unittest.TestCase):
    def _run_r3_1_ot(self, payload: bytes, *, sim_kind: int) -> int:
        m = _UcRunner(payload)
        m.write_f32(so.SIM_LINE_TO_GOAL, 2.0)       # spot = 2.0 (< 20.0)
        m.write_u32(so.SIM_KIND, sim_kind)          # 4 = try state, 0 = scrimmage
        m.uc.reg_write(UC_X86_REG_EBP, 4)           # period 4 = OT (> 3)
        return m.run_until(r3.OT_FG_SITE, {0x00106B93, r3.OT_FG_SKIP})

    def _run_r3_1_eoh(self, payload: bytes, *, sim_kind: int) -> int:
        m = _UcRunner(payload)
        m.write_u32(0x00A971F4, 1)                  # situation 1 = kick FG on final play
        m.write_u32(so.SIM_KIND, sim_kind)          # 4 = try state, 0 = scrimmage
        m.uc.reg_write(UC_X86_REG_ESI, 0x02001000)
        return m.run_until(0x00106C0D, {0x00106C29, r3.EOH_FG_SKIP})

    def test_r3_1_ot_and_eoh_try_fail_first_and_fix(self):
        im = _images()
        # Fail-first on old code (rev 4 without r3): both OT and EOH enter FG kick shortcut on try state!
        self.assertEqual(self._run_r3_1_ot(im["old"], sim_kind=4), 0x00106B93)
        self.assertEqual(self._run_r3_1_eoh(im["old"], sim_kind=4), 0x00106C29)
        # Fixed code (with r3 + kick rules): both skip FG shortcut on try state!
        self.assertEqual(self._run_r3_1_ot(im["new"], sim_kind=4), r3.OT_FG_SKIP)
        self.assertEqual(self._run_r3_1_eoh(im["new"], sim_kind=4), r3.EOH_FG_SKIP)
        # Control: normal scrimmage FG attempts (sim_kind == 0) still take the FG shortcut.
        self.assertEqual(self._run_r3_1_ot(im["new"], sim_kind=0), 0x00106B93)
        self.assertEqual(self._run_r3_1_eoh(im["new"], sim_kind=0), 0x00106C29)
        # Gate-off identity: with kick rules off, retail behavior is preserved.
        self.assertEqual(self._run_r3_1_ot(im["gate_off_new"], sim_kind=4), 0x00106B93)
        self.assertEqual(self._run_r3_1_eoh(im["gate_off_new"], sim_kind=4), 0x00106C29)

    def _run_r3_2_tb_net(self, payload: bytes, *, from35: int, ko_line: float, tb_line: float,
                         retail_cl: int = 50, stack_top: int = 0x03008000) -> int:
        m = _UcRunner(payload, stack_top=stack_top)
        m.write_u32(r3.VA_FROM35, from35)
        m.write_f32(r3.VA_KO_LINE, ko_line)
        m.write_f32(so.SIM_LINE_TO_GOAL, tb_line)
        rec_ptr = 0x02000100
        m.write_bytes(rec_ptr, b"\x00" * 16)
        sp = stack_top - 4
        m.write_u32(sp, 0xCAFEBABE)
        m.uc.reg_write(UC_X86_REG_ESP, sp)
        m.uc.reg_write(UC_X86_REG_EDI, 1)
        m.uc.reg_write(UC_X86_REG_ESI, rec_ptr)
        m.uc.reg_write(UC_X86_REG_ECX, retail_cl)
        stop = m.run_until(r3.TB_NET_SITE, {0x0010757E})
        self.assertEqual(stop, 0x0010757E)
        self.assertEqual(m.uc.reg_read(UC_X86_REG_EAX), 1)
        self.assertEqual(m.uc.reg_read(UC_X86_REG_EDI), 0xCAFEBABE)
        self.assertEqual(m.uc.reg_read(UC_X86_REG_ESP), stack_top)
        return m.read_bytes(rec_ptr + 4, 1)[0]

    def test_r3_2_touchback_net_fail_first_fix_and_0xd0_stack(self):
        im = _images()
        # Fail-first on old code: always writes 50 for both TB35 and TB20.
        self.assertEqual(self._run_r3_2_tb_net(im["old"], from35=1, ko_line=65.0, tb_line=65.0), 50)
        self.assertEqual(self._run_r3_2_tb_net(im["old"], from35=1, ko_line=65.0, tb_line=80.0), 50)
        # Fixed code on normal stack AND 0xD0060000 console stack: 30 for TB35, 45 for TB20.
        for sp in (0x03008000, 0xD0060000):
            with self.subTest(stack=hex(sp)):
                self.assertEqual(self._run_r3_2_tb_net(im["new"], from35=1, ko_line=65.0, tb_line=65.0, stack_top=sp), 30)
                self.assertEqual(self._run_r3_2_tb_net(im["new"], from35=1, ko_line=65.0, tb_line=80.0, stack_top=sp), 45)
                self.assertEqual(self._run_r3_2_tb_net(im["new"], from35=0, ko_line=80.0, tb_line=80.0,
                                                       retail_cl=60, stack_top=sp), 60)
                self.assertEqual(self._run_r3_2_tb_net(im["gate_off_new"], from35=1, ko_line=65.0, tb_line=65.0,
                                                       stack_top=sp), 50)

    def _run_r3_3_onside_seq(self, payload: bytes) -> list[tuple[int, float]]:
        m = _UcRunner(payload)
        log_buf = 0x02000200
        m.write_u32(0x00A97210, log_buf)
        m.write_u32(log_buf + 4, 0)
        results = []
        for idx, (init_from35, init_tb, line) in enumerate([
            (0, 0.0, 70.0),
            (0, 0.0, 70.0),
            (1, 65.0, 80.0),
        ]):
            if idx != 1:
                m.write_u32(r3.VA_FROM35, init_from35)
                m.write_f32(r3.VA_TB_LINE, init_tb)
            m.write_f32(so.SIM_LINE_TO_GOAL, line)
            m.uc.reg_write(UC_X86_REG_ESP, m.stack_top)
            stop = m.run_until(so.ONSIDE_ENTRY_SITE, {0x001072D1})
            self.assertEqual(stop, 0x001072D1)
            self.assertEqual(m.uc.reg_read(UC_X86_REG_ECX), log_buf)
            results.append((m.read_u32(r3.VA_FROM35), m.read_f32(r3.VA_TB_LINE)))
        return results

    def test_r3_3_onside_state_sync_fail_first_and_fix(self):
        im = _images()
        self.assertEqual(self._run_r3_3_onside_seq(im["old"]), [(0, 0.0), (0, 0.0), (1, 65.0)])
        self.assertEqual(self._run_r3_3_onside_seq(im["new"]), [(1, 65.0), (1, 65.0), (0, 0.0)])

    def _run_r3_3_ko_map(self, payload: bytes, *, ref_line: float, true_line: float, gain: float,
                         armed: int = 1) -> tuple[float, int]:
        m = _UcRunner(payload)
        m.write_u32(r3.VA_MAP, armed)
        m.write_u32(so.PLACEHOLDER_VA + so.STATE_OFF + so.S_BLOCK_PENDING, 0)
        m.write_u32(r3.VA_FROM35, 0)
        m.write_f32(so.PLACEHOLDER_VA + so.STATE_OFF + so.S_REF_LINE, ref_line)
        m.write_f32(r3.VA_TRUE_LINE, true_line if armed else 0.0)
        m.write_f32(so.SIM_LINE_TO_GOAL, ref_line)
        m.write_f32(m.stack_top + 0x10, gain)
        stop = m.run_until(0x0010A670, {0x0010A684})
        self.assertEqual(stop, 0x0010A684)
        return m.read_f32(m.stack_top + 0x10), m.read_u32(r3.VA_TRUE_LINE)

    def test_r3_3_ko_map_floor_clamp_fail_first_and_fix(self):
        im = _images()
        # Synthetic reference start s = 0.5 (< first knot 2.68):
        # Fail-first on old code: maps into end zone (< 1.0)!
        old_gain, _ = self._run_r3_3_ko_map(im["old"], ref_line=100.0, true_line=102.0, gain=0.5)
        self.assertLess(100.0 - 102.0 + old_gain, 1.0)
        # Fixed code: clamps gain to true_line - 99.0 = 3.0 (own yard line = 1.0) and consumes S_TRUE_LINE -> 0.
        new_gain, true_after = self._run_r3_3_ko_map(im["new"], ref_line=100.0, true_line=102.0, gain=0.5)
        self.assertAlmostEqual(new_gain, 3.0, places=5)
        self.assertAlmostEqual(100.0 - 102.0 + new_gain, 1.0, places=5)
        self.assertEqual(true_after, 0)
        # Control: normal return (s = 25.0) is untouched and matches old code identically.
        old_norm, _ = self._run_r3_3_ko_map(im["old"], ref_line=100.0, true_line=102.0, gain=25.0)
        new_norm, true_after_norm = self._run_r3_3_ko_map(im["new"], ref_line=100.0, true_line=102.0, gain=25.0)
        self.assertAlmostEqual(new_norm, old_norm, places=5)
        self.assertEqual(true_after_norm, 0)
        # Control: non-mapped return (S_MAP == 0, S_TRUE_LINE == 0) is untouched.
        raw_gain, _ = self._run_r3_3_ko_map(im["new"], ref_line=100.0, true_line=102.0, gain=0.5, armed=0)
        self.assertAlmostEqual(raw_gain, 0.5, places=5)


if __name__ == "__main__":
    unittest.main()
