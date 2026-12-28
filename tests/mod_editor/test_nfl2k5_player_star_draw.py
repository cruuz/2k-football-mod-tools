"""Exercise roster copy -> gate -> queue -> decal/model -> actual inline vertices."""
from __future__ import annotations

import importlib.util
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'tools'))
from mod_editor.core import nfl2k5_player_star as ps
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
from tools.player_star.audit import RETAIL

HAVE_UNICORN = importlib.util.find_spec('unicorn') is not None
ALL_SPANS = [f'star_runtime_{va:x}' for va in (0x372D40, 0x3DDD50, 0x38B0D0, 0x2C9110, 0x31E650, 0x3F4640, 0x397E50, 0x387BD0,
                                                 0x3DE4B0, 0x3E2070)]
REVISION, RENDERER = 'team_arrowhead_v6', 'team_arrowhead_star'


def clubs_by_code():
    """art code -> (light, middle, dark) as 0xRRGGBB, from the colour file; None is the fallback."""
    from tools.player_star import shape
    rows = [tuple(int.from_bytes(bytes(c), 'big') for c in row) for row in shape.club_colours()]
    return {**{f'{i:02d}': rows[i] for i in range(31)}, '37': rows[31], None: rows[32]}


def far_by_code():
    """art code -> the solid middle of the far star, as (red, green, blue)."""
    from tools.player_star import shape
    rows = shape.far_colours()
    return {**{f'{i:02d}': rows[i] for i in range(31)}, '37': rows[31], None: rows[32]}


def _with_text_fit(payload):
    """merge round 3: every _apply_all pass also carries stream-ui-text's always-on executable text fit
    (nfl2k5_b81_text_fit), so the owner applied alone is compared with that fit added, as test_nfl2k5_letter_grades does."""
    from mod_editor.core import nfl2k5_b81_text_fit as text_fit
    return text_fit.apply(payload)[0]

class ShapeTests(unittest.TestCase):
    def test_runtime_is_original_and_fits_declared_spans(self):
        self.assertEqual(ps.ENTITY_LIMIT, 22)
        self.assertEqual(ps.RETAIL_STAR_LIST_LIMIT, 9)
        spans = sorted((va, va+size) for va, size, _ in ps.CAVES)
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))
        for va, size, code in ps.CAVES:
            self.assertLessEqual(len(code), size)
            self.assertIn(va, ps.CAVE_PINS)
        target = ps.DRAW_CALL_VA+5+struct.unpack_from('<i', ps.PATCHED_DRAW_CALL, 1)[0]
        self.assertEqual(target, ps.SYMBOLS['star_frame'])


    def test_the_shade_rows_follow_the_games_own_club_codes(self):
        from tools.player_star import shape
        teams = json.loads((ROOT/'data/nfl2k5_scorebug_sprite/team_accents.json').read_text())['teams']
        self.assertEqual(len(shape.CLUBS), 32)
        for row, club in enumerate(shape.CLUBS):
            self.assertEqual(int(teams['LAR' if club == 'LA' and 'LA' not in teams else club]['asset_code']),
                             37 if row == 31 else row, club)

    def test_the_generated_runtime_matches_its_source(self):
        import shutil
        if not all(map(shutil.which, ('as', 'ld', 'objcopy', 'nm'))):
            self.skipTest('GNU binutils absent')
        from tests.i386_toolchain import gnu_ld_elf_i386
        if gnu_ld_elf_i386():
            self.skipTest('GNU binutils for 32-bit ELF absent: ' + gnu_ld_elf_i386())
        from tools.player_star import build_runtime
        self.assertIn(build_runtime.build(), build_runtime.OUT.read_text())


