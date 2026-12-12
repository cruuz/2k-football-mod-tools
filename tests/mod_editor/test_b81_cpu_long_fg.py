"""b81 sim kickoff (SC3b, coordinator ruling 11/30): CPU fourth-down long field goal decision helper
(nfl2k5_cpu_long_fg).

Native (Unicorn) on the retail executable with the kick rules (70-yard ceiling, CPU range pinned to retail copies),
SC3 (nfl2k5_cpu_kick_range) and SC3b (nfl2k5_cpu_long_fg) installed through the project's scale-out allocator.

Covers:
- 0 SSE/SSE2/MMX/AVX instruction audit (Pentium III Xbox target);
- layout, allocation, SC3/SC3b handoff on RANGE_SITE 0x18B1EE, idempotency, lever updates, foreign refusal, and
  retail restore in both removal orders;
- fail-first native tests against retail and SC3-only on 4th down (calm urgency, partial urgency, clamped urgency,
  Q2 <= 120s vs Q2 > 120s vs Q4 <= 120s, non-4th-down, dispatcher caller 0x20B2A6, other callers);
- human-club identity at every caller + human-club CPU-controlled launch identity;
- null-pointer safety (DOWN_STATE, team_side, CLOCK_STATE);
- 0xD0xxxxxx console-stack safety (negative signed 32-bit ESP);
- end-to-end 4th-down decision threshold (52/54/56 yd normal vs Q2 <= 120s).
"""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_cpu_kick_range as ck
from mod_editor.core import nfl2k5_cpu_long_fg as lf
from tests.nfl2k5_retail_fixtures import read_nfl_retail_xbe

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:          # pragma: no cover
    HAVE_UC = False


def f32(v: float) -> float:
    return struct.unpack("<f", struct.pack("<f", v))[0]


_IMAGES = {}


def _images():
    if not _IMAGES:
        from mod_editor.core import nfl2k5_kick_rules as kr
        retail = read_nfl_retail_xbe()
        rules, _ = kr.apply(retail)
        sc3, _ = ck.apply(rules)
        both, receipt = lf.apply(sc3)
        only_lf, _ = lf.apply(rules)
        _IMAGES.update(retail=retail, rules=rules, sc3=sc3, both=both, only_lf=only_lf, receipt=receipt)
    return _IMAGES


