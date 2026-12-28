"""The 2026 jersey relief: this season's construction in the bump maps of every SOFTDRINK 2026 kit (beta 81).

Job b81-uniforms
replaces the ``bump_jersey``, ``bump_sleeve`` and ``bump_pants`` maps of the 178 SOFTDRINK 2026 kit packages
(A8R8G8B8 tangent-space normal maps, R = +u, G = up, B = out) with level B of ``tools/b81_uniforms/bump_true.py``:

* jersey: the 2004 sculpt's folds softened (gain 0.8) with every 2004 construction detail lifted out, hairline seams,
  a flat collar band, two small vents, sparse pin holes below the V, and the collar shield barely raised under the
  kit's own painted shield (and any maker's mark the kit paints on the torso shoulder caps);
* sleeve: the master sleeve's folds, one hem hairline, the painted swoosh barely raised;
* pants: the kit's own pants sculpt with the 2004 shield and Reebok embosses lifted out, the painted swoosh and shield
  barely raised.

Retail-free storage (job b81-retail-free-art, schema v2). Each map is two layers:

* the BASE, which is retail-derived and therefore never ships: the Studio derives it at build time from the user's own
  disc with the exact arithmetic the art was authored with (``jersey_base``, ``sleeve_base``, ``pants_base``: a numpy
  port of bump_true's scipy steps, bit for bit). Jersey and sleeve start from the retail 18H0 maps read from the
  user's retail disc (pinned by their span SHA-256); pants start from the kit's own pants map as the image holds it.
  The base is the 2004 folds softened, with the 2004 construction lifted out, and nothing new;
* the DIFFERENCE, which is the project's own work and is what ships (``data/nfl2k5_relief_2026_b81u/``): per texel
  and channel the authored map minus the base, modulo 256, where this season's seams, collar band, vents, pin holes
  and embosses sit, and zero everywhere else. One difference master for the jersey and one for the sleeve, small
  per-kit difference patches (alpha 255 takes the patch texel, alpha 0 keeps the master's), each distinct patch once.
  The base's layout inputs are derived on the user's machine too: each kit's collar opening from the kit's torso
  texture as the build holds it at this step (``collar_opening``), pinned per slot by ``opening_sha256``; the jersey's
  UV island coverage from the game's player mesh on the user's disc (``jersey_islands``), pinned by
  ``bases.bump_jersey.islands_sha256``. Neither ships.

A map is composed with numpy only, its mip chain is the Studio bump writer's box filter, it is swizzled and packed into
the kit's own fixed compressed span (the retail packer first, the tighter optimal parse only when a span needs it), each
DISTINCT map compressed once and its stream reused for every slot that takes it. The wrapper, its loader scratch word
and the span size never change; each written span is read back.

Every slot is pinned: ``before_sha256`` is the stored span as a v0.10 build holds it after the earlier steps,
``composed_sha256`` the composed level-0 map, ``after_sha256`` the span this step writes. A Studio build (not strict)
leaves a slot alone when it holds anything else (a user's own bump art), and leaves the step alone when the retail
maps it needs are not the pinned ones; a second run writes nothing. Strict refuses both.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import nfl2k5_bump_texture_writer as bump
from . import build_steps
from nfl_tset_png_import import decode_rgba_png
from nfl_txtr import (HEADER, COMPRESSED_SENTINEL, TxtrError, check_vc_lz_native, compress_vc_lz, decode_chunk,
                      minimum_vc_lz_overlap_scratch, parse_chunks, parse_texture, swizzle_2d, texture_to_rgba)
from nfl_vc_lz_fill import compress_optimal, fill_stream

SCHEMA = "nfl2k5_relief_2026/v2"
ROOT = Path(__file__).resolve().parents[2]
DATA_B81U = ROOT / "data/nfl2k5_relief_2026_b81u.json"
# b81-jersey-fabric: jerseys with a little more wrinkling. RELIEF_LEVEL is the relief the build puts on the 2026
# kits. This one value switches it. "B" is the plain level; "D" and "E" add folds, clearer seams and the
# Packers' own mesh cut (tools/b81_uniforms/bump_fabric.py, relief_fabric.py). A level is there when its data file is.
RELIEF_LEVEL = "E"
LEVEL_DATA = {"B": DATA_B81U, "D": ROOT / "data/nfl2k5_relief_2026_d.json",
              "E": ROOT / "data/nfl2k5_relief_2026_e.json"}
# b81-seamen: the
# classic Seamen kits (14H14, 14A14) carry the Dolphins' pre-relief maps; this document gives them the 2026 relief with
# no marks (tools/b81_uniforms/relief_classic.py). Its rows pin no package layout (offset null): a composed classic kit's
# chunk offsets follow its own art, so only the spans are pinned.
DATA_CLASSIC = ROOT / "data/nfl2k5_relief_2026_classic.json"
SLOTS = ("bump_jersey", "bump_sleeve", "bump_pants")
BASES = ("retail", "before")
S = 2                                                   # the art is drawn on twice the native grid
FOLD_GAIN, FOLD_BLUR = 0.80, 1.8                        # level B (bump_true.LEVELS["B"])
OLD_PANTS = ((86, 36, 110, 56), (398, 36, 426, 56))     # the 2004 shield and Reebok embosses on every pants map
TORSO_CHUNK = 1                                         # jersey00: the kit's torso colour texture
PANTS_MAP_CHUNK = 47                                    # bump_pants
OPENING_SEEDS = (((4, 161), (125, 200)), ((4, 390), (350, 432)))   # (row, column) inside the front V / back neck


def require(ok, message):
    if not ok:
        raise ValueError("2026 jersey relief: " + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def spec(path=None):
    document = json.loads(Path(path or DATA_B81U).read_text(encoding="utf-8"))
    require(document.get("schema") == SCHEMA, "unexpected data schema")
    seen = set()
    for row in document["slots"]:
        key = (row["selector"], row["slot"])
        require(key not in seen, "duplicate slot entry " + repr(key))
        seen.add(key)
        require(row["slot"] in SLOTS and row["base"] in BASES, "unknown slot or base")
        require((row["base"] == "retail") == (row["slot"] != "bump_pants"), "jersey and sleeve start from retail")
        require(row["base"] != "retail" or row["slot"] in document["masters"], "slot without its difference master")
        require(row["patch"] is None or document["patches"][row["patch"]]["slot"] == row["slot"], "patch of another slot")
        require(row["slot"] != "bump_jersey" or len(row.get("opening_sha256", "")) == 64,
                "jersey row without its collar opening pin")
        require(row.get("opening", OPENING_FROM_TORSO) in OPENING_SOURCES and
                (row["slot"] == "bump_jersey" or "opening" not in row), "unknown collar opening source")
    for slot in document["masters"]:
        require(slot in document["bases"], "difference master without its retail base")
    return document


def relief_b81u():
    """The relief document of the chosen level for the 178 SOFTDRINK 2026 kit packages (``RELIEF_LEVEL``)."""
    return spec(LEVEL_DATA[RELIEF_LEVEL])


def relief_classic():
    """The classic Seamen kits' relief document (b81-seamen)."""
    return spec(DATA_CLASSIC)


def art_folder(document):
    name = document.get("art")
    require(isinstance(name, str) and name == Path(name).name and name.startswith("nfl2k5_relief_2026"),
            "unexpected art folder")
    return ROOT / "data" / name


def selectors(document=None, *, keep_washington=False):
    from .nfl2k5_keep_redskins import is_washington_selector
    return sorted({r["selector"] for r in (document or relief_b81u())["slots"]
                   if not (keep_washington and is_washington_selector(r["selector"]))})


# -- the shipped layers -----------------------------------------------------------------------------------------------

def read_art(folder, entry):
    """One authored PNG of the document as an (h, w, 4) uint8 array, checked against its pin and size."""
    payload = (Path(folder) / entry["png"]).read_bytes()
    require(sha(payload) == entry["sha256"], entry["png"] + " differs from its pin")
    width, height, rgba = decode_rgba_png(payload, (entry["width"], entry["height"]))
    return np.frombuffer(rgba, np.uint8).reshape(height, width, 4)


def compose(base, patch=None, at=(0, 0)):
    """``base`` with ``patch`` laid over it at ``at`` (x, y): texels of alpha 255 replace, alpha 0 keep. Alpha is
    255 everywhere in the result (these maps do not use it)."""
    out = np.array(base, np.uint8, copy=True)
    if patch is not None:
        x, y = at
        h, w = patch.shape[:2]
        require(0 <= x and 0 <= y and x + w <= out.shape[1] and y + h <= out.shape[0], "patch outside its map")
        take = patch[..., 3] == 255
        require(bool(np.all(take | (patch[..., 3] == 0))), "patch alpha is neither 0 nor 255")
        region = out[y:y + h, x:x + w]
        region[take] = patch[take]
    out[..., 3] = 255
    return out


def add_difference(base, difference):
    """The authored map: ``base`` plus ``difference`` per colour channel, modulo 256; alpha 255."""
    require(base.shape == difference.shape, "difference and base differ in size")
    out = np.empty(base.shape, np.uint8)
    out[..., :3] = (base[..., :3].astype(np.uint16) + difference[..., :3]) & 0xFF
    out[..., 3] = 255
    return out


