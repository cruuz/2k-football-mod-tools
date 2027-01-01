"""hf811 (BigTimeEmpire, 12/31): saves made in the xbased emulator load, edit and go back signed for xbased.

xbased replaces the Xbox kernel and has no console keys: its XboxSignatureKey stays zero, so the game's own
XCalculateSignature (0x1FC47 keys the HMAC with that export as it is) stores EXTRA = HMAC-SHA1(16 zero bytes,
SAVEGAME.DAT). The Studio refused every such save with "the stored EXTRA does not match SAVEGAME.DAT". Now a
container remembers which key its EXTRA verifies with and signs its copy with the same one; a retail save stays
retail and a save matching neither key is refused with the old message.

The synthetic cases always run. The real-save cases zero-sign game-written saves of this release line (a Full
MyNFL league, a MyCareer, a v0.9 league; ``NFL2K5_HF811_SAVES`` = folders separated by ``os.pathsep``) in a
temporary copy and skip, with the path, when a folder is absent.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]

from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_save_writer as saver  # noqa: E402
from tests.mod_editor.test_nfl2k5_roster_records import synthetic_body  # noqa: E402
from tests.nfl2k5_save_writer_test import _build_fatx_image, _build_synth_xbe, _settings_save  # noqa: E402

ZERO = bytes(16)
REFUSAL = ("the stored EXTRA does not match SAVEGAME.DAT; this save is already damaged and re-signing it "
           "would hide that")
_REVIEW = Path(os.environ.get("NFL2K5_HF811_REVIEW_SAVES", "/media/user/Storage/2K5-project/review-saves/ed"))      # skipped when absent
REAL_SAVES = [Path(p) for p in os.environ.get(
    "NFL2K5_HF811_SAVES", os.pathsep.join(str(_REVIEW / n) for n in ("l1", "car", "v09"))).split(os.pathsep) if p]


def xbased(payload: bytes) -> bytes:
    """What xbased's kernel stores beside a save: HMAC-SHA1 under the zero title key."""
    return hmac.new(ZERO, payload, hashlib.sha1).digest()


def retail(payload: bytes) -> bytes:
    return hmac.new(rr.SIG_KEY, payload, hashlib.sha1).digest()


def folder(where: Path, payload: bytes, extra: bytes) -> Path:
    where.mkdir(parents=True)
    (where / "SAVEGAME.DAT").write_bytes(payload)
    (where / "EXTRA").write_bytes(extra)
    (where / "SaveMeta.xbx").write_bytes(b"\xff\xfeN\0a\0m\0e\0=\0X\0\r\0\n\0")
    (where / "TYPE").write_bytes(b"R\0O\0S\0\0\0")
    return where


class KeyTests(unittest.TestCase):
    def test_the_two_keys_and_their_names(self) -> None:
        payload = b"hf811" * 100
        self.assertEqual(rr.XBASED_SIG_KEY, ZERO)
        self.assertEqual(saver.XBASED_SIG_KEY, rr.XBASED_SIG_KEY)
        self.assertEqual(rr.sign_save(payload), retail(payload))                  # the default stays retail
        self.assertEqual(rr.sign_save(payload, rr.XBASED_SIG_KEY), xbased(payload))
        self.assertTrue(rr.verify_extra(payload, retail(payload)))
        self.assertFalse(rr.verify_extra(payload, xbased(payload)))                # one key per check
        self.assertTrue(rr.verify_extra(payload, xbased(payload), rr.XBASED_SIG_KEY))
        self.assertEqual(rr.signing_key(payload, retail(payload)), rr.SIG_KEY)
        self.assertEqual(rr.signing_key(payload, xbased(payload)), ZERO)
        self.assertIsNone(rr.signing_key(payload, bytes(20)))
        self.assertIsNone(rr.signing_key(payload, xbased(payload)[:19]))
        self.assertEqual((rr.signer_name(rr.SIG_KEY), rr.signer_name(ZERO)), ("retail", "xbased"))
        with self.assertRaises(rr.RosterRecordError):
            rr.signer_name(b"\x01" * 16)
        with self.assertRaises(rr.RosterRecordError):
            rr.SaveContainer("loose", Path("x"), {}, "SAVEGAME.DAT", "EXTRA", True, b"\x01" * 16)


class SyntheticContainerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.savegame = synthetic_body() + bytes(224)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_an_xbased_save_loads_edits_and_goes_back_signed_for_xbased(self) -> None:
        source = folder(self.tmp / "in", self.savegame, xbased(self.savegame))
        loose = rr.SaveContainer.load(source / "SAVEGAME.DAT")            # SAVEGAME.DAT picked with EXTRA beside it
        self.assertEqual((loose.kind, loose.verified, loose.signer), ("loose", True, "xbased"))
        container = rr.SaveContainer.load(source)
        self.assertTrue(container.verified)
        self.assertEqual((container.signer, container.sign_key), ("xbased", ZERO))
        document = container.document()
        document.players[0].record.set("speed", 41)
        receipt = rr.save_document(document, self.tmp / "out")
        self.assertEqual(receipt["signed_for"], "xbased")
        written = (self.tmp / "out" / "SAVEGAME.DAT").read_bytes()
        self.assertNotEqual(written, self.savegame)
        self.assertEqual((self.tmp / "out" / "EXTRA").read_bytes(), xbased(written))
        self.assertFalse(rr.verify_extra(written, (self.tmp / "out" / "EXTRA").read_bytes()))
        again = rr.SaveContainer.load(self.tmp / "out")
        self.assertEqual((again.verified, again.signer), (True, "xbased"))
        self.assertEqual(again.document().players[0].record.values["speed"], 41)
        for name in ("SaveMeta.xbx", "TYPE"):
            self.assertEqual((source / name).read_bytes(), (self.tmp / "out" / name).read_bytes(), name)

    def test_a_zip_keeps_its_key_too(self) -> None:
        path = self.tmp / "save.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("53450030/0001/SAVEGAME.DAT", self.savegame)
            archive.writestr("53450030/0001/EXTRA", xbased(self.savegame))
        container = rr.SaveContainer.load(path)
        self.assertEqual(container.signer, "xbased")
        container.write(self.tmp / "copy.zip", self.savegame)
        with zipfile.ZipFile(self.tmp / "copy.zip") as archive:
            self.assertEqual(archive.read("53450030/0001/EXTRA"), xbased(self.savegame))

    def test_a_retail_save_stays_retail(self) -> None:
        source = folder(self.tmp / "in", self.savegame, retail(self.savegame))
        container = rr.SaveContainer.load(source)
        self.assertEqual((container.verified, container.signer, container.sign_key), (True, "retail", rr.SIG_KEY))
        receipt = container.write(self.tmp / "out", self.savegame)
        self.assertEqual(receipt["signed_for"], "retail")
        self.assertEqual((self.tmp / "out" / "EXTRA").read_bytes(), retail(self.savegame))

    def test_a_save_matching_neither_key_is_refused_with_the_same_message(self) -> None:
        for extra in (bytes(20), b"\x5a" * 20, retail(self.savegame + b"x"), xbased(self.savegame)[:19]):
            with self.subTest(extra=extra.hex()):
                where = folder(self.tmp / extra.hex(), self.savegame, extra)
                with self.assertRaises(rr.RosterRecordError) as caught:
                    rr.SaveContainer.load(where)
                self.assertEqual(str(caught.exception), REFUSAL)
                unchecked = rr.SaveContainer.load(where, require_signature=False)
                self.assertEqual((unchecked.verified, unchecked.signer), (False, "retail"))

    def test_the_extra_beside_the_chosen_savegame_is_the_one_checked_and_signed(self) -> None:
        path = self.tmp / "two.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("53450030/0001/EXTRA", xbased(self.savegame))       # a copy of the same save elsewhere
            archive.writestr("53450030/0002/SAVEGAME.DAT", self.savegame)
            archive.writestr("53450030/0002/EXTRA", bytes(20))                 # its own EXTRA is damaged
        with self.assertRaises(rr.RosterRecordError) as caught:
            rr.SaveContainer.load(path)
        self.assertEqual(str(caught.exception), REFUSAL)
        with zipfile.ZipFile(self.tmp / "good.zip", "w") as archive:
            archive.writestr("53450030/0001/EXTRA", bytes(20))
            archive.writestr("53450030/0002/SAVEGAME.DAT", self.savegame)
            archive.writestr("53450030/0002/EXTRA", xbased(self.savegame))
        container = rr.SaveContainer.load(self.tmp / "good.zip")
        self.assertEqual((container.extra_name, container.signer), ("53450030/0002/EXTRA", "xbased"))

    def test_a_second_copy_never_stands_in_for_a_missing_extra(self) -> None:
        with zipfile.ZipFile(self.tmp / "missing.zip", "w") as archive:
            archive.writestr("53450030/0001/SAVEGAME.DAT", self.savegame)       # no EXTRA beside it
            archive.writestr("53450030/0002/SAVEGAME.DAT", self.savegame)
            archive.writestr("53450030/0002/EXTRA", xbased(self.savegame))
        with self.assertRaisesRegex(rr.RosterRecordError, "no EXTRA beside"):
            rr.SaveContainer.load(self.tmp / "missing.zip")
        with zipfile.ZipFile(self.tmp / "single.zip", "w") as archive:          # one save: the old fallback stays
            archive.writestr("UDATA/53450030/0001/SAVEGAME.DAT", self.savegame)
            archive.writestr("EXTRA", xbased(self.savegame))
        self.assertEqual(rr.SaveContainer.load(self.tmp / "single.zip").signer, "xbased")

    def test_the_report_tools_name_an_xbased_save_good(self) -> None:
        sys.path.insert(0, str(ROOT / "tools"))
        import nfl2k5_xemu_saves as xemu_saves
        self.assertIs(xemu_saves.verify_extra(self.savegame, xbased(self.savegame)), True)
        self.assertIs(xemu_saves.verify_extra(self.savegame, retail(self.savegame)), True)
        self.assertIs(xemu_saves.verify_extra(self.savegame, bytes(20)), False)

    def test_the_save_to_disc_signature_guard_takes_the_remembered_key(self) -> None:
        from mod_editor.core import nfl2k5_roster_save_to_disc as importer
        source = folder(self.tmp / "in", self.savegame, xbased(self.savegame))
        container = rr.SaveContainer.load(source)
        save = container.document()
        container.members[container.extra_name] = bytes(20)             # the signature no longer verifies
        with self.assertRaisesRegex(importer.SaveToDiscError, "no longer verifies"):
            importer.compare(save, save)
        container.members[container.extra_name] = xbased(self.savegame)  # it does again: the next guard speaks
        with self.assertRaises(importer.SaveToDiscError) as caught:
            importer.compare(save, save)
        self.assertNotIn("no longer verifies", str(caught.exception))


