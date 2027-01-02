#!/usr/bin/env python3
"""Exercise the clean v1 product runtime dependency closure."""

from __future__ import annotations

import ast
import csv
from dataclasses import fields, replace
import hashlib
import importlib
import inspect
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import wave


# A successful clean-stage probe must not mutate the staged application tree.
# Disable local bytecode publication before any product or tool module is
# imported; the post-runtime release gate treats every ``__pycache__`` as an
# undeclared build artifact.
sys.dont_write_bytecode = True


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
REPORTS = ROOT / "reports/assets"
# Several legacy target adapters intentionally use release-root-relative default
# catalog paths.  Anchor the probe to its own extracted tree so invoking this
# script from any caller directory cannot borrow workspace files or fail merely
# because the shell started elsewhere.
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

REQUIRED_REPORTS = frozenset(
    {
        "nfl2k5_jersey_tset_compatibility.json",
        "nfl2k5_sleeve_tset_compatibility.json",
        "nfl2k5_pants_tset_compatibility.json",
        "nfl2k5_live_helmet_txtr_compatibility.json",
        "nfl2k5_live_numbers_nameplate_compatibility.json",
        "nfl2k5_team_select_card_inventory.json",
        "nfl2k5_player_portrait_compatibility.json",
        "nfl2k5_live_face_texture_compatibility.json",
        "nfl2k5_create_team_field_art_inventory.json",
        "scorebug_presentation_audit.json",
        "nfl2k5_audo_import_capacity.json",
        "nfl2k5_audo_family_labels.json",
        "nfl2k5_p8_texture_inventory.json",
        "menu_state_trace.json",
        "nfl_main_menu_live_state.json",
        "uniform_texture_sharing.v2.json",
    }
)
PRIVATE_INVENTORY = "nfl2k5_resource_chunks_v2.json"
COMPACT_CRIB = ROOT / "mod_editor/data/nfl2k5_crib_catalog.v1.json"
COMPACT_UNIFORM_EQUIPMENT = (
    ROOT / "mod_editor/data/nfl2k5_uniform_equipment_export_catalog.v1.json"
)
STADIUM_GEOMETRY_CATALOG = (
    ROOT / "reports/specs/nfl2k5_stadium_static_target_catalog.v1.json"
)

# These full-corpus totals are resolved only after the user supplies their own
# XISO.  The clean public stage contains the parsers, constraints, and pinned
# metadata needed to reproduce them, never the decoded strings, PLAY bodies,
# Stadium PNGs/glTF, or private inventory that produced the totals.
EXPECTED_PRIVATE_TEXT_COUNTS = {
    "banks": 716,
    "strings": 23_346,
    "editable": 20_074,
    "read_only": 3_272,
    "roster_numbers": 6_522,
}
EXPECTED_PRIVATE_PLAY_COUNTS = {
    "books": 37,
    "formations": 1_533,
    "plays": 9_251,
    "categories": 835,
    "chains": 32_502,
    "nodes": 91_833,
    "slot_references": 101_761,
}
EXPECTED_PRIVATE_STADIUM_TEXTURES = 23_838

# RC29's Audio boundary spans literal-safe UI, cue metadata/archive parsing,
# facade export/handoff, immutable pack preflight, and transactional session
# state. Pin the reviewed final bytes here; these are product runtime
# dependencies, not execution dependencies of the unified XISO provider, so
# widening Nfl2k5UnifiedVisualProvider.module_pins would misstate ownership.
RC29_AUDIO_ANNOTATION_RUNTIME_PINS = {
    "mod_editor/gui/audio_panel_qt.py":
        "04c914710f15c02980c762de610d95d35d881d4f7590ea7adb794b7225a5d136",
    "mod_editor/gui/studio_qt.py":
        "3c2232a240780aad6f7f02d37ac11a5dc3c9ef980646a107a947e6689c3b2743",
    "mod_editor/studio/audio_annotations.py":
        "c45c94b011d703a24d063138f82477814495705c3b0055a9a867dbab453ba923",
    "mod_editor/studio/audio_replacement_pack.py":
        "68b6887e0778391916a6465a722b062d1c09afe3a376c318026e9db8bd7ed23a",
    "mod_editor/studio/facade.py":
        "fc4394ca1c18171fcc4dfcf56fd1c4c8ad6fd1a52f73a8b61d692ac2d63c84a8",
    "mod_editor/studio/project_archive.py":
        "07ee0383db64aac79cd2846903da63756b45b09c05118de4fd6fec612701c8bb",
    "mod_editor/studio/session.py":
        "a6720141e73a1ad28cd9fa0c0e3b2fcab407694d1bd17f76ece8ddca1a300961",
}

B69_GAME_RUNTIME_PINS = {
    "mod_editor/core/nfl2k5_weather.py": "ec3d253e348ff0cf7fb1951b5dad2983d8aebc0802d5c6fca32c74dc80a6985b",
    "mod_editor/core/nfl2k5_weather_haze.py": "e1ce0f6f8b8013d6d273aada77514ef3c698c97601538903999b05c932e2be5c",
    "mod_editor/gui/build_panel_qt.py": "b1bc985cbb904a04846b995c4267b551b70e497d7033ccdf10233c0e7abb54f8",
    "mod_editor/gui/gameplay_patches_panel_qt.py": "7557a2b053873fff870a02dbd9cb1c37f1e2cb7b5f71c44662a5705d1eca3cbe",
    "mod_editor/gui/my_career_panel_qt.py": "629cb729c81f75934573888e88d1580a6ab4024e87dd8dce2654e25d9a9d0041",
    "mod_editor/gui/gameplay_project_ui.py": "6a04f335da0c0d3d3ec4e3d27418b14282f13a835a1ad61d639370f0968b0156",
    "mod_editor/gui/beta62_options.py": "a0bdad6eb9e414ef81c7b1e1fe4cebcc5a755b068bcf3a4c49797c5d7a1dc856",
    "tools/nfl2k5_weather_editor.py": "39a2847b873bbdc567712ca87657d700fa95e226c3408983acce4d714b1031de",
    "mod_editor/gui/build_panel_qt.py": "b1bc985cbb904a04846b995c4267b551b70e497d7033ccdf10233c0e7abb54f8",
    "mod_editor/gui/gameplay_patches_panel_qt.py": "7557a2b053873fff870a02dbd9cb1c37f1e2cb7b5f71c44662a5705d1eca3cbe",
    "mod_editor/gui/my_career_panel_qt.py": "629cb729c81f75934573888e88d1580a6ab4024e87dd8dce2654e25d9a9d0041",
    "mod_editor/gui/gameplay_project_ui.py": "6a04f335da0c0d3d3ec4e3d27418b14282f13a835a1ad61d639370f0968b0156",
    "mod_editor/gui/beta62_options.py": "a0bdad6eb9e414ef81c7b1e1fe4cebcc5a755b068bcf3a4c49797c5d7a1dc856",
    "tools/nfl2k5_weather_editor.py": "39a2847b873bbdc567712ca87657d700fa95e226c3408983acce4d714b1031de",
    "tools/nfl2k5_weather_time_of_day.py": "37b2bd10f686db9fa99ba9034f9a7f68daa00bff516250ac0f67678880b98b47",
    "tools/nfl2k5_weather_native_probe.py": "cd2776060c41a0831b1a15342a4486e739bbda5c633af5f4427217333885fde2",
    "tools/nfl2k5_modern_rules.py": "59f798d8d7996c206461de914234f1f0b987881366ba2055a18beba3d31178f9",
}

REQUIRED_UNIFIED_PROVIDER_CLOSURE = frozenset(
    {
        "mod_editor/core/nfl2k5_modern_color.py",
        "mod_editor/core/responsive_json.py",
        "mod_editor/core/nfl2k5_digit_texture.py",
        "mod_editor/core/nfl2k5_equipment_import_intent.py",
        "mod_editor/core/nfl2k5_equipment_lz.py",
        "mod_editor/core/nfl2k5_compile_cache.py",
        "mod_editor/core/nfl2k5_stage_cache.py",
        "mod_editor/core/nfl2k5_music_conform.py",
        "mod_editor/core/nfl2k5_audio_containment_fingerprints.py",
        "mod_editor/core/nfl2k5_audio_origin_authorization.py",
        "mod_editor/core/nfl2k5_audio_source_containment.py",
        "mod_editor/core/nfl2k5_audio_source_fingerprints.py",
        "mod_editor/core/nfl2k5_audio_source_scan.py",
        "mod_editor/core/nfl2k5_audo_family_labels.py",
        "mod_editor/core/nfl2k5_audo_fixed_slots.py",
        "mod_editor/core/nfl2k5_ausb_build_adapter.py",
        "mod_editor/core/nfl2k5_ausb_fixed_slots.py",
        "mod_editor/core/nfl2k5_crib.py",
        "mod_editor/core/nfl2k5_crib_electronics_targets.py",
        "mod_editor/core/nfl2k5_crib_geometry_writer.py",
        "mod_editor/core/nfl2k5_crib_scene_texture_writer.py",
        "mod_editor/core/nfl2k5_crib_standalone_texture_writer.py",
        "mod_editor/core/nfl2k5_formation_play_writer.py",
        "mod_editor/core/nfl2k5_playbook_inspector.py",
        "mod_editor/core/nfl2k5_playbook_route_writer.py",
        "mod_editor/core/nfl2k5_safe_text_banks.py",
        "mod_editor/core/nfl2k5_stadium_texture_writer.py",
        "mod_editor/core/nfl2k5_uniform_equipment_writer.py",
        "tools/apf_inner.py",
        "tools/apf_outer.py",
        "tools/nfl_crib_bar_monitor_png_xiso.py",
        "tools/nfl_scne_gltf.py",
        "tools/nfl_static_gltf.py",
        "tools/string_table_inventory.py",
    }
)



def _exercise_beta69_game_wiring(modules):
    for relative, digest in B69_GAME_RUNTIME_PINS.items():
        supplied = ROOT / relative
        require(supplied.is_file() and not supplied.is_symlink()
                and hashlib.sha256(supplied.read_bytes()).hexdigest() == digest,
                f"Beta 69 game runtime pin changed: {relative}")
    from mod_editor.core import mod_build, nfl2k5_build_settings as saved
    from mod_editor.gui.build_panel_qt import BuildPanel
    from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
    from mod_editor.gui.my_career_panel_qt import MyCareerPanel
    expected = dict(weather_plan="", weather_haze=False, coin_defer=False,
                    decided_clock=False, decided_clock_margin=17,
                    decided_clock_seconds=60, cpu_scrambles="retail")
    for values in mod_build.PRESETS.values():
        require(all(values.get(key) == value for key, value in expected.items()),
                "Beta 69 game options must remain Off/Retail in every preset")
    require(set(expected) <= set(saved.FEATURE_KEYS), "Beta 69 saved choices missing")
    require(modules["mod_editor.core.nfl2k5_weather_haze"].REQUESTS == (),
            "Weather haze must not allocate executable space")
    build, gameplay, career = BuildPanel(), GameplayPatchesPanel(), MyCareerPanel()
    try:
        for page in (build, gameplay):
            require(page.cpu_scrambles_level.currentData() == "retail"
                    and page.decided_clock_margin.currentData() == 17
                    and page.decided_clock_seconds.currentData() == 60,
                    "Beta 69 rule control defaults changed")
            coin = build.coin_defer_check if page is build else gameplay.checks["coin_defer"]
            require("When the computer wins the toss" in coin.accessibleDescription(),
                    "Coin toss help must say that only a computer winner defers")
        require(career.template.count() == 4 and career.template.currentText() == "Pocket QB"
                and career.prospect.currentData() == 0 and career.career_playcall.count() == 3,
                "MyCareer caller, prototype or prospect controls missing")
    finally:
        for page in (build, gameplay, career):
            page.close()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _exercise_text(text_module: object) -> None:
    """Prove the source-derived text editor can emit one sparse safe edit."""

    bank = text_module.TextBank(
        "synthetic-bank", "ROST", "Synthetic ROST", 0, 0, True, "mixed", 1,
        "runtime-closure fixture",
    )
    asset = text_module.TextAsset(
        asset_id="synthetic.text.team.city",
        bank_id=bank.bank_id,
        label="Synthetic city",
        value="Old",
        encoding="utf-16le",
        allocation_bytes=16,
        character_limit=7,
        used_utf16_code_units=3,
        access=text_module.TextAccess.EDITABLE,
        reason="fixed-allocation runtime fixture",
        outer_index=0,
        chunk_index=0,
        owner_kind="team",
        owner_index=2,
        field="city",
        reference_count=1,
        provider_kind=text_module.ROSTER_TEAM_PROVIDER_KIND,
        provider_group_id="synthetic-team",
    )
    catalog = text_module.Nfl2k5TextCatalog(
        (bank,), (asset,), (), (), (),
    )
    edits = text_module.Nfl2k5TextEdits(catalog)
    edits.set_text(asset.asset_id, "New")
    provider_edits = edits.provider_edits()
    require(
        provider_edits == ({
            "kind": "roster_team_text",
            "resource_outer_index": 0,
            "team_index": 2,
            "changes": {"city": "New"},
        },),
        "fixed-allocation Text provider route changed",
    )
    edits.revert_all()
    require(edits.modified_count == 0, "Text replacement did not revert")


def _exercise_safe_fixed_text(safe_text_module: object) -> None:
    """Compile one bounded universal-text value and reject an overflow."""

    compiled = safe_text_module.encode_fixed_utf16le(
        "MOD", 10, "synthetic fixed text"
    )
    require(
        compiled == b"M\0O\0D\0\0\0\0\0",
        "universal fixed-text encoding contract changed",
    )
    try:
        safe_text_module.encode_fixed_utf16le(
            "TOO LONG", 10, "synthetic fixed text"
        )
    except safe_text_module.ValidationError:
        pass
    else:
        raise RuntimeError("universal fixed-text allocation overflow was accepted")


def _exercise_per_uniform_colour_project(visual_project: object) -> None:
    """Keep the public project logical and independently addressable per set."""

    adapter = visual_project.unif_color_adapter
    require(
        adapter.parse_color("#123456") == 0xFF123456
        and set(adapter.PACK_PROVENANCE) == set("9ABC"),
        "per-uniform colour adapter provenance contract changed",
    )
    rows = [
        {
            "kind": "unif_color", "selector": "18H0",
            "facemask": "FF123456", "turtleneck": "FFABCDEF",
        },
        {
            "kind": "unif_color", "selector": "18A0",
            "facemask": "FF654321", "turtleneck": "FFFEDCBA",
        },
    ]
    with tempfile.TemporaryDirectory(prefix="2k5-runtime-unif-colour-") as name:
        project = Path(name) / "project.json"
        document = {
            "schema": visual_project.SCHEMA,
            "purpose": "runtime per-uniform colour closure",
            "edits": rows,
        }
        project.write_bytes(visual_project.canonical_json(document))
        parsed = visual_project.read_project(project)
        require(
            [row["selector"] for row in parsed.value["edits"]]
            == ["18H0", "18A0"],
            "multiple per-uniform colour selectors no longer validate",
        )
        document["edits"] = [rows[0], dict(rows[0])]
        project.write_bytes(visual_project.canonical_json(document))
        try:
            visual_project.read_project(project)
        except visual_project.ProjectError:
            pass
        else:
            raise RuntimeError("duplicate per-uniform colour selector was accepted")


def _exercise_audio(audio_module: object, audo_tool: object) -> None:
    """Validate the public WAV contract and its shipped Xbox IMA encoder."""

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setnchannels(audio_module.NFL_MENU_BACK_AUDIO_CHANNELS)
        stream.setsampwidth(2)
        stream.setframerate(audio_module.NFL_MENU_BACK_AUDIO_SAMPLE_RATE)
        stream.writeframes(
            b"\0\0" * audio_module.NFL_MENU_BACK_AUDIO_FRAME_COUNT
        )
    payload = buffer.getvalue()
    audio_module._validate_strict_wav(payload)
    samples = (0,) * audio_module.NFL_MENU_BACK_AUDIO_FRAME_COUNT
    encoded = audo_tool.encode_xbox_ima(samples)
    require(len(encoded) == audo_tool.PAYLOAD_SIZE,
            "menu-back Xbox IMA payload size changed")
    require(len(audo_tool.decode_xbox_ima(encoded)) == len(samples),
            "menu-back Xbox IMA roundtrip frame count changed")


def _exercise_audio_waveform(waveform_module: object) -> None:
    """Read a bounded synthetic PCM16 waveform without mutating its WAV."""

    with tempfile.TemporaryDirectory(
        prefix="2k5-mod-studio-waveform-runtime-"
    ) as temporary:
        wav_path = Path(temporary) / "synthetic-current.wav"
        frame_count = 4_096
        payload = bytearray()
        for frame_index in range(frame_count):
            left = ((frame_index % 128) - 64) * 400
            payload.extend(struct.pack("<hh", left, -left))
        with wave.open(str(wav_path), "wb") as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(22_050)
            stream.writeframes(bytes(payload))

        before_stat = wav_path.stat()
        before_sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
        envelope = waveform_module.read_pcm16_waveform(
            wav_path,
            max_points=64,
            frames_per_point=128,
        )
        require(
            envelope.channel_count == 2
            and envelope.sample_rate == 22_050
            and envelope.frame_count == frame_count
            and envelope.point_count == 64
            and envelope.sampled_frame_count <= 64 * 128,
            "bounded Audio waveform shape changed",
        )
        require(
            all(
                -1.0 <= minimum <= maximum <= 1.0
                for channel in envelope.channel_peaks
                for minimum, maximum in channel
            ),
            "Audio waveform normalization changed",
        )
        after_stat = wav_path.stat()
        require(
            (before_stat.st_size, before_stat.st_mtime_ns, before_sha)
            == (
                after_stat.st_size,
                after_stat.st_mtime_ns,
                hashlib.sha256(wav_path.read_bytes()).hexdigest(),
            ),
            "read-only Audio waveform mutated its private WAV",
        )
        try:
            waveform_module.read_pcm16_waveform(
                wav_path,
                cancelled=lambda: True,
            )
        except waveform_module.WaveformCancelled:
            pass
        else:
            raise RuntimeError("Audio waveform cancellation was ignored")


