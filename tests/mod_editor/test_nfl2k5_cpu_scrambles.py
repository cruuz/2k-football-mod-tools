"""b81 I46: the CPU passer's pocket escape, including the clean-pocket open-lane read.

Static owner checks on the pinned USA retail executable: the hook, the cave, the two factors
(0.3125 under pressure, 0.50 once a clean pocket has held for 2.5 s), replay, refusal. The
played-game gate is B81/stream-gameplay/measure/I46_juke.json; nothing here boots the game.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_cpu_scrambles as scrambles, nfl2k5_cpu_scrambles_code as assembly  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit  # noqa: E402


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()

    def test_clean_lane_factor_is_half_a_chance_and_lives_in_the_code(self):
        # b81 I46 fail-first: before the fix the clean-late path fell through to the 0.3125 pressure factor and no
        # 0.50 float existed in the code at all.
        off = assembly.LABELS["clean_factor"]
        self.assertLess(off + 4, len(assembly.CODE) + 1)
        self.assertAlmostEqual(struct.unpack_from("<f", assembly.CODE, off)[0], 0.50, places=6)
        self.assertEqual(assembly.LABELS["clean_late"], assembly.LABELS["clean_factor"] - 28)
        code = scrambles.code_for({"code": {"va": 0x14DC000, "size": scrambles.REQUESTS[0][2]},
                                   "read_only": {"va": 0x14DD000}})
        self.assertEqual(struct.unpack_from("<I", code, 90)[0], 0x14DC000 + assembly.LABELS["clean_factor"])
        self.assertIn(b"\xd8\x0d" + struct.pack("<I", 0x14DC000 + off), code)   # fmul [clean_factor]
        self.assertEqual(scrambles.MODERN_FACTOR, 0.3125)

    def test_one_hook_and_the_read_only_factor(self):
        (name, va, before, opcode), = scrambles.HOOKS
        self.assertEqual((name, va, before, opcode), ("threshold", 0x19C36C, bytes.fromhex("d80d6c694e00"), b"\xe8"))
        self.assertEqual(XbeImage(self.retail).read(va, len(before)), before)


class WriterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.final, cls.receipt = scrambles.apply(cls.retail)

    def test_apply_replay_and_status(self):
        self.assertEqual(scrambles.status(self.retail), "retail")
        self.assertEqual(scrambles.status(self.final), "applied")
        image = XbeImage(self.final)
        places = scrambles.patch.allocations(self.final, scrambles)
        c, f = places["code"]["va"], places["read_only"]["va"]
        self.assertEqual(image.read(c, scrambles.REQUESTS[0][2]), scrambles.code_for(places))
        self.assertEqual(image.read(f, 4), struct.pack("<f", scrambles.MODERN_FACTOR))
        self.assertEqual(struct.unpack_from("<f", image.read(c, scrambles.REQUESTS[0][2]), assembly.LABELS["clean_factor"])[0], 0.50)
        raw = image.read(0x19C36C, 5)
        self.assertEqual(raw[0], 0xE8)
        self.assertEqual(0x19C36C + 5 + struct.unpack_from("<i", raw, 1)[0], c + assembly.LABELS["threshold"])
        again, receipt = scrambles.apply(self.final)
        self.assertEqual(again, self.final)
        self.assertEqual(receipt["status"], "applied")

    def test_foreign_threshold_refused_before_mutation(self):
        bad = repin_edit(self.final, 0x19C36C, b"\xd8\x0d\x6c\x69\x4e\x00")
        self.assertEqual(scrambles.status(bad), "foreign")
        with self.assertRaises(ValueError):
            scrambles.apply(bad)

    def test_verify_names_the_two_factors(self):
        v = scrambles.verify(self.final)
        self.assertEqual((v["status"], v["retail_factor"], v["modern_factor"]), ("applied", 0.25, 0.3125))
