"""CPU trades at every position (beta 81, owner nfl2k5_cpu_trades; the trades-all lane's DESIGN.md, RULINGS.md and the
design-review rulings M1-M3, S1-S10, N1-N8).

Image tests (CpuTradesImage): the pages linked at 0x152E000 and both sites (0x2BC96C, 0x2BB296) patched into a kept
regular-season opening (a season-panel checkpoint of the 4b hand-over run: 2027, stage 8, week counter 0, the Trade
Deadline option off, the quarterback room at 383), entered as the game enters them: the native trade pass 0x2BC960
(ECX = 3 proposers, EDX = the menu), whose pending-scan call is the site. The packages are recomputed here from the
design in Python (the shared need header's Python mirror; ratings, charges and the release choice from the game's own
routines on an untouched twin of the same state) and compared with the page's ring rows; every executed trade is then
checked against the hard rules (no club a person manages, no QB/K/P, healthy, 2+ years pro, the seller keeps its seats
and its cut minimum, roster counts, the buyer's cap after the trade (M1), the pick changes owner from buyer to seller,
the rows of both clubs repaired (S9), nothing of ours left on the board).

Fixtures come from the environment only (no private paths in the repo): CPU_TRADES_IMAGE (a .b81mem.gz opening) and
CPU_TRADES_IMAGE_XBE (the executable it was made with). Without them the image classes skip.

SignedRoundTrip (N8): a signed franchise in its third season (NFL2K5_B81_STABILITY_FIXTURES, the pinned save of
test_b81_sim_pos_injury_signed.py) cold-loaded natively on CPU_TRADES_STANDARD_XBE with the pages installed; one trade
pass executes trades, the game writes and signs the franchise, a second machine cold-loads that save, and the next pass
on the live machine and on the cold load must decide the same trades and leave the same players, clubs, picks, ledger
and board (ledger rows are pointers in RAM; the save stores them as indices).

PagesAndOwner: the byte interface and the owner (install, Retail, foreign, needs, the unowned range) on
CPU_TRADES_STANDARD_XBE, a standard executable carrying the needs (else skip). Allocation: the fixed pages and the
step-over, no fixture. Every class fails on c4406481b: there is no nfl2k5_cpu_trades owner, code module or allocation.
"""
from __future__ import annotations

import os
from pathlib import Path
import struct
import unittest

from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

IMAGE = os.environ.get("CPU_TRADES_IMAGE", "")
IMAGE_XBE = os.environ.get("CPU_TRADES_IMAGE_XBE", "")
MIDSEASON = os.environ.get("CPU_TRADES_MIDSEASON_IMAGE", "")
MIDSEASON_XBE = os.environ.get("CPU_TRADES_MIDSEASON_XBE", "")
STANDARD_XBE = os.environ.get("CPU_TRADES_STANDARD_XBE", "")
VA = 0x152E000
BOARD, RECORD = 0xE3C27C, 0x3C
PICKS = 0xE3C094
STAGE, WEEK, YEAR = 0xE576A4, 0xE576B4, 0xE576B8
USER_FLAG = 0xE5775C
LEDGER, LEDGER_CURSOR = 0xE3F070, 0xE3F06C
DEADLINE_BYTE = 0x5151C5
CAP = 0xE3C278
PROBE = 0x3200000
RNG = 0xE5FCA0
CUT_MAX = (3, 30, 30, 30, 30, 30, 30, 30, 2, 30, 0, 30, 30, 30, 30, 30, 30)
CUT_KEEP = (2, 30, 30, 6, 6, 2, 2, 3, 1, 3, 0, 5, 2, 3, 4, 4, 4)
WEEK_WEIGHT = (1, 1, 2, 2, 4, 4, 4, 12, 24)
POOL_WEIGHT = ((0, 0, 0, 16, 4, 4, 4, 13, 0, 4, 0, 16, 2, 2, 2, 6, 9),
               (0, 0, 0, 12, 16, 16, 16, 2, 0, 3, 0, 16, 16, 16, 16, 16, 16))


def _code():
    from mod_editor.core import nfl2k5_cpu_trades_code as code
    return code


def _tn():
    from mod_editor.core import nfl2k5_team_need as tn
    return tn


def fmix(h):
    h ^= h >> 16
    h = h * 0x85EBCA6B & 0xFFFFFFFF
    h ^= h >> 13
    h = h * 0xC2B2AE35 & 0xFFFFFFFF
    return h ^ h >> 16


def draw(words, rng=0):
    h = 0x43505454 ^ rng
    for w in words:
        h = fmix(h ^ (w & 0xFFFFFFFF))
    return h % 1000000


def seats_of(pool, tr4=True):
    """TR4: the seats a seller keeps: the header's, and one more at FS (5) and HB (7) (common packages)."""
    return _tn().SEATS[pool] + (tr4 and pool in (5, 7))


def rng_word(m):
    """TR9: the word the page starts its draw hash from, read at the round's start: the game's generator 0x48B50 on
    0xE5FCA0 (index, lag index, 55 eight-byte words), its word at the current index."""
    return m.get(RNG + 8 + 8 * (m.get(RNG) & 63))


def _fixture(path):
    if not path or not Path(path).is_file():
        raise unittest.SkipTest("CPU_TRADES_IMAGE / CPU_TRADES_IMAGE_XBE / CPU_TRADES_STANDARD_XBE not set or absent")
    return Path(path)


def _standard():
    """CPU_TRADES_STANDARD_XBE brought to this release's economy and modern IR revisions in place, as the Studio's routes
    do (b81 integration: economy revision 10 (#34) reads its revision 9 "legacy", and #32's modern IR revision reads
    its earlier one "previous"; the owner needs both current)."""
    from mod_editor.core import nfl2k5_franchise_economy as economy, nfl2k5_injured_reserve as ir
    payload = economy.apply(_fixture(STANDARD_XBE).read_bytes())[0]
    return ir.apply(payload, "modern")[0] if ir.status(payload) == "previous" else payload


