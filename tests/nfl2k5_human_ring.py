"""Beta 81.1 (hf811 D3): what the older sprint tests expect of a HUMAN player without the star ability holding A.

Before D3 such a player's charge-up ring (state +0x44) stayed empty. Since D3 it fills at the game's own rate, one step per
picture, and stops at the first step at or above ``HUMAN_METER_CAP``, always below full; the charge state (+0x90 & 3) never
reaches 3, so there is no charged burst, and letting go empties it as in 2004 (tests/mod_editor/test_hf811_human_charge_meter.py
is the owner's own test). An executable that carries the v0.10 star-charge policy (revision "star-charge-v10", for example the
pinned v0.6.1 base) keeps the ring empty, as it shipped. Stars and computer players are not touched by D3, and neither are the
decoded input and the command of a frame.
"""
from __future__ import annotations

from mod_editor.core import nfl2k5_abilities_runtime as abilities

CAP = abilities.HUMAN_METER_CAP


def ring_fills(payload: bytes) -> bool:
    """Whether a human non-star's ring fills on this executable (False on the v0.10 star-charge policy)."""
    return abilities.revision(payload) != "star-charge-v10"


def assert_held(test, payload: bytes, meters, state: int) -> None:
    """``meters``: the ring after each picture of A held from empty; ``state``: +0x90 & 3 after the last one."""
    test.assertNotEqual(state, 3)                                   # never the full charge, so never a charged burst
    if not ring_fills(payload):
        test.assertEqual(max(meters), 0)
        test.assertEqual(state, 0)
        return
    step = meters[0]
    test.assertGreater(step, 0)
    test.assertLess(step, CAP)
    top = max(meters)
    test.assertGreaterEqual(top, CAP)                               # the first step at or above the cap
    test.assertLess(top, CAP + step)
    test.assertLess(top, 1)
    reached = meters.index(top)
    for before, after in zip(meters[:reached], meters[1:reached + 1]):
        test.assertAlmostEqual(after - before, step, places=5)      # the game's own rate, one step a picture
    test.assertEqual(set(meters[reached:]), {top})                  # and there it stays while A is held


def assert_one_step(test, payload: bytes, first: float, again: float) -> None:
    """A press from empty (``first``), a release, and a press again (``again``): one fill step each time, below the cap."""
    if not ring_fills(payload):
        test.assertEqual((first, again), (0, 0))
        return
    test.assertGreater(first, 0)
    test.assertLess(first, CAP)
    test.assertEqual(again, first)
