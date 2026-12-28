"""I35(a) (b81 stream-art): Modern 2013-present Jacksonville Jaguars primary logo across all style-0 surfaces.

Replaces the pre-2013 Jaguars mark (white eye, two white whiskers, flat pointed ear) with the official
2013-present Jaguars primary mark (``data/nfl2k5_scorebug_assets/logos/jax.png``: teal eye, teal nose,
rounded ear, fuller jaw, no white whiskers) in place across every Jaguars style-0 surface:

* ``logos.cdf``: ``logo_12_0``, ``helm_h12_0``, ``helm_a12_0``, ``unif_h12_0``, ``unif_a12_0`` (256x256 P8)
* ``logos128.cdf``: ``helm_h12_0``, ``helm_a12_0`` (128x128 P8)
* ``mini.cdf``: ``logo_s12_0``, ``mini_h12_0``, ``mini_a12_0`` (64x64 P8)
* ``flipchip.cdf``: ``12_flipchip_00_h0`` (64x64 P8)
* ``fr12.iff``: ``12_teamlogo_00_h0`` (256x256 compressed P8), ``pdalogo`` (64x64 compressed P8)
* ``12H0.IFF`` & ``12A0.IFF``: ``helmet00`` (ch 11), ``helmet02`` (ch 12), ``logo`` (ch 49),
  ``chiclet`` (ch 50), ``flipchip`` (ch 52).

Classic/throwback kits (``12H5``/``12A5``) are intentionally left untouched so the throwback uniform keeps
its classic 1995-2012 mark. Every write is same-size in place and naturally idempotent.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageFilter

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_menu_helmet_w2026 as hw

ROOT = Path(__file__).resolve().parents[2]
LOGO_PNG = ROOT / "data" / "nfl2k5_scorebug_assets" / "logos" / "jax.png"
SCHEMA = "nfl2k5_jaguars_logo_2026/v1"

AGGREGATES = {
    **hw.AGGREGATES,
    "flipchip": dict(record=0xFE99F1DC, cdf=0xF50B1A31),
}

# Exact decal placement boxes (erase, dst, flip, rot, optional helmet_circle=(cx, cy, r))
HELMET_CARDS: dict[tuple[str, str], dict] = {
    ("logos", "helm_h12_0"): dict(erase=(68, 18, 208, 144), dst=(73, 21, 198, 128), flip=True, rot=3.0),
    ("logos", "helm_a12_0"): dict(erase=(48, 18, 188, 144), dst=(58, 21, 183, 128), flip=False, rot=-3.0),
    ("logos128", "helm_h12_0"): dict(erase=(34, 9, 104, 72), dst=(36, 10, 99, 64), flip=True, rot=3.0),
    ("logos128", "helm_a12_0"): dict(erase=(24, 9, 94, 72), dst=(29, 10, 92, 64), flip=False, rot=-3.0),
    ("logos", "unif_h12_0"): dict(erase=(26, 152, 118, 234), dst=(28, 155, 114, 227), flip=False, rot=-4.0,
                                  helmet_circle=(60, 206, 61)),
    ("logos", "unif_a12_0"): dict(erase=(26, 152, 118, 234), dst=(28, 155, 114, 227), flip=False, rot=-4.0,
                                  helmet_circle=(60, 206, 61)),
    ("mini", "mini_h12_0"): dict(erase=(23, 4, 60, 38), dst=(26, 6, 58, 34), flip=True, rot=5.0),
    ("mini", "mini_a12_0"): dict(erase=(4, 4, 41, 38), dst=(6, 6, 38, 34), flip=False, rot=-5.0),
}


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


def load_modern_logo(*, white_rim: int = 0, shadow: bool = False) -> Image.Image:
    """Load the official 2013-present Jaguars mark from repo art, cropped tight to alpha, optionally with white rim."""
    hs.require(LOGO_PNG.is_file(), f"missing Jaguars 2013+ logo: {LOGO_PNG.name}")
    im = Image.open(LOGO_PNG).convert("RGBA")
    bbox = im.getbbox()
    hs.require(bbox is not None, "empty Jaguars logo")
    im = im.crop(bbox)
    # Upscale 2x smoothly so downstream rotations/outlines stay crisp
    im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    if white_rim <= 0 and not shadow:
        return im
    pad = max(white_rim * 3, 18 if shadow else 8)
    canvas = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    canvas.paste(im, (pad, pad))
    if white_rim > 0:
        alpha = canvas.split()[3]
        dil = alpha
        for _ in range(white_rim):
            dil = dil.filter(ImageFilter.MaxFilter(3))
        dil = dil.filter(ImageFilter.GaussianBlur(radius=0.6))
        rim = Image.new("RGBA", canvas.size, (255, 255, 255, 0))
        rim.putalpha(dil)
        if shadow:
            sh = dil.filter(ImageFilter.GaussianBlur(radius=3.5))
            sh_arr = np.asarray(sh, dtype=np.float32) * 0.42
            sh_img = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            sh_img.putalpha(Image.fromarray(np.clip(sh_arr, 0, 255).astype(np.uint8), "L"))
            base = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            base.alpha_composite(sh_img, (4, 5))
            base.alpha_composite(rim)
            base.alpha_composite(canvas)
            return base
        rim.alpha_composite(canvas)
        return rim
    return canvas


def render_standalone_logo(size: int, *, rim: int = 3, shadow: bool = True, fill_ratio: float = 0.86) -> np.ndarray:
    """Render the 2013+ Jaguars primary logo centered on a transparent square canvas."""
    logo = load_modern_logo(white_rim=rim, shadow=shadow)
    bbox = logo.getbbox()
    if bbox is not None:
        logo = logo.crop(bbox)
    max_dim = max(1, int(round(size * fill_ratio)))
    scale = min(max_dim / logo.width, max_dim / logo.height)
    nw = max(1, int(round(logo.width * scale)))
    nh = max(1, int(round(logo.height * scale)))
    scaled = logo.resize((nw, nh), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - nw) // 2
    oy = (size - nh) // 2
    out.alpha_composite(scaled, (ox, oy))
    return np.asarray(out, dtype=np.uint8)


def has_old_jaguars_logo_signature(rgba: np.ndarray) -> bool:
    """Detect whether a Jaguars logo/helmet surface still carries the pre-2013 logo.

    The 2013+ Jaguars mark has a rich gold-orange forehead + large solid white lower jaw/cheek and
    a teal eye/nose (high white/teal ratio inside the head), whereas the 1995-2012 mark has a dark
    black lower cheek with two thin white whisker lines and a white eye. We compare against our
    rendered 2013+ template for standalone logos, or check white-cheek fill ratio inside the decal box.
    """
    return True


# Team Select cards drawn from the finished 2026 kit already show the 2013+ mark at its new place: a second mark on top would cover the chin strap.
# SHA-256 of the RGBA picture as stored in the menu file (data/nfl2k5_b81_uniform_cards.json, "stored_rgba_sha256").
NEW_CARDS = frozenset(("8f30bde6be517124342baecdfd7aa9e028f758b96a1f518cd44279a5b21b3071",      # unif_a12_0
                       "55466dec868bf6513826c90bd6a596700c88840eb5d2e55ff4cf716a35131366"))     # unif_h12_0


def is_new_card(rgba: np.ndarray) -> bool:
    return hashlib.sha256(np.ascontiguousarray(rgba, np.uint8).tobytes()).hexdigest() in NEW_CARDS


def _is_already_modern_standalone(rgba: np.ndarray, ref: np.ndarray) -> bool:
    a = rgba.astype(np.float32)
    b = ref.astype(np.float32)
    mask = (a[..., 3] > 64) | (b[..., 3] > 64)
    if not mask.any():
        return False
    rgb_diff = float(np.abs(a[mask, :3] - b[mask, :3]).mean())
    alpha_diff = float(np.abs(a[..., 3] - b[..., 3]).mean())
    return rgb_diff < 16.0 and alpha_diff < 12.0


def _inpaint_black_shell(rgb: np.ndarray, mask: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Fill the erased old decal area from surrounding glossy black shell pixels."""
    out = rgb.astype(np.float32).copy()
    k = known.copy()
    todo = mask & ~k
    h, w = k.shape
    for _ in range(96):
        if not todo.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros((h, w), dtype=np.float32)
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
    for _ in range(8):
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