class LayoutAndSafety(unittest.TestCase):
    def test_zero_sse_or_mmx_instructions(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        from capstone.x86 import (X86_GRP_AVX, X86_GRP_MMX, X86_GRP_SSE1, X86_GRP_SSE2,
                                  X86_GRP_SSE3, X86_GRP_SSE41, X86_GRP_SSE42, X86_GRP_SSSE3)
        va = 0x0153C100
        blob = lf.code_for(va)
        code = blob[:lf.C_DECIDE].rstrip(b"\xcc")
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        md.detail = True
        forbidden = {X86_GRP_MMX, X86_GRP_SSE1, X86_GRP_SSE2, X86_GRP_SSE3,
                     X86_GRP_SSSE3, X86_GRP_SSE41, X86_GRP_SSE42, X86_GRP_AVX}
        bad = [(hex(i.address), i.mnemonic, i.op_str) for i in md.disasm(code, va) if set(i.groups) & forbidden]
        self.assertEqual(bad, [], f"forbidden SIMD/MMX instructions: {bad}")
        # Ensure whole code decoded cleanly with no undecoded tail bytes.
        decoded = sum(i.size for i in md.disasm(code, va))
        self.assertEqual(decoded, len(code))

    def test_layout_handoff_idempotency_and_both_removal_orders(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        im = _images()
        self.assertEqual(lf.status(im["rules"]), "retail")
        self.assertEqual(lf.status(im["sc3"]), "retail")
        self.assertEqual(ck.status(im["sc3"]), "applied")
        # Both SC3 and SC3b report applied after SC3b takes over RANGE_SITE.
        self.assertEqual(lf.status(im["both"]), "applied")
        self.assertEqual(ck.status(im["both"]), "applied")
        self.assertEqual(lf.read_settings(im["both"]), {
            "status": "applied",
            "decide_factor": round(f32(lf.DECIDE_FACTOR), 6),
            "cap_yards": 60.0,
            "mu_normal": round(f32(lf.MU_NORMAL * lf.YARD_CM) / lf.YARD_CM, 4),
            "mu_end_half": round(f32(lf.MU_END_HALF * lf.YARD_CM) / lf.YARD_CM, 4),
        })
        # Idempotent re-apply of both owners.
        again, rec = lf.apply(im["both"])
        self.assertEqual((again, rec["status"], rec["changed_bytes"]), (im["both"], "already_applied", 0))
        again_ck, rec_ck = ck.apply(im["both"])
        self.assertEqual((again_ck, rec_ck["status"], rec_ck["changed_bytes"]), (im["both"], "already_applied", 0))

        # Re-setting levers updates in place without touching SC3.
        retuned, rec_retune = lf.apply(im["both"], mu_normal=0.25, mu_end_half=2.0)
        self.assertEqual(lf.status(retuned), "applied")
        self.assertEqual(ck.status(retuned), "applied")
        self.assertAlmostEqual(lf.read_settings(retuned)["mu_normal"], 0.25, places=3)
        self.assertAlmostEqual(lf.read_settings(retuned)["mu_end_half"], 2.0, places=3)
        self.assertGreater(rec_retune["changed_bytes"], 0)

        # Removal order A: remove SC3b first (restores RANGE_SITE to SC3), then remove SC3 (restores retail).
        after_lf_rm, _ = lf.remove(im["both"])
        self.assertEqual(lf.status(after_lf_rm), "retail")
        self.assertEqual(ck.status(after_lf_rm), "applied")
        sc3_va = ck.allocations(after_lf_rm)["code"]["va"]
        self.assertEqual(XbeImage(after_lf_rm).read(lf.RANGE_SITE, 8), ck.sites(sc3_va)[1][3])
        all_retail_a, _ = ck.remove(after_lf_rm)
        self.assertEqual((ck.status(all_retail_a), lf.status(all_retail_a)), ("retail", "retail"))
        self.assertEqual(XbeImage(all_retail_a).read(lf.RANGE_SITE, 8), lf.RANGE_RETAIL)
        self.assertEqual(XbeImage(all_retail_a).read(ck.LAUNCH_SITE, 5), ck.LAUNCH_RETAIL)

        # Removal order B: remove SC3 first (restores LAUNCH_SITE only; SC3b stays applied), then remove SC3b.
        after_ck_rm, _ = ck.remove(im["both"])
        self.assertEqual(ck.status(after_ck_rm), "retail")
        self.assertEqual(lf.status(after_ck_rm), "applied")
        self.assertEqual(XbeImage(after_ck_rm).read(ck.LAUNCH_SITE, 5), ck.LAUNCH_RETAIL)
        all_retail_b, _ = lf.remove(after_ck_rm)
        self.assertEqual((ck.status(all_retail_b), lf.status(all_retail_b)), ("retail", "retail"))
        self.assertEqual(XbeImage(all_retail_b).read(lf.RANGE_SITE, 8), lf.RANGE_RETAIL)

        # Re-apply SC3 while SC3b is already applied (both allocated): SC3 writes LAUNCH_SITE and keeps SC3b on RANGE_SITE.
        rev_both, _ = ck.apply(after_ck_rm)
        self.assertEqual((lf.status(rev_both), ck.status(rev_both)), ("applied", "applied"))
        lf_va = lf.allocations(rev_both)["code"]["va"]
        self.assertEqual(XbeImage(rev_both).read(lf.RANGE_SITE, 8), lf.site(lf_va)[3])

        # Standalone SC3b (no SC3) -> apply and remove cleanly back to retail.
        self.assertEqual((lf.status(im["only_lf"]), ck.status(im["only_lf"])), ("applied", "retail"))
        back_only, _ = lf.remove(im["only_lf"])
        self.assertEqual(lf.status(back_only), "retail")
        self.assertEqual(XbeImage(back_only).read(lf.RANGE_SITE, 8), lf.RANGE_RETAIL)

        # Union / allocator registration checks.
        self.assertEqual(lf.REQUESTS, (space.CPU_LONG_FG_REQUEST,))
        self.assertIn(lf.OWNER, space.LATE_OWNERS)
        # the helper and R3 were appended together; later lanes' fixed pages (W^X, art, comp picks, the interception
        # page) are appended after them, so check the pair, not the union's tail (b81 sim-int-tail)
        union = space.dormant_union()
        at = union.index(space.CPU_LONG_FG_REQUEST)
        self.assertEqual(union[at:at + 2], (space.CPU_LONG_FG_REQUEST, space.SIM_OUTCOMES_R3_REQUEST))

    def test_foreign_or_tampered_site_and_helper_refused(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        im = _images()
        # Tamper RANGE_SITE to invalid bytes: both SC3 and SC3b refuse.
        buf = bytearray(im["both"])
        off = XbeImage(im["both"]).offset(lf.RANGE_SITE, 8)
        buf[off:off + 8] = b"\x90" * 8
        self.assertEqual(lf.status(bytes(buf)), "foreign")
        self.assertEqual(ck.status(bytes(buf)), "foreign")
        with self.assertRaises(lf.CpuLongFgError):
            lf.apply(bytes(buf))
        # Tamper SC3b helper byte: both SC3 and SC3b report foreign.
        buf2 = bytearray(im["both"])
        lf_va = lf.allocations(im["both"])["code"]["va"]
        hoff = XbeImage(im["both"]).offset(lf_va, 4)
        buf2[hoff] ^= 0xFF
        self.assertEqual(lf.status(bytes(buf2)), "foreign")
        self.assertEqual(ck.status(bytes(buf2)), "foreign")


@unittest.skipUnless(HAVE_UC, "unicorn is required")
class NativeBehavior(unittest.TestCase):
    OUT = 0x2000F00
    TRAMP = 0x3200000
    TEAM = 0x2002200
    SIDE = 0x2002300
    DOWN_OBJ = 0x2002400
    CLOCK_OBJ = 0x2002500
    ACTOR = 0x2002600
    CTL = 0x2002700

    def _run_site(self, image: bytes, *, copy_power: float, meter: float, b: float, a: float, human: int,
                  caller_ret: int, down: int | None = 4, urgency: float | None = 0.0,
                  period: int = 1, clock_secs: float | None = 300.0, qtr_len: float = 300.0,
                  stack_va: int | None = None) -> float:
        """Execute RANGE_SITE's bytes inside a synthetic FUN_0018B120 frame with return address `caller_ret` at
        [esp+0x40] (seen as [esp+0x44] inside the helper). Optionally puts ESP on a 0xD0xxxxxx Xbox console stack."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from unicorn.x86_const import UC_X86_REG_ESP

        m = Machine(image, trace_writes=False)
        m.uc.mem_map(self.TRAMP, 0x1000)
        if stack_va is not None:
            page = stack_va & ~0xFFF
            m.uc.mem_map(page - 0x1000, 0x3000)
        # Set up game globals and team/side/down/clock structs.
        m.put(self.TEAM + lf.TEAM_HUMAN, human)
        if urgency is not None:
            m.put(self.TEAM + lf.TEAM_SIDE, self.SIDE)
            m.uc.mem_write(self.SIDE + lf.SIDE_URGENCY, struct.pack("<f", urgency))
        else:
            m.put(self.TEAM + lf.TEAM_SIDE, 0)
        if down is not None:
            m.put(lf.DOWN_STATE, self.DOWN_OBJ)
            m.put(self.DOWN_OBJ + 4, down)
        else:
            m.put(lf.DOWN_STATE, 0)
        m.put(lf.PERIOD, period)
        m.uc.mem_write(0x00E602B0, struct.pack("<f", qtr_len))
        if clock_secs is not None:
            m.put(lf.CLOCK_STATE, self.CLOCK_OBJ)
            m.uc.mem_write(self.CLOCK_OBJ + 0x10, struct.pack("<f", clock_secs))
        else:
            m.put(lf.CLOCK_STATE, 0)

        site = XbeImage(image).read(lf.RANGE_SITE, 8)
        consts = self.TRAMP + 0x100
        m.uc.mem_write(consts, struct.pack("<4fI", copy_power, meter, b, a, caller_ret))
        # Build exact FUN_0018B120 frame: allocate 0x44 bytes so [esp+0x40] holds caller_ret,
        # [esp+8]=meter, [esp+0xC]=B, [esp+0x10]=A, st0=copy_power.
        code = bytes.fromhex("83ec44")                                          # sub esp, 0x44
        for at, slot in ((consts + 4, 0x08), (consts + 8, 0x0C), (consts + 12, 0x10), (consts + 16, 0x40)):
            code += bytes.fromhex("a1") + struct.pack("<I", at) + bytes.fromhex("894424") + bytes([slot])
        code += bytes.fromhex("d905") + struct.pack("<I", consts)               # fld copy_power
        tail_at = self.TRAMP + len(code)
        if site[0] == 0xE8:
            target = lf.RANGE_SITE + 5 + struct.unpack("<i", site[1:5])[0]
            tail = b"\xe8" + struct.pack("<i", target - (tail_at + 5)) + site[5:]
        else:
            tail = site
        code += tail + bytes.fromhex("8b442408a3") + struct.pack("<I", self.OUT) + bytes.fromhex("83c444c3")
        m.uc.mem_write(self.TRAMP, code)
        if stack_va is not None:
            m.uc.reg_write(UC_X86_REG_ESP, stack_va)
            m.call(self.TRAMP, edi=self.TEAM, budget=100_000)
        else:
            m.call(self.TRAMP, edi=self.TEAM, budget=100_000)
        return m.f32(self.OUT)

    def _kicker_inputs(self, a: float, b: float):
        from mod_editor.core import nfl2k5_kick_rules as kr
        tables = kr.fg_tables(70.0)
        x = a - 0.2 * (1.0 - b)
        copy_power = f32(kr.interpolate(kr.RETAIL_FG_POWER, x))
        meter = f32(kr.interpolate(kr.RETAIL_FG_METER, 1.0) * lf.YARD_CM)
        live = kr.interpolate(tables["meter"], 1.0) * lf.YARD_CM * kr.interpolate(tables["power"], x)
        sc3_cm = min(live * lf.DECIDE_FACTOR, lf.CAP_YARDS * lf.YARD_CM)
        return copy_power, meter, sc3_cm

    def test_human_club_identity_at_every_caller_and_launch(self):
        im = _images()
        copy_power, meter, _ = self._kicker_inputs(0.79, 0.73)
        for caller in (lf.CALLER_FG_TEST, lf.CALLER_DISPATCH, 0x0020A5E6):
            for period, secs in ((1, 300.0), (2, 45.0)):
                retail = self._run_site(im["rules"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                        human=1, caller_ret=caller, period=period, clock_secs=secs)
                patched = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                         human=1, caller_ret=caller, period=period, clock_secs=secs)
                with self.subTest(caller=hex(caller), period=period):
                    self.assertEqual(patched, retail, "human club must stay byte-identical to retail")

        # Also verify human-club CPU-controlled launch stays identical to retail when both SC3 + SC3b are installed.
        from tests.mod_editor.test_b81_cpu_kick_range import Helper as Sc3Helper
        h = Sc3Helper()
        plain = h.launch(im["rules"], 0.734, 0xFFFFFFFF, 0)
        self.assertEqual(h.launch(im["both"], 0.734, 0, 1), plain, "person kick identical")
        self.assertEqual(h.launch(im["both"], 0.734, 0xFFFFFFFF, 1), plain, "human club CPU-controlled kick identical")
        self.assertAlmostEqual(h.launch(im["both"], 0.734, 0xFFFFFFFF, 0), plain * f32(ck.LAUNCH_UPLIFT), places=5)

    def test_fg_test_fourth_down_cancels_urgency_and_applies_mu_fail_first(self):
        im = _images()
        copy_power, meter, sc3_cm = self._kicker_inputs(0.79, 0.73)   # Borregales-class (~54.5 yd)
        # Fail-first: on SC3-only (before SC3b), calm 4th-down returns sc3_cm without +457.2 (so FG_TEST subtracts 5 yd).
        sc3_only = self._run_site(im["sc3"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                  human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=0.0, period=1)
        self.assertAlmostEqual(sc3_only, sc3_cm, delta=0.5)

        # With SC3b: FG_TEST 4th down cancels adj = clamp((1-u)*-457.2, -457.2, 0) and adds MU_NORMAL (-0.1 yd).
        for u in (0.0, 0.4, 1.0, -0.5, 1.5):
            neg_adj = max(0.0, min(lf.ADJ_CM, (1.0 - u) * lf.ADJ_CM))
            want = sc3_cm + neg_adj + lf.MU_NORMAL * lf.YARD_CM
            got = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                 human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=u, period=1)
            with self.subTest(u=u):
                self.assertAlmostEqual(got, want, delta=0.6)
                if u == 0.0:
                    self.assertGreater(got - sc3_only, 400.0, "fail-first: calm 4th down must lift range by ~4.9 yd")

        # End of first half (Q2, <= 120 s) uses MU_END_HALF (+1.5 yd); Q2 > 120 s and Q4 <= 120 s use MU_NORMAL.
        for period, secs, want_mu in ((2, 120.0, lf.MU_END_HALF), (2, 45.0, lf.MU_END_HALF),
                                      (2, 121.0, lf.MU_NORMAL), (4, 45.0, lf.MU_NORMAL)):
            want = sc3_cm + lf.ADJ_CM + want_mu * lf.YARD_CM
            got = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                 human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=0.0,
                                 period=period, clock_secs=secs)
            with self.subTest(period=period, secs=secs):
                self.assertAlmostEqual(got, want, delta=0.6)

        # Before 4th down (downs 1..3), FG_TEST gets plain SC3 range (no -adj, no mu).
        for down in (1, 2, 3):
            got = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                 human=0, caller_ret=lf.CALLER_FG_TEST, down=down, urgency=0.0, period=2, clock_secs=30.0)
            self.assertAlmostEqual(got, sc3_cm, delta=0.5)

    def test_dispatcher_and_other_callers_and_null_guards(self):
        im = _images()
        copy_power, meter, sc3_cm = self._kicker_inputs(0.97, 0.94)   # Aubrey-class (capped at 60 yd)
        self.assertAlmostEqual(sc3_cm / lf.YARD_CM, lf.CAP_YARDS, places=2)

        # Dispatcher caller 0x20B2A6: range + mu (no -adj).
        disp_n = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                human=0, caller_ret=lf.CALLER_DISPATCH, down=4, urgency=0.0, period=1)
        self.assertAlmostEqual(disp_n, sc3_cm + lf.MU_NORMAL * lf.YARD_CM, delta=0.6)
        disp_e = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                human=0, caller_ret=lf.CALLER_DISPATCH, down=4, urgency=0.0, period=2, clock_secs=60.0)
        self.assertAlmostEqual(disp_e, sc3_cm + lf.MU_END_HALF * lf.YARD_CM, delta=0.6)

        # Any other caller (e.g. 0x20A5E6, money_downs 0x14DC528): plain SC3 range.
        for other in (0x0020A5E6, 0x014DC528):
            got = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                 human=0, caller_ret=other, down=4, urgency=0.0, period=2, clock_secs=30.0)
            self.assertAlmostEqual(got, sc3_cm, delta=0.5)

        # Null pointer safety: DOWN_STATE=0 -> plain SC3 range; team_side=0 -> skips adj, keeps mu; CLOCK_STATE=0 -> mu_normal.
        null_down = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                   human=0, caller_ret=lf.CALLER_FG_TEST, down=None, urgency=0.0, period=1)
        self.assertAlmostEqual(null_down, sc3_cm, delta=0.5)
        null_side = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                   human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=None, period=1)
        self.assertAlmostEqual(null_side, sc3_cm + lf.MU_NORMAL * lf.YARD_CM, delta=0.6)
        null_clk = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.94, a=0.97,
                                  human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=0.0, period=2, clock_secs=None)
        self.assertAlmostEqual(null_clk, sc3_cm + lf.ADJ_CM + lf.MU_NORMAL * lf.YARD_CM, delta=0.6)

    def test_0xd0_console_stack_matches_low_stack(self):
        """Console stacks live at 0xD0xxxxxx (negative as signed 32-bit); helper must match bit for bit."""
        im = _images()
        copy_power, meter, _ = self._kicker_inputs(0.79, 0.73)
        for human, caller, period, secs in (
            (1, lf.CALLER_FG_TEST, 1, 300.0),
            (0, lf.CALLER_FG_TEST, 1, 300.0),
            (0, lf.CALLER_FG_TEST, 2, 45.0),
            (0, lf.CALLER_DISPATCH, 2, 45.0),
        ):
            low = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                 human=human, caller_ret=caller, down=4, urgency=0.0, period=period, clock_secs=secs)
            high = self._run_site(im["both"], copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                  human=human, caller_ret=caller, down=4, urgency=0.0, period=period, clock_secs=secs,
                                  stack_va=0xD007F800)
            with self.subTest(human=human, caller=hex(caller), period=period):
                self.assertEqual(high, low)

    def test_effective_fourth_down_kick_threshold_normal_and_end_of_half(self):
        """After FG_TEST subtracts 17 yd (FUN_0018B120 tail) and adds calm adj (-5 yd), verify exact kick decision."""
        im = _images()
        copy_power, meter, sc3_cm = self._kicker_inputs(0.79, 0.73)   # ~54.5 yd kicker
        sc3_yd = sc3_cm / lf.YARD_CM

        def effective_max_kick_yd(image, period, secs):
            raw_cm = self._run_site(image, copy_power=copy_power, meter=meter, b=0.73, a=0.79,
                                    human=0, caller_ret=lf.CALLER_FG_TEST, down=4, urgency=0.0,
                                    period=period, clock_secs=secs)
            # FUN_0018B120 subtracts 17 yd; FG_TEST adds calm adj (-5 yd) and compares against LOS = kick_yd - 17.
            return (raw_cm - lf.ADJ_CM) / lf.YARD_CM

        # Fail-first: SC3-only calm threshold is R - 5 yd (~48.4 yd -> refuses 50 and 52 yd).
        self.assertAlmostEqual(effective_max_kick_yd(im["sc3"], 1, 300.0), sc3_yd - 5.0, delta=0.02)
        self.assertLess(effective_max_kick_yd(im["sc3"], 1, 300.0), 49.0)
        # SC3b calm normal threshold is R - 0.1 yd (~53.3 yd -> kicks 50-53, punts 54+).
        norm = effective_max_kick_yd(im["both"], 1, 300.0)
        self.assertAlmostEqual(norm, sc3_yd + lf.MU_NORMAL, delta=0.02)
        self.assertGreaterEqual(norm, 53.0)
        self.assertLess(norm, 54.0)
        # SC3b Q2 <= 120s threshold is R + 1.5 yd (~54.9 yd -> kicks 54 too).
        endh = effective_max_kick_yd(im["both"], 2, 45.0)
        self.assertAlmostEqual(endh, sc3_yd + lf.MU_END_HALF, delta=0.02)
        self.assertGreaterEqual(endh, 54.5)


if __name__ == "__main__":
    unittest.main()
