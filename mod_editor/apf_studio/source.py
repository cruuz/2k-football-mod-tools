"""Read-only APF source recognition and private ISO extraction."""

from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Callable

from mod_editor.core import platform_compat

from .backend import PRODUCT_ROOT
from .models import ApfSource


Progress = Callable[[str, int, int], None]


def _xdvdfs_module():
    """The XDVDFS reader, imported the way the rest of the tree imports tools/."""
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import nfl_uniform_color_xiso_direct_patch as module
    except ImportError:  # pragma: no cover - lean checkouts without tools/
        return None
    return module

EXPECTED_0A_SHA256 = "dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e"
EXPECTED_0A_SIZE = 1_140_850_688
STUDIO_BUILD_SIDECAR_NAME = ".apf2k8-mod-studio-build.json"
STUDIO_BUILD_SCHEMA = "apf2k8_mod_studio_build/v1"
COPIED_0A_REFUSAL = (
    "This is not the original game: its file 0A has been changed, or it belongs to another version than the USA one. "
    "Mod Studio always starts from the original game and writes a separate copy.\n\n"
    "Choose the ISO of your own disc or the original game folder. Keep your edits in the project and build into the last folder "
    "again, so Xenia can keep the same path."
)
STUDIO_BUILT_0A_REFUSAL = (
    "This folder was made by APF 2K8 Mod Studio. It is a finished build, not the original game, and it can't be the start of "
    "another one.\n\n"
    "Choose the ISO of your own disc or the original game folder. Then open your project to go on with your edits. "
    "Rebuild into the last folder and confirm that it may be replaced. Close Xenia first."
)
EXPECTED_XEX_SHA256 = "981a57143b0a665b2220f72366e1368c5374b91c77a22d93945439d51a2cd28f"
EXPECTED_ISO_SHA256 = "c45aab61de93773dfe25adbae5749ad5adb3f3369a6c0106b2159ad603b6fe53"
EXPECTED_GAME_FILES: dict[str, int] = {
    "0A": EXPECTED_0A_SIZE,
    "0B": 1_073_838_080,
    "1A": 1_140_850_688,
    "1B": 517_971_968,
    "default.xex": 38_408_192,
    "$SystemUpdate/su20076000_00000000": 7_299_072,
}
EXPECTED_GAME_HASHES: dict[str, str] = {
    "0A": EXPECTED_0A_SHA256,
    "0B": "775bd47bbac3101938eb7f8b83bf1a71925776fb36b6ef4773ba4f8f6368df53",
    "1A": "9f48974f4a63d1827a1ca6bbe847aeaa6911cdb884f84f4d3bbd0a9a1eb6eacb",
    "1B": "04dd4a16240f94db79671b9f4a46bf60d7b23a2cfc3146e37a686587b6a0c084",
    "default.xex": EXPECTED_XEX_SHA256,
    "$SystemUpdate/su20076000_00000000": "39a492de1d957e767657dfe7fb5ff3b315a22c10aa8e9d4009c524362d851fc8",
}


class SourceError(ValueError):
    """Raised when a selected source is not the supported APF USA revision."""


GAME_FILES_NAMED = "0A, 0B, 1A, 1B, default.xex and the folder $SystemUpdate"
#: What the copy out of an ISO needs beside the game itself: the browser's pictures and lists of the first visit.
EXTRACTION_MARGIN = 256 * 1024 * 1024
_PACKED_ENDINGS = {".zip": "ZIP archive", ".7z": "7-Zip archive", ".rar": "RAR archive", ".zar": "packed ZAR copy", ".cso": "packed CSO image",
                   ".gz": "packed file"}


def _missing_file(name: str, where: str = "folder") -> str:
    if name.startswith("$SystemUpdate"):
        return (f"This {where} holds the game, but without its folder $SystemUpdate ({name}). Some programs leave it out when they "
                "unpack a disc. Choose the ISO of your disc instead, or unpack it again with that folder.")
    return (f"This {where} is not a complete All-Pro Football 2K8 game: {name} is missing. Choose the ISO of your own disc, or the "
            f"unpacked game folder that holds {GAME_FILES_NAMED}.")


def _unreadable(path: Path) -> str:
    return (f"Mod Studio can't open this file: {path}. Another program may be using it (a download that is still running, a virtual "
            "drive, Xenia), or your account may not read it. Close that program, or copy the game into a folder of your own.")


