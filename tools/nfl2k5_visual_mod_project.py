#!/usr/bin/env python3
"""Build or independently verify one fail-closed NFL 2K5 visual/data-mod XISO.

The project file is the only user-authored control file. Existing proved PNG
importers and fixed-size audits own every codec/layout decision; this module
only composes their bounded replacement spans into one layout-identical copy
of the retail XISO.
"""

from __future__ import annotations

import argparse
from collections import Counter
import contextlib
import contextvars
import functools
import copy
from dataclasses import asdict, dataclass, field, replace
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import time
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core.nfl2k5_compile_cache import CompileCache
from mod_editor.core import nfl2k5_stage_cache as stage_cache
from mod_editor.core.nfl2k5_equipment_lz import uncapped_optimal_fit  # noqa: E402
from mod_editor.core import nfl2k5_model_project as model_project
from mod_editor.core import platform_compat  # noqa: E402
from mod_editor.core.model import SourceRecord  # noqa: E402
from mod_editor.core.errors import ModEditorError  # noqa: E402
from mod_editor.core.nfl2k5_audio_catalog import (  # noqa: E402
    Nfl2k5AudioCatalog,
)
from mod_editor.core.nfl2k5_audio_origin_authorization import (  # noqa: E402
    AuthorizedPcm16Wav,
    authorize_strict_pcm16_wav,
    require_authorized_pcm16_wav,
)
from mod_editor.core.nfl2k5_audio_source_containment import (  # noqa: E402
    Nfl2k5AudioSourceContainmentScanner,
    Nfl2k5AudioSourceContainmentStore,
    PRIVATE_RELATIVE_PATH as CONTAINMENT_PRIVATE_RELATIVE_PATH,
)
from mod_editor.core.nfl2k5_audio_source_fingerprints import (  # noqa: E402
    Nfl2k5AudioSourceFingerprintStore,
    PRIVATE_RELATIVE_PATH as EXACT_PRIVATE_RELATIVE_PATH,
)
from mod_editor.core.nfl2k5_ausb_build_adapter import (  # noqa: E402
    _compile_authorized_streaming_slot,
)
from mod_editor.core.nfl2k5_ausb_fixed_slots import (  # noqa: E402
    StreamingSlotCatalog,
    build_streaming_slot_catalog,
)
from mod_editor.core.nfl2k5_source_cache import (  # noqa: E402
    INVENTORY_RELATIVE as SOURCE_CACHE_INVENTORY_RELATIVE,
    PACK_FOLDER as SOURCE_CACHE_PACK_FOLDER,
    SOURCE_SHA256 as AUDIO_SOURCE_SHA256,
    SOURCE_SIZE as AUDIO_SOURCE_SIZE,
    SourceCache,
)
from mod_editor.core import nfl2k5_playbook_route_writer as play_route_adapter  # noqa: E402
from mod_editor.core import nfl2k5_formation_play_writer as formation_play_adapter  # noqa: E402
from mod_editor.core import nfl2k5_crib_scene_texture_writer as crib_scene_adapter  # noqa: E402
from mod_editor.core import nfl2k5_crib_standalone_texture_writer as crib_standalone_adapter  # noqa: E402
from mod_editor.core import nfl2k5_crib_geometry_writer as crib_geometry_adapter  # noqa: E402
# b76 p1: the explicit GAMEDATA presentation inventory; its four A/B graded marks build through
# the p8_texture kind (asset ids p8:346:<texture>), every other row is refused with its reason.
from mod_editor.core import nfl2k5_presentation_standalone as presentation_adapter  # noqa: E402


def _load_scorebug_adapter() -> Any:
    """Load the pinned bridge file without executing product package imports."""

    path = ROOT / "mod_editor/core/nfl2k5_scorebug_unified_adapter.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_scorebug_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified scorebug adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_unif_color_adapter() -> Any:
    """Load the facemask/turtleneck colour compiler."""

    path = ROOT / "mod_editor/core/nfl2k5_unif_color_writer.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_unif_color_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified Unif colour adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_p8_texture_adapter() -> Any:
    """Load the standalone-P8 compiler without product package imports."""

    path = ROOT / "mod_editor/core/nfl2k5_p8_texture_writer.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_p8_texture_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified P8 texture adapter")
    module = importlib.util.module_from_spec(spec)
    # Register before exec: @dataclass resolves annotations through
    # sys.modules[cls.__module__], which is None for an unregistered module.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_uniform_equipment_adapter() -> Any:
    """Load the package-local equipment palette/independent-chain compiler."""

    path = ROOT / "mod_editor/core/nfl2k5_uniform_equipment_writer.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_uniform_equipment_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the uniform-equipment texture adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_stadium_texture_adapter() -> Any:
    """Load the reviewed exact-span compiler without product package imports."""

    path = ROOT / "mod_editor/core/nfl2k5_stadium_texture_writer.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_stadium_texture_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified Stadium texture adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_safe_text_adapter() -> Any:
    """Load the fixed-text resolver without importing the product GUI stack."""

    path = ROOT / "mod_editor/core/nfl2k5_safe_text_banks.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_safe_text_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified fixed-text adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_fixed_audo_adapter() -> Any:
    """Load the retail-free fixed-allocation AUDO resolver/encoder."""

    path = ROOT / "mod_editor/core/nfl2k5_audo_fixed_slots.py"
    spec = importlib.util.spec_from_file_location(
        "_nfl2k5_audo_fixed_slots_unified_adapter", path
    )
    if spec is None or spec.loader is None:
        raise ImportError("could not load the unified standalone-audio adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


scorebug_adapter = _load_scorebug_adapter()
stadium_texture_adapter = _load_stadium_texture_adapter()
p8_texture_adapter = _load_p8_texture_adapter()
uniform_equipment_adapter = _load_uniform_equipment_adapter()
unif_color_adapter = _load_unif_color_adapter()
safe_text_adapter = _load_safe_text_adapter()
fixed_audo_adapter = _load_fixed_audo_adapter()

import nfl2k5_jersey_png_workflow as ownership
import nfl_jersey_tset_png_import as jersey_import
import nfl_jersey_tset_targets as jersey_targets
import nfl_sleeve_tset_png_import as sleeve_import
import nfl_sleeve_tset_targets as sleeve_targets
import nfl_pants_tset_png_import as pants_import
import nfl_pants_tset_targets as pants_targets
import nfl_live_helmet_txtr_png_import as helmet_import
import nfl_live_helmet_txtr_targets as helmet_targets
import nfl_live_numbers_nameplate_png_import as live_art_import
import nfl_live_numbers_nameplate_targets as live_art_targets
from nfl_tset_png_import import QualityBudgetError
import nfl_team_select_card_png_import as card_import
import nfl_team_select_card_targets as card_targets
import nfl_live_face_texture_png_import as face_import
import nfl_live_face_texture_targets as face_targets
import nfl_create_team_field_art_png_import as field_import
import nfl_create_team_field_art_inventory as field_inventory
import nfl_player_portrait_png_import as portrait_import
import nfl_player_portrait_targets as portrait_targets
import nfl_crib_team_photo_png_import as crib_photo_import
import nfl_crib_team_photo_targets as crib_photo_targets
import nfl_crib_bar_monitor_png_xiso as crib_scene_import
from nfl_outer import parse_archive, read_entry_range
import nfl_roster
import nfl_audo_wav_xiso_workflow as audo_import
import nfl_uniform_color_xiso_direct_patch as common


SCHEMA = "nfl2k5_visual_mod_project/v1"
BUILD_SCHEMA = "nfl2k5_visual_mod_build/v1"
VERIFY_SCHEMA = "nfl2k5_visual_mod_verify/v1"

DEFAULT_INDEX = ownership.DEFAULT_INDEX
DEFAULT_INVENTORY = ownership.DEFAULT_INVENTORY
INDEX_SIZE = ownership.INDEX_SIZE
INDEX_SHA256 = ownership.INDEX_SHA256
# Where pack 0 sat in the pinned retail rip the audits were taken on (sector 796,479 of an
# extracted .xiso).  Provenance for target records ONLY: bind_prepared_to_source() derives every
# absolute offset from the pack's position in the image actually being built, because a raw dump
# or a rebuilt image puts the same pack somewhere else entirely.
RETAIL_PACK0_SECTOR = common.RETAIL_PACK_SECTORS["0"]
RETAIL_PACK0_BYTE_OFFSET = RETAIL_PACK0_SECTOR * common.SECTOR_SIZE
INVENTORY_SIZE = ownership.INVENTORY_SIZE
INVENTORY_SHA256 = ownership.INVENTORY_SHA256
MAX_PROJECT_BYTES = 64 * 1024 * 1024
MAX_EDITS = 25_000
MAX_TOTAL_INPUT_BYTES = 1024 * 1024 * 1024
HASH_BLOCK = 16 * 1024 * 1024

REPORTS = {
    "torso": jersey_targets.DEFAULT_REPORT,
    "sleeve": sleeve_targets.DEFAULT_REPORT,
    "pants": pants_targets.DEFAULT_REPORT,
    "live_helmet": helmet_targets.DEFAULT_REPORT,
    "live_number_nameplate": live_art_targets.DEFAULT_REPORT,
    "team_select": ROOT / "reports/assets/nfl2k5_team_select_card_inventory.json",
    "live_face": face_targets.DEFAULT_REPORT,
    "create_team_field_art": field_inventory.DEFAULT_JSON,
    "team_identity": ROOT / "reports/assets/nfl2k5_team_identity_audit.json",
    "player_roster": ROOT / "reports/assets/nfl2k5_player_roster_audit.json",
    "player_portrait": ROOT / "reports/assets/nfl2k5_player_portrait_compatibility.json",
    "crib_team_photo": ROOT / crib_photo_targets.DEFAULT_REPORT,
    "scorebug_texture": scorebug_adapter.SCOREBUG_REPORT,
    "audo_audio": fixed_audo_adapter.CAPACITY_REPORT,
}

REPORT_SHA256 = {
    "torso": jersey_targets.REPORT_SHA256,
    "sleeve": sleeve_targets.REPORT_SHA256,
    "pants": pants_targets.REPORT_SHA256,
    "live_helmet": helmet_targets.REPORT_SHA256,
    "live_number_nameplate": live_art_targets.REPORT_SHA256,
    "team_select": card_targets.REPORT_SHA256,
    "live_face": face_targets.REPORT_SHA256,
    "create_team_field_art":
        "6014d0ca882c76f0bba68a14338e357d7f33a745e9818856c57da7979ed1a4f5",
    "team_identity":
        "9ddae13f0234b628e28fa10d6935b73e1447362eb41701dc9c45f9dc0a188d7d",
    "player_roster":
        "795336ad0092e6ba6c806e314bb7515ecc0e11103bd889557229f4f1a92451c2",
    "player_portrait": portrait_targets.REPORT_SHA256,
    "crib_team_photo": crib_photo_targets.REPORT_SHA256,
    "scorebug_texture": scorebug_adapter.SCOREBUG_REPORT_SHA256,
    "audo_audio": fixed_audo_adapter.CAPACITY_REPORT_SHA256,
}

TSET_FIELDS = {
    "kind", "asset_code", "side", "variant", "clean_png", "mud_png", "mud_mode",
}
HELMET_FIELDS = {"kind", "asset_code", "side", "variant", "family", "png"}
LIVE_ART_FIELDS = {
    "kind", "asset_code", "side", "variant", "family", "digit", "png",
}
CARD_FIELDS = {
    "kind", "asset_code", "side", "style", "family", "resolution", "png",
}
FACE_FIELDS = {"kind", "face_id", "family", "png"}
FIELD_ART_FIELDS = {"kind", "logo_code", "weather", "texture", "png"}
TEAM_IDENTITY_FIELDS = {
    "kind", "team_index", "city", "nickname", "abbreviation",
    "city_abbreviation",
}
PLAYER_ROSTER_FIELDS = {
    "kind", "primary_player_index", "first_name", "last_name", "jersey_number",
}
PLAYER_PORTRAIT_FIELDS = {"kind", "portrait_id", "png"}
CRIB_TEAM_PHOTO_FIELDS = {"kind", "selector", "png"}
CRIB_STANDALONE_TEXTURE_FIELDS = {"kind", "selector", "png"}
CRIB_SCENE_TEXTURE_FIELDS = {"kind", "selector", "png"}
CRIB_SCENE_GEOMETRY_FIELDS = {"kind", "target", "recipe"}
PLAY_ROUTE_FIELDS = {
    "kind", "asset_id", "target_play_index", "target_slot_index",
    "donor_play_index", "donor_slot_index",
}
FORMATION_CREATE_FIELDS = {"kind", "asset_id", "donor_formation_index"}
PLAY_CREATE_FIELDS = {"kind", "asset_id", "donor_play_index"}
FORMATION_LINK_KIND = formation_play_adapter.PROVIDER_KIND_LINK
FORMATION_LINK_FIELDS = {"kind", "asset_id", "formation_index", "play_index"}
CREATE_OPTIONAL_FIELDS = {
    "custom_name", "slot_positions", "category_index", "assignments", "replace_index",
    "category_positions", "play_flags",
}
LINK_OPTIONAL_FIELDS = {"group"}
SCOREBUG_TEXTURE_FIELDS = {"kind", "target", "png"}
STADIUM_TEXTURE_FIELDS = {"kind", "target", "png"}
STADIUM_GEOMETRY_FIELDS = {"kind", "target", "recipe"}
P8_TEXTURE_FIELDS = {"kind", "asset_id", "png"}
UNIFORM_EQUIPMENT_FIELDS = {"kind", "asset_id", "png"}
UNIF_COLOR_FIELDS = {"kind", "selector", "facemask", "turtleneck"}
UNIF_COLOR_SELECTOR_RE = re.compile(
    r"^[0-9]{2}[HA](?:[0-9]|[1-9][0-9])$", re.ASCII
)
UNIVERSAL_FIXED_TEXT_FIELDS = {"kind", "selector", "text"}
ROSTER_TEAM_TEXT_FIELDS = {
    "kind", "resource_outer_index", "team_index", "changes",
}
ROSTER_PLAYER_TEXT_FIELDS = {
    "kind", "resource_outer_index", "primary_player_index", "changes",
}
ROSTER_PLAYER_POOL_TEXT_FIELDS = {
    "kind", "resource_outer_index", "player_pool", "player_index", "changes",
}
ROSTER_TEAM_TEXT_CHANGE_FIELDS = frozenset({
    "nickname", "abbreviation", "city", "city_abbreviation",
})
ROSTER_PLAYER_TEXT_CHANGE_FIELDS = frozenset({
    "first_name", "last_name", "jersey_number", "face_shield",
})
MENU_BACK_AUDIO_FIELDS = {"kind", "wav"}
AUDO_AUDIO_FIELDS = {"kind", "asset_id", "wav"}
AUSB_AUDIO_FIELDS = {"kind", "asset_id", "wav"}
ROSTER_TEAM_PROVIDER_KIND = "roster_team_text"
ROSTER_PLAYER_PROVIDER_KIND = "roster_player_text"
MENU_BACK_AUDIO_KIND = "menu_back_audio"
AUDO_AUDIO_KIND = "audo_audio"
AUSB_AUDIO_KIND = "ausb_audio"
CRIB_TEAM_PHOTO_KIND = "crib_team_photo"
CRIB_STANDALONE_TEXTURE_KIND = "crib_standalone_texture"
CRIB_SCENE_TEXTURE_KIND = "crib_scene_texture"
CRIB_SCENE_GEOMETRY_KIND = "crib_scene_geometry"
PLAY_ROUTE_KIND = play_route_adapter.PROVIDER_KIND
FORMATION_CREATE_KIND = formation_play_adapter.PROVIDER_KIND_FORMATION
PLAY_CREATE_KIND = formation_play_adapter.PROVIDER_KIND_PLAY
SCOREBUG_TEXTURE_KIND = scorebug_adapter.SCOREBUG_TEXTURE_KIND
UNIF_COLOR_KIND = "unif_color"
P8_TEXTURE_KIND = "p8_texture"
UNIFORM_EQUIPMENT_KIND = "uniform_equipment_texture"
STADIUM_TEXTURE_KIND = "stadium_texture"
STADIUM_GEOMETRY_KIND = "stadium_geometry"
STADIUM_TEXTURE_TARGET = stadium_texture_adapter.TARGET_TEXTURE_ID
STADIUM_TEXTURE_SELECTOR_RE = stadium_texture_adapter.SELECTOR_RE
STADIUM_GEOMETRY_TARGET = stadium_texture_adapter.TARGET_SCENE_ID
UNIVERSAL_FIXED_TEXT_KIND = safe_text_adapter.SAFE_TEXT_PROVIDER_KIND
ROSTER_REPORT_FREE_KINDS = frozenset({
    ROSTER_TEAM_PROVIDER_KIND,
    ROSTER_PLAYER_PROVIDER_KIND,
})
REPORT_FREE_KINDS = ROSTER_REPORT_FREE_KINDS | {
    model_project.KIND,
    MENU_BACK_AUDIO_KIND,
    AUSB_AUDIO_KIND,
    STADIUM_TEXTURE_KIND,
    STADIUM_GEOMETRY_KIND,
    P8_TEXTURE_KIND,
    UNIFORM_EQUIPMENT_KIND,
    UNIF_COLOR_KIND,
    CRIB_STANDALONE_TEXTURE_KIND,
    CRIB_SCENE_TEXTURE_KIND,
    CRIB_SCENE_GEOMETRY_KIND,
    PLAY_ROUTE_KIND,
    FORMATION_CREATE_KIND,
    PLAY_CREATE_KIND,
    FORMATION_LINK_KIND,
    UNIVERSAL_FIXED_TEXT_KIND,
}
AUDIO_KINDS = frozenset({
    MENU_BACK_AUDIO_KIND,
    AUDO_AUDIO_KIND,
    AUSB_AUDIO_KIND,
})
AUSB_LOGICAL_ASSET_RE = re.compile(
    r"nfl2k5\.audio\.ausb\.o\d{4}\.c\d{4}\.r\d{5}\Z"
)
AUSB_CANONICAL_ASSET_RE = re.compile(
    r"nfl2k5\.audio\.ausb\.physical\.o\d{4}\."
    r"s[0-9a-f]{10}\.n[0-9a-f]{10}\Z"
)
TEAM_IDENTITY_POINTERS = {
    "nickname": 0x104,
    "abbreviation": 0x108,
    "city": 0x138,
    "city_abbreviation": 0x13C,
}
ROST_OUTER_PACK_OFFSET = 0x00392800
# The pack holding the compressed-SCNE Crib texture, by name rather than by
# sector: sector numbers differ between a pressed disc and any rebuild.
CRIB_SCENE_PACK_NAME = "c"
ROST_WRAPPER_SIZE = 0x20
ROST_TEAM_STRIDE = 0x1F4
ROST_BODY_SIZE = 593_760
ROST_TEAM_BASE = 0x41C8
ROST_TEAM_COUNT = 52
ROST_TEAM_SLOTS = 65
ROST_TEAM_COUNT_FIELD = 0x11C
ROST_PRIMARY_BASE = 0x0AFA8
ROST_PRIMARY_COUNT = 2479
ROST_SECONDARY_BASE = 0x3DD14
ROST_SECONDARY_COUNT = 68
ROST_PLAYER_STRIDE = 0x54
PLAYER_FIRST_POINTER_FIELD = 0x10
PLAYER_LAST_POINTER_FIELD = 0x14
PLAYER_JERSEY_FIELD = 0x20
PLAYER_JERSEY_MASK = 0x3F8
PLAYER_JERSEY_SHIFT = 3
PLAYER_FACE_SHIELD_MASK = 0x18000
PLAYER_FACE_SHIELD_SHIFT = 15
PLAYER_FACE_SHIELD_VALUES = frozenset({0, 1, 2})
ROSTER_POINTER_TEXT_FIELDS = (
    "nickname", "abbreviation", "asset_code", "city", "city_abbreviation",
)
UNIVERSAL_TEXT_SELECTOR_RE = re.compile(
    r"(?:strg:\d+:\d+:message:\d+|"
    r"cred:\d+:\d+:string:\d+|"
    r"situ:moment:\d+:(?:title|historical_description|challenge_objective|date)|"
    r"triv:question:\d+:(?:category|subject|question|answer_a|answer_b|answer_c|answer_d))\Z"
)


class ProjectError(ValueError):
    """Raised when any project, source, target, output, or proof fails closed."""


@dataclass(frozen=True)
class RosterResourceView:
    """Strictly decoded ROST bytes and their physical pack-0 ownership."""

    outer_index: int
    outer_id: str
    outer_size: int
    pack_offset: int
    body: bytes
    parsed: Mapping[str, Any]

    @property
    def body_size(self) -> int:
        return len(self.body)

    @property
    def resource_label(self) -> str:
        return str(self.parsed["label"])


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ProjectError(message)


def fixed_utf16le(value: str, allocation: int, label: str) -> bytes:
    """Encode a shorter/equal UTF-16 string into one existing allocation."""

    require(type(value) is str and bool(value), f"{label} cannot be empty")
    require("\0" not in value, f"{label} cannot contain a NUL character")
    require(allocation >= 2 and allocation % 2 == 0,
            f"{label} has an invalid UTF-16 allocation")
    try:
        encoded = value.encode("utf-16le")
    except UnicodeEncodeError as exc:
        raise ProjectError(f"{label} contains invalid Unicode") from exc
    required = len(encoded) + 2
    limit = allocation // 2 - 1
    if required > allocation:
        used = len(encoded) // 2
        raise ProjectError(
            f"{label} uses {used} UTF-16 units; its existing allocation allows "
            f"{limit}. Some emoji and uncommon symbols use two units."
        )
    payload = encoded + b"\0\0" + bytes(allocation - required)
    require(len(payload) == allocation,
            f"{label} did not preserve its fixed allocation")
    return payload


def load_roster_resources(
    pack0: Path,
    inventory: Path,
    outer_indices: Iterable[int],
) -> dict[int, RosterResourceView]:
    """Load only explicitly selected current/historical ROST resources."""

    wanted = {int(value) for value in outer_indices}
    require(bool(wanted), "sparse roster project selected no ROST resources")
    try:
        archive = parse_archive(pack0)
        records = nfl_roster.parse_inventory(inventory)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise ProjectError(f"could not open the NFL 2K5 roster catalog: {exc}") from exc
    selected = [record for record in records if record.outer_index in wanted]
    found = {record.outer_index for record in selected}
    require(found == wanted,
            f"ROST resources are missing from the index: {sorted(wanted - found)}")
    result: dict[int, RosterResourceView] = {}
    for record in selected:
        try:
            _raw, body = nfl_roster.load_body(archive, record)
            parsed = nfl_roster.parse_resource(archive, record)
            entry = archive.entries[record.outer_index]
        except (OSError, ValueError, KeyError, IndexError) as exc:
            raise ProjectError(
                f"could not parse ROST outer {record.outer_index}: {exc}"
            ) from exc
        require(len(entry.segments) == 1,
                f"ROST outer {record.outer_index} crosses archive packs")
        segment = entry.segments[0]
        require(segment.pack_ordinal == 0 and segment.size == entry.size,
                f"ROST outer {record.outer_index} is not wholly owned by pack 0")
        require(digest(body) == parsed.get("body_sha256"),
                f"ROST outer {record.outer_index} changed while parsing")
        result[record.outer_index] = RosterResourceView(
            record.outer_index,
            record.outer_id,
            record.outer_size,
            segment.pack_offset,
            body,
            parsed,
        )
    return result


def roster_text_reference_counts(view: RosterResourceView) -> Counter[int]:
    """Count all decoded ROST pointer domains before allowing an edit."""

    parsed = view.parsed
    result: Counter[int] = Counter({0x20: 1})

    def add(value: object) -> None:
        if value is not None:
            result[int(value)] += 1

    for team in parsed["teams"]:
        for field in ROSTER_POINTER_TEXT_FIELDS:
            add(team.get(f"{field}_offset"))
    for player in parsed["players"]:
        add(player.get("first_name_offset"))
        add(player.get("last_name_offset"))
    for stadium in parsed["stadiums"]:
        for field in (
            "name", "location", "asset_code", "display_name", "secondary_label",
        ):
            add(stadium.get(f"{field}_offset"))
    for coach in parsed["coaches"]:
        for field in (
            "first_name", "last_name", "description_1", "description_2",
            "description_3",
        ):
            add(coach.get(f"{field}_offset"))
    for college in parsed["colleges"]:
        add(college.get("name_offset"))
    for descriptor in parsed["historic_descriptors"]:
        add(descriptor.get("slug_offset"))
    for table_name in ("team_labels", "generated_names"):
        for item in parsed[table_name]:
            record = int(item["offset"])
            for relative in (0, 4):
                add(nfl_roster.relative_pointer(
                    view.body,
                    record + relative,
                    f"outer {view.outer_index} {table_name} {item['index']}",
                ))
    return result


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def file_digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(HASH_BLOCK), b""):
            result.update(block)
    return result.hexdigest()


def offset_digest(offsets: Iterable[int], width: str) -> str:
    result = hashlib.sha256()
    for value in offsets:
        result.update(struct.pack(width, value))
    return result.hexdigest()


def difference_runs(before: bytes, after: bytes) -> list[list[int]]:
    require(len(before) == len(after), "replacement changed fixed span size")
    runs: list[list[int]] = []
    for index, pair in enumerate(zip(before, after)):
        if pair[0] == pair[1]:
            continue
        if not runs or index != runs[-1][1] + 1:
            runs.append([index, index])
        else:
            runs[-1][1] = index
    return runs


def run_count(runs: list[list[int]]) -> int:
    return sum(end - start + 1 for start, end in runs)


def iter_run_offsets(runs: list[list[int]], base: int = 0) -> Iterable[int]:
    for start, end in runs:
        yield from range(base + start, base + end + 1)


@dataclass(frozen=True)
class ProjectFile:
    path: Path
    payload: bytes
    value: dict[str, Any]
    identity: tuple[int, int]
    equipment_compile_cache: Any = None


@dataclass(frozen=True)
class InputPin:
    path: Path
    payload: bytes
    size: int
    sha256: str
    identity: tuple[int, int]


@dataclass
class PreparedEdit:
    order: int
    kind: str
    selector: str
    project_edit: dict[str, Any]
    input_sha256: dict[str, str | None]
    target: dict[str, Any]
    pack_path: str
    pack_sector: int
    pack_size: int
    pack_sha256: str
    pack_offset: int
    absolute: int
    retail_span_sha256: str
    replacement_path: Path
    replacement_size: int
    replacement_sha256: str
    relative_runs: list[list[int]]
    import_report_path: Path
    import_report_sha256: str
    preview_paths: list[tuple[str, Path, int, str]]
    project_labels: tuple[str, ...] = ()


@dataclass
class PreparedProject:
    edits: list[PreparedEdit]
    temp_root: ownership.OwnedPath
    temp_files: list[ownership.OwnedPath]
    input_pins: dict[Path, InputPin]
    report_pins: dict[str, InputPin]
    #: Digit slots whose authored art could not be encoded inside the retail
    #: allocation at the quality floor.  Each keeps the RETAIL resource (no span
    #: is written) and is carried into the build manifest so the receipt names
    #: the slot; ``verify`` reconstructs the same rows from the same inputs.
    kept_retail: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class AudioOriginContext:
    """Private, process-local source-origin gates and complete AUSB topology."""

    exact_inventory: Any
    containment_inventory: Any
    streaming_catalog: StreamingSlotCatalog


