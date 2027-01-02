"""Bounded retail instructions and real signed Franchise copies, no game boot."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_franchise_save as fs, nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_weekly_prep as patch, nfl2k5_weekly_prep_save as prep
from tests.nfl2k5_weekly_prep_fixture import Machine, HAVE_UC, older, retail_bytes, signed_save


@unittest.skipUnless(HAVE_UC, "Unicorn is absent; bounded native instruction evidence requires it")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail, cls.save = retail_bytes(), signed_save()
        cls.patched, _ = patch.apply(cls.retail)

    def machine(self, *, cpu=True, remember=True, retail=False):
        payload = self.retail if retail else self.patched if cpu and remember else patch.apply(self.retail, cpu=cpu, remember=remember)[0]
        return Machine(payload, self.save)

    def route_counter(self, m):
        calls = []
        m.leaf(0x2AC4E0, lambda: (calls.append(m.reg("ECX")), m.ret()),
               reason="Count dispatch only; separate tests execute the full native forward/inverse kernels")
        return calls

    def test_db_filter_includes_both_safeties_and_no_unrelated_position(self):
        for retail in (True, False):
            m = self.machine(retail=retail)
            player = m.players(0)[0]
            for position in range(17):
                m.uc.mem_write(player + 0x35, bytes([position]))
                for activity in range(75, 82):
                    self.assertEqual(bool(m.eligible(player, activity)), position in ((4,) if retail else (4, 5, 6)),
                                     (retail, prep.POSITIONS[position], activity))

    def test_all_position_drills_have_a_complete_position_mapping(self):
        m = self.machine()
        player = m.players(0)[0]
        groups = {35: (0,), 82: (1,), 86: (2,), 59: (3,), 75: (4, 5, 6),
                  39: (7,), 44: (8,), 54: (9,), 69: (10, 11), 49: (12, 13, 14), 64: (15, 16)}
        for position in range(17):
            m.uc.mem_write(player + 0x35, bytes([position]))
            for activity, members in groups.items():
                self.assertEqual(bool(m.eligible(player, activity)), position in members, (position, activity))

    def test_default_plan_fits_the_native_weighted_daily_budget(self):
        m = self.machine()
        m.plan(0, prep.default_plan())
        for day in range(7):
            spent = m.call(0x2AAA10, ecx=0, edx=day)
            allowed = m.call(0x2AA850, ecx=0, edx=day)
            self.assertEqual((spent, allowed), (36, 40) if day < 5 else (0, 0))

    def test_starter_and_backup_full_drills_partition_every_position(self):
        m = self.machine()
        player = m.players(0)[0]
        for position in range(17):
            m.uc.mem_write(player + 0x35, bytes([position]))
            for rank in range(8):
                for side in (0, 1, 2, 7):
                    m.uc.mem_write(player + 0x28, struct.pack("<H", rank << 10 | side << 13))
                    selected = [m.eligible(player, a) for a in (93, 96, 99)]
                    paired = m.call(0xC40F0, ecx=m.team(0), edx=position) == 0
                    effective = min(rank, side) if paired else rank
                    self.assertEqual(selected, [int(effective == 0), int(effective == 1), int(effective > 1)],
                                     (prep.POSITIONS[position], rank, side))

    def test_native_te_and_back_progression_match_on_identical_inputs(self):
        outcomes = []
        for position, base in ((7, 39), (8, 44), (9, 54)):
            m = self.machine()
            team, player = m.team(0), m.players(0)[0]
            m.uc.mem_write(team + 0x11C, b"\x01")
            m.uc.mem_write(player + 0x35, bytes([position]) + bytes([60]) * 28)
            m.uc.mem_write(player + 0x28, bytes(2))
            rows = [prep.encode(activity=base+i, hours=2, day=i) for i in range(5)]
            m.plan(0, rows + [prep.EMPTY] * (500-len(rows)))
            m.snapshot(0)
            m.call(0x2AC4E0, ecx=0, budget=3000000)
            outcomes.append(m.ratings(0))
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[0], outcomes[2])
        self.assertNotEqual(outcomes[0][0], bytes([60]) * 28)

    def test_cpu_runs_the_same_full_roster_routine_as_human_and_cleanup(self):
        outcomes = []
        for cpu in (False, True):
            m = self.machine()
            # The f0 evidence has all 32 human flags. Author only this flag in
            # RAM to compare native human and CPU treatment of the same club.
            m.put(0xE5775C, int(not cpu))
            m.put(0xE3C0A0, m.team(0))
            m.plan(0, prep.default_plan())
            m.snapshot(0)
            m.put(prep.STATE_VA, 2)
            before = m.ratings(0)
            m.call(0x2AC4E0, ecx=0, budget=50000000)
            forward = m.ratings(0)
            self.assertNotEqual(forward, before)
            m.call(0x2AC520, ecx=0, budget=50000000)
            self.assertEqual(m.get(prep.STATE_VA), 0)
            self.assertEqual(m.plan(0), prep.default_plan())
            outcomes.append((forward, m.ratings(0)))
        # Includes the native clamp behavior of this fixture's >100 ratings.
        self.assertEqual(outcomes[0], outcomes[1])

    def test_retail_cpu_is_skipped_and_off_preserves_that_policy(self):
        for retail, enabled in ((True, True), (False, False)):
            m = self.machine(retail=retail, cpu=enabled)
            m.put(0xE5775C, 0)
            m.plan(0, prep.default_plan())
            m.snapshot(0)
            before = m.ratings(0)
            m.call(0x2AC4E0, ecx=0, budget=1000000)
            self.assertEqual(m.ratings(0), before)

    def test_every_cpu_club_prepares_once_each_game_week_including_next_week(self):
        m = self.machine()
        calls = self.route_counter(m)
        m.uc.mem_write(0xE5775C, bytes(32*4))
        for week in (0, 1):
            for team in range(0, 32, 2):
                m.game(team, team+1, week=week, slot=team//2)
                m.call("before_sim")
                m.call("before_sim")
                self.assertEqual((m.get(prep.STATE_VA + team*4), m.get(prep.STATE_VA + team*4 + 4)), (4, 4))
                m.copy_rosters(team, team+1)         # hf812: the points are dealt here, once a club
                self.assertEqual((m.get(prep.STATE_VA + team*4), m.get(prep.STATE_VA + team*4 + 4)), (3, 3))
                self.assertEqual(m.plan(team), prep.default_plan())
                self.assertEqual(m.plan(team+1), prep.default_plan())
            self.assertEqual(calls, list(range(32)) * (week+1))
            for team in range(32):
                m.call("remember_clear", ecx=team, edx=0, budget=100000)

    def test_real_played_and_simulated_callers_prepare_before_game_setup(self):
        for entry in (0xC73B0, 0xC7A20):
            m = self.machine()
            m.game(0, 1, week=3, slot=1)
            m.put(0xE5775C, 0)
            m.put(0xE57760, 0)
            calls = self.route_counter(m)
            if entry == 0xC73B0:
                m.leaf(0x64B80, lambda: m.ret(), reason="Controller setup outside weekly prep")
            else:
                m.leaf(0x177990, lambda: m.ret(pop=4), reason="Simulation progress display outside weekly prep")
                m.leaf(0x14EC60, lambda: m.ret(), reason="Simulation progress display outside weekly prep")
            m.call(entry, ecx=3, edx=1, args=(0,),
                   stop=0x134045 if entry == 0xC73B0 else 0x10B9C0, budget=3000000)
            self.assertEqual((calls, m.get(prep.STATE_VA), m.get(prep.STATE_VA + 4)), ([], 4, 4))
            self.assertEqual((m.get(0xE576B4), m.get(0xE576BC)), (3, 1))

    def test_seed_uses_actual_team_in_forward_and_inverse(self):
        m = self.machine()
        team = m.team(1)
        player = m.players(1)[0]
        m.uc.mem_write(team + 0x11C, b"\x01")
        m.plan(1, prep.default_plan())
        m.snapshot(1)
        m.put(0xE3C0A0, m.team(0))
        m.put(prep.SEED_VA, 10)
        m.put(prep.SEED_VA + 4, 900)
        jersey = (m.get(player + 0x20) >> 3) & 127
        seeds = []
        for callsite in (0x2AB9B5, 0x2ABF25):
            m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_: seeds.append(m.reg("EDX")),
                          begin=callsite, end=callsite)
        for entry in (0x2AB8F0, 0x2ABE60):
            seeds.clear()
            m.call(entry, ecx=player, edx=team, args=(0,), budget=4000000)
            self.assertEqual(seeds, [900 + jersey])

    def test_human_remember_waits_for_nonempty_plan_and_respects_off(self):
        for enabled in (False, True):
            m = self.machine(remember=enabled)
            calls = self.route_counter(m)
            m.game()
            m.call("before_sim")
            m.copy_rosters(0, 1)
            self.assertEqual(calls, [])
            m.plan(0, prep.default_plan())
            m.call("before_sim")
            m.copy_rosters(0, 1)
            self.assertEqual(calls, [0] if enabled else [])
            m.call("before_sim")
            self.assertEqual(m.get(prep.STATE_VA), 3 if enabled else 0)

    def test_master_mode_completed_invalid_and_unknown_state_guards(self):
        for va, value in ((0xE6011C, 0), (0xE576A0, 1), (0xE576AC, 33),
                          (0xE576A4, 5), (0xE576B4, 22), (0xE576BC, 17)):
            m = self.machine()
            calls = self.route_counter(m)
            m.game()
            m.plan(0, prep.default_plan())
            m.put(va, value)
            m.call("before_sim")
            self.assertEqual((calls, m.get(prep.STATE_VA)), ([], 0), hex(va))
        m = self.machine()
        calls = self.route_counter(m)
        for kind in ("complete", "bad team", "self", "state", "bad row", "bad roster"):
            m.game()
            m.plan(0, prep.default_plan())
            m.put(prep.STATE_VA, 0)
            if kind == "complete": m.uc.mem_write(0xE57C40, b"\x03")
            if kind == "bad team": m.uc.mem_write(0xE57C41, b"\x20")
            if kind == "self": m.uc.mem_write(0xE57C42, b"\x00")
            if kind == "state": m.put(prep.STATE_VA, 0xFFFFFFFF)
            if kind == "bad row": m.put(prep.PLAN_VA, 0x010001FF)
            if kind == "bad roster": m.uc.mem_write(m.team(0) + 0x11C, b"\x42")
            m.call("before_sim")
            self.assertEqual(calls, [], kind)
            self.assertEqual(m.get(prep.STATE_VA), 0xFFFFFFFF if kind == "state" else 0, kind)

    def test_season_cleanup_keeps_valid_plan_but_fresh_franchise_still_wipes(self):
        m = self.machine()
        rows = [prep.encode(activity=54, hours=2, day=3)] + [prep.EMPTY] * 499
        m.plan(0, rows)
        m.call("remember_clear", ecx=0, edx=1, budget=100000)
        self.assertEqual(m.plan(0)[0], rows[0] | 0x80000000)
        self.assertEqual(m.get(prep.STATE_VA), 0)
        m.call(0x2AB840, ecx=0, edx=1, budget=100000)
        self.assertFalse(prep.validate_plan(m.plan(0)))
        # This call remains retail and is the actual fresh-franchise path.
        image = patch.XbeImage(self.patched)
        self.assertEqual(image.read(0x13EE47, 5), patch.XbeImage(self.retail).read(0x13EE47, 5))

    def test_native_cleaner_drops_departed_player_targets_and_off_wipes_new_season(self):
        for enabled in (False, True):
            m = self.machine(remember=enabled)
            primary = (m.players(1)[0] - m.get(m.root + 4)) // 84
            rows = [prep.encode(activity=1, target=primary+18), prep.encode(activity=54)] + [prep.EMPTY]*498
            m.plan(0, rows)
            m.call("remember_clear", ecx=0, edx=1, budget=100000)
            active = prep.validate_plan(m.plan(0))
            self.assertEqual([r["activity"] for r in active], [54] if enabled else [])

    def test_disabled_cpu_can_still_remove_an_already_applied_plan(self):
        m = self.machine(cpu=False)
        m.put(0xE5775C, 0)
        calls = []
        m.leaf(0x2ABE60, lambda: (calls.append(m.reg("ECX")), m.ret(pop=4)),
               reason="Count inverse admission with CPU option off; full inverse tested separately")
        m.put(prep.STATE_VA, 2)
        m.call(0x2AC520, ecx=0, budget=1000000)
        self.assertEqual(calls, m.players(0))

    def test_both_entry_wrappers_preserve_registers_and_float_state(self):
        for entry in ("before_sim", "before_play"):
            m = self.machine()
            m.game()
            m.plan(0, prep.default_plan())
            def disturb():
                m.uc.reg_write(m.x.UC_X86_REG_XMM0, 123)
                m.uc.reg_write(m.x.UC_X86_REG_FPCW, 0x27F)
                m.reg("ECX", 123)
                m.reg("EDX", 456)
                m.ret()
            m.leaf(0x2AC4E0, disturb, reason="Deliberately clobber caller scratch and FP state to test wrapper preservation")
            xmm = 0x123456789ABCDEF00123456789ABCDEF
            m.uc.reg_write(m.x.UC_X86_REG_XMM0, xmm)
            m.put(0xE60184, 77)
            m.put(0xE576C8, 88)
            value = m.call(entry, ecx=101, edx=202, stop=0x134045 if entry == "before_play" else None)
            self.assertEqual(value, 77 if entry == "before_play" else 88)
            self.assertEqual(m.reg("ECX"), 101)
            self.assertEqual(m.reg("EDX"), 202)
            self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_XMM0), xmm)
            self.assertEqual(m.uc.reg_read(m.x.UC_X86_REG_FPCW), 0x37F)
            for reg, value in (("EBX", 0x11111111), ("ESI", 0x22222222), ("EDI", 0x33333333), ("EBP", 0x44444444)):
                self.assertEqual(m.reg(reg), value)

    def test_native_serializers_and_cold_signed_reload_keep_plan_state_seed(self):
        m = self.machine()
        m.plan(0, prep.default_plan())
        m.put(prep.STATE_VA, 2)
        m.put(prep.SEED_VA, 0x12345678)
        output = m.ARENA + 0x100000
        m.uc.mem_write(output, self.save)
        m.put(0xB72808, 0x91000)
        m.put(0xB7280C, 0x91000)
        for native, offset in ((0xE2E10, 0), (0xC1F90, fs.ARENA_WRAPPER),
                               (0xC5310, fs.SEASON_BLOCK), (0x2D0790, fs.FRONT_OFFICE_BLOCK)):
            m.call(native, ecx=output+offset, budget=100000000)
        saved = bytes(m.uc.mem_read(output, len(self.save)))
        self.assertTrue(rr.verify_extra(saved, rr.sign_save(saved)))
        self.assertEqual(prep.read_plan(saved, 0)["seed"], 0x12345678)
        cold = Machine(self.patched, saved)
        self.assertEqual(cold.plan(0), prep.default_plan())
        self.assertEqual(cold.get(prep.STATE_VA), 2)
        self.assertEqual(cold.get(prep.SEED_VA), 0x12345678)
        self.assertEqual(cold.uc.mem_read(prep.SNAPSHOT_VA, 195), m.uc.mem_read(prep.SNAPSHOT_VA, 195))
        calls = self.route_counter(cold)
        cold.game()
        cold.call("before_sim")
        self.assertEqual(calls, [])




@unittest.skipUnless(HAVE_UC, "Unicorn is absent; bounded native instruction evidence requires it")
class B780Modes2MyCareerTests(unittest.TestCase):
    """Q29: with weekly prep for CPU teams on, a MyCareer franchise. MyCareer marks its club human in 0xE5775C (its
    resolve writes [0xE5775C+club*4] = 1 over a cleared array) and hooks the user-club test C4D50 so that weekly
    management sees the club as CPU. Revision 1 read the array, took the remembered human plan path, and MyCareer never
    has a plan: the club was the only one without weekly prep. Revision 2 asks 13EC30 (C4D50): a CPU plan. The game's
    own before_sim path, the weekly prep owner and the MyCareer owner run natively on the real signed Franchise."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_my_career as career, nfl2k5_xbe_space as space
        cls.career = career
        cls.retail, cls.save = retail_bytes(), signed_save()
        base, _ = space.apply(cls.retail, patch.REQUESTS + career.REQUESTS, scaleout=True)
        cls.current = career.apply(patch.apply(base)[0])[0]
        cls.previous = career.apply(older(base, 1))[0]
        cls.state = career.allocations(cls.current)[1]["va"]

    def week(self, payload, *, my_career):
        m = Machine(payload, self.save)
        m.game(0, 1)
        m.uc.mem_write(0xE5775C, bytes(34 * 4))
        m.put(0xE5775C, 1)                       # club 0: MyCareer's club (or, without MyCareer, the human coach)
        m.plan(0, [0] * 500)                    # no remembered plan: MyCareer has no plan screen
        m.uc.mem_write(prep.STATE_VA, bytes(8))
        if my_career:
            m.uc.mem_write(self.state, self.career.MAGIC)
            m.put(self.state + 24, 2)            # an active career stage (1..6)
            m.put(self.state + 56, 0)            # the club index MyCareer resolved
            m.put(self.state + 2588, m.team(0))
        m.call("before_sim", budget=200_000_000)       # both clubs' native plan application runs
        return m.get(prep.STATE_VA), m.get(prep.STATE_VA + 4), m.plan(0) == prep.default_plan()

    def test_statuses_and_in_place_upgrade(self):
        self.assertEqual((patch.status(self.current), patch.status(self.previous)), ("applied", "previous"))
        self.assertEqual(self.career.status(self.current), "applied")
        up, receipt = patch.apply(self.previous)
        self.assertEqual((up, receipt["status"], receipt["previous_revision"]), (self.current, "upgraded", 1))
        self.assertEqual(patch.read_settings(self.previous), dict(status="previous", cpu=True, remember=True))

    def test_the_mycareer_club_gets_the_cpu_plan(self):
        self.assertEqual(self.week(self.previous, my_career=True), (0, 2, False))     # Q29 reproduced: no prep
        self.assertEqual(self.week(self.current, my_career=True), (4, 4, True))       # the CPU plan, like club 1
        # A Franchise human coach (no MyCareer) still keeps the remembered-plan path in both revisions.
        self.assertEqual(self.week(self.current, my_career=False), (0, 4, False))
        self.assertEqual(self.week(self.previous, my_career=False), (0, 2, False))

