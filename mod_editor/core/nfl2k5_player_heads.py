"""Own heads for many players: skin textures (f, h, n) and the head shape (s) under each player's photo id.

The game picks a head by the roster record's photo id: ``f<id>`` from the FaceTextures registry (igface2.iff/.cdf),
``s<id>`` from the FaceShapes registry (shapes.iff/.cdf) in play, and ``pf<id>.iff`` (h, n, s) in close-ups. A player
without them falls back to one of 42 shared heads. This module writes all four for any number of ids in one pass.

A SHAP resource is a list of (0, crc32(utf-16le slider name), weight) triples closed by a type 3 entry; the sliders are
the 38 morph channels of hi_head. Everything built here is read back before it is written.
"""
from __future__ import annotations

import hashlib
import json
import struct
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

SHAPE_RECORD, SHAPE_CDF = "shapes.iff", "shapes.cdf"
SHAPE_SLOT = 512
SHAPE_LIST_AT = 76          # first entry, from the start of the 32-byte resource header
SHAPE_MAX = 35              # entries that still fit a 512-byte registry slot
SHAPE_TEMPLATE = "9001"
FILLER_NAME = "b81_heads_end.bin"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_player_heads"
PROSPECT_DIR = ROOT / "data" / "nfl2k5_prospect_heads"      # the made-up draft faces: the same bank format
SCHEMA = "nfl2k5_player_heads/v1"
LABEL = UI_LABEL = "Player likeness (real 2026 faces)"
BLOCK_ROWS = 64             # 256 texels in 4 x 4 blocks


class PlayerHeadsError(ValueError):
    """A layout that is not the expected one, or a failed read-back."""


def require(ok: object, message: str) -> None:
    if not ok:
        raise PlayerHeadsError(message)


def slider_hash(name: str) -> int:
    return zlib.crc32(name.encode("utf-16-le")) & 0xFFFFFFFF


def _object_head(magic: bytes, name: str) -> tuple[bytes, int]:
    """(object header + padded name, offset of what follows): both pointers are relative to their own field, plus one."""
    text = name.encode("utf-16-le") + b"\0\0"
    text = text.ljust((len(text) + 3) & ~3, b"\0")
    body = 20 + len(text)
    return magic + struct.pack("<IIII", 0x11, body - 8 + 1, 0, 0) + text, body


def object_name(resource: bytes) -> str:
    """The name inside an uncompressed TXTR or SHAP resource (32-byte resource header included)."""
    at = resource.index(resource[:4], 32)
    start = at + 4 + struct.unpack_from("<I", resource, at + 4)[0] - 1
    end = start
    while resource[end:end + 2] != b"\0\0":
        end += 2
    return resource[start:end].decode("utf-16-le")


def shape_entries(resource: bytes) -> list[tuple[int, float]]:
    base = resource.index(b"SHAP", 32)
    out, at = [], base + 8 + struct.unpack_from("<I", resource, base + 8)[0] - 1
    while True:
        require(at + 12 <= len(resource), "the shape list has no end")
        kind, key, weight = struct.unpack_from("<IIf", resource, at)
        if kind == 3:
            return out
        require(kind == 0, f"unknown shape entry type {kind}")
        out.append((key, weight))
        at += 12


BAND_FLAT = ("GL_HAIRLINE_HIGH", "GL_HAIRLINE_LOW", "GL_FACE_FLATTOP")


HAIR_FLAT = ("afro", "afro_brown", "afro_short", "twists", "high_curls", "high_curls_black", "high_knot",
             "high_knot_brown", "wavy_dirty_blond", "wavy_brown", "wavy_deep_brown", "loose_waves_brown",
             "loose_waves_dark_brown", "ringlets_black")  # pieces a raised scalp swallows (more than 2 % of the hair)


def flat_scalp(row: Mapping) -> bool:
    """Whether a man of the hair list needs :func:`band_shape`: he wears a headband or one of the ``HAIR_FLAT`` pieces."""
    return bool(row.get("band")) or row.get("style") in HAIR_FLAT


def band_shape(weights: Mapping[str, float]) -> dict[str, float]:
    """The shape of a man :func:`flat_scalp` names: nothing pushes the scalp out through the band or the hair piece.
    Only positive values go to zero; a low, flat forehead (negative) stays his own."""
    return {name: 0.0 if name in BAND_FLAT and value > 0 else value for name, value in weights.items()}


