"""tools/b81_uniforms/relief_check.py: the check before packing that every raised mark lies on the printed one."""
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/b81_uniforms'))
import relief_check as R

CLOTH, INK = (10, 20, 60), (240, 240, 240)


def wedge(shape, x, y):
    """A slanted wedge, thin at one end: 18 wide, 9 high, first pixel at (x, y)."""
    m = np.zeros(shape, bool)
    for i in range(18):
        top = y + 8 - i * 8 // 17
        m[top:min(top + 1 + i // 4, y + 9), x + i] = True
    return m


@pytest.fixture
def kit(tmp_path, monkeypatch):
    """Builds one kit: ``print_at``/``relief_at`` = place of the swoosh per arm or None."""
    def make(print_at, relief_at, shield=(156, 72), printed_shield=(156, 72)):
        sleeve, relief = np.zeros((128, 128, 3), np.uint8) + np.uint8(CLOTH), np.zeros((128, 128), bool)
        for half, (p, r) in enumerate(zip(print_at, relief_at)):
            if p: sleeve[64 * half:64 * half + 64][wedge((64, 128), *p)] = INK
            if r: relief[64 * half:64 * half + 64] |= wedge((64, 128), *r)
        crest = np.random.default_rng(1).integers(60, 255, (16, 12, 3), np.uint8)
        def body(at):
            t = np.zeros((256, 512, 3), np.uint8) + np.uint8(CLOTH); t[at[1]:at[1] + 16, at[0]:at[0] + 12] = crest; return t
        def mask(at):
            m = np.zeros((256, 512), bool); m[at[1]:at[1] + 16, at[0]:at[0] + 12] = True; return m
        final, old = tmp_path / 'final' / '99H0', body((156, 72)); final.mkdir(parents=True)
        Image.fromarray(sleeve).save(final / 'sleeve.png'); Image.fromarray(body(printed_shield)).save(final / 'torso.png')
        for name, at in (('new', shield), ('last', (156, 72))):
            (tmp_path / name).mkdir(); np.savez(tmp_path / name / '99H0.npz', sleeve__swoosh=relief, shield=mask(at))
        real = R.art
        monkeypatch.setattr(R, 'art', lambda p, f, k, part: (old.astype(int), False) if f == '/nonexistent' else real(p, f, k, part))
        empty = [str(tmp_path / n) for n in ('none1', 'none2')]
        code = R.main([str(tmp_path), str(tmp_path / 'final'), ':'.join([str(tmp_path / 'new'), str(tmp_path / 'last'), *empty]), str(tmp_path / 'out.csv'), '99H0'])
        return code, (tmp_path / 'out.csv').read_text()
    return make


PLACE = ((55, 6), (50, 10))


def test_marks_on_their_print_pass(kit):
    code, table = kit(PLACE, PLACE)
    assert not code and [line.split(',')[1] for line in table.splitlines()[1:]] == ['arm1', 'arm2', 'shield']


@pytest.mark.parametrize('relief, word', [(((58, 6), (50, 10)), 'off by 3.0'), ((None, (50, 10)), 'no relief')])
def test_a_moved_or_missing_relief_stops(kit, relief, word):
    code, table = kit(PLACE, relief)
    assert code and word in table


def test_a_relief_without_print_stops(kit):
    code, table = kit((PLACE[0], None), PLACE)
    assert code and 'relief without a mark' in table and 'printed on one arm only' in table


def test_a_shield_that_moved_on_the_cloth_is_followed(kit):
    code, table = kit(PLACE, PLACE, printed_shield=(156, 77))
    assert code and 'off by 5.0' in table


def test_a_shield_whose_relief_moved_along_passes(kit):
    assert not kit(PLACE, PLACE, shield=(156, 77), printed_shield=(156, 77))[0]
