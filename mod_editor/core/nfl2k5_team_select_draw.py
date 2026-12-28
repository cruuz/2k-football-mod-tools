"""Team Select's large helmets and uniforms, worked out from the uniform files of the disc being built.

No finished picture ships. ``data/nfl2k5_team_select/tables.bin`` says for every point of the picture which part of the player or
helmet is seen there, which point of its texture lies on it and how bright it is; the textures come from the disc. So a picture
always shows the uniform that is on that disc, somebody's own one too. ``tools/team_select/bake`` makes the tables."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
import lzma
import os
from pathlib import Path
import struct
import threading
import zlib

import numpy as np
from PIL import Image, ImageFilter

DATA = Path(__file__).resolve().parents[2] / "data/nfl2k5_team_select"
SCHEMA = "nfl2k5-team-select-tables/1"
# every club wears the number of one of its men of this season
NUMBERS = {0: 85, 1: 7, 2: 8, 3: 17, 4: 4, 5: 18, 6: 9, 7: 88, 8: 10, 9: 97, 10: 10, 11: 28, 12: 16, 13: 15, 14: 28, 15: 18, 16: 10, 17: 12,
           18: 1, 19: 5, 20: 89, 21: 1, 22: 90, 23: 12, 24: 10, 25: 85, 26: 11, 27: 6, 28: 1, 29: 5, 30: 21, 37: 7}
OTHER_NUMBER = 12
CLUBS = (*range(31), 37)                                                    # they choose between uniforms: a wide helmet and the whole uniform
STYLES = 16
JERSEY, PANTS, SLEEVE, HELMET = 1, 2, 3, 12                                # chunks of a uniform file
CHEST_DIGIT, ARM_DIGIT = 13, 33                                             # chunk of the 0
MARK_FAR = 24                                                               # of 255, mean over the mark: a changed texture still wears it. Other clubs' marks: 31 and more
TO_LINEAR = np.where(np.arange(256) / 255 <= 0.04045, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + 0.055) / 1.055) ** 2.4).astype(np.float32)
_STEPS = np.arange(65536) / 65535
TO_PICTURE = (np.where(_STEPS <= 0.0031308, _STEPS * 12.92, 1.055 * _STEPS ** (1 / 2.4) - 0.055) * 255).astype(np.float32)


def require(ok, message):
    if not ok:
        raise ValueError(f"Team Select's pictures: {message}")


@lru_cache(maxsize=1)
def tables():
    doc = json.loads((DATA / "tables.json").read_text(encoding="utf-8"))
    raw = (DATA / "tables.bin").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == doc["sha256"], "tables.bin is not the one of this version")
    return doc, raw


@lru_cache(maxsize=32)
def table(name):
    """The sample points of one view: their places in the picture (two per point across), part, u, v, light, gloss."""
    doc, raw = tables()
    row = {}
    for key, at in doc["tables"][name].items():
        data = np.frombuffer(lzma.decompress(raw[at["offset"]:at["offset"] + at["size"]]), np.uint8)
        if at["type"] == "uint8":
            row[key] = np.cumsum(data, dtype=np.uint8)
        else:
            row[key] = np.cumsum(data.reshape(2, -1).T.copy().view(np.uint16).ravel(), dtype=np.uint16)
        require(len(row[key]) == at["count"], f"{name} is damaged")
    x0, y0, x1, y1 = doc["boxes"]["helmet" if name.startswith("helmet") else "body_" + name.split("_")[1]]
    w, h = 2 * (x1 - x0), y1 - y0
    light, gloss = ((row[k].astype(np.float32) / 4095) ** 2 * top for k, top in (("light", 4.0), ("gloss", 16.0)))
    return dict(size=(w, h), at=np.flatnonzero(np.unpackbits(row["seen"], count=w * h)).astype(np.int32), part=row["part"],
                u=row["u"].astype(np.float32) / 21845 - 1, v=row["v"].astype(np.float32) / 21845 - 1, light=light, gloss=gloss)


def linear(rgba):
    out = rgba.astype(np.float32) / 255
    out[..., :3] = TO_LINEAR[rgba[..., :3]]
    return out


@lru_cache(maxsize=64)
def spots(name, part, h, w, clip=False):
    """Where the points of one part lie in a texture of this size: the four neighbours' places and their shares. A texture repeats
    outside itself; with ``clip`` it is clear there."""
    row = table(name)
    m = row["part"] == part
    x, y = row["u"][m] * w - 0.5, (1 - row["v"][m]) * h - 0.5
    ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = x - ix, y - iy
    out = []
    for cx, cy, share in ((ix, iy, (1 - fx) * (1 - fy)), (ix + 1, iy, fx * (1 - fy)), (ix, iy + 1, (1 - fx) * fy), (ix + 1, iy + 1, fx * fy)):
        if clip:
            share = share * ((cx >= 0) & (cx < w) & (cy >= 0) & (cy < h))
        out.append(((cy % h) * w + cx % w, share.astype(np.float32)[:, None]))
    return m, out


def sample(texture, neighbours):
    """The texture (linear, h x w x channels) at those places."""
    flat = texture.reshape(-1, texture.shape[2])
    out = 0
    for at, share in neighbours:
        out = out + np.take(flat, at, axis=0) * share
    return out


def soften(a, side):
    """Each point takes a share of its neighbours above, below (a quarter) and beside it."""
    out = a * .5
    out[1:] += a[:-1] * .25
    out[:-1] += a[1:] * .25
    wide = out * (1 - 2 * side)
    wide[:, 1:] += out[:, :-1] * side
    wide[:, :-1] += out[:, 1:] * side
    return wide


def picture(size, at, colour):
    """RGBA picture from linear colours of the sample points; two of them lie side by side in every point."""
    w, h = size
    half = np.zeros((h * (w // 2), 4), np.float32)
    for beside in (0, 1):
        m = at % 2 == beside
        spot = at[m] // 2
        half[spot, :3] += colour[m] / 2
        half[spot, 3] += .5
    half = soften(half.reshape(h, w // 2, 4), .1)
    alpha = half[..., 3]
    some = np.flatnonzero(alpha > 0)
    share = alpha.ravel()[some]
    out = np.zeros((h * (w // 2), 4), np.float32)
    rgb = half.reshape(-1, 4)[some, :3] * (65535 / share)[:, None]
    out[some, :3] = TO_PICTURE[np.minimum(rgb, 65535).astype(np.uint16)]
    out[some, 3] = share * 255
    return out.reshape(h, w // 2, 4)


def squeeze(image, w, h):
    """The picture (float, 0 to 255) at the size of the game's texture."""
    a = image.astype(np.float32)
    a[..., :3] *= a[..., 3:] / 255
    out = np.dstack([np.asarray(Image.fromarray(a[..., i]).resize((w, h), Image.LANCZOS)) for i in range(4)])
    out[..., :3] /= np.maximum(out[..., 3:], 1) / 255
    return np.clip(out + .5, 0, 255).astype(np.uint8)


