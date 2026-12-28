"""Retail-free target pins and writer bridge for APF uniform textures.

The shipped catalog contains only identifiers, allocation sizes, and SHA-256
digests.  It deliberately excludes decoded pixels, compressed texture bytes,
IFF payloads, rollback preimages, and research fixtures.  Replacement data is
always supplied by the user and writers read the user's validated 0A volume.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import threading
from typing import Iterator

from .backend import PRODUCT_ROOT, ensure_tools_importable
from .source import EXPECTED_0A_SHA256


ensure_tools_importable()
import apf_helmet_color_transport  # type: ignore  # noqa: E402
import apf_pants_color_transport  # type: ignore  # noqa: E402
import apf_room  # type: ignore  # noqa: E402
import apf_shoulder_color_transport  # type: ignore  # noqa: E402
import apf_textlogo_patch  # type: ignore  # noqa: E402
import apf_texture_patch as archive_patch  # type: ignore  # noqa: E402
import apf_uniform_mip_patch  # type: ignore  # noqa: E402


CATALOG = PRODUCT_ROOT / "mod_editor" / "data" / "apf2k8_uniform_targets.v1.json"
EXPECTED_CATALOG_SHA256 = (
    "2c5457150195a9c634e0dda93f05d28814c275fef6d4d2f1485428e98b800ed9"
)
SCHEMA = "apf2k8_mod_studio_uniform_writer/v1"
FAMILIES = ("jersey", "pants", "helmet", "shoulder")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_NAME_ID_RE = re.compile(r"0x[0-9a-f]{8}")
_JERSEY_BIND_LOCK = threading.RLock()


class UniformTargetError(ValueError):
    """The shipped pins or a requested APF uniform target are invalid."""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validated_row(family: str, ordinal: int, value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise UniformTargetError(f"{family} target {ordinal} is not an object")
    expected_keys = {
        "asset_index",
        "outer_name",
        "outer_name_id",
        "outer_table_index",
        "outer_allocation",
        "inner_file",
    }
    if set(value) != expected_keys:
        raise UniformTargetError(f"{family} target {ordinal} has unexpected fields")
    if value["asset_index"] != ordinal:
        raise UniformTargetError(f"{family} target order changed")
    outer_name = value["outer_name"]
    if outer_name != f"uniform_{family}_{ordinal:02d}.iff":
        raise UniformTargetError(f"{family} target {ordinal} has the wrong name")
    name_id = value["outer_name_id"]
    if not isinstance(name_id, str) or _NAME_ID_RE.fullmatch(name_id) is None:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid name ID")
    table_index = value["outer_table_index"]
    if not isinstance(table_index, int) or not 0 <= table_index < 1543:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid outer index")
    allocation = value["outer_allocation"]
    if not isinstance(allocation, dict) or set(allocation) != {"size", "sha256"}:
        raise UniformTargetError(f"{family} target {ordinal} has invalid allocation pins")
    if not isinstance(allocation["size"], int) or allocation["size"] <= 0:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid allocation size")
    if not isinstance(allocation["sha256"], str) or _SHA256_RE.fullmatch(
        allocation["sha256"]
    ) is None:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid entry digest")
    inner = value["inner_file"]
    if not isinstance(inner, dict) or set(inner) != {"index", "texture_sha256"}:
        raise UniformTargetError(f"{family} target {ordinal} has invalid inner pins")
    if not isinstance(inner["index"], int) or not 0 <= inner["index"] < 32:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid inner index")
    if not isinstance(inner["texture_sha256"], str) or _SHA256_RE.fullmatch(
        inner["texture_sha256"]
    ) is None:
        raise UniformTargetError(f"{family} target {ordinal} has an invalid texture digest")
    return value


def load_targets() -> dict[str, tuple[dict[str, object], ...]]:
    """Load and strictly validate the small, retail-free shipped target catalog."""

    data = CATALOG.read_bytes()
    if _digest(data) != EXPECTED_CATALOG_SHA256:
        raise UniformTargetError("The APF uniform target catalog was changed")
    document = json.loads(data)
    if not isinstance(document, dict) or set(document) != {
        "schema",
        "game",
        "source_0a_sha256",
        "purpose",
        "families",
    }:
        raise UniformTargetError("The APF uniform target catalog has unexpected fields")
    if (
        document["schema"] != "apf2k8_uniform_targets/v1"
        or document["game"] != "apf2k8_xbox360_usa"
        or document["source_0a_sha256"] != EXPECTED_0A_SHA256
    ):
        raise UniformTargetError("The APF uniform target catalog is for another source")
    families = document["families"]
    if not isinstance(families, dict) or tuple(families) != FAMILIES:
        raise UniformTargetError("The APF uniform family roster changed")
    result: dict[str, tuple[dict[str, object], ...]] = {}
    seen_outer: set[int] = set()
    for family in FAMILIES:
        rows = families[family]
        if not isinstance(rows, list) or len(rows) != 24:
            raise UniformTargetError(f"{family} no longer has exactly 24 targets")
        validated = tuple(
            _validated_row(family, ordinal, row) for ordinal, row in enumerate(rows)
        )
        for row in validated:
            outer = int(row["outer_table_index"])
            if outer in seen_outer:
                raise UniformTargetError(f"Outer target {outer} is assigned more than once")
            seen_outer.add(outer)
        result[family] = validated
    if len(seen_outer) != 96:
        raise UniformTargetError("The APF uniform target coverage is incomplete")
    return result


def target_record(family: str, asset_index: int) -> dict[str, object]:
    if family not in FAMILIES:
        raise UniformTargetError(f"Unsupported APF uniform family: {family}")
    if not isinstance(asset_index, int) or not 0 <= asset_index < 24:
        raise UniformTargetError("APF uniform asset index must be in 0..23")
    return load_targets()[family][asset_index]


CAPACITY_FAMILIES = ("shoulder", "jersey")
JERSEY_CAPACITY_SCHEMA = "apf_jersey_color_capacity/v1"
# How many of the 24 slots each band covers. The split is the measured one:
# davidhbui built one detailed mask against three shoulder slots on Beta 38
# and found the roomiest third took it while the bottom third refused it.
_BAND_SIZE = 8
_OVERFLOW_BYTES_RE = re.compile(
    r"exceeds its fixed outer allocation by ([0-9]+) bytes"
)
_CAPACITY_CACHE: dict[tuple[str, str], tuple[dict[str, object], ...]] = {}
_CAPACITY_LOCK = threading.RLock()


def target_label(family: str, row: dict[str, object]) -> str:
    """Name one slot the way a user picked it, not as a generic package."""

    title = {
        "jersey": "Jersey",
        "shoulder": "Shoulder",
        "pants": "Pants",
        "helmet": "Helmet",
    }.get(family, family.capitalize() if family else "Uniform")
    try:
        slot = int(row["asset_index"])  # type: ignore[index]
        outer = int(row["outer_table_index"])  # type: ignore[index]
    except (KeyError, TypeError, ValueError):
        return f"{title} target"
    name = str(row.get("outer_name") or "").strip()
    return (
        f"{title} slot {slot} (outer {outer}"
        + (f", {name}" if name else "")
        + ")"
    )


def _inspect_family_capacity(
    family: str, index_0a: Path, row: dict[str, object], archive=None
) -> dict[str, object]:
    """Shoulder and jersey share the two-block IFF budget formula."""

    transport = apf_shoulder_color_transport
    if archive is None:
        inspected = dict(transport.inspect_capacity(index_0a, row))
    else:
        # The same answer as inspect_capacity, from a directory that is read already.
        entry = archive.entries[int(row["outer_table_index"])]  # type: ignore[arg-type]
        with transport.apf_inner.ArchiveReader(archive) as reader:
            record = transport.apf_inner.parse_iff(reader, entry)
            if record.block_count != 2:
                raise transport.ShoulderTransportError("shoulder record is not the proved two-block shape")
            stored = [reader.read(entry, block.start_offset, block.stored_length) for block in record.blocks]
        inspected = {
            "schema": transport.SCHEMA,
            "target": transport.target_label(row),
            "asset_index": int(row["asset_index"]),  # type: ignore[arg-type]
            "outer_table_index": entry.table_index,
            **transport.slot_capacity(entry, record, stored),
        }
    if family == "jersey":
        inspected["schema"] = JERSEY_CAPACITY_SCHEMA
        inspected["target"] = target_label("jersey", row)
    return inspected


def jersey_allocation_overflow(
    row: dict[str, object],
    overflow_bytes: int,
    *,
    allocation_size: int | None = None,
    budget_bytes: int | None = None,
    retail_bytes: int | None = None,
):
    """Name the jersey slot in the same overflow form the other mask writers use."""

    if allocation_size is None:
        allocation = row.get("outer_allocation")
        size = allocation.get("size") if isinstance(allocation, dict) else None
        allocation_size = int(size) if isinstance(size, int) else 0
    return archive_patch.allocation_overflow(
        target=target_label("jersey", row),
        overflow_bytes=overflow_bytes,
        allocation_size=allocation_size,
        budget_bytes=budget_bytes,
        retail_bytes=retail_bytes,
    )


def _jersey_overflow_from_writer(
    exc: BaseException, row: dict[str, object], index_0a: Path
):
    """Translate the mip writer's generic overflow into a named jersey refusal."""

    match = _OVERFLOW_BYTES_RE.search(str(exc))
    if match is None:
        return None
    budget = None
    retail = None
    try:
        inspected = _inspect_family_capacity("jersey", index_0a, row)
        budget = int(inspected["compressed_budget_bytes"])
        retail = int(inspected["retail_compressed_bytes"])
    except Exception:
        pass
    return jersey_allocation_overflow(
        row,
        int(match.group(1)),
        budget_bytes=budget,
        retail_bytes=retail,
    )