def difference_of(authored, base):
    """The shipped layer: ``authored`` minus ``base`` per colour channel, modulo 256 (alpha 255)."""
    out = np.empty(authored.shape, np.uint8)
    out[..., :3] = (authored[..., :3].astype(np.int16) - base[..., :3]) & 0xFF
    out[..., 3] = 255
    return out


def jersey_islands_for(document, retail, folder=None):
    """The jersey's UV island coverage on the 2x grid, derived from the game's player mesh on the user's disc by
    ``retail_maps`` (``retail["islands"]``) and checked there against ``bases.bump_jersey.islands_sha256``."""
    mask = (retail or {}).get("islands")
    require(mask is not None, "the jersey's UV islands were not derived from the disc")
    return mask


# -- the base: an exact numpy port of bump_true's level B on the retail maps -------------------------------------------
# Every step below reproduces tools/b81_uniforms/bump_true.py (scipy.ndimage) to the bit: the Gaussian weights are the
# document's stored float64 values, sums run in scipy's order (centre, then the farthest pair first), and the masks are
# integer morphology. tests/mod_editor/test_b81_relief.py compares them with scipy where scipy is installed.

def _up2_axis(a, axis):
    """Pillow's BILINEAR 2x enlargement along one axis (22-bit fixed point, edge texels kept)."""
    a = np.moveaxis(a.astype(np.int64), axis, 0)
    prev = np.concatenate([a[:1], a[:-1]], 0)
    nxt = np.concatenate([a[1:], a[-1:]], 0)
    even = (a * 3145728 + prev * 1048576 + (1 << 21)) >> 22
    odd = (a * 3145728 + nxt * 1048576 + (1 << 21)) >> 22
    even[0] = a[0]
    odd[-1] = a[-1]
    out = np.empty((2 * a.shape[0],) + a.shape[1:], np.int64)
    out[0::2], out[1::2] = even, odd
    return np.moveaxis(np.clip(out, 0, 255).astype(np.uint8), 0, axis)


def decode_map(rgba):
    """A stored normal map on the 2x grid as signed components (bump_nike.decode: RGB, bilinear, /127.5 - 1)."""
    rgb = np.asarray(rgba, np.uint8)[..., :3]
    return _up2_axis(_up2_axis(rgb, 1), 0).astype(np.float64) / 127.5 - 1.0


class Kernels:
    """scipy.ndimage.gaussian_filter (truncate 4, mode reflect) with the document's stored weights."""

    def __init__(self, table):
        self.table = {}
        for sigma, weights in table.items():
            w = np.array([float.fromhex(x) for x in weights], np.float64)
            require(len(w) % 2 == 1 and len(w) // 2 == int(4.0 * float(sigma) + 0.5) and np.array_equal(w, w[::-1]),
                    "Gaussian weights for sigma %s" % sigma)
            self.table[float(sigma)] = w

    def line(self, a, sigma, axis):
        w = self.table[float(sigma)]
        r = len(w) // 2
        a = np.moveaxis(a, axis, -1)
        n = a.shape[-1]
        p = np.pad(a, [(0, 0)] * (a.ndim - 1) + [(r, r)], mode="symmetric")
        out = p[..., r:r + n] * w[r]
        for j in range(r, 0, -1):
            out = out + (p[..., r - j:r - j + n] + p[..., r + j:r + j + n]) * w[r - j]
        return np.moveaxis(out, -1, axis)

    def __call__(self, a, sigma):
        a = np.asarray(a, np.float64)
        for axis in range(a.ndim):
            a = self.line(a, sigma, axis)
        return a

    def pair(self, sl, sigma):
        return np.stack([self(sl[..., i], sigma * S) for i in range(2)], -1)


def kernel_table(sigmas):
    """The Gaussian weights the authoring run used (scipy's _gaussian_kernel1d), as float64 hex: written into the
    document by the generator, so no platform's exp() is involved at build time."""
    out = {}
    for sigma in sigmas:
        sd = float(sigma)
        radius = int(4.0 * sd + 0.5)
        x = np.arange(-radius, radius + 1)
        phi = np.exp(-0.5 / (sd * sd) * x ** 2)
        phi = phi / phi.sum()
        out[repr(sd)] = [float(v).hex() for v in phi]
    return out


SIGMAS = (0.8 * S, 1.5 * S, 1.6 * S, FOLD_BLUR * S, 2.0 * S, 2.3 * S, 3.0 * S, 4.5 * S, 5.0 * S)


def dilate(mask, n=1):
    m = np.asarray(mask, bool)
    for _ in range(n):
        o = m.copy()
        o[1:] |= m[:-1]
        o[:-1] |= m[1:]
        o[:, 1:] |= m[:, :-1]
        o[:, :-1] |= m[:, 1:]
        m = o
    return m


def erode(mask, n=1):
    m = np.asarray(mask, bool)
    for _ in range(n):
        o = m.copy()
        o[1:] &= m[:-1]
        o[0] = False
        o[:-1] &= m[1:]
        o[-1] = False
        o[:, 1:] &= m[:, :-1]
        o[:, 0] = False
        o[:, :-1] &= m[:, 1:]
        o[:, -1] = False
        m = o
    return m


def components(mask):
    """4-connected components of a 2-D mask: (labels, 0 = background; sizes by label)."""
    m = np.asarray(mask, bool)
    height, width = m.shape
    parent = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    previous, rows = [], []
    for y in range(height):
        edges = np.diff(np.concatenate([[0], m[y].view(np.int8), [0]]))
        runs, j = [], 0
        for start, end in zip(np.nonzero(edges == 1)[0].tolist(), np.nonzero(edges == -1)[0].tolist()):
            rid = len(parent)
            parent.append(rid)
            while j < len(previous) and previous[j][1] <= start:
                j += 1
            k = j
            while k < len(previous) and previous[k][0] < end:
                a, b = find(rid), find(previous[k][2])
                if a != b:
                    parent[max(a, b)] = min(a, b)
                k += 1
            runs.append((start, end, rid))
        rows.append(runs)
        previous = runs
    labels = np.zeros((height, width), np.int64)
    roots, sizes = {}, [0]
    for y, runs in enumerate(rows):
        for start, end, rid in runs:
            root = find(rid)
            label = roots.get(root)
            if label is None:
                label = roots[root] = len(sizes)
                sizes.append(0)
            labels[y, start:end] = label
            sizes[label] += end - start
    return labels, np.array(sizes, np.int64)


def fill_holes(mask):
    labels, _sizes = components(~np.asarray(mask, bool))
    edge = set(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]).tolist()) - {0}
    return ~np.isin(labels, sorted(edge))


def distance_within(feature, cap):
    """Euclidean distance (2x pixels) to the nearest texel of ``feature``: exact below ``cap``, at least ``cap``
    beyond (scipy's distance_transform_edt is sqrt of the integer squared offset, so these are the same floats)."""
    height, width = feature.shape
    far = cap * cap * 4 + 1
    up = np.empty((height, width), np.int64)
    last = np.full(width, -(1 << 30), np.int64)
    for y in range(height):
        last = np.where(feature[y], y, last)
        up[y] = y - last
    down = np.empty((height, width), np.int64)
    last = np.full(width, 1 << 30, np.int64)
    for y in range(height - 1, -1, -1):
        last = np.where(feature[y], y, last)
        down[y] = last - y
    vertical = np.minimum(up, down)
    g = np.where(vertical <= cap, vertical * vertical, far)
    d2 = g.copy()
    for dx in range(1, cap + 1):
        d2[:, dx:] = np.minimum(d2[:, dx:], g[:, :-dx] + dx * dx)
        d2[:, :-dx] = np.minimum(d2[:, :-dx], g[:, dx:] + dx * dx)
    return np.sqrt(np.minimum(d2, far).astype(np.float64))


def slopes(nxy):
    x, y = nxy[..., 0], nxy[..., 1]
    nz = np.sqrt(np.clip(1.0 - (x * x + y * y), 0.04, 1.0))
    return nxy / nz[..., None]


def encode(nx, ny):
    nz = np.ones_like(nx)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    out = np.stack([nx / length, ny / length, nz / length], -1)
    return np.clip(np.round(out * 127.5 + 127.5), 0, 255).astype(np.uint8)


def reduce(slope):
    """Slopes on the 2x grid -> the native A8R8G8B8 map (bump_nike.reduce). The 2x2 mean is an integer sum (exact),
    the length a sum in a fixed order."""
    rgb = encode(slope[..., 0], slope[..., 1]).astype(np.int64)
    h, w = rgb.shape[0] // S, rgb.shape[1] // S
    v = rgb.reshape(h, S, w, S, 3).sum(axis=(1, 3)).astype(np.float64) / (S * S) / 127.5 - 1.0
    v /= np.sqrt(v[..., 0:1] * v[..., 0:1] + v[..., 1:2] * v[..., 1:2] + v[..., 2:3] * v[..., 2:3]) + 1e-9
    rgb = np.clip(np.round(v * 127.5 + 127.5), 0, 255).astype(np.uint8)
    return np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])


