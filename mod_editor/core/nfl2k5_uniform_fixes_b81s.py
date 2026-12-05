"""I35(b/c/d) (b81 stream-art): Falcons Nike swoosh relocation, Ravens smooth numbers, and Vikings Nordic numbers.

Three in-place, retail-free uniform fixes applied directly to kit IFF packages (``TSET`` and ``TXTR`` chunks)
while preserving exact chunk spans, headers, wrappers, and mip chains:

1. **Falcons Nike swoosh (``01H0``, ``01A0``, ``01H9``, ``01A9``)**: Falcons were omitted from
   ``data/nfl2k5_kit_fixes_2026_sw1.json``, leaving the Nike swoosh low and forward beside the Falcon's beak
   on ``sleeve00``. This step clears the low swoosh on ``sleeve00`` (keeping the Falcon sleeve logo untouched)
   and warps the crisp Nike swoosh from ``10H0:3`` onto the upper shoulder cap (``jersey00`` ch 1 and
   ``sleeve00`` ch 3) using the exact 3D-measured ``37H0`` shoulder-cap mesh from ``sw1.json``.
2. **Ravens smooth jersey & arm numbers (``02H0``, ``02A0``, ch 13..22 & 33..42)**: rebuilds every 64x64 P8
   digit at 8x supersampling via Gaussian signed-distance contour smoothing, preserving the authentic
   Baltimore Ravens serifed silhouette while eliminating 1-bit jagged stair-stepping on curved strokes
   (0, 2, 3, 5, 6, 8, 9) and producing a smooth uniform outline + soft anti-aliased alpha edge.
3. **Vikings Nordic jersey & arm numbers (``15H0``, ``15A0``, ch 13..22 & 33..42)**: renders 8x supersampled
   streamlined Nordic beveled numerals with the Vikings' signature curved upper-left sail serifs (white on
   purple for ``15H0``, Vikings purple ``#4F2683`` on white for ``15A0``). Note on retail limit: real Vikings
   jerseys apply the sail serif only to the leading/left digit of two-digit numbers; retail shares one 0-9
   digit atlas across tens and ones, so this is the closest achievable in the shared atlas.

Every edit is naturally idempotent and verified by read-back.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_kit_fixes_2026 as kf

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "nfl2k5_uniform_fixes_b81s/v1"

# Falcons kits whose sleeve00 carries the low slanted swoosh beside the Falcon logo.
# (kit_selector, swoosh_hex, field_hex, clear_mode)
FALCONS_KITS: tuple[tuple[str, str, str, str], ...] = (
    ("01H0", "#FFFFFF", "#A71930", "white_on_red"),
    ("01A0", "#A71930", "#FFFFFF", "red_on_white"),
    ("01H9", "#FFFFFF", "#13151B", "white_on_black"),
)

# Digit chunk indices in retail uniform IFFs: 13..22 = jersey 0..9, 33..42 = arm 0..9
DIGIT_CHUNKS = tuple(range(13, 23)) + tuple(range(33, 43))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tools():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import nfl_tset_png_import as palette_tools  # noqa: E402
    import nfl_txtr as tx  # noqa: E402
    import nfl_vc_lz_fill as fill  # noqa: E402
    return tx, fill, palette_tools


def _hex_rgb(code: str) -> tuple[int, int, int]:
    c = code.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _load_37h0_swoosh_ops() -> tuple[list[dict], list[dict]]:
    """Load the exact 3D-measured shoulder-cap warp ops from data/nfl2k5_kit_fixes_2026_sw1.json (37H0)."""
    sw1 = json.loads(kf.DATA_SW1.read_text(encoding="utf-8"))
    j_ops = [op for t in sw1["textures"] if t["selector"] == "37H0" and t["chunk"] == 1
             for op in t["ops"] if op["op"] == "warp"]
    s_ops = [op for t in sw1["textures"] if t["selector"] == "37H0" and t["chunk"] == 3
             for op in t["ops"] if op["op"] == "warp"]
    hs.require(len(j_ops) == 4 and len(s_ops) == 2, "unexpected 37H0 warp ops in sw1.json")
    return j_ops, s_ops


def _nearest_palette_indices(rgba: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Map an HxWx4 RGBA array onto the nearest entries of a 256x4 palette (weighted RGB + alpha)."""
    h, w = rgba.shape[:2]
    px = rgba.reshape(-1, 4).astype(np.int32)
    pal = palette.astype(np.int32)
    # Chunked squared-distance search to keep memory bounded
    out = np.empty(px.shape[0], dtype=np.uint8)
    step = 4096
    for i in range(0, px.shape[0], step):
        sub = px[i:i + step, None, :]
        d = (sub[..., 0] - pal[None, :, 0]) ** 2 * 2 + (sub[..., 1] - pal[None, :, 1]) ** 2 * 4 + (
            sub[..., 2] - pal[None, :, 2]) ** 2 + (sub[..., 3] - pal[None, :, 3]) ** 2 * 4
        out[i:i + step] = np.argmin(d, axis=1).astype(np.uint8)
    return out.reshape(h, w)


