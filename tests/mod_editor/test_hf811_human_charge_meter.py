"""Beta 81.1 (hf811 D3): the charge-up ring under a human player without the ability fills again, the payoff stays a star's.

12/31: the indicator comes back for now, so that people see it. The 2004 indicator under the controlled man
is the charge-up ring (0xF8880 draws the meter of the player's state +0x44, packed at 0xF91C0). Since v0.8 the release
recipe has ``abilities_charge_stars_only``: a non-star's meter was cleared every frame, so he never saw the ring (beta 80
too). Now a HUMAN non-star's meter fills while A is held, up to ``HUMAN_METER_CAP`` and never full (no rumble 0xA20F0,
no full state 3), and letting go empties it as in 2004. The use of a charge (0x2D4740) and the instant fill 0x2D46D0
keep the v0.10 rule for everybody; stars and computer players keep the v0.10 rules exactly. Native (Unicorn) on the
pinned USA retail executable; the v0.10 owner is built by the same generator (``_v10_charge``)."""
from __future__ import annotations

import hashlib
import itertools
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_abilities_runtime as patch
from mod_editor.core import nfl2k5_human_tap_burst as human
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256

try:
    import unicorn
    from tests.nfl2k5_abilities_machine import Machine
except ImportError:
    Machine = None

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", str(ROOT / "extracted"))) / "ESPN NFL 2K5 (USA)/default.xbe"
SETTINGS = dict(right_stick_stars_only=True, charge_stars_only=True)        # the release's star rules
GENERATE, INSTANT, USE, RUMBLE = 0x2D43F0, 0x2D46D0, 0x2D4740, 0xA20F0
STAR, NON_STAR = 0x100, 0


def with_v10_policy(payload):
    """The same build with the v0.10 owner (the star charge without the human meter), sealed as apply_shared does."""
    a = patch.allocation(payload)
    content, _ = patch.code_for(a["va"], **{**patch._inspect(payload)[1]}, _v10_charge=True)
    buf = bytearray(payload)
    buf[a["raw"]:a["raw"] + a["size"]] = content
    human._seal_upgrade(payload, buf)
    return bytes(buf)


