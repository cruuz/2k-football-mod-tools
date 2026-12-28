"""The props of the Super Bowl winner's scenes carry the club of today (b81).

Outer entries 2417 to 2501 hold one set of four pictures per team for the scenes after a won Super Bowl: the newspaper
in two crops (``superbowlpaper``, ``superbowlpaperfull``), the light board (``superbowlsign``) and the tunnel
(``superbowltunnel``: the wall in club colours, the club's lettering and two copies of its logo). The first 30 follow
the game's team numbers, 30 is Cleveland and 36 is Houston; the rest belong to created teams and stay as they are. The
retail pictures show the clubs of 2004: St. Louis lettering and gold horns for the Rams, the Redskins, the first
Jaguars logo.

For each of the 32 clubs this step

* puts the helmet of the disc's own Team Select card (``helm_a<number>_0``) into the newspaper's photograph, so it is the
  helmet the build plays with;
* replaces the tunnel's lettering and logos by the club's current ones (``data/nfl2k5_champion_props/<CLUB>.png``) and
  turns the wall and rail to today's colours for the clubs that changed them;
* sets COMMANDERS in the headline and on the light board (from the board's own letters).

The franchise draft's logo (outer entry 23, ``draft_logo``: retail lettering of the game's own) becomes the NFL Draft's
real logo on the way.

Only the exact retail pictures (``manifest.json`` pins each decoded one) are changed, at their stored size and place.
Washington stays as it is when the build keeps the Redskins. EXPERIMENTAL and UNWITNESSED in the game.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import nfl2k5_historic_styles as hs

SCHEMA = "nfl2k5_champion_props/v1"
ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "data" / "nfl2k5_champion_props"
FIRST_OUTER = 2417
DRAFT_OUTER, DRAFT_DECODED = 23, 128 + 128 * 128 + 1024
MANIFEST_SHA256 = "427d01ea3c97276d50c014c77d8cd721f6028a597f2dc17580903a3d3c4253e3"
TEXTURES = ("superbowlpaper", "superbowlsign", "superbowlpaperfull", "superbowltunnel")
#: the photograph inside each newspaper picture (x0, y0, x1, y1)
PHOTOS = {"superbowlpaper": (45, 131, 166, 214), "superbowlpaperfull": (54, 67, 202, 120)}
#: the headline of each newspaper picture
HEADLINES = {"superbowlpaper": (2, 70, 252, 117), "superbowlpaperfull": (9, 35, 246, 56)}
INK = (88, 96, 92)
#: the see-through cells of the tunnel picture: the lettering, and the two logos
CELLS = ((171, 0, 256, 52), (128, 78, 180, 256))
_ERRORS = (ValueError, KeyError, IndexError, TypeError)


class ChampionPropsError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ChampionPropsError(message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def manifest():
    raw = (ART / "manifest.json").read_bytes()
    require(sha(raw) == MANIFEST_SHA256, "the champion props manifest differs from its pin")
    return json.loads(raw)


def redskins_cells():
    """Keep Washington Redskins: the tunnel's lettering and logos with the old name and logo."""
    import io
    from PIL import Image
    from . import nfl2k5_keep_redskins as keep
    with Image.open(io.BytesIO(keep.picture_bytes("champion_props.png"))) as im:
        return np.asarray(im).copy()


def picture(doc, name):
    """One of the shipped pictures; a missing or changed file stops the build."""
    from PIL import Image
    raw = (ART / name).read_bytes()
    require(sha(raw) == doc["files"][name], f"{name}: the picture differs from its pin")
    with Image.open(ART / name) as im:
        return np.asarray(im).copy()


# --- the four pictures ---------------------------------------------------------------------------------------------

