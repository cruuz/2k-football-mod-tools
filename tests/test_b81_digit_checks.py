"""The two number checks: line colours against the last release, and shapes against a photo."""
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools'), str(ROOT / 'tools/b81_uniforms')]
import digit_colours as C  # noqa: E402
import digit_layers as L  # noqa: E402

RED, ORANGE, BLACK, WHITE = (178, 28, 53), (217, 100, 40), (14, 14, 14), (255, 255, 255)


def digit(lines=((ORANGE, 2), (BLACK, 2)), fill=RED, hole=True, foot=0):
    m = np.zeros((64, 64), bool)
    m[4:60, 14:50] = True
    if hole:
        m[16:48, 28:36] = False
    if foot:
        m[52:60, 50:50 + foot] = True
    out = np.zeros((64, 64, 4), np.uint8)
    left = m
    for colour, wide in reversed(lines):
        inner = ndimage.binary_erosion(left, np.ones((3, 3)), wide)
        out[left & ~inner] = (*colour, 255)
        left = inner
    out[left] = (*fill, 255)
    return out


def test_the_same_lines_pass_and_a_lost_thin_or_wide_line_is_named():
    old = [digit()]
    assert C.compare(old, [digit()]) == []
    gone = C.compare(old, [digit(((BLACK, 4),))])
    assert any('#d96428 gone' in t for t in gone)
    assert any('#d96428 thinner' in t for t in C.compare(old, [digit(((ORANGE, 1), (BLACK, 2)))]))
    assert any('#0e0e0e wider' in t for t in C.compare(old, [digit(((ORANGE, 2), (BLACK, 4)))]))


def test_a_digit_drawn_at_twice_the_size_keeps_its_lines():
    small, big = digit(((BLACK, 2),), WHITE), np.kron(digit(((BLACK, 2),), WHITE), np.ones((2, 2, 1), np.uint8))
    assert C.compare([small], [big]) == []
    wide = np.kron(digit(((BLACK, 4),), WHITE), np.ones((2, 2, 1), np.uint8))
    assert any('#0e0e0e wider' in t for t in C.compare([small], [wide]))


def test_a_line_blurred_over_two_pixels_is_called_paler():
    old, soft = digit(((WHITE, 1), (BLACK, 1)), WHITE), digit(((WHITE, 1), ((134, 134, 134), 2)), WHITE)
    assert C.compare([old], [old]) == []
    assert any('#0e0e0e paler' in t for t in C.compare([old], [soft]))


def test_a_soft_edge_is_not_a_line_of_its_own():
    a = digit(((BLACK, 2),), WHITE).astype(float)
    a[..., :3] = ndimage.gaussian_filter(a[..., :3], (.6, .6, 0))
    assert len(C.flat_colours([a.astype(np.uint8)])) == 2


def photo_of(d, seed=3):
    big = np.kron(d[2:62, 12:62], np.ones((3, 3, 1)))
    a = big[..., 3:] / 255
    im = np.full((*big.shape[:2], 3), (30., 40, 90)) * (1 - a) + big[..., :3] * a
    return np.pad(im, ((30, 30), (30, 30), (0, 0)), mode='edge') + np.random.default_rng(seed).normal(0, 6, (240, 210, 3))


@pytest.mark.parametrize('lines, reach', [(((WHITE, 2),), .9), (((ORANGE, 2), (BLACK, 2)), .6)])
def test_the_photo_tells_the_right_shape_from_a_wrong_one(tmp_path, lines, reach):
    from PIL import Image
    right, wrong = digit(lines, foot=8), digit(lines)
    im = np.full((300, 300, 3), (30, 40, 90), np.uint8)
    im[30:270, 40:250] = photo_of(right).clip(0, 255).astype(np.uint8)
    Image.fromarray(im).save(tmp_path / 'p.png')
    box = [[76, 66], [208, 66], [208, 234], [76, 234]]
    r, _ = L.one((dict(photo=str(tmp_path / 'p.png'), digit='0', corners=box), right, wrong))
    assert r['old'] > reach and r['new'] < r['old'] - L.NOISE and r['old_off'] < 2 < r['new_off']


def test_shapes_are_sorted_into_same_smoothed_and_changed():
    a = digit()
    assert L.compare_shape(a, a.copy()) == ('same', 0.)
    b = a.copy()
    b[4, 14] = 0
    assert L.compare_shape(a, b)[0] == 'smoothed'
    assert L.compare_shape(a, digit(hole=False))[0] == 'changed'
    assert L.compare_shape(a, digit(foot=6))[0] == 'changed'


def test_the_five_digit_rule():
    assert L.enough(set('01259')) and not L.enough(set('0259')) and not L.enough(set('02569'))


def test_blank_numbers_are_compared_as_blank():
    none = np.zeros((64, 64, 4), np.uint8)
    assert C.compare([none], [none]) == []
    assert C.compare([none], [digit()]) == ['digits where the last release has none']
    assert C.compare([digit()], [none]) == ['no digits any more']


def test_a_line_outside_the_measured_corners_is_left_out():
    a = np.zeros((64, 64, 4), np.uint8); a[4:60, 10:54] = (23, 25, 34, 255); a[6:58, 12:52] = (200, 16, 46, 255); a[9:55, 15:49] = (255, 255, 255, 255)
    b = L.without_line(a, (23, 25, 34)); ink = b[..., 3] > 127
    assert ink[6:58, 12:52].all() and ink.sum() == 52 * 40 and (b[..., :3] == a[..., :3]).all()
