"""The validator's T2 checks (tools/franchise_invariants.py) for the CPU trades at every position (nfl2k5_cpu_trades).

A GENUINE trade of the CPU trades' shape: one man at a position other than QB for the buyer's own pick, posted on the
week 10 kick-off image (root 2505, 2026; the validator's own fixture, see test_b81_franchise_invariants) and run through
the game's own pending scan 0x2BC900, exactly as TradeExecutionTests does for 4b's quarterback. previous = the image
before the post (week counter 8), view = the state after the scan (week counter 9, the advance's own week + 1). Each
case changes the state in one way and must add exactly the named T2 failure. Fails on c4406481b (no T2 checks there:
the genuine trade is not even classified).
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tools import franchise_invariants as fi
from tests.mod_editor.test_b81_franchise_invariants import (MINNESOTA_KICKOFF, PICK_ROW1, QB34, Ram, failing, pinned)

USER_FLAG = 0xE5775C


def t2(report):
    return {r["invariant"] for r in report.violations if r["invariant"].startswith("T2")}


class LiveRam(Ram):
    """One mutable memory whose views read it LIVE, as the season harness's WeeklyValidator reads emulated RAM
    (``lambda address, size: bytes(m.uc.mem_read(address, size))``); Ram.view() reads a copy instead."""

    def view(self, **kw):
        def read(address, size):
            data, k = self._at(address, size)
            return bytes(data[k:k + size])
        frozen = fi.Regions((a, bytes(b)) for a, b in self.regions)      # only for the IR store's magic search
        return fi.view_from_memory(read, search=lambda n: frozen.find(n, 0x10000, 0x2000000), **kw)

    def become(self, other):
        """The same memory moves on to another state, in place (the next weekly advance)."""
        for (start, data), (start2, new) in zip(self.regions, other.regions):
            assert start == start2 and len(data) == len(new)
            data[:] = new


class CpuTradeValidatorTests(unittest.TestCase):
    BUYER = 5                            # CLE (52 active) pays its own fifth; the seller and man are found on the image

    @classmethod
    def setUpClass(cls):
        path = QB34 / "no-qb-2505-2026-w10-kickoff.b81mem.gz"
        pinned(path, MINNESOTA_KICKOFF)
        cls.image = fi.load_memory(path).regions
        view = Ram(cls.image).view()

        def tradeable(i):
            r = view.record(i)
            return r[0x25] & 31 >= 2 and r[0x24] & 15 and not r[0x53] & 1 and fi._fully_healthy(r)
        # The first legal package in club order: a seller no person manages with 51+ active, a position other than QB, K,
        # P (and LB, whose minimum pools two codes) where it keeps its starters healthy and its cut minimum after the sale.
        from mod_editor.core import nfl2k5_team_need as tn
        for seller in range(32):
            club = view.clubs[seller]
            if seller in (cls.BUYER, 15) or club.human or club.count < 51:
                continue
            for pos in (3, 4, 5, 6, 7, 9, 12, 13, 14, 15, 16):
                men = [i for i in club.active if tn.POOL[view.record(i)[0x35]] == pos]
                present = [i for i in men if tn.present(view.record(i))]
                if (len(men) >= tn.CUT_MIN[pos] + 1 and len(present) >= tn.SEATS[pos] + 1
                        and any(map(tradeable, men))):
                    cls.SELLER, cls.man = seller, next(i for i in reversed(men) if tradeable(i))
                    break
            else:
                continue
            break
        cls.word = 5 | cls.BUYER << 6

    def run_trade(self, before_edit=None, after_edit=None, prior_week=None, before_post=None):
        ram = Ram(self.image)
        if before_edit:
            before_edit(ram)
        if before_post:                                  # rows the same advance writes before the trade call
            before_post(ram)
        ram.post(self.SELLER, self.man, self.BUYER, self.word)
        after = ram.native_pending_scan()
        prior = Ram(self.image)
        if before_edit:
            before_edit(prior)
        prior.put(fi.WEEK, (prior_week if prior_week is not None else Ram(self.image).view().week - 1))
        previous = prior.view()
        after.put(fi.WEEK, previous.week + 1)
        if after_edit:
            after_edit(after)
        view = after.view()
        return fi.check(view, previous=previous), view, after

    def test_the_genuine_trade_is_classified_and_passes_every_T2_check(self):
        report, view, after = self.run_trade()
        q, = view.info["trades_since_previous"]["player_for_pick"]
        self.assertEqual((q["seller"], q["buyer"], q["player"], q["round"], q["year"]),
                         (self.SELLER, self.BUYER, self.man, 5, 0))
        self.assertNotIn(q["position"], (0, 1, 2))
        self.assertIn(self.man, view.clubs[self.BUYER].active)
        self.assertEqual(after.get(PICK_ROW1 + 32 * 4 + self.BUYER, 1), self.SELLER)
        self.assertEqual(t2(report), set())
        self.assertEqual(view.info["trades_since_previous"]["qb_for_pick"], [])

    def test_a_club_a_person_manages_fails_T2_human(self):
        report, _v, _a = self.run_trade(after_edit=lambda ram: ram.put(USER_FLAG + 4 * self.BUYER, 1))
        self.assertIn("T2.human", t2(report))

    def test_a_trade_at_or_after_the_deadline_week_fails_T2_deadline(self):
        deadline = Ram(self.image).get(0x5151C5, 1)
        report, _v, _a = self.run_trade(prior_week=deadline)
        self.assertEqual(t2(report), {"T2.deadline"})

    def test_the_first_contract_year_counts_only_in_the_preseason_from_the_second_season(self):
        """The starting roster carries length = years left for every man (this image: all of them), so in year index 0
        the rule would forbid every trade; from year index 1 it applies in the preseason only (N2: in season the
        ledger's signing rows say "just signed", and one-year veterans are the deadline's rentals), and only to the first
        year of a deal of 2+ years (b81 #46b)."""
        p = Ram(self.image).player(self.man)
        self.assertEqual(Ram(self.image).get(p + 0x24, 1) & 15, Ram(self.image).get(p + 0x27, 1) & 15)
        self.assertEqual(Ram(self.image).view().year_index, 0)
        year1 = lambda ram: ram.put(fi.YEAR, 1)
        report, _v, _a = self.run_trade(before_edit=year1, after_edit=year1)
        self.assertEqual(t2(report), set())                                  # in season: allowed (N2)

        def preseason(length):
            def edit(ram):
                ram.put(fi.YEAR, 1)
                ram.put(fi.STAGE, 7)
                at = ram.player(self.man)
                for off in (0x24, 0x27):
                    ram.put(at + off, (ram.get(at + off, 1) & 0xF0) | length, 1)
            return edit
        # b81 #46b: in the preseason only the first year of a deal of 2+ years is "just signed"; a one-year deal reads
        # "first contract year" for its whole term and is not.
        report, _v, _a = self.run_trade(before_edit=preseason(2), after_edit=preseason(2))
        self.assertIn("T2.player", t2(report))
        report, _v, _a = self.run_trade(before_edit=preseason(1), after_edit=preseason(1))
        self.assertNotIn("T2.player", t2(report))

    def test_a_buyer_over_the_cap_after_the_trade_fails_T2_cap(self):
        report, view, _a = self.run_trade(after_edit=lambda ram: ram.put(ram.team(self.BUYER) + 0x124,
                                                                          ram.get(fi.SALARY_CAP) + 1))
        self.assertIn("T2.cap", t2(report))

    def test_a_star_tagged_man_fails_T2_player(self):
        report, _v, _a = self.run_trade(before_edit=lambda ram: ram.put(ram.player(self.man) + 0x53,
                                                                         ram.get(ram.player(self.man) + 0x53, 1) | 1, 1))
        self.assertEqual(t2(report), {"T2.player"})

    def test_a_rookie_fails_T2_player(self):
        def rookie(ram):
            p = ram.player(self.man)
            ram.put(p + 0x25, ram.get(p + 0x25, 1) & 0xE0 | 1, 1)
        report, _v, _a = self.run_trade(before_edit=rookie)
        self.assertEqual(t2(report), {"T2.player"})

    def test_a_club_in_three_ledger_trade_groups_fails_T2_load(self):
        def busy(ram):
            cursor = ram.get(fi.LEDGER_CURSOR)
            for k in range(3):
                at = fi.LEDGER + 12 * ((cursor - 1 - k) % fi.LEDGER_CAPACITY)
                ram.put(at, 7 | fi.LAST_IN_GROUP)
                ram.put(at + 4, 0)
                ram.put(at + 8, ram.team(self.BUYER))
        report, _v, _a = self.run_trade(before_edit=busy)
        self.assertIn("T2.load", t2(report))

    def test_a_man_the_ledger_shows_signed_fails_T2_repeat(self):
        def signed(ram):
            at = fi.LEDGER + 12 * ((ram.get(fi.LEDGER_CURSOR) - 1) % fi.LEDGER_CAPACITY)
            ram.put(at, 1)
            ram.put(at + 4, ram.player(self.man))
            ram.put(at + 8, ram.team(self.SELLER))
        report, _v, _a = self.run_trade(before_edit=signed)
        self.assertEqual(t2(report), {"T2.repeat"})

    def test_a_ledger_row_the_advance_overwrote_does_not_count(self):
        """A signing row at a slot the same advance overwrote (here first by an injury row) may have been gone at the
        call, so T2.repeat leaves it to the observer's TT.repeat at the call; a row the advance did not touch counts
        (test_a_man_the_ledger_shows_signed_fails_T2_repeat)."""
        def oldest_signed(ram):
            at = fi.LEDGER + 12 * ram.get(fi.LEDGER_CURSOR)         # the oldest row: the next one written
            ram.put(at, 1 | fi.LAST_IN_GROUP)
            ram.put(at + 4, ram.player(self.man))
            ram.put(at + 8, ram.team(self.SELLER))

        def injury_row_first(ram):                                   # the advance writes one row before the call
            cursor = ram.get(fi.LEDGER_CURSOR)
            at = fi.LEDGER + 12 * cursor
            ram.put(at, 10 | fi.LAST_IN_GROUP)
            ram.put(at + 4, ram.player(self.man))
            ram.put(at + 8, ram.team(self.SELLER))
            ram.put(fi.LEDGER_CURSOR, (cursor + 1) % fi.LEDGER_CAPACITY)

        report, _v, _a = self.run_trade(before_edit=oldest_signed, before_post=injury_row_first)
        self.assertNotIn("T2.repeat", t2(report))

    def test_health_is_left_to_the_call(self):
        """A man hurt in both snapshots of one advance can be healthy at the call (healed, traded, hurt in that week's
        games): T2.player does not judge health; the observer's TT.player does, at the call."""
        def hurt(ram):
            p = ram.player(self.man)
            ram.put(p + 0x20, ram.get(p + 0x20) | 0x80000000 | 1 << 22)
        report, _v, _a = self.run_trade(before_edit=hurt)
        self.assertNotIn("T2.player", t2(report))

    def test_a_seller_left_without_its_starters_fails_T2_seller_depth(self):
        def hurt(ram):
            view = ram.view()
            pos = view.record(self.man)[0x35]
            for i in view.clubs[self.SELLER].active:
                if view.record(i)[0x35] == pos:
                    p = ram.player(i)
                    ram.put(p + 0x20, ram.get(p + 0x20) | 0x80000000 | 4 << 22)
        # hurt in both views (a man hurt only after the trade still counts as healthy at the trade)
        report, _v, _a = self.run_trade(before_edit=None, after_edit=hurt, prior_week=None)
        self.assertNotIn("T2.seller_depth", t2(report))
        ram = Ram(self.image)
        ram.post(self.SELLER, self.man, self.BUYER, self.word)
        after = ram.native_pending_scan()
        prior = Ram(self.image)
        hurt(prior)
        prior.put(fi.WEEK, Ram(self.image).view().week - 1)
        hurt(after)
        after.put(fi.WEEK, prior.view().week + 1)
        report = fi.check(after.view(), previous=prior.view())
        self.assertIn("T2.seller_depth", t2(report))

    def seller_pool_hurt(self, ram):
        """Out 4 weeks with status bits (an injury in that week's games) on every man of the sold man's pool at the
        seller, the sold man excepted (he is the buyer's now)."""
        from mod_editor.core import nfl2k5_team_need as tn
        view = ram.view()
        pool = tn.POOL[view.record(self.man)[0x35]]
        for i in view.clubs[self.SELLER].active:
            if i != self.man and tn.POOL[view.record(i)[0x35]] == pool:
                p = ram.player(i)
                ram.put(p + 0x20, ram.get(p + 0x20) | 0x80000000 | 4 << 22)
                ram.put(p + 0x24, ram.get(p + 0x24) | 4 << 28)

    def test_one_live_memory_a_man_hurt_after_the_call_still_counts_at_the_seller(self):
        """The season harness builds both views over ONE live memory: it keeps the last weekly view as `previous` while
        the game runs the next advance in the same RAM. A man present at the previous boundary and hurt in that week's
        games (after the call) still counts toward the seller's seats; only a man hurt in both views does not. Fails on
        0a81b94d4: there the view read its records live, so the kept view's records were the post-game bytes (the #47d
        panel's four T2.seller_depth failures, trades-validator REVIEW_ME)."""
        live = LiveRam(self.image)
        live.put(fi.WEEK, Ram(self.image).view().week - 1)
        previous = live.view()                                # the boundary before the advance, kept
        after = Ram(self.image)
        after.post(self.SELLER, self.man, self.BUYER, self.word)
        after = after.native_pending_scan()                   # the advance: the trade at its call ...
        after.put(fi.WEEK, previous.week + 1)
        self.seller_pool_hurt(after)                          # ... then that week's games hurt his old mates
        live.become(after)
        report = fi.check(live.view(), previous=previous)
        self.assertIn(self.man, live.view().clubs[self.BUYER].active)
        self.assertNotIn("T2.seller_depth", t2(report))
        self.assertEqual(t2(report), set())

    def test_a_man_healed_by_the_tick_and_hurt_again_counts_at_the_seller(self):
        """Out 1 week with status bits at the previous boundary: the advance counts the week down (and clears the
        status) before its trade tick, so he is present at the call; hurt again in that week's games, he is absent in
        both views. Fails on 0a81b94d4 (present only in a view)."""
        from mod_editor.core import nfl2k5_team_need as tn

        def out_one_week(ram):
            view = ram.view()
            pool = tn.POOL[view.record(self.man)[0x35]]
            for i in view.clubs[self.SELLER].active:
                if i != self.man and tn.POOL[view.record(i)[0x35]] == pool:
                    p = ram.player(i)
                    ram.put(p + 0x20, ram.get(p + 0x20) & ~fi.WEEKS_MASK | 0x80000000 | 1 << 22)
                    ram.put(p + 0x24, ram.get(p + 0x24) | 3 << 28)
        ram = Ram(self.image)
        ram.post(self.SELLER, self.man, self.BUYER, self.word)
        after = ram.native_pending_scan()
        prior = Ram(self.image)
        out_one_week(prior)
        prior.put(fi.WEEK, Ram(self.image).view().week - 1)
        self.seller_pool_hurt(after)
        after.put(fi.WEEK, prior.view().week + 1)
        self.assertNotIn("T2.seller_depth", t2(fi.check(after.view(), previous=prior.view())))

    def test_a_status_with_no_weeks_left_is_not_healed_by_the_tick(self):
        """0 weeks out but status bits at the previous boundary is no injury the countdown clears: such men, hurt again
        after the call, do not count at the seller (out exactly 1 week does: the test above). Fails on aa7663a7f..
        4b4fb956b (out 1 week OR LESS counted, status bits or not)."""
        from mod_editor.core import nfl2k5_team_need as tn

        def status_no_weeks(ram):
            view = ram.view()
            pool = tn.POOL[view.record(self.man)[0x35]]
            for i in view.clubs[self.SELLER].active:
                if i != self.man and tn.POOL[view.record(i)[0x35]] == pool:
                    p = ram.player(i)
                    ram.put(p + 0x20, ram.get(p + 0x20) & ~fi.WEEKS_MASK)
                    ram.put(p + 0x24, ram.get(p + 0x24) | 3 << 28)
        ram = Ram(self.image)
        ram.post(self.SELLER, self.man, self.BUYER, self.word)
        after = ram.native_pending_scan()
        prior = Ram(self.image)
        status_no_weeks(prior)
        prior.put(fi.WEEK, Ram(self.image).view().week - 1)
        self.seller_pool_hurt(after)
        after.put(fi.WEEK, prior.view().week + 1)
        self.assertIn("T2.seller_depth", t2(fi.check(after.view(), previous=prior.view())))

    def test_a_memory_view_keeps_the_records_of_its_own_moment(self):
        """A view over live memory still shows its own moment's records (and names) after the memory moves on; a new
        view shows the change. Fails on 0a81b94d4 (records were read when asked)."""
        live = LiveRam(self.image)
        view = live.view()
        before, name = view.record(self.man), view.name(self.man)
        p = live.player(self.man)
        live.put(p + 0x20, live.get(p + 0x20) ^ 0x80000000 | 7 << 22)
        live.put(p + 0x10, 0)                                       # his first-name pointer
        self.assertEqual(view.record(self.man), before)
        self.assertEqual(view.name(self.man), name)
        self.assertNotEqual(live.view().record(self.man), before)

    def test_one_live_memory_a_man_hurt_in_both_views_does_not_count(self):
        live = LiveRam(self.image)
        live.put(fi.WEEK, Ram(self.image).view().week - 1)
        self.seller_pool_hurt(live)                           # hurt already at the previous boundary
        previous = live.view()
        after = Ram(self.image)
        after.post(self.SELLER, self.man, self.BUYER, self.word)
        after = after.native_pending_scan()
        after.put(fi.WEEK, previous.week + 1)
        self.seller_pool_hurt(after)
        live.become(after)
        self.assertIn("T2.seller_depth", t2(fi.check(live.view(), previous=previous)))

    def test_a_pick_that_did_not_pass_fails_T2_pick(self):
        report, _v, _a = self.run_trade(after_edit=lambda ram: ram.put(PICK_ROW1 + 32 * 4 + self.BUYER, self.BUYER, 1))
        self.assertEqual(t2(report), {"T2.pick"})

    def test_across_a_stage_advance_only_human_and_position_are_judged(self):
        ram = Ram(self.image)
        ram.post(self.SELLER, self.man, self.BUYER, self.word)
        after = ram.native_pending_scan()
        prior = Ram(self.image)
        prior.put(fi.STAGE, 7)                                 # not one weekly advance apart
        after.put(USER_FLAG + 4 * self.BUYER, 1)
        report = fi.check(after.view(), previous=prior.view())
        self.assertEqual(t2(report), {"T2.human"})
        self.assertTrue(failing(report))


# The #47d panel's T2.seller_depth failures, on the states kept around their weekly advance (trades-validator lane:
# the stored arm replayed with replay_orig.sh; the state after each advance equals the panel's FAIL image byte for
# byte). Private fixtures, never in git.
KEPT = Path(os.environ.get("NFL2K5_B81_TRADES_VALIDATOR_FIXTURES",
                           "/media/noah/Storage/2K5-project/b81-fixtures/trades-validator"))
# label: (before image, sha256, after image, sha256, seller, buyer, sold man, present now at the pool)
PANEL_CASES = {
    "47003 2027 week 6 (NO sells G Cesar Ruiz)": ("47003-2027-st8-w6-before.b81mem.gz", "9de2fbbc7f211a4e9af80c0e741296cfea62fc80c5f0c700b517a8826e314df0",
                                                    "47003-2027-st8-w6-after.b81mem.gz", "a38053f414722f9d12287f2ac3617392984fe8d14fd218426c7bf8656e939bbd", 26, 8, 953, 1),
    "47003 2027 week 8 (CLE sells T Tytus Howard)": ("47003-2027-st8-w8-before.b81mem.gz", "35eeca6cf5d1d319a9e5763ccd085c4bf51f7a804699ba8a168af7632f4e497b",
                                                      "47003-2027-st8-w8-after.b81mem.gz", "bc58b5dfc35db9e6082368c19e1a3e071c3db9585dcedbc66065903f2c19f6b7", 5, 17, 1629, 1),
}


class KeptPanelStateTests(unittest.TestCase):
    """The harness's weekly check on the panel's own states: one live memory, the previous boundary kept, the advance's
    state written over it. The seller had its seats at the call (the season observer's TT.seller_depth passed); two of
    its men at the pool were hurt in that week's games. Fail on 0a81b94d4 (T2.seller_depth, as in the panel)."""

    def judged(self, label):
        before, sha_b, after, sha_a, *_ = PANEL_CASES[label]
        pinned(KEPT / before, sha_b)
        pinned(KEPT / after, sha_a)
        live = LiveRam(fi.load_memory(KEPT / before).regions)
        previous = live.view()
        live.become(Ram(fi.load_memory(KEPT / after).regions))
        view = live.view()
        return fi.check(view, previous=previous), view, previous

    def test_the_panel_cases_pass_and_the_old_reading_is_the_panels_failure(self):
        from mod_editor.core import nfl2k5_team_need as tn
        for label, (*_files, seller, buyer, man, present_now) in PANEL_CASES.items():
            with self.subTest(label):
                report, view, previous = self.judged(label)
                trades = view.info["trades_since_previous"]["player_for_pick"]
                self.assertIn((seller, buyer, man), [(q["seller"], q["buyer"], q["player"]) for q in trades])
                self.assertEqual(failing(report), set())
                # the panel's reading counted the men present after the games (below the seats); at the previous
                # boundary the seller had them
                pool = tn.POOL[view.record(man)[0x35]]
                at_pool = [i for i in view.clubs[seller].active if tn.POOL[view.record(i)[0x35]] == pool]
                self.assertEqual(sum(tn.present(view.record(i)) for i in at_pool), present_now)
                self.assertLess(present_now, tn.SEATS[pool])
                self.assertGreaterEqual(sum(tn.present(previous.record(i)) for i in at_pool), tn.SEATS[pool])
                self.assertNotEqual([previous.record(i) for i in at_pool], [view.record(i) for i in at_pool])


# Two more kept weekly advances (trades-validator replays of the stored #47d arm, 2026): 76004 week 8, where seller 21
# (sold WR Romeo Doubs, 892) had put WR Kyle Williams (898) on IR in the same advance BEFORE the call (ring row 166, the
# trade's rows 208-209) and signed K Graham Gano after it (row 265); 76001 week 7, where seller 31 (sold DT Jalen
# Redmond, 800) released DT Tyrion Ingram-Dawkins (803) after the call (row 133, the trade's rows 75-76).
AT_CALL_CASES = {
    "76004 2026 week 8": ("76004-2026-st8-w8-before.b81mem.gz",
                          "98b0750d8a896d27556d1249bdb3d479f7bd8ac511ab3fa575e17ebcd2dfe9f2",
                          "76004-2026-st8-w8-after.b81mem.gz",
                          "818b9f5c7673cb1c3f866cd48eb9943d9f2c6ab34d9031e38be6bf50066f3380"),
    "76001 2026 week 7": ("76001-2026-st8-w7-before.b81mem.gz",
                          "fc0b4b7800e234eb1e137dac3ba3277704f800c03c4fac752be227c2053c9803",
                          "76001-2026-st8-w7-after.b81mem.gz",
                          "020ee1f519edf2946f8fc7020e9be454a7546886f866749f141cc63cfd1c9bbd"),
}
RELEASED = 8                            # ledger kind of a release (0x2BD900), one row a group


class RosterAtTheCallTests(unittest.TestCase):
    """T2.counts and T2.seller_depth's cut minimum judge the seller's (and buyer's) roster as it stood right after the
    trade call: the post-game signings and releases later in the same advance are other owners' moves. Fail on 0a81b94d4
    and on 0c56f5d50 (both read the lists after the whole advance)."""

    def states(self, label):
        before, sha_b, after, sha_a = AT_CALL_CASES[label]
        pinned(KEPT / before, sha_b)
        pinned(KEPT / after, sha_a)
        return Ram(fi.load_memory(KEPT / before).regions), Ram(fi.load_memory(KEPT / after).regions)

    @staticmethod
    def release_after_the_call(ram, club, men):
        """The same advance releases these men after the call: one kind-8 row each at the ledger's cursor, and off the
        club's active list."""
        for man in men:
            cursor = ram.get(fi.LEDGER_CURSOR)
            at = fi.LEDGER + 12 * cursor
            ram.put(at, RELEASED | fi.LAST_IN_GROUP)
            ram.put(at + 4, ram.player(man))
            ram.put(at + 8, ram.team(club))
            ram.put(fi.LEDGER_CURSOR, (cursor + 1) % fi.LEDGER_CAPACITY)
        ram.drop(club, men)

    @staticmethod
    def at_pool(view, club, position, but=()):
        from mod_editor.core import nfl2k5_team_need as tn
        return [i for i in view.clubs[club].active if tn.POOL[view.record(i)[0x35]] == tn.POOL[position] and i not in but]

    def test_the_rosters_at_the_call_are_the_observers(self):
        """On the kept advance, every trade's seller and buyer counts at the call equal the season observer's own
        counts right after the call (cpu_trades.checks seller_after / buyer_after: 52 and 53 for all seven), while
        after the advance every seller holds 53 again (the post-game signings)."""
        before, after = self.states("76004 2026 week 8")
        previous, view = before.view(), after.view()
        t = fi.trades_since(previous, view)
        self.assertEqual(len(t["player_for_pick"]), 7)
        for q in t["player_for_pick"]:
            got = [view.clubs[c].count + len(fi.roster_at_the_call(view, previous, t["rows"], q["rows"], c))
                   - len(view.clubs[c].active) for c in (q["seller"], q["buyer"])]
            self.assertEqual(got, [52, 53], q)
            self.assertEqual(view.clubs[q["seller"]].count, 53)
        self.assertEqual(t2(fi.check(view, previous=previous)), set())

    def test_post_call_releases_do_not_count_against_the_seller(self):
        """76004 week 8, seller 21: four men released after the call (two of them WRs, the sold man's pool) leave it at
        49 active and 3 WRs after the advance, below 50 and the WR cut minimum 5. At the call it had 52 and 5."""
        before, after = self.states("76004 2026 week 8")
        view = after.view()
        wrs = self.at_pool(view, 21, 3)
        others = [i for i in view.clubs[21].active if i not in wrs and view.record(i)[0x35] not in (0, 1, 2)]
        self.assertEqual(len(wrs), 5)
        self.release_after_the_call(after, 21, wrs[-2:] + others[-2:])
        report = fi.check(after.view(), previous=before.view())
        self.assertEqual(after.view().clubs[21].count, 49)
        self.assertNotIn("T2.counts", t2(report))
        self.assertNotIn("T2.seller_depth", t2(report))

    def test_a_move_before_the_call_still_counts(self):
        """Teeth, same advance: Kyle Williams went on IR BEFORE the call, so he is not put back. With one more WR gone
        from seller 21 in both views (no row: it never had him), it sold down to 4 WRs at the call, below 5: fails."""
        before, after = self.states("76004 2026 week 8")
        gone = self.at_pool(after.view(), 21, 3)[-1]
        before.drop(21, [gone])
        after.drop(21, [gone])
        view = after.view()
        self.assertNotIn(898, view.clubs[21].active)
        self.assertIn("T2.seller_depth", t2(fi.check(view, previous=before.view())))

    def test_a_practice_squad_promotion_after_the_call_is_undone(self):
        """76004 week 8, seller 21 (52 active at the call, 53 after: K Graham Gano signed after the call). With three men
        gone from it in both views (it never had them) it sold down to 49 at the call, below 50: a breach. A practice-
        squad man (2934) promoted after the call, by a signing row onto the active list, refills it to 51 after the
        advance. The promotion is a post-call move and is undone like any signing: T2.counts at 49. Fails on b2941ea19,
        which kept a promoted practice-squad man as one the club already held (review re-check, low item)."""
        before, after = self.states("76004 2026 week 8")
        view = after.view()
        self.assertEqual((view.clubs[21].count, view.clubs[21].practice[:1]), (53, [2934]))
        gone = [i for i in view.clubs[21].active
                if view.record(i)[0x35] not in (0, 1, 2, 3) and i != 2585][-3:]
        before.drop(21, gone)
        after.drop(21, gone)
        cursor = after.get(fi.LEDGER_CURSOR)
        at = fi.LEDGER + 12 * cursor
        after.put(at, 1 | fi.LAST_IN_GROUP)                      # kind 1: the club signs him (his promotion)
        after.put(at + 4, after.player(2934))
        after.put(at + 8, after.team(21))
        after.put(fi.LEDGER_CURSOR, (cursor + 1) % fi.LEDGER_CAPACITY)
        team = after.team(21)                                    # the first practice-squad slot follows the active list
        n, ps = after.get(team + fi.ACTIVE_COUNT, 1), after.get(team + fi.PS_COUNT, 1)
        self.assertEqual(after.get(team + 4 * n), after.player(2934))
        after.put(team + fi.ACTIVE_COUNT, n + 1, 1)
        after.put(team + fi.PS_COUNT, ps - 1, 1)
        view = after.view()
        self.assertEqual(view.clubs[21].count, 51)
        self.assertIn(2934, view.clubs[21].active)
        rows = [r for r in fi.check(view, previous=before.view()).violations
                if r["invariant"] == "T2.counts" and r["club"] == 21]
        self.assertEqual([(r["values"]["count"], r["values"]["count_after_the_advance"]) for r in rows], [(49, 51)])

    def test_a_real_post_call_release_at_the_sold_pool(self):
        """76001 week 7, seller 31: its own release of DT 803 after the call. With two more DTs gone from it in both
        views (as if it never had them) it sold to exactly the DT cut minimum, 3, at the call, and the real release then
        leaves 2 after the advance: the call is legal, so no T2.seller_depth."""
        before, after = self.states("76001 2026 week 7")
        previous, view = before.view(), after.view()
        t = fi.trades_since(previous, view)
        q, = [q for q in t["player_for_pick"] if q["seller"] == 31]
        self.assertEqual((q["player"], q["buyer"]), (800, 30))
        late = [r for r in t["rows"] if r["slot"] > max(q["rows"]) and r["club"] == 31 and r["kind"] == RELEASED]
        self.assertEqual([r["player"] for r in late], [803])
        extra = self.at_pool(view, 31, 15, but=(803,))[-2:]
        before.drop(31, extra)
        after.drop(31, extra)
        view = after.view()
        self.assertEqual(len(self.at_pool(view, 31, 15)), 2)
        self.assertNotIn("T2.seller_depth", t2(fi.check(view, previous=before.view())))


if __name__ == "__main__":
    unittest.main()
