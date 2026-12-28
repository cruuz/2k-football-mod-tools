"""sb1: Super Bowl flank marks on the Anniversary fields and the franchise Super Bowl hosts.

The static tests need nothing. The executable test reads the retail XBE (SB1_RETAIL_XBE); the field and host tests
read the retail disc (SB1_RETAIL) and a finished SOFTDRINK build (SB1_BUILT). User-art tests use synthetic placeholder
images (plain shapes), never a real logo."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import numpy as np
from PIL import Image, ImageDraw
from mod_editor.core import nfl2k5_super_bowl_fields as sbf
from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
from mod_editor.core import nfl2k5_super_bowl_walls as walls

RETAIL = os.environ.get('SB1_RETAIL') or os.environ.get('NFL2K5_RETAIL_XISO')
BUILT = os.environ.get('SB1_BUILT')
RETAIL_XBE = os.environ.get('SB1_RETAIL_XBE')
SB_ROWS = [14, 15, 21, 22, 23, 27, 28, 29, 30, 34, 35, 40, 42, 45, 46, 48, 50]


def placeholder(path, size=(400, 200), colour=(230, 0, 200)):
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, size[0] - 10, size[1] - 10], fill=colour + (255,))
    d.text((size[0] // 3, size[1] // 2), 'TEST', fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


class Manifest(unittest.TestCase):
    def test_every_super_bowl_moment_has_flank_marks(self):
        doc = sbf.manifest()
        self.assertEqual([r['row'] for r in doc['rows']], SB_ROWS)
        kinds = {r['row']: r['flank']['kind'] for r in doc['rows']}
        self.assertEqual(kinds[15], 'shield')
        self.assertEqual({r for r, k in kinds.items() if k == 'helmet'}, {21, 22, 23})
        for r in doc['rows']:
            f = r['flank']
            # modern Super Bowls put the event mark on the 25s, the older ones on the 30s and 35s
            self.assertIn(f['from_mid_yd'], (15, 20, 25))
            if r['season'] >= 2003:
                self.assertEqual(f['from_mid_yd'], 25)

    def test_authored_marks_are_pinned_and_load(self):
        for key, item in sbf.manifest()['marks'].items():
            raw = (sbf.ART / item['file']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), item['sha256'], key)
            rgba = sbf.authored(key)
            self.assertEqual(list(rgba.shape[1::-1]), item['size'])
            # the 2003 playoffs logo is a solid plate with its own white edge; every other mark is cut out
            self.assertTrue((key == 'PLAYOFFS_2003' or (rgba[..., 3] == 0).any()) and (rgba[..., 3] == 255).any(), key)
        # no Super Bowl logo is drawn here: every event comes from the logo folder
        self.assertEqual(set(sbf.manifest()['marks']),
                         {f'{club}_HELMET' for club in ('DEN_1997', 'GB_1997', 'TEN_1999', 'STL_1999', 'NE_2001', 'STL_2001')}
                         | {f'{event}_FIELD' for event in ('XLIII', 'XLIV', 'XLVI', 'XLVII', 'XLIX')}
                         # b81: the league, conference and playoff logos of the other NFL Moments fields
                         | {'AFC_disc', 'NFC_1998', 'NFL_disc', 'NFL_2008', 'FOOTBALL_1971', 'SF_oval_1981',
                            'PLAYOFFS_2003', 'WILDCARD', 'DIVISIONAL'})
        self.assertEqual({p.stem for p in (sbf.ART / 'marks').glob('*.png')}, set(sbf.manifest()['marks']))

    def test_team_flanks_follow_the_shipped_end_zones(self):
        """The helmet on each 30 is the club painted in that end zone. North is -z, the right end from the TV side,
        where the NFC clubs of these three games stood."""
        teams = {r['row']: r['flank'].get('teams') for r in sbf.manifest()['rows']}
        self.assertEqual(teams[21], {'N': 'GB', 'S': 'DEN'})
        self.assertEqual(teams[22], {'N': 'STL', 'S': 'TEN'})
        self.assertEqual(teams[23], {'N': 'STL', 'S': 'NE'})

    def test_texture_keeps_a_clear_margin(self):
        mark = sbf.trim(walls.Marks(None, None).user('event', 'XLII')[0])
        tex = sbf.texture(mark)
        self.assertEqual(tex.shape, (128, 128, 4))
        m = sbf.MARGIN
        self.assertFalse(tex[:m, :, 3].any() or tex[-m:, :, 3].any() or tex[:, :m, 3].any() or tex[:, -m:, 3].any())
        along, across = sbf.fitted_box(mark, (9.0, 7.0))
        self.assertTrue(along <= 9.0 + 1e-9 and across <= 7.0 + 1e-9)
        self.assertAlmostEqual(along / across, mark.shape[1] / mark.shape[0], places=6)

    def test_user_art_replaces_the_event_mark(self):
        with tempfile.TemporaryDirectory() as tmp:
            placeholder(Path(tmp) / 'super_bowl' / 'XLII.png')
            got = sbf.sources(sbf.entry(27), walls.Marks(None, tmp))['both']
            self.assertEqual(got[1]['source'], 'user_art')
            self.assertEqual(got[0].shape[:2], (200, 400))
            got = sbf.sources(sbf.entry(28), walls.Marks(None, tmp))['both']
            self.assertEqual(got[1]['source'], 'bundled_logo')

    def test_hosts_table(self):
        self.assertEqual([(h['index'], h['event'], h['slot'], h['source']) for h in hosts.HOSTS],
                         [(1, 'LXII', 's42', 's01'), (2, 'LXIII', 's43', 's20'), (3, 'LXIV', 's41', 's28'),
                          (4, 'LXV', 's44', 's07')])
        self.assertEqual(len(hosts.VARIANTS), 9)


@unittest.skipUnless(RETAIL_XBE, 'SB1_RETAIL_XBE not set')
class Executable(unittest.TestCase):
    """The hiding rules this step relies on, read from the retail executable."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core.nfl2k5_bump_strength import _sections
        cls.xbe = Path(RETAIL_XBE).read_bytes()
        cls.sections = _sections(cls.xbe)

    def at(self, va, n):
        for s in self.sections:
            if s.virtual_address <= va < s.virtual_address + s.raw_size:
                return self.xbe[s.raw_offset + va - s.virtual_address:][:n]
        raise AssertionError(hex(va))

    def wide(self, va):
        raw = self.at(va, 64)
        return raw[:raw.index(b'\0\0\0') + 1].decode('utf-16le').rstrip('\0')

    def test_title_week_materials_are_looked_up_by_name(self):
        # mov edx,<name> before each lookup; the AFC/NFC flags are then forced hidden outside a title week
        self.assertEqual(self.at(0x9C705, 5), b'\xba' + struct.pack('<I', 0xE6662C))
        self.assertEqual(self.at(0x9C778, 5), b'\xba' + struct.pack('<I', 0xE66644))
        self.assertEqual(self.at(0x9C68B, 5), b'\xba' + struct.pack('<I', 0xE66610))
        self.assertEqual(self.wide(0xE6662C), 'AFC_shield')
        self.assertEqual(self.wide(0xE66644), 'NFC_shield')
        self.assertEqual(self.wide(0xE66610), 'playoff_logo')

    def test_renamed_names_are_never_looked_up(self):
        for name in sbf.RENAMES.values():
            self.assertNotIn(name.encode('utf-16le'), self.xbe)
            self.assertNotIn(name.encode(), self.xbe)

    def test_super_bowl_venue_codes(self):
        codes = [self.wide(0xE79528 + 8 * k) for k in range(6)]
        self.assertEqual(codes, ['s40', 's42', 's43', 's41', 's44', 's45'])
        self.assertEqual([h['slot'] for h in hosts.HOSTS], codes[1:5])


