"""Coverage-preserving digit art for the existing fixed-size P8 writer.

EXPERIMENTAL / UNWITNESSED. These are texture-space operations, not a claim
about the GPU's camera-dependent LOD, lighting, material or alpha-test state.
One BGRA8888 palette serves the complete chain, as in retail digit resources.
"""

from __future__ import annotations

from collections import Counter
from array import array
from typing import Any

from PIL import Image, ImageChops

from .errors import ValidationError


MIP_FILTER = "premultiplied_rgba_area_from_base"
PALETTE_POLICY = "shared_bgra8888_coverage_and_authored_colours"


def visible_colour_range(rgba: Image.Image) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """The lowest and highest value of each colour channel among the visible (non-zero alpha) pixels."""
    alpha = rgba.getchannel("A")
    visible = alpha.point(lambda a: 255 if a else 0)
    if not visible.getbbox():
        return (0, 0, 0), (255, 255, 255)
    hidden = ImageChops.invert(visible)
    low, high = [], []
    for channel in rgba.split()[:3]:
        low.append(ImageChops.lighter(channel, hidden).getextrema()[0])
        high.append(ImageChops.darker(channel, visible).getextrema()[1])
    return (low[0], low[1], low[2]), (high[0], high[1], high[2])


def resize_cell(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Filter premultiplied colour, then return straight-alpha PNG pixels.

    Pillow's RGBA Lanczos already premultiplies, but through eight-bit RGBa.
    Float channels avoid rounding faint edges to saturated or black RGB before
    filtering. Only the final straight-alpha PNG is rounded to eight bits.
    Lanczos overshoots past a flat colour, which would invent shades the artist
    never used (a darker outline, a brighter-than-white halo) and make a flat
    two-colour digit look like a many-colour one, so each colour channel stays
    inside the range the visible source pixels span.
    Never guess whether a user's *stored* RGB has already been premultiplied.
    """
    rgba = image.convert("RGBA")
    if rgba.size == size:
        return rgba
    low, high = visible_colour_range(rgba)
    channels = [channel.tobytes() for channel in rgba.split()]
    filtered = []
    for channel in range(4):
        values = array("f", (float(a) if channel == 3 else float(c * a)
                              for c, a in zip(channels[channel], channels[3])))
        plane = Image.frombytes("F", rgba.size, values.tobytes())
        filtered.append(array("f", plane.resize(size, Image.Resampling.LANCZOS).getdata()))
    output = bytearray(size[0] * size[1] * 4)
    for i, alpha in enumerate(filtered[3]):
        a = max(0, min(255, round(alpha)))
        if a:
            for channel in range(3):
                output[i * 4 + channel] = max(low[channel], min(high[channel], round(filtered[channel][i] / alpha)))
            output[i * 4 + 3] = a
    return Image.frombytes("RGBA", size, bytes(output))


def make_digit_mips(rgba: bytes, width: int, height: int, count: int) -> list[Any]:
    """Average exact base-level footprints, retaining coverage in eight bits.

    Each lower level is derived from the supplied base, never from palette
    indices or a previously rounded/quantized mip. Invisible RGB cannot bleed
    into the average. Stored RGB remains straight alpha for the P8 palette.
    """
    from nfl_tset_png_import import MipLevel

    if (type(width) is not int or type(height) is not int or type(count) is not int
            or not 1 <= width <= 4096 or not 1 <= height <= 4096
            or not 1 <= count <= 13 or len(rgba) != width * height * 4
            or width % (1 << (count - 1)) or height % (1 << (count - 1))):
        raise ValidationError("The digit dimensions do not contain that complete mip chain.")
    base = bytearray(rgba)
    for i in range(0, len(base), 4):
        if base[i + 3] == 0:
            base[i:i + 3] = b"\0\0\0"
    result = [MipLevel(0, width, height, bytes(base))]
    import numpy as np
    picture = np.frombuffer(bytes(base), dtype=np.uint8).reshape(height, width, 4).astype(np.int64)
    picture[..., :3] *= picture[..., 3:]                # colours weighted by their coverage
    for level in range(1, count):
        stride = 1 << level
        w, h = width // stride, height // stride
        area = stride * stride
        total = picture.reshape(h, stride, w, stride, 4).sum(axis=(1, 3))
        alpha = total[..., 3:]
        coverage = (alpha + area // 2) // area
        colour = (total[..., :3] + alpha // 2) // np.maximum(alpha, 1)
        output = np.where(coverage > 0, np.concatenate((colour, coverage), axis=-1), 0).astype(np.uint8)
        result.append(MipLevel(level, w, h, output.tobytes()))
    return result


def _premultiplied(color: tuple[int, ...]) -> tuple[int, int, int, int]:
    r, g, b, a = color
    return ((r * a + 127) // 255, (g * a + 127) // 255,
            (b * a + 127) // 255, a)


def _nearest_in_class(colors, palette) -> list[int]:
    """The palette index of every colour: nearest premultiplied, then nearest straight, then the lowest index, among
    the entries of its own alpha class (transparent, partial, opaque)."""
    import numpy as np
    if not colors:
        return []
    kept = np.array(palette, dtype=np.int64).reshape(-1, 4)
    alpha = kept[:, 3]
    kept_class = (alpha == 0) + 2 * (alpha == 255)
    kept_weighted = np.concatenate(((kept[:, :3] * alpha[:, None] + 127) // 255, alpha[:, None]), axis=1)
    result: list[int] = []
    for start in range(0, len(colors), 2048):
        wanted = np.array(colors[start:start + 2048], dtype=np.int64)
        alpha = wanted[:, 3]
        weighted = np.concatenate(((wanted[:, :3] * alpha[:, None] + 127) // 255, alpha[:, None]), axis=1)
        near = ((weighted[:, None] - kept_weighted) ** 2).sum(axis=2)
        straight = ((wanted[:, None] - kept) ** 2).sum(axis=2)
        # Both sums stay below 2**18, so one number holds the whole comparison; argmin takes the lowest index.
        score = near << 18 | straight
        score[((alpha == 0) + 2 * (alpha == 255))[:, None] != kept_class] = 1 << 40
        index = score.argmin(axis=1)
        if (score[np.arange(len(index)), index] == 1 << 40).any():
            raise ValueError("min() iterable argument is empty")    # no entry of that alpha class: the callers' reservations prevent it
        result += index.tolist()
    return result


def quantize_digit_levels(levels: list[Any], maximum: int = 256, *, preserve_transparent_rgb: bool = False):
    """One deterministic palette, protected solid colours and soft edges.

    Give each mip equal total influence so the base cannot monopolize entries.
    Reserve up to sixteen exact opaque author colours (including rare outlines).
    For resampled/noisy art with more, reserve up to eight distinct solid
    colours, in frequency order, keeping near-identical shades from crowding
    out the outline. Report that approximation. Quantize the rest in premultiplied
    space. Transparent, partial and opaque pixels never map across alpha classes.
    The caller refuses a compression fit below 16 entries, instead of silently
    reducing a detailed sheet to two colours.
    """
    from nfl_tset_png_import import median_cut_palette, rgba_tuples

    if not levels or not (8 if preserve_transparent_rgb else 16) <= maximum <= 256:
        raise ValidationError("Digit quality needs 16 to 256 colours, or 8 to 12 for cleaned two-tone art.")
    colors = [rgba_tuples(level.rgba) for level in levels]
    hist: Counter = Counter()
    for level, pixels in zip(levels, colors):
        weight = (levels[0].width * levels[0].height) // (level.width * level.height)
        for color, amount in Counter(pixels).items():
            hist[color] += amount * weight
    opaque = Counter(c for c in colors[0] if c[3] == 255)
    anchors = sorted(opaque) if len(opaque) <= 16 else []
    if len(opaque) > 16:
        for color in sorted(opaque, key=lambda c: (-opaque[c], c)):
            if all(max(abs(color[ch] - kept[ch]) for ch in range(3)) >= 24 for kept in anchors):
                anchors.append(color)
                if len(anchors) == 8:
                    break
    if preserve_transparent_rgb and len(anchors) > maximum - 7:
        anchors = sorted(anchors, key=lambda c: (-opaque[c], c))[:max(2, maximum - 7)]
    palette = list(anchors)
    if any(c[3] == 0 for c in hist):
        if preserve_transparent_rgb:
            transparent = sorted((c for c in hist if c[3] == 0), key=lambda c: (-hist[c], c))
            palette.append(transparent[0])
            other = next((c for c in transparent if max(abs(c[k]-transparent[0][k]) for k in range(3)) >= 24), None)
            if other is not None:
                palette.append(other)
        else:
            palette.append((0, 0, 0, 0))
    # Reserve one real partial colour per occupied coverage band. These also
    # guarantee an eligible mapping when median-cut rounds an endpoint.
    bands = ((1, 127), (128, 254)) if maximum < 16 else ((1, 63), (64, 127), (128, 191), (192, 254))
    for low, high in bands:
        partial = [c for c in hist if low <= c[3] <= high]
        if partial:
            palette.append(max(partial, key=lambda c: (hist[c], c)))
    if len(palette) >= maximum and len(hist) > maximum:
        raise ValidationError("Too many solid and edge colours for this digit slot; simplify the sheet.")
    if len(hist) <= maximum:
        palette = sorted(hist)
    else:
        reserved = set(palette)
        remaining: Counter = Counter()
        for color, amount in hist.items():
            if color not in reserved:
                remaining[_premultiplied(color)] += amount
        for r, g, b, a in median_cut_palette(remaining, maximum - len(palette)):
            if a:
                palette.append((min(255, (r * 255 + a // 2) // a),
                                min(255, (g * 255 + a // 2) // a),
                                min(255, (b * 255 + a // 2) // a), a))
        palette = sorted(set(palette))
    mapping = {}
    error = maximum_error = differing = 0
    ordered = sorted(hist)
    for color, index in zip(ordered, _nearest_in_class(ordered, palette)):
        mapping[color] = index
        mapped = palette[index]
        if color != mapped:
            apart = [abs(color[ch] - mapped[ch]) for ch in range(4)]
            error += sum(value * value for value in apart) * hist[color]
            maximum_error = max(maximum_error, *apart)
            differing += hist[color]
    return palette, [bytes(mapping[c] for c in row) for row in colors], {
        "input_unique_rgba_colors": len(hist), "palette_entries": len(palette),
        "weighted_squared_rgba_error": error, "maximum_channel_error": maximum_error,
        "weighted_differing_pixel_count": differing,
        "protected_opaque_colours": len(anchors),
        "unprotected_opaque_colours": len(opaque) - len(anchors),
        "approximated_opaque_colours": sum(color not in palette for color in opaque),
        "alpha_bits": 8,
    }
