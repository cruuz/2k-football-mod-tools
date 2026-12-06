"""Integration round 3, the merge-caused failures left open after batch C (fix/b81-integ-r3-open).

* The SportsCenter news guard beside the EDGE badge (the cause of "every owner it changes reads applied" failing after the
  v0.9 update: the badge rewrites 0x6C245..0x6C321 inside the renderer the news guard pins, so the news read foreign and
  MyCareer, Auto Save and eleven owners that validate through it followed).
* The always-on pack 0 text fit on a real disc, a modded disc and a disc without the entry.

Needs no game data except where a test says so (the retail executable, the real discs); none of it is shipped.
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_b81_text_fit as fit
from mod_editor.core import platform_compat

RETAIL_XBE_PATH = os.environ.get("NFL2K5_RETAIL_XBE")
RETAIL_XBE = Path(RETAIL_XBE_PATH) if RETAIL_XBE_PATH and Path(RETAIL_XBE_PATH).is_file() else None


@unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class NewsGuardBesideEdgeBadgeTests(unittest.TestCase):
    """The news guard over the prism badge renderer (0x6C0B0) accepts the EDGE badge's own chip block and nothing else."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_edge_badge as badge
        from mod_editor.core import nfl2k5_sportscenter_news as news
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        cls.badge, cls.news, cls.retail = badge, news, RETAIL_XBE.read_bytes()
        cls.image = XbeImage(cls.retail)

    def _with(self, va, data):
        buffer = bytearray(self.retail)
        at = self.image.offset(va, len(data))
        buffer[at:at + len(data)] = data
        return bytes(buffer)

    def test_the_pinned_digest_is_the_retail_renderer_with_the_chip_block(self):
        va, size, digest = next(g for g in self.news.GUARDS if g[0] == self.badge.CHIP_RENDERER_VA)
        blob = bytearray(self.image.read(va, size))
        self.assertEqual(hashlib.sha256(blob).hexdigest(), digest)
        self.assertEqual(hashlib.sha256(bytes(blob[self.badge.CHIP_VA - va:][:self.badge.CHIP_SIZE])).hexdigest(),
                         self.badge.CHIP_RETAIL_SHA256)
        blob[self.badge.CHIP_VA - va:self.badge.CHIP_VA - va + self.badge.CHIP_SIZE] = self.badge.CHIP_BLOCK
        self.assertEqual(self.news.EDGE_BADGE_GUARDS, {va: hashlib.sha256(blob).hexdigest()})

    def test_retail_and_the_applied_chip_both_pass_the_guards(self):
        self.news._guards(self.retail)
        applied = self._with(self.badge.CHIP_VA, self.badge.CHIP_BLOCK)
        self.assertEqual(self.badge._chip_state(applied), "applied")
        self.news._guards(applied)              # was: "foreign SportsCenter news prerequisite at 0x6c0b0"

    def test_the_applied_chip_beside_the_news_jump_still_passes(self):
        """The news owner's own bytes at the renderer's first instruction are restored first, then the chip digest is judged."""
        both = bytearray(self._with(self.badge.CHIP_VA, self.badge.CHIP_BLOCK))
        site, retail = next((va, retail) for va, retail in self.news.ALL_SITES if va == self.badge.CHIP_RENDERER_VA)
        jump = b"\xe9\x01\x02\x03\x04\x90"[:len(retail)]
        self.assertNotEqual(jump, retail)
        both[self.image.offset(site, len(jump)):self.image.offset(site, len(jump)) + len(jump)] = jump
        self.news._guards(bytes(both))

    def test_a_damaged_chip_or_renderer_is_still_foreign(self):
        applied = bytearray(self._with(self.badge.CHIP_VA, self.badge.CHIP_BLOCK))
        for label, at in (("inside the chip block", self.badge.CHIP_VA + 40),
                          ("renderer bytes after the chip", self.badge.CHIP_END_VA + 8),
                          ("renderer bytes before the chip", self.badge.CHIP_RENDERER_VA + 0x80)):
            with self.subTest(label):
                broken = bytearray(applied)
                broken[self.image.offset(at, 1)] ^= 0x01
                with self.assertRaises(self.news.SportsCenterNewsError):
                    self.news._guards(bytes(broken))
        # retail chip with a changed renderer byte: the retail digest is the one judged, and it fails
        broken = bytearray(self.retail)
        broken[self.image.offset(self.badge.CHIP_RENDERER_VA + 0x80, 1)] ^= 0x01
        with self.assertRaises(self.news.SportsCenterNewsError):
            self.news._guards(bytes(broken))


