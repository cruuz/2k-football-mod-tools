"""The quarterback room page (beta 81 piece 3): module API, the real linked page in Unicorn, retail call sites.

Every Unicorn case installs page_bytes() at 0x1529000 and enters it through the installed 5-byte call at its retail
site inside the whole executable (retail plus the depth-lock and returner owners, as the depth-lock tests build it),
and compares with the same league entered through the retail call bytes (the old code). Only the native rating
(0x246D80, 0x246A80: the float at player +0x36, as the depth-lock tests stub it) and the club record getters
(0xC7720/0xC7750/0xC7780: a table per club) are stubbed, at their real addresses and with their real conventions.
The club accessor 0xC4C50, the season stat getter 0x14EE40, the standard depth swap 0x242CA0 and the weekly sort
0x2BDCF0 run as retail/standard code.

Retail facts this file relies on (capstone disassembly of the USA retail default.xbe, checked in RetailFacts):
- Weekly advance 0x247D40 (EBP = menu context from 0x247D50): 0x247D5C call 0x2BDCF0 (auto depth); per-club copy loop
  through 0xC4C50; 0x247DCA call 0x2BE020 (injured-reserve pass; site of opening_entry); stage switch through
  0x247AA0; trades 0x2BC960 and games 0xC7CB0 by stage; 0x248010 call 0x323870 (signings, ECX = EBP); 0x24801D
  week + 1 (0xC4E60); 0x248030..0x248073 per club payroll 0xC3F00 and cut 0x2BFBE0; 0x248075 call 0x2BDCF0;
  0x24807A call 0x27EB80 (site of room_entry), then pop edi/esi/ebp/ebx, mov esp,ebp, pop ebp, ret.
- 0x2BE020 begins `push ecx` (a local slot it zeroes at 0x2BE03C before reading) and `call 0xC4BB0`; 0x27EB80 begins
  `sub esp,8`. Neither reads a register or stack argument from its caller and both end in a plain ret, so a stub
  that restores every register and EFLAGS and jumps with the original return address on the stack is transparent.
- 0xC7720/0xC7750/0xC7780 (wins/losses/ties): ECX = club pointer -> EAX; push ebx/esi/edi, walk 22 weeks of the
  schedule grid through 0xC75A0/0xC7620/0xC76A0 (reads only; the one local is their own pushed ECX slot); ECX and
  EDX clobbered.
- 0x14EE40 (season stat): ECX = player, EDX = field -> EAX = movsx word (0 if absent); ESI saved; EDX becomes the
  player's years pro (+0x25 & 31); 0x14E800 walks the player's list at [+0x2C] and matches bit 29 of each word
  against [0xBD7F98] (0 = regular season); it writes nothing.
- 0x246D80 (native sort rating): `push edx; movzx edx,[ecx+0x35]; call 0x246D60; ret`; 0x246D60 ends `ret 4`,
  0x246C00 `ret 8`: ECX = player, EDX = 1 in, one float in ST0 out, EBX/ESI/EDI/EBP preserved, EAX/ECX/EDX
  clobbered; it clamps to 0..1.
- 0xC4C50 (club at index): mode [0xE576A0] 0 -> [root+0x1C] + 500 * index if index < [root+0x18]; other modes ->
  [0xE5786C + 4 * index]; 0 if none. 0x13EC30 = jmp 0xC4D50: the human flag [0xE5775C + 4 * index] (index found
  by 0xC4CA0), which room.c reads directly.
- 0x242CA0 retail exchanges only the row bits (+0x28 & 0x1C00, EAX = 0); the standard depth-lock owner's version
  (nfl2k5_depth_locks screen_swap) also sets bit 0 of +0x52 on both (`or [ecx+0x52],al; or [esi+0x52],al`).
"""
from __future__ import annotations

from functools import lru_cache
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import unittest

from mod_editor.core import nfl2k5_qb_room_code as room
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

if os.environ.get("QB_ROOM_TEST_MODULE"):
    # Run every case against another code module file (e.g. an older commit's template) to show what fails there.
    import importlib.util as _util
    _spec = _util.spec_from_file_location("qb_room_code_under_test", os.environ["QB_ROOM_TEST_MODULE"])
    room = _util.module_from_spec(_spec)
    _spec.loader.exec_module(room)

VA = 0x1529000
OPENING_SITE, ROOM_SITE = 0x247DCA, 0x24807A
OPENING_TARGET, ROOM_TARGET = 0x2BE020, 0x27EB80
ROOT, CLUBS, COACHES, FIX = 0x2000000, 0x2010000, 0x2020000, 0x2030000
PLAYERS, STATS = 0x2100000, 0x2200000
STACK, STOP = 0x3008000, 0x3100000
CLUB_SIZE, PLAYER_SIZE, COACH_SIZE = 500, 0x54, 0xA8
LEAGUE_CLUBS = 34                       # 32 league clubs and the two all-star sides
GENERATORS = ((0xB12680, 448), (0xE5FCA0, 448))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PIECE3_RELOCATIONS = "494ec4257a1e63801377d357f91433b3a9e09b27cb02918e594d243106deb502"   # QB2 R1 bonus (C23-1: ed15b075; C23: 1a0dafd5)
# Stage 4a runs on a real standard Studio build (retail plus every standard owner, slice 1 Realistic): economy_week
# at 0x323870, the practice-squad guard and economy gate in front of 0x322BB0, the smart cut at 0x2BF9A0.
# A private input: the environment names it (b81/env.sh); the shipped file names no host path (release gate).
STANDARD_XBE = Path(os.environ.get("NFL2K5_B81_QB_STANDARD_XBE", "") or "missing-NFL2K5_B81_QB_STANDARD_XBE")
STANDARD_SHA256 = "9f435b380a948c976cf4fe1160a8137a157f7bb93cd202b5fb04d49195c42a6a"
SIGN_SITE, SIGN_RETURN = 0x248010, 0x248015
SIGN_CLUB = 5
FREE_AGENTS, IR_STORE, MENU = 0x2040000, 0x2050000, 0x2060000
LEDGER, LEDGER_CURSOR = 0xE3F070, 0xE3F06C
# The other 51 of a 53-man club, by position (all at or above the smart cut's minimums; G, DT and DE above its keep).
LAYOUT = {1: 1, 2: 1, 3: 6, 4: 6, 5: 2, 6: 2, 7: 3, 8: 1, 9: 3, 10: 3, 11: 3, 12: 2, 13: 4, 14: 4, 15: 5, 16: 5}
ROSTER_CONTRACT, FREE_AGENT_CONTRACT = 0x03000002, 0x01000001
# QB_ROOM_TEST_OLD_CODE=1 enters every case through the retail call bytes (the old code) to show which tests fail
# there; the evidence run in .b77-scratch/b81/qb34/evidence/native keeps that output.
OLD_CODE = os.environ.get("QB_ROOM_TEST_OLD_CODE") == "1"


# ---- Python reference of the rules (DESIGN 2.2 to 2.8), written from the design, not from room.c ----------------
def fmix32(h):
    h ^= h >> 16
    h = h * 0x85EBCA6B & 0xFFFFFFFF
    h ^= h >> 13
    h = h * 0xC2B2AE35 & 0xFFFFFFFF
    return h ^ h >> 16


def draw(words):
    h = 0x51425233
    for word in words:
        h = fmix32(h ^ (word & 0xFFFFFFFF))
    return h % 100000


