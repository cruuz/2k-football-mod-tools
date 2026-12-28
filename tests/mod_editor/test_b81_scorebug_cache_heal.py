"""A stray scorebug folder in the private source cache no longer blocks opening the retail disc.

Since beta 59 the scorebug art writers keep their files in <cache root>/<pinned retail SHA-256>/derived/scorebug
whatever disc they read. Before the retail disc was ever indexed that leaves a folder without cache.json, and the
index then refused the retail disc ("The cache folder contains unrecognized files ... Move that folder aside").
The Studio's disc open, the pack install and the project check index through ``sources.index_healing``: for the
pinned retail image only, such a folder is set aside for the index and its files are put back into the new entry.
With any other disc, an indexed entry or anything that is not exactly such a folder it only reads.

The unit tests stand in a small file for the retail image by patching the pinned size and SHA-256. The opt-in
end-to-end test runs the real panel preview and the real facade open of the retail XISO (NFL2K5_RETAIL_XISO, read
only) under a temporary HOME; it builds the ~6 GB game index, so it also needs NFL2K5_HEAL_E2E=1.
"""

from __future__ import annotations

import ast
import contextlib
import errno
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import nfl2k5_source_cache, platform_compat, sources  # noqa: E402
from mod_editor.core.errors import ValidationError  # noqa: E402

PREVIEW = {"preview_espn-broadcast-exact-v3.png": b"\x89PNG preview"}
# What the panel's Write (apply_in_place) and a build leave, recorded from the real writers on the retail XISO
# under an empty HOME (runsU/heal-real-writer-shapes.txt): the preview plus the retail scene, the art and its marker.
WRITE = {**PREVIEW, "score_bug_retail.scne": b"scene", "cache.json": b'{"generator_sha256": "x"}',
         "score_buga_modern.png": b"a", "shield_espn_modern.png": b"b", "digital_font_modern.png": b"c"}
# A build interrupted inside the writers also leaves their staging files (all three generations of names).
BUILD = {**WRITE, ".0123456789ab.tmp": b"t", ".reference-k2_9x.png": b"r", ".partial-4242-score_bug_retail.scne": b"p",
         "preview_espn.png": b"beta 59", "preview_reference_v7.png": b"beta 61"}
RETAIL_BYTES = b"stand-in for the pinned retail image"


def snapshot(root: Path) -> dict:
    """Every path below ``root`` with its kind, mode and bytes (or link target); ``root`` itself is followed."""
    rows = {}
    for path in sorted(Path(os.path.realpath(root)).rglob("*")):
        info = os.lstat(path)
        key = str(path.relative_to(os.path.realpath(root)))
        if path.is_symlink():
            rows[key] = ("link", os.readlink(path))
        elif path.is_dir():
            rows[key] = ("dir", info.st_mode)
        else:
            rows[key] = ("file", info.st_mode, path.read_bytes())
    return rows


def pinned() -> str:
    return nfl2k5_source_cache.SOURCE_SHA256


def make_stray(root: Path, files: dict, depth: int = 3) -> Path:
    levels = [root / pinned(), root / pinned() / "derived", root / pinned() / "derived" / "scorebug"][:depth]
    for level in levels:
        level.mkdir(parents=True, mode=0o700, exist_ok=True)
    for name, payload in files.items():
        (levels[-1] / name).write_bytes(payload)
    return root / pinned()


def publish_entry(root: Path) -> None:
    """What a successful index of the retail image leaves at the pinned name."""
    final = root / pinned()
    final.mkdir(mode=0o700)
    (final / "cache.json").write_text('{"schema": "test"}', encoding="utf-8")
    (final / "indexes").mkdir()


def asides(root: Path) -> list[Path]:
    return [p for p in Path(os.path.realpath(root)).iterdir() if ".scorebug-aside-" in p.name]


