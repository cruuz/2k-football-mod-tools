"""Pass rush stats owner (b779 st1): static shape, coexistence, and every hook run natively in Unicorn.

The patched retail image runs from each real patch site to its retail continuation. Synthetic RAM stands in for
a game: on-field actors (+0x18 transform, +0x34 next, +0x38 team, +0x3C live record, +0x48 inactive), the live
0x54 records in the game's own side arrays (0xB30C4C / 0xB321A0) so the native 0xBBAA0 computes the play-log
codes, and the honors harness's roster object and history pool so the native history readers and writers run.
Substituted leaves are named where used: 0xA7CD0 (the play's role lookup, for the first sack path) and 0x6E390
(the screen push, recorded instead of building a UI screen). Everything else is the game's code.
"""
from __future__ import annotations

import importlib.util
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_pass_rush_stats as prs  # noqa: E402
from mod_editor.core import nfl2k5_pass_rush_stats_code as runtime  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

HAVE_UC = importlib.util.find_spec("unicorn") is not None
OFFENSE_TEAM, DEFENSE_TEAM = 0x00E5FC20, 0x00E5FC60
SIDE0, SIDE1, REC = 0x00B30C4C, 0x00B321A0, 0x54
YD = 91.44           # game positions are centimetres


def retail():
    from tests.mod_editor.test_nfl2k5_sim_cb_tackles import retail as load
    return load()


_PATCHED = {}


def patched():
    if "p" not in _PATCHED:
        data = retail()
        _PATCHED["p"] = prs.apply(data)[0] if data else None
    return _PATCHED["p"]


class StaticTests(unittest.TestCase):
    def test_runtime_fits_and_tables_fit(self):
        self.assertLessEqual(len(runtime.CODE), prs.CODE_SIZE)
        self.assertLessEqual(prs.STATE_SIZE, prs.DATA_SIZE)
        lay = prs.read_only_layout(0x1000000)
        self.assertLessEqual(lay["end"] - 0x1000000, prs.READ_ONLY_SIZE)
        self.assertEqual(prs.FIELDS, {"pressures": 106, "qb_hits": 107, "pressures_allowed": 108,
                                      "qb_hits_allowed": 109, "sacks_allowed": 110})
        self.assertTrue(all(f > 105 for f in prs.FIELDS.values()), "honors owns 96-105")

    def test_site_patches_are_whole_instructions_to_the_runtime(self):
        at = prs.labels(0x1400000)
        for label, va, before, after in prs.sites(0x1400000):
            self.assertEqual(len(before), len(after))
            self.assertIn(after[0], (0xE8, 0xE9))
            target = va + 5 + struct.unpack_from("<i", after, 1)[0]
            self.assertIn(target, at.values(), label)
            self.assertEqual(after[5:], b"\x90" * (len(after) - 5))

    def test_tunables_are_written(self):
        code = prs.code_for(0x1400000, 0x1500000, 0x1600000)
        for label, value in prs.TUNING:
            self.assertAlmostEqual(struct.unpack_from("<f", code, runtime.LABELS[label])[0], value, delta=abs(value) * 1e-6)


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.retail = retail()
        if self.retail is None:
            self.skipTest("pinned USA retail XBE is not available")

    def test_retail_apply_idempotent_and_refuses_a_foreign_site(self):
        self.assertEqual(prs.status(self.retail), "retail")
        out = patched()
        self.assertEqual(prs.status(out), "applied")
        again, receipt = prs.apply(out)
        self.assertEqual((again, receipt["status"]), (out, "already_applied"))
        image = XbeImage(out)
        buf = bytearray(out)
        off = image.offset(0x2DB2CA, 1)
        buf[off] = 0x90
        self.assertEqual(prs.status(bytes(buf)), "foreign")
        with self.assertRaises(prs.PassRushStatsError):
            prs.apply(bytes(buf))

    def test_a_beta80_install_is_recognized_and_a_mixed_install_is_foreign(self):
        from mod_editor.core import nfl2k5_pass_rush_stats_b780 as old, nfl2k5_rdata_sites as rdata
        from mod_editor.core import nfl2k5_xbe_space as space
        payload, _ = space.apply(self.retail, old.REQUESTS, scaleout=True)
        alloc = old.allocations(payload)
        cv, rv, dv = [alloc[k]["va"] for k in ("code", "read_only", "data")]
        ro = old.read_only_bytes(XbeImage(payload), cv, rv, old.source_lists(payload))
        payload, _ = space.install_read_only(payload, old.OWNER, ro)
        payload, _ = space.install_code(payload, old.OWNER, old.code_for(cv, dv, rv))
        payload, _ = rdata.apply(payload, old.sites(cv) + old.data_edits(cv, rv), old.OWNER)
        self.assertEqual(prs.status(payload), "previous")
        self.assertFalse(prs.can_upgrade_in_place(payload))
        with self.assertRaisesRegex(ValueError, "retail game"):
            prs.apply(payload)
        damaged = bytearray(payload)
        damaged[XbeImage(payload).offset(cv)+256] ^= 1
        self.assertEqual(prs.status(bytes(damaged)), "foreign")

    def test_b81_preview_revision_upgrades_in_place_to_exact_fresh_install(self):
        from mod_editor.core import nfl2k5_pass_rush_stats_code_b81prev as b81prev
        from mod_editor.core import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
        payload, _ = space.apply(self.retail, prs.REQUESTS, scaleout=True)
        alloc = prs.allocations(payload)
        cv, rv, dv = [alloc[k]["va"] for k in ("code", "read_only", "data")]
        ro = prs.read_only_bytes(XbeImage(payload), cv, rv, prs.source_lists(payload), b81prev)
        payload, _ = space.install_read_only(payload, prs.OWNER, ro)
        payload, _ = space.install_code(payload, prs.OWNER, prs.code_for(cv, dv, rv, b81prev))
        payload, _ = rdata.apply(payload, prs.sites(cv, b81prev) + prs.data_edits(cv, rv, b81prev), prs.OWNER)
        self.assertEqual(prs.status(payload), "previous")
        self.assertTrue(prs.can_upgrade_in_place(payload))
        upgraded, rec = prs.apply(payload)
        self.assertEqual(prs.status(upgraded), "applied")
        self.assertEqual(rec.get("upgraded_from"), "b81prev")
        self.assertEqual(upgraded, prs.apply(self.retail)[0])

    def test_changed_dependency_is_refused(self):
        image = XbeImage(self.retail)
        buf = bytearray(self.retail)
        buf[image.offset(0x234730, 1)] ^= 0xFF          # inside the shed caller
        self.assertEqual(prs.status(bytes(buf)), "foreign")

    def test_coexists_with_team_column_pass_protection_and_qb_accuracy(self):
        from mod_editor.core import nfl2k5_team_column as tc, nfl2k5_pass_protection as pp, nfl2k5_qb_accuracy as qa
        data = tc.apply(self.retail)[0]
        data = qa.apply(data)[0]                          # late owners in LATE_OWNERS order
        data = pp.apply(data)[0]
        data = prs.apply(data)[0]
        self.assertEqual((tc.status(data), pp.status(data), qa.status(data), prs.status(data)),
                         ("applied", "applied", "applied", "applied"))
        lay = prs.allocations(data)
        ro = prs.read_only_layout(lay["read_only"]["va"])
        image = XbeImage(data)
        ol = struct.unpack_from("<6I", image.read(ro["list_ol"] + 0x9C, 24))
        self.assertEqual(ol, (prs.YR, prs.TEAM_DESCRIPTOR, prs.GAMES, ro["d_pa"], ro["d_ha"], ro["d_sa"]))