def read_regular_bounded(path: Path, maximum: int, label: str) \
        -> tuple[Path, bytes, tuple[int, int]]:
    try:
        supplied = path.lstat()
    except FileNotFoundError as exc:
        raise ProjectError(f"{label} does not exist: {path}") from exc
    require(stat.S_ISREG(supplied.st_mode) and not stat.S_ISLNK(supplied.st_mode),
            f"{label} must be a non-symlink regular file")
    resolved = path.resolve(strict=True)
    descriptor = os.open(
        resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
        getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
    try:
        opened = os.fstat(descriptor)
        identity = (opened.st_dev, opened.st_ino)
        require(stat.S_ISREG(opened.st_mode) and
                identity == (supplied.st_dev, supplied.st_ino) and
                common.path_identity(resolved) == identity and
                0 < opened.st_size <= maximum,
                f"{label} pathname/type/size changed")
        payload = common.read_exact(descriptor, 0, opened.st_size)
        require(not platform_compat.pread(descriptor, 1, opened.st_size), f"{label} grew while reading")
        current = resolved.stat(follow_symlinks=False)
        require((current.st_dev, current.st_ino, current.st_size) ==
                (opened.st_dev, opened.st_ino, opened.st_size),
                f"{label} changed while reading")
        return resolved, payload, identity
    finally:
        os.close(descriptor)


def _string(record: dict[str, Any], name: str) -> bool:
    return type(record.get(name)) is str and bool(record[name])


def _integer(record: dict[str, Any], name: str) -> bool:
    return type(record.get(name)) is int


def validate_edit_shape(record: object, order: int) -> dict[str, Any]:
    require(isinstance(record, dict) and type(record.get("kind")) is str,
            f"edit {order} must be an object with a string kind")
    kind = record["kind"]
    if kind == model_project.KIND:
        require(set(record) == {"kind", "target", "recipe"} and _string(record, "target")
                and _string(record, "recipe"), f"edit {order} has invalid model fields/types")
    elif kind in {"torso", "sleeve", "pants"}:
        require(set(record) == TSET_FIELDS and
                _string(record, "asset_code") and _string(record, "side") and
                _integer(record, "variant") and _string(record, "clean_png") and
                (record["mud_png"] is None or _string(record, "mud_png")) and
                record["mud_mode"] in {"identity", "darken_60", "wet_93"} and
                not (record["mud_png"] is not None and
                     record["mud_mode"] in {"darken_60", "wet_93"}),
                f"edit {order} has invalid {kind} fields/types")
    elif kind == "live_helmet":
        require(set(record) == HELMET_FIELDS and
                _string(record, "asset_code") and _string(record, "side") and
                _integer(record, "variant") and _string(record, "family") and
                _string(record, "png"),
                f"edit {order} has invalid live_helmet fields/types")
    elif kind == "live_number_nameplate":
        require(set(record) == LIVE_ART_FIELDS and
                _string(record, "asset_code") and _string(record, "side") and
                _integer(record, "variant") and _string(record, "family") and
                (record["digit"] is None or type(record["digit"]) is int) and
                _string(record, "png"),
                f"edit {order} has invalid live_number_nameplate fields/types")
    elif kind == "team_select":
        require(set(record) == CARD_FIELDS and
                _string(record, "asset_code") and _string(record, "side") and
                _integer(record, "style") and _string(record, "family") and
                _integer(record, "resolution") and _string(record, "png"),
                f"edit {order} has invalid team_select fields/types")
    elif kind == "live_face":
        require(set(record) == FACE_FIELDS and _string(record, "face_id") and
                re.fullmatch(r"\d{4}", record["face_id"]) is not None and
                record.get("family") in {"f", "h", "n"} and
                _string(record, "png"),
                f"edit {order} has invalid live_face fields/types; only f/h/n are writable")
    elif kind == "create_team_field_art":
        require(set(record) == FIELD_ART_FIELDS and
                type(record.get("logo_code")) is int and
                record["logo_code"] in field_inventory.LOGO_CODES and
                record.get("weather") in {"D", "R", "S"} and
                record.get("texture") in {item[0] for item in field_inventory.TEXTURES} and
                _string(record, "png"),
                f"edit {order} has invalid create_team_field_art fields/types")
    elif kind == "team_identity":
        require(set(record) == TEAM_IDENTITY_FIELDS and
                type(record.get("team_index")) is int and
                0 <= record["team_index"] < 52 and
                all(type(record.get(name)) is str and bool(record[name]) and
                    "\0" not in record[name]
                    for name in ("city", "nickname", "abbreviation",
                                 "city_abbreviation")),
                f"edit {order} has invalid team_identity fields/types")
        try:
            for name in ("city", "nickname", "abbreviation", "city_abbreviation"):
                record[name].encode("utf-16le")
        except UnicodeEncodeError as exc:
            raise ProjectError(
                f"edit {order} team_identity contains invalid Unicode") from exc
    elif kind == "player_roster":
        require(set(record) == PLAYER_ROSTER_FIELDS and
                type(record.get("primary_player_index")) is int and
                0 <= record["primary_player_index"] < ROST_PRIMARY_COUNT and
                all(type(record.get(name)) is str and bool(record[name]) and
                    "\0" not in record[name]
                    for name in ("first_name", "last_name")) and
                type(record.get("jersey_number")) is int and
                0 <= record["jersey_number"] <= 99,
                f"edit {order} has invalid player_roster fields/types")
        try:
            record["first_name"].encode("utf-16le")
            record["last_name"].encode("utf-16le")
        except UnicodeEncodeError as exc:
            raise ProjectError(
                f"edit {order} player_roster contains invalid Unicode") from exc
    elif kind == ROSTER_TEAM_PROVIDER_KIND:
        changes = record.get("changes")
        require(set(record) == ROSTER_TEAM_TEXT_FIELDS and
                type(record.get("resource_outer_index")) is int and
                (record["resource_outer_index"] == 5 or
                 113 <= record["resource_outer_index"] <= 187) and
                type(record.get("team_index")) is int and
                record["team_index"] >= 0 and isinstance(changes, dict) and
                1 <= len(changes) <= len(ROSTER_TEAM_TEXT_CHANGE_FIELDS) and
                set(changes) <= ROSTER_TEAM_TEXT_CHANGE_FIELDS and
                all(type(value) is str and bool(value) and "\0" not in value
                    for value in changes.values()),
                f"edit {order} has invalid roster_team_text fields/types")
        try:
            for value in changes.values():
                value.encode("utf-16le")
        except UnicodeEncodeError as exc:
            raise ProjectError(
                f"edit {order} roster_team_text contains invalid Unicode") from exc
    elif kind == ROSTER_PLAYER_PROVIDER_KIND:
        changes = record.get("changes")
        legacy_primary = set(record) == ROSTER_PLAYER_TEXT_FIELDS
        pooled = set(record) == ROSTER_PLAYER_POOL_TEXT_FIELDS
        pool = (
            "primary_players" if legacy_primary else record.get("player_pool")
        )
        player_index = (
            record.get("primary_player_index")
            if legacy_primary else record.get("player_index")
        )
        require((legacy_primary or pooled) and
                type(record.get("resource_outer_index")) is int and
                (record["resource_outer_index"] == 5 or
                 113 <= record["resource_outer_index"] <= 187) and
                pool in {"primary_players", "secondary_players"} and
                type(player_index) is int and player_index >= 0 and
                player_index < (ROST_PRIMARY_COUNT if pool == "primary_players"
                                else ROST_SECONDARY_COUNT) and
                isinstance(changes, dict) and
                1 <= len(changes) <= len(ROSTER_PLAYER_TEXT_CHANGE_FIELDS) and
                set(changes) <= ROSTER_PLAYER_TEXT_CHANGE_FIELDS and
                (pool == "primary_players" or
                 set(changes) <= {"jersey_number", "face_shield"}) and
                all(
                    (name == "jersey_number" and type(value) is int and
                     0 <= value <= 99) or
                    (name == "face_shield" and type(value) is int and
                     value in PLAYER_FACE_SHIELD_VALUES) or
                    (name in {"first_name", "last_name"} and
                     type(value) is str and bool(value) and "\0" not in value)
                    for name, value in changes.items()
                ),
                f"edit {order} has invalid roster_player_text fields/types")
        try:
            for name in ("first_name", "last_name"):
                if name in changes:
                    changes[name].encode("utf-16le")
        except UnicodeEncodeError as exc:
            raise ProjectError(
                f"edit {order} roster_player_text contains invalid Unicode") from exc
    elif kind == "player_portrait":
        require(set(record) == PLAYER_PORTRAIT_FIELDS and
                type(record.get("portrait_id")) is str and
                re.fullmatch(r"\d{4}", record["portrait_id"], re.ASCII) is not None and
                _string(record, "png"),
                f"edit {order} has invalid player_portrait fields/types")
    elif kind == CRIB_TEAM_PHOTO_KIND:
        require(
            set(record) == CRIB_TEAM_PHOTO_FIELDS
            and type(record.get("selector")) is str
            and crib_photo_targets.SELECTOR_RE.fullmatch(record["selector"])
            is not None
            and int(record["selector"].split(":", 1)[1][:2]) < 32
            and _string(record, "png"),
            f"edit {order} has invalid crib_team_photo fields/types",
        )
    elif kind == CRIB_STANDALONE_TEXTURE_KIND:
        require(
            set(record) == CRIB_STANDALONE_TEXTURE_FIELDS
            and type(record.get("selector")) is str
            and crib_standalone_adapter.is_editable_selector(record["selector"])
            and _string(record, "png"),
            f"edit {order} has invalid crib_standalone_texture fields/types; "
            "choose an editable standalone Crib item or texture",
        )
    elif kind == CRIB_SCENE_TEXTURE_KIND:
        require(
            set(record) == CRIB_SCENE_TEXTURE_FIELDS
            and type(record.get("selector")) is str
            and record["selector"] in crib_scene_adapter.TARGETS
            and _string(record, "png"),
            f"edit {order} has invalid crib_scene_texture fields/types; choose "
            "one of the 25 proved Crib electronics surfaces",
        )
    elif kind == CRIB_SCENE_GEOMETRY_KIND:
        editable_scenes = {
            str(row["scene_id"])
            for row in crib_geometry_adapter.list_editable_scenes()
        }
        require(
            set(record) == CRIB_SCENE_GEOMETRY_FIELDS
            and record.get("target") in editable_scenes
            and _string(record, "recipe"),
            f"edit {order} has invalid crib_scene_geometry fields/types; choose "
            "one of the seven bounded Crib electronics scenes",
        )
    elif kind == PLAY_ROUTE_KIND:
        require(
            set(record) == PLAY_ROUTE_FIELDS
            and type(record.get("asset_id")) is str
            and re.fullmatch(
                r"nfl2k5\.resource\.o(?:030[7-9]|03[1-3][0-9]|034[0-3])\."
                r"c0000\.k504c4159",
                record["asset_id"],
                re.ASCII,
            ) is not None
            and all(
                type(record.get(field)) is int and record[field] >= 0
                for field in ("target_play_index", "donor_play_index")
            )
            and all(
                type(record.get(field)) is int and 0 <= record[field] < 11
                for field in ("target_slot_index", "donor_slot_index")
            ),
            f"edit {order} has invalid play_assignment_route fields/types",
        )
    elif kind == FORMATION_CREATE_KIND:
        require(
            set(record) <= FORMATION_CREATE_FIELDS | CREATE_OPTIONAL_FIELDS
            and (set(record) - CREATE_OPTIONAL_FIELDS) == FORMATION_CREATE_FIELDS
            and type(record.get("asset_id")) is str
            and re.fullmatch(
                r"nfl2k5\.resource\.o(?:030[7-9]|03[1-3][0-9]|034[0-3])\."
                r"c0000\.k504c4159",
                record["asset_id"],
                re.ASCII,
            ) is not None
            and type(record.get("donor_formation_index")) is int
            and record["donor_formation_index"] >= 0
            and (
                record.get("replace_index") is None
                or (type(record.get("replace_index")) is int and record["replace_index"] >= 0)
            )
            and (
                record.get("category_positions") is None
                or (
                    type(record.get("category_positions")) is list
                    and len(record["category_positions"]) == 11
                    and all(type(c) is int and 0 <= c <= 255 for c in record["category_positions"])
                    and type(record.get("category_index")) is int
                )
            ),
            f"edit {order} has invalid play_formation_create fields/types",
        )
    elif kind == PLAY_CREATE_KIND:
        require(
            set(record) <= PLAY_CREATE_FIELDS | CREATE_OPTIONAL_FIELDS
            and (set(record) - CREATE_OPTIONAL_FIELDS) == PLAY_CREATE_FIELDS
            and type(record.get("asset_id")) is str
            and re.fullmatch(
                r"nfl2k5\.resource\.o(?:030[7-9]|03[1-3][0-9]|034[0-3])\."
                r"c0000\.k504c4159",
                record["asset_id"],
                re.ASCII,
            ) is not None
            and type(record.get("donor_play_index")) is int
            and record["donor_play_index"] >= 0
            and (
                record.get("replace_index") is None
                or (type(record.get("replace_index")) is int and record["replace_index"] >= 0)
            )
            and (
                record.get("play_flags") is None
                or (type(record.get("play_flags")) is int and 0 <= record["play_flags"] <= 0xFFFFFFFF)
            ),
            f"edit {order} has invalid play_create fields/types",
        )
    elif kind == FORMATION_LINK_KIND:
        require(
            set(record) <= FORMATION_LINK_FIELDS | LINK_OPTIONAL_FIELDS
            and (set(record) - LINK_OPTIONAL_FIELDS) == FORMATION_LINK_FIELDS
            and type(record.get("asset_id")) is str
            and re.fullmatch(
                r"nfl2k5\.resource\.o(?:030[7-9]|03[1-3][0-9]|034[0-3])\."
                r"c0000\.k504c4159",
                record["asset_id"],
                re.ASCII,
            ) is not None
            and type(record.get("formation_index")) is int
            and record["formation_index"] >= 0
            and type(record.get("play_index")) is int
            and record["play_index"] >= 0
            and (
                record.get("group") is None
                or (type(record.get("group")) is int and 0 <= record["group"] <= 3)
            ),
            f"edit {order} has invalid play_formation_link fields/types",
        )
    elif kind == SCOREBUG_TEXTURE_KIND:
        require(
            set(record) == SCOREBUG_TEXTURE_FIELDS
            and record.get("target") in scorebug_adapter.SCOREBUG_TARGETS
            and _string(record, "png"),
            f"edit {order} has invalid scorebug_texture fields/types",
        )
    elif kind == STADIUM_TEXTURE_KIND:
        require(
            set(record) == STADIUM_TEXTURE_FIELDS
            and type(record.get("target")) is str
            and STADIUM_TEXTURE_SELECTOR_RE.fullmatch(record["target"]) is not None
            and _string(record, "png"),
            f"edit {order} has invalid stadium_texture fields/types; choose a "
            "canonical Editable P8 target from Stadium Studio",
        )
    elif kind == STADIUM_GEOMETRY_KIND:
        require(
            set(record) == STADIUM_GEOMETRY_FIELDS
            and record.get("target") == STADIUM_GEOMETRY_TARGET
            and _string(record, "recipe"),
            f"edit {order} has invalid stadium_geometry fields/types; choose "
            "the bounded full-scene target exported by Stadium Studio",
        )
    elif kind == P8_TEXTURE_KIND:
        require(
            set(record) == P8_TEXTURE_FIELDS
            and type(record.get("asset_id")) is str
            and record["asset_id"].startswith("p8:")
            and _string(record, "png"),
            f"edit {order} has invalid p8_texture fields/types; choose a "
            "target from the All Textures workspace",
        )
    elif kind == UNIFORM_EQUIPMENT_KIND:
        require(
            set(record) == UNIFORM_EQUIPMENT_FIELDS
            and type(record.get("asset_id")) is str
            and re.fullmatch(
                r"tset:\d+:(?:[4-9]|10):\d+:"
                r"(?:socks|elbowpad|glove|longsleeve|shoes|wristband)"
                r"\d{2}(?:_mud)?",
                record["asset_id"],
                re.ASCII,
            ) is not None
            and _string(record, "png"),
            f"edit {order} has invalid uniform_equipment_texture fields/types; "
            "choose an Editable equipment target from All Textures",
        )
    elif kind == UNIF_COLOR_KIND:
        require(
            set(record) == UNIF_COLOR_FIELDS
            and type(record.get("selector")) is str
            and UNIF_COLOR_SELECTOR_RE.fullmatch(record["selector"]) is not None
            and _string(record, "facemask")
            and (record.get("turtleneck") is None or _string(record, "turtleneck")),
            f"edit {order} has invalid unif_color fields/types; select one "
            "physical uniform and give colours as AARRGGBB or #RRGGBB",
        )
    elif kind == UNIVERSAL_FIXED_TEXT_KIND:
        require(
            set(record) == UNIVERSAL_FIXED_TEXT_FIELDS
            and type(record.get("selector")) is str
            and UNIVERSAL_TEXT_SELECTOR_RE.fullmatch(record["selector"]) is not None
            and type(record.get("text")) is str
            and bool(record["text"])
            and "\0" not in record["text"],
            f"edit {order} has invalid universal_fixed_text fields/types",
        )
        try:
            record["text"].encode("utf-16le")
        except UnicodeEncodeError as exc:
            raise ProjectError(
                f"edit {order} universal_fixed_text contains invalid Unicode"
            ) from exc
    elif kind == MENU_BACK_AUDIO_KIND:
        require(set(record) == MENU_BACK_AUDIO_FIELDS and _string(record, "wav"),
                f"edit {order} has invalid menu_back_audio fields/types")
    elif kind == AUDO_AUDIO_KIND:
        require(
            set(record) == AUDO_AUDIO_FIELDS
            and type(record.get("asset_id")) is str
            and fixed_audo_adapter.ASSET_ID_RE.fullmatch(record["asset_id"])
            is not None
            and _string(record, "wav"),
            f"edit {order} has invalid audo_audio fields/types",
        )
    elif kind == AUSB_AUDIO_KIND:
        require(
            set(record) == AUSB_AUDIO_FIELDS
            and type(record.get("asset_id")) is str
            and (
                AUSB_LOGICAL_ASSET_RE.fullmatch(record["asset_id"]) is not None
                or AUSB_CANONICAL_ASSET_RE.fullmatch(record["asset_id"])
                is not None
            )
            and _string(record, "wav"),
            f"edit {order} has invalid ausb_audio fields/types",
        )
    else:
        raise ProjectError(f"edit {order} has unsupported kind: {kind!r}")
    return dict(record)


def read_project(path: Path, *, equipment_index: Path | None = None) -> ProjectFile:
    resolved, payload, identity = read_regular_bounded(
        path, MAX_PROJECT_BYTES, "visual-mod project")
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ProjectError("visual-mod project is invalid JSON") from exc
    require(isinstance(value, dict) and payload == canonical_json(value) and
            set(value) == {"schema", "purpose", "edits"} and
            value["schema"] == SCHEMA and type(value["purpose"]) is str and
            bool(value["purpose"]) and isinstance(value["edits"], list) and
            1 <= len(value["edits"]) <= MAX_EDITS,
            "visual-mod project schema/canonical encoding mismatch")
    edits = []
    for order, record in enumerate(value["edits"]):
        try:
            edits.append(validate_edit_shape(record, order))
        except Exception as exc:
            label = project_edit_label(record, order) if isinstance(record, dict) else f"Project edit index {order}"
            raise ProjectError(f"{label}: {exc}") from exc
    digit_targets = [live_art_targets.normalize_selector(
        edit["asset_code"], edit["side"], edit["variant"], edit["family"], edit["digit"])
        for edit in edits if edit["kind"] == "live_number_nameplate"]
    require(len(digit_targets) == len(set(digit_targets)),
            "project repeats a live digit/nameplate target, including family aliases; "
            "compose the source layers or extract fresh SOFTDRINK sources")
    model_targets = [edit["target"] for edit in edits if edit["kind"] == model_project.KIND]
    require(len(model_targets) == len(set(model_targets)), "project repeats a model set; keep one checked edit per set")
    identity_teams = [edit["team_index"] for edit in edits
                      if edit["kind"] == "team_identity"]
    require(len(identity_teams) == len(set(identity_teams)),
            "project repeats one team_identity team_index")
    roster_players = [edit["primary_player_index"] for edit in edits
                      if edit["kind"] == "player_roster"]
    require(len(roster_players) == len(set(roster_players)),
            "project repeats one player_roster primary_player_index")
    sparse_teams = [
        (edit["resource_outer_index"], edit["team_index"])
        for edit in edits if edit["kind"] == ROSTER_TEAM_PROVIDER_KIND
    ]
    require(len(sparse_teams) == len(set(sparse_teams)),
            "project repeats one roster_team_text resource/team")
    sparse_players = [
        (
            edit["resource_outer_index"],
            edit.get("player_pool", "primary_players"),
            edit.get("player_index", edit.get("primary_player_index")),
        )
        for edit in edits if edit["kind"] == ROSTER_PLAYER_PROVIDER_KIND
    ]
    require(len(sparse_players) == len(set(sparse_players)),
            "project repeats one roster_player_text resource/player")
    require(not ({(5, value) for value in identity_teams} & set(sparse_teams)),
            "project mixes legacy and sparse edits for one team")
    require(not ({(5, "primary_players", value) for value in roster_players}
                 & set(sparse_players)),
            "project mixes legacy and sparse edits for one player")
    portrait_ids = [edit["portrait_id"] for edit in edits
                    if edit["kind"] == "player_portrait"]
    require(len(portrait_ids) == len(set(portrait_ids)),
            "project repeats one player_portrait portrait_id")
    crib_photo_selectors = [
        edit["selector"] for edit in edits
        if edit["kind"] == CRIB_TEAM_PHOTO_KIND
    ]
    require(
        len(crib_photo_selectors) == len(set(crib_photo_selectors)),
        "project repeats one crib_team_photo selector",
    )
    crib_standalone_selectors = [
        edit["selector"] for edit in edits
        if edit["kind"] == CRIB_STANDALONE_TEXTURE_KIND
    ]
    require(
        len(crib_standalone_selectors) == len(set(crib_standalone_selectors)),
        "project repeats one crib_standalone_texture selector",
    )
    crib_scene_selectors = [
        edit["selector"] for edit in edits
        if edit["kind"] == CRIB_SCENE_TEXTURE_KIND
    ]
    require(
        len(crib_scene_selectors) == len(set(crib_scene_selectors)),
        "project repeats one crib_scene_texture selector",
    )
    crib_geometry_targets = [
        edit["target"] for edit in edits
        if edit["kind"] == CRIB_SCENE_GEOMETRY_KIND
    ]
    require(
        len(crib_geometry_targets) == len(set(crib_geometry_targets)),
        "project repeats one bounded Crib geometry scene",
    )
    play_route_targets = [
        (
            edit["asset_id"], edit["target_play_index"],
            edit["target_slot_index"],
        )
        for edit in edits if edit["kind"] == PLAY_ROUTE_KIND
    ]
    require(
        len(play_route_targets) == len(set(play_route_targets)),
        "project repeats one PLAY assignment-route target",
    )
    scorebug_targets = [
        edit["target"] for edit in edits
        if edit["kind"] == SCOREBUG_TEXTURE_KIND
    ]
    require(
        len(scorebug_targets) == len(set(scorebug_targets)),
        "project repeats one scorebug_texture target",
    )
    stadium_texture_targets = [
        edit["target"] for edit in edits
        if edit["kind"] == STADIUM_TEXTURE_KIND
    ]
    require(
        len(stadium_texture_targets) == len(set(stadium_texture_targets)),
        "project repeats one stadium_texture target",
    )
    require(
        sum(edit["kind"] == STADIUM_GEOMETRY_KIND for edit in edits) <= 1,
        "project repeats the bounded Stadium geometry target",
    )
    p8_texture_targets = [
        edit["asset_id"] for edit in edits
        if edit["kind"] == P8_TEXTURE_KIND
    ]
    require(
        len(p8_texture_targets) == len(set(p8_texture_targets)),
        "project repeats one p8_texture target",
    )
    uniform_equipment_targets = [
        edit["asset_id"] for edit in edits
        if edit["kind"] == UNIFORM_EQUIPMENT_KIND
    ]
    require(
        len(uniform_equipment_targets) == len(set(uniform_equipment_targets)),
        "project repeats one uniform-equipment texture target",
    )
    unif_color_selectors = [
        edit["selector"] for edit in edits
        if edit["kind"] == UNIF_COLOR_KIND
    ]
    require(
        len(unif_color_selectors) == len(set(unif_color_selectors)),
        "project repeats one unif_color uniform selector",
    )
    universal_text_selectors = [
        edit["selector"] for edit in edits
        if edit["kind"] == UNIVERSAL_FIXED_TEXT_KIND
    ]
    require(
        len(universal_text_selectors) == len(set(universal_text_selectors)),
        "project repeats one universal_fixed_text selector",
    )
    require(sum(edit["kind"] == MENU_BACK_AUDIO_KIND for edit in edits) <= 1,
            "project repeats the fixed menu_back_audio target")
    audo_assets = [edit["asset_id"] for edit in edits
                   if edit["kind"] == AUDO_AUDIO_KIND]
    require(len(audo_assets) == len(set(audo_assets)),
            "project repeats one standalone AUDO asset")
    ausb_assets = [edit["asset_id"] for edit in edits
                   if edit["kind"] == AUSB_AUDIO_KIND]
    require(len(ausb_assets) == len(set(ausb_assets)),
            "project repeats one streaming AUSB asset")
    normalized = {"schema": SCHEMA, "purpose": value["purpose"], "edits": edits}
    require(payload == canonical_json(normalized), "project normalization changed encoding")
    project = ProjectFile(resolved, payload, normalized, identity)
    if equipment_index is not None:
        equipment_cache = uniform_equipment_adapter.staged_equipment_cache()
        targets, _ = uniform_equipment_adapter.load_targets()
        for i, edit in enumerate(edits):
            if edit['kind'] != UNIFORM_EQUIPMENT_KIND:
                continue
            asset_id = edit['asset_id']
            target = targets.get(asset_id)
            require(target is not None, f'Unknown equipment target: {asset_id}')
            try:
                _, payload, _ = read_regular_bounded(project.path.parent / edit['png'], 32 * 1024 * 1024, 'equipment PNG')
                _, _, rgba = uniform_equipment_adapter.palette_tools.decode_rgba_png(payload, (target.width, target.height))
                uniform_equipment_adapter.import_settings(payload, asset_id, rgba)
            except (ValueError, uniform_equipment_adapter.ValidationError) as exc:
                raise ProjectError(f'Cannot load equipment edits: Project edit index {i}: {asset_id}: {exc}') from exc
        project = replace(project, equipment_compile_cache=equipment_cache)
    return project


def project_asset_paths(project: ProjectFile) -> list[Path]:
    result: list[Path] = []
    for edit in project.value["edits"]:
        if edit["kind"] in {"torso", "sleeve", "pants"}:
            names = ["clean_png", "mud_png"]
        elif edit["kind"] in {
            "team_identity", "player_roster",
            ROSTER_TEAM_PROVIDER_KIND,
            ROSTER_PLAYER_PROVIDER_KIND,
            UNIVERSAL_FIXED_TEXT_KIND,
            # A colour edit carries colours, not a file to pin.
            UNIF_COLOR_KIND,
            # Playbook edits carry logical selectors and authored numbers only.
            PLAY_ROUTE_KIND,
            FORMATION_CREATE_KIND,
            PLAY_CREATE_KIND,
            FORMATION_LINK_KIND,
        }:
            names = []
        elif edit["kind"] in AUDIO_KINDS:
            names = ["wav"]
        elif edit["kind"] in {STADIUM_GEOMETRY_KIND, CRIB_SCENE_GEOMETRY_KIND, model_project.KIND}:
            names = ["recipe"]
        else:
            names = ["png"]
        for name in names:
            text = edit[name]
            if text is None:
                continue
            supplied = Path(text)
            result.append(supplied if supplied.is_absolute()
                          else project.path.parent / supplied)
    return result


def pin_project_inputs(project: ProjectFile) -> dict[Path, InputPin]:
    pins: dict[Path, InputPin] = {}
    total = 0
    for index, edit in enumerate(project.value["edits"]):
        with _naming_project_edits(project, [index]):
            for supplied in project_asset_paths(replace(project, value={**project.value, "edits": [edit]})):
                resolved, payload, identity = read_regular_bounded(
                    supplied, 64 * 1024 * 1024 + 44, "project media input")
                if resolved in pins:
                    require(pins[resolved].identity == identity and
                            pins[resolved].payload == payload,
                            "one project PNG pathname changed between references")
                    continue
                total += len(payload)
                require(total <= MAX_TOTAL_INPUT_BYTES, "project input byte budget exceeded")
                pins[resolved] = InputPin(
                    resolved, payload, len(payload), digest(payload), identity)
    return pins


def project_input_indices(project: ProjectFile) -> dict[Path, list[int]]:
    """Map shared inputs once; diagnostics must not add quadratic path work."""
    result: dict[Path, list[int]] = {}
    for index, edit in enumerate(project.value["edits"]):
        for path in project_asset_paths(replace(project, value={**project.value, "edits": [edit]})):
            result.setdefault(path.resolve(), []).append(index)
    return result


def resolve_asset(project: ProjectFile, text: str,
                  pins: dict[Path, InputPin]) -> InputPin:
    supplied = Path(text)
    resolved = (supplied if supplied.is_absolute()
                else project.path.parent / supplied).resolve(strict=True)
    require(resolved in pins, "project input pin is absent")
    return pins[resolved]


def verify_input_pin(pin: InputPin) -> None:
    descriptor = os.open(
        pin.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
        getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
    try:
        current = os.fstat(descriptor)
        require(stat.S_ISREG(current.st_mode) and
                (current.st_dev, current.st_ino, current.st_size) ==
                (*pin.identity, pin.size) and
                common.path_identity(pin.path) == pin.identity and
                common.sha256_fd(descriptor) == pin.sha256,
                f"pinned input changed during workflow: {pin.path}")
    finally:
        os.close(descriptor)


def pin_reports(required_kinds: set[str]) -> dict[str, InputPin]:
    pins: dict[str, InputPin] = {}
    require(required_kinds <= set(REPORTS) | REPORT_FREE_KINDS,
            "project requires an unknown report kind")
    report_kinds = set(required_kinds - REPORT_FREE_KINDS)
    if required_kinds & AUDIO_KINDS:
        report_kinds.add(AUDO_AUDIO_KIND)
    for kind in sorted(report_kinds):
        path = REPORTS[kind]
        resolved, payload, identity = read_regular_bounded(
            path, 128 * 1024 * 1024, f"{kind} compatibility report")
        require(digest(payload) == REPORT_SHA256[kind],
                f"{kind} compatibility report SHA-256 mismatch")
        pins[kind] = InputPin(
            resolved, payload, len(payload), digest(payload), identity)
    return pins


def load_audio_origin_context(
    index_pin: ownership.PinnedLargeFile,
    inventory_pin: ownership.PinnedLargeFile,
    capacity_report: Path,
    source_cache_root: Path | None,
    exact_inventory_path: Path | None,
    containment_inventory_path: Path | None,
) -> AudioOriginContext:
    """Strictly load both private inventories from one canonical source cache."""

    require(
        all(
            isinstance(value, Path)
            for value in (
                source_cache_root,
                exact_inventory_path,
                containment_inventory_path,
            )
        ),
        "Audio edits need --source-cache-root, --audio-exact-inventory, and "
        "--audio-containment-inventory. Reopen the game in Mod Studio first.",
    )
    assert source_cache_root is not None
    assert exact_inventory_path is not None
    assert containment_inventory_path is not None
    supplied_root = source_cache_root.expanduser()
    root = supplied_root.resolve(strict=True)
    require(
        platform_compat.is_canonical_absolute_path(supplied_root, root),
        "Audio source-cache root must be its canonical absolute path",
    )
    expected_pack0 = root / SOURCE_CACHE_PACK_FOLDER / "0"
    expected_index = root / SOURCE_CACHE_INVENTORY_RELATIVE
    require(
        index_pin.path == expected_pack0
        and inventory_pin.path == expected_index,
        "Audio edits must use the pack index and resource inventory from the "
        "same source cache as the private audio gates",
    )
    # hf812: the cache folder is named after the digest of the person's own disc. This said it was always the project's own
    # dump, so with any other dump of the same game one replaced sound stopped the whole build ("does not belong to the
    # opened game disc"). What the sounds are is still pinned: the two private inventories and the archive index above.
    require(re.fullmatch(r"[0-9a-f]{64}", root.name) is not None,
            "The Studio's folder for your game disc has been renamed. Open your game disc again, then build.")
    source = SourceRecord(
        selected_path="$PINNED_SOURCE_XISO",
        inspected_path="$PINNED_SOURCE_XISO",
        kind="xiso",
        sha256=root.name,
        size=AUDIO_SOURCE_SIZE,
        recognized=True,
        fingerprint_id="nfl2k5-usa-retail-xiso",
        detected_game="nfl2k5",
        note="Backend-private source-cache binding",
    )
    cache = SourceCache(
        source=source,
        root=root,
        pack0=index_pin.path,
        inventory=inventory_pin.path,
        originals=root / "originals",
        resource_count=0,
        outer_entry_count=0,
        kind_counts={},
    )
    catalog = Nfl2k5AudioCatalog(cache, capacity_report=capacity_report)
    archive = parse_archive(cache.pack0)
    streaming_catalog = build_streaming_slot_catalog(
        catalog.streaming_ranges, archive
    )

    exact_store = Nfl2k5AudioSourceFingerprintStore()
    exact_expected = exact_store.inventory_path(cache)
    require(
        platform_compat.is_canonical_absolute_path(
            exact_inventory_path.expanduser(), exact_expected
        ),
        "Exact audio inventory path is not the canonical file in this source cache",
    )
    exact_inventory = exact_store.load_existing(
        cache, catalog.assets, streaming_catalog.slots
    )
    require(
        exact_inventory is not None,
        "Exact private audio inventory is missing. Reopen the game and let audio "
        "preparation finish before building.",
    )

    owner_ids = tuple(sorted(
        [asset.asset_id for asset in catalog.assets]
        + [
            owner.asset_id
            for slot in streaming_catalog.slots
            for owner in slot.owners
        ]
    ))
    policy = Nfl2k5AudioSourceContainmentScanner._policy(  # noqa: SLF001
        catalog.assets, streaming_catalog.slots
    )
    containment_store = Nfl2k5AudioSourceContainmentStore(
        expected_source_sha256=AUDIO_SOURCE_SHA256
    )
    containment_expected = containment_store.inventory_path(cache)
    require(
        platform_compat.is_canonical_absolute_path(
            containment_inventory_path.expanduser(), containment_expected
        ),
        "Containment audio inventory path is not the canonical file in this "
        "source cache",
    )
    containment_inventory = containment_store.load_existing(
        cache, policy, owner_ids
    )
    require(
        containment_inventory is not None,
        "Private audio containment inventory is missing. Reopen the game and "
        "let audio preparation finish before building.",
    )
    require(
        exact_inventory.source_sha256
        == containment_inventory.source_binding_sha256
        == AUDIO_SOURCE_SHA256,
        "The two private audio inventories do not belong to this source XISO",
    )
    return AudioOriginContext(
        exact_inventory,
        containment_inventory,
        streaming_catalog,
    )


def authorize_audio_input(
    pin: InputPin,
    *,
    channels: int,
    sample_rate: int,
    frame_count: int,
    context: AudioOriginContext,
) -> AuthorizedPcm16Wav:
    """Authorize the exact already-pinned bytes and return the sealed hand-off."""

    issued = authorize_strict_pcm16_wav(
        pin.payload,
        target_channels=channels,
        target_sample_rate=sample_rate,
        target_frame_count=frame_count,
        source_fingerprints=context.exact_inventory,
        containment_fingerprints=context.containment_inventory,
    )
    issued = require_authorized_pcm16_wav(issued)
    require(
        issued.wav_bytes is pin.payload
        and issued.wav_sha256 == pin.sha256,
        "Audio origin gate did not preserve the exact pinned WAV snapshot",
    )
    return issued


def resolve_ausb_project_edits(
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    context: AudioOriginContext,
) -> tuple[dict[int, Any], set[int]]:
    """Resolve aliases once; deduplicate identical PCM inputs, reject divergence."""

    slots_by_edit: dict[int, Any] = {}
    deduplicated_edits: set[int] = set()
    physical_inputs: dict[str, tuple[bytes, str, int]] = {}
    for edit_index, edit in enumerate(project.value["edits"]):
        if edit["kind"] != AUSB_AUDIO_KIND:
            continue
        slot = context.streaming_catalog.resolve(edit["asset_id"])
        pin = resolve_asset(project, edit["wav"], input_pins)
        previous = physical_inputs.get(slot.canonical_id)
        if previous is not None:
            previous_payload, previous_sha256, _previous_index = previous
            require(
                pin.sha256 == previous_sha256
                and pin.payload == previous_payload,
                "Streaming-audio aliases for one physical slot use different "
                "WAVs. Keep one edit or give every alias the same replacement.",
            )
            deduplicated_edits.add(edit_index)
            continue
        physical_inputs[slot.canonical_id] = (
            pin.payload, pin.sha256, edit_index
        )
        slots_by_edit[edit_index] = slot
    return slots_by_edit, deduplicated_edits


def safe_name(value: str) -> str:
    result = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return (result or "target")[:120]


def exclusive_payload(path: Path, payload: bytes,
                      parent: ownership.OwnedPath) -> ownership.OwnedPath:
    return ownership.exclusive_copy(path, payload, parent)


def normalized_import_report(report: dict[str, Any], project_edit: dict[str, Any],
                             kind: str) -> dict[str, Any]:
    value = copy.deepcopy(report)
    if "source_index" in value:
        value["source_index"] = "$CANONICAL_INDEX"
    if "canonical_inventory" in value:
        value["canonical_inventory"] = "$CANONICAL_INVENTORY"
    if isinstance(value.get("canonical_index"), dict):
        value["canonical_index"]["path"] = "$CANONICAL_INDEX"
    if isinstance(value.get("compatibility_report"), dict):
        value["compatibility_report"]["path"] = f"$PINNED_REPORT/{kind}"
    if isinstance(value.get("catalog"), dict):
        value["catalog"]["path"] = f"$PINNED_REPORT/{kind}"
    if isinstance(value.get("inventory"), dict):
        value["inventory"]["path"] = f"$PINNED_REPORT/{kind}"
    if isinstance(value.get("audit"), dict):
        value["audit"]["path"] = f"$PINNED_REPORT/{kind}"
    if isinstance(value.get("input_png"), dict):
        value["input_png"]["path"] = project_edit["png"]
        value["input_png"]["file_name"] = Path(project_edit["png"]).name
    if isinstance(value.get("input_pngs"), list):
        project_rows = project_edit.get("edits")
        by_target = {
            str(row.get("target")): str(row.get("png"))
            for row in project_rows
            if isinstance(row, dict)
            and isinstance(row.get("target"), str)
            and isinstance(row.get("png"), str)
        } if isinstance(project_rows, list) else {}
        for row in value["input_pngs"]:
            if not isinstance(row, dict):
                continue
            original = by_target.get(str(row.get("target")))
            if original is not None:
                row["path"] = original
                row["file_name"] = Path(original).name
    if isinstance(value.get("input_recipe"), dict):
        recipe = project_edit.get("recipe")
        if isinstance(recipe, str):
            value["input_recipe"]["path"] = recipe
            value["input_recipe"]["file_name"] = Path(recipe).name
    return value


HISTORICAL_REPORT_PROVENANCE_FIELDS = (
    "compatibility_report", "inventory", "audit", "catalog",
)


def replay_historical_import_report(current: dict[str, Any],
                                    historical: dict[str, Any],
                                    kind: str) -> dict[str, Any]:
    """Reconcile an old canonical import receipt with the current compiler.

    Compatibility catalogs are derived evidence and have legitimately changed
    since the retained proof was built.  The old receipt remains acceptable
    only when replacing those named provenance records makes it byte-for-byte
    equal to the newly reconstructed receipt.  Target, input, codec, preview,
    replacement and changed-run fields therefore cannot drift under this path.
    """

    require(isinstance(current, dict) and isinstance(historical, dict),
            f"historical import receipt is invalid for {kind}")
    replayed = copy.deepcopy(current)
    for field in HISTORICAL_REPORT_PROVENANCE_FIELDS:
        require((field in current) == (field in historical),
                f"historical import provenance shape changed for {kind}:{field}")
        if field in historical:
            replayed[field] = copy.deepcopy(historical[field])
    require(replayed == historical,
            f"historical import receipt differs beyond catalog provenance for {kind}")
    return replayed


def historical_live_art_target(current: Any,
                               historical_report: dict[str, Any]) -> Any:
    """Recreate the one pre-fix linear-P8 target without weakening selectors."""

    target = historical_report.get("target")
    require(isinstance(target, dict),
            "historical live-art receipt has no target")
    override = replace(
        current,
        width=int(target.get("width", -1)),
        height=int(target.get("height", -1)),
        layout_signature_sha256=str(
            target.get("layout_signature_sha256", "")
        ),
    )
    record = asdict(override)
    record.update({
        "selector": override.selector,
        "package_selector": override.package_selector,
        "outer_id": f"0x{override.outer_id:08x}",
        "compression_magic": f"0x{override.compression_magic:08x}",
        "packed_format": f"0x{override.packed_format:08x}",
        "descriptor_flags": f"0x{override.descriptor_flags:08x}",
    })
    require(
        record == target
        and override.width == current.height
        and override.height == current.width
        and override.format_name == current.format_name == "VC_P8_LINEAR",
        "historical live-art target changes more than the proved dimension "
        "interpretation",
    )
    return override


def stable_report_pin_record(kind: str, pin: InputPin) -> dict[str, Any]:
    """Serialize report evidence without leaking a private bundle root."""

    path = (
        f"$PINNED_REPORT/{kind}"
        if kind == CRIB_TEAM_PHOTO_KIND
        else str(pin.path)
    )
    return {"path": path, "size": pin.size, "sha256": pin.sha256}


def target_proof(kind: str, target: dict[str, Any]) \
        -> tuple[str, int, int, str, int, int, str]:
    if kind == "team_select":
        return (str(target["pack_path"]), int(target["pack_sector"]),
                int(target["pack_size"]), str(target["pack_sha256"]),
                int(target["span_pack_offset"]),
                int(target["xiso_absolute_span_offset"]), str(target["span_sha256"]))
    return (str(target["xiso_pack_path"]), int(target["xiso_pack_sector"]),
            int(target["xiso_pack_size"]), str(target["xiso_pack_sha256"]),
            int(target["pack_offset"]),
            int(target["xiso_absolute_span_offset"]), str(target["span_sha256"]))


def selector_for(kind: str, target: dict[str, Any]) -> str:
    if "selector" in target:
        return str(target["selector"])
    if kind == "live_helmet":
        return f"{target['asset_code']}{target['side']}{target['variant']}:{target['family']}"
    return f"{target['asset_code']}{target['side']}{target['variant']}"


def _copy_edit_input(order: int, role: str, pin: InputPin,
                     temp_root: ownership.OwnedPath,
                     files: list[ownership.OwnedPath]) -> Path:
    path = temp_root.path / f"{order:05d}_{role}.png"
    files.append(exclusive_payload(path, pin.payload, temp_root))
    return path


def build_team_identity_imports(edit: dict[str, Any], audit_path: Path) \
        -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                      str, dict[str, Any]]]:
    resolved, payload, _ = read_regular_bounded(
        audit_path, 32 * 1024 * 1024, "team-identity audit")
    require(digest(payload) == REPORT_SHA256["team_identity"],
            "team-identity audit SHA-256 mismatch")
    try:
        audit = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ProjectError("team-identity audit is invalid JSON") from exc
    require(payload == canonical_json(audit) and
            audit.get("schema") == "nfl2k5_team_identity_audit/v1" and
            audit.get("summary", {}).get("main_team_count") == 52 and
            audit.get("claims", {}).get("team_identity_disc_schema_proved") is True and
            audit.get("claims", {}).get("general_roster_writer_emitted") is False and
            audit.get("claims", {}).get("new_team_added") is False and
            audit.get("sources", {}).get("pack0", {}).get("sha256") == INDEX_SHA256 and
            isinstance(audit.get("teams"), list) and len(audit["teams"]) == 52,
            "team-identity audit schema/source/claims changed")
    team_index = int(edit["team_index"])
    team = audit["teams"][team_index]
    expected_record_offset = 0x41C8 + team_index * ROST_TEAM_STRIDE
    require(team.get("team_index") == team_index and
            int(team.get("team_record_body_offset")) == expected_record_offset and
            isinstance(team.get("fields"), dict),
            "team-identity audit team row changed")

    results = []
    for field in ("nickname", "abbreviation", "city", "city_abbreviation"):
        record = team["fields"].get(field)
        require(isinstance(record, dict) and
                int(record.get("record_pointer_field_offset")) ==
                TEAM_IDENTITY_POINTERS[field] and
                int(record.get("known_decoded_pointer_reference_count")) == 1 and
                record.get("value") == team.get(field),
                f"team-identity audit field changed/shared: {field}")
        allocation = int(record["utf16le_size_including_terminator"])
        before = (str(record["value"]) + "\0").encode("utf-16le")
        after = fixed_utf16le(
            str(edit[field]), allocation, f"team_identity {field}")
        require(len(before) == allocation,
                f"team_identity {field} retail UTF-16 allocation changed")
        body_offset = int(record["body_string_offset"])
        pack_offset = ROST_OUTER_PACK_OFFSET + ROST_WRAPPER_SIZE + body_offset
        absolute = RETAIL_PACK0_BYTE_OFFSET + pack_offset
        selector = f"team:{team_index}:{field}"
        target = {
            "selector": selector,
            "team_index": team_index,
            "field": field,
            "team_record_body_offset": expected_record_offset,
            "record_pointer_field_offset": TEAM_IDENTITY_POINTERS[field],
            "body_string_offset": body_offset,
            "allocation_bytes": allocation,
            "before": record["value"],
            "after": edit[field],
            "asset_code": team["asset_code"],
            "roster_size": int(team["roster_size"]),
            "stadium_index": int(team["stadium_index"]),
            "xiso_pack_path": "vc_53450030/0",
            "xiso_pack_sector": RETAIL_PACK0_SECTOR,
            "xiso_pack_byte_offset": RETAIL_PACK0_BYTE_OFFSET,
            "xiso_pack_size": INDEX_SIZE,
            "xiso_pack_sha256": INDEX_SHA256,
            "pack_offset": pack_offset,
            "xiso_absolute_span_offset": absolute,
            "span_sha256": digest(before),
        }
        report: dict[str, Any] = {
            "schema": "nfl2k5_visual_mod_team_identity_span/v1",
            "audit": {
                "path": str(resolved), "sha256": digest(payload),
            },
            "target": target,
            "replacement": {
                "utf16le_hex": after.hex(), "span_size": allocation,
                "span_sha256": digest(after),
                "same_allocation_size": True,
            },
            "unchanged": {
                "asset_code": team["asset_code"],
                "roster_size": int(team["roster_size"]),
                "stadium_index": int(team["stadium_index"]),
                "team_record_and_all_serialized_pointers": True,
            },
            "claims": {
                "fixed_size_team_identity_string_only": True,
                "art_code_modified": False,
                "roster_pointer_or_membership_modified": False,
                "stadium_modified": False,
                "xbe_color_modified": False,
                "relocation_or_allocation_modified": False,
                "runtime_visibility_proved": False,
            },
        }
        results.append((after, [], report, selector, target))
    return results