class _Cache:
    """The source cache's publish rule in miniature: an un-indexed folder at the pinned name is refused."""

    def __init__(self, root: Path, *, fail: BaseException | None = None, during=None) -> None:
        self.cache_root = root
        self.fail = fail
        self.during = during
        self.seen = None

    def index(self, source, progress=None):
        self.seen = snapshot(self.cache_root)
        if self.during is not None:
            self.during()
        if self.fail is not None:
            raise self.fail
        final = self.cache_root / pinned()
        if Path(source).read_bytes() != RETAIL_BYTES:
            return "another disc"                       # indexed under its own name
        if os.path.lexists(final) and not (final / "cache.json").is_file():
            raise ValidationError(f"The cache folder contains unrecognized files: {final}. "
                                  "Move that folder aside and open the disc again.")
        if not os.path.lexists(final):
            publish_entry(self.cache_root)
        return "retail entry"


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="scorebug-heal-")
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.root = self.top / "2k5-mod-studio"
        self.root.mkdir()
        (self.root / "project-stage").mkdir()          # neighbours that live in the real root
        (self.root / "publication-locks").mkdir()
        self.retail = self.top / "retail.xiso.iso"
        self.retail.write_bytes(RETAIL_BYTES)
        self.other = self.top / "other.xiso.iso"
        self.other.write_bytes(b"another, longer disc image entirely")
        self.same_size = self.top / "same-size.xiso.iso"
        self.same_size.write_bytes(b"X" * len(RETAIL_BYTES))
        for name, value in (("SOURCE_SIZE", len(RETAIL_BYTES)),
                            ("SOURCE_SHA256", hashlib.sha256(RETAIL_BYTES).hexdigest())):
            patcher = patch.object(nfl2k5_source_cache, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def heal(self, source=None, **cache):
        double = _Cache(self.root, **cache)
        return sources.index_healing(double, source or self.retail), double

    def assert_healed(self, files: dict) -> None:
        leaf = self.root / pinned() / "derived" / "scorebug"
        self.assertEqual({p.name: p.read_bytes() for p in leaf.iterdir()} if leaf.exists() else {}, files)
        self.assertEqual((self.root / pinned() / "cache.json").read_text(encoding="utf-8"), '{"schema": "test"}')
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         sorted([pinned(), "project-stage", "publication-locks"]))


