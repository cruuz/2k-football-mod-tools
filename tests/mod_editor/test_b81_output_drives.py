"""Beta 81: a disc can be made on a drive without file permissions, and a drive that cannot take it says so first.

exFAT, FAT and most NTFS mounts on Linux show one fixed mode for every file and may refuse ``chmod``. The project build
stopped there after everything before it had already run ("could not be pinned safely in private staging"). A drive that
cannot hold one file as large as the disc, or cannot name it in one step, was noticed only at the very end.

``NFL2K5_TEST_OUTPUT_DRIVE`` names a folder on a real drive of that kind to run the same build there. On a hosted macOS
computer the test makes a small exFAT image itself, on a hosted Windows computer a small FAT32 and a small exFAT one.
Windows is only asked which file system the drive has; nothing is written there first.
"""
import errno
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).resolve().parent)]

from mod_editor.core import image_use, mod_build, nfl2k5_build_service as service, platform_compat
from mod_editor.core.errors import ValidationError
import test_nfl2k5_build_service as build_fixtures

SMALL = 4 * 1024 * 1024
POSIX = unittest.skipIf(platform_compat.IS_WINDOWS, "the drive rules of Linux and macOS")


def _refuse(*_args, **_kwargs):
    raise OSError(errno.EPERM, "Operation not permitted")


class _DriveWithoutModes:
    """Every new file shows 0o777 and chmod is refused, as on an exFAT drive under Linux."""

    def __enter__(self):
        real_open, self.patches = os.open, []

        def opened(path, flags, mode=0o777, **kwargs):
            descriptor = real_open(path, flags, mode, **kwargs)
            if flags & os.O_CREAT:
                real_fchmod(descriptor, 0o777)
            return descriptor

        real_fchmod = os.fchmod
        for name, value in (("open", opened), ("fchmod", _refuse), ("chmod", _refuse)):
            patcher = patch.object(os, name, value)
            patcher.start()
            self.patches.append(patcher)
        return self

    def __exit__(self, *_error):
        for patcher in reversed(self.patches):
            patcher.stop()


def _build(folder):
    """The project build with the stand-in builder and a small disc; returns the finished file."""
    with tempfile.TemporaryDirectory() as private, patch.object(build_fixtures, "SOURCE_SIZE", SMALL):
        fixture = build_fixtures.SyntheticFixture(Path(private))
        output = Path(folder) / "made.iso"
        service.Nfl2k5BuildService(runner=build_fixtures.FakeBackendRunner()).build(
            fixture.cache, fixture.project, output)
        return output