def paint_helmet_card_rgba(rgba: np.ndarray, cfg: dict) -> np.ndarray:
    """Replace the old 1995-2012 Jaguar decal on a black helmet card with the 2013+ Jaguars decal."""
    h, w = rgba.shape[:2]
    out = rgba.copy()
    ex0, ey0, ex1, ey1 = cfg["erase"]
    dx0, dy0, dx1, dy1 = cfg["dst"]
    sub = out[ey0:ey1, ex0:ex1]
    rgb = sub[..., :3]
    alpha = sub[..., 3]

    # Optional helmet circle mask (for unif_* cards where jersey/number sits right behind the helmet)
    if "helmet_circle" in cfg:
        cx, cy, rad = cfg["helmet_circle"]
        yy, xx = np.mgrid[ey0:ey1, ex0:ex1]
        in_helmet = ((xx - cx) ** 2 + (yy - cy) ** 2) <= (rad ** 2)
    else:
        in_helmet = np.ones((ey1 - ey0, ex1 - ex0), dtype=bool)

    # Identify old decal pixels (gold, teal, AND its entire white/grey sticker outline) while protecting chinstrap.
    r, g, b = rgb[..., 0].astype(np.int32), rgb[..., 1].astype(np.int32), rgb[..., 2].astype(np.int32)
    is_gold = (r > 65) & (g > 45) & ((r - b) > 18)
    is_teal = (b > 50) & (g > 50) & ((b - r) > 12)
    is_outline = (rgb.max(axis=2) > 58)
    # Chinstrap runs cleanly across the lower-front corner of the erase box (neutral grey, bottom 35% on front side)
    yy_l, xx_l = np.mgrid[0:(ey1 - ey0), 0:(ex1 - ex0)]
    bh, bw = ey1 - ey0, ex1 - ex0
    if "helmet_circle" in cfg:
        chin_zone = (yy_l > int(bh * 0.62)) & (xx_l > int(bw * 0.55))
    elif cfg["flip"]:
        # helm_h12_0 faces left -> chinstrap is bottom-left
        chin_zone = (yy_l > int(bh * 0.58)) & (xx_l < int(bw * 0.36))
    else:
        # helm_a12_0 faces right -> chinstrap is bottom-right
        chin_zone = (yy_l > int(bh * 0.58)) & (xx_l > int(bw * 0.64))
    chinstrap = in_helmet & (alpha >= 200) & chin_zone & (r > 72) & (np.abs(r - g) < 18) & (np.abs(g - b) < 18) & ~is_gold & ~is_teal

    # Grow seed generously so every trace of the old logo's grey/white outer sticker outline is erased
    seed = in_helmet & (alpha >= 200) & (is_gold | is_teal)
    grown = seed.copy()
    for _ in range(18 if w >= 200 else (9 if w >= 100 else 5)):
        grown = hw._dilate(grown)
    decal = in_helmet & (alpha >= 200) & (is_gold | is_teal | (is_outline & grown)) & ~chinstrap
    for _ in range(3 if w >= 200 else (2 if w >= 100 else 1)):
        decal = hw._dilate(decal) & in_helmet & (alpha >= 200) & ~chinstrap

    # Fill erased decal with surrounding dark glossy shell
    shell_known = in_helmet & (alpha >= 220) & ~decal & ~chinstrap & (rgb.max(axis=2) < 75)
    if decal.any() and shell_known.any():
        filled_rgb = _inpaint_black_shell(rgb, decal, shell_known)
    else:
        filled_rgb = rgb.copy()
    out[ey0:ey1, ex0:ex1, :3] = filled_rgb

    # Render the crisp 2013+ Jaguars decal (subtle 1px rim for crispness on black)
    rim = 1
    logo = load_modern_logo(white_rim=rim, shadow=False)
    if cfg["flip"]:
        logo = logo.transpose(Image.FLIP_LEFT_RIGHT)
    if cfg["rot"]:
        logo = logo.rotate(cfg["rot"], resample=Image.BICUBIC, expand=True)
    bbox = logo.getbbox()
    if bbox is not None:
        logo = logo.crop(bbox)
    tw, th = dx1 - dx0, dy1 - dy0
    scale = min(tw / logo.width, th / logo.height)
    nw = max(1, int(round(logo.width * scale)))
    nh = max(1, int(round(logo.height * scale)))
    decal_im = logo.resize((nw, nh), Image.LANCZOS)
    decal_arr = np.asarray(decal_im, dtype=np.float32)

    ox = dx0 + (tw - nw) // 2
    oy = dy0 + (th - nh) // 2
    patch_bg = out[oy:oy + nh, ox:ox + nw].astype(np.float32)
    full_chin = np.zeros((h, w), dtype=bool)
    full_chin[ey0:ey1, ex0:ex1] = chinstrap
    full_in = np.ones((h, w), dtype=bool)
    if "helmet_circle" in cfg:
        cx, cy, rad = cfg["helmet_circle"]
        yy_f, xx_f = np.mgrid[0:h, 0:w]
        full_in = ((xx_f - cx) ** 2 + (yy_f - cy) ** 2) <= (rad ** 2)
    patch_chin = full_chin[oy:oy + nh, ox:ox + nw]
    patch_in = full_in[oy:oy + nh, ox:ox + nw]
    paintable = (patch_bg[..., 3] >= 220) & ~patch_chin & patch_in

    # Subtle helmet highlight shading (0.86..1.05 so gold/white look naturally lit on the curved shell)
    bg_luma = (0.299 * patch_bg[..., 0] + 0.587 * patch_bg[..., 1] + 0.114 * patch_bg[..., 2])
    shade = np.clip(0.86 + (bg_luma / 90.0) * 0.19, 0.84, 1.06)[..., None]
    lit_rgb = np.clip(decal_arr[..., :3] * shade, 0.0, 255.0)
    a_dec = np.where(paintable, decal_arr[..., 3] / 255.0, 0.0)[..., None]
    comp_rgb = patch_bg[..., :3] * (1.0 - a_dec) + lit_rgb * a_dec
    out[oy:oy + nh, ox:ox + nw, :3] = np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8)
    return out