class HealTests(_Base):
    def test_the_three_stray_shapes_are_set_aside_for_the_retail_index_and_put_back_into_the_entry(self) -> None:
        for label, files in (("preview", PREVIEW), ("write", WRITE), ("build", BUILD)):
            with self.subTest(label):
                final = make_stray(self.root, files)
                self.assertEqual(sorted(p.name for p in sources.stray_scorebug_files(final)), sorted(files))
                result, double = self.heal()
                self.assertEqual(result, "retail entry")
                self.assertNotIn(pinned(), double.seen)                   # the index saw a free name
                self.assert_healed(files)
                os.rename(final, self.top / f"done-{label}")              # clear the name for the next shape

    def test_the_writers_folder_chain_without_files_heals_at_every_depth_and_leaves_no_aside_folder(self) -> None:
        for depth in (1, 2, 3):
            with self.subTest(depth=depth):
                make_stray(self.root, {}, depth)
                self.heal()
                self.assertEqual(sorted(p.name for p in (self.root / pinned()).iterdir()), ["cache.json", "indexes"])
                self.assertEqual(asides(self.root), [])
                os.rename(self.root / pinned(), self.top / f"done-{depth}")

    def test_another_disc_is_a_pure_read(self) -> None:
        make_stray(self.root, WRITE)
        before = snapshot(self.root)
        writes = []

        def attempt(*args, **kwargs):
            writes.append(args)
            raise PermissionError(13, "recorded, not done")
        for disc in (self.other, self.same_size, self.top / "missing.iso"):
            with self.subTest(disc.name), \
                    patch.object(platform_compat, "publish_no_replace", side_effect=attempt), \
                    patch.object(os, "rmdir", side_effect=attempt), patch.object(os, "rename", side_effect=attempt):
                if disc.exists():
                    result, double = self.heal(disc)
                    self.assertEqual(result, "another disc")
                    self.assertEqual(double.seen, before)                 # not moved while it indexes
                else:
                    with self.assertRaises(FileNotFoundError):
                        self.heal(disc)
                self.assertEqual(snapshot(self.root), before)
                self.assertEqual(writes, [])                               # not even attempted

    def test_a_disc_of_another_size_is_never_read_in_full(self) -> None:
        make_stray(self.root, PREVIEW)
        with patch.object(sources, "sha256_file", side_effect=AssertionError("full read")):
            self.heal(self.other)

    def test_a_failed_index_puts_the_folder_back_unchanged(self) -> None:
        make_stray(self.root, WRITE)
        before = snapshot(self.root)
        for error in (ValidationError("index failed"), OSError(errno.ENOSPC, "No space left on device"),
                      KeyboardInterrupt()):
            with self.subTest(type(error).__name__):
                with self.assertRaises(type(error)):
                    self.heal(fail=error)
                self.assertEqual(snapshot(self.root), before)

    def test_anything_else_is_left_alone_byte_for_byte(self) -> None:
        def junction_at(target):
            real = platform_compat._is_link_or_reparse

            def fake(info):
                return real(info) or (os.path.samestat(info, os.lstat(target)) if os.path.lexists(target) else False)
            return patch.object(platform_compat, "_is_link_or_reparse", side_effect=fake)

        def indexed():
            publish_entry(self.root)
            make_stray(self.root, PREVIEW)                                   # an entry with its derived art
        cases = {
            "indexed entry": (indexed, None),
            "unknown file": (lambda: make_stray(self.root, {**PREVIEW, "notes.txt": b"mine"}), None),
            "unknown top entry": (lambda: (make_stray(self.root, PREVIEW),
                                           (self.root / pinned() / "originals").mkdir()), None),
            "another feature's derived folder": (lambda: (make_stray(self.root, PREVIEW),
                                                          (self.root / pinned() / "derived" / "stadium-texture-edits-v1")
                                                          .mkdir()), None),
            "folder inside scorebug": (lambda: (make_stray(self.root, PREVIEW),
                                                (self.root / pinned() / "derived" / "scorebug" / "preview_x.png")
                                                .mkdir()), None),
            "file link": (lambda: (make_stray(self.root, PREVIEW),
                                   os.symlink(self.retail,
                                              self.root / pinned() / "derived" / "scorebug" / "preview_x.png")), None),
            "derived as a link": (lambda: (make_stray(self.top / "elsewhere", PREVIEW),
                                           (self.root / pinned()).mkdir(),
                                           os.symlink(self.top / "elsewhere" / pinned() / "derived",
                                                      self.root / pinned() / "derived")), None),
            "pinned folder as a link": (lambda: (make_stray(self.top / "elsewhere", PREVIEW),
                                                 os.symlink(self.top / "elsewhere" / pinned(), self.root / pinned())),
                                        None),
            "junction (mocked) at scorebug": (lambda: make_stray(self.root, PREVIEW),
                                              lambda: junction_at(self.root / pinned() / "derived" / "scorebug")),
            "junction (mocked) at a file": (lambda: make_stray(self.root, PREVIEW),
                                            lambda: junction_at(self.root / pinned() / "derived" / "scorebug" /
                                                                "preview_espn-broadcast-exact-v3.png")),
            "empty root": (lambda: None, None),
        }
        for label, (build, mock) in cases.items():
            with self.subTest(label):
                self.setUp()
                build()
                before = snapshot(self.root)
                with (mock() if mock else contextlib.nullcontext()):
                    self.assertIsNone(sources.stray_scorebug_files(self.root / pinned()))
                    try:
                        _result, double = self.heal()
                    except ValidationError:
                        double = None                                       # the existing refusal speaks
                    if double is not None and double.seen is not None:
                        self.assertEqual(double.seen, before)               # not moved for the index either
                after = snapshot(self.root)
                if label == "empty root":                                   # only the index's own new entry
                    after = {k: v for k, v in after.items() if k.split(os.sep)[0] != pinned()}
                self.assertEqual(after, before)

    def test_a_name_already_in_the_entry_is_never_replaced_and_nothing_is_deleted(self) -> None:
        make_stray(self.root, WRITE)
        result, _double = self.heal()
        self.assertEqual(result, "retail entry")
        # A second heal-like merge with a duplicate name: set up a leftover and an entry file of the same name.
        leftover = self.root / f".{pinned()[:12]}.scorebug-aside-0000dead"
        (leftover / "derived" / "scorebug").mkdir(parents=True)
        (leftover / "derived" / "scorebug" / "preview_espn-broadcast-exact-v3.png").write_bytes(b"older copy")
        self.heal()                                                          # adopts leftovers after the index
        leaf = self.root / pinned() / "derived" / "scorebug"
        self.assertEqual((leaf / "preview_espn-broadcast-exact-v3.png").read_bytes(), PREVIEW[
            "preview_espn-broadcast-exact-v3.png"])
        self.assertEqual([p.name for p in (leftover / "derived" / "scorebug").iterdir()],
                         ["preview_espn-broadcast-exact-v3.png"])          # the duplicate stays, nothing deleted

    def test_a_rename_that_fails_leaves_the_folder_for_the_existing_refusal(self) -> None:
        make_stray(self.root, PREVIEW)
        before = snapshot(self.root)
        with patch.object(platform_compat, "publish_no_replace", side_effect=PermissionError(13, "in use")):
            with self.assertRaisesRegex(ValidationError, "unrecognized files"):
                self.heal()
        self.assertEqual(snapshot(self.root), before)