@unittest.skipUnless(RETAIL.is_file(), 'private USA retail XBE absent')
class PatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL.read_bytes()
        cls.patched, cls.receipt = ps.apply(cls.retail)
        buf = bytearray(cls.retail)
        at = ps._offset(buf, ps.GATE_VA)
        buf[at:at+ps.GATE_SIZE] = ps.LEGACY_GATE
        cls.legacy = bytes(buf)
        for name, revision, pins in (
                ('thin', 'thin_v1', ps.LEGACY_OUTLINE_PINS),
                ('bold', 'bold_v2', ps.LEGACY_BOLD_OUTLINE_PINS),
                ('filled', 'filled_v3', ps.LEGACY_FILLED_PINS),
                ('badge', 'gold_badge_v4', ps.LEGACY_BADGE_C_PINS),
                ('outline', 'outline_v5', ps.LEGACY_OUTLINE_STAR_PINS)):
            buf = bytearray(cls.retail)
            at = ps._offset(buf, ps.DRAW_CALL_VA)
            buf[at:at+5] = ps.PATCHED_DRAW_CALL
            fixture = json.loads((ROOT/f'tests/fixtures/nfl2k5_player_star_{revision}.json').read_text())
            for row in fixture['caves']:
                va = int(row['va'], 16)
                code = bytes.fromhex(row['code']).ljust(row['capacity'], b'\x90')
                assert hashlib.sha256(code).hexdigest() == pins[va]
                at = ps._offset(buf, va)
                buf[at:at+len(code)] = code
            for section in _sections(buf):
                buf[section.header_offset+36:section.header_offset+56] = section_digest(bytes(buf), section)
            setattr(cls, name, bytes(buf))
        # the outline star's own variant without the dark under-edge
        buf = bytearray(cls.outline)
        buf[ps._offset(buf, int(fixture['outline_alpha_va'], 16))] = 0
        for section in _sections(buf):
            buf[section.header_offset+36:section.header_offset+56] = section_digest(bytes(buf), section)
        cls.plain_outline = bytes(buf)

    def test_upgrade_status_and_idempotence(self):
        self.assertEqual(ps.status(self.retail), 'retail')
        self.assertEqual(ps.status(self.legacy), 'legacy')
        self.assertTrue(ps.read_settings(self.legacy)['needs_upgrade'])
        self.assertEqual(ps.status(self.patched), 'applied')
        self.assertEqual(ps.read_settings(self.patched)['renderer'], RENDERER)
        upgraded, receipt = ps.apply(self.legacy)
        self.assertEqual(upgraded, self.patched)
        self.assertTrue(receipt['controller_gate_restored'])
        again, receipt = ps.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertEqual(receipt['changed_bytes'], 0)
        self.assertTrue(receipt['already_applied'])

    def test_exact_thin_outline_upgrades_and_preserves_the_retail_gate(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt

        self.assertEqual(ps.status(self.thin), 'legacy')
        settings = ps.read_settings(self.thin)
        self.assertTrue(settings['needs_upgrade'])
        self.assertEqual(settings['renderer_revision'], 'thin_v1')
        self.assertEqual(settings['renderer'], 'white_star_outline')
        upgraded, receipt = ps.apply(self.thin)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt['upgraded_renderer'], 'thin_v1')
        self.assertFalse(receipt['controller_gate_restored'])
        self.assertEqual(ps.read_settings(upgraded)['renderer_revision'], REVISION)
        dispatched, receipt = tt._apply_all(self.thin, None, catch_slider=False, player_star=True)
        self.assertEqual(dispatched, _with_text_fit(self.patched))
        self.assertEqual(receipt['player_star_patch']['upgraded_renderer'], 'thin_v1')
        for va, size, _ in ps.CAVES:
            # Combining individually valid spans from two revisions is foreign.
            if ps._read(self.thin, va, size) == ps._read(self.patched, va, size):
                continue
            b = bytearray(self.thin)
            at = ps._offset(b, va)
            b[at:at+size] = ps._read(self.patched, va, size)
            self.assertEqual(ps.status(bytes(b)), 'foreign')
            with self.assertRaises(ps.PlayerStarError):
                ps.apply(bytes(b))

    def test_exact_bold_outline_upgrades_only_inset_and_digest_through_dispatcher(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt

        self.assertEqual(ps.status(self.bold), 'legacy')
        self.assertEqual(ps.read_settings(self.bold)['renderer_revision'], 'bold_contrast_v2')
        self.assertEqual(ps.read_settings(self.bold)['renderer'], 'white_star_outline')
        self.assertTrue(ps.read_settings(self.bold)['needs_upgrade'])
        upgraded, receipt = ps.apply(self.bold)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt['upgraded_renderer'], 'bold_contrast_v2')
        self.assertFalse(receipt['controller_gate_restored'])
        # the arrowhead star rewrites the five old spans and adds three
        self.assertEqual([edit['label'] for edit in receipt['edits']], ALL_SPANS)
        allowed = set()
        for va, size, _ in ps.CAVES:
            allowed.update(range(ps._offset(self.bold, va), ps._offset(self.bold, va)+size))
        for section in _sections(self.bold):
            allowed.update(range(section.header_offset+36, section.header_offset+56))
        self.assertTrue(all(i in allowed for i, (a, b) in enumerate(zip(self.bold, upgraded)) if a != b))
        dispatched, receipt = tt._apply_all(self.bold, None, catch_slider=False, player_star=True)
        self.assertEqual(dispatched, _with_text_fit(self.patched))
        self.assertEqual(receipt['player_star_patch']['upgraded_renderer'], 'bold_contrast_v2')
        repeat, receipt = tt._apply_all(dispatched, None, catch_slider=False, player_star=True)
        self.assertEqual(repeat, dispatched)
        self.assertTrue(receipt['player_star_patch']['already_applied'])

    def test_exact_filled_white_star_upgrades(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt

        self.assertEqual(ps.status(self.filled), 'legacy')
        settings = ps.read_settings(self.filled)
        self.assertEqual(settings['renderer_revision'], 'filled_contrast_v3')
        self.assertEqual(settings['renderer'], 'white_star_filled')
        self.assertTrue(settings['needs_upgrade'])
        upgraded, receipt = ps.apply(self.filled)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt['upgraded_renderer'], 'filled_contrast_v3')
        self.assertEqual([edit['label'] for edit in receipt['edits']], ALL_SPANS)
        self.assertEqual(ps.read_settings(upgraded)['renderer_revision'], REVISION)
        dispatched, receipt = tt._apply_all(self.filled, None, catch_slider=False, player_star=True)
        self.assertEqual(dispatched, _with_text_fit(self.patched))
        self.assertEqual(receipt['player_star_patch']['upgraded_renderer'], 'filled_contrast_v3')

    def test_badge_c_upgrades(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt

        self.assertEqual(ps.status(self.badge), 'legacy')
        settings = ps.read_settings(self.badge)
        self.assertEqual((settings['renderer_revision'], settings['renderer']), ('gold_badge_v4', 'gold_star_white_rim'))
        self.assertTrue(settings['needs_upgrade'])
        upgraded, receipt = ps.apply(self.badge)
        self.assertEqual(upgraded, self.patched)
        self.assertEqual(receipt['upgraded_renderer'], 'gold_badge_v4')
        self.assertEqual([edit['label'] for edit in receipt['edits']], ALL_SPANS)
        dispatched, receipt = tt._apply_all(self.badge, None, catch_slider=False, player_star=True)
        self.assertEqual(dispatched, _with_text_fit(self.patched))

    def test_the_outline_star_of_betas_76_to_81_upgrades_in_both_variants(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt

        for old, renderer in ((self.outline, 'white_outline_star_under_edge'), (self.plain_outline, 'white_outline_star')):
            with self.subTest(renderer=renderer):
                self.assertEqual(ps.status(old), 'legacy')
                settings = ps.read_settings(old)
                self.assertEqual((settings['renderer_revision'], settings['renderer'], settings['needs_upgrade']),
                                 ('outline_star_v5', renderer, True))
                upgraded, receipt = ps.apply(old)
                self.assertEqual(upgraded, self.patched)
                self.assertEqual(receipt['upgraded_renderer'], 'outline_star_v5')
                self.assertEqual([edit['label'] for edit in receipt['edits']], ALL_SPANS)
                dispatched, receipt = tt._apply_all(old, None, catch_slider=False, player_star=True)
                self.assertEqual(dispatched, _with_text_fit(self.patched))
                self.assertEqual(receipt['player_star_patch']['upgraded_renderer'], 'outline_star_v5')

    def test_an_older_star_beside_somebody_elses_code_in_a_new_span_is_refused(self):
        for old in (self.thin, self.bold, self.filled, self.badge, self.outline, self.plain_outline):
            for va in ps.ADDED_CAVES:
                b = bytearray(old)
                b[ps._offset(b, va)+20] ^= 0xFF
                self.assertEqual(ps.status(bytes(b)), 'foreign')
                with self.assertRaises(ps.PlayerStarError):
                    ps.apply(bytes(b))

    def test_modified_and_mixed_sites_fail_closed(self):
        for source in (self.retail, self.legacy, self.thin, self.bold, self.filled, self.badge, self.outline, self.patched):
            for _, va, code in ps.sites():
                b = bytearray(source)
                b[ps._offset(b, va)] ^= 1
                with self.subTest(source=ps.status(source), va=hex(va)):
                    self.assertEqual(ps.status(bytes(b)), 'foreign')
                    with self.assertRaises(ps.PlayerStarError):
                        ps.apply(bytes(b))
            for va, size, _ in ps.CAVES:
                b = bytearray(source)
                b[ps._offset(b, va)+size-1] ^= 1
                self.assertEqual(ps.status(bytes(b)), 'foreign')
        b = bytearray(self.patched)
        off = ps._offset(b, ps.DRAW_CALL_VA)
        b[off:off+5] = ps.RETAIL_DRAW_CALL
        self.assertEqual(ps.status(bytes(b)), 'foreign')
        for va, pin in ps.PINS:
            b = bytearray(self.retail)
            b[ps._offset(b, va)] ^= 1
            self.assertEqual(ps.status(bytes(b)), 'foreign', hex(va))
        for va, size, _ in ps.CONTEXT_HASHES:
            b = bytearray(self.retail)
            b[ps._offset(b, va)+size-1] ^= 1
            self.assertEqual(ps.status(bytes(b)), 'foreign', hex(va))

    def test_only_declared_sites_and_digests_change(self):
        spans = [(ps._offset(self.retail, va), len(code)) for _, va, code in ps.sites()]
        spans += [(s.header_offset+36, 20) for s in _sections(self.retail)]
        changed = [i for i, (a, b) in enumerate(zip(self.retail, self.patched)) if a != b]
        self.assertEqual(len(changed), self.receipt['changed_bytes'])
        self.assertEqual(len(self.retail), len(self.patched))
        self.assertTrue(all(any(a <= i < a+n for a, n in spans) for i in changed))
        for s in _sections(self.patched):
            self.assertEqual(self.patched[s.header_offset+36:s.header_offset+56], section_digest(self.patched, s))
        self.assertEqual(ps._read(self.patched, ps.GATE_VA, ps.GATE_SIZE), ps.RETAIL_GATE)
        self.assertEqual(self.receipt['sections_repinned'], [0])

    def test_current_stack_does_not_own_new_spans_and_order_is_independent(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt
        from mod_editor.core import nfl2k5_position_pools as pools, nfl2k5_depth_chart_rows as rows
        from mod_editor.core.nfl2k5_cave_oracle import DEFAULT_MANIFEST, ReservationManifest, XbeImage
        flags = dict(catch_slider=True, accel_ramp=True, draft_ai=True, edge_rename=True, returner_fix=True,
                     progression=True, scheme_labels=True, camera=True, kick_rules=True, widescreen=True,
                     overtime=True, team_column=True, seven_on_seven=True, penalties='nfl', uniform_choice='choice',
                     kick_laces=True, franchise_practice=True, prospect_names='modern', dynamic_kickoff=True,
                     practice_squad=True, arc_table=False, kick_power=False)
        stack, _ = tt._apply_all(self.retail, None, **flags)
        stack, _ = pools.apply(stack)
        stack, _ = rows.apply(stack)
        manifest = ReservationManifest.load(DEFAULT_MANIFEST, XbeImage(self.retail))
        for va, size, _ in ps.CAVES:
            self.assertEqual(manifest.overlaps(va, va+size, exclude_owner='nfl2k5_player_star'), [])
            self.assertEqual(ps._read(stack, va, size), ps._read(self.retail, va, size))
        final, _ = ps.apply(stack)
        opposite, _ = tt._apply_all(self.patched, None, **flags)
        opposite, _ = pools.apply(opposite)
        opposite, _ = rows.apply(opposite)
        self.assertEqual(final, opposite)
        self.assertEqual(ps.status(final), 'applied')
        from mod_editor.core import nfl2k5_practice_reserves as reserves
        self.assertEqual(reserves.status(final), 'applied')
        tampered = bytearray(final)
        tampered[ps._offset(final, reserves.STAGE_VA) + 4] ^= 1
        self.assertEqual(ps.status(bytes(tampered)), 'foreign')
        repeat, receipt = tt._apply_all(final, None, player_star=True, catch_slider=False)
        self.assertEqual(final, repeat)
        self.assertTrue(receipt['player_star_patch']['already_applied'])

    def test_cave_references_include_entries_short_branches_and_unaligned_pointers(self):
        from tools.player_star.audit import audit
        result = audit(self.retail)
        self.assertEqual(result['external_references'], [])
        self.assertTrue(all(not row['overlaps'] for row in result['spans']))

    def test_star_composes_with_every_pairwise_owner_in_both_orders(self):
        from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import OWNERS, prerequisites
        from tests import nfl2k5_allocator_stack as stack
        from mod_editor.core import nfl2k5_xbe_space as space

        seed, _ = space.apply(prerequisites(self.retail), stack.REQUESTS, scaleout=True)
        for name, owner in OWNERS:
            with self.subTest(owner=name):
                before_star, _ = owner.apply(seed)
                left, _ = ps.apply(before_star)
                before_owner, _ = ps.apply(seed)
                right, _ = owner.apply(before_owner)
                self.assertEqual(left, right)
                self.assertEqual(ps.status(left), 'applied')
                self.assertEqual(owner.status(left), 'applied')
                self.assertEqual(ps.apply(left)[0], left)
                self.assertEqual(owner.apply(left)[0], left)


@unittest.skipUnless(RETAIL.is_file() and HAVE_UNICORN, 'private XBE or Unicorn absent')
class DrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.player_star.emulate import Machine
        cls.Machine = Machine
        cls.retail = RETAIL.read_bytes()
        cls.fixed, _ = ps.apply(cls.retail)
        b = bytearray(cls.retail)
        off = ps._offset(b, ps.GATE_VA)
        b[off:off+ps.GATE_SIZE] = ps.LEGACY_GATE
        cls.legacy = bytes(b)

    def test_old_patch_accepts_tag_but_skips_cpu_decal_and_controlled_gets_same_ring(self):
        from tools.player_star.emulate import MODEL
        old = self.Machine(self.legacy)
        entities = old.entities([1, 1, 1], controlled=(0,))
        self.assertEqual(old.run(ps.GATE_VA, ecx=entities[1]), 1)
        old.frame()
        self.assertEqual(old.u32(ps.STAR_COUNT_VA)&255, 3)
        self.assertEqual(old.strips, [])
        self.assertEqual([m['model'] for m in old.models], [MODEL])
        new = self.Machine(self.fixed)
        new.entities([1, 1, 1], controlled=(0,))
        new.frame()
        self.assertEqual(new.models, old.models)
        self.assertEqual(new.u32(ps.STAR_COUNT_VA)&255, 1)
        self.assertEqual(len(new.strips[0]['stars']), 6)

    def test_all_22_get_a_star_in_one_draw_across_modes_and_control_assignments(self):
        for mode in range(9):                  # the full field in one mode, a few players in the others (emulation time)
            for controlled in ((), (0,), (1, 3)):
                with self.subTest(mode=mode, controlled=controlled):
                    vm = self.Machine(self.fixed)
                    players = 22 if mode == 4 else 4
                    entities = vm.entities([1]*players, mode=mode, controlled=controlled)
                    vm.frame()
                    self.assertEqual(len(vm.strips), 1)
                    self.assertEqual(vm.u32(ps.STAR_COUNT_VA)&255, len(controlled))
                    self.assertEqual(len(vm.models), len(controlled))
                    draw = vm.strips[0]
                    self.assertEqual((draw['primitive'], draw['transform'], draw['vertex_mode'], draw['world_mode']), (8, 0, 0, 1))
                    self.assertEqual(draw['material_address'] % 16, 0)
                    # every glow first, then every star, so no glow lies over a neighbour's star
                    self.assertEqual([(s['entity'], s['pass']) for s in draw['stars']],
                                     [(e, p) for p in (0, 1) for e in entities])
                    self.assertEqual({len(s['vertices']) for s in draw['stars'] if s['pass'] == 0}, {5*4})
                    self.assertEqual({len(s['vertices']) for s in draw['stars'] if s['pass'] == 1}, {5*40})
                    self.assertEqual(len(draw['vertices']), players*220)

    def _star(self, club=('25', 0), area=900.0):
        vm = self.Machine(self.fixed)
        vm.camera(area)
        vm.entities([1], clubs=(club, ('30', 0)))
        vm.frame()
        glow, star = (s['vertices'] for s in vm.strips[0]['stars'])
        return vm.centers[0], glow, star

    @staticmethod
    def _points(which, far):
        """[(pair, centre, rate, u, r)] of one arm as submitted, ``far`` / 256 of the way to the distance shape."""
        from tools.player_star import shape
        out = []
        for w, pair, centre, rate, mirrored, points in shape.groups():
            if w == which:
                for sign in (1, -1)[:1+mirrored]:
                    out += [(pair, centre, rate, sign*(a+(c-a)*far/256), b+(d-b)*far/256) for (a, b), (c, d) in points]
        return out

    def _check_places(self, middle, glow, star, far):
        cx, cz = middle
        scale = 95.8 / 248.2                   # the edge reaches as far as the earlier star's did
        for vertices, which, per_arm in ((glow, 'glow', 4), (star, 'solid', 40)):
            points = self._points(which, far)
            self.assertEqual(len(points), per_arm)
            for i, (x, y, z, _colour) in enumerate(vertices):
                arm, (_pair, _c, _k, u, r) = 4 - i // per_arm, points[i % per_arm]
                turn = arm * 2 * math.pi / 5
                self.assertAlmostEqual(x, cx + scale*(u*math.cos(turn) + r*math.sin(turn)), places=2)
                self.assertAlmostEqual(z, cz + scale*(u*math.sin(turn) - r*math.cos(turn)), places=2)
                self.assertEqual(y, 5.5)

    def test_five_even_arms_at_the_interpolated_feet_match_the_picked_design(self):
        from tools.player_star import shape
        middle, glow, star = self._star()
        cx, cz = middle
        self._check_places(middle, glow, star, 0)
        # the design's own numbers (design.svg, CHEVRON STACK): tip, wings, tails and notch of both arrowheads
        by_pair = {row[1]: [near for near, _far in row[5]] for row in shape.groups()}
        self.assertEqual(by_pair['white'], [(0, 242), (62, 168), (42, 128), (0, 192)])
        self.assertEqual(by_pair['team'], [(0, 158), (44, 110), (30, 82), (0, 123)])
        # arm 0 points the way every earlier star's first tip did (-z), at the same reach
        tip = min(star, key=lambda v: v[2])
        self.assertAlmostEqual(tip[0], cx, places=2)
        self.assertAlmostEqual(cz - tip[2], 95.8, delta=0.2)
        for q in range(0, len(star), 4):       # no quad is folded or empty: every one is a filled piece
            pts = [(v[0], v[2]) for v in star[q:q+4]]
            area = sum(pts[i][0]*pts[(i+1) % 4][1] - pts[(i+1) % 4][0]*pts[i][1] for i in range(4)) / 2
            self.assertGreater(abs(area), 20)

    def test_small_on_the_screen_it_becomes_one_bold_star_without_a_jump(self):
        shades = clubs_by_code()['25']
        last = None
        for area in (5000, 640.4, 639, 600, 512, 450, 400, 385, 384, 383, 200, 40, 1):
            far = min(256, max(0, 640 - round(area)))
            with self.subTest(area=area, far=far):
                middle, glow, star = self._star(area=area)
                self._check_places(middle, glow, star, far)
                self._check_colours(glow, star, shades, far, far_by_code()['25'])
        # one pixel of size more or less never moves a point by more than half a millimetre per pixel of area
        for area in range(700, 370, -30):
            _, glow, star = self._star(area=area)
            if last:
                self.assertLess(max(math.dist(a[:3], b[:3]) for a, b in zip(last, glow+star)), 30 * .3)
            last = glow+star

    def test_the_size_on_the_screen_counts_not_the_way_the_camera_faces(self):
        middle, *near = self._star(area=500)
        c, s = math.cos(.7)*500**.5/100, math.sin(.7)*500**.5/100
        for matrix in ((c, s, 0, 0, 0, 0, 0, 0, -s, c, 0, 0, 320, 240, 0, 1),          # turned
                       (-c, s, 0, 0, 0, 0, 0, 0, s, c, 0, 0, 320, 240, 0, 1),         # mirrored
                       (2*c, 2*s, 0, 0, 0, 0, 0, 0, -2*s, 2*c, 0, 0, 640, 480, 0, 2)):  # twice as far, twice the zoom
            vm = self.Machine(self.fixed)
            vm.camera(matrix=matrix)
            vm.entities([1])
            vm.frame()
            self._check_places(vm.centers[0], *(s_['vertices'] for s_ in vm.strips[0]['stars']), 140)
        for matrix in ((0,)*16, (1e20,)*16, (float('nan'),)*16):    # a camera that shows nothing: any star, no crash
            vm = self.Machine(self.fixed)
            vm.camera(matrix=matrix)
            vm.entities([1])
            vm.frame()
            self.assertEqual(len(vm.strips[0]['vertices']), 220)

    def _check_colours(self, glow, star, shades, far=0, solid=None):
        light, middle, dark = shades
        def check_gradient(arm, pair, vertices, first, second):
            """The light falls down the whole star: a point's shade depends only on how far down the field it lies
            inside its own arrowhead, so arms that point elsewhere are still lit from the top."""
            points = [p for p in self._points('solid', far) if p[0] == pair]
            cos, sin = math.cos(arm*2*math.pi/5), math.sin(arm*2*math.pi/5)
            self.assertEqual(len(vertices), len(points))
            for vertex, (_pair, centre, rate, u, r) in zip(vertices, points):
                t = (128 + rate*(u*sin - r*cos + centre*cos)/64) / 256
                if not far:
                    self.assertTrue(-.01 <= t <= 1.0, (arm, pair, u, r, t))
                t = min(1, max(0, t))                          # no shade can overflow its byte
                for s in (16, 8, 0):
                    a, b = first >> s & 255, second >> s & 255
                    self.assertAlmostEqual(vertex[3] >> s & 255, a + (b-a)*t, delta=2)
        # the glow: half strength in the middle, nothing at the rim, with the green that turf adds taken out
        red_blue, green = middle & 0xFF00FF, middle >> 8 & 255
        centre, rim = (red_blue | max(0, green-cut) << 8 for cut in (32, 72))
        for i, v in enumerate(glow):
            self.assertEqual(v[3], 0x80000000 | centre if i % 4 == 0 else rim)
        self.assertTrue(all(v[3] >> 24 == 255 for v in star))
        for arm in range(5):
            row = star[arm*40:arm*40+40]
            self.assertEqual({v[3] for v in row[:20]}, {0xFF090B10})
            self.assertEqual({v[3] for v in row[20:24]}, {0xFF000000 | middle})
            check_gradient(4-arm, 'white', row[24:32], 0xFFFFFF, 0xA9BCCB)
            ends = [light, dark]
            if far:                                            # both ends go over to the far star's one colour
                ends = [sum(((c >> s & 255) + (((f - (c >> s & 255))*far) >> 8)) << s for s, f in zip((16, 8, 0), solid))
                        for c in ends]
            check_gradient(4-arm, 'team', row[32:40], *ends)

    def test_every_club_draws_in_its_own_colours_and_anything_else_in_the_picked_green(self):
        shades = clubs_by_code()
        self.assertEqual(len(shades), 33)
        self.assertEqual(shades[None], (0x7DFFDF, 0x00E0A4, 0x00A278))    # the picked green; dark is #00a37a
        from tools.player_star import shape
        for row, drawn in zip(shape._rows(), shape.club_colours()):   # only the dark shade's last bits carry anything
            picked = [[int(row[k][i:i+2], 16) for i in (1, 3, 5)] for k in ('light', 'mid', 'dark')]
            self.assertEqual([list(c) for c in drawn[:2]], picked[:2])
            self.assertTrue(all(abs(a-b) <= limit for a, b, limit in zip(drawn[2], picked[2], (0, 1, 7))))
        for code in shades:
            if code is not None:
                for kind in (0, 4):            # an NFL club and a historic team of it
                    with self.subTest(code=code, kind=kind):
                        _, glow, star = self._star((code, kind))
                        self._check_colours(glow, star, shades[code])
        for club in ((None, 0), ('31', 0), ('36', 0), ('38', 0), ('99', 0), ('', 0), ('AB', 0), ('/0', 0),
                     ('25', 1), ('25', 2), ('25', 3), ('25', 5), ('25', 0xFFFFFFFF)):
            with self.subTest(club=club):
                _, glow, star = self._star(club)
                self._check_colours(glow, star, shades[None])

    def test_the_far_star_stands_out_from_the_grass_and_from_its_white_points(self):
        def lab(rgb):
            r, g, b = (((c/255+.055)/1.055)**2.4 if c > 10.3 else c/255/12.92 for c in rgb)
            x, y, z = ((.4124*r+.3576*g+.1805*b)/.9505, .2126*r+.7152*g+.0722*b, (.0193*r+.1192*g+.9505*b)/1.089)
            x, y, z = (v**(1/3) if v > .008856 else 7.787*v+16/116 for v in (x, y, z))
            return 116*y-16, 500*(x-y), 200*(y-z)
        turf, white = lab((43, 61, 20)), lab((235, 238, 240))  # as the game shows them, day
        for code, solid in far_by_code().items():
            with self.subTest(code=code):
                _, _, star = self._star((code, 0), area=100)
                for arm in range(5):
                    for vertex in star[arm*40+32:arm*40+40]:    # one colour all over
                        self.assertEqual(tuple(vertex[3] >> s & 255 for s in (16, 8, 0)), solid)
                self.assertGreater(lab(solid)[0] - turf[0], 18)
                self.assertGreater(math.dist(lab(solid), turf), 58 if lab(solid)[0] - turf[0] < 25 else 37)
                self.assertGreater(math.dist(lab(solid), white), 29)

    def test_the_glow_keeps_the_team_hue_on_turf(self):
        import colorsys
        turf = (65, 90, 57)                    # measured on a day field in the game
        def hue(rgb):
            return colorsys.rgb_to_hsv(*(c/255 for c in rgb))[0] * 360
        for code in ('03', '18', '07', '11', '24', '02', '15'):    # the blue and purple clubs
            with self.subTest(code=code):
                _, glow, _ = self._star((code, 0))
                colour = [glow[0][3] >> s & 255 for s in (16, 8, 0)]
                seen = [(c+t)/2 for c, t in zip(colour, turf)]
                middle = clubs_by_code()[code][1]
                self.assertLess(abs(hue(seen) - hue([middle >> s & 255 for s in (16, 8, 0)])), 6)

    def test_two_teams_on_one_field_wear_their_own_colours(self):
        shades = clubs_by_code()
        vm = self.Machine(self.fixed)
        # home the Bears (a dark navy club), away the Packers (a green one)
        entities = vm.entities([1]*22, away=range(1, 22, 2), clubs=(('05', 0), ('10', 0)))
        vm.frame()
        stars = {(s['entity'], s['pass']): s['vertices'] for s in vm.strips[0]['stars']}
        for i, entity in enumerate(entities):
            self._check_colours(stars[entity, 0], stars[entity, 1], shades['10' if i % 2 else '05'])

    def test_the_star_follows_the_side_a_traded_player_now_plays_for(self):
        shades = clubs_by_code()
        for away, code in (((), '05'), ((0,), '10')):
            vm = self.Machine(self.fixed)
            vm.entities([1], away=away, clubs=(('05', 0), ('10', 0)))   # the same roster record on the other side
            vm.frame()
            glow, star = (s['vertices'] for s in vm.strips[0]['stars'])
            self._check_colours(glow, star, shades[code])

    def test_frame_cost_stays_bounded(self):
        vm = self.Machine(self.fixed)
        vm.entities([1]*22)
        vm.run(0xF9030, args=(0x3C888889,))
        before = vm.instructions
        vm.run(0x64F18)
        self.assertLess(vm.instructions - before, 700_000)     # 22 stars
        self.assertLess(vm.strips[0]['push_bytes'], 22*220*28 + 80)

    def test_the_x87_stack_and_the_guest_stack_are_left_as_found(self):
        from unicorn.x86_const import UC_X86_REG_FPTAG, UC_X86_REG_FPSW
        vm = self.Machine(self.fixed)
        vm.entities([1]*22)
        vm.uc.reg_write(UC_X86_REG_FPTAG, 0xFFFF)          # every register empty, as FNINIT leaves it
        before = vm.uc.reg_read(UC_X86_REG_FPSW) >> 11 & 7
        vm.frame()
        self.assertEqual(vm.uc.reg_read(UC_X86_REG_FPSW) >> 11 & 7, before)
        self.assertEqual(vm.uc.reg_read(UC_X86_REG_FPTAG), 0xFFFF)

    def test_every_store_lands_in_the_frame(self):
        """Beta 81's first far star kept a value at [ebp+0xff06], 64 KB behind its frame: the constant was called FAR, the
        assembler's own word. xbased stopped there at the end of the coin toss; other machines let it write."""
        import re
        source = (Path(ps.__file__).resolve().parents[2] / 'tools/player_star/runtime.S').read_text(encoding='utf-8')
        names = {name.lower() for name in re.findall(r'^\.set (\w+),', source, re.M)}
        reserved = {'far', 'near', 'short', 'byte', 'word', 'dword', 'type', 'offset', 'size', 'length', 'width', 'high',
                    'low', 'this', 'flat', 'mod', 'not', 'and', 'or', 'xor', 'shl', 'shr', 'eq', 'ne', 'lt', 'le', 'gt', 'ge'}
        self.assertTrue(names)
        self.assertFalse(names & reserved)
        from unicorn import UC_HOOK_MEM_WRITE
        from tools.player_star.emulate import STACK, STACK_BASE, STACK_SIZE
        vm = self.Machine(self.fixed)
        vm.entities([1]*22)
        stores = []
        vm.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, at, size, value, data: stores.append(at + size),
                       begin=STACK_BASE, end=STACK_BASE + STACK_SIZE - 1)
        for area in (900.0, 100.0):                         # the picked design and the far shape
            vm.camera(area)
            vm.frame()
        self.assertTrue(stores)
        self.assertLessEqual(max(stores), STACK + 8)        # nothing above the caller's own arguments

    def test_the_star_with_the_stray_store_is_upgraded_on_a_finished_disc(self):
        """The test discs of 12/22 and 12/23: apply() repairs their executable in place, same length."""
        spans = {va: size for va, size, _ in ps.CAVES}
        self.assertEqual(set(ps.LEGACY_STRAY_STORE_PINS), set(spans))
        current = {va: hashlib.sha256(code + b'\x90' * (size - len(code))).hexdigest() for va, size, code in ps.CAVES}
        changed = {va for va in spans if ps.LEGACY_STRAY_STORE_PINS[va] != current[va]}
        self.assertEqual(changed, {0x31E650, 0x3F4640, 0x387BD0, 0x3DE4B0, 0x3E2070})
        with patch.object(ps, 'LEGACY_STRAY_STORE_PINS', current), patch.object(ps, '_installed', return_value=False):
            self.assertEqual(ps.status(self.fixed), 'legacy')            # all ten spans together, nothing less
            self.assertEqual(ps.read_settings(self.fixed)['renderer_revision'], 'team_arrowhead_v6_stray_store')
        disc = os.environ.get('NFL2K5_STRAY_STAR_XBE')       # the executable of one of those discs
        if disc:
            before = Path(disc).read_bytes()
            self.assertEqual(ps.status(before), 'legacy')
            after, receipt = ps.apply(before)
            self.assertEqual((ps.status(after), len(after)), ('applied', len(before)))
            self.assertEqual(receipt['upgraded_renderer'], 'team_arrowhead_v6_stray_store')

    def test_untagged_and_control_changes_preserve_retail_rendering_and_shared_material(self):
        from tools.player_star.emulate import MATERIAL
        for controlled in ((), (0,), (1,)):
            retail = self.Machine(self.retail)
            retail.entities([0, 0], controlled=controlled)
            retail.frame()
            new = self.Machine(self.fixed)
            new.entities([0, 0], controlled=controlled)
            new.frame()
            self.assertEqual(new.models, retail.models)
            self.assertEqual(new.strips, [])
            before = bytes(new.uc.mem_read(MATERIAL, 128))
            new.uc.mem_write(0xB30C4C+0x53, b'\x01')
            new.frame()
            self.assertEqual([len(d['stars']) for d in new.strips], [2])
            self.assertEqual(bytes(new.uc.mem_read(MATERIAL, 128)), before)

    def test_hud_and_coach_visibility_follow_the_retail_circles(self):
        for ready, visible, coach, coach_visible in ((0, 1, False, True), (1, 0, False, True),
                                                    (1, 1, True, False), (1, 1, True, True)):
            vm = self.Machine(self.fixed, coach=coach, coach_visible=coach_visible)
            vm.entities([1], controlled=(0,))
            vm.set32(ps.DRAW_READY_VA, ready)
            vm.set32(ps.DRAW_VISIBLE_VA, visible)
            vm.frame()
            expected = int(bool(ready and visible and (not coach or coach_visible)))
            self.assertEqual(len(vm.strips), expected)
            self.assertEqual(len(vm.models), expected)

    def test_replay_camera_branch_skips_both_renderers(self):
        for replay in (False, True):
            vm = self.Machine(self.fixed, replay_camera=replay)
            vm.entities([1, 0, 1], controlled=(0,))
            vm.frame()
            self.assertEqual([len(d['stars']) for d in vm.strips], [] if replay else [4])
            self.assertEqual(len(vm.models), 0 if replay else 1)
            self.assertEqual(vm.trace.count(ps.SYMBOLS['star_frame']), 0 if replay else 1)
            self.assertEqual(vm.trace.count(0xF9320), 0 if replay else 1)

    def test_material_copy_changes_only_diffuse_texture_culling_and_depth_write(self):
        from tools.player_star.emulate import MATERIAL
        vm = self.Machine(self.fixed)
        vm.entities([1])
        original = bytes(vm.uc.mem_read(MATERIAL, 128))
        vm.frame()
        expected = bytearray(original)
        struct.pack_into('<I', expected, 0x18, 0xFFFFFFFF)
        struct.pack_into('<I', expected, 0x30, 0)
        struct.pack_into('<I', expected, 0x60, struct.unpack_from('<I', original, 0x60)[0] & 0xF0EFFFFF)
        self.assertEqual(vm.strips[0]['material'], bytes(expected))
        self.assertEqual(bytes(vm.uc.mem_read(MATERIAL, 128)), original)

    def test_no_human_and_inactive_null_or_other_bits(self):
        vm = self.Machine(self.fixed)
        entities = vm.entities([1, 2, 3, 1, 1, 1], inactive=(3,), missing_record=(4,), missing_body=(5,))
        vm.set32(0xE5FC50, 0)
        vm.frame()
        self.assertEqual([s['entity'] for s in vm.strips[0]['stars']], [entities[0], entities[2]]*2)
        self.assertEqual(vm.u32(ps.STAR_COUNT_VA)&255, 0)

    def test_tag_walk_is_bounded_even_with_a_corrupt_cycle(self):
        vm = self.Machine(self.fixed)
        vm.entities([1], cycle=True)
        vm.frame(build=False)  # the retail builder has no corruption bound
        self.assertEqual(len(vm.strips[0]['stars']), 44)

    def test_runtime_copy_and_relocator_preserve_every_tag_byte(self):
        from tools.player_star.emulate import HEAP
        vm = self.Machine(self.fixed)
        # Actual retail record relocator followed by the two-team copy primitive.
        team = HEAP+0x90000
        source = HEAP+0xA0000
        target = HEAP+0xB0000
        for i, tag in enumerate((1, 0x81, 0)):
            record = bytearray((j*3+i)&255 for j in range(0x54))
            for ptr in (0, 0x10, 0x14, 0x2C):
                struct.pack_into('<I', record, ptr, 0)
            record[0x53] = tag
            vm.uc.mem_write(source+i*0x54, bytes(record))
            vm.run(0xE5E70, ecx=source+i*0x54)
            vm.set32(team+i*4, source+i*0x54)
        vm.uc.mem_write(team+0x11C, b'\x03')
        vm.run(0xC3C60, ecx=team, edx=target)
        self.assertEqual(bytes(vm.uc.mem_read(source, 3*0x54)), bytes(vm.uc.mem_read(target, 3*0x54)))
        self.assertEqual([bytes(vm.uc.mem_read(target+i*0x54+0x53, 1))[0] for i in range(3)], [1, 0x81, 0])


if __name__ == '__main__':
    unittest.main()
