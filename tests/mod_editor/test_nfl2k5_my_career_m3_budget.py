"""M3 reservation promotion, every old owner address, and rebuild refusals."""
from pathlib import Path
import hashlib
import json
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_my_career as legacy
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core import nfl2k5_scorebug_runtime as runtime
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256, XbeImage
from tests.nfl2k5_allocator_stack import REQUESTS
from tests.nfl2k5_my_career_fixture import XBE


def old_requests(requests):
    return tuple((o, k, 8192 if (o, k) == (mode.OWNER, 'code') else n, a)
                 for o, k, n, a in requests if o != mode.EXTRA_OWNER)


class PlanningTests(unittest.TestCase):
    def test_full_budget_gate_and_each_pair_preserve_every_other_address(self):
        budget = json.loads((ROOT / 'tests/fixtures/nfl2k5_allocator_beta62_requests.json').read_text())
        own = [tuple(r) for r in budget if r[0] in (mode.OWNER, mode.EXTRA_OWNER)]
        self.assertEqual(own, list(mode.REQUESTS))
        owners = sorted({r[0] for r in REQUESTS} - {mode.OWNER, mode.EXTRA_OWNER})
        unions = [('m3', mode.REQUESTS), ('full', REQUESTS), ('budget', budget)]
        unions += [(owner, mode.REQUESTS + tuple(r for r in REQUESTS if r[0] == owner)) for owner in owners]
        # b778 ai8/xs1 + b779 km1/hn1: the full union and the beta62 budget are v4 images. M3's fixed 4 KiB state page
        # shortens the v3 data run, and K128 is now 1,536 bytes (km1) and the champions owner 5,120 bytes of code
        # (hn1, 5,632 with its alignment slack in the plan): neither fits the v3 code run once M3's promoted code
        # is placed, so both fall whole into the pool (k128 first, in LATE_OWNERS order). That frees the 1,024 bytes
        # K128 used to hold in the run, so cpu_money_downs_late and cpu_third_down (b778 spills) now fit the v3 run
        # and are no longer spills. In the budget union the star_career pair (code 2,080 + data 4,096) and the
        # money-downs state word still do not fit and also fall to the pool. Everything else keeps its v3 address.
        # b780 p2-playcall (accepted at b780-int): the sprite scorebug's code grew 5,376 -> 5,920 bytes (the ball spot and
        # the page boxes), so the third-down owner (and, in the budget union, the money-downs late code) no longer fits
        # the v3 run and falls to the pool as well (fresh builds only; p2's report, allocator pins in the same commit).
        # b780 pres2: the sprite scorebug's code is now 6,336 bytes (owner revision 17). Behind M3's promoted code it no longer
        # fits the v3 code run, so the planner spills it whole to the pool (first, before the late owners); the room it
        # leaves takes K128 (1,536 B) and the third-down owner (and in the budget union the money-downs late code, the star
        # career code and the return coverage code) back into the v3 run, so those are no longer spills. Champions
        # (5,632 B), the sprite, and the data rows listed below fall to the pool.
        spills = {
            'full': {('nfl2k5_champions', 'code', 0), ('nfl2k5_scorebug_runtime', 'code', 0)},
            'budget': {('nfl2k5_champions', 'code', 0), ('nfl2k5_scorebug_runtime', 'code', 0),
                       ('nfl2k5_star_career', 'data', 0),
                       ('nfl2k5_cpu_money_downs_late_state', 'data', 0),
                       ('nfl2k5_module_loader', 'data', 0)},
        }
        for label, requests in unions:
            with self.subTest(owners=sorted({r[0] for r in requests})):
                before = space.plan(old_requests(requests))
                after = space.plan(requests)
                # An owner may occupy multiple page tails. Preserve/check each
                # fragment instead of overwriting the first with the last.
                current = {(r['owner'], r['kind'], r.get('owner_offset', 0)): r
                           for r in after['allocations']}
                spilled = set()
                for row in before['allocations']:
                    key = (row['owner'], row['kind'], row.get('owner_offset', 0))
                    if (row['owner'], row['kind']) == (mode.OWNER, 'code'):
                        continue
                    new = current[key]
                    if new == row:
                        continue
                    if new['va'] >= space.POOL_VA:
                        # A v4 pool row: new storage, so its address may move when the pool grows. It must stay the
                        # same allocation, and only a late owner may spill out of v3.
                        self.assertIn(row['owner'], (*space.LATE_OWNERS, runtime.OWNER),
                                      f"{key} left v3 but is neither a late owner nor the sprite scorebug (b780 pres2)")
                        self.assertEqual((row['owner'], row['kind'], row['size'], row['align']),
                                         (new['owner'], new['kind'], new['size'], new['align']),
                                         f"{key} changed allocation")
                        spilled.add(key)
                        continue
                    if (row['kind'] == 'code' and row['owner'] in (runtime.OWNER, *space.LATE_OWNERS)
                            and (row['owner'], row['kind']) not in space.TAIL_OWNERS):
                        # Code placed after the promoted MyCareer code follows its size: beta 71's sprite scorebug
                        # runtime (outgrew its beta-61 slot), beta 76's K128 (k1) and the beta 77 late owners letter
                        # grades and their progression row (f4/f4b). Honors code (f5) is a gap owner that moves into the
                        # 8 KiB footprint M3 leaves behind. b77-i2 measured it: on every union exactly these five code
                        # rows move. Static tail owners (period goalposts code, honors data) and every data/RO row,
                        # late or not, must keep their addresses.
                        self.assertEqual((row['owner'], row['kind'], row['size'], row['align']),
                                         (new['owner'], new['kind'], new['size'], new['align']),
                                         f"{key} changed allocation")
                        continue
                    self.fail(f"{key} moved inside v3")
                self.assertEqual(spilled, spills.get(label, set()), f"{label}: unexpected v4 spill")
                self.assertEqual(current[mode.OWNER, 'code', 0]['size'], 20480)
                extra = current[mode.EXTRA_OWNER, 'data', 0]
                self.assertEqual((extra['va'], extra['size']), (mode.EXTRA_VA, 4096))
                # The six fixed v3 regions never change; v4 only appends the pool. Pool pages, derived from the pool
                # rows: the 4,096-byte directory page, then the spills in LATE_OWNERS order.
                #   full:   b780 pres2: 4,096 + sprite 6,336 + champions 5,632 = 16,064 -> 4 pages (was 3 with k128 + champions)
                #   budget: b780 pres2: 4,096 + sprite 6,336 + champions 5,632 + star_career data 4,096 + the 8-byte
                #           money-downs state word + module loader data 32 -> 5 pages (the same count as before)
                #   Beta 81 (f2338d527, 0b04dc42c): the budget union also carries rows at fixed pool addresses, the two
                #   gadget slots and the Coach Matchup card (space.LINEUP_SLOT_VA) and the simulated QB injury bank on
                #   the page after the card. Those rows end the pool at 29 pages before and after the promotion, so
                #   the directory page and the spills are measured by themselves: still 2 pages before, 5 after.
                #   Beta 81 qb34 (90b2b7d36): the budget union also carries the quarterback room, three pages at the
                #   fixed address space.QB_ROOM_VA after the franchise ownership page. It is now the last fixed row, so
                #   the pool ends with it: 33 pages before and after the promotion (measured: 12,435,456 B files).
                #   The 128 MB model already charges those pages (nfl2k5_memory_budget.xbe_resident, owner qb_room).
                #   Beta 81 qb34 trades (C20, merge queue item 13): the trades owner's page follows the room
                #   (space.QB_TRADES_VA); the fixed quarterback span (space.QB_FIXED_SPAN) now ends the pool: 34 pages.
                #   Beta 81 helmet sides (53ad042ea, merge queue item 18): one fixed page for the route-5 owner right after
                #   the quarterback span (space.HELMET_SIDES_VA), so in-place additions keep working: 35 pages.
                #   Beta 81 sportscenter (review S1): the budget union (dormant_union) also carries SportsCenter news,
                #   one fixed page at space.SPORTSCENTER_NEWS_VA (0x1533000, its own step-over): the pool's end,
                #   41 pages.
                #   Beta 81 awards (integration, #38): the award vote's fixed page (space.AWARDS_VA, 0x1531000) lies below
                #   the news page, so the pool still ends with SportsCenter news: 41 pages.
                #   Beta 81 integration task 7: the union also carries the modern numbers (0x1530000), simulated outcomes
                #   (0x1534000) and franchise ownership (0x1528000) fixed pages; the outcomes page now ends the pool: 42
                #   pages. The memory model already charges each (nfl2k5_memory_budget.BUILD_OWNER_BYTES).
                #   Beta 81 #45: team building's pace page, seven fixed pages at space.TEAM_BUILDING_PACE_VA (0x1535000)
                #   right after the outcomes page, now ends the pool: 49 pages (team building is 128 MB only, eb519dc5b).
                self.assertEqual(before['regions'][:6], after['regions'][:6])
                injury_va = -(-(space.BACKFIELD_VA + space.BACKFIELD_REQUEST[2]) // space.PAGE) * space.PAGE
                self.assertGreaterEqual(space.QB_ROOM_VA, injury_va + space.QB_INJURY_REQUEST[2])
                self.assertEqual(space.QB_FIXED_SPAN, (space.QB_ROOM_VA, space.QB_TRADES_VA + space.QB_TRADES_SIZE))
                self.assertEqual(space.HELMET_SIDES_VA, space.QB_FIXED_SPAN[1])
                self.assertEqual(space.SPORTSCENTER_NEWS_VA, 0x1533000)
                self.assertEqual(space.SIM_OUTCOMES_VA, space.SPORTSCENTER_NEWS_VA + space.SPORTSCENTER_NEWS_SIZE)
                self.assertEqual(space.TEAM_BUILDING_PACE_VA, space.SIM_OUTCOMES_VA + space.SIM_OUTCOMES_SIZE)
                # integrator round 3: the union's last fixed pages are now stream-art's (0x1544000, 0x1545000) and comp
                # picks' (0x1546000, 0x1547000), six pages past the W^X tail page (0x1541000): 55 -> 61 pages
                # b81 sim-int-tail: the interception roll's page (0x1550000) now ends the union: 61 -> 70 pages
                fixed_end = space.SIM_INT_TAIL_VA + space.SIM_INT_TAIL_SIZE
                budget_size = space.SCALE3_FILE_SIZE + fixed_end - space.POOL_VA
                self.assertEqual(budget_size, space.SCALE3_FILE_SIZE + 70 * space.PAGE)
                self.assertGreater(space.AWARDS_VA, space.HELMET_SIDES_VA + space.HELMET_SIDES_SIZE - 1)
                self.assertLess(space.AWARDS_VA, space.SPORTSCENTER_NEWS_VA)
                expected_size = {'full': space.SCALE3_FILE_SIZE + 4 * space.PAGE,
                                 'budget': budget_size}.get(label, space.SCALE3_FILE_SIZE)
                self.assertEqual(after['file_size'], expected_size)
                if label == 'budget':
                    self.assertEqual(before['file_size'], budget_size)
                    # Counted from the rows, not by hand: the promotion adds exactly the pages its spilled owners stand on,
                    # and the pages in use before it are those of the owners that never had room in v3. The limit itself is
                    # the file size above: nothing may lie past the last fixed page.
                    grown = self.pool_pages(after) - self.pool_pages(before)
                    self.assertTrue(grown)
                    self.assertLessEqual(grown, {page for row in after['allocations']
                                                 if (row['owner'], row['kind'], row.get('owner_offset', 0)) in spilled
                                                 for page in self.pages(row)})
                    self.assertLess(max(self.pool_pages(after)), (space.SIM_INT_TAIL_VA + space.SIM_INT_TAIL_SIZE) // space.PAGE)
                    fixed = {**space.LINEUP_SLOT_VA, space.QB_INJURY_REQUEST[:2]: injury_va,
                             space.QB_ROOM_REQUEST[:2]: space.QB_ROOM_VA,
                             space.QB_TRADES_REQUEST[:2]: space.QB_TRADES_VA,
                             space.HELMET_SIDES_REQUEST[:2]: space.HELMET_SIDES_VA,
                             space.SPORTSCENTER_NEWS_REQUEST[:2]: space.SPORTSCENTER_NEWS_VA,
                             space.AWARDS_REQUEST[:2]: space.AWARDS_VA,
                             space.MODERN_NUMBERS_REQUEST[:2]: space.MODERN_NUMBERS_VA,
                             space.SIM_OUTCOMES_REQUEST[:2]: space.SIM_OUTCOMES_VA,
                             (space.FRANCHISE_OWNERSHIP, "code"): space.FRANCHISE_OWNERSHIP_VA,
                             (space.TEAM_BUILDING_PACE_OWNER, "code"): space.TEAM_BUILDING_PACE_VA}
                    for report in (before, after):
                        self.assertEqual({(a['owner'], a['kind']): a['va'] for a in report['allocations']
                                          if (a['owner'], a['kind']) in fixed}, fixed)
                elif label == 'full':
                    self.assertEqual(before['file_size'], space.SCALE3_FILE_SIZE)
                else:
                    self.assertEqual(before['file_size'], after['file_size'])
                if after['version'] == 4:
                    self.assertEqual((after['regions'][6]['kind'], after['regions'][6]['size']),
                                     ('pool', expected_size - space.SCALE3_FILE_SIZE))
                else:
                    self.assertEqual(len(after['regions']), 6)

    @staticmethod
    def pages(row):
        return range(row['va'] // space.PAGE, (row['va'] + row['size'] - 1) // space.PAGE + 1)

    @classmethod
    def pool_pages(cls, report):
        """The pool pages used by the directory page and the spills, leaving out the rows at fixed pool addresses."""
        # b81 integration: every owner at a fixed pool address (the lanes' pages included), not a hand-kept list
        fixed = {*space.LINEUP_SLOT_VA, space.QB_INJURY_REQUEST[:2]}
        fixed |= {(owner, kind) for owner in space.FIXED_PAGE_OWNERS for kind in ("code", "data", "read_only")}
        return {page for a in report['allocations'] if a['va'] >= space.POOL_VA and (a['owner'], a['kind']) not in fixed
                for page in cls.pages(a)}

    def test_separate_rw_request_is_fixed_and_capacity_is_not_borrowed(self):
        for request in ((mode.EXTRA_OWNER, 'data', 8192, 16),
                        (mode.EXTRA_OWNER, 'code', 4096, 16),
                        (mode.EXTRA_OWNER, 'data', 4096, 32)):
            with self.subTest(request=request), self.assertRaises(ValueError):
                space.plan((request,))
        # b778-xs1: a large RW owner never borrows M3's fixed page: it lands whole in the v4 pool instead
        report = space.plan(mode.REQUESTS + (('other_large_state', 'data', 80*1024, 16),))
        other = next(a for a in report['allocations'] if a['owner'] == 'other_large_state')
        m3 = next(a for a in report['allocations'] if a['owner'] == mode.EXTRA_OWNER)
        self.assertGreaterEqual(other['va'], space.POOL_VA)
        self.assertEqual((m3['va'], m3['size']), (mode.EXTRA_VA, 4096))

    def test_full_reservations_cannot_overlap_m3_runtime_state(self):
        rows = space.plan(REQUESTS)['allocations']
        state = next(r for r in rows if (r['owner'], r['kind']) == (mode.OWNER, 'data'))
        # A placement regression into even the last unused word of the primary
        # state must fail before any executable or owner digest can be written.
        with patch.object(space, 'MYCAREER_M3_STATE_VA', state['va'] + state['size'] - 4):
            with self.assertRaisesRegex(ValueError, 'reservation overlap'):
                space.plan(REQUESTS)


@unittest.skipUnless(XBE.is_file(), 'private USA retail XBE required')
class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if XBE.stat().st_size > 16*1024**2:
            raise unittest.SkipTest('retail XBE exceeds 16 MiB')
        cls.retail = XBE.read_bytes()
        if hashlib.sha256(cls.retail).hexdigest() != RETAIL_SHA256:
            raise unittest.SkipTest('USA retail XBE evidence pin differs')

    def test_old_reserved_executable_refuses_before_any_install(self):
        old = space.apply(self.retail, old_requests(REQUESTS), scaleout=True)[0]
        self.assertEqual(space.status(old), 'applied')
        self.assertEqual(mode.status(old), 'foreign')
        with patch.object(space, 'install_code', side_effect=AssertionError('mutation before refusal')):
            with self.assertRaises(ValueError):
                mode.apply(old)
        with self.assertRaisesRegex(ValueError, 'rebuild from base'):
            space.apply(old, REQUESTS, scaleout=True)

    def test_code_and_both_state_blocks_are_sealed_and_replay_exactly(self):
        payload = mode.apply(space.apply(self.retail, REQUESTS, scaleout=True)[0])[0]
        self.assertEqual(mode.status(payload), 'applied')
        replay, receipt = mode.apply(payload)
        self.assertEqual(replay, payload)
        self.assertEqual(receipt['changed_bytes'], 0)
        self.assertEqual(receipt['data_capacity'], 8192)
        code, data = legacy.allocations(payload)
        im = XbeImage(payload)
        self.assertFalse(im.section(code['va']).writable)
        for va in (data['va'], mode.EXTRA_VA):
            self.assertTrue(im.runtime_writable(va, 4096))
            self.assertEqual(im.read(va, 4096), bytes(4096))
            damaged = bytearray(payload)
            damaged[im.offset(va)] = 1
            self.assertEqual(mode.status(bytes(damaged)), 'foreign')

    def test_native_cut_and_partial_squad_companions_refuse_before_install(self):
        from mod_editor.core import nfl2k5_practice_squad as ps
        from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import repin_edit
        damaged=[repin_edit(self.retail,0x2BF9A0,b'\xcc')]
        damaged += [repin_edit(self.retail,s.va,s.patched) for s in ps.sites()
                    if s.name in ('ps_cut','ps_append')]
        for payload in damaged:
            self.assertEqual(mode.status(payload),'foreign')
            with patch.object(space,'install_code',side_effect=AssertionError('mutation before refusal')):
                with self.assertRaises(ValueError):
                    mode.apply(payload)


if __name__ == '__main__':
    unittest.main()