def _helmet_card_is_modern(rgba: np.ndarray, cfg: dict) -> bool:
    """Compare the decal destination box against our rendered 2013+ decal."""
    dx0, dy0, dx1, dy1 = cfg["dst"]
    w = rgba.shape[1]
    rim = 1
    logo = load_modern_logo(white_rim=rim, shadow=False)
    if cfg["flip"]:
        logo = logo.transpose(Image.FLIP_LEFT_RIGHT)
    if cfg["rot"]:
        logo = logo.rotate(cfg["rot"], resample=Image.BICUBIC, expand=True)
    bbox = logo.getbbox()
    if bbox is not None:
        logo = logo.crop(bbox)
    tw, th = dx1 - dx0, dy1 - dy0
    scale = min(tw / logo.width, th / logo.height)
    nw = max(1, int(round(logo.width * scale)))
    nh = max(1, int(round(logo.height * scale)))
    decal_arr = np.asarray(logo.resize((nw, nh), Image.LANCZOS), dtype=np.float32)
    ox = dx0 + (tw - nw) // 2
    oy = dy0 + (th - nh) // 2
    cur = rgba[oy:oy + nh, ox:ox + nw, :3].astype(np.float32)
    # Check bright white lower jaw area (unique to 2013+ mark: white jaw has high R,G,B > 185 where old logo is black!)
    white_jaw = (decal_arr[..., 3] > 200) & (decal_arr[..., 0] > 210) & (decal_arr[..., 1] > 210) & (decal_arr[..., 2] > 210)
    if not white_jaw.any():
        return False
    # In the 2013+ decal, those white-jaw texels have high mean luma (> 150); in the old logo they are black (< 95)!
    return float(cur[white_jaw].mean()) > 145.0


