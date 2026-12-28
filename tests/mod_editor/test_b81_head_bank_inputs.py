"""b81: the banks of player and prospect heads stay outside the program and are read only when they are the listed files."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mod_editor.core import nfl2k5_pack_inputs as inputs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packaging"))
import check_2k5_mod_studio_release as release  # noqa: E402


class HeadBankTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bank = Path(folder.name) / "bank"
        self.bank.mkdir()
        (self.bank / "heads_00.bin").write_bytes(b"SD2KHEAD" + bytes(100))
        (self.bank / "index.json").write_text("{}")
        self.banks = {"league": inputs.head_files(self.bank)}

    def problem(self, kind="league", strict=False):
        return inputs.head_bank_problem(kind, self.bank, strict=strict, banks=self.banks)

    def test_the_listed_bank_is_read(self):
        self.assertEqual(self.problem(), "")
        self.assertEqual(self.problem(strict=True), "")

    def test_a_changed_renamed_missing_or_additional_file_is_refused(self):
        def changed():
            (self.bank / "heads_00.bin").write_bytes(b"SD2KHEAD" + bytes(99) + b"\1")       # the same size

        for name, step, word in (
                ("changed", changed, "different heads_00.bin"),
                ("renamed", lambda: (self.bank / "heads_00.bin").rename(self.bank / "heads_01.bin"), "unknown heads_01.bin"),
                ("missing", lambda: (self.bank / "heads_01.bin").unlink(), "missing heads_00.bin"),
                ("additional", lambda: (self.bank / "more.bin").write_bytes(b"x"), "unknown more.bin")):
            with self.subTest(name):
                step()
                self.assertIn(word, self.problem())
                self.assertIn("stay as they are on your disc", self.problem())
                with self.assertRaisesRegex(ValueError, "release build"):
                    self.problem(strict=True)

    def test_a_bank_the_studio_does_not_know_and_a_folder_in_the_bank(self):
        self.assertIn("knows no heads for the draft prospects", self.problem("prospects"))
        (self.bank / "folder").mkdir()
        with self.assertRaisesRegex(ValueError, "not a plain file"):
            self.problem()

    def test_writing_one_list_keeps_the_other(self):
        with patch.object(inputs, "HEADS_PATH", self.bank.parent / "list.json"):
            self.assertEqual(inputs.main(["write-heads", "league", str(self.bank)]), 0)
            self.assertEqual(inputs.main(["write-heads", "prospects", str(self.bank)]), 0)
            self.assertEqual(set(inputs.load_head_banks()), {"league", "prospects"})
            self.assertEqual(inputs.main(["check-heads", "league", str(self.bank)]), 0)
            (self.bank / "index.json").write_text("{ }")
            self.assertEqual(inputs.main(["check-heads", "league", str(self.bank)]), 1)

    def test_the_shipped_list_is_valid_and_no_bank_ships_with_the_program(self):
        inputs.load_head_banks()
        self.assertIn(".bin", release.FORBIDDEN_SUFFIXES)
        listed = (ROOT / "packaging/release-allowlist.txt").read_text().splitlines()
        self.assertIn("data/nfl2k5_head_banks.json", listed)
        self.assertEqual([row for row in listed if row.startswith("data/") and row.endswith(".bin") and "head" in row], [])


if __name__ == "__main__":
    unittest.main()
