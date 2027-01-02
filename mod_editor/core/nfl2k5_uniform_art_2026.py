"""b81-uniform-detail: the finished 2026 uniform pictures, written into the kit packages as the build's last kit step.

The painters deliver whole pictures; ``tools/b81_uniforms/pack_final.py`` turns each into the difference to the
picture the build holds here, and only that ships (``data/nfl2k5_uniform_art_2026.json`` and its folder):

  recolour   old colour -> new colour, applied to the picture on the user's own disc (in the file a number: its place in ``recolours``,
             because home, road and twin kits share most lists; ``document`` puts the lists back)
  paint      the texels the recolour does not give, a box in the kit's one sheet <KIT>.png; PAINT_KEEP marks "recolour only",
             PAINT_OLD "leave as it was"

Every picture is pinned: SHA-256 of the level 0 RGBA before and after. A picture that already is the finished one is left
alone (a second run changes nothing). A picture that is neither is another art (a user's own, a Hi-res pack's, the 2004
game's in a build without the SOFTDRINK project): then the whole kit stays as it is, because the parts were made for each
other, and the pictures are named in the receipt. With NFL2K5_BUILD_STRICT=1 (release builds) it stops the build.
Everything written is decoded again and compared texel for texel, with every picture that shares its chunk.

Sizes: all pictures keep their size except the sleeve, which becomes 256x256. The TSET wrapper (+8 system, +0xC video
bytes) and the descriptor's format word carry the size; the game allocates, reads and binds from those (0x451D0 / 0x45280 /
0x45100, descriptor bind 0x31FA0) and its vertex UVs are normalized, so no code changes. 64 MB consoles keep 128x128.
Gloves, pads, long sleeves, wristbands and shoes share one index plane per chunk with a palette each. The plane is kept for
recolours; a changed drawing gets a joint plane when 256 entries hold every picture exactly, else a plane of its own
(retail does the same: the socks of nine kits).

The name letters (``names``, chunk 43) and their widths (``names_widths``, chunk 44) go through the glyph pass's own compilers
(nfl2k5_glyph_fixes_2026.compile_names_rgba / compile_name_widths), each inside its stored span, and only together.

A package never grows: the torso and pants streams are padded to their stored size, so they are encoded tightly; chunks 1 to
the last changed one keep their combined length, and everything after it stays where it was.
"""
from __future__ import annotations

import functools
import hashlib
import heapq
import itertools
import json
import os
from pathlib import Path
import struct
import types
import zlib

import numpy as np

import nfl_txtr as T
import nfl_vc_lz_fill as F
from . import build_steps
from . import nfl2k5_glyph_fixes_2026 as glyphs
from . import nfl2k5_kit_fixes_2026 as kf
from . import nfl2k5_number_kerning as kerning
from . import nfl2k5_uniform_far_2026 as far
from .nfl2k5_keep_redskins import is_washington_selector

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/nfl2k5_uniform_art_2026.json"
ART = ROOT / "data/nfl2k5_uniform_art_2026"
REDSKINS = ROOT / "data/nfl2k5_keep_redskins_2026"      # Keep Washington Redskins: the four current kits with the old marks
SCHEMA = "nfl2k5_uniform_art_2026/v1"
PAINT_KEEP, PAINT_OLD = (255, 0, 255, 0), (255, 0, 254, 0)      # marker texels in a paint picture

#: file name -> (chunk of the package, texture name in it). Digits are 0 to 9; their size is the kit's own (64 or 32).
PARTS = {"torso": (1, "jersey00"), "pants": (2, "pants00"), "sleeve": (3, "sleeve00"), "sleeve256": (3, "sleeve00"),
         "socks00": (4, "socks00"), "helmet_helmet00": (11, "helmet00"), "helmet_helmet02": (12, "helmet02"), "names": (43, "names"), "names_widths": (44, "NAME")}
PARTS |= {"logo": (49, "logo"), "chiclet": (50, "chiclet"), "flipchip": (52, "flipchip")}          # the kit's small menu pictures
PARTS |= {f"elbowpad0{n}": (5, f"elbowpad0{n}") for n in range(1, 8)} | {f"glove0{n}": (6, f"glove0{n}") for n in range(1, 9)}
PARTS |= {f"longsleeve0{n}": (7, f"longsleeve0{n}") for n in (1, 2, 3)} | {f"shoes{n}": (8, f"shoes{n}") for n in ("01", "04", "09")}
PARTS |= {f"shoes{n}": (9, f"shoes{n}") for n in ("02", "03", "10")} | {f"wristband{n}": (10, f"wristband{n}") for n in ("01", "02", "09")}
for _part, _chunk, _pre in (("jersey", 13, ""), ("helmet", 23, "hn"), ("arm", 33, "an")):
    PARTS |= {f"digit_{_part}_{_n}": (_chunk + _n, f"{_pre}{48 + _n}") for _n in range(10)}
WET = {name: index for part, (index, name) in PARTS.items() if index < 10 and part != "sleeve256" and not name.startswith("glove")}      # the pictures with a second one for rain and mud
SHIFT_CLUBS = {"02": "Ravens"}                                     # clubs whose two digits stand closer than the game puts them
RELIEF = {45: "bump_jersey", 46: "bump_sleeve", 47: "bump_pants"}
OPAQUE = tuple(range(1, 11))                                     # chunks whose pictures carry no transparency
JERSEY_DIGITS, ARM_DIGITS = range(13, 23), range(33, 43)         # chunk numbers of the digits 0 to 9


def sha_rgba(rgba):
    return hashlib.sha256(np.ascontiguousarray(rgba, np.uint8).tobytes()).hexdigest()


def mips(rgb, count):
    """Box-filtered levels, round half up (the kit writers' rule)."""
    out = [rgb.astype(np.int64)]
    for _ in range(count - 1):
        a = out[-1]
        if a.shape[0] == 1: a = np.concatenate([a, a])                  # the name strip ends 32 x 1
        out.append((a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2] + 2) // 4)
    return [a.astype(np.uint8) for a in out]


def quantize(levels, colours=256):
    """One palette for the base image and every mip: the base's own colours first, then a weighted median cut."""
    from PIL import Image
    flat = np.concatenate([a.reshape(-1, 3) for a in levels])
    u, inv, n = np.unique(flat, axis=0, return_inverse=True, return_counts=True)
    if len(u) <= colours:
        pal = u
    else:
        w = int(np.ceil(np.sqrt(len(flat)))); pad = np.zeros((w * w, 3), np.uint8); pad[:len(flat)] = flat; pad[len(flat):] = flat[0]
        q = Image.fromarray(pad.reshape(w, w, 3)).quantize(colours, method=Image.MEDIANCUT, dither=0)
        pal = np.array(q.getpalette()[:colours * 3], np.uint8).reshape(-1, 3)
        top = u[np.argsort(-n)[:8]]                     # the flat fabric colours stay exact
        dist = np.zeros(len(pal), np.int64)
        for c in top:                                   # one slot each, so a later colour never replaces an earlier one
            at = (np.abs(pal.astype(int) - c).sum(1) + dist).argmin(); pal[at] = c; dist[at] = 1 << 20
    d = ((u[:, None].astype(int) - pal[None].astype(int)) ** 2).sum(-1).argmin(1)
    idx = d[inv.reshape(-1)].astype(np.uint8); out, at = [], 0
    for a in levels:
        k = a.shape[0] * a.shape[1]; out.append(idx[at:at + k].reshape(a.shape[:2])); at += k
    rgba = np.zeros((256, 4), np.int64); rgba[:, 3] = 255; rgba[:len(pal), :3] = pal
    return out, rgba


def build_tset(span, rgb, levels):
    """A TSET chunk with the template chunk's names and record layout and a new shared image (width x height from rgb)."""
    chunk = T.parse_chunks(span)[0]; decoded, info = T.decode_chunk(span, chunk)
    textures = kf._tset_textures(decoded); kf.require(len(textures) == 2, 'expected a clean and mud pair')
    h, w = rgb.shape[:2]; built = _joint([a.astype(np.int64) for a in mips(rgb, levels)], levels)
    if built:                                         # at most 256 colours: the picture itself stays exact
        planes, pal = built[0], np.zeros((256, 4), np.int64); pal[:, 3] = 255; pal[:len(built[1]), :3] = built[1]
    else: planes, pal = quantize(mips(rgb, levels))
    pixels = b''.join(T.swizzle_2d(np.ascontiguousarray(p).tobytes(), p.shape[1], p.shape[0], 1) for p in planes)
    pal_b = lambda p: np.ascontiguousarray(p[:, [2, 1, 0, 3]], np.uint8).tobytes()
    second = (len(pixels) + 1024 + 127) & ~127        # the retail layout: palettes after the chain, the second 128-aligned
    video = pixels + pal_b(pal); video += bytes(second - len(video)) + pal_b(kf.wet(pal))
    system = bytearray(decoded[:chunk.system_bytes])
    fmt = 0xB29 | levels << 16 | (w.bit_length() - 1) << 20 | (h.bit_length() - 1) << 24
    for ref, palette in ((0, len(pixels)), (1, second)):
        base = 0x18 + ref * 0x24; desc = base + 8 + struct.unpack_from('<i', system, base + 8)[0] - 1
        old = struct.unpack_from('<6I', system, desc); kf.require(old[1] == 0 and old[4] == 0, 'unexpected descriptor')
        struct.pack_into('<III', system, desc + 4, 0, palette, fmt)
    return bytes(system) + video, info, chunk


WIDTHS = (10, 11, 12, 13)
DISC = {"disc": 1, "disc2": 2}
KEPT = {"mud": 0, "mud1": 1, "mud2": 2}                             # the kit's own smudges; with a number: its shades meet in a noise of so many texels instead of a line
MUDDY = {"jersey00": "jersey00", "pants00": "pants00", "sleeve00": "sleeve00", "sleeve256": "sleeve00", "socks00": "socks00"}      # pictures that take the original game's smudges, and whose
WET_SHARE, WET_OFF, WET_SHADES, MUD_SHADES, NOISE = 93, 12, 216, 236, 24              # percent of the dry cloth; the difference from which a smudge gets shades of its own; how many, for smudges too; and how far apart two shades may lie that are mixed


def width(raw):
    """The offset width an encoded chunk was made with (it follows from the stream's own header)."""
    c = T.parse_chunks(raw)[0]; return T.decode_chunk(raw, c)[1].offset_bits