def build_player_roster_imports(edit: dict[str, Any], audit_path: Path) \
        -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                      str, dict[str, Any]]]:
    """Expand one public primary-player edit into three fixed physical spans."""
    resolved, payload, _ = read_regular_bounded(
        audit_path, 32 * 1024 * 1024, "player-roster audit")
    require(digest(payload) == REPORT_SHA256["player_roster"],
            "player-roster audit SHA-256 mismatch")
    try:
        audit = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ProjectError("player-roster audit is invalid JSON") from exc
    summary = audit.get("summary", {})
    layout = audit.get("layout", {})
    require(payload == canonical_json(audit) and
            audit.get("schema") == "nfl2k5_player_roster_audit/v1" and
            summary.get("primary_player_count") == ROST_PRIMARY_COUNT and
            summary.get("secondary_player_count") == ROST_SECONDARY_COUNT and
            summary.get("team_count") == ROST_TEAM_COUNT and
            layout.get("primary_players") == {
                "count": ROST_PRIMARY_COUNT, "offset": ROST_PRIMARY_BASE,
                "stride": ROST_PLAYER_STRIDE,
            } and
            layout.get("secondary_players") == {
                "count": ROST_SECONDARY_COUNT, "offset": ROST_SECONDARY_BASE,
                "stride": ROST_PLAYER_STRIDE,
            } and
            layout.get("teams") == {
                "count": ROST_TEAM_COUNT, "offset": ROST_TEAM_BASE,
                "stride": ROST_TEAM_STRIDE,
            } and
            audit.get("membership", {}).get("pointer_formula") ==
                "target = pointer_field + signed_i32 - 1" and
            audit.get("membership", {}).get("active_membership_pointer_count") == 2634 and
            audit.get("membership", {}).get("all_unused_slots_null") is True and
            audit.get("claims", {}).get("disc_player_table_proved") is True and
            audit.get("claims", {}).get("player_name_pointer_schema_proved") is True and
            audit.get("claims", {}).get("jersey_number_bits_proved") is True and
            audit.get("claims", {}).get("team_membership_pointer_schema_proved") is True and
            audit.get("claims", {}).get("all_28_rating_semantics_proved") is False and
            audit.get("claims", {}).get("runtime_visibility_proved") is False and
            audit.get("sources", {}).get("pack0", {}).get("sha256") == INDEX_SHA256 and
            audit.get("sources", {}).get("main_roster_body", {}).get("size") ==
                ROST_BODY_SIZE and
            isinstance(audit.get("players"), list) and
            len(audit["players"]) == ROST_PRIMARY_COUNT + ROST_SECONDARY_COUNT,
            "player-roster audit schema/source/claim boundary changed")

    player_index = int(edit["primary_player_index"])
    player = audit["players"][player_index]
    record_offset = ROST_PRIMARY_BASE + player_index * ROST_PLAYER_STRIDE
    require(player.get("pool") == "primary_players" and
            player.get("index") == player_index and
            int(player.get("record_body_offset")) == record_offset and
            int(player.get("first_name_known_pointer_reference_count")) == 1 and
            int(player.get("last_name_known_pointer_reference_count")) == 1 and
            type(player.get("first_name")) is str and
            type(player.get("last_name")) is str and
            type(player.get("jersey_number")) is int and
            type(player.get("face_id")) is int and
            type(player.get("position_code")) is int and
            isinstance(player.get("team_indices"), list) and
            player["team_indices"] == sorted(set(player["team_indices"])) and
            all(type(value) is int and 0 <= value < ROST_TEAM_COUNT
                for value in player["team_indices"]),
            "player-roster audit primary-player row changed")

    before_word = int(str(player["jersey_word_20"]), 16)
    old_number = int(player["jersey_number"])
    new_number = int(edit["jersey_number"])
    require((before_word >> PLAYER_JERSEY_SHIFT) & 0x7F == old_number and
            0 <= old_number <= 99,
            "player-roster audit jersey word changed")
    after_word = ((before_word & ~PLAYER_JERSEY_MASK) |
                  ((new_number & 0x7F) << PLAYER_JERSEY_SHIFT))
    require((after_word & ~PLAYER_JERSEY_MASK) ==
            (before_word & ~PLAYER_JERSEY_MASK),
            "player_roster jersey edit would alter unrelated word bits")

    common_target = {
        "primary_player_index": player_index,
        "player_record_body_offset": record_offset,
        "first_name_body_offset": int(player["first_name_body_offset"]),
        "last_name_body_offset": int(player["last_name_body_offset"]),
        "face_id": int(player["face_id"]),
        "position_code": int(player["position_code"]),
        "position": str(player["position"]),
        "team_indices": list(player["team_indices"]),
        "retail_jersey_number": old_number,
        "retail_jersey_word": f"0x{before_word:08x}",
        "replacement_jersey_number": new_number,
        "replacement_jersey_word": f"0x{after_word:08x}",
        "xiso_pack_path": "vc_53450030/0",
        "xiso_pack_sector": RETAIL_PACK0_SECTOR,
        "xiso_pack_byte_offset": RETAIL_PACK0_BYTE_OFFSET,
        "xiso_pack_size": INDEX_SIZE,
        "xiso_pack_sha256": INDEX_SHA256,
    }
    results = []
    fields = (
        ("first_name", PLAYER_FIRST_POINTER_FIELD,
         int(player["first_name_body_offset"]), str(player["first_name"]),
         str(edit["first_name"])),
        ("last_name", PLAYER_LAST_POINTER_FIELD,
         int(player["last_name_body_offset"]), str(player["last_name"]),
         str(edit["last_name"])),
    )
    for field, pointer_field, body_offset, before_text, after_text in fields:
        before = (before_text + "\0").encode("utf-16le")
        after = fixed_utf16le(
            after_text, len(before), f"player_roster {field}")
        pack_offset = ROST_OUTER_PACK_OFFSET + ROST_WRAPPER_SIZE + body_offset
        selector = f"primary-player:{player_index}:{field}"
        target = {
            **common_target, "selector": selector, "field": field,
            "record_pointer_field_offset": pointer_field,
            "body_string_offset": body_offset,
            "allocation_bytes": len(before), "before": before_text,
            "after": after_text, "pack_offset": pack_offset,
            "xiso_absolute_span_offset": RETAIL_PACK0_BYTE_OFFSET + pack_offset,
            "span_sha256": digest(before),
        }
        report = {
            "schema": "nfl2k5_visual_mod_player_roster_span/v1",
            "audit": {"path": str(resolved), "sha256": digest(payload)},
            "target": target,
            "replacement": {
                "utf16le_hex": after.hex(), "span_size": len(after),
                "span_sha256": digest(after), "same_allocation_size": True,
            },
            "unchanged": {
                "team_membership_and_roster_counts": True,
                "all_serialized_pointers": True,
                "position": player["position"], "face_id": player["face_id"],
                "all_rating_and_unselected_player_bits": True,
            },
            "claims": {
                "primary_player_only": True,
                "fixed_size_identity_and_jersey_only": True,
                "team_membership_modified": False,
                "roster_count_modified": False,
                "serialized_pointer_modified": False,
                "position_modified": False, "face_id_modified": False,
                "ratings_modified": False, "runtime_visibility_proved": False,
            },
        }
        results.append((after, [], report, selector, target))

    before = struct.pack("<I", before_word)
    after = struct.pack("<I", after_word)
    body_offset = record_offset + PLAYER_JERSEY_FIELD
    pack_offset = ROST_OUTER_PACK_OFFSET + ROST_WRAPPER_SIZE + body_offset
    selector = f"primary-player:{player_index}:jersey_number"
    target = {
        **common_target, "selector": selector, "field": "jersey_number",
        "record_field_offset": PLAYER_JERSEY_FIELD,
        "body_field_offset": body_offset, "allocation_bytes": 4,
        "pack_offset": pack_offset,
        "xiso_absolute_span_offset": RETAIL_PACK0_BYTE_OFFSET + pack_offset,
        "span_sha256": digest(before),
    }
    report = {
        "schema": "nfl2k5_visual_mod_player_roster_span/v1",
        "audit": {"path": str(resolved), "sha256": digest(payload)},
        "target": target,
        "replacement": {
            "word_hex": after.hex(), "span_size": 4,
            "span_sha256": digest(after), "same_allocation_size": True,
            "masked_preservation_formula":
                "new_word = (old_word & ~0x3f8) | ((jersey & 0x7f) << 3)",
        },
        "unchanged": {
            "jersey_word_bits_outside_0x3f8": True,
            "team_membership_and_roster_counts": True,
            "all_serialized_pointers": True,
            "position": player["position"], "face_id": player["face_id"],
            "all_rating_and_unselected_player_bits": True,
        },
        "claims": {
            "primary_player_only": True,
            "fixed_size_identity_and_jersey_only": True,
            "team_membership_modified": False,
            "roster_count_modified": False,
            "serialized_pointer_modified": False,
            "position_modified": False, "face_id_modified": False,
            "ratings_modified": False, "runtime_visibility_proved": False,
        },
    }
    results.append((after, [], report, selector, target))
    return results


def _roster_span_target(
    view: RosterResourceView,
    *,
    selector: str,
    body_offset: int,
    before: bytes,
) -> dict[str, Any]:
    pack_offset = view.pack_offset + ROST_WRAPPER_SIZE + body_offset
    return {
        "selector": selector,
        "resource_outer_index": view.outer_index,
        "resource_outer_id": view.outer_id,
        "resource_label": view.resource_label,
        "resource_pack_offset": view.pack_offset,
        "resource_outer_size": view.outer_size,
        "resource_body_size": view.body_size,
        "resource_body_sha256": digest(view.body),
        "body_offset": body_offset,
        "allocation_bytes": len(before),
        "xiso_pack_path": "vc_53450030/0",
        "xiso_pack_sector": RETAIL_PACK0_SECTOR,
        "xiso_pack_byte_offset": RETAIL_PACK0_BYTE_OFFSET,
        "xiso_pack_size": INDEX_SIZE,
        "xiso_pack_sha256": INDEX_SHA256,
        "pack_offset": pack_offset,
        "xiso_absolute_span_offset": RETAIL_PACK0_BYTE_OFFSET + pack_offset,
        "span_sha256": digest(before),
    }


def build_roster_team_text_imports(
    edit: dict[str, Any], view: RosterResourceView,
) -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                str, dict[str, Any]]]:
    """Expand one sparse team edit into unique fixed UTF-16 spans."""

    team_index = int(edit["team_index"])
    teams = list(view.parsed["teams"])
    require(0 <= team_index < len(teams),
            "roster_team_text team_index is outside this resource")
    team = teams[team_index]
    require(int(team["index"]) == team_index and
            view.resource_label in {"roster", "historic"},
            "roster_team_text resource/team ordering changed")
    references = roster_text_reference_counts(view)
    results = []
    field_offsets = dict(TEAM_IDENTITY_POINTERS)
    for field in ("nickname", "abbreviation", "city", "city_abbreviation"):
        if field not in edit["changes"]:
            continue
        before_text = str(team[field])
        body_offset = int(team[f"{field}_offset"])
        before = (before_text + "\0").encode("utf-16le")
        require(view.body[body_offset:body_offset + len(before)] == before and
                references[body_offset] == 1,
                f"roster_team_text {field} allocation is changed or shared")
        after = fixed_utf16le(
            str(edit["changes"][field]), len(before),
            f"roster_team_text {field}")
        selector = f"roster:{view.outer_index}:team:{team_index}:{field}"
        target = {
            **_roster_span_target(
                view, selector=selector, body_offset=body_offset, before=before),
            "field": field,
            "team_index": team_index,
            "team_record_body_offset": int(team["offset"]),
            "record_pointer_field_offset": field_offsets[field],
            "body_string_offset": body_offset,
            "asset_code": str(team["asset_code"]),
            "roster_size": int(team["roster_size"]),
            "before": before_text,
            "after": str(edit["changes"][field]),
            "known_decoded_pointer_reference_count": references[body_offset],
        }
        report = {
            "schema": "nfl2k5_visual_mod_roster_team_text_span/v1",
            "target": target,
            "replacement": {
                "utf16le_hex": after.hex(),
                "span_size": len(after),
                "span_sha256": digest(after),
                "required_nul_terminator": True,
                "unused_allocation_zero_filled": True,
                "same_allocation_size": True,
            },
            "unchanged": {
                "asset_code": str(team["asset_code"]),
                "roster_size": int(team["roster_size"]),
                "team_record_and_all_serialized_pointers": True,
            },
            "claims": {
                "fixed_allocation_team_identity_string_only": True,
                "historical_resource": view.resource_label == "historic",
                "art_code_modified": False,
                "roster_pointer_or_membership_modified": False,
                "relocation_or_allocation_modified": False,
                "runtime_visibility_proved": False,
            },
        }
        results.append((after, [], report, selector, target))
    require(bool(results), "roster_team_text contains no supported changes")
    return results


def build_roster_player_text_imports(
    edit: dict[str, Any], view: RosterResourceView,
) -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                str, dict[str, Any]]]:
    """Expand one sparse player edit into fixed name/number spans."""

    player_pool = str(edit.get("player_pool", "primary_players"))
    player_index = int(edit.get("player_index", edit.get("primary_player_index")))
    matches = [
        player for player in view.parsed["players"]
        if player["pool"] == player_pool and
        int(player["index"]) == player_index
    ]
    require(len(matches) == 1,
            "roster_player_text player index is outside this resource/pool")
    player = matches[0]
    record_offset = int(player["offset"])
    raw = bytes.fromhex(str(player["raw_hex"]))
    require(len(raw) == ROST_PLAYER_STRIDE and
            view.body[record_offset:record_offset + ROST_PLAYER_STRIDE] == raw,
            "roster_player_text player record changed")
    before_word = struct.unpack_from("<I", raw, PLAYER_JERSEY_FIELD)[0]
    old_number = (before_word >> PLAYER_JERSEY_SHIFT) & 0x7F
    old_face_shield = (before_word >> PLAYER_FACE_SHIELD_SHIFT) & 0x3
    require(0 <= old_number <= 99,
            "roster_player_text retail jersey number is outside 0..99")
    references = roster_text_reference_counts(view)
    common_target = {
        "player_pool": player_pool,
        "player_index": player_index,
        "player_record_body_offset": record_offset,
        "face_id": struct.unpack_from("<H", raw, 0x06)[0],
        "position_code": raw[0x35],
        "team_indices": sorted(int(value) for value in player["team_refs"]),
        "retail_jersey_number": old_number,
        "retail_face_shield": old_face_shield,
        "retail_jersey_word": f"0x{before_word:08x}",
    }
    results = []
    for field, pointer_field in (
        ("first_name", PLAYER_FIRST_POINTER_FIELD),
        ("last_name", PLAYER_LAST_POINTER_FIELD),
    ):
        if field not in edit["changes"]:
            continue
        require(
            player_pool == "primary_players",
            f"roster_player_text {field} is unsupported for secondary players",
        )
        before_text = str(player[field])
        body_offset = int(player[f"{field}_offset"])
        before = (before_text + "\0").encode("utf-16le")
        require(view.body[body_offset:body_offset + len(before)] == before and
                references[body_offset] == 1,
                f"roster_player_text {field} allocation is changed or shared")
        after = fixed_utf16le(
            str(edit["changes"][field]), len(before),
            f"roster_player_text {field}")
        selector = (
            f"roster:{view.outer_index}:{player_pool.replace('_players', '')}-"
            f"player:{player_index}:{field}"
        )
        target = {
            **_roster_span_target(
                view, selector=selector, body_offset=body_offset, before=before),
            **common_target,
            "field": field,
            "record_pointer_field_offset": pointer_field,
            "body_string_offset": body_offset,
            "before": before_text,
            "after": str(edit["changes"][field]),
            "known_decoded_pointer_reference_count": references[body_offset],
        }
        report = {
            "schema": "nfl2k5_visual_mod_roster_player_text_span/v1",
            "target": target,
            "replacement": {
                "utf16le_hex": after.hex(), "span_size": len(after),
                "span_sha256": digest(after), "required_nul_terminator": True,
                "unused_allocation_zero_filled": True,
                "same_allocation_size": True,
            },
            "unchanged": {
                "team_membership_and_roster_counts": True,
                "all_serialized_pointers": True,
                "face_id": common_target["face_id"],
                "position_code": common_target["position_code"],
                "all_rating_and_unselected_player_bits": True,
            },
            "claims": {
                "primary_player_only": player_pool == "primary_players",
                "player_pool": player_pool,
                "fixed_allocation_identity_and_player_word_only": True,
                "historical_resource": view.resource_label == "historic",
                "team_membership_modified": False,
                "serialized_pointer_modified": False,
                "position_or_face_modified": False,
                "ratings_modified": False,
                "runtime_visibility_proved": False,
            },
        }
        results.append((after, [], report, selector, target))

    packed_fields = tuple(
        field for field in ("jersey_number", "face_shield")
        if field in edit["changes"]
    )
    if packed_fields:
        new_number = int(edit["changes"].get("jersey_number", old_number))
        new_face_shield = int(
            edit["changes"].get("face_shield", old_face_shield)
        )
        require(0 <= new_number <= 99,
                "roster_player_text jersey number must be 0..99")
        require(
            "face_shield" not in packed_fields
            or new_face_shield in PLAYER_FACE_SHIELD_VALUES,
            "roster_player_text face shield must be None, Clear, or Dark",
        )
        after_word = before_word
        after_word = ((after_word & ~PLAYER_JERSEY_MASK) |
                      ((new_number & 0x7F) << PLAYER_JERSEY_SHIFT))
        after_word = ((after_word & ~PLAYER_FACE_SHIELD_MASK) |
                      (new_face_shield << PLAYER_FACE_SHIELD_SHIFT))
        authored_mask = (
            (PLAYER_JERSEY_MASK if "jersey_number" in packed_fields else 0)
            | (PLAYER_FACE_SHIELD_MASK if "face_shield" in packed_fields else 0)
        )
        require((before_word & ~authored_mask) == (after_word & ~authored_mask),
                "roster_player_text packed edit changes unrelated bits")
        before = struct.pack("<I", before_word)
        after = struct.pack("<I", after_word)
        body_offset = record_offset + PLAYER_JERSEY_FIELD
        packed_field = (
            packed_fields[0] if len(packed_fields) == 1 else "player_word_20"
        )
        selector = (
            f"roster:{view.outer_index}:{player_pool.replace('_players', '')}-"
            f"player:{player_index}:{packed_field}"
        )
        target = {
            **_roster_span_target(
                view, selector=selector, body_offset=body_offset, before=before),
            **common_target,
            "field": packed_field,
            "packed_fields": list(packed_fields),
            "record_field_offset": PLAYER_JERSEY_FIELD,
            "body_field_offset": body_offset,
            "replacement_jersey_number": new_number,
            "replacement_face_shield": new_face_shield,
            "replacement_jersey_word": f"0x{after_word:08x}",
            "replacement_player_word_20": f"0x{after_word:08x}",
        }
        report = {
            "schema": "nfl2k5_visual_mod_roster_player_text_span/v1",
            "target": target,
            "replacement": {
                "word_hex": after.hex(), "span_size": 4,
                "span_sha256": digest(after),
                "masked_preservation_formula": (
                    "compose +0x20 from the retail word; author only requested "
                    "jersey bits 3..9 and/or face-shield bits 15..16"
                ),
                "authored_mask": f"0x{authored_mask:08x}",
            },
            "unchanged": {
                "player_word_bits_outside_authored_mask": True,
                "team_membership_and_roster_counts": True,
                "all_serialized_pointers": True,
                "face_id": common_target["face_id"],
                "position_code": common_target["position_code"],
                "all_rating_and_unselected_player_bits": True,
            },
            "claims": {
                "primary_player_only": player_pool == "primary_players",
                "player_pool": player_pool,
                "fixed_allocation_identity_and_player_word_only": True,
                "face_shield_is_per_player_type_not_uniform_tint": True,
                "loaded_save_may_override_disc_seed": True,
                "historical_resource": view.resource_label == "historic",
                "team_membership_modified": False,
                "serialized_pointer_modified": False,
                "position_or_face_modified": False,
                "ratings_modified": False,
                "runtime_visibility_proved": False,
            },
        }
        results.append((after, [], report, selector, target))
    require(bool(results), "roster_player_text contains no supported changes")
    return results


def build_player_portrait_imports(
    order: int, edit: dict[str, Any], project: ProjectFile,
    input_pins: dict[Path, InputPin], report_path: Path, index: Path,
    temp_root: ownership.OwnedPath, temp_files: list[ownership.OwnedPath],
) -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                str, dict[str, Any]]]:
    """Split one logical portrait import across its proved physical segments."""
    png_pin = resolve_asset(project, edit["png"], input_pins)
    png = _copy_edit_input(order, "portrait", png_pin, temp_root, temp_files)
    names = {
        "span_file": f"{order:05d}_portrait_replacement.bin",
        "manifest_file": f"{order:05d}_portrait_import.json",
        "preview_file": f"{order:05d}_portrait_preview.png",
    }
    replacement, preview, report = portrait_import.build_import(
        index, report_path, edit["portrait_id"], png, names)
    full_target = dict(report["target"])
    logical_selector = str(full_target["selector"])
    segments = list(full_target["span_segments"])
    require(1 <= len(segments) <= 2 and
            sum(int(item["size"]) for item in segments) == len(replacement) and
            int(full_target["span_size"]) == len(replacement),
            "player_portrait logical segment contract changed")
    archive = parse_archive(index)
    entry = archive.entries[int(full_target["outer_index"])]
    retail = read_entry_range(
        archive, entry, int(full_target["chunk_offset"]), len(replacement))
    require(digest(retail) == str(full_target["span_sha256"]),
            "player_portrait canonical retail span changed")

    results = []
    cursor = 0
    for segment_index, segment in enumerate(segments):
        relative = int(segment["span_relative_offset"])
        size = int(segment["size"])
        require(relative == cursor and size > 0 and relative + size <= len(retail),
                "player_portrait segments are not contiguous in logical order")
        cursor += size
        before_piece = retail[relative:relative + size]
        after_piece = replacement[relative:relative + size]
        selector = (f"{logical_selector}:segment:{segment_index + 1}-of-"
                    f"{len(segments)}")
        target = {
            "selector": selector,
            "logical_selector": logical_selector,
            "portrait_id": str(full_target["name"]),
            "segment_index": segment_index,
            "segment_count": len(segments),
            "span_relative_offset": relative,
            "logical_span_size": len(retail),
            "logical_retail_span_sha256": digest(retail),
            "logical_replacement_span_sha256": digest(replacement),
            "xiso_pack_path": str(segment["pack_path"]),
            "xiso_pack_sector": int(segment["pack_sector"]),
            "xiso_pack_size": int(segment["pack_size"]),
            "xiso_pack_sha256": str(segment["pack_sha256"]),
            "pack_offset": int(segment["pack_offset"]),
            "xiso_absolute_span_offset": int(segment["xiso_absolute_offset"]),
            "span_sha256": digest(before_piece),
        }
        segment_report = copy.deepcopy(report)
        segment_report["unified_physical_segment"] = {
            "selector": selector, "segment_index": segment_index,
            "segment_count": len(segments), "span_relative_offset": relative,
            "span_size": size, "retail_span_sha256": digest(before_piece),
            "replacement_span_sha256": digest(after_piece),
            "cross_pack_safe": len(segments) > 1,
        }
        previews = [(names["preview_file"], preview)] if segment_index == 0 else []
        results.append((after_piece, previews, segment_report, selector, target))
    require(cursor == len(retail), "player_portrait segment coverage changed")
    return results


def build_crib_standalone_texture_imports(
    order: int,
    edit: dict[str, Any],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    index: Path,
    temp_root: ownership.OwnedPath,
    temp_files: list[ownership.OwnedPath],
) -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str,
                dict[str, Any]]]:
    """Stage and compile one logical standalone Crib P8 texture."""

    png_pin = resolve_asset(project, edit["png"], input_pins)
    png = _copy_edit_input(
        order, "crib_standalone", png_pin, temp_root, temp_files
    )
    try:
        return (
            crib_standalone_adapter
            .build_unified_crib_standalone_texture_imports(
                index, str(edit["selector"]), png
            )
        )
    except crib_standalone_adapter.CribStandaloneTextureWriterError as exc:
        raise ProjectError(str(exc)) from exc


def build_crib_scene_texture_import(
    source_fd: int, png: Path, names: dict[str, str]
) -> tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str, dict[str, Any]]:
    """Compile the one proved compressed-SCNE Crib texture from the live source."""

    # SPAN_ABSOLUTE is where this span sits in the project's own rebuild, and a
    # pressed disc or a repack puts the same pack somewhere else entirely. The
    # pack is therefore located by NAME -- which is layout-independent -- and the
    # span offset derived from wherever that pack actually starts. Verified: in
    # the reference image pack "c" is at 5,231,806,464 and
    # 5,231,806,464 + SPAN_PACK_OFFSET == SPAN_ABSOLUTE exactly.
    _entries, _ = common.parse_xdvdfs(source_fd, os.fstat(source_fd).st_size)
    _pack = _entries.get(f"vc_53450030/{CRIB_SCENE_PACK_NAME}".casefold())
    require(_pack is not None, "crib scene source pack is missing")
    assert _pack is not None
    _span_absolute = _pack.byte_offset + crib_scene_import.SPAN_PACK_OFFSET
    source_span = common.read_exact(
        source_fd, _span_absolute, crib_scene_import.SPAN_SIZE
    )
    try:
        resolved, png_payload, rgba = crib_scene_import.read_png(png)
        replacement, preview, compile_report = crib_scene_import.compile_replacement(
            source_span, rgba
        )
    except crib_scene_import.BarMonitorError as exc:
        detail = str(exc)
        if "too visually complex" in detail:
            message = (
                "This Crib screen image has too much fine noise or dithering for "
                "the fixed game slot. Simplify those areas and try again."
            )
        elif "compresses outside" in detail:
            message = (
                "This Crib screen image is too flat for the safe game slot. Add "
                "a small amount of repeated visual detail and try again."
            )
        else:
            message = f"Could not prepare the Crib screen replacement: {detail}"
        raise ProjectError(message) from exc
    target = {
        "selector": crib_scene_import.SELECTOR,
        "asset_id": crib_scene_import.ASSET_ID,
        "scene": crib_scene_import.SCENE_NAME,
        "texture_index": crib_scene_import.TEXTURE_INDEX,
        "material": crib_scene_import.MATERIAL_NAME,
        "owning_shape": crib_scene_import.SHAPE_NAME,
        "owning_submesh_index": crib_scene_import.SUBMESH_INDEX,
        "width": 128,
        "height": 128,
        "format": "P8",
        "mip_levels": 5,
        "xiso_pack_path": crib_scene_import.PACK_PATH,
        "xiso_pack_sector": crib_scene_import.PACK_SECTOR,
        "xiso_pack_size": crib_scene_import.PACK_SIZE,
        "xiso_pack_sha256": crib_scene_import.PACK_SHA256,
        "pack_offset": crib_scene_import.SPAN_PACK_OFFSET,
        "xiso_absolute_span_offset": crib_scene_import.SPAN_ABSOLUTE,
        "span_size": crib_scene_import.SPAN_SIZE,
        "span_sha256": crib_scene_import.SOURCE_SPAN_SHA256,
    }
    report = {
        "schema": "nfl2k5_crib_scene_texture_import/v1",
        "target": target,
        "input_png": {
            "path": str(resolved),
            "file_name": resolved.name,
            "size": len(png_payload),
            "sha256": digest(png_payload),
            "rgba_sha256": digest(rgba),
            "strict_rgba8_noninterlaced": True,
        },
        "compile": compile_report,
        "replacement": {
            "span_size": len(replacement),
            "span_sha256": digest(replacement),
            "preview_file": names["preview_file"],
            "preview_sha256": digest(preview),
        },
        "claims": {
            "fixed_room_scne_span_only": True,
            "decoded_changes_bounded_to_bar_monitor_allocation": True,
            "all_five_p8_mips_regenerated": True,
            "room_geometry_and_other_decoded_allocations_preserved": True,
            "opaque_tail_preserved_from_user_source": True,
            "runtime_visibility_proved": False,
        },
    }
    return (
        replacement,
        [(names["preview_file"], preview)],
        report,
        crib_scene_import.SELECTOR,
        target,
    )


#: Coordinate fields a user actually chose in the UI, in the order they read.
#: A uniform edit carries no selector -- it is an asset code, a side and a
#: variant -- so "pants:" alone is useless when a project holds several.
_EDIT_COORDINATES = ("asset_code", "team", "side", "variant", "family", "digit", "slot",
                     "team_index", "primary_player_index", "player_index", "player_pool",
                     "resource_outer_index", "portrait_id", "face_id", "logo_code", "weather",
                     "target_play_index", "target_slot_index", "resolution", "style")


def describe_edit(edit: dict[str, Any]) -> str:
    """Name one project edit the way the person who made it would recognize it.

    A selector is the best label when a kind has one. Uniform edits do not, so
    fall back to the coordinates they were picked by, and to the bare kind only
    when there is genuinely nothing else to say.
    """

    kind = str(edit.get("kind") or "edit")
    for field in ("selector", "asset_id", "target"):
        value = edit.get(field)
        if isinstance(value, str) and value.strip():
            return f"{kind} {value.strip()}"
    parts = [
        f"{field}={edit[field]}"
        for field in _EDIT_COORDINATES
        if isinstance(edit.get(field), (str, int)) and str(edit[field]).strip()
    ]
    return f"{kind} ({', '.join(parts)})" if parts else kind


@functools.lru_cache(maxsize=1)
def _equipment_diagnostic_targets():
    return uniform_equipment_adapter.load_targets()[0]


# Original project indices are zero based. Compiled span order is a different
# namespace because several project edits can share a TSET or scene.
def project_edit_label(edit: dict[str, Any], index: int | None = None) -> str:
    kind = str(edit.get("kind", "edit"))
    page = ("Equipment" if kind == UNIFORM_EQUIPMENT_KIND else
            "Uniforms" if kind in {"torso", "sleeve", "pants", "live_helmet", "live_number_nameplate", UNIF_COLOR_KIND} else
            "Audio" if kind in AUDIO_KINDS else
            "Text & Team Identity" if kind in {"team_identity", UNIVERSAL_FIXED_TEXT_KIND, ROSTER_TEAM_PROVIDER_KIND, ROSTER_PLAYER_PROVIDER_KIND} else
            "Names, Numbers & Faces" if kind == "player_roster" else
            "Portraits & Faces" if kind in {"player_portrait", "live_face"} else
            "The Crib" if kind.startswith("crib_") else
            "Stadiums" if kind.startswith("stadium_") else
            "Field Art & Create-Team Art" if kind == "create_team_field_art" else
            "Presentation" if kind == "scorebug_texture" else
            "Playbooks" if "play" in kind or "formation" in kind else
            "Models" if "geometry" in kind or "model" in kind else
            "All Textures")
    part = str(edit.get("family") or kind).replace("_", " ")
    uniform = " / ".join(str(edit[k]) for k in ("asset_code", "side", "variant", "team_index") if k in edit)
    texture = str(edit.get("asset_id") or edit.get("selector") or edit.get("target") or edit.get("texture") or describe_edit(edit))
    if kind == UNIFORM_EQUIPMENT_KIND:
        name = texture.rsplit(":", 1)[-1]
        part = next((label for prefix, label in (("shoes", "Shoes"), ("glove", "Gloves"), ("socks", "Socks"), ("elbowpad", "Elbow pads"), ("longsleeve", "Long sleeves"), ("wristband", "Wristbands")) if name.startswith(prefix)), part)
        try:
            target = _equipment_diagnostic_targets().get(texture)
            if target is not None:
                uniform = target.set_selector
        except (OSError, ValueError):
            pass  # A missing catalog must not mask the original refusal.
    prefix = f"Project edit index {index}: " if index is not None else ""
    return f"{prefix}{page} / {part} / team or uniform set {uniform or 'not applicable'} / texture {texture}"


def project_includes(project: ProjectFile) -> list[dict[str, Any]]:
    """All edits in project order reversed; never use compiled span order."""
    return [{"project_edit_index": i, "label": project_edit_label(edit, i)}
            for i, edit in reversed(list(enumerate(project.value["edits"])))]


class ProjectEditTimeline:
    """Presentation order without rewriting the project's original edit indices.

    Old archives contain no creation times. Baseline rows share rank zero;
    subsequent changes are ranked by observed project revision, not asset name.
    """

    def __init__(self):
        self.revision = 0
        self.rows = {}

    def observe(self, document: dict[str, Any], *, baseline: bool = False) -> list[dict[str, Any]]:
        if baseline:
            self.rows = {}
        self.revision += 1
        current = {}
        result = []
        occurrences = Counter()
        for index, edit in enumerate(document.get("edits", [])):
            selection = {key: edit[key] for key in
                         ("kind", "asset_id", "selector", "target", *_EDIT_COORDINATES)
                         if key in edit}
            identity = canonical_json(selection)
            occurrences[identity] += 1
            key = (identity, occurrences[identity])
            stamps = []
            for field in ("png", "clean_png", "mud_png", "wav", "recipe"):
                if not edit.get(field):
                    continue
                try:
                    info = Path(edit[field]).stat()
                    stamps.append((field, info.st_size, info.st_mtime_ns, info.st_ino))
                except OSError:
                    stamps.append((field, "missing"))
            signature = digest(canonical_json([edit, stamps]))
            old = self.rows.get(key)
            rank = 0 if baseline else old[1] if old and old[0] == signature else self.revision
            current[key] = (signature, rank)
            result.append({"project_edit_index": index, "label": project_edit_label(edit, index),
                           "revision": rank, "original_order_known": rank != 0})
        self.rows = current
        return sorted(result, key=lambda row: (row["revision"], row["project_edit_index"]), reverse=True)


@contextlib.contextmanager
def _naming_project_edits(project: ProjectFile, indices: Iterable[int]):
    labels = [project_edit_label(project.value["edits"][i], i) for i in indices]
    try:
        yield
    except Exception as exc:
        raise ProjectError("; ".join(labels) + ": " + str(exc)) from exc


_BUILD_PHASE = contextvars.ContextVar("visual_build_phase", default="building the project")


def _diagnose_phase(initial):
    def decorate(function):
        @functools.wraps(function)
        def checked(*args, **kwargs):
            token = _BUILD_PHASE.set(initial)
            try:
                return function(*args, **kwargs)
            except Exception as exc:
                raise ProjectError(f"While {_BUILD_PHASE.get()}: {exc}") from exc
            finally:
                _BUILD_PHASE.reset(token)
        return checked
    return decorate


@contextlib.contextmanager
def _naming_prepared_edit(edit: PreparedEdit):
    try:
        yield
    except Exception as exc:
        labels = edit.project_labels or (describe_edit(edit.project_edit),)
        raise ProjectError("; ".join(labels) + ": " + str(exc)) from exc


@contextlib.contextmanager
def _naming_the_failing_edit(edit: dict[str, Any]):
    """Re-raise any import failure with the edit that caused it named.

    Without this an importer's message stands alone, and the honest ones are
    still useless in a multi-edit build: "VC-LZ stream needs more than the
    34416-byte bound" does not say which texture to go and simplify.
    """

    try:
        yield
    except ProjectError as exc:
        message = str(exc)
        label = describe_edit(edit)
        if message.startswith(label):
            raise
        raise ProjectError(f"{label}: {message}") from exc
    except Exception as exc:
        raise ProjectError(f"{describe_edit(edit)}: {exc}") from exc


#: Digit families whose fixed slots are small enough that authored art can be
#: impossible to encode at the 16-colour quality floor (see
#: ``nfl_live_numbers_nameplate_png_import.build_import``).  The nameplate atlas
#: and every other kind keep the hard refusal.
_KEPT_RETAIL_DIGIT_FAMILIES = frozenset({"jersey", "helmet", "arm"})


def kept_retail_record(edit: dict[str, Any], failure: BaseException,
                       input_pin: InputPin, report_path: Path) \
        -> dict[str, Any] | None:
    """The receipt row for one digit slot whose art cannot fit, or ``None``.

    Only a :class:`QualityBudgetError` from a live digit qualifies: every
    honest palette tier was encoded and overflowed the retail allocation.  A
    corrupt PNG, a changed report or any other importer fault still stops the
    build.  The row is built from the project edit and the pinned report only,
    so the independent ``verify`` pass reconstructs it byte for byte.
    """

    cause = failure.__cause__
    if not isinstance(cause, QualityBudgetError):
        return None
    if (edit.get("kind") != "live_number_nameplate"
            or edit.get("family") not in _KEPT_RETAIL_DIGIT_FAMILIES
            or type(edit.get("digit")) is not int):
        return None
    _, _, target = live_art_targets.select_target(
        edit["family"], edit["asset_code"], edit["side"], edit["variant"],
        edit["digit"], report_path)
    label = (f"{edit['family']} digit {edit['digit']} "
             f"({edit['asset_code']}{edit['side']}{edit['variant']})")
    from mod_editor.core.nfl2k5_digit_art import kept_retail_reason
    reason = kept_retail_reason(target.stored_size)
    return {
        "kind": "live_number_nameplate",
        "selector": target.selector,
        "asset_code": str(edit["asset_code"]),
        "side": str(edit["side"]),
        "variant": int(edit["variant"]),
        "family": str(edit["family"]),
        "digit": int(edit["digit"]),
        "stored_size": int(target.stored_size),
        "outcome": "kept_retail",
        "input_sha256": input_pin.sha256,
        "reason": reason,
        "message": f"{label}: {reason}",
        "replacement": {"span_sha256": target.span_sha256},
        "asset_label": (f"Uniforms / {edit['family']} digit {edit['digit']} / "
                        f"{edit['asset_code']}{edit['side']}{edit['variant']} / texture {target.selector}"),
        # Digit QualityBudgetError currently records overflow, not an exact
        # encoded length or a checked smaller image. Never invent those values
        # from an EquipmentFitError belonging to a different encoder.
        "shortfall_bytes": 1 if getattr(cause, "attempts", ()) else None,
        "shortfall_is_lower_bound": True,
        "suggestion": getattr(cause, "suggestion", None),
        "digit_preparation": getattr(cause, "preparation", None),
        "fit_attempts": list(getattr(cause, "attempts", ())),
    }


def build_one_import(order: int, edit: dict[str, Any], project: ProjectFile,
                     input_pins: dict[Path, InputPin], report_paths: dict[str, Path],
                     index: Path, inventory: Path, temp_root: ownership.OwnedPath,
                     temp_files: list[ownership.OwnedPath], source_fd: int,
                     historical_import_report: dict[str, Any] | None = None) \
        -> tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str, dict[str, Any]]:
    kind = edit["kind"]
    if kind in {"torso", "sleeve", "pants"}:
        clean_pin = resolve_asset(project, edit["clean_png"], input_pins)
        clean = _copy_edit_input(order, "clean", clean_pin, temp_root, temp_files)
        mud = None
        if edit["mud_png"] is not None:
            mud_pin = resolve_asset(project, edit["mud_png"], input_pins)
            mud = _copy_edit_input(order, "mud", mud_pin, temp_root, temp_files)
        module_targets, module_import = {
            "torso": (jersey_targets, jersey_import),
            "sleeve": (sleeve_targets, sleeve_import),
            "pants": (pants_targets, pants_import),
        }[kind]
        _, _, _, target = module_targets.select_target(
            edit["asset_code"], edit["side"], edit["variant"], report_paths[kind])
        replacement, previews, report = module_import.import_png(
            index, inventory, report_paths[kind], target, clean, mud, edit["mud_mode"])
        return replacement, previews, report, target.selector, asdict(target)

    png_pin = resolve_asset(project, edit["png"], input_pins)
    png = _copy_edit_input(order, "input", png_pin, temp_root, temp_files)
    names = {
        "span_file": f"{order:05d}_replacement.bin",
        "manifest_file": f"{order:05d}_import.json",
        "preview_file": f"{order:05d}_preview.png",
    }
    if kind == "live_helmet":
        replacement, previews, report = helmet_import.build_import(
            index, report_paths[kind], edit["asset_code"], edit["side"],
            edit["variant"], edit["family"], png)
        return (replacement, previews, report,
                selector_for(kind, report["target"]), dict(report["target"]))
    if kind == "live_number_nameplate":
        override = None
        legacy_dimensions = False
        if historical_import_report is not None:
            _, _, current_target = live_art_targets.select_target(
                edit["family"], edit["asset_code"], edit["side"],
                edit["variant"], edit["digit"], report_paths[kind]
            )
            historical_target = historical_live_art_target(
                current_target, historical_import_report
            )
            if historical_target != current_target:
                override = historical_target
                legacy_dimensions = True
        replacement, preview, report = live_art_import.build_import(
            index, report_paths[kind], edit["family"], edit["asset_code"],
            edit["side"], edit["variant"], edit["digit"], png, names,
            target_override=override,
            legacy_linear_dimensions=legacy_dimensions)
        return (replacement, [(names["preview_file"], preview)], report,
                str(report["target"]["selector"]), dict(report["target"]))
    if kind == "team_select":
        replacement, preview, report = card_import.build_import(
            index, report_paths[kind], edit["family"], edit["asset_code"],
            edit["side"], edit["style"], edit["resolution"], png, names)
        return (replacement, [(names["preview_file"], preview)], report,
                str(report["target"]["selector"]), dict(report["target"]))
    if kind == "live_face":
        replacement, previews, report = face_import.build_import(
            index, report_paths[kind], edit["face_id"], edit["family"], png)
        return (replacement, previews, report,
                str(report["target"]["face_id"]) + ":" +
                str(report["target"]["family"]), dict(report["target"]))
    if kind == "create_team_field_art":
        replacement, previews, report = field_import.build_import(
            index, report_paths[kind], edit["logo_code"], edit["weather"],
            edit["texture"], png)
        raw_target = dict(report["target"])
        proof_target = dict(raw_target)
        proof_target.update({
            "xiso_pack_path": "vc_53450030/0",
            "xiso_pack_sector": RETAIL_PACK0_SECTOR,
            "xiso_pack_byte_offset": RETAIL_PACK0_BYTE_OFFSET,
            "xiso_pack_size": INDEX_SIZE,
            "xiso_pack_sha256": INDEX_SHA256,
            "pack_offset": (int(raw_target["pack_offset"]) +
                            int(raw_target["chunk_offset"])),
            "xiso_absolute_span_offset": (
                RETAIL_PACK0_BYTE_OFFSET + int(raw_target["pack_offset"]) +
                int(raw_target["chunk_offset"])),
        })
        return (replacement, previews, report,
                str(raw_target["selector"]), proof_target)
    if kind == CRIB_TEAM_PHOTO_KIND:
        replacement, preview, report = crib_photo_import.build_import(
            index, report_paths[kind], edit["selector"], png, names)
        return (
            replacement,
            [(names["preview_file"], preview)],
            report,
            str(report["target"]["selector"]),
            dict(report["target"]),
        )
    if kind == CRIB_SCENE_TEXTURE_KIND:
        return build_crib_scene_texture_import(source_fd, png, names)
    if kind == SCOREBUG_TEXTURE_KIND:
        return scorebug_adapter.build_scorebug_texture_import(
            index,
            report_paths[kind],
            {**edit, "png": png},
        )
    if kind == STADIUM_TEXTURE_KIND:
        try:
            return stadium_texture_adapter.build_unified_stadium_texture_import(
                index, inventory, edit["target"], png
            )
        except stadium_texture_adapter.StadiumTextureWriterError as exc:
            raise ProjectError(str(exc)) from exc
    if kind == P8_TEXTURE_KIND and presentation_adapter.is_presentation_asset(edit["asset_id"]):
        try:
            return presentation_adapter.build_unified_presentation_mark_imports(
                index, str(edit["asset_id"]), Path(png)
            )[0]
        except presentation_adapter.PresentationMarkError as exc:
            raise ProjectError(str(exc)) from exc
    if kind == P8_TEXTURE_KIND:
        try:
            return p8_texture_adapter.build_unified_p8_texture_import(
                index, str(edit["asset_id"]), Path(png)
            )
        except p8_texture_adapter.P8TextureWriterError as exc:
            raise ProjectError(str(exc)) from exc
    raise ProjectError(f"unsupported edit kind after validation: {kind}")


