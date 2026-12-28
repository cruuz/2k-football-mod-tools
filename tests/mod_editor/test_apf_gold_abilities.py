"""The opt-in five-abilities patch for Gold created players."""
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import apf2k8_gold_abilities as gold
from mod_editor.core.errors import ValidationError


class GoldAbilitiesTests(unittest.TestCase):
    def test_one_word_per_image_and_off_by_default(self):
        for profile, site in zip(gold.PROFILES, (0x84A4C4EC, 0x84A4D3C4)):
            document = gold.PatchDocument(profile)
            self.assertFalse(document.enabled)
            self.assertEqual(document.words, ((site, 0x39600005),))
            self.assertEqual(gold.parse_payload(document.as_toml().encode()), document)

    def test_refuses_an_edited_patch(self):
        text = gold.PatchDocument(gold.PROFILES[0], True).as_toml()
        for bad in (text.replace("0x39600005", "0x3960001E"), text.replace("5447E5428AA2D52A", "0" * 16)):
            with self.assertRaises(ValidationError):
                gold.parse_payload(bad.encode())

    def test_image_check_needs_the_retail_instructions(self):
        document = gold.PatchDocument(gold.PROFILES[0], True)
        offset = gold.address(document.profile) - gold.IMAGE_BASE
        image = bytearray(offset + 64)
        struct.pack_into(">4I", image, offset - 8, *gold.CONTEXT)
        with mock.patch.object(gold, "check_image", return_value=document.profile):
            self.assertEqual(gold.verify_image(bytes(image), document)["profile"], "base")
            image[offset] ^= 1
            with self.assertRaises(ValidationError):
                gold.verify_image(bytes(image), document)

    def test_launcher_installs_reports_and_removes_it(self):
        from mod_editor.apf_studio.launcher import XeniaLauncher, XeniaSettings
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            xenia = root / "xenia_edge"
            xenia.write_bytes(b"\x7fELF")
            xenia.chmod(0o755)
            settings = XeniaSettings(root / "settings.json")
            settings.configure(xenia)
            launcher = XeniaLauncher(settings, root / "data")
            source = root / "out" / gold.FILENAME
            gold.write_patch(gold.PatchDocument(gold.PROFILES[0], True), source)
            status = launcher.install_pass_fetch_patch(source, consent=True, kind="gold_abilities")
            self.assertTrue(status["installed"] and status["enabled"])
            self.assertFalse(launcher.remove_pass_fetch_patch(kind="gold_abilities")["installed"])

    def test_dialog_opens_and_exports(self):
        try:
            from PyQt5.QtWidgets import QApplication, QFileDialog
        except ImportError:
            self.skipTest("PyQt5 is not installed")
        from mod_editor.apf_studio.gold_abilities_qt import GoldAbilitiesDialog
        app = QApplication.instance() or QApplication([])
        launcher = mock.Mock()
        launcher.pass_fetch_status.return_value = {"message": "Not installed"}
        dialog = GoldAbilitiesDialog(launcher)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / gold.FILENAME
            dialog.profile.setCurrentIndex(1)
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                dialog.export()
            self.assertEqual(gold.canonical_payload(path.read_bytes()), (gold.PROFILES[1], True))
        dialog.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