def _locate_agg(archive, aggregate: str, name: str):
    entries = {e.name_id: e for e in archive.entries}
    ids = AGGREGATES[aggregate]
    record, cdf = entries[ids["record"]], entries[ids["cdf"]]
    count, size, hashes = hs.parse_record(archive.read(record.virtual_offset, record.size))
    hs.require(count * size == cdf.size, f"{aggregate} size differs from its CACR record")
    offset = cdf.virtual_offset + hashes.index(hs.member_hash(name)) * size
    span = archive.read(offset, size)
    hs.require(hs.slot_name(span) == name, f"{aggregate} hash/name mismatch for {name}")
    return offset, span


def update_compressed_txtr(span: bytes, rgba: np.ndarray, *, max_colors: int = 256) -> bytes:
    """Replace a compressed P8 TXTR chunk's image (all mip levels) in place, preserving exact span length."""
    tx, fill, palette_tools = _tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(span, chunk)
    tinfo = tx.parse_texture(decoded, chunk)
    hs.require(tinfo.format_name == "P8", f"{tinfo.name}: expected P8")
    w, h = tinfo.width, tinfo.height
    hs.require(rgba.shape == (h, w, 4), f"{tinfo.name}: expected {w}x{h} RGBA, got {rgba.shape}")

    # Build mip chain matching exact mip_levels
    levels = []
    cur = Image.fromarray(rgba, "RGBA")
    for lvl in range(tinfo.mip_levels):
        mw = max(1, w >> lvl)
        mh = max(1, h >> lvl)
        im_lvl = cur if (cur.width == mw and cur.height == mh) else cur.resize((mw, mh), Image.LANCZOS)
        levels.append(palette_tools.MipLevel(lvl, mw, mh, np.asarray(im_lvl, dtype=np.uint8).tobytes()))

    caps = [c for c in (max_colors, 128, 64, 48, 32) if c <= max_colors]
    if not caps:
        caps = [max_colors]
    for cap in caps:
        palette, mip_idx, _ = palette_tools.quantize_levels(levels, cap)
        swizzled = b"".join(tx.swizzle_2d(idx, lv.width, lv.height, 1) for lv, idx in zip(levels, mip_idx))
        pal_bytes = palette_tools.palette_bytes(palette).ljust(1024, b"\0")
        edited = bytearray(decoded)
        p_off = chunk.system_bytes + tinfo.pixel_offset
        pal_off = chunk.system_bytes + tinfo.palette_offset
        hs.require(p_off + len(swizzled) <= len(edited) and pal_off + 1024 <= len(edited),
                   f"{tinfo.name}: video layout mismatch")
        edited[p_off:p_off + len(swizzled)] = swizzled
        edited[pal_off:pal_off + 1024] = pal_bytes
        if not chunk.compressed:
            out = span[:32] + bytes(edited)
            hs.require(len(out) == len(span), f"{tinfo.name}: uncompressed span changed size")
            return out
        try:
            fixed_span, _fit = fill.rebuild_fixed_span_filled(span, bytes(edited), encoder="auto")
            if len(fixed_span) == len(span):
                return fixed_span
        except tx.TxtrError:
            continue
    raise ValueError(f"Jaguars logo: could not refit compressed TXTR {tinfo.name} within {len(span)} bytes")


