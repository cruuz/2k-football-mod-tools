#!/usr/bin/env python3
"""b82 numbers: straight texture coordinates for the number decals of the two player bodies.

    number_decals.py LO_BODY.bin HI_BODY.bin LO_BODY.gltf HI_BODY.gltf     prints DECAL_TABLE for mod_editor/core/nfl2k5_number_kerning.py

The inputs are the decoded scenes o3c113 (lo_body) and o3c114 (hi_body) of the game and their glTF exports (nfl2k5_models.export_model). What the game does (hotfix-1230/NUMBERS.md
section 5): on the chest the L and R decals stretch a digit by 8 % and the two digits of a pair nearly touch, M stretches by 2 to 3 %, the
far body leaves twice the gap; on the shoulders the pair's digits are 13 to 16 % too narrow. What this writes instead:
- chest and back, near and far body alike: u = base + x / S, v = 1/64 + (top - y) / S, seen from straight ahead, with one S a side. So a
  digit has its picture's own proportions and a pair its own gap on both sides of both bodies. S and top keep the height and place the numbers have now.
- shoulders: the old coordinates scaled around the pair's middle so that a texture is as wide as high along the cloth (S cm; 7 % smaller
  than now, because the decal of one arm is too short for two wide digits at the old size), and the same for L, M and R at each point of the
  cloth (one_cloth), the seam of L and R exactly on the middle line, so that a digit shown on two of them stands in one place.
- the back's L and R: one point of each moved down the jersey's side (nfl2k5_number_kerning.DECAL_POINTS), so that the patch's edge no longer cuts
  the lowest outer corner of the widest pairs.
The sleeves stay as the game has them: straightened, their slanting patches cut up to a third of a digit (found 2027-01-02).
L's texture stands D widths left of the middle line, R's D right of it, M's on it (nfl2k5_number_kerning.GEOMETRY).
"""
import base64
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

D = 0.3179
CHEST = {"front": (22.87, 49.08), "back": (25.65, 49.93)}        # cm of a texture's width and height, y of the digits' first row (v = 1/64)
SHOULDER = 10.5                                                  # cm of a texture's width and height along the cloth
LOWER = {"shoulder_B": 0.075}                 # textures: these sets are anchored at the digits' top (the scene's range ends above it)
BASE = {"L": 0.5 + D, "M": 0.5, "R": 0.5 - D}


def straight(name, pos, uv, tris):
    """New (u, v) of one decal's vertices. pos cm, uv in texture units (u, v as the game binds them), tris local to the block."""
    from gltf_decals import islands
    out = uv.copy(); cell = name[-1]
    for island in islands(tris):
        t = tris[island]; idx = np.unique(t)
        if "shoulder" not in name:
            side = "front" if pos[idx, 2].mean() > 0 else "back"; s, top = CHEST[side]; x = pos[idx, 0] * (1 if side == "front" else -1)
            out[idx] = np.c_[BASE[cell] + x / s, 1 / 64 + (top - pos[idx, 1]) / s]; continue
        area, su, sv = [], [], []
        for a in t:
            e = np.c_[pos[a[1]] - pos[a[0]], pos[a[2]] - pos[a[0]]]; m = np.c_[uv[a[1]] - uv[a[0]], uv[a[2]] - uv[a[0]]]
            if abs(np.linalg.det(m)) < 1e-9: continue
            j = e @ np.linalg.inv(m); area.append(np.linalg.norm(np.cross(e[:, 0], e[:, 1]))); su.append(np.linalg.norm(j[:, 0])); sv.append(np.linalg.norm(j[:, 1]))
        cm_u, cm_v = np.average(su, weights=area), np.average(sv, weights=area); s = SHOULDER
        u = uv[idx, 0]; middle = {"L": u.max(), "R": u.min(), "M": (u.min() + u.max()) / 2}[cell]
        out[idx] = np.c_[BASE[cell] + (u - middle) * cm_u / s, 0.5 + (uv[idx, 1] - 0.5) * cm_v / s + next((a for n, a in LOWER.items() if n in name), 0)]
    return out