V09_XBE_PATH = os.environ.get("NFL2K5_V09_RELEASED_XBE")
V09_XBE = Path(V09_XBE_PATH) if V09_XBE_PATH and Path(V09_XBE_PATH).is_file() else None


class AutosaveNoticeStepTests(unittest.TestCase):
    """The v0.9 update's Auto Save wording step (mod_build._autosave_notices_upgrade and its in-place twin)."""

    @unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
    def test_an_executable_without_an_auto_save_is_returned_unchanged(self):
        from mod_editor.core import mod_build
        retail = RETAIL_XBE.read_bytes()
        self.assertEqual(mod_build._autosave_notices_upgrade(retail), (retail, None))

    @unittest.skipUnless(V09_XBE, "the released v0.9 default.xbe fixture (NFL2K5_V09_RELEASED_XBE) is required")
    def test_the_in_place_step_writes_exactly_what_the_expected_chain_computes(self):
        from unittest import mock
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_franchise_autosave as autosave

        original = V09_XBE.read_bytes()
        expected, upgrade = mod_build._autosave_notices_upgrade(original)
        self.assertEqual(upgrade["status"], "notices_current")
        self.assertNotEqual(expected, original)
        held, writes = {"xbe": original}, []
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda _target: held["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes",
                                  side_effect=lambda _target, data: (writes.append(len(data)), held.update(xbe=data))):
            mod_build._apply_autosave_notices_in_place(Path("target.iso"), receipt, lambda *_: None)
            self.assertEqual(held["xbe"], expected)
            self.assertEqual([step["step"] for step in receipt["steps"]], ["autosave_notices"])
            self.assertEqual(receipt["result"], {"franchise_autosave_notices": "applied"})
            self.assertFalse(autosave.notices_are_previous(held["xbe"]))
            before = len(writes)
            mod_build._apply_autosave_notices_in_place(Path("target.iso"), receipt, lambda *_: None)   # a second pass
        self.assertEqual(len(writes), before)                          # nothing left to write
        self.assertEqual(len(receipt["steps"]), 1)
        self.assertIn("autosave_notices", mod_build.build_steps.STEP_LABELS)


def _pack(directory: str, size: int, *, text: bool = False) -> tuple[int, dict]:
    """A pack 0 stand-in of ``size`` bytes (sparse zeros, or retail's text at the fitted sites) in a temp file."""
    path = Path(directory) / f"pack0-{size}-{int(text)}.bin"
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))
    if text:
        from tests.mod_editor.test_nfl2k5_xbe_space import retail_text_pack0
        body = retail_text_pack0()
        platform_compat.pwrite(descriptor, body, 0)
        os.ftruncate(descriptor, max(size, len(body)))
    else:
        os.ftruncate(descriptor, size)
    size = os.fstat(descriptor).st_size
    return descriptor, {fit.PACK0: SimpleNamespace(byte_offset=0, size=size)}


def _refuse_writes(*_args):
    raise AssertionError("a skipped fit must not write")