class Game:
    """The patched image in the honors Unicorn harness, with two teams, actors and live records."""

    def __init__(self, payload):
        from tests.mod_editor.test_nfl2k5_honors import Machine
        self.m = Machine(payload)
        rows = prs.allocations(payload)
        self.code, self.data, self.ro = rows["code"]["va"], rows["data"]["va"], rows["read_only"]["va"]
        self.at = prs.labels(self.code)
        self.m.put(0x00E60280, OFFENSE_TEAM)
        self.m.put(0x00E60284, DEFENSE_TEAM)
        self.m.put(0x00E53804, 7)
        self.m.uc.mem_write(0x00B30980, bytes([40]))     # side 0 live record count (0x61B90 wraps after it)
        self.actors = self.m.HEAP + 0x50000
        self.n_actors = 0
        # team objects as xemu shows them: +0 = the other team's object, +4 = the first on-field actor, +0x34 next
        self.m.put(DEFENSE_TEAM, OFFENSE_TEAM)
        self.m.put(OFFENSE_TEAM, DEFENSE_TEAM)
        self.m.put(DEFENSE_TEAM + 4, 0)
        self.m.put(OFFENSE_TEAM + 4, 0)
        self.last = {True: None, False: None}

    def live(self, side, slot):
        rec = (SIDE1 if side else SIDE0) + slot * REC
        self.m.put8(rec + 0x34, 2 if side else 1)
        return rec

    @staticmethod
    def pcode(side, slot):
        return 2 + 2 * slot + side

    def actor(self, side, slot, x, z, *, defense):
        a = self.actors + self.n_actors * 0x100
        self.n_actors += 1
        t = a + 0x80
        self.m.uc.mem_write(a, bytes(0x100))
        self.m.put(a + 0x18, t)
        self.m.uc.mem_write(t + 0x30, struct.pack("<f", x))
        self.m.uc.mem_write(t + 0x38, struct.pack("<f", z))
        self.m.put(a + 0x38, DEFENSE_TEAM if defense else OFFENSE_TEAM)
        self.m.put(a + 0x3C, self.live(side, slot))
        team = DEFENSE_TEAM if defense else OFFENSE_TEAM
        if self.last[defense] is None:
            self.m.put(team + 4, a)
        else:
            self.m.put(self.last[defense] + 0x34, a)
        self.last[defense] = a
        return a

    def counts(self, code):
        return list(self.m.uc.mem_read(self.data + prs.STATE_COUNTERS_OFF + 5 * code, 5))

    def diag(self, name):
        return self.m.get(self.data + 4 * prs.STATE_DIAGNOSTICS.index(name))

    def run(self, start, stop, regs, stack=(), budget=500_000):
        sp = self.m.SP - 0x400
        for i, v in enumerate(stack):
            self.m.put(sp + 4 * i, v)
        self.m.reg("ESP", sp)
        for name in ("EAX", "EBX", "ECX", "EDX", "ESI", "EDI", "EBP"):
            self.m.reg(name, regs.get(name, 0))
        self.m.uc.emu_start(start, stop, count=budget)
        if self.m.reg("EIP") != stop:
            raise AssertionError(f"did not reach {stop:#x}: {self.m.reg('EIP'):#x}")
        return sp


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class PlayedTests(unittest.TestCase):
    def setUp(self):
        data = patched()
        if data is None:
            self.skipTest("pinned USA retail XBE is not available")
        self.g = Game(data)

    def shed(self, blocker, rusher, swap=False):
        a, b = (rusher, blocker) if swap else (blocker, rusher)
        sp = self.g.run(0x23477A, 0x234781, {"EBX": a, "ESI": b})
        # the displaced pushes are on the stack: esi, 3, 0, 0 (push ebx follows at 0x234781)
        self.assertEqual([self.g.m.get(self.g.m.reg("ESP") + 4 * i) for i in range(4)], [b, 3, 0, 0])
        self.assertEqual(self.g.m.reg("ESP"), sp - 16)

    def test_shed_records_the_beaten_blocker_in_either_register_order(self):
        lt = self.g.actor(0, 30, 0, 0, defense=False)
        de = self.g.actor(1, 4, 0, 0, defense=True)
        self.shed(lt, de)
        self.assertEqual(self.g.diag("sheds"), 1)
        beaten = self.g.data + prs.STATE_COUNTERS_OFF + 5 * prs.NCODE
        self.assertEqual(self.g.m.uc.mem_read(beaten + self.g.pcode(1, 4), 1)[0], self.g.pcode(0, 30))
        lg = self.g.actor(0, 31, 0, 0, defense=False)
        dt = self.g.actor(1, 5, 0, 0, defense=True)
        self.shed(lg, dt, swap=True)
        self.assertEqual(self.g.m.uc.mem_read(beaten + self.g.pcode(1, 5), 1)[0], self.g.pcode(0, 31))

    def test_throw_credits_hurry_hit_and_the_beaten_blocker(self):
        qb = self.g.actor(0, 1, 1000.0, 2000.0, defense=False)
        lt = self.g.actor(0, 30, 0, 0, defense=False)
        de_hit = self.g.actor(1, 4, 1000.0 + 0.6 * YD, 2000.0, defense=True)       # 0.6 yd: hit
        de_hurry = self.g.actor(1, 5, 1000.0, 2000.0 + 1.6 * YD, defense=True)     # 1.6 yd: hurry
        self.g.actor(1, 6, 1000.0 + 5 * YD, 2000.0, defense=True)                  # 5 yd: nothing
        inactive = self.g.actor(1, 7, 1000.0, 2000.0, defense=True)
        self.g.m.put(inactive + 0x48, 1)                                           # skipped like the game's own scan
        self.shed(lt, de_hit)
        sp = self.g.run(0x2DB2CA, 0x2DAF10, {"ESI": qb}, stack=(0x12345,))
        self.assertEqual(self.g.m.get(self.g.m.reg("ESP")), 0x2DB2CF)              # the call's own return
        self.assertEqual(self.g.m.get(self.g.m.reg("ESP") + 4), 0x12345)
        self.assertEqual(self.g.m.reg("ESI"), qb)
        self.assertEqual(self.g.counts(self.g.pcode(1, 4)), [1, 1, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(1, 5)), [1, 0, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(1, 6)), [0, 0, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(1, 7)), [0, 0, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(0, 30)), [0, 0, 1, 1, 0])
        self.assertEqual(self.g.diag("last_defenders"), 3)
        self.assertAlmostEqual(self.g.diag("last_min_mm"), 0.6 * YD, delta=1)
        del sp

    def test_a_shed_from_an_earlier_play_is_not_charged(self):
        qb = self.g.actor(0, 1, 0, 0, defense=False)
        lt = self.g.actor(0, 30, 0, 0, defense=False)
        de = self.g.actor(1, 4, 0.5 * YD, 0, defense=True)
        self.shed(lt, de)
        self.g.m.put(0x00E53804, 8)                    # the next play
        self.g.run(0x2DB2CA, 0x2DAF10, {"ESI": qb}, stack=(0,))
        self.assertEqual(self.g.counts(self.g.pcode(1, 4)), [1, 1, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(0, 30)), [0, 0, 0, 0, 0])

    def test_both_sack_paths_credit_sacker_and_beaten_blocker(self):
        rt = self.g.actor(0, 31, 0, 0, defense=False)
        de = self.g.actor(1, 9, 0, 0, defense=True)
        self.shed(rt, de)
        entry = self.g.m.HEAP + 0x4E000
        self.g.m.put(entry + 0x24, self.g.live(1, 9))
        self.g.m.hook(0xA7CD0, lambda m: entry if m.reg("EDX") == 5 else 0)   # substituted: the play's role lookup
        self.g.run(0xCE32A, 0xCC160, {"ECX": 0x77000, "EAX": 3})
        self.assertEqual(self.g.counts(self.g.pcode(1, 9)), [1, 1, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(0, 31)), [1 - 1, 0, 1, 1, 1])
        self.assertEqual((self.g.m.reg("ECX"), self.g.m.reg("EAX")), (0x77000, 3))
        self.g.run(0xCE2A4, 0xCC1F0, {"EDI": entry, "EAX": 4})
        self.assertEqual(self.g.counts(self.g.pcode(1, 9)), [2, 2, 0, 0, 0])
        self.assertEqual(self.g.counts(self.g.pcode(0, 31)), [0, 0, 2, 2, 2])
        self.assertEqual(self.g.diag("sacks"), 2)

    def test_reset_clears_everything_then_runs_the_log_reset(self):
        qb = self.g.actor(0, 1, 0, 0, defense=False)
        self.g.actor(1, 4, 0.2 * YD, 0, defense=True)
        self.g.run(0x2DB2CA, 0x2DAF10, {"ESI": qb}, stack=(0,))
        self.assertEqual(self.g.diag("live"), 1)
        for site in (0xA78EF, 0x10B427):
            self.g.run(site, 0xCCE00, {"EAX": 0x55})
            self.assertEqual(self.g.m.reg("EAX"), 0x55)
            self.assertEqual(bytes(self.g.m.uc.mem_read(self.g.data, prs.STATE_SIZE)), bytes(prs.STATE_SIZE))