@unittest.skipUnless(HAVE_UC, "Unicorn is absent; bounded native instruction evidence requires it")
class RosterKeepsItsRatingsTests(unittest.TestCase):
    """hf812: a practice plan never changes a roster record for good, whoever is on the club by game day.

    Player report, 1/1: "I had players getting good at the start of a year and would drop off 10-15 overall points when
    coming back. Even under shorter amounts of games missed." Every case runs the game's own desk, roster, copy and
    after-game routines on the signed Franchise, on beta 81.1's revision 2 (where it must fail) and on this one."""

    @classmethod
    def setUpClass(cls):
        cls.retail, cls.save = retail_bytes(), signed_save()
        cls.now = patch.apply(cls.retail)[0]
        cls.b811 = older(cls.retail, 2, cpu=True, remember=True)

    def machine(self, old, save=None):
        m = Machine(self.b811 if old else self.now, save or self.save)
        m.game(0, 1)
        for team in range(32):
            m.put(0xE5775C + team * 4, 0)
        return m

    def league(self, m):
        return {p: bytes(m.uc.mem_read(p + 0x36, 28)) for t in range(32) for p in m.players(t)}

    def changed(self, m, before):
        """Rating points each man has gained or lost for good."""
        now = {p: bytes(m.uc.mem_read(p + 0x36, 28)) for p in before}
        return {p: sum(now[p]) - sum(before[p]) for p in before if now[p] != before[p]}

    def lower(self, m, *teams):
        """Away from the 0 and 100 limits, where the native add and subtract stop, so that a case shows its own cause."""
        for team in teams:
            for p in m.players(team):
                raw = m.uc.mem_read(p + 0x36, 28)
                m.uc.mem_write(p + 0x36, bytes(max(20, min(90, v)) for v in raw))

    def case(self, old, move, *, played=False, home=0, away=1, persons=(0,), before_plan=None, limits=True):
        m = self.machine(old)
        if limits:
            self.lower(m, *range(4))
        if before_plan:
            before_plan(m)
        before = self.league(m)
        for team in persons:
            m.make_final(team)
        m.put(0xE3C0A0, m.team(persons[0]))
        men = move(m) or ()
        m.call("before_sim" if not played else "before_play", stop=0x134045 if played else None, budget=900_000_000)
        m.copy_rosters(home, away, played=played)
        m.after_game(home, away)
        before.update({p: before.get(p) or self.kept[p] for p in men})
        return m, before, men

    def both(self, move, **kw):
        """The case on 81.1 and now; now nobody in the league has changed. Returns the points of the men on 81.1."""
        m, before, men = self.case(True, move, **kw)
        was = self.changed(m, before)
        m, before, _ = self.case(False, move, **kw)
        self.assertEqual(self.changed(m, before), {})
        return [was.get(p, 0) for p in men]

    def test_back_from_injured_reserve_after_the_plan(self):
        def park(m):
            self.men = m.players(0)[3:7]
            self.kept = {p: bytes(m.uc.mem_read(p + 0x36, 28)) for p in self.men}
            for p in self.men:
                m.leave(0, p)
        for played in (False, True):
            def back(m):
                for p in self.men:
                    m.join(0, p)
                return self.men
            lost = self.both(back, before_plan=park, played=played)
            self.assertTrue(all(v < 0 for v in lost) and sum(lost) < -20, lost)      # 81.1: each loses for good

    def test_onto_injured_reserve_and_cut_after_the_plan(self):
        def away(m):
            men = m.players(0)[3:7]
            for p in men:
                m.leave(0, p)
            return men
        kept = self.both(away)
        self.assertTrue(all(v > 0 for v in kept) and sum(kept) > 20, kept)            # 81.1: each keeps the points

    def test_traded_signed_and_signed_elsewhere_after_the_plan(self):
        def trade(m):
            mine, theirs = m.players(0)[3:6], m.players(2)[3:6]                       # club 2 does not play this game
            for p, q in zip(mine, theirs):
                m.leave(0, p)
                m.leave(2, q)
                m.join(0, q)
                m.join(2, p)
            return mine + theirs
        points = self.both(trade)
        self.assertTrue(all(v > 0 for v in points[:3]) and all(v < 0 for v in points[3:]), points)
        def rival(m):                                                                 # he signs with this week's opponent
            p = m.players(0)[4]
            m.leave(0, p)
            m.join(1, p)
            return [p]
        self.both(rival)

    def test_hurt_or_healed_between_plan_and_game(self):
        def hurt(m):
            p = m.players(0)[4]
            m.put(p + 0x20, m.get(p + 0x20) & 0x3FFFFF | 0xC0000000 | 3 << 22)
            m.uc.mem_write(p + 0x28, struct.pack("<H", struct.unpack("<H", m.uc.mem_read(p + 0x28, 2))[0] & 0xFC00 | 18 | 20 << 5))
            return [p]
        self.both(hurt)
        def heal(m):
            p = m.players(0)[4]
            m.call(0xE6680, ecx=p)
            return [p]
        self.both(heal, before_plan=hurt)

    def test_a_rating_near_100_comes_back_whole(self):
        def nobody(m):
            return ()
        def stars(m):
            for p in m.players(0):
                m.uc.mem_write(p + 0x36, bytes([99]) * 28)
        m, before, _ = self.case(True, nobody, before_plan=stars, limits=False)
        self.assertTrue(self.changed(m, before))                                       # 81.1: 99 + 5 = 100, - 5 = 95
        m, before, _ = self.case(False, nobody, before_plan=stars, limits=False)
        self.assertEqual(self.changed(m, before), {})

    def test_a_bye_week_keeps_the_plan_for_the_next_game(self):
        m = self.machine(False)
        before = self.league(m)
        m.make_final(0)
        m.game(2, 3, slot=5)                                                           # others play this week
        m.call("before_sim", budget=900_000_000)
        m.copy_rosters(2, 3)
        m.after_game(2, 3)
        self.assertEqual((m.get(prep.STATE_VA), m.get(prep.STATE_VA + 8)), (3, 0))
        p = m.players(0)[4]
        m.leave(0, p)
        m.join(2, p)
        m.game(0, 1, week=1)
        m.call("before_sim", budget=900_000_000)
        home, _ = m.copy_rosters(0, 1)
        self.assertNotEqual(home, m.ratings(0))                                        # his club still has the plan's points
        m.after_game(0, 1)
        self.assertEqual((self.changed(m, before), m.get(prep.STATE_VA)), ({}, 0))

    def test_several_persons_in_one_league(self):
        def nobody(m):
            return ()
        m, before, _ = self.case(False, nobody, persons=(0, 1, 2))
        self.assertEqual(self.changed(m, before), {})
        self.assertEqual([m.get(prep.STATE_VA + 4 * t) for t in range(3)], [0, 0, 3])  # the third has not played yet

    def saved(self, m):
        output = m.ARENA + 0x100000
        m.uc.mem_write(output, self.save)
        m.put(0xB72808, 0x91000)
        m.put(0xB7280C, 0x91000)
        for native, offset in ((0xE2E10, 0), (0xC1F90, fs.ARENA_WRAPPER),
                               (0xC5310, fs.SEASON_BLOCK), (0x2D0790, fs.FRONT_OFFICE_BLOCK)):
            m.call(native, ecx=output+offset, budget=100000000)
        return bytes(m.uc.mem_read(output, len(self.save)))

    def test_save_and_reload_between_plan_and_game(self):
        m = self.machine(False)
        self.lower(m, 0, 1)
        m.make_final(0)
        save = self.saved(m)
        self.assertEqual((prep.read_plan(save, 0)["state"], prep.read_plan(save, 0)["state_text"]), (3, "final for this game"))
        copies = []
        for cold in (m, self.machine(False, save)):
            before = [m.ratings(0), m.ratings(1)]
            cold.game(0, 1)
            cold.put(0xE5775C, 1)
            cold.call("before_sim", budget=900_000_000)
            copies.append(cold.copy_rosters(0, 1)[0])
            cold.after_game(0, 1)
            self.assertEqual([cold.ratings(0), cold.ratings(1)], before)
        self.assertEqual(copies[0], copies[1])                                         # the reloaded week plays the same plan

    def test_a_save_made_on_81_1_between_plan_and_game(self):
        """Its points are on the records (state 2): this disc plays them and takes them off exactly as 81.1 does, and a
        save of this disc on 81.1 loses one week's points and nothing else."""
        m = self.machine(True)
        self.lower(m, 0, 1)
        plain = m.ratings(0)
        m.make_final(0)
        save = self.saved(m)
        self.assertEqual(m.get(prep.STATE_VA), 2)
        ends = []
        for old in (True, False):
            cold = self.machine(old, save)
            cold.put(0xE5775C, 1)
            boosted = cold.ratings(0)
            cold.call("before_sim", budget=900_000_000)
            copy, _ = cold.copy_rosters(0, 1)
            self.assertEqual(copy, boosted)                                            # played with its points, not twice
            cold.after_game(0, 1)
            ends.append(cold.ratings(0))
            self.assertEqual(cold.get(prep.STATE_VA), 0)
        self.assertEqual(ends, [plain, plain])
        m = self.machine(False)
        self.lower(m, 0, 1)
        m.make_final(0)
        cold = self.machine(True, self.saved(m))
        cold.put(0xE5775C, 1)
        cold.call("before_sim", budget=900_000_000)
        self.assertEqual(cold.copy_rosters(0, 1)[0], plain)
        cold.after_game(0, 1)
        self.assertEqual((cold.ratings(0), cold.get(prep.STATE_VA)), (plain, 0))

    def test_the_game_itself_sees_the_same_points_as_on_81_1(self):
        """Same plan, same seed: the two match rosters of 81.1 and of this one, for a person's club and a computer club."""
        for played in (False, True):
            copies = []
            for old in (True, False):
                m = self.machine(old)
                self.lower(m, 0, 1)
                m.snapshot(0)                     # the base rows the week starts with (0x247D6A)
                m.make_final(0)
                m.call("before_play" if played else "before_sim", stop=0x134045 if played else None, budget=900_000_000)
                copies.append(m.copy_rosters(0, 1, played=played))
                self.assertNotEqual(copies[-1][0], m.ratings(0) if not old else None)
            self.assertEqual(copies[0], copies[1])

    def test_practice_injuries_and_rehab_are_dealt_once(self):
        """The plan's other effects: the injury words on the records are those of 81.1 after the desk, and the same after
        the rosters were copied; a man hurt in practice stays hurt after the game."""
        rows = [prep.encode(activity=92, hours=8, day=d) for d in range(7)] * 9        # a very hard week: many get hurt
        hurt = []
        for old in (True, False):
            m = self.machine(old)
            self.lower(m, 0, 1)
            m.snapshot(0)
            words = lambda: [bytes(m.uc.mem_read(p + 0x18, 18)) for p in m.players(0)]
            m.make_final(0, rows + [prep.EMPTY] * (500 - len(rows)))
            final = words()
            m.call("before_sim", budget=900_000_000)
            m.copy_rosters(0, 1)
            self.assertEqual(words(), final)
            m.after_game(0, 1)
            hurt.append((final, [m.get(p + 0x20) >> 31 for p in m.players(0)], [m.get(p + 0x18) >> 31 for p in m.players(0)]))
        self.assertEqual(hurt[0], hurt[1])
        self.assertGreater(sum(hurt[0][1]), 0)                                         # the case does hurt somebody

    def test_looking_at_the_preparation_screens_changes_nobody(self):
        """The plan's preview (0x2B05EA) and the results (0x2B1050) add and take the points to measure them: the same
        numbers as on 81.1, and ratings near 100 no longer go down with every look."""
        shown, drift = [], []
        for old in (True, False):
            m = self.machine(old)
            self.lower(m, 0, 1)
            m.snapshot(0)
            m.put(0xE5775C, 1)
            m.put(0xE3C0A0, m.team(0))
            m.plan(0, prep.default_plan())
            base = m.ratings(0)
            row = []
            self.preview(m)
            row.append(bytes(m.uc.mem_read(0xC8B2DC, 8)))
            self.assertEqual(m.ratings(0), base)
            m.make_final(0)
            m.call(0x2B1050, budget=900_000_000)
            row.append(bytes(m.uc.mem_read(0xC8B254, 17 * 8)) + bytes(m.uc.mem_read(0xC8B2DC, 16)))
            shown.append(row)
            m = self.machine(old)
            for p in m.players(0):
                m.uc.mem_write(p + 0x36, bytes([99]) * 28)
            m.put(0xE5775C, 1)
            m.put(0xE3C0A0, m.team(0))
            m.plan(0, prep.default_plan())
            base = m.ratings(0)
            self.preview(m)
            drift.append(sum(sum(r) for r in m.ratings(0)) - sum(sum(r) for r in base))
        self.assertEqual(shown[0], shown[1])
        self.assertLess(drift[0], 0)
        self.assertEqual(drift[1], 0)

    def preview(self, m):
        """From the measuring part of the screen to its end: pop esi, then its return."""
        m.uc.mem_write(m.STACK - 4, struct.pack("<I", 0x22222222))
        for name, value in dict(ECX=0, EDX=0, EAX=0, EBX=1, ESI=2, EDI=3, EBP=4, ESP=m.STACK - 4, EFLAGS=0x202).items():
            m.reg(name, value)
        m.uc.mem_write(m.STACK, struct.pack("<I", m.STOP))
        m.uc.emu_start(0x2B05EA, m.STOP, count=900_000_000)
        self.assertEqual((m.reg("EIP"), m.reg("ESP"), m.reg("ESI")), (m.STOP, m.STACK + 4, 0x22222222))

    def test_preparation_results_of_one_man(self):
        """Previously / currently / change of Preparation Results (0x365B43, mode 0xCC2388 = 1) as on 81.1, and nobody changes."""
        rows = []
        for old in (True, False):
            m = self.machine(old)
            self.lower(m, 0, 1)
            m.snapshot(0)
            m.make_final(0)
            m.put(0xCC2388, 1)
            p = m.players(0)[5]
            records = m.ratings(0)
            listing = m.ARENA + 0x181000
            m.put(listing + 0xA4, 1)
            m.put(listing + 0x40, listing + 0x100)
            m.put(listing + 0x100, p)
            m.put(listing + 0x64, 0)
            m.leaf(0xF31B0, lambda: m.ret(listing), reason="the list screen's own data")
            m.leaf(0x170510, lambda: m.ret(0), reason="the selected row")
            row = []
            for value in range(1, 26):
                row.append(tuple(m.call(0x365B20, args=(which, value, 0), budget=50_000_000) for which in (0, 1, 2)))
            rows.append(row)
            self.assertEqual(m.ratings(0), records)
        self.assertEqual(rows[0], rows[1])

if __name__ == "__main__":
    unittest.main()
