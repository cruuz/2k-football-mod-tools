"""Author ``data/nfl2k5_hair_styles/pieces.json`` and the pictures ``art/piece_*.png`` beside it from bench meshes (tools/hair_bench).

usage: nfl2k5_hair_pieces_generate.py OUTER3.bin MESHES.npz[,MORE.npz] ART_DIR OUT.json
MESHES holds NAME_0 positions, NAME_1 triangles, NAME_2 normals, NAME_3 uv for lawrence/kittle/longlocs _off, _on and _far:
ribbon cards, every card ``rows`` pairs of vertices in order. Outer 3 is read only for the scenes' skin tables."""
from __future__ import annotations

import base64
import json
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfl2k5_hair_styles_generate as gen  # noqa: E402
from mod_editor.core import nfl2k5_hair_pieces as hp  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402

SOURCES = {"HAIR2_wavy_far": ("lawrence_far", "lo"), "HAIR2_wavy_helmet": ("lawrence_on", "body"),
           "HAIR2_wavy_bare": ("lawrence2_off", "body"), "HAIR2_straight_far": ("kittle_far", "lo"),
           "HAIR2_straight_helmet": ("kittle_on", "body"), "HAIR2_straight_bare": ("kittle_off", "body"),
           "HAIR2_locs_far": ("longlocs_far", "lo"), "HAIR2_locs_helmet": ("longlocs_on", "body"),
           "HAIR2_locs_bare": ("longlocs_off", "body"), "HAIR2_curls_bare": ("curltop_off", "body"),
           "HAIR2_band_wide": ("headband_wide", "body"), "HAIR2_band_narrow": ("headband_narrow", "body"),
           "HAIR2_band_large": ("headband_narrowbig", "body"),
           "HAIR2_midlocs_far": ("locs_far", "lo"), "HAIR2_midlocs_helmet": ("locs_on", "body"),
           "HAIR2_midlocs_bare": ("locs_off", "body"), "HAIR2_afro_far": ("afro_far", "lo"),
           "HAIR2_afro_helmet": ("afro_on", "body"), "HAIR2_afro_bare": ("afro_off", "body"),
           "HAIR2_afroshort_bare": ("afroshort_off", "body"),
           "HAIR2_twists_far": ("twists_far", "lo"), "HAIR2_twists_helmet": ("twists_on", "body"),
           "HAIR2_twists_bare": ("twists_off", "body"), "HAIR2_durag_bare": ("durag_off", "body"),
           "HAIR2_swept_far": ("dart_far", "lo"), "HAIR2_swept_helmet": ("dart_on", "body"),
           "HAIR2_swept_bare": ("dart_off", "body"),
           "HAIR2_shoulderlocs_far": ("shoulderlocs_far", "lo"), "HAIR2_shoulderlocs_helmet": ("shoulderlocs_on", "body"),
           "HAIR2_shoulderlocs_bare": ("shoulderlocs_off", "body"),
           "HAIR2_loose_bare": ("loose_off", "body"), "HAIR2_ringlets_bare": ("jaw_off", "body"),
           "HAIR2_topknot_bare": ("topknot_off", "body")}
ART = {"strands_ash": "strands_ash_brown.png", "strands_red": "strands_strawberry.png", "coils_dark": "coils_dark.png",
       **{key: f"{key}.png" for key in hair.BAND_TEXTURES}, "strands_dirty": "strands_dirty_blond.png", "cloth_black": "cloth_black.png",
       "coils_brown": "coils_brown.png", "strands_ash_blond": "strands_ash_blond.png",
       "strands_dark_brown": "strands_dark_brown.png", "coils_light_tips": "coils_light_tips.png",
       **{key: f"{key}.png" for key in ("waves_brown", "waves_dark_brown", "ringlets_black", "strands_deep_brown",
                                                  "strands_near_black")}}
RIDE = {"hi": 8, "lo": 10, "body": 8}           # most body blends one mesh may use (free skin palette slots)


def lines(data: bytes) -> list[str]:
    text = base64.b64encode(data).decode()
    return [text[i:i + 1000] for i in range(0, len(text), 1000)]


