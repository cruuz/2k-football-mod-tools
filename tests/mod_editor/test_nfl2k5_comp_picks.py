"""Tests for WISH W1 compensatory draft picks (nfl2k5_comp_picks + nfl2k5_comp_picks_save).

Covers:
- Fail-first proof on retail default.xbe vs patched default.xbe
- Strict W^X static gate: zero writes into the 4 KiB code page 0x1546000
- Native Unicorn execution on both normal (0x3008000) and console (0xD0040000) stacks:
  FA capture, cut-player exclusion, pairwise cancellation, NFL caps (Rds 3-7, <=4/club, <=32 total),
  draft execution (ON_CLOCK, NEXT_PICK, ROLLOVER), UI Comp markers & summary All-Rounds mapping,
  native F_ORDERS save/load round-trip and legacy-save byte-identical fallback
- Companion validator compatibility and install-order independence (draft_picks, draft_clock, my_career_mode)
- Studio save codec, migration idempotence, and update-v09 executable upgrade
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import sys
import unittest

import capstone

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import (
    mod_build,
    nfl2k5_comp_picks as cp,
    nfl2k5_comp_picks_code as cp_code,
    nfl2k5_comp_picks_save as cp_save,
    nfl2k5_draft_clock as draft_clock,
    nfl2k5_draft_picks as draft_picks,
    nfl2k5_my_career_mode as my_career,
    nfl2k5_xbe_space as space,
)
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

try:
    from unicorn import UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, Uc
    from unicorn.x86_const import (
        UC_X86_REG_EAX,
        UC_X86_REG_EBP,
        UC_X86_REG_EBX,
        UC_X86_REG_ECX,
        UC_X86_REG_EDI,
        UC_X86_REG_EDX,
        UC_X86_REG_EIP,
        UC_X86_REG_ESI,
        UC_X86_REG_ESP,
    )
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False

RETAIL_XBE = os.environ.get("NFL2K5_RETAIL_XBE", "")
V09_XBE = os.environ.get("NFL2K5_V09_RELEASED_XBE", "")

# Mock game memory layout for Unicorn harness
MOCK_CLUB_BASE = 0x02000000   # 32 clubs x 0x200 bytes
MOCK_CLUB_STRIDE = 0x200
MOCK_ROOT_VA = 0x02100000     # league root struct: u32 count, u32 table_ptr
MOCK_PLAYERS_VA = 0x02110000  # 256 player records x 0x54 bytes
MOCK_OFFICE_VA = 0x02200000   # 0x1000 bytes for F_ORDERS front office buffer
MOCK_SENTINEL = 0x02FF0000    # return sentinel address


def _map_xbe_into_uc(uc: Uc, payload: bytes, stack_top: int = 0x03008000) -> None:
    image = XbeImage(payload)
    # Map all XBE sections (page-aligned)
    mapped: set[int] = set()
    for sec in image.sections:
        start = sec.start & ~0xFFF
        end = (max(sec.end, sec.start + sec.raw_size) + 0xFFF) & ~0xFFF
        for page in range(start, end, 0x1000):
            if page not in mapped:
                uc.mem_map(page, 0x1000, UC_PROT_ALL)
                mapped.add(page)
        if sec.raw_size:
            uc.mem_write(sec.start, payload[sec.raw:sec.raw + sec.raw_size])

    # Map mock regions + stack + sentinel
    for base, size in (
        (MOCK_CLUB_BASE, 0x10000),
        (MOCK_ROOT_VA, 0x1000),
        (MOCK_PLAYERS_VA, 0x10000),
        (MOCK_OFFICE_VA, 0x2000),
        (MOCK_SENTINEL, 0x1000),
        ((stack_top - 0x10000) & ~0xFFF, 0x18000),
    ):
        for page in range(base, base + size, 0x1000):
            if page not in mapped:
                uc.mem_map(page, 0x1000, UC_PROT_ALL)
                mapped.add(page)

    # Stub retail helper routines called by comp_picks runtime:
    # 0x000C4C50 CLUB_AT(ecx=club_idx) -> eax = MOCK_CLUB_BASE + ecx * MOCK_CLUB_STRIDE
    #   imul eax, ecx, 0x200; add eax, MOCK_CLUB_BASE; ret
    stub_club_at = b"\x69\xc1" + struct.pack("<I", MOCK_CLUB_STRIDE) + b"\x05" + struct.pack("<I", MOCK_CLUB_BASE) + b"\xc3"
    uc.mem_write(0x000C4C50, stub_club_at)
    # 0x000C4BE0 CLUB_COUNT() -> eax = 32
    uc.mem_write(0x000C4BE0, b"\xb8\x20\x00\x00\x00\xc3")
    # 0x000C4B80 MODE_GET() -> eax = 2 (franchise)
    uc.mem_write(0x000C4B80, b"\xb8\x02\x00\x00\x00\xc3")
    # 0x00246D80 RATING_GET(ecx=player, edx=boosted) -> fld dword [ecx + 0x50]; ret
    # (We store synthetic float rating in unused player tail byte +0x50 in unit tests)
    uc.mem_write(0x00246D80, b"\xd9\x41\x50\xc3")
    # 0x0013EC30 HUMAN(ecx=club) -> eax = 0 (CPU club)
    uc.mem_write(0x0013EC30, b"\x31\xc0\xc3")
    # 0x00325A30 DRAFT_RESET -> xor eax, eax; mov [0xe3c0a8], eax; mov [0xe3c0a4], eax; ret
    uc.mem_write(0x00325A30, b"\x31\xc0\xa3" + struct.pack("<I", 0xE3C0A8) + b"\xa3" + struct.pack("<I", 0xE3C0A4) + b"\xc3")
    # 0x0031E430 RETAIL_ROLLOVER -> ret (we test our wrapper clears completed comp picks)
    uc.mem_write(0x0031E430, b"\xc3")

    # Initialize league globals
    uc.mem_write(0x00B72918, struct.pack("<I", MOCK_ROOT_VA))
    uc.mem_write(MOCK_ROOT_VA, struct.pack("<II", 256, MOCK_PLAYERS_VA))
    uc.mem_write(0x00E576B8, struct.pack("<I", 1))          # year index = 1 (2027)
    uc.mem_write(0x00E3C278, struct.pack("<I", 75300))      # 2026 economy cap ($301.2M / 4k)
    # Retail BANK0: round r, slot s -> club s
    bank0 = bytes(s for _r in range(7) for s in range(32))
    bank1 = bytes((s + 1) % 32 for _r in range(7) for s in range(32))
    uc.mem_write(0x00E3C0B4, bank0 + bank1)


def _call_uc(uc: Uc, va: int, stack_top: int = 0x03008000, *, ecx=0, edx=0, eax=0, ebp=0, edi=0, args=()) -> dict[str, int]:
    esp = stack_top - 0x40
    for val in reversed(args):
        esp -= 4
        uc.mem_write(esp, struct.pack("<I", val & 0xFFFFFFFF))
    esp -= 4
    uc.mem_write(esp, struct.pack("<I", MOCK_SENTINEL))
    uc.reg_write(UC_X86_REG_ESP, esp)
    uc.reg_write(UC_X86_REG_EAX, eax & 0xFFFFFFFF)
    uc.reg_write(UC_X86_REG_ECX, ecx & 0xFFFFFFFF)
    uc.reg_write(UC_X86_REG_EDX, edx & 0xFFFFFFFF)
    uc.reg_write(UC_X86_REG_EBP, ebp & 0xFFFFFFFF)
    uc.reg_write(UC_X86_REG_EDI, edi & 0xFFFFFFFF)
    uc.emu_start(va, MOCK_SENTINEL, timeout=2_000_000, count=500_000)
    return {
        "eax": uc.reg_read(UC_X86_REG_EAX),
        "ebx": uc.reg_read(UC_X86_REG_EBX),
        "ecx": uc.reg_read(UC_X86_REG_ECX),
        "edx": uc.reg_read(UC_X86_REG_EDX),
        "esi": uc.reg_read(UC_X86_REG_ESI),
        "edi": uc.reg_read(UC_X86_REG_EDI),
        "ebp": uc.reg_read(UC_X86_REG_EBP),
        "esp": uc.reg_read(UC_X86_REG_ESP),
    }


def _set_player(uc: Uc, idx: int, *, years_rem: int, years_orig: int, total_val: int, rating: float) -> int:
    va = MOCK_PLAYERS_VA + idx * 0x54
    rec = bytearray(0x54)
    struct.pack_into("<H", rec, 10, total_val)
    rec[0x24] = years_rem & 0x0F
    rec[0x27] = years_orig & 0x0F
    struct.pack_into("<f", rec, 0x50, rating)
    uc.mem_write(va, bytes(rec))
    return va


def _set_club_roster(uc: Uc, club: int, player_vas: list[int]) -> None:
    cva = MOCK_CLUB_BASE + club * MOCK_CLUB_STRIDE
    buf = bytearray(MOCK_CLUB_STRIDE)
    for i, pva in enumerate(player_vas):
        struct.pack_into("<I", buf, i * 4, pva)
    buf[0x11C] = len(player_vas)
    uc.mem_write(cva, bytes(buf))


class CompPicksStaticAndCodecTests(unittest.TestCase):
    def test_code_page_strict_wx_zero_self_writes(self):
        """Static W^X gate: ZERO memory writes on code page 0x1546000 may target 0x1546000..0x1546FFF."""
        blob = cp.code_for(cp.CODE_VA, cp.STATE_VA)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        md.detail = True
        code_page = cp.CODE_VA // 0x1000
        # Skip the 16-byte config header at offset 0 and the trailing rodata UTF-16 strings
        ro_start = min(cp_code.LABELS[k] for k in cp_code.LABELS if k.startswith("comp_str_"))
        hits = []
        for ins in md.disasm(blob[16:ro_start], cp.CODE_VA + 16):
            for idx, op in enumerate(ins.operands):
                if op.type != capstone.x86.X86_OP_MEM:
                    continue
                is_write = bool(op.access & capstone.CS_AC_WRITE) or (
                    idx == 0 and ins.mnemonic.startswith(("fst", "fist", "pop", "set"))
                )
                if not is_write:
                    continue
                disp = op.mem.disp & 0xFFFFFFFF
                if op.mem.base == 0 and disp // 0x1000 == code_page:
                    hits.append((hex(ins.address), f"{ins.mnemonic} {ins.op_str}", hex(disp)))
        self.assertEqual(hits, [], f"W^X violation: writes into code page 0x1546000: {hits}")

    def test_save_codec_roundtrip_caps_and_byte0_preservation(self):
        retail_f_orders = b"".join(struct.pack("<I", i % 32) for i in range(cp_save.F_ORDERS_CELLS))
        # Legacy (all-zero upper bytes) decodes as extension=False
        legacy = cp_save.decode_f_orders(retail_f_orders)
        self.assertFalse(legacy.extension)
        self.assertTrue(legacy.legacy)
        self.assertEqual(legacy.picks, ())

        picks = [
            cp_save.CompPick(year=1, round=2, owner=0),
            cp_save.CompPick(year=1, round=3, owner=5),
            cp_save.CompPick(year=1, round=6, owner=31),
        ]
        ufas = [
            cp_save.UfaOrigin(player_idx=42, former_club=7, rating_q=210),
            cp_save.UfaOrigin(player_idx=1024, former_club=19, rating_q=180),
        ]
        encoded = cp_save.encode_f_orders(retail_f_orders, picks, ufas, award_year=1)
        self.assertEqual(len(encoded), len(retail_f_orders))
        # Byte 0 of EVERY ONE of the 448 dwords must be byte-for-byte identical to retail!
        for cell in range(cp_save.F_ORDERS_CELLS):
            self.assertEqual(encoded[cell * 4], retail_f_orders[cell * 4])

        decoded = cp_save.decode_f_orders(encoded)
        self.assertTrue(decoded.extension)
        self.assertEqual(decoded.award_year, 1)
        self.assertEqual(list(decoded.picks), picks)
        self.assertEqual(list(decoded.ufas), ufas)

        # Corrupt 1 byte in upper stream -> checksum fails closed -> decodes as legacy!
        corrupt = bytearray(encoded)
        corrupt[21] ^= 0x01
        self.assertFalse(cp_save.decode_f_orders(bytes(corrupt)).extension)

        # NFL caps enforced: round < 2 refused; > 4 picks per club refused
        with self.assertRaises(cp_save.CompPicksSaveError):
            cp_save.encode_f_orders(retail_f_orders, [cp_save.CompPick(1, 1, 0)])
        with self.assertRaises(cp_save.CompPicksSaveError):
            cp_save.encode_f_orders(
                retail_f_orders,
                [cp_save.CompPick(1, 2, 3) for _ in range(5)],
            )

    def test_build_script_check_matches_checked_in_template(self):
        from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386
        reason = gnu_ld_elf_i386() or gnu_as_elf32()   # the development-only ELF32 toolchain (not on Windows MinGW or macOS)
        if reason:
            self.skipTest(reason)
        import tools.nfl2k5_comp_picks_build as builder
        target = Path(builder.TARGET).read_text(encoding="utf-8")
        self.assertEqual(builder.generate(), target)


@unittest.skipUnless(RETAIL_XBE and os.path.isfile(RETAIL_XBE), "NFL2K5_RETAIL_XBE not set")
class CompPicksInstallAndOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = Path(RETAIL_XBE).read_bytes()

    def test_apply_idempotent_and_companion_order_independence(self):
        self.assertEqual(cp.status(self.retail), "retail")
        # Order A: draft_clock first, then comp_picks
        dc_first, _ = draft_clock.apply(self.retail)
        both_a, rec_a = cp.apply(dc_first)
        self.assertEqual(rec_a["status"], "applied")
        self.assertEqual(cp.status(both_a), "applied")
        self.assertEqual(draft_clock.status(both_a), "applied")
        self.assertEqual(space.status(both_a), "applied")
        # Idempotence
        both_a2, rec_a2 = cp.apply(both_a)
        self.assertEqual(both_a2, both_a)
        self.assertEqual(rec_a2["status"], "already_applied")

        # Order B: comp_picks first, then draft_clock (existing allocations must not move!)
        cp_first, _ = cp.apply(self.retail)
        both_b, _ = draft_clock.apply(cp_first)
        self.assertEqual(cp.status(both_b), "applied")
        self.assertEqual(draft_clock.status(both_b), "applied")
        self.assertEqual(cp.allocations(both_b)["code"]["va"], cp.CODE_VA)
        self.assertEqual(cp.allocations(both_b)["data"]["va"], cp.STATE_VA)

    @unittest.skipUnless(V09_XBE and os.path.isfile(V09_XBE), "NFL2K5_V09_RELEASED_XBE not set")
    def test_update_v09_upgrades_cleanly_and_preserves_companions(self):
        v09 = Path(V09_XBE).read_bytes()
        self.assertEqual(cp.status(v09), "retail")
        upgraded, rec = mod_build._comp_picks_upgrade(v09)
        self.assertIsNotNone(rec)
        self.assertEqual(rec["status"], "applied")
        self.assertEqual(cp.status(upgraded), "applied")
        self.assertEqual(draft_picks.status(upgraded), "applied")
        self.assertEqual(draft_clock.status(upgraded), "applied")
        self.assertEqual(my_career.status(upgraded), "previous")
        self.assertEqual(space.status(upgraded), "applied")


@unittest.skipUnless(HAS_UNICORN and RETAIL_XBE and os.path.isfile(RETAIL_XBE), "Unicorn or NFL2K5_RETAIL_XBE unavailable")
class CompPicksNativeUnicornTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = Path(RETAIL_XBE).read_bytes()
        cls.patched, _ = cp.apply(cls.retail)

    def _boot(self, payload: bytes, stack_top: int = 0x03008000) -> Uc:
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        _map_xbe_into_uc(uc, payload, stack_top=stack_top)
        return uc

    def test_fail_first_retail_vs_patched_draft_round_extension(self):
        """Fail-first proof: retail NEXT_PICK wraps Round 3 at pick 32; patched extends for comp picks."""
        # 1. Retail XBE: Round 3 (round=2), pick=31 -> NEXT_PICK MUST wrap to round=3, pick=0
        uc_ret = self._boot(self.retail)
        uc_ret.mem_write(0x00E3C0A8, struct.pack("<I", 2))
        uc_ret.mem_write(0x00E3C0A4, struct.pack("<I", 31))
        _call_uc(uc_ret, 0x00325A50)
        self.assertEqual(struct.unpack("<I", uc_ret.mem_read(0x00E3C0A8, 4))[0], 3)
        self.assertEqual(struct.unpack("<I", uc_ret.mem_read(0x00E3C0A4, 4))[0], 0)

        # 2. Patched XBE with 2 Round-3 comp picks (owners 11 and 27):
        uc = self._boot(self.patched)
        # Seed picks via F_ORDERS load (year=1, round=2 -> owners 11, 27)
        retail_fo = b"".join(struct.pack("<I", i % 32) for i in range(cp_save.F_ORDERS_CELLS))
        fo = cp_save.encode_f_orders(
            retail_fo,
            [cp_save.CompPick(1, 2, 11), cp_save.CompPick(1, 2, 27)],
            award_year=1,
        )
        uc.mem_write(MOCK_OFFICE_VA, fo)
        _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_fo_load_stub"], ebp=MOCK_OFFICE_VA)

        # Pick 31 -> NEXT_PICK advances to pick 32 (still round 2!) and ON_CLOCK returns club 11!
        uc.mem_write(0x00E3C0A8, struct.pack("<I", 2))
        uc.mem_write(0x00E3C0A4, struct.pack("<I", 31))
        _call_uc(uc, 0x00325A50)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A8, 4))[0], 2)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A4, 4))[0], 32)
        res = _call_uc(uc, 0x003254D0)
        self.assertEqual(res["eax"], MOCK_CLUB_BASE + 11 * MOCK_CLUB_STRIDE)

        # Pick 32 -> NEXT_PICK advances to pick 33 (still round 2!) and ON_CLOCK returns club 27!
        _call_uc(uc, 0x00325A50)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A8, 4))[0], 2)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A4, 4))[0], 33)
        res = _call_uc(uc, 0x003254D0)
        self.assertEqual(res["eax"], MOCK_CLUB_BASE + 27 * MOCK_CLUB_STRIDE)

        # Pick 33 -> NEXT_PICK wraps cleanly to round 3, pick 0 (retail club 0)!
        _call_uc(uc, 0x00325A50)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A8, 4))[0], 3)
        self.assertEqual(struct.unpack("<I", uc.mem_read(0x00E3C0A4, 4))[0], 0)
        res = _call_uc(uc, 0x003254D0)
        self.assertEqual(res["eax"], MOCK_CLUB_BASE + 0 * MOCK_CLUB_STRIDE)

    def test_fa_formula_cancellation_caps_and_console_stack(self):
        """Run full FA capture -> award -> save/load -> rollover on BOTH 0x3008000 and 0xD0040000 stacks."""
        for stack_top in (0x03008000, 0xD0040000):
            with self.subTest(stack_top=hex(stack_top)):
                uc = self._boot(self.patched, stack_top=stack_top)
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_new_franchise_stub"], stack_top=stack_top)

                # Create expiring UFAs (years_rem=0) & one cut player (years_rem=2)
                # Cap = 75,300 ($301.2M). 1% of cap = 753 game $1k -> 1-yr total_val = 76 ($760k game = $3.04M real).
                # R3 >= 5.0% (total_val >= 377 for 1-yr = $15.1M/yr)
                # R4 >= 3.4% (total_val >= 256 for 1-yr = $10.2M/yr)
                # R5 >= 2.2% (total_val >= 166 for 1-yr = $6.6M/yr)
                # R6 >= 1.3% (total_val >= 98  for 1-yr = $3.9M/yr)
                # R7 >= 0.75% (total_val >= 57 for 1-yr = $2.28M/yr)
                p0 = _set_player(uc, 0, years_rem=0, years_orig=4, total_val=420, rating=0.90)  # Club 0 loss #1 -> R3
                p1 = _set_player(uc, 1, years_rem=0, years_orig=4, total_val=400, rating=0.88)  # Club 0 loss #2 -> R3
                p2 = _set_player(uc, 2, years_rem=0, years_orig=4, total_val=280, rating=0.85)  # Club 0 loss #3 -> R4
                p3 = _set_player(uc, 3, years_rem=0, years_orig=4, total_val=260, rating=0.84)  # Club 0 loss #4 -> R4
                p4 = _set_player(uc, 4, years_rem=0, years_orig=4, total_val=190, rating=0.80)  # Club 0 loss #5 -> capped!
                # Club 1: loses R3 star (p5) + R7 depth (p6), signs R6 player (p7 from Club 2)
                p5 = _set_player(uc, 5, years_rem=0, years_orig=4, total_val=450, rating=0.92)  # Club 1 loss -> R3
                p6 = _set_player(uc, 6, years_rem=0, years_orig=4, total_val=65, rating=0.72)   # Club 1 loss -> R7 (cancelled by p7!)
                p7 = _set_player(uc, 7, years_rem=0, years_orig=4, total_val=110, rating=0.77)  # Club 2 loss -> R6 (signed by Club 1)
                # Club 3: re-signs own expiring UFA (p8) -> should NOT count
                p8 = _set_player(uc, 8, years_rem=0, years_orig=4, total_val=450, rating=0.95)
                # Club 4: loses below-threshold player (p9) + cut player (p10, years_rem=2) -> 0 picks
                p9 = _set_player(uc, 9, years_rem=0, years_orig=4, total_val=30, rating=0.65)
                p10 = _set_player(uc, 10, years_rem=2, years_orig=4, total_val=500, rating=0.93)

                for c in range(32):
                    _set_club_roster(uc, c, [])
                _set_club_roster(uc, 0, [p0, p1, p2, p3, p4])
                _set_club_roster(uc, 1, [p5, p6])
                _set_club_roster(uc, 2, [p7])
                _set_club_roster(uc, 3, [p8])
                _set_club_roster(uc, 4, [p9, p10])

                # Step 1: Capture departing UFAs at Re-signings end
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_capture_ufas"], stack_top=stack_top)

                # Step 2: Simulate Free Agency signings (new 1-year deals on destination clubs)
                for idx, val in [(0, 420), (1, 400), (2, 280), (3, 260), (4, 190),
                                 (5, 450), (6, 65), (7, 110), (8, 450), (9, 30), (10, 500)]:
                    _set_player(uc, idx, years_rem=1, years_orig=1, total_val=val, rating=0.85)
                _set_club_roster(uc, 0, [])
                _set_club_roster(uc, 1, [p7])                       # signed p7 (R6) -> cancels p6 (R7), keeps p5 (R3)!
                _set_club_roster(uc, 2, [p5, p6])                   # signed p5 + p6 (2 gains vs 1 loss -> 0 picks)
                _set_club_roster(uc, 3, [p8])                       # re-signed own UFA -> 0 picks
                _set_club_roster(uc, 4, [])
                _set_club_roster(uc, 10, [p0, p1, p2, p3, p4, p9, p10])  # absorbed Club 0's 5 losses + below-threshold + cut

                # Step 3: Draft start -> award & resolve comp picks
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_draft_start_stub"], stack_top=stack_top)

                # Read state from 0x1547000
                magic, flags, pick_count, award_year = struct.unpack("<IBBH", uc.mem_read(cp.STATE_VA, 8))
                round_counts = list(uc.mem_read(cp.STATE_VA + 8, 7))
                self.assertEqual(magic, 0x534B5043)
                self.assertEqual(award_year, 1)
                # Expected picks: Club 1 gets 1x R3 (p5, 450); Club 0 gets 4 picks (2x R3 + 2x R4; 5th capped!).
                # Total = 5 picks: R1=0, R2=0, R3=3 (owners: 1, 0, 0), R4=2 (owners: 0, 0), R5..7=0!
                self.assertEqual(pick_count, 5)
                self.assertEqual(round_counts, [0, 0, 3, 2, 0, 0, 0])
                # Verify R3 owners ordered by descending APY: Club 1 (450) first, then Club 0 (420), Club 0 (400)
                for slot, exp_owner in enumerate((1, 0, 0)):
                    res = _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_owner_for"],
                                   stack_top=stack_top, ecx=2, edx=32 + slot)
                    self.assertEqual(res["eax"], exp_owner)

                # Step 4: Save to F_ORDERS -> decode with Python codec -> zero state -> reload natively!
                retail_fo = b"".join(struct.pack("<I", i % 32) for i in range(cp_save.F_ORDERS_CELLS))
                uc.mem_write(MOCK_OFFICE_VA, retail_fo)
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_fo_save_stub"], stack_top=stack_top, ebp=MOCK_OFFICE_VA)
                saved_fo = bytes(uc.mem_read(MOCK_OFFICE_VA, cp_save.F_ORDERS_BYTES))
                # Retail byte 0 preserved everywhere
                for cell in range(cp_save.F_ORDERS_CELLS):
                    self.assertEqual(saved_fo[cell * 4], retail_fo[cell * 4])
                py_state = cp_save.decode_f_orders(saved_fo)
                self.assertTrue(py_state.extension)
                self.assertEqual(len(py_state.picks), 5)

                # Clear RAM state & reload natively
                uc.mem_write(cp.STATE_VA, bytes(cp.STATE_SIZE))
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_fo_load_stub"], stack_top=stack_top, ebp=MOCK_OFFICE_VA)
                self.assertEqual(list(uc.mem_read(cp.STATE_VA + 8, 7)), [0, 0, 3, 2, 0, 0, 0])

                # Step 5: Draft rollover clears year 1 picks cleanly
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_draft_rollover_stub"], stack_top=stack_top)
                self.assertEqual(list(uc.mem_read(cp.STATE_VA + 8, 7)), [0, 0, 0, 0, 0, 0, 0])

                # Step 6: Loading a legacy (all-zero upper bytes) save gives clean retail draft
                uc.mem_write(MOCK_OFFICE_VA, retail_fo)
                _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_fo_load_stub"], stack_top=stack_top, ebp=MOCK_OFFICE_VA)
                self.assertEqual(list(uc.mem_read(cp.STATE_VA + 8, 7)), [0, 0, 0, 0, 0, 0, 0])

    def test_ui_comp_formatters_and_summary_all_rounds_mapping(self):
        uc = self._boot(self.patched)
        # Seed 3 comp picks in Rd 3 (round=2) and 1 in Rd 4 (round=3)
        retail_fo = b"".join(struct.pack("<I", i % 32) for i in range(cp_save.F_ORDERS_CELLS))
        fo = cp_save.encode_f_orders(
            retail_fo,
            [cp_save.CompPick(1, 2, 4), cp_save.CompPick(1, 2, 5), cp_save.CompPick(1, 2, 6),
             cp_save.CompPick(1, 3, 9)],
            award_year=1,
        )
        uc.mem_write(MOCK_OFFICE_VA, fo)
        _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_fo_load_stub"], ebp=MOCK_OFFICE_VA)

        # Ticker item formatter: edi=32 -> retail 0xEA3BF0; edi=33 -> comp_str_ticker_item
        r_reg = _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_ticker_item_fmt_stub"], edi=32)
        self.assertEqual(r_reg["edx"], 0x00EA3BF0)
        r_cmp = _call_uc(uc, cp.CODE_VA + cp_code.LABELS["comp_ticker_item_fmt_stub"], edi=33)
        self.assertEqual(r_cmp["edx"], cp.CODE_VA + cp_code.LABELS["comp_str_ticker_item"])

        # Summary All-Rounds mapping: stop at 0x325579 to check (edi=round, ebx=pick)
        # Round lengths: R1=32, R2=32, R3=35, R4=33 -> overall 96 = R3 pick 32 (comp!), overall 99 = R4 pick 0!
        for overall, exp_r, exp_p in [(0, 0, 0), (63, 1, 31), (95, 2, 31), (96, 2, 32), (98, 2, 34), (99, 3, 0)]:
            uc.reg_write(UC_X86_REG_ESP, 0x03007F00)
            uc.reg_write(UC_X86_REG_EDI, 7)
            uc.reg_write(UC_X86_REG_EDX, overall)
            uc.emu_start(0x00325558, 0x00325579, timeout=1_000_000, count=10_000)
            self.assertEqual((uc.reg_read(UC_X86_REG_EDI), uc.reg_read(UC_X86_REG_EBX)), (exp_r, exp_p))


if __name__ == "__main__":
    unittest.main()