def helmet_photo(card, size):
    """The Team Select card's helmet on the photograph's black, as wide as the photograph allows."""
    from PIL import Image
    from .nfl2k5_menu_helmet_fixes import find_bar_y
    w, h = size
    rgba = card[:find_bar_y(card)]
    box = Image.fromarray(rgba[..., 3]).getbbox()
    require(box is not None, "the Team Select helmet card is empty")
    helmet = Image.fromarray(rgba, "RGBA").crop(box)
    # the whole newspaper is a squeezed picture: the helmet fills the photograph, with a little black above and at the back
    tall = round(h * 0.94)
    helmet = helmet.resize((round(w * 1.0), tall), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (4, 5, 8, 255))
    out.alpha_composite(helmet, (0, h - tall))
    rgb = np.asarray(out)[..., :3].astype(np.float32)
    # newsprint: a little less contrast, a little of the paper's blue
    rgb = 6 + rgb * 0.93 + np.array([0, 1, 3], np.float32)
    return rgb.clip(0, 255).astype(np.uint8)


def paper(rgba, name, card, headline=None):
    out = rgba.copy()
    x0, y0, x1, y1 = PHOTOS[name]
    out[y0:y1, x0:x1, :3] = helmet_photo(card, (x1 - x0, y1 - y0))
    if headline is not None:
        x0, y0, x1, y1 = HEADLINES[name]
        area = out[y0:y1, x0:x1, :3].astype(np.float32)
        require(headline.shape == area.shape[:2], f"{name}: headline size differs")
        light = area.mean(axis=2) > 165                      # the bare paper between the old letters
        clean = np.empty_like(area)
        for y in range(area.shape[0]):
            line = area[y][light[y]]
            clean[y] = np.median(line if len(line) > 12 else area[light], axis=0)
        grain = (np.arange(area.shape[1]) * 7 + np.arange(area.shape[0])[:, None] * 13) % 5 - 2
        clean += grain[..., None] * 0.8
        mask = headline.astype(np.float32)[..., None] / 255
        out[y0:y1, x0:x1, :3] = (clean * (1 - mask) + np.array(INK, np.float32) * mask).round().clip(0, 255)
    return out


def _letters(alpha):
    """[(x0, x1)] of one line of the light board."""
    lit = (alpha > 60).any(axis=0)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], lit.astype(np.int8), [0]])))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2])]


def sign(rgba, word):
    """The light board's first line set to ``word`` from the board's own letters."""
    from PIL import Image
    lines = ((0, 42, "REDSKINS"), (42, 84, "SUPERBOWL"), (84, 128, "CHAMPS"))
    glyphs = {}
    for y0, y1, text in lines:
        spans = _letters(rgba[y0:y1, :, 3])
        require(len(spans) == len(text), "the light board's letters are not the original ones")
        rows = np.flatnonzero((rgba[y0:y1, :, 3] > 60).any(axis=1))
        for letter, (a, b) in zip(text, spans):
            glyphs.setdefault(letter, rgba[y0 + rows[0]:y0 + rows[-1] + 1, a:b])
    require(set(word) <= set(glyphs), "the light board lacks a letter")
    tall = 38
    parts = [np.asarray(Image.fromarray(glyphs[c], "RGBA").resize((glyphs[c].shape[1], tall), Image.LANCZOS)) for c in word]
    gap = np.zeros((tall, 5, 4), np.uint8)
    gap[..., :3] = rgba[0, 0, :3]
    row = np.concatenate([p for c in parts for p in (c, gap)][:-1], axis=1)
    width = min(250, row.shape[1])
    row = np.asarray(Image.fromarray(row, "RGBA").resize((width, tall), Image.LANCZOS)).copy()
    out = rgba.copy()
    out[0:42, :] = rgba[0, 0]
    at = (256 - width) // 2
    out[2:2 + tall, at:at + width] = row
    return out


def recolour(area, colour):
    """A painted area in another colour, with its own light and wear."""
    luma = area.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    middle = max(float(np.median(luma)), 1.0)
    light = (luma / middle).clip(0.55, 1.6)[..., None]
    return (np.array(colour, np.float32) * light).round().clip(0, 255).astype(np.uint8)