def capacity_table(index_0a: Path, family: str) -> tuple[dict[str, object], ...]:
    """Every slot in one family with its real replacement budget and rank.

    A fixed-allocation slot's budget is ``retail's own compressed payload +
    the sector slack``, and retail's payload is the dominant term -- so the
    slot with the *most* visible slack can be the least able to accept a busy
    replacement.  Ranking the family answers that directly, and it self-
    calibrates instead of hard-coding byte thresholds that only hold for one
    texture size.

    Reading the whole family costs 24 IFF header parses, not 24 builds.
    """

    if family not in CAPACITY_FAMILIES:
        return ()
    key = (str(index_0a), family)
    with _CAPACITY_LOCK:
        cached = _CAPACITY_CACHE.get(key)
    if cached is not None:
        return cached
    rows: list[dict[str, object]] = []
    archive = None
    for asset_index in range(24):
        row = target_record(family, asset_index)
        try:
            # Read once: 48 reads of all 1,543 headers froze the window when Uniforms was opened first (beta 82).
            archive = archive or apf_shoulder_color_transport.apf_outer.parse_archive(index_0a)
            rows.append(dict(_inspect_family_capacity(family, index_0a, row, archive)))
        except Exception:
            # A capacity hint is an aid, never a gate: a source this cannot
            # read is a problem the writer reports properly at build time.
            return ()
    ordered = sorted(
        rows, key=lambda item: int(item["compressed_budget_bytes"]), reverse=True
    )
    for position, item in enumerate(ordered):
        item["capacity_rank"] = position + 1
        item["capacity_of"] = len(ordered)
        item["band"] = (
            "detailed"
            if position < _BAND_SIZE
            else "moderate"
            if position < 2 * _BAND_SIZE
            else "simple"
        )
    result = tuple(sorted(ordered, key=lambda item: int(item["asset_index"])))
    with _CAPACITY_LOCK:
        _CAPACITY_CACHE[key] = result
    return result


