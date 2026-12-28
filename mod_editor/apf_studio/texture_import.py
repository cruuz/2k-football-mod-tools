"""Turn a normal picture into the exact PNG a texture writer needs.

The writers stay strict. This runs in front of them, so a palette PNG, a JPEG,
a picture of another size or one with a transparent background no longer has to
be fixed by hand. Every change made is returned as one plain sentence. A PNG
that is already right is handed on untouched, byte for byte.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image


class _LazyNumpy:
    # the studio's window imports this module; both studios must open without numpy
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()

MAX_PIXELS = 64_000_000
# A mask is a handful of pure colors; its edges must not pick up new ones.
MAX_FLAT_COLORS = 16
# These textures have no transparency; the region mask starts from black.
OPAQUE_CONTRACTS = frozenset({"pants", "textlogo", "helmet", "number_normal"})
# Normal maps and the helmet mask store red and green only.
NO_BLUE_CONTRACTS = frozenset({"number_normal", "helmet"})


class TextureImportError(ValueError):
    """The picture cannot be read at all."""


def _flat_colors(pixels: np.ndarray):
    packed = pixels.reshape(-1, 4).copy().view(np.uint32).ravel()
    colors, index = np.unique(packed, return_inverse=True)
    if len(colors) > MAX_FLAT_COLORS:
        return None
    return colors.view(np.uint8).reshape(-1, 4), index.reshape(pixels.shape[:2])


def resize(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Resize without inventing colors when the picture is a flat mask."""
    flat = _flat_colors(np.asarray(image))
    if flat is None:
        return image.resize(size, Image.Resampling.LANCZOS)
    colors, index = flat
    best = np.full((size[1], size[0]), -1.0, np.float32)
    result = np.zeros((size[1], size[0]), np.uint8)
    for number in range(len(colors)):
        cover = Image.fromarray((index == number).astype(np.float32), "F")
        cover = np.asarray(cover.resize(size, Image.Resampling.BILINEAR))
        better = cover > best
        best[better], result[better] = cover[better], number
    return Image.fromarray(colors[result], "RGBA")


def fit_flat_mask(path: Path, width: int, height: int, destination: Path, mode: str) -> bool:
    """Fit a flat mask with the chosen mode and keep its colors pure.

    Returns False, writing nothing, when the picture is not a flat mask; the
    ordinary smooth resize is right for those.
    """
    with Image.open(path) as opened:
        if opened.width * opened.height > MAX_PIXELS:
            return False
        image = opened.convert("RGBA")
    if _flat_colors(np.asarray(image)) is None:
        return False
    if mode == "stretch" or image.width * height == image.height * width:
        result = resize(image, (width, height))
    else:
        pick = max if mode == "cover" else min
        scale = pick(width / image.width, height / image.height)
        inner = max(1, round(image.width * scale)), max(1, round(image.height * scale))
        result = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        result.paste(resize(image, inner), ((width - inner[0]) // 2, (height - inner[1]) // 2))
    result.save(destination, "PNG")
    return True


def prepare(path: Path, width: int, height: int, contract: str, folder: Path) -> tuple[Path, tuple[str, ...]]:
    """Return a PNG that satisfies the writer, and what had to change to get it."""
    path = Path(path)
    try:
        with Image.open(path) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise TextureImportError(f"{path.name} is too large. Use a picture of {width}×{height} pixels.")
            opened.load()
            exact = opened.format == "PNG" and opened.mode == "RGBA"
            image = opened.convert("RGBA")
    except TextureImportError:
        raise
    except Exception as exc:
        raise TextureImportError(f"Could not read {path.name} as a picture. Save it as a PNG and choose it again.") from exc
    notes = []
    if image.size != (width, height):
        before = image.size
        if before[0] * height == before[1] * width:
            image = resize(image, (width, height))
            notes.append(f"resized from {before[0]}×{before[1]} to {width}×{height}")
        else:
            scale = min(width / before[0], height / before[1])
            inner = max(1, round(before[0] * scale)), max(1, round(before[1] * scale))
            canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            canvas.paste(resize(image, inner), ((width - inner[0]) // 2, (height - inner[1]) // 2))
            image = canvas
            notes.append(f"fitted from {before[0]}×{before[1]} into {width}×{height} with empty borders, "
                         "because its shape is different")
    if contract in OPAQUE_CONTRACTS and image.getchannel("A").getextrema()[0] < 255:
        image = Image.alpha_composite(Image.new("RGBA", image.size, (0, 0, 0, 255)), image)
        notes.append("transparent areas filled with black, because this texture has no transparency")
    if contract in NO_BLUE_CONTRACTS and image.getchannel("B").getextrema()[1] > 0:
        red, green, _blue, alpha = image.split()
        image = Image.merge("RGBA", (red, green, Image.new("L", image.size, 0), alpha))
        notes.append("blue removed, because this texture stores red and green only")
    if exact and not notes:
        return path, ()
    if not exact and not notes:
        notes.append("saved in the format the game texture needs; colors unchanged")
    data = image.tobytes()
    target = Path(folder) / f"import-{hashlib.sha256(data).hexdigest()[:24]}-{width}x{height}.png"
    image.save(target, "PNG")
    return target, tuple(notes)