def tdiv(a, b):
    """C division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def rating10(att, cmp, yds, td, ints):
    """DESIGN 2.2 as corrected by DESIGN_CHANGES C4: one truncating divide per component, the sum rounded."""
    if att <= 0:
        return 0
    clamp = lambda v: max(0, min(2375, v))
    a = clamp(tdiv(cmp * 5000, att) - 1500)
    b = clamp(tdiv(yds * 250, att) - 750)
    c = clamp(tdiv(td * 20000, att))
    e = clamp(2375 - tdiv(ints * 25000, att))
    return (a + b + c + e + 3) // 6


def rating10_design_v1(att, cmp, yds, td, ints):
    """The first integer form of DESIGN 2.2 (cmp * 1000 / att truncated before the x5, the sum floored)."""
    if att <= 0:
        return 0
    clamp = lambda v: max(0, min(2375, v))
    a = clamp((tdiv(cmp * 1000, att) - 300) * 5)
    b = clamp(tdiv(tdiv(yds * 1000, att) - 3000, 4))
    c = clamp(tdiv(td * 20000, att))
    e = clamp(2375 - tdiv(ints * 25000, att))
    return (a + b + c + e) // 6


def coach1000(leadership):
    return 1350 - 600 * (min(99, max(61, leadership)) - 61) // 38


def overall(value):
    return int(struct.unpack("<f", struct.pack("<f", value))[0] * 100 + .5)


# The design's tables as written (hundredths / millionths), and the integer chain of 2.8.
FORM = ((650, 160), (750, 130), (850, 100), (950, 45), (None, 12))
RECORD = {-1: 10, 0: 50, 1: 100, 5: 170}
D2_BASE = {-1: 4000, 0: 12000, 1: 35000, 2: 70000, 3: 100000, 4: 130000, 5: 160000}


def form_of(r10):
    return next(value for limit, value in FORM if limit is None or r10 < limit)


def record_of(d):
    return RECORD[-1] if d <= -1 else RECORD[0] if d == 0 else RECORD[1] if d <= 4 else RECORD[5]


def gapf_of(gap):
    return 150 if gap <= 5 else 100 if gap <= 10 else 50 if gap <= 15 else 15


def d3_threshold(h0, r10, d, g, gap, coach):
    p = h0
    for factor in (form_of(r10), record_of(d), 60 if g <= 3 else 100, gapf_of(gap)):
        p = p * factor // 100
    return p * coach // 1000 // 10


def d2_threshold(d, g, coach, scale=1000):
    p = D2_BASE[max(-1, min(5, d))] * scale // 1000
    p = p * (50 if g == 1 else 100 if g <= 7 else 30) // 100
    return p * coach // 1000 // 10


# ---- module interface -------------------------------------------------------------------------------------------
class PageInterface(unittest.TestCase):
    def test_settings_record_layout_and_refusals(self):
        record = room.settings_record(room.STAGE_D1 | room.STAGE_D4, shadow=True, h0_ppm=12345, d2_scale_milli=900)
        self.assertEqual(record, struct.pack("<8sIIIIII", b"QBROOMv1", 1, 5, 1, 12345, 900, 0))
        # Review F5: the default record carries D3's base from shadow panel P0 (0.0270), which P1 ran at.
        self.assertEqual(room.settings_record(0), struct.pack("<8sIIIIII", b"QBROOMv1", 1, 0, 0, 27000, 1000, 0))
        self.assertEqual((room.H0_PPM, room.D2_SCALE_MILLI), (27000, 1000))
        self.assertEqual(room.parse_settings(record), {"mode": 1, "stages": 5, "shadow": True, "h0_ppm": 12345,
                                                       "d2_scale_milli": 900})
        self.assertEqual(room.parse_settings(room.settings_record(room.STAGE_SIGN | room.STAGE_E2))["stages"], 40)
        self.assertEqual(room.parse_settings(room.settings_record(room.STAGE_FLOOR | room.STAGE_OVER_CAP))["stages"], 192)
        self.assertEqual(room.parse_settings(room.settings_record(STAGE_D3))["stages"], 256)
        for bad in ({"stages": 512}, {"stages": -1}, {"stages": True}, {"stages": 1, "shadow": 1},
                    {"stages": 1, "h0_ppm": 1_000_001}, {"stages": 1, "d2_scale_milli": -1},
                    {"stages": 1, "h0_ppm": 1.5}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                room.settings_record(**bad)
        for bad in (record[:31], b"QBROOMv2" + record[8:], record[:8] + b"\2" + record[9:],
                    record[:28] + b"\1\0\0\0"):
            with self.subTest(record=bad.hex()), self.assertRaises(ValueError):
                room.parse_settings(bad)

    def test_page_layout_relocation_and_sites(self):
        settings = room.settings_record(7)
        page = room.page_bytes(VA, settings, ir_store_va=0x14FD6D0)
        self.assertEqual(len(page), room.PAGE_SIZE)
        self.assertEqual(page[0x2000:0x2020], settings)
        self.assertEqual(page[0x2020:0x2040], struct.pack("<I", 0x14FD6D0) + bytes(28))
        # Counters, the range reserved for code (0x21E0..0x23FF since C23; 0x2200 before), ring, cursor and menu slot are
        # zero in the file; the second code piece starts at 0x2E10 and ends by the page's end, zeros after it.
        tail, size = room.CODE_TAIL
        mid, mid_size = room.CODE_MID
        self.assertEqual((tail, mid, room.CODE_RESERVED), (0x2E10, 0x21E0, (0x21E0, 0x2400)))
        self.assertTrue(0 < size and tail + size <= room.PAGE_SIZE and 0 < mid_size <= 0x220)
        self.assertEqual(page[0x2040:mid], bytes(mid - 0x2040))
        self.assertEqual(page[mid + mid_size:tail], bytes(tail - mid - mid_size))
        self.assertEqual(page[tail + size:], bytes(room.PAGE_SIZE - tail - size))
        self.assertLess(room.CODE_BYTES, 0x2000)
        self.assertEqual(page[room.CODE_BYTES:0x2000], b"\xcc" * (0x2000 - room.CODE_BYTES))
        self.assertTrue(all(o < room.CODE_BYTES or mid <= o and o + 4 <= mid + mid_size
                            or tail <= o and o + 4 <= tail + size for o, *_ in room._RELOCATIONS))
        other = room.page_bytes(VA + 0x10000, settings, ir_store_va=0x14FD6D0)
        differ = {n for n in range(room.PAGE_SIZE) if page[n] != other[n]}
        fields = set()
        for offset, relative, family, _ in room._RELOCATIONS:
            self.assertIn(family, ("page", "stock"))
            if family == "page" and not relative or family == "stock" and relative:
                fields.update(range(offset, offset + 4))
        self.assertTrue(differ <= fields)
        self.assertEqual(room.COUNTERS["opening_passes"], 0x2040)
        self.assertEqual(len(set(room.COUNTERS.values())), len(room.COUNTERS))
        self.assertTrue(all(0x2040 <= at < 0x21E0 and at % 4 == 0 for at in room.COUNTERS.values()))   # 104 slots
        self.assertEqual(room.RING_EVENT.size, 20)
        self.assertEqual(room.RING_OFFSET + room.RING_COUNT * room.RING_EVENT.size, 0x2E00)
        for bad in ((VA + 4, settings), (VA, settings[:31]), (0, settings), (VA, b"\0" * 32)):
            with self.subTest(args=bad), self.assertRaises(ValueError):
                room.page_bytes(*bad)
        listed = list(room.sites(VA, 7))
        self.assertEqual([(name, at, old) for name, at, old, _ in listed],
                         [("pregame_entry", OPENING_SITE, bytes.fromhex("e851620700")),
                          ("end_entry", ROOM_SITE, bytes.fromhex("e8016b0300"))])
        for name, at, old, new in listed:
            self.assertEqual(new[0], 0xE8)
            self.assertEqual(at + 5 + struct.unpack("<i", new[1:])[0], VA + room.LABELS[name])
        self.assertEqual(list(room.sites(VA, 0)), listed)
        signing = list(room.sites(VA, room.STAGE_SIGN))
        floor = list(room.sites(VA, room.STAGE_FLOOR))
        self.assertEqual(floor[:3], signing)
        self.assertEqual([(name, at, old) for name, at, old, _ in floor[3:]],
                         [("stage_entry", 0x248687, bytes.fromhex("e864670300"))])   # floor review F2
        self.assertEqual(signing[:2], listed)
        name, at, old, new = signing[2]
        self.assertEqual((name, at, old), ("sign_entry", 0x248010, bytes.fromhex("e85bb80d00")))
        self.assertEqual(at + 5 + struct.unpack("<i", new[1:])[0], VA + room.LABELS["sign_entry"])
        self.assertEqual(page[room.MENU_SLOT:room.MENU_SLOT + 4], bytes(4))

    def test_stage_4a_is_linked_after_piece_3(self):
        # Piece 3 as reworked after the review (DESIGN addendum 2): its main part (both entries, room.c's code and
        # tables) is 0xF10 bytes with the sha256 and relocations below; D1 sits in the middle piece (page + 0x2200)
        # and its row shift in the tail. 4a and the floor are linked after the main part, so a change in them moves
        # none of it (piece 3 itself changes with room.c: C23 below).
        # (Before the review, 5846655b1's piece 3 was 0x10BC bytes, sha256 2441d02a..., 96 relocations; after it and
        # until C23, 0xF10 bytes, sha256 808e0d12.... C23 changed piece 3: the D3/D4 review fixes and the middle piece
        # moved to 0x21E0, so its calls to decide_d1 moved too; C23-1, the week-1 fall-through, 93388c74 -> 5502ab83,
        # same size.)
        self.assertEqual(room.PIECE3_BYTES, 0xF78)
        self.assertEqual(hashlib.sha256(room._TEMPLATE[:room.PIECE3_BYTES]).hexdigest(),
                         "baed076b5a4a9f21bac430f1613b66fbb0ff2d95f9a4ee4e238357742387ad71")
        inside = [r for r in room._RELOCATIONS if r[0] < room.PIECE3_BYTES]
        self.assertEqual(len(inside), 89)
        self.assertEqual(hashlib.sha256(repr(inside).encode()).hexdigest(), PIECE3_RELOCATIONS)
        for label in ("emergency_pass", "sign_entry", "sign_after"):
            self.assertGreaterEqual(room.LABELS[label], room.PIECE3_BYTES)
        self.assertLess(room.CODE_BYTES, room.CODE_LIMIT)

    def test_authored_template_rebuilds_with_its_development_toolchain(self):
        if not all(shutil.which(tool) for tool in ("gcc", "as", "ld")) or not importlib.util.find_spec("elftools"):
            self.skipTest("development build needs GNU i386 gcc/binutils and pyelftools")
        version = subprocess.run(["gcc", "-dumpfullversion"], capture_output=True, text=True)
        assembler = subprocess.run(["as", "--version"], capture_output=True, text=True)
        if version.stdout.strip() != "13.3.0" or "2.42" not in assembler.stdout.partition("\n")[0]:
            self.skipTest("the checked-in i386 template was generated with GCC 13.3 and GNU binutils 2.42")
        tool = Path(__file__).resolve().parents[2] / "tools/qb_room/build.py"
        subprocess.run([sys.executable, str(tool), "--check"], check=True)

    def test_reference_rating_and_coach_against_the_design_examples(self):
        self.assertEqual(rating10(584, 371, 3781, 26, 12), 883)        # Purdy 88.278 (DESIGN 2.2 said 882)
        self.assertEqual(rating10(436, 244, 2337, 16, 20), 642)        # McCarthy 64.17 (FRANCHISE.md: 64.2)
        self.assertEqual(rating10_design_v1(584, 371, 3781, 26, 12), 882)
        # The largest products the page forms from signed 16-bit stats stay below 2^31.
        self.assertLess(max(32768 * f for f in (5000, 250, 20000, 25000)), 2**31)
        self.assertEqual(rating10(1, 32767, 32767, 32767, 0), (4 * 2375 + 3) // 6)
        self.assertEqual(rating10(1, -32768, -32768, -32768, 32767), 0)
        self.assertEqual([coach1000(x) for x in (40, 61, 83, 99, 120)], [1350, 1350, 1003, 750, 750])


# ---- retail facts -----------------------------------------------------------------------------------------------
class RetailFacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.image = XbeImage(retail_bytes())

    def calls(self, start, end):
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        return [(i.address, int(i.op_str, 16)) for i in md.disasm(bytes(self.image.read(start, end - start)), start)
                if i.mnemonic == "call" and i.op_str.startswith("0x")]

    def test_weekly_advance_call_order_and_both_sites(self):
        if not importlib.util.find_spec("capstone"):
            self.skipTest("capstone is required")
        calls = dict(self.calls(0x247D40, 0x248087))
        for at, target in ((0x247D5C, 0x2BDCF0), (0x247DCA, 0x2BE020), (0x247DCF, 0x247AA0),
                           (0x247DFF, 0xC7CB0), (0x248010, 0x323870), (0x24801D, 0xC4E60),
                           (0x248032, 0xC4C50), (0x24803B, 0xC3F00), (0x24806A, 0x2BFBE0),
                           (0x248075, 0x2BDCF0), (0x24807A, 0x27EB80)):
            self.assertEqual(calls.get(at), target, hex(at))
        order = [at for at in sorted(calls) if calls[at] in (0x2BDCF0, 0x2BE020, 0x323870, 0xC4E60, 0x27EB80)]
        self.assertEqual(order, [0x247D5C, 0x247DCA, 0x248010, 0x24801D, 0x248075, 0x24807A])
        self.assertEqual(bytes(self.image.read(0x24807F, 8)), bytes.fromhex("5f5e5d5b8be55dc3"))
        for at, old, _, _ in room.HOOKS:
            self.assertEqual(bytes(self.image.read(at, 5)), old)

    def test_targets_and_getters_have_the_conventions_room_c_declares(self):
        for at, expected in (
                (0x2BE020, "51e88a6be0ff83f808740e"),            # push ecx; call 0xC4BB0; cmp eax,8; je
                (0x2BE03C, "89742404"),                          # the pushed slot is written before any read
                (0x27EB80, "83ec08535657e85560e4ff"),            # sub esp,8; push ebx/esi/edi; call 0xC4BE0
                (0xC7720, "53565733ff8bd933f6"), (0xC7750, "53565733ff8bd933f6"), (0xC7780, "53565733ff8bd933f6"),
                (0xC7741, "8bc75f5e5bc3"), (0xC7771, "8bc75f5e5bc3"), (0xC77A1, "8bc75f5e5bc3"),
                (0x14EE40, "568bf28bc18b5024c1ea0883e21fe84dfaffff85c05e74040fbf00c333c0c3"),
                (0x14E806, "8b3d987fbd00"),                      # mov edi,[0xBD7F98]: the stat class
                (0x246D80, "520fb65135e8d6ffffffc3"),
                (0x246D74, "c20400"), (0x246D17, "c20800"),
                (0xC4C50, "e82bffffffff2485904c0c00"),
                (0x13EC30, "e91b61f8ff"), (0xC4D5F, "8b04855c77e500c3"),
                (0x242CA0, "5733ff85c0668b79287434")):
            with self.subTest(at=hex(at)):
                self.assertEqual(bytes(self.image.read(at, len(expected) // 2)).hex(), expected)


    def test_signing_routines_have_the_conventions_moves_c_declares(self):
        """Stage 4a (moves.c). Retail: the stage table of the weekly advance sends stages 1, 2, 6, 7 and 8 to the
        signing call (8: 0x247E0E, pushes 0.05 then 1.0) and stage 9 (0x247E6E) past it; 0x322BB0 is stdcall with
        four arguments (ret 0x10) and scans the free-agent list then the offer table 0xE3C600 with the same test:
        position, a strictly higher 0x246D80(p, 1), and 0x2BD440(ECX p, EDX 0; push 0, 1, 0) in AX below the
        budget's low word; 0x323870 ends ret 8."""
        stages = struct.unpack("<9I", self.image.read(0x248088, 36))
        self.assertEqual(stages, (0x247FBD, 0x247FBD, 0x248015, 0x248015, 0x248015, 0x247FD7, 0x247DEA, 0x247E0E,
                                  0x247E6E))
        for at, expected in (
                (0x247E64, "68cdcc4c3de99b010000"),                         # stage 8: push 0.05; jmp 0x248009
                (0x248009, "680000803f8bcde85bb80d00"),                     # push 1.0; mov ecx,ebp; call 0x323870
                (0x247E6E, "e8fdcfe7ff"),                                   # stage 9 path, which ends jmp 0x248015
                (0x247FBB, "eb58"),
                (0x322BB0, "81ec14010000"), (0x322DDF, "c21000"),
                (0x322BC0, "83c538"),                                       # the free-agent list: root + 0x38
                (0x322C11, "6a006a016a0033d28bcee820a8f9ff663b842430010000"),
                (0x322C06, "d85c2410dfe0f6c441752b"),                      # fcomp best; skip unless greater
                (0x322840, "8bc1c1e0040500c6e300c3"),                       # offer entry i: 0xE3C600 + 16 i
                (0x322BA0, "8a410b2403f6d81bc0f7d8c3"),                     # counted: byte +0xB & 3
                (0x322C62, "8b510881e20000001c81fa0000000c"),              # state: bits 26..28 of +8 are 3
                (0x322CCD, "83ff64"),                                       # 100 offer entries
                (0x323A51, "c20800"),                                       # 0x323870 (retail) ends ret 8
                (0x2BFA94, "c3"),                                           # 0x2BF9A0 plain ret (fastcall)
                (0xC3F00, "555657")):
            with self.subTest(at=hex(at)):
                self.assertEqual(bytes(self.image.read(at, len(expected) // 2)).hex(), expected)

    def test_the_standard_build_keeps_the_signing_contract(self):
        """The standard Studio build 9f435b38: economy_week (0x323870) ends ret 8 (0x323A1C); 0x322BB0 jumps to the
        practice-squad guard and the economy gate (0x3D1610, which re-enters the picker at 0x322BB6); 0x2BD440 is
        the economy's value, ret 0xC; 0x2BF9A0 jumps to the smart cut 0x3E21D0."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(standard_build())
        for at, expected in ((0x323A1C, "c20800"), (0x322BB0, "e95bea0a00"), (0x2BD659, "c20c00"),
                             (0x2BF9A0, "e92b281200"), (0x31E63A, "e977450000"), (0x248010, "e85bb80d00")):
            with self.subTest(at=hex(at)):
                self.assertEqual(bytes(image.read(at, len(expected) // 2)).hex(), expected)

# ---- the league in Unicorn ----------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def standard_image():
    """Retail plus the depth-lock and returner owners: the standard sort, release rule and screen swap."""
    from mod_editor.core import nfl2k5_depth_locks as locks
    from mod_editor.core import nfl2k5_returner_fix as returners
    return locks.apply(returners.apply(retail_bytes())[0])[0]


class QB:
    def __init__(self, ovr, row=0, *, years=5, locked=True, line=(0, 0, 0, 0, 0, 0), injury=0, status=0, position=0,
                 contract=0, salary=0):
        self.ovr, self.row, self.years, self.locked = ovr, row, years, locked
        self.line, self.injury, self.status, self.position = tuple(line), injury, status, position
        # contract: player +0x24 bits 0..3 (years left) and 24..27 (length); salary: the base word at +0xA.
        self.contract, self.salary = contract, salary
        self.address = self.index = None


def install_picker_sites(uc):
    """#49: the franchise economy's revision 12 makes the native signing 0x322BB0 pass every man who is not fully healthy
    by (its window 0x3E9340 and the picker's two calls 0x322BE4, 0x322C59); the room's E1 and floor require that economy.
    The fixtures here carry an earlier economy, so those three parts are written in as the economy writes them (only over
    their retail bytes). An economy without them (a checkout before #49) leaves the picker as it was."""
    import hashlib
    from mod_editor.core import nfl2k5_franchise_economy as economy
    for site in economy.sites() if hasattr(economy, "PICKER_PARTS") else ():
        if site.va in economy.PICKER_PARTS:
            now = bytes(uc.mem_read(site.va, len(site.patched)))
            if now != site.patched and hashlib.sha256(now).hexdigest() != site.digest:
                raise AssertionError(f"{site.va:#x} is neither retail nor the economy's picker part")
            uc.mem_write(site.va, site.patched)
    uc.ctl_flush_tb()


def stub_record_getter(table):
    # mov eax,ecx; sub eax,CLUBS; xor edx,edx; mov ecx,500; div ecx; mov eax,[eax*4+table]; ret
    return (b"\x8b\xc1\x2d" + struct.pack("<I", CLUBS) + b"\x33\xd2\xb9\xf4\x01\x00\x00\xf7\xf1\x8b\x04\x85"
            + struct.pack("<I", table) + b"\xc3")


@unittest.skipUnless(HAVE_UC, "Unicorn is required for the native quarterback room cases")
class League(unittest.TestCase):
    """The whole standard executable with the room page, a synthetic 34-club league and both entries."""

    def image(self):
        return standard_image()

    def setUp(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_PROT_READ, UC_PROT_EXEC, x86_const
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        data = self.image()
        image = XbeImage(data)
        self.x = x86_const
        self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_32)
        top = max(0x1000000, (max(s.end for s in image.sections) + 0xFFF) & ~0xFFF)
        self.assertLessEqual(top, VA)
        uc.mem_map(0x10000, top - 0x10000)
        for s in image.sections:
            if s.raw_size:
                uc.mem_write(s.start, data[s.raw:s.raw + s.raw_size])
        uc.mem_write(0x246D80, bytes.fromhex("d94136c3"))        # fld dword [ecx+0x36]; ret
        uc.mem_write(0x246A80, bytes.fromhex("d94136c20400"))
        for k, at in enumerate((0xC7720, 0xC7750, 0xC7780)):
            uc.mem_write(at, stub_record_getter(FIX + 0x100 * k))
        for s in image.sections:
            if not s.writable:
                lo, hi = s.start & ~4095, (s.end + 4095) & ~4095
                uc.mem_protect(lo, hi - lo, UC_PROT_READ | UC_PROT_EXEC)
        uc.mem_map(VA, room.PAGE_SIZE)
        uc.mem_map(ROOT, 0x400000)
        uc.mem_map(STACK & ~0xFFFF, 0x10000)
        uc.mem_map(STOP, 0x1000)
        self.registers = tuple(getattr(self.x, "UC_X86_REG_" + r)
                               for r in ("EAX", "EBX", "ECX", "EDX", "ESI", "EDI", "EBP", "ESP", "EFLAGS"))
        self.sites = {}
        self.install(room.settings_record(7))
        self.clubs = {}
        self.players = []
        for at, value in ((0xB72918, ROOT), (ROOT + 0x18, LEAGUE_CLUBS), (ROOT + 0x1C, CLUBS),
                          (0xE576A0, 2), (0xE576AC, LEAGUE_CLUBS), (0xE576A4, 8), (0xE576B8, 3), (0xE576B4, 5),
                          (0xE60140, 0), (0xBD7F98, 0), (0xE5FCA8, 0x1234567), (0xE5FCB0, 0x89ABCDEF)):
            self.write(at, value)
        for club in range(LEAGUE_CLUBS):
            self.write(0xE5786C + 4 * club, CLUBS + CLUB_SIZE * club)
            self.write(0xE5775C + 4 * club, 0)
            raw = bytearray(CLUB_SIZE)
            raw[0x194:0x19A] = b"\xff" * 6
            struct.pack_into("<I", raw, 0x128, 1 if club >= 32 else 0)
            struct.pack_into("<I", raw, 0x14C, COACHES + COACH_SIZE * club)
            uc.mem_write(CLUBS + CLUB_SIZE * club, bytes(raw))
            self.coach(club, 83)
            self.record(club, 0, 0, 0)

    # -- memory helpers
    def write(self, at, value):
        self.uc.mem_write(at, struct.pack("<I", value & 0xFFFFFFFF))

    def word(self, at):
        return struct.unpack("<I", self.uc.mem_read(at, 4))[0]

    def page(self):
        return bytes(self.uc.mem_read(VA, room.PAGE_SIZE))

    def counters(self):
        return room.counters(self.page())

    def events(self):
        return room.events(self.page())

    def install(self, settings, *, ir_store_va=0):
        self.uc.mem_write(VA, room.page_bytes(VA, settings, ir_store_va=ir_store_va))
        install_picker_sites(self.uc)


    def settings(self, stages, **kwargs):
        self.uc.mem_write(VA + room.SETTINGS_OFFSET, room.settings_record(stages, **kwargs))

    def coach(self, club, leadership):
        self.uc.mem_write(COACHES + COACH_SIZE * club + 0x56, bytes([leadership]))

    def record(self, club, w, l, t):
        for k, value in enumerate((w, l, t)):
            self.write(FIX + 0x100 * k + 4 * club, value)

    # -- league
    def add_player(self, q, club):
        q.index = len(self.players)
        q.address = PLAYERS + PLAYER_SIZE * q.index
        self.players.append(q)
        self.write(ROOT, len(self.players))
        self.write(ROOT + 4, PLAYERS)
        self.write_player(q)
        # Each stat word has a decoy of the other class (bit 29) first: reading it would mean the stat class
        # [0xBD7F98] was not 0 during the read.
        self.set_line(q, q.line)
        return q

    def set_line(self, q, line):
        q.line = tuple(line)
        words = []
        for field, value in zip((0, 6, 7, 8, 9, 10), q.line):
            words.append((value + 777) & 0xFFFF | field << 16 | q.years << 23 | 1 << 29)
            words.append(value & 0xFFFF | field << 16 | q.years << 23)
        words.append(0x80000000 | 0x7F << 16)
        self.uc.mem_write(STATS + 0x100 * q.index, struct.pack(f"<{len(words)}I", *words))

    def write_player(self, q):
        raw = bytearray(PLAYER_SIZE)
        struct.pack_into("<I", raw, 0x20, q.injury)
        struct.pack_into("<H", raw, 0xA, q.salary)
        struct.pack_into("<I", raw, 0x24, (q.years & 31) << 8 | q.status | q.contract)
        struct.pack_into("<H", raw, 0x28, 0x2A5 | q.row << 10 | 0 << 13)
        struct.pack_into("<I", raw, 0x2C, STATS + 0x100 * q.index)
        raw[0x35] = q.position
        struct.pack_into("<f", raw, 0x36, q.ovr / 100)
        raw[0x52] = (3 if q.locked else 0) | 0x80
        raw[0x53] = 0xA1
        self.uc.mem_write(q.address, bytes(raw))

    def club(self, index, qbs, *, others=3):
        """Club `index` with the given quarterbacks (QB objects) and a few players at other positions."""
        roster = list(qbs)
        for n in range(others):
            roster.insert(n + 1, QB(60, n, position=1 + n % 3, locked=False))
        for q in roster:
            self.add_player(q, index)
        base = CLUBS + CLUB_SIZE * index
        self.uc.mem_write(base, struct.pack(f"<{len(roster)}I", *(q.address for q in roster)))
        self.uc.mem_write(base + 0x11C, bytes([len(roster)]))
        self.clubs[index] = roster
        return qbs

    def rows(self, qbs):
        return [(struct.unpack("<H", self.uc.mem_read(q.address + 0x28, 2))[0] >> 10) & 7 for q in qbs]

    def locks(self, qbs):
        return [self.uc.mem_read(q.address + 0x52, 1)[0] & 1 for q in qbs]

    def reset(self, qbs):
        for q in qbs:
            self.write_player(q)

    def table(self):
        return bytes(self.uc.mem_read(PLAYERS, PLAYER_SIZE * len(self.players)))

    # -- entries
    def enter(self, entry, *, installed=True):
        installed = installed and not OLD_CODE
        site, target = {"opening": (OPENING_SITE, OPENING_TARGET), "room": (ROOM_SITE, ROOM_TARGET)}[entry]
        call = dict((at, new) for _, at, _, new in room.sites(VA, 0))[site] if installed else \
            dict((at, old) for at, old, _, _ in room.HOOKS)[site]
        if self.sites.get(site) != call:
            self.uc.mem_write(site, call)
            self.uc.ctl_flush_tb()          # the site's previous translation must not be reused
            self.sites[site] = call
        incoming = (0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, STACK, 0x8D7)
        for register, value in zip(self.registers, incoming, strict=True):
            self.uc.reg_write(register, value)
        self.uc.emu_start(site, target, count=3_000_000)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_EIP), target)
        expected = list(incoming)
        expected[7] -= 4
        # end_entry (floor review F2) CALLS 0x27EB80 after room_pass, where room_entry jumped: one more return address.
        nested = installed and entry == "room" and "end_entry" in room.LABELS
        if nested:
            expected[7] -= 4
            self.assertTrue(VA < self.word(STACK - 8) < VA + room.PAGE_SIZE)
        self.assertEqual(tuple(self.uc.reg_read(r) for r in self.registers), tuple(expected))
        self.assertEqual(self.word(STACK - 4), site + 5)

    def fninit(self):
        """An empty x87 stack, as an MSVC caller leaves it at a call boundary."""
        self.uc.mem_write(STOP + 0x800, bytes.fromhex("dbe3"))
        self.uc.emu_start(STOP + 0x800, STOP + 0x802, count=1)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_FPTAG), 0xFFFF)

    def native_sort(self):
        """The standard weekly auto depth 0x2BDCF0 (sort, release rule, compactor) over every club."""
        self.write(STACK, STOP)
        self.uc.reg_write(self.x.UC_X86_REG_ESP, STACK)
        self.uc.emu_start(0x2BDCF0, STOP, count=5_000_000)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_EIP), STOP)

    def native_swap(self, a, b, club):
        """The installed depth swap 0x242CA0: ECX, ESI players, EAX = 0 (the rank chain), the club on the stack."""
        self.uc.mem_write(STACK, struct.pack("<II", STOP, CLUBS + CLUB_SIZE * club))
        for register, value in ((self.x.UC_X86_REG_ESP, STACK), (self.x.UC_X86_REG_EAX, 0),
                                (self.x.UC_X86_REG_ECX, a.address), (self.x.UC_X86_REG_ESI, b.address)):
            self.uc.reg_write(register, value)
        self.uc.emu_start(0x242CA0, STOP, count=1000)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_ESP), STACK + 8)

    def last(self):
        return self.events()[-1]

    def key_d1d4(self, decision, club, a, b, row0):
        return [decision, club, self.word(0xE576B8), self.word(0xE576B4), a.index, b.index, a.ovr, b.ovr,
                row0.line[1], row0.line[3], self.word(0xE5FCA8), self.word(0xE5FCB0)]


