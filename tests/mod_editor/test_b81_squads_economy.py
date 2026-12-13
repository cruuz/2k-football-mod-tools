"""b81 squads (economy revision 13; Noah 11/29 "Go with recs"): PS5, CPU practice squads of 16 on the capacity layout's
overflow rows, and PS2, "promote our own squad man before signing a free agent".

Native tests on the kept 2027 preseason image of the qb34 lane (stage 7 week 2, a 4,096-record capacity arena) with its
executable and EVERY current economy site written over it (the new executable on that franchise's data). The practice
squad fill's own tests write only the sites still retail there and keep revision 7's value window, signing and contract
bytes; with those, floor_of (revision 10) reads its minimum table from where revision 7's code sits (4012 for a 5-year
man) and no promotion's budget test could pass. The image's block has its reserves off, as every capacity save before this change; the arena runtime turns them on when such
an arena loads (tools/roster_arena/lifecycle.h reserves_on), which `reserves_on` below does to the image in memory.

Fail-first: on revision 12 the fill stops at 12 (its SQUAD), its squad storage test refuses a club past the 65 physical
slots, the expiry never reads the overflow rows, and 0x322CD6 is the retail `cmp ebx, -1; je`, so a CPU signing never
promotes a squad man (test_the_cpu_signing_promotes_the_squad_man fails there).
"""
from __future__ import annotations

import struct
import sys
import unittest
import zlib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from mod_editor.core import nfl2k5_franchise_economy as economy
from mod_editor.core import nfl2k5_roster_arena as arena
from tests.mod_editor import test_b81_practice_squad_fill as fill
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC

SIGN = 0x322BB0
PROMOTE_SITE = 0x322CD6
MARGIN = 0.03          # promote_margin: 3 points of 0x246D80, which rates 0 to 1


def unfit(m, p):
    """Not fully healthy by the native signing's own test (economy_unfit), or not a plain record (ps_promote's test)."""
    raw = bytes(m.uc.mem_read(p, 0x36))
    return bool((struct.unpack_from("<I", raw, 0x20)[0] & 0xBFC00000) or (struct.unpack_from("<I", raw, 0x24)[0] & 0x70000000)
                or (raw[8] & 0x1C) != 4 or raw[0x28] == 0xEE)


def young(m, p):
    """A man the squad fill may sign: years pro 3 or less, healthy, a plain record, no quarterback."""
    raw = bytes(m.uc.mem_read(p, 0x36))
    return 0 < raw[0x35] < 17 and (raw[0x25] & 31) <= 3 and not raw[0x23] & 0x80 and (raw[8] & 0x1C) == 4 and raw[0x28] != 0xEE


def block_of(m):
    root = m.get(0xB72918)
    return root + m.get(0xB72808) - 0x400


def crc_ok(m):
    raw = bytes(m.uc.mem_read(block_of(m), arena.BLOCK_SIZE))
    return struct.unpack_from("<I", raw, 20)[0] == zlib.crc32(raw[:20] + bytes(4) + raw[24:])


def reserves_on(m):
    """What the arena runtime's reserves_on does when an earlier capacity arena loads: the 16-reserve flag, every club's
    international bit, the seal."""
    b = block_of(m)
    raw = bytearray(m.uc.mem_read(b, arena.BLOCK_SIZE))
    assert raw[:8] == arena.MAGIC and crc_ok(m)
    struct.pack_into("<I", raw, 28, struct.unpack_from("<I", raw, 28)[0] | 0x100)
    struct.pack_into("<I", raw, 24, 0xFFFFFFFF)
    struct.pack_into("<I", raw, 20, 0)
    struct.pack_into("<I", raw, 20, zlib.crc32(bytes(raw)))
    m.uc.mem_write(b, bytes(raw))
    assert crc_ok(m)


