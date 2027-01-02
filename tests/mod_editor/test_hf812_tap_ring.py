"""Hotfix 81.2: the ring under the player shows a sprint that is tapped, not only one that is held.

Reported by 12 to 13 people on beta 81.1: "nothing happens, it seems when I hold down A. But when I tap it fast, the runner
does move faster." The game draws the ring from the charge meter (0xF91C0), and a tap never fills that. Now the ring also
shows what is left of a tap burst, for a person's player only. Unicorn on the game's own code at 0xF91C0, before and after."""
from __future__ import annotations

import hashlib
import itertools
import os
from pathlib import Path
import unittest

from mod_editor.core import nfl2k5_abilities_runtime as abilities
from mod_editor.core import nfl2k5_human_tap_burst as human
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256, XbeImage

try:
    from unicorn import x86_const as x86
    from tests.nfl2k5_abilities_machine import Machine
except ImportError:
    Machine = None

ROOT = Path(__file__).resolve().parents[2]
RETAIL = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", str(ROOT / "extracted"))) / "ESPN NFL 2K5 (USA)/default.xbe"
SETTINGS = dict(right_stick_stars_only=True, charge_stars_only=True)        # the release's star rules
SITE, AFTER = 0xF91C0, 0xF91C9


def as_beta_811(payload):
    """The same build with the sprint code of beta 81.1: the tap curve for everybody, the ring read by the game alone."""
    a = next(r for r in space.layout(payload)["allocations"] if r["owner"] in (human.OWNER, human.LEGACY_OWNER))
    code, labels, _ = human.code_for(a["va"], shared=True, ring=False)
    buf, image = bytearray(payload), XbeImage(payload)
    buf[a["raw"]:a["raw"] + human.CODE_SIZE] = code
    name, va, before = human.RING_HOOK
    for va, blob in [(va, before)] + [(v, after) for _, v, _, after in human.sites(labels)]:
        at = image.offset(va, len(blob))
        buf[at:at + len(blob)] = blob
    human._seal_upgrade(payload, buf)
    return bytes(buf)


@unittest.skipUnless(Machine is not None and RETAIL.is_file(), "Unicorn and the pinned USA retail XBE are required")
class TapRing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = RETAIL.read_bytes()
        if hashlib.sha256(retail).hexdigest() != RETAIL_SHA256:
            raise unittest.SkipTest("USA retail hash mismatch")
        cls.new = abilities.apply_shared(retail, **SETTINGS)[0]
        cls.old = as_beta_811(cls.new)

    def ring(self, payload, *, controller=0, burst=True, left=0.5, meter=0.0, length=0.6):
        """The ring the game packs for its picture, 0 to 255, and everything the call may not touch."""
        m = Machine(payload)
        m.player(controller=controller)
        m.u32(m.S + 4, human.TAP_BURST_STATE if burst else 0x50F4EC)
        m.f32(m.S + 0x44, meter)
        m.f32(m.S + 0xD8, length)
        m.f32(m.S + 8, length - left)
        keep = dict(EAX=m.S, EDI=m.P, ECX=0x1234, EDX=0x5678, EBX=0x9ABC, ESI=0xDEF0, EBP=0x1357)
        m.run(SITE, stop=AFTER, regs=keep)
        del keep["EAX"]                                     # the game's next call (0xF7C30) sets it before anything reads it
        self.assertEqual({n: m.uc.reg_read(getattr(x86, "UC_X86_REG_" + n)) for n in keep}, keep)
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_ESP), m.STACK)
        self.assertFalse([w for w in m.writes if not m.STACK - 16 <= w[0] < m.STACK])      # a picture only
        value = m.pop_float()
        self.assertEqual(m.uc.reg_read(x86.UC_X86_REG_FPTAG), 0xFFFF)                       # and nothing left behind
        return value

    def test_a_tapped_sprint_shows_and_runs_out(self):
        self.assertEqual([self.ring(self.old, left=t) for t in (0.5, 0.3, 0.1)], [0, 0, 0])             # beta 81.1: nothing
        full = 255 * human.RING_TOP
        for controller in range(4):
            shown = [self.ring(self.new, controller=controller, left=t) for t in (0.5, 0.3, 0.1)]
            for got, seconds in zip(shown, (0.5, 0.3, 0.1)):
                self.assertAlmostEqual(got, full * seconds / human.RING_SECONDS, places=2)
        self.assertAlmostEqual(self.ring(self.new, left=3.0, length=4.0), full, places=2)               # never a full circle
        self.assertEqual([self.ring(self.new, left=t) for t in (0.0, -0.4, float("nan"))], [0, 0, 0])

    def test_holding_and_every_other_player_as_before(self):
        for controller, burst, meter, left in itertools.product((-1, 0, 3), (False, True), (0.0, 0.4, 0.75, 1.0), (-1.0, 0.0, 0.4)):
            if controller >= 0 and burst and left > 0:
                continue
            with self.subTest(controller=controller, burst=burst, meter=meter, left=left):
                args = dict(controller=controller, burst=burst, meter=meter, left=left)
                self.assertEqual(self.ring(self.new, **args), self.ring(self.old, **args))
                self.assertAlmostEqual(self.ring(self.new, **args), 255 * meter, places=2)
        self.assertAlmostEqual(self.ring(self.new, meter=1.0, left=0.5), 255, places=2)                 # a star's full charge wins
        self.assertEqual(self.ring(self.new, controller=-1), 0)                                         # the computer's tap: none

    def test_beta_811_is_recognised_and_brought_up_to_date(self):
        for payload in (self.old, self.new):
            self.assertEqual((human.status(payload), abilities.status(payload)), ("applied", "applied"))
        upgraded, receipt = human.apply_shared(self.old)
        self.assertEqual((upgraded, receipt["status"]), (self.new, "applied"))
        self.assertEqual(human.apply_shared(self.new), (self.new, dict(status="already_applied", changed_bytes=0, edits=[])))
        self.assertEqual(abilities.apply_shared(self.old, **SETTINGS)[0], self.new)                     # the Studio's own route
        ours = lambda p: [r for r in human.reservations(p) if int(r["start"], 16) == SITE]
        self.assertEqual((len(ours(self.old)), len(ours(self.new))), (0, 1))

    def test_a_damaged_site_or_guard_is_refused(self):
        for at in (SITE, SITE + 4, SITE - 3, AFTER + 2):
            bad = bytearray(self.new)
            bad[XbeImage(self.new).offset(at, 1)] ^= 1
            human._seal_upgrade(self.new, bad)
            self.assertNotEqual(human.status(bytes(bad)), "applied", hex(at))


if __name__ == "__main__":
    unittest.main()