def old_construction(gauss, xy):
    """Where the 2004 map carries mesh, piping and collar ribs (bump_nike.old_construction)."""
    lo = np.stack([gauss(xy[..., i], 1.6 * S) for i in range(2)], -1)
    dx, dy = xy[..., 0] - lo[..., 0], xy[..., 1] - lo[..., 1]
    energy = gauss(dx * dx + dy * dy, 3.0 * S)
    mesh = dilate(erode(energy > 0.035, 2 * S), 2 * S)
    labels, sizes = components(mesh)
    big = np.nonzero(sizes > 2500 * S * S)[0]
    mesh = np.isin(labels, big[big > 0])
    return fill_holes(erode(dilate(mesh, 3 * S), 3 * S))


def collar_opening(torso_rgba):
    """The kit's collar opening in native texels (tools/b81_uniforms/relief_marks.opening): the 4-connected region of
    texels within 14 levels of the colour at a seed inside the front V and the back neck, any fill colour, kept to the
    opening's own columns and the top 62 percent of the rows. Integer only."""
    t = np.asarray(torso_rgba)[..., :3].astype(np.int64)
    height = t.shape[0]
    out = np.zeros(t.shape[:2], bool)
    for (r, c), (c0, c1) in OPENING_SEEDS:
        near = np.abs(t - t[r, c]).max(-1) < 14
        near[:, :c0] = False
        near[:, c1:] = False
        near[int(height * 0.62):] = False
        labels, _sizes = components(near)
        if labels[r, c]:
            out |= labels == labels[r, c]
    return out


# Where a jersey row's collar opening comes from. By default the kit's own torso as the build holds it (collar_opening).
# b81-uniform-pass2 (11/24, project ruling: a per-kit override, no other pin moves): "retail_base" takes the opening
# of the retail base sculpt's own torso (the 18H0 package the jersey base is made from, read from the user's retail disc
# with the base maps), for kits whose finished torso paints the neck opening in the body's colour, where collar_opening
# cannot separate it (the approved 2026 Seahawks jerseys: the opening floods the chest). Nothing of it ships; the row's
# opening_sha256 still pins the derived mask.
OPENING_FROM_TORSO = "torso"
OPENING_SOURCES = (OPENING_FROM_TORSO, "retail_base")
#: The retail base sculpt's (18H0) collar opening SHA-256, already pinned by the ``retail_base`` jersey rows.
RETAIL_BASE_OPENING_SHA256 = "dd4aa32e30499354c9fbbeb56afc2228580482214879e70c6ad33cf2fc7733cf"
#: Shipped Studio 2026 torso (chunk 1, jersey00) outputs not stored in the current kit_fixes_2026*.json files:
#: - nfl2k5_uniform_fixes_b81s (runs after relief_2026_b81u in mod_build.py, relocating the Falcons shoulder-cap
#:   swoosh on 01A0, 01H0 and 01H9; both the post-b81u output and the post-v0.9 output);
#: - beta 81 preview disc 9ae8a19c9 (2026-12-02) b81u outputs for 03A8/03H8, 07A7/07H7 and 10A5/10H5 before the
#:   later art2 UN1 updates to data/nfl2k5_kit_fixes_2026_b81u.json.
STUDIO_EXTRA_TORSO_SHA256 = {
    "01A0": (
        "074310779b260aa6977755d9814bf2bb5625d1e5fcb70ca6fb030abc3063f3a9",  # uniform_fixes_b81s after b81u
        "bb6e99c951c211cbf42c1c77255195e1b6379d164b492e5cf20d9385d77e9d75",  # uniform_fixes_b81s after v0.9
    ),
    "01H0": (
        "6ceffb2f9eacf0891aff7e0e928ce953000e16c4566d01239d976993b17c83b2",  # uniform_fixes_b81s after b81u
        "55c31979fca0c09ec14da9ce2ef980363f50f59a963dbb34e86ccd911f9a4689",  # uniform_fixes_b81s after v0.9
    ),
    "01H9": (
        "d3735d30c68615f7744e3e76b55c1b4f39c478f8309dc10ff30c202e977c583b",  # uniform_fixes_b81s after b81u
        "786748f3bdf8e786985ea268d42d5f618ea1742a96b502bdefbaa624a10d945d",  # uniform_fixes_b81s after v0.9
    ),
    "03A8": ("41746dfac8a0d4cd9b420ae66a25e8e96e8e26a850f32883416bb2ac244c9da2",),
    "03H8": ("41746dfac8a0d4cd9b420ae66a25e8e96e8e26a850f32883416bb2ac244c9da2",),
    "07A7": ("ea70f04f9c2e614aaa7daa7697783103d8a718a50c694bcdce95096fbd60a077",),
    "07H7": ("ea70f04f9c2e614aaa7daa7697783103d8a718a50c694bcdce95096fbd60a077",),
    "10A5": (
        "1780af9649ecb7991f9c353d0e34bb48da5a07fee8d69b317dfa92586fb1cede",
        "0e605263a033a52738797b9fd71cea393578e8d228b73f055d0aa5e2ebd31929",
    ),
    "10H5": (
        "1780af9649ecb7991f9c353d0e34bb48da5a07fee8d69b317dfa92586fb1cede",
        "0e605263a033a52738797b9fd71cea393578e8d228b73f055d0aa5e2ebd31929",
    ),
}
_STUDIO_TORSO_CACHE = None


def opening_sha256(opening):
    return sha(np.packbits(np.asarray(opening, bool)).tobytes())


def jersey_base(gauss, retail_rgba, opening, island):
    """Level B folds of the retail jersey sculpt with the 2004 construction lifted out, flat outside the islands."""
    return reduce(jersey_folds(gauss, retail_rgba, opening, island))


def jersey_folds(gauss, retail_rgba, opening, island):
    """The float64 slopes ``jersey_base`` reduces (exposed so the platform test can pin the float stage itself)."""
    r = decode_map(retail_rgba)
    xy = r[..., :2]
    sl = slopes(xy)
    old = old_construction(gauss, xy)
    old_soft = gauss(dilate(old, 5 * S).astype(np.float64), 1.5 * S)
    hole = gauss(np.repeat(np.repeat(opening, S, 0), S, 1).astype(np.float64), 0.8 * S) > 0.5
    dhole = distance_within(hole, 14 * S) / S
    collar_zone = np.clip(1.0 - (dhole - 9.0) / 5.0, 0, 1)
    sculpt = sl * (1 - old_soft)[..., None] + gauss.pair(sl, 2.3) * old_soft[..., None]
    thin = dilate(old & ~dilate(erode(old, 7 * S), 7 * S), 4 * S)
    thin_soft = gauss(thin.astype(np.float64), 2.0 * S)[..., None]
    sculpt = sculpt * (1 - thin_soft) + gauss.pair(sl, 4.5) * thin_soft
    sculpt = sculpt * (1 - collar_zone)[..., None] + gauss.pair(sl, 5.0) * 0.6 * collar_zone[..., None]
    folds = gauss.pair(sculpt, FOLD_BLUR) * FOLD_GAIN
    folds[~island] = 0
    return folds


def sleeve_base(gauss, retail_rgba):
    """The retail sleeve's folds softened, faded out above each island's hem."""
    return reduce(sleeve_folds(gauss, retail_rgba))


def sleeve_folds(gauss, retail_rgba):
    """The float64 slopes ``sleeve_base`` reduces."""
    r = decode_map(retail_rgba)
    sl = gauss.pair(slopes(r[..., :2]), max(FOLD_BLUR, 1.6)) * FOLD_GAIN
    size = 128 * S
    rows = np.arange(size)[:, None].repeat(size, 1)
    for top in (0, 64 * S):
        t = (rows - top) / S
        island = (t >= 0) & (t < 64)
        sl = sl * np.clip((59.0 - t) / 3.0, 0, 1)[..., None] * island[..., None] + sl * (~island)[..., None]
    return sl


def pairwise_mean(values):
    """numpy's float64 mean (add.reduce's pairwise summation: blocks of 128, eight running sums), written out in
    Python floats so that its rounding does not depend on the numpy build. Equal to numpy 1.26's np.mean."""
    def total(a):
        n = len(a)
        if n < 8:
            res = 0.0
            for x in a:
                res += x
            return res
        if n <= 128:
            r = list(a[:8])
            i = 8
            while i < n - n % 8:
                for j in range(8):
                    r[j] += a[i + j]
                i += 8
            res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]))
            while i < n:
                res += a[i]
                i += 1
            return res
        half = n // 2
        half -= half % 8
        return total(a[:half]) + total(a[half:])
    values = [float(v) for v in np.asarray(values, np.float64).ravel()]
    return total(values) / len(values)