def _cut_short(name: str) -> str:
    return f"This disc image is not complete: it ends before the end of {name}. Copy or download it again, or read your disc again."


def _wrong_size(name: str, size: int, expected: int) -> str:
    return (f"This is not the supported original game: {name} has the wrong size, {size:,} bytes instead of the {expected:,} of the USA "
            "version for Xbox 360. It is another version, a modded copy, or a copy that was not finished.")


def studio_build_sidecar_path(root: Path) -> Path:
    return Path(root) / STUDIO_BUILD_SIDECAR_NAME


def inspect_studio_build_sidecar(root: Path, digest: str) -> dict[str, object] | None:
    """Return the sidecar only when this tool built ``digest`` from retail.

    A missing, linked, or untrusted sidecar is not evidence. Arbitrary
    modified 0A files stay refused even if someone drops a JSON next to them.
    """

    path = studio_build_sidecar_path(root)
    try:
        item = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(item.st_mode) or stat.S_ISLNK(item.st_mode):
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(document, dict):
        return None
    source = document.get("source")
    output = document.get("output")
    if (
        document.get("schema") != STUDIO_BUILD_SCHEMA
        or not isinstance(source, dict)
        or not isinstance(output, dict)
        or source.get("0a_sha256_before") != EXPECTED_0A_SHA256
        or source.get("source_modified") is not False
        or output.get("0a_sha256") != digest
    ):
        return None
    return document


def classify_non_retail_0a(root: Path, digest: str) -> SourceError:
    """Name the refusal. Never authorize a modified 0A as the loaded source."""

    if inspect_studio_build_sidecar(root, digest) is not None:
        return SourceError(STUDIO_BUILT_0A_REFUSAL)
    return SourceError(COPIED_0A_REFUSAL)


def _noop_progress(_stage: str, _completed: int, _total: int) -> None:
    return None


