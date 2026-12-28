"""Optional build step for the 128 MB heads edition, before sealing Portrai2.cdf.

Supply the matching roster's GSIS -> photo_id mapping and original transparent
headshots. The menu and Player Card share the same P8 slots. A stock close-up
cannot supply pixels outside its crop. No new texture names or cache entries.
"""
from collections import Counter
from pathlib import Path


class MissingHeadroom(ValueError):
    """The supplied cutout may already be clipped."""


def reframe(slot, source):
    from PIL import Image
    from mod_editor.core import nfl2k5_rookie_faces as bank

    with Image.open(source) as original:
        if "A" not in original.getbands():
            raise MissingHeadroom(f"Expected transparent cutout at {source}")
        image = original.convert("RGBA")
    bounds = image.getbbox()
    if not bounds or bounds[1] == 0:
        raise MissingHeadroom(f"Missing headroom at {source}")
    image = image.crop(bounds)
    # Retain square pixels on every screen that uses this shared slot.
    # At 100.8 display pixels the top 25 clear rows leave the crown
    # below the top of the original 84-pixel portrait rectangle.
    scale = min(103 / image.height, 128 / image.width)
    w, h = round(image.width * scale), round(image.height * scale)
    canvas = Image.new("RGBA", (128, 128))
    canvas.paste(image.resize((w, h), Image.Resampling.LANCZOS), ((128-w)//2, 128-h))
    indexed = canvas.quantize(256, method=Image.Quantize.LIBIMAGEQUANT)
    palette = bytes(indexed.getpalette("RGBA")).ljust(1024, b"\0")
    return bank.make_slot(slot, bank.slot_name(slot), indexed.tobytes(), palette)


def targets(cdf, ids):
    from mod_editor.core import nfl2k5_rookie_faces as bank

    if len(cdf) % bank.SLOT:
        raise ValueError("Incomplete portrait record")
    counts = Counter(ids.values())
    wanted = {f"{pid:04d}": key for key, pid in ids.items()
              if counts[pid] == 1 and pid not in (7100, 65535)}
    for offset in range(0, len(cdf), bank.SLOT):
        slot = cdf[offset:offset+bank.SLOT]
        key = wanted.get(bank.slot_name(slot))
        if key:
            yield offset, slot, key


def apply(cdf, ids, folder, *, heads=False, memory_mb=64, alternates=None):
    """Build a copy of the shared portrait record. Return it and skipped IDs.

    Use only a mapping from this roster. Alternate paths keyed by GSIS may
    supply a complete photo when the primary cuts off hair. Preserve slots
    with no safe source and report them to the caller.
    """
    if not heads or memory_mb != 128:
        return cdf, []
    from mod_editor.core import nfl2k5_rookie_faces as bank

    output = bytearray(cdf)
    skipped = []
    for offset, slot, key in targets(cdf, ids):
        source = Path((alternates or {}).get(key, Path(folder) / f"{key}.png"))
        try:
            framed = reframe(slot, source)
        except (FileNotFoundError, MissingHeadroom):
            skipped.append(int(bank.slot_name(slot)))
            continue
        output[offset:offset+bank.SLOT] = framed
    return bytes(output), skipped

def build(payload, gamedata, cdf, ids, folder, *, enabled=False, heads=False,
          memory_mb=64, alternates=None):
    """Patch the XBE, outer 346 and matching portrait CDF as one in-memory build."""
    from mod_editor.core import nfl2k5_playcall_look as menu

    skipped = None
    if enabled and heads and memory_mb == 128:
        cdf, skipped = apply(cdf, ids, folder, heads=True, memory_mb=memory_mb, alternates=alternates)
    payload, gamedata = menu.apply(payload, gamedata, enabled=enabled, heads=heads,
                                   memory_mb=memory_mb, skipped_heads=skipped)
    return payload, gamedata, cdf
