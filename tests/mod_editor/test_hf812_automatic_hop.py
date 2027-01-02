"""Beta 81.2 (hf812): a runner who meets a man on the ground hops over him instead of shooting off across the field.

Reported after beta 81 (two clips, and twice by the owner): in the middle of a run the ball carrier is suddenly at the sideline or behind the end
zone. The game puts a runner who reaches a man lying or diving at his feet into a hop by itself (0x290CB0, its only caller is the
contact routine at 0x1DB617). The hop shares the state 0x51CB08 with the click hurdle, and the star rule's family lock in the state
setter 0x1CD550 refused it for everybody without the hurdle. 0x290CB0 then took the hop's push from what older moves had left in the
state, and a hop that never began never ends. Seen in whole games: 17.5 and 93.7 yards a second.

Native (Unicorn) on the pinned USA retail executable. The 81.1 form is built by the same generator (``_hop_locked``)."""
from __future__ import annotations

import hashlib
import itertools
import os
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_abilities_runtime as patch
from mod_editor.core import nfl2k5_human_tap_burst as human
from mod_editor.core.nfl2k5_cave_oracle import RETAIL_SHA256, XbeImage

try:
    import unicorn
    from tests.nfl2k5_abilities_machine import Machine
except ImportError:
    Machine = None

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", str(ROOT / "extracted"))) / "ESPN NFL 2K5 (USA)/default.xbe"
SETTINGS = dict(right_stick_stars_only=True, charge_stars_only=True)        # the release's star rules
SETTER, AUTOMATIC_HOP, CONTACT_CALL = 0x1CD550, 0x290CB0, 0x1DB617
RUN, HOP, CLICK_HURDLE = 0x50F4EC, 0x51CB08, 0x1A
COMMAND_TABLE = 0xAD67F0
STAR = 0x100
#: what a catch leaves in the state at +0xD0: a pointer to the record of the planned catch. These are the record's words in the
#: 93.7 yards a second case: +0x1C the planned time (1.2 s), +0x38 the place on the field (65.5 cm). The hop reads the same
#: offsets as the end and the slope of its push: (1.2 - time of the run motion) x 65.5 x 2 yards a second.
CATCH_RECORD = struct.pack("<7I f 3f I 3f", 0x68BA5C, 0x3C900, 0xE7270000, 0, 0xFF800000, 0xFF800000, 0xFF800000, 1.2,
                           -45.766, 184.453, 65.506, 0, -45.766, 184.453, 65.506)
MOTION_TIME = 0.485
YARD = 91.44


def hop_locked(payload):
    """The same build with the owner of beta 81.1, sealed as apply_shared does."""
    a = patch.allocation(payload)
    content, _ = patch.code_for(a["va"], **patch._inspect(payload)[1], _hop_locked=True)
    buf = bytearray(payload)
    buf[a["raw"]:a["raw"] + a["size"]] = content
    human._seal_upgrade(payload, buf)
    return bytes(buf)