class Commit:
    """A club of synthetic players with native history, a team object and live records for one side."""

    def __init__(self, game, positions, *, side=0, played=True, ratings=None):
        from tests.mod_editor.test_nfl2k5_honors import word
        self.g = game
        m = game.m
        self.players = m.roster([(2, [word(0, 1, 5)]) for _ in positions])
        self.club = m.HEAP + 0x48000
        self.team = m.HEAP + 0x49000
        m.uc.mem_write(self.team, bytes(0x200))
        m.put8(self.team + 0x11C, len(positions))
        self.stats = m.HEAP + 0x4A000
        for i, (p, pos) in enumerate(zip(self.players, positions)):
            m.put(self.club + 4 * i, p)
            m.put8(p + 0x35, pos)
            r = (ratings or {}).get(i, {})
            m.put8(p + 0x48, r.get("pass_rush", 70))
            m.put8(p + 0x46, r.get("pass_block", 70))
            m.put(p + 0x28, (r.get("rank", 0) & 7) << 10)
            rec = game.live(side, i)
            holder = self.stats + 0x100 * i
            obj = holder + 0x10
            m.uc.mem_write(holder, bytes(0x100))
            m.put(rec + 0x30, holder)
            m.put(holder, obj)
            m.put(obj, 1 if played else 0)                 # [stats] != 0: played this game (selector 99)
            if "half_sacks" in r:
                blk = holder + 0x80
                m.uc.mem_write(obj + 0x24, struct.pack("<f", 1.0))
                m.put(obj + 0x28, blk)
                m.put8(blk + 4, r["half_sacks"])
            if "sacked" in r:
                blk = holder + 0xA0
                m.uc.mem_write(obj + 0x04, struct.pack("<f", 1.0))
                m.put(obj + 0x08, blk)
                m.put8(blk + 0x23, r["sacked"])
        self.side = side

    def run(self):
        g = self.g
        sp = g.run(0x134E1F, 0x134E26, {"EDI": self.team, "ESI": self.club},
                   stack=(0, 0, 0, 0, 0, self.side), budget=5_000_000)
        assert g.m.reg("EDX") == 0x4C and g.m.get(g.m.reg("ESP")) == 0 and g.m.reg("ESP") == sp - 4
        return [[g.m.call(0x14EE40, ecx=p, edx=f, budget=100_000) & 0xFFFF for f in range(106, 111)]
                for p in self.players]


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class CommitTests(unittest.TestCase):
    def setUp(self):
        data = patched()
        if data is None:
            self.skipTest("pinned USA retail XBE is not available")
        self.g = Game(data)

    def test_played_game_commits_the_live_counters_and_clears_them(self):
        c = Commit(self.g, [16, 13, 3])
        self.g.m.put(self.g.data, 1)                     # live
        base = self.g.data + prs.STATE_COUNTERS_OFF
        self.g.m.uc.mem_write(base + 5 * self.g.pcode(0, 0), bytes([4, 2, 0, 0, 0]))
        self.g.m.uc.mem_write(base + 5 * self.g.pcode(0, 1), bytes([0, 0, 3, 1, 1]))
        self.assertEqual(c.run(), [[4, 2, 0, 0, 0], [0, 0, 3, 1, 1], [0, 0, 0, 0, 0]])
        self.assertEqual(self.g.counts(self.g.pcode(0, 0)), [0, 0, 0, 0, 0])
        self.assertEqual(self.g.m.get(self.g.data), 1, "side 0 keeps the live flag for side 1")
        again = c.run()                                  # a second commit adds nothing (counters were consumed)
        self.assertEqual(again[0], [4, 2, 0, 0, 0])

    def test_side_one_commit_resets_the_game_state(self):
        c = Commit(self.g, [16], side=1)
        self.g.m.put(self.g.data, 1)
        self.g.m.uc.mem_write(self.g.data + prs.STATE_COUNTERS_OFF + 5 * self.g.pcode(1, 0), bytes([1, 0, 0, 0, 0]))
        self.assertEqual(c.run()[0], [1, 0, 0, 0, 0])
        self.assertEqual(bytes(self.g.m.uc.mem_read(self.g.data, prs.STATE_SIZE)), bytes(prs.STATE_SIZE))

    def test_simulated_game_draws_from_ratings_and_the_engine_sacks(self):
        totals = {"elite": [0, 0], "weak": [0, 0], "sacker": [0, 0]}
        ol = [0, 0, 0]
        games = 60
        for week in range(games):
            g = Game(patched())
            g.m.uc.mem_write(0xE576B4, bytes([week]))
            c = Commit(g, [16, 16, 15, 14, 13, 12, 0], ratings={
                0: {"pass_rush": 95}, 1: {"pass_rush": 58}, 2: {"pass_rush": 70, "half_sacks": 4},
                3: {"pass_block": 99}, 4: {"pass_block": 55}, 5: {"pass_block": 75}, 6: {"sacked": 3}})
            rows = c.run()
            for key, i in (("elite", 0), ("weak", 1), ("sacker", 2)):
                totals[key][0] += rows[i][0]
                totals[key][1] += rows[i][1]
            for k in range(3):
                ol[k] += sum(rows[3 + j][2 + k] for j in range(3))
            self.assertEqual(rows[6], [0, 0, 0, 0, 0])
            self.assertGreaterEqual(rows[2][0], 2)          # the engine's two sacks are pressures
            self.assertGreaterEqual(rows[2][1], 2)          # and QB hits
            for r in rows[3:6]:
                self.assertLessEqual(r[4], r[3])            # sacks allowed are QB hits allowed
                self.assertLessEqual(r[3], r[2])            # which are pressures allowed
        elite, weak = totals["elite"][0] / games, totals["weak"][0] / games
        # b780 b5-sim, PFF level: an elite edge (Pass Rush 95) expects 1.2 x 3.05 = 3.66 non-sack pressures a game
        # (about 62 a 17-game season before his sacks), a weak one (58) 1.2 x 0.46 = 0.55
        self.assertGreater(elite, 2.9)
        self.assertLess(elite, 4.5)
        self.assertLess(weak, 1.0)
        self.assertGreater(elite, 3.0 * weak)
        self.assertLess(totals["elite"][1], totals["elite"][0])   # QB hits stay a third of the non-sack pressures
        self.assertGreater(totals["elite"][1], 0.2 * totals["elite"][0])
        self.assertGreater(ol[0] / games, 7.0)             # I10: PFF-calibrated OL pressures/game (~10.0 x f + half the sacks)
        self.assertLess(ol[0] / games, 14.0)
        self.assertGreater(ol[2], 0)

    def test_draws_are_deterministic_and_skip_players_who_did_not_play(self):
        rows = []
        for _ in range(2):
            g = Game(patched())
            rows.append(Commit(g, [16, 16], ratings={0: {"pass_rush": 95}, 1: {"pass_rush": 95}}).run())
        self.assertEqual(rows[0], rows[1])
        g = Game(patched())
        self.assertEqual(Commit(g, [16, 13], played=False).run(), [[0] * 5, [0] * 5])


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class CardTests(unittest.TestCase):
    def setUp(self):
        data = patched()
        if data is None:
            self.skipTest("pinned USA retail XBE is not available")
        self.data = data
        self.g = Game(data)
        self.lay = prs.read_only_layout(self.g.ro)

    def card(self, position):
        from tests.mod_editor.test_nfl2k5_honors import word
        m = self.g.m
        p = m.roster([(3, [word(106, 1, 7), word(106, 2, 11), word(110, 2, 2), word(0, 2, 16)])])[0]
        m.put8(p + 0x35, position)
        m.put(0x00C90248, p)
        pushes = []
        m.hook(0x6E390, lambda mm: pushes.append(mm.reg("EDX")), pop=0)   # substituted: the screen push
        self.g.run(0x320B90, m.STOP, {}, stack=(m.STOP, 0x1234))
        return p, pushes

    def test_every_position_gets_its_sheet_and_list(self):
        for pos, field, lst, screen in ((13, 0x535A2C, "list_ol", 0x5365A8), (12, 0x535A2C, "list_ol", 0x5365A8),
                                        (14, 0x535A2C, "list_ol", 0x5365A8), (16, 0x535A2C, "list_def", 0x5365A8),
                                        (4, 0x535A2C, "list_def", 0x5365A8), (3, 0x53592C, "list_wr", 0x536340),
                                        (9, 0x53592C, "list_wr", 0x536340), (7, 0x53582C, "list_rb", 0x5360D8)):
            _p, pushes = self.card(pos)
            self.assertEqual(pushes, [screen], pos)
            self.assertEqual(self.g.m.get(field), self.lay[lst], pos)
        _p, pushes = self.card(0)                          # QB: retail screen, no list change by this owner
        self.assertEqual(pushes, [0x535E70])

    def test_lists_carry_the_new_columns_in_order(self):
        image = XbeImage(self.data)

        def cols(key):
            words = struct.unpack_from("<15I", image.read(self.lay[key] + 0x9C, 60))
            return list(words[:words.index(0)])

        self.assertEqual(cols("list_wr")[:3], [prs.YR, prs.GAMES, self.lay["d_tgt"]])
        rb = cols("list_rb")
        self.assertEqual(rb[rb.index(self.lay["d_tgt"]) + 1], prs.REC)
        d = cols("list_def")
        self.assertEqual(d[d.index(prs.SACK) + 1: d.index(prs.SACK) + 3], [self.lay["d_prs"], self.lay["d_qbh"]])
        self.assertEqual(cols("list_ol"), [prs.YR, prs.GAMES, self.lay["d_pa"], self.lay["d_ha"], self.lay["d_sa"]])
        for key, abbr, long_name, sid in prs.COLUMNS:
            desc = image.read(self.lay["d_" + key], 0xB0)
            self.assertEqual(struct.unpack_from("<I", desc, 0xA0)[0], sid)
            self.assertEqual(image.read(struct.unpack_from("<I", desc, 0x70)[0], 2 * len(abbr)).decode("utf-16-le"), abbr)

    def test_card_text_reads_season_years_ago_and_total_and_blanks_imported_seasons(self):
        # b780 b5-sim: the card's new columns are text columns; a season from before the franchise began is blank
        m = self.g.m
        p, _ = self.card(16)
        trampoline, res = m.HEAP + 0x47000, m.HEAP + 0x47100
        m.uc.mem_write(trampoline, b"\xe8" + struct.pack("<i", self.g.at["prs_card_text"] - (trampoline + 5))
                       + b"\xa3" + struct.pack("<I", res) + b"\xc3")

        def text(bank, field, seasons=2):
            m.put(0x00C90254, bank)                    # row 0's bank
            m.put(0x00E576B8, seasons)                 # franchise seasons played before this one
            m.call(trampoline, ecx=0, edx=field)
            return m.wide(m.get(res))

        # years pro 3: the current season is slot 3, one season ago slot 2, two seasons ago slot 1
        self.assertEqual(text(11, 106), "0")           # this season: nothing yet, a franchise season shows 0
        self.assertEqual(text(12, 106), "11")
        self.assertEqual(text(13, 106), "7")
        self.assertEqual(text(9, 106), "18")           # Total: 7 + 11
        self.assertEqual(text(12, 110), "2")
        self.assertEqual(text(13, 110, seasons=2), "0")   # two seasons ago inside the franchise: a real 0
        self.assertEqual(text(13, 110, seasons=1), "")    # two seasons ago, before the franchise began: blank
        self.assertEqual(text(14, 106, seasons=0), "")
        self.assertEqual(text(13, 106, seasons=0), "7")   # a value that exists always shows
        self.assertEqual(text(12, prs.TARGETS_SELECTOR, seasons=0), "")   # TGT (field 50) of an imported season
        self.assertEqual(text(9, prs.TARGETS_SELECTOR), "0")
        self.assertEqual(text(12, 50 + 0x80, seasons=0), "")             # not a column of this owner: blank before
        del p

    def test_pre_history_veterans_blank_folded_and_total_while_rookies_show_all_rows_and_console_stack(self):
        # b81 stream-career fail-first: old b81prev displays partial 1-year TGT (201) next to career REC (689) on a
        # veteran's folded "pre 2026" row and Total: (555 < 979), and partial PRS/QBH/PA/HA/SA for veteran DEF/OL.
        # Fixed runtime blanks folded/Total for pre-franchise veterans, never displays TGT < REC, preserves full display
        # for 2026+ rookies (yp <= seasons + 1), and works on an Xbox console 0xD00xxxxx stack.
        from mod_editor.core import nfl2k5_pass_rush_stats_code_b81prev as b81prev
        from mod_editor.core import nfl2k5_rdata_sites as rdata, nfl2k5_xbe_space as space
        FOLDED = 0x40000000
        END = 0x80000000

        def mkword(field, slot, val, *, folded=False, end=False):
            return ((FOLDED if folded else 0) | (END if end else 0)
                    | ((slot & 31) << 23) | ((field & 127) << 16) | (val & 0xFFFF))

        def run_text(g, player_words, yp, bank, sid, seasons, *, hi_stack=False):
            m = g.m
            p = m.HEAP + 0x48000
            stream = m.HEAP + 0x48100
            m.uc.mem_write(p, bytes(0x54))
            m.put(p + 0x24, (yp & 31) << 8)
            m.put(p + 0x2C, stream)
            ws = list(player_words)
            ws[-1] |= END
            m.uc.mem_write(stream, struct.pack(f"<{len(ws)}I", *ws))
            m.put(0x00C90248, p)
            m.put(0x00C90254, bank)
            m.put(0x00E576B8, seasons)
            trampoline, res = m.HEAP + 0x47000, m.HEAP + 0x47100
            m.uc.mem_write(trampoline, b"\xe8" + struct.pack("<i", g.at["prs_card_text"] - (trampoline + 5))
                           + b"\xa3" + struct.pack("<I", res) + b"\xc3")
            if hi_stack:
                from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_ECX, UC_X86_REG_EDX
                hi = 0xD0020000
                try:
                    m.uc.mem_map(hi, 0x10000)
                except Exception:
                    pass
                esp = hi + 0xF000
                m.uc.mem_write(esp, struct.pack("<I", m.STOP))
                m.uc.reg_write(UC_X86_REG_ESP, esp)
                m.uc.reg_write(UC_X86_REG_ECX, 0)
                m.uc.reg_write(UC_X86_REG_EDX, sid)
                m.uc.emu_start(trampoline, m.STOP)
            else:
                m.call(trampoline, ecx=0, edx=sid)
            return m.wide(m.get(res))

        # Veteran WR (Ja'Marr Chase shape in 2028, yp=7, seasons=2): 2028 (slot 7), 2027 (slot 6), folded pre 2026 (slot 5)
        chase_words = [
            mkword(0, 7, 17), mkword(12, 7, 150), mkword(50, 7, 180),
            mkword(0, 6, 14), mkword(12, 6, 140), mkword(50, 6, 174),
            mkword(0, 5, 95, folded=True), mkword(12, 5, 689, folded=True), mkword(50, 5, 201, folded=True),
        ]
        # Fail-first on old b81prev: shows TGT 201 < REC 689 on pre 2026 and TGT 555 < REC 979 on Total:
        old_img, _ = space.apply(retail(), prs.REQUESTS, scaleout=True)
        oa = prs.allocations(old_img)
        ocv, orv, odv = [oa[k]["va"] for k in ("code", "read_only", "data")]
        old_img, _ = space.install_read_only(old_img, prs.OWNER,
                                             prs.read_only_bytes(XbeImage(old_img), ocv, orv, prs.source_lists(old_img), b81prev))
        old_img, _ = space.install_code(old_img, prs.OWNER, prs.code_for(ocv, odv, orv, b81prev))
        old_img, _ = rdata.apply(old_img, prs.sites(ocv, b81prev) + prs.data_edits(ocv, orv, b81prev), prs.OWNER)
        old_g = Game(old_img)
        old_g.at = prs.labels(ocv, b81prev)
        self.assertEqual(run_text(old_g, chase_words, 7, 13, prs.TARGETS_SELECTOR, 2), "201")
        self.assertEqual(run_text(old_g, chase_words, 7, 9, prs.TARGETS_SELECTOR, 2), "555")

        # Fixed runtime: veteran WR blanks folded pre 2026 and Total:, shows franchise seasons 2028 and 2027
        self.assertEqual(run_text(self.g, chase_words, 7, 11, prs.TARGETS_SELECTOR, 2), "180")
        self.assertEqual(run_text(self.g, chase_words, 7, 12, prs.TARGETS_SELECTOR, 2), "174")
        self.assertEqual(run_text(self.g, chase_words, 7, 13, prs.TARGETS_SELECTOR, 2, hi_stack=True), "")
        self.assertEqual(run_text(self.g, chase_words, 7, 9, prs.TARGETS_SELECTOR, 2, hi_stack=True), "")

        # Veteran DEF (PRS/QBH) and OL (PA/HA/SA) blank folded pre-row and Total:, show franchise seasons
        vet_def = [mkword(0, 7, 17), mkword(106, 7, 65), mkword(107, 7, 22),
                   mkword(0, 5, 110, folded=True), mkword(106, 5, 40, folded=True), mkword(107, 5, 12, folded=True)]
        self.assertEqual(run_text(self.g, vet_def, 7, 11, 106, 2), "65")
        self.assertEqual(run_text(self.g, vet_def, 7, 13, 106, 2), "")
        self.assertEqual(run_text(self.g, vet_def, 7, 9, 106, 2), "")
        self.assertEqual(run_text(self.g, vet_def, 7, 9, 107, 2), "")

        vet_ol = [mkword(0, 7, 17), mkword(108, 7, 9), mkword(109, 7, 5), mkword(110, 7, 2),
                  mkword(0, 5, 140, folded=True), mkword(108, 5, 11, folded=True)]
        self.assertEqual(run_text(self.g, vet_ol, 7, 11, 108, 2), "9")
        self.assertEqual(run_text(self.g, vet_ol, 7, 13, 108, 2), "")
        self.assertEqual(run_text(self.g, vet_ol, 7, 9, 108, 2), "")

        # 2026 rookie (yp == seasons + 1) keeps ALL rows including folded pre YYYY and Total:
        rookie_wr = [
            mkword(0, 5, 17), mkword(12, 5, 80), mkword(50, 5, 115),
            mkword(0, 4, 17), mkword(12, 4, 75), mkword(50, 4, 110),
            mkword(0, 3, 45, folded=True), mkword(12, 3, 180, folded=True), mkword(50, 3, 260, folded=True),
        ]
        self.assertEqual(run_text(self.g, rookie_wr, 5, 11, prs.TARGETS_SELECTOR, 4), "115")
        self.assertEqual(run_text(self.g, rookie_wr, 5, 13, prs.TARGETS_SELECTOR, 4), "260")
        self.assertEqual(run_text(self.g, rookie_wr, 5, 9, prs.TARGETS_SELECTOR, 4), "485")

        # Belt-and-suspenders: TGT < REC on any individual row is always blanked
        corrupt_row = [mkword(0, 3, 17), mkword(12, 3, 90), mkword(50, 3, 40)]
        self.assertEqual(run_text(self.g, corrupt_row, 3, 11, prs.TARGETS_SELECTOR, 2), "")

    def test_card_columns_are_text_columns_through_the_owner(self):
        image = XbeImage(self.data)
        for key, *_rest in prs.COLUMNS:
            d = image.read(self.lay["d_" + key], 0xB0)
            self.assertEqual(struct.unpack_from("<I", d, 0x00)[0], prs.CARD_TEXT_TYPE, key)
            self.assertEqual(struct.unpack_from("<I", d, 0x0C)[0], 0x200B3, key)
            self.assertEqual(struct.unpack_from("<I", d, 0x08)[0], self.g.at["prs_card_text"], key)


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class LeadersTests(unittest.TestCase):
    """League Leaders: PRS, QBH and SA take the blocked-kick slots in place; the getter reads the native banks."""

    LISTS = ((0x547C2C, 18), (0x548224, 19), (0x548854, 23), (0x548E6C, 18))

    def setUp(self):
        self.retail, self.data = retail(), patched()
        if self.data is None:
            self.skipTest("pinned USA retail XBE is not available")
        self.lay = prs.read_only_layout(prs.allocations(self.data)["read_only"]["va"])

    def test_only_the_blocked_kick_slots_change(self):
        before, after = XbeImage(self.retail), XbeImage(self.data)
        slots = {va: key for va, _old, key in prs.LEADER_SLOTS}
        for start, words in self.LISTS:
            old = struct.unpack(f"<{words}I", before.read(start, 4 * words))
            new = struct.unpack(f"<{words}I", after.read(start, 4 * words))
            for i, (o, n) in enumerate(zip(old, new)):
                va = start + 4 * i
                if va in slots:
                    self.assertIn(o, (prs.FBK, prs.XBK, prs.PBK))
                    self.assertEqual(n, self.lay["ld_" + slots[va]], hex(va))
                else:
                    self.assertEqual(o, n, hex(va))
            self.assertEqual(new[-1], 0)
        self.assertEqual(sorted({k for _v, _o, k in prs.LEADER_SLOTS}), ["prs", "qbh", "sa"])

    def test_columns_are_the_native_leader_column_with_new_headers(self):
        image = XbeImage(self.data)
        fbk = image.read(prs.FBK, 0xB0)
        for key, abbr, field in (("prs", "PRS", 106), ("qbh", "QBH", 107), ("sa", "SA", 110)):
            d = image.read(self.lay["ld_" + key], 0xB0)
            self.assertEqual(struct.unpack_from("<I", d, 0x0C)[0], 0x307BA)
            self.assertEqual(struct.unpack_from("<I", d, 0x08)[0], prs.labels(prs.allocations(self.data)["code"]["va"])["prs_leader_value"])
            self.assertEqual(struct.unpack_from("<I", d, 0xA0)[0], field)
            self.assertEqual(image.read(struct.unpack_from("<I", d, 0x70)[0], 2 * len(abbr)).decode("utf-16-le"), abbr)
            changed = {0x08, 0x70, 0x88, 0xA0} | ({0x20, 0x38} if key == "sa" else set())
            same = [i for i in range(0, 0xB0, 4) if i not in changed]
            self.assertEqual([d[i:i + 4] for i in same], [fbk[i:i + 4] for i in same])

    def test_getter_reads_season_years_ago_and_career(self):
        from tests.mod_editor.test_nfl2k5_honors import word
        g = Game(self.data)
        m = g.m
        p = m.roster([(3, [word(106, 3, 9), word(106, 2, 4), word(110, 3, 2), word(107, 1, 5)])])[0]
        getter = struct.unpack_from("<I", XbeImage(self.data).read(self.lay["ld_prs"], 0xB0), 0x08)[0]
        tramp, res = m.HEAP + 0x47000, m.HEAP + 0x47100

        def value(bank, field):
            m.uc.mem_write(tramp, b"\x68" + struct.pack("<I", bank) + b"\xe8" + struct.pack("<i", getter - (tramp + 10))
                           + bytes.fromhex("d91d") + struct.pack("<I", res) + b"\xc3")
            m.uc.ctl_remove_cache(tramp, tramp + 32)
            m.call(tramp, ecx=p, edx=field)
            return m.float_at(res)

        self.assertEqual(value(11, 106), 9.0)       # this season (slot 3)
        self.assertEqual(value(10, 106), 9.0)
        self.assertEqual(value(12, 106), 4.0)       # last season
        self.assertEqual(value(9, 106), 13.0)       # career
        self.assertEqual(value(11, 110), 2.0)
        self.assertEqual(value(13, 107), 5.0)
        self.assertEqual(value(0, 106), 0.0)        # live-game banks: counters land at the commit
        self.assertEqual(value(11, 50), 0.0)        # not this owner's field



