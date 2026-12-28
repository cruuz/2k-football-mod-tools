"""Fast, exact DXT1 work for the head builds: recolour stored blocks and encode only the texels that are new.

A head's skull, neck and hair are the disc's own art in the player's colours. A DXT1 block is two colours and sixteen
2-bit choices between them, so such a block is recoloured by moving its two colours; nothing is decoded or encoded again.
Only blocks that hold a player's own texels, and the small mip levels, go through the encoder. Integer arithmetic
throughout: every platform and every number of worker processes writes the same bytes.
"""
from __future__ import annotations


def expand565(c):
    """(n, 3) int32 0..255 of 16-bit colours."""
    import numpy as np  # noqa: PLC0415
    c = c.astype(np.int32)
    r, g, b = c >> 11, (c >> 5) & 63, c & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1)


def to565(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((r * 31 + 127) // 255 << 11) | ((g * 63 + 127) // 255 << 5) | ((b * 31 + 127) // 255)


def pack_blocks(a, b, bits):
    """Opaque blocks from two 565 colours per block and their choices; the colours are ordered for the 4-colour mode."""
    import numpy as np  # noqa: PLC0415
    a, b = a.astype(np.uint32), b.astype(np.uint32)
    bits = np.where(a < b, bits ^ np.uint32(0x55555555), bits)          # swapping the colours swaps 0/1 and 2/3
    bits = np.where(a == b, np.uint32(0), bits)
    out = np.empty((len(a), 2), "<u4")
    out[:, 0], out[:, 1] = np.maximum(a, b) | (np.minimum(a, b) << np.uint32(16)), bits
    return out.view("u1").reshape(-1, 8)


def recolour_blocks(blocks, gain, shift):
    """``blocks`` (n, 8) with both colours times ``gain`` / 16384 plus ``shift`` / 256; gain and shift are (n, 3) int32."""
    import numpy as np  # noqa: PLC0415
    w = np.ascontiguousarray(blocks).view("<u2").reshape(-1, 4)
    ends = [to565(np.clip((expand565(w[:, k]) * gain // 64 + shift + 128) >> 8, 0, 255)) for k in (0, 1)]
    return pack_blocks(ends[0], ends[1], w[:, 2].astype(np.uint32) | (w[:, 3].astype(np.uint32) << np.uint32(16)))


def grow_blocks(tile):
    """A square map (32 or 16 cells wide) at the middle of each of the 64 x 64 blocks, times 256, as (4096, 3) int32."""
    import numpy as np  # noqa: PLC0415
    p = np.pad(tile.astype(np.int32), ((1, 1), (1, 1), (0, 0)), "edge")
    at = (np.arange(64) * 2 + 1) * len(tile) // 8 + 8                                         # sixteenths of a cell, as the per-texel version
    lo, f = at // 16, at % 16
    r = p[lo] * (16 - f)[:, None, None] + p[lo + 1] * f[:, None, None]
    return (r[:, lo] * (16 - f)[None, :, None] + r[:, lo + 1] * f[None, :, None]).reshape(-1, 3)


def encode_blocks(px):
    """DXT1 blocks (n, 8) of (n, 16, 3) uint8 texels: principal axis, slightly inset ends, one refit of the ends."""
    import numpy as np  # noqa: PLC0415
    if not len(px):
        return np.empty((0, 8), np.uint8)
    p = px.astype(np.int32)
    d = p * 16 - p.sum(1, keepdims=True)
    q = d >> 3
    c = [(q[..., i] * q[..., j]).sum(1) for i, j in ((0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2))]
    top = np.maximum(np.maximum(c[0], c[3]), np.maximum(c[5], 1))
    c = [(v.astype(np.int64) * 1024 // top).astype(np.int32) for v in c]
    lead = np.argmax(np.stack([c[0], c[3], c[5]]), 0)
    v = [np.choose(lead, (c[0], c[1], c[2])), np.choose(lead, (c[1], c[3], c[4])), np.choose(lead, (c[2], c[4], c[5]))]
    for _ in range(3):
        n = [c[0] * v[0] + c[1] * v[1] + c[2] * v[2], c[1] * v[0] + c[3] * v[1] + c[4] * v[2],
             c[2] * v[0] + c[4] * v[1] + c[5] * v[2]]
        big = np.maximum(np.maximum(np.abs(n[0]), np.abs(n[1])), np.maximum(np.abs(n[2]), 1))
        v = [(k.astype(np.int64) * 256 // big).astype(np.int32) for k in n]
    t = d[..., 0] * v[0][:, None] + d[..., 1] * v[1][:, None] + d[..., 2] * v[2][:, None]
    row = np.arange(len(p))
    hi, lo = p[row, t.argmax(1)], p[row, t.argmin(1)]
    a, b = to565((hi * 15 + lo + 8) >> 4), to565((lo * 15 + hi + 8) >> 4)
    ea, eb = expand565(a), expand565(b)
    axis = ea - eb
    size = np.maximum((axis * axis).sum(1), 1)
    s = ((p - eb[:, None]) * axis[:, None]).sum(2) * 6                  # 0 at b .. 6 * size at a
    step = (s > size[:, None]).astype(np.uint32) + (s > 3 * size[:, None]) + (s > 5 * size[:, None])
    pick = np.array([1, 3, 2, 0], np.uint32)[step]
    bits = (pick << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    return pack_blocks(a, b, bits)


def cut(rgb):
    """(n, 16, 3) texel blocks of a square image."""
    k = rgb.shape[0] // 4
    return rgb.reshape(k, 4, k, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3)


def helmet_mips(h_blocks, h_rgb, shade, levels: int = 6) -> bytes:
    """The f texture: level 0 is ``h_blocks`` darkened block by block, the smaller levels are averaged and encoded."""
    import numpy as np  # noqa: PLC0415
    mean = (shade.astype(np.int32).reshape(64, 4, 64, 4).sum((1, 3)) + 8) >> 4
    gain = np.repeat(mean.reshape(-1, 1) * 128, 3, 1)                   # 128 = unchanged
    out = [recolour_blocks(h_blocks, gain, np.zeros_like(gain))]
    cur = np.minimum((h_rgb.astype(np.int32) * shade.astype(np.int32)[..., None] + 64) >> 7, 255)
    for _ in range(1, levels):
        cur = (cur[0::2, 0::2] + cur[0::2, 1::2] + cur[1::2, 0::2] + cur[1::2, 1::2] + 2) >> 2
        out.append(encode_blocks(cut(cur)))
    return b"".join(k.tobytes() for k in out)
