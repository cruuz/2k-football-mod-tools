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
import struct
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


    @unittest.skipUnless(V09_XBE, "the released v0.9 default.xbe fixture (NFL2K5_V09_RELEASED_XBE) is required")
    def test_the_released_shortcut_gives_the_same_bytes_as_the_full_check_and_is_fast(self):
        """Round 2 (B): the update proves by hash that its first step's input is the released executable, so the Auto Save is
        judged on its own bytes (0.1 s) instead of the companion check (about 100 s, twice an update). Same result bytes."""
        import time
        from mod_editor.core import nfl2k5_franchise_autosave as autosave

        original = V09_XBE.read_bytes()
        started = time.process_time()                      # CPU seconds: a loaded battery worker stretches wall time
        quick, receipt = autosave.upgrade_notices(original, released_previous=True)
        quick_seconds = time.process_time() - started
        self.assertEqual(receipt["status"], "notices_current")
        self.assertLess(quick_seconds, 20)                 # the full check measured 100+ s on this machine
        started = time.monotonic()
        full, _receipt = autosave.upgrade_notices(original)
        print(f"auto save notices: released shortcut {quick_seconds:.2f} s, full check {time.monotonic() - started:.1f} s")
        self.assertEqual(quick, full)
        # the shortcut is only a shortcut: an Auto Save that is not exactly the earlier revision takes the full check
        damaged = bytearray(original)
        owned = autosave.allocations(original)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        damaged[XbeImage(original).offset(owned["code"]["va"], 64) + 20] ^= 0x01
        self.assertFalse(autosave._structurally_previous(bytes(damaged)))
        with self.assertRaises(ValueError):
            autosave.upgrade_notices(bytes(damaged), released_previous=True)


def _released_xbes():
    """(name, path) of the released executables whose draft clock is the earlier (pre-I28) cave."""
    rows = []
    for name, variable in (("released v0.9", "NFL2K5_V09_RELEASED_XBE"), ("released v0.8", "NFL2K5_V08_XBE"),
                           ("v0.9 RC", "NFL2K5_V09_XBE")):
        path = os.environ.get(variable)
        if path and Path(path).is_file():
            rows.append((name, Path(path)))
    return rows