@unittest.skipUnless(Machine is not None and RETAIL.is_file(), "Unicorn and the pinned USA retail XBE are required")
class HumanChargeMeterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL.read_bytes()
        if hashlib.sha256(cls.retail).hexdigest() != RETAIL_SHA256:
            raise unittest.SkipTest("USA retail hash mismatch")
        cls.new = patch.apply_shared(cls.retail, **SETTINGS)[0]
        cls.v10 = with_v10_policy(cls.new)

    def machine(self, payload, *, controller, word, held=True):
        m = Machine(payload)
        m.rumbles = 0

        def count(_uc, _address, _size, _user):
            m.rumbles += 1
        m.uc.hook_add(unicorn.UC_HOOK_CODE, count, begin=RUMBLE, end=RUMBLE)
        m.player(controller=controller, abilities=word)
        m.u32(m.S + 0x28, 0)                 # nothing in the way of a charge (the native's own conditions)
        m.u32(0xE601E0, 0)
        m.u32(0xE5FF80, 0)
        m.u32(m.T + 0x18, 0x20004 if held else 0x20000)
        return m

    def state(self, m):
        return m.read(m.S + 0x90) & 3, round(m.number(m.S + 0x44), 6)

    def hold(self, m, frames):
        meters = []
        for _ in range(frames):
            m.run(GENERATE)
            meters.append(m.number(m.S + 0x44))
        return meters

    # -- the earlier form ------------------------------------------------------------------------------------------------
    def test_the_v10_owner_reads_as_an_earlier_form_and_upgrades_to_a_fresh_build(self):
        self.assertEqual((patch.revision(self.new), patch.revision(self.v10)), ("universal-sprint", "star-charge-v10"))
        self.assertEqual(patch.status(self.v10), "applied")
        self.assertTrue(patch.read_settings(self.v10)["charge_stars_only"])
        self.assertEqual(patch._inspect(self.v10)[1], patch._inspect(self.new)[1])
        upgraded, receipt = patch.apply_shared(self.v10, **SETTINGS)
        self.assertEqual(upgraded, self.new)
        self.assertIn("star_charge_gate", [edit["label"] for edit in receipt["edits"]])
        self.assertEqual(patch.apply_shared(self.new, **SETTINGS)[0], self.new)

    def test_only_the_owner_slot_two_call_targets_and_the_hop_word_differ(self):
        a = patch.allocation(self.new)
        labels = patch.assembly.LABELS
        new, old = (p[a["raw"]:a["raw"] + a["size"]] for p in (self.new, self.v10))
        changed = {i for i, (x, y) in enumerate(zip(new, old)) if x != y}
        slot = set(range(labels["maintain"], labels["filter"]))                # since 81.2 with the two short exits behind it
        calls = {labels[name] + 4 + k for name in ("consume", "ai_ready") for k in range(1, 5)}
        at = new.index(patch.HOP_DESCRIPTOR.to_bytes(4, "little"), labels["families"]) + 4     # and, since 81.2, the automatic hop's word
        hop = {at, at + 1}
        self.assertEqual((old[at:at + 4].hex(), new[at:at + 4].hex()), ("45080000", "00000000"))
        self.assertTrue(changed - hop and changed <= slot | calls | hop, sorted(changed - slot - calls - hop))
        self.assertEqual(labels["maintain_yes"] - labels["maintain"], 74)

    # -- stars and the computer: as in v0.10 -------------------------------------------------------------------------------
    def test_stars_charge_and_fill_as_before_human_or_computer(self):
        for controller, tier in itertools.product((0, 3, -1), range(4)):
            word = STAR | tier << 14
            with self.subTest(controller=controller, tier=tier):
                results = []
                for payload in (self.new, self.v10):
                    m = self.machine(payload, controller=controller, word=word)
                    m.f32(0xB71D0C, .2)
                    m.run(GENERATE)
                    first = self.state(m)
                    m.run(INSTANT)
                    results.append((first, self.state(m), m.rumbles))
                self.assertEqual(results[0], results[1])
                self.assertEqual(results[0][0][0], 2)
                self.assertEqual(results[0][1], (3, 1.0))

    def test_a_star_human_still_reaches_the_full_charge_and_its_rumble(self):
        for payload in (self.new, self.v10):
            m = self.machine(payload, controller=0, word=STAR)
            meters = self.hold(m, 240)
            self.assertEqual(self.state(m), (3, 1.0))
            self.assertEqual(max(meters), 1.0)
            self.assertEqual(m.rumbles, 1)

    def test_computer_non_stars_are_exactly_as_in_v10(self):
        for word, held, start in itertools.product((NON_STAR, patch.ABILITY_MASK), (True, False), ((0, 0.0), (2, .5), (3, 1.0))):
            with self.subTest(word=hex(word), held=held, start=start):
                results = []
                for payload in (self.new, self.v10):
                    m = self.machine(payload, controller=-1, word=word, held=held)
                    m.u32(m.S + 0x90, 0xA5A50000 | start[0])
                    m.f32(m.S + 0x44, start[1])
                    m.run(GENERATE)
                    after = self.state(m)
                    m.run("filter", regs={"EBX": m.P})
                    results.append((after, self.state(m), m.read(m.T + 0x18)))
                self.assertEqual(results[0], results[1])
                self.assertEqual(results[0][0], (0, 0.0))

    # -- a human without the ability: the ring, no payoff ----------------------------------------------------------------
    def test_a_human_non_star_fills_the_ring_but_never_to_full(self):
        for controller in (0, 1, 2, 3):
            with self.subTest(controller=controller):
                m = self.machine(self.new, controller=controller, word=NON_STAR)
                meters = self.hold(m, 600)                      # ten seconds of A held at 60 pictures a second
                self.assertGreater(meters[0], 0)
                self.assertEqual(meters[:30], sorted(meters[:30]))
                self.assertGreaterEqual(max(meters), patch.HUMAN_METER_CAP)
                self.assertLess(max(meters), patch.HUMAN_METER_CAP + .1)
                self.assertEqual(self.state(m)[0], 2)          # charging, never the full state 3
                self.assertEqual(m.rumbles, 0)
                m.u32(m.T + 0x18, 0x20000)                      # let go of A: the game empties the ring
                m.run(GENERATE)
                self.assertEqual(self.state(m), (0, 0.0))
                old = self.machine(self.v10, controller=controller, word=NON_STAR)
                self.assertEqual(max(self.hold(old, 60)), 0)    # v0.10: no ring at all

    def test_a_tap_shows_a_short_blip(self):
        m = self.machine(self.new, controller=0, word=NON_STAR)
        self.hold(m, 4)
        self.assertGreater(self.state(m)[1], 0)
        m.u32(m.T + 0x18, 0x20000)
        m.run(GENERATE)
        self.assertEqual(self.state(m), (0, 0.0))

    def test_a_human_non_star_cannot_use_or_be_handed_a_charge(self):
        for start in ((2, .5), (2, .76), (3, 1.0)):
            with self.subTest(start=start):
                for payload in (self.new, self.v10):
                    m = self.machine(payload, controller=0, word=NON_STAR)
                    m.u32(m.S + 0x90, 0xA5A50000 | start[0])
                    m.f32(m.S + 0x44, start[1])
                    m.run(USE, stop=0x2DC808, return_address=0x2DC808)   # a charged move asks for it
                    self.assertEqual(self.state(m), (0, 0.0))
                m = self.machine(self.new, controller=0, word=NON_STAR)
                m.run(INSTANT)                                   # the game's instant fill
                self.assertEqual(self.state(m), (0, 0.0))

    def test_a_full_meter_on_a_human_non_star_is_cleared_as_before(self):
        for payload in (self.new, self.v10):
            m = self.machine(payload, controller=0, word=NON_STAR)
            m.u32(m.S + 0x90, 0xA5A50003)
            m.f32(m.S + 0x44, 1)
            m.run("filter", regs={"EBX": m.P})
            self.assertEqual(self.state(m), (0, 0.0))

    def test_outside_live_play_everyone_keeps_the_game_rules(self):
        for payload in (self.new, self.v10):
            m = self.machine(payload, controller=0, word=NON_STAR)
            m.u32(0xE602B8, 7)                                   # not live play (practice, menus)
            m.f32(0xB71D0C, .2)
            m.run(GENERATE)
            self.assertEqual(self.state(m)[0], 2)


if __name__ == "__main__":
    unittest.main()
