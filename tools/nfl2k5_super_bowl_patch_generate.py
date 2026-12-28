#!/usr/bin/env python3
"""Offline generator of the Super Bowl jersey patches (never runs during a Studio build).

* ``--disc``: geometry.json, four small curved shapes on the jersey of both body models: the logo on the wearer's left
  or right chest, and a second place for the captain's C above a crest (left) or above the logo (right). Every point
  copies the bones of the jersey point under it and moves with the same body shapes as that cloth.
* ``--logos``: logos.png and logos.json, the logos as the disc holds them, 128 x 128 with four sizes: a column per logo,
  the sizes one under the other. ``<NUMERALS>_jersey.png`` is taken where photos show that the worn patch was drawn
  differently from the logo (``<NUMERALS>.png``), and LXXI_ON.png (the mark without numerals) from LXXI on.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_super_bowl_patch as sb  # noqa: E402
from tools.nfl2k5_captain_patch_generate import CLEARANCE, JERSEY_MESHES, patch_shape, unit  # noqa: E402
from tools.nfl2k5_hair_styles_generate import Scene  # noqa: E402
from tools.nfl2k5_helmet_side_numbers_generate import outer_hit  # noqa: E402

GRID = 5
#: name: (cm from the middle, height on the model, width and height).  Read off photos of Super Bowls LVIII and LX: the
#: logo is 1.17 times as wide as the C (6.4 cm), its lower edge well above the number; the C sits above a crest.
PLACES = {
    sb.LOGO_LEFT: (12.4, 55.9, 7.6),
    sb.LOGO_RIGHT: (-12.4, 55.9, 7.6),
    sb.C_LEFT: (11.6, 62.2, 6.4),
    sb.C_RIGHT: (-11.6, 62.8, 6.4),
}


def build_shape(key: str, dec: bytes, name: str) -> dict:
    """A square of GRID x GRID points lying on the cloth: its true size is kept where the shoulder slopes back."""
    sc = Scene(key, dec)
    lanes = sc.lanes
    jerseys = {nm: sc.pos[sc.tris({nm})] for nm in JERSEY_MESHES}
    cloth = sorted({int(v) for t in sc.tris({"UNIF_jersey"}) for v in t if sc.pos[v][2] > 0.0})
    cloth_pos = sc.pos[cloth]
    starts, at = {}, 0
    for si in sorted(sc.streams):
        starts[si] = at
        at += sc.streams[si][1]
    cx, cy, size = PLACES[name]
    middle, _n, _per = outer_hit(np.array([cx, cy, 30.0]), np.array([0.0, 0.0, -1.0]), jerseys)
    around = [outer_hit(np.array([cx + dx, cy + dy, 30.0]), np.array([0.0, 0.0, -1.0]), jerseys)[1]
              for dx in (-size / 3, 0, size / 3) for dy in (-size / 3, 0, size / 3)]
    face = unit(np.mean([unit(n) for n in around], axis=0))
    right = unit(np.array([1.0, 0.0, 0.0]) - face[0] * face)
    up = np.cross(face, right)
    records, points = bytearray(), []
    for j in range(GRID):
        for i in range(GRID):
            fx, fy = i / (GRID - 1), j / (GRID - 1)
            start = middle + size * (fx - 0.5) * right + size * (0.5 - fy) * up + 12.0 * face
            p, n, _per = outer_hit(start, -face, jerseys)
            n = unit(n)
            v = p + CLEARANCE * n
            points.append(v)
            source = cloth[int(np.argmin(np.linalg.norm(cloth_pos - p[None, :], axis=1)))]
            rec = bytearray()
            for si in sorted(sc.streams):
                off, stride = sc.streams[si]
                rec += dec[off + source * stride:off + (source + 1) * stride]
            struct.pack_into("<3h", rec, starts[lanes.position_stream] + lanes.position_offset, *(
                models.encode_normshort(max(-1.0, min(1.0, (float(v[k]) - lanes.offset[k]) / lanes.scale)))
                for k in range(3)))
            struct.pack_into("<I", rec, starts[lanes.normal[0]] + lanes.normal[1], models.encode_normpacked3(*n))
            struct.pack_into("<hh", rec, starts[lanes.texcoord[0]] + lanes.texcoord[1],
                             *models.uv_from_gltf(float(fx), float(fy), lanes.uv_scale, lanes.uv_offset))
            tangent = unit(right - float(right @ n) * n)
            struct.pack_into("<II", rec, starts[max(sc.streams)], models.encode_normpacked3(*tangent),
                             models.encode_normpacked3(*unit(np.cross(n, tangent))))
            records += rec
    strips = [[k for i in range(GRID) for k in (j * GRID + i, (j + 1) * GRID + i)] for j in range(GRID - 1)]
    P = np.array(points)
    for band in strips:
        for k in range(len(band) - 2):
            a, b, c = band[k:k + 3] if k % 2 == 0 else (band[k + 1], band[k], band[k + 2])
            assert np.cross(P[b] - P[a], P[c] - P[a]) @ face > 0, f"{key} {name}: a triangle faces inwards"
    spec = {"vertices": GRID * GRID, "strides": [sc.streams[s][1] for s in sorted(sc.streams)], "strips": strips,
            "records_b64": base64.b64encode(bytes(records)).decode("ascii")}
    spec["shape"] = patch_shape(key, dec, spec)
    spec["box_cm"] = [round(float(x), 2) for x in (*P.min(0), *P.max(0))]
    return spec


def fitted(picture: Image.Image) -> Image.Image:
    """The logo trimmed to what is visible and set in the middle of the square, a clear edge round it."""
    im = picture.convert("RGBA")
    box = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    assert box, "an empty logo"
    im = im.crop(box)
    inner = sb.SIZES[0] - 2 * sb.EDGE
    scale = min(inner / im.width, inner / im.height)
    size = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    premultiplied = Image.fromarray(_premultiply(np.asarray(im, float)).round().astype("uint8"), "RGBA")
    small = np.asarray(premultiplied.resize(size, Image.Resampling.LANCZOS), float)
    out = np.zeros((sb.SIZES[0], sb.SIZES[0], 4))
    x, y = (sb.SIZES[0] - size[0]) // 2, (sb.SIZES[0] - size[1]) // 2
    out[y:y + size[1], x:x + size[0]] = small
    return out


def _premultiply(a):
    a = a.copy()
    a[..., :3] *= a[..., 3:] / 255
    return a


def _straight(a):
    alpha = np.maximum(a[..., 3:], 1)
    rgb = np.where(a[..., 3:] > 0, a[..., :3] * 255 / alpha, 0)
    return np.concatenate([rgb.clip(0, 255), a[..., 3:].clip(0, 255)], 2).round().astype("uint8")


def pack_logo(path: Path) -> Image.Image:
    level, levels = fitted(Image.open(path)), []
    for side in sb.SIZES:
        assert level.shape[0] == side
        levels.append(_straight(level))
        level = (level[::2, ::2] + level[1::2, ::2] + level[::2, 1::2] + level[1::2, 1::2]) / 4
    # one palette for all sizes: 255 colours, entry 0 is clear
    flat = np.concatenate([x.reshape(-1, 4) for x in levels])
    seen = flat[flat[:, 3] > 0]
    side = int(np.ceil(np.sqrt(len(seen))))
    sheet = np.zeros((side * side, 4), "uint8")
    sheet[:len(seen)], sheet[len(seen):] = seen, seen[-1]
    q = Image.fromarray(sheet.reshape(side, side, 4), "RGBA").quantize(255, method=Image.Quantize.FASTOCTREE,
                                                                       kmeans=4, dither=Image.Dither.NONE)
    palette = np.frombuffer(q.palette.getdata()[1], "uint8").reshape(-1, 4)[:255].astype(int)
    index = np.zeros(len(flat), "uint8")
    where = np.flatnonzero(flat[:, 3] > 0)
    for k in range(0, len(where), 2048):
        part = flat[where[k:k + 2048]].astype(int)
        index[where[k:k + 2048]] = 1 + ((part[:, None] - palette[None]) ** 2).sum(2).argmin(1)
    table = np.zeros((256, 4), "uint8")
    table[1:1 + len(palette)] = palette
    table[table[:, 3] >= 232, 3] = 255                   # the shared palette must not make solid parts see-through
    table[table[:, 3] == 0] = 0                          # one clear entry
    column, at, top = Image.new("RGBA", (sb.SIZES[0], sum(sb.SIZES))), 0, 0
    for side in sb.SIZES:
        dots = table[index[at:at + side * side]].reshape(side, side, 4)
        column.paste(Image.fromarray(dots, "RGBA"), (0, top))
        at, top = at + side * side, top + side
    return column


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--disc", type=Path)
    ap.add_argument("--logos", type=Path, help="folder with <NUMERALS>.png and its list.json; the real logos that the "
                    "game can show are taken")
    ap.add_argument("--approved", nargs="*", default=[], metavar="NUMERALS",
                    help="own designs, for Super Bowls whose real logo is not out yet")
    args = ap.parse_args()
    sb.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if args.disc:
        from mod_editor.core import nfl2k5_player_parts as parts
        from tools.nfl2k5_playbook_position_recode import OuterImage
        with OuterImage(args.disc, writable=False) as image:
            e = image.entries[3]
            outer = image.read(e.virtual_offset, e.size)
        doc = {"schema": sb.GEOMETRY_SCHEMA, "scenes": {
            key: {name: build_shape(key, parts.scene(outer, key), name) for name in PLACES} for key in sb.KEYS}}
        sb.GEOMETRY_PATH.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    if args.logos:
        logos, moments = {}, {v & 0x3F for v in sb.MOMENTS.values()}
        for row in json.loads((args.logos / "list.json").read_text(encoding="utf-8"))["rows"]:
            name, real = row["numerals"], row["kind"] == "real"
            n = sb.number(name)
            if (n in moments or n >= sb.FIRST_SEASON) and (real or name in args.approved):
                worn = args.logos / f"{name}_jersey.png"
                path = worn if worn.is_file() else args.logos / f"{name}.png"
                logos[n] = name, {"kind": "real" if real else "own design", "source": row["source"],
                                  **({"drawn": "as worn, from the photos"} if path == worn else {})}, path
        path = args.logos / "LXXI_ON.png"
        if path.is_file():
            logos[sb.NO_NUMERALS] = sb.numerals(sb.NO_NUMERALS), {
                "kind": "real", "source": "the league's Super Bowl mark without numerals, for LXXI and later"}, path
        sheet, rows = Image.new("RGBA", (sb.SIZES[0] * len(logos), sum(sb.SIZES))), {}
        for column, (_n, (name, row, path)) in enumerate(sorted(logos.items())):
            sheet.paste(pack_logo(path), (column * sb.SIZES[0], 0))
            rows[name] = {**row, "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        sheet.save(sb.LOGOS_PICTURE, optimize=True)
        doc = {"schema": sb.LOGOS_SCHEMA, "sizes": list(sb.SIZES),
               "picture_sha256": hashlib.sha256(sheet.tobytes()).hexdigest(), "logos": rows}
        sb.LOGOS_PATH.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print("logos:", ", ".join(doc["logos"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