# ---- T1, T2: D1 -------------------------------------------------------------------------------------------------
class D1Rookie(League):
    third_locked = True

    def setUp(self):
        super().setUp()
        self.settings(room.STAGE_D1)

    def room_for(self, x):
        """The room the native sort leaves: the locked veteran V (80) and an unlocked rookie U (80 + x) with no
        attempts; the release rule has seated U on row 0 when he leads by 3 or more."""
        veteran = QB(80, 0 if x < 3 else 1)
        rookie = QB(80 + x, 1 if x < 3 else 0, years=1, locked=False)
        third = QB(65, 2, years=8, locked=self.third_locked)
        self.club(4, [veteran, rookie, third])
        return veteran, rookie, third

    def test_t1_veteran_first_share_follows_the_table_for_gaps_0_to_5(self):
        # Addendum 2: the key is draw(D1, club, year, V, U) (R1), so the keys are sampled over years. Before the first
        # game a rookie-first answer behind the veteran is a promotion (rows and both locks, R3/R4); a veteran-first
        # answer with the rookie ahead is a hold (rows only).
        keys = 20_000
        for x in range(6):
            with self.subTest(gap=x):
                self.setUp()
                veteran, rookie, third = self.room_for(x)
                room_qbs = [veteran, rookie, third]
                # Old code: whoever the sort put on row 0 starts, every time (+0..+2 never, +3..+5 always).
                self.enter("opening", installed=False)
                self.assertEqual(self.rows(room_qbs), [0, 1, 2] if x < 3 else [1, 0, 2])
                self.assertEqual(self.locks(room_qbs), [1, 0, 1])
                self.assertEqual(self.counters()["opening_passes"], 0)
                first = 0
                for k in range(keys):
                    self.write(0xE576B8, k)
                    expected = draw([1, 4, k, veteran.index, rookie.index]) < (85 - 5 * x) * 1000
                    self.enter("opening")
                    rows = self.rows(room_qbs)
                    self.assertEqual(rows[0] < rows[1], expected, k)
                    self.assertEqual(sorted(rows), [0, 1, 2])
                    promoted = not expected and x < 3
                    self.assertEqual(self.locks(room_qbs), [1, int(promoted), 1])
                    first += expected
                    self.reset(room_qbs)
                share = 100 * first / keys
                self.assertLess(abs(share - (85 - 5 * x)), 1.5, share)
                counts = self.counters()
                self.assertEqual((counts["d1_drawn"], counts["d1_veteran_first"]), (keys, first))
                self.assertEqual(counts["d1_exchanged"], keys - first if x < 3 else first)

    def test_t1_outside_the_window_no_draw_and_the_order_is_fixed(self):
        for x, veteran_ahead in ((-1, True), (-7, True), (6, False), (9, False)):
            with self.subTest(gap=x):
                self.setUp()
                veteran, rookie, third = self.room_for(x)
                # Put the wrong man ahead. The veteran is held back on the rookie's row (rows only); a rookie 6 or more
                # better is left to the native release rule (D1 writes nothing for him, R4).
                veteran.row, rookie.row = (1, 0) if veteran_ahead else (0, 1)
                self.reset([veteran, rookie])
                self.enter("opening")
                rows = self.rows([veteran, rookie])
                self.assertEqual(rows, [0, 1])
                self.assertEqual(self.locks([veteran, rookie, third]), [1, 0, 1])
                event = self.last()
                self.assertEqual(event[3], 1 if veteran_ahead else 0x41)
                self.assertEqual(event[4], room.RESULT_APPLIED if veteran_ahead else room.RESULT_KEPT)
                self.assertEqual(event[12], 100000 if veteran_ahead else 0)
                self.assertEqual(self.counters()["d1_drawn"], 0)
                if not veteran_ahead:
                    self.native_sort()
                    self.enter("opening")
                    self.assertEqual(self.rows([veteran, rookie]), [1, 0])
                    self.assertEqual(self.locks([rookie]), [0])

    def test_t2_old_code_leaves_the_rookie_unlocked_and_a_sort_reseats_him(self):
        veteran, rookie, third = self.room_for(4)
        self.enter("opening", installed=False)
        self.enter("room", installed=False)
        self.assertEqual(self.rows([veteran, rookie]), [1, 0])
        self.assertEqual(self.locks([veteran, rookie]), [1, 0])
        self.assertEqual(self.counters()["opening_passes"], 0)


class D1FirstRoundBonus(League):
    """QB2: first-round rookie QBs (identified statelessly from their 4-year economy_rookie contract value vs the live
    salary cap at 0xE3C278) receive a +3 D1 rating bonus (calibrated to Noah's fifth-milder-than-NFL design on the
    current preview build). Fails on cb688cea9 where every x <= -1 room returns p = 100000 unconditionally."""

    SALARY_CAP = 0xE3C278
    R1_CONTRACT = 4 | (4 << 24)  # 4 years left, 4-year length

    def setUp(self):
        super().setUp()
        self.settings(room.STAGE_D1)

    def _setup_room(self, raw_x, *, salary, contract=R1_CONTRACT, cap=75300, vet_row=0, rk_row=1):
        self.setUp()
        self.write(self.SALARY_CAP, cap)
        veteran = QB(80, vet_row)
        rookie = QB(80 + raw_x, rk_row, years=1, locked=False, contract=contract, salary=salary)
        third = QB(65, 2, years=8)
        self.club(4, [veteran, rookie, third])
        return veteran, rookie, third

    def test_r1_pick32_gets_plus3_bonus_at_base_and_grown_cap(self):
        # Pick 32 base = 361 at cap 75300, and 542 at 1.5x cap 112950 (economy_rookie scale).
        for cap, pick32_val in ((75300, 361), (112950, 542)):
            for raw_x, want_p in ((-3, 85000), (-2, 80000), (-1, 75000), (0, 70000), (2, 60000)):
                with self.subTest(cap=cap, raw_x=raw_x):
                    veteran, rookie, third = self._setup_room(raw_x, salary=pick32_val, cap=cap)
                    keys = 500
                    vet_wins = 0
                    for k in range(keys):
                        self.write(0xE576B8, k)
                        expected = draw([1, 4, k, veteran.index, rookie.index]) < want_p
                        self.enter("opening")
                        rows = self.rows([veteran, rookie, third])
                        self.assertEqual(rows[0] < rows[1], expected, k)
                        self.assertEqual(sorted(rows), [0, 1, 2])
                        self.assertEqual(self.locks([veteran, rookie, third]), [1, int(not expected), 1])
                        ev = self.last()
                        self.assertEqual(ev[10], raw_x)        # ring logs true raw rating gap
                        self.assertEqual(ev[12], want_p)       # ring logs actual R1-adjusted threshold
                        vet_wins += expected
                        self.reset([veteran, rookie, third])
                    counts = self.counters()
                    self.assertEqual(counts["d1_drawn"], keys)
                    self.assertEqual(counts["d1_veteran_first"], vet_wins)
                    self.assertEqual(counts["d1_promoted"], keys - vet_wins)
                    self.assertLess(abs(100 * vet_wins / keys - want_p / 1000), 5.0)

    def test_r1_raw_plus3_promotes_if_behind_and_never_holds_if_ahead(self):
        # raw_x = +3 -> effective x = +6 (p = 0, rookie always starts).
        # If V is still ahead on row 0 before game 1, D1 must promote U and lock both (raw_x <= 5 guard).
        veteran, rookie, third = self._setup_room(3, salary=1442, cap=75300, vet_row=0, rk_row=1)
        self.enter("opening")
        self.assertEqual(self.rows([veteran, rookie, third]), [1, 0, 2])
        self.assertEqual(self.locks([veteran, rookie, third]), [1, 1, 1])
        self.assertEqual(self.counters()["d1_promoted"], 1)
        self.assertEqual(self.last()[12], 0)
        # If native sort already seated U on row 0, D1 writes nothing (no hold, no lock).
        veteran, rookie, third = self._setup_room(3, salary=1442, cap=75300, vet_row=1, rk_row=0)
        self.enter("opening")
        self.assertEqual(self.rows([veteran, rookie, third]), [1, 0, 2])
        self.assertEqual(self.locks([veteran, rookie, third]), [1, 0, 1])
        self.assertEqual(self.counters()["d1_held"], 0)
        self.assertEqual(self.counters()["d1_promoted"], 0)
        self.assertEqual(self.last()[12], 0)

    def test_r1_raw_minus4_stays_unconditional_veteran(self):
        # raw_x = -4 -> effective x = -1 -> unconditional veteran (p = 100000, no draw).
        veteran, rookie, third = self._setup_room(-4, salary=1442, cap=75300)
        self.enter("opening")
        self.assertEqual(self.rows([veteran, rookie]), [0, 1])
        self.assertEqual(self.counters()["d1_drawn"], 0)
        self.assertEqual(self.last()[12], 100000)

    def test_non_r1_pick33_udfa_and_below_economy_cap_receive_no_bonus(self):
        # Pick 33 (base 354 at cap 75300; 531 at cap 112950), 1-yr deal, below-economy cap 20000, zero cap: all p = 100000 at raw_x = -1.
        cases = [
            ("pick33_base", 354, self.R1_CONTRACT, 75300),
            ("pick33_grown", 531, self.R1_CONTRACT, 112950),
            ("udfa_1yr_high_val", 800, 1 | (1 << 24), 75300),
            ("below_economy_cap", 800, self.R1_CONTRACT, 20000),
            ("zero_cap", 800, self.R1_CONTRACT, 0),
        ]
        for label, salary, contract, cap in cases:
            with self.subTest(case=label):
                veteran, rookie, _third = self._setup_room(-1, salary=salary, contract=contract, cap=cap)
                self.enter("opening")
                self.assertEqual(self.rows([veteran, rookie]), [0, 1])
                self.assertEqual(self.counters()["d1_drawn"], 0)
                self.assertEqual(self.last()[12], 100000)

    def test_retail_cap_80500_applies_bonus_at_salary_383_and_above(self):
        # Real retail cap is 80,500 (>= 75,300), so a 4-year rookie QB receives the +3 bonus at salary >= 383
        # (383 * 37650 = 14,419,950 >= 80,500 * 179 = 14,409,500; 382 * 37650 = 14,382,300 < 14,409,500).
        # Accepted for retail (mild and realistic; the release recipe is economy-on).
        cases = [
            ("retail_cap_below_cutoff", 382, 100000, 0),
            ("retail_cap_at_cutoff", 383, 75000, 1),
            ("retail_cap_mid_r1", 400, 75000, 1),
            ("retail_cap_high_r1", 800, 75000, 1),
        ]
        for label, salary, want_p, want_drawn in cases:
            with self.subTest(case=label):
                veteran, rookie, _third = self._setup_room(-1, salary=salary, contract=self.R1_CONTRACT, cap=80500)
                self.enter("opening")
                self.assertEqual(self.last()[10], -1)
                self.assertEqual(self.last()[12], want_p)
                self.assertEqual(self.counters()["d1_drawn"], want_drawn)
                if want_drawn:
                    expected_vet = draw([1, 4, self.word(0xE576B8), veteran.index, rookie.index]) < want_p
                    rows = self.rows([veteran, rookie])
                    self.assertEqual(rows[0] < rows[1], expected_vet)
                else:
                    self.assertEqual(self.rows([veteran, rookie]), [0, 1])

    def test_r1_bonus_never_promotes_after_game_1(self):
        veteran, rookie, _third = self._setup_room(-1, salary=1442, cap=75300)
        self.record(4, 0, 2, 0)
        for k in range(50):
            self.write(0xE576B8, k)
            self.enter("opening")
            self.assertEqual(self.rows([veteran, rookie]), [0, 1], k)
            self.assertEqual(self.locks([veteran, rookie]), [1, 0], k)
            self.reset([veteran, rookie])
        self.assertEqual(self.counters()["d1_promoted"], 0)