class ReviewFindingTests(_Base):
    """Fail-first tests for the review of 12/12 (items 1 to 5)."""

    def test_1_a_set_aside_folder_that_stopped_being_a_stray_folder_loses_nothing(self) -> None:
        make_stray(self.root, {}, 3)                                          # the writers' empty chain

        def something_else_lands_in_it():
            (aside,) = asides(self.root)
            (aside / "user-notes.txt").write_bytes(b"not ours")
        self.heal(during=something_else_lands_in_it)
        (aside,) = asides(self.root)
        self.assertTrue((aside / "derived" / "scorebug").is_dir())          # nothing removed from it
        self.assertEqual((aside / "user-notes.txt").read_bytes(), b"not ours")

    def test_2_the_cache_root_as_a_link_is_never_followed(self) -> None:
        real_root = self.top / "real-root-2"
        real_root.mkdir()
        make_stray(real_root, PREVIEW)
        link = self.top / "linked-root-2"
        os.symlink(real_root, link)
        self.root = link
        before = snapshot(real_root)
        with self.assertRaisesRegex(ValidationError, "unrecognized files"):
            self.heal()
        self.assertEqual(snapshot(real_root), before)
        self.assertEqual(asides(real_root), [])

    def test_3_one_and_two_level_chains_leave_no_aside_folder(self) -> None:
        for depth in (1, 2):
            with self.subTest(depth=depth):
                make_stray(self.root, {}, depth)
                self.heal()
                self.assertEqual(asides(self.root), [])
                os.rename(self.root / pinned(), self.top / f"done3-{depth}")

    def test_4_another_disc_does_not_move_the_folder_while_it_indexes(self) -> None:
        make_stray(self.root, PREVIEW)
        before = snapshot(self.root)
        _result, double = self.heal(self.other)
        self.assertEqual(double.seen, before)

    def test_5_a_name_taken_while_putting_back_joins_the_entry_instead_of_stranding(self) -> None:
        make_stray(self.root, PREVIEW)
        real = platform_compat.publish_no_replace

        def racing(src, dst, **kwargs):
            if kwargs.get("is_directory") and Path(dst).name == pinned() and ".scorebug-aside-" in Path(src).name:
                publish_entry(self.root)                        # another window's index published first
                raise FileExistsError(errno.EEXIST, "exists", str(dst))
            return real(src, dst, **kwargs)
        with patch.object(platform_compat, "publish_no_replace", side_effect=racing):
            with self.assertRaises(ValidationError):
                self.heal(fail=ValidationError("this window's index failed"))
        self.assert_healed(PREVIEW)