class OutputDriveTests(unittest.TestCase):
    @POSIX
    def test_the_project_build_finishes_on_a_drive_without_permissions(self):
        with tempfile.TemporaryDirectory() as folder, _DriveWithoutModes():
            output = _build(folder)
            self.assertEqual(output.stat().st_size, SMALL)
            self.assertEqual([entry.name for entry in Path(folder).iterdir()], ["made.iso"])

    @POSIX
    def test_a_changed_mode_on_an_ordinary_drive_is_still_refused(self):
        real_fstat = os.fstat

        def widened(descriptor):
            os.chmod(path, 0o644)
            return real_fstat(descriptor)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "project.json"
            with patch.object(platform_compat, "drive_ignores_file_modes", return_value=False), \
                    patch.object(service.os, "fstat", widened), self.assertRaises(ValidationError):
                service._write_private_snapshot(path, b"{}\n")
        with tempfile.TemporaryFile() as stream:
            self.assertFalse(platform_compat.drive_ignores_file_modes(stream.fileno(), 0o600))

    @POSIX
    def test_an_ordinary_folder_passes_and_nothing_is_left(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(platform_compat.large_output_problem(folder, 7 * 1024**3), "")
            self.assertEqual(list(Path(folder).iterdir()), [])
            self.assertEqual(platform_compat.large_output_problem(Path(folder) / "missing", 1), "")

    @POSIX
    def test_a_drive_with_a_4_gib_limit_is_named_before_anything_is_built(self):
        def limited(descriptor, position, whence):
            if position > 0xFFFFFFFF:
                raise OSError(errno.EINVAL, "Invalid argument")
            return position

        with tempfile.TemporaryDirectory() as folder, patch.object(platform_compat, "IS_MACOS", False), \
                patch.object(platform_compat.os, "lseek", limited):
            self.assertEqual(platform_compat.large_output_problem(folder, 3 * 1024**3), "")
            problem = platform_compat.large_output_problem(folder, 7 * 1024**3)
        for words in ("7.0 GiB", "FAT32", folder, "another drive", "Nothing was written"):
            self.assertIn(words, problem)
        with tempfile.TemporaryDirectory() as folder, patch.object(platform_compat, "IS_MACOS", True), \
                patch.object(platform_compat.os, "fpathconf", return_value=33, create=True):
            self.assertEqual(platform_compat.large_output_problem(folder, 3 * 1024**3), "")
            self.assertIn("FAT32", platform_compat.large_output_problem(folder, 7 * 1024**3))

    @POSIX
    def test_a_drive_that_cannot_name_the_finished_disc_stops_all_three_ways_in(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(platform_compat, "publish_no_replace", side_effect=OSError(errno.EPERM, "not permitted")):
            with self.assertRaisesRegex(ValidationError, "cannot finish a disc safely"):
                _build(folder)
            source = Path(folder) / "retail.iso"
            source.write_bytes(b"x" * 4096)
            with patch.object(mod_build, "validate_plan", return_value=[]), \
                    patch.object(mod_build, "require_build_source"), \
                    self.assertRaisesRegex(ValueError, "cannot finish a disc safely"):
                mod_build.build(mod_build.BuildPlan(str(source), str(Path(folder) / "made.iso")))
            self.assertEqual([entry.name for entry in Path(folder).iterdir()], ["retail.iso"])

    def test_a_fat32_drive_on_windows_is_named_without_writing(self):
        """Simulated drive names; the hosted Windows test below asks Windows itself."""
        with tempfile.TemporaryDirectory() as folder, patch.object(platform_compat, "IS_WINDOWS", True), \
                patch.object(platform_compat.tempfile, "mkdtemp", side_effect=AssertionError("written")):
            for system, refused in (("FAT32", True), ("FAT", True), ("EXFAT", False), ("NTFS", False), ("", False)):
                with self.subTest(system), patch.object(platform_compat, "windows_file_system", return_value=system):
                    problem = platform_compat.large_output_problem(folder, 7 * 1024**3)
                    self.assertEqual(bool(problem), refused)
                    self.assertEqual(platform_compat.large_output_problem(folder, 3 * 1024**3), "")
                    if refused:
                        for words in (system, "7.0 GiB", folder, "drive C:", "Nothing was written"):
                            self.assertIn(words, problem)

    def test_a_drive_that_renumbers_moved_files_can_publish_a_disc_with_receipts(self):
        """Simulated on Linux by numbering a file by its folder; before beta 81 the finished build was refused."""
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(image_use, "renumbers_moved_files", return_value=True):
            self._publish_with_receipts(Path(folder))
            self.assertEqual(image_use._file_state(Path(folder).stat(), folder)[1], 0)

    def _publish_with_receipts(self, folder):
        from mod_editor.core.xdvdfs_compact import STUDIO_RECEIPTS
        working, target = folder / "working", folder / "made.iso"
        working.mkdir()
        staged = working / "made.iso"
        for round_number in (1, 2):         # a new disc, then the same name again
            staged.write_bytes(b"disc %d" % round_number)
            Path(str(staged) + STUDIO_RECEIPTS[0]).write_bytes(b"receipt %d" % round_number)
            previous = image_use.check_image_destination(target, overwrite=True)
            image_use.publish_image_with_receipts(
                staged, target, previous, image_use.receipt_states(target, STUDIO_RECEIPTS))
            self.assertEqual(target.read_bytes(), b"disc %d" % round_number)
            self.assertEqual(Path(str(target) + STUDIO_RECEIPTS[0]).read_bytes(), b"receipt %d" % round_number)
        self.assertEqual(sorted(entry.name for entry in folder.iterdir()),
                         ["made.iso", "made.iso" + STUDIO_RECEIPTS[0], "working"])

    @unittest.skipUnless(platform_compat.IS_WINDOWS and os.environ.get("GITHUB_ACTIONS"),
                         "makes a small virtual drive; hosted Windows only")
    def test_real_fat32_and_exfat_drives_on_windows(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            self.assertEqual(platform_compat.windows_file_system(folder), "NTFS")
            for system in ("FAT32", "EXFAT"):
                with self.subTest(system):
                    image, mounted = Path(folder) / f"{system}.vhd", Path(folder) / system
                    mounted.mkdir()
                    self._diskpart(folder, f'create vdisk file="{image}" maximum=900 type=expandable',
                                   f'select vdisk file="{image}"', "attach vdisk", "create partition primary",
                                   f"format fs={system.lower()} quick", f'assign mount="{mounted}"')
                    try:
                        self.assertEqual(platform_compat.windows_file_system(mounted), system)
                        problem = platform_compat.large_output_problem(mounted, 7 * 1024**3)
                        self.assertEqual(bool(problem), system == "FAT32", problem)
                        print(f"\n{system}: {problem or 'passes'}", file=sys.stderr)
                        self.assertEqual(_build(mounted).stat().st_size, SMALL)
                        (mounted / "made.iso").unlink()
                        place = mounted / "publish"
                        place.mkdir()
                        self._publish_with_receipts(place)
                    finally:
                        self._diskpart(folder, f'select vdisk file="{image}"', "detach vdisk", check=False)

    def _diskpart(self, folder, *lines, check=True):
        script = Path(folder) / "diskpart.txt"
        script.write_text("\n".join(lines) + "\n", encoding="ascii")
        done = subprocess.run(["diskpart", "/s", str(script)], capture_output=True, text=True, timeout=180)
        if check:
            self.assertEqual(done.returncode, 0, done.stdout)

    def test_windows_is_not_probed_and_keeps_its_rules(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(platform_compat, "IS_WINDOWS", True), \
                patch.object(platform_compat.tempfile, "mkdtemp", side_effect=AssertionError("probed")), \
                patch.object(platform_compat.os, "fchmod", side_effect=AssertionError("asked"), create=True):
            self.assertEqual(platform_compat.large_output_problem(folder, 7 * 1024**3), "")
            self.assertFalse(platform_compat.drive_ignores_file_modes(0, 0o600))
            with patch.object(platform_compat.os, "chmod", _refuse), self.assertRaises(OSError):
                platform_compat.restrict_new_directory(folder)

    @POSIX
    def test_on_a_real_drive_without_permissions(self):
        named = os.environ.get("NFL2K5_TEST_OUTPUT_DRIVE")
        if named:
            return self._real_drive(Path(named))
        if not (platform_compat.IS_MACOS and os.environ.get("GITHUB_ACTIONS")):
            self.skipTest("NFL2K5_TEST_OUTPUT_DRIVE names no drive (hosted macOS makes its own)")
        with tempfile.TemporaryDirectory() as folder:
            image, mounted = Path(folder) / "drive.sparseimage", Path(folder) / "drive"
            mounted.mkdir()
            subprocess.run(["hdiutil", "create", "-size", "900m", "-type", "SPARSE", "-fs", "ExFAT", "-volname", "B81DRIVE", str(image)],
                           check=True, capture_output=True, timeout=120)
            subprocess.run(["hdiutil", "attach", "-nobrowse", "-mountpoint", str(mounted), str(image)],
                           check=True, capture_output=True, timeout=120)
            try:
                self._real_drive(mounted)
            finally:
                subprocess.run(["hdiutil", "detach", "-force", str(mounted)], capture_output=True, timeout=120)

    def _real_drive(self, drive):
        """Either the drive is refused at the start, or the whole build works there."""
        with tempfile.TemporaryDirectory(prefix="b81-drive-", dir=drive) as folder:
            probe = Path(folder) / "mode"
            probe.touch(mode=0o600)
            print(f"\n{drive}: a private file shows {stat.S_IMODE(probe.stat().st_mode):o}", file=sys.stderr)
            probe.unlink()
            problem = platform_compat.large_output_problem(folder, SMALL)
            print(f"start check: {problem or 'passes'}", file=sys.stderr)
            if problem:
                with self.assertRaisesRegex(ValidationError, "cannot finish a disc safely"):
                    _build(folder)
            else:
                self.assertEqual(_build(folder).stat().st_size, SMALL)



@unittest.skipUnless(sys.platform.startswith("linux") and any(line.startswith("ino:") for line in
                     Path("/proc/self/fdinfo/0").read_text().splitlines()), "the kernel's record of open files (Linux 5.14)")
class OpenElsewhere(unittest.TestCase):
    """The question whether another program has the disc open asks the kernel, not the drive of every open file."""

    def test_only_the_disc_itself_is_asked_for(self):
        with tempfile.TemporaryDirectory() as folder:
            disc, other = Path(folder) / "disc.iso", Path(folder) / "other.bin"
            disc.write_bytes(b"disc"), other.write_bytes(b"other")
            code = "import sys; files = [open(name) for name in sys.argv[1:]]; print('open', flush=True); sys.stdin.read()"
            asked, real = [], Path.stat

            def stat_of(path, **options):
                if "/fd/" in str(path):
                    asked.append(os.readlink(path))
                return real(path, **options)

            for held in ((other,), (other, disc)):
                with subprocess.Popen([sys.executable, "-c", code, *map(str, held)], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
                    try:
                        child.stdout.readline()
                        asked.clear()
                        with patch.object(Path, "stat", stat_of):
                            if disc in held:
                                with self.assertRaisesRegex(ValidationError, f"PID {child.pid}"):
                                    image_use.assert_image_available(disc)
                                self.assertIn(str(disc), asked)
                            else:
                                image_use.assert_image_available(disc)
                        self.assertNotIn(str(other), asked)
                    finally:
                        child.stdin.close()


if __name__ == "__main__":
    unittest.main()