def sha256_file(
    path: Path,
    progress: Progress = _noop_progress,
    *,
    stage: str = "Checking source",
) -> str:
    """Hash one stable regular file opened read-only and without following links."""

    supplied = path.lstat()
    if not stat.S_ISREG(supplied.st_mode) or stat.S_ISLNK(supplied.st_mode):
        raise SourceError(f"{path.name} must be a regular, non-symlink file")
    descriptor = os.open(
        path,
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
        # Windows CRT text mode collapses CRLF and treats 0x1A as a soft EOF, so
        # a binary source (every XISO/PNG) would hash short/wrong there and the
        # "changed after it was loaded" check would fire spuriously. O_BINARY is
        # 0 on POSIX, so Linux/macOS are byte-identical.
        | getattr(os, "O_BINARY", 0),
    )
    digest = hashlib.sha256()
    completed = 0
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            supplied.st_dev,
            supplied.st_ino,
            supplied.st_size,
        ):
            raise SourceError(f"{path.name} changed while it was being opened")
        total = opened.st_size
        while True:
            block = os.read(descriptor, 8 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
            completed += len(block)
            progress(stage, completed, total)
        after = os.fstat(descriptor)
        if (after.st_dev, after.st_ino, after.st_size) != (
            opened.st_dev,
            opened.st_ino,
            opened.st_size,
        ):
            raise SourceError(f"{path.name} changed while it was being read")
    finally:
        os.close(descriptor)
    return digest.hexdigest()


def bundled_extract_xiso() -> Path:
    """The vendored extractor for the running OS.

    Both binaries are built from the same vendored extract-xiso 2.7.1 source and
    ship side by side: the ELF for Linux, and ``extract-xiso.exe`` -- a PE32+
    x86-64 console build -- for Windows.  Picking by platform is what lets a
    Windows user hand the app a ``.iso`` directly instead of having to extract it
    themselves or supply their own build of the extractor.

    macOS is deliberately not covered.  Neither bundled binary can run there and
    shipping one would mean vendoring a third architecture we cannot test, so a
    macOS user still points the app at an already-extracted game folder or sets
    ``extract_xiso`` to their own build.  The path is returned regardless; the
    caller reports a missing or non-executable extractor rather than this
    function guessing.
    """

    build = PRODUCT_ROOT / "tools" / "vendor" / "extract-xiso" / "build"
    if platform_compat.IS_WINDOWS:
        return build / "extract-xiso.exe"
    return build / "extract-xiso"


@dataclass
class SourceManager:
    cache_root: Path | None = None
    extract_xiso: Path | None = None

    def __post_init__(self) -> None:
        if self.cache_root is None:
            self.cache_root = Path.home() / ".cache" / "apf2k8-mod-studio"
        if self.extract_xiso is None:
            self.extract_xiso = bundled_extract_xiso()

    def resolve(
        self,
        selected: Path,
        progress: Progress = _noop_progress,
    ) -> ApfSource:
        try:
            selected = selected.expanduser().resolve(strict=True)
        except OSError as exc:
            # Same reason as the 2K5 side: a stale recent-files entry or an
            # unmounted drive is ordinary, and the raw OSError is not the
            # SourceError callers catch, so it reached the user as a crash.
            raise SourceError(
                f"That file or folder is not there any more: {selected}"
            ) from exc
        extracted_from_iso = False
        source_iso_sha256: str | None = None
        if selected.is_dir():
            root = selected
            if not (root / "0A").exists():          # the folder above it: programs unpack a disc into a folder of its name
                try:
                    inside = [item for item in root.iterdir() if (item / "0A").is_file() and (item / "default.xex").is_file()]
                except OSError:
                    inside = []
                if len(inside) == 1:
                    root = inside[0]
        elif selected.name in EXPECTED_GAME_FILES:
            root = selected.parent
        elif selected.suffix.lower() in {".iso", ".xiso"} or selected.name.lower().endswith(
            ".xiso.iso"
        ):
            # The table of contents takes a moment to read. Another game's disc and a drive without room were found only after
            # the whole image had been read, and another game's disc was unpacked completely before that (beta 82).
            _wanted, refusal = self._look_into(selected)
            if refusal is not None and refusal[1]:
                raise SourceError(refusal[0])
            self._require_room()
            source_iso_sha256 = sha256_file(
                selected, progress, stage="Checking APF disc image"
            )
            # The container hash is recorded and used as the extraction-cache
            # key, but it is NOT a gate. Xbox 360 dumps vary at least as much as
            # original-Xbox ones, and the real identity check already happens
            # after extraction, against the per-file ledger (0A/0B/1A/1B and
            # default.xex, by exact size and hash). Gating on the wrapper here
            # refused legal dumps before that stronger check could ever run --
            # the same defect the 2K5 side was fixed for.
            root = self._extract_iso(selected, source_iso_sha256, progress)
            extracted_from_iso = True
        else:
            packed = _PACKED_ENDINGS.get(selected.suffix.lower())
            raise SourceError(
                (f"This is a {packed}. Unpack it first. Then choose" if packed else "Choose")
                + " the APF 2K8 disc image (.iso), the unpacked game folder, or its 0A file."
            )
        return self._validate_root(
            selected,
            root,
            progress,
            extracted_from_iso=extracted_from_iso,
            source_iso_sha256=source_iso_sha256,
        )

    def _validate_root(
        self,
        selected: Path,
        root: Path,
        progress: Progress,
        *,
        extracted_from_iso: bool,
        source_iso_sha256: str | None,
    ) -> ApfSource:
        root = root.resolve(strict=True)
        for name, expected_size in EXPECTED_GAME_FILES.items():
            path = root / name
            try:
                item = path.lstat()
            except FileNotFoundError as exc:
                raise SourceError(_missing_file(name)) from exc
            if not stat.S_ISREG(item.st_mode) or stat.S_ISLNK(item.st_mode):
                raise SourceError(f"{name} must be a regular, non-symlink file")
            if item.st_size != expected_size:
                if studio_build_sidecar_path(root).is_file():       # a build with larger pictures has a longer 1B
                    raise SourceError(STUDIO_BUILT_0A_REFUSAL)
                raise SourceError(_wrong_size(name, item.st_size, expected_size))
        index = root / "0A"
        try:
            digest = sha256_file(index, progress, stage="Recognizing APF game data")
        except PermissionError as exc:
            raise SourceError(_unreadable(index)) from exc
        if digest != EXPECTED_0A_SHA256:
            # Writers compile from retail entry hashes. A studio-built 0A
            # whose sidecar still names the retail source is still unsafe to
            # reopen — the next compile would treat modified entries as stock.
            raise classify_non_retail_0a(root, digest)
        hashes = self._validate_complete_ledger(root, digest, progress)
        xex_digest = hashes["default.xex"]
        return ApfSource(
            selected_path=selected,
            game_root=root,
            index_0a=index,
            source_sha256=digest,
            source_size=EXPECTED_0A_SIZE,
            xex_sha256=xex_digest,
            display_name="All-Pro Football 2K8 (USA)",
            extracted_from_iso=extracted_from_iso,
            source_iso_sha256=source_iso_sha256,
        )

    def _validate_complete_ledger(
        self, root: Path, digest_0a: str, progress: Progress
    ) -> dict[str, str]:
        """Hash every boot payload once, then reuse a stat-bound private receipt."""

        assert self.cache_root is not None
        receipt_path = self.cache_root / "source-ledgers" / f"{digest_0a}.json"
        current_stats: dict[str, dict[str, int]] = {}
        for relative in EXPECTED_GAME_FILES:
            value = (root / relative).stat()
            current_stats[relative] = {
                "device": value.st_dev,
                "inode": value.st_ino,
                "size": value.st_size,
                "mtime_ns": value.st_mtime_ns,
            }
        if receipt_path.is_file():
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                if (
                    receipt.get("schema") == "apf2k8_mod_studio_source_ledger/v1"
                    and receipt.get("files") == current_stats
                    and receipt.get("hashes") == EXPECTED_GAME_HASHES
                ):
                    return dict(EXPECTED_GAME_HASHES)
            except (OSError, ValueError, TypeError):
                pass
        hashes = {"0A": digest_0a}
        remaining = [name for name in EXPECTED_GAME_FILES if name != "0A"]
        for index, relative in enumerate(remaining, start=1):
            progress("Verifying every APF game file", index - 1, len(remaining))
            try:
                hashes[relative] = sha256_file(
                    root / relative, stage=f"Checking {relative}"
                )
            except PermissionError as exc:
                raise SourceError(_unreadable(root / relative)) from exc
            if hashes[relative] != EXPECTED_GAME_HASHES[relative]:
                raise SourceError(
                    f"{relative} is not the original file of the USA version: it has the right size but other contents. It was "
                    "modded, or it was damaged while copying. Choose the ISO of your own disc or an unchanged copy of the game folder."
                )
        progress("Verifying every APF game file", len(remaining), len(remaining))
        if hashes != EXPECTED_GAME_HASHES:
            raise SourceError("The APF source ledger is incomplete")
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{receipt_path.name}.",
            suffix=".tmp",
            dir=receipt_path.parent,
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(
                    (
                        json.dumps(
                            {
                                "schema": "apf2k8_mod_studio_source_ledger/v1",
                                "files": current_stats,
                                "hashes": hashes,
                                "retail_bytes_cached": False,
                            },
                            indent=2,
                            sort_keys=True,
                        )
                        + "\n"
                    ).encode("utf-8")
                )
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, receipt_path)
        except BaseException:
            try:
                os.close(descriptor)
            except OSError:
                pass
            temporary.unlink(missing_ok=True)
            raise
        return hashes

    def _extract_native(
        self, source_iso: Path, staging: Path, progress: Progress
    ) -> tuple[str, bool] | None:
        """Copy the six files the editor reads straight out of the image.

        Returns ``None`` on success, or a human-readable reason it could not be
        done, in which case the caller falls back to the bundled extractor.

        The bundled ``extract-xiso`` probes exactly four partition offsets --
        0, 0x0FD90000, 0x02080000, 0x18300000 -- and calls anything else "not a
        valid xbox iso image".  That is the same defect the 2K5 source lane was
        fixed for: a layout measured on one machine treated as the only legal
        layout.  A dump is not one canonical file, and a list of four guesses is
        still guessing.  Our reader *searches* sector-aligned positions for the
        XDVDFS magic and confirms a candidate by requiring it at both ends of
        the header sector plus a root directory that fits inside the image, so
        it accepts a strict superset of what the bundled tool accepts.

        It is also much cheaper: the editor reads six files, and unpacking the
        whole disc to get them costs several gigabytes of disk and minutes of
        wall clock that this path does not spend.
        """
        wanted, refusal = self._look_into(source_iso)
        if refusal is not None:
            return refusal
        xiso = _xdvdfs_module()
        total = sum(size for _, _, size in wanted)
        done = 0
        try:
            descriptor = os.open(
                source_iso, os.O_RDONLY | getattr(os, "O_BINARY", 0)
            )
        except OSError:
            return (_unreadable(source_iso), True)
        try:
            for name, offset, expected_size in wanted:
                target = staging.joinpath(*name.split("/"))
                remaining = expected_size
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    handle = open(target, "wb")
                    with handle:
                        while remaining:
                            count = min(4 << 20, remaining)
                            try:
                                block = xiso.pread(descriptor, count, offset)
                            except (OSError, ValueError):
                                return (_cut_short(name), True)
                            handle.write(block)
                            offset += count
                            remaining -= count
                            done += count
                            progress("Extracting APF ISO into a private cache", done, total)
                except OSError as exc:
                    if exc.errno == errno.ENOSPC:
                        return (self._no_room(), True)
                    return (f"The game could not be copied out of the disc image into {self.cache_root} ({exc.strerror}).", True)
        finally:
            os.close(descriptor)
        return None

    def _look_into(self, source_iso: Path) -> tuple[list[tuple[str, int, int]], tuple[str, bool] | None]:
        """The game's files in the image as (name, offset, size), or why it can't be used and whether that is final."""

        xiso = _xdvdfs_module()
        if xiso is None:  # pragma: no cover - lean checkouts without tools/
            return [], ("the XDVDFS reader is not installed", False)
        try:
            descriptor = os.open(
                source_iso, os.O_RDONLY | getattr(os, "O_BINARY", 0)
            )
        except OSError:
            return [], (_unreadable(source_iso), True)
        try:
            image_size = os.fstat(descriptor).st_size
            base = xiso.locate_xdvdfs_base(
                descriptor, image_size, require_entry="default.xex"
            )
            entries, _ = xiso.parse_xdvdfs(descriptor, image_size, base)
            by_name = {name.lower(): entry for name, entry in entries.items()}
            wanted: list[tuple[str, int, int]] = []
            for name, expected_size in EXPECTED_GAME_FILES.items():
                entry = by_name.get(name.lower())
                if entry is None:
                    return [], (_missing_file(name, "disc image"), True)
                if entry.size != expected_size:
                    return [], (_wrong_size(name, entry.size, expected_size), True)
                if entry.byte_offset + entry.size > image_size:
                    return [], (_cut_short(name), True)
                wanted.append((name, entry.byte_offset, expected_size))
            return wanted, None
        except (OSError, ValueError) as exc:
            # A positively identified non-Xbox container is a final answer.
            # Running the bundled extractor after it can only append a second,
            # vaguer failure that buries the one sentence the user needs.
            try:
                identified = xiso.identify_non_xdvdfs_image(descriptor, image_size)
            except Exception:  # pragma: no cover - identification is advisory
                identified = None
            if identified:
                return [], (identified, True)
            text = str(exc)
            if "extent outside image" in text or "directory exceeds image" in text:
                return [], (_cut_short(text.rpartition(": ")[2] if ": " in text else "its table of contents"), True)
            return [], ("no Xbox disc file system was found in it." if text.startswith("No Xbox XDVDFS") else text, False)
        finally:
            os.close(descriptor)

    def _no_room(self) -> str:
        needed = sum(EXPECTED_GAME_FILES.values()) + EXTRACTION_MARGIN
        return (f"There is not enough room to unpack the disc image. Mod Studio copies the game out of it once, into {self.cache_root}, "
                f"and needs {needed / 1024**3:.1f} GB free on that drive. Make room there, or unpack the image on another drive "
                "yourself and choose that folder.")

    def _require_room(self) -> None:
        """Before the image is read: is there room for the copy? A copy from an earlier visit needs none."""

        assert self.cache_root is not None
        self._remove_abandoned()                        # an interrupted copy may be what fills the drive
        needed = sum(EXPECTED_GAME_FILES.values()) + EXTRACTION_MARGIN
        if any((game / "0A").is_file() for game in (self.cache_root / "sources").glob("*/game")):
            return
        place = self.cache_root
        while not place.exists() and place != place.parent:
            place = place.parent
        try:
            free = shutil.disk_usage(place).free
        except OSError:
            return
        if free < needed:
            raise SourceError(self._no_room() + f" It has {free / 1024**3:.1f} GB.")

    def _remove_abandoned(self) -> None:
        """Copies that a crash or a power cut left half finished: up to 3.7 GB each, and nobody else removes them."""

        assert self.cache_root is not None
        for folder in (self.cache_root / "sources").glob("*/extracting-*"):
            try:
                newest = max(item.stat().st_mtime for item in (folder, *folder.rglob("*")))
            except OSError:
                continue
            if time.time() - newest > 3600:             # another window may be unpacking right now
                shutil.rmtree(folder, ignore_errors=True)

    @staticmethod
    def _no_disc(reason: str) -> str:
        return ("This file can't be read as an Xbox 360 disc image. It is not one, or the copy is not complete. Choose the ISO of your "
                f"own APF 2K8 disc.\n\nDetails: {reason}")

    def _extract_with_bundled_tool(
        self,
        source_iso: Path,
        staging: Path,
        progress: Progress,
        native_error: str,
    ) -> None:
        """Last resort: unpack the whole disc with the bundled extract-xiso."""
        for leftover in sorted(staging.iterdir(), reverse=True):
            if leftover.is_dir() and not leftover.is_symlink():
                shutil.rmtree(leftover, ignore_errors=True)
            else:
                leftover.unlink()
        if self.extract_xiso is None:
            raise SourceError(self._no_disc(native_error))
        try:
            tool = self.extract_xiso.resolve(strict=True)
        except OSError as exc:
            raise SourceError(self._no_disc(native_error)) from exc
        tool_mode = tool.lstat().st_mode
        if not stat.S_ISREG(tool_mode) or stat.S_ISLNK(tool_mode) or not os.access(tool, os.X_OK):
            raise SourceError(self._no_disc(native_error))
        try:
            result = subprocess.run(
                [str(tool), "-q", "-d", str(staging), str(source_iso)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:                      # the bundled programs are for Linux and Windows: a Mac cannot start them
            raise SourceError(self._no_disc(native_error)) from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            # Report BOTH attempts. "does not appear to be a valid xbox iso
            # image" on its own sends people off to re-dump a disc that is
            # usually fine, when what actually happened is that neither reader
            # could find a filesystem where it looked.
            raise SourceError(self._no_disc(native_error) + (f" extract-xiso: {detail[-300:]}" if detail else ""))

    def _extract_iso(
        self,
        source_iso: Path,
        source_iso_sha256: str,
        progress: Progress,
    ) -> Path:
        assert self.cache_root is not None
        sources = self.cache_root / "sources"
        destination = sources / source_iso_sha256 / "game"
        cache_complete = all(
            (destination / relative).is_file()
            and (destination / relative).stat().st_size == expected_size
            for relative, expected_size in EXPECTED_GAME_FILES.items()
        )
        if cache_complete:
            return destination
        if destination.exists() or destination.is_symlink():
            # Only this private, content-addressed extraction cache is removed.
            # Recover automatically from a prior interrupted/invalid extraction.
            if destination.is_symlink():
                destination.unlink()
            else:
                shutil.rmtree(destination)
        sources.mkdir(parents=True, exist_ok=True)
        self._remove_abandoned()
        parent = destination.parent
        parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix="extracting-", dir=parent))
        progress("Extracting APF ISO into a private cache", 0, 0)
        try:
            native = self._extract_native(source_iso, staging, progress)
            if native is not None:
                native_error, definitive = native
                if definitive:
                    raise SourceError(native_error)
                self._extract_with_bundled_tool(
                    source_iso, staging, progress, native_error
                )
            candidate = staging
            if not (candidate / "0A").is_file():
                matches = list(staging.rglob("0A"))
                matches = [item for item in matches if item.parent.is_dir()]
                if len(matches) != 1:
                    raise SourceError("The extracted ISO did not contain one recognizable APF game")
                candidate = matches[0].parent
            if destination.exists():
                if (destination / "0A").is_file():
                    return destination
                raise SourceError("The private APF extraction cache is incomplete")
            # Windows MoveFileEx cannot rename onto an existing directory, so
            # publish through the platform layer rather than os.replace here.
            if candidate == staging:
                platform_compat.publish_no_replace(
                    staging, destination, is_directory=True, require_atomic=False
                )
            else:
                platform_compat.publish_no_replace(
                    candidate, destination, is_directory=True, require_atomic=False
                )
                shutil.rmtree(staging, ignore_errors=True)
            progress("APF ISO extraction complete", 1, 1)
            return destination
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
