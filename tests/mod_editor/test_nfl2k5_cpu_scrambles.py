"""b81 I46: the CPU passer's pocket escape, including the clean-pocket open-lane read.

Static owner checks on the pinned USA retail executable: the hook, the cave, the two factors
(0.3125 under pressure, 0.50 once a clean pocket has held for 2.5 s), replay, refusal. The
played-game gate is a witness on the merged disc (see the lane review notes); nothing here boots the game.
"""
from pathlib import Path
import os
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_cpu_scrambles as scrambles, nfl2k5_cpu_scrambles_code as assembly  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe, repin_edit  # noqa: E402

# the 62 bytes beta 80 installed (CODE_BETA80 of the base the I46 lane started from): no clean_factor tail
BETA80_BODY = bytes.fromhex("9c50833db802e6000e752a833db402e6000475218b470c85c0741a8338ff75158b473c85c0740e80"
                            "7835007508d80d00000000eb06d80d6c694e00589dc3")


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


class RecognizerTests(unittest.TestCase):
    """b81 I46 review fixes: the recognizer must not read a foreign executable as retail, must run the neighbour check,
    and must accept exactly the revisions that shipped (no prefix match)."""

    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.final, _ = scrambles.apply(cls.retail)
        cls.places = scrambles.patch.allocations(cls.final, scrambles)

    def swap(self, code=None, factor=None):
        """This release's image with the owner's cave and/or factor float replaced through the allocator (the sealed
        owner directory is rewritten, as a real earlier install would have it)."""
        payload = self.final
        if code is not None:
            size = self.places["code"]["size"]
            payload, _ = scrambles.patch.space.install_code(payload, scrambles.OWNER, code.ljust(size, b"\xcc"),
                                                            previous=scrambles.code_for(self.places))
        if factor is not None:
            payload, _ = scrambles.patch.space._install_scaleout(payload, scrambles.OWNER, factor, "read_only",
                                                                 previous=scrambles.encode_options())
        return payload

    def test_foreign_executable_without_the_allocation_is_foreign_not_retail(self):
        # fail-first: _revision returned None as soon as the owner was not allocated, so these read "retail"
        for label, va, content in (("hook", 0x19C36C, b"\x90" * 6), ("hook operand", 0x19C36E, b"\x00\x00\x00\x00"),
                                   ("guarded span", 0x19BB60 + 0x40, b"\x90"), ("float", 0x4E696C, b"\x00\x00\x00\x00")):
            bad = repin_edit(self.retail, va, content)
            self.assertEqual(scrambles.status(bad), "foreign", label)
            with self.assertRaises(ValueError, msg=label):
                scrambles.apply(bad)
        self.assertEqual(scrambles.status(self.retail), "retail")

    def test_the_defensive_try_neighbour_is_checked_on_an_applied_image(self):
        # fail-first: validate_neighbors() was never called; the five bytes at 0x2E3786 are outside every guard
        bad = repin_edit(self.final, 0x2E3786, b"\x90" * 5)
        self.assertEqual(scrambles.status(bad), "foreign")
        with self.assertRaises(ValueError):
            scrambles.apply(bad)
        # retail with a foreign neighbour reads foreign too
        self.assertEqual(scrambles.status(repin_edit(self.retail, 0x2E3786, b"\x90" * 5)), "foreign")

    def test_beta80_template_is_byte_identical_to_what_beta_80_installed(self):
        # fail-first: clean_factor sat outside .ifndef BETA80 and appended six bytes (66900000003f) to CODE_BETA80
        self.assertEqual(assembly.CODE_BETA80, BETA80_BODY)
        self.assertEqual(len(assembly.CODE_BETA80), 62)
        self.assertNotIn("clean_factor", assembly.LABELS_BETA80)
        self.assertNotIn("clean_late", assembly.LABELS_BETA80)
        self.assertIn("clean_factor", assembly.LABELS)

    def beta80_cave(self):
        """The 62 bytes beta 80 installed, relocated to this allocation's factor float, padded as the allocator pads."""
        from types import SimpleNamespace
        legacy = SimpleNamespace(CODE=BETA80_BODY, RELOCATIONS=((47, 1, "factor", 0),))
        return scrambles.patch.relocate(legacy, self.places, dict(factor=self.places["read_only"]["va"]))

    def test_beta80_install_reads_previous_exactly_and_upgrades_to_this_revision(self):
        old = self.swap(self.beta80_cave()[:self.places["code"]["size"]], scrambles.BETA80_FACTOR)
        self.assertEqual(scrambles._revision(old), "previous")
        self.assertEqual(scrambles.status(old), "applied")
        self.assertEqual(scrambles.verify(old)["modern_factor"], 0.5)
        fixed, receipt = scrambles.apply(old)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(fixed, self.final)
        self.assertEqual(scrambles._revision(fixed), "current")

    def test_a_truncated_cave_is_foreign_not_beta80(self):
        # fail-first: len(body) <= 66 and code[:len(body)] == beta80[:len(body)] accepted a one-byte "cave"
        for body in (b"\x9c", BETA80_BODY[:30], BETA80_BODY[:-1], BETA80_BODY[:-1] + b"\x00"):
            bad = self.swap(body, scrambles.BETA80_FACTOR)
            self.assertEqual(scrambles.status(bad), "foreign", len(body))
            with self.assertRaises(ValueError, msg=len(body)):
                scrambles._revision(bad)
            with self.assertRaises(ValueError, msg=len(body)):
                scrambles.apply(bad)

    def pre_i46(self):
        return self.swap(scrambles._legacy_code_for(self.places, scrambles._PRE_I46))

    def test_pre_i46_preview_install_upgrades_in_place_with_the_right_factors(self):
        old = self.pre_i46()
        self.assertEqual(scrambles._revision(old), "pre_i46")
        v = scrambles.verify(old)
        # fail-first: verify() reported modern_factor 0.25 for this revision, whose pressured factor was 0.3125
        self.assertEqual((v["retail_factor"], v["modern_factor"], v["clean_factor"]), (0.25, 0.3125, 0.25))
        fixed, receipt = scrambles.apply(old)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(fixed, self.final)
        v = scrambles.verify(fixed)
        self.assertEqual((v["modern_factor"], v["clean_factor"]), (0.3125, 0.50))
        self.assertEqual(scrambles.verify(self.retail)["status"], "retail")

    def test_a_pre_i46_cave_with_the_wrong_factor_or_one_wrong_byte_is_foreign(self):
        legacy = scrambles._legacy_code_for(self.places, scrambles._PRE_I46)
        wrong_factor = self.swap(scrambles._legacy_code_for(self.places, scrambles._PRE_I46), scrambles.BETA80_FACTOR)
        self.assertEqual(scrambles.status(wrong_factor), "foreign")
        one_byte = bytearray(legacy)
        one_byte[20] ^= 0xFF
        self.assertEqual(scrambles.status(self.swap(bytes(one_byte))), "foreign")
        self.assertEqual(len(legacy), self.places["code"]["size"])

    def test_released_discs_read_previous_and_upgrade(self):
        ran = 0
        for variable in ("NFL2K5_V08_XBE", "NFL2K5_V09_RELEASED_XBE"):
            path = os.environ.get(variable)
            if not path or not Path(path).is_file():
                continue
            ran += 1
            released = Path(path).read_bytes()
            self.assertEqual(scrambles._revision(released), "previous", variable)
            fixed, receipt = scrambles.apply(released)
            self.assertTrue(receipt["upgraded"], variable)
            self.assertEqual(scrambles._revision(fixed), "current", variable)
            self.assertEqual(len(fixed), len(released), variable)
        if not ran:
            self.skipTest("NFL2K5_V08_XBE / NFL2K5_V09_RELEASED_XBE are not set")


class FactorOwnershipTests(unittest.TestCase):
    def test_clean_factor_is_the_only_float_after_the_code_and_modern_factor_is_unchanged(self):
        self.assertEqual(scrambles.CLEAN_FACTOR, 0.50)
        self.assertEqual(scrambles.MODERN_FACTOR, 0.3125)
        self.assertEqual(len(assembly.CODE), assembly.LABELS["clean_factor"] + 4)


if __name__ == "__main__":
    unittest.main()