@unittest.skipUnless(Machine is not None and RETAIL.is_file(), "Unicorn and the pinned USA retail XBE are required")
class AutomaticHopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = RETAIL.read_bytes()
        if hashlib.sha256(cls.retail).hexdigest() != RETAIL_SHA256:
            raise unittest.SkipTest("USA retail hash mismatch")
        cls.new = patch.apply_shared(cls.retail, **SETTINGS)[0]
        cls.old = hop_locked(cls.new)
        cls.machines = {}

    def machine(self, payload):
        """One machine for each program (making one takes about a second): the players' memory is wiped for every case."""
        key = hashlib.sha256(payload).digest()
        if key not in self.machines:
            m = self.machines[key] = Machine(payload)
            # the animation player starts the hop's motion at 0
            m.uc.hook_add(unicorn.UC_HOOK_CODE, lambda *_: m.f32(m.P + 0x8300 + 4, 0), begin=0x2D6B70, end=0x2D6B70)
            for va, code in ((0x213300, b"\xc3"), (0x2132A0, b"\xc3"), (0x1D9690, b"\xc3"), (0xA1F80, b"\xc3"),
                             (0x2D6B70, b"\xc2\x1c\x00"), (0x17B010, b"\xd9\xe8\xc2\x04\x00")):
                m.uc.mem_write(va, code)
        m = self.machines[key]
        m.uc.mem_write(m.P, bytes(0x10000))
        m.u32(m.BALL, m.P)
        return m

    def hop(self, payload, *, controller=0, word=0, throttle=1.0, leftovers=True):
        """The runner hops over the other man: 0x290CB0 whole. Only the animation player, the contact list and the sound are
        fixtures. Returns (state, push x, push z, push up) after the call, in yards a second."""
        m = self.machine(payload)
        body, motion, node, other = m.P + 0x8000, m.P + 0x8200, m.P + 0x8300, m.P + 0x8400
        m.player(controller=controller, abilities=word)
        m.u32(m.S + 0x28, 0)
        m.u32(m.P + 0x14, motion), m.u32(m.P + 0x18, body)
        m.f32(m.P + 8, 1.0)
        m.u32(motion + 0x58, node), m.u32(motion + 0x74, node)
        m.f32(node + 4, MOTION_TIME)
        m.f32(m.T + 0x10, throttle), m.u32(m.T + 0x14, 0)
        m.f32(0xB71D0C, 1 / 60)
        if leftovers:
            m.uc.mem_write(m.P + 0x8500, CATCH_RECORD)
            m.u32(m.S + 0xD0, m.P + 0x8500)
        m.run(AUTOMATIC_HOP, edx=other)
        return (m.read(m.S + 4), *(m.number(body + at) / YARD for at in (0x90, 0x98, 0xA4)))

    def test_fault_of_811_reproduced(self):
        """Fails on the fixed form, passes on 81.1: still in the plain run, with a push no man can run."""
        for controller in (0, -1):
            state, x, z, _up = self.hop(self.old, controller=controller)
            self.assertEqual(state, RUN)
            self.assertAlmostEqual((x * x + z * z) ** .5, 93.7, delta=.1)

    def test_the_hop_is_the_original_games_for_everybody(self):
        words = (0, *(STAR | tier << 14 for tier in range(4)), patch.ABILITY_MASK)
        for controller, word, throttle, leftovers in itertools.product((0, 3, -1), words, (0.0, 0.6, 1.0), (True, False)):
            with self.subTest(controller=controller, word=hex(word), throttle=throttle, leftovers=leftovers):
                case = dict(controller=controller, word=word, throttle=throttle, leftovers=leftovers)
                new = self.hop(self.new, **case)
                self.assertEqual(new[0], HOP)
                self.assertEqual(new, self.hop(self.retail, **case))
                self.assertLess((new[1] ** 2 + new[2] ** 2) ** .5, 5)

    def test_the_stick_hurdle_stays_a_stars_move(self):
        m = Machine(self.new)
        m.uc.mem_write(0x213300, b"\xc3")
        for va in (0x2132A0, 0x290880):
            m.uc.mem_write(va, b"\xc3")
        full = {STAR | tier << 14: "full" == level for tier, level in enumerate(patch.DEFAULT_STAR_ACCESS)}
        for controller, (word, allowed) in itertools.product((0, -1), {0: False, **full}.items()):
            with self.subTest(controller=controller, word=hex(word)):
                m.player(controller=controller, command=CLICK_HURDLE, abilities=word)
                m.run(SETTER, edx=HOP)
                self.assertEqual(m.read(m.S + 4), HOP if allowed else RUN)
                m.player(controller=controller, command=0, abilities=word)
                m.u32(m.T + 0x1C, CLICK_HURDLE)
                m.run("filter", regs={"EBX": m.P})
                self.assertEqual(m.read(m.T + 0x1C), CLICK_HURDLE if allowed else 0)

    def test_811_reads_as_an_earlier_form_and_upgrades_to_a_fresh_build(self):
        self.assertEqual((patch.revision(self.new), patch.revision(self.old)), ("universal-sprint", "hop-lock-v811"))
        self.assertEqual(patch.status(self.old), "applied")
        self.assertEqual(patch._inspect(self.old)[1], patch._inspect(self.new)[1])
        upgraded, receipt = patch.apply_shared(self.old, **SETTINGS)
        self.assertEqual(upgraded, self.new)
        self.assertIn("automatic_hop", [edit["label"] for edit in receipt["edits"]])
        self.assertEqual(patch.apply_shared(self.new, **SETTINGS)[0], self.new)
        a = patch.allocation(self.new)
        new, old = (p[a["raw"]:a["raw"] + a["size"]] for p in (self.new, self.old))
        at = patch.assembly.LABELS["families"] + 8 + 4
        labels = patch.assembly.LABELS                       # the charge rule's own slot: the tutorial, test_hf812_charge_lesson
        slot = range(labels["maintain"], labels["filter"])
        self.assertEqual([i for i, (x, y) in enumerate(zip(new, old)) if x != y and i not in slot], [at, at + 1])
        self.assertEqual(struct.unpack_from("<2I", new, at - 4), (HOP, 0))

    def test_the_lock_without_star_rules_lets_the_game_hop_too(self):
        built = patch.apply_shared(self.retail, lock_right_stick=True, lock_special_moves=True)[0]
        self.assertEqual(self.hop(built), self.hop(self.retail))
        self.assertEqual(self.hop(hop_locked(built))[0], RUN)

    def test_no_other_state_the_rule_can_refuse_is_started_by_the_game_itself(self):
        """Every state the lock knows: who asks for it outside the command table. All but the hop write the state themselves, or
        belong to a command of the player, and return at once (0x2DD227)."""
        image = XbeImage(self.retail)
        text = next(s for s in image.sections if s.start <= SETTER < s.end)
        code = image.read(text.start, text.raw_size)
        found = {}
        for i in range(7):
            state, _mask = struct.unpack_from("<2I", patch.assembly.CODE, patch.assembly.LABELS["families"] + 8 * i)
            found[state] = [text.start + m.start() for m in re.finditer(re.escape(struct.pack("<I", state)), code)]
        self.assertEqual(found, {0x530148: [], HOP: [0x11E214, 0x290CC0], 0x5300F8: [0x2DC7B8, 0x2DD221], 0x531064: [],
                                 0x530F5C: [], 0x530134: [], 0x530120: [0x2DC8B4]})
        calls = [va for va in range(text.start, text.start + len(code) - 5)
                 if code[va - text.start] in (0xE8, 0xE9)
                 and va + 5 + struct.unpack_from("<i", code, va - text.start + 1)[0] == AUTOMATIC_HOP]
        self.assertEqual(calls, [CONTACT_CALL])
        self.assertEqual(image.read(0x2DD220, 1) + image.read(0x2DD227, 5),
                         b"\xba\xe8" + struct.pack("<i", SETTER - 0x2DD22C))
        self.assertEqual(image.read(0x2DD22C, 7).hex(), "5f5e5b8be55dc3")       # straight back to its caller


if __name__ == "__main__":
    unittest.main()