def build_stadium_scene_import(
    order: int,
    edits: list[dict[str, Any]],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    index: Path,
    inventory: Path,
    temp_root: ownership.OwnedPath,
    temp_files: list[ownership.OwnedPath],
) -> tuple[
    bytes,
    list[tuple[str, bytes]],
    dict[str, Any],
    str,
    dict[str, Any],
]:
    """Stage and compose every selected P8 allocation in one Stadium SCNE."""

    require(bool(edits), "Stadium scene edit group is empty")
    staged: list[tuple[str, Path]] = []
    for index_in_scene, edit in enumerate(edits):
        pin = resolve_asset(project, edit["png"], input_pins)
        path = _copy_edit_input(
            order,
            f"stadium_{index_in_scene:04d}",
            pin,
            temp_root,
            temp_files,
        )
        staged.append((str(edit["target"]), path))
    try:
        built = stadium_texture_adapter.build_unified_stadium_texture_imports(
            index, inventory, staged
        )
    except stadium_texture_adapter.StadiumTextureWriterError as exc:
        raise ProjectError(str(exc)) from exc
    require(len(built) == 1, "One Stadium scene produced multiple resource spans")
    return built[0]


def build_stadium_geometry_import(
    order: int,
    geometry_edit: dict[str, Any],
    texture_edits: list[dict[str, Any]],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    index: Path,
    inventory: Path,
    temp_root: ownership.OwnedPath,
    temp_files: list[ownership.OwnedPath],
) -> tuple[
    bytes,
    list[tuple[str, bytes]],
    dict[str, Any],
    str,
    dict[str, Any],
]:
    """Stage one private recipe and compose any textures in the same SCNE."""

    recipe_pin = resolve_asset(project, geometry_edit["recipe"], input_pins)
    recipe = temp_root.path / f"{order:05d}_stadium_geometry.json"
    temp_files.append(exclusive_payload(recipe, recipe_pin.payload, temp_root))
    try:
        if not texture_edits:
            return stadium_texture_adapter.build_unified_stadium_geometry_import(
                index, inventory, recipe
            )
        staged: list[tuple[str, Path]] = []
        for texture_index, edit in enumerate(texture_edits):
            pin = resolve_asset(project, edit["png"], input_pins)
            png = _copy_edit_input(
                order,
                f"stadium_geometry_texture_{texture_index:04d}",
                pin,
                temp_root,
                temp_files,
            )
            staged.append((str(edit["target"]), png))
        return stadium_texture_adapter.build_unified_stadium_geometry_and_texture_import(
            index, inventory, recipe, staged
        )
    except stadium_texture_adapter.StadiumTextureWriterError as exc:
        raise ProjectError(str(exc)) from exc


def _safe_text_pack_sha256(pack: Any) -> str:
    """Hash one private extracted pack through a no-follow identity check."""

    path = Path(pack.path)
    supplied = path.lstat()
    require(
        stat.S_ISREG(supplied.st_mode)
        and not stat.S_ISLNK(supplied.st_mode)
        and supplied.st_size == int(pack.size),
        f"private text pack {pack.name} has the wrong type or size",
    )
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
    )
    try:
        opened = os.fstat(descriptor)
        identity = (opened.st_dev, opened.st_ino)
        require(
            stat.S_ISREG(opened.st_mode)
            and (supplied.st_dev, supplied.st_ino, supplied.st_size)
            == (opened.st_dev, opened.st_ino, opened.st_size)
            and common.path_identity(path.resolve(strict=True)) == identity,
            f"private text pack {pack.name} changed while opening",
        )
        result = common.sha256_fd(descriptor)
        current = path.stat(follow_symlinks=False)
        require(
            (current.st_dev, current.st_ino, current.st_size)
            == (opened.st_dev, opened.st_ino, opened.st_size),
            f"private text pack {pack.name} changed while hashing",
        )
        return result
    finally:
        os.close(descriptor)


def build_universal_fixed_text_import(
    edit: dict[str, Any],
    catalog: Any,
    replacement: Any,
    entries: Mapping[str, common.XdvdfsEntry],
    pack_hashes: dict[str, str],
) -> tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str, dict[str, Any]]:
    """Translate one logical safe-text selector into its private fixed span."""

    selector = str(edit["selector"])
    asset = catalog.get_selector(selector)
    require(
        asset.editable
        and asset.provider_kind == UNIVERSAL_FIXED_TEXT_KIND
        and replacement.selector == selector
        and replacement.asset_id == asset.asset_id
        and replacement.size == asset.allocation_bytes,
        f"universal text capability changed for {selector}",
    )
    pack = next(
        (item for item in catalog.archive.packs if item.name == replacement.pack_name),
        None,
    )
    require(pack is not None, f"universal text pack is missing for {selector}")
    assert pack is not None
    xiso_path = f"vc_53450030/{pack.name}"
    xiso_pack = entries.get(xiso_path.casefold())
    require(
        xiso_pack is not None and xiso_pack.size == pack.size,
        f"universal text XISO pack extent changed for {selector}",
    )
    assert xiso_pack is not None
    if pack.name not in pack_hashes:
        pack_hashes[pack.name] = _safe_text_pack_sha256(pack)
    absolute = xiso_pack.byte_offset + replacement.pack_offset
    target = {
        "selector": selector,
        "asset_id": asset.asset_id,
        "bank_kind": asset.bank_kind,
        "field": asset.field_name,
        "allocation_bytes": asset.allocation_bytes,
        "reference_count": asset.reference_count,
        "xiso_pack_path": xiso_path,
        "xiso_pack_sector": xiso_pack.sector,
        "xiso_pack_size": xiso_pack.size,
        "xiso_pack_sha256": pack_hashes[pack.name],
        "pack_offset": replacement.pack_offset,
        "xiso_absolute_span_offset": absolute,
        "span_sha256": replacement.preimage_sha256,
    }
    report = {
        "schema": "nfl2k5_visual_mod_universal_fixed_text_span/v1",
        "target": target,
        "replacement": {
            "span_size": replacement.size,
            "span_sha256": replacement.replacement_sha256,
            "utf16_code_units": len(str(edit["text"]).encode("utf-16le")) // 2,
            "required_nul_terminator": True,
            "unused_allocation_zero_filled": True,
            "same_allocation_size": True,
        },
        "claims": {
            "logical_selector_resolved_from_user_source": True,
            "pointer_and_resource_sizes_preserved": True,
            "public_project_contains_raw_offsets": False,
            "public_project_contains_original_text_or_bytes": False,
            "runtime_visibility_proved": False,
        },
    }
    return replacement.replacement, [], report, selector, target


def build_menu_back_audio_import(
    edit: dict[str, Any],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    audio_origin: AudioOriginContext,
) -> tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str, dict[str, Any]]:
    """Encode the one proved fixed AUDO slot for the composed writer."""

    pin = resolve_asset(project, edit["wav"], input_pins)
    authorized = authorize_audio_input(
        pin,
        channels=audo_import.CHANNELS,
        sample_rate=audo_import.SAMPLE_RATE,
        frame_count=audo_import.FRAME_COUNT,
        context=audio_origin,
    )
    source = audo_import.InputFile(
        pin.path,
        -1,
        pin.identity,
        len(authorized.wav_bytes),
        authorized.wav_sha256,
        authorized.wav_bytes,
    )
    try:
        wav = audo_import.parse_strict_wav(source)
        encoded = audo_import.encode_xbox_ima(wav.samples)
        decoded = audo_import.decode_xbox_ima(encoded)
        metrics = audo_import.quality(wav.samples, decoded)
    except audo_import.AudioImportError as exc:
        raise ProjectError(f"menu-back WAV is invalid: {exc}") from exc
    pack_offset = (
        audo_import.OUTER_PACK_OFFSET + audo_import.CHUNK_OFFSET +
        audo_import.HEADER_SIZE + audo_import.SYSTEM_SIZE
    )
    target = {
        "selector": "menu-back_01",
        "outer_index": audo_import.OUTER_INDEX,
        "chunk_index": audo_import.CHUNK_INDEX,
        "xiso_pack_path": audo_import.PACK_PATH,
        "xiso_pack_sector": audo_import.PACK_SECTOR,
        "xiso_pack_size": audo_import.PACK_SIZE,
        "xiso_pack_sha256": audo_import.PACK_SHA256,
        "pack_offset": pack_offset,
        "xiso_absolute_span_offset": audo_import.ABSOLUTE_PAYLOAD_OFFSET,
        "span_sha256": audo_import.SOURCE_PAYLOAD_SHA256,
        "wrapper_pack_offset": (
            audo_import.OUTER_PACK_OFFSET + audo_import.CHUNK_OFFSET
        ),
        "wrapper_size": audo_import.WRAPPER_SIZE,
        "wrapper_sha256": audo_import.WRAPPER_SHA256,
    }
    report = {
        "schema": "nfl2k5_visual_mod_menu_back_audio_span/v1",
        "input_wav": {
            "path": edit["wav"],
            "size": pin.size,
            "sha256": pin.sha256,
            "pcm_sha256": authorized.pcm_sha256,
            "channels": audo_import.CHANNELS,
            "sample_rate": audo_import.SAMPLE_RATE,
            "frame_count": audo_import.FRAME_COUNT,
        },
        "target": target,
        "replacement": {
            "span_size": len(encoded),
            "span_sha256": digest(encoded),
            "codec": "Xbox IMA ADPCM",
            "quality": metrics,
        },
        "claims": {
            "exact_source_origin_gate_passed": True,
            "source_containment_gate_passed": True,
            "fixed_size_standalone_audo_wav_import_proved": True,
            "generic_nfl_audo_import_proved": False,
            "runtime_visibility_proved": False,
            "wrapper_header_preserved": True,
            "system_metadata_preserved": True,
            "unknown_tail_preserved": True,
        },
    }
    return encoded, [], report, "menu-back_01", target


def build_audo_audio_import(
    edit: dict[str, Any],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    slot: Any,
    audio_origin: AudioOriginContext,
) -> tuple[bytes, list[tuple[str, bytes]], dict[str, Any], str, dict[str, Any]]:
    """Encode one catalog-authorized exact standalone AUDO physical slot."""

    require(edit["asset_id"] == slot.asset_id,
            "standalone-audio logical selector changed during resolution")
    pin = resolve_asset(project, edit["wav"], input_pins)
    authorized = authorize_audio_input(
        pin,
        channels=slot.channels,
        sample_rate=slot.sample_rate,
        frame_count=slot.frame_count,
        context=audio_origin,
    )
    try:
        wav = fixed_audo_adapter.parse_strict_wav(authorized.wav_bytes, slot)
        encoded = fixed_audo_adapter.encode_xbox_ima(wav, slot)
        decoded = fixed_audo_adapter.decode_xbox_ima(encoded, slot)
        metrics = fixed_audo_adapter.quality(wav.samples, decoded, slot)
    except fixed_audo_adapter.FixedAudoError as exc:
        raise ProjectError(
            f"standalone-audio WAV is invalid for {slot.name}: {exc}"
        ) from exc
    target = {
        "selector": slot.asset_id,
        "asset_id": slot.asset_id,
        "name": slot.name,
        "outer_index": slot.outer_index,
        "chunk_index": slot.chunk_index,
        "channels": slot.channels,
        "sample_rate": slot.sample_rate,
        "frame_count": slot.frame_count,
        "xiso_pack_path": slot.pack_path,
        "xiso_pack_sector": slot.pack_sector,
        "xiso_pack_size": slot.pack_size,
        "xiso_pack_sha256": slot.pack_sha256,
        "pack_offset": slot.payload_pack_offset,
        "xiso_absolute_span_offset": slot.payload_absolute_offset,
        "span_sha256": slot.payload_sha256,
        "wrapper_pack_offset": slot.wrapper_pack_offset,
        "wrapper_size": slot.wrapper_size,
        "wrapper_sha256": slot.wrapper_sha256,
        "wrapper_header_sha256": slot.wrapper_header_sha256,
        "system_size": slot.system_size,
        "system_sha256": slot.system_sha256,
        "tail_size": slot.tail_size,
        "tail_sha256": slot.tail_sha256,
    }
    report = {
        "schema": "nfl2k5_visual_mod_audo_audio_span/v1",
        "catalog": {
            "path": str(fixed_audo_adapter.CAPACITY_REPORT),
            "sha256": fixed_audo_adapter.CAPACITY_REPORT_SHA256,
            "legacy_capacity_classification": slot.classification,
            "product_edit_status": "Editable",
        },
        "input_wav": {
            "path": edit["wav"],
            "size": pin.size,
            "sha256": pin.sha256,
            "pcm_sha256": authorized.pcm_sha256,
            "channels": slot.channels,
            "sample_rate": slot.sample_rate,
            "frame_count": slot.frame_count,
        },
        "target": target,
        "replacement": {
            "span_size": len(encoded),
            "span_sha256": digest(encoded),
            "codec": "Xbox IMA ADPCM",
            "quality": metrics,
        },
        "claims": {
            "exact_source_origin_gate_passed": True,
            "source_containment_gate_passed": True,
            "fixed_size_standalone_audo_wav_import_proved": True,
            "distinct_exact_physical_slot_boundary": True,
            "semantic_aliases_expand_write_span": False,
            "semantic_cue_identity_proved": False,
            "exact_physical_outer_chunk_selector": True,
            "runtime_selector_ownership_proved": False,
            "runtime_visibility_proved": False,
            "wrapper_header_preserved": True,
            "system_metadata_preserved": True,
            "unknown_tail_preserved": True,
            "public_project_contains_raw_offsets": False,
            "public_project_contains_retail_audio": False,
        },
    }
    return encoded, [], report, slot.asset_id, target


def build_ausb_audio_imports(
    edit: dict[str, Any],
    project: ProjectFile,
    input_pins: dict[Path, InputPin],
    slot: Any,
    audio_origin: AudioOriginContext,
    entries: Mapping[str, common.XdvdfsEntry],
    source_fd: int,
    pack_hashes: dict[str, str],
) -> list[tuple[bytes, list[tuple[str, bytes]], dict[str, Any],
                str, dict[str, Any]]]:
    """Authorize and compile one logical AUSB slot into one or two XISO spans."""

    requested_asset_id = str(edit["asset_id"])
    require(
        audio_origin.streaming_catalog.resolve(requested_asset_id) is slot,
        "streaming-audio selector changed during resolution",
    )
    pin = resolve_asset(project, edit["wav"], input_pins)
    authorized = authorize_audio_input(
        pin,
        channels=slot.channels,
        sample_rate=slot.sample_rate,
        frame_count=slot.frame_count,
        context=audio_origin,
    )
    compiled = _compile_authorized_streaming_slot(slot, authorized)
    compiled.resolve_asset_id(requested_asset_id)
    require(
        compiled.input_wav_sha256 == pin.sha256
        and compiled.input_pcm_sha256 == authorized.pcm_sha256
        and 1 <= len(compiled.pack_slices) <= 2,
        "streaming-audio compiler lost its authorized input or fixed span plan",
    )

    results = []
    for span_index, payload_slice in enumerate(compiled.pack_slices):
        pack_path = f"vc_53450030/{payload_slice.pack_name}"
        pack = entries.get(pack_path.casefold())
        require(
            pack is not None
            and payload_slice.pack_offset + payload_slice.length <= pack.size,
            f"streaming-audio pack extent is unavailable: {pack_path}",
        )
        assert pack is not None
        if pack_path not in pack_hashes:
            pack_hashes[pack_path] = common.sha256_fd(
                source_fd, pack.byte_offset, pack.size
            )
        absolute = pack.byte_offset + payload_slice.pack_offset
        retail_sha256 = digest(common.read_exact(
            source_fd, absolute, payload_slice.length
        ))
        selector = (
            f"{compiled.canonical_id}.span{span_index}."
            f"p{payload_slice.payload_offset:010x}"
        )
        target = {
            "selector": selector,
            "requested_asset_id": requested_asset_id,
            "canonical_id": compiled.canonical_id,
            "affected_asset_ids": list(compiled.affected_asset_ids),
            "shared_owner_effect": compiled.shared_owner_effect,
            "composition_sha256": compiled.composition_sha256,
            "span_index": span_index,
            "span_count": len(compiled.pack_slices),
            "payload_offset": payload_slice.payload_offset,
            "xiso_pack_path": pack_path,
            "xiso_pack_sector": pack.sector,
            "xiso_pack_size": pack.size,
            "xiso_pack_sha256": pack_hashes[pack_path],
            "pack_offset": payload_slice.pack_offset,
            "xiso_absolute_span_offset": absolute,
            "span_sha256": retail_sha256,
        }
        report = {
            "schema": "nfl2k5_visual_mod_ausb_audio_span/v1",
            "input_wav": {
                "path": edit["wav"],
                "size": pin.size,
                "sha256": pin.sha256,
                "pcm_sha256": authorized.pcm_sha256,
                "channels": slot.channels,
                "sample_rate": slot.sample_rate,
                "frame_count": slot.frame_count,
            },
            "logical_effect": {
                "requested_asset_id": requested_asset_id,
                "canonical_id": compiled.canonical_id,
                "affected_asset_ids": list(compiled.affected_asset_ids),
                "shared_owner_effect": compiled.shared_owner_effect,
            },
            "target": target,
            "replacement": {
                "span_size": payload_slice.length,
                "span_sha256": payload_slice.payload_sha256,
                "whole_encoded_sha256": compiled.encoded_sha256,
                "decoded_pcm_sha256": compiled.decoded_pcm_sha256,
                "composition_sha256": compiled.composition_sha256,
                "codec": "Xbox IMA ADPCM",
            },
            "claims": {
                "exact_source_origin_gate_passed": True,
                "source_containment_gate_passed": True,
                "same_authorized_snapshot_encoded": True,
                "fixed_allocation_preserved": True,
                "one_or_two_pack_spans_only": True,
                "all_physical_aliases_change_together": True,
                "public_project_contains_raw_offsets": False,
                "public_project_contains_retail_audio": False,
                "private_source_fingerprints_serialized": False,
                "runtime_visibility_proved": False,
            },
        }
        results.append((payload_slice.payload, [], report, selector, target))
    return results


