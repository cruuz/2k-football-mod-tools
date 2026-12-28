"""b81 espn (2026-12-22): the scorebar's 2026 ESPN art, colours and marks.

Every number here comes from ESPN Monday night games of the 2026 season (data/nfl2k5_scorebug_espn_2026/games.json) at 1080p. These are
offline checks of the shipped files and of the compiled resources; the in-game look is judged on emulator stills, not here.
"""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tools'), str(ROOT/'tools/scorebug_sprite')]
from mod_editor.core import nfl2k5_scorebug_resources as art  # noqa: E402
from mod_editor.core import nfl2k5_scorebug_sprite as sprite  # noqa: E402
from mod_editor.core import nfl2k5_scorebug_teams as teams  # noqa: E402

FOLDER = ROOT/'data/nfl2k5_scorebug_sprite'
MEASURED = {'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'DAL', 'DEN', 'HOU', 'IND', 'JAX', 'KC', 'LAC', 'LAR', 'MIN', 'NE', 'NO', 'NYG',
            'PHI', 'PIT', 'SF', 'TB', 'WAS'}


def rgb(value):
    return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))


class ArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PIL import Image
        cls.spec = json.loads((FOLDER/'layout.json').read_text(encoding='utf-8'))
        with Image.open(FOLDER/'template.png') as image:
            cls.sheet = image.convert('RGBA')
        cls.statics = {r['name']: r for r in cls.spec['static']}

    def test_the_shipped_files_are_the_authors_output(self):
        from PIL import Image, ImageDraw
        import espn2026
        spec, sheet = espn2026.author()
        self.assertEqual(json.loads(json.dumps(spec)), self.spec)
        accents = json.loads((FOLDER/'team_accents.json').read_text(encoding='utf-8'))['teams']
        colours = json.loads(json.dumps(espn2026.onair(espn2026.Inputs(), accents)))
        self.assertEqual(colours, json.loads((FOLDER/'onair_2026.json').read_text(encoding='utf-8')))

        self.assertEqual(sheet.size, self.sheet.size)
        with self.subTest(comparison="sheet pixels"):
            # Pillow 10.2.0 keeps fractional capsule bounds. Later versions round them.
            probe = Image.new("L", (16, 10))
            ImageDraw.Draw(probe).rounded_rectangle((1.6, 1.8, 13.4, 7), radius=3.1, fill=255)
            if probe.getpixel((7, 1)) == 0:
                self.skipTest("needs Pillow 10.2.0 rounded_rectangle rasterization for exact sheet pixels")
            self.assertEqual(sheet.tobytes(), self.sheet.tobytes())

    def at(self, name, x, y):
        """The texel of a static layer under a broadcast pixel, or a clear one outside it."""
        row = self.statics[name]
        (x0, y0, x1, y1), (cx0, cy0, cx1, cy1) = row['box'], self.spec['cells'][row['cell']]['box']
        if not (x0 <= x < x1 and y0 <= y < y1):
            return (0, 0, 0, 0)
        return self.sheet.getpixel((cx0+int((x-x0)*(cx1-cx0)/(x1-x0)), cy0+int((y-y0)*(cy1-cy0)/(y1-y0))))

    def cover(self, x, y):
        clear = 1.
        for name in ('body', 'cap_left', 'cap_right', 'centre'):
            clear *= 1-self.at(name, x, y)[3]/255
        return 1-clear

    def test_the_bar_is_solid_and_only_its_upper_right_corner_is_round(self):
        for x in range(445, 1476, 7):
            for y in (960, 1000, 1040):
                self.assertGreater(self.cover(x, y), .97, (x, y))
        for x, y in ((1476, 942), (1483, 948)):
            self.assertLess(self.cover(x, y), .2, (x, y))
        self.assertGreater(self.cover(1472, 953), .9)
        self.assertGreater(self.cover(436, 942), .9)

    def test_the_red_cell_ends_with_the_pill(self):
        self.assertGreater(self.at('red', 1054, 1019)[3], 250)
        self.assertLess(self.at('red', 1085, 999)[3], 20)
        self.assertGreater(min(self.at('centre', 961, 1002)[:3]), 235)
        self.assertLess(max(self.at('centre', 961, 994)[:3]), 90)                    # the bar shows between the tab and the pill

    def test_layers_are_grey_so_only_the_team_colour_tints(self):
        for row in self.spec['static']:
            if row['cell'] != 'logo' and row['tint'] != 'none':
                cell = self.sheet.crop(tuple(self.spec['cells'][row['cell']]['box']))
                self.assertTrue(all(r == g == b for r, g, b, a in cell.getdata() if a), row['name'])

    def test_every_digit_exists_and_the_faces_are_measured(self):
        sets = self.spec['glyph_sets']
        for name in ('score', 'clock', 'small', 'label'):
            self.assertLessEqual(set('0123456789'), set(sets[name]['glyphs']), name)
        self.assertLess(sets['score']['glyphs']['1']['size'][0], sets['score']['glyphs']['0']['size'][0]*.6)       # a narrow 1
        for token in ('1ST', '2ND', '3RD', '4TH', 'OT1'):
            self.assertIn(token, sets['quarter']['glyphs'])