# ---- TD1 to TD7 and TD9: D1 after review (DESIGN addendum 2, R1 to R4; each fails on 78d3633d3) -----------------
STAGE_D3 = getattr(room, "STAGE_D3", room.STAGE_D2D3)        # its own bit (256) after the review; 2 on 78d3633d3


def set_ovr(case, q, ovr):
    """Change a man's rating in place (the rating stub reads the float at +0x36), rows and locks untouched."""
    q.ovr = ovr
    case.uc.mem_write(q.address + 0x36, struct.pack("<f", ovr / 100))


class D1AfterReview(League):
    def setUp(self):
        super().setUp()
        self.settings(room.STAGE_D1)

    def key(self, club, veteran, rookie):
        """R1: draw(D1, club, year, V index, U index), stable all season."""
        return draw([1, club, self.word(0xE576B8), veteran.index, rookie.index])

    def week(self, n):
        """One week as the weekly advance runs it: the native sort, the room pass, then the pre-game pass."""
        self.write(0xE576B4, n)
        self.native_sort()
        self.enter("room")
        self.enter("opening")

    def test_td1_the_reviews_probe_the_improved_rookie_starts_and_nothing_is_locked(self):
        veteran, rookie = QB(80, 0), QB(78, 1, years=1, locked=False)
        third = QB(65, 2, years=8)
        self.club(4, [veteran, rookie, third])
        self.enter("opening")
        set_ovr(self, rookie, 92)
        set_ovr(self, veteran, 76)
        for n in range(4):
            self.week(6 + n)
        self.assertEqual(self.rows([rookie, veteran]), [0, 1])
        self.assertEqual(self.counters()["locks_written"], 0)
        self.assertEqual(self.locks([rookie]), [0])

    def test_td2_an_unlocked_backup_needing_no_decision_stays_unlocked(self):
        self.settings(room.STAGE_D1 | room.STAGE_D4)
        starter, backup = QB(80, 0), QB(70, 1, years=5, locked=False)
        self.club(4, [starter, backup, QB(62, 2, years=9)])
        self.enter("room")
        self.enter("opening")
        self.assertEqual(self.locks([backup]), [0])
        self.assertEqual(self.counters()["locks_written"], 0)

    def td3_room(self, year):
        self.setUp()
        self.write(0xE576B8, year)
        veteran, rookie = QB(80, 0), QB(84, 1, years=1, locked=False)
        self.club(4, [veteran, rookie, QB(65, 2, years=8)])
        return veteran, rookie

    def test_td3_the_same_answer_every_week_from_the_season_key_and_no_lock(self):
        outcomes = set()
        for year in range(40):
            with self.subTest(year=year):
                veteran, rookie = self.td3_room(year)
                held = self.key(4, veteran, rookie) < 65000                  # x = 4: the veteran in 65 percent
                outcomes.add(held)
                for n in range(6):
                    self.week(1 + n)
                    self.assertEqual(self.rows([veteran, rookie]), [0, 1] if held else [1, 0], n)
                self.assertEqual(self.locks([rookie]), [0])
                self.assertEqual(self.counters()["locks_written"], 0)
        self.assertEqual(outcomes, {True, False})

    def test_td4_a_held_rookie_who_improves_to_6_better_starts(self):
        for year in range(100):
            veteran, rookie = self.td3_room(year)
            if self.key(4, veteran, rookie) < 65000:
                break
        for n in range(2):
            self.week(1 + n)
        self.assertEqual(self.rows([veteran, rookie]), [0, 1])                # held
        set_ovr(self, rookie, 86)
        self.week(3)
        self.assertEqual(self.rows([veteran, rookie]), [1, 0])
        self.assertEqual(self.counters()["locks_written"], 0)

    def test_td5_rookie_first_against_the_incumbent_before_the_first_game(self):
        rookie_first = 0
        for year in range(300):
            with self.subTest(year=year):
                self.setUp()
                self.write(0xE576B8, year)
                starter, backup = QB(72, 0), QB(76, 1)
                rookie = QB(77, 2, years=1, locked=False)
                self.club(4, [starter, backup, rookie])
                wanted = self.key(4, starter, rookie) >= 60000                 # V = the incumbent 72: x = 5
                self.enter("opening")
                rows = self.rows([rookie, starter, backup])
                self.assertEqual(rows, [0, 1, 2] if wanted else [2, 0, 1])
                if wanted:
                    self.assertEqual(self.locks([rookie, starter]), [1, 1])
                applied = [e for e in self.events() if e[3] & 0x0F == 1 and e[4] == room.RESULT_APPLIED]
                self.assertEqual(len(applied), int(wanted))
                rookie_first += wanted
        self.assertLess(abs(100 * rookie_first / 300 - 40), 9, rookie_first)

    def test_td6_after_the_first_game_d1_never_moves_a_rookie_ahead(self):
        moved = 0
        for year in range(400):
            self.setUp()
            self.write(0xE576B8, year)
            self.write(0xE576B4, 9)
            self.record(4, 5, 3, 0)
            veteran, rookie = QB(80, 0), QB(81, 1, years=1, locked=False)
            self.club(4, [veteran, rookie, QB(65, 2, years=8)])
            self.enter("room")
            self.enter("opening")
            moved += self.rows([rookie])[0] == 0
            self.assertEqual(self.counters()["locks_written"], 0)
        self.assertEqual(moved, 0)

    def test_td7_a_rookie_with_starter_usage_is_not_judged_by_d1(self):
        self.write(0xE576B4, 6)
        self.record(4, 3, 2, 0)
        rookie = QB(78, 0, years=1, locked=False, line=(4, 120, 70, 800, 4, 3))
        veteran = QB(80, 1)
        self.club(4, [rookie, veteran, QB(65, 2, years=8)])
        before = self.table()
        self.enter("room")
        self.enter("opening")
        self.assertEqual(self.table(), before)
        self.assertEqual(self.counters()["locks_written"], 0)

    def test_td9_the_season_reset_from_year_index_1(self):
        for year, reset in ((1, True), (2, True), (0, False)):
            with self.subTest(year=year):
                self.setUp()
                self.settings(STAGE_D3)
                self.write(0xE576B8, year)
                self.write(0xE576B4, 0)
                benched, starter = QB(90, 1, years=6), QB(78, 0, years=4)        # D3 benched the 90: both locked
                self.club(4, [starter, benched, QB(60, 2, years=9)])
                before = self.table()
                self.enter("opening")
                if reset:
                    self.assertEqual(self.rows([benched, starter]), [0, 1])
                else:
                    self.assertEqual(self.table(), before)


class SeasonLocks(League):
    """The season's lock clear (coordinator's option (a), re-check RD-F1): at the first pre-game pass of each season from
    year index 1 (stage 8, week counter 0), the rank lock (bit 0 of +0x52) of every HEALTHY quarterback of a club whose
    chart the CPU manages is cleared; the native sort then orders them. It rides with any lock-writing stage (bits 1,
    2, 4, 256). Year index 0, other weeks (a lock written in week 6, a save reloaded mid-season), user-managed charts and
    hurt quarterbacks are left alone. Each case fails on 66d8a7e1b (evidence qb34/evidence/native/
    season-locks-tests-on-66d8a7e1b.txt)."""

    def setUp(self):
        super().setUp()
        self.settings(room.STAGE_D1 | room.STAGE_D2D3)            # the Studio's D1 + D2
        self.write(0xE576B8, 1)                                   # year index 1: the second season
        self.write(0xE576B4, 0)                                   # week counter 0: the season's first pass
        self.write(0xE576A4, 8)

    def d2_room(self, club=4, *, injured_third=False):
        """The reviewer's RD6: a kid (second year now) 80 locked on row 0 by last season's D2 move, the veteran 84
        locked behind him, a third man (hurt and locked, if asked)."""
        kid, veteran = QB(80, 0, years=2), QB(84, 1, years=7)
        third = QB(62, 2, years=9, injury=0x80000000 | 4 << 22 if injured_third else 0)
        self.club(club, [kid, veteran, third])
        return kid, veteran, third

    def test_the_first_pass_of_a_season_frees_the_d2_pair_and_the_84_starts(self):
        kid, veteran, third = self.d2_room(injured_third=True)
        self.enter("opening")                                     # the season's first pre-game pass
        self.assertEqual(self.locks([kid, veteran, third]), [0, 0, 1])   # healthy cleared, the hurt man's kept
        self.write(0xE576B4, 1)
        self.native_sort()
        self.enter("room")
        self.enter("opening")
        self.assertEqual(self.rows([veteran])[0], 0)

    def test_only_week_0_of_a_later_season_on_a_cpu_chart(self):
        cases = {"week 0, year 1": (1, 0, 0, True), "year index 0": (0, 0, 0, False), "week 6": (1, 6, 0, False),
                 "a reload at week 3": (1, 3, 0, False), "user chart": (1, 0, 1, False)}
        for name, (year, week, human, cleared) in cases.items():
            with self.subTest(case=name):
                self.setUp()
                self.write(0xE576B8, year)
                self.write(0xE576B4, week)
                self.write(0xE5775C + 4 * 4, human)
                self.write(0xE60140, 0)
                kid, veteran, third = self.d2_room()
                self.enter("opening")
                self.assertEqual(self.locks([kid, veteran]), [0, 0] if cleared else [1, 1])

    def test_a_shipped_pair_on_a_cpu_club_is_freed_in_the_second_season(self):
        starter, backup = QB(75, 0, years=8), QB(79, 1, years=5)          # the shipped roster's own locks
        self.club(4, [starter, backup, QB(60, 2, years=9)])
        self.settings(room.STAGE_D2D3)                                     # D2 alone still installs the clear
        self.enter("opening")
        self.assertEqual(self.locks([starter, backup]), [0, 0])
        self.write(0xE576B4, 1)
        self.native_sort()
        self.assertEqual(self.rows([backup])[0], 0)


# ---- T3: D4 -----------------------------------------------------------------------------------------------------
class D4Return(League):
    def setUp(self):
        super().setUp()
        self.settings(room.STAGE_D4)

    def room_for(self, x, hot):
        line = (8, 260, 180, 2300, 20, 3) if hot else (8, 260, 150, 1700, 8, 9)     # rating 117.5 / 73.2
        starter = QB(80, 0, line=line)
        returning = QB(80 + x, 1, locked=False, line=(6, 200, 120, 1400, 9, 6))
        third = QB(60, 2, years=3)
        self.club(9, [starter, returning, third])
        self.record(9, 6, 2, 0) if hot else self.record(9, 4, 4, 0)
        return starter, returning, third

    def test_t3_return_shares_follow_the_table(self):
        # Addendum 2, R1: the key is draw(D4, club, year, U, S); until the draw falls below the chance nothing is
        # written, and a fired return is the exchange (rows and both locks).
        keys = 20_000
        for x, hot, chance in ((0, False, 80), (2, False, 80), (-1, False, 35), (0, True, 30), (2, True, 30),
                               (-1, True, 10), (-3, False, 0), (-3, True, 0)):
            with self.subTest(gap=x, hot=hot):
                self.setUp()
                starter, returning, third = self.room_for(x, hot)
                qbs = [starter, returning, third]
                self.enter("room", installed=False)
                self.assertEqual(self.rows(qbs), [0, 1, 2])        # old code: the replacement keeps the job
                took = 0
                for k in range(keys if chance else 50):
                    self.write(0xE576B8, k)
                    expected = chance and draw([4, 9, k, returning.index, starter.index]) < chance * 1000
                    count = len(self.events())
                    self.enter("room")
                    rows = self.rows(qbs)
                    self.assertEqual(rows, [1, 0, 2] if expected else [0, 1, 2], k)
                    self.assertEqual(self.locks(qbs), [1, int(bool(expected)), 1])
                    if chance:
                        event = self.last()
                        self.assertEqual(event[3], 4 | (0x10 if hot else 0) | (0x40 if expected else 0))
                        self.assertEqual(event[-1], chance * 1000)
                    else:
                        self.assertEqual(len(self.events()), count)
                    took += bool(expected)
                    self.reset(qbs)
                if chance:
                    share = 100 * took / keys
                    self.assertLess(abs(share - chance), 1.5, share)
                    self.assertEqual(self.counters()["d4_fired"], took)
                else:
                    self.assertEqual(took, 0)
                    self.assertEqual(self.counters()["d4_lock_only"], 50)



# ---- C23: the independent D3/D4 review (rev-qb34/REVIEW_D34.md F1, F3, F4; coordinator's rulings, 11/21) ----------
NOT_HOT = (6, 200, 120, 1300, 6, 8)        # rating x10 712: never hot
HOT = (6, 200, 140, 1700, 14, 3)           # rating x10 >= 900 with 200 attempts
AWFUL = (2, 70, 28, 250, 0, 6)             # two awful starts: rating x10 about 197
RETURNING = (6, 200, 120, 1400, 9, 6)      # starter usage: 6 games, 200 attempts


class D4OnlyBehindALock(League):
    """F1: D4 judges a returning starter held below a replacement who keeps row 0 by a rank lock. Where both men are
    unlocked (from the second season after C18's clear, or a new signing in any season) the native rating order
    decides and D4 does not run. The reviewer's probes DP1 to DP3 (rev-qb34/d34/probes), made assertions of the fixed
    behaviour: each fails on 9c7f38657's page, where the replacement took the job in about 0.79 of keys at x = 0."""

    def share(self, stages, starter_line, replacement_line, starter_ovr, replacement_ovr, keys=100):
        took = d4 = 0
        for k in range(1, keys + 1):
            self.setUp()
            self.settings(stages)
            self.write(0xE576B8, k)                 # year index k >= 1
            self.write(0xE576B4, 9)                 # after game 8
            self.record(4, 4, 4, 0)
            starter = QB(starter_ovr, 1, locked=False, line=starter_line)            # back from injury, unlocked
            replacement = QB(replacement_ovr, 0, locked=False, line=replacement_line)  # started while he was out
            qbs = [starter, replacement, QB(60, 2, years=9, locked=False)]
            self.club(4, qbs)
            self.native_sort()                      # both unlocked: by rating, the starter back on row 0
            self.assertEqual(self.rows(qbs)[:2], [0, 1])
            self.enter("room")
            took += self.rows(qbs)[1] == 0
            d4 += sum(1 for e in self.events() if e[3] & 0x0F == 4)
        return took / keys, d4

    def test_dp1_the_replacement_never_takes_the_job_from_a_returning_starter_rated_the_same(self):
        self.assertEqual(self.share(room.STAGE_D4, NOT_HOT, AWFUL, 80.4, 80.0), (0.0, 0))

    def test_dp2_nor_from_a_better_one(self):
        self.assertEqual(self.share(room.STAGE_D4, NOT_HOT, AWFUL, 82.0, 80.0), (0.0, 0))

    def test_dp3_whoever_is_hot(self):
        self.assertEqual(self.share(room.STAGE_D4, HOT, AWFUL, 80.4, 80.0), (0.0, 0))
        self.assertEqual(self.share(room.STAGE_D4, NOT_HOT, HOT, 80.4, 80.0), (0.0, 0))

    def test_dp1_at_the_studio_set_only_d3_can_move_him(self):
        moved = 0
        for k in range(1, 201):
            self.setUp()
            self.settings(327)
            self.write(0xE576B8, k)
            self.write(0xE576B4, 9)
            self.record(4, 4, 4, 0)
            starter = QB(80.4, 1, locked=False, line=NOT_HOT)
            replacement = QB(80.0, 0, locked=False, line=AWFUL)
            qbs = [starter, replacement, QB(60, 2, years=9, locked=False)]
            self.club(4, qbs)
            self.native_sort()
            self.enter("room")
            fired = [e for e in self.events() if e[4] == room.RESULT_APPLIED]
            self.assertFalse([e for e in self.events() if e[3] & 0x0F == 4])
            if self.rows(qbs)[1] == 0:
                moved += 1
                self.assertEqual([e[3] & 0x0F for e in fired], [3])         # D3's own poor-play draw on the starter
        self.assertLess(moved, 20)