def tunnel(rgba, club, art):
    out = rgba.copy()
    for x0, y0, x1, y1 in CELLS:
        cell = art[y0:y1, x0 - 128:x1 - 128]
        out[y0:y1, x0:x1] = np.where(cell[..., 3:] > 0, cell, np.uint8([0, 0, 0, 0]))
    for y0, y1, colour in club.get("wall", ()):
        out[y0:y1, 0:128, :3] = recolour(rgba[y0:y1, 0:128, :3], colour)
    if club.get("rail"):
        ys, xs = np.mgrid[0:256, 0:256]
        body = rgba[..., :3].astype(np.int16)
        rail = (xs >= 203) & (ys >= 134) & (np.abs(body - body[250, 250]).sum(axis=2) < 200) & (rgba[..., 3] > 0)
        # the painted triangle: right of its slanted edge
        rail &= (xs - 203) * 62 >= (196 - ys) * 52 - 60
        flat = rgba[..., :3][rail]
        out[..., :3][rail] = recolour(flat[None], club["rail"])[0]
    return out


# --- the disc ------------------------------------------------------------------------------------------------------

def _decode(raw, chunk):
    from tools import nfl_txtr as tx
    decoded, _ = tx.decode_chunk(raw, chunk)
    texture = tx.parse_texture(decoded, chunk)
    require(chunk.compressed and texture.format_code == 0x0B and texture.mip_levels == 1, "not a single P8 picture")
    rgba = np.frombuffer(bytes(tx.texture_to_rgba(decoded, chunk, texture)), np.uint8)
    return decoded, texture, rgba.reshape(texture.height, texture.width, 4)


def _fewer(rgba, colours, edges):
    """A flat picture in ``colours`` colours with ``edges`` steps of transparency (the retail board holds 23 in all)."""
    from PIL import Image
    out = rgba.copy()
    out[..., 3] = np.round(np.round(out[..., 3] / 255 * edges) * 255 / edges)
    shown = out[..., 3] > 0
    flat = Image.fromarray(out[shown][None, :, :3], "RGB").quantize(colours, Image.Quantize.MAXCOVERAGE, kmeans=3)
    out[shown, :3] = np.asarray(flat.convert("RGB"))[0]
    return out


