"""I33 (b81 stream-art): SportsCenter & Team Select helmet card cleanup across all 32 teams.

Cleans the style-0 helmet cards (``helm_h<code>_0`` / ``helm_a<code>_0`` in ``logos.cdf`` 256x256 and
``logos128.cdf`` 128x128) directly in place while leaving the ESPN bottom bar untouched:

1. **All 32 teams (64 cards per aggregate)**: smooths the 1-bit hard cutout silhouette above the bottom bar
   into a soft anti-aliased edge, removes stray detached alpha dust, and bleeds interior shell RGB outward
   into semi-transparent edge pixels so no light/grey halo fringe appears over SportsCenter's red background.
2. **Seahawks (``26``)**: removes stray cutout artifacts, eliminates the light halo fringe around the dark
   navy crown/facemask, and smoothly denoises forehead banding while preserving the crisp Seahawks decal.
3. **Browns (``30``)**: removes the pitch-black SpeedFlex vent blotches and bottom seam line inside the
   orange shell, restores smooth glossy orange shading via edge-preserving bilateral filtering (eliminating
   blocky polygon posterization), and cleans the top crown stripe.
4. **Rams (``23``)**: removes the pitch-black vent cutouts on the bright yellow horn and royal blue shell
   and smooths blocky crown facets.

All edits are same-size in-place P8 re-quantisations via ``nfl2k5_menu_helmet_w2026``'s deterministic integer
median-cut quantiser. Naturally idempotent: already-cleaned cards have soft crown alpha and no shell blotches,
so re-running is a no-op.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Callable

import numpy as np
from PIL import Image, ImageFilter

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_menu_helmet_w2026 as hw

SCHEMA = "nfl2k5_menu_helmet_fixes/v1"
TEAM_CODES = tuple(f"{i:02d}" for i in range(31)) + ("37",)
AGGREGATES = ("logos", "logos128")
ROOT = Path(__file__).resolve().parents[2]

# ----------------------------------------------------------------------------- Seahawks logo touch-up (b81, 12/5)
# Noah 12/5: "seahawks helmet, perhaps use my custom software to paint it, the top of the seahawk logo above the eye
# has a stray line". A stroke left from the 2004 logo rises off the top of the head above the eye on both logos of the
# 2026 helmet (helmet02 of 26H0/26A0 and 26H4/26A4; the kits' own helmet00 copy of the logo is clean) and on every
# Team Select helmet card rendered from it. It was painted out in the SOFTDRINK Design Lab; each region below is that
# design cropped to its box (data/nfl2k5_menu_helmet_fixes/seahawks_2026/, written with the pins below by
# tools/b81_stream_art_seahawks_touchup.py). A region is written only over the exact art it was painted on (``before``,
# SHA-256 of the box's RGBA), with the slot's own palette entries; any other art is left alone and reported.
TOUCHUP_DIR = ROOT / "data" / "nfl2k5_menu_helmet_fixes" / "seahawks_2026"
# BEGIN SEAHAWKS_TOUCHUPS (tools/b81_stream_art_seahawks_touchup.py)
SEAHAWKS_TOUCHUPS: tuple[dict, ...] = (
    {'kind': 'card', 'png': 'card_logos_helm_h26_0.png', 'box': (161, 50), 'before': 'de1a728779b8243b91baea92c7b38e037b3501e8458d0e159958233508e3e0cb', 'after': '5b24a2ca5f6d6357253d4905e2c2de213e63c6f6a27203df9429615179e45696', 'texels': 158, 'aggregate': 'logos', 'member': 'helm_h26_0'},
    {'kind': 'card', 'png': 'card_logos128_helm_h26_0.png', 'box': (82, 25), 'before': 'ff84a97c902a4b4ca6fab452437ec82a3d536745b6614a56167d000bcbebd6cb', 'after': '581a72fcdf0735884d7e89a5827c7ff8ff9cf2e764c5b439e2abc2d704c337e2', 'texels': 25, 'aggregate': 'logos128', 'member': 'helm_h26_0'},
    {'kind': 'card', 'png': 'card_logos_helm_a26_0.png', 'box': (72, 51), 'before': 'af42b174d50c3457fd34dfd5f8a6dd3685924ed0c0b4f7b1366d01217d3f5bfd', 'after': 'e140d9e45702a5de6c44657a66f1955f9d75ae96304bec2e7abdefcf03566017', 'texels': 91, 'aggregate': 'logos', 'member': 'helm_a26_0'},
    {'kind': 'card', 'png': 'card_logos128_helm_a26_0.png', 'box': (37, 25), 'before': '38924fed31e45164ab1b90cf2fb0b1b58c40e1acfa6c27248117829cb3159197', 'after': '9a88830c3ac30a1d70e47a9df811cedf481b10d32e7c94d072afc74b2010e7ca', 'texels': 21, 'aggregate': 'logos128', 'member': 'helm_a26_0'},
    {'kind': 'card', 'png': 'card_logos_helm_h26_4.png', 'box': (161, 50), 'before': '2daa2945b8d59a9eb5fdd0e699defef428da7df6baaf5464c0a8b7e03b095105', 'after': '15552ef3e28929780d791822079997d2f569ed722c70b78462709724e2ea4976', 'texels': 175, 'aggregate': 'logos', 'member': 'helm_h26_4'},
    {'kind': 'card', 'png': 'card_logos128_helm_h26_4.png', 'box': (82, 25), 'before': 'f05946c6c5f22715cadc6e6c69ddf5ac8f121e1936fad84fad51a910a4c40640', 'after': '4b802f182816efa09892f435fdd765bce5bc1fc2f36078bcc56fd62ff054dc43', 'texels': 32, 'aggregate': 'logos128', 'member': 'helm_h26_4'},
    {'kind': 'card', 'png': 'card_logos_helm_a26_4.png', 'box': (72, 50), 'before': '120ffc3e0d4670e327c3beada4679ddbda24e376ebbe4f2de9643e702e3f9105', 'after': 'f8dceb69b70f3a36c5f8b8e9991670aaf648e2c3854e737d29378ef247f38d8f', 'texels': 122, 'aggregate': 'logos', 'member': 'helm_a26_4'},
    {'kind': 'card', 'png': 'card_logos128_helm_a26_4.png', 'box': (37, 25), 'before': '2910e3581d39d30df6cf58af79086ffc1f88f6165561661dd47bcefcfc6d8337', 'after': '55862dd8e2ad3a0af7b2900f9158a8ff1e435ebd7d790465a29c3e9468950c92', 'texels': 33, 'aggregate': 'logos128', 'member': 'helm_a26_4'},
    {'kind': 'kit', 'png': 'helmet02_26H0_top.png', 'box': (91, 91), 'before': 'b9dd0500342951756887258b22f4bbc49660dd1fb146e139dc569be52cb18577', 'after': '843be3ccf8db141a11c183bd09195db08ac4b438d76d2a48d12ae8d38d2af0f2', 'texels': 47, 'kits': ('26H0', '26A0'), 'texture': 'helmet02'},
    {'kind': 'kit', 'png': 'helmet02_26H0_bottom.png', 'box': (91, 158), 'before': '5fcc490e384b9f063f5bbb88cb8d63da8627b58950e39e432dcb0fde63f2443a', 'after': '73e4c2e68e109f17eb5afd72cb864bdc7fdfb44b8df36df936d97da810d610c4', 'texels': 49, 'kits': ('26H0', '26A0'), 'texture': 'helmet02'},
    {'kind': 'kit', 'png': 'helmet02_26H4_top.png', 'box': (91, 91), 'before': '50f599df3f4b7a1c91c7071e46430ea464669dcf6e18af88e674c1b44620cea8', 'after': '83e5d07943e4604c62db8f7493e781b7975724e80e305c418e53a35c2c140596', 'texels': 47, 'kits': ('26H4', '26A4'), 'texture': 'helmet02'},
    {'kind': 'kit', 'png': 'helmet02_26H4_bottom.png', 'box': (91, 158), 'before': '60ef7fe849cd5bd2d2e5b2a3ea0751240faa3db72170c3b12711a7ae4b5c1146', 'after': 'b72f3648bf5db3d08a376f46b1931048b72a228067c6fc0fc553836c7fdc1e3d', 'texels': 49, 'kits': ('26H4', '26A4'), 'texture': 'helmet02'},
)
# END SEAHAWKS_TOUCHUPS


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_bar_y(rgba: np.ndarray) -> int:
    """First row of the ESPN black/yellow bottom bar (~159 at 256px, ~79 at 128px)."""
    h, w = rgba.shape[:2]
    lo = int(h * 0.54)
    hi = int(h * 0.72)
    for y in range(lo, hi):
        if int((rgba[y, :, 3] > 200).sum()) > int(w * 0.92):
            return y
    return int(round(h * (159.0 / 256.0)))


def count_hard_crown_edges(rgba: np.ndarray, bar_y: int | None = None) -> int:
    """Count direct 0->250+ alpha step jumps along the helmet silhouette above the bottom bar."""
    bar_y = find_bar_y(rgba) if bar_y is None else bar_y
    crown_h = max(1, int(bar_y * 0.75))
    a_full = rgba[:bar_y, :, 3]
    zero_full = a_full == 0
    # Pad top/left/right as transparent, bottom as opaque so slicing at crown_h creates no false edges.
    p0 = np.pad(zero_full, ((1, 1), (1, 1)), constant_values=True)
    p0[-1, :] = False
    touch_zero = p0[:-2, 1:-1] | p0[2:, 1:-1] | p0[1:-1, :-2] | p0[1:-1, 2:]
    hard = (a_full[:crown_h] >= 250) & touch_zero[:crown_h]
    return int(hard.sum())


def _inpaint_mask(rgb: np.ndarray, mask: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Iterative diffusion inpainting of ``mask`` pixels from ``known`` pixels, followed by local smoothing."""
    out = rgb.astype(np.float32).copy()
    k = known.copy()
    todo = mask & ~k
    for _ in range(48):
        if not todo.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(k.shape, dtype=np.float32)
        h, w = k.shape
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                sk = np.pad(k, 1, constant_values=False)[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                sc = np.pad(out, [(1, 1), (1, 1), (0, 0)], mode="edge")[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                acc += np.where(sk[..., None], sc, 0.0)
                cnt += sk.astype(np.float32)
        ready = todo & (cnt > 0)
        if not ready.any():
            break
        out[ready] = acc[ready] / cnt[ready, None]
        k |= ready
        todo &= ~ready
    h, w = k.shape
    for _ in range(6):
        acc = out.copy()
        cnt = np.ones((h, w), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                sc = np.pad(out, [(1, 1), (1, 1), (0, 0)], mode="edge")[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                acc += sc
                cnt += 1.0
        out = np.where(mask[..., None], acc / cnt[..., None], out)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def _bilateral_region(
    rgb: np.ndarray,
    region_mask: np.ndarray,
    *,
    radius: int = 3,
    sigma_color: float = 26.0,
    iters: int = 3,
) -> np.ndarray:
    """Edge-preserving bilateral smoothing restricted to ``region_mask``."""
    out = rgb.astype(np.float32).copy()
    inv_2sc2 = 1.0 / (2.0 * sigma_color * sigma_color)
    h, w = region_mask.shape
    for _ in range(iters):
        acc = np.zeros_like(out)
        wsum = np.zeros((h, w), dtype=np.float32)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                sw = float(np.exp(-(dx * dx + dy * dy) / (2.0 * max(radius * 0.65, 0.5) ** 2)))
                sm = np.pad(region_mask, radius, constant_values=False)[radius + dy:radius + dy + h,
                                                                        radius + dx:radius + dx + w]
                sc = np.pad(out, [(radius, radius), (radius, radius), (0, 0)], mode="edge")[
                    radius + dy:radius + dy + h, radius + dx:radius + dx + w
                ]
                diff2 = np.sum((sc - out) ** 2, axis=2)
                wt = np.where(sm, sw * np.exp(-diff2 * inv_2sc2), 0.0)
                acc += sc * wt[..., None]
                wsum += wt
        valid = region_mask & (wsum > 1e-6)
        out[valid] = acc[valid] / wsum[valid, None]
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def _clean_edges(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    """Remove stray detached alpha dust, anti-alias outer silhouette, and bleed interior RGB outward."""
    out = rgba.copy().astype(np.float32)
    top = out[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    h, w = a.shape

    # Remove tiny detached speckles outside the main helmet component
    labels, cnt = hw.components(a >= 40)
    if cnt > 1:
        sizes = [(int((labels == lb).sum()), lb) for lb in range(1, cnt + 1)]
        main_lb = max(sizes)[1]
        dust_limit = max(12, (w * h) // 1200)
        for sz, lb in sizes:
            if lb != main_lb and sz < dust_limit:
                a[labels == lb] = 0.0

    # Gently smooth the outer 1-2px alpha silhouette while keeping the solid interior untouched
    blur_radius = 0.72 if w >= 200 else 0.55
    a_u8 = np.clip(np.round(a), 0, 255).astype(np.uint8)
    a_blur = np.asarray(Image.fromarray(a_u8, "L").filter(ImageFilter.GaussianBlur(radius=blur_radius)),
                        dtype=np.float32)
    opaque = a >= 235
    p = np.pad(opaque, 1, constant_values=False)
    interior = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    new_a = np.where(interior, a, a_blur)
    new_a = np.where(new_a < 14.0, 0.0, new_a)

    # Bleed interior RGB outward into semi-transparent edge pixels without creating a bright halo
    # (on dark pixels, cap bled RGB at the local opaque median/dark-side so specular highlights never bleed out).
    known = opaque.copy()
    cur = rgb.copy()
    for _ in range(4):
        need = (new_a > 0) & ~known
        if not need.any():
            break
        acc = np.zeros_like(cur)
        cnt_f = np.zeros((h, w), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                sk = np.pad(known, 1, constant_values=False)[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                sc = np.pad(cur, [(1, 1), (1, 1), (0, 0)], mode="edge")[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                acc += np.where(sk[..., None], sc, 0.0)
                cnt_f += sk.astype(np.float32)
        ready = need & (cnt_f > 0)
        if not ready.any():
            break
        bled = acc[ready] / cnt_f[ready, None]
        # Never brighten an existing darker edge pixel (prevents bright halo bleed from specular rim)
        orig_luma = cur[ready].mean(axis=1, keepdims=True)
        bled_luma = bled.mean(axis=1, keepdims=True)
        use_bled = (orig_luma < 1.0) | (bled_luma <= orig_luma + 12.0)
        cur[ready] = np.where(use_bled, bled, np.minimum(cur[ready], bled))
        known |= ready

    top[..., :3] = cur
    top[..., 3] = new_a
    out[:bar_y] = top
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def browns_blotch_mask(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    """Detect pitch-black / dark-grey SpeedFlex vent blotches and bottom seam lines inside the orange shell."""
    top = rgba[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    h, w = a.shape
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    orange = (a >= 200) & (r > 95) & (r > g + 25) & (r > b + 45)
    # Pitch-black / very dark blotches strictly inside the orange shell (exclude outer rim crown stripe & chinstrap)
    dark = (a >= 200) & (rgb.max(axis=2) < 48) & ((r - b) < 35)
    outside = a < 128
    rim = outside.copy()
    for _ in range(5 if w >= 200 else 3):
        rim = hw._dilate(rim)
    labels, cnt = hw.components(dark)
    blotch = np.zeros_like(dark)
    min_area = 10 if w >= 200 else 5
    max_area = int(h * w * 0.04)
    for lb in range(1, cnt + 1):
        comp = labels == lb
        area = int(comp.sum())
        if area < min_area or area > max_area:
            continue
        if (comp & rim).any():
            continue
        ys, _xs = np.where(comp)
        border = hw._dilate(comp) & ~comp
        or_ratio = float((border & orange).sum()) / max(int(border.sum()), 1)
        if or_ratio >= 0.45 and float(ys.mean()) > h * 0.16:
            blotch |= comp
    return blotch


def _fix_browns(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    out = rgba.copy()
    top = out[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    h, w = a.shape
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    orange = (a >= 200) & (r > 95) & (r > g + 25) & (r > b + 45)
    blotch = browns_blotch_mask(out, bar_y)
    # Dilate blotch by 1px to catch dark anti-aliased fringe, avoiding silver/white chinstrap
    chinstrap = (rgb.max(axis=2) > 130) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 25)
    blotch_exp = hw._dilate(blotch) & (a >= 200) & ~chinstrap
    if blotch_exp.any():
        rgb = _inpaint_mask(rgb, blotch_exp, orange & ~blotch_exp)
    # Smooth posterized orange polygons into a glossy NFL helmet gradient
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    shell_smooth = (a >= 200) & (((r > 90) & (r > g + 22) & (r > b + 40)) | blotch_exp)
    rad = max(2, w // 64)
    rgb = _bilateral_region(rgb, shell_smooth, radius=rad, sigma_color=28.0, iters=4)
    top[..., :3] = rgb
    out[:bar_y] = top
    return _clean_edges(out, bar_y)


def rams_blotch_mask(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    """Detect isolated pitch-black SpeedFlex vent cutouts on the Rams yellow horn / royal blue shell."""
    top = rgba[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    h, w = a.shape
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    yellow = (a >= 200) & (r > 130) & (g > 90) & (b < 90)
    blue = (a >= 200) & (b > 65) & (b > r + 20)
    shell = yellow | blue
    dark = (a >= 200) & (rgb.max(axis=2) < 26)
    dark[max(0, h - 2):, :] = False
    labels, cnt = hw.components(dark)
    blotch = np.zeros_like(dark)
    min_area = 12 if w >= 200 else 4
    max_area = int(h * w * 0.025)
    for lb in range(1, cnt + 1):
        comp = labels == lb
        area = int(comp.sum())
        if area < min_area or area > max_area:
            continue
        border = hw._dilate(hw._dilate(comp)) & ~comp
        sh_ratio = float((border & shell).sum()) / max(int(border.sum()), 1)
        if sh_ratio >= 0.45:
            blotch |= comp
    return blotch


def _fix_rams(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    out = rgba.copy()
    top = out[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    h, w = a.shape
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    yellow = (a >= 200) & (r > 130) & (g > 90) & (b < 90)
    blue = (a >= 200) & (b > 65) & (b > r + 20)
    shell = yellow | blue
    blotch = rams_blotch_mask(out, bar_y)
    blotch_exp = hw._dilate(blotch) & (a >= 200)
    if blotch_exp.any():
        rgb = _inpaint_mask(rgb, blotch_exp, shell & ~blotch_exp)
    # Gentle edge-preserving smooth on the blue/yellow shell to remove crown polygon stepping
    rgb = _bilateral_region(rgb, shell | blotch_exp, radius=max(2, w // 96), sigma_color=22.0, iters=2)
    top[..., :3] = rgb
    out[:bar_y] = top
    return _clean_edges(out, bar_y)


def seahawks_navy_roughness(rgba: np.ndarray, bar_y: int) -> float:
    """Mean Laplacian luma roughness inside the Seahawks dark-navy shell (forehead banding / dithering)."""
    top = rgba[:bar_y]
    rgb = top[..., :3].astype(np.float32)
    a = top[..., 3]
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    navy = (a >= 220) & (r < 72) & (g < 88) & (b < 115) & (b >= r - 5)
    p = np.pad(navy, 1, constant_values=False)
    inner = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    if not inner.any():
        return 0.0
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    pl = np.pad(luma, 1, mode="edge")
    lap = np.abs(4.0 * luma - pl[:-2, 1:-1] - pl[2:, 1:-1] - pl[1:-1, :-2] - pl[1:-1, 2:])
    return float(lap[inner].mean())


def _fix_seahawks(rgba: np.ndarray, bar_y: int) -> np.ndarray:
    out = rgba.copy()
    top = out[:bar_y]
    rgb = top[..., :3]
    a = top[..., 3]
    _h, w = a.shape
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    navy = (a >= 220) & (r < 72) & (g < 88) & (b < 115) & (b >= r - 5)
    rgb = _bilateral_region(rgb, navy, radius=max(2, w // 96), sigma_color=20.0, iters=3)
    top[..., :3] = rgb
    out[:bar_y] = top
    return _clean_edges(out, bar_y)


def needs_cleanup(code: str, rgba: np.ndarray) -> bool:
    """True when this helmet card has rough edges, forehead banding/halo, or pitch-black shell blotches."""
    h, _w = rgba.shape[:2]
    bar_y = find_bar_y(rgba)
    hard_limit = 45 if h >= 200 else 18
    if count_hard_crown_edges(rgba, bar_y) > hard_limit:
        return True
    if code == "26":
        rough_limit = 4.30 if h >= 200 else 6.00
        if seahawks_navy_roughness(rgba, bar_y) > rough_limit:
            return True
    if code == "30":
        blotch_limit = 25 if h >= 200 else 6
        if int(browns_blotch_mask(rgba, bar_y).sum()) > blotch_limit:
            return True
    if code == "23":
        blotch_limit = 20 if h >= 200 else 5
        if int(rams_blotch_mask(rgba, bar_y).sum()) > blotch_limit:
            return True
    return False


def clean_card_rgba(code: str, rgba: np.ndarray) -> np.ndarray:
    """Return the cleaned RGBA image for team ``code``'s style-0 helmet card."""
    bar_y = find_bar_y(rgba)
    if code == "30":
        return _fix_browns(rgba, bar_y)
    if code == "26":
        return _fix_seahawks(rgba, bar_y)
    if code == "23":
        return _fix_rams(rgba, bar_y)
    return _clean_edges(rgba, bar_y)


def _rgba_sha(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array, dtype=np.uint8).tobytes()).hexdigest()


def touchup_picture(row: dict) -> np.ndarray:
    """The painted region of one touch-up row (RGBA), checked against its pin."""
    with Image.open(TOUCHUP_DIR / row["png"]) as image:
        picture = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    hs.require(_rgba_sha(picture) == row["after"], f"{row['png']}: touch-up picture differs from its pin")
    return picture


def touch_up_rgba(rgba: np.ndarray, row: dict) -> tuple[np.ndarray | None, str]:
    """``(new RGBA, "applied")`` when the row's box holds the art it was painted on; ``(None, "already")`` when it holds
    the painted art; ``(None, "other_art")`` otherwise (a user's own art is left alone)."""
    picture = touchup_picture(row)
    x0, y0 = row["box"]
    h, w = picture.shape[:2]
    region = rgba[y0:y0 + h, x0:x0 + w, :4]
    if region.shape != picture.shape:
        return None, "other_art"
    digest = _rgba_sha(region)
    if digest == row["after"]:
        return None, "already"
    if digest != row["before"]:
        return None, "other_art"
    out = np.array(rgba, dtype=np.uint8, copy=True)
    out[y0:y0 + h, x0:x0 + w, :4] = picture
    return out, "applied"


def _exact_indices(colours: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Palette index of every colour (each must be a palette entry exactly: the design paints only colours the
    texture already holds)."""
    flat = colours.reshape(-1, 4).astype(np.int64)
    match = (flat[:, None, :] == palette[None, :, :4].astype(np.int64)).all(axis=2)
    hs.require(bool(match.any(axis=1).all()), "touch-up colour is not in the texture's palette")
    return match.argmax(axis=1).astype(np.uint8).reshape(colours.shape[:-1])


def touch_up_card(aggregate: str, member: str, span: bytes) -> tuple[bytes, list[dict]]:
    """Apply the touch-up rows of one Team Select card slot (single-level P8): ``(new span, slot records)``."""
    rows = [r for r in SEAHAWKS_TOUCHUPS if r["kind"] == "card" and r["aggregate"] == aggregate and r["member"] == member]
    if not rows:
        return span, []
    from tools import nfl_txtr as tx
    indices, palette, base = hw.read_slot(span)
    h, w = indices.shape
    records = []
    for row in rows:
        rgba = palette[indices].astype(np.uint8)
        new, state = touch_up_rgba(rgba, row)
        if new is not None:
            changed = (new != rgba).any(axis=2)
            indices[changed] = _exact_indices(new[changed][:, None, :], palette)[:, 0]
        records.append(dict(slot=f"{aggregate}/{member}", png=row["png"],
                            state="already_applied" if state == "already" else state))
    out = bytearray(span)
    out[base:base + w * h] = tx.swizzle_2d(np.ascontiguousarray(indices, np.uint8).tobytes(), w, h, 1)
    hs.require(len(out) == len(span), "menu helmet slot length changed")
    return bytes(out), records


def touch_up_kit_span(span: bytes, rows: list[dict]) -> tuple[bytes, list[str]]:
    """Apply touch-up rows to a compressed P8 kit texture chunk (helmet02): level 0 takes the painted texels; on each
    smaller level only a texel whose block holds a painted texel moves, by the change of its block's mean (its own
    colour plus new block mean minus old block mean, nearest palette entry), so the chain keeps its own filtering and
    every other texel stays byte for byte. The palette and the span length do not change."""
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from . import nfl2k5_kit_fixes_2026 as kf
    chunk, decoded, textures = kf.native_textures(span, "txtr")
    texture = textures[0]
    planes = kf.read_planes(decoded, chunk, texture)
    palette = kf.read_palette(decoded, chunk, texture)
    rgba = palette[planes[0]].astype(np.uint8)
    original = rgba.astype(np.int64)
    states = []
    changed = np.zeros(planes[0].shape, bool)
    for row in rows:
        new, state = touch_up_rgba(rgba, row)
        states.append(state)
        if new is not None:
            moved = (new != rgba).any(axis=2)
            planes[0][moved] = _exact_indices(new[moved][:, None, :], palette)[:, 0]
            changed |= moved
            rgba = palette[planes[0]].astype(np.uint8)
    if not changed.any():
        return span, states
    level0 = rgba.astype(np.int64)
    weights = np.array([2, 4, 1, 4], np.int64)
    for level in range(1, len(planes)):
        step = 1 << level
        h, w = planes[level].shape
        hs.require(h * step == level0.shape[0] and w * step == level0.shape[1], "unexpected mip chain")
        touched = changed.reshape(h, step, w, step).any(axis=(1, 3))
        for y, x in zip(*np.nonzero(touched)):
            box = (slice(y * step, (y + 1) * step), slice(x * step, (x + 1) * step))
            delta = level0[box].reshape(-1, 4).sum(axis=0) - original[box].reshape(-1, 4).sum(axis=0)
            want = palette[planes[level][y, x]] + (2 * delta + step * step) // (2 * step * step)
            planes[level][y, x] = int(np.argmin((((palette - want) ** 2) * weights).sum(axis=1)))
    edited = kf.write_texture(decoded, chunk, texture, planes, palette=None)
    fixed, _fit = kf.rebuild_fixed_span_filled(span, edited, encoder="auto")
    hs.require(len(fixed) == len(span), "touched-up helmet chunk changed length")
    return fixed, states


def apply_helmet_touchups(image: Path | str) -> dict:
    """The kit side of the Seahawks touch-up (helmet02 of 26H0/26A0/26H4/26A4), in place. It runs after the build's
    last helmet writer (kit_fixes_2026_b81: its after pins are the art the touch-up was painted on)."""
    from tools import nfl_txtr as tx
    from tools.nfl2k5_playbook_position_recode import OuterImage
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0, kits=[])
    kits, plan, attempted = [], [], []
    try:
        entries = {e.name_id: e for e in archive.entries}
        selectors = sorted({k for r in SEAHAWKS_TOUCHUPS if r["kind"] == "kit" for k in r["kits"]})
        for sel in selectors:
            entry = entries.get(hs.name_id(f"{sel}.IFF"))
            if entry is None:
                kits.append(dict(selector=sel, texture="helmet02", state="absent"))
                continue
            raw = archive.read(entry.virtual_offset, entry.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            rows = [r for r in SEAHAWKS_TOUCHUPS if r["kind"] == "kit" and sel in r["kits"]]
            chunk = chunks[12] if len(chunks) > 12 else None
            if chunk is None or chunk.kind != "TXTR":
                kits.append(dict(selector=sel, texture="helmet02", state="other_art"))
                continue
            span = raw[chunk.offset:chunk.end_offset]
            new, states = touch_up_kit_span(span, rows)
            state = ("applied" if "applied" in states and "other_art" not in states else
                     "already" if all(s == "already" for s in states) else "other_art")
            kits.append(dict(selector=sel, texture="helmet02", chunk=12, state=state, regions=states))
            if new != span:
                plan.append((entry.virtual_offset + chunk.offset, span, new, sel))
        try:
            for at, before, after, sel in plan:
                hs.require(archive.read(at, len(before)) == before, f"{sel} helmet02 changed after preflight")
                attempted.append((at, before))
                hs.require(archive.write(at, after) == len(after), f"short write for {sel} helmet02")
                hs.require(archive.read(at, len(after)) == after, f"{sel} helmet02 read-back differs")
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    finally:
        archive_cm.__exit__(None, None, None)
    # a receipt never claims work that was not done (CI fixer 12/10): "applied" only when a kit was written
    kit_states = {k["state"] for k in kits}
    state = ("applied" if plan else "already" if kit_states == {"already"} else
             "absent" if kit_states <= {"absent"} else "other_art")
    return dict(schema=SCHEMA, state=state, written=len(plan), kits=kits)


def clean_slot(code: str, span: bytes) -> tuple[bytes, bool]:
    """Clean one P8 helmet card slot in place. Returns ``(new_span, changed)``."""
    indices, palette, base = hw.read_slot(span)
    rgba = palette[indices].astype(np.uint8)
    if not needs_cleanup(code, rgba):
        return span, False
    cleaned = clean_card_rgba(code, rgba)
    after = hw.requantise(span, cleaned.astype(np.int64), base)
    return after, (after != span)


def apply_to_image(
    image: Path | str,
    *,
    codes: tuple[str, ...] = TEAM_CODES,
    keep_washington: bool = False,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Clean style-0 helmet cards across ``logos.cdf`` and ``logos128.cdf`` in place, then apply the Seahawks logo
    touch-up to its cards (``slots``: one record per touched card region)."""
    from tools.nfl2k5_playbook_position_recode import OuterImage

    active_codes = tuple(c for c in codes if not (keep_washington and c == "29"))
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0)

    written = 0
    checked = 0
    total = len(AGGREGATES) * len(active_codes) * 2
    attempted: list[tuple[int, bytes]] = []
    slots: list[dict] = []
    try:
        plan: list[tuple[int, bytes, bytes, str, str]] = []
        for agg in AGGREGATES:
            for code in active_codes:
                for side in ("h", "a"):
                    member = f"helm_{side}{code}_0"
                    checked += 1
                    if progress is not None and (checked == 1 or checked % 16 == 0 or checked == total):
                        progress(f"Helmet card cleanup ({checked}/{total}): {agg}/{member}", checked, total)
                    try:
                        at, before = hw.locate(archive, agg, member)
                    except (ValueError, KeyError, hs.HistoricStylesError):
                        continue
                    after, _changed = clean_slot(code, before)
                    after, records = touch_up_card(agg, member, after)
                    slots.extend(records)
                    if after != before:
                        plan.append((at, before, after, agg, member))
        # the Seahawks touch-up's other cards (style 4), which the cleanup above does not read
        for agg, member in sorted({(r["aggregate"], r["member"]) for r in SEAHAWKS_TOUCHUPS if r["kind"] == "card"
                                   and not r["member"].endswith("_0") and r["member"][6:8] in active_codes}):
            try:
                at, before = hw.locate(archive, agg, member)
            except (ValueError, KeyError, hs.HistoricStylesError):
                slots.append(dict(slot=f"{agg}/{member}", state="absent"))
                continue
            after, records = touch_up_card(agg, member, before)
            slots.extend(records)
            if after != before:
                plan.append((at, before, after, agg, member))
        try:
            for at, before, after, _agg, _member in plan:
                hs.require(archive.read(at, len(before)) == before, "helmet card changed after preflight")
                attempted.append((at, before))
                hs.require(archive.write(at, after) == len(after), "short helmet card write")
                hs.require(archive.read(at, len(after)) == after, "helmet card read-back differs")
                written += 1
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    finally:
        archive_cm.__exit__(None, None, None)

    return dict(
        schema=SCHEMA,
        state="applied" if written else "unchanged",   # "applied" only when a card was written (CI fixer 12/10)
        written=written,
        checked=checked,
        aggregates=list(AGGREGATES),
        slots=slots,
    )
