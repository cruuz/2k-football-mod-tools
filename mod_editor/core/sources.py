"""Read-only source inspection and exact-hash recognition."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import sys
from typing import Callable, Iterable

from .errors import ValidationError
from .model import GameId, SourceRecord


def _xdvdfs_module():
    """The XDVDFS reader, imported the way the rest of core imports tools/."""
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import nfl_uniform_color_xiso_direct_patch as module
    except ImportError:  # pragma: no cover - lean checkouts without tools/
        return None
    return module


HashProgress = Callable[[int, int], None]


def _open_readonly(path: Path) -> int | None:
    """Open a disc image for reading, or None when it cannot be opened.

    Resolve first, then refuse to follow a link at open time. Opening the given
    path with ``O_NOFOLLOW`` rejected a symlinked disc outright, so a perfectly
    ordinary setup, the image kept on another drive and linked into a working
    folder, was reported as "not an Xbox game" even though the inspector went on
    to recognise the very same file. Resolving keeps the protection that
    matters: the file opened is the file examined, and cannot be swapped for a
    link in between.
    """

    try:
        target = Path(path).expanduser().resolve(strict=True)
        return os.open(
            target,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
    except OSError:
        return None


@dataclass(frozen=True)
class KnownFingerprint:
    fingerprint_id: str
    game: GameId
    kind: str
    sha256: str
    note: str


KNOWN_FINGERPRINTS: tuple[KnownFingerprint, ...] = (
    KnownFingerprint(
        "nfl2k5-usa-retail-xiso",
        GameId.NFL2K5,
        "xiso",
        "7b4b493b9492ecfb353ae97c7243210c8dd4fe1601eb34549eea67ad6ee68bc9",
        "Known project research copy of the USA retail XISO.",
    ),
    KnownFingerprint(
        "nfl2k5-usa-default-xbe",
        GameId.NFL2K5,
        "xbe",
        "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9",
        "Known extracted USA retail default.xbe.",
    ),
    KnownFingerprint(
        "nfl2k5-usa-retail-ps2-iso",
        GameId.NFL2K5_PS2,
        "ps2-iso",
        "f1300699ab445ad04b1e27f6e2df87f7a4d1d080d06c7d73499e1be9618a4ebe",
        "Known USA retail PS2 ISO (SLUS-20919, NTSC-U v1.01, redump-verified).",
    ),
    KnownFingerprint(
        "nfl2k5-usa-ps2-boot-elf",
        GameId.NFL2K5_PS2,
        "ps2-elf",
        "e8c3ba9a3224d567e3abb50c91e9d6fdd9820138226c05e525f9dbf34a47d8aa",
        "Known extracted USA retail PS2 boot ELF SLUS_209.19.",
    ),
    KnownFingerprint(
        "apf2k8-usa-default-xex",
        GameId.APF2K8,
        "xex2",
        "981a57143b0a665b2220f72366e1368c5374b91c77a22d93945439d51a2cd28f",
        "Known extracted USA retail default.xex.",
    ),
    KnownFingerprint(
        "apf2k8-usa-volume-0a",
        GameId.APF2K8,
        "apf-volume-0a",
        "dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e",
        "Known APF 2K8 archive volume 0A used by the proved texture writer.",
    ),
)


@dataclass(frozen=True)
class ContainedFingerprint:
    """Identify a disc image by a file INSIDE it rather than by the container.

    A dump of an Xbox disc is not one canonical file. Where the game partition
    starts, whether trailing padding is kept, and how the ripper closed the
    image all change the whole-file SHA-256 without changing one byte of the
    game. Pinning the container therefore rejected other people's perfectly
    legal dumps -- the defect this exists to fix.

    What does not vary is the executable. ``default.xbe`` is the game, and its
    hash answers "is this the USA retail revision?" far better than the size of
    the file someone wrapped it in. Nothing here is weaker: the writers still
    verify the exact extents they touch, and the source cache still refuses
    unless the extracted archive packs hash to their pinned values.
    """

    fingerprint_id: str
    game: GameId
    kind: str
    contained_path: str
    sha256: str
    size: int
    note: str


CONTAINED_FINGERPRINTS: tuple[ContainedFingerprint, ...] = (
    ContainedFingerprint(
        "nfl2k5-usa-retail-xiso",
        GameId.NFL2K5,
        "xiso",
        "default.xbe",
        "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9",
        11_948_032,
        "USA retail NFL 2K5 identified by its default.xbe, not by the container.",
    ),
)


def contained_identity(path: Path) -> ContainedFingerprint | None:
    """Recognize a disc image by hashing the executable inside it.

    Returns None for anything that is not an Xbox disc image or whose
    executable is not one we have pinned; callers treat that as unrecognized
    exactly as before.
    """
    xiso = _xdvdfs_module()
    if xiso is None:
        return None
    descriptor = _open_readonly(path)
    if descriptor is None:
        return None
    try:
        size = os.fstat(descriptor).st_size
        try:
            base = xiso.locate_xdvdfs_base(descriptor, size)
            entries, _ = xiso.parse_xdvdfs(descriptor, size, base)
        except Exception:  # noqa: BLE001 - simply not a disc image we can read
            return None
        for row in CONTAINED_FINGERPRINTS:
            entry = entries.get(row.contained_path.casefold())
            if entry is None or entry.size != row.size:
                continue
            digest = hashlib.sha256()
            remaining = entry.size
            offset = entry.byte_offset
            while remaining:
                chunk = xiso.read_exact(descriptor, offset, min(4 << 20, remaining))
                if not chunk:
                    return None
                digest.update(chunk)
                offset += len(chunk)
                remaining -= len(chunk)
            if digest.hexdigest() == row.sha256:
                return row
        return None
    finally:
        os.close(descriptor)


#: An XBE header holds its load base at +0x104 and the absolute virtual address
#: of its certificate at +0x118; subtracting the base gives a file offset. The
#: certificate carries the title ID at +0x08 and a 40-character UTF-16LE title
#: name at +0x0C.
XBE_MAGIC = b"XBEH"
_XBE_BASE_ADDRESS = 0x104
_XBE_CERTIFICATE_ADDRESS = 0x118
_CERT_TITLE_ID = 0x08
_CERT_TITLE_NAME = 0x0C
_CERT_TITLE_NAME_BYTES = 80
_CERT_REGION = 0xA0          # bit 0 North America, 1 Japan, 2 the rest of the world


@dataclass(frozen=True)
class DiscTitle:
    """What a disc says it is, whether or not this editor supports it."""

    title_id: int
    title_name: str

    @property
    def title_id_hex(self) -> str:
        return f"0x{self.title_id:08X}"

    def __str__(self) -> str:
        return f"{self.title_name or 'unnamed title'} ({self.title_id_hex})"


def _title_from_xbe(head: bytes, read_at, executable_size: int) -> DiscTitle | None:
    """Parse a title out of an XBE, given its first page and a reader."""

    if len(head) < 0x200 or head[:4] != XBE_MAGIC:
        return None
    load_base = struct.unpack_from("<I", head, _XBE_BASE_ADDRESS)[0]
    certificate = struct.unpack_from("<I", head, _XBE_CERTIFICATE_ADDRESS)[0]
    offset = certificate - load_base
    if not 0 <= offset <= executable_size - 0x100:
        return None
    try:
        payload = read_at(offset, 0x100)
    except Exception:  # noqa: BLE001
        return None
    if len(payload) < _CERT_TITLE_NAME + _CERT_TITLE_NAME_BYTES:
        return None
    title_id = struct.unpack_from("<I", payload, _CERT_TITLE_ID)[0]
    raw = payload[_CERT_TITLE_NAME:_CERT_TITLE_NAME + _CERT_TITLE_NAME_BYTES]
    name = raw.decode("utf-16-le", "replace").split("\0")[0]
    # Show nothing rather than mojibake if the field is not really a name.
    name = "".join(ch for ch in name if ch.isprintable() and ch != "�").strip()
    return DiscTitle(title_id, name)


def _title_from_loose_xbe(path: Path) -> DiscTitle | None:
    """Read a title from a bare ``default.xbe``, or a folder holding one.

    Games are not only handed over as disc images. "HDD ready" archives and
    ordinary extractions are folders whose executable sits right there, and
    refusing those for want of an ISO wrapper would be exactly the pickiness this
    is meant to remove.
    """

    executable = path
    if path.is_dir():
        executable = next(
            (candidate for candidate in (path / "default.xbe", path / "Default.xbe")
             if candidate.is_file()),
            path / "default.xbe",
        )
    if not executable.is_file() or executable.suffix.lower() != ".xbe":
        return None
    try:
        size = executable.stat().st_size
        with executable.open("rb") as handle:
            head = handle.read(0x1000)

            def read_at(offset: int, length: int) -> bytes:
                handle.seek(offset)
                return handle.read(length)

            return _title_from_xbe(head, read_at, size)
    except OSError:
        return None


def disc_title(path: Path) -> DiscTitle | None:
    """Name any Xbox game from its ``default.xbe`` certificate.

    A hash list can only recognise dumps somebody has already seen. A certificate
    is self-describing, so this answers "what game is this?" for a title nobody
    has pinned, turning "Hash is not in the reviewed fingerprint list" into
    something a person can act on.

    Accepts a disc image, a bare ``default.xbe``, or a directory containing one.

    Naming a game deliberately does **not** authorise editing it. Callers keep
    ``recognized`` false for anything outside the pinned list, because every writer
    targets byte offsets derived from one specific game. Knowing the title makes
    the refusal useful; it does not make it weaker.

    Returns None when the input is not an Xbox game, has no ``default.xbe``, or
    that executable is malformed.
    """

    loose = _title_from_loose_xbe(path)
    if loose is not None:
        return loose

    xiso = _xdvdfs_module()
    if xiso is None:
        return None
    descriptor = _open_readonly(path)
    if descriptor is None:
        return None
    try:
        size = os.fstat(descriptor).st_size
        try:
            base = xiso.locate_xdvdfs_base(descriptor, size)
            entries, _ = xiso.parse_xdvdfs(descriptor, size, base)
        except Exception:  # noqa: BLE001 - simply not a disc image we can read
            return None
        entry = entries.get("default.xbe")
        if entry is None or entry.size < 0x1000:
            return None
        try:
            head = xiso.read_exact(descriptor, entry.byte_offset, 0x1000)
        except Exception:  # noqa: BLE001
            return None
        return _title_from_xbe(
            head,
            lambda offset, length: xiso.read_exact(
                descriptor, entry.byte_offset + offset, length),
            entry.size,
        )
    finally:
        os.close(descriptor)


def sha256_file(path: Path, progress: HashProgress | None = None) -> tuple[str, int]:
    """Hash a regular file through a read-only handle."""

    if not path.is_file():
        raise ValidationError(f"Source is not a regular file: {path}")
    size = path.stat().st_size
    digest = hashlib.sha256()
    completed = 0
    with path.open("rb") as source:
        while True:
            chunk = source.read(4 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            completed += len(chunk)
            if progress:
                progress(completed, size)
    return digest.hexdigest(), size


class SourceInspector:
    def __init__(self, fingerprints: Iterable[KnownFingerprint] = KNOWN_FINGERPRINTS):
        self._fingerprints = tuple(fingerprints)

    def inspect(
        self,
        selected_path: Path,
        expected_game: GameId | None = None,
        progress: HashProgress | None = None,
    ) -> SourceRecord:
        try:
            selected = selected_path.expanduser().resolve(strict=True)
        except OSError as exc:
            # A path that is gone is ordinary: a recent-files entry, a saved
            # workspace, or a drive that is no longer mounted. Letting the raw
            # OSError out gave the user an unhandled error instead of a
            # sentence, because it is not the ValidationError callers catch.
            raise ValidationError(
                f"That file or folder is not there any more: {selected_path}"
            ) from exc
        inspected = self._select_inspection_file(selected, expected_game)
        digest, size = sha256_file(inspected, progress)
        match = next((row for row in self._fingerprints if row.sha256 == digest), None)
        if match:
            note = match.note
            if expected_game is not None and match.game != expected_game:
                note = f"GAME MISMATCH: expected {expected_game.value}; {note}"
            return SourceRecord(
                selected_path=str(selected),
                inspected_path=str(inspected),
                kind=match.kind,
                sha256=digest,
                size=size,
                recognized=True,
                fingerprint_id=match.fingerprint_id,
                detected_game=match.game.value,
                note=note,
            )
        # The container hash missed. Before refusing, ask the only question that
        # actually matters: is the RIGHT GAME inside this file? Dumps of one disc
        # legitimately differ in where the game partition starts and how much
        # padding is kept, so a container miss is not evidence of a wrong game.
        contained = contained_identity(inspected)
        if contained is not None:
            note = contained.note
            if expected_game is not None and contained.game != expected_game:
                note = f"GAME MISMATCH: expected {expected_game.value}; {note}"
            return SourceRecord(
                selected_path=str(selected),
                inspected_path=str(inspected),
                kind=contained.kind,
                sha256=digest,
                size=size,
                recognized=True,
                fingerprint_id=contained.fingerprint_id,
                detected_game=contained.game.value,
                note=note,
            )
        # Still not ours. Before refusing, read what the disc says it is: an XBE
        # certificate names the title without anyone having pinned that dump, so
        # "this is <game>, which is not supported" beats "unrecognized hash".
        # This names the disc; it does not authorise a writer, and ``recognized``
        # stays false either way.
        title = disc_title(inspected)
        if title is not None:
            note = (
                f"This disc identifies itself as {title}. It is not a supported "
                "source, so no editing capability is offered for it. "
                "ESPN NFL 2K5 (original Xbox) and All-Pro Football 2K8 (Xbox 360) "
                "are the games this editor can write."
            )
        else:
            # The raw hash message is technically correct but reads like a crash.
            # Keep the pinned phrase for the provenance gate (test_source_accepts_any_dump
            # checks for it) but add an actionable next step when the user just
            # imported an ISO — that import path is where the Discord reports land.
            # Apressed-disc read is 7,825,162,240 bytes; a repack is 6,300,958,720 bytes.
            # Anything far smaller is literally not a disc image.
            if size < 1_000_000_000:
                note = (
                    "Hash is not in the reviewed fingerprint list. The editor will not call a "
                    "binary writer for this source until a capability-specific verifier accepts it. "
                    f"This file is only {size:,} bytes — far smaller than a retail XISO "
                    "(~6.3 GB repack or ~7.8 GB raw read). If you picked a .zip/.7z or a partial "
                    "download, extract it first and open the .iso/.xiso, or open an already-extracted "
                    "folder containing default.xbe."
                )
            else:
                note = (
                    "Hash is not in the reviewed fingerprint list. The editor will not call a "
                    "binary writer for this source until a capability-specific verifier accepts it. "
                    "If you just opened an ISO and see this, confirm it is the USA retail dump "
                    "opened as a plain .iso/.xiso (not a .zip), and try the fallback: extract the "
                    "image with the bundled extract-xiso and open that folder — then browsing, "
                    "preview, and Build are all verified even for repacked layouts."
                )
        return SourceRecord(
            selected_path=str(selected),
            inspected_path=str(inspected),
            kind=self._guess_kind(inspected),
            sha256=digest,
            size=size,
            recognized=False,
            note=note,
        )

    @staticmethod
    def _select_inspection_file(selected: Path, expected_game: GameId | None) -> Path:
        if selected.is_file():
            return selected
        if not selected.is_dir():
            raise ValidationError(f"Source path must be a file or directory: {selected}")
        preferred = "default.xbe" if expected_game == GameId.NFL2K5 else "default.xex"
        entries = {entry.name.lower(): entry for entry in selected.iterdir() if entry.is_file()}
        if preferred in entries:
            return entries[preferred]
        for name in ("default.xex", "default.xbe", "0a"):
            if name in entries:
                return entries[name]
        raise ValidationError(
            "Selected directory has no root-level default.xex, default.xbe, or APF volume 0A"
        )

    @staticmethod
    def _guess_kind(path: Path) -> str:
        name = path.name.lower()
        if name.endswith(".xbe"):
            return "xbe"
        if name.endswith(".xex"):
            return "xex2"
        if name.endswith(".iso") or ".xiso" in name:
            return "disc-image"
        if name == "0a":
            return "apf-volume-0a"
        return "unknown-file"



# --------------------------------------------------------------- why a file is refused, in plain words (hotfix 81.2)
# "could not be read as a game file", "another game" and "does not contain the USA retail NFL 2K5 Xbox game" were said about
# copies that had stopped early, PlayStation 2 discs and changed discs alike, so people fetched one wrong file after the other.
WANTED_DISC = "SOFTDRINK 2K28 is made from your original ESPN NFL 2K5 (USA) game file. Choose that one."
NFL2K5_TITLE_ID = 0x53450030
_REGION_USA = 1
_UNFINISHED = (".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp")
_PACKED_MAGIC = ((b"CISO", "CSO"), (b"CCIM", "CCI"), (b"MComprHD", "CHD"))


def _gigabytes(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 100_000_000 else f"{size / 1e6:.1f} MB"


@dataclass(frozen=True)
class _DiscFacts:
    """What the file list of an Xbox disc says, read without trusting that the file is whole."""

    size: int
    needed: int = 0                       # where the last game file ends; more than ``size`` = the copy stopped early
    title: DiscTitle | None = None
    region: int | None = None
    xbox360: bool = False
    listed: bool = False                  # the list of files could be read
    container: str = ""                   # what it is when it is no Xbox disc at all


def _disc_facts(path: Path, base: int | None = None, no_xbox_disc: str = "") -> _DiscFacts | None:
    """``base``: where the game partition starts, when that is known. ``no_xbox_disc``: the reader's words when there is none
    (looking for one means searching a gigabyte, so it is not done twice)."""
    xiso, descriptor = _xdvdfs_module(), _open_readonly(path)
    if xiso is None or descriptor is None:
        return None
    try:
        size = os.fstat(descriptor).st_size
        head = xiso.pread(descriptor, 16, 0)
        packed = next((name for magic, name in _PACKED_MAGIC if head.startswith(magic)), "")
        if packed:
            return _DiscFacts(size, container=packed)
        if no_xbox_disc:
            return _DiscFacts(size, container=no_xbox_disc)
        if base is None:
            base = xiso.locate_xdvdfs_base(descriptor, size)
        try:    # the reader refuses a file that ends past the end of the disc, so it is told of a bigger one: that is the finding
            entries, _ = xiso.parse_xdvdfs(descriptor, max(size, 1 << 36), base)
        except Exception:  # noqa: BLE001 -- the list of files itself is cut off or damaged
            return _DiscFacts(size)
        files = [entry for entry in entries.values() if not entry.attributes & 0x10]
        needed = max((entry.byte_offset + entry.size for entry in files), default=0)
        title = region = None
        entry = entries.get("default.xbe")
        if entry is not None and entry.size >= 0x1000 and entry.byte_offset + entry.size <= size:
            def read_at(offset: int, length: int) -> bytes:
                return xiso.read_exact(descriptor, entry.byte_offset + offset, length)
            head = read_at(0, 0x1000)
            title = _title_from_xbe(head, read_at, entry.size)
            if title is not None:
                certificate = (struct.unpack_from("<I", head, _XBE_CERTIFICATE_ADDRESS)[0]
                               - struct.unpack_from("<I", head, _XBE_BASE_ADDRESS)[0])
                region = struct.unpack("<I", read_at(certificate + _CERT_REGION, 4))[0]
        return _DiscFacts(size, needed=needed, title=title, region=region, listed=True,
                          xbox360=entry is None and "default.xex" in entries)
    except (OSError, ValueError, struct.error, RuntimeError):
        return None
    finally:
        os.close(descriptor)


def _container_words(name: str, container: str) -> str:
    for word in ("ZIP", "RAR", "7-Zip", "gzip"):
        if f"This is a {word}" in container:
            return f'"{name}" is really a {word} file, whatever its name says. Unpack it first, then choose the .iso inside.'
    if container in ("CSO", "CCI", "CHD"):
        return (f'"{name}" is a shrunken game file ({container}). The Studio needs the full one. Turn it back into an .iso '
                "(4 to 8 GB) first, then choose that.")
    console = ("PlayStation 3" if "PlayStation 3" in container else "PlayStation 2" if "PlayStation" in container
               else "Xbox 360" if "Xbox 360" in container else "")
    if console:
        return f'"{name}" is a {console} game. The Studio needs ESPN NFL 2K5 for the first Xbox.'
    return f'"{name}" is not an NFL 2K5 game file. Choose the file that ends in .iso (usually 4 to 8 GB).'


def refused_disc(path: str | Path, *, original: bool = False) -> tuple[str, str] | None:
    """Why this file can't be the NFL 2K5 disc the Studio needs, in plain words, plus the technical reason; else None.

    Always stopped: no game file at all, a copy that stopped early, a damaged one. ``original`` (the first page, and the
    Studio's own "open game disc") also stops another game, another region's version, an already modified disc and a dump with
    files left out: nothing can be made from those.
    """
    from . import nfl2k5_disc_identity as identity
    target = Path(path)
    name = target.name or str(target)
    if target.is_dir():
        return (f'"{name}" is a folder. The installer needs the single NFL 2K5 game file that ends in .iso '
                "(usually 4 to 8 GB). A folder of game files has to be made into one .iso file first.", f"Folder: {target}")
    suffix = target.suffix.casefold()
    if suffix in (".zip", ".7z", ".rar"):
        return f'"{name}" is a {suffix} file. Unzip it first, then choose the .iso inside.', f"File: {target}"
    if suffix in _UNFINISHED:
        return f'"{name}" has not finished downloading or copying. Wait until it is done, then choose the .iso.', f"File: {target}"
    try:
        found, broken = identity.identify(target), ""
    except Exception as exc:  # noqa: BLE001 -- the facts below say what it is
        found, broken = None, str(exc)
    facts = _disc_facts(target, base=None if found is None else found.partition_base,
                        no_xbox_disc=found.detail if found is not None and found.kind == identity.KIND_NOT_A_DISC else "")
    lines = [str(target)] + ([found.headline, found.detail] if found is not None else [broken])
    if facts is None:
        return (f'"{name}" can\'t be opened right now. Another program may be using it (a download, an unpacker, an emulator), '
                "it may be only in the cloud (OneDrive), or its drive is not connected. Then choose it again.",
                "\n".join(lines))
    lines.append(f"File size {facts.size:,} bytes; the game files end at {facts.needed:,}. Title {facts.title}, region {facts.region}.")
    details = "\n".join(lines)
    if facts.container:
        return _container_words(name, facts.container), details
    if facts.needed > facts.size:
        return (f'"{name}" is not complete. It is {_gigabytes(facts.size)}, and the game in it needs {_gigabytes(facts.needed)}. '
                "The copy or download stopped early. Get the whole file, then choose it again.", details)
    if found is None or not facts.listed:
        return (f'"{name}" is an Xbox disc, but it is damaged or cut off: its list of files can\'t be read. '
                "Copy it again from your disc, then choose it again.", details)
    if not original:
        return None
    if found.kind == identity.KIND_STUDIO_BUILT:
        return (f'"{name}" is a disc that was already made with the 2K5 Mod Studio. '
                f"It can't be updated here. {WANTED_DISC}"), details
    title = facts.title
    ours = title is not None and title.title_id == NFL2K5_TITLE_ID
    if title is not None and ((ours and facts.region is not None and not facts.region & _REGION_USA)
                              or (not ours and "NFL 2K5" in title.title_name.upper())):
        return (f'"{name}" is NFL 2K5, but the version for another part of the world (Europe, for example). {WANTED_DISC}', details)
    if found.kind == identity.KIND_MODIFIED:
        changed = [words for file, words in (("default.xbe", "the game program (default.xbe)"),
                                             ("vc_53450030/0", "the rosters (vc_53450030/0)"))
                   if found.files.get(file, {}).get("retail") is False]
        part = f" Changed in it: {' and '.join(changed)}." if changed else ""
        return f'"{name}" is NFL 2K5, but another mod or roster is already on it.{part} {WANTED_DISC}', details
    if not {"default.xbe", "vc_53450030/0"} <= found.files.keys():
        if facts.xbox360:
            return f'"{name}" is an Xbox 360 game. {WANTED_DISC}', details
        if ours:
            return (f'"{name}" is NFL 2K5, but the game data is missing (folder vc_53450030). Copy the whole disc again as one '
                    "full .iso.", details)
        called = f": {title.title_name}" if title is not None and title.title_name else ""
        return f'"{name}" is an Xbox disc of another game{called}. {WANTED_DISC}', details
    short = [file for file, _offset, _size in identity.RETAIL_LAYOUT if not found.files.get(file, {}).get("retail_size_ok")]
    if short:       # the install compares every file of the disc, so it would refuse this one too, after the download
        return (f'"{name}" is NFL 2K5, but not the whole disc. Missing, or not in the original size: {", ".join(short[:3])}'
                f'{" and more" if len(short) > 3 else ""}. Dump your own disc again as one full .iso, with a tool or '
                "setting that leaves nothing out. If you made the .iso from a game folder, the folder needs these files "
                "too: copy them from your disc, then make the .iso again.",
                details + f"\nMissing, or not in the original size: {', '.join(short)}")
    return None


# --------------------------------------------------------------- stray scorebug folder in the source cache
# Since beta 59 the scorebug art writers (nfl2k5_scorebug_source_art: preview_mockup, resolve_art,
# remember_retail_scne, cache marker) keep their files in <cache root>/<pinned retail SHA-256>/derived/scorebug
# whatever disc they read, creating that folder when it is missing. Before the retail image has been indexed
# that leaves a folder with no cache.json, and indexing the retail image then stops with "The cache folder
# contains unrecognized files ... Move that folder aside and open the disc again." The index callers go through
# ``index_healing``, which does that for the user, and only when (1) the disc being indexed IS the pinned retail
# image (exact size, then its SHA-256), (2) the folder is exactly what those writers leave, so index() would refuse.
# Otherwise it only reads. It uses no-replace renames and rmdir of emptied folders; it never deletes a file.
_SCOREBUG_FILES = frozenset((
    "cache.json",                 # the art cache marker (inside derived/scorebug, not the index marker)
    "score_bug_retail.scne",      # remember_retail_scne
    "preview_espn.png",           # the beta 59/60 mockup
    "score_buga_modern.png", "shield_espn_modern.png", "digital_font_modern.png",   # resolve_art
))
_SCOREBUG_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"preview_[A-Za-z0-9_.-]{1,64}\.png",            # preview_reference_v7.png (beta 61), preview_<VERSION>.png (62+)
    r"\.reference-[A-Za-z0-9_]{1,32}\.png",          # preview_mockup's mkstemp staging file (61+)
    r"\.[0-9a-f]{12}(?:\.tmp|\.png)",                # platform_compat.temporary_sibling staging files (61+)
    r"\.partial-[0-9]{1,10}-[A-Za-z0-9_.-]{1,64}",   # the beta 59/60 staging files
))
_ASIDE_INFIX = ".scorebug-aside-"


def _scorebug_file_name(name: str) -> bool:
    return name in _SCOREBUG_FILES or any(pattern.fullmatch(name) for pattern in _SCOREBUG_PATTERNS)


def _lstat(path: Path) -> os.stat_result | None:
    try:
        return os.lstat(path)
    except OSError:
        return None


def _real_directory(path: Path) -> bool:
    """One lstat: a directory that is not a symlink, junction or other reparse point."""
    from . import platform_compat
    info = _lstat(path)
    return info is not None and stat.S_ISDIR(info.st_mode) and not platform_compat._is_link_or_reparse(info)


def _real_file(path: Path) -> bool:
    """One lstat: a regular file that is not a symlink or (Windows) any reparse point."""
    from . import platform_compat
    info = _lstat(path)
    return info is not None and stat.S_ISREG(info.st_mode) and not platform_compat._is_link_or_reparse(info)


def stray_scorebug_files(folder: Path) -> list[Path] | None:
    """The files of ``folder`` when it is exactly a folder the scorebug writers left, else ``None``.

    Read only. ``folder`` must be a real directory (no link or junction) holding nothing but ``derived``, which
    holds nothing but ``scorebug``, which holds only regular files with the writers' names. The writers' own
    folder chain before any file (``folder``, ``folder/derived`` or ``folder/derived/scorebug`` empty) gives ``[]``.
    An indexed entry (it has cache.json at its top) and anything else give ``None``.
    """

    try:
        level = folder
        for only in ("derived", "scorebug"):
            if not _real_directory(level):
                return None
            names = os.listdir(level)
            if not names:
                return []
            if names != [only]:
                return None
            level = level / only
        if not _real_directory(level):
            return None
        files = []
        for name in sorted(os.listdir(level)):
            if not _scorebug_file_name(name) or not _real_file(level / name):
                return None
            files.append(level / name)
        return files
    except OSError:
        return None


def _indexed_entry(folder: Path) -> bool:
    return _real_directory(folder) and _real_file(folder / "cache.json")


def _remove_empty(folder: Path) -> None:
    """rmdir the recognised levels of an emptied set-aside folder; a missing level is skipped."""
    for level in (folder / "derived" / "scorebug", folder / "derived", folder):
        try:
            os.rmdir(level)
        except FileNotFoundError:
            continue
        except OSError:
            return


def _merge_scorebug_files(aside: Path, entry: Path) -> None:
    """Move a set-aside folder's files into ``entry``/derived/scorebug (only free names), then rmdir what is empty.

    Nothing happens to ``aside`` unless it is still exactly a stray scorebug folder.
    """
    from . import platform_compat
    files = stray_scorebug_files(aside)
    if files is None:
        return
    pending = [path for path in files if not os.path.lexists(entry / "derived" / "scorebug" / path.name)]
    if pending:
        level = entry
        for part in ("derived", "scorebug"):
            level = level / part
            if not os.path.lexists(level):
                try:
                    platform_compat.create_private_directory(level, exist_ok=True)
                except OSError:
                    return
            if not _real_directory(level):
                return
            platform_compat.harden_private_directory(level)
        for path in pending:
            target = entry / "derived" / "scorebug" / path.name
            if os.path.lexists(target):
                continue
            try:
                platform_compat.publish_no_replace(path, target)
            except (OSError, platform_compat.NoReplacePublishUnavailable):
                continue
    _remove_empty(aside)


def _put_back(aside: Path, final: Path) -> None:
    from . import platform_compat
    try:
        if not _real_directory(final.parent):
            return
        if _indexed_entry(final) or stray_scorebug_files(final) is not None:
            _merge_scorebug_files(aside, final)
        elif not os.path.lexists(final):
            try:
                platform_compat.publish_no_replace(aside, final, is_directory=True)
            except (OSError, platform_compat.NoReplacePublishUnavailable):
                # Something took the name meanwhile (an index, a scorebug writer): join it if it is one of ours.
                if _indexed_entry(final) or stray_scorebug_files(final) is not None:
                    _merge_scorebug_files(aside, final)
        # Anything else at that name: the set-aside folder stays where it is, untouched (adopted later, see below).
    except Exception:  # noqa: BLE001 - never turn a finished (or failed) index into a different error
        pass


def _is_pinned_retail(source: Path, progress) -> bool:
    """Whether ``source`` is the pinned retail image: exact size first (one stat), then its SHA-256 (a full read)."""
    from .nfl2k5_source_cache import SOURCE_SHA256, SOURCE_SIZE
    try:
        info = os.stat(Path(source).expanduser())
    except OSError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_size != SOURCE_SIZE:
        return False
    hashed = (lambda done, total: progress("Checking your game file", done, total)) if progress else None
    try:
        digest, _size = sha256_file(Path(source).expanduser(), hashed)
    except (OSError, ValidationError):
        return False
    return digest == SOURCE_SHA256


def _set_aside(cache_root: Path, source: Path, progress=None) -> tuple[Path, Path] | None:
    """Rename a stray scorebug folder aside, only for an index of the pinned retail image that it would block."""
    from . import platform_compat
    from .nfl2k5_source_cache import SOURCE_SHA256
    if not _real_directory(cache_root):
        return None
    final = cache_root / SOURCE_SHA256
    if stray_scorebug_files(final) is None:
        return None                         # nothing at the name, an indexed entry, or not ours: read only
    if not _is_pinned_retail(source, progress):
        return None                         # another disc indexes under its own name: the folder cannot block it
    if not _real_directory(cache_root) or stray_scorebug_files(final) is None:
        return None                         # it changed during the full-disc hash (another window indexed): leave it
    import uuid
    aside = cache_root / f".{SOURCE_SHA256[:12]}{_ASIDE_INFIX}{uuid.uuid4().hex[:8]}"
    try:
        platform_compat.publish_no_replace(final, aside, is_directory=True)
    except (OSError, platform_compat.NoReplacePublishUnavailable):
        return None             # an open file inside (Windows), a race, a volume without no-replace: do nothing
    if stray_scorebug_files(aside) is None:
        # It changed between the check and the rename: only ever put the whole folder back at a free name.
        try:
            platform_compat.publish_no_replace(aside, final, is_directory=True)
        except Exception:  # noqa: BLE001 - it stays aside, untouched
            pass
        return None
    return aside, final


def _adopt_leftovers(cache_root: Path) -> None:
    """After the pinned entry is indexed: merge set-aside folders a crashed heal left behind (only exact strays)."""
    from .nfl2k5_source_cache import SOURCE_SHA256
    final = cache_root / SOURCE_SHA256
    if not _real_directory(cache_root) or not _indexed_entry(final):
        return
    leftover = re.compile(re.escape(f".{SOURCE_SHA256[:12]}{_ASIDE_INFIX}") + r"[0-9a-f]{8}")
    try:
        names = [name for name in os.listdir(cache_root) if leftover.fullmatch(name)]
    except OSError:
        return
    for name in names:
        _merge_scorebug_files(cache_root / name, final)


def index_healing(source_cache, source, progress=None):
    """``source_cache.index(source, progress)``, healing a stray scorebug folder that would refuse the retail image.

    Read only unless the disc is the pinned retail image and the folder at its name is exactly a stray scorebug
    folder. Per open that costs one lstat of the cache root and of the pinned name when nothing is there; a few
    lstat/listdir calls when an entry or a folder is there; one stat of the disc when a stray folder is there; and
    one full read of the disc (SHA-256) only when the disc also has the retail image's exact size. Afterwards the
    files go into the new entry's derived/scorebug (only free names) and the emptied set-aside folders are removed
    with rmdir; when no entry was made the folder goes back under its own name. The index's own result or
    exception is returned or raised unchanged.
    """

    root = getattr(source_cache, "cache_root", None)
    moved = None
    if root is not None:
        try:
            moved = _set_aside(Path(root), Path(source), progress)
        except Exception as exc:  # noqa: BLE001 - any doubt: leave the folder and let index() say what it says
            if any(cls.__name__ == "BuildCancelled" for cls in type(exc).__mro__):
                raise                       # Cancel pressed during the disc check is control flow (build_steps.py)
            moved = None
    try:
        result = source_cache.index(source, progress)
    finally:
        if moved is not None:
            _put_back(*moved)
    if root is not None:
        try:
            _adopt_leftovers(Path(root))
        except Exception:  # noqa: BLE001
            pass
    return result
