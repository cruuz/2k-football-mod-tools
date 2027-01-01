"""Save/slider/franchise writer trio for NFL 2K5 (local-only, uncommitted).

Productizes three proven research lanes into one fail-closed editor module:

* A1 -- the settings slider block.  Settings1/SAVEGAME.DAT (STG, 736 bytes)
  and the first 0x2E0 bytes of Franchise1/SAVEGAME.DAT are verbatim images of
  RAM 0xE5FF80..0xE60260.  21 gameplay sliders live there: Human/CPU
  Blocking..Catching (editable + mirror copies), Injury, Fumble,
  Interception.  "consistent" edits update both the editable and mirror
  copies, matching the game's sync state machine.
* A4 -- save signing.  Every container's EXTRA file equals
  HMAC-SHA1(SigKey16, SAVEGAME.DAT) with SigKey16 derived from the retail XBE
  certificate key and the published Xbox master key (title-static, public by
  construction; mode-0 XCalculateSignature skips the per-console HDKey path).
  Saves are resignable offline and are NOT console-bound.
* A7 -- franchise fields.  Franchise1/SAVEGAME.DAT is 720,044 bytes; the
  state block at 0x91320 carries the mode bytes, stage extent/current week
  (separate bytes at +0x91324/+0x91325) and a season index (u8, +0x91326).
  Retail load/store at 0xC585F/0xC538C prove the byte width; +0x91327 is opaque.
  Runtime triple A_PROVEN:
  year 7->8 was accepted in-game after resign and displayed franchise year
  advanced by one (displayed year = 2004 + field, B_INFERENCE); a stale
  EXTRA was rejected, proving the HMAC is enforced at load.

All operations are copy-only: loose-file edits refuse to overwrite and ask
for fresh target paths; HDD write-back refuses same-file source/target and
only pwrites the container's own extents.  Saves whose stored EXTRA does not
verify are refused (we will not edit what we cannot re-sign honestly).

FATX support is ported from the A4 research tool (attachments/A4).
"""

from __future__ import annotations

from dataclasses import dataclass
from contextlib import ExitStack
import errno
import hashlib
import hmac
import os
import shutil
import stat
import struct
from pathlib import Path

from . import platform_compat
from . import nfl2k5_roster_arena as _arena

XBE_MAGIC = b"XBEH"
MASTER_XBOX_KEY = bytes.fromhex("5C0733AE0401F7E8BA7993FDCD2F1FE0")

SETTINGS_SAVE_SIZE = 736
SETTINGS_BLOCK_SIZE = 0x2E0
FRANCHISE_SAVE_SIZE = 720044
# b778 fa4 / b779 ag1: the capacity arena's growth over the retail 0x91000 arena, from the one layout helper
# (nfl2k5_roster_arena.CAPACITY_ARENA_SIZE). Both capacity geometries (beta-78's 847,020 and the current one) read.
CAPACITY_SAVE_GROWTH = _arena.CAPACITY_SAVE_GROWTH
CAPACITY_SAVE_SIZE = _arena.CAPACITY_SAVE_SIZE
CAPACITY_SAVE_SIZES = _arena.CAPACITY_SAVE_SIZES
FRANCHISE_STATE_OFFSET = 0x91320
FRANCHISE_STAGE_WEEKS_OFFSET = 0x91324
FRANCHISE_WEEK_OFFSET = 0x91325
FRANCHISE_SEASON_ORDINAL_OFFSET = FRANCHISE_STAGE_WEEKS_OFFSET  # legacy name; not an ordinal
FRANCHISE_YEAR_OFFSET = 0x91326
FRANCHISE_DISPLAY_YEAR_BASE = 2004
FRANCHISE_MAX_YEAR_INDEX = 127  # experimental completion-gate endpoint; reads retain all u8 values


def validate_franchise_base_year(base_year: int) -> int:
    """Presentation context, not stored in the save. Leave room for any raw u8 index."""
    if type(base_year) is not int or not 100 <= base_year <= 9999 - 255:
        raise SaveWriterError("franchise base year must be an integer in 100..9744")
    return base_year

SLIDER_ORDER = (
    "Blocking", "Passing", "Running", "Coverage", "Pursuit",
    "Tackling", "Kicking", "Fatigue", "Catching",
)
EDITABLE_HUMAN_BASE = 0x154
EDITABLE_CPU_BASE = 0x178
MIRROR_CPU_BASE = 0x298
MIRROR_HUMAN_BASE = 0x2BC
SPECIAL_SLIDERS = {"Injury": 0x284, "Fumble": 0x288, "Interception": 0x28C}
SLIDER_LABELS = tuple(
    [f"Human {name}" for name in SLIDER_ORDER]
    + [f"CPU {name}" for name in SLIDER_ORDER]
    + list(SPECIAL_SLIDERS)
)
SLIDER_MODES = ("editable", "mirror", "consistent")

READ_SCHEMA = "nfl2k5_save_read/v1"
EDIT_SCHEMA = "nfl2k5_save_edit/v1"
WRITEBACK_SCHEMA = "nfl2k5_save_writeback/v1"

FATX_SIGNATURE = 0x58544146
FATX_PAGE_SIZE = 0x1000
FATX_SECTOR_SIZE = 0x200
FILE_ATTRIBUTE_DIRECTORY = 0x10
DIRENT_DELETED = 0xE5
DIRENT_END = {0x00, 0xFF}
DIRENT_SIZE = 0x40
FATX_PARTITIONS = {
    "X": (0x00080000, 0x2EE00000),
    "Y": (0x2EE80000, 0x2EE00000),
    "Z": (0x5DC80000, 0x2EE00000),
    "C": (0x8CA80000, 0x1F400000),
    "E": (0xABE80000, 0x1312D6000),
}
SAVEGAME_NAME = "SAVEGAME.DAT"
EXTRA_NAME = "EXTRA"