class ReviewV3FindingTests(_Base):
    """Fail-first tests for the re-review of v3 (12/13): the full-disc check runs seconds; Cancel during it."""

    def test_an_entry_published_by_another_window_during_the_disc_check_is_never_moved(self) -> None:
        make_stray(self.root, PREVIEW)
        real_hash = sources.sha256_file
        renames = []

        def hash_while_another_window_publishes(path, progress=None):
            os.rename(self.root / pinned(), self.top / "stray-moved-by-other-window")
            publish_entry(self.root)                                     # its index published the real entry
            return real_hash(path, progress)

        def record(*args, **kwargs):
            renames.append(args)
            raise PermissionError(13, "recorded")
        with patch.object(sources, "sha256_file", side_effect=hash_while_another_window_publishes):
            with patch.object(platform_compat, "publish_no_replace", side_effect=record):
                result, _double = self.heal()
        self.assertEqual(renames, [])                                         # the entry was never renamed
        self.assertEqual(result, "retail entry")
        self.assertEqual(sorted(p.name for p in (self.root / pinned()).iterdir()), ["cache.json", "indexes"])
        self.assertEqual(asides(self.root), [])

    def test_cancel_during_the_disc_check_propagates_without_indexing_or_moving(self) -> None:
        make_stray(self.root, WRITE)
        before = snapshot(self.root)

        class BuildCancelled(Exception):                                     # the name is what counts (build_steps)
            pass

        def cancel(*_row):
            raise BuildCancelled("Cancelled")
        double = _Cache(self.root)
        with self.assertRaises(BuildCancelled):
            sources.index_healing(double, self.retail, cancel)
        self.assertIsNone(double.seen)                                        # index() was not called
        self.assertEqual(snapshot(self.root), before)

    def test_the_real_build_cancelled_also_propagates(self) -> None:
        from mod_editor.core.nfl2k5_project_fit import BuildCancelled
        make_stray(self.root, PREVIEW)
        double = _Cache(self.root)

        def cancel(*_row):
            raise BuildCancelled()
        with self.assertRaises(BuildCancelled):
            sources.index_healing(double, self.retail, cancel)
        self.assertIsNone(double.seen)


class CrashRecoveryTests(_Base):
    def test_a_folder_left_aside_by_a_crash_is_adopted_at_the_next_retail_open(self) -> None:
        leftover = self.root / f".{pinned()[:12]}.scorebug-aside-0badf00d"
        (leftover / "derived" / "scorebug").mkdir(parents=True)
        for name, payload in WRITE.items():
            (leftover / "derived" / "scorebug" / name).write_bytes(payload)
        result, double = self.heal()
        self.assertEqual(result, "retail entry")
        self.assert_healed(WRITE)

    def test_a_leftover_that_is_not_exactly_ours_stays_untouched(self) -> None:
        leftover = self.root / f".{pinned()[:12]}.scorebug-aside-0badf00d"
        (leftover / "derived" / "scorebug").mkdir(parents=True)
        (leftover / "derived" / "scorebug" / "mine.txt").write_bytes(b"?")
        before = snapshot(leftover)
        self.heal()
        self.assertEqual(snapshot(leftover), before)


class IdentityTests(_Base):
    def test_only_the_pinned_image_qualifies(self) -> None:
        self.assertTrue(sources._is_pinned_retail(self.retail, None))
        self.assertFalse(sources._is_pinned_retail(self.same_size, None))
        self.assertFalse(sources._is_pinned_retail(self.other, None))
        self.assertFalse(sources._is_pinned_retail(self.top, None))
        self.assertFalse(sources._is_pinned_retail(self.top / "missing.iso", None))
        seen = []
        sources._is_pinned_retail(self.retail, lambda *row: seen.append(row))
        self.assertEqual(seen[-1], ("Checking your game file", len(RETAIL_BYTES), len(RETAIL_BYTES)))