class Image:
    """A kept image on its executable with the CPU trades pages and both sites written in (the 4b tests' method)."""

    def __init__(self, image=None, xbe=None):
        from tests.nfl2k5_supersim_draft_fixture import Machine
        from tools import franchise_invariants as fi
        image, xbe = _fixture(image or IMAGE), _fixture(xbe or IMAGE_XBE)
        self.memory = fi.load_memory(image)
        self.m = m = Machine(xbe.read_bytes(), trace_writes=False)
        for lo, data in self.memory.regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        try:
            m.uc.mem_map(VA, 0x2000)
        except Exception:                                  # the executable's pool already covers the pages
            pass
        try:
            m.uc.mem_map(_code().STATE_VA, 0x1000)
        except Exception:
            pass
        m.uc.mem_map(PROBE, 0x1000)
        self.root = m.get(0xB72918)
        self.teams = m.get(self.root + 0x1C)
        self.table = m.get(self.root + 4)
        self._ratings = {}

    def install(self, stages=7, *, shadow=False, p8=1_000_000, p7=1_000_000):
        code = _code()
        self.m.uc.mem_write(VA, code.page_bytes(VA, code.settings_record(stages, shadow=shadow, p8_ppm=p8, p7_ppm=p7)))
        self.m.uc.mem_write(code.STATE_VA, bytes(0x1000))
        for at, _original, patched in code.sites(VA):
            self.m.uc.mem_write(at, patched)
        self.m.uc.ctl_flush_tb()

    def b(self, at):
        return self.m.uc.mem_read(at, 1)[0]

    def h(self, at):
        return struct.unpack("<H", bytes(self.m.uc.mem_read(at, 2)))[0]

    def rec(self, p):
        return bytes(self.m.uc.mem_read(p, 0x54))

    def club(self, i):
        return self.teams + 500 * i

    def roster(self, i):
        team = self.club(i)
        return [self.m.get(team + 4 * k) for k in range(self.b(team + 0x11C))]

    def _float_call(self, address, p, flag):
        code = (b"\xb9" + struct.pack("<I", p) + b"\xba" + struct.pack("<I", flag) + b"\xb8" + struct.pack("<I", address)
                + b"\xff\xd0\xd9\x1d" + struct.pack("<I", PROBE + 0x800) + b"\xc3")
        self.m.uc.mem_write(PROBE, code)
        self.m.uc.ctl_flush_tb()
        self.m.call(PROBE, budget=2_000_000)
        return struct.unpack("<f", bytes(self.m.uc.mem_read(PROBE + 0x800, 4)))[0], self.m.get(PROBE + 0x800)

    def rating(self, p):
        if p not in self._ratings:
            self._ratings[p] = _tn().points(self._float_call(0x246D80, p, 0)[1])
        return self._ratings[p]

    def rating1(self, p):
        return self._float_call(0x246D80, p, 1)[0]

    def record(self, i):
        team = self.club(i)
        return tuple(self.m.call(at, ecx=team, budget=5_000_000) for at in (0xC7720, 0xC7750, 0xC7780))

    def charge_after(self, p):
        """M1: 0x2BB360's contract (owed bonus folded into the value, bonus cleared) on a copy; 0xE6380 on the copy."""
        m = self.m
        money = (m.call(0xE5FF0, ecx=self.h(p + 0xA), budget=2_000_000) - m.call(0x13ED00, ecx=p, budget=2_000_000)) \
            & 0xFFFFFFFF
        copy = bytearray(self.rec(p))
        struct.pack_into("<I", copy, 0x24, struct.unpack_from("<I", copy, 0x24)[0] & 0xFF0FFFFF)
        struct.pack_into("<H", copy, 0xA, m.call(0xE6000, ecx=money, budget=2_000_000) & 0xFFFF)
        m.uc.mem_write(PROBE + 0x400, bytes(copy))
        return m.call(0xE6380, ecx=PROBE + 0x400, budget=2_000_000)

    def pick_owner(self, word):
        from mod_editor.core import nfl2k5_trade_picks as picks
        return self.b(picks.owner_address(word))

    def board(self):
        return [bytes(self.m.uc.mem_read(BOARD + RECORD * s, RECORD)) for s in range(15)]

    def page(self):
        return bytes(self.m.uc.mem_read(_code().STATE_VA, 0x1000))

    def open_places(self, clubs):
        """Give these clubs a vacancy the way the season does (the game's own release 0x2BD900 of their last-listed
        player outside QB, K and P, to the free-agent list)."""
        for i in clubs:
            team = self.club(i)
            p = next(p for p in reversed(self.roster(i)) if self.b(p + 0x35) > 2)
            self.m.call(0x2BD900, ecx=team, edx=p, args=(1, 1), budget=20_000_000)
            assert p not in self.roster(i)

    def run(self, esp=None):
        """The native trade pass, as the weekly advance calls it (ECX = 3, EDX = the menu); our site is inside it. `esp`:
        another stack (the console's are at 0xD00xxxxx, negative as signed words)."""
        m = self.m
        if esp is None:
            esp = m.STACK
        else:
            try:
                m.uc.mem_map(esp & ~0xFFFF, 0x20000)
            except Exception:                              # mapped by an earlier run
                pass
        m.uc.mem_write(esp, struct.pack("<I", m.STOP))
        for k, v in dict(ESP=esp, ECX=3, EDX=m.ARENA + 0x1A0000, EBX=0x11111111, ESI=0x22222222, EDI=0x33333333,
                         EBP=0x44444444, EFLAGS=0x202).items():
            m.reg(k, v)
        m.uc.emu_start(0x2BC960, m.STOP, count=2_000_000_000)
        assert m.reg("EIP") == m.STOP
        assert [m.reg(r) for r in ("EBX", "ESI", "EDI", "EBP", "ESP")] == [0x11111111, 0x22222222, 0x33333333,
                                                                           0x44444444, esp + 4]

    # ---- the design, in Python (the header's mirror) ---------------------------------------------------------------
    def ledger(self):
        """(trade groups per club, players named by a signing or trade row)."""
        m = self.m
        cursor, mask, load, named = m.get(LEDGER_CURSOR), 0, [0] * 32, set()
        for k in range(600):
            at = LEDGER + 12 * ((cursor + k) % 600)
            word, player, team = m.get(at), m.get(at + 4), m.get(at + 8)
            if word & 31 in (1, 7):
                named.add(player)
            if word & 31 != 7:
                mask = 0
                continue
            if team >= self.teams and (team - self.teams) % 500 == 0 and (team - self.teams) // 500 < 32:
                mask |= 1 << ((team - self.teams) // 500)
            if word & 0x80000000:
                for i in range(32):
                    if mask >> i & 1:
                        load[i] += 1
                mask = 0
        return load, named

    def board_names(self):
        m, clubs, players = self.m, set(), set()
        for s in range(15):
            rec = BOARD + RECORD * s
            kind = m.get(rec)
            if not kind:
                continue
            players |= {m.get(rec + o) for o in (0xC, 0x10, 0x14, 0x24, 0x28, 0x2C)}
            if kind > 1:
                clubs |= {m.get(rec + 8), m.get(rec + 0x20)}
        return clubs, players

    def pool(self, p):
        pos = self.b(p + 0x35)
        return _tn().POOL[pos] if pos < 17 else None

    def seated(self, i, p, tr4=True):
        tn, ros = _tn(), self.roster(i)
        pool = self.pool(p)
        if pool is None or not tn.present(self.rec(p)):
            return False
        mine = ros.index(p)
        before = sum(1 for j, o in enumerate(ros) if o != p and self.pool(o) == pool and tn.present(self.rec(o))
                     and (tn.row(self.rec(o)) < tn.row(self.rec(p))
                          or (tn.row(self.rec(o)) == tn.row(self.rec(p)) and j < mine)))
        return before < seats_of(pool, tr4)

    def scan(self, i, tr8=True):
        """(weak per pool, present per pool, best, healthy quarterbacks, need-seat ratings per pool, WR3) as the page's
        scan(); the need-seat ratings are the first NEED_SEATS present men by row, an empty seat 0. TR8: a man out 1 or
        2 weeks (status bits or not) is not seated by row; each of the pool's two best such men, best first, takes the
        weakest need seat he outrates. WR3 is the third present WR by row among the others (0: none; TR1 C)."""
        tn = _tn()
        weak, present, best, qbs, hurt = [0] * 17, [0] * 17, 0, 0, [[] for _ in range(17)]
        lists = [[] for _ in range(17)]
        for o in self.roster(i):
            pool = self.pool(o)
            if pool is None:
                continue
            rec = self.rec(o)
            r = self.rating(o)
            best = max(best, r)
            if pool == 0 and tn.healthy(rec):
                qbs += 1
            if tn.present(rec):
                present[pool] += 1
            if tr8 and 1 <= struct.unpack_from("<I", rec, 0x20)[0] >> 22 & 255 <= tn.PRESENT_WEEKS:
                hurt[pool].append(r)
                continue
            if tn.present(rec):
                lists[pool].append((tn.row(rec), r))
        need = [[] for _ in range(17)]
        for p in range(17):
            seats = tn.NEED_SEATS[p]
            men = sorted(lists[p], key=lambda t: t[0])[:4]          # stable: ties keep list order, as the page
            s0, s1 = ([r for _row, r in men] + [0, 0])[:2]
            for v in sorted(hurt[p], reverse=True)[:2]:
                if seats > 1 and s1 < s0:
                    s1 = max(s1, v)
                else:
                    s0 = max(s0, v)
            need[p] = [s0, s1][:seats]
            weak[p] = min(need[p]) if seats else 0
            if p == 3:
                wr3 = men[2][1] if len(men) > 2 else 0
        return weak, present, best, qbs, need, wr3

    def age(self, p):
        """TR10: his age as the page reads it: (the base season, the 2026 rules' immediate at 0x247AC7, + the year index
        - his two-digit birth year at +0x18 bits 21..27) % 100."""
        m = self.m
        return (m.get(0x247AC7) + m.get(YEAR) - (m.get(p + 0x18) >> 21 & 127)) % 100

    def price(self, p, r, q, stage, floor=True):
        """The ruled round: the ladder (q75+ 3rd, q50+ 4th, q25+ 5th, else 6th; one later for 9+ years pro, one contract
        year left, the preseason; never past the 7th), then TR10: under 30 and in his pool's top tenth of every man on a
        club's list (strictly below him at least 9 in 10), never worse than a 3rd."""
        rec = self.rec(p)
        ruled = 3 if r >= q[2] else 4 if r >= q[1] else 5 if r >= q[0] else 6
        ruled = min(ruled + ((rec[0x25] & 31) >= 9) + ((rec[0x24] & 15) == 1) + (stage == 7), 7)
        if floor and ruled > 3 and self.age(p) < 30:
            men = [o for i in range(32) for o in self.roster(i) if o and self.pool(o) == self.pool(p)]
            if 10 * sum(1 for o in men if self.rating(o) < r) >= 9 * len(men):
                ruled = 3
        return ruled

    def release_of(self, i, pool, ledger_players, board_players, tr15=True):
        """M3's man (see trades.c release_of); `tr15=False`: the rule before TR15 (the lowest 0x246D80(p, 1), which
        discounts an injured man, and no exception for a man out 1 or 2 weeks)."""
        tn, ros = _tn(), self.roster(i)
        counts = {}
        for o in ros:
            counts[self.pool(o)] = counts.get(self.pool(o), 0) + 1
        for tier in range(3):
            best = None
            for p in ros:
                at = self.pool(p)
                if at is None or at <= 2:
                    continue
                count = counts[at] + (at == pool)
                limit = (CUT_MAX, CUT_KEEP, tn.CUT_MIN)[tier][at]
                weeks = struct.unpack_from("<I", self.rec(p), 0x20)[0] >> 22 & 255
                if count <= limit or self.b(p + 0x53) & 1 or (tr15 and 1 <= weeks <= tn.PRESENT_WEEKS) \
                        or self.seated(i, p) or p in board_players or p in ledger_players:     # TR11, TR15
                    continue
                length = self.b(p + 0x27) & 15
                small = self.h(p + 0xA) <= 60 * (length or 1)
                key = (not small, self.rating(p) if tr15 else self.rating1(p))
                if best is None or key < best[0]:
                    best = (key, p)
            if best:
                return best[1]
        return None


def offer_of(x, s, stage, pool, floor, above, room, q, club, rebuild_ok, board_players, tr1, ledger_players,
             off=frozenset()):
    """The design's man from seller s, or None; returns (player, rating, rebuild sale). `off`: guards left out (the
    mutation tests' positive controls): "best" (his club's best player), "q90", "tr4" (the package seats)."""
    tn = _tn()
    ros = x.roster(s)
    count = sum(1 for p in ros if x.pool(p) == pool)
    top = max([x.rating(p) for p in ros if x.pool(p) == pool] or [0])
    if count < tn.CUT_MIN[pool] + 1 or club["present"][pool] < seats_of(pool, "tr4" not in off) + 1:
        return None
    margin = 2 * ((885 + 45 * min(x.m.get(YEAR), 4) + 3) // 4)
    out, best_r = None, above
    for p in ros:
        if x.pool(p) != pool:
            continue
        rec = x.rec(p)
        pro, left, length = rec[0x25] & 31, rec[0x24] & 15, rec[0x27] & 15
        if not tn.healthy(rec) or pro < 2 or not left:
            continue
        if stage == 7 and x.m.get(YEAR) and left == length > 1:     # b81 #46b: the first year of a 2+ year deal
            continue
        r = x.rating(p)
        if rec[0x53] & 1 or ("best" not in off and r >= club["best"]) or (tn.PREMIUM[pool] and r >= top) \
                or ("q90" not in off and r >= q[3]) or (pro <= tn.YOUNG_YEARS and r > q[1]):
            continue
        sale_rebuild = x.seated(s, p, "tr4" not in off)
        if sale_rebuild and (not rebuild_ok or (pro < 8 and not (tr1 and pool == 3 and r < q[2]))):   # TR1 A: WR < q75
            continue
        if not sale_rebuild and r > club["weak"][pool]:            # code review S1: a buried starter
            continue
        if r < floor or r <= best_r:
            continue
        if room - x.charge_after(p) < margin:
            continue
        if p in board_players or p in ledger_players:
            continue
        out, best_r = (p, r, sale_rebuild), r
    return out


def model(x, stage, rows, *, round2=0, rebuild_bit=True, p8=1_000_000, p7=1_000_000, tr8=True, tr1=True, tr9=True,
          tr10=True, off=frozenset()):
    """Every buyer's package in the page's order that the draw lets through: [(buyer, seller, player, pool, hash)].
    `rows` are the page's before-scan rows of this round: a posted or would-post row makes both clubs used. rows=None
    (the forced tests' controls, the design with a rule left out, where no page ran it): every package with a pick
    posts (the evaluator taken to accept)."""
    tn, m = _tn(), x.m
    year, week = m.get(YEAR), m.get(WEEK)
    kind = 1 if stage == 7 else 0
    rng = rng_word(m) if tr9 else 0
    load, ledger_players = x.ledger()
    board_clubs, board_players = x.board_names()
    clubs = []
    for i in range(32):
        team = x.club(i)
        weak, present, best, qbs, need, wr3 = x.scan(i, tr8)
        paid = sum(1 for r in range(1, 8) if x.b(PICKS + 32 * r + i) != i)
        c = dict(weak=weak, need=need, present=present, best=best, qbs=qbs, paid=paid, active=x.b(team + 0x11C), wr3=wr3,
                 out=bool(m.get(USER_FLAG + 4 * i)) or team in board_clubs, seller=False, rebuild=False, buyer=False,
                 used=False, w=0, l=0, t=0)
        clubs.append(c)
    q, pct = [], [[0] * 17 for _ in range(32)]
    for p in range(17):
        if not tn.NEED_SEATS[p]:
            q.append((0, 0, 0, 0))
            continue
        v = tn.league_scale(c["need"][p] for c in clubs)              # the header's scale: every need-seat starter
        n = len(v)
        q.append((v[n // 4], v[n // 2], v[3 * n // 4], v[9 * n // 10]))
        for i, c in enumerate(clubs):
            pct[i][p] = tn.percentile(v, c["weak"][p])
    third = sorted(c["wr3"] for c in clubs if c["wr3"])                    # TR1 C: the league median of WR3s
    wr3_median = third[len(third) // 2] if third and tr1 else q[3][0]
    for i, c in enumerate(clubs):
        if c["out"]:
            continue
        if load[i] >= 3:
            c["out"] = True
            continue
        if stage == 8:
            c["w"], c["l"], c["t"] = x.record(i)
        if c["active"] >= 51:
            c["seller"] = True
            c["rebuild"] = stage == 8 and rebuild_bit and c["w"] + c["l"] + c["t"] >= 4 and c["l"] >= c["w"] + 3
        if (stage == 8 and c["w"] + 1 < c["l"]) or c["paid"] >= 3 or c["qbs"] < 2:
            continue
        c["buyer"] = True
    threshold = p8 // 4 * WEEK_WEIGHT[min(week, 8)] if stage == 8 else p7
    start = fmix((year * 131 + week * 7 + stage + round2 * 977) & 0xFFFFFFFF) % 32
    packages, by_buyer = [], {r["buyer"]: r for r in rows or ()}
    for k in range(32):
        b = (start + k) % 32
        c = clubs[b]
        if not c["buyer"] or c["used"]:
            continue
        room = (m.get(CAP) - m.get(x.club(b) + 0x124)) & 0xFFFFFFFF
        room = room - (1 << 32) if room >= 1 << 31 else room
        tried, choice, top = set(), None, 0
        for _n in range(3):
            if choice:
                break
            need, low, depth = None, 256, False
            for p in range(1, 17):
                thin = stage == 7 and tn.NEED_SEATS[p] and c["present"][p] < tn.SEATS[p] + 1
                if not tn.NEED_SEATS[p] or p in tried or not POOL_WEIGHT[kind][p]:
                    continue
                if (pct[b][p] < 64 or thin) and pct[b][p] < low:
                    need, low, depth = p, pct[b][p], pct[b][p] >= 64
            if need is None:
                break
            tried.add(need)
            base = wr3_median if need == 3 else q[need][0]               # TR1 C
            floor = max(base - 8, 0) if depth else max(c["weak"][need] + 3, base)
            for s in range(32):
                sc = clubs[s]
                if s == b or not sc["seller"] or sc["used"] or sc["out"]:
                    continue
                got = offer_of(x, s, stage, need, floor, top, room, q[need], sc, sc["rebuild"], board_players, tr1,
                               ledger_players, off)
                if got:
                    choice, top = (s, got[0], need), got[1]
        if not choice:
            continue
        s, p, pool = choice
        r = x.rating(p)
        ruled = x.price(p, r, q[pool], stage, tr10)
        has_pick = any(x.b(PICKS + 32 * rnd + b) == b for rnd in (ruled, ruled - 1) if rnd >= 2)
        h = draw([9, b, pool, year, stage, week, (p - x.table) // 0x54, c["w"], c["l"]], rng)
        if has_pick and h >= threshold // 16 * POOL_WEIGHT[kind][pool]:
            continue                                                    # KEPT: counted only, no row
        packages.append((b, s, p, pool, h))
        row = by_buyer.get(b)
        if (row is not None and row["result"] in (1, 2)) or (rows is None and has_pick):
            c["used"] = clubs[s]["used"] = True
    return packages, q


@unittest.skipUnless(HAVE_UC, "Unicorn is required")
class CpuTradesImage(unittest.TestCase):
    PLACES = tuple(range(0, 32, 4))         # some clubs with a vacancy, the rest at 53 (they release a man: M3)

    def fresh(self):
        x = Image()
        x.m.put(WEEK, 8)                    # the last open week (weight 24: a weight-3 pool or more always posts at 1,000,000)
        x.open_places(self.PLACES)
        return x

    def setUp(self):
        self.x = self.fresh()
        m = self.x.m
        self.assertEqual(m.get(STAGE), 8)
        self.assertEqual(self.x.b(DEADLINE_BYTE), 9)
        self.assertGreaterEqual(m.get(YEAR), 1)

    def rows(self, after=False, page=None):
        events = _code().events(page or self.x.page())
        return [e for e in events if bool(e["flags"] & 0x40) == after]

    def counters(self, page=None):
        return _code().counters(page or self.x.page())

    def test_packages_follow_the_design_and_every_executed_trade_keeps_the_rules(self):
        x, m = self.x, self.x.m
        tn = _tn()
        x.install(7)
        before = {i: x.roster(i) for i in range(32)}
        records = {p: x.rec(p) for i in range(32) for p in before[i]}
        twin = self.fresh()
        x.run()
        rows, after = self.rows(), self.rows(after=True)
        self.assertTrue(rows, "no buyer found a package on this image")
        first = [r for r in rows if not r["flags"] & 8]
        packages, q = model(twin, 8, first)
        self.assertEqual([(r["buyer"], r["seller"], r["player"], r["position"]) for r in first],
                         [(b, s, (p - x.table) // 0x54, pool) for b, s, p, pool, _h in packages])
        for r in first:                                  # code review S1: never a man above a need-seat starter
            if r["result"] in (1, 2) and not r["flags"] & 1:
                self.assertLessEqual(r["rating"], twin.scan(r["seller"])[0][r["position"]], r)
        executed = [r for r in after if r["result"] == 1]
        self.assertTrue(executed, "nothing was executed")
        for r in executed:
            p = x.table + 0x54 * r["player"]
            rec = records[p]
            buyer, seller = r["buyer"], r["seller"]
            self.assertIn(p, x.roster(buyer))
            self.assertNotIn(p, x.roster(seller))
            self.assertEqual(m.get(USER_FLAG + 4 * buyer) | m.get(USER_FLAG + 4 * seller), 0)
            self.assertNotIn(rec[0x35], (0, 1, 2))
            self.assertGreaterEqual(rec[0x25] & 31, 2)
            self.assertFalse(rec[0x53] & 1)
            self.assertTrue(tn.healthy(rec))
            self.assertLessEqual(len(x.roster(buyer)), 53)
            self.assertGreaterEqual(len(x.roster(seller)), 50)
            pool = tn.POOL[rec[0x35]]
            present = [o for o in x.roster(seller) if x.pool(o) == pool and tn.present(x.rec(o))]
            self.assertGreaterEqual(len(present), tn.SEATS[pool])
            self.assertGreaterEqual(sum(1 for o in x.roster(seller) if x.pool(o) == pool), tn.CUT_MIN[pool])
            # S8: nothing else moved at either club in this call (one trade per club per call, a native swap included)
            self.assertEqual(set(x.roster(buyer)) - set(before[buyer]), {p})
            self.assertLessEqual(len(set(before[buyer]) - set(x.roster(buyer))), 1)
            self.assertEqual((set(before[seller]) - set(x.roster(seller)), set(x.roster(seller)) - set(before[seller])),
                             ({p}, set()))
            self.assertEqual(x.pick_owner(r["word"]), seller)
            self.assertNotEqual(r["word"] & 0x3F, 1)                          # never a 1st (N3)
            self.assertLessEqual(m.get(x.club(buyer) + 0x124), m.get(CAP))    # M1: never over the cap
            for club in (buyer, seller):                                       # S9: rows 0..n-1 at the pool, no gap
                was = sorted(tn.row(records[o]) for o in before[club] if o != p and tn.POOL[records[o][0x35]] == pool)
                if club == seller:
                    was = sorted(tn.row(records[o]) for o in before[club] if tn.POOL[records[o][0x35]] == pool)
                if was != [min(k, 7) for k in range(len(was))]:
                    continue                                                   # the chart had a gap already
                rows_now = sorted(tn.row(x.rec(o)) for o in x.roster(club) if x.pool(o) == pool)
                self.assertEqual(rows_now, [min(k, 7) for k in range(len(rows_now))], (club, rows_now))
            gone = [o for o in before[buyer] if o not in x.roster(buyer)]
            for o in gone:                                                     # M3: the released man
                self.assertNotIn(records[o][0x35], (0, 1, 2))
                self.assertFalse(twin.seated(buyer, o), (buyer, (o - x.table) // 0x54))    # never a seated starter
            pre = next((e for e in first if e["player"] == r["player"] and e["buyer"] == buyer), None)
            if pre is not None and pre["flags"] & 2:           # M3's choice: tiers, small deals first, the lowest
                _load, ledger_players = twin.ledger()
                _clubs, board_players = twin.board_names()
                self.assertEqual(gone, [twin.release_of(buyer, pool, ledger_players, board_players)], r)
                vpool = tn.POOL[records[o][0x35]]                              # S9: his pool's rows closed up too
                was = sorted(tn.row(records[k]) for k in before[buyer] if tn.POOL[records[k][0x35]] == vpool)
                if was == [min(k, 7) for k in range(len(was))]:
                    rows_now = sorted(tn.row(x.rec(k)) for k in x.roster(buyer) if x.pool(k) == vpool)
                    self.assertEqual(rows_now, [min(k, 7) for k in range(len(rows_now))], (buyer, vpool, rows_now))
        clubs = [k for r in executed for k in (r["buyer"], r["seller"])]
        self.assertEqual(len(clubs), len(set(clubs)), "a club in two of our trades in one call")
        ours = {x.table + 0x54 * r["player"] for r in rows}
        for rec in x.board():
            kind, player = struct.unpack_from("<I", rec, 0)[0], struct.unpack_from("<I", rec, 0xC)[0]
            self.assertFalse(kind == 2 and player in ours)
        c = self.counters()
        self.assertEqual(c["posted"], c["executed"] + c["cancelled"] + c["gone"])
        self.assertEqual(c["stories_forced"], c["executed"])                  # S7: every executed trade of ours

    def test_each_make_room_release_runs_the_board_pruner_right_after(self):
        """The native release (0x2BD900) never touches the trade board; the economy lane found offers naming a released
        man that outlived his signing elsewhere. Our make-room release calls the board's own pruner 0x2BB9A0 right
        after it (before anything can sign him): one pruner call from our page per release, each straight after it."""
        x, m = self.x, self.x.m
        x.install(7)
        calls = []
        last_release = []
        hook = lambda pc, tag: (lambda uc, address, size, user: calls.append((tag, m.get(m.reg("ESP")))))
        m.uc.hook_add(m.u.UC_HOOK_CODE, hook(0, "prune"), begin=0x2BB9A0, end=0x2BB9A0)
        m.uc.hook_add(m.u.UC_HOOK_CODE, hook(0, "release"), begin=0x2BD900, end=0x2BD900)
        x.run()
        ours = [(tag, back) for tag, back in calls if VA <= back < VA + _code().CODE_BYTES]
        releases = self.counters()["releases"]
        self.assertGreater(releases, 0)
        self.assertEqual([tag for tag, _b in ours], ["release", "prune"] * releases)
        del last_release

    def test_the_post_trade_charge_is_what_the_buyer_pays(self):
        """M1: the buyer's payroll rises by the predicted charge (0x2BB360's contract) for every executed trade."""
        x, m = self.x, self.x.m
        x.install(7)
        twin = self.fresh()
        payroll = {i: m.get(x.club(i) + 0x124) for i in range(32)}
        rosters = {i: set(x.roster(i)) for i in range(32)}
        predicted = {}
        x.run()
        for r in self.rows(after=True):
            if r["result"] != 1:
                continue
            p = twin.table + 0x54 * r["player"]
            if set(x.roster(r["buyer"])) == rosters[r["buyer"]] | {p}:      # nothing else moved (a release, a native trade)
                predicted[r["buyer"]] = twin.charge_after(p)
        self.assertTrue(predicted)
        for buyer, charge in predicted.items():
            self.assertEqual(m.get(x.club(buyer) + 0x124) - payroll[buyer], charge, buyer)

    def test_the_cap_test_charges_the_contract_the_trade_writes(self):
        """M1: a buyer whose room covers this season's salary but not the contract the executor writes (owed bonus folded
        in) does not get the man; the model with the same payroll agrees."""
        x = self.x
        x.install(7)
        twin = self.fresh()
        x.run()
        found = None
        for r in [r for r in self.rows() if r["result"] == 1 and not r["flags"] & 8]:
            p = twin.table + 0x54 * r["player"]
            fold, base = twin.charge_after(p), twin.m.call(0xE6380, ecx=p, budget=2_000_000)
            if fold > base:
                found = r, fold, base
                break
        if found is None:
            self.skipTest("no man posted on this image has an owed bonus to fold")
        r, fold, base = found
        y, z = self.fresh(), self.fresh()
        margin = 2 * ((885 + 45 * min(y.m.get(YEAR), 4) + 3) // 4)
        for image in (y, z):
            image.m.put(image.club(r["buyer"]) + 0x124, image.m.get(CAP) - (fold + margin - 1))
        y.install(7)
        y.run()
        first = [e for e in _code().events(y.page()) if not e["flags"] & 0x48]
        self.assertNotIn((r["buyer"], r["player"]), [(e["buyer"], e["player"]) for e in first if e["result"] in (1, 2)])
        packages, _q = model(z, 8, first)
        self.assertEqual([(e["buyer"], e["player"]) for e in first],
                         [(b, (p - z.table) // 0x54) for b, _s, p, _pool, _h in packages])

    def test_prices_follow_the_ladder_and_picks_were_the_buyers(self):
        x = self.x
        owner_before = {rnd | s << 6: x.pick_owner(rnd | s << 6) for rnd in range(1, 8) for s in range(32)}
        twin = self.fresh()
        x.install(7)
        x.run()
        _packages, q = model(twin, 8, [r for r in self.rows() if not r["flags"] & 8])
        seen = 0
        for r in self.rows():
            if r["result"] == 3:
                continue
            seen += 1
            ruled = twin.price(x.table + 0x54 * r["player"], r["rating"], q[r["position"]], 8)    # with TR10's floor
            own = lambda rnd: owner_before[rnd | r["buyer"] << 6] == r["buyer"]
            expected = ruled if own(ruled) else ruled - 1                       # the ruled round, else one earlier
            self.assertEqual(r["word"] & 0x3F, expected, (r, ruled))
            self.assertTrue(own(expected))
            self.assertGreaterEqual(r["word"] & 0x3F, 2)
            self.assertEqual(r["word"] >> 6 & 0x3F, r["buyer"])               # its own pick
            self.assertEqual(owner_before[r["word"]], r["buyer"])
            self.assertEqual(r["word"] >> 12, 0)
        self.assertTrue(seen)

    def test_a_club_a_person_manages_is_never_a_buyer_or_a_seller(self):
        x, m = self.x, self.x.m
        x.install(7)
        x.run()
        first = [(r["buyer"], r["seller"]) for r in self.rows(after=True) if r["result"] == 1]
        self.assertTrue(first)
        self.x = y = self.fresh()
        managed = {c for pair in first for c in pair}
        for c in managed:
            y.m.put(USER_FLAG + 4 * c, 1)
        y.install(7)
        y.run()
        for r in _code().events(y.page()):
            self.assertNotIn(r["buyer"], managed)
            self.assertNotIn(r["seller"], managed)

    def test_nothing_at_or_after_the_deadline_week_or_in_the_playoffs_or_with_the_bit_off(self):
        x, m = self.x, self.x.m
        x.install(7)
        m.put(WEEK, 9)
        x.run()
        self.assertEqual((self.counters()["past_deadline"], self.counters()["rounds"]), (1, 0))
        m.put(WEEK, 8)
        x.install(2 | 4)
        x.run()
        self.assertEqual((self.counters()["inactive"], self.counters()["rounds"]), (1, 0))
        x.install(7)
        m.put(STAGE, 9)
        x.run()
        self.assertEqual((self.counters()["inactive"], self.counters()["rounds"]), (1, 0))
        self.assertEqual(_code().events(x.page()), [])

    def test_no_trades_in_the_opening_preseason_of_a_new_franchise(self):
        """S10: stage 7 of year index 0 posts nothing (the opening rosters stay the real ones)."""
        x, m = self.x, self.x.m
        m.put(STAGE, 7)
        m.put(YEAR, 0)
        x.install(7)
        x.run()
        self.assertEqual((self.counters()["opening_preseason"], self.counters()["rounds"]), (1, 0))

    def test_preseason_posts_with_bit_2_depth_deals_and_obeys_the_camp_limits(self):
        x, m = self.x, self.x.m
        m.put(STAGE, 7)
        x.install(1 | 4)
        x.run()
        self.assertEqual(self.counters()["inactive"], 1)
        self.x = y = self.fresh()
        y.m.put(STAGE, 7)
        twin = self.fresh()
        twin.m.put(STAGE, 7)
        y.install(2)
        y.run()
        rows = [r for r in _code().events(y.page()) if not r["flags"] & 0x40]
        self.assertTrue(rows)
        self.assertTrue(all(r["stage"] == 7 and not r["flags"] & 1 for r in rows))   # no rebuild sales in stage 7
        first = [r for r in rows if not r["flags"] & 8]
        packages, _q = model(twin, 7, first)
        self.assertEqual([(r["buyer"], r["seller"], r["player"]) for r in first],
                         [(b, s, (p - y.table) // 0x54) for b, s, p, _pool, _h in packages])

    def test_a_one_year_veteran_sells_in_the_preseason_and_a_new_multi_year_deal_does_not(self):
        """b81 #46b (the combined judge's RR5: preseason trades 9.11 an offseason against 14-28). Economy revision 10 signs
        61% of veterans to one-year deals, and a one-year deal reads "first contract year" for its whole term, so the old
        test froze most of the preseason supply. Now only the first year of a deal of 2+ years is "just signed". Every
        veteran of the image on a one-year deal (1 of 1): preseason packages post, as the design's model finds them; every
        veteran in the first year of a two-year deal (2 of 2): nothing posts and the contract test refuses them. On
        6e37263e1 the one-year league posts nothing either."""
        def league(length):
            y = self.fresh()
            y.m.put(STAGE, 7)
            for i in range(32):
                for p in y.roster(i):
                    raw = bytearray(y.rec(p))
                    if raw[0x25] & 31 >= 2:
                        raw[0x24] = (raw[0x24] & 0xF0) | length
                        raw[0x27] = (raw[0x27] & 0xF0) | length
                        y.m.uc.mem_write(p, bytes(raw))
            return y
        one, twin = league(1), league(1)
        one.install(2)
        one.run()
        rows = [r for r in _code().events(one.page()) if not r["flags"] & 0x40]
        first = [r for r in rows if not r["flags"] & 8]
        self.assertTrue(first)
        packages, _q = model(twin, 7, first)
        self.assertEqual([(r["buyer"], r["seller"], r["player"]) for r in first],
                         [(b, s, (p - one.table) // 0x54) for b, s, p, _pool, _h in packages])
        self.assertTrue(all(one.b(one.table + 0x54 * r["player"] + 0x27) & 15 == 1 for r in first))
        self.assertGreater(self.counters(one.page())["posted"], 0)
        two = league(2)
        two.install(2)
        two.run()
        counted = self.counters(two.page())
        self.assertEqual(counted["posted"], 0)
        self.assertGreater(counted["rej_contract"], 0)

    def test_a_sale_from_a_full_chart_fills_row_6_from_the_overflow(self):
        """S9 with men sharing the overflow row 7 (a deep pool, or a camp roster): closing the seller's gap empties row
        6; the best of the overflow men takes it, so the rows stay 0..6 then 7 (P1 2027: TT.rows at a camp DT sale)."""
        tn = _tn()
        x = self.fresh()
        x.install(7)
        x.run()
        sales = [r for r in self.rows(page=x.page()) if r["result"] == 1 and not r["flags"] & 8]
        self.assertTrue(sales)
        sale = sales[0]
        y = self.fresh()
        p = y.table + 0x54 * sale["player"]
        code = y.b(p + 0x35)
        mates = [o for o in y.roster(sale["seller"]) if y.pool(o) == sale["position"]]
        # deepen the pool to 9: the seller's last-row men of its deepest other pools play this position (rated low)
        others = sorted((o for o in y.roster(sale["seller"]) if y.pool(o) not in (None, 0, 1, 2, sale["position"])),
                        key=lambda o: -_tn().row(y.rec(o)))
        for o in others[:max(0, 9 - len(mates))]:
            y.m.uc.mem_write(o + 0x35, bytes([code]))
            mates.append(o)
        old = {o: tn.row(y.rec(o)) for o in mates}
        order = sorted(mates, key=lambda o: (old[o], mates.index(o)))
        order.remove(p)
        order.insert(min(old[p], 6), p)                              # his own row (below 7), the rest 0..6 then 7
        for k, o in enumerate(order):
            word = y.h(o + 0x28)
            y.m.uc.mem_write(o + 0x28, struct.pack("<H", (word & ~0x1C00) | min(k, 7) << 10))
        y.install(7)
        y.run()
        if sale["player"] not in [r["player"] for r in _code().events(y.page()) if r["flags"] & 0x40 and r["result"] == 1]:
            self.skipTest("the edited chart changed the decision")
        rows = sorted(tn.row(y.rec(o)) for o in y.roster(sale["seller"]) if y.pool(o) == sale["position"])
        self.assertEqual(rows, [min(k, 7) for k in range(len(rows))])

    def test_shadow_writes_nothing_and_decides_the_same(self):
        x, m = self.x, self.x.m
        x.install(7, shadow=True)
        rosters = {i: x.roster(i) for i in range(32)}
        x.run()
        shadow_rows = [(r["buyer"], r["seller"], r["player"], r["word"]) for r in self.rows()]
        self.assertTrue(shadow_rows)
        self.assertTrue(any(r["result"] == 2 for r in self.rows()))
        self.assertFalse(any(r["result"] in (1, 4) for r in self.rows()))
        self.assertEqual((self.counters()["posted"], self.counters()["releases"]), (0, 0))
        control = self.fresh()                                            # the same call with the retail sites
        control.run()
        self.assertEqual({i: x.roster(i) for i in range(32)}, {i: control.roster(i) for i in range(32)})
        self.assertEqual({p: x.rec(p) for i in range(32) for p in x.roster(i)},
                         {p: control.rec(p) for i in range(32) for p in control.roster(i)})
        self.assertEqual(bytes(x.m.uc.mem_read(PICKS, 448)), bytes(control.m.uc.mem_read(PICKS, 448)))
        self.assertEqual(bytes(x.m.uc.mem_read(LEDGER - 4, 4 + 600 * 12)), bytes(control.m.uc.mem_read(LEDGER - 4, 4 + 600 * 12)))
        del rosters
        y = self.fresh()
        y.install(7)
        y.run()
        acting = [(r["buyer"], r["seller"], r["player"], r["word"])
                  for r in _code().events(y.page()) if not r["flags"] & 0x48]
        self.assertEqual(shadow_rows[0], acting[0])                       # the same first decision

    def test_the_same_state_gives_the_same_trades(self):
        x = self.x
        x.install(7)
        x.run()
        first = _code().events(x.page())
        y = self.fresh()
        y.install(7)
        y.run()
        self.assertEqual(first, _code().events(y.page()))

    def test_a_club_in_three_trade_groups_of_the_ledger_is_out(self):
        x, m = self.x, self.x.m
        x.install(7)
        x.run()
        executed = [r for r in self.rows(after=True) if r["result"] == 1]
        self.assertTrue(executed)
        busy = executed[0]["buyer"]
        y = self.fresh()
        cursor = y.m.get(LEDGER_CURSOR)
        team = y.club(busy)
        for k in range(3):
            at = LEDGER + 12 * ((cursor + k) % 600)
            y.m.put(at, 7 | 0x80000000)
            y.m.put(at + 4, 0)
            y.m.put(at + 8, team)
        y.m.put(LEDGER_CURSOR, (cursor + 3) % 600)
        y.install(7)
        y.run()
        self.assertTrue(all(busy not in (r["buyer"], r["seller"]) for r in _code().events(y.page())))
        self.assertGreaterEqual(_code().counters(y.page())["out_load"], 1)

    # ---- b81 trades-ledger: three trade groups per club per phase (the page's phase record) ---------------------------
    PHASE_AT = 0x1D60                         # the record's offset (code.PHASE); written there on every page revision

    def phase_record(self, x, groups):
        """Write the page's phase record as the season would have left it: this phase, counted up to the current
        ledger cursor, these group counts per club."""
        m, at = x.m, getattr(_code(), "STATE_VA", VA) + getattr(_code(), "PHASE", self.PHASE_AT)
        cursor = m.get(LEDGER_CURSOR)
        last = LEDGER + 12 * ((cursor or 600) - 1)
        key = ((m.get(YEAR) << 4) | m.get(STAGE)) + 1
        m.uc.mem_write(at, struct.pack("<4I", key, cursor, m.get(last), m.get(last + 4)) + bytes(groups))

    def busy_club(self):
        """A club that buys on this image (the first executed trade's buyer), and a fresh image."""
        x = self.x
        x.install(7)
        x.run()
        executed = [r for r in self.rows(after=True) if r["result"] == 1]
        self.assertTrue(executed)
        return executed[0]["buyer"], executed[0]["seller"]

    def test_a_club_with_three_trade_groups_this_phase_is_out_though_the_ledger_lost_them(self):
        """R4 for the whole phase (b81 trades-ledger): the club's three groups of this phase are no longer in the
        600-row ledger (as at b81 volume after about six in-season weeks), but the phase record has them. Fails on
        cb688cea9: the page read only the ledger, so the club traded."""
        buyer, seller = self.busy_club()
        for club in (buyer, seller):
            y = self.fresh()
            y.install(7)
            groups = [0] * 32
            groups[club] = 3
            self.phase_record(y, groups)
            self.assertLess(y.ledger()[0][club], 3)
            y.run()
            self.assertTrue(all(club not in (r["buyer"], r["seller"]) for r in _code().events(y.page())), club)
            self.assertGreaterEqual(_code().counters(y.page()).get("out_phase", 0), 1)
            self.assertEqual(_code().counters(y.page())["out_load"], _code().counters(self.x.page())["out_load"])
        z = self.fresh()                          # two groups this phase: still a buyer
        z.install(7)
        groups = [0] * 32
        groups[buyer] = 2
        self.phase_record(z, groups)
        z.run()
        self.assertIn(buyer, [r["buyer"] for r in _code().events(z.page())])

    @staticmethod
    def groups_between(x, frm, to):
        """The design's count: trade groups per club in the ledger rows frm..to (each club once a group)."""
        groups, mask, k = [0] * 32, set(), frm
        while k != to:
            at = LEDGER + 12 * k
            word, team = x.m.get(at), x.m.get(at + 8)
            k = (k + 1) % 600
            if word & 31 != 7:
                mask = set()
                continue
            if team >= x.teams and (team - x.teams) % 500 == 0 and (team - x.teams) // 500 < 32:
                mask.add((team - x.teams) // 500)
            if word & 0x80000000:
                for c in mask:
                    groups[c] += 1
                mask = set()
        return groups

    def test_the_phase_record_counts_every_group_once_and_resets_on_a_new_phase_or_a_load(self):
        code = _code()
        x = self.fresh()
        x.m.put(STAGE, 7)                         # a preseason call with stage bit 1 only: the page counts, posts nothing
        x.install(1)
        c0 = x.m.get(LEDGER_CURSOR)
        x.run()
        rec = code.phase(x.page())
        self.assertEqual((rec["phase"], rec["seen"], sum(rec["groups"])), ((x.m.get(YEAR), 7), c0, 0))
        cursor = x.m.get(LEDGER_CURSOR)           # two groups of club 3 (one with club 9), a release, one of club 9
        rows = [(7, 3), (7 | 0x80000000, 9), (8 | 0x80000000, 3), (7 | 0x80000000, 3), (7 | 0x80000000, 9)]
        for k, (word, club) in enumerate(rows):
            at = LEDGER + 12 * ((cursor + k) % 600)
            x.m.put(at, word)
            x.m.put(at + 4, 0)
            x.m.put(at + 8, x.club(club))
        c1 = (cursor + len(rows)) % 600
        x.m.put(LEDGER_CURSOR, c1)
        x.run()
        groups = code.phase(x.page())["groups"]
        self.assertEqual(groups, self.groups_between(x, c0, c1))
        self.assertGreaterEqual((groups[3], groups[9]), (2, 2))
        c2 = x.m.get(LEDGER_CURSOR)
        x.run()                                   # every row once: only the rows since the last entry are added
        self.assertEqual(code.phase(x.page())["groups"], self.groups_between(x, c0, c2))
        last = LEDGER + 12 * ((code.phase(x.page())["seen"] or 600) - 1)
        x.m.put(last + 4, x.m.get(last + 4) ^ 1)  # the last counted row is not where it was: a save was loaded
        x.run()
        self.assertEqual(sum(code.phase(x.page())["groups"]), 0)
        x.m.put(STAGE, 8)                         # a new phase
        x.run()
        rec = code.phase(x.page())
        self.assertEqual((rec["phase"], sum(rec["groups"])), ((x.m.get(YEAR), 8), 0))

    def test_only_a_clubs_exact_address_keeps_it_out_of_round_two(self):
        """TR13 (code review N7): a kind-7 row the pending scan writes with a pointer that is not a club's address no
        longer marks club (offset / 500) % 32 out of round two. The same call twice: the scan writes one row, a non-trade
        row (kind 0) in the control and a trade row whose club pointer is 32 + c clubs on in the other, c a club the
        control's mask does not hold: both masks are the same. Fails on cb688cea9 (club c marked)."""
        code = _code()

        def run(kind, club):
            z = self.fresh()
            z.install(7)

            def scan_writes_a_row(*_args):
                m = z.m
                cursor = m.get(LEDGER_CURSOR)
                at = LEDGER + 12 * cursor
                m.put(at, kind | 0x80000000)
                m.put(at + 4, 0)
                m.put(at + 8, z.teams + 500 * club if club is not None else 0)
                m.put(LEDGER_CURSOR, (cursor + 1) % 600)
            handle = z.m.uc.hook_add(z.m.u.UC_HOOK_CODE, scan_writes_a_row, begin=code.PENDING_SCAN,
                                     end=code.PENDING_SCAN)
            z.run()
            z.m.uc.hook_del(handle)
            return struct.unpack_from("<I", z.page(), code.ROUND_MASK)[0]
        control = run(0, None)
        c = next(k for k in range(32) if not control >> k & 1)
        self.assertEqual(hex(run(7, 32 + c)), hex(control), c)

    def test_a_call_past_the_ring_drops_rows_and_never_writes_outside_the_ring(self):
        """trades-ledger: a call logs at most RING_COUNT rows; the rest are counted (events_dropped), never written,
        and nothing outside the ring and the page's own words changes. Forced here: the call has used the ring up when
        the pending scan starts, so its after-rows must be dropped."""
        code = _code()
        x = self.fresh()
        x.install(7)
        page_before = x.page()
        code_before = bytes(x.m.uc.mem_read(VA, code.PAGE_SIZE))   # stream-yards: the code pages hold no state now
        guards = (VA + 0x2000, code.STATE_VA + 0x1000)            # after the code pages and after the state page
        for guard in guards:
            try:
                x.m.uc.mem_map(guard, 0x1000)         # a guard (the executable's pool may cover it)
            except Exception:
                pass
            x.m.uc.mem_write(guard, b"\xa5" * 0x40)
        outside = [bytes(x.m.uc.mem_read(guard, 0x40)) for guard in guards]

        def full(*_args):
            x.m.put(code.STATE_VA + code.CALL_EVENTS, code.RING_COUNT)     # stream-yards: state on its data page
        handle = x.m.uc.hook_add(x.m.u.UC_HOOK_CODE, full, begin=code.PENDING_SCAN, end=code.PENDING_SCAN)
        x.run()
        x.m.uc.hook_del(handle)
        page = x.page()
        counters = code.counters(page)
        control = self.fresh()                       # the same call with the ring free: the same decisions, all logged
        control.install(7)
        control.run()
        logged = code.counters(control.page())
        for name in ("executed", "posted", "cancelled", "gone", "releases"):
            self.assertEqual(counters[name], logged[name], name)
        self.assertGreater(counters["executed"], 0)
        self.assertGreater(counters["events_dropped"], 0)
        self.assertEqual(counters["events_logged"] + counters["events_dropped"], logged["events_logged"])
        self.assertEqual([e for e in code.events(page) if e["flags"] & 0x40], [])     # every after-row was dropped
        self.assertEqual([bytes(x.m.uc.mem_read(guard, 0x40)) for guard in guards], outside)
        self.assertEqual(bytes(x.m.uc.mem_read(VA, code.PAGE_SIZE)), code_before)          # code and settings unchanged
        self.assertEqual(page[code.RING_OFFSET + code.RING_COUNT * code.RING_EVENT.size:],
                         page_before[code.RING_OFFSET + code.RING_COUNT * code.RING_EVENT.size:])   # nothing past the ring
        self.assertEqual(struct.unpack_from("<I", page, code.CALL_EVENTS)[0], code.RING_COUNT)

    # ---- trades-ledger step 2 (TR1, TR4, TR5, TR8, TR9, TR10, TR11): helpers for forced cases ---------------------
    @staticmethod
    def out_weeks(x, p, weeks, status=True):
        """Out `weeks` weeks (injured bit; with the injury status bits if `status`), buried at row 7 behind every
        healthy man, as the native chart does after his game."""
        rec = x.rec(p)
        medical = struct.unpack_from("<I", rec, 0x20)[0] & ~(0xFF << 22) | 0x80000000 | weeks << 22
        contract = struct.unpack_from("<I", rec, 0x24)[0] & 0x8FFFFFFF | (3 << 28 if status else 0)
        word = struct.unpack_from("<H", rec, 0x28)[0] & ~0x1C00 | 7 << 10
        x.m.uc.mem_write(p + 0x20, struct.pack("<II", medical & 0xFFFFFFFF, contract))
        x.m.uc.mem_write(p + 0x28, struct.pack("<H", word))

    @staticmethod
    def only_one_at(x, pool, keep):
        """Star-tag (+0x53 bit 0) every other man at `pool` on every club's list: only `keep` can be offered there."""
        for i in range(32):
            for o in x.roster(i):
                if o and o != keep and x.pool(o) == pool:
                    x.m.uc.mem_write(o + 0x53, bytes([x.b(o + 0x53) | 1]))

    def need_at(self, x, buyer, pool):
        """Every man of the buyer at `pool` out 6 weeks (status bits): its need seats there are empty."""
        for o in x.roster(buyer):
            if o and x.pool(o) == pool:
                self.out_weeks(x, o, 6)

    @staticmethod
    def cap_room(x, buyer, room=12000):
        """At least `room` under the cap for the buyer (its payroll word +0x124 lowered), so a dear man fits (M1)."""
        cap, payroll = x.m.get(CAP), x.m.get(x.club(buyer) + 0x124)
        if cap - payroll < room:
            x.m.put(x.club(buyer) + 0x124, cap - room)

    def buyers(self, x):
        """Clubs that may buy on this image, in the page's visiting order (the first choose before anyone else can use
        their seller): no person, under 3 ledger groups, in the race, 2+ healthy quarterbacks, fewer than 3 own picks
        gone. A club at the limit releases a man first (M3) or, with nobody to release, logs its package unposted."""
        load, _named = x.ledger()
        start = fmix((x.m.get(YEAR) * 131 + x.m.get(WEEK) * 7 + 8) & 0xFFFFFFFF) % 32     # round 1's first buyer
        out = []
        for i in sorted(range(32), key=lambda b: (b - start) % 32):        # in the page's order: the first choose first
            w, l, _t = x.record(i)
            if x.m.get(USER_FLAG + 4 * i) or load[i] >= 3 or w + 1 < l or x.scan(i)[3] < 2 \
                    or sum(1 for r in range(1, 8) if x.b(PICKS + 32 * r + i) != i) >= 3:
                continue
            out.append(i)
        return out

    @staticmethod
    def needs(x, i, pool=None, empty=False):
        """Club i's season needs in the page's order (percentile, then pool), as (percentile, pool) for pools with a
        weight; `empty`: as if its need seats at `pool` were empty (need_at)."""
        tn = _tn()
        scans = [x.scan(k) for k in range(32)]
        out = []
        for p in range(1, 17):
            if not tn.NEED_SEATS[p] or not POOL_WEIGHT[0][p]:
                continue
            need = [list(sc[4][p]) for sc in scans]
            if empty and p == pool:
                need[i] = [0] * tn.NEED_SEATS[p]
            out.append((tn.percentile(tn.league_scale(need), min(need[i])), p))
        return sorted(out)

    def buyer_for(self, x, pool, club):
        """The first eligible buyer (buyers(), not `club`) whose first need, its seats at `pool` empty, is `pool`."""
        return next(b for b in self.buyers(x) if b != club and self.needs(x, b, pool, True)[0][1] == pool)

    def forced(self, pool, man, club, edit=None):
        """(page image, untouched twin, buyer): `edit(image)` on both, then `man` the only man at `pool` that can be
        offered and an eligible buyer (not his club) with empty need seats there, its first need."""
        y, twin = self.fresh(), self.fresh()
        buyer = self.buyer_for(twin, pool, club)
        for z in (y, twin):
            if edit:
                edit(z)
            self.only_one_at(z, pool, man)
            self.need_at(z, buyer, pool)
            self.cap_room(z, buyer)
        return y, twin, buyer

    @staticmethod
    def without(twin, first, man, **rule_off):
        """Does the design with a rule left out take `man`, either with this round's posts as the page made them or
        with every package posting (model rows=None)? Positive controls of the forced tests."""
        return any(any(pl == man for _b, _s, pl, _pool, _h in model(twin, 8, rows, **rule_off)[0]) for rows in (first, None))

    def page_rows(self, y):
        """Round 1's rows before the pending scan."""
        return [r for r in _code().events(y.page()) if not r["flags"] & 0x48]

    def assert_page_is_the_model(self, y, first, packages):
        self.assertEqual([(r["buyer"], r["seller"], r["player"], r["position"]) for r in first],
                         [(b, s, (p - y.table) // 0x54, pl) for b, s, p, pl, _h in packages])

    @staticmethod
    def sellable(x, i, p, q, best, pro_min=2):
        """Would the design's other guards let p go (health, years, contract, tag, best, premium top, q90, young)?"""
        tn, rec = _tn(), x.rec(p)
        pool, r, pro = x.pool(p), x.rating(p), rec[0x25] & 31
        top = max(x.rating(o) for o in x.roster(i) if x.pool(o) == pool)
        return (tn.healthy(rec) and pro >= pro_min and rec[0x24] & 15 and not rec[0x53] & 1 and r < best
                and not (tn.PREMIUM[pool] and r >= top) and r < q[pool][3] and not (pro <= tn.YOUNG_YEARS and r > q[pool][1]))

    # ---- TR8 (ruling S5, code review S2) -------------------------------------------------------------------------
    def test_a_starter_out_one_or_two_weeks_still_holds_his_seat_for_the_need(self):
        """TR8: a need-seat starter out 1 week, with injury status bits (not present) or without (present, buried at
        row 7), still holds his seat for the need, and so do both need-seat men of a two-seat pool out at once: their
        club does not buy at that pool because of them. Forced on the image: a club whose starter(s), hurt so, would
        hand its first need to clearly worse fill-ins, and one seller's man above that need's floor the only man there
        that can be offered (the others star-tagged): the design without TR8 buys him; the page does not and is the
        design with TR8. Fails on cb688cea9 and 4da4a8f22 (the page bought him)."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        scans = [base.scan(i) for i in range(32)]
        load, _named = base.ledger()
        weeks = lambda p: struct.unpack_from("<I", base.rec(p), 0x20)[0] >> 22 & 255
        sellers = [k for k in range(32) if not base.m.get(USER_FLAG + 4 * k) and base.b(base.club(k) + 0x11C) >= 51]
        found = {1: [], 2: []}
        for i in range(32):
            w, l, _t = base.record(i)
            if base.m.get(USER_FLAG + 4 * i) or load[i] >= 3 or scans[i][3] < 2 or w + 1 < l \
                    or sum(1 for r in range(1, 8) if base.b(PICKS + 32 * r + i) != i) >= 3:
                continue
            others = {p: pct for pct, p in self.needs(base, i)}
            for pool in (3, 4, 5, 6, 7, 9, 11, 15, 16):                    # season pool weight 4 or more
                seats = tn.NEED_SEATS[pool]
                men = [p for _r, _k, p in sorted((tn.row(base.rec(p)), k, p) for k, p in enumerate(base.roster(i))
                                                 if base.pool(p) == pool and tn.present(base.rec(p)) and not weeks(p))]
                for hurt in ((1, 2) if seats == 2 else (1,)):
                    if len(men) < hurt + seats:
                        continue
                    after = sorted([base.rating(p) for p in men[:seats] if p not in men[:hurt]]
                                   + [base.rating(p) for p in men[seats:seats + hurt]])
                    if min(base.rating(p) for p in men[:hurt]) < min(after) + 5:
                        continue
                    need = [list(sc[4][pool]) for sc in scans]
                    need[i] = after[:seats]
                    then = tn.percentile(tn.league_scale(need), min(after[:seats]))
                    if others[pool] < 64 or then >= 64 or any((pct, p) < (then, pool) for p, pct in others.items()
                                                             if p != pool):
                        continue                                  # a need now, none then, or not its first need
                    floor = max(min(after[:seats]) + 3, q[pool][0])
                    supply = [(k, o) for k in sellers if k != i for o in base.roster(k)
                              if base.pool(o) == pool and not base.seated(k, o) and floor <= base.rating(o)
                              <= scans[k][0][pool] and scans[k][1][pool] >= seats_of(pool) + 1
                              and self.sellable(base, k, o, q, scans[k][2])]
                    if supply:
                        found[hurt].append((then, i, pool, men[:hurt], supply[0][1]))
        checked = []
        for hurt, statuses in ((1, (True, False)), (2, (True,))):
            for _then, i, pool, starters, man in sorted(found[hurt])[:6]:
                ok = True
                for status in statuses:
                    y, twin = self.fresh(), self.fresh()
                    for z in (y, twin):
                        for p in starters:
                            self.out_weeks(z, p, 1, status)
                        self.only_one_at(z, pool, man)
                        self.cap_room(z, i)
                    y.install(7)
                    y.run()
                    first = self.page_rows(y)
                    if not any(any(b == i and pl == pool for b, _s, _p, pl, _h in model(twin, 8, rows, tr8=False)[0])
                               for rows in (first, None)):
                        ok = False                               # the design without TR8 does not buy here either
                        break
                    new, _q = model(twin, 8, first)
                    self.assert_page_is_the_model(y, first, new)
                    self.assertFalse(any(r["buyer"] == i and r["position"] == pool for r in first), (i, pool, status))
                if ok:
                    checked.append((hurt, i, pool))
                    break
        self.assertEqual([h for h, _i, _p in checked], [1, 2], (checked, {k: len(v) for k, v in found.items()}))

    # ---- TR9 (code review N1) ------------------------------------------------------------------------------------
    def test_the_draw_follows_the_games_generator(self):
        """TR9 (the owner's ruling 11/29): the draw hash starts from the game's generator (0x48B50 on 0xE5FCA0, the
        one the native proposers draw from: its word at the current index, read at the round's start), so franchises
        and sessions in the same state draw their own trades, and the same state, generator included, draws the same
        (test_the_same_state_gives_the_same_trades; the season harness seeds it per root). The same image seeded two
        ways by the game's own seeding routine 0x48BE0: each run posts the design's packages for its own generator word,
        and the two post different packages. Fails on cb688cea9 (its draw ignores the generator)."""
        posted = []
        for seed in (2501, 4242):
            x, twin = self.fresh(), self.fresh()
            for z in (x, twin):
                z.m.call(0x48BE0, ecx=RNG, edx=seed, budget=2_000_000)
            self.assertEqual(rng_word(x.m), rng_word(twin.m))
            x.install(7, p8=80_000)
            x.run()
            first = self.page_rows(x)
            packages, _q = model(twin, 8, first, p8=80_000)
            self.assertEqual([(r["buyer"], r["player"]) for r in first],
                             [(b, (p - x.table) // 0x54) for b, _s, p, _pool, _h in packages])
            posted.append(sorted((r["buyer"], r["player"]) for r in first if r["result"] in (1, 2)))
        self.assertTrue(posted[0] or posted[1])
        self.assertNotEqual(posted[0], posted[1])

    # ---- TR1 C ---------------------------------------------------------------------------------------------------
    def test_the_wr_floor_is_the_league_median_of_wr3s(self):
        """TR1 C (the owner's ruling 11/29): a WR need's floor is the league median of WR3s (the third present WR by
        row of every club that has one), not the WR scale's q25. Forced: a seller's backup WR rated between that median
        and q25 is the only WR that can be offered and a buyer's WR seats are empty: the page sells him to it (the
        design with TR1); the design without TR1 does not. Fails on cb688cea9 (floor q25: no WR package)."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        scans = [base.scan(i) for i in range(32)]
        third = sorted(sc[5] for sc in scans if sc[5])
        median = third[len(third) // 2]
        tried = 0
        for i in range(32):
            if base.m.get(USER_FLAG + 4 * i) or base.b(base.club(i) + 0x11C) < 51:
                continue
            for p in base.roster(i):
                if base.pool(p) != 3 or base.seated(i, p) or not self.sellable(base, i, p, q, scans[i][2]):
                    continue
                r = base.rating(p)
                if not (median <= r < q[3][0] and r <= scans[i][0][3]) or tried >= 6:
                    continue
                y, twin, buyer = self.forced(3, p, i)
                y.install(7)
                y.run()
                first = self.page_rows(y)
                new, _q = model(twin, 8, first)
                tried += 1
                if not any(pl == p for _b, _s, pl, _pool, _h in new) or self.without(twin, first, p, tr1=False):
                    continue                                   # not bought, or q25 fell to him with the buyer's edit
                self.assert_page_is_the_model(y, first, new)
                self.assertIn((i, (p - y.table) // 0x54, 3), [(r["seller"], r["player"], r["position"]) for r in first])
                return
        self.fail(f"no forced WR sale between the WR3 median {median} and q25 {q[3][0]} ({tried} tried)")

    # ---- TR4 -----------------------------------------------------------------------------------------------------
    def test_the_second_safety_and_the_second_back_are_seats_a_seller_keeps(self):
        """TR4 (the owner's ruling 11/29): a seller keeps one more seat at FS and HB (the dime's second safety, the
        two-back set's second back): its second FS or HB by row is a seated starter, never sold (unless a losing club's
        veteran, R3). Forced at each pool: a man rated between the pool's q25 (the floor of an empty need) and the
        seller's starter there is put in its second row (exchanged with its second man there, from a club that is not
        selling here when the image has no such man of its own), he is the only man there that can be offered and a
        buyer's seats there are empty: the page offers nobody there (the design with TR4); the design without the
        package seats sells him. Fails on cb688cea9 and 4da4a8f22 (they sold him)."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        scans = [base.scan(i) for i in range(32)]
        rebuild = {i for i in range(32) if (lambda w, l, t: w + l + t >= 4 and l >= w + 3)(*base.record(i))}
        sellers = [k for k in range(32) if not base.m.get(USER_FLAG + 4 * k) and base.b(base.club(k) + 0x11C) >= 51
                   and k not in rebuild]
        weeks = lambda z, p: struct.unpack_from("<I", z.rec(p), 0x20)[0] >> 22 & 255
        done = []
        for pool in (5, 7):
            plans = []
            for k in sellers:
                men = [p for _r, _j, p in sorted((tn.row(base.rec(p)), j, p) for j, p in enumerate(base.roster(k))
                                                 if base.pool(p) == pool and tn.present(base.rec(p)) and not weeks(base, p))]
                if len(men) < 3 or base.rating(men[0]) < q[pool][0] + 1 \
                        or sum(1 for o in base.roster(k) if base.pool(o) == pool) < tn.CUT_MIN[pool] + 1:
                    continue                                       # the seller keeps its cut minimum (rej_depth)
                for j in range(32):
                    for o in (base.roster(j) if j != k else [men[1]]):
                        r = base.rating(o)
                        if base.pool(o) == pool and q[pool][0] + 1 <= r <= base.rating(men[0]) and weeks(base, o) == 0 \
                                and self.sellable(base, k, o, q, scans[k][2]) and (j == k or o not in men):
                            plans.append((j != k, k, men[1], j, o))
                            break
            for _swap, k, second, j, o in sorted(plans)[:6]:
                def edit(z, k=k, second=second, j=j, o=o):
                    if o == second:
                        return
                    a, b = z.roster(k).index(second), z.roster(j).index(o)
                    z.m.put(z.club(k) + 4 * a, o)
                    z.m.put(z.club(j) + 4 * b, second)
                    ra, rb = z.h(second + 0x28), z.h(o + 0x28)      # each takes the other's row on his new club
                    z.m.uc.mem_write(o + 0x28, struct.pack("<H", rb & ~0x1C00 | ra & 0x1C00))
                    z.m.uc.mem_write(second + 0x28, struct.pack("<H", ra & ~0x1C00 | rb & 0x1C00))
                y, twin, buyer = self.forced(pool, o, k, edit)
                self.assertTrue(twin.seated(k, o) and not twin.seated(k, o, tr4=False))
                y.install(7)
                y.run()
                first = self.page_rows(y)
                if not self.without(twin, first, o, off={"tr4"}):
                    continue
                new, _q = model(twin, 8, first)
                self.assert_page_is_the_model(y, first, new)
                self.assertNotIn((o - y.table) // 0x54, [r["player"] for r in first])
                done.append(pool)
                break
        self.assertEqual(done, [5, 7])

    # ---- TR5 and TR11 (make-room releases) -----------------------------------------------------------------------
    def test_a_refused_offer_releases_nobody_and_the_evaluator_saw_the_count_after_the_release(self):
        """TR5 (the owner's ruling 11/29): the evaluator sees the offer before the make-room release, with the buyer's
        count as after it; a refused offer releases nobody. Forced: every evaluator call from the page refuses: rows
        refused with the release flag, no release, every roster as it was. Then without the refusal: every release
        comes after the evaluator accepted that buyer's offer, which saw the count one lower; the count is restored.
        Fails on cb688cea9 (it released first, and the refused buyer kept the release)."""
        code = _code()
        x, m = self.x, self.x.m
        x.install(7)
        before = {i: x.roster(i) for i in range(32)}
        twin = self.fresh()
        _load, ledger_players = twin.ledger()
        _clubs, board_players = twin.board_names()
        seen, ours = [], []
        page_release = m.uc.hook_add(m.u.UC_HOOK_CODE, lambda uc, a, sz, u: ours.append(m.reg("EDX"))
                                     if VA <= m.get(m.reg("ESP")) < VA + 0x2000 else None, begin=0x2BD900, end=0x2BD900)

        def refuse(uc, address, size, user):
            ret = m.get(m.reg("ESP"))
            if VA <= ret < VA + 0x2000:
                team = m.get(m.reg("EAX") + 0x20)
                seen.append((team, x.b(team + 0x11C)))
                m.reg("EAX", 0)
                m.reg("ESP", m.reg("ESP") + 16)                # ret 0xC
                m.reg("EIP", ret)
        handle = m.uc.hook_add(m.u.UC_HOOK_CODE, refuse, begin=0x2BAE90, end=0x2BAE90)
        x.run()
        m.uc.hook_del(handle)
        m.uc.hook_del(page_release)
        rows = self.rows()
        refused = [r for r in rows if r["result"] == 4 and r["flags"] & 2]
        self.assertTrue(refused, "no buyer at the limit was refused")
        self.assertEqual(self.counters()["releases"], 0)
        self.assertEqual(ours, [])                                      # the page released nobody
        for r in refused:
            team = x.club(r["buyer"])
            self.assertIn((team, len(before[r["buyer"]]) - 1), seen)   # the evaluator saw the count after the release
            victim = twin.release_of(r["buyer"], r["position"], ledger_players, board_players)
            self.assertIn(victim, x.roster(r["buyer"]))
        # accepted: each release follows the evaluator's call for that buyer, which saw the count one lower
        y = self.fresh()
        y.install(7)
        events = []
        ym = y.m
        ours = lambda: VA <= ym.get(ym.reg("ESP")) < VA + 0x2000          # called from the page

        def evaluated(uc, address, size, user):
            if ours():
                team = ym.get(ym.reg("EAX") + 0x20)
                events.append(("eval", team, y.b(team + 0x11C)))

        def released(uc, address, size, user):
            if ours():
                events.append(("release", ym.reg("ECX"), y.b(ym.reg("ECX") + 0x11C)))
        ym.uc.hook_add(ym.u.UC_HOOK_CODE, evaluated, begin=0x2BAE90, end=0x2BAE90)
        ym.uc.hook_add(ym.u.UC_HOOK_CODE, released, begin=0x2BD900, end=0x2BD900)
        y.run()
        releases = [k for k, e in enumerate(events) if e[0] == "release"]
        self.assertEqual(len(releases), code.counters(y.page())["releases"])
        self.assertTrue(releases)
        for k in releases:
            _kind, team, count = events[k]
            self.assertEqual(events[k - 1], ("eval", team, count - 1))

    def test_a_star_tagged_man_is_never_released_to_make_room(self):
        """TR11 (the owner's ruling 11/29): a buyer at the limit never releases a star-tagged man. Forced: the man the
        page released to make room is star-tagged on fresh images: he stays, and the buyer releases the design's next
        man instead (or nobody). Fails on cb688cea9 (it released him)."""
        x, m = self.x, self.x.m
        x.install(7)
        before = {i: x.roster(i) for i in range(32)}
        x.run()
        gone = [(r["buyer"], o) for r in self.rows(after=True) if r["result"] == 1
                for o in before[r["buyer"]] if o not in x.roster(r["buyer"])]
        self.assertTrue(gone, "no make-room release here")
        buyer, victim = gone[0]
        y, twin = self.fresh(), self.fresh()
        for z in (y, twin):
            z.m.uc.mem_write(victim + 0x53, bytes([z.b(victim + 0x53) | 1]))
        y.install(7)
        y.run()
        self.assertIn(victim, y.roster(buyer))
        row = next(r for r in self.rows(page=y.page()) if r["buyer"] == buyer and not r["flags"] & 0x48)
        _load, ledger_players = twin.ledger()
        _clubs, board_players = twin.board_names()
        instead = twin.release_of(buyer, row["position"], ledger_players, board_players)
        self.assertNotEqual(instead, victim)
        released = [o for o in before[buyer] if o not in y.roster(buyer)]
        self.assertEqual(released, [instead] if instead and row["result"] == 1 else [], (row, instead))

    def test_the_whole_pass_on_a_console_stack_is_the_pass_on_the_harness_stack(self):
        """The console's stacks are at 0xD00xxxxx (negative as signed words; AGENT_COMMON 11/25): the whole pass, its
        pointer compares included, decides and writes the same on such a stack as on the harness's 0x3008000."""
        x = self.x
        x.install(7)
        x.run()
        y = self.fresh()
        y.install(7)
        y.run(esp=0xD0025D10)
        self.assertEqual(y.page()[_code().SETTINGS_OFFSET:], x.page()[_code().SETTINGS_OFFSET:])
        self.assertEqual({i: y.roster(i) for i in range(32)}, {i: x.roster(i) for i in range(32)})
        self.assertEqual(y.board(), x.board())

    def test_a_man_the_ledger_shows_just_signed_or_traded_is_never_offered(self):
        """A signing row (kind 1) or a trade row (kind 7) naming a man keeps him off the market while it is in the
        ledger (R4 'just signed'); the model with the same rows agrees."""
        x = self.x
        x.install(7)
        x.run()
        first = [r for r in self.rows() if r["result"] == 1 and not r["flags"] & 8]
        self.assertGreaterEqual(len(first), 2)
        y, z = self.fresh(), self.fresh()
        marked = {}
        for image in (y, z):
            cursor = image.m.get(LEDGER_CURSOR)
            for k, (r, kind) in enumerate(zip(first[:2], (1, 7))):
                at = LEDGER + 12 * ((cursor + k) % 600)
                image.m.put(at, kind | 0x80000000)
                image.m.put(at + 4, image.table + 0x54 * r["player"])
                image.m.put(at + 8, image.club(r["seller"]))
                marked[r["player"]] = kind
            image.m.put(LEDGER_CURSOR, (cursor + 2) % 600)
        y.install(7)
        y.run()
        rows = [e for e in _code().events(y.page()) if not e["flags"] & 0x48]
        self.assertFalse({e["player"] for e in rows if e["result"] in (1, 2)} & set(marked))
        packages, _q = model(z, 8, rows)
        self.assertEqual([(e["buyer"], e["player"]) for e in rows],
                         [(b, (p - z.table) // 0x54) for b, _s, p, _pool, _h in packages])

    def test_a_buyer_with_fewer_than_two_healthy_quarterbacks_is_out(self):
        """A club down to one healthy quarterback never buys (its picks may go to 4b's quarterback trade first)."""
        x = self.x
        x.install(7)
        x.run()
        buyer = next(r["buyer"] for r in self.rows() if r["result"] == 1 and not r["flags"] & 8)
        y, z = self.fresh(), self.fresh()
        for image in (y, z):
            qbs = [o for o in image.roster(buyer) if image.b(o + 0x35) == 0]
            for o in qbs[1:]:
                word = image.m.get(o + 0x20)
                image.m.put(o + 0x20, word | 0x80000000 | 3 << 22)
        y.install(7)
        y.run()
        rows = [e for e in _code().events(y.page()) if not e["flags"] & 0x48]
        self.assertNotIn(buyer, [e["buyer"] for e in rows])
        self.assertGreater(_code().counters(y.page())["out_quarterbacks"], 0)
        packages, _q = model(z, 8, rows)
        self.assertEqual([(e["buyer"], e["player"]) for e in rows],
                         [(b, (p - z.table) // 0x54) for b, _s, p, _pool, _h in packages])

    def test_a_club_under_51_active_never_sells(self):
        """The seller's floor: a club needs 51 or more active men to sell (the native evaluator's own count)."""
        x = self.x
        x.install(7)
        x.run()
        seller = next(r["seller"] for r in self.rows() if r["result"] == 1 and not r["flags"] & 8)
        y, z = self.fresh(), self.fresh()
        for image in (y, z):
            team = image.club(seller)
            image.m.uc.mem_write(team + 0x11C, bytes([50]))       # the list's last men drop off: 50 active
        y.install(7)
        y.run()
        rows = [e for e in _code().events(y.page()) if not e["flags"] & 0x48]
        self.assertNotIn(seller, [e["seller"] for e in rows])
        packages, _q = model(z, 8, rows)
        self.assertEqual([(e["buyer"], e["player"]) for e in rows],
                         [(b, (p - z.table) // 0x54) for b, _s, p, _pool, _h in packages])

    def test_a_buyer_with_three_picks_gone_is_out(self):
        """S3: at most 3 of a club's own picks of the coming draft paid."""
        x, m = self.x, self.x.m
        x.install(7)
        x.run()
        executed = [r for r in self.rows(after=True) if r["result"] == 1]
        self.assertTrue(executed)
        busy = executed[0]["buyer"]
        y = self.fresh()
        other = (busy + 1) % 32
        for rnd in (5, 6, 7):
            y.m.uc.mem_write(PICKS + 32 * rnd + busy, bytes([other]))
        y.install(7)
        y.run()
        self.assertTrue(all(r["buyer"] != busy for r in _code().events(y.page())))
        self.assertGreaterEqual(_code().counters(y.page())["out_picks"], 1)

    def test_the_draw_keeps_records_off_the_board(self):
        x, m = self.x, self.x.m
        x.install(7, p8=0)
        x.run()
        self.assertEqual([r for r in self.rows() if r["result"] in (1, 2)], [])
        c = self.counters()
        self.assertEqual(c["posted"], 0)
        self.assertGreater(c["kept"], 0)

    def test_week_weights_and_pool_weights_scale_the_chance(self):
        x, m = self.x, self.x.m
        twin = self.fresh()
        twin.m.put(WEEK, 3)
        m.put(WEEK, 3)
        x.install(7, p8=200_000)
        x.run()
        first = [r for r in self.rows() if not r["flags"] & 8]
        packages, _q = model(twin, 8, first, p8=200_000)
        self.assertEqual([(r["buyer"], r["player"]) for r in first],
                         [(b, (p - x.table) // 0x54) for b, _s, p, _pool, _h in packages])
        self.assertGreater(self.counters()["kept"], 0)

    def test_a_full_board_posts_nothing_and_a_second_round_uses_the_freed_slots(self):
        """S8: with every CPU slot holding a native listing nothing is written (no_slot); with two slots free, the first
        round posts two and, the board being full again, runs a second round after the pending scan."""
        x, m = self.x, self.x.m
        listing = lambda slot, club: (m.put(BOARD + RECORD * slot + 8, x.club(club)), m.put(BOARD + RECORD * slot, 1))
        for slot in range(1, 15):
            if not m.get(BOARD + RECORD * slot):
                listing(slot, 15)                                # a listing by the person's club (names no CPU club)
        before = x.board()
        x.install(7)
        x.run()
        c = self.counters()
        first = [r for r in self.rows() if not r["flags"] & 8]
        self.assertFalse([r for r in first if r["result"] == 1])             # nothing of ours in the first round
        self.assertGreater(c["no_slot"], 0)
        posted = [r for r in self.rows() if r["result"] == 1]                # a second round after native pending trades
        self.assertEqual(c["releases"], sum(1 for r in posted if r["flags"] & 2))   # released only for a posted record
        y = self.fresh()
        free = [slot for slot in range(1, 15) if not y.m.get(BOARD + RECORD * slot)]
        for slot in free[2:]:
            y.m.put(BOARD + RECORD * slot + 8, y.club(15))
            y.m.put(BOARD + RECORD * slot, 1)
        y.install(7)
        y.run()
        c = _code().counters(y.page())
        self.assertEqual(c["second_rounds"], 1)
        self.assertGreaterEqual(c["posted"], 2)
        rows = [r for r in _code().events(y.page()) if not r["flags"] & 0x40 and r["result"] == 1]
        one = {k for r in rows if not r["flags"] & 8 for k in (r["buyer"], r["seller"])}
        two = {k for r in rows if r["flags"] & 8 for k in (r["buyer"], r["seller"])}
        self.assertFalse(one & two)                                          # one trade per club per call
        del before

    def test_a_star_tagged_man_is_never_offered(self):
        """MyCareer's man (and every star-tagged man) carries +0x53 bit 0: never offered."""
        x, m = self.x, self.x.m
        x.install(7)
        x.run()
        first = [r for r in self.rows() if r["result"] in (1, 2)]
        self.assertTrue(first)
        y = self.fresh()
        tagged = {y.table + 0x54 * r["player"] for r in first}
        for p in tagged:
            y.m.uc.mem_write(p + 0x53, bytes([y.b(p + 0x53) | 1]))
        y.install(7)
        y.run()
        self.assertFalse({y.table + 0x54 * r["player"] for r in _code().events(y.page())} & tagged)

    def test_the_story_gate_lets_our_records_through_and_leaves_others_native(self):
        """S7: the gate's flags for a record of ours read "greater"; for another record they are the native compare."""
        x, m = self.x, self.x.m
        x.install(7)
        code = _code()
        entry = VA + code.LABELS["story_entry"]
        stub = PROBE + 0x900                          # call story_entry; pushfd; pop eax into PROBE+0x800; ret
        m.uc.mem_write(stub, b"\xe8" + struct.pack("<i", entry - (stub + 5)) + b"\x9c\x58\xa3"
                       + struct.pack("<I", PROBE + 0x800) + b"\xc3")
        m.uc.ctl_flush_tb()

        def flags(value, ours):                       # Machine.call sets EBP = 0x44444444: that is "the record"
            m.put(code.STATE_VA + code.CURRENT, 0x44444444 if ours else 0)
            m.call(stub, eax=value, budget=200_000)
            return m.get(PROBE + 0x800)

        greater = lambda f: not f & 0x40 and bool(f & 0x80) == bool(f & 0x800)     # ZF clear, SF == OF
        self.assertTrue(greater(flags(500, True)))
        self.assertFalse(greater(flags(500, False)))
        self.assertTrue(greater(flags(1500, False)))
        self.assertFalse(greater(flags(1000, False)))
        self.assertEqual(self.counters()["stories_forced"], 1)


class CpuTradesMidSeason(CpuTradesImage):
    """Every image test again on a regular-season image with real records (CPU_TRADES_MIDSEASON_IMAGE: a season-panel
    checkpoint in a later franchise year, stage 8, week 7; its executable CPU_TRADES_MIDSEASON_XBE), where the race
    test (W + 1 < L: out), losing clubs' veteran sales (R3) and the q90 line under them are live."""

    def fresh(self):
        x = Image(MIDSEASON, MIDSEASON_XBE)
        x.open_places(self.PLACES)
        return x

    def test_races_and_rebuild_sales_are_live_here(self):
        x = self.x
        x.install(7)
        x.run()
        c = self.counters()
        self.assertGreater(c["out_race"], 0)
        self.assertGreater(c["rebuild_packages"], 0)
        _packages, q = model(self.fresh(), 8, self.rows())
        for r in self.rows():
            if r["flags"] & 1 and r["result"] in (1, 2):          # a rebuild sale: a veteran below his pool's q90
                p = x.table + 0x54 * r["player"]
                self.assertGreaterEqual(x.b(p + 0x25) & 31, 8)
                self.assertLess(r["rating"], q[r["position"]][3])


    # ---- TR3 (tests only: the guards the old mutation pass could not reach) and TR1 A --------------------------------
    def losing(self, x):
        """Clubs that may sell veterans here (R3): 51+ active, 4+ games, L >= W + 3, no person."""
        return [i for i in range(32) if not x.m.get(USER_FLAG + 4 * i) and x.b(x.club(i) + 0x11C) >= 51
                and (lambda w, l, t: w + l + t >= 4 and l >= w + 3)(*x.record(i))]

    @staticmethod
    def veteran(z, p, pro=10):
        """Years pro `pro` (R3's 8+, past the development rule), at least one contract year, no star tag."""
        z.m.uc.mem_write(p + 0x25, bytes([z.b(p + 0x25) & 0xE0 | pro]))
        if not z.b(p + 0x24) & 15:
            z.m.uc.mem_write(p + 0x24, bytes([z.b(p + 0x24) | 2]))
        z.m.uc.mem_write(p + 0x53, bytes([z.b(p + 0x53) & 0xFE]))

    def guard_case(self, guard, candidates, edit_for):
        """For each (seller, man, pool) candidate: `edit_for(seller, man)` (an edit of an image) on fresh images, the
        man the only one at his pool that can be offered, a buyer's seats there empty; the first case where the design
        without `guard` sells him: the page must not offer him and must be the design. Returns the case."""
        for i, p, pool in candidates:
            for k in range(3):                                   # the first eligible buyers
                y, twin = self.fresh(), self.fresh()
                buyers = [b for b in self.buyers(twin) if b != i and self.needs(twin, b, pool, True)[0][1] == pool]
                if k >= len(buyers):
                    break
                for z in (y, twin):
                    edit_for(i, p)(z)
                    self.only_one_at(z, pool, p)
                    self.need_at(z, buyers[k], pool)
                    self.cap_room(z, buyers[k])
                y.install(7)
                y.run()
                first = self.page_rows(y)
                if not self.without(twin, first, p, off={guard}):
                    continue
                new, _q = model(twin, 8, first)
                self.assert_page_is_the_model(y, first, new)
                self.assertNotIn((p - y.table) // 0x54, [r["player"] for r in first])
                return i, p, pool, buyers[k]
        self.fail(f"no forced case for the {guard} guard")

    def test_the_club_best_player_guard_alone_keeps_a_losing_clubs_veteran(self):
        """TR3: a man kept ONLY by the club's-best-player guard: a losing club's seated veteran (R3 would let him go)
        below his pool's q90, at a pool with no premium guard, made his club's best by moving each better man to a
        club that is not selling here (exchanged for a man of the same position rated below him). The page never offers
        him; the design without the guard sells him. The mutation pass (trades-ledger/mutation) removes the guard: this
        test fails."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        losing = self.losing(base)
        others = [k for k in range(32) if k not in losing and not base.m.get(USER_FLAG + 4 * k)]
        candidates, swaps = [], {}
        for i in losing:
            for p in base.roster(i):
                pool = base.pool(p)
                if pool is None or tn.PREMIUM[pool] or not tn.NEED_SEATS[pool] or not POOL_WEIGHT[0][pool] \
                        or not base.seated(i, p) or not tn.healthy(base.rec(p)) or base.rating(p) >= q[pool][3] \
                        or base.scan(i)[1][pool] < seats_of(pool) + 1:
                    continue
                r, plan = base.rating(p), []
                for a in base.roster(i):
                    if a == p or base.rating(a) <= r:
                        continue
                    b = next(((k, o) for k in others for o in base.roster(k) if base.b(o + 0x35) == base.b(a + 0x35)
                              and base.rating(o) < r and o not in [o2 for _a, _k, o2 in plan]), None)
                    if b is None:
                        break
                    plan.append((a, *b))
                else:
                    candidates.append((len(plan), i, p, pool))
                    swaps[p] = plan
        candidates.sort()

        def edit_for(i, p):
            def edit(z):
                for a, k, o in swaps[p]:                         # exchange a (club i) and o (club k) on the lists
                    ja = z.roster(i).index(a)
                    jo = z.roster(k).index(o)
                    z.m.put(z.club(i) + 4 * ja, o)
                    z.m.put(z.club(k) + 4 * jo, a)
                self.veteran(z, p)
            return edit
        i, p, _pool, _buyer = self.guard_case("best", [(i, p, pool) for _n, i, p, pool in candidates[:4]], edit_for)
        z = self.fresh()
        edit_for(i, p)(z)
        self.assertEqual(z.scan(i)[2], z.rating(p))                # he is his club's best

    def test_the_q90_line_alone_keeps_a_losing_clubs_veteran(self):
        """TR3: a man kept ONLY by the q90 line: a losing club's seated veteran (R3 would let him go) at or above his
        pool's q90, not his club's best, at a pool with no premium guard. The page never offers him; the design without
        the q90 line sells him. The mutation pass removes the line: this test fails."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        candidates = []
        for i in self.losing(base):
            best = base.scan(i)[2]
            for p in base.roster(i):
                pool = base.pool(p)
                if pool is None or tn.PREMIUM[pool] or not tn.NEED_SEATS[pool] or not POOL_WEIGHT[0][pool] \
                        or not base.seated(i, p) or not tn.healthy(base.rec(p)) \
                        or not q[pool][3] <= base.rating(p) < best or base.scan(i)[1][pool] < seats_of(pool) + 1:
                    continue
                candidates.append((i, p, pool))
        self.guard_case("q90", candidates[:4], lambda i, p: (lambda z: self.veteran(z, p)))

    def test_a_top_tenth_man_under_30_never_goes_for_worse_than_a_third(self):
        """TR10 (the owner's ruling 11/29): a man under 30 in his pool's top tenth of every man on a club's list goes
        for a 3rd at worst. Forced: a losing club's seated man in his pool's top tenth, below q90 and not its best,
        made a veteran of 8 years with one contract year left (one round later on the ladder), the only man there that
        can be offered, a buyer's seats there empty; born 26 and 31 years before the season. The ladder says a 4th or
        later both times; the page asks a 3rd (or the 2nd when the buyer's 3rd is gone) at 26 and the ladder's round at
        31. Fails on cb688cea9 (no floor)."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        season = base.m.get(0x247AC7) + base.m.get(YEAR)
        candidates = []
        for i in self.losing(base):
            best = base.scan(i)[2]
            for p in base.roster(i):
                pool = base.pool(p)
                if pool is None or not tn.NEED_SEATS[pool] or not POOL_WEIGHT[0][pool] or not base.seated(i, p) \
                        or not tn.healthy(base.rec(p)) or base.scan(i)[1][pool] < seats_of(pool) + 1:
                    continue
                r = base.rating(p)
                top = max(base.rating(o) for o in base.roster(i) if base.pool(o) == pool)
                men = [o for k in range(32) for o in base.roster(k) if o and base.pool(o) == pool]
                if r >= q[pool][3] or r >= best or (tn.PREMIUM[pool] and r >= top) or r < q[pool][0] \
                        or 10 * sum(1 for o in men if base.rating(o) < r) < 9 * len(men):
                    continue
                candidates.append((i, p, pool))

        def edit(z, p, age):
            self.veteran(z, p, pro=8)
            z.m.uc.mem_write(p + 0x24, bytes([z.b(p + 0x24) & 0xF0 | 1]))          # one contract year left
            word = struct.unpack_from("<I", z.rec(p), 0x18)[0] & ~(127 << 21) | ((season - age) % 100) << 21
            z.m.uc.mem_write(p + 0x18, struct.pack("<I", word))
        for i, p, pool in candidates[:4]:
            for k in range(3):
                results = {}
                for age in (26, 31):
                    y, twin = self.fresh(), self.fresh()
                    buyers = [b for b in self.buyers(twin) if b != i and self.needs(twin, b, pool, True)[0][1] == pool]
                    if k >= len(buyers):
                        break
                    b = buyers[k]
                    for z in (y, twin):
                        edit(z, p, age)
                        self.only_one_at(z, pool, p)
                        self.need_at(z, b, pool)
                        self.cap_room(z, b)
                    self.assertEqual(twin.age(p), age)
                    y.install(7)
                    y.run()
                    row = next((e for e in self.page_rows(y) if e["player"] == (p - y.table) // 0x54), None)
                    if row is None or row["buyer"] != b or not row["word"]:
                        break
                    expected = lambda ruled: ruled if twin.pick_owner(ruled | b << 6) == b else ruled - 1
                    _packages, q2 = model(twin, 8, self.page_rows(y))       # the scale the page read (edits in)
                    ladder = twin.price(p, row["rating"], q2[pool], 8, floor=False)
                    ruled = twin.price(p, row["rating"], q2[pool], 8)
                    results[age] = (row["word"] & 0x3F, ladder, ruled, expected(ruled))
                if len(results) < 2:
                    continue
                self.assertGreater(results[26][1], 3, results)              # the ladder: a 4th or later
                self.assertEqual(results[26][2], 3, results)                # the floor
                self.assertEqual(results[31][2], results[31][1], results)   # none at 31
                for age, (page_round, _ladder, _ruled, want) in results.items():
                    self.assertEqual(page_round, want, (age, results))
                return
        self.fail(f"no forced top-tenth case ({len(candidates)} candidates)")

    def test_a_buyer_at_the_limit_never_releases_a_man_out_one_or_two_weeks(self):
        """TR15 (found 11/29: the economy's #46c in this page): M3's release ranks by the healthy rating and never takes
        a man out 1 or 2 weeks (TR8: he holds his seat). Before, it ranked by 0x246D80(p, 1), which in the composed
        executable discounts an injured man (here 85 at flag 0, 20 at flag 1), so a hurt starter, buried by the chart and
        so not seated, went first. Forced: the man a buyer at the limit releases here is given a real injury (another
        man's medical and status words, out 1 week): the rule before TR15 still releases him, the page keeps him and
        releases the design's man instead. Fails on cb688cea9 and 4da4a8f22."""
        tn = _tn()
        x = self.x
        weeks = lambda z, p: struct.unpack_from("<I", z.rec(p), 0x20)[0] >> 22 & 255
        donor = next(p for i in range(32) for p in x.roster(i) if weeks(x, p) == 1 and not tn.present(x.rec(p)))
        medical, contract = struct.unpack_from("<II", x.rec(donor), 0x20)
        x.install(7)
        x.run()
        cases = [(r["buyer"], r["position"]) for r in self.rows() if r["flags"] & 2 and r["result"] == 1
                 and not r["flags"] & 8]
        self.assertTrue(cases, "no make-room release here")
        for b, pool in cases:
            twin = self.fresh()
            _load, ledger_players = twin.ledger()
            _clubs, board_players = twin.board_names()
            v = twin.release_of(b, pool, ledger_players, board_players)
            if v is None:
                continue

            def edit(z, v=v):
                rec = z.rec(v)
                own_medical, own_contract = struct.unpack_from("<II", rec, 0x20)
                z.m.uc.mem_write(v + 0x20, struct.pack("<II", medical, own_contract & 0x8FFFFFFF | contract & 0x70000000))
            y, t2 = self.fresh(), self.fresh()
            edit(y)
            edit(t2)
            _load, ledger_players = t2.ledger()
            _clubs, board_players = t2.board_names()
            old = t2.release_of(b, pool, ledger_players, board_players, tr15=False)
            new = t2.release_of(b, pool, ledger_players, board_players)
            if old != v or new == v:
                continue
            before = y.roster(b)
            y.install(7)
            y.run()
            row = next((r for r in self.rows(page=y.page()) if r["buyer"] == b and not r["flags"] & 8), None)
            if row is None or row["position"] != pool:
                continue
            self.assertIn(v, y.roster(b))
            released = [o for o in before if o not in y.roster(b)]
            self.assertEqual(released, [new] if new and row["result"] == 1 else [], (row, new))
            return
        self.fail(f"no forced case among {cases}")

    def test_a_losing_club_sells_a_seated_wr_below_q75_at_any_age(self):
        """TR1 A (the owner's ruling 11/29): a losing club may sell a seated WR below q75 whatever his years (its best
        WR stays: the premium guard). Forced: such a WR (under 8 years pro) is the only WR that can be offered and a
        buyer's WR seats are empty: the page sells him as a rebuild sale (the design with TR1); without TR1 nobody.
        Fails on cb688cea9 (a seated WR under 8 years was never sold)."""
        tn = _tn()
        base = self.fresh()
        _packages, q = model(base, 8, [])
        for i in self.losing(base):
            best = base.scan(i)[2]
            for p in base.roster(i):
                rec = base.rec(p)
                if base.pool(p) != 3 or not base.seated(i, p) or not 2 <= rec[0x25] & 31 < 8 \
                        or base.rating(p) >= q[3][2] or not self.sellable(base, i, p, q, best) \
                        or base.scan(i)[1][3] < seats_of(3) + 1:
                    continue
                for k in range(3):
                    y, twin = self.fresh(), self.fresh()
                    buyers = [b for b in self.buyers(twin) if b != i and self.needs(twin, b, 3, True)[0][1] == 3]
                    if k >= len(buyers):
                        break
                    for z in (y, twin):
                        self.only_one_at(z, 3, p)
                        self.need_at(z, buyers[k], 3)
                        self.cap_room(z, buyers[k])
                    y.install(7)
                    y.run()
                    first = self.page_rows(y)
                    new, _q = model(twin, 8, first)
                    if not any(pl == p for _b, _s, pl, _pool, _h in new):
                        continue
                    self.assert_page_is_the_model(y, first, new)
                    row = next(r for r in first if r["player"] == (p - y.table) // 0x54)
                    self.assertEqual((row["seller"], row["position"], row["flags"] & 1), (i, 3, 1))
                    self.assertFalse(self.without(twin, first, p, tr1=False))
                    return
        self.fail("no losing club's seated WR below q75 under 8 years here")


THIRD_SEASON = {"rost.body": "70813bd95d1265b40009fb611569e2e1ffcce02bf17a5f73476e8f55ffa3d157",
                "third-season/SAVEGAME.DAT": "b836dcef8c6c5e67092d0d595e175ea43c2912fe96b4a45cfd065009ff09d305"}


@unittest.skipUnless(HAVE_UC, "Unicorn is required for the native franchise save and load")
class SignedRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hashlib
        from mod_editor.core import nfl2k5_cpu_trades as ct
        fixtures = os.environ.get("NFL2K5_B81_STABILITY_FIXTURES", "")
        if not fixtures or not all((Path(fixtures) / name).is_file() for name in (*THIRD_SEASON, "third-season/EXTRA")):
            raise unittest.SkipTest("the third-season signed franchise is absent (NFL2K5_B81_STABILITY_FIXTURES)")
        data = {name: (Path(fixtures) / name).read_bytes() for name in THIRD_SEASON}
        wrong = {n: hashlib.sha256(raw).hexdigest() for n, raw in data.items() if hashlib.sha256(raw).hexdigest() != THIRD_SEASON[n]}
        if wrong:
            raise AssertionError(f"private inputs differ from their pins: {wrong}")
        cls.roster, cls.save = data["rost.body"], data["third-season/SAVEGAME.DAT"]
        cls.xbe, _ = ct.install(_standard(), 7, p8_ppm=1_000_000, p7_ppm=1_000_000)

    def boot(self, raw):
        """Cold-load a signed franchise as test_b81_sim_pos_injury_signed does (frontend, game PRNGs, native load)."""
        from tests.nfl2k5_my_career_mode_fixture import Machine
        m = Machine(self.xbe)
        self.addCleanup(m.close)
        m.frontend(self.roster)
        m.call(0x77D20, stop=0x77D45, budget=2_000_000)
        m.live_league_prng()
        for generator in (0xB12680, 0xE5FCA0):
            m.call(0x48BE0, ecx=generator, edx=2501)
        m.put(0xE5FF80, 4)
        m.native_load(raw, requested=False)
        m.loaded_menu()
        return m

    @staticmethod
    def page(m):
        return bytes(m.uc.mem_read(_code().STATE_VA, 0x1000))

    def tick(self, m):
        """One native trade pass; (its ring rows, its counters) as the difference to the pages before it."""
        code = _code()
        before = self.page(m)
        m.call(0x2BC960, ecx=3, edx=m.ARENA + 0xF0000, budget=2_000_000_000)
        after = self.page(m)
        old, new = code.counters(before), code.counters(after)
        rows = [{k: v for k, v in r.items() if k != "n"} for r in code.events(after)[len(code.events(before)):]]
        return rows, {k: new[k] - old[k] for k in new}

    @staticmethod
    def state(m):
        read = lambda at, n: bytes(m.uc.mem_read(at, n))
        root = m.get(0xB72918)
        count, pool, teams = m.get(root), m.get(root + 4), m.get(root + 0x1C)
        ledger = []
        for i in range(600):
            word, player, club = struct.unpack("<III", read(LEDGER + 12 * i, 12))
            ledger.append((word, (player - pool) // 0x54 if player else None, (club - teams) // 500 if club else None))
        return {"players": read(pool, count * 0x54), "clubs": [read(teams + 500 * k, 500) for k in range(32)],
                "picks": read(PICKS, 448), "cursor": m.get(LEDGER_CURSOR), "ledger": ledger,
                "board": read(BOARD, 15 * RECORD), "when": [m.get(STAGE), m.get(WEEK), m.get(YEAR)]}

    def test_a_signed_save_after_our_trades_reloads_to_the_same_next_pass(self):
        from mod_editor.core import nfl2k5_roster_records as records
        live = self.boot(self.save)
        self.assertEqual([live.get(STAGE), live.get(YEAR)], [8, 2])
        live.put(WEEK, 8)                                     # the saved franchise ended its season; the last open week
        rows, counts = self.tick(live)
        self.assertGreater(counts["executed"], 0)
        self.assertEqual(counts["stories_forced"], counts["executed"])
        raw = live.native_save(budget=500_000_000)
        extra = live.native_signature(raw)
        self.assertTrue(records.verify_extra(raw, extra or b""), "the native signature does not verify")
        cold = self.boot(raw)
        self.assertEqual(self.state(cold), self.state(live), "the cold load differs from the live franchise")
        # The game's random streams are not part of a save (a cold load seeds them at boot); the native proposers of
        # the trade pass draw from them, so both machines get the same seed before the next pass.
        for machine in (live, cold):
            for generator in (0xB12680, 0xE5FCA0):
                machine.call(0x48BE0, ecx=generator, edx=4242)
        rows_live, counts_live = self.tick(live)
        rows_cold, counts_cold = self.tick(cold)
        self.assertGreater(counts_live["executed"], 0)
        self.assertEqual(rows_cold, rows_live)
        self.assertEqual(counts_cold, counts_live)
        self.assertEqual(self.state(cold), self.state(live))
        # what the first pass executed is in the reloaded ledger as trade rows, so the second pass cannot repeat it
        code = _code()
        traded = {r["player"] for r in rows if r["flags"] & code.F_AFTER and r["result"] == code.RESULT_EXECUTED}
        self.assertTrue(traded)
        self.assertFalse(traded & {r["player"] for r in rows_cold if not r["flags"] & code.F_AFTER})


class StoryGateOnTheConsoleStack(unittest.TestCase):
    """Code review M1: the story writer's `jle 0x2BB354` after our gate is a SIGNED test. The console's thread stacks
    sit at 0xD00xxxxx (negative as a signed word), so a gate that compares ESP skipped every story of ours there while
    the CPU harness (stack 0x3008000) posted them. The gate runs here on its own machine with both stacks."""

    def gate(self, esp, ours, value):
        import unicorn as u
        from unicorn import x86_const as x
        code = _code()
        record = BOARD + RECORD * 3
        page = bytearray(code.page_bytes(VA, code.settings_record(7, p8_ppm=450_000, p7_ppm=1_000_000)))
        state = bytearray(0x1000)
        if ours:
            struct.pack_into("<I", state, code.CURRENT, record)
        uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        uc.mem_map(VA, 0x2000)
        uc.mem_write(VA, bytes(page))
        uc.mem_map(code.STATE_VA, 0x1000)
        uc.mem_write(code.STATE_VA, bytes(state))
        stub = 0x100000                                  # call story_entry; jle skip; mov eax, 1; ret; skip: xor eax, eax; ret
        call = struct.pack("<i", VA + code.LABELS["story_entry"] - (stub + 5))
        body = b"\xe8" + call + b"\x7e\x06" + b"\xb8\x01\x00\x00\x00\xc3" + b"\x31\xc0\xc3"
        uc.mem_map(stub, 0x1000)
        uc.mem_write(stub, body)
        uc.mem_map(esp & ~0xFFFF, 0x20000)
        stop = 0x200000
        uc.mem_map(stop, 0x1000)
        uc.mem_write(esp, struct.pack("<I", stop))
        uc.reg_write(x.UC_X86_REG_ESP, esp)
        uc.reg_write(x.UC_X86_REG_EAX, value)
        uc.reg_write(x.UC_X86_REG_EBP, record)
        uc.emu_start(stub, stop, count=10_000)
        counters = code.counters(bytes(uc.mem_read(code.STATE_VA, 0x1000)))
        return uc.reg_read(x.UC_X86_REG_EAX), counters["stories_forced"]

    def test_ours_post_on_the_console_stack_and_others_keep_the_native_test(self):
        for esp in (0x3008000 - 0x100, 0xD0025D10, 0xD0066264):
            for value in (300, 5000):
                self.assertEqual(self.gate(esp, True, value), (1, 1), (hex(esp), value))       # ours: always posts
            self.assertEqual(self.gate(esp, False, 300), (0, 0), hex(esp))                    # others: native 1000
            self.assertEqual(self.gate(esp, False, 5000), (1, 0), hex(esp))


class PagesAndLayout(unittest.TestCase):

    def test_page_layout_settings_and_site(self):
        code = _code()
        self.assertLessEqual(code.CODE_BYTES, code.CODE_LIMIT)
        record = code.settings_record(7, p8_ppm=250_000, p7_ppm=400_000)
        page = code.page_bytes(VA, record)
        self.assertEqual(len(page), 0x2000)
        self.assertEqual(page[code.CODE_BYTES:code.CODE_LIMIT], b"\xcc" * (code.CODE_LIMIT - code.CODE_BYTES))
        self.assertEqual(page[code.SETTINGS_OFFSET:code.SETTINGS_OFFSET + 0x20], record)
        self.assertEqual(page[code.SETTINGS_OFFSET + 0x20:], bytes(0x2000 - code.SETTINGS_OFFSET - 0x20))
        self.assertEqual(code.parse_settings(record), {"stages": 7, "shadow": False, "p8_ppm": 250_000, "p7_ppm": 400_000})
        (at, original, patched), (story, story_original, story_patched) = code.sites(VA)
        self.assertEqual((at, original), (0x2BC96C, bytes.fromhex("e88fffffff")))
        self.assertEqual(at + 5 + struct.unpack("<i", patched[1:])[0], VA + code.LABELS["trade_entry"])
        self.assertEqual((story, story_original), (0x2BB296, bytes.fromhex("3de8030000")))
        self.assertEqual(story + 5 + struct.unpack("<i", story_patched[1:])[0], VA + code.LABELS["story_entry"])
        self.assertEqual(code.RING_EVENT.size, 16)
        self.assertLessEqual(code.RING_OFFSET + code.RING_COUNT * code.RING_EVENT.size, 0x1000)
        self.assertLessEqual(len(code.COUNTER_NAMES), code.COUNTERS_LIMIT)
        self.assertEqual(code.COUNTERS_OFFSET + 4 * code.COUNTERS_LIMIT, code.RING_CURSOR)
        self.assertEqual(code.CURRENT + 4 * code.MAX_POSTS, code.ROUND_MASK)
        self.assertLessEqual(code.ROUND_MASK + 4, code.RING_OFFSET)
        for bad in (0, 8, 15):
            with self.assertRaises(ValueError):
                code.settings_record(bad, p8_ppm=1, p7_ppm=1)
        with self.assertRaises(ValueError):
            code.parse_settings(b"CPUTRDv2" + record[8:])

    def test_no_sse_and_no_stack_realignment_in_the_code(self):
        """trades-ledger: built with -mpreferred-stack-boundary=2. On the built bytes, no instruction touches an SSE
        register (so no aligned movaps/movdqa or any other alignment-dependent access) and none realigns or masks ESP."""
        from capstone import Cs, CS_ARCH_X86, CS_MODE_32
        code = _code()
        page = code.page_bytes(VA, code.settings_record(7, p8_ppm=1, p7_ppm=1))
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        seen, end = 0, 0
        for insn in md.disasm(page[:code.CODE_BYTES], VA):
            text = f"{insn.mnemonic} {insn.op_str}"
            self.assertNotRegex(text, r"xmm|ymm|mxcsr|movap|movdq|movntp|fxsave|fxrstor|ldmxcsr|stmxcsr", hex(insn.address))
            self.assertFalse(insn.mnemonic in ("and", "or", "xor") and insn.op_str.startswith("esp,"), hex(insn.address))
            seen += 1
            end = insn.address + insn.size - VA
        self.assertGreater(seen, 1000)
        self.assertGreaterEqual(end, code.LABELS["story_is_ours"])        # the whole code decoded, not a prefix

    def test_template_is_the_built_source(self):
        import shutil
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[2]
        if not (shutil.which("gcc") and shutil.which("as") and shutil.which("ld")):
            raise unittest.SkipTest("GNU gcc/as/ld are needed to rebuild the template")
        from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386
        # tools/cpu_trades/build.py: gcc -m32 -Os freestanding, as --32, ld -r -m elf_i386 (Windows MinGW and macOS clang
        # cannot; hosted CI 32e82838d)
        reason = gnu_ld_elf_i386("-Os") or gnu_as_elf32()
        if reason:
            raise unittest.SkipTest(reason)
        import importlib.util
        if importlib.util.find_spec("elftools") is None:   # the build reads its ELF with pyelftools (not on hosted runners)
            raise unittest.SkipTest("pyelftools is needed to rebuild the template")
        subprocess.run([sys.executable, "-B", str(root / "tools/cpu_trades/build.py"), "--check"], check=True)

    def test_fixed_pages_and_every_pool_owner_steps_over_them(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        self.assertEqual((space.CPU_TRADES_VA, space.CPU_TRADES_SIZE), (0x152E000, 0x2000))
        self.assertEqual(space.CPU_TRADES_VA, space.HELMET_SIDES_VA + space.HELMET_SIDES_SIZE)
        self.assertEqual(space.FIXED_SPAN_END, 0x1530000)
        self.assertIn(space.CPU_TRADES_OWNER, space.FIXED_PAGE_OWNERS)
        self.assertIn(space.CPU_TRADES_REQUEST, space.dormant_union())
        placed = space._scale_allocations([space.CPU_TRADES_REQUEST])
        self.assertEqual([(r["owner"], r["va"], r["size"]) for r in placed if r["owner"] == space.CPU_TRADES_OWNER],
                         [(space.CPU_TRADES_OWNER, 0x152E000, 0x2000)])
        with self.assertRaises(ValueError):
            space._scale_allocations([(space.CPU_TRADES_OWNER, "code", 0x1000, 0x1000)])


class Owner(unittest.TestCase):
    """The owner on a standard executable that carries the needs (CPU_TRADES_STANDARD_XBE)."""

    @classmethod
    def setUpClass(cls):
        cls.source = _standard()

    def test_realistic_then_retail_is_the_source_plus_an_empty_reservation(self):
        from mod_editor.core import nfl2k5_cpu_trades as ct, nfl2k5_xbe_space as space
        self.assertEqual(ct.read_settings(self.source)["status"], "retail")
        self.assertEqual(ct.requirements(self.source), [])
        out, receipt = ct.apply(self.source, "realistic")
        settings = ct.read_settings(out)
        self.assertEqual((settings["status"], settings["stages"], settings["shadow"]), ("applied", ct.REALISTIC_STAGES, False))
        self.assertEqual((settings["p8_ppm"], settings["p7_ppm"]), (ct.P8_PPM, ct.P7_PPM))
        row = ct.allocation(out)
        self.assertEqual((row["va"], row["size"]), (0x152E000, 0x2000))
        back, _ = ct.apply(out, "retail")
        self.assertEqual(ct.read_settings(back)["status"], "retail")
        empty, _ = ct.install(self.source, 7)
        self.assertEqual(ct.apply(empty, "retail")[0], back)
        again, receipt = ct.apply(out, "realistic")
        self.assertEqual((again, receipt["status"]), (out, "already_applied"))
        # every other owner's allocation is where it was
        before = {(r["owner"], r["kind"]): r["va"] for r in space.layout(self.source)["allocations"]}
        after = {(r["owner"], r["kind"]): r["va"] for r in space.layout(out)["allocations"]}
        self.assertEqual({k: v for k, v in after.items() if k[0] not in (ct.OWNER, ct.STATE_OWNER)}, before)
        self.assertEqual(after[(ct.STATE_OWNER, "data")], ct.STATE_VA)          # stream-yards: its own data page

    def test_earlier_revisions_read_previous_upgrade_in_place_and_retail_restores(self):
        """b81 trades-ledger: the pages an earlier Studio wrote (the frozen 36 and 46b templates, same sites) read
        "previous"; Realistic upgrades them in place to exactly a fresh install, Retail restores exactly the empty
        reservation, and one changed byte is foreign. Fails on cb688cea9 (the 46b pages read "applied" there, the 36
        pages "foreign")."""
        from mod_editor.core import nfl2k5_cpu_trades as ct
        fresh, _ = ct.apply(self.source, "realistic")
        empty, _ = ct.apply(fresh, "retail")
        names = [name for name, _module in ct.previous_revisions()]
        # b81 stream-yards (W^X): the trades-ledger page (preview 9ae8a19c9, state on the code page) is previous too
        self.assertEqual(names, ["b81 cpu trades ledger", "b81 cpu trades 46b", "b81 cpu trades 36"])
        for name, frozen in ct.previous_revisions():
            with self.subTest(name):
                self.assertEqual(frozen.sites(ct.VA), _code().sites(ct.VA))
                record = frozen.settings_record(ct.REALISTIC_STAGES, p8_ppm=ct.P8_PPM, p7_ppm=ct.P7_PPM)
                old_page = frozen.page_bytes(ct.VA, record)
                self.assertNotEqual(old_page, _code().page_bytes(ct.VA, _code().settings_record(
                    ct.REALISTIC_STAGES, p8_ppm=ct.P8_PPM, p7_ppm=ct.P7_PPM)))
                previous = ct._patch(fresh, [(ct.VA, ct.edits(_code().settings_record(
                    ct.REALISTIC_STAGES, p8_ppm=ct.P8_PPM, p7_ppm=ct.P7_PPM), restoring=False)[-1][2], old_page)])
                settings = ct.read_settings(previous)
                self.assertEqual((settings["status"], settings["revision"], settings["stages"]),
                                 ("previous", name, ct.REALISTIC_STAGES))
                upgraded, receipt = ct.apply(previous, "realistic")
                self.assertEqual((upgraded, receipt["status"], receipt["upgraded_from"]), (fresh, "applied", name))
                restored, receipt = ct.apply(previous, "retail")
                self.assertEqual((restored, receipt["restored_revision"]), (empty, name))
                from mod_editor.core.nfl2k5_cave_oracle import XbeImage
                bad = bytearray(previous)
                at = XbeImage(previous).offset(ct.VA + 0x40, 1)
                bad[at] ^= 0xFF
                self.assertEqual(ct.read_settings(bytes(bad))["status"], "foreign")

    def test_foreign_bytes_are_refused(self):
        from mod_editor.core import nfl2k5_cpu_trades as ct
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        out, _ = ct.apply(self.source, "realistic")
        image = XbeImage(out)
        data = bytearray(out)
        at = image.offset(ct.VA + 0x10, 1)
        data[at] ^= 0xFF
        self.assertEqual(ct.read_settings(bytes(data))["status"], "foreign")
        with self.assertRaises(ct.CpuTradesError):
            ct.apply(bytes(data), "retail")
        site = bytearray(self.source)
        at = XbeImage(self.source).offset(0x2BC96C, 5)
        site[at:at + 5] = b"\xe8\x00\x00\x00\x00"
        self.assertEqual(ct.read_settings(bytes(site))["status"], "foreign")
        half = bytearray(out)                       # one site restored, the other installed: foreign
        at = XbeImage(out).offset(0x2BB296, 5)
        half[at:at + 5] = bytes.fromhex("3de8030000")
        self.assertEqual(ct.read_settings(bytes(half))["status"], "foreign")

    def test_an_owner_already_in_the_range_is_refused(self):
        """N7: the install checks that nothing else is allocated in 0x152E000..0x152FFFF."""
        from unittest.mock import patch
        from mod_editor.core import nfl2k5_cpu_trades as ct, nfl2k5_xbe_space as space
        layout = space.layout(self.source)
        fake = dict(layout, allocations=layout["allocations"] + [dict(owner="zz_squatter", kind="code", size=0x100,
                                                                           align=16, va=0x152F000, raw=0,
                                                                           owner_offset=0)])
        with patch.object(space, "layout", lambda payload: fake):
            self.assertIn("zz_squatter", ct.unowned_problem(self.source))
            with self.assertRaises(ct.CpuTradesError):
                ct.apply(self.source, "realistic")

    def test_calibration_records_and_shadow(self):
        from mod_editor.core import nfl2k5_cpu_trades as ct
        out, receipt = ct.install(self.source, 3, shadow=True, p8_ppm=123_000, p7_ppm=456_000)
        self.assertEqual(ct.read_settings(out)["shadow"], True)
        self.assertEqual((receipt["p8_ppm"], receipt["p7_ppm"], receipt["stages"]), (123_000, 456_000, 3))
        moved, _ = ct.install(out, 7)
        self.assertEqual(ct.read_settings(moved)["stages"], 7)
        with self.assertRaises(ValueError):
            ct.install(self.source, 8)

    def test_needs_are_named_when_missing(self):
        from mod_editor.core import nfl2k5_cpu_trades as ct
        retail = os.environ.get("NFL2K5_RETAIL_XBE", "")
        if not retail or not Path(retail).is_file():
            raise unittest.SkipTest("NFL2K5_RETAIL_XBE is not set")
        missing = ct.requirements(Path(retail).read_bytes())
        for word in ("128 MB", "deadline", "economy", "practice squad", "injured reserve", "ownership"):
            self.assertTrue(any(word in m for m in missing), word)
        with self.assertRaises(ct.CpuTradesError):
            ct.apply(Path(retail).read_bytes(), "realistic")


if __name__ == "__main__":
    unittest.main()