def kit_name(kit):
    """29H0 -> h29_0, as the game names a kit's pictures"""
    return f"{kit[2].lower()}{kit[:2]}_{int(kit[3:])}"


class Uniform:
    """The parts of one uniform file that a picture needs, read when they are asked for."""

    def __init__(self, package):
        from tools.nfl_txtr import parse_chunks
        self.package, self.chunks = package, parse_chunks(package)
        body = self.chunks[0].body_offset
        self.arm = struct.unpack_from("<I", package, body + 0x38)[0]
        mask = struct.unpack_from("<I", package, body + 0x30)[0]
        self.mask = (mask >> 16 & 255, mask >> 8 & 255, mask & 255)

    def texture(self, index):
        from . import nfl2k5_kit_fixes_2026 as fixes
        chunk = self.chunks[index]
        chunk, decoded, textures = fixes.native_textures(self.package[chunk.offset:chunk.end_offset], "tset" if chunk.kind == "TSET" else "txtr")
        return fixes.read_palette(decoded, chunk, textures[0])[fixes.read_planes(decoded, chunk, textures[0])[0]].astype(np.uint8)


def uniform(kit, side, number):
    """256 x 256 RGBA: the player of a uniform file from the neck to above the knee, home (H) or visitors (A)."""
    base = table(f"body_{side}")
    colour = np.empty((len(base["at"]), 3), np.float32)
    for part, chunk in ((1, JERSEY), (2, SLEEVE), (3, PANTS)):
        texture = TO_LINEAR[kit.texture(chunk)[..., :3]]
        m, near = spots(f"body_{side}", part, *texture.shape[:2])
        colour[m] = sample(texture, near) * base["light"][m, None] + base["gloss"][m, None]
    arm = kit.arm if 1 <= kit.arm <= 4 else 0
    name = f"number_{side}_{arm}_{1 if number < 10 else 2}"
    worn = table(name)
    where = np.searchsorted(base["at"], worn["at"]).clip(0, len(base["at"]) - 1)
    inside = base["at"][where] == worn["at"]
    for part, chunk in ((1, CHEST_DIGIT + number // 10), (2, CHEST_DIGIT + number % 10), (3, ARM_DIGIT + number // 10), (4, ARM_DIGIT + number % 10)):
        if (worn["part"] == part).any():
            texture = linear(kit.texture(chunk))
            m, near = spots(name, part, *texture.shape[:2], clip=True)
            got = sample(texture, near)
            a, spot = got[:, 3:] * inside[m, None], where[m]
            colour[spot] = colour[spot] * (1 - a) + (got[:, :3] * worn["light"][m, None] + worn["gloss"][m, None]) * a
    return squeeze(picture(base["size"], base["at"], colour), 256, 256)


def around(plane, pick):
    """The smallest or largest value (``pick``) of the 7 x 7 points around each one."""
    for axis in (0, 1):
        a = np.moveaxis(np.pad(plane, [(3, 3) if i == axis else (0, 0) for i in (0, 1)], "edge"), axis, 0)
        two = pick(a[:-1], a[1:])
        four = pick(two[:-2], two[2:])
        plane = np.moveaxis(pick(four[:-3], four[3:]), 0, axis)
    return plane


def smooth(rgba):
    """A helmet's texture four times larger, same colours and shapes, with even edges instead of steps."""
    h, w = rgba.shape[:2]
    planes = []
    for c in range(3):
        big = Image.fromarray(np.pad(rgba[..., c], 4, "edge")).resize((4 * w + 32, 4 * h + 32), Image.BICUBIC)
        soft = big.filter(ImageFilter.GaussianBlur(2.1))
        wide = np.asarray(soft.filter(ImageFilter.GaussianBlur(3.0))).astype(np.int16)
        out = np.asarray(soft).astype(np.int16)
        out += (out - wide) * 3 // 5
        plane = np.asarray(big)
        out = np.clip(out, around(plane, np.minimum), around(plane, np.maximum))
        planes.append(out[16:16 + 4 * h, 16:16 + 4 * w].astype(np.uint8))
    return np.dstack(planes)


@lru_cache(maxsize=1)
def marks():
    """The clubs' official marks for the large helmets: {kits: {kit: [[start of the texture's SHA-256, number]]}, marks: [row]} and
    the packed pieces."""
    doc = json.loads((DATA / "marks.json").read_text(encoding="utf-8"))
    raw = (DATA / "marks.bin").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == doc["sha256"], "marks.bin is not the one of this version")
    return doc, raw


def pack_mark(where, rgb):
    """(box, bytes) of the pieces ``where`` (h x w bool) of a large helmet texture."""
    ys, xs = np.nonzero(where)
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    m, c = where[y0:y1, x0:x1], rgb[y0:y1, x0:x1] & 0xFC                    # the game's block format keeps 5 or 6 bits anyway
    c |= c >> 6
    c[~m] = 0
    data = np.packbits(m).tobytes() + np.diff(c, axis=1, prepend=np.uint8(0)).transpose(2, 0, 1).tobytes()
    return [x0, y0, x1, y1], lzma.compress(data, preset=6)


def mark(number):
    """(x0, y0, x1, y1), where it covers, its colours"""
    doc, raw = marks()
    row = doc["marks"][number]
    x0, y0, x1, y1 = row["box"]
    h, w = y1 - y0, x1 - x0
    data = np.frombuffer(lzma.decompress(raw[row["offset"]:row["offset"] + row["size"]]), np.uint8)
    bits = (h * w + 7) // 8
    return row["box"], np.unpackbits(data[:bits], count=h * w).reshape(h, w).astype(bool), np.cumsum(data[bits:].reshape(3, h, w).transpose(1, 2, 0), axis=1, dtype=np.uint8)


def cells(rgb, where):
    """Mean colour of every 16 x 16 cell that is at least half covered."""
    h, w = rgb.shape[0] // 16 * 16, rgb.shape[1] // 16 * 16
    m = where[:h, :w].reshape(h // 16, 16, w // 16, 16).astype(np.float32)
    count = m.sum((1, 3))
    c = rgb[:h, :w].reshape(h // 16, 16, w // 16, 16, 3).astype(np.float32)
    return (c * m[..., None]).sum((1, 3))[count >= 128] / count[count >= 128][:, None]


def with_mark(large, number, sure=False):
    """The large texture with the official mark; None when this helmet wears something else there (somebody's own), unless ``sure``."""
    (x0, y0, x1, y1), where, rgb = mark(number)
    under = large[y0:y1, x0:x1]
    if not sure:
        far = np.abs(cells(under, where) - cells(rgb, where)).max(-1, initial=0)
        if not len(far) or far.mean() > MARK_FAR:
            return None
    out = large.copy()
    out[y0:y1, x0:x1][where] = rgb[where]
    return out


def helmet(texture, mask, side, w, h):
    """w x h RGBA: a helmet with this large texture (rgb) and face mask colour, seen from the home (H) or visitors' (A) side."""
    base = table(f"helmet_{side}")
    colour = np.empty((len(base["at"]), 3), np.float32)
    shell, near = spots(f"helmet_{side}", 1, *texture.shape[:2])
    colour[shell] = sample(TO_LINEAR[texture], near)
    colour[~shell] = TO_LINEAR[np.array(mask, np.uint8)]
    colour = colour * base["light"][:, None] + base["gloss"][:, None]
    return squeeze(picture(base["size"], base["at"], colour), w, h)


def _to565(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((r * 31 + 127) // 255 << 11) | ((g * 63 + 127) // 255 << 5) | ((b * 31 + 127) // 255)


def _palette(c0, c1):
    def rgb(c):
        r, g, b = c >> 11, (c >> 5) & 63, c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1)
    a, b = rgb(c0), rgb(c1)
    four = (c0 > c1)[:, None]
    return np.stack([a, b, np.where(four, (2 * a + b) // 3, (a + b) // 2), np.where(four, (a + 2 * b) // 3, 0)], 1)


def _colors(px):
    """Color blocks of n x 16 x 3 points. The encoder of nfl2k5_player_heads, byte for byte, without that module's many parts."""
    px = px.astype(np.int64)
    d = px * 16 - px.sum(1, keepdims=True)
    cov = np.einsum("bpi,bpj->bij", d, d)
    v = np.take_along_axis(cov, np.argmax(cov[:, [0, 1, 2], [0, 1, 2]], 1)[:, None, None].repeat(3, 2), 1)[:, 0]
    for _ in range(6):
        v = v * 1024 // np.maximum(np.abs(v).max(1, keepdims=True), 1)
        v = np.einsum("bij,bj->bi", cov, v)
    v = v * 1024 // np.maximum(np.abs(v).max(1, keepdims=True), 1)
    t = np.einsum("bpi,bi->bp", d, v)
    lo = np.take_along_axis(px, t.argmin(1)[:, None, None].repeat(3, 2), 1)[:, 0]
    hi = np.take_along_axis(px, t.argmax(1)[:, None, None].repeat(3, 2), 1)[:, 0]
    best = None
    for inset in (0, 1, 2):
        a, b = _to565((hi * (16 - inset) + lo * inset) // 16), _to565((lo * (16 - inset) + hi * inset) // 16)
        c0, c1 = np.maximum(a, b), np.minimum(a, b)
        pal = _palette(c0, c1).astype(np.int64)
        err = ((px[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)
        err[c0 == c1, :, 1:] = 1 << 40
        index = err.argmin(-1)
        total = err.min(-1).sum(1)
        if best is None:
            best = [total, c0, c1, index]
        else:
            use = total < best[0]
            best = [np.where(use, total, best[0]), np.where(use, c0, best[1]), np.where(use, c1, best[2]),
                    np.where(use[:, None], index, best[3])]
    _t, c0, c1, index = best
    bits = (index.astype(np.uint32) << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    out = np.empty((len(c0), 2), "<u4")
    out[:, 0] = c0.astype(np.uint32) | (c1.astype(np.uint32) << 16)
    out[:, 1] = bits
    return out.view(np.uint8).reshape(-1, 8)


def dxt5(rgba):
    """The game's block format, h x w a multiple of 4. Under (almost) clear points the colors next to them run on, so no dark rim shows."""
    h, w = rgba.shape[:2]
    a, rgb = rgba[..., 3].astype(np.int32), rgba[..., :3].astype(np.int32)
    known = a > 32                                                          # an almost clear point must not color its whole block
    own, rgb = rgb, rgb * known[..., None]
    for _ in range(4):
        total, count = np.zeros_like(rgb), np.zeros_like(a)
        for to, of in (((slice(1, None),), (slice(None, -1),)), ((slice(None, -1),), (slice(1, None),)),
                       ((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
            total[to] += rgb[of]
            count[to] += known[of]
        new = ~known & (count > 0)
        rgb[new] = total[new] // count[new][:, None]
        known = known | new
    rgb = np.where(known[..., None], rgb, own)
    px = a.reshape(h // 4, 4, w // 4, 4).swapaxes(1, 2).reshape(-1, 16)
    out = np.zeros((len(px), 16), np.uint8)
    some = np.flatnonzero(px.max(1) > 0)                                    # blocks with nothing in them stay zero
    cells = rgb.reshape(h // 4, 4, w // 4, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3)[some].astype(np.uint8)
    out[some, 8:] = _colors(cells)
    px = px[some]
    hi, lo = px.max(1), px.min(1)
    steps = np.stack([hi, lo] + [((7 - i) * hi + i * lo) // 7 for i in range(1, 7)], 1)
    index = np.abs(px[:, :, None] - steps[:, None, :]).argmin(-1).astype(np.uint64)
    bits = (index << (3 * np.arange(16, dtype=np.uint64))).sum(1, dtype=np.uint64)
    out[some, 0], out[some, 1] = hi, lo
    out[some, 2:8] = bits.astype("<u8").view(np.uint8).reshape(-1, 8)[:, :6]
    return out.tobytes()


def kits_of(source):
    """Every uniform file of the disc: 00A0 to 99H15."""
    from . import nfl2k5_moment_kits as kits
    return [kit for club in range(100) for side in "AH" for style in range(STYLES)
            if source.has(kits.selector_name(kit := f"{club:02d}{side}{style}"))]


@lru_cache(maxsize=24)
def _large(raw, listed):
    """Home and visitors mostly wear the same helmet: enlarged once."""
    side = int((len(raw) // 3) ** .5)
    large, digest = smooth(np.frombuffer(raw, np.uint8).reshape(side, side, 3)), hashlib.sha256(raw).hexdigest()
    for known, number in listed:
        if digest.startswith(known):
            return with_mark(large, number, sure=True)
    for _known, number in listed:
        marked = with_mark(large, number)
        if marked is not None:
            return marked
    return large


def large_texture(kit, texture):
    """The helmet's texture enlarged, with the club's official mark where the disc's texture shows that mark."""
    return _large(texture.tobytes(), tuple(map(tuple, marks()[0]["kits"].get(kit, ()))))


def workers():
    """Threads: each needs about 150 MB while it draws."""
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def draw_all(source, progress=None):
    """(clubs, pictures, left out): {kit: number of its wide helmet}; {archive: {name: blocks}}; {kit: reason} for files that cannot
    be drawn (the page shows the game's own card there). ``source`` reads uniform files by name."""
    from . import nfl2k5_moment_kits as kits
    pictures, clubs, bad, number, lock = {"helmets": {}, "kits": {}}, {}, {}, {}, threading.Lock()
    listed = kits_of(source)

    def one(kit):
        club, side = int(kit[:2]), kit[2]
        try:
            with lock:                                                      # one reader of the disc
                package = source.get(kits.selector_name(kit))
            worn = Uniform(package)
            texture = worn.texture(HELMET)[..., :3]
            wide = club in CLUBS
            key = (hashlib.sha256(texture.tobytes()).digest(), worn.mask, side) if wide else kit
            with lock:                                                      # equal helmets are drawn once
                first = key not in number
                if first:
                    number[key] = kit
            out = []
            if first:
                size = (512, 256) if wide else (256, 256)
                out.append(("big" if wide else "helm", dxt5(helmet(large_texture(kit, texture), worn.mask, side, *size))))
            if wide:
                out.append(("unif", dxt5(uniform(worn, side, NUMBERS.get(club, OTHER_NUMBER)))))
            return kit, key, out, ""
        except (ValueError, IndexError, KeyError, struct.error, zlib.error) as exc:
            return kit, None, [], str(exc) or type(exc).__name__

    keys, wides = {}, {}
    with ThreadPoolExecutor(workers()) as pool:
        for n, (kit, key, out, problem) in enumerate(pool.map(one, listed)):
            if progress and n % 20 == 0:
                progress(n, len(listed))
            if problem:
                bad[kit] = problem
                continue
            keys[kit] = key
            for word, blocks in out:
                if word == "big":
                    wides[key] = blocks
                else:
                    pictures["kits"][f"{word}_{kit_name(kit)}"] = blocks
    order = {key: n for n, key in enumerate(key for kit, key in keys.items() if number.get(key) == kit and key in wides)}
    for key, n in order.items():
        pictures["helmets"][f"big_{n}"] = wides[key]
    for kit, key in keys.items():
        if key in order:
            clubs[kit] = order[key]
    return clubs, pictures, bad
