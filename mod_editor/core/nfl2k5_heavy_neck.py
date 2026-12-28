"""b81: heavy players get the thick neck their pictures show.

The game widens every bone by weight and body type (table 0x4EF018, read by FUN_00093850; four body types of 0xD0 bytes:
reference weight, 1 / span, then a lower and an upper scale for each of the 25 bones). The neck is bone 11. Retail gives a
320 lb man a neck of 1.18 (body type 2) or 1.13 (body type 3), which looks like a thin tube under a wide jaw.

Four values, in place, no code: both heavier body types now follow one line, 1.10 at 240 lb plus 0.0016 a pound (1.23 at
320 lb, 1.28 at 350), so two men of nearly the same weight never differ, whichever of the two types they have. The two
lighter body types stay retail. From about 1.38 the neck bone alone makes a ring under the jaw; the line gets there only
above 410 lb. League players and draft prospects read the same table. Heads, textures and saves are untouched.
"""
from __future__ import annotations

import struct

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_heavy_neck"
BUILD_CAPTION = "Thicker necks for heavy players"
HELP_TEXT = ("Linemen and other heavy players get a wider neck, growing evenly with their weight. Light players, faces and "
             "saves stay as they are.")
TABLE, STRIDE, NECK = 0x4EF018, 0xD0, 11
REQUESTS = ()                     # in place: no executable cave, data or file growth
REFERENCE = {2: (240.0, 0.02), 3: (280.0, 1 / 70)}       # body type: reference weight, 1 / span (retail, unchanged)
RETAIL = {2: (1.10, 1.15), 3: (1.10, 1.15)}
VALUES = {2: (1.10, 1.18), 3: (1.164, 1.276)}


class HeavyNeckError(ValueError):
    pass


def site(body: int) -> int:
    return TABLE + body * STRIDE + 8 + NECK * 8


def _pack(values: dict[int, tuple[float, float]]) -> dict[int, bytes]:
    return {site(body): struct.pack("<2f", *pair) for body, pair in values.items()}


def neck_scale(body: int, pounds: float, values: dict[int, tuple[float, float]] = VALUES) -> float:
    reference, step = REFERENCE[body]
    lower, upper = values[body]
    return lower + (upper - lower) * (min(max(pounds, 150.0), 450.0) - reference) * step


def status(payload: bytes) -> str:
    try:
        image = XbeImage(payload)
        for body, (reference, step) in REFERENCE.items():
            got = struct.unpack("<2f", image.read(TABLE + body * STRIDE, 8))
            if abs(got[0] - reference) > 1e-3 or abs(got[1] - step) > 1e-5:
                return "foreign"
        now = {va: image.read(va, 8) for va in _pack(VALUES)}
    except (ValueError, struct.error, IndexError, OSError):
        return "foreign"
    return "applied" if now == _pack(VALUES) else "retail" if now == _pack(RETAIL) else "foreign"


def _write(payload: bytes, wanted: str) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "foreign":
        raise HeavyNeckError("foreign body weight table at 0x4EF018; rebuild from a supported USA retail source")
    if state == wanted:
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    image, out = XbeImage(payload), bytearray(payload)
    for va, data in _pack(VALUES if wanted == "applied" else RETAIL).items():
        at = image.offset(va, len(data))
        out[at:at + len(data)] = data
    section = _section_for_offset(_sections(bytes(out)), image.offset(TABLE, 4))
    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != wanted:
        raise HeavyNeckError("heavy neck read-back failed")
    return result, {"edits": [{"label": f"neck_scale_body_type_{body}", "va": hex(site(body)), "bytes": 8} for body in VALUES],
                    "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(payload, result))}


def apply(payload: bytes) -> tuple[bytes, dict]:
    return _write(payload, "applied")


def restore(payload: bytes) -> tuple[bytes, dict]:
    """Back to the retail necks (a source built with the option on, rebuilt with it off)."""
    return _write(payload, "retail")


__all__ = ["BUILD_CAPTION", "HELP_TEXT", "HeavyNeckError", "OWNER", "REQUESTS", "VALUES", "apply", "neck_scale", "restore", "site", "status"]