class D4RoundedThree(League):
    """F4 (DP4): a returning starter 3 better only by rounding (70.49 against 73.39: the native rule needs a float lead
    of 0.03) behind a locked replacement is drawn like x = 2 (0.80, 0.30 when the replacement is hot). On 9c7f38657 D4
    wrote nothing at x >= 3 (d4_lock_only) and the native sort did not move him either: rows stayed [0, 1] every week."""

    def test_dp4_three_points_better_by_rounding_is_drawn_like_two(self):
        took = 0
        for k in range(1, 61):
            self.setUp()
            self.settings(room.STAGE_D4)
            self.write(0xE576B8, k)
            self.write(0xE576B4, 9)
            self.record(4, 3, 5, 0)                 # W < L: the replacement is not hot
            replacement = QB(70.49, 0, locked=True, line=AWFUL)
            starter = QB(73.39, 1, locked=False, line=RETURNING)
            qbs = [replacement, starter, QB(60, 2, years=9)]
            self.club(4, qbs)
            self.native_sort()
            self.assertEqual(self.rows(qbs)[:2], [0, 1])                     # the native rule leaves him
            self.enter("room")
            expected = draw([4, 4, k, starter.index, replacement.index]) < 80000
            self.assertEqual(self.rows(qbs)[:2], [1, 0] if expected else [0, 1], k)
            self.assertEqual(self.counters()["d4_drawn"], 1)
            self.assertEqual(self.last()[-1], 80000)
            took += expected
        self.assertTrue(30 < took < 60)


class D34Behaviour(League):
    """F3: behaviour cases for each of the reviewer's mutations (rev-qb34/d34/mut): M1 D3 without its healthy-backup
    guard, M2 'hot' at W > L, M3 D3 from 30 attempts, M4 D4 without starter usage, M5 'hot' from 60 attempts. Each
    test fails on its mutation (evidence/d34-fix/mutations/), not through the byte pin."""

    def d3_room(self, *, backup_injury=0, backup_status=0, att=100):
        starter = QB(80, 0, line=(4, att, 40, 309, 3, 2))                    # rating x10 500: poor play
        backup = QB(79, 1, line=(1, 5, 3, 30, 0, 0), injury=backup_injury, status=backup_status)
        qbs = [starter, backup, QB(55, 2, years=9)]
        self.club(CLUB, qbs)
        self.record(CLUB, 1, 6, 0)
        return qbs

    def test_m1_d3_never_benches_for_an_injured_or_suspended_backup(self):
        for case, kwargs, evaluated in (("healthy", {}, 1), ("injured", {"backup_injury": 0x80000000 | 2 << 22}, 0),
                                        ("suspended", {"backup_status": 0x10000000}, 0)):
            with self.subTest(case=case):
                self.setUp()
                self.settings(STAGE_D3, h0_ppm=1_000_000)                     # every evaluation fires
                qbs = self.d3_room(**kwargs)
                self.enter("room")
                self.assertEqual(self.counters()["d3_evaluated"], evaluated)
                self.assertEqual(self.rows(qbs), [1, 0, 2] if evaluated else [0, 1, 2])

    def test_m3_d3_judges_a_starter_from_60_attempts(self):
        for att, evaluated in ((30, 0), (59, 0), (60, 1)):
            with self.subTest(att=att):
                self.setUp()
                self.settings(STAGE_D3, shadow=True)
                self.d3_room(att=att)
                self.enter("room")
                self.assertEqual(self.counters()["d3_evaluated"], evaluated)

    def d4_room(self, line, x=0, *, returning_line=RETURNING, rookie=False):
        starter = QB(80, 0, line=line)                                        # the replacement, locked on row 0
        returning = QB(80 + x, 1, locked=False, line=returning_line, years=1 if rookie else 5)
        qbs = [starter, returning, QB(60, 2, years=3)]
        self.club(9, qbs)
        return qbs

    def test_m2_m5_d4_hot_boundaries(self):
        # hot = 90+ attempts, season rating x10 900+, W >= L (DESIGN 2.6); the 'hot' replacement keeps the job more.
        lines = {(89, 900): (3, 89, 40, 438, 8, 0), (90, 900): (3, 90, 40, 459, 8, 0), (90, 899): (3, 90, 40, 457, 8, 0)}
        for (att, r10), line in lines.items():
            self.assertEqual(rating10(*line[1:]), r10)
        for key, (w, l), hot in (((90, 900), (4, 4), True), ((90, 900), (5, 3), True), ((90, 900), (3, 5), False),
                                 ((89, 900), (4, 4), False), ((90, 899), (4, 4), False)):
            with self.subTest(line=key, record=(w, l)):
                self.setUp()
                self.settings(room.STAGE_D4, shadow=True)
                self.d4_room(lines[key])
                self.record(9, w, l, 0)
                self.enter("room")
                event = self.last()
                self.assertEqual(event[3] & 0x0F, 4)
                self.assertEqual(bool(event[3] & 0x10), hot)
                self.assertEqual(event[-1], 30000 if hot else 80000)

    def test_m4_d4_needs_starter_usage_and_no_rookie(self):
        for case, kwargs, judged in (("starter usage", {}, 1), ("no games", {"returning_line": (0, 0, 0, 0, 0, 0)}, 0),
                                     ("under 15 attempts a game", {"returning_line": (4, 59, 30, 300, 1, 1)}, 0),
                                     ("rookie", {"rookie": True}, 0)):
            with self.subTest(case=case):
                self.setUp()
                self.settings(room.STAGE_D4, shadow=True)
                self.d4_room(NOT_HOT, **kwargs)
                self.record(9, 4, 4, 0)
                self.enter("room")
                self.assertEqual(self.counters()["d4_evaluated"], judged)

    def test_d4_table_at_x_plus_1_minus_2_plus_3_and_minus_3(self):
        for x, chance in ((1, 80000), (-2, 35000), (3, 80000), (-3, None)):
            with self.subTest(x=x):
                self.setUp()
                self.settings(room.STAGE_D4, shadow=True)
                self.d4_room(NOT_HOT, x)
                self.record(9, 4, 4, 0)
                count = len(self.events())
                self.enter("room")
                if chance is None:
                    self.assertEqual((len(self.events()), self.counters()["d4_lock_only"]), (count, 1))
                else:
                    self.assertEqual(self.last()[-1], chance)


class WeekOneOrder(League):
    """C23, the week-1 order (F1's second form): C18 clears last season's rank locks at the season's first pre-game
    pass, after the week-1 advance's first native sort, so game 1 was played on last season's order and the sort
    after it reordered by rating. The season reset now seats, at that pass, the healthy non-rookie the rating order
    puts first (rows only); rookies stay D1's. Before C23 it needed a lead of 6 or more (TD9's case still holds)."""

    def setUp(self):
        super().setUp()
        self.settings(STAGE_D3 | room.STAGE_D2D3 | room.STAGE_D4)
        self.write(0xE576B8, 1)
        self.write(0xE576B4, 0)

    def test_the_better_man_starts_game_1(self):
        for lead, moved in ((4, True), (1, True), (0, False), (-2, False)):
            with self.subTest(lead=lead):
                self.setUp()
                kid, veteran = QB(80, 0, years=2), QB(80 + lead, 1, years=7)     # last season's locked pair
                self.club(4, [kid, veteran, QB(60, 2, years=9)])
                self.enter("opening")
                self.assertEqual(self.rows([kid, veteran]), [1, 0] if moved else [0, 1])
                self.assertEqual(self.locks([kid, veteran]), [0, 0])

    def test_a_better_rookie_is_left_to_d1(self):
        veteran, rookie = QB(80, 0, years=7), QB(84, 1, years=1, locked=False)
        self.club(4, [veteran, rookie, QB(60, 2, years=9)])
        self.enter("opening")
        self.assertEqual(self.rows([veteran, rookie]), [0, 1])
        self.assertEqual(self.counters()["season_resets"], 0)

    def opening_room(self, qbs, *, stages=263, year=1):
        """The reviewer's confirmation set-up (rev-qb34/conf/probes): stage 8, week 0, the week-1 advance's first
        native sort with last season's locks, then the opening pass."""
        self.settings(stages)
        self.write(0xE576A4, 8)
        self.write(0xE576B8, year)
        self.write(0xE576B4, 0)
        self.club(4, qbs)
        self.native_sort()
        self.enter("opening")

    def test_cp6_never_an_injured_man_and_not_in_year_0(self):
        """C23-2 (reviewer's CP6; mutation M7 drops the healthy test): a hurt 85 is never lifted over a healthy 80,
        and year index 0 is untouched."""
        a, b = QB(80, 0), QB(85, 1, injury=0x80000000 | 3 << 22)
        self.opening_room([a, b, QB(60, 2, years=9)])
        self.assertEqual(self.rows([a])[0], 0)
        self.setUp()
        a, b = QB(80, 0), QB(85, 1)
        self.opening_room([a, b, QB(60, 2, years=9)], year=0)
        self.assertEqual(self.rows([a, b]), [0, 1])

    def test_cp8_the_reset_keeps_the_rookies_opening_draw(self):
        """C23-1 (reviewer's CP8): last season's locked pair A 80 (row 0) and B 82 (row 1), this year's rookie R 82
        unlocked on row 2. The reset lifts B, then D1 still draws R against the new row-0 man (x = 0 against B: the
        table gives the rookie about 15 percent). At b1d283e79 the reset returned and R never reached row 0 (0 of
        200); the reviewer measured 36 of 200 with the fall-through."""
        keys, firsts = 200, 0
        for year in range(1, keys + 1):
            self.setUp()
            a, b, r = QB(80, 0), QB(82, 1), QB(82, 2, years=1, locked=False)
            self.opening_room([a, b, r], year=year)
            firsts += self.rows([r])[0] == 0
        self.assertTrue(0.08 <= firsts / keys <= 0.30, firsts)

    def test_the_first_season_and_later_weeks_are_untouched(self):
        for year, week in ((0, 0), (1, 3)):
            with self.subTest(year=year, week=week):
                self.setUp()
                self.write(0xE576B8, year)
                self.write(0xE576B4, week)
                kid, veteran = QB(80, 0, years=2), QB(84, 1, years=7)
                self.club(4, [kid, veteran, QB(60, 2, years=9)])
                self.enter("opening")
                self.assertEqual(self.rows([kid, veteran]), [0, 1])


# ---- T4: D3 and D2 ----------------------------------------------------------------------------------------------
# (apps, att, cmp, yds, TD, INT) with the season rating x10 on each side of every form boundary.
LINES = {500: (4, 100, 40, 309, 3, 2), 649: (4, 100, 40, 307, 5, 0), 650: (4, 100, 40, 309, 5, 0),
         700: (4, 100, 40, 349, 6, 0), 749: (4, 100, 40, 307, 8, 0), 750: (4, 100, 40, 309, 8, 0),
         800: (4, 100, 40, 429, 8, 0), 849: (4, 100, 40, 547, 8, 0), 850: (4, 100, 40, 549, 8, 0),
         900: (4, 100, 40, 669, 8, 0), 949: (4, 100, 40, 787, 8, 0), 950: (4, 100, 40, 789, 8, 0),
         1100: (4, 100, 40, 1149, 8, 0)}
D3_RECORDS = ((2, 0, 0), (1, 1, 0), (1, 2, 0), (0, 3, 0), (6, 2, 0), (4, 4, 0), (3, 4, 1), (2, 6, 0), (1, 6, 0),
              (0, 16, 0), (8, 8, 0))
D2_RECORDS = ((1, 0, 0), (0, 1, 0), (0, 0, 1), (3, 1, 0), (2, 2, 0), (1, 2, 0), (1, 3, 0), (1, 4, 0), (1, 5, 0),
              (0, 5, 0), (0, 6, 0), (5, 3, 0), (4, 4, 0), (4, 5, 0), (3, 5, 0), (3, 6, 0), (2, 6, 0), (2, 7, 0),
              (0, 16, 0))
CLUB = 12


