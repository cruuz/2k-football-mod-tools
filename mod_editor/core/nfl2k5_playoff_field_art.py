"""Modern 2026 NFL Playoffs sideline and conference championship field art across all 32 home venues (I34).

Retail ESPN NFL 2K5 ships 2004-era ``playoff_logo`` (maroon NFL Playoffs sideline strip) and 2004-era
``AFC_shield`` / ``NFC_shield`` (25-star NFL shield + old conference crests) inside every home stadium's
``field`` SCNE (``s00..s30``, ``s37``, nine time/weather bundles each). Franchise playoff games
(``[0xE5FF80] == 6``) unhide those materials at runtime (0x9C6C4..0x9C7CD).

This module paints modern 128 x 128 RGBA field art from ``data/nfl2k5_playoff_field_art/`` into those
three P8 slots in place, preserving every bundle's wrapper, chunk count, and exact file size.
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from . import nfl2k5_modern_metlife as mm

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_playoff_field_art"
VENUES = tuple(f"s{i:02d}" for i in range(31)) + ("s37",)
VARIANTS = tuple(f"{v}{t}{w}.iff" for v in VENUES for t in "dan" for w in "drs")
MATERIALS = ("playoff_logo", "AFC_shield", "NFC_shield")
PALETTE_CAPS = (64, 48, 32, 24, 16)
SCHEMA = "nfl2k5_playoff_field_art/v1"


class PlayoffFieldArtError(ValueError):
    pass


def require(ok: object, message: str) -> None:
    if not ok:
        raise PlayoffFieldArtError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def art_rgba(material: str) -> np.ndarray:
    require(material in MATERIALS, f"unknown playoff field material {material!r}")
    path = DATA_DIR / f"{material}.png"
    require(path.is_file(), f"missing playoff field art: {path.name}")
    with Image.open(path) as im:
        arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
    require(arr.shape == (128, 128, 4), f"{path.name}: expected 128x128 RGBA, got {arr.shape}")
    return arr


def _all_art() -> dict[str, np.ndarray]:
    return {m: art_rgba(m) for m in MATERIALS}


def bundle_status(data: bytes) -> str:
    """Return 'applied' when all three playoff textures match modern art, else 'retail'."""
    scenes = mm.bundle_scenes(data)
    if "field" not in scenes:
        return "foreign"
    rec, decoded = mm._scene(data, scenes["field"])
    rows = mm.texture_rows(rec)
    art = _all_art()
    matched = 0
    present = 0
    for mat in MATERIALS:
        if mat not in rows:
            continue
        present += 1
        cur, _ = mm.read_p8(decoded, int(rec["system_bytes"]), rows[mat])
        # Modern playoff_logo is navy-dominant (B > R + 20); retail is maroon-dominant (R > B + 20).
        # Compare mean RGB correlation against modern authored art.
        a = cur.astype(np.float64)
        b = art[mat].astype(np.float64)
        mask = (a[..., 3] > 128) | (b[..., 3] > 128)
        if mask.any() and float(np.abs(a[mask, :3] - b[mask, :3]).mean()) < 18.0:
            matched += 1
    if present == 0:
        return "foreign"
    return "applied" if matched == present else "retail"


def _try_greedy_fit(span: bytes, decoded: bytes) -> tuple[bytes, dict] | None:
    """Fast greedy VC-LZ refit with full trailing fill + native in-place decode verification."""
    import sys
    tx, _inv, _rec, HEADER, _stw = mm._tools()
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import nfl_vc_lz_fill as fill  # noqa: E402
    fields = HEADER.unpack_from(span)
    stored, scratch = fields[1], fields[5]
    prefix = span[HEADER.size:HEADER.size + 9]
    declared, tag = struct.unpack_from("<II", prefix)
    bits = prefix[8]
    if declared != len(decoded):
        return None
    try:
        encoded = tx.compress_vc_lz(
            decoded, stream_tag=tag, offset_bits=bits, max_encoded_size=stored, verify_roundtrip=False
        )[0]
    except tx.TxtrError:
        return None
    if len(encoded) > stored:
        return None
    filled = fill.fill_stream(encoded, decoded, stored, slack=0)[0] if len(encoded) < stored else encoded
    padding = stored - len(filled)
    alias = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
    if padding <= scratch and alias <= scratch:
        rebuilt = span[:HEADER.size] + filled + bytes(padding)
        try:
            tx.check_vc_lz_native(rebuilt[HEADER.size:], stored, scratch, bytes(decoded))
        except tx.TxtrError:
            return None
        back, info = tx.decompress_vc_lz(rebuilt[HEADER.size:], len(decoded))
        if back == decoded and info.consumed_bytes == len(filled):
            return rebuilt, dict(encoder="greedy", fill="trailing-full", padding_bytes=padding,
                                 alias_scratch=alias, scratch_bytes=scratch)
    return None


def apply_bundle(data: bytes, *, art: dict[str, np.ndarray] | None = None) -> tuple[bytes, dict]:
    """Paint modern playoff_logo, AFC_shield, and NFC_shield into one stadium bundle's field scene in place."""
    scenes = mm.bundle_scenes(data)
    require("field" in scenes, "stadium bundle has no field scene")
    chunk = scenes["field"]
    rec, decoded = mm._scene(data, chunk)
    rows = mm.texture_rows(rec)
    art = _all_art() if art is None else art
    present = [m for m in MATERIALS if m in rows]
    require(bool(present), "field scene has none of playoff_logo, AFC_shield, NFC_shield")
    span = mm.scene_span(data, chunk)
    system = int(rec["system_bytes"])
    # Try fast greedy recompression across palette caps first; fall back to mm.fit_span (optimal) only if needed.
    new_span = None
    fit: dict = {}
    palettes: dict = {}
    used_cap = PALETTE_CAPS[-1]
    for cap in PALETTE_CAPS:
        edited = bytearray(decoded)
        palettes = {}
        for mat in present:
            palettes[mat] = mm.write_p8(edited, system, rows[mat], art[mat], maximum=cap)
        res = _try_greedy_fit(span, bytes(edited))
        if res is not None:
            new_span, fit = res
            used_cap = cap
            break
    if new_span is None:
        edited = bytearray(decoded)
        palettes = {}
        for mat in present:
            palettes[mat] = mm.write_p8(edited, system, rows[mat], art[mat], maximum=PALETTE_CAPS[-1])
        new_span, fit = mm.fit_span(span, bytes(edited))
        used_cap = PALETTE_CAPS[-1]
    out = bytearray(data)
    out[chunk.offset:chunk.end_offset] = new_span
    result = bytes(out)
    require(len(result) == len(data), "playoff field art changed bundle size")
    return result, dict(
        materials=present,
        palette_cap=used_cap,
        palettes=palettes,
        encoder=fit.get("encoder"),
        padding_bytes=fit.get("padding_bytes", 0),
        before_sha256=sha(data),
        after_sha256=sha(result),
    )


def apply_image(
    target: Path,
    *,
    venues: tuple[str, ...] = VENUES,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Apply modern playoff field art across all 32 home venues on an extracted folder or XISO disc image."""
    target = Path(target)
    art = _all_art()
    names = tuple(f"{v}{t}{w}.iff" for v in venues for t in "dan" for w in "drs")
    updated = 0
    skipped = 0
    total = len(names)
    with mm._outer_image()(target, writable=True) as archive:
        entries = {e.name_id: e for e in archive.entries}
        for idx, name in enumerate(names, 1):
            if progress is not None and (idx == 1 or idx % 18 == 0 or idx == total):
                progress(f"Modern playoff field logos ({idx}/{total}): {name}", idx, total)
            entry = entries.get(mm.name_id(name))
            if entry is None:
                skipped += 1
                continue
            raw = archive.read(entry.virtual_offset, entry.size)
            after, _rec = apply_bundle(raw, art=art)
            if after != raw:
                archive.write(entry.virtual_offset, after)
                updated += 1
    return dict(schema=SCHEMA, status="applied", venues=len(venues), updated=updated, skipped=skipped,
                materials=list(MATERIALS))