class RostersPageTests(unittest.TestCase):
    """The one plain line the Rosters page shows for a save made in xbased, and its copy signed for xbased."""

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PyQt5.QtWidgets import QApplication
            from mod_editor.gui.roster_editor_panel_qt import RosterEditorPanel
        except ImportError as exc:                                              # pragma: no cover - no Qt here
            raise unittest.SkipTest(f"PyQt5 is absent: {exc}")
        cls.application = QApplication.instance() or QApplication([])
        cls.Panel = RosterEditorPanel

    def test_the_label_names_xbased_and_the_copy_is_signed_for_it(self) -> None:
        savegame = synthetic_body() + bytes(224)
        panel = self.Panel()
        self.addCleanup(panel.deleteLater)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = tmp / "BaseRoster.zip"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("53450030/0001/SAVEGAME.DAT", savegame)
                archive.writestr("53450030/0001/EXTRA", xbased(savegame))
            self.assertTrue(panel.load_save(source))
            self.assertEqual(panel.source_label.text(),
                             "BaseRoster.zip (made in xbased: signature verified, written back for xbased)")
            player = panel.selected_player()
            assert player is not None
            panel.set_field(player, "speed", 21)
            receipt = panel.write_copy_to(tmp / "edited.zip")
            self.assertEqual(receipt["signed_for"], "xbased")
            self.assertEqual(rr.SaveContainer.load(tmp / "edited.zip").signer, "xbased")
            retail_source = tmp / "Retail.zip"
            with zipfile.ZipFile(retail_source, "w") as archive:
                archive.writestr("53450030/0001/SAVEGAME.DAT", savegame)
                archive.writestr("53450030/0001/EXTRA", retail(savegame))
            self.assertTrue(panel.load_save(retail_source))
            self.assertEqual(panel.source_label.text(), "Retail.zip (signature verified)")

    def test_the_saves_and_sliders_line_shows_only_for_an_xbased_copy(self) -> None:
        from mod_editor.gui import save_panel_qt
        line = "This save was made in xbased, so the copy is signed for xbased."
        self.assertEqual(save_panel_qt.XBASED_SAVE_LINE, line)
        result = {"slider_changes": [{}], "extra": {"mac": "00" * 20}, "signed_for": "xbased"}
        self.assertEqual(save_panel_qt.result_lines(result, "consistent")[-1], line)
        for signer in ("game", None):
            with self.subTest(signer=signer):
                result["signed_for"] = signer
                self.assertNotIn(line, save_panel_qt.result_lines(result, "consistent"))