def shape_resource(face_id: str, weights: Mapping[str, float] | Iterable[tuple[int, float]]) -> bytes:
    """An s#### resource (header included) carrying ``weights``; the smallest sliders go when more than 35 are set."""
    items = [(slider_hash(k), float(v)) for k, v in weights.items()] if isinstance(weights, Mapping) else list(weights)
    items = [(k, v) for k, v in items if v != 0]
    if len(items) > SHAPE_MAX:
        kept = sorted(sorted(range(len(items)), key=lambda i: -abs(items[i][1]))[:SHAPE_MAX])
        items = [items[i] for i in kept]
    head, _at = _object_head(b"SHAP", "s" + face_id)
    body = bytes(12) + head + b"".join(struct.pack("<IIf", 0, k, v) for k, v in items) + struct.pack("<III", 3, 0, 0)
    stored = (len(body) + 15) & ~15
    out = struct.pack("<4sIIIIIII", b"SHAP", stored, 32 + len(body), 0, 0, 0, 0, 0) + body.ljust(stored, b"\0")
    require(len(out) <= SHAPE_SLOT and object_name(out) == "s" + face_id, f"s{face_id} does not fit or read back")
    require(shape_entries(out) == [(k, struct.unpack("<f", struct.pack("<f", v))[0]) for k, v in items], f"s{face_id} list")
    return out