#: skin slots of the neck roll's submesh: the thorax is there, neck and head take free ones next to it
BODY_SLOTS = {"head": 51, "neck": 50, "thorax": 52}


class BodyRiding:
    """hi_body has the head, neck and thorax joints of hi_head, but no blends between them: below the helmet rim a
    vertex rides the joint that carries most of the neck skin under it."""

    def __init__(self, rig):
        self.table, self.near = gen.blend_table(rig.body), gen.Riding(rig, "hi")
        names = [t["name"] for t in gen.models.decode_skin(rig.body.d, rig.body.shape, rig.body.lanes, rig.body.subs).transforms]
        gen.JOINT_OF["body"] = {n: names.index(n) for n in ("head", "neck", "thorax")}
        gen.PALETTE_FREE["body"] = ()
        gen.SELECTORS["body"] = {n: 3 * slot for n, slot in BODY_SLOTS.items()}

    def entry(self, tag, p):
        parts = dict(self.near.parts(self.near.entry(tag, p)))
        names = {j: n for n, j in gen.JOINT_OF["hi"].items()}
        return names[max(parts, key=parts.get)]

    def parts(self, entry):
        return [(gen.JOINT_OF["body"][entry], 1.0)]


def cards(tris: np.ndarray, count: int) -> list[range]:
    """The runs of consecutive vertices each ribbon uses (triangles of one ribbon share vertices)."""
    joined = np.zeros(count, bool)
    for t in tris:
        joined[min(t) + 1:max(t) + 1] = True
    starts = [i for i in range(count) if not joined[i]] + [count]
    return [range(a, b) for a, b in zip(starts, starts[1:])]


def weights(P: np.ndarray, riding, lod: str) -> list:
    """Head above the helmet rim, the neck skin's own blends down to the collar, the jersey below it. A mesh keeps
    its most used blends; a rarer one becomes the kept blend that is nearest to it."""
    def top(p):
        r = np.hypot(p[0], p[2] - gen.AXIS_Z)
        return 32.5 if r < 13 else 31.0
    tags = ["head" if p[1] > 36.5 else "gap" if p[1] > top(p) else "body" for p in P]
    J = [riding.entry(t, p) for t, p in zip(tags, P)]
    count = Counter(j for j in J if not isinstance(j, str))
    keep = [j for j, _ in count.most_common(RIDE[lod])]
    def vec(j):
        v = np.zeros(400)
        for joint, w in riding.parts(j):
            v[joint] += w
        return v
    near = {j: j if j in keep else min(keep, key=lambda k: float(((vec(j) - vec(k)) ** 2).sum())) for j in count}
    return [j if isinstance(j, str) else near[j] for j in J]


def quantise(rgba: np.ndarray, colours: int = 256, rounds: int = 12) -> np.ndarray:
    rng = np.random.default_rng(1)
    X = rgba.reshape(-1, 4).astype(np.float32)
    X = X[rng.choice(len(X), min(24000, len(X)), replace=False)]
    C = X[rng.choice(len(X), colours, replace=False)]
    for _ in range(rounds):
        q = nearest(X, C)
        for k in range(colours):
            m = q == k
            C[k] = X[m].mean(0) if m.any() else X[rng.integers(len(X))]
    return C


def nearest(X: np.ndarray, C: np.ndarray) -> np.ndarray:
    w = np.array([1, 1, 1, 1.5], np.float32)
    return np.concatenate([(((X[i:i + 4096, None] - C[None]) * w) ** 2).sum(2).argmin(1)
                           for i in range(0, len(X), 4096)])


def levels_of(rgba: np.ndarray, least: int = 8) -> list[np.ndarray]:
    """Mip levels that keep the share of texels above the alpha reference, so hair does not thin out far away."""
    ref = hp.ALPHA_REFERENCE / 255.0
    a = rgba.astype(np.float64) / 255.0
    cover = (a[..., 3] >= ref).mean()
    out, cur = [rgba], np.dstack([a[..., :3] * a[..., 3:], a[..., 3]])
    while min(cur.shape[:2]) > least:
        cur = (cur[0::2, 0::2] + cur[1::2, 0::2] + cur[0::2, 1::2] + cur[1::2, 1::2]) / 4
        rgb = cur[..., :3] / np.maximum(cur[..., 3:], 1e-3)
        lo, hi = 1.0, 4.0           # never below 1: solid hair must stay solid far away (seen in the game 12/22)
        for _ in range(20):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if (np.clip(cur[..., 3] * mid, 0, 1) >= ref).mean() < cover else (lo, mid)
        out.append((np.clip(np.dstack([rgb, np.clip(cur[..., 3] * lo, 0, 1)]), 0, 1) * 255 + 0.5).astype(np.uint8))
    return out