def _encode(raw, chunk, decoded, texture, rgba, flat=False):
    """The chunk's span with the picture in it, at the stored size; fewer colours when it does not fit."""
    import sys
    from tools import nfl_txtr as tx
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import nfl_tset_png_import as palette_tools
    span = raw[chunk.offset:chunk.end_offset]
    w, h = texture.width, texture.height
    for step in ((64, 15), (32, 15), (32, 7), (24, 5), (16, 5), (12, 3)) if flat else (1, 2, 3, 4, 6, 8, 12):
        image = _fewer(rgba, *step) if flat else rgba.copy()
        if not flat and step > 1:
            image[..., :3] = ((image[..., :3].astype(np.uint16) + step // 2) // step * step).clip(0, 255)
        image[image[..., 3] == 0] = 0
        palette, levels, _ = palette_tools.quantize_levels([palette_tools.MipLevel(0, w, h, image.tobytes())])
        out = bytearray(decoded)
        at = chunk.system_bytes + texture.pixel_offset
        out[at:at + w * h] = tx.swizzle_2d(levels[0], w, h, 1)
        at = chunk.system_bytes + texture.palette_offset
        out[at:at + 1024] = palette_tools.palette_bytes(palette).ljust(1024, b"\0")
        try:
            rebuilt, _info = tx.rebuild_compressed_chunk_fixed_span(span, bytes(out))
        except tx.TxtrError:
            continue
        return rebuilt, step
    raise ChampionPropsError(f"{texture.name}: the picture does not fit its place on the disc")


def club_entry(archive, code, club, doc, redskins=False):
    """(entry, before, after, notes) of one club's set."""
    from tools import nfl_txtr as tx
    from . import nfl2k5_menu_helmet_w2026 as cards
    entry = archive.entries[FIRST_OUTER + club["set"]]
    before = archive.read(entry.virtual_offset, entry.size)
    chunks = tx.parse_chunks(before, allow_trailing=True)
    require(len(chunks) == len(TEXTURES), f"{code}: the entry does not hold the four pictures")
    span = cards.locate(archive, "logos", f"helm_a{club['card']}_0")[1]
    indices, palette, _base = cards.read_slot(span)
    card = palette[indices].astype(np.uint8)
    after, notes = bytearray(before), []
    for chunk in chunks:
        decoded, texture, rgba = _decode(before, chunk)
        name = texture.name
        if sha(decoded) != club["retail"].get(name):
            notes.append(dict(picture=name, state="kept", reason="not the original picture"))
            continue
        if name in PHOTOS:
            head = picture(doc, club["headline"][name]) if club.get("headline") else None
            new = paper(rgba, name, card, head)
        elif name == "superbowltunnel":
            new = tunnel(rgba, club, redskins_cells() if redskins else picture(doc, f"{code}.png"))
        elif club.get("sign"):
            new = sign(rgba, club["sign"])
        else:
            continue
        rebuilt, step = _encode(before, chunk, decoded, texture, new, flat=name == "superbowlsign")
        after[chunk.offset:chunk.end_offset] = rebuilt
        notes.append(dict(picture=name, state="applied", colour_step=step))
    return entry, before, bytes(after), notes


def draft_logo(archive, doc):
    """(offset, before, after) of the franchise draft's logo; ``after`` equals ``before`` when it is not the original."""
    from tools import nfl_txtr as tx
    entry = archive.entries[DRAFT_OUTER]
    raw = archive.read(entry.virtual_offset, entry.size)
    chunk = next((c for c in tx.parse_chunks(raw, allow_trailing=True) if c.kind == "TXTR"
                  and c.system_bytes + c.video_bytes == DRAFT_DECODED and b"d\0r\0a\0f\0t\0_\0l\0o\0g\0o\0" in
                  bytes(tx.decode_chunk(raw, c)[0][:c.system_bytes])), None)
    require(chunk is not None, "the franchise draft's logo is not on the disc")
    before = raw[chunk.offset:chunk.end_offset]
    decoded, texture, _rgba = _decode(raw, chunk)
    if sha(decoded) != doc["draft_logo"]["retail"]:
        return entry.virtual_offset + chunk.offset, before, before
    rebuilt, _step = _encode(raw, chunk, decoded, texture, picture(doc, doc["draft_logo"]["file"]), flat=True)
    return entry.virtual_offset + chunk.offset, before, rebuilt


def apply_to_image(image, *, keep_washington=False, progress=None, redskins=False):
    """Write the 32 clubs' sets in place; everything is prepared before the first write."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    say, doc = progress or (lambda *a: None), manifest()
    plan, clubs = [], []
    with OuterImage(Path(image)) as archive:
        for k, (code, club) in enumerate(sorted(doc["clubs"].items())):
            if keep_washington and code == "WAS":
                clubs.append(dict(club=code, state="kept", reason="this build keeps the Redskins"))
                continue
            say(f"Super Bowl winner's scenes: {code}", k + 1, len(doc["clubs"]))
            if redskins and code == "WAS":      # the paper and the light board already say REDSKINS on the disc
                club = {part: value for part, value in club.items() if part not in ("sign", "headline")}
            entry, before, after, notes = club_entry(archive, code, club, doc, redskins=redskins and code == "WAS")
            clubs.append(dict(club=code, state="applied" if after != before else "kept", pictures=notes))
            if after != before:
                plan.append((entry.virtual_offset, before, after))
        at, before, after = draft_logo(archive, doc)
        if after != before:
            plan.append((at, before, after))
    with OuterImage(Path(image), writable=True) as archive:
        done = []
        try:
            for at, before, after in plan:
                require(archive.read(at, len(before)) == before, "the winner's scenes changed while preparing")
                done.append((at, before))
                archive.write(at, after)
                require(archive.read(at, len(after)) == after, "the winner's scenes read back differently")
        except BaseException:
            for at, before in reversed(done):
                archive.write(at, before)
            raise
    return dict(schema=SCHEMA, state="applied" if plan else "kept", written=len(plan), clubs=clubs, draft_logo="applied" if after != before else "kept")


__all__ = ["SCHEMA", "FIRST_OUTER", "TEXTURES", "manifest", "apply_to_image", "club_entry", "draft_logo", "paper", "sign", "tunnel"]