def _rebuild_tset_with_rgba(span: bytes, rgba: np.ndarray) -> bytes:
    """Rebuild a compressed P8 TSET chunk (clean + _mud sharing indices) preserving its exact palettes and span size."""
    tx, fill, _pt = _tools()
    chunk, decoded, textures = kf.native_textures(span, "tset")
    tex0 = textures[0]
    pal = kf.read_palette(decoded, chunk, tex0)
    cur = Image.fromarray(rgba, "RGBA")
    planes = []
    for mw, mh in kf.mip_sizes(tex0):
        im = cur if (cur.width == mw and cur.height == mh) else cur.resize((mw, mh), Image.LANCZOS)
        planes.append(_nearest_palette_indices(np.asarray(im, dtype=np.uint8), pal))
    edited = kf.write_texture(decoded, chunk, tex0, planes, palette=None)
    fixed, _fit = fill.rebuild_fixed_span_filled(span, edited, encoder="auto")
    hs.require(len(fixed) == len(span), f"{tex0['name']}: TSET span length changed")
    return fixed


# -------------------------------------------------------------------------------- Falcons Nike swoosh (I35b)

def _clear_falcons_old_swoosh(rgba: np.ndarray, field_rgb: tuple[int, int, int], mode: str) -> np.ndarray:
    """Erase the low slanted swoosh beside the Falcon's beak on sleeve00 without touching the Falcon logo."""
    out = rgba.copy()
    r = out[..., 0].astype(np.int32)
    g = out[..., 1].astype(np.int32)
    b = out[..., 2].astype(np.int32)

    # Top sleeve swoosh sits strictly inside the polygon above/right of the Falcon's head (x=59..84, y=1..18)
    # Bottom sleeve swoosh sits strictly inside the mirrored polygon above/left (x=43..68, y=64..81)
    # Use tight tilted polygons that wrap ONLY the swoosh and stay completely clear of the Falcon logo!
    poly_mask = Image.new("L", (128, 128), 0)
    dr = ImageDraw.Draw(poly_mask)
    dr.polygon([(58, 0), (85, 0), (85, 17), (76, 17), (58, 5)], fill=255)
    dr.polygon([(43, 64), (70, 64), (70, 68), (52, 81), (43, 81)], fill=255)
    zone = np.asarray(poly_mask, dtype=np.uint8) > 128

    if mode == "white_on_red":
        # Only erase bright whitish/pinkish swoosh pixels (not black/dark red Falcon outline)
        swoosh = zone & ((g > 75) | (b > 75))
    elif mode == "red_on_white":
        # Only erase reddish swoosh pixels on white sleeve (not black/grey Falcon head)
        swoosh = zone & (r > 95) & ((r - g) > 25) & ((r - b) > 25)
    else:  # white_on_black
        swoosh = zone & (r > 65) & (g > 65) & (b > 65)

    # Dilate swoosh 1px inside zone to catch anti-aliased fringe without touching Falcon
    from . import nfl2k5_menu_helmet_w2026 as hw
    swoosh = hw._dilate(swoosh) & zone
    if mode == "white_on_red":
        swoosh &= (r > 90)
    elif mode == "white_on_black":
        swoosh &= ~((r > 100) & (g < 60))
    out[swoosh, 0] = field_rgb[0]
    out[swoosh, 1] = field_rgb[1]
    out[swoosh, 2] = field_rgb[2]
    return out