#: the ONE brightness of all hair (not of the cloth): the game shows a hair texture at about two thirds of its own
#: brightness (measured by day, 12/22), so the pictures keep the colours of the photos and this lifts them
HAIR_LIGHT = 1.4


def texture(path: Path, picture: Path) -> dict:
    rgba = np.asarray(Image.open(path).convert("RGBA")).copy()
    if not path.name.startswith(("band_", "cloth_")):
        rgba[..., :3] = np.clip(rgba[..., :3] * HAIR_LIGHT + 0.5, 0, 255).astype(np.uint8)
    # a harder strand edge: the game blends whatever is half clear with what it drew before
    rgba[..., 3] = (np.clip((rgba[..., 3] / 255.0 - 0.3) * 3 + 0.55, 0, 1) * 255 + 0.5).astype(np.uint8)
    # clear texels take the mean strand colour, so filtering never pulls in a dark edge
    solid = rgba[..., 3] > 40
    rgba[~solid, :3] = rgba[solid, :3].mean(0)
    mips = levels_of(rgba)
    C = quantise(np.concatenate([m.reshape(-1, 4) for m in mips]))
    data = b"".join(nearest(m.reshape(-1, 4).astype(np.float32), C).astype(np.uint8).tobytes() for m in mips)
    levels, palette = [[m.shape[1], m.shape[0]] for m in mips], np.clip(C + 0.5, 0, 255).astype(np.uint8).tobytes()
    hp.write_picture(picture, levels, data, palette)
    return {"levels": levels, "picture": picture.name, "picture_sha256": hp.picture_digest(data, palette)}


def main() -> int:
    outer3, meshes, art, out = sys.argv[1:5]
    rig = gen.Rig(Path(outer3).read_bytes())
    Z = {k: z[k] for f in meshes.split(",") for z in [np.load(f)] for k in z}
    doc = {"schema": hp.SCHEMA, "pieces": {}, "textures": {}}
    for name, (source, lod) in SOURCES.items():
        P, T, N, UV = (Z[f"{source}_{i}"].astype(float) for i in range(4))
        T = T.astype(int)
        riding = BodyRiding(rig) if lod == "body" else gen.Riding(rig, lod)
        # a card is drawn as one strip of its vertices in order: refuse a mesh that is not made that way
        drawn = {frozenset(range(a, a + 3)) for run in cards(T, len(P)) for a in range(run.start, run.stop - 2)}
        if drawn != {frozenset(map(int, t)) for t in T}:
            raise SystemExit(f"{source}: the mesh is not made of ribbon cards")
        m = gen.Mesh()
        for p, n, uv, j in zip(P, N, UV, weights(P, riding, lod)):
            m.add(p, n, tuple(uv), j)
        for run in cards(T, len(P)):
            m.strip_append(list(run))
        scene = {"hi": rig.hi, "lo": rig.lo, "body": rig.body}[lod]
        records, strip, palette = gen.records_for(m, lod, scene, riding)
        if lod == "body":
            palette = [[BODY_SLOTS[n], j, [[j, 1.0]]] for n, j in gen.JOINT_OF["body"].items()]
        doc["pieces"][name] = {"vertices": len(P), "records": lines(records),
                               "strip": lines(struct.pack(f"<{len(strip)}H", *strip)), "palette": palette}
        print(name, len(P), "vertices", len(strip), "strip", len(palette), "blends", Counter(map(type, m.J)))
    for key, file in ART.items():
        doc["textures"][key] = texture(Path(art) / file, Path(out).parent / "art" / f"piece_{key}.png")
        print(key, doc["textures"][key]["levels"])
    Path(out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