@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class LeaderRankingTests(unittest.TestCase):
    """b780 b5-sim: the stats sheets pick and rank rows with 0x3216A0 ("has this stat") and 0x3216C0 (the sort value),
    keyed by the column's stat id. Ids 106-110 fell to native selectors without a history field, so League Leaders
    ranked PRS by the category's qualifier (tackles). Both getters now read this owner's fields for those ids."""

    def setUp(self):
        self.retail, self.data = retail(), patched()
        if self.data is None:
            self.skipTest("pinned USA retail XBE is not available")
        self.lay = prs.read_only_layout(prs.allocations(self.data)["read_only"]["va"])

    def test_the_league_leaders_builder_uses_the_hooked_getters(self):
        image = XbeImage(self.data)
        at = prs.labels(prs.allocations(self.data)["code"]["va"])
        for va, fn in ((0x321DE6, "prs_shortlist_value"), (0x321CEC, "prs_shortlist_eligible")):
            self.assertEqual(image.read(va, 5), b"\xe8" + struct.pack("<i", at[fn] - (va + 5)))
        for va, entry in ((0x3216A0, "prs_leader_a"), (0x3216C0, "prs_leader_c")):
            raw = image.read(va, 6)
            self.assertEqual(raw[0], 0xE9)
            self.assertEqual(va + 5 + struct.unpack_from("<i", raw, 1)[0], at[entry])
            self.assertEqual(raw[5], 0x90)

    def _value(self, m, fn, player, field, bank):
        tramp, res = m.HEAP + 0x47000, m.HEAP + 0x47100
        m.uc.mem_write(res, struct.pack("<f", -1.0))
        m.uc.mem_write(tramp, b"\x68" + struct.pack("<I", bank) + b"\xe8" + struct.pack("<i", fn - (tramp + 10))
                       + bytes.fromhex("d91d") + struct.pack("<I", res) + b"\xc3")
        m.uc.ctl_remove_cache(tramp, tramp + 32)
        m.call(tramp, ecx=player, edx=field)
        return m.float_at(res)

    def test_getters_read_this_owners_fields_and_leave_every_other_id_to_the_retail_code(self):
        from tests.mod_editor.test_nfl2k5_honors import word
        g = Game(self.data)
        m = g.m
        p = m.roster([(3, [word(106, 3, 9), word(107, 3, 4), word(110, 3, 2), word(108, 2, 5), word(109, 1, 1)])])[0]
        native = []
        stub = m.HEAP + 0x47200
        m.uc.mem_write(stub, bytes.fromhex("d9eec20400"))   # fldz; ret 4: stands in for the retail reader's answer

        def at_native(_uc, _address, _size, _data):     # the retail stat reader: record the id and the bank it got
            native.append((m.reg("ECX"), m.reg("EDX"), m.get(m.reg("ESP") + 4)))
            m.reg("EIP", stub)
        m.uc.hook_add(m.u.UC_HOOK_CODE, at_native, begin=0xCB240, end=0xCB240)
        for fn in (0x3216A0, 0x3216C0):
            self.assertEqual(self._value(m, fn, p, 106, 11), 9.0)      # this season
            self.assertEqual(self._value(m, fn, p, 107, 10), 4.0)
            self.assertEqual(self._value(m, fn, p, 110, 11), 2.0)
            self.assertEqual(self._value(m, fn, p, 108, 12), 5.0)      # last season
            self.assertEqual(self._value(m, fn, p, 109, 9), 1.0)       # career
            self.assertEqual(self._value(m, fn, p, 106, 3), 0.0)       # live-game banks: counters land at the commit
        self.assertEqual(native, [], "ids 106-110 never reach the retail reader")
        for field in (105, 111, 50, 0):                                 # every other id: the retail code, untouched
            self._value(m, 0x3216A0, p, field, 11)
            self.assertEqual(native[-1], (p, field, 11))
        self._value(m, 0x3216C0, p, 0xEA + 50, 12)                     # 0x3216C0 still folds ids above 0xE9
        self.assertEqual(native[-1], (p, 50, 12))
        count = len(native)
        self.assertEqual(self._value(m, 0x3216A0, p, 0xEA + 50, 11), 0.0)   # 0x3216A0 still answers 0 above 0xE9
        self.assertEqual(len(native), count)

    def test_native_shortlist_keeps_the_lowest_40_for_each_selected_blocking_stat(self):
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        m = Machine(self.data)
        values = [(i, (i * 17) % 80, 79 - i) for i in range(80)] + [(0, 0, 0)] * 2
        players = m.roster([(3, [word(0, 3, int(i != 80)), *(word(108 + k, 3, v) for k, v in enumerate(vals))])
                            for i, vals in enumerate(values)])
        for i, p in enumerate(players):
            m.put8(p + 0x35, 12 + i % 3 if i != 81 else 16)
        teams = (m.TEAMS, m.TEAMS + 0x200)
        for i, batch in enumerate((players[:41], players[41:])):
            for j, player in enumerate(batch):
                m.put(teams[i] + 4 * j, player)
            m.put8(teams[i] + 0x11C, len(batch))
        m.hook(0xC7D40, lambda mm: len(teams))
        m.hook(0xC4C50, lambda mm: teams[mm.reg("ECX")])
        obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
        m.uc.mem_write(ids, struct.pack("<6I", 0, 0, 0, 108, 109, 110))
        for off, value in ((0, 3), (0x44, ids), (0x60, 11), (0x64, 6), (0xA0, 6)):
            m.put(obj + off, value)
        for k in range(3):
            with self.subTest(field=108+k):
                m.put(obj + 0xC0, 3 + k)
                m.call(0x321D40, stack=(obj,))
                rows = [m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))]
                expected = sorted(range(80), key=lambda i: values[i][k])[:40]
                self.assertEqual(set(rows), {players[i] for i in expected})
                getter = prs.labels(prs.allocations(self.data)["code"]["va"])["prs_leader_value"]
                self.assertEqual(sorted(self._value(m, getter, p, 108+k, 11) for p in rows), list(range(40)))

    def test_qualifying_linemen_need_half_of_their_clubs_games(self):
        """Full-season starters and one-game fill-ins at weeks 1, 9 and 18 and in the playoffs. The save keeps games
        played (field 0) as a lineman's only opportunity count; the floor is half his club's completed games."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        GRID, WEEKS_BYTE, CLASS = 0xE57C40, 0x5151C4, 0xBD7F98

        def grid(m, regular, playoffs):
            cells = bytearray(22 * 17 * 8)
            for club, games in enumerate(regular):            # club 0 against club 1, then against club 2
                for row in range(games):
                    cell = (row * 17 + 1 + club) * 8
                    cells[cell:cell + 3] = bytes((3, club, 2 + club))
            for club, games in enumerate(playoffs):
                for row in range(games):
                    cell = ((18 + row) * 17 + 1 + club) * 8
                    cells[cell:cell + 3] = bytes((3, club, 2 + club))
            m.uc.mem_write(GRID, bytes(cells))

        scenarios = (("week 1", (1, 1), (0, 0), False, {0: 1, 1: 1}),
                     ("week 9", (9, 8), (0, 0), False, {0: 8, 1: 7}),
                     ("week 18", (17, 17), (0, 0), False, {0: 14, 1: 14}),
                     ("playoffs", (17, 17), (3, 1), True, {0: 3, 1: 1}))
        for label, regular, playoffs, post, floor in scenarios:
            with self.subTest(label):
                m = Machine(self.data)
                m.put8(WEEKS_BYTE, 18)
                m.put(CLASS, int(post))
                grid(m, regular, playoffs)
                specs = []                                   # (club, games, sacks allowed, role)
                for club in (0, 1):
                    full = (playoffs if post else regular)[club]
                    specs += [(club, full, 1 + i, "starter") for i in range(5)]
                    specs += [(club, 1, 0, "fill-in") for _ in range(3)]
                    specs += [(club, floor[club], 2, "at the floor"), (club, floor[club] - 1, 0, "below the floor")]
                players = m.roster([(3, [word(0, 3, g, post=post), word(110, 3, sa, post=post)])
                                    for _club, g, sa, _role in specs])
                teams = (m.TEAMS, m.TEAMS + 0x1F4)
                for club in (0, 1):
                    mine = [p for p, spec in zip(players, specs) if spec[0] == club]
                    for j, p in enumerate(mine):
                        m.put(teams[club] + 4 * j, p)
                        m.put8(p + 0x35, 12 + j % 3)
                    m.put8(teams[club] + 0x11C, len(mine))
                m.hook(0xC7D40, lambda mm: 2)
                m.hook(0xC4C50, lambda mm: teams[mm.reg("ECX")] if mm.reg("ECX") < 2 else 0)
                obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
                m.uc.mem_write(ids, struct.pack("<6I", 0, 0, 0, 108, 109, 110))
                for off, value in ((0, 3), (0x44, ids), (0x60, 11), (0x64, 6), (0xA0, 6), (0xC0, 5)):
                    m.put(obj + off, value)
                m.call(0x321D40, stack=(obj,))
                rows = {m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))}
                expected = {p for p, (club, games, _sa, _role) in zip(players, specs)
                            if games >= 1 and games >= floor[club]}
                self.assertEqual(rows, expected)
                roles = {role for p, (_c, _g, _s, role) in zip(players, specs) if p in rows}
                self.assertIn("starter", roles)
                self.assertEqual("fill-in" in roles, label == "week 1" or post)
                if label == "week 18":
                    # the career view: half the games of the busiest lineman (17), the same linemen qualify
                    m.put(obj + 0x60, 9)
                    m.call(0x321D40, stack=(obj,))
                    self.assertEqual({m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))}, expected)

    def test_last_seasons_cutoff_follows_the_clubs_lists(self):
        """Last season, 32 clubs of 53: one lineman played 17 games, the next 16, one 13. With the 17-game man (or any
        man who came for him) the floor is 14; without him it is 13. The same bank, class, stage, season and completed
        games every time; the game's own two functions take a man off a club's list and put one on it."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        REMOVE, APPEND, YEARS_AGO = 0xC3EB0, 0xC3EE0, 0x14EF20
        m = Machine(self.data)
        m.put8(0x5151C4, 18)
        m.put(0xBD7F98, 0), m.put(0xE576B8, 1)                  # regular season; one season of this franchise is complete
        games = [17, 13] + [16] * 8 + [5] * 246                 # 8 linemen a club; the rest play elsewhere
        men = m.roster([(4, [word(0, 3, g), word(108, 3, i % 60)]) for i, g in enumerate(games)] + [(4, [word(0, 3, 17)])])
        most, thirteen, free, other = men[0], men[1], men[256], m.HEAP + 0x72000
        m.put8(other + 0x35, 5)
        for i, p in enumerate(men):
            m.put8(p + 0x35, 12 + i % 3)
        teams = [m.HEAP + 0x8000 + 500 * c for c in range(32)]            # behind the players
        for c, team in enumerate(teams):
            m.uc.mem_write(team, struct.pack("<53I", *men[8 * c:8 * c + 8], *[other] * 45))
            m.put8(team + 0x11C, 53)
        m.hook(0xC7D40, lambda mm: 32)
        m.hook(0xC4C50, lambda mm: teams[mm.reg("ECX")])
        reads = []
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: reads.append(m.reg("ECX")), begin=YEARS_AGO, end=YEARS_AGO)
        obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
        m.uc.mem_write(ids, struct.pack("<6I", 0, 0, 0, 108, 109, 110))
        for off, value in ((0, 3), (0x44, ids), (0x60, 12), (0x64, 6), (0xA0, 6), (0xC0, 3)):
            m.put(obj + off, value)

        def build():
            """The native list; how often a man's games were read."""
            reads.clear()
            m.call(0x321D40, stack=(obj,), budget=50_000_000)
            return {m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))}, len(reads)

        sixteen = set(men[2:10])
        rows, first = build()
        self.assertEqual(rows, {most} | sixteen)
        rows, again = build()
        self.assertEqual(rows, {most} | sixteen)
        self.assertEqual(first - again, 256)                    # the league was counted once, and not again
        m.call(REMOVE, ecx=teams[0], edx=most)                  # he is released
        rows, after = build()
        self.assertEqual(rows, {thirteen} | sixteen)
        self.assertLessEqual(after, first)                      # counted once more, not once for every candidate
        self.assertEqual(build(), (rows, after - 255))
        m.call(APPEND, ecx=teams[0], edx=free)                  # a free agent with 17 games: the cutoff rises
        self.assertEqual(build()[0], {free} | sixteen)
        m.call(REMOVE, ecx=teams[0], edx=free), m.call(APPEND, ecx=teams[0], edx=other)      # one goes, one comes
        self.assertEqual(m.uc.mem_read(teams[0] + 0x11C, 1)[0], 53)
        self.assertEqual(build()[0], {thirteen} | sixteen)

    def test_native_sort_shows_fewest_first_when_selecting_an_allowed_column_and_toggles(self):
        from tests.mod_editor.test_nfl2k5_honors import Machine
        m = Machine(self.data)
        obj, row_ptrs, row_ids, cells = (m.HEAP+n for n in (0x70000, 0x71000, 0x72000, 0x73000))
        for off, value in ((0x3C, row_ptrs), (0x40, row_ids), (0xA0, 6), (0xA4, 3), (0xC0, 5), (0xD4, 3)):
            m.put(obj + off, value)
        for i, value in enumerate((7.0, 0.0, 3.0)):
            row = cells + 0x200*i
            m.put(row_ptrs + 4*i, row)
            m.put(row_ids + 4*i, i)
            cell = row + 5*0x2C
            m.put(cell + 0x24, 0x16F850)                 # retail numeric column comparator installed at 0x173ACC
            m.uc.mem_write(cell+0xC, struct.pack("<f", value))
        event = m.get(self.lay["ld_sa"] + 0x20)
        for expected in ([1, 2, 0], [0, 2, 1], [1, 2, 0]):
            m.call(event, ecx=obj)
            self.assertEqual([m.get(row_ids + 4*i) for i in range(3)], expected)
        for tab in ("tab_ol", "tab_player_ol", "tab_rookie_ol"):
            self.assertEqual(m.get(self.lay[tab] + prs.TAB_SORT_DIRECTION), 0)

    def test_player_stats_and_rookie_watch_use_their_native_team_and_rookie_filters(self):
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        m = Machine(self.data)
        # Played rookie with zero allowed, played veteran, unplayed rookie, played rookie defender,
        # and a veteran with only imported games before this franchise.
        seasons = [1, 3, 1, 1, 4]
        players = m.roster([(n, [word(0, n if i != 4 else 1, int(i != 2)), word(110, n, int(i == 1))])
                            for i, n in enumerate(seasons)])
        for i, p in enumerate(players):
            m.put8(p + 0x35, 16 if i == 3 else 14)
            m.put(m.TEAMS + 4 * i, p)
        m.put8(m.TEAMS + 0x11C, len(players))
        m.put(0xE576B8, 1)
        m.hook(0xC7D40, lambda mm: 1)                       # the league: this one club (the qualifier walks it)
        m.hook(0xC4C50, lambda mm: m.TEAMS if mm.reg("ECX") == 0 else 0)
        obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
        m.put(obj + 0x44, ids)
        m.put(obj + 0x68, m.TEAMS)
        image = XbeImage(self.data)
        for key, tabs, _template in prs.OL_STATS_TABS:
            with self.subTest(view=key):
                tab = struct.unpack("<I", image.read(tabs + 28, 4))[0]
                self.assertEqual(tab, self.lay["tab_" + key + "_ol"])
                self.assertEqual(image.read(tabs + 32, 4), bytes(4))
                self.assertEqual(m.wide(m.get(tab + prs.TAB_TITLE_OFF)), "Offensive Line")
                cols = struct.unpack("<6I", image.read(tab + prs.TAB_HEADER, 24))
                self.assertEqual(cols, (prs.JERSEY, prs.NAME_COLUMN, self.lay["ld_pa"], self.lay["ld_ha"],
                                        self.lay["ld_sa"], 0))
                stat_ids = [m.get(col + 0xA0) for col in cols[:-1]]
                m.uc.mem_write(ids, struct.pack("<5I", *stat_ids))
                m.put(obj + 0xA0, len(stat_ids))
                count, get = m.get(tab + 0x30), m.get(tab + 0x48)
                expected = players[:2] if key == "player" else players[:1]
                for bank in (11, 9):
                    self.assertEqual(m.call(count, ecx=obj, edx=bank), len(expected))
                    self.assertEqual([m.call(get, ecx=obj, edx=i, stack=(bank,)) for i in range(len(expected))], expected)
                self.assertEqual(m.call(count, ecx=obj, edx=14), 0)

    def test_league_leaders_gets_a_defense_copy_and_an_offensive_line_tab(self):
        before, after = XbeImage(self.retail), XbeImage(self.data)
        lay = self.lay
        old = struct.unpack("<10I", before.read(prs.LEADER_TABS, 40))
        new = struct.unpack("<10I", after.read(prs.LEADER_TABS, 40))
        self.assertEqual((old[3], old[7], old[8]), (prs.DEFENSE_TAB, 0, 0))   # retail: seven tabs, terminator, padding
        self.assertEqual(new[:3] + new[4:7], old[:3] + old[4:7])
        self.assertEqual((new[3], new[7], new[8], new[9]), (lay["tab_def"], lay["tab_ol"], 0, old[9]))
        d = after.read(lay["tab_def"], prs.TAB_HEADER + 4 * 21)
        self.assertEqual(d[:prs.TAB_HEADER], before.read(prs.DEFENSE_TAB, prs.TAB_HEADER))   # same filter, sort, rows
        cols = struct.unpack("<21I", d[prs.TAB_HEADER:])
        self.assertEqual(cols[:18], struct.unpack("<18I", before.read(prs.DEFENSE_TAB + prs.TAB_HEADER, 72)))
        self.assertEqual(cols[17], prs.FBK)                            # the blocked field goals are back
        self.assertEqual(cols[18:], (lay["ld_prs"], lay["ld_qbh"], 0))
        o = after.read(lay["tab_ol"], prs.TAB_HEADER + 28)
        header = bytearray(before.read(prs.SPECIAL_TEAMS_TAB, prs.TAB_HEADER))
        self.assertEqual(struct.unpack_from("<I", header, prs.TAB_FILTER_OFF)[0], 6)   # any player with a value
        struct.pack_into("<I", header, prs.TAB_TITLE_OFF, lay["t_ol"])
        struct.pack_into("<II", header, 0x64, 0, 0)
        struct.pack_into("<II", header, 0x7C, 0, 0)
        struct.pack_into("<II", header, prs.TAB_SORT_OFF, lay["sort_ol"], 0)
        self.assertEqual(o[:prs.TAB_HEADER], bytes(header))
        self.assertEqual(struct.unpack("<7I", o[prs.TAB_HEADER:]),
                         (prs.JERSEY, prs.NAME_COLUMN, prs.TEAM_NAME, lay["ld_pa"], lay["ld_ha"], lay["ld_sa"], 0))
        self.assertEqual(after.read(lay["t_ol"], 30), "Offensive Line".encode("utf-16-le") + b"\0\0")
        self.assertEqual(struct.unpack("<2i", after.read(lay["sort_ol"], 8)), (3, -999))
        fbk = after.read(prs.FBK, 0xB0)
        getter = prs.labels(prs.allocations(self.data)["code"]["va"])["prs_leader_value"]
        for key, abbr, field in (("pa", "PA", 108), ("ha", "HA", 109), ("sa", "SA", 110)):
            col = after.read(lay["ld_" + key], 0xB0)
            self.assertEqual(struct.unpack_from("<I", col, 0x08)[0], getter)
            self.assertEqual(struct.unpack_from("<I", col, 0xA0)[0], field)
            self.assertEqual(after.read(struct.unpack_from("<I", col, 0x70)[0], 2 * len(abbr)).decode("utf-16-le"), abbr)
            for event in (0x20, 0x38):
                self.assertEqual(struct.unpack_from("<I", col, event)[0],
                                 prs.labels(prs.allocations(self.data)["code"]["va"])["prs_sort_allowed"])
            same = [i for i in range(0, 0xB0, 4) if i not in (0x08, 0x20, 0x38, 0x70, 0x88, 0xA0)]
            self.assertEqual([col[i:i + 4] for i in same], [fbk[i:i + 4] for i in same])

    def test_rookie_watch_passing_drops_shared_2pt_column_so_zero_attempt_rbs_are_excluded(self):
        """I14: Rookie Watch Passing (0x547918) and Player Stats Passing (0x548B58) ended with shared 2PT (0x544848,
        selector 82 -> field 72), admitting rookie RBs who scored a rushing 2PT with 0 pass attempts."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        image = XbeImage(self.data)
        self.assertEqual(struct.unpack("<I", image.read(0x5479E4, 4))[0], 0)
        self.assertEqual(struct.unpack("<I", image.read(0x548C24, 4))[0], 0)
        m = Machine(self.data)
        # Rookie QB (years_pro=1) with 6 comp / 10 att / 80 yds; rookie RB (years_pro=1) with 0 passing + 1 rushing 2PT
        qb, rb = m.roster([
            (1, [word(0, 1, 5), word(6, 1, 10), word(7, 1, 6), word(8, 1, 80)]),
            (1, [word(0, 1, 5), word(72, 1, 1)]),
        ])
        m.put8(qb + 0x35, 0)
        m.put8(rb + 0x35, 7)
        for j, p in enumerate((qb, rb)):
            m.put(m.TEAMS + 4 * j, p)
        m.put8(m.TEAMS + 0x11C, 2)
        m.hook(0xC7D40, lambda mm: 1)
        m.hook(0xC4C50, lambda mm: m.TEAMS if mm.reg("ECX") == 0 else 0)
        obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
        # Read the actual column descriptors from Rookie Watch Passing (0x547918) until null terminator
        cols = []
        for i in range(15):
            c = struct.unpack("<I", image.read(0x547918 + prs.TAB_HEADER + 4 * i, 4))[0]
            if not c:
                break
            cols.append(c)
        stat_ids = [m.get(c + 0xA0) for c in cols]
        self.assertNotIn(82, stat_ids)
        m.uc.mem_write(ids, struct.pack(f"<{len(stat_ids)}I", *stat_ids))
        m.put(obj + 0x44, ids)
        m.put(obj + 0x68, m.TEAMS)
        m.put(obj + 0xA0, len(stat_ids))
        count_fn = m.get(0x547918 + 0x30)
        get_fn = m.get(0x547918 + 0x48)
        self.assertEqual(m.call(count_fn, ecx=obj, edx=11), 1)
        self.assertEqual(m.call(get_fn, ecx=obj, edx=0, stack=(11,)), qb)

    def test_ol_shortlist_rebuilds_highest_40_on_descending_toggle_and_switches_columns(self):
        """I10 defect 1: toggling descending on League Leaders OL must rebuild the 40-row shortlist with the 40 HIGHEST
        allowed totals, and switching to SA must rebuild for SA rather than re-sorting the 40 lowest-PA linemen."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        image = XbeImage(self.data)
        # tab_ol must not run the premature retail pre-click rebuild (0x321820) before prs_sort_allowed
        self.assertEqual(struct.unpack("<I", image.read(self.lay["tab_ol"] + 0x64, 4))[0], 0)
        self.assertEqual(struct.unpack("<I", image.read(self.lay["tab_ol"] + 0x7C, 4))[0], 0)
        m = Machine(self.data)
        values = [(i, (i * 17) % 80, 79 - i) for i in range(80)]
        players = m.roster([(3, [word(0, 3, 17), *(word(108 + k, 3, v) for k, v in enumerate(vals))])
                            for vals in values])
        for i, p in enumerate(players):
            m.put8(p + 0x35, 12 + i % 3)
        teams = (m.TEAMS, m.TEAMS + 0x200)
        for i, batch in enumerate((players[:40], players[40:])):
            for j, player in enumerate(batch):
                m.put(teams[i] + 4 * j, player)
            m.put8(teams[i] + 0x11C, len(batch))
        m.hook(0xC7D40, lambda mm: len(teams))
        m.hook(0xC4C50, lambda mm: teams[mm.reg("ECX")])
        obj, ids, tab_slot = m.HEAP + 0x70000, m.HEAP + 0x71000, m.HEAP + 0x72000
        m.put(tab_slot, self.lay["tab_ol"])
        m.uc.mem_write(ids, struct.pack("<6I", 0, 0, 0, 108, 109, 110))
        for off, value in ((0, 3), (0x44, ids), (0x5C, tab_slot), (0x60, 11), (0x64, 6), (0xA0, 6),
                           (0xC0, 3), (0xD4, 3), (0xD8, 0)):
            m.put(obj + off, value)
        # Hook 0x174C70 (REFRESH_SHEET) to run the real shortlist builder 0x321D40, and 0x170320 to record (col, dir)
        rebuilt = []
        sorted_calls = []

        def fake_refresh(mm):
            sheet = mm.reg("ECX")
            # Call 0x321D40 in a nested manner by recording that ol_desc is set properly, then running 0x321D40
            rebuilt.append((mm.get(sheet + 0xC0), mm.get(prs.allocations(self.data)["data"]["va"] + 1148)))

        def fake_sort(mm):
            sheet = mm.reg("ECX")
            col = mm.reg("EDX")
            direction = mm.get(mm.reg("ESP") + 4)
            mm.put(sheet + 0xD4, col)
            mm.put(sheet + 0xD8, direction)
            sorted_calls.append((col, direction))

        m.hook(0x174C70, fake_refresh)
        m.hook(0x170320, fake_sort, pop=4)
        sort_fn = prs.labels(prs.allocations(self.data)["code"]["va"])["prs_sort_allowed"]
        # 1) Toggle PA from ascending (0) to descending (1): REFRESH_SHEET runs with ol_desc=1, then sorts (3, 1)
        m.call(sort_fn, ecx=obj)
        self.assertEqual(rebuilt[-1], (3, 1))
        self.assertEqual(sorted_calls[-1], (3, 1))
        # Verify 0x321D40 with ol_desc=1 actually picks the 40 HIGHEST PA (40..79)
        ol_desc_va = prs.allocations(self.data)["data"]["va"] + 1148
        m.put(ol_desc_va, 1)
        m.call(0x321D40, stack=(obj,))
        rows = [m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))]
        self.assertEqual(set(rows), {players[i] for i in range(40, 80)})
        # 2) Toggle PA back to ascending (0): REFRESH_SHEET runs with ol_desc=0, picks 0..39
        m.call(sort_fn, ecx=obj)
        self.assertEqual(rebuilt[-1], (3, 0))
        self.assertEqual(sorted_calls[-1], (3, 0))
        # 3) Switch to SA (col 5): starts ascending (dir=0), then toggles descending (dir=1)
        m.put(obj + 0xC0, 5)
        m.call(sort_fn, ecx=obj)
        self.assertEqual(rebuilt[-1], (5, 0))
        self.assertEqual(sorted_calls[-1], (5, 0))
        m.call(sort_fn, ecx=obj)
        self.assertEqual(rebuilt[-1], (5, 1))
        self.assertEqual(sorted_calls[-1], (5, 1))
        m.put(ol_desc_va, 1)
        m.call(0x321D40, stack=(obj,))
        rows = [m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))]
        # Highest SA are players 0..39 (SA = 79..40)
        self.assertEqual(set(rows), {players[i] for i in range(0, 40)})

    def test_ol_floor_excludes_half_season_backups_and_starters_reach_pff_range(self):
        """I10 defects 2 & 3: 17-game floor is 14 games (80%, not 9), backup C (pos 12 rank 1) gets backup weight,
        and starter PA totals average PFF-level (~25-45/season) rather than ~14/season."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        m = Machine(self.data)
        m.put8(0x5151C4, 18)
        m.put(0xBD7F98, 0)
        cells = bytearray(22 * 17 * 8)
        for row in range(17):
            cell = (row * 17 + 1) * 8
            cells[cell:cell + 3] = bytes((3, 0, 1))
        m.uc.mem_write(0xE57C40, bytes(cells))
        # 17g starter, 14g starter, 13g injured/backup, 9g backup
        players = m.roster([(3, [word(0, 3, g), word(108, 3, 10)]) for g in (17, 14, 13, 9)])
        for j, p in enumerate(players):
            m.put8(p + 0x35, 14)
            m.put(m.TEAMS + 4 * j, p)
        m.put8(m.TEAMS + 0x11C, 4)
        m.hook(0xC7D40, lambda mm: 1)
        m.hook(0xC4C50, lambda mm: m.TEAMS if mm.reg("ECX") == 0 else 0)
        obj, ids = m.HEAP + 0x70000, m.HEAP + 0x71000
        m.uc.mem_write(ids, struct.pack("<6I", 0, 0, 0, 108, 109, 110))
        for off, value in ((0, 3), (0x44, ids), (0x60, 11), (0x64, 6), (0xA0, 6), (0xC0, 3)):
            m.put(obj + off, value)
        m.call(0x321D40, stack=(obj,))
        rows = {m.get(0xC902DC + 4 * r) for r in range(m.get(0xC902D8))}
        self.assertEqual(rows, {players[0], players[1]})
        # Also verify 17-game simulated starter PA totals across a 5-starter + backup-C line
        pa_totals = [0] * 6
        for week in range(17):
            g = Game(self.data)
            g.m.uc.mem_write(0xE576B4, bytes([week]))
            c = Commit(g, [12, 13, 13, 14, 14, 12, 0], ratings={
                0: {"pass_block": 75, "rank": 0}, 1: {"pass_block": 73, "rank": 0}, 2: {"pass_block": 72, "rank": 1},
                3: {"pass_block": 80, "rank": 0}, 4: {"pass_block": 68, "rank": 1},
                5: {"pass_block": 75, "rank": 1},  # backup center!
                6: {"sacked": 2},
            })
            res = c.run()
            for i in range(6):
                pa_totals[i] += res[i][2]
        mean_starter_pa = sum(pa_totals[:5]) / 5.0
        self.assertGreaterEqual(mean_starter_pa, 25.0, f"starter PA too low: {pa_totals}")
        self.assertLessEqual(mean_starter_pa, 50.0, f"starter PA too high: {pa_totals}")
        self.assertLess(pa_totals[5], pa_totals[0] * 0.6, f"backup center got starter weight: {pa_totals}")


if __name__ == "__main__":
    unittest.main()
