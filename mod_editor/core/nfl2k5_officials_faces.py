"""Each on-field official wears his own face (part of the Build option ``modern_officials``).

The retail loader of the officials (``0x96600``) binds one of two faces to each of the seven men by a draw of
lots: a black cap can get the referee's face and the referee somebody else's. This module replaces only that draw,
``0x96883..0x96900``, in place: the loader asks for a texture named after the man's own number texture without its
first letter (``ref_U`` gives ``ef_U``; the seven names are the table at ``0x4EFF4C``), and takes ``rface_00`` when
there is none, which is how the referee gets his. The hands follow a fixed mask of the men with dark skin.

The random number of the draw is still taken, so nothing that uses the same generator afterwards changes.
No cave, no new string, no new memory, no file growth. The names are found on the disc only together with the
2026 textures; with the retail textures every official would simply wear ``rface_00``.
"""
from __future__ import annotations

import hashlib

from . import nfl2k5_rdata_sites as rdata
from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest

OWNER = "nfl2k5_officials_faces"
START, SIZE = 0x96883, 0x7D
RETAIL_SHA256 = "cc2d1855c02b575531a2e294d43c2353ae6bdd3f956f23769f43cbe033fe4402"
DARK_HANDS = 0b0000110          # loader slots R, HL, LJ, FJ, U, BJ, SJ: the down judge and the line judge

# GNU as, linked at 0x96883 (the listing is in tests/mod_editor/test_nfl2k5_modern_officials.py).
CODE = bytes.fromhex(
    "e80823fbffddd88b14bd4cff4e0083c20252ba5458545231c9e83fe1faff85c075048b4424285068705ee600"
    "e85cfcffff598948308b4c242c6a06580fa3f873048b4c243451687c5ee600e83dfcffff59894830eb27")
PATCHED = CODE.ljust(SIZE, b"\x90")

# Retail code and data around the site and called from it, pinned unchanged (sha256 of the span).
PINS = (
    (0x96600, 0x283, "819a4cb716be1fd74006afabb655e897d099845d1eb2b463c9613cafca96e5fe"),  # the loader before the draw
    (0x96900, 0x115, "6e09105b10a0b6ba7a373ac2f6043a28992eacfbaef84356586948b2ccfb3b06"),  # the loader after it
    (0x96510, 0x50, "f2d512c729c2e6af49d0e7a490924dcd1ea3b03f46eafe80e6148a5737a52d03"),  # material by name
    (0x449E0, 0x70, "b8291ec64b51c3863e97f83c0686e4c33baf8cc0dcbdd1b33995dd74489808cc"),  # resource by name
    (0x4EFF4C, 0x1C, "992c829d9a10b9541b597a2c4fae9c3a74715786fe1a0e87411cf269b939a92d"),  # the seven name pointers
    (0xE65D68, 0x68, "20da0e44fc84bb9b9a9188e080e5ea49946bb6b115a532e2f121a78dea80c78b"),  # the seven names
    (0xE65E70, 0x18, "7d3985fca340b222ee789cb1f3558d929cb79d311ddcfae8b5fe4107c71c04db"),  # the names face and hand
)


class OfficialsFacesError(rdata.RdataSiteError):
    pass


def _span(payload: bytes, va: int, size: int) -> bytes:
    at = rdata.offset_of(payload, va)
    data = payload[at:at + size]
    if len(data) != size:
        raise OfficialsFacesError(f"span 0x{va:x} is truncated")
    return data


def status(payload: bytes) -> str:
    """retail | applied | foreign."""
    try:
        if any(hashlib.sha256(_span(payload, va, size)).hexdigest() != digest for va, size, digest in PINS):
            return "foreign"
        span = _span(payload, START, SIZE)
    except (rdata.RdataSiteError, ValueError, TypeError):
        return "foreign"
    if span == PATCHED:
        return "applied"
    return "retail" if hashlib.sha256(span).hexdigest() == RETAIL_SHA256 else "foreign"


def apply(payload: bytes) -> tuple[bytes, dict]:
    """(patched XBE, receipt): the same size, one site, its section digest renewed."""
    state = status(payload)
    if state == "foreign":
        raise OfficialsFacesError("the officials' loader is neither retail nor ours; refusing to patch")
    receipt = dict(owner=OWNER, status="applied", state_before=state, start=hex(START), size=SIZE, file_growth=0,
                   runtime_witnessed=False, reservations=reservations())
    if state == "applied":
        return payload, dict(receipt, changed_bytes=0, edits=[])
    buf = bytearray(payload)
    at = rdata.offset_of(payload, START)
    buf[at:at + SIZE] = PATCHED
    section = _section_for_offset(_sections(payload), at)
    digest = section.header_offset + 36
    buf[digest:digest + 20] = section_digest(bytes(buf), section)
    patched = bytes(buf)
    if status(patched) != "applied":
        raise OfficialsFacesError("the officials' loader failed its read-back")
    return patched, dict(receipt, changed_bytes=sum(a != b for a, b in zip(payload, patched)),
                         sections_repinned=[section.index],
                         edits=[dict(label="each official's own face", va=hex(START), file_offset=hex(at), bytes=SIZE)])


def reservations(_payload: bytes | None = None) -> list[dict]:
    return [dict(owner=OWNER, start=hex(START), end=hex(START + SIZE), size=SIZE,
                 basis="pinned live code inside the officials' loader; not a cave")]


__all__ = ["OWNER", "OfficialsFacesError", "apply", "reservations", "status"]