def slot_capacity(
    index_0a: Path, family: str, asset_index: int
) -> dict[str, object] | None:
    """One slot's replacement budget and its rank in its family, or ``None``.

    ``shoulder`` and ``jersey`` share the same two-block IFF budget model.
    ``None`` means there is no capacity model for this family, not that the
    slot has no limit.
    """

    table = capacity_table(index_0a, family)
    for item in table:
        if int(item["asset_index"]) == int(asset_index):
            return item
    return None


def capacity_summary(capacity: dict[str, object] | None) -> str:
    """One line a user can act on while still choosing a slot."""

    if not capacity:
        return ""
    band = str(capacity.get("band", ""))
    rank = capacity.get("capacity_rank")
    total = capacity.get("capacity_of")
    budget = int(capacity.get("compressed_budget_bytes", 0))
    detail = {
        "detailed": (
            "retail already stores busy artwork here, so this slot has room "
            "for a detailed replacement mask."
        ),
        "moderate": (
            "moderate detail fits in place. A busier mask is moved to a larger "
            "place during the build, with no loss of detail."
        ),
        "simple": (
            "retail's artwork here is nearly flat, so this slot is one of the "
            "smallest on the disc. Most new masks are moved to a larger place "
            "during the build, with no loss of detail."
        ),
    }.get(band, "")
    position = (
        f", {rank} roomiest of {total}" if rank is not None and total is not None else ""
    )
    return (
        f"Replacement budget · {band} ({budget:,} compressed bytes{position}) — "
        f"{detail} These are region masks: flat colours, hard edges, no "
        "anti-aliasing (an anti-aliased edge emits invalid region IDs)."
    )


def team_capacity_line(
    index_0a: Path,
    jersey_index: int | None,
    shoulder_index: int | None,
) -> str:
    """Compact per-team ranks: ``jersey rank X/24, shoulder rank Y/24``."""

    if jersey_index is None or shoulder_index is None:
        return ""
    jersey = slot_capacity(index_0a, "jersey", jersey_index)
    shoulder = slot_capacity(index_0a, "shoulder", shoulder_index)
    if not jersey or not shoulder:
        return ""
    jersey_rank = jersey.get("capacity_rank")
    jersey_of = jersey.get("capacity_of")
    shoulder_rank = shoulder.get("capacity_rank")
    shoulder_of = shoulder.get("capacity_of")
    if None in (jersey_rank, jersey_of, shoulder_rank, shoulder_of):
        return ""
    return (
        f"jersey rank {jersey_rank}/{jersey_of}, "
        f"shoulder rank {shoulder_rank}/{shoulder_of}"
    )


