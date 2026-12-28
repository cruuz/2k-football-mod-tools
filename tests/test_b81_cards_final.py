"""The colour step and the face mask choice of the final menu cards."""
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b77'), str(ROOT / 'tools/b81_uniforms')]
import cards_final as F  # noqa: E402


def card():
    """A card with a many coloured helmet, a brown garment in soft folds and a tiny red mark on it."""
    now = np.zeros((128, 128, 4), np.uint8)
    now[..., 3] = 255
    n = np.arange(128 * 40).reshape(40, 128) % 200
    now[88:, :, :3] = np.dstack([n, 255 - n, n // 2])
    edit = np.zeros((128, 128), bool)
    edit[:88] = True
    want = now.copy()
    y, x = np.mgrid[:88, :128]
    fold = 40 + 25 * np.sin(x / 9.) + y / 8.
    want[:88, :, :3] = np.dstack([fold + 22, fold, fold * .6]).astype(np.uint8)
    want[20:24, 20:24, :3] = (225, 40, 45)
    return want, now, edit


def test_folds_get_closer_and_the_small_mark_keeps_its_red():
    want, now, edit = card()
    out, seed = F.shades(want, now, edit), F.K.native_palette(want, now, edit)
    off = lambda c: ((c[edit][:, :3].astype(float) - want[edit][:, :3]) ** 2).mean()
    assert off(out) < off(seed)
    assert np.abs(out[21:23, 21:23, :3].astype(int) - (225, 40, 45)).max() <= 12
    assert (out[~edit] == now[~edit]).all() and len(np.unique(out.reshape(-1, 4), axis=0)) <= 256


def test_a_see_through_pixel_inside_does_not_turn_white():
    want, now, edit = card()
    now[..., :3][edit] = 250
    now[50, 60:64, 3] = want[50, 60:64, 3] = 201
    out = F.shades(want, now, edit)
    assert np.abs(out[50, 60:64, :3].astype(int) - want[50, 60:64, :3]).max() <= 24 and (out[..., 3] == now[..., 3]).all()


def test_the_card_shows_which_face_mask_it_has():
    a, b = (np.zeros((40, 40, 1)) for _ in 'ab')
    a[:20], b[20:] = 1, 1
    body = np.full((40, 40, 3), 230.)
    now = np.full((40, 40, 4), 255, np.uint8)
    now[..., :3] = 228
    now[20:, :, :3] = 90                            # bars where only type b leaves cloth free: type a
    assert F.face_mask([a, b], now, body)[0] is a
    assert F.face_mask([a, b], now[::-1], body)[0] is b
    with pytest.raises(ValueError):
        F.face_mask([a, b], np.full((40, 40, 4), 255, np.uint8), body)


def test_the_cloth_reaches_the_helmet_without_a_hole():
    """Giants and Lions 12/22: a gap in the map left old white pixels above the helmet, the lower arm of the 3 looked torn."""
    keep = np.asarray(Image.open(F.MASK)) > 0
    for f in F.CLOTH:
        share = np.asarray(Image.open(f)).astype(int)
        for x in range(30, 122):
            y = int(np.flatnonzero(keep[130:, x])[0]) + 130; run = share[y:y + 5, x]
            assert run[0] >= 200 and (np.diff(run) <= 0).all(), (f.name, x, run)


def test_a_hairline_of_the_render_goes_and_drawn_lines_stay(tmp_path):
    """Cowboys 12/22: a pale line across the 0 where two parts of the body meet, one pixel high, on the white jersey two. The same line elsewhere is drawn."""
    a = np.full((1024, 64, 4), 255, np.uint8); a[..., :3] = (40, 60, 150); a[549:553, 52:, :3] = 250; a[300, 8:50, :3] = 250; a[600:602, 8:50, :3] = 250; want = a.copy()
    a[769, 8:50, :3] = (90, 105, 180); a[550, 8:50, :3] = (60, 80, 160); a[551, 8:50, :3] = (130, 137, 175)
    Image.fromarray(a).save(tmp_path / 'x.png'); assert (np.asarray(Image.open(F.without_seams(tmp_path / 'x.png', tmp_path / 'clean'))) == want).all()


def test_an_older_logo_on_the_card_goes_completely_and_an_air_hole_stays(tmp_path):
    """12/22: the Jaguars' card still showed an older logo while the kit's helmet, old and new, already had today's."""
    def helmet(logo):
        a = np.zeros((256, 256, 4), np.uint8); a[40:220, 40:220] = (200, 200, 200, 255); a[180:185, 60:72, :3] = 20
        if logo: a[100:150, 100:150, :3] = (200, 120, 20)
        return a
    for phase in ('old', 'new'): Image.fromarray(helmet(True), 'RGBA').resize((1024, 1024), 0).save(tmp_path / f'12H0_helmet_{phase}.png')
    now = helmet(False); now[90:160, 90:160, :3] = (20, 20, 120); now[84:90, 90:160, :3] = (170, 170, 200); now[180:185, 60:72, :3] = 90     # another logo, its faint rim, an air hole in another shade
    out, area = F.new_helmet(tmp_path, '12H0', now, now, np.ones((256, 256), bool))
    want = np.asarray(F.K.U.box_reduce(F.K.U.saturate(Image.open(tmp_path / '12H0_helmet_new.png')), 256)); assert np.abs(out[80:165, 85:165, :3].astype(int) - want[80:165, 85:165, :3]).max() <= 8     # the render's own colour curve
    assert not area[178:187, 58:74].any() and (out[178:187, 58:74] == now[178:187, 58:74]).all()
    same = want.astype(np.uint8); out, area = F.new_helmet(tmp_path, '12H0', same, same, np.ones((256, 256), bool)); assert not area.any() and (out == same).all()


def test_a_card_drawn_without_the_kits_fabric_is_old(monkeypatch):
    """The fabric step writes the relief before the uniform art step: a card drawn with the last release's relief does not show the kit that ships."""
    rows = [{'selector': '04A0', 'slot': s, 'composed_sha256': 'new ' + s} for s in F.BUMPS]
    monkeypatch.setattr(F.relief, 'relief_b81u', lambda: {'slots': rows})
    monkeypatch.setattr(F, 'pictures', lambda _package: {'torso': 'art', **{s: 'old ' + s for s in F.BUMPS}})
    monkeypatch.setattr(F.Path, 'read_bytes', lambda _self: b'')
    now = {'torso': 'art', **{s: 'new ' + s for s in F.BUMPS}}
    assert F.stale('04A0', now, 'packages', {}) == []
    assert F.stale('04A0', dict(now, bump_jersey='old bump_jersey'), 'packages', {}) == ['bump_jersey']
    assert F.stale('04A0', now, 'packages', {'helmet_helmet02': {'after': 'new shield'}}) == ['helmet_helmet02']      # 12/23: the shield on the back
    assert F.stale('04A0', dict(now, helmet_helmet02='old shield'), 'packages', {'helmet_helmet02': {'after': 'new shield'}}) == ['helmet_helmet02']


def test_a_kit_without_all_its_fabric_maps_stops_the_card(monkeypatch):
    monkeypatch.setattr(F, 'package_map', lambda _package, _part: F.np.zeros((2, 2, 4), F.np.uint8))
    worn = F.U.sha_rgba(F.np.zeros((2, 2, 4), F.np.uint8)); rows = [{'selector': '04A0', 'slot': s, 'composed_sha256': worn} for s in F.BUMPS]
    assert set(F.fabric(b'', b'', '04A0', {'slots': rows}, None)) == set(F.BUMPS)
    with pytest.raises(Exception, match='fabric maps missing'):
        F.fabric(b'', b'', '04A0', {'slots': rows[:2]}, None)
