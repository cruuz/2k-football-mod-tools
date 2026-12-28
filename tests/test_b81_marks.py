"""The check for marks that a redrawn kit lost against the last release."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/b81_uniforms'))
import marks as M  # noqa: E402


def sleeve():
    a = np.full((128, 128, 3), 250, np.uint8)
    a[40:50] = a[104:114] = (20, 30, 60)          # a stripe on each arm
    a[10:18, 50:70] = a[74:82, 50:70] = (20, 30, 60)   # the mark above it
    return a


def test_a_lost_mark_is_named_and_a_moved_one_is_not():
    old, new = sleeve(), sleeve()
    assert not M.missing(old, new, 'sleeve')
    new[74:82] = 250
    assert [(r, c) for _, r, c, _, _ in M.missing(old, new, 'sleeve')] == [(78, 60)]
    new[80:88, 58:78] = (20, 30, 60)
    assert not M.missing(old, new, 'sleeve')


def test_a_stripe_nearby_does_not_stand_in_for_the_mark():
    old, new = sleeve(), sleeve()
    new[10:18, 50:70] = 250
    new[20:50] = (20, 30, 60)
    assert len(M.missing(old, new, 'sleeve')) == 1


def test_the_two_arms_are_looked_at_apart():
    old, new = sleeve(), sleeve()
    new[74:82] = 250
    new[60:64] = (20, 30, 60)                     # cuff of the upper arm reaches the border
    new[64:80, 58:62] = new[72:80, 48:68] = (20, 30, 60)
    assert not M.missing(old, new, 'sleeve')