@unittest.skipUnless(HAVE_UC, "Unicorn is not installed")
class SixteenAndPromotion(unittest.TestCase):
    setUpClass = classmethod(fill.KeptPreseasonImage.setUpClass.__func__)

    def machine(self, **kw):
        m = fill.KeptPreseasonImage.machine(self, **kw)
        for site in economy.sites():                 # the whole current economy, not a revision-7 / current hybrid
            m.uc.mem_write(site.va, site.patched)
        m.uc.ctl_flush_tb()
        return m
    state = staticmethod(fill.KeptPreseasonImage.state)
    gate = fill.KeptPreseasonImage.gate
    player = fill.KeptPreseasonImage.player

    @staticmethod
    def rating(m, p):
        """0x246D80(p, 1), the rating the native signing compares (ST0 is the x87 register at the status word's top)."""
        import unicorn.x86_const as x
        m.call(0x246D80, ecx=p, edx=1)
        top = (m.uc.reg_read(x.UC_X86_REG_FPSW) >> 11) & 7
        mantissa, exponent = m.uc.reg_read(getattr(x, f"UC_X86_REG_FP{top}"))
        status, tags = m.uc.reg_read(x.UC_X86_REG_FPSW), m.uc.reg_read(x.UC_X86_REG_FPTAG)
        m.uc.reg_write(x.UC_X86_REG_FPSW, (status & ~0x3800) | (((top + 1) & 7) << 11))     # pop it, as a caller's fstp
        m.uc.reg_write(x.UC_X86_REG_FPTAG, tags | (3 << (2 * top)))
        sign = -1.0 if exponent & 0x8000 else 1.0
        exponent &= 0x7FFF
        return 0.0 if not mantissa and not exponent else sign * mantissa * 2.0 ** (exponent - 16383 - 63)

    def test_the_off_layout_fills_twelve_exactly_as_revision_twelve(self):
        # an arena whose block has its reserves off (no executable of this change leaves one so: the runtime turns them
        # on at load) is filled to 12 exactly as revision 12 filled it: the same squads, the same free-agent list, the
        # same player records (revision 12's squad windows from the fixture, its new sites retail)
        from tests.franchise_economy_revision12_squads import WINDOWS as R12
        from mod_editor.core.nfl2k5_franchise_economy_code import SYMBOLS
        retail = fill.retail_bytes()
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        runs = []
        for twelve in (False, True):
            m = self.machine()
            if twelve:
                for va, code in R12.items():
                    if va == 0x343040 and economy.REVISION >= 14:
                        continue        # b81 economy2 (MN2): roster_r's squad_sign numbers the man in both arms
                    m.uc.mem_write(va, code)
                for site in economy.sites():
                    if site.va in economy.REVISION_13_NEW:
                        m.uc.mem_write(site.va, XbeImage(retail).read(site.va, len(site.patched)))
                m.uc.ctl_flush_tb()
            after, free = self.gate(m)
            root = m.get(0xB72918)
            runs.append(([(c["active"], c["squad"]) for c in after], free,
                         bytes(m.uc.mem_read(m.get(root + 4), 84 * m.get(root))),
                         bytes(m.uc.mem_read(m.get(root + 0x1C), 500 * 32))))
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(sorted({len(s) for c, (a, s) in enumerate(runs[0][0]) if c != 15}), [12])

    def test_every_cpu_club_carries_sixteen_and_the_extra_four_sit_in_the_overflow_rows(self):
        m = self.machine()
        reserves_on(m)
        before, free_before = self.state(m)
        after, free_after = self.gate(m)
        cpu = [c for c, club in enumerate(after) if not club["human"]]
        self.assertEqual(len(cpu), 31)
        self.assertEqual([after[c]["count"] for c in cpu], [16] * 31)
        self.assertEqual(after[15]["squad"], before[15]["squad"])                   # the person's club is never touched
        root, teams = m.get(0xB72918), m.get(m.get(0xB72918) + 0x1C)
        for c in cpu:
            self.assertEqual(len(after[c]["active"]), 53)
            self.assertEqual(m.uc.mem_read(teams + 500 * c + 0x19B, 1)[0], 2)         # the overflow-aware form
            rows = struct.unpack("<5H", bytes(m.uc.mem_read(block_of(m) + 32 + 10 * c, 10)))
            self.assertEqual(sum(r != 0xFFFF for r in rows), 4)                       # 53 + 16 = 65 + 4
        self.assertTrue(crc_ok(m))
        held = [p for club in after for p in club["active"] + club["squad"]] + free_after
        self.assertEqual(len(held), len(set(held)))                                   # nobody held twice
        self.assertEqual(sorted(held), sorted([p for club in before for p in club["active"] + club["squad"]] + free_before))
        added = [p for c in cpu for p in after[c]["squad"] if p not in set(before[c]["squad"])]
        for p in added:
            row = self.player(m, p)
            self.assertLessEqual(row["pro"], 3)
            self.assertNotEqual(row["pos"], 0)                                        # no quarterback
            self.assertEqual((row["left"], row["length"], row["hurt"]), (1, 1, 0))

    def test_the_rollover_releases_all_sixteen_through_the_overflow_rows(self):
        from mod_editor.core.nfl2k5_franchise_economy_code import SYMBOLS
        m = self.machine()
        reserves_on(m)
        filled, _ = self.gate(m)
        m.leaf(0x246F90, lambda: m.ret(), reason="the injured-reserve return the expiry hands on to is not under test")
        m.call(SYMBOLS["economy_squad_expire"], budget=800_000_000)
        after, free = self.state(m)
        released = [p for c, club in enumerate(filled) if c != 15 for p in club["squad"]]
        self.assertEqual(len(released), 31 * 16)
        self.assertEqual([club["count"] for c, club in enumerate(after) if c != 15], [0] * 31)
        self.assertTrue(set(released) <= set(free))
        rows = struct.unpack("<160H", bytes(m.uc.mem_read(block_of(m) + 32, 320)))
        self.assertEqual([rows[5 * c:5 * c + 5] for c in range(32) if c != 15], [(0xFFFF,) * 5] * 31)
        self.assertTrue(crc_ok(m))
        # a second gate in the same preseason (no draft class in between) re-forms the squads from what the pool holds:
        # every club back at 16, or the pool has no man left the fill may sign (on the kept image 71 of the 496 released
        # men have more than three years pro, so 15 clubs end at 14 or 15 with only quarterbacks left)
        again, free_again = self.gate(m)
        counts = [club["count"] for c, club in enumerate(again) if c != 15]
        self.assertTrue(all(n <= 16 for n in counts))
        if min(counts) < 16:
            self.assertEqual([p for p in free_again if young(m, p)], [])
        self.assertGreater(sum(counts), 31 * 14)
        self.assertTrue(crc_ok(m))

    # ---- PS2: promote the club's own squad man before signing a free agent ----
    def _season(self, m):
        """The image after the gate (16 a club), moved into the regular season (stage 8, week 3)."""
        reserves_on(m)
        after, _ = self.gate(m)
        m.put(0xE576A4, 8)
        m.put(0xE576B4, 3)
        return after

    def _opening(self, m, club, pos):
        """Free one active spot at the club (release its last active man not at `pos`, to the free-agent list)."""
        teams = m.get(m.get(0xB72918) + 0x1C)
        team = teams + 500 * club
        for i in range(m.uc.mem_read(team + 0x11C, 1)[0] - 1, -1, -1):
            p = m.get(team + 4 * i)
            if m.uc.mem_read(p + 0x35, 1)[0] not in (pos, 0, 1, 2):
                m.call(0x2BD900, ecx=team, edx=p, args=(1, 0), budget=50_000_000)      # the native release
                break
        self.assertEqual(m.uc.mem_read(team + 0x11C, 1)[0], 52)
        return team

    def _squad_man(self, m, after, club):
        for p in after[club]["squad"]:
            row = self.player(m, p)
            if row["pos"] not in (0, 1, 2, 8) and not row["hurt"]:
                return p, row["pos"]
        self.fail("no squad man")

    def _promotion_case(self, m, after, replaceable=True):
        """(club, position) of a CPU club whose squad's best fully healthy man there rates more than the margin above every
        fully healthy free agent at that position, so the native's man (any price) is within reach of the promotion; with
        `replaceable`, at a position where a man the squad may sign is still free (after the 16-man fill on the kept
        image only S, TE, DT and DE have one)."""
        _, free = self.state(m)
        top, spare = {}, {self.player(m, q)["pos"] for q in free if young(m, q)}
        for q in free:
            pos = self.player(m, q)["pos"]
            if pos < 17 and not unfit(m, q):
                top[pos] = max(top.get(pos, -1.0), self.rating(m, q))
        for c, club in enumerate(after):
            if club["human"]:
                continue
            for p in club["squad"]:
                pos = self.player(m, p)["pos"]
                if pos not in (0, 1, 2, 8) and not unfit(m, p) and self.rating(m, p) > top.get(pos, -1.0) + MARGIN + 0.005 \
                        and (not replaceable or pos in spare):
                    return c, pos
        self.skipTest("no squad man rates above every free agent at his position")

    def _promote(self, m, *, replacements=True):
        after = self._season(m)
        club, pos = self._promotion_case(m, after, replaceable=replacements)
        team = self._opening(m, club, pos)
        if not replacements:          # nobody the squad could sign in his place
            for q in self.state(m)[1]:
                if young(m, q) and self.player(m, q)["pos"] == pos:
                    m.uc.mem_write(q + 0x23, bytes([m.uc.mem_read(q + 0x23, 1)[0] | 0x80]))
        before, free_before = self.state(m)
        best = max(self.rating(m, q) for q in before[club]["squad"]
                   if self.player(m, q)["pos"] == pos and not unfit(m, q))
        signed = m.call(SIGN, args=(team, pos, 0xFFFF, 0), budget=400_000_000)
        now, free_now = self.state(m)
        self.assertEqual(signed, 1)
        self.assertEqual(len(now[club]["active"]), 53)
        promoted = [p for p in now[club]["active"] if p not in before[club]["active"]]
        self.assertEqual(len(promoted), 1)
        self.assertIn(promoted[0], before[club]["squad"])                             # his own squad man, not a free agent
        self.assertEqual(self.player(m, promoted[0])["pos"], pos)
        self.assertAlmostEqual(self.rating(m, promoted[0]), best, places=5)          # the best fully healthy one there
        row = self.player(m, promoted[0])
        self.assertEqual((row["left"], row["length"]), (1, 1))                         # a one-year deal at his minimum
        self.assertTrue(crc_ok(m))
        held = [p for c in now for p in c["active"] + c["squad"]] + free_now
        self.assertEqual(len(held), len(set(held)))
        self.assertEqual(sorted(held), sorted([p for c in before for p in c["active"] + c["squad"]] + free_before))
        return club, pos, before, free_before, now

    def test_the_cpu_signing_promotes_the_squad_man(self):
        m = self.machine()
        club, pos, before, free_before, now = self._promote(m)
        self.assertEqual(now[club]["count"], 16)                                       # a young free agent took his place
        newcomer = [p for p in now[club]["squad"] if p not in before[club]["squad"]]
        self.assertEqual(len(newcomer), 1)
        self.assertIn(newcomer[0], free_before)
        self.assertEqual(self.player(m, newcomer[0])["pos"], pos)
        self.assertTrue(young(m, newcomer[0]))

    def test_with_nobody_to_take_his_place_the_squad_is_one_short(self):
        m = self.machine()
        club, pos, before, free_before, now = self._promote(m, replacements=False)
        self.assertEqual(now[club]["count"], 15)
        self.assertEqual([p for p in now[club]["squad"] if p not in before[club]["squad"]], [])

    def test_a_much_better_free_agent_is_signed_instead(self):
        # the native's man rates more than the margin above the squad's best at the position: the native signing goes on
        import unicorn
        from mod_editor.core.nfl2k5_franchise_economy_code import SYMBOLS
        m = self.machine()
        after = self._season(m)
        club = next(c for c, cl in enumerate(after) if not cl["human"])
        man, pos = self._squad_man(m, after, club)
        team = self._opening(m, club, pos)
        mine = max(self.rating(m, q) for q in after[club]["squad"] if self.player(m, q)["pos"] == pos and not unfit(m, q))
        seen = []
        def entry(uc, address, size, data):
            esp = uc.reg_read(unicorn.x86_const.UC_X86_REG_ESP)
            seen.append(struct.unpack("<f", bytes(uc.mem_read(esp + 4, 4)))[0])   # economy_promote's `best`
        hook = m.uc.hook_add(unicorn.UC_HOOK_CODE, entry, begin=SYMBOLS["economy_promote"], end=SYMBOLS["economy_promote"])
        before, _ = self.state(m)
        self.assertEqual(m.call(SIGN, args=(team, pos, 0xFFFF, 0), budget=400_000_000), 1)
        m.uc.hook_del(hook)
        self.assertEqual(len(seen), 1)
        if not seen[0] > mine + MARGIN + 0.005:
            self.skipTest(f"the native's man rates {seen[0]:.3f}, within reach of the squad's {mine:.3f}")
        now, _ = self.state(m)
        joined = [p for p in now[club]["active"] if p not in before[club]["active"]]
        self.assertEqual(len(joined), 1)
        self.assertNotIn(joined[0], before[club]["squad"])
        self.assertAlmostEqual(self.rating(m, joined[0]), seen[0], places=5)
        self.assertEqual(now[club]["squad"], before[club]["squad"])

    def test_a_club_a_person_manages_never_promotes(self):
        m = self.machine(auto_sign_cut=1)
        after = self._season(m)
        self.assertTrue(after[15]["human"])
        squad = [p for p in after[15]["squad"] if self.player(m, p)["pos"] not in (0, 1, 2, 8)]
        if not squad:
            self.skipTest("the person's club holds no squad man at a fill position")
        pos = self.player(m, squad[0])["pos"]
        team = self._opening(m, 15, pos)
        before, _ = self.state(m)
        m.call(SIGN, args=(team, pos, 0xFFFF, 0), budget=400_000_000)
        now, _ = self.state(m)
        self.assertEqual(now[15]["squad"], before[15]["squad"])

    def test_the_promotion_with_a_console_stack(self):
        # AGENT_COMMON 11/25: the console's stack is at 0xD0xxxxxx (negative as a signed 32-bit value); the promotion
        # stub reads the signing's frame by ESP and compares team, slot and record offsets: run it there
        m = self.machine()
        m.uc.mem_map(0xD0000000, 0x20000)
        m.STACK = 0xD001F000
        club, pos, before, free_before, now = self._promote(m)
        self.assertEqual(now[club]["count"], 16)