def _exercise_playable_audio_catalog(
    audio_catalog_module: object, audio_panel_module: object,
) -> None:
    """Pin the retail-free default playable inventory and canonical order."""

    require(
        audio_catalog_module.EXPECTED_PLAYABLE_AUDIO_COUNT == 54_421
        and audio_catalog_module.PLAYABLE_AUDIO_SCOPE_ID == "playable"
        and audio_catalog_module.PLAYABLE_AUDIO_FAMILIES == (
            ("frontend_ui", "Frontend & franchise UI"),
            ("field_crowd_player", "On-field, crowd & player state"),
            ("team_crowd", "Team crowd variations"),
            ("crib_minigames", "Crib, minigames & trivia"),
            ("music", "Soundtrack & music"),
            ("commentary", "Commentary & speech"),
            ("stadium", "Stadium, PA & coach"),
            ("presentation", "Broadcast & presentation"),
            ("ambient", "Ambient & diagnostics"),
            ("unknown", "Unknown playable audio"),
        ),
        "All Playable Audio constants or family registry changed",
    )
    require(
        audio_panel_module.AUDIO_PLAYABLE_DEFAULT_SCOPE_CONTRACT
        == "default_mixed_54421_standalone_then_streaming_ranges"
        and sum(
            audio_panel_module._FAMILY_COUNTS[
                audio_catalog_module.PLAYABLE_AUDIO_SCOPE_ID
            ].values()
        ) == audio_catalog_module.EXPECTED_PLAYABLE_AUDIO_COUNT,
        "All Playable Audio GUI default or family counts changed",
    )

    # The public catalog cannot be constructed without the user's own XISO.
    # Inspect its shipped constructor AST and exercise its public count property
    # with payload-free sentinels instead of manufacturing retail-derived rows.
    catalog_path = Path(audio_catalog_module.__file__)
    catalog_tree = ast.parse(catalog_path.read_text(encoding="utf-8"))

    def self_attribute(node: ast.AST, name: str) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and node.attr == name
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
        )

    playable_assignments = tuple(
        node for node in ast.walk(catalog_tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        and (
            any(self_attribute(target, "playable_assets") for target in node.targets)
            if isinstance(node, ast.Assign)
            else self_attribute(node.target, "playable_assets")
        )
    )
    require(
        len(playable_assignments) == 1
        and isinstance(playable_assignments[0].value, ast.BinOp)
        and isinstance(playable_assignments[0].value.op, ast.Add)
        and self_attribute(playable_assignments[0].value.left, "assets")
        and self_attribute(playable_assignments[0].value.right, "streaming_ranges"),
        "playable catalog order is no longer standalone assets then streaming ranges",
    )

    synthetic = object.__new__(audio_catalog_module.Nfl2k5AudioCatalog)
    synthetic.assets = ("synthetic-standalone-0", "synthetic-standalone-1")
    synthetic.streaming_ranges = ("synthetic-range-0", "synthetic-range-1")
    synthetic.streaming_banks = ("synthetic-raw-bank",)
    synthetic.playable_assets = synthetic.assets + synthetic.streaming_ranges
    require(
        synthetic.playable_count == 4
        and synthetic.playable_assets
        == (
            "synthetic-standalone-0",
            "synthetic-standalone-1",
            "synthetic-range-0",
            "synthetic-range-1",
        )
        and synthetic.streaming_banks[0] not in synthetic.playable_assets,
        "playable catalog API included a bank or changed canonical order",
    )


def _exercise_fixed_audo(fixed_module: object, audio_catalog_module: object) -> None:
    """Load all public fixed slots and round-trip the smallest strict WAV."""

    slots = fixed_module.load_editable_slots()
    require(len(slots) == 849, "standalone fixed-AUDO editable count changed")
    require(
        len({slot.asset_id for slot in slots}) == len(slots)
        and sum(slot.legacy_complete_pack_editable for slot in slots) == 152
        and not any(
            slot.selector == audio_catalog_module.MENU_BACK_SELECTOR
            for slot in slots
        ),
        "standalone fixed-AUDO ownership overlaps or duplicates menu-back",
    )
    slot = min(slots, key=lambda row: row.payload_size)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setnchannels(slot.channels)
        stream.setsampwidth(2)
        stream.setframerate(slot.sample_rate)
        stream.writeframes(bytes(slot.frame_count * slot.channels * 2))
    strict = fixed_module.parse_strict_wav(buffer.getvalue(), slot)
    encoded = fixed_module.encode_xbox_ima(strict, slot)
    decoded = fixed_module.decode_xbox_ima(encoded, slot)
    require(
        len(encoded) == slot.payload_size
        and len(decoded) == slot.frame_count * slot.channels
        and not any(decoded),
        "standalone fixed-AUDO strict WAV/Xbox IMA roundtrip changed",
    )


def _exercise_audio_replacement_pack_v2(
    pack_module: object, audio_catalog_module: object, facade_module: object,
) -> None:
    """Exercise a retail-free mixed selected-audio pack through public routes."""

    selector = audio_catalog_module.MENU_BACK_SELECTOR
    standalone = audio_catalog_module.Nfl2k5AudioAsset(
        asset_id="synthetic.audio.standalone",
        name="Synthetic standalone cue",
        outer_index=selector[0],
        outer_id="standalone-outer-do-not-publish",
        outer_head="standalone-head-do-not-publish",
        outer_size=1,
        chunk_index=selector[1],
        chunk_offset=17,
        stored_size=1,
        system_bytes=0,
        payload_bytes=0,
        tail_bytes=0,
        channels=1,
        sample_rate=16_000,
        frame_count=5_696,
        codec_word="synthetic",
        classification="synthetic",
        classification_reasons=(),
        fixed_slot_authorization="synthetic",
        runtime_selector_owner="synthetic",
        runtime_visibility="synthetic",
        duplicate_name=None,
        equal_payload=None,
        equal_decoded_content=None,
        equal_resource_span=None,
        physical_span_shared=False,
        resource_body_sha256="a" * 64,
        payload_sha256="b" * 64,
        decoded_pcm_sha256="c" * 64,
        replacement_contract=audio_catalog_module.MENU_BACK_CONTRACT,
    )
    bank = audio_catalog_module.Nfl2k5StreamingAudioBank(
        asset_id="synthetic.audio.streaming",
        name="Synthetic streaming bank",
        role_class="music",
        outer_index=1,
        outer_id="streaming-outer-do-not-publish",
        outer_head="streaming-head-do-not-publish",
        outer_size=72,
        chunk_index=2,
        chunk_offset=29,
        stored_size=72,
        external_filename="retail-bank-do-not-publish.bin",
        external_outer_index=3,
        external_outer_id="external-owner-do-not-publish",
        external_size=72,
        entry_count=1,
        sample_rate=16_000,
        channel_word=1,
        unknown_word=0,
        unit_word=0,
        boundaries=(0, 72),
        descriptor_sha256="d" * 64,
        shared_external_descriptor_count=1,
    )
    streaming = audio_catalog_module.Nfl2k5StreamingAudioRange(
        bank, 0, 0, 72
    )
    linked_alias = "synthetic.audio.streaming.alias"

    class SyntheticCatalog:
        assets = (standalone,)
        streaming_banks = (bank,)
        streaming_ranges = (streaming,)

    catalog = SyntheticCatalog()

    class SyntheticAudioService(audio_catalog_module.Nfl2k5AudioService):
        def __init__(self) -> None:
            self.catalog = catalog

        def resolve_editable_audio(self, value: object) -> object:
            requested = getattr(value, "asset_id", value)
            for item in (*catalog.assets, *catalog.streaming_ranges):
                if requested == item.asset_id:
                    return item
            raise RuntimeError("synthetic selected-audio ID was not resolved")

        def audio_affected_asset_ids(self, value: object) -> tuple[str, ...]:
            item = self.resolve_editable_audio(value)
            if item is streaming:
                return streaming.asset_id, linked_alias
            return (standalone.asset_id,)

    selected_service = SyntheticAudioService()

    class SyntheticSource:
        sha256 = "f" * 64

    class SyntheticCache:
        source = SyntheticSource()

    class SyntheticSession:
        cache = SyntheticCache()

        @staticmethod
        def _require_audio_service() -> object:
            return selected_service

        @staticmethod
        def audio_content_origin(_asset: object) -> str:
            return "retail_derived"

    service = pack_module.AudioReplacementPackService(
        catalog, SyntheticSession(), expected_editable_count=None
    )
    with tempfile.TemporaryDirectory(
        prefix="2k5-runtime-selected-audio-pack-"
    ) as temporary:
        template = Path(temporary) / "selected"
        exported = service.export_template(
            template,
            asset_ids=(standalone.asset_id, streaming.asset_id),
        )
        manifest_payload = (
            template / pack_module.AUDIO_REPLACEMENT_MANIFEST
        ).read_bytes()
        manifest = json.loads(manifest_payload)
        rows = manifest.get("assets")
        require(
            exported.asset_count == 2
            and exported.menu_back_count == 1
            and exported.streaming_range_count == 1
            and exported.retail_audio_file_count == 0,
            "selected-audio v2 export counts changed",
        )
        require(
            manifest.get("schema")
            == pack_module.AUDIO_REPLACEMENT_PACK_V2_SCHEMA
            and isinstance(rows, list)
            and [row.get("asset_id") for row in rows]
            == [standalone.asset_id, streaming.asset_id],
            "selected-audio v2 schema or ordering changed",
        )
        expected_row_keys = {
            "asset_id", "contract", "logical_aliases", "path",
            "working_baseline",
        }
        require(
            all(isinstance(row, dict) and set(row) == expected_row_keys for row in rows)
            and rows[1]["logical_aliases"]
            == {"asset_ids": [streaming.asset_id, linked_alias], "count": 2}
            and manifest.get("payload_policy")
            == "metadata-only-template; zero-retail-audio-by-construction",
            "selected-audio v2 public row or alias contract changed",
        )
        released_files = {
            path.relative_to(template).as_posix()
            for path in template.rglob("*") if path.is_file()
        }
        require(
            released_files == {
                pack_module.AUDIO_REPLACEMENT_GUIDE,
                pack_module.AUDIO_REPLACEMENT_MANIFEST,
            }
            and not tuple(template.rglob("*.wav")),
            "selected-audio v2 template contains an audio payload",
        )
        private_markers = (
            standalone.outer_id,
            standalone.outer_head,
            bank.outer_id,
            bank.outer_head,
            bank.external_filename,
            bank.external_outer_id,
            bank.descriptor_sha256,
            temporary,
        )
        manifest_text = manifest_payload.decode("utf-8")
        require(
            all(marker not in manifest_text for marker in private_markers),
            "selected-audio v2 manifest exposed physical or private metadata",
        )
        try:
            service.import_edited(template)
        except pack_module.AudioReplacementPackError as exc:
            require(
                str(exc).startswith("Add at least one authored WAV"),
                "selected-audio v2 empty-pack refusal changed",
            )
        else:
            raise RuntimeError("selected-audio v2 empty pack was accepted")

    # RC13 collection parity: a staged fixed-range WAV may be labeled as the
    # user's replacement, while encoded raw ranges and complete banks may not.
    authored_row = facade_module.bundle_row_for_asset(
        streaming, output_format="wav", content_origin="user_replacement"
    )
    require(
        authored_row.extension == ".wav"
        and authored_row.content_origin == "user_replacement"
        and authored_row.metadata.get("current_status") == "Modified",
        "modified streaming-range collection labeling changed",
    )
    for asset, output_format, expected in (
        (streaming, "bin", "playable WAV"),
        (bank, "bin", "Complete streaming banks"),
    ):
        try:
            facade_module.bundle_row_for_asset(
                asset,
                output_format=output_format,
                content_origin="user_replacement",
            )
        except facade_module.ValidationError as exc:
            require(expected in str(exc), "streaming collection refusal changed")
        else:
            raise RuntimeError(
                "retail-derived streaming bytes accepted a user-replacement label"
            )


def _exercise_audio_annotations(
    annotations_module: object,
    project_archive_module: object,
    session_module: object,
    facade_module: object,
    audio_panel_module: object,
) -> None:
    """Prove the retail-free cue-label boundary from a clean public stage."""

    annotation = annotations_module.validate_audio_cue_annotation(
        "nfl2k5.audio.audo.o0003.c0007",
        "Third-down sting",
        "Heard in menu\r\nRecheck in franchise",
    )
    require(
        annotation.title == "Third-down sting"
        and annotation.note == "Heard in menu\nRecheck in franchise",
        "Audio annotation normalization changed",
    )
    document = annotations_module.annotation_document((annotation,))
    require(
        annotations_module.parse_audio_annotation_document(document)
        == (annotation,)
        and document.get("schema")
        == "2k5_mod_studio_audio_annotations/v1",
        "Audio annotation document roundtrip changed",
    )
    try:
        annotations_module.validate_audio_cue_annotation(
            annotation.cue_id, "unsafe\x00title", ""
        )
    except annotations_module.ValidationError:
        pass
    else:
        raise RuntimeError("Audio annotation accepted a control character")
    try:
        annotations_module.validate_audio_cue_annotation(
            annotation.cue_id, "spoof\u200etitle", ""
        )
    except annotations_module.ValidationError:
        pass
    else:
        raise RuntimeError("Audio annotation accepted a Unicode format control")
    try:
        project_archive_module._reject_duplicate_json_pairs((
            ("title", "first"), ("title", "second"),
        ))
    except project_archive_module.ValidationError:
        pass
    else:
        raise RuntimeError("Project JSON accepted a duplicate object key")

    base_row = facade_module.AudioBundleRow(
        "cue", "Game name", "game-name", ".wav", 44,
        "user_replacement", {"asset_id": "cue"},
    )
    labeled_row = facade_module._with_audio_annotation(base_row, annotation)
    require(
        labeled_row.display_name == annotation.title
        and labeled_row.metadata.get("custom_title") == annotation.title
        and labeled_row.metadata.get("annotation_note") == annotation.note
        and labeled_row.metadata.get("game_catalog_name") == "Game name"
        and labeled_row.suggested_basename == "game-name",
        "Audio annotation local-export metadata overlay changed",
    )

    loaded_fields = {
        field.name for field in fields(project_archive_module.LoadedProject)
    }
    session_type = session_module.StudioSession
    browse_signature = inspect.signature(
        facade_module.Nfl2k5StudioFacade.browse_audio
    )
    export_signature = inspect.signature(
        facade_module.Nfl2k5StudioFacade.export_audio_bundle
    )
    require(
        "audio_annotations" in loaded_fields
        and "audio_annotations" in inspect.signature(
            project_archive_module.save_project_archive
        ).parameters,
        "Shareable project audio-annotation persistence is missing",
    )
    class EmptyCatalog:
        @staticmethod
        def get_asset(_asset_id: str) -> object:
            raise RuntimeError("Empty projects must not resolve a game asset")

    with tempfile.TemporaryDirectory(prefix="2k5-runtime-empty-project-") as root:
        base = Path(root)
        empty_project = project_archive_module.save_project_archive(
            catalog=EmptyCatalog(),
            asset_io=object(),
            edits=(),
            destination=base / "empty.2k5mod",
            allow_empty=True,
        )
        loaded_empty = project_archive_module.load_project_archive(
            source=empty_project,
            catalog=EmptyCatalog(),
            asset_io=object(),
            private_root=base / "private",
        )
        try:
            require(
                loaded_empty.edits == ()
                and loaded_empty.audio_edits == ()
                and loaded_empty.audio_annotations == ()
                and loaded_empty.text_replacements is None,
                "Canonical empty Save/recovery project did not roundtrip",
            )
        finally:
            loaded_empty.cleanup()
    require(
        isinstance(getattr(session_type, "project_metadata_count", None), property)
        and isinstance(getattr(session_type, "audio_annotations", None), property)
        and callable(getattr(session_type, "set_audio_annotation", None))
        and callable(getattr(session_type, "clear_audio_annotation", None))
        and callable(getattr(session_type, "audio_annotation", None))
        and callable(getattr(session_type, "discard_private_workspace", None))
        and "resolve_playable_audio" in inspect.getsource(
            session_type.attach_audio_service
        ),
        "Session audio-annotation CRUD/count API changed",
    )
    require(
        "_audio_annotations" not in inspect.getsource(
            session_type.modified_count.fget
        )
        and "audio_annotations" not in inspect.getsource(
            session_type.canonical_document
        ),
        "Audio annotations leaked into buildable edit state",
    )
    require(
        "labeled_only" in browse_signature.parameters
        and "labeled_only" in export_signature.parameters
        and callable(getattr(
            facade_module.Nfl2k5StudioFacade, "set_audio_annotation", None
        ))
        and callable(getattr(
            facade_module.Nfl2k5StudioFacade, "clear_audio_annotation", None
        )),
        "Facade labeled search/export or annotation CRUD route changed",
    )
    require(
        audio_panel_module.AUDIO_ANNOTATION_CONTRACT
        == "project_metadata_only_stable_logical_cue_id"
        and hasattr(audio_panel_module.AudioPanel, "audio_annotation_changed")
        and callable(getattr(
            audio_panel_module.AudioPanel, "_save_selected_annotation", None
        ))
        and callable(getattr(
            audio_panel_module.AudioPanel, "_clear_selected_annotation", None
        )),
        "Audio annotation GUI contract changed",
    )


def _exercise_audio_replacement_preflight_contract(
    pack_module: object,
    session_module: object,
    facade_module: object,
    audio_panel_module: object,
) -> None:
    """Pin the retail-free Preview -> explicit Apply transaction boundary."""

    preview_type = pack_module.AudioReplacementPackPreflightResult
    require(
        tuple(field.name for field in fields(preview_type)) == (
            "schema",
            "pack_kind",
            "confirmation_token",
            "supplied_count",
            "would_change_count",
            "unique_physical_change_count",
            "already_current_count",
            "would_restore_original_count",
            "unique_physical_restore_count",
            "affected_alias_count",
            "resulting_modified_count",
            "changed_rows",
            "omitted_changed_count",
        ),
        "Audio replacement-pack preflight result fields changed",
    )
    token = "2k5apf1." + "e" * 64
    preview = preview_type(
        schema=pack_module.AUDIO_REPLACEMENT_PACK_V2_SCHEMA,
        pack_kind="selected_audio",
        confirmation_token=token,
        supplied_count=2,
        would_change_count=1,
        unique_physical_change_count=1,
        already_current_count=1,
        would_restore_original_count=0,
        unique_physical_restore_count=0,
        affected_alias_count=0,
        resulting_modified_count=1,
        changed_rows=(),
        omitted_changed_count=0,
    )
    require(
        preview.can_apply
        and token not in repr(preview)
        and getattr(preview_type, "__dataclass_params__").frozen,
        "Audio replacement-pack preview is not frozen or token-opaque",
    )

    session_type = session_module.StudioSession
    require(
        isinstance(session_type.mutation_revision, property)
        and callable(session_type.preflight_audio_batch)
        and callable(session_type.issue_audio_pack_preflight_token)
        and callable(session_type.verify_audio_pack_preflight_token),
        "Audio replacement-pack session revision/token API changed",
    )
    service_type = pack_module.AudioReplacementPackService
    service_preview = inspect.signature(service_type.preflight_edited)
    service_apply = inspect.signature(service_type.import_edited)
    facade_preview = inspect.signature(
        facade_module.Nfl2k5StudioFacade.preflight_audio_replacement_pack
    )
    facade_apply = inspect.signature(
        facade_module.Nfl2k5StudioFacade.import_audio_replacement_pack
    )
    require(
        "source" in service_preview.parameters
        and "confirmation_token" in service_apply.parameters
        and "source" in facade_preview.parameters
        and "confirmation_token" in facade_apply.parameters,
        "Audio replacement-pack Preview/Apply facade API changed",
    )

    apply_source = inspect.getsource(service_type.import_edited)
    revalidate_markers = (
        "with self._validated_edited",
        "self.session.preflight_audio_batch",
        "self.session.verify_audio_pack_preflight_token",
        "self.session.replace_audio_batch",
    )
    marker_offsets = tuple(apply_source.find(marker) for marker in revalidate_markers)
    require(
        all(offset >= 0 for offset in marker_offsets)
        and marker_offsets == tuple(sorted(marker_offsets)),
        "Audio pack Apply no longer revalidates before its atomic session write",
    )
    panel_import_source = inspect.getsource(
        audio_panel_module.AudioPanel._import_audio_replacement_pack
    )
    require(
        audio_panel_module.AUDIO_REPLACEMENT_PREFLIGHT_CONTRACT
        == "fully_validated_read_only_preview_then_explicit_apply"
        and "preflight_audio_replacement_pack" in panel_import_source
        and "QMessageBox.Apply" in panel_import_source
        and "confirmation_token=token" in panel_import_source
        and panel_import_source.count("import_method(") == 1,
        "Audio replacement-pack GUI no longer requires explicit token-bound Apply",
    )


def _exercise_audio_replacement_pack_v3(
    pack_module: object, audio_catalog_module: object,
) -> None:
    """Prove plain v3 and mapped v4 all-850 packs from a clean stage."""

    selector = audio_catalog_module.MENU_BACK_SELECTOR
    menu_back = audio_catalog_module.Nfl2k5AudioAsset(
        asset_id="synthetic.audio.complete.menu-back",
        name="Synthetic Menu Back",
        outer_index=selector[0],
        outer_id="complete-outer-do-not-publish",
        outer_head="complete-head-do-not-publish",
        outer_size=1,
        chunk_index=selector[1],
        chunk_offset=17,
        stored_size=1,
        system_bytes=0,
        payload_bytes=0,
        tail_bytes=0,
        channels=1,
        sample_rate=16_000,
        frame_count=5_696,
        codec_word="synthetic",
        classification="synthetic",
        classification_reasons=(),
        fixed_slot_authorization="synthetic",
        runtime_selector_owner="synthetic",
        runtime_visibility="synthetic",
        duplicate_name=None,
        equal_payload=None,
        equal_decoded_content=None,
        equal_resource_span=None,
        physical_span_shared=False,
        resource_body_sha256="a" * 64,
        payload_sha256="b" * 64,
        decoded_pcm_sha256="c" * 64,
        replacement_contract=audio_catalog_module.MENU_BACK_CONTRACT,
    )
    fixed = tuple(
        replace(
            menu_back,
            asset_id=f"synthetic.audio.complete.fixed-{ordinal:03d}",
            name=f"Synthetic fixed standalone cue {ordinal:03d}",
            outer_index=selector[0] + ordinal,
            chunk_index=0,
            classification=(
                audio_catalog_module.EDITABLE_CLASSIFICATION
                if ordinal <= 152 else "export-only"
            ),
        )
        for ordinal in range(1, 850)
    )
    assets = (menu_back, *fixed)

    class SyntheticCatalog:
        streaming_banks: tuple[object, ...] = ()
        streaming_ranges: tuple[object, ...] = ()

        def __init__(self) -> None:
            self.assets = assets
            self._by_id = {asset.asset_id: asset for asset in assets}

    catalog = SyntheticCatalog()
    require(
        pack_module.complete_standalone_pack_path(
            catalog, assets[0].asset_id
        ) == "replacements/001__selected-audio.wav"
        and pack_module.complete_standalone_pack_path(
            catalog, assets[-1].asset_id
        ) == "replacements/850__selected-audio.wav"
        and pack_module.complete_standalone_pack_path(
            catalog, "synthetic.audio.unknown"
        ) is None,
        "complete standalone Audio-browser pack-path lookup changed",
    )
    meaning_statuses = tuple(
        pack_module.standalone_runtime_meaning_status(asset)
        for asset in assets
    )
    require(
        meaning_statuses.count("menu_back_route_runtime_unproved") == 1
        and meaning_statuses.count(
            "reviewed_label_runtime_meaning_unproved"
        ) == 152
        and meaning_statuses.count(
            "provisional_label_runtime_meaning_unproved"
        ) == 697,
        "standalone Audio meaning-confidence distribution changed",
    )

    class SyntheticAudioService(audio_catalog_module.Nfl2k5AudioService):
        def __init__(self) -> None:
            self.catalog = catalog

        def resolve_editable_audio(self, value: object) -> object:
            asset_id = getattr(value, "asset_id", value)
            try:
                return catalog._by_id[asset_id]
            except (KeyError, TypeError) as exc:
                raise RuntimeError(
                    "synthetic complete-audio ID was not resolved"
                ) from exc

        def audio_affected_asset_ids(self, value: object) -> tuple[str, ...]:
            asset = self.resolve_editable_audio(value)
            return (asset.asset_id,)

    audio_service = SyntheticAudioService()

    class SyntheticSource:
        sha256 = "f" * 64

    class SyntheticCache:
        source = SyntheticSource()

    class SyntheticSession:
        cache = SyntheticCache()

        @staticmethod
        def _require_audio_service() -> object:
            return audio_service

        @staticmethod
        def audio_content_origin(_asset: object) -> str:
            return "retail_derived"

    service = pack_module.AudioReplacementPackService(
        catalog, SyntheticSession(), expected_editable_count=None
    )
    with tempfile.TemporaryDirectory(
        prefix="2k5-runtime-complete-audio-pack-"
    ) as temporary:
        template = Path(temporary) / "complete-850"
        exported = service.export_template(
            template,
            complete_standalone=True,
        )
        manifest_payload = (
            template / pack_module.AUDIO_REPLACEMENT_MANIFEST
        ).read_bytes()
        manifest = json.loads(manifest_payload)
        rows = manifest.get("assets")
        require(
            exported.asset_count == 850
            and exported.fixed_audo_count == 849
            and exported.menu_back_count == 1
            and exported.streaming_range_count == 0
            and exported.retail_audio_file_count == 0,
            "complete standalone v3 export counts changed",
        )
        require(
            manifest.get("schema")
            == pack_module.AUDIO_REPLACEMENT_PACK_V3_SCHEMA
            and isinstance(rows, list)
            and len(rows) == 850
            and [row.get("asset_id") for row in rows]
            == [asset.asset_id for asset in assets],
            "complete standalone v3 schema or canonical order changed",
        )
        require(
            manifest.get("counts") == {
                "complete_standalone_cues": 850,
                "fixed_audo_cues": 849,
                "menu_back_cues": 1,
                "replacement_wavs_in_template": 0,
            }
            and all(
                isinstance(row, dict)
                and set(row) == {
                    "asset_id", "contract", "logical_aliases", "path",
                    "working_baseline",
                }
                and row.get("logical_aliases")
                == {"asset_ids": [row.get("asset_id")], "count": 1}
                for row in rows
            ),
            "complete standalone v3 public row contract changed",
        )
        released_files = {
            path.relative_to(template).as_posix()
            for path in template.rglob("*") if path.is_file()
        }
        require(
            released_files == {
                pack_module.AUDIO_REPLACEMENT_GUIDE,
                pack_module.AUDIO_REPLACEMENT_MANIFEST,
            }
            and not tuple(template.rglob("*.wav"))
            and b"RIFF" not in manifest_payload,
            "complete standalone v3 template contains an audio payload",
        )
        public_text = manifest_payload.decode("utf-8")
        require(
            all(
                marker not in public_text
                for marker in (
                    menu_back.outer_id,
                    menu_back.outer_head,
                    menu_back.resource_body_sha256,
                    menu_back.payload_sha256,
                    menu_back.decoded_pcm_sha256,
                    temporary,
                )
            ),
            "complete standalone v3 exposed private physical metadata",
        )

        mapped_template = Path(temporary) / "complete-850-mapped"
        mapped_exported = service.export_template(
            mapped_template,
            complete_standalone=True,
            with_authoring_map=True,
        )
        mapped_manifest_payload = (
            mapped_template / pack_module.AUDIO_REPLACEMENT_MANIFEST
        ).read_bytes()
        mapped_manifest = json.loads(mapped_manifest_payload)
        cue_map_payload = (
            mapped_template / pack_module.AUDIO_CUE_MAP
        ).read_bytes()
        cue_map_text = cue_map_payload.decode("utf-8")
        cue_rows = list(csv.DictReader(io.StringIO(cue_map_text)))
        cue_columns = (
            "ordinal", "asset_id", "replacement_path", "display_name",
            "family_id", "family_label", "channels", "sample_rate_hz",
            "exact_frame_count", "duration_seconds", "product_edit_status",
            "writer_route", "legacy_v1_pack_member", "alias_status",
            "runtime_meaning_status",
        )
        mapped_rows = mapped_manifest.get("assets")
        require(
            mapped_exported.asset_count == 850
            and mapped_exported.fixed_audo_count == 849
            and mapped_exported.menu_back_count == 1
            and mapped_exported.streaming_range_count == 0
            and mapped_exported.retail_audio_file_count == 0,
            "mapped complete standalone v4 export counts changed",
        )
        require(
            mapped_manifest.get("schema")
            == pack_module.AUDIO_REPLACEMENT_PACK_V4_SCHEMA
            and isinstance(mapped_rows, list)
            and len(mapped_rows) == len(cue_rows) == 850
            and tuple(cue_rows[0]) == cue_columns,
            "mapped complete standalone v4 schema or CSV columns changed",
        )
        require(
            mapped_manifest.get("cue_map") == {
                "path": pack_module.AUDIO_CUE_MAP,
                "row_count": 850,
                "schema": pack_module.AUDIO_CUE_MAP_SCHEMA,
                "sha256": hashlib.sha256(cue_map_payload).hexdigest(),
            }
            and [row["asset_id"] for row in cue_rows]
            == [row["asset_id"] for row in mapped_rows]
            and [row["replacement_path"] for row in cue_rows]
            == [row["path"] for row in mapped_rows],
            "mapped complete standalone v4 map binding changed",
        )
        status_counts: dict[str, int] = {}
        for row in cue_rows:
            status = row["runtime_meaning_status"]
            status_counts[status] = status_counts.get(status, 0) + 1
        require(
            status_counts == {
                "menu_back_route_runtime_unproved": 1,
                "reviewed_label_runtime_meaning_unproved": 152,
                "provisional_label_runtime_meaning_unproved": 697,
            }
            and sum(row["legacy_v1_pack_member"] == "true" for row in cue_rows)
            == 153
            and all(row["product_edit_status"] == "Editable" for row in cue_rows),
            "mapped complete standalone v4 discovery status changed",
        )
        mapped_files = {
            path.relative_to(mapped_template).as_posix()
            for path in mapped_template.rglob("*") if path.is_file()
        }
        require(
            mapped_files == {
                pack_module.AUDIO_REPLACEMENT_GUIDE,
                pack_module.AUDIO_REPLACEMENT_MANIFEST,
                pack_module.AUDIO_CUE_MAP,
            }
            and not tuple(mapped_template.rglob("*.wav"))
            and b"RIFF" not in mapped_manifest_payload
            and b"RIFF" not in cue_map_payload,
            "mapped complete standalone v4 contains an audio payload",
        )
        combined_public_text = (
            mapped_manifest_payload + b"\n" + cue_map_payload
        ).decode("utf-8")
        require(
            all(
                marker not in combined_public_text
                for marker in (
                    menu_back.outer_id,
                    menu_back.outer_head,
                    menu_back.resource_body_sha256,
                    menu_back.payload_sha256,
                    menu_back.decoded_pcm_sha256,
                    temporary,
                )
            )
            and "classification" not in cue_map_text.casefold()
            and "outer_index" not in cue_map_text
            and "chunk_index" not in cue_map_text,
            "mapped complete standalone v4 exposed private physical metadata",
        )
        try:
            service.import_edited(mapped_template)
        except pack_module.AudioReplacementPackError as exc:
            require(
                str(exc).startswith("Add at least one authored WAV"),
                "mapped complete standalone v4 empty-pack refusal changed",
            )
        else:
            raise RuntimeError("mapped complete standalone v4 empty pack was accepted")


def _exercise_stadium_writer(writer_module: object, studio_module: object) -> None:
    """Exercise the public exact target gate without private Stadium assets."""

    texture = studio_module.StadiumTexture(
        texture_id=writer_module.TARGET_TEXTURE_ID,
        scene_id=writer_module.TARGET_SCENE_ID,
        texture_index=writer_module.TEXTURE_INDEX,
        width=64,
        height=64,
        format_name=writer_module.FORMAT_NAME,
        rgba_sha256=writer_module.STOCK_RGBA_SHA256,
        png_sha256=writer_module.STOCK_PNG_SHA256,
        png_path=Path("private-user-cache/cement01.png"),
        mapped_material_names=(writer_module.TARGET_MATERIAL_NAME,),
        mapped_material_count=1,
        access_status="Editable",
    )
    writer = object.__new__(writer_module.Nfl2k5StadiumTextureWriter)
    require(writer.supports(texture), "Stadium P8 writer rejected its exact contract")
    require(
        not writer.supports(replace(texture, width=128))
        and writer_module._mip_dimensions(128, 64, 4)
        == ((128, 64), (64, 32), (32, 16), (16, 8)),
        "Stadium P8 occurrence/dimension boundary changed",
    )
    # The writer source itself is SHA-pinned below.  This marker is its
    # fail-closed private-catalog total; the private rows never ship.
    source_text = Path(writer_module.__file__).read_text(encoding="utf-8")
    require(
        f"len(textures) == {EXPECTED_PRIVATE_STADIUM_TEXTURES:_}"
        in source_text,
        "Stadium private editable-count contract changed",
    )
    geometry_payload = STADIUM_GEOMETRY_CATALOG.read_bytes()
    geometry_catalog = json.loads(geometry_payload)
    require(
        len(geometry_payload) == writer_module.GEOMETRY_CATALOG_SIZE
        and hashlib.sha256(geometry_payload).hexdigest()
        == writer_module.GEOMETRY_CATALOG_SHA256
        and geometry_catalog.get("schema")
        == writer_module.GEOMETRY_CATALOG_SCHEMA
        and len(geometry_catalog.get("targets", ())) == 75
        and callable(writer_module.compile_stadium_geometry_recipe)
        and callable(writer_module.build_unified_stadium_geometry_import)
        and callable(
            writer_module.build_unified_stadium_geometry_and_texture_import
        ),
        "Stadium same-topology geometry-import contract changed",
    )


def _exercise_playbook(playbook_module: object, panel_module: object) -> None:
    """Parse and filter a retail-free PLAY-shaped synthetic resource."""

    body = bytearray(playbook_module.BODY_SIZE)
    body[0x0C:0x10] = b"PLAY"
    body[0x20:0x28] = b"p\0l\0b\0\0\0"
    struct.pack_into("<IIII", body, 0x34, 1, 1, 1, 2)

    def relative(field: int, target: int) -> None:
        struct.pack_into("<i", body, field, target - field + 1)

    for field, target in (
        (0x44, playbook_module.FORMATION_BASE),
        (0x48, playbook_module.FORMATION_AUX_BASE),
        (0x60, playbook_module.PLAY_BASE),
        (0x64, playbook_module.CATEGORY_BASE),
        (0x68, playbook_module.NODE_BASE),
    ):
        relative(field, target)

    cursor = playbook_module.STRING_BASE
    names: dict[str, int] = {}
    for value in ("TEST", "I Pro", "Quick Out", "Ace"):
        names[value] = cursor
        payload = value.encode("utf-16le") + b"\0\0"
        body[cursor:cursor + len(payload)] = payload
        cursor += len(payload)
    relative(0x30, names["TEST"])
    relative(playbook_module.FORMATION_BASE, names["I Pro"])
    relative(playbook_module.PLAY_BASE, names["Quick Out"])
    relative(playbook_module.CATEGORY_BASE, names["Ace"])

    for slot in range(playbook_module.ASSIGNMENT_COUNT):
        assignment = playbook_module.PLAY_BASE + 8 + slot * 8
        struct.pack_into("<I", body, assignment, 0x1002 + slot * 16)
        relative(assignment + 4, playbook_module.NODE_BASE)
    body[playbook_module.NODE_BASE:playbook_module.NODE_BASE + 16] = bytes(
        (0x01, 0x00, 1, 2, 3, 4, 5, 6,
         0x04, 0x02, 7, 8, 9, 10, 11, 12)
    )
    for index in range(playbook_module.FORMATION_PLAY_LINKS):
        struct.pack_into(
            "<H", body, playbook_module.FORMATION_AUX_BASE + index * 2, 0x01FF
        )
    struct.pack_into("<H", body, playbook_module.FORMATION_AUX_BASE, 0)

    wrapper = bytearray(playbook_module.RESOURCE_HEADER_SIZE)
    wrapper[:4] = b"PLAY"
    struct.pack_into("<I", wrapper, 4, playbook_module.BODY_SIZE)
    book = playbook_module.parse_playbook_resource(
        bytes(wrapper + body), asset_id="synthetic.PLAY", outer_index=0
    )
    require(
        playbook_module.corpus_counts((book,)) == {
            "books": 1,
            "formations": 1,
            "plays": 1,
            "categories": 1,
            "chains": 1,
            "nodes": 2,
            "slot_references": 11,
        },
        "PLAY structured parser contract changed",
    )
    filtered = panel_module.filter_playbooks(
        (book,), search="quick out", family_id=0
    )
    require(
        filtered.match_total == 1
        and panel_module.playbook_action_state(
            book, source_ready=True, busy=False
        ).can_export,
        "PLAY inspector filter/export state changed",
    )


def _exercise_scorebug(adapter: object) -> None:
    """Run the unified adapter with a byte-small synthetic typed importer."""

    replacement = b"\x10\x20"
    preview = b"synthetic-user-preview"

    def importer(_index: Path, _audit: Path, target: str, _png: Path):
        return replacement, preview, {
            "schema": adapter.SCOREBUG_IMPORT_SCHEMA,
            "target": {
                "name": target,
                "width": 64,
                "height": 64,
                "pack_path": "private/source-cache/0",
                "xiso_pack_sector": 2,
                "xiso_pack_byte_offset": 4096,
                "pack_size": 8192,
                "pack_sha256": "0" * 64,
                "pack_offset": 128,
                "xiso_absolute_span_offset": 4224,
                "span_size": len(replacement),
                "span_sha256": "1" * 64,
            },
            "rebuild": {
                "span_size": len(replacement),
                "span_sha256": hashlib.sha256(replacement).hexdigest(),
                "changed_runs": [[0, 1]],
                "changed_byte_count": 2,
            },
            "preview": {
                "file_name": "preview.png",
                "sha256": hashlib.sha256(preview).hexdigest(),
                "width": 64,
                "height": 64,
            },
            "claims": {
                "fixed_span_only": True,
                "originals_modified": False,
                "xiso_created": False,
            },
        }

    result = adapter.build_scorebug_texture_import(
        Path("private-index.json"),
        Path("reviewed-scorebug-audit.json"),
        {
            "kind": "scorebug_texture",
            "target": "score_buga",
            "png": "user-authored-scorebug.png",
        },
        importer=importer,
    )
    rebuilt, previews, report, selector, target = result
    require(rebuilt == replacement and previews == [("preview.png", preview)],
            "unified scorebug adapter changed compiled bytes")
    require(selector == "score_buga" and target["xiso_pack_size"] == 8192,
            "unified scorebug adapter aliases changed")
    require(report["unified_adapter"]["retail_bytes_embedded"] is False,
            "unified scorebug adapter safety claim changed")


def _exercise_product_inspections(
    facade_module: object, gameplay_panel_module: object, menus_panel_module: object,
) -> None:
    """Prove the staged product snapshots support both specialized inspectors."""

    gameplay = facade_module.collect_nfl2k5_gameplay_inspection()
    gameplay_model = gameplay_panel_module.build_gameplay_inspection_model(gameplay)
    require(
        len(gameplay_model.sliders) == 21
        and len(gameplay_model.draft_weights) == 17
        and len(gameplay_model.save_containers) == 8
        and len(gameplay_model.franchise_findings) == 5,
        "Gameplay product-inspection snapshot changed",
    )
    require(
        b"fantasy_draft_weight"
        in facade_module.serialize_gameplay_inspection_csv(gameplay),
        "Gameplay CSV export contract changed",
    )

    menu = facade_module.collect_nfl2k5_main_menu_inspection()
    menu_model = menus_panel_module.build_main_menu_inspection_model(menu)
    require(
        len(menu_model.transitions) == 7
        and len(menu_model.layouts) == 2
        and len(menu_model.blockers) == 3,
        "Main Menu product-inspection snapshot changed",
    )
    require(
        b"main_menu_transition"
        in facade_module.serialize_main_menu_inspection_csv(menu),
        "Main Menu CSV export contract changed",
    )


def _exercise_default_provider_controller(
    controller_module: object, provider_module: object, registry: object,
) -> None:
    """Construct the real default provider path so lazy imports cannot be omitted."""

    controller = controller_module.ModEditorController(registry)
    require(
        isinstance(controller.providers, provider_module.ProviderOrchestrator),
        "default ModEditorController omitted the ProviderOrchestrator",
    )
    require(
        controller.provider_supported(
            "apf2k8.scorebug_presentation.digital_font"
        )
        and controller.providers.provider_id(
            "apf2k8.scorebug_presentation.digital_font"
        ) == "apf2k8-digital-font-v1",
        "default provider closure omitted the lazy APF digital_font provider",
    )


def _exercise_universal(universal_module: object) -> None:
    """Normalize one metadata-only resource row without any game payload."""

    record = universal_module._normalize_row({
        "outer_index": 0,
        "outer_id": "0x00000001",
        "outer_head": "TEST",
        "outer_size": 64,
        "chunk_index": 1,
        "chunk_offset": 0,
        "zero_padding_before": 0,
        "kind": "TEST",
        "stored_size": 8,
        "end_offset": 40,
        "word_08": 0,
        "word_0c": 0,
        "word_10": "0x00000000",
        "word_14": 0,
    })
    require(record.raw_size == 40 and record.suggested_filename.endswith("_TEST.bin"),
            "universal asset metadata normalization changed")


def _exercise_workspace_recovery(workspace_module: object) -> None:
    """Prove recent-file and recovery state without retail or GUI access."""

    with tempfile.TemporaryDirectory(prefix="2k5-mod-studio-runtime-") as temporary:
        private_root = Path(temporary) / "state"
        source = Path(temporary) / "synthetic-user-source.xiso"
        source_payload = b"synthetic source placeholder; never retail data"
        source.write_bytes(source_payload)
        source_digest = hashlib.sha256(source_payload).hexdigest()

        store = workspace_module.WorkspaceStateStore(private_root)
        store.record_source(source, source_digest)
        recovery_payload = b"synthetic replacement-only project placeholder"
        store.recovery_path.write_bytes(recovery_payload)
        store.register_recovery(
            source_path=source,
            source_sha256=source_digest,
            project_path=store.recovery_path,
        )
        candidate = store.recovery_candidate()
        state_payload = store.state_path.read_bytes()
        require(
            candidate is not None
            and candidate.source_path == source.resolve(strict=True)
            and candidate.source_sha256 == source_digest
            and candidate.project_path == store.recovery_path
            and source_payload not in state_payload
            and recovery_payload not in state_payload,
            "workspace recovery/source-binding contract changed",
        )
        store.clear_recovery()
        require(
            store.recovery_candidate() is None
            and not store.recovery_path.exists()
            and store.read().recent_sources == (str(source.resolve(strict=True)),),
            "workspace recovery cleanup/recent-source contract changed",
        )


def _exercise_team_kit(
    team_kit_module: object, uniform_catalog: object, facade: object,
) -> None:
    """Exercise the retail-free Team Kit selection and manifest contracts."""

    sets = team_kit_module.select_team_uniform_sets(
        uniform_catalog, asset_code="18", variant=0, sides="BOTH"
    )
    require(
        tuple(item.selector for item in sets) == ("18H0", "18A0"),
        "Team Kit HOME/AWAY selection contract changed",
    )
    assets = tuple(
        asset
        for uniform_set in sets
        for asset in uniform_catalog.assets_for_set(uniform_set.selector)
    )
    paths = tuple(team_kit_module._component_relative(asset) for asset in assets)
    require(
        len(assets) == 78
        and len(set(paths)) == 78
        and all(path.startswith("SETS/") and path.endswith(".png") for path in paths),
        "Team Kit complete-set path contract changed",
    )
    guide = team_kit_module._guide(sets).decode("utf-8")
    require(
        "private working export" in guide
        and "do not upload or distribute" in guide
        and "one Undo action" in guide
        and ".2k5mod" in guide,
        "Team Kit retail/private/Undo guidance changed",
    )
    service = team_kit_module.TeamKitBundleService(uniform_catalog, object())
    require(
        service.catalog is uniform_catalog
        and callable(getattr(facade, "export_team_kit_sets", None))
        and callable(getattr(facade, "export_team_kit", None))
        and callable(getattr(facade, "import_team_kit", None)),
        "Team Kit service or facade routes are missing",
    )


def _exercise_texture_master(texture_master: object) -> None:
    """Round-trip a retail-free master with one native-canvas edit."""

    from PIL import Image

    with tempfile.TemporaryDirectory(prefix="2k5-runtime-master-") as name:
        root = Path(name)
        source = root / "user-source.png"
        Image.new("RGBA", (32, 16), (20, 80, 140, 255)).save(source)
        baseline = root / "baseline.png"
        Image.new("RGBA", (8, 8), (20, 80, 140, 255)).save(baseline)
        final = root / "final.png"
        edited = Image.open(baseline).copy()
        edited.putpixel((1, 2), (255, 20, 90, 128))
        edited.save(final)
        archive = texture_master.save_texture_master_bundle(
            source_image=source,
            destination=root / "fixture.2ktexmaster",
            asset_id="runtime.user.texture",
            editor_target="nfl2k5_xbox",
            native_width=8,
            native_height=8,
            compiled_native_png=final,
            compiled_native_baseline_png=baseline,
            high_resolution_scale=2,
            editor_transform={"operation": "runtime-native-edit"},
        )
        loaded = texture_master.load_texture_master_bundle(archive)
        require(
            loaded.manifest["native_raster_edit"]["changed_pixel_count"] == 1
            and loaded.native_png == final.read_bytes()
            and loaded.native_baseline_png == baseline.read_bytes(),
            "high-resolution texture-master runtime contract changed",
        )


def main() -> int:
    # Embeddable Python and -I do not add the script directory.
    sys.path.insert(0, str(ROOT / "packaging"))
    from runtime_dependencies import check_runtime_dependencies
    check_runtime_dependencies(ROOT)
    require(REPORTS.is_dir() and not REPORTS.is_symlink(),
            "reviewed target metadata directory is missing")
    actual_reports = {
        path.name for path in REPORTS.iterdir()
        if path.is_file() and not path.is_symlink()
    }
    require(actual_reports == REQUIRED_REPORTS,
            "release reports/assets must contain only the twelve reviewed metadata files")
    require(not os.path.lexists(REPORTS / PRIVATE_INVENTORY),
            "private 55 MiB user-XISO inventory was included in the release")
    require(COMPACT_CRIB.is_file() and not COMPACT_CRIB.is_symlink(),
            "compact retail-free Crib catalog is missing")
    require(
        COMPACT_UNIFORM_EQUIPMENT.is_file()
        and not COMPACT_UNIFORM_EQUIPMENT.is_symlink(),
        "compact uniform-equipment export catalog is missing",
    )
    require(
        STADIUM_GEOMETRY_CATALOG.is_file()
        and not STADIUM_GEOMETRY_CATALOG.is_symlink(),
        "bounded Stadium geometry catalog is missing",
    )
    for forbidden in ("extracted", "assets", "cache", "derived"):
        require(not os.path.lexists(ROOT / forbidden),
                f"private or retail-derived {forbidden} data was included in the release")

    product_modules = (
        "mod_editor.core.nfl2k5_my_career_prospects",
        "mod_editor.core.nfl2k5_weather",
        "mod_editor.core.nfl2k5_weather_haze",
        "mod_editor.core.nfl2k5_number_kerning",        # b76-k2
        "mod_editor.core.nfl2k5_team_number_scale",     # b776-ns1
        "mod_editor.core.nfl2k5_modern_numbers",        # b81 modern numbers
        "mod_editor.core.nfl2k5_helmet_side_numbers",   # b81 helmet-sides
        "mod_editor.core.nfl2k5_player_parts",          # b81 helmets
        "mod_editor.core.nfl2k5_player_scenes",         # b81 helmets
        "mod_editor.core.nfl2k5_guardian_cap_nxt",      # b81 helmets
        "mod_editor.core.nfl2k5_super_bowl_patch",      # b81
        "mod_editor.core.nfl2k5_equipment_pieces",      # b81 equipment
        "mod_editor.core.nfl2k5_hair_pieces",           # b81 hair
        "mod_editor.core.nfl2k5_helmet_types",          # b81 helmets
        "mod_editor.core.nfl2k5_rain_snow",             # b81 rain and snow
        "mod_editor.core.nfl2k5_rain_snow_code",        # b81 rain and snow
        "mod_editor.core.nfl2k5_snow_ground",           # b81 snow on the field
        "mod_editor.core.nfl2k5_snow_ground_code",      # b81 snow on the field
        "mod_editor.core.nfl2k5_classic_crowd",         # b81-seamen
        "mod_editor.core.nfl2k5_sportscenter_news",     # b81 sportscenter
        "mod_editor.core.nfl2k5_trade_story_guard",     # b81: its trade repairs in place, for 64 MB
        "mod_editor.core.nfl2k5_save_room",             # b82: room before an older league goes, without the footer
        "mod_editor.core.nfl2k5_injured_reserve_screen",       # b81 ir-screen
        "mod_editor.core.nfl2k5_injured_reserve_screen_code",  # b81 ir-screen: its runtime template
        "mod_editor.core.nfl2k5_roster_refusals",              # b81: messages for a full roster
        "mod_editor.core.nfl2k5_playing_hurt",                 # hf812: a smaller drop for a man who plays hurt
        "mod_editor.core.nfl2k5_trade_slots",                  # b82: three players and three picks a side
        "mod_editor.core.nfl2k5_trade_value",                  # b81: what players are worth in trades
        "mod_editor.core.nfl2k5_sportscenter_lines",    # b81 sportscenter
        "mod_editor.core.nfl2k5_play_calling",          # b81-playbooks
        "mod_editor.core.nfl2k5_play_calling_code",     # b81-playbooks: its assembled page
        "mod_editor.core.nfl2k5_coach_pick",            # b81-playbooks: Coach's Pick
        "mod_editor.core.nfl2k5_coach_pick_code",       # b81-playbooks: its assembled code
        "mod_editor.core.nfl2k5_run_lane",              # b81-playbooks: the CPU's reading of outside runs
        "mod_editor.core.nfl2k5_broadcast_look",                # b81: the broadcast look
        "mod_editor.core.nfl2k5_playcall_look",                 # b81: the broadcast look
        "mod_editor.core.nfl2k5_last_play_look",                # b81: the broadcast look
        "mod_editor.core.nfl2k5_old_club_marks",                # b82: old clubs on the scorebar
        "mod_editor.core.nfl2k5_pause_look",                    # b81: the broadcast look
        "mod_editor.core.nfl2k5_menu_look",                     # b82: the menus
        "mod_editor.core.nfl2k5_menu_marks",
        "mod_editor.core.nfl2k5_create_pages",
        "mod_editor.core.nfl2k5_game_ticker",
        "mod_editor.core.nfl2k5_game_ticker_code",
        "mod_editor.core.nfl2k5_game_ticker_code_b81",
        "mod_editor.core.nfl2k5_gamecast_live",
        "mod_editor.core.nfl2k5_loading_show",
        "mod_editor.core.nfl2k5_main_menu_film",
        "mod_editor.core.nfl2k5_moments_look",
        "mod_editor.core.nfl2k5_controller_assign",
        "mod_editor.core.nfl2k5_fantasy_leaders",
        "mod_editor.core.nfl2k5_team_select",
        "mod_editor.core.nfl2k5_team_select_draw",
        "mod_editor.core.nfl2k5_mynfl_pages",
        "mod_editor.core.nfl2k5_mynfl_pages_code",
        "mod_editor.core.nfl2k5_player_card",
        "mod_editor.core.nfl2k5_manual_text",
        "mod_editor.core.nfl2k5_player_trophies",
        "mod_editor.core.nfl2k5_profile_pages",
        "mod_editor.core.nfl2k5_rest_pages",
        "mod_editor.core.nfl2k5_profile_pages_code",
        "mod_editor.core.nfl2k5_roster_table",
        "mod_editor.core.nfl2k5_sharp_helmets",
        "mod_editor.core.nfl2k5_sportscenter_code",
        "mod_editor.core.nfl2k5_sportscenter_look",
        "mod_editor.core.nfl2k5_sportscenter_studio",
        "mod_editor.core.nfl2k5_menu_areas",
        "mod_editor.core.nfl2k5_field_route_look",              # b81: the broadcast look
        "mod_editor.core.nfl2k5_caption_look",                  # b82: its messages on the field
        "mod_editor.core.nfl2k5_player_marker_look",            # b82: its marks at the players
        "mod_editor.core.nfl2k5_field_bars_look",
        "mod_editor.core.nfl2k5_player_label_look",
        "mod_editor.core.nfl2k5_audible_look",                  # b82: its audible panel
        "mod_editor.core.nfl2k5_new_league",                    # b82: Existing Injuries, Auto Save On
        "mod_editor.core.nfl2k5_new_league_code",
        "mod_editor.core.nfl2k5_open_catch",                    # b81: the catch roll off an open receiver's arm or chest
        "mod_editor.core.nfl2k5_open_catch_code",
        "mod_editor.core.nfl2k5_qb_break",                      # b81: a person's quarterback can break a tackle past the line
        "mod_editor.core.nfl2k5_qb_break_code",
        "mod_editor.core.nfl2k5_career_starter",                 # hotfix 81.2: a healthy first MyPlayer starts
        "mod_editor.core.nfl2k5_sim_rb_injuries_b780",  # b81 sportscenter: the frozen previous revision
        "mod_editor.core.nfl2k5_sim_rb_injuries_b81",   # b81 economy2: the frozen 2%-rotation revision
        "mod_editor.core.exact_math",                   # b76.3: the stadium models' platform-independent math
        "mod_editor.core.nfl2k5_modern_color",
        "mod_editor.core.nfl2k5_presentation_standalone",
        "mod_editor.core.nfl2k5_espn_marks",
        "mod_editor.core.nfl2k5_presentation_scenes",   # b76-p2
        "mod_editor.core.nfl2k5_espn_wipes_boards",     # b76-p2
        "mod_editor.core.nfl2k5_espn_cards",            # b81
        "mod_editor.core.nfl2k5_espn_cards_b811",       # hotfix 81.2: the coin toss card of v0.10, renewed in place
        "mod_editor.core.nfl2k5_espn_panels",           # b81
        "mod_editor.core.nfl2k5_kick_meter_2026",       # b76-km
        "mod_editor.core.nfl2k5_indicator_names",      # b773-nm1 private atlas compiler
        "mod_editor.core.nfl2k5_modern_goalposts",      # b77-v1
        "mod_editor.core.nfl2k5_rules_patch",
        "mod_editor.core.nfl2k5_coin_defer",
        "mod_editor.core.nfl2k5_coin_defer_code",
        "mod_editor.core.nfl2k5_coin_defer_code_b81",            # hotfix 81.2
        "mod_editor.core.nfl2k5_coin_toss",                      # hotfix 81.2
        "mod_editor.core.nfl2k5_coin_toss_code",                 # hotfix 81.2
        "mod_editor.core.nfl2k5_decided_clock",
        "mod_editor.core.nfl2k5_decided_clock_code",
        "mod_editor.core.nfl2k5_cpu_scrambles",
        "mod_editor.core.nfl2k5_cpu_scrambles_code",
        "tools.nfl2k5_weather_editor",
        "tools.nfl2k5_weather_time_of_day",
        "tools.nfl2k5_weather_native_probe",
        "tools.nfl2k5_modern_rules",

        "mod_editor.core.nfl2k5_momentum",
        "mod_editor.core.nfl2k5_momentum_code",
        "mod_editor.core.nfl2k5_defensive_try",
        "mod_editor.core.nfl2k5_zone_drop",
        "mod_editor.core.nfl2k5_roster_storage",
        "mod_editor.core.nfl2k5_music_playlist",
        "mod_editor.core.nfl2k5_music_playlist_code",
        "mod_editor.core.nfl2k5_music_playlist_code_b80",
        "mod_editor.core.nfl2k5_practice_squad_screen",
        "mod_editor.core.nfl2k5_practice_squad_screen_code",
        "mod_editor.core.nfl2k5_abilities_runtime",
        "mod_editor.core.nfl2k5_abilities_runtime_code",
        "mod_editor.core.nfl2k5_human_tap_burst",
        "mod_editor.core.nfl2k5_qb_spy_runtime",
        "mod_editor.core.nfl2k5_qb_spy_runtime_code",
        "mod_editor.core.nfl2k5_calendar_engine",
        "mod_editor.core.nfl2k5_calendar_engine_code",
        "mod_editor.core.nfl2k5_hires_pack",
        "mod_editor.core.nfl2k5_hires_texture",
        "mod_editor.core.nfl2k5_gameplay_lever",
        "mod_editor.core.nfl2k5_coverage_slider",
        "mod_editor.core.nfl2k5_scramble_tuning",
        "mod_editor.core.nfl2k5_throw_arc",
        "mod_editor.core.nfl2k5_roster_ages",
        "mod_editor.core.nfl2k5_team_names_2026",
        "mod_editor.core.nfl2k5_cave_oracle",
        "mod_editor.gui.play_designer_qt",
        "mod_editor.gui.create_play_wizard_qt",
        "mod_editor.core.nfl2k5_play_codec",
        "mod_editor.core.nfl2k5_play_library",
        "mod_editor.core.nfl2k5_offense_concepts",       # b77-p48o: modern offense concept engine
        "mod_editor.core.nfl2k5_offense_modern",         # b776-pb1: modern catalog (routes, formations, runs)
        "mod_editor.core.nfl2k5_playbook_lint",          # b77-p13: playbook execution linter + repair rules
        "mod_editor.gui.animations_panel_qt",
        "mod_editor.core.nfl2k5_animation_math",
        "mod_editor.core.nfl2k5_animation",
        "mod_editor.core.nfl2k5_screen_timing",
        "mod_editor.core.nfl2k5_p8_texture_writer",
        "mod_editor.core.nfl2k5_guardian_cap",
        "mod_editor.__main__",
        "mod_editor.core.capabilities",
        "mod_editor.core.controller",
        "mod_editor.core.image_fit",
        "mod_editor.core.product_catalog",
        "mod_editor.core.texture_master",
        "mod_editor.core.nfl2k5_source_cache",
        "mod_editor.core.nfl2k5_asset_io",
        "mod_editor.core.nfl2k5_uniform_catalog",
        "mod_editor.core.nfl2k5_extended_visual_catalog",
        "mod_editor.core.nfl2k5_extended_visual_io",
        "mod_editor.core.nfl2k5_build_service",
        "mod_editor.core.nfl2k5_compile_cache",
        "mod_editor.core.nfl2k5_stage_cache",                     # b791-h6 project-stage cache
        "mod_editor.core.nfl2k5_late_steps",
        "mod_editor.core.nfl2k5_text_catalog",
        "mod_editor.core.nfl2k5_safe_text_banks",
        "mod_editor.core.nfl2k5_audio_catalog",
        "mod_editor.core.nfl2k5_audio_containment_fingerprints",
        "mod_editor.core.nfl2k5_audio_origin_authorization",
        "mod_editor.core.nfl2k5_audio_origin_preparation",
        "mod_editor.core.nfl2k5_audio_source_containment",
        "mod_editor.core.nfl2k5_audio_source_fingerprints",
        "mod_editor.core.nfl2k5_audio_source_scan",
        "mod_editor.core.nfl2k5_audo_fixed_slots",
        "mod_editor.core.nfl2k5_ausb_build_adapter",
        "mod_editor.core.nfl2k5_ausb_fixed_slots",
        "mod_editor.core.nfl2k5_crib",
        "mod_editor.core.nfl2k5_formation_play_writer",
        "nfl2k5_ps2_save_verify",
        "nfl2k5_ps2_save",
        "mod_editor.core.ps2_save_service",
        "mod_editor.gui.ps2_save_dialog_qt",
        "mod_editor.core.nfl2k5_playbook_inspector",
        "mod_editor.core.nfl2k5_play_intents",
        "mod_editor.core.nfl2k5_playbook_pack",
        "mod_editor.core.playbook_package_rule_spike",
        "mod_editor.core.nfl2k5_universal_asset_index",
        "mod_editor.core.nfl2k5_scorebug_unified_adapter",
        "mod_editor.core.nfl2k5_stadium_cache",
        "mod_editor.core.nfl2k5_stadium_studio",
        "mod_editor.core.nfl2k5_stadium_texture_writer",
        "mod_editor.core.nfl_audio",
        "mod_editor.core.nfl_audio_provider",
        "mod_editor.core.providers",
        "mod_editor.studio.audio_annotations",
        "mod_editor.studio.project_archive",
        "mod_editor.studio.session",
        "mod_editor.studio.audio_replacement_pack",
        "mod_editor.studio.uniform_bundle",
        "mod_editor.studio.facade",
        "mod_editor.studio.workspace_state",
        "mod_editor.gui.audio_panel_qt",
        "mod_editor.gui.audio_waveform_qt",
        "mod_editor.gui.crib_panel_qt",
        "mod_editor.gui.gameplay_panel_qt",
        "mod_editor.gui.menus_panel_qt",
        "mod_editor.gui.playbooks_panel_qt",
        "mod_editor.gui.playbook_pack_dialog_qt",
        "mod_editor.gui.stadium_viewer",
        "mod_editor.core.nfl2k5_models",
        "mod_editor.core.nfl2k5_model_project",
        "mod_editor.core.nfl2k5_model_project_session",
        "mod_editor.core.nfl2k5_model_skeleton",
        "mod_editor.core.self_update",
        "mod_editor.core.web_access",
        "mod_editor.core.nfl2k5_team_column",
        "mod_editor.core.nfl2k5_rdata_sites",
        "mod_editor.core.nfl2k5_elbow_options",
        "mod_editor.core.nfl2k5_lineman_rating",
        "mod_editor.core.nfl2k5_display_list_stability",
        "mod_editor.core.nfl2k5_resource_load_guard",
        "mod_editor.core.nfl2k5_loader_wakeup",
        "mod_editor.core.nfl2k5_rb_rename",
        "mod_editor.core.nfl2k5_name_keyboard",
        "mod_editor.core.nfl2k5_position_row",
        "mod_editor.core.nfl2k5_probowl_order",
        "mod_editor.core.nfl2k5_penalties",
        "mod_editor.core.nfl2k5_uniform_choice",
        "mod_editor.core.nfl2k5_franchise_practice",
        "mod_editor.core.nfl2k5_kick_laces",
        "mod_editor.core.nfl2k5_punter_holder",
        "mod_editor.core.nfl2k5_dynamic_kickoff",
        "mod_editor.core.nfl2k5_depth_chart_rows",
        "mod_editor.core.nfl2k5_depth_chart_storage",
        "mod_editor.core.nfl2k5_special_roles",
        "mod_editor.core.nfl2k5_practice_squad",
        "mod_editor.core.nfl2k5_practice_squad_runtime",
        "mod_editor.core.nfl2k5_practice_reserves",
        "mod_editor.core.nfl2k5_depth_locks",
        "mod_editor.core.nfl2k5_season_cap",
        "mod_editor.core.nfl2k5_xbe_space",
        "mod_editor.core.nfl2k5_camera",
        "mod_editor.core.nfl2k5_bump_strength",
        "mod_editor.core.nfl2k5_draft_ai",
        "mod_editor.core.nfl2k5_dynamic_kickoff_relocated",
        "mod_editor.core.nfl2k5_playoff_picture",
        "mod_editor.core.nfl2k5_team_history",
        "mod_editor.core.nfl2k5_career_stats",
        "mod_editor.core.nfl2k5_save_rost",
        "mod_editor.core.nfl2k5_college_check",
        "mod_editor.core.nfl2k5_franchise_save",
        "mod_editor.core.nfl2k5_staff_ui",                       # b780-c4 Rosters > Coaches
        "mod_editor.core.nfl2k5_prospect_names",
        "mod_editor.core.nfl2k5_commentary_final",
        "mod_editor.core.nfl2k5_seven_on_seven",
        "mod_editor.core.nfl2k5_boot_logo",
        "mod_editor.core.nfl2k5_seven_on_seven_book",
        "mod_editor.core.nfl2k5_depth_roles",
        "mod_editor.core.nfl2k5_player_star",
        "mod_editor.core.nfl2k5_player_tags",
        "mod_editor.core.nfl2k5_roster_records",
        "mod_editor.core.nfl2k5_roster_save_to_disc",
        "mod_editor.core.nfl2k5_roster_snapshot",
        "mod_editor.core.nfl2k5_espn25_scenarios",
        "mod_editor.core.nfl2k5_espn25_rosters",
        "mod_editor.gui.models_panel_qt",
        "mod_editor.gui.roster_editor_panel_qt",
        "mod_editor.gui.espn25_panel_qt",
        "mod_editor.gui.franchise_panel_qt",
        "mod_editor.gui.franchise_stats_qt",                     # b81 R41 Team Stats and Box score
        "mod_editor.gui.coaches_panel_qt",                       # b780-c4 Rosters > Coaches
        "mod_editor.gui.task_delivery",
        "mod_editor.gui.ux_text",
        "mod_editor.gui.text_rosters_panel",
        "mod_editor.gui.studio_qt",
        "mod_editor.core.nfl2k5_scorebug_runtime",
        "mod_editor.core.nfl2k5_scorebug_resources",
        "mod_editor.core.nfl2k5_scorebug_ingame",
        "mod_editor.core.nfl2k5_scorebug_template",
        "mod_editor.core.nfl2k5_scorebug_author",
        "mod_editor.core.build_choices",
        "mod_editor.core.build_feedback",
        "mod_editor.core.build_steps",
        "mod_editor.core.build_report",
        "mod_editor.core.image_use",
        "mod_editor.core.nfl2k5_digit_preview",
        "mod_editor.core.nfl2k5_digit_art",
        "mod_editor.core.nfl2k5_digit_sheet",
        "mod_editor.core.nfl2k5_digit_texture",
        "mod_editor.core.nfl2k5_equipment_import",
        "mod_editor.core.nfl2k5_equipment_import_intent",
        "mod_editor.core.nfl2k5_equipment_lz",
        "mod_editor.gui.equipment_texture_import_dialog",
        "mod_editor.core.nfl2k5_scorebar_v3",
        "mod_editor.core.nfl2k5_scorebug_exact",
        "mod_editor.core.nfl2k5_scorebug_fonts",
        "mod_editor.core.nfl2k5_music_policy",
        "mod_editor.core.nfl2k5_music_catalog",
        "mod_editor.core.nfl2k5_music_build",
        "mod_editor.core.nfl2k5_music_banks",
        "mod_editor.core.nfl2k5_music_conform",
        "mod_editor.core.nfl2k5_music_metadata",
        "mod_editor.core.nfl2k5_music_storage",
        "mod_editor.core.nfl2k5_music_archive",
        "mod_editor.studio.music_service",
        "mod_editor.gui.music_panel_qt",
        "mod_editor.gui.scorebug_studio_panel_qt",
        "mod_editor.gui.gameplay_project_ui",
        "mod_editor.gui.colour_lighting_qt",
        "mod_editor.core.nfl2k5_animation_bones",
        "mod_editor.core.nfl2k5_animation_import",
        "mod_editor.core.nfl2k5_animation_xbe",
        "mod_editor.core.nfl2k5_build_settings",
        "mod_editor.core.nfl2k5_crib_reclaim",
        "mod_editor.core.nfl2k5_franchise_2026",
        "mod_editor.core.nfl2k5_franchise_2026_code",
        "mod_editor.core.nfl2k5_franchise_autosave",
        "mod_editor.core.nfl2k5_franchise_autosave_code",
        "mod_editor.core.nfl2k5_guardian_overlay",
        "mod_editor.core.nfl2k5_guardian_overlay_code",
        "mod_editor.core.nfl2k5_guardian_resources",
        "mod_editor.core.nfl2k5_hires_budget",
        "mod_editor.core.nfl2k5_hires_catalog",
        "mod_editor.core.nfl2k5_hires_evidence",
        "mod_editor.core.nfl2k5_hires_layouts",
        "mod_editor.core.nfl2k5_modern_naming",
        "mod_editor.core.nfl2k5_my_career",
        "mod_editor.core.nfl2k5_my_career_code",
        "mod_editor.core.nfl2k5_my_career_mode",
        "mod_editor.core.nfl2k5_my_career_mode_code",
        "mod_editor.core.nfl2k5_my_career_mode_code_b81",
        "mod_editor.core.nfl2k5_my_career_save",
        "mod_editor.core.nfl2k5_patch_cli",
        "mod_editor.core.nfl2k5_play_rules",
        "mod_editor.core.nfl2k5_read_option_runtime",
        "mod_editor.core.nfl2k5_read_option_runtime_code",
        "mod_editor.core.nfl2k5_resource_growth",
        "mod_editor.core.nfl2k5_roster_arena",
        "mod_editor.core.nfl2k5_roster_arena_code",
        "mod_editor.core.nfl2k5_roster_arena_code_b78",
        "mod_editor.core.nfl2k5_roster_arena_code_b81",
        "mod_editor.core.nfl2k5_roster_arena_growth",
        "mod_editor.core.nfl2k5_roster_arena_image",
        "mod_editor.core.nfl2k5_screen_hooks",
        "mod_editor.core.nfl2k5_coverage_trail",
        "mod_editor.core.nfl2k5_coverage_trail_code",
        "mod_editor.core.nfl2k5_coverage_hitch_code",               # b780 cv1: the moving arrival brake template
        "mod_editor.core.nfl2k5_franchise_edit_player",
        "mod_editor.core.nfl2k5_cpu_money_downs",
        "mod_editor.core.nfl2k5_cpu_money_downs_code",
        "mod_editor.core.nfl2k5_weekly_prep",
        "mod_editor.core.nfl2k5_weekly_prep_code",
        "mod_editor.core.nfl2k5_weekly_prep_save",
        "mod_editor.core.nfl2k5_historic_teams_quick_game",       # b76-h1
        "mod_editor.core.nfl2k5_historic_teams_quick_game_code",  # b76-h1
        "mod_editor.core.nfl2k5_espn25_more_moments",             # b76-m1
        "mod_editor.core.nfl2k5_espn25_more_moments_code",        # b76-m1
        "mod_editor.core.nfl2k5_historic_styles",                 # b76-m1: spare styles for historic teams
        "mod_editor.core.nfl2k5_uniform_slots",                   # b77-u3s: uniform style slots and the 2026 plan
        "mod_editor.core.nfl2k5_era_kits",                         # b773-i4: the five Anniversary era kits
        "mod_editor.core.nfl2k5_moment_kits",                      # b775-ek1: game-accurate Anniversary kits (new slots)
        "mod_editor.core.nfl2k5_moments_name",
        "mod_editor.core.nfl2k5_moment_scans",                     # b776-fs1: retail face scans copied into unused head ids
        "mod_editor.core.nfl2k5_softdrink_roster",                # hf812: whose roster a disc gets, and whether the faces fit it
        "mod_editor.core.nfl2k5_unc_bowl_uniforms",               # v0.6.1: the two Unc Bowl kits
        "mod_editor.core.nfl2k5_nyg_numbers",                    # b772: Giants plain white shoulders
        "mod_editor.core.nfl2k5_kit_fixes_2026",                 # b772-uf1: 2026 home/away kit art fixes
        "mod_editor.core.nfl2k5_team_sleeves",                   # b778-sl1: team-coloured long sleeves
        "mod_editor.core.nfl2k5_menu_icon_uf3",                  # b773-uf3: the Pittsburgh road miniature
        "mod_editor.core.nfl2k5_pants_hem_2026",                 # b773-pa1: the modern above-the-knee pants hem
        "mod_editor.core.nfl2k5_glyph_fixes_2026",               # b776-fn2: Bears/Chiefs nameplate letters, Titans 7
        "mod_editor.core.nfl2k5_menu_chiefs_2026",               # b776-ku1: Chiefs menu cards in the 2026 red
        "mod_editor.core.nfl2k5_menu_helmet_w2026",              # b773-hu1: Washington menu helmets, 2026 W
        "mod_editor.core.nfl2k5_anniversary_kickoff",             # b76-vb3
        "mod_editor.core.nfl2k5_k128",                            # b76-k1
        "mod_editor.core.nfl2k5_console_memory",                  # b780-m64b: the 128 MB / 64 MB build target
        "mod_editor.core.softdrink_pack",                         # b81: where the release files are, download and check
        "mod_editor.gui.studio_style",                            # b81: the one style sheet
        "mod_editor.gui.session_folders",                         # b81: temporary folders of one window
        "mod_editor.gui.option_texts",                            # b81: what the option rows say
        "mod_editor.core.studio_storage",                        # b81: files kept for the next build
        "mod_editor.gui.disk_space_qt",                          # b81: their size and removal
        "mod_editor.gui.home_qt",                                 # b81: the first page
        "mod_editor.gui.softdrink_setup_qt",                      # b81: Install SOFTDRINK 2K28
        "mod_editor.core.nfl2k5_memory_budget",                   # b780-m64a: the 64 MB memory model the target reads
        "mod_editor.core.nfl2k5_letter_grades_attributes",          # b773-lg2
        "mod_editor.core.nfl2k5_letter_grades",                   # b77-f4
        "mod_editor.core.nfl2k5_letter_grades_code",              # b77-f4
        "mod_editor.core.nfl2k5_letter_grades_progress",          # b77-f4b
        "mod_editor.core.nfl2k5_period_goalposts",                # b77-v1b
        "mod_editor.core.nfl2k5_cpu_qb_reads",                    # b776-ai2
        "mod_editor.core.nfl2k5_cpu_qb_reads_code",               # b776-ai2
        "mod_editor.core.nfl2k5_db_ball_play",                    # b776-ai2
        "mod_editor.core.nfl2k5_db_ball_play_code",               # b776-ai2
        "mod_editor.core.nfl2k5_dive_window",                     # b780-cv3
        "mod_editor.core.nfl2k5_dive_window_code",                # b780-cv3
        "mod_editor.core.nfl2k5_run_blocking",                    # b777-ol1
        "mod_editor.core.nfl2k5_run_blocking_code",               # b777-ol1
        "mod_editor.core.nfl2k5_pass_protection",                 # b778-pr1
        "mod_editor.core.nfl2k5_pass_protection_code",            # b778-pr1
        "mod_editor.core.nfl2k5_pass_rush_stats",                 # b779-st1
        "mod_editor.core.nfl2k5_pass_rush_stats_code",            # b779-st1
        "mod_editor.core.nfl2k5_cpu_passer_iq",                   # b780 a-passer
        "mod_editor.core.nfl2k5_cpu_passer_iq_code",              # b780 a-passer
        "mod_editor.core.nfl2k5_cpu_passer_rules",                # b81
        "mod_editor.core.nfl2k5_cpu_passer_rules_code",           # b81
        "mod_editor.core.nfl2k5_carrier_burst",                   # b81
        "mod_editor.core.nfl2k5_carrier_burst_code",              # b81
        "mod_editor.core.nfl2k5_person_runs",                     # b81
        "mod_editor.core.nfl2k5_person_runs_code",                # b81
        "mod_editor.core.nfl2k5_champion_props",                  # b81
        "mod_editor.core.nfl2k5_super_bowl_sites",                # b81
        "mod_editor.core.nfl2k5_super_bowl_sites_code",           # b81
        "mod_editor.core.nfl2k5_protection_calls",                # b780 p1-slide
        "mod_editor.core.nfl2k5_intro_autoskip",                  # b780-mem1
        "mod_editor.core.nfl2k5_protection_calls_code",           # b780 p1-slide
        "mod_editor.core.nfl2k5_qb_accuracy",                     # b777-qb3
        "mod_editor.core.nfl2k5_qb_accuracy_code",                # b777-qb3
        "mod_editor.core.nfl2k5_formation_art_spacing",           # b777-tp1
        "mod_editor.core.nfl2k5_force_out",                       # b778-fo1
        "mod_editor.core.nfl2k5_module_loader",                   # b778-xs1
        "mod_editor.core.nfl2k5_crib_trophy_room",                # b778-xs1
        "mod_editor.core.nfl2k5_inbox_standings",                 # b778-pc3
        "mod_editor.core.nfl2k5_rookie_faces",                    # b778-rh1
        "mod_editor.core.nfl2k5_real_portraits",                  # b779-pt1
        "mod_editor.core.nfl2k5_portrait_preview",                # b81 R11
        "mod_editor.core.nfl2k5_team_transfer",                   # b81 wave 3
        "mod_editor.core.nfl2k5_team_stats",                      # b81 R41
        "mod_editor.core.nfl2k5_depth_file",                      # b81 R43 F13
        "mod_editor.core.nfl2k5_player_health",                   # b81 finn-r2 Heal Player
        "mod_editor.core.nfl2k5_coach_file",                      # b81 R2 (Finn coach file)
        "mod_editor.core.nfl2k5_ps2_rosters",                     # b81 wave 3
        "mod_editor.core.nfl2k5_practice_injuries",               # b778-pi1
        "mod_editor.core.nfl2k5_ball_carrier_ai",                 # b778-ai5
        "mod_editor.core.nfl2k5_runner_vision",                   # b780 cv2-runner
        "mod_editor.core.nfl2k5_return_coverage",                  # b778-kr1
        "mod_editor.core.nfl2k5_catch_snap_limit",                 # b780-cv4
        "mod_editor.core.nfl2k5_speed_threshold",                  # b780-cv5
        "mod_editor.core.nfl2k5_speed_threshold_code",             # b780-cv5
        "mod_editor.core.nfl2k5_cpu_third_down",                   # b778-ai8
        "mod_editor.core.nfl2k5_alien_prospect",                  # b778-ee1
        "mod_editor.core.nfl2k5_player_faces_b81",                # b81 stream-faces
        "mod_editor.core.nfl2k5_player_heads",                    # b81 faces
        "mod_editor.core.nfl2k5_head_blocks",                     # b81 faces
        "mod_editor.core.nfl2k5_skin_tones",                      # b81 faces
        "mod_editor.core.nfl2k5_backfield_cards",
        "mod_editor.core.nfl2k5_gadget_play",                     # beta 81 Q62
        "mod_editor.core.nfl2k5_gadget_play_code",                # beta 81 Q62
        "mod_editor.core.nfl2k5_sportscenter_lineup",             # b778-sc2, in-place
        "mod_editor.core.nfl2k5_draft_clock",                     # b778-dr1
        "mod_editor.core.nfl2k5_weekly_progression",              # b778-pg1
        "mod_editor.core.nfl2k5_player_progress_screen",          # b778-pg2
        "mod_editor.core.nfl2k5_franchise_extension",             # b780 j23
        "mod_editor.core.nfl2k5_franchise_footer",                # b780 j23
        "mod_editor.core.nfl2k5_history",                         # b780 j23
        "mod_editor.core.nfl2k5_contract_college_guard",          # b778-cr1
        "mod_editor.core.nfl2k5_load_user_team_guard",            # b780 mc1
        "mod_editor.core.nfl2k5_save_list_type_guard",            # b780 mc1
        "mod_editor.core.nfl2k5_substitution_limit",              # hotfix 81.2
        "mod_editor.core.nfl2k5_show_block_guard",                # b81 ot-crash
        "mod_editor.core.nfl2k5_play_clips",                      # the show block guard's step installs it
        "mod_editor.core.nfl2k5_coach_career_fix",                # b780 c1 (wired at b780-int)
        "mod_editor.core.nfl2k5_overturn_log",                    # hotfix 81.1
        "mod_editor.core.nfl2k5_suggested_call",                  # hotfix 81.2
        "mod_editor.core.nfl2k5_fantasy_pool",                    # hotfix 81.2
        "mod_editor.core.nfl2k5_sim_cb_tackles",                  # b778-cb1
        "mod_editor.core.nfl2k5_sim_rb_injuries",                 # b779-sim2
        "mod_editor.core.nfl2k5_injured_reserve",                 # b780 IR1
        "mod_editor.core.nfl2k5_injured_reserve_code",            # b780 IR1
        "mod_editor.core.nfl2k5_injured_reserve_save",            # b780 IR1
        "mod_editor.core.nfl2k5_sim_realism",                     # b779-sim2 r4
        "mod_editor.core.nfl2k5_sim_outcomes",                    # b81 game outcomes
        "mod_editor.core.nfl2k5_coach_carousel",                  # b780-c6
        "mod_editor.core.nfl2k5_standings_records",               # b780-j1
        "mod_editor.core.nfl2k5_standings_records_code",          # b780-j1
        "mod_editor.core.nfl2k5_rookie_caps",                     # b81
        "mod_editor.core.nfl2k5_line_play",                       # b81
        "mod_editor.core.nfl2k5_scramble_blocking",               # b780-cv7
        "mod_editor.core.nfl2k5_sim_stats",                      # b778-sim1, in-place
        "mod_editor.core.nfl2k5_quick_long_release",             # b780-c-release, in-place
        "mod_editor.core.nfl2k5_option_defaults",                # b779-df1, in-place
        "mod_editor.core.nfl2k5_slider_default",                 # b81, in-place
        "mod_editor.core.nfl2k5_forward_pass_line",              # b81, in-place
        "mod_editor.core.nfl2k5_smooth_names",                   # b81, in-place
        "mod_editor.core.nfl2k5_heavy_neck",                     # b81, in-place
        "mod_editor.core.nfl2k5_first_person_helmet",            # b82, in-place
        "mod_editor.core.nfl2k5_small_y",                        # b82, in-place
        "mod_editor.core.nfl2k5_full_picture",                   # b81, in-place
        "mod_editor.core.nfl2k5_start_screen",                   # b81
        "mod_editor.core.nfl2k5_start_screen_code",              # b81, in-place
        "mod_editor.core.nfl2k5_title_any_button",               # b81, in-place
        "mod_editor.core.nfl2k5_name_small_c",                   # b81, in-place
        "mod_editor.core.nfl2k5_profile_defaults",               # b780-b10 (saved profiles take the new defaults)
        "mod_editor.core.nfl2k5_clock_led",                       # b778-sd4
        "mod_editor.core.nfl2k5_project_check",                   # b779-ce1 Check my project
        "mod_editor.core.nfl2k5_stadium_dry_run",                 # b791-h4 Check my project v2
        "mod_editor.core.nfl2k5_edit_survival",                   # b791-h4 edit-survival audit
        "mod_editor.core.nfl2k5_kickoff_blocking",                # b76-vb3 E1
        "mod_editor.core.nfl2k5_widescreen_menus",                # b76-vb3 D2
        "mod_editor.core.nfl2k5_team_logo_swap",                  # b76-pf P1
        "mod_editor.core.nfl2k5_playbook_pair",
        "mod_editor.core.nfl2k5_playbook_pair_code",
        "mod_editor.core.nfl2k5_deep_zone",
        "mod_editor.core.nfl2k5_deep_zone_code",
        "mod_editor.core.nfl2k5_deep_zone_bail",
        "mod_editor.core.nfl2k5_my_career_progression",
        "mod_editor.core.nfl2k5_match_coverage",
        "mod_editor.core.nfl2k5_defense_lint",                   # b77-p48d P5
        "mod_editor.core.nfl2k5_abilities_editor",
        "mod_editor.gui.abilities_panel_qt",
        "mod_editor.core.nfl2k5_screen_hooks_code",
        "mod_editor.core.nfl2k5_senior_bowl",
        "mod_editor.core.nfl2k5_senior_bowl_code",
        "mod_editor.core.nfl2k5_widescreen",
        "mod_editor.gui.beta62_options",
        "mod_editor.gui.modern_naming_panel_qt",
        "mod_editor.gui.my_career_panel_qt",
        "mod_editor.gui.play_info_panel_qt",
        "mod_editor.gui.play_rules_panel_qt",
        "mod_editor.gui.senior_bowl_panel_qt",
        "mod_editor.gui.stadium_blender_panel_qt",
    )
    for relative, expected_sha256 in RC29_AUDIO_ANNOTATION_RUNTIME_PINS.items():
        supplied = ROOT / relative
        require(
            supplied.is_file()
            and not supplied.is_symlink()
            and hashlib.sha256(supplied.read_bytes()).hexdigest()
            == expected_sha256,
            f"RC29 Audio annotation runtime pin changed: {relative}",
        )

    modules = {name: importlib.import_module(name) for name in product_modules}
    require(len(modules["mod_editor.core.nfl2k5_team_names_2026"].manifest()["teams"]) == 32,
            "2026 team-name manifest missing or changed")
    wide = modules["mod_editor.core.nfl2k5_widescreen"]
    require(wide.POLISH_VERSION == 4 and wide.EXPERIMENTAL is True
            and wide.RUNTIME_WITNESSED is False and bool(wide.HELP_TEXT), "widescreen v4 witness boundary changed")
    require(modules["mod_editor.core.nfl2k5_franchise_2026"].RUNTIME_READY is False,
            "franchise rules require a separately reviewed native event")
    require(modules["mod_editor.core.nfl2k5_senior_bowl"].NATIVE_EVENT_AVAILABLE is False,
            "Senior Bowl native launch must remain unavailable")
    budget = modules["mod_editor.core.nfl2k5_hires_budget"].model((), 1)
    require(budget["headroom_bytes"] is None and not budget["whole_game_fit_proved"],
            "Hi-res budgets must not promise whole-game fit")
    hires = modules["mod_editor.core.nfl2k5_hires_pack"]
    require(len(hires.ASSETS) == 2524 and len(hires.FAMILIES) == 6, "six-family Hi-res catalog changed")
    texture = modules["mod_editor.core.nfl2k5_hires_texture"]
    require(len(texture.PILOT_ASSETS) == 3 and sum(sum(w*h for w, h in asset.dimensions(2)) + 1024
            for asset in texture.PILOT_ASSETS) == 718336, "Hi-res pilot texture budget changed")
    with tempfile.TemporaryDirectory() as missing:
        require(hires.status({}, Path(missing) / "absent") == "foreign", "Hi-res missing-art refusal changed")
    _exercise_texture_master(modules["mod_editor.core.texture_master"])
    packs = modules["mod_editor.core.nfl2k5_playbook_pack"]
    require(packs.load_pack(ROOT / "data/playbooks/softdrink_modern_defense.2k5book").schema == packs.DEFENSE_SCHEMA,
            "bundled modern defense pack must retain its v2 intent schema")
    match = packs.load_pack(ROOT / "data/playbooks/softdrink_match_coverage.2k5book")
    require(match.schema == packs.DEFENSE_SCHEMA and len(match.plays) == 5 and packs.check_pack(match).ok,
            "bundled match coverage pack contract changed")
    option = packs.load_pack(ROOT / "data/playbooks/softdrink_option.2k5book")
    require(option.schema == packs.OPTION_SCHEMA and len(option.plays) == 8
            and not option.formations and packs.check_pack(option).ok, "bundled option pack contract changed")
    music = modules["mod_editor.core.nfl2k5_music_build"]
    music._banks_module()
    # ESPN Anniversary: the layout pins ship relative to the installed root, no executable owner
    espn = modules["mod_editor.core.nfl2k5_espn25_scenarios"]
    require(espn.MANIFEST == ROOT / "data/nfl2k5_espn25_layout.json" and espn.MANIFEST.is_file()
            and not espn.MANIFEST.is_symlink(), "NFL Moments layout pins missing from the installed root")
    espn_layout = espn.read_json(espn.MANIFEST)
    require(set(espn_layout) >= {"main", "situ", "rosters"} and len(espn_layout["rosters"]) == 75
            and espn.REQUESTS == () and espn.PLAN_SCHEMA == "nfl2k5.espn25.plan.v1",
            "NFL Moments layout pins or owner boundary changed")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    qt_app = QApplication.instance() or QApplication([])
    _exercise_beta69_game_wiring(modules)
    # A 4 KiB, one-player/one-team ROST constructed here keeps the shipped
    # closure independent of test fixtures, retail resources, and source paths.
    records = modules["mod_editor.core.nfl2k5_roster_records"]
    body = bytearray(4096)
    body[12:16] = b"ROST"
    struct.pack_into("<I", body, 16, 17)
    def relative(field, target):
        struct.pack_into("<i", body, field, target - field + 1)
    relative(20, records.OBJ_OFF)
    for count_field, table_field in records.POOL_FIELDS.values():
        relative(table_field, 0x200)
    struct.pack_into("<I", body, records.POOL_FIELDS["primary"][0], 1)
    relative(0x210, 0x900)
    relative(0x214, 0x904)
    body[0x900:0x908] = b"A\0\0\0B\0\0\0"
    struct.pack_into("<I", body, records.TEAM_COUNT_FIELD, 1)
    relative(records.TEAM_TABLE_FIELD, 0x300)
    roster_gui = modules["mod_editor.gui.roster_editor_panel_qt"]
    roster_panel = roster_gui.RosterEditorPanel()
    roster_panel.load_document(records.RosterDocument(body))
    age_dialog = roster_gui.AgeShiftDialog(roster_panel)
    require(age_dialog.source_year.value() == 2004 and age_dialog.target_year.value() == 2026
            and age_dialog.plan is not None, "explicit age review unavailable")
    require(roster_panel.document.to_body() == bytes(body), "age preview mutated the roster")
    age_dialog.close()
    age_dialog.deleteLater()
    require(not roster_panel.pages.isTabEnabled(roster_panel._espn25_index)
            and roster_panel.pages.tabText(roster_panel._espn25_index) == "NFL Moments",
            "NFL Moments subtab must stay disabled without a disc image")
    roster_panel.close()
    roster_panel.deleteLater()
    qt_app.processEvents()
    espn_panel = modules["mod_editor.gui.espn25_panel_qt"].Espn25Panel()
    require(espn_panel.moments.count() == 0 and not espn_panel.pending, "NFL Moments panel must start empty")
    espn_panel.close()
    espn_panel.deleteLater()
    qt_app.processEvents()
    panel = modules["mod_editor.gui.music_panel_qt"].MusicPanel()
    require(panel.service is None and not panel.operation_in_progress, "empty Music panel is not idle")
    panel.close()
    panel.deleteLater()
    qt_app.processEvents()
    studio = modules["mod_editor.core.nfl2k5_scorebug_author"]
    require([item.id for item in studio.presets()] == ["reference_v10", "fable_espn", "plain_dark", "retail_like"],
            "Scorebar Studio preset registry changed")
    with tempfile.TemporaryDirectory() as scratch:
        receipt = studio.Document.from_preset("plain_dark").save_folder(Path(scratch) / "bar")
        require(receipt["slot"]["fits"] and receipt["template"]["colours"] <= 128,
                "Scorebar Studio export no longer fits the scorebar slot")
    scorebar_page = modules["mod_editor.gui.scorebug_studio_panel_qt"].ScorebugStudioPanel()
    require(scorebar_page.layer_list.count() == 8 and not scorebar_page.is_dirty, "Scorebar Studio page is not idle")
    scorebar_page.close()
    scorebar_page.deleteLater()
    qt_app.processEvents()
    runtime = modules["mod_editor.core.nfl2k5_scorebug_runtime"]
    require(bool(runtime.REQUESTS) and runtime.status(b"bad") == "foreign", "runtime scorebug gate changed")
    art = modules["mod_editor.core.nfl2k5_scorebug_resources"]
    require(bool(art.runtime_panel_name(art.TEAM_LOGOS["MIN"]["asset_code"], "away", 3)), "runtime panel names unavailable")
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            importlib.import_module("nfl2k5_scorebug_reference").main(["--help"])
        except SystemExit as exc:
            require(exc.code == 0, "scorebug CLI help parser failed")
    for module_name in ("mod_editor.core.nfl2k5_roster_arena", "mod_editor.core.nfl2k5_roster_arena_image"):
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                modules[module_name].main(["--help"])
            except SystemExit as exc:
                require(exc.code == 0, "roster migration CLI unavailable")
    animation = modules["mod_editor.core.nfl2k5_animation"]
    for name in ("nfl_outer", "nfl_motion_inventory", "nfl_scene_probe", "nfl_scne_inventory", "nfl_txtr", "xbe_info"):
        animation._tool(name)
    cap = modules["mod_editor.core.nfl2k5_guardian_cap"]
    require(all(callable(getattr(cap, name, None)) for name in
                ("apply_resources", "image_status", "apply_to_image")), "guardian cap API missing")
    require(callable(modules["mod_editor.core.nfl2k5_models"].ModelSpanSource), "model span reader missing")
    require(callable(modules["mod_editor.core.nfl2k5_p8_texture_writer"].compile_live_helmet_span),
            "guardian helmet compiler missing")
    # The public release carries metadata; official marks are supplied separately.
    from mod_editor.core import nfl2k5_official_marks as official
    require(all(not (ROOT / relative).exists() for relative in official.CATALOG),
            "official marks must not be staged in the public release")
    # The GAMEDATA inventory still offers only the four graded marks.
    require(modules["mod_editor.core.nfl2k5_espn_marks"]._pins()
            and modules["mod_editor.core.nfl2k5_presentation_standalone"].offered_marks()
            == ("nfl_chiclet", "shield_espn", "espnLogo1", "z_ESPN_bug"),
            "ESPN presentation marks pins, art or GAMEDATA inventory changed")
    # b76-p2: the staged wipes and boards pins and art agree, and the six resources are the pinned set.
    require(modules["mod_editor.core.nfl2k5_espn_wipes_boards"]._pins()
            and [name for name, _outer, _chunk, _edits in modules["mod_editor.core.nfl2k5_espn_wipes_boards"].RESOURCES]
            == ["replay_wipe", "fullscreen_WipeElectricity", "fullscreen_WipeRedFlashy", "scoreboard", "helmetbumper",
                "playercard"]
            and callable(modules["mod_editor.core.nfl2k5_presentation_scenes"].compile_raw),
            "ESPN 2026 wipes and boards pins, art or resource set changed")
    # b76-km: the staged kick meter pins, art and geometry agree, and the three scenes are the pinned set.
    require(modules["mod_editor.core.nfl2k5_kick_meter_2026"].available()
            and modules["mod_editor.core.nfl2k5_kick_meter_2026"].RESOURCES
            == (("KickArrow", 75), ("KickMeter", 76), ("windmeter", 77)),
            "2026 kick meter pins, art, geometry or scene set changed")
    # b77-v1: the staged modern goalposts pins load, and the two shared goalpost scenes are the pinned set.
    require(modules["mod_editor.core.nfl2k5_modern_goalposts"].available()
            and modules["mod_editor.core.nfl2k5_modern_goalposts"].RESOURCES
            == (("goalpost_shadow", 71), ("goalpost", 88))
            and modules["mod_editor.core.nfl2k5_modern_goalposts"].xbe_status(b"") == "foreign",
            "modern goalposts pins or scene set changed")
    require(len(cap.matte_cap_rgba()) == 256 * 256 * 4 and cap.status(b"") == "foreign",
            "guardian artwork generation or foreign-byte gate changed")
    require(modules["mod_editor.core.nfl2k5_xbe_space"].status(b"") == "foreign",
            "extra patch space must refuse foreign bytes")
    require(bool(modules["mod_editor.core.nfl2k5_dynamic_kickoff_relocated"].REQUESTS),
            "relocated kickoff named allocations missing")

    for name in ("nfl2k5_momentum", "nfl2k5_defensive_try", "nfl2k5_zone_drop"):
        owner = modules["mod_editor.core." + name]
        require(bool(owner.REQUESTS) and owner.status(b"") == "foreign", name + " ownership/foreign gate missing")
        require(all(callable(getattr(owner, method, None)) for method in ("apply", "code_for")), name + " API missing")
    require(callable(modules["mod_editor.core.nfl2k5_momentum"].read_settings), "Momentum settings missing")
    college = modules["mod_editor.core.nfl2k5_college_check"]
    require(callable(college.scan) and callable(college.repair)
            and issubclass(college.CollegeCheckError, ValueError),
            "Check my rosters core (college scan/repair) missing")
    tool_modules = (
        "nfl2k5_match_coverage",
        "nfl2k5_music_banks",
        "nfl2k5_scorebug_reference",
        "nfl2k5_scorebug_layout",
        "nfl2k5_playbook_position_recode",
        "nfl_all_texture_xiso_workflow",
        "nfl_tset_png_import",
        "nfl_live_helmet_txtr_png_import",
        "nfl_vc_lz_fill",
        "nfl_txtr",
        "nfl_scene_probe",
        "nfl_outer",
        "apf_inner",
        "apf_outer",
        "nfl_resource_scan",
        "nfl2k5_visual_mod_project",
        "nfl_jersey_tset_targets",
        "nfl_sleeve_tset_targets",
        "nfl_pants_tset_targets",
        "nfl_live_helmet_txtr_targets",
        "nfl_live_numbers_nameplate_targets",
        "nfl_team_select_card_targets",
        "nfl_roster",
        "nfl_scorebug_png_import",
        "nfl_audo_wav_xiso_workflow",
        "nfl_crib_bar_monitor_png_xiso",
        "nfl_crib_team_photo_png_import",
        "nfl_crib_team_photo_targets",
        "nfl_scne_embedded_texture_png",
        "nfl_scne_gltf",
        "nfl_scne_inventory",
        "nfl_stadium_studio_cache",
        "nfl_static_gltf",
        "nfl2k5_playbook_pack",
        "nfl2k5_playbook_warm",
        "string_table_inventory",
    )
    loaded = {name: importlib.import_module(name) for name in tool_modules}

    capabilities_module = modules["mod_editor.core.capabilities"]
    product_catalog_module = modules["mod_editor.core.product_catalog"]
    registry = capabilities_module.CapabilityRegistryLoader().load(
        allow_sample_fallback=False,
        check_files=False,
    )
    product_catalog = product_catalog_module.build_nfl2k5_product_catalog(registry)
    require(len(registry.capabilities) == 228,  # b780-mem1: + nfl2k5.gameplay.intro_autoskip;  # b780-int: + coach_carousel (c6), franchise_history (j23), history_screen (j4); c2's duplicate rosters.coaching_staff row dropped (c4's rosters.coach_staff covers the Coaches tab); b77-f5: + Player Card honors page; b77-v1: + modern goalposts; b76: + custom intro video, ESPN presentation marks (2026), b76-p2 wipes and boards, b76-h1 historic teams in Quick Game, b76-u2 MetLife, b76-m1 25 more moments, b76-k1 128 MB memory, b76-vb3 kickoff return blocking, b76-u4 venues 2026, b76-u5, b76-u6, b76-st, b76-tf, b76-km: + kick meter, b76-hm, b76-st3: + modern_usbank, b76-pf: + the practice facility, b76-st4: + modern_hard_rock, modern_gillette, modern_lambeau, modern_everbank, b76-st5: + modern_board_kit, b77-f4: + letter grades in Franchise
            "canonical capability registry row count changed")
    require(len(product_catalog.sections) == 12,
            "product sidebar category count changed")
    require(len(product_catalog.capabilities) == 153,  # b81 line play: + charged rush, tackles' reach; b780-mem1 (3c20d2f36): + the intro auto-skip (the registry check above and the banner already say 226 / 151);  # b780-int: + coach_carousel (c6), franchise_history (j23), history_screen (j4); c2's duplicate rosters.coaching_staff row dropped (c4's rosters.coach_staff covers the Coaches tab); b77-f5: + Player Card honors page; b77-v1: + modern goalposts; b76: + custom intro video, ESPN presentation marks (2026), b76-p2 wipes and boards, b76-h1, b76-u2, b76-m1, b76-k1, b76-vb3, b76-u4, b76-u5, b76-u6, b76-st, b76-tf, b76-km: + kick meter, b76-hm, b76-pf: + the practice facility, b76-st4: + Hard Rock, Gillette, Lambeau and EverBank, b76-st5: + the modern stadium boards, b77-f4: + letter grades in Franchise
            "NFL 2K5 product capability count changed")
    _exercise_default_provider_controller(
        modules["mod_editor.core.controller"],
        modules["mod_editor.core.providers"],
        registry,
    )

    catalog_module = modules["mod_editor.core.nfl2k5_uniform_catalog"]
    uniform_catalog = catalog_module.Nfl2k5UniformCatalog.load()
    require(len(uniform_catalog.uniform_sets) == 634,
            "uniform catalog set count changed")
    require(len(uniform_catalog.assets) == 24_726,
            "uniform catalog asset count changed")
    require(len(uniform_catalog.assets_for_set("18H0")) == 39,
            "Giants home uniform component count changed")
    _exercise_per_uniform_colour_project(
        loaded["nfl2k5_visual_mod_project"]
    )
    require(
        all(
            hasattr(modules["mod_editor.studio.session"].StudioSession, member)
            and hasattr(
                modules["mod_editor.studio.facade"].Nfl2k5StudioFacade, member
            )
            for member in (
                "uniform_colors", "set_uniform_colors", "clear_uniform_colors",
            )
        )
        and modules["mod_editor.studio.project_archive"].MAX_UNIFORM_COLOR_EDITS
        == 634,
        "per-uniform colour GUI/session/project closure changed",
    )

    visual_module = modules["mod_editor.core.nfl2k5_extended_visual_catalog"]
    visual_catalog = visual_module.load_nfl2k5_product_visual_catalog()
    require(len(visual_catalog.extended.assets) == 47_237,
            "extended visual asset count changed")
    require(len(visual_catalog.assets) == 71_963,
            "complete visual asset count changed")
    scorebug = next(
        asset for asset in visual_catalog.extended.assets
        if asset.scorebug_target == "score_buga"
    )
    require(
        scorebug.provider_edit("user-scorebug.png") == {
            "kind": "scorebug_texture",
            "png": "user-scorebug.png",
            "target": "score_buga",
        },
        "extended scorebug asset no longer routes through the unified project",
    )
    equipment = next(
        asset for asset in visual_catalog.extended.assets
        if asset.kind == "uniform_equipment_texture"
        and asset.texture == "socks00"
    )
    require(
        equipment.editable
        and equipment.provider_edit("user-socks.png") == {
            "asset_id": equipment.asset_id,
            "kind": "uniform_equipment_texture",
            "png": "user-socks.png",
        },
        "package-local equipment no longer routes through the unified project",
    )

    crib_module = modules["mod_editor.core.nfl2k5_crib"]
    crib_catalog = crib_module.load_nfl2k5_crib_catalog()
    editable_crib = tuple(asset for asset in crib_catalog.assets if asset.editable)
    editable_scenes = tuple(
        asset for asset in editable_crib
        if asset.storage is crib_module.CribStorage.SCENE_EMBEDDED
    )
    require(
        len(crib_catalog.assets) == len(editable_crib) == 498
        and len(editable_scenes) == 188,
            "compact Crib catalog coverage changed")
    photo = next(
        asset for asset in editable_crib
        if asset.selector.startswith("crib_team_photo:")
    )
    crib_edit = photo.provider_edit("user-crib-photo.png")
    require(crib_edit["kind"] == "crib_team_photo" and len(crib_edit) == 3,
            "Crib photo logical provider route changed")
    standalone = crib_catalog.by_selector("crib_item_texture:00_helmet")
    require(
        standalone.provider_edit("user-crib-item.png") == {
            "kind": "crib_standalone_texture",
            "png": "user-crib-item.png",
            "selector": "crib_item_texture:00_helmet",
        },
        "Crib standalone logical provider route changed",
    )
    bar_monitor = crib_catalog.get(crib_module.BAR_MONITOR_ASSET_ID)
    require(
        bar_monitor.provider_edit("user-bar-monitor.png") == {
            "kind": "crib_scene_texture",
            "png": "user-bar-monitor.png",
            "selector": crib_module.BAR_MONITOR_SELECTOR,
        },
        "Crib bar-monitor logical provider route changed",
    )

    _exercise_text(modules["mod_editor.core.nfl2k5_text_catalog"])
    _exercise_safe_fixed_text(
        modules["mod_editor.core.nfl2k5_safe_text_banks"]
    )
    _exercise_audio(
        modules["mod_editor.core.nfl_audio"],
        loaded["nfl_audo_wav_xiso_workflow"],
    )
    _exercise_fixed_audo(
        modules["mod_editor.core.nfl2k5_audo_fixed_slots"],
        modules["mod_editor.core.nfl2k5_audio_catalog"],
    )
    audio_catalog_module = modules["mod_editor.core.nfl2k5_audio_catalog"]
    audio_panel_module = modules["mod_editor.gui.audio_panel_qt"]
    audio_waveform_module = modules["mod_editor.gui.audio_waveform_qt"]
    crib_panel_module = modules["mod_editor.gui.crib_panel_qt"]
    studio_gui_module = modules["mod_editor.gui.studio_qt"]
    _exercise_audio_waveform(audio_waveform_module)
    _exercise_playable_audio_catalog(audio_catalog_module, audio_panel_module)
    require(
        audio_panel_module.MAX_SHORTLIST_SIZE == 256,
        "Audio all-matching shortlist limit changed",
    )
    require(
        audio_panel_module.AUDIO_DETAIL_MIN_WIDTH == 320
        and audio_panel_module.AUDIO_DETAIL_SCROLL_MIN_HEIGHT == 120
        and audio_panel_module.AUDIO_DETAIL_LAYOUT_CONTRACT
        == "scrollable_pinned_actions",
        "Audio scrollable-detail layout contract changed",
    )
    require(
        audio_panel_module.AUDIO_TOOLBAR_TARGET_WIDTH == 930
        and audio_panel_module.AUDIO_TOOLBAR_LAYOUT_CONTRACT == "two_row_930",
        "Audio two-row toolbar layout contract changed",
    )
    require(
        audio_panel_module.AUDIO_PREVIEW_LIFECYCLE_CONTRACT
        == "selection_source_epoch_owned_process"
        and not hasattr(audio_panel_module, "QDesktopServices"),
        "Audio selection/source-bound preview lifecycle changed",
    )
    require(
        audio_panel_module.AUDIO_WAVEFORM_LIFECYCLE_CONTRACT
        == "explicit_read_only_session_wav"
        and audio_panel_module.AUDIO_MEDIA_INVALIDATION_CONTRACT
        == "selection_source_content_owned"
        and callable(
            getattr(audio_panel_module.AudioPanel, "invalidate_audio_content", None)
        ),
        "Audio waveform/content invalidation lifecycle changed",
    )
    require(
        studio_gui_module.EMBEDDED_AUDIO_TASK_CONTRACT
        == "global_action_guarded_until_drain"
        and studio_gui_module.EMBEDDED_OPERATION_TASK_CONTRACT
        == "audio_crib_mutually_exclusive_until_drain"
        and hasattr(audio_panel_module.AudioPanel, "operation_state_changed")
        and isinstance(
            getattr(audio_panel_module.AudioPanel, "operation_in_progress", None),
            property,
        )
        and hasattr(crib_panel_module.CribPanel, "operation_state_changed")
        and isinstance(
            getattr(crib_panel_module.CribPanel, "operation_in_progress", None),
            property,
        )
        and callable(
            getattr(studio_gui_module.StudioMainWindow,
                    "_refuse_while_audio_busy", None)
        ),
        "embedded Audio task admission contract changed",
    )
    require(
        audio_panel_module.AUDIO_QUERY_LIFECYCLE_CONTRACT
        == "applied_token_debounce_guarded",
        "Audio applied-query debounce lifecycle changed",
    )
    require(
        audio_panel_module.AUDIO_SHORTLIST_CLEAR_CONTRACT
        == "one_level_ordered_restore"
        and audio_panel_module.AUDIO_SOURCE_FAILURE_CONTRACT
        == "transactional_old_catalog_restore",
        "Audio shortlist/source-recovery lifecycle changed",
    )
    _exercise_audio_annotations(
        modules["mod_editor.studio.audio_annotations"],
        modules["mod_editor.studio.project_archive"],
        modules["mod_editor.studio.session"],
        modules["mod_editor.studio.facade"],
        audio_panel_module,
    )
    _exercise_audio_replacement_preflight_contract(
        modules["mod_editor.studio.audio_replacement_pack"],
        modules["mod_editor.studio.session"],
        modules["mod_editor.studio.facade"],
        audio_panel_module,
    )
    _exercise_audio_replacement_pack_v2(
        modules["mod_editor.studio.audio_replacement_pack"],
        audio_catalog_module,
        modules["mod_editor.studio.facade"],
    )
    _exercise_audio_replacement_pack_v3(
        modules["mod_editor.studio.audio_replacement_pack"],
        audio_catalog_module,
    )
    require(
        audio_catalog_module.EXPECTED_STREAMING_BANK_COUNT == 17
        and audio_catalog_module.EXPECTED_STREAMING_RANGE_COUNT == 53_571
        and hasattr(audio_catalog_module, "Nfl2k5StreamingAudioRange")
        and hasattr(
            audio_catalog_module.Nfl2k5AudioService,
            "export_streaming_range_wav",
        )
        and hasattr(
            audio_catalog_module.Nfl2k5AudioService,
            "streaming_range_playback_path",
        )
        and hasattr(
            modules["mod_editor.core.nfl2k5_audio_origin_preparation"],
            "Nfl2k5AudioOriginPreparation",
        )
        and hasattr(audio_panel_module, "filter_audio_ranges")
        and sum(
            audio_panel_module._FAMILY_COUNTS["streaming_ranges"].values()
        ) == 53_571
        and sum(
            count for count in {
                "frontend_ui": 36,
                "field_crowd_player": 13,
                "team_crowd": 680,
                "crib_minigames": 121,
            }.values()
        ) == audio_catalog_module.EXPECTED_AUDIO_COUNT,
        "dedicated Audio browser coverage changed",
    )
    _exercise_scorebug(
        modules["mod_editor.core.nfl2k5_scorebug_unified_adapter"]
    )
    _exercise_universal(
        modules["mod_editor.core.nfl2k5_universal_asset_index"]
    )
    _exercise_workspace_recovery(
        modules["mod_editor.studio.workspace_state"]
    )
    _exercise_playbook(
        modules["mod_editor.core.nfl2k5_playbook_inspector"],
        modules["mod_editor.gui.playbooks_panel_qt"],
    )
    _exercise_product_inspections(
        modules["mod_editor.studio.facade"],
        modules["mod_editor.gui.gameplay_panel_qt"],
        modules["mod_editor.gui.menus_panel_qt"],
    )

    provider_module = modules["mod_editor.core.providers"]
    unified_provider = provider_module.Nfl2k5UnifiedVisualProvider(workspace=ROOT)
    require("scorebug_texture" in unified_provider.backend_known_kinds,
            "unified provider omitted the scorebug texture kind")
    require("crib_team_photo" in unified_provider.backend_known_kinds,
            "unified provider omitted the Crib photo kind")
    require("crib_scene_texture" in unified_provider.backend_known_kinds,
            "unified provider omitted the Crib scene-texture kind")
    require("crib_standalone_texture" in unified_provider.backend_known_kinds,
            "unified provider omitted the Crib standalone-texture kind")
    require("crib_scene_geometry" in unified_provider.backend_known_kinds,
            "unified provider omitted the Crib scene-geometry kind")
    require("play_assignment_route" in unified_provider.backend_known_kinds,
            "unified provider omitted the PLAY assignment-route kind")
    require("universal_fixed_text" in unified_provider.backend_known_kinds,
            "unified provider omitted the universal fixed-text kind")
    require("audo_audio" in unified_provider.backend_known_kinds,
            "unified provider omitted standalone fixed-AUDO kind")
    require("ausb_audio" in unified_provider.backend_known_kinds,
            "unified provider omitted fixed-range streaming-AUSB kind")
    require("stadium_texture" in unified_provider.backend_known_kinds,
            "unified provider omitted the Stadium texture kind")
    require("stadium_geometry" in unified_provider.backend_known_kinds,
            "unified provider omitted the Stadium geometry kind")
    require(
        REQUIRED_UNIFIED_PROVIDER_CLOSURE
        <= set(unified_provider.module_pins),
        "unified provider omitted a required v1 pinned module",
    )
    for relative, expected in {
        **unified_provider.module_pins,
        **unified_provider.data_pins,
    }.items():
        supplied = ROOT / relative
        require(supplied.is_file() and not supplied.is_symlink(),
                f"unified provider dependency is missing: {relative}")
        require(hashlib.sha256(supplied.read_bytes()).hexdigest() == expected,
                f"unified provider dependency pin changed: {relative}")

    stadium_module = modules["mod_editor.core.nfl2k5_stadium_cache"]
    _exercise_stadium_writer(
        modules["mod_editor.core.nfl2k5_stadium_texture_writer"],
        modules["mod_editor.core.nfl2k5_stadium_studio"],
    )
    coordinator = stadium_module.Nfl2k5StadiumCacheCoordinator()
    require(coordinator.worker == ROOT / "tools/nfl_stadium_studio_cache.py",
            "Stadium Studio private worker route changed")
    require(coordinator.worker.is_file() and not coordinator.worker.is_symlink(),
            "Stadium Studio private worker is missing")
    require(stadium_module.PRIVATE_PARENT == "derived"
            and stadium_module.EXPECTED_STADIUM_SCENES == 477,
            "Stadium Studio private-cache contract changed")

    facade_module = modules["mod_editor.studio.facade"]
    require(
        callable(getattr(facade_module.Nfl2k5StudioFacade,
                         "import_stadium_scene_gltf", None)),
        "Stadium edited-glTF facade route is missing",
    )
    facade = facade_module.Nfl2k5StudioFacade(
        uniform_catalog=uniform_catalog,
        visual_catalog=visual_catalog,
        xemu_command=(),
    )
    require(not facade.source_ready and facade.modified_count == 0,
            "fresh product facade state is invalid")
    require(
        isinstance(
            facade._stadium_cache_coordinator,
            stadium_module.Nfl2k5StadiumCacheCoordinator,
        ),
        "product facade omitted the private Stadium Studio coordinator",
    )
    _exercise_team_kit(
        modules["mod_editor.studio.uniform_bundle"], uniform_catalog, facade
    )

    # Exercise the installed desktop command's complete construction route
    # without opening a display or entering Qt's event loop.
    entry_module = modules["mod_editor.__main__"]
    gui_module = modules["mod_editor.gui.studio_qt"]
    captured: dict[str, object] = {}
    original_launch = gui_module.launch_studio

    def capture_launch(
        candidate: object,
        *,
        product_catalog: object,
        uniform_catalog: object,
        extended_visual_catalog: object,
    ) -> int:
        captured["facade"] = candidate
        captured["product_catalog"] = product_catalog
        captured["uniform_catalog"] = uniform_catalog
        captured["extended_visual_catalog"] = extended_visual_catalog
        return 73

    gui_module.launch_studio = capture_launch
    try:
        startup_result = entry_module.main(["--studio"])
    finally:
        gui_module.launch_studio = original_launch
    require(startup_result == 73,
            "desktop --studio route did not reach the Qt launch boundary")
    launched_facade = captured.get("facade")
    require(isinstance(launched_facade, facade_module.Nfl2k5StudioFacade),
            "desktop --studio route did not construct the product facade")
    require(captured.get("uniform_catalog") is not None,
            "desktop --studio route omitted the uniform catalog")
    require(len(getattr(captured.get("extended_visual_catalog"), "assets", ())) == 47_237,
            "desktop --studio route omitted the extended visual catalog")
    launched_catalog = captured.get("product_catalog")
    require(
        getattr(launched_catalog, "sections", ())
        and len(getattr(launched_catalog, "sections")) == 12,
        "desktop --studio route omitted the twelve-section product catalog",
    )
    require(
        isinstance(
            launched_facade._stadium_cache_coordinator,
            stadium_module.Nfl2k5StadiumCacheCoordinator,
        ),
        "desktop --studio route omitted the Stadium Studio coordinator",
    )

    # Exercise every legacy uniform target loader as well as all new product
    # adapters above.  No source image, decoded original, or retail bytes are
    # needed for this clean-stage closure probe.
    loaded["nfl_jersey_tset_targets"].select_target("18", "H", 0)
    loaded["nfl_sleeve_tset_targets"].select_target("18", "H", 0)
    loaded["nfl_pants_tset_targets"].select_target("18", "H", 0)
    loaded["nfl_live_helmet_txtr_targets"].select_target(
        "18", "H", 0, "helmet00"
    )
    loaded["nfl_live_numbers_nameplate_targets"].select_target(
        "jersey", "18", "H", 0, 0
    )
    loaded["nfl_team_select_card_targets"].select_target(
        "unif", "18", "home", 0, 256
    )

    print(
        "2K5_MOD_STUDIO_RUNTIME_CLOSURE_PASS "
        f"product_modules={len(product_modules)} tool_modules={len(tool_modules)} "
        "registry=228 sections=12 nfl2k5_capabilities=153 "
        "reports=16 reviewed_metadata=25 sets=634 visuals=71963 "
        "team_kit_sets=634 team_kit_assets_per_set=39 "
        "text_banks=716 text_strings=23346 text_editable=20074 "
        "text_read_only=3272 roster_numbers=6522 "
        "audio=850 audio_editable=850 audio_export_only=0 "
        "audio_streaming_banks=17 audio_streaming_ranges=53571 "
        "audio_streaming_wav_ranges=53571 "
        "audio_default_scope=playable_54421_standalone_then_ranges "
        "audio_replacement_pack_v2=selected_mixed "
        "audio_replacement_pack_v3=all_standalone_850 "
        "audio_replacement_pack_v4=all_standalone_850_mapped "
        "audio_pack_preflight=fully_validated_read_only_preview_then_explicit_apply "
        "audio_pack_import=validated_preview_token_apply "
        "audio_pack_path_lookup=canonical_850 "
        "audio_meaning_confidence=1_152_697 "
        "audio_annotations=project_metadata_only_searchable_54421 "
        "audio_add_all_matching=bounded_256 "
        "audio_detail_layout=scrollable_pinned_actions "
        "audio_toolbar_layout=two_row_930 "
        "audio_preview_lifecycle=selection_source_epoch_owned_process "
        "audio_query_lifecycle=applied_token_debounce_guarded "
        "audio_shortlist_clear=one_level_ordered_restore "
        "audio_source_failure=transactional_old_catalog_restore "
        "audio_waveform=explicit_read_only_session_wav "
        "audio_media_invalidation=selection_source_content_owned "
        "embedded_audio_task=global_action_guarded_until_drain "
        "embedded_operation_task=audio_crib_mutually_exclusive_until_drain "
        "audio_bundle_modified_range=user_wav "
        "crib=498 crib_editable=498 crib_standalone_editable=182 "
        "crib_scene_editable=188 crib_geometry=10_meshes_7_scenes_position_only "
        "stadium_scenes=477 stadium_textures_editable=23838 "
        "stadium_geometry=same_topology_position_only_private "
        "playbooks=37 formations=1533 plays=9251 chains=32502 "
        "play_nodes=91833 play_slot_refs=101761 "
        "play_assignment_route=same_book_stock_copy_only startup=connected "
        "texture_master=direct_source_with_native_edit_layer "
        "private_inventory=false retail=false generated_stadium=false"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise SystemExit(
            f"2K5_MOD_STUDIO_RUNTIME_CLOSURE_REFUSED: {exc}"
        ) from exc