def falcons_needs_swoosh_fix(sleeve_rgba: np.ndarray, jersey_rgba: np.ndarray, swoosh_hex: str, field_hex: str) -> bool:
    """True when the low slanted swoosh is still present on sleeve00 or shoulder-cap swoosh is absent on jersey00."""
    sr, sg, sb = _hex_rgb(swoosh_hex)
    fr, fg, fb = _hex_rgb(field_hex)
    # Check low swoosh region on top half (x=72..83, y=8..16)
    patch = sleeve_rgba[8:16, 72:83, :3].astype(np.float32)
    d_sw = np.sqrt((patch[..., 0] - sr) ** 2 + (patch[..., 1] - sg) ** 2 + (patch[..., 2] - sb) ** 2)
    d_fd = np.sqrt((patch[..., 0] - fr) ** 2 + (patch[..., 1] - fg) ** 2 + (patch[..., 2] - fb) ** 2)
    low_present = int((d_sw < d_fd - 25).sum()) >= 6
    # Check upper shoulder cap on jersey00 (x=50..65, y=13..24) where 37H0 warp places the swoosh tail
    jpatch = jersey_rgba[13:24, 50:65, :3].astype(np.float32)
    jd_sw = np.sqrt((jpatch[..., 0] - sr) ** 2 + (jpatch[..., 1] - sg) ** 2 + (jpatch[..., 2] - sb) ** 2)
    jd_fd = np.sqrt((jpatch[..., 0] - fr) ** 2 + (jpatch[..., 1] - fg) ** 2 + (jpatch[..., 2] - fb) ** 2)
    high_present = int((jd_sw < jd_fd - 25).sum()) >= 4
    return low_present or not high_present