def _membrane(field, region, iterations=4000):
    ys, xs = np.nonzero(region)
    y0, y1, x0, x1 = ys.min() - 1, ys.max() + 2, xs.min() - 1, xs.max() + 2
    f = field[y0:y1, x0:x1].astype(np.float64).copy()
    inside = region[y0:y1, x0:x1]
    f[inside] = pairwise_mean(f[~inside])
    for _ in range(iterations):
        avg = 0.25 * (np.roll(f, 1, 0) + np.roll(f, -1, 0) + np.roll(f, 1, 1) + np.roll(f, -1, 1))
        f[inside] = avg[inside]
    out = field.copy()
    out[y0:y1, x0:x1] = f
    return out


def pants_base(gauss, before_rgba, worked):
    """The kit's own pants map with the 2004 shield and Reebok embosses lifted out (the surrounding folds laid
    through), its own bytes kept outside the worked boxes."""
    lifted = reduce(pants_lifted(gauss, before_rgba))
    out = np.array(before_rgba, np.uint8, copy=True)
    for x0, y0, x1, y1 in worked:
        box = (slice(max(y0 - 4, 0), y1 + 4), slice(max(x0 - 4, 0), x1 + 4))
        out[box] = lifted[box]
    out[..., 3] = 255
    return out


def pants_lifted(gauss, before_rgba):
    """The float64 slopes of the pants map with the two 2004 embosses filled over (``pants_base`` reduces them)."""
    height, width = 256 * S, 512 * S
    require(np.asarray(before_rgba).shape == (256, 512, 4), "pants map size")
    sl = slopes(decode_map(before_rgba)[..., :2])
    for x0, y0, x1, y1 in OLD_PANTS:
        soft = np.zeros((height, width))
        soft[y0 * S:y1 * S, x0 * S:x1 * S] = 1
        soft = gauss(soft, 1.5 * S)[..., None]
        region = np.zeros((height, width), bool)
        region[max(y0 - 3, 0) * S:(y1 + 3) * S, max(x0 - 3, 0) * S:(x1 + 3) * S] = True
        filled = np.stack([_membrane(sl[..., i], region) for i in range(2)], -1)
        sl = sl * (1 - soft) + filled * soft
    return sl


def _texture(span):
    chunk = parse_chunks(span, allow_trailing=True)[0]
    decoded, _ = decode_chunk(span, chunk)
    texture = parse_texture(decoded, chunk)
    return np.frombuffer(texture_to_rgba(decoded, chunk, texture), np.uint8).reshape(texture.height, texture.width, 4)


# -- the jersey's UV islands, from the game's player mesh on the user's disc (review F1) ----------------------------
# tools/b81_uniforms/uvpos.py rasterised the UNIF_jersey triangles of the Studio's Models export of hi_body (GLOBAL.IFF,
# outer 3, chunk 114) at twice the jersey texture size; the relief stops its folds 3 native texels outside them. The
# same triangles and float32 UVs are read here with the exporter's own calls, and rasterised with uvpos's rule in
# float64 +, -, *, / only (helper retail-free/islands/jersey_islands.py, checked equal to uvpos's mask).

MESH_PACKAGE, MESH_KEY, MESH_MATERIAL = "GLOBAL.IFF", "o3c114", "UNIF_jersey"


def _mesh_span(image, index):
    from . import nfl2k5_models as models
    found = [e for e in index.entries if bump.logical_name_for(e.name_id) == MESH_PACKAGE]
    require(len(found) == 1, MESH_PACKAGE + " is not a single package on this disc")
    raw = image.read_segments(index.sub_extents(found[0], 0, found[0].size))
    _outer, chunk_index = models.parse_model_key(MESH_KEY)
    chunk = parse_chunks(raw, allow_trailing=True)[chunk_index]
    return bytes(raw[chunk.offset:chunk.end_offset])


def _jersey_triangles(span):
    """(uv float64 [n, 2], triangles int64 [t, 3], decoded sha256) of hi_body's UNIF_jersey part, as the Models export
    writes them (float32 UVs) and uvpos.py read them."""
    import struct
    from . import nfl2k5_models as models
    gltf_tool = models._tools_module("nfl_scne_gltf")
    _resource, decoded, scene = models.ModelSpanSource({MESH_KEY: span}).parse(MESH_KEY)
    require(scene["name"] == "hi_body", MESH_KEY + " is not hi_body")
    names = {i: str(m.get("name") or f"material_{i}") for i, m in enumerate(scene["materials"])}
    uv_parts, tri_parts, base = [], [], 0
    for shape in scene["shapes"]:
        lanes = models._shape_lanes(scene, shape, decoded)
        if lanes.vertex_count <= 0 or lanes.position_format not in ("FLOAT3", "NORMSHORT3") or lanes.texcoord is None:
            continue
        submeshes = [m for m in scene["submeshes"]
                     if int(m["shape_index"]) == lanes.index and names[int(m["material_index"])] == MESH_MATERIAL]
        if not submeshes:
            continue
        pairs = models.read_lane_2h(decoded, shape, lanes.texcoord, lanes.vertex_count)
        flat = [c for u, v in pairs for c in models.uv_to_gltf(u, v, lanes.uv_scale, lanes.uv_offset)]
        uv = np.frombuffer(struct.pack("<%df" % len(flat), *flat), dtype="<f4").reshape(-1, 2).astype(np.float64)
        for submesh in submeshes:
            for xbox_mode, raw_indices in gltf_tool.decode_batches(decoded, int(submesh["command_offset"]),
                                                                   int(submesh["primary_command_word_count"])):
                mode, indices, _conversion = gltf_tool.gltf_topology(xbox_mode, raw_indices)
                if not indices:
                    continue
                if mode == 4:
                    tris = [tuple(indices[i:i + 3]) for i in range(0, len(indices) - len(indices) % 3, 3)]
                else:
                    tris = [(indices[i], indices[i + 1], indices[i + 2]) if i % 2 == 0
                            else (indices[i + 1], indices[i], indices[i + 2]) for i in range(len(indices) - 2)]
                uv_parts.append(uv)
                tri_parts.append(np.array(tris, np.int64).reshape(-1, 3) + base)
                base += len(uv)
    require(tri_parts, "hi_body has no %s triangles" % MESH_MATERIAL)
    return np.concatenate(uv_parts), np.concatenate(tri_parts), sha(decoded)