def encode(decoded, info, chunk, stored=None, optimal=False, bits=None):
    """Smallest stream over the offset widths (the retail packer's greedy parse; ``optimal`` is 1 to 3 percent smaller and slow). With ``stored`` it is filled to that size by the retail-style lossless
    fill (longer tokens, not zeros), so the loader's in-place scratch stays small; what does not fit there is packed the slow, tight way by itself. ``bits``: the best width when it is already known (one try instead of four, same bytes)."""
    pack = (lambda b: F.compress_optimal(decoded, stream_tag=info.stream_tag, offset_bits=b)) if optimal else (
        lambda b: T.compress_vc_lz(decoded, stream_tag=info.stream_tag, offset_bits=b, max_encoded_size=1 << 20, max_candidate_comparisons=400_000_000)[0])
    best = min((pack(b) for b in ((bits,) if bits else WIDTHS)), key=len)
    if stored is not None and not optimal and (len(best) + 16) & ~15 > stored: return encode(decoded, info, chunk, stored, True, bits)      # 2 to 5 percent smaller: always tried before a picture is refused
    size = (len(best) + 16) & ~15      # always a spare byte: the game's unpacker fetches one more flag byte when the token count is a multiple of 8
    if stored is not None:
        kf.require(size <= stored and stored % 16 == 0, f'needs {size} bytes, has {stored}')
        if stored > size: best = F.fill_stream(best, decoded, stored - 1, slack=15)[0]    # the same spare byte
        size = stored
    scratch = (max(T.minimum_vc_lz_overlap_scratch(best, size, len(decoded)), size - len(best), size - len(decoded), 16) + 15) & ~15
    body = best + bytes(size - len(best)); T.check_vc_lz_native(body, size, scratch, decoded)
    raw = T.HEADER.pack(chunk.kind.encode(), size, chunk.system_bytes, len(decoded) - chunk.system_bytes, T.COMPRESSED_SENTINEL, scratch, 0, 0) + body
    kf.require(T.decode_chunk(raw, T.parse_chunks(raw)[0])[0] == decoded, 'read-back differs')
    return raw


def build_digit(span, rgba):
    """A digit's TXTR chunk with a new square RGBA picture (64 or 128, or 32): same record, own size, palette and mips."""
    import nfl_tset_png_import as P
    chunk = T.parse_chunks(span)[0]; decoded, info = T.decode_chunk(span, chunk); tex = T.parse_texture(decoded, chunk)
    side = rgba.shape[0]; kf.require(tex.format_name == 'P8' and rgba.shape == (side, side, 4) and side in (32, 64, 128), f'{tex.name}: size {rgba.shape}')
    count = side.bit_length() - 3                                   # retail: 32 has 3 levels, 64 has 4
    levels = [P.MipLevel(i, a.shape[1], a.shape[0], np.ascontiguousarray(a).tobytes()) for i, a in enumerate(mips(rgba, count))]
    palette, planes, _ = P.quantize_levels(levels, 256)
    pixels = b''.join(T.swizzle_2d(i, v.width, v.height, 1) for v, i in zip(levels, planes))
    system = bytearray(decoded[:chunk.system_bytes])
    at = next(o for o in range(0x20, len(system) - 23, 4) if struct.unpack_from('<I', system, o + 12)[0] & 0xffff == 0xB29 and struct.unpack_from('<I', system, o + 20)[0] >> 28 == 8)
    kf.require(struct.unpack_from('<I', system, at + 4)[0] == 0, 'unexpected descriptor')
    struct.pack_into('<III', system, at + 4, 0, len(pixels), 0xB29 | count << 16 | (side.bit_length() - 1) << 20 | (side.bit_length() - 1) << 24)
    return bytes(system) + pixels + P.palette_bytes(palette).ljust(1024, b'\0'), info, chunk


def textures(decoded, chunk):
    """Every texture of a decoded TSET or TXTR chunk: name, size, mips, offsets into the video part, swizzled or not."""
    if chunk.kind == "TSET":
        return [dict(t, desc=0x18 + i * 0x24 + 8 + struct.unpack_from("<i", decoded, 0x18 + i * 0x24 + 8)[0] - 1, linear=False)
                for i, t in enumerate(kf._tset_textures(decoded))]
    t = T.parse_texture(decoded, chunk)
    return [dict(name=t.name, pixel=t.pixel_offset, palette=t.palette_offset, width=t.width, height=t.height,
                 mips=t.mip_levels, linear=t.format_name == "VC_P8_LINEAR", desc=None)]


@functools.lru_cache(maxsize=64)
def _unswizzled(w, h):
    """Where each pixel of a swizzled plane lies: T.unswizzle_2d done once per size on the numbers 0, 1, 2 ... instead of pixel by pixel for every picture."""
    return np.frombuffer(T.unswizzle_2d(np.arange(w * h, dtype="<u4").tobytes(), w, h, 4), "<u4")


def planes(video, t, levels=None):
    """The index planes of one texture, largest first (only the first ``levels``)."""
    out, at = [], t["pixel"]
    for level in range(min(t["mips"], levels or t["mips"])):
        w, h = max(1, t["width"] >> level), max(1, t["height"] >> level); raw = video[at:at + w * h]; at += w * h
        kf.require(len(raw) == w * h, "a picture ends early"); a = np.frombuffer(raw, np.uint8); out.append((a if t["linear"] else a[_unswizzled(w, h)]).reshape(h, w))
    return out


def plane_bytes(levels, linear):
    return b"".join(np.ascontiguousarray(p, np.uint8).tobytes() if linear else
                    T.swizzle_2d(np.ascontiguousarray(p, np.uint8).tobytes(), p.shape[1], p.shape[0], 1) for p in levels)


def palette(video, t):
    return np.frombuffer(video[t["palette"]:t["palette"] + 1024], np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]].astype(np.int64)


DIGIT_NAMES = {n for p, (_, n) in PARTS.items() if p.startswith("digit_")}
DIGITS = range(13, 43)                                           # jersey, helmet and arm digits: one texture each, pasted on the cloth


EDGE_TRACE = 24                                                  # of 255


def _ring(shape):
    out = np.ones(shape, bool); out[1:-1, 1:-1] = False; return out


def digit_border(decoded, chunk):
    """Strongest alpha in the outermost rows and columns of a digit, per level. The game stretches these texels over the cloth beside the number, so all of them have to be clear."""
    video = decoded[chunk.system_bytes:]; t = textures(decoded, chunk)[0]; alpha = palette(video, t)[:, 3]
    return [int(alpha[p][_ring(p.shape)].max()) for p in planes(video, t)]


def clear_digit_border(decoded, chunk):
    """The digit with a clear outer ring in every small level, as in the 2004 game: averaging alone pulls the outline into it. The colour under the clear texels stays the outline's.
    At level 0 only a trace nobody sees (``EDGE_TRACE``) is taken away: more is a drawing, and that is finished with its own margin. None when nothing is to do."""
    video = bytearray(decoded[chunk.system_bytes:]); t = textures(decoded, chunk)[0]; pal = palette(video, t); levels = [p.copy() for p in planes(video, t)]; todo = False
    for n, level in enumerate(levels):
        ring = _ring(level.shape); hit = ring & (pal[level][..., 3] > 0)
        if n == 0 and pal[level][..., 3][ring].max() > EDGE_TRACE: continue
        for i in np.unique(level[hit]):
            clear = np.flatnonzero(pal[:, 3] == 0); far = np.abs(pal[clear, :3] - pal[i, :3]).max(1) if len(clear) else np.array([999]); free = np.setdiff1d(np.arange(256), np.concatenate([p.ravel() for p in levels]))
            if far.min() > 24 and len(free): to = free[-1]; pal[to] = [*pal[i, :3], 0]
            else: kf.require(len(clear) > 0, f"{t['name']}: no clear colour for the border"); to = clear[far.argmin()]
            level[hit & (level == i)] = to; todo = True
    if not todo: return None
    raw = plane_bytes(levels, t["linear"]); video[t["pixel"]:t["pixel"] + len(raw)] = raw; video[t["palette"]:t["palette"] + 1024] = np.ascontiguousarray(pal[:, [2, 1, 0, 3]], np.uint8).tobytes()
    return bytes(decoded[:chunk.system_bytes]) + bytes(video)


def picture(decoded, chunk, name):
    """Level 0 of one texture as RGBA."""
    video = decoded[chunk.system_bytes:]; t = next((t for t in textures(decoded, chunk) if t["name"] == name), None)
    kf.require(t is not None, f"no texture {name} in chunk {chunk.index}")
    return palette(video, t)[planes(video, t, 1)[0]].astype(np.uint8)


def _keys(rgba):
    a = rgba.reshape(-1, 4).astype(np.int64)
    return a[:, 0] << 24 | a[:, 1] << 16 | a[:, 2] << 8 | a[:, 3]


def _mud(old_clean, old_mud, used, new_clean, slots):
    """The muddy palette for the new clean one, by the rule the chunk's own twin follows."""
    rule = kf.mud_rule(old_clean, old_mud, used)
    if rule in kf.MUD_RULES:
        out = old_mud.copy(); out[slots] = kf.MUD_RULES[rule](new_clean)[slots]; return out
    both, mud = np.concatenate([new_clean, old_clean]), np.concatenate([old_mud, old_mud])
    return kf.pair_mud(both, mud, [int(s) for s in slots], [int(u) + 256 for u in used])[:256]


def _recoloured(old, used0, used, base_plane, new):
    """The palette that turns the old index plane into ``new`` exactly, or None when the drawing changed. Entries only the
    smaller levels use move like their nearest neighbour."""
    index = base_plane.reshape(-1); n = new.reshape(-1, 4).astype(np.int64); first = np.zeros(256, np.int64)
    values, at = np.unique(index, return_index=True); first[values] = at
    if not (n[first[index]] == n).all():
        return None
    out = old.copy(); out[values] = n[first[values]]
    for e in sorted(set(used) - set(used0)):
        j = values[((old[values] - old[e]) ** 2).sum(1).argmin()]; out[e] = np.clip(old[e] + out[j] - old[j], 0, 255)
    return out


def _joint(columns, levels):
    """One index plane chain for several pictures at once. ``columns``: per level an array (h, w, k). Level 0 is exact; spare
    entries go to the smaller levels' worst colours. None when level 0 needs more than 256 entries."""
    k = columns[0].shape[2]; flat = columns[0].reshape(-1, k); entries, inverse = np.unique(flat, axis=0, return_inverse=True)
    if len(entries) > 256:
        return None
    entries = entries.astype(np.int64); out = [inverse.reshape(columns[0].shape[:2]).astype(np.uint8)]
    if levels > 1:
        rest, inv, count = np.unique(np.concatenate([c.reshape(-1, k) for c in columns[1:]]), axis=0, return_inverse=True, return_counts=True)
        rest = rest.astype(np.int64); best = np.full(len(rest), np.iinfo(np.int64).max); pick = np.zeros(len(rest), np.int64)
        def take(i):
            d = ((rest - entries[i]) ** 2).sum(1); m = d < best; best[m] = d[m]; pick[m] = i
        for i in range(len(entries)): take(i)
        while len(entries) < 256 and best.max() > 0:
            entries = np.concatenate([entries, rest[(best * count).argmax()][None]]); take(len(entries) - 1)
        index = pick[inv.reshape(-1)].astype(np.uint8); at = 0
        for c in columns[1:]:
            size = c.shape[0] * c.shape[1]; out.append(index[at:at + size].reshape(c.shape[:2])); at += size
    return out, entries