# ------------------------------------------------------------------------------------------------ DXT1, integers only
def dxt1_decode(blocks: bytes, size: int):
    """RGB uint8 (size, size, 3) of an opaque DXT1 image."""
    import numpy as np  # noqa: PLC0415
    b = np.frombuffer(blocks, "<u2").reshape(-1, 4)
    pal = _palette(b[:, 0].astype(np.int32), b[:, 1].astype(np.int32))
    bits = b[:, 2].astype(np.uint32) | (b[:, 3].astype(np.uint32) << 16)
    index = (bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
    px = np.take_along_axis(pal, index[..., None].astype(np.int64).repeat(3, 2), 1)
    n = size // 4
    return px.reshape(n, n, 4, 4, 3).swapaxes(1, 2).reshape(size, size, 3).astype(np.uint8)


def _palette(c0, c1):
    import numpy as np  # noqa: PLC0415
    def rgb(c):
        r, g, b = c >> 11, (c >> 5) & 63, c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1)
    a, b = rgb(c0), rgb(c1)
    four = (c0 > c1)[:, None]
    return np.stack([a, b, np.where(four, (2 * a + b) // 3, (a + b) // 2), np.where(four, (a + 2 * b) // 3, 0)], 1)


def _to565(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((r * 31 + 127) // 255 << 11) | ((g * 63 + 127) // 255 << 5) | ((b * 31 + 127) // 255)


def dxt1_encode(rgb) -> bytes:
    """Opaque DXT1 blocks of an RGB uint8 square. Integer arithmetic only, so every platform writes the same bytes."""
    import numpy as np  # noqa: PLC0415
    size = rgb.shape[0]
    n = size // 4
    px = np.asarray(rgb, np.int64).reshape(n, 4, n, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3)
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
    return out.tobytes()


def texture_resource(name: str, blocks: bytes, mips: int, size: int = 256) -> bytes:
    """An uncompressed square DXT1 TXTR resource (header, 128-byte system part, pixels); ``size`` is 256 or 128."""
    require(size in (128, 256), f"{name}: size {size}")
    want = sum(max(size >> k, 4) ** 2 // 2 for k in range(mips))
    require(len(blocks) == want, f"{name}: {len(blocks)} pixel bytes, expected {want}")
    head, _at = _object_head(b"TXTR", name)
    system = bytes(12) + head + struct.pack("<IIIIIII", 0, 0, 0, (0x08800C29 if size == 256 else 0x07700C29) | (mips << 16), 0, 0x80000000, 0x0001FFFF)
    video = (len(blocks) + 63) & ~63
    system = system.ljust(128, b"\0")
    return struct.pack("<4sIIIIIII", b"TXTR", 128 + video, 128, video, 0, 0, 0, 0) + system + blocks.ljust(video, b"\0")


# ------------------------------------------------------------------------------------------------ heads
FACE_MIPS = 6


def helmet_blocks(h_blocks: bytes, shade) -> bytes:
    """The six-mip f texture (the face under a helmet) from the h texture and the helmet's shadow map (uint8, 128 = 1.0)."""
    import numpy as np  # noqa: PLC0415
    px = dxt1_decode(h_blocks, 256).astype(np.int64)
    cur = np.minimum((px * shade.astype(np.int64)[..., None] + 64) >> 7, 255)
    out = [dxt1_encode(cur.astype(np.uint8))]
    for _ in range(1, FACE_MIPS):
        cur = (cur[0::2, 0::2] + cur[0::2, 1::2] + cur[1::2, 0::2] + cur[1::2, 1::2] + 2) // 4
        out.append(dxt1_encode(cur.astype(np.uint8)))
    return b"".join(out)


def helmet_resource(name: str, blocks: bytes, size: int = 256) -> bytes:
    """The f texture from its six levels; 128 leaves the largest level out (11 KB instead of 44 KB of game memory)."""
    if size == 128:
        return texture_resource(name, blocks[256 * 256 // 2:], FACE_MIPS - 1, 128)
    return texture_resource(name, blocks, FACE_MIPS)


def head_resources(face_id: str, h_blocks: bytes, n_blocks: bytes, weights, shade) -> dict[str, bytes]:
    """{f, s, pf}: the FaceTextures member, the FaceShapes member and the close-up package of one player."""
    shape = shape_resource(face_id, weights)
    return {"f": texture_resource("f" + face_id, helmet_blocks(h_blocks, shade), FACE_MIPS), "s": shape,
            "pf": texture_resource("h" + face_id, h_blocks, 1) + texture_resource("n" + face_id, n_blocks, 1) + shape}


def upsert(record: bytes, cdf: bytes, members: Mapping[str, bytes]) -> tuple[bytes, bytes]:
    """(record, aggregate) of a CACR registry with ``members`` added or replaced, hash order kept."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    count, slot, hashes = ap.parse_record(record)
    require(len(cdf) == count * slot, "a registry's aggregate does not match its record")
    view = memoryview(cdf)
    slots: dict[int, Any] = {h: view[i * slot:(i + 1) * slot] for i, h in enumerate(hashes)}
    for name, data in members.items():
        require(len(data) <= slot, f"{name}: {len(data)} bytes, a slot is {slot}")
        slots[ap.member_hash(name)] = data.ljust(slot, b"\0")
    order = sorted(slots)
    tail = record[ap.RECORD_HASHES + 4 * count:]
    new = bytearray(record[:ap.RECORD_HASHES]) + struct.pack(f"<{len(order)}I", *order) + tail
    struct.pack_into("<I", new, ap.RECORD_COUNT, len(order))
    struct.pack_into("<I", new, 4, struct.unpack_from("<I", record, 4)[0] + 4 * (len(order) - count))
    return bytes(new), b"".join(slots[h] for h in order)


def apply_heads(path: Path | str, resources: Mapping[str, Mapping[str, bytes]], *, key: str = "",
                progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Write every player's head into a disc image COPY that already uses igface2.iff. Unchanged members cost nothing."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    from . import nfl2k5_historic_styles as hs  # noqa: PLC0415
    say = progress or (lambda _m: None)
    path = Path(path).resolve()
    edits: dict[int, bytes] = {}
    appended: list[tuple[str, bytes]] = []
    with ap._archive(path) as archive:
        index = {e.name_id: (i, e) for i, e in enumerate(archive.entries)}

        def get(name: str):
            found = index.get(ap.name_id(name))
            return (None, None) if found is None else (found[0], archive.read(found[1].virtual_offset, found[1].size))

        for rec_name, cdf_name, key in ((ap.RECORD_NAME, ap.CDF_NAME, "f"), (SHAPE_RECORD, SHAPE_CDF, "s")):
            (ri, rec), (ci, cdf) = get(rec_name), get(cdf_name)
            require(rec is not None and cdf is not None, f"{rec_name} is not on this disc")
            new_rec, new_cdf = upsert(rec, cdf, {key + i: r[key] for i, r in resources.items()})
            if new_rec != rec:
                edits[ri] = new_rec
            if new_cdf != cdf:
                edits[ci] = new_cdf
        for face_id, res in resources.items():
            i, now = get(f"pf{face_id}.iff")
            if i is None:
                appended.append((f"pf{face_id}.iff", res["pf"]))
            elif now != res["pf"]:
                edits[i] = res["pf"]
        at, old = get(FILLER_NAME)
    listing = heads_list(resources, key)
    if at is None:
        appended.append((FILLER_NAME, listing))
    else:
        require(not appended, "this disc already has the heads of another build; start from a fresh disc")
        if old != listing:
            edits[at] = listing
    if not edits and not appended:
        return {"state": "applied", "written": 0}
    say(f"Player heads: writing {len(resources)} players")
    report = hs.rewrite_archive(path, edits, appended)
    return {"state": "applied", "written": len(edits) + len(appended), "image_growth": report["image_growth"], "edited": len(edits), "appended": len(appended)}


# ------------------------------------------------------------------------------------------------ the shipped bank
# The bank holds only what is a player's own; the rest of a head is built from the user's disc:
#   heads_NN.jpg      2048 x 2048, RGB without colour subsampling: cells of 256 x 256 (32 players) or, with "cell_size":
#                     128, of 128 x 128 (128 players); h then n of each player. Only the player's own texels count; the
#                     rest of a cell is a smooth filling.
#   heads_NN_own.png  one bit per texel of the sheet (eight to a byte, 256 x 2048): 1 = the player's own, 0 = "from the disc".
#   heads_NN_map.png  RGB: per cell two tiles A and B, 32 x 32 (16 x 16 with small cells). A texel "from the disc" is the
#                     same texel of the base head times A (64 = 1) plus B ((value - 128) * 2): the disc's own art in
#                     this player's colours. The base heads come from the user's untouched disc.
#   packs             a big bank keeps its sheets one after another in heads_a.bin, heads_b.bin ...: index "packs" = {sheet name: [file, start, length]}
#   index.json        {"schema", "files": {name: sha256}, "players": [{"photo", "name", "base", "iris", "weights", "file",
#                     "cell"}], "bases": {base head: sha256 of its two textures}}; "hair": true marks a head that only looks right with the new hair models.
# The eye, teeth and tongue corner always comes from the disc (base: teeth, iris: eye), and so does the helmet's shadow.
CELL, TASK = 256, 32
SHARED = tuple(f"{9001 + 100 * tone + face}" for tone in range(6) for face in range(7))
#: the sliders that puff up a painted hairdo; a head with a hair model of its own keeps them at zero
HAIR_VOLUME = ("GL_HAIRLINE_HIGH", "GL_HAIRLINE_LOW", "GL_HAIRLINE_LEFT", "GL_HAIRLINE_RIGHT", "GL_FACE_FLATTOP")
LIST_NAME = FILLER_NAME      # the last file of the archive also says which heads were written


def _corner(eye: bool) -> list[int]:
    """Block numbers of the eye square, or of the rest of the corner."""
    out = []
    for i in range(BLOCK_ROWS * BLOCK_ROWS):
        y, x = divmod(i, BLOCK_ROWS)
        in_eye = 49 <= y <= 55 and x <= 7
        in_corner = (y >= 49 and x <= 22) or (y >= 55 and x <= 31)
        if in_eye if eye else in_corner and not in_eye:
            out.append(i)
    return out


def calm_eyes(blocks):
    """The retail eye whites are much brighter than any skin beside them; bring them down, leave iris and pupil alone."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_head_blocks as hb  # noqa: PLC0415
    words = np.ascontiguousarray(blocks).view("<u2").reshape(-1, 4)
    ends = []
    for column in (0, 1):
        e = hb.expand565(words[:, column].astype(np.int32)).astype(np.int32)
        light = (77 * e[:, 0] + 150 * e[:, 1] + 29 * e[:, 2]) >> 8
        new = np.where(light > 88, 88 + (light - 88) * 9 // 16, light)
        ends.append(hb.to565(e * new[:, None] // np.maximum(light, 1)[:, None]))
    return hb.pack_blocks(ends[0], ends[1], words[:, 2].astype(np.uint32) | (words[:, 3].astype(np.uint32) << np.uint32(16)))


LOWER_TEETH = (48, 48, 48, 48, 56, 80, 128, 192, 256, 256, 256, 256, 256, 256, 192, 128, 80, 56, 48, 48, 48, 48)      # light a block column keeps, of 256


def calm_lower_teeth(h):
    """The head's own shape lets the lower side teeth look through the corners of closed lips, as a bright yellowish speck.
    They go dark towards both ends, as in the shade of a real mouth; the upper teeth and the lower front teeth stay."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_head_blocks as hb  # noqa: PLC0415
    side = [(x, share) for x, share in enumerate(LOWER_TEETH) if share < 256]
    at = np.array([y * BLOCK_ROWS + x for y in (60, 61) for x, _ in side])
    gain = np.array([[share * 64] * 3 for _ in (60, 61) for _, share in side], np.int32)
    h[at] = hb.recolour_blocks(h[at], gain, np.zeros_like(gain))


def layout(cell: int) -> dict[str, tuple[int, int]]:
    """The picture sizes (width, height) of a sheet with cells of ``cell`` texels."""
    require(cell in (128, 256), f"unknown cell size {cell}")
    n, tile = 2048 // cell, cell // 8
    return {".jpg": (2048, 2048), "_own.png": (256, 2048), "_map.png": (n * tile, 2 * n * tile)}


def _double(image):
    """(128, 128, 3) int32 at 256 x 256, bilinear between texel centres, times 16."""
    import numpy as np  # noqa: PLC0415
    p = np.pad(image, ((1, 1), (1, 1), (0, 0)), "edge")
    r = np.empty((256, 130, 3), np.int32)
    r[0::2], r[1::2] = 3 * p[1:-1] + p[:-2], 3 * p[1:-1] + p[2:]
    out = np.empty((256, 256, 3), np.int32)
    out[:, 0::2], out[:, 1::2] = 3 * r[:, 1:-1] + r[:, :-2], 3 * r[:, 1:-1] + r[:, 2:]
    return out


def compose(base_blocks, mine, texels, a, b):
    """DXT1 blocks (4096, 8) of one texture: the base head's blocks recoloured by the maps, and the player's own texels
    (``texels`` where ``mine`` is true).
    Only blocks that hold own texels are encoded again."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_head_blocks as hb  # noqa: PLC0415
    blocks = hb.recolour_blocks(base_blocks, hb.grow_blocks(a), (hb.grow_blocks(b) - 128 * 256) * 2)
    if not mine.any():
        return blocks
    rgb = dxt1_decode(blocks.tobytes(), CELL)
    if mine.shape[0] == CELL:
        own = mine.reshape(64, 4, 64, 4).any((1, 3))
        rgb = np.where(mine[..., None], texels, rgb)
    else:
        small = (rgb.astype(np.int32).reshape(128, 2, 128, 2, 3).sum((1, 3)) + 2) >> 2
        change = _double(np.where(mine[..., None], texels.astype(np.int32) - small, 0))
        own = change.any(2).reshape(64, 4, 64, 4).any((1, 3))
        rgb = np.clip(rgb + ((change + 8) >> 4), 0, 255).astype(np.uint8)
    at = np.flatnonzero(own.ravel())
    blocks[at] = hb.encode_blocks(hb.cut(rgb)[at])
    return blocks


def load_index(data_dir: Path | None = None) -> dict[str, Any]:
    path = (data_dir or DATA_DIR) / "index.json"
    require(path.is_file(), "the player heads bank is missing")
    doc = json.loads(path.read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA, "unknown player heads bank")
    return doc


def sheet_bytes(folder: Path | str, name: str, where: Iterable | None = None) -> bytes:
    """One picture sheet of a bank: a file of its own, or a piece ``where`` = [pack file, start, length] of a pack."""
    if where is None:
        return (Path(folder) / name).read_bytes()
    pack, start, length = where
    with open(Path(folder) / pack, "rb") as stream:
        stream.seek(start)
        return stream.read(length)


def available(data_dir: Path | None = None) -> bool:
    """True when the index and every sheet of the bank are there and match their SHA-256."""
    base = data_dir or DATA_DIR
    try:
        doc = load_index(base)
        packs = doc.get("packs", {})
        return all(hashlib.sha256(sheet_bytes(base, name, packs.get(name))).hexdigest() == want
                   for name, want in doc["files"].items())
    except (OSError, ValueError, KeyError):
        return False


def _hair_ready() -> bool:
    try:
        from . import nfl2k5_hair_pieces as pieces  # noqa: PLC0415
    except ImportError:
        return False
    return bool(pieces.available())


def players(data_dir: Path | None = None) -> list[dict[str, Any]]:
    """The bank's players that a build writes: a head made for a new hair model is left out while that model is missing."""
    rows = load_index(data_dir)["players"]
    return rows if _hair_ready() else [p for p in rows if not p.get("hair")]


def tone_differences(records: Iterable, data_dir: Path | None = None) -> tuple[int, list[str]]:
    """How many roster records wear a head of the bank that knows its skin tone, and a sentence for every man whose record
    has another tone than his head was drawn with (his arms and hands follow the record, so they would not match)."""
    drawn = {p["photo"]: p for p in load_index(data_dir)["players"] if "tone" in p}
    seen, wrong = 0, []
    for man in records:
        head = drawn.get(int(man.record.values["photo_id"]))
        if head is None:
            continue
        seen += 1
        tone = man.record.skin & 7      # 0 lightest, 5 darkest; bit 3 and up is no colour
        if tone != head["tone"]:
            name = f"{man.first} {man.last}".strip()
            wrong.append(f"{name} (roster {tone}, head {head['tone']})" if name.lower() == head["name"].lower()
                         else f"{name} (roster {tone}, wears the head of {head['name']}, {head['tone']})")
    return seen, wrong


def tone_problem(path: Path | str, data_dir: Path | None = None, *, strict: bool = False) -> tuple[int, str]:
    """(men compared, "" or a sentence that names every man whose roster tone is not the tone of his head) for a disc.
    With ``strict`` (release builds) a difference is an error, and so is a disc on which nobody could be compared."""
    if not any("tone" in p for p in load_index(data_dir)["players"]):
        require(not strict, "the player heads bank does not say which skin tone its heads were drawn with")
        return 0, ""
    from . import nfl2k5_roster_records as records  # noqa: PLC0415
    seen, wrong = tone_differences(records.load_image(path).players, data_dir)
    if strict:
        require(seen, "no player on this disc uses a head of the bank, so the skin tones cannot be compared")
        require(not wrong, f"release build: the skin tone of {len(wrong)} players is not the one their head was drawn with: "
                           + "; ".join(wrong))
    return seen, "" if not wrong else (f"{len(wrong)} players have another skin tone in the roster than their new head, so "
                                       "their arms may not match: " + "; ".join(wrong))


def disc_texture(raw: bytes, name: str):
    """RGB uint8 (256, 256, 3) of the texture ``name`` in a package of the disc."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    tx = ap._tx()
    for chunk in tx.parse_chunks(raw, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(raw, chunk)
        tex = tx.parse_texture(decoded, chunk)
        if tex.name == name:
            require((tex.width, tex.height) == (CELL, CELL), f"{name}: expected 256 x 256")
            return np.frombuffer(tx.texture_to_rgba(decoded, chunk, tex), np.uint8).reshape(CELL, CELL, 4)[..., :3]
    raise PlayerHeadsError(f"the disc has no texture {name}")


def base_digest(raw: bytes, face: str) -> str:
    """A number for the two textures of a base head, so a bank can say which art it was made for."""
    return hashlib.sha256(b"".join(disc_texture(raw, k + face).tobytes() for k in "hn")).hexdigest()


def disc_blocks(raw: bytes, name: str):
    """The DXT1 blocks (4096, 8) of the texture ``name`` in a package of the disc, unchanged where they can be found."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    from . import nfl2k5_head_blocks as hb  # noqa: PLC0415
    rgb, tx = disc_texture(raw, name), ap._tx()
    for chunk in tx.parse_chunks(raw, allow_trailing=True):
        if chunk.kind == "TXTR":
            decoded, _ = tx.decode_chunk(raw, chunk)
            if tx.parse_texture(decoded, chunk).name == name:
                for at in {len(decoded) - 32768, 128, 160}:
                    part = bytes(decoded[at:at + 32768]) if at >= 0 else b""
                    if len(part) == 32768 and np.array_equal(dxt1_decode(part, CELL), rgb):
                        return np.frombuffer(part, np.uint8).reshape(-1, 8)
    return hb.encode_blocks(hb.cut(rgb))


def helmet_shade(read: Callable[[str], bytes | None]):
    """The helmet's shadow on a face (uint8, 128 = none): the median of f / h over the disc's shared heads."""
    import numpy as np  # noqa: PLC0415

    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    record, cdf = read(ap.RECORD_NAME), read(ap.CDF_NAME)
    require(record is not None and cdf is not None, "the face registry is not on this disc")
    _count, slot, hashes = ap.parse_record(record)
    place = {h: i for i, h in enumerate(hashes)}
    rows = []
    for face in SHARED[::3]:
        i, package = place.get(ap.member_hash("f" + face)), read(f"pf{face}.iff")
        require(i is not None and package is not None, f"the disc has no shared head {face}")
        f, h = (disc_texture(raw, k + face).astype(np.int32).sum(2) + 6
                for raw, k in ((bytes(cdf[i * slot:(i + 1) * slot]), "f"), (package, "h")))
        rows.append((f * 128 + h // 2) // h)
    out = np.clip(np.sort(np.stack(rows), 0)[len(rows) // 2], 0, 255).astype(np.uint8)
    out[int(.77 * CELL):, :int(.53 * CELL)] = 128
    return out


_WORK: dict[str, Any] = {}


def _start_worker(art: dict[str, tuple[bytes, bytes]], shade: bytes) -> None:
    """Pool initializer: the base heads' blocks and the helmet's shadow, read once from the disc."""
    import numpy as np  # noqa: PLC0415
    _WORK.clear()
    _WORK["art"] = {k: tuple(np.frombuffer(b, np.uint8).reshape(-1, 8) for b in v) for k, v in art.items()}
    _WORK["shade"] = np.frombuffer(shade, np.uint8).reshape(CELL, CELL)


def _sheet_heads(task) -> list[tuple[str, dict[str, bytes]]]:
    """Up to 32 heads of one picture sheet (top level, so it runs in a worker process on every platform)."""
    import io  # noqa: PLC0415

    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    from . import nfl2k5_head_blocks as hb  # noqa: PLC0415
    name, folder, pins, cell, rows, flat = task
    sizes, pictures = layout(cell), []
    for suffix, mode in ((".jpg", "RGB"), ("_own.png", "L"), ("_map.png", "RGB")):
        full = name[:-4] + suffix
        pin, where = pins[suffix]
        raw = sheet_bytes(folder, full, where)
        require(hashlib.sha256(raw).hexdigest() == pin, f"{full} does not match its pin")
        im = Image.open(io.BytesIO(raw))
        require(im.mode == mode and im.size == sizes[suffix], f"{full} has another layout")
        pictures.append(np.asarray(im, np.uint8))
    sheet, bits, maps = pictures
    own = np.unpackbits(bits, axis=1).astype(bool)
    n, tile, out = 2048 // cell, cell // 8, []
    rest, eye = np.array(_corner(False)), np.array(_corner(True))
    for p in rows:
        blocks = []
        for part, at in enumerate((p["cell"], p["cell"] + 1)):
            y, x = divmod(at, n)
            spot = np.s_[y * cell:(y + 1) * cell, x * cell:(x + 1) * cell]
            y, x = divmod(2 * at, n)
            tiles = maps[y * tile:(y + 1) * tile, x * tile:(x + 2) * tile]
            blocks.append(compose(_WORK["art"][p["base"]][part], own[spot], sheet[spot], tiles[:, :tile], tiles[:, tile:]))
        h, neck = blocks
        h[rest], h[eye] = _WORK["art"][p["base"]][0][rest], calm_eyes(_WORK["art"][p["iris"]][0][eye])
        calm_lower_teeth(h)
        face = f"{p['photo']:04d}"
        weights = {s: v for s, v in p["weights"].items() if p["photo"] not in flat or s not in HAIR_VOLUME}
        shape = shape_resource(face, weights)
        out.append((face, {
            "f": helmet_resource("f" + face, hb.helmet_mips(h, dxt1_decode(h.tobytes(), CELL), _WORK["shade"], FACE_MIPS), p.get("helmet", CELL)),
            "s": shape, "pf": texture_resource("h" + face, h.tobytes(), 1) + texture_resource("n" + face, neck.tobytes(), 1) + shape}))
    return out


def bank_resources(read: Callable[[str], bytes | None], data_dir: Path | None = None,
                   progress: Callable[[str], None] | None = None, flat: Iterable[int] = (), *, more: Iterable[Path] = (),
                   workers: int | None = None, art_read: Callable[[str], bytes | None] | None = None) -> Iterable[tuple[str, dict[str, bytes]]]:
    """(face id, {f, s, pf}) of every player of the bank and of the banks in ``more``; ``read`` returns an outer file
    of the disc by name, ``art_read`` one of the user's untouched disc, whose heads lend their art. The photo ids in ``flat`` wear a hair model on this disc, so their heads come without
    the painted hairdo's volume. Sheets are made in worker processes and kept in the private step cache, so a build
    that was stopped goes on where it was; the bytes are the same with one worker or many, cached or not."""
    from . import nfl2k5_late_steps as late  # noqa: PLC0415
    flat, tasks, faces, taken, known = frozenset(flat), [], set(), {}, {}
    for bank in (Path(data_dir or DATA_DIR), *map(Path, more)):
        doc = load_index(bank)
        for p in doc["players"]:
            require(taken.setdefault(p["photo"], bank) == bank, f"photo id {p['photo']} is in two banks")
        known.update(doc["bases"])
        sheets: dict[str, list] = {}
        for p in players(bank):
            sheets.setdefault(p["file"], []).append(p)
            faces |= {p["base"], p["iris"]}
        for name, rows in sorted(sheets.items()):
            pins = {s: (doc["files"][name[:-4] + s], doc.get("packs", {}).get(name[:-4] + s))
                    for s in (".jpg", "_own.png", "_map.png")}
            rows = sorted(rows, key=lambda p: p["cell"])
            for k in range(0, len(rows), TASK):
                part = rows[k:k + TASK]
                tasks.append((name, str(bank), pins, doc.get("cell_size", CELL), part, sorted(flat & {p["photo"] for p in part})))
    if not tasks:
        return
    art = {}
    for face in sorted(faces):
        raw = (art_read or read)(f"pf{face}.iff")
        require(raw is not None, f"the disc has no head {face}")
        art[face] = tuple(disc_blocks(raw, k + face).tobytes() for k in "hn")
        require(base_digest(raw, face) == known.get(face), f"head {face} on this disc is not the original one and cannot lend its art")
    shade = helmet_shade(read).tobytes()
    cache = late.StepCache.open("player-heads", ("mod_editor/core/nfl2k5_player_heads.py", "mod_editor/core/nfl2k5_head_blocks.py"))
    keys = [cache and cache.key(t[2], t[3], t[4], t[5], shade, {f: art[f] for p in t[4] for f in (p["base"], p["iris"])}) for t in tasks]
    stored = [bool(cache and k and (cache.cache.root / f"{k}.json").is_file()) for k in keys]
    todo = [t for t, there in zip(tasks, stored) if not there]
    count = late.worker_count(len(todo), "NFL2K5_SERIAL_PLAYER_HEADS", per_worker_mb=300) if workers is None else workers
    made = late.ordered_map(_sheet_heads, todo, count, initializer=_start_worker, initargs=(art, shade))
    total, done = sum(len(t[4]) for t in tasks), 0
    for task, key, there in zip(tasks, keys, stored):
        got = cache.get(key) if there else None
        if got is None and there:                   # a damaged entry: made here
            _start_worker(art, shade)
            got = _sheet_heads(task)
        elif got is None:
            got = next(made)
        else:
            got = [(face, dict(res)) for face, res in got]
        if cache is not None and not there:
            cache.put(key, [[face, res] for face, res in got])
        done += len(got)
        if progress:
            progress(f"Player likeness: {done:,} of {total:,} faces")
        yield from got


def _reader(archive) -> Callable[[str], bytes | None]:
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    index = {e.name_id: e for e in archive.entries}

    def read(name: str) -> bytes | None:
        e = index.get(ap.name_id(name))
        return None if e is None else archive.read(e.virtual_offset, e.size)
    return read


def heads_list(resources: Mapping[str, Mapping[str, bytes]], key: str = "") -> bytes:
    """The list a disc carries of the heads written to it: {face id: [sha256 of the close-up package, of the shape]}."""
    rows = {i: [hashlib.sha256(r[k]).hexdigest()[:24] for k in ("pf", "s")] for i, r in resources.items()}
    raw = json.dumps({"schema": SCHEMA, "bank": key, "heads": rows}, sort_keys=True, separators=(",", ":")).encode("ascii")
    return raw.ljust(-(-len(raw) // 2048) * 2048, b" ")


def _disc_heads(path: Path | str) -> tuple[str, set[int]]:
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    with ap._archive(Path(path)) as archive:
        read = _reader(archive)
        raw = read(LIST_NAME)
        if raw is None or not raw.strip(b" \0"):
            return "", set()
        doc = json.loads(raw.decode("ascii"))
        require(doc.get("schema") == SCHEMA, "the disc has another list of heads")
        faces, shapes, cdf = set(ap.parse_record(read(ap.RECORD_NAME))[2]), read(SHAPE_RECORD), read(SHAPE_CDF)
        _count, slot, hashes = ap.parse_record(shapes)
        place = {h: i for i, h in enumerate(hashes)}
        out = set()
        for face, (pf, s) in doc["heads"].items():
            i, package = place.get(ap.member_hash("s" + face)), read(f"pf{face}.iff")
            if i is None or package is None or ap.member_hash("f" + face) not in faces:
                continue
            size = 32 + struct.unpack_from("<I", cdf, i * slot + 4)[0]
            if (hashlib.sha256(package).hexdigest()[:24] == pf
                    and hashlib.sha256(cdf[i * slot:i * slot + size]).hexdigest()[:24] == s):
                out.add(int(face))
        return doc.get("bank", ""), out


def new_heads(path: Path | str) -> set[int]:
    """The photo ids whose own new head is on a finished disc: textures and head shape are read back and compared with
    the list the build left. Empty for a disc without this step. A player keeps the photo id of his roster record."""
    try:
        return _disc_heads(path)[1]
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return set()


def _bank_key(banks: Iterable[Path], flat: Iterable[int] = ()) -> str:
    text = "".join(hashlib.sha256((b / "index.json").read_bytes()).hexdigest() for b in banks) + str(_hair_ready()) + str(sorted(flat))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def status(path: Path | str, data_dir: Path | None = None) -> str:
    """'applied' | 'pending' | 'foreign': every head of the bank is on the disc, not yet, or the disc has another layout."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    try:
        want = {p["photo"] for p in players(data_dir)}
        with ap._archive(Path(path)) as archive:
            read = _reader(archive)
            if read(ap.RECORD_NAME) is None or read(SHAPE_RECORD) is None:
                return "foreign"
        return "applied" if want and want <= new_heads(path) else "pending"
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply_to_image(path: Path | str, *, data_dir: Path | None = None, more: Iterable[Path] = (), flat: Iterable[int] = (),
                   progress: Callable[[str], None] | None = None, art_source: Path | str | None = None) -> dict[str, Any]:
    """Every head of the bank (and of the banks in ``more``, written in the same pass) into a disc image COPY that
    already uses igface2.iff. ``art_source`` is the user's untouched disc: many heads that lend their art are replaced
    on the copy, by this step or an earlier one. A second run finds its heads and writes nothing."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    banks = [Path(data_dir or DATA_DIR), *map(Path, more)]
    for bank in banks:
        require(available(bank), f"the player heads bank is missing or does not match its pins: {bank.name}")
    flat = frozenset(flat)
    key = _bank_key(banks, flat)
    want = {p["photo"] for bank in banks for p in players(bank)}
    found, there = _disc_heads(path)
    if found == key and want == there:
        return {"state": "applied", "written": 0, "players": len(want)}
    with ap._archive(Path(path)) as archive, ap._archive(Path(art_source or path)) as art:
        resources = dict(bank_resources(_reader(archive), banks[0], progress, flat, more=banks[1:], art_read=_reader(art)))
    report = apply_heads(path, resources, key=key, progress=progress)
    require(new_heads(path) == want, "the heads do not read back from the finished disc")
    return {**report, "players": len(resources)}