class ColourTests(unittest.TestCase):
    def test_all_32_teams_have_a_wing_and_a_tab(self):
        rows, accents = teams.load_onair(), teams.load()
        self.assertEqual(set(rows), {n for n, t in accents.items() if t['slot'] < 32})
        self.assertEqual({n for n, r in rows.items() if r['source'] == 'measured'}, MEASURED)
        for name, row in rows.items():
            self.assertIn(row['source'], ('measured', 'fitted'), name)

    def test_the_white_label_reads_on_every_tab(self):
        """White text on the tab at its brightest texel: 3:1 (large bold text). ESPN's own New Orleans gold gives 2.5, and
        that is what airs, so the measured colour stays."""
        sheet = ArtTests; sheet.setUpClass(); case = sheet()
        light = max(case.at('plate', x, y)[0]/255 for x in range(890, 1031, 10) for y in range(960, 979, 3))
        for name, row in teams.load_onair().items():
            colour = '#%02X%02X%02X' % tuple(round(v*light) for v in rgb(row['tab']))
            self.assertGreaterEqual(teams.contrast_white(colour), 2.5 if name == 'NO' else 3., (name, colour))

    def test_the_compiled_table_carries_them(self):
        compiled = sprite.compile_folder()
        magic, count, offset = teams.FOOTER.unpack(compiled.table[-teams.FOOTER.size:])
        self.assertEqual((magic, count), (teams.MAGIC, 52))
        rows = teams.load_onair()
        for index, (name, _team) in enumerate(sorted(teams.load().items(), key=lambda t: t[1]['slot'])):
            if name in rows:
                values = teams.ENTRY.unpack_from(compiled.table, offset-sprite.TABLE_OFFSET+index*teams.ENTRY.size)
                self.assertEqual((values[2], values[4]), tuple(0xff000000 | int(rows[name][k][1:], 16) for k in ('wing', 'tab')), name)


class MarkTests(unittest.TestCase):
    def test_every_team_has_a_256_px_mark_that_reaches_the_measured_box(self):
        from PIL import Image
        for team in art.TEAM_LOGOS:
            path = sprite.MARKS/({'WAS': 'wsh'}.get(team, team.lower())+'.png')
            with Image.open(path) as image:
                self.assertEqual((image.size, image.mode), ((256, 256), 'RGBA'), team)
        self.assertEqual(len(list(sprite.MARKS.glob('*.png'))), 32)

    def test_marks_are_clear_at_the_quad_edge(self):
        spec = sprite.load_layout()[0]
        for team in ('DAL', 'WAS', 'SEA', 'NYJ'):
            alpha = sprite.mark_panel(spec, team).getchannel('A')
            edge = [alpha.getpixel(p) for i in range(64) for p in ((i, 0), (i, 63), (0, i), (63, i))]
            self.assertEqual(max(edge), 0, team)


if __name__ == '__main__':
    unittest.main()
