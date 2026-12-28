"""The proof per club font: the row's own script must draw exactly the packed digits, without the game's pictures."""
import json, shutil, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b81_uniforms')]
np = pytest.importorskip('numpy'); Image = pytest.importorskip('PIL.Image')
import font_proof as F
from mod_editor.core import nfl2k5_uniform_art_2026 as U

needs_box = pytest.mark.skipif(not (shutil.which('bwrap') and shutil.which('strace')), reason='needs bwrap and strace')
DRAW = '''import sys, os
from PIL import Image, ImageDraw
{first}
os.makedirs(sys.argv[1] + '/' + sys.argv[2], exist_ok=True)
for n in range(10):
    im = Image.new('RGBA', (64, 64)); ImageDraw.Draw(im).rectangle((8, 2, 12 + n, 61), fill=(255, 255, 255, 255)); im.save(f'{{sys.argv[1]}}/{{sys.argv[2]}}/digit_jersey_{{n}}.png')
'''


@pytest.fixture
def club(tmp_path):
    here = tmp_path / 'work'; here.mkdir(); final = tmp_path / 'final'; (final / '21H0').mkdir(parents=True)
    old = np.zeros((64, 64, 4), np.uint8); old[5:50, 5:30] = 200; Image.fromarray(old).save(here / 'reference_sheet.png')
    for n in range(10):
        a = np.zeros((64, 64, 4), np.uint8); a[2:62, 8:13 + n] = 255; Image.fromarray(a).save(final / '21H0' / f'digit_jersey_{n}.png')
    for f in ('source.svg', 'photo.jpg', 'measured.json', 'sheet.png'): (here / f).write_text('{}')
    def go(first='', parts=None, **change):
        (here / 'draw.py').write_text(DRAW.format(first=first)); at = lambda f: str(here / f)
        row = dict(method='shapes', source=[at('source.svg')], command=[sys.executable, 'draw.py', '{out}', '{kit}'], folder=str(here), reference=[at('photo.jpg')], measured=[at('measured.json')]); row.update(change)
        return F.check_part(row, '21H0', parts or [f'digit_jersey_{n}' for n in range(10)], final, at('sheet.png'), {U.sha_rgba(old)}, at('fonts.json'))
    go.here, go.final = here, final; return go


@needs_box
def test_a_script_that_draws_the_packed_digits_is_the_proof(club):
    assert club() == [] and club("open('measured.json').read()") == []


@needs_box
def test_the_games_own_numbers_are_found_under_any_name(club):
    assert any('under another name' in m for m in club("Image.open('reference_sheet.png').load()", source=[str(club.here / 'reference_sheet.png')]))
    shutil.copy(club.here / 'sheet.png', club.here / 'digit_jersey_3.png')
    assert any('old picture' in m for m in club("open('digit_jersey_3.png', 'rb').read()"))
    assert any('old picture' in m for m in club("import subprocess; subprocess.run(['cat', 'digit_jersey_3.png'], stdout=-3)"))


@needs_box
def test_an_unnamed_file_another_picture_or_a_missing_digit_keeps_it_open(club):
    (club.here / 'notes.txt').write_text('x'); assert any('does not name' in m for m in club("open('notes.txt').read()"))
    assert any('does not draw digit_arm_0' in m or 'digit_arm_0 is not in final' in m for m in club(parts=['digit_arm_0']))
    a = np.asarray(Image.open(club.final / '21H0/digit_jersey_4.png')).copy(); a[30, 9, 0] = 254; Image.fromarray(a).save(club.final / '21H0/digit_jersey_4.png')
    assert club() == ['digit_jersey_4: the script draws another picture than final']


@needs_box
def test_the_script_can_not_write_outside_its_folder_or_reach_the_network(club):
    assert any('the script stops' in m for m in club("open('left.txt', 'w').write('x')")) and not (club.here / 'left.txt').exists()
    assert any('the script stops' in m for m in club("import socket; socket.create_connection(('1.1.1.1', 53), 3)"))


def test_empty_fields_and_missing_files_are_named(club):
    assert club(source=[], measured=[]) == ['empty: source, measured']
    assert club(method='font', measured=[], reference=[str(club.here / 'gone.jpg')]) == [f"does not exist: {club.here / 'gone.jpg'}"]
    assert club(method='traced') == ['method is font or shapes']


