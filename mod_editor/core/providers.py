"""Typed, allowlisted backend providers.

Registry command strings are descriptive evidence only.  Providers build their
own fixed argument vectors and never use a shell or accept arbitrary flags.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from typing import Callable, Iterator, Mapping, Protocol, Sequence

from . import platform_compat
from .capabilities import Capability, CapabilityRegistry, Classification
from .errors import ModEditorError, OutputRefusedError, ValidationError
from .model import GameId, SourceRecord


class ProviderError(ModEditorError):
    """A typed provider gate, command, build, or verification failed."""


class ProviderStage(str, Enum):
    PREFLIGHT = "PREFLIGHT"
    VALIDATE = "VALIDATE"
    BUILD = "BUILD"
    VERIFY = "VERIFY"
    COMPLETE = "COMPLETE"


@dataclass(frozen=True)
class ProviderEvent:
    stage: ProviderStage
    level: str
    message: str


ProviderEventCallback = Callable[[ProviderEvent], None]


@dataclass(frozen=True)
class ProviderRequest:
    capability_id: str
    game: GameId
    backend_project: Path
    source: SourceRecord
    output_xiso: Path
    manifest: Path
    artifact_dir: Path
    source_cache_root: Path | None = None
    audio_exact_inventory: Path | None = None
    audio_containment_inventory: Path | None = None


@dataclass(frozen=True)
class ProviderCommandResult:
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class ProviderRunResult:
    provider_id: str
    validated: bool
    built: bool
    independently_verified: bool
    validation: ProviderCommandResult | None
    build: ProviderCommandResult | None
    verification: ProviderCommandResult | None


class CommandRunner(Protocol):
    def run(
        self,
        argv: Sequence[str],
        cwd: Path,
        stage: ProviderStage,
        emit: ProviderEventCallback,
    ) -> ProviderCommandResult: ...


class SubprocessCommandRunner:
    """Run fixed argv with no shell, stdin, or inherited injection environment."""

    def run(
        self,
        argv: Sequence[str],
        cwd: Path,
        stage: ProviderStage,
        emit: ProviderEventCallback,
    ) -> ProviderCommandResult:
        fixed = tuple(os.fspath(value) for value in argv)
        # Provider modules are an integrity boundary.  An inherited LD_PRELOAD,
        # LD_AUDIT, GCONV_PATH, Python startup option, or tool-specific variable
        # could otherwise alter execution before the pinned Python bytes run.
        # These providers need no ambient credentials or user configuration.
        environment = {
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PATH": os.defpath,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }
        try:
            process = subprocess.Popen(
                fixed,
                cwd=cwd,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                shell=False,
            )
        except OSError as exc:
            raise ProviderError(f"Could not start typed provider: {exc}") from exc
        assert process.stdout is not None and process.stderr is not None
        messages: queue.Queue[tuple[str, str | None]] = queue.Queue()

        def pump(name: str, stream) -> None:
            try:
                for line in iter(stream.readline, ""):
                    messages.put((name, line))
            finally:
                stream.close()
                messages.put((name, None))

        threads = [
            threading.Thread(target=pump, args=("stdout", process.stdout), daemon=True),
            threading.Thread(target=pump, args=("stderr", process.stderr), daemon=True),
        ]
        for thread in threads:
            thread.start()
        completed_streams = 0
        stdout: list[str] = []
        stderr: list[str] = []
        while completed_streams < 2:
            name, line = messages.get()
            if line is None:
                completed_streams += 1
                continue
            if name == "stdout":
                stdout.append(line)
                emit(ProviderEvent(stage, "INFO", line.rstrip()))
            else:
                stderr.append(line)
                emit(ProviderEvent(stage, "WARNING", line.rstrip()))
        returncode = process.wait()
        for thread in threads:
            thread.join()
        return ProviderCommandResult(
            fixed, returncode, "".join(stdout), "".join(stderr)
        )


class TypedProvider(Protocol):
    provider_id: str
    capability_ids: frozenset[str]

    def preflight(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> None: ...

    def validate(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult: ...

    def build(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult: ...

    def verify(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult: ...


SourceHasher = Callable[[Path, Callable[[int, int], None] | None], tuple[str, int]]
ContainedSourceValidator = Callable[[Path], bool]


def _is_supported_nfl2k5_container(path: Path) -> bool:
    """Recheck the game inside a non-canonical NFL 2K5 disc container.

    Legal dumps of one Xbox disc can have different whole-file hashes and
    sizes.  The executable inside them cannot: :func:`contained_identity`
    hashes ``default.xbe`` and returns a match only for the reviewed USA retail
    revision.  Backends still bind every edited pack/span independently.
    """

    from .sources import contained_identity

    identity = contained_identity(path)
    return bool(
        identity is not None
        and identity.fingerprint_id == "nfl2k5-usa-retail-xiso"
        and identity.game == GameId.NFL2K5
        and identity.kind == "xiso"
    )


@dataclass(frozen=True)
class _PinnedPayload:
    relative: str
    payload: bytes
    identity: tuple[int, int]


def _read_pinned_payload(
    workspace: Path,
    relative: str,
    expected_sha256: str,
    label: str,
) -> _PinnedPayload:
    """Read one allowlisted file through a stable descriptor.

    Provider pins are an execution boundary, not merely a release checksum.  A
    multiply-linked file can be changed through an unseen alias, so it is
    rejected along with symlinks.  The descriptor and pathname identities are
    compared before and after the complete bounded read.
    """

    relative_path = Path(relative)
    if (
        relative_path.is_absolute()
        or not relative_path.parts
        or any(part in {"", ".", ".."} for part in relative_path.parts)
    ):
        raise ProviderError(f"Allowlisted {label} path is not a safe relative path")
    root = workspace.resolve(strict=True)
    parent = root
    for component in relative_path.parts[:-1]:
        parent /= component
        try:
            parent_info = parent.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(f"Allowlisted {label} parent is missing: {parent}") from exc
        if not stat.S_ISDIR(parent_info.st_mode) or stat.S_ISLNK(parent_info.st_mode):
            raise ProviderError(f"Allowlisted {label} parent must be a non-symlink directory")
    path = root / relative_path
    try:
        supplied = path.lstat()
    except FileNotFoundError as exc:
        raise ProviderError(f"Allowlisted {label} is missing: {relative}") from exc
    if (
        not stat.S_ISREG(supplied.st_mode)
        or stat.S_ISLNK(supplied.st_mode)
        or supplied.st_nlink != 1
        or not 0 < supplied.st_size <= 16 * 1024 * 1024
    ):
        raise ProviderError(
            f"Allowlisted {label} must be a bounded, singly-linked regular file"
        )
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
    )
    try:
        opened = os.fstat(descriptor)
        identity = (opened.st_dev, opened.st_ino)
        if (
            not stat.S_ISREG(opened.st_mode)
            or opened.st_nlink != 1
            or identity != (supplied.st_dev, supplied.st_ino)
            or opened.st_size != supplied.st_size
        ):
            raise ProviderError(f"Allowlisted {label} changed before its pinned read")
        chunks: list[bytes] = []
        remaining = opened.st_size
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            if not chunk:
                raise ProviderError(f"Allowlisted {label} shortened during its pinned read")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise ProviderError(f"Allowlisted {label} grew during its pinned read")
        current = path.lstat()
        if (
            not stat.S_ISREG(current.st_mode)
            or stat.S_ISLNK(current.st_mode)
            or current.st_nlink != 1
            or (current.st_dev, current.st_ino, current.st_size)
            != (opened.st_dev, opened.st_ino, opened.st_size)
        ):
            raise ProviderError(f"Allowlisted {label} pathname changed during its pinned read")
        payload = b"".join(chunks)
    finally:
        os.close(descriptor)
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProviderError(f"Allowlisted {label} hash changed")
    return _PinnedPayload(relative, payload, identity)


def _validate_pin_set(
    workspace: Path,
    pins: Mapping[str, str],
    label: str,
) -> None:
    if not pins:
        raise ProviderError(f"Allowlisted {label} pin set is empty")
    for relative, expected in pins.items():
        _read_pinned_payload(workspace, relative, expected, f"{label} file {relative}")


def _write_staged_payload(path: Path, payload: bytes) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        0o400,
    )
    try:
        opened = os.fstat(descriptor)
        identity = (opened.st_dev, opened.st_ino)
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            raise ProviderError("Pinned execution bundle created a non-regular file")
        cursor = 0
        while cursor < len(payload):
            written = os.write(descriptor, payload[cursor:])
            if written <= 0:
                raise ProviderError("Short write while staging a pinned execution bundle")
            cursor += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    current = path.lstat()
    if (
        not stat.S_ISREG(current.st_mode)
        or stat.S_ISLNK(current.st_mode)
        or current.st_nlink != 1
        or (current.st_dev, current.st_ino, current.st_size)
        != (identity[0], identity[1], len(payload))
    ):
        raise ProviderError("Pinned execution bundle pathname changed during staging")
    return identity


def _verify_staged_payload(
    path: Path,
    identity: tuple[int, int],
    expected_sha256: str,
    label: str,
) -> None:
    try:
        supplied = path.lstat()
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
    except OSError as exc:
        raise ProviderError(f"Pinned {label} execution bundle changed while running") from exc
    try:
        opened = os.fstat(descriptor)
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
            or opened.st_nlink != 1
            or (supplied.st_dev, supplied.st_ino) != identity
            or (opened.st_dev, opened.st_ino) != identity
        ):
            raise ProviderError(f"Pinned {label} execution bundle changed while running")
        digest = hashlib.sha256()
        completed = 0
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            completed += len(block)
            if completed > 16 * 1024 * 1024:
                raise ProviderError(f"Pinned {label} execution bundle changed while running")
            digest.update(block)
        current = path.lstat()
        if (
            current.st_nlink != 1
            or (current.st_dev, current.st_ino, current.st_size)
            != (opened.st_dev, opened.st_ino, completed)
            or digest.hexdigest() != expected_sha256
        ):
            raise ProviderError(f"Pinned {label} execution bundle changed while running")
    finally:
        os.close(descriptor)


#: The most evidence bytes a provider bundle mirrors (Test fix 12/10). Only the developer workbench and release gates
#: stage bundles (the shipped Qt Studio never does), and their evidence roots are well under 1.5 GiB; past this the run
#: is refused in plain words instead of filling %TEMP%.
EVIDENCE_TREE_LIMIT_BYTES = 4 * 1024 ** 3
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _is_link_or_junction(path: Path, info: os.stat_result | None = None) -> bool:
    """A symlink, a Windows junction or any other reparse point (Python does not report a junction as S_ISLNK)."""
    info = path.lstat() if info is None else info
    if stat.S_ISLNK(info.st_mode):
        return True
    if getattr(info, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(is_junction and is_junction())


def _materialize_readonly_tree(source: Path, destination: Path, label: str, _budget: list[int] | None = None) -> None:
    """Expose read-only evidence without requiring symlink privileges.

    Never follows a link: a symlink, junction or other reparse point at any level is refused (Test fix 12/10: under Wine
    a self-referential directory link was followed and mirrored 91 GB into the temporary folder; on Windows a junction is
    not S_ISLNK). The whole tree is bounded by EVIDENCE_TREE_LIMIT_BYTES."""

    budget = [EVIDENCE_TREE_LIMIT_BYTES] if _budget is None else _budget
    if _is_link_or_junction(source):
        raise ProviderError(
            f"Pinned {label} evidence root must be a non-symlink directory"
        )
    destination.mkdir(parents=True, exist_ok=True)
    if not destination.is_dir() or destination.is_symlink():
        raise ProviderError(
            f"Pinned {label} evidence destination has an invalid type"
        )
    for child in source.iterdir():
        child_info = child.lstat()
        if _is_link_or_junction(child, child_info):
            raise ProviderError(
                f"Pinned {label} evidence child must not be a symlink or junction: {child}"
            )
        child_destination = destination / child.name
        if stat.S_ISDIR(child_info.st_mode):
            _materialize_readonly_tree(child, child_destination, label, budget)
            continue
        if not stat.S_ISREG(child_info.st_mode):
            raise ProviderError(
                f"Pinned {label} evidence child is not a regular file"
            )
        budget[0] -= child_info.st_size
        if budget[0] < 0:
            raise ProviderError(
                f"Pinned {label} evidence under {source.parent} is larger than "
                f"{EVIDENCE_TREE_LIMIT_BYTES // 1024 ** 3} GiB; move large files (such as an extracted game dump) out "
                "of the Studio's reports/extracted folders, then run it again"
            )
        if child_destination.exists():
            continue
        try:
            os.link(child, child_destination)
        except (OSError, NotImplementedError, AttributeError):
            shutil.copyfile(child, child_destination)
        if child_destination.stat().st_size != child_info.st_size:
            child_destination.unlink(missing_ok=True)
            raise ProviderError(
                f"Pinned {label} evidence copy has the wrong size: {child}"
            )


@contextmanager
def _pinned_execution_bundle(
    workspace: Path,
    pins: Mapping[str, str],
    entry_module: str,
    label: str,
) -> Iterator[Path]:
    """Yield an executable copy made only from freshly verified module bytes.

    Every local import in a provider's reviewed closure is copied into a private
    temporary tree. The backend therefore executes the bytes that were hashed,
    even if an original workspace pathname changes after pinning. Read-only
    evidence roots are materialized as hard-linked files when possible and
    copied when the source and temporary directory are on different
    filesystems; neither route needs Windows administrator rights.
    """

    if entry_module not in pins:
        raise ProviderError(f"Pinned {label} entry module is absent from its closure")
    payloads = {
        relative: _read_pinned_payload(
            workspace, relative, expected, f"{label} file {relative}"
        )
        for relative, expected in pins.items()
    }
    with tempfile.TemporaryDirectory(prefix="vc-provider-") as temporary:
        bundle_root = Path(temporary)
        staged: dict[Path, tuple[tuple[int, int], str]] = {}
        for relative, pin in payloads.items():
            destination = bundle_root / relative
            identity = _write_staged_payload(destination, pin.payload)
            staged[destination] = (identity, hashlib.sha256(pin.payload).hexdigest())
        canonical_workspace = workspace.resolve(strict=True)
        for evidence_root in ("reports", "extracted"):
            source = canonical_workspace / evidence_root
            destination = bundle_root / evidence_root
            try:
                evidence_info = source.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(evidence_info.st_mode) or stat.S_ISLNK(
                evidence_info.st_mode
            ):
                raise ProviderError(
                    f"Pinned {label} evidence root must be a non-symlink directory"
                )
            _materialize_readonly_tree(source, destination, label)
        entry = bundle_root / entry_module
        try:
            yield entry
        finally:
            for path, (identity, expected) in staged.items():
                _verify_staged_payload(path, identity, expected, label)


class Nfl2k5UnifiedVisualProvider:
    provider_id = "nfl2k5-unified-visual-v1"
    capability_ids = frozenset({
        "nfl2k5.audio.fixed_audo_wav",
        "nfl2k5.audio.ausb_fixed_range_wav",
        "nfl2k5.crib.assets",
        "nfl2k5.uniforms.all_visual",
    })
    backend_module = "tools/nfl2k5_visual_mod_project.py"
    backend_command = (
        "python3 tools/nfl2k5_visual_mod_project.py build --project <project.json> "
        "--source-xiso <retail.xiso.iso> --output-xiso <new.xiso.iso> "
        "--manifest <manifest.json> --artifact-dir <artifact-dir>"
    )
    backend_module_sha256 = "e151e17768ec1f683097a91cc9813ec733598a6f6953e332736dc655ed86fcb2"
    module_pins: Mapping[str, str] = {
        "mod_editor/core/nfl2k5_defense_lint.py": "11863cffaf5250b3c150432b1f74d9f6115e6603fcc6d7a3e6127b9ebb6e2756",
        "mod_editor/core/nfl2k5_field_line_stripes.py": "ae030b79f83fb9674418b7a3b79d0c2951e5e7ba08456c2118510d8bf041057e",
        "mod_editor/core/nfl2k5_espn25_fields.py": "f836437dac7d5da79310e072fc4387deab7f51f5c8202f9a28dd8d2f1fb7357a",
        "mod_editor/core/nfl2k5_super_bowl_walls.py": "636c6b4c8a2eb11ca06f45e405085e2fdd1c3776c8e80860f3aa225b8d5cb750",
        "mod_editor/core/nfl2k5_super_bowl_fields.py": "aad9b09b50838e8645e6b4941ae3aade6aa30beeeea13dea64800b09c7b481a8",
        "mod_editor/core/nfl2k5_super_bowl_hosts.py": "ffbfc243f0bbd8de943b83cb0ebcbd2d5629a5d60e0649060c8ec9d9f1408796",
        "mod_editor/core/nfl2k5_playoff_field_art.py": "3c221568b1e42a6ea81d5f1fde31a2b2514fe6e93739a09e227e3cf64999b1ef",
        "mod_editor/core/nfl2k5_era_ball.py": "045771700c4d9ba449ada7a16f10f69c5e0dd035e14edd09f59a690309874936",
        "mod_editor/core/nfl2k5_midfield_centre.py": "098a9e5a9b261fa72aff9deb42bcc22a99cd3c161de19a4f2cea88d334623d1d",
        "mod_editor/core/exact_math.py": "31b977deeda09cbb68dcde7561ea54c9ebfad2cb4ff74f6601d681e3f4d68564",
        "mod_editor/core/nfl2k5_allegiant_model.py": "e68fcda3280f0850917625d67b8eb339058c51ddb4d1a39e9c61e73209584e16",
        "mod_editor/core/nfl2k5_allegiant_venue.py": "dd83a9111d4156b3384f57a371321cb2e1499efd9dd1eefba86180a2f3c8722d",
        "mod_editor/core/nfl2k5_att_model.py": "3e56a341f9ab8a9974b2e219c6a73f51f4b772da4f95a6c7faf9f903727abd6f",
        "mod_editor/core/nfl2k5_att_venue.py": "8b2ffc6f8bcf7459dc74047a055086073db5f53764a511df4621cbbb4e0460b7",
        "mod_editor/core/nfl2k5_board_kit.py": "50dbd9bd815e191f807c3b8b77580cda76e21ba8fab614ca15d1ffb3fb51657c",
        "mod_editor/core/nfl2k5_everbank_model.py": "3ca3322789b96876cf70bdb815bf209961a3db89045449437183097bbad4984d",
        "mod_editor/core/nfl2k5_everbank_venue.py": "c9800b21db596449d88efb36e3308db953ad8c8a840090e15ccfef4f98451a8c",
        "mod_editor/core/nfl2k5_gillette_model.py": "1ccc78c864663da6ff6341fe896afeec28b39fe6997e0e91461c63e5bea90343",
        "mod_editor/core/nfl2k5_gillette_venue.py": "b6ae133fce7d2e2e2aad8c5294ccc0457c0ed987c17b5e6915b5cc13e4b0e08c",
        "mod_editor/core/nfl2k5_hard_rock_model.py": "175008222c1d05d2c8ceebcb3d55f79ec3316fa22d628d60fa4f4a40e8ca866b",
        "mod_editor/core/nfl2k5_hard_rock_venue.py": "c94f5e0986ce307ace72f74272da8647bee54296964daa63679932ee66cc47ee",
        "mod_editor/core/nfl2k5_highmark_model.py": "b5eae83b3344020d542eec856a19b2518bc66b7097e46ad2ca522a3510782044",
        "mod_editor/core/nfl2k5_highmark_venue.py": "caf65f301a9f0c1e97bbc76736fd88188c236b98a002157d5998d40392dce46f",
        "mod_editor/core/nfl2k5_lambeau_model.py": "73185673906c2149fdbf05db20a7191583d3323b509df94c5475c23858faff26",
        "mod_editor/core/nfl2k5_lambeau_venue.py": "6e66f5f4872438c13d3d77df0980e5b3b76c7851601b449a093d546482b39af8",
        "mod_editor/core/nfl2k5_levis_model.py": "73ad281f18b3b09fd418748542908206e31af257c4ca95d841cfad3e5763b383",
        "mod_editor/core/nfl2k5_levis_venue.py": "6f6e2c5ce5d2d38a13e3a73c1f7e827829b921813671e155a7d8f1d26354ad87",
        "mod_editor/core/nfl2k5_lucas_oil_model.py": "851a40c89557e4c514f337c2df99bb7be227fbd8f614eccd8e397f61ba3633d2",
        "mod_editor/core/nfl2k5_lucas_oil_venue.py": "106be9ee3376742f2ca9caddf6467f5ccd88f74955010936666047e0c54e1bac",
        "mod_editor/core/nfl2k5_mercedes_benz_model.py": "2ce19b5e5b690077cef20e4484595a44750296fcf44d3ca96e5e7bf0ac8a1d9a",
        "mod_editor/core/nfl2k5_mercedes_benz_venue.py": "a35ced58f2c17e3eb0a088a79ddbcfbbd47a8d40b59d79af84a83051f39b2d21",
        "mod_editor/core/nfl2k5_metlife_crowd.py": "ff42efdd0aace6a5622119e9a265329a4865f7365d74c54d1d70a7989e3d1be9",
        "mod_editor/core/nfl2k5_metlife_model.py": "6a34cc1fad1c70cc01f3f0ac09a38d50e2f291280c5fa36c4e31f4ffe27846fe",
        "mod_editor/core/nfl2k5_model_fan_art.py": "88a80029a7df36c052b468faaddf774dfc0b1493c4fe0a53482c6111bc09a89f",
        "mod_editor/core/nfl2k5_modern_metlife.py": "9193ec94f5c6f9db7eda494623e9bad26b049af011dd989fc51f8afec76c21e9",
        "mod_editor/core/nfl2k5_modern_surfaces.py": "fe449cb1d5b88f63b7a09445bb5699e682d2203d46551ccfc66ab28b5e44dee1",
        "mod_editor/core/nfl2k5_broadcast_greens.py": "b208c7f074491457ad37351f1afa72ea0d946da7368ec3cbab863ea141c0c76b",
        "mod_editor/core/nfl2k5_modern_venues_2026.py": "67c3af6db114ce50c7ae501df1512c479f2600dbe518f38d959405cafd226a2b",
        "mod_editor/core/nfl2k5_scne_builder.py": "9e8ed82c1f11ea49680181a2ac20c68f604d2c063c05a00f067f9f256ef4dc9c",
        "mod_editor/core/nfl2k5_sofi_crowd.py": "a3d8c12bf3da19bc35ab115c7e04220b5fd5e36e8ba272c91c9ac2b156c106dc",
        "mod_editor/core/nfl2k5_sofi_model.py": "eb3332c06f7f1755c6aa9627dec3fa4d0301ab1c93fc7322bc84a0ffaedc5eab",
        "mod_editor/core/nfl2k5_sofi_venue.py": "754b26053df033fd0f8265490eab5c8c780bac266142cc41f5695a4113eadb9b",
        "mod_editor/core/nfl2k5_stadium_environment.py": "643267942ddc8e4a32667080811e1734927645d545929855dd9fd64f2e75d62f",
        "mod_editor/core/nfl2k5_stadium_places.py": "4ce1e4138fd244bf93ccc255bca6d01021ad6ca953240f373a22ed55ed5387b3",  # b81: people and cloths clear of the new walls
        "mod_editor/core/nfl2k5_stadium_shadow.py": "ad5cea85c20ac80caa4c00bcb237e6701096254a9c5c3717e3fab3c05a39b87b",
        "mod_editor/core/nfl2k5_stadium_shared_art.py": "1c0b418320e0fd897f92fce84452c4e637204741d08c91e2e5b93fa184e01a90",
        "mod_editor/core/nfl2k5_state_farm_model.py": "6e73cf770973cfd3317627232aebec2feddcb749b4fae55c67458173679f8721",
        "mod_editor/core/nfl2k5_state_farm_venue.py": "05a3163dae06970f52263dda7994f798879843f915c5cba42b541584d26548c7",
        "mod_editor/core/nfl2k5_usbank_model.py": "d1d8fc83a33026b7a8341dbadd199c3aa2bf5d70c32c1245152da22853bfb2f9",
        "mod_editor/core/nfl2k5_usbank_venue.py": "388044c9675a4d76ac615772e6772b52f4107f3b93c76a9cc6f342e2a30901a0",
        "mod_editor/core/nfl2k5_anniversary_pack.py": "1a2cc0550e63860f7cfa7ed02600d4ab5e73a9439581c32571d52761c988f4f6",
        "mod_editor/core/nfl2k5_marks_store.py": "911a8b18e8bc3b058a71448b0f1bb73803323cf2c9cf1c654c4640087de8d3d6",
        "mod_editor/core/xdvdfs_compact.py": "952b4d1664d05916dc87f20af9b701b7ea4ae517d6026dacf17dbc04917dd8f2",
        "mod_editor/core/nfl2k5_moments_name.py": "8a7bb0d613e0bcbf6e83e826b30bd31f29b3d3d2fcde746b22f066fc91076c52",
        "mod_editor/core/nfl2k5_moment_venues.py": "3c152bcc6d697f480704d1f2d5b328939c4af52294d05e4e0258e599d3603757",
        "mod_editor/core/nfl2k5_historic_styles.py": "c30bbb5552067a48a2da27fbde684c49e30bdd6c1ab62d4168a82ca58af0fc27",
        "mod_editor/core/nfl2k5_uniform_slots.py": "6430c34ee1ff62489b049a83d379a420615f8ed1f490a8fa91541077f4f9d3a1",
        "mod_editor/core/nfl2k5_menu_icon_orientation.py": "c65452ffabcb8c234f1be76f313dd0274b88a1e047f2232d624190938af71dad",
        "mod_editor/core/nfl2k5_menu_icon_uf3.py": "63df869c5b997b67a6a39bbcd37d5638658f9b610cf0d3af69ab954c06797580",
        "mod_editor/core/nfl2k5_pants_hem_2026.py": "1913c573407ceef990a756057b0d498561628a12c939b2fc343c8bc6ab64dd55",
        "mod_editor/core/nfl2k5_glyph_fixes_2026.py": "dc7df2e9795dc46e2f59450214a41c1aed70d373c78fd73767e4bd33e9ff1ae9",
        "mod_editor/core/nfl2k5_menu_chiefs_2026.py": "c60f4b3f79672c299fa19515ece7477de1d15b3bfcc38911e35590682f612f77",
        "mod_editor/core/nfl2k5_menu_helmet_w2026.py": "13e3fac00b9de8f46b41462175072d602eed1c360e6469be864cfccbe6959383",
        "mod_editor/core/nfl2k5_era_rules_code.py": "a493d389359ac7f360b92a03b6713a2ffa8f41a31b1032e3f9824bf8f332499b",
        "mod_editor/core/nfl2k5_era_rules.py": "04e241106da995a014a7ac78120bb937134cb5721fb09f18833d2e9275ce3f90",
        "mod_editor/core/nfl2k5_stock_books.py": "8cd4892a138c2d224a22603eabb211b12994c4d053ce04ed46297d0dd7fae8c5",
        "mod_editor/core/nfl2k5_moment_gun_weight.py": "240772376fbb1696050500f845ea44298fa7eda2246e84ed41e3d230f365d36a",
        "mod_editor/core/nfl2k5_project_fit.py": "a0184fba0e2b544861fb127ee50f7492c29f9d0667963a492d5cda60fa8ea5fc",
        "mod_editor/core/nfl2k5_my_career_prospects.py": "d7da36f2375720792c29960553f6d51d0e585edee28f87bfa04f1cd8a8e9d989",
        "mod_editor/core/nfl2k5_rules_patch.py": "07589de43b12b8110ccf8895d9500c3abd4d5b5c14acde7b30f4469c2cc8db6b",
        "mod_editor/core/nfl2k5_coin_defer.py": "3b3d5284bf120d7609fd7356566a04fc3934e70838c89e08b33d86f223fb48e4",
        "mod_editor/core/nfl2k5_inbox_standings.py": "4f8d3d31e878a1584d8a0c21a9860a2dd746fdf0f50db383f4bf7ce53b28b19e",
        "mod_editor/core/nfl2k5_coin_defer_code.py": "f6278123d8eef6d73931c651677a3bc9bd21fa7244de45d431ca0400c5e4333d",
        "mod_editor/core/nfl2k5_coin_defer_code_b779.py": "fbbd7deef5b1d357a3a82d20c3685530b11585f9fa7e66c8c2a336ef4ac41821",  # b780 modes2: frozen beta-69 .. v0.9 RC revision
        "mod_editor/core/nfl2k5_coin_defer_code_b81.py": "ed79e4d547b3929f1e742c600629c4e262dfc4d1469ab902089acf6141785102",  # hotfix 81.2: frozen v0.10 and v0.10.1 revision
        "mod_editor/core/nfl2k5_coin_toss.py": "905285595b64631b189e6f765e695367376a5ee745968d897dd122ed79197c56",  # hotfix 81.2: the toss says what each answer gives
        "mod_editor/core/nfl2k5_coin_toss_code.py": "eec67d015c522b73b18c1623d5ecf64a4c2c394340980df8baa227956805c376",  # hotfix 81.2: its generated code
        "mod_editor/core/nfl2k5_decided_clock.py": "434c35b292636ecba72d2ca709558767ac42e5f699e43c5f0bcb5c9f023f122b",
        "mod_editor/core/nfl2k5_decided_clock_code.py": "8ff2ee4cb852f54709b535a1dfe9b6dfe0976b1104f7b25d41af03984830eb1f",
        "mod_editor/core/nfl2k5_decided_clock_code_b779.py": "519d35265dadabde1345dfcb876a0b3d81ab0b9bddc564bc48514e6ff65cb361",  # b780 modes2: frozen beta-69 .. v0.9 RC revision
        "mod_editor/core/nfl2k5_decided_clock_code_b811.py": "77db10e4a973b912f7b96538135dd030603931f79be606acf7f031bf059819e8",  # hf812: the frozen v0.9 to beta 81.1 revision, upgraded in place
        "mod_editor/core/nfl2k5_cpu_scrambles.py": "87142f365712ec721147a62ffef6cfd8dceb2f5f9ae4a34541485198cbcfbc4c",
        "mod_editor/core/nfl2k5_cpu_scrambles_code.py": "9ec8869027a0005c7ad9985da9f826ecc2bf35bb86473adc2c31be3863b7fef8",
        "mod_editor/core/audio_conform.py": "b71528aa23b6dca49bbe023477920661da77cd7c34610dc8f6962be3a0cc9156",
        "mod_editor/core/build_feedback.py": "510fc80b8b080761c54efa891383c10fbf8e84f274c8f787ec8194ac8ba36193",
        "mod_editor/core/build_io.py": "7e1e04876981fb08280560a03c19d61f2aa37fdac4a10c8db65e3fb5025d7887",
        "mod_editor/core/equipment_palette.py": "2886a97ef4dd0d2a2feedd2698dcd521ae64d8992e36d9f2e0fa121b37be6876",
        "mod_editor/core/equipment_reporting.py": "790bf6896f8f50caedf6ed5409b1aa0d759d0129886c8ba6c1000e7528496e6e",
        "mod_editor/core/equipment_staging.py": "eb236c79f9ac2a803ece15b0e5645b54dfa5ac89a9a618eb37ce17820f0bbc74",
        "mod_editor/core/errors.py": "1854a1f824952ced580cc01e6753b5cffa68cc01e61df9bef6b9bca800c840b5",
        "mod_editor/core/image_use.py": "041e4a510954403979c5d9126e81c4728412cb2f7d1a4e22628219c879fd5237",
        "mod_editor/core/json_stream.py": "5933752561dd8b519a301c18ec1d14f13a457f58e6ae337984f543ab2b0838b0",
        "mod_editor/core/metadata_cache.py": "fd84adbad4d14516e15a15096101343c5bf5ea547e6df7d87e057dddc1059486",
        "mod_editor/core/build_steps.py": "9ed4594b6f9822ecab9b468110e7a1b69a5e26a15c470b95728ae96123269d0b",  # b791-h3: step context and optional steps
        "mod_editor/core/mod_build.py": "eefb482af4ca1d2d64411d66b7fcad05eedd83a02c0f9f254583ef761970aa64",
        "mod_editor/core/build_choices.py": "393b8fd00542966c3ed633633a9f725fc6f5630a7da1a03573839c45972835d8",  # hotfix 81.2: what can still be taken out
        "mod_editor/core/nfl2k5_console_memory.py": "e22995092cb57b17ef9e644b7eb7b2e362a7d6c92ac882ca66a5d34025f82a90",  # b780-m64b: the 128 MB / 64 MB target (validate_plan)
        "mod_editor/core/web_access.py": "057b09841ad39ee1e34e8c1ad6eccbc1e9f76a46ec04172945e5858d80c85dee",  # hf812: softdrink_pack downloads through it
        "mod_editor/core/softdrink_pack.py": "181cace816301492bf2e7b2a862ec895a208fe6eaa68214f76288af5ae928710",  # b81: the release names the 64 MB texts point to
        "mod_editor/core/studio_inspection.py": "40849734a38f10606b011cae170b70a3f48c8b34e611f97e55a32922cbc1df82",  # b780 studio1: mod_build.inspect runs inside its validation memo
        "mod_editor/core/nfl2k5_disc_check.py": "ba746bb1041fc669082620fb6706c3f3ceecf346bcc6af0f386b383a1fa695d0",  # b780 studio1: the disc identity names a released SOFTDRINK disc from its list
        "mod_editor/core/model.py": "292f0c5444e32f5cea000fd3cabd6963d7d805a5434dcbc364a36ca2c0f0d228",
        "mod_editor/core/modpack.py": "af3582f40ad15adb436362911ba7f5f9925746556a732a50feaef1bd1f9be029",
        "mod_editor/core/modpack_files.py": "75d456b8c05da1863516c9eb49ce6c28920bcc52a032b9115804c073e3b32570",
        "mod_editor/core/modpack_ops.py": "a9d0528670ed13904f040a7408f43355d100be7a41939f3c4fdde6e63db48f0e",
        "mod_editor/core/nfl2k5_abilities_runtime.py": "2da3fafb3346bf30f93e848e391caafeef415a02d0ec1d0da81d328f6f97d6c9",
        "mod_editor/core/nfl2k5_tap_burst.py": "7dcbe2bcf02e19cdf18c2f58ec8974829c2b71333f94059171c5781fcc4e40b6",
        "mod_editor/core/nfl2k5_human_tap_burst.py": "2fd8388f5b120665c044cc2f7a4b6a4271fa95b0b5eff9aa8853cb2fbafc3136",
        "mod_editor/core/nfl2k5_abilities_runtime_code.py": "efb55d5e000379eea7ab1e48f5810256a18d0534125de20f9884c723aa4f554b",
        "mod_editor/core/nfl2k5_accel_ramp.py": "95014c753d46faed2e75e545d992794bb62965a9bbe6407057d3626395c6e862",
        "mod_editor/core/nfl2k5_accelerated_clock.py": "7197fd2a79554f5b81d59a2d8da873758b9d5108039bb5f15b390feff224a97b",
        "mod_editor/core/nfl2k5_accelerated_clock_code.py": "a6b6d9fd3f27c330ba9fb30a6bf561d559261e15d0c4844d11e684396143bd85",
        "mod_editor/core/nfl2k5_accelerated_clock_code_b811.py": "5e281430d352af103c747d7a6d7e4d7a375fe398ab469f03d8207bb036bcb534",  # hf812: the frozen beta 65 to 81.1 revision, upgraded in place
        "mod_editor/core/nfl2k5_animation.py": "2ae98a97fb78b06050a5bfc9ab8a838b30ea36d7a9514132893debe4441b44b6",
        "mod_editor/core/nfl2k5_animation_bones.py": "b82275d45fd4f0b34aaa4613e0ea266724f14270c9069650b5aded3a3f929eb8",
        "mod_editor/core/nfl2k5_animation_import.py": "6eea321d56d694235a7f1fc5ab1bee052592e1db39e9ab83cf7e4762cb850bff",
        "mod_editor/core/nfl2k5_animation_math.py": "2b0c8cd4f700a6426e6fc83d605f4db8d14488f2825acd540da0a79586a4ed7e",
        "mod_editor/core/nfl2k5_animation_xbe.py": "3a384b0e5c731e4ec4d11f78ad74223990b0130f99914d1bc5385d1d1da186ad",
        "mod_editor/core/nfl2k5_anniversary_kickoff.py": "1ec5a4e91264245b6f65908dc9d446f73f26b4dad3d5688b835517b991c1cce4",
        "mod_editor/core/nfl2k5_asset_io.py": "412918547d100b6458a34f5ebacfd0f5149cc38dabc4a45aa7180fd274e00395",
        "mod_editor/core/nfl2k5_audio_catalog.py": "be1dbafb7077a4aab9c8ce5ff9ba9f0c5da9dd54c86464b4d97304aaf44a4efc",
        "mod_editor/core/nfl2k5_audio_containment_fingerprints.py": "da564ae30a18e9bfc7a3006b2422bceef0d0078d3cb9a919671ade23eda5f146",
        "mod_editor/core/nfl2k5_audio_origin_authorization.py": "664e43a7d2bb7dfcccf328b622b5fe7be3f5510d03919c56fa85149d7d3ffb8d",
        "mod_editor/core/nfl2k5_audio_origin_preparation.py": "eb874cc84d5cc5752cbf46aa8150c8304b9a0ddbe58e28cb5b22c856c3326af5",
        "mod_editor/core/nfl2k5_audio_source_containment.py": "7d6770b74555c8febfc437306686a05fb8b5fb5cd87d2c1ae5c1ed98efeed063",
        "mod_editor/core/nfl2k5_audio_source_fingerprints.py": "b0531c08751258833a2d134b79409e46db3b6da1862e1520a03c303144cff1ca",
        "mod_editor/core/nfl2k5_audio_source_scan.py": "b8bb4eef4d6a94a072b5e1e5c87fc0a113e8269118ba4e5857cb89c9560950e8",
        "mod_editor/core/nfl2k5_audo_family_labels.py": "b4d699da1a1d58b32a1bbd0e49b62d69c9ae89a2c24d450a26d7b8831e49cef8",
        "mod_editor/core/nfl2k5_audo_fixed_slots.py": "7b63203e40b1410f04e0866bbe3ad91044fc06700f21a164b65cf8872638c32c",
        "mod_editor/core/nfl2k5_ausb_build_adapter.py": "138eccfa097da8005dca74d43c0a10808558c4a4f1702c31e8f009cc49a7ecc7",
        "mod_editor/core/nfl2k5_ausb_fixed_slots.py": "56a39ad842d3552dd26e2089d3c859cba8b59fd61701e63f2f9265db20422d4a",
        "mod_editor/core/nfl2k5_boot_logo.py": "9ee25b1fb49859951ba4780ec2b4a3d71773f7199d5a308338acf51f84bdb257",
        "mod_editor/core/nfl2k5_build_service.py": "8c6aac7b5c492a3bf6e99e21af32aecbae66f741dce42b5080193dd670aa7e19",
        "mod_editor/core/nfl2k5_build_settings.py": "71be52eb0fa4a9c11233cef5441a51709df564ca914ac90b7f547ce826045a5b",
        "mod_editor/core/nfl2k5_build_service.py": "8c6aac7b5c492a3bf6e99e21af32aecbae66f741dce42b5080193dd670aa7e19",
        "mod_editor/core/nfl2k5_midfield_art.py": "0081cac8d61dfdb5b37fd2122a5b20909038bc14edeb02ea0780b9729667be3b",
        "mod_editor/core/nfl2k5_split_endzone_art.py": "01e9cd8b4331fa2cda6acfcb781dd72958105b8bc141657bd767a9144c948aad",
        "mod_editor/core/exact_math.py": "31b977deeda09cbb68dcde7561ea54c9ebfad2cb4ff74f6601d681e3f4d68564",
        "mod_editor/core/nfl2k5_allegiant_model.py": "e68fcda3280f0850917625d67b8eb339058c51ddb4d1a39e9c61e73209584e16",
        "mod_editor/core/nfl2k5_allegiant_venue.py": "dd83a9111d4156b3384f57a371321cb2e1499efd9dd1eefba86180a2f3c8722d",
        "mod_editor/core/nfl2k5_att_model.py": "3e56a341f9ab8a9974b2e219c6a73f51f4b772da4f95a6c7faf9f903727abd6f",
        "mod_editor/core/nfl2k5_att_venue.py": "8b2ffc6f8bcf7459dc74047a055086073db5f53764a511df4621cbbb4e0460b7",
        "mod_editor/core/nfl2k5_board_kit.py": "50dbd9bd815e191f807c3b8b77580cda76e21ba8fab614ca15d1ffb3fb51657c",
        "mod_editor/core/nfl2k5_everbank_model.py": "3ca3322789b96876cf70bdb815bf209961a3db89045449437183097bbad4984d",
        "mod_editor/core/nfl2k5_everbank_venue.py": "c9800b21db596449d88efb36e3308db953ad8c8a840090e15ccfef4f98451a8c",
        "mod_editor/core/nfl2k5_gillette_model.py": "1ccc78c864663da6ff6341fe896afeec28b39fe6997e0e91461c63e5bea90343",
        "mod_editor/core/nfl2k5_gillette_venue.py": "b6ae133fce7d2e2e2aad8c5294ccc0457c0ed987c17b5e6915b5cc13e4b0e08c",
        "mod_editor/core/nfl2k5_hard_rock_model.py": "175008222c1d05d2c8ceebcb3d55f79ec3316fa22d628d60fa4f4a40e8ca866b",
        "mod_editor/core/nfl2k5_hard_rock_venue.py": "c94f5e0986ce307ace72f74272da8647bee54296964daa63679932ee66cc47ee",
        "mod_editor/core/nfl2k5_highmark_model.py": "b5eae83b3344020d542eec856a19b2518bc66b7097e46ad2ca522a3510782044",
        "mod_editor/core/nfl2k5_highmark_venue.py": "caf65f301a9f0c1e97bbc76736fd88188c236b98a002157d5998d40392dce46f",
        "mod_editor/core/nfl2k5_lambeau_model.py": "73185673906c2149fdbf05db20a7191583d3323b509df94c5475c23858faff26",
        "mod_editor/core/nfl2k5_lambeau_venue.py": "6e66f5f4872438c13d3d77df0980e5b3b76c7851601b449a093d546482b39af8",
        "mod_editor/core/nfl2k5_levis_model.py": "73ad281f18b3b09fd418748542908206e31af257c4ca95d841cfad3e5763b383",
        "mod_editor/core/nfl2k5_levis_venue.py": "6f6e2c5ce5d2d38a13e3a73c1f7e827829b921813671e155a7d8f1d26354ad87",
        "mod_editor/core/nfl2k5_lucas_oil_model.py": "851a40c89557e4c514f337c2df99bb7be227fbd8f614eccd8e397f61ba3633d2",
        "mod_editor/core/nfl2k5_lucas_oil_venue.py": "106be9ee3376742f2ca9caddf6467f5ccd88f74955010936666047e0c54e1bac",
        "mod_editor/core/nfl2k5_mercedes_benz_model.py": "2ce19b5e5b690077cef20e4484595a44750296fcf44d3ca96e5e7bf0ac8a1d9a",
        "mod_editor/core/nfl2k5_mercedes_benz_venue.py": "a35ced58f2c17e3eb0a088a79ddbcfbbd47a8d40b59d79af84a83051f39b2d21",
        "mod_editor/core/nfl2k5_metlife_crowd.py": "ff42efdd0aace6a5622119e9a265329a4865f7365d74c54d1d70a7989e3d1be9",
        "mod_editor/core/nfl2k5_metlife_model.py": "6a34cc1fad1c70cc01f3f0ac09a38d50e2f291280c5fa36c4e31f4ffe27846fe",
        "mod_editor/core/nfl2k5_model_fan_art.py": "88a80029a7df36c052b468faaddf774dfc0b1493c4fe0a53482c6111bc09a89f",
        "mod_editor/core/nfl2k5_modern_metlife.py": "9193ec94f5c6f9db7eda494623e9bad26b049af011dd989fc51f8afec76c21e9",
        "mod_editor/core/nfl2k5_modern_surfaces.py": "fe449cb1d5b88f63b7a09445bb5699e682d2203d46551ccfc66ab28b5e44dee1",
        "mod_editor/core/nfl2k5_broadcast_greens.py": "b208c7f074491457ad37351f1afa72ea0d946da7368ec3cbab863ea141c0c76b",
        "mod_editor/core/nfl2k5_modern_venues_2026.py": "67c3af6db114ce50c7ae501df1512c479f2600dbe518f38d959405cafd226a2b",
        "mod_editor/core/nfl2k5_scne_builder.py": "9e8ed82c1f11ea49680181a2ac20c68f604d2c063c05a00f067f9f256ef4dc9c",
        "mod_editor/core/nfl2k5_sofi_crowd.py": "a3d8c12bf3da19bc35ab115c7e04220b5fd5e36e8ba272c91c9ac2b156c106dc",
        "mod_editor/core/nfl2k5_sofi_model.py": "eb3332c06f7f1755c6aa9627dec3fa4d0301ab1c93fc7322bc84a0ffaedc5eab",
        "mod_editor/core/nfl2k5_sofi_venue.py": "754b26053df033fd0f8265490eab5c8c780bac266142cc41f5695a4113eadb9b",
        "mod_editor/core/nfl2k5_stadium_environment.py": "643267942ddc8e4a32667080811e1734927645d545929855dd9fd64f2e75d62f",
        "mod_editor/core/nfl2k5_stadium_places.py": "4ce1e4138fd244bf93ccc255bca6d01021ad6ca953240f373a22ed55ed5387b3",  # b81: people and cloths clear of the new walls
        "mod_editor/core/nfl2k5_stadium_shadow.py": "ad5cea85c20ac80caa4c00bcb237e6701096254a9c5c3717e3fab3c05a39b87b",
        "mod_editor/core/nfl2k5_stadium_shared_art.py": "1c0b418320e0fd897f92fce84452c4e637204741d08c91e2e5b93fa184e01a90",
        "mod_editor/core/nfl2k5_state_farm_model.py": "6e73cf770973cfd3317627232aebec2feddcb749b4fae55c67458173679f8721",
        "mod_editor/core/nfl2k5_state_farm_venue.py": "05a3163dae06970f52263dda7994f798879843f915c5cba42b541584d26548c7",
        "mod_editor/core/nfl2k5_usbank_model.py": "d1d8fc83a33026b7a8341dbadd199c3aa2bf5d70c32c1245152da22853bfb2f9",
        "mod_editor/core/nfl2k5_usbank_venue.py": "388044c9675a4d76ac615772e6772b52f4107f3b93c76a9cc6f342e2a30901a0",
        "mod_editor/core/nfl2k5_modern_arrowhead.py": "0bd6686db5572940b95b0c75211a89ddfb1c8d30aeb278a5ccf6921fca524b17",
        "mod_editor/core/nfl2k5_modern_color.py": "71d368335f16551becb2e7d9ef5f8b5e4f17bf337ae2a8959b78fe0559deaaf1",
        "mod_editor/core/nfl2k5_bump_strength.py": "520e4aa203d58591e953a8e5aac6873bde78d64c960a48153ef0599db86f33a2",
        "mod_editor/core/nfl2k5_b81_text_fit.py": "f96cbd3e6e539ad6e5af2a3aeea83797cfff852ab01af91ce1aade24a465de03",  # b81 I24/I26: fixed text sites in the .string_ section and pack 0
        "mod_editor/core/nfl2k5_calendar_engine.py": "3085f0ba5466ead94a3f102cbbdc614aa6f0479cecbc73c5dd1ff9d5a9918859",
        "mod_editor/core/nfl2k5_calendar_engine_code.py": "9b43e835f1df76f85ecb13e7ef593d2eee884a1fa82fe41ea3d813186445ca22",
        "mod_editor/core/nfl2k5_later_schedule.py": "3bcf96d22a24338d02c7f930151d27c1d812612036a38fadfc0797f2a0e446ef",  # b780-season1
        "mod_editor/core/nfl2k5_camera.py": "d49064aa889277b2be445b18778df806ecd4ad6e35aa3077c20037c4c1619633",
        "mod_editor/core/nfl2k5_catch_slider.py": "b1b87efae2ded5ca90b68e3db4979c3da6a147ce43babb32c26c1d15f567dcc1",
        "mod_editor/core/nfl2k5_cave_oracle.py": "d160aa269b1c5a12256feab1ba8e40858a425b171a54ec6dfefb911a76c39288",
        "mod_editor/core/nfl2k5_college_check.py": "f63ebec10d10a7e868f8f83d1c32001b8780b1edb3514ef60bf2f3de25556f86",
        "mod_editor/core/nfl2k5_compile_cache.py": "6e30bc377ab6b894b8d5b634cc2ed2426f143795d937a2ab423eece80876b40e",
        "mod_editor/core/nfl2k5_stage_cache.py": "4e78b766d57fc320d2448cd7b2ade0ff4ad08a37f45e74f41cbfe9868c6df72a",
        "mod_editor/core/nfl2k5_late_steps.py": "57acb0649397f0083326aea2129fae35808917efba79f7eeac370e104f094565",
        "mod_editor/core/nfl2k5_coverage_slider.py": "e63025985e5e2a1f9e18fbc8f7375b16689f2b81bdb61766d86f8d8ee515fc0b",
        "mod_editor/core/nfl2k5_coverage_trail.py": "7146ab5c324a4b874f16a16578c32956f485851c4a60de3483efb0557e511db7",
        "mod_editor/core/nfl2k5_coverage_trail_code.py": "3c2cfd81b9210f4843bf4eb548987794991161c7ccf5f21ab197d83ac8b0943f",
        "mod_editor/core/nfl2k5_coverage_hitch_code.py": "a7be9dcd4cb6c66222e92cb1f3b49f2d82342cad43507c716f074300c026681b",
        "mod_editor/core/nfl2k5_cpu_money_downs.py": "f0be1313da48aa61b0a052067b3fbb00c9c5a4cfd0d4a40fc6ce68b44bc827a5",
        "mod_editor/core/nfl2k5_cpu_money_downs_code.py": "75006f464c59eb82522931b1d7763dcbedc69c726196eb4a11e4ce7424413199",
        "mod_editor/core/nfl2k5_cpu_third_down.py": "e4cf6e7a6cbedf651dff6b797018fdd23959cf2d2ed045482611c56a5aa76ee8",
        "mod_editor/core/nfl2k5_cpu_qb_reads.py": "f3d22196ef72ac704529f934bdbeef5da10d1eb689266640e46cbda332d9ee4c",
        "mod_editor/core/nfl2k5_cpu_qb_reads_code.py": "a20b09e6bf4b98a02f481562717630c633bbf84d206921f2f9c7548707a6738c",
        "mod_editor/core/nfl2k5_db_ball_play.py": "0acb6812b4f2aaaaa9e373842e6326c1bf5ad9713265e7bf7bdfe2729f8c9da4",
        "mod_editor/core/nfl2k5_db_ball_play_code.py": "7778d02dbb428cdbcc1b4fe64b39640e6bedccbd28ff37446da0755b1daf392c",
        "mod_editor/core/nfl2k5_dive_window.py": "d57c3c4f1ac961aa448504633c20ed900b1cd375fa1a3bd0f5fbaeb0e03fd220",
        "mod_editor/core/nfl2k5_dive_window_code.py": "9997f24066be72f40f7edc41278ef336240c572d7d1df180343a16863aa0d826",
        "mod_editor/core/nfl2k5_qb_accuracy.py": "ab7cc1c6b823c76760c100de7a94ad3803a3d818a08b9827dba4b2d74437926e",
        "mod_editor/core/nfl2k5_qb_accuracy_code.py": "48038e71b619cad5ddf975f90776f1bf33c5fafbdb78f87105c43cedd1a8512e",
        "mod_editor/core/nfl2k5_crib.py": "01f98c38f1dcf6a6175e017b68794fc16011b437763eb42d8d3810430760fb8c",
        "mod_editor/core/nfl2k5_crib_electronics_targets.py": "6d474769ee594d792d11f112fb3e39da8bd2ae8117bae92231956b4305112e2b",
        "mod_editor/core/nfl2k5_crib_geometry_writer.py": "d1cb53a2e801cfd14c469dc58cf8e433a8045e93e724ed502073a1cb2b8d0d78",
        "mod_editor/core/nfl2k5_crib_reclaim.py": "c4206a0e6ea3dd9850166079ad2e9236681e87af3a443be14f6512daf077af4b",
        "mod_editor/core/nfl2k5_crib_scene_texture_writer.py": "4f72f59fab6f116c164a2acafb110829a46eb18dc5abcc5cd2c05978a0f0cdbd",
        "mod_editor/core/nfl2k5_crib_standalone_texture_writer.py": "95cab3bb2d666fa4f4dfddfb25816c443b17a51bb97abbe90d9532a5f117bae6",
        "mod_editor/core/nfl2k5_deep_zone.py": "59fb0d2b1f5be90d90692d7f143d00d8091ceac2d9ba1ee9bd40c0f9f626cbf7",
        "mod_editor/core/nfl2k5_deep_zone_code.py": "421d08aa91966fb43667cdcc44813ff8cd2d898b8c47191bfa9050930e9667cc",
        "mod_editor/core/nfl2k5_defensive_try.py": "1c77f2f8a4eba2c8e17649bfa9a359c186bc96f0c1909cc0fb5241a35f0bb361",
        "mod_editor/core/nfl2k5_depth_chart_rows.py": "7300df32ab56bb1a9d93a4c177df08ea66dfde026fcaca324bc5f42f6833d369",
        "mod_editor/core/nfl2k5_depth_chart_storage.py": "c401fdcae11af49b17245bf6b430f2c078ad33cc4f1452f18d648b88d8c3d52a",
        "mod_editor/core/nfl2k5_depth_locks.py": "a1a0611439e5fc8a005a7c2b27d947419273e5fa7b7e0261724c711570b9d041",
        "mod_editor/core/nfl2k5_depth_roles.py": "92a11e038973a1c421fe7f3162064bb62a9fd8cefd6bfb4bd9cc5765d3f3a19d",
        "mod_editor/core/nfl2k5_equipment_import_intent.py": "d1d5839e46be4dbc53f3709bc053830e4320fff1cc4a5f87a7391baf0355da68",
        "mod_editor/core/nfl2k5_equipment_import.py": "d061bc77992dcc1b12d11f3051de25024ac48574fc41ff24f45cab46ae79097f",
        "mod_editor/core/nfl2k5_equipment_lz.py": "b954a567a29b38ce3b227a7324cab72e9b3aebadbbba07283ef46b66d3611637",
        "mod_editor/core/nfl2k5_digit_art.py": "f786a1d80272f2de40b29b2f3c78eb3f46a3e3cd7ae0487d8c95b76580a493b7",
        "mod_editor/core/nfl2k5_digit_texture.py": "41c55e3939e872ab0d129389bcfaf8369f31485b3cca67c94bb9e02097ac8c3c",
        "mod_editor/core/nfl2k5_disc_identity.py": "85f15f50124955c63bf6a1668389b506a44e34dcc47c6bb77bb858c6bfec11e2",
        "mod_editor/core/nfl2k5_display_list_stability.py": "3e52fef21a6c69e9aaf5600368546c523eef0616aea693e053682f545190b701",
        "mod_editor/core/nfl2k5_draft_ai.py": "2ae260b2113fa62afbeb563ef034b0395e37b84ec01aff50ebe332c52a9d358e",
        "mod_editor/core/nfl2k5_team_building.py": "26839ae19bc6b1afea0e851ef9d941151fb0fc605dc3dec950cb4f1cd25ed10d",  # b81 team building: the draft AI loads it
        "mod_editor/core/nfl2k5_team_building_code.py": "b232329c53cdfe476836cbb6b233c2ee22e3ec83d4490e13217cfd7c1386be01",  # b81 team building: its generated template
        "mod_editor/core/nfl2k5_team_need.py": "76377be937b0c09991f15452dbc5c3fbee6774663fb9578494a0ab67f8d5f21b",  # b81: the shared team-need rule (Python mirror)
        "mod_editor/core/nfl2k5_draft_class.py": "9d2171417cf5e85b808fe50e2167846115f5c00584652e951441615427ea730c",  # b780 b1-draft: imported by throw_tuning (the draft fixes)
        "mod_editor/core/nfl2k5_dynamic_kickoff.py": "4c61ac7e4cd39ef48594864b6ffc215ca39fb7beb62ad3575a2e8f45025c8451",
        "mod_editor/core/nfl2k5_dynamic_kickoff_relocated.py": "65965dcc61ca1ebe85b4532be99a6ae64e504bad13f0d438223c9e5193d6261e",
        "mod_editor/core/nfl2k5_edge_rename.py": "0f3b2e93d195cb04b63f11fff18cc4af82cc001fd0264a2b26a99e6249cbca32",
        "mod_editor/core/nfl2k5_edge_badge.py": "9128ff61d0fab4b17c8e3cdbdb03d74b853e125338e67d8a59bf0879bfb260c1",  # b81 stream-edge-badge: EDGE inside the position badge chip
        "mod_editor/core/nfl2k5_elbow_options.py": "cd6921f1d7b2942f81c1415fab45eb18f3c4487e3e0aac1fda3a9dbd82760a1f",
        "mod_editor/core/nfl2k5_espn25_scenarios.py": "cc1495e5a96fde5e67950c5cfbdef3c47ebbc5066050d4e2277845e3f95b393a",
        "mod_editor/core/nfl2k5_modern_coaches.py": "bcdc712a153757396decf406e94289deab60faa9175847e319c7474e8de12882",
        "mod_editor/core/nfl2k5_moment_coaches.py": "19775ca12320a65f999da2aa6313f6dc9d0694eca8216939dfe93648e36d0d8e",
        "mod_editor/core/nfl2k5_moment_context.py": "a43184f6394b4dbd5030dd06e295ccdca532dea55230abd8072c816f62bf9564",
        "mod_editor/core/nfl2k5_espn25_more_moments.py": "5301068e5f44ead850b9d1bfd047c407483f29daef6e43ece59313ab7ea3620b",
        "mod_editor/core/nfl2k5_espn25_more_moments_code.py": "661c05f766df80e30c11f1975d0a3af797bf5a26ceadf0f0dc56a86e7b99fcdc",
        "mod_editor/core/nfl2k5_espn25_rosters.py": "29713ec341b7c77c59fa64221612ba88cdbe2f1fa52d044e104fe7d33ee5917d",
        "mod_editor/core/nfl2k5_extended_visual_catalog.py": "6576fc522bec39f163b851471ab9105db5080a5085681f3f27e626c6e50011f3",
        "mod_editor/core/nfl2k5_extended_visual_io.py": "928a8367c3faf4f37adeb9fa11164529457d79a9bb03fb0f0ecaa0082863975b",
        "mod_editor/core/nfl2k5_formation_play_writer.py": "a23ef7a81d721ebad679b60feb36d6a7942571132d2fda4d0ccd6b77689fb1fc",
        "mod_editor/core/nfl2k5_franchise_2026.py": "20a58ac47e48d96d5cfe338e6ebe45d7a52bfe7f880dc6b1b6cff29940ca77e2",
        "mod_editor/core/nfl2k5_franchise_2026_code.py": "3aaa62bc4282a7605823b30d20936d388916d2f5c51a4a4774f85c0af67efcfa",
        "mod_editor/core/nfl2k5_franchise_autosave.py": "1b7a9bf3e178bf6c2dbce3abc56b4ca25d79c79ed3e205c29e430944f50626b6",
        "mod_editor/core/nfl2k5_franchise_autosave_code.py": "fcb24aa13380afea544cafaa3fa2a42293adcfc050290cfc5ba53b93c00c731e",
        "mod_editor/core/nfl2k5_franchise_autosave_code_b81_pre_sf.py": "b61be9b464cbf6359eba436360247744fc9b775ec5d1a81f01f9b28a74bb0350",  # b81 stream-franchise: v0.9 .. 9ae8a19c9 Auto Save runtime, read "previous"
        "mod_editor/core/nfl2k5_franchise_edit_player.py": "3cda02d99d955272fc6c9da7d4e88b550b28a6ba513a2ef56bba9685e45771fb",
        "mod_editor/core/nfl2k5_franchise_practice.py": "1682c2ba477553d57288e9732e4e84a7bd2a41779e8b91630ef9a3e87d4b4253",
        "mod_editor/core/nfl2k5_franchise_save.py": "97a9eca8375c675d9442f8290c9e22c5de6404adcabc03ab2af5e4ca279dcc5e",
        "mod_editor/core/nfl2k5_gameplay_lever.py": "21fbc88ec891fed1798905f26932d812906c5ce62485bffc1e3b47c9aa9b31f3",
        "mod_editor/core/nfl2k5_guardian_cap.py": "f8c91ff86804c2e2694f23fcf4cbe07b539cd8d9b8637fb9ff481421c9931437",
        "mod_editor/core/nfl2k5_guardian_overlay.py": "46edea9631c393424c0829403c36ad1aeb70a4b9cf2cc349004bd9dbe63d78cb",
        "mod_editor/core/nfl2k5_guardian_overlay_code.py": "019075c8fa333bd5be8d240c86038a3ab89527af11921ddfd6935b06eab08cf6",
        "mod_editor/core/nfl2k5_guardian_resources.py": "ae273e73f488527655d6650b9651ce2c78420f5a19e9b3caa7024379ef96deb9",
        "mod_editor/core/nfl2k5_historic_rosters.py": "36b4c4810afa1b1c7622a07e2ebd162a42eac21a541fc093daceb689bea85e26",
        "mod_editor/core/nfl2k5_historic_styles.py": "c30bbb5552067a48a2da27fbde684c49e30bdd6c1ab62d4168a82ca58af0fc27",
        "mod_editor/core/nfl2k5_uniform_slots.py": "6430c34ee1ff62489b049a83d379a420615f8ed1f490a8fa91541077f4f9d3a1",
        "mod_editor/core/nfl2k5_menu_icon_orientation.py": "c65452ffabcb8c234f1be76f313dd0274b88a1e047f2232d624190938af71dad",
        "mod_editor/core/nfl2k5_menu_icon_uf3.py": "63df869c5b997b67a6a39bbcd37d5638658f9b610cf0d3af69ab954c06797580",
        "mod_editor/core/nfl2k5_pants_hem_2026.py": "1913c573407ceef990a756057b0d498561628a12c939b2fc343c8bc6ab64dd55",
        "mod_editor/core/nfl2k5_glyph_fixes_2026.py": "dc7df2e9795dc46e2f59450214a41c1aed70d373c78fd73767e4bd33e9ff1ae9",
        "mod_editor/core/nfl2k5_nameplate_fixes_2026.py": "fc79a6cd3a9f6832137e47844ce77302217f707a602ec7f3a5cdeca7420069dc",
        "mod_editor/core/nfl2k5_menu_chiefs_2026.py": "c60f4b3f79672c299fa19515ece7477de1d15b3bfcc38911e35590682f612f77",
        "mod_editor/core/nfl2k5_menu_helmet_w2026.py": "13e3fac00b9de8f46b41462175072d602eed1c360e6469be864cfccbe6959383",
        "mod_editor/core/nfl2k5_historic_teams_quick_game.py": "ae5ec8f54426e7faebfec7506baad623ed5950b944146e8bcc7a5080a8614a38",
        "mod_editor/core/nfl2k5_historic_teams_quick_game_code.py": "de1f93902ea8d78c7484344a19118a7e2c23163ee6beac59e76a3d061b09b10c",
        "mod_editor/core/nfl2k5_historic_teams_quick_game_code_b778.py": "3476183ffa3faf91db310ea64fb095dc21437fd20cd77f28e4b0ae23985f5cb5",  # b780 modes2: frozen beta-78 .. v0.9 RC revision
        "mod_editor/core/nfl2k5_classic_teams.py": "fd02fb301a94fa970790ad3c5d5e05e3baa15edea81dc6e6060ed108fa172cbf",
        "mod_editor/core/nfl2k5_classic_art.py": "7f5682d76b185c090e85b436d87127565b95cc0c19fab3c1d416274ba67eb155",
        "mod_editor/core/nfl2k5_classic_kit_art.py": "8095764ce78cf7f08dbed5244cdccb4a2090a4edaca6508c7f67b7d1ce84ded7",
        "mod_editor/core/nfl2k5_classic_face.py": "3e220a1b888036bf9d53b90e9e318b1033a60b66a6b39e4eab3a8061d41548b9",
        "mod_editor/core/nfl2k5_classic_field.py": "7d179fd7afe40dd0283bcdf12fb7426a35880abbf7aaef894da5a4877dc6ad37",
        "mod_editor/core/nfl2k5_front_schemes.py": "03dd79458da7e45ca9674c3adf5b3325ec107f85f28c175c5a9b0e6d48e98eb3",
        "mod_editor/core/nfl2k5_hires_budget.py": "e36cffa4aa56b51a9549126a0fa7c04998a2771f9b5d2f78fdd158a41ed51ba6",
        "mod_editor/core/nfl2k5_hires_catalog.py": "4d1c67add6cfed68018d4341e6171b005a1568b60eebf199507afc39eba3ae1f",
        "mod_editor/core/nfl2k5_hires_evidence.py": "4309e402356c9266efb2ab498b99056412dd5613e61615db2b3ecadb11e943da",
        "mod_editor/core/nfl2k5_hires_layouts.py": "e9c5fde8390e6f0a5a35f91fcd7b2e39196a13cf0389be5a6cc6d035367710ce",
        "mod_editor/core/nfl2k5_hires_pack.py": "6fce81088c47eab2a5262b02b10b06890d3f77a631bbcce7d7de2dae6a5165a2",
        "mod_editor/core/nfl2k5_hires_texture.py": "cab5e3e72cfbf8eb3d4601ecd55782f6a0e78cfa2bb17440c61622348fb446c2",
        "mod_editor/core/nfl2k5_hud_layout.py": "9953e899093daf2517adc74d101a4160353377e36e273eba5fdec7f82bbb8da3",
        "mod_editor/core/nfl2k5_import_preflight.py": "e2abd1a89ae56ee44af112d153d5c87e4e9924deeee94086d32a15b4347b4e81",
        "mod_editor/core/nfl2k5_period_goalposts.py": "7ad0c2b65b7e991f21b4c9a226a94d74504dfddf9659bce6ab0b26cf9a02742e",
        "mod_editor/core/nfl2k5_k128.py": "ff371a3f68477497ffce9ed0f508e813a5784b8c53380e806f9a88b383949e7f",
        "mod_editor/core/nfl2k5_kick_laces.py": "a495864f35b60f335855b17f8a12ec304f78ecf3c363a597bb0e519e64790754",
        "mod_editor/core/nfl2k5_punter_holder.py": "1b2a19862b6996f8fc9b60f90f9d968d263ad3d5f96d12a8770d1c5af4341dfa",
        "mod_editor/core/nfl2k5_kick_rules.py": "9a9bdad52a238e575baee0ec6211f8b20add236831b250411c47185152d2e93d",
        "mod_editor/core/nfl2k5_kickoff_blocking.py": "bf999c2b293c71926c1b6ae1ba824d0c5cd6d2962f5e27743e391080361c21c7",
        "mod_editor/core/nfl2k5_kickoff_returns.py": "abe4ff4119caa3d8beab384c0e9935fd8c166feb9fcb97725a7389a03a7d7987",
        "mod_editor/core/nfl2k5_letter_grades.py": "13accd1afcbf9d8527bea82db057528fb9348e9ed7615cf2c3e8ddad83ee19bf",
        "mod_editor/core/nfl2k5_letter_grades_attributes.py": "be8d7f9da6e662cca4010f1bd53695dee7a250d98384ab16882d119242b35ddf",
        "mod_editor/core/nfl2k5_letter_grades_code.py": "b01bcdb0e8a0e8c6a41f606500afeffd41034f2615c776dda6a9b24be6548dbd",
        "mod_editor/core/nfl2k5_letter_grades_progress.py": "0c0c30d77d3d1001163f15842347ddcef90433abdb49641a689ee43949e2c148",
        "mod_editor/core/nfl2k5_honors.py": "ab6f114d468aa7a9cca6a027f438828270d65386787adeb9c650bca9a5e3b5a4",
        "mod_editor/core/nfl2k5_honors_code.py": "e4a4554f1ac6df9ae267f47ec5095f84cd80015fb68f640a78f76d27263f9202",
        "mod_editor/core/nfl2k5_honors_code_b779.py": "94dda893841e3d46989aa77ebc77b50cfa08206adb38c66f6176ef4b09d06c30",  # b81 sb-ir-honors: the earlier runtime
        "mod_editor/core/nfl2k5_champions.py": "89f5c9270ae160b4d24e181890e50e2a4206ce9b3e8614c5eb1a4ed502f00c0f",
        "mod_editor/core/nfl2k5_awards.py": "815764deb29c6323f7a71e50929a2b0f9e4940292ad325cf92b8c0a8dee00514",  # b81 awards: the season award vote and All-Pro team (installed by the honors owner)
        "mod_editor/core/nfl2k5_awards_code.py": "8b1c6e42ce3497073c23d3cb35afaa3a7c30c2940479c97af1f2c1cc24cddc0c",  # b81 awards: its generated page
        "mod_editor/core/nfl2k5_awards_code_b81v1.py": "995c1395ca33aaa1185f5ee87cbdcf186c811ff1ec93e761303bca102167c81d",  # b81 def-credit: the frozen vote-only page (revision 1, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v2.py": "db26052d3cc450da96df379a0a48bfa4d40b29bfca78fb6e9a6613dd00eef575",  # b81 def-credit: the frozen first credit page (revision 2, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v3.py": "c89f0f8f7204fa7b84904c232545cc1e0fbdd5fdbbd40b74685a3dd439251f40",  # b81 def-credit: the frozen first per-role credit page (revision 3, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v4.py": "b40dedb5cbb1783397d2ee1b9d209098c15d62245de6d952e8d5a4f28116fc6b",  # b81 def-credit: the frozen game-position credit page (revision 4, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v5.py": "69f79bb71b7bfc2c46b4aaa44a9806b219c7c3885bf2152a04d4bc0df37e806f",  # b81 def-credit: the frozen cross-role INT bonus + rev 5 DPOY page (revision 5, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v6.py": "8b99073eb8ed815f8108333de17af98d094a8c55cb8c3e10130839043bf21a2e",  # b81 def-credit: the frozen within-role top_bonus 25/25/18 + LB tackle power 2 page (revision 6, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v7.py": "87796c2581bd7c4161506ce29499d9091af377fbab81654c1d56b6a64f752833",  # b81 def-credit: the frozen rev 6b within-role top_bonus 20/20/20 page (revision 7, "previous")
        "mod_editor/core/nfl2k5_awards_code_b81v8.py": "a1dc2e7e45ccd9672164abebe6e2ed3f255c4b687d35f07c5ff83fba9f679531",  # b81 awards: the frozen revision 8 page (DPOY role weights DE 172 / DT 140 / LB 80 / CB 96 / S 96; every 12/02-12/06 build, the 9ae8a19c9 preview among them; "previous")
        "mod_editor/core/nfl2k5_champions_code.py": "d0b7c4b07d849a24fda938e120cf7c6d4f15f0b589ac20183ecde61fb7fa463a",
        "mod_editor/core/nfl2k5_champions_code_b779.py": "c9a7e5bffface03b6ad23a030c652ef4398f8ac2ed26c249b8e815c2056c4407",  # b780 n6: frozen beta-79 runtime
        "mod_editor/core/nfl2k5_champions_code_b780.py": "c4f68380fa68902511e4502340d6b0e55228e04e6756dd3fde1eaef40db8ae7d",
        "mod_editor/core/nfl2k5_super_bowl_patch.py": "1be257a732b8ddbf7e2e6f3b7f4c2a38015a2c4092112ecab958782c23b7166a",  # b81: loaded by name through nfl2k5_player_scenes
        "mod_editor/core/nfl2k5_rain_snow.py": "16253bd812539639e82ddb5719b8f62f207e2dffcc30915958fa97ded4a042f3",
        "mod_editor/core/nfl2k5_rain_snow_code.py": "08392173b5de29feee35e26c44d022228217e280b25570f55dd68c1a557f8ddb",
        "mod_editor/core/nfl2k5_snow_ground.py": "092909dd8f7e408a57bbdd9648cc8f5be982184b97feb7cd956ec9e8f56eb624",
        "mod_editor/core/nfl2k5_snow_ground_code.py": "512c9328d5cd6a2503cef881e5510495a066eeb3c34bdf6e03e34a111efc2f70",
        "mod_editor/core/nfl2k5_hair_styles.py": "92ee25338e8737872aa5bdfae01ba7365b873ef060e02622f0cf3ceb33b2ab23",
        "mod_editor/core/nfl2k5_captain_patch.py": "95299fd43ffa60cfc718f53db1549b52bf77ffac3a1f60ed51918757b2dd23e6",  # b81 stream-art W2: imported by nfl2k5_hair_styles.collection_status for outer-3 commutation
        "mod_editor/core/nfl2k5_player_parts.py": "6c27dce3ec54d6a4329d21d89a96d85b9df1a49d65310016d18f223693ff6e9e",  # b81 helmets: the shared way to add pieces to the player models
        "mod_editor/core/nfl2k5_player_scenes.py": "3b7c382fde5eee17e2ae90b594bb1a513a15a6e4b9f61444d9794d7c61b51cd3",  # b81 helmets: mod_build loads it by name (one disc write for all player model parts)
        "mod_editor/core/nfl2k5_guardian_cap_nxt.py": "035cb57032e51b48259dbb1aedadbe55550849235158e02fa7ef61b01a003c04",  # b81 helmets: loaded by name through nfl2k5_player_scenes
        "mod_editor/core/nfl2k5_equipment_pieces.py": "8a039cfbd10235d53f7c0a2c746ed53e75b52c7a4840812e6c4a1c337e4ad7f9",  # b81 equipment: loaded by name through nfl2k5_player_scenes
        "mod_editor/core/nfl2k5_helmet_types.py": "8ca63273ecee2ac43009ef79d71de46a405aea29b77bce7a2bcc629ac46d5235",  # b81 helmets: loaded by name through nfl2k5_player_scenes
        "mod_editor/core/nfl2k5_player_gear.py": "162b8a86631a96392bcc6f54aa8ed2e906b5c47c20b104e85125a9410c98e98d",  # b81 equipment: the 2026 gear step of the build
        "mod_editor/core/nfl2k5_hair_pieces.py": "115b41bf0528eb2372d1b9dfad9da0a947111877cb5942f5dfd82ab0a83a47df",  # b81: the new hair models
        "mod_editor/core/nfl2k5_play_calling.py": "7655a8485dbc16278ea394e4c1ba055290264ed062d8374eadf311f55aeea8a9",  # hf812: receivers in motion
        "mod_editor/core/nfl2k5_play_calling_code.py": "f6c418ac7d640149ecce769654b87a25057781ec52cc2f9e9253d7a23a6a71e7",  # b81-playbooks: the pistol handoff
        "mod_editor/core/nfl2k5_play_art_routes.py": "d9c07ff23d205bd37cdb794836f17ceba1e092d9012a0bc0be0f7ad1faccca54",
        "mod_editor/core/nfl2k5_team_number_scale.py": "f1a17fc2f01402f5191d047fa286260649d614e2b1eeee67a6f18e754ea31804",
        "mod_editor/core/nfl2k5_run_blocking.py": "cf2ab646e18309fbd90569b500427fb7a162b55374b8be2181ddac677d7fd9e2",
        "mod_editor/core/nfl2k5_run_blocking_code.py": "622c8683badbb73ad0997e96d68a9d116317c5916d92a70be2758b05914e244b",
        "mod_editor/core/nfl2k5_pass_protection.py": "6c2240bfab3ad0f69feb6f48d60a5e976d08b98063d7a2fa33082f11acf0ccf8",
        "mod_editor/core/nfl2k5_pass_protection_code.py": "a9d8e2bfb43cab4c95d2e5c909a47a5d84fbf3b927ce51f97da619728b49e8de",
        "mod_editor/core/nfl2k5_pass_rush_stats.py": "9200048d169cd8e2e4fe82be156d05f89d5d0e7061daa1bb4d6231c23102987c",
        "mod_editor/core/nfl2k5_pass_rush_stats_b779.py": "4d46a953573078473b74acc27695fe43fcd45e86836049760f5406610f3a4b47",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_pass_rush_stats_b780.py": "f570cc1a13966266c8f2cb8ba87d158a816fe169b4acf31e746a56e8d60effd0",
        "mod_editor/core/nfl2k5_pass_rush_stats_code.py": "1e5ab6057aeb177de63d21eb13e4dc07e39bf47487e0b1fd8011f196ac870255",
        "mod_editor/core/nfl2k5_pass_rush_stats_code_b81prev.py": "7ae1f6b16903831cc76db878ac0447386e99e40b0df94c7c93c45eee0f86adbb",  # b81 stream-career: frozen 9ae8a19c9 preview revision
        "mod_editor/core/nfl2k5_pass_rush_stats_code_b779.py": "1aaa9727867ef483c1bc53696ab98efefe1440381cdb1771cba1d05f31413c9d",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_pass_rush_stats_code_b780.py": "1f15e31239b14696c9167851dea4f907b720c07c5d0dce3ca3b0ce4329a0d5fc",
        "mod_editor/core/nfl2k5_cpu_passer_iq.py": "19890f81f6643112c0db050314a88ce72a9ac477a9ba96cbe633a46c8a3a95f0",  # b780 a-passer
        "mod_editor/core/nfl2k5_cpu_passer_iq_code.py": "abecb79434044ae602ff73f5e10516cddf99b4cb161c5d4f99a5273f82460350",  # b780 a-passer
        "mod_editor/core/nfl2k5_carrier_burst.py": "8ce75400cfef5ee6cc225e3d2028f2d86cba8a76f6aa0d8a187f59c7f508eda7",  # b81
        "mod_editor/core/nfl2k5_carrier_burst_code.py": "dd22e9c0de7c62ff95b20b4cbf8e90e5df52eec12936dad163e959f8db275525",  # b81
        "mod_editor/core/nfl2k5_person_runs.py": "09286db282783a48ec8a9b504de5481a08387d977dd37d98f25727fd353c9bb0",  # b81
        "mod_editor/core/nfl2k5_person_runs_code.py": "2cb89d7977309bebb98934d0c1ca0cdab3fdc110788f3cd640961cb2683d6a46",  # b81
        "mod_editor/core/nfl2k5_super_bowl_sites.py": "db1e8b655ef2771428e894b8cb40d1563f8b8f285c96913d69e1eb2310905874",  # b81
        "mod_editor/core/nfl2k5_super_bowl_sites_code.py": "5045b436bc5abc97d841fd156df74a4eb91f07bbe3667c87b747fbd1299fb197",  # b81
        "mod_editor/core/nfl2k5_champion_props.py": "0d207e815f7d550957e7bea04bea1c33cf1bcfd541be9b87c08da635e8428bff",  # b81
        "mod_editor/core/nfl2k5_menu_helmet_fixes.py": "94ed880a658646f964562280ae1e6fb0ff325f77ff2c2b7334830c173265c5a5",  # b81 winner's scenes: the helmet card's bar
        "mod_editor/core/nfl2k5_cpu_passer_rules.py": "8a428751bece5a470bcd8a311498f72dd27b90e645af56d34ff6371affb0ad6a",  # b81
        "mod_editor/core/nfl2k5_cpu_passer_rules_code.py": "7ce69da27d2b5a0d953c55ee20e30f52957f1d644bd3a16c251c4c064a11aee6",  # b81
        "mod_editor/core/nfl2k5_cpu_clock2.py": "b3a8242ccefd7e7ac58d2d0db49e5efddf12ca3f39e48bc37cafd508d37133cf",  # b780 b-clock
        "mod_editor/core/nfl2k5_backfield_cards.py": "6eba11828f0bc8f3681e28c1d4ca3113173766ea4e006eb81451f11413abf4a5",
        "mod_editor/core/nfl2k5_offset_toss.py": "eda42210555d6925b1a9ee85d3e98016b9be5e9592cd97a580eda4be6904985f",
        "mod_editor/core/nfl2k5_cpu_clock2_code.py": "3754ac647e1526f75ecb3c932ffea9a40906ad125e5ce8dded908e4eb5df8491",  # b780 b-clock
        "mod_editor/core/nfl2k5_protection_calls.py": "242ea8e5391d91fe02a1fc9b000197b65b88e91c2961531981581aa438830032",  # b780 p1-slide
        "mod_editor/core/nfl2k5_protection_calls_code.py": "d3cd88273b38db13a2ba8cd1b508ca72febb8ca4a3b33255cca8f2ab530dd558",  # b780 p1-slide
        "mod_editor/core/nfl2k5_lineman_rating.py": "9f77d9e99d2d61738178dbd52ec64fc2eb1f28b37f348effdc8fd573d57ba2b1",
        "mod_editor/core/nfl2k5_match_coverage.py": "d9c1a93508a25a17d389b1dfa628ab8d0ac2da25d99bcc64a347b98f4447cfa2",
        "mod_editor/core/nfl2k5_model_project.py": "04371be3e1e86a9a6b3d2499dc0db203d6d5d9241c104c78879a2a414aa05488",
        "mod_editor/core/nfl2k5_model_skeleton.py": "feaff8bb682d51d6b62c23cb955ccaf5b9a149f9e2948d7ee4f219200cd7f0ee",
        "mod_editor/core/nfl2k5_models.py": "8b2e86bd0e6f2ba8d192bcdb452bc8e45fc38a4a0af8a95350a0e2f816bc6176",
        "mod_editor/core/nfl2k5_modern_helmets.py": "20cd2b16f49431857881268589d81e1e19eff99ccdfd01046b638d39a00bb1a1",
        "mod_editor/core/nfl2k5_modern_naming.py": "4073d6b10fbd834cd146ba8d99f0900dcdc08a9e2508fd030303ee361de632e7",
        "mod_editor/core/nfl2k5_modern_positions.py": "3b3e844ddf615c5c6798975ea81cf5496e6173b528ffcdd1483d20e2ab1a84f0",
        "mod_editor/core/nfl2k5_momentum.py": "2bd2cd5b3c84d86bcbf4ffa3207820a9a593baaab8e776811bb1f25d8b1bbcf7",
        "mod_editor/core/nfl2k5_momentum_code.py": "a56830bdfaf46ac987b0699f926745c177be183754baa422bbe192fc9e305b08",
        "mod_editor/core/nfl2k5_music_archive.py": "3aade987cb91d0682f27d2bc88e27e21278149dcd9b95e3025254a16ca01b59a",
        "mod_editor/core/nfl2k5_music_banks.py": "82deb3e5cde7d7f1e9d7bc08b5682457291fde0d0e31d93ae037a937f36c509e",
        "mod_editor/core/nfl2k5_music_conform.py": "ce8326cdac35fd693b6bb8066591b7de0c9cec1bb79e14eab4492179c5ffe89f",
        "mod_editor/core/nfl2k5_music_build.py": "af411acb0bc3ca3a3a168cbf16b235c476fe44d36b2516a2afffab94339b78bc",
        "mod_editor/core/nfl2k5_music_catalog.py": "e54417c33f0ff7c7dfa19dbad57f61f578b3e819d17ff7e2b3693b8ecee61e48",
        "mod_editor/core/nfl2k5_helmet_finish.py": "667f06ddbba78b7ee3416265ab6f67ab43edf1444569b1e407e7b3c6d92b1f3d",
        "mod_editor/core/nfl2k5_jukebox_list.py": "3752a85731a7190cda9e429ed26a6c8810be35b45b31db1710e31e82f4408eb7",
        "mod_editor/core/nfl2k5_music_collections.py": "75e9145cc396c633a5f99a07f0d8a4c9bdcf87dd6e29c6726e98a792dd9752da",
        "mod_editor/core/nfl2k5_music_metadata.py": "e3ee47bc222794312b1b0119a96c046edf6f53a071db00ff0208f106abdedf48",
        "mod_editor/core/nfl2k5_music_playlist.py": "3dec56ac2bea395046f12a54c9a5893c31852fcca16312ce317b182e85667329",
        "mod_editor/core/nfl2k5_music_playlist_code.py": "d4b4652fdf8077fcbf6a5d4449bb9d54598090476aa62027cff87ba4a461957e",
    "mod_editor/core/nfl2k5_music_playlist_code_b80.py": "8ac6a5a7c8b69d239f563d1e53a1b36c26c180f1506305797cd1a05b633f3686",
        "mod_editor/core/nfl2k5_music_policy.py": "f1f21c182fa9f86844c6dcc0019f0463ef841799fd24a717131b4d762c8a99ec",
        "mod_editor/core/nfl2k5_music_storage.py": "a934b271e63c06da003936ddcca4175474e15b7a2ee00f7d09ddf0cb1daebbfc",
        "mod_editor/core/nfl2k5_my_career.py": "75f8ec7beb75b6163eaeab3b5a715dba703129f5f66c0e264ab190019c658386",
        "mod_editor/core/nfl2k5_my_career_advisory.py": "893e01173254d112593d5c8ad3cd3aaad5dd9edb3f6482357f2ad1bc534c21ac",
        "mod_editor/core/nfl2k5_my_career_code.py": "0ce8c85ca30bbc188356e612ca1d95e01e94ceb7dfe2cabcea222672f07e3c2b",
        "mod_editor/core/nfl2k5_my_career_events.py": "050d464c70805c3e883096f2c58af742fb97a1c2a160474749fe24b3767dcab5",
        "mod_editor/core/nfl2k5_my_career_mode.py": "58ab4553ad73c6d2d5574c35fd37156a583133e14df0bc76d072f61faeeb3bbf",
        "mod_editor/core/nfl2k5_rookie_faces.py": "2e6082e7046dfd2739432c8941853b96a4b2db60db95b7ab036c29744c569ce1",  # b780-int (gen1mc): MyCareer's draft-signing context reads its draft-number byte
        "mod_editor/core/nfl2k5_my_career_mode_code.py": "bb1d14d8e95f3201330925ff26b5a1f8e7e1c929e255356fb328e08d3394a83f",
        "mod_editor/core/nfl2k5_my_career_home.py": "1a61097e34f9d65d27a98a15f8d8da57d42de4ce2e5fb5db647f546f167c7077",
        "mod_editor/core/nfl2k5_my_career_mode_code_b779.py": "9774a72e254da1609e82a53d2d5b74701e1d2acec484b6588256fc9b256c0355",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_my_career_mode_code_b780.py": "e29173a94e1dd4cea73149f9f0ebfe945c7fb6ebef386e2f3ddf89ec77932ee6",
        "mod_editor/core/nfl2k5_my_career_mode_code_b81.py": "ed0a5685dd0177135d8be28f3a8b0707c0d5e982285327e8d3bfc21eb5c239eb",  # b81.2: the v0.10 and v0.10.1 runtime, updated in place
        "mod_editor/core/nfl2k5_my_career_home_code_b780.py": "deaad16c966cf0ed53a7e7a3675a8526fe0a8c925c9c184ee982c55334031c43",  # b81: the released Career Home, upgraded in place
        "mod_editor/core/nfl2k5_my_career_home_code.py": "ae24578f26987eeb2e4224cada183e7df950ec1ede610748049ec9eebd995262",
        "mod_editor/core/nfl2k5_my_career_creator.py": "64b5b3ab9e5c3da63feba0efd704f42fc3a9ba6b1bbf88f5184246f69a35b6e7",
        "mod_editor/core/nfl2k5_my_career_progression.py": "77ee4d665dccc60862e162195e85d3cb3d39e6ad04ce9eee9cc87a99754d9cf5",
        "mod_editor/core/nfl2k5_my_career_save.py": "2f8b4c9e7fe6114539f20f069ae0c428bac63d2004b6f620909aed5b6f412361",
        "mod_editor/core/nfl2k5_overtime.py": "0d16aa1619618448e85130daec95498c4de0ce4ae36410366a9a26d77054f8ca",
        "mod_editor/core/nfl2k5_career_starter.py": "2fd496ed32903c2f5b9537a40d46989c3bc78d51c3ed287b8fc3b75bf6307d8d",  # hotfix 81.2: a healthy MyPlayer who is first on the chart starts
        "mod_editor/core/nfl2k5_fantasy_pool.py": "b29c50b70a86bfe67a6492cab43dcf5ced3e4c4e4b24f0491f27771f4f07f7b1",  # hotfix 81.2: a fantasy draft keeps every man of the league
        "mod_editor/core/nfl2k5_overturn_log.py": "c3002fbde333a3c55b5cbc8b32d5e32a016135d505ab03563ee3855360ab4bc9",  # hotfix 81.1: an overturned ruling booked to the reviewed play
        "mod_editor/core/nfl2k5_suggested_call.py": "b3846d6ff9e767066e1fcfdb2fa0ad1bacb2e374de0ee3170010d4e32b785723",  # hotfix 81.2: the coach's suggested defense on its own page
        "mod_editor/core/nfl2k5_p8_texture_writer.py": "4a519adf657eeb5ecbf8be6a8cba99411cbd0e5843bf55d7bd7e142723498485",
        "mod_editor/core/nfl2k5_penalties.py": "9c33b9c781ec00e1d0bacf814306a3c64bb502dd0ff448295e25f05a4f97ee63",
        "mod_editor/core/nfl2k5_play_codec.py": "b39f44735a630f32da8242f50f81ce6ca4461b7589abbe1fc33fc4f2b9a4e8c3",
        "mod_editor/core/nfl2k5_presentation_standalone.py": "c420f31fca02c60c0176eb36f571794d91e9de0ce57ac2cc009a9aa756701ca6",
        "mod_editor/core/nfl2k5_play_intents.py": "4d4f08fdeece4f45e8b23aaa5cccda971463b8cc8cfd10e52e8fcaa03508f64d",
        "mod_editor/core/nfl2k5_play_library.py": "f6e8113f4ecdcd8ab2cd1da8266bbf5dcddd84ec73f6af67316af21c1a94c0a9",
        "mod_editor/core/nfl2k5_offense_concepts.py": "1ff682df95506bd19f658e601717e6d74a84e56c2ac9fe66b1a6955dae0744c5",
        "mod_editor/core/nfl2k5_offense_modern.py": "c707f5b54c949864cca5d6fde6bd4c98ad65922e91b065789736b614871c3992",
        "mod_editor/core/nfl2k5_complete_offense.py": "1e34cccae8ec06049f8b986250d41da33059561f8eca5aecf85b97307f745a76",
        "mod_editor/core/nfl2k5_playbook_lint.py": "7c1c09bee0f94eba9b07ad26ee19913bae09be2b1ac80172fa4bc38169e67af3",
        "mod_editor/core/nfl2k5_play_scoring.py": "d29a1333e8a383b6c1c3704ecd4c76bb87f041c61d057c6f7daac4bd0e856fb0",
        "mod_editor/core/nfl2k5_screen_authored_pins.py": "e7e31ff271875cd322ba6b9c143a344000f7c4fde584ccdd9fdf266faca7325e",
        "mod_editor/core/nfl2k5_playbook_inspector.py": "a7a3d2ab9e6ebb7f50bbd41ae656f8bef7f9ad92d383210c773cd87145e33748",
        "mod_editor/core/nfl2k5_playbook_pack.py": "fc8ec823fe14a5a7acaea1a6bf646ffe016ed9678fd4745f7891507da864dbc2",
        "mod_editor/core/nfl2k5_coach_ai.py": "5092a7dedb79f01db620b82bc6d642bd5f8c0d4215ec2adf71dc158161f3f3f0",
        "mod_editor/core/nfl2k5_coach_ai_code.py": "2b284172bc2cae180eea7ef3ae11ce69fff3363399bc305a4504cef4fbf7cfdc",
        "mod_editor/core/nfl2k5_coach_staff.py": "4ddd9bf4541b5a68276168d8eae634ad493c189e7eb9069224696172a5d2f15a",
        "mod_editor/core/nfl2k5_vip.py": "fe7613da7a48eab7d8b87303d2ed805410a9f6b99a14d47f9629810f5e97cfaa",
        "mod_editor/core/nfl2k5_run_lane.py": "65dc1474857009518181f69929d3bab32468b312fc1326a903b7d402b2906b61",  # hf812: receivers in motion
        "mod_editor/core/nfl2k5_coach_diversity.py": "a56f23767967090df58f4da16ebc9d5d66d713f12628da5da241a1f36104aa53",
        "mod_editor/core/nfl2k5_defense_calls.py": "24101801896efc6667c7be3b787fa1fe9044a0679dda85a5f1d72ae6b56e9302",
        "mod_editor/core/nfl2k5_defense_rings.py": "07f33943226aa848a299c47a9284ece043d768787b5234aadb82fc6c4394ce0d",
        "mod_editor/core/nfl2k5_playbook_pair.py": "4965a39ce7e651b05896d76567c1cf9662ef8ef8f9ced30d0c41e3f0b930888d",
        "mod_editor/core/nfl2k5_playbook_pair_code.py": "78e97a0ce01e49af9a22c59d540ea8121097ae26c31f6650983baa7a945969ae",
        "mod_editor/core/nfl2k5_playbook_route_writer.py": "87ac9ab729e15c665774223c406a248931b77a05ca2fa258b04e1f0cd06674c5",
        "mod_editor/core/nfl2k5_player_star.py": "9b1c94ae900f1afd102b1cfe7f5408c632af466739915386ef2d2f8273bd42e3",
        "mod_editor/core/nfl2k5_player_tags.py": "2711b487651f15d1033cdadee1433c768478333bc3ed21aa5684561d45958e1b",
        "mod_editor/core/nfl2k5_playoff_picture.py": "0acffdf6ed57e4cebca1523c7bda086648705d34c12c9c3b0b49644cb77ecf8c",
        "mod_editor/core/nfl2k5_playoffs14.py": "de5d9d90f944c65061145b88e5a78003e32111d8157d02554ecd557bdd8b2fbb",
        "mod_editor/core/nfl2k5_lineup_iterator.py": "b8b0c21ca736d411fb1288a6f4cddd5c84929b1c57962c455756e51f1eae7c0c",
        "mod_editor/core/nfl2k5_disc_extents.py": "2a1c1fe06a67139bcac469fd2cbc3cced1f523bac96b226094a296793bce3625",
        "mod_editor/core/nfl2k5_position_pools.py": "d3195253cf84f2a6a65010b1afdb681d07641d70a3f764e553a0c8752ee7100f",
        "mod_editor/core/nfl2k5_bump_texture_writer.py": "a6044fe22a734e44f9e4e997e7f8032806efdf0aea28bae12ca525768755efb9",
        "mod_editor/core/nfl2k5_era_kits.py": "c109a20e2647b86cb39e5ad1d621b472eb55fb05a14894fd5680cafa0def650c",
        "mod_editor/core/nfl2k5_moment_kits.py": "36df37216096fc6b63dbe9e7db0a250b4c53e81cd3695191ae8245274fa6a80c",
        "mod_editor/core/nfl2k5_project_check.py": "4565ab53970fb6211ef6a455b4e3f06285e9c1408faaba8a2ecde7dc62d98e73",
        "mod_editor/core/nfl2k5_stadium_dry_run.py": "08eb05fb07ffba8b0e96a0514b9e49427f51af3e2a041073718f13e2a8318a3c",
        "mod_editor/core/nfl2k5_edit_survival.py": "9c5896d74896b78b305e42ff7853bdcce53c78b6e9b0d12a8bf8cab3227ff79c",
        "mod_editor/core/nfl2k5_late_page.py": "3e2a66d7ae08594080035fb879ee22011c52cae05b839055fa745ee38b3bbef7",  # b81: one late owner's page and its calls (club lock, two-minute drill)
        "mod_editor/core/nfl2k5_practice_club_lock.py": "3c2d20e4103f552d7ec8fcac9e29fed07d3067a57baedeac64fd9286dd772c38",  # b81: MyNFL practice is your club against your club
        "mod_editor/core/nfl2k5_two_minute_drill.py": "9d1d2a1d226ce4a79b90c71f942ce0d6a77f2cf23b554f52e601d0750c79fda5",  # b81: the 2-Minute Drill of Game Modes
        "mod_editor/core/nfl2k5_practice_hall.py": "7e4288f820b881d22db00169aef17742ff01b27241a14e7c7e24ab88c85fceff",  # b81: the indoor practice hall (scene, disc step)
        "mod_editor/core/nfl2k5_uniform_art_2026.py": "ff3ba320a7e01874714f7031de3efb132bb070bd5300ddaf35b9321b74302d52",  # shield_everywhere
        "mod_editor/core/nfl2k5_shield_everywhere.py": "0f8f1c42f515ebb953775b6800bd9d2a523e90b2a8ec7dc316b55da3aef407fd",  # b81: the gear at the hall's benches
        "mod_editor/core/nfl2k5_title_shield.py": "55cc6170bbe6cd650c90a480b5d8430f3205d00800290b7b5bd694c92bd374d9",  # shield_everywhere
        "mod_editor/core/nfl2k5_uniform_far_2026.py": "e9d0cf5f6e587b573dbdd192bf89011a819fcfb2c1cc6872a776975206320110",  # shield_everywhere
        "mod_editor/core/nfl2k5_practice_places.py": "21416623817beccc9352b37cf7c8b31fc25f146942542cb51ecd90ea86583ed7",  # b81: practice outdoors or in the hall, rain (two late owners)
        "mod_editor/core/nfl2k5_real_surfaces.py": "fc305d4baf8ec2b5018cd2a741b3ff7ab63d1eea106a99361160a144d8a13fad",  # b81: the hall's turf
        "mod_editor/core/nfl2k5_practice_field_model.py": "774f3653e893feec7ec239e83c3cb3bab87b2090d9a1da9685d59dc354ce0f40",
        "mod_editor/core/nfl2k5_moment_scans.py": "7bdc04028bb5318ead85017c90f12ad058e129813333d8dbbb21ab82b901e4e2",
        "mod_editor/core/nfl2k5_softdrink_roster.py": "0d0bc4ce2cdc22b7562bb2cefc7e5d1298ccee996e03c45b2ae04cfe87e4d04c",  # hf812: whose roster a disc gets
        "mod_editor/core/nfl2k5_unc_bowl_uniforms.py": "419d255704fee18ed1d6e7b23367d3161738763965e6ec2c45136f7dccf32ebf",
        "mod_editor/core/nfl2k5_nyg_numbers.py": "812f042c6293db1e66567d940228af53acf0955ab9eeec0ff936f64bc243587b",
        "mod_editor/core/nfl2k5_kit_fixes_2026.py": "8ef854d28047387dc66ef0d13dd246b6e28a5aee5e2f9a8e3342e890a8fc40c7",
        "mod_editor/core/nfl2k5_keep_redskins.py": "579eacfd2e9cddf4e2528ff2298dc3d360160a7f3ccb8b17c89f2cc8760bd7e6",
        "mod_editor/core/nfl2k5_kit_rule_emblem.py": "5950b7fabb434f2aeaa59c7495db380593c600a1aa0d2c89af319a2903f268c8",
        "mod_editor/core/nfl2k5_kit_rule_fill.py": "96be92c001faf6d680de532b227c331c910182ef2ba4c8a3bcac58c99ed543e1",
        "mod_editor/core/nfl2k5_kit_rule_recolour.py": "8285f6c361c10f13ac76dea73633d0327d410b00500e70d066f6435c3e92d97f",
        "mod_editor/core/nfl2k5_relief_2026.py": "5ca9095c5e617612264d48479a0ff73f63b037f361af6ef82c89fdabf37deda5",
        "mod_editor/core/nfl2k5_position_row.py": "0df78f0d7e3af61be8738afe5373925f48ef8a309a35bfcb31ab62008b6be85b",
        "mod_editor/core/nfl2k5_practice_reserves.py": "5d12b77153b18fd81609fc6392875c9deba21adb54212e66927887d33257fb23",
        "mod_editor/core/nfl2k5_practice_squad.py": "cafff174dfe8390c5b505d0ac6f345520bdd1f9a773cf8f51cf042ef06016de0",
        "mod_editor/core/nfl2k5_practice_squad_runtime.py": "f010e75098d57ef59fc2ea88927b44402c976fd65de23a82422381d95fc3d900",
        "mod_editor/core/nfl2k5_practice_squad_screen.py": "16e38ae573e31d60a5d9f3a07e55dea5ea01b443356befe177c27c762577a3f8",
        "mod_editor/core/nfl2k5_practice_squad_screen_code.py": "d649e11edae0627de6e17aed0c4c60abea6104fb49fc904135276abef1e23b0e",
        "mod_editor/core/nfl2k5_preseason.py": "5e18c2bba83005798237cc3c85b0e10ee9f7dd8f4e179f52a430f46ed02c951b",
        "mod_editor/core/nfl2k5_probowl_order.py": "6e61b983f57f7e01695c7626b51854aea2242e1c7879049f8bb3a85a44b3cf9f",
        "mod_editor/core/nfl2k5_roster_fill_composition.py": "96547bdc1c66889f68f44deb147bd5f6095ee169d343d53aaa4f532d12ee53e8",
        "mod_editor/core/nfl2k5_franchise_economy.py": "5a2cafaa8202c6a0dd5b354325f4c1b439a1289b5ff364586df68d2a43a921c1",
        "mod_editor/core/nfl2k5_franchise_economy_code.py": "30dab2094586a3e2efb202df692b90de2e481f57051f356d9f96a3ad3e3d5c7c",
        "mod_editor/core/nfl2k5_progression.py": "a2521eebd12b9d6c619b9b352fb8fa40d4d54e38964ed59d001bf98072f5c26f",
        "mod_editor/core/nfl2k5_prospect_names.py": "6f48b67a3b00b72b8bc51ca35527037ceca27c4137b9bb0e1d4542f27c39e7ac",
        "mod_editor/core/nfl2k5_qb_spy_runtime.py": "094e1ed86847a0b78e9ead41b44aea476f6f2f313ff6c986b1db722940553a2c",
        "mod_editor/core/nfl2k5_qb_spy_runtime_code.py": "759ee92ee3bac1d79d80ac6d6ae539ea6f0e3cef658dc945548a8c7db35c468f",
        "mod_editor/core/nfl2k5_rdata_sites.py": "cb422ad49c38a233a8d0e855beae0a9748b1dfef809472bdae84c459865762af",
        "mod_editor/core/nfl2k5_read_option_runtime.py": "4d460a4061b7a6263c5c80c43e568cd9f6f006576d8a23017b44a2df4b2e2b07",
        "mod_editor/core/nfl2k5_read_option_runtime_code.py": "2f58745ddc7ad4cf28adf3223d3a85661ca79d0252a7bb7d27a7a19e90bcc69a",
        "mod_editor/core/nfl2k5_resource_growth.py": "d33b9b3a6571852e13297050efd5364ab411f10efbaee32b6b087f01e41725fa",
        "mod_editor/core/nfl2k5_returner_fix.py": "9d60b36b199d55c3e49bb402b6c147dc478e83396554ca7874c0756d957f0eae",
        "mod_editor/core/nfl2k5_roster_ages.py": "cac19da10b8c93c3d1f0bb1b18a03abf95c5b7d5644299080ac3216560b9cc1a",
        "mod_editor/core/nfl2k5_roster_arena.py": "3faebb243cac68d4250e70350de1347064cbca0ab88cbfe4340b77539410cf6b",
        "mod_editor/core/nfl2k5_roster_arena_code.py": "b28c768851687dc28ad89c8b0b3831e9c92b984f317c1448d6cbde7deaa4d05a",
        "mod_editor/core/nfl2k5_roster_arena_code_b78.py": "d09e15c483d8cf67ea33716929efe4712d8e75a21b7bb99670c9944efa5ff1fc",
        "mod_editor/core/nfl2k5_roster_arena_code_b81.py": "d3a4818da78c9a0be238bb66fbca92738c4f5d0e6a829e5fad8cc14a0f7fac7c",
        "mod_editor/core/nfl2k5_roster_arena_growth.py": "80cae266a1ff1e3387bdf973a2f2aa1196dc40eea84d93e1ef24ac13ed5a8ef9",
        "mod_editor/core/nfl2k5_roster_arena_image.py": "9a07c8e8483ef43c66ded7d6b7776a8d213f80ae1bff182be80e24f532b7822d",
        "mod_editor/core/nfl2k5_draft_picks.py": "cfed6dedb6bf1e65167d8e5cdeffbd6a11a25dd39cd526342b20cf9cb7807675",
        "mod_editor/core/nfl2k5_hback.py": "1cf40618d4519f5fd3e0d5d46c070471478ece35a84490c25193de853f545575",
        "mod_editor/core/nfl2k5_roster_refresh.py": "805f66e4775e060052c6cfad43458968e6fbd313edef4f693355dce898072467",
        "mod_editor/core/nfl2k5_third_down_back.py": "316d3681d1b9952fa6851c4c31b091cb36f026b8b4ed572ab9735cba3b9befbd",
        "mod_editor/core/nfl2k5_equipment_fit.py": "245cc3ff765426fdad097475b5f181b1a6fed023528f950b362ff4a4c037ee11",
        "mod_editor/core/nfl2k5_created_appearance.py": "39ba94915df17b5cf869b005f6a772328cd59c69154a538665770db9049a30aa",
        "mod_editor/core/nfl2k5_team_ratings.py": "c230f3ab2fe1dc8e73a31ba6070c0e54b6efbee0be70c221353f5eb7b3fdf446",
        "mod_editor/core/nfl2k5_spare_capacity.py": "16697ccb628c26c2e584421be04dc820088ac2308622490092909178bbcb42d8",
        "mod_editor/core/nfl2k5_free_agents.py": "51c58c6eb257d058f4b84acca93bf606a80db1279e192e2c87e861a4985bc59f",
        "mod_editor/core/nfl2k5_roster_appearance_transfer.py": "b8264599eaa0ccbfac1412d4f9d96af796b1d00eb4abb2dd68d6ba95f9480704",
        "mod_editor/core/nfl2k5_roster_records.py": "80dfd2e8702c605a7976c8936fbef636b6c969f6b8a69611a90a5f302913bd4d",
        "mod_editor/core/nfl2k5_qb_throw_power.py": "11eec7b32b06113483aa9dd1019cc6bb92943ec1d9c703590d24cf06782f5d13",
        "mod_editor/core/nfl2k5_roster_snapshot.py": "c6832cc65d54213e03f7100080b99311f89ccdfd7502d91c1425df2ce4a14496",
        "mod_editor/core/nfl2k5_roster_save_to_disc.py": "ccefdb72c03fcd8adb8d04a4c9c7f198db24bafefd8d766411e8477b760c1beb",
        "mod_editor/core/nfl2k5_created_history.py": "c6c93873a50cd45154a53757141869ac91c1ab2f5b9c34a7b2f64a60a29a3b80",
        "mod_editor/core/nfl2k5_franchise_history.py": "72b4004d4ee11cf37ae461d040f9d3f9dc6a76a55fe96a6e4a8de45e1749ffab",
        "mod_editor/core/nfl2k5_career_stats.py": "d511269dfc1e4d4519045dec73bfc5fc1cae9b6b3c965f9de27e0f9a511db003",
        "mod_editor/core/nfl2k5_official_marks.py": "768965d0af49091d8864871adb3a4e0bcf51fcbc38baa971db8544b0456c6ae6",
        "mod_editor/core/nfl2k5_pack_inputs.py": "765d176425c8748e4598b976609dff3e18b7a6bb3d489f7ea1b33c000e097052",
        "mod_editor/core/nfl2k5_board_kit_parts.py": "a3c1b1efdb04149151a1374e5b3e2ac1c69ee1ef26170caeb4b55decfa9ff9ea",  # b81 MetLife: the board kit's shared parts
        "mod_editor/core/nfl2k5_stadium_room.py": "4d728b4aea938bda1794bde43a133d2c4691e7694b939c4c45c144793ea35765",
        "mod_editor/core/nfl2k5_college_refs.py": "2f49e35ed8904f376d7c4edc2d590d1bd48d593803f22ea7bc3399b2980fcfb7",
        "mod_editor/core/nfl2k5_resource_load_guard.py": "b679bb7dea16b1ea9bcc04b599760012d350acffb6ebd5a37ebfe857d726c9dc",
        "mod_editor/core/nfl2k5_rb_rename.py": "f1c0e076127869da9133d39572c98104fd88ed871ad48537268103bad51e5a4a",
        "mod_editor/core/nfl2k5_trophy_room.py": "de872996225960175401cf405515a0afe4d5283ac3b8a44cffd0231d7659cb45",
        "mod_editor/core/nfl2k5_loader_wakeup.py": "5472678b2d69adf05cafde4df80ae24fbba5d67397367f4195ec241e099aad6a",
        "mod_editor/core/nfl2k5_formation_art_spacing.py": "288fa57184b01a1980d706e66d099b8c7e95c77753d1c2d93d05b061f9571e99",
        "mod_editor/core/nfl2k5_force_out.py": "9498bc3bc5ecb8dc7bc40ddb0a821b1402b9162efb167a1d020a4fb9dc9ed574",
        "mod_editor/core/nfl2k5_front_office_delegation.py": "ee6a603f716b7f01d4dc11731a29cc51c40e884bc8061c662a9e5d62fd775768",  # b81 I18/I12 (throw_tuning imports it)
        "mod_editor/core/nfl2k5_star_retention.py": "898bb4abf677e6aa8a3c94582c4a8c1b02151af8b49284284bb1d32fd81eec45",  # b778-fa1
        "mod_editor/core/nfl2k5_practice_injuries.py": "c473d64b94c2e1c6ae86627586292b29bba3f21a18da1fd099fdc6a50c2664ea",  # b778-pi1
        "mod_editor/core/nfl2k5_ball_carrier_ai.py": "70325931be51a6944d0a4aa2bea872be6e47a76d842c2844cce65846cedb6d3a",  # b778-ai5
        "mod_editor/core/nfl2k5_runner_vision.py": "7e9ff14c181b8297c65a982b1723edb4f2276befdde986e2e2610031aee6fa94",  # b780 cv2-runner
        "mod_editor/core/nfl2k5_return_coverage.py": "3be0439c2f122ea0c7a5b53f50b89b0b31c8455ce13baa9ce8728ba9d2470db0",  # b778-kr1
        "mod_editor/core/nfl2k5_catch_snap_limit.py": "6758267f982bc8cfc53068c6b9771ba1420694e0263d8d3d32128ec69ba0ecc6",  # b780-cv4
        "mod_editor/core/nfl2k5_speed_threshold.py": "73f076c6af05daebe5f54a661fc5cb4fc2daf4bdbc627e797a42851872f1b08b",  # b780-cv5
        "mod_editor/core/nfl2k5_speed_threshold_code.py": "7578a910fadc5852901edaeca84d983f1a20e2e90ab227f00a678a08554d3e90",  # b780-cv5
        "mod_editor/core/nfl2k5_star_career.py": "1fc3e0ae48d0df1509fd278b0068416ea1719e4f95f81355b1e6ac761e66299a",  # b778-st2
        "mod_editor/core/nfl2k5_star_career_code.py": "47b34490a21113803ba97a985378dcec237c39d53fed8fd6e9f498b82ec39098",  # b778-st2
        "mod_editor/core/nfl2k5_star_career_code_b780.py": "57d5a6f2d463ed83494aefe1aea813fcb5a09232309a83942cb3b04c33cb97cf",  # b81 league-aging: frozen previous revision
        "mod_editor/core/nfl2k5_sportscenter_lineup.py": "d7901a39e3d80149441eb2b88ce71d49b5cdf6a47a27397ae3947d40f7c29023",  # b778-sc2
        "mod_editor/core/nfl2k5_draft_clock.py": "49309458ec51f2e2d4a3128bfdd027b5c7f59f7adc1412726679dd9eddf70ac3",  # b778-dr1
        "mod_editor/core/nfl2k5_weekly_progression.py": "65ef018235c64b8a77ce8497ddeb24274c269dab793d2ea4db27293923817d13",  # b778-pg1
        "mod_editor/core/nfl2k5_player_progress_screen.py": "34bbe489b3c15b5ff7ecbf228172ef04739e22c137101ad720a166c44f25354b",  # b778-pg2
        "mod_editor/core/nfl2k5_player_progression.py": "9da8822601e9ed64a1da56af27703ca58238868eb99151cde1d4f90838a52b48",  # b778-pg2
        "mod_editor/core/nfl2k5_franchise_extension.py": "4d063a601cbc6a2821bc825076b76ff6e6fce36817ed7009dd5e398541a255fc",  # b780 j23
        "mod_editor/core/nfl2k5_franchise_footer.py": "4adb3adf63a559123cd13a82a0d710bab7d699eb3d0c296576fd572e7a6cdf8d",  # b780 j23
        "mod_editor/core/nfl2k5_player_progress_screen_b779.py": "176720be40abf0887b496a4b056581c2cc65d31e93c58821137692c50cc2197f",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_franchise_footer_code.py": "97e9c58bfcfa77c1d81a328c55db24bb7c745d0b79716c94cbb80fee7199eb89",  # b780 j23
        "mod_editor/core/nfl2k5_history_screen.py": "4fd2df87dad0d3df81df3323cbed66f30cb9358f696cda95a60bb0d58d46ba52",  # b780-int: j4, now reserved by the first space pass (imported by throw_tuning)
        "mod_editor/core/nfl2k5_history_screen_code.py": "e83a466e1541e76cf1066d8637f025c3bd5e13e5c2d845168b39750e51f514a7",  # b780-int: its generated runtime
        "mod_editor/core/nfl2k5_history_screen_code_b780.py": "fb6dc3c7a66c1d7b60887780b3ffeeb8240086d4267af50446a6eb49fba4aa0f",
        "mod_editor/core/nfl2k5_history.py": "bc882c896aa70a718cce97e946bf991998d29768debd99a4492d03ddbaf57970",  # b780 j23
        "mod_editor/core/nfl2k5_hof_rules.py": "4fe367bb5e8dfb9c3781fb642f2c9c9722052a875a34bca88b8d4113c0acece4",  # b780-int: j6's Hall of Fame rule, imported by the j23 history capture and footer format
        "mod_editor/core/nfl2k5_champions_history.py": "276ac2e36390dd3fb77af6a03481197308ba0a650d29af249d21faf4c47b4d53",  # b780-int: the champions history the j23 footer format and champions owner now import
        "mod_editor/core/nfl2k5_history_code.py": "e5668f98ba76bae4c7efffeaf44643003c367024735758cb406b86e4972b7fae",  # b780 j23
        "mod_editor/core/nfl2k5_history_code_b81.py": "3e62edc065968f1b806838bd20b57bbcd08f042035b336559171fc6fd5e4ae12",  # b82: the program before MyPlayer's points were kept
        "mod_editor/core/nfl2k5_history_code_b780.py": "7677da0a95a58b89dd5e5b46c6bd74f8d69fd11b73678daa74c4d55d7464c0a5",  # b81 HP1b: frozen pre-HP1b revision
        "mod_editor/core/nfl2k5_contract_college_guard.py": "4bf8deeb95c3718380e8dc248ec2a2f0c81116f304d1a93723e277cc4bd32fe6",  # b778-cr1
        "mod_editor/core/nfl2k5_coach_career_fix.py": "52ec538686341cd8e65d746ee02680749392fc4f933f3751b254252de6220c6b",  # b780 c1 (wired at b780-int)
        "mod_editor/core/nfl2k5_history_pool.py": "87c9d7ed38dce9e3c312251057b21a582d890de5848da1314edba4f31c2d5525",  # b780 hist1
        "mod_editor/core/nfl2k5_history_pool_code.py": "995183d82614a6d9207fcca2a5e43653e222b32117371e2cc40a7f035abaa578",  # b780 hist1: its generated runtime
        "mod_editor/core/nfl2k5_modern_numbers.py": "58b1674c0b1121539603b45e30073e14f6b67d558998b1d8584242f5ef1641bf",  # b81 modern numbers: mod_build loads it by name
        "mod_editor/core/nfl2k5_modern_numbers_code_b81a.py": "30782f89a5e13a1ecb7027f6264b578aaf2c57c84823cc38cb8c194dde29797d",
        "mod_editor/core/nfl2k5_modern_numbers_code.py": "d7872ec4439baf829567dddfa9dfc2f4a2f59661c6911c1f7a74e690a4b97c3b",  # b81 modern numbers: its generated page template
        "mod_editor/core/nfl2k5_load_user_team_guard.py": "70b3e0d9196a55d093870651173d83e305545f15118acd6224a9fb9f02ca7e86",  # b780 mc1
        "mod_editor/core/nfl2k5_save_list_type_guard.py": "569c301532f367d10c1f8f4c58c21d601b7ea7b267507e9df6c664f249521526",  # b780 mc1
        "mod_editor/core/nfl2k5_substitution_limit.py": "b36e97c9ded225638b7230847b53be4d987f00cb764561d87689cbf6137a9d5e",  # hotfix 81.2: at most 50 saved substitutions, in place
        "mod_editor/core/nfl2k5_show_block_guard.py": "fc29fe18221bfb7537db80066feb2cb5bcca803fd94a7f03d8553346bb997aa7",  # b81 ot-crash
        "mod_editor/core/nfl2k5_play_clips.py": "82ef4cb8e2014a3ba504f8fcefe68c87ce480bac6964fad2ddb59929929109ad",  # with the show block guard
        "mod_editor/core/nfl2k5_edition_save_notes.py": "d321ef80273c081bdfc4871c11fa52d3733a604f3b7968149be9b4ab84268d05",  # beta 81 review M1
        "mod_editor/core/nfl2k5_sim_cb_tackles_b779.py": "abf06ebd39ef87df155ba0ba323691a3481273d6087c5ca34a7dbf36acb59371",  # b780-int: frozen beta-79 tail for the previous state
        "mod_editor/core/nfl2k5_sim_cb_tackles.py": "e4319393507c0e19b5a723195ea180e0d67d4f723cd35bd68f53dfbe0a949c39",  # b778-cb1
        "mod_editor/core/nfl2k5_sim_rb_injuries.py": "a4cfd8894c73b4e9539746a8308f659330602eac7a73277eb36fb02d1e524568",  # b779-sim2
        "mod_editor/core/nfl2k5_sim_rb_injuries_b779.py": "87b8403aaba06c2fe1879de873188e465383abc636f7cd9f69ed51f8a6100a00",  # b780 hunt1: frozen beta-79 roll for the previous state
        "mod_editor/core/nfl2k5_sim_qb_injuries.py": "9a0f7ba54468e08a026ef1abd6de2d9a3f2e6171f91911e55d423ed3163b9e6e",
        "mod_editor/core/nfl2k5_sim_qb_injuries_code.py": "d279cee58b7db860975ed25b45fc07ae50bf0b36fc1c750dc5fad0162d3515d4",
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_slice1.py": "bb25da81abf8bd62c615d1cc676401a5050f4ab0f982fff243dea14af53cdfd0",  # b81 slice 2: frozen slice 1 bank, read to reverse a QBMEDv1 install
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_slice2.py": "a893ed713c2a16ec9a4fbf33d8e3cdc330d6f80578cd3d3eefe04dd9ee211873",  # b81 slice 3: frozen slice 2 bank, read to reverse a QBMEDv2 install
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_slice3.py": "ec6737ce9bab5695714c7956c932272af6fe33a63b8f4411cbe1f8de6497aff3",  # b81 stability: frozen slice 3 bank, read to reverse a QBMEDv3 install
        "mod_editor/core/nfl2k5_qb_room.py": "8aa7b2d615e9032781232e1333311ef751b2c7c7bc696959d41b15cb5034a289",  # b81 qb34: mod_build loads it by name
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_v4.py": "0083482b02da5f50dcd361a0faa48a47a98aba1a90046e624d31655941a3b474",  # b81 game outcomes: frozen revision 4 bank, read to upgrade a QBMEDv4 install
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_v4a.py": "1aef0dcdd56ca15ef2dd64ca64cf3323c52b0301d6f751cbcc68b92ca5b7b115",  # b81 #49 ruling: frozen revision 4 bank before the combined levers, read to upgrade a QBMEDv4 install from 11/20-11/22
        "mod_editor/core/nfl2k5_sim_qb_injuries_code_b81_v5.py": "d2bf4556e6dddc3860d57d6987e7823becd9277ea8cc75678c861db26d4381ef",  # b81 W^X: frozen revision 5 (9ae8a19c9) bank, read to upgrade QBMEDv5 in place
        "mod_editor/core/nfl2k5_qb_room_code.py": "5f4737e374101791e172b3ee5dc4b69ef41bc92c54717eeac87943b8577cfaaf",  # b81 qb34: its generated page template
        "mod_editor/core/nfl2k5_qb_room_code_b81_floor.py": "2889597567262f29ba55b8fc94edb1897ca955fffc887cd22d8c4a23fc75e646",  # b81 qb34: frozen floor handover template ("previous")
        "mod_editor/core/nfl2k5_qb_room_code_b81_3a.py": "e22305eaf475b79569e0e9000fda17c2355f19a796aaf2ca6740c6c6863b8b61",  # b81 qb34: frozen stage 0 + 3a template ("previous")
        "mod_editor/core/nfl2k5_qb_room_code_b81_d1d2.py": "75e3d11cd47ddf179718dcca9c8ba0fcfd744b1eff84a479a2a006e14aaf087a",  # b81 qb34: frozen D1 + D2 template ("previous")
        "mod_editor/core/nfl2k5_qb_room_code_b81_floor_review.py": "e953b3e74d3c5f3eafd91f2a29914c0fb994fe47d8fb5a7cca09156f691ce4fe",  # b81 qb34: frozen floor review template ("previous")
        "mod_editor/core/nfl2k5_qb_room_code_b81_handover.py": "9d3511d4c69d15dc3339b523d8b21fed506f77d36168eb36fd74a96de35fe488",  # b81 qb34: frozen floor + D1 + D2 hand-over template (b2672e398; "previous" since C21)
        "mod_editor/core/nfl2k5_qb_room_code_b81_383.py": "0ad4e4eec04c12f93814d10bb548e33dd3ae5069d9cdc801fff5896c53344782",  # b81 #49: frozen trades-era template (0a81b94d4; "previous" since the floor's F1 fix)
        "mod_editor/core/nfl2k5_qb_room_code_b81_f1.py": "60b522253d5b3ca43e8731cc82b9854b53e395b569e7421261af0ee0ee453264",  # b81 qb2: frozen floor-F1 / cb688cea9 template ("previous" since QB2 R1 bonus)
        "mod_editor/core/nfl2k5_qb_room_code_b81_r1bonus.py": "a9aadaa0245fad147c3ad641ee4c1a97374e362bba308230c0633482f0ab0320",  # b81 W^X: frozen pre-W^X (9ae8a19c9) template ("previous")
        "mod_editor/core/nfl2k5_qb_trades.py": "3047676c9fc89a2d47d5d34bbc08969da0b896e7166c6708732848e56a3ce9d7",  # b81 qb34 4b (C20): the room owner loads it with bit 16
        "mod_editor/core/nfl2k5_qb_trades_code.py": "dc131f229c326c3544bd36627b89da5f471e0ab31dbee353887195f36dd6a1b3",  # b81 qb34 4b: its generated page template
        "mod_editor/core/nfl2k5_qb_trades_code_b81_383.py": "36d9ac7d5e7e7368f3d9b650f0bde1065960cb0f61e21aa2c94d57c68ac2b492",  # b81 4b revision (M1/N6): frozen 383 trades template ("previous")
        "mod_editor/core/nfl2k5_qb_trades_code_b81_c24.py": "defde11b7bc58f737e69f56ded79e5c364e97f3643c165cda771fb67d320f753",  # b81 #49: frozen C24 trades template (0a81b94d4; "previous" since #49)
        "mod_editor/core/nfl2k5_cpu_trades.py": "2affc11e7fcaccdd158c6bd398c76b770e305e17d5302e76ea5b7abf00e52c1d",  # b81 trades-all (R6): mod_build loads it by name, right after the room
        "mod_editor/core/nfl2k5_cpu_trades_code.py": "813db42ba1568dda504a265574b9b144b18e483732c7459a890878df281b4c2a",  # b81 trades-all: its generated page template
        "mod_editor/core/nfl2k5_cpu_trades_code_b81_46b.py": "1ef441ae18b914f4d694dd0757b49415aafaecb5ecf8f193afdab0e06035a7cb",  # b81 trades-ledger: frozen #46b template (cb688cea9; "previous" since trades-ledger)
        "mod_editor/core/nfl2k5_cpu_trades_code_b81_36.py": "1e6daba875d3eb1053083370edb227fb2d4a057e42f2a133722d2440d13af9c0",  # b81 trades-ledger: frozen queue-36 template (39a2db96f; "previous" since trades-ledger)
        "mod_editor/core/nfl2k5_cpu_trades_code_b81_ledger.py": "5e85c6af9b248ac5e17b11c19525228884f8e9a05bd1c6e5bf8c0d747d3f4cd7",  # b81 W^X: frozen ledger (9ae8a19c9) template ("previous")
        "mod_editor/core/nfl2k5_helmet_side_numbers.py": "22a27734e0ce791d6d041a2803f8129d5dc0cecd8bcac52d6bdc64ac3d618e1e",  # b81 helmet-sides: mod_build loads it by name (route 5 = set E)
        "mod_editor/core/nfl2k5_sportscenter_news.py": "b1728d88122c5af8e220976b6b140ed33d49a914bc6b62d55b02ce9faddf9698",  # b81 sportscenter: mod_build loads it by name (MyCareer's guard reads it)
        "mod_editor/core/nfl2k5_majestic13_xbe.py": "6f138e640972665a3da065a5497b8bee11d33cb5ee6f6c45e5192591643cc98f",  # b82 Majestic 13: MyCareer's guard reads its call site (the per-frame update list, 0x64D86)
        "mod_editor/core/nfl2k5_majestic13_rig.py": "ab9ed2101ff1f76b4deb6ff85d12730165316f0184334c576e45a633b10f8703",  # b82 Majestic 13 (7c): Modern colour and the memory model read the venue's light rig
        "mod_editor/core/nfl2k5_stadium_sun.py": "a6d9f50d7707d7ba9a0bb15bb4777580e2e189e7ff28500e27408ecc6e7f3ecf",  # b81 stadium light: shares three places of the executable with Majestic 13
        "mod_editor/core/nfl2k5_sportscenter_lines.py": "b011726ac7d91c85a4adcfc5938a32e705f270daff995adbd22239040443f753",  # b81 sportscenter: mod_build loads it by name (director lines)
        "mod_editor/core/nfl2k5_sim_rb_injuries_b780.py": "0f14137670a5ca28b83092437dfc86c52fc4a5211a4b545271e16bb8aeef4f5c",  # b81 sportscenter: frozen pre-news-row roll for the previous state
        "mod_editor/core/nfl2k5_sim_rb_injuries_b81.py": "d5754bddee8481b13ee7a54af907ef494a5b6e042828a96e9d96dee6d375d40d",  # b81 economy2: frozen 2%-rotation guard for the previous state
        "mod_editor/core/nfl2k5_number_kerning.py": "75e420154305263894c9bd09eb9a3d5cb4ea447bb6250c6b76a8ad0a45093826",  # b81 helmet-sides: the owner reads Number kerning's state (same cell addressing)
        "mod_editor/core/nfl2k5_sim_realism.py": "58dffca094249b75464247c86f2a7b2d6de7fb56cfcf20b41a41103114d9467b",  # b779-sim2 r6
        "mod_editor/core/nfl2k5_classic_crowd.py": "f35b2df1f457eb9629f2d7367ae2f313cde65746c63dabe118780fa7f0311d99",  # b81-seamen: the Seamen's crowd, its fixed page (mod_build loads it by name; throw_tuning imports it for the cave manifest recorder)
        "mod_editor/core/nfl2k5_modern_fans.py": "5fffbca462b3ae79ecdff18981e26348e95fd22c5498bef20afe3edadf153226",  # b81-seamen: the crowd composer refits its spans with the 2026 fans writer
        "mod_editor/core/nfl2k5_sim_outcomes.py": "dd4d21e36281456fe93589738c6d5b0851e731279dad1f3d9285d1558e279972",  # b81 game outcomes: rides with Simulated season realism
        "mod_editor/core/nfl2k5_sim_outcomes_b81_r1.py": "412d8c4aa57baf848fd1c2a4a26c540175971fb480a80d50800438f737989bc8",  # b81 strict totals: frozen revision 1 page, read "previous" and upgraded in place
        "mod_editor/core/nfl2k5_sim_outcomes_b81_r2.py": "85e372f31c60147971e962ea8b18644d7499b50fcb7f1bfe68c6c6e22c7b4dbc",  # b81 sim kickoff: frozen revision 2 page (cb688cea9), read "previous" and upgraded in place
        "mod_editor/core/nfl2k5_sim_outcomes_b81_r3.py": "21868695a6c0df6325ca4798daa955d1b0b6694bc2f50f4469fda3721214f00b",  # b81 scoring2: frozen revision 3 page (bd3e4c28d), read "previous" and upgraded in place
        "mod_editor/core/nfl2k5_sim_outcomes_b81_r4.py": "69fb33241403e7fc1e66ae95aba5c3b37efe34b6aa7b1cb1915d5aaa68ee25fb",  # b81 W^X: frozen revision 4 page (9ae8a19c9), read "previous" and upgraded in place
        "mod_editor/core/nfl2k5_sim_outcomes_r3.py": "37c85c1f904036918d3ba9a3ecba8cfa8255513a71e0ca5cb64e21e81a8aef71",  # b81 sim kickoff R3-1..R3-3: late-pool helper riding with sim_outcomes
        "mod_editor/core/nfl2k5_injured_reserve_screen.py": "6a2e2a4399832a6158e856a6596d01cbd65a7552323bbba19acb0194b4561e81",  # b81 ir-screen: MyNFL's Injured Reserve screen (MyCareer's guard reads it)
        "mod_editor/core/nfl2k5_injured_reserve_screen_code.py": "a8dcc4caa9593b741b5dc892a462e12e3b2edd05f0498b6c1133228337d9a2b5",  # b81 ir-screen: its runtime template
        "mod_editor/core/nfl2k5_sim_int_tail.py": "b28e56ed46cfa2ee1fd72178248573c1953cf825d3c18edf5cd1c80517de5c6c",  # b81 sim-int-tail (I40): the simulated interception roll's scale and season-line feedback, fixed page 0x1550000, rides with Simulated season realism
        "mod_editor/core/nfl2k5_coach_pick.py": "cbe487b2c52e78f12f1b2ab88d27d199869bcfad922303692a00051eb33b1071",  # b81-playbooks: Coach's Pick for a person
        "mod_editor/core/nfl2k5_coach_pick_code.py": "15e517c97e516fa280a82e31ef5b249a58fc5c551dcc4ab97ace0a05097fb91f",  # b81-playbooks: its assembled code
        "mod_editor/core/nfl2k5_broadcast_look.py": "a90210364968d6a71b31983329efcd626a8cb27d3a5f252244e0a682f86cc203",
        "mod_editor/core/nfl2k5_menu_look.py": "3b9c2298e20739965b9980d46c0d4ddd79fa52bf8d2ad19677cef2c0aa492c35",
        "mod_editor/core/nfl2k5_menu_marks.py": "9ef12ea70c402bef613ac4279bef358fc5e34435a8786e8ac3419f300d3fc438",
        "mod_editor/core/nfl2k5_jaguars_logo_2026.py": "bd31c1a3ca1a6cd1fde17e80343438c8a49416dabe4cb2a91a157c8ed315b9dc",
        "mod_editor/core/nfl2k5_playcall_look.py": "8d8b73c689b5878d875973c04bd8ab98012b612294ec2fe68862698f755f0305",
        "mod_editor/core/nfl2k5_last_play_look.py": "0ec0df973580f2288416fbcb1076337a4fae88d6703fbcec9a0d4c0cbafb4f8d",
        "mod_editor/core/nfl2k5_mynfl_pages_code.py": "bd9de60005cd8ce0075909968980348648f1309cbcb98b11766ac772b9dcb1cb",  # b82: MyNFL's own pages
        "mod_editor/core/nfl2k5_mynfl_pages.py": "0b81268dc71ca94a854703cb14ba349e50203c9b797a28364bb684314424e337",  # b82: MyNFL's own pages
        "mod_editor/core/nfl2k5_menu_areas.py": "c418caa0662c260c2fd85df893a805851b5262e0d57ba29e0a08f4ac2b53116d",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_create_pages.py": "810dab46924cc19d972051e2766d1b9ea3569416a27817e8d48fecce141d1a7d",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_game_ticker.py": "f95f1eb9d94c90ead271c518d13ad619c3d738d88cd33abfe17eea6120385616",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_game_ticker_code.py": "b73dcf605467b8fb0286e282287cc7677f6a326159074caf9585db4c343aad64",  # b82: the areas of the menus; hotfix 81.1: GameCast jump-in guard
        "mod_editor/core/nfl2k5_game_ticker_code_b81.py": "0ce62a0479b2043f78df616344dc0be3ea71532ddd3db8561953d488c774a6cb",  # hotfix 81.1: the v0.10 form, recognized and upgraded in place
        "mod_editor/core/nfl2k5_gamecast_live.py": "68173f1fc06719dae25e04453d6ae84b56867f665ddcd04f8b45567eceb6d968",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_custom_intro.py": "9f0724700c61178187e8e82977903e080368c20b2636ca1f58695a4840db7452",
        "mod_editor/core/nfl2k5_intro_videos.py": "56a9a6d81cc228f891a4512368df11441e29d003d5db1466680babaaab8cab4f",
        "mod_editor/core/nfl2k5_main_menu_film.py": "e39ae05b797a4cf582121a3003c0fd3adfb6397607d6203d4557b80eaeae58fb",
        "mod_editor/core/nfl2k5_sofdec.py": "23cea58e2ac3c756a2a11bc91755eb4fd59bdd39952e675082ee197d0114920e",
        "mod_editor/core/nfl2k5_loading_show.py": "bb2bb36aed288ba338854781bea7966c246d4514f621ffabef06de3cbff0643f",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_moments_look.py": "96a41d0175f82c6df0de6d02da82019c3ed069dd2486fbfd7a925941cc09fc9c",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_profile_pages.py": "c5769b899fe25e7b85af76a93ef235b5661c5f403a62872ad8bf99e416513b41",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_manual_text.py": "6fbec22e55b66388a825a50655f46c558fa85b6da3879b35dad22d45ecff94aa",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_honors_history.py": "41b46dbe4d30b6b7fd5df39587ac3c3294821ea7a63eb256c58d9141e770f15f",  # b82: the player trophies read it
        "mod_editor/core/nfl2k5_player_trophies.py": "a90411101b90da05d6f40f9f2711bb55cd19f7b0e2df6b02aaa855cf2e5df0c7",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_rest_pages.py": "372051942bcdef68d9368b41db2c8158ce84e8b4a02d51f52bac4578c3c4bd12",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_fantasy_leaders.py": "14ea4959b872e39126faa76bfdc2e3191ed3d66409973a94c96a0cf94a8671b6",  # b82: ESPN.com's fantasy points (option fantasy_leaders)
        "mod_editor/core/nfl2k5_sharp_helmets.py": "d30719fa53b5aa68f1a5abd7a0bb013a0411fa8754a7d163e543feb146bf1914",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_profile_pages_code.py": "c9441fddc145e8e2f2dfa4babaf17de1c8e6d8e24d5fe011d036daad22ade57e",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_team_select.py": "5a42eb06ebedf8a8ef06f62d98e5fcb98ac9bea0275501e19f95979beda21a2c",  # b82: Team Select
        "mod_editor/core/nfl2k5_team_select_draw.py": "29fa8cda4b4d3b89956654fe667119df4f847584ed2e7e76ba62f0a7c8734caa",  # b82: its large pictures
        "mod_editor/core/nfl2k5_player_card.py": "398be155c3c4ac9d56decddb3ed807f99e229bafb8819f955c43ee944bbbed36",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_controller_assign.py": "3d7b171e3403d39eaa1d1c257811cd4d5ca6e8a53a9c4ba64a1dd702e02d5618",  # b82: Controller Assign
        "mod_editor/core/nfl2k5_roster_table.py": "28a12446e97e25022918dcad49e795b0799b09994a4f5a1da319583ceed698c6",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_sportscenter_code.py": "a2936be60b008661f79c6578733bbfd6d2316a8998af5bbf3a11d90bc5d5bce5",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_sportscenter_look.py": "f7655277aa95c3766d0b499a01c2f8e0dad0b43726e4107ae6fbd1abf9a264c2",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_sportscenter_studio.py": "49f64f3e9165f533865f9355af116d322f8f42cc05f3172dfa93076885477b74",  # b82: the areas of the menus
        "mod_editor/core/nfl2k5_pause_look.py": "3bfc903622a0f23d532e54c4f54d197ffe5634ddc6f30032f0deb53c9e479e42",
        "mod_editor/core/nfl2k5_field_route_look.py": "1766f44bd9ded494e79414c35a6f291bd59b7cdf1460a4deb6efa214a6cbc0b7",
        "mod_editor/core/nfl2k5_caption_look.py": "d1ccef44186a2f1843d1af7e87f877bd82f05290c3aa018f3331960877506bdb",  # b82: messages on the field
        "mod_editor/core/nfl2k5_kick_meter_2026.py": "dbeedf792953adf8f22f5635ca2b9b9252ad4d8d44fb8d2c37e6223d26c0cebc",  # b82: now read by the field bars
        "mod_editor/core/nfl2k5_field_bars_look.py": "10da751876731a81b8a10c7986962af38e84e14b91088decb09ab962c2155fcd",  # b82: energy bars and kick meter
        "mod_editor/core/nfl2k5_player_label_look.py": "5f410b4d939c95300b2d7f1e68bcbcbd47a428980cf9a2f03b00cd1d6075fbd0",  # b82: name, ring and arrows
        "mod_editor/core/nfl2k5_player_marker_look.py": "eed2b3f7b035d1f3eeed9c0a5342cad24077cacda0c1869215ba5e0504f94005",  # b82: the switch over both
        "mod_editor/core/nfl2k5_audible_look.py": "73b9fade6fd55b91762397e249c288cbe0e269beaa53bbc79c4554f572ce88bb",  # b82: audible panel
        "mod_editor/core/nfl2k5_old_club_marks.py": "a9051eedb4a4d55036759f48b6a6658f060f0ec949c4743f47363afd8c443cb1",
        "mod_editor/core/nfl2k5_presentation_scenes.py": "dc7951230b338d464687bd31f69cb04383bfb56f955f03eeaf82e43eaf060f8e",
        "mod_editor/core/nfl2k5_espn_wipes_boards.py": "17af461361138baf2319480b7ea1dd8ebcd16b9befecb9e18683b67d3bed735e",
        "mod_editor/core/nfl2k5_espn_panels.py": "1c4af5f20c8cf98e35ed047fed62142309ab2b420a230e0229a4af087f88d2cc",
        "mod_editor/core/nfl2k5_espn_cards.py": "1e63de7f20b9e61dd10bda9353a1e546076927baf346538f2f12609d0f64127e",
        "mod_editor/core/nfl2k5_espn_cards_b811.py": "27a9e58d4c46d411c1cfcb81b895bec99f977f8f3966fb6e454d122c95f745bc",  # hotfix 81.2: the coin toss card of v0.10 and v0.10.1, renewed in place
        "mod_editor/core/nfl2k5_mynfl_captains.py": "a83d35c139e7358260b91806fd1c17febeb999e2958b0f9d54e2aaabb682cb85",  # b81 MyNFL captains: name them, count their seasons
        "mod_editor/core/nfl2k5_mynfl_captains_code.py": "7fb28add5110b3d525a3362e6e6549f42f11067550cea65aeab5c5fb100ebfd2",  # b81 MyNFL captains: the generated page
        "mod_editor/core/nfl2k5_comp_picks.py": "35a70f5c2a7b4aa936aca2239857e5cf4a980601e0cd22a7eb8ff390a3814a1f",  # b81 W1: compensatory draft picks (Rounds 3-7)
        "mod_editor/core/nfl2k5_comp_picks_code.py": "309ccd3ba639c174f158da1459a67d8694d2eb89414d66786882fcb0e41c8044",  # b81 W1: compensatory draft picks RX page template
        "mod_editor/core/nfl2k5_stadium_sound.py": "4b11e586f4f09e49c918552904e392bb26a09039a7e6c7dcf3d24fff0a015006",  # b81: real stadium sounds (the fixed page and the clip table)
        "mod_editor/core/nfl2k5_stadium_sound_code.py": "ea0f2bfc237dd5ce4c56b1d704eca8154d12b5c70588276ce226efa7c1b772a8",  # b81: real stadium sounds (its page template)
        "mod_editor/core/nfl2k5_stadium_sound_library.py": "d82461b14cd0e9d504866ec0eba0ed352907aaf4d54bd58a12cc69f56d251934",  # b81: real stadium sounds (the shipped clips and the disc step)
        "mod_editor/core/nfl2k5_sim_scoring.py": "290999b331716cadf5960c506a4b502267b99855b1a66678d07e2f09c37f2453",  # b81 scoring: in-place simulated kicking, installed by the QB option
        "mod_editor/core/nfl2k5_cpu_kick_aim.py": "cc41567cdd80d6149af319cb2502b62f8d8ff32ea9263b1cdeee388bb9463f99",  # b81 scoring: CPU place-kick aim (imported by throw_tuning)
        "mod_editor/core/nfl2k5_cpu_kick_range.py": "9448726ee8bcc9c906c498b9a04c9e659b32b6cb06f09e84d517176895408365",  # b81 sim kickoff (SC3): CPU kicker range, with the kicking fixes (mod_build loads it by name)
        "mod_editor/core/nfl2k5_cpu_long_fg.py": "0066a6e7e8924ea0c2efe09e19a670ce14bd0cde70dd88e1360f1f94b3adaeb1",  # b81 sim kickoff (SC3b): CPU fourth-down long field goals (mod_build loads it by name)
        "mod_editor/core/nfl2k5_line_play.py": "3d83a448d5955c246b6d66e4687f5d1554d400849b59b3c5b067a82cdfe66a36",  # b81 line play
        "mod_editor/core/nfl2k5_line_play_code.py": "6cc2cd674636bbffd8b4602e3a2b619d100698256dffb551381effc707e86ee0",  # b81 line play
        "mod_editor/core/nfl2k5_sim_realism_b779.py": "687a35375780ce07948ba555a8c189167586393c5de6f48d954c2902a71010ad",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_standings_records.py": "643ad5ab61b0499bfd43f7f62cdd036d1c2b4fe4e5cb0f0975829aceca837bee",  # b780-j1
        "mod_editor/core/nfl2k5_standings_records_code.py": "b5fa55b20ca61daf797ba9433ec4a950c14efccd71a0ec90a132a03102aa1e5e",  # b780-j1
        "mod_editor/core/nfl2k5_trade_slots.py": "4d3a450d5d7d9a0e196a7eec7c0018c4392cf7e7587feba6001d3526b0d2a6ac",  # b82 trade slots (in place)
        "mod_editor/core/nfl2k5_trade_slots_code.py": "5fd93ba5879a14762afc223776d36ee1b996e6744b283f5711f0ec577d79af95",  # b82 trade slots (in place)
        "mod_editor/core/nfl2k5_trade_story_guard.py": "26484d21b383ff61db96e8ff2e1d7aabd7011dabfcf52d7607ab1b552772b57a",  # b81: the trade story at 64 MB (in place)
        "mod_editor/core/nfl2k5_save_room.py": "9d7a81d5664286e5431c82b6526e82a1a5667dc5a203474a38be2a9723edc16a",  # b82: room for a league saved over an older one (in place)
        "mod_editor/core/nfl2k5_rookie_caps.py": "0adde5ab6d3cf5aaf216bfdaae7201aa578109e615001c8800865a29a0e64982",  # b81 rookie caps
        "mod_editor/core/nfl2k5_rookie_caps_code.py": "b03d8526ac46e5fa41ab5416b6edcc39c16d31949045e5c9da70ab4b6c99faaa",  # b81 rookie caps
        "mod_editor/core/nfl2k5_small_y.py": "12e6b3ab9f9052306789e2695b3f4a75122879bb43872600c2eb57cc18b607de",  # b82 the small y of MyNFL
        "mod_editor/core/nfl2k5_open_catch.py": "2c0c841e7856deb16dd4426eac9d679b02b250984db1c7a4708f1175408706cf",  # b81: the catch roll off an open receiver's arm or chest
        "mod_editor/core/nfl2k5_open_catch_code.py": "26e1027552d8dd7c0d0bcc63bae5162cf1b53080b8de0704484da84f82057e4e",  # b81: the catch roll off an open receiver's arm or chest
        "mod_editor/core/nfl2k5_qb_break.py": "0797537f1046ffa52e1c5982b5ac0207d831308ffd904ca29e66b762b7c553f8",  # b81: a person's quarterback can break a tackle past the line
        "mod_editor/core/nfl2k5_qb_break_code.py": "c1736ba9ed0c36f0a22d1b20104d7aa286a69ec7bf7e3e57e503928e600f1f24",  # b81: a person's quarterback can break a tackle past the line
        "mod_editor/core/nfl2k5_new_league.py": "9728da72fe33e4943f7f2ab4b28dd12eadd60e9e6591be33e1b3ba53be2ffe4a",  # b82 new league settings
        "mod_editor/core/nfl2k5_new_league_code.py": "eb421552015273813bccdc896c1ba1f224dfed732ce12caa48b794ad51d661e8",  # b82 new league settings
        "mod_editor/core/nfl2k5_scramble_blocking.py": "357b9f38f28c769dd825e1ca93c03ee94cc13c40968dadd6bb1145f89bbbac30",  # b780-cv7
        "mod_editor/core/nfl2k5_scramble_blocking_code.py": "658ec167085e6fc083ec3acde723db330280091624a413401c09fc3e73643611",  # b780-cv7
        "mod_editor/core/nfl2k5_audible_legend.py": "104528844af00d6644e3ae1fc9844ff5729c28e0d9b2c62bd11671b11163e425",  # b780-p3: imported by throw_tuning for the build union
        "mod_editor/core/nfl2k5_lineup_roles.py": "52752290dda557565d778dfd0e146ee08d16394243020d78c676db23b4e1d99f",  # b780 sub1: the SPECIAL third-down back + FB fallback (late owner)
        "mod_editor/core/nfl2k5_intro_autoskip.py": "a836a0f77a6cdf1402a1d4ec0c66ebe0ac0b5d973c36dcc007b6434dce0b6d95",  # b780-mem1: imported by throw_tuning for the build union
        "mod_editor/core/nfl2k5_injured_reserve.py": "28c7c804dc0e817d874bb6daca62e987658335eb95a4e914d3c5e8b6ad06dd78",  # b780 IR1: modern injured reserve (late owner, imported by throw_tuning)
        "mod_editor/core/nfl2k5_injured_reserve_code.py": "b56e068103d1dec7321aa4f76a6fb5a91c632fa33d9fc512ff69f9decf3153a3",  # b780 IR1: its generated runtime template
        "mod_editor/core/nfl2k5_franchise_ownership.py": "13ed403c379cdc31a835721deb2882f6ba6ad76fafb6d5243114ac2e34bd4967",
        "mod_editor/core/nfl2k5_franchise_ownership_code.py": "3ea12d0bb2f9abab63b1b53191478b799ae263de934658210bd2462e0a3e6993",
        "mod_editor/core/nfl2k5_franchise_ownership_code_b81_prev.py": "8d15de32686ddef3052c7321f1ae8ff4f00a8c7150145d4561ac71094f4b1dde",  # b81 trades lane: frozen previous ownership page (refused listings stayed)
        "mod_editor/core/nfl2k5_injured_reserve_code_b81_pre_ownership.py": "1e1f421ecfdc6dd9d40de2696d9fa9f146858b0488e46fe31f83d28ef5c4f387",
        "mod_editor/core/nfl2k5_injured_reserve_code_b81_pre_numbers.py": "2b1bcca499e6321285ccca8c6b06335961c6402f10df01ae4f9a83e58f219629",  # b81 modern numbers: frozen revision before the IR returns' jersey call ("previous")
        "mod_editor/core/nfl2k5_injured_reserve_code_b81_pre_best_first.py": "c509f4f0302948ab165aa216b024bb148d3dc65f1e122b2cb0b113a1d9c896ef",  # b81 ir-screen: the revision before best-first returns ("previous")
        "mod_editor/core/nfl2k5_injured_reserve_code_b81_pre_sf.py": "f1a3c0e8861edbe0f0162821dd386b730c37d90bc83e5218015cfe70d9c694fb",  # b81 stream-franchise: the 9ae8a19c9 preview's IR runtime, read "previous"
        "mod_editor/core/nfl2k5_injured_reserve_code_b780.py": "0435e068e930f74a937e075f0f235fc61d951ba7b12873ac2b6fdcfc17f3b78a",
        "mod_editor/core/nfl2k5_injured_reserve_save.py": "f64aab70048a78168f35933bfc6bcc73d58a6af2f22111fceccf4fa26d0da7df",  # b780 IR1: the save extension codec (imported by nfl2k5_franchise_save)
        "mod_editor/core/nfl2k5_preseason_warning.py": "e4e5352c1bf49a57e79d5c24ebd3c5c8cf8049144e3b794ebff82fd68533b046",  # b779-int1: imported by throw_tuning for the build union (693fe63a0)
        "mod_editor/core/nfl2k5_coach_carousel.py": "3fb2349914bb2a70530613d917d4b56e7d6ba52fccd9e5837933bfc96075615a",  # b780-c6: the coaching carousel (late owner, imported by throw_tuning)
        "mod_editor/core/nfl2k5_coach_carousel_code.py": "86cd01c57d294d3c34551f0aa7f6949764350a7343e80ef3ef596f52bbae36e9",  # b780-c6: its generated runtime template
        "mod_editor/core/nfl2k5_coach_owners.py": "97094f12b5bad7def37132988614efbd2f727a12470b98712f8725ff406c4029",  # b780-int: c5's owner patience model, imported by the carousel at module level
        "mod_editor/core/nfl2k5_sim_stats.py": "388abb0482d96a2d9029c8c1b8da3dbaea20f743cac8c41fb511fb78bab0956a",  # b778-sim1
        "mod_editor/core/nfl2k5_option_defaults.py": "385c945da42ac042bb737cf3fb4167be19631ad7811814401848d6875bf98453",  # b779-df1
        "mod_editor/core/nfl2k5_slider_default.py": "fa5745fd17b68eab08b1ececd2effe6e8acc6a26d3d47e8f7870ba3e837e6107",  # b81
        "mod_editor/core/nfl2k5_forward_pass_line.py": "824eb54d1ddc1e7f6dcc13fe6f29beb25f7aa0c1f02312f961fd261ff560f96d",  # b81
        "mod_editor/core/nfl2k5_smooth_names.py": "542199f372e11973d97e0f9f9c3bd28bff0c0cd41f060cd29744eea937f05086",  # b81
        "mod_editor/core/nfl2k5_start_screen_code.py": "055aa4d6af0af7d405eb4607e252a3c2d9cd6a453306da822c54de210837b12f",  # b81
        "mod_editor/core/nfl2k5_title_any_button.py": "8814db55f0d83d82c187bbf9a9199024b5b69b621de4c2e9a1570901663b0834",  # b81
        "mod_editor/core/nfl2k5_heavy_neck.py": "022eb519cd4afa6306827b5e5881a47a89d2f6049f0e8178ad22e4b3c9d45b26",  # b81
        "mod_editor/core/nfl2k5_full_picture.py": "d79705bc331d4e19c99c2db6881c48bb304837b2cec4ee857b90b1a7527997ad",  # b81
        "mod_editor/core/nfl2k5_name_small_c.py": "c5ec8de12631c74ffdf4d255c033387d5d90bba7fbe2bd39dffb26383e8e2ef7",  # b81
        "mod_editor/core/nfl2k5_quick_long_release.py": "007dcffb32ccd61421ab69a2248e9f837298d3851e58e7de5bac2191c71ef898",  # b780-c-release
        "mod_editor/core/nfl2k5_clock_led.py": "74180b16576b990e87c848d91520d6ff96c6d9310a7abfbe4772dec89176133d",  # b778-sd4
        "mod_editor/core/nfl2k5_module_loader.py": "99a167711fc8ac3a23d341cba4d37d38b9090e5520c2d9ad11203f631a68024f",
        "mod_editor/core/nfl2k5_crib_trophy_room.py": "ba9319261dee76ecefd98e5ee03798bf32ff36848d315bfdb81090c7cb13c96d",
        "mod_editor/core/nfl2k5_name_keyboard.py": "f1ffd4fa4d820cde1834c14d9ee6853f2f2c54598029b1e08807dce4a32ace04",
        "mod_editor/core/nfl2k5_roster_storage.py": "b2bed5fb92dedd9d1c4312a7e9344ca1558225d9ed12977e4fe69f4ca9d85bb6",
        "mod_editor/core/nfl2k5_safe_text_banks.py": "3450489bbd670a67d5551fc216e1b4535906b3e5c184e09b963b60142d139dca",
        "mod_editor/core/nfl2k5_save_rost.py": "df775f99aaa41a7e5ad099f0d8d7dcfe54321ec8651bd673b2accb36fd3dade3",
        "mod_editor/core/nfl2k5_save_writer.py": "494e62d6a830f1efcd37bea9250855e57e0385096c12d5c13855fca579d3d146",
        "mod_editor/core/nfl2k5_scorebar_v3.py": "4e3d58f8fdc71d6da202d1367826fec5e32350470dd88089ecfcb7d272ba67bf",
        "mod_editor/core/runtime_dependencies.py": "326c47fbd24a2cbd5e360b32fd8754434a8433d21bea7efda23bebbc0e9343ac",
        "mod_editor/core/nfl2k5_scorebug_assets.py": "9d7036c1a426faee7671337e976d6ef21ae8a7d4e01b03b9f1791651b75f6293",
        "mod_editor/core/nfl2k5_scorebug_exact.py": "dfeb54699c3c4efdf6f25d128924e99c9cec570c53e7632b004cbad9f2da08bf",
        "mod_editor/core/nfl2k5_scorebug_fonts.py": "b292f93b7bc25b64a379069b77c9172c1b92cf79553bfe4a7be835d1ad7119e9",
        "mod_editor/core/nfl2k5_indicator_names.py": "62e144cc3bca897c38b22cabbae65d9b833af2c5fe1fe970a26a735b0e57e76b",
        "mod_editor/core/nfl2k5_scorebug_ingame.py": "c9fa032a5484c0ba4c2fab2fe09bfe7b433fa4866b57903dd8394da51b9e7e53",
        "mod_editor/core/nfl2k5_team_names_2026.py": "72692d83692ca8c022d2585750d57e5ad3b92b80ddeb78411aa55b22a8459ca9",
        "mod_editor/core/nfl2k5_scorebug_mnf_font.py": "4aab9c01ea57c255671d7c3dde9e473173cf1b28fdd0004a4e2c053330415709",
        "mod_editor/core/nfl2k5_scorebug_resources.py": "92d83b8dd1df000506ee426c05c36825f15b40c140695bce76eb517cab37cbe6",
        'mod_editor/core/nfl2k5_scorebug_sprite.py': '18c1ae19430e1d8958bf15592c39af74c4082c3ce5b0ab50cdacda51bb836f33',
        'mod_editor/core/nfl2k5_scorebug_teams.py': 'dc71d9cf2087f1973ba999274112ed9c1aa3ec5368a779bfa343eaabc9e13538',
        'tools/scorebug_sprite/xemu_model.py': '1b97da7ecdf4e0fe19d6a1d7ea41ff3110810f14777da88f3ca94e18e1f110b3',
        'mod_editor/core/nfl2k5_scorebug_sprite_code.py': '0b4a799bc714fb2f1c337fe972a0d2e7ee3dfeec16342b53339a6e4c5ea5a83f',
        'tools/nfl2k5_scorebug_exact.py': 'b7d38b7f69174d22010d62b70c2834193f6ff0b7e42b7743f9a18013e00850db',
        'tools/nfl2k5_scorebug_projection.py': '1e06472e086a0c67abe19d2be10c03df456f67f2ed13efec3ed6ed31a2666734',
        'tools/nfl2k5_scorebug_template_proof.py': '6f21bd9fc54d472db03ad5e84d8344cfdb358c7e2e6c950134d80e5cf345bcc2',
        'tools/nfl_main_menu_font.py': '64ae881a6ccaede10d15dc3d68277d061c5ccb9f94ccdee5208095ca31316d60',
        'tools/nfl_normshort3_positions.py': '925147094fdf03d91ee0e0487b0dee3b632438c333fbb9f2b8ecb54a15cf19e3',
        "mod_editor/core/nfl2k5_scorebug_runtime.py": "18f242c4d6cff1971ec33716c3d5055223107d082ceea36d35b4ca911d589f28",
        "mod_editor/core/nfl2k5_scorebug_runtime_b779.py": "11e77fcd5105353eeb89132f1fcbe73528cb503b46c4be13f7e9b45d8a7b29a5",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_scorebug_sprite_code_b779.py": "9bbfcb2bd87febab32a6545413f679d422d423b484958ec969150bdbf4c3aa9f",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_scorebug_sprite_code_r16.py": "a5f78258fdf74a8558d7cf38f049492b9b06f6ba202a890bf3694b33f3577af2",  # b780 pres2: frozen owner revision 16 engine (b780 gc1), recognition only
        "mod_editor/core/nfl2k5_scorebug_sprite_code_r18.py": "1a1f82dc6e7575989ef96013e16f2d85e789786333ce4c28423e625d35f18399",  # b81-seamen: frozen owner revision 18 (and 17) engine, recognition only
        "mod_editor/core/nfl2k5_abilities_editor.py": "2d888091a09ae5d5093959d9992e02b41fbd27878de231e9060818bd2e89e648",  # b81-seamen: the tier capacities the classic teams' player tags are checked against
        "mod_editor/core/nfl2k5_scorebug_sprite_code_r15.py": "9dc1a847fa95ed628a9b0566c63bb218324828131ccd8b507413f58584c1ae36",  # b780 pres2: frozen owner revision 15 engine (b780 p2), recognition only
        "mod_editor/core/nfl2k5_playcall_layout.py": "5869d85646a3f04491fdd415bcd3239167c1229832d4523ed4a4d9fb0c2e06c3",
        "mod_editor/core/nfl2k5_playcall_layout_b779.py": "6f417b453783a751845d45e7d0c7987e2414cb86d03fd531e966533f4f8cd863",  # b780 n6: frozen beta-79 revision
        "mod_editor/core/nfl2k5_scorebug_source_art.py": "2ccce5d54172944a142786425de5b2a9ee4336c329086e7b92db170c94f98d13",
        "mod_editor/core/nfl2k5_scorebug_template.py": "409f7324352b88a6b4387b1f1a8ee1231c56f9674d7762ece24a8142fd2d2060",
        "mod_editor/core/nfl2k5_scorebug_unified_adapter.py": "3307d3b1777fcb51f112dea2c6c5290dd969c3037d5bc21112f9740b7cef9bfd",
        "mod_editor/core/nfl2k5_scramble_tuning.py": "f9e85191b7d93849a92a749385bdd746609465238e776ea0e7f072ac29bf2e92",
        "mod_editor/core/nfl2k5_screen_hooks.py": "5185bc40d24aef3bbf6235f8aceec826eaaff043e5c11318383595691e0242fb",
        "mod_editor/core/nfl2k5_screen_hooks_code.py": "bcab9155aceb1e62e2cb1e5a7b98231ec7cf101ae3623a8e0b2397dd4ab27b33",
        "mod_editor/core/nfl2k5_screen_timing.py": "8c7245f79a2c79df3974545b30db4de45c6b1b8071ff5d7a4bc396b2a9903894",
        "mod_editor/core/nfl2k5_season_cap.py": "dda1e4d3a11bfe798d837ab8629bfa1d4e90fc233417e39de1974ac1c5b959c6",
        "mod_editor/core/nfl2k5_season_length.py": "3ffa40af064bfd361239a23d84333e498f0141a6434d3460f5cf3482a98e999b",
        "mod_editor/core/nfl2k5_senior_bowl.py": "7dbb1ed4379dddb5141c22ed33f3670ba300cd6bfdde005539697e89a5102bb7",
        "mod_editor/core/nfl2k5_senior_bowl_code.py": "000abee8fc9bf5d382d4c8934a0509c32de7976805eadabb5c4aed3ccb0812da",
        "mod_editor/core/nfl2k5_seven_on_seven.py": "8d0da9680a0481ee861c45b0dc8f9e785015bd43e472796a3b6e781597244269",
        "mod_editor/core/nfl2k5_seven_on_seven_book.py": "4cb148bd14f33bc67eab092220156206565dbbde9f75a217712fdf98ece3a80a",
        "mod_editor/core/nfl2k5_source_cache.py": "04c9f2189947546d6bc124da57d02b7d3d22df7b39c292a0dae8662637bc594a",
        "mod_editor/core/nfl2k5_special_roles.py": "ac88ac8f7351656481e5b63cafdbd509aa0664951c77ecdcabdea54969d42c17",
        "mod_editor/core/nfl2k5_stadium_cache.py": "af3f8983f4312f755f27456684e6e27505d41eda07539ebcd813b90c81a88762",
        "mod_editor/core/nfl2k5_stadium_studio.py": "6b4456f70acaa620f36a2496b2e2af75948cd83f93dae49e3c189b0e3edb8988",
        "mod_editor/core/nfl2k5_stadium_texture_writer.py": "790527a2ce43a8a474fcc068fbcff71ff60f717232289530e00ec5de0f2f0dac",
        "mod_editor/core/nfl2k5_team_column.py": "beb4ef328d010fb4f22238ffe80a7e52afeb247cc55df37f5bafdfbd44931883",
        "mod_editor/core/nfl2k5_team_history.py": "ad59f19a1b6e508ad8cfe8d590cb756e76cbba8c394c3061c7fe53335e0a3540",
        "mod_editor/core/nfl2k5_team_logo_swap.py": "d4e46ff301b3449fc78a145548be2bcbc6104caad80563e1d940ef564fd73c12",
        "mod_editor/core/nfl2k5_text_catalog.py": "514706a38b28a4c7189f49e7601813cd55e16f1b9e81c9c8aa3e92c072e962c9",
        "mod_editor/core/nfl2k5_throw_arc.py": "0fbf33d12fe27a0f940fb7e13f375390b88701c4ccb7e89a1de895d8f66b9c3c",
        "mod_editor/core/nfl2k5_throw_tuning.py": "6fbc531bb98939175501eb8d17adf65309ef8037f9514cf8d44764eade78c2b3",
        "mod_editor/core/nfl2k5_resign_speech.py": "ac5eb9339872ba045db71f591d2eb3723d8d2290e2ce2ed5e478b279c2c59ddc",
        "mod_editor/core/nfl2k5_trade_deadline.py": "6d06124670e0c360c9c9600ee7010d8afd239df7cd6352e18dd3762fc72297f4",
        "mod_editor/core/nfl2k5_unif_color_writer.py": "5e950cc404e25c1fbeff7ee5aa2a3fad235115aeddd743e95be6862677a88324",
        "mod_editor/core/nfl2k5_uniform_catalog.py": "e297a2431241c8cc5b0fa38b42ae6ee77771094fafda28f44c98ad47dafe10b5",
        "mod_editor/core/nfl2k5_uniform_choice.py": "d618e2d8ebeae1443b0e9846e4f26d53cbc8d74314253798b860ddf8e9c312d9",
        "mod_editor/core/nfl2k5_uniform_equipment_writer.py": "0a81203ec407acd35c9685d158d75ba2fb56872f4f52cc58dd7d841b5d6dfb11",
        "mod_editor/core/nfl2k5_universal_asset_index.py": "9df3c0a754abcb60fa4db3afd0f9b8af364f60551014d259e2713f5387491421",
        "mod_editor/core/nfl2k5_weekly_prep.py": "d4fe6b64bab03ff1e054a3577b5ca020a69d5bbe1efcd4669541b0c7549726f1",
        "mod_editor/core/nfl2k5_weekly_prep_code.py": "6fde3006c4f69f1f0cee72f11cc7d27679388d0c22e43c449f47ca78046a0226",
        "mod_editor/core/nfl2k5_weekly_prep_code_b779.py": "aa5ca8cc6a4427c8c5a487d03a9b5cbdf858a8d44b178c0ca1c31eb21813aba4",  # b780 modes2: frozen beta-63 .. v0.9 RC revision
        "mod_editor/core/nfl2k5_weekly_prep_code_b811.py": "5f3e8ed77537d0a9001794c5bb1a5c9bc082e1d77005e3b28fffade352f011ca",  # hf812: frozen b780 .. beta 81.1 revision
        "mod_editor/core/nfl2k5_weekly_prep_save.py": "ddd593e89a3e9418a9c54888ba48eedea47dc206f1fa9f3def9aca0371062006",
        "mod_editor/core/nfl2k5_widescreen.py": "4d8a8b5cb3949b9e255e4140780fd2967a7e56c939d5642b6bae67950d787617",
        "mod_editor/core/nfl2k5_widescreen_menus.py": "31f948aee666ff8e143dbc0c93a735811850aa6485569f06a8f8d4be72d520f8",
        "mod_editor/core/nfl2k5_xbe_space.py": "84514ecb10df34f26f06bda64910f64599860d1e3fe92163536a68d7ff10b839",
        "mod_editor/core/nfl2k5_zone_drop.py": "96b915ac40cfbcb61b9bfa88a584a18841635e061947a7e1644ea193f83a94f0",
        "mod_editor/core/nfl_audio.py": "31193529647bd5fc35a2c25d38bccb83d20b16d46358169c26ced120c6c8e05c",
        "mod_editor/core/platform_compat.py": "2a6ecc781fa41534ccd947caab663d17610b0757029e37ec71abaef2e49db887",
        "mod_editor/core/recipes.py": "10d518fc5bf0dab89cc9d1b0b055dda880ad0f24e2e7aee8dbe9d74fda2d97d8",
        "mod_editor/core/sources.py": "f13242fdfe32da5a1fd98df430fe3790c3b0f9cae3fd996353d8cf11561c947c",
        "mod_editor/core/texture_master.py": "2597b4d177703f8c81e3c10eb9ded655390ccfa47f36bfab8d06fab1b0e79098",
        "mod_editor/studio/audio_annotations.py": "c45c94b011d703a24d063138f82477814495705c3b0055a9a867dbab453ba923",
        "mod_editor/studio/audio_bundle.py": "00aee00fcc3a34f4b6fadd180b5476533bf9f8b1b9e60b88dfd74a62c13ddad2",
        "mod_editor/studio/music_service.py": "a2e9fef44e00dde0f894e1a449a29e3f65a0e81054d85d97e89df58bc98c1ac1",
        "mod_editor/studio/project_archive.py": "07ee0383db64aac79cd2846903da63756b45b09c05118de4fd6fec612701c8bb",
        "mod_editor/studio/project_manifest.py": "9ba0fd3d5ce51c800959489ee1e5116a68ec123351cae66b7833da1a6f0aebd0",
        "mod_editor/studio/session.py": "a6720141e73a1ad28cd9fa0c0e3b2fcab407694d1bd17f76ece8ddca1a300961",
        "tools/apf_inner.py": "4175688c9df2cb8d8253f5b4d08570a3a3486cb9856d000a4146e5a952982847",
        "tools/apf_outer.py": "e9ce600393f9c9f6b372bb385e9486a655167bf6cc9ef256cc96c8439957cd31",
        "tools/game_audio_convert.py": "3ba3f1f4c2aa452198a12e65d8e93e8d690988d0a6a88c80d7c5de91c1e5a983",
        "tools/nfl2k5_commentary_swap.py": "d12b0a4595155acf97545b01fa82791b43357e5a07a1569a58b1135e9faa965d",
        "tools/nfl2k5_jersey_png_workflow.py": "d5042236dc3800e52325a163ad43efd1769ac71f38c05a4d1b8d3532f364184f",
        "tools/nfl2k5_kickoff_alignment.py": "fff12f8262ba65be8c4daa4ed40dd1f5ee03abc2f919323d547c491858ae56f1",
        "tools/nfl2k5_playbook_position_recode.py": "b366f0a5542c8cb241522b41b12a70682747613bf040257e2b500ae048704460",
        "tools/nfl2k5_scorebug_espn_art.py": "2f6d15ca6fa67565781ac284141b68ccee1d4c8f2b9c9c87132026842f06313b",
        "tools/nfl2k5_scorebug_layout.py": "63becc03d0ecba8841b5bddce2d4607680487a8673eccafc6ad9e68ce6a9b186",
        "tools/nfl2k5_scorebug_position_patch.py": "eb2b913bd4d0620dcefc4f280db1f6d73e4a5c348b0483a246bbf587506cdbff",
        "tools/nfl2k5_scorebug_reference.py": "6db4578848eb5d6fae31d260b944127172b4f8017db0f12dcb2ecb6db18b3d96",
        "tools/nfl2k5_roster_reclassify.py": "0f4800d1558de2c5b0f9f2722b5f3f5d7a4797a58f454f0a7db9179175af8831",
        "tools/nfl2k5_visual_mod_project.py": "e151e17768ec1f683097a91cc9813ec733598a6f6953e332736dc655ed86fcb2",
        "tools/nfl_all_texture_xiso_workflow.py": "61d0574ae5320cb7b12b96f1be0b34dcf1fdef363091b00de0fd0fac7130bd91",
        "tools/nfl_audo_wav_xiso_workflow.py": "d684cbe7b30f77caf808bcef3d0219777b333336ae5bee4837d10f69cc1d13c6",
        "tools/nfl_create_team_field_art_inventory.py": "da59018f1417871516b75769ea53a351a1d2b03ed855f985c1f88ac333b42489",
        "tools/nfl_create_team_field_art_png_import.py": "f4dff7694bb11f758e78773ff7e23b96500499f198e10efffd7e680765780b08",
        "tools/nfl_crib_bar_monitor_png_xiso.py": "d0ff8f4ebfb20e443dd12892e531a6ac1736831c182c35a19edb94a8f4cc8c11",
        "tools/nfl_crib_team_photo_png_import.py": "00c05c92fe9ee194b2c1c96830efc09aa99f5023687f29b5a08c16f3dbdf9539",
        "tools/nfl_crib_team_photo_targets.py": "e0ec8925ae179ce0955e32c681f7bc866ccd8807d5489791d8f9210bb955b357",
        "tools/nfl_dxt1.py": "a05a6133446afcd789b010b05b1de269b65554b56ea6a2aad4ce4bfa49ed32d6",
        "tools/nfl_jersey_tset_png_import.py": "af030703a499adbd9c2f3097ede4762ebfe4482b5f5222325efbafecd994155b",
        "tools/nfl_jersey_tset_targets.py": "6835fbeef8f34aaa137b582a386d630860eccb1bf17cc626232d3ff36bda02e0",
        "tools/nfl_live_face_texture_png_import.py": "e0f7398cbdb87a79593b5a8a61ec12b2ed3b03bb1966d4fb14f581543c2c7864",
        "tools/nfl_live_face_texture_targets.py": "c9748ee6cbb0441fded6c961ef25ec913e3294218c7892eacb731456c315f8d4",
        "tools/nfl_live_helmet_txtr_png_import.py": "14996e8675d80cf559668079993610bfe8de627d834f1b3242f55ba2952c6af1",
        "tools/nfl_live_helmet_txtr_targets.py": "26b18b9aa8f0afd71e0b137eef52f2cbfd0f2108cb63546979883446bc93325f",
        "tools/nfl_live_numbers_nameplate_png_import.py": "45b21b7b044475cbef907c1d0f707abf925ed87667c0db7697c7113ef0dcc70f",
        "tools/nfl_live_numbers_nameplate_targets.py": "0f925d199fec4d194b0402c4ad30d3663251436d2d9af36b77d09e0c94a44437",
        "tools/nfl_outer.py": "0f27ac4157f13704e4303dbf2e146427cc56d1d910a3e242fac4081a04d9ee6d",
        "tools/nfl_pants_tset_png_import.py": "63f0f7c0e47b785a712169076aaee8a08d3c5e4891ea3951661bc5587609c2c6",
        "tools/nfl_pants_tset_targets.py": "8d5f39d1ee9d62cf6b79600fde31adb61eb77914d49a4efb91e1da10266e3eee",
        "tools/nfl_player_portrait_png_import.py": "d5c9b0b869a02daa48892abf75f2efa43b7b6fa5d961b9bdb446d88327183f94",
        "tools/nfl_player_portrait_targets.py": "0121d71588ad717ca68f4b2c67dbf32f8d0d36eb47b7b1e28bc4d39ce093c3ba",
        "tools/nfl_roster.py": "d81cd9c95e792c3e8df827e9058323ee95b33a9b7833f6f06549355e77528b9b",
        "tools/nfl_scene_probe.py": "851841d8474dbd2e8be098a9c84537057fcc9ced9d4d74669e2b808e00d71450",
        "tools/nfl_scne_gltf.py": "afeb666595742e2a96075fb9d0edb4d8ac913b9e1c2ebfa6ed3ba04496a57207",
        "tools/nfl_scne_inventory.py": "0f58222812df6b380588f8b0a2592101136a863cd0dd170b0f32df726de2fc6b",
        "tools/nfl_scorebug_png_import.py": "0dbef5f87476633d91ebea19aeb86451dd5ac434743ef80a5a694cf4e3975440",
        "tools/nfl_sleeve_tset_png_import.py": "635e9a49707fcad189c490a988f6d7a9117ac27fcaf0ee2b5fc394cd20fb1c80",
        "tools/nfl_sleeve_tset_targets.py": "41cd48b6dc9f4779bca4d9e9ecf6e32246dfbc34034385c40b8ecf3ee933953d",
        "tools/nfl_static_gltf.py": "5249732b635374eb33bcb39f162224bccd2163cf1cfd01b1dfc8db42ac40bea3",
        "tools/nfl_team_select_card_png_import.py": "7012a7d75a4203016b532e301f9727ebf5d58f9f88dc1271087c5461e493af1d",
        "tools/nfl_team_select_card_targets.py": "125361ee0aefbcbb46da8d466a1d850c91c3d9f33ea0eced3f2240f4563d5766",
        "tools/nfl_tset_fixed_span_verify.py": "d9a60349538962cb7c3ea8e3d2461b118fbbc10d05e9b68f0fe010f8cc1c2eb1",
        "tools/nfl_tset_png_import.py": "b578ea8774d2b9b69581d766faabad12dedc0dc3e222217d87a1666d1a9f43b4",
        "tools/nfl_tset_png_import_dynamic_validate.py": "c54e1991cc9771e03b7f23dbf35cb6858ae48c269c607594c85aff191a124a42",
        "tools/nfl_tset_png_import_verify.py": "777ca0ed729e54c41f7b522c4b121f577a573f5b010a851ab36218fff472076b",
        "tools/nfl_tset_png_import_xiso_generic_patch.py": "a84699a55b7e34ff49a28913a7b892ce673fac4b78d427929683c2afc0c68cc2",
        "tools/nfl_txtr.py": "69b80e03689ec43b2141a40dbd4d6d9aabd67efa531d4bbf8c9e405ca13355e1",
        "tools/nfl_uniform_color_xiso_direct_patch.py": "bbd4f5147d19afe3ad3ff0079c5bc0693108b58956bed74444c659718aef4ceb",
        "tools/nfl_uniform_inventory.py": "f2fc4ee3fad2c7eff0e2ca669c7f2642cea38a8c4d5cafb6d17a9c0b6e042740",
        "mod_editor/core/responsive_json.py": "7fb0241f333733941dab16032bbcd1310fa85a46f850a7d774273ff68dccb18c",
        "tools/nfl_vc_lz_fill.py": "5e88706747932fc90293de9c2c64279ada233ab88c7e17ed5a1f0258b2e09633",
        "tools/string_table_inventory.py": "8f69e9b8fe016509739cfbf10594d25e34288ca062b13463d18e9cc9611caefd",
        "tools/xbe_info.py": "c7843c317a7ec022bc22ee6266b96d856b57233af2d6baa71ec071a94212e0ef",
        "tools/xbox_ima_encoder.py": "2f6c7209674d93c542f4c67fdab2ebfa4aaa8a6a21d6b4a08d07a9996bf79d76"
    }
    data_pins: Mapping[str, str] = {
        "data/nfl2k5_modern_numbers/numbers.json": "847e027758b39f0981403d8a2f0c643c5956dd6bada06fab8820acd6c7f27492",  # b81 modern numbers: retired and legacy numbers (the owner reads it at import)
        "data/nfl2k5_my_career_archetypes.json": "e7c4b05db6abba3edeb043a4b621ad6d6e8fc1cebb9c02199e8317274d0a602b",  # b81 player creator
        "data/nfl2k5_ir_injuries_2026.json": "cb5c0fd274d9f201b29d14287df95c9d9ef2111ab67ff8117f8b8c56dda4f3ae",  # merge r3 item 4: real 2026 opening-day IR injuries (the roster refresh reads it)
        "data/vip/coach_sources_2026.json": "54fac5e396a2d76c574d63b94217261c58ef2dbfa4f1906fbbade6e7951c9b63",
        "data/vip/coach_portraits_2026.json": "aa398aa7b0e695c73b4a809ba5886bb7df95d1c4173adb00f542d6fd0ccfebe1",
        "data/vip/defense_identity_2026.json": "12e2bcc1b7ede02dcac2d2f43351c7985e88ab4a62ad908d900168b4009a55e7",
        "data/vip/coaches/ARI.json": "7e3ff3fa8feb8cfc173f8798cf0cc909a67ed88bc42c9de7b59ffc5bcdf2bc5f",
        "data/vip/coaches/ATL.json": "1262bea79652c84003bc5378ba96664ecf6ac33118ed1cef9b8de0d08e1cb500",
        "data/vip/coaches/BAL.json": "61b71afaff430add317ec41e784fb7762e6655a2b6ab5ce0daef0db182c34018",
        "data/vip/coaches/BUF.json": "b5cd60a02870e94356142bf513ec3c33c3473416d27bd5d604fed91a527e3a29",
        "data/vip/coaches/CAR.json": "b1945c20a5100be2d85dcf485bfaa60f8eeb3aa97933a1d52b6921a98a0a41e1",
        "data/vip/coaches/CHI.json": "ad8752a59855ff9944e2904d186d1d65a6ffadbf924ece4fed678288762eadf2",
        "data/vip/coaches/CIN.json": "daaa8fcf41e90c628b473372cce9a138457602fbf76a7daf6faae2cf9f73c33d",
        "data/vip/coaches/CLE.json": "d2cb2b9d15206ff0b347130c8dd15c8267225e368b50402b318cde9107e64043",
        "data/vip/coaches/DAL.json": "84ead6762d7183cbb703283666d1c0acaf29481a982b1cf67ae86a97cb8c6265",
        "data/vip/coaches/DEN.json": "36d19250d8064cf7f3d21cf219ff8f74a56b157bd14b04185111a945aec71e14",
        "data/vip/coaches/DET.json": "e5f079b8ec60c1f28488b945b66aa8fbe647099fc0c6f2318e99e913cff172df",
        "data/vip/coaches/GB.json": "fcb7b198ba302dfcc986aa4015d741b418cb848eb6828bd60da577a4c6576360",
        "data/vip/coaches/HOU.json": "980620b956358f2b673b89331bdc9f9ba68aa35ab8b2edb60008a288bd313fee",
        "data/vip/coaches/IND.json": "ab2e96b36b9cae224e2021fd16e19c23fe1c28be5168e5e133eeb0fc1d72835d",
        "data/vip/coaches/JAX.json": "9b12badc922ff00d4ddc314a6edd35ca8e30eddf6c94d852560fff9e790a7c0e",
        "data/vip/coaches/KC.json": "a7cb10880ec66f57e7fff3024c98da5560db790b99086e16304b3fcf32926bce",
        "data/vip/coaches/LAC.json": "b09be445f9c815da1359758555a8fe00ab7a18e48c706b087d17eeff0afa4b92",
        "data/vip/coaches/LAR.json": "596517242c22cf75d831bbc39d7b4ffc81ec21409ad071c4dec7895d71ebb081",
        "data/vip/coaches/LV.json": "4ce20808afd74b5c3bbf2557be98c422973fd65ba7826705d76448185092c660",
        "data/vip/coaches/MIA.json": "bd1eaaaab49097dcb0e4ebdd60c6e0c6b524d2fce3174b008df7fbf7a10bd976",
        "data/vip/coaches/MIN.json": "95549689bcaea6039e337331d2f261ea61b4fae5d92ab1256ae9384eacfe5a62",
        "data/vip/coaches/NE.json": "fcd77368c040a016f263afbb469058d38ac61ecff17e57f7cf692f9d55950e4f",
        "data/vip/coaches/NO.json": "d3ba88d51dcf8e94684ed76f83ac3fa893696cd6d8be946ec2e022a5b68b3b4c",
        "data/vip/coaches/NYG.json": "62fbc2767a898d28066ae69fad481e0d70fb9768d55211a353a0c84be3bc5d37",
        "data/vip/coaches/NYJ.json": "8d027c5fe60c096e61330557aaf3647c93d10da57505e2b507f5e28d1b237caf",
        "data/vip/coaches/PHI.json": "949d9a6276bc0cd5275c1b710ee98dd8d2884699f594b7f383c38429bb119bc2",
        "data/vip/coaches/PIT.json": "454f34a191a37c7520836ae3f44867c597424f129737286f3f6e6bd198377600",
        "data/vip/coaches/SEA.json": "5dc07e1715109163c82beb8a3554ad3519f4e72687d8fa5874cd4a12d618546c",
        "data/vip/coaches/SF.json": "fa3032fe0dd344b817f4816c1790a99a6e05e13caa807780c87eca5648a65534",
        "data/vip/coaches/TB.json": "a96f1f201e15f97d61d958775a65551e4eb73033e00ccb06b7f63a84fb516959",
        "data/vip/coaches/TEN.json": "30382110516a5567f88a2c14d638fd6527149b7b1827ff0a3f90155321d8ee3e",
        "data/vip/coaches/WAS.json": "db33b129f903102087998eb27a320969333c30e6a1d8e98d265ed4c5cf6330bb",
        "data/nfl2k5_moment_era_kits.json": "6f7095e05cc31ece037aa40cf2d5b315c45566482f7b4a1a6a855067d087ac76",
        "data/nfl2k5_era_kits_pins.json": "de18bdf5f1b32067b286c72c275641a6e3498791f852b6bbe48ea2c80ad0db90",
        "data/nfl2k5_moment_kits.json": "5fe6779f61798a5de9d5bdcffd308d4012505671259b8e562495e859f91a4a2f",
        "data/nfl2k5_moment_kits_pins.json": "1534bb71b95b0eb6f3cbb71f3594d7893e20409fbdfe3aa0f49d78748d1da561",
        "data/nfl2k5_release_gates.json": "547bd69c2e5aaf02a9af59fe9d1f6e84ff40e483c3d1ae492d5b7da7dfceeeb6",
        "data/nfl2k5_unc_bowl_uniforms_pins.json": "84dc131eebe5188fbfc18eee5187abc8ac5aba572b3796a35d2cd905a2769fe0",
        "data/nfl2k5_nyg_numbers_pins.json": "e1d34f4a340820f6569f362a91e7a1a5f5f96fd74c3a46644d656500a392f2da",
        "data/nfl2k5_kit_fixes_2026.json": "d33818434feb3f30e5d2515eaae1b186f97bfc6344bd477298550885bce96156",
        "data/nfl2k5_kit_fixes_2026_alts.json": "23bd5cc123072931182a0df242abdf4e1c6b36c3ce57335cebb15f720e5b56fe",
        "data/nfl2k5_kit_fixes_2026_uf3.json": "8850133ecf6e856f59294b0229364ced1d48a6c7c7bafd3d739d1dc9262d391a",
        "data/nfl2k5_kit_fixes_2026_sea1.json": "6769c2d5de88e82564e877e29949666d24734a5b9e4953df8b8b796f1170b8a1",
        "data/nfl2k5_kit_fixes_2026_ov1.json": "506d9592290de13e4aeb17a23a0febf147e4392b985646ef9c0df5e15765c9c4",
        "data/nfl2k5_pants_hem_2026.json": "c85ecadefb53337ab7b97996b36b9c36d2119e4745f64e1bab34e321162aa9ca",
        "data/nfl2k5_glyph_fixes_2026.json": "a709d39b5fb5ab4a6f6793e6626d36771197c6a196c410b8057e58f899148387",
        "data/nfl2k5_nameplate_fixes_2026.json": "7355d418763d422acf76a0156db40f31fdb9587024529df646bd8fdb71ce2aa3",
        "data/nfl2k5_glyph_fixes_2026/TEN_28A0_digit_arm_7.png": "01252bae05b33caa13780327eafd8add37303d54bc27d46429cef61230a292d5",
        "data/nfl2k5_glyph_fixes_2026/TEN_28A0_digit_jersey_7.png": "5da1a357b81632f469e23f506155ff43af10b2fad036a3de285145e7b694c713",
        "data/nfl2k5_glyph_fixes_2026/TEN_28H0_digit_arm_7.png": "078b28a7a0ae54e18d08b4580155ba6fa49fe566932305c7decd795a96f6d17b",
        "data/nfl2k5_glyph_fixes_2026/TEN_28H0_digit_jersey_7.png": "25727ec3a92a703131e11766c4da6a781a63855be44d10a0a961e451cad02de6",
        "data/nfl2k5_kit_fixes_2026_ku1.json": "f7cfa948464bfee5082df3fedb580ecc143662aab745dfdb4741a80ec2ecc531",
        "data/nfl2k5_kit_fixes_2026_sw1.json": "a71b20265b39f25c97d518979f8cd2736ad97368f2b190ac1487fed1b036fe0d",
        "data/nfl2k5_kit_fixes_2026_names.json": "cb354c62aa6b6e8de0ff01e9f25937f0a2e54169bfc37932bd689599529693fb",
        "data/nfl2k5_glyph_fixes_2026_b81u.json": "64190ffa33e28a842e1cbb413100c6f4e4473869be672dd285a6a759f6c49361",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_0.png": "26d9a687f3d5b42b484cee12564b93815034384654dcc5e137e69957f89e20c9",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_1.png": "6388edb77bb69daddeebda1b96d96b2cf0532b7314a02492ea5f78290cff195c",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_2.png": "5dc0b5217b5df5da541acb6e87b9a9bbe4d953d7c505db3753f09124901b9ca8",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_3.png": "06b923bbc3f0ef44f2e3a87e2d0c69bd5a33d8f9e5a63fd6fb2812224827118f",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_4.png": "ec60757a89eec56eb4cb51296d1279dcb48165d981a8e4390712dd65490d971e",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_5.png": "0007ea69c17c4aa5f5ea826527de17280ca9e0716855d2161d01f5262857b3ed",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_6.png": "0c8ebbb3b2fdde5db4d21ef558cb1f44c8137a3acafcbcc3b6a91e8281f115c8",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_7.png": "aea9b035bc6002a1fc8edacbd90bf92efbbe7d45f89a78431abdf2dc1cfa14ac",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_8.png": "af14b2106f6660fa732d7f81db9f527a9cd9391bdd13b76b2ef3dbc26887b88d",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_digit_jersey_9.png": "1ae468d59da7633fb677373729d2df4a2f31cb5701d5799893e8cf4dd20e38a8",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00A0_names.png": "e1c023ca9337dac48af99103accceb54e1d1b62c24ba5318a99e08d6feed63c9",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_0.png": "09f227a1463e3d3e07c0b8ed96383c16e40c575f7772d452643eeebc6acd2acd",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_1.png": "c08191d18d99abe876117a12253c73623b5fd9f30688e6c2f1db9523cf5842ee",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_2.png": "322d2a8d0cfa36059ccb5cc40e429d44dc1efe0926b1903640ae9512ce4ad208",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_3.png": "033230579b3a60ff8f05a0a8bbd28e2e99280935d3156feaf29763e815a814c5",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_4.png": "080799f8c2149dff351d098c735dbcd420aaeb49e5cbe61c75ca4d17f3ac4162",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_5.png": "8ca26204d08dea440b6df16e9c799a4bad70a9be9130bc6fbb8a1cedf2c1a4ef",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_6.png": "3c4724ac12b20e524f19d6a85479c88bf1537b7f56602a4f7869283b49eb1300",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_7.png": "fa0712421aaac076cdd7e2b118c02e4e072a9473226b657de435889c0670251f",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_8.png": "02644868de5a98b9cfbfc0664ed438f933acc44fe514900a0af51fa5a78fa12e",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_arm_9.png": "14692c0b48a2dd55dfab879ec17e4a77da77a324996e2fcd35d9e4a289f88126",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_0.png": "a6d6bda51977a867ec996d373a2cfcb87a3e580062acda7652ac63ab3cf6d695",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_1.png": "9584deda3afb984cade02e04c98498d48b74d1896afd788a5b8bf4113227eaba",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_2.png": "1f39c157d2b84aa27315a1764f102bfa4bda9e134f1289183b2d8159a97087b6",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_3.png": "aa67380b3dbb2f7c8fb4ca650329725b455cc867d01b9a6da0282530d77d026b",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_4.png": "ee8e48efc1c022b6a39f6044f66fc497e8d17813301790d33651640719c21db5",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_5.png": "3d58a4e266b667414390fb816e4224ad68e840d4083c9b8cfcbdc8851eb06537",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_6.png": "5e283dc43f81aae07001535dc0a9f378c11f60207d36080055bc62020adef510",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_7.png": "169bcb26af7ee1616ca306329781145a2fc8ea8e7c878bd9ebd271a1aec7e745",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_8.png": "cad9475458bb6594dad79becfac37dbb71f80bcf58c5ec38f879802d4da4622a",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_digit_jersey_9.png": "2111dbed90563a3c2b5743ecdae254795d0c6ad223d726a8198a718803b48400",
        "data/nfl2k5_glyph_fixes_2026_b81u/ARI_00H0_names.png": "8af95febd15b64ce4b8239da3c0654059f4d840584c96f62e8aea01bdddddff3",
        "data/nfl2k5_glyph_fixes_2026_b81u/ATL_01A9_names.png": "dbf9f1a5ffc148c8bb6f7d5643b793c7a8257fcbe58178fbe6bfa637bdb8b17a",
        "data/nfl2k5_glyph_fixes_2026_b81u/BAL_02H0_names.png": "8b5bfff28269d2c5352d157e5d0211a74ebce98ee9fe0dd154475582346bc816",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_0.png": "4e1b612ff355170a68ad41dcc67571a3921ff4632bec0b41c13033543d27e88d",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_1.png": "1be4533843283c071646b6bda9fbaa01877b9b0c85b1fdce602d48f5f411888b",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_2.png": "f2cec0e12d01030ee2fd3e3a3315951199ff0f283a9c97e9652df8af01e41452",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_3.png": "50f1a9f41ba822befda6bc32d3b2a56b5ef3d06da71988ef8f5bd2efca7f6808",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_4.png": "b20b49da83f608e1ac31bf47b7ec0da89f0f2b1b2742bbbfea555a5696897be8",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_5.png": "886899f8fb796bc1c1fa4553caad08b4e78381d570eccc1766fa9d384c150150",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_6.png": "5c01afdb3d453b2b4bfd62245965d776579a1db6ec640253a1f34d01b9a42b7a",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_7.png": "2fc24d8e51628b1fabc14e536b7dab94fa52772b89ee4b31e3a20ecc2cacca00",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_8.png": "e8e71c700598ba45cdf07efde346cbaa67fbab2b013fb59939bfddf345d870ff",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A0_digit_jersey_9.png": "f6e2900abf01fd4b1a3982812c53e55c999b48513f2a1d89e51abbe0bc9c6c25",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_0.png": "64f073fa8987707e40703d62ad08b59d1c62384fefc8bc589acc0dc4f9b780ae",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_1.png": "e9c0161b60d67905cd1754b2720358c12f981b445b264343585614703a94ebda",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_2.png": "9d8896c96bcb9b13a30c82065f184d584c8aa9a2d9e922ec311ecc7f3f14a2d2",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_3.png": "b4568658ae1a3f944bc8eea526d78f4cdb53c19352b58f121c0ff5c63696c8ec",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_4.png": "45f54bb77475f2fe03342173a7f3fab40b307ecde333b11cbc22d127fcd74cf3",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_5.png": "c57f268ffa400a958223ba388f28a9cc000bca5e2859ebae99baceac7e72d8cd",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_6.png": "89544f3a907f1358c878323e7f2f978b9c51f1281072d9649aeb8808787787ca",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_7.png": "69ea06ceab43d66134c038844baed2b5e4caf41ed2c6d30582f7fdc1323d74ed",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_8.png": "b0a52e487df2780e63f4b3f272ca6836c396e968bef6af4ba1af8fa9a43ad289",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06A6_digit_jersey_9.png": "d2bb58a7d7480c43eb5513a460aa4047323928c6d5b035ca15ec1addac368455",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_0.png": "67e88d4aba890f79449c760999a720d507f84d35c738d2a1445f8cf6730e25a0",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_1.png": "f70a4694990db70a8594d5ca35b81f4bf431d3fe8caf695f1cdbbf434418e4fa",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_2.png": "ef4deb36ede2cf2fb0bbb4967bc3aa077fd5451aa231e66fa7d4da5dc66dc840",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_3.png": "ff22e18643a1a2e325e469fcf51c40652f3f862f0c545e222d1e6f16e4a7dc20",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_4.png": "1e1548bad01ae08eca3e4b158e7a27365309e89f0063e491af7a7fe0b366ef45",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_5.png": "9da49f2b6e6c8feff90c2cb9af1b82c806548aee815adeac8a39e61b97e42ca5",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_6.png": "453b0afdc536ff0b1f0fe6cb1366fb0296d2bcd13e8374ec7e3afe49dc65f9d8",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_7.png": "7d5e3613ecc953c611ba0d9ee5b861b5e39f258a0c12812e0bedcf62bef4d39b",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_8.png": "8002666a08c4c4fca048d162b1bba4def6eb9cb54624c16553b07ef0f91e791f",
        "data/nfl2k5_glyph_fixes_2026_b81u/CIN_06H0_digit_jersey_9.png": "ecc60d06a059712845203465143fdf2bdddff409aca391996427c00ea6e14556",
        "data/nfl2k5_glyph_fixes_2026_b81u/CLE_30A0_names.png": "984e38cefdb74e6f2d3f2813bcc53f1c60ac682cb7b98a9fb0b262da4c6b80a4",
        "data/nfl2k5_glyph_fixes_2026_b81u/CLE_30A4_names.png": "878203c70a53f773abe4d498d902aeb29c656506af095ef2c4e82d5c55957a3d",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_0.png": "f90a52f074f8eabc78d24ef2fcc908358c1761d938783afa6d2e82a29b22728c",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_1.png": "22e360031f7b86a7d062e4211a3888e60e28cef6f89d114cae6743a92add0c50",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_2.png": "8982eba2316206eb3646bd92072ef4527fd35848e42df2c58c5ea514e3d9c309",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_3.png": "45977a8720abbfcc031582e0e974435bdc8ff72223ae03d4987ce409948c80c7",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_4.png": "83f897256eac0ee6224cdf76a9552e0d6cda1ccf4dca407cacb80a74fd1d29fa",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_5.png": "5464f2adfd2c239573c8baa4450c421b99c08d1b03834c3bb173f3513578b5e3",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_6.png": "4fcae551d99890b51b29ed6c759984af84819ca11da473c37e94550e998d1bb9",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_7.png": "e92b3c715797cf18b7103a4292f33af0c3ca3ccd53416628d368899a4d935de2",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_8.png": "d6b344c48be9fdab22c0ef42c677125b77a75b9edead0a35a52c4cd8db823ca3",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_arm_9.png": "fe2b01056596363b0d94903b61c50106b42833144a6e4b81f261b1d53c29edc9",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_0.png": "cb41b4bc2dee5bcbe3b99ea1b1baf358fd5675a17ce78cd59a850fdd67a29e8d",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_1.png": "5f90d02ee52de8451e7e533ed1cf79b3a5ae7f20a788854432e9a99b3ec65b21",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_2.png": "e280eb6b4732a86fbb0f85627b8f3e5be235f75400fa887c131a4605942c3fff",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_3.png": "fb9c1737a110128637bc11c9fb1db5ffd5832cda669d9eed417587c7889144d5",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_4.png": "b3d647bedfa451c1e30d9cfd5c942e59f63be452f21624591f6fbadcf9578eb4",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_5.png": "94315f0e8891a0524772e63324560b572ffcaa3be691baf2095e1b58ea101f78",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_6.png": "a333d402986396a7e87c94de6d40211343445d62026c7f065675c34e0f6913af",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_7.png": "6328121511c2e0cd5dcf890771b09c8d0efd95ae6d5e1e974bfe4649b57ebf99",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_8.png": "ed6227aec8297228d3aefba71fb064ccbbcde1f49797e4a7fb3e6159f364b48e",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A2_digit_jersey_9.png": "eca7b850edd4756b0806f69cee7e2f972bac1cd915aec37f38b40cda564eb830",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_0.png": "efa81f56a2e92cf563a3630e6d064533c4af84971474f54f8f6ca160789ff265",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_1.png": "aa0c44cc91698e05aa5b008e9f7e0e3dd6d1637a0c7bf94975f06952588d5789",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_2.png": "2073a2aef87fbf0f06ef7efda1ff6d978a788877a0f215f13fa985c4b9fca1b2",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_3.png": "75f684ca4ff90e14c5c38dd44df87d4ec3fe6a5a34843cff79d7c8d70f57f33a",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_4.png": "1b52f6529fa25e26c8cfe50e890249db3c8e88064961da80e7a62a635dabc91e",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_5.png": "c1d6b4750b1f72185291aef4695a4398cb318f4c3fcce7c4462039465828935c",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_6.png": "8bd786a68260915a67236a8ca2500583b0317f12234bbee49c5bfaca9ccf7033",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_7.png": "3b403075cd67327b5f6e25aa0bce3e7a858ae0fd360efaae1bb8c27d71900bbb",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_8.png": "98d841237d395c4248b555fc57910452d034da9f43a66ce71e5a4ef892a77094",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09A9_digit_jersey_9.png": "455b8d996d1b7e555857c69c23c04c466668acbf4d55d0d60686e31cc8387839",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09H2_digit_arm_7.png": "e8aa701b948e5668cab133fce6dfd4566ebaeb77ad7d5e9d480e16363d7dcde8",
        "data/nfl2k5_glyph_fixes_2026_b81u/DET_09H2_digit_jersey_7.png": "a772a53be2788b16a985c59a95f68ad1f7f6c4d849dafa3f4462c9d0241bca18",
        "data/nfl2k5_glyph_fixes_2026_b81u/GB_10H5_names.png": "bf0f5c4ea308593f3f0bf223e3de2c4cf85cb2d8da2e35a79e71be7e62e8b537",
        "data/nfl2k5_glyph_fixes_2026_b81u/IND_11A0_names.png": "c149e9477a02f091dcc561a878e6cf6560821bddac59e13fdbf88309c4a341fa",
        "data/nfl2k5_glyph_fixes_2026_b81u/IND_11A3_names.png": "a14b2f73bec7000d1eccc4bad36be3036b76fe23ef91061a52de6f1b55205306",
        "data/nfl2k5_glyph_fixes_2026_b81u/JAX_12H0_names.png": "888a4b693598b11afbaa94248b2aa20e796058e65fd52bd49526268fd2809f98",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_0.png": "9700cbc5867fbc92c2d74b48a7d763f6a2bd6f8d81c355966b6ff74fb3f4827f",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_1.png": "b8dc64a931a02383abb9a0e45522e1f68186ad8280ff3bd1aea9b1451154a1c4",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_2.png": "82bcba6a69f5b775752f5f8e48bd61b8f9155bc09adf59cb374077914e564f5f",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_3.png": "68a06a0660b228d8c6c3969d40d054d5c13c034a20ca0a54b666f4019f816705",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_4.png": "2317bbd2aa2ba68c1c4400eaef3b58cbb735a90f19719854a7660b77a99dfc26",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_5.png": "a81b815ee12ccca17b56ddbf0ce7511f542c4d348c89b21370298ba7b9856f5d",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_6.png": "caf9193b8a2d2e13cf8485ca6f435863eda9c50c77085e48e5c5c2f4821b8fb9",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_7.png": "09aeb69a77161ded4a8b62a080f0a83d6c7aa6a82f74b276ba8e5ae0df9b32e0",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_8.png": "abe397d895eee5396a1f5b140d68f93fb643a4efcf82d2da0d517b90ea441954",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_digit_arm_9.png": "9bf8bf05148f104274356037d6acb1953aa43526f2d203a05b9aef4bf86f926c",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A0_names.png": "5cd5717d3ba95745824c37a872d9e6b067f8ca1958c57077045da31b10f19113",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_0.png": "88a51bd17650b4e3096a98a1de87d68ad9b0f37b864c66b7c2c08ec3fd5f1367",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_1.png": "1bb55a0e58f39f8625b183d1c5f0b95f63ef792dcb60741145b03eccf6ace5bf",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_2.png": "d88d0f7a742a441d859a5ee59fea72f6b814a982b25b184a2c5bf684838a40b2",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_3.png": "63183997f7a4d0f09ba48df20596b65fe6cd2bb172929ce4ecc10a66d043981a",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_4.png": "3edbf07fced3e963099f46d31a08b355e9b62ba537cce0aaf49a14358ffe7273",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_5.png": "b2637bbf5dd851cc61d038f74a057ae4d820e51b699b5760fa43a110b5992cf7",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_6.png": "8e9a85c5c5ef395aabc8b5215b72e2db77a8fc9a4e54e006fa7512988ead0211",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_7.png": "6daa94efb9631b3ef17d568e2e3f937e91719b480f722238eddc97e566297135",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_8.png": "30e73d1bf7cbdfc04861e8a67901f80c7b3a76e506c66de2bd0a3ea9223dad73",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_arm_9.png": "cf1f91c2b811ceb12bcad08a10f9de47ce7796e63c473f618cb59bda81fe3708",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_0.png": "90bd565b16ec8194249784bfbc111290973d794f318c0b8504d7f4f35f98988f",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_1.png": "ebd174dea9b315978f63f55db1551d56bcceeae04d3f2067160c4a8666f229f2",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_2.png": "ee4ac50208c7a4ea1291d10da1e293ef4a49799aa39f0e3be5e7236e388af67b",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_3.png": "0aded205b3432e7be583851342b8d9536e91d2214a60993caa1689ecdc227795",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_4.png": "47fa972193f97cb841cd363f699c27cee58637f589a0988f5a580b875db73880",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_5.png": "88e4ca4928506c1b88db51c878ba335c2f217ab57d9715da3c41c9d727fe8456",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_6.png": "9aed328b17c7906baaa03df72b10c05598c676e7f88e31ac6f42bc9b885e3826",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_7.png": "7595f88660ba16a4c1d1dafcdb2fe1461824eea04763ea572c5a593a8a6895c9",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_8.png": "e67f840185a86ccf86dace33391a7f1c983f18fedb8471c43614a474d15032fd",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14A10_digit_jersey_9.png": "407be29cfa6347ca09cfb4a553b2aefa44e877de11bfe680eb080cc1da003ead",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_0.png": "7454e424721defc3d66b2604e27565dbdc919899b1c599b42e72eb626ebe3a92",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_1.png": "f75309cc844030d515a6c7daa183761be73a56660153f08ed0f4399dcb51a3bc",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_2.png": "97c028d788958cbcb88c01cabb61810c28f018a53cefdfc737b67987daa8b0cc",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_3.png": "e55bfe2476f6365484b7cab21ec647e183f27d67ea9262e74f364f8da17b2756",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_4.png": "3e0b987ec89e57e21d637d4b3141a48058f95d1334c274460e0115d277160d90",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_5.png": "7beb2e583862bb74ec9fb34cb9ba782803b1946cf900c6f8e69140a68e927c31",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_6.png": "39c3ce203899b25c93fa799284a7bb8cf95882bc23dfdcbf4efda5ccf558bf7a",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_7.png": "5e47ea14159581e34e5287ebd340fdbe220def8765926e08c494c7817ff48102",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_8.png": "940a092d5a2776bce8eb123f504939288d12a6d6727b23d0a72a961468fbf4b4",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_digit_arm_9.png": "4d0cb29b471686cb30b899348b2ef9dc545efbde6408b8c7c3d4338db68d94ad",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H0_names.png": "323d2609029d68d62ece815aa74e487fa2c59158ab4eadcc78d66d269b976437",
        "data/nfl2k5_glyph_fixes_2026_b81u/MIA_14H10_names.png": "e493e766fbd84850691547c1afe195402544b56039cb45a1879dc0e9e2cccc3d",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_0.png": "14d7bc9ce2ea84c8274f883b9bf3df7dce7d0dfca44c65c1c11edb81b5ad3de0",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_1.png": "84c16129ffa3dd301bb4a68ef1f05929d68366e2cbc6ea354ad58e9346203827",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_2.png": "6a63705c0dcc114305620b11b55cc28a1d617a68826c986f7588adb4306cf35e",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_3.png": "28af6973adb17015e752a575428959703d01d1afdda7dcec3d9940067f3da860",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_4.png": "749b78896bff567c55b52ae43ba4b926795bb379e5077c54756c6352b76b4f50",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_5.png": "07a45a13455ba19e7d663eacbdd87ce9fafe74261e883a2a55362589c804a3bb",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_6.png": "cd505b51852c91e35cdb71778b65330c3037ddb64a429723515d1a4ffaf66639",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_7.png": "34f8248e262c4ea3d8874fcdeb9f7d71762e39f899ef9c5b03983578a650bedf",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_8.png": "07e3e0203bbf73b75875ed36daef65ad62ceb272f3551d74e5cf225c3a77bb3d",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16A0_digit_jersey_9.png": "e4850068561851c9d088231c9dcabe4b1e1500a38321256a0a052bfca4002ed8",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_0.png": "9221970ed7e83c00c7421d0114de9ed4fe70c3b4db51cd2fc63c1dd0c9dce112",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_1.png": "6169a54d73b6b63a555cb50b48dd668b2e8469cd12903f44f75b52750809df03",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_2.png": "7814d5955592bac35b85edb8c962a469e500bd24bde2917e0d3fda5a851142bf",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_3.png": "6e36e970cefe6520cc8e8932627e0314ddd13c30e6354ae03cb5a3a0a2dc4b53",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_4.png": "38c6f937ed0194d60fb47a73632b206b6de3bb66ebf9464936b03eba620f2346",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_5.png": "5d863be30d5ac25da79ccce5525a8f6a6f1f6b640acbb9ec9f94c8eab9c3414b",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_6.png": "cb9899775442c027c9b93d7e93cfb94a828d9d4284f72d537d2a2fbeae1156eb",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_7.png": "8e536f6829a6a0d526df94191c8d45886932685fbf8ef19215df19e26a6918e7",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_8.png": "8eafecc103bccdc8eae30914dcbd2407b05211f718f41dcccf8a22f48630cfff",
        "data/nfl2k5_glyph_fixes_2026_b81u/NE_16H0_digit_jersey_9.png": "e75452eb6951aae52b7bc894efdee112bf105534f98a42d9b4a22a03d8e35887",
        "data/nfl2k5_glyph_fixes_2026_b81u/NO_17A1_names.png": "5c7fd7414db7941ea7f5fdc3a31d5567f87d2d4978c70a03773626aeb140ee17",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYG_18A7_names.png": "e555d92e4fda290d6a90736c46d5a7101c57659d123fead6fc8328ddedf0c243",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_digit_arm_2.png": "d0fed3bb15c042590817430138497a70df7ace7c56163d32044afcf503ad2fef",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_digit_jersey_2.png": "8e472e5e68e0aefbff4aff04c3e75cb3439d9e40af6a8ae3e7ba797308954ff5",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A0_names.png": "77d3bd88536a23960be6ef0ee1505e58246d925b631dab8be6bbe6b096231657",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A2_digit_arm_2.png": "30b5d5c522f0c98bd5a08fc32e77f1b6fd73597bdcb9ad22523b03ce4debac3d",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19A7_digit_arm_2.png": "4f028b55a539218e791db196e5e96b89f183f24a1336f83e220f2db61f0da4c5",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19H0_digit_arm_2.png": "bd2db48b4fee62302330357d048cedb586a12d8b647ccfd8d140bf93c9884f2f",
        "data/nfl2k5_glyph_fixes_2026_b81u/NYJ_19H0_digit_jersey_2.png": "65bbaf358df77e73d73665ff23c3783a74af3d57c0b7c868265cf7245de5402f",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_0.png": "4e1b612ff355170a68ad41dcc67571a3921ff4632bec0b41c13033543d27e88d",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_1.png": "1be4533843283c071646b6bda9fbaa01877b9b0c85b1fdce602d48f5f411888b",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_2.png": "f2cec0e12d01030ee2fd3e3a3315951199ff0f283a9c97e9652df8af01e41452",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_3.png": "50f1a9f41ba822befda6bc32d3b2a56b5ef3d06da71988ef8f5bd2efca7f6808",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_4.png": "b20b49da83f608e1ac31bf47b7ec0da89f0f2b1b2742bbbfea555a5696897be8",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_5.png": "886899f8fb796bc1c1fa4553caad08b4e78381d570eccc1766fa9d384c150150",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_6.png": "5c01afdb3d453b2b4bfd62245965d776579a1db6ec640253a1f34d01b9a42b7a",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_7.png": "2fc24d8e51628b1fabc14e536b7dab94fa52772b89ee4b31e3a20ecc2cacca00",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_8.png": "e8e71c700598ba45cdf07efde346cbaa67fbab2b013fb59939bfddf345d870ff",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A0_digit_jersey_9.png": "f6e2900abf01fd4b1a3982812c53e55c999b48513f2a1d89e51abbe0bc9c6c25",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_0.png": "64f073fa8987707e40703d62ad08b59d1c62384fefc8bc589acc0dc4f9b780ae",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_1.png": "e9c0161b60d67905cd1754b2720358c12f981b445b264343585614703a94ebda",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_2.png": "9d8896c96bcb9b13a30c82065f184d584c8aa9a2d9e922ec311ecc7f3f14a2d2",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_3.png": "b4568658ae1a3f944bc8eea526d78f4cdb53c19352b58f121c0ff5c63696c8ec",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_4.png": "45f54bb77475f2fe03342173a7f3fab40b307ecde333b11cbc22d127fcd74cf3",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_5.png": "c57f268ffa400a958223ba388f28a9cc000bca5e2859ebae99baceac7e72d8cd",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_6.png": "89544f3a907f1358c878323e7f2f978b9c51f1281072d9649aeb8808787787ca",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_7.png": "69ea06ceab43d66134c038844baed2b5e4caf41ed2c6d30582f7fdc1323d74ed",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_8.png": "b0a52e487df2780e63f4b3f272ca6836c396e968bef6af4ba1af8fa9a43ad289",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_CIN_06A6_digit_jersey_9.png": "d2bb58a7d7480c43eb5513a460aa4047323928c6d5b035ca15ec1addac368455",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_0.png": "88a51bd17650b4e3096a98a1de87d68ad9b0f37b864c66b7c2c08ec3fd5f1367",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_1.png": "1bb55a0e58f39f8625b183d1c5f0b95f63ef792dcb60741145b03eccf6ace5bf",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_2.png": "d88d0f7a742a441d859a5ee59fea72f6b814a982b25b184a2c5bf684838a40b2",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_3.png": "63183997f7a4d0f09ba48df20596b65fe6cd2bb172929ce4ecc10a66d043981a",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_4.png": "3edbf07fced3e963099f46d31a08b355e9b62ba537cce0aaf49a14358ffe7273",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_5.png": "b2637bbf5dd851cc61d038f74a057ae4d820e51b699b5760fa43a110b5992cf7",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_6.png": "8e9a85c5c5ef395aabc8b5215b72e2db77a8fc9a4e54e006fa7512988ead0211",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_7.png": "6daa94efb9631b3ef17d568e2e3f937e91719b480f722238eddc97e566297135",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_8.png": "30e73d1bf7cbdfc04861e8a67901f80c7b3a76e506c66de2bd0a3ea9223dad73",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_arm_9.png": "cf1f91c2b811ceb12bcad08a10f9de47ce7796e63c473f618cb59bda81fe3708",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_0.png": "90bd565b16ec8194249784bfbc111290973d794f318c0b8504d7f4f35f98988f",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_1.png": "ebd174dea9b315978f63f55db1551d56bcceeae04d3f2067160c4a8666f229f2",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_2.png": "ee4ac50208c7a4ea1291d10da1e293ef4a49799aa39f0e3be5e7236e388af67b",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_3.png": "0aded205b3432e7be583851342b8d9536e91d2214a60993caa1689ecdc227795",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_4.png": "47fa972193f97cb841cd363f699c27cee58637f589a0988f5a580b875db73880",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_5.png": "88e4ca4928506c1b88db51c878ba335c2f217ab57d9715da3c41c9d727fe8456",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_6.png": "9aed328b17c7906baaa03df72b10c05598c676e7f88e31ac6f42bc9b885e3826",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_7.png": "7595f88660ba16a4c1d1dafcdb2fe1461824eea04763ea572c5a593a8a6895c9",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_8.png": "e67f840185a86ccf86dace33391a7f1c983f18fedb8471c43614a474d15032fd",
        "data/nfl2k5_glyph_fixes_2026_b81u/P2_MIA_14A10_digit_jersey_9.png": "407be29cfa6347ca09cfb4a553b2aefa44e877de11bfe680eb080cc1da003ead",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_0.png": "36c444dd9dee827e1a4ad72922ca182cf1fc0c60ea6f6bbab59a20e12e221661",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_1.png": "786873650107e86a357e5fde7149e73db3ac587f92be6b5e653f61841e75803d",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_2.png": "6f33559ab0101c6fb0147cd94dea94cc878f55a4c8a33561d3f125d2a80d34b3",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_3.png": "4a03284b68b1c91892c05a596e24bd966fb4657c3278a886f9f344920493f71e",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_4.png": "91819b14b493e34e36fdd971bd7b91ee7da549a87a30cfbad3bdec749210ba73",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_5.png": "6a528b873cdd0dd91fa47222eab1166b1201b592fb2501439582e579b3a2f9f5",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_6.png": "7e595fe39327990de270b3231e5912a50e02fa341b2c5b577eceab1cb0f289e0",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_7.png": "356ebb00828c98c969615dd02290557a598babe442efdd3832ef8a497663aadf",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_8.png": "0a4d10272792cd4756481b07aef25e045981fb294e7222ae763d8ff5b2cb6bbb",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_arm_9.png": "f1fa6f3aeab6ca2ee77a12cba075895e3dcfd6fe636ad48da30d7dab570e7c89",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_0.png": "224ce36677900dbf90ab78013556b0536a3537ea1ef9d90bfa54a249a0e14a83",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_1.png": "97b4bf9f589ed85809d424521373e8aa89c15abe2d9ddc86f3f5c46bd3f34124",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_2.png": "ce5f1fa3ef3da744297e0f1274e6a56c44491dee6e6e8270008e6739c8d20e3e",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_3.png": "13aa5e89bfeda627116cc3cb637af7ca92b90c0e4fc0738f313b847de5a3fb95",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_4.png": "0307e749f20043c7d6b5748449d41ac8d537e8128d0d032f690709ae7b0fbfc4",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_5.png": "c3fd8bb3460a502fd27f89dcb82a2ad7838998feab3c486331d4f7ecaf7f70ba",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_6.png": "417f6bfafbf4ddcc019b73b641ffbacbcfa602a0522eb755ee8a73154ae39ad9",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_7.png": "8f961d4ab6b4f32793ea9edb50573b88487b582c1570fa2ab21098240e0fbaf4",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_8.png": "f3870c1edff1a13a764d4af4f899e41829fa0d043d2971120169de9bfe1eca0d",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26A4_digit_jersey_9.png": "ecfeab28195b27c20219bd9353e55be58560f28222f085b3ef52d894dbfb84bb",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_0.png": "870c5077665b98ecce85397c0dba3aa535b084783c7215f1befc32de01e8d17a",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_1.png": "7267a141252287db2eb74d74765d50660f029bf973da824e9ca2d3a5f0090f20",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_2.png": "16c30f2dc2721cfdc8807d3d23e0b96ab9b462f6af96582a1fbbdf4f1b325680",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_3.png": "b0a1a10761de725fd7545b9c6a2036431982a67e22e5fb57c0b3473113b029e1",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_4.png": "61c64a0e049b40738abfdd149db30f072af80e4b42e2ba75c6a7e6cc2d667168",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_5.png": "b610938935dc9192539eda31c702ee07d92552bf223c9320d06065927295f183",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_6.png": "f1d8c583dc504e16588f54637635b85b41d0d511c27ce42af777ca51925a05e1",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_7.png": "afd6bec10604815964c6b5116777ce817a33afdf1ae2b2b9cb772693623bc35a",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_8.png": "15c6dd24d30a9009e167b8bd1ff0fb5334529e68179bc1a3ca5787dac0e72035",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_arm_9.png": "cd521c36555ca7490df18b18d9c63fdb33d014ff405e865633c617f0a3092d8d",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_0.png": "b799cd20012a45628ee4c2c1a1373bc30c09bdbfbceac9ae0e1ebed1e7a5995e",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_1.png": "8760526e4751c50e04ac1ac2573ed39ad5b2c53f8905bb519c62be6d860f7b7a",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_2.png": "7fe000e44b8ddfd418f8b8579f9cb5ba1c87099c53fd50f521e701316799d1c7",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_3.png": "f85f6f478150c37cf8f9c3ae1eb029e9492287a52c1765a81cca51d0e7d49606",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_4.png": "dfa888c450f1b963d9d17ec33dd57f8eb685b1584e31511d801652dd4e53a7fe",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_5.png": "7adedb21664547504fa4eba995b821799bffb1626c664d6721364659f83b3277",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_6.png": "b7fd5476540dc9e194f4fcd9eb60e14629e93675e82140733fdaae545e42457f",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_7.png": "96893120593042089f6ad2a2e97c5739ee5f53f6a5d65a7e92dee4029667febc",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_8.png": "5834598c952b7258eaca3aba78f21a54fb191fc3e5cc92f7212edf3700c681d1",
        "data/nfl2k5_glyph_fixes_2026_b81u/SEA_26H4_digit_jersey_9.png": "cfc4e6fdc39e8101c77ec81dd524665e3909772d77d8e572c4a65a1bf58dbaf0",
        "data/nfl2k5_glyph_fixes_2026_b81u/SF_25A0_names.png": "3381f6c3bd0ac0c90bf0d88eeeedc6d52f176640b683c60c4881fa66cac2d867",
        "data/nfl2k5_glyph_fixes_2026_b81u/SF_25H0_names.png": "4b3468ca6509a142d0ddd8a009746c0c255fa6abd4eac9b492ec26941a877f8e",
        "data/nfl2k5_glyph_fixes_2026_b81u/TB_27A0_names.png": "0b711b205cff5be9cb953d4fedeaf0f360261d47de302516c4368467acc968e2",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_0.png": "6aa01acc5a56e677cdbcdc72da1b28ea516c97e1a9ced5d245702016edf8ebb7",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_1.png": "64fd06af6bb93bc40b7df2bb5fd1054b9944e7c0ae25be42f1eadab0d8ad94d1",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_2.png": "94af7fef0df5af8927e649ff0cad3cdeb9eed269fe668c1d32f9203cad2f6bc2",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_3.png": "c8c0247de22449de33370d03979984b72bf14633ce771b6824d29dd4c8476135",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_4.png": "6940c97d59e6afbc359cb3b5160450884d9f5b473ccf522a76b2ef9dbd80bcad",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_5.png": "1714febcf1e12de93c7deb92f2c1314077d41e46a12a0325261b6b45033317ad",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_6.png": "3c24484eaee1593bd3816fb7b3b6b92d84ac5a06c12bd705d7881dd934f41c1b",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_7.png": "05f6edd7aa8ac85aa00a958f4103eac28cfe7e04871cd7c9ffbe07e11eabde83",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_8.png": "82a45cb22b7d7da34afeacc1497ee048ce170325b878ceb3f89d9e18a7e24c5a",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_arm_9.png": "7ada4d852ee5b84106294425387973457f13cc02311802e0a2a05478798353d3",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_0.png": "a2d641093d145247f216de24083b7d1438dc871ed27dd577e9181c042c043914",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_1.png": "83a530465269c88986635f3e7ee0713332148ad16094628d299b952f9f70f9b4",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_2.png": "e1aad4fad0034f4e42c14d16add8f09b5626bf9a47b49b489456ee5ef45cc4dd",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_3.png": "8742d99fb28cdb9a73be8c26a46175d95572c5ef08a2ff75874f94cc8036422e",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_4.png": "1d1fa9e4d5bc779add22fdb6730a570787ba54ce29e8a9efe025920a891aea63",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_5.png": "ab86fb70d41064d0c01a74a491b4116def644e5d65bbef6593ab0dbde424afde",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_6.png": "c13bf9cddb161ab75bdbfa1375969d55b8ea0acc370b34db63c40eaa4da01ed4",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_7.png": "34fc69d02c88c01d0d63d01821885e4e8ce5387e44378169ff72166c596dc87f",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_8.png": "5c1385b458f26e11bc5d04bf9884ca1936f74fbe42144c0a0f7a03c4fdeb93ec",
        "data/nfl2k5_glyph_fixes_2026_b81u/TEN_28A7_digit_jersey_9.png": "c75073a37930a06be156832835ba4c8bf6821a5cb4342f3514b288d40c316add",
        "data/nfl2k5_glyph_fixes_2026_b81u/WAS_29A0_names.png": "fe37715925ed8facc6605323a2349b4d8fc44a125f07bad5637f864e695c3846",
        "data/nfl2k5_glyph_fixes_2026_b81u/WAS_29H0_names.png": "30b8c99b2ddedb85d80472bd4bb3a35effaf7fe0b9d7de5c6a1c4a0264ae016d",
        "data/nfl2k5_kit_fixes_2026_b81.json": "d2a9e3239050947bc69a4ade58491b3578e3859d841831749dfd163ef24d2da7",
        "data/nfl2k5_kit_fixes_2026_b81u.json": "00ae98ee0de67671e95fe3a18f3f693afc897784c71e450e2b0ce983609aff58",
        "data/nfl2k5_sideline_2026_b81u.json": "e0f7e75031f6d6aac9aee5c066d59617b8e3001b3321b5986b408481eee3571d",
        "data/nfl2k5_relief_2026_b81u.json": "1c02b28b166e5792c6ffd74b7c14ba79a045f9fa4569d222a1310448b80eb81f",
        "data/nfl2k5_relief_2026_b81u/difference_jersey.png": "f4d24e2c69457b2b08c9ffb9fd9e3c023bea9d41e342842907b8286323f28387",
        "data/nfl2k5_relief_2026_b81u/difference_sleeve.png": "31bb10e5979ee53b022816f1311b4d53d949c606d888186ac85103104b1a7983",
        "data/nfl2k5_relief_2026_b81u/jersey_0b8d56aabd0f8354.png": "f446e07f1392406683bba1a1f3534580d9b3a1d55001695bd8f09a0093bcf03a",
        "data/nfl2k5_relief_2026_b81u/jersey_0ba7a3e6d1c29068.png": "fd95bef1d517f2ba2050407639c5f27c37cac2293f55044a43ee2af9d6a3355f",
        "data/nfl2k5_relief_2026_b81u/jersey_0dda0041b9df8486.png": "76cb097dd2d6ed9e528630c92f96949feb0d7881ce4b8db5ed09bd7f86f93db3",
        "data/nfl2k5_relief_2026_b81u/jersey_16826bc7e52e00a4.png": "4ca77721612f2103e2ddf4183f5b63c16a1e80c2168c8a8357605c7e60580d22",
        "data/nfl2k5_relief_2026_b81u/jersey_18516cd4b1a96ca6.png": "2089b8550fa77fe11a7e44c5969924e99a368052a13f371eebb73578f74460dd",
        "data/nfl2k5_relief_2026_b81u/jersey_19b9ed41c01633f8.png": "fefb8748276e57e2dcf56197a26dad1d7888bd650d0e8e716e2818c0bfd8a3ff",
        "data/nfl2k5_relief_2026_b81u/jersey_1ef55d30f6acf6d9.png": "74acaaf643fadf7702f967c636cb10824b8e193fb1fbd3a0fd29a02e2956ada4",
        "data/nfl2k5_relief_2026_b81u/jersey_2bdb3c7877f35ca4.png": "e7ed5afb0a24e984165079f43b4aebeeaa2028c75b8869457a1c07ab11eb9c7b",
        "data/nfl2k5_relief_2026_b81u/jersey_2cf31cd760243619.png": "de99bae4696466b925dc80ae32f83acf2f1d09915c6c38adbf4d8c7a10249b5a",
        "data/nfl2k5_relief_2026_b81u/jersey_34ddadc25741aa77.png": "51c454f313aba86be26722c1b8ec521489c17591e75c9588abc3924e60bfd6a9",
        "data/nfl2k5_relief_2026_b81u/jersey_3e713ba1b55e838d.png": "6e6cbdc2dbc0374c877b473de87d13a8f5b0cba2eca6dddc2f6ce0b3cd34474a",
        "data/nfl2k5_relief_2026_b81u/jersey_3f688c5cb497a7c1.png": "49bcd117e62ce20fec9a4e91f9dccbfa1ddf92158a4a6d9ac2bd1f45c3cbf42c",
        "data/nfl2k5_relief_2026_b81u/jersey_4726bbd20e019079.png": "8520f633dbc33e55e42ad1177eee8f6ac13f00c74ecf3dbe32f93126e01e0182",
        "data/nfl2k5_relief_2026_b81u/jersey_4e3f98ad6752ed93.png": "7b6ec108b66081d0f4e3221dca40093a86dce120597b353b2389de8144a69869",
        "data/nfl2k5_relief_2026_b81u/jersey_5082c749b41055eb.png": "77874c83d059678ccad5c5aedd3c6b668c3ddcce76b3e411d72d8621ff62cced",
        "data/nfl2k5_relief_2026_b81u/jersey_56b26f56d393a711.png": "b53c136190494d85ddacbb38287bbc6521a08b0bfd15ec7326f1024b1fa3e0b2",
        "data/nfl2k5_relief_2026_b81u/jersey_594c65f4a3b7cce3.png": "1c4b7fb485948fe067f00543627e04cb906c5b084fb96a071a5dcfc787282aca",
        "data/nfl2k5_relief_2026_b81u/jersey_5b38ed2ffbee73b2.png": "1c575bd7faa68f8605346fd908dc42f311e7a7452181c1ef0e0188aebcb39072",
        "data/nfl2k5_relief_2026_b81u/jersey_5e48e191aea80550.png": "b4737607b7e543e476fa79c1113463a83af2e8f016030ab980f4ee35ee71409d",
        "data/nfl2k5_relief_2026_b81u/jersey_6a4aee5601cff50c.png": "adadefd3126c107458e3c9859e03eeb7791ee3cfee64fa6ed324bcfa9d69569b",
        "data/nfl2k5_relief_2026_b81u/jersey_6d0cdd7cec29664f.png": "e6c6659617d28f0b0fd8c93c29eabbcbace996b3752cbdab3b634250e59a473f",
        "data/nfl2k5_relief_2026_b81u/jersey_71200c5c85c8dac5.png": "086be913a2687d685d28233c93a6a834a801f2a9a90c8e2c11d12264df331098",
        "data/nfl2k5_relief_2026_b81u/jersey_7b41ddd869297400.png": "a760fec25172752548bce8e802b3b47d51f198fbb0ff9a697abc94fbd7464ac3",
        "data/nfl2k5_relief_2026_b81u/jersey_7dac4c8f52308717.png": "9f7ff021d258c1f5c226c2e30f68060d19f2d6f610b8366741283426ded3c50c",
        "data/nfl2k5_relief_2026_b81u/jersey_858f6896600d2f0b.png": "4a1d3c876358f1b311238bcf55f46c9620816f37ebfa4d20364bbdc9734b05e5",
        "data/nfl2k5_relief_2026_b81u/jersey_88cc1952947faaa7.png": "1c0adb06c2169f20583532bab12681aab431b77dd0581830345be67fd7e87414",
        "data/nfl2k5_relief_2026_b81u/jersey_8b222bbd9dc9783d.png": "e53a9bcf4a3acf363bfeeffe4c1345aaa5b521da31e81f55f548cd071ce52c27",
        "data/nfl2k5_relief_2026_b81u/jersey_8c564671b7b541b8.png": "7c1dd45aa94b4fde006a06d9b082242cc10aaa28b3af522e694dd1248184ae61",
        "data/nfl2k5_relief_2026_b81u/jersey_8d553998cf5f8e57.png": "f299fda2657be8def15a0eeab84b45d18c369754e771293840d7f53327ba294e",
        "data/nfl2k5_relief_2026_b81u/jersey_92d27871d7a6867f.png": "ec83d1bd95dcdd1fe22d85de030d7e9283b0b15fbc076672473ef3be2e7e7513",
        "data/nfl2k5_relief_2026_b81u/jersey_9dcaf7ebd3674e85.png": "95318cf2429790141183eb45e63a6147b1cbf5347a1e2a312bb4571bd0f9c203",
        "data/nfl2k5_relief_2026_b81u/jersey_a332940513b9691a.png": "be4766802bff60b2bbae7735a54d5c4fa3348707d29a9c6d2942b99e0a84e702",
        "data/nfl2k5_relief_2026_b81u/jersey_af59448ec91c9f16.png": "35dc1a939225bdb5690c12eb986e5f894eac481b6229b43c1b43ca20750c4768",
        "data/nfl2k5_relief_2026_b81u/jersey_b02670b9359e56e2.png": "7995ac3e08c65ee8089786c69268f690517d42902693637e3a13fcd8944da52d",
        "data/nfl2k5_relief_2026_b81u/jersey_b154879c850ece81.png": "8bccbbf0af99e9f51c1064ba5b3df256798f672adb8244250d51e3b5448ba49f",
        "data/nfl2k5_relief_2026_b81u/jersey_b3b835b3b6b37e88.png": "95563673e21586f0df5066dbbaea2fe4a0b78b1ba5035593a28153dede69ffe5",
        "data/nfl2k5_relief_2026_b81u/jersey_b9a0b54d2b8eedfb.png": "70a08bffab19669f7be88030aa2cfb6085c0d6c1d96b11090b3f2730e912505e",
        "data/nfl2k5_relief_2026_b81u/jersey_bf95f005f2aae3fa.png": "ec93099d2ac9918237b7b31cd500586dea6baabaa1c440746aac6a4d5bb73d78",
        "data/nfl2k5_relief_2026_b81u/jersey_c080279fb66c2095.png": "878af510dc3fa3637c9d01a30a2f3ccc3a7227bbaaee34e8bc0ce88076efa32c",
        "data/nfl2k5_relief_2026_b81u/jersey_c08af40747c8c390.png": "98d4a4c199d77011fd69dc2f09b51332209bd456534a4404db5ab6065dc058d4",
        "data/nfl2k5_relief_2026_b81u/jersey_c14a4086aaecddc0.png": "47ded3ee3b31d059f60a166d0e3b1df1cd24e6759bd58027eb35eed914c19c32",
        "data/nfl2k5_relief_2026_b81u/jersey_c5b48a2b739f255e.png": "9961edbfe85cafe81ada97eb1de6cd193f790687dcdcf2a91b40e8126eaa6f28",
        "data/nfl2k5_relief_2026_b81u/jersey_c7b03b0cb0be2e02.png": "6e7039395a291f390bc8635e28eaebd2f5bbcab7ebaaf238dd635557109abec3",
        "data/nfl2k5_relief_2026_b81u/jersey_ca8aaaffe1438cc0.png": "07045c04d428cf956665559e76beb9c93de5bdecc2fbcc51c30718f893d4c88c",
        "data/nfl2k5_relief_2026_b81u/jersey_cda2033cea659c2d.png": "5ddf74cf733b2a3dc6c171094997797ff5e0763c6f0614aa18dbba4f26b0e3ee",
        "data/nfl2k5_relief_2026_b81u/jersey_d6bd4fcd200880b9.png": "9aea6a2fd005871d7a3ccbd7bca1f8a434e6576f8482ec7fb35635a72c91c8bf",
        "data/nfl2k5_relief_2026_b81u/jersey_d7892f3ec43f37ae.png": "5c7bbe83e05c839b08acf114ef17d8aa1458e53da907973adda8ecbabebd3258",
        "data/nfl2k5_relief_2026_b81u/jersey_da9e396ab9e4aab2.png": "9b66f4fdb0e72ba66c9ee6d8fa2a744fd8d1b6d0bed85b7409e48ac5ced7e2ad",
        "data/nfl2k5_relief_2026_b81u/jersey_dabc0ecf69e73826.png": "902046f7975b9bebcaff78ba0b77059c91b36cec27c41f7a0430a674689fa1ed",
        "data/nfl2k5_relief_2026_b81u/jersey_df00cf5771c47901.png": "33f3d263e9305eadcc18cabc567e0e7fc7d66fb5dcbfa2bdb87267ebe5ef13d2",
        "data/nfl2k5_relief_2026_b81u/jersey_ee4c9c816a41df4e.png": "8db3b1fd5d457138d5110d8f57d1ff24321a1c11a6783e70762c44a850774b32",
        "data/nfl2k5_relief_2026_b81u/pants_1411994e5bb854ab.png": "4edc24bad262bcc187f52aff21b6e293734396ce7532652e462977857bb3d286",
        "data/nfl2k5_relief_2026_b81u/pants_1555626dd3db073a.png": "14f903d96d3536f5fa261972f771ec1160d79cf01d4e3f1c61a58b41c43519ac",
        "data/nfl2k5_relief_2026_b81u/pants_178fc03d1e379755.png": "d6cf2577a89ffede5c0ef93bcd569c18987bcbf26db0bd2ccc0a9577694e7db4",
        "data/nfl2k5_relief_2026_b81u/pants_1ef2c1a114131279.png": "898f5a24c0ca1bb58741c5163bcdf1769ae6a79736a957e056313dd7919cc4b6",
        "data/nfl2k5_relief_2026_b81u/pants_2dcb91c3595d2845.png": "e26ba83403bdbd76cdc929bfa4d04005b6a391ab921ecaa563824d0ef5085128",
        "data/nfl2k5_relief_2026_b81u/pants_30e2233a0551b7c9.png": "8f140260a106ca8e8f4b15178610f7b631e9283d773581d060b68e77164df0e1",
        "data/nfl2k5_relief_2026_b81u/pants_322f9f8e9370e3fe.png": "361b2876826eeb2c7d28aefa9ec1acd38dd9908cf0efa048847c2b3a409efe00",
        "data/nfl2k5_relief_2026_b81u/pants_3cdf334575f2f3e4.png": "9f43da6d77dd86674b4d2691636f995a58aa8592b35e2a491d78583e18e6d5d0",
        "data/nfl2k5_relief_2026_b81u/pants_4b7536c685a24068.png": "bb074af332d5097b9c0161a908ccc3246cd4c3f38544f37b66ebbc6dea35f787",
        "data/nfl2k5_relief_2026_b81u/pants_4ba635e1366c75e3.png": "02471ff26e88ec3b6b53fd231808a5cf32a1c7a146852243548eac5666b8b104",
        "data/nfl2k5_relief_2026_b81u/pants_4cd526126a2c14be.png": "ac76ba8a7a68f677a92fd4e279a804faef897116a59b90eee10bc2b36f75c21d",
        "data/nfl2k5_relief_2026_b81u/pants_6000ee94ca2bbeea.png": "b410cfb8e520db1b9ff931e304592b1f549c9e120f3378b3ca88007199058c67",
        "data/nfl2k5_relief_2026_b81u/pants_6de22667d7875b69.png": "14d9ad6e3562569a9e4301b61aaf963a969aaf54b17385cde1f42a3093f13f94",
        "data/nfl2k5_relief_2026_b81u/pants_75847d3c3f0471b6.png": "a439456941fc4fa9e6149561d91da2bd4ebfafc04865c8e57ae188c0cdd8679e",
        "data/nfl2k5_relief_2026_b81u/pants_7d969eeb03d6ff88.png": "ad61cf9b090dfcf55a38a3ea3183e1273d297ccba94292111c5c13dd5b9bf03a",
        "data/nfl2k5_relief_2026_b81u/pants_8daa16090c56086a.png": "a0632bcc9d71a5dab06955ac87f2f84e98c2842b304648eeb33b77d7f794490c",
        "data/nfl2k5_relief_2026_b81u/pants_8e504d76ee1e5bc8.png": "57c8e518fb5a1e275771000920b41d45ff76ed3ba979818263afb2f5e7a0e5fe",
        "data/nfl2k5_relief_2026_b81u/pants_9ab60e414e773e37.png": "1e39171df921f20abd69b92bd7ad6b73aa0eb1eff9456dc2d466381df8d7b8b5",
        "data/nfl2k5_relief_2026_b81u/pants_b2e21f26231984e8.png": "63cf6bfa7295966cb032e24cf2570bcaf7d32df8236e331705dc810e87ccb76d",
        "data/nfl2k5_relief_2026_b81u/pants_b5aeecfdf31c47aa.png": "0eca9baa66d6126f8afbad78ea414d5f9bdc060201a0f0b547118d06e5c6acaf",
        "data/nfl2k5_relief_2026_b81u/pants_c3d724c12f92c711.png": "bb5070622c73a161eb03f6e61e3eb55708c73589c5b945b5c93f613963f5612c",
        "data/nfl2k5_relief_2026_b81u/pants_c9af6728914a8540.png": "108568b5e45ae068b78ffd78f6fa2efbfd3177d2cf16178a5a943fd804cbad91",
        "data/nfl2k5_relief_2026_b81u/pants_cf6f939940d9ea82.png": "42577622dc0a9ac719feef112d87e8f570112fe121a09dc46dac6ae72b3ed0aa",
        "data/nfl2k5_relief_2026_b81u/pants_d0ac9f3e4c4460d1.png": "fbe19ae66ad2200871bd3542ba5a486d39051690f85da28993ff300243c43061",
        "data/nfl2k5_relief_2026_b81u/pants_d5af3eb466a3449c.png": "86f3f7f88c38cd5f81661125b7df988a9bc77ed8c16912bdcd40e91d584fa3f7",
        "data/nfl2k5_relief_2026_b81u/pants_e53d20841b96af46.png": "ca314ad7679a9facd251c47dc16d249fafb1475820f80d96318987ac75aa8012",
        "data/nfl2k5_relief_2026_b81u/pants_e5ee9c2b46eb8b5f.png": "b87a79f444aa8f72682f5c064d15f9ef498feb7faf546c4a09ed128d89e7adf4",
        "data/nfl2k5_relief_2026_b81u/pants_e99b20458c7d11c1.png": "58e145d937021a174139fca407be147be0321786529abd0f617d296e945de6db",
        "data/nfl2k5_relief_2026_b81u/pants_edbd8e96194309ff.png": "1cac0f863bc703b46553157ee05a76d94d03da0cada27f345bb80a5c170f801d",
        "data/nfl2k5_relief_2026_b81u/pants_ee4e23ee718e55b2.png": "82be4befd5611d799c2910f4c883149ab849ee7f2cbfe9c53d056ad46170cbaf",
        "data/nfl2k5_relief_2026_b81u/pants_f13e4152edb77a81.png": "01ec9cbfe6a44063739ed5195ad20d266f6c749e6f2a68c182a0fcefebd6b9e2",
        "data/nfl2k5_relief_2026_b81u/pants_f7c5c027a600889c.png": "0c03f1c01e24c185b151e8640d25ac7e6dd0b22233e006e81ef2f4b34fce9972",
        "data/nfl2k5_relief_2026_b81u/pants_fc27aaf9d3d32732.png": "d88f83bc34e39bf68fd7c1cee098a47b1da28f29bbe6a71e69cea0cc1131f6b5",
        "data/nfl2k5_relief_2026_b81u/pants_fd2661399a5a3975.png": "3da5c7fe008508fdf14075acf716eb001acf0669be3dd622659d289dd8eeba76",
        "data/nfl2k5_relief_2026_b81u/sleeve_0374b17fa6b479b5.png": "ce0a86ddd2e2f385996001b90b9d8ec8c2083dd81db7eeb12c43df9d503d7794",
        "data/nfl2k5_relief_2026_b81u/sleeve_06b001fe812417ec.png": "4982979d5061a6dd9665ba5f446a276a1cc4972f955a09f3edea6373f776a30b",
        "data/nfl2k5_relief_2026_b81u/sleeve_0e6d36cef11d7159.png": "b506e5ab7bd9245f1c55e2b694d731b0799aa31ff68a998a29af984c8b103220",
        "data/nfl2k5_relief_2026_b81u/sleeve_15588b6385bc81ae.png": "71b9833c7578039d2eea3ad469975424d49e486a5f1085880842dc8a137474dd",
        "data/nfl2k5_relief_2026_b81u/sleeve_1df3946b035dda95.png": "e2d8675428a81af6a08ca855780eac7c762dcb310984d7f2b79353db608eb610",
        "data/nfl2k5_relief_2026_b81u/sleeve_200d8e8367a0146f.png": "e53ec4546ec9ccaa8cb6c41bcd65fdedb756d8788b4b3d2bf80b25ab3dbfd194",
        "data/nfl2k5_relief_2026_b81u/sleeve_22c90837bcadc014.png": "ead529284e3e8d201df63ee9a90350da09ca9c874cf7cdc12eb0491f733b4a58",
        "data/nfl2k5_relief_2026_b81u/sleeve_29b7fd4cf3620e37.png": "73a6ba72452973d72c30fec38791d2df7e0b1a059262d8c295eb09d586210fb3",
        "data/nfl2k5_relief_2026_b81u/sleeve_2aec78fbfeb2c42c.png": "12ba8aefb7c79278ad632e70fc74f73965bf8e1e73bf14fdd005d2a55e41bae2",
        "data/nfl2k5_relief_2026_b81u/sleeve_2c78421966796bf3.png": "1d741e9397b7055444ec629f1b173dbfc9915684449a85917c8e83446dec4b17",
        "data/nfl2k5_relief_2026_b81u/sleeve_2e2bdfcd2b9fa4e0.png": "a0544b7f86f1136312384b3ca247d4221b3e46a390d5067bc2a3734ab5aee86b",
        "data/nfl2k5_relief_2026_b81u/sleeve_328542b5fa0732e4.png": "014ad1d8d1f461edbfbaef8cae1eeb9f230b9b864976c5d2d581b4254773cb43",
        "data/nfl2k5_relief_2026_b81u/sleeve_365f9e8b34144293.png": "5747dad6a339d46b4f2e5e3d7cb4e8f751ef87a53c58cd27f64dc7d8873b5500",
        "data/nfl2k5_relief_2026_b81u/sleeve_429a6a56bf7d3df0.png": "9bbef24ef8fec5d1e0ccebc4581e9e0780dfaf6d50d2212644779270adfbd0fe",
        "data/nfl2k5_relief_2026_b81u/sleeve_4bfa3798950163ae.png": "c1e02bfe5b6c03038f4bc1e7c2f3f7da659bd1c5cbfcdf4b3bc0b2b607b1f06c",
        "data/nfl2k5_relief_2026_b81u/sleeve_53384b6d9a5b69ab.png": "56bbbfd1042409c843751f3844b7f717578133f3949c4d582860b5232b44e151",
        "data/nfl2k5_relief_2026_b81u/sleeve_5382dc400af82759.png": "b85429cdb63a0fd9298f1bca77f3d619d53e39565d9b4ff3ed366d93548a42f2",
        "data/nfl2k5_relief_2026_b81u/sleeve_62d4b9fa3ccf148d.png": "de3d0a63f2c5ec032db6d241e01bcd0209a5e0821c29e7c530749c5959000d3a",
        "data/nfl2k5_relief_2026_b81u/sleeve_6517468adcd14d22.png": "3414e36a8e53dda7e715212568fb63469c55d3e9b9faf3f3c1c21bf1acfa746b",
        "data/nfl2k5_relief_2026_b81u/sleeve_6e7effa6c8b39225.png": "ceff763ce695f90b3cd11944be4ce533a0f28e438195099be952fb70ccb7ebcd",
        "data/nfl2k5_relief_2026_b81u/sleeve_74c7c58def38dff9.png": "7fe1c2efba015bef4d387646d54557de7f0d561492b9b34f7b0dfc7fc59bb4e3",
        "data/nfl2k5_relief_2026_b81u/sleeve_74d9657986425b1c.png": "f6d9bc1a2b98da2fca1872b40281c2f8426d01188d243054df77b0131f048c21",
        "data/nfl2k5_relief_2026_b81u/sleeve_7b6b08c8e6e3c055.png": "b27da50b47561df98044a332304bf263b58afd94b86da0765d785a5ef28a087b",
        "data/nfl2k5_relief_2026_b81u/sleeve_7f1b32680917c24d.png": "56854a284495a4a3143baf3efddd794cf9d5f05a5262fcdeabf1dd9d8b20ae4e",
        "data/nfl2k5_relief_2026_b81u/sleeve_7f83136b57c7abe7.png": "cbfcaca4823478ea8656a977d892e5034911b73152e53888e88147303c6993f4",
        "data/nfl2k5_relief_2026_b81u/sleeve_80e4c41a1801acc8.png": "3c1229f4727f1d442f24ce45a0f2cb87f70030e37183a171affb8332f1aa2c72",
        "data/nfl2k5_relief_2026_b81u/sleeve_822277a56abc893d.png": "63867c1c3f9cec3dff0a077a18ddc49a8d2906c321e08b5e79ca2f2651f358dd",
        "data/nfl2k5_relief_2026_b81u/sleeve_8aa068792cbdc938.png": "bed3acfc165e1177fd008986f7d3354c03e034ab6810bbf9e6432fc9499f8b22",
        "data/nfl2k5_relief_2026_b81u/sleeve_8b7e97f46cb08dea.png": "2750f75feb6697f5a5fdf6f0cb1204d13b9cc3710d8d1c6782d3a1dc775c9377",
        "data/nfl2k5_relief_2026_b81u/sleeve_98a9dede00e9ed4c.png": "50979e8f30eb36228eb8dc2405723372a8dd319cd957d2b73d7f47ebbcdbd0d4",
        "data/nfl2k5_relief_2026_b81u/sleeve_9bd420e7c6d65afe.png": "9e85a454d43242c24589f63530c9964328b9d16a6ca0f9f5ed92a374a431e2ff",
        "data/nfl2k5_relief_2026_b81u/sleeve_9e9c776715b753fc.png": "82250273f2fe30b1a37d744cc904b7a1cef7e9dbbe33643568076243aae4e038",
        "data/nfl2k5_relief_2026_b81u/sleeve_9f592450f5eb6bce.png": "40238067245141fb1573c546704d6f64669f2e87cb85ff039fce8494e1f66cb6",
        "data/nfl2k5_relief_2026_b81u/sleeve_b120292b43434f44.png": "13bece19827a67fd9af08292bd8b08ad71d0222363523ab91449788de55f2e57",
        "data/nfl2k5_relief_2026_b81u/sleeve_b2c8073364d2aecc.png": "88ce801ee83b4e2c70ae55b8c090903250a7b241c15f275aca7f96605b3fb2ca",
        "data/nfl2k5_relief_2026_b81u/sleeve_b6ec2037734e17b9.png": "2f9986c9b7ad3e555665872b513b963d84bbf06197ac984f585c67883b0a6486",
        "data/nfl2k5_relief_2026_b81u/sleeve_b6ed000ce8e2ff15.png": "6d2fd67c617a58c03c33662f889fe897fae1ca7d47b31f4c422cb94f0aa5b704",
        "data/nfl2k5_relief_2026_b81u/sleeve_ba2fee4a8e704c12.png": "199eef4bd0742da40a6b327f702f1f79742983cdc9bda63ace359f028ea7dd65",
        "data/nfl2k5_relief_2026_b81u/sleeve_c1b6f676977ae3ac.png": "8d2d89ba13f9f81361476028b0c9cfd4bc93af86a1358cb1bb881728c1678ed5",
        "data/nfl2k5_relief_2026_b81u/sleeve_d490ad9edd64e09a.png": "22785bbe474caa6d02f3625234fa99f287619872a1fdb11e76a6c38269ddab35",
        "data/nfl2k5_relief_2026_b81u/sleeve_d9b6713e78834c46.png": "5328adc70700200e01aec715ca20e590fd366a5b26f14257891a8e6bc6f453a4",
        "data/nfl2k5_relief_2026_b81u/sleeve_dbeb4d4c33395d88.png": "3f0f3d35518ce2c38d94853ae6d684d0f815e4867c8d26c4af92460e052859e2",
        "data/nfl2k5_relief_2026_b81u/sleeve_fe7ac4493adbb86b.png": "2610141f77841fd82db42b850072f47ce4df7c8790ad3656be88c0b07f34a92e",
        "data/nfl2k5_relief_2026_e.json": "d5e453bb2b8f089250d480b6b9344c97ddda9d6cf191e27f217ec3be2f4be41a",
        "data/nfl2k5_relief_2026_e/difference_jersey.png": "96bb4859bce6aee92deadc3253db251214f31820b1e976eae9827631c96bddd8",
        "data/nfl2k5_relief_2026_e/difference_sleeve.png": "a8c024f693db2b0ec86ff37a7bda758e8e1e1967bda99a0808fe149fd99ab8f4",
        "data/nfl2k5_relief_2026_e/jersey_050652490f0b4da4.png": "d5258e5d5e0aa7a9293b87b1324fec65a326f526eee5a8b142199cfad4d0bf90",
        "data/nfl2k5_relief_2026_e/jersey_06adb9078d591cab.png": "dab9ae7f98084ddb511860117fc4c53e47a0c6da97d20912148b4b38662c0f42",
        "data/nfl2k5_relief_2026_e/jersey_074fee13613a1241.png": "96a0ce0e9a0390d0b1baffcd7b43c89c05d6047e7076864c47ab55e8c259ec8e",
        "data/nfl2k5_relief_2026_e/jersey_07881de6dec4d116.png": "823dbf4aec94f58a5fc2e152068fd47236c373d4cfe636b93d8a51a064cfd2e1",
        "data/nfl2k5_relief_2026_e/jersey_1315d78bca52de69.png": "bc4e55e2df1b1e7517a4813be67279ec75a53b969a374c5975ec65ad6ddd0eff",
        "data/nfl2k5_relief_2026_e/jersey_16344b582d1abef1.png": "58b61d8e7b1a288ebd91ed2cbc7d388c71886c06c0d2fd2407f8bc745596a0d4",
        "data/nfl2k5_relief_2026_e/jersey_181f0a1cf5b6b04c.png": "8ed9c1044801c3855c79b50dcb73a5689e8cba11e03aff5926ad25f058eff887",
        "data/nfl2k5_relief_2026_e/jersey_18320441bf711371.png": "83027d75f8eb1ce5cedaa1cd7252b589b685a729a9d685571de18f1fc1c715e5",
        "data/nfl2k5_relief_2026_e/jersey_1a60c9c4e4e3aefb.png": "31bb36e968a16a7191f4183a49bd58063d1f55650be80086244be6945337893e",
        "data/nfl2k5_relief_2026_e/jersey_28711357a1bc8884.png": "335c1b26ff04682fffbfba860768d5473af388242c16242db6d28efbd523ad8f",
        "data/nfl2k5_relief_2026_e/jersey_2a082a9dbc13b052.png": "264c2f21aae0ff713e6b924ab6aac6ce8186cf5d9c69d5e47b9884cbdeadb86f",
        "data/nfl2k5_relief_2026_e/jersey_2b89de67a345c987.png": "6b650c5298ad7967a72090db08752c6b7c00244b1172d9c52630fe3dd43b377a",
        "data/nfl2k5_relief_2026_e/jersey_30ba50a3e7c86310.png": "b69ded180c266ace1331ef9e06f393e443d07af874500702b8bea1489338c747",
        "data/nfl2k5_relief_2026_e/jersey_32447fafffa85286.png": "2fed27a6af9747b162d6baa1bfeccf01e1e6adb0d6a6c27985e7023dc92b429b",
        "data/nfl2k5_relief_2026_e/jersey_3430831a16d670b5.png": "92678fd51085a9efcbab11873dd4feed7966fdaaf031a5882c565afa89ae68f6",
        "data/nfl2k5_relief_2026_e/jersey_3570b6edc52a70aa.png": "7f659e85f30ca30946e6f0fba1f2c65f9dbc7384d281e9d701d3e4a8020d9e0f",
        "data/nfl2k5_relief_2026_e/jersey_36209d279a8b0179.png": "dccbfc19c9c737ac99dac9614366395024edb24a86947354fe76f07bf3ad1916",
        "data/nfl2k5_relief_2026_e/jersey_3ddb22ac8c076913.png": "78bd7b312f188b9990eda938361ca56ee48b987ed3bab34c8a051132100a4278",
        "data/nfl2k5_relief_2026_e/jersey_3e1974d99d35244b.png": "c5f0aaac0e00e75fd50a6911f8ebe691e5a10c24c588fd7baf2453b65291df1b",
        "data/nfl2k5_relief_2026_e/jersey_44ac8c45efe11886.png": "e78324cc4d39d98a3923c5e04dc2a25ed781ded983b7d28d77431dfd5b9c51ea",
        "data/nfl2k5_relief_2026_e/jersey_45d14ecd3439537e.png": "47bf248802412bcf2f93d28570ac5d597851c1bf09218c71d39ffeb63ee819a4",
        "data/nfl2k5_relief_2026_e/jersey_484ae6c5d643595e.png": "99bed6b6ab03decef5a142c599ea4684e70a66a0dc543fb6cdfeb95aa7cab4ed",
        "data/nfl2k5_relief_2026_e/jersey_4a76978f37be4fdf.png": "119c44202824fc34b7791f47df8dbf78e1f4e8d9fccad10343e262fb85b86c26",
        "data/nfl2k5_relief_2026_e/jersey_505f8227337b56f9.png": "11469c83085bca88c0b7d3e066f9bfca6fd529c15d4136e4125a1f3de98b96c3",
        "data/nfl2k5_relief_2026_e/jersey_5f3c01e7e3b1b2b3.png": "01980ef7269a20a53df0517fe19597df6d281184eb9401bb3cc07c992695533a",
        "data/nfl2k5_relief_2026_e/jersey_60c0650d55e929c5.png": "2bb6dac71235f66904675a09abac207917e273a6c1f9fae04fec71a35753184c",
        "data/nfl2k5_relief_2026_e/jersey_809d22216dfce963.png": "abb4cddb902d458fbf603186ee8296333fe814854e44dec70c072186535d32d6",
        "data/nfl2k5_relief_2026_e/jersey_82d094a95cec2adf.png": "e5b462ac1e38961ae38811982a966584e7c4efca8187e11cf0aeecaa5f4facc6",
        "data/nfl2k5_relief_2026_e/jersey_909c4410880805d0.png": "1beac74fc138e8f314fb2f9a4c21042a3bfa942e42e239a100eabaa46acbe898",
        "data/nfl2k5_relief_2026_e/jersey_92b8410399514422.png": "f8f2aa1cf84a2b32de1f830ef7c9ffc3b7e6cbe011793e4b68e24b57a76795fd",
        "data/nfl2k5_relief_2026_e/jersey_95bf51f48e95351e.png": "f682b7efabcdc0c86d5f9a85f0a39b2ad4d9bcc24f3593d599cfbed025fbd5cc",
        "data/nfl2k5_relief_2026_e/jersey_96004107f2bf3b54.png": "5e84ffc20cf359e563948361ee9240cf79391b7ecbb17e892e36d776512fcc7c",
        "data/nfl2k5_relief_2026_e/jersey_97e38d16d39041a9.png": "0ac9f527595f2e1ed3f38911b57de3fe04719b2c1419f67934d7c96dfd48e5c7",
        "data/nfl2k5_relief_2026_e/jersey_9bf21a9bdd47195b.png": "06d785e14b4fc6089e498a40651c1cfc72c2bcecf99de9eee19a1711b8aa1664",
        "data/nfl2k5_relief_2026_e/jersey_9eb869385488db56.png": "89faec0fb3f4959c2350b9da517587c436c041270155ad3a2a36173ed3b224bb",
        "data/nfl2k5_relief_2026_e/jersey_9fd248052cd3f998.png": "095ea7178f907b2c66e53fb10d0e0d1f34b15d08b7649b2dabb609c348450a18",
        "data/nfl2k5_relief_2026_e/jersey_a52c8412c096e163.png": "2660688837c608fc644abc002479d11553697caa412368961a07c9f6bc00fd56",
        "data/nfl2k5_relief_2026_e/jersey_a56236a491eb603b.png": "371b0027568b8fa0f4dd4e4c74cfbb331d1348729c856fd16801d9b95e5b45aa",
        "data/nfl2k5_relief_2026_e/jersey_a609f6ad53c5e44b.png": "ee3ee962868dba4df9f1c045a5f89348f797bc28a376a3783f497408d5ac4f0b",
        "data/nfl2k5_relief_2026_e/jersey_bc9b48c55ab5bf15.png": "a01eb07e8b2b80b167f6b865f7a18a31e29caecfaf47e00c9015d2fd376ce33e",
        "data/nfl2k5_relief_2026_e/jersey_c3b2cbec1a8f47a7.png": "a736d38e48c19adbfb1f09211e8d3b8c94d44a2dc4a8167270a2f543e8e580c4",
        "data/nfl2k5_relief_2026_e/jersey_c3e700c1ad9249d0.png": "c93fe3f52069c63bced805bd5923cb16d8c29b3f3988f60b6dd4ab3fabe39c49",
        "data/nfl2k5_relief_2026_e/jersey_cf7136b386e495fd.png": "f7fbd817f13ee206b4abdc80d08e3cae2c54f6f64413884bce1480048521451f",
        "data/nfl2k5_relief_2026_e/jersey_d07dd8607856ce4f.png": "71e50e47ff802b22aa7614b963870761fa7a5c54e6923939435b008bed22b437",
        "data/nfl2k5_relief_2026_e/jersey_d4ddfa793a90cb84.png": "289e7fcdf0e7216e2103480573e10d0a0642c2915bf7fb665298039c952f7f83",
        "data/nfl2k5_relief_2026_e/jersey_d74c0316fd686fdf.png": "a5d9d495acdcf259859b665b945d87e5648a8765906f1b6b6ae717f6a5f48dab",
        "data/nfl2k5_relief_2026_e/jersey_d9d625d916bcbe31.png": "de666f51316b7d94b7ad1184831adce072f14b023284fd62dca4bc58a88ae5a5",
        "data/nfl2k5_relief_2026_e/jersey_da4e1733eef94d87.png": "fb6630efcdc64d7aaebe0f32efd19fd06cd06cb7a90be302394766570267d98a",
        "data/nfl2k5_relief_2026_e/jersey_dcb922fcc8e8f324.png": "7e9f94889ee2b969751e2b31dcfcb3ea871170357d209c5338dfcae5653db093",
        "data/nfl2k5_relief_2026_e/jersey_eb9b1f117209a109.png": "928c6c780297321432f5b780449d90dc3b1c06238b56d8695857914df0141ae0",
        "data/nfl2k5_relief_2026_e/jersey_ed3d27ea6a182c26.png": "ffd266b33c8a65b18882fc7df9065ae7939cc82b8ac7794043d9f9ebb41a9986",
        "data/nfl2k5_relief_2026_e/jersey_f8dde6579f9f4d9c.png": "36d4c934002ae1f5e49421cdadfd8f667dcb8a23fd9429d2678b22748239f365",
        "data/nfl2k5_relief_2026_e/jersey_fe1078a8bfeec3fe.png": "1cd32f2cf444d8a96c766d6a4bac110f3a528ef4d7eb28f712f493b882685879",
        "data/nfl2k5_relief_2026_e/pants_1411994e5bb854ab.png": "4edc24bad262bcc187f52aff21b6e293734396ce7532652e462977857bb3d286",
        "data/nfl2k5_relief_2026_e/pants_1555626dd3db073a.png": "14f903d96d3536f5fa261972f771ec1160d79cf01d4e3f1c61a58b41c43519ac",
        "data/nfl2k5_relief_2026_e/pants_178fc03d1e379755.png": "d6cf2577a89ffede5c0ef93bcd569c18987bcbf26db0bd2ccc0a9577694e7db4",
        "data/nfl2k5_relief_2026_e/pants_1ef2c1a114131279.png": "898f5a24c0ca1bb58741c5163bcdf1769ae6a79736a957e056313dd7919cc4b6",
        "data/nfl2k5_relief_2026_e/pants_2dcb91c3595d2845.png": "e26ba83403bdbd76cdc929bfa4d04005b6a391ab921ecaa563824d0ef5085128",
        "data/nfl2k5_relief_2026_e/pants_30e2233a0551b7c9.png": "8f140260a106ca8e8f4b15178610f7b631e9283d773581d060b68e77164df0e1",
        "data/nfl2k5_relief_2026_e/pants_322f9f8e9370e3fe.png": "361b2876826eeb2c7d28aefa9ec1acd38dd9908cf0efa048847c2b3a409efe00",
        "data/nfl2k5_relief_2026_e/pants_3cdf334575f2f3e4.png": "9f43da6d77dd86674b4d2691636f995a58aa8592b35e2a491d78583e18e6d5d0",
        "data/nfl2k5_relief_2026_e/pants_4b7536c685a24068.png": "bb074af332d5097b9c0161a908ccc3246cd4c3f38544f37b66ebbc6dea35f787",
        "data/nfl2k5_relief_2026_e/pants_4ba635e1366c75e3.png": "02471ff26e88ec3b6b53fd231808a5cf32a1c7a146852243548eac5666b8b104",
        "data/nfl2k5_relief_2026_e/pants_4cd526126a2c14be.png": "ac76ba8a7a68f677a92fd4e279a804faef897116a59b90eee10bc2b36f75c21d",
        "data/nfl2k5_relief_2026_e/pants_6000ee94ca2bbeea.png": "b410cfb8e520db1b9ff931e304592b1f549c9e120f3378b3ca88007199058c67",
        "data/nfl2k5_relief_2026_e/pants_6de22667d7875b69.png": "14d9ad6e3562569a9e4301b61aaf963a969aaf54b17385cde1f42a3093f13f94",
        "data/nfl2k5_relief_2026_e/pants_75847d3c3f0471b6.png": "a439456941fc4fa9e6149561d91da2bd4ebfafc04865c8e57ae188c0cdd8679e",
        "data/nfl2k5_relief_2026_e/pants_7d969eeb03d6ff88.png": "ad61cf9b090dfcf55a38a3ea3183e1273d297ccba94292111c5c13dd5b9bf03a",
        "data/nfl2k5_relief_2026_e/pants_8daa16090c56086a.png": "a0632bcc9d71a5dab06955ac87f2f84e98c2842b304648eeb33b77d7f794490c",
        "data/nfl2k5_relief_2026_e/pants_8e504d76ee1e5bc8.png": "57c8e518fb5a1e275771000920b41d45ff76ed3ba979818263afb2f5e7a0e5fe",
        "data/nfl2k5_relief_2026_e/pants_9ab60e414e773e37.png": "1e39171df921f20abd69b92bd7ad6b73aa0eb1eff9456dc2d466381df8d7b8b5",
        "data/nfl2k5_relief_2026_e/pants_b2e21f26231984e8.png": "63cf6bfa7295966cb032e24cf2570bcaf7d32df8236e331705dc810e87ccb76d",
        "data/nfl2k5_relief_2026_e/pants_b5aeecfdf31c47aa.png": "0eca9baa66d6126f8afbad78ea414d5f9bdc060201a0f0b547118d06e5c6acaf",
        "data/nfl2k5_relief_2026_e/pants_c3d724c12f92c711.png": "bb5070622c73a161eb03f6e61e3eb55708c73589c5b945b5c93f613963f5612c",
        "data/nfl2k5_relief_2026_e/pants_c9af6728914a8540.png": "108568b5e45ae068b78ffd78f6fa2efbfd3177d2cf16178a5a943fd804cbad91",
        "data/nfl2k5_relief_2026_e/pants_cf6f939940d9ea82.png": "42577622dc0a9ac719feef112d87e8f570112fe121a09dc46dac6ae72b3ed0aa",
        "data/nfl2k5_relief_2026_e/pants_d0ac9f3e4c4460d1.png": "fbe19ae66ad2200871bd3542ba5a486d39051690f85da28993ff300243c43061",
        "data/nfl2k5_relief_2026_e/pants_d5af3eb466a3449c.png": "86f3f7f88c38cd5f81661125b7df988a9bc77ed8c16912bdcd40e91d584fa3f7",
        "data/nfl2k5_relief_2026_e/pants_e53d20841b96af46.png": "ca314ad7679a9facd251c47dc16d249fafb1475820f80d96318987ac75aa8012",
        "data/nfl2k5_relief_2026_e/pants_e5ee9c2b46eb8b5f.png": "b87a79f444aa8f72682f5c064d15f9ef498feb7faf546c4a09ed128d89e7adf4",
        "data/nfl2k5_relief_2026_e/pants_e99b20458c7d11c1.png": "58e145d937021a174139fca407be147be0321786529abd0f617d296e945de6db",
        "data/nfl2k5_relief_2026_e/pants_edbd8e96194309ff.png": "1cac0f863bc703b46553157ee05a76d94d03da0cada27f345bb80a5c170f801d",
        "data/nfl2k5_relief_2026_e/pants_ee4e23ee718e55b2.png": "82be4befd5611d799c2910f4c883149ab849ee7f2cbfe9c53d056ad46170cbaf",
        "data/nfl2k5_relief_2026_e/pants_f13e4152edb77a81.png": "01ec9cbfe6a44063739ed5195ad20d266f6c749e6f2a68c182a0fcefebd6b9e2",
        "data/nfl2k5_relief_2026_e/pants_f7c5c027a600889c.png": "0c03f1c01e24c185b151e8640d25ac7e6dd0b22233e006e81ef2f4b34fce9972",
        "data/nfl2k5_relief_2026_e/pants_fc27aaf9d3d32732.png": "d88f83bc34e39bf68fd7c1cee098a47b1da28f29bbe6a71e69cea0cc1131f6b5",
        "data/nfl2k5_relief_2026_e/pants_fd2661399a5a3975.png": "3da5c7fe008508fdf14075acf716eb001acf0669be3dd622659d289dd8eeba76",
        "data/nfl2k5_relief_2026_e/sleeve_039cf2d847140f5c.png": "2b8dd71a2788c7d511bb4c4bc5ef8a89234e63397a7fa277eac7d9b1ace1325a",
        "data/nfl2k5_relief_2026_e/sleeve_0cc8a7425c704e7e.png": "abb6afaeedeee888fedc0c8a8b08f0422f9b49eede0a20eb6153cedba7cdc78f",
        "data/nfl2k5_relief_2026_e/sleeve_0fdfb7899c3d1b90.png": "779d18780f2fde787ca7a623485634a6b8e7ee5a1f85d5f85d03036660b8e17c",
        "data/nfl2k5_relief_2026_e/sleeve_102ed79c11f1ec48.png": "96bb24fa4e5a04ad5a98508b280071af46af7792e564a5679d5e244bd8012575",
        "data/nfl2k5_relief_2026_e/sleeve_1607ae9b451e0249.png": "80a84acd5415fe9b632bbf495186e0a4ab50a9fc8757b7afdce56bfbb61f284f",
        "data/nfl2k5_relief_2026_e/sleeve_1a1265da81ca465b.png": "4d5710798fd8b3bd2a4c619866ecb9657f147fb17371a68ccae9a12ad9920f0a",
        "data/nfl2k5_relief_2026_e/sleeve_1b417c300fbb4e75.png": "fcb090601066c136f1108794a7f9a413eb455ba7dd53ff75a44298b2e5d7f8eb",
        "data/nfl2k5_relief_2026_e/sleeve_1c3f3d0483cbcd09.png": "75c860d4ed6444aa53cd2fd357d79e9223f3551965c6aa6b805067e9b793f5fd",
        "data/nfl2k5_relief_2026_e/sleeve_1d2e9085f6aef89d.png": "4f001c5ac10c914fae15c39621413ef233de4365a8ad5053be8b74c6affdeeda",
        "data/nfl2k5_relief_2026_e/sleeve_1ec87ce6301da50b.png": "68112d12f91a77b9cb04cbdec516c8234bbc305ccc502c67098ffeb4d98f0e84",
        "data/nfl2k5_relief_2026_e/sleeve_1f32aa106106ebff.png": "4825de19ab1686e04c0251e85ebaab7ef6edd45e1ed0a7e06fcc48b3fae5dff2",
        "data/nfl2k5_relief_2026_e/sleeve_204338b961b3848a.png": "ae9db43f22ccc3200ae55f144363ce379d4eaafa324c5cbfe86ecb6f2016f026",
        "data/nfl2k5_relief_2026_e/sleeve_2866c437149d4508.png": "cba17a9c73526efd42c5fad5e8f69d125b9641a13325805f420d700afa324d41",
        "data/nfl2k5_relief_2026_e/sleeve_2977438bd6ccf27a.png": "225324b340116bbff4dacb5aed970e0ea8222dbd2d32c86ce46dbe0e406dc1e7",
        "data/nfl2k5_relief_2026_e/sleeve_352ac08eeff82860.png": "b911413ef20533171900f245906ee32de1e09d37e59cf4afe1e37d97191b5344",
        "data/nfl2k5_relief_2026_e/sleeve_36940f5c844209c9.png": "e9957e0bf7b961bb61e66f8149d1f90fadd5e77769bdbf805c457c42401cb977",
        "data/nfl2k5_relief_2026_e/sleeve_37ecaaac491bbd5e.png": "40aab79d247b49fb54b6600c90bb734b4a19e92c9ef60dcaf29993d6a56bb700",
        "data/nfl2k5_relief_2026_e/sleeve_41e029daa15a20ea.png": "1bc147c77c9e26db8fed788f920f9420e43ebbca88fff8a12d9efe463f958878",
        "data/nfl2k5_relief_2026_e/sleeve_44fcbdc7226979ba.png": "22ad896812c8ec830e17d4a315d296331ff5cee4dabfc34be68a2070975587bc",
        "data/nfl2k5_relief_2026_e/sleeve_4d3bf8fb7a5c99ae.png": "a30de9b90336c1e5483ff9cfb806b5b7acc5a0c71958f234faf4c6b9c9b5e1f9",
        "data/nfl2k5_relief_2026_e/sleeve_51ece677e74458e8.png": "93a757b4c642ec8ac254fe3bb0ee47627c161a01904fa9d1bd440b57cf5fa087",
        "data/nfl2k5_relief_2026_e/sleeve_5390677fc5dc91ac.png": "1e8f20e14524d0279cd633bfe69f783ac956a42c7ba307a977d23cf013a36ffa",
        "data/nfl2k5_relief_2026_e/sleeve_540e8d8dbf2245bf.png": "64b90325c0372a3525fd3df1030b2cc0a010256535c0771edd5e878a31056131",
        "data/nfl2k5_relief_2026_e/sleeve_63d25734d5b18492.png": "09e5e1d408aa3d235fbc3660ad1425dad16a61835a3b0439a6cc384269ee9448",
        "data/nfl2k5_relief_2026_e/sleeve_6889e8ea087d9b5c.png": "8eca80dac5df37218a6bee574aaa00ba04c25be0c637502cd4b3ba00f12d8925",
        "data/nfl2k5_relief_2026_e/sleeve_7bf2a63f31672ca9.png": "11327f0569a60b0775903a2cbc76d7a04e303d484abcd65515b5fca5f012e781",
        "data/nfl2k5_relief_2026_e/sleeve_825046abf92a2dcd.png": "5a50cc66fdc96bd1cd5495292e439af520bced6e83a67b6fb35032899536023e",
        "data/nfl2k5_relief_2026_e/sleeve_92301c590841e73a.png": "365ecdcc163a8e6f997be477e99bab6343c85e132e3ae9e62fb7112894664220",
        "data/nfl2k5_relief_2026_e/sleeve_a0bc3d97c8f098eb.png": "f020f84eb1c5bda139db036bdf86453a29a7dc6d40cff26d5f822dff55f61faf",
        "data/nfl2k5_relief_2026_e/sleeve_a80fcaa2b14ba27a.png": "0ab246125ca02800af7697d04deb6dab62837c7222123cef7ded3b79c67c1a74",
        "data/nfl2k5_relief_2026_e/sleeve_aa46efe840a35584.png": "4edac6ac351746bc8ce8c5744187b996e54473791c73bda90db4bc0d650e4720",
        "data/nfl2k5_relief_2026_e/sleeve_add6691999a282a8.png": "f9b7ed24189567a114f656ec994894d1d2c083a02d01aa7352b9b3e2bb067ad4",
        "data/nfl2k5_relief_2026_e/sleeve_b3fcb27cdc1eceaf.png": "c6c8ea1e32106d62fb757cbe186bb6934c0625bcb52bb41e8e930477a3781ac9",
        "data/nfl2k5_relief_2026_e/sleeve_b598c36d8fdebcb4.png": "8f114937eb39f722ba3da02e4fbe9cd6872a48b01a9859ebd4427b63f789c4c9",
        "data/nfl2k5_relief_2026_e/sleeve_b64cc01bc97011a6.png": "8847c6dc83b5534ef43a8b3740a3c4b2f5238a72d8005c1d0f0d5715eb674137",
        "data/nfl2k5_relief_2026_e/sleeve_b8cd76a1846eb65f.png": "7a9f4e15ba62409c5dc112494361efa35c8ddc8b9ae836f67b83cca70d7fae47",
        "data/nfl2k5_relief_2026_e/sleeve_b9ab64980154d67d.png": "625ee2849a4963a87c34995c5b2ca442612b6efc83d7b5cc4b6614cd660ba919",
        "data/nfl2k5_relief_2026_e/sleeve_c1ea3ad6a0f6ce2b.png": "112093c1c44ccd767e47ee47985d0e52b7d6a56be6227c7998c82bd22ae50393",
        "data/nfl2k5_relief_2026_e/sleeve_c1ff6ac968f9d259.png": "de31ed2a4954691b9caf040202b579f5f870279a689db273700280244070d7da",
        "data/nfl2k5_relief_2026_e/sleeve_c76e46a0b8fbcbf9.png": "cc7d3ae20b19fb38127dc6a0529a7c32bb9c6cbcbb58c9253b7c36e607498598",
        "data/nfl2k5_relief_2026_e/sleeve_ddcf648bdcbf9ed8.png": "04bf5802d8a377770f02b2d964997d014ec60c6d100a0188d2e99cbd60a88616",
        "data/nfl2k5_relief_2026_e/sleeve_ef1e3be672096ebe.png": "e9b4f92e99a622767e06a0b1b0a97e6f172f76b4bf07dd7f2c0f93bc4841758a",
        "data/nfl2k5_relief_2026_e/sleeve_f457ccd918453622.png": "9ace7a18352702a029194305111f159f7949fff003965a958daaa7d76fbb6ec7",
        "data/nfl2k5_relief_2026_e/sleeve_fc0888f346fca37d.png": "75c5ca1368819b9090bb473e5558f4917ebebd30ce02c3542628ffbc0835ad16",
        "data/nfl2k5_menu_chiefs_2026.json": "8b4a86d2bb6893d6e23546ebddc3ff1626e029fcf3b8ed4a14fbee6fd1748eb2",
        "data/nfl2k5_menu_helmet_w2026.json": "ae19a9a2d032d25312fea3114ae530b137a0f437629f56c5ff484f08ac5626b6",
        "data/nfl2k5_indicator_names/atlas.png": "2693d6044962f9f59f4390b3e578d3575d9d3f0c081ae668510c83399c3197f7",
        "data/nfl2k5_indicator_names/metrics.json": "2bebe47d2fb50e36a5c3a736d95677c06c780addf88463c2b5b266111af4a129",
        "mod_editor/data/nfl2k5_free_agents_2026.v1.json": "39cf9602756dcf8742e90654a43fecf10c86f24db61a915074ccef094a6f7ad8",
        "mod_editor/data/nfl2k5_refresh_appearance_2026.v1.json": "867624f428dad0d32eba16b6e05d4d2f104266c5fe37c3c0d9ab43ce7797e204",
        "data/nfl2k5_ratings_forty_sources.json": "39cc65634bfafab8b37817129be309e85f73f35ef7eb5f1f0b2472e5632d5817",
        "data/nfl2k5_espn25_more_teams/teams.json": "511f3e4c1c466b48edab1573c10c86f0af47fe704955a872836c0b0555adc366",
        "data/nfl2k5_espn25_more_teams/manifest.json": "05d51db7a9c698faed32c445d937c72b695d76e9c5024979d581394c521d8cd5",
        "data/nfl2k5_espn25_more_moments_appearance.json": "d129d17eb71eac0f2bb5a5c3bbcec3a82ff256437dc06a104f14e60afae7232c",
        "data/nfl2k5_moment_scans.json": "57f92711091484174f7586923979fbbd08b34e14c3d70dae7ddc2f4a756c8202",
        "data/nfl2k5_espn25_moment_rosters/appearance.json": "2349e073097edced764fe790d449ef8223f444363711494cfe9996a19678296c",
        "data/nfl2k5_classic_teams/teams.json": "f2c31017b9dbba99684529100e8175b864abb03bf8a820a244402340b9e1c28c",
        "data/nfl2k5_classic_teams/manifest.json": "92e3e9d6c55d39b00c5216456ad935544da03d93bdd327f084f41a4efc729309",
        "data/nfl2k5_classic_teams/appearance.json": "0f9c9e68f3c4f32276b326d8ebdf0e23602ff6ae120fede0140fad4b4b8ba7be",
        "data/nfl2k5_classic_teams/classic.json": "2c9e0cef3803aaa7a0347344c90f750bceb34b55b5fc61377e335b94397783f5",
        "data/nfl2k5_classic_teams/honours.json": "9430c474ede71ea59077476a01c051fc2675a032e864e84cf77312d25d52d184",
        "data/nfl2k5_espn25_more_moments.json": "f0cbdbf875a7ded8a19bb97be194393a91c3e107d4747831b5158803c43052ae",
        "data/nfl2k5_espn25_fields/source/nfl_2008.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/source/nfl_2008_source.png": "6b8162747a0a58998b342a3a351ba5efbe70cb6ce1350889db9656e74514b119",
        "data/nfl2k5_espn25_fields/source/manifest.json": "2488836fc0cc3fbab7c352f0c2cd4bf5f7271d4bf7ec0d40bdda8a0b8ed20e0d",
        "data/nfl2k5_espn25_fields/source/den_wordmark_1968_1996.png": "45249c2c87f229cd89d513a5e009d0a0a967dbb15f076637e8a1343257ad833c",
        "data/nfl2k5_espn25_fields/source/den_1968_1996.png": "4e8cd3f37ee15539b086f157a6835b9986e648f8124fac4a8368579a11777030",
        "data/nfl2k5_espn25_fields/row51/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row51/endzone_S.png": "77bb1afaa4a9298cb0cbe028e65d78d1af56e15f803ba463acc0decd97a2c258",
        "data/nfl2k5_espn25_fields/row51/endzone_N.png": "25e740e1c59c35285b9965d1a43ae193d7c8eb6a83977173d68a446a9a39c907",
        "data/nfl2k5_espn25_fields/row51/center_logo.png": "a6d032e22a0b8fc577f10248af104750365f9aa6697118c92503264aa6fa310b",
        "data/nfl2k5_espn25_fields/row50/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row50/endzone_S.png": "4ed08bb918c5e4d5befc80daa01a1c02cd05a6079fda62bfb1a9e4f3673c2b4c",
        "data/nfl2k5_espn25_fields/row50/endzone_N.png": "d89dcd76989b2b4e9cc6bb7979792c8a520ee6fc782c922d2c234be28bfd09b5",
        "data/nfl2k5_espn25_fields/row50/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row49/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row49/endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
        "data/nfl2k5_espn25_fields/row49/endzone_N.png": "eb402ca93147538e60b80a888cf1e2b6f4fa804a2abb324d08035df87cd42623",
        "data/nfl2k5_espn25_fields/row49/center_logo.png": "7b0b9bfd168c22f023133e6def7c0140d335a6c45ed099d00586235b78ee0d32",
        "data/nfl2k5_espn25_fields/row48/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row48/endzone_S.png": "eb56a607901e953e46572495a459a6aa3cd04d4fbc714d765ca6c7c5be2b454d",
        "data/nfl2k5_espn25_fields/row48/endzone_N.png": "34db04daa29357d7c721ecb9660be14a7876089865853c273da11f148a5ce858",
        "data/nfl2k5_espn25_fields/row48/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row47/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row47/endzone_S.png": "98b3df7b70d0a7400bb10729fd7c30867b34799526802dc41a756e1840ce431b",
        "data/nfl2k5_espn25_fields/row47/endzone_N.png": "986fe3acf9b0c33d534777a4921493332d3e1a441a6b8caf1d0182884a284e84",
        "data/nfl2k5_espn25_fields/row47/center_logo.png": "4d4f617af92995f9d93102a1f572419d6738763ac0376070f08ebceb17da8e0b",
        "data/nfl2k5_espn25_fields/row46/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row46/endzone_S.png": "c6f45e948b263d9f1a56adaeada3e9eee1423b49668a2061f2908400f35e6b4d",
        "data/nfl2k5_espn25_fields/row46/endzone_N.png": "04506096d1572bf3d50530112f1dc350576fd8cad95f94b41fba01cc10299687",
        "data/nfl2k5_espn25_fields/row46/center_logo.png": "bfd5767069f69c04b555887d732437a4bffa4b53d23e01710fbe4d4083b2ce54",
        "data/nfl2k5_espn25_fields/row45/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row45/endzone_S.png": "cd6a8f7635f25138d5480611ff22be8c0991c44e369d7d0a2bdc2be4b4332705",
        "data/nfl2k5_espn25_fields/row45/endzone_N.png": "85489d4c31b9f26425f7383f55d770feef60a68e5fc4839fbd0a24beafe8a6af",
        "data/nfl2k5_espn25_fields/row45/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row44/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row44/endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
        "data/nfl2k5_espn25_fields/row44/endzone_N.png": "4e4661971cd64681949952bfb1ff57a63cdeca0cc2de3ecc20af193edb754ec1",
        "data/nfl2k5_espn25_fields/row44/center_logo.png": "7b0b9bfd168c22f023133e6def7c0140d335a6c45ed099d00586235b78ee0d32",
        "data/nfl2k5_espn25_fields/row43/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row43/endzone_S.png": "9fcc9dcdf1737516ab5ad7806d8978b7fe6be99c65c6a3628f6cd544e1d5d0bb",
        "data/nfl2k5_espn25_fields/row43/endzone_N.png": "92dab7e9bf90ecc2ea703bbeb6944f89789833aa03a4be9fb94dfa4e545d3da3",
        "data/nfl2k5_espn25_fields/row43/center_logo.png": "9cd5ea7ba0253be1e11979352894c8b7236d84665b0890908177dd3d00cae381",
        "data/nfl2k5_espn25_fields/row42/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row42/endzone_S.png": "b3d9ba5b1952650b626cbd126a0c23a6c19a517019bfe9deadd06dc7256cebe3",
        "data/nfl2k5_espn25_fields/row42/endzone_N.png": "c482b0268b2d50eb23b79bad3784f317b0c15efe40a66fa3fc1988e25a1cf61a",
        "data/nfl2k5_espn25_fields/row42/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row41/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row41/endzone_S.png": "4f606310f3c609262e1b1ef669582d1c6f14960181460a70880961672f5baec0",
        "data/nfl2k5_espn25_fields/row41/endzone_N.png": "14b9053243a8f29cf842060c7043755ff1dfc429ce7e364399deb36aa9444ea7",
        "data/nfl2k5_espn25_fields/row41/center_logo.png": "aed62678947760b4fb75e7803438bfc6f9122fded5ad86913cbd32da49e6314e",
        "data/nfl2k5_espn25_fields/row40/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row40/endzone_S.png": "ac94bd4cc7f94a67140ea6374a25b746582515a66c5d8f1a83f3cae8886587c7",
        "data/nfl2k5_espn25_fields/row40/endzone_N.png": "0fe7d225092a06ecefa80e0600d1d16007e058e7dfb555290528f3664b27fafd",
        "data/nfl2k5_espn25_fields/row40/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row39/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row39/endzone_S.png": "7ea319b4e0773728b73e05a66a7e127fab2c17d7cfe706dc019d1778cfc472e8",
        "data/nfl2k5_espn25_fields/row39/endzone_N.png": "7fb87c3f9a933db72a187b6e559d359647fcee89e9c43e1c014f6be7bd65932e",
        "data/nfl2k5_espn25_fields/row39/center_logo.png": "1a9a1b499ada786b67122e7e54b1d71cacc1e11693f2848d9e652c389877fc77",
        "data/nfl2k5_espn25_fields/row38/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row38/endzone_S.png": "f19a451819f9bc001856ec44e322d3b6f2f8284f42e8b124d054b4b03b3ad1d5",
        "data/nfl2k5_espn25_fields/row38/endzone_N.png": "a451f164a68acea09b6e384543a4b9afed6a899a0f6387e2221362a27e9aa22d",
        "data/nfl2k5_espn25_fields/row38/center_logo.png": "6d6c95a7a16b664da3797b20985352ea06a7e1ffe10dbb35b7a74b0cfcd8ca02",
        "data/nfl2k5_espn25_fields/row37/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row37/endzone_S.png": "9cdc8783001d8bd3e95758afd5615171226d70931270b91160bb88dc47f582c7",
        "data/nfl2k5_espn25_fields/row37/endzone_N.png": "c8cdbe4a702794bdafd923eb2571d90110b277c96b8bb97f3a573cda74b7b7fb",
        "data/nfl2k5_espn25_fields/row37/center_logo.png": "7af240a25946d4a37cf71d6156313d672f72db0150074796d8126be937cc0305",
        "data/nfl2k5_espn25_fields/row36/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row36/endzone_S.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
        "data/nfl2k5_espn25_fields/row36/endzone_N.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
        "data/nfl2k5_espn25_fields/row36/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row35/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row35/endzone_S.png": "46e3496e30ea71ced0fac9730154d37e067d074557835f8bdae0991383c4db76",
        "data/nfl2k5_espn25_fields/row35/endzone_N.png": "70948ad31e56ddadb0f7d94be14fee0cf6b8fddd364e1ec43944e7e6bd4d2d4a",
        "data/nfl2k5_espn25_fields/row35/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row34/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row34/endzone_S.png": "65928caa45d20e55f84079f3867eedb5a31564df07e093fd8e8e9e652c579e41",
        "data/nfl2k5_espn25_fields/row34/endzone_N.png": "882cf3f7425af957839e3245ab69f9721ac225ada548fc9283ac006ff4f109ea",
        "data/nfl2k5_espn25_fields/row34/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
        "data/nfl2k5_espn25_fields/row33/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row33/endzone_S.png": "9ce33fb27005df9209e329d4858c64043777cc93e64c0a67a213c6e4c5d0ab96",
        "data/nfl2k5_espn25_fields/row33/endzone_N.png": "4c55fcad6beed6e7e41edebb4c7a8ad0e4d30583e69c4c5d7bd67fa916f988cc",
        "data/nfl2k5_espn25_fields/row33/center_logo.png": "ee725a47f32d9127a24b7bfd8414a20aabe0ace5ead9f266d2b5330fe2c76bc2",
        "data/nfl2k5_espn25_fields/row32/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row32/endzone_S.png": "c9de0ade61edee5af91f58151bfcf0e566fa6ff3cfa1686b03e6d1941fc57027",
        "data/nfl2k5_espn25_fields/row32/endzone_N.png": "7bfc13d7fa1ea34f311073effd7385e4831c1bdc277c574d5173660adbc014c6",
        "data/nfl2k5_espn25_fields/row32/center_logo.png": "55aa40132861d6989f6ff507bf13431c0f96955fa53cbcef571db8f46a579bec",
        "data/nfl2k5_espn25_fields/row31/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row31/endzone_S.png": "350c98592ee4ca2623ef4bf8be449abbc0a073da3a61c2d81b0446748b16a28f",
        "data/nfl2k5_espn25_fields/row31/endzone_N.png": "fd4a7fefe9374bc2db829a71b4ea0917cbf6a2007179d1bd6f09d7815efe1953",
        "data/nfl2k5_espn25_fields/row31/center_logo.png": "4cc83cb4a3d044a48cd48693936d119c2a94c606a7d677c8663d54b66f565678",
        "data/nfl2k5_espn25_fields/row30/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row30/endzone_S.png": "f2116f6992cb3763428ff3f73e659d6b2056bcfadd506ed3cbf83fdb7f9db4bd",
        "data/nfl2k5_espn25_fields/row30/endzone_N.png": "0f6f6ae630a17caef8d89e15d63d5cdf501527800ddeac0eb435ba6069ae8282",
        "data/nfl2k5_espn25_fields/row30/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row29/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row29/endzone_S.png": "e6026a3153056dbac86964658e1fbc8e421ee885bd9ed99feb7106f63f4253e9",
        "data/nfl2k5_espn25_fields/row29/endzone_N.png": "86c07e75c9d9d796b6991afac9407ff7eebd2a8fc301c63896a3bf7cde60b970",
        "data/nfl2k5_espn25_fields/row29/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row28/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row28/endzone_S.png": "eea331024e4ea23ab2d80705bb5cd6890b76b57298d943f683b8c69f8f45eef8",
        "data/nfl2k5_espn25_fields/row28/endzone_N.png": "4bffc5b345138f576be09d77517394cbcccae2e87a9e1ce378922a2446d0eedf",
        "data/nfl2k5_espn25_fields/row28/center_logo.png": "1d0e8fe7f52a9ba3549e415e14c82bc70221a3ff9bfe6d934b4304be100eaec6",
        "data/nfl2k5_espn25_fields/row27/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row27/endzone_S.png": "cfdfddf43028f7f7aba959bcb66fbf07073cde0c37265a3fc61f308dcab6f01e",
        "data/nfl2k5_espn25_fields/row27/endzone_N.png": "baf5ea9b72edb0fdbf83b31b12fb213cb5b5b3b104638b7fe710735e35fb2c81",
        "data/nfl2k5_espn25_fields/row27/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
        "data/nfl2k5_espn25_fields/row26/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row26/endzone_S.png": "4d185a08b61df223f3c2754564aebf2179b7c93fa8f35013920c7aaa691547b7",
        "data/nfl2k5_espn25_fields/row26/endzone_N.png": "bb75ce3b63769003750306d5d5b9fad8db076cb66a6b6090b73c3514b6e80709",
        "data/nfl2k5_espn25_fields/row26/center_logo.png": "c448b5f0215c1a0de3923e0a5c5a2a0fdb395155d2e50df069b4bb0c1dcf2fb5",
        "data/nfl2k5_espn25_fields/row25/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row25/endzone_S.png": "9666ca8ddcca4e7d7a4d0225050c8789d296b4a9b1ed5f815efc880cd6050ba5",
        "data/nfl2k5_espn25_fields/row25/endzone_N.png": "f5bd6372664743ae7907044575b4418177aabb8e799b8709159b72d5192afc4a",
        "data/nfl2k5_espn25_fields/row25/center_logo.png": "57ea26c2da7f99078e685686a8ff6fb983739abe7616d1fe3ea014cc4615fedb",
        "data/nfl2k5_espn25_fields/row24/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row24/endzone_S.png": "e26a76e8e17a1bbb24ba48b21ff43735b7cace78c1da0efd59197bb9fe6a50e6",
        "data/nfl2k5_espn25_fields/row24/endzone_N.png": "80623fc0e8567dde77933cc4b67c49f2a58515cabd7a572a5231f14c77326171",
        "data/nfl2k5_espn25_fields/row24/center_logo.png": "ed7cd5b42b5086f534372ae6baf10e8ca58d428d61a61000513a6faf9f563b9e",
        "data/nfl2k5_espn25_fields/row23/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row23/endzone_S.png": "aee003fdc22ccfce183c2d70d1fc13a421a89fe7f94f05f1bb53f07c5cd6dc10",
        "data/nfl2k5_espn25_fields/row23/endzone_N.png": "139801489a1c75449854f39fc600af8d74556dc55de8fe71c4dc0980c22c317a",
        "data/nfl2k5_espn25_fields/row23/center_logo.png": "b0a399867722701660ff7d4d6f05355b2ff30d56efc7332732bac632e18c32d2",
        "data/nfl2k5_espn25_fields/row22/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row22/endzone_S.png": "06bd7a51e1e2b756c94acfe66e7d79f8ae941dd81f37d5a99c6bb27ec69163d2",
        "data/nfl2k5_espn25_fields/row22/endzone_N.png": "8f3b7b4391d48b08895202ca8a5caf39063ccf3f567179ba687bec5d4d991315",
        "data/nfl2k5_espn25_fields/row22/center_logo.png": "a1f01845890bef0a5758d1a00e573a330b43696c8a9e95e6f6f53f20e88e8079",
        "data/nfl2k5_espn25_fields/row21/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row21/endzone_S.png": "9f3cc24078d2f887bb0202f4f0b447b1c544ed6d2e7a1d4b197d23bdd5231a69",
        "data/nfl2k5_espn25_fields/row21/endzone_N.png": "17a20dacdc3dfe58f6f9aa17bc03ac7443c01b99891faa0e5f402ad252d0f17e",
        "data/nfl2k5_espn25_fields/row21/center_logo.png": "330d7d303ae587d7a10d7ad5463e0788aaf8ca13020aa4c3a408e50ca0d4ac60",
        "data/nfl2k5_espn25_fields/row20/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row20/endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
        "data/nfl2k5_espn25_fields/row20/endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
        "data/nfl2k5_espn25_fields/row20/center_logo.png": "a0dd61b71b6b968c2195d3f634c75876ccaa8b17b1965113cfeb930663332fe2",
        "data/nfl2k5_espn25_fields/row19/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row19/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row19/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row19/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
        "data/nfl2k5_espn25_fields/row18/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row18/endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
        "data/nfl2k5_espn25_fields/row18/endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
        "data/nfl2k5_espn25_fields/row18/center_logo.png": "a0dd61b71b6b968c2195d3f634c75876ccaa8b17b1965113cfeb930663332fe2",
        "data/nfl2k5_espn25_fields/row17/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row17/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row17/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row17/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
        "data/nfl2k5_espn25_fields/row16/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row16/endzone_S.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row16/endzone_N.png": "0dac8b822183cd16186d406db078aa907c623f0dc152872efa4e34cae704509e",
        "data/nfl2k5_espn25_fields/row16/center_logo.png": "c956057054db08e1bb6f64ba376df5c04d2b6b5b1647e22bf40157235e9583cd",
        "data/nfl2k5_espn25_fields/row15/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row15/endzone_S.png": "189f7398b6914f2a7a6e6975a4048f22f0534bfc97b9429ec0ae4943c4cfb3d0",
        "data/nfl2k5_espn25_fields/row15/endzone_N.png": "210945d0f66ec639f15c57d7240901a1d62a962f5b3203b73bf6f8407dd01e6f",
        "data/nfl2k5_espn25_fields/row15/center_logo.png": "f46332abc80f26f14d839ed0bf637c78144f28b88a365f96b16ad2a5f7aeaf07",
        "data/nfl2k5_espn25_fields/row14/playoff_logo.png": "06ab142c3bad172a564f50931dd667c07af918ed7298107b0c41f79cd761cc8f",
        "data/nfl2k5_espn25_fields/row14/endzone_S.png": "f610d031bdf462c65f1ed587b9734343871a944ea849b4f4c02da56c378a43dd",
        "data/nfl2k5_espn25_fields/row14/endzone_N.png": "068a2e1c3ef6dc8475292197284e0c18aaed8b7bf89a3a4bf55bc244e96e3079",
        "data/nfl2k5_espn25_fields/row14/center_logo.png": "70a213096a8a3aa52d8b05ee5ff5f8d14305a01d51f9305d2555880a4a2b458c",
        "data/nfl2k5_espn25_fields/row13/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row13/endzone_S.png": "94f9d868b85b78746e176b47fbc476422df63f0a05be559629f46d3bd91d33b6",
        "data/nfl2k5_espn25_fields/row13/endzone_N.png": "94f9d868b85b78746e176b47fbc476422df63f0a05be559629f46d3bd91d33b6",
        "data/nfl2k5_espn25_fields/row13/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row12/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row12/endzone_S.png": "14a115bdaa4d5957b4c5ffeefb17733de3ecdfa67e845e8f6db753379d58b844",
        "data/nfl2k5_espn25_fields/row12/endzone_N.png": "14a115bdaa4d5957b4c5ffeefb17733de3ecdfa67e845e8f6db753379d58b844",
        "data/nfl2k5_espn25_fields/row12/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row11/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row11/endzone_S.png": "ce4a504bf78e88fa05d5a876b02aa9655fa34558b7b53110d0c1d84efdcde196",
        "data/nfl2k5_espn25_fields/row11/endzone_N.png": "4efe89b9888ad0480fb364fabd316a0b755370deeb46cccaa5dc25550566548f",
        "data/nfl2k5_espn25_fields/row11/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row10/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row10/lettering.png": "7baf59cda0fde5793f976ff484008341da764cc8dfac96c26e875c44d2d731e2",
        "data/nfl2k5_espn25_fields/row10/endzone_S.png": "ef01cb09f101c5d36b67d907721827958eabfe107604525d991dc50bbf48c199",
        "data/nfl2k5_espn25_fields/row10/endzone_N.png": "ef01cb09f101c5d36b67d907721827958eabfe107604525d991dc50bbf48c199",
        "data/nfl2k5_espn25_fields/row10/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row09/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row09/endzone_S.png": "12035d2642a8a83d3cd25e45bf03376e52d13ab1bf4e1f7a8b047f5f5886acd6",
        "data/nfl2k5_espn25_fields/row09/endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
        "data/nfl2k5_espn25_fields/row09/center_logo.png": "a1f01aef80ec63102ea53d4b5e6382a361e54c8d0d89b229d44ce38731fd2cd7",
        "data/nfl2k5_espn25_fields/row08/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row08/endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/row08/endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/row08/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row07/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row07/endzone_S.png": "d5f54f8de360a0901186ad894d54d72c3b1c79f39f32e80a965c3fb3b9fc9239",
        "data/nfl2k5_espn25_fields/row07/endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
        "data/nfl2k5_espn25_fields/row07/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row06/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row06/endzone_S.png": "5611f8a622b92cf5f76e56a34b1b042f52199bbcac1c7f2cef8a6db83f22b121",
        "data/nfl2k5_espn25_fields/row06/endzone_N.png": "e3dd866a75ff9eab4052228b7dfbe5047354b8a8d11fc102ef75d79159df8ef8",
        "data/nfl2k5_espn25_fields/row06/center_logo.png": "ecc30de08c0e60d31cd036461666d827e7161a1d8aca36240eb09b5c5540a92a",
        "data/nfl2k5_espn25_fields/row05/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row05/lettering.png": "0aac0ba56ad51c2107386e06a8fc727527be93eff31e5662505834d89a6d28ed",
        "data/nfl2k5_espn25_fields/row05/endzone_S.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
        "data/nfl2k5_espn25_fields/row05/endzone_N.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
        "data/nfl2k5_espn25_fields/row05/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row04/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row04/endzone_S.png": "5be9a3471a5afd4fca5ea8a5439cf5bd14ffca206321f4e998b0545ec170f24c",
        "data/nfl2k5_espn25_fields/row04/endzone_N.png": "ec3f59ace34172a8617d911805683d27d29689aff958d88dd98eb758c26fe9a4",
        "data/nfl2k5_espn25_fields/row04/center_logo.png": "5ffa488ffa945e7f94ce51b1cde105b9fecb7adf7319f3c003c8eae4534c53c9",
        "data/nfl2k5_espn25_fields/row03/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row03/endzone_S.png": "7ed906a5ba19709d242eb77993066c39fee4a7e39317be7096de46927af01948",
        "data/nfl2k5_espn25_fields/row03/endzone_N.png": "c863938e5ae252233194ff94d764f08f284361d9fbf436d2fbd72b9331693e9a",
        "data/nfl2k5_espn25_fields/row03/center_logo.png": "806362a994f3639f2a1d8a5f690bfeefe80101645e05462221a03e3b4cc18af8",
        "data/nfl2k5_espn25_fields/row02/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row02/lettering.png": "0aac0ba56ad51c2107386e06a8fc727527be93eff31e5662505834d89a6d28ed",
        "data/nfl2k5_espn25_fields/row02/endzone_S.png": "cb09f5b9a788b61412dec608a36bb97ce997455fcd30b803ee218d92cc6d2c8d",
        "data/nfl2k5_espn25_fields/row02/endzone_N.png": "cb09f5b9a788b61412dec608a36bb97ce997455fcd30b803ee218d92cc6d2c8d",
        "data/nfl2k5_espn25_fields/row02/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/row01/playoff_logo.png": "e1cabc0d8e1e6da0ae3da0f7505ad25fa945baae636baeb0bd3465bf7c5a60dc",
        "data/nfl2k5_espn25_fields/row01/endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/row01/endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/row01/center_logo.png": "3c6c50f94ab35e9f96c772731fe6b7950048179bc81b8ab0396cc1edbde89163",
        "data/nfl2k5_espn25_fields/manifest.json": "6459402282081d93a7b230346df84a74f5c8d427190e8e17bf27afe94a468750",
        "data/nfl2k5_espn25_fields/source/nfl100.png": "e5492f431984e885ba5e927e747a6716f39755ae3f078e3ac3714ca84b3dd41b",
        "data/nfl2k5_espn25_fields/source/nfl100_liv.png": "d8ac4c405868b10b9b241647971a1f1fda1f4917d66c1a7e72c7e7470953d602",
        "data/nfl2k5_espn25_fields/source/row03_center.png": "add4deaffc840b722d98c7bd91cb6286a165a8de922d160c601823e556f6f53e",
        "data/nfl2k5_espn25_fields/source/row03_endzone_N.png": "c863938e5ae252233194ff94d764f08f284361d9fbf436d2fbd72b9331693e9a",
        "data/nfl2k5_espn25_fields/source/row03_endzone_S.png": "7ed906a5ba19709d242eb77993066c39fee4a7e39317be7096de46927af01948",
        "data/nfl2k5_espn25_fields/source/row04_center.png": "b86a10f3569bd9f91f0ceed8c3a1a4ded49e5e3323ab25a19037d482b9cd4d3b",
        "data/nfl2k5_espn25_fields/source/row04_endzone_N.png": "ec3f59ace34172a8617d911805683d27d29689aff958d88dd98eb758c26fe9a4",
        "data/nfl2k5_espn25_fields/source/row04_endzone_S.png": "5be9a3471a5afd4fca5ea8a5439cf5bd14ffca206321f4e998b0545ec170f24c",
        "data/nfl2k5_espn25_fields/source/row06_endzone_N.png": "e3dd866a75ff9eab4052228b7dfbe5047354b8a8d11fc102ef75d79159df8ef8",
        "data/nfl2k5_espn25_fields/source/row06_endzone_S.png": "5611f8a622b92cf5f76e56a34b1b042f52199bbcac1c7f2cef8a6db83f22b121",
        "data/nfl2k5_espn25_fields/source/row09_center.png": "0dcf00e16a79fdac977df59358af2a6b4dbca194a4bb969694f84e419ee42fe4",
        "data/nfl2k5_espn25_fields/source/row09_endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
        "data/nfl2k5_espn25_fields/source/row09_endzone_S.png": "12035d2642a8a83d3cd25e45bf03376e52d13ab1bf4e1f7a8b047f5f5886acd6",
        "data/nfl2k5_espn25_fields/source/row11_endzone_N.png": "4efe89b9888ad0480fb364fabd316a0b755370deeb46cccaa5dc25550566548f",
        "data/nfl2k5_espn25_fields/source/row11_endzone_S.png": "ce4a504bf78e88fa05d5a876b02aa9655fa34558b7b53110d0c1d84efdcde196",
        "data/nfl2k5_espn25_fields/source/row14_endzone_N.png": "dd69cc073bec1f05027b508c8cbf9c6af937f3c33f35b78a3430ddc40e148f97",
        "data/nfl2k5_espn25_fields/source/row14_endzone_S.png": "887a4dff5d12f3573c79f8b62f791fe838bc650f7306712340715a2002f6fe0e",
        "data/nfl2k5_espn25_fields/source/row15_endzone_N.png": "dc0f4c49783ffa62b5bfb43999a78b618af6b9c0b3734d401ea6383a3b738dc0",
        "data/nfl2k5_espn25_fields/source/row15_endzone_S.png": "a7e2700cd933518560624b003da064559db86b688be21c1fa8a768440f965f86",
        "data/nfl2k5_espn25_fields/source/row18_center.png": "834a0e19d205eee21a07031c0c4b91243f362972fdc5ec06aeebf18da330c148",
        "data/nfl2k5_espn25_fields/source/row18_endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
        "data/nfl2k5_espn25_fields/source/row18_endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
        "data/nfl2k5_espn25_fields/source/row20_center.png": "834a0e19d205eee21a07031c0c4b91243f362972fdc5ec06aeebf18da330c148",
        "data/nfl2k5_espn25_fields/source/row20_endzone_N.png": "a2882e3d736b2cb4faf90526d18eea1deacc51a880e86aebb712d968b81319cd",
        "data/nfl2k5_espn25_fields/source/row20_endzone_S.png": "667a5a1ad15e9676efcd42b1f48943cc423ec079342bb058341b47fcb4c69f56",
        "data/nfl2k5_espn25_fields/source/row21_endzone_N.png": "84da5c9e01dad05dcb7083ee951aae63ed160c1e6c48526e11edd7fe3fa750bb",
        "data/nfl2k5_espn25_fields/source/row21_endzone_S.png": "21822f04efc28392230ee99ab305747bd3e5f09a45860c5f21a3bed9c331ee21",
        "data/nfl2k5_espn25_fields/source/row22_endzone_N.png": "79bb6f7a6f7e16e5823e383f874ba8dc3544baba4ea539f8a012f30da4d0f0fd",
        "data/nfl2k5_espn25_fields/source/row22_endzone_S.png": "4eb6c71c40a82a1f8f5d5210322217bf02ab6d8ff6c2bb90045596c24816ee37",
        "data/nfl2k5_espn25_fields/source/row23_endzone_N.png": "e40eb7d509c65bb693583eda0b341634e05ed7b38513c3d5f3ed43dbac95c375",
        "data/nfl2k5_espn25_fields/source/row23_endzone_S.png": "355ccf53e403c233f397e94a49c000216f476fc28875c865ac5ddf291e38dbb6",
        "data/nfl2k5_espn25_fields/source/row26_center.png": "f2c0011ee24b63ff23aaa1460852f890a6c08dccac9f2408f8c9975dba329add",
        "data/nfl2k5_espn25_fields/source/row26_endzone_N.png": "bb75ce3b63769003750306d5d5b9fad8db076cb66a6b6090b73c3514b6e80709",
        "data/nfl2k5_espn25_fields/source/row26_endzone_S.png": "4d185a08b61df223f3c2754564aebf2179b7c93fa8f35013920c7aaa691547b7",
        "data/nfl2k5_espn25_fields/source/row27_endzone_N.png": "25c5d80fb696442ebe0b1eb115310a757498a650d50e0289bae602f09ef7715b",
        "data/nfl2k5_espn25_fields/source/row27_endzone_S.png": "a200be78183df8f5aa9e6c17df604e18106af3e5887d5d4cf5209a652c1fea6c",
        "data/nfl2k5_espn25_fields/source/row28_endzone_N.png": "55c4045010eb808020dbff51edea7b6deae3fe2e7f69d9141579a1013db5dc0a",
        "data/nfl2k5_espn25_fields/source/row28_endzone_S.png": "24a23f2cd6f329346803a7df853d189b714cf493b4c7e219cf9dd44bbb381b2a",
        "data/nfl2k5_espn25_fields/source/row29_endzone_N.png": "3373f4fd5ec434312fb8f77eff46c98421947283bb873afceeefb6cbc86cbe16",
        "data/nfl2k5_espn25_fields/source/row29_endzone_S.png": "01014a66dfa53906922f29425d29919ae1c1ad616a15733059f49f48f0d62e7f",
        "data/nfl2k5_espn25_fields/source/row30_endzone_N.png": "73e68031a0ca11ed0239e4d25bb6f983718ecaf5511f861c2312e766bda78b4b",
        "data/nfl2k5_espn25_fields/source/row30_endzone_S.png": "8405405495d3995a5c44ac12f75ce5bc0ea77477f248fa89f76a2848650171e7",
        "data/nfl2k5_espn25_fields/source/row32_endzone_N.png": "7bfc13d7fa1ea34f311073effd7385e4831c1bdc277c574d5173660adbc014c6",
        "data/nfl2k5_espn25_fields/source/row32_endzone_S.png": "c9de0ade61edee5af91f58151bfcf0e566fa6ff3cfa1686b03e6d1941fc57027",
        "data/nfl2k5_espn25_fields/source/row33_endzone_N.png": "30fe1ae29857d9e2995fed755ad70567d004765240f5e1c8dd1b51198cbab870",
        "data/nfl2k5_espn25_fields/source/row33_endzone_S.png": "93c8fd44276757b1369f9b68ff8addbfcd658ac2658917b6b884fd43e12f0f1a",
        "data/nfl2k5_espn25_fields/source/row34_endzone_N.png": "4093e5d072c13de93b9452aa7217b834ee79f2808eab7084bad63d372de1bceb",
        "data/nfl2k5_espn25_fields/source/row34_endzone_S.png": "b14bb4d9937ee223cbe74eb4bd1c5970a7a183bb68c4f0a0880a91a7399e5999",
        "data/nfl2k5_espn25_fields/source/row35_endzone_N.png": "3581dc024173ed9158a1ce5048bf27d449e0c989535d60151588aca8bfa82186",
        "data/nfl2k5_espn25_fields/source/row35_endzone_S.png": "cb0c520d40447e951262695d4de67fc20cba5d96c3abea47634c859f27a7ccb7",
        "data/nfl2k5_espn25_fields/source/row38_endzone_N.png": "a451f164a68acea09b6e384543a4b9afed6a899a0f6387e2221362a27e9aa22d",
        "data/nfl2k5_espn25_fields/source/row38_endzone_S.png": "f19a451819f9bc001856ec44e322d3b6f2f8284f42e8b124d054b4b03b3ad1d5",
        "data/nfl2k5_espn25_fields/source/row39_endzone_N.png": "7fb87c3f9a933db72a187b6e559d359647fcee89e9c43e1c014f6be7bd65932e",
        "data/nfl2k5_espn25_fields/source/row39_endzone_S.png": "7ea319b4e0773728b73e05a66a7e127fab2c17d7cfe706dc019d1778cfc472e8",
        "data/nfl2k5_espn25_fields/source/row40_endzone_N.png": "8a614473dc7da4b2e809c6c301612d1ca0214132b22f628b7fd21029896cd049",
        "data/nfl2k5_espn25_fields/source/row40_endzone_S.png": "a651c098b6b7af3d8d0db5a002ba2a3f9b934cb321657125ca3017c51e155c6d",
        "data/nfl2k5_espn25_fields/source/row41_endzone_N.png": "14b9053243a8f29cf842060c7043755ff1dfc429ce7e364399deb36aa9444ea7",
        "data/nfl2k5_espn25_fields/source/row41_endzone_S.png": "4f606310f3c609262e1b1ef669582d1c6f14960181460a70880961672f5baec0",
        "data/nfl2k5_espn25_fields/source/row42_endzone_N.png": "bea9dc2c556e35af2d313e9d072b797dc683d18084c70e83f87d6bcc62202930",
        "data/nfl2k5_espn25_fields/source/row42_endzone_S.png": "098412ad8aa221c03fa2d17feba8a6efb17cf57feff85ad1439fa4ea72b9a56b",
        "data/nfl2k5_espn25_fields/source/row44_endzone_N.png": "4e4661971cd64681949952bfb1ff57a63cdeca0cc2de3ecc20af193edb754ec1",
        "data/nfl2k5_espn25_fields/source/row44_endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
        "data/nfl2k5_espn25_fields/source/row45_endzone_N.png": "e993ec613694f9e76b4dc2bd7410d344e663639b301d62220fa581a67f81d7dd",
        "data/nfl2k5_espn25_fields/source/row45_endzone_S.png": "627fae2596925204839560e340a51f554ebd51e67c3aaee94df0a9165004f903",
        "data/nfl2k5_espn25_fields/source/row46_endzone_N.png": "14b19a35816552db46fe53291fbf8ac12b7c9ca04b4b0cb01a6f7176ccd341f9",
        "data/nfl2k5_espn25_fields/source/row46_endzone_S.png": "da1222e48ac1ae391c83c26ca863edfe9229b4dcf60da785d0920fb163b77283",
        "data/nfl2k5_espn25_fields/source/row47_endzone_N.png": "986fe3acf9b0c33d534777a4921493332d3e1a441a6b8caf1d0182884a284e84",
        "data/nfl2k5_espn25_fields/source/row47_endzone_S.png": "98b3df7b70d0a7400bb10729fd7c30867b34799526802dc41a756e1840ce431b",
        "data/nfl2k5_espn25_fields/source/row48_endzone_N.png": "ba7f05ccb064912713b70ca999210eb0e7f9e8be360a79e5515073de8eab8ad2",
        "data/nfl2k5_espn25_fields/source/row48_endzone_S.png": "2c8d077c83bd3363a8daee06565fe409024fd0412bc3fd77afc58cd28cab4a16",
        "data/nfl2k5_espn25_fields/source/row50_endzone_N.png": "a947362a380a50c70925e07f7041ce6e594fe1010703cbdd38e2e5ce2db25725",
        "data/nfl2k5_espn25_fields/source/row50_endzone_S.png": "911e23977aee3d90823857449ccd7238850cab4771c26b84ef53a0289c686048",
        "data/nfl2k5_espn25_fields/source/sb25.png": "19e1ded7316192392eeb993a8ce0f74a0801cc50d1d4ed433b3d9f9c3cf4d130",
        "data/nfl2k5_espn25_fields/source/sb25.svg": "da93e4a9d1bd685d8b1aab9fc7a90150e9e9e8a3c9fe2f4413338f78c7ba3442",
        "data/nfl2k5_espn25_fields/source/sb32.png": "5e25faaf1d4cb612ca3c21aaa6081c56baa98d25d2bcfb5b9036697d5bf83280",
        "data/nfl2k5_espn25_fields/source/sb34.png": "9aeea8a326ed302273d9c5d97cb5024a6ea2b73dd5b9a146a58440ed888ccfee",
        "data/nfl2k5_espn25_fields/source/sb36.png": "3f861a3253574e4d0f447365ee34c487fc1e493a74e08abd95330599a8c798e0",
        "data/nfl2k5_espn25_fields/source/row01_endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/source/row01_endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/source/row05_endzone_N.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
        "data/nfl2k5_espn25_fields/source/row05_endzone_S.png": "8006e7ede0a06d710215a6a232a579a73b7d1f3a40521fa074c4d07bb430500f",
        "data/nfl2k5_espn25_fields/source/row07_endzone_N.png": "86b2ea36efb6d03b9ee8c8c06ab9a85314e6278f948ee97dfbc53c24fe35411d",
        "data/nfl2k5_espn25_fields/source/row07_endzone_S.png": "d5f54f8de360a0901186ad894d54d72c3b1c79f39f32e80a965c3fb3b9fc9239",
        "data/nfl2k5_espn25_fields/source/row08_endzone_N.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/source/row08_endzone_S.png": "143dda5dcc7bf0b83c9810dccc3f7e1e9aaaafeabb254ae43f5a64039c4f66c2",
        "data/nfl2k5_espn25_fields/source/row24_endzone_N.png": "80623fc0e8567dde77933cc4b67c49f2a58515cabd7a572a5231f14c77326171",
        "data/nfl2k5_espn25_fields/source/row24_endzone_S.png": "e26a76e8e17a1bbb24ba48b21ff43735b7cace78c1da0efd59197bb9fe6a50e6",
        "data/nfl2k5_espn25_fields/source/row25_endzone_N.png": "f5bd6372664743ae7907044575b4418177aabb8e799b8709159b72d5192afc4a",
        "data/nfl2k5_espn25_fields/source/row25_endzone_S.png": "9666ca8ddcca4e7d7a4d0225050c8789d296b4a9b1ed5f815efc880cd6050ba5",
        "data/nfl2k5_espn25_fields/source/row31_endzone_N.png": "fd4a7fefe9374bc2db829a71b4ea0917cbf6a2007179d1bd6f09d7815efe1953",
        "data/nfl2k5_espn25_fields/source/row31_endzone_S.png": "350c98592ee4ca2623ef4bf8be449abbc0a073da3a61c2d81b0446748b16a28f",
        "data/nfl2k5_espn25_fields/source/row36_endzone_N.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
        "data/nfl2k5_espn25_fields/source/row36_endzone_S.png": "487abe4703859a6fa66dadcbdec5ddae18b43b72332897373e01f04370e3760a",
        "data/nfl2k5_espn25_fields/source/row37_endzone_N.png": "c8cdbe4a702794bdafd923eb2571d90110b277c96b8bb97f3a573cda74b7b7fb",
        "data/nfl2k5_espn25_fields/source/row37_endzone_S.png": "9cdc8783001d8bd3e95758afd5615171226d70931270b91160bb88dc47f582c7",
        "data/nfl2k5_espn25_fields/source/row43_endzone_N.png": "92dab7e9bf90ecc2ea703bbeb6944f89789833aa03a4be9fb94dfa4e545d3da3",
        "data/nfl2k5_espn25_fields/source/row43_endzone_S.png": "9fcc9dcdf1737516ab5ad7806d8978b7fe6be99c65c6a3628f6cd544e1d5d0bb",
        "data/nfl2k5_espn25_fields/source/row49_endzone_N.png": "eb402ca93147538e60b80a888cf1e2b6f4fa804a2abb324d08035df87cd42623",
        "data/nfl2k5_espn25_fields/source/row49_endzone_S.png": "3038b794978db57f228201d2c605b6d6c6198491a94cc9a35974d8c4991c6cf2",
        "data/nfl2k5_espn25_fields/source/row51_endzone_N.png": "25e740e1c59c35285b9965d1a43ae193d7c8eb6a83977173d68a446a9a39c907",
        "data/nfl2k5_espn25_fields/source/row51_endzone_S.png": "77bb1afaa4a9298cb0cbe028e65d78d1af56e15f803ba463acc0decd97a2c258",
        "data/nfl2k5_espn25_more_teams/steelers_2025.csv": "518c1cdb418ce402f6cab0e4c42532c0dfa55c991d4eef9724649fe6a7e2521a",
        "data/nfl2k5_espn25_more_teams/bengals_2025.csv": "23211f988adc97ea41c377f8c3c7bc2fe5f3f12e9d92ce42352dfdce0960a5db",
        "data/nfl2k5_espn25_v04_profile.json": "3f1f60561c14a2a09fd23dae09d0fad6dbc5f2b49cf14cc171c4cb1a3ad5351d",
        "data/nfl2k5_espn25_unc_bowl.json": "a75c6c3e561337fdf5d0f7f6cc7ba50ad7b349f3f0487844c9a0991f239168ba",
        "data/nfl2k5_espn25_fields.json": "a1d6955de42f6a06c08cf159eab53473f700da49c48d18f47d05a88fd7d3dc78",
        "data/nfl2k5_moment_goalposts.json": "d4da6dc020ec1b6e46a973f3e8d8be121b05c234b9f7641eccd989d38c112246",
        "data/nfl2k5_moment_venues.json": "960f1f61f5395ce65117b32840f38f28dcb31fbbc1e793eda9dc39c7853b5fb0",
        "data/espn25_previews_2026.json": "a8f860e3c9552e7333a1478026e9952ed948c6e00cf780bf6d6c65dfbf8294ee",
        "data/nfl2k5_era_rules.json": "fab269783f2f4524b01e031a15de8156629a6728d86249b9402822594778d1e4",
        "data/nfl2k5_stock_books.json": "87d779bb2be3c4b20b901c4afa0a620bb4b0aae29ef833bc4440a38c396417fd",
        "data/nfl2k5_front_schemes.json": "fcde8b621ccc96a92aaf5fedee5f6c4de979aff10b2f7fcf944639b23a541027",
        "data/nfl2k5_moment_coaches.json": "3b38c524f4a861ac100e96f847939f8d12ffe62c6eef3aba93e7f33144e9148b",
        "data/nfl2k5_moment_stats.json": "1aea510df6cd581b7d992b640f3c0be0b07a89308592f691cda6c87dde052cc2",
        "data/nfl2k5_moment_playbook_eras.json": "756d99acac597ceb86026264c23e67ab038fd765de19692ccfdbdc65f3ca61c9",
        "data/nfl2k5_modern_venues_2026/numbers/manifest.json": "5ef4883aa61d6b2644f68318996d39e6bde8624e339b950df2b0a1b96445ec7d",
        "data/nfl2k5_modern_venues_2026/numbers/block.png": "1a6e2517c6f5f745a0a98712c4f19870ae964c8f81563d99351f2a1948d56718",
        "data/nfl2k5_super_bowl_logos/manifest.json": "562cd33f14a37bd50eaebbd8f2d0c402c58aed9d679c78320391c9ad8e101600",
        "data/nfl2k5_super_bowl_logos/brands/abc.png": "40089deda13e1be30afd5c0c7d07dccc5c9918507541497c6575f2d67c71896a",
        "data/nfl2k5_super_bowl_logos/brands/cbs.png": "7b7b3482fcfbe90b783800457d85404949d717a6ff8ba1534576015609193ccc",
        "data/nfl2k5_super_bowl_logos/brands/espn.png": "89dc92e83232b12e19e0efcac3d44e2ed61c3a38b4f06d82384a8802cb430679",
        "data/nfl2k5_super_bowl_logos/brands/fox.png": "845daec20b134a879a8e9e1662c4e909277271d0814810907e788e3ae928ac6b",
        "data/nfl2k5_super_bowl_logos/brands/nbc.png": "79763cd0c5f72ea741875e3c6e353b79dc67e5a4f8a05f90e7caff08a7afaba4",
        "data/nfl2k5_super_bowl_logos/events/NFL_DRAFT.png": "2afc6ea3ba5bf206ac81102013bcee3ceeca2be1f1085e0bc231b157e97fd204",
        "data/nfl2k5_super_bowl_logos/events/PRO_BOWL.png": "0a3acb9fd97cbe6b3338c559febe0bfde4857c0ebd1a5d95a55372b393866a73",
        "data/nfl2k5_super_bowl_logos/events/PRO_BOWL_2005.png": "de50114765f78e660256571857c0c1e922fc60b75d2eebe10f233483c2796d85",
        "data/nfl2k5_super_bowl_logos/league/NFLPA.png": "21add877e5fe1ee71ee26f8a45c69721821735511e143a518bbe7a6f5b4259c1",
        "data/nfl2k5_super_bowl_logos/league/NFL_FLAG.png": "0489eef7714bf7de5db7b32401cfa541287a8d5dd15066837cbf46bdadb1eaa0",
        "data/nfl2k5_super_bowl_logos/league/NFL_NETWORK.png": "787103a5dc8e5d71a3f96a35031149c1cd6976379558182081c6f95b35d78e77",
        "data/nfl2k5_super_bowl_logos/league/NFL_PLUS.png": "a041bfa252e88eaa9a1221d669390776aeb44ed205b58183317930ca5eb5e86a",
        "data/nfl2k5_super_bowl_logos/league/PLAY_60.png": "8dcfc189db939ece2cf5bd5b0d8369b218dca23888af8207f3e350f08dd49312",
        "data/nfl2k5_super_bowl_logos/super_bowl/LI.png": "35d9ceb588c55bcdb5b01a1e8d86e0b1c82df1d5d765299a11833b628a772cda",
        "data/nfl2k5_super_bowl_logos/super_bowl/LII.png": "4d29dc721ef89c2557c5fd5d6827d6daca27ec9197bd50fe67cba496f31e7f33",
        "data/nfl2k5_super_bowl_logos/super_bowl/LIV.png": "5fd1a4ea668e38570f7659a6ab2944b9234d227728c0b90180cef39e113a5a82",
        "data/nfl2k5_super_bowl_logos/super_bowl/LVI.png": "97fc8e02cc63059aaeac49deab4281da5bc96a8eba9fa506e250323fd67fa28d",
        "data/nfl2k5_super_bowl_logos/super_bowl/LVIII.png": "0e581e17c81fff5aca3d796155e6bf51ba485a9bd3806c1d33f89c1577b6f46a",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXI.png": "4f4e9838fd5237d4bce501485234ee6f8319760e0e4b4c6ec2eaa5e83d7b64ec",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXII.png": "7b5a95034580bbfbd5449296dc5dd6fd86c637087d42dbe3de5ef49e56a1d657",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXIII.png": "0bc0e48bf9c547becfe5ce1089d93bfc9e77700f2f00fb37a970e910bd918b50",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXIV.png": "163ec5c9e554e295e3973054ea283679aeafd37adb866e605f25e83340cac681",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXIX.png": "2dd919210ba6827fbe2d94511084911dbc5272caac7a2d904bf7711f203a9853",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXV.png": "db1f051d0b548f766701f8eacf0588cc5d16f92d128518b7e37052dac03c9022",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXVI.png": "029e8ba7ca5ba83e0a775d9a389a27290c050d188271093c1397800aef48805d",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXVII.png": "919252a74f14ffc6fabf7672b7f1d72bc8a9f98d7f5044674121d65dd4edc46a",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXVIII.png": "40ab53fea25febb9c39b242963ab9acd49500213175a5d944e33d2e27eb66549",
        "data/nfl2k5_super_bowl_logos/super_bowl/LXX.png": "51bfae5e02fdc6c678b49559483ce37c15e1bd5d8fa8d04f200154b371237b6b",
        "data/nfl2k5_super_bowl_logos/super_bowl/SUPER_BOWL.png": "1bf4fcf3d05bbdf4927ae74ccba26580d3ef27de4596c5e5e4eda70ee7e8e403",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLII.png": "16f8f8a31110b95ff134e38b850246fe234e96fc2df9a63ae004ad31d9acd4a8",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLIII.png": "7dd945a696a03d435f48ba52f6731c938ffc55f5d891eae31af104d73ace7e94",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLIV.png": "260a7d63a99f1aab41a29a90918afd37a2d64843a579a11ea47771c5b0056c82",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLIX.png": "b19dfb80f755903da9f2eef5fb21eb13628364b0e98849d41de7e515659eca9c",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLVI.png": "04c1f3e83de84cd8710ae35eb9d1feec0bd77c2089c2c2e4ae0fe5fc7b7f0ffe",
        "data/nfl2k5_super_bowl_logos/super_bowl/XLVII.png": "2d54985087ffe8ebb8133db8760ab1daab8762eddc20ec6ae20b2d66dab4fac5",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXIII.png": "130f5e2405c2c23789e1810f7650dec47b7a31e2b64eb01d88365d9aa87c16f3",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXV.png": "85f2451c355d842f98eaace1a02d708856a644e620b40e0481c6de78baff1c88",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXXII.png": "586fd00562b4b45113cd222b0ae441927f067850b5ec1a88dc2ed15e37a82f93",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXXIV.png": "c91c8271e7df7dd5dce4d3288297ea472af6a40e67d07749f75d056fd276688c",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXXVI.png": "093d7b1f9ebce0986bcc4a769245d4344537f02ee52bcf4fb3b59ca132763b57",
        "data/nfl2k5_super_bowl_logos/super_bowl/XXXVIII.png": "2052155591d82ec975db0e8555a1657a4fce1726a88a99c2963dbe0a714cfe2a",
        "data/nfl2k5_super_bowl_logos/teams/CAR_2003.png": "ef44e460818125fd1a2197c5a6779271d2a818ef53d596b254e4b3100e4f6bc1",
        "data/nfl2k5_super_bowl_logos/teams/CIN_1988.png": "6d382e567a2188ae78de7520b1dcccd14e4a858af27f085bb91064a41216c636",
        "data/nfl2k5_super_bowl_logos/teams/NYG_1990.png": "a43168ac74d9a9cf8e04f739a331086f3797aeeeafe2652b2cd2d4373d9ee0e2",
        "data/nfl2k5_super_bowl_logos/teams/STL_1999.png": "ed4fbc293ede71dc5f39fa7f9db6c4928c117e8abd1faaeb7cba19b2cacd566a",
        "data/nfl2k5_super_bowl_logos/teams/STL_2001.png": "8bfd3de6c9c804ccfca5b356359e7125475b4040d0730b53da4f47e21ffad1dd",
        "data/nfl2k5_super_bowl_logos/teams/TEN_1999.png": "34ce439c958ffc44f9402d48e4a4ff8f2056bda02933e946a42c634afbc6717e",
        "data/nfl2k5_modern_color_pins.json": "063afffb13de4972a96adf2bfe18646f6a0d403feda765f6c4ef4fe8669b5f52",
        "data/nfl2k5_modern_helmets/geometry.json": "8f620862b01b289f2032d14fac2589bf32b1ec9d4e83b5d3da6c4c9f5ff8684a",
        "data/nfl2k5_modern_helmets/pins.json": "abea0717c88aa103defbc3d6199a3047e6c8cd9106959f6d9a0ff95ec880b655",
        "data/nfl2k5_guardian_cap_nxt/detail.png": "4933042dbdfbad3ba8600a09413f1265eaf0af49063f44460daddfa313a2a8ff",
        "data/nfl2k5_guardian_cap_nxt/geometry.json": "5c5b60eb9ff96e5ebdd7837e5fd4a9b05026b068107387aea0807c848b3bf91b",
        "data/nfl2k5_guardian_cap_nxt/rams.png": "1397d5a63d1dbd86cfb1256b448d3837566b89680266bfc27a8f05cd7912e1fb",
        "data/nfl2k5_helmet_types/detail.png": "a1fb197d73c8e7ddfe53d3ddb3c27e78c3fd362b7254444fd29d98fad2c5c9ed",
        "data/nfl2k5_helmet_types/geometry.json": "8a06eb0735e6fc47e4b0cc1656e55f666663c5f01845d176aa07b720b5d24cd7",
        "data/nfl2k5_super_bowl_patch/geometry.json": "c831d59412734ec9456c4af9e18bb69520cf6eb50ab736d201ce38eea4f5f457",
        "data/nfl2k5_super_bowl_patch/logos.json": "bd92372671cd38ad24688cbe1d0b09ff59070c23ce48189dbbd8d7485f6237cc",
        "data/nfl2k5_modern_helmets/reused_masks.json": "c08c65c9ba9916f62be98b04ad3b1f7d51a24429c410ebc773341b8a08e15e68",
        "data/nfl2k5_player_parts/census.json": "16228739ac713f32759b902ea2fe45621b4661b193df14e93bca20c2abaf28d4",
        "data/nfl2k5_presentation_standalone.json": "69e6589ffbdda17fc3a5f3b9201ffc206bd0c347e54596b38a88cfeb1d454f36",
        "data/nfl2k5_official_marks_catalog.json": "f9c06282de3b882a6c3047ad4f388dfb2171ef6a4ea32c89063ad40891364619",
        "data/nfl2k5_pack_inputs.json": "f33f9dd118b5d191f26739818a7048e50f577670d5a2dcb45108d9aaffeba9a3",
        "data/nfl2k5_head_banks.json": "f6db0f0296ccdee24263e817a8e175305c6e55d844e821e6e342eaa3c96702e3",
        "mod_editor/data/nfl2k5_crib_catalog.v1.json":
            "c78801144df2f070e003ba458c5affa15a52cc00221cc1a3d9983f1fbf172cd8",
        "mod_editor/data/nfl2k5_equipment_chain_pins.v1.json": "1057ef17a6680edf64d83ce563f168e5c6850c63c7b212423d70486838591295",
        "mod_editor/data/nfl2k5_uniform_equipment_export_catalog.v1.json":
            "fa2c9ca9bcc267b6981735347bf6daf6243d6ab8b83fba268804c280cfd94173",
        "reports/specs/nfl2k5_stadium_static_target_catalog.v1.json":
            "f44472856044a5d8a50d18476a4c7af18ef98bcc3f7cf1d567db2b33d5336bfa",
        "reports/specs/nfl2k5_crib_static_position_targets.v1.json":
            "90f955166c8582f7041bd0d936bacbef1f44b3869487f71535acec1caeb44b4f",
    }
    backend_schema = "nfl2k5_visual_mod_project/v1"
    source_sha256 = "7b4b493b9492ecfb353ae97c7243210c8dd4fe1601eb34549eea67ad6ee68bc9"
    max_project_bytes = 64 * 1024 * 1024
    backend_audio_kinds = frozenset({
        "menu_back_audio",
        "audo_audio",
        "ausb_audio",
    })
    audio_exact_inventory_relative = Path(
        "derived/audio-source-pcm-fingerprints-v1.json"
    )
    audio_containment_inventory_relative = Path(
        "derived/audio-source-pcm-containment-v2.json"
    )
    backend_kind_order = (
        "torso",
        "sleeve",
        "pants",
        "live_helmet",
        "live_number_nameplate",
        "team_select",
        "live_face",
        "create_team_field_art",
        "team_identity",
        "player_roster",
        "player_portrait",
        "crib_team_photo",
        "crib_standalone_texture",
        "crib_scene_texture",
        "crib_scene_geometry",
        "play_assignment_route",
        "play_formation_create",
        "play_create",
        "play_formation_link",
        "scorebug_texture",
        "stadium_texture",
        "stadium_geometry",
        "p8_texture",
        "uniform_equipment_texture",
        "unif_color",
        "roster_team_text",
        "roster_player_text",
        "universal_fixed_text",
        "menu_back_audio",
        "audo_audio",
        "ausb_audio",
    )
    backend_known_kinds = frozenset(backend_kind_order)
    selector_fields = [
        {
            "allowed": ", ".join(backend_kind_order),
            "name": "kind",
            "required": True,
        },
        {
            "allowed": "kind-specific canonical selector fields",
            "name": "target",
            "required": True,
        },
    ]

    def __init__(
        self,
        runner: CommandRunner | None = None,
        source_hasher: SourceHasher | None = None,
        workspace: Path | None = None,
        contained_source_validator: ContainedSourceValidator | None = None,
    ):
        self.runner = runner or SubprocessCommandRunner()
        self.workspace = workspace or Path(__file__).resolve().parents[2]
        self.source_hasher = source_hasher or self._hash_source
        self.contained_source_validator = (
            contained_source_validator or _is_supported_nfl2k5_container
        )

    def preflight(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> None:
        emit(ProviderEvent(ProviderStage.PREFLIGHT, "INFO", "Checking typed provider contract"))
        self._validate_capability(request, capability)
        project = self._read_project_header(request.backend_project)
        authorized_kinds = self._registry_authorized_kinds(capability)
        project_kinds = {
            edit.get("kind")
            for edit in project["edits"]
            if isinstance(edit, dict) and isinstance(edit.get("kind"), str)
        }
        if len(project_kinds) == 0 or any(
            not isinstance(edit, dict) or not isinstance(edit.get("kind"), str)
            for edit in project["edits"]
        ):
            raise ProviderError("Unified project edits need string kind fields")
        unauthorized = project_kinds - authorized_kinds
        if unauthorized:
            raise ProviderError(
                "Unified project uses backend kinds not authorized by the capability registry: "
                + ", ".join(sorted(unauthorized))
            )
        if project_kinds & self.backend_audio_kinds:
            self._private_audio_argv(request)
        emit(
            ProviderEvent(
                ProviderStage.PREFLIGHT,
                "INFO",
                f"Canonical unified project has {len(project['edits'])} edit(s)",
            )
        )
        source_path = self._regular_non_symlink(Path(request.source.selected_path), "source XISO")
        if (
            not request.source.recognized
            or request.source.detected_game != GameId.NFL2K5.value
            or request.source.fingerprint_id != "nfl2k5-usa-retail-xiso"
            or request.source.kind != "xiso"
        ):
            raise ProviderError(
                "Typed build requires the recognized NFL 2K5 USA retail XISO"
            )
        try:
            inspected_path = Path(request.source.inspected_path).resolve(strict=True)
        except (FileNotFoundError, OSError) as exc:
            raise ProviderError("Recognized source inspection path is no longer available") from exc
        if inspected_path != source_path:
            raise ProviderError("Source inspection path does not match the selected XISO")
        self._validate_outputs(request)
        progress_bucket = -1

        def hash_progress(completed: int, total: int) -> None:
            nonlocal progress_bucket
            bucket = 10 if total == 0 else min(10, (completed * 10) // total)
            if bucket != progress_bucket:
                progress_bucket = bucket
                emit(
                    ProviderEvent(
                        ProviderStage.PREFLIGHT,
                        "INFO",
                        f"Read-only source recheck {bucket * 10}%",
                    )
                )

        digest, size = self.source_hasher(source_path, hash_progress)
        if digest != request.source.sha256:
            raise ProviderError("Source XISO changed after editor recognition")
        if size != request.source.size:
            raise ProviderError("Source XISO size changed after editor recognition")
        if (
            digest != self.source_sha256
            and not self.contained_source_validator(source_path)
        ):
            raise ProviderError(
                "Source XISO no longer contains the reviewed NFL 2K5 USA default.xbe"
            )
        emit(ProviderEvent(ProviderStage.PREFLIGHT, "INFO", "Preflight gates passed"))

    def validate(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        result = self._run("validate", request, ProviderStage.VALIDATE, emit)
        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ProviderError("Typed validator did not return its canonical JSON report") from exc
        if (
            report.get("schema") != self.backend_schema
            or report.get("schema_and_png_pins_valid") is not True
        ):
            raise ProviderError("Typed validator report did not prove schema and input pins")
        return result

    def build(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        result = self._run("build", request, ProviderStage.BUILD, emit)
        if "NFL2K5_VISUAL_MOD_BUILD_PASS" not in result.stdout:
            raise ProviderError("Typed backend exited without its build success marker")
        return result

    def verify(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        result = self._run("verify", request, ProviderStage.VERIFY, emit)
        if "NFL2K5_VISUAL_MOD_VERIFY_PASS" not in result.stdout:
            raise ProviderError("Independent verifier exited without its success marker")
        return result

    def _run(
        self,
        command: str,
        request: ProviderRequest,
        stage: ProviderStage,
        emit: ProviderEventCallback,
    ) -> ProviderCommandResult:
        with _pinned_execution_bundle(
            self.workspace,
            {**self.module_pins, **self.data_pins},
            self.backend_module,
            "NFL unified visual backend",
        ) as module:
            argv = [
                sys.executable,
                os.fspath(module),
                command,
                "--project",
                os.fspath(request.backend_project),
            ]
            if command != "validate":
                argv.extend(
                    [
                        "--source-xiso",
                        os.fspath(request.source.selected_path),
                        "--output-xiso",
                        os.fspath(request.output_xiso),
                        "--manifest",
                        os.fspath(request.manifest),
                        "--artifact-dir",
                        os.fspath(request.artifact_dir),
                    ]
                )
                project = self._read_project_header(request.backend_project)
                project_kinds = {
                    edit["kind"] for edit in project["edits"]
                    if isinstance(edit, dict) and isinstance(edit.get("kind"), str)
                }
                if project_kinds & self.backend_audio_kinds:
                    argv.extend(self._private_audio_argv(request))
            emit(ProviderEvent(stage, "INFO", f"Starting typed {command} provider"))
            result = self.runner.run(argv, self.workspace, stage, emit)
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip().splitlines()
            tail = " | ".join(details[-5:]) if details else "no diagnostic output"
            raise ProviderError(f"Typed {command} failed with exit {result.returncode}: {tail}")
        return result

    def _validate_capability(self, request: ProviderRequest, capability: Capability) -> None:
        backend = capability.raw.get("backend", {})
        gui = capability.raw.get("gui", {})
        pins = capability.raw.get("source_container", {}).get("hash_pins", [])
        fields = capability.raw.get("selectors", {}).get("fields", [])
        if (
            request.capability_id not in self.capability_ids
            or capability.capability_id != request.capability_id
            or request.game != GameId.NFL2K5
            or capability.game != GameId.NFL2K5
            or capability.classification != Classification.OFFLINE_WRITER_PROVED
            or capability.raw.get("classification")
            != Classification.OFFLINE_WRITER_PROVED.value
            or backend
            != {
                "command": self.backend_command,
                "module": self.backend_module,
                "operation": "write",
            }
            or gui.get("expose") is not True
            or gui.get("mode") != "edit"
            or pins != [self.source_sha256]
            or fields != self.selector_fields
        ):
            raise ProviderError("Capability registry does not authorize this typed provider")
        if self.module_pins.get(self.backend_module) != self.backend_module_sha256:
            raise ProviderError("Allowlisted unified backend hash pin is inconsistent")
        _validate_pin_set(self.workspace, self.module_pins, "NFL unified visual backend")
        _validate_pin_set(self.workspace, self.data_pins, "NFL unified visual data")

    def _read_project_header(self, path: Path) -> dict:
        try:
            supplied = path.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(f"unified backend project does not exist: {path}") from exc
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
        ):
            raise ProviderError(
                "unified backend project must be a singly-linked, non-symlink regular file"
            )
        resolved = path.resolve(strict=True)
        size = supplied.st_size
        if not 0 < size <= self.max_project_bytes:
            raise ProviderError("Unified backend project size is outside the allowed range")
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            identity = (opened.st_dev, opened.st_ino)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1
                or identity != (supplied.st_dev, supplied.st_ino)
                or opened.st_size != size
            ):
                raise ProviderError("Unified backend project changed before preflight read")
            chunks: list[bytes] = []
            remaining = size
            while remaining:
                chunk = os.read(descriptor, min(1024 * 1024, remaining))
                if not chunk:
                    raise ProviderError("Unified backend project shortened during preflight")
                chunks.append(chunk)
                remaining -= len(chunk)
            if os.read(descriptor, 1):
                raise ProviderError("Unified backend project grew during preflight")
            current = resolved.stat(follow_symlinks=False)
            if (
                current.st_nlink != 1
                or (current.st_dev, current.st_ino, current.st_size) != (*identity, size)
            ):
                raise ProviderError("Unified backend project pathname changed during preflight")
            payload = b"".join(chunks)
        finally:
            os.close(descriptor)
        try:
            value = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ProviderError("Unified backend project is invalid JSON") from exc
        canonical = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
        if (
            payload != canonical
            or not isinstance(value, dict)
            or set(value) != {"schema", "purpose", "edits"}
            or value.get("schema") != self.backend_schema
            or not isinstance(value.get("purpose"), str)
            or not value["purpose"]
            or not isinstance(value.get("edits"), list)
            or not value["edits"]
        ):
            raise ProviderError("Unified backend project header/schema is not canonical v1")
        return value

    def _registry_authorized_kinds(self, capability: Capability) -> frozenset[str]:
        fields = capability.raw.get("selectors", {}).get("fields", [])
        if fields != self.selector_fields:
            raise ProviderError("Unified capability has no exact registry kind allowlist")
        return self.backend_known_kinds

    def _private_audio_argv(self, request: ProviderRequest) -> tuple[str, ...]:
        """Return backend-owned private safety inputs for one audio build.

        These paths are never accepted from the shareable project document.
        The caller must bind all three from its already-indexed private source
        cache; the backend then reopens and independently authenticates them.
        """

        supplied = (
            request.source_cache_root,
            request.audio_exact_inventory,
            request.audio_containment_inventory,
        )
        if any(value is None for value in supplied):
            raise ProviderError(
                "Audio projects need the indexed game's three private safety "
                "inputs (source cache, exact-origin inventory, and containment "
                "inventory). Reopen the game in 2K5 Mod Studio, let Audio "
                "preparation finish, and build again."
            )
        root_value, exact_value, containment_value = supplied
        if not all(isinstance(value, Path) for value in supplied):
            raise ProviderError("Private audio safety inputs must be local paths")
        assert isinstance(root_value, Path)
        assert isinstance(exact_value, Path)
        assert isinstance(containment_value, Path)

        requested_root = root_value.expanduser()
        try:
            root_info = requested_root.lstat()
            root = requested_root.resolve(strict=True)
        except (FileNotFoundError, OSError) as exc:
            raise ProviderError(
                "The private audio source cache is missing; reopen the game in "
                "2K5 Mod Studio and let Audio preparation finish."
            ) from exc
        if (
            not platform_compat.is_canonical_absolute_path(requested_root, root)
            or not stat.S_ISDIR(root_info.st_mode)
            or stat.S_ISLNK(root_info.st_mode)
        ):
            raise ProviderError(
                "The private audio source-cache path is not a canonical local directory"
            )

        expected_exact = root / self.audio_exact_inventory_relative
        expected_containment = root / self.audio_containment_inventory_relative
        resolved: list[Path] = []
        for supplied_path, expected_path, label in (
            (exact_value, expected_exact, "exact-origin inventory"),
            (containment_value, expected_containment, "containment inventory"),
        ):
            candidate = supplied_path.expanduser()
            if not platform_compat.is_canonical_absolute_path(candidate, expected_path):
                raise ProviderError(
                    f"Private audio {label} is not the canonical file in this source cache"
                )
            actual = self._regular_non_symlink(candidate, f"private audio {label}")
            if actual != expected_path:
                raise ProviderError(
                    f"Private audio {label} escapes its canonical source cache"
                )
            resolved.append(actual)

        return (
            "--source-cache-root",
            os.fspath(root),
            "--audio-exact-inventory",
            os.fspath(resolved[0]),
            "--audio-containment-inventory",
            os.fspath(resolved[1]),
        )

    def _validate_outputs(self, request: ProviderRequest) -> None:
        paths = (request.output_xiso, request.manifest, request.artifact_dir)
        canonical: list[Path] = []
        for path in paths:
            requested = path.expanduser()
            if not requested.is_absolute():
                requested = Path.cwd() / requested
            if os.path.lexists(requested):
                raise OutputRefusedError(f"Typed provider output already exists: {requested}")
            parent = requested.parent
            try:
                parent_stat = parent.lstat()
            except FileNotFoundError as exc:
                raise OutputRefusedError(f"Typed provider output parent is missing: {parent}") from exc
            if not stat.S_ISDIR(parent_stat.st_mode) or stat.S_ISLNK(parent_stat.st_mode):
                raise OutputRefusedError("Typed provider output parent must be a non-symlink directory")
            canonical.append(requested.resolve(strict=False))
        if len(set(canonical)) != 3:
            raise OutputRefusedError("Typed provider output, manifest, and artifacts must be distinct")
        protected = {
            Path(request.source.selected_path).resolve(strict=True),
            request.backend_project.resolve(strict=True),
        }
        if any(path in protected for path in canonical):
            raise OutputRefusedError("Typed provider outputs cannot replace source or project inputs")

    @staticmethod
    def _regular_non_symlink(path: Path, label: str) -> Path:
        try:
            supplied = path.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(f"{label} does not exist: {path}") from exc
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
        ):
            raise ProviderError(f"{label} must be a singly-linked, non-symlink regular file")
        return path.resolve(strict=True)

    @staticmethod
    def _hash_source(
        path: Path, progress: Callable[[int, int], None] | None
    ) -> tuple[str, int]:
        supplied = path.lstat()
        total = supplied.st_size
        completed = 0
        digest = hashlib.sha256()
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            identity = (opened.st_dev, opened.st_ino)
            if (
                not stat.S_ISREG(opened.st_mode)
                or stat.S_ISLNK(supplied.st_mode)
                or supplied.st_nlink != 1
                or opened.st_nlink != 1
                or opened.st_size != total
                or identity != (supplied.st_dev, supplied.st_ino)
            ):
                raise ProviderError("Source XISO changed before read-only recheck")
            while True:
                block = os.read(descriptor, 16 * 1024 * 1024)
                if not block:
                    break
                digest.update(block)
                completed += len(block)
                if progress:
                    progress(completed, total)
            current = os.fstat(descriptor)
            pathname = path.lstat()
            if (
                current.st_size != total
                or current.st_nlink != 1
                or completed != total
                or (current.st_dev, current.st_ino) != identity
                or (pathname.st_dev, pathname.st_ino, pathname.st_size)
                != (opened.st_dev, opened.st_ino, total)
                or pathname.st_nlink != 1
            ):
                raise ProviderError("Source XISO changed during read-only recheck")
        finally:
            os.close(descriptor)
        return digest.hexdigest(), total


class Nfl2k5ScorebugProvider:
    """Typed scorebug recipe -> copied XISO -> independent verifier."""

    provider_id = "nfl2k5-scorebug-v1"
    capability_ids = frozenset({"nfl2k5.scorebug_presentation.inventory"})
    backend_module = "tools/nfl2k5_scorebug_mod_project.py"
    backend_module_sha256 = "98b3b656d9101afbed60b42f4390dcb50536e1202632553b8c099088e077f60a"
    module_pins: Mapping[str, str] = {
        backend_module: backend_module_sha256,
        "tools/nfl_outer.py": "0f27ac4157f13704e4303dbf2e146427cc56d1d910a3e242fac4081a04d9ee6d",
        "tools/nfl_scene_probe.py": "851841d8474dbd2e8be098a9c84537057fcc9ced9d4d74669e2b808e00d71450",
        "tools/nfl_scorebug_png_import.py": "0dbef5f87476633d91ebea19aeb86451dd5ac434743ef80a5a694cf4e3975440",
        "tools/nfl_tset_png_import.py": "b578ea8774d2b9b69581d766faabad12dedc0dc3e222217d87a1666d1a9f43b4",
        "tools/nfl_txtr.py": "69b80e03689ec43b2141a40dbd4d6d9aabd67efa531d4bbf8c9e405ca13355e1",
        "tools/nfl_uniform_color_xiso_direct_patch.py": "bbd4f5147d19afe3ad3ff0079c5bc0693108b58956bed74444c659718aef4ceb",
        "tools/nfl_uniform_inventory.py": "f2fc4ee3fad2c7eff0e2ca669c7f2642cea38a8c4d5cafb6d17a9c0b6e042740",
        "mod_editor/core/responsive_json.py": "7fb0241f333733941dab16032bbcd1310fa85a46f850a7d774273ff68dccb18c",
        "tools/xbe_info.py": "c7843c317a7ec022bc22ee6266b96d856b57233af2d6baa71ec071a94212e0ef",
    }
    recipe_schema_file = "mod_editor/data/nfl2k5_scorebug_mod_project.schema.json"
    recipe_schema_file_sha256 = "2e213dc7448f34f40da2f9ab4cc2a1ccd9b4412390939411c12f231d11d81277"
    backend_schema = "nfl2k5_scorebug_mod_project/v1"
    source_sha256 = "7b4b493b9492ecfb353ae97c7243210c8dd4fe1601eb34549eea67ad6ee68bc9"
    source_size = 6_300_499_968
    max_project_bytes = 64 * 1024
    max_png_bytes = 32 * 1024 * 1024
    target_names = ("score_buga", "shield_espn", "digital_font")
    target_dimensions = {
        "score_buga": (64, 64),
        "shield_espn": (128, 64),
        "digital_font": (128, 128),
    }
    source_pin = {
        "canonical_index_sha256": "34e5665bc53c393ef978b505e0f1d28d457915ba193f96c3a6113ff4b08b8b3d",
        "canonical_index_size": 193_710_080,
        "default_xbe_sha256": "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9",
        "default_xbe_size": 11_948_032,
        "scorebug_audit_sha256": "57bcbb1c0ff8e6c2376565365aba523e4c2fe8cdb66d3a7058daa84993c2ccd1",
        "scorebug_audit_size": 46_512,
        "xiso_sha256": source_sha256,
        "xiso_size": source_size,
    }
    _sha256_re = re.compile(r"^[0-9a-f]{64}$")

    def __init__(
        self,
        runner: CommandRunner | None = None,
        source_hasher: SourceHasher | None = None,
        workspace: Path | None = None,
        contained_source_validator: ContainedSourceValidator | None = None,
    ):
        self.runner = runner or SubprocessCommandRunner()
        self.workspace = workspace or Path(__file__).resolve().parents[2]
        self.source_hasher = source_hasher or Nfl2k5UnifiedVisualProvider._hash_source
        self.contained_source_validator = (
            contained_source_validator or _is_supported_nfl2k5_container
        )

    def preflight(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> None:
        emit(ProviderEvent(ProviderStage.PREFLIGHT, "INFO", "Checking typed scorebug contract"))
        self._validate_capability(request, capability)
        project = self._read_project(request.backend_project)
        pngs = self._pin_project_pngs(project)
        source = self._source_xiso(request)
        self._validate_outputs(request, source, project["path"], pngs)
        progress_bucket = -1

        def progress(completed: int, total: int) -> None:
            nonlocal progress_bucket
            bucket = 10 if total == 0 else min(10, (completed * 10) // total)
            if bucket != progress_bucket:
                progress_bucket = bucket
                emit(
                    ProviderEvent(
                        ProviderStage.PREFLIGHT,
                        "INFO",
                        f"Read-only scorebug source recheck {bucket * 10}%",
                    )
                )

        digest, size = self.source_hasher(source, progress)
        if digest != request.source.sha256 or size != request.source.size:
            raise ProviderError("Scorebug source changed after editor recognition")
        if (
            digest != self.source_sha256
            and not self.contained_source_validator(source)
        ):
            raise ProviderError(
                "Scorebug source no longer contains the reviewed NFL 2K5 USA default.xbe"
            )
        emit(
            ProviderEvent(
                ProviderStage.PREFLIGHT,
                "INFO",
                f"Canonical scorebug project has {len(project['value']['edits'])} edit(s)",
            )
        )

    def validate(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        project = self._read_project(request.backend_project)
        result = self._run("validate", request, ProviderStage.VALIDATE, emit)
        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ProviderError("Scorebug validator did not return its canonical JSON report") from exc
        edits = project["value"]["edits"]
        targets = [edit["target"] for edit in edits]
        expected_dimensions = {
            target: {
                "width": self.target_dimensions[target][0],
                "height": self.target_dimensions[target][1],
            }
            for target in targets
        }
        expected_keys = {
            "edit_count",
            "project_path",
            "project_sha256",
            "schema",
            "source_pins_valid",
            "strict_importers_passed",
            "targets",
            "target_dimensions",
        }
        if (
            not isinstance(report, dict)
            or set(report) != expected_keys
            or report.get("schema") != self.backend_schema
            or type(report.get("edit_count")) is not int
            or report["edit_count"] != len(edits)
            or report.get("project_path") != os.fspath(project["path"])
            or report.get("project_sha256") != hashlib.sha256(project["payload"]).hexdigest()
            or report.get("source_pins_valid") is not True
            or report.get("strict_importers_passed") is not True
            or report.get("targets") != targets
            or report.get("target_dimensions") != expected_dimensions
        ):
            raise ProviderError("Scorebug validator report did not prove the canonical recipe and pins")
        return result

    def build(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        result = self._run("build", request, ProviderStage.BUILD, emit)
        if "NFL2K5_SCOREBUG_MOD_BUILD_PASS" not in result.stdout:
            raise ProviderError("Scorebug writer exited without its build success marker")
        return result

    def verify(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        result = self._run("verify", request, ProviderStage.VERIFY, emit)
        if "NFL2K5_SCOREBUG_MOD_VERIFY_PASS" not in result.stdout:
            raise ProviderError("Independent scorebug verifier exited without its success marker")
        return result

    def _run(
        self,
        command: str,
        request: ProviderRequest,
        stage: ProviderStage,
        emit: ProviderEventCallback,
    ) -> ProviderCommandResult:
        with _pinned_execution_bundle(
            self.workspace,
            self.module_pins,
            self.backend_module,
            "NFL scorebug backend",
        ) as module:
            argv = [
                sys.executable,
                os.fspath(module),
                command,
                "--project",
                os.fspath(request.backend_project),
            ]
            if command != "validate":
                argv.extend(
                    [
                        "--source-xiso",
                        os.fspath(request.source.selected_path),
                        "--output-xiso",
                        os.fspath(request.output_xiso),
                        "--manifest",
                        os.fspath(request.manifest),
                        "--artifact-dir",
                        os.fspath(request.artifact_dir),
                    ]
                )
            emit(ProviderEvent(stage, "INFO", f"Starting typed scorebug {command} provider"))
            result = self.runner.run(argv, self.workspace, stage, emit)
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip().splitlines()
            tail = " | ".join(details[-5:]) if details else "no diagnostic output"
            raise ProviderError(
                f"Typed scorebug {command} failed with exit {result.returncode}: {tail}"
            )
        return result

    def _validate_capability(self, request: ProviderRequest, capability: Capability) -> None:
        backend = capability.raw.get("backend", {})
        gui = capability.raw.get("gui", {})
        pins = capability.raw.get("source_container", {}).get("hash_pins", [])
        fields = capability.raw.get("selectors", {}).get("fields", [])
        if (
            request.capability_id not in self.capability_ids
            or capability.capability_id != request.capability_id
            or request.game != GameId.NFL2K5
            or capability.game != GameId.NFL2K5
            or capability.classification != Classification.OFFLINE_WRITER_PROVED
            or backend.get("operation") != "write"
            or backend.get("module") != self.backend_module
            or gui.get("expose") is not True
            or gui.get("mode") != "edit"
            or pins != [self.source_sha256]
            or fields
            != [
                {
                    "allowed": ", ".join(self.target_names),
                    "name": "target",
                    "required": True,
                }
            ]
            or capability.accepted_extensions != (".png",)
        ):
            raise ProviderError("Capability registry does not exactly authorize the scorebug provider")
        if self.module_pins.get(self.backend_module) != self.backend_module_sha256:
            raise ProviderError("Allowlisted scorebug backend hash changed")
        _validate_pin_set(self.workspace, self.module_pins, "NFL scorebug backend")
        _read_pinned_payload(
            self.workspace,
            self.recipe_schema_file,
            self.recipe_schema_file_sha256,
            "NFL scorebug recipe schema",
        )

    def _pinned_backend(self) -> Path:
        _read_pinned_payload(
            self.workspace,
            self.backend_module,
            self.backend_module_sha256,
            "scorebug backend",
        )
        return (self.workspace / self.backend_module).resolve(strict=True)

    def _read_project(self, path: Path) -> dict[str, object]:
        try:
            supplied = path.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(f"Scorebug project does not exist: {path}") from exc
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
            or not 0 < supplied.st_size <= self.max_project_bytes
        ):
            raise ProviderError(
                "Scorebug project must be a small, singly-linked, non-symlink regular file"
            )
        resolved = path.resolve(strict=True)
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            identity = (opened.st_dev, opened.st_ino)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1
                or identity != (supplied.st_dev, supplied.st_ino)
                or opened.st_size != supplied.st_size
            ):
                raise ProviderError("Scorebug project changed before preflight read")
            chunks: list[bytes] = []
            remaining = opened.st_size
            while remaining:
                chunk = os.read(descriptor, remaining)
                if not chunk:
                    raise ProviderError("Scorebug project shortened during preflight")
                chunks.append(chunk)
                remaining -= len(chunk)
            if os.read(descriptor, 1):
                raise ProviderError("Scorebug project grew during preflight")
            current = resolved.stat(follow_symlinks=False)
            if (
                current.st_nlink != 1
                or (current.st_dev, current.st_ino, current.st_size)
                != (*identity, opened.st_size)
            ):
                raise ProviderError("Scorebug project pathname changed during preflight")
            payload = b"".join(chunks)
        finally:
            os.close(descriptor)
        try:
            value = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderError("Scorebug project is invalid UTF-8 JSON") from exc
        canonical = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
        if (
            payload != canonical
            or not isinstance(value, dict)
            or set(value) != {"schema", "purpose", "source", "edits"}
            or value.get("schema") != self.backend_schema
            or not isinstance(value.get("purpose"), str)
            or not 0 < len(value["purpose"]) <= 4096
            or "\0" in value["purpose"]
            or value.get("source") != self.source_pin
            or not isinstance(value.get("edits"), list)
            or not 1 <= len(value["edits"]) <= len(self.target_names)
        ):
            raise ProviderError("Scorebug project is not canonical typed v1 JSON")
        names: list[str] = []
        for edit in value["edits"]:
            if (
                not isinstance(edit, dict)
                or set(edit) != {"target", "png", "png_size", "png_sha256"}
                or not isinstance(edit.get("target"), str)
                or edit["target"] not in self.target_names
                or not isinstance(edit.get("png"), str)
                or not edit["png"]
                or "\0" in edit["png"]
                or type(edit.get("png_size")) is not int
                or not 0 < edit["png_size"] <= self.max_png_bytes
                or not isinstance(edit.get("png_sha256"), str)
                or self._sha256_re.fullmatch(edit["png_sha256"]) is None
            ):
                raise ProviderError("Scorebug project has an invalid edit record")
            names.append(edit["target"])
        if len(names) != len(set(names)):
            raise ProviderError("Each scorebug target may appear at most once")
        return {"path": resolved, "payload": payload, "value": value}

    def _pin_project_pngs(self, project: dict[str, object]) -> tuple[Path, ...]:
        value = project["value"]
        project_path = project["path"]
        assert isinstance(value, dict) and isinstance(project_path, Path)
        result: list[Path] = []
        for edit in value["edits"]:
            png = Path(edit["png"])
            if not png.is_absolute():
                png = project_path.parent / png
            try:
                supplied = png.lstat()
            except FileNotFoundError as exc:
                raise ProviderError(f"Scorebug PNG does not exist: {png}") from exc
            if (
                not stat.S_ISREG(supplied.st_mode)
                or stat.S_ISLNK(supplied.st_mode)
                or supplied.st_nlink != 1
                or supplied.st_size != edit["png_size"]
                or not 0 < supplied.st_size <= self.max_png_bytes
            ):
                raise ProviderError("Scorebug PNG type or size differs from its project pin")
            resolved = png.resolve(strict=True)
            descriptor = os.open(
                resolved,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
            )
            try:
                opened = os.fstat(descriptor)
                identity = (opened.st_dev, opened.st_ino)
                if (
                    not stat.S_ISREG(opened.st_mode)
                    or opened.st_nlink != 1
                    or identity != (supplied.st_dev, supplied.st_ino)
                    or opened.st_size != supplied.st_size
                ):
                    raise ProviderError("Scorebug PNG changed before preflight read")
                digest = hashlib.sha256()
                remaining = opened.st_size
                while remaining:
                    block = os.read(descriptor, min(1024 * 1024, remaining))
                    if not block:
                        raise ProviderError("Scorebug PNG shortened during preflight")
                    digest.update(block)
                    remaining -= len(block)
                if os.read(descriptor, 1):
                    raise ProviderError("Scorebug PNG grew during preflight")
                current = resolved.stat(follow_symlinks=False)
                if (
                    current.st_nlink != 1
                    or (current.st_dev, current.st_ino, current.st_size)
                    != (*identity, opened.st_size)
                ):
                    raise ProviderError("Scorebug PNG pathname changed during preflight")
            finally:
                os.close(descriptor)
            if digest.hexdigest() != edit["png_sha256"]:
                raise ProviderError("Scorebug PNG SHA-256 differs from its project pin")
            result.append(resolved)
        if len(result) != len(set(result)) or project_path in result:
            raise ProviderError("Scorebug project PNG inputs must be distinct regular files")
        return tuple(result)

    def _source_xiso(self, request: ProviderRequest) -> Path:
        source = Path(request.source.selected_path)
        if (
            not request.source.recognized
            or request.source.detected_game != GameId.NFL2K5.value
            or request.source.fingerprint_id != "nfl2k5-usa-retail-xiso"
            or request.source.kind != "xiso"
        ):
            raise ProviderError(
                "Typed scorebug build requires the recognized NFL 2K5 USA retail XISO"
            )
        resolved = Nfl2k5UnifiedVisualProvider._regular_non_symlink(source, "source XISO")
        if Path(request.source.inspected_path).resolve(strict=True) != resolved:
            raise ProviderError("Scorebug source inspection path does not match the selected XISO")
        return resolved

    def _validate_outputs(
        self,
        request: ProviderRequest,
        source: Path,
        project: Path,
        pngs: tuple[Path, ...],
    ) -> None:
        paths = (request.output_xiso, request.manifest, request.artifact_dir)
        canonical: list[Path] = []
        for path in paths:
            requested = path.expanduser()
            if not requested.is_absolute():
                requested = Path.cwd() / requested
            if os.path.lexists(requested):
                raise OutputRefusedError(f"Typed scorebug provider output already exists: {requested}")
            try:
                parent = requested.parent.lstat()
            except FileNotFoundError as exc:
                raise OutputRefusedError(
                    f"Typed scorebug provider output parent is missing: {requested.parent}"
                ) from exc
            if not stat.S_ISDIR(parent.st_mode) or stat.S_ISLNK(parent.st_mode):
                raise OutputRefusedError(
                    "Typed scorebug output parent must be a non-symlink directory"
                )
            canonical.append(requested.resolve(strict=False))
        if len(set(canonical)) != 3:
            raise OutputRefusedError(
                "Scorebug output XISO, manifest, and artifact directory must be distinct"
            )
        protected = {source.resolve(strict=True), project.resolve(strict=True), *pngs}
        if any(path in protected for path in canonical):
            raise OutputRefusedError(
                "Scorebug provider outputs cannot replace source, project, or PNG inputs"
            )


class Apf2k8JerseyColorProvider:
    """Typed APF asset-index recipe -> copied 0A -> independent verifier."""

    provider_id = "apf2k8-jersey-color-v1"
    capability_ids = frozenset({"apf2k8.uniforms.jersey_00_23"})
    backend_module = "tools/apf_jersey_family_patch.py"
    backend_module_sha256 = "4af9b5258406c2151e033aab475ef6216e081daa26b1cde18130bcd68ef593b9"
    verifier_module = "tools/apf_jersey_family_verify.py"
    verifier_module_sha256 = "3509315eb7c5b95e892eab150453c7881235bd62adc00c626ea54f1451006f5d"
    module_pins: Mapping[str, str] = {
        "mod_editor/core/platform_compat.py": "2a6ecc781fa41534ccd947caab663d17610b0757029e37ec71abaef2e49db887",
        "tools/apf_inner.py": "4175688c9df2cb8d8253f5b4d08570a3a3486cb9856d000a4146e5a952982847",
        backend_module: backend_module_sha256,
        verifier_module: verifier_module_sha256,
        "tools/apf_outer.py": "e9ce600393f9c9f6b372bb385e9486a655167bf6cc9ef256cc96c8439957cd31",
        "tools/apf_room.py": "80a3de8ecae44553d35aa81acc6937c5be05af18c4b19ba1af0a07d104ea18c0",
        "tools/apf_texture_patch.py": "5a1463ede67b903a38ade270eba8af2d9238a623d856ad9d19d6dc5bde208801",
        "tools/apf_uniform_mip_patch.py": "dd7fc586412a9d7cc2c3f8c5500a2e9940824e9aa18eab7b86630e12e99e2bc7",
        "tools/apf_xenos_mip_layout.py": "ec07ea62ad67b3fff7e92fb8779c0cf85f65bc9f196c39b374dd19455619f9d7",
    }
    recipe_schema_file = "mod_editor/apf_jersey_recipe.schema.json"
    recipe_schema_file_sha256 = "d883af2ba6f0afe1b27e98911864a8bab6208f83085908518d4b7dfba578d36e"
    recipe_schema = "apf2k8_jersey_color_recipe/v1"
    source_sha256 = "dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e"
    max_recipe_bytes = 64 * 1024
    max_png_bytes = 64 * 1024 * 1024
    asset_label = "jersey"
    png_dimensions = (1024, 1024)
    png_fully_opaque = False
    png_blue_zero = False
    channels_semantics_named = True
    build_success_marker = "APF_JERSEY_FAMILY_PATCH_PASS"
    verify_success_marker = "APF_JERSEY_FAMILY_VERIFY_PASS"

    def __init__(
        self,
        runner: CommandRunner | None = None,
        source_hasher: SourceHasher | None = None,
        workspace: Path | None = None,
    ):
        self.runner = runner or SubprocessCommandRunner()
        self.workspace = workspace or Path(__file__).resolve().parents[2]
        self.source_hasher = source_hasher or Nfl2k5UnifiedVisualProvider._hash_source

    def preflight(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> None:
        emit(ProviderEvent(
            ProviderStage.PREFLIGHT,
            "INFO",
            f"Checking typed APF {self.asset_label} contract",
        ))
        self._validate_capability(request, capability)
        recipe = self._read_recipe(request.backend_project)
        self._validate_png(recipe["png"])
        source = self._source_0a(request)
        self._validate_outputs(request, source, recipe["png"])
        progress_bucket = -1

        def progress(completed: int, total: int) -> None:
            nonlocal progress_bucket
            bucket = 10 if total == 0 else min(10, (completed * 10) // total)
            if bucket != progress_bucket:
                progress_bucket = bucket
                emit(
                    ProviderEvent(
                        ProviderStage.PREFLIGHT,
                        "INFO",
                        f"Read-only APF 0A recheck {bucket * 10}%",
                    )
                )

        digest, size = self.source_hasher(source, progress)
        if digest != self.source_sha256 or digest != request.source.sha256:
            raise ProviderError("APF 0A changed or does not match the pinned retail SHA-256")
        if size != request.source.size:
            raise ProviderError("APF 0A size changed after editor recognition")
        emit(
            ProviderEvent(
                ProviderStage.PREFLIGHT,
                "INFO",
                f"APF {self.asset_label} asset {recipe['asset_index']} and "
                f"{self.png_dimensions[0]}x{self.png_dimensions[1]} RGBA PNG passed preflight",
            )
        )

    def validate(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        module = self.workspace / self.verifier_module
        argv = (
            sys.executable,
            os.fspath(module),
            "validate-recipe",
            "--recipe",
            os.fspath(request.backend_project),
        )
        result = self._run(argv, ProviderStage.VALIDATE, emit)
        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                f"APF {self.asset_label} recipe validator did not return canonical JSON"
            ) from exc
        if (
            report.get("schema") != self.recipe_schema
            or report.get("recipe_valid") is not True
            or report.get("png_dimensions") != list(self.png_dimensions)
            or report.get("png_mode") != "RGBA"
            or (
                self.png_fully_opaque
                and report.get("png_fully_opaque") is not True
            )
            or (
                self.png_blue_zero
                and report.get("png_blue_zero") is not True
            )
            or (
                self.png_blue_zero
                and report.get("png_alpha_255") is not True
            )
            or (
                not self.channels_semantics_named
                and report.get("channel_semantics_named") is not False
            )
            or type(report.get("asset_index")) is not int
            or not 0 <= report["asset_index"] <= 23
        ):
            raise ProviderError(
                f"APF {self.asset_label} recipe validator did not prove the typed recipe/PNG contract"
            )
        return result

    def build(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        recipe = self._read_recipe(request.backend_project)
        source = self._source_0a(request)
        module = self.workspace / self.backend_module
        argv = (
            sys.executable,
            os.fspath(module),
            "--index",
            os.fspath(source),
            "--asset-index",
            str(recipe["asset_index"]),
            "--png",
            os.fspath(recipe["png"]),
            "--output-volume",
            os.fspath(request.output_xiso),
            "--manifest",
            os.fspath(request.manifest),
        )
        result = self._run(argv, ProviderStage.BUILD, emit)
        if self.build_success_marker not in result.stdout:
            raise ProviderError(
                f"APF {self.asset_label} writer exited without its build success marker"
            )
        return result

    def verify(
        self, request: ProviderRequest, capability: Capability, emit: ProviderEventCallback
    ) -> ProviderCommandResult:
        source = self._source_0a(request)
        module = self.workspace / self.verifier_module
        argv = (
            sys.executable,
            os.fspath(module),
            "verify",
            "--recipe",
            os.fspath(request.backend_project),
            "--source-0a",
            os.fspath(source),
            "--output-0a",
            os.fspath(request.output_xiso),
            "--manifest",
            os.fspath(request.manifest),
            "--artifact-dir",
            os.fspath(request.artifact_dir),
        )
        result = self._run(argv, ProviderStage.VERIFY, emit)
        if self.verify_success_marker not in result.stdout:
            raise ProviderError(
                f"Independent APF {self.asset_label} verifier exited without its success marker"
            )
        return result

    def _run(
        self,
        argv: Sequence[str],
        stage: ProviderStage,
        emit: ProviderEventCallback,
    ) -> ProviderCommandResult:
        if len(argv) < 2:
            raise ProviderError("Typed APF provider argv has no allowlisted entry module")
        try:
            relative = (
                Path(argv[1])
                .resolve(strict=False)
                .relative_to(self.workspace.resolve(strict=True))
                .as_posix()
            )
        except (OSError, ValueError) as exc:
            raise ProviderError("Typed APF provider entry module is outside the workspace") from exc
        if relative not in {self.backend_module, self.verifier_module}:
            raise ProviderError("Typed APF provider entry module is not allowlisted for this route")
        with _pinned_execution_bundle(
            self.workspace,
            self.module_pins,
            relative,
            f"APF {self.asset_label} backend",
        ) as module:
            fixed = (os.fspath(argv[0]), os.fspath(module), *map(os.fspath, argv[2:]))
            emit(
                ProviderEvent(
                    stage,
                    "INFO",
                    f"Starting typed APF {stage.value.lower()} provider",
                )
            )
            result = self.runner.run(fixed, self.workspace, stage, emit)
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip().splitlines()
            tail = " | ".join(details[-5:]) if details else "no diagnostic output"
            raise ProviderError(
                f"Typed APF {stage.value.lower()} failed with exit {result.returncode}: {tail}"
            )
        return result

    def _validate_capability(self, request: ProviderRequest, capability: Capability) -> None:
        backend = capability.raw.get("backend", {})
        gui = capability.raw.get("gui", {})
        pins = capability.raw.get("source_container", {}).get("hash_pins", [])
        fields = capability.raw.get("selectors", {}).get("fields", [])
        if (
            request.capability_id not in self.capability_ids
            or capability.capability_id != request.capability_id
            or request.game != GameId.APF2K8
            or capability.game != GameId.APF2K8
            or capability.classification != Classification.OFFLINE_WRITER_PROVED
            or backend.get("operation") != "write"
            or backend.get("module") != self.backend_module
            or gui.get("expose") is not True
            or gui.get("mode") != "edit"
            or pins != [self.source_sha256]
            or fields != [{"allowed": "0..23", "name": "asset_index", "required": True}]
        ):
            raise ProviderError(
                f"Capability registry does not exactly authorize the APF {self.asset_label} provider"
            )
        if (
            self.module_pins.get(self.backend_module) != self.backend_module_sha256
            or self.module_pins.get(self.verifier_module) != self.verifier_module_sha256
        ):
            raise ProviderError(
                f"Allowlisted APF {self.asset_label} writer/verifier hash pin is inconsistent"
            )
        _validate_pin_set(
            self.workspace,
            self.module_pins,
            f"APF {self.asset_label} backend",
        )
        self._pinned_module(
            self.recipe_schema_file,
            self.recipe_schema_file_sha256,
            f"APF {self.asset_label} recipe schema",
        )

    def _pinned_module(self, relative: str, expected: str, label: str) -> Path:
        _read_pinned_payload(self.workspace, relative, expected, label)
        return (self.workspace / relative).resolve(strict=True)

    def _read_recipe(self, path: Path) -> dict[str, object]:
        try:
            supplied = path.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(
                f"APF {self.asset_label} recipe does not exist: {path}"
            ) from exc
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
            or not 0 < supplied.st_size <= self.max_recipe_bytes
        ):
            raise ProviderError(
                f"APF {self.asset_label} recipe must be a small, singly-linked, "
                "non-symlink regular file"
            )
        resolved = path.resolve(strict=True)
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            identity = (opened.st_dev, opened.st_ino)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1
                or identity != (supplied.st_dev, supplied.st_ino)
                or opened.st_size != supplied.st_size
            ):
                raise ProviderError(
                    f"APF {self.asset_label} recipe changed before preflight read"
                )
            chunks: list[bytes] = []
            remaining = opened.st_size
            while remaining:
                chunk = os.read(descriptor, remaining)
                if not chunk:
                    raise ProviderError(
                        f"APF {self.asset_label} recipe shortened during preflight"
                    )
                chunks.append(chunk)
                remaining -= len(chunk)
            if os.read(descriptor, 1):
                raise ProviderError(
                    f"APF {self.asset_label} recipe grew during preflight"
                )
            current = resolved.stat(follow_symlinks=False)
            if (
                current.st_nlink != 1
                or (current.st_dev, current.st_ino, current.st_size)
                != (*identity, opened.st_size)
            ):
                raise ProviderError(
                    f"APF {self.asset_label} recipe pathname changed during preflight"
                )
            payload = b"".join(chunks)
        finally:
            os.close(descriptor)

        seen: set[str] = set()

        def pairs(rows):
            result = {}
            for key, value in rows:
                if key in seen:
                    raise ProviderError(
                        f"APF {self.asset_label} recipe has duplicate key: {key}"
                    )
                seen.add(key)
                result[key] = value
            return result

        try:
            value = json.loads(payload, object_pairs_hook=pairs)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderError(
                f"APF {self.asset_label} recipe is invalid UTF-8 JSON"
            ) from exc
        canonical = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
        if (
            payload != canonical
            or not isinstance(value, dict)
            or set(value) != {"schema", "asset_index", "png"}
            or value.get("schema") != self.recipe_schema
            or type(value.get("asset_index")) is not int
            or not 0 <= value["asset_index"] <= 23
            or not isinstance(value.get("png"), str)
            or not value["png"]
            or "\0" in value["png"]
        ):
            raise ProviderError(
                f"APF {self.asset_label} recipe is not canonical typed v1 JSON"
            )
        png = Path(value["png"]).expanduser()
        if not png.is_absolute():
            png = resolved.parent / png
        try:
            png_supplied = png.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(
                f"APF {self.asset_label} PNG does not exist: {png}"
            ) from exc
        if (
            not stat.S_ISREG(png_supplied.st_mode)
            or stat.S_ISLNK(png_supplied.st_mode)
            or png_supplied.st_nlink != 1
        ):
            raise ProviderError(
                f"APF {self.asset_label} PNG path must be a singly-linked, "
                "non-symlink regular file"
            )
        png = png.resolve(strict=True)
        if png == resolved or png.suffix.lower() != ".png":
            raise ProviderError(
                f"APF {self.asset_label} recipe must name a distinct .png file"
            )
        return {"asset_index": value["asset_index"], "png": png, "path": resolved}

    def _validate_png(self, path: Path) -> None:
        try:
            supplied = path.lstat()
        except FileNotFoundError as exc:
            raise ProviderError(
                f"APF {self.asset_label} PNG does not exist: {path}"
            ) from exc
        if (
            not stat.S_ISREG(supplied.st_mode)
            or stat.S_ISLNK(supplied.st_mode)
            or supplied.st_nlink != 1
            or not 0 < supplied.st_size <= self.max_png_bytes
        ):
            raise ProviderError(
                f"APF {self.asset_label} PNG must be a bounded, singly-linked, "
                "non-symlink regular file"
            )
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            if (
                opened.st_nlink != 1
                or (opened.st_dev, opened.st_ino, opened.st_size)
                != (supplied.st_dev, supplied.st_ino, supplied.st_size)
            ):
                raise ProviderError(
                    f"APF {self.asset_label} PNG changed before preflight decode"
                )
            payload = bytearray()
            while len(payload) < opened.st_size:
                chunk = os.read(descriptor, min(1024 * 1024, opened.st_size - len(payload)))
                if not chunk:
                    raise ProviderError(
                        f"APF {self.asset_label} PNG shortened during preflight"
                    )
                payload.extend(chunk)
            if os.read(descriptor, 1):
                raise ProviderError(
                    f"APF {self.asset_label} PNG grew during preflight"
                )
            current = path.lstat()
            if (
                current.st_nlink != 1
                or (current.st_dev, current.st_ino, current.st_size)
                != (opened.st_dev, opened.st_ino, opened.st_size)
            ):
                raise ProviderError(
                    f"APF {self.asset_label} PNG pathname changed during preflight"
                )
        finally:
            os.close(descriptor)
        try:
            from PIL import Image, UnidentifiedImageError

            with Image.open(io.BytesIO(payload)) as image:
                image.load()
                if (
                    image.format != "PNG"
                    or image.size != self.png_dimensions
                    or image.mode != "RGBA"
                ):
                    raise ProviderError(
                        f"APF {self.asset_label} PNG must decode as exact "
                        f"{self.png_dimensions[0]}x{self.png_dimensions[1]} RGBA"
                    )
                if (
                    self.png_fully_opaque
                    and image.getchannel("A").getextrema() != (255, 255)
                ):
                    raise ProviderError(
                        f"APF {self.asset_label} PNG must be fully opaque"
                    )
                if (
                    self.png_blue_zero
                    and image.getchannel("B").getextrema() != (0, 0)
                ):
                    raise ProviderError(
                        f"APF {self.asset_label} PNG B channel must be exactly zero"
                    )
        except (UnidentifiedImageError, OSError) as exc:
            raise ProviderError(
                f"APF {self.asset_label} PNG decode failed: {exc}"
            ) from exc

    def _source_0a(self, request: ProviderRequest) -> Path:
        source = Path(request.source.selected_path)
        if (
            not request.source.recognized
            or request.source.detected_game != GameId.APF2K8.value
            or request.source.fingerprint_id != "apf2k8-usa-volume-0a"
            or request.source.kind != "apf-volume-0a"
            or request.source.sha256 != self.source_sha256
            or Path(request.source.inspected_path).resolve(strict=True)
            != source.resolve(strict=True)
        ):
            raise ProviderError(
                f"Typed APF {self.asset_label} build requires the recognized pinned retail 0A file"
            )
        return Nfl2k5UnifiedVisualProvider._regular_non_symlink(source, "source APF 0A")

    def _validate_outputs(
        self, request: ProviderRequest, source: Path, png: Path
    ) -> None:
        paths = (request.output_xiso, request.manifest, request.artifact_dir)
        canonical: list[Path] = []
        for path in paths:
            requested = path.expanduser()
            if not requested.is_absolute():
                requested = Path.cwd() / requested
            if os.path.lexists(requested):
                raise OutputRefusedError(f"Typed APF provider output already exists: {requested}")
            try:
                parent = requested.parent.lstat()
            except FileNotFoundError as exc:
                raise OutputRefusedError(
                    f"Typed APF provider output parent is missing: {requested.parent}"
                ) from exc
            if not stat.S_ISDIR(parent.st_mode) or stat.S_ISLNK(parent.st_mode):
                raise OutputRefusedError("Typed APF output parent must be a non-symlink directory")
            canonical.append(requested.resolve(strict=False))
        if len(set(canonical)) != 3:
            raise OutputRefusedError("APF output 0A, manifest, and artifacts must be distinct")
        protected = {
            source.resolve(strict=True),
            png.resolve(strict=True),
            request.backend_project.resolve(strict=True),
        }
        if any(path in protected for path in canonical):
            raise OutputRefusedError("APF provider outputs cannot replace source, recipe, or PNG")


class Apf2k8PantsColorProvider(Apf2k8JerseyColorProvider):
    """Typed opaque pants recipe -> copied 0A -> independent verifier."""

    provider_id = "apf2k8-pants-color-v1"
    capability_ids = frozenset({"apf2k8.uniforms.pants_color_00_23"})
    backend_module = "tools/apf_pants_family_patch.py"
    backend_module_sha256 = "19fc4fc7ae02f1983ad2b0d1a9ef893cccb19fb92009d959acd0cff993ae2112"
    verifier_module = "tools/apf_pants_family_verify.py"
    verifier_module_sha256 = "4a253a09389c62919e921eb6a9771acf319dc0486ac9b22e0c2c5a4bfe8325a8"
    module_pins: Mapping[str, str] = {
        "mod_editor/core/platform_compat.py": "2a6ecc781fa41534ccd947caab663d17610b0757029e37ec71abaef2e49db887",
        "tools/apf_inner.py": "4175688c9df2cb8d8253f5b4d08570a3a3486cb9856d000a4146e5a952982847",
        "tools/apf_outer.py": "e9ce600393f9c9f6b372bb385e9486a655167bf6cc9ef256cc96c8439957cd31",
        "tools/apf_pants_color_transport.py": "e494fa18a24cab1f1b1a22b37f91c444a5a1c078e28c3f456816ce4d5f32f0d1",
        backend_module: backend_module_sha256,
        verifier_module: verifier_module_sha256,
        "tools/apf_room.py": "80a3de8ecae44553d35aa81acc6937c5be05af18c4b19ba1af0a07d104ea18c0",
        "tools/apf_texture_patch.py": "5a1463ede67b903a38ade270eba8af2d9238a623d856ad9d19d6dc5bde208801",
        "tools/apf_xenos_bc1_mip_layout.py": "02b4198299b7a97e3474460c6bb07763c1aac10518b6fe7c2bd16d473927f07c",
        "tools/nfl_dxt1.py": "a05a6133446afcd789b010b05b1de269b65554b56ea6a2aad4ce4bfa49ed32d6",
    }
    recipe_schema_file = "mod_editor/apf_pants_recipe.schema.json"
    recipe_schema_file_sha256 = "c666dda528ef5f9b7ce7597137ee398a6e5bd97db72b236d6688528ae7defc4e"
    recipe_schema = "apf2k8_pants_color_recipe/v1"
    asset_label = "pants"
    png_dimensions = (512, 512)
    png_fully_opaque = True
    build_success_marker = "APF_PANTS_FAMILY_PATCH_PASS"
    verify_success_marker = "APF_PANTS_FAMILY_VERIFY_PASS"


class Apf2k8HelmetColorProvider(Apf2k8JerseyColorProvider):
    """Typed raw R/G helmet recipe -> copied 0A -> independent verifier."""

    provider_id = "apf2k8-helmet-color-v1"
    capability_ids = frozenset({"apf2k8.uniforms.helmet_color_00_23"})
    backend_module = "tools/apf_helmet_family_patch.py"
    backend_module_sha256 = "8f7260bd9005dc451698068c3f84176a8d3b356425943c3b218c638f2b353ca4"
    verifier_module = "tools/apf_helmet_family_verify.py"
    verifier_module_sha256 = "a1c07511ddcaacda083a4970555ee3c61c88c188227b853689dd299cb7841a18"
    module_pins: Mapping[str, str] = {
        "mod_editor/core/platform_compat.py": "2a6ecc781fa41534ccd947caab663d17610b0757029e37ec71abaef2e49db887",
        "tools/apf_helmet_color_transport.py": "f2ff2c8edebb9fe2e9fc7dd3a1e1c67a080c7262d986d1fc0c46abd8cfaade8d",
        backend_module: backend_module_sha256,
        verifier_module: verifier_module_sha256,
        "tools/apf_inner.py": "4175688c9df2cb8d8253f5b4d08570a3a3486cb9856d000a4146e5a952982847",
        "tools/apf_outer.py": "e9ce600393f9c9f6b372bb385e9486a655167bf6cc9ef256cc96c8439957cd31",
        "tools/apf_room.py": "80a3de8ecae44553d35aa81acc6937c5be05af18c4b19ba1af0a07d104ea18c0",
        "tools/apf_texture_patch.py": "5a1463ede67b903a38ade270eba8af2d9238a623d856ad9d19d6dc5bde208801",
        "tools/apf_xenos_dxn_mip_layout.py": "85eba338384d518b111dab153120dc937ed45a898d348f4d1548d5f8d8672431",
    }
    recipe_schema_file = "mod_editor/apf_helmet_recipe.schema.json"
    recipe_schema_file_sha256 = "dcc0c90cd0a17d0790490d9595bfb6d831940ca804770e2fda1659add6fbfef0"
    recipe_schema = "apf2k8_helmet_color_recipe/v1"
    asset_label = "helmet two-channel"
    png_dimensions = (256, 1024)
    png_fully_opaque = True
    png_blue_zero = True
    channels_semantics_named = False
    build_success_marker = "APF_HELMET_FAMILY_PATCH_PASS"
    verify_success_marker = "APF_HELMET_FAMILY_VERIFY_PASS"


class Apf2k8ShoulderColorProvider(Apf2k8JerseyColorProvider):
    """Typed shoulder-color recipe -> copied 0A -> independent verifier."""

    provider_id = "apf2k8-shoulder-color-v1"
    capability_ids = frozenset({"apf2k8.uniforms.shoulder_color_00_23"})
    backend_module = "tools/apf_shoulder_family_patch.py"
    backend_module_sha256 = "eef8adb6679337019226621426c1998ffe401bfdea8b7593bbdb30dc212527a8"
    verifier_module = "tools/apf_shoulder_family_verify.py"
    verifier_module_sha256 = "9481262b3bcaa112bcb83c74f596bc09c98b6081a5d3c78162ad35599ae2fbd9"
    module_pins: Mapping[str, str] = {
        "mod_editor/core/platform_compat.py": "2a6ecc781fa41534ccd947caab663d17610b0757029e37ec71abaef2e49db887",
        "tools/apf_inner.py": "4175688c9df2cb8d8253f5b4d08570a3a3486cb9856d000a4146e5a952982847",
        "tools/apf_outer.py": "e9ce600393f9c9f6b372bb385e9486a655167bf6cc9ef256cc96c8439957cd31",
        "tools/apf_shoulder_color_transport.py": "37c7dad886dc4771f0289823f86cad860fa9f831e020100eedb07b34ee60f2aa",
        backend_module: backend_module_sha256,
        verifier_module: verifier_module_sha256,
        "tools/apf_room.py": "80a3de8ecae44553d35aa81acc6937c5be05af18c4b19ba1af0a07d104ea18c0",
        "tools/apf_texture_patch.py": "5a1463ede67b903a38ade270eba8af2d9238a623d856ad9d19d6dc5bde208801",
        "tools/apf_uniform_mip_patch.py": "dd7fc586412a9d7cc2c3f8c5500a2e9940824e9aa18eab7b86630e12e99e2bc7",
        "tools/apf_xenos_mip_layout.py": "ec07ea62ad67b3fff7e92fb8779c0cf85f65bc9f196c39b374dd19455619f9d7",
    }
    recipe_schema_file = "mod_editor/apf_shoulder_recipe.schema.json"
    recipe_schema_file_sha256 = "404c15940d623f4578811406eaf52de5d0fbad6a48b5534402d6f28129d331dc"
    recipe_schema = "apf2k8_shoulder_color_recipe/v1"
    asset_label = "shoulder color"
    png_dimensions = (1024, 1024)
    build_success_marker = "APF_SHOULDER_FAMILY_PATCH_PASS"
    verify_success_marker = "APF_SHOULDER_FAMILY_VERIFY_PASS"


class ProviderOrchestrator:
    """Resolve a capability through an explicit provider map and sequence stages."""

    def __init__(
        self,
        registry: CapabilityRegistry,
        providers: Sequence[TypedProvider] | None = None,
    ):
        self.registry = registry
        if providers is None:
            # Imported only after this module has finished defining the shared
            # provider protocol, avoiding a module-level dependency cycle.
            from .apf_digital_font_provider import Apf2k8DigitalFontProvider
            from .nfl_audio_provider import Nfl2k5MenuBackAudioProvider

            selected: tuple[TypedProvider, ...] = (
                Nfl2k5UnifiedVisualProvider(),
                Nfl2k5ScorebugProvider(),
                Nfl2k5MenuBackAudioProvider(),
                Apf2k8JerseyColorProvider(),
                Apf2k8PantsColorProvider(),
                Apf2k8HelmetColorProvider(),
                Apf2k8ShoulderColorProvider(),
                Apf2k8DigitalFontProvider(),
            )
        else:
            selected = tuple(providers)
        mapping: dict[str, TypedProvider] = {}
        for provider in selected:
            for capability_id in provider.capability_ids:
                if capability_id in mapping:
                    raise ValidationError(f"Duplicate typed provider mapping: {capability_id}")
                mapping[capability_id] = provider
        self._providers: Mapping[str, TypedProvider] = mapping

    def supports(self, capability_id: str) -> bool:
        return capability_id in self._providers

    def provider_id(self, capability_id: str) -> str:
        return self._resolve(capability_id).provider_id

    def validate(
        self, request: ProviderRequest, emit: ProviderEventCallback | None = None
    ) -> ProviderRunResult:
        callback = emit or (lambda _event: None)
        provider, capability = self._begin(request, callback)
        validation = self._stage_call(
            ProviderStage.VALIDATE,
            callback,
            lambda: provider.validate(request, capability, callback),
        )
        callback(ProviderEvent(ProviderStage.COMPLETE, "INFO", "Typed project validation passed"))
        return ProviderRunResult(provider.provider_id, True, False, False, validation, None, None)

    def build_and_verify(
        self, request: ProviderRequest, emit: ProviderEventCallback | None = None
    ) -> ProviderRunResult:
        callback = emit or (lambda _event: None)
        provider, capability = self._begin(request, callback)
        validation = self._stage_call(
            ProviderStage.VALIDATE,
            callback,
            lambda: provider.validate(request, capability, callback),
        )
        build = self._stage_call(
            ProviderStage.BUILD,
            callback,
            lambda: provider.build(request, capability, callback),
        )
        verification = self._stage_call(
            ProviderStage.VERIFY,
            callback,
            lambda: provider.verify(request, capability, callback),
        )
        callback(
            ProviderEvent(
                ProviderStage.COMPLETE,
                "INFO",
                "Build completed and independent reconstruction verified the output",
            )
        )
        return ProviderRunResult(
            provider.provider_id, True, True, True, validation, build, verification
        )

    def _begin(
        self, request: ProviderRequest, emit: ProviderEventCallback
    ) -> tuple[TypedProvider, Capability]:
        provider = self._resolve(request.capability_id)
        capability = self.registry.get(request.capability_id)
        try:
            provider.preflight(request, capability, emit)
        except Exception as exc:
            emit(ProviderEvent(ProviderStage.PREFLIGHT, "ERROR", str(exc)))
            raise
        return provider, capability

    def _resolve(self, capability_id: str) -> TypedProvider:
        try:
            return self._providers[capability_id]
        except KeyError as exc:
            raise ProviderError(
                f"No typed provider is allowlisted for capability: {capability_id}"
            ) from exc

    @staticmethod
    def _stage_call(stage: ProviderStage, emit: ProviderEventCallback, function):
        try:
            return function()
        except Exception as exc:
            emit(ProviderEvent(stage, "ERROR", str(exc)))
            raise


def derived_provider_outputs(output_xiso: Path) -> tuple[Path, Path]:
    requested = output_xiso.expanduser()
    if not requested.is_absolute():
        requested = Path.cwd() / requested
    base = Path(os.path.abspath(os.fspath(requested)))
    return (
        base.with_name(base.name + ".vcmod-manifest.json"),
        base.with_name(base.name + ".vcmod-artifacts"),
    )
