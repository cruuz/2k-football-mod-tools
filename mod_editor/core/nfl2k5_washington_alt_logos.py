"""I29 logo side (b81 stream-art): Washington Commanders logos on non-style-0 slots (1..9), gated on keep_washington_redskins.

In Franchise Schedule, Standings, and Playoff Brackets, retail NFL 2K5 formats team logo slot names using the
club's active uniform style byte ``[team + 0x192]`` (``logo_29_<S>``, ``logo_s29_<S>``, ``mini_h29_<S>``,
``mini_a29_<S>``, ``29_flipchip_00_h<S>``). When Washington wears an alternate uniform (such as the 2026 Hail
Raiser alternate ``WAS_9``, style 9) or any non-zero style 1..9, retail slots 1..9 still held the 2004 circular
Redskins mark.

This module copies Washington's already-installed style-0 Commanders pixels and palette into styles ``1..9`` across:

* ``logos.cdf``: ``logo_29_1..9`` (256x256 P8)
* ``mini.cdf``: ``logo_s29_1..9``, ``mini_h29_1..9``, ``mini_a29_1..9`` (64x64 P8)
* ``flipchip.cdf``: ``29_flipchip_00_h1..9`` (64x64 P8)
* ``29H9.IFF`` & ``29A9.IFF``: ``logo`` (ch 49), ``chiclet`` (ch 50), ``flipchip`` (ch 52) from ``29H0``/``29A0``.

Historic spare style ``10`` (owned by ``nfl2k5_historic_styles`` for classic Washington teams) is strictly
preserved untouched. When ``keep_washington=True`` (``BuildPlan.keep_washington_redskins``), this step is a
complete no-op so retail Redskins icons remain intact everywhere.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

import numpy as np

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_jaguars_logo_2026 as jax
from . import nfl2k5_menu_helmet_w2026 as hw

SCHEMA = "nfl2k5_washington_alt_logos/v1"
ALT_STYLES = tuple(range(1, 10))        # styles 1..9; historic spare style 10 is NEVER touched
HISTORIC_STYLE = 10
MENU_FAMILIES: tuple[tuple[str, str], ...] = (
    ("logos", "logo_29_%d"),
    ("mini", "logo_s29_%d"),
    ("mini", "mini_h29_%d"),
    ("mini", "mini_a29_%d"),
    ("flipchip", "29_flipchip_00_h%d"),
)
KIT_CHUNKS = (49, 50, 52)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _copy_slot_pixels(src_span: bytes, dst_span: bytes) -> bytes:
    """Copy P8 swizzled pixels + 1024-byte palette from ``src_span`` into ``dst_span``, keeping ``dst_span``'s header."""
    hs.require(len(src_span) == len(dst_span), "Washington menu slot size mismatch")
    tx, _fill, _pt = jax._tools()
    sc = tx.parse_chunks(src_span, allow_trailing=True)[0]
    dc = tx.parse_chunks(dst_span, allow_trailing=True)[0]
    sd, _ = tx.decode_chunk(src_span, sc)
    dd, _ = tx.decode_chunk(dst_span, dc)
    st = tx.parse_texture(sd, sc)
    dt = tx.parse_texture(dd, dc)
    hs.require(
        not sc.compressed and not dc.compressed
        and st.format_code == 0x0B and dt.format_code == 0x0B
        and (st.width, st.height, st.mip_levels) == (dt.width, dt.height, dt.mip_levels),
        "Washington menu slots must be matching uncompressed P8 textures",
    )
    nbytes = st.width * st.height
    s_pix = 32 + sc.system_bytes + st.pixel_offset
    s_pal = 32 + sc.system_bytes + st.palette_offset
    d_pix = 32 + dc.system_bytes + dt.pixel_offset
    d_pal = 32 + dc.system_bytes + dt.palette_offset
    out = bytearray(dst_span)
    out[d_pix:d_pix + nbytes] = src_span[s_pix:s_pix + nbytes]
    out[d_pal:d_pal + 1024] = src_span[s_pal:s_pal + 1024]
    return bytes(out)


def _slot_rgba(span: bytes) -> np.ndarray:
    idx, pal, _ = hw.read_slot(span)
    return pal[idx].astype(np.uint8)


def _rgba_equal(a: np.ndarray, b: np.ndarray) -> bool:
    if a.shape != b.shape:
        return False
    return float(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean()) < 4.0