class SeasonRules(League):
    def d3_room(self, line, gap, *, injured_row0=False):
        starter = QB(80, 0, line=line, injury=0x80000000 | 2 << 22 if injured_row0 else 0)
        backup = QB(80 - gap, 1, line=(1, 5, 3, 30, 0, 0))
        third = QB(55, 2, years=9)
        self.club(CLUB, [starter, backup, third])
        return starter, backup, third

    def test_t4_every_d3_cell_gives_the_listed_threshold(self):
        self.settings(room.STAGE_D2D3 | STAGE_D3, shadow=True, h0_ppm=15000)
        starter, backup, third = self.d3_room(LINES[800], 0)
        self.assertEqual({rating10(*line[1:]) for line in LINES.values()}, set(LINES))
        seen = set()
        for r10, line in LINES.items():
            self.set_line(starter, line)
            for w, l, t in D3_RECORDS:
                self.record(CLUB, w, l, t)
                d, g = l - w, w + l + t
                for gap in (-3, 5, 6, 10, 11, 15, 16, 30):
                    backup.ovr = 80 - gap
                    self.write_player(backup)
                    for leadership in (61, 83, 99):
                        self.coach(CLUB, leadership)
                        count = self.counters()["d3_evaluated"]
                        self.enter("room")
                        self.assertEqual(self.counters()["d3_evaluated"], count + 1)
                        event = self.last()
                        expected = d3_threshold(15000, r10, d, g, gap, coach1000(leadership))
                        self.assertEqual(event[12], expected, (r10, w, l, t, gap, leadership))
                        self.assertEqual(event[3] & 0x0F, 3)
                        self.assertEqual(event[7:12], (d, g, r10, -gap, coach1000(leadership) // 10))
                        exact = (15000 / 1e6 * form_of(r10) * record_of(d) * (60 if g <= 3 else 100) * gapf_of(gap)
                                 / 1e8 * coach1000(leadership) / 1000 * 1e5)
                        self.assertLessEqual(expected, exact + 1e-9)
                        self.assertLess(exact - expected, 5)
                        seen.add((form_of(r10), record_of(d), 60 if g <= 3 else 100, gapf_of(gap), leadership))
        for column, values in ((0, {160, 130, 100, 45, 12}), (1, {10, 50, 100, 170}), (2, {60, 100}),
                               (3, {150, 100, 50, 15}), (4, {61, 83, 99})):
            self.assertEqual({cell[column] for cell in seen}, values)
        # The design's ends and middle (H0 0.015): 1.6 x 1.7 x 1.0 x 1.5 x 1.35, the neutral cell at coach 83.
        self.assertEqual(d3_threshold(15000, 500, 5, 8, 0, 1350), 8262)
        self.assertEqual(d3_threshold(15000, 800, 2, 8, 6, 1003), 1504)
        # H0 comes from the settings record.
        self.set_line(starter, LINES[500])
        self.record(CLUB, 1, 6, 0)
        backup.ovr = 80
        self.write_player(backup)
        self.coach(CLUB, 61)
        for h0 in (5000, 15000, 30000, 1_000_000):
            self.settings(room.STAGE_D2D3 | STAGE_D3, shadow=True, h0_ppm=h0)
            self.enter("room")
            self.assertEqual(self.last()[12], d3_threshold(h0, 500, 5, 7, 0, 1350))

    def test_t4_every_d2_cell_gives_the_listed_threshold(self):
        self.settings(room.STAGE_D2D3, shadow=True)
        starter = QB(80, 0, line=(3, 40, 20, 300, 1, 1))          # under 60 attempts: D3 does not apply
        backup = QB(70, 1, line=(0, 0, 0, 0, 0, 0))
        kid = QB(75, 2, years=1)
        self.club(CLUB, [starter, backup, kid])
        seen = set()
        for w, l, t in D2_RECORDS:
            self.record(CLUB, w, l, t)
            d, g = l - w, w + l + t
            for leadership in (61, 83, 99):
                self.coach(CLUB, leadership)
                for scale in (1000, 670, 1500):
                    self.settings(room.STAGE_D2D3, shadow=True, d2_scale_milli=scale)
                    self.enter("room")
                    event = self.last()
                    self.assertEqual(event[3] & 0x0F, 2)
                    self.assertEqual((event[5], event[6]), (starter.index, kid.index))
                    expected = d2_threshold(d, g, coach1000(leadership), scale)
                    self.assertEqual(event[12], expected, (w, l, t, leadership, scale))
                    base = D2_BASE[max(-1, min(5, d))]
                    exact = base / 1e6 * scale / 1000 * (50 if g == 1 else 100 if g <= 7 else 30) / 100 \
                        * coach1000(leadership) / 1000 * 1e5
                    self.assertLessEqual(expected, exact + 1e-9)
                    self.assertLess(exact - expected, 3)
                    seen.add((base, 50 if g == 1 else 100 if g <= 7 else 30))
        self.assertEqual({cell[0] for cell in seen}, set(D2_BASE.values()))
        self.assertEqual({cell[1] for cell in seen}, {50, 100, 30})
        # The kid must be within 5 points of the starter; 6 below, no decision.
        self.settings(room.STAGE_D2D3, shadow=True)
        count = self.counters()["d2_evaluated"]
        for ovr, evaluated in ((75, 1), (74, 0)):
            kid.ovr = ovr
            self.write_player(kid)
            self.enter("room")
            self.assertEqual(self.counters()["d2_evaluated"], count + evaluated)
            count += evaluated

    def certain_d3(self):
        """A room where D3 must fire: rating under 65, d = 5, gap 0, coach 61, H0 = 1."""
        self.settings(7 | STAGE_D3, h0_ppm=1_000_000)
        self.record(CLUB, 1, 6, 0)
        self.coach(CLUB, 61)
        return self.d3_room(LINES[500], 0)

    def test_t4_injured_row0_manual_human_all_star_and_other_stages_change_nothing(self):
        cases = ("acting", "old code", "injured row 0", "manual human", "human with CPU depth", "all-star",
                 "stage 9", "stage 7", "no game yet", "after game 16", "shadow")
        for case in cases:
            with self.subTest(case=case):
                self.setUp()
                if case == "all-star":
                    for side in (32, 33):
                        self.record(side, 1, 6, 0)
                        self.coach(side, 61)
                    self.settings(7 | STAGE_D3, h0_ppm=1_000_000)
                    qbs = []
                    for side in (32, 33):
                        starter = QB(80, 0, line=LINES[500])
                        qbs += self.club(side, [starter, QB(80, 1), QB(55, 2, years=9)])
                else:
                    qbs = list(self.certain_d3() if case != "injured row 0" else self.d3_room(LINES[500], 0,
                                                                                               injured_row0=True))
                    if case == "injured row 0":
                        self.settings(7 | STAGE_D3, h0_ppm=1_000_000)
                        self.record(CLUB, 1, 6, 0)
                if case.startswith("manual human") or case.startswith("human"):
                    self.write(0xE5775C + 4 * CLUB, 1)
                    self.write(0xE60140, 1 if "CPU depth" in case else 0)
                if case.startswith("stage"):
                    self.write(0xE576A4, int(case[-1]))
                if case == "no game yet":
                    self.record(CLUB, 0, 0, 0)
                if case == "after game 16":
                    self.record(CLUB, 1, 16, 0)
                if case == "shadow":
                    self.settings(7 | STAGE_D3, shadow=True, h0_ppm=1_000_000)
                before = self.table()
                self.enter("room", installed=case != "old code")
                changed = self.table() != before
                self.assertEqual(changed, case in ("acting", "human with CPU depth"))
                if changed:
                    self.assertEqual(self.rows(qbs[:2]), [1, 0])
                fired = [e for e in self.events() if e[3] & 0x0F == 3 and e[4] in (1, 2)]
                self.assertEqual(len(fired), case in ("acting", "human with CPU depth", "shadow"))
                if case == "shadow":
                    self.assertEqual(fired[0][4], room.RESULT_SHADOW)
                    self.assertEqual(self.counters()["shadow_exchanges"], 1)

    def test_t4_a_bye_or_repeated_pass_gives_the_same_answer(self):
        self.settings(room.STAGE_D2D3 | STAGE_D3, h0_ppm=500_000)
        starter, backup, third = self.d3_room(LINES[800], 8)       # every factor 1.0 but coach 1.003: 50150
        self.record(CLUB, 4, 5, 0)
        outcomes = []
        for year in range(120):
            self.reset([starter, backup, third])
            self.write(0xE576B8, year)
            self.write(0xE576B4, 10)
            key = [3, CLUB, year, 4, 5, 0, starter.index, *starter.line[1:]]
            fire = draw(key) < 50150
            self.enter("room")
            self.assertEqual(self.rows([starter, backup]), [1, 0] if fire else [0, 1])
            self.assertEqual(self.last()[12], 50150)
            after = self.table()
            # The bye: the week and both generator words move on, the record and the lines do not.
            self.write(0xE576B4, 11)
            self.write(0xE5FCA8, year * 7 + 1)
            self.write(0xE5FCB0, year * 13 + 5)
            self.enter("room")
            self.enter("room")
            self.assertEqual(self.table(), after)
            outcomes.append(fire)
        self.assertTrue(20 < sum(outcomes) < 100)


class KeptWritesNoLock(League):
    """DESIGN addendum 2, R1: the owner locks only when it has moved a man ahead of another by choice. A D2 or D3 draw
    that keeps the order writes nothing (P6 on 7dd3482a9: 44 of 54 locks came from these kept branches); a fire is a
    move and locks both men, as before."""

    def test_d3_kept_writes_no_lock_and_a_fire_locks_both(self):
        for h0, fire in ((0, False), (1_000_000, True)):
            with self.subTest(fire=fire):
                self.setUp()
                self.settings(STAGE_D3, h0_ppm=h0)
                self.record(CLUB, 1, 6, 0)
                self.coach(CLUB, 61)
                starter = QB(80, 0, line=LINES[500], locked=False)
                backup = QB(80, 1, line=(1, 5, 3, 30, 0, 0), locked=False)
                self.club(CLUB, [starter, backup, QB(55, 2, years=9, locked=False)])
                self.enter("room")
                event = self.last()
                self.assertEqual((event[3] & 0x0F, event[4]), (3, room.RESULT_APPLIED if fire else room.RESULT_KEPT))
                self.assertEqual(self.counters()["d3_drawn"], 1)
                self.assertEqual(self.locks([starter, backup]), [1, 1] if fire else [0, 0])
                self.assertEqual(self.counters()["locks_written"], 2 if fire else 0)

    def test_d2_kept_writes_no_lock_and_a_fire_locks_both(self):
        for scale, fire in ((0, False), (1_000_000, True)):
            with self.subTest(fire=fire):
                self.setUp()
                self.settings(room.STAGE_D2D3, d2_scale_milli=scale)
                self.record(CLUB, 1, 6, 0)
                starter = QB(80, 0, line=(3, 40, 20, 300, 1, 1), locked=False)
                kid = QB(75, 2, years=1, locked=False)
                self.club(CLUB, [starter, QB(70, 1, locked=False), kid])
                self.enter("room")
                event = self.last()
                self.assertEqual((event[3] & 0x0F, event[4]), (2, room.RESULT_APPLIED if fire else room.RESULT_KEPT))
                self.assertEqual(self.counters()["d2_drawn"], 1)
                self.assertEqual(self.locks([starter, kid]), [1, 1] if fire else [0, 0])
                self.assertEqual(self.counters()["locks_written"], 2 if fire else 0)


# ---- T5, T6: what a change writes ----------------------------------------------------------------------------------
class Writes(League):
    def find(self, predicate, keys=range(1, 5000)):
        return next(k for k in keys if predicate(k))

    def scenarios(self):
        """(name, settings, QBs of the room, the two players the decision exchanges, entry); club 20, a fresh league."""
        yield "D1 rookie first", dict(stages=room.STAGE_D1), "opening"
        yield "D4 returning starter", dict(stages=room.STAGE_D4), "room"
        yield "D3 poor play", dict(stages=STAGE_D3, h0_ppm=1_000_000), "room"
        yield "D2 kid's turn", dict(stages=room.STAGE_D2D3, d2_scale_milli=1_000_000), "room"

    def build(self, name):
        club = 20
        if name.startswith("D1"):
            veteran, rookie, third = QB(80, 0), QB(82, 1, years=1, locked=False), QB(60, 2)
            qbs = self.club(club, [veteran, rookie, third])
            # Addendum 2: the season key; rookie first before the first game is a promotion (rows and both locks).
            year = self.find(lambda y: draw([1, club, y, veteran.index, rookie.index]) >= 75000, range(5000))
            self.write(0xE576B8, year)
            return qbs, (veteran, rookie)
        if name.startswith("D4"):
            starter, back, third = QB(80, 0, line=(5, 150, 90, 1000, 5, 5)), \
                QB(81, 2, locked=False, line=(4, 120, 70, 800, 4, 4)), QB(70, 1)
            qbs = self.club(club, [starter, third, back])
            self.record(club, 3, 4, 0)
            year = self.find(lambda y: draw([4, club, y, back.index, starter.index]) < 80000, range(5000))
            self.write(0xE576B8, year)
            return qbs, (starter, back)
        if name.startswith("D3"):
            self.record(club, 1, 6, 0)
            starter, backup, third = QB(80, 0, line=LINES[500]), QB(78, 1), QB(60, 2)
            return self.club(club, [starter, backup, third]), (starter, backup)
        self.record(club, 1, 6, 0)
        starter, backup, kid = QB(80, 0, line=(2, 30, 10, 100, 0, 3)), QB(70, 1), QB(77, 2, years=1)
        return self.club(club, [starter, backup, kid]), (starter, kid)

    def test_t5_a_change_moves_two_rows_and_two_locks_exactly_as_the_native_swap(self):
        for name, settings, entry in self.scenarios():
            with self.subTest(decision=name):
                self.setUp()
                self.settings(**settings)
                qbs, (a, b) = self.build(name)
                before = self.table()
                self.enter(entry)
                after = self.table()
                rows = self.rows(qbs)
                self.assertEqual(sorted(rows), list(range(len(qbs))))
                differ = [i for i in range(len(self.players))
                          if before[i * PLAYER_SIZE:(i + 1) * PLAYER_SIZE] != after[i * PLAYER_SIZE:(i + 1) * PLAYER_SIZE]]
                self.assertEqual(differ, sorted((a.index, b.index)))
                for q in (a, b):
                    old = bytearray(before[q.index * PLAYER_SIZE:(q.index + 1) * PLAYER_SIZE])
                    new = after[q.index * PLAYER_SIZE:(q.index + 1) * PLAYER_SIZE]
                    for at in range(PLAYER_SIZE):
                        if at not in (0x29, 0x52):
                            self.assertEqual(new[at], old[at], hex(at))
                    self.assertEqual(new[0x29] & ~0x1C & 0xFF, old[0x29] & ~0x1C & 0xFF)
                    self.assertEqual(new[0x52], old[0x52] | 1)
                self.assertEqual(rows[qbs.index(b)], 0)
                self.assertEqual(rows[qbs.index(a)], b.row)
                # The standard game's own swap on the same room gives the same bytes.
                self.uc.mem_write(PLAYERS, before)
                self.native_swap(a, b, 20)
                self.assertEqual(self.table(), after)
                # Retail's swap (before the depth-lock owner) moves the rows but sets no lock: not what the
                # design asks for, and the page does not imitate it.
                self.uc.mem_write(PLAYERS, before)
                self.assertEqual(self.counters()["exchanges_written"], 1)

    def test_t5_old_code_changes_nothing_in_the_same_rooms(self):
        for name, settings, entry in self.scenarios():
            with self.subTest(decision=name):
                self.setUp()
                self.settings(**settings)
                self.build(name)
                before = self.table()
                self.enter(entry, installed=False)
                self.assertEqual(self.table(), before)

    def test_t6_no_write_outside_the_page_stack_and_the_two_fields_generators_and_x87_untouched(self):
        from unicorn import UC_HOOK_MEM_WRITE

        self.settings(7 | STAGE_D3, h0_ppm=1_000_000, d2_scale_milli=1_000_000)
        rooms = {}
        for club, name in zip((3, 7, 11, 20), ("D1 rookie first", "D4 returning starter", "D3 poor play",
                                               "D2 kid's turn")):
            # build() always uses club 20; move each room to its own club.
            qbs, pair = self.build(name)
            if club != 20:
                self.clubs[club] = self.clubs.pop(20)
                base, target = CLUBS + CLUB_SIZE * 20, CLUBS + CLUB_SIZE * club
                self.uc.mem_write(target, bytes(self.uc.mem_read(base, 0x120)))
                self.uc.mem_write(base + 0x11C, b"\0")
                self.record(club, *[self.word(FIX + 0x100 * k + 80) for k in range(3)])
                self.record(20, 0, 0, 0)
            rooms[club] = (name, qbs, pair)
        # D1 and D4 above found their keys for club 20; draw again for the clubs they now sit in.
        veteran, rookie = rooms[3][2]
        starter, back = rooms[7][2]
        year = self.find(lambda y: draw([1, 3, y, veteran.index, rookie.index]) >= 75000
                         and draw([4, 7, y, back.index, starter.index]) < 80000, range(100000))
        self.write(0xE576B8, year)
        k = 0x1234567
        self.write(0xBD7F98, 1)                                    # a playoff stat screen was the last reader
        self.uc.mem_write(0xB12680, bytes(range(224)) * 2)
        self.uc.mem_write(0xE5FCA0, bytes(range(223, -1, -1)) * 2)
        self.write(0xE5FCA8, k)
        self.write(0xE5FCB0, 0x89ABCDEF)
        generators = [bytes(self.uc.mem_read(at, n)) for at, n in GENERATORS]
        x87 = (self.x.UC_X86_REG_FPCW, self.x.UC_X86_REG_FPSW, self.x.UC_X86_REG_FPTAG)
        self.fninit()
        self.uc.reg_write(self.x.UC_X86_REG_FPCW, 0x007F)        # single precision, as a Direct3D title may leave it
        state = [self.uc.reg_read(r) for r in x87]
        writes = []
        self.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, at, size, value, data: writes.append((at, size, value)))
        self.enter("opening")
        self.enter("room")
        self.assertEqual([self.uc.reg_read(r) for r in x87], state)
        self.assertEqual([bytes(self.uc.mem_read(at, n)) for at, n in GENERATORS], generators)
        self.assertEqual(self.word(0xBD7F98), 1)
        allowed = set()
        for _, qbs, pair in rooms.values():
            for q in pair:
                allowed.update((q.address + 0x28, q.address + 0x29, q.address + 0x52))
        class_writes = []
        for at, size, value in writes:
            if VA + room.COUNTERS_OFFSET <= at and at + size <= VA + room.RING_CURSOR + 4:
                continue
            if STACK - 0x1000 <= at and at + size <= STACK:
                continue
            if at == 0xBD7F98:
                class_writes.append(value)
                continue
            self.assertTrue(set(range(at, at + size)) <= allowed, (hex(at), size))
        self.assertEqual(class_writes, [0, 1, 0, 1])               # set to 0 and restored, once per pass
        fired = sorted(e[3] & 0x0F for e in self.events() if e[4] == room.RESULT_APPLIED)
        self.assertEqual(fired, [1, 2, 3, 4])
        for name, qbs, (a, b) in rooms.values():
            self.assertEqual(self.rows([b])[0], 0, name)
            self.assertEqual(self.locks([a, b]), [1, 1], name)

    def test_t6_ratings_round_on_the_float_whatever_the_x87_precision(self):
        self.settings(room.STAGE_D4)
        starter = QB(80, 0, line=(5, 150, 90, 1000, 5, 5))
        back = QB(82.5, 1, locked=False, line=(4, 120, 70, 800, 4, 4))   # float 0.825 is 0.82499999: ovr 82
        self.club(20, [starter, back, QB(60, 2)])
        self.assertEqual(overall(0.825), 82)
        self.fninit()
        for control in (0x027F, 0x007F, 0x0C7F):
            self.uc.reg_write(self.x.UC_X86_REG_FPCW, control)
            self.reset([back])
            self.enter("room")
            event = self.last()
            self.assertEqual((event[10], event[12]), (2, 80000))
            self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_FPCW), control)