@unittest.skipUnless(_released_xbes(), "a released executable (NFL2K5_V09_RELEASED_XBE, NFL2K5_V08_XBE) is required")
class DraftClockEarlierRevisionTests(unittest.TestCase):
    """The released draft clock reads "previous" (never foreign) and the update brings it to the I28 cave in place: I28
    changed only the cave's draw handler (HUD camera call, z 20 -> 1, y 456 -> 430, pill), so the allocation, its hooks and
    its ``draw`` entry are the same."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_draft_clock as clock
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.clock, cls.XbeImage = clock, XbeImage

    def test_the_earlier_cave_has_the_same_size_and_draw_entry_so_the_hooks_do_not_move(self):
        clock = self.clock
        for code_va in (0x14F0E60, 0x14F0AA0):
            previous, current = clock.code_for(code_va, previous=True), clock.code_for(code_va)
            self.assertNotEqual(previous, current)
            self.assertEqual(len(previous), clock.CODE_SIZE)
            self.assertEqual(len(current), clock.CODE_SIZE)
            self.assertEqual(clock._build(code_va, previous=True)[1]["draw"], clock._build(code_va)[1]["draw"])
            self.assertEqual(clock.draw_entry(code_va), code_va + clock._build(code_va, previous=True)[1]["draw"])

    def test_every_released_executable_reads_previous_and_upgrades_in_place_changing_nothing_else(self):
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_bump_strength import _sections

        clock = self.clock
        for name, path in _released_xbes():
            with self.subTest(name):
                before = path.read_bytes()
                self.assertEqual(clock.status(before), "previous")
                owned = clock.allocation(before)
                self.assertEqual(self.XbeImage(before).read(owned["va"], clock.CODE_SIZE),
                                 clock.code_for(owned["va"], previous=True))
                after, receipt = clock.apply(before)
                self.assertEqual((receipt["status"], receipt["upgraded_from"], receipt["file_growth"]),
                                 ("applied", "previous", 0))
                self.assertEqual(clock.status(after), "applied")
                self.assertEqual(self.XbeImage(after).read(owned["va"], clock.CODE_SIZE), clock.code_for(owned["va"]))
                allowed = [(owned["raw"], owned["raw"] + clock.CODE_SIZE),
                           (space.SCALE_DIRECTORY, space.SCALE_DIRECTORY + space.PAGE),
                           (space.DIRECTORY, space.LIB_COPY),
                           (space.META_START, space.META_START + 56 * space.SCALE_COUNT)]
                allowed += [(sec.header_offset + 36, sec.header_offset + 56) for sec in _sections(before)]
                self.assertEqual(len(after), len(before))
                self.assertEqual([i for i, (a, b) in enumerate(zip(before, after)) if a != b
                                  and not any(lo <= i < hi for lo, hi in allowed)], [])
                for _label, va, _old, new in clock.sites(owned["va"]):          # the hooks are exactly as released
                    self.assertEqual(self.XbeImage(after).read(va, len(new)), new)
                self.assertEqual(clock.apply(after), (after, clock.apply(after)[1]))
                self.assertEqual(clock.apply(after)[1]["status"], "already_applied")

    def test_the_i28_and_12_10_caves_read_previous_and_upgrade_in_place(self):
        """Integration round 3 (witness 12/10, draft clock 7): I28's line ran under retail's board glyphs; the 12/09
        candidate and any build with the I28 cave read "previous" and upgrade in place (only the line's x, y and text).
        Rewitness 12/11 (B1): the 12/10 candidate's line ("r3", on the clock's row) still drew with the menu selector,
        whose L / R arrows covered the long CPU line; it reads "previous" too and upgrades to the line without them."""
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
        clock = self.clock
        name, path = _released_xbes()[0]
        current, _ = clock.apply(path.read_bytes())
        owned = clock.allocation(current)
        for era in ("i28", "r3"):
            with self.subTest(era):
                earlier = clock.code_for(owned["va"], previous=era)
                self.assertEqual(len(earlier), clock.CODE_SIZE)
                self.assertEqual(clock._build(owned["va"], previous=era)[1]["draw"], clock._build(owned["va"])[1]["draw"])
                diff = [i for i, (a, b) in enumerate(zip(earlier, clock.code_for(owned["va"]))) if a != b]
                self.assertTrue(diff)
                # the earlier cave as a build installed it (the allocator records its code), as on that candidate
                old, _ = space.install_code(current, clock.OWNER, earlier, previous=clock.code_for(owned["va"]))
                old = bytearray(old)
                for sec in _sections(old):
                    old[sec.header_offset + 36:sec.header_offset + 56] = section_digest(old, sec)
                old = bytes(old)
                self.assertEqual(clock.status(old), "previous")
                after, receipt = mod_build._draft_clock_upgrade(old)
                self.assertEqual((receipt["upgraded_from"], clock.status(after)), (era, "applied"))
                self.assertEqual(after, current)
                self.assertEqual(space.status(after), "applied")

    def test_a_damaged_earlier_cave_or_hook_is_still_foreign(self):
        clock = self.clock
        name, path = _released_xbes()[0]
        before = path.read_bytes()
        owned = clock.allocation(before)
        image = self.XbeImage(before)
        for label, at in (("inside the cave", owned["va"] + 40),
                          ("the draw handler", owned["va"] + clock._build(owned["va"], previous=True)[1]["draw"] + 12),
                          ("the step hook", clock.HOOK[1] + 2),
                          ("the draw slot", clock.DRAW_SLOT[1])):
            with self.subTest(label):
                broken = bytearray(before)
                broken[image.offset(at, 1)] ^= 0x01
                self.assertEqual(clock.status(bytes(broken)), "foreign")
                with self.assertRaises(clock.DraftClockError):
                    clock.apply(bytes(broken))

    def test_the_update_step_upgrades_in_place_and_leaves_other_executables_alone(self):
        from unittest import mock
        from mod_editor.core import mod_build

        name, path = _released_xbes()[0]
        original = path.read_bytes()
        expected, upgrade = mod_build._draft_clock_upgrade(original)
        self.assertEqual(upgrade["upgraded_from"], "previous")
        self.assertEqual(self.clock.status(expected), "applied")
        self.assertEqual(mod_build._draft_clock_upgrade(expected), (expected, None))
        held, writes = {"xbe": original}, []
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda _target: held["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes",
                                  side_effect=lambda _target, data: (writes.append(len(data)), held.update(xbe=data))):
            mod_build._apply_draft_clock_upgrade_in_place(Path("target.iso"), receipt, lambda *_: None)
            mod_build._apply_draft_clock_upgrade_in_place(Path("target.iso"), receipt, lambda *_: None)
        self.assertEqual((held["xbe"], len(writes)), (expected, 1))
        self.assertEqual(receipt["result"], {"franchise_draft_clock": "applied"})
        self.assertIn("draft_clock_upgrade", mod_build.build_steps.STEP_LABELS)

    @unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
    def test_retail_still_installs_the_current_cave_and_reads_retail_first(self):
        clock = self.clock
        retail = RETAIL_XBE.read_bytes()
        self.assertEqual(clock.status(retail), "retail")
        patched, receipt = clock.apply(retail)
        self.assertEqual((clock.status(patched), receipt["status"]), ("applied", "applied"))
        self.assertNotIn("upgraded_from", receipt)


class UpdateTextFitStepTests(unittest.TestCase):
    """Round 2 (A): the v0.9 update brings the clipped-text fixes too (the executable half and the five pack 0 sites)."""

    def test_the_pack_step_fits_a_moved_disc_in_place_and_the_check_after_the_compaction_notices_a_loss(self):
        from tests.mod_editor.test_nfl2k5_xbe_space import image_with_xbe_and_pack0
        from mod_editor.core import mod_build, nfl2k5_throw_tuning as tt

        for shift in (0, 0x6800):
            with self.subTest(shift=shift), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "disc.iso"
                before = image_with_xbe_and_pack0(bytes(4096), shift)
                path.write_bytes(before)
                receipt = {"steps": [], "result": {}}
                mod_build._apply_text_fit_pack_in_place(path, receipt, lambda *_: None)
                self.assertEqual(receipt["result"], {"text_fit_pack": "applied"})
                self.assertEqual(len(receipt["steps"][0]["written"]), 5)
                after = path.read_bytes()
                changed = _changed(before, after)
                descriptor = os.open(path, os.O_RDONLY)
                try:
                    entries, _ = tt._xdvdfs_module().parse_xdvdfs(descriptor, len(after))
                    entry = entries[fit.PACK0]
                    read = lambda _pack, offset, size: platform_compat.pread(descriptor, size, entry.byte_offset + offset)
                    allowed = [(entry.byte_offset + lo, entry.byte_offset + hi) for lo, hi in _site_ranges(read, entry.size)]
                finally:
                    os.close(descriptor)
                self.assertTrue(changed)
                self.assertTrue(all(any(lo <= i < hi for lo, hi in allowed) for i in changed))
                self.assertEqual(after[-2048:][:8], b"KEEPTHIS")
                mod_build._verify_text_fit_pack(path, receipt)
                again = {"steps": [], "result": {}}
                mod_build._apply_text_fit_pack_in_place(path, again, lambda *_: None)
                self.assertEqual(again["steps"][0]["written"], [])
                self.assertEqual(path.read_bytes(), after)
                path.write_bytes(before)                                  # a later writer put the unfitted text back
                with self.assertRaises(ValueError) as lost:
                    mod_build._verify_text_fit_pack(path, receipt)
                self.assertIn("did not survive", str(lost.exception))

    @unittest.skipUnless(V09_XBE, "the released v0.9 default.xbe fixture (NFL2K5_V09_RELEASED_XBE) is required")
    def test_the_executable_step_fits_the_released_v09_and_is_a_no_op_after(self):
        from unittest import mock
        from mod_editor.core import mod_build

        original = V09_XBE.read_bytes()
        self.assertEqual(fit.status(original), "retail")
        expected, upgrade = mod_build._text_fit_upgrade(original)
        self.assertEqual(fit.status(expected), "applied")
        self.assertEqual(len(expected), len(original))
        self.assertEqual(mod_build._text_fit_upgrade(expected), (expected, None))
        held, writes = {"xbe": original}, []
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda _target: held["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes",
                                  side_effect=lambda _target, data: (writes.append(len(data)), held.update(xbe=data))):
            mod_build._apply_text_fit_xbe_in_place(Path("target.iso"), receipt, lambda *_: None)
            mod_build._apply_text_fit_xbe_in_place(Path("target.iso"), receipt, lambda *_: None)
        self.assertEqual((held["xbe"], len(writes)), (expected, 1))
        self.assertEqual(receipt["result"], {"text_fit_xbe": "applied"})


def _standin(directory: str, body: bytes = b"", *, size: int | None = None) -> tuple[int, dict]:
    """A pack 0 stand-in file (``body``, or ``size`` bytes of zeros) opened read-write, with its disc file-table row."""
    handle, path = tempfile.mkstemp(prefix="pack0-", dir=directory)
    os.close(handle)
    descriptor = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    if body:
        platform_compat.pwrite(descriptor, body, 0)
    if size is not None:
        os.ftruncate(descriptor, size)
    return descriptor, {fit.PACK0: SimpleNamespace(byte_offset=0, size=os.fstat(descriptor).st_size)}


def _refuse_writes(*_args):
    raise AssertionError("this call must not write")


def _read_all(descriptor: int) -> bytes:
    return platform_compat.pread(descriptor, os.fstat(descriptor).st_size, 0)


def _changed(before: bytes, after: bytes) -> list[int]:
    """Offsets of every differing byte (whole-pack diff, chunk by chunk so a 194 MB pack stays cheap)."""
    assert len(before) == len(after)
    out, step = [], 1 << 22
    for at in range(0, len(before), step):
        if before[at:at + step] != after[at:at + step]:
            out += [at + i for i, (a, b) in enumerate(zip(before[at:at + step], after[at:at + step])) if a != b]
    return out


def _site_ranges(read, size):
    """The byte ranges of the five sites as the module places them on this pack."""
    sites, scenes = fit._placed(read, size)
    return ([(offset, offset + allocation) for _l, offset, allocation, *_ in sites]
            + [(width_at, width_at + 4) for _l, _r, width_at in scenes])


class PackTextFitLayoutTests(unittest.TestCase):
    """The pack 0 text fit finds its five sites through the pack's own archive table, so a modded disc is fitted too; it
    refuses only when a site cannot be found or its text is neither retail's nor already fitted."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.opened = []
        self.addCleanup(lambda: [os.close(fd) for fd in self.opened])

    def pack(self, body=b"", size=None):
        descriptor, entries = _standin(self.directory.name, body, size=size)
        self.opened.append(descriptor)
        return descriptor, entries

    def test_the_retail_size_constant_is_the_disc_identitys(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        self.assertEqual(fit.RETAIL_PACK0_SIZE, identity.RETAIL_PACK0_SIZE)

    def test_a_disc_without_pack_0_is_still_refused(self):
        descriptor, _entries = self.pack(size=1 << 20)
        with self.assertRaises(fit.TextFitError) as refused:
            fit.disc_status(descriptor, {})
        self.assertIn("no vc_53450030/0", str(refused.exception))
        with self.assertRaises(fit.TextFitError):
            fit.apply_disc(descriptor, {}, _refuse_writes)

    def test_a_retail_size_pack_without_a_table_uses_retails_offsets_and_fails_closed(self):
        descriptor, entries = self.pack(size=fit.RETAIL_PACK0_SIZE)      # retail's size, none of retail's text
        self.assertEqual(fit.disc_status(descriptor, entries), "foreign")
        with self.assertRaises(fit.TextFitError) as refused:
            fit.apply_disc(descriptor, entries, _refuse_writes)
        self.assertIn("refusing", str(refused.exception))

    def test_a_pack_that_is_not_the_games_archive_is_refused(self):
        descriptor, entries = self.pack(size=1 << 20)                    # no table and not retail's size
        with self.assertRaises(fit.TextFitError) as refused:
            fit.apply_disc(descriptor, entries, _refuse_writes)
        self.assertIn("game's archive table", str(refused.exception))

    def test_an_archive_with_neither_entry_is_not_a_game_disc_and_is_left_alone_with_its_reason(self):
        body = bytearray(1 << 20)
        struct.pack_into("<III", body, 0, 1, 0, 1)
        struct.pack_into("<I", body, 12, len(body) // 0x800)
        struct.pack_into("<3I", body, fit.OUTER_FIXED, 0x12345678, 0x1000, 0x40)
        descriptor, entries = self.pack(bytes(body))
        self.assertEqual(fit.disc_status(descriptor, entries), "absent")
        receipt = fit.apply_disc(descriptor, entries, _refuse_writes)
        self.assertEqual((receipt["before"], receipt["after"], receipt["written"]), ("absent", "absent", []))
        self.assertIn("neither the text entry", receipt["skipped"])

    def test_one_entry_without_the_other_or_a_wrong_sized_or_repeated_entry_is_refused(self):
        from tests.mod_editor.test_nfl2k5_xbe_space import retail_text_pack0
        good = retail_text_pack0()
        rows = fit.OUTER_FIXED
        cases = {}
        one = bytearray(good)
        struct.pack_into("<I", one, 0, 1)                                 # only the first row (the scene entry)
        cases["only one of the two entries"] = bytes(one)
        wrong = bytearray(good)
        struct.pack_into("<I", wrong, rows + 12 + 4, fit.TEXT_ENTRY[1] + 0x800)   # the text entry's size
        cases["a wrong sized entry"] = bytes(wrong)
        twice = bytearray(good)
        struct.pack_into("<I", twice, 0, 3)
        struct.pack_into("<3I", twice, rows + 24, *struct.unpack_from("<3I", good, rows + 12))
        cases["an entry that appears twice"] = bytes(twice)
        outside = bytearray(good)
        struct.pack_into("<I", outside, rows + 12 + 8, (len(good) // 0x800))       # the text entry starts at the pack's end
        cases["an entry outside the pack"] = bytes(outside)
        for label, body in cases.items():
            with self.subTest(label):
                descriptor, entries = self.pack(body)
                with self.assertRaises(fit.TextFitError):
                    fit.apply_disc(descriptor, entries, _refuse_writes)

    def test_a_moved_layout_is_fitted_where_the_archive_puts_it_and_nothing_else_changes(self):
        from tests.mod_editor.test_nfl2k5_xbe_space import retail_text_pack0
        for shift in (0, 0x800, 0x6000, 0x6800):                          # retail, and as far as v0.8/v0.9/the previews move it
            with self.subTest(shift=shift):
                before = retail_text_pack0(shift)
                descriptor, entries = self.pack(before)
                read, size = fit._pack_reader(descriptor, entries[fit.PACK0])
                self.assertEqual(fit.disc_status(descriptor, entries), "retail")
                allowed = _site_ranges(read, size)
                self.assertEqual(allowed[0][0], fit.PACK0_SITES[0][1] + shift)
                receipt = fit.apply_disc(descriptor, entries, platform_compat.pwrite)
                self.assertEqual((receipt["before"], receipt["after"]), ("retail", "applied"))
                self.assertEqual(len(receipt["written"]), 5)
                after = _read_all(descriptor)
                changed = _changed(before, after)
                self.assertTrue(changed)
                self.assertTrue(all(any(lo <= i < hi for lo, hi in allowed) for i in changed))
                self.assertEqual(fit.disc_status(descriptor, entries), "applied")
                again = fit.apply_disc(descriptor, entries, _refuse_writes)
                self.assertEqual((again["written"], again["changed_bytes"]), ([], 0))
                self.assertEqual(_read_all(descriptor), after)

    def test_damaged_text_at_a_located_site_fails_closed_in_a_moved_pack(self):
        from tests.mod_editor.test_nfl2k5_xbe_space import retail_text_pack0
        before = bytearray(retail_text_pack0(0x6800))
        descriptor, entries = self.pack(bytes(before))
        read, size = fit._pack_reader(descriptor, entries[fit.PACK0])
        sites, scenes = fit._placed(read, size)
        for label, offset, *_ in sites:
            with self.subTest(label):
                broken = bytearray(before)
                broken[offset + 4] ^= 0x01
                other, other_entries = self.pack(bytes(broken))
                self.assertEqual(fit.disc_status(other, other_entries), "foreign")
                with self.assertRaises(fit.TextFitError):
                    fit.apply_disc(other, other_entries, _refuse_writes)
        broken = bytearray(before)
        struct.pack_into("<f", broken, scenes[0][2], 200.0)
        other, other_entries = self.pack(bytes(broken))
        with self.assertRaises(fit.TextFitError):
            fit.apply_disc(other, other_entries, _refuse_writes)


def _extract_pack0(path: str, destination: str) -> tuple[int, dict]:
    """Copy a real disc's pack 0 (``vc_53450030/0``) to a scratch file and open it read-write: the module's own reader and
    writer then run on the real pack's bytes without a disc copy."""
    import nfl_uniform_color_xiso_direct_patch as xc

    source = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        entries, _directory = xc.parse_xdvdfs(source, os.fstat(source).st_size)
        entry = entries[fit.PACK0]
        target = os.open(destination, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))
        done, step = 0, 1 << 24
        while done < int(entry.size):
            chunk = platform_compat.pread(source, min(step, int(entry.size) - done), int(entry.byte_offset) + done)
            platform_compat.pwrite(target, chunk, done)
            done += len(chunk)
        return target, {fit.PACK0: SimpleNamespace(byte_offset=0, size=int(entry.size))}
    finally:
        os.close(source)


REAL_DISCS = (
    ("retail", "NFL2K5_RETAIL_XISO"),
    ("released v0.8", "NFL2K5_V08_XISO"),
    ("released v0.9", "NFL2K5_V09_XISO"),
    ("beta 81 preview 9ae8a19c9", "NFL2K5_B81_PREVIEW_DISC"),
    ("the Studio's v0.9 update output", "NFL2K5_V09_UPDATED_DISC"),
    ("beta 81 reviewed test disc", "NFL2K5_B81_REVIEWED_TEST_DISC"),
)


class RealDiscPackFitTests(unittest.TestCase):
    """The fit on the real discs' real pack 0 (read from the disc into a scratch file): every one ends with all five sites
    fitted and no other byte of the pack changed (whole-pack diff); a second pass changes nothing."""

    def test_every_real_disc_ends_with_the_five_sites_fitted_and_nothing_else_changed(self):
        import nfl_uniform_color_xiso_direct_patch as xc

        seen = []
        for name, variable in REAL_DISCS:
            path = os.environ.get(variable)
            if not path or not Path(path).is_file():
                continue
            seen.append(name)
            updated = variable == "NFL2K5_V09_UPDATED_DISC"                         # the update writes the text fixes itself
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                disc = os.open(path, os.O_RDONLY)
                try:
                    entries, _directory = xc.parse_xdvdfs(disc, os.fstat(disc).st_size)
                    self.assertIn(fit.PACK0, entries)
                    self.assertEqual(fit.disc_status(disc, entries), "applied" if updated else "retail")     # read in place
                finally:
                    os.close(disc)
                descriptor, scratch = _extract_pack0(path, str(Path(directory) / "pack0.bin"))
                try:
                    before = _read_all(descriptor)
                    if updated:
                        read, size = fit._pack_reader(descriptor, scratch[fit.PACK0])
                        self.assertEqual({k: len(v) for k, v in fit.disc_states(read, size).items()}, {"applied": 5})
                        again = fit.apply_disc(descriptor, scratch, _refuse_writes)
                        self.assertEqual((again["written"], again["changed_bytes"]), ([], 0))
                        continue
                    read, size = fit._pack_reader(descriptor, scratch[fit.PACK0])
                    allowed = _site_ranges(read, size)
                    self.assertEqual(len(allowed), 5)
                    receipt = fit.apply_disc(descriptor, scratch, platform_compat.pwrite)
                    self.assertEqual((receipt["before"], receipt["after"], len(receipt["written"])), ("retail", "applied", 5))
                    after = _read_all(descriptor)
                    changed = _changed(before, after)
                    self.assertTrue(changed)
                    self.assertTrue(all(any(lo <= i < hi for lo, hi in allowed) for i in changed),
                                    "a byte outside the five sites changed")
                    self.assertEqual(fit.disc_status(descriptor, scratch), "applied")
                    states = fit.disc_states(read, size)
                    self.assertEqual(sorted(states), ["applied"])
                    self.assertEqual(len(states["applied"]), 5)
                    again = fit.apply_disc(descriptor, scratch, _refuse_writes)
                    self.assertEqual((again["written"], again["changed_bytes"]), ([], 0))
                    self.assertEqual(_read_all(descriptor), after)
                finally:
                    os.close(descriptor)
        if not seen:
            self.skipTest("no real disc image is present (NFL2K5_RETAIL_XISO, NFL2K5_V09_XISO, ...)")


if __name__ == "__main__":
    unittest.main()