def raster_islands(uv, tris, w, h):
    """uvpos.raster's coverage rule: a texel is covered when its centre's barycentric coordinates are all >= -0.02."""
    import math
    mask = np.zeros((h, w), bool)
    uv = uv * np.array([float(w), float(h)])
    for t in tris:
        a0, a1 = float(uv[t[0], 0]), float(uv[t[0], 1])
        b0, b1 = float(uv[t[1], 0]), float(uv[t[1], 1])
        c0, c1 = float(uv[t[2], 0]), float(uv[t[2], 1])
        x0, x1 = math.floor(min(a0, b0, c0)), math.ceil(max(a0, b0, c0))
        y0, y1 = math.floor(min(a1, b1, c1)), math.ceil(max(a1, b1, c1))
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w - 1), min(y1, h - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (b1 - c1) * (a0 - c0) + (c0 - b0) * (a1 - c1)
        if abs(d) < 1e-12:
            continue
        l0 = ((b1 - c1) * (xs - c0) + (c0 - b0) * (ys - c1)) / d
        l1 = ((c1 - a1) * (xs - c0) + (a0 - c0) * (ys - c1)) / d
        l2 = 1 - l0 - l1
        mask[y0:y1 + 1, x0:x1 + 1] |= (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
    return mask


def jersey_islands(image, index, entry, problems=None):
    """The dilated UV island coverage (512 x 1024) from the disc's hi_body mesh, checked against its pins."""
    say = problems.append if problems is not None else (lambda _text: None)
    span = _mesh_span(image, index)
    if sha(span) != entry["mesh_span_sha256"]:
        say("its player body mesh (%s %s) is not the one the relief was made for (SHA-256 %s, expected %s)"
            % (MESH_PACKAGE, MESH_KEY, sha(span)[:12], entry["mesh_span_sha256"][:12]))
        return None
    uv, tris, _decoded = _jersey_triangles(span)
    mask = dilate(raster_islands(uv, tris, 512 * S, 256 * S), 3 * S)
    if sha(np.packbits(mask).tobytes()) != entry["islands_sha256"]:
        say("the jersey's UV islands read from its player mesh differ from the ones the relief was made with")
        return None
    return mask


def torso_span(raw):
    """The kit's torso chunk bytes (chunk 1, a TSET) from its package bytes."""
    chunk = _chunk_for(raw, TORSO_CHUNK)
    return raw[chunk.offset:chunk.end_offset]


def torso_rgba(raw):
    """The kit's torso colour texture (level 0 RGBA of chunk 1, a TSET) from its package bytes."""
    from .nfl2k5_kit_fixes_2026 import texture_rgba
    return texture_rgba(torso_span(raw))


def retail_torso_digests(retail, selectors, maps=None):
    """{selector: sha256(chunk 1)} from the user's retail disc, or {} when ``retail`` is absent or does not hold the
    retail base sculpt's torso (so a modded disc passed as ``retail`` is never mistaken for the 2004 retail kits)."""
    if retail is None or not selectors:
        return {}
    if maps is not None and (maps.get("opening") is None or opening_sha256(maps["opening"]) != RETAIL_BASE_OPENING_SHA256):
        return {}
    wanted = {s + ".IFF": s for s in selectors}
    out = {}
    try:
        with bump._Image.open(Path(retail), writable=False) as image:
            index = bump._parsed_index(image)
            entries = {}
            for entry in index.entries:
                entries.setdefault(bump.logical_name_for(entry.name_id), []).append(entry)
            if maps is None:
                base_found = entries.get("18H0.IFF", [])
                if len(base_found) != 1:
                    return {}
                base_raw = image.read_segments(index.sub_extents(base_found[0], 0, base_found[0].size))
                if opening_sha256(collar_opening(torso_rgba(base_raw))) != RETAIL_BASE_OPENING_SHA256:
                    return {}
            for name, selector in wanted.items():
                found = entries.get(name, [])
                if len(found) != 1:
                    continue
                entry = found[0]
                raw = image.read_segments(index.sub_extents(entry, 0, entry.size))
                out[selector] = sha(torso_span(raw))
    except (ValueError, OSError, TxtrError):
        return {}
    return out


def studio_torso_digests(document=None):
    """{selector: frozenset(sha256)} of every shipped Studio 2026 torso (chunk 1, jersey00). Unions the before and
    after pins across every shipped kit-fix pass (DATA, alts, uf3, sea1, ov1, ku1, sw1, names, b81, b81u) plus
    non-JSON shipped passes (nfl2k5_uniform_fixes_b81s Falcons swoosh outputs and the 2026-12-02 preview b81u
    revisions). Retail is still checked and rejected first in ``_kit_torso_identity``."""
    global _STUDIO_TORSO_CACHE
    if document is not None and not document.get("bases"):
        return {}
    if _STUDIO_TORSO_CACHE is None:
        from . import nfl2k5_kit_fixes_2026 as kf
        merged = {}
        for path in (kf.DATA, kf.DATA_ALTS, kf.DATA_UF3, kf.DATA_SEA1, kf.DATA_OV1, kf.DATA_KU1, kf.DATA_SW1,
                     kf.DATA_NAMES, kf.DATA_B81, kf.DATA_B81U):
            if not path.is_file():
                continue
            doc = json.loads(path.read_text(encoding="utf-8"))
            for row in doc.get("textures", []):
                if row.get("chunk") != TORSO_CHUNK:
                    continue
                sel = row["selector"]
                bucket = merged.setdefault(sel, set())
                if row.get("after_sha256"):
                    bucket.add(row["after_sha256"])
                # 07A9/07H9 in DATA_ALTS build directly on the 2004 retail throwback torso, never a Studio 2026 torso.
                if row.get("before_sha256") and not (path == kf.DATA_ALTS and sel in ("07A9", "07H9")):
                    bucket.add(row["before_sha256"])
        for sel, extra in STUDIO_EXTRA_TORSO_SHA256.items():
            merged.setdefault(sel, set()).update(extra)
        _STUDIO_TORSO_CACHE = {s: frozenset(v) for s, v in merged.items() if v}
    return _STUDIO_TORSO_CACHE


def retail_maps(document, retail, problems=None):
    """The retail maps the jersey and sleeve bases start from, read from the user's retail disc and checked against
    their pins; None when the disc does not hold them (``problems`` then gets one plain sentence saying why)."""
    say = problems.append if problems is not None else (lambda _text: None)
    want = document["bases"]
    selector = {entry["selector"] for entry in want.values()}
    require(len(selector) == 1, "one retail package")
    (selector,) = selector
    try:
        with bump._Image.open(Path(retail), writable=False) as image:
            index = bump._parsed_index(image)
            found = [e for e in index.entries if bump.logical_name_for(e.name_id) == selector + ".IFF"]
            if len(found) != 1:
                say("the disc %s holds no single %s.IFF kit package" % (Path(retail).name, selector))
                return None
            raw = image.read_segments(index.sub_extents(found[0], 0, found[0].size))
            island = jersey_islands(image, index, want["bump_jersey"], problems) if "bump_jersey" in want else None
            if "bump_jersey" in want and island is None:
                return None
    except (ValueError, OSError) as exc:
        say("the disc %s could not be read as an NFL 2K5 image (%s)" % (Path(retail).name, exc))
        return None
    out = {}
    for slot, entry in want.items():
        chunk = _chunk_for(raw, entry["chunk"])
        span = raw[chunk.offset:chunk.end_offset]
        if sha(span) != entry["span_sha256"]:
            say("its %s %s map (chunk %d) is not the one the relief was made from (SHA-256 %s, expected %s): a "
                "different disc revision" % (selector, slot[5:], entry["chunk"], sha(span)[:12], entry["span_sha256"][:12]))
            return None
        out[slot] = _texture(span)
    out["islands"] = island
    out["opening"] = collar_opening(torso_rgba(raw))        # the base sculpt's own collar opening ("retail_base" rows)
    return out


def _base_job(job):
    kind, table, payload = job
    gauss = Kernels(table)
    if kind == "bump_jersey":
        retail, opening, island = payload
        return jersey_base(gauss, retail, opening, island)
    if kind == "bump_sleeve":
        return sleeve_base(gauss, payload)
    before, worked = payload
    return pants_base(gauss, before, worked)


# -- packing into a fixed span ----------------------------------------------------------------------------------------

def mip_levels(rgba, levels):
    """The bump writer's box-filter chain (``generate_mips``: each texel the rounded mean of its four parents,
    ``(a + b + c + d + 2) // 4`` per channel), in numpy."""
    out = [np.ascontiguousarray(rgba, np.uint8)]
    for _ in range(1, levels):
        a = out[-1].astype(np.uint16)
        require(a.shape[0] % 2 == 0 and a.shape[1] % 2 == 0, "map cannot be halved exactly")
        s = a[0::2, 0::2] + a[0::2, 1::2] + a[1::2, 0::2] + a[1::2, 1::2]
        out.append(((s + 2) // 4).astype(np.uint8))
    return out


def body(system, rgba, levels):
    """The decoded TXTR body: the slot's own system buffer, then the swizzled B,G,R,A mip chain."""
    chain = []
    for level in mip_levels(rgba, levels):
        bgra = level[..., [2, 1, 0, 3]]
        chain.append(swizzle_2d(np.ascontiguousarray(bgra).tobytes(), level.shape[1], level.shape[0], 4))
    return bytes(system) + b"".join(chain)


def fit(template_span, decoded, compressed):
    """``nfl_vc_lz_fill.rebuild_fixed_span_filled`` for a stream compressed once for several slots, with the bump
    writer's fill slack: fill it to this slot's stored body inside the retail loader scratch allowance, keep the
    wrapper exactly, check it natively and by an independent decode."""
    raw_kind, stored_size, system_bytes, video_bytes, magic, scratch, _r0, _r1 = HEADER.unpack_from(template_span)
    require(magic == COMPRESSED_SENTINEL and len(decoded) == system_bytes + video_bytes, "not this slot's body")
    require(len(compressed) <= stored_size, "stream longer than the stored body")
    chunk = parse_chunks(template_span, allow_trailing=True)[0]
    # the bump writer's tail slack: all 16 bytes of the common retail allowance as slack can need 17 when the last
    # token crosses a flag group
    filled, _ = fill_stream(compressed, decoded, stored_size, slack=min(scratch, 8))
    padding = stored_size - len(filled)
    exact = minimum_vc_lz_overlap_scratch(filled, stored_size, len(decoded))
    require(padding <= scratch and exact <= scratch, "cannot keep the retail scratch word (stream %d, filled %d, stored "
            "%d, padding %d, needs %d, retail %d)" % (len(compressed), len(filled), stored_size, padding, exact, scratch))
    rebuilt = template_span[:HEADER.size] + filled + bytes(padding)
    try:
        check_vc_lz_native(rebuilt[HEADER.size:], stored_size, scratch, decoded)
    except TxtrError:
        require(scratch != 0, "native check failed with no scratch")
        filled, _ = fill_stream(compressed, decoded, stored_size - 1, slack=0)
        padding = stored_size - len(filled)
        exact = minimum_vc_lz_overlap_scratch(filled, stored_size, len(decoded))
        require(padding <= scratch and exact <= scratch, "native-safe fill cannot keep the retail scratch word")
        rebuilt = template_span[:HEADER.size] + filled + bytes(padding)
        check_vc_lz_native(rebuilt[HEADER.size:], stored_size, scratch, decoded)
    back, info = decode_chunk(rebuilt, chunk)
    require(back == decoded and len(rebuilt) == len(template_span) and info.consumed_bytes == len(filled),
            "filled span failed its independent decode")
    return rebuilt


def _stream_facts(span):
    chunk = parse_chunks(span, allow_trailing=True)[0]
    require(chunk.kind == "TXTR" and chunk.compressed and chunk.end_offset == len(span), "not one compressed TXTR span")
    stream = span[chunk.body_offset:chunk.end_offset]
    system = bump._decompress_prefix(stream, chunk.output_size, chunk.system_bytes)
    texture = parse_texture(system, chunk)
    return chunk, system, texture, int.from_bytes(stream[4:8], "little"), stream[8]


def _job(job):
    """One distinct map: build its body, compress it once, fit it into every slot that takes it.
    job = (composed sha256, (RGBA bytes, shape), [(key, before span), ...]) -> [(key, after span, detail), ...]"""
    composed_sha, (data, shape), slots = job
    facts = [_stream_facts(span) for _key, span in slots]
    chunk, system, texture = facts[0][:3]
    for other in facts[1:]:
        require(other[1] == system, "slots of one map differ in their system buffer")
    rgba = np.frombuffer(data, np.uint8).reshape(shape)
    require(rgba.shape == (texture.height, texture.width, 4), "map size differs from the slot")
    require(sha(rgba.tobytes()) == composed_sha, "composed map differs from its pin")
    decoded = body(system, rgba, texture.mip_levels)
    require(len(decoded) == chunk.output_size, "mip chain does not fill the slot's allocation")
    streams = {}
    out = []
    for (key, span), (slot_chunk, _s, _t, tag, offset_bits) in zip(slots, facts):
        stored = slot_chunk.stored_size
        greedy = streams.get(("greedy", tag, offset_bits))
        if greedy is None:
            greedy = streams[("greedy", tag, offset_bits)] = compress_vc_lz(
                decoded, stream_tag=tag, offset_bits=offset_bits, verify_roundtrip=True)[0]
        encoder, stream = "greedy", greedy
        if len(greedy) > stored:
            encoder, stream = "optimal", streams.get(("optimal", tag, offset_bits))
            if stream is None:
                stream = streams[("optimal", tag, offset_bits)] = compress_optimal(decoded, stream_tag=tag,
                                                                                   offset_bits=offset_bits)
            require(len(stream) <= stored, "map needs %d bytes, more than its %d-byte span" % (len(stream), stored))
        out.append((key, fit(span, decoded, stream), dict(encoder=encoder, packed_bytes=len(stream), stored_size=stored)))
    return out


def workers(count=None):
    from . import nfl2k5_late_steps as late
    return count or min(8, late.worker_count(1 << 30))     # free memory bounds the helpers


def _pool_map(function, jobs, count):
    from . import nfl2k5_late_steps as late
    yield from late.ordered_map(function, jobs, count)


def kit_opening(row, torso, retail=None):
    """The collar opening derived from the kit's torso texture as the build holds it (or, for a ``retail_base`` row, the
    retail base sculpt's own opening from ``retail_maps``), checked against its pin."""
    if row.get("opening", OPENING_FROM_TORSO) == "retail_base":
        require(retail is not None and retail.get("opening") is not None,
                "%s: the retail base's collar opening is not available" % row["selector"])
        opening = retail["opening"]
    else:
        opening = collar_opening(torso)
    require(opening_sha256(opening) == row["opening_sha256"],
            "%s: the kit's collar opening is not the one its relief was drawn for (the kit's torso texture changed "
            "since the relief was made)" % row["selector"])
    return opening


def compose_maps(rows, spans, document, retail, torsos=None, *, count=None, progress=None):
    """{(selector, slot): before span} for the given rows, the retail maps (``retail_maps``, with the derived
    ``islands``) and each jersey kit's torso RGBA -> {(selector, slot): composed level-0 RGBA}: the base derived from
    the disc plus the shipped difference. Every collar opening and composed map is checked against its pin."""
    folder = art_folder(document)
    table = document["gauss_kernels"]
    masters = {name: read_art(folder, entry) for name, entry in document["masters"].items()}
    jersey = any(r["slot"] == "bump_jersey" for r in rows)
    island = jersey_islands_for(document, retail, folder) if jersey else None
    keys, jobs, base_of = {}, [], {}
    for row in rows:
        key = (row["selector"], row["slot"])
        if row["slot"] == "bump_jersey":
            opening = kit_opening(row, (torsos or {}).get(row["selector"]), retail)
            job_key = ("bump_jersey", row["opening_sha256"])
            payload = (retail["bump_jersey"], opening, island)
        elif row["slot"] == "bump_sleeve":
            job_key, payload = ("bump_sleeve",), retail["bump_sleeve"]
        else:
            before = _texture(spans[key])
            worked = [tuple(b) for b in row["worked"]]
            job_key = ("bump_pants", sha(before.tobytes()), repr(worked))
            payload = (before, worked)
        base_of[key] = job_key
        if job_key not in keys:
            keys[job_key] = len(jobs)
            jobs.append((row["slot"], table, payload))
    say = progress or (lambda message, done, total: None)
    say("The 2026 jersey relief: deriving %d base maps from the disc" % len(jobs), 0, len(jobs))
    bases = []
    for index, base in enumerate(_pool_map(_base_job, jobs, workers(count))):
        bases.append(base)
        say("The 2026 jersey relief: %d of %d base maps derived" % (index + 1, len(jobs)), index + 1, len(jobs))
    patches = {}
    out = {}
    for row in rows:
        key = (row["selector"], row["slot"])
        base = bases[keys[base_of[key]]]
        if row["slot"] in masters:
            difference = masters[row["slot"]]
        else:
            difference = np.zeros(base.shape, np.uint8)
        if row["patch"] is not None:
            entry = document["patches"][row["patch"]]
            if row["patch"] not in patches:
                patches[row["patch"]] = read_art(folder, entry)
            difference = compose(difference, patches[row["patch"]], (entry["x"], entry["y"]))
        composed = add_difference(base, difference)
        require(sha(composed.tobytes()) == row["composed_sha256"],
                "%s %s: the base derived from this disc plus the shipped difference is not the authored map" % key)
        out[key] = composed
    return out


def authored_map(document, row, retail, before_rgba=None, torso=None):
    """One slot's authored level-0 map outside a build (the Team Select card tools): the base derived from the retail
    maps (``retail_maps``) and, for a jersey, the kit's ``torso`` texture as the build holds it, or, for pants, from
    ``before_rgba`` (the slot's input map), plus the shipped difference; checked against its pin."""
    gauss = Kernels(document["gauss_kernels"])
    folder = art_folder(document)
    if row["slot"] == "bump_jersey":
        base = jersey_base(gauss, retail["bump_jersey"], kit_opening(row, torso, retail),
                           jersey_islands_for(document, retail, folder))
    elif row["slot"] == "bump_sleeve":
        base = sleeve_base(gauss, retail["bump_sleeve"])
    else:
        base = pants_base(gauss, before_rgba, [tuple(b) for b in row["worked"]])
    if row["slot"] in document["masters"]:
        difference = read_art(folder, document["masters"][row["slot"]])
    else:
        difference = np.zeros(base.shape, np.uint8)
    if row["patch"] is not None:
        entry = document["patches"][row["patch"]]
        difference = compose(difference, read_art(folder, entry), (entry["x"], entry["y"]))
    composed = add_difference(base, difference)
    require(sha(composed.tobytes()) == row["composed_sha256"], "%s %s: composed map differs from its pin" %
            (row["selector"], row["slot"]))
    return composed


def compile_slots(rows, spans, document=None, *, retail=None, torsos=None, count=None, progress=None):
    """{(selector, slot): before span} for the given document rows -> {(selector, slot): (after span, detail)}.
    Rows that take the same composed map share one compressed stream."""
    document = document or relief_b81u()
    composed = compose_maps(rows, spans, document, retail, torsos, count=count, progress=progress)
    groups, maps = {}, {}
    for row in rows:
        key = (row["selector"], row["slot"])
        groups.setdefault(row["composed_sha256"], []).append((key, spans[key]))
        maps[row["composed_sha256"]] = composed[key]
    jobs = [(digest, (maps[digest].tobytes(), maps[digest].shape), slots) for digest, slots in groups.items()]
    jobs.sort(key=lambda job: -sum(len(span) for _k, span in job[2]))
    say = progress or (lambda message, done, total: None)
    results = {}
    say("The 2026 jersey relief: packing %d distinct maps into %d slots" % (len(jobs), len(rows)), 0, len(jobs))
    for index, out in enumerate(_pool_map(_job, jobs, workers(count))):
        for key, span, detail in out:
            results[key] = (span, detail)
        say("The 2026 jersey relief: %d of %d maps packed" % (index + 1, len(jobs)), index + 1, len(jobs))
    return results


# -- the image ------------------------------------------------------------------------------------------------------

def _chunk_for(raw, index):
    for chunk in parse_chunks(raw, allow_trailing=True):
        if chunk.index == index:
            return chunk
    raise ValueError("2026 jersey relief: chunk %d absent" % index)


def state_of_digest(row, digest):
    """What a slot holds: ``after`` (this level), ``before`` (this step's input, or an earlier level of ours, which is
    taken on to this one) or ``other``."""
    if digest == row["after_sha256"]:
        return "after"
    return "before" if digest == row["before_sha256"] or digest in row.get("earlier_sha256", ()) else "other"


def state_of(row, raw):
    """("before" | "after" | "other", chunk, span) of one pinned slot in its package bytes."""
    chunk = _chunk_for(raw, row["chunk"])
    span = raw[chunk.offset:chunk.end_offset]
    if row["offset"] is None:       # b81-seamen: a composed classic kit; its layout follows its own art
        layout_ok = row["resource_size"] is None and len(span) == row["length"]
    else:
        # The kit's place, length and content are pinned. The package may be longer than on the original disc: the alternate
        # field pictures (nfl2k5_alt_fields) are appended behind its own chunks on a finished disc.
        layout_ok = (chunk.offset, len(span)) == (row["offset"], row["length"]) and len(raw) >= row["resource_size"]
    digest = sha(span) if layout_ok else None
    return state_of_digest(row, digest), chunk, span


def _kit_torso_identity(selector, jersey_row, raw, retail_torsos, studio_torsos, maps, strict):
    """Classify a kit's torso as ('retail' | 'studio_2026' | 'other', torso_rgba_or_None).

    Only the Studio's 2026 kit art gets the 2026 relief. A kit whose torso is byte-identical to retail keeps the whole
    of its own relief (jersey, sleeve and pants), and a kit whose torso is foreign/user art does the same. For a
    ``retail_base`` jersey row (Seahawks 26A0/26A4/26H0/26H4), the opening source is ``retail['opening']`` while the
    torso identity is still verified against the retail disc and the Studio 2026 torso pin."""
    opening_source = jersey_row.get("opening", OPENING_FROM_TORSO) if jersey_row is not None else OPENING_FROM_TORSO
    need_span = (selector in retail_torsos or selector in studio_torsos or opening_source == "retail_base")
    span_sha = sha(torso_span(raw)) if need_span else None
    if selector in retail_torsos and span_sha == retail_torsos[selector]:
        require(not strict, "%s: the kit's torso is the game's retail uniform, not the 2026 kit art" % selector)
        return "retail", None
    if selector in studio_torsos:
        if span_sha not in studio_torsos[selector]:
            require(not strict, "%s: the kit's torso texture is not the 2026 kit art its relief was drawn for" % selector)
            return "other", None
    elif opening_source == "retail_base":
        want = jersey_row.get("torso_sha256") if jersey_row is not None else None
        if want is None or span_sha != want:
            require(not strict, "%s: the kit's torso texture is not the 2026 kit art its relief was drawn for" % selector)
            return "other", None
    if jersey_row is None:
        return "studio_2026", None
    if opening_source == "retail_base":
        if maps is None or maps.get("opening") is None or opening_sha256(maps["opening"]) != jersey_row["opening_sha256"]:
            if strict:
                kit_opening(jersey_row, None, maps)
            return "other", None
        return "studio_2026", None
    torso = torso_rgba(raw)
    if opening_sha256(collar_opening(torso)) != jersey_row["opening_sha256"]:
        if strict:
            kit_opening(jersey_row, torso, maps)
        return "other", None
    return "studio_2026", torso


def art_digests(path, document=None, *, keep_washington=False):
    """{(selector, chunk): sha256} of every kit's torso and relief maps on a disc copy. The build takes it before its
    first uniform step, so the relief step can tell art that came in with the user's disc or project from a map one of
    the build's own steps left behind. {} for anything but a disc with kit packages."""
    document = document or relief_b81u()
    chunks = {}
    for row in document["slots"]:
        chunks.setdefault(row["selector"], {TORSO_CHUNK}).add(row["chunk"])
    out = {}
    try:
        with bump._Image.open(Path(path), writable=False) as image:
            index = bump._parsed_index(image)
            entries = {}
            for entry in index.entries:
                entries.setdefault(bump.logical_name_for(entry.name_id), []).append(entry)
            for selector in selectors(document, keep_washington=keep_washington):
                found = entries.get(selector + ".IFF", [])
                if len(found) != 1:
                    continue
                raw = image.read_segments(index.sub_extents(found[0], 0, found[0].size))
                try:
                    for chunk in parse_chunks(raw, allow_trailing=True):
                        if chunk.index in chunks[selector]:
                            out[selector, chunk.index] = sha(raw[chunk.offset:chunk.end_offset])
                except (ValueError, TxtrError):
                    continue                # a package only its owner can read: the step itself judges it
    except (ValueError, OSError):
        return {}
    return out


def studio_pants_digests():
    """sha256 of every pants map the Studio's own steps start from or write before the relief (the pants hem)."""
    from . import nfl2k5_pants_hem_2026 as hem
    try:
        rows = json.loads(hem.DATA.read_text(encoding="utf-8")).get("textures", [])
    except (OSError, ValueError):
        return frozenset()
    return frozenset(row[key] for row in rows if row.get("chunk") == PANTS_MAP_CHUNK
                     for key in ("before_sha256", "after_sha256") if row.get(key))


def apply_to_image(path, retail=None, *, strict=False, document=None, count=None, progress=None,
                   keep_washington=False, came_in=None, name="2026 jersey relief"):
    """Studio build step: the pinned bump spans only. ``retail`` is the user's retail disc (a path, or a callable
    returning one), read only when a slot is waiting at its input pin. Not strict, a slot holding anything but its
    pinned input (or its finished output) is left alone, a kit whose torso is not the Studio's 2026 art (the game's
    own retail uniform or a user's own art) keeps all of its own relief (jersey, sleeve and pants), and the whole step
    is left out when the retail disc does not hold the pinned maps; strict refuses both. Every write is read back.

    Nothing is skipped without a word: the receipt counts the maps (``maps_total``, ``maps_on_disc``) and the first
    ``user_notes`` line says the number, the next ones name every kit that keeps other art. ``came_in`` is
    ``art_digests`` of the copy before the build's first uniform step. With it, a map or a torso the step does not know
    counts as the user's own only when it came in unknown; otherwise one of the Studio's 2026 kits would stay without
    its fabric, and the build stops (``build_steps.OwnArtMissing``) before anything is written. It also stops when a
    map of such a kit cannot be compiled or written."""
    document = document or relief_b81u()
    try:
        with bump._Image.open(Path(path), writable=False) as source:
            index = bump._parsed_index(source)
            names = {bump.logical_name_for(e.name_id) for e in index.entries}
    except (ValueError, OSError):
        if strict:
            raise
        return _no_kits("other_image", came_in, name)
    wanted = selectors(document, keep_washington=keep_washington)
    absent = [s for s in wanted if s + ".IFF" not in names]
    if not strict and len(absent) == len(wanted):
        return _no_kits("other_uniform", came_in, name)
    if not strict and absent:
        return dict(state="other_uniform", written_spans=0, written_bytes=0, skipped_slots=[],
                    retail_kits_kept=[], changed_kits_kept=[], kits=[], **_left_whole(
                        document, keep_washington, name, progress, "this disc has no uniform package for %d of the kits (%s)"
                        % (len(absent), ", ".join(absent[:12]) + (", ..." if len(absent) > 12 else ""))))
    by_selector = {}
    for row in document["slots"]:
        by_selector.setdefault(row["selector"], []).append(row)
    written, written_bytes, skipped, todo, spans, places, kits, torsos = 0, 0, [], [], {}, {}, {}, {}
    retail_kept, changed_kept, unknown, foreign = [], [], [], []
    with bump._Image.open(Path(path), writable=True) as image:
        index = bump._parsed_index(image)
        entries = {}
        for entry in index.entries:
            entries.setdefault(bump.logical_name_for(entry.name_id), []).append(entry)
        # Preflight every slot before the first write, so a refusal leaves the image untouched.
        pending_kits = []
        for selector in wanted:
            found = entries.get(selector + ".IFF", [])
            require(len(found) == 1, selector + " kit package absent or duplicated")
            entry = found[0]
            raw = image.read_segments(index.sub_extents(entry, 0, entry.size))
            kit_pending = []
            with build_steps.resource(selector + ".IFF"):
                for row in by_selector[selector]:
                    state, chunk, span = state_of(row, raw)
                    kits.setdefault(selector, dict(selector=selector, written=[], kept=[], skipped=[]))
                    if state == "after":
                        kits[selector]["kept"].append(row["slot"])
                        continue
                    if state == "other":
                        require(not strict, "%s %s: unknown input hash" % (selector, row["slot"]))
                        skipped.append("%s:%s" % (selector, row["slot"]))
                        kits[selector]["skipped"].append(row["slot"])
                        unknown.append((selector, row))
                        continue
                    kit_pending.append((row, chunk, span))
            if kit_pending:
                pending_kits.append((selector, entry, raw, kit_pending))
        maps, retail_torsos, studio_torsos = None, {}, {}
        if pending_kits:
            need_retail_base = any(row["base"] == "retail"
                                   for _s, _e, _raw, kit_pending in pending_kits
                                   for row, _chunk, _span in kit_pending)
            source = None
            if need_retail_base:
                source = retail() if callable(retail) else retail
                # b81-retail-free-art (review F7): a wrong or missing retail disc leaves the relief out, never
                # silently: the build's optional-step wrapper restores the copy and puts this sentence in the
                # build report (a strict build stops on it)
                problems = []
                maps = retail_maps(document, source, problems) if source is not None else None
                if maps is None:
                    kept = sum(len(k["kept"]) for k in kits.values())
                    waiting = [s for s, *_ in pending_kits]
                    raise ValueError("2026 jersey relief left out (%d of %d maps are on the disc): the base it is drawn on comes from your retail "
                                     "ESPN NFL 2K5 disc, and "
                                     % (kept, sum(len(by_selector[s]) for s in wanted)) + (problems[0] if problems else "no retail disc was given")
                                     + ". %s the relief they had%s." % (
                                         ("All %d kits keep" % len(waiting), "") if len(waiting) == len(wanted) else
                                         ("These kits keep", ": " + ", ".join(waiting))))
            elif retail is not None and document.get("bases"):
                try:
                    source = retail() if callable(retail) else retail
                except (ValueError, OSError):
                    source = None
            retail_torsos = (retail_torso_digests(source, [s for s, *_ in pending_kits], maps=maps)
                             if source is not None else {})
            studio_torsos = studio_torso_digests(document)
            for selector, entry, raw, kit_pending in pending_kits:
                jersey_row = next((r for r in by_selector[selector] if r["slot"] == "bump_jersey"), None)
                with build_steps.resource(selector + ".IFF"):
                    identity, torso = _kit_torso_identity(selector, jersey_row, raw, retail_torsos, studio_torsos,
                                                          maps, strict)
                if identity == "retail":
                    for row, _chunk, _span in kit_pending:
                        skipped.append("%s:%s" % (selector, row["slot"]))
                        kits[selector]["skipped"].append(row["slot"])
                    retail_kept.append(selector)
                    continue
                if identity == "other":
                    for row, _chunk, _span in kit_pending:
                        skipped.append("%s:%s" % (selector, row["slot"]))
                        kits[selector]["skipped"].append(row["slot"])
                    changed_kept.append(selector)
                    foreign.append((selector, [row["slot"] for row, _chunk, _span in kit_pending]))
                    continue
                if torso is not None:
                    torsos[selector] = torso
                for row, chunk, span in kit_pending:
                    key = (selector, row["slot"])
                    todo.append(row)
                    spans[key] = span
                    places[key] = (entry, chunk.offset)
        if came_in is not None:
            _require_own_kits_dressed(unknown, foreign, retail_kept, came_in, retail_torsos, studio_torsos, name)
        try:
            if todo:
                results = compile_slots(todo, spans, document, retail=maps, torsos=torsos, count=count, progress=progress)
                for row in todo:
                    key = (row["selector"], row["slot"])
                    new, _detail = results[key]
                    require(len(new) == len(spans[key]) and new[:HEADER.size] == spans[key][:HEADER.size],
                            "%s %s: wrapper or span size changed" % key)
                    require(sha(new) == row["after_sha256"], "%s %s: Studio compile differs from its output pin" % key)
                for row in todo:
                    key = (row["selector"], row["slot"])
                    new = results[key][0]
                    entry, offset = places[key]
                    segments = index.sub_extents(entry, offset, len(new))
                    image.write_segments(segments, new)
                    require(image.read_segments(segments) == new, "written span read-back differs")
                    written += 1
                    written_bytes += len(new)
                    kits[row["selector"]]["written"].append(row["slot"])
        except (ValueError, OSError, TxtrError) as exc:
            if came_in is None or build_steps.is_cancel(exc):
                raise
            raise build_steps.OwnArtMissing(
                "%s: %d maps of the Studio's own 2026 uniforms could not be made (%s). Nothing was written to your "
                "chosen output." % (name, len(todo), exc)) from exc
    nothing_known = skipped and not written and not any(k["kept"] for k in kits.values())
    total = sum(len(by_selector[s]) for s in wanted)
    on_disc = written + sum(len(k["kept"]) for k in kits.values())
    receipt = dict(state="other_uniform" if nothing_known else "applied", written_spans=written,
                   written_bytes=written_bytes, skipped_slots=skipped,
                   retail_kits_kept=retail_kept, changed_kits_kept=changed_kept,
                   maps_total=total, maps_on_disc=on_disc, kits=list(kits.values()))
    notes = [_count_line(name, on_disc, total, len(wanted))]
    if retail_kept:
        notes.append("%s: %d of the game's own uniforms, left as %s: %s."
                     % (name, len(retail_kept), "it is" if len(retail_kept) == 1 else "they are", ", ".join(retail_kept)))
    if changed_kept:
        notes.append("%s: %d kit%s whose art you changed, left as %s: %s."
                     % (name, len(changed_kept), "" if len(changed_kept) == 1 else "s",
                        "it is" if len(changed_kept) == 1 else "they are", ", ".join(changed_kept)))
    own_maps = {}
    for selector, row in unknown:
        if selector not in retail_kept and selector not in changed_kept:
            own_maps.setdefault(selector, []).append(SLOT_WORDS[row["slot"]])
    if own_maps:
        notes.append("%s: %d kit%s with a bump map that is not this version's (your own or an older beta's), which stays: %s."
                     % (name, len(own_maps), "" if len(own_maps) == 1 else "s",
                        ", ".join("%s (%s)" % (s, ", ".join(words)) for s, words in own_maps.items())))
    if notes:
        receipt["user_notes"] = notes
        if progress is not None:
            for note in notes:
                progress(note, 0, 0)
    return receipt


SLOT_WORDS = {"bump_jersey": "jersey", "bump_sleeve": "sleeves", "bump_pants": "pants"}


def _count_line(name, on_disc, total, kits):
    return "%s: %d of %d maps are on the disc (%d kits)." % (name, on_disc, total, kits)


def _no_kits(state, came_in, name):
    """Receipt for a file without any uniform package: nothing to dress, nothing to report (``maps_total`` 0). When the
    kits were there before the build's first uniform step, their loss is a fault of ours and stops the build."""
    if came_in:
        raise build_steps.OwnArtMissing("%s: the uniforms of this disc can no longer be read after the build's earlier "
                                        "steps. Nothing was written to your chosen output." % name)
    return dict(state=state, written_spans=0, written_bytes=0, skipped_slots=[], retail_kits_kept=[],
                changed_kits_kept=[], maps_total=0, maps_on_disc=0, kits=[])


def _left_whole(document, keep_washington, name, progress, why):
    """Count and sentence for a disc the step cannot dress at all."""
    wanted = set(selectors(document, keep_washington=keep_washington))
    total = sum(row["selector"] in wanted for row in document["slots"])
    note = _count_line(name, 0, total, len(wanted)) + " Every kit keeps the relief it had: " + why + "."
    if progress is not None:
        progress(note, 0, 0)
    return dict(maps_total=total, maps_on_disc=0, user_notes=[note])


def _require_own_kits_dressed(unknown, foreign, retail_kept, came_in, retail_torsos, studio_torsos, name):
    """Stop when a map of the Studio's own 2026 kits would stay without the new fabric. ``unknown``: (selector, row) of
    maps that are no input pin; ``foreign``: (selector, slots) of kits whose torso is not known.

    What came in decides (``came_in``: the copy before the build's first uniform step). A torso or a map nobody knows
    that was there from the start is the user's, whatever a later step did to it. One that came in as the game's or the
    Studio's own and is unknown now was changed by one of the build's steps: that is our fault."""
    def users_torso(selector):
        digest = came_in.get((selector, TORSO_CHUNK))
        return (digest is not None and digest != retail_torsos.get(selector)
                and digest not in studio_torsos.get(selector, ()))

    changed = {selector: users_torso(selector) for selector, _slots in foreign}
    missing = ["%s %s" % (selector, SLOT_WORDS[slot]) for selector, slots in foreign
               if not changed[selector] for slot in slots]
    pants = studio_pants_digests() if unknown else frozenset()
    for selector, row in unknown:
        if selector in retail_kept or changed.get(selector):
            continue
        digest = came_in.get((selector, row["chunk"]))
        if digest is None or digest in pants or state_of_digest(row, digest) != "other":
            missing.append("%s %s" % (selector, SLOT_WORDS[row["slot"]]))
    if missing:
        raise build_steps.OwnArtMissing(
            "%s: %d map%s of the Studio's own 2026 uniforms would stay without the new fabric: %s. This is a fault in "
            "the Studio, not in your files. Nothing was written to your chosen output."
            % (name, len(missing), "" if len(missing) == 1 else "s",
               ", ".join(missing[:20]) + (", and %d more" % (len(missing) - 20) if len(missing) > 20 else "")))


def apply_relief_classic(path, retail=None, *, strict=False, progress=None):
    """b81-seamen: the classic Seamen kits' relief, after the b81u relief: pinned spans only. A build without the
    classic kits reads "other_uniform" and writes nothing."""
    return apply_to_image(path, retail, strict=strict, document=relief_classic(), progress=progress,
                          name="Classic Seamen jersey relief")


def apply_relief_b81u(path, retail=None, *, strict=False, progress=None, keep_washington=False, came_in=None):
    """Studio uniform finish pass for the b81-uniforms relief, after the uniform pass numbers: pinned spans only.
    ``retail``: the user's retail disc (path or callable), where the jersey and sleeve bases come from."""
    return apply_to_image(path, retail, strict=strict, document=relief_b81u(), progress=progress,
                          keep_washington=keep_washington, came_in=came_in)
