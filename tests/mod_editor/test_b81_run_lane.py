"""The run lane the CPU's play choice reads (0x281300): a run around the end with a near meeting point is an outside run;
and the exchange of a shotgun toss (0x1D4220): a back right behind the quarterback is tossed to on the side of the run.

Byte tests use the private USA retail default.xbe; the native tests run the game's own function (Unicorn optional) on
the runs of a compiled SOFTDRINK book and of a retail book.
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_play_scoring as scoring  # noqa: E402
from mod_editor.core import nfl2k5_playbook_inspector as ip  # noqa: E402
from mod_editor.core import nfl2k5_run_lane as lane  # noqa: E402
from mod_editor.core import nfl2k5_vip as vip  # noqa: E402
from tests.nfl2k5_supersim_draft_fixture import retail_bytes, HAVE_UC, XBE  # noqa: E402


def retail_book(team):
    pack = XBE.parent / "vc_53450030"
    if not pack.exists():
        raise unittest.SkipTest("private USA retail pack is absent")
    from nfl2k5_playbook_position_recode import OuterImage, BOOK_ENTRIES
    with OuterImage(pack) as archive:
        return archive.read_entry(BOOK_ENTRIES[team])


class Bytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.after, cls.receipt = lane.apply(cls.retail)

    def test_only_the_function_changes_and_a_replay_changes_nothing(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.assertEqual(len(lane.NEW), len(lane.RETAIL))
        self.assertEqual((lane.status(self.retail), lane.status(self.after)), ("retail", "applied"))
        self.assertEqual(lane.apply(self.after)[0], self.after)
        self.assertTrue(lane.apply(self.after)[1]["already_applied"])
        self.assertFalse(self.receipt["already_applied"])
        before, after = XbeImage(self.retail), XbeImage(self.after)
        text = next(s for s in before.sections if s.name == ".text")
        a, b = (image.read(text.start, text.raw_size) for image in (before, after))
        changed = [text.start + i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        self.assertEqual([at for at in changed if not any(va <= at < va + len(new) for _name, va, _old, new in lane.SITES)], [])
        self.assertEqual([(r["start"], r["size"]) for r in lane.reservations(self.after)],
                         [(hex(lane.VA), 96), (hex(lane.TOSS_VA), 149), (hex(lane.MOTION_VA), 128), (hex(lane.DELAY_VA), 128),
                          (hex(lane.DELAY_HOOK_VA), 14)])

    def test_a_build_with_the_lane_alone_gets_the_toss(self):
        from mod_editor.core import nfl2k5_rdata_sites as sites
        older, _ = sites.apply(self.retail, lane.LANE_SITES, lane.OWNER)
        self.assertEqual((lane.status(older), lane.lane_status(older), lane.toss_status(older)), ("older", "applied", "retail"))
        after, receipt = lane.apply(older)
        self.assertEqual(after, self.after)
        self.assertFalse(receipt["already_applied"])
        b81, _ = sites.apply(self.retail, lane.LANE_SITES + lane.TOSS_SITES, lane.OWNER)        # beta 81 and 81.1
        self.assertEqual((lane.status(b81), lane.motion_status(b81), lane.apply(b81)[0]), ("older", "retail", self.after))
        alone, _ = sites.apply(self.retail, lane.TOSS_SITES, lane.OWNER)
        self.assertEqual(lane.status(alone), "foreign")

    def test_the_exchange_is_chosen_in_one_place_only(self):
        """The new bytes read the caller's frame, so nobody else may call the function."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.retail)
        text = next(s for s in image.sections if s.name == ".text")
        raw = image.read(text.start, text.raw_size)
        calls = [text.start + i for i in range(len(raw) - 5) if raw[i] in (0xE8, 0xE9)
                 and text.start + i + 5 + struct.unpack_from("<i", raw, i + 1)[0] == 0x1D4220]
        self.assertEqual(calls, [0x1D54A3])
        self.assertEqual(self.retail.count(struct.pack("<I", 0x1D4220)), 0)
        self.assertEqual(image.read(0x50A050, 4), struct.pack("<f", 15.24))

    def test_foreign_bytes_are_refused(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        for at in (0, 40, 95):
          for va in (lane.VA, lane.TOSS_VA, lane.MOTION_VA):
            payload = bytearray(self.retail)
            payload[XbeImage(self.retail).offset(va + at)] ^= 1
            self.assertEqual(lane.status(bytes(payload)), "foreign")
            with self.assertRaises(ValueError):
                lane.apply(bytes(payload))

    def test_two_callers_and_no_other_way_in(self):
        """The receipt of condition 1: the choice of a play and a team's own run counts, nothing else."""
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(self.retail)
        text = next(s for s in image.sections if s.name == ".text")
        raw = image.read(text.start, text.raw_size)
        calls = [text.start + i for i in range(len(raw) - 5) if raw[i] in (0xE8, 0xE9)
                 and text.start + i + 5 + struct.unpack_from("<i", raw, i + 1)[0] == lane.VA]
        self.assertEqual(calls, [0x281602, 0x281CE4])
        self.assertEqual(self.retail.count(struct.pack("<I", lane.VA)), 0)

    def test_it_rides_with_the_playbooks_only(self):
        source = (ROOT / "mod_editor/core/mod_build.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("_apply_run_lane_in_place(target, receipt, progress)"), 2)  # definition and call
        self.assertIn("    if plan.playbook_packs:\n        _apply_run_lane_in_place(target, receipt, progress)", source)
        self.assertIn("run_lane", mod_build.OPTIONAL_STEPS)


@unittest.skipUnless(HAVE_UC, "Unicorn is an optional test dependency")
class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_playbook_pack as packs
        cls.retail = retail_bytes()
        cls.patched = lane.apply(cls.retail)[0]
        cls.plain = retail_book("KC")
        pack = packs.load_pack(ROOT / "data/playbooks/softdrink_kc_modern.2k5book")
        cls.book = packs.apply_pack_to_resource(cls.plain, pack, xbe=cls.retail).replacement

    def _load(self, payload, resource):
        machine = scoring.NativeScorer(payload)
        machine.m.mem_write(scoring.SOURCE, resource[32:])
        machine.call(scoring.BOOK_LOAD, ecx=scoring.SOURCE, edx=0)
        return machine

    def _lanes(self, payload, resource):
        machine, rows = self._load(payload, resource), {}
        for choice in vip.choices_from_book(resource):
            if choice.run_lane is not None:
                play = scoring.BOOK + ip.PLAY_BASE + choice.play * ip.PLAY_SIZE
                found = machine.call(lane.VA, ecx=play, edx=2 if choice.flipped else 0)
                rows[choice.formation, choice.play, choice.flipped] = (choice.play_name, choice.run_lane,
                                                                      vip.RUN_LANES[found])
        return rows

    def test_the_game_and_the_list_compiler_read_the_same_lane(self):
        new = self._lanes(self.patched, self.book)
        self.assertGreater(len(new), 50)
        self.assertEqual([row for row in new.values() if row[1] != row[2]], [])
        old = self._lanes(self.retail, self.book)
        moved = {row[0] for key, row in old.items() if row[2] != new[key][2]}
        self.assertIn("Outside Zone", moved)                          # an inside run for the unchanged function
        self.assertFalse([name for name in moved if name.startswith(("Inside", "RB Iso", "RB Dive", "RB Draw"))])

    def test_the_original_book_keeps_its_lanes(self):
        self.assertEqual(self._lanes(self.retail, self.plain), self._lanes(self.patched, self.plain))

    def test_the_release_check_accepts_both_and_still_refuses_a_bad_hole(self):
        self.assertEqual(scoring.NativeScorer(self.patched).sweep(self.book)["faults"], [])
        machine = self._load(self.patched, self.book)
        play = next(c.play for c in vip.choices_from_book(self.book) if c.run_lane == "middle" and not c.passed)
        at = scoring.BOOK + ip.PLAY_BASE + play * ip.PLAY_SIZE
        node = next(p + 8 * i for slot in range(11)
                    for count, p in [struct.unpack("<II", machine.m.mem_read(at + 8 + 8 * slot, 8))]
                    for i in range(count & 15) if machine.m.mem_read(p + 8 * i, 1)[0] == 0x16)
        value = machine.get(node + 4) & 0x0FFFFFFF
        for hole in range(16):
            for context in (0, 2):
                with self.subTest(hole=hole, context=context):
                    machine.put(node + 4, value | hole << 28)
                    if hole <= 8:
                        machine.call(lane.VA, ecx=at, edx=context)
                    else:
                        with self.assertRaises(scoring.ScoringError):
                            machine.call(lane.VA, ecx=at, edx=context)


@unittest.skipUnless(HAVE_UC, "Unicorn is an optional test dependency")
class Toss(unittest.TestCase):
    """The end of 0x1D4220 on made-up places: which side's exchange a shotgun back gets (17/19 left, 18/20 right)."""

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.machines = [cls._machine(cls.retail), cls._machine(lane.apply(cls.retail)[0])]

    @staticmethod
    def _machine(payload):
        machine = scoring.NativeScorer(payload)
        machine.m.mem_write(0x1840B0, bytes.fromhex("8b01890289ff c3".replace(" ", "")))   # a man's place = the float he points to
        machine.m.mem_write(0x1D3AE0, bytes.fromhex("d9e8c3"))                               # the offense drives up
        return machine

    def side(self, machine, *, back, other=None, hole_right=0, toss=1):
        """back: the taker's place in cm; other: a second man in the backfield."""
        from unicorn import x86_const as r
        m, base = machine.m, scoring.SOURCE + 0x30000
        esp, ebp, flag, man, stop = base + 0x800, base + 0x1000, base + 0x2000, base + 0x2010, base + 0x2020
        m.mem_write(base, bytes(0x3000))
        put = lambda at, *v: m.mem_write(at, struct.pack(f"<{len(v)}I", *v))
        real = lambda at, v: m.mem_write(at, struct.pack("<f", v))
        put(esp, hole_right, 0x1111, 0x2222)                 # edi, esi, ebx of the caller
        real(esp + 0x20, back if other is None else other); real(esp + 0x30, back if other is None else 0.0)
        put(ebp, 0x3333, stop, 0, man, 1); put(ebp + 0x7C, flag); put(flag, toss); real(man, back)
        for reg, value in ((r.UC_X86_REG_ESP, esp), (r.UC_X86_REG_EBP, ebp), (r.UC_X86_REG_EAX, int(other is not None)),
                           (r.UC_X86_REG_ESI, 1)):
            m.reg_write(reg, value)
        top = m.reg_read(r.UC_X86_REG_FPSW) >> 11 & 7
        m.emu_start(0x1D4401, stop, count=400)
        got = [m.reg_read(x) for x in (r.UC_X86_REG_EDI, r.UC_X86_REG_ESI, r.UC_X86_REG_EBX, r.UC_X86_REG_EBP, r.UC_X86_REG_ESP)]
        self.assertEqual(got, [hole_right, 0x1111, 0x2222, 0x3333, ebp + 8 + 12])
        self.assertEqual(m.reg_read(r.UC_X86_REG_FPSW) >> 11 & 7, top)                       # nothing left on the FPU stack
        return m.reg_read(r.UC_X86_REG_EAX)

    def test_a_pistol_back_is_tossed_to_on_the_side_of_the_hole(self):
        before, after = self.machines
        for other, left in ((None, 17), (60.0, 19), (-60.0, 19)):
            for back in (0.0, 1.0, -1.0, 15.0, -15.0):
                for right in (0, 1):
                    with self.subTest(other=other, back=back, right=right):
                        self.assertEqual(self.side(after, back=back, other=other, hole_right=right), left + right)
                        self.assertEqual(self.side(before, back=back, other=other, hole_right=right), left + (back <= 0))

    def test_every_other_exchange_answers_as_before(self):
        before, after = self.machines
        for other in (None, 60.0, -60.0):
            for back in (0.0, 1.0, -1.0, 15.0, -15.0, 15.24, -15.24, 16.0, -16.0, 83.8, -83.8, 180.0, -180.0):
                for right in (0, 1):
                    for toss in (0, 1):
                        if toss and abs(back) < 15.24:
                            continue
                        with self.subTest(other=other, back=back, right=right, toss=toss):
                            case = dict(back=back, other=other, hole_right=right, toss=toss)
                            self.assertEqual(self.side(after, **case), self.side(before, **case))


if __name__ == "__main__":
    unittest.main()