def apply_to_image(
    image: Path | str,
    *,
    keep_washington: bool = False,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Propagate Washington style-0 Commanders logos to non-historic styles 1..9 and 29H9/29A9 ch49/50/52."""
    if keep_washington:
        return dict(schema=SCHEMA, state="skipped_keep_washington", written=0, slots=[])

    from tools.nfl2k5_playbook_position_recode import OuterImage

    tx, _fill, _pt = jax._tools()
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0, slots=[])

    written_slots: list[str] = []
    attempted: list[tuple[int, bytes]] = []
    try:
        plan: list[tuple[int, bytes, bytes, str]] = []

        # 1. Menu aggregate families: copy style 0 -> styles 1..9 (never touch historic spare style 10)
        for agg, pattern in MENU_FAMILIES:
            try:
                _at0, span0 = jax._locate_agg(archive, agg, pattern % 0)
            except (ValueError, KeyError, hs.HistoricStylesError):
                continue
            rgba0 = _slot_rgba(span0)
            # If historic spare style 10 exists and is identical to style 0, style 0 is still retail (no Commanders art)
            try:
                _at10, span10 = jax._locate_agg(archive, agg, pattern % HISTORIC_STYLE)
                if _rgba_equal(rgba0, _slot_rgba(span10)):
                    continue
            except (ValueError, KeyError, hs.HistoricStylesError):
                pass
            for s in ALT_STYLES:
                member = pattern % s
                try:
                    at, before = jax._locate_agg(archive, agg, member)
                except (ValueError, KeyError, hs.HistoricStylesError):
                    continue
                after = _copy_slot_pixels(span0, before)
                if after != before:
                    plan.append((at, before, after, f"{agg}/{member}"))

        # 2. 29H9/29A9 (2026 Hail Raiser alternate) ch49/50/52 from 29H0/29A0
        entries = {e.name_id: e for e in archive.entries}
        for side in ("H", "A"):
            src_kit = f"29{side}0.IFF"
            dst_kit = f"29{side}9.IFF"
            if hs.name_id(src_kit) not in entries or hs.name_id(dst_kit) not in entries:
                continue
            es = entries[hs.name_id(src_kit)]
            ed = entries[hs.name_id(dst_kit)]
            raw_s = archive.read(es.virtual_offset, es.size)
            raw_d = archive.read(ed.virtual_offset, ed.size)
            cs = tx.parse_chunks(raw_s, allow_trailing=True)
            cd = tx.parse_chunks(raw_d, allow_trailing=True)
            for ci in KIT_CHUNKS:
                if ci >= len(cs) or ci >= len(cd) or cs[ci].kind != "TXTR" or cd[ci].kind != "TXTR":
                    continue
                sp_s = raw_s[cs[ci].offset:cs[ci].end_offset]
                sp_d = raw_d[cd[ci].offset:cd[ci].end_offset]
                c_s = tx.parse_chunks(sp_s)[0]
                c_d = tx.parse_chunks(sp_d)[0]
                dec_s, _ = tx.decode_chunk(sp_s, c_s)
                dec_d, _ = tx.decode_chunk(sp_d, c_d)
                t_s = tx.parse_texture(dec_s, c_s)
                t_d = tx.parse_texture(dec_d, c_d)
                if (t_s.width, t_s.height) != (t_d.width, t_d.height):
                    continue
                rgba_s = np.frombuffer(tx.texture_to_rgba(dec_s, c_s, t_s), np.uint8).reshape(t_s.height, t_s.width, 4)
                rgba_d = np.frombuffer(tx.texture_to_rgba(dec_d, c_d, t_d), np.uint8).reshape(t_d.height, t_d.width, 4)
                if not _rgba_equal(rgba_s, rgba_d):
                    after = jax.update_compressed_txtr(sp_d, rgba_s)
                    plan.append((ed.virtual_offset + cd[ci].offset, sp_d, after, f"{dst_kit}:{t_d.name}"))

        try:
            total = len(plan)
            for idx_w, (at, before, after, label) in enumerate(plan, 1):
                if progress is not None and (idx_w == 1 or idx_w % 10 == 0 or idx_w == total):
                    progress(f"Washington Commanders alt logos ({idx_w}/{total}): {label}", idx_w, total)
                hs.require(archive.read(at, len(before)) == before, f"{label} changed after preflight")
                attempted.append((at, before))
                hs.require(archive.write(at, after) == len(after), f"short write for {label}")
                hs.require(archive.read(at, len(after)) == after, f"read-back mismatch for {label}")
                written_slots.append(label)
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    finally:
        archive_cm.__exit__(None, None, None)

    return dict(
        schema=SCHEMA,
        state="applied",
        written=len(written_slots),
        slots=written_slots,
    )
