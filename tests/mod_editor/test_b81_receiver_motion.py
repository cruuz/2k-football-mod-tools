"""b81-playbooks: receivers and backs can go in motion again (the motion columns of the formation records).

The game takes a man's spot after motion from columns 1 and 2 of his formation record (0x190D50, his motion state in
+0x420 bits 6-7).  The pack writer stored the line-up spot in all three, so no formation of ours had motion."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import build_steps, mod_build, platform_compat
from mod_editor.core import nfl2k5_coach_ai as coach_ai
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_play_codec as codec

ROOT = Path(__file__).resolve().parents[2]
SKILL = (8, 9, 10, 11)


def formations():
    for path in sorted((ROOT / "data/playbooks").glob("softdrink_*_modern.2k5book")):
        for form in json.loads(path.read_text(encoding="utf-8"))["formations"]:
            yield path.stem.split("_")[1], form


class ReceiverMotion(unittest.TestCase):
    def test_every_formation_of_the_32_books(self):
        teams, count = set(), 0
        for team, form in formations():
            teams.add(team)
            count += 1
            at, codes = [tuple(p) for p in form["slot_positions"]], form["position_codes"]
            spots, where = codec.motion_spots(at, codes), (team, form["custom_name"])
            movers = [s for s in range(11) if any(spots[s])]
            self.assertGreaterEqual(len(movers), 3, where)
            for s, (right, left) in enumerate(spots):
                if codes[s] & 31 not in SKILL:
                    self.assertEqual((right, left), (None, None), where)
                for sign, spot in ((1, right), (-1, left)):
                    if spot is None:
                        continue
                    self.assertGreaterEqual(sign * (spot[0] - at[s][0]), 100, where)        # he really goes that way
                    self.assertLessEqual(abs(spot[0]), 1600, where)                         # inside the numbers' limit
                    self.assertTrue(all(abs(spot[0] - x) >= 130 or abs(spot[1] - z) >= 130
                                        for t, (x, z) in enumerate(at) if t != s), where)   # nobody stands there
        self.assertEqual((len(teams), count), (32, 1044))

    def test_the_rules_of_the_original(self):
        gun = [(0, -482), (-320, -60), (320, -60), (0, 0), (-160, -30), (160, -30),
               (457, 0), (1463, -137), (-1554, 0), (-823, -137), (-229, -482)]
        codes = [0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10]
        spots = codec.motion_spots(gun, codes)
        self.assertEqual(spots[6], (None, (-451, -219)))       # tight end: the wing on the other side
        self.assertTrue(spots[8][0][0] < spots[9][0][0])       # the widest man goes inside, the slot outside
        self.assertEqual(spots[10][0], None)                   # never across the shotgun quarterback
        i = gun[:]
        i[0], i[9], i[10] = (0, -185), (0, -411), (0, -640)
        spots = codec.motion_spots(i, codes[:9] + [11, 10])
        self.assertEqual(spots[9], ((250, -411), (-250, -411)))
        self.assertEqual(spots[10], (None, None))              # the tailback of an I stays
        one = gun[:]
        one[10] = (0, -640)
        self.assertTrue(all(codec.motion_spots(one, codes)[10]))

    def test_the_record_keeps_the_line_up_and_gains_two_columns(self):
        slots = [codec.FormationSlot(0, codec.NO_MIRROR, 1, [x] * 3, [z] * 3)
                 for x, z in ((0, -482), (-320, -60), (320, -60), (0, 0), (-160, -30), (160, -30), (457, 0), (1463, -137),
                              (-1554, 0), (-823, -137), (-229, -482))]
        rec = codec.FormationRecord(0, 0x80100, bytes(5), bytes(11), 0, slots)
        before = [(s.x[0], s.z[0]) for s in rec.slots]
        rec.set_motion_spots([0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10])
        back = codec.FormationRecord.from_bytes(rec.to_bytes())
        self.assertEqual([(s.x[0], s.z[0]) for s in back.slots], before)
        self.assertEqual(sum(len(set(s.x)) > 1 for s in back.slots), 5)
        rec.flags = 0x80500                                    # a defense keeps its three equal columns
        for s in rec.slots:
            s.x = [s.x[0]] * 3
        rec.set_motion_spots([0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10])
        self.assertTrue(all(len(set(s.x)) == 1 for s in rec.slots))

    CODES = bytes([0, 5, 5, 6, 7, 7, 8, 9, 9, 9, 10])

    def book(self, tagged=False):
        """A PLAY resource with four formations: ours, one with motion of its own, a defense, ours."""
        slots = lambda: [codec.FormationSlot(0, codec.NO_MIRROR, 1, [x] * 3, [z] * 3)
                         for x, z in ((0, -482), (-320, -60), (320, -60), (0, 0), (-160, -30), (160, -30), (457, 0), (1463, -137),
                                      (-1554, 0), (-823, -137), (-229, -482))]
        out = bytearray(32 + coach_ai.BODY_SIZE)
        out[32 + 12:32 + 16] = b"PLAY"
        struct.pack_into("<I", out, 32 + 0x34, 4)
        out[32 + 0x993C + 5:32 + 0x993C + 16] = self.CODES
        for index, flags in enumerate((0x80100, 0x80100, 0x80500, 0x80100)):
            form = codec.FormationRecord(0, flags, bytes(5), bytes(11), 0, slots())
            if index == 1:
                form.slots[7].x[1] = 700
            out[32 + 0x134 + 0xB4 * index:32 + 0x134 + 0xB4 * (index + 1)] = form.to_bytes()
        if tagged:
            lo, tag = 32 + coach_ai.PROFILE_OFFSET, bytearray(coach_ai.PROFILE_SIZE)
            tag[:8] = coach_ai.MAGIC
            struct.pack_into("<4H", tag, 8, 1, 3, 0, 0)
            tag[200:210] = bytes(range(10))              # stands for the calls
            struct.pack_into("<I", tag, 16, coach_ai.fnv(out[32 + 0x30:lo]))
            tag[32:64] = hashlib.sha256(out).digest()
            struct.pack_into("<I", tag, 20, coach_ai.tag_checksum(tag))
            out[lo:lo + coach_ai.PROFILE_SIZE] = tag
        return bytes(out)

    def test_the_last_step_fills_only_formations_without_motion(self):
        before = self.book()
        after, count = calling.with_motion(before)
        self.assertEqual(count, 2)
        for index, changed in enumerate((True, False, False, True)):
            at = 32 + 0x134 + 0xB4 * index
            self.assertEqual(before[at:at + 0xB4] != after[at:at + 0xB4], changed, index)
        want = codec.FormationRecord.from_bytes(before[32 + 0x134:32 + 0x134 + 0xB4])
        want.set_motion_spots(self.CODES)
        self.assertEqual(after[32 + 0x134:32 + 0x134 + 0xB4], want.to_bytes())
        self.assertEqual(after[32 + 0x134 + 0xB4 * 4:], before[32 + 0x134 + 0xB4 * 4:])
        self.assertEqual(calling.with_motion(after), (after, 0))                # a second pass changes nothing

    def test_the_coachs_call_list_goes_with_the_changed_book(self):
        """The game drops a call list whose book is not the one it was sealed for."""
        before = self.book(tagged=True)
        after, _count = calling.with_motion(before)
        lo = 32 + coach_ai.PROFILE_OFFSET
        old, new = coach_ai._tag_header(before), coach_ai._tag_header(after)
        self.assertNotEqual(old["fingerprint"], new["fingerprint"])
        self.assertEqual(before[lo + 64:lo + coach_ai.PROFILE_SIZE], after[lo + 64:lo + coach_ai.PROFILE_SIZE])
        stale = bytearray(before)
        stale[32 + 0x134 + 0x20] ^= 1
        with self.assertRaises(coach_ai.CoachAIError):
            calling.with_motion(bytes(stale))                                   # never seals a list that did not fit


class BuildStepTests(unittest.TestCase):
    """The step never goes missing quietly: a release build (strict) stops, a person's own build goes on and says so."""

    def run_step(self, error=None, status="applied", **change):
        import tempfile
        from pathlib import Path
        from unittest import mock
        plan = mod_build.apply_preset(mod_build.BuildPlan(source="disc.iso", target="out.iso"), "softdrink_experimental")
        plan = dataclasses.replace(plan, **change)
        receipt, said = dict(steps=[], result={}), []
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.xbe"
            target.write_bytes(b"as it was")

            def books(image):
                fd = os.open(image, os.O_RDWR | getattr(os, "O_BINARY", 0))     # as the disc writer does
                try:
                    platform_compat.pwrite(fd, b"half", 0)
                finally:
                    os.close(fd)
                if error:
                    raise error
                return dict(books=32, formations=1044)
            with mock.patch.object(calling, "status", return_value=status), \
                    mock.patch.object(calling, "read_settings", return_value=dict(status=status, brake=False, motion=False)), \
                    mock.patch.object(calling, "add_motion_to_image", side_effect=books), \
                    mock.patch.object(calling, "apply", side_effect=lambda payload, **_: (payload, {})):
                mod_build._apply_receiver_motion_in_place(plan, target, receipt, lambda text, *_: said.append(text))
            return receipt, said, target.read_bytes()

    def test_it_is_in_the_receipt_when_it_worked(self):
        receipt, _said, _bytes = self.run_step()
        self.assertEqual((receipt["result"]["receiver_motion"], receipt["steps"][0]["formations"]), ("applied", 1044))

    def test_a_release_build_stops(self):
        from unittest import mock
        with mock.patch.dict("os.environ", {build_steps.STRICT_ENV: "1"}):
            with self.assertRaisesRegex(ValueError, "damaged book"):
                self.run_step(ValueError("damaged book"))
            with self.assertRaisesRegex(ValueError, "2026 CPU coaches"):
                self.run_step(status="retail")

    def test_a_persons_build_goes_on_and_says_so(self):
        for receipt, said, left in (self.run_step(ValueError("damaged book")), self.run_step(status="retail")):
            self.assertEqual(left, b"as it was")                                # half a step is taken back
            self.assertEqual([row["step"] for row in receipt["left_out"]], ["receiver_motion"])
            self.assertNotIn("receiver_motion", receipt["result"])
            self.assertTrue(any("without receivers in motion" in line for line in said), said)

    def test_the_64_mb_version_says_that_it_has_none(self):
        receipt, said, left = self.run_step(status="retail", console_memory=64, k128_memory=False)
        self.assertEqual((receipt.get("left_out"), left), (None, b"as it was"))
        self.assertTrue(any("no receivers in motion" in line for line in said), said)


if __name__ == "__main__":
    unittest.main()