# ---- T7: passer rating ------------------------------------------------------------------------------------------
class PasserRating(League):
    def test_t7_the_83_signed_lines(self):
        fixture = json.loads((FIXTURES / "qb_room_signed_lines.json").read_text(encoding="utf-8"))
        lines = fixture["lines"]
        self.assertEqual(len(lines), 83)
        self.settings(room.STAGE_D2D3, shadow=True, h0_ppm=0)
        starter = QB(80, 0)
        kid = QB(78, 1, years=1)
        self.club(CLUB, [starter, kid, QB(60, 2)])
        self.record(CLUB, 5, 4, 0)
        self.write(0xBD7F98, 1)
        self.enter("room", installed=False)
        self.assertEqual(self.events(), [])
        rated, first = 0, []
        for apps, att, cmp, yds, td, ints, rating in lines:
            with self.subTest(line=(att, cmp, yds, td, ints)):
                self.set_line(starter, (apps, att, cmp, yds, td, ints))
                self.enter("room")
                event = self.last()
                self.assertEqual(event[3] & 0x0F, 2)
                self.assertEqual(event[9], rating10(att, cmp, yds, td, ints))
                if rating is None:
                    self.assertEqual((att, event[9]), (0, 0))
                else:
                    rated += 1
                    self.assertLessEqual(abs(event[9] * 100 - rating), 100)     # DESIGN 6.1: within 0.1 points
                    first.append(abs(rating10_design_v1(att, cmp, yds, td, ints) * 100 - rating) / 1000)
                self.assertEqual(self.word(0xBD7F98), 1)
        self.assertEqual(rated, 37)
        # Why DESIGN_CHANGES C4: the first integer form of 2.2 read low by up to 0.179 points and missed 0.1 on 18
        # of these 37 lines.
        self.assertEqual(sum(error > .1 for error in first), 18)
        self.assertAlmostEqual(max(first), .179, places=3)
        self.set_line(starter, (17, 584, 371, 3781, 26, 12))
        self.enter("room")
        self.assertEqual(self.last()[9], 883)


# ---- T8: stage 4a, emergency signings (DESIGN 4.1) on the real standard executable ------------------------------
@lru_cache(maxsize=1)
def standard_build():
    if not STANDARD_XBE.is_file():
        raise unittest.SkipTest("the standard Studio build 9f435b38 (beta81 evidence nov19-qb-product) is absent")
    data = STANDARD_XBE.read_bytes()
    if hashlib.sha256(data).hexdigest() != STANDARD_SHA256:
        raise unittest.SkipTest("the standard Studio build differs from 9f435b38")
    return data


def picker_choice(pool, budget):
    """Python mirror of 0x322BB0's choice: scan order, a strictly higher rating with value below the budget."""
    chosen, best = None, None
    for player, rating, value in pool:
        if (best is not None and rating <= best) or value >= budget:
            continue
        chosen, best = player, rating
    return chosen


class SignLeague(League):
    """The standard build with the room page; club 5 is the CPU club under test, the rest are human (no fill)."""

    def image(self):
        return standard_build()

    def setUp(self):
        super().setUp()
        for club in range(LEAGUE_CLUBS):
            base = CLUBS + CLUB_SIZE * club
            self.uc.mem_write(base + 0x19B, b"\x01")                 # the practice-squad owner's reserve marker
            self.uc.mem_write(base + 0x1F3, b"\xa5")
            self.write(0xE5775C + 4 * club, 0 if club == SIGN_CLUB else 1)
        for at, value in ((0xE6013C, 0), (0xE3C278, 200000), (ROOT + 0x38, 0), (ROOT + 0x3C, FREE_AGENTS)):
            self.write(at, value)
        # The practice-squad owner's roster extension block (its removal guard refuses without it; real rosters have it),
        # with its CRC from the owner's own routine 0x14E49EB.
        block = ROOT + 0xC9C00
        self.write(0xB72808, 0xCA000)
        self.uc.mem_write(block, struct.pack("<4I", 0x52354B32, 0x00325653, 0x00200002, 0x00020005))
        self.uc.mem_write(STOP + 0x10, b"\xe8" + struct.pack("<i", 0x14E49EB - (STOP + 0x15)))
        self.uc.reg_write(self.x.UC_X86_REG_EAX, block)
        self.uc.reg_write(self.x.UC_X86_REG_ESP, STACK)
        self.uc.emu_start(STOP + 0x10, STOP + 0x15, count=100_000)
        self.write(block + 0x14, self.uc.reg_read(self.x.UC_X86_REG_EAX))
        self.install(room.settings_record(room.STAGE_SIGN))
        self.free = []

    def roster(self, qbs, *, club=SIGN_CLUB):
        """A 53-man club: the given quarterbacks and LAYOUT's other 51, with real contracts."""
        others = [QB(70 - 3 * k, k, position=position, locked=False) for position, n in LAYOUT.items() for k in range(n)]
        for q in (*qbs, *others):
            q.contract = q.contract or ROSTER_CONTRACT
            q.salary = q.salary or 500
        self.club(club, [*qbs, *others], others=0)
        return qbs

    def free_agents(self, fas):
        for q in fas:
            q.contract = q.contract or FREE_AGENT_CONTRACT
            q.salary = q.salary or 400
            self.add_player(q, None)
        self.free.extend(fas)
        self.write(ROOT + 0x38, len(self.free))
        self.uc.mem_write(FREE_AGENTS, struct.pack(f"<{len(self.free)}I", *(q.address for q in self.free)))
        return fas

    def club_list(self, club=SIGN_CLUB):
        base = CLUBS + CLUB_SIZE * club
        n = self.uc.mem_read(base + 0x11C, 1)[0]
        return list(struct.unpack(f"<{n}I", self.uc.mem_read(base, 4 * n)))

    def fa_list(self):
        n = self.word(ROOT + 0x38)
        return list(struct.unpack(f"<{n}I", self.uc.mem_read(self.word(ROOT + 0x3C), 4 * n)))

    def ledger(self):
        return [struct.unpack("<3I", self.uc.mem_read(LEDGER + 12 * i, 12)) for i in range(self.word(LEDGER_CURSOR))]

    def snapshot(self):
        return (self.table(), bytes(self.uc.mem_read(CLUBS, CLUB_SIZE * LEAGUE_CLUBS)), self.fa_list(), self.ledger())

    def call(self, at, ecx=0, edx=0, stack=()):
        """A fastcall or stdcall into the game that pops its own arguments."""
        frame = struct.pack(f"<{1 + len(stack)}I", STOP, *stack)
        self.uc.mem_write(STACK - len(frame), frame)
        for register, value in ((self.x.UC_X86_REG_ESP, STACK - len(frame)), (self.x.UC_X86_REG_ECX, ecx),
                                (self.x.UC_X86_REG_EDX, edx)):
            self.uc.reg_write(register, value)
        self.uc.emu_start(at, STOP, count=2_000_000)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_ESP), STACK)
        return self.uc.reg_read(self.x.UC_X86_REG_EAX)

    def value(self, q):
        """0x2BD440 exactly as 0x322BB0 calls it (ECX player, EDX 0, stack 0, 1, 0), low 16 bits."""
        return self.call(0x2BD440, q.address, 0, (0, 1, 0)) & 0xFFFF

    def payroll(self, club=SIGN_CLUB):
        team = CLUBS + CLUB_SIZE * club
        self.call(0xC3F00, team)
        return self.word(team + 0x124)

    def enter_sign(self, *, installed=True, want=0, budget=50_000_000):
        """0x248009..0x248015 of the weekly advance: push 1.0 (low), the menu in ECX, `call 0x323870` (installed: the
        hook's call to sign_entry). want (pushed before, at 0x247E64 for stage 8: 0.05) is 0.0 here so the native
        5 percent depth draw cannot sign a quarterback of its own."""
        installed = installed and not OLD_CODE
        call = dict((at, (old, new)) for _, at, old, new in room.sites(VA, room.STAGE_SIGN))[SIGN_SITE]
        call = call[1] if installed else call[0]
        if self.sites.get(SIGN_SITE) != call:
            self.uc.mem_write(SIGN_SITE, call)
            self.uc.ctl_flush_tb()
            self.sites[SIGN_SITE] = call
        self.uc.mem_write(STACK - 4, struct.pack("<f", want))
        incoming = (0x11, 0x22, 0x33, 0x44, 0x55, 0x66, MENU, STACK - 4, 0x8D7)
        for register, value in zip(self.registers, incoming, strict=True):
            self.uc.reg_write(register, value)
        self.uc.emu_start(0x248009, SIGN_RETURN, count=budget)
        self.assertEqual(self.uc.reg_read(self.x.UC_X86_REG_EIP), SIGN_RETURN)
        return tuple(self.uc.reg_read(r) for r in self.registers)

    def x87(self):
        return tuple(self.uc.reg_read(r) for r in (self.x.UC_X86_REG_FPCW, self.x.UC_X86_REG_FPSW,
                                                    self.x.UC_X86_REG_FPTAG))


class Signings(SignLeague):
    def e1_club(self):
        starter = QB(70, 0, line=(4, 120, 70, 800, 5, 3))
        hurt = QB(72, 1, injury=0x80000000 | 2 << 22)
        self.roster([starter, hurt])
        injured, healthy, cheap = self.free_agents([QB(80, injury=0x80000000 | 5 << 22), QB(75), QB(60)])
        return starter, hurt, injured, healthy, cheap

    def test_t8_e1_one_healthy_quarterback_at_53_cuts_a_non_quarterback_and_signs_the_next_healthy_free_agent(self):
        starter, hurt, injured, healthy, cheap = self.e1_club()
        before = self.club_list()
        self.enter_sign()
        after = self.club_list()
        self.assertEqual(len(after), 53)
        self.assertIn(healthy.address, after)
        cut = [p for p in before if p not in after]
        self.assertEqual(len(cut), 1)
        self.assertNotEqual(self.uc.mem_read(cut[0] + 0x35, 1)[0], 0)               # never a quarterback
        self.assertEqual(sorted(self.fa_list()), sorted([injured.address, cheap.address, cut[0]]))
        team = CLUBS + CLUB_SIZE * SIGN_CLUB
        self.assertEqual([(row[0] & 31, row[1], row[2]) for row in self.ledger()],
                         [(9, cut[0], team), (1, healthy.address, team)])               # release, then signing
        counts = self.counters()
        self.assertEqual({k: counts[k] for k in ("sign_passes", "e1_tried", "e1_done", "sign_cuts", "sign_failed")},
                         {"sign_passes": 1, "e1_tried": 1, "e1_done": 1, "sign_cuts": 1, "sign_failed": 0})
        self.assertEqual(self.events(), [(3, 5, SIGN_CLUB, 5, room.RESULT_APPLIED, starter.index, healthy.index, 0, 0, 0,
                                          5, 0, 100000)])

    def test_t8_old_code_signs_nobody_the_game_sees_no_need(self):
        self.e1_club()
        before = self.club_list(), self.fa_list()
        self.enter_sign(installed=False)
        # (The game's own weekly pass still runs: it ticks the free agents' unsigned-weeks bits at +0x25.)
        self.assertEqual((self.club_list(), self.fa_list(), self.ledger()), (*before, []))

    def test_t8_registers_stack_and_x87_at_0x248015_equal_the_unhooked_call(self):
        results = {}
        for installed in (False, True):
            self.setUp()
            self.e1_club()
            self.fninit()
            self.uc.reg_write(self.x.UC_X86_REG_FPCW, 0x007F)
            results[installed] = (self.enter_sign(installed=installed), self.x87())
        self.assertEqual(results[True], results[False])
        self.assertEqual(results[True][0][7], STACK)                    # the caller's two pushes are gone
        self.assertEqual(results[True][0][6], MENU)                     # EBP: the weekly advance's menu
        self.assertEqual(self.counters()["e1_done"], 1)                 # the pass ran (and signed) in the hooked run
        # Around a stub that only pops its 8 bytes like the real routine, every register comes back as it went in.
        self.setUp()
        self.e1_club()
        self.uc.mem_write(0x323870, bytes.fromhex("c20800"))
        self.uc.ctl_flush_tb()
        regs = self.enter_sign()
        self.assertEqual(regs, (0x11, 0x22, MENU, 0x44, 0x55, 0x66, MENU, STACK, 0x8D7))   # ECX: 0x24800E mov ecx,ebp
        self.assertEqual(self.counters()["sign_passes"], 1)
        self.assertEqual(self.word(VA + room.MENU_SLOT), MENU)

    def test_t8_no_cap_room_means_no_cut_and_no_signing(self):
        # economy_value scales every value by the league cap ([0xE3C278] / 75300), so values are read under the cap
        # each case sets.
        starter, hurt, injured, healthy, cheap = self.e1_club()
        self.write(0xE3C278, self.payroll() + 11)                    # cap room minus 10 is 1
        self.assertGreater(min(self.value(healthy), self.value(cheap)), 1)
        before = self.club_list(), self.fa_list()
        self.enter_sign()
        self.assertEqual((self.club_list(), self.fa_list(), self.ledger()), (*before, []))
        counts = self.counters()
        self.assertEqual((counts["e1_tried"], counts["sign_no_candidate"], counts["sign_cuts"]), (1, 1, 0))
        self.assertEqual(self.events()[-1][4:7], (room.RESULT_KEPT, starter.index, 0xFFFF))
        # Room minus 10 just above the cheaper one's value (a fixed point: values follow the cap) and he signs.
        self.setUp()
        starter, hurt, injured, healthy, cheap = self.e1_club()
        payroll, cap = self.payroll(), 0
        for _ in range(8):
            self.write(0xE3C278, cap or payroll + 11)
            cap = payroll + 11 + self.value(cheap)
        self.write(0xE3C278, cap)
        self.assertEqual(cap - payroll - 10, self.value(cheap) + 1)
        self.assertGreater(self.value(healthy), self.value(cheap) + 1)
        self.enter_sign()
        self.assertIn(cheap.address, self.club_list())
        self.assertNotIn(healthy.address, self.club_list())

    def test_t8_the_candidate_avoids_a_cheaper_injured_quarterback_the_picker_would_take(self):
        starter, hurt = self.roster([QB(66, 0), QB(62, 1, injury=0x80000000 | 3 << 22)])
        veteran = QB(85, years=22, injury=0x80000000 | 6 << 22)       # injured, old: cheap for his rating
        prime, young = QB(75, years=5), QB(64, years=2)
        self.free_agents([veteran, prime, young])
        values = {q.address: self.value(q) for q in (veteran, prime, young)}
        pool = [(q.address, q.ovr, values[q.address]) for q in self.free]
        self.assertLess(values[veteran.address], values[prime.address])
        # The picker before #49 (picker_choice: no injury test) took the injured veteran at any budget that reached prime
        # (economy_cover's 0xFFFF, or value(prime) + 1), so the candidate rule stepped down to young.
        self.assertEqual(picker_choice(pool, 0xFFFF), veteran.address)
        self.assertEqual(picker_choice(pool, values[prime.address] + 1), veteran.address)
        expected = next(q for q in sorted((prime, young), key=lambda q: -q.ovr)
                        if picker_choice(pool, values[q.address] + 1) == q.address)
        self.assertIs(expected, young)
        self.enter_sign()
        roster = self.club_list()
        # #49: the picker passes the injured veteran by (the economy's revision 12 calls), so E1 signs prime, the best
        # healthy man within the room; before #49 it signed young.
        from mod_editor.core import nfl2k5_franchise_economy as economy
        signed, other = (prime, young) if hasattr(economy, "PICKER_PARTS") else (young, prime)
        self.assertIn(signed.address, roster)
        self.assertNotIn(veteran.address, roster)
        self.assertNotIn(other.address, roster)

    def test_t8_a_human_club_is_untouched_with_auto_sign_on_or_off(self):
        # C21 rule 5 (coordinator 11/20): E1/E2 never act on a user's club, auto sign/cut or not (the floor keeps F4).
        # The economy's own fill would serve 31 human clubs as soon as auto sign/cut is on, so this case stubs
        # 0x323870 (ret 8) and leaves only club 5 in the league table: the pass's own gate is what is tested.
        for auto, signs in ((0, False), (1, False)):
            with self.subTest(auto_sign=auto):
                self.setUp()
                self.e1_club()
                self.write(0xE5775C + 4 * SIGN_CLUB, 1)
                self.write(0xE6013C, auto)
                for club in range(LEAGUE_CLUBS):
                    if club != SIGN_CLUB:
                        self.write(0xE5786C + 4 * club, 0)
                self.uc.mem_write(0x323870, bytes.fromhex("c20800"))
                self.uc.ctl_flush_tb()
                before = self.snapshot()
                self.enter_sign()
                self.assertEqual(self.snapshot() != before, signs)
                self.assertEqual(self.counters()["sign_skip_human"], 1)
                self.assertEqual(self.counters()["sign_passes"], 1)

    def test_t8_stages_7_and_9_and_shadow_change_nothing(self):
        for case in ("stage 7", "stage 9", "shadow", "stage 8"):
            with self.subTest(case=case):
                runs = []
                for installed in (False, True):
                    self.setUp()
                    self.e1_club()
                    if case.startswith("stage"):
                        self.write(0xE576A4, int(case[-1]))
                    if case == "shadow":
                        self.settings(room.STAGE_SIGN, shadow=True)
                    self.enter_sign(installed=installed)
                    runs.append(self.snapshot())
                self.assertEqual(runs[1] == runs[0], case != "stage 8")
                counts = self.counters()
                self.assertEqual(counts["sign_passes"], 1)
                self.assertEqual(counts["sign_inactive"], int(case in ("stage 7", "stage 9")))
                if case == "shadow":
                    self.assertEqual((counts["sign_shadow"], self.events()[-1][4]), (1, room.RESULT_SHADOW))


