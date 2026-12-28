"""Transactional multi-edit APF game-directory builder."""

from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time
from types import MappingProxyType
from typing import Callable, Iterable, Mapping

from mod_editor.core import platform_compat
from mod_editor.core.platform_compat import try_reflink
from mod_editor.core.apf2k8_package_map_writer import (
    PROVIDER_KIND as PACKAGE_MAP_KIND,
    REPORT_SCHEMA as PACKAGE_MAP_WRITER_SCHEMA,
    build_master_play_edits,
    change_from_mapping as package_map_from_mapping,
    decode_package_map_payload,
)
from mod_editor.core.apf2k8_playbook_route_writer import (
    PROVIDER_KIND as PLAY_ASSIGNMENT_ROUTE_KIND,
    REPORT_SCHEMA as PLAY_ASSIGNMENT_ROUTE_WRITER_SCHEMA,
    build_play_route_patch,
    decode_route_clone_payload,
    request_from_mapping as route_clone_request_from_mapping,
)
from mod_editor.core.apf2k8_splb_writer import (
    PROVIDER_KIND as SPLB_MEMBERSHIP_KIND,
    REPORT_SCHEMA as SPLB_MEMBERSHIP_WRITER_SCHEMA,
    build_book_patch as build_splb_book_patch,
    change_from_mapping as splb_change_from_mapping,
    decode_membership_payload as decode_splb_membership_payload,
)
from mod_editor.core.errors import ValidationError
from mod_editor.core import apf2k8_coverage_tuning as coverage
from mod_editor.core.apf2k8_book_identity import disc_book_identity_report
from mod_editor.core import apf2k8_common_compiler as common_compiler
from . import play_design_service as play_design, coverage_service, scheme_service, field_material_service
from . import playcalling_service, playcalling_build, unfinished_builds

from .backend import ensure_tools_importable
from .models import (
    AUDO_EXACT_SLOT_KIND,
    AUDO_EXACT_SLOT_WRITER_SCHEMA,
    AUSB_EXACT_SLOT_KIND,
    AUSB_EXACT_SLOT_WRITER_SCHEMA,
    DRAFT_LOGO_EDIT_ID,
    DRAFT_LOGO_INNER_INDEX,
    DRAFT_LOGO_OUTER_INDEX,
    NUMBER_TEXTURE_KIND,
    NUMBER_TEXTURE_WRITER_SCHEMA,
    ApfSource,
    BuildReceipt,
    Modification,
)
from .helmet_crest_design import (
    FULL_SHELL_CREST_PROFILE,
    HELMET_CREST_DESIGN_EDIT_ID,
    HELMET_CREST_DESIGN_KIND,
    HelmetCrestDesignError,
    validate_metadata as validate_helmet_crest_metadata,
)
from .source import EXPECTED_0A_SHA256, STUDIO_BUILD_SIDECAR_NAME, sha256_file
from .field_art import FIELD_ART_EDIT_KIND, validate_field_art_metadata
from .helmet_crest_design import validate_crest_set


ensure_tools_importable()
import apf_audo_exact_slot  # type: ignore  # noqa: E402
import apf_ausb_exact_slot  # type: ignore  # noqa: E402
import apf_digital_font_transport  # type: ignore  # noqa: E402
import apf_inner  # type: ignore  # noqa: E402
import apf_outer  # type: ignore  # noqa: E402
import apf_room  # type: ignore  # noqa: E402
import apf_player_rating_patch  # type: ignore  # noqa: E402
import apf_player_position_patch  # type: ignore  # noqa: E402
import apf_custom_team_appearance_patch  # type: ignore  # noqa: E402
import apf_uniform_equipment_color_patch  # type: ignore  # noqa: E402
import apf_roster_composite_patch  # type: ignore  # noqa: E402
import apf_texture_patch  # type: ignore  # noqa: E402
import apf_txt_loc_patch  # type: ignore  # noqa: E402
import apf_roster_identity_patch  # type: ignore  # noqa: E402
import apf_helmet_crest_wrap_patch  # type: ignore  # noqa: E402
import apf_helmet_crest_wrap_verify  # type: ignore  # noqa: E402
import apf_logo_patch  # type: ignore  # noqa: E402
import apf_logocache_patch  # type: ignore  # noqa: E402
import apf_logocache_verify  # type: ignore  # noqa: E402
import apf_team_crests  # type: ignore  # noqa: E402

from .project import ProjectError, decode_text_payload
from .number_targets import NumberPatchError
from .number_targets import compile_package_patch as compile_number_package_patch
from .uniform_targets import compile_uniform_patch


Progress = Callable[[str, int, int], None]
BUILD_SCHEMA = "apf2k8_mod_studio_build/v1"
HELMET_CREST_COMPOSITE_SCHEMA = "apf2k8_helmet_crest_design_composite/v3"
RAW_LOGOCACHE_OUTER_INDICES = frozenset(
    {
        apf_logocache_verify.DIR_TABLE_INDEX,
        apf_logocache_verify.PAYLOAD_TABLE_INDEX,
    }
)
BUILD_SPACE_MARGIN = 512 * 1024 * 1024
# Only these may outgrow their span. Books, rosters and text stay fixed-size.
MOVABLE_TEXTURE_KINDS = frozenset({
    "uniform", "digital_font", "draft_logo", NUMBER_TEXTURE_KIND, FIELD_ART_EDIT_KIND,
    HELMET_CREST_DESIGN_KIND, field_material_service.PROVIDER_KIND,
})
EXPECTED_TREE: dict[str, tuple[int, str]] = {
    "0A": (
        1_140_850_688,
        "dad8bb0d95778b52d8245078eb2d1dddb50166b3a52dcaac8cb0de3d38857b7e",
    ),
    "0B": (
        1_073_838_080,
        "775bd47bbac3101938eb7f8b83bf1a71925776fb36b6ef4773ba4f8f6368df53",
    ),
    "1A": (
        1_140_850_688,
        "9f48974f4a63d1827a1ca6bbe847aeaa6911cdb884f84f4d3bbd0a9a1eb6eacb",
    ),
    "1B": (
        517_971_968,
        "04dd4a16240f94db79671b9f4a46bf60d7b23a2cfc3146e37a686587b6a0c084",
    ),
    "default.xex": (
        38_408_192,
        "981a57143b0a665b2220f72366e1368c5374b91c77a22d93945439d51a2cd28f",
    ),
    "$SystemUpdate/su20076000_00000000": (
        7_299_072,
        "39a492de1d957e767657dfe7fb5ff3b315a22c10aa8e9d4009c524362d851fc8",
    ),
}


@dataclass(frozen=True)
class FullShellCrestCompilation:
    """Every in-memory outer edit required by the shared shell-atlas route."""

    entries: dict[int, bytes]
    report: dict[str, object]
    carrier_manifest: dict[str, object]
    carrier_verification: dict[str, object]
    atlas_rgba: bytes
    cache_manifest: dict[str, object]
    cache_structure_verification: dict[str, object]


def compile_full_shell_crest_entries(
    index_path: Path,
    semantic_png: Path,
    *,
    selected_asset_index: int,
    selected_outer_index: int,
    progress: Progress | None = None,
    package_workers: int | None = None,
) -> FullShellCrestCompilation:
    """Compile all 118 packages, selected menu cache, and global shell in RAM.

    The helmet material route is shared by every team.  Consequently every
    retail package must be migrated before outer 1310 can be enabled.  This
    function finishes and reparses every fixed-allocation package first; its
    caller receives no partial result and can safely mutate one private copy
    only after all compression bounds have passed.
    """

    notify = progress or (lambda _stage, _completed, _total: None)
    design_rgba = apf_helmet_crest_wrap_patch._read_rgba_png(
        Path(semantic_png), "semantic design PNG"
    )
    # Fail at the product boundary, before any expensive archive pass.
    apf_helmet_crest_wrap_patch._validate_design_mask(design_rgba)
    source_outer = apf_helmet_crest_wrap_patch.read_source_outer(Path(index_path))
    carrier = apf_helmet_crest_wrap_patch.build_patch(
        source_outer, design_rgba=design_rgba
    )
    carrier_verification = apf_helmet_crest_wrap_verify.verify_outer(
        source_outer,
        carrier.rebuilt_entry,
        carrier.manifest,
        design_rgba=design_rgba,
        atlas_rgba=carrier.atlas_rgba,
    )
    slots = tuple(apf_team_crests.crest_slots(Path(index_path)))
    if (
        len(slots) != apf_team_crests.CATALOG_SLOT_COUNT
        or len({slot.asset_index for slot in slots}) != len(slots)
        or len({slot.outer_entry_index for slot in slots}) != len(slots)
    ):
        raise BuildError("The 118-package retail crest catalog is incomplete")
    selected = tuple(
        slot for slot in slots if slot.asset_index == selected_asset_index
    )
    if len(selected) != 1 or selected[0].outer_entry_index != selected_outer_index:
        raise BuildError("The selected crest package no longer matches the catalog")

    slot_by_outer = {slot.outer_entry_index: slot for slot in slots}
    migration_rows: dict[int, tuple[dict[str, object], dict[str, object]]] = {}
    completed = 0

    # Parse the source SCNE only once for all package transforms.
    parsed_source = apf_helmet_crest_wrap_patch._parse_outer(source_outer, source=True)

    def cached_transform(
        entry_index: int, retail_l0: bytes, retail_l1: bytes
    ) -> tuple[bytes, bytes]:
        nonlocal completed
        slot = slot_by_outer[entry_index]
        if slot.asset_index == selected_asset_index:
            # One supplied mark belongs in one layer. A crest is six region
            # masks -- logo_l0 carries regions 0-2 and logo_l1 regions 3-5 --
            # so putting the same art in both draws it a second time in the
            # other three palette colours. Clear the detail layer's masks and
            # keep its alpha: exactly the shape 39 retail packages already ship
            # for a crest that uses no detail layer.
            output = (
                carrier.atlas_rgba,
                apf_logo_patch.cleared_detail_rgba(retail_l1),
            )
        else:
            atlas_l0, report_l0 = apf_helmet_crest_wrap_patch.bake_retail_crest_atlas(
                parsed_source.system, retail_l0
            )
            atlas_l1, report_l1 = apf_helmet_crest_wrap_patch.bake_retail_crest_atlas(
                parsed_source.system, retail_l1
            )
            migration_rows[slot.asset_index] = (report_l0, report_l1)
            output = (atlas_l0, atlas_l1)
        completed += 1
        notify("Migrating every team crest to the shared helmet shell", completed, len(slots))
        return output

    if package_workers is None:
        package_workers = min(2, os.cpu_count() or 1)
    packages = apf_logo_patch.build_patch_rgba_batch(
        Path(index_path),
        (slot.outer_entry_index for slot in slots),
        cached_transform,
        max_workers=package_workers,
    )
    # The cached copy must agree with the package copy about how many times the
    # mark is drawn, or the frontend tile and the helmet disagree.
    cache = apf_logocache_patch.build_cache_patch(
        Path(index_path),
        selected_asset_index,
        Path(semantic_png),
        clear_l1=True,
    )
    cache_structure_verification = apf_logocache_verify.verify_cache_structure(
        cache.directory_bytes, cache.payload_bytes
    )
    entries = {index: result.entry_bytes for index, result in packages.items()}
    entries[apf_logocache_patch.DIR_TABLE_INDEX] = cache.directory_bytes
    entries[apf_logocache_patch.PAYLOAD_TABLE_INDEX] = cache.payload_bytes
    entries[apf_helmet_crest_wrap_patch.OUTER_INDEX] = carrier.rebuilt_entry
    package_hashes = {
        str(slot.asset_index): _hash_bytes(packages[slot.outer_entry_index].entry_bytes)
        for slot in slots
    }
    package_headroom = {
        str(slot.asset_index): int(
            packages[slot.outer_entry_index].manifest.get("iff", {}).get(
                "allocation_slack_after",
                len(packages[slot.outer_entry_index].entry_bytes),
            )
        )
        for slot in slots
    }
    worst_asset = min(package_headroom, key=package_headroom.__getitem__)
    report: dict[str, object] = {
        "schema": HELMET_CREST_COMPOSITE_SCHEMA,
        "all_packages_compiled_before_stage_mutation": True,
        "source_opened_read_only": True,
        "catalog_slot_count": len(slots),
        "selected_asset_index": selected_asset_index,
        "selected_outer_index": selected_outer_index,
        "selected_package_layers_identical_shell_atlas": True,
        "selected_cache_layers_semantic_not_atlas": True,
        "nonselected_package_count": len(migration_rows),
        "nonselected_cache_entries_unchanged": True,
        "cache_structure_reparsed": True,
        "retail_rgba_channels_preserved_by_nearest_sampling": True,
        "package_entry_sha256_by_asset_index": package_hashes,
        "package_allocation_headroom_by_asset_index": package_headroom,
        "minimum_package_allocation_headroom_bytes": package_headroom[worst_asset],
        "worst_headroom_asset_index": int(worst_asset),
        "h7a_candidate_limit": apf_logo_patch.MAX_H7A_CANDIDATES,
        "package_rebuild_workers": package_workers,
        "component_writer_schemas": {
            "package": apf_logo_patch.SCHEMA,
            "cache": apf_logocache_patch.SCHEMA,
            "shell": apf_helmet_crest_wrap_patch.SCHEMA,
            "shell_verify": apf_helmet_crest_wrap_verify.VERIFY_SCHEMA,
        },
    }
    return FullShellCrestCompilation(
        entries=entries,
        report=report,
        carrier_manifest=carrier.manifest,
        carrier_verification=carrier_verification,
        atlas_rgba=carrier.atlas_rgba,
        cache_manifest=cache.manifest,
        cache_structure_verification=cache_structure_verification,
    )
COMPILED_SPAN_PACKS = frozenset({"0A", "0B", "1A", "1B"})


class BuildError(ValueError):
    """A build failure that never publishes a partial output directory."""


@dataclass(frozen=True)
class ApfBuildOptions:
    """Explicit session build plan; runtime experiments are off by default."""

    charge_abilities: bool = False

    def __post_init__(self):
        if type(self.charge_abilities) is not bool:
            raise BuildError("Ability-based charging must be a boolean build option")


@dataclass(frozen=True)
class _CompiledBuildSpan:
    """One typed, verified pack write in a composed APF build.

    Whole-entry writers and exact-slot audio writers meet at this internal
    boundary.  There is deliberately no public generic raw-write API: only a
    reviewed ``Modification`` compiler may create one of these spans.
    """

    pack_name: str
    offset: int
    data: bytes
    outer_index: int
    asset_ids: tuple[str, ...]
    kind: str
    writer_schema: str
    reparse_owner: bool
    source_span_sha256: str | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.pack_name, str)
            or self.pack_name not in COMPILED_SPAN_PACKS
        ):
            raise BuildError("Compiled APF span has an invalid pack name")
        if type(self.offset) is not int or self.offset < 0:
            raise BuildError("Compiled APF span has an invalid pack offset")
        if not isinstance(self.data, bytes) or not self.data:
            raise BuildError("Compiled APF span must contain nonempty bytes")
        if type(self.outer_index) is not int or self.outer_index < 0:
            raise BuildError("Compiled APF span has an invalid outer owner")
        if (
            not self.asset_ids
            or len(set(self.asset_ids)) != len(self.asset_ids)
            or any(not isinstance(value, str) or not value for value in self.asset_ids)
        ):
            raise BuildError("Compiled APF span has an invalid asset identity")
        if not isinstance(self.kind, str) or not self.kind:
            raise BuildError("Compiled APF span has an invalid writer kind")
        if not isinstance(self.writer_schema, str) or not self.writer_schema:
            raise BuildError("Compiled APF span has an invalid writer schema")
        if type(self.reparse_owner) is not bool:
            raise BuildError("Compiled APF span has an invalid reparse policy")
        if self.outer_index in RAW_LOGOCACHE_OUTER_INDICES and (
            self.pack_name != "0A"
            or self.kind != HELMET_CREST_DESIGN_KIND
            or self.writer_schema != HELMET_CREST_COMPOSITE_SCHEMA
            or not self.reparse_owner
        ):
            raise BuildError(
                "Raw uniform_logocache spans require the typed helmet-crest "
                "composite contract"
            )
        if self.source_span_sha256 is not None and (
            not isinstance(self.source_span_sha256, str)
            or len(self.source_span_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for character in self.source_span_sha256
            )
        ):
            raise BuildError("Compiled APF span has an invalid source guard")
        if self.kind == AUDO_EXACT_SLOT_KIND and (
            self.writer_schema != AUDO_EXACT_SLOT_WRITER_SCHEMA
            or self.source_span_sha256 is None
        ):
            raise BuildError("Compiled exact-slot audio span lost its source guard")
        if self.kind == AUSB_EXACT_SLOT_KIND and (
            self.writer_schema != AUSB_EXACT_SLOT_WRITER_SCHEMA
            or self.source_span_sha256 is None
            or self.reparse_owner
        ):
            raise BuildError("Compiled AUSB exact-slot span lost its safety contract")

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def end(self) -> int:
        return self.offset + self.size

    @property
    def label(self) -> str:
        return ", ".join(self.asset_ids)


def _noop(_stage: str, _completed: int, _total: int) -> None:
    return None


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_build_space(parent: Path) -> None:
    """Refuse before staging when a complete APF game folder cannot fit."""

    required = sum(size for size, _digest in EXPECTED_TREE.values())
    required += BUILD_SPACE_MARGIN
    try:
        free = shutil.disk_usage(parent).free
    except OSError as exc:
        raise BuildError(
            "APF Mod Studio could not check free space in the selected output "
            f"folder. Choose another local folder and try again ({exc})."
        ) from exc
    if free >= required:
        return
    shortfall = required - free
    if shortfall >= 1024**3:
        unit = 1024**3
        suffix = "GiB"
    elif shortfall >= 1024**2:
        unit = 1024**2
        suffix = "MiB"
    elif shortfall >= 1024:
        unit = 1024
        suffix = "KiB"
    else:
        shortfall_text = f"{shortfall} byte{'s' if shortfall != 1 else ''}"
        unit = 0
        suffix = ""
    if unit:
        # This is an instruction, so round upward: freeing the displayed amount
        # must be sufficient even when the exact shortage is between hundredths.
        hundredths = (shortfall * 100 + unit - 1) // unit
        shortfall_text = f"{hundredths / 100:.2f} {suffix}"
    raise BuildError(
        "The selected drive does not have enough free space for a safe APF "
        f"build. It has {free / 1024**3:.2f} GiB free; this build needs at "
        f"least {required / 1024**3:.2f} GiB. Free another {shortfall_text} "
        "or choose a different drive. No "
        "output was created."
    )


