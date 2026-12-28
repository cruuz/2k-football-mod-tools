"""Retail pins, composition, record APIs and bounded x86 execution (no game boot)."""
from __future__ import annotations

import hashlib
import importlib.util
from functools import lru_cache
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from tests.i386_toolchain import gnu_as_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "mod_editor"))
from mod_editor.core import nfl2k5_depth_locks as locks
from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_returner_fix as returners
from mod_editor.core import nfl2k5_bump_strength as strength
from mod_editor.core import nfl2k5_depth_chart_rows as rows
from mod_editor.core import nfl2k5_modern_positions as modern
from mod_editor.core import nfl2k5_position_pools as pools
from mod_editor.core import nfl2k5_franchise_practice as practice
from mod_editor.core import nfl2k5_practice_squad as squad
from mod_editor.core import nfl2k5_practice_reserves as reserves
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/noah/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)/default.xbe"
HAVE_CPU = importlib.util.find_spec("unicorn") is not None
HAVE_DISASM = importlib.util.find_spec("capstone") is not None
TEAM, PLAYERS, STACK, STOP = 0x2000000, 0x2100000, 0x3008000, 0x3100000


def record(position=14, rank=0, side=0, bits=0, score=0.5):
    raw = bytearray(84)
    struct.pack_into("<H", raw, 0x28, 0x2A5 | rank << 10 | side << 13)
    raw[0x35], raw[0x52], raw[0x53] = position, bits, 0xA1
    struct.pack_into("<f", raw, 0x36, score)
    return bytes(raw)


def fields(raw):
    word = struct.unpack_from("<H", raw, 0x28)[0]
    return word >> 10 & 7, word >> 13 & 7, raw[0x52]


PAIRED = set(locks.PAIRED_POSITIONS)


def _allocate(priorities, reserved):
    """The compactor's allocator: unlocked players in priority, then roster, order."""
    seats, row = {}, 0
    for priority in range(8):
        for index, tag in priorities:
            if tag != priority:
                continue
            row = next(r for r in range(row, 8) if r == 7 or r not in reserved) if row < 7 else 7
            seats[index] = row
            row += 1
    return seats


def weekly_model(players):
    """Reference model of the weekly rank stage (revision 4) for one club.

    ``players`` are (position, rank, side, lock bits) in pointer order after the
    weekly sort; returns each player's (rank, side). Rank chain: locks seat by
    seat_rows, unlocked players by sorted ordinal. Side chain of a paired
    position: unlocked rank rows 1/2 take priorities 0/1, rows 3..7 their
    number, and the unlocked rank starter is a side lock at row 2. A side
    lock who starts the rank chain is the seat_rows ``starter``."""
    out = [[p[1], p[2]] for p in players]
    for position in range(17):
        group = [i for i, p in enumerate(players) if p[0] == position]
        for chain, bit in ((0, 1), (1, 2)):
            locked, rows, unlocked, starter = [], [], [], None
            for ordinal, i in enumerate(group):
                if players[i][3] & bit:
                    tag = ("lock", out[i][chain])
                elif chain == 0:
                    tag = ("free", min(ordinal, 7))
                elif position not in PAIRED:
                    tag = ("free", out[i][1])
                elif out[i][0] == 0:
                    tag = ("lock", 2)
                else:
                    tag = ("free", out[i][0] - 1 if out[i][0] < 3 else out[i][0])
                if tag[0] == "lock":
                    if chain and out[i][0] == 0:
                        starter = len(locked)
                    locked.append(i)
                    rows.append(tag[1])
                else:
                    unlocked.append((i, tag[1]))
            seats = locks.seat_rows(rows, len(unlocked), starter)
            for i, row in zip(locked, seats):
                out[i][chain] = row
            for i, row in _allocate(unlocked, set(seats)).items():
                out[i][chain] = row
    return [tuple(r) for r in out]


@lru_cache(maxsize=12)
def composition(special, practice_level, locks_first):
    """Both lock orders, retail/SPECIAL, and off/squad/squad+reserves."""
    data = returners.apply(XBE.read_bytes())[0]
    if locks_first:
        data = locks.apply(data)[0]
    if special:
        for mod in (modern, pools, rows):
            data = mod.apply(data)[0]
    if practice_level:
        data = squad.apply(data)[0]
    if practice_level == 2:
        data = practice.apply(data)[0]
        data = reserves.apply(data)[0]
    if not locks_first:
        data = locks.apply(data)[0]
    return data


@lru_cache(maxsize=1)
def V1_PATCHED_XBE():
    """A revision-1 (b775/b776) install: rewrite revision 2's spans with the old bytes."""
    data = bytearray(locks.apply(returners.apply(XBE.read_bytes())[0])[0])
    image = XbeImage(bytes(data))
    for site in locks.sites("retail", 1):
        if site.label == "weekly_all_star_skip":
            continue   # b780 st1: older revisions never owned the loop head's call; the returner fix's stays
        off = image.offset(site.va, len(site.after))
        data[off:off + len(site.after)] = site.after
    for s in strength._sections(bytes(data)):
        data[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(data), s)
    return bytes(data)


@lru_cache(maxsize=1)
def V2_PATCHED_XBE():
    """A revision-2 install (the b777 release candidate before dl3)."""
    data = bytearray(locks.apply(returners.apply(XBE.read_bytes())[0])[0])
    image = XbeImage(bytes(data))
    for site in locks.sites("retail", 2):
        if site.label == "weekly_all_star_skip":
            continue   # b780 st1: older revisions never owned the loop head's call; the returner fix's stays
        off = image.offset(site.va, len(site.before))
        data[off:off + len(site.after)] = site.after
    for s in strength._sections(bytes(data)):
        data[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(data), s)
    return bytes(data)


class RecordTests(unittest.TestCase):
    @unittest.skipUnless(HAVE_DISASM, "Capstone required for call-site proof")
    def test_actual_bench_calls_match_compactor_return_pins(self):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        from capstone.x86 import X86_OP_IMM
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        md.detail = True
        pins = set()
        for arm, expected in ((rows.RETAIL_BENCH, [(0x244452, 0x244457), (0x244471, 0x244476)]),
                              (rows.bench_bytes(), [(0x24445F, 0x244464)])):
            calls = [(ins.address, ins.address + ins.size)
                     for ins in md.disasm(arm, rows.BENCH_VA)
                     if ins.mnemonic == "call" and ins.operands[0].type == X86_OP_IMM
                     and ins.operands[0].imm == locks.COMPACT_VA]
            self.assertEqual(calls, expected)
            pins.update(ret for _call, ret in calls)
        comparisons = {ins.operands[1].imm for ins in md.disasm(locks.PATCHED_COMPACT, locks.COMPACT_VA)
                       if ins.mnemonic == "cmp" and len(ins.operands) == 2
                       and ins.operands[1].type == X86_OP_IMM
                       and rows.BENCH_VA <= ins.operands[1].imm < rows.BENCH_END_VA}
        self.assertEqual(comparisons, pins)

    def test_all_lock_combinations_preserve_every_other_bit(self):
        raw = bytes(range(84))
        for initial in range(256):
            original = raw[:82] + bytes([initial, 0xFF])
            for role, bit in locks.LOCK_BITS.items():
                for enabled in (True, False):
                    result = locks.set_lock(original, role, enabled)
                    self.assertEqual(result[:82] + result[83:], original[:82] + original[83:])
                    self.assertEqual(result[82] ^ original[82], bit if bool(initial & bit) != enabled else 0)
                    self.assertEqual(locks.read_locks(result)[role], enabled)
                    self.assertEqual(locks.set_lock(result, role, enabled), result)
                    obj = rr.PlayerRecord.decode(original)
                    obj.set_depth_lock(role, enabled)
                    self.assertEqual(obj.encode(), result)
                    self.assertEqual(obj.depth_locks, locks.read_locks(result))
        for raw in (b"", bytes(83), bytes(85)):
            with self.assertRaises(locks.DepthLockError):
                locks.read_locks(raw)
        with self.assertRaises(locks.DepthLockError):
            locks.set_lock(bytes(84), "LT")
        with self.assertRaises(locks.DepthLockError):
            locks.set_lock(bytes(84), "rank", 1)

    def test_document_conflicts_transfer_role_and_roundtrip(self):
        from test_nfl2k5_roster_records import synthetic_body
        doc = rr.load_body(synthetic_body())
        players = doc.team_players(0)
        left, right = players[1:3]
        left.record.set("position", 14)
        right.record.set("position", 14)
        left.record.set("depth_rank", 0)
        right.record.set("depth_rank", 0)
        doc.set_depth_lock(left, "rank")
        before = right.record.encode()
        with self.assertRaisesRegex(rr.RosterRecordError, "already has"):
            doc.set_depth_lock(right, "rank")
        self.assertEqual(right.record.encode(), before)
        doc.set_depth_lock(left, "rank", False)
        doc.set_depth_lock(right, "rank")
        left.record.set_depth_lock("rank")  # Deliberately malformed import.
        self.assertEqual(doc.depth_lock_conflicts(0)[0]["role"], "rank")
        left.record.set_depth_lock("rank", False)
        for p in (left, right):
            p.record.set("position", 3)
        doc.set_depth_lock(left, "pr")
        doc.set_depth_lock(right, "pr")
        self.assertFalse(left.record.depth_locks["pr"])
        self.assertTrue(right.record.depth_locks["pr"])
        with self.assertRaises(rr.RosterRecordError):
            doc.set_depth_lock(players[0], "pr")  # QB
        # The normal document encoder persists the pad byte with normal diffs.
        saved = doc.to_body()
        loaded = rr.load_body(saved)
        self.assertEqual(loaded.by_offset[right.offset].record.depth_locks, right.record.depth_locks)
        self.assertTrue(any(change for change in doc.diff()))
        snapshot = doc.membership_snapshot()
        doc.transfer(right, 1, minimum=0)
        self.assertFalse(any(right.record.depth_locks.values()))
        doc.restore_membership(snapshot)
        self.assertTrue(right.record.depth_locks["pr"])

    def test_checked_in_assembly_reproduces_embedded_bytes(self):
        if gnu_as_elf32(link=True) or not shutil.which("objcopy"):
            self.skipTest("optional GNU assembler reproducibility check")
        specs = (("compact", locks.COMPACT_VA, locks.PATCHED_COMPACT),
                 ("weekly", locks.RANK_STAGE_VA, locks.PATCHED_RANK_STAGE),
                 ("swap", locks.SWAP_VA, locks.PATCHED_SWAP),
                 ("kr", locks.KR_SET_VA, locks.PATCHED_KR_SET),
                 ("pr", locks.PR_SET_VA, locks.PATCHED_PR_SET),
                 ("remove", locks.REMOVE_VA, locks.PATCHED_REMOVE),
                 ("panel", locks.PANEL_VA, locks.PATCHED_PANEL),
                 ("human", locks.HUMAN_VA, locks.PATCHED_HUMAN),
                 ("sort", locks.SORT_VA, locks.PATCHED_SORT),
                 ("all_star", locks.ALL_STAR_VA, locks.PATCHED_ALL_STAR))
        with tempfile.TemporaryDirectory() as tmp:
            obj, elf = Path(tmp) / "depth.o", Path(tmp) / "depth.elf"
            subprocess.run(["as", "--32", str(ROOT / "docs/mod_editor/nfl2k5_depth_locks.S"), "-o", str(obj)], check=True, capture_output=True)
            subprocess.run(["ld", "-m", "elf_i386", *[f"--section-start=.depth_{name}={va:#x}" for name, va, _ in specs],
                            "-e", "compact", str(obj), "-o", str(elf)], check=True, capture_output=True)
            for name, _va, expected in specs:
                dest = Path(tmp) / (name + ".bin")
                subprocess.run(["objcopy", "-O", "binary", "--only-section=.depth_" + name, str(elf), str(dest)], check=True, capture_output=True)
                self.assertEqual(dest.read_bytes(), expected, name)