class SiteTests(unittest.TestCase):
    def test_revision_thirteen_hooks_the_signings_decision(self):
        from mod_editor.core.nfl2k5_franchise_economy_code import SYMBOLS
        self.assertGreaterEqual(economy.REVISION, 13)
        site = next(s for s in economy.sites() if s.va == PROMOTE_SITE)
        self.assertEqual(site.patched[:5], b"\xe9" + struct.pack("<i", SYMBOLS["economy_promote_first"] - PROMOTE_SITE - 5))
        self.assertEqual(site.patched[5:], b"\x90" * 4)
        import hashlib
        self.assertEqual(site.digest, hashlib.sha256(bytes.fromhex("83fbff0f8403010000")).hexdigest())

    def test_the_new_windows_are_unreferenced_retail_code(self):
        import hashlib
        from tools.franchise_economy import dead_code
        retail = fill.retail_bytes()
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        for va in economy.REVISION_13_NEW - {PROMOTE_SITE}:
            size, digest = dead_code.WINDOWS[va]
            self.assertEqual(hashlib.sha256(XbeImage(retail).read(va, size)).hexdigest(), digest)
            self.assertEqual(economy.PINS[va], digest)
        self.assertEqual(dead_code.verify(retail)["references"], 0)

    def test_a_revision_twelve_image_reads_legacy_and_upgrades_in_place(self):
        retail = fill.retail_bytes()
        after, _ = economy.apply(retail)
        from tests.franchise_economy_revision12_squads import as_revision_12
        if economy.REVISION >= 14:                     # b81 economy2: revision 14's windows and site back first
            from tests.franchise_economy_revision13 import as_revision_13
            before = as_revision_12(as_revision_13(after, retail), retail)
        else:
            before = as_revision_12(after, retail)
        self.assertEqual(economy.status(before), "legacy")
        upgraded, receipt = economy.apply(before)
        self.assertEqual((receipt.get("upgraded_from"), economy.status(upgraded)), ("legacy", "applied"))
        self.assertEqual(upgraded, after)


if __name__ == "__main__":
    unittest.main()