class SaveWriterTests(unittest.TestCase):
    """Saves & sliders: the disc's key, else xbased's; the copy is signed with the key the source carried."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)
        self.xbe = self.work / "default.xbe"
        self.xbe.write_bytes(_build_synth_xbe())
        self.key = saver.derive_sig_key(self.xbe.read_bytes())
        self.payload = _settings_save()

    def _edit(self, extra: bytes) -> tuple[dict, bytes, bytes]:
        source = self.work / extra.hex()[:8] / "SAVEGAME.DAT"
        source.parent.mkdir()
        source.write_bytes(self.payload)
        source.with_name("EXTRA").write_bytes(extra)
        out = self.work / (extra.hex()[:8] + "-out")
        result = saver.edit_save_file(source, out / "SAVEGAME.DAT", out / "EXTRA", xbe_path=self.xbe,
                                      sliders={"Human Catching": 0.9})
        return result, (out / "SAVEGAME.DAT").read_bytes(), (out / "EXTRA").read_bytes()

    def test_stored_key(self) -> None:
        self.assertEqual(saver.stored_sig_key(self.key, self.payload, saver.sign_save(self.key, self.payload)), self.key)
        self.assertEqual(saver.stored_sig_key(self.key, self.payload, xbased(self.payload)), ZERO)
        self.assertIsNone(saver.stored_sig_key(self.key, self.payload, bytes(20)))

    def test_an_xbased_settings_save_is_written_back_for_xbased(self) -> None:
        result, edited, extra = self._edit(xbased(self.payload))
        self.assertEqual(result["signed_for"], "xbased")
        self.assertNotEqual(edited, self.payload)
        self.assertEqual(extra, xbased(edited))

    def test_a_disc_signed_save_keeps_the_disc_key(self) -> None:
        result, edited, extra = self._edit(saver.sign_save(self.key, self.payload))
        self.assertEqual(result["signed_for"], "game")
        self.assertTrue(saver.verify_extra(self.key, edited, extra))

    def test_a_renamed_copy_takes_the_key_of_a_verifying_extra_beside_it(self) -> None:
        folder_ = self.work / "renamed"
        folder_.mkdir()
        source = folder_ / "Franchise1.DAT"
        source.write_bytes(self.payload)
        (folder_ / "EXTRA").write_bytes(xbased(self.payload))
        out = self.work / "renamed-out"
        result = saver.edit_save_file(source, out / "SAVEGAME.DAT", out / "EXTRA", xbe_path=self.xbe,
                                      sliders={"Human Catching": 0.9})
        self.assertEqual(result["signed_for"], "xbased")
        self.assertEqual((out / "EXTRA").read_bytes(), xbased((out / "SAVEGAME.DAT").read_bytes()))
        (folder_ / "EXTRA").write_bytes(bytes(20))                 # not checked for a renamed copy, as before
        out = self.work / "renamed-out-2"
        result = saver.edit_save_file(source, out / "SAVEGAME.DAT", out / "EXTRA", xbe_path=self.xbe,
                                      sliders={"Human Catching": 0.9})
        self.assertEqual(result["signed_for"], "game")

    def test_coach_vip_profiles_keep_the_template_key(self) -> None:
        """VIP profiles (tools/nfl2k5_coach_vip.py): built from a template and packaged from staging folders, each
        signed with the key its source carried. The profile decoder is stood in for; the signing is the real code."""
        import json
        from types import SimpleNamespace
        from unittest import mock
        from mod_editor.core import nfl2k5_vip as vip
        sys.path.insert(0, str(ROOT))
        from tools.nfl2k5_coach_vip import package_exports
        xbe = self.xbe.read_bytes()
        usr = b"U\0S\0R\0\0\0"
        decode = staticmethod(lambda payload: SimpleNamespace(payload=payload, name="Coach Test"))
        with mock.patch.object(vip.VipSave, "decode", decode):
            for extra, key in ((saver.sign_save(self.key, self.payload), self.key), (xbased(self.payload), ZERO)):
                with self.subTest(key=key.hex()[:4]):
                    template = self.work / f"usr-{key.hex()[:4]}"
                    template.mkdir()
                    for name, data in (("SAVEGAME.DAT", self.payload), ("EXTRA", extra), ("TYPE", usr)):
                        (template / name).write_bytes(data)
                    profile, found = vip.load_signed_with_key(template, xbe)
                    self.assertEqual((profile.payload, found, vip.stored_key(template, xbe)), (self.payload, key, key))
                    value = SimpleNamespace(payload=b"profile" * 10, name="Coach Test")
                    out = self.work / f"out-{key.hex()[:4]}"
                    vip.write_signed(out, value, xbe, key=found)
                    self.assertEqual((out / "EXTRA").read_bytes(), hmac.new(key, value.payload, hashlib.sha1).digest())
                    # packaging the staging folder keeps its key too
                    staging = self.work / f"staging-{key.hex()[:4]}"
                    shutil.copytree(out, staging / "NYG")
                    (staging / "NYG.json").write_text(json.dumps(
                        {"save_sha256": hashlib.sha256(value.payload).hexdigest(), "name": "Coach Test"}))
                    manifest = package_exports(staging, xbe, self.work / f"package-{key.hex()[:4]}")
                    container = manifest["profiles"][0]["path"]
                    packaged = self.work / f"package-{key.hex()[:4]}" / container
                    self.assertEqual((packaged / "EXTRA").read_bytes(),
                                     hmac.new(key, value.payload, hashlib.sha1).digest())
            (template / "EXTRA").write_bytes(bytes(20))
            with self.assertRaisesRegex(Exception, "USR EXTRA signature does not verify"):
                vip.load_signed_with_key(template, xbe)

    def test_a_wrong_extra_is_still_refused(self) -> None:
        with self.assertRaisesRegex(saver.SaveWriterError, "do not match the selected game"):
            self._edit(b"\x33" * 20)

    def test_hdd_write_back_keeps_the_xbased_key(self) -> None:
        image = _build_fatx_image(self.payload, xbased(self.payload))
        source, target = self.work / "src.raw", self.work / "dst.raw"
        source.write_bytes(image)
        target.write_bytes(image)
        result = saver.write_back_to_hdd(source, target, container=("53450030",), xbe_path=self.xbe,
                                         sliders={"Human Catching": 0.9}, partition="X")
        self.assertEqual(result["signed_for"], "xbased")
        descriptor, volume = saver._open_volume(target, "X", writable=False)
        try:
            edited = volume.read_file(volume.resolve(("53450030", "SAVEGAME.DAT")))
            extra = volume.read_file(volume.resolve(("53450030", "EXTRA")))
        finally:
            os.close(descriptor)
        self.assertNotEqual(edited, self.payload)
        self.assertEqual((extra, bytes.fromhex(result["extra_mac"])), (xbased(edited), xbased(edited)))
        stale = self.work / "stale.raw"
        stale.write_bytes(_build_fatx_image(self.payload, bytes(20)))
        with self.assertRaisesRegex(saver.SaveWriterError, "cannot honestly re-sign"):
            saver.write_back_to_hdd(stale, target, container=("53450030",), xbe_path=self.xbe,
                                    sliders={"Injury": 0.5}, partition="X")


class RealSaveTests(unittest.TestCase):
    """Game-written saves of this release line, zero-signed in a temporary copy (the originals are only read)."""

    def _copy(self, source: Path, extra) -> Path:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        where = tmp / "in"
        shutil.copytree(source, where)
        payload = (where / "SAVEGAME.DAT").read_bytes()
        (where / "EXTRA").write_bytes(extra(payload))
        return where

    def _each(self):
        found = [path for path in REAL_SAVES if (path / "SAVEGAME.DAT").is_file() and (path / "EXTRA").is_file()]
        if not found:
            self.skipTest(f"no game-written save folder present ({os.pathsep.join(map(str, REAL_SAVES))})")
        return found

    def test_the_originals_are_retail_signed(self) -> None:
        for path in self._each():
            with self.subTest(save=path.name):
                container = rr.SaveContainer.load(path)
                self.assertEqual((container.verified, container.signer), (True, "retail"))

    def test_a_zero_signed_game_save_loads_edits_and_goes_back_zero_signed(self) -> None:
        for path in self._each():
            with self.subTest(save=path.name):
                where = self._copy(path, xbased)
                container = rr.SaveContainer.load(where)
                self.assertEqual((container.verified, container.signer), (True, "xbased"))
                document = container.document()
                player = document.team_players(0)[0]
                before = player.record.values["speed"]
                player.record.set("speed", 40 if before != 40 else 41)
                out = where.parent / "out"
                receipt = rr.save_document(document, out)
                self.assertEqual(receipt["signed_for"], "xbased")
                written = (out / "SAVEGAME.DAT").read_bytes()
                self.assertEqual(len(written), len(container.savegame))
                self.assertNotEqual(written, container.savegame)
                self.assertEqual((out / "EXTRA").read_bytes(), xbased(written))
                back = rr.SaveContainer.load(out)
                self.assertEqual((back.verified, back.signer), (True, "xbased"))
                self.assertEqual(back.document().team_players(0)[0].record.values["speed"],
                                 player.record.values["speed"])

    def test_a_retail_game_save_stays_retail_and_a_wrong_extra_is_refused(self) -> None:
        for path in self._each():
            with self.subTest(save=path.name):
                container = rr.SaveContainer.load(path)
                out = Path(self.enterContext(tempfile.TemporaryDirectory())) / "out"
                container.write(out, container.savegame)
                self.assertEqual((out / "EXTRA").read_bytes(), retail(container.savegame))
                damaged = self._copy(path, lambda payload: xbased(payload[:-1] + bytes([payload[-1] ^ 1])))
                with self.assertRaises(rr.RosterRecordError) as caught:
                    rr.SaveContainer.load(damaged)
                self.assertEqual(str(caught.exception), REFUSAL)

    def test_the_senior_bowl_reader_takes_an_xbased_franchise(self) -> None:
        from mod_editor.core import nfl2k5_senior_bowl as senior
        from mod_editor.core import nfl2k5_my_career_save as career
        for path in self._each():
            if (path / "SAVEGAME.DAT").stat().st_size not in career.CONTAINER_SIZES:
                continue
            with self.subTest(save=path.name):
                # the signature check passes for the zero-signed copy exactly as for the retail original; what the
                # reader says after it (a prospect list, or its own refusal of this save) is the same for both
                self.assertEqual(self._senior_outcome(senior, self._copy(path, xbased)), self._senior_outcome(senior, path))
                self.assertNotIn("EXTRA does not match", self._senior_outcome(senior, path))
                with self.assertRaisesRegex(senior.SeniorBowlError, "EXTRA does not match"):
                    senior.read_franchise(self._copy(path, lambda payload: bytes(20)))

    @staticmethod
    def _senior_outcome(senior, where: Path) -> str:
        try:
            document, players = senior.read_franchise(where)
        except senior.SeniorBowlError as exc:
            return f"refused: {exc}"
        return f"read: {len(document.players)} players, {len(players)} prospects"


if __name__ == "__main__":
    unittest.main()
