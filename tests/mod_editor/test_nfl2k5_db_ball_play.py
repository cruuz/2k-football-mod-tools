"""Defender ball-play writer: exact bytes, replay and refusal. No game boot, no disc build.

The pinned USA retail default.xbe is read from NFL2K5_RETAIL_EXTRACTION (skipped when absent); NFL2K5_B775_XBE
optionally names the extracted b775 test-disc default.xbe.
"""
from pathlib import Path
import os
import struct
import sys
import unittest

from tests.i386_toolchain import gnu_as_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_db_ball_play as ball
from mod_editor.core import nfl2k5_db_ball_play_code as assembly
from mod_editor.core import nfl2k5_cpu_qb_reads as reads
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit
from tests.mod_editor.test_nfl2k5_cpu_qb_reads import b775_xbe


class WriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.final, cls.receipt = ball.apply(cls.retail)

    def test_sites_code_and_receipt(self):
        self.assertEqual(ball.status(self.retail), "retail")
        self.assertEqual(ball.status(self.final), "applied")
        image = XbeImage(self.final)
        code = ball.allocation(self.final)["va"]
        self.assertEqual(image.read(code, ball.CODE_SIZE), ball.code_for(code))
        raw = image.read(0x2E978C, 9)
        self.assertEqual(raw[0], 0xE8)
        self.assertEqual(0x2E978C + 5 + struct.unpack_from("<i", raw, 1)[0], code + assembly.LABELS["point"])
        self.assertEqual(raw[5:], b"\x90" * 4)
        push = image.read(0x2E7462, 5)                      # "push 0.84" becomes a call that pushes 0.84 or 1.0
        self.assertEqual(push[0], 0xE8)
        self.assertEqual(0x2E7462 + 5 + struct.unpack_from("<i", push, 1)[0], code + assembly.LABELS["throttle"])
        self.assertEqual(self.receipt["runtime_witnessed"], False)
        self.assertEqual({e["label"] for e in self.receipt["edits"]}, {"catch_point", "reaction_throttle"})
        self.assertEqual(space.status(self.final), "applied")

    def test_replay_and_foreign_refusal_before_mutation(self):
        again, receipt = ball.apply(self.final)
        self.assertEqual(again, self.final)
        self.assertEqual(receipt["status"], "already_applied")
        code = ball.allocation(self.final)["va"]
        for label, (va, content) in {"hook": (0x2E978C, b"\xe8\x00\x00\x00\x00"),
                                     "throttle": (0x2E7463, struct.pack("<i", 0)),
                                     "half": (0x2E7462, bytes.fromhex("683d0a573f")),
                                     "code": (code + 2, b"\x90"),
                                     "behavior 37": (0x2E9620, b"\x90"),
                                     "reaction task": (0x2E7300, b"\x90"),
                                     "catch store": (0x1F3B03, b"\x90")}.items():
            bad = repin_edit(self.final, va, content)
            self.assertEqual(ball.status(bad), "foreign", label)
            with self.assertRaises(ValueError):
                ball.apply(bad)
        retail_bad = repin_edit(self.retail, 0x2E7463, struct.pack("<f", 1.0))
        self.assertEqual(ball.status(retail_bad), "foreign")

    def test_composes_after_cpu_qb_reads_in_late_order(self):
        first, _ = reads.apply(self.retail, zone_windows=True, recheck=True)
        final, _ = ball.apply(first)
        self.assertEqual((reads.status(final), ball.status(final)), ("applied", "applied"))
        self.assertEqual(reads.allocations(final), reads.allocations(first))
        # the late order is fixed: reads before ball play
        with self.assertRaises(ValueError):
            reads.apply(self.final, recheck=True)

    def test_b81_i37_throttle_is_092_and_the_earlier_cave_differs_by_that_immediate_only(self):
        # fail-first: the cave used to push 1.0 (0x3F800000); the retune pushes 0.92 (0x3F6B851F)
        self.assertEqual(ball.THROTTLE_IMM, 0x3F6B851F)
        self.assertEqual(ball.LEGACY_THROTTLE_IMM, 0x3F800000)
        self.assertAlmostEqual(struct.unpack("<f", struct.pack("<I", ball.THROTTLE_IMM))[0], 0.92, places=6)
        code = ball.code_for(0x14F0000)
        legacy = ball.legacy_code_for(0x14F0000)
        self.assertEqual(code.count(b"\xb8" + struct.pack("<I", ball.THROTTLE_IMM)), 1)
        self.assertEqual(legacy.count(b"\xb8" + struct.pack("<I", ball.LEGACY_THROTTLE_IMM)), 1)
        diff = [i for i, (a, b) in enumerate(zip(code, legacy)) if a != b]
        self.assertTrue(diff and diff[-1] - diff[0] < 4, diff)             # four immediate bytes at most
        self.assertEqual(len(code), len(legacy))

    def test_b81_i37_recognizer_is_strict_about_the_point_hook_padding(self):
        # fail-first: the recognizer accepted any four bytes after the five-byte call (raw[:5] == after[:5])
        for offset, content in ((5, b"\xde\xad\xbe\xef"), (8, b"\x00"), (5, b"\x90\x90\x90\x91")):
            bad = repin_edit(self.final, 0x002E978C + offset, content)
            self.assertEqual(ball.status(bad), "foreign", (offset, content))
            with self.assertRaises(ValueError):
                ball.apply(bad)
        # and the call itself still has to be exactly this owner's call
        bad = repin_edit(self.final, 0x002E978C + 1, b"\x00\x00\x00\x00")
        self.assertEqual(ball.status(bad), "foreign")

    def test_b81_i37_upgrade_from_the_one_point_zero_cave_and_replay(self):
        code_va = ball.allocation(self.final)["va"]
        # install through the allocator, as an earlier release did (the owner directory is sealed over the cave bytes)
        old, _ = space.install_code(self.final, ball.OWNER, ball.legacy_code_for(code_va),
                                    previous=ball.code_for(code_va))
        self.assertEqual(ball.status(old), "applied")
        self.assertEqual(ball._recognize(old), "previous")
        fixed, receipt = ball.apply(old)
        self.assertEqual(fixed, self.final)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(ball.apply(fixed)[1]["status"], "already_applied")
        # a cave that is neither revision stays foreign
        mixed = repin_edit(old, code_va + 3, b"\x90")
        self.assertEqual(ball.status(mixed), "foreign")

    def test_b81_i37_released_discs_upgrade_in_place(self):
        ran = 0
        for variable in ("NFL2K5_V08_XBE", "NFL2K5_V09_RELEASED_XBE"):
            path = os.environ.get(variable)
            if not path or not Path(path).is_file():
                continue
            ran += 1
            released = Path(path).read_bytes()
            self.assertEqual(ball._recognize(released), "previous", variable)
            fixed, receipt = ball.apply(released)
            self.assertTrue(receipt["upgraded"], variable)
            self.assertEqual(ball._recognize(fixed), "applied", variable)
            self.assertEqual(len(fixed), len(released), variable)
            self.assertEqual(ball.apply(fixed)[1]["status"], "already_applied", variable)
        if not ran:
            self.skipTest("NFL2K5_V08_XBE / NFL2K5_V09_RELEASED_XBE are not set")

    @unittest.skipUnless(gnu_as_elf32() is None, "GNU as is required to reproduce the byte template")
    def test_assembler_reproduces_shipped_bytes(self):
        from nfl2k5_cpu_ai_assemble import template
        self.assertEqual((ROOT / "mod_editor/core/nfl2k5_db_ball_play_code.py").read_text(encoding="utf-8"),
                         template("nfl2k5_db_ball_play"))


class B775Tests(unittest.TestCase):
    def test_b775_late_append_keeps_every_allocation(self):
        b775 = b775_xbe()
        first, _ = reads.apply(b775, zone_windows=True, recheck=True)
        final, _ = ball.apply(first)
        before = {(a["owner"], a["kind"]): a for a in space.layout(first)["allocations"]}
        after = {(a["owner"], a["kind"]): a for a in space.layout(final)["allocations"]}
        for key, row in before.items():
            if key[0] != space.DIRECTORY_OWNER:
                self.assertEqual(after[key], row, key)
        self.assertEqual(ball.status(final), "applied")
        self.assertEqual(reads.status(final), "applied")


if __name__ == "__main__":
    unittest.main()