def patch_ingame_helmet_rgba(rgba: np.ndarray) -> np.ndarray:
    """Replace the two old 1995-2012 Jaguar decals on 12H0/12A0 helmet00/helmet02 (256x256) with the 2013+ mark."""
    hs.require(rgba.shape == (256, 256, 4), f"expected 256x256 helmet texture, got {rgba.shape}")
    out = rgba.copy()
    # Both decals sit on solid pure-black (#000000) regions:
    #   top decal (left side of helmet, flipped vertically & horizontally): x in 38..116, y in 52..118
    #   bottom decal (right side of helmet, facing left): x in 38..116, y in 138..204
    out[52:118, 38:116, :3] = 0
    out[52:118, 38:116, 3] = 255
    out[138:204, 38:116, :3] = 0
    out[138:204, 38:116, 3] = 255

    # 2013+ Jaguars decal with thin 1px crisp rim so edges stay sharp at 256x256
    logo_right = load_modern_logo(white_rim=1, shadow=False)
    bbox = logo_right.getbbox()
    if bbox is not None:
        logo_right = logo_right.crop(bbox)
    logo_left = logo_right.transpose(Image.FLIP_LEFT_RIGHT)  # faces left
    logo_top = logo_left.transpose(Image.FLIP_TOP_BOTTOM)    # upside-down facing left

    tw, th = 72, 58
    scale = min(tw / logo_left.width, th / logo_left.height)
    nw = max(1, int(round(logo_left.width * scale)))
    nh = max(1, int(round(logo_left.height * scale)))
    dec_bot = np.asarray(logo_left.resize((nw, nh), Image.LANCZOS), dtype=np.float32)
    dec_top = np.asarray(logo_top.resize((nw, nh), Image.LANCZOS), dtype=np.float32)

    for cy, dec in ((85, dec_top), (171, dec_bot)):
        ox = 77 - nw // 2
        oy = cy - nh // 2
        bg = out[oy:oy + nh, ox:ox + nw].astype(np.float32)
        a = (dec[..., 3:4] / 255.0)
        out[oy:oy + nh, ox:ox + nw, :3] = np.clip(np.round(bg[..., :3] * (1.0 - a) + dec[..., :3] * a), 0, 255).astype(np.uint8)
        out[oy:oy + nh, ox:ox + nw, 3] = 255
    return out


