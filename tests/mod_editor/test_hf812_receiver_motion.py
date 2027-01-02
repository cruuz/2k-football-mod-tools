"""Hotfix 81.2: a person can send receivers, the tight end and backs in motion, and the computer plays as before.

Reported on beta 81 and 81.1 by ten people: up or down and then left or right at the line did nothing in the team playbooks.
Their formations gave every man the same spot before and after motion, and the build step with the spots was switched off.

Offline: the step is on for 128 MB and 64 MB, every book gets its spots and the mark for the computer. Unicorn: the game's
own test who may go (0x191710) on real records, and the computer's list (0x2D31E0) before and after."""
from __future__ import annotations

import struct
import unittest
from pathlib import Path

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_play_calling as calling
from mod_editor.core import nfl2k5_play_codec as codec
from mod_editor.core import nfl2k5_run_lane as lane
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_b81_receiver_motion import ReceiverMotion, formations
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

MARK = lane.MOTION_MARK_SLOT


def columns(slot):
    return set(zip(slot.x, slot.z))


class Books(unittest.TestCase):
    def test_the_step_is_on_with_every_playbook_build(self):
        self.assertIs(mod_build.RECEIVER_MOTION, True)
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        at = source.index("    if RECEIVER_MOTION and plan.playbook_packs and tt.is_disc_image(target):")
        before = source[:at].rsplit("\n    if ", 1)[1]
        self.assertTrue(before.startswith("plan.coach_ai:"))            # a step of its own, not one of the 128 MB coaches
        self.assertLess(source.index("_apply_run_lane_in_place(target, receipt, progress)"), at)

    def test_every_marked_formation_is_ours_and_no_other(self):
        book = ReceiverMotion().book()
        after, count = calling.with_motion(book)
        marked = []
        for index in range(4):
            at = 32 + 0x134 + 0xB4 * index
            slots = codec.FormationRecord.from_bytes(after[at:at + 0xB4]).slots
            marked.append(slots[MARK].x[1] - slots[MARK].x[0] == lane.MOTION_MARK_CM)
        self.assertEqual((count, marked), (2, [True, False, False, True]))

    def test_the_mark_is_the_center_in_all_books(self):
        for _team, form in formations():
            self.assertEqual(form["position_codes"][MARK] & 31, 6, form["custom_name"])


@unittest.skipUnless(HAVE_UC, "unicorn is not installed")
class Native(unittest.TestCase):
    """0x2D31E0 with its callees answered by the test: who is on the list after it."""
    TEAM, CALL, FORM, SP, BACK = 0x3000000, 0x3000100, 0x3000200, 0x3008000, 0x3007000

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.after = lane.apply(cls.retail)[0]

    def machine(self, payload):
        from unicorn import UC_ARCH_X86, UC_MODE_32, Uc
        uc = Uc(UC_ARCH_X86, UC_MODE_32)
        uc.mem_map(0x3000000, 0x10000)
        uc.mem_map(0xC8F000, 0x1000)
        image = XbeImage(payload)
        for page in {0x62000, 0x281000, 0x207000, 0x190000, 0x2D2000, 0x2D3000, 0x191000, 0x18B000}:
            uc.mem_map(page, 0x1000)
            uc.mem_write(page, image.read(page, 0x1000))
        return uc

    def computer(self, payload, center=0, hurry=0, men=((0x3001000, 1), (0x3001100, 2), (0x3001200, 0))):
        from unicorn.x86_const import (UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_EBP)
        uc = self.machine(payload)
        put = lambda at, *words: uc.mem_write(at, struct.pack(f"<{len(words)}I", *words))
        answer = lambda va, value: uc.mem_write(va, b"\xb8" + struct.pack("<I", value) + b"\xc3")
        answer(0x62550, 0)
        answer(0x2817E0, 1)
        answer(0x2077C0, hurry)
        answer(0x1909D0, men[0][0])
        uc.mem_write(0x190A10, bytes.fromhex("8b4104c3"))               # the next man: [ecx+4]
        uc.mem_write(0x2D2EF0, bytes.fromhex("8b4308c3"))               # the way he may go: [ebx+8]
        for k, (man, way) in enumerate(men):
            put(man + 4, men[k + 1][0] if k + 1 < len(men) else 0, way)
        put(self.TEAM + 0xC, self.CALL)
        put(self.CALL + 8, self.FORM)
        record = codec.FormationRecord(0, 0x80100, bytes(5), bytes(11), 0, [
            codec.FormationSlot(0, codec.NO_MIRROR, 1, [10 * s] * 3, [0] * 3) for s in range(11)])
        record.slots[MARK].x[1] += center
        uc.mem_write(self.FORM, record.to_bytes())
        uc.mem_write(0xC8F164, b"\x77" * 0x30)
        put(self.SP, self.BACK)
        keep = {UC_X86_REG_ESI: self.TEAM, UC_X86_REG_EDI: 5, UC_X86_REG_EBX: 6, UC_X86_REG_EBP: 7}
        for register, value in keep.items():
            uc.reg_write(register, value)
        uc.reg_write(UC_X86_REG_ESP, self.SP)
        uc.emu_start(lane.MOTION_VA, self.BACK, count=10000)
        self.assertEqual({r: uc.reg_read(r) for r in keep}, keep)
        self.assertEqual(uc.reg_read(UC_X86_REG_ESP), self.SP + 4)
        words = struct.unpack("<12I", uc.mem_read(0xC8F164, 48))
        self.assertEqual(words[0], 0)
        return words[1:6], words[6:11], words[11]

    def test_the_computer_keeps_its_own_formations(self):
        for center in (0, -2, 6, 144):                                  # every difference an original book has
            for hurry in (0, 1):
                old, new = (self.computer(p, center, hurry) for p in (self.retail, self.after))
                self.assertEqual(old, new)
                self.assertEqual(new[2], 0 if hurry else 2)
        self.assertEqual(self.computer(self.after), ((0x3001000, 0x3001100, 0, 0, 0), (1, 2, 0, 0, 0), 2))

    def test_it_sends_nobody_where_the_spots_are_ours(self):
        self.assertEqual(self.computer(self.retail, lane.MOTION_MARK_CM)[2], 2)     # without the change it would send everybody
        self.assertEqual(self.computer(self.after, lane.MOTION_MARK_CM), ((0,) * 5, (0,) * 5, 0))


class WithThePage(unittest.TestCase):
    def test_the_play_calling_page_knows_the_new_list(self):
        """The 128 MB page pins the list's code; it reads the same before and after the change, and a damaged list is foreign."""
        from tests.mod_editor.test_b81_play_calling import StaticTests
        StaticTests.setUpClass()
        page = StaticTests.payload
        both = lane.apply(page)[0]
        self.assertEqual((calling.status(both), calling.read_settings(both)), ("applied", calling.read_settings(page)))
        self.assertEqual(calling.apply(lane.apply(StaticTests.coaches)[0])[0], both)       # the build's order
        bad = bytearray(both)
        bad[XbeImage(both).offset(lane.MOTION_VA + 60, 1)] ^= 1
        self.assertEqual(calling.status(bytes(bad)), "foreign")


if __name__ == "__main__":
    unittest.main()