class SaveWriterError(ValueError):
    """Raised when a save, signature, or write fails closed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SaveWriterError(message)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_non_link(path: Path) -> os.stat_result:
    resolved = path.expanduser().resolve(strict=True)
    info = resolved.lstat()
    _require(stat.S_ISREG(info.st_mode), f"not a regular file: {resolved}")
    return info


def _refuse_same_file(source: Path, target: Path) -> None:
    _require(
        str(source.resolve()) != str(target.resolve()),
        "source and target are the same path; the target must be a copy",
    )
    source_info = source.lstat()
    target_info = target.lstat()
    _require(
        (source_info.st_dev, source_info.st_ino)
        != (target_info.st_dev, target_info.st_ino),
        "source and target are the same file; the target must be a copy",
    )


# ---------------------------------------------------------------------------
# A4: signing
# ---------------------------------------------------------------------------

def xbe_cert_sig_key(xbe_payload: bytes) -> bytes:
    _require(xbe_payload[:4] == XBE_MAGIC, "file is not an XBE (missing XBEH)")
    base = struct.unpack_from("<I", xbe_payload, 260)[0]
    cert = struct.unpack_from("<I", xbe_payload, 280)[0]
    _require(cert >= base, "XBE certificate precedes the image base")
    location = cert - base
    _require(location + 208 <= len(xbe_payload),
             "XBE certificate region is truncated")
    return xbe_payload[location + 192 : location + 208]


def derive_sig_key(xbe_payload: bytes) -> bytes:
    """SigKey16 = HMAC-SHA1(MASTER_XBOX_KEY, cert sig key)[:16] (A_PROVEN)."""

    return hmac.new(MASTER_XBOX_KEY, xbe_cert_sig_key(xbe_payload),
                    hashlib.sha1).digest()[:16]


def sign_save(sig_key: bytes, savegame: bytes) -> bytes:
    return hmac.new(sig_key, savegame, hashlib.sha1).digest()


def verify_extra(sig_key: bytes, savegame: bytes, extra: bytes) -> bool:
    return len(extra) == 20 and sign_save(sig_key, savegame) == extra


# hf811: the xbased emulator has no console keys; its kernel signs every save under a zero title key, so a save made
# there carries HMAC-SHA1(16 zero bytes, SAVEGAME.DAT) (nfl2k5_roster_records.XBASED_SIG_KEY, the same value).
XBASED_SIG_KEY = bytes(16)


def stored_sig_key(sig_key: bytes, savegame: bytes, extra: bytes) -> bytes | None:
    """The key a stored EXTRA was made with: the game's (``sig_key``), else xbased's, else None (neither)."""

    for key in (sig_key, XBASED_SIG_KEY):
        if verify_extra(key, savegame, extra):
            return key
    return None


def signer_name(sig_key: bytes) -> str:
    return "xbased" if sig_key == XBASED_SIG_KEY else "game"


# ---------------------------------------------------------------------------
# A1: sliders
# ---------------------------------------------------------------------------

def slider_offsets(label: str) -> dict[str, int]:
    """Region -> settings-block offset for one of the 21 sliders."""

    if label in SPECIAL_SLIDERS:
        return {"editable": SPECIAL_SLIDERS[label]}
    if label.startswith("Human "):
        index = SLIDER_ORDER.index(label.split(" ", 1)[1])
        return {
            "editable": EDITABLE_HUMAN_BASE + 4 * index,
            "mirror": MIRROR_HUMAN_BASE + 4 * index,
        }
    if label.startswith("CPU "):
        index = SLIDER_ORDER.index(label.split(" ", 1)[1])
        return {
            "editable": EDITABLE_CPU_BASE + 4 * index,
            "mirror": MIRROR_CPU_BASE + 4 * index,
        }
    raise SaveWriterError(
        f"unknown slider {label!r}; expected one of {len(SLIDER_LABELS)}"
    )


def _read_slider_values(payload: bytes) -> dict[str, dict[str, float]]:
    values: dict[str, dict[str, float]] = {}
    for label in SLIDER_LABELS:
        regions = {}
        for region, offset in slider_offsets(label).items():
            regions[region] = struct.unpack_from("<f", payload, offset)[0]
        values[label] = regions
    return values


def apply_slider_edits(
    payload: bytearray,
    edits: dict[str, float],
    *,
    mode: str,
) -> list[dict[str, object]]:
    _require(mode in SLIDER_MODES, f"unknown slider mode {mode!r}")
    _require(len(payload) >= SETTINGS_BLOCK_SIZE,
             "save is smaller than the 0x2E0 settings block")
    changes: list[dict[str, object]] = []
    for label, value in edits.items():
        _require(label in SLIDER_LABELS, f"unknown slider {label!r}")
        value = float(value)
        _require(value == value and float("-inf") < value < float("inf"),
                 f"{label} must be a finite float")
        _require(0.0 <= value <= 1.0,
                 f"{label}={value} is outside the 0.0..1.0 slider range")
        for region, offset in slider_offsets(label).items():
            if mode == "editable" and region != "editable":
                continue
            if mode == "mirror" and region != "mirror":
                continue
            old = struct.unpack_from("<f", payload, offset)[0]
            struct.pack_into("<f", payload, offset, value)
            changes.append(
                {
                    "slider": label,
                    "region": region,
                    "offset": f"0x{offset:x}",
                    "old": old,
                    "new": value,
                }
            )
    return changes


# ---------------------------------------------------------------------------
# A1b: game options in the same block (b780 b10-profile)
# ---------------------------------------------------------------------------

OWNER_FIRING_VA = 0xE60144
OPTION_BLOCK_VA = 0xE5FF80
#: name -> (RAM address, lowest, highest) of the three options a build can change the defaults of (b779 df1). The block
#: is an image of RAM from OPTION_BLOCK_VA, so an option sits at ``address - OPTION_BLOCK_VA`` in a Settings save and in
#: the first 0x2E0 bytes of a franchise save. ``nfl2k5_profile_defaults`` plans which of them a save should take.
OPTION_FIELDS = {
    "quarter_minutes": (0xE6000C, 1, 15),     # Options > Game Options > Quarter Length
    "sim_minutes": (0xE60010, 3, 15),         # Franchise Settings > Sim. Quarter Length
    "chop_block": (0xE60064, 0, 1),           # Options > Penalties > Chop Block (0 Off, 1 On)
}


def read_options(payload) -> dict[str, int]:
    """{name: value} of the game options as the save stores them (unsigned 32-bit, not range checked)."""

    _require(len(payload) >= SETTINGS_BLOCK_SIZE, "save is smaller than the 0x2E0 settings block")
    return {name: struct.unpack_from("<I", payload, address - OPTION_BLOCK_VA)[0]
            for name, (address, _low, _high) in OPTION_FIELDS.items()}


def apply_option_edits(payload: bytearray, options: dict[str, int] | None) -> list[dict[str, object]]:
    """Write game options into the settings block in place; -> one row per dword that really changed."""

    if not options:
        return []
    _require(len(payload) >= SETTINGS_BLOCK_SIZE, "save is smaller than the 0x2E0 settings block")
    fields = OPTION_FIELDS
    if "owner_firing" in options:
        _require(save_kind(bytes(payload)) == "franchise", "Owner Firing requires a franchise save")
        fields = {**OPTION_FIELDS, "owner_firing": (OWNER_FIRING_VA, 0, 2)}
    for name, value in options.items():
        _require(name in fields,
                 f"unknown option {name!r}; expected one of {', '.join(fields)}")
        _address, low, high = fields[name]
        _require(type(value) is int and low <= value <= high,
                 f"{name} must be a whole number from {low} to {high}")
    rows: list[dict[str, object]] = []
    for name, value in options.items():
        address = fields[name][0]
        offset = address - OPTION_BLOCK_VA
        before = struct.unpack_from("<I", payload, offset)[0]
        if before == value:
            continue
        struct.pack_into("<I", payload, offset, value)
        rows.append({"key": name, "offset": f"0x{offset:x}", "va": f"0x{address:x}",
                     "before": before, "after": value})
    return rows


# ---------------------------------------------------------------------------
# A7: franchise fields
# ---------------------------------------------------------------------------

def _native_length(payload) -> int:
    """Save length without its franchise footers (b780 j23: the extension body, the Player Progress footer (stamped,
    or the v0.7 game's all-zero one) or both); the MyCareer block stays."""
    from . import nfl2k5_franchise_extension as ext
    if ext.layout(payload) is not None:
        return ext.native_length(payload)
    from .nfl2k5_player_progression import footer_start
    at = footer_start(bytes(payload))
    return len(payload) if at is None else at


def save_kind(payload: bytes) -> str:
    if len(payload) == SETTINGS_SAVE_SIZE:
        return "settings"
    if len(payload) == FRANCHISE_SAVE_SIZE:
        return "franchise"
    # b780 j23: a retail-arena save followed by a franchise footer has the retail native length
    if _native_length(payload) in ((FRANCHISE_SAVE_SIZE, FRANCHISE_SAVE_SIZE + 0x1000, FRANCHISE_SAVE_SIZE + 128,
                         FRANCHISE_SAVE_SIZE + 0x1000 + 128) + CAPACITY_SAVE_SIZES
                        + tuple(n + 128 for n in CAPACITY_SAVE_SIZES)):
        from .nfl2k5_franchise_save import is_franchise_save
        if is_franchise_save(payload):
            return "franchise"
    return "unknown"


def _franchise_shift(payload) -> int:
    if len(payload) == FRANCHISE_SAVE_SIZE:
        return 0
    _require(_native_length(payload) in (FRANCHISE_SAVE_SIZE, FRANCHISE_SAVE_SIZE + 0x1000, FRANCHISE_SAVE_SIZE + 128,
                                         FRANCHISE_SAVE_SIZE + 0x1000 + 128) + CAPACITY_SAVE_SIZES
             + tuple(n + 128 for n in CAPACITY_SAVE_SIZES), "unsupported franchise container length")
    from .nfl2k5_franchise_save import FranchiseSave
    try:
        save = FranchiseSave(payload)
    except ValueError as exc:
        raise SaveWriterError(str(exc)) from exc
    return save.arena_end - 0x91320


def read_franchise_fields(payload: bytes, *, base_year: int = FRANCHISE_DISPLAY_YEAR_BASE) -> dict[str, object]:
    shift = _franchise_shift(payload)
    state = payload[FRANCHISE_STATE_OFFSET + shift : FRANCHISE_STATE_OFFSET + shift + 4]
    validate_franchise_base_year(base_year)
    year_field = payload[FRANCHISE_YEAR_OFFSET + shift]
    return {
        "owner_firing": struct.unpack_from("<I", payload, OWNER_FIRING_VA - OPTION_BLOCK_VA)[0],
        "state_bytes": state.hex(),
        "stage_weeks": payload[FRANCHISE_STAGE_WEEKS_OFFSET + shift],
        "week": payload[FRANCHISE_WEEK_OFFSET + shift],
        "season_ordinal": year_field + 1,
        "year_field": year_field,
        "base_year": base_year,
        "display_year": base_year + year_field,
        "display_year_grade": "PROVED arithmetic; base year supplied by caller",
    }


def apply_franchise_year(payload: bytearray, display_year: int, *,
                         base_year: int = FRANCHISE_DISPLAY_YEAR_BASE) -> dict[str, object]:
    shift = _franchise_shift(payload)
    validate_franchise_base_year(base_year)
    _require(type(display_year) is int, "franchise year must be an int")
    field = display_year - base_year
    _require(0 <= field <= FRANCHISE_MAX_YEAR_INDEX,
             f"franchise display year {display_year} implies field {field}; "
             "expected index 0..127 (the executable gate is separate)")
    old_field = payload[FRANCHISE_YEAR_OFFSET + shift]
    _require(old_field != field,
             f"franchise year already equals {display_year}")
    payload[FRANCHISE_YEAR_OFFSET + shift] = field
    return {
        "offset": f"0x{FRANCHISE_YEAR_OFFSET + shift:x}",
        "old_year_field": old_field,
        "new_year_field": field,
        "bytes": 1,
        "base_year": base_year,
        "old_season_ordinal": old_field + 1,
        "new_season_ordinal": field + 1,
        "old_display_year": base_year + old_field,
        "new_display_year": display_year,
    }


# ---------------------------------------------------------------------------
# Loose-file read/edit (A1 + A4 + A7)
# ---------------------------------------------------------------------------

def read_save(savegame_path: Path | str, *, base_year: int = FRANCHISE_DISPLAY_YEAR_BASE) -> dict[str, object]:
    path = Path(savegame_path).expanduser().resolve(strict=True)
    _regular_non_link(path)
    payload = path.read_bytes()
    kind = save_kind(payload)
    result: dict[str, object] = {
        "schema": READ_SCHEMA,
        "path": str(path),
        "sha256": _digest(payload),
        "size": len(payload),
        "kind": kind,
        "sliders": _read_slider_values(payload)
        if len(payload) >= SETTINGS_BLOCK_SIZE
        else {},
    }
    if len(payload) >= SETTINGS_BLOCK_SIZE:
        result["options"] = read_options(payload)                    # b780 b10-profile: game options in the block
    if kind == "franchise":
        result["franchise"] = read_franchise_fields(payload, base_year=base_year)
    return result


def suggested_save_copy(source: Path) -> Path:
    """A new sibling folder holding the two filenames the Xbox expects."""
    folder = source.absolute().parent
    label = f"{folder.name} edited" if folder.name else "Edited save"
    parent = folder.parent
    if not os.access(parent, os.W_OK):
        parent, label = folder, "Edited save"
    destination = parent / label
    number = 2
    while os.path.lexists(destination):
        destination = parent / f"{label} {number}"
        number += 1
    return destination / "SAVEGAME.DAT"


def _output_state(path: Path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    _require(stat.S_ISREG(info.st_mode) and not getattr(info, "st_reparse_tag", 0),
             f"target is not a regular file: {path}")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _write_staged_save(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _require(path.read_bytes() == data, f"Staged save file did not verify: {path.name}")


def output_state(path: Path):
    """The identity of an existing output file, or None. Anything but a regular file is refused."""
    return _output_state(path)


def _verify_published(files) -> None:
    for path, data in files.items():
        _require(path.read_bytes() == data, f"The written save file did not read back: {path}")


def _make_parents(path: Path, created: dict[Path, os.stat_result]) -> None:
    """Remember the identities of the folders created here, outermost first."""
    missing = []
    folder = path.parent
    while not folder.exists():
        missing.append(folder)
        folder = folder.parent
    for folder in reversed(missing):
        folder.mkdir()
        created[folder] = folder.lstat()


def _withdraw_save_file(path, expected, captured) -> None:
    """Move the editor's file out of the way and preserve any replacement at the same name."""
    current = _output_state(path)
    if current is None:
        return
    _require(current == expected, "the destination changed during verification")
    os.replace(path, captured)
    try:
        same = _output_state(captured) == expected
    except SaveWriterError:
        same = False
    if not same:
        # A replacement arrived between the check and rename. Give it its name back if free.
        info = captured.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            raise SaveWriterError("a replacement link was retained for recovery")
        platform_compat.publish_no_replace(captured, path, is_directory=stat.S_ISDIR(info.st_mode))
        raise SaveWriterError("the destination changed during rollback")


def _rollback_save_files(published, written, stages, previous, cause) -> None:
    """Restore prior files and give exact recovery paths when a name is occupied or a restore fails."""
    from .image_use import ROLLBACK_NAME

    problems = []
    # An interruption during rollback must leave captured entries and previous copies available.
    retained = {stages[path]: stages[path].keep for path in published}
    for stage in retained:
        stage.keep = True
    for index, path in enumerate(reversed(published)):
        stage = stages[path]
        original = stage.path / ROLLBACK_NAME
        backup = original if previous[path] is not None else None
        captured = stage.path / f"unverified-{index}"
        try:
            if backup is None:
                # Staging recovery retains folders containing "original" after an interruption.
                original.mkdir(exist_ok=True)
                captured = original / captured.name
            _withdraw_save_file(path, written[path], captured)
            if backup is not None:
                platform_compat.publish_no_replace(backup, path)
        except (OSError, SaveWriterError, platform_compat.NoReplacePublishUnavailable) as exc:
            keep = []
            for item in (backup, captured):
                if item is None:
                    continue
                try:
                    item.lstat()
                except FileNotFoundError:
                    continue
                except OSError:
                    pass  # An unreadable recovery file may still be the only copy.
                keep.append(item)
            if keep:
                retained[stage] = True
            recovery = ". Recovery files are at " + ", ".join(map(str, keep)) if keep else ""
            problems.append(f"{path} ({exc}){recovery}")
    for stage, keep_stage in retained.items():
        stage.keep = keep_stage
    if problems:
        raise SaveWriterError(f"{cause}. The save could not be fully restored. " + "\n".join(problems)) from cause


def publish_save_files(files, previous, *, new_root: Path | None = None) -> None:
    """Publish a set of verified save files together: staged, read back, then renamed into place.

    ``files`` maps each output path to its bytes and ``previous`` to the identity it had when the caller checked it
    (None for a new file). When ``new_root`` does not exist yet and holds every output, the whole folder is staged
    beside it and published in one no-replace rename. Otherwise each file is staged on its own volume, an existing
    output is copied aside first. Readback failures roll back either route. A concurrent edit or unsuccessful restore
    reports the affected output and any retained copies. The loose writer and signed save copies share this transaction."""
    from .image_use import ROLLBACK_NAME, _publication_lock, studio_staging

    targets = tuple(files)
    with ExitStack() as locks:
        for target in sorted(targets, key=platform_compat.path_key):
            locks.enter_context(_publication_lock(target))
        _require(all(_output_state(path) == previous[path] for path in targets),
                 "The save destination changed. Choose a new folder or retry.")
        created = {}
        if new_root is not None and not os.path.lexists(new_root):
            _require(all(platform_compat.path_is_within(path, new_root) for path in targets),
                     "Every save file must be inside the new folder.")
            try:
                _make_parents(new_root, created)
                with studio_staging(new_root.parent, ".2k5-save-") as stage:
                    staged = stage.path / "pair"
                    staged.mkdir()
                    staged_dirs = {staged: staged.lstat()}
                    written = {}
                    for path, data in files.items():
                        item = staged / path.relative_to(new_root)
                        _make_parents(item, staged_dirs)
                        _write_staged_save(item, data)
                        written[path] = _output_state(item)
                    try:
                        platform_compat.publish_no_replace(staged, new_root, is_directory=True)
                    except platform_compat.NoReplacePublishUnavailable:
                        # Linux ntfs-3g, other FUSE folders and some network or removable volumes have no atomic
                        # no-replace folder rename. Create the new folder exclusively and publish each file into it
                        # with the same verification and rollback as explicit destinations.
                        pass
                    else:
                        created.update((new_root / folder.relative_to(staged), state)
                                       for folder, state in staged_dirs.items())
                        try:
                            _verify_published(files)
                        except BaseException as exc:
                            _rollback_save_files(targets, written, dict.fromkeys(targets, stage), previous, exc)
                            raise
                        return
                new_root.mkdir()
                created[new_root] = new_root.lstat()
            except BaseException as exc:
                _remove_empty(created, exc)
                raise

        published = []
        try:
            with ExitStack() as stages:
                work = {}
                written = {}
                for path, data in files.items():
                    _make_parents(path, created)
                    work[path] = stages.enter_context(studio_staging(path.parent, ".2k5-save-"))
                    item = work[path].path / "new"
                    _write_staged_save(item, data)
                    written[path] = _output_state(item)
                    if previous[path] is not None:
                        shutil.copy2(path, work[path].path / ROLLBACK_NAME)
                try:
                    for path in targets:
                        _require(_output_state(path) == previous[path], f"The output changed while editing: {path}")
                        if previous[path] is None:
                            item = work[path].path / "new"
                            try:
                                platform_compat.publish_no_replace(item, path)
                            except OSError:
                                # On POSIX the hard link can succeed before unlinking the staging name fails.
                                if platform_compat.paths_alias(item, path):
                                    published.append(path)
                                raise
                        else:
                            os.replace(work[path].path / "new", path)
                        published.append(path)
                    _verify_published(files)
                except BaseException as exc:
                    _rollback_save_files(published, written, work, previous, exc)
                    raise
        except BaseException as exc:
            _remove_empty(created, exc)
            raise


def _remove_empty(folders: dict[Path, os.stat_result], cause) -> None:
    problems = []
    for folder, state in reversed(folders.items()):
        try:
            if os.path.samestat(folder.lstat(), state):
                folder.rmdir()
        except FileNotFoundError:
            pass
        except OSError as exc:
            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                problems.append(f"{folder} ({exc})")
    if problems:
        raise SaveWriterError(f"{cause}. Could not clean up the save folders. " + "\n".join(problems)) from cause


def _publish_save_pair(files, previous):
    targets = tuple(files)
    directory = targets[0].parent
    same_folder = all(path.parent == directory for path in targets)
    publish_save_files(files, previous, new_root=directory if same_folder else None)


def edit_save_file(
    source_dat: Path | str,
    target_dat: Path | str,
    target_extra: Path | str,
    *,
    xbe_path: Path | str,
    sliders: dict[str, float] | None = None,
    slider_mode: str = "consistent",
    franchise_year: int | None = None,
    base_year: int = FRANCHISE_DISPLAY_YEAR_BASE,
    overwrite: bool = False,
    options: dict[str, int] | None = None,
) -> dict[str, object]:
    """Edit a loose SAVEGAME.DAT copy and emit a fresh 20-byte EXTRA.

    ``options`` (b780 b10-profile) sets game options in the save's 0x2E0-byte block: quarter_minutes, sim_minutes and
    chop_block (``nfl2k5_profile_defaults``).

    Targets must not exist unless ``overwrite=True``; a target that IS the
    source is always refused.
    """

    selected = platform_compat.io_path(platform_compat.absolute_path(source_dat))
    source = selected.resolve(strict=True)
    _regular_non_link(source)
    xbe = platform_compat.io_path(xbe_path).resolve(strict=True)
    target, extra_target = (platform_compat.io_path(platform_compat.absolute_path(p)) for p in (target_dat, target_extra))
    protected = [source, xbe]
    companions = []
    for folder in {selected.parent, source.parent}:
        companions.extend(path for path in folder.iterdir() if path.name.casefold() == "extra")
    protected.extend(companions)
    if selected.name.casefold() == "savegame.dat" or source.name.casefold() == "savegame.dat":
        protected.extend((selected.with_name("EXTRA"), source.with_name("EXTRA")))
    previous = {}
    for path in (target, extra_target):
        platform_compat.validate_output_path(path)
        _require(not any(platform_compat.paths_alias(path, item) or path.resolve() == item.resolve() for item in protected),
                 "Choose a separate edited save folder to preserve the source save and its EXTRA.")
        previous[path] = _output_state(path)
        _require(previous[path] is None or overwrite, f"target already exists; pass overwrite=True to replace it: {path}")
    _require(not platform_compat.paths_alias(target, extra_target) and target.resolve() != extra_target.resolve(),
             "The output save and EXTRA must be two different files.")
    _require(target.resolve() not in extra_target.resolve().parents and extra_target.resolve() not in target.resolve().parents,
             "Neither output file can be the other file's folder.")
    original = source.read_bytes()
    payload = bytearray(original)
    kind = save_kind(bytes(payload))
    _require(kind in ("settings", "franchise"),
             f"save size {len(payload)} is neither Settings1 (736) nor "
             "Franchise1 (720,044)")

    slider_changes = apply_slider_edits(
        payload, dict(sliders or {}), mode=slider_mode
    )
    year_change = None
    if franchise_year is not None:
        year_change = apply_franchise_year(payload, franchise_year, base_year=base_year)
    option_changes = apply_option_edits(payload, options)
    _require(bool(slider_changes) or year_change is not None or bool(option_changes),
             "no edits were requested")

    sig_key = derive_sig_key(xbe.read_bytes())
    stored = set()
    if selected.name.casefold() == "savegame.dat" or source.name.casefold() == "savegame.dat":
        for companion in companions:
            key = stored_sig_key(sig_key, original, companion.read_bytes()) if companion.is_file() else None
            _require(key is not None, "The source SAVEGAME.DAT and EXTRA signature do not match the selected game.")
            stored.add(key)
    else:
        # a renamed copy (Franchise1.DAT) is not checked, as before; an EXTRA beside it that verifies still names its key
        for companion in companions:
            key = stored_sig_key(sig_key, original, companion.read_bytes()) if companion.is_file() else None
            if key is not None:
                stored.add(key)
    # hf811: a save made in xbased is signed back for xbased, as it came
    _require(len(stored) <= 1, "The source save has two EXTRA files signed with different keys.")
    sig_key = stored.pop() if stored else sig_key
    edited = bytes(payload)
    extra = sign_save(sig_key, edited)
    _publish_save_pair({target: edited, extra_target: extra}, previous)
    return {
        "schema": EDIT_SCHEMA,
        "source": {"path": str(source), "sha256": _digest(original),
                   "kind": kind},
        "target": {"path": str(target), "sha256": _digest(bytes(payload)),
                   "kind": kind},
        "extra": {"path": str(extra_target), "sha256": _digest(extra),
                  "mac": extra.hex()},
        "slider_mode": slider_mode,
        "slider_changes": slider_changes,
        "franchise_year_change": year_change,
        "option_changes": option_changes,
        "signature": "HMAC-SHA1(SigKey16, SAVEGAME.DAT), title-static (A4)",
        "signed_for": signer_name(sig_key),
    }


# ---------------------------------------------------------------------------
# FATX container write-back (ported from the A4 research tool)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _Dirent:
    name: str
    attributes: int
    first_cluster: int
    file_size: int
    dirent_offset: int

    @property
    def is_directory(self) -> bool:
        return bool(self.attributes & FILE_ATTRIBUTE_DIRECTORY)


class _FatXVolume:
    """Minimal FATX reader over one descriptor (A4 scheme)."""

    def __init__(self, descriptor: int, offset: int, length: int) -> None:
        self.descriptor = descriptor
        self.offset = offset
        self.length = length
        header = self._pread(offset, 16)
        signature, self.serial, sectors_per_cluster, self.root_cluster = (
            struct.unpack("<LLLL", header)
        )
        _require(signature == FATX_SIGNATURE,
                 f"bad FATX signature at 0x{offset:x}: 0x{signature:08x}")
        self.bytes_per_cluster = sectors_per_cluster * FATX_SECTOR_SIZE
        self.max_clusters = (length // self.bytes_per_cluster) + 1
        self.fat16 = self.max_clusters < 0xFFF0
        entry_size = 2 if self.fat16 else 4
        fat_size = self.max_clusters * entry_size
        fat_size = (fat_size + FATX_PAGE_SIZE - 1) & ~(FATX_PAGE_SIZE - 1)
        self.fat_offset = FATX_PAGE_SIZE
        self.file_area_offset = self.fat_offset + fat_size
        fat_bytes = self._pread(offset + self.fat_offset,
                                self.max_clusters * entry_size)
        code = "H" if self.fat16 else "L"
        self.fat = struct.unpack(f"<{self.max_clusters}{code}", fat_bytes)

    def _pread(self, offset: int, size: int) -> bytes:
        data = platform_compat.pread(self.descriptor, size, offset)
        _require(len(data) == size,
                 f"short read at 0x{offset:x} ({len(data)}/{size})")
        return data

    def cluster_offset(self, cluster: int) -> int:
        return (self.offset + self.file_area_offset
                + self.bytes_per_cluster * (cluster - 1))

    def cluster_chain(self, first: int) -> list[int]:
        chain: list[int] = []
        current = first
        seen: set[int] = set()
        reserved = 0xFFF0 if self.fat16 else 0xFFFFFFF0
        while True:
            _require(current not in seen, "FATX cluster loop")
            _require(1 <= current < self.max_clusters,
                     f"FATX cluster out of range {current}")
            seen.add(current)
            chain.append(current)
            nxt = self.fat[current]
            if nxt >= reserved:
                return chain
            _require(nxt != 0, "unexpected free cluster in chain")
            current = nxt

    def read_directory(self, first_cluster: int) -> list[_Dirent]:
        entries: list[_Dirent] = []
        for cluster in self.cluster_chain(first_cluster):
            base = self.cluster_offset(cluster)
            data = self._pread(base, self.bytes_per_cluster)
            for relative in range(0, self.bytes_per_cluster, DIRENT_SIZE):
                raw = data[relative : relative + DIRENT_SIZE]
                name_length, attributes, name_raw, first, size, *_ = (
                    struct.unpack("<BB42sLLLLL", raw)
                )
                if name_length in DIRENT_END:
                    return entries
                if name_length == DIRENT_DELETED:
                    continue
                _require(1 <= name_length <= 42, "bad FATX name length")
                name = name_raw[:name_length].decode("ascii", "replace")
                entries.append(
                    _Dirent(name, attributes, first, size, base + relative)
                )
        return entries

    def resolve(self, components: tuple[str, ...]) -> _Dirent | None:
        entries = self.read_directory(self.root_cluster)
        current: _Dirent | None = None
        for component in components:
            nxt = None
            for entry in entries:
                if entry.name.casefold() == component.casefold():
                    nxt = entry
                    break
            if nxt is None:
                return None
            current = nxt
            if nxt.is_directory:
                entries = self.read_directory(nxt.first_cluster)
        return current

    def file_extents(self, entry: _Dirent) -> list[tuple[int, int]]:
        chain = self.cluster_chain(entry.first_cluster)
        remaining = entry.file_size
        extents: list[tuple[int, int]] = []
        for cluster in chain:
            if remaining <= 0:
                break
            count = min(self.bytes_per_cluster, remaining)
            extents.append((self.cluster_offset(cluster), count))
            remaining -= count
        return extents

    def read_file(self, entry: _Dirent) -> bytes:
        parts = []
        remaining = entry.file_size
        for offset, count in self.file_extents(entry):
            parts.append(self._pread(offset, min(count, remaining)))
            remaining -= count
        return b"".join(parts)[: entry.file_size]


def _open_volume(image_path: Path, partition: str, *, writable: bool):
    _require(partition in FATX_PARTITIONS,
             f"unknown FATX partition {partition!r}")
    offset, length = FATX_PARTITIONS[partition]
    info = _regular_non_link(image_path)
    _require(info.st_size > offset,
             f"image is too small to contain partition {partition}")
    length = min(length, info.st_size - offset)
    flags = os.O_RDWR if writable else os.O_RDONLY
    descriptor = os.open(
        image_path, flags | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
    )
    try:
        volume = _FatXVolume(descriptor, offset, length)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor, volume


def write_back_to_hdd(
    source_hdd: Path | str,
    target_hdd: Path | str,
    *,
    container: tuple[str, ...],
    xbe_path: Path | str,
    sliders: dict[str, float] | None = None,
    slider_mode: str = "consistent",
    franchise_year: int | None = None,
    base_year: int = FRANCHISE_DISPLAY_YEAR_BASE,
    partition: str = "E",
    options: dict[str, int] | None = None,
) -> dict[str, object]:
    """Edit a save inside a COPIED raw Xbox HDD image, extents-only."""

    source = Path(source_hdd).expanduser().resolve(strict=True)
    target = Path(target_hdd).expanduser().resolve(strict=True)
    _regular_non_link(source)
    _regular_non_link(target)
    _refuse_same_file(source, target)
    xbe_payload = Path(xbe_path).expanduser().resolve(strict=True).read_bytes()
    sig_key = derive_sig_key(xbe_payload)

    source_descriptor, source_volume = _open_volume(
        source, partition, writable=False
    )
    try:
        components = tuple(container) + (SAVEGAME_NAME,)
        save_entry = source_volume.resolve(components)
        _require(save_entry is not None,
                 f"no {SAVEGAME_NAME} in container {'/'.join(container)}")
        assert save_entry is not None
        extra_entry = source_volume.resolve(tuple(container) + (EXTRA_NAME,))
        _require(extra_entry is not None,
                 f"no {EXTRA_NAME} in container {'/'.join(container)}")
        assert extra_entry is not None
        savegame = source_volume.read_file(save_entry)
        stored_extra = source_volume.read_file(extra_entry)
        stored_key = stored_sig_key(sig_key, savegame, stored_extra)
        _require(
            stored_key is not None,
            "stored EXTRA does not verify against this save; refusing to "
            "edit a save we cannot honestly re-sign",
        )
        sig_key = stored_key            # hf811: an xbased save is signed back for xbased
        payload = bytearray(savegame)
        kind = save_kind(bytes(payload))
        slider_changes = apply_slider_edits(
            payload, dict(sliders or {}), mode=slider_mode
        )
        year_change = None
        if franchise_year is not None:
            year_change = apply_franchise_year(payload, franchise_year, base_year=base_year)
        option_changes = apply_option_edits(payload, options)
        _require(bool(slider_changes) or year_change is not None or bool(option_changes),
                 "no edits were requested")
        _require(len(payload) == save_entry.file_size,
                 "edit changed the save size; containers are fixed-size")
        new_extra = sign_save(sig_key, bytes(payload))
        save_extents = source_volume.file_extents(save_entry)
        extra_extents = source_volume.file_extents(extra_entry)
    finally:
        os.close(source_descriptor)

    target_descriptor, target_volume = _open_volume(
        target, partition, writable=True
    )
    try:
        target_save = target_volume.resolve(tuple(container) + (SAVEGAME_NAME,))
        target_extra = target_volume.resolve(tuple(container) + (EXTRA_NAME,))
        _require(target_save is not None and target_extra is not None,
                 "target image lacks the container files")
        assert target_save is not None and target_extra is not None
        _require(target_save.file_size == save_entry.file_size
                 and target_extra.file_size == extra_entry.file_size,
                 "target container geometry differs from the source")
        position = 0
        for offset, count in save_extents:
            written = platform_compat.pwrite(
                target_descriptor,
                bytes(payload[position : position + count]),
                offset,
            )
            _require(written == count, "short write on the save extents")
            position += count
        for offset, count in extra_extents:
            written = platform_compat.pwrite(target_descriptor,
                                             new_extra[:count], offset)
            _require(written == count, "short write on the EXTRA extent")
        os.fsync(target_descriptor)
        readback = target_volume.read_file(target_save)
        readback_extra = target_volume.read_file(target_extra)
        _require(readback == bytes(payload),
                 "post-write SAVEGAME.DAT readback mismatch")
        _require(readback_extra == new_extra,
                 "post-write EXTRA readback mismatch")
    finally:
        os.close(target_descriptor)

    return {
        "schema": WRITEBACK_SCHEMA,
        "source": {"path": str(source), "partition": partition},
        "target": {"path": str(target), "partition": partition},
        "container": list(container),
        "save_kind": kind,
        "save_sha256_before": _digest(savegame),
        "save_sha256_after": _digest(bytes(payload)),
        "extra_mac": new_extra.hex(),
        "signed_for": signer_name(sig_key),
        "slider_mode": slider_mode,
        "slider_changes": slider_changes,
        "franchise_year_change": year_change,
        "option_changes": option_changes,
        "post_write_readback_matches": True,
    }


def _argument_parser():
    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "Read and edit NFL 2K5 saves (A1 sliders, A4 resign, A7 "
            "franchise year) on copies only. Loose-file mode emits a mutated "
            "SAVEGAME.DAT plus a fresh EXTRA; writeback mode patches the "
            "container extents inside a copied raw Xbox HDD image."
        )
    )
    commands = parser.add_subparsers(dest="command", required=True)

    read_parser = commands.add_parser("read", help="report save contents")
    read_parser.add_argument("savegame", type=Path)

    edit_parser = commands.add_parser(
        "edit", help="edit a loose SAVEGAME.DAT copy and sign it"
    )
    edit_parser.add_argument("savegame", type=Path)
    edit_parser.add_argument("--out-dat", type=Path, required=True)
    edit_parser.add_argument("--out-extra", type=Path, required=True)
    edit_parser.add_argument("--xbe", type=Path, required=True)
    edit_parser.add_argument(
        "--slider", action="append", default=[], nargs=2,
        metavar=("LABEL", "VALUE"),
        help=f"one of: {', '.join(SLIDER_LABELS)}",
    )
    edit_parser.add_argument("--mode", choices=SLIDER_MODES,
                             default="consistent")
    edit_parser.add_argument("--option", action="append", default=[], nargs=2,
                             metavar=("NAME", "VALUE"),
                             help="quarter_minutes, sim_minutes, chop_block, or franchise owner_firing (0 Off, 1 On, 2 carousel All Teams)")
    edit_parser.add_argument("--franchise-year", type=int, default=None)
    edit_parser.add_argument("--overwrite", action="store_true",
                             help="replace existing output files")

    writeback_parser = commands.add_parser(
        "writeback", help="edit a save inside a copied raw HDD image"
    )
    writeback_parser.add_argument("source_hdd", type=Path)
    writeback_parser.add_argument("target_hdd", type=Path)
    writeback_parser.add_argument("--xbe", type=Path, required=True)
    writeback_parser.add_argument("--container", required=True,
                                  help="slash-separated, e.g. 53450030/Franchise1")
    writeback_parser.add_argument("--partition", default="E",
                                  choices=sorted(FATX_PARTITIONS))
    writeback_parser.add_argument(
        "--slider", action="append", default=[], nargs=2,
        metavar=("LABEL", "VALUE"),
    )
    writeback_parser.add_argument("--mode", choices=SLIDER_MODES,
                                  default="consistent")
    writeback_parser.add_argument("--option", action="append", default=[], nargs=2,
                                  metavar=("NAME", "VALUE"),
                                  help="quarter_minutes, sim_minutes, chop_block, or franchise owner_firing (0 Off, 1 On, 2 carousel All Teams)")
    writeback_parser.add_argument("--franchise-year", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    import json

    args = _argument_parser().parse_args(argv)
    if args.command == "read":
        print(json.dumps(read_save(args.savegame), indent=2, sort_keys=True))
        return 0
    sliders = {label: float(value) for label, value in args.slider}
    try:
        options = {name: int(value) for name, value in getattr(args, "option", [])}
    except ValueError as exc:
        raise SaveWriterError("an --option value must be a whole number") from exc
    if args.command == "edit":
        result = edit_save_file(
            args.savegame, args.out_dat, args.out_extra,
            xbe_path=args.xbe, sliders=sliders, slider_mode=args.mode,
            franchise_year=args.franchise_year,
            overwrite=args.overwrite, options=options,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if args.command == "writeback":
        result = write_back_to_hdd(
            args.source_hdd, args.target_hdd,
            container=tuple(args.container.split("/")),
            xbe_path=args.xbe, sliders=sliders, slider_mode=args.mode,
            franchise_year=args.franchise_year, partition=args.partition,
            options=options,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    raise SaveWriterError(f"unknown command {args.command!r}")


__all__ = [
    "EDIT_SCHEMA",
    "FRANCHISE_DISPLAY_YEAR_BASE",
    "FRANCHISE_SAVE_SIZE",
    "OPTION_BLOCK_VA",
    "OPTION_FIELDS",
    "READ_SCHEMA",
    "SETTINGS_SAVE_SIZE",
    "SLIDER_LABELS",
    "SLIDER_MODES",
    "SaveWriterError",
    "WRITEBACK_SCHEMA",
    "apply_franchise_year",
    "apply_option_edits",
    "apply_slider_edits",
    "derive_sig_key",
    "edit_save_file",
    "read_franchise_fields",
    "read_options",
    "read_save",
    "save_kind",
    "sign_save",
    "slider_offsets",
    "verify_extra",
    "main",
    "write_back_to_hdd",
    "xbe_cert_sig_key",
]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (SaveWriterError, OSError) as exc:
        raise SystemExit(f"error: {exc}") from exc