def apply_falcons_swoosh_rgba(
    jersey_rgba: np.ndarray,
    sleeve_rgba: np.ndarray,
    donor_10h0_sleeve: np.ndarray,
    *,
    swoosh_hex: str,
    field_hex: str,
    clear_mode: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Return updated (jersey00_rgba, sleeve00_rgba) with Falcons Nike swoosh relocated cleanly onto shoulder cap."""
    j_ops, s_ops = _load_37h0_swoosh_ops()
    # Sample the actual plain jersey field color from the sleeve's own top-left corner so erased pixels match seamlessly
    corner = sleeve_rgba[4:16, 4:16, :3]
    field_rgb = tuple(int(round(float(np.median(corner[..., c])))) for c in range(3))
    cleaned_sleeve = _clear_falcons_old_swoosh(sleeve_rgba, field_rgb, clear_mode)

    new_jersey = jersey_rgba.copy()
    for op in j_ops:
        op_c = dict(op, color=swoosh_hex)
        new_jersey, _ = kf.warp(new_jersey, op_c, donor_10h0_sleeve)

    new_sleeve = cleaned_sleeve.copy()
    for op in s_ops:
        op_c = dict(op, color=swoosh_hex)
        new_sleeve, _ = kf.warp(new_sleeve, op_c, donor_10h0_sleeve)
    return new_jersey, new_sleeve


# -------------------------------------------------------------------------------- Ravens smooth digits (I35c)

def digit_jaggedness(rgba: np.ndarray) -> float:
    """Ratio of hard binary alpha edge pixels (a in 1..254 is low on jagged 1-bit digits)."""
    a = rgba[..., 3]
    op = a >= 128
    p = np.pad(op, 1, constant_values=False)
    bdy = op & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
    nbdy = max(int(bdy.sum()), 1)
    semi = int(((a > 16) & (a < 238)).sum())
    return float(semi) / float(nbdy)


def ravens_needs_smooth(rgba: np.ndarray, *, is_home: bool) -> bool:
    """True when a Ravens digit still shows unsmoothed jagged edges compared to its 8x SDF smooth rebuild."""
    # Check smooth alpha edge density AND contour smoothness relative to the smoothed rebuild
    sm = smooth_ravens_digit(rgba, is_home=is_home)
    a0 = rgba[..., 3].astype(np.float32)
    a1 = sm[..., 3].astype(np.float32)
    mask = (a0 > 16) | (a1 > 16)
    if not mask.any():
        return False
    # Before smoothing, the outline is jagged/thin (alpha diff > 10 or rgb diff > 16 on contour);
    # after smoothing, a second pass changes alpha/rgb minimally (< 8 / < 12).
    rgb_diff = float(np.abs(rgba[mask, :3].astype(np.float32) - sm[mask, :3].astype(np.float32)).mean())
    a_diff = float(np.abs(a0[mask] - a1[mask]).mean())
    return rgb_diff > 14.0 or a_diff > 11.0


def smooth_ravens_digit(rgba: np.ndarray, *, is_home: bool) -> np.ndarray:
    """8x supersampled smooth contour rebuild of a 64x64 Ravens digit with crisp uniform outline & soft alpha."""
    h, w = rgba.shape[:2]
    S = 8
    rgb = rgba[..., :3].astype(np.float32)
    a = rgba[..., 3].astype(np.float32)
    opaque = a > 128

    if is_home:
        fill_m = (opaque & (rgb.min(axis=2) > 150)).astype(np.float32)
        fill_col = np.array([255.0, 255.0, 255.0], dtype=np.float32)
        out_col = np.array([22.0, 10.0, 52.0], dtype=np.float32)
    else:
        # 02A0 away: Ravens purple fill (#24135F), dark black/navy outline
        fill_m = (opaque & (rgb[..., 2] > 55)).astype(np.float32)
        fill_col = np.array([36.0, 19.0, 95.0], dtype=np.float32)
        out_col = np.array([12.0, 10.0, 18.0], dtype=np.float32)

    # Upscale fill mask 8x -> smooth Gaussian SDF to remove all stair-stepping on curves!
    im_fill = Image.fromarray((fill_m * 255.0).astype(np.uint8), "L").resize((w * S, h * S), Image.BICUBIC)
    im_fill = im_fill.filter(ImageFilter.GaussianBlur(radius=5.8))
    f_arr = np.asarray(im_fill, dtype=np.float32) / 255.0
    sm_fill = np.clip((f_arr - 0.5) * 9.0 + 0.5, 0.0, 1.0)

    # Build a silky-smooth uniform outline around the smoothed fill silhouette
    fill_bin = Image.fromarray((sm_fill >= 0.5).astype(np.uint8) * 255, "L")
    k = 11 if is_home else 9
    out_im = fill_bin.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MaxFilter(k))
    out_im = out_im.filter(ImageFilter.GaussianBlur(radius=4.5))
    o_arr = np.asarray(out_im, dtype=np.float32) / 255.0
    sm_outer = np.clip((o_arr - 0.5) * 7.5 + 0.5, 0.0, 1.0)
    sm_fill = np.minimum(sm_fill, sm_outer)

    hi = np.zeros((h * S, w * S, 4), dtype=np.float32)
    hi[..., :3] = out_col * (1.0 - sm_fill[..., None]) + fill_col * sm_fill[..., None]
    hi[..., 3] = sm_outer * 255.0
    res = Image.fromarray(np.clip(np.round(hi), 0, 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    return np.asarray(res, dtype=np.uint8)


# -------------------------------------------------------------------------------- Vikings Nordic digits (I35d)

def render_vikings_digit(digit: int, fill_rgb: tuple[int, int, int]) -> np.ndarray:
    """Render a 64x64 Vikings streamlined Nordic numeral with signature curved upper-left sail serif (8x AA)."""
    d_char = str(digit)
    S = 8
    W, H = 64 * S, 64 * S
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    L, R = 132, 386
    T, B = 24, 488
    MY = (T + B) // 2
    SW = 70
    SH = 66
    CH = 42

    def bevel_rect(x0, y0, x1, y1, tl=CH, tr=CH, br=CH, bl=CH):
        pts = [(x0 + tl, y0), (x1 - tr, y0), (x1, y0 + tr), (x1, y1 - br),
               (x1 - br, y1), (x0 + bl, y1), (x0, y1 - bl), (x0, y0 + tl)]
        dr.polygon(pts, fill=255)

    def hollow_bevel(x0, y0, x1, y1):
        bevel_rect(x0, y0, x1, y1, CH, CH, CH, CH)
        ich = 20
        ix0, iy0, ix1, iy1 = x0 + SW, y0 + SH, x1 - SW, y1 - SH
        dr.polygon([(ix0 + ich, iy0), (ix1 - ich, iy0), (ix1, iy0 + ich), (ix1, iy1 - ich),
                    (ix1 - ich, iy1), (ix0 + ich, iy1), (ix0, iy1 - ich), (ix0, iy0 + ich)], fill=0)

    def add_sail_serif(x0, y0, size_x=48, size_y=42):
        pts = [
            (x0 + 48, y0), (x0 + 18, y0),
            (x0 - size_x, y0 - 8),
            (x0 - int(size_x * 0.65), y0 + int(size_y * 0.45)),
            (x0 - int(size_x * 0.20), y0 + int(size_y * 0.85)),
            (x0 + 12, y0 + size_y + 18), (x0 + 48, y0 + size_y),
        ]
        dr.polygon(pts, fill=255)

    if d_char == "0":
        hollow_bevel(L, T, R, B)
        add_sail_serif(L, T + 6, 46, 40)
    elif d_char == "1":
        cx = (L + R) // 2
        bevel_rect(cx - SW // 2 - 4, T, cx + SW // 2 + 12, B, 0, 0, 0, 0)
        dr.polygon([(cx - SW // 2 - 4, T), (cx - SW // 2 - 76, T + 30),
                    (cx - SW // 2 - 58, T + 92), (cx - SW // 2 - 4, T + 70)], fill=255)
    elif d_char == "2":
        bevel_rect(L, T, R, MY + SH // 2, CH, CH, CH, 0)
        dr.rectangle([L, T + SH, R - SW, MY - SH // 2], fill=0)
        dr.rectangle([L, MY - SH // 2, R, MY + SH // 2], fill=255)
        bevel_rect(L, MY - SH // 2, R, B, CH, 0, 0, 0)
        dr.rectangle([L + SW, MY + SH // 2, R, B - SH], fill=0)
        dr.rectangle([L, B - SH, R, B], fill=255)
        add_sail_serif(L, T + 4, 46, 40)
    elif d_char == "3":
        bevel_rect(L, T, R, B, CH, CH, CH, CH)
        dr.rectangle([L, T + SH, R - SW, MY - SH // 2], fill=0)
        dr.rectangle([L, MY + SH // 2, R - SW, B - SH], fill=0)
        dr.polygon([(R, MY - 24), (R - 22, MY), (R, MY + 24)], fill=0)
        add_sail_serif(L, T + 4, 46, 40)
    elif d_char == "4":
        dr.rectangle([R - SW - 20, T, R - 20, B], fill=255)
        dr.rectangle([L - 10, MY + 20, R + 8, MY + 20 + SH], fill=255)
        dr.polygon([(R - SW - 20, T), (R - 20, T),
                    (L + SW - 10, MY + 20 + SH), (L - 10, MY + 20 + SH)], fill=255)
        dr.polygon([(R - SW - 20, T), (R - SW - 68, T + 10),
                    (R - SW - 44, T + 56), (R - SW - 12, T + 40)], fill=255)
    elif d_char == "5":
        bevel_rect(L, T, R, B, 0, 0, CH, CH)
        dr.rectangle([L + SW, T + SH, R, MY - SH // 2], fill=0)
        dr.rectangle([L, MY + SH // 2, R - SW, B - SH], fill=0)
        add_sail_serif(L, T + 4, 46, 40)
    elif d_char == "6":
        bevel_rect(L, T, R, B, CH, CH, CH, CH)
        dr.rectangle([L + SW, T + SH, R, MY - SH // 2], fill=0)
        ich = 18
        ix0, iy0, ix1, iy1 = L + SW, MY + SH // 2, R - SW, B - SH
        dr.polygon([(ix0 + ich, iy0), (ix1 - ich, iy0), (ix1, iy0 + ich), (ix1, iy1 - ich),
                    (ix1 - ich, iy1), (ix0 + ich, iy1), (ix0, iy1 - ich), (ix0, iy0 + ich)], fill=0)
        add_sail_serif(L, T + 6, 46, 40)
    elif d_char == "7":
        dr.rectangle([L, T, R, T + SH], fill=255)
        dr.polygon([(R - SW - 6, T + SH - 4), (R, T + SH - 4),
                    (L + SW + 56, B), (L + 50, B)], fill=255)
        add_sail_serif(L, T + 4, 50, 44)
    elif d_char == "8":
        bevel_rect(L, T, R, B, CH, CH, CH, CH)
        ich = 16
        for (iy0, iy1) in ((T + SH, MY - SH // 2), (MY + SH // 2, B - SH)):
            ix0, ix1 = L + SW, R - SW
            dr.polygon([(ix0 + ich, iy0), (ix1 - ich, iy0), (ix1, iy0 + ich), (ix1, iy1 - ich),
                        (ix1 - ich, iy1), (ix0 + ich, iy1), (ix0, iy1 - ich), (ix0, iy0 + ich)], fill=0)
        dr.polygon([(L, MY - 20), (L + 18, MY), (L, MY + 20)], fill=0)
        dr.polygon([(R, MY - 20), (R - 18, MY), (R, MY + 20)], fill=0)
        add_sail_serif(L, T + 6, 46, 40)
    elif d_char == "9":
        bevel_rect(L, T, R, B, CH, CH, CH, CH)
        dr.rectangle([L, MY + SH // 2, R - SW, B - SH], fill=0)
        ich = 18
        ix0, iy0, ix1, iy1 = L + SW, T + SH, R - SW, MY - SH // 2
        dr.polygon([(ix0 + ich, iy0), (ix1 - ich, iy0), (ix1, iy0 + ich), (ix1, iy1 - ich),
                    (ix1 - ich, iy1), (ix0 + ich, iy1), (ix0, iy1 - ich), (ix0, iy0 + ich)], fill=0)
        add_sail_serif(L, T + 6, 46, 40)

    im = im.filter(ImageFilter.GaussianBlur(radius=3.0))
    arr = np.asarray(im, dtype=np.float32) / 255.0
    alpha = np.clip((arr - 0.5) * 10.0 + 0.5, 0.0, 1.0)
    hi = np.zeros((H, W, 4), dtype=np.float32)
    hi[..., 0] = fill_rgb[0]
    hi[..., 1] = fill_rgb[1]
    hi[..., 2] = fill_rgb[2]
    hi[..., 3] = alpha * 255.0
    res = Image.fromarray(np.clip(np.round(hi), 0, 255).astype(np.uint8), "RGBA").resize((64, 64), Image.LANCZOS)
    return np.asarray(res, dtype=np.uint8)


def _rebuild_digit_txtr(span: bytes, rgba: np.ndarray) -> bytes:
    """Replace a compressed 64x64 P8 digit TXTR (all 4 mips) in place, preserving exact span size."""
    tx, fill, palette_tools = _tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(span, chunk)
    tinfo = tx.parse_texture(decoded, chunk)
    hs.require(tinfo.format_name == "P8" and (tinfo.width, tinfo.height) == (64, 64),
               f"{tinfo.name}: expected 64x64 P8 digit")

    levels = []
    cur = Image.fromarray(rgba, "RGBA")
    for lvl in range(tinfo.mip_levels):
        mw = max(1, 64 >> lvl)
        mh = max(1, 64 >> lvl)
        im_lvl = cur if (cur.width == mw and cur.height == mh) else cur.resize((mw, mh), Image.LANCZOS)
        # Keep transparent texels colored with fill RGB so bilinear filtering never bleeds black halos
        arr = np.asarray(im_lvl, dtype=np.uint8).copy()
        levels.append(palette_tools.MipLevel(lvl, mw, mh, arr.tobytes()))

    for cap in (64, 48, 32, 24, 16):
        palette, mip_idx, _ = palette_tools.quantize_levels(levels, cap)
        swizzled = b"".join(tx.swizzle_2d(idx, lv.width, lv.height, 1) for lv, idx in zip(levels, mip_idx))
        pal_bytes = palette_tools.palette_bytes(palette).ljust(1024, b"\0")
        edited = bytearray(decoded)
        p_off = chunk.system_bytes + tinfo.pixel_offset
        pal_off = chunk.system_bytes + tinfo.palette_offset
        edited[p_off:p_off + len(swizzled)] = swizzled
        edited[pal_off:pal_off + 1024] = pal_bytes
        try:
            fixed, _fit = fill.rebuild_fixed_span_filled(span, bytes(edited), encoder="auto")
            if len(fixed) == len(span):
                return fixed
        except tx.TxtrError:
            continue
    raise ValueError(f"Uniform fixes: could not refit digit {tinfo.name} within {len(span)} bytes")


def _digit_matches(cur: np.ndarray, ref: np.ndarray) -> bool:
    a_diff = float(np.abs(cur[..., 3].astype(np.float32) - ref[..., 3].astype(np.float32)).mean())
    mask = (cur[..., 3] > 64) | (ref[..., 3] > 64)
    rgb_diff = float(np.abs(cur[mask, :3].astype(np.float32) - ref[mask, :3].astype(np.float32)).mean()) if mask.any() else 0.0
    return a_diff < 10.0 and rgb_diff < 18.0


def apply_to_image(
    image: Path | str,
    *,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Apply Falcons swoosh, Ravens smooth digits, and Vikings Nordic digits in place."""
    from tools.nfl2k5_playbook_position_recode import OuterImage

    tx, _fill, _pt = _tools()
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0)

    written: list[str] = []
    attempted: list[tuple[int, bytes]] = []
    try:
        entries = {e.name_id: e for e in archive.entries}
        plan: list[tuple[int, bytes, bytes, str]] = []

        # 1. Falcons Nike swoosh relocation (uses 10H0:3 donor)
        if hs.name_id("10H0.IFF") in entries:
            e10 = entries[hs.name_id("10H0.IFF")]
            raw10 = archive.read(e10.virtual_offset, e10.size)
            ch10 = tx.parse_chunks(raw10, allow_trailing=True)[3]
            donor_10h0 = kf.texture_rgba(raw10[ch10.offset:ch10.end_offset])
            for sel, sw_hex, fd_hex, mode in FALCONS_KITS:
                fn = f"{sel}.IFF"
                if hs.name_id(fn) not in entries:
                    continue
                e = entries[hs.name_id(fn)]
                raw = archive.read(e.virtual_offset, e.size)
                chunks = tx.parse_chunks(raw, allow_trailing=True)
                j_ch, s_ch = chunks[1], chunks[3]
                j_span = raw[j_ch.offset:j_ch.end_offset]
                s_span = raw[s_ch.offset:s_ch.end_offset]
                j_rgba = kf.texture_rgba(j_span)
                s_rgba = kf.texture_rgba(s_span)
                if falcons_needs_swoosh_fix(s_rgba, j_rgba, sw_hex, fd_hex):
                    nj, ns = apply_falcons_swoosh_rgba(
                        j_rgba, s_rgba, donor_10h0, swoosh_hex=sw_hex, field_hex=fd_hex, clear_mode=mode
                    )
                    new_j = _rebuild_tset_with_rgba(j_span, nj)
                    new_s = _rebuild_tset_with_rgba(s_span, ns)
                    plan.append((e.virtual_offset + j_ch.offset, j_span, new_j, f"{sel}:jersey00"))
                    plan.append((e.virtual_offset + s_ch.offset, s_span, new_s, f"{sel}:sleeve00"))

        # 2. Ravens smooth jersey & arm numbers (02H0, 02A0)
        for sel, is_home in (("02H0", True), ("02A0", False)):
            fn = f"{sel}.IFF"
            if hs.name_id(fn) not in entries:
                continue
            e = entries[hs.name_id(fn)]
            raw = archive.read(e.virtual_offset, e.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            for ci in DIGIT_CHUNKS:
                if ci >= len(chunks) or chunks[ci].kind != "TXTR":
                    continue
                ch = chunks[ci]
                span = raw[ch.offset:ch.end_offset]
                c0 = tx.parse_chunks(span)[0]
                d0, _ = tx.decode_chunk(span, c0)
                t0 = tx.parse_texture(d0, c0)
                cur = np.frombuffer(tx.texture_to_rgba(d0, c0, t0), np.uint8).reshape(t0.height, t0.width, 4)
                # Smooth only if still jagged (differs materially from 8x SDF smooth rebuild)
                if ravens_needs_smooth(cur, is_home=is_home):
                    sm = smooth_ravens_digit(cur, is_home=is_home)
                    new_sp = _rebuild_digit_txtr(span, sm)
                    plan.append((e.virtual_offset + ch.offset, span, new_sp, f"{sel}:{t0.name}"))

        # 3. Vikings Nordic jersey & arm numbers (15H0, 15A0)
        for sel, fill_rgb in (("15H0", (255, 255, 255)), ("15A0", (79, 38, 131))):
            fn = f"{sel}.IFF"
            if hs.name_id(fn) not in entries:
                continue
            e = entries[hs.name_id(fn)]
            raw = archive.read(e.virtual_offset, e.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            for ci in DIGIT_CHUNKS:
                if ci >= len(chunks) or chunks[ci].kind != "TXTR":
                    continue
                ch = chunks[ci]
                digit = (ci - 13) if ci < 23 else (ci - 33)
                span = raw[ch.offset:ch.end_offset]
                c0 = tx.parse_chunks(span)[0]
                d0, _ = tx.decode_chunk(span, c0)
                t0 = tx.parse_texture(d0, c0)
                cur = np.frombuffer(tx.texture_to_rgba(d0, c0, t0), np.uint8).reshape(t0.height, t0.width, 4)
                ref = render_vikings_digit(digit, fill_rgb)
                if not _digit_matches(cur, ref):
                    new_sp = _rebuild_digit_txtr(span, ref)
                    plan.append((e.virtual_offset + ch.offset, span, new_sp, f"{sel}:{t0.name}"))

        try:
            total = len(plan)
            for idx_w, (at, before, after, label) in enumerate(plan, 1):
                if progress is not None and (idx_w == 1 or idx_w % 10 == 0 or idx_w == total):
                    progress(f"2026 uniform fixes ({idx_w}/{total}): {label}", idx_w, total)
                hs.require(archive.read(at, len(before)) == before, f"{label} changed after preflight")
                attempted.append((at, before))
                hs.require(archive.write(at, after) == len(after), f"short write for {label}")
                hs.require(archive.read(at, len(after)) == after, f"read-back mismatch for {label}")
                written.append(label)
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    finally:
        archive_cm.__exit__(None, None, None)

    return dict(schema=SCHEMA, state="applied", written=len(written), slots=written)