def test_the_count_is_by_club_in_three_states():
    r = {'21H0': {'numbers': dict(state='proven'), 'names': dict(state='rule')}, '08H0': {'numbers': dict(state='partly', digits=3)}, '10H0': {'numbers': dict(state='over_old', digits=1)}, '10A0': {'numbers': dict(state='open')}}
    assert F.count(r) == ['1 proven, 1 partly measured, 1 laid over old shapes, 1 not checked, 1 by rule', 'DEN: numbers partly measured (3 digits) 08H0', 'GB: numbers not checked 10A0; numbers laid over old shapes 10H0', 'PHI: names by rule 21H0; numbers proven 21H0']


def test_a_hold_keeps_a_font_open_with_its_reason(club, monkeypatch):
    monkeypatch.setattr(F, 'check_part', lambda *a: []); f = club.here / 'fonts.json'; f.write_text(json.dumps({'21': dict(method='shapes', kits={'21H0': {}}, names={})})); go = lambda holds: F.check(club.here, club.final, [f], holds)['21H0']['numbers']
    assert go({})['state'] == 'proven'; r = go({'21H0': {'numbers': dict(state='partly', digits=2, why='2 of 5')}}); assert (r['state'], r['missing'], r['digits']) == ('partly', ['partly measured: 2 of 5'], 2)


def test_old_numbers_are_measured_against_the_new_jersey():
    import old_numbers as O
    def digit(fill, edge, top=2, tile=64):
        a = np.zeros((tile, tile, 4), np.uint8); a[top:62, 10:40] = (*edge, 255); a[top + 4:58, 14:36] = (*fill, 255); return a
    red, white, green, grey = (200, 16, 46), (255, 255, 255), (32, 72, 60), (59, 59, 59)
    assert O.compare(digit(white, red), digit((250, 250, 250), red), green) == []
    assert O.compare(digit(grey, red), digit((49, 29, 0), red), white) == ['colours 3b3b3b c8102e instead of 311d00 c8102e']
    assert O.compare(digit(white, white), digit(white, red), green) == ['layers ffffff instead of ffffff c8102e']
    assert O.compare(digit(white, red, top=9), digit(white, red), green) == ['rows (9, 62) instead of (2, 62)']
    assert O.compare(digit(white, red, tile=64)[:, :], digit(white, red, tile=96), green) == ['tile 64 instead of 96']
    assert O.compare(digit(green, green), digit(green, green), green) == ['20483c hard to read on 20483c']


def test_only_unproven_clubs_keep_their_old_numbers(tmp_path):
    import pack_final as P
    f = tmp_path / 'r.json'; f.write_text(json.dumps({'10H0': {'numbers': dict(state='over_old')}, '08H0': {'numbers': dict(state='partly')}, '04H0': {'numbers': dict(state='open'), 'names': dict(state='proven')}, '00H0': {'numbers': dict(state='proven')}, '01H0': {'numbers': dict(state='rule')}, '16H0': {'names': dict(state='open')}}))
    assert P.open_numbers(f) == {'10H0', '08H0', '04H0'}


def test_the_colour_change_keeps_shape_and_blends():
    import pack_final as P
    a = np.zeros((4, 4, 4), np.uint8); a[0] = (0xa0, 0x1c, 0x20, 255); a[1] = (0xad, 0x8a, 0x2e, 255); a[2] = (0xa6, 0x53, 0x27, 90)
    b = P.change_colours(a, P.OLD_NUMBER_COLOURS['13A0', 'digit_arm_'])
    assert tuple(b[0, 0]) == (0xe4, 0x28, 0x2e, 255) and tuple(b[1, 0]) == (0xf7, 0xc5, 0x42, 255) and (b[..., 3] == a[..., 3]).all()
    assert all(abs(int(v) - w) <= 2 for v, w in zip(b[2, 0], (0xed, 0x76, 0x38, 90)))
    c = np.full((2, 2, 4), 0x3b, np.uint8); assert (P.change_colours(c, P.OLD_NUMBER_COLOURS['30A0', 'digit_arm_'])[..., :3] == (0x31, 0x1d, 0)).all()


def test_a_kept_digit_may_be_missing_and_no_other(club, tmp_path, monkeypatch):
    seen = []; monkeypatch.setattr(F, 'check_part', lambda r, kit, parts, *a: seen.append(parts) or [])
    (club.final / '21H0' / 'digit_jersey_5.png').unlink(); files = club.here / 'fonts.json'
    files.write_text(json.dumps({'21': dict(method='shapes', command=['x'], kits={'21H0': dict(compare='x')})})); (tmp_path / 'packages').mkdir()
    go = lambda **k: (seen.clear(), F.check(tmp_path / 'packages', club.final, [files], **k), seen[0] if seen else None)[2]
    assert len(go(kept={'21': '5'})) == 9 and len(go(kept={'21': '4'})) == 10 and len(go()) == 10 and go(only=['04']) is None