class SecondSignings(SignLeague):
    """E2: the starter is lost to injured reserve and the market has better."""

    def e2_club(self, *, ir_ovr=80, weeks=4, season=False, market=75, stages=room.STAGE_SIGN | room.STAGE_E2,
                linked=True):
        starter = QB(70, 0, line=(5, 150, 90, 1000, 6, 4))
        backup = QB(66, 1, line=(1, 10, 6, 70, 0, 0))
        self.roster([starter, backup])
        lost = QB(ir_ovr, injury=0x80000000 | weeks << 22 if weeks else 0)
        self.add_player(lost, None)
        store = bytearray(0x40 + 0xA4 * 32)
        struct.pack_into("<II", store, 0, 0x52493236, 1)
        club = 0x40 + 0xA4 * SIGN_CLUB
        store[club] = 1
        struct.pack_into("<IhBB", store, club + 4, lost.address, 0, 1 if season else 0, 1)
        self.uc.mem_write(IR_STORE, bytes(store))
        self.install(room.settings_record(stages), ir_store_va=IR_STORE if linked else 0)
        (fa,) = self.free_agents([QB(market)])
        self.record(SIGN_CLUB, 3, 4, 0)
        return starter, backup, lost, fa

    def key(self, starter, fa, year):
        return [6, SIGN_CLUB, year, 3, 4, 0, fa.index, starter.line[1], starter.line[3]]

    def test_t8_e2_signs_on_half_the_draws_and_only_when_every_condition_holds(self):
        outcomes = []
        for year in range(12):
            self.setUp()
            self.write(0xE576B8, year)
            starter, backup, lost, fa = self.e2_club()
            expected = draw(self.key(starter, fa, year)) < 50000
            self.enter_sign()
            self.assertEqual(fa.address in self.club_list(), expected, year)
            event = self.events()[-1]
            self.assertEqual(event[3:7], (6, room.RESULT_APPLIED if expected else room.RESULT_KEPT,
                                          starter.index, fa.index))
            self.assertEqual(event[12], 50000)
            outcomes.append(expected)
        self.assertTrue(any(outcomes) and not all(outcomes))
        year = outcomes.index(True)
        for case, kwargs, applies in (("3 weeks left", {"weeks": 3}, True), ("2 weeks left", {"weeks": 2}, False),
                                      ("out for the season", {"weeks": 0, "season": True}, True),
                                      ("lost man only 2 better", {"ir_ovr": 72}, False),
                                      ("market only 1 better", {"market": 71}, False),
                                      ("E2 bit off", {"stages": room.STAGE_SIGN}, False),
                                      ("store not linked", {"linked": False}, False)):
            with self.subTest(case=case):
                self.setUp()
                self.write(0xE576B8, year)
                starter, backup, lost, fa = self.e2_club(**kwargs)
                self.enter_sign()
                self.assertEqual(fa.address in self.club_list(), applies and draw(self.key(starter, fa, year)) < 50000)
                self.assertEqual(self.counters()["e2_tried"], int(applies))
                self.assertEqual(self.counters()["sign_ir_unlinked"], int(case == "store not linked"))


# ---- C21 (coordinator's ruling 11/20): E1/E2's make-room release protects stars ---------------------------------
HALF = 0x246C40                       # a float 0.5 next to the injury-aware rating stub below


def injury_aware_rating(uc):
    """0x246D80 as the game rates: flag 1 (EDX) discounts an injured man (+0x23 bit 7; here by half, P5's images show
    a hurt 90 CB at 63), flag 0 does not. jmp 0x246C00: fld [ecx+0x36]; test edx,edx; jz ret; test byte [ecx+0x23],0x80;
    jz ret; fmul [HALF]; ret."""
    uc.mem_write(0x246D80, b"\xe9" + struct.pack("<i", 0x246C00 - 0x246D85))
    uc.mem_write(0x246C00, bytes.fromhex("d9413685d2740cf64123807406d80d") + struct.pack("<I", HALF) + b"\xc3")
    uc.mem_write(HALF, struct.pack("<f", 0.5))
    uc.ctl_flush_tb()


class ProtectedRelease(SignLeague):
    """E1 at 53 releases the lowest-rated man among the ten lowest (QB, K and P left out), never one first on his
    position's chart and never one his position needs to keep its minimum of healthy men; nobody: no signing."""

    def setUp(self):
        super().setUp()
        injury_aware_rating(self.uc)

    def e1_star_club(self):
        starter, hurt = self.roster([QB(70, 0, line=(4, 120, 70, 800, 5, 3)), QB(72, 1, injury=0x80000000 | 2 << 22)])
        roster = self.clubs[SIGN_CLUB]
        star = [q for q in roster if q.position == 13][1]               # a guard on row 1, hurt for 4 weeks
        star.ovr, star.injury, star.salary = 95, 0x80000000 | 4 << 22, 3000
        self.write_player(star)
        lowest = [q for q in roster if q.position == 3][5]              # WR row 5, 55: first of the two 55s listed
        (fa,) = self.free_agents([QB(75)])
        return starter, hurt, star, lowest, fa

    def released(self, before):
        return [p for p in before if p not in self.club_list()]

    def test_c21_the_smart_cut_would_release_the_hurt_95_guard(self):
        # The scenario: the economy's smart cut (0x2BF9A0, what E1 called before C21) rates by 0x246D80(p, 1), so the
        # hurt 95 guard rates 47.5, the lowest at a position above its keep target (4 guards, keep 3): he goes.
        starter, hurt, star, lowest, fa = self.e1_star_club()
        before = self.club_list()
        self.call(0x2BF9A0, CLUBS + CLUB_SIZE * SIGN_CLUB, 52)
        self.assertEqual(self.released(before), [star.address])

    def test_c21_e1_releases_the_lowest_rated_eligible_man_not_the_star(self):
        starter, hurt, star, lowest, fa = self.e1_star_club()
        before = self.club_list()
        self.enter_sign()
        self.assertEqual(self.released(before), [lowest.address])
        self.assertIn(star.address, self.club_list())
        self.assertIn(fa.address, self.club_list())
        self.assertEqual(len(self.club_list()), 53)
        counts = self.counters()
        self.assertEqual((counts["e1_done"], counts["sign_cuts"], counts["sign_skip_protected"]), (1, 1, 0))

    def test_c21_never_a_quarterback_kicker_or_punter_even_rated_lowest(self):
        starter, hurt, star, lowest, fa = self.e1_star_club()
        roster = self.clubs[SIGN_CLUB]
        spare = [q for q in roster if q.position == 15][4]               # DT row 4 becomes a second kicker, row 1
        spare.position, spare.row, spare.ovr = 1, 1, 5
        punter = next(q for q in roster if q.position == 2)
        punter.ovr = 5
        hurt.ovr = 5
        for q in (spare, punter, hurt):
            self.write_player(q)
        before = self.club_list()
        self.enter_sign()
        (gone,) = self.released(before)
        self.assertNotIn(self.uc.mem_read(gone + 0x35, 1)[0], (0, 1, 2))
        self.assertEqual(gone, lowest.address)

    def test_c21_no_release_and_no_signing_when_the_ten_lowest_are_starters_or_needed(self):
        starter, hurt, star, lowest, fa = self.e1_star_club()
        roster = self.clubs[SIGN_CLUB]
        for q in roster:                     # every row 0 man rates 50, every other man 90: the ten lowest all start
            if q.position not in (0, 1, 2):
                q.ovr, q.injury = (50 if q.row == 0 else 90), 0
                self.write_player(q)
        before = self.club_list(), self.fa_list()
        self.enter_sign()
        self.assertEqual((self.club_list(), self.fa_list(), self.ledger()), (*before, []))
        counts = self.counters()
        self.assertEqual((counts["e1_tried"], counts["e1_done"], counts["sign_cuts"], counts["sign_skip_protected"]),
                         (1, 0, 0, 1))
        self.assertEqual(self.events()[-1][3:7], (5, room.RESULT_KEPT, starter.index, fa.index))
        # A man below the ten lowest whose position sits at its minimum of healthy men stays as well: the four safeties
        # (FS and SS minimum 2 each) and the two centers are the lowest rated and not first on their charts.
        self.setUp()
        starter, hurt, star, lowest, fa = self.e1_star_club()
        roster = self.clubs[SIGN_CLUB]
        for q in roster:
            if q.position not in (0, 1, 2):
                q.ovr, q.injury = (40 if q.position in (5, 6, 12) else 50 if q.row == 0 else 90), 0
                self.write_player(q)
        before = self.club_list(), self.fa_list()
        self.enter_sign()
        self.assertEqual((self.club_list(), self.fa_list()), before)
        self.assertEqual(self.counters()["sign_skip_protected"], 1)


class ProtectedReleaseBoundaries(SignLeague):
    """The E1/E2 review's F3: rule (a)'s boundary and "injured or healthy makes no difference", each failing on the
    reviewer's mutation (rev-qb34/e12/mut: MB `lower >= 11`, ME injured men never eligible)."""
    e1_star_club = ProtectedRelease.e1_star_club

    def setUp(self):
        super().setUp()
        injury_aware_rating(self.uc)

    def flat_club(self):
        """e1_star_club with every man but QB, K and P healthy and rated 90 (flag 0 and 1 alike)."""
        starter, hurt, star, lowest, fa = self.e1_star_club()
        roster = self.clubs[SIGN_CLUB]
        for q in roster:
            if q.position not in (0, 1, 2):
                q.ovr, q.injury = 90, 0
                self.write_player(q)
        return starter, roster, lowest, fa

    def test_c21_exactly_9_rated_below_goes_exactly_10_signs_nobody(self):
        for below, goes in ((9, True), (10, False)):
            with self.subTest(below=below):
                self.setUp()
                starter, roster, target, fa = self.flat_club()
                firsts = [q for q in roster if q.row == 0 and q.position not in (0, 1, 2)]     # 14: never eligible (b)
                for k, q in enumerate(firsts[:below]):
                    q.ovr = 30 + k
                    self.write_player(q)
                target.ovr = 50                                                # WR row 5: the lowest eligible man
                self.write_player(target)
                before = self.club_list(), self.fa_list()
                self.enter_sign()
                if goes:
                    self.assertEqual([p for p in before[0] if p not in self.club_list()], [target.address])
                    self.assertIn(fa.address, self.club_list())
                else:
                    self.assertEqual((self.club_list(), self.fa_list()), before)
                    self.assertEqual(self.counters()["sign_skip_protected"], 1)

    def test_c21_an_injured_man_at_a_group_above_its_healthy_minimum_goes(self):
        for injured in (True, False):
            with self.subTest(injured=injured):
                self.setUp()
                starter, roster, target, fa = self.flat_club()               # WR: 6, minimum 5 healthy
                target.ovr, target.injury = 40, (0x80000000 | 4 << 22 if injured else 0)
                self.write_player(target)
                before = self.club_list()
                self.enter_sign()
                self.assertEqual([p for p in before if p not in self.club_list()], [target.address])
                self.assertIn(fa.address, self.club_list())


class ProtectedReleaseE2(SignLeague):
    """C21 rule 4: E2 releases under the same rule. (The plain rating stub here: E2's own test of L, gap(L, S') >= 3,
    rates the man on injured reserve by 0x246D80(p, 1), which the injury-aware stub would discount. Without the
    discount the smart cut would take the lowest-rated man at a position above its keep target, a DT on row 4.)"""
    e2_club = SecondSignings.e2_club
    key = SecondSignings.key

    def fire_year(self):
        for year in range(12):
            self.setUp()
            self.write(0xE576B8, year)
            starter, backup, lost, fa = self.e2_club()
            if draw(self.key(starter, fa, year)) < 50000:
                return year
        self.fail("no E2 draw fired in 12 years")

    def star_e2_club(self, year):
        self.setUp()
        self.write(0xE576B8, year)
        starter, backup, lost, fa = self.e2_club()
        roster = self.clubs[SIGN_CLUB]
        star = [q for q in roster if q.position == 13][1]
        star.ovr, star.injury, star.salary = 95, 0x80000000 | 4 << 22, 3000
        self.write_player(star)
        return starter, fa, star, [q for q in roster if q.position == 3][5], roster

    def test_c21_e2_releases_the_lowest_rated_eligible_man_not_the_star(self):
        year = self.fire_year()
        starter, fa, star, lowest, roster = self.star_e2_club(year)
        before = self.club_list()
        self.enter_sign()
        self.assertEqual([p for p in before if p not in self.club_list()], [lowest.address])
        self.assertIn(fa.address, self.club_list())
        self.assertEqual((self.counters()["e2_done"], self.counters()["sign_skip_protected"]), (1, 0))

    def test_c21_e2_signs_nobody_when_nobody_may_go(self):
        year = self.fire_year()
        starter, fa, star, lowest, roster = self.star_e2_club(year)
        for q in roster:
            if q.position not in (0, 1, 2):
                q.ovr, q.injury = (50 if q.row == 0 else 90), 0
                self.write_player(q)
        before = self.club_list(), self.fa_list()
        self.enter_sign()
        self.assertEqual((self.club_list(), self.fa_list()), before)
        counts = self.counters()
        self.assertEqual((counts["e2_tried"], counts["e2_done"], counts["sign_skip_protected"]), (1, 0, 1))
        self.assertEqual(self.events()[-1][3:7], (6, room.RESULT_KEPT, starter.index, fa.index))


class E2NeedRatesTheHurtStarterUnhurt(SignLeague):
    """C21 addendum (lead 11/20): E2's need test rates the man on injured reserve, L, by 0x246D80(p, 0). With flag 1
    (the injury-aware stub halves a hurt man) "L is 3+ better than S'" almost never held for a hurt L."""
    e2_club = SecondSignings.e2_club

    def setUp(self):
        super().setUp()
        injury_aware_rating(self.uc)

    def test_c21_a_hurt_90_starter_behind_an_80_is_a_need(self):
        starter, backup, lost, fa = self.e2_club(ir_ovr=90, market=85)
        starter.ovr = 80
        self.write_player(starter)
        self.enter_sign()
        counts = self.counters()
        self.assertEqual((counts["e2_tried"], counts["e2_drawn"]), (1, 1))
        self.assertEqual(self.events()[-1][3], 6)

    def test_c21_a_hurt_82_starter_behind_an_80_is_not(self):
        starter, backup, lost, fa = self.e2_club(ir_ovr=82, market=85)
        starter.ovr = 80
        self.write_player(starter)
        self.enter_sign()
        self.assertEqual(self.counters()["e2_tried"], 0)

if __name__ == "__main__":
    unittest.main()
