"""Static gate: no native cave may write into a 4 KiB page that also executes code.

QEMU/xemu TCG tracks self-modifying code (SMC) at 4 KiB page granularity. Any write
(mov, inc, dec, fstp, fistp, etc.) targeting a 4 KiB page that contains translated
executable instructions triggers ``notdirty_write`` -> ``tb_invalidate_phys_page_fast``
-> ``cpu_loop_exit_restore``. When x87 instructions share a translation block (or page)
with a same-page write, QEMU's lazy x87 ``fpstt`` handling corrupts ``ST(0)`` (the root
cause of the beta 81 preview 9ae8a19c9 passing/receiving/ticker/LNG 122-124 bug in
``nfl2k5_sim_outcomes.kr_line``, and a latent ``fistp`` hazard in
``nfl2k5_sim_qb_injuries.positions``).

Unicorn and KVM do not reproduce this xemu TCG bug. This static gate fails the build
if ANY native code owner writes into a 4 KiB page that executes code.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import (
    nfl2k5_cpu_trades_code as cpu_trades_code,
    nfl2k5_create_pages as create_pages,
    nfl2k5_gadget_play_code as gadget_code,
    nfl2k5_hair_styles as hair_styles,
    nfl2k5_helmet_side_numbers as helmet_sides,
    nfl2k5_my_career_mode as my_career,
    nfl2k5_profile_pages as profile_pages,
    nfl2k5_qb_room_code as qb_room_code,
    nfl2k5_qb_trades_code as qb_trades_code,
    nfl2k5_sim_outcomes as sim_outcomes,
    nfl2k5_sim_outcomes_b81_r4 as sim_outcomes_r4,
    nfl2k5_sim_outcomes_r3 as sim_outcomes_r3,
    nfl2k5_sim_qb_injuries_code as qb_injuries_code,
    nfl2k5_sim_qb_injuries_code_b81_v5 as qb_injuries_code_v5,
    nfl2k5_team_building_code as team_building_code,
    nfl2k5_xbe_space as space,
)
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

PAGE = 0x1000
_FPU_OR_UNMARKED_STORES = (
    "fst", "fstp", "fist", "fistp", "fisttp", "fbstp",
    "fstenv", "fnstenv", "fsave", "fnsave", "fstcw", "fnstcw", "fstsw", "fnstsw",
    "pop", "set",
)


def _is_mem_write(ins: capstone.CsInsn, idx_op: int, op) -> bool:
    if op.type != capstone.x86.X86_OP_MEM:
        return False
    if op.access & capstone.CS_AC_WRITE:
        return True
    if idx_op == 0 and ins.mnemonic.startswith(_FPU_OR_UNMARKED_STORES):
        return True
    return False


def scan_code_region(
    data: bytes,
    base_va: int,
    *,
    code_pages: set[int] | None = None,
    skip_ranges: list[tuple[int, int]] | None = None,
) -> list[tuple[int, str, int]]:
    """Disassemble executable bytes in ``[base_va, base_va + len(data))`` and return
    ``(ins_va, text, target_va)`` for every absolute/indexed memory write whose target
    4 KiB page is in ``code_pages`` (default: the instruction's own 4 KiB page)."""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    skips = sorted(skip_ranges or [])
    hits: list[tuple[int, str, int]] = []
    sz = len(data)
    off = 0
    while off < sz:
        va = base_va + off
        jumped = False
        for a, b in skips:
            if a <= va < b:
                off = b - base_va
                jumped = True
                break
        if jumped:
            continue
        if data[off] == 0xCC:
            off += 1
            continue
        end = sz
        for a, _b in skips:
            if va < a < base_va + end:
                end = a - base_va
        insns = list(md.disasm(data[off:end], va))
        if not insns:
            off += 1
            continue
        for ins in insns:
            off = (ins.address - base_va) + ins.size
            if ins.mnemonic == "int3":
                break
            ins_page = ins.address & ~0xFFF
            watched = {ins_page} if code_pages is None else code_pages
            for idx_op, op in enumerate(ins.operands):
                if not _is_mem_write(ins, idx_op, op):
                    continue
                # Skip struct-offset writes like [eax + 0x10] where disp is a small offset
                disp = op.mem.disp & 0xFFFFFFFF
                if op.mem.base != 0 and disp < 0x10000:
                    continue
                if (disp & ~0xFFF) in watched:
                    hits.append((ins.address, f"{ins.mnemonic} {ins.op_str}", disp))
    return hits


#: Where the read-only table at the end of an owner's code begins. Its bytes are never executed; read as instructions they can
#: look like a write (the hair pieces' row "no slot, slot 5" is FF 05, "inc dword"). branches_into_tables checks the claim.
#: b82: two programs of the menus, whose texts and tables follow their last function (the linker writes the place down, code_end).
READ_ONLY_TABLES = {hair_styles.PIECES_OWNER: hair_styles.PIECES_TABLE, create_pages.OWNER: create_pages.LABELS["code_end"],
                    profile_pages.OWNER: profile_pages.built.LABELS["code_end"],
                    # 12/27: MyCareer's last function (mode_save_label, 22 bytes, tools/mycareer_mode/runtime.S) and then only texts, tables
                    # and packed menus (code_for). final1228b: two words there read as "add byte ptr [eax + 0x14e9d32], dl".
                    my_career.OWNER: my_career.assembly.LABELS["mode_save_label"] + 22}


#: mode_save_label with its two addresses left open: MyCareer's last function, right in front of its tables.
MYCAREER_LAST = re.compile(rb"(?s)\x8b\x0c\xbd\xd0\x33\xaa\x00\x83\x3d....\x02\x75\x05\xb9....\xc3")


def has_its_table(owner: str, blob: bytes) -> bool:
    """False for a MyCareer of an older release (v0.9, the 12/2 preview): its program ends elsewhere, so all of it is read."""
    return owner != my_career.OWNER or bool(MYCAREER_LAST.match(blob, READ_ONLY_TABLES[owner] - 22))


def branches_into(blob: bytes, base_va: int, start_va: int) -> list[str]:
    """Every direct jump or call before ``start_va`` that lands at or behind it, and a missing end before it.

    Tried at every byte. b82: bytes inside an address can read as a jump by chance (desk1225: 81 3D 34 80 4C 01 / 77 19 4C 01,
    "cmp [14C8034], 14C1977", holds "ja"). Where the code reads as ONE row of instructions without a gap up to its end, only
    what starts an instruction of that row counts; any gap, and every byte counts again."""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    end = start_va - base_va
    found = [] if blob[:end].endswith(b"\xcc") or blob[:end].rstrip(b"\xcc")[-3:-2] == b"\xc2" or blob[:end].rstrip(b"\xcc")[-1:] == b"\xc3" \
        else [f"{start_va:#x}: the code before the table does not end"]
    row = list(md.disasm(blob[:end], base_va))
    whole = bool(row) and row[-1].address + row[-1].size == start_va
    starts = {ins.address - base_va for ins in row} if whole else range(end)
    for off in sorted(starts):
        ins = next(md.disasm(blob[off:off + 16], base_va + off, 1), None)
        if ins is not None and (ins.mnemonic == "call" or ins.mnemonic.startswith("j")) and ins.op_str.startswith("0x") \
                and start_va <= int(ins.op_str, 16) < base_va + len(blob):
            found.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
    return found


def scan_xbe(payload: bytes, *, pure_data_pages: set[int] | None = None) -> dict[str, list[tuple[int, str, int]]]:
    """Scan every allocated code owner in a scale-out XBE for writes into any code-bearing
    4 KiB page. ``pure_data_pages`` names pages inside multi-page ``code`` allocations that
    carry zero executable code (verified to have no incoming call/jmp targets and no
    fallthrough from the preceding page)."""
    img = XbeImage(payload)
    lay = space.layout(payload)
    allocs = lay["allocations"]
    data_only = set(pure_data_pages or ())

    # Verify any declared pure_data_pages truly have no fallthrough from the previous page
    code_pages: set[int] = set()
    for a in allocs:
        if a["kind"] != "code":
            continue
        va, sz = a["va"], a["size"]
        for p in range(va & ~0xFFF, (va + sz - 1 + PAGE) & ~0xFFF, PAGE):
            if p not in data_only:
                code_pages.add(p)

    # Also verify no direct call/jmp in any code allocation targets a declared pure_data_page
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    by_owner: dict[str, list[tuple[int, str, int]]] = {}
    for a in allocs:
        if a["kind"] != "code":
            continue
        va, sz = a["va"], a["size"]
        blob = img.read(va, sz)
        # Skip declared pure-data pages when disassembling
        skips = [(p, p + PAGE) for p in data_only if va <= p < va + sz]
        if a["owner"] in READ_ONLY_TABLES and has_its_table(a["owner"], blob):
            table = va + READ_ONLY_TABLES[a["owner"]]
            entered = branches_into(blob, va, table)
            if entered:
                by_owner[a["owner"]] = [(table, f"the table is executed: {row}", table) for row in entered]
                continue
            skips.append((table, va + sz))
        hits = scan_code_region(blob, va, code_pages=code_pages, skip_ranges=skips)
        if hits:
            by_owner[a["owner"]] = hits
    return by_owner


class NoCodePageWritesGate(unittest.TestCase):
    """Every beta 81 native code owner must keep mutable state off executable 4 KiB pages."""

    def test_sim_outcomes_no_code_page_writes(self):
        page_va = space.SIM_OUTCOMES_VA
        blob = sim_outcomes.code_for(page_va)
        labs = sim_outcomes.labels()
        # Non-code read-only constant tables inside the code block
        skips = [
            (page_va + labs["gl_miss"], page_va + labs["gl_miss"] + 32),
            (page_va + labs["kt_yard"], page_va + labs["third_down"]),
            (page_va + labs["td_bounds"], page_va + sim_outcomes.RZ_OFF),
            (page_va + labs["rz_td"], page_va + labs["catch_extend"]),
            (page_va + labs["ext_k"], page_va + sim_outcomes.DATA_OFF),
            (page_va + sim_outcomes.DATA_OFF, page_va + sim_outcomes.CODE_SIZE),
        ]
        hits = scan_code_region(blob, page_va, code_pages={page_va}, skip_ranges=skips)
        self.assertEqual(hits, [], f"nfl2k5_sim_outcomes writes to code page 0x{page_va:x}: {hits[:10]}")
        self.assertNotEqual(sim_outcomes.STATE_VA & ~0xFFF, page_va & ~0xFFF)
        # Fail-first witness: the frozen preview rev 4 code MUST trigger hits on page_va
        r4_blob = sim_outcomes_r4.code_for(page_va)
        r4_hits = scan_code_region(r4_blob, page_va, code_pages={page_va}, skip_ranges=[(page_va + sim_outcomes_r4.DATA_OFF, page_va + sim_outcomes_r4.CODE_SIZE)])
        self.assertGreater(len(r4_hits), 0, "Detector failed to catch frozen rev 4 same-page writes")

    def test_an_address_that_reads_as_a_jump_is_none_and_a_real_jump_is_found(self):
        base, table = 0x15E6D55, bytes.fromhex("666f72200066")
        compare = bytes.fromhex("813d34804c0177194c01")          # cmp dword ptr [0x14c8034], 0x14c1977
        code = compare + b"\x75\x14" + bytes(20) + b"\xc3"       # jnz to the ret; the bytes 77 19 inside the address reach the table
        at = base + len(code)
        self.assertEqual(at, 0x15E6D76)
        self.assertEqual(branches_into(code + table, base, at), [])
        real = compare + b"\x77\x15" + bytes(20) + b"\xc3"       # a real ja into the table
        self.assertEqual(branches_into(real + table, base, at), [f"{base + 10:#x}: ja {at:#x}"])
        gap = b"\x0f\x0b\xff\xff" + compare + b"\x75\x14" + bytes(20) + b"\xc3"      # not readable in one row: every byte counts again
        self.assertTrue(any(": ja " in row for row in branches_into(gap + table, base, base + len(gap))))

    def test_the_hair_pieces_table_is_data_and_their_code_writes_nothing(self):
        """The Experimental build has the owner at 0x1548000, where one table row reads as "inc dword ptr [0x15484b4]"."""
        base, table = 0x1548000, 0x1548000 + hair_styles.PIECES_TABLE
        blob = hair_styles.code_for_pieces(base)
        self.assertEqual(branches_into(blob, base, table), [])
        self.assertEqual(scan_code_region(blob, base, skip_ranges=[(table, base + len(blob))]), [])
        self.assertTrue(all(ins >= table for ins, _text, _target in scan_code_region(blob, base)))
        # the check of the claim itself: a jump into the table, and code that runs into it
        jump = b"\xe9" + (table + 8 - (base + 5)).to_bytes(4, "little")
        self.assertEqual(len(branches_into(jump + blob[5:], base, table)), 1)
        open_end = blob[:hair_styles.PIECES_TABLE - 40] + b"\x90" * 40 + blob[hair_styles.PIECES_TABLE:]
        self.assertTrue(branches_into(open_end, base, table))

    def test_the_menus_texts_and_tables_are_data_and_their_code_writes_nothing(self):
        """12/25, the first whole disc with the menus: a table word behind two texts read as "add byte ptr [eax + 0x163ffe8], dl"."""
        data = 0x1700000
        for owner, blob in ((create_pages, create_pages._program(0x162F000, data, {})), (profile_pages, profile_pages.code_for(0x162F000, data))):
            table = 0x162F000 + READ_ONLY_TABLES[owner.OWNER]
            with self.subTest(owner.OWNER):
                self.assertEqual(branches_into(blob, 0x162F000, table), [])
                self.assertEqual(scan_code_region(blob, 0x162F000, skip_ranges=[(table, 0x162F000 + len(blob))]), [])
                self.assertTrue(all(ins >= table for ins, _text, _target in scan_code_region(blob, 0x162F000)))

    def test_mycareers_texts_and_tables_are_data_and_a_jump_into_them_still_fails(self):
        base, data = 0x14E61B0, 0x14F24B0
        blob = my_career.code_for(base, data)[0]
        table = base + READ_ONLY_TABLES[my_career.OWNER]
        self.assertEqual(branches_into(blob, base, table), [])
        pages = set(range(base & -PAGE, base + len(blob), PAGE))
        self.assertEqual(scan_code_region(blob, base, code_pages=pages, skip_ranges=[(table, base + len(blob))]), [])
        first = my_career.assembly.LABELS["mode_save_label"]
        self.assertTrue(has_its_table(my_career.OWNER, blob))
        self.assertFalse(has_its_table(my_career.OWNER, b"\x90" + blob))         # an older release: no table is assumed
        # the claim is checked, not believed: a jump, a call and a short jump into the tables, and code that runs into them
        for name, code in (("jmp", b"\xe9" + (table + 8 - (base + first + 5)).to_bytes(4, "little")),
                           ("call", b"\xe8" + (table + 200 - (base + first + 5)).to_bytes(4, "little")),
                           ("je", b"\x74\x20")):
            with self.subTest(name):
                changed = blob[:first] + code + blob[first + len(code):]
                self.assertTrue(branches_into(changed, base, table))
        self.assertTrue(branches_into(blob[:table - base - 1] + b"\x90" + blob[table - base:], base, table))
        # and a store of the program itself onto a page with code is still found in front of the tables
        store = b"\x89\x05" + base.to_bytes(4, "little")          # mov [base], eax
        changed = blob[:first] + store + blob[first + len(store):]
        self.assertTrue(scan_code_region(changed, base, code_pages=pages, skip_ranges=[(table, base + len(blob))]))

    def test_sim_outcomes_r3_does_not_write_outcomes_code_page(self):
        code_va = 0x153C200
        blob = sim_outcomes_r3.code_for(code_va)
        hits = scan_code_region(
            blob,
            code_va,
            code_pages={code_va & ~0xFFF, space.SIM_OUTCOMES_VA},
            skip_ranges=[(code_va + sim_outcomes_r3.C_100, code_va + sim_outcomes_r3.CODE_SIZE)],
        )
        self.assertEqual(hits, [], f"nfl2k5_sim_outcomes_r3 writes to code page: {hits[:10]}")

    def test_sim_qb_injuries_no_code_page_writes(self):
        bank = 0x1524000
        blob = bytes(qb_injuries_code._link_authored(bank, 0x14DA000, 0x14F2000, 0x1523080))
        # Page 2 (bank + 0x2000) is pure data; pages 0, 1, 3 are code+rodata
        data_page = bank + 0x2000
        code_pages = {bank, bank + 0x1000, bank + 0x3000}
        hits = scan_code_region(
            blob,
            bank,
            code_pages=code_pages,
            skip_ranges=[
                (data_page, data_page + PAGE),
                (bank + qb_injuries_code.LABELS["ordinary_thresholds"], bank + 0x1200),
                (bank + qb_injuries_code.LABELS["pos_scale"], bank + 0x1900),
                (bank + qb_injuries_code.LABELS["stab_reference"], bank + 0x2000),
                (bank + 0x3B00, bank + 0x3D00),
                (bank + 0x3D80, bank + 0x4000),
            ],
        )
        self.assertEqual(hits, [], f"nfl2k5_sim_qb_injuries writes to code page: {hits[:10]}")
        # Mutable symbols (including indirect private_rng written by 0x48be0/0x48b50) must live on pure-data page 2
        for sym in ("private_rng", "pos_wide", "pos_year", "stab_factor", "stab_sum", "stab_count", "active"):
            off = qb_injuries_code.LABELS[sym]
            self.assertTrue(0x2000 <= off < 0x3000, f"{sym} at {off:#x} is not on pure-data page 2")
        # Fail-first witness: frozen preview QBMEDv5 MUST trigger hits (including fistp on page 1)
        v5_blob = bytes(qb_injuries_code_v5._link_authored(bank, 0x14DA000, 0x14F2000, 0x1523080))
        v5_hits = scan_code_region(v5_blob, bank, code_pages={bank, bank + 0x1000, bank + 0x2000, bank + 0x3000})
        self.assertGreater(len(v5_hits), 0, "Detector failed to catch frozen QBMEDv5 same-page writes")

    def test_qb_room_and_trades_no_code_page_writes(self):
        room_va = space.QB_ROOM_VA
        trades_va = space.QB_TRADES_VA
        tail_va = getattr(space, "QB_ROOM_TAIL_VA", 0x1541000)
        # Page 2 (room_va + 0x2000) must be pure data (no code!)
        code_pages = {room_va, room_va + 0x1000, trades_va, tail_va}
        # Verify qb_room page 2 has no code pieces
        self.assertEqual(getattr(qb_room_code, "CODE_MID", (0, 0))[1], 0, "qb_room still has .text.mid on data page 0x152b000")
        self.assertEqual(getattr(qb_room_code, "CODE_TAIL", (0, 0))[1], 0, "qb_room still has .text.tail on data page 0x152b000")
        room_blob = qb_room_code.page_bytes(room_va, qb_room_code.settings_record(qb_room_code.STAGE_MASK))
        hits = scan_code_region(room_blob, room_va, code_pages=code_pages, skip_ranges=[(room_va + 0x2000, room_va + 0x3000)])
        self.assertEqual(hits, [], f"nfl2k5_qb_room writes to code page: {hits[:10]}")
        tail_blob = qb_room_code.tail_bytes(room_va)
        tail_hits = scan_code_region(tail_blob, tail_va, code_pages=code_pages)
        self.assertEqual(tail_hits, [], f"nfl2k5_qb_room_tail writes to code page: {tail_hits[:10]}")
        trades_blob = qb_trades_code.page_bytes(trades_va, room_va)
        thits = scan_code_region(trades_blob, trades_va, code_pages=code_pages)
        self.assertEqual(thits, [], f"nfl2k5_qb_trades writes to code page: {thits[:10]}")

    def test_cpu_trades_no_code_page_writes(self):
        page_va = space.CPU_TRADES_VA
        blob = cpu_trades_code.page_bytes(page_va, cpu_trades_code.settings_record(cpu_trades_code.STAGE_MASK, p8_ppm=0, p7_ppm=0))
        code_pages = {page_va, page_va + 0x1000}
        hits = scan_code_region(
            blob,
            page_va,
            code_pages=code_pages,
            skip_ranges=[(page_va + cpu_trades_code.CODE_BYTES, page_va + 0x2000)],
        )
        self.assertEqual(hits, [], f"nfl2k5_cpu_trades writes to code page: {hits[:10]}")

    def test_helmet_side_numbers_no_code_page_writes(self):
        page_va = space.HELMET_SIDES_VA
        blob = helmet_sides.code_for(page_va)
        hits = scan_code_region(
            blob,
            page_va,
            code_pages={page_va},
            skip_ranges=[(page_va + helmet_sides.TABLE_OFFSET, page_va + helmet_sides.CODE_SIZE)],
        )
        self.assertEqual(hits, [], f"nfl2k5_helmet_side_numbers writes to code page: {hits[:10]}")
        self.assertNotEqual(helmet_sides.row_va(page_va) & ~0xFFF, page_va & ~0xFFF)

    def test_team_building_pace_no_code_page_writes(self):
        page_va = team_building_code.PAGE_VA
        blob = team_building_code.PAGE
        hits = scan_code_region(
            blob,
            page_va,
            code_pages={page_va},
            skip_ranges=[(page_va, page_va + 0x10)],
        )
        self.assertEqual(hits, [], f"nfl2k5_team_building_pace writes to code page: {hits[:10]}")

    def test_gadget_play_no_code_page_writes(self):
        va = gadget_code.CODE_VA
        blob = gadget_code.TEMPLATE
        hits = scan_code_region(blob, va, code_pages={va & ~0xFFF})
        self.assertEqual(hits, [], f"nfl2k5_gadget_proof writes to code page: {hits[:10]}")


# Pages inside multi-page code allocations that hold no code after the stream-yards fix (d1a6cfc07): the QB injury bank's
# page 2, the QB room's page 2 (its .text.mid/.text.tail moved to the tail page) and team building's scratch pages.
FIXED_PURE_DATA_PAGES = frozenset({0x1526000, 0x152B000, 0x1536000, 0x1537000, 0x1538000, 0x1539000, 0x153A000, 0x153B000})

# ---- the lane's assembly sources: absolute writes must not land in the executable image (stream-franchise's gate) ----

import re as _re

SOURCES = (
    ROOT / "tools/nfl2k5_franchise_autosave.S",
    ROOT / "tools/injured_reserve/stubs.S",
    ROOT / "docs/mod_editor/nfl2k5_front_office_ledger.S",   # b81 FIX-FIRST I12
    ROOT / "docs/mod_editor/nfl2k5_front_office_depth.S",    # b81 FIX-FIRST I07
    ROOT / "docs/mod_editor/nfl2k5_front_office_injuries.S", # b81 review D3 (writes nothing)
)
# The XBE loads at 0x10000 and its executable image ends below the data pages.
CODE_LO = 0x00010000
CODE_HI = 0x004E0000
# Intel syntax (every source above says .intel_syntax): the destination is the FIRST operand. A write instruction
# whose first operand is a memory reference with an absolute displacement ([0xADDR], [reg*4+0xADDR], ...) names that
# address. (The first version of this gate read the LAST operand, the source, so it flagged "mov eax, 0xC4BE0" and
# never saw a real destination.)
WRITE = _re.compile(r"^\s*(?:mov|movs?[bwd]|stos[bwd]|add|sub|and|or|xor|inc|dec|not|neg|shl|shr|sar|fst|fstp|fistp)\s+"
                    r"(?:(?:byte|word|dword|qword)\s+ptr\s+)?\[([^\]]*)\]", _re.MULTILINE | _re.IGNORECASE)
ABSOLUTE = _re.compile(r"0x([0-9a-fA-F]{5,8})")


def memory_destinations(text: str) -> list[int]:
    out = []
    for m in WRITE.finditer(text):
        out += [int(h, 16) for h in ABSOLUTE.findall(m.group(1))]
    return out


class NoAbsoluteWriteIntoLaneExecutableTests(unittest.TestCase):
    def test_the_gate_sees_the_writes_it_checks(self):
        # A synthetic write into .text is rejected by the same range rule.
        self.assertEqual(memory_destinations(" mov dword ptr [0x00016BD1], eax\n"), [0x00016BD1])
        self.assertEqual(memory_destinations(" mov eax, 0xC4BE0\n mov eax, dword ptr [0x00016BD1]\n"), [])
        self.assertTrue(CODE_LO <= 0x00016BD1 < CODE_HI)

    def test_lane_templates_have_no_absolute_write_into_code(self):
        seen = 0
        for path in SOURCES:
            text = path.read_text()
            for address in memory_destinations(text):
                seen += 1
                self.assertFalse(CODE_LO <= address < CODE_HI,
                                 f"{path.name} writes data at code address {address:#x}")
        self.assertGreater(seen, 0, "the gate found no absolute writes to check")



def branch_targets_into(payload: bytes, pages) -> list[tuple[str, int, int]]:
    """Direct call/jmp/jcc in any code allocation whose target lies in one of ``pages`` (outside its own page)."""
    img = XbeImage(payload)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    found = []
    for a in space.layout(payload)["allocations"]:
        if a["kind"] != "code":
            continue
        skips = [(p, p + PAGE) for p in pages if a["va"] <= p < a["va"] + a["size"]]
        blob = img.read(a["va"], a["size"])
        off = 0
        while off < len(blob):
            va = a["va"] + off
            skip = next((b for lo, b in skips if lo <= va < b), None)
            if skip is not None:
                off = skip - a["va"]
                continue
            end = min([lo - a["va"] for lo, _ in skips if lo > va] + [len(blob)])
            insns = list(md.disasm(blob[off:end], va))
            if not insns:
                off += 1
                continue
            for ins in insns:
                off = ins.address - a["va"] + ins.size
                if (ins.mnemonic == "call" or ins.mnemonic.startswith("j")) and ins.operands \
                        and ins.operands[0].type == capstone.x86.X86_OP_IMM:
                    t = ins.operands[0].imm & 0xFFFFFFFF
                    # a target on zero bytes is data decoded as a branch (e.g. a table inside nfl2k5_my_career), not an entry
                    if (t & ~0xFFF) in pages and (t & ~0xFFF) != (ins.address & ~0xFFF) and img.read(t, 2) != b"\0\0":
                        found.append((a["owner"], ins.address, t))
    return found


class WholeExecutableGate(unittest.TestCase):
    """stream-yards (claude-opus-5.5, 12/3): the gate over a whole executable, every code allocation of every owner.

    NFL2K5_B81_PREVIEW_DISC = the beta 81 PREVIEW disc 9ae8a19c9 (default.xbe 88c0e059). Its executable must FAIL the scan
    (fail-first), and the same executable after this branch's in-place owners must scan clean with only the pages named in
    FIXED_PURE_DATA_PAGES treated as data, none of which any code allocation branches into. NFL2K5_V09_RELEASED_XBE (v0.9,
    d78088f9) must scan clean with no exemption at all."""

    def test_v09_released_executable_has_no_code_page_writes(self):
        path = os.environ.get("NFL2K5_V09_RELEASED_XBE")
        if not path or not Path(path).is_file():
            self.skipTest("NFL2K5_V09_RELEASED_XBE not loaded (source b81/env.sh)")
        self.assertEqual(scan_xbe(Path(path).read_bytes()), {})

    def test_preview_fails_and_this_branch_in_place_passes(self):
        disc = os.environ.get("NFL2K5_B81_PREVIEW_DISC")
        if not disc or not Path(disc).is_file():
            self.skipTest("NFL2K5_B81_PREVIEW_DISC not set (the 9ae8a19c9 PREVIEW disc)")
        from mod_editor.core import (mod_build, nfl2k5_cpu_trades as cpu_trades, nfl2k5_franchise_economy as economy,
                                     nfl2k5_gadget_play as gadget, nfl2k5_qb_room as qb_room,
                                     nfl2k5_sim_qb_injuries as qb_injuries, nfl2k5_team_building as team_building)
        preview = mod_build._xbe_bytes(Path(disc))
        before = scan_xbe(preview)
        self.assertGreaterEqual(set(before), {"nfl2k5_sim_outcomes", "nfl2k5_sim_qb_injuries", "nfl2k5_qb_room",
                                              "nfl2k5_cpu_trades", "nfl2k5_helmet_side_numbers", "nfl2k5_gadget_proof",
                                              "nfl2k5_team_building_pace"}, before.keys())
        resources = mod_build._gadget_resources(Path(disc))
        cur = preview
        # integration round 3 (economy revision 15): the preview's economy is revision 14 with the roster_n bytes before
        # stream-roster-logic's one-byte fullback step (depth_step[0][8] 0 -> -1). It reads "legacy", and the in-place chain
        # (mod_build._team_building_edit_payload, _squads_upgrade) upgrades a legacy economy first, so the owners
        # below find it applied. That one byte changes, and revision 16's two windows.
        self.assertEqual(economy.status(preview), "legacy")
        cur, economy_receipt = economy.apply(preview)
        self.assertEqual(economy.status(cur), "applied")
        from mod_editor.core.nfl2k5_bump_strength import _sections
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        digest_bytes = {h + i for h in (x.header_offset + 36 for x in _sections(preview)) for i in range(20)}
        # b82: the preview has MyCareer, so the 19 places that keep MyPlayer from an automatic cut come too: exactly those, taken off
        # for this comparison; the chain below goes on with them
        plain = economy.without_career_pick(cur)
        self.assertEqual((economy.career_pick_status(cur), economy.career_pick_status(plain)), ("applied", "absent"))
        self.assertEqual(economy.with_career_pick(plain), cur)
        changed = [i for i, (a, b) in enumerate(zip(preview, plain)) if a != b]
        step_byte = XbeImage(preview).offset(0x3C0920, 537) + 440      # depth_step[0][8]: 0 -> 0xFF
        self.assertIn(step_byte, changed)
        self.assertEqual((preview[step_byte], cur[step_byte]), (0, 0xFF))
        # integration round 3 (economy revision 16, the fullback on IR): roster_a (fill's call) and sq_c (economy_need16)
        # take revision 16's windows too
        r16 = {XbeImage(preview).offset(va, len(economy.WINDOWS[va])) + i
               for va in set(economy.PREVIOUS_REVISION_15) | set(getattr(economy, "REVISION_17_NEW", ()))   # revision 17's new window
               | set(economy.PREVIOUS_REVISION_17)                                   # and the ones revision 18 rewrote
               for i in range(len(economy.WINDOWS[va]))}
        # revision 19 (a club short of fit men): its one new window and the 6 bytes of kp_pick that call it, nothing else
        r16 |= {XbeImage(preview).offset(economy.R19_WINDOW, len(economy.WINDOWS[economy.R19_WINDOW])) + i
                for i in range(len(economy.WINDOWS[economy.R19_WINDOW]))}
        r16 |= {XbeImage(preview).offset(0x256149, 6) + i for i in range(6)}
        self.assertTrue(r16 & set(changed))
        self.assertEqual([i for i in changed if i != step_byte and i not in digest_bytes and i not in r16], [])
        # integration round 3 (chain order): stream-franchise's injured reserve runtime (the I18/I19 revision) reads
        # "applied" only in the current revision, and the 9ae8a19c9 preview carries the one before it ("previous"). Computer
        # trades, like the quarterback room, need modern injured reserve APPLIED, so a Studio update brings it current
        # first: mod_build._qb_floor_in_place runs ahead of the room and the trades in the in-place route
        # (_edit_installed_sim_qb), exactly as below. Not a special case: the same helper the route calls.
        from mod_editor.core import nfl2k5_injured_reserve as injured_reserve
        self.assertEqual(injured_reserve.status(cur), "previous")
        self.assertIn("Computer trades need modern injured reserve.", cpu_trades.requirements(cur))
        cur, floor_notes = mod_build._qb_floor_in_place(cur)
        self.assertEqual(injured_reserve.status(cur), "applied")
        self.assertEqual(cpu_trades.requirements(cur), [])
        self.assertTrue(floor_notes)
        for step in (team_building.apply, sim_outcomes.apply, sim_outcomes_r3.apply, helmet_sides.apply,
                     lambda p: gadget.apply(p, resources), cpu_trades.apply, qb_room.apply, qb_injuries.apply):
            cur, _ = step(cur)
        self.assertEqual(scan_xbe(cur, pure_data_pages=set(FIXED_PURE_DATA_PAGES)), {})
        self.assertEqual(branch_targets_into(cur, FIXED_PURE_DATA_PAGES), [])


if __name__ == "__main__":
    unittest.main()