#: Everything a finished build writes into its folder.
_BUILD_EXTRAS = frozenset({STUDIO_BUILD_SIDECAR_NAME, "book-content-receipt.json", "book-unlock-receipt.json", "situation-mask-receipt.json", "situation-masks.bin",
                           unfinished_builds.MARK})
_BUILD_PATCHES = re.compile(r"54540807-(charge-abilities-(base|tu_1_1)\.patch\.toml(\.receipt\.json)?|situations-(base|tu_1_1)\.patch\.toml)")
#: What Windows, macOS and Linux file managers leave in any folder they have shown.
_DESKTOP_FILES = frozenset({"desktop.ini", "thumbs.db", ".ds_store", ".directory"})
_KNOWN_NAMES = frozenset(name.casefold() for name in EXPECTED_TREE) | _BUILD_EXTRAS
_GAME_FOLDERS = frozenset(name.split("/")[0].casefold() for name in EXPECTED_TREE if "/" in name)


def _plain_folder(path: Path) -> bool:
    return path.is_dir() and not platform_compat.is_reparse_point(path)


def _known_to_build(name: str) -> bool:
    return name.casefold() in _KNOWN_NAMES or bool(_BUILD_PATCHES.fullmatch(name))


def files_a_build_would_delete(folder: Path, *, desktop: bool = False) -> tuple[str, ...]:
    """What ``folder`` holds besides a build (beta 82): a build replaces its folder, so these must be left alone or moved over.

    ``desktop`` also names what file managers write by themselves."""

    def foreign(name: str, entry: Path) -> bool:
        if entry.name.casefold() in _DESKTOP_FILES and entry.is_file():
            return desktop
        return not _known_to_build(name) or entry.is_symlink() or not entry.is_file()

    found: list[str] = []
    for entry in sorted(Path(folder).iterdir(), key=lambda item: item.name.casefold()):
        if entry.name.casefold() in _GAME_FOLDERS and _plain_folder(entry):
            found += [f"{entry.name}/{inner.name}" for inner in sorted(entry.iterdir()) if foreign(f"{entry.name}/{inner.name}", inner)]
        elif foreign(entry.name, entry):
            found.append(entry.name)
    return tuple(found)


def is_game_folder(folder: Path) -> bool:
    """An earlier build or a complete copy of the game, not Documents with a file that happens to have a game file's name."""

    return (folder / STUDIO_BUILD_SIDECAR_NAME).is_file() or all((folder / name).is_file() for name in EXPECTED_TREE if "/" not in name)


def _delete_build_files(folder: Path, *, killed: bool = False) -> None:
    """Delete what a build writes, file by file. Anything else stays, and with it the folder it lies in.

    ``killed`` is a folder no build ever finished: there also what file managers and a running build put into it."""

    def delete(path: Path) -> None:
        try:
            path.unlink()
        except PermissionError:                 # alpha.111 and older copied the read-only mark of the game files
            os.chmod(path, stat.S_IWUSR | stat.S_IRUSR)
            path.unlink()

    for entry in list(folder.iterdir()):
        try:
            if entry.name == unfinished_builds.MARK:
                continue
            if _plain_folder(entry) and entry.name.casefold() in _GAME_FOLDERS:
                for inner in list(entry.iterdir()):
                    if _known_to_build(f"{entry.name}/{inner.name}") and inner.is_file() and not inner.is_symlink():
                        delete(inner)
                entry.rmdir()
            elif entry.is_file() and not entry.is_symlink() and (
                    _known_to_build(entry.name)
                    or killed and (entry.name.casefold() in _DESKTOP_FILES or _BUILD_SCRATCH.fullmatch(entry.name))):
                delete(entry)
        except OSError:
            continue


#: Short-lived files a build that was killed may have left in its unfinished folder.
_BUILD_SCRATCH = re.compile(r"\.apf-(playcall|charge)-[^/]+")


def _others_in_unfinished(folder: Path) -> tuple[str, ...]:
    """What a killed build's folder holds that no build writes."""

    inner = folder / "clones"                   # the team books are inserted in a complete second copy of the game
    if _plain_folder(inner):
        return (*(path.name for path in folder.iterdir() if path != inner), *files_a_build_would_delete(inner))
    return tuple(name for name in files_a_build_would_delete(folder) if not _BUILD_SCRATCH.fullmatch(name))


def _clear_unfinished(folder: Path) -> None:
    if _plain_folder(folder / "clones"):
        _delete_build_files(folder / "clones", killed=True)
        try:
            (folder / "clones").rmdir()
        except OSError:
            pass
    _delete_build_files(folder, killed=True)


def _require_free_to_replace(folder: Path) -> None:
    """Say before the build, not after it, that a game file in the folder to be replaced is open in Xenia."""

    if not platform_compat.IS_WINDOWS:          # elsewhere an open file does not hold its folder's name
        return
    for name in EXPECTED_TREE:
        path = folder / name
        if path.is_file():
            try:
                os.rename(path, path)           # changes nothing, and Windows refuses it exactly when the folder can't be replaced
            except PermissionError as exc:
                raise BuildError(f"{path.name} in the folder to be replaced is open in another program: {folder}. Close Xenia and "
                                 "build again, or choose another folder. Nothing was built.") from exc


def _copy_regular(
    source: Path,
    destination: Path,
    progress: Progress,
    completed_before: int,
    total: int,
) -> int:
    supplied = source.lstat()
    if not stat.S_ISREG(supplied.st_mode) or stat.S_ISLNK(supplied.st_mode):
        raise BuildError(f"Source game file is not a regular file: {source.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Game files copied from a disc are marked read-only. The copy must take the edits, and the next build must be able to delete it.
    mode = stat.S_IMODE(supplied.st_mode) | stat.S_IWUSR
    source_fd = os.open(
        source,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
    )
    try:
        destination_fd = os.open(
            destination,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
            mode,
        )
    except BaseException:
        os.close(source_fd)
        raise
    copied = 0
    try:
        opened = os.fstat(source_fd)
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            supplied.st_dev,
            supplied.st_ino,
            supplied.st_size,
        ):
            raise BuildError(f"Source identity changed while opening {source.name}")
        cloned = try_reflink(destination_fd, source_fd)
        if cloned:
            copied = opened.st_size
            progress("Copying a safe, separate game folder", completed_before + copied, total)
        if not cloned:
            os.ftruncate(destination_fd, 0)
            os.lseek(source_fd, 0, os.SEEK_SET)
            os.lseek(destination_fd, 0, os.SEEK_SET)
            while copied < opened.st_size:
                count = min(16 * 1024 * 1024, opened.st_size - copied)
                try:
                    written = platform_compat.copy_file_range(
                        source_fd, destination_fd, count
                    )
                except OSError as exc:
                    if exc.errno not in {errno.EXDEV, errno.EINVAL, errno.ENOSYS}:
                        raise
                    data = os.read(source_fd, count)
                    if not data:
                        break
                    view = memoryview(data)
                    written = 0
                    while view:
                        amount = os.write(destination_fd, view)
                        if amount <= 0:
                            raise BuildError("Short write while copying game data")
                        view = view[amount:]
                        written += amount
                if written <= 0:
                    raise BuildError(f"Short copy while publishing {source.name}")
                copied += written
                progress(
                    "Copying a safe, separate game folder",
                    completed_before + copied,
                    total,
                )
        platform_compat.fchmod(destination_fd, mode, path=destination)
        os.fsync(destination_fd)
        after_source = os.fstat(source_fd)
        after_destination = os.fstat(destination_fd)
        if (after_source.st_dev, after_source.st_ino, after_source.st_size) != (
            opened.st_dev,
            opened.st_ino,
            opened.st_size,
        ):
            raise BuildError(f"Source changed while copying {source.name}")
        if after_destination.st_size != opened.st_size:
            raise BuildError(f"Copied {source.name} has the wrong size")
        if (after_destination.st_dev, after_destination.st_ino) == (
            after_source.st_dev,
            after_source.st_ino,
        ):
            raise BuildError("Output unexpectedly aliases the source inode")
    finally:
        os.close(destination_fd)
        os.close(source_fd)
    return copied


def publish_compiled_outer_entries(
    source_volume: Path,
    output_volume: Path,
    entries: Mapping[int, bytes],
    *,
    progress: Progress | None = None,
) -> dict[str, object]:
    """Create one private copy, pwrite bounded outer entries, and reopen all."""

    if not entries:
        raise BuildError("No compiled outer entries were supplied")
    source_volume = Path(source_volume)
    output_volume = Path(output_volume)
    if output_volume.exists() or output_volume.is_symlink():
        raise BuildError(f"Refusing to overwrite output volume: {output_volume}")
    archive = apf_outer.parse_archive(source_volume)
    targets: list[tuple[int, int, bytes]] = []
    for outer_index, payload in sorted(entries.items()):
        try:
            entry = archive.entries[outer_index]
        except IndexError as exc:
            raise BuildError(f"Compiled outer index {outer_index} is absent") from exc
        if (
            len(entry.segments) != 1
            or entry.segments[0].pack_name != source_volume.name
            or len(payload) != entry.size
        ):
            raise BuildError(
                f"Compiled outer {outer_index} does not match its 0A allocation"
            )
        targets.append((outer_index, entry.segments[0].pack_offset, bytes(payload)))
    spans = sorted((offset, offset + len(payload), index) for index, offset, payload in targets)
    if any(left[1] > right[0] for left, right in zip(spans, spans[1:])):
        raise BuildError("Compiled outer allocations overlap")
    notify = progress or _noop
    created = False
    try:
        _copy_regular(
            source_volume,
            output_volume,
            notify,
            0,
            source_volume.stat().st_size,
        )
        created = True
        metadata = output_volume.lstat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or stat.S_ISLNK(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_size != source_volume.stat().st_size
        ):
            raise BuildError("Private output volume failed its identity gate")
        descriptor = os.open(
            output_volume,
            os.O_RDWR
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_BINARY", 0),
        )
        try:
            opened = os.fstat(descriptor)
            if (opened.st_dev, opened.st_ino, opened.st_size) != (
                metadata.st_dev, metadata.st_ino, metadata.st_size
            ) or opened.st_nlink != 1:
                raise BuildError("Private output changed while opening")
            for number, (outer_index, offset, payload) in enumerate(targets, 1):
                cursor = 0
                while cursor < len(payload):
                    written = platform_compat.pwrite(
                        descriptor, payload[cursor:], offset + cursor
                    )
                    if written <= 0:
                        raise BuildError(
                            f"Short write while applying outer {outer_index}"
                        )
                    cursor += written
                notify("Writing compiled helmet crest entries", number, len(targets))
            os.fsync(descriptor)
            reopened_hashes: dict[str, str] = {}
            for outer_index, offset, payload in targets:
                reopened = platform_compat.pread(descriptor, len(payload), offset)
                if reopened != payload:
                    raise BuildError(f"Reopened outer {outer_index} differs")
                reopened_hashes[str(outer_index)] = _hash_bytes(reopened)
        finally:
            os.close(descriptor)
    except BaseException:
        if created:
            output_volume.unlink(missing_ok=True)
        raise
    return {
        "schema": "apf2k8_compiled_outer_copy/v1",
        "source_opened_read_only": True,
        "output_created_new": True,
        "output_reflink_attempted": True,
        "compiled_entry_count": len(targets),
        "reopened_entry_sha256": reopened_hashes,
    }


def _replace_directory_with_staging(staging: Path, destination: Path) -> Path | None:
    """Swap a previous build folder for a newly staged one, and move over what else lies in it.

    The source game is never this destination. Close anything that has the folder open (Xenia) or the aside-rename fails and
    nothing is replaced. Returns the folder that still holds files that could not be moved over, normally None."""

    if not _plain_folder(destination):          # a link, for example to the original game: nothing may be deleted through it
        raise BuildError(f"The folder is a link now, so it was not replaced: {destination}")
    others = files_a_build_would_delete(destination)
    if others and not is_game_folder(destination):
        raise BuildError(f"The folder got other files during the build, so it was not replaced: {destination} ({', '.join(others[:5])}).")
    for number in range(1, 100):                # never over, or instead of, a folder that is there already
        aside = destination.with_name(f"{destination.name}.apf-replacing{number if number > 1 else ''}")
        try:
            _when_released(lambda: _publish_directory_noreplace(destination, aside))
            break
        except FileExistsError:
            continue
    else:
        raise BuildError(f"The earlier build could not be set aside: {destination}")
    try:
        _when_released(lambda: _publish_directory_noreplace(staging, destination))
    except BaseException:
        try:
            _publish_directory_noreplace(aside, destination)
        except (OSError, BuildError) as exc:
            raise EarlierFolderMoved(aside) from exc
        raise
    try:                                        # from here on the build is finished: nothing below may fail it
        mark = unfinished_builds.UnfinishedMark(aside)
    except OSError:
        mark = None
    try:
        for name in files_a_build_would_delete(aside, desktop=True):
            if name != unfinished_builds.MARK and not os.path.lexists(destination / name):
                try:
                    _when_released(lambda: platform_compat.publish_no_replace(
                        aside / name, destination / name, is_directory=_plain_folder(aside / name), require_atomic=True))
                except (OSError, RuntimeError):
                    pass
        _delete_build_files(aside)
    except OSError:
        pass
    finally:
        if mark is not None:
            mark.remove()
    try:
        aside.rmdir()
    except OSError:
        return aside if aside.exists() else None
    return None


class EarlierFolderMoved(BuildError):
    """The earlier folder could be neither replaced nor put back under its name."""

    def __init__(self, folder: Path) -> None:
        super().__init__(f"The earlier folder is complete, but its name is now: {folder}")
        self.folder = folder


#: A virus scanner reads the four fresh game files for a while, and Windows then refuses their folder a new name.
_HELD_SECONDS = 60 if platform_compat.IS_WINDOWS else 0


def _when_released(action: Callable[[], object]) -> None:
    until = time.monotonic() + _HELD_SECONDS
    while True:
        try:
            action()
            return
        except PermissionError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.25)


def _publish_finished(staging: Path, destination: Path, *, replacing: bool, confirmed: bool) -> tuple[Path, Path | None]:
    """Give the finished folder its name. When that is refused, it is kept beside it: a finished build is never thrown away.

    Returns where the build is, and the folder with files of the earlier one that could not be moved over (normally None)."""

    left = None
    try:
        if replacing:
            if not confirmed and any(destination.iterdir()):
                raise BuildError("The empty output folder gained files during the build")
            left = _replace_directory_with_staging(staging, destination)
        else:
            _when_released(lambda: _publish_directory_noreplace(staging, destination))
        return destination, left
    except (OSError, BuildError) as exc:
        if not staging.is_dir():
            raise
        left = getattr(exc, "folder", None)
        for number in range(1, 100):
            kept = destination.with_name(f"{destination.name} (finished{f' {number}' if number > 1 else ''})")
            try:
                _publish_directory_noreplace(staging, kept)
            except FileExistsError:
                continue
            except (OSError, BuildError):
                break
            return kept, left
        return staging, left                    # complete, under the hidden name it was made with


def _publish_directory_noreplace(staging: Path, destination: Path) -> None:
    """Publish the staged build folder to its final name, never overwriting one.

    This is the path-based (``AT_FDCWD``) folder publisher.  The OS-primitive
    layer lives in :mod:`platform_compat`: Linux keeps
    ``renameat2(RENAME_NOREPLACE)`` byte-for-byte; macOS uses
    ``renameatx_np(RENAME_EXCL)``, its atomic exclusive directory rename; a POSIX
    kernel or volume with neither reserves the destination with ``os.mkdir``
    (atomic; refuses an existing name) and ``os.rename``\\ s the staged folder
    onto that placeholder; Windows uses its own ``os.rename``, which natively
    refuses to overwrite an existing destination.  A destination that already
    exists raises :class:`FileExistsError`, exactly as before.

    Only the ``os.mkdir``-reserve fallback is not a single atomic no-clobber
    step, and it is the one mechanism this function refuses to accept: a build
    output must never be able to land on top of a directory another process
    created, so a publish reporting ``atomic_no_clobber=False`` raises
    :class:`BuildError` instead of returning, and no receipt is produced.
    """

    try:
        # require_atomic: this publish must not overwrite anything, so the
        # weak reserve-then-swap fallback is refused BEFORE it runs.  Checking
        # the returned atomic_no_clobber afterwards would be too late -- the
        # swap has already happened by then.
        published = platform_compat.publish_no_replace(
            staging,
            destination,
            dir_fd=None,
            is_directory=True,
            require_atomic=True,
        )
    except FileExistsError as exc:
        raise FileExistsError(destination) from exc
    except platform_compat.NoReplacePublishUnavailable as exc:
        raise BuildError(
            "This system does not provide atomic no-replace folder publishing"
        ) from exc
    if not published.atomic_no_clobber:
        # platform_compat had to fall back to reserve-then-rename, which is two
        # steps: a same-user racer that replaced the reserved placeholder between
        # them would have had its directory overwritten by the swap.  The staged
        # folder is at `destination` by the time we can see that -- there is no
        # mechanism here that could have asked first -- so the only fail-closed
        # move left is to refuse the build rather than hand back a receipt whose
        # "published_atomically" is not true.  It is deliberately NOT rolled
        # back: deleting or renaming `destination` now would act on a name whose
        # ownership is precisely what could not be established.
        raise BuildError(
            "This system published the build folder without an atomic "
            f"no-replace guarantee (mechanism {published.mechanism}): "
            f"{destination} now exists but Mod Studio cannot prove the publish "
            "did not replace a folder another process created at the same "
            "instant. That folder is not a completed build and its manifest's "
            "published_atomically flag was written before the publish, so do "
            "not trust it: inspect the folder and remove it, then build to a "
            "destination on a filesystem that supports atomic no-replace folder "
            "publishing."
        )