@contextmanager
def _selected_jersey(row: dict[str, object]) -> Iterator[None]:
    """Bind the proven single-target transport to one pinned jersey safely."""

    with _JERSEY_BIND_LOCK:
        old = (
            apf_uniform_mip_patch.ENTRY_INDEX,
            apf_uniform_mip_patch.FILE_INDEX,
            apf_uniform_mip_patch.ENTRY_NAME,
            apf_uniform_mip_patch.INNER_NAME,
            apf_uniform_mip_patch.EXPECTED_ENTRY_SHA256,
            apf_uniform_mip_patch.EXPECTED_TEXTURE_SHA256,
        )
        try:
            inner = row["inner_file"]
            allocation = row["outer_allocation"]
            assert isinstance(inner, dict) and isinstance(allocation, dict)
            apf_uniform_mip_patch.ENTRY_INDEX = int(row["outer_table_index"])
            apf_uniform_mip_patch.FILE_INDEX = int(inner["index"])
            apf_uniform_mip_patch.ENTRY_NAME = str(row["outer_name"])
            apf_uniform_mip_patch.INNER_NAME = "jersey_color"
            apf_uniform_mip_patch.EXPECTED_ENTRY_SHA256 = str(allocation["sha256"])
            apf_uniform_mip_patch.EXPECTED_TEXTURE_SHA256 = str(
                inner["texture_sha256"]
            )
            yield
        finally:
            (
                apf_uniform_mip_patch.ENTRY_INDEX,
                apf_uniform_mip_patch.FILE_INDEX,
                apf_uniform_mip_patch.ENTRY_NAME,
                apf_uniform_mip_patch.INNER_NAME,
                apf_uniform_mip_patch.EXPECTED_ENTRY_SHA256,
                apf_uniform_mip_patch.EXPECTED_TEXTURE_SHA256,
            ) = old


def compile_uniform_patch(
    index_0a: Path, png_path: Path, family: str, asset_index: int
):
    """Compile one replacement with the proved transport and sanitized pins."""

    if family == "textlogo":
        result = apf_textlogo_patch.build_patch(index_0a, png_path, asset_index)
        target = result.manifest.get("family_target", {})
        if (
            not isinstance(target, dict)
            or target.get("asset_index") != asset_index
            or target.get("selector_slot") != apf_textlogo_patch.SELECTOR_SLOT
        ):
            raise UniformTargetError("The wordmark writer resolved another target")
        return result

    row = target_record(family, asset_index)
    if family == "jersey":
        with _selected_jersey(row):
            try:
                result = apf_uniform_mip_patch.build_patch(index_0a, png_path)
            except apf_uniform_mip_patch.UniformPatchError as exc:
                remapped = _jersey_overflow_from_writer(exc, row, index_0a)
                if remapped is None:
                    raise
                raise remapped from exc
    elif family == "pants":
        result = apf_pants_color_transport.build_patch(index_0a, png_path, row)
    elif family == "helmet":
        result = apf_helmet_color_transport.build_patch(index_0a, png_path, row)
    else:
        result = apf_shoulder_color_transport.build_patch(index_0a, png_path, row)

    allocation = row["outer_allocation"]
    inner = row["inner_file"]
    assert isinstance(allocation, dict) and isinstance(inner, dict)
    source = result.manifest.get("source", {})
    if not isinstance(source, dict) or (
        source.get("outer_entry_index") != row["outer_table_index"]
        or source.get("entry_sha256") != allocation["sha256"]
        or source.get("texture_sha256") != inner["texture_sha256"]
        or not apf_room.valid_size(len(result.entry_bytes), int(allocation["size"]))
    ):
        raise UniformTargetError("The uniform writer resolved a different retail target")
    transport_schema = str(result.manifest.get("schema"))
    result.manifest["transport_schema"] = transport_schema
    result.manifest["schema"] = SCHEMA
    result.manifest["family_target"] = {
        "asset_index": asset_index,
        "outer_name": row["outer_name"],
        "outer_table_index": row["outer_table_index"],
        "fixed_allocation": allocation["size"],
        "retail_entry_sha256": allocation["sha256"],
        "retail_texture_sha256": inner["texture_sha256"],
        "target_catalog_sha256": EXPECTED_CATALOG_SHA256,
        "catalog_contains_retail_payloads": False,
    }
    return result
