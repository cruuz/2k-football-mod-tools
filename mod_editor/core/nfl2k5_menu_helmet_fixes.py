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
from typing import Callable

import numpy as np
from PIL import Image, ImageFilter

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_menu_helmet_w2026 as hw

SCHEMA = "nfl2k5_menu_helmet_fixes/v1"
TEAM_CODES = tuple(f"{i:02d}" for i in range(31)) + ("37",)
AGGREGATES = ("logos", "logos128")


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
    """Clean style-0 helmet cards across ``logos.cdf`` and ``logos128.cdf`` in place."""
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
                    after, changed = clean_slot(code, before)
                    if changed:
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
        state="applied",
        written=written,
        checked=checked,
        aggregates=list(AGGREGATES),
    )
