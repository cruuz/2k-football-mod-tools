#!/usr/bin/env python3
"""Deterministic opaque DXT1 encoder for proved NFL 2K5 texture layouts.

The retail live-player face/head textures use linear DXT1 blocks.  This module
deliberately implements only opaque four-colour mode: callers must reject PNGs
with transparency instead of silently changing alpha semantics.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import struct
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np      # the Studio opens without numpy; the functions that pack whole pictures load it themselves


class Dxt1Error(ValueError):
    """Raised when an input cannot be represented by the strict encoder."""


@dataclass(frozen=True)
class Dxt1EncodeInfo:
    width: int
    height: int
    block_count: int
    encoded_bytes: int
    endpoint_pair_evaluations: int
    selector_evaluations: int
    total_squared_rgb_error: int
    alpha_policy: str
    endpoint_search: str
    selector_tie_break: str


def rgb_to_565(red: int, green: int, blue: int) -> int:
    """Quantize RGB8 with deterministic round-to-nearest component mapping."""

    return (
        ((red * 31 + 127) // 255) << 11
        | ((green * 63 + 127) // 255) << 5
        | ((blue * 31 + 127) // 255)
    )


def rgb_from_565(value: int) -> tuple[int, int, int]:
    red5 = (value >> 11) & 0x1F
    green6 = (value >> 5) & 0x3F
    blue5 = value & 0x1F
    return (
        (red5 << 3) | (red5 >> 2),
        (green6 << 2) | (green6 >> 4),
        (blue5 << 3) | (blue5 >> 2),
    )


def opaque_palette(color0: int, color1: int) \
        -> tuple[tuple[int, int, int], ...]:
    if not 0 <= color1 < color0 <= 0xFFFF:
        raise Dxt1Error("opaque DXT1 endpoints must satisfy color0 > color1")
    first = rgb_from_565(color0)
    second = rgb_from_565(color1)
    return (
        first,
        second,
        tuple((2 * first[channel] + second[channel]) // 3 for channel in range(3)),
        tuple((first[channel] + 2 * second[channel]) // 3 for channel in range(3)),
    )


def endpoint_pairs(pixels: tuple[tuple[int, int, int], ...]) \
        -> tuple[tuple[int, int], ...]:
    quantized = sorted({rgb_to_565(*pixel) for pixel in pixels})
    candidates = set()
    for first_index, first in enumerate(quantized):
        for second in quantized[:first_index]:
            candidates.add((first, second))

    # Channel-box endpoints add one useful pair when no two source colours lie
    # near the ideal interpolation axis.  The set and final sort make all tie
    # behavior independent of Python hash iteration order.
    maximum = rgb_to_565(
        max(pixel[0] for pixel in pixels),
        max(pixel[1] for pixel in pixels),
        max(pixel[2] for pixel in pixels),
    )
    minimum = rgb_to_565(
        min(pixel[0] for pixel in pixels),
        min(pixel[1] for pixel in pixels),
        min(pixel[2] for pixel in pixels),
    )
    if maximum != minimum:
        candidates.add((max(maximum, minimum), min(maximum, minimum)))

    if not candidates:
        only = quantized[0]
        candidates.add((only + 1, only) if only < 0xFFFF else (only, only - 1))
    return tuple(sorted(candidates))


def encode_block(pixels: tuple[tuple[int, int, int], ...]) \
        -> tuple[bytes, int, int, int]:
    if len(pixels) != 16:
        raise Dxt1Error("a DXT1 block requires exactly sixteen RGB pixels")
    best: tuple[int, int, int, int] | None = None
    pair_count = 0
    selector_count = 0
    for color0, color1 in endpoint_pairs(pixels):
        pair_count += 1
        palette = opaque_palette(color0, color1)
        selectors = 0
        error = 0
        for pixel_index, pixel in enumerate(pixels):
            scored = []
            for selector, color in enumerate(palette):
                selector_count += 1
                scored.append((
                    sum((pixel[channel] - color[channel]) ** 2
                        for channel in range(3)),
                    selector,
                ))
            pixel_error, selector = min(scored)
            error += pixel_error
            selectors |= selector << (2 * pixel_index)
        candidate = (error, color0, color1, selectors)
        if best is None or candidate < best:
            best = candidate
    assert best is not None
    error, color0, color1, selectors = best
    return struct.pack("<HHI", color0, color1, selectors), error, pair_count, selector_count


def _quantized(colours: np.ndarray) -> np.ndarray:
    """``rgb_to_565`` of ``(..., 3)`` int32 colours."""
    return (((colours[..., 0] * 31 + 127) // 255) << 11 | ((colours[..., 1] * 63 + 127) // 255) << 5
            | ((colours[..., 2] * 31 + 127) // 255))


def _expanded(values: np.ndarray) -> np.ndarray:
    """``rgb_from_565`` of an array of values, as ``(..., 3)`` int32."""
    import numpy as np

    red, green, blue = (values >> 11) & 0x1F, (values >> 5) & 0x3F, values & 0x1F
    return np.stack(((red << 3) | (red >> 2), (green << 2) | (green >> 4), (blue << 3) | (blue >> 2)),
                    axis=-1).astype(np.int32)


def _encode_blocks(blocks: np.ndarray) -> tuple[bytes, int, int]:
    """``encode_block`` for ``(count, 16, 3)`` int32 pixels at once: (payload, squared error, endpoint pairs).

    The same candidates and the same order: every pair of two different RGB565 colours of the block plus the channel-box
    pair, sorted by (color0, color1); the lowest error wins, then the first pair; of equal colours the lowest selector.
    """
    import numpy as np

    count = len(blocks)
    colours = _quantized(blocks).astype(np.int64)
    first, second = np.triu_indices(16, 1)
    one, two = colours[:, first], colours[:, second]
    owner = np.arange(count, dtype=np.int64)[:, None] << 32
    keys = (owner | np.maximum(one, two) << 16 | np.minimum(one, two))[one != two]
    top = _quantized(blocks.max(axis=1)).astype(np.int64)
    bottom = _quantized(blocks.min(axis=1)).astype(np.int64)
    box = (owner[:, 0] | np.maximum(top, bottom) << 16 | np.minimum(top, bottom))[top != bottom]
    # A block of one colour has no pair of its own: the neighbour value completes it.
    single = (colours == colours[:, :1]).all(axis=1) & (top == bottom)
    only = colours[single, 0]
    above = only < 0xFFFF
    alone = owner[single, 0] | np.where(above, only + 1, only) << 16 | np.where(above, only, only - 1)
    keys = np.unique(np.concatenate((keys, box, alone)))
    block_of = keys >> 32
    high, low = (keys >> 16) & 0xFFFF, keys & 0xFFFF
    errors = np.empty(len(keys), dtype=np.int32)
    selectors = np.empty(len(keys), dtype=np.int64)
    shifts = np.arange(16, dtype=np.int64) * 2
    for start in range(0, len(keys), 16384):
        chosen = slice(start, start + 16384)
        first, second = _expanded(high[chosen]), _expanded(low[chosen])
        palette = np.stack((first, second, (2 * first + second) // 3, (first + 2 * second) // 3), axis=1)
        wanted = blocks[block_of[chosen]]
        score = np.zeros((len(first), 16, 4), dtype=np.int32)
        for channel in range(3):
            difference = wanted[:, :, None, channel] - palette[:, None, :, channel]
            score += difference * difference
        errors[chosen] = score.min(axis=2).sum(axis=1)
        selectors[chosen] = (score.argmin(axis=2).astype(np.int64) << shifts).sum(axis=1)
    # Lowest error first inside each block; the sort is stable, so equal errors keep the (color0, color1) order.
    order = np.lexsort((errors, block_of))
    best = order[np.searchsorted(block_of, np.arange(count))]
    result = np.empty(count, dtype=[("high", "<u2"), ("low", "<u2"), ("selectors", "<u4")])
    result["high"], result["low"], result["selectors"] = high[best], low[best], selectors[best]
    return result.tobytes(), int(errors[best].sum(dtype=np.int64)), len(keys)


def encode_dxt1_opaque(rgba: bytes, width: int, height: int) \
        -> tuple[bytes, Dxt1EncodeInfo]:
    """Encode exact RGBA8 pixels as linear opaque DXT1 blocks.

    Edge pixels are clamped for non-multiple-of-four dimensions.  Every alpha
    byte must be 255; binary/one-bit alpha is intentionally not inferred.
    """

    if width <= 0 or height <= 0:
        raise Dxt1Error("DXT1 dimensions must be positive")
    if len(rgba) != width * height * 4:
        raise Dxt1Error("RGBA byte count does not match DXT1 dimensions")
    if bytes(rgba[3::4]).count(255) != width * height:
        raise Dxt1Error(
            "live face/head PNG must be fully opaque; transparent DXT1 mode is unsupported"
        )

    import numpy as np

    block_width = (width + 3) // 4
    block_height = (height + 3) // 4
    pixels = np.frombuffer(rgba, dtype=np.uint8).reshape(height, width, 4)[:, :, :3]
    rows = np.minimum(np.arange(block_height * 4), height - 1)
    columns = np.minimum(np.arange(block_width * 4), width - 1)
    encoded = bytearray()
    total_error = 0
    total_pairs = 0
    # Whole rows of blocks, about 4,096 blocks at a time, so a large picture needs no more memory than a small one.
    step = max(1, 4096 // block_width)
    for first in range(0, block_height, step):
        part = pixels[rows[first * 4:(first + step) * 4]][:, columns]
        blocks = part.reshape(-1, 4, block_width, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3).astype(np.int32)
        payload, error, pairs = _encode_blocks(blocks)
        encoded.extend(payload)
        total_error += error
        total_pairs += pairs
    total_selectors = total_pairs * 64          # sixteen pixels against four colours for every pair

    expected = block_width * block_height * 8
    if len(encoded) != expected:
        raise Dxt1Error("internal DXT1 encoded-size mismatch")
    info = Dxt1EncodeInfo(
        width=width,
        height=height,
        block_count=block_width * block_height,
        encoded_bytes=len(encoded),
        endpoint_pair_evaluations=total_pairs,
        selector_evaluations=total_selectors,
        total_squared_rgb_error=total_error,
        alpha_policy="require_all_255_opaque_four_colour_mode",
        endpoint_search="unique_rgb565_pairs_plus_channel_box",
        selector_tie_break="minimum_squared_rgb_error_then_lowest_selector",
    )
    return bytes(encoded), info


def info_dict(info: Dxt1EncodeInfo) -> dict[str, object]:
    """Small convenience for JSON-producing callers."""

    return asdict(info)
