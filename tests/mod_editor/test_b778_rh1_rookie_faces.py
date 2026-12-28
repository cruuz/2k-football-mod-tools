"""b778-rh1 rookie faces: tables, the in-place generator code under Unicorn, the bank, the names and the portraits.

b779-rf3: prospect bodies (region A), the down-weighted zone (region D), the v3 bank with legacy ids.
b81 rookie-faces: rare homely / ugly faces (each row's rare tail and the last third of its hanging faces), measured with
region D on the shipped bank and with the game's own class loop."""
from __future__ import annotations

import collections
import hashlib
import json
import math
import os
import random
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_prospect_names as pn  # noqa: E402
from mod_editor.core import nfl2k5_rookie_faces as rf  # noqa: E402

RETAIL_XBE = os.environ.get("NFL2K5_RETAIL_XBE")


def shipped_pool():
    rows = pn.read_csv(pn.SHIPPED_CSV.read_text(encoding="utf-8"))
    return [r.first for r in rows], [r.last for r in rows]


def toy_bank(count=40, hanging=5, start=2200, rare=10):
    rows = [dict(tone=b // 3, build=b % 3, start=start + count * b, count=count, hanging=hanging) for b in range(rf.BUCKETS)]
    base = start + count * rf.BUCKETS
    for g, group in enumerate(rf.RARE_GROUPS):
        for build in range(3):
            rows.append(dict(tone=rf.RARE_TONES[g], build=build, group=group, start=base + rare * (3 * g + build),
                             count=rare, hanging=0))
    return {"buckets": rows}


RARE_ROW = 347


def same_code_surnames(table, row=0, count=41):
    """b780 GEN1: ordinary surnames with the same name-odds code as pool row `row`, so a test that varies only the
    first name keeps every full name different (namefix redraws a repeated full name) without moving the coin."""
    code = lambda i: (table[rf.T_LASTBITS + (i >> 2)] >> ((i & 3) * 2)) & 3  # noqa: E731
    rows = [i for i in range(445) if code(i) == code(row) and not RARE_ROW <= i < RARE_ROW + 3]
    return rows[:count]


class Tables(unittest.TestCase):
    def setUp(self):
        self.firsts, self.lasts = shipped_pool()
        self.table = rf.tables(self.firsts, self.lasts, toy_bank())

    def test_layout(self):
        t = self.table
        self.assertEqual(len(t), rf.TABLE_DATA)
        self.assertEqual(struct.unpack_from("<H", t, rf.T_NICK0)[0], 445)
        self.assertEqual(t[rf.T_NICKMASK], rf.NICKMASK)
        self.assertEqual(struct.unpack_from("<HH", t, rf.T_RS0)[0], RARE_ROW)
        self.assertEqual(struct.unpack_from("<H", t, rf.T_RFIRST0)[0], rf.POOL_COUNT - len(rf.RARE_FIRSTS))
        self.assertEqual(tuple(t[rf.T_TONES:rf.T_TONES + 2]), rf.RARE_TONES)
        self.assertEqual(list(t[rf.T_TCB:rf.T_TCB + 4]), sorted(t[rf.T_TCB:rf.T_TCB + 4]))
        sig = list(t[rf.T_SIG:rf.T_SIG + 32])
        self.assertEqual(sig, sorted(sig))
        self.assertEqual((sig[0], sig[-1]), (0, 255))
        for b in range(rf.BUCKETS):
            self.assertEqual(struct.unpack_from("<HH", t, rf.T_BUCKETS + 4 * b), (2200 + 40 * b, 40 | 5 << 9))
        for r in range(6):
            self.assertEqual(struct.unpack_from("<HH", t, rf.T_BUCKETS + 4 * (18 + r)), (2200 + 720 + 10 * r, 10))
        self.assertEqual(struct.unpack_from("<H", t, rf.T_ROWEND)[0], 2200 + 720 + 60, "b81: the id after the last row")
        self.assertEqual(rf.T_ROWEND + 2, rf.T_LASTBITS)
        self.assertTrue(rf.T_LASTBITS + (rf.POOL_COUNT + 3) // 4 <= rf.TABLE_DATA)

    def test_fields_do_not_overlap(self):
        """b81 rookie-faces moved NICK0..BUCKETS down to fit the row-end word; every field keeps its own bytes."""
        fields = [(rf.T_POS, 17), (rf.T_TONES, 2), (rf.T_FIRST, 32), (rf.T_LASTCODE, 4), (rf.T_SIG, 32), (rf.T_TCB, 4),
                  (rf.T_TCO, 1), (rf.T_RFIRST0, 2), (rf.T_NICK0, 2), (rf.T_NICKMASK, 1), (rf.T_RS0, 2),
                  (rf.T_CANARY, 2), (rf.T_BUCKETS, 4 * rf.ROWS), (rf.T_ROWEND, 2), (rf.T_LASTBITS, (rf.POOL_COUNT + 3) // 4)]
        used = [i for at, n in fields for i in range(at, at + n)]
        self.assertEqual(len(used), len(set(used)))
        self.assertLessEqual(max(used), rf.TABLE_DATA - 1)

    def test_rare_tail_leaves_the_row_word(self):
        """b81 rookie-faces: the row word counts the ordinary faces; the rare tail is the rest of the row."""
        bank = toy_bank()
        for k, row in enumerate(bank["buckets"]):
            row["rare"] = k % 4
        t = rf.tables(self.firsts, self.lasts, bank)
        for b, row in enumerate(bank["buckets"]):
            start, word = struct.unpack_from("<HH", t, rf.T_BUCKETS + 4 * b)
            self.assertEqual((start, word & 511, word >> 9), (row["start"], row["count"] - b % 4, row["hanging"]))
        gap = toy_bank()
        gap["buckets"][18]["start"] += 1
        with self.assertRaises(rf.RookieFacesError):
            rf.tables(self.firsts, self.lasts, gap)
        whole = toy_bank()
        whole["buckets"][3]["rare"] = whole["buckets"][3]["count"]
        with self.assertRaises(rf.RookieFacesError):
            rf.tables(self.firsts, self.lasts, whole)

    def test_sigmoid_table_is_the_exact_math_bytes(self):
        self.assertEqual(list(self.table[rf.T_SIG:rf.T_SIG + 32]),
                         [0, 0, 0, 0, 1, 1, 2, 4, 6, 10, 15, 24, 38, 57, 82, 112, 144, 174, 199, 218, 232, 241,
                          246, 250, 252, 254, 255, 255, 255, 255, 255, 255])

    def test_emitted_sigmoid_bytes_do_not_come_from_the_platform_libm(self):
        original = math.exp

        def foreign(x):
            raise AssertionError("the emitted table consulted the platform libm")

        math.exp = foreign
        try:
            table = rf.tables(self.firsts, self.lasts, toy_bank())
        finally:
            math.exp = original
        self.assertEqual(table, self.table)

    def test_first_bands_rise(self):
        bands = struct.unpack_from("<32b", self.table, rf.T_FIRST)
        self.assertEqual(list(bands), sorted(bands), "the shipped first names are sorted by Black likelihood")
        self.assertLess(bands[0], -30)
        self.assertGreater(bands[-1], 40)

    def test_position_shares_match_tides(self):
        """Over the pool's own uniform draws the coin lands on Black at each position's TIDES share."""
        t = self.table
        sig = t[rf.T_SIG:rf.T_SIG + 32]
        n0 = struct.unpack_from("<H", t, rf.T_NICK0)[0]
        firsts = [struct.unpack_from("<b", t, rf.T_FIRST + (i * 32) // n0)[0] for i in range(n0)]
        lasts = []
        for i in range(rf.POOL_COUNT):
            code = (t[rf.T_LASTBITS + (i >> 2)] >> ((i & 3) * 2)) & 3
            lasts.append(struct.unpack_from("<b", t, rf.T_LASTCODE + code)[0])
        for k, pos in enumerate(rf.POSITIONS):
            term = struct.unpack_from("<b", t, rf.T_POS + k)[0]
            share = sum(sig[max(0, min(31, (term + f + l + 128) >> 3))] for f in firsts for l in lasts) / (
                256 * len(firsts) * len(lasts))
            self.assertAlmostEqual(share, rf.P_BLACK[pos], delta=0.04, msg=pos)

    def test_name_odds_direction(self):
        names = rf.load_names()
        first = {k.upper(): v for k, v in names["first"].items()}
        for black in ("JAMAL", "DEANDRE", "TYREEK", "JALEN"):
            if black in first:
                self.assertGreater(first[black], 24, black)
        for white in ("CONNOR", "TANNER", "COLE", "HUNTER"):
            if white in first:
                self.assertLess(first[white], -24, white)
        self.assertEqual(len(names["nicknames"]), rf.POOL_COUNT - 445 - len(rf.RARE_FIRSTS))


class Names(unittest.TestCase):
    def test_shipped_pool(self):
        firsts, lasts = shipped_pool()
        names = rf.load_names()
        self.assertEqual(firsts[445:473], names["nicknames"])
        self.assertEqual(tuple(firsts[473:]), rf.RARE_FIRSTS)
        self.assertEqual(rf.rare_layout(firsts, shipped_pool()[1]), (RARE_ROW, 473))
        lr = [names["first"][n] for n in firsts[:445]]
        self.assertEqual(lr, sorted(lr))
        layout = pn.plan_layout(pn.read_csv(pn.SHIPPED_CSV.read_text(encoding="utf-8")))
        self.assertLessEqual(layout.bytes_used, pn.BUDGET)
        self.assertEqual(layout.boundary, pn.SHIPPED_BOUNDARY, "every recorded surname call-out is kept")
        for nick in names["nicknames"]:
            self.assertEqual(pn.validate_name(nick, "nickname"), nick)
            self.assertLessEqual(len(nick), pn.MAX_NAME_CHARS)

    def test_suffixes(self):
        """b778-rh2: about 4 % of surname draws carry a suffix (nflverse 2025-26 rosters: 5.0 %), mostly Jr., all on
        number-announced rows, every name within the 12-character limit."""
        rows = pn.read_csv(pn.SHIPPED_CSV.read_text(encoding="utf-8"))
        suffixed = [r for r in rows if r.last.split(" ")[-1] in ("Jr.", "Sr.", "II", "III", "IV")]
        self.assertEqual(len(suffixed), 21)
        self.assertTrue(all(not r.retained and len(r.last) <= pn.MAX_NAME_CHARS for r in suffixed))
        kinds = collections.Counter(r.last.split(" ")[-1] for r in suffixed)
        self.assertEqual(kinds, collections.Counter({"Jr.": 13, "III": 3, "II": 3, "IV": 1, "Sr.": 1}))
        names = rf.load_names()
        for r in suffixed:
            self.assertEqual(names["last"][r.last], names["last"].get(r.last.split(" ")[0], names["last"][r.last]))

    def test_space_rules(self):
        self.assertEqual(pn.validate_name("Riff Raff", "x"), "Riff Raff")
        with self.assertRaises(pn.ProspectNamesError):
            pn.validate_name("Riff  Raff", "x")

    def test_nick0(self):
        names = rf.load_names()
        firsts, _ = shipped_pool()
        self.assertEqual(rf.nick0(firsts, names), 445)
        self.assertEqual(rf.nick0(["Michael"] * rf.POOL_COUNT, names), rf.POOL_COUNT)
        self.assertEqual(rf.rare_layout(["Michael"] * rf.POOL_COUNT, ["Smith"] * rf.POOL_COUNT), (rf.RS0_OFF, rf.POOL_COUNT))


# ------------------------------------------------------------------------------------------- the native code
def _emulator(table, rand_seed=1):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0x0, 0x1000000)
    mu.mem_map(0x2000000, 0x600000)
    for va, data in rf._spans(table):
        mu.mem_write(va, data)
    # a stand-in for the game's rand() at 0x48B50 (ecx = generator): xorshift32 state at 0xE5FCA0, eax = next
    rand = bytes.fromhex(
        "8b01"          # mov eax,[ecx]
        "89c2c1e20d31d0"  # mov edx,eax; shl edx,13; xor eax,edx
        "89c2c1ea1131d0"  # mov edx,eax; shr edx,17; xor eax,edx
        "89c2c1e20531d0"  # mov edx,eax; shl edx,5; xor eax,edx
        "8901c3")        # mov [ecx],eax; ret
    mu.mem_write(rf.RAND_VA, rand)
    mu.mem_write(0xE5FCA0, struct.pack("<I", 0x9E3779B9 ^ rand_seed))
    return mu


OBJ, TABLE, ENTRIES, STACK, SENT = 0x2000000, 0x2100000, 0x2300000, 0x2400000, 0x2500000


def run_class(table, prospects, roster_photos=(), seed=1, keep_body=False, roster_names=(), hair=None):
    """Region A (b779-rf3: body draw + generic head shape), then region B..D, per prospect.  Unless keep_body, the
    prospect's given weight is written back after region A so the face tests choose the build.  roster_names: (first,
    last) pool rows of players already on the roster (b780 GEN1), after the roster_photos records."""
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESI, UC_X86_REG_ESP
    mu = _emulator(table, seed)
    roster_photos = list(roster_photos) + [0xFFFF] * len(roster_names)
    n = len(roster_photos) + len(prospects)
    mu.mem_write(OBJ, struct.pack("<II", n, TABLE))
    mu.mem_write(OBJ + 0x50, struct.pack("<II", rf.POOL_COUNT, ENTRIES))
    mu.mem_write(rf.ROSTER_VA, struct.pack("<I", OBJ))
    firsts, lasts = shipped_pool()
    for i in range(rf.POOL_COUNT):
        mu.mem_write(ENTRIES + 8 * i, struct.pack("<II", 0x2200000 + 64 * i, 0x2280000 + 64 * i))
        mu.mem_write(0x2200000 + 64 * i, firsts[i].encode("utf-16-le") + b"\0\0")
        mu.mem_write(0x2280000 + 64 * i, lasts[i].encode("utf-16-le") + b"\0\0")
    for k, photo in enumerate(roster_photos):
        mu.mem_write(TABLE + k * 0x54 + 6, struct.pack("<H", photo))
    for k, (fi, li) in enumerate(roster_names, len(roster_photos) - len(roster_names)):
        mu.mem_write(TABLE + k * 0x54 + 0x10, struct.pack("<II", 0x2200000 + 64 * fi, 0x2280000 + 64 * li))
    if hair is not None:                 # b780 GEN1 Q81: (va, helper bytes) installed and HAIRPTR pointed at it
        mu.mem_write(hair[0], hair[1])
        mu.mem_write(rf.HAIRPTR_VA, struct.pack("<I", hair[0]))
    rng = random.Random(seed)
    out = []
    for j, (fi, li, pos, wt) in enumerate(prospects):
        rec = TABLE + (len(roster_photos) + j) * 0x54
        blob = bytearray(rng.getrandbits(8) for _ in range(0x54))
        struct.pack_into("<II", blob, 0x10, 0x2200000 + 64 * fi, 0x2280000 + 64 * li)
        blob[0x35], blob[0x2A] = pos, wt - 150
        mu.mem_write(rec, bytes(blob))
        mu.reg_write(UC_X86_REG_ESI, rec)
        mu.reg_write(UC_X86_REG_ESP, STACK + 0x800)
        mu.emu_start(rf.REGION_A, rf.REGION_A_END, count=100_000)
        body = bytes(mu.mem_read(rec + 0x2A, 2))
        if not keep_body:
            mu.mem_write(rec + 0x2A, bytes((wt - 150,)))
        sp = STACK + 0x1000
        mu.mem_write(sp, struct.pack("<IIII", 0x11, 0x22, 0x33, 0x44) + bytes(8) + struct.pack("<II", SENT, 0))
        mu.reg_write(UC_X86_REG_ESP, sp)
        mu.reg_write(UC_X86_REG_ESI, rec)
        mu.reg_write(UC_X86_REG_EAX, 0xC0FFEE)
        mu.emu_start(rf.REGION_B, SENT, count=1_000_000)
        r = bytes(mu.mem_read(rec, 0x54))
        d18, d20 = struct.unpack_from("<I", r, 0x18)[0], struct.unpack_from("<I", r, 0x20)[0]
        out.append(dict(photo=struct.unpack_from("<H", r, 6)[0], tone=(d18 >> 7) & 7, dreads=d18 & 1,
                        face=(d20 >> 17) & 7, weight=body[0] + 150, height=body[1], first=(struct.unpack_from("<I", r, 0x10)[0] - 0x2200000) // 64,
                        b09=r[0x09], b0d=r[0x0D], cap=bool(r[0x53] & rf.CAP_BIT), position=r[0x35], raw=r,
                        changed={k for k in range(0x54) if r[k] != blob[k]}, college=struct.unpack_from("<I", r, 0)[0],
                        esp=mu.reg_read(UC_X86_REG_ESP) - sp,
                        regs=tuple(struct.unpack_from("<IIII", bytes(mu.mem_read(sp, 16))))))
    return out


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover - unicorn ships with the Studio runtime
            raise unittest.SkipTest("unicorn is not installed")
        firsts, lasts = shipped_pool()
        cls.table = rf.tables(firsts, lasts, toy_bank())
        rng = random.Random(7)
        weights = dict(QB=3, HB=4, FB=1, WR=6, TE=3, T=4, G=4, C=2, DE=4, DT=4, OLB=4, ILB=3, CB=6, FS=2, SS=2, K=1, P=1)
        mean = dict(QB=220, HB=212, FB=240, WR=201, TE=250, T=315, G=316, C=305, DE=268, DT=308, OLB=242, ILB=239,
                    CB=192, FS=205, SS=205, K=195, P=213)
        cls.prospects = []
        for _ in range(380):
            pos = rng.choices(list(weights), weights=list(weights.values()))[0]
            cls.prospects.append((rng.randrange(485), rng.randrange(485), rf.POSITIONS.index(pos),
                                  max(160, min(400, int(rng.gauss(mean[pos], 12))))))
        cls.res = run_class(cls.table, cls.prospects)

    def test_code_fits(self):
        self.assertLessEqual(len(rf.CODE_A), rf.REGION_A_END - rf.REGION_A)
        self.assertLessEqual(len(rf.CODE_B), rf.REGION_B_END - rf.REGION_B)
        self.assertLessEqual(len(rf.CODE_D), rf.TABLE_END - rf.TABLE_VA - rf.TABLE_DATA)
        target = rf.REGION_A + 5 + struct.unpack("<i", rf.CODE_A[1:5])[0]
        self.assertEqual(rf.CODE_A[0], 0xE9)
        self.assertTrue(rf.BODY_TABLE_VA + 68 <= target < rf.REGION_A_END, "region A enters the body draw")
        self.assertEqual(len(rf.CODE_A), rf.REGION_A_END - rf.REGION_A)
        self.assertEqual(rf.CODE_A[-2:], b"\xeb\x00", "and leaves at the next retail instruction (0xE6923)")

    def test_frame_and_scope(self):
        for r in self.res:
            self.assertEqual(r["esp"], 0x20, "pops four registers, the 8-byte frame and ret 4")
            self.assertEqual(r["college"], 0xC0FFEE, "the college store the retail tail made")
            self.assertLessEqual(r["changed"], {0, 1, 2, 3, 6, 7, 0x10, 0x11, 0x12, 0x13, 0x18, 0x19, 0x20, 0x21, 0x22,
                                                0x2A, 0x2B})  # b779-rf3: region A draws weight and height

    def test_face_matches_bucket(self):
        taken = collections.defaultdict(set)
        for (fi, li, pos, wt), r in zip(self.prospects, self.res):
            build = 0 if wt <= rf.LEAN_MAX_LB else 1 if wt < rf.HEAVY_MIN_LB else 2
            if RARE_ROW <= li < RARE_ROW + 3:
                g = int(li - RARE_ROW == 2)
                rare_b, k = divmod(r["photo"] - 2920, 10)
                self.assertEqual(rare_b, 3 * g + build, "a rare surname takes his group's row for his build")
                self.assertEqual(r["tone"], rf.RARE_TONES[g])
                # b780: the rare first name follows the body region A rolled ((weight - 150) ^ height), not the college;
                # b780 GEN1: then the next of the four while that full name is taken (the fourth try stands)
                first = 473 + 4 * (li - RARE_ROW)
                k = ((wt - 150) ^ r["height"]) & 3
                tries = [first + (k + t) % 4 for t in range(4)]
                self.assertEqual(r["first"], next((f for f in tries[:3] if f not in taken[li]), tries[3]))
                taken[li].add(r["first"])
                self.assertEqual(r["dreads"], 0)
                continue
            b, k = divmod(r["photo"] - 2200, 40)
            self.assertTrue(0 <= b < 18)
            self.assertEqual(b // 3, r["tone"], "skin = the face's tone")
            self.assertEqual(b % 3, build, "the face's build follows his weight")
            self.assertEqual(r["dreads"], int(k < 5), "Dreads bit = the face's hanging hair")
            self.assertLessEqual(r["face"], 6, "a generic head exists for every face shape drawn")
            self.assertLessEqual(r["tone"], 5)

    def test_demographics(self):
        black = collections.Counter()
        total = collections.Counter()
        for (fi, li, pos, wt), r in zip(self.prospects, self.res):
            name = rf.POSITIONS[pos]
            total[name] += 1
            black[name] += r["tone"] >= 2
        self.assertGreater(black["CB"] / total["CB"], 0.75)
        self.assertLess(black["K"] + black["P"], 3)

    def test_variety(self):
        photos = [r["photo"] for r in self.res]
        self.assertGreater(len(set(photos)), 0.75 * len(photos))

    def test_avoids_roster_faces(self):
        used = [2200 + 40 * b + k for b in range(18) for k in range(0, 40, 4)]
        res = run_class(self.table, self.prospects[:60], roster_photos=used, seed=3)
        clash = sum(r["photo"] in set(used) for r in res)
        self.assertLessEqual(clash, 1)

    def test_nicknames_are_rare(self):
        drawn = sum(1 for fi, *_ in self.prospects if 445 <= fi < 473)
        kept = sum(1 for (fi, li, *_), r in zip(self.prospects, self.res) if 445 <= r["first"] < 473)
        self.assertGreater(drawn, 10)
        self.assertLess(kept, drawn / 3)
        for (fi, li, *_), r in zip(self.prospects, self.res):
            if RARE_ROW <= li < RARE_ROW + 3:
                continue
            if fi < 445:
                self.assertEqual(r["first"], fi, "an ordinary first name is never touched")
            if fi >= 473:
                self.assertLess(r["first"], 445, "a rare first name never comes from an ordinary draw")

    def test_old_pool_is_neutral(self):
        """A pool whose first name 0 starts with another letter (an older save) gets no first-name term."""
        t = bytearray(self.table)
        struct.pack_into("<H", t, rf.T_CANARY, ord("Z"))
        firsts, _ = shipped_pool()
        names = rf.load_names()
        black = [i for i, n in enumerate(firsts[:445]) if names["first"][n] > 40][:5]
        qb = rf.POSITIONS.index("QB")
        last = same_code_surnames(self.table)
        pros = [(black[i % len(black)], last[i % len(last)], qb, 220) for i in range(150)]
        on = sum(r["tone"] >= 2 for r in run_class(self.table, pros, seed=4))
        off = sum(r["tone"] >= 2 for r in run_class(bytes(t), pros, seed=4))
        self.assertGreater(on, 100)
        self.assertLess(off, 90)

    def test_name_moves_the_coin(self):
        firsts, lasts = shipped_pool()
        names = rf.load_names()
        white = [i for i, n in enumerate(firsts[:445]) if names["first"][n] < -40][:5]
        black = [i for i, n in enumerate(firsts[:445]) if names["first"][n] > 40][:5]
        qb = rf.POSITIONS.index("QB")
        last = same_code_surnames(self.table)
        pros = ([(white[i % len(white)], last[i % len(last)], qb, 220) for i in range(100)]
                + [(black[i % len(black)], last[i % len(last)], qb, 220) for i in range(100)])
        res = run_class(self.table, pros, seed=9)
        w = sum(r["tone"] >= 2 for r in res[:100])
        b = sum(r["tone"] >= 2 for r in res[100:])
        self.assertLess(w, 25)
        self.assertGreater(b, 60)


class NativeRh2(unittest.TestCase):
    """b778-rh2: 9-bit rows, the rare East / South Asian rows and their names, the older-pool and user-CSV switches."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        cls.firsts, cls.lasts = shipped_pool()

    def test_rows_above_255(self):
        # b81 rookie-faces: the rows must follow one another (a row's rare tail ends at the next row's first id); this
        # layout used to leave a gap before the rare rows
        bank = toy_bank(count=400, hanging=100, start=1000)
        table = rf.tables(self.firsts, self.lasts, bank)
        rng = random.Random(5)
        pros = [(rng.randrange(445), rng.choice([0, 1, 2, 5, 9]), rf.POSITIONS.index("CB"), 190) for _ in range(300)]
        res = run_class(table, pros, seed=11)
        idx = [r["photo"] - (1000 + 400 * (3 * r["tone"])) for r in res]
        self.assertTrue(all(0 <= k < 400 for k in idx), "lean rows: start + index")
        # b779-rf3: the row's last (5 * 400) >> 4 = 125 faces (275..399) are down-weighted, so ~16 % land past 255
        # (b81 rookie-faces: the toy rows have no rare tail, so all 400 are ordinary faces)
        self.assertGreater(sum(k >= 256 for k in idx), 30, "indices past 255 are drawn")
        for k, r in zip(idx, res):
            self.assertEqual(r["dreads"], int(k < 100), "hanging = the first 100 faces, also when the index is past 255")

    def test_rare_surnames(self):
        table = rf.tables(self.firsts, self.lasts, toy_bank())
        qb = rf.POSITIONS.index("QB")
        pros = [(rng_first, RARE_ROW + g, qb, wt) for g in range(3) for wt in (200, 250, 310) for rng_first in (3, 300, 450, 480)]
        res = run_class(table, pros, seed=2)
        for (fi, li, _pos, wt), r in zip(pros, res):
            g = li - RARE_ROW
            grp = int(g == 2)
            build = 0 if wt <= rf.LEAN_MAX_LB else 1 if wt < rf.HEAVY_MIN_LB else 2
            self.assertEqual(divmod(r["photo"] - 2920, 10)[0], 3 * grp + build)
            self.assertEqual(r["tone"], rf.RARE_TONES[grp])
            first = r["first"]
            self.assertTrue(473 + 4 * g <= first < 477 + 4 * g, "one of the surname's own four first names")
            self.assertEqual(self.firsts[first], rf.RARE_FIRSTS[first - 473])
            self.assertLessEqual(r["face"], 6)

    def test_rare_first_names_vary_within_a_surname(self):
        """b780 (a player: "Wei Chen" in almost every class): the college's low bits barely vary, so a rare surname
        kept one first name. With the body's bits every surname uses all four of its first names, close to evenly."""
        table = rf.tables(self.firsts, self.lasts, toy_bank())
        rng = random.Random(780)
        pros = [(rng.randrange(400), RARE_ROW + g, rng.randrange(17), rng.randint(185, 320))
                for g in range(3) for _ in range(160)]
        res = run_class(table, pros, seed=780, keep_body=True)
        for g in range(3):
            firsts = [r["first"] for (_fi, li, _pos, _wt), r in zip(pros, res) if li == RARE_ROW + g]
            counts = {f: firsts.count(f) for f in range(473 + 4 * g, 477 + 4 * g)}
            self.assertEqual(sum(counts.values()), 160, "only the surname's own four first names")
            self.assertTrue(all(20 <= c <= 70 for c in counts.values()), (rf.RARE_SURNAMES[g], counts))

    def test_a_rare_full_name_is_not_repeated_while_one_is_free(self):
        """b780 GEN1: two prospects with one rare surname drew the same first name one time in four (the RC's classes:
        "Raj Patel" twice in one class). A full name a player on the roster already carries is skipped while one of the
        four is free."""
        table = rf.tables(self.firsts, self.lasts, toy_bank())
        rng = random.Random(781)
        for g in range(3):
            li, names = RARE_ROW + g, list(range(473 + 4 * g, 477 + 4 * g))
            for trial in range(25):           # four prospects with one rare surname in a class: four different names
                pros = [(rng.randrange(400), li, rng.randrange(17), rng.randint(185, 320)) for _ in range(4)]
                res = run_class(table, pros, seed=7800 + trial, keep_body=True)
                self.assertEqual(sorted(r["first"] for r in res), names, (rf.RARE_SURNAMES[g], trial))
            for free in names:                # three of the four on the roster already: the next one gets the fourth
                pros = [(rng.randrange(400), li, rng.randrange(17), rng.randint(185, 320)) for _ in range(6)]
                res = run_class(table, pros, roster_names=[(f, li) for f in names if f != free], seed=free,
                                keep_body=True)
                self.assertEqual(res[0]["first"], free, (rf.RARE_SURNAMES[g], free))
                self.assertTrue(all(r["first"] in names for r in res))
        # the same first name with another surname is another full name: three players named Wei (pool surname row 0)
        # change nothing for the Chens
        chen, wei = RARE_ROW + 1, 477
        pros = [(rng.randrange(400), chen, 0, 220) for _ in range(40)]
        plain = run_class(table, pros, seed=99, keep_body=True)
        other = run_class(table, pros, roster_names=[(wei, 0)] * 3, seed=99, keep_body=True)
        self.assertEqual([r["first"] for r in plain], [r["first"] for r in other])

    def test_an_ordinary_full_name_is_not_repeated(self):
        """b780 GEN1 Q85: first and last names are independent draws, so a class repeated a full name about once in
        three classes (and could repeat any generated player's). namefix redraws the first name while another player
        on the roster has the same full name."""
        table = rf.tables(self.firsts, self.lasts, toy_bank())
        pros = [(5, 7, rf.POSITIONS.index("WR"), 200) for _ in range(60)]   # every prospect drew the same full name
        res = run_class(table, pros, seed=785)
        names = [(r["first"], 7) for r in res]
        self.assertEqual(res[0]["first"], 5, "the first one keeps his name")
        self.assertEqual(len(set(names)), len(names), "no full name twice")
        self.assertTrue(all(r["first"] < 445 for r in res), "redraws are ordinary first names")
        taken = run_class(table, pros[:10], roster_names=[(5, 7)], seed=786)
        self.assertNotIn(5, [r["first"] for r in taken], "nor a full name a roster player already carries")

    def test_the_helpers_are_where_the_hooks_go(self):
        code = dict(rf._spans(bytes(rf.TABLE_DATA)))
        hook = code[rf.JERSEY_HOOK_VA]
        self.assertEqual(rf.JERSEY_HOOK_VA + 5 + struct.unpack_from("<i", hook, 1)[0], rf.HELPER_VA["dlwrap"])
        region_c = code[rf.REGION_C]
        self.assertEqual(region_c[0], 0xE8)
        self.assertEqual(rf.REGION_C + 5 + struct.unpack_from("<i", region_c, 1)[0], rf.HELPER_VA["gearsetup"])
        for name, va in rf.HELPER_VA.items():
            self.assertTrue(rf.REGION_C <= va < rf.REGION_C_END or rf.COLLEGE_VA <= va < rf.COLLEGE_END, name)
            self.assertNotEqual(code[rf.COLLEGE_VA if va >= rf.COLLEGE_VA else rf.REGION_C]
                                [va - (rf.COLLEGE_VA if va >= rf.COLLEGE_VA else rf.REGION_C)], 0xCC, name)

    def test_the_face_mask_no_longer_tells_the_tier(self):
        """b780 GEN1 Q82: the gear coin took the face mask from the tier's own pair of templates, and the tiers wear
        different masks, so the mask gave the tier away. gearsetup draws it from any of the position's four templates
        and sets the helmet bit (+0x0C bit 6) from it as retail does (masks 15 and up)."""
        from unicorn.x86_const import UC_X86_REG_ESI, UC_X86_REG_ESP
        mu = _emulator(rf.tables(self.firsts, self.lasts, toy_bank()), 782)
        # b81 league-aging: gearsetup ends in qsetup, which now also draws the prospect's grade with the float rand
        mu.mem_write(0x48B90, NativeRf3Ratings.FRAND)
        mu.mem_write(0x4E419C, struct.pack("<f", 1.0))
        mu.mem_write(0x4E4184, struct.pack("<f", 0.5))
        templates, rec = 0x2580000, 0x2590000
        masks = (3, 9, 17, 22)
        pos = rf.POSITIONS.index("CB")
        for k in range(68):
            mu.mem_write(templates + 0x54 * k, bytes(0x54))
        for k, m in enumerate(masks):
            mu.mem_write(templates + 0x54 * (4 * pos + k) + 0x20, struct.pack("<I", m << 10))
        mu.mem_write(OBJ + 0x08, struct.pack("<II", 68, templates))
        mu.mem_write(rf.ROSTER_VA, struct.pack("<I", OBJ))
        seen = collections.Counter()
        for trial in range(4000):
            before = (0x5A5A5A5A & ~0x7C00) | ((trial % 32) << 10)
            mu.mem_write(rec, bytes(0x54))
            mu.mem_write(rec + 0x20, struct.pack("<I", before))
            mu.mem_write(rec + 0x0C, b"\xff")
            mu.mem_write(rec + 0x35, bytes((pos,)))
            mu.mem_write(STACK + 0x800, struct.pack("<I", SENT))
            mu.reg_write(UC_X86_REG_ESI, rec)
            mu.reg_write(UC_X86_REG_ESP, STACK + 0x800)
            mu.emu_start(rf.HELPER_VA["gearsetup"], SENT, count=10_000)
            after = struct.unpack("<I", bytes(mu.mem_read(rec + 0x20, 4)))[0]
            mask = (after >> 10) & 0x1F
            self.assertEqual(after & ~0x7C00, before & ~0x7C00, "only the mask bits change")
            self.assertEqual(mu.mem_read(rec + 0x0C, 1)[0], 0x3F | (0x40 if mask >= 15 else 0), "retail helmet bit")
            seen[mask] += 1
        self.assertEqual(set(seen), set(masks))
        self.assertTrue(all(800 <= n <= 1200 for n in seen.values()), seen)   # a quarter each, whatever came in

    def test_rare_rate_in_a_class(self):
        """Uniform surname draws: about 3 rare prospects in 485, two East to one South."""
        table = rf.tables(self.firsts, self.lasts, toy_bank())
        rng = random.Random(12)
        pros = [(rng.randrange(485), rng.randrange(485), rng.randrange(17), rng.randint(180, 330)) for _ in range(1500)]
        res = run_class(table, pros, seed=12)
        east = sum(1 for r in res if 2920 <= r["photo"] < 2950)
        south = sum(1 for r in res if 2950 <= r["photo"] < 2980)
        self.assertTrue(3 <= east <= 15 and 1 <= south <= 9, (east, south))
        self.assertEqual(east + south, sum(1 for p in pros if RARE_ROW <= p[1] < RARE_ROW + 3))

    def test_older_pool_and_user_csv_have_no_rare_rows(self):
        old = bytearray(rf.tables(self.firsts, self.lasts, toy_bank()))
        struct.pack_into("<H", old, rf.T_CANARY, ord("Z"))
        lasts = list(self.lasts)
        lasts[RARE_ROW:RARE_ROW + 3] = ["Smith", "Jones", "Brown"]
        user = rf.tables(self.firsts, lasts, toy_bank())
        self.assertEqual(struct.unpack_from("<H", user, rf.T_RS0)[0], rf.RS0_OFF)
        pros = [(5 + k, RARE_ROW + g, 0, 220) for k in range(10) for g in range(3)]   # every full name different
        for table in (bytes(old), user):
            for (fi, *_), r in zip(pros, run_class(table, pros, seed=4)):
                self.assertLess(r["photo"], 2920, "an ordinary row")
                self.assertEqual(r["first"], fi)


@unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class RetailXbe(unittest.TestCase):
    def test_apply_and_status(self):
        payload = Path(RETAIL_XBE).read_bytes()
        self.assertEqual(rf.xbe_status(payload), "retail")
        firsts, lasts = shipped_pool()
        table = rf.tables(firsts, lasts, toy_bank())
        out, receipt = rf.xbe_apply(payload, table)
        self.assertEqual(rf.xbe_status(out), "applied")
        self.assertEqual(rf.xbe_tables(out), table)
        self.assertEqual(rf.xbe_apply(out, table)[0], out)
        spans = [(rf._offset(payload, va, len(d)), len(d)) for va, d in rf._spans(table)]
        diff = [i for i in range(len(payload)) if payload[i] != out[i]]
        headers = [h + 36 for _va, _raw, _rs, h in rf._section_map(payload)]
        for i in diff:
            self.assertTrue(any(o <= i < o + n for o, n in spans) or any(h <= i < h + 20 for h in headers), hex(i))
        # b779-rf3: + the rating loop (region C); b780 GEN1: + the college pick and the draft number flag; b780 Q10:
        # + the Franchise Show's record name; Q83: + the jersey walk hook
        self.assertEqual(len(receipt["edits"]), 9)
        at = rf._offset(out, rf.WRAPUP_STRING_VA, len(rf.WRAPUP_PATCHED))
        self.assertEqual((payload[at:at + 24], out[at:at + 24]), (rf.WRAPUP_RETAIL, rf.WRAPUP_PATCHED))
        self.assertEqual(payload[at + 24:at + 26], b"\0\0", "the name stays terminated, same length")
        at = rf._offset(out, rf.COLLEGE_VA, len(rf.COLLEGE_RETAIL))
        self.assertEqual(payload[at:at + len(rf.COLLEGE_RETAIL)], rf.COLLEGE_RETAIL)
        self.assertEqual(out[at:at + len(rf.COLLEGE_RETAIL)], rf.COLLEGE_CODE)
        at = rf._offset(out, rf.NUMBER_VA, 2)
        self.assertEqual((payload[at:at + 2], out[at:at + 2]), (rf.NUMBER_RETAIL, rf.NUMBER_PATCHED))
        at = rf._offset(out, rf.JERSEY_HOOK_VA, 6)
        self.assertEqual((payload[at:at + 6], out[at:at + 6]), (rf.JERSEY_RETAIL, rf.JERSEY_PATCHED))

    def test_previous_states(self):
        """Beta-79 / v0.8 (the old region D) and the first v0.9 release candidate (its region C and D, retail college
        bands and draft numbers) read "previous"; a mix of old and new spans is foreign.  b81 rookie-faces: so does the
        b780 GEN1 revision (v0.9, the beta-81 candidates before this change), and xbe_apply upgrades each in place."""
        payload = Path(RETAIL_XBE).read_bytes()
        firsts, lasts = shipped_pool()
        table = rf.tables(firsts, lasts, toy_bank())
        out, _ = rf.xbe_apply(payload, table)

        def put(data, va, value):
            buf = bytearray(data)
            at = rf._offset(data, va, len(value))
            buf[at:at + len(value)] = value
            return bytes(buf)
        tail = rf.TABLE_END - rf.TABLE_VA - rf.TABLE_DATA
        pad = lambda code, size: code + b"\xcc" * (size - len(code))  # noqa: E731
        gen1 = put(put(out, rf.REGION_A, pad(rf.CODE_A_GEN1, rf.REGION_A_END - rf.REGION_A)),
                   rf.REGION_B, pad(rf.CODE_B_GEN1, rf.REGION_B_END - rf.REGION_B))
        gen1 = put(put(gen1, rf.REGION_C, pad(rf.CODE_C_GEN1, rf.REGION_C_END - rf.REGION_C)),
                   rf.TABLE_VA + rf.TABLE_DATA, pad(rf.CODE_D_GEN1, tail - 4))
        self.assertEqual(rf.xbe_status(gen1), "previous")
        self.assertEqual(rf.xbe_status(put(gen1, rf.REGION_A, pad(rf.CODE_A, rf.REGION_A_END - rf.REGION_A))), "foreign")
        self.assertEqual(rf.xbe_status(put(out, rf.TABLE_VA + rf.TABLE_DATA, pad(rf.CODE_D_GEN1, tail - 4))), "foreign")
        up, receipt = rf.xbe_apply(gen1, table)
        self.assertEqual((rf.xbe_status(up), receipt["from"], up), ("applied", "previous", out))
        old_c = rf.CODE_C_RF3 + b"\xcc" * (rf.REGION_C_END - rf.REGION_C - len(rf.CODE_C_RF3))
        rc = put(put(gen1, rf.COLLEGE_VA, rf.COLLEGE_RETAIL), rf.NUMBER_VA, rf.NUMBER_RETAIL)
        rc = put(put(rc, rf.WRAPUP_STRING_VA, rf.WRAPUP_RETAIL), rf.JERSEY_HOOK_VA, rf.JERSEY_RETAIL)
        rc = put(rc, rf.REGION_B, rf.CODE_B_RF3 + b"\xcc" * (rf.REGION_B_END - rf.REGION_B - len(rf.CODE_B_RF3)))
        rc = put(put(rc, rf.REGION_C, old_c), rf.TABLE_VA + rf.TABLE_DATA,
                 rf.CODE_D_B780RC + b"\xcc" * (tail - len(rf.CODE_D_B780RC)))
        self.assertEqual(rf.xbe_status(rc), "previous")
        b779 = put(rc, rf.TABLE_VA + rf.TABLE_DATA, rf.CODE_D_B779 + b"\xcc" * (tail - len(rf.CODE_D_B779)))
        self.assertEqual(rf.xbe_status(b779), "previous")
        self.assertEqual(rf.xbe_apply(b779, table)[0], out, "b81 rookie-faces: beta-79 is upgraded in place too")
        self.assertEqual((rf.xbe_revision(rc), rf.xbe_revision(b779), rf.xbe_revision(gen1)), ("b779", "b779", "gen1"))
        with self.assertRaises(rf.RookieFacesError):      # padding where HAIRPTR sits: no rookie hair helper there
            rf.apply_hair(b779)
        self.assertEqual(rf.upgrade_xbe(b779), (b779, None), "the in-place routes take only the v0.9 revision")
        self.assertEqual(rf.upgrade_xbe(out), (out, None))
        self.assertEqual(rf.xbe_status(put(rc, rf.NUMBER_VA, rf.NUMBER_PATCHED)), "foreign")    # one new span alone
        self.assertEqual(rf.xbe_status(put(out, rf.NUMBER_VA, rf.NUMBER_RETAIL)), "foreign")
        self.assertEqual(rf.xbe_status(put(out, rf.COLLEGE_VA, rf.COLLEGE_RETAIL)), "foreign")
        # the joke colleges' weights (released v0.9, beta-81 test discs) are read as ours and leave in place, three bytes
        jokes = put(out, rf.COLLEGE_VA, rf.COLLEGE_CODE_JOKES)
        self.assertEqual((rf.xbe_status(jokes), rf.xbe_revision(jokes)), ("applied", "applied"))
        up, receipt = rf.upgrade_xbe(jokes)
        self.assertEqual((up, receipt["colleges"]["changed_bytes"]), (out, 3))
        self.assertEqual(rf.upgrade_xbe(out), (out, None))
        self.assertEqual(rf.xbe_apply(jokes, table)[0], out)
        old = put(gen1, rf.COLLEGE_VA, rf.COLLEGE_CODE_JOKES)
        self.assertEqual((rf.xbe_status(old), rf.xbe_revision(old)), ("previous", "gen1"))
        self.assertEqual(rf.xbe_apply(old, table)[0], out)
        self.assertEqual(rf.xbe_status(put(out, rf.REGION_C, old_c)), "foreign")
        self.assertEqual(rf.xbe_status(put(out, rf.WRAPUP_STRING_VA, rf.WRAPUP_RETAIL)), "foreign")
        self.assertEqual(rf.xbe_status(put(out, rf.JERSEY_HOOK_VA, rf.JERSEY_RETAIL)), "foreign")

    def test_the_franchise_show_reads_the_new_portrait_record(self):
        """b780 Q10 (HUNT3): the show's WRAPUP_PORTRAIT context (registered at 0x28FBFB, edx = the record name) read
        the retail record, so bank faces and created real players were "nophoto" on its boards."""
        payload = Path(RETAIL_XBE).read_bytes()
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(payload)
        self.assertEqual(image.read(0x28FC0A, 5), b"\xba" + struct.pack("<I", rf.WRAPUP_STRING_VA))   # mov edx, name
        self.assertEqual(image.read(0xE714E, 5), b"\xba" + struct.pack("<I", rf.STRING_VA))          # PORTRAIT's
        firsts, lasts = shipped_pool()
        out = XbeImage(rf.xbe_apply(payload, rf.tables(firsts, lasts, toy_bank()))[0])
        show, card = (out.read(va, 24).decode("utf-16-le") for va in (rf.WRAPUP_STRING_VA, rf.STRING_VA))
        self.assertEqual((show, card), ("portrai2.iff", rf.RECORD_NAME))
        self.assertEqual(rf.name_id(show), rf.name_id(rf.RECORD_NAME), "names are looked up upper case")
        self.assertNotEqual(rf.name_id(show), rf.name_id(rf.RETAIL_RECORD_NAME))


# ------------------------------------------------------------------------------------------- b780 GEN1
# The retail college pick (0xE6F56..0xE7019, FUN_000E6780's own bytes = rf.COLLEGE_RETAIL) reads the retail float rand
# 0x48B90 and five .rdata floats; the rand below it is the xorshift stand-in. Q84's block (rf.COLLEGE_CODE) is entered
# after its table, from region C's tail, and needs only region A's rnd.
FRAND_RETAIL = bytes.fromhex("51c74424000000803fe8b2ffffff8b4c240025ffff7f000bc8894c2400d9442400d8259c414e0059c3")
COLLEGE_FLOATS = {0x4E419C: 1.0, 0x4E5CAC: 100.0, 0x4E6C4C: 35.0, 0x4F0F1C: 65.0, 0x4F5928: 86.0, 0x4E6958: 96.0}
ACC_2004 = range(0, 9)          # Clemson .. Wake Forest: the first rows of the 2004 table
SEC = list(range(86, 93)) + list(range(94, 98)) + [rf.MISSISSIPPI]   # Alabama .. Vanderbilt, Ole Miss as row 176
ALABAMA, GEORGIA = 86, 90


def run_college_pick(block, entry, draws=20000, seed=780):
    """The class generator's college pick (this block at 0xE6F56, entered at `entry`) `draws` times: the rows drawn."""
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESI, UC_X86_REG_ESP
    mu = _emulator(bytes(rf.TABLE_DATA), seed)
    assert len(block) == rf.COLLEGE_END - rf.COLLEGE_VA
    mu.mem_write(rf.COLLEGE_VA, block)
    mu.mem_write(0x48B90, FRAND_RETAIL)
    for va, value in COLLEGE_FLOATS.items():
        mu.mem_write(va, struct.pack("<f", value))
    mu.mem_write(OBJ + 0x20, struct.pack("<II", rf.COLLEGE_ROWS, TABLE))
    mu.mem_write(rf.ROSTER_VA, struct.pack("<I", OBJ))
    rows = []
    for _ in range(draws):
        mu.reg_write(UC_X86_REG_ESI, SENT + 0x100)
        mu.reg_write(UC_X86_REG_ECX, 0xE5FCA0)          # region C leaves the generator in ecx (the retail pick uses it)
        mu.reg_write(UC_X86_REG_ESP, STACK + 0x800)
        mu.emu_start(entry, rf.COLLEGE_END, count=20_000)
        pointer = mu.reg_read(UC_X86_REG_EAX)
        rows.append((pointer - TABLE) // 8 if pointer else None)
    return rows


class NativeCollegePick(unittest.TestCase):
    """b780 GEN1: the five college bands followed the college table's 2004 conference order (the first 13 rows took
    35 % of all prospects, the SEC 2.4 %); Q84 draws each college by its own weight, fitted to the 2026 roster's
    colleges. Measured with the game's own pick and the new block, 20,000 draws each."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        cls.retail = run_college_pick(rf.COLLEGE_RETAIL, rf.COLLEGE_VA)
        cls.fixed = run_college_pick(rf.COLLEGE_CODE, rf.COLLEGE_VA + rf.COLLEGE_TABLE_BYTES)

    @staticmethod
    def share(rows, which):
        return sum(1 for r in rows if r in which) / len(rows)

    def test_the_block_layout(self):
        self.assertEqual(len(rf.COLLEGE_CODE), 195)
        self.assertEqual(sum(rf.college_weights()), rf.COLLEGE_TOTAL)
        self.assertEqual(struct.unpack_from("<I", rf.COLLEGE_CODE, rf.COLLEGE_TABLE_BYTES + 6)[0], rf.COLLEGE_TOTAL)
        self.assertEqual([i for i, w in enumerate(rf.college_weights()) if not w], [rf.OLE_MISS, rf.NO_COLLEGE, *rf.JOKE_COLLEGES])
        self.assertAlmostEqual(sum(rf.retail_college_odds()), 1.0)

    def test_every_draw_is_a_college_row(self):
        for rows in (self.retail, self.fixed):
            self.assertTrue(all(r is not None and 0 <= r < rf.COLLEGE_ROWS for r in rows))
        self.assertFalse({rf.OLE_MISS, rf.NO_COLLEGE} & set(self.fixed), "one name for Ole Miss; never None")

    def test_no_prospect_comes_from_a_joke_college(self):
        """The last four rows are the schools of the original's celebrity players ("Barnum & Bailey" and three more): the
        original and the block before this one could give them to a prospect, this one never does, and its last draw is
        the last real school (row 261) without a step past the table."""
        jokes = set(rf.JOKE_COLLEGES)
        before = run_college_pick(rf.COLLEGE_CODE_JOKES, rf.COLLEGE_VA + rf.COLLEGE_TABLE_BYTES)
        self.assertTrue(jokes & set(self.retail))
        self.assertTrue(jokes & set(before))
        self.assertFalse(jokes & set(self.fixed))
        self.assertEqual(len(before), len(self.fixed))
        differ = [i for i, (a, b) in enumerate(zip(rf.COLLEGE_CODE_JOKES, rf.COLLEGE_CODE)) if a != b]
        self.assertEqual(differ, [131, 132, rf.COLLEGE_TABLE_BYTES + 6], "two table bytes and the total; every other weight stays")
        # the two ends of the draw itself: the stand-in's rand answers 0 and 0xFFFFFFFF
        from unittest import mock
        for answer, row in ((0, 0), (0xFFFFFFFF, 261)):
            real = _emulator

            def fixed_rand(*args, **kwargs):
                mu = real(*args, **kwargs)
                mu.mem_write(0x48B50, b"\xb8" + struct.pack("<I", answer) + b"\xc3")
                return mu
            with mock.patch(f"{__name__}._emulator", fixed_rand):
                self.assertEqual(run_college_pick(rf.COLLEGE_CODE, rf.COLLEGE_VA + rf.COLLEGE_TABLE_BYTES, draws=1), [row])

    def test_negative_control_the_retail_bands_favour_the_first_rows(self):
        top = max(collections.Counter(self.retail).values()) / len(self.retail)
        self.assertGreater(self.share(self.retail, ACC_2004), 0.20)          # exact 24.2 %
        self.assertLess(self.share(self.retail, SEC), 0.04)                  # exact 2.4 %
        self.assertLess(self.share(self.retail, (ALABAMA,)), 0.004)          # exact 0.20 %
        self.assertGreater(top, 0.023)                                       # exact 2.69 % (each of rows 0..12)

    def test_colleges_vary_like_the_roster(self):
        self.assertLess(self.share(self.fixed, ACC_2004), 0.11)              # exact 8.3 % (2026 roster 8.3 %)
        self.assertGreater(self.share(self.fixed, SEC), 0.14)                # exact 17.1 % (2026 roster 16.7 %)
        for row in (ALABAMA, GEORGIA):
            self.assertGreater(self.share(self.fixed, (row,)), 0.02)         # exact 2.83 %
        counts = collections.Counter(self.fixed)
        odds = rf.college_odds()
        tv = 0.5 * sum(abs(counts[i] / len(self.fixed) - odds[i]) for i in range(rf.COLLEGE_ROWS))
        self.assertLess(tv, 0.07, "the native draws follow the table's exact odds")

    @unittest.skipUnless(os.environ.get("NFL2K5_B780_RC_ROST") and Path(os.environ["NFL2K5_B780_RC_ROST"]).is_file(),
                         "the v0.9 RC roster (NFL2K5_B780_RC_ROST) gives the target colleges")
    def test_the_weights_fit_the_roster_colleges(self):
        from mod_editor.core import nfl2k5_roster_records as rr
        raw = Path(os.environ["NFL2K5_B780_RC_ROST"]).read_bytes()
        doc = rr.RosterDocument(raw[0x20:0x20 + struct.unpack_from("<I", raw, 4)[0]])
        self.assertEqual(len(doc.colleges), rf.COLLEGE_ROWS)
        self.assertEqual((doc.colleges[rf.OLE_MISS], doc.colleges[rf.MISSISSIPPI], doc.colleges[rf.NO_COLLEGE]),
                         ("Ole Miss", "Mississippi", "None"))
        rows = collections.Counter(rf.MISSISSIPPI if p.college_index == rf.OLE_MISS else p.college_index
                                   for p in doc.players if p.group in ("team", "free_agent", "reserve")
                                   and p.college_index not in (None, rf.NO_COLLEGE))
        total = sum(rows.values())

        def kl(odds):
            return sum(c / total * math.log(c / total / odds[i]) for i, c in rows.items())
        self.assertGreater(kl(rf.retail_college_odds()), 0.6)                # 0.64 nats
        self.assertLess(kl(rf.college_odds()), 0.05)                          # 0.011 nats


@unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class NativeDraftNumbers(unittest.TestCase):
    """b780 GEN1: the draft (FUN_00325B50) calls the jersey routine 0x2BD260 with keep = 0, so every drafted rookie
    took the lowest free number of his position's range (a measured v0.9 RC draft: 27 of 32 rookie WRs wore 80 or 81,
    every DT and DE a number in the 60s). With keep = 1 (rf.NUMBER_PATCHED) he keeps his own number when his club has
    it free. The game's own routine on synthetic clubs."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        from tests.nfl2k5_supersim_draft_fixture import Machine
        cls.m = Machine(Path(RETAIL_XBE).read_bytes(), trace_writes=False)
        cls.m.seed(780)

    def assign(self, position, rolled, taken, keep):
        m = self.m
        team, rookie, mates = m.ARENA + 0x1000, m.ARENA + 0x2000, m.ARENA + 0x3000
        m.uc.mem_write(team, bytes(500))
        for k, number in enumerate(taken):
            mate = mates + 0x54 * k
            m.uc.mem_write(mate, bytes(0x54))
            m.put(mate + 0x20, number << 3)
            m.uc.mem_write(mate + 0x35, bytes((position,)))
            m.put(team + 4 * k, mate)
        m.uc.mem_write(team + 0x11C, bytes((len(taken),)))
        m.uc.mem_write(rookie, bytes(0x54))
        m.put(rookie + 0x20, rolled << 3)
        m.uc.mem_write(rookie + 0x35, bytes((position,)))
        m.call(0x2BD260, ecx=rookie, edx=team, args=(keep,))
        return (m.get(rookie + 0x20) >> 3) & 0x7F

    def test_the_draft_flag(self):
        self.assertEqual((rf.NUMBER_RETAIL, rf.NUMBER_PATCHED), (b"\x6a\x00", b"\x6a\x01"))   # push 0 -> push 1
        self.assertEqual(rf.RETAIL_SPAN_SHA256[rf.NUMBER_VA], rf.sha(rf.NUMBER_RETAIL))

    def test_dt_and_de_keep_to_the_90s(self):
        """b780 GEN1 Q83: a DT or DE whose own 90s number his club already wears walked past 79 and wrapped to the
        lowest free 60s number; dlwrap (from the walk's wrap at 0x2BD2F7) lets him walk up to 99 first."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        firsts, lasts = shipped_pool()
        patched = rf.xbe_apply(Path(RETAIL_XBE).read_bytes(), rf.tables(firsts, lasts, toy_bank()))[0]
        retail_m, self.m = self.m, Machine(patched, trace_writes=False)
        try:
            self.m.seed(780)
            taken = (90, 91, 95, 60, 61, 62)
            for position in ("DT", "DE"):
                pos = rf.POSITIONS.index(position)
                rolled = list(range(90, 100))
                after = [self.assign(pos, r, taken, 1) for r in rolled]
                self.assertTrue(all(92 <= a <= 99 and a not in taken for a in after), (position, after))
                self.assertEqual(after, [92, 92, 92, 93, 94, 96, 96, 97, 98, 99], position)
            wr = rf.POSITIONS.index("WR")                # other positions keep the retail walk
            self.assertEqual(self.assign(wr, 89, (89,), 1), 80)
        finally:
            self.m = retail_m
        pos = rf.POSITIONS.index("DE")                   # negative control, the retail walk: straight to the 60s
        self.assertEqual(self.assign(pos, 95, (90, 91, 95, 60, 61, 62), 1), 63)

    def test_drafted_rookies_keep_their_own_numbers(self):
        rng = random.Random(780)
        for position, low, high, taken, lowest in (("WR", 80, 89, (80, 81, 84, 88), 82),
                                                   ("DE", 90, 99, (90, 91, 95, 60, 61, 62), 63)):
            pos = rf.POSITIONS.index(position)
            rolled = [rng.randint(low, high) for _ in range(200)]
            before = [self.assign(pos, r, taken, 0) for r in rolled]
            after = [self.assign(pos, r, taken, 1) for r in rolled]
            self.assertEqual(set(before), {lowest}, position)                 # retail: one number for every rookie
            self.assertGreaterEqual(len(set(after)), 6, position)
            self.assertFalse(set(after) & set(taken), position)              # never a number his club wears
            for r, a in zip(rolled, after):
                if r not in taken:
                    self.assertEqual(a, r, (position, r))                    # his own number when it is free
            self.assertLessEqual(max(collections.Counter(after).values()) / len(after), 0.35, position)



@unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class MyCareerContext(unittest.TestCase):
    """b780 (REV1): the draft number flag at 0x325B61 sits inside MyCareer's native draft-signing context pin
    (0x325B50, 0x1AE). With Rookie faces and MyCareer both installed, MyCareer must still read applied; the flag
    without a complete Rookie faces install, or any other byte there, is foreign."""

    @staticmethod
    def write(payload, writes):
        import hashlib
        buf = bytearray(payload)
        for va, data in writes:
            at = rf._offset(payload, va, len(data))
            buf[at:at + len(data)] = data
        for _va, raw, rsize, header in rf._section_map(payload):
            buf[header + 36:header + 56] = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
        return bytes(buf)

    def test_mycareer_accepts_the_rookie_faces_draft_number(self):
        from mod_editor.core import nfl2k5_my_career_mode as mcm
        from mod_editor.core import nfl2k5_throw_tuning as tt
        career, _ = tt._apply_all(Path(RETAIL_XBE).read_bytes(), None, catch_slider=False, xbe_space=True,
                                  my_career=True)
        self.assertEqual(mcm.status(career), "applied")
        firsts, lasts = shipped_pool()
        both, _ = rf.xbe_apply(career, rf.tables(firsts, lasts, toy_bank()))
        self.assertEqual(rf.xbe_status(both), "applied")
        self.assertEqual(mcm.status(both), "applied")
        self.assertEqual(mcm.status(self.write(career, [(rf.NUMBER_VA, rf.NUMBER_PATCHED)])), "foreign")  # flag alone
        self.assertEqual(mcm.status(self.write(both, [(rf.NUMBER_VA, b"\x6a\x02")])), "foreign")       # another byte
        # b81 rookie-faces: the GEN1 revision (released v0.9, beta-81 candidates) reads "previous" now and writes the same
        # draft-number byte; MyCareer must still read applied with it (the review's M1: it read foreign)
        pad = lambda code, size: code + b"\xcc" * (size - len(code))  # noqa: E731
        gen1 = self.write(both, [(rf.REGION_A, pad(rf.CODE_A_GEN1, rf.REGION_A_END - rf.REGION_A)),
                                 (rf.REGION_B, pad(rf.CODE_B_GEN1, rf.REGION_B_END - rf.REGION_B)),
                                 (rf.REGION_C, pad(rf.CODE_C_GEN1, rf.REGION_C_END - rf.REGION_C)),
                                 (rf.TABLE_VA + rf.TABLE_DATA,
                                  pad(rf.CODE_D_GEN1, rf.TABLE_END - rf.TABLE_VA - rf.TABLE_DATA - 4))])
        self.assertEqual((rf.xbe_status(gen1), rf.xbe_revision(gen1)), ("previous", "gen1"))
        self.assertEqual(mcm.status(gen1), "applied")

class RookieHair(unittest.TestCase):
    """b780 GEN1 Q81: every generated rookie had hair style 0 (the template's), so a face with braids, a bun, a mullet,
    an afro or blond locs showed the retail dreads or no hair under the helmet. The bank faces carry a hair style
    (data/nfl2k5_rookie_faces/hair.json); region D gives the drawn face's style to +0x0D through the rookie hair
    helper, a late allocator owner installed only when Hair styles is on."""

    def test_numbers_need_the_heads_and_the_models(self):
        more = rf.load_hair_numbers()
        self.assertEqual((len(more), set(more.values()), len(rf.load_hair(numbers=True))), (465, {1, 2, 3}, 1340))
        for numbers in (False, True):       # the released slot is full: a man far behind in the bank's order would not fit
            self.assertEqual(len(rf.hair_code(0x151EB00, hair=rf.load_hair(numbers=numbers))), rf.HAIR_SIZE)
        self.assertTrue(rf.hair_numbers_wanted(more, {1, 2, 3, 4}))
        self.assertFalse(rf.hair_numbers_wanted(list(more)[1:], {1, 2, 3}), "one head is missing")
        self.assertFalse(rf.hair_numbers_wanted(more, {1, 2}), "one model is missing")
        self.assertFalse(rf.hair_numbers_wanted((), ()))

    def test_the_labels(self):
        hair = rf.load_hair()
        bank = rf.load_bank()
        base, count = rf.hair_span(bank)
        self.assertEqual(len(hair), 1098)
        self.assertTrue(all(base <= pid < base + count for pid in hair))
        self.assertEqual(set(hair.values()), {2, 3, 4, 5, 6, 8, 9, 10, 11, 12})
        hanging = {row["start"] + k for row in bank["buckets"] for k in range(row["hanging"])}
        self.assertTrue(all(hair.get(pid) in (2, 4, 11) for pid in hanging), "every hanging face has locs, blond hair or braids")
        table = rf.hair_table(bank, hair)
        for k in range(count):
            self.assertEqual((table[k >> 1] >> (4 * (k & 1))) & 15, hair.get(base + k, 0))
        code = rf.hair_code(0x1520000, bank, hair)
        self.assertEqual(len(code), rf.HAIR_SIZE)
        stored = table.rstrip(b"\0")
        self.assertEqual(code[rf.CAP_TABLE_AT:rf.CAP_TABLE_AT + len(stored)], stored)
        self.assertEqual(set(code[rf.CAP_TABLE_AT + len(stored):]), {0xCC}, "the end of the table holds no style")
        self.assertEqual(rf.HAIRPTR_VA, rf.TABLE_END - 4)
        self.assertEqual(dict(rf._spans(bytes(rf.TABLE_DATA)))[rf.TABLE_VA][-4:], bytes(4), "off by default")

    def test_region_d_gives_each_face_its_hair(self):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        firsts, lasts = shipped_pool()
        bank = toy_bank()
        ids = rf.bank_ids(bank)
        toy_hair = {pid: 1 + (pid % 15) for pid in ids if pid % 3}       # a style or a number for two faces in three
        table = rf.tables(firsts, lasts, bank)
        va = 0x700000
        rng = random.Random(81)
        pros = [(rng.randrange(445), rng.randrange(445), rng.randrange(17), rng.randint(185, 320)) for _ in range(200)]
        on = run_class(table, pros, seed=81, hair=(va, rf.hair_code(va, bank, toy_hair)), keep_body=True)
        off = run_class(table, pros, seed=81, keep_body=True)
        self.assertEqual([r["photo"] for r in on], [r["photo"] for r in off], "the helper draws nothing")
        styled = numbered = 0
        for r_on, r_off in zip(on, off):
            code = toy_hair.get(r_on["photo"], 0)
            self.assertEqual(r_on["changed"] - {0x09, 0x0D, 0x53}, r_off["changed"] - {0x09, 0x0D})
            self.assertEqual(r_on["raw"][0x53], (r_off["raw"][0x53] & ~rf.CAP_BIT) | rf.CAP_BIT * rf.wears_cap(r_on["photo"], r_on["position"]))
            self.assertEqual(r_on["b0d"] & 15, code if code <= rf.HAIR_STYLE_MAX else rf.HAIR_NEAR[code - rf.HAIR_STYLE_MAX],
                             "his face's style, or the older style near his number")
            self.assertEqual(r_on["b09"], code - rf.HAIR_STYLE_MAX if code > rf.HAIR_STYLE_MAX else r_off["b09"],
                             "his face's hair number; untouched without one")
            numbered += code > rf.HAIR_STYLE_MAX
            self.assertEqual(r_on["b0d"] & 0xF0, r_off["b0d"] & 0xF0, "the high nibble is kept")
            styled += bool(toy_hair.get(r_on["photo"]))
        self.assertGreater(styled, 100)
        self.assertGreater(numbered, 15)

    @unittest.skipUnless(os.environ.get("NFL2K5_B780_RC_XBE") and Path(os.environ["NFL2K5_B780_RC_XBE"]).is_file(),
                         "the v0.9 RC executable (NFL2K5_B780_RC_XBE) carries Hair styles in the scale-out")
    def test_install_on_an_executable_with_hair_styles(self):
        import hashlib
        from mod_editor.core import nfl2k5_xbe_space as space
        rc = Path(os.environ["NFL2K5_B780_RC_XBE"]).read_bytes()
        full = MyCareerContext.write(rc, rf._spans(rf.xbe_tables(rc)))
        self.assertEqual((rf.xbe_status(full), rf.hair_status(full)), ("applied", "off"))
        out, receipt = rf.apply_hair(full)
        self.assertEqual((rf.xbe_status(out), rf.hair_status(out), space.status(out)), ("applied", "applied", "applied"))
        self.assertEqual(rf.apply_hair(out)[0], out, "idempotent")
        va = int(receipt["va"], 16)
        self.assertEqual(struct.unpack("<I", out[rf._offset(out, rf.HAIRPTR_VA, 4):][:4])[0], va)
        rows = [a for a in space.layout(out)["allocations"] if a["owner"] == rf.HAIR_OWNER]
        self.assertEqual([(a["kind"], a["size"]) for a in rows], [("code", rf.HAIR_SIZE)])
        before = [a for a in space.layout(full)["allocations"]]
        after = [a for a in space.layout(out)["allocations"] if a["owner"] != rf.HAIR_OWNER]
        self.assertEqual(sorted((a["owner"], a["kind"], a["va"]) for a in before),
                         sorted((a["owner"], a["kind"], a["va"]) for a in after), "no other owner moves")
        broken = bytearray(out)
        broken[rf._offset(out, va + rf.CAP_TABLE_AT, 1)] ^= 0x11
        self.assertEqual(rf.xbe_status(bytes(broken)), "foreign")
        stray = MyCareerContext.write(full, [(rf.HAIRPTR_VA, struct.pack("<I", 0x1520000))])
        self.assertEqual(rf.xbe_status(stray), "foreign", "HAIRPTR without the installed helper")

    @unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
    def test_no_hair_without_the_scale_out(self):
        firsts, lasts = shipped_pool()
        out, _ = rf.xbe_apply(Path(RETAIL_XBE).read_bytes(), rf.tables(firsts, lasts, toy_bank()))
        self.assertEqual(rf.hair_status(out), "off")
        with self.assertRaises(rf.RookieFacesError):
            rf.apply_hair(out)

class Portraits(unittest.TestCase):
    def test_face_pixels_roundtrip(self):
        rng = random.Random(1)
        colours = [bytes(rng.getrandbits(8) for _ in range(3)) for _ in range(200)]
        rgb = b"".join(rng.choice(colours) for _ in range(128 * 128))
        idx, pal = rf.face_pixels(rgb)
        self.assertEqual(len(idx), 16384)
        back = b"".join(pal[4 * i:4 * i + 3] for i in idx)
        self.assertEqual(back, rgb)

    def test_record_growth(self):
        """A synthetic record + aggregate grows by hash-sorted insertion and keeps every old slot byte for byte."""
        from tools import nfl_txtr as tx
        names = ["0001", "0102", "8000"]
        template = self._slot("8000", tx)
        record = bytearray(b"CACR" + bytes(0x1C) + "portrait.cdf".encode("utf-16-le").ljust(0x40, b"\0"))
        hashes = sorted(rf.member_hash(n) for n in names)
        record += struct.pack("<II", 3, rf.SLOT) + struct.pack("<3I", *hashes) + bytes(20)
        struct.pack_into("<I", record, 4, len(record) - 32)
        by_hash = {rf.member_hash(n): self._slot(n, tx) for n in names}
        cdf = b"".join(by_hash[h] for h in hashes)
        rgb = bytes(range(128)) * 3 * 128
        new_record, new_cdf, added = rf.build_portraits(bytes(record), cdf, [(2201, rgb), (6718, rgb), (10123, rgb)])
        self.assertEqual(added, 3)
        count, slot, new_hashes = rf.parse_record(new_record)
        self.assertEqual((count, slot), (6, rf.SLOT))
        self.assertEqual(len(new_cdf), 6 * rf.SLOT)
        self.assertIn(rf.member_hash("10123"), new_hashes, "five-digit ids are named like the game's %04d prints them")
        self.assertEqual(new_record[0x20:0x20 + 24], rf.CDF_NAME.encode("utf-16-le"))
        for i, h in enumerate(new_hashes):
            s = new_cdf[i * rf.SLOT:(i + 1) * rf.SLOT]
            self.assertEqual(rf.member_hash(rf.slot_name(s)), h)
            if h in by_hash:
                self.assertEqual(s, by_hash[h])
        self.assertEqual(template[:4], b"TXTR")

    @staticmethod
    def _slot(name, tx):
        """A synthetic 128x128 P8 portrait slot in the game's TXTR wrapper layout (no retail bytes)."""
        system = bytearray(128)
        system[0x0C:0x10] = b"TXTR"
        struct.pack_into("<II", system, 0x10, 0x20 - 0x0F, 44 - 0x13)
        system[0x20:0x20 + 12] = name.encode("utf-16-le").ljust(12, b"\0")
        struct.pack_into("<5I", system, 44 + 4, 0, 16384, 0x07710B29, 0, 0x80000000)
        body = bytes(system) + bytes(16384 + 1024)
        head = tx.HEADER.pack(b"TXTR", len(body), 128, 16384 + 1024, 0, 0, 0, 0)
        return (head + body).ljust(rf.SLOT, b"\0")


class Bank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not rf.BANK_JSON.is_file():
            raise unittest.SkipTest("no bank")
        cls.bank = rf.load_bank()

    def test_ids_and_buckets(self):
        ids = rf.bank_ids(self.bank)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), sorted(f["id"] for f in self.bank["faces"] if f["id"] is not None))
        for f in self.bank["faces"]:
            if f["id"] is None:
                continue
            b = (rf.BUCKETS + 3 * rf.RARE_GROUPS.index(f["rare"]) + f["build"]) if f.get("rare") else f["tone"] * 3 + f["build"]
            row = self.bank["buckets"][b]
            self.assertTrue(row["start"] <= f["id"] < row["start"] + row["count"])
            self.assertEqual(f["hanging"], f["id"] - row["start"] < row["hanging"])
        self.assertTrue(all(rf.ID_MIN <= i < rf.ID_END for i in rf.portrait_ids(self.bank)))

    def test_rare_rows_and_tags(self):
        rows = self.bank["buckets"]
        for g, group in enumerate(rf.RARE_GROUPS):
            for build in range(3):
                row = rows[rf.BUCKETS + 3 * g + build]
                self.assertEqual((row["group"], row["tone"], row["build"], row["hanging"]), (group, rf.RARE_TONES[g], build, 0))
        for f in self.bank["faces"]:
            self.assertIn(f.get("look"), ("striking", "good", "ordinary", "plain", "homely", "ugly", "extreme", "novelty"))

    def test_atlases(self):
        faces = dict(rf.bank_faces(self.bank))
        self.assertEqual(len(faces), len(rf.portrait_ids(self.bank)))
        for rgb in list(faces.values())[:40] + list(faces.values())[-40:]:
            self.assertLessEqual(len(set(rgb[i:i + 3] for i in range(0, len(rgb), 3))), 256)

    def test_beta78_ids_keep_their_face(self):
        """b779-rf3: a prospect drafted on beta-78 keeps his portrait id in the save; that id still shows a face of
        the same tone, build and hair class (the beta-78 row layout below), so his skin and Dreads bits still match."""
        legacy = {f["legacy_id"]: f for f in self.bank["faces"] if f.get("legacy_id") is not None}
        self.assertEqual(sorted(legacy), list(range(10000, 10000 + sum(r[2] for r in BETA78_ROWS))))
        for b, (start, _unused, count, hanging, tone) in enumerate(BETA78_ROWS):
            build = b % 3
            for k in range(count):
                f = legacy[start + k]
                self.assertEqual((f["tone"], f["build"], f["hanging"]), (tone, build, k < hanging), start + k)

    def test_zone_holds_the_plainest(self):
        """b779-rf3: inside each row the faces the review rated plainest sit in the down-weighted zone."""
        sev = {"striking": 0, "good": 1, "ordinary": 2, "plain": 3, "novelty": 4, "homely": 5, "ugly": 6, "extreme": 7}
        by_id = {f["id"]: f for f in self.bank["faces"] if f["id"] is not None}
        for row in self.bank["buckets"]:
            z = row["start"] + rf.zone_start(row["count"])
            inside = [sev[by_id[i]["look"]] for i in range(z, row["start"] + row["count"])]
            outside = [sev[by_id[i]["look"]] for i in range(row["start"] + row["hanging"], z)]
            self.assertLessEqual(row["hanging"], rf.zone_start(row["count"]))
            if inside and outside:
                self.assertGreaterEqual(min(inside), max(outside), row)


# The beta-78 / SOFTDRINK v0.7 bank rows: (start, unused, count, hanging, tone) in row order.
BETA78_ROWS = ((11806, 0, 239, 0, 0), (11291, 0, 268, 0, 0), (10719, 0, 299, 0, 0), (13248, 0, 80, 0, 1),
               (13403, 0, 70, 0, 1), (13328, 0, 75, 0, 1), (10000, 0, 380, 61, 2), (11559, 0, 247, 50, 2),
               (12263, 0, 200, 27, 2), (10380, 0, 339, 76, 3), (12463, 0, 167, 31, 3), (12630, 0, 160, 42, 3),
               (12045, 0, 218, 47, 4), (12790, 0, 129, 21, 4), (12919, 0, 114, 25, 4), (11018, 0, 273, 53, 5),
               (13033, 0, 111, 24, 5), (13144, 0, 104, 26, 5), (13493, 0, 19, 0, 1), (13512, 0, 19, 0, 1),
               (13473, 0, 20, 0, 1), (13559, 0, 10, 0, 2), (13531, 0, 14, 0, 2), (13545, 0, 14, 0, 2))


class NativeRf3(unittest.TestCase):
    """b779-rf3: prospect height / weight by position (region A) and the down-weighted zone (region D)."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        cls.firsts, cls.lasts = shipped_pool()
        cls.table = rf.tables(cls.firsts, cls.lasts, toy_bank())

    @staticmethod
    def exact(lo, c, outlier):
        """The exact distribution of value = lo + (c * S') >> 10 (three uniform bytes, the 1-in-64 outlier)."""
        two = [0] * 511
        for i in range(256):
            for j in range(256):
                two[i + j] += 1
        dist = collections.Counter()
        for i, a in enumerate(two):
            for j in range(256):
                p = a / 256 ** 3
                if outlier:
                    dist[lo + ((c * (i + j)) >> 10)] += p * (1 - rf.OUTLIER_K / 256)
                    dist[lo + ((c * (i + j + rf.OUTLIER_ADD)) >> 10)] += p * rf.OUTLIER_K / 256
                else:
                    dist[lo + ((c * (i + j)) >> 10)] += p
        mean = sum(v * p for v, p in dist.items())
        return dist, mean, math.sqrt(sum((v - mean) ** 2 * p for v, p in dist.items()))

    def test_body_table_is_in_the_code(self):
        at = rf.BODY_TABLE_VA - rf.REGION_A
        self.assertEqual(rf.CODE_A[at:at + 68], rf.body_table())

    def test_body_table_matches_the_combine_data(self):
        for pos in ("DE", "DT", "HB", "QB", "CB", "T", "WR", "TE"):
            wlo, wc, hlo, hc, wmean, wsd, hmean, hsd, _n = rf.BODY[pos]
            dist, mean, sd = self.exact(wlo, wc, True)
            self.assertLess(abs(mean + 150 - wmean), 0.6, pos)
            self.assertLess(abs(sd - wsd) / wsd, 0.05, pos)
            self.assertLessEqual(max(dist), 255, "the weight byte never wraps")
            hd, hm, hs = self.exact(hlo, hc, False)
            self.assertLess(abs(hm - hmean), 0.3, pos)
            self.assertLess(abs(hs - hsd), 0.35, pos)

    def run_bodies(self, pos, n=600, seed=21):
        return run_class(self.table, [(rng_i % 445, 5, rf.POSITIONS.index(pos), 200) for rng_i in range(n)],
                         seed=seed, keep_body=True)

    def test_native_edge_bodies(self):
        """EDGE (DE): nflverse combine EDGE 2018-2026 254 +/- 10 lb, 75.7 +/- 1.3 in.  Retail SOFTDRINK v0.7 rolled
        245..320 lb uniformly (mean 282, a quarter at 300 lb or more)."""
        res = self.run_bodies("DE")
        w = [r["weight"] for r in res]
        h = [r["height"] for r in res]
        self.assertLess(abs(sum(w) / len(w) - 254.2), 3)
        self.assertLess(sum(x >= 280 for x in w) / len(w), 0.05)
        self.assertLess(sum(x >= 300 for x in w) / len(w), 0.01)
        self.assertGreaterEqual(min(h), 71)
        self.assertLessEqual(max(h), 80)
        self.assertLess(abs(sum(h) / len(h) - 75.7), 0.4)
        mw, mh = sum(w) / len(w), sum(h) / len(h)
        cov = sum((a - mw) * (b - mh) for a, b in zip(w, h))
        self.assertGreater(cov, 0, "height follows weight a little")

    def test_native_rare_heavy_back(self):
        res = self.run_bodies("HB", n=3000, seed=4)
        w = [r["weight"] for r in res]
        self.assertLess(abs(sum(w) / len(w) - 211.6), 2)
        heavy = sum(x >= 250 for x in w) / len(w)
        self.assertTrue(0.002 < heavy < 0.03, heavy)
        self.assertLessEqual(max(w), 211.6 + 6.5 * 12.8)

    def test_body_draw_scope(self):
        res = self.run_bodies("DT", n=50)
        for r in res:
            self.assertLessEqual(r["changed"], {0, 1, 2, 3, 6, 7, 0x10, 0x11, 0x12, 0x13, 0x18, 0x19, 0x20, 0x21, 0x22,
                                                0x2A, 0x2B})
            self.assertLessEqual(r["face"], 6)
            self.assertTrue(260 <= r["weight"] <= 405)

    def test_zone_is_down_weighted(self):
        """Rows big enough that few faces are in use: about (150 / 480) ** 2 = 10 % of draws land in the zone (the
        last 150 faces, 31 % of the row).  When a row fills up, the in-use redraws reach the zone like any face.
        b81 rookie-faces: the zone is the plainest 5/16 of a row's ordinary faces (here, with no rare tail, the row)."""
        bank = toy_bank(count=480, hanging=10, start=1000)       # no rare tail: every face is ordinary
        table = rf.tables(self.firsts, self.lasts, bank)
        pros = [(i % 445, 5, rf.POSITIONS.index("CB"), 190) for i in range(500)]
        # b81 rookie-faces: four classes (one byte more per prospect moved the stand-in rand's stream; one class of 500
        # into four rows of 480 has a third of its faces in use by the end, and those redraws reach the zone)
        res = [r for seed in (8, 9, 10, 11) for r in run_class(table, pros, seed=seed)]
        z0 = rf.zone_start(480)
        self.assertEqual(z0, 330)
        idx = [r["photo"] - (1000 + 480 * (3 * r["tone"])) for r in res]
        self.assertTrue(all(0 <= k < 480 for k in idx))
        share = sum(k >= z0 for k in idx) / len(idx)
        self.assertLess(share, 0.17, "about 10 % of draws, not 31 %")
        self.assertGreater(share, 0.04)



# ------------------------------------------------------------------------------------------- b81 rookie-faces
RARE = ("homely", "ugly", "extreme")     # looks no prospect should get (the rf3 zone held them); kept here
                                         # so the measurements below run unchanged on the b780 GEN1 module (failing first)


def tail_of(bank, looks, b):
    """Row b's run of RARE faces at its end (after its hanging faces), from the labels."""
    row = bank["buckets"][b]
    tail = 0
    while tail < row["count"] - row["hanging"] and looks[row["start"] + row["count"] - 1 - tail] in RARE:
        tail += 1
    return tail


def shipped_looks():
    bank = rf.load_bank()
    return bank, {f["id"]: f["look"] for f in bank["faces"] if f["id"] is not None}


def row_of(bank, photo):
    for b, row in enumerate(bank["buckets"]):
        if row["start"] <= photo < row["start"] + row["count"]:
            return b
    return None


def a_class(rng, size=380):
    """Prospects spread over every row: (first, last, position, weight); one in fifty carries a rare surname (the game:
    3 in 485), so the small East / South Asian rows are not drawn empty."""
    mix = dict(CB=5, WR=4, HB=2, DE=3, DT=3, T=3, G=3, C=4, QB=4, TE=3, ILB=2, K=5, P=5)
    weights = (190, 245, 305)                      # lean, medium, heavy
    out = []
    for _ in range(size):
        pos = rng.choices(list(mix), weights=list(mix.values()))[0]
        last = RARE_ROW + rng.randrange(3) if rng.random() < 0.02 else rng.randrange(445)
        out.append((rng.randrange(445), last, rf.POSITIONS.index(pos), rng.choice(weights)))
    return out


class ProspectHairStep(unittest.TestCase):
    """The build's last word on the 465 hair numbers: only with those men's own heads and the models on the finished disc."""

    def run_step(self, heads, drawn, status="applied", **plan):
        from types import SimpleNamespace
        from unittest import mock
        from mod_editor.core import build_steps, mod_build
        self.assertIn("prospect_hair", mod_build.OPTIONAL_STEPS)
        self.assertIn("prospect_hair", build_steps.STEP_LABELS)
        plan = SimpleNamespace(**{"rookie_faces": True, "hair_styles": True, "prospect_heads_bank": "bank", "console_memory": 128, **plan})
        with tempfile.TemporaryDirectory() as tmp:
            disc = Path(tmp) / "disc"
            disc.write_bytes(b"old")
            on = lambda payload: payload == b"new"  # noqa: E731
            modules = {"nfl2k5_rookie_faces": SimpleNamespace(
                           hair_status=lambda _p: status, hair_numbers_on=on, hair_numbers_wanted=rf.hair_numbers_wanted,
                           set_hair_numbers=lambda _p, want: (b"new", {"state": "applied", "numbers": want})),
                       "nfl2k5_player_heads": SimpleNamespace(new_heads=lambda _t: set(heads)),
                       "nfl2k5_hair_styles": SimpleNamespace(drawn_numbers=lambda _t: frozenset(drawn))}
            receipt = {"steps": [], "result": {}}
            with mock.patch.object(mod_build, "_core_module", side_effect=modules.get), \
                    mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda t: Path(t).read_bytes()), \
                    mock.patch.object(mod_build, "_write_xbe_bytes", side_effect=lambda t, b: Path(t).write_bytes(b)):
                mod_build._apply_prospect_hair(plan, disc, receipt, lambda *_a: None)
            return disc.read_bytes(), [row.get("numbers", row["state"]) for row in receipt["steps"]]

    def test_on_and_every_way_back(self):
        from unittest import mock
        men = rf.load_hair_numbers()
        self.assertEqual(self.run_step(men, {1, 2, 3, 4}), (b"new", [True]))
        self.assertEqual(self.run_step(list(men)[1:], {1, 2, 3}), (b"old", ["older styles"]), "one head is not on the disc")
        self.assertEqual(self.run_step(men, {1, 3}), (b"old", ["older styles"]), "one model is not on the disc")
        with mock.patch("mod_editor.core.build_steps.strict", return_value=True), self.assertRaises(ValueError):
            self.run_step(men, {1, 3})                       # a release build says so instead of leaving them out
        self.assertEqual(self.run_step(men, {1, 2, 3}, status="off"), (b"old", ["older styles"]))
        self.assertEqual(self.run_step(men, {1, 2, 3}, console_memory=64), (b"old", []))
        self.assertEqual(self.run_step(men, {1, 2, 3}, prospect_heads_bank=""), (b"old", []))
        self.assertEqual(self.run_step(men, {1, 2, 3}, hair_styles=False), (b"old", []))

    def test_the_build_asks_only_when_the_new_models_can_be_drawn(self):
        """The heads and the code of the hair models both have to be on the disc before this step looks for them."""
        import inspect
        from mod_editor.core import mod_build
        body = inspect.getsource(mod_build._build)
        order = [body.index(call) for call in ("_apply_player_heads(plan", "_assign_hair(plan", "_apply_player_parts_code(plan",
                                               "_apply_prospect_hair(plan", "_apply_majestic13_rig_in_place(target")]
        self.assertEqual(order, sorted(order))


class GuardianCaps(unittest.TestCase):
    """b81: twenty classes of
    the shipped bank under Unicorn, with the rookie hair helper that sets the wearer bit and without it."""
    CLASSES, SIZE = 20, 380
    #: a real class: the players a team drafts and signs, by position
    MIX = dict(QB=4, K=1, P=1, WR=12, CB=10, FS=4, SS=4, HB=7, FB=2, TE=6, OLB=8, ILB=5, C=4, G=7, T=8, DT=8, DE=9)
    WEIGHTS = dict(QB=218, K=195, P=213, WR=200, CB=192, FS=204, SS=208, HB=212, FB=242, TE=250, OLB=240, ILB=240, C=305, G=316,
                   T=315, DT=308, DE=268)

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        table = rf.tables(*shipped_pool(), rf.load_bank())
        va, rng = 0x700000, random.Random(1222)
        cls.on, cls.off = [], []
        roster = [rf.bank_ids(rf.load_bank())[k] for k in range(0, 4000, 9)]      # men of earlier classes still in the league
        for k in range(cls.CLASSES):
            names = rng.choices(list(cls.MIX), weights=list(cls.MIX.values()), k=cls.SIZE)
            pros = [(rng.randrange(445), rng.randrange(445), rf.POSITIONS.index(n), cls.WEIGHTS[n] + rng.randint(-15, 15)) for n in names]
            for out, hair in ((cls.on, (va, rf.hair_code(va))), (cls.off, None)):
                out.append(run_class(table, pros, roster_photos=roster, seed=500 + k, hair=hair, keep_body=True))

    def test_share_and_spread(self):
        shares = [sum(r["cap"] for r in c) for c in self.on]
        total = sum(shares) / (self.CLASSES * self.SIZE)
        self.assertTrue(0.015 <= total <= 0.026, f"{total:.2%} of all prospects")
        self.assertTrue(all(1 <= n <= 18 for n in shares), shares)

    def test_never_on_quarterbacks_kickers_punters(self):
        capped = [rf.POSITIONS[r["position"]] for c in self.on for r in c if r["cap"]]
        self.assertFalse(set(capped) & {"QB", "K", "P"})
        self.assertGreaterEqual(len(set(capped)), 10, "every kind of position gets some")

    def test_it_follows_from_the_portrait_and_changes_nothing_else(self):
        for on, off in zip(self.on, self.off):
            for a, b in zip(on, off):
                self.assertEqual(a["cap"], rf.wears_cap(a["photo"], a["position"]))
                x, y = bytearray(a["raw"]), bytearray(b["raw"])
                for k in (0x09, 0x0D):
                    x[k] = y[k] = 0
                x[0x53] &= ~rf.CAP_BIT
                y[0x53] &= ~rf.CAP_BIT
                self.assertEqual(x, y, "same face, name, body and ratings: the game's random numbers are untouched")


class RareFaces(unittest.TestCase):
    """b81 rookie-faces: region A..D under Unicorn on the shipped bank's rows.
    The b780 GEN1 code gave 10 % homely / ugly / extreme faces in an empty league and 16 % once 1,140 bank faces were
    in use (the game's class loop, measured); the cause was the zone check on a row's first draw only and the hanging-
    hair faces (always first in a row, so outside the zone).  Now a prospect gets one only on the rare-face byte."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        cls.firsts, cls.lasts = shipped_pool()
        cls.bank, cls.looks = shipped_looks()
        cls.table = rf.tables(cls.firsts, cls.lasts, cls.bank)
        rng = random.Random(81)
        cls.classes = [a_class(rng) for _ in range(12)]
        cls.res = [r for k, pros in enumerate(cls.classes) for r in run_class(cls.table, pros, seed=100 + k)]
        # a full league: half of every row's ordinary faces already worn (the plainest included), then one class
        used = []
        for b, row in enumerate(cls.bank["buckets"]):
            ordinary = row["count"] - tail_of(cls.bank, cls.looks, b)
            used += [row["start"] + k for k in range(0, ordinary, 2)]
        cls.used = set(used)
        cls.full = [r for k in range(4) for r in run_class(cls.table, cls.classes[k], roster_photos=used, seed=200 + k)]

    def share(self, res):
        rare = sum(self.looks.get(r["photo"]) in RARE for r in res)
        return rare / len(res)

    def test_every_face_is_a_bank_face_of_his_row(self):
        for r in self.res + self.full:
            self.assertIn(r["photo"], self.looks)
            b = row_of(self.bank, r["photo"])
            self.assertEqual(self.bank["buckets"][b]["tone"], r["tone"])
            k = r["photo"] - self.bank["buckets"][b]["start"]
            self.assertEqual(r["dreads"], int(k < self.bank["buckets"][b]["hanging"]))

    def test_homely_and_ugly_faces_are_rare(self):
        """About RAREK / 256 = 1.6 % of prospects (a handful in a class of 224), in an empty league and in a full one."""
        self.assertLess(self.share(self.res), 0.025)
        self.assertGreater(self.share(self.res), 0.004, "rare, not gone: a few plain faces belong in a class")
        self.assertLess(self.share(self.full), 0.025)

    def test_no_row_is_ugly_heavy(self):
        by_row = collections.defaultdict(list)
        for r in self.res:
            by_row[row_of(self.bank, r["photo"])].append(r)
        for b, res in by_row.items():          # the 18 skin tone x build rows (the East / South rows see a few dozen)
            if len(res) >= 100:
                self.assertLess(self.share(res), 0.05, f"row {b}: {len(res)} prospects")
        self.assertEqual(sum(len(v) >= 100 for v in by_row.values()), 18)

    def test_plain_faces_are_not_over_represented(self):
        plain = sum(self.looks[r["photo"]] == "plain" for r in self.res) / len(self.res)
        bank = sum(1 for v in self.looks.values() if v == "plain") / len(self.looks)
        self.assertLess(plain, bank)

    def test_faces_do_not_repeat(self):
        for k in range(12):
            photos = [r["photo"] for r in self.res[380 * k:380 * (k + 1)]]
            self.assertEqual(len(set(photos)), len(photos), f"class {k}")
        for k in range(4):                     # four separate full leagues
            res = self.full[380 * k:380 * (k + 1)]
            repeats = sum(r["photo"] in self.used for r in res) + len(res) - len({r["photo"] for r in res})
            self.assertLessEqual(repeats, 1, f"full league {k}: a worn face only when none is left to find")

    def test_a_worn_out_row_overflows_into_the_first_half_of_the_tail(self):
        """A row whose ordinary faces are all worn (a fully generated league's heavy rows): the last LASTTRIES draws take
        the first half of the rare tail (homely first in the review's order; in 11 shipped rows it also reaches faces
        labelled ugly) before a face a player already wears; the second half stays for the rare-face prospects."""
        bank = toy_bank()
        for row in bank["buckets"][:rf.BUCKETS]:
            row["rare"] = 10                                         # faces 30..34 first half, 35..39 second half
        table = rf.tables(self.firsts, self.lasts, bank)
        lean_black = [6, 9, 12, 15]
        worn = [2200 + 40 * b + k for b in lean_black for k in range(30)]
        pros = [(i % 445, 5, rf.POSITIONS.index("CB"), 190) for i in range(40)]
        res = [r for r in run_class(table, pros, roster_photos=worn, seed=31) if r["tone"] >= 2]
        idx = [(r["photo"] - 2200) % 40 for r in res]
        self.assertTrue(all((r["photo"] - 2200) // 40 in lean_black for r in res))
        self.assertGreaterEqual(sum(30 <= k < 35 for k in idx), 15, idx)
        self.assertLessEqual(sum(k >= 35 for k in idx), 1, idx)
        bank = toy_bank()                                            # no rare tail: the same worn row only repeats
        table = rf.tables(self.firsts, self.lasts, bank)
        worn = [2200 + 40 * b + k for b in lean_black for k in range(40)]
        res = run_class(table, pros[:10], roster_photos=worn, seed=31)
        self.assertTrue(all(r["photo"] in set(worn) for r in res if r["tone"] >= 2))

    def test_every_rare_look_is_in_a_rare_block(self):
        """Each row's homely / ugly / extreme faces are its rare tail or in the last third of its hanging faces."""
        self.assertEqual(rf.RARE_LOOKS, RARE)
        for b, row in enumerate(self.bank["buckets"]):
            tail, h = rf.rare_tail(self.bank, b), row["hanging"]
            self.assertEqual(tail, tail_of(self.bank, self.looks, b))
            for k in range(row["count"]):
                if self.looks[row["start"] + k] in rf.RARE_LOOKS:
                    self.assertTrue(k >= row["count"] - tail or h - rf.hanging_rare(h) <= k < h, (b, k))
            self.assertGreaterEqual(row["count"] - tail, h, f"row {b}: the tail stops at the hanging faces")

    def test_code_fits(self):
        """In place, no allocator bytes: region D is full to HAIRPTR, pick sits after gearsetup in region C's padding,
        and the b780 GEN1 bytes before it only changed where they name a moved table field (NICK0)."""
        self.assertEqual(len(rf.CODE_D), rf.TABLE_END - rf.TABLE_VA - rf.TABLE_DATA - 4)
        self.assertLessEqual(len(rf.CODE_C), rf.REGION_C_END - rf.REGION_C)
        self.assertLessEqual(len(rf.CODE_B), rf.REGION_B_END - rf.REGION_B)
        self.assertEqual(len(rf.CODE_A), rf.REGION_A_END - rf.REGION_A)
        self.assertEqual(sum(x != y for x, y in zip(rf.CODE_C_FACES, rf.CODE_C_GEN1)), 1)
        # b81 league-aging: + the grade roll in the qsetup / qrand slots (0xA2..0xCB) and the loop's call to qrand (0x2B);
        # b81 #47: + the capped loop's count (push 3, 0x59) and its table base (cofs - 1, 0x5E): Durability's own draw
        slots = {0x2B, 0x59, 0x5E, *range(0xA2, 0xCE)}   # b81 #47g: + the cofs order (0xCC, 0xCD)
        self.assertEqual(sum(x != y for i, (x, y) in enumerate(zip(rf.CODE_C, rf.CODE_C_GEN1)) if i not in slots), 1)
        self.assertEqual(rf.CODE_C[len(rf.CODE_C_GEN1):], rf.CODE_C_FACES[len(rf.CODE_C_GEN1):], "pick is unchanged")
        self.assertEqual(sum(x != y for x, y in zip(rf.CODE_A, rf.CODE_A_GEN1)), 3)       # NICK0 twice, NICKMASK
        self.assertEqual(sum(x != y for x, y in zip(rf.CODE_B, rf.CODE_B_GEN1)), 2)       # CANARY, NICK0


class Immediates(unittest.TestCase):
    """b81 rookie-faces (the review's N2): RAREK, TRIES, LASTTRIES and HANGING_RARE_NUM are code immediates; the module's
    names must be the bytes region D and pick carry."""

    def test_region_d_and_pick_carry_the_module_constants(self):
        d, pick = rf.CODE_D.hex(), rf.CODE_C[len(rf.CODE_C_GEN1):].hex()
        b = lambda value: f"{value:02x}"  # noqa: E731
        self.assertEqual(d.count("3c" + b(rf.RAREK) + "6a" + b(rf.TRIES) + "5b18ff"), 1)     # cmp al,RAREK; push TRIES;
        self.assertEqual(d.count("80fb" + b(rf.TRIES) + "750c"), 1)                         # pop ebx; sbb bh,bh / first draw
        self.assertEqual(d.count("fecb75"), 1)                                              # dec bl; jnz
        self.assertEqual(pick.count("80fb" + b(rf.LASTTRIES + 1) + "7305"), 1)             # last tries: overflow range
        self.assertEqual(pick.count("b0" + b(rf.LASTTRIES) + "38d8"), 1)                   # last tries: keep any face
        self.assertEqual(pick.count("6bc8" + b(rf.HANGING_RARE_NUM) + "c1e905"), 1)        # (11 * hanging) >> 5
        self.assertEqual(rf.hanging_rare(46), 15)
        self.assertLess(rf.LASTTRIES, rf.TRIES)
        self.assertLessEqual(rf.TRIES, 127)                                                  # push imm8


class RealUpgrades(unittest.TestCase):
    """b81 rookie-faces on the real GEN1 executables (the review's M1 / S1): the released v0.9 and the beta-81 candidate
    read "previous" (revision gen1); MyCareer and the rookie hair helper still accept them; upgrade_xbe gives the bytes a
    build from the disc's own name pool writes, keeping the hair helper, and every Studio status but rookie faces is
    unchanged by it."""

    def cases(self):
        out = []
        released = os.environ.get("NFL2K5_V09_RELEASED_XBE")
        stability = os.environ.get("NFL2K5_B81_STABILITY_FIXTURES")
        if released and Path(released).is_file():
            out.append(("v0.9", Path(released), None))
        if stability and (Path(stability) / "default.xbe").is_file():
            out.append(("bda1e4a4", Path(stability) / "default.xbe", Path(stability) / "rost.body"))
        if not out:
            self.skipTest("the released v0.9 or beta-81 candidate executable is absent")
        return out

    def assert_hair_upgrade(self, payload, out, numbers=False):
        """The upgraded executable itself: nothing moved, only the helper's own bytes and rookie faces' spans differ, and
        its installed bytes, run as region D calls them, give every portrait id its hair."""
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual(space.status(out), space.status(payload))
        self.assertEqual(space.layout(out)["allocations"], space.layout(payload)["allocations"], "nothing moves")
        va = struct.unpack_from("<I", payload, rf._offset(payload, rf.HAIRPTR_VA, 4))[0]
        self.assertEqual(struct.unpack_from("<I", out, rf._offset(out, rf.HAIRPTR_VA, 4))[0], va)
        allowed = [(rf._offset(out, a, len(d)), len(d)) for a, d in rf._spans(bytes(rf.TABLE_DATA))]
        allowed += [(rf._offset(out, va, rf.HAIR_SIZE), rf.HAIR_SIZE)]
        allowed += [(a["raw"], a["size"]) for a in space.layout(out)["allocations"] if a["owner"] == space.DIRECTORY_OWNER]
        seal = space.DIRECTORY + len(space.SCALE_TAG) + 8       # the header names the directory page and carries its SHA-256
        allowed += [(seal, 32)]
        allowed += [(h + 36, 20) for _sva, _raw, _rsize, h in rf._section_map(out)]
        old, new = bytearray(payload), bytearray(out)
        for off, size in allowed:
            old[off:off + size] = new[off:off + size] = bytes(size)
        self.assertEqual(old, new, "no byte outside the helper, rookie faces' spans, the section digests and the allocator's seal")
        for _sva, raw, rsize, h in rf._section_map(out):
            self.assertEqual(out[h + 36:h + 56],
                             hashlib.sha1(struct.pack("<I", rsize) + out[raw:raw + rsize]).digest())  # nosec B324
        broken = bytearray(payload)
        broken[rf._offset(payload, va + rf.HAIR_V09_TABLE_AT + 40, 1)] ^= 1
        self.assertEqual(rf.xbe_status(bytes(broken)), "foreign", "a changed v0.9 table is not ours")
        try:
            import unicorn
            from unicorn import x86_const as x
        except ImportError:  # pragma: no cover
            return
        call = bytes.fromhex("8b0d") + struct.pack("<I", rf.HAIRPTR_VA) + bytes.fromhex("e302ffd1")
        self.assertIn(call, rf.CODE_D)
        off = rf._offset(out, va, rf.HAIR_SIZE)
        bank, hair = rf.load_bank(), rf.load_hair(numbers=numbers)
        base, count = rf.hair_span(bank)
        uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        uc.mem_map(va & ~0xFFF, 0x2000)
        uc.mem_map(rf.HAIRPTR_VA & ~0xFFF, 0x1000)
        uc.mem_map(0x10000, 0x3000)
        uc.mem_write(va, out[off:off + rf.HAIR_SIZE])
        uc.mem_write(rf.HAIRPTR_VA, out[rf._offset(out, rf.HAIRPTR_VA, 4):][:4])
        uc.mem_write(0x10000, call)
        keep = {x.UC_X86_REG_EBX: 0x11, x.UC_X86_REG_EDX: 0x22, x.UC_X86_REG_EDI: 0x33, x.UC_X86_REG_EBP: 0x44}
        for pid in [0, 1, 1947, 9999, 10000, base - 1, *range(base, base + count), base + count, 0xFFFF]:
            uc.mem_write(0x12000, b"\xa5" * 0x54)
            for reg, value in {**keep, x.UC_X86_REG_ESI: 0x12000, x.UC_X86_REG_ESP: 0x11800,
                               x.UC_X86_REG_EAX: 0xABCD0000 | pid}.items():
                uc.reg_write(reg, value)
            uc.emu_start(0x10000, 0x10000 + len(call))
            want = bytearray(b"\xa5" * 0x54)
            if base <= pid < base + count:
                code = hair.get(pid, 0)
                number = max(0, code - rf.HAIR_STYLE_MAX)
                want[0x0D] = 0xA0 | (rf.HAIR_NEAR[number] if number else code)
                want[0x09] = number or 0xA5
            want[0x53] = 0x85 | rf.CAP_BIT * rf.wears_cap(pid, 0xA5)
            self.assertEqual(bytes(uc.mem_read(0x12000, 0x54)), bytes(want), pid)
            self.assertEqual({reg: uc.reg_read(reg) for reg in keep}, keep)
            self.assertEqual(uc.reg_read(x.UC_X86_REG_ESP), 0x11800)

    def test_gen1_executables(self):
        from mod_editor.core import nfl2k5_my_career_mode as mcm
        bank = rf.load_bank()
        for name, path, body in self.cases():
            with self.subTest(executable=name):
                payload = path.read_bytes()
                self.assertEqual((rf.xbe_status(payload), rf.xbe_revision(payload)), ("previous", "gen1"))
                if name == "bda1e4a4":
                    # The private 11/20 base disc (built from d8ceb91e3, never public) carries an unreleased in-between
                    # MyCareer runtime; since 346522a08 (12/06, the stream-ui-text merge) MyCareer reads it as foreign.
                    # e1afd38ff keeps only released runtimes (v0.9) recognised. Rookie faces must still upgrade it and
                    # leave MyCareer exactly as found (mcm.status(out) == mcm.status(payload) below).
                    self.assertEqual(mcm.status(payload), "foreign")
                else:
                    self.assertNotEqual(mcm.status(payload), "foreign")
                self.assertEqual(rf.hair_status(payload), "previous", "the released helper and its 697-face table")
                out, receipt = rf.upgrade_xbe(payload, bank)
                self.assertEqual((rf.xbe_status(out), receipt["from"], receipt["upgraded_from"]),
                                 ("applied", "previous", "previous"))
                self.assertEqual((rf.hair_status(out), receipt["hair"]["upgraded_from"]), ("applied", "previous"))
                self.assertEqual(rf.upgrade_xbe(out, bank), (out, None))
                self.assertTrue(rf.apply_hair(out)[1]["already_applied"])
                self.assert_hair_upgrade(payload, out)
                self.assertFalse(rf.hair_numbers_on(out), "a build turns the hair numbers on, an update does not")
                more, receipt = rf.set_hair_numbers(out, True)
                self.assertEqual((rf.hair_status(more), rf.hair_numbers_on(more), receipt["faces_with_a_style"]), ("applied", True, 1340))
                self.assert_hair_upgrade(payload, more, numbers=True)
                self.assertEqual(rf.upgrade_xbe(more, bank), (more, None), "a disc with the numbers keeps them")
                self.assertEqual(rf.set_hair_numbers(more, True)[0], more)
                self.assertEqual(rf.set_hair_numbers(more, False)[0], out, "there and back is the same file")
                self.assertEqual(mcm.status(out), mcm.status(payload))
                old = rf.xbe_tables(payload)
                new = rf.xbe_tables(out)
                self.assertEqual(new[:rf.T_NICK0], old[:rf.T_NICK0])
                self.assertEqual(new[rf.T_LASTBITS:], old[rf.T_LASTBITS:])
                if body is not None:
                    firsts, lasts = rf.pool_names(body.read_bytes())
                    self.assertEqual(new, rf.tables(firsts, lasts, bank), "the table a build from this disc's pool writes")


@unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class RareFacesClassLoop(unittest.TestCase):
    """b81 rookie-faces with the game's own class loop (Unicorn): a fresh franchise makes its first class (0x13EE10), then
    two league years (retirement pass 0x2BDB00, Combine cleanup 0x2BDA90, class generator 0x2BE940) with every earlier
    prospect still on the roster, on the retail executable and roster with rookie faces applied."""

    @classmethod
    def setUpClass(cls):
        try:
            import unicorn  # noqa: F401
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("unicorn is not installed")
        from tests.nfl2k5_supersim_draft_fixture import Machine, retail_roster
        body = retail_roster()
        firsts, lasts = rf.pool_names(body)
        cls.bank, cls.looks = shipped_looks()
        payload, _ = rf.xbe_apply(Path(RETAIL_XBE).read_bytes(), rf.tables(firsts, lasts, cls.bank))
        m = Machine(payload, trace_writes=False)
        m.load_retail_roster(body)
        m.seed(12345)
        for va, value in ((0xE5FF80, 4), (0xE60120, 0), (0xE6000C, 5), (0xE60010, 5)):
            m.put(va, value)
        m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
        m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
        made = []
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: made.append(m.reg("ECX")), begin=0x2BE6F0, end=0x2BE6F0)
        cls.classes = []
        for year in range(3):
            n, base = m.get(m.root), m.get(m.root + 4)
            before = {struct.unpack_from("<H", bytes(m.uc.mem_read(base + 0x54 * i + 6, 2)))[0] for i in range(n)}
            made.clear()
            if year == 0:
                m.call(0x13EE10, budget=2_000_000_000)
            else:
                m.call(0x2BDB00, budget=4_000_000_000)
                m.call(0x2BDA90, budget=2_000_000_000)
                n, base = m.get(m.root), m.get(m.root + 4)
                before = {struct.unpack_from("<H", bytes(m.uc.mem_read(base + 0x54 * i + 6, 2)))[0] for i in range(n)}
                made.clear()
                m.call(0x2BE940, ecx=380, budget=4_000_000_000)
            photos = [struct.unpack_from("<H", bytes(m.uc.mem_read(record + 6, 2)))[0] for record in made]
            cls.classes.append((photos, before))

    def test_every_prospect_gets_a_bank_face_no_face_twice(self):
        for photos, before in self.classes:
            self.assertGreaterEqual(len(photos), 300)
            self.assertTrue(all(p in self.looks for p in photos))
            self.assertEqual(len(set(photos)), len(photos))
            self.assertFalse(set(photos) & before, "a face a player already wears")

    def test_homely_and_ugly_faces_are_rare(self):
        photos = [p for c, _ in self.classes for p in c]
        rare = sum(self.looks[p] in RARE for p in photos)
        self.assertLess(rare / len(photos), 0.03, f"{rare} of {len(photos)}")
        last = self.classes[-1][0]
        self.assertLess(sum(self.looks[p] in RARE for p in last) / len(last), 0.04, "the third class, 760 faces worn")


class NativeRf3Ratings(unittest.TestCase):
    """b779-rf3 region C: the rating loop with the blue-chip draw and the compact capped rolls, under Unicorn with stand-in
    getters/setters (one per rating byte), the game's own float rand (0x48B90, copied) and a float-to-int stand-in."""

    FRAND = bytes.fromhex("51c74424000000803fe8b2ffffff8b4c240025ffff7f000bc8894c2400d9442400d8259c414e0059c3")

    def run_region(self, n=1500, seed=3):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_EBP, UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_ECX
        mu = _emulator(bytes(rf.TABLE_DATA), seed)
        mu.mem_write(0x48B90, self.FRAND)                     # retail frand: rand() mantissa | 1.0f, minus 1.0
        mu.mem_write(0x4E419C, struct.pack("<f", 1.0))
        mu.mem_write(0x4E4184, struct.pack("<f", 0.5))
        mu.mem_write(0x4E696C, struct.pack("<f", 0.25))       # GRADEW: the retail .rdata 0.25f (b81 league-aging's roll)
        mu.mem_write(0xE3F10, bytes.fromhex("d9442404db5c24048b442404c20400"))   # fld [esp+4]; fistp [esp+4]; ret 4
        stubs = 0x600000
        for i in range(29):
            g, st = stubs + 16 * i, stubs + 0x400 + 16 * i
            mu.mem_write(g, bytes.fromhex("0fb641") + bytes((0x36 + i,)) + b"\xc3")      # movzx eax, byte [ecx+off]
            mu.mem_write(st, bytes.fromhex("8851") + bytes((0x36 + i,)) + b"\xc3")       # mov [ecx+off], dl
            mu.mem_write(0x4F4CB4 + 0x14 * i, struct.pack("<I", g))
            mu.mem_write(0x4F4CB0 + 0x14 * i, struct.pack("<I", st))
        hi, lo, rec = 0x2000000, 0x2000100, 0x2000200
        a = bytes(80 if k % 2 else 60 for k in range(0x54))
        b = bytes(40 if k % 2 else 20 for k in range(0x54))
        a = a[:0x4E] + bytes((120,)) + a[0x4F:0x50] + bytes((95, 101)) + a[0x52:]   # composure / consistency / aggressiveness
        b = b[:0x4E] + bytes((70,)) + b[0x4F:0x50] + bytes((30, 50)) + b[0x52:]
        mu.mem_write(hi, a); mu.mem_write(lo, b)
        out = []
        for _ in range(n):
            mu.mem_write(rec, bytes(0x54))
            sp = STACK + 0x1000
            mu.reg_write(UC_X86_REG_ESP, sp); mu.reg_write(UC_X86_REG_EBX, hi); mu.reg_write(UC_X86_REG_EBP, lo)
            mu.reg_write(UC_X86_REG_ESI, rec)
            # b780 GEN1: region C ends in the type byte and a jump to the college pick (Q84)
            mu.emu_start(rf.REGION_C, rf.HELPER_VA["collegepick"], count=200_000)
            self.assertEqual((mu.reg_read(UC_X86_REG_ESP), mu.reg_read(UC_X86_REG_EBX), mu.reg_read(UC_X86_REG_EBP),
                              mu.reg_read(UC_X86_REG_ESI)), (sp, hi, lo, rec))
            r = bytes(mu.mem_read(rec, 0x54))
            self.assertEqual(r[8], 6, "the record's type byte (the college pick's retail first instruction)")
            out.append((r, struct.unpack_from("<i", bytes(mu.mem_read(sp + 0x14, 4)))[0]))
        return out

    def test_code_fits(self):
        self.assertLessEqual(len(rf.CODE_C), rf.REGION_C_END - rf.REGION_C)

    def test_ratings_stay_in_the_template_range_and_grades_are_uniform(self):
        # b81 league-aging (merged on b81 rookie-faces): the frame slot holds the prospect's grade g (a float, uniform in
        # [0, 1); no blue-chip draw), and every rating's r is g + GRADEW (u - g) (tests/mod_editor/test_b81_league_aging.
        # GradeRollTests checks that bound)
        res = self.run_region()
        grades = [struct.unpack("<f", struct.pack("<i", flag))[0] for _r, flag in res]
        self.assertTrue(all(0.0 <= g < 1.0 for g in grades))
        upper = sum(1 for g in grades if g >= 0.5) / len(grades)
        self.assertTrue(0.44 < upper < 0.56, upper)
        for (r, _flag), g in zip(res, grades):
            for i in range(29):
                if 0x36 + i in (0x4E, 0x50, 0x51):              # the capped rolls write these after the loop
                    continue
                lo_, hi_ = (40, 80) if (0x36 + i) % 2 else (20, 60)
                self.assertTrue(lo_ <= r[0x36 + i] <= hi_, (i, r[0x36 + i]))
            self.assertTrue(30 <= r[0x50] <= 95, r[0x50])          # consistency between its templates
            self.assertTrue(50 <= r[0x51] <= 100, r[0x51])         # a template above 100 counts as 100 (capped loop)
            # b81 #47g: composure follows the grade through the rating loop's getter/setter; the stand-in setters here
            # do not clamp (the game's clamp to 0..100; real templates are 0..99), so the toy 120 template shows
            self.assertTrue(70 <= r[0x4E] <= 120, r[0x4E])
        mean = sum(r[0x37] for r, _f in res) / len(res)
        self.assertLess(abs(mean - 60), 1.5, "a prospect is uniform between the templates")  # E[r] = 0.75 E[g] + 0.25 E[u] = 1/2
        cons = [r[0x50] for r, _f in res]
        self.assertLess(abs(sum(cons) / len(cons) - 62.5), 2.5)


class Templates(unittest.TestCase):
    """b779-rf3: the fitted class-generator templates and their in-place write into the main roster."""

    def test_document(self):
        doc = rf.load_templates()
        self.assertEqual(len(doc["templates"]), 68)
        by = {r["index"]: r["ratings"] for r in doc["templates"]}
        hb, ilb, ss, te = (by[4 * rf.POSITIONS.index(p)] for p in ("HB", "ILB", "SS", "TE"))
        self.assertGreaterEqual(hb["speed"], 90, "a high HB template runs like the 2026 rookie backs")
        self.assertGreaterEqual(ilb["speed"], 85)
        self.assertGreaterEqual(ss["speed"], 90)
        self.assertGreaterEqual(te["speed"], 80)
        k, p = by[4 * rf.POSITIONS.index("K")], by[4 * rf.POSITIONS.index("P")]
        self.assertGreaterEqual(min(k["kick_power"], k["kick_accuracy"], p["kick_power"]), 90)
        for row in doc["templates"]:
            self.assertFalse(set(row["ratings"]) & set(rf.TEMPLATE_STYLE))

    def test_writes_only_template_rating_bytes(self):
        try:
            from tests.nfl2k5_supersim_draft_fixture import retail_roster
            body = retail_roster()
        except unittest.SkipTest:
            raise
        except Exception as exc:  # pragma: no cover - private evidence
            raise unittest.SkipTest(f"no retail roster: {exc}")
        from mod_editor.core import nfl2k5_roster_records as rr
        raw = b"ROST" + struct.pack("<I", len(body)) + bytes(24) + body
        writes = rf.template_writes(raw)
        self.assertGreater(len(writes), 500)
        doc = rr.RosterDocument(body)
        sec = doc.by_pool("secondary")
        allowed = set()
        for player in sec:
            for i, name in enumerate(rr.RATING_BYTE_ORDER):
                if name not in rf.TEMPLATE_STYLE:
                    allowed.add(rf.ROST_WRAPPER + player.offset + 0x36 + i)
        self.assertTrue(all(at in allowed for at, _o, _n in writes))
        patched = bytearray(raw)
        for at, _o, new in writes:
            patched[at] = new
        self.assertEqual(rf.template_writes(bytes(patched)), [], "a second write changes nothing")

if __name__ == "__main__":
    unittest.main()