@unittest.skipUnless(RETAIL and BUILT, 'SB1_RETAIL and SB1_BUILT not set')
class Fields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_espn25_fields as fields
        from mod_editor.core import nfl2k5_historic_styles as hs
        cls.fields = fields
        with hs.Source(Path(RETAIL)) as retail, hs.Source(Path(BUILT)) as built:
            cls.situ = built.get(identity=hs.SITU_OUTER_ID)
            cls.template = {v: retail.get(f's25{v}.iff') for v in hosts.VARIANTS}
            cls.period, _ = walls.period_shield(retail.get(walls.PERIOD_SHIELD_RESOURCE))
            # midfield's many-star shield of the seasons before 2008, from the disc as the build step takes it
            from mod_editor.core import nfl2k5_modern_venues_2026 as mv
            _, rec, decoded = fields._field_chunk(retail.get('s43dd.iff'))
            cls.old_shield = mv.read_texture(decoded, rec, mv.p8_rows(rec)[mv.rows_by_material(rec)['center_logo']]).copy()
            cls.wordmarks = {}
            for team in ('NYG', 'NE', 'TEN', 'LAR', 'BUF'):
                cls.wordmarks[team] = fields._wordmark(retail.get(fields.WORDMARKS[team] + 'dd.iff'), team)
        cls.catalog = {r['row']: r for r in fields.catalog()}

    def build(self, row, user_art=None):
        code = self.fields.variant(self.situ, row - 1)
        return self.fields._field(self.template[code], self.catalog[row], self.wordmarks, self.old_shield,
                                  walls.Marks(self.period, user_art))

    def overlay(self, span):
        from mod_editor.core import nfl2k5_modern_metlife as mm
        tx = mm._tools()[0]
        chunk = tx.parse_chunks(span, allow_trailing=True)[0]
        rec, dec = mm._scene(span, chunk)
        return rec, dec

    def quads(self, rec, dec, material):
        shape = [s for s in rec['shapes'] if s['name'] == sbf.OVERLAY_SHAPE][0]
        st0 = sbf._stream(shape, 0)
        out = []
        for q in sbf._quads(rec, dec, shape, material):
            P = np.array([struct.unpack_from('<3f', dec, st0['offset'] + st0['stride'] * i) for i in q]) / 100.0
            out.append(P)
        return out

    def test_the_yard_lines_have_the_colours_of_that_day(self):
        from mod_editor.core import nfl2k5_field_line_stripes as stripes
        span, _detail = self.build(27)                              # XLII: every line was white
        self.assertEqual(stripes.lines_2004(self.overlay(span)[1]), [])
        span, _detail = self.build(22)                              # XXXIV: Titans blue 20, Rams gold 20, red and blue 50
        lines = stripes.lines_2004(self.overlay(span)[1])
        self.assertEqual([round(row[0], 2) for row in lines], [30.11, 29.89, 0.11, -0.11, -29.89, -30.11])
        self.assertNotIn('FFFF0000', [row[1] for row in lines])     # San Francisco's red 20s of 2004 are gone

    def test_a_moment_that_was_no_super_bowl_takes_its_layout_from_the_list(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_field_line_stripes as stripes, nfl2k5_scne_builder as sb
        plain, _detail = self.build(7)                              # San Francisco 1980: white lines
        self.assertEqual(stripes.lines_2004(self.overlay(plain)[1]), [])
        key = sorted(sbf.manifest()['marks'])[0]
        layout = dict(row=7, midfield_yd=[12.0, 8.0], midfield_at=[2.5, -1.0], lines={'S25': ['32146E', '32146E'], 'N25': ['32146E', '32146E']},
                      spots=[dict(mark=key, box_yd=[4.0, 4.0], at={'N': [25, -18.0], 'S': [25, 18.0]}),
                             dict(mark=key, box_yd=[4.0, 4.0], at={'S': [12, 0]})])
        midfield = self.fields.art(28, 'center_logo')
        with mock.patch.object(sbf, 'moment', lambda row: layout), \
                mock.patch.object(self.fields, 'art', lambda row, name, _art=self.fields.art:
                                  midfield if name == 'center_logo' else _art(row, name)):
            span, detail = self.build(7)
        rec, dec = self.overlay(span)
        at = sb._rel(dec, 0x14)
        self.assertEqual(struct.unpack_from('<i', dec, at + stripes.MARKER_COUNT)[0], 4)
        table = sb._rel(dec, at + stripes.MARKER_TABLE)
        self.assertEqual([round(struct.unpack_from('<f', dec, table + 64 * k + 0x18)[0] / stripes.YARD_CM, 2) for k in range(4)],
                         [25.11, 24.89, -24.89, -25.11])
        spots = sorted((round(P[:, 2].mean() / sbf.YARD_M, 1), round(P[:, 0].mean() / sbf.YARD_M, 1))
                       for P in self.quads(rec, dec, 'era_flankA'))
        self.assertEqual(spots, [(-25.0, -18.0), (25.0, 18.0)])
        sizes = [np.ptp(P[:, 2]) for P in self.quads(rec, dec, 'era_flankN')]
        self.assertEqual(sorted(size > .1 for size in sizes), [False, True])      # the unused side is folded away
        self.assertEqual(detail['super_bowl_field']['midfield_yd'], [12.0, 8.0])
        table = [struct.unpack_from('<3f', dec, i) for i, _n in sbf.place_single(bytearray(dec), rec, dec, 'center_logo', 1.0, 1.0)]
        self.assertAlmostEqual(np.mean([v[2] for v in table]) / stripes.YARD_CM, 2.5, places=2)       # its own place
        self.assertAlmostEqual(np.mean([v[0] for v in table]) / stripes.YARD_CM, -1.0, places=2)

    def test_every_moment_has_a_layout(self):
        listed = {r['row'] for part in ('rows', 'moments') for r in sbf.manifest()[part]}
        self.assertEqual(listed, set(range(1, 52)))

    def test_xlii_marks_on_both_25s(self):
        span, detail = self.build(27)
        rec, dec = self.overlay(span)
        names = {m['name'] for m in rec['materials']}
        self.assertIn('era_flankA', names)
        self.assertNotIn('AFC_shield', names)
        self.assertIn('NFC_shield', names)            # stays hidden by the executable
        zs = sorted(round(P[:, 2].mean() / sbf.YARD_M, 2) for P in self.quads(rec, dec, 'era_flankA'))
        self.assertEqual(zs, [-25.0, 25.0])
        for P in self.quads(rec, dec, 'era_flankA'):
            self.assertAlmostEqual(P[:, 0].mean(), 0.0, places=3)
        self.assertFalse(detail['geometry_and_descriptors_preserved'])
        self.assertEqual(len(detail['flank_ranges']), 8 + 1 + 4 + 1)    # eight vertices, one name, midfield's four, the line count
        self.assertEqual(detail['super_bowl_flanks']['slots'][0]['source'], 'bundled_logo')    # the real XLII logo

    def test_xxxiv_each_club_on_its_own_side(self):
        span, detail = self.build(22)
        rec, dec = self.overlay(span)
        for material, side in (('era_flankA', 1), ('era_flankN', -1)):
            visible = [P for P in self.quads(rec, dec, material) if np.ptp(P[:, 2]) > 0.1]
            collapsed = [P for P in self.quads(rec, dec, material) if np.ptp(P[:, 2]) <= 1e-6]
            self.assertEqual(len(visible), 1)
            self.assertEqual(len(collapsed), 1)
            self.assertAlmostEqual(visible[0][:, 2].mean() / sbf.YARD_M, side * 20.0, places=2)
        sides = {s['sides']: s['key'] for s in detail['super_bowl_flanks']['slots']}
        self.assertEqual(sides, {'S': 'TEN', 'N': 'STL'})

    def test_midfield_has_the_measured_size_and_the_sideline_strips_are_empty(self):
        for row, size in ((15, (10.4, 11.2)), (45, (10.2, 12.0))):
            self.assertEqual(sbf.entry(row)['midfield_yd'], list(size))
            span, detail = self.build(row)
            rec, dec = self.overlay(span)
            ranges = sbf.place_single(bytearray(dec), rec, dec, 'center_logo', 1.0, 1.0)
            P = np.array([struct.unpack_from('<3f', dec, at) for at, _length in ranges]) / 100.0
            self.assertAlmostEqual(np.ptp(P[:, 2]) / sbf.YARD_M, size[0], delta=0.35)    # the clear margin counts too
            self.assertAlmostEqual(np.ptp(P[:, 0]) / sbf.YARD_M, size[1], delta=0.35)
            self.assertEqual(detail['super_bowl_field']['midfield_yd'], list(size))
        for row in SB_ROWS:
            self.assertFalse(self.fields.art(row, 'playoff_logo')[..., 3].any(), row)

    def test_every_club_stands_at_its_own_end(self):
        """[north, south] = [right, left] from the TV side, read off the broadcast of each game."""
        ends = {14: 'CIN SF', 15: 'BUF NYG', 21: 'GB DEN', 22: 'LAR TEN', 23: 'LAR NE', 27: 'NYG NE', 28: 'PIT ARI',
                29: 'NE NYG', 30: 'ATL NE', 34: 'CAR NE', 35: 'NO IND', 40: 'SF BAL', 42: 'SEA NE', 45: 'PHI NE',
                46: 'SF KC', 48: 'LAR CIN', 50: 'KC SF'}
        self.assertEqual({r: ' '.join(e['team'] for e in self.catalog[r]['endzones']) for r in SB_ROWS}, ends)
        self.assertEqual(sorted(ends), SB_ROWS)

    def test_xxv_period_shields(self):
        span, detail = self.build(15)
        self.assertEqual(detail['super_bowl_flanks']['slots'][0]['source'], 'disc_period_shield')

    def test_user_art_fills_the_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            placeholder(Path(tmp) / 'super_bowl' / 'XLII.png')
            span, detail = self.build(27, tmp)
        self.assertEqual(detail['super_bowl_flanks']['slots'][0]['source'], 'user_art')

    def test_rows_without_a_super_bowl_have_no_flank_marks(self):
        span, detail = self.build(33)
        self.assertNotIn('super_bowl_flanks', detail)
        rec, _ = self.overlay(span)
        self.assertIn('AFC_shield', {m['name'] for m in rec['materials']})


@unittest.skipUnless(BUILT, 'SB1_BUILT not set')
class Hosts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_historic_styles as hs
        from mod_editor.core import nfl2k5_modern_metlife as ml
        with hs.Source(Path(BUILT)) as built:
            cls.s01 = built.get('s01nd.iff')
        with ml._outer_image()(str(BUILT)) as image:
            e = image.entries[ml.ROST_OUTER_INDEX]
            cls.rost = image.read(e.virtual_offset, e.size)

    def test_super_bowl_field_on_the_host_copy(self):
        from mod_editor.core import nfl2k5_espn25_fields as fields
        copy, receipt = hosts.super_bowl_field(self.s01, hosts.HOSTS[0], walls.Marks(None, None))
        _c, rec, dec = fields._field_chunk(copy)
        names = {m['name'] for m in rec['materials']}
        self.assertTrue({'era_midlogo', 'era_flankA'} <= names)
        self.assertFalse({'center_logo', 'AFC_shield'} & names)
        self.assertEqual(receipt['flanks']['slots'][0]['key'], 'LXII')
        self.assertEqual(receipt['flanks']['from_mid_yd'], 25)
        again, _ = hosts.super_bowl_field(self.s01, hosts.HOSTS[0], walls.Marks(None, None))
        self.assertEqual(again, copy)

    def test_host_dressing(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        from mod_editor.core import nfl2k5_super_bowl_walls as w
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        # Nashville's 2004 building or the rebuilt one, whichever the disc carries; the surfaces of the mod's stadiums
        # are compared in test_nfl2k5_super_bowl_scenes.py
        host = next(h for h in hosts.HOSTS if h['code'] == 'h41')
        with hs.Source(Path(BUILT)) as built:
            before = built.get('s28nd.iff')
        copy, receipt = hosts.dress_stadium(before, host)
        _c, rec, dec = w._stadium_chunk(copy)
        _c0, rec0, dec0 = w._stadium_chunk(before)
        art = set(hosts.dressing('h41'))
        kit = {m for m in art if m.startswith(hosts.KIT_PREFIX)}
        self.assertTrue(kit)
        if any(name.startswith(hosts.KIT_PREFIX) for name in mv.rows_by_material(rec0)):
            # the rebuilt building: every surface it draws is painted, and only surfaces it never draws are named as kept
            drawn = hosts.drawn_materials(dec0, rec0)
            self.assertEqual(set(receipt['painted']), (art | {'banner_corp'}) & set(drawn))
            self.assertLessEqual(kit, set(receipt['painted']))
        else:
            # the 2004 building: the board kit's surfaces are named as absent, all others are painted
            self.assertEqual(set(receipt['painted']), (art - kit) | {'banner_corp'})
        self.assertEqual(len(receipt['painted']), len(set(receipt['painted'])))
        self.assertEqual({row['material'] for row in receipt['kept']}, art - set(receipt['painted']))
        rows, mats = mv.p8_rows(rec), mv.rows_by_material(rec)
        rows0, mats0 = mv.p8_rows(rec0), mv.rows_by_material(rec0)
        for material in ('jumbo_tron', 'wall01', 'concrete01'):
            if material in mats:
                np.testing.assert_array_equal(mv.read_texture(dec, rec, rows[mats[material]]),
                                              mv.read_texture(dec0, rec0, rows0[mats0[material]]))
        # the crowd banners keep their cloth cut-outs
        a = mv.read_texture(dec, rec, rows[mats['banner_home_team']])[..., 3] >= 128
        b = mv.read_texture(dec0, rec0, rows0[mats0['banner_home_team']])[..., 3] >= 128
        np.testing.assert_array_equal(a, b)

    def test_rost_rows(self):
        from mod_editor.core import nfl2k5_roster_records as rr
        body = self.rost[rr.RESOURCE_HEADER_SIZE:]
        self.assertTrue(all(hosts.ready(body, h) for h in hosts.HOSTS))
        after, receipt = hosts.rost_hosts(self.rost, hosts.HOSTS)
        self.assertEqual(len(after), len(self.rost))
        records = hosts._records(after[rr.RESOURCE_HEADER_SIZE:])
        self.assertFalse({'s41', 's42', 's43', 's44'} & set(records))
        self.assertEqual(records['h42'][1]['name'][1], 'Super Bowl LXII')
        self.assertEqual(records['h42'][1]['display_name'][1], 'Mercedes-Benz Stadium')
        self.assertEqual(records['h43'][1]['location'][1], 'Las Vegas, NV')
        self.assertEqual(records['h41'][1]['display_name'][1], 'Nissan Stadium')
        self.assertEqual(records['h44'][1]['name'][1], 'Super Bowl LXV')
        self.assertEqual(records['h44'][1]['location'][1], 'Arlington, TX')
        before = hosts._records(self.rost[rr.RESOURCE_HEADER_SIZE:])
        for code in ('s40', 's45', 's01', 's07', 's20', 's28'):
            self.assertEqual(records[code], before[code])
        again, receipt2 = hosts.rost_hosts(after, hosts.HOSTS)
        self.assertEqual(again, after)
        self.assertEqual({r['state'] for r in receipt2}, {'already_applied'})
        # the new codes keep '4' second and never '8' third: the Super Bowl team packages still load (0x62D68)
        for h in hosts.HOSTS:
            self.assertEqual(h['code'][1], '4')
            self.assertNotEqual(h['code'][2], '8')


@unittest.skipUnless(RETAIL_XBE, 'SB1_RETAIL_XBE not set')
class HostCodes(unittest.TestCase):
    def test_season_codes_point_at_the_hosts(self):
        xbe = Path(RETAIL_XBE).read_bytes()
        self.assertEqual(set(hosts.xbe_status(xbe).values()), {'retail'})
        out, receipt = hosts.apply_xbe(xbe, hosts.HOSTS)
        self.assertEqual(set(hosts.xbe_status(out).values()), {'applied'})
        self.assertEqual(len(out), len(xbe))
        changed = [i for i, (a, b) in enumerate(zip(xbe, out)) if a != b]
        digest = set(range(0, 0x1000))   # the header holds the section digests
        self.assertEqual(len([i for i in changed if i not in digest]), 4)
        again, receipt2 = hosts.apply_xbe(out, hosts.HOSTS)
        self.assertEqual(again, out)
        self.assertTrue(receipt2['already_applied'])


if __name__ == '__main__':
    unittest.main()