def _encode_worker_count():
    """Bound workers by available CPUs and conservative per-process memory."""
    import os
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    try:
        memory = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        if sys.platform.startswith("linux"):
            # Free pages exclude reclaimable filesystem cache. A just-read
            # retail image otherwise makes a 32 GiB machine look nearly full.
            try:
                for line in Path("/proc/meminfo").read_text().splitlines():
                    if line.startswith("MemAvailable:"):
                        memory = int(line.split()[1]) * 1024
                        break
            except (OSError, ValueError, IndexError):
                pass
        # 2 GB stay free for the system and the build itself.
        return max(1, min(8, max(1, cpus - 1), (memory - 2 * 1024**3) // (512 * 1024**2)))
    except (AttributeError, OSError, ValueError):
        return max(1, min(4, cpus))


def _parallel_uniform_import(arguments):
    """One independent fixed-span encode. Parent alone owns output writes."""
    order, edit, project, pins, reports, index, inventory, parent = arguments
    with platform_compat.temporary_directory(prefix=".uniform-encode-", dir=parent) as folder:
        root = ownership.track_existing(Path(folder), True)
        files = []
        try:
            return build_one_import(order, edit, project, pins, reports,
                                    index, inventory, root, files, -1)
        finally:
            ownership.cleanup_owned(files, [])


def _parallel_uniform_imports(edits, project, pins, reports, index, inventory, parent, workers,
                              cache=None, key_for=None, orders=None):
    """Bound in-flight misses, consume in order, and never schedule cache hits."""
    from collections import deque
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        pending = deque()
        def finish(item):
            key, edit, future, cached = item
            if cached is not None:
                return cached[0][0]
            result = future.result()
            if key is not None:
                cache.put(key, ([result], edit, None, edit["kind"]))
            return result
        try:
            for order, edit in zip(range(len(edits)) if orders is None else orders, edits):
                key = key_for(order, [order]) if key_for is not None and cache.root is not None else None
                cached = cache.get(key) if key is not None else None
                future = None if cached is not None else pool.submit(_parallel_uniform_import,
                    (order, edit, project, pins, reports, index, inventory, parent))
                pending.append((key, edit, future, cached))
                if len(pending) >= workers:
                    yield finish(pending.popleft())
            while pending:
                yield finish(pending.popleft())
        finally:
            for _, _, future, _ in pending:
                if future is not None:
                    future.cancel()


# --- Independent single-edit units (b77.4 fast1) -----------------------------
#
# Most of a league build is thousands of one-edit texture units (digits,
# portraits, faces, P8 art, kit layers).  Each is a pure function of its own
# edit, its own pinned input bytes, the pinned reports and the canonical
# index, so worker processes compile them and the serial loop consumes the
# results in project order.  The loop alone writes spans, receipts and
# previews, so every byte it writes is the byte the serial path wrote.
#
# Receipt file names carry an order number.  The first set is numbered by its
# project edit index wherever the previous parallel path ran (several encode
# workers, four or more such edits); everything else by its span order, which
# is only known when the serial loop reaches the edit.  Every unit compiles
# under a placeholder order, and the loop substitutes the real number; a
# result that names the placeholder anywhere else is discarded and compiled
# serially instead.  (b791: the first set used to compile under its edit index
# directly, which tied every saved result to its position in the project: one
# texture added early moved the index of everything after it and made all of
# those results miss.  The placeholder makes a saved result position-free; the
# bytes a build writes are the same, which the receipts' names prove.)

_UNIT_EDIT_ORDER_KINDS = frozenset({"torso", "sleeve", "pants", "live_helmet", "team_select"})
_UNIT_SPAN_ORDER_KINDS = frozenset({"live_number_nameplate", "live_face", "player_portrait",
                                    P8_TEXTURE_KIND})
UNIT_KINDS = _UNIT_EDIT_ORDER_KINDS | _UNIT_SPAN_ORDER_KINDS
#: Larger than any span order a MAX_EDITS project can reach.
_UNIT_PLACEHOLDER_ORDER = 918273
_UNIT_PLACEHOLDER_TEXT = str(_UNIT_PLACEHOLDER_ORDER)
_UNIT_PLACEHOLDER_PREFIX = f"{_UNIT_PLACEHOLDER_ORDER:05d}_"
#: Fewer units than this compile in the build process itself.
_UNIT_POOL_MINIMUM = 8
#: Bump when the unit cache record or the placeholder scheme changes.
_UNIT_CACHE_VERSION = 2
#: Environment that selects workers or caching only; never part of a cache key.
_UNIT_ENV_NOT_IN_KEY = frozenset({"NFL2K5_BUILD_WORKERS", "NFL2K5_DISABLE_COMPILE_CACHE",
                                  "NFL2K5_COMPILE_CACHE_MAX_MB", "NFL2K5_PROJECT_STAGE_CACHE_ROOT"})


def _repo_file(module) -> str:
    return Path(module.__file__).resolve().relative_to(ROOT).as_posix()


def _unit_code_roots() -> dict[str, tuple[str, ...]]:
    """The compile modules of each independent unit kind: the importer and the target selector its branch of
    ``build_one_import`` (or the portrait / P8 builder) calls. The cache follows their imports from the source
    (``nfl2k5_stage_cache.CodeIdentity``), so a Studio update that touches none of those files keeps every compiled
    texture. The kit layers share one entry because their importers are siblings.
    ``tests/mod_editor/test_b791_h6_stage_cache.py`` pins this table to the tool's own dispatch."""
    kits = tuple(_repo_file(module) for module in (
        jersey_import, jersey_targets, sleeve_import, sleeve_targets, pants_import, pants_targets))
    pairs = {
        "live_helmet": (helmet_import, helmet_targets),
        "live_number_nameplate": (live_art_import, live_art_targets),
        "team_select": (card_import, card_targets),
        "live_face": (face_import, face_targets),
        "player_portrait": (portrait_import, portrait_targets),
        P8_TEXTURE_KIND: (p8_texture_adapter, presentation_adapter),
    }
    table = {kind: tuple(_repo_file(module) for module in modules) for kind, modules in pairs.items()}
    table.update({"torso": kits, "sleeve": kits, "pants": kits})
    return table


_UNIT_CODE_ROOTS: dict[str, tuple[str, ...]] = _unit_code_roots()
#: What every compile runs besides its own importers: the file-ownership and pinning helpers that stage an edit's input copy.
#: They count by their own source (see CodeIdentity.identity ``leaves``); the traced compile shows nothing beyond them runs.
_UNIT_PLUMBING: tuple[str, ...] = (_repo_file(ownership), _repo_file(common))
#: The project tool's own dispatch: only the functions the entry points reach by name count, not the other build steps.
_UNIT_DISPATCH: tuple[str, tuple[str, ...]] | None = ("tools/nfl2k5_visual_mod_project.py", ("_unit_compile",))
#: Helpers of that dispatch that only word a failure; only successful compiles are saved, so improving a message keeps every result.
_UNIT_DISPATCH_WORDING = ("_naming_the_failing_edit", "describe_edit", "project_edit_label")
#: How many cached results of each kind are recompiled and compared before any is trusted.
_UNIT_CANARIES_PER_KIND = 2


def _available_memory() -> int | None:
    try:
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
        if os.name == "nt":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total_physical", ctypes.c_ulonglong),
                            ("available_physical", ctypes.c_ulonglong),
                            ("total_page_file", ctypes.c_ulonglong),
                            ("available_page_file", ctypes.c_ulonglong),
                            ("total_virtual", ctypes.c_ulonglong),
                            ("available_virtual", ctypes.c_ulonglong),
                            ("available_extended_virtual", ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return int(status.available_physical)
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError, IndexError):
        return None


def unit_worker_count() -> int:
    """Workers for independent units: NFL2K5_BUILD_WORKERS, else cores - 1.

    Each spawned worker imports this module and its importers (100-600 MB
    resident while compiling), so available memory also bounds the default.
    """
    configured = os.environ.get("NFL2K5_BUILD_WORKERS", "").strip()
    if configured:
        try:
            return max(1, int(configured))
        except ValueError:
            pass
    cpus = (len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity")
            else (os.cpu_count() or 1))
    workers = min(8, cpus - 1)
    memory = _available_memory()
    if memory is not None:       # 2 GB stay free for the system and the build itself
        workers = min(workers, (memory - 2 * 1024 ** 3) // (640 * 1024 ** 2))
    if os.name == "nt":
        # ProcessPoolExecutor's WaitForMultipleObjects limit on Windows.
        workers = min(workers, 61)
    return max(1, workers)


def _build_p8_unit(order: int, edit: dict[str, Any], project: ProjectFile,
                   input_pins: dict[Path, InputPin], index: Path,
                   temp_root: ownership.OwnedPath,
                   temp_files: list[ownership.OwnedPath]):
    """The serial loop's P8 branch, shared verbatim with the unit workers."""
    png_pin = resolve_asset(project, edit["png"], input_pins)
    png = _copy_edit_input(order, "input", png_pin, temp_root, temp_files)
    try:
        if presentation_adapter.is_presentation_asset(edit["asset_id"]):
            return presentation_adapter.build_unified_presentation_mark_imports(
                index, str(edit["asset_id"]), png
            )
        return p8_texture_adapter.build_unified_p8_texture_imports(
            index, str(edit["asset_id"]), png
        )
    except (p8_texture_adapter.P8TextureWriterError,
            presentation_adapter.PresentationMarkError) as exc:
        raise ProjectError(str(exc)) from exc


def _unit_compile(kind, order, edit, project, input_pins, report_paths, index, inventory,
                  temp_root, temp_files):
    """One independent unit, through exactly the calls the serial loop makes.

    Returns ("ok", built) or ("kept", kept_retail_row); anything else raises.
    """
    if kind == "player_portrait":
        return "ok", build_player_portrait_imports(
            order, edit, project, input_pins, report_paths[kind], index, temp_root, temp_files)
    if kind == P8_TEXTURE_KIND:
        return "ok", _build_p8_unit(order, edit, project, input_pins, index, temp_root, temp_files)
    try:
        with _naming_the_failing_edit(edit):
            return "ok", [build_one_import(order, edit, project, input_pins, report_paths,
                                           index, inventory, temp_root, temp_files, -1, None)]
    except ProjectError as exc:
        if kind == "live_number_nameplate" and isinstance(exc.__cause__, QualityBudgetError):
            kept = kept_retail_record(edit, exc, resolve_asset(project, edit["png"], input_pins),
                                      report_paths[kind])
            if kept is not None:
                return "kept", kept
        raise


_UNIT_MODULE_FILES: dict[str, str | None] = {}


def _loaded_code_files() -> tuple[str, ...]:
    """Repository source files loaded in this process, relative to ROOT.

    A compile can only have executed code from modules that are loaded, so
    these files (plus the native helpers) are the compiler's code version.
    """
    files = set()
    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if not isinstance(path, str):
            continue
        relative = _UNIT_MODULE_FILES.get(path, "")
        if relative == "":
            try:
                relative = Path(path).resolve().relative_to(ROOT).as_posix()
            except (OSError, ValueError):
                relative = None
            _UNIT_MODULE_FILES[path] = relative
        if relative is not None:
            files.add(relative)
    return tuple(sorted(files))


def _unit_worker(task):
    """Worker entry point: top-level and picklable for the spawn start method.

    Returns ("ok"|"kept", value, modules_it_imported, console) or ("error", text, ()).  Errors
    come back as text: the serial loop recompiles that edit itself, so the
    user sees the exact message, kept-retail row and label the serial path
    gives, with no exception pickling involved.
    """
    kind, order, edit, project, pins, report_paths, index, inventory, scratch = task
    import io
    console = io.StringIO()
    loaded_before = frozenset(_loaded_code_files())
    try:
        # An importer's notes (NAMEPLATE_MIP_FALLBACK ...) are handed back and
        # printed by the loop in project order, never interleaved with the
        # NFL2K5_* lines the build service parses.
        with contextlib.redirect_stdout(console), contextlib.redirect_stderr(console), \
                platform_compat.temporary_directory(prefix=".unit-compile-", dir=scratch) as folder:
            root = ownership.track_existing(Path(folder), True)
            files: list[ownership.OwnedPath] = []
            try:
                outcome, value = _unit_compile(kind, order, edit, project, pins, report_paths,
                                               index, inventory, root, files)
            finally:
                ownership.cleanup_owned(files, [])
    except Exception as exc:  # noqa: BLE001 - reported by the serial recompile
        return "error", f"{type(exc).__name__}: {exc}", ()
    # Only what this compile imported for the first time in this worker: a worker lives through many units of many kinds, and
    # what an earlier unit imported says nothing about this one.
    return outcome, value, tuple(sorted(set(_loaded_code_files()) - loaded_before)), console.getvalue()


def _unit_toolchain() -> dict[str, Any]:
    import platform
    import zlib
    # The interpreter by its minor version (a patch release does not change what pure Python computes), and the one native
    # library whose output a compile writes into its previews: zlib. Pillow and numpy are named below.
    toolchain: dict[str, Any] = {
        "python": f"{sys.version_info[0]}.{sys.version_info[1]}", "implementation": sys.implementation.name,
        "platform": sys.platform, "machine": platform.machine(),
        "byteorder": sys.byteorder, "zlib": getattr(zlib, "ZLIB_RUNTIME_VERSION", zlib.ZLIB_VERSION),
        "environment": {name: value for name, value in sorted(os.environ.items())
                        if name.startswith("NFL2K5_") and name not in _UNIT_ENV_NOT_IN_KEY},
    }
    for name in ("PIL", "numpy"):
        try:
            module = __import__(name)
            toolchain[name] = getattr(module, "__version__", "unknown")
        except ImportError:
            toolchain[name] = None
    return toolchain


def _unit_walk_strings(value, change):
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [_unit_walk_strings(item, change) for item in value]
    if isinstance(value, tuple):
        return tuple(_unit_walk_strings(item, change) for item in value)
    if isinstance(value, dict):
        return {(_unit_walk_strings(key, change) if isinstance(key, str) else key):
                _unit_walk_strings(item, change) for key, item in value.items()}
    return value


def unit_assign_order(value, order: int | None, edit: dict[str, Any], kind: str):
    """Give a unit result its real span order, or None to compile serially.

    Only whole names the importers derive from the order (``<order>_name``)
    change.  The receipt the loop will write (the normalized import report),
    the preview names, selector and target must then mention neither the
    placeholder nor the worker's private folder; anything else means this
    result is not known to be identical to a serial compile.
    """
    if order is not None:
        actual = f"{order:05d}_"

        def change(text):
            if text.startswith(_UNIT_PLACEHOLDER_PREFIX):
                return actual + text[len(_UNIT_PLACEHOLDER_PREFIX):]
            return text
        value = _unit_walk_strings(value, change)
    leftovers = []

    def check(text):
        if (order is not None and _UNIT_PLACEHOLDER_TEXT in text) or ".unit-compile-" in text:
            leftovers.append(text)
        return text
    for _, previews, report, selector, target in value:
        normalized = normalized_import_report(report, edit, kind)
        _unit_walk_strings([normalized, [name for name, _ in previews], selector, target], check)
        # The order as a number would be as wrong as the order in a name (b791: the kit layers now compile under the
        # placeholder too, so a report that wrote its order as an integer would otherwise slip through unchanged).
        if order is not None and _unit_has_number([normalized, selector, target], _UNIT_PLACEHOLDER_ORDER):
            leftovers.append(f"the number {_UNIT_PLACEHOLDER_ORDER}")
    return None if leftovers else value


def _unit_has_number(value, number: int) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value == number
    if isinstance(value, (list, tuple)):
        return any(_unit_has_number(item, number) for item in value)
    if isinstance(value, dict):
        return any(_unit_has_number(item, number) for item in value.values())
    return False


class IndependentUnits:
    """Compile independent units ahead of the serial loop, in bounded order.

    ``take(index, span_order)`` returns ("ok", built) or ("kept", row) for the
    next submitted index, or None when the serial loop must compile the edit
    itself (a worker error, a lost worker, or a result that is not provably
    order-independent).  Cache hits are verified before they are returned.
    """

    def __init__(self, project: ProjectFile, input_pins: dict[Path, InputPin],
                 report_paths: dict[str, Path], report_pins: dict[str, InputPin],
                 index_pin, inventory_pin, scratch: Path, workers: int,
                 cache: CompileCache, indices: list[int],
                 edit_order_kinds: Iterable[str] = _UNIT_EDIT_ORDER_KINDS):
        self.project = project
        self.input_pins = input_pins
        self.report_paths = dict(report_paths)
        self.index = index_pin.path
        self.inventory = inventory_pin.path
        self.scratch = scratch
        self.workers = max(1, workers)
        self.cache = cache
        self.edit_order_kinds = frozenset(edit_order_kinds) & _UNIT_EDIT_ORDER_KINDS
        self.hits = self.misses = self.fallbacks = 0
        self._indices = list(indices)
        self._handled = set(self._indices)
        self._next = 0
        self._pending = __import__("collections").deque()
        self._window = self.workers * 4
        self._pool = None
        self._broken = False
        #: Why results were compiled again, what they cost, and how each kind fared (the build log shows them).
        self.reasons: Counter[str] = Counter()
        self.changed_code: Counter[str] = Counter()
        self.unlisted: Counter[str] = Counter()
        self.hits_by_kind: Counter[str] = Counter()
        self.misses_by_kind: Counter[str] = Counter()
        self.bytes_by_kind: Counter[str] = Counter()
        #: False once a canary disagrees: nothing cached is trusted for the rest of this build.
        self.trusted = True
        self.canary_report: dict[str, Any] = {"checked": 0, "mismatched": []}
        self._identities: dict[str, dict | None] = {}
        self._code_index = None
        self._context = {
            "unit_cache": _UNIT_CACHE_VERSION,
            "index": index_pin.sha256, "inventory": inventory_pin.sha256,
            "reports": {kind: pin.sha256 for kind, pin in sorted(report_pins.items())},
            "toolchain": _unit_toolchain(),
        }
        # Spawning costs a second or two per worker; a handful of units (and
        # the bounded regression projects) compile in this process instead.
        if self.workers > 1 and len(self._indices) >= _UNIT_POOL_MINIMUM:
            from concurrent.futures import ProcessPoolExecutor
            import multiprocessing
            self._pool = ProcessPoolExecutor(
                max_workers=min(self.workers, len(self._indices)),
                mp_context=multiprocessing.get_context("spawn"))

    def handles(self, index: int) -> bool:
        return index in self._handled

    # -- keys and code identity ------------------------------------------
    @staticmethod
    def input_fields(kind: str) -> tuple[str, ...]:
        return ("clean_png", "mud_png") if kind in {"torso", "sleeve", "pants"} else ("png",)

    def _edit_pins(self, edit: dict[str, Any]) -> dict[Path, InputPin]:
        pins = {}
        for field_name in self.input_fields(edit["kind"]):
            if edit.get(field_name) is not None:
                pin = resolve_asset(self.project, edit[field_name], self.input_pins)
                pins[pin.path] = pin
        return pins

    def key(self, index: int) -> str:
        """What the result depends on, by content: never a file name or folder (a session folder is new every time a
        project is opened), and only the compatibility report of the edit's own kind (another kind in the project
        must not change this key)."""
        edit = self.project.value["edits"][index]
        kind = edit["kind"]
        inputs = {field_name: (None if edit.get(field_name) is None else
                               resolve_asset(self.project, edit[field_name], self.input_pins).sha256)
                  for field_name in self.input_fields(kind)}
        context = {name: value for name, value in self._context.items() if name != "reports"}
        context["report"] = self._context["reports"].get(kind)
        # No position either: every unit compiles under the placeholder order and gets its real number when it is used, so a
        # result survives a project that gains or loses other edits (the edit indices after the change all move by one).
        return digest(canonical_json({**context, "kind": kind, "edit": stage_cache.edit_shape(edit), "inputs": inputs}))

    def code_identity(self, kind: str) -> dict | None:
        """The source this kind of compile can execute, by digest; None when it cannot be known (nothing is cached)."""
        if kind not in self._identities:
            roots = _UNIT_CODE_ROOTS.get(kind)
            identity = None
            if roots:
                if self._code_index is None:
                    self._code_index = stage_cache.CodeIdentity(ROOT)
                identity = self._code_index.identity(
                    roots, tool=_UNIT_DISPATCH[0] if _UNIT_DISPATCH else None,
                    entry_points=_UNIT_DISPATCH[1] if _UNIT_DISPATCH else (), ignore=_UNIT_DISPATCH_WORDING,
                    leaves=_UNIT_PLUMBING)
            self._identities[kind] = identity
        return self._identities[kind]

    # -- the cache record ------------------------------------------------
    @staticmethod
    def _digests(outcome, value):
        if outcome != "ok":
            return [], []
        return ([digest(item[0]) for item in value],
                [[digest(payload) for _, payload in item[1]] for item in value])

    def _unlisted(self, kind: str, imported: Iterable[str]) -> list[str]:
        """Repository modules this compile imported (for the first time in its worker) that the kind's identity does not list.

        The identity is read from the source, so only an import the source scan cannot see (a name built at run time) can be
        missing from it; when one shows up the result is not remembered. Package ``__init__`` files only re-export.
        """
        identity = self.code_identity(kind) or {}
        return sorted({name for name in imported if not name.endswith("__init__.py")} - set(identity.get("modules", ())))

    def _remember(self, key, outcome, value, kind, imported=()):
        if self.cache.root is None or key is None:
            return
        identity = self.code_identity(kind)
        if identity is None:
            return
        unlisted = self._unlisted(kind, imported)
        if unlisted:
            self.reasons["not remembered: imports its identity does not list"] += 1
            self.unlisted.update(unlisted)
            return
        from mod_editor.core.nfl2k5_compile_cache import _decode, _encode
        spans, previews = self._digests(outcome, value)
        record = {"version": _UNIT_CACHE_VERSION, "kind": kind, "outcome": outcome, "value": value,
                  "code": identity, "spans": spans, "previews": previews}
        # Insertion order is kept (no sort) and the round trip must be exact:
        # a value JSON cannot represent (an int dict key, say) is not cached.
        text = json.dumps(_encode(record), separators=(",", ":"), ensure_ascii=True)
        if _decode(json.loads(text)) != record:
            return
        import zlib
        packed = zlib.compress(text.encode("ascii"), 6)
        self.cache.put(key, {"unit_zlib": packed})
        self.bytes_by_kind[kind] += len(packed)

    def _recall(self, key, kind, *, count=True):
        """The stored (outcome, value), or None: never stored, made by different compiler code, or damaged."""
        if self.cache.root is None or not self.trusted:
            return None
        stored = self.cache.get(key)
        if not count:
            # A look-ahead (the canary) is not a use: the cache's own hit and miss counts stay what the build did.
            if stored is None:
                self.cache.misses -= 1
            else:
                self.cache.hits -= 1
        if stored is None:
            if count:
                self.reasons["no usable earlier result"] += 1
            return None
        from mod_editor.core.nfl2k5_compile_cache import MAX_ENTRY_BYTES, _decode
        import zlib
        why = None
        try:
            inflater = zlib.decompressobj()
            text = inflater.decompress(stored["unit_zlib"], 4 * MAX_ENTRY_BYTES)
            if inflater.unconsumed_tail or not inflater.eof:
                raise ValueError("unit cache record is truncated or oversized")
            record = _decode(json.loads(text))
            outcome, value = record["outcome"], record["value"]
            current = self.code_identity(kind)
            if not (record["version"] == _UNIT_CACHE_VERSION and record["kind"] == kind and outcome in {"ok", "kept"}
                    and (record["spans"], record["previews"]) == self._digests(outcome, value)):
                why = "damaged or from another format"
            elif current is None or record["code"] != current:
                why = "compiler code changed"
                if count:
                    self.changed_code.update(stage_cache.changed_files(record["code"], current))
        except (KeyError, TypeError, ValueError, IndexError, RecursionError, zlib.error):
            why = "damaged or from another format"
        if why is not None:
            # Counted as a miss: the entry is stale or damaged and is replaced.
            if count:
                self.cache.hits -= 1
                self.cache.misses += 1
                self.reasons[why] += 1
            return None
        if count:
            self.bytes_by_kind[kind] += len(stored["unit_zlib"])
        return outcome, value

    # -- a check before any cached result is trusted ---------------------
    def _receipt(self, index: int, outcome, value):
        """What the serial loop writes for a result (names ordered, report normalized): the thing that must not differ."""
        edit = self.project.value["edits"][index]
        if outcome != "ok":
            return outcome, value
        placed = unit_assign_order(value, 0, edit, edit["kind"])
        if placed is None:
            return "unproven", None
        return outcome, [(span, previews, canonical_json(normalized_import_report(report, edit, edit["kind"])),
                          selector, target) for span, previews, report, selector, target in placed]

    def canary(self, per_kind: int | None = None) -> dict[str, Any]:
        """Compile a few cached results again and compare, before any is trusted.

        A key that misses something a compile depends on would serve a stale texture without any error; this is the check that
        shows it. For each kind, up to ``per_kind`` units that have a cached result (taken across the project) are compiled
        again here, and the receipt the build would write from each must equal the cached one byte for byte. One difference and
        nothing cached is used for the rest of this build; the differing entries are replaced by the fresh results.
        A check that cannot run at all (any exception) costs the saved results of this build, never the build: the serial loop
        then compiles everything and raises the real, named error if the project itself is at fault.
        """
        try:
            return self._canary(_UNIT_CANARIES_PER_KIND if per_kind is None else per_kind)
        except Exception as exc:  # noqa: BLE001 - see above
            self.trusted = False
            self.canary_report["error"] = f"{type(exc).__name__}: {exc}"
            self.reasons["the check of saved results could not run"] += 1
            return self.canary_report

    def _canary(self, per_kind: int) -> dict[str, Any]:
        if self.cache.root is None or per_kind <= 0 or not self._indices:
            return self.canary_report
        by_kind: dict[str, list[int]] = {}
        for index in self._indices:
            by_kind.setdefault(self.project.value["edits"][index]["kind"], []).append(index)
        for kind, indices in by_kind.items():
            if self.code_identity(kind) is None:
                continue
            last = len(indices) - 1
            spread = [0, last // 2, last, last // 4, (3 * last) // 4, 1, last - 1, last // 3]
            picks = [indices[n] for n in dict.fromkeys(spread) if 0 <= n <= last]
            checked = 0
            for index in picks[:8]:
                if checked >= per_kind:
                    break
                recalled = self._recall(self.key(index), kind, count=False)
                if recalled is None:
                    continue
                checked += 1
                self.canary_report["checked"] += 1
                answer = _unit_worker(self._task(index))
                if answer[0] == "error":
                    same, fresh = False, None
                else:
                    fresh = (answer[0], answer[1])
                    same = self._receipt(index, *recalled) == self._receipt(index, *fresh)
                if not same:
                    self.trusted = False
                    self.canary_report["mismatched"].append(
                        self.project.value["edits"][index].get("asset_id") or f"{kind} edit {index}")
                    if fresh is not None:
                        self._remember(self.key(index), answer[0], answer[1], kind, answer[2])
        if not self.trusted:
            self.reasons["a cached result differed from a fresh compile"] += 1
        return self.canary_report

    def plain_summary(self) -> list[str]:
        """Plain words for the build log: how much was reused and why the rest was compiled."""
        total = self.hits + self.misses
        lines = []
        if self.hits:
            lines.append(f"Reused {self.hits:,} of {total:,} compiled texture{'' if total == 1 else 's'} from earlier builds")
        if self.misses and (self.hits or self.reasons.get("compiler code changed") or not self.trusted):
            fresh = self.reasons.get("no usable earlier result", 0)
            changed = self.reasons.get("compiler code changed", 0)
            damaged = self.reasons.get("damaged or from another format", 0)
            parts = []
            if fresh:
                parts.append(f"{fresh:,} new or changed artwork")
            if changed:
                said = {"(dispatch)": "the project builder", "(python)": "the Python version", "(unknown)": "an older saved format"}
                files = ", ".join(said.get(name, Path(name).name) for name in list(self.changed_code)[:3])
                parts.append(f"{changed:,} because the studio's encoder changed ({files})")
            if damaged:
                parts.append(f"{damaged:,} saved results were damaged")
            if self.reasons.get("a cached result differed from a fresh compile"):
                parts.append("a saved result differed from a fresh compile, so none were trusted")
            if self.reasons.get("the check of saved results could not run"):
                parts.append("the check of the saved results could not run, so none were used")
            lines.append(f"Compiled {self.misses:,} texture{'' if self.misses == 1 else 's'}: "
                         + "; ".join(parts or ["no saved result"]))
        return lines

    def summary(self) -> dict[str, Any]:
        return {"hits": self.hits, "misses": self.misses, "serial_fallbacks": self.fallbacks,
                "why_compiled": dict(self.reasons), "changed_code": dict(self.changed_code.most_common(12)),
                "unlisted_imports": dict(self.unlisted.most_common(12)),
                "hits_by_kind": dict(self.hits_by_kind), "misses_by_kind": dict(self.misses_by_kind),
                "stored_bytes_by_kind": dict(self.bytes_by_kind), "canary": self.canary_report}

    # -- scheduling ------------------------------------------------------
    def _task(self, index: int):
        edit = self.project.value["edits"][index]
        kind = edit["kind"]
        order = _UNIT_PLACEHOLDER_ORDER
        project = replace(self.project, payload=b"", value={
            "schema": self.project.value["schema"], "purpose": self.project.value["purpose"],
            "edits": [edit]}, equipment_compile_cache=None)
        return (kind, order, edit, project, self._edit_pins(edit), self.report_paths,
                self.index, self.inventory, self.scratch)

    def _launch(self):
        index = self._indices[self._next]
        self._next += 1
        kind = self.project.value["edits"][index]["kind"]
        key = (self.key(index) if self.cache.root is not None and self.code_identity(kind) is not None else None)
        recalled = self._recall(key, kind) if key is not None else None
        if recalled is not None:
            self.hits += 1
            self.hits_by_kind[kind] += 1
            self._pending.append((index, key, None, recalled))
            return
        if key is not None:
            self.misses += 1
            self.misses_by_kind[kind] += 1
        future = None
        if self._pool is not None and not self._broken:
            try:
                future = self._pool.submit(_unit_worker, self._task(index))
            except Exception:  # noqa: BLE001 - a broken pool falls back to serial
                self._broken = True
        self._pending.append((index, key, future, None))

    def _fill(self):
        while self._next < len(self._indices) and len(self._pending) < self._window:
            self._launch()

    def take(self, index: int, span_order: int):
        if not self._pending:
            self._fill()
        require(self._pending and self._pending[0][0] == index,
                f"independent unit consumed out of order at edit {index}")
        _, key, future, recalled = self._pending.popleft()
        self._fill()
        edit = self.project.value["edits"][index]
        if recalled is not None:
            outcome, value = recalled
        else:
            if future is not None:
                try:
                    answer = future.result()
                except Exception:  # noqa: BLE001 - lost worker; compile serially
                    self._broken = True
                    answer = ("error", "", ())
            elif self._pool is None:
                answer = _unit_worker(self._task(index))
            else:
                answer = ("error", "", ())
            if answer[0] == "error":
                self.fallbacks += 1
                return None
            outcome, value, code_files, console = answer
        result = value
        if outcome == "ok":
            # The kit layers and helmets are numbered by their project edit index where the old parallel path ran, every other
            # unit (and every unit on a small machine) by its span order: the number is applied here, never stored.
            result = unit_assign_order(
                value, index if edit["kind"] in self.edit_order_kinds else span_order,
                edit, edit["kind"])
            if result is None:
                self.fallbacks += 1
                return None
        if recalled is None:
            if console:
                sys.stdout.write(console)
                sys.stdout.flush()
            # Only a result the loop can use is remembered, before the span
            # order is applied (a hit gets its own order every time).
            self._remember(key, outcome, value, edit["kind"], code_files)
        return outcome, result

    def close(self):
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)
            self._pool = None
        self._pending.clear()


_EQUIPMENT_WORKER_CACHE = None


def _fit_heartbeat(labels, done, total):
    """Progress while a long fit or refit runs; Cancel stops the build."""
    started = time.monotonic()
    last = [started]
    def beat(note=None):
        now = time.monotonic()
        if note is None and now - last[0] < 2.0:
            return
        last[0] = now
        _item_progress(f'{note or "Still fitting " + labels} ({int(now - started)} s)', done, total)
    return beat


def _equipment_receipt_rows(rows, refits):
    """Fit receipts describe the project's own art, never a Build refit.

    A refitted item keeps its measured "needs refit" row, so the project and
    its captions stay truthful and the next Build refits it the same way.
    """
    refitted = {row['asset_id']: row for row in refits}
    result = []
    for row in rows:
        original = refitted.get(row['asset_id'])
        if original is None:
            result.append(row)
            continue
        reason = original['reason']
        if isinstance(original['budget'], int) and isinstance(original['required'], int):
            reason = (f"Equipment art needs refit: it cannot fit its {original['budget']:,}-byte span "
                      f"({'at least ' if original['required_is_lower_bound'] else ''}"
                      f"{original['required']:,} bytes required). Build refits it on the disc; "
                      "use Refit equipment to keep a refit in the project.")
        result.append(dict(asset_id=original['asset_id'], set_selector=original['set_selector'],
                           fit_status='needs refit', fit_error=reason,
                           budget=original['budget'], required=original['required'],
                           required_is_lower_bound=original['required_is_lower_bound'],
                           attempts=[], suggestion=None))
    return result


def _equipment_fit_worker(arguments):
    """One physical group; the parent alone publishes game data or receipts."""
    index, edits, scratch, done, total = arguments
    writer = uniform_equipment_adapter
    global _EQUIPMENT_WORKER_CACHE
    if _EQUIPMENT_WORKER_CACHE is None:
        _EQUIPMENT_WORKER_CACHE = writer.EquipmentCompileCache()
    cache = _EQUIPMENT_WORKER_CACHE
    cache.used_keys.clear()
    labels = ', '.join(asset_id for asset_id, _ in edits)
    try:
        # Build finishes every search (no clock), then refits only what the
        # complete measurement proves cannot fit, exactly as Refit would.
        with platform_compat.temporary_directory(prefix='.equipment-refit-', dir=scratch) as folder:
            rows, substitutes, refits = writer.auto_refit_group(
                index, [(asset_id, Path(path)) for asset_id, path in edits], Path(folder),
                compile_cache=cache, heartbeat=_fit_heartbeat(labels, done, total))
        records = []
        for key in cache.used_keys:
            compiled = cache.compiled.get(key)
            if compiled is None:
                continue
            record = asdict(compiled)
            record['independent'] = sorted(compiled.independent)
            records.append((key, record))
        return rows, records, substitutes, refits
    except Exception as exc:
        # Custom codec exceptions need more arguments than Exception's pickle
        # protocol supplies. Return text, then name the group in the parent.
        return str(exc), [], {}, []


def _parallel_equipment_fits(groups, project, pins, index, cache, workers, scratch=None):
    """Fit every physical group; return Build refits as (substitutes, refits)."""
    from concurrent.futures import ProcessPoolExecutor
    from collections import deque
    import multiprocessing
    pending = deque()
    completed = 0
    total = sum(len(rows) for rows in groups.values())
    cache.size_for_project(total)
    cache.enable_handoff()
    substitutes: dict[str, bytes] = {}
    refits: dict[tuple[int, int], list[dict[str, Any]]] = {}
    def finish(item):
        nonlocal completed
        group_key, rows, future = item
        labels = ', '.join(row['asset_id'] for row in rows)
        _item_progress('Checking fit: ' + labels, completed, total)
        fits, records, group_substitutes, group_refits = future.result()
        if isinstance(fits, str):
            raise ProjectError(f'Cannot build {labels}: {fits}')
        for key, record in records:
            restored = uniform_equipment_adapter._restore_staged(record, record['rebuilt_span'])
            require(restored is not None, f'Equipment worker returned an invalid fit: {labels}')
            cache.compiled[key] = restored
            cache.preflight_keys.add(key)
        # Advisory metadata only. It is saved with the project by an explicit
        # Save; encoded spans stay in the private compiler cache.
        print('NFL2K5_FIT_RECEIPT ' + json.dumps(_equipment_receipt_rows(fits, group_refits)), flush=True)
        failed = [r for r in fits if r.get('fit_status') != 'fits']
        if failed:
            raise ProjectError('\n'.join(
                f"Equipment / uniform set {r['set_selector']} / {r['asset_id']}: "
                f"needs refit: {r.get('fit_error', 'its fit was not measured')} "
                "Use Refit equipment in Build, or revert this item."
                for r in failed))
        substitutes.update(group_substitutes)
        refits[group_key] = list(group_refits)
        for row in group_refits:
            _item_progress(f"Refitted {row['set_selector']} / {row['name']}: {row['fit_summary']}",
                           completed, total)
        completed += len(rows)
        _item_progress('Fit checked: ' + labels, completed, total)
    if workers == 1:
        # The laptop case avoids spawn, IPC and a fresh cache for every group.
        from concurrent.futures import Future
        for group_key, rows in groups.items():
            edits = [(row['asset_id'], resolve_asset(project, row['png'], pins).path) for row in rows]
            labels = ', '.join(asset_id for asset_id, _ in edits)
            cache.used_keys.clear()
            try:
                with platform_compat.temporary_directory(prefix='.equipment-refit-', dir=scratch) as folder:
                    fits, group_substitutes, group_refits = uniform_equipment_adapter.auto_refit_group(
                        index, edits, Path(folder), compile_cache=cache,
                        heartbeat=_fit_heartbeat(labels, completed, total))
            except uniform_equipment_adapter.EquipmentRefitError as exc:
                raise ProjectError(f'Cannot build {labels}: {exc}') from exc
            cache.preflight_keys.update(cache.used_keys)
            future = Future()
            future.set_result((fits, [], group_substitutes, group_refits))
            finish((group_key, rows, future))
        return substitutes, refits
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        try:
            submitted = 0
            for group_key, rows in groups.items():
                edits = [(row['asset_id'], resolve_asset(project, row['png'], pins).path) for row in rows]
                pending.append((group_key, rows, pool.submit(_equipment_fit_worker,
                    (index, edits, scratch, submitted, total))))
                submitted += len(rows)
                if len(pending) >= workers:
                    finish(pending.popleft())
            while pending:
                finish(pending.popleft())
        finally:
            for _, _, future in pending:
                future.cancel()
    return substitutes, refits


def _item_progress(message, done, total):
    print('NFL2K5_BUILD_ITEM ' + json.dumps(dict(message=message, done=done, total=total)), flush=True)


def compile_dependency_groups(edits: list[dict[str, Any]]) -> dict[int, list[int]]:
    """Index physical TSET/scene compilation units once for the whole build."""
    geometries = {int(re.search(r"\.c(\d{4})\.", row["target"]).group(1))
                  for row in edits if row["kind"] == CRIB_SCENE_GEOMETRY_KIND}
    groups = {}
    independent = {"torso", "sleeve", "pants", "live_helmet", "live_number_nameplate",
                   "team_select", "live_face", "create_team_field_art", P8_TEXTURE_KIND,
                   SCOREBUG_TEXTURE_KIND, CRIB_TEAM_PHOTO_KIND, CRIB_STANDALONE_TEXTURE_KIND,
                   "player_portrait"}
    result = {}
    for index, edit in enumerate(edits):
        kind = edit["kind"]
        if kind == UNIFORM_EQUIPMENT_KIND:
            key = (kind, *str(edit["asset_id"]).split(":")[1:3])
        elif kind in {STADIUM_TEXTURE_KIND, STADIUM_GEOMETRY_KIND}:
            key = ("stadium", str(edit["target"]).rsplit(".texture", 1)[0])
        elif kind in {CRIB_SCENE_TEXTURE_KIND, CRIB_SCENE_GEOMETRY_KIND}:
            chunk = (int(re.search(r"\.c(\d{4})\.", edit["target"]).group(1))
                     if kind == CRIB_SCENE_GEOMETRY_KIND
                     else crib_scene_adapter.TARGETS[edit["selector"]][1])
            key = ("crib", chunk if chunk in geometries else None)
        elif kind in independent:
            result[index] = [index]
            continue
        else:
            continue
        # Every index in a shared unit points to the same ordered list, keeping
        # memory linear even when thousands of edits belong to one scene.
        unit = groups.setdefault(key, [])
        unit.append(index)
        result[index] = unit
    return result


def compile_dependencies(index: int, edits: list[dict[str, Any]], groups=None) -> list[int]:
    """The physical compilation unit. Shared TSET/scene edits invalidate together."""
    return (compile_dependency_groups(edits) if groups is None else groups).get(index, [])


def project_edit_indices(edits):
    """Index original edit labels for written-span verification without N² scans."""
    exact, targets = {}, {}
    for index, row in enumerate(edits):
        exact.setdefault(canonical_json(row), []).append(index)
        target = row.get("asset_id", row.get("selector", row.get("target")))
        if target is not None:
            targets.setdefault(target, []).append(index)
    def indices(recorded):
        found = set(exact.get(canonical_json(recorded), ()))
        for row in recorded.get("edits", []):
            found.update(targets.get(row.get("target"), ()))
        return sorted(found)
    return indices


def _stage_timing_line(loop_seconds: float, spent: dict[str, float]) -> str | None:
    """Where the time of a long compile step went, in plain words (nothing for a step under a minute)."""
    if loop_seconds < 60:
        return None

    def minutes(seconds: float) -> str:
        return f"{seconds / 60:.0f} min" if seconds >= 90 else f"{seconds:.0f} s"
    other = max(0.0, loop_seconds - spent["waiting"] - spent["writing"])
    return (f"Preparing the project took {minutes(loop_seconds)}: {minutes(spent['waiting'])} waiting for the texture compilers "
            f"(or the saved results), {minutes(spent['writing'])} writing {spent['files']:,} small files, "
            f"{minutes(other)} everything else")


def _group_paths(project: ProjectFile, dependencies: list[int]) -> list[str]:
    """The file names of one compile group, in the order its cache key reads them."""
    return [project.value["edits"][n][name] for n in dependencies
            for name in ("png", "clean_png", "mud_png", "recipe") if project.value["edits"][n].get(name) is not None]


def _repathed(cached: Any, new_paths: list[str]):
    """A saved group result with this project's own file names: (built, effective edit, input hashes, kind), or None.

    The saved effective edit names the files of the session that made it, and the receipts name them (a session folder is new
    every time a project is opened). The key proves the group has the same edits and the same bytes, so the n-th file name
    of the saved result stands for the n-th file name of this project. A record that cannot say which names it used, or a
    mapping that would be ambiguous, is not used: the group compiles again.
    """
    if not (isinstance(cached, tuple) and len(cached) == 5 and isinstance(cached[4], list)):
        return None
    built, effective_edit, hashes, kind, old_paths = cached
    if len(old_paths) != len(new_paths):
        return None
    mapping: dict[str, str] = {}
    for old, new in zip(old_paths, new_paths):
        if mapping.setdefault(old, new) != new:
            return None
    return built, _unit_walk_strings(effective_edit, lambda text: mapping.get(text, text)), hashes, kind


def prepare_project(project: ProjectFile, index_pin: ownership.PinnedLargeFile,
                    inventory_pin: ownership.PinnedLargeFile,
                    report_pins: dict[str, InputPin],
                    output_parent: Path, source_fd: int,
                    entries: Mapping[str, common.XdvdfsEntry],
                    source_cache_root: Path | None = None,
                    exact_inventory_path: Path | None = None,
                    containment_inventory_path: Path | None = None,
                    historical_import_reports:
                        Mapping[int, dict[str, Any]] | None = None,
                    parallelism: int | None = None,
                    compile_cache_root: Path | None = None,
                    use_compile_cache: bool = True) \
        -> PreparedProject:
    input_pins = pin_project_inputs(project)
    dependency_groups = compile_dependency_groups(project.value["edits"])
    # The Studio passes one cache beside the private source cache (it outlives sessions, projects and Studio updates, see
    # nfl2k5_stage_cache); a bare command line keeps its cache beside the project file. What this build uses is never evicted.
    cache = CompileCache(None if not use_compile_cache or historical_import_reports is not None
                         or os.environ.get("NFL2K5_DISABLE_COMPILE_CACHE") == "1"
                         else compile_cache_root or project.path.parent / ".nfl2k5-compile-cache",
                         max_bytes=stage_cache.stage_cache_max_bytes(), protect_used=True)
    compiler_hash = hashlib.sha256()
    # Invalidate transitively when any local writer/codec changes, including a
    # newly installed native helper. No manually maintained version can go stale.
    for code in sorted([*ROOT.joinpath("tools").glob("*.py"),
                        *ROOT.joinpath("mod_editor/core").glob("*.py"),
                        *ROOT.joinpath("tools").glob("nfl2k5_equipment_optimal*")]):
        compiler_hash.update(code.name.encode())
        compiler_hash.update(code.read_bytes())
    cache_context = {"compiler": compiler_hash.hexdigest(),
                     "index": index_pin.sha256, "inventory": inventory_pin.sha256}
    report_digests = {kind: pin.sha256 for kind, pin in report_pins.items()}
    def key_for(order, dependencies):
        # Raw hashes also bind import-receipt provenance. Pixel hashes
        # explicitly include alpha and dimensions; metadata never hides
        # an edited pixel. A re-encoded PNG may miss but cannot hit stale art.
        # Inputs are keyed by their place in the group and the field, never by
        # file name or folder: a session folder is new every time a project is opened.
        inputs = {}
        for position, number in enumerate(dependencies):
            for name in ("png", "clean_png", "mud_png", "recipe"):
                path = project.value["edits"][number].get(name)
                if path is not None:
                    pin = resolve_asset(project, path, input_pins)
                    row = {"sha256": pin.sha256}
                    if name != "recipe":
                        from PIL import Image
                        import io
                        # A payload PIL cannot decode keeps its raw hash only; the
                        # compile step still refuses it with the project's own
                        # error (digit=N ...), so a corrupt file never hits a
                        # cached compile and never hides behind a PIL exception.
                        try:
                            with Image.open(io.BytesIO(pin.payload)) as image:
                                row["pixels"] = digest(
                                    struct.pack("<II", *image.size) + image.convert("RGBA").tobytes())
                        except Exception:  # noqa: BLE001 - decode failures are reported downstream
                            row["pixels"] = None
                    inputs[f"{position}:{name}"] = row
        # Only the compatibility reports of the kinds being compiled: another kind in the project must not change this key.
        reports = {kind: report_digests[kind] for kind in sorted({project.value["edits"][n]["kind"] for n in dependencies})
                   if kind in report_digests}
        return digest(canonical_json({**cache_context, "reports": reports, "order": order,
            "edits": [stage_cache.edit_shape(project.value["edits"][n]) for n in dependencies], "inputs": inputs}))
    cached_handled = set()
    temporary = Path(platform_compat.temporary_folder(
        prefix=".nfl2k5-visual-mod-", dir=output_parent)).resolve(strict=True)
    temp_root = ownership.track_existing(temporary, True)
    temp_files: list[ownership.OwnedPath] = []
    report_paths: dict[str, Path] = {}
    units = None
    try:
        for number, (kind, pin) in enumerate(sorted(report_pins.items())):
            path = temporary / f"report_{number:02d}_{kind}.json"
            temp_files.append(exclusive_payload(path, pin.payload, temp_root))
            report_paths[kind] = path

        roster_outer_indices = {
            int(edit["resource_outer_index"])
            for edit in project.value["edits"]
            if edit["kind"] in ROSTER_REPORT_FREE_KINDS
        }
        roster_views = (
            load_roster_resources(
                index_pin.path, inventory_pin.path, roster_outer_indices)
            if roster_outer_indices else {}
        )
        universal_edits = [
            edit for edit in project.value["edits"]
            if edit["kind"] == UNIVERSAL_FIXED_TEXT_KIND
        ]
        safe_catalog = (
            safe_text_adapter.SafeTextCatalog.from_paths(
                index_pin.path, inventory_pin.path
            )
            if universal_edits else None
        )
        safe_replacements = {
            replacement.selector: replacement
            for replacement in (
                safe_catalog.resolve_edits(universal_edits)
                if safe_catalog is not None else ()
            )
        }
        require(
            len(safe_replacements) == len(universal_edits),
            "universal text resolver changed the logical edit count",
        )
        safe_pack_hashes: dict[str, str] = {}
        audio_edits = [
            edit for edit in project.value["edits"]
            if edit["kind"] in AUDIO_KINDS
        ]
        audio_origin = (
            load_audio_origin_context(
                index_pin,
                inventory_pin,
                report_paths[AUDO_AUDIO_KIND],
                source_cache_root,
                exact_inventory_path,
                containment_inventory_path,
            )
            if audio_edits else None
        )
        audo_edits = [
            edit for edit in project.value["edits"]
            if edit["kind"] == AUDO_AUDIO_KIND
        ]
        audo_slots = (
            {
                slot.asset_id: slot
                for slot in fixed_audo_adapter.load_editable_slots(
                    report_paths[AUDO_AUDIO_KIND]
                )
            }
            if audo_edits else {}
        )
        require(
            all(edit["asset_id"] in audo_slots for edit in audo_edits),
            "standalone-audio project selects an unknown physical asset slot",
        )
        ausb_slots_by_edit: dict[int, Any] = {}
        deduplicated_ausb_edits: set[int] = set()
        if any(edit["kind"] == AUSB_AUDIO_KIND for edit in audio_edits):
            assert audio_origin is not None
            ausb_slots_by_edit, deduplicated_ausb_edits = \
                resolve_ausb_project_edits(project, input_pins, audio_origin)
        prepared: list[PreparedEdit] = []
        kept_retail: list[dict[str, Any]] = []
        selectors: set[tuple[str, str]] = set()
        play_route_groups: dict[str, list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] == PLAY_ROUTE_KIND:
                play_route_groups.setdefault(str(row["asset_id"]), []).append(row)
        handled_play_route_books: set[str] = set()
        formation_create_groups: dict[str, list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] == FORMATION_CREATE_KIND:
                formation_create_groups.setdefault(str(row["asset_id"]), []).append(row)
        play_create_groups: dict[str, list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] == PLAY_CREATE_KIND:
                play_create_groups.setdefault(str(row["asset_id"]), []).append(row)
        link_groups: dict[str, list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] == FORMATION_LINK_KIND:
                link_groups.setdefault(str(row["asset_id"]), []).append(row)
        handled_formation_play_books: set[str] = set()
        crib_scene_edits = [
            row for row in project.value["edits"]
            if row["kind"] == CRIB_SCENE_TEXTURE_KIND
        ]
        crib_geometry_edits = {
            str(row["target"]): row for row in project.value["edits"]
            if row["kind"] == CRIB_SCENE_GEOMETRY_KIND
        }
        geometry_scene_by_chunk = {
            int(re.search(r"\.c(\d{4})\.", scene_id, re.ASCII).group(1)): scene_id
            for scene_id in crib_geometry_edits
        }
        crib_textures_by_geometry_scene: dict[str, list[dict[str, Any]]] = {
            scene_id: [] for scene_id in crib_geometry_edits
        }
        pure_crib_scene_edits: list[dict[str, Any]] = []
        for row in crib_scene_edits:
            chunk = crib_scene_adapter.TARGETS[str(row["selector"])][1]
            geometry_scene = geometry_scene_by_chunk.get(chunk)
            if geometry_scene is None:
                pure_crib_scene_edits.append(row)
            else:
                crib_textures_by_geometry_scene[geometry_scene].append(row)
        handled_pure_crib_scenes = False
        handled_crib_geometry_scenes: set[str] = set()
        stadium_groups: dict[str, list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] != STADIUM_TEXTURE_KIND:
                continue
            scene_key = str(row["target"]).rsplit(".texture", 1)[0]
            stadium_groups.setdefault(scene_key, []).append(row)
        stadium_geometry_edit = next((
            row for row in project.value["edits"]
            if row["kind"] == STADIUM_GEOMETRY_KIND
        ), None)
        handled_stadium_scenes: set[str] = set()
        equipment_groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for row in project.value["edits"]:
            if row["kind"] != UNIFORM_EQUIPMENT_KIND:
                continue
            parts = str(row["asset_id"]).split(":", 4)
            equipment_groups.setdefault(
                (int(parts[1]), int(parts[2])), []
            ).append(row)
        handled_equipment_groups: set[tuple[int, int]] = set()
        equipment_pack_hashes: dict[str, str] = {}
        # A global shoe/glove/pad variant is staged in every uniform package the
        # game can sample it from; identical retail spans compile once per build.
        equipment_compile_cache = project.equipment_compile_cache or uniform_equipment_adapter.EquipmentCompileCache(
            project_items=sum(len(rows) for rows in equipment_groups.values()))
        ausb_pack_hashes: dict[str, str] = {}
        unif_color_pack_hashes: dict[str, str] = {}
        workers = _encode_worker_count() if parallelism is None else max(1, parallelism)
        unit_workers = unit_worker_count() if parallelism is None else max(1, parallelism)
        # Build refits (exactly what Refit equipment would stage) replace only
        # the compiled input; project art and its pins are never changed.
        equipment_substitutes: dict[str, bytes] = {}
        equipment_refits: dict[tuple[int, int], list[dict[str, Any]]] = {}
        if len(equipment_groups) >= 2 and historical_import_reports is None:
            equipment_substitutes, equipment_refits = _parallel_equipment_fits(
                equipment_groups, project, input_pins, index_pin.path,
                equipment_compile_cache, workers, output_parent)
        if historical_import_reports is None:
            # A historical (verify) reconstruction keeps the serial loop.
            # Kit layers and team cards keep the receipt order they always
            # had: their project edit index where the previous parallel path
            # ran (several encode workers, four or more such edits), else the
            # span order like every other unit.
            legacy = [n for n, row in enumerate(project.value["edits"])
                      if row["kind"] in _UNIT_EDIT_ORDER_KINDS]
            units = IndependentUnits(
                project, input_pins, report_paths, report_pins, index_pin, inventory_pin,
                output_parent, unit_workers, cache,
                [n for n, row in enumerate(project.value["edits"]) if row["kind"] in UNIT_KINDS],
                _UNIT_EDIT_ORDER_KINDS if workers > 1 and len(legacy) >= 4 else ())
            # Before any cached result is used, a few are compiled again and compared (see IndependentUnits.canary).
            canary = units.canary()
            if canary["mismatched"]:
                _item_progress("A saved result differed from a fresh compile (" + ", ".join(canary["mismatched"][:3])
                               + "); every texture of this build is compiled again", 0, len(project.value["edits"]))
            elif canary.get("error"):
                _item_progress("The check of the saved results could not run (" + canary["error"]
                               + "); every texture of this build is compiled again", 0, len(project.value["edits"]))
        model_edits = [e for e in project.value["edits"] if e["kind"] == model_project.KIND]
        # Where the time of this step goes, for the build log: waiting for the compilers (the cache and the workers), writing the
        # small files of each edit (the span, its receipt, its previews; each one flushed to disk), or everything else.
        spent = {"waiting": 0.0, "writing": 0.0, "files": 0}
        loop_started = time.monotonic()

        def staged_file(path: Path, payload: bytes):
            started = time.monotonic()
            owned = exclusive_payload(path, payload, temp_root)
            spent["writing"] += time.monotonic() - started
            spent["files"] += 1
            return owned

        for edit_index, edit in enumerate(project.value["edits"]):
            _item_progress('Preparing ' + project_edit_label(edit, edit_index), edit_index, len(project.value['edits']))
            if edit_index in cached_handled:
                continue
            if (edit["kind"] == CRIB_SCENE_TEXTURE_KIND
                    and crib_scene_adapter.TARGETS[str(edit["selector"])][1] in geometry_scene_by_chunk):
                # The geometry row owns this unit and composes all its textures.
                continue
            with _naming_project_edits(project, compile_dependencies(edit_index, project.value["edits"], dependency_groups) or [edit_index]):
                kind = edit["kind"]
                if kind == model_project.KIND:
                    continue
                if edit_index in deduplicated_ausb_edits:
                    continue
                effective_edit = edit
                effective_input_hashes: dict[str, str | None] | None = None
                dependencies = compile_dependencies(edit_index, project.value["edits"], dependency_groups)
                cache_key = None
                cached = None
                if dependencies and cache.root is not None and not (units is not None and units.handles(edit_index)):
                    cache_key = key_for(edit_index, dependencies)
                    # A canary that disagreed means the saved results of this build are not to be trusted at all.
                    cached = cache.get(cache_key) if units is None or units.trusted else None
                if isinstance(cached, dict) and set(cached) == {"kept_retail"}:
                    kept_retail.append(cached["kept_retail"])
                    cached_handled.update(dependencies)
                    continue
                if cached is not None:
                    cached = _repathed(cached, _group_paths(project, dependencies))
                if cached is not None:
                    built, effective_edit, effective_input_hashes, kind = cached
                else:
                    # An independent unit compiled ahead by a worker (or from
                    # the verified cache); None compiles it right here instead.
                    unit = None
                    if units is not None and units.handles(edit_index):
                        waiting_since = time.monotonic()
                        unit = units.take(edit_index, len(prepared))
                        spent["waiting"] += time.monotonic() - waiting_since
                    if unit is not None and unit[0] == "kept":
                        kept_retail.append(unit[1])
                        continue
                    if unit is not None:
                        built = unit[1]
                    elif kind == CRIB_SCENE_TEXTURE_KIND:
                        selector_text = str(edit["selector"])
                        edit_chunk = crib_scene_adapter.TARGETS[selector_text][1]
                        if edit_chunk in geometry_scene_by_chunk:
                            continue
                        if handled_pure_crib_scenes:
                            continue
                        handled_pure_crib_scenes = True
                        staged_crib: list[tuple[str, Path]] = []
                        for crib_index, row in enumerate(pure_crib_scene_edits):
                            pin = resolve_asset(project, row["png"], input_pins)
                            staged = _copy_edit_input(
                                len(prepared), f"crib_scene_{crib_index:03d}", pin,
                                temp_root, temp_files,
                            )
                            staged_crib.append((str(row["selector"]), staged))
                        try:
                            built = crib_scene_adapter.build_unified_crib_scene_texture_imports(
                                index_pin.path, inventory_pin.path, staged_crib
                            )
                        except crib_scene_adapter.CribSceneTextureWriterError as exc:
                            raise ProjectError(str(exc).replace("Stadium", "Crib")) from exc
                        effective_edit = {
                            "kind": CRIB_SCENE_TEXTURE_KIND,
                            "edits": [
                                {"target": row["selector"], "png": row["png"]}
                                for row in pure_crib_scene_edits
                            ],
                        }
                        effective_input_hashes = {
                            str(row["selector"]): resolve_asset(
                                project, str(row["png"]), input_pins
                            ).sha256
                            for row in pure_crib_scene_edits
                        }
                    elif kind == CRIB_SCENE_GEOMETRY_KIND:
                        scene_id = str(edit["target"])
                        if scene_id in handled_crib_geometry_scenes:
                            continue
                        handled_crib_geometry_scenes.add(scene_id)
                        recipe_pin = resolve_asset(project, edit["recipe"], input_pins)
                        staged_recipe = _copy_edit_input(
                            len(prepared), "crib_geometry", recipe_pin,
                            temp_root, temp_files,
                        )
                        scene_edits = crib_textures_by_geometry_scene.get(scene_id, [])
                        staged_textures: list[tuple[str, Path]] = []
                        for texture_index, row in enumerate(scene_edits):
                            png_pin = resolve_asset(project, row["png"], input_pins)
                            staged_png = _copy_edit_input(
                                len(prepared), f"crib_geometry_texture_{texture_index:03d}",
                                png_pin, temp_root, temp_files,
                            )
                            staged_textures.append((str(row["selector"]), staged_png))
                        try:
                            built = [crib_geometry_adapter.build_unified_crib_geometry_import(
                                index_pin.path, inventory_pin.path, staged_recipe,
                                staged_textures,
                            )]
                        except crib_geometry_adapter.CribGeometryWriterError as exc:
                            raise ProjectError(str(exc).replace("Stadium", "Crib")) from exc
                        effective_edit = {
                            "kind": CRIB_SCENE_GEOMETRY_KIND,
                            "target": scene_id,
                            "recipe": edit["recipe"],
                            "edits": [
                                {"target": row["selector"], "png": row["png"]}
                                for row in scene_edits
                            ],
                        }
                        effective_input_hashes = {
                            "recipe": recipe_pin.sha256,
                            **{
                                str(row["selector"]): resolve_asset(
                                    project, str(row["png"]), input_pins
                                ).sha256
                                for row in scene_edits
                            },
                        }
                    elif kind == PLAY_ROUTE_KIND:
                        asset_id = str(edit["asset_id"])
                        if asset_id in handled_play_route_books:
                            continue
                        handled_play_route_books.add(asset_id)
                        rows = play_route_groups[asset_id]
                        requests = [
                            play_route_adapter.PlayRouteCloneRequest(
                                asset_id,
                                int(row["target_play_index"]),
                                int(row["target_slot_index"]),
                                int(row["donor_play_index"]),
                                int(row["donor_slot_index"]),
                            )
                            for row in rows
                        ]
                        built = [play_route_adapter.build_unified_play_route_import(
                            index_pin.path, inventory_pin.path, asset_id, requests
                        )]
                        effective_edit = {
                            "kind": PLAY_ROUTE_KIND,
                            "asset_id": asset_id,
                            "edits": [
                                {
                                    key: row[key] for key in (
                                        "target_play_index", "target_slot_index",
                                        "donor_play_index", "donor_slot_index",
                                    )
                                }
                                for row in rows
                            ],
                        }
                        effective_input_hashes = {}
                    elif kind in (FORMATION_CREATE_KIND, PLAY_CREATE_KIND, FORMATION_LINK_KIND):
                        asset_id = str(edit["asset_id"])
                        if asset_id in handled_formation_play_books:
                            continue
                        handled_formation_play_books.add(asset_id)
                        f_rows = formation_create_groups.get(asset_id, [])
                        p_rows = play_create_groups.get(asset_id, [])
                        l_rows = link_groups.get(asset_id, [])
                        try:
                            built = [formation_play_adapter.build_unified_formation_play_import(
                                index_pin.path, inventory_pin.path, asset_id, f_rows, p_rows,
                                l_rows,
                            )]
                        except formation_play_adapter.ValidationError as exc:
                            raise ProjectError(str(exc)) from exc
                        effective_edit = {
                            "kind": "formation_play_create",
                            "asset_id": asset_id,
                            "formation_donors": [int(r["donor_formation_index"]) for r in f_rows],
                            "play_donors": [int(r["donor_play_index"]) for r in p_rows],
                            "links": [
                                [int(r["formation_index"]), int(r["play_index"])]
                                for r in l_rows
                            ],
                        }
                        effective_input_hashes = {}
                    elif kind == UNIF_COLOR_KIND:
                        try:
                            built = unif_color_adapter.build_unif_color_imports(
                                edit,
                                index_path=index_pin.path,
                                source_fd=source_fd,
                                entries=dict(entries),
                                pack_hashes=unif_color_pack_hashes,
                            )
                        except unif_color_adapter.UnifColorWriterError as exc:
                            raise ProjectError(str(exc)) from exc
                    elif kind == "team_identity":
                        built = build_team_identity_imports(edit, report_paths[kind])
                    elif kind == "player_roster":
                        built = build_player_roster_imports(edit, report_paths[kind])
                    elif kind == ROSTER_TEAM_PROVIDER_KIND:
                        built = build_roster_team_text_imports(
                            edit, roster_views[int(edit["resource_outer_index"])])
                    elif kind == ROSTER_PLAYER_PROVIDER_KIND:
                        built = build_roster_player_text_imports(
                            edit, roster_views[int(edit["resource_outer_index"])])
                    elif kind == UNIVERSAL_FIXED_TEXT_KIND:
                        assert safe_catalog is not None
                        built = [build_universal_fixed_text_import(
                            edit,
                            safe_catalog,
                            safe_replacements[str(edit["selector"])],
                            entries,
                            safe_pack_hashes,
                        )]
                    elif kind == "player_portrait":
                        built = build_player_portrait_imports(
                            len(prepared), edit, project, input_pins, report_paths[kind],
                            index_pin.path, temp_root, temp_files)
                    elif kind == MENU_BACK_AUDIO_KIND:
                        assert audio_origin is not None
                        built = [build_menu_back_audio_import(
                            edit, project, input_pins, audio_origin
                        )]
                    elif kind == AUDO_AUDIO_KIND:
                        assert audio_origin is not None
                        built = [build_audo_audio_import(
                            edit,
                            project,
                            input_pins,
                            audo_slots[edit["asset_id"]],
                            audio_origin,
                        )]
                    elif kind == AUSB_AUDIO_KIND:
                        assert audio_origin is not None
                        built = build_ausb_audio_imports(
                            edit,
                            project,
                            input_pins,
                            ausb_slots_by_edit[edit_index],
                            audio_origin,
                            entries,
                            source_fd,
                            ausb_pack_hashes,
                        )
                    elif kind == STADIUM_TEXTURE_KIND:
                        scene_key = str(edit["target"]).rsplit(".texture", 1)[0]
                        if scene_key in handled_stadium_scenes:
                            continue
                        handled_stadium_scenes.add(scene_key)
                        scene_edits = stadium_groups[scene_key]
                        if (
                            scene_key == STADIUM_GEOMETRY_TARGET
                            and stadium_geometry_edit is not None
                        ):
                            built = [build_stadium_geometry_import(
                                len(prepared),
                                stadium_geometry_edit,
                                scene_edits,
                                project,
                                input_pins,
                                index_pin.path,
                                inventory_pin.path,
                                temp_root,
                                temp_files,
                            )]
                            kind = STADIUM_GEOMETRY_KIND
                            effective_edit = {
                                "kind": STADIUM_GEOMETRY_KIND,
                                "target": STADIUM_GEOMETRY_TARGET,
                                "recipe": stadium_geometry_edit["recipe"],
                                "edits": [
                                    {"target": row["target"], "png": row["png"]}
                                    for row in scene_edits
                                ],
                            }
                            effective_input_hashes = {
                                "recipe": resolve_asset(
                                    project,
                                    str(stadium_geometry_edit["recipe"]),
                                    input_pins,
                                ).sha256,
                                **{
                                    str(row["target"]): resolve_asset(
                                        project, str(row["png"]), input_pins
                                    ).sha256
                                    for row in scene_edits
                                },
                            }
                        else:
                            built = [build_stadium_scene_import(
                                len(prepared),
                                scene_edits,
                                project,
                                input_pins,
                                index_pin.path,
                                inventory_pin.path,
                                temp_root,
                                temp_files,
                            )]
                            effective_edit = {
                                "kind": STADIUM_TEXTURE_KIND,
                                "scene": scene_key,
                                "edits": [
                                    {"target": row["target"], "png": row["png"]}
                                    for row in scene_edits
                                ],
                            }
                            effective_input_hashes = {
                                str(row["target"]): resolve_asset(
                                    project, str(row["png"]), input_pins
                                ).sha256
                                for row in scene_edits
                            }
                    elif kind == STADIUM_GEOMETRY_KIND:
                        scene_key = STADIUM_GEOMETRY_TARGET
                        if scene_key in handled_stadium_scenes:
                            continue
                        handled_stadium_scenes.add(scene_key)
                        scene_edits = stadium_groups.get(scene_key, [])
                        built = [build_stadium_geometry_import(
                            len(prepared),
                            edit,
                            scene_edits,
                            project,
                            input_pins,
                            index_pin.path,
                            inventory_pin.path,
                            temp_root,
                            temp_files,
                        )]
                        effective_edit = {
                            "kind": STADIUM_GEOMETRY_KIND,
                            "target": STADIUM_GEOMETRY_TARGET,
                            "recipe": edit["recipe"],
                            "edits": [
                                {"target": row["target"], "png": row["png"]}
                                for row in scene_edits
                            ],
                        }
                        effective_input_hashes = {
                            "recipe": resolve_asset(
                                project, str(edit["recipe"]), input_pins
                            ).sha256,
                            **{
                                str(row["target"]): resolve_asset(
                                    project, str(row["png"]), input_pins
                                ).sha256
                                for row in scene_edits
                            },
                        }
                    elif kind == P8_TEXTURE_KIND:
                        built = _build_p8_unit(len(prepared), edit, project, input_pins,
                                               index_pin.path, temp_root, temp_files)
                    elif kind == CRIB_STANDALONE_TEXTURE_KIND:
                        built = build_crib_standalone_texture_imports(
                            len(prepared), edit, project, input_pins,
                            index_pin.path, temp_root, temp_files,
                        )
                    elif kind == UNIFORM_EQUIPMENT_KIND:
                        parts = str(edit["asset_id"]).split(":", 4)
                        group_key = (int(parts[1]), int(parts[2]))
                        if group_key in handled_equipment_groups:
                            continue
                        handled_equipment_groups.add(group_key)
                        equipment_edits = equipment_groups[group_key]
                        group_labels = ', '.join(str(row["asset_id"]) for row in equipment_edits)
                        group_heartbeat = _fit_heartbeat(group_labels, edit_index, len(project.value["edits"]))
                        group_refits = equipment_refits.get(group_key, [])
                        staged_equipment: list[tuple[str, Path]] = []

                        def stage_equipment(substitutes):
                            # Project art is copied once; a Build refit is its
                            # own file beside it, never a rewrite of that copy.
                            first = not staged_equipment
                            for equipment_index, row in enumerate(equipment_edits):
                                asset_id = str(row["asset_id"])
                                substitute = substitutes.get(asset_id)
                                if substitute is not None:
                                    staged = temp_root.path / (
                                        f"{len(prepared):05d}_equipment_{equipment_index:04d}_refit.png")
                                    if not staged.exists():
                                        temp_files.append(exclusive_payload(staged, substitute, temp_root))
                                elif first:
                                    staged = _copy_edit_input(
                                        len(prepared),
                                        f"equipment_{equipment_index:04d}",
                                        resolve_asset(project, row["png"], input_pins),
                                        temp_root,
                                        temp_files,
                                    )
                                else:
                                    continue
                                if first:
                                    staged_equipment.append((asset_id, staged))
                                else:
                                    staged_equipment[equipment_index] = (asset_id, staged)

                        def compile_equipment():
                            # No size suggestion: Build refits instead, and a
                            # suggestion never changes whether the group fits.
                            with uncapped_optimal_fit(group_heartbeat):
                                return (uniform_equipment_adapter
                                        .build_unified_uniform_equipment_imports(
                                            index_pin.path,
                                            staged_equipment,
                                            pack_hashes=equipment_pack_hashes,
                                            compile_cache=equipment_compile_cache,
                                            suggest_fit=False,
                                        ))
                        stage_equipment(equipment_substitutes)
                        try:
                            try:
                                equipment_built = compile_equipment()
                            except uniform_equipment_adapter.EquipmentRefitError:
                                if group_key in equipment_refits:
                                    raise
                                # Not measured by the parallel pass (a single
                                # group): finish the fit and refit here.
                                with platform_compat.temporary_directory(prefix='.equipment-refit-',
                                                                 dir=output_parent) as folder:
                                    fits, substitutes, group_refits = uniform_equipment_adapter.auto_refit_group(
                                        index_pin.path, list(staged_equipment), Path(folder),
                                        compile_cache=equipment_compile_cache, heartbeat=group_heartbeat)
                                print('NFL2K5_FIT_RECEIPT ' + json.dumps(
                                    _equipment_receipt_rows(fits, group_refits)), flush=True)
                                for refit in group_refits:
                                    _item_progress(f"Refitted {refit['set_selector']} / {refit['name']}: "
                                                   f"{refit['fit_summary']}", edit_index, len(project.value["edits"]))
                                stage_equipment(substitutes)
                                equipment_built = compile_equipment()
                        except uniform_equipment_adapter.EquipmentRefitError as exc:
                            raise ProjectError(f"Cannot build {group_labels}: {exc}") from exc
                        except uniform_equipment_adapter.UniformEquipmentWriterError as exc:
                            raise ProjectError(str(exc)) from exc
                        if group_refits:
                            # Hash-bound with the import report, so the final
                            # dialog lists every item Build refitted.
                            equipment_built[2]["auto_refit"] = [dict(row) for row in group_refits]
                        built = [equipment_built]
                        effective_edit = {
                            "kind": UNIFORM_EQUIPMENT_KIND,
                            "tset": (
                                f"uniform-equipment-tset:{group_key[0]}:{group_key[1]}"
                            ),
                            "edits": [
                                {"target": row["asset_id"], "png": row["png"]}
                                for row in equipment_edits
                            ],
                        }
                        effective_input_hashes = {
                            str(row["asset_id"]): resolve_asset(
                                project, str(row["png"]), input_pins
                            ).sha256
                            for row in equipment_edits
                        }
                    else:
                        historical_import = (
                            historical_import_reports.get(len(prepared))
                            if historical_import_reports is not None and not model_edits else None
                        )
                        # Whatever an importer refuses, the user has to be told which
                        # of their edits it was. A build carrying dozens of them once
                        # reported only "VC-LZ stream needs more than the 34416-byte
                        # bound", which names no team, no slot, and no image.
                        staged_before = len(temp_files)
                        try:
                            # A unit kind keeps its unit order when it falls
                            # back here, so its receipt names cannot change.
                            order_number = (edit_index if units is not None
                                            and kind in units.edit_order_kinds else len(prepared))
                            with _naming_the_failing_edit(edit):
                                built = [build_one_import(
                                    order_number, edit, project, input_pins, report_paths,
                                    index_pin.path, inventory_pin.path, temp_root, temp_files,
                                    source_fd, historical_import)]
                        except ProjectError as exc:
                            # A digit whose art cannot fit its slot at the quality
                            # floor must never refuse the whole disc (beta-63.1,
                            # Coach Edwards: "Digit artwork cannot fit its 896-byte
                            # texture slot"). Keep retail for that ONE slot -- no span
                            # is written -- and carry the reason into the receipt.
                            kept = None
                            if (kind == "live_number_nameplate"
                                    and isinstance(exc.__cause__, QualityBudgetError)):
                                kept = kept_retail_record(
                                    edit, exc,
                                    resolve_asset(project, edit["png"], input_pins),
                                    report_paths[kind])
                            if kept is None:
                                raise
                            # Release the attempt's private input copy so the next
                            # span reuses this order number; spans stay contiguous.
                            leftovers = ownership.cleanup_owned(temp_files[staged_before:], [])
                            require(not leftovers,
                                    f"kept-retail input copy could not be released: {leftovers}")
                            del temp_files[staged_before:]
                            kept_retail.append(kept)
                            if cache_key is not None:
                                cache.put(cache_key, {"kept_retail": kept})
                            continue
                    if cache_key is not None:
                        cache.put(cache_key, (built, effective_edit, effective_input_hashes, kind,
                                              _group_paths(project, dependencies)))
                if dependencies:
                    cached_handled.update(dependencies)
                for replacement, previews, report, selector, target in built:
                    if kind == UNIFORM_EQUIPMENT_KIND:
                        print('NFL2K5_FIT_RECEIPT ' + json.dumps(_equipment_receipt_rows([
                            dict(row, fit_status='fits',
                                 encoded_bytes=report['bounded_palette_fit']['selected_encoded_bytes'])
                            for row in report['edits']], report.get('auto_refit', []))), flush=True)
                    order = len(prepared)
                    key = (kind, selector)
                    require(key not in selectors,
                            f"project repeats target {kind}:{selector}")
                    selectors.add(key)
                    (pack_path, pack_sector, pack_size, pack_sha, pack_offset,
                     absolute, retail_sha) = target_proof(kind, target)
                    if kind != UNIFORM_EQUIPMENT_KIND:
                        paths = [str(path.resolve()) for path in project_asset_paths(
                            replace(project, value={**project.value,
                                'edits': [project.value['edits'][n] for n in dependencies or [edit_index]]}))]
                        print('NFL2K5_ART_FIT ' + json.dumps(dict(paths=paths, targets=[dict(
                            pack=pack_path.rsplit('/', 1)[-1], offset=pack_offset,
                            size=len(replacement), sha256=retail_sha)])), flush=True)
                    # Bound to retail bytes before any XISO copy.
                    runs: list[list[int]] = []
                    span_path = temporary / f"{order:05d}_replacement.bin"
                    temp_files.append(staged_file(span_path, replacement))
                    normalized = normalized_import_report(report, effective_edit, kind)
                    if historical_import_reports is not None and not model_edits:
                        historical_import = historical_import_reports.get(order)
                        require(historical_import is not None,
                                f"historical import receipt missing for span {order}")
                        normalized = replay_historical_import_report(
                            normalized, historical_import, kind
                        )
                    import_payload = canonical_json(normalized)
                    import_path = temporary / f"{order:05d}_import.json"
                    temp_files.append(staged_file(import_path, import_payload))
                    preview_records: list[tuple[str, Path, int, str]] = []
                    for preview_order, (name, payload) in enumerate(previews):
                        final_name = (f"{order:05d}_{safe_name(selector)}_"
                                      f"{preview_order:02d}_{safe_name(name)}")
                        preview_path = temporary / final_name
                        temp_files.append(staged_file(preview_path, payload))
                        preview_records.append(
                            (final_name, preview_path, len(payload), digest(payload)))
                    input_hashes: dict[str, str | None] = (
                        dict(effective_input_hashes)
                        if effective_input_hashes is not None else {}
                    )
                    if effective_input_hashes is None:
                        if kind in {"torso", "sleeve", "pants"}:
                            input_fields = ("clean_png", "mud_png")
                        elif kind in {"team_identity", "player_roster"} \
                                | ROSTER_REPORT_FREE_KINDS \
                                | {UNIVERSAL_FIXED_TEXT_KIND, UNIF_COLOR_KIND}:
                            # A colour edit carries no file input to hash.
                            input_fields = ()
                        elif kind in AUDIO_KINDS:
                            input_fields = ("wav",)
                        else:
                            input_fields = ("png",)
                        for field in input_fields:
                            value = edit[field]
                            input_hashes[field] = (None if value is None else
                                resolve_asset(project, value, input_pins).sha256)
                    prepared.append(PreparedEdit(
                        order, kind, selector, effective_edit, input_hashes, target,
                        pack_path, pack_sector, pack_size, pack_sha, pack_offset,
                        absolute, retail_sha, span_path,
                        len(replacement), digest(replacement), runs, import_path,
                        digest(import_payload), preview_records,
                        tuple(project_edit_label(project.value["edits"][i], i) for i in (dependencies or [edit_index]))))
        model_project.prepare_project_models(sys.modules[__name__], prepared, model_edits,
            project, input_pins, index_pin.path, inventory_pin.path, temp_root, temp_files, source_fd)
        if model_edits and historical_import_reports is not None:
            for item in prepared:
                require(historical_import_reports.get(item.order) == json.loads(item.import_report_path.read_bytes()),
                        f"model composition receipt changed for {item.selector}")
        if historical_import_reports is not None:
            require(set(historical_import_reports) == set(range(len(prepared))),
                    "historical import receipt orders differ from reconstructed spans")
        if units is not None:
            units.close()
            print(f"NFL2K5_UNIT_COMPILE workers={units.workers} hits={units.hits} "
                  f"misses={units.misses} serial_fallbacks={units.fallbacks}", flush=True)
            # Why anything was compiled again, in plain words for the build log and the project doctor.
            loop_seconds = time.monotonic() - loop_started
            summary = units.summary()
            summary["seconds"] = {"per_edit_step": round(loop_seconds, 1), "waiting_for_compilers": round(spent["waiting"], 1),
                                  "writing_files": round(spent["writing"], 1), "files_written": spent["files"]}
            print("NFL2K5_STAGE_CACHE " + json.dumps(summary, sort_keys=True), flush=True)
            for line in units.plain_summary():
                _item_progress(line, len(project.value["edits"]), len(project.value["edits"]))
            timing = _stage_timing_line(loop_seconds, spent)
            if timing:
                _item_progress(timing, len(project.value["edits"]), len(project.value["edits"]))
        print(f"NFL2K5_COMPILE_CACHE hits={cache.hits} misses={cache.misses}", flush=True)
        return PreparedProject(prepared, temp_root, temp_files, input_pins,
                               report_pins, kept_retail)
    except BaseException:
        if units is not None:
            units.close()
        ownership.cleanup_owned(temp_files, [temp_root])
        raise


def validate_source(source_path: Path, *, hash_image: bool = True) \
        -> tuple[Path, int, tuple[int, int], str, dict[str, common.XdvdfsEntry],
                 dict[str, int], common.XdvdfsEntry]:
    supplied = source_path.lstat()
    require(stat.S_ISREG(supplied.st_mode) and not stat.S_ISLNK(supplied.st_mode),
            "source XISO must be a non-symlink regular file")
    source = source_path.resolve(strict=True)
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                         getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
    try:
        info = os.fstat(descriptor)
        identity = common.fd_identity(descriptor)
        # The container is NOT pinned. How a disc was read -- raw with the video
        # partition in front, extracted, padded, trimmed -- changes the file's
        # size and hash without changing one byte of the game, and requiring it
        # to equal the project's own rip refused legal dumps at Build time. What
        # is still exact is below and stronger: the game partition is located,
        # its file count checked, and default.xbe hashed. `sha` remains the real
        # digest of this file, recorded for provenance rather than compared.
        require(stat.S_ISREG(info.st_mode) and
                identity == (supplied.st_dev, supplied.st_ino) and
                common.path_identity(source) == identity,
                "source XISO identity/type changed")
        sha = common.sha256_fd(descriptor) if hash_image else ""
        entries, directory = common.parse_xdvdfs(descriptor, info.st_size)
        files = [entry for entry in entries.values() if not (entry.attributes & 0x10)]
        xbe = entries.get("default.xbe")
        require(len(files) == 19 and xbe is not None and
                xbe.size == common.EXPECTED_XBE_SIZE and
                common.sha256_fd(descriptor, xbe.byte_offset, xbe.size) ==
                common.EXPECTED_XBE_SHA256,
                "retail XDVDFS/default.xbe identity changed")
        assert xbe is not None
        return source, descriptor, identity, sha, entries, directory, xbe
    except Exception:
        os.close(descriptor)
        raise


def validate_team_identity_source(edit: PreparedEdit, source_fd: int,
                                  pack: common.XdvdfsEntry) -> None:
    target = edit.target
    body_pack_offset = ROST_OUTER_PACK_OFFSET + ROST_WRAPPER_SIZE
    wrapper = common.read_exact(
        source_fd, pack.byte_offset + ROST_OUTER_PACK_OFFSET, ROST_WRAPPER_SIZE)
    require(struct.unpack_from("<4s7I", wrapper) ==
            (b"ROST", 593_760, 593_760, 0, 0, 0, 0, 0),
            "team_identity main ROST wrapper changed")
    team_record = int(target["team_record_body_offset"])
    pointer_field = int(target["record_pointer_field_offset"])
    record_absolute = pack.byte_offset + body_pack_offset + team_record
    pointer = struct.unpack(
        "<i", common.read_exact(source_fd, record_absolute + pointer_field, 4))[0]
    require(team_record + pointer_field + pointer - 1 ==
            int(target["body_string_offset"]),
            f"team_identity serialized pointer changed: {edit.selector}")
    asset_pointer = struct.unpack(
        "<i", common.read_exact(source_fd, record_absolute + 0x10C, 4))[0]
    asset_body_offset = team_record + 0x10C + asset_pointer - 1
    asset = (str(target["asset_code"]) + "\0").encode("utf-16le")
    require(len(asset) == 6 and common.read_exact(
        source_fd, pack.byte_offset + body_pack_offset + asset_body_offset, 6) == asset,
        "team_identity asset-code selector changed")
    require(common.read_exact(source_fd, record_absolute + 0x11C, 1) ==
            bytes([int(target["roster_size"])]),
            "team_identity roster count changed")


def validate_player_roster_source(edit: PreparedEdit, source_fd: int,
                                  pack: common.XdvdfsEntry) -> None:
    """Bind an audit-derived player selector to retail pointers and memberships."""
    target = edit.target
    body_pack_offset = ROST_OUTER_PACK_OFFSET + ROST_WRAPPER_SIZE
    wrapper = common.read_exact(
        source_fd, pack.byte_offset + ROST_OUTER_PACK_OFFSET, ROST_WRAPPER_SIZE)
    require(struct.unpack_from("<4s7I", wrapper) ==
            (b"ROST", ROST_BODY_SIZE, ROST_BODY_SIZE, 0, 0, 0, 0, 0),
            "player_roster main ROST wrapper changed")
    body = common.read_exact(
        source_fd, pack.byte_offset + body_pack_offset, ROST_BODY_SIZE)
    player_index = int(target["primary_player_index"])
    record_offset = ROST_PRIMARY_BASE + player_index * ROST_PLAYER_STRIDE
    require(record_offset == int(target["player_record_body_offset"]),
            f"player_roster record selector changed: {edit.selector}")
    record = body[record_offset:record_offset + ROST_PLAYER_STRIDE]
    require(len(record) == ROST_PLAYER_STRIDE and
            struct.unpack_from("<H", record, 0x06)[0] == int(target["face_id"]) and
            record[0x35] == int(target["position_code"]),
            f"player_roster face/position selector changed: {edit.selector}")
    before_word = int(str(target["retail_jersey_word"]), 16)
    after_word = int(str(target["replacement_jersey_word"]), 16)
    actual_word = struct.unpack_from("<I", record, PLAYER_JERSEY_FIELD)[0]
    require(actual_word == before_word and
            ((before_word >> PLAYER_JERSEY_SHIFT) & 0x7F) ==
                int(target["retail_jersey_number"]) and
            ((after_word >> PLAYER_JERSEY_SHIFT) & 0x7F) ==
                int(target["replacement_jersey_number"]) and
            (before_word & ~PLAYER_JERSEY_MASK) ==
                (after_word & ~PLAYER_JERSEY_MASK),
            f"player_roster masked jersey contract changed: {edit.selector}")

    for field, pointer_field in (("first_name", PLAYER_FIRST_POINTER_FIELD),
                                 ("last_name", PLAYER_LAST_POINTER_FIELD)):
        pointer = struct.unpack_from("<i", record, pointer_field)[0]
        actual_target = record_offset + pointer_field + pointer - 1
        require(actual_target == int(target[f"{field}_body_offset"]),
                f"player_roster {field} pointer changed: {edit.selector}")
    if target["field"] in {"first_name", "last_name"}:
        require(int(target["record_pointer_field_offset"]) ==
                ({"first_name": PLAYER_FIRST_POINTER_FIELD,
                  "last_name": PLAYER_LAST_POINTER_FIELD}[target["field"]]) and
                int(target["body_string_offset"]) ==
                int(target[f"{target['field']}_body_offset"]),
                f"player_roster string target arithmetic changed: {edit.selector}")
    else:
        require(target["field"] == "jersey_number" and
                int(target["record_field_offset"]) == PLAYER_JERSEY_FIELD and
                int(target["body_field_offset"]) ==
                    record_offset + PLAYER_JERSEY_FIELD,
                f"player_roster jersey target arithmetic changed: {edit.selector}")

    # One full pass is attached to the first subspan.  It proves the audit's
    # relative-pointer formula and binds this player to exactly its listed teams.
    if target["field"] == "first_name":
        memberships: list[int] = []
        active_total = 0
        primary_end = ROST_PRIMARY_BASE + ROST_PRIMARY_COUNT * ROST_PLAYER_STRIDE
        secondary_end = ROST_SECONDARY_BASE + ROST_SECONDARY_COUNT * ROST_PLAYER_STRIDE
        for team_index in range(ROST_TEAM_COUNT):
            team_offset = ROST_TEAM_BASE + team_index * ROST_TEAM_STRIDE
            count = body[team_offset + ROST_TEAM_COUNT_FIELD]
            require(count <= ROST_TEAM_SLOTS,
                    "player_roster team roster count exceeds slot allocation")
            found = 0
            for slot in range(ROST_TEAM_SLOTS):
                field_offset = team_offset + slot * 4
                pointer = struct.unpack_from("<i", body, field_offset)[0]
                if slot >= count:
                    require(pointer == 0,
                            "player_roster unused membership pointer is non-null")
                    continue
                active_total += 1
                selected = field_offset + pointer - 1
                valid = ((ROST_PRIMARY_BASE <= selected < primary_end and
                          (selected - ROST_PRIMARY_BASE) % ROST_PLAYER_STRIDE == 0) or
                         (ROST_SECONDARY_BASE <= selected < secondary_end and
                          (selected - ROST_SECONDARY_BASE) % ROST_PLAYER_STRIDE == 0))
                require(pointer != 0 and valid,
                        "player_roster active membership pointer is invalid")
                if selected == record_offset:
                    found += 1
            require(found <= 1,
                    "player_roster player appears twice in one team")
            if found:
                memberships.append(team_index)
        require(active_total == 2634 and memberships == target["team_indices"],
                f"player_roster membership selector changed: {edit.selector}")


def validate_sparse_roster_source(edit: PreparedEdit, source_fd: int,
                                  pack: common.XdvdfsEntry) -> None:
    """Bind one report-free sparse ROST span to the retail copy."""

    target = edit.target
    resource_pack_offset = int(target["resource_pack_offset"])
    body_size = int(target["resource_body_size"])
    wrapper = common.read_exact(
        source_fd, pack.byte_offset + resource_pack_offset, ROST_WRAPPER_SIZE)
    require(struct.unpack_from("<4s7I", wrapper) ==
            (b"ROST", body_size, body_size, 0, 0, 0, 0, 0),
            f"sparse ROST wrapper changed: {edit.selector}")
    body = common.read_exact(
        source_fd, pack.byte_offset + resource_pack_offset + ROST_WRAPPER_SIZE,
        body_size)
    require(digest(body) == target["resource_body_sha256"] and
            body[0x0C:0x10] == b"ROST" and
            fixed_utf16le(
                str(target["resource_label"]),
                len((str(target["resource_label"]) + "\0").encode("utf-16le")),
                "ROST resource label",
            ) == body[0x20:0x20 +
                      len((str(target["resource_label"]) + "\0").encode("utf-16le"))],
            f"sparse ROST body/label changed: {edit.selector}")

    field = str(target["field"])
    if edit.kind == ROSTER_TEAM_PROVIDER_KIND:
        record = int(target["team_record_body_offset"])
        pointer_field = int(target["record_pointer_field_offset"])
        pointer = struct.unpack_from("<i", body, record + pointer_field)[0]
        require(record + pointer_field + pointer - 1 ==
                int(target["body_string_offset"]) == int(target["body_offset"]),
                f"sparse team pointer changed: {edit.selector}")
        asset_pointer = struct.unpack_from("<i", body, record + 0x10C)[0]
        asset_offset = record + 0x10C + asset_pointer - 1
        asset = (str(target["asset_code"]) + "\0").encode("utf-16le")
        require(body[asset_offset:asset_offset + len(asset)] == asset and
                body[record + ROST_TEAM_COUNT_FIELD] == int(target["roster_size"]),
                f"sparse team art/roster selector changed: {edit.selector}")
    else:
        require(edit.kind == ROSTER_PLAYER_PROVIDER_KIND,
                "unexpected sparse roster edit kind")
        record = int(target["player_record_body_offset"])
        raw = body[record:record + ROST_PLAYER_STRIDE]
        require(len(raw) == ROST_PLAYER_STRIDE and
                struct.unpack_from("<H", raw, 0x06)[0] == int(target["face_id"]) and
                raw[0x35] == int(target["position_code"]),
                f"sparse player face/position selector changed: {edit.selector}")
        actual_word = struct.unpack_from("<I", raw, PLAYER_JERSEY_FIELD)[0]
        require(actual_word == int(str(target["retail_jersey_word"]), 16),
                f"sparse player jersey source changed: {edit.selector}")
        if field in {"first_name", "last_name"}:
            pointer_field = int(target["record_pointer_field_offset"])
            pointer = struct.unpack_from("<i", raw, pointer_field)[0]
            require(record + pointer_field + pointer - 1 ==
                    int(target["body_string_offset"]) == int(target["body_offset"]),
                    f"sparse player name pointer changed: {edit.selector}")
        else:
            packed_fields = tuple(target.get("packed_fields", ()))
            expected_field = (
                packed_fields[0]
                if len(packed_fields) == 1 else "player_word_20"
            )
            authored_mask = (
                (PLAYER_JERSEY_MASK
                 if "jersey_number" in packed_fields else 0)
                | (PLAYER_FACE_SHIELD_MASK
                   if "face_shield" in packed_fields else 0)
            )
            replacement_word = int(
                str(target["replacement_player_word_20"]), 16
            )
            require(
                bool(packed_fields)
                and set(packed_fields) <= {"jersey_number", "face_shield"}
                and len(set(packed_fields)) == len(packed_fields)
                and field == expected_field
                and int(target["record_field_offset"]) == PLAYER_JERSEY_FIELD
                and int(target["body_field_offset"])
                    == record + PLAYER_JERSEY_FIELD == int(target["body_offset"])
                and (replacement_word & ~authored_mask)
                    == (actual_word & ~authored_mask)
                and ((replacement_word >> PLAYER_JERSEY_SHIFT) & 0x7F)
                    == int(target["replacement_jersey_number"])
                and ((replacement_word >> PLAYER_FACE_SHIELD_SHIFT) & 0x3)
                    == int(target["replacement_face_shield"])
                and (
                    "face_shield" not in packed_fields
                    or int(target["replacement_face_shield"])
                        in PLAYER_FACE_SHIELD_VALUES
                ),
                f"sparse player packed-word target changed: {edit.selector}",
            )


def validate_universal_fixed_text_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    """Recheck the logical-only fixed-text contract against the retail XISO."""

    target = edit.target
    require(
        edit.project_edit == {
            "kind": UNIVERSAL_FIXED_TEXT_KIND,
            "selector": edit.selector,
            "text": edit.project_edit.get("text"),
        }
        and UNIVERSAL_TEXT_SELECTOR_RE.fullmatch(edit.selector) is not None
        and target["selector"] == edit.selector
        and int(target["allocation_bytes"]) == edit.replacement_size
        and edit.replacement_size >= 4
        and edit.replacement_size % 2 == 0,
        f"universal text target arithmetic changed: {edit.selector}",
    )
    before = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
    after = edit.replacement_path.read_bytes()
    require(
        digest(before) == edit.retail_span_sha256
        and before[-2:] == b"\0\0"
        and len(after) == edit.replacement_size,
        f"universal text source allocation changed: {edit.selector}",
    )
    terminator = next(
        (offset for offset in range(0, len(after), 2)
         if after[offset:offset + 2] == b"\0\0"),
        None,
    )
    require(
        terminator is not None
        and after[terminator:] == bytes(len(after) - terminator),
        f"universal text replacement lost its terminator/zero fill: {edit.selector}",
    )


def validate_play_route_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    """Recompile the logical route-clone recipe from the live retail PLAY."""

    target = edit.target
    project_edit = edit.project_edit
    rows = project_edit.get("edits")
    require(
        project_edit.get("kind") == PLAY_ROUTE_KIND
        and project_edit.get("asset_id") == target.get("asset_id")
        and isinstance(rows, list) and bool(rows)
        and int(target["resource_size"]) == edit.replacement_size == 0x20 + 0x13390,
        f"PLAY route logical target changed: {edit.selector}",
    )
    asset_id = str(target["asset_id"])
    requests = []
    for row in rows:
        require(
            isinstance(row, dict)
            and set(row) == {
                "target_play_index", "target_slot_index",
                "donor_play_index", "donor_slot_index",
            },
            f"PLAY route recipe changed: {edit.selector}",
        )
        requests.append(play_route_adapter.PlayRouteCloneRequest(
            asset_id,
            int(row["target_play_index"]), int(row["target_slot_index"]),
            int(row["donor_play_index"]), int(row["donor_slot_index"]),
        ))
    retail = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
    try:
        rebuilt = play_route_adapter.compile_play_route_clones(retail, requests)
    except Exception as exc:
        raise ProjectError(
            f"Could not replay the PLAY route recipe for {edit.selector}: {exc}"
        ) from exc
    replacement = edit.replacement_path.read_bytes()
    require(
        rebuilt.selector == edit.selector
        and rebuilt.source_sha256 == edit.retail_span_sha256
        and rebuilt.replacement == replacement
        and rebuilt.replacement_sha256 == edit.replacement_sha256,
        f"PLAY route inverse-compiler replay changed: {edit.selector}",
    )


def validate_menu_back_audio_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    target = edit.target
    wrapper_offset = int(target["wrapper_pack_offset"])
    wrapper = common.read_exact(
        source_fd, pack.byte_offset + wrapper_offset,
        int(target["wrapper_size"]),
    )
    try:
        audo_import.validate_retail_wrapper(wrapper)
    except audo_import.AudioImportError as exc:
        raise ProjectError(f"menu-back retail AUDO changed: {exc}") from exc
    require(
        digest(wrapper) == target["wrapper_sha256"] and
        edit.pack_offset == wrapper_offset + audo_import.HEADER_SIZE +
        audo_import.SYSTEM_SIZE and
        edit.replacement_size == audo_import.PAYLOAD_SIZE,
        "menu-back AUDO target arithmetic changed",
    )


def validate_audo_audio_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    """Rebind a logical standalone-audio ID to its complete retail wrapper."""

    target = edit.target
    wrapper_offset = int(target["wrapper_pack_offset"])
    wrapper_size = int(target["wrapper_size"])
    wrapper = common.read_exact(
        source_fd, pack.byte_offset + wrapper_offset, wrapper_size
    )
    slots = {
        slot.asset_id: slot
        for slot in fixed_audo_adapter.load_editable_slots()
    }
    slot = slots.get(edit.selector)
    require(slot is not None, f"standalone-audio selector is no longer editable: {edit.selector}")
    try:
        fixed_audo_adapter.validate_source_wrapper(wrapper, slot)
    except fixed_audo_adapter.FixedAudoError as exc:
        raise ProjectError(
            f"standalone-audio retail AUDO changed ({edit.selector}): {exc}"
        ) from exc
    require(
        edit.project_edit == {
            "asset_id": edit.selector,
            "kind": AUDO_AUDIO_KIND,
            "wav": edit.project_edit.get("wav"),
        }
        and target["asset_id"] == edit.selector
        and wrapper_offset == slot.wrapper_pack_offset
        and wrapper_size == slot.wrapper_size
        and edit.pack_offset == slot.payload_pack_offset
        and edit.replacement_size == slot.payload_size
        and edit.retail_span_sha256 == slot.payload_sha256,
        f"standalone-audio target arithmetic changed: {edit.selector}",
    )


def validate_ausb_audio_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    """Recheck one compiled AUSB slice without serializing private fingerprints."""

    del source_fd
    target = edit.target
    canonical_id = target.get("canonical_id")
    affected = target.get("affected_asset_ids")
    require(
        edit.project_edit == {
            "asset_id": edit.project_edit.get("asset_id"),
            "kind": AUSB_AUDIO_KIND,
            "wav": edit.project_edit.get("wav"),
        }
        and type(canonical_id) is str
        and AUSB_CANONICAL_ASSET_RE.fullmatch(canonical_id) is not None
        and target.get("requested_asset_id")
        == edit.project_edit.get("asset_id")
        and isinstance(affected, list)
        and 1 <= len(affected) <= 2
        and len(set(affected)) == len(affected)
        and all(
            type(value) is str
            and AUSB_LOGICAL_ASSET_RE.fullmatch(value) is not None
            for value in affected
        )
        and (
            edit.project_edit.get("asset_id") == canonical_id
            or edit.project_edit.get("asset_id") in affected
        )
        and target.get("shared_owner_effect") is (len(affected) == 2)
        and type(target.get("span_index")) is int
        and type(target.get("span_count")) is int
        and 0 <= target["span_index"] < target["span_count"] <= 2
        and type(target.get("payload_offset")) is int
        and target["payload_offset"] >= 0
        and target.get("selector") == edit.selector
        and edit.selector == (
            f"{canonical_id}.span{target['span_index']}."
            f"p{target['payload_offset']:010x}"
        )
        and target.get("xiso_pack_path") == edit.pack_path
        # the recorded sector is where the PREPARING image kept the pack; the
        # image being built may lay it out differently, so only its type is
        # checked here and the pack is bound by path, size and content hash
        and type(target.get("xiso_pack_sector")) is int
        and target.get("xiso_pack_size") == pack.size
        and target.get("pack_offset") == edit.pack_offset
        and target.get("span_sha256") == edit.retail_span_sha256,
        f"streaming-audio target arithmetic changed: {edit.selector}",
    )


def validate_crib_team_photo_source(
    edit: PreparedEdit, source_fd: int, pack: common.XdvdfsEntry
) -> None:
    """Bind the logical photo selector to its live fixed slot and padding."""

    target = edit.target
    padding_size = int(target["post_span_zero_padding"])
    require(
        edit.selector == target["selector"]
        and edit.replacement_size == int(target["span_size"])
        and edit.pack_offset == int(target["pack_offset"])
        and padding_size == crib_photo_targets.POST_SPAN_ZERO_PADDING,
        f"Crib Team Photo target arithmetic changed: {edit.selector}",
    )
    span = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
    padding = common.read_exact(
        source_fd, edit.absolute + edit.replacement_size, padding_size)
    try:
        crib_photo_import.validate_source_binding(span, padding, target)
    except ValueError as exc:
        raise ProjectError(
            f"Crib Team Photo live source proof failed: {edit.selector}: {exc}"
        ) from exc


def require_non_overlapping_ranges(
    ranges: Iterable[tuple[int, int, str]],
) -> None:
    """Validate prepared spans in O(n log n), independent of project order."""

    ordered = sorted(ranges)
    for previous, current in zip(ordered, ordered[1:]):
        require(
            previous[1] <= current[0],
            f"project target spans overlap at {current[2]}",
        )


def validate_p8_physical_groups(
    edits: list[PreparedEdit], source_fd: int
) -> None:
    """Prove every logical All Textures TXTR has all ordered pack pieces."""

    groups: dict[str, list[PreparedEdit]] = {}
    for edit in edits:
        if edit.kind == P8_TEXTURE_KIND:
            groups.setdefault(str(edit.target["asset_id"]), []).append(edit)
    for asset_id, physical_edits in groups.items():
        ordered = sorted(
            physical_edits, key=lambda item: int(item.target["physical_span_index"])
        )
        count = int(ordered[0].target["physical_span_count"])
        logical_size = int(ordered[0].target["logical_span_size"])
        source_sha = str(ordered[0].target["logical_span_sha256"])
        replacement_sha = str(
            ordered[0].target["logical_replacement_sha256"]
        )
        require(
            len(ordered) == count
            and [int(item.target["physical_span_index"]) for item in ordered]
            == list(range(count))
            and all(
                int(item.target["physical_span_count"]) == count
                and int(item.target["logical_span_size"]) == logical_size
                and str(item.target["logical_span_sha256"]) == source_sha
                and str(item.target["logical_replacement_sha256"])
                == replacement_sha
                for item in ordered
            ),
            f"All Textures physical transaction is incomplete: {asset_id}",
        )
        cursor = 0
        source_parts: list[bytes] = []
        replacement_parts: list[bytes] = []
        for item in ordered:
            require(
                int(item.target["replacement_offset"]) == cursor,
                f"All Textures physical transaction is out of order: {asset_id}",
            )
            source_parts.append(common.read_exact(
                source_fd, item.absolute, item.replacement_size
            ))
            replacement_parts.append(item.replacement_path.read_bytes())
            cursor += item.replacement_size
        require(
            cursor == logical_size
            and digest(b"".join(source_parts)) == source_sha
            and digest(b"".join(replacement_parts)) == replacement_sha,
            f"All Textures logical TXTR reassembly changed: {asset_id}",
        )


def validate_crib_standalone_physical_groups(
    edits: list[PreparedEdit], source_fd: int
) -> None:
    """Prove each standalone Crib TXTR has every ordered pack piece."""

    groups: dict[str, list[PreparedEdit]] = {}
    for edit in edits:
        if edit.kind == CRIB_STANDALONE_TEXTURE_KIND:
            groups.setdefault(str(edit.target["logical_selector"]), []).append(edit)
    for selector, physical_edits in groups.items():
        ordered = sorted(
            physical_edits,
            key=lambda item: int(item.target["physical_span_index"]),
        )
        count = int(ordered[0].target["physical_span_count"])
        logical_size = int(ordered[0].target["logical_span_size"])
        source_sha = str(ordered[0].target["logical_span_sha256"])
        replacement_sha = str(
            ordered[0].target["logical_replacement_sha256"]
        )
        _same_contract = all(
            int(item.target["physical_span_count"]) == count
            and int(item.target["logical_span_size"]) == logical_size
            and str(item.target["logical_span_sha256"]) == source_sha
            and str(item.target["logical_replacement_sha256"])
            == replacement_sha
            for item in ordered
        )
        require(
            len(ordered) == count
            and [int(item.target["physical_span_index"]) for item in ordered]
            == list(range(count))
            and _same_contract,
            f"Standalone Crib physical transaction is incomplete: {selector}",
        )
        cursor = 0
        source_parts: list[bytes] = []
        replacement_parts: list[bytes] = []
        for item in ordered:
            require(
                int(item.target["replacement_offset"]) == cursor,
                f"Standalone Crib physical transaction is out of order: {selector}",
            )
            source_parts.append(common.read_exact(
                source_fd, item.absolute, item.replacement_size
            ))
            replacement_parts.append(item.replacement_path.read_bytes())
            cursor += item.replacement_size
        require(
            cursor == logical_size
            and digest(b"".join(source_parts)) == source_sha
            and digest(b"".join(replacement_parts)) == replacement_sha,
            f"Standalone Crib logical TXTR reassembly changed: {selector}",
        )


def bind_prepared_to_source(prepared: PreparedProject, source_fd: int,
                            entries: dict[str, common.XdvdfsEntry]) -> None:
    pack_hashes: dict[str, str] = {}
    ranges: list[tuple[int, int, str]] = []
    for edit in prepared.edits:
        with _naming_prepared_edit(edit):
            pack_key = edit.pack_path.casefold()
            pack = entries.get(pack_key)
            # Sector is NOT compared. A sector number is where a particular build
            # of the image happened to place the file: a pressed disc, an
            # extract-xiso rebuild and a repack put all 19 files at completely
            # different sectors while every file is byte-identical. Pinning it meant
            # no image but the project's own could ever build. Size is compared here
            # and the pack's CONTENT hash immediately below, which is what actually
            # matters and is layout-independent.
            require(pack is not None and pack.size == edit.pack_size,
                    f"source pack extent changed for {edit.kind}:{edit.selector}")
            assert pack is not None
            # DERIVE the absolute offset from the pack we just located, rather than
            # trusting the one recorded in the target. That recorded value was the
            # byte position in the project's own rebuild; a pressed disc and a
            # repack put the same pack somewhere else entirely, so every downstream
            # read would have landed in the wrong place. Everything that matters --
            # the pack's content hash, the span hash, the wrapper and padding -- is
            # still verified below, now against the right bytes.
            edit.absolute = pack.byte_offset + edit.pack_offset
            if pack_key not in pack_hashes:
                pack_hashes[pack_key] = common.sha256_fd(
                    source_fd, pack.byte_offset, pack.size)
            require(pack_hashes[pack_key] == edit.pack_sha256,
                    f"source pack hash changed for {edit.kind}:{edit.selector}")
            if edit.kind == "team_identity":
                validate_team_identity_source(edit, source_fd, pack)
            elif edit.kind == "player_roster":
                validate_player_roster_source(edit, source_fd, pack)
            elif edit.kind in ROSTER_REPORT_FREE_KINDS:
                validate_sparse_roster_source(edit, source_fd, pack)
            elif edit.kind == UNIVERSAL_FIXED_TEXT_KIND:
                validate_universal_fixed_text_source(edit, source_fd, pack)
            elif edit.kind == PLAY_ROUTE_KIND:
                validate_play_route_source(edit, source_fd, pack)
            elif edit.kind == MENU_BACK_AUDIO_KIND:
                validate_menu_back_audio_source(edit, source_fd, pack)
            elif edit.kind == AUDO_AUDIO_KIND:
                validate_audo_audio_source(edit, source_fd, pack)
            elif edit.kind == AUSB_AUDIO_KIND:
                validate_ausb_audio_source(edit, source_fd, pack)
            elif edit.kind == CRIB_TEAM_PHOTO_KIND:
                validate_crib_team_photo_source(edit, source_fd, pack)
            require(edit.absolute == pack.byte_offset + edit.pack_offset and
                    pack.byte_offset <= edit.absolute and
                    edit.absolute + edit.replacement_size <= pack.byte_offset + pack.size,
                    f"target arithmetic/extent changed for {edit.kind}:{edit.selector}")
            retail = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
            require(digest(retail) == edit.retail_span_sha256,
                    f"retail target span changed for {edit.kind}:{edit.selector}")
            replacement = edit.replacement_path.read_bytes()
            require(len(replacement) == edit.replacement_size and
                    digest(replacement) == edit.replacement_sha256,
                    f"temporary replacement changed for {edit.kind}:{edit.selector}")
            edit.relative_runs = difference_runs(retail, replacement)
            if edit.kind == UNIFORM_EQUIPMENT_KIND and not edit.relative_runs:
                # Beta 68 can reuse an exact retail chain where beta 62 appended
                # one. The authored intent is valid; source equality is a safe
                # no-op, not a reason to reject the user's old project.
                record = {"kind": edit.kind, "selector": edit.selector,
                          "outcome": "already_matches_source", "reason": "exact_source_bytes",
                          "message": "; ".join(edit.project_labels) +
                          ": Already matches the source bytes; kept unchanged.",
                          "replacement": {"span_sha256": edit.retail_span_sha256}}
                if record not in prepared.kept_retail:
                    prepared.kept_retail.append(record)
            require(edit.kind in {"team_identity", "player_roster", UNIFORM_EQUIPMENT_KIND} or edit.relative_runs,
                    f"replacement equals retail for {edit.kind}:{edit.selector}")
            end = edit.absolute + edit.replacement_size
            ranges.append((edit.absolute, end, f"{edit.kind}:{edit.selector}"))
    validate_p8_physical_groups(prepared.edits, source_fd)
    validate_crib_standalone_physical_groups(prepared.edits, source_fd)
    require_non_overlapping_ranges(ranges)
    # A project whose only edits kept their retail digit writes no span; the
    # build still completes (as an unchanged copy the Build page patches on
    # top of) and the receipt says which slots were kept and why.
    require(any(edit.relative_runs for edit in prepared.edits)
            or bool(prepared.kept_retail),
            "project produces no changed retail bytes")


def stream_pair(source_fd: int, output_fd: int, start: int, length: int,
                source_hash: Any, output_hash: Any,
                require_equal: bool) -> None:
    position = start
    remaining = length
    while remaining:
        amount = min(HASH_BLOCK, remaining)
        before = platform_compat.pread(source_fd, amount, position)
        after = platform_compat.pread(output_fd, amount, position)
        require(len(before) == amount and len(after) == amount,
                "short read during union-span verification")
        if require_equal:
            require(before == after,
                    f"output differs outside selected spans at 0x{position:x}")
        source_hash.update(before)
        output_hash.update(after)
        position += amount
        remaining -= amount


def stream_source_as_virtual_identity(source_fd: int, start: int, length: int,
                                      source_hash: Any,
                                      virtual_hash: Any) -> None:
    """Hash an unchanged gap once for both source and virtual output.

    A virtual proof has no second file descriptor to compare.  Its stronger
    construction is that bytes outside the independently reconstructed edit
    union come only from the pinned read-only source descriptor.  Selected
    spans are handled separately by :func:`verify_union_virtual`.
    """

    position = start
    remaining = length
    while remaining:
        amount = min(HASH_BLOCK, remaining)
        payload = platform_compat.pread(source_fd, amount, position)
        require(len(payload) == amount,
                "short read during virtual union verification")
        source_hash.update(payload)
        virtual_hash.update(payload)
        position += amount
        remaining -= amount


def copy_and_hash(source_fd: int, output_fd: int, size: int,
                  edits: list[PreparedEdit]) -> dict[str, Any]:
    """Copy the source onto the output with the selected spans replaced, hashing both.

    One read of the source and one write of the output (beta 74). The source
    is hashed as it is read; each block is written with the replacement bytes
    substituted for the selected spans and hashed as written. Beta 73 copied
    the disc, wrote the spans, then read both files again to hash and compare
    them, so a build moved the disc five times before its verifier read it
    twice more: a 6 GB disc on a laptop drive took half an hour where beta 66
    took a minute. Byte-identity outside the spans is now a construction (the
    bytes written are the bytes hashed from the source), and the receipt's
    output hash is proved by the verifier's one full read before publication.
    Returns the same ledger as :func:`verify_union` plus the copy method.
    """

    ordered = sorted(edits, key=lambda item: item.absolute)
    cursor = 0
    for edit in ordered:
        require(edit.absolute >= cursor and edit.absolute + edit.replacement_size <= size,
                "selected spans overlap or exceed the source")
        cursor = edit.absolute + edit.replacement_size
    replacements: dict[int, bytes] = {}
    for edit in ordered:
        with _naming_prepared_edit(edit):
            replacement = edit.replacement_path.read_bytes()
            require(len(replacement) == edit.replacement_size
                    and digest(replacement) == edit.replacement_sha256,
                    f"replacement changed before the copy for {edit.kind}:{edit.selector}")
            replacements[edit.absolute] = replacement
    source_hash = hashlib.sha256()
    output_hash = hashlib.sha256()
    position = 0
    pending = list(ordered)
    while position < size:
        amount = min(HASH_BLOCK, size - position)
        block = platform_compat.pread(source_fd, amount, position)
        require(len(block) == amount, "short source read while copying the XISO")
        source_hash.update(block)
        end = position + amount
        patched: bytearray | None = None
        while pending and pending[0].absolute < end:
            edit = pending[0]
            start = max(edit.absolute, position)
            stop = min(edit.absolute + edit.replacement_size, end)
            if patched is None:
                patched = bytearray(block)
            replacement = replacements[edit.absolute]
            patched[start - position:stop - position] = \
                replacement[start - edit.absolute:stop - edit.absolute]
            if edit.absolute + edit.replacement_size <= end:
                pending.pop(0)
            else:
                break
        written_block = bytes(patched) if patched is not None else block
        written = 0
        while written < amount:
            count = platform_compat.pwrite(output_fd, memoryview(written_block)[written:],
                                           position + written)
            require(count > 0, "short destination write while copying the XISO")
            written += count
        output_hash.update(written_block)
        position = end
    os.fsync(output_fd)
    require(os.fstat(output_fd).st_size == size, "copied XISO size mismatch")
    return {
        "source_sha256": source_hash.hexdigest(),
        "output_sha256": output_hash.hexdigest(),
        "copy_method": "pread_pwrite",
    }


def prove_written_spans(source_fd: int, output_fd: int, size: int,
                        edits: list[PreparedEdit], hashes: dict[str, Any]) -> dict[str, Any]:
    """Read every selected span back from both files and settle the change ledger.

    The full-disc identity comes from :func:`copy_and_hash`; this reads only the
    spans (a few hundred kilobytes) and returns the union ledger the manifest
    records, in the shape :func:`verify_union` returns for a historical check.
    """

    ordered = sorted(edits, key=lambda item: item.absolute)
    offset_hash = hashlib.sha256()
    changed_count = 0
    total_span_bytes = 0
    cursor = 0
    for edit in ordered:
        require(edit.absolute >= cursor, "selected spans overlap during final verification")
        with _naming_prepared_edit(edit):
            before = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
            after = common.read_exact(output_fd, edit.absolute, edit.replacement_size)
            replacement = edit.replacement_path.read_bytes()
            require(digest(before) == edit.retail_span_sha256 and
                    after == replacement and digest(after) == edit.replacement_sha256,
                    f"selected span readback failed for {edit.kind}:{edit.selector}")
            actual_runs = difference_runs(before, after)
            require(actual_runs == edit.relative_runs,
                    f"changed-byte ledger changed for {edit.kind}:{edit.selector}")
            for offset in iter_run_offsets(actual_runs, edit.absolute):
                offset_hash.update(struct.pack("<Q", offset))
                changed_count += 1
        total_span_bytes += edit.replacement_size
        cursor = edit.absolute + edit.replacement_size
    require(cursor <= size, "selected spans exceed the output")
    return {
        "source_sha256": hashes["source_sha256"],
        "output_sha256": hashes["output_sha256"],
        "span_count": len(ordered),
        "selected_span_bytes": total_span_bytes,
        "changed_byte_count": changed_count,
        "changed_offsets_u64le_sha256": offset_hash.hexdigest(),
        "all_bytes_outside_selected_spans_identical": True,
        "all_selected_spans_equal_validated_replacements": True,
        "selected_spans_non_overlapping": True,
    }


def verify_union(source_fd: int, output_fd: int, size: int,
                 edits: list[PreparedEdit]) -> dict[str, Any]:
    ordered = sorted(edits, key=lambda item: item.absolute)
    source_hash = hashlib.sha256()
    output_hash = hashlib.sha256()
    offset_hash = hashlib.sha256()
    cursor = 0
    changed_count = 0
    total_span_bytes = 0
    for edit in ordered:
        require(edit.absolute >= cursor, "selected spans overlap during final verification")
        stream_pair(source_fd, output_fd, cursor, edit.absolute - cursor,
                    source_hash, output_hash, True)
        with _naming_prepared_edit(edit):
            before = common.read_exact(source_fd, edit.absolute, edit.replacement_size)
            after = common.read_exact(output_fd, edit.absolute, edit.replacement_size)
            replacement = edit.replacement_path.read_bytes()
            require(digest(before) == edit.retail_span_sha256 and
                    after == replacement and digest(after) == edit.replacement_sha256,
                    f"selected span readback failed for {edit.kind}:{edit.selector}")
            source_hash.update(before)
            output_hash.update(after)
            actual_runs = difference_runs(before, after)
            require(actual_runs == edit.relative_runs,
                    f"changed-byte ledger changed for {edit.kind}:{edit.selector}")
            for offset in iter_run_offsets(actual_runs, edit.absolute):
                offset_hash.update(struct.pack("<Q", offset))
                changed_count += 1
        total_span_bytes += edit.replacement_size
        cursor = edit.absolute + edit.replacement_size
    stream_pair(source_fd, output_fd, cursor, size - cursor,
                source_hash, output_hash, True)
    return {
        "source_sha256": source_hash.hexdigest(),
        "output_sha256": output_hash.hexdigest(),
        "span_count": len(ordered),
        "selected_span_bytes": total_span_bytes,
        "changed_byte_count": changed_count,
        "changed_offsets_u64le_sha256": offset_hash.hexdigest(),
        "all_bytes_outside_selected_spans_identical": True,
        "all_selected_spans_equal_validated_replacements": True,
        "selected_spans_non_overlapping": True,
    }


def verify_union_virtual(source_fd: int, size: int,
                         edits: list[PreparedEdit]) -> dict[str, Any]:
    """Verify the exact logical output without retaining another full XISO.

    Every selected span is reconstructed by the same pinned importer used by
    materialized verification.  Gaps are streamed directly from the read-only
    source, so outside-union identity is a construction rather than an
    assumption.  The resulting SHA-256 and changed-offset ledger must still
    equal the historical build manifest before verification succeeds.
    """

    ordered = sorted(edits, key=lambda item: item.absolute)
    source_hash = hashlib.sha256()
    virtual_hash = hashlib.sha256()
    offset_hash = hashlib.sha256()
    cursor = 0
    changed_count = 0
    total_span_bytes = 0
    for edit in ordered:
        require(
            edit.absolute >= cursor
            and edit.absolute + edit.replacement_size <= size,
            "selected spans overlap or exceed the virtual output",
        )
        stream_source_as_virtual_identity(
            source_fd, cursor, edit.absolute - cursor,
            source_hash, virtual_hash,
        )
        before = common.read_exact(
            source_fd, edit.absolute, edit.replacement_size
        )
        replacement = edit.replacement_path.read_bytes()
        require(
            digest(before) == edit.retail_span_sha256
            and len(replacement) == edit.replacement_size
            and digest(replacement) == edit.replacement_sha256,
            f"virtual selected span reconstruction failed for "
            f"{edit.kind}:{edit.selector}",
        )
        source_hash.update(before)
        virtual_hash.update(replacement)
        actual_runs = difference_runs(before, replacement)
        require(
            actual_runs == edit.relative_runs,
            f"virtual changed-byte ledger changed for "
            f"{edit.kind}:{edit.selector}",
        )
        for offset in iter_run_offsets(actual_runs, edit.absolute):
            offset_hash.update(struct.pack("<Q", offset))
            changed_count += 1
        total_span_bytes += edit.replacement_size
        cursor = edit.absolute + edit.replacement_size
    stream_source_as_virtual_identity(
        source_fd, cursor, size - cursor, source_hash, virtual_hash
    )
    return {
        "source_sha256": source_hash.hexdigest(),
        "output_sha256": virtual_hash.hexdigest(),
        "span_count": len(ordered),
        "selected_span_bytes": total_span_bytes,
        "changed_byte_count": changed_count,
        "changed_offsets_u64le_sha256": offset_hash.hexdigest(),
        "all_bytes_outside_selected_spans_identical": True,
        "all_selected_spans_equal_validated_replacements": True,
        "selected_spans_non_overlapping": True,
    }


def absent_virtual_output_path(path: Path) -> Path:
    """Return one normalized absent path with no symlinked component.

    Virtual mode is deliberately unavailable as a shortcut around a present,
    changed, or unusual output.  If any filesystem object occupies the final
    pathname, materialized verification must be used instead.
    """

    require(".." not in path.parts,
            f"virtual output path contains '..': {path}")
    absolute = path if path.is_absolute() else Path.cwd() / path
    current = Path(absolute.anchor)
    parts = absolute.parts[1:] if absolute.anchor else absolute.parts
    for component in parts:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        require(not stat.S_ISLNK(info.st_mode),
                f"virtual output path component is a symlink: {current}")
    require(not os.path.lexists(absolute),
            "virtual output mode requires an absent historical XISO")
    return Path(os.path.abspath(absolute))


def validate_virtual_xdvdfs_identity(
    edits: list[PreparedEdit],
    entries: dict[str, common.XdvdfsEntry],
    xbe: common.XdvdfsEntry,
) -> None:
    """Prove virtual spans cannot alter the directory tree or executable."""

    xbe_start = xbe.byte_offset
    xbe_end = xbe_start + xbe.size
    for edit in edits:
        pack = entries.get(edit.pack_path.casefold())
        require(
            pack is not None
            and not (pack.attributes & 0x10)
            and edit.pack_path.casefold() != "default.xbe"
            and pack.byte_offset <= edit.absolute
            and edit.absolute + edit.replacement_size
            <= pack.byte_offset + pack.size
            and (
                edit.absolute + edit.replacement_size <= xbe_start
                or edit.absolute >= xbe_end
            ),
            f"virtual edit could alter XDVDFS metadata or default.xbe: "
            f"{edit.kind}:{edit.selector}",
        )


def write_all(descriptor: int, offset: int, payload: bytes) -> None:
    position = 0
    while position < len(payload):
        amount = platform_compat.pwrite(descriptor, payload[position:], offset + position)
        require(amount > 0, "short XISO patch write")
        position += amount


def stable_edit_record(edit: PreparedEdit) -> dict[str, Any]:
    return {
        "order": edit.order,
        "kind": edit.kind,
        "selector": edit.selector,
        "project_edit": edit.project_edit,
        "input_sha256": dict(sorted(edit.input_sha256.items())),
        "target": {
            "pack_path": edit.pack_path,
            "pack_sector": edit.pack_sector,
            "pack_size": edit.pack_size,
            "pack_sha256": edit.pack_sha256,
            "pack_offset": edit.pack_offset,
            "absolute_span_offset": edit.absolute,
            "retail_span_sha256": edit.retail_span_sha256,
        },
        "replacement": {
            "span_size": edit.replacement_size,
            "span_sha256": edit.replacement_sha256,
            "relative_changed_byte_count": run_count(edit.relative_runs),
            "relative_changed_offsets_u32le_sha256": offset_digest(
                iter_run_offsets(edit.relative_runs), "<I"),
            "relative_changed_runs": edit.relative_runs,
        },
        "import_report": {
            "file_name": edit.import_report_path.name,
            "sha256": edit.import_report_sha256,
        },
        "previews": [
            {"file_name": name, "size": size, "sha256": sha}
            for name, _, size, sha in edit.preview_paths
        ],
    }


def claims_for(edits: list[PreparedEdit]) -> dict[str, Any]:
    kinds = {edit.kind for edit in edits}
    claims: dict[str, Any] = {
        "single_retail_xiso_copy": True,
        "no_intermediate_xiso_copies": True,
        "fixed_span_importers_reused_without_codec_changes": True,
        "all_bytes_outside_union_identical": True,
        "originals_modified": False,
        "runtime_visibility_proved": False,
        "xemu_started": False, "title_executed": False,
        "portme": (
            "PORTME(runtime): capture each edited asset in title before claiming "
            "runtime visibility or a complete playable mod."
        ),
    }
    if "live_face" in kinds:
        claims["live_face_shape_geometry_modified"] = False
    if "create_team_field_art" in kinds:
        claims["create_team_field_art_is_static_live_field_resource"] = True
        claims["create_team_menu_or_team_select_imagery_modified"] = False
    if "team_identity" in kinds or ROSTER_TEAM_PROVIDER_KIND in kinds:
        claims.update({
            "team_identity_fixed_size_strings_only": True,
            "team_identity_art_code_modified": False,
            "team_identity_roster_pointer_or_membership_modified": False,
            "team_identity_stadium_modified": False,
            "team_identity_xbe_color_modified": False,
            "team_identity_relocation_or_allocation_modified": False,
        })
    if "player_roster" in kinds or ROSTER_PLAYER_PROVIDER_KIND in kinds:
        roster_edits = [
            edit for edit in edits
            if edit.kind in {"player_roster", ROSTER_PLAYER_PROVIDER_KIND}
        ]
        face_shield_authored = any(
            "face_shield" in edit.target.get("packed_fields", ())
            for edit in roster_edits
        )
        primary_only = all(
            edit.target.get("player_pool", "primary_players")
            == "primary_players"
            for edit in roster_edits
        )
        claims.update({
            "player_roster_primary_table_only": primary_only,
            "player_roster_fixed_size_identity_and_player_word_only": True,
            "player_roster_face_shield_type_modified": face_shield_authored,
            "player_roster_face_shield_is_not_uniform_tint": True,
            "player_roster_loaded_save_may_override_disc_seed": True,
            "player_roster_team_membership_modified": False,
            "player_roster_team_count_modified": False,
            "player_roster_serialized_pointer_modified": False,
            "player_roster_position_modified": False,
            "player_roster_face_id_modified": False,
            "player_roster_ratings_modified": False,
            "player_roster_all_other_bits_modified": False,
            "player_roster_save_container_modified": False,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
        if not face_shield_authored:
            claims["player_roster_fixed_size_identity_and_jersey_only"] = True
    if kinds & ROSTER_REPORT_FREE_KINDS:
        claims.update({
            "roster_text_user_source_derived_catalog": True,
            "roster_text_sparse_project_contains_only_user_changes": True,
            "roster_text_shorter_strings_zero_fill_existing_allocation": True,
            "historical_roster_resources_supported": True,
        })
    if PLAY_ROUTE_KIND in kinds:
        claims.update({
            "play_assignment_route_same_book_stock_donor_only": True,
            "play_assignment_route_descriptor_and_relative_pointer_only": True,
            "play_assignment_route_existing_node_chains_reused": True,
            "play_assignment_route_full_source_and_replacement_reparse": True,
            "play_assignment_route_waypoint_semantics_claimed": False,
            "play_assignment_route_opcode_or_slot_role_semantics_claimed": False,
            "play_assignment_route_custom_save_container_modified": False,
            "public_project_contains_retail_play_bytes": False,
        })
    if UNIFORM_EQUIPMENT_KIND in kinds:
        independent_equipment = any(
            edit.kind == UNIFORM_EQUIPMENT_KIND and edit.target.get("format") == "P8 independent mip chains"
            for edit in edits
        )
        claims.update({
            "uniform_equipment_fixed_tset_spans_only": True,
            "fixed_span_importers_reused_without_codec_changes": not independent_equipment,
            "uniform_equipment_selected_palettes_only": not independent_equipment,
            "uniform_equipment_shared_indices_preserved": True,
            "uniform_equipment_unselected_siblings_preserved": True,
            "uniform_equipment_independent_chains_requested": independent_equipment,
            "uniform_equipment_vc_lz_format_preserved": True,
        })
    if UNIVERSAL_FIXED_TEXT_KIND in kinds:
        claims.update({
            "universal_text_fixed_utf16le_allocations_only": True,
            "universal_text_strg_aliases_edit_together": True,
            "universal_text_situ_display_fields_only": True,
            "universal_text_situ_team_selectors_modified": False,
            "universal_text_situ_scenario_or_unlock_logic_modified": False,
            "universal_text_credit_event_types_modified": False,
            "universal_text_trivia_answer_keys_modified": False,
            "universal_text_pointers_or_resource_sizes_modified": False,
            "public_project_schema_exposes_raw_offsets": False,
            "public_project_contains_original_text_or_bytes": False,
        })
    if MENU_BACK_AUDIO_KIND in kinds:
        claims.update({
            "menu_back_audio_fixed_audo_slot_only": True,
            "menu_back_audio_user_supplied_pcm_input": True,
            "menu_back_audio_wrapper_and_metadata_preserved": True,
            "generic_audio_replacement_proved": False,
            "audio_runtime_visibility_proved": False,
        })
    if AUDO_AUDIO_KIND in kinds:
        claims.update({
            "standalone_audo_exact_distinct_physical_slots_only": True,
            "standalone_audo_user_supplied_pcm_input": True,
            "standalone_audo_wrapper_and_metadata_preserved": True,
            "standalone_audo_semantic_aliases_expand_writes": False,
            "standalone_audo_semantic_cue_identity_proved": False,
            "standalone_audo_runtime_selector_ownership_proved": False,
            "standalone_audo_runtime_visibility_proved": False,
            "standalone_audo_public_project_contains_retail_audio": False,
        })
    if AUSB_AUDIO_KIND in kinds:
        claims.update({
            "streaming_ausb_fixed_allocations_only": True,
            "streaming_ausb_user_supplied_pcm_input": True,
            "streaming_ausb_one_or_two_pack_spans_only": True,
            "streaming_ausb_physical_aliases_change_together": True,
            "streaming_ausb_identical_alias_edits_deduplicated": True,
            "streaming_ausb_divergent_alias_edits_rejected": True,
            "streaming_ausb_private_source_fingerprints_serialized": False,
            "streaming_ausb_public_project_contains_retail_audio": False,
            "streaming_ausb_runtime_visibility_proved": False,
        })
    if "player_portrait" in kinds:
        claims.update({
            "player_portrait_numeric_roster_portrait_only": True,
            "player_portrait_cross_pack_segments_proved": True,
            "player_portrait_action_photo_family_modified": False,
            "player_portrait_live_3d_face_family_modified": False,
            "player_portrait_wrapper_descriptor_system_bytes_preserved": True,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if CRIB_TEAM_PHOTO_KIND in kinds:
        claims.update({
            "crib_team_photo_fixed_slot_only": True,
            "crib_team_photo_all_five_p8_mips_regenerated": True,
            "crib_team_photo_wrapper_descriptor_and_system_preserved": True,
            "crib_team_photo_post_span_padding_preserved": True,
            "crib_team_photo_compact_catalog_contains_retail_bytes": False,
            "crib_team_photo_roster_portrait_modified": False,
            "crib_team_photo_live_face_modified": False,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if CRIB_STANDALONE_TEXTURE_KIND in kinds:
        claims.update({
            "crib_standalone_all_114_raw_item_p8_allocations": True,
            "crib_standalone_all_68_vclz_texture_allocations": True,
            "crib_standalone_complete_declared_mip_chains_regenerated": True,
            "crib_standalone_reflection_pre_palette_gap_preserved": True,
            "crib_standalone_ticker_src_row_major_vc_p8_linear": True,
            "crib_standalone_fixed_physical_extents_only": True,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if CRIB_SCENE_TEXTURE_KIND in kinds:
        claims.update({
            "crib_scene_texture_all_188_surfaces_across_36_scenes": True,
            "crib_scene_texture_fixed_p8_scne_spans_only": True,
            "crib_scene_texture_complete_mip_chains_regenerated": True,
            "crib_scene_texture_same_scene_edits_composed_once": True,
            "crib_scene_texture_decoded_geometry_and_other_textures_preserved": True,
            "crib_scene_texture_opaque_tail_preserved_from_user_source": True,
            "crib_scene_texture_other_electronics_targets_editable": True,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if CRIB_SCENE_GEOMETRY_KIND in kinds:
        claims.update({
            "crib_geometry_ten_exactly_owned_meshes_across_seven_scenes": True,
            "crib_geometry_same_count_position_components_only": True,
            "crib_geometry_float3_and_proved_normshort3_inverse_only": True,
            "crib_geometry_topology_validated_equivalent_before_import": True,
            "crib_geometry_source_uv_material_collision_indices_normals_preserved": True,
            "crib_geometry_same_scene_textures_composed_before_compression": True,
            "crib_geometry_source_vclz_tier_replayed_with_bounded_fallback": True,
            "crib_geometry_fixed_scne_allocation_preserved": True,
            "crib_geometry_arbitrary_model_replacement": False,
            "crib_geometry_runtime_visibility_proved": False,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if SCOREBUG_TEXTURE_KIND in kinds:
        claims.update({
            "scorebug_texture_fixed_p8_span_only": True,
            "scorebug_scene_geometry_or_behavior_modified": False,
            "scorebug_digital_font_may_have_shared_ui_consumers": True,
            "scorebug_typed_importer_reused": True,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if STADIUM_TEXTURE_KIND in kinds:
        claims.update({
            "stadium_texture_source_resolved_p8_fixed_scne_spans_only": True,
            "stadium_texture_complete_mip_chains_regenerated": True,
            "stadium_texture_same_scene_edits_composed_before_compression": True,
            "stadium_texture_all_linked_material_surfaces_change_together": True,
            "stadium_texture_geometry_or_collision_modified": False,
            "stadium_texture_non_p8_or_cross_pack_writer_proved": False,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    if STADIUM_GEOMETRY_KIND in kinds:
        claims.update({
            "stadium_geometry_same_count_position_lanes_only": True,
            "stadium_geometry_topology_validated_equivalent_before_import": True,
            "stadium_geometry_source_uv_material_collision_bytes_preserved": True,
            "stadium_geometry_same_scene_textures_composed_before_compression": True,
            "stadium_geometry_fixed_scne_allocation_preserved": True,
            "stadium_geometry_runtime_visibility_proved": False,
            "public_project_schema_exposes_raw_offsets": False,
            "speculative_executable_or_gameplay_patch_applied": False,
        })
    return claims


def verify_prepared_pins(project: ProjectFile, prepared: PreparedProject,
                         index_pin: ownership.PinnedLargeFile,
                         inventory_pin: ownership.PinnedLargeFile) -> None:
    current = project.path.stat(follow_symlinks=False)
    require((current.st_dev, current.st_ino, current.st_size) ==
            (*project.identity, len(project.payload)) and
            project.path.read_bytes() == project.payload,
            "project changed during workflow")
    input_indices = project_input_indices(project)
    for pin in prepared.input_pins.values():
        with _naming_project_edits(project, input_indices.get(pin.path, [])):
            verify_input_pin(pin)
    for kind, pin in prepared.report_pins.items():
        verify_input_pin(pin)
    ownership.verify_large_pin(index_pin, "canonical extracted pack 0")
    ownership.verify_large_pin(inventory_pin, "canonical chunk inventory")


def copy_artifacts(prepared: PreparedProject, artifact_dir: Path) \
        -> tuple[ownership.OwnedPath, list[ownership.OwnedPath]]:
    os.mkdir(artifact_dir, 0o755)
    root = ownership.track_existing(artifact_dir, True)
    files: list[ownership.OwnedPath] = []
    try:
        for edit in prepared.edits:
            with _naming_prepared_edit(edit):
                for source in [edit.import_report_path,
                               *[item[1] for item in edit.preview_paths]]:
                    payload = source.read_bytes()
                    files.append(ownership.exclusive_copy(
                        artifact_dir / source.name, payload, root))
        ownership.assert_owned_tree(root, files, [])
        return root, files
    except Exception:
        ownership.cleanup_owned(files, [root])
        raise


@_diagnose_phase("loading the project")
def build(project_path: Path, source_path: Path, output_path: Path,
          manifest_path: Path, artifact_dir_path: Path,
          index_path: Path = DEFAULT_INDEX,
          inventory_path: Path = DEFAULT_INVENTORY,
          source_cache_root: Path | None = None,
          exact_inventory_path: Path | None = None,
          containment_inventory_path: Path | None = None,
          compile_cache_root: Path | None = None) -> dict[str, Any]:
    started = time.monotonic()
    def phase(name):
        nonlocal started
        now = time.monotonic()
        print(f"NFL2K5_BUILD_PHASE {name} seconds={now - started:.6f}", flush=True)
        started = now
        _BUILD_PHASE.set({
            "source_validation": "compiling project edits",
            "compile": "checking edits against the source disc",
            "bind_source": "copying the source disc",
            "copy": "writing project edits",
            "write_spans": "checking the directory and saving receipts",
            "artifacts_and_directory": "checking all disc bytes",
            "full_identity_check": "saving the build receipt",
        }[name])
    project = read_project(project_path)
    _BUILD_PHASE.set("validating the source and build paths")
    output = common.canonical_new_path(output_path)
    manifest = common.canonical_new_path(manifest_path)
    artifact_dir = artifact_dir_path.parent.resolve(strict=True) / artifact_dir_path.name
    # Say which path is the problem.  This used to be a single message naming
    # three conditions and identifying none of them, which is a poor way to fail
    # after a user has already loaded and edited a 6.3 GB disc -- and it fires
    # easily, because --artifact-dir is a required argument that must NOT already
    # exist, so the obvious "make the directory first" reflex triggers it.
    _named_outputs = (("output XISO", output), ("manifest", manifest),
                      ("artifact directory", artifact_dir))
    for _label, _path in _named_outputs:
        require(_path.name not in {"", ".", ".."},
                f"the {_label} path has no usable filename: {_path}")
    for _label, _path in _named_outputs:
        require(not _path.exists(),
                f"the {_label} already exists: {_path}. Build never overwrites, "
                "so choose a new path or move that one aside.")
    require(len({output, manifest, artifact_dir}) == 3,
            "the output XISO, manifest and artifact directory must be three "
            f"different paths; got {output}, {manifest}, {artifact_dir}")

    index_pin = ownership.pin_large_file(
        index_path, "canonical extracted pack 0", INDEX_SIZE, INDEX_SHA256)
    inventory_pin: ownership.PinnedLargeFile | None = None
    reports: dict[str, InputPin] = {}
    source_fd: int | None = None
    output_owned: common.OwnedFile | None = None
    manifest_owned: common.OwnedFile | None = None
    artifacts_root: ownership.OwnedPath | None = None
    artifact_files: list[ownership.OwnedPath] = []
    prepared: PreparedProject | None = None
    success = False
    try:
        inventory_pin = ownership.pin_large_file(
            inventory_path, "canonical chunk inventory",
            INVENTORY_SIZE, INVENTORY_SHA256)
        reports = pin_reports({edit["kind"] for edit in project.value["edits"]})
        source, source_fd, source_identity, source_sha, entries, directory, xbe = \
            validate_source(source_path, hash_image=False)
        source_snapshot = file_snapshot(source_fd)
        phase("source_validation")
        audio_controls = {
            value.expanduser().absolute()
            for value in (
                source_cache_root,
                exact_inventory_path,
                containment_inventory_path,
            )
            if value is not None
        }
        fixed = {project.path, source, output, manifest, artifact_dir,
                 index_pin.path, inventory_pin.path,
                 *[pin.path for pin in reports.values()], *audio_controls}
        require(len(fixed) == 7 + len({pin.path for pin in reports.values()})
                + len(audio_controls),
                "workflow control/output paths alias")
        prepared = prepare_project(
            project, index_pin, inventory_pin, reports, output.parent, source_fd,
            entries, source_cache_root, exact_inventory_path,
            containment_inventory_path, compile_cache_root=compile_cache_root)
        phase("compile")
        require(not (fixed & set(prepared.input_pins)),
                "a project PNG aliases a control/output path")
        ownership.assert_owned_tree(prepared.temp_root, prepared.temp_files, [])
        bind_prepared_to_source(prepared, source_fd, entries)
        phase("bind_source")

        # The build copies the user's container and patches it in place, so
        # every length here is the size of THEIR file. Using the project's own
        # EXPECTED_XISO_SIZE truncated or over-read any legal dump packaged
        # differently, which is why Build refused images that had loaded fine.
        source_size = os.fstat(source_fd).st_size
        output_owned = common.reserve_file(output)
        require(output_owned.identity != source_identity, "output XISO aliases source")
        # One pass: the source is read and hashed once, each block is written
        # with the selected spans already substituted and hashed as written.
        hashes = copy_and_hash(source_fd, output_owned.descriptor, source_size, prepared.edits)
        copy_method = hashes["copy_method"]
        phase("copy")
        # The output's snapshot is taken here, after its last write, so the
        # gate below spans the span readback and the manifest commit.
        output_snapshot = file_snapshot(output_owned.descriptor)
        phase("write_spans")
        output_entries, output_directory = common.parse_xdvdfs(
            output_owned.descriptor, source_size)
        require(output_entries == entries and output_directory == directory and
                common.sha256_fd(output_owned.descriptor, xbe.byte_offset, xbe.size) ==
                common.EXPECTED_XBE_SHA256,
                "output XDVDFS tree/default.xbe changed")
        verify_prepared_pins(project, prepared, index_pin, inventory_pin)

        artifacts_root, artifact_files = copy_artifacts(prepared, artifact_dir)
        artifact_hashes = {
            item.path.name: file_digest(item.path) for item in artifact_files
        }
        expected_artifacts = {
            edit.import_report_path.name: edit.import_report_sha256
            for edit in prepared.edits
        }
        for edit in prepared.edits:
            expected_artifacts.update({name: sha for name, _, _, sha in edit.preview_paths})
        require(artifact_hashes == expected_artifacts,
                "final artifact copies differ from prepared artifacts")
        ownership.assert_owned_tree(artifacts_root, artifact_files, [])
        verify_prepared_pins(project, prepared, index_pin, inventory_pin)
        phase("artifacts_and_directory")
        # The manifest's byte-identity claim covers every gap, including the
        # padding outside filesystem entries: the copy pass hashed the source
        # as it read it and the output as it wrote it. Only the selected spans
        # are read back here; compile, copy and artifact checks are finished.
        union = prove_written_spans(source_fd, output_owned.descriptor, source_size,
                                    prepared.edits, hashes)
        source_sha = union["source_sha256"]
        require(common.path_identity(source) == source_identity,
                "source or output changed before final manifest commit")
        # The snapshots span the whole build, and this is a fail-fast gate: a
        # change-time-only move is settled by hashing the file again against
        # the copy pass's hash, and the receipt records what the gate saw.
        # On Windows an unmoved change time proves nothing (st_ctime is the
        # creation time), so the binding proof is the verifier's unconditional
        # hash of the output against this receipt, before anything is
        # published. Hashing here as well would cost two more full reads of
        # every build to cover only the moment between the copy pass and this
        # line; anything earlier is already inside the copy pass's own hashes.
        source_snapshot = snapshot_if_unchanged(
            source_fd, source_snapshot, union["source_sha256"])
        output_snapshot = snapshot_if_unchanged(
            output_owned.descriptor, output_snapshot, union["output_sha256"])
        require(source_snapshot is not None and
                output_snapshot is not None and
                common.owned_path_matches(output_owned),
                "source or output changed before final manifest commit")
        phase("full_identity_check")

        result: dict[str, Any] = {
            "schema": BUILD_SCHEMA,
            "written_receipt": {
                "version": 1,
                "source_stat": source_snapshot,
                "output_stat": output_snapshot,
                "inputs": {str(path): pin.sha256 for path, pin in prepared.input_pins.items()},
            },
            "project": {
                "path": str(project.path), "size": len(project.payload),
                "sha256": digest(project.payload),
                "purpose": project.value["purpose"],
                "edit_count": len(project.value["edits"]),
                "includes": project_includes(project),
            },
            "source": {
                "path": str(source), "size": source_size,
                "sha256_before": source_sha,
                "sha256_after": union["source_sha256"],
                "device": source_identity[0], "inode": source_identity[1],
                "opened_read_only": True, "modified": False,
            },
            "canonical_inputs": {
                "index": {"path": str(index_pin.path), "size": INDEX_SIZE,
                          "sha256": INDEX_SHA256},
                "inventory": {"path": str(inventory_pin.path),
                              "size": INVENTORY_SIZE,
                              "sha256": INVENTORY_SHA256},
                "compatibility_reports": {
                    kind: stable_report_pin_record(kind, pin)
                    for kind, pin in sorted(reports.items())
                },
            },
            "edits": [stable_edit_record(edit) for edit in prepared.edits],
            "kept_retail": list(prepared.kept_retail),
            "output": {
                "xiso_path": str(output), "xiso_size": source_size,
                "xiso_sha256": union["output_sha256"],
                "device": output_owned.identity[0], "inode": output_owned.identity[1],
                "copy_method": copy_method, "exclusively_created": True,
                "manifest_path": str(manifest),
                "artifact_directory": str(artifact_dir),
                "artifact_file_count": len(artifact_files),
                "artifact_sha256": dict(sorted(artifact_hashes.items())),
            },
            "xdvdfs": {**directory, "file_count": 19,
                       "tree_identical_after_patch": True,
                       "all_sector_extents_preserved": True,
                       "default_xbe_sha256": common.EXPECTED_XBE_SHA256},
            "patch": union,
            "claims": claims_for(prepared.edits),
        }
        manifest_owned = common.reserve_file(manifest)
        common.write_owned_json(manifest_owned, result)
        require(common.owned_path_matches(output_owned) and
                common.owned_path_matches(manifest_owned) and
                ownership.owned_matches(artifacts_root),
                "final output ownership changed")
        success = True
        return result
    finally:
        if source_fd is not None:
            os.close(source_fd)
        if output_owned is not None:
            os.close(output_owned.descriptor)
        if manifest_owned is not None:
            os.close(manifest_owned.descriptor)
        if inventory_pin is not None:
            os.close(inventory_pin.descriptor)
        os.close(index_pin.descriptor)
        if prepared is not None:
            leftovers = ownership.cleanup_owned(prepared.temp_files, [prepared.temp_root])
            if leftovers and success:
                # Never recurse into a pathname whose identity changed.
                success = False
                common.unlink_if_owned(manifest_owned)
                common.unlink_if_owned(output_owned)
                if artifacts_root is not None:
                    ownership.cleanup_owned(artifact_files, [artifacts_root])
                raise ProjectError(f"owned temporary cleanup incomplete: {leftovers}")
        if not success:
            common.unlink_if_owned(manifest_owned)
            common.unlink_if_owned(output_owned)
            if artifacts_root is not None:
                ownership.cleanup_owned(artifact_files, [artifacts_root])


def read_build_manifest(path: Path) \
        -> tuple[Path, bytes, dict[str, Any], tuple[int, int]]:
    resolved, payload, identity = read_regular_bounded(
        path, 512 * 1024 * 1024, "build manifest")
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ProjectError("build manifest is invalid JSON") from exc
    # ``kept_retail`` (beta-63.1) is optional so manifests written before it
    # existed still verify; a build always writes it, possibly empty.
    require(isinstance(value, dict) and payload == canonical_json(value) and
            set(value) - {"kept_retail", "written_receipt"} == {
                "schema", "project", "source", "canonical_inputs",
                "edits", "output", "xdvdfs", "patch", "claims"} and
            isinstance(value.get("kept_retail", []), list) and
            value.get("schema") == BUILD_SCHEMA,
            "build manifest schema/canonical encoding mismatch")
    return resolved, payload, value, identity


def verify_artifacts(path: Path, expected: dict[str, str]) \
        -> tuple[Path, tuple[int, int]]:
    supplied = path.lstat()
    require(stat.S_ISDIR(supplied.st_mode) and not stat.S_ISLNK(supplied.st_mode),
            "artifact directory must be a non-symlink directory")
    resolved = path.resolve(strict=True)
    identity = (supplied.st_dev, supplied.st_ino)
    current = resolved.stat(follow_symlinks=False)
    require(stat.S_ISDIR(current.st_mode) and
            (current.st_dev, current.st_ino) == identity,
            "artifact directory pathname changed")
    require({child.name for child in resolved.iterdir()} == set(expected),
            "artifact directory file set differs from build manifest")
    for name, sha in expected.items():
        child = resolved / name
        _, payload, _ = read_regular_bounded(
            child, 512 * 1024 * 1024, f"artifact {name}")
        require(digest(payload) == sha, f"artifact changed: {name}")
    current = resolved.stat(follow_symlinks=False)
    require((current.st_dev, current.st_ino) == identity and
            {child.name for child in resolved.iterdir()} == set(expected),
            "artifact directory changed during verification")
    return resolved, identity


def load_historical_import_reports(
    manifest: dict[str, Any], artifact_dir: Path,
    expected_artifacts: dict[str, str],
) -> dict[int, dict[str, Any]]:
    """Read the canonical per-span receipts authorized by an old manifest."""

    edits = manifest.get("edits")
    require(isinstance(edits, list),
            "build manifest historical edit ledger is invalid")
    result: dict[int, dict[str, Any]] = {}
    for expected_order, edit in enumerate(edits):
        require(isinstance(edit, dict) and edit.get("order") == expected_order,
                "build manifest historical edit orders are invalid")
        receipt = edit.get("import_report")
        require(
            isinstance(receipt, dict)
            and set(receipt) == {"file_name", "sha256"}
            and type(receipt.get("file_name")) is str
            and Path(receipt["file_name"]).name == receipt["file_name"]
            and type(receipt.get("sha256")) is str
            and expected_artifacts.get(receipt["file_name"])
            == receipt["sha256"],
            f"historical import receipt ledger is invalid at span {expected_order}",
        )
        _, payload, _ = read_regular_bounded(
            artifact_dir / receipt["file_name"], 512 * 1024 * 1024,
            f"historical import receipt {receipt['file_name']}",
        )
        try:
            value = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ProjectError(
                f"historical import receipt is invalid JSON: "
                f"{receipt['file_name']}"
            ) from exc
        require(
            isinstance(value, dict)
            and payload == canonical_json(value)
            and digest(payload) == receipt["sha256"],
            f"historical import receipt changed: {receipt['file_name']}",
        )
        result[expected_order] = value
    return result


def validate_historical_canonical_inputs(
    historical: Any,
    current: dict[str, Any],
    manifest_edits: list[dict[str, Any]],
    import_reports: Mapping[int, dict[str, Any]],
) -> dict[str, Any]:
    """Cross-link old catalog pins to every retained per-span receipt.

    The original catalog files are intentionally not copied into proof bundles;
    they are large derived inventories.  Their exact SHA and size remain in the
    manifest, while each canonical import receipt independently repeats the SHA
    of the catalog that selected its target.  Current catalogs must retain the
    same kind/path set, and the actual importer must still recreate all fields
    outside the provenance record exactly.
    """

    require(
        isinstance(historical, dict)
        and set(historical) == {"index", "inventory", "compatibility_reports"}
        and historical.get("index") == current["index"]
        and historical.get("inventory") == current["inventory"],
        "historical canonical index/inventory pins changed",
    )
    old_reports = historical.get("compatibility_reports")
    new_reports = current["compatibility_reports"]
    require(isinstance(old_reports, dict) and set(old_reports) == set(new_reports),
            "historical compatibility-report kind set changed")
    for kind, current_record in new_reports.items():
        old_record = old_reports.get(kind)
        require(
            isinstance(old_record, dict)
            and set(old_record) == {"path", "size", "sha256"}
            and old_record.get("path") == current_record["path"]
            and type(old_record.get("size")) is int
            and 0 < old_record["size"] <= 512 * 1024 * 1024
            and type(old_record.get("sha256")) is str
            and re.fullmatch(r"[0-9a-f]{64}", old_record["sha256"]) is not None,
            f"historical compatibility-report pin is invalid for {kind}",
        )

    seen: dict[str, str] = {}
    require(len(manifest_edits) == len(import_reports),
            "historical import receipt count differs from edit spans")
    for order, edit in enumerate(manifest_edits):
        kind = edit.get("kind")
        report = import_reports.get(order)
        require(type(kind) is str and isinstance(report, dict),
                f"historical import receipt binding is invalid at span {order}")
        provenance = [
            report[field] for field in HISTORICAL_REPORT_PROVENANCE_FIELDS
            if field in report
        ]
        require(
            len(provenance) == 1
            and isinstance(provenance[0], dict)
            and provenance[0].get("path") == f"$PINNED_REPORT/{kind}"
            and provenance[0].get("sha256")
            == old_reports[kind]["sha256"],
            f"historical import receipt does not bind the {kind} catalog pin",
        )
        previous = seen.setdefault(kind, provenance[0]["sha256"])
        require(previous == provenance[0]["sha256"],
                f"historical import receipts disagree on the {kind} catalog")
    require(set(seen) == set(old_reports),
            "historical import receipts do not cover every catalog kind")
    return historical


def file_snapshot(fd: int) -> list[int]:
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def same_file_apart_from_change_time(current: list[int], recorded: Any) -> bool:
    """Device, inode, size and modification time equal; only st_ctime may differ.

    The change time is the one ``file_snapshot`` field that is neither a
    reliable "this changed" signal nor a reliable "nothing changed" one:

    * POSIX moves it with no byte changed (a chmod, an xattr write, or a
      restored mtime), which refused a beta 72 tester's untouched project.
    * Windows never moves it for a content or metadata change at all, because
      Python reports the file's CREATION time in ``st_ctime`` there
      (deprecated since 3.12 in favour of ``st_birthtime``); software that
      rewrites or restores a file can reset it to something else entirely.

    So it never decides on its own.  Where a full-file SHA-256 exists, the
    hash decides: see :func:`snapshot_proving_sha256`.
    """

    return (isinstance(recorded, list) and len(recorded) == len(current)
            and current[:-1] == recorded[:-1])


def snapshot_proving_sha256(fd: int, recorded: Any,
                            whole_file_sha256: Any) -> list[int] | None:
    """``fd``'s snapshot when its whole file still hashes to its recorded proof.

    The hash is read and compared ALWAYS, not only when a stat field moved.
    On Windows ``st_ctime`` is the creation time, so a same-size rewrite that
    puts the modification time back leaves every stat field identical, and a
    stat-only check accepts the changed bytes without noticing; content, not
    metadata, is what this boundary is allowed to trust.  Device, inode and
    size must still match ``recorded``, and nothing may move across the read.
    """

    current = file_snapshot(fd)
    if not (same_file_apart_from_change_time(current, recorded)
            and isinstance(whole_file_sha256, str) and len(whole_file_sha256) == 64):
        return None
    if common.sha256_fd(fd, 0, current[2]) != whole_file_sha256:
        return None
    after = file_snapshot(fd)
    return after if same_file_apart_from_change_time(after, current) else None


def snapshot_if_unchanged(fd: int, recorded: Any,
                          whole_file_sha256: Any) -> list[int] | None:
    """A fail-fast stat gate for one file this process holds open, else None.

    An identical snapshot passes, and a difference only in the change time is
    settled by hashing the whole file against ``whole_file_sha256`` (the union
    pass of this build).  Any other difference refuses.

    This is a gate, not a proof: on Windows an identical snapshot does not
    establish that the bytes are unchanged (see
    :func:`same_file_apart_from_change_time`).  The content proof every build
    must clear before anything is published is the verifier's unconditional
    :func:`snapshot_proving_sha256` against the receipt.
    """

    current = file_snapshot(fd)
    if current == recorded:
        return current
    if not (same_file_apart_from_change_time(current, recorded)
            and isinstance(whole_file_sha256, str) and len(whole_file_sha256) == 64):
        return None
    if common.sha256_fd(fd, 0, current[2]) != whole_file_sha256:
        return None
    after = file_snapshot(fd)
    return after if same_file_apart_from_change_time(after, current) else None


@_diagnose_phase("checking written edits against the build receipt")
def verify_written(project_path: Path, source_path: Path, output_path: Path,
                   manifest_path: Path, artifact_dir_path: Path,
                   receipt_sha256: str) -> dict[str, Any]:
    """Check the receipt returned by this build, without rerunning a compiler.

    The receipt hash is passed over the builder's stdout by the parent service;
    it is not taken from the mutable manifest itself. The full byte-identity
    proof was made once in build(). File snapshots bind that proof to this
    independently opened span/directory readback and to one full read of the
    output, the only 6 GB pass this process makes, before publication.
    For an unrelated/historical manifest use verify(), which reconstructs it.
    """
    resolved, payload, manifest, manifest_identity = read_build_manifest(manifest_path)
    require(digest(payload) == receipt_sha256, "build receipt hash changed")
    receipt = manifest.get("written_receipt", {})
    require(receipt.get("version") == 1, "build has no written-span receipt")
    project = read_project(project_path)
    require(manifest["project"]["sha256"] == digest(project.payload)
            and manifest["project"]["path"] == str(project.path), "project changed after build")
    pins = pin_project_inputs(project)
    input_indices = project_input_indices(project)
    require({str(path) for path in pins} == set(receipt["inputs"]), "project input list changed after build")
    for path, pin in pins.items():
        with _naming_project_edits(project, input_indices[path]):
            require(pin.sha256 == receipt["inputs"][str(path)], "project input changed after build")
    artifacts, artifact_identity = verify_artifacts(
        artifact_dir_path, manifest["output"]["artifact_sha256"])
    fds = []
    seen = []
    try:
        for path, record, snapshot_key, whole_file_sha256 in (
                (source_path, manifest["source"], "source_stat",
                 manifest["source"].get("sha256_before")),
                (output_path, manifest["output"], "output_stat",
                 manifest["output"].get("xiso_sha256"))):
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                    "source/output must be non-symlink regular files")
            path = path.resolve(strict=True)
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                         | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
            fds.append(fd)
            require(str(path) == record.get("path", record.get("xiso_path"))
                    and common.path_identity(path) == common.fd_identity(fd),
                    "source/output changed since the full build check")
            # A fail-fast stat gate only. The content proof for both files is
            # the unconditional whole-file hash at the end of this function,
            # so a change-time-only difference passes here without a read.
            snapshot = file_snapshot(fd)
            require(same_file_apart_from_change_time(snapshot, receipt[snapshot_key]),
                    "source/output changed since the full build check")
            seen.append(snapshot)
        source_fd, output_fd = fds
        source_seen, output_seen = seen
        source_entries, directory = common.parse_xdvdfs(source_fd, os.fstat(source_fd).st_size)
        output_entries, output_directory = common.parse_xdvdfs(output_fd, os.fstat(output_fd).st_size)
        require(source_entries == output_entries and directory == output_directory
                and all(manifest["xdvdfs"].get(k) == v for k, v in directory.items()),
                "written output directory changed")
        xbe = output_entries["default.xbe"]
        require(common.sha256_fd(output_fd, xbe.byte_offset, xbe.size)
                == manifest["xdvdfs"]["default_xbe_sha256"], "written default.xbe changed")
        ranges = []
        changed = 0
        offsets = hashlib.sha256()
        edit_indices = project_edit_indices(project.value["edits"])
        for edit in sorted(manifest["edits"], key=lambda row: row["target"]["absolute_span_offset"]):
            recorded = edit["project_edit"]
            indices = edit_indices(recorded)
            with _naming_project_edits(project, indices):
                target, replacement = edit["target"], edit["replacement"]
                pack = output_entries[target["pack_path"].casefold()]
                start, size = target["absolute_span_offset"], replacement["span_size"]
                require(start == pack.byte_offset + target["pack_offset"]
                        and size > 0 and start >= pack.byte_offset
                        and start + size <= pack.byte_offset + pack.size,
                        "written span is outside its pack")
                ranges.append((start, start + size, edit["selector"]))
                before = common.read_exact(source_fd, start, size)
                after = common.read_exact(output_fd, start, size)
                require(digest(before) == target["retail_span_sha256"]
                        and digest(after) == replacement["span_sha256"], "written span hash changed")
                runs = difference_runs(before, after)
                require(runs == replacement["relative_changed_runs"], "written span change ledger differs")
                for offset in iter_run_offsets(runs, start):
                    offsets.update(struct.pack("<Q", offset))
                    changed += 1
        require_non_overlapping_ranges(ranges)
        require(changed == manifest["patch"]["changed_byte_count"] and
                offsets.hexdigest() == manifest["patch"]["changed_offsets_u64le_sha256"],
                "written union ledger differs")
        for pin in pins.values():
            with _naming_project_edits(project, input_indices[pin.path]):
                verify_input_pin(pin)
        # The content proof, and the last thing between this build and
        # publication: the output is hashed in full and must equal what the
        # build recorded, whatever its stat fields say. Nothing that reached
        # this point on a stat comparison alone is published on the strength of
        # it, on any platform. The source is not read again (beta 74): the
        # build hashed it once as it copied it, held it on a read-only
        # descriptor with an identity distinct from the output's, and this
        # process has just matched its identity and size against that receipt.
        # Re-reading 6 GB here could only detect another program rewriting the
        # source between the two processes, which the published output does
        # not depend on; a historical Verify still reconstructs from the source.
        require(same_file_apart_from_change_time(file_snapshot(source_fd), source_seen)
                and snapshot_proving_sha256(output_fd, output_seen,
                                            manifest["output"].get("xiso_sha256")) is not None
                and common.path_identity(source_path) == common.fd_identity(source_fd)
                and common.path_identity(output_path) == common.fd_identity(output_fd)
                and common.path_identity(resolved) == manifest_identity
                and file_digest(resolved) == receipt_sha256
                and common.path_identity(artifacts) == artifact_identity,
                "build files changed during receipt verification")
        return {"schema": VERIFY_SCHEMA, "edit_count": manifest["project"]["edit_count"],
                "span_count": len(ranges), "changed_byte_count": changed,
                "output_sha256": manifest["output"]["xiso_sha256"],
                "written_spans_verified": True, "full_identity_checked_during_build": True,
                "union_spans_reconstructed_from_pinned_importers": False,
                "virtual_output_reconstructed": False, "runtime_visibility_proved": False}
    finally:
        for fd in fds:
            os.close(fd)


def verify(project_path: Path, source_path: Path, output_path: Path,
           manifest_path: Path, artifact_dir_path: Path,
           index_path: Path = DEFAULT_INDEX,
           inventory_path: Path = DEFAULT_INVENTORY,
           source_cache_root: Path | None = None,
           exact_inventory_path: Path | None = None,
           containment_inventory_path: Path | None = None,
           virtual_output: bool = False) -> dict[str, Any]:
    project = read_project(project_path)
    manifest_resolved, manifest_payload, manifest, manifest_identity = \
        read_build_manifest(manifest_path)
    expected_artifacts = manifest.get("output", {}).get("artifact_sha256")
    require(isinstance(expected_artifacts, dict) and
            all(type(name) is str and type(sha) is str
                for name, sha in expected_artifacts.items()),
            "build manifest artifact ledger is invalid")
    artifact_resolved, artifact_identity = verify_artifacts(
        artifact_dir_path, expected_artifacts)
    historical_import_reports = (
        load_historical_import_reports(
            manifest, artifact_resolved, expected_artifacts
        )
        if virtual_output else None
    )
    reports = pin_reports({edit["kind"] for edit in project.value["edits"]})
    index_pin = ownership.pin_large_file(
        index_path, "canonical extracted pack 0", INDEX_SIZE, INDEX_SHA256)
    inventory_pin: ownership.PinnedLargeFile | None = None
    source_fd: int | None = None
    output_fd: int | None = None
    prepared: PreparedProject | None = None
    try:
        inventory_pin = ownership.pin_large_file(
            inventory_path, "canonical chunk inventory",
            INVENTORY_SIZE, INVENTORY_SHA256)
        # The union pass below hashes the whole source; a second full read
        # here proved nothing more (beta 74).
        source, source_fd, source_identity, _, entries, directory, xbe = \
            validate_source(source_path, hash_image=False)
        # The user's container size, never the project's own -- see build().
        source_size = os.fstat(source_fd).st_size
        output_identity: tuple[int, int] | None = None
        if virtual_output:
            output = absent_virtual_output_path(output_path)
        else:
            output_supplied = output_path.lstat()
            require(stat.S_ISREG(output_supplied.st_mode) and
                    not stat.S_ISLNK(output_supplied.st_mode),
                    "output XISO must be a non-symlink regular file")
            output = output_path.resolve(strict=True)
            output_fd = os.open(
                output,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0),
            )
            output_info = os.fstat(output_fd)
            output_identity = common.fd_identity(output_fd)
            require(stat.S_ISREG(output_info.st_mode) and
                    output_info.st_size == source_size and
                    output_identity == (output_supplied.st_dev,
                                        output_supplied.st_ino) and
                    common.path_identity(output) == output_identity and
                    output_identity != source_identity,
                    "output XISO identity/type/size mismatch")

        prepared = prepare_project(
            project, index_pin, inventory_pin, reports, manifest_resolved.parent,
            source_fd, entries, source_cache_root, exact_inventory_path,
            containment_inventory_path, historical_import_reports, use_compile_cache=False)
        ownership.assert_owned_tree(prepared.temp_root, prepared.temp_files, [])
        bind_prepared_to_source(prepared, source_fd, entries)
        if virtual_output:
            validate_virtual_xdvdfs_identity(prepared.edits, entries, xbe)
            union = verify_union_virtual(
                source_fd, source_size, prepared.edits
            )
        else:
            assert output_fd is not None
            union = verify_union(
                source_fd, output_fd, source_size, prepared.edits
            )
            output_entries, output_directory = common.parse_xdvdfs(
                output_fd, source_size)
            require(
                output_entries == entries
                and output_directory == directory
                and common.sha256_fd(
                    output_fd, xbe.byte_offset, xbe.size
                ) == common.EXPECTED_XBE_SHA256,
                "verified output XDVDFS/default.xbe changed",
            )

        source_sha = union["source_sha256"]
        expected_edits = [stable_edit_record(edit) for edit in prepared.edits]
        current_inputs = {
            "index": {"path": str(index_pin.path), "size": INDEX_SIZE,
                      "sha256": INDEX_SHA256},
            "inventory": {"path": str(inventory_pin.path),
                          "size": INVENTORY_SIZE, "sha256": INVENTORY_SHA256},
            "compatibility_reports": {
                kind: stable_report_pin_record(kind, pin)
                for kind, pin in sorted(reports.items())
            },
        }
        expected_inputs = (
            validate_historical_canonical_inputs(
                manifest.get("canonical_inputs"), current_inputs,
                manifest.get("edits", []), historical_import_reports,
            )
            if historical_import_reports is not None else current_inputs
        )
        expected_xdvdfs = {
            **directory, "file_count": 19,
            "tree_identical_after_patch": True,
            "all_sector_extents_preserved": True,
            "default_xbe_sha256": common.EXPECTED_XBE_SHA256,
        }
        expected_claims = claims_for(prepared.edits)
        require(manifest.get("project", {}).get("sha256") == digest(project.payload) and
                manifest.get("project", {}).get("path") == str(project.path) and
                manifest.get("project", {}).get("size") == len(project.payload) and
                manifest.get("project", {}).get("purpose") == project.value["purpose"] and
                manifest.get("project", {}).get("edit_count") ==
                len(project.value["edits"]) and
                manifest.get("source", {}).get("path") == str(source) and
                manifest.get("source", {}).get("size") == source_size and
                manifest.get("source", {}).get("sha256_before") == source_sha and
                manifest.get("source", {}).get("sha256_after") == source_sha and
                manifest.get("source", {}).get("device") == source_identity[0] and
                manifest.get("source", {}).get("inode") == source_identity[1] and
                manifest.get("source", {}).get("opened_read_only") is True and
                manifest.get("source", {}).get("modified") is False and
                manifest.get("canonical_inputs") == expected_inputs and
                manifest.get("edits") == expected_edits and
                manifest.get("kept_retail", []) == list(prepared.kept_retail) and
                manifest.get("output", {}).get("xiso_sha256") == union["output_sha256"] and
                manifest.get("patch") == union and
                manifest.get("xdvdfs") == expected_xdvdfs and
                manifest.get("claims") == expected_claims,
                "build manifest differs from independently reconstructed project proof")
        reconstructed_artifacts = {
            edit.import_report_path.name: edit.import_report_sha256
            for edit in prepared.edits
        }
        for edit in prepared.edits:
            reconstructed_artifacts.update(
                {name: sha for name, _, _, sha in edit.preview_paths})
        require(expected_artifacts == dict(sorted(reconstructed_artifacts.items())),
                "build manifest artifact ledger is forged or stale")
        artifact_resolved_again, artifact_identity_again = verify_artifacts(
            artifact_dir_path, expected_artifacts)
        require(artifact_resolved_again == artifact_resolved and
                artifact_identity_again == artifact_identity,
                "artifact directory changed during reconstruction")
        output_record = manifest.get("output", {})
        expected_output_fields = {
            "xiso_path", "xiso_size", "xiso_sha256", "device", "inode",
            "copy_method", "exclusively_created", "manifest_path",
            "artifact_directory", "artifact_file_count", "artifact_sha256",
        }
        require(
            isinstance(output_record, dict)
            and set(output_record) == expected_output_fields
            and output_record.get("xiso_path") == str(output)
            and output_record.get("xiso_size") == source_size
            and output_record.get("xiso_sha256") == union["output_sha256"]
            and output_record.get("exclusively_created") is True
            and output_record.get("manifest_path") == str(manifest_resolved)
            and output_record.get("artifact_directory") == str(artifact_resolved)
            and output_record.get("artifact_file_count")
            == len(expected_artifacts)
            and output_record.get("artifact_sha256") == expected_artifacts,
            "build manifest output path/content ledger changed",
        )
        if virtual_output:
            historical_device = output_record.get("device")
            historical_inode = output_record.get("inode")
            require(
                type(historical_device) is int and historical_device >= 0
                and type(historical_inode) is int and historical_inode > 0
                and (historical_device, historical_inode) != source_identity
                and output_record.get("copy_method")
                in {"copy_file_range", "pread_pwrite"},
                "build manifest historical output identity ledger changed",
            )
        else:
            assert output_identity is not None
            require(
                output_record.get("device") == output_identity[0]
                and output_record.get("inode") == output_identity[1]
                and output_record.get("copy_method")
                in {"copy_file_range", "pread_pwrite"},
                "build manifest output identity ledger changed",
            )
        verify_prepared_pins(project, prepared, index_pin, inventory_pin)
        manifest_pin = InputPin(
            manifest_resolved, manifest_payload, len(manifest_payload),
            digest(manifest_payload), manifest_identity)
        verify_input_pin(manifest_pin)
        output_stable = (
            absent_virtual_output_path(output_path) == output
            if virtual_output else
            common.path_identity(output) == output_identity
        )
        require(common.path_identity(source) == source_identity and
                output_stable and
                common.path_identity(manifest_resolved) == manifest_identity and
                common.path_identity(artifact_resolved) == artifact_identity,
                "source/output/manifest pathname changed during verification")
        return {
            "schema": VERIFY_SCHEMA,
            "project_sha256": digest(project.payload),
            "manifest_sha256": digest(manifest_payload),
            "source_sha256": source_sha,
            "output_sha256": union["output_sha256"],
            "edit_count": len(project.value["edits"]),
            "span_count": len(prepared.edits),
            "changed_byte_count": union["changed_byte_count"],
            "changed_offsets_u64le_sha256":
                union["changed_offsets_u64le_sha256"],
            "union_spans_reconstructed_from_pinned_importers": True,
            "all_bytes_outside_union_identical": True,
            "xdvdfs_identical": True,
            "default_xbe_unchanged": True,
            "artifacts_match_reconstructed_imports": True,
            "output_materialized": not virtual_output,
            "virtual_output_reconstructed": virtual_output,
            "runtime_visibility_proved": False,
        }
    finally:
        if source_fd is not None:
            os.close(source_fd)
        if output_fd is not None:
            os.close(output_fd)
        if inventory_pin is not None:
            os.close(inventory_pin.descriptor)
        os.close(index_pin.descriptor)
        if prepared is not None:
            ownership.cleanup_owned(prepared.temp_files, [prepared.temp_root])


def validate_only(project_path: Path) -> dict[str, Any]:
    project = read_project(project_path)
    pins = pin_project_inputs(project)
    try:
        kinds: dict[str, int] = {}
        for edit in project.value["edits"]:
            kinds[edit["kind"]] = kinds.get(edit["kind"], 0) + 1
        return {
            "schema": SCHEMA,
            "project_path": str(project.path),
            "project_sha256": digest(project.payload),
            "edit_count": len(project.value["edits"]),
            "kind_counts": dict(sorted(kinds.items())),
            "unique_png_count": len(pins),
            "png_bytes": sum(pin.size for pin in pins.values()),
            "schema_and_png_pins_valid": True,
            "target_compatibility_validated": False,
            "portme": (
                "PORTME(validate): use build or verify to run pinned target selectors and "
                "fixed-span importers; validate alone does not claim target compatibility."
            ),
        }
    finally:
        for pin in pins.values():
            verify_input_pin(pin)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate", help="validate schema and pin PNGs")
    validate_parser.add_argument("--project", required=True, type=Path)
    operation_parsers: dict[str, argparse.ArgumentParser] = {}
    for command in ("build", "verify"):
        item = subparsers.add_parser(command)
        operation_parsers[command] = item
        item.add_argument("--project", required=True, type=Path)
        item.add_argument("--source-xiso", required=True, type=Path)
        item.add_argument("--output-xiso", required=True, type=Path)
        item.add_argument("--manifest", required=True, type=Path)
        item.add_argument("--artifact-dir", required=True, type=Path)
        item.add_argument("--index", type=Path, default=DEFAULT_INDEX)
        item.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
        item.add_argument("--source-cache-root", type=Path)
        item.add_argument("--compile-cache-root", type=Path)
        item.add_argument("--audio-exact-inventory", type=Path)
        item.add_argument("--audio-containment-inventory", type=Path)
    operation_parsers["verify"].add_argument("--receipt-sha256",
        help="verify written spans against the receipt hash returned by this build")
    operation_parsers["verify"].add_argument(
        "--virtual-output", action="store_true",
        help=(
            "verify an explicitly absent historical output by streaming the "
            "pinned source plus reconstructed project spans"
        ),
    )
    args = parser.parse_args()
    try:
        if args.command == "validate":
            result = validate_only(args.project)
        elif args.command == "build":
            result = build(args.project, args.source_xiso, args.output_xiso,
                           args.manifest, args.artifact_dir,
                           args.index, args.inventory,
                           args.source_cache_root,
                           args.audio_exact_inventory,
                           args.audio_containment_inventory,
                           args.compile_cache_root)
        elif args.receipt_sha256:
            require(not args.virtual_output, "a written receipt needs a materialized output")
            result = verify_written(args.project, args.source_xiso, args.output_xiso,
                                    args.manifest, args.artifact_dir, args.receipt_sha256)
        else:
            result = verify(args.project, args.source_xiso, args.output_xiso,
                            args.manifest, args.artifact_dir,
                            args.index, args.inventory,
                            args.source_cache_root,
                            args.audio_exact_inventory,
                            args.audio_containment_inventory,
                            args.virtual_output)
    except (OSError, ValueError, KeyError, TypeError, ModEditorError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        print(json.dumps(result, sort_keys=True))
    elif args.command == "build":
        print(f"NFL2K5_VISUAL_MOD_BUILD_PASS edits={result['project']['edit_count']} "
              f"changed={result['patch']['changed_byte_count']} "
              f"kept_retail={len(result.get('kept_retail', []))} "
              f"sha256={result['output']['xiso_sha256']} "
              f"receipt_sha256={file_digest(args.manifest)} runtime=false")
    else:
        mode = "virtual" if result["virtual_output_reconstructed"] else "materialized"
        print(f"NFL2K5_VISUAL_MOD_VERIFY_PASS mode={mode} "
              f"edits={result['edit_count']} "
              f"changed={result['changed_byte_count']} "
              f"sha256={result['output_sha256']} runtime=false")
    return 0


if __name__ == "__main__":
    # Independent units compile in spawned workers. A frozen Windows
    # executable must hand its re-launched children to multiprocessing here,
    # before any argument parsing; everywhere else this is a no-op.
    import multiprocessing
    multiprocessing.freeze_support()
    raise SystemExit(main())