class CallerTests(_Base):
    def test_the_studio_open_heals_and_keeps_the_disk_full_message(self) -> None:
        from mod_editor.studio.facade import Nfl2k5StudioFacade
        make_stray(self.root, PREVIEW)
        before = snapshot(self.root)
        facade = Nfl2k5StudioFacade(source_cache=_Cache(self.root, fail=OSError(errno.ENOSPC, "No space left")),
                                    xemu_command=())
        with self.assertRaisesRegex(ValidationError, "Not enough free space"):
            facade.load_source(self.retail, lambda *args: None)
        self.assertEqual(snapshot(self.root), before)

        class Stop(Exception):
            pass
        facade = Nfl2k5StudioFacade(source_cache=_Cache(self.root), xemu_command=(),
                                    universal_index_factory=lambda cache: (_ for _ in ()).throw(Stop()))
        with self.assertRaises(Stop):
            facade.load_source(self.retail, lambda *args: None)              # stop right after the index
        self.assert_healed(PREVIEW)

    def test_the_pack_install_heals(self) -> None:
        from mod_editor.core import mod_build, modpack_sources, nfl2k5_keep_redskins
        from mod_editor.core.nfl2k5_build_service import Nfl2k5BuildService
        make_stray(self.root, WRITE)

        class Stop(Exception):
            pass
        root = self.root
        with patch.object(Nfl2k5BuildService, "preflight_project", return_value={"edits": [{"asset": 1}]}), \
                patch.object(mod_build, "preflight_project_options"), \
                patch.object(mod_build, "preflight_board_source"), \
                patch.object(nfl2k5_keep_redskins, "plan_edit_filter", return_value=None), \
                patch.object(nfl2k5_source_cache, "Nfl2k5SourceCache", lambda *a: _Cache(root)), \
                patch.object(mod_build, "build", side_effect=Stop()):
            with self.assertRaises(Stop):
                modpack_sources.build_project(SimpleNamespace(source=str(self.retail), hires_pack=False), self.top / "p.2k5mod", None)
        self.assert_healed(WRITE)

    def test_every_user_reachable_index_call_goes_through_the_heal(self) -> None:
        # nfl2k5_project_check.doctor reaches its index only deep inside a kit compile; checked by its source here.
        for module, function in (("mod_editor/studio/facade.py", "load_source"),
                                 ("mod_editor/core/modpack_sources.py", "_build_project"),
                                 ("mod_editor/core/nfl2k5_project_check.py", "doctor")):
            tree = ast.parse((ROOT / module).read_text(encoding="utf-8"))
            body = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == function)
            calls = [node for node in ast.walk(body) if isinstance(node, ast.Call)]
            names = [getattr(c.func, "attr", getattr(c.func, "id", "")) for c in calls]
            with self.subTest(module):
                self.assertIn("index_healing", names)
                self.assertFalse([c for c in calls if getattr(c.func, "attr", "") == "index"
                                  and "SourceCache" in ast.unparse(c.func.value)], "a direct index() call")
                self.assertFalse([c for c in calls if getattr(c.func, "attr", "") == "index"
                                  and "source_cache" in ast.unparse(c.func.value)], "a direct index() call")


@unittest.skipUnless(os.environ.get("NFL2K5_HEAL_E2E") == "1" and os.environ.get("NFL2K5_RETAIL_XISO"),
                     "opt in with NFL2K5_HEAL_E2E=1 and NFL2K5_RETAIL_XISO (builds the ~6 GB game index)")
class EndToEndTests(unittest.TestCase):
    def test_a_preview_on_another_disc_then_opening_the_retail_disc(self) -> None:
        from PyQt5.QtWidgets import QApplication
        from mod_editor.gui.presentation_panel_qt import PresentationPanel
        from mod_editor.studio.facade import Nfl2k5StudioFacade
        retail = Path(os.environ["NFL2K5_RETAIL_XISO"])
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory(prefix="scorebug-heal-e2e-") as folder, \
                patch.dict(os.environ, {"HOME": folder, "USERPROFILE": folder, "LOCALAPPDATA": folder}):
            root = nfl2k5_source_cache.default_cache_root()
            self.assertIn(Path(folder).resolve(), root.resolve().parents)
            # 1. The panel draws its preview while another disc is the open one (the defect's first half).
            panel = PresentationPanel(None)
            panel.apply_state(retail, "retail")
            app.processEvents()
            stray = sources.stray_scorebug_files(root / pinned())
            self.assertTrue(stray, "the unchanged panel preview should leave the stray folder")
            names = {p.name: p.read_bytes() for p in stray}
            panel.deleteLater()
            # 2. The real facade opens the retail image.
            facade = Nfl2k5StudioFacade(xemu_command=())
            facade.load_source(retail, lambda *args: None)
            self.assertEqual(facade.source_sha256, pinned())
            entry = root / pinned()
            self.assertTrue((entry / "cache.json").is_file())
            leaf = entry / "derived" / "scorebug"
            for name, payload in names.items():
                self.assertEqual((leaf / name).read_bytes(), payload)
            self.assertFalse(asides(root))


if __name__ == "__main__":
    unittest.main()