#: The wet sock of the original disc in percent of the dry one, (row of 64, share): the trousers' share at the knee, darker toward the shoe.
WET_SOCK = (0, 93), (14, 93), (32, 86), (50, 83), (63, 62)


def _sock_shares(height):
    """WET_SOCK for every row of a sock ``height`` rows high, in thousandths (whole numbers, so that every machine gets the same)."""
    out = []
    for y in range(height):
        at = y * 6300 // max(height - 1, 1); (a, p), (b, q) = next(pair for pair in zip(WET_SOCK, WET_SOCK[1:]) if at <= pair[1][0] * 100); out.append(p * 10 + (q - p) * (at - a * 100) // ((b - a) * 10))
    return np.array(out, np.int64)


def mud_maps(read, spec, strict=False):
    """The smudges of the original game, one drawing for all its uniforms, read from the disc that is being built: ``spec`` = {texture name: {"colour": the mud's, "from": {kit: [checksum of its dry
    picture, of its wet one]}}}, ``read(kit)`` = its package. {texture name: (what shines through in thousandths per texel, colour)}; a name is missing when a kit there is no longer the original's."""
    maps, seen = {}, {}
    for name, row in sorted(spec.items()):
        colour = np.array(row["colour"], np.int64); over = under = 0
        for kit, pins in sorted(row["from"].items()):
            if kit not in seen: seen[kit] = read(kit)
            if seen[kit] is None: break
            chunk = T.parse_chunks(seen[kit])[WET[name]]; decoded = T.decode_chunk(seen[kit], chunk)[0]; pair = [picture(decoded, chunk, n) for n in (name, name + "_mud")]
            if [sha_rgba(a) for a in pair] != pins: break
            dry, wet = (a[..., :3].astype(np.int64) - colour for a in pair); over = over + (wet * dry).sum(2); under = under + (dry * dry).sum(2)
        else: maps[name] = np.clip(over * 1000 // np.maximum(under, 1), 0, 1000).astype(np.uint16), tuple(row["colour"])
    kf.require(not strict or set(maps) == set(spec), f"the original's smudges are not on this disc: {sorted(set(spec) - set(maps))}")
    return maps


def _muddy(dry, mud, block=1):
    """``dry`` under the smudges of ``mud`` (one of mud_maps()); a picture twice as large gets them twice as large, with soft steps. ``block``: their share is the same in so many texels each way, which packs far smaller."""
    through, colour = mud; through = through.astype(np.int64); f = dry.shape[0] // through.shape[0]; kf.require(f in (1, 2) and dry.shape[:2] == (through.shape[0] * f, through.shape[1] * f), "the smudges do not fit this picture")
    if f == 2:
        a = np.pad(through.repeat(2, 0).repeat(2, 1), 1, mode="edge"); through = sum(a[y:a.shape[0] - 2 + y, x:a.shape[1] - 2 + x] for y in range(3) for x in range(3)) // 9
    if block > 1: h, w = through.shape; through = ((through.reshape(h // block, block, w // block, block).sum((1, 3)) + block * block // 2) // (block * block)).repeat(block, 0).repeat(block, 1)
    return np.dstack([((dry[..., :3].astype(np.int64) * through[..., None] + (1000 - through)[..., None] * np.array(colour, np.int64) + 500) // 1000).astype(np.uint8), dry[..., 3]])


def second_picture(dry0, wet0, dry, how, mud=None):
    """The wet and dirty picture (one and the same in this game) for a new dry one, texel by texel. A number: that many
    percent of the dry picture, nothing of an older drawing. ``disc``: the original game's smudges, ``mud`` from mud_maps() (``disc2``: in blocks of 2 x 2 texels, for a package short of room). ``sock``: the shares of WET_SOCK, row by row. ``mud``: the kit's own smudges stay: where the dry colour is (nearly) the old one the second picture stays as it was, elsewhere the
    new colour gets the smudge that lay there."""
    if how in DISC: return _muddy(dry, mud, DISC[how])
    a, w, d = (x[..., :3].astype(np.int64) for x in (dry0, wet0, dry))
    if how == "sock": return np.dstack([((d * _sock_shares(len(d))[:, None, None] + 500) // 1000).astype(np.uint8), dry[..., 3]])
    out = (d * (WET_SHARE if how in KEPT else how) + 50) // 100
    if how in KEPT:
        same = np.abs(d - a).max(2) <= 8; edge = np.pad(~same, 1); same &= ~(edge[:-2, 1:-1] | edge[2:, 1:-1] | edge[1:-1, :-2] | edge[1:-1, 2:])      # the soft edge of an old mark goes with it
        cloth = same & (a.sum(2) > 270); share = np.where(cloth[..., None], np.minimum(w * 1000 // np.maximum(a, 1), WET_SHARE * 10), 0)
        size = (cloth.shape[0] + 1, cloth.shape[1] + 1); total, count = np.zeros((*size, 3), np.int64), np.zeros(size, np.int64)
        total[1:, 1:] = share.cumsum(0).cumsum(1); count[1:, 1:] = cloth.cumsum(0).cumsum(1); found = cloth.copy(); y, x = np.indices(cloth.shape)
        for r in (2, 4, 8, 16):                                    # a new colour, or cloth where an old mark was: the smudge of the cloth around it
            y0, y1, x0, x1 = np.maximum(y - r, 0), np.minimum(y + r + 1, size[0] - 1), np.maximum(x - r, 0), np.minimum(x + r + 1, size[1] - 1)
            box = lambda m: m[y1, x1] - m[y0, x1] - m[y1, x0] + m[y0, x0]
            n = box(count); m = ~found & (n * 8 >= (y1 - y0) * (x1 - x0)); share[m] = box(total)[m] // n[m][:, None]; found |= m
        share[~found] = WET_SHARE * 10; out = (d * share + 500) // 1000; out[same] = w[same]
    return np.dstack([out.astype(np.uint8), dry[..., 3]])


def wet_in_slots(decoded, chunk, name, wanted):
    """The second picture nearest to ``wanted`` that keeps the drawing: every colour number shows the mean of what is wanted where it lies."""
    t = next(t for t in textures(decoded, chunk) if t["name"] == name + "_mud"); plane = planes(decoded[chunk.system_bytes:], t)[0].reshape(-1); n = np.bincount(plane, minlength=256)
    total = np.stack([np.bincount(plane, wanted[..., c].reshape(-1).astype(np.int64), 256) for c in range(3)], 1).astype(np.int64); colours = palette(decoded[chunk.system_bytes:], t); used = n > 0
    colours[used, :3] = ((total + n[:, None] // 2) // np.maximum(n, 1)[:, None])[used]; return colours, colours[plane].reshape(wanted.shape).astype(np.uint8)


def shades(own, wanted, colours, width=0, block=1):
    """``wanted`` (n, 3) in at most ``colours`` colours. ``own``: the group of each texel, 0 to the last; a colour serves one group only. The group whose colours differ most is parted first.
    With the picture's ``width`` two neighbouring shades meet in a fine, fixed noise (of ``block`` texels) instead of a contour line."""
    q, back, n = np.unique(np.concatenate([own.reshape(-1, 1), wanted.astype(np.int64)], 1), axis=0, return_inverse=True, return_counts=True)
    def entry(number, rows):                                       # whole numbers only, so that every machine parts alike: (loss, number, rows, axis, sums, count)
        c, m = q[rows, 1:], n[rows]; count = int(m.sum()); sums = (c * m[:, None]).sum(0); loss = [int(x) * count - int(y) ** 2 for x, y in zip((c * c * m[:, None]).sum(0), sums)]
        return -(sum(loss) // count), number, rows, loss.index(max(loss)), sums, count
    groups = int(own.max()) + 1; heap = [entry(i, np.flatnonzero(q[:, 0] == i)) for i in range(groups)]; heapq.heapify(heap); number = groups
    while len(heap) < colours and heap[0][0] < 0:
        _, _, rows, axis, sums, count = heapq.heappop(heap); low = q[rows, 1 + axis] * count <= sums[axis]
        for part in (rows[low], rows[~low]): heapq.heappush(heap, entry(number, part)); number += 1
    out = np.zeros((len(q), 3), np.int64)
    for _, _, rows, _, sums, count in heap: out[rows] = (sums + count // 2) // count
    back = back.reshape(-1)
    if not width: return out[back].astype(np.uint8)
    other, part = out.copy(), np.zeros(len(q), np.int64)           # for every colour the shade on its other side and how far it lies toward that one, in 64ths
    for g in range(groups):
        rows = np.flatnonzero(q[:, 0] == g); have = np.unique(out[rows], axis=0)
        if len(have) < 2: continue
        near = have[((q[rows, None, 1:] - have[None]) ** 2).sum(2).argmin(1)]; way = have[None] - near[:, None]; long = (way ** 2).sum(2); on = (way * (q[rows, 1:] - near)[:, None]).sum(2)
        good = np.where((on > 0) & (np.abs(way).max(2) <= NOISE), on * on * 16 // np.maximum(long, 1) - long // 4, -1); best = good.argmax(1); line = np.arange(len(rows)); ok = good[line, best] > 0
        out[rows] = near; other[rows] = np.where(ok[:, None], have[best], near); part[rows] = np.where(ok, on[line, best] * 64 // np.maximum(long[line, best], 1), 0)
    y, x = np.divmod(np.arange(len(back), dtype=np.int64), width); x, y = x // block, y // block; there = ((x * 49471 + y * 37345) & 65535) >> 10
    return np.where((there < part[back])[:, None], other[back], out[back]).astype(np.uint8)


def wet_shades(decoded, chunk, name, wanted, colours=WET_SHADES, noise=0):
    """The second picture with new colour numbers, at most ``colours``; every other picture that shares them stays exact: under each of their colour sets
    the wet ones are parted where most is lost. The numbers left over serve the small levels. None when no number is free."""
    ts = textures(decoded, chunk); t = next(t for t in ts if t["name"] == name + "_mud"); video = decoded[chunk.system_bytes:]; plane = planes(video, t)[0].reshape(-1)
    others = np.concatenate([np.zeros((256, 1), np.int64), *(palette(video, x) for x in ts if x["pixel"] == t["pixel"] and x is not t)], 1)      # none: a drawing of its own
    _, own = np.unique(others, axis=0, return_inverse=True); u, own = np.unique(own.reshape(-1)[plane], return_inverse=True)
    top = 256 if len(ts) == 2 else 232                             # several pictures one after the other must not use up what the small levels need
    if len(u) >= top: return None
    colours = top if len(u) > 200 else min(top, max(colours, len(u) + 16))      # a rich dry picture leaves few: the smudges need them all
    return np.dstack([shades(own, wanted[..., :3].reshape(-1, 3), colours, wanted.shape[1] if noise else 0, noise).reshape(*wanted.shape[:2], 3), wanted[..., 3]])


def with_wet(old, old_chunk, made, rows, muds=None):
    """A finished chunk ``made`` (decoded, info, chunk) with the second pictures of ``rows`` {texture name: [how, checksum, most colours where the package is short of room]}; ``old``: the decoded chunk before
    the finished art, it holds the smudges. (chunk as ``made``, names that came out with another checksum). The dry pictures never change."""
    other = []
    for name, (how, after, *most) in rows.items():
        decoded, info, chunk = made; noise = DISC.get(how) or KEPT.get(how, 0); dry, had = picture(decoded, chunk, name), picture(old, old_chunk, name); wanted = second_picture(had, picture(old, old_chunk, name + "_mud"), dry, how, (muds or {}).get(name))
        colours, got = wet_in_slots(decoded, chunk, name, wanted)
        better = wet_shades(decoded, chunk, name, wanted, *(most or [MUD_SHADES if noise else WET_SHADES]), noise) if (np.abs(got[..., :3].astype(int) - wanted[..., :3]).max(2) > (3 if noise else WET_OFF)).mean() > .01 else None
        if better is not None:
            *made, notes = replace(encode(decoded, info, chunk), {name: dry, name + "_mud": better}); got = better; kf.require(not notes, f"{name}: the wet picture needs a drawing of its own")
        else:
            video = bytearray(decoded[chunk.system_bytes:]); q = next(t for t in textures(decoded, chunk) if t["name"] == name + "_mud")["palette"]; lut = colours.astype(np.uint8)[:, [2, 1, 0, 3]]; video[q:q + 1024] = lut.tobytes(); made = decoded[:chunk.system_bytes] + bytes(video), info, chunk
        if after and sha_rgba(got) != after: other.append(name)
    return tuple(made), other


def replace(span, new):
    """A chunk with new level 0 pictures ``{texture name: RGBA}``, same sizes. (decoded, info, chunk, notes).
    A second picture (NAME_mud) given beside its dry one is written as given; otherwise it follows the dry one colour by colour."""
    chunk = T.parse_chunks(span)[0]; decoded, info = T.decode_chunk(span, chunk); system = bytearray(decoded[:chunk.system_bytes])
    video = bytearray(decoded[chunk.system_bytes:]); old_video = bytes(video); ts = textures(decoded, chunk); by = {t["name"]: t for t in ts}; notes = []
    kf.require(not set(new) - set(by), f"no texture {sorted(set(new) - set(by))} in this chunk")
    for name, art in new.items():
        kf.require(art.shape == (by[name]["height"], by[name]["width"], 4), f"{name}: size {art.shape[1]}x{art.shape[0]}, the game's is {by[name]['width']}x{by[name]['height']}")
    pal = {t["name"]: palette(old_video, t) for t in ts}; bgra = lambda p: np.ascontiguousarray(p[:, [2, 1, 0, 3]], np.uint8).tobytes()
    put = lambda name, p: video.__setitem__(slice(by[name]["palette"], by[name]["palette"] + 1024), bgra(p))
    new = dict(new)
    for name in list(new):                                       # a twin with a drawing of its own (socks of nine kits)
        twin = by.get(name + "_mud")
        if name + "_mud" not in new and twin and twin["pixel"] != by[name]["pixel"]:
            new[name + "_mud"] = kf.MUD_RULES["darken_60"](new[name].reshape(-1, 4).astype(np.int64)).reshape(new[name].shape).astype(np.uint8)
    for at in sorted({t["pixel"] for t in ts}):
        group = [t for t in ts if t["pixel"] == at]; mine = [t["name"] for t in group if t["name"] in new]
        if not mine: continue
        lead = group[0]; kf.require(all((t["width"], t["height"], t["mips"]) == (lead["width"], lead["height"], lead["mips"]) for t in group), "mixed sizes on one plane")
        old = planes(old_video, lead); used0 = np.unique(old[0]); used = np.unique(np.concatenate([p.ravel() for p in old]))
        twin = lambda n: n + "_mud" if n + "_mud" in by and by[n + "_mud"]["pixel"] == at else None
        drawn = []
        for n in mine:
            p = None if n.endswith("_mud") or twin(n) in new else _recoloured(pal[n], used0, used, old[0], new[n])
            if p is None: drawn.append(n); continue
            put(n, p)
            if twin(n): put(twin(n), _mud(pal[n], pal[twin(n)], used, p, used))
        if not drawn: continue
        now = {t["name"]: palette(video, t) for t in group}
        stay = [t["name"] for t in group if t["name"] not in drawn and t["name"] not in [twin(n) for n in drawn]]
        chain = {n: mips(new[n], lead["mips"]) for n in drawn}
        if chunk.kind == "TXTR" and lead["name"] in DIGIT_NAMES:            # the outer ring is clear before the colours are counted, so it keeps its own colour
            for levels in chain.values():
                for level in levels[1:]: level[_ring(level.shape[:2]), 3] = 0
        def columns(names, kept):
            return [np.concatenate([now[n][old[i]] for n in kept] + [chain[n][i].astype(np.int64) for n in names], axis=2) for i in range(lead["mips"])]
        def write(names, kept, built, offset):
            levels, entries = built; raw = plane_bytes(levels, lead["linear"]); video[offset:offset + len(raw)] = raw
            for j, n in enumerate([*kept, *names]):
                p = np.zeros((256, 4), np.int64); p[:len(entries)] = entries[:, 4 * j:4 * j + 4]; put(n, p)
                if n in names and twin(n) and twin(n) not in names: put(twin(n), _mud(pal[n], pal[twin(n)], used, p, np.arange(len(entries))))
        built = _joint(columns(drawn, stay), lead["mips"])
        if built: write(drawn, stay, built, at); continue
        todo = list(drawn)                                       # the pictures that stay keep the old plane; the others share as few new ones as hold them
        while todo:
            names = []
            for n in list(todo):
                if _joint(columns([*names, n], [])[:1], 1): names.append(n); todo.remove(n)
            kf.require(names, f"{todo[0]}: more than 256 colours" if todo else "nothing to place")
            offset = (len(video) + 127) & ~127; size = sum(p.size for p in old); video.extend(bytes(offset + ((size + 127) & ~127) - len(video)))
            write(names, [], _joint(columns(names, []), lead["mips"]), offset); notes.append(f"own plane for {', '.join(names)}")
            for n in names:
                for m in filter(None, (n, twin(n))): kf.require(by[m]["desc"] is not None, "single texture without room"); struct.pack_into("<I", system, by[m]["desc"] + 4, offset)
    return bytes(system) + bytes(video), info, chunk, notes


def rebuild_chunks(package, changed, widths=None, whole=False):
    """The package with ``changed`` {chunk number: (decoded, info, chunk)}, same total size; the spare room goes behind the torso stream.
    ``widths`` {chunk number as text: offset width}: found when the art was packed, saves three of four tries.
    b82: when the chunks up to the last changed one cannot take it even packed tight (10A0 with the digits' measurements), the
    blocks behind it are laid anew as well (``whole``): the relief pictures there (RELIEF) were written in their old places, padded, and
    give their spare room back; every other block behind keeps its bytes (the bench picture is compiled in its own place later).
    Every picture reads back as it was."""
    known = lambda i: (widths or {}).get(str(i))
    cs = T.parse_chunks(package); span = lambda i: package[cs[i].offset:cs[i].end_offset]
    kf.require([c.kind for c in cs[:5]] == ["Unif"] + ["TSET"] * 4, "not a kit package"); kf.require(changed, "nothing to change")
    if not {1, 2} & set(changed):                                          # neither jersey nor pants: what fits where it lies is changed there, and every other block stays as it is
        out, found = bytearray(package), {}
        for i in sorted(changed):
            found[str(i)] = known(i) or width(encode(*changed[i]))
            try: out[cs[i].offset:cs[i].end_offset] = encode(*changed[i], len(span(i)) - 32, bits=found[str(i)])
            except ValueError: break                                       # too big even when packed tight: the whole package has to move
        else:
            kf.require(len(out) == len(package) and [(c.kind, c.offset) for c in T.parse_chunks(bytes(out))] == [(c.kind, c.offset) for c in cs], "package layout changed")
            return bytes(out), dict(spare=0, in_place=True, widths=found)
    near = max([3, *changed]) + 1; last = len(cs) if whole else near
    end = cs[last].offset if last < len(cs) else cs[-1].end_offset; total = end - cs[1].offset      # kit 36 changes its last chunk
    torso = changed.get(1) or (*T.decode_chunk(package, cs[1]), cs[1])
    parts = {i: encode(*changed[i], bits=known(i)) if i in changed else encode(*T.decode_chunk(package, cs[i]), cs[i], bits=known(i)) if i == 2 else span(i) for i in range(2, last)}
    for i in range(near, last) if whole else ():                          # a relief picture written in its old place gives its padding back
        if i in RELIEF and cs[i].kind in ("TSET", "TXTR"):
            again = encode(*T.decode_chunk(package, cs[i]), cs[i])
            if len(again) < len(parts[i]): parts[i] = again
    first = encode(*torso, bits=known(1)); room = total - len(first) - sum(map(len, parts.values()))
    if room < 0 and widths: return rebuild_chunks(package, changed, whole=whole)       # not the pictures the widths were found for: look again
    tight = set()
    mine = {1, 2, *changed}
    for i in sorted(range(1, last), key=lambda i: (i not in mine, -len(first if i == 1 else parts[i]))):      # too big: the slower, tighter packing until it fits, the largest first; blocks nobody changed come last
        if room >= 0: break
        if cs[i].kind not in ("TSET", "TXTR") or i >= near and i not in RELIEF: continue      # the bench picture behind needs its room (it is compiled in place)
        source = torso if i == 1 else changed[i] if i in changed else (*T.decode_chunk(package, cs[i]), cs[i]); now = first if i == 1 else parts[i]
        new = encode(*source, optimal=True, bits=width(now))
        if len(new) >= len(now): continue
        room += len(now) - len(new); tight.add(i)
        if i == 1: first = new
        else: parts[i] = new
    if room < 0 and not whole: return rebuild_chunks(package, changed, widths, whole=True)
    kf.require(room >= 0, f"short by {-room} bytes")
    if room: first = encode(*torso, len(first) - 32 + room, optimal=1 in tight, bits=width(first))
    out = package[:cs[1].offset] + first + b"".join(parts[i] for i in range(2, last)) + package[end:]
    kf.require(len(out) == len(package) and [c.kind for c in T.parse_chunks(out)] == [c.kind for c in cs], "package layout changed")
    return out, dict(spare=room, **({"tight": sorted(tight)} if tight else {}), **({"whole": True} if whole else {}), widths={str(i): width(first if i == 1 else parts[i]) for i in sorted({1, 2, *changed})})


def _scaled(rgba, size):
    """The picture at ``size`` (a whole multiple), each texel repeated: the base of the double-size sleeve."""
    by = size // rgba.shape[1]
    return rgba.repeat(by, 0).repeat(by, 1) if by > 1 else rgba


def pack_picture(old, new):
    """(recolour rows, paint RGBA or None) with ``unpack_picture(old, ...) == new``."""
    old = _scaled(old, new.shape[1]); ko, kn = _keys(old), _keys(new); u, inv = np.unique(ko, return_inverse=True); v, jn = np.unique(kn, return_inverse=True)
    pairs, count = np.unique(inv.astype(np.int64) * len(v) + jn, return_counts=True); to = u.copy()
    for i in np.argsort(count, kind="stable"): to[pairs[i] // len(v)] = v[pairs[i] % len(v)]
    rows = [[f"{a:08x}", f"{b:08x}"] for a, b in zip(u.tolist(), to.tolist()) if a != b]; left = to[inv] != kn
    if not left.any(): return rows, None
    kf.require(not {_keys(np.array(m)[None, None])[0] for m in (PAINT_KEEP, PAINT_OLD)} & set(v.tolist()), "a picture uses a marker colour")
    paint = np.zeros(new.shape, np.uint8); paint[:] = PAINT_KEEP; flat = paint.reshape(-1, 4); flat[left] = new.reshape(-1, 4)[left]; flat[left & (ko == kn)] = PAINT_OLD
    return rows, paint


def unpack_picture(old, rows, paint, size=None):
    """The finished picture from the one on the disc."""
    old = _scaled(old, size or old.shape[1]); out = old.reshape(-1, 4).copy(); keys = _keys(old)
    if rows:
        table = np.array([[int(a, 16), int(b, 16)] for a, b in rows], np.int64); table = table[np.argsort(table[:, 0])]
        at = np.clip(np.searchsorted(table[:, 0], keys), 0, len(table) - 1); hit = table[at, 0] == keys; to = table[at, 1][hit]
        out[hit] = np.stack([to >> 24, to >> 16 & 255, to >> 8 & 255, to & 255], 1)
    if paint is not None:
        kf.require(paint.shape == old.shape, "paint picture size"); p = paint.reshape(-1, 4); keep, was = ((p == m).all(1) for m in (PAINT_KEEP, PAINT_OLD))
        out[~keep] = p[~keep]; out[was] = old.reshape(-1, 4)[was]
    return out.reshape(old.shape)


def document(path=None):
    d = json.loads(Path(path or DATA).read_text(encoding="utf-8")); kf.require(d.get("schema") == SCHEMA, "unexpected uniform art schema")
    lists = d.pop("recolours", []); rows = [row for parts in d["kits"].values() for row in parts.values() if "recolour" in row]
    kf.require(all(isinstance(r["recolour"], list) or type(r["recolour"]) is int and 0 <= r["recolour"] < len(lists) for r in rows), "bad recolour number")
    for row in rows:
        if type(row["recolour"]) is int: row["recolour"] = lists[row["recolour"]]
    kf.require(isinstance(d.get("sheets"), dict) and set(d["sheets"]) <= set(d["kits"]), "the sheet list does not match the kits")
    kf.require(all(k in d["kits"] and set(w) <= {"big", "small", "names"} and type(w.get("names", 0)) is int and all(b in WIDTHS for m in ("big", "small") for b in w.get(m, {}).values()) for k, w in d.get("widths", {}).items()), "bad width list")
    kf.require(all("torso" in d["kits"].get(k, {}) and k != v and v not in d.get("relief_from", {}) for k, v in d.get("relief_from", {}).items()), "bad relief list")
    kf.require(set(d.get("optional", [])) <= set(d["kits"]) - {k for pair in d.get("relief_from", {}).items() for k in pair}, "bad list of optional kits")
    # digits closer together: (as tens digit, as ones digit) in 64ths of the picture; a kit that keeps the game's digits adds their checksums
    kf.require(all(k[:2] in SHIFT_CLUBS and k in d["kits"] and len(v) == 10 and all(len(p) == 2 + (f"digit_jersey_{i}" not in d["kits"][k]) and all(0 <= c <= 16 for c in p[:2]) and all(isinstance(c, str) and len(c) == 64 for c in p[2:]) for i, p in enumerate(v))
                   for k, v in d.get("digit_shift", {}).items()), "bad digit spacing")
    kf.require(all(k in d["kits"] and len(v) == 2 and set(v) <= set(range(5)) and v[0] != v[1] for k, v in d.get("number_place", {}).items()), "bad number place list")
    kf.require(all(n in MUDDY.values() and set(m) == {"colour", "from"} and len(m["colour"]) == 3 and all(type(c) is int and 0 <= c < 256 for c in m["colour"]) and m["from"] and not any({q for q, (_, t) in PARTS.items() if t == n} & set(d["kits"].get(k, {})) or n in d.get("wet", {}).get(k, {}) for k in m["from"])
                   and all(len(p) == 2 and all(isinstance(c, str) and len(c) == 64 for c in p) for p in m["from"].values()) for n, m in d.get("mud", {}).items()), "bad list of smudges")
    # second pictures (wet and dirty): how it is made, "mud" (also "mud1", "mud2"), "disc" (also "disc2"), "sock" or the percent of the dry picture, its checksum, and fewer than 256 colours where the package is short of room
    kf.require(all(k in d["kits"] and set(v) <= {*WET, "sleeve256"} and all(len(w) in (2, 3) and all(type(m) is int and 0 < m < 256 for m in w[2:]) and (w[0] in KEPT or w[0] == "sock" and n == "socks00" or w[0] in DISC and n in MUDDY and MUDDY[n] in d.get("mud", {}) or type(w[0]) is int and 50 <= w[0] <= 100) and isinstance(w[1], str) and len(w[1]) == 64 for n, w in v.items())
                   for k, v in d.get("wet", {}).items()), "bad list of wet pictures")
    for kit, parts in d["kits"].items():
        for part, row in parts.items():
            if part == "splayer": kf.require({"big", "small"} <= set(row) <= {"big", "small", "cap"} and len(row.get("cap", range(6))) == 6 and all(set(row[k]) == {"before", "sources", "after"} for k in ("big", "small")), f"{kit}: bad bench row"); continue
            kf.require(part in PARTS and {"before", "after"} <= set(row), f"{kit}: unknown part {part}")
        kf.require("sleeve256" not in parts or "sleeve" in parts, f"{kit}: sleeve256 without its 128 version (64 MB consoles need it)")
    return d


def load_sheet(kit, digest, folder=None):
    """The paint sheet of one kit as RGBA; only the reviewed file is taken."""
    if digest is None: return None
    from io import BytesIO
    from PIL import Image
    data = (Path(folder or ART) / f"{kit}.png").read_bytes(); kf.require(hashlib.sha256(data).hexdigest() == digest, f"{kit}.png: not the reviewed file")
    with Image.open(BytesIO(data)) as im: return np.asarray(im.convert("RGBA"))


def _paint(sheet, row, shape):
    """A row's paint picture at full size: ``paint`` = [sheet x, sheet y, width, height, picture x, picture y]."""
    if "paint" not in row: return None
    kf.require(sheet is not None, "the kit's paint sheet is missing"); x, y, w, h, px, py = row["paint"]; out = np.zeros(shape, np.uint8); out[:] = PAINT_KEEP
    kf.require(sheet[y:y + h, x:x + w].shape == (h, w, 4) == out[py:py + h, px:px + w].shape, "a paint box leaves its sheet"); out[py:py + h, px:px + w] = sheet[y:y + h, x:x + w]
    return out


def names_decoded(span, rgba):
    """The name strip as a decoded chunk with every colour of ``rgba``, for a strip that needs more room than its old place. (decoded, info, chunk)."""
    chunk, decoded, info, texture = glyphs._one_txtr(span); levels = glyphs._names_levels(rgba, texture.mip_levels); palette, indices, _ = next(iter(glyphs._names_palettes(levels)))
    video = bytearray(decoded[chunk.system_bytes:]); at = texture.pixel_offset
    for index in indices: video[at:at + index.size] = index.tobytes(); at += index.size
    kf.require(at <= texture.palette_offset, "names: the small levels overlap the colours"); table = np.zeros((256, 4), np.uint8); table[:len(palette)] = palette
    video[texture.palette_offset:texture.palette_offset + 1024] = table[:, [2, 1, 0, 3]].tobytes(); return decoded[:chunk.system_bytes] + bytes(video), info, chunk


def _letters(span, art, tries=0):
    """glyphs.compile_names_rgba, which packs the strip with fewer and fewer colours until it fits its old place, up to 13 seconds a try. ``tries``: so many are
    known not to fit (found when the art was packed) and are left out, same bytes; -1: none fits."""
    if tries < 0: raise ValueError("the nameplate strip does not fit its stored span")
    compiled = glyphs.compile_names_rgba
    if tries: compiled = types.FunctionType(compiled.__code__, {**vars(glyphs), "_names_palettes": lambda levels: itertools.islice(glyphs._names_palettes(levels), tries, None)})
    return compiled(span, art)


def _names(package, parts, sheet, tries=0):
    """The package with new name letters and widths, both or neither. (package, parts written, parts already there, parts kept, {chunk number: decoded
    strip} when the letters need more room than their old place has)."""
    rows = {p: parts[p] for p in ("names", "names_widths") if p in parts}; spans = {}; todo, done, grown = {}, [], {}
    for part, index in (("names", glyphs.NAMES_CHUNK), ("names_widths", glyphs.NAME_CHUNK)):
        if part not in rows: continue
        c = T.parse_chunks(package)[index]; spans[part] = c, package[c.offset:c.end_offset]
        now = glyphs.names_level0(spans[part][1]) if part == "names" else [int(w) for _, w in glyphs.name_widths(spans[part][1])]
        state = sha_rgba(now) if part == "names" else now
        if state == rows[part]["after"]: done.append(part)
        elif state != rows[part]["before"]: return package, [], [], sorted(rows), {}
        else: todo[part] = now
    out = bytearray(package)
    for part, now in todo.items():
        c, span = spans[part]; row = rows[part]
        if part == "names":
            art = unpack_picture(now, row.get("recolour"), _paint(sheet, row, now.shape)); kf.require(sha_rgba(art) == row["after"], "names: the finished strip did not come out as pinned")
            try: new, _ = _letters(span, art, tries)
            except ValueError as e:
                if "does not fit its stored span" not in str(e): raise
                grown[glyphs.NAMES_CHUNK] = names_decoded(span, art); continue
            kf.require(sha_rgba(glyphs.names_level0(new)) == row["after"], "names: read back differs")
        else:
            new, _ = glyphs.compile_name_widths(span, row["after"]); kf.require([int(w) for _, w in glyphs.name_widths(new)] == row["after"], "names_widths: read back differs")
        kf.require(len(new) == len(span), "a name chunk changed its size"); out[c.offset:c.end_offset] = new
    return bytes(out), sorted(todo), done, [], grown


def halved(rgba):
    b = mips(rgba[..., :3], 2)[1]; return np.dstack([b, np.full(b.shape[:2], 255, np.uint8)])


def far_sources(package):
    """{map number: RGBA} of the kit's own torso, pants, sleeve (halved when it is 256) and socks, as they lie in the package."""
    cs = T.parse_chunks(package); out = {}
    for k, (index, name) in far.SOURCES.items():
        a = picture(T.decode_chunk(package, cs[index])[0], cs[index], name)
        out[k] = halved(a) if k == 3 and a.shape[0] == 256 else a
    return out


def far_picture(package):
    c = T.parse_chunks(package)[far.CHUNK]; return kf._sideline_rgba(package[c.offset:c.end_offset], "txtr", far.NAME)


def rebuild_far(package, sources, cap=None):
    """(package with the bench picture composed from the kit's pictures, the picture). ``cap``: (x, y, RGBA) laid over the bench player's cap, which no kit picture shows."""
    c = T.parse_chunks(package)[far.CHUNK]; span = package[c.offset:c.end_offset]
    full = far.compose(far_picture(package), sources); art = full
    if cap is not None: x, y, a = cap; full[y:y + a.shape[0], x:x + a.shape[1]] = a
    for step in (10, 12, 16, None):                                # a busy picture can need more room to unpack than its place has: then with colours in steps of 10
        try: new, _ = kf._sideline_compile(span, art); break
        except T.TxtrError:
            if step is None: raise
            art = full.copy(); art[..., :3] = np.clip((full[..., :3].astype(int) + step // 2) // step * step, 0, 255)
    kf.require(len(new) == len(span), "the bench picture changed its size")
    return package[:c.offset] + new + package[c.end_offset:], kf._sideline_rgba(new, "txtr", far.NAME)


def bench_in_256(package):
    """The package with its bench picture in 256 colours where it is a true colour one (the era kits step makes four of those), else None. It takes 45 instead of 175 KB
    of memory while both teams stand there, which a console with 64 MB does not have to spare. Every size of the picture is taken as it is, nothing is drawn anew."""
    cs = T.parse_chunks(package)
    if len(cs) <= far.CHUNK: return None                             # no bench picture in this package
    c = cs[far.CHUNK]; decoded, info = T.decode_chunk(package, c); t = T.parse_texture(decoded, c)
    if t.format_name != "A8R8G8B8": return None
    kf.require(t.name == far.NAME and t.pixel_offset == 0 and c.kind == "TXTR", "unexpected bench picture"); levels, at, video = [], c.system_bytes, b""
    for i in range(t.mip_levels):
        w, h = max(1, t.width >> i), max(1, t.height >> i); levels.append(np.frombuffer(T.unswizzle_2d(decoded[at:at + w * h * 4], w, h, 4), np.uint8).reshape(h, w, 4)); at += w * h * 4
    kf.require(at == len(decoded) and all((a[..., 3] == 255).all() for a in levels), "unexpected bench picture")
    flat = np.concatenate([a[..., [2, 1, 0]].reshape(-1, 3) for a in levels]); entries, plane = np.unique(shades(np.zeros(len(flat), np.int64), flat, 256), axis=0, return_inverse=True); plane = plane.reshape(-1).astype(np.uint8); at = 0
    for a in levels: video += plane_bytes([plane[at:at + a.shape[0] * a.shape[1]].reshape(a.shape[:2])], False); at += a.shape[0] * a.shape[1]
    colours = np.zeros((256, 4), np.uint8); colours[:, 3] = 255; colours[:len(entries), :3] = entries[:, ::-1]
    system = bytearray(decoded[:c.system_bytes]); struct.pack_into("<2I", system, t.descriptor_offset + 8, len(video), t.packed_format & ~0xFF00 | 0x0B00)
    span = encode(bytes(system) + video + colours.tobytes(), info, c, c.end_offset - c.offset - T.HEADER.size)
    kf.require(len(span) == c.end_offset - c.offset, "the bench picture changed its size"); return package[:c.offset] + span + package[c.end_offset:]


def sources_sha(sources):
    return hashlib.sha256("".join(sha_rgba(sources[k]) for k in sorted(sources)).encode()).hexdigest()


def digit_shift_clubs(path=None):
    return " and ".join(sorted({SHIFT_CLUBS[k[:2]] for k in document(path).get("digit_shift", {})}))


def with_fields(decoded, chunk, fields):
    """A digit's chunk carrying the centre routine's measurements (nfl2k5_number_kerning.FIELDS, from +0x1C) behind the
    texture's record, in padding every kit of the game leaves 0; the two floats of the spacing before b82 (``with_shift``) are replaced."""
    system = bytearray(decoded[:chunk.system_bytes]); at = 0x14 + struct.unpack_from("<i", system, 0x14)[0] - 1
    kf.require(chunk.kind == "TXTR" and struct.unpack_from("<I", system, at + 12)[0] & 0xFFFF == 0xB29 and at + kerning.FIELDS_END <= len(system), "not a digit picture")
    kf.require(len(fields) == kerning.FIELDS_END - kerning.SHIFT_TENS and not any(system[at + kerning.FIELDS_END:]), "the room behind the digit's record is in use")
    system[at + kerning.SHIFT_TENS:at + kerning.FIELDS_END] = fields; return bytes(system) + decoded[chunk.system_bytes:]


def fields_of(decoded, chunk):
    """The bytes ``with_fields`` wrote (zeros for a digit of the game)."""
    at = 0x14 + struct.unpack_from("<i", decoded, 0x14)[0] - 1
    return bytes(decoded[at + kerning.SHIFT_TENS:at + kerning.FIELDS_END]) if at + kerning.FIELDS_END <= chunk.system_bytes else bytes(kerning.FIELDS_END - kerning.SHIFT_TENS)


CENTRED = (("jersey", JERSEY_DIGITS, "digit_jersey"), ("arm", ARM_DIGITS, "digit_arm"))      # the families the centre routine measures (not the helmet)


def with_shift(decoded, chunk, columns):
    """A digit's chunk that says how far it goes toward its partner, ``columns`` = (as tens digit, as ones digit) in 64ths of the picture: two floats
    behind the texture's record, in padding every kit of the game leaves 0. Only the routine of nfl2k5_number_kerning reads them."""
    system = bytearray(decoded[:chunk.system_bytes]); at = 0x14 + struct.unpack_from("<i", system, 0x14)[0] - 1
    kf.require(chunk.kind == "TXTR" and struct.unpack_from("<I", system, at + 12)[0] & 0xFFFF == 0xB29 and at + kerning.SHIFT_ONES + 4 <= len(system), "not a digit picture")
    kf.require(not any(system[at + kerning.SHIFT_ONES + 4:]), "the room behind the digit's record is in use")
    struct.pack_into("<2f", system, at + kerning.SHIFT_TENS, -columns[0] / 64, columns[1] / 64); return bytes(system) + decoded[chunk.system_bytes:]


def shift_of(decoded, chunk):
    """What ``with_shift`` wrote, (as tens digit, as ones digit) in 64ths of the picture; (0, 0) for a digit of the game."""
    at = 0x14 + struct.unpack_from("<i", decoded, 0x14)[0] - 1 + kerning.SHIFT_TENS
    tens, ones = struct.unpack_from("<2f", decoded, at) if at + 8 <= chunk.system_bytes else (0, 0); return round(-tens * 64, 3) or 0, round(ones * 64, 3) or 0


def rebuild_kit(package, parts, sheet=None, big_sleeve=True, widths=None, gap=None, wet=None, muds=None):
    """One package with its finished pictures, then its bench picture (row ``splayer``; in 256 colours for a console with 64 MB). (new package or None, note dict).
    ``gap``: the gap between two digits over their height (nfl2k5_number_kerning.gap_of): every jersey and shoulder digit then carries the
    measurements of its own finished picture for the centre routine; None leaves the digits' records as they are."""
    new, info = _rebuild_both(package, parts, sheet, big_sleeve, widths, gap, wet, muds); light = None if big_sleeve or info["kept"] else bench_in_256(new or package)
    return (new, info) if light is None else (light, dict(info, written=[*info["written"], "splayer in 256 colours"]))


def _rebuild_both(package, parts, sheet, big_sleeve, widths, gap, wet, muds):
    new, info = _rebuild_field(package, {p: r for p, r in parts.items() if p != "splayer"}, sheet, big_sleeve, (widths or {}).get("big" if big_sleeve else "small"), (widths or {}).get("names", 0), gap, wet, muds); row = parts.get("splayer")
    if not row: return new, info
    cap = row.get("cap"); row = row["big" if big_sleeve else "small"]; now = new or package; state = sha_rgba(far_picture(now))
    if state == row["after"]: return new, dict(info, already=info["already"] + 1)
    if state != row["before"]: return new, dict(info, kept=[*info["kept"], "splayer"])
    sources = far_sources(now)
    if sources_sha(sources) != row["sources"]: return new, dict(info, kept=[*info["kept"], "splayer"])
    if cap is not None: x, y, w, h, px, py = cap; cap = px, py, sheet[y:y + h, x:x + w]
    out, made = rebuild_far(now, sources, cap)
    if sha_rgba(made) != row["after"]:
        # hf811 S1: its own picture and the kit's finished pictures are the pinned ones, so only this computer's arithmetic
        # made it differently (kf._luma); a release build still stops, a Build page build keeps it and says so
        kf.require(not build_steps.strict(), "splayer: the bench picture did not come out as pinned")
        return out, dict(info, written=[*info["written"], "splayer"], bench_unpinned=True)
    return out, dict(info, written=[*info["written"], "splayer"])


def _is_wet(package, chunk, name, row):
    """Whether the second picture is there already; for a row without a checksum (a disc without the original's smudges), so that a second run changes nothing."""
    now, how = T.decode_chunk(package, chunk); (made, _, c), _ = with_wet(now, chunk, (now, how, chunk), {name: row}); return bool((picture(made, c, name + "_mud") == picture(now, chunk, name + "_mud")).all())


def _rebuild_field(package, parts, sheet, big_sleeve, widths=None, tries=0, gap=None, wet=None, muds=None):
    """The pictures of the players on the field and the name letters. ``parts``: the document's rows."""
    before = package; package, named, there, kept, grown = _names(package, parts, sheet, tries)
    cs = T.parse_chunks(package); decoded = {}; todo = {}; done = len(there)
    for part, row in parts.items():
        if part in ("names", "names_widths"): continue
        if part == ("sleeve" if big_sleeve and "sleeve256" in parts else "sleeve256" if not big_sleeve else None): continue
        index, name = PARTS[part]
        if index not in decoded: decoded[index] = T.decode_chunk(package, cs[index])[0]
        now = picture(decoded[index], cs[index], name); state = sha_rgba(now)
        if state == row["after"]: done += 1; continue
        if state == row.get("or", {}).get("before"): row = dict(row["or"], after=row["after"])      # a build that has finished this picture once before
        if state != row["before"]: kept.append(part); continue
        size = 256 if part == "sleeve256" else row.get("size", now.shape[1]); art = unpack_picture(now, row.get("recolour"), _paint(sheet, row, (size if size != now.shape[1] else now.shape[0], size, 4)), size)
        kf.require(sha_rgba(art) == row["after"], f"{part}: the finished picture did not come out as pinned")
        todo.setdefault(index, {})[name] = (part, art)
    info = dict(written=sorted([*named, *(p for t in todo.values() for p, _ in t.values())]), already=done, kept=kept)
    moved = {}
    for family, chunks, part in CENTRED if gap is not None and not kept else ():   # b82: the measurements of the digits as the kit wears them after this step
        pictures = {}
        for n, index in enumerate(chunks):
            name = PARTS[f"{part}_{n}"][1]
            if index not in decoded: decoded[index] = T.decode_chunk(package, cs[index])[0]
            drawn = todo.get(index, {}).get(name)
            pictures[n] = drawn[1] if drawn else picture(decoded[index], cs[index], name)
        fields = kerning.record_fields(pictures, family, gap)
        if fields is None: info["not_centred"] = [*info.get("not_centred", ()), family]; continue
        for n, index in enumerate(chunks): moved[index] = fields[n]
    moved = {i: f for i, f in moved.items() if i in todo or with_fields(decoded[i], cs[i], f) != decoded[i]}
    if moved: info["digits_centred"] = len(moved)
    changed, notes = dict(grown), []
    for i in DIGITS if set(parts) != {"helmet_helmet02"} else ():  # digits that stay: only their small levels (none where nothing but the modern helmet is new)
        if i in todo or i >= len(cs) or cs[i].kind != "TXTR": continue
        old, how = T.decode_chunk(package, cs[i]); new = clear_digit_border(old, cs[i])
        if new is not None: decoded[i] = new; changed[i] = (new, how, cs[i])
    second = {}                                                     # the wet and dirty pictures, chunk by chunk; nothing of them when the kit keeps pictures of its own
    large = big_sleeve and "sleeve256" in parts; wet = {("sleeve00" if name == "sleeve256" else name): row for name, row in (wet or {}).items() if name != ("sleeve00" if large else "sleeve256")}
    for name, row in wet.items() if not kept else ():
        if row[0] in DISC and name not in (muds or {}):             # the disc no longer has the original's smudges: wet cloth without them, named in the note
            kf.require(not build_steps.strict(), f"{name}: no smudges to put on"); info["no_mud"] = [*info.get("no_mud", ()), name]; row = ["sock" if name == "socks00" else WET_SHARE, None, *row[2:]]; wet = {**wet, name: row}
        index = WET[name]; decoded.setdefault(index, T.decode_chunk(package, cs[index])[0])
        if index in todo or (sha_rgba(picture(decoded[index], cs[index], name + "_mud")) != row[1] if row[1] else not _is_wet(package, cs[index], name, row)): second.setdefault(index, {})[name] = row
    if not todo and not changed and not moved and not second: return (package if package != before else None), info
    for index, art in todo.items():
        span = package[cs[index].offset:cs[index].end_offset]
        if index == 3 and "sleeve256" in [p for p, _ in art.values()]: changed[3] = build_tset(span, art["sleeve00"][1][..., :3], 6); continue
        if index in DIGITS and (a := next(iter(art.values()))[1]).shape[1] != picture(decoded[index], cs[index], next(iter(art))).shape[1]: span = encode(*build_digit(span, a))      # 32 to 64
        *made, more = replace(span, {n: a for n, (_, a) in art.items()}); notes += more
        if index in DIGITS: made[0] = clear_digit_border(made[0], made[2]) or made[0]
        changed[index] = tuple(made)
    for index, fields in moved.items():
        made, how, c = changed.get(index) or (*T.decode_chunk(package, cs[index]), cs[index]); changed[index] = with_fields(made, c, fields), how, c
    for index, rows in second.items():
        made, other = with_wet(decoded[index], cs[index], changed.get(index) or (*T.decode_chunk(package, cs[index]), cs[index]), rows, muds)
        if other:                                                  # finished by an older version of this step: its smudges are gone from this disc
            kf.require(index not in todo and not build_steps.strict(), f"{', '.join(other)}: the wet picture did not come out as pinned"); info["wet_left"] = [*info.get("wet_left", ()), *other]; continue
        changed[index] = made; info["written"] = sorted([*info["written"], *(f"{n}_mud" for n in rows)])
    if not changed: return (package if package != before else None), info
    try: new, room = rebuild_chunks(package, changed, widths)
    except ValueError:
        # Other pictures than the ones the art was made for take more room than theirs (a preset on the original disc, without the SOFTDRINK
        # project: 23A0 keeps its old jersey and pants, and the new gloves no longer fit). Then the whole kit stays as it is and is named.
        if not kept or build_steps.strict(): raise
        return None, dict(written=[], already=done, kept=[*kept, *info["written"]], no_room=True)
    ns = T.parse_chunks(new)
    for i, (a, b) in enumerate(zip(cs, ns)):                      # read back: finished pictures exact, every other one as it was
        if i not in changed:
            if new[b.offset:b.end_offset] == package[a.offset:a.end_offset]: continue
            if a.kind in ("TSET", "TXTR"): kf.require(b.kind == a.kind and T.decode_chunk(new, b)[0] == T.decode_chunk(package, a)[0], f"chunk {i} changed")
            else: kf.require(new[b.offset:b.end_offset] == package[a.offset:a.end_offset], f"chunk {i} changed")
            continue
        if i in grown: kf.require(sha_rgba(glyphs.names_level0(new[b.offset:b.end_offset])) == parts["names"]["after"], "names: read back differs"); continue
        back = T.decode_chunk(new, b)[0]; drawn = todo.get(i, {}); twins = {n + "_mud" for n in drawn}
        kf.require(i not in moved or with_fields(back, b, moved[i]) == back, f"chunk {i}: the digit's measurements were not written")
        if i in DIGITS: kf.require(not any(digit_border(back, b)[1:]), f"digit chunk {i}: a small level is not clear at its edge")
        for t in textures(back, b):
            if t["name"].endswith("_mud") and t["name"][:-4] in second.get(i, ()): kf.require(wet[t["name"][:-4]][1] in (None, sha_rgba(picture(back, b, t["name"]))), f"{t['name']}: read back differs"); continue
            if t["name"] in twins: continue
            got = picture(back, b, t["name"]); want = drawn[t["name"]][1] if t["name"] in drawn else picture(decoded[i], a, t["name"])
            kf.require(got.shape == want.shape and (got == want).all(), f"{t['name']}: read back differs")
    return new, dict(info, **room, **({"planes": notes} if notes else {}))


#: old kits whose last name letter is no small c, by the checksum of that letter: a wide capital (Cowboys, Colts throwbacks, 44A0) or a c with a closed
#: opening (Saints, "MoCOY"). With the small c switched on (McMILLAN) they would print it, so it becomes their own capital C and the name reads as before.
#: By checksum, not by its look: in many good letters the outline closes the opening. New lettering has another checksum and stays as drawn.
NO_SMALL_C = {
    "075b696ce45c90c8": ("07A3", "07A4", "07A5", "07A6"),
    "cc490474448a5cd9": ("11A1", "11A2", "11A5", "44A0"),
    "9be502358812a4a0": ("11A6", "11A7"),
    "a56588fd6f2ec23f": ("11H1", "11H2", "11H5", "11H6", "11H7"),
    "d316df92625c38bb": ("17A3", "17H3"),
    "f5ce872ff0a374d6": ("17H0", "17H6"),
    "75c924f8482f9ea6": ("17H4", "17H5", "17H7"),
}


def capital_for_small_c(package):
    """The package with its own capital C, picture and width, in place of a letter that is no small c; None when there is nothing to do."""
    cs = T.parse_chunks(package); c, n = cs[glyphs.NAMES_CHUNK], cs[glyphs.NAME_CHUNK]; span = package[c.offset:c.end_offset]; name = package[n.offset:n.end_offset]
    if hashlib.sha256(glyphs.names_level0(span)[:, 928:960].tobytes()).hexdigest()[:16] not in NO_SMALL_C: return None
    chunk, decoded, _, texture = glyphs._one_txtr(span); widths = [int(w) for _, w in glyphs.name_widths(name)]; new = bytearray(decoded); at = chunk.system_bytes + texture.pixel_offset
    for level in range(texture.mip_levels):
        w, h = 1024 >> level, 32 >> level; plane = np.frombuffer(new, np.uint8, w * h, at).reshape(h, w); cell = 32 >> level; plane[:, 29 * cell:30 * cell] = plane[:, 5 * cell:6 * cell].copy(); at += w * h
    out = bytearray(package)
    if bytes(new) != decoded: out[c.offset:c.end_offset] = glyphs._rebuild(span, bytes(new))[0]
    struct.pack_into("<H", out, n.body_offset + glyphs.NAME_METRICS.start + 28 * 4 + 2, widths[4])        # this one only: some old tables hold widths the other writer refuses
    kf.require(len(out) == len(package), "a name chunk changed its size"); return bytes(out) if bytes(out) != package else None


def borrow_relief(package, donor, torso):
    """``package`` with the bump maps of jersey, sleeve and pants of the kit ``donor``, each in its old place. None when it has them already or wears another
    torso than ``torso`` (its checksum): then the kit is the player's own and stays as it is."""
    cs, ds = T.parse_chunks(package), T.parse_chunks(donor); out = bytearray(package)
    if sha_rgba(picture(T.decode_chunk(package, cs[1])[0], cs[1], "jersey00")) != torso: return None
    for i, name in RELIEF.items():
        a, b = cs[i], ds[i]; (now, info), (new, _) = T.decode_chunk(package, a), T.decode_chunk(donor, b); t = T.parse_texture(new, b)
        kf.require(T.parse_texture(now, a) == t and t.name == name and len(now) == len(new), f"{name}: the two kits store it differently")
        want = now[:a.system_bytes] + new[b.system_bytes:]
        if want == now: continue
        made = encode(want, info, a, a.end_offset - a.offset - 32)
        kf.require(len(made) == a.end_offset - a.offset, f"{name}: does not fit its old place")
        out[a.offset:a.end_offset] = made; back = T.parse_chunks(out)[i]; kf.require(T.decode_chunk(bytes(out), back)[0] == want, f"{name}: read back differs")
    return bytes(out) if bytes(out) != package else None


def _spans(disc, entry):
    """[(byte in the image, from, to)] of one archive entry; a package can lie across two archive files (24A10 does)."""
    out = []
    for p in disc.packs:
        lo, hi = max(entry.virtual_offset, p.virtual_start), min(entry.virtual_offset + entry.size, p.virtual_start + p.size)
        if lo < hi: out.append((disc.pack_extents[p.name].byte_offset + lo - p.virtual_start, lo - entry.virtual_offset, hi - entry.virtual_offset))
    kf.require(sum(b - a for _, a, b in out) == entry.size, "a package is not fully inside the archive")
    return out


PLACE_AT = 0x20 + 0x38                  # in the package: the word of the kit's own settings that says where the arm number stands


def number_place(package, pair):
    """The package with its arm number at place ``pair[1]`` (1 = on top of the shoulder), None when it is there. ``pair[0]``: the place this disc must have."""
    kf.require(T.parse_chunks(package)[0].kind == "Unif", "not a kit package"); now = int.from_bytes(package[PLACE_AT:PLACE_AT + 4], "little")
    if now == pair[1]: return None
    kf.require(now == pair[0], f"arm number place {now}, expected {pair[0]}")
    return package[:PLACE_AT] + pair[1].to_bytes(4, "little") + package[PLACE_AT + 4:]


#: Kits no retail disc has: the spare style that keeps a historic team's 2004 uniform (nfl2k5_historic_styles, part of the 25 more
#: Anniversary moments). Without that option they are not on the disc and no team can wear them, so there is nothing to paint.
HISTORIC_SPARES = frozenset(code + side + style for code, styles in (
    ("00", "9"), ("01", "14"), ("02", "4"), ("04", "3"), ("06", "13"), ("07", "10"), ("08", "7 8 9"), ("09", "10"), ("10", "7"), ("13", "6"), ("15", "7"), ("16", "12"),
    ("18", "8 9"), ("19", "8"), ("20", "5 6"), ("22", "6"), ("23", "13"), ("24", "12"), ("25", "8"), ("26", "5 6"), ("27", "8"), ("28", "9 14"), ("29", "10 11"),
    ("30", "5 14")) for style in styles.split() for side in "AH")
COMMANDERS_SPARES = frozenset(("29H11", "29A11"))                 # the classic Redskins' own index: only on a disc whose club is the Commanders
WORKER_MB = 400                         # measured peak of one worker with the largest kit, rounded up


def _read_spans(image, spans):
    """One kit package from the disc image, which is opened and closed for it."""
    with open(image, "rb", buffering=0) as f: return b"".join(_read_at(f, at, hi - lo) for at, lo, hi in spans)


def _read_at(f, at, size):
    f.seek(at); parts = []
    while size:
        part = f.read(size); kf.require(part, "the disc image ends early"); parts.append(part); size -= len(part)
    return b"".join(parts)


def _write_spans(image, spans, before, new):
    """One finished kit in its place, then read back. ``before``: checksum of the package it was made from."""
    old = _read_spans(image, spans); kf.require(hashlib.sha256(old).hexdigest() == before, "the disc changed underneath"); kf.require(len(old) == len(new), "a package changed its size")
    with open(image, "r+b", buffering=0) as f:
        for at, lo, hi in spans:
            f.seek(at); part = memoryview(new)[lo:hi]
            while len(part): part = part[f.write(part):]
    kf.require(_read_spans(image, spans) == new, "read-back differs")


def _kit_job(job):
    """One kit in a worker process: (new package or None, note, checksum of the package it was made from). The disc is read here, so a job is small."""
    kit, image, spans, parts, sheet, folder, big_sleeve, widths, place, gap, *wet = job
    package = _read_spans(image, spans)
    try:
        new, note = rebuild_kit(package, parts, load_sheet(kit, sheet, folder), big_sleeve, widths, gap, *wet)
        if place and "torso" not in note["kept"] and "sleeve" not in note["kept"] and "sleeve256" not in note["kept"]:         # someone else's jersey keeps its own place
            moved = number_place(new or package, place)
            if moved is not None: new = moved; note = dict(note, number_place=place[1])
    except ValueError as e: raise ValueError(f"{kit}: {e}") from e
    if note["kept"]: new, note = None, dict(written=[], already=note["already"], kept=note["kept"], whole_kit_kept=True)      # all or nothing: no new gloves beside an old jersey
    return new, note, hashlib.sha256(package).hexdigest()


def with_redskins(d, own):
    """The finished uniforms with the club's four kits of Keep Washington Redskins in place of today's. Their second pictures (wet and dirty) are made as today's are; where the dry picture is
    another one, the wet one has a checksum of its own in ``own["wet_own"]`` {kit: {texture name: checksum}}, else the build would hold it against the Commanders' and stop."""
    new = dict(d, **{part: {**d.get(part, {}), **own.get(part, {})} for part in ("kits", "sheets", "widths")}); pins = own.get("wet_own", {}); wet = dict(d.get("wet", {}))
    part_of = {name: part for part, (_, name) in PARTS.items() if part != "sleeve256"} | {"sleeve256": "sleeve256"}
    for kit in own["kits"]:
        rows = wet.get(kit, {}); mine = pins.get(kit, {}); after = lambda doc, name: doc["kits"].get(kit, {}).get(part_of[name], {}).get("after")
        differ = {name for name in rows if after(d, name) != after(own, name)}
        kf.require(set(mine) == differ, f"{kit}: the wet pictures with a checksum of their own are {sorted(mine)}, the pictures that differ from today's are {sorted(differ)}")
        if rows: wet[kit] = {name: [row[0], mine[name], *row[2:]] if name in mine else row for name, row in rows.items()}
    return dict(new, wet=wet) if wet else new


def apply_to_image(image, *, path=None, folder=None, big_sleeve=True, keep_washington=False, close_digits=True, progress=lambda *a: None, count=None, historic=True, redskins=False):
    """Write every finished kit into a disc image, in place. Kits without a row are not opened for writing. ``historic``: the build added the
    historic teams' spare kits, so each must be there; without it a missing one is left out. ``count`` kits are packed at once
    (default: as many as processors and free memory allow, nfl2k5_late_steps); each one is written and let go before the next, never all in memory."""
    from . import nfl2k5_late_steps as late, nfl2k5_music_archive as A
    d = document(path); folders = {}
    if redskins:                                                              # Keep Washington Redskins: the club's four kits of today with the old logo and name
        own = document(REDSKINS / "uniforms.json"); folders = dict.fromkeys(own["kits"], str(REDSKINS / "uniforms"))
        d = with_redskins(d, own)
    kits = d["kits"]; rows = {}; small_c = []; relief = []; written = set(); places = {}; image = str(Path(image).resolve())
    more = {k for ks in NO_SMALL_C.values() for k in ks} | {k for pair in d.get("relief_from", {}).items() for k in pair}
    with A.Disc(image, descriptors=()) as disc:
        by = {e.name_id: e for e in disc.archive_entries}
        for kit in sorted({*kits, *more}):
            if keep_washington and is_washington_selector(kit) and kit in kits: rows[kit] = dict(kept_washington=True)
            with build_steps.resource(kit + ".IFF"):
                entry = by.get(zlib.crc32((kit + ".IFF").encode("utf-16le")) & 0xFFFFFFFF)
                if entry is None and kit in d.get("optional", []): rows[kit] = dict(absent=True); continue      # the classic Seamen, a choice of the build
                spare = COMMANDERS_SPARES if historic else HISTORIC_SPARES
                if entry is None and kit in spare and kit in kits: rows[kit] = dict(absent=True); continue
                kf.require(entry is not None, f"{kit}: no such kit on this disc")
                places[kit] = _spans(disc, entry)
        origin = {k: by.get(zlib.crc32((k + ".IFF").encode("utf-16le")) & 0xFFFFFFFF) for row in d.get("mud", {}).values() for k in row["from"]}; origin = {k: e and _spans(disc, e) for k, e in origin.items()}
    muds = mud_maps(lambda k: origin[k] and _read_spans(image, origin[k]), d.get("mud", {}), build_steps.strict())
    todo = [k for k in sorted(kits) if k not in rows]
    jobs = [(k, image, places[k], kits[k], d["sheets"].get(k), folders.get(k, folder and str(folder)), big_sleeve, d.get("widths", {}).get(k), d.get("number_place", {}).get(k),
             kerning.gap_of(k) if close_digits else None, d.get("wet", {}).get(k), muds and {MUDDY[n]: muds[MUDDY[n]] for n, w in d.get("wet", {}).get(k, {}).items() if w[0] in DISC and MUDDY[n] in muds}) for k in todo]
    count = count or late.worker_count(len(jobs), per_worker_mb=WORKER_MB); progress("Finished uniforms", 0, len(jobs)); results = late.ordered_map(_kit_job, jobs, count)
    for n, kit in enumerate(todo, 1):
        with build_steps.resource(kit + ".IFF"):
            new, rows[kit], before = next(results)
            if new is not None: _write_spans(image, places[kit], before, new); written.add(kit)
            new = None                                                        # let go before the next one is waited for
        progress(f"Finished uniforms: {kit}", n, len(jobs))
    for kit in sorted(k for ks in NO_SMALL_C.values() for k in ks):
        with build_steps.resource(kit + ".IFF"):
            old = _read_spans(image, places[kit])
            try: new = capital_for_small_c(old)
            except ValueError as e: raise ValueError(f"{kit}: {e}") from e
            if new is not None: _write_spans(image, places[kit], hashlib.sha256(old).hexdigest(), new); written.add(kit); small_c.append(kit)
    for kit, source in sorted(d.get("relief_from", {}).items()):              # a kit the relief step leaves out wears the finished relief of another one
        with build_steps.resource(kit + ".IFF"):
            old = _read_spans(image, places[kit])
            try: new = borrow_relief(old, _read_spans(image, places[source]), kits[kit]["torso"]["after"])
            except ValueError as e: raise ValueError(f"{kit}: {e}") from e
            if new is not None: _write_spans(image, places[kit], hashlib.sha256(old).hexdigest(), new); written.add(kit); relief.append(kit)
    with open(image, "r+b", buffering=0) as f: os.fsync(f.fileno())
    unpinned = sorted(k for k, r in rows.items() if r.get("bench_unpinned"))       # hf811 S1
    if unpinned: progress(f"Finished uniforms: the bench picture of {', '.join(unpinned)} was made on this computer and differs a little from the release's", 0, 0)
    other = {k: r["kept"] for k, r in rows.items() if r.get("kept")}
    kf.require(not (other and build_steps.strict()), "these pictures are not the ones the finished art was made for: "
               + "; ".join(f"{k}: {', '.join(v)}" for k, v in other.items()))
    return dict(state="applied", kits=rows, packages_written=len(written), pictures_written=sum(len(r.get("written", ())) for r in rows.values()), other_art=other, small_c=small_c, relief=relief,
                **({"bench_unpinned": unpinned} if unpinned else {}))