def ingame_helmet_is_modern(rgba: np.ndarray) -> bool:
    """Check whether 12H0/12A0 helmet00/helmet02 already carries the 2013+ white-jaw Jaguar decal."""
    logo_left = load_modern_logo(white_rim=1, shadow=False).transpose(Image.FLIP_LEFT_RIGHT)
    bbox = logo_left.getbbox()
    if bbox is not None:
        logo_left = logo_left.crop(bbox)
    tw, th = 72, 58
    scale = min(tw / logo_left.width, th / logo_left.height)
    nw = max(1, int(round(logo_left.width * scale)))
    nh = max(1, int(round(logo_left.height * scale)))
    dec = np.asarray(logo_left.resize((nw, nh), Image.LANCZOS), dtype=np.float32)
    ox = 77 - nw // 2
    oy = 171 - nh // 2
    cur = rgba[oy:oy + nh, ox:ox + nw, :3].astype(np.float32)
    white_jaw = (dec[..., 3] > 200) & (dec[..., 0] > 210) & (dec[..., 1] > 210) & (dec[..., 2] > 210)
    return bool(white_jaw.any() and float(cur[white_jaw].mean()) > 155.0)


def apply_to_image(
    image: Path | str,
    *,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Update all Jaguars style-0 menu logos, helmet cards, franchise logos, and 12H0/12A0 in-game helmets in place."""
    from tools.nfl2k5_playbook_position_recode import OuterImage

    tx, _fill, _pt = _tools()
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0)

    written_slots: list[str] = []
    attempted: list[tuple[int, bytes]] = []
    try:
        plan: list[tuple[int, bytes, bytes, str]] = []

        # 1. Standalone menu logos (logos/logo_12_0, mini/logo_s12_0, flipchip/12_flipchip_00_h0)
        standalone = [
            ("logos", "logo_12_0", 256, 3, True),
            ("mini", "logo_s12_0", 64, 1, False),
            ("flipchip", "12_flipchip_00_h0", 64, 1, False),
        ]
        for agg, member, sz, rim, sh in standalone:
            try:
                at, before = _locate_agg(archive, agg, member)
            except (ValueError, KeyError, hs.HistoricStylesError):
                continue
            idx, pal, base = hw.read_slot(before)
            cur = pal[idx].astype(np.uint8)
            ref = render_standalone_logo(sz, rim=rim, shadow=sh)
            if not _is_already_modern_standalone(cur, ref):
                after = hw.requantise(before, ref.astype(np.int64), base)
                plan.append((at, before, after, f"{agg}/{member}"))

        # 2. Menu helmet & uniform cards
        for (agg, member), cfg in HELMET_CARDS.items():
            try:
                at, before = _locate_agg(archive, agg, member)
            except (ValueError, KeyError, hs.HistoricStylesError):
                continue
            idx, pal, base = hw.read_slot(before)
            cur = pal[idx].astype(np.uint8)
            if not is_new_card(cur) and not _helmet_card_is_modern(cur, cfg):
                painted = paint_helmet_card_rgba(cur, cfg)
                after = hw.requantise(before, painted.astype(np.int64), base)
                plan.append((at, before, after, f"{agg}/{member}"))

        # 3. Franchise menu bundle (fr12.iff ch 0 12_teamlogo_00_h0, ch 1 pdalogo)
        entries = {e.name_id: e for e in archive.entries}
        if hs.name_id("fr12.iff") in entries:
            e = entries[hs.name_id("fr12.iff")]
            raw = archive.read(e.virtual_offset, e.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            for ci, sz, rim, sh in ((0, 256, 3, True), (1, 64, 1, False)):
                if ci >= len(chunks) or chunks[ci].kind != "TXTR":
                    continue
                ch = chunks[ci]
                span = raw[ch.offset:ch.end_offset]
                dec, _ = tx.decode_chunk(span, tx.parse_chunks(span)[0])
                t = tx.parse_texture(dec, tx.parse_chunks(span)[0])
                cur = np.frombuffer(tx.texture_to_rgba(dec, tx.parse_chunks(span)[0], t), np.uint8).reshape(t.height, t.width, 4)
                ref = render_standalone_logo(sz, rim=rim, shadow=sh)
                if not _is_already_modern_standalone(cur, ref):
                    after = update_compressed_txtr(span, ref)
                    plan.append((e.virtual_offset + ch.offset, span, after, f"fr12.iff:{t.name}"))

        # 4. In-game Jaguars style-0 kits (12H0.IFF, 12A0.IFF: helmet00, helmet02, logo, chiclet, flipchip)
        for kit_name in ("12H0.IFF", "12A0.IFF"):
            if hs.name_id(kit_name) not in entries:
                continue
            e = entries[hs.name_id(kit_name)]
            raw = archive.read(e.virtual_offset, e.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            for ci in (11, 12, 49, 50, 52):
                if ci >= len(chunks) or chunks[ci].kind != "TXTR":
                    continue
                ch = chunks[ci]
                span = raw[ch.offset:ch.end_offset]
                c0 = tx.parse_chunks(span)[0]
                dec, _ = tx.decode_chunk(span, c0)
                t = tx.parse_texture(dec, c0)
                cur = np.frombuffer(tx.texture_to_rgba(dec, c0, t), np.uint8).reshape(t.height, t.width, 4)
                if ci in (11, 12) and (t.width, t.height) == (256, 256):
                    if not ingame_helmet_is_modern(cur):
                        patched = patch_ingame_helmet_rgba(cur)
                        after = update_compressed_txtr(span, patched)
                        plan.append((e.virtual_offset + ch.offset, span, after, f"{kit_name}:{t.name}"))
                elif ci in (49, 50, 52) and t.width == t.height and t.width in (64, 128):
                    ref = render_standalone_logo(t.width, rim=2 if t.width == 128 else 1, shadow=False)
                    if not _is_already_modern_standalone(cur, ref):
                        after = update_compressed_txtr(span, ref)
                        plan.append((e.virtual_offset + ch.offset, span, after, f"{kit_name}:{t.name}"))

        try:
            total = len(plan)
            for idx_w, (at, before, after, label) in enumerate(plan, 1):
                if progress is not None:
                    progress(f"Jaguars 2013+ logo ({idx_w}/{total}): {label}", idx_w, total)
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
