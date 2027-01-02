#!/usr/bin/env python3
"""b82 numbers: an exact flat preview of a jersey number as the game binds and maps it (no lighting, no cloth folds).

    number_preview.py BODY.gltf DIGITS OUT.png NUMBER [NUMBER ...] --kit 28A0 [--side front|back] [--before XBE [--before-digits DIR]]
                      [--after] [--gap G --gap-one G1] [--cloth RRGGBB] [--scale PX_PER_CM]

The selector / binder of an executable (--before XBE: the routine at 0x8E8D0 of that default.xbe, e.g. the released
v0.10.1) or the centre routine (--after) is run in Unicorn against the kit's digit records (what that disc's kit carries
behind each record: --before reads DIGITS/<kit>/fields.json if there is one, else zeros; --after packs the kit's own
pictures with nfl2k5_number_kerning.record_fields). The cells it shows (texture, U / V scale and offset) are then drawn
through the body's own NUMBER_L / M / R decals (hi_body, front or back island), orthographic, every pixel's texture
coordinate interpolated from the decal's vertices exactly as the vertex shader does (u' = u * scale + offset), bilinear,
clamp to edge (the number materials' address mode). A thin mark at the top and bottom shows the body's centre line.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).resolve().parent)]
from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from gltf_decals import load, islands  # noqa: E402

TEXTURE_BASE, SCENE, MATS, STACK, RET = 0x700000, 0x200000, 0x210000, 0x300000, 0x0FFFF0
L_IDX, M_IDX, R_IDX, N_MATS = 2, 3, 4, 8


def texture_va(digit):
    return TEXTURE_BASE + digit * 0x80


def bind(block, number, fields, family=0xC, slot=0):
    """{cell: (digit or None, u scale, v scale, u offset, v offset, shown)} after the routine ``block`` bound ``number``."""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(0x8E000, 0x2000)
    mu.mem_write(nk.BLOCK_VA, block)
    mu.mem_map(0xA86000, 0x1000)
    mu.mem_map(TEXTURE_BASE, 0x1000)
    fam = family - 0xC
    for digit in range(10):
        mu.mem_write(nk.TEXTURES + 4 * (3 * (fam * 10 + digit) + slot), struct.pack("<I", texture_va(digit)))
        mu.mem_write(texture_va(digit) + 0x18, struct.pack("<I", 0x1FFFF) + fields.get(digit, bytes(nk.FIELDS_END - 0x1C)))
    mu.mem_write(nk.MATS_L, bytes([L_IDX, M_IDX, R_IDX]))
    mu.mem_map(SCENE, 0x1000)
    mu.mem_write(SCENE + 0x1C, struct.pack("<II", N_MATS, MATS))
    mu.mem_map(MATS, 0x1000)
    for i in range(N_MATS):
        mu.mem_write(MATS + i * 0x80 + 8, struct.pack("<I", 1))                 # hidden, as the model files hold them
        mu.mem_write(MATS + i * 0x80 + 0x20, struct.pack("<4f", 4, 2, 0, 0))
    mu.mem_map(STACK - 0x10000, 0x20000)
    mu.mem_map(0x0FF000, 0x1000)
    sp = STACK - 0x100
    mu.mem_write(sp, struct.pack("<IIIII", RET, SCENE, 0, 0, slot))
    mu.reg_write(UC_X86_REG_ESP, sp)
    mu.reg_write(UC_X86_REG_EAX, number)
    mu.reg_write(UC_X86_REG_ECX, 0)
    mu.reg_write(UC_X86_REG_EDX, family)
    mu.emu_start(nk.SELECTOR_VA, RET, count=2000)
    cells = {}
    for name, index in (("L", L_IDX), ("M", M_IDX), ("R", R_IDX)):
        raw = bytes(mu.mem_read(MATS + index * 0x80, 0x80))
        su, sv, ou, ov = struct.unpack_from("<4f", raw, 0x20)
        tex = struct.unpack_from("<I", raw, 0x30)[0]
        shown = not (struct.unpack_from("<I", raw, 8)[0] & 1)
        cells[name] = ((tex - TEXTURE_BASE) // 0x80 if tex else None, su, sv, ou, ov, shown)
    return cells


def decals(gltf, side):
    """{cell: (positions (n,3), texture uv (n,2) with u = 4 u, v = 2 v, triangles)} of the front (z > 0) or back island."""
    out = {}
    for name, _mi, pos, uv, tris in load(gltf):
        if name not in ("NUMBER_L", "NUMBER_M", "NUMBER_R"):
            continue
        for isl in islands(tris):
            T = tris[isl]
            z = pos[np.unique(T), 2].mean()
            if (z > 0) == (side == "front"):
                out[name[-1]] = (pos, np.column_stack([uv[:, 0] * 4, uv[:, 1] * 2]), T)
    return out


def sample(tex, u, v):
    """Bilinear, clamp to edge; tex float RGBA (h, w, 4) straight alpha; u, v arrays in texture units."""
    h, w = tex.shape[:2]
    x = np.clip(u * w - 0.5, 0, w - 1); y = np.clip(v * h - 0.5, 0, h - 1)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    x1 = np.minimum(x0 + 1, w - 1); y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    pm = tex.copy(); pm[..., :3] *= pm[..., 3:4]                              # premultiplied filtering
    c = (pm[y0, x0] * (1 - fx) * (1 - fy) + pm[y0, x1] * fx * (1 - fy) + pm[y1, x0] * (1 - fx) * fy + pm[y1, x1] * fx * fy)
    return c


def render(gltf, side, pictures, cells, cloth, scale=12.0, box=(-22.0, 22.0, 18.0, 53.0)):
    x0, x1, y0, y1 = box
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = np.ones((H, W, 3)) * (np.array(cloth) / 255.0)
    geo = decals(gltf, side)
    for cell in ("L", "M", "R"):                                             # the game draws them in this material order
        digit, su, sv, ou, ov, shown = cells[cell]
        if not shown or digit is None or cell not in geo:
            continue
        tex = pictures[digit].astype(np.float64) / 255.0
        pos, tuv, T = geo[cell]
        for t in T:
            P = pos[t]; Q = tuv[t]
            px = (P[:, 0] if side == "front" else -P[:, 0]) - x0
            py = y1 - P[:, 1]
            px, py = px * scale, py * scale
            lo_x, hi_x = int(max(0, np.floor(px.min()))), int(min(W - 1, np.ceil(px.max())))
            lo_y, hi_y = int(max(0, np.floor(py.min()))), int(min(H - 1, np.ceil(py.max())))
            if hi_x < lo_x or hi_y < lo_y:
                continue
            gx, gy = np.meshgrid(np.arange(lo_x, hi_x + 1) + 0.5, np.arange(lo_y, hi_y + 1) + 0.5)
            d = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2])
            if abs(d) < 1e-12:
                continue
            a = ((py[1] - py[2]) * (gx - px[2]) + (px[2] - px[1]) * (gy - py[2])) / d
            b = ((py[2] - py[0]) * (gx - px[2]) + (px[0] - px[2]) * (gy - py[2])) / d
            c = 1 - a - b
            inside = (a >= -1e-9) & (b >= -1e-9) & (c >= -1e-9)
            if not inside.any():
                continue
            u4 = a * Q[0, 0] + b * Q[1, 0] + c * Q[2, 0]; v2 = a * Q[0, 1] + b * Q[1, 1] + c * Q[2, 1]
            u = u4 * (su / 4) + ou; v = v2 * (sv / 2) + ov
            col = sample(tex, u, v)
            alpha = col[..., 3:4]
            region = img[lo_y:hi_y + 1, lo_x:hi_x + 1]
            blended = col[..., :3] + region * (1 - alpha)
            region[inside] = blended[inside]
    out = Image.fromarray(np.clip(img * 255 + 0.5, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(out)
    cx = int((0 - x0) * scale)
    for ya, yb in ((0, int(2.0 * scale)), (H - int(2.0 * scale), H)):
        draw.line([(cx, ya), (cx, yb)], fill=(235, 60, 60), width=2)
    return out


def measure_ink(image, cloth):
    """Columns of the rendered number (pixels away from the cloth colour): (left, right) in pixels."""
    a = np.asarray(image).astype(int)
    d = np.abs(a - np.array(cloth)).sum(-1) > 60
    d[:int(2.5 * 12)] = False; d[-int(2.5 * 12):] = False
    cols = np.nonzero(d.any(0))[0]
    return (int(cols.min()), int(cols.max()) + 1) if len(cols) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gltf"); ap.add_argument("digits"); ap.add_argument("out"); ap.add_argument("numbers", nargs="+", type=int)
    ap.add_argument("--kit", required=True); ap.add_argument("--side", default="back")
    ap.add_argument("--before"); ap.add_argument("--after", action="store_true")
    ap.add_argument("--before-digits", help="the pictures the --before disc holds (default: DIGITS)")
    ap.add_argument("--gap", type=float); ap.add_argument("--gap-one", type=float)
    ap.add_argument("--cloth", default="ffffff"); ap.add_argument("--scale", type=float, default=12.0)
    a = ap.parse_args()
    folder = Path(a.digits) / a.kit; old_folder = Path(a.before_digits or a.digits) / a.kit
    load = lambda f: {d: np.asarray(Image.open(f / f"digit_jersey_{d}.png").convert("RGBA")) for d in range(10)}
    pictures, old_pictures = load(folder), load(old_folder)
    cloth = tuple(int(a.cloth[i:i + 2], 16) for i in (0, 2, 4))
    rows = []
    if a.before:
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        block = XbeImage(Path(a.before).read_bytes()).read(nk.BLOCK_VA, nk.BLOCK_SIZE)
        saved = old_folder / "fields.json"
        fields = {int(k): bytes.fromhex(v) for k, v in json.loads(saved.read_text()).items()} if saved.is_file() else {}
        rows.append(("before", block, fields, old_pictures))
    if a.after:
        fields = nk.record_fields(pictures, "jersey", a.gap, a.gap_one)
        rows.append(("after", nk.CENTRE_BLOCK, fields, pictures))
    report = {}
    for number in a.numbers:
        tiles = []
        for label, block, fields, pics in rows:
            cells = bind(block, number, fields)
            tile = render(a.gltf, a.side, pics, cells, cloth, a.scale)
            box = measure_ink(tile, cloth)
            centre = (tile.width / 2)
            report.setdefault(str(number), {})[label] = dict(cells={k: v[0] for k, v in cells.items() if v[5]},
                                                             ink_px=box, off_centre_cm=None if box is None else round(((box[0] + box[1]) / 2 - centre) / a.scale, 2))
            tiles.append(tile)
        w, h = tiles[0].size
        sheet = Image.new("RGB", (w * len(tiles) + 12 * (len(tiles) - 1), h + 26), (40, 40, 40))
        draw = ImageDraw.Draw(sheet)
        names = {"before": "BEFORE: v0.10.1", "after": "AFTER: centred"}
        for i, (t, row) in enumerate(zip(tiles, rows)):
            sheet.paste(t, (i * (w + 12), 26))
            draw.text((i * (w + 12) + 6, 6), f"{names[row[0]]}   {a.kit} {a.side} No. {number}", fill=(235, 235, 235))
        out = Path(a.out)
        name = out.with_name(out.stem + f"_{number:02d}" + out.suffix) if len(a.numbers) > 1 else out
        sheet.save(name)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