@unittest.skipUnless(XBE.is_file(), "private retail extraction required")
class PatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.patched, cls.receipt = locks.apply(cls.retail)
        cls.special = rows.apply(pools.apply(modern.apply(cls.retail)[0])[0])[0]
        cls.special_patched = locks.apply(cls.special)[0]

    def test_pins_idempotence_only_owned_writes_and_section_digests(self):
        self.assertEqual(hashlib.sha256(self.retail).hexdigest(), locks.RETAIL_SHA256)
        self.assertEqual(locks.status(self.retail), "retail")
        self.assertEqual(locks.status(self.patched), "applied")
        image = XbeImage(self.retail)
        allowed = set()
        for site in locks.sites():
            self.assertEqual(image.read(site.va, len(site.before)), site.before)
            off = image.offset(site.va, len(site.before))
            allowed.update(range(off, off + len(site.before)))
        for s in strength._sections(self.patched):
            if s.raw_size:
                self.assertEqual(s.stored_digest, strength.section_digest(self.patched, s))
            if s.index in self.receipt["sections_repinned"]:
                allowed.update(range(s.header_offset + 36, s.header_offset + 56))
        diff = {i for i, (a, b) in enumerate(zip(self.retail, self.patched)) if a != b}
        self.assertLessEqual(diff, allowed)
        self.assertEqual(len(diff), self.receipt["changed_bytes"])
        self.assertEqual(len(self.retail), len(self.patched))
        again, receipt = locks.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertTrue(receipt["already_applied"])
        self.assertEqual(receipt["changed_bytes"], 0)

    def test_corruptions_partial_patches_context_and_truncation_refuse(self):
        for original in (self.retail, self.patched, self.special, self.special_patched):
            for site in locks.sites(locks.read_any(original)["layout"]):
                for delta in (0, len(site.before) // 2, len(site.before) - 1):
                    broken = bytearray(original)
                    broken[site.va - 0x10000 + delta] ^= 0x40
                    self.assertEqual(locks.status(broken), "foreign", (site.label, delta))
                    before = bytes(broken)
                    with self.assertRaises(locks.DepthLockError):
                        locks.apply(broken)
                    self.assertEqual(broken, before)
            for va in (0x2BDCF0, 0x242BB0, 0x244405, returners.SITE_VA):
                broken = bytearray(original)
                broken[va - 0x10000] ^= 0x40
                self.assertEqual(locks.status(broken), "foreign", hex(va))
        for site in locks.sites():
            partial = bytearray(self.retail)
            partial[site.va - 0x10000:site.va - 0x10000 + len(site.after)] = site.after
            self.assertEqual(locks.status(partial), "foreign")
        for cut in (0, 4, 0x120, 0x250000):
            self.assertEqual(locks.status(self.patched[:cut]), "foreign")
        broken = bytearray(self.retail)
        text_section = XbeImage(self.retail).section(locks.COMPACT_VA)
        struct.pack_into("<I", broken, text_section.header, text_section.flags | 1)
        self.assertEqual(locks.status(broken), "foreign")

    def test_layout_recognition_special_ownership_and_idempotence(self):
        pooled = pools.apply(modern.apply(self.retail)[0])[0]
        for original, layout in ((self.retail, "retail"), (pooled, "retail"), (self.special, "special")):
            with self.subTest(layout=layout, pools=pools.status(original)):
                state = locks.read_any(original)
                self.assertEqual((state["status"], state["stride"], state["layout"]), ("retail", 11, layout))
                patched, receipt = locks.apply(original)
                self.assertEqual(locks.status(patched), "applied")
                self.assertEqual(locks.read_any(patched)["layout"], layout)
                self.assertEqual((receipt["stride"], receipt["layout"]), (11, layout))
                self.assertEqual(len(patched), len(original))
                self.assertEqual(locks.apply(patched)[0], patched)
                self.assertTrue(locks.apply(patched)[1]["already_applied"])
                image = XbeImage(original)
                allowed = set()
                for site in locks.sites(layout):
                    start = image.offset(site.va, len(site.before))
                    allowed.update(range(start, start + len(site.before)))
                for section in strength._sections(patched):
                    self.assertEqual(section.stored_digest, strength.section_digest(patched, section))
                    if section.index in receipt["sections_repinned"]:
                        allowed.update(range(section.header_offset + 36, section.header_offset + 56))
                self.assertTrue(all(i in allowed for i, (a, b) in enumerate(zip(original, patched)) if a != b))

    def test_mixed_layouts_obsolete_stride_and_partial_special_locks_refuse(self):
        from mod_editor.core import nfl2k5_depth_chart_storage as storage
        for original in (self.retail, self.patched, self.special, self.special_patched):
            special = original in (self.special, self.special_patched)
            changes = [("obsolete_stride", modern.STRIDE_INSTRUCTION_VA, bytes.fromhex("6bc00d")),
                       ("wrong_bench", rows.BENCH_VA, rows.RETAIL_BENCH if special else rows.bench_bytes()),
                       ("wrong_swap_chain", rows.SWAP_CHAIN_VA, bytes.fromhex("85c0" if special else "a801")),
                       ("wrong_table", 0x243AED, b"\x8d\x04\xc5" + struct.pack("<I", rows.RETAIL_TABLE_VA if special else rows.TABLE_VA))]
            image = XbeImage(original)
            # Pin each reader/count/title plus storage and the final role record.
            if special:
                for site in (*rows.code_sites(), *rows.title_sites()):
                    changes.append((site.label, site.va, bytes([image.read(site.va, 1)[0] ^ 0x40])))
                for va in (rows.TABLE_VA + 45 * rows.RECORD_SIZE + 0x44, rows.TABLE_END_VA,
                           rows.RETAIL_TABLE_VA, storage.SECTION_VA):
                    changes.append((hex(va), va, bytes([image.read(va, 1)[0] ^ 0x40])))
            for label, va, value in changes:
                with self.subTest(special=special, change=label):
                    broken = bytearray(original)
                    at = image.offset(va, len(value))
                    broken[at:at + len(value)] = value
                    before = bytes(broken)
                    self.assertEqual(locks.read_any(broken)["status"], "foreign")
                    with self.assertRaises(locks.DepthLockError):
                        locks.apply(broken)
                    self.assertEqual(broken, before)
        for site in locks.sites("special"):
            partial = bytearray(self.special)
            at = XbeImage(partial).offset(site.va, len(site.after))
            partial[at:at + len(site.after)] = site.after
            self.assertEqual(locks.status(partial), "foreign", site.label)
            with self.assertRaises(locks.DepthLockError):
                locks.apply(partial)
        with self.assertRaises(locks.DepthLockError):
            locks.sites(13)

    def test_both_lock_orders_with_each_practice_composition(self):
        for special in (False, True):
            for level in (0, 1, 2):
                with self.subTest(special=special, practice_level=level):
                    first, last = (composition(special, level, order) for order in (True, False))
                    self.assertEqual(first, last)
                    self.assertEqual(locks.status(first), "applied")
                    self.assertEqual(rows.status(first), "applied" if special else "retail")
                    self.assertEqual(squad.status(first), "applied" if level else "retail")
                    self.assertEqual(reserves.status(first), "applied" if level == 2 else "retail")
                    self.assertEqual(locks.apply(first)[0], first)

    def test_composition_before_and_after_rows_and_returner_fix(self):
        from mod_editor.core import nfl2k5_depth_chart_rows as rows
        from mod_editor.core import nfl2k5_position_pools as pools
        from mod_editor.core import nfl2k5_modern_positions as modern
        from mod_editor.core import nfl2k5_edge_rename as edge
        finals = []
        for first in (True, False):
            for fix_first in (True, False):
                data = returners.apply(self.retail)[0] if fix_first else self.retail
                if first:
                    data = locks.apply(data)[0]
                for mod in (edge, modern, pools, rows):
                    data = mod.apply(data)[0]
                if not first:
                    data = locks.apply(data)[0]
                if not fix_first:
                    data = returners.apply(data)[0]
                for mod in (locks, returners, rows, pools, modern, edge):
                    self.assertEqual(mod.status(data), "applied", mod.__name__)
                finals.append(data)
        self.assertTrue(all(data == finals[0] for data in finals))


def _random_paired_roster(rng):
    raw = []
    for position in rng.sample(sorted(PAIRED), rng.randint(1, 3)):
        count = rng.choice((1, 2, 3, 3, 4, 4, 5, 6, 8, 9))
        style = rng.random()
        for k in range(count):
            if style < 0.5:
                # 2026 refresh: every player rank+side locked, retail side rows.
                rank, side, bits = min(k, 7), min((2, 0, 1)[k] if k < 3 else k, 7), 3
            elif style < 0.75:
                # Identity rows (rank row = side row), mostly locked.
                rank = side = min(k, 7)
                bits = 3 if rng.random() < 0.8 else 0
            else:
                rank, side, bits = rng.randrange(8), rng.randrange(8), rng.choice((0, 1, 2, 3, 3))
            raw.append(record(position=position, rank=rank, side=side, bits=bits, score=rng.uniform(.4, .95)))
        group = list(range(len(raw) - count, len(raw)))
        for i in rng.sample(group, rng.randint(0, min(2, count - 1))):
            raw[i] = None          # departures (a locked player left)
        for _ in range(rng.choice((0, 0, 1, 1, 2))):   # unlocked arrivals
            raw.append(record(position=position, rank=7, side=7, score=rng.uniform(.4, .99)))
        raw = [r for r in raw if r is not None]
    rng.shuffle(raw)
    return raw


def _assert_starting_slots(case, rows):
    """rows: (position, rank, side, bits). The depth chart slot table's starters
    for paired positions are rank row 0 and side row 0 (side row 1 too for LB
    11 and DT 15): one player may fill only one, and no row may be blank."""
    for position in {r[0] for r in rows}:
        group = [r for r in rows if r[0] == position]
        for chain in (1, 2):
            case.assertEqual(sorted(r[chain] for r in group), [min(i, 7) for i in range(len(group))], (position, rows))
        if position in PAIRED and len(group) > 1:
            lead = [r for r in group if r[1] == 0]
            case.assertEqual(len(lead), 1)
            starters = (0, 1) if position in (11, 15) and len(group) > 2 else (0,)
            case.assertNotIn(lead[0][2], starters, (position, rows))


@lru_cache(maxsize=1)
def V4_PATCHED_XBE():
    """A revision-4 install (beta-77 .. beta-79, the b777 dl4 release; b780 hunt6 added revision 5)."""
    data = bytearray(locks.apply(returners.apply(XBE.read_bytes())[0])[0])
    image = XbeImage(bytes(data))
    for site in locks.sites("retail", 4):
        if site.label == "weekly_all_star_skip":
            continue   # b780 st1: older revisions never owned the loop head's call; the returner fix's stays
        off = image.offset(site.va, len(site.before))
        data[off:off + len(site.after)] = site.after
    for s in strength._sections(bytes(data)):
        data[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(data), s)
    return bytes(data)


@lru_cache(maxsize=1)
def V3_PATCHED_XBE():
    """A revision-3 install (the b777 release candidate with dl3, before dl4)."""
    data = bytearray(locks.apply(returners.apply(XBE.read_bytes())[0])[0])
    image = XbeImage(bytes(data))
    for site in locks.sites("retail", 3):
        if site.label == "weekly_all_star_skip":
            continue   # b780 st1: older revisions never owned the loop head's call; the returner fix's stays
        off = image.offset(site.va, len(site.before))
        data[off:off + len(site.after)] = site.after
    for s in strength._sections(bytes(data)):
        data[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(data), s)
    return bytes(data)


class CPU:
    """Isolated 32-bit instructions. Code pages are protected against writes."""
    def __init__(self, data):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_READ, UC_PROT_EXEC, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP
        self.uc = u = Uc(UC_ARCH_X86, UC_MODE_32)
        self.teams = [TEAM]
        self.human = False
        self.confirmation = 1
        self.compactor_calls = []
        u.mem_map(0x10000, 0xFF0000)
        image = XbeImage(data)
        for s in image.sections:
            if s.raw_size:
                u.mem_write(s.start, data[s.raw:s.raw + s.raw_size])
        for address, code in ((0x246D80, "d94136c3"), (0x246A80, "d94136c20400")):
            # Only rating boundaries are stubbed; returner comparisons, roster
            # pointer swaps, native lookups and the full compactor execute.
            u.mem_write(address, bytes.fromhex(code))
        for s in image.sections:
            if not s.writable:
                lo, hi = s.start & ~4095, (s.end + 4095) & ~4095
                u.mem_protect(lo, hi - lo, UC_PROT_READ | UC_PROT_EXEC)
        for address, size in ((TEAM, 0x10000), (PLAYERS, 0x10000), (STACK & ~0xFFFF, 0x10000), (STOP, 0x1000)):
            u.mem_map(address, size)

        def boundary(cpu, address, _size, _data):
            if address == locks.COMPACT_VA:
                sp = cpu.reg_read(UC_X86_REG_ESP)
                ret = struct.unpack("<I", cpu.mem_read(sp, 4))[0]
                self.compactor_calls.append((ret, cpu.reg_read(UC_X86_REG_EAX)))
            if address not in (0xC4BE0, 0xC4C50, 0x13EC30, 0x14E540):
                return
            if address == 0xC4BE0:
                value = len(self.teams)
            elif address == 0xC4C50:
                value = self.teams[cpu.reg_read(UC_X86_REG_ECX)]
            elif address == 0x13EC30:
                value = int(self.human)
            else:
                value = self.confirmation
            sp = cpu.reg_read(UC_X86_REG_ESP)
            ret = struct.unpack("<I", cpu.mem_read(sp, 4))[0]
            cpu.reg_write(UC_X86_REG_EAX, value)
            cpu.reg_write(UC_X86_REG_ESP, sp + 4)
            cpu.reg_write(UC_X86_REG_EIP, ret)
        u.hook_add(UC_HOOK_CODE, boundary)

    def seed(self, records, order=None, assignments=(0, 0, 0), team=TEAM):
        u = self.uc
        for i, raw in enumerate(records):
            u.mem_write(PLAYERS + i * 84, raw)
        order = list(range(len(records))) if order is None else order
        raw = bytearray(500)
        for i, index in enumerate(order):
            struct.pack_into("<I", raw, i * 4, PLAYERS + index * 84)
        raw[0x11C] = len(order)
        raw[0x194:0x19A] = b"\xff" * 6
        for off, index in zip((0x195, 0x196, 0x199), assignments):
            raw[off] = index
        u.mem_write(team, bytes(raw))

    def run(self, address, *, ecx=TEAM, eax=0, edx=0, esi=0, edi=0, stack_args=(), stop=STOP, budget=400000):
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_ESP, UC_X86_REG_EIP
        u = self.uc
        u.mem_write(STACK, struct.pack("<" + "I" * (1 + len(stack_args)), stop, *stack_args))
        for reg, value in ((UC_X86_REG_ESP, STACK), (UC_X86_REG_EAX, eax), (UC_X86_REG_ECX, ecx), (UC_X86_REG_EDX, edx),
                           (UC_X86_REG_ESI, esi), (UC_X86_REG_EDI, edi)):
            u.reg_write(reg, value)
        u.emu_start(address, stop, count=budget)
        assert u.reg_read(UC_X86_REG_EIP) == stop, f"instruction budget exhausted at {u.reg_read(UC_X86_REG_EIP):#x}"
        return u.reg_read(UC_X86_REG_ESP)

    def player(self, index):
        return bytes(self.uc.mem_read(PLAYERS + index * 84, 84))

    def team(self):
        return bytes(self.uc.mem_read(TEAM, 500))

    def returner_identities(self):
        raw = self.team()
        return tuple((struct.unpack_from("<I", raw, raw[off] * 4)[0] - PLAYERS) // 84
                     for off in (0x195, 0x196, 0x199))


@unittest.skipUnless(XBE.is_file() and HAVE_CPU, "retail extraction and Unicorn required")
class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = XBE.read_bytes()
        cls.patched = locks.apply(returners.apply(cls.retail)[0])[0]

    def test_full_weekly_sort_preserves_lesser_left_and_right_starters(self):
        # Revision 3 (dl3): the rank-locked starter is within the 3-point margin
        # of the rank-unlocked .9 player, so his lock (and row) holds.
        original = [record(rank=0, side=2, bits=1, score=.89), record(rank=1, side=0, bits=2, score=.9),
                    record(rank=2, side=1, score=.6), record(position=13, rank=0, side=2, bits=3, score=.1),
                    record(position=13, rank=1, side=0, bits=3, score=.8), record(position=3, rank=0, side=0, score=.7)]
        cpu = CPU(self.patched)
        cpu.seed(original)
        # Revision 2: a lock keeps its row unless that row would leave a hole. The
        # two fully locked guards (side rows 2/0, the native two-player pattern)
        # therefore seat at side rows 1/0; every other lock keeps its row.
        expected = {}
        for position in (13, 14):
            group = [i for i, raw in enumerate(original) if raw[0x35] == position]
            for chain, bit in ((0, 1), (1, 2)):
                locked = [i for i in group if fields(original[i])[2] & bit]
                starter = next((k for k, i in enumerate(locked) if chain and expected.get((i, 0), fields(original[i])[0]) == 0), None)
                seats = locks.seat_rows([fields(original[i])[chain] for i in locked], len(group) - len(locked), starter)
                expected.update({(i, chain): row for i, row in zip(locked, seats)})
        self.assertEqual(expected[(3, 1)], 1)
        self.assertEqual(expected[(0, 0)], 0)
        for _ in range(3):
            self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
            for (index, chain), row in expected.items():
                self.assertEqual(fields(cpu.player(index))[chain], row, (index, chain))
            for position in (13, 14):
                group = [fields(cpu.player(i)) for i, raw in enumerate(original) if raw[0x35] == position]
                for chain in (0, 1):
                    values = [row[chain] for row in group]
                    self.assertEqual(len(set(values)), len(values))
        self.assertNotEqual(cpu.team()[:len(original) * 4], b"".join(struct.pack("<I", PLAYERS + i * 84) for i in range(len(original))))
        for i, raw in enumerate(original):
            after = cpu.player(i)
            self.assertEqual(after[:40] + after[42:], raw[:40] + raw[42:])
            self.assertEqual(int.from_bytes(after[40:42], "little") & 0x3FF, 0x2A5)

    def test_cpu_management_gate_and_multiple_teams(self):
        raw = [record(rank=0, bits=1, score=.1), record(rank=1, score=.9)]
        cpu = CPU(self.patched)
        cpu.seed(raw)
        cpu.human = True
        before = cpu.team(), [cpu.player(i) for i in range(2)]
        cpu.run(0x2BDCF0)
        # Revision 2: a user club is not ratings-sorted, but it gets the screen
        # compactor's pass: pointer order, locks and the dense rank chain stay,
        # and the two unlocked players' duplicate side row 0 becomes rows 0/1.
        self.assertEqual(cpu.team()[:8], before[0][:8])
        self.assertEqual([fields(cpu.player(i)) for i in range(2)], [(0, 0, 1), (1, 1, 0)])
        for i in range(2):
            self.assertEqual(cpu.player(i)[:40] + cpu.player(i)[42:], before[1][i][:40] + before[1][i][42:])
        compacted = cpu.team(), [cpu.player(i) for i in range(2)]
        cpu.run(0x2BDCF0)
        self.assertEqual((cpu.team(), [cpu.player(i) for i in range(2)]), compacted)
        legacy = CPU(V1_PATCHED_XBE())
        legacy.seed(raw)
        legacy.human = True
        legacy.run(0x2BDCF0)
        self.assertEqual((legacy.team(), [legacy.player(i) for i in range(2)]), before)
        cpu.uc.mem_write(0xE60140, struct.pack("<I", 1))
        cpu.teams.append(TEAM + 500)
        cpu.uc.mem_write(TEAM + 500, bytes(500))
        self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
        # CPU-managed: the .9 unlocked player is 3+ points better than the .1
        # rank-locked one, so revision 3 releases that lock and he starts.
        self.assertEqual(fields(cpu.player(1))[0], 0)
        self.assertEqual(fields(cpu.player(0))[0], 1)
        self.assertEqual(cpu.player(0)[0x52] & 3, 0)
        self.assertNotEqual(cpu.team()[:8], before[0][:8])

    def test_user_swap_locks_only_the_selected_chain_in_both_layouts(self):
        for special in (False, True):
            for level in (0, 1, 2):
                for first in (True, False):
                    data = composition(special, level, first)
                    for chain in range(5 if special else 2):
                        with self.subTest(special=special, practice_level=level, locks_first=first, chain=chain):
                            raw = [record(rank=0, side=2, bits=0xF0), record(rank=1, side=0, bits=0xE0)]
                            cpu = CPU(data)
                            cpu.seed(raw)
                            sp = cpu.run(locks.SWAP_VA, ecx=PLAYERS, esi=PLAYERS + 84, eax=chain, stack_args=(TEAM,))
                            self.assertEqual(sp, STACK + 8)
                            bit = 1 << (chain & 1)
                            for i in range(2):
                                expected = list(fields(raw[i]))
                                expected[chain & 1] = fields(raw[1 - i])[chain & 1]
                                expected[2] |= bit
                                self.assertEqual(fields(cpu.player(i)), tuple(expected))

    def test_confirmed_kr_pr_selection_tracks_identity_after_pointer_sort(self):
        original = [record(position=0, score=.8), record(position=3, rank=2, side=1, score=.2),
                    record(position=3, rank=0, side=2, score=.9), record(position=4, rank=1, side=0, score=.6)]
        cpu = CPU(self.patched)
        cpu.seed(original, assignments=(2, 1, 2))
        cpu.run(locks.KR_SET_VA, esi=PLAYERS + 84, edi=TEAM, stop=0x244499)
        cpu.run(locks.PR_SET_VA, esi=PLAYERS + 84 * 3, edi=TEAM, stop=0x244499)
        self.assertEqual(cpu.returner_identities(), (1, 2, 3))
        self.assertTrue(fields(cpu.player(1))[2] & 4)
        self.assertTrue(fields(cpu.player(2))[2] & 8)
        self.assertTrue(fields(cpu.player(3))[2] & 16)
        for _ in range(3):
            cpu.run(0x2BDCF0)
            self.assertEqual(cpu.returner_identities(), (1, 2, 3))
        # Changing the user's choice removes the previous claim on that team.
        cpu.run(locks.PR_SET_VA, esi=PLAYERS + 84, edi=TEAM, stop=0x244499)
        self.assertFalse(fields(cpu.player(3))[2] & 16)
        cpu.run(0x2BDCF0)
        self.assertEqual(cpu.returner_identities()[2], 1)

    def test_real_returner_confirmation_branches(self):
        from unicorn.x86_const import UC_X86_REG_EBP
        for data in (self.patched, composition(True, 0, True)):
            for confirm in (0, 1):
                for position in (253, 254):
                    cpu = CPU(data)
                    cpu.seed([record(position=3, rank=i, side=i) for i in range(3)])
                    cpu.confirmation = confirm
                    cpu.uc.mem_write(0xC1747C, struct.pack("<I", 1))
                    cpu.uc.reg_write(UC_X86_REG_EBP, position)
                    before = cpu.team(), [cpu.player(i) for i in range(3)]
                    self.assertEqual(cpu.run(0x24432D, esi=PLAYERS + 84, edi=TEAM, stop=0x244499), STACK)
                    if confirm:
                        self.assertTrue(fields(cpu.player(1))[2] & (4 if position == 254 else 16))
                    else:
                        self.assertEqual((cpu.team(), [cpu.player(i) for i in range(3)]), before)

    def test_actual_bench_arms_all_special_roles_in_both_practice_orders(self):
        from unicorn.x86_const import UC_X86_REG_EAX
        ordinary = [(0, 6, 14, 0), (0, 10, 14, 1)]  # LT / RT
        roles = [(unit, slot, position, encoded) for unit, slot, _abbr, _name, position, encoded in rows.ROLE_ROWS]
        for special in (False, True):
            for level in (0, 1, 2):
                for first in (True, False):
                    data = composition(special, level, first)
                    for unit, slot, position, encoded in ordinary + (roles if special else []):
                        chain = encoded & 1
                        for action in ("select", "cancel", "promote"):
                            with self.subTest(special=special, practice_level=level, locks_first=first,
                                              unit=unit, slot=slot, action=action):
                                cpu = CPU(data)
                                raw = [record(position=position, rank=min(i, 7), side=min(i, 7),
                                              bits=0xE0, score=(i + 1) / 10) for i in range(9)]
                                # Keep the other chain locked while promoting an unlocked chain.
                                raw[8] = locks.set_lock(raw[8], "rank" if chain else "side")
                                cpu.seed(raw)
                                cpu.confirmation = int(action == "promote")
                                cpu.uc.mem_write(pools.DC_UNIT_VA, struct.pack("<I", unit))
                                cpu.uc.mem_write(pools.DC_SLOT_VA, struct.pack("<I", slot))
                                before = cpu.team(), [cpu.player(i) for i in range(9)]
                                # Exercise both sides of actual-row > 7, including offsets 1 and 2.
                                displayed = (7 if action == "select" else 8) - (encoded >> 1)
                                stop = rows.BENCH_END_VA if action == "select" else 0x244499
                                self.assertEqual(cpu.run(rows.BENCH_VA, ecx=0, eax=displayed,
                                                         esi=PLAYERS + 8 * 84, edi=TEAM, stop=stop), STACK)
                                if action != "promote":
                                    self.assertEqual((cpu.team(), [cpu.player(i) for i in range(9)]), before)
                                    self.assertEqual(cpu.compactor_calls, [])
                                    if action == "select":
                                        self.assertEqual(cpu.uc.reg_read(UC_X86_REG_EAX), displayed)
                                    continue
                                expected_return = 0x244464 if special else (0x244457 if chain else 0x244476)
                                self.assertEqual(len(cpu.compactor_calls), 1)
                                ret, saved_chain = cpu.compactor_calls[0]
                                self.assertEqual(ret, expected_return)
                                if special:
                                    self.assertEqual(saved_chain, encoded)
                                promoted = fields(cpu.player(8))
                                self.assertLess(promoted[chain], 7)
                                self.assertEqual(promoted[1 - chain], 7)
                                self.assertEqual(promoted[2], 0xE3)
                                # The player's new preference survives the full weekly sorter.
                                self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
                                self.assertEqual(fields(cpu.player(8)), promoted)
                                self.assertEqual(cpu.player(8)[:40] + cpu.player(8)[42:82] + cpu.player(8)[83:],
                                                 raw[8][:40] + raw[8][42:82] + raw[8][83:])

    def test_practice_staging_copies_locked_reserves_without_mutating_sources(self):
        for special in (False, True):
            for first in (True, False):
                for mode, expected_count in ((0, 9), (2, 9), (3, 6)):
                    with self.subTest(special=special, locks_first=first, mode=mode):
                        cpu = CPU(composition(special, 2, first))
                        raw = [record(rank=min(i, 7), side=min(i, 7), bits=0xFF) for i in range(9)]
                        cpu.seed(raw)
                        cpu.uc.mem_write(TEAM + squad.ACTIVE_COUNT, bytes([6]))
                        cpu.uc.mem_write(TEAM + squad.VERSION_OFFSET, bytes([squad.VERSION]))
                        cpu.uc.mem_write(TEAM + squad.COUNT, bytes([3, squad.MARKER]))
                        cpu.uc.mem_write(TEAM + 500, bytes(500))
                        # b780-int (modes2 Q27): league type 2 is Franchise (1, the Tournament, was the old mistaken test value)
                        cpu.uc.mem_write(reserves.LEAGUE_VA, struct.pack("<I", reserves.LEAGUE_FRANCHISE))
                        cpu.uc.mem_write(reserves.MODE_VA, struct.pack("<I", mode))
                        before = bytes(cpu.uc.mem_read(TEAM, 1000)), [cpu.player(i) for i in range(9)]
                        self.assertEqual(cpu.run(reserves.STAGE_VA, edx=TEAM + 500), STACK + 4)
                        self.assertEqual((bytes(cpu.uc.mem_read(TEAM, 1000)), [cpu.player(i) for i in range(9)]), before)
                        self.assertEqual(cpu.uc.mem_read(reserves.TEAM_COPIES[0] + squad.ACTIVE_COUNT, 1)[0], expected_count)
                        for i in range(expected_count):
                            expected = bytearray(raw[i])
                            expected[0x34] = 1  # native disposable-copy side tag
                            self.assertEqual(bytes(cpu.uc.mem_read(reserves.PLAYER_COPIES[0] + i * 84, 84)), expected)

    def test_compactor_seats_locks_without_holes_overflow_and_is_idempotent(self):
        # Revision 2 (b777 mc5): a locked row is kept only while unlocked players
        # can fill every row above it; otherwise the lock moves up, so a team
        # never shows a blank row above its last player.
        for count in (0, 1, 2, 7, 8, 9, 54, 65):
            raw = [record(rank=min(i, 7), side=min(i, 7), bits=3 if i == 0 else 0) for i in range(count)]
            if raw:
                raw[0] = record(rank=6, side=5, bits=3)
            cpu = CPU(self.patched)
            cpu.seed(raw)
            self.assertEqual(cpu.run(locks.COMPACT_VA), STACK + 4)
            if raw:
                self.assertEqual(fields(cpu.player(0)), (min(6, count - 1), min(5, count - 1), 3))
                for chain in (0, 1):
                    rows = sorted(fields(cpu.player(i))[chain] for i in range(count))
                    self.assertEqual(rows, [min(i, 7) for i in range(count)], (count, chain))
            before = [cpu.player(i) for i in range(count)]
            cpu.run(locks.COMPACT_VA)
            self.assertEqual([cpu.player(i) for i in range(count)], before)
            for chain in (0, 1):
                rows = [fields(cpu.player(i))[chain] for i in range(count)]
                normal = [r for r in rows if r < 7]
                self.assertEqual(len(normal), len(set(normal)))
            self.assertTrue(all(max(fields(cpu.player(i))[:2]) <= 7 for i in range(count)))

    def test_departed_locked_starter_leaves_no_blank_row(self):
        # Noah 10/20 (MyCareer, TEN): every HB was locked (2026 refresh) and the
        # rank-0 starter left; the survivors kept ranks 1/2/4, so row 0 was blank.
        raw = [record(position=7, rank=1, side=0, bits=3), record(position=7, rank=4, side=4, bits=3),
               record(position=7, rank=2, side=1, bits=11), record(position=8, rank=0, side=0)]
        for data, rows in ((V1_PATCHED_XBE(), (None, 0, 2, None, 1)), (self.patched, (0, 2, 1, None, None))):
            # (rows of the rank chain; the side chain is checked below)
            cpu = CPU(data)
            cpu.seed(raw)
            self.assertEqual(cpu.run(locks.COMPACT_VA), STACK + 4)
            got = []
            for row in range(5):
                from unicorn.x86_const import UC_X86_REG_EAX
                cpu.run(0x242AE0, ecx=0, edx=TEAM, stack_args=(row, 7, 0))
                player = cpu.uc.reg_read(UC_X86_REG_EAX)
                got.append(None if not player else (player - PLAYERS) // 84)
            self.assertEqual(tuple(got), rows)
        # Spears starts the rank chain, so he is not also the side chain's
        # starter (PWRB): Chestnut and Carter move up, Spears is seated last.
        self.assertEqual([fields(cpu.player(i))[:2] for i in range(3)], [(0, 2), (2, 1), (1, 0)])
        self.assertEqual([fields(cpu.player(i))[2] for i in range(4)], [3, 3, 11, 0])
        before = [cpu.player(i) for i in range(4)]
        cpu.run(locks.COMPACT_VA)
        self.assertEqual([cpu.player(i) for i in range(4)], before)

    def test_weekly_pass_closes_a_user_club_hole(self):
        # A MyCareer club is user-controlled: the native weekly sort skipped it,
        # so its hole stayed until someone opened the depth chart.
        raw = [record(position=7, rank=1, side=0, bits=3, score=.9), record(position=7, rank=4, side=4, bits=3, score=.2),
               record(position=7, rank=2, side=1, bits=3, score=.5)]
        for data, expected in ((V1_PATCHED_XBE(), [(1, 0), (4, 4), (2, 1)]), (self.patched, [(0, 2), (2, 1), (1, 0)])):
            cpu = CPU(data)
            cpu.seed(raw)
            cpu.human = True
            self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
            self.assertEqual([fields(cpu.player(i))[:2] for i in range(3)], expected)

    def test_seating_matches_reference_model_on_random_locked_teams(self):
        rng = random.Random(777)
        for _ in range(40):
            count = rng.choice((1, 2, 3, 5, 9, 20, 53))
            raw = [record(position=rng.choice((3, 7, 14)), rank=rng.randrange(8), side=rng.randrange(8),
                          bits=rng.choice((0, 1, 2, 3))) for _ in range(count)]
            cpu = CPU(self.patched)
            cpu.seed(raw)
            cpu.run(locks.COMPACT_VA)
            for position in (3, 7, 14):
                group = [i for i, r in enumerate(raw) if r[0x35] == position]
                for chain, bit in ((0, 1), (1, 2)):
                    locked = [i for i in group if raw[i][0x52] & bit]
                    starter = next((k for k, i in enumerate(locked) if chain and fields(cpu.player(i))[0] == 0), None)
                    seats = locks.seat_rows([fields(raw[i])[chain] for i in locked], len(group) - len(locked), starter)
                    self.assertEqual([fields(cpu.player(i))[chain] for i in locked], seats)
                    rows = sorted(fields(cpu.player(i))[chain] for i in group)
                    self.assertEqual(rows, [min(i, 7) for i in range(len(group))])
                if len(group) > 1 and all(raw[i][0x52] & 2 for i in group):
                    # The rank chain's starter never also starts the side chain.
                    lead = next(i for i in group if fields(cpu.player(i))[0] == 0)
                    self.assertGreaterEqual(fields(cpu.player(lead))[1], min(2, len(group) - 1))

    def test_ratings_panel_empty_top_row_does_not_divide_by_zero(self):
        # The freeze: FUN_00242E00 divides 10000 by the top row's ratings, which
        # were never stored for an empty top row (#DE at 0x242E53).
        from unicorn import UC_HOOK_INTR, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EIP, UC_X86_REG_EAX
        raw = [record(position=7, rank=1, side=0, bits=3), record(position=7, rank=2, side=1, bits=3)]
        results = {}
        for name, data in (("revision1", V1_PATCHED_XBE()), ("revision2", self.patched)):
            cpu = CPU(data)
            cpu.seed(raw)
            u = cpu.uc
            for va, value in ((0xC174B8, 0), (0xC17478, 1), (0xC17480, 0), (0xC1749C, TEAM),
                              (0xC174C4, 0), (0xC174C8, 0), (0xC174CC, 0)):
                u.mem_write(va, struct.pack("<I", value))
            widget = STACK - 0x2000
            u.mem_write(widget + 0x4C, struct.pack("<I", widget + 0x100))
            faults = []
            u.hook_add(UC_HOOK_INTR, lambda uc, intno, _d: (faults.append(intno), uc.emu_stop()))

            def leaf(uc, address, _size, _data):
                if address in (0x242D80, 0x2F010, 0xE6620):   # bar/text draw and rating leaves
                    sp = uc.reg_read(UC_X86_REG_ESP)
                    ret = struct.unpack("<I", uc.mem_read(sp, 4))[0]
                    uc.reg_write(UC_X86_REG_EAX, 70)
                    uc.reg_write(UC_X86_REG_ESP, sp + 4 + {0x242D80: 8, 0x2F010: 4, 0xE6620: 4}[address])
                    uc.reg_write(UC_X86_REG_EIP, ret)
            u.hook_add(UC_HOOK_CODE, leaf)
            outcome = []
            for row in (0, 1):
                faults.clear()
                try:
                    cpu.run(0x242E00, ecx=row, edx=widget, stack_args=(0,))
                    outcome.append("ok")
                except AssertionError:
                    outcome.append(("fault", tuple(faults), hex(u.reg_read(UC_X86_REG_EIP))))
            results[name] = outcome
        self.assertEqual(results["revision1"][1], ("fault", (0,), "0x242e53"))
        self.assertEqual(results["revision2"], ["ok", "ok"])

    def test_revision1_install_upgrades_in_place(self):
        v1 = V1_PATCHED_XBE()
        self.assertEqual(locks.status(v1), "legacy")
        upgraded, receipt = locks.apply(v1)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt["upgraded_from"], 1)
        self.assertEqual({e["label"] for e in receipt["edits"]},
                         {"compactor", "weekly_rank_stage", "screen_swap", "ratings_panel_guard",
                          "user_club_compact", "weekly_sort_release", "screen_kr"})
        # b780 st1: no weekly_all_star_skip edit, the loop head's call is already the returner fix's (same skip)
        self.assertTrue(locks.apply(upgraded)[1]["already_applied"])

    def test_revision2_install_upgrades_in_place(self):
        v2 = V2_PATCHED_XBE()
        self.assertEqual(locks.read_any(v2)["status"], "legacy")
        self.assertEqual(locks.read_any(v2)["revision"], 2)
        upgraded, receipt = locks.apply(v2)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt["upgraded_from"], 2)
        # b780 hunt6 (revision 5): every older install also gains the all-star skip (swap block + loop head call)
        self.assertEqual({e["label"] for e in receipt["edits"]},
                         {"compactor", "weekly_rank_stage", "weekly_sort_release", "screen_swap", "screen_kr"})   # b780 st1: see revision 1

    def test_revision3_install_upgrades_in_place(self):
        v3 = V3_PATCHED_XBE()
        self.assertEqual((locks.read_any(v3)["status"], locks.read_any(v3)["revision"]), ("legacy", 3))
        upgraded, receipt = locks.apply(v3)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt["upgraded_from"], 3)
        self.assertEqual({e["label"] for e in receipt["edits"]},
                         {"compactor", "weekly_rank_stage", "weekly_sort_release", "screen_swap", "screen_kr"})   # b81 #47k: rev 7 updates weekly_sort_release too
        self.assertTrue(locks.apply(upgraded)[1]["already_applied"])

    def test_revision4_install_upgrades_in_place(self):
        # b780 hunt6 + sub1 + b81 #47k (rev 7): revision-4 install upgrades swap, KR, compactor, rank stage and sort
        v4 = V4_PATCHED_XBE()
        self.assertEqual((locks.read_any(v4)["status"], locks.read_any(v4)["revision"]), ("legacy", 4))
        upgraded, receipt = locks.apply(v4)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt["upgraded_from"], 4)
        self.assertEqual({e["label"] for e in receipt["edits"]},
                         {"compactor", "weekly_rank_stage", "weekly_sort_release", "screen_swap", "screen_kr"})
        self.assertTrue(locks.apply(upgraded)[1]["already_applied"])

    def test_revision5_install_upgrades_in_place(self):
        # b780 sub1 + b81 #47k (rev 7): revision-5 install upgrades KR, compactor, rank stage and sort
        data = bytearray(self.patched)
        image = XbeImage(bytes(data))
        for site in locks.sites("retail", 5):
            if site.label == "weekly_all_star_skip":
                continue
            off = image.offset(site.va, len(site.before))
            data[off:off + len(site.after)] = site.after
        for s in strength._sections(bytes(data)):
            data[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(data), s)
        v5 = bytes(data)
        self.assertEqual((locks.read_any(v5)["status"], locks.read_any(v5)["revision"]), ("legacy", 5))
        upgraded, receipt = locks.apply(v5)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt["upgraded_from"], 5)
        self.assertEqual({e["label"] for e in receipt["edits"]},
                         {"compactor", "weekly_rank_stage", "weekly_sort_release", "screen_kr"})
        self.assertTrue(locks.apply(upgraded)[1]["already_applied"])

    # b777 dl3 (Noah 10/20: a better free-agent signing must start on a CPU club).
    def _weekly(self, raw, data=None, human=False):
        cpu = CPU(self.patched if data is None else data)
        cpu.seed(raw)
        cpu.human = human
        self.assertEqual(cpu.run(0x2BDCF0, budget=2000000), STACK + 4)
        return cpu

    def test_clearly_better_unlocked_signing_displaces_a_locked_starter(self):
        # Locked QB starter .80 and backup .70; an unlocked signing .86 (6 points better).
        raw = [record(position=0, rank=0, side=0, bits=3, score=.80),
               record(position=0, rank=1, side=1, bits=3, score=.70),
               record(position=0, rank=7, side=7, bits=0, score=.86)]
        cpu = self._weekly(raw)
        got = [fields(cpu.player(i)) for i in range(3)]
        self.assertEqual(got[2][0], 0)                      # the signing starts
        self.assertEqual(got[0][0], 1)                      # the old starter is next
        self.assertEqual(got[0][2] & 3, 0)                  # and his locks are released
        self.assertEqual(got[1][0], 2)
        again = [cpu.player(i) for i in range(3)]
        cpu.run(0x2BDCF0, budget=2000000)
        self.assertEqual([cpu.player(i) for i in range(3)], again)   # stays released and stable
        # Revision 2 (the release candidate) kept the locked starter.
        legacy = self._weekly(raw, V2_PATCHED_XBE())
        self.assertEqual(fields(legacy.player(0))[0], 0)
        self.assertEqual(fields(legacy.player(0))[2] & 3, 3)

    def test_margin_keeps_the_locked_starter_against_a_slightly_better_signing(self):
        for score in (.81, .825):
            raw = [record(position=0, rank=0, side=0, bits=3, score=.80),
                   record(position=0, rank=1, side=1, bits=3, score=.70),
                   record(position=0, rank=7, side=7, bits=0, score=score)]
            cpu = self._weekly(raw)
            got = [fields(cpu.player(i)) for i in range(3)]
            self.assertEqual(got[0][0], 0, score)
            self.assertEqual(got[0][2] & 3, 3, score)
            self.assertEqual(got[1][2] & 3, 0, score)   # the .70 backup is 3+ points below: released
            self.assertNotEqual(got[2][0], 0, score)
        # At the margin (3 points) the lock is released.
        raw = [record(position=0, rank=0, side=0, bits=3, score=.75),
               record(position=0, rank=7, side=7, bits=0, score=.75 + locks.MARGIN + 1e-4)]
        cpu = self._weekly(raw)
        self.assertEqual([fields(cpu.player(i))[:1] + (fields(cpu.player(i))[2] & 3,) for i in range(2)], [(1, 0), (0, 0)])

    def test_returner_locks_survive_a_release(self):
        raw = [record(position=7, rank=0, side=2, bits=3 | 4 | 16, score=.70),
               record(position=7, rank=1, side=0, bits=3, score=.60),
               record(position=7, rank=2, side=1, bits=3, score=.55),
               record(position=7, rank=7, side=7, bits=0, score=.90)]
        cpu = self._weekly(raw)
        self.assertEqual(cpu.player(0)[0x52] & 0x1F, 4 | 16)
        self.assertEqual(fields(cpu.player(3))[0], 0)
        ids = cpu.returner_identities()
        self.assertEqual((ids[0], ids[2]), (0, 0))

    def test_unlocked_rank_starter_is_not_also_a_side_starter(self):
        # Noah's save, BAL MLB: a better locked player sits at rank 3, so the
        # unlocked rank-0 player (Wagner) was ordinal 1 and got side row 0 too:
        # MIKE+WILL, refused by the exit check 0x243B50.
        raw = [record(position=11, rank=3, side=3, bits=3, score=.820),
               record(position=11, rank=0, side=0, bits=0, score=.776),
               record(position=11, rank=1, side=2, bits=0, score=.646),
               record(position=11, rank=2, side=1, bits=3, score=.633),
               record(position=11, rank=4, side=4, bits=0, score=.094)]
        for data in (V2_PATCHED_XBE(), self.patched):
            cpu = self._weekly(raw, data)
            got = [fields(cpu.player(i)) for i in range(5)]
            starter = [g for g in got if g[0] == 0]
            self.assertEqual(len(starter), 1)
            ranks, sides = [g[0] for g in got], [g[1] for g in got]
            self.assertEqual(len(set(ranks)), 5)
            self.assertEqual(len(set(sides)), 5)
            if data is self.patched:
                self.assertNotIn(starter[0][1], (0, 1))
            else:
                self.assertIn(starter[0][1], (0, 1))   # the revision-2 double starter

    # b777 dl4 (review ur1, MAJOR 1): revision 3 could still seat an unlocked
    # rank starter in side row 0 or 1 when a lock left that row behind.
    def test_unlocked_rank_starter_never_takes_a_vacated_side_starter_row(self):
        departed = [record(position=11, rank=1, side=1, bits=3, score=.89),
                    record(position=11, rank=2, side=2, bits=3, score=.88),
                    record(position=11, rank=7, side=7, bits=0, score=.90)]
        release = [record(position=11, rank=0, side=0, bits=3, score=.80)] + departed
        for raw, revision4, revision3 in (
                # The departed starter: the signing is the only unlocked player.
                (departed, [(1, 0, 3), (2, 1, 3), (0, 2, 0)], [(1, 1, 3), (2, 2, 3), (0, 0, 0)]),
                # The release rule frees the .80 starter; the signing starts the
                # rank chain, so the freed starter (not the signing) fills side row 0.
                (release, [(3, 0, 0), (1, 1, 3), (2, 3, 3), (0, 2, 0)],
                 [(3, 3, 0), (1, 1, 3), (2, 2, 3), (0, 0, 0)])):
            self.assertEqual([fields(self._weekly(raw).player(i)) for i in range(len(raw))], revision4)
            self.assertEqual([fields(self._weekly(raw, V3_PATCHED_XBE()).player(i)) for i in range(len(raw))], revision3)
            cpu = self._weekly(raw)
            again = [cpu.player(i) for i in range(len(raw))]
            cpu.run(0x2BDCF0, budget=2000000)
            self.assertEqual([cpu.player(i) for i in range(len(raw))], again)   # stable

    def test_deferred_rank_starter_is_seated_after_every_row7_lock(self):
        # Found by the dl4 sweep: two CBs, the other one side-locked at the
        # overflow row 7. The deferred starter was seated among the row-7 locks
        # in roster order and took side row 0 again; it now has its own pass.
        raw = [record(position=4, rank=3, side=7, bits=3, score=.642),
               record(position=4, rank=3, side=1, bits=1, score=.859)]
        self.assertEqual([fields(self._weekly(raw).player(i)) for i in range(2)], [(1, 0, 3), (0, 1, 1)])
        self.assertEqual([fields(self._weekly(raw, V3_PATCHED_XBE()).player(i)) for i in range(2)], [(1, 1, 3), (0, 0, 1)])
        # The revision-2 locked-starter rule on the depth chart screen, same tie.
        raw = [record(position=16, rank=0, side=7, bits=3), record(position=16, rank=1, side=7, bits=3)]
        for data, expected in ((self.patched, [(0, 1, 3), (1, 0, 3)]), (V3_PATCHED_XBE(), [(0, 0, 3), (1, 1, 3)])):
            cpu = CPU(data)
            cpu.seed(raw)
            cpu.run(locks.COMPACT_VA)
            self.assertEqual([fields(cpu.player(i)) for i in range(2)], expected)

    def test_weekly_seating_matches_reference_model_on_random_paired_rosters(self):
        # Random locked/unlocked paired-position rosters (2026-refresh-like
        # layouts with departures, signings and releases, and random rows):
        # no player in two starting slots (rank row 0 and side row 0, or side
        # row 1 for LB/DT), no blank row, and the reference model's rows.
        rng = random.Random(4)
        for _ in range(int(os.environ.get("DL4_SWEEP", "120"))):
            raw = _random_paired_roster(rng)
            cpu = self._weekly(raw)
            order = [(struct.unpack_from("<I", cpu.team(), 4 * k)[0] - PLAYERS) // 84 for k in range(len(raw))]
            after = [fields(cpu.player(i)) for i in order]
            stored = [fields(raw[i]) for i in order]
            model = weekly_model([(raw[i][0x35], stored[k][0], stored[k][1], after[k][2]) for k, i in enumerate(order)])
            self.assertEqual([a[:2] for a in after], model)
            _assert_starting_slots(self, [(raw[i][0x35],) + a for i, a in zip(order, after)])

    def test_weekly_pass_without_locks_is_unchanged_from_revision3(self):
        # Without locks the rank starter is seated where revision 3's side
        # priority 2 put him (row 2, or row 1/0 with two/one players).
        rng = random.Random(6)
        for _ in range(40):
            raw = [record(position=position, rank=rng.randrange(8), side=rng.randrange(8), score=rng.random())
                   for position in rng.sample((0, 3, 4, 7, 11, 13, 14, 15, 16), 4) for _ in range(rng.randint(1, 9))]
            results = []
            for data in (V3_PATCHED_XBE(), self.patched):
                cpu = CPU(data)
                cpu.seed(raw)
                cpu.run(0x2BDCF0, budget=4000000)
                results.append(([cpu.player(i) for i in range(len(raw))], cpu.team()))
            self.assertEqual(results[0], results[1])

    def test_user_club_is_not_released(self):
        raw = [record(position=0, rank=0, side=0, bits=3, score=.60),
               record(position=0, rank=7, side=7, bits=0, score=.95)]
        mine, old = self._weekly(raw, human=True), self._weekly(raw, V2_PATCHED_XBE(), human=True)
        self.assertEqual([mine.player(i) for i in range(2)], [old.player(i) for i in range(2)])
        self.assertEqual(mine.player(0)[0x52] & 3, 3)
        self.assertEqual(fields(mine.player(0))[0], 0)

    def test_sort_order_matches_the_native_sort_on_random_teams(self):
        # The rewritten sort performs the same exchanges as retail: with no
        # unlocked player nothing is released and the pointer order is equal.
        rng = random.Random(3)
        retail = locks.apply(returners.apply(self.retail)[0])[0]
        image = bytearray(retail)
        img = XbeImage(retail)
        off = img.offset(locks.SORT_VA, len(locks.RETAIL_SORT))
        image[off:off + len(locks.RETAIL_SORT)] = locks.RETAIL_SORT
        for _ in range(25):
            n = rng.randint(1, 30)
            raw = [record(position=rng.randint(0, 3), rank=rng.randint(0, 7), side=rng.randint(0, 7),
                          bits=3, score=rng.choice((.5, .6, .61, .7, rng.random()))) for _ in range(n)]
            a, b = CPU(self.patched), CPU(bytes(image))
            for c in (a, b):
                c.seed(raw)
                c.run(0x2BDCF0, budget=4000000)
            self.assertEqual(a.team()[:n * 4], b.team()[:n * 4])
            self.assertEqual([a.player(i) for i in range(n)], [b.player(i) for i in range(n)])

    def test_unlocked_compactor_matches_native_rank_side_on_random_valid_teams(self):
        rng = random.Random(58)
        for count in (1, 2, 9, 54, 65):
            raw = [record(position=rng.randrange(17), rank=rng.randrange(8), side=rng.randrange(8)) for _ in range(count)]
            retail, patched = CPU(self.retail), CPU(self.patched)
            retail.seed(raw)
            patched.seed(raw)
            retail.run(locks.COMPACT_VA)
            patched.run(locks.COMPACT_VA)
            self.assertEqual([retail.player(i) for i in range(count)], [patched.player(i) for i in range(count)])
            self.assertEqual(retail.team(), patched.team())

    def test_bench_callers_set_lock_after_compaction(self):
        for return_address, chain in ((0x244457, 1), (0x244476, 0), *((0x244464, chain) for chain in range(5))):
            cpu = CPU(self.patched)
            raw = [record(rank=min(i, 7), side=min(i, 7)) for i in range(9)]
            selected = bytearray(raw[8])
            word = int.from_bytes(selected[40:42], "little")
            shift = 13 if chain & 1 else 10
            selected[40:42] = ((word & ~(7 << shift)) | (5 << shift)).to_bytes(2, "little")
            raw[8] = bytes(selected)
            cpu.seed(raw)
            self.assertEqual(cpu.run(locks.COMPACT_VA, eax=chain, esi=PLAYERS + 8 * 84, stop=return_address), STACK + 4)
            rank, side, bits = fields(cpu.player(8))
            self.assertEqual(bits, 1 << (chain & 1))
            before = rank if not chain & 1 else side
            cpu.run(0x2BDCF0)
            self.assertEqual(fields(cpu.player(8))[chain & 1], before)

    def test_native_removal_resets_only_departing_record_and_preserves_retail_behavior(self):
        for count in (1, 2, 54, 65):
            for departing in {0, count // 2, count - 1}:
                raw = [record(position=3, rank=min(i, 7), bits=0xFF) for i in range(count)]
                retail, patched = CPU(self.retail), CPU(self.patched)
                for cpu in (retail, patched):
                    cpu.seed(raw, assignments=(0, count - 1, count - 1))
                    self.assertEqual(cpu.run(0xC3A90, eax=TEAM, ecx=departing), STACK + 4)
                self.assertEqual(retail.team(), patched.team())
                for i in range(count):
                    expected = bytearray(retail.player(i))
                    if i == departing:
                        expected[0x52] &= 0xE0
                    self.assertEqual(patched.player(i), bytes(expected))
        cpu = CPU(self.patched)
        cpu.seed([record(bits=0xFF)])
        before = cpu.team(), cpu.player(0)
        cpu.run(0xC3A90, eax=TEAM, ecx=1)
        self.assertEqual((cpu.team(), cpu.player(0)), before)

    def test_full_capacity_sort_locked_returners_without_cpu_fix_and_after_absence(self):
        # Exercise both versions of the returner loop, the final roster slot,
        # overflow, mixed positions, and identity after removing a locked man.
        for data in (locks.apply(self.retail)[0], self.patched):
            cpu = CPU(data)
            raw = [record(position=(3, 4, 13, 14)[i % 4], rank=min(i // 4, 7),
                          side=min(i // 4, 7), score=(i + 1) / 66) for i in range(65)]
            for i, role in ((0, "kr1"), (1, "pr"), (64, "kr2")):
                raw[i] = locks.set_lock(raw[i], role)
            # Revision 3 (dl3) releases a rank lock 3+ points below an unlocked
            # teammate; keep this lock within the margin of the best one (.9545).
            raw[2] = locks.set_lock(record(position=13, score=.95), "rank")
            raw[3] = locks.set_lock(raw[3], "side")
            cpu.seed(raw)
            # b780 st1: the returner fix's exchange store scans the slot list on each store that moves a
            # specialist's slot (worst case here: 964 stores, 0.65 -> 1.16 million instructions)
            self.assertEqual(cpu.run(0x2BDCF0, budget=2000000), STACK + 4)
            self.assertEqual(cpu.returner_identities(), (0, 64, 1))
            self.assertEqual(fields(cpu.player(2))[0], 0)
            self.assertEqual(fields(cpu.player(3))[1], 0)
            team = cpu.team()
            departing = next(i for i in range(65) if struct.unpack_from("<I", team, 4 * i)[0] == PLAYERS)
            cpu.run(0xC3A90, eax=TEAM, ecx=departing)
            self.assertEqual(fields(cpu.player(0))[2], 0)
            cpu.run(0x2BDCF0, budget=2000000)
            self.assertNotEqual(cpu.returner_identities()[0], 0)
            self.assertEqual(cpu.returner_identities()[1:], (64, 1))

    def test_47k_veteran_hb_sort_penalty_rev6_upgrade_and_0xd0_stack(self):
        """b81 #47k (Revision 7): CPU weekly sort discounts veteran halfbacks (pos 7, years pro >= 8) by
        0.08 * min(years_pro - 7, 3) using retail .rdata 0.08f at 0x50B63C, releasing locks and yielding HB1
        seats to younger backs while elite 95+ veterans still start. Verifies Rev 6 -> Rev 7 upgrade and
        execution on a real-console 0xD008000 stack."""
        self.assertEqual(locks.REVISION, 7)
        self.assertEqual(locks.HB_AGE_STEP_VA, 0x50B63C)
        self.assertAlmostEqual(locks.HB_AGE_STEP, 0.08, places=6)

        def hb_rec(score, years_pro, *, pos=7, rank=0, side=0, bits=0):
            raw = bytearray(record(position=pos, rank=rank, side=side, bits=bits, score=score))
            raw[0x25] = (raw[0x25] & ~0x1F) | (years_pro & 0x1F)
            return bytes(raw)

        # Case 1 (Mixon L7): locked 31yo yp=11 79 OVR HB yields HB1 and loses rank lock to yp=1 67 OVR HB
        cpu = CPU(self.patched)
        cpu.seed([hb_rec(0.79, 11, rank=0, bits=1), hb_rec(0.67, 1, rank=1)])
        self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
        self.assertEqual(fields(cpu.player(0)), (1, 0, 0))   # veteran demoted to HB2, rank lock released
        self.assertEqual(fields(cpu.player(1))[0], 0)        # younger back takes HB1

        # Case 2 (Elite Henry/Barkley): yp=11 96 OVR HB (0.96 - 0.24 = 0.72) still beats 67 OVR HB
        cpu = CPU(self.patched)
        cpu.seed([hb_rec(0.96, 11, rank=0), hb_rec(0.67, 1, rank=1)])
        self.assertEqual(cpu.run(0x2BDCF0), STACK + 4)
        self.assertEqual(fields(cpu.player(0))[0], 0)
        self.assertEqual(fields(cpu.player(1))[0], 1)

        # Case 3 (exact step ladder yp 7/8/9/10 and cap at 3 steps, plus non-HB and user-club immunity)
        # yp=7 gets 0 penalty (0.75 > 0.72), yp=8 gets -0.08 (0.79 -> 0.71 < 0.72),
        # yp=9 gets -0.16 (0.87 -> 0.71 < 0.72), yp=10 gets -0.24 (0.95 -> 0.71 < 0.72, 0.97 -> 0.73 > 0.72)
        for yp, vet_score, want_vet_rank in (
            (7, 0.75, 0), (8, 0.79, 1), (8, 0.81, 0),
            (9, 0.87, 1), (9, 0.89, 0), (10, 0.95, 1), (10, 0.97, 0), (14, 0.97, 0),
        ):
            with self.subTest(yp=yp, vet_score=vet_score):
                cpu = CPU(self.patched)
                cpu.seed([hb_rec(vet_score, yp, rank=0), hb_rec(0.72, 2, rank=1)])
                cpu.run(0x2BDCF0)
                self.assertEqual(fields(cpu.player(0))[0], want_vet_rank)

        # Non-HB (WR pos 3) at yp=11 with 0.79 still beats 0.67
        cpu = CPU(self.patched)
        cpu.seed([hb_rec(0.79, 11, pos=3, rank=0), hb_rec(0.67, 1, pos=3, rank=1)])
        cpu.run(0x2BDCF0)
        self.assertEqual(fields(cpu.player(0))[0], 0)

        # User club skips CPU sort: veteran keeps rank 0
        cpu = CPU(self.patched)
        cpu.human = True
        cpu.seed([hb_rec(0.79, 11, rank=0, bits=1), hb_rec(0.67, 1, rank=1)])
        cpu.run(0x2BDCF0)
        self.assertEqual(fields(cpu.player(0))[0], 0)

        # Console 0xD008000 stack (negative signed 32-bit ESP): runs identically
        from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EIP
        cpu = CPU(self.patched)
        d0_stack = 0xD008000
        cpu.uc.mem_map(d0_stack & ~0xFFFF, 0x10000)
        cpu.seed([hb_rec(0.79, 11, rank=0, bits=1), hb_rec(0.67, 1, rank=1)])
        cpu.uc.mem_write(d0_stack, struct.pack("<I", STOP))
        for reg, val in ((UC_X86_REG_ESP, d0_stack), (UC_X86_REG_ECX, TEAM),
                         (UC_X86_REG_EAX, 0), (UC_X86_REG_EDX, 0), (UC_X86_REG_ESI, 0), (UC_X86_REG_EDI, 0)):
            cpu.uc.reg_write(reg, val)
        cpu.uc.emu_start(0x2BDCF0, STOP, count=400000)
        self.assertEqual(cpu.uc.reg_read(UC_X86_REG_EIP), STOP)
        self.assertEqual(cpu.uc.reg_read(UC_X86_REG_ESP), d0_stack + 4)
        self.assertEqual(fields(cpu.player(0)), (1, 0, 0))
        self.assertEqual(fields(cpu.player(1))[0], 0)

        # Revision-6 install reads legacy and upgrades cleanly in place to Revision 7
        v6 = bytearray(self.patched)
        img = XbeImage(bytes(v6))
        for site in locks.sites("retail", 6):
            if site.label == "weekly_all_star_skip":
                continue
            off = img.offset(site.va, len(site.after))
            v6[off:off + len(site.after)] = site.after
        for s in strength._sections(bytes(v6)):
            v6[s.header_offset + 36:s.header_offset + 56] = strength.section_digest(bytes(v6), s)
        self.assertEqual(locks.status(bytes(v6)), "legacy")
        upgraded, receipt = locks.apply(bytes(v6))
        self.assertEqual(receipt["upgraded_from"], 6)
        self.assertEqual(upgraded, self.patched)


if __name__ == "__main__":
    unittest.main()
