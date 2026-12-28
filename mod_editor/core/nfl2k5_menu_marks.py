"""The Panthers mark of the menus with a thin rim in the club's silver (beta 82, part of the option menu_look).

Of the 32 club marks on the disc only this one has a dark edge that is lost on a black panel; every other one brings a
light line or a light colour. The drawing is the scorebar's own file, the rim follows its outline. Two places, both the
same size as before: ``logos.cdf`` logo_04_0 (256x256) and ``mini.cdf`` logo_s04_0 (64x64). Helmets, uniforms and the
scorebar keep the mark without a rim.
"""
from __future__ import annotations

from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "data" / "nfl2k5_scorebug_sprite" / "marks" / "car.png"
SILVER = (191, 192, 191)
PLACES = (("logos", "logo_04_0", 256, 3), ("mini", "logo_s04_0", 64, 1))      # archive, member, size, rim in its pixels


def drawing(size: int, rim: int):
    """RGBA array of ``size`` x ``size``: the mark, as large as it was, with the rim around it."""
    import numpy as np
    from PIL import Image, ImageFilter
    k, n = 4, size * 4
    with Image.open(SOURCE) as opened:
        mark = opened.convert("RGBA")
    mark = mark.crop(mark.getbbox())
    wide = (size - 2 * rim - 2) * k
    mark = mark.resize((wide, round(mark.height * wide / mark.width)), Image.LANCZOS)
    front = Image.new("RGBA", (n, n))
    front.paste(mark, ((n - mark.width) // 2, (n - mark.height) // 2))
    solid, grown, r = np.asarray(front.getchannel("A")) > 110, None, rim * k
    grown = solid.copy()
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            if (r - 2) ** 2 < x * x + y * y <= r * r:
                grown |= np.roll(np.roll(solid, y, 0), x, 1)
    out = Image.new("RGBA", (n, n), (*SILVER, 0))
    out.putalpha(Image.fromarray((grown * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.2)))
    out.alpha_composite(front)
    return np.asarray(out.resize((size, size), Image.LANCZOS))


def edits(archive) -> list[tuple[int, bytes, bytes]]:
    """(offset, bytes now, bytes with the rim) of both places; equal bytes = already there."""
    from . import nfl2k5_jaguars_logo_2026 as writer
    from . import nfl2k5_menu_helmet_w2026 as slots
    out = []
    for name, member, size, rim in PLACES:
        at, before = writer._locate_agg(archive, name, member)
        _indices, _palette, base = slots.read_slot(before)
        out.append((at, before, slots.requantise(before, drawing(size, rim).astype("int64"), base)))
    return out


__all__ = ["PLACES", "drawing", "edits"]