def one_cloth(key, made):
    """The shoulders' L, M and R lie on the same points of the cloth: give each such point one place from the pair's middle (L's or R's;
    on the seam between the two exactly the middle line, at their mean height), so that a digit shown on two of them stands in one place."""
    points = {name: pos for name, _f, _n, _t, pos in BLOCKS[key]}
    for group in {name[:-2] for name in made if "shoulder" in name}:
        cells = {c: (points[f"{group}_{c}"], made[f"{group}_{c}"][1]) for c in "LMR"}; seen = {c: cells[c][1] - (BASE[c], 0) for c in "LR"}
        for c in "LRM":
            pos, new = cells[c]
            for i, p in enumerate(pos):
                there = {o: seen[o][j] for o in "LR" for j in np.flatnonzero(np.linalg.norm(cells[o][0] - p, axis=1) < 0.05)}
                assert there, (group, c, i); u, v = np.mean(list(there.values()), axis=0); new[i] = BASE[c] + (0 if len(there) == 2 else u), v


def table(key, decoded):
    """[[first vertex, count, rows of (old u, old v, new u, new v) as the scene stores them]] of every number decal but the helmet's."""
    from mod_editor.core import nfl2k5_hair_styles as hair
    from mod_editor.core import nfl2k5_models as models
    lay = hair.layout(key, decoded)
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, lay.shape + models.UV_CONSTANT_OFFSET)
    t0, ts = lay.streams[1]
    out = []; made = {}
    for name, first, count, tris, pos in BLOCKS[key]:
        lane = np.ndarray((lay.vertex_count, 2), "<i2", decoded, t0, (ts, 2))[first:first + count].astype(int)
        norm = np.where(lane >= 0, lane / 32767.0, lane / 32768.0); uv = np.c_[(norm[:, 0] * su + ou) * 4, (norm[:, 1] * sv + ov) * 2]
        made[name] = lane, straight(name, pos, uv, tris)
    one_cloth(key, made)
    for name, first, count, tris, pos in BLOCKS[key]:
        lane, new = made[name]; part = np.c_[(new[:, 0] / 4 - ou) / su, (new[:, 1] / 2 - ov) / sv]
        over = (np.abs(part) - 1).max(0) * (4 * su, 2 * sv)             # what the scene's range cuts off, in textures (clear cloth far above a digit)
        assert over.max() < 0.02, (name, over); part = np.clip(part, -1, 1)
        out.append((first, count, np.c_[lane, np.rint(np.where(part >= 0, part * 32767, part * 32768)).astype(int)]))
    return out


def move(key, decoded, rows):
    """The moved points of the back's patches, in cm (the scene's stored points and the glTF's are the same up to a scale and an offset)."""
    from mod_editor.core import nfl2k5_hair_styles as hair
    from mod_editor.core import nfl2k5_number_kerning as nk
    lay = hair.layout(key, decoded); at, step = lay.streams[0]; raw = np.ndarray((lay.vertex_count, 3), "<i2", decoded, at, (step, 2)).astype(float)
    for index, old, new in nk.DECAL_POINTS[key]:
        (first, count, pos), = ((f, n, p) for _name, f, n, _t, p in rows if f <= index < f + n); stored = raw[first:first + count]
        assert tuple(raw[index]) == old[:3], (key, index)
        for axis in range(3):
            slope, offset = np.polyfit(stored[:, axis], pos[:, axis], 1); pos[index - first, axis] = slope * new[axis] + offset


BLOCKS = {}


def main():
    from gltf_decals import load
    parts = []
    for key, scene, gltf in zip(("o3c113", "o3c114"), sys.argv[1:3], sys.argv[3:5]):
        rows = []
        for name, _material, pos, _uv, tris in load(gltf):
            if "helmet" in name or "sleeve" in name: continue
            used = np.unique(tris); first, count = int(used.min()), int(used.max() - used.min() + 1); assert count == len(used), name
            rows.append((name, first, count, tris - first, pos[first:first + count]))
        BLOCKS[key] = rows; move(key, Path(scene).read_bytes(), rows)
        blocks = table(key, Path(scene).read_bytes())
        parts.append(struct.pack("<H", len(blocks)) + b"".join(struct.pack("<2H", f, n) + r.astype("<i2").T.tobytes() for f, n, r in blocks))
    text = base64.b85encode(zlib.compress(b"".join(parts), 9)).decode()
    print("DECAL_TABLE = (\n" + "\n".join(f"    {text[i:i + 108]!r}" for i in range(0, len(text), 108)) + ")")


if __name__ == "__main__":
    main()