class PackTextFitLayoutTests(unittest.TestCase):
    """The pack 0 text fit judges retail's offsets only in a pack of retail's size ("string absent" is not "does not fit")."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.opened = []
        self.addCleanup(lambda: [os.close(fd) for fd in self.opened])

    def pack(self, size, text=False):
        descriptor, entries = _pack(self.directory.name, size, text=text)
        self.opened.append(descriptor)
        return descriptor, entries

    def test_the_retail_size_constant_is_the_disc_identitys(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        self.assertEqual(fit.RETAIL_PACK0_SIZE, identity.RETAIL_PACK0_SIZE)

    def test_a_disc_without_pack_0_is_still_refused(self):
        descriptor, _entries = self.pack(1 << 20)
        with self.assertRaises(fit.TextFitError) as refused:
            fit.disc_status(descriptor, {})
        self.assertIn("no vc_53450030/0", str(refused.exception))
        with self.assertRaises(fit.TextFitError):
            fit.apply_disc(descriptor, {}, _refuse_writes)

    def test_damaged_text_in_a_retail_size_pack_still_fails_closed(self):
        descriptor, entries = self.pack(fit.RETAIL_PACK0_SIZE)          # retail's size, none of retail's text
        self.assertEqual(fit.disc_status(descriptor, entries), "foreign")
        with self.assertRaises(fit.TextFitError) as refused:
            fit.apply_disc(descriptor, entries, _refuse_writes)
        self.assertIn("refusing", str(refused.exception))

    def test_a_modded_disc_pack_is_skipped_with_its_reason_and_nothing_is_written(self):
        for size in (194_246_656, 194_254_848, 1 << 20):               # v0.9, the beta 81 previews, too small for the sites
            with self.subTest(size=size):
                descriptor, entries = self.pack(size)
                receipt = fit.apply_disc(descriptor, entries, _refuse_writes)
                self.assertEqual((receipt["before"], receipt["after"], receipt["written"], receipt["changed_bytes"]),
                                 ("foreign", "foreign", [], 0))
                self.assertIn(str(size), receipt["skipped"])
                self.assertIn("not retail's", receipt["skipped"])
                self.assertEqual(fit.disc_status(descriptor, entries), "foreign")      # what the build's read-back sees

    def test_a_pack_with_retail_text_at_the_sites_is_fitted_whatever_its_size(self):
        descriptor, entries = self.pack(16 << 20, text=True)
        self.assertEqual(fit.disc_status(descriptor, entries), "retail")
        receipt = fit.apply_disc(descriptor, entries, platform_compat.pwrite)
        self.assertEqual((receipt["before"], receipt["after"]), ("retail", "applied"))
        self.assertEqual(len(receipt["written"]), len(fit.PACK0_SITES) + len(fit.SCENE_WIDTH_SITES))
        self.assertEqual(fit.disc_status(descriptor, entries), "applied")
        again = fit.apply_disc(descriptor, entries, platform_compat.pwrite)
        self.assertEqual((again["written"], again["changed_bytes"]), ([], 0))


REAL_DISCS = (
    ("retail", "NFL2K5_RETAIL_XISO", "retail"),
    ("v0.8", "NFL2K5_V08_XISO", "foreign"),
    ("v0.9", "NFL2K5_V09_XISO", "foreign"),
    ("beta 81 reviewed test disc", "NFL2K5_B81_REVIEWED_TEST_DISC", "foreign"),
    ("the Studio's v0.9 update output", "NFL2K5_V09_UPDATED_DISC", "foreign"),
)


class RealDiscsTests(unittest.TestCase):
    """Check of the real discs (read only): every one carries pack 0; only the retail disc has retail's text at retail's
    offsets, and the build's text fit skips (does not refuse) the modded ones."""

    def test_every_real_disc_carries_pack_0_and_the_fit_reads_it(self):
        import nfl_uniform_color_xiso_direct_patch as xc

        seen = 0
        for name, variable, expected in REAL_DISCS:
            path = os.environ.get(variable)
            if not path or not Path(path).is_file():
                continue
            with self.subTest(name):
                descriptor = os.open(path, os.O_RDONLY)
                try:
                    entries, _directory = xc.parse_xdvdfs(descriptor, os.fstat(descriptor).st_size)
                    self.assertIn(fit.PACK0, entries)
                    self.assertEqual(fit.disc_status(descriptor, entries), expected)
                    if expected != "retail":
                        receipt = fit.apply_disc(descriptor, entries, _refuse_writes)   # a read only handle: nothing written
                        self.assertEqual((receipt["written"], receipt["after"]), ([], "foreign"))
                        self.assertIn("skipped", receipt)
                finally:
                    os.close(descriptor)
                seen += 1
        if not seen:
            self.skipTest("no real disc image is present (NFL2K5_RETAIL_XISO, NFL2K5_V09_XISO, ...)")


if __name__ == "__main__":
    unittest.main()