def _require_safe_publish(parent: Path) -> None:
    """Try the final step on two empty folders first.

    A drive that cannot finish a build safely (NTFS through the Linux FUSE
    driver, for one) used to be found only after the whole game had been copied and checked.
    """

    with platform_compat.temporary_directory(
        prefix=".apf-drive-check-", dir=parent, ignore_cleanup_errors=True
    ) as probe:
        first = Path(probe) / "a"
        first.mkdir()
        try:
            _publish_directory_noreplace(first, Path(probe) / "b")
        except (BuildError, OSError) as exc:
            raise BuildError(
                "This drive cannot finish a build safely, so nothing was built. "
                "On Linux this happens with some Windows-format (NTFS) drives. "
                f"Choose an output folder on another drive: {parent}"
            ) from exc


class ApfBuildService:
    def __init__(self, source: ApfSource):
        self.source = source
        self._audo_source_fingerprints: (
            apf_audo_exact_slot.SourceAudioFingerprints | None
        ) = None
        self._ausb_source_fingerprints: (
            apf_audo_exact_slot.SourceAudioFingerprints | None
        ) = None

    def _protected_audo_fingerprints(
        self,
    ) -> apf_audo_exact_slot.SourceAudioFingerprints:
        if self._audo_source_fingerprints is None:
            try:
                self._audo_source_fingerprints = (
                    apf_audo_exact_slot.original_audio_fingerprints(
                        self.source.index_0a
                    )
                )
            except apf_audo_exact_slot.ExactSlotImportError as exc:
                raise BuildError(
                    f"Could not protect source AUDO packets during build: {exc}"
                ) from exc
        return self._audo_source_fingerprints

    def _protected_ausb_fingerprints(
        self,
    ) -> apf_audo_exact_slot.SourceAudioFingerprints:
        if self._ausb_source_fingerprints is None:
            try:
                self._ausb_source_fingerprints = (
                    apf_ausb_exact_slot.original_audio_fingerprints(
                        self.source.index_0a
                    )
                )
            except apf_ausb_exact_slot.AusbExactSlotError as exc:
                raise BuildError(
                    f"Could not protect source AUSB packets during build: {exc}"
                ) from exc
        return self._ausb_source_fingerprints

    def _reject_any_source_audio_reuse(self, payload: bytes) -> None:
        """Fail closed if a build payload copies either source-audio family."""

        try:
            apf_audo_exact_slot.reject_source_audio_reuse(
                payload,
                self._protected_audo_fingerprints(),
            )
            apf_ausb_exact_slot.reject_source_audio_reuse(
                payload,
                self._protected_ausb_fingerprints(),
            )
        except (
            apf_audo_exact_slot.ExactSlotImportError,
            apf_ausb_exact_slot.AusbExactSlotError,
        ) as exc:
            raise BuildError(str(exc)) from exc

    def build(
        self,
        modifications: Iterable[Modification],
        output_game: Path,
        progress: Progress = _noop,
        *,
        replace_existing: bool = False,
        options: ApfBuildOptions = ApfBuildOptions(),
    ) -> BuildReceipt:
        # Texture packages that outgrow their span are appended at the end of
        # the build, so no writer has to refuse a picture for its size.
        with apf_room.moving():
            return self._build(
                modifications, output_game, progress,
                replace_existing=replace_existing, options=options,
            )

    def _build(
        self,
        modifications: Iterable[Modification],
        output_game: Path,
        progress: Progress,
        *,
        replace_existing: bool,
        options: ApfBuildOptions,
    ) -> BuildReceipt:
        if not isinstance(options, ApfBuildOptions):
            raise BuildError("Choose validated APF build options")
        output_game = output_game.expanduser().absolute().resolve(strict=False)
        source_root = self.source.game_root.resolve(strict=True)
        if output_game == source_root or output_game.is_relative_to(source_root):
            raise BuildError(
                "Choose an output folder outside the untouched source game folder"
            )
        replacing = False
        if output_game.exists():
            if not output_game.is_dir() or output_game.is_symlink():
                raise BuildError(
                    f"Replace target must be a regular directory: {output_game}"
                )
            if not replace_existing and any(output_game.iterdir()):
                raise FileExistsError(
                    f"Choose an empty or new output folder; this already contains files: {output_game}"
                )
            replacing = True
            if source_root.is_relative_to(output_game):
                raise BuildError(f"Your original game lies in this folder ({source_root}), and a build replaces its folder. "
                                 f"Choose an empty folder. Nothing was changed: {output_game}")
            others = files_a_build_would_delete(output_game)
            if others and not is_game_folder(output_game):
                raise BuildError(
                    "A build replaces its folder as a whole, and this folder also holds other files: "
                    f"{', '.join(others[:5])}{' and more' if len(others) > 5 else ''}. Choose an empty folder or the folder of an "
                    f"earlier build. Nothing was changed: {output_game}"
                )
            _require_free_to_replace(output_game)
        output_game.parent.mkdir(parents=True, exist_ok=True)
        unfinished_builds.remove_abandoned(output_game.parent, _others_in_unfinished, _clear_unfinished)
        _require_build_space(output_game.parent)
        _require_safe_publish(output_game.parent)
        source_before = sha256_file(
            self.source.index_0a, progress, stage="Confirming untouched source"
        )
        if source_before != EXPECTED_0A_SHA256:
            raise BuildError("The source 0A changed after it was loaded")
        edits = tuple(sorted(modifications, key=lambda item: item.asset_id))
        if len({item.asset_id for item in edits}) != len(edits):
            raise BuildError("The same APF asset was selected more than once")
        try:
            play_design.check_composition(edits)
        except ValidationError as exc:
            raise BuildError(str(exc)) from exc
        crest_designs = tuple(
            item for item in edits if item.kind == HELMET_CREST_DESIGN_KIND
        )
        try:
            validate_crest_set(crest_designs)
        except HelmetCrestDesignError as exc:
            raise BuildError(str(exc)) from exc
        if crest_designs:
            try:
                crest_metadata = validate_helmet_crest_metadata(
                    crest_designs[0].asset_id,
                    crest_designs[0].kind,
                    crest_designs[0].metadata,
                )
            except HelmetCrestDesignError as exc:
                raise BuildError(str(exc)) from exc
            if (
                crest_metadata["profile"] == FULL_SHELL_CREST_PROFILE
                and any(item.kind == "digital_font" for item in edits)
            ):
                raise BuildError(
                    "The full-shell helmet crest wrap and digital_font both edit "
                    "outer 1310. Revert one before building; combining them needs "
                    "the future outer-1310 composite compiler."
                )
        progress("Compiling mod edits", 0, max(1, len(edits)))
        compiled: dict[int, tuple[bytes, dict[str, object]]] = {}
        raw_overlays: list[_CompiledBuildSpan] = []
        edit_rows: list[dict[str, object]] = []
        localization_groups: dict[int, list[Modification]] = {}
        roster_identity_group: list[Modification] = []
        player_rating_group: list[Modification] = []
        player_position_group: list[Modification] = []
        custom_team_appearance_group: list[Modification] = []
        uniform_equipment_color_group: list[Modification] = []
        play_assignment_route_group: list[Modification] = []
        package_map_group: list[Modification] = []
        coverage_group: list[Modification] = []
        play_design_group: list[Modification] = []
        scheme_group: list[Modification] = []
        playcalling_group: list[Modification] = []
        splb_membership_group: list[Modification] = []
        helmet_crest_design_group: list[Modification] = []
        audo_overlay_group: list[Modification] = []
        ausb_overlay_group: list[Modification] = []
        number_groups: dict[int, list[Modification]] = {}
        field_art_group: list[Modification] = []
        field_material_group: list[Modification] = []
        replacement_hashes: dict[str, str] = {}
        overflowed: list[apf_texture_patch.AllocationOverflowError] = []
        for index, modification in enumerate(edits, start=1):
            try:
                replacement_before = sha256_file(
                    modification.replacement_path,
                    stage=f"Checking replacement {modification.asset_id}",
                )
            except (OSError, ValueError) as exc:
                raise BuildError(
                    f"Could not read replacement for {modification.asset_id}: {exc}"
                ) from exc
            if replacement_before != modification.replacement_sha256:
                raise BuildError(
                    f"Replacement changed after import: {modification.asset_id}"
                )
            replacement_hashes[modification.asset_id] = replacement_before
            if modification.kind == "localization_text":
                try:
                    outer_index, _inner_index, _pool_index = (
                        apf_txt_loc_patch.parse_asset_id(modification.asset_id)
                    )
                except apf_txt_loc_patch.TextPatchError as exc:
                    raise BuildError(str(exc)) from exc
                localization_groups.setdefault(outer_index, []).append(modification)
            elif modification.kind == "roster_identity_text":
                roster_identity_group.append(modification)
            elif modification.kind == "player_base_rating":
                player_rating_group.append(modification)
            elif modification.kind == "player_position":
                player_position_group.append(modification)
            elif modification.kind == "custom_team_appearance":
                custom_team_appearance_group.append(modification)
            elif modification.kind == "uniform_equipment_colors":
                uniform_equipment_color_group.append(modification)
            elif modification.kind == PLAY_ASSIGNMENT_ROUTE_KIND:
                play_assignment_route_group.append(modification)
            elif modification.kind == PACKAGE_MAP_KIND:
                package_map_group.append(modification)
            elif modification.kind == field_material_service.PROVIDER_KIND:
                field_material_group.append(modification)
            elif modification.kind == coverage.PROVIDER_KIND:
                coverage_group.append(modification)
            elif modification.kind == play_design.PROVIDER_KIND:
                play_design_group.append(modification)
            elif modification.kind == scheme_service.PROVIDER_KIND:
                scheme_group.append(modification)
            elif modification.kind == playcalling_service.PROVIDER_KIND:
                playcalling_service.read_profile(modification)
                playcalling_group.append(modification)
            elif modification.kind == SPLB_MEMBERSHIP_KIND:
                splb_membership_group.append(modification)
            elif modification.kind == HELMET_CREST_DESIGN_KIND:
                helmet_crest_design_group.append(modification)
            elif modification.kind == AUDO_EXACT_SLOT_KIND:
                audo_overlay_group.append(modification)
            elif modification.kind == AUSB_EXACT_SLOT_KIND:
                ausb_overlay_group.append(modification)
            elif modification.kind == NUMBER_TEXTURE_KIND:
                entry_index = modification.metadata.get("entry_index")
                if type(entry_index) is not int:
                    raise BuildError(
                        f"Jersey-number edit is missing its package: {modification.asset_id}"
                    )
                number_groups.setdefault(entry_index, []).append(modification)
            elif modification.kind == FIELD_ART_EDIT_KIND:
                field_art_group.append(modification)
            else:
                try:
                    outer_index, entry_bytes, writer_schema = self._compile(
                        modification
                    )
                except apf_texture_patch.AllocationOverflowError as exc:
                    # Collect these and report the whole set once.
                    overflowed.append(exc)
                    progress("Compiling mod edits", index, max(1, len(edits)))
                    continue
                if outer_index in compiled:
                    raise BuildError(
                        f"Two edits resolve to the same APF outer entry {outer_index}"
                    )
                compiled[outer_index] = (
                    entry_bytes,
                    {
                        "asset_id": modification.asset_id,
                        "kind": modification.kind,
                        "outer_index": outer_index,
                        "replacement_png_sha256": modification.replacement_sha256,
                        "entry_size": len(entry_bytes),
                        "entry_sha256": _hash_bytes(entry_bytes),
                        "writer_schema": writer_schema,
                    },
                )
                edit_rows.append(compiled[outer_index][1])
            progress("Compiling mod edits", index, max(1, len(edits)))
        for outer_index, group in sorted(number_groups.items()):
            replacements: dict[str, Path] = {}
            for modification in group:
                name = modification.metadata.get("name")
                if not isinstance(name, str) or name in replacements:
                    raise BuildError(
                        f"Jersey-number edit identity changed: {modification.asset_id}"
                    )
                if (
                    modification.metadata.get("entry_index") != outer_index
                    or type(modification.metadata.get("file_index")) is not int
                    or type(modification.metadata.get("slot_index")) is not int
                ):
                    raise BuildError(
                        f"Jersey-number target metadata changed: {modification.asset_id}"
                    )
                replacements[name] = modification.replacement_path
            try:
                result = compile_number_package_patch(
                    self.source.index_0a, outer_index, replacements
                )
            except apf_texture_patch.AllocationOverflowError as exc:
                overflowed.append(exc)
                continue
            except NumberPatchError as exc:
                raise BuildError(
                    f"Could not compile jersey-number package {outer_index}: {exc}"
                ) from exc
            if outer_index in compiled:
                raise BuildError(
                    f"Jersey-number edits collide with another APF outer entry {outer_index} edit"
                )
            compiled[outer_index] = (
                result.entry_bytes,
                {
                    "asset_ids": tuple(item.asset_id for item in group),
                    "kind": NUMBER_TEXTURE_KIND,
                    "outer_index": outer_index,
                    "staged_digits": list(result.manifest.get("staged_digits", ())),
                    "replacement_png_sha256s": {
                        item.asset_id: item.replacement_sha256 for item in group
                    },
                    "entry_size": len(result.entry_bytes),
                    "entry_sha256": _hash_bytes(result.entry_bytes),
                    "writer_schema": NUMBER_TEXTURE_WRITER_SCHEMA,
                    "remaining_package_budget_bytes": result.manifest.get(
                        "remaining_package_budget_bytes"
                    ),
                },
            )
            edit_rows.append(compiled[outer_index][1])
        if overflowed:
            # Art that outgrows its package gets a larger place below, so this
            # only reports a writer that has no such route. Name them all at once.
            raise BuildError(
                "These replacements do not fit and nothing was written:\n\n"
                + "\n".join(f"• {item}" for item in overflowed)
            )
        if audo_overlay_group:
            coordinates = tuple(
                self._audo_coordinates(modification)
                for modification in audo_overlay_group
            )
            try:
                resolved_targets = apf_audo_exact_slot.resolve_targets(
                    self.source.index_0a, coordinates
                )
            except apf_audo_exact_slot.ExactSlotImportError as exc:
                raise BuildError(
                    f"Could not resolve exact-slot audio targets: {exc}"
                ) from exc
            for modification, coordinates_key in zip(
                audo_overlay_group, coordinates
            ):
                resolved = resolved_targets.get(coordinates_key)
                if resolved is None:
                    raise BuildError(
                        "Exact-slot audio batch resolver omitted "
                        f"{modification.asset_id}"
                    )
                overlay, row = self._compile_audo_exact_slot_overlay(
                    modification, resolved
                )
                raw_overlays.append(overlay)
                edit_rows.append(row)
        if ausb_overlay_group:
            overlays, rows = self._compile_ausb_exact_slot_overlays(
                tuple(ausb_overlay_group)
            )
            raw_overlays.extend(overlays)
            edit_rows.extend(rows)
        if helmet_crest_design_group:
            crest_entries, crest_row = self._compile_helmet_crests(
                tuple(helmet_crest_design_group), progress
            )
            for outer_index, entry_bytes in crest_entries.items():
                if outer_index in compiled:
                    raise BuildError(
                        "The helmet crest design collides with another APF edit at "
                        f"outer {outer_index}"
                    )
                compiled[outer_index] = (entry_bytes, crest_row)
            edit_rows.append(crest_row)
        for outer_index, entry_bytes, row in self._compile_field_art(field_art_group):
            if outer_index in compiled:
                raise BuildError(f"Field Art collides with another APF edit at outer {outer_index}")
            compiled[outer_index] = (entry_bytes, row)
            edit_rows.append(row)
        for outer_index, group in sorted(localization_groups.items()):
            if outer_index in compiled:
                raise BuildError(
                    f"Text edits collide with another APF outer entry {outer_index} edit"
                )
            replacements: dict[int, str] = {}
            for modification in group:
                try:
                    parsed_outer, parsed_inner, pool_index = (
                        apf_txt_loc_patch.parse_asset_id(modification.asset_id)
                    )
                    text = decode_text_payload(
                        modification.replacement_path.read_bytes(),
                        modification.asset_id,
                    )
                except (OSError, ProjectError, apf_txt_loc_patch.TextPatchError) as exc:
                    raise BuildError(
                        f"Could not read text replacement {modification.asset_id}: {exc}"
                    ) from exc
                if pool_index in replacements:
                    raise BuildError(
                        f"Text pool allocation {pool_index} was edited twice"
                    )
                expected_name = apf_txt_loc_patch.TABLE_TARGETS.get(parsed_outer)
                metadata = modification.metadata
                if (
                    parsed_outer != outer_index
                    or expected_name is None
                    or parsed_inner != expected_name[0]
                    or metadata.get("outer_index") != parsed_outer
                    or metadata.get("inner_index") != parsed_inner
                    or metadata.get("pool_index") != pool_index
                    or metadata.get("table_name") != expected_name[1]
                ):
                    raise BuildError(
                        f"Text target metadata changed: {modification.asset_id}"
                    )
                replacements[pool_index] = text
            try:
                result = apf_txt_loc_patch.build_table_patch(
                    self.source.index_0a,
                    outer_index,
                    replacements,
                )
            except apf_txt_loc_patch.TextPatchError as exc:
                raise BuildError(f"Could not compile APF text edits: {exc}") from exc
            receipt_rows = {
                str(row["asset_id"]): row
                for row in result.manifest.get("edits", ())
                if isinstance(row, dict) and "asset_id" in row
            }
            for modification in group:
                receipt = receipt_rows.get(modification.asset_id)
                if receipt is None or any(
                    modification.metadata.get(key) != receipt.get(key)
                    for key in (
                        "pool_index",
                        "reference_count",
                        "maximum_utf16_units",
                    )
                ):
                    raise BuildError(
                        f"Text allocation changed: {modification.asset_id}"
                    )
            row = {
                "asset_ids": tuple(item.asset_id for item in group),
                "kind": "localization_text_batch",
                "outer_index": outer_index,
                "replacement_payload_sha256s": {
                    item.asset_id: item.replacement_sha256 for item in group
                },
                "entry_size": len(result.entry_bytes),
                "entry_sha256": _hash_bytes(result.entry_bytes),
                "writer_schema": str(result.manifest.get("schema")),
                "writer_mode": str(result.manifest.get("mode")),
            }
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        roster_group_count = sum(
            bool(group)
            for group in (
                roster_identity_group,
                player_rating_group,
                player_position_group,
                custom_team_appearance_group,
                uniform_equipment_color_group,
            )
        )
        if roster_group_count >= 2:
            result, row = self._compile_roster_composite_groups(
                tuple(roster_identity_group),
                tuple(player_rating_group),
                tuple(player_position_group),
                tuple(custom_team_appearance_group),
                tuple(uniform_equipment_color_group),
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    f"Combined ROST edits collide with another APF outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        elif roster_identity_group:
            result, row = self._compile_roster_identity_group(
                tuple(roster_identity_group)
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    f"Roster-name edits collide with another APF outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        elif player_rating_group:
            result, row = self._compile_player_rating_group(
                tuple(player_rating_group)
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    f"Player-rating edits collide with another APF outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        elif player_position_group:
            result, row = self._compile_player_position_group(
                tuple(player_position_group)
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    f"Player-position edits collide with another APF outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        elif custom_team_appearance_group:
            result, row = self._compile_custom_team_appearance_group(
                tuple(custom_team_appearance_group)
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    "Custom-team appearance edits collide with another APF "
                    f"outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        elif uniform_equipment_color_group:
            result, row = self._compile_uniform_equipment_color_group(
                tuple(uniform_equipment_color_group)
            )
            outer_index = result.outer_index
            if outer_index in compiled:
                raise BuildError(
                    "Uniform equipment-color edits collide with another APF "
                    f"outer entry {outer_index} edit"
                )
            compiled[outer_index] = (result.entry_bytes, row)
            edit_rows.append(row)
        if play_design_group and (
            play_assignment_route_group or package_map_group or splb_membership_group
        ):
            # Design Play/Formation goes first; Assignment Routes, Who lines up and Fine-tune
            # Plays are compiled on top of its MASTER and CPU books (one ordered compile).
            for outer_index, entry_bytes, row in self._compile_design_combined(
                play_design_group[0],
                tuple(play_assignment_route_group),
                tuple(package_map_group),
                tuple(splb_membership_group),
            ):
                if outer_index in compiled:
                    raise BuildError(
                        "Design Play/Formation and its stacked edits collide with another edit at "
                        f"outer {outer_index}"
                    )
                compiled[outer_index] = (entry_bytes, row)
                edit_rows.append(row)
            play_design_group = []
            play_assignment_route_group = []
            package_map_group = []
            splb_membership_group = []
        if play_assignment_route_group or package_map_group or coverage_group:
            outer_index, entry_bytes, row = self._compile_master_play_edits(
                routes=tuple(play_assignment_route_group),
                package_maps=tuple(package_map_group),
                coverage_profiles=tuple(coverage_group),
            )
            if outer_index in compiled:
                raise BuildError(
                    "APF MASTER PLAY edits collide with another edit at outer "
                    f"{outer_index}"
                )
            compiled[outer_index] = (entry_bytes, row)
            edit_rows.append(row)
        if scheme_group:
            if len(scheme_group) != 1:
                raise BuildError("Only one Scheme Presets profile may be staged")
            profile = scheme_group[0]
            try:
                recipes = scheme_service.read_profile(profile)
                changes = []
                for item in splb_membership_group:
                    change = decode_splb_membership_payload(item.replacement_path.read_bytes(), item.asset_id)
                    if change != splb_change_from_mapping(item.metadata):
                        raise ValidationError("Stock-playbook edit metadata changed")
                    changes.append(change)
                results = scheme_service.compile_recipes(self.source.index_0a, recipes, changes)
            except (OSError, ValidationError) as exc:
                raise BuildError(f"Could not compile Scheme Presets: {exc}") from exc
            preset_outers = set()
            for outer_index, entry_bytes, report in results:
                if outer_index in compiled:
                    raise BuildError(f"Scheme Presets collide with another edit at outer {outer_index}")
                preset_outers.add(outer_index)
                selected = tuple(m for m, c in zip(splb_membership_group, changes) if c.outer_index == outer_index)
                all_mods = (*selected, profile)
                row = {
                    "asset_ids": tuple(m.asset_id for m in all_mods),
                    "kind": scheme_service.PROVIDER_KIND, "outer_index": outer_index,
                    "replacement_payload_sha256s": {m.asset_id: m.replacement_sha256 for m in all_mods},
                    "entry_size": len(entry_bytes), "entry_sha256": _hash_bytes(entry_bytes),
                    "writer_schema": scheme_service.SCHEMA,
                    "writer_mode": "selectors_then_scheme_preset",
                    "verification": report, "personnel_availability": report["personnel_availability"],
                    "runtime_status": "UNWITNESSED",
                }
                compiled[outer_index] = (entry_bytes, row)
                edit_rows.append(row)
            splb_membership_group = [m for m, c in zip(splb_membership_group, changes) if c.outer_index not in preset_outers]
        if splb_membership_group:
            for outer_index, entry_bytes, row in self._compile_splb_membership(
                tuple(splb_membership_group)
            ):
                if outer_index in compiled:
                    raise BuildError(
                        "Fine-tune Plays edits collide with another edit at outer "
                        f"{outer_index}"
                    )
                compiled[outer_index] = (entry_bytes, row)
                edit_rows.append(row)
        for modification in play_design_group:
            try:
                result = play_design.compile_modification(self.source.index_0a, modification)
            except (OSError, ValidationError) as exc:
                raise BuildError(f"Could not compile APF design: {exc}") from exc
            receipts = {item["outer"]: item for item in result.report["resources"]}
            for outer_index, entry_bytes in sorted(result.entries.items()):
                if outer_index in compiled:
                    raise BuildError(f"Design Play/Formation collides with another edit at outer {outer_index}")
                row = {
                    "asset_ids": (modification.asset_id,), "kind": play_design.PROVIDER_KIND,
                    "outer_index": outer_index,
                    "replacement_payload_sha256s": {modification.asset_id: modification.replacement_sha256},
                    "entry_size": len(entry_bytes), "entry_sha256": _hash_bytes(entry_bytes),
                    "writer_schema": play_design.SCHEMA,
                    "writer_mode": "bounded_master_and_cpu_design",
                    "verification": receipts[outer_index], "design_verification": result.report["design"],
                    "runtime_status": "UNWITNESSED", "cpu_books_only": True,
                }
                compiled[outer_index] = (entry_bytes, row)
                edit_rows.append(row)
        seen_field_materials = set()
        for modification in field_material_group:
            try:
                profile = field_material_service.read_profile(modification)
                outer = profile["outer_index"]
                if outer in seen_field_materials:
                    raise BuildError(f"Duplicate field opacity recipe for outer {outer}")
                seen_field_materials.add(outer)
                previous = compiled.get(outer)
                entry_bytes, report = field_material_service.compile_modification(
                    self.source.index_0a, modification, previous[0] if previous else None)
            except (OSError, ValidationError) as exc:
                raise BuildError(f"Could not compile field opacity: {exc}") from exc
            prior_row = previous[1] if previous else {}
            prior_ids = prior_row.get("asset_ids", (prior_row["asset_id"],) if "asset_id" in prior_row else ())
            row = {
                "asset_ids": (*prior_ids, modification.asset_id), "kind": field_material_service.PROVIDER_KIND,
                "outer_index": outer, "entry_size": len(entry_bytes), "entry_sha256": _hash_bytes(entry_bytes),
                "replacement_payload_sha256s": {**prior_row.get("replacement_payload_sha256s", {}),
                                                 modification.asset_id: modification.replacement_sha256},
                "writer_schema": field_material_service.SCHEMA, "writer_mode": "field_material_alpha",
                "verification": report, "composed_texture_receipt": prior_row or None,
                "runtime_status": "UNWITNESSED",
            }
            if previous:
                edit_rows.remove(prior_row)
            compiled[outer] = (entry_bytes, row)
            edit_rows.append(row)
        for modification in edits:
            try:
                replacement_after = sha256_file(
                    modification.replacement_path,
                    stage=f"Rechecking replacement {modification.asset_id}",
                )
            except (OSError, ValueError) as exc:
                raise BuildError(
                    f"Could not recheck replacement for {modification.asset_id}: {exc}"
                ) from exc
            if replacement_after != replacement_hashes[modification.asset_id]:
                raise BuildError(
                    f"Replacement changed while compiling: {modification.asset_id}"
                )
        if not edits:
            progress("Compiling mod edits", 1, 1)
        try:
            source_archive = apf_outer.parse_archive(self.source.index_0a)
        except apf_outer.FormatError as exc:
            raise BuildError(f"Could not map the APF source archive: {exc}") from exc
        spans: list[_CompiledBuildSpan] = list(raw_overlays)
        moved: dict[int, bytes] = {}
        for outer_index, (entry_bytes, _row) in compiled.items():
            try:
                entry = source_archive.entries[outer_index]
            except IndexError as exc:
                raise BuildError(f"Compiled edit targets missing outer {outer_index}") from exc
            if (
                len(entry_bytes) > entry.size
                and len(entry_bytes) % source_archive.alignment == 0
                and _row.get("kind") in MOVABLE_TEXTURE_KINDS
            ):
                moved[outer_index] = entry_bytes
                continue
            if (
                len(entry.segments) != 1
                or entry.segments[0].pack_name != "0A"
                or len(entry_bytes) != entry.size
            ):
                raise BuildError(
                    f"Outer {outer_index} is not one fixed-size 0A allocation"
                )
            row = compiled[outer_index][1]
            row_asset_ids = row.get("asset_ids")
            if isinstance(row_asset_ids, (tuple, list)):
                asset_ids = tuple(str(value) for value in row_asset_ids)
            else:
                row_asset_id = row.get("asset_id")
                if not isinstance(row_asset_id, str):
                    raise BuildError(
                        f"Compiled outer {outer_index} lost its asset identity"
                    )
                asset_ids = (row_asset_id,)
            spans.append(
                _CompiledBuildSpan(
                    pack_name="0A",
                    offset=entry.segments[0].pack_offset,
                    data=entry_bytes,
                    outer_index=outer_index,
                    asset_ids=asset_ids,
                    kind=str(row.get("kind", "whole_outer_entry")),
                    writer_schema=str(row.get("writer_schema", "unknown")),
                    reparse_owner=True,
                )
            )
        spans = self._normalize_compiled_spans(spans)
        changed_pack_names = tuple(sorted({span.pack_name for span in spans}))
        source_pack_hashes_before = {"0A": source_before}
        for pack_name in changed_pack_names:
            if pack_name == "0A":
                continue
            source_pack = self.source.game_root / pack_name
            source_pack_hash = sha256_file(
                source_pack,
                progress,
                stage=f"Confirming untouched source {pack_name}",
            )
            if source_pack_hash != EXPECTED_TREE[pack_name][1]:
                raise BuildError(
                    f"The source {pack_name} changed after it was loaded"
                )
            source_pack_hashes_before[pack_name] = source_pack_hash
        staging = Path(
            platform_compat.temporary_folder(
                prefix=f".{output_game.name}.building-", dir=output_game.parent
            )
        )
        mark, finished = None, False
        try:
            mark = unfinished_builds.UnfinishedMark(staging)
            total = sum(size for size, _digest in EXPECTED_TREE.values())
            completed = 0
            for relative, (expected_size, expected_hash) in EXPECTED_TREE.items():
                source_path = self.source.game_root / relative
                if source_path.stat().st_size != expected_size:
                    raise BuildError(f"Source game file changed size: {relative}")
                copied = _copy_regular(
                    source_path,
                    staging / relative,
                    progress,
                    completed,
                    total,
                )
                if copied != expected_size:
                    raise BuildError(f"Did not copy all bytes of {relative}")
                completed += copied
            output_0a = staging / "0A"
            self._apply_compiled_spans(staging, spans, progress)
            output_sha = self._verify_composed(staging, spans, progress, moved)
            playcalling_receipt = None
            if playcalling_group:
                if len(playcalling_group) != 1:
                    raise BuildError("Only one CPU Play Calling recipe may be built")
                playcalling_receipt = playcalling_build.finalize(output_0a, playcalling_group[0], progress)
                output_sha = sha256_file(output_0a, progress, stage="Hashing completed team books")
            final_outer_indices = {i: i for i, _entry in enumerate(source_archive.entries)}
            if playcalling_receipt:
                final_by_name = {entry.name_id: entry.table_index for entry in apf_outer.parse_archive(output_0a).entries}
                final_outer_indices = {entry.table_index: final_by_name[entry.name_id] for entry in source_archive.entries}
                for row in edit_rows:
                    if isinstance(row.get("outer_index"), int):
                        old_outer = row["outer_index"]
                        row["source_outer_index"] = old_outer
                        row["name_id"] = source_archive.entries[old_outer].name_id
                        row["outer_index"] = final_outer_indices[old_outer]
            moved_receipt = None
            if moved:
                progress("Giving larger textures more room", 0, 1)
                try:
                    moved_receipt = apf_room.move_entries(
                        output_0a,
                        {source_archive.entries[index].name_id: data for index, data in moved.items()},
                        raw=frozenset({apf_logocache_verify.PAYLOAD_NAME_ID}),
                    )
                except (OSError, ValueError) as exc:
                    raise BuildError(f"Could not give the larger textures more room: {exc}") from exc
                output_sha = sha256_file(output_0a, progress, stage="Hashing the finished game")
            try:
                book_identity = disc_book_identity_report(output_0a)
            except (OSError, ValueError, RuntimeError, ValidationError) as exc:
                raise BuildError(f"Book Identity reparse failed: {exc}") from exc
            source_after = sha256_file(
                self.source.index_0a,
                progress,
                stage="Confirming source remained untouched",
            )
            if source_after != source_before:
                raise BuildError("The source changed during the build")
            for pack_name, source_pack_hash_before in source_pack_hashes_before.items():
                if pack_name == "0A":
                    continue
                source_pack_hash_after = sha256_file(
                    self.source.game_root / pack_name,
                    progress,
                    stage=f"Confirming source {pack_name} remained untouched",
                )
                if source_pack_hash_after != source_pack_hash_before:
                    raise BuildError(
                        f"The source {pack_name} changed during the build"
                    )
            manifest_document = {
                "schema": BUILD_SCHEMA,
                "game": "apf2k8_xbox360",
                "mode": "modded" if edits or options.charge_abilities else "clean_copy",
                "source": {
                    "0a_sha256_before": source_before,
                    "0a_sha256_after": source_after,
                    "opened_read_only": True,
                    "source_modified": False,
                },
                "output": {
                    "type": "complete_extracted_game_directory",
                    "launch_file": "default.xex",
                    "0a_size": output_0a.stat().st_size,
                    "0a_sha256": output_sha,
                    # Written into the staging folder before the publish, so it
                    # is a claim about something that has not happened yet.  It
                    # is true of every build this service completes, because
                    # _publish_directory_noreplace accepts only a single atomic
                    # no-clobber mechanism and raises BuildError on any other --
                    # so no BuildReceipt is ever returned for a folder published
                    # some weaker way.  The one case where this line can be read
                    # off a folder it is not true of is that BuildError itself:
                    # the fallback publish has already put the staged folder in
                    # place by the time its mechanism is visible, and it is not
                    # rolled back, so the error names that folder and says to
                    # remove it rather than trust the manifest inside it.
                    "published_atomically": True,
                },
                "edit_count": len(edits),
                "book_identity": book_identity,
                "playcalling": playcalling_receipt,
                "moved_textures": moved_receipt,
                "build_options": {"charge_abilities": options.charge_abilities},
                "compiled_entry_count": len(compiled),
                "compiled_span_count": len(spans),
                "compiled_raw_overlay_count": len(raw_overlays),
                "compiled_span_packs": changed_pack_names,
                "edits": edit_rows,
                "verification": {
                    "scope": (
                        "before_cpu_playcalling_finalizer" if playcalling_receipt
                        else "before_larger_textures_moved" if moved_receipt else "completed_build"
                    ),
                    "all_bytes_outside_changed_outer_entries_identical": True,
                    "all_bytes_outside_compiled_spans_identical": True,
                    "all_changed_pack_bytes_outside_compiled_spans_identical": True,
                    "all_compiled_spans_match_exactly": True,
                    "all_changed_entries_reparsed": all(
                        span.reparse_owner for span in spans
                    ),
                    "all_applicable_changed_entries_reparsed": True,
                    "all_unchanged_packs_match_retail": True,
                    "all_unchanged_sibling_files_match_retail": True,
                    "source_and_output_are_distinct_inodes": True,
                },
                "distribution": {
                    "build_contains_user_owned_retail_data": True,
                    "build_must_not_be_redistributed": True,
                    "share_the_apf2k8mod_project_instead": True,
                },
            }
            if options.charge_abilities:
                from mod_editor.core.apf2k8_charge_abilities import export_build
                manifest_document["charge_abilities"] = export_build(staging)
            manifest_stage = staging / ".apf2k8-mod-studio-build.json"
            with manifest_stage.open("xb") as stream:
                stream.write(
                    (json.dumps(manifest_document, indent=2, sort_keys=True) + "\n").encode(
                        "utf-8"
                    )
                )
                stream.flush()
                os.fsync(stream.fileno())
            mark.remove()
            finished = True
            wanted = output_game
            output_game, files_left_in = _publish_finished(staging, output_game, replacing=replacing, confirmed=replace_existing)
            final_manifest = output_game / manifest_stage.name
            return BuildReceipt(
                output_game=output_game,
                output_0a=output_game / "0A",
                manifest=final_manifest,
                modified_assets=tuple(item.asset_id for item in edits),
                changed_outer_entries=tuple(
                    sorted(
                        {
                            final_outer_indices[item.outer_index]
                            for item in spans
                            if item.reparse_owner
                        }
                        | {row["outer_index"] for row in (playcalling_receipt or {}).get("resources", ())}
                        | {row["outer_index"] for row in (moved_receipt or {}).get("moved", ())}
                    )
                ),
                output_0a_sha256=output_sha,
                source_unchanged=True,
                teams_now_own_books=tuple(playcalling_receipt["teams_now_own_books"]) if playcalling_receipt else (),
                kept_instead_of=None if output_game == wanted else wanted,
                files_left_in=files_left_in,
            )
        except BaseException:
            if mark is not None:
                mark.remove()
            if not finished:
                shutil.rmtree(staging, ignore_errors=True)
            raise

    @staticmethod
    def _normalize_compiled_spans(
        spans: Iterable[_CompiledBuildSpan],
    ) -> list[_CompiledBuildSpan]:
        """Sort typed spans and reject collisions within each physical pack."""

        ordered = sorted(
            spans,
            key=lambda item: (
                item.pack_name,
                item.offset,
                item.end,
                item.label,
            ),
        )
        previous_by_pack: dict[str, _CompiledBuildSpan] = {}
        for current in ordered:
            previous = previous_by_pack.get(current.pack_name)
            if previous is not None and previous.end > current.offset:
                raise BuildError(
                    "Compiled APF edit spans overlap in "
                    f"{current.pack_name}: {previous.label} and {current.label}"
                )
            previous_by_pack[current.pack_name] = current
        return ordered

    @staticmethod
    def _apply_compiled_spans(
        output_root: Path,
        spans: Iterable[_CompiledBuildSpan],
        progress: Progress = _noop,
    ) -> None:
        """Apply already-normalized spans to their staged physical packs."""

        ordered = ApfBuildService._normalize_compiled_spans(spans)
        spans_by_pack: dict[str, list[_CompiledBuildSpan]] = {}
        for span in ordered:
            spans_by_pack.setdefault(span.pack_name, []).append(span)
        completed = 0
        for pack_name, pack_spans in sorted(spans_by_pack.items()):
            output_pack = output_root / pack_name
            descriptor = os.open(
                output_pack,
                os.O_RDWR
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
            )
            try:
                pack_size = os.fstat(descriptor).st_size
                for span in pack_spans:
                    if span.end > pack_size:
                        raise BuildError(
                            f"Compiled {pack_name} span exceeds its pack: "
                            f"{span.label}"
                        )
                for span in pack_spans:
                    progress("Applying compiled APF edits", completed, len(ordered))
                    cursor = 0
                    while cursor < span.size:
                        written = platform_compat.pwrite(
                            descriptor,
                            span.data[cursor:],
                            span.offset + cursor,
                        )
                        if written <= 0:
                            raise BuildError(f"Short write for {span.label}")
                        cursor += written
                    completed += 1
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def _compile_audo_exact_slot_overlay(
        self,
        modification: Modification,
        resolved: apf_audo_exact_slot.ResolvedExactSlot,
    ) -> tuple[_CompiledBuildSpan, dict[str, object]]:
        """Resolve and compile one source-bound standalone AUDO packet slot.

        The project payload is not a generic binary patch.  Its logical
        outer/inner identity is resolved again against the untouched source;
        the owning SRAM block must be physically uncompressed in 0A; source
        shape metadata must match the project target; and the stored packets
        pass the dedicated XMA1 validator before this method returns a span.
        """

        if modification.kind != AUDO_EXACT_SLOT_KIND:
            raise BuildError(
                f"Unsupported raw overlay kind: {modification.kind}"
            )
        outer_index, inner_index = self._audo_coordinates(modification)
        metadata = modification.metadata
        if (
            metadata.get("outer_table_index") != outer_index
            or metadata.get("inner_file_index") != inner_index
            or metadata.get("writer_schema") != AUDO_EXACT_SLOT_WRITER_SCHEMA
        ):
            raise BuildError(
                f"Exact-slot audio target metadata changed: {modification.asset_id}"
            )
        if (
            resolved.asset_id != modification.asset_id
            or resolved.outer_index != outer_index
            or resolved.inner_index != inner_index
            or resolved.pack_name != "0A"
            or resolved.pack_offset < 0
            or resolved.encoded_size != resolved.target.encoded_size
        ):
            raise BuildError(
                f"Exact-slot audio source identity changed: {modification.asset_id}"
            )
        expected_metadata = {
            "encoded_size": resolved.target.encoded_size,
            "sample_rate": resolved.target.sample_rate,
            "channel_count": resolved.target.channels,
            "declared_sample_count": resolved.target.declared_sample_count,
            "packet_count": resolved.target.encoded_size // 0x800,
        }
        if any(
            type(value) is not int
            or modification.metadata.get(key) != value
            for key, value in expected_metadata.items()
        ):
            raise BuildError(
                f"Exact-slot audio source shape changed: {modification.asset_id}"
            )
        try:
            replacement_data = modification.replacement_path.read_bytes()
            replacement_payload = apf_audo_exact_slot.validate_stored_payload(
                replacement_data, resolved.target
            )
        except (OSError, apf_audo_exact_slot.ExactSlotImportError) as exc:
            raise BuildError(
                f"Could not compile exact-slot audio replacement "
                f"{modification.asset_id}: {exc}"
            ) from exc
        self._reject_any_source_audio_reuse(replacement_payload)
        if (
            len(replacement_payload) != resolved.encoded_size
            or _hash_bytes(replacement_payload)
            != modification.replacement_sha256
        ):
            raise BuildError(
                f"Exact-slot audio replacement changed: {modification.asset_id}"
            )
        overlay = _CompiledBuildSpan(
            pack_name=resolved.pack_name,
            offset=resolved.pack_offset,
            data=replacement_payload,
            outer_index=outer_index,
            asset_ids=(modification.asset_id,),
            kind=AUDO_EXACT_SLOT_KIND,
            writer_schema=AUDO_EXACT_SLOT_WRITER_SCHEMA,
            source_span_sha256=resolved.source_payload_sha256,
            reparse_owner=True,
        )
        row: dict[str, object] = {
            "asset_id": modification.asset_id,
            "kind": AUDO_EXACT_SLOT_KIND,
            "outer_index": outer_index,
            "inner_index": inner_index,
            "pack_name": resolved.pack_name,
            "pack_offset": resolved.pack_offset,
            "span_size": overlay.size,
            "source_span_sha256": resolved.source_payload_sha256,
            "replacement_payload_sha256": modification.replacement_sha256,
            "writer_schema": AUDO_EXACT_SLOT_WRITER_SCHEMA,
            "writer_mode": "source_bound_exact_slot_raw_overlay",
            "target": expected_metadata,
            "retail_bytes_embedded_in_receipt": False,
        }
        return overlay, row

    def _compile_ausb_exact_slot_overlays(
        self,
        modifications: tuple[Modification, ...],
    ) -> tuple[list[_CompiledBuildSpan], list[dict[str, object]]]:
        """Compile one semantic AUSB batch into deduplicated physical writes.

        AUSB descriptor rows can alias one canonical external-bank range and a
        single range can cross a pack boundary.  Resolve the complete semantic
        batch against the untouched source, validate every project target,
        compile with the dedicated writer, then merge only byte-identical
        aliases.  Physical coordinates and source hashes remain private build
        state and are never copied into a semantic manifest edit row.
        """

        coordinates = tuple(
            self._ausb_coordinates(modification)
            for modification in modifications
        )
        try:
            resolved_targets = apf_ausb_exact_slot.resolve_targets(
                self.source.index_0a, coordinates
            )
            source_payload_hashes = (
                self._protected_ausb_fingerprints().payload_sha256s
            )
        except apf_ausb_exact_slot.AusbExactSlotError as exc:
            raise BuildError(
                f"Could not resolve source-bound AUSB audio targets: {exc}"
            ) from exc

        write_groups: list[tuple[apf_ausb_exact_slot.CompiledAusbWrite, ...]] = []
        rows: list[dict[str, object]] = []
        contributors: dict[
            tuple[str, int, int, str, int], list[str]
        ] = {}
        source_guards: dict[
            tuple[str, int, int, str, int], str
        ] = {}
        external_owners: dict[
            tuple[str, int, int, str, int], int
        ] = {}
        canonical_guards: dict[
            str,
            tuple[
                tuple[tuple[str, int, int, int], ...],
                str,
                dict[tuple[str, int, int, int], str],
            ],
        ] = {}

        for modification, coordinate in zip(modifications, coordinates):
            resolved = resolved_targets.get(coordinate)
            if resolved is None:
                raise BuildError(
                    "AUSB exact-slot batch resolver omitted "
                    f"{modification.asset_id}"
                )
            owner_asset_ids, owner_fingerprint, target_row = (
                self._validate_ausb_exact_slot_target(
                    modification, coordinate, resolved
                )
            )
            physical_signature = tuple(
                (
                    span.pack_name,
                    span.pack_offset,
                    span.length,
                    span.payload_offset,
                )
                for span in resolved.physical_spans
            )
            cached = canonical_guards.get(resolved.canonical_physical_id)
            if cached is None:
                guards = self._source_ausb_span_guards(resolved)
                canonical_guards[resolved.canonical_physical_id] = (
                    physical_signature,
                    resolved.source_payload_sha256,
                    guards,
                )
            else:
                cached_signature, cached_source_hash, guards = cached
                if (
                    cached_signature != physical_signature
                    or cached_source_hash != resolved.source_payload_sha256
                ):
                    raise BuildError(
                        "AUSB alias source identity changed: "
                        f"{modification.asset_id}"
                    )

            try:
                replacement_data = modification.replacement_path.read_bytes()
                self._reject_any_source_audio_reuse(replacement_data)
                writes = apf_ausb_exact_slot.compile_physical_writes(
                    replacement_data,
                    resolved,
                    source_payload_hashes,
                )
            except (OSError, apf_ausb_exact_slot.AusbExactSlotError) as exc:
                raise BuildError(
                    "Could not compile AUSB exact-slot replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if _hash_bytes(replacement_data) != modification.replacement_sha256:
                raise BuildError(
                    f"AUSB exact-slot replacement changed: {modification.asset_id}"
                )
            if len(writes) != len(resolved.physical_spans):
                raise BuildError(
                    f"AUSB exact-slot compiler changed its span plan: "
                    f"{modification.asset_id}"
                )

            for write, physical_span in zip(writes, resolved.physical_spans):
                if (
                    not isinstance(write, apf_ausb_exact_slot.CompiledAusbWrite)
                    or write.pack_name != physical_span.pack_name
                    or write.pack_offset != physical_span.pack_offset
                    or write.length != physical_span.length
                    or write.side_payload_offset != physical_span.payload_offset
                    or write.canonical_physical_id
                    != resolved.canonical_physical_id
                    or write.payload
                    != replacement_data[
                        physical_span.payload_offset :
                        physical_span.payload_offset + physical_span.length
                    ]
                ):
                    raise BuildError(
                        f"AUSB exact-slot compiler changed a physical span: "
                        f"{modification.asset_id}"
                    )
                identity = (
                    write.pack_name,
                    write.pack_offset,
                    write.length,
                    write.canonical_physical_id,
                    write.side_payload_offset,
                )
                guard_identity = (
                    physical_span.pack_name,
                    physical_span.pack_offset,
                    physical_span.length,
                    physical_span.payload_offset,
                )
                source_guard = guards.get(guard_identity)
                if source_guard is None:
                    raise BuildError(
                        f"AUSB exact-slot span lost its source guard: "
                        f"{modification.asset_id}"
                    )
                prior_guard = source_guards.setdefault(identity, source_guard)
                prior_owner = external_owners.setdefault(
                    identity, resolved.external_outer_index
                )
                if (
                    prior_guard != source_guard
                    or prior_owner != resolved.external_outer_index
                ):
                    raise BuildError(
                        f"AUSB alias source identity changed: "
                        f"{modification.asset_id}"
                    )
                contributors.setdefault(identity, []).append(
                    modification.asset_id
                )
            write_groups.append(writes)
            rows.append(
                {
                    "asset_id": modification.asset_id,
                    "kind": AUSB_EXACT_SLOT_KIND,
                    "replacement_payload_sha256": modification.replacement_sha256,
                    "writer_schema": AUSB_EXACT_SLOT_WRITER_SCHEMA,
                    "writer_mode": "source_bound_external_ausb_exact_slot_overlays",
                    "target": target_row,
                    "shared_effect": len(owner_asset_ids) > 1,
                    "shared_owner_asset_ids": owner_asset_ids,
                    "owner_fingerprint": owner_fingerprint,
                    "changed_pack_names": sorted(
                        {span.pack_name for span in resolved.physical_spans}
                    ),
                    "retail_bytes_embedded_in_receipt": False,
                    "physical_source_coordinates_embedded_in_receipt": False,
                }
            )

        try:
            merged_writes = apf_ausb_exact_slot.merge_compiled_writes(
                write_groups
            )
        except apf_ausb_exact_slot.AusbExactSlotError as exc:
            raise BuildError(f"Could not merge AUSB exact-slot edits: {exc}") from exc

        overlays: list[_CompiledBuildSpan] = []
        for write in merged_writes:
            identity = (
                write.pack_name,
                write.pack_offset,
                write.length,
                write.canonical_physical_id,
                write.side_payload_offset,
            )
            asset_ids = tuple(sorted(set(contributors.get(identity, ()))))
            source_guard = source_guards.get(identity)
            outer_index = external_owners.get(identity)
            if not asset_ids or source_guard is None or outer_index is None:
                raise BuildError("Merged AUSB exact-slot write lost its semantic owner")
            overlays.append(
                _CompiledBuildSpan(
                    pack_name=write.pack_name,
                    offset=write.pack_offset,
                    data=write.payload,
                    outer_index=outer_index,
                    asset_ids=asset_ids,
                    kind=AUSB_EXACT_SLOT_KIND,
                    writer_schema=AUSB_EXACT_SLOT_WRITER_SCHEMA,
                    source_span_sha256=source_guard,
                    reparse_owner=False,
                )
            )
        return overlays, rows

    @staticmethod
    def _validate_ausb_exact_slot_target(
        modification: Modification,
        coordinate: tuple[int, int, int],
        resolved: apf_ausb_exact_slot.ResolvedExactSlot,
    ) -> tuple[tuple[str, ...], str, dict[str, int]]:
        """Fail closed if project semantics no longer match the source target."""

        allowed_metadata = {
            "outer_table_index",
            "inner_file_index",
            "substream_index",
            "encoded_size",
            "sample_rate",
            "channel_count",
            "declared_sample_count",
            "packet_count",
            "shared_owner_asset_ids",
            "owner_fingerprint",
            "writer_schema",
        }
        if (
            modification.kind != AUSB_EXACT_SLOT_KIND
            or not isinstance(resolved, apf_ausb_exact_slot.ResolvedExactSlot)
            or set(modification.metadata) != allowed_metadata
        ):
            raise BuildError(
                f"AUSB exact-slot target metadata changed: {modification.asset_id}"
            )
        outer_index, inner_index, substream_index = coordinate
        requested = resolved.requested_owner
        owner_asset_ids = tuple(owner.asset_id for owner in resolved.owners)
        owner_fingerprint = hashlib.sha256(
            "\n".join(owner_asset_ids).encode("ascii")
        ).hexdigest()
        metadata = modification.metadata
        target = resolved.target
        target_row = {
            "encoded_size": target.encoded_size,
            "sample_rate": target.sample_rate,
            "channel_count": target.channels,
            "declared_sample_count": target.declared_sample_count,
            "packet_count": target.encoded_size // 0x800,
            "physical_span_count": len(resolved.physical_spans),
        }
        semantic_metadata = {
            "outer_table_index": outer_index,
            "inner_file_index": inner_index,
            "substream_index": substream_index,
            "encoded_size": target.encoded_size,
            "sample_rate": target.sample_rate,
            "channel_count": target.channels,
            "declared_sample_count": target.declared_sample_count,
            "packet_count": target.encoded_size // 0x800,
            "shared_owner_asset_ids": list(owner_asset_ids),
            "owner_fingerprint": owner_fingerprint,
            "writer_schema": AUSB_EXACT_SLOT_WRITER_SCHEMA,
        }
        if (
            resolved.asset_id != modification.asset_id
            or requested.asset_id != modification.asset_id
            or requested.coordinates != coordinate
            or not owner_asset_ids
            or len(set(owner_asset_ids)) != len(owner_asset_ids)
            or modification.asset_id not in owner_asset_ids
            or any(metadata.get(key) != value for key, value in semantic_metadata.items())
            or any(
                type(metadata.get(key)) is not int
                for key in (
                    "outer_table_index",
                    "inner_file_index",
                    "substream_index",
                    "encoded_size",
                    "sample_rate",
                    "channel_count",
                    "declared_sample_count",
                    "packet_count",
                )
            )
        ):
            raise BuildError(
                f"AUSB exact-slot target metadata changed: {modification.asset_id}"
            )
        if (
            not isinstance(resolved.canonical_physical_id, str)
            or not resolved.canonical_physical_id.startswith(
                "apf:audio:ausb:physical:"
            )
            or type(resolved.external_outer_index) is not int
            or resolved.external_outer_index < 0
            or type(resolved.external_range_offset) is not int
            or resolved.external_range_offset < 0
            or type(target.channels) is not int
            or target.channels not in (1, 2)
            or type(target.sample_rate) is not int
            or not 8_000 <= target.sample_rate <= 192_000
            or type(target.encoded_size) is not int
            or target.encoded_size <= 0
            or target.encoded_size % 0x800
            or type(target.declared_sample_count) is not int
            or target.declared_sample_count <= 0
            or requested.channels != target.channels
            or requested.sample_rate != target.sample_rate
            or requested.declared_sample_count != target.declared_sample_count
            or not isinstance(resolved.source_payload_sha256, str)
            or len(resolved.source_payload_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for character in resolved.source_payload_sha256
            )
        ):
            raise BuildError(
                f"AUSB exact-slot source identity changed: {modification.asset_id}"
            )
        payload_cursor = 0
        for span in resolved.physical_spans:
            if (
                not isinstance(span, apf_ausb_exact_slot.PhysicalSpan)
                or span.pack_name not in COMPILED_SPAN_PACKS
                or type(span.pack_offset) is not int
                or span.pack_offset < 0
                or type(span.length) is not int
                or span.length <= 0
                or type(span.payload_offset) is not int
                or span.payload_offset != payload_cursor
                or span.pack_offset + span.length
                > EXPECTED_TREE[span.pack_name][0]
            ):
                raise BuildError(
                    f"AUSB exact-slot physical layout changed: "
                    f"{modification.asset_id}"
                )
            payload_cursor += span.length
        if payload_cursor != target.encoded_size:
            raise BuildError(
                f"AUSB exact-slot physical layout changed: {modification.asset_id}"
            )
        return owner_asset_ids, owner_fingerprint, target_row

    def _source_ausb_span_guards(
        self,
        resolved: apf_ausb_exact_slot.ResolvedExactSlot,
    ) -> dict[tuple[str, int, int, int], str]:
        """Hash every source pack slice and the canonical payload in order."""

        whole_digest = hashlib.sha256()
        guards: dict[tuple[str, int, int, int], str] = {}
        for span in resolved.physical_spans:
            source_pack = self.source.game_root / span.pack_name
            try:
                descriptor = os.open(
                    source_pack,
                    os.O_RDONLY
                    | getattr(os, "O_NOFOLLOW", 0)
                    | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
                )
            except OSError as exc:
                raise BuildError(
                    f"Could not open source AUSB pack {span.pack_name}: {exc}"
                ) from exc
            span_digest = hashlib.sha256()
            try:
                opened = os.fstat(descriptor)
                if (
                    not stat.S_ISREG(opened.st_mode)
                    or span.pack_offset + span.length > opened.st_size
                ):
                    raise BuildError(
                        f"AUSB source span leaves pack {span.pack_name}"
                    )
                cursor = 0
                while cursor < span.length:
                    count = min(8 * 1024 * 1024, span.length - cursor)
                    data = platform_compat.pread(
                        descriptor,
                        count,
                        span.pack_offset + cursor,
                    )
                    if not data:
                        raise BuildError(
                            f"Could not read source AUSB span in {span.pack_name}"
                        )
                    span_digest.update(data)
                    whole_digest.update(data)
                    cursor += len(data)
            finally:
                os.close(descriptor)
            identity = (
                span.pack_name,
                span.pack_offset,
                span.length,
                span.payload_offset,
            )
            if identity in guards:
                raise BuildError("AUSB source target repeats a physical span")
            guards[identity] = span_digest.hexdigest()
        if whole_digest.hexdigest() != resolved.source_payload_sha256:
            raise BuildError(
                f"AUSB source payload changed for {resolved.asset_id}"
            )
        return guards

    @staticmethod
    def _audo_coordinates(modification: Modification) -> tuple[int, int]:
        fields = modification.asset_id.split(":")
        try:
            outer_index = int(fields[3])
            inner_index = int(fields[4])
        except (IndexError, ValueError) as exc:
            raise BuildError(
                f"Invalid exact-slot audio target: {modification.asset_id}"
            ) from exc
        if (
            len(fields) != 5
            or fields[:3] != ["apf", "audio", "audo"]
            or outer_index < 0
            or inner_index < 0
        ):
            raise BuildError(
                f"Invalid exact-slot audio target: {modification.asset_id}"
            )
        return outer_index, inner_index

    @staticmethod
    def _ausb_coordinates(modification: Modification) -> tuple[int, int, int]:
        fields = modification.asset_id.split(":")
        try:
            outer_index = int(fields[3])
            inner_index = int(fields[4])
            substream_index = int(fields[5])
        except (IndexError, ValueError) as exc:
            raise BuildError(
                f"Invalid AUSB exact-slot target: {modification.asset_id}"
            ) from exc
        if (
            len(fields) != 6
            or fields[:3] != ["apf", "audio", "ausb"]
            or outer_index < 0
            or inner_index < 0
            or substream_index < 0
        ):
            raise BuildError(
                f"Invalid AUSB exact-slot target: {modification.asset_id}"
            )
        return outer_index, inner_index, substream_index

    def _compile_field_art(self, modifications):
        import apf_field_art_patch as writer
        groups = {}
        for modification in modifications:
            try:
                value = validate_field_art_metadata(modification.asset_id, modification.metadata)
            except ValueError as exc:
                raise BuildError(str(exc)) from exc
            group = groups.setdefault(value["entry_index"], [])
            if any(m.metadata["file_index"] == value["file_index"] for m in group):
                raise BuildError(f"Field Art texture selected twice: {modification.asset_id}")
            group.append(modification)
        results = []
        for outer_index, group in sorted(groups.items()):
            try:
                result = writer.build_field_art_patch_many(self.source.index_0a, outer_index,
                    tuple((m.metadata["file_index"], m.replacement_path) for m in group))
            except (OSError, ValueError) as exc:
                raise BuildError(f"Could not compile Field Art package {outer_index}: {exc}") from exc
            results.append((outer_index, result.entry_bytes, {
                "asset_ids": tuple(m.asset_id for m in group), "kind": FIELD_ART_EDIT_KIND,
                "outer_index": outer_index, "writer_schema": result.manifest["schema"],
                "entry_size": len(result.entry_bytes), "entry_sha256": _hash_bytes(result.entry_bytes),
                "replacement_png_sha256s": {m.asset_id: m.replacement_sha256 for m in group},
                "writer_receipt": result.manifest,
            }))
        return results

    @staticmethod
    def _fitted_crest_cache_paths(modification, detail, package, directory):
        fit = package.manifest.get("fit", {})
        shades = fit.get("shades_per_region", 16)
        paths = [modification.replacement_path, detail]
        if shades < 16:
            from PIL import Image
            for index, path in enumerate(paths):
                if path is None or f"logo_l{index}" not in fit["changed_layers"]:
                    continue
                with Image.open(path) as image:
                    rgba = apf_logo_patch.simplify_regions(image.convert("RGBA").tobytes(), shades)
                target = Path(directory) / f"{modification.metadata['crest_asset_index']}-l{index}.png"
                Image.frombytes("RGBA", (512, 512), rgba).save(target, "PNG")
                paths[index] = target
        return paths


    def _compile_helmet_crests(self, modifications, progress=_noop):
        try:
            validate_crest_set(modifications)
        except HelmetCrestDesignError as exc:
            raise BuildError(str(exc)) from exc
        if len(modifications) == 1:
            entries, row = self._compile_helmet_crest_design(modifications[0], progress)
            row["asset_ids"] = (modifications[0].asset_id,)
            return entries, row
        entries, specs, components = {}, [], []
        try:
            with tempfile.TemporaryDirectory(prefix="apf-crest-cache-") as cache_dir:
                slots = {s.asset_index: s.outer_entry_index for s in apf_team_crests.crest_slots(self.source.index_0a)}
                requests, destinations = [], set()
                for modification in modifications:
                    meta = modification.metadata
                    slot, outer = meta["crest_asset_index"], meta["crest_outer_entry_index"]
                    if slots.get(slot) != outer or outer in destinations:
                        raise BuildError(f"The crest package for slot {slot} changed or is selected twice")
                    destinations.add(outer)
                    detail = self._crest_detail_path(modification)
                    requests.append((outer, apf_logo_patch._load_png(modification.replacement_path, 512, 512),
                        apf_logo_patch._load_png(detail, 512, 512) if detail is not None else None,
                        meta.get('allow_simplification', True)))
                packages = apf_logo_patch.build_crest_packages(self.source.index_0a, requests, progress,
                    cancelled=getattr(progress, 'cancelled', lambda: False))
                for modification in modifications:
                    meta = modification.metadata
                    slot, outer = meta['crest_asset_index'], meta['crest_outer_entry_index']
                    detail = self._crest_detail_path(modification)
                    package = packages[outer]
                    entries[outer] = package.entry_bytes
                    components.append(package.manifest)
                    if "fit" in package.manifest:
                        progress(package.manifest["fit"]["status"], len(components), len(modifications))
                    cache_l0, cache_l1 = self._fitted_crest_cache_paths(modification, detail, package, cache_dir)
                    specs.append(apf_logocache_patch.CacheLayerSpec(slot, cache_l0, cache_l1, detail is None))
                cache = apf_logocache_patch.build_cache_patch_many(self.source.index_0a, tuple(specs), progress=progress)
                for modification in modifications:
                    self._crest_detail_path(modification)
        except (OSError, apf_logo_patch.PatchError, apf_logocache_patch.PatchError) as exc:
            raise BuildError(f"Could not compile the team crests together: {exc}") from exc
        entries[apf_logocache_patch.DIR_TABLE_INDEX] = cache.directory_bytes
        entries[apf_logocache_patch.PAYLOAD_TABLE_INDEX] = cache.payload_bytes
        return entries, {
            "asset_ids": tuple(m.asset_id for m in modifications), "kind": HELMET_CREST_DESIGN_KIND,
            "outer_indices": tuple(sorted(entries)), "writer_schema": HELMET_CREST_COMPOSITE_SCHEMA,
            "replacement_png_sha256s": {m.asset_id: m.replacement_sha256 for m in modifications},
            "crest_asset_indices": tuple(m.metadata["crest_asset_index"] for m in modifications),
            "component_receipts": components, "cache_receipt": cache.manifest,
            "fit_status": [component["fit"]["status"] for component in components if "fit" in component],
        }

    @staticmethod
    def _crest_detail_path(modification):
        digest = modification.metadata.get("detail_sha256")
        if digest is None:
            return None
        path = modification.replacement_path.parent / f"{digest}.png"
        if not path.is_file() or path.is_symlink() or sha256_file(path) != digest:
            raise BuildError("The staged crest detail layer is missing or changed; import it again")
        return path

    def _compile_helmet_crest_design(
        self, modification: Modification, progress: Progress = _noop
    ) -> tuple[dict[int, bytes], dict[str, object]]:
        """Compile selected package, coupled cache, and optional global carrier."""

        try:
            metadata = validate_helmet_crest_metadata(
                modification.asset_id,
                modification.kind,
                modification.metadata,
            )
        except HelmetCrestDesignError as exc:
            raise BuildError(str(exc)) from exc
        asset_index = int(metadata["crest_asset_index"])
        outer_index = int(metadata["crest_outer_entry_index"])
        try:
            slots = tuple(
                slot
                for slot in apf_team_crests.crest_slots(self.source.index_0a)
                if slot.asset_index == asset_index
            )
        except Exception as exc:  # source parser errors have several concrete types
            raise BuildError(f"Could not resolve the selected crest slot: {exc}") from exc
        if len(slots) != 1 or slots[0].outer_entry_index != outer_index:
            raise BuildError(
                "The helmet crest package no longer matches the loaded APF game"
            )
        profile = str(metadata["profile"])
        if profile == FULL_SHELL_CREST_PROFILE:
            try:
                full_shell = compile_full_shell_crest_entries(
                    self.source.index_0a,
                    modification.replacement_path,
                    selected_asset_index=asset_index,
                    selected_outer_index=outer_index,
                    progress=progress,
                )
            except BuildError:
                raise
            except (
                OSError,
                apf_logo_patch.PatchError,
                apf_logocache_patch.PatchError,
                apf_helmet_crest_wrap_patch.PatchError,
                apf_helmet_crest_wrap_verify.VerifyError,
            ) as exc:
                raise BuildError(
                    f"Could not compile the full-shell helmet crest: {exc}"
                ) from exc
            row: dict[str, object] = {
                "asset_ids": (HELMET_CREST_DESIGN_EDIT_ID,),
                "kind": HELMET_CREST_DESIGN_KIND,
                "outer_indices": tuple(sorted(full_shell.entries)),
                "replacement_png_sha256": modification.replacement_sha256,
                "profile": profile,
                "coverage_scope": metadata["coverage_scope"],
                "crest_asset_index": asset_index,
                "crest_outer_entry_index": outer_index,
                "fit_visible_mask": metadata["fit_visible_mask"],
                "source_horizontal_coverage": metadata[
                    "source_horizontal_coverage"
                ],
                "output_horizontal_coverage": metadata[
                    "output_horizontal_coverage"
                ],
                "writer_schema": HELMET_CREST_COMPOSITE_SCHEMA,
                "component_writer_schemas": tuple(
                    full_shell.report["component_writer_schemas"].values()  # type: ignore[union-attr]
                ),
                "mirrored_sides": True,
                "creates_xenia_patch": False,
                "edits_default_xex": False,
                "shell_atlas_compilation": full_shell.report,
                "carrier_manifest": full_shell.carrier_manifest,
                "carrier_verification": full_shell.carrier_verification,
            }
            return full_shell.entries, row
        detail_path = self._crest_detail_path(modification)
        try:
            # A crest is six region masks split across two textures: logo_l0
            # carries regions 0-2 and logo_l1 regions 3-5, each filled from its
            # own palette entry. Mirroring one staged mark into both layers
            # therefore drew it twice, the second time in the other three
            # colours -- which is what a modder sees as a wrong-looking crest,
            # and it happened on all 118 packages (79 of which ship real detail
            # art of their own). One supplied mark goes in logo_l0 and the
            # detail layer's masks are cleared, keeping its alpha exactly; a
            # staged two-layer crest writes both regions instead.
            package = apf_logo_patch.build_crest_packages(self.source.index_0a, ((outer_index,
                apf_logo_patch._load_png(modification.replacement_path, 512, 512),
                apf_logo_patch._load_png(detail_path, 512, 512) if detail_path is not None else None,
                metadata.get('allow_simplification', True)),), progress,
                cancelled=getattr(progress, 'cancelled', lambda: False))[outer_index]
            if "fit" in package.manifest:
                progress(package.manifest["fit"]["status"], 1, 1)
            with tempfile.TemporaryDirectory(prefix="apf-crest-cache-") as cache_dir:
                cache_l0, cache_l1 = self._fitted_crest_cache_paths(modification, detail_path, package, cache_dir)
                cache = apf_logocache_patch.build_cache_patch(
                    self.source.index_0a, asset_index, cache_l0,
                    png_l1=cache_l1, clear_l1=detail_path is None,
                )
        except (
            OSError,
            apf_logo_patch.PatchError,
        ) as exc:
            raise BuildError(f"Could not compile the helmet crest art: {exc}") from exc
        entries = {
            outer_index: package.entry_bytes,
            apf_logocache_patch.DIR_TABLE_INDEX: cache.directory_bytes,
            apf_logocache_patch.PAYLOAD_TABLE_INDEX: cache.payload_bytes,
        }
        self._crest_detail_path(modification)
        schemas = [
            str(package.manifest.get("schema")),
            str(cache.manifest.get("schema")),
        ]
        row: dict[str, object] = {
            "asset_ids": (HELMET_CREST_DESIGN_EDIT_ID,),
            "kind": HELMET_CREST_DESIGN_KIND,
            "outer_indices": tuple(sorted(entries)),
            "replacement_png_sha256": modification.replacement_sha256,
            "profile": profile,
            "coverage_scope": metadata["coverage_scope"],
            "crest_asset_index": asset_index,
            "crest_outer_entry_index": outer_index,
            "fit_visible_mask": metadata["fit_visible_mask"],
            "source_horizontal_coverage": metadata[
                "source_horizontal_coverage"
            ],
            "output_horizontal_coverage": metadata[
                "output_horizontal_coverage"
            ],
            "writer_schema": HELMET_CREST_COMPOSITE_SCHEMA,
            "component_writer_schemas": tuple(schemas),
            "component_receipts": [package.manifest], "cache_receipt": cache.manifest,
            "fit_status": [package.manifest["fit"]["status"]] if "fit" in package.manifest else [],
            "mirrored_sides": True,
            "creates_xenia_patch": False,
            "edits_default_xex": False,
        }
        return entries, row

    def _compile_design_combined(
        self,
        design: Modification,
        routes: tuple[Modification, ...],
        package_maps: tuple[Modification, ...],
        splb_edits: tuple[Modification, ...],
    ) -> list[tuple[int, bytes, dict[str, object]]]:
        """Compile Design Play/Formation with the edits staged on top of it."""

        try:
            plan = play_design.read_modification(design)
            requests = []
            for modification in routes:
                request = decode_route_clone_payload(
                    modification.replacement_path.read_bytes(), modification.asset_id)
                if request != route_clone_request_from_mapping(modification.metadata):
                    raise ValidationError(f"APF route-clone metadata changed: {modification.asset_id}")
                requests.append(request)
            maps = []
            for modification in package_maps:
                change = decode_package_map_payload(
                    modification.replacement_path.read_bytes(), modification.asset_id)
                if change != package_map_from_mapping(modification.metadata):
                    raise ValidationError(f"Who-lines-up metadata changed: {modification.asset_id}")
                maps.append(change)
            changes = []
            for modification in splb_edits:
                change = decode_splb_membership_payload(
                    modification.replacement_path.read_bytes(), modification.asset_id)
                if change != splb_change_from_mapping(modification.metadata):
                    raise ValidationError(f"Stock-playbook edit metadata changed: {modification.asset_id}")
                changes.append(change)
            result = common_compiler.build_combined(
                self.source.index_0a, plan, package_maps=maps, routes=requests, splb_changes=changes)
        except (OSError, ValidationError) as exc:
            raise BuildError(f"Could not compile Design Play/Formation with its stacked edits: {exc}") from exc
        by_outer: dict[int, list[Modification]] = {}
        for modification in splb_edits:
            change = splb_change_from_mapping(modification.metadata)
            by_outer.setdefault(change.outer_index, []).append(modification)
        master_edits = (*package_maps, *routes)
        rows = []
        for outer_index, entry_bytes in sorted(result.entries.items()):
            members = (design, *master_edits) if outer_index == 180 else (design, *by_outer.get(outer_index, ()))
            rows.append((outer_index, entry_bytes, {
                "asset_ids": tuple(m.asset_id for m in members),
                "kind": play_design.PROVIDER_KIND,
                "outer_index": outer_index,
                "replacement_payload_sha256s": {m.asset_id: m.replacement_sha256 for m in members},
                "entry_size": len(entry_bytes), "entry_sha256": _hash_bytes(entry_bytes),
                "writer_schema": play_design.SCHEMA,
                "writer_mode": "design_then_routes_maps_and_fine_tune",
                "verification": result.reports[outer_index],
                "design_verification": result.design_report,
                "runtime_status": "UNWITNESSED",
            }))
        return rows

    def _compile_master_play_edits(
        self,
        *,
        routes: tuple[Modification, ...] = (),
        package_maps: tuple[Modification, ...] = (),
        coverage_profiles: tuple[Modification, ...] = (),
    ) -> tuple[int, bytes, dict[str, object]]:
        """Compile who-lines-up maps and/or route clones into outer 180."""

        if not routes and not package_maps and not coverage_profiles:
            raise BuildError("Select at least one APF MASTER PLAY edit")
        requests = []
        for modification in routes:
            try:
                request = decode_route_clone_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
                metadata_request = route_clone_request_from_mapping(
                    modification.metadata
                )
            except (OSError, ValidationError) as exc:
                raise BuildError(
                    f"Could not read APF route clone {modification.asset_id}: {exc}"
                ) from exc
            if request != metadata_request:
                raise BuildError(
                    f"APF route-clone metadata changed: {modification.asset_id}"
                )
            requests.append(request)
        maps = []
        for modification in package_maps:
            try:
                change = decode_package_map_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
                metadata_change = package_map_from_mapping(modification.metadata)
            except (OSError, ValidationError) as exc:
                raise BuildError(
                    f"Could not read who-lines-up edit {modification.asset_id}: {exc}"
                ) from exc
            if change != metadata_change:
                raise BuildError(
                    f"Who-lines-up metadata changed: {modification.asset_id}"
                )
            maps.append(change)
        if coverage_profiles:
            if len(coverage_profiles) != 1:
                raise BuildError("Only one Coverage Geometry profile may be staged")
            try:
                edits = coverage_service.read_profile(coverage_profiles[0])
                entry_bytes, report = coverage.compile_outer_entry(
                    self.source.index_0a, edits, package_maps=maps, routes=requests)
            except (OSError, ValidationError) as exc:
                raise BuildError(f"Could not compile Coverage Geometry: {exc}") from exc
            all_mods = (*package_maps, *routes, *coverage_profiles)
            row = {
                "asset_ids": tuple(m.asset_id for m in all_mods),
                "kind": "master_play_combined_batch", "outer_index": 180,
                "replacement_payload_sha256s": {m.asset_id: m.replacement_sha256 for m in all_mods},
                "entry_size": len(entry_bytes), "entry_sha256": _hash_bytes(entry_bytes),
                "writer_schema": coverage.SCHEMA,
                "writer_mode": "shared_zone_geometry_then_maps_routes",
                "resource_source_sha256": report["source_sha256"],
                "resource_replacement_sha256": report["replacement_sha256"],
                "changed_byte_count": report["changed_byte_count"], "coverage": report,
                "honesty": "Offline verified; gameplay UNWITNESSED",
            }
            return 180, entry_bytes, row
        if requests and not maps:
            try:
                result = build_play_route_patch(self.source.index_0a, requests)
            except ValidationError as exc:
                raise BuildError(f"Could not compile APF route clones: {exc}") from exc
            if result.outer_index != 180:
                raise BuildError("APF MASTER PLAY writer target changed")
            row = {
                "asset_ids": tuple(item.asset_id for item in routes),
                "kind": "play_assignment_route_batch",
                "outer_index": result.outer_index,
                "replacement_payload_sha256s": {
                    item.asset_id: item.replacement_sha256 for item in routes
                },
                "entry_size": len(result.entry_bytes),
                "entry_sha256": _hash_bytes(result.entry_bytes),
                "writer_schema": PLAY_ASSIGNMENT_ROUTE_WRITER_SCHEMA,
                "writer_mode": "exact_stock_assignment_route_clone",
                "resource_source_sha256": result.compiled_resource.source_sha256,
                "resource_replacement_sha256": (
                    result.compiled_resource.replacement_sha256
                ),
                "changed_byte_count": result.compiled_resource.changed_byte_count,
                "changed_ranges": result.report["changed_ranges"],
                "compiler_claims": result.report["claims"],
            }
            return result.outer_index, result.entry_bytes, row
        try:
            outer_index, entry_bytes, report = build_master_play_edits(
                self.source.index_0a,
                package_maps=maps,
                routes=requests,
            )
        except ValidationError as exc:
            raise BuildError(f"Could not compile APF MASTER PLAY edits: {exc}") from exc
        if outer_index != 180:
            raise BuildError("APF MASTER PLAY writer target changed")
        all_mods = tuple(package_maps) + tuple(routes)
        kind = (
            "master_play_combined_batch"
            if maps and requests
            else "formation_package_map_batch"
            if maps
            else "play_assignment_route_batch"
        )
        writer_schema = (
            PACKAGE_MAP_WRITER_SCHEMA if maps else PLAY_ASSIGNMENT_ROUTE_WRITER_SCHEMA
        )
        row = {
            "asset_ids": tuple(item.asset_id for item in all_mods),
            "kind": kind,
            "outer_index": outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in all_mods
            },
            "entry_size": len(entry_bytes),
            "entry_sha256": _hash_bytes(entry_bytes),
            "writer_schema": writer_schema,
            "writer_mode": (
                "package_map_and_route_clone" if maps and requests else "who_lines_up"
            ),
            "component_writer_schemas": (
                (PACKAGE_MAP_WRITER_SCHEMA, PLAY_ASSIGNMENT_ROUTE_WRITER_SCHEMA)
                if maps and requests
                else (writer_schema,)
            ),
            "resource_source_sha256": report["source_sha256"],
            "resource_replacement_sha256": report["result_sha256"],
            "changed_byte_count": report["changed_byte_count"],
            "changed_ranges": tuple(
                tuple(row_range) for row_range in report["changed_ranges"]
            ),
            "compiler_claims": report["claims"],
            "honesty": report["honesty"],
            "package_maps": report["package_maps"],
        }
        return outer_index, entry_bytes, row

    def _compile_splb_membership(
        self, modifications: tuple[Modification, ...]
    ) -> list[tuple[int, bytes, dict[str, object]]]:
        """Compile Fine-tune Plays edits, one rebuilt book per outer."""

        if not modifications:
            raise BuildError("Select at least one stock-playbook change")
        grouped: dict[int, list[tuple[Modification, object]]] = {}
        for modification in modifications:
            try:
                change = decode_splb_membership_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
                metadata_change = splb_change_from_mapping(modification.metadata)
            except (OSError, ValidationError) as exc:
                raise BuildError(
                    f"Could not read stock-playbook edit {modification.asset_id}: "
                    f"{exc}"
                ) from exc
            if change != metadata_change:
                raise BuildError(
                    f"Stock-playbook edit metadata changed: {modification.asset_id}"
                )
            grouped.setdefault(change.outer_index, []).append((modification, change))
        compiled_rows: list[tuple[int, bytes, dict[str, object]]] = []
        for outer_index, items in sorted(grouped.items()):
            book_modifications = tuple(item[0] for item in items)
            changes = [item[1] for item in items]
            try:
                result = build_splb_book_patch(self.source.index_0a, changes)
            except ValidationError as exc:
                raise BuildError(
                    f"Could not compile stock playbook {outer_index}: {exc}"
                ) from exc
            if result.outer_index != outer_index:
                raise BuildError("The stock-playbook writer target changed")
            row = {
                "asset_ids": tuple(item.asset_id for item in book_modifications),
                "kind": "splb_book_membership_batch",
                "outer_index": result.outer_index,
                "replacement_payload_sha256s": {
                    item.asset_id: item.replacement_sha256
                    for item in book_modifications
                },
                "entry_size": len(result.entry_bytes),
                "entry_sha256": _hash_bytes(result.entry_bytes),
                "writer_schema": SPLB_MEMBERSHIP_WRITER_SCHEMA,
                "writer_mode": "stock_book_entry_prefix_rewrite",
                "book_name": result.report["book_name"],
                "personnel_availability": result.report["personnel_availability"],
                "changed_byte_count": result.report["verification"][
                    "changed_byte_count"
                ],
                "changed_records": result.report["verification"]["changed_records"],
                "records_emptied": result.report["records_emptied"],
                "populated_records_remaining": result.report[
                    "populated_records_remaining"
                ],
                "compiler_claims": result.report["claims"],
            }
            compiled_rows.append((result.outer_index, result.entry_bytes, row))
        return compiled_rows

    def _compile(self, modification: Modification) -> tuple[int, bytes, str]:
        if modification.kind == "uniform":
            family = modification.metadata.get("family")
            asset_index = modification.metadata.get("asset_index")
            maximum_index = 205 if family == "textlogo" else 23
            if (
                type(asset_index) is not int
                or not 0 <= asset_index <= maximum_index
            ):
                raise BuildError(f"Invalid uniform asset index: {modification.asset_id}")
            if str(family) not in {
                "jersey",
                "pants",
                "helmet",
                "shoulder",
                "textlogo",
            }:
                raise BuildError(f"Unsupported APF uniform family: {family}")
            expected_asset_id = f"apf:uniform:{family}:{asset_index:02d}"
            if modification.asset_id != expected_asset_id:
                raise BuildError(
                    f"Uniform edit identity does not match its target: {modification.asset_id}"
                )
            result = compile_uniform_patch(
                self.source.index_0a,
                modification.replacement_path,
                str(family),
                asset_index,
            )
            target = result.manifest.get("family_target", {})
            outer_index = target.get("outer_table_index")
            if (
                not isinstance(outer_index, int)
                or outer_index != modification.metadata.get("outer_index")
                or target.get("asset_index") != asset_index
            ):
                raise BuildError(f"Writer target changed: {modification.asset_id}")
            return outer_index, result.entry_bytes, str(result.manifest.get("schema"))
        if (
            modification.kind == "digital_font"
            and modification.asset_id == "apf:presentation:digital_font"
        ):
            result = apf_digital_font_transport.build_patch(
                self.source.index_0a, modification.replacement_path
            )
            source = result.manifest.get("source", {})
            if source.get("outer_entry_index") != 1310:
                raise BuildError("digital_font writer target changed")
            return 1310, result.entry_bytes, str(result.manifest.get("schema"))
        if (
            modification.kind == "draft_logo"
            and modification.asset_id == DRAFT_LOGO_EDIT_ID
        ):
            fixed_metadata = {
                "width": 128,
                "height": 128,
                "outer_index": DRAFT_LOGO_OUTER_INDEX,
                "inner_index": DRAFT_LOGO_INNER_INDEX,
                "format": "BC3",
                "mip_levels": 1,
            }
            if any(
                modification.metadata.get(key) != value
                for key, value in fixed_metadata.items()
            ):
                raise BuildError("draft_logo edit target metadata changed")
            result = apf_texture_patch.build_patch(
                self.source.index_0a,
                modification.replacement_path,
                DRAFT_LOGO_OUTER_INDEX,
                DRAFT_LOGO_INNER_INDEX,
            )
            source = result.manifest.get("source", {})
            target = result.manifest.get("target", {})
            if (
                source.get("outer_entry_index") != DRAFT_LOGO_OUTER_INDEX
                or source.get("inner_file_index") != DRAFT_LOGO_INNER_INDEX
                or target.get("name") != "draft_logo"
                or target.get("type") != "TXTR"
            ):
                raise BuildError("draft_logo writer target changed")
            return (
                DRAFT_LOGO_OUTER_INDEX,
                result.entry_bytes,
                str(result.manifest.get("schema")),
            )
        raise BuildError(f"No APF build writer owns {modification.asset_id}")

    def _compile_roster_identity_group(
        self, modifications: tuple[Modification, ...]
    ) -> tuple[
        apf_roster_identity_patch.RosterIdentityPatchResult,
        dict[str, object],
    ]:
        if not modifications:
            raise BuildError("Select at least one roster-name edit")
        try:
            inventory = {
                item.asset_id: item
                for item in apf_roster_identity_patch.inventory(
                    self.source.index_0a
                )
            }
        except apf_roster_identity_patch.RosterIdentityError as exc:
            raise BuildError(f"Could not map APF roster-name edits: {exc}") from exc
        replacements: dict[int, str] = {}
        for modification in modifications:
            allocation = inventory.get(modification.asset_id)
            if allocation is None:
                raise BuildError(
                    f"Unknown APF roster-name edit: {modification.asset_id}"
                )
            try:
                pool_index = apf_roster_identity_patch.parse_asset_id(
                    modification.asset_id
                )
                value = decode_text_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
                apf_roster_identity_patch.validate_replacement(allocation, value)
            except (
                OSError,
                ProjectError,
                apf_roster_identity_patch.RosterIdentityError,
            ) as exc:
                raise BuildError(
                    f"Could not read roster-name replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if pool_index in replacements:
                raise BuildError(
                    f"Roster-name allocation {pool_index} was edited twice"
                )
            if modification.metadata != (
                apf_roster_identity_patch.allocation_metadata(allocation)
            ):
                raise BuildError(
                    f"Roster-name target metadata changed: {modification.asset_id}"
                )
            replacements[pool_index] = value
        try:
            result = apf_roster_identity_patch.build_patch(
                self.source.index_0a, replacements
            )
        except apf_roster_identity_patch.RosterIdentityError as exc:
            raise BuildError(f"Could not compile APF roster-name edits: {exc}") from exc
        receipt_rows = {
            str(item["asset_id"]): item
            for item in result.manifest.get("edits", ())
            if isinstance(item, dict) and "asset_id" in item
        }
        for modification in modifications:
            receipt = receipt_rows.get(modification.asset_id)
            if receipt is None or any(
                modification.metadata.get(key) != receipt.get(key)
                for key in (
                    "pool_index",
                    "maximum_utf16_units",
                    "known_owner_count",
                    "owner_fingerprint",
                )
            ):
                raise BuildError(
                    f"Roster-name allocation changed: {modification.asset_id}"
                )
        row: dict[str, object] = {
            "asset_ids": tuple(item.asset_id for item in modifications),
            "kind": "roster_identity_text_batch",
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in modifications
            },
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
        }
        return result, row

    def _compile_player_rating_group(
        self, modifications: tuple[Modification, ...]
    ) -> tuple[
        apf_player_rating_patch.PlayerRatingPatchResult,
        dict[str, object],
    ]:
        """Compile strict public 0..99 ratings through the proved ROST writer."""

        if not modifications:
            raise BuildError("Select at least one APF player rating to edit")
        replacements: dict[int, dict[str, int]] = {}
        for modification in modifications:
            try:
                target = apf_player_rating_patch.parse_asset_id(
                    modification.asset_id
                )
                value = apf_player_rating_patch.decode_replacement_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
            except (OSError, apf_player_rating_patch.PlayerRatingPatchError) as exc:
                raise BuildError(
                    f"Could not read player-rating replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if modification.metadata != apf_player_rating_patch.target_metadata(
                target
            ):
                raise BuildError(
                    f"Player-rating target metadata changed: {modification.asset_id}"
                )
            player = replacements.setdefault(target.player_index, {})
            if target.field_id in player:
                raise BuildError(
                    f"Player rating was edited twice: {modification.asset_id}"
                )
            player[target.field_id] = value
        try:
            result = apf_player_rating_patch.build_patch(
                self.source.index_0a, replacements
            )
        except apf_player_rating_patch.PlayerRatingPatchError as exc:
            raise BuildError(f"Could not compile APF player ratings: {exc}") from exc
        receipt_rows = {
            str(item["asset_id"]): item
            for item in result.manifest.get("edits", ())
            if isinstance(item, dict) and "asset_id" in item
        }
        for modification in modifications:
            receipt = receipt_rows.get(modification.asset_id)
            if receipt is None or any(
                modification.metadata.get(key) != receipt.get(key)
                for key in (
                    "player_index",
                    "field_id",
                    "record_relative_offset",
                    "public_minimum",
                    "public_maximum",
                )
            ):
                raise BuildError(
                    f"Player-rating target changed: {modification.asset_id}"
                )
            if receipt.get("replacement_value_sha256") != (
                modification.replacement_sha256
            ):
                raise BuildError(
                    f"Player-rating replacement receipt changed: {modification.asset_id}"
                )
        row: dict[str, object] = {
            "asset_ids": tuple(item.asset_id for item in modifications),
            "kind": "player_base_rating_batch",
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in modifications
            },
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
            "runtime_status": "runtime_proved_xenia_player_card",
        }
        return result, row

    def _compile_player_position_group(
        self, modifications: tuple[Modification, ...]
    ) -> tuple[
        apf_player_position_patch.PlayerPositionPatchResult,
        dict[str, object],
    ]:
        """Compile exact paired +0x34/+0x35 player-position replacements."""

        if not modifications:
            raise BuildError("Select at least one APF player position to edit")
        replacements: dict[int, int] = {}
        for modification in modifications:
            try:
                target = apf_player_position_patch.parse_asset_id(
                    modification.asset_id
                )
                value = apf_player_position_patch.decode_replacement_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
            except (
                OSError,
                apf_player_position_patch.PlayerPositionPatchError,
            ) as exc:
                raise BuildError(
                    f"Could not read player-position replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if modification.metadata != apf_player_position_patch.target_metadata(
                target
            ):
                raise BuildError(
                    f"Player-position target metadata changed: {modification.asset_id}"
                )
            if target.player_index in replacements:
                raise BuildError(
                    f"Player position was edited twice: {modification.asset_id}"
                )
            replacements[target.player_index] = value
        try:
            result = apf_player_position_patch.build_patch(
                self.source.index_0a, replacements
            )
        except apf_player_position_patch.PlayerPositionPatchError as exc:
            raise BuildError(f"Could not compile APF player positions: {exc}") from exc
        receipt_rows = {
            str(item["asset_id"]): item
            for item in result.manifest.get("edits", ())
            if isinstance(item, dict) and "asset_id" in item
        }
        for modification in modifications:
            receipt = receipt_rows.get(modification.asset_id)
            if receipt is None or any(
                modification.metadata.get(key) != receipt.get(key)
                for key in (
                    "player_index",
                    "semantic_relative_offset",
                    "mirror_relative_offset",
                    "minimum_code",
                    "maximum_code",
                    "source_mirror_required",
                )
            ):
                raise BuildError(
                    f"Player-position target changed: {modification.asset_id}"
                )
            if receipt.get("replacement_value_sha256") != (
                modification.replacement_sha256
            ):
                raise BuildError(
                    f"Player-position replacement receipt changed: {modification.asset_id}"
                )
        row: dict[str, object] = {
            "asset_ids": tuple(item.asset_id for item in modifications),
            "kind": "player_position_batch",
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in modifications
            },
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
            "runtime_status": "offline_proved_runtime_spot_check_pending",
        }
        return result, row

    def _compile_custom_team_appearance_group(
        self, modifications: tuple[Modification, ...]
    ) -> tuple[
        apf_custom_team_appearance_patch.CustomTeamAppearancePatchResult,
        dict[str, object],
    ]:
        """Compile exact user-slot palettes and helmet/crest selectors."""

        if not modifications:
            raise BuildError("Select at least one APF custom-team appearance")
        replacements: dict[
            int, apf_custom_team_appearance_patch.CustomTeamAppearance
        ] = {}
        for modification in modifications:
            try:
                slot = apf_custom_team_appearance_patch.parse_asset_id(
                    modification.asset_id
                )
                value = apf_custom_team_appearance_patch.decode_replacement_payload(
                    modification.replacement_path.read_bytes(),
                    modification.asset_id,
                )
            except (
                OSError,
                apf_custom_team_appearance_patch.CustomTeamAppearanceError,
            ) as exc:
                raise BuildError(
                    "Could not read custom-team appearance replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if value.slot != slot:
                raise BuildError(
                    f"Custom-team appearance payload target changed: {modification.asset_id}"
                )
            if slot in replacements:
                raise BuildError(
                    f"Custom-team appearance was edited twice: {modification.asset_id}"
                )
            replacements[slot] = value
        try:
            result = apf_custom_team_appearance_patch.build_patch(
                self.source.index_0a, replacements
            )
        except apf_custom_team_appearance_patch.CustomTeamAppearanceError as exc:
            raise BuildError(
                f"Could not compile APF custom-team appearances: {exc}"
            ) from exc
        receipt_rows = {
            str(item["asset_id"]): item
            for item in result.manifest.get("edits", ())
            if isinstance(item, dict) and "asset_id" in item
        }
        for modification in modifications:
            receipt = receipt_rows.get(modification.asset_id)
            if receipt is None or any(
                modification.metadata.get(key) != receipt.get(key)
                for key in modification.metadata
            ):
                raise BuildError(
                    f"Custom-team appearance target changed: {modification.asset_id}"
                )
            if receipt.get("replacement_value_sha256") != (
                modification.replacement_sha256
            ):
                raise BuildError(
                    "Custom-team appearance replacement receipt changed: "
                    f"{modification.asset_id}"
                )
        row: dict[str, object] = {
            "asset_ids": tuple(item.asset_id for item in modifications),
            "kind": "custom_team_appearance_batch",
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in modifications
            },
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
            "runtime_status": "offline_proved_runtime_spot_check_pending",
        }
        return result, row

    def _compile_uniform_equipment_color_group(
        self, modifications: tuple[Modification, ...]
    ) -> tuple[
        apf_uniform_equipment_color_patch.UniformEquipmentColorPatchResult,
        dict[str, object],
    ]:
        """Compile exact HOME/AWAY facemask and Team-turtleneck selectors."""

        if not modifications:
            raise BuildError("Select at least one APF uniform equipment-color edit")
        replacements: dict[
            int, apf_uniform_equipment_color_patch.UniformEquipmentColors
        ] = {}
        for modification in modifications:
            try:
                team_index = apf_uniform_equipment_color_patch.parse_asset_id(
                    modification.asset_id
                )
                value = apf_uniform_equipment_color_patch.decode_replacement_payload(
                    modification.replacement_path.read_bytes(), modification.asset_id
                )
            except (
                OSError,
                apf_uniform_equipment_color_patch.UniformEquipmentColorError,
            ) as exc:
                raise BuildError(
                    "Could not read uniform equipment-color replacement "
                    f"{modification.asset_id}: {exc}"
                ) from exc
            if value.team_index != team_index:
                raise BuildError(
                    f"Uniform equipment-color payload target changed: {modification.asset_id}"
                )
            if team_index in replacements:
                raise BuildError(
                    f"Uniform equipment colors were edited twice: {modification.asset_id}"
                )
            replacements[team_index] = value
        try:
            result = apf_uniform_equipment_color_patch.build_patch(
                self.source.index_0a, replacements
            )
        except apf_uniform_equipment_color_patch.UniformEquipmentColorError as exc:
            raise BuildError(
                f"Could not compile APF uniform equipment colors: {exc}"
            ) from exc
        receipt_rows = {
            str(item["asset_id"]): item
            for item in result.manifest.get("edits", ())
            if isinstance(item, dict) and "asset_id" in item
        }
        for modification in modifications:
            receipt = receipt_rows.get(modification.asset_id)
            if receipt is None or any(
                modification.metadata.get(key) != receipt.get(key)
                for key in modification.metadata
            ):
                raise BuildError(
                    f"Uniform equipment-color target changed: {modification.asset_id}"
                )
            if receipt.get("replacement_value_sha256") != modification.replacement_sha256:
                raise BuildError(
                    "Uniform equipment-color replacement receipt changed: "
                    f"{modification.asset_id}"
                )
        row: dict[str, object] = {
            "asset_ids": tuple(item.asset_id for item in modifications),
            "kind": "uniform_equipment_color_batch",
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": {
                item.asset_id: item.replacement_sha256 for item in modifications
            },
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
            "runtime_status": "offline_proved_runtime_spot_check_pending",
        }
        return result, row

    def _compile_roster_composite_groups(
        self,
        identity_modifications: tuple[Modification, ...] = (),
        rating_modifications: tuple[Modification, ...] = (),
        position_modifications: tuple[Modification, ...] = (),
        appearance_modifications: tuple[Modification, ...] = (),
        equipment_color_modifications: tuple[Modification, ...] = (),
    ) -> tuple[
        apf_roster_composite_patch.RosterCompositePatchResult,
        dict[str, object],
    ]:
        """Compile any two or more ROST edit classes into one safe span."""

        if sum(
            bool(group)
            for group in (
                identity_modifications,
                rating_modifications,
                position_modifications,
                appearance_modifications,
                equipment_color_modifications,
            )
        ) < 2:
            raise BuildError(
                "Combined ROST composition needs at least two edit classes"
            )
        identity_result = identity_row = None
        rating_result = rating_row = None
        position_result = position_row = None
        appearance_result = appearance_row = None
        equipment_color_result = equipment_color_row = None
        if identity_modifications:
            identity_result, identity_row = self._compile_roster_identity_group(
                identity_modifications
            )
        if rating_modifications:
            rating_result, rating_row = self._compile_player_rating_group(
                rating_modifications
            )
        if position_modifications:
            position_result, position_row = self._compile_player_position_group(
                position_modifications
            )
        if appearance_modifications:
            appearance_result, appearance_row = (
                self._compile_custom_team_appearance_group(
                    appearance_modifications
                )
            )
        if equipment_color_modifications:
            equipment_color_result, equipment_color_row = (
                self._compile_uniform_equipment_color_group(
                    equipment_color_modifications
                )
            )
        try:
            result = apf_roster_composite_patch.compose_components(
                self.source.index_0a,
                identity=identity_result,
                ratings=rating_result,
                positions=position_result,
                appearances=appearance_result,
                equipment_colors=equipment_color_result,
            )
        except apf_roster_composite_patch.RosterCompositeError as exc:
            raise BuildError(
                f"Could not compose APF roster edits: {exc}"
            ) from exc
        component_rows = tuple(
            row
            for row in (
                identity_row,
                rating_row,
                position_row,
                appearance_row,
                equipment_color_row,
            )
            if row is not None
        )
        replacement_hashes: dict[str, object] = {}
        for component_row in component_rows:
            hashes = component_row.get("replacement_payload_sha256s")
            if not isinstance(hashes, dict):
                raise BuildError("A ROST component replacement receipt changed")
            duplicate_hashes = set(replacement_hashes).intersection(hashes)
            if duplicate_hashes:
                raise BuildError("The same ROST target was selected twice")
            replacement_hashes.update(hashes)
        asset_ids = tuple(
            item.asset_id
            for item in (
                *identity_modifications,
                *rating_modifications,
                *position_modifications,
                *appearance_modifications,
                *equipment_color_modifications,
            )
        )
        if len(set(asset_ids)) != len(asset_ids):
            raise BuildError("The same ROST target was selected twice")
        if identity_modifications and rating_modifications and not position_modifications:
            receipt_kind = "roster_identity_and_player_rating_batch"
        else:
            receipt_kind = "roster_composite_batch"
        row: dict[str, object] = {
            "asset_ids": asset_ids,
            "kind": receipt_kind,
            "outer_index": result.outer_index,
            "replacement_payload_sha256s": replacement_hashes,
            "entry_size": len(result.entry_bytes),
            "entry_sha256": _hash_bytes(result.entry_bytes),
            "writer_schema": str(result.manifest.get("schema")),
            "writer_mode": str(result.manifest.get("mode")),
            "component_writer_schemas": tuple(
                result.manifest.get("component_schemas", ())
            ),
            "runtime_status": (
                "offline_proved_position_runtime_spot_check_pending"
                if position_modifications
                else "offline_proved_custom_team_appearance_runtime_pending"
                if appearance_modifications
                else "offline_proved_uniform_equipment_colors_runtime_pending"
                if equipment_color_modifications
                else "runtime_proved_token_preserving_roster_consumers"
            ),
        }
        return result, row

    def build_private_player_rating_candidate(
        self,
        replacements: Mapping[int, Mapping[str, int]],
        output_game: Path,
        progress: Progress = _noop,
    ) -> BuildReceipt:
        """Build an atomic private game copy for a bounded runtime experiment.

        This helper intentionally bypasses projects, sessions, the facade, and
        the GUI.  Its temporary files contain only caller-supplied integers;
        the resulting complete game directory remains private user-owned game
        data and carries the standard non-redistribution build manifest.
        """

        normalized = apf_player_rating_patch.normalize_replacements(replacements)
        with tempfile.TemporaryDirectory(
            prefix="apf2k8-private-player-ratings-"
        ) as directory:
            root = Path(directory)
            modifications: list[Modification] = []
            for ordinal, (target, value) in enumerate(normalized):
                payload = apf_player_rating_patch.encode_replacement_payload(value)
                path = root / f"rating-{ordinal:04d}.json"
                descriptor = os.open(
                    path,
                    os.O_WRONLY
                    | os.O_CREAT
                    | os.O_EXCL
                    | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
                    0o600,
                )
                try:
                    view = memoryview(payload)
                    while view:
                        written = os.write(descriptor, view)
                        if written <= 0:
                            raise BuildError(
                                "Short write while preparing a private rating candidate"
                            )
                        view = view[written:]
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                modifications.append(
                    Modification(
                        asset_id=target.asset_id,
                        kind="player_base_rating",
                        replacement_path=path,
                        replacement_sha256=_hash_bytes(payload),
                        metadata=apf_player_rating_patch.target_metadata(target),
                    )
                )
            return self.build(tuple(modifications), output_game, progress)

    def _verify_composed(
        self,
        output_root: Path,
        spans: list[_CompiledBuildSpan],
        progress: Progress,
        moved: Mapping[int, bytes] = MappingProxyType({}),
    ) -> str:
        ordered = self._normalize_compiled_spans(spans)
        spans_by_pack: dict[str, list[_CompiledBuildSpan]] = {}
        for span in ordered:
            spans_by_pack.setdefault(span.pack_name, []).append(span)

        # The receipt's historic output_0a_sha256 field remains exactly that:
        # the complete staged 0A digest, even when only another pack changed.
        output_0a_sha256 = self._verify_changed_pack(
            output_root,
            "0A",
            spans_by_pack.get("0A", ()),
            progress,
        )
        for pack_name, pack_spans in sorted(spans_by_pack.items()):
            if pack_name == "0A":
                continue
            self._verify_changed_pack(
                output_root,
                pack_name,
                pack_spans,
                progress,
            )

        # Every physical pack not targeted by a compiled span, plus the
        # executable and update sibling, is hash-checked once after the copy.
        changed_packs = set(spans_by_pack)
        for relative, (_size, expected) in EXPECTED_TREE.items():
            if relative == "0A" or relative in changed_packs:
                continue
            actual = sha256_file(
                output_root / relative,
                stage=f"Verifying copied {relative}",
            )
            if actual != expected:
                raise BuildError(f"Copied game file failed verification: {relative}")

        source_0a = self.source.index_0a
        output_0a = output_root / "0A"
        output_archive = apf_outer.parse_archive(output_0a)
        source_archive = apf_outer.parse_archive(source_0a)
        if (
            output_archive.alignment != source_archive.alignment
            or len(output_archive.entries) != len(source_archive.entries)
            or [
                (item.table_index, item.name_id, item.offset_blocks, item.size_blocks)
                for item in output_archive.entries
            ]
            != [
                (item.table_index, item.name_id, item.offset_blocks, item.size_blocks)
                for item in source_archive.entries
            ]
        ):
            raise BuildError("Composed APF archive directory changed")

        reparsed_outer_indices = sorted(
            {span.outer_index for span in ordered if span.reparse_owner}
        )
        cache_spans = {
            span.outer_index: span
            for span in ordered
            if span.outer_index in RAW_LOGOCACHE_OUTER_INDICES
        }
        cache_moved = {index: moved[index] for index in moved if index in RAW_LOGOCACHE_OUTER_INDICES}
        if cache_spans or cache_moved:
            if (
                set(cache_spans) | set(cache_moved) != RAW_LOGOCACHE_OUTER_INDICES
                or not set(cache_moved) <= {apf_logocache_verify.PAYLOAD_TABLE_INDEX}
                or sum(
                    span.outer_index in RAW_LOGOCACHE_OUTER_INDICES
                    for span in ordered
                )
                != len(RAW_LOGOCACHE_OUTER_INDICES) - len(cache_moved)
            ):
                raise BuildError(
                    "Composed helmet crest must contain exactly one raw logo-cache "
                    "directory and payload span"
                )
            expected_cache_entries = {
                apf_logocache_verify.DIR_TABLE_INDEX: (
                    apf_logocache_verify.DIR_NAME_ID,
                    apf_logocache_verify.DIR_PACK_OFFSET,
                    apf_logocache_verify.DIR_SIZE,
                ),
                apf_logocache_verify.PAYLOAD_TABLE_INDEX: (
                    apf_logocache_verify.PAYLOAD_NAME_ID,
                    apf_logocache_verify.PAYLOAD_PACK_OFFSET,
                    apf_logocache_verify.PAYLOAD_SIZE,
                ),
            }
            for outer_index, (name_id, offset, size) in expected_cache_entries.items():
                if outer_index in cache_moved:
                    continue  # still retail here; move_entries reads the new one back
                try:
                    entry = output_archive.entries[outer_index]
                except IndexError as exc:
                    raise BuildError(
                        f"Compiled edit targets missing raw cache outer {outer_index}"
                    ) from exc
                span = cache_spans[outer_index]
                if (
                    entry.table_index != outer_index
                    or entry.name_id != name_id
                    or entry.size != size
                    or len(entry.segments) != 1
                    or entry.segments[0].pack_name != "0A"
                    or entry.segments[0].pack_offset != offset
                    or entry.segments[0].size != size
                    or span.pack_name != "0A"
                    or span.offset != offset
                    or span.size != size
                ):
                    raise BuildError(
                        f"Raw logo-cache outer {outer_index} ownership changed"
                    )
            try:
                apf_logocache_verify.verify_cache_structure(
                    cache_spans[apf_logocache_verify.DIR_TABLE_INDEX].data,
                    cache_moved[apf_logocache_verify.PAYLOAD_TABLE_INDEX] if cache_moved
                    else cache_spans[apf_logocache_verify.PAYLOAD_TABLE_INDEX].data,
                    **({"moved": True} if cache_moved else {}),
                )
            except apf_logocache_verify.VerifyError as exc:
                raise BuildError(
                    f"Rebuilt raw uniform_logocache structure is invalid: {exc}"
                ) from exc

        iff_outer_indices = [
            outer_index
            for outer_index in reparsed_outer_indices
            if outer_index not in RAW_LOGOCACHE_OUTER_INDICES
        ]
        if iff_outer_indices:
            with apf_inner.ArchiveReader(output_archive) as reader:
                for outer_index in iff_outer_indices:
                    try:
                        entry = output_archive.entries[outer_index]
                    except IndexError as exc:
                        raise BuildError(
                            f"Compiled edit targets missing outer {outer_index}"
                        ) from exc
                    try:
                        record = apf_inner.parse_iff(reader, entry)
                    except apf_inner.FormatError as exc:
                        raise BuildError(
                            f"Rebuilt outer {outer_index} is not a valid VC-IFF: {exc}"
                        ) from exc
                    if record.warnings:
                        raise BuildError(
                            f"Rebuilt outer {outer_index} has IFF warnings"
                        )
        return output_0a_sha256

    def _verify_changed_pack(
        self,
        output_root: Path,
        pack_name: str,
        spans: Iterable[_CompiledBuildSpan],
        progress: Progress,
    ) -> str:
        """Verify one pack's exact spans and every byte outside them."""

        if pack_name not in COMPILED_SPAN_PACKS:
            raise BuildError(f"Unsupported compiled APF pack: {pack_name}")
        ordered = self._normalize_compiled_spans(spans)
        if any(span.pack_name != pack_name for span in ordered):
            raise BuildError(f"Compiled APF pack group changed: {pack_name}")
        source_pack = (
            self.source.index_0a
            if pack_name == "0A"
            else self.source.game_root / pack_name
        )
        output_pack = output_root / pack_name
        source_fd = os.open(
            source_pack,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
        )
        try:
            output_fd = os.open(
                output_pack,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
            )
        except BaseException:
            os.close(source_fd)
            raise
        output_digest = hashlib.sha256()
        try:
            source_size = os.fstat(source_fd).st_size
            output_size = os.fstat(output_fd).st_size
            expected_size = EXPECTED_TREE[pack_name][0]
            if source_size != expected_size or output_size != source_size:
                raise BuildError(f"Composed {pack_name} size changed")
            cursor = 0
            for span in ordered:
                if span.offset < cursor or span.end > source_size:
                    raise BuildError(
                        f"Compiled {pack_name} span exceeds its pack: {span.label}"
                    )
                self._compare_range(
                    source_fd,
                    output_fd,
                    cursor,
                    span.offset - cursor,
                    output_digest,
                    progress,
                    source_size,
                    pack_name,
                )
                source_data = platform_compat.pread(source_fd, span.size, span.offset)
                if len(source_data) != span.size:
                    raise BuildError(
                        f"Could not re-read source span for {span.label}"
                    )
                if (
                    span.source_span_sha256 is not None
                    and _hash_bytes(source_data) != span.source_span_sha256
                ):
                    raise BuildError(f"Source span changed for {span.label}")
                actual = platform_compat.pread(output_fd, span.size, span.offset)
                if len(actual) != span.size or actual != span.data:
                    raise BuildError(
                        f"Output {span.label} differs from the compiled edit"
                    )
                output_digest.update(actual)
                cursor = span.end
            self._compare_range(
                source_fd,
                output_fd,
                cursor,
                source_size - cursor,
                output_digest,
                progress,
                source_size,
                pack_name,
            )
        finally:
            os.close(output_fd)
            os.close(source_fd)
        return output_digest.hexdigest()

    @staticmethod
    def _compare_range(
        source_fd: int,
        output_fd: int,
        offset: int,
        size: int,
        output_digest: "hashlib._Hash",
        progress: Progress,
        total: int,
        pack_name: str,
    ) -> None:
        cursor = 0
        while cursor < size:
            count = min(8 * 1024 * 1024, size - cursor)
            before = platform_compat.pread(source_fd, count, offset + cursor)
            after = platform_compat.pread(output_fd, count, offset + cursor)
            if len(before) != count or before != after:
                raise BuildError(
                    f"Output {pack_name} changed outside the compiled APF edit spans"
                )
            output_digest.update(after)
            cursor += count
            progress("Verifying the complete APF build", offset + cursor, total)
