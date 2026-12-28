"""The Commanders' marks on the uniforms of Washington that are not style 0 (b81 stream-art I29; b82 commanders-marks).

The owner's rule (12/25): the default game is purely Commanders, the Redskins are for the people who tick Keep Washington
Redskins. The name on a screen comes from the club, the logo from the uniform:

* Schedule, standings, brackets and Team Select read the cards of the uniform's number: ``logos.cdf`` ``logo_29_<S>``,
  ``mini.cdf`` ``logo_s29_<S>``, ``mini_h29_<S>``, ``mini_a29_<S>``, ``flipchip.cdf`` ``29_flipchip_00_h<S>``.
* The pregame board, the scorebar, the pop-ups, halftime and SportsCenter look ``logo``, ``chiclet`` and ``flipchip`` up in
  the kit package that is worn (0x449E0 in HOME / AWAY; chunks 49, 50, 52).

So the uniforms the Commanders offer, 0, 1 (1993-1994) and 9 (2026 alternate), all carry the club's mark of style 0, and
the 1993-1994 kit loses its old marks: the round patch on the sleeves, clean and muddy, with its raised rim (chunk 46), on
the bench picture (chunk 51) and on the two Team Select cards, and the word on the helmet's bumper (chunks 11, 12).

Styles 2 to 8 are old uniforms with old marks all over (helmets, bumpers, the chest of 8). They keep them, with their own
logo in the kit and on the cards, for the classic Redskins teams, and the Commanders do not offer them: their years leave
the club's record, the one list every uniform choice asks (0xE2A90; 0xE2F20 steps an index that is not listed down to the
next one that is, so an old number in a save or a moment loads the 1993-1994 kit).

The classic Redskins in turn list neither 1 nor 9. Style 0 has no years, the game counts it as always there; the hooks of
nfl2k5_classic_crowd leave it out for a classic Redskins team whose record has no years for style 1.

``dress_goal_posts`` takes the word and the old mark off the goal post pads of the Commanders' stadium.

``apply_to_image`` runs with the other logo steps, ``finish`` behind the finished uniforms and the last read-back of the
moment kits. Both leave a disc alone whose club is not named Commanders, and pictures that are not the ones they know (a
user's own). With the option neither changes a uniform of another year.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

import numpy as np

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_jaguars_logo_2026 as jax
from . import nfl2k5_menu_helmet_w2026 as hw

SCHEMA = "nfl2k5_washington_alt_logos/v1"
CLUB = "Commanders"
ALT_STYLES = (1, 9)                     # the club's uniforms beside style 0
OLD_STYLES = tuple(range(2, 9))         # the classic Redskins' only
HISTORIC_STYLE = 10
CLASSIC_FILES = tuple(f"{copy}h-29-{year}-redskins-2.iff" for copy in ("", "HTS-") for year in (1982, 1987, 1991))
MENU_FAMILIES: tuple[tuple[str, str], ...] = (
    ("logos", "logo_29_%d"),
    ("mini", "logo_s29_%d"),
    ("mini", "mini_h29_%d"),
    ("mini", "mini_a29_%d"),
    ("flipchip", "29_flipchip_00_h%d"),
)
KIT_CHUNKS = (49, 50, 52)
ERA_STYLES = (1,)                       # 9 is the 2026 alternate
# SHA-256 of the RGBA of the original small pictures of 29H1 and 29A1 (logo, chiclet, flipchip): only these are replaced
ERA_ART = frozenset((
    "0eb0b912f0a3ecd50e0b0662fc189e249390e7563288dbb0d1f2e294d5fa342a",
    "49b44f64b1ee3f2bf8f2ce9ff5fbe9370c892a22c303f4f050b8621a2eb963ab",
    "9cf7a71f1f224edacef428c4923c1239a50a3b70ab547c48c441571bac7b723d",
))
# The round patch on the sleeves of 1993-1994: (chunk, texture) -> [(centre x, y, radius x, y, inner radius)], and the
# original picture's SHA-256 for the home and road kit. The inner radius is not 0 where only a raised rim is taken off.
PATCH_KITS = ("29H1", "29A1")
PATCH = {
    (3, "sleeve00"): dict(
        spots=((56.8, 25.9, 17.6, 17.6, 0), (71.0, 89.9, 17.6, 17.6, 0),),
        original={"29H1": "2d6c1d16a1f3f2038cc7635feb76098fbec21d147f35ccf8a03b30e444c1310c",
                  "29A1": "d2e8512983d6d35d62cb7d9d199656ba060413b92e03b1398e7d51435ff3815f"},
        cleared={"29H1": "eaf6ef551756b6163ad071c6f6c1efc77ad80e9bd3cd9de981415c3bdfe5706b",
                 "29A1": "d482700458a6889b1d6fe451e237699997624c333e17606cada3e0e8aed5b917"}),
    (46, "bump_sleeve"): dict(
        spots=((56.4, 25.4, 18.6, 18.6, 12.5), (70.8, 89.5, 18.6, 18.6, 12.5),),
        original={"29H1": "9e44c20b03d71d0bf48b1e57771a09cc8fdfef7975bedb33028f47cfd6b0d2c4",
                  "29A1": "9e44c20b03d71d0bf48b1e57771a09cc8fdfef7975bedb33028f47cfd6b0d2c4"},
        cleared={"29H1": "ef551100b439afd8fccc5fecd8b4c14933fc17ad94dc95eb965cff5d1100720c",
                 "29A1": "ef551100b439afd8fccc5fecd8b4c14933fc17ad94dc95eb965cff5d1100720c"}),
    (51, "splayer"): dict(
        spots=((223.6, 111.3, 9.6, 7.9, 0),),
        original={"29H1": "2e6d1f5d44b8f230a5f1eff8f3cbb16262d46141fb68648c9d4c2c6aa8d5cd41",
                  "29A1": "fe86042de879bbb591a28c001137513f11eb4bed2696e37b9fcb57a610169755"},
        cleared={"29H1": "3666179169264a6b57e7a966c6b8f2b99fb214f47b534f9d69bdf584fab6e287",
                 "29A1": "84bf7e6e817c795c1e55ff307e682edd7ac08995cbf859a539ffaef28237e3ed"}),
}
# The Team Select cards of the same kit show the edge of the patch at the end of the sleeve: its outline on the card, and
# how much darker the cloth gets towards the outline of the sleeve (read from the cloth above the patch).
# REDSKINS on the helmet's bumper: (chunk, SHA-256 of the box in the original and in the finished uniform)
WORD_BOX = (slice(65, 78), slice(190, 255))
WORD_CHUNKS = {11: ("e5c39645e17e20bbab4333f3822176e308eba72aab26f7303405c7361d5f2039",), 12: ("6ae08111b8fef040c2d56b5a57d6c3babded238c029639f7e3cacb1670981f3d", "b18e713f90589608bfcccac0acf1aa23c085f0ee3c06953d4c467857a3ad5118")}
CARD_ART = {"unif_h29_1": "137da07d10b3a047a0e6ce57d75b5f6f3ae3a58238e026b7bf7e17fafe577cab",
            "unif_a29_1": "078860c9b44613dfb7045c55ae68778bf2d8bef4a453bf5e41179f5f6a49a065"}
CARD_CLEARED = {"unif_h29_1": "de63ffc0c53dfbf7024b7b12d7267c39e7bb72c4ace8de5528f4b679024ff24c",
                "unif_a29_1": "8effa103f0874b9c228344203dd957c53858b1922abcb634aa5a391d1d086327"}
CARD_OUTLINE = ((230, 63), (232, 57), (236, 57), (241, 64), (242, 84), (237, 84), (232, 87), (231, 90), (224, 90), (224, 80),
                (226, 71), (229, 65))
CARD_EDGE = (0.15, 0.4, 0.65, 0.85, 0.95)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _copy_slot_pixels(src_span: bytes, dst_span: bytes) -> bytes:
    """Copy P8 swizzled pixels + 1024-byte palette from ``src_span`` into ``dst_span``, keeping ``dst_span``'s header."""
    hs.require(len(src_span) == len(dst_span), "Washington menu slot size mismatch")
    tx, _fill, _pt = jax._tools()
    sc = tx.parse_chunks(src_span, allow_trailing=True)[0]
    dc = tx.parse_chunks(dst_span, allow_trailing=True)[0]
    sd, _ = tx.decode_chunk(src_span, sc)
    dd, _ = tx.decode_chunk(dst_span, dc)
    st = tx.parse_texture(sd, sc)
    dt = tx.parse_texture(dd, dc)
    hs.require(
        not sc.compressed and not dc.compressed
        and st.format_code == 0x0B and dt.format_code == 0x0B
        and (st.width, st.height, st.mip_levels) == (dt.width, dt.height, dt.mip_levels),
        "Washington menu slots must be matching uncompressed P8 textures",
    )
    nbytes = st.width * st.height
    s_pix = 32 + sc.system_bytes + st.pixel_offset
    s_pal = 32 + sc.system_bytes + st.palette_offset
    d_pix = 32 + dc.system_bytes + dt.pixel_offset
    d_pal = 32 + dc.system_bytes + dt.palette_offset
    out = bytearray(dst_span)
    out[d_pix:d_pix + nbytes] = src_span[s_pix:s_pix + nbytes]
    out[d_pal:d_pal + 1024] = src_span[s_pal:s_pal + 1024]
    return bytes(out)


def _slot_rgba(span: bytes) -> np.ndarray:
    idx, pal, _ = hw.read_slot(span)
    return pal[idx].astype(np.uint8)


def _rgba_equal(a: np.ndarray, b: np.ndarray) -> bool:
    if a.shape != b.shape:
        return False
    return float(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean()) < 4.0


def without_patch(rgb: np.ndarray, spots) -> tuple[np.ndarray, np.ndarray]:
    """(picture, mask): each spot filled from the cloth around it. The fill is the smooth surface through the edge of the
    spot (every texel the mean of its four neighbours), so a stain or a fold that crosses the edge runs on."""
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    mask = np.zeros((h, w), bool)
    for cx, cy, rx, ry, inner in spots:
        r = np.hypot((xx - cx) / rx, (yy - cy) / ry)
        mask |= (r <= 1) & (r * rx >= inner)
    out = rgb.astype(np.float64)
    out[mask] = out[~mask & _near(mask)].mean(0)
    for _ in range(4000):
        p = np.pad(out, ((1, 1), (1, 1), (0, 0)), "edge")
        new = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        step = np.abs(new[mask] - out[mask]).max()
        out[mask] = new[mask]
        if step < 0.01:
            break
    return np.clip(np.rint(out), 0, 255).astype(np.uint8), mask


def _near(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def _mip_masks(mask, sizes):
    """The texels of every level that hold a part of the mask."""
    out = [mask]
    for w, h in sizes[1:]:
        m = out[-1]
        out.append((m[0::2, 0::2] | m[1::2, 0::2] | m[0::2, 1::2] | m[1::2, 1::2]).reshape(h, w))
    return out


def clear_patch(span: bytes, name: str, spots) -> bytes:
    """One chunk span of the 1993-1994 kits without the patch. The palettes stay and no texel outside the spots changes."""
    from . import nfl2k5_kit_fixes_2026 as kf
    chunk = kf.parse_chunks(span)[0]
    decoded, _ = kf.decode_chunk(span, chunk)
    if chunk.kind == "TXTR":
        t = kf.parse_texture(decoded, chunk)
        texture = dict(name=t.name, pixel=t.pixel_offset, palette=t.palette_offset, width=t.width, height=t.height,
                       mips=t.mip_levels)
        if t.format_name == "A8R8G8B8":
            return _clear_relief(span, chunk, decoded, texture, spots)
        textures = [texture]
    else:
        textures = kf._tset_textures(decoded)           # clean and muddy share one index plane
        hs.require(textures[0]["pixel"] == textures[1]["pixel"], f"{name}: the muddy picture has its own plane")
    planes = kf.read_planes(decoded, chunk, textures[0])
    palettes = [kf.read_palette(decoded, chunk, t)[:, :3].astype(np.float64) for t in textures]
    both = np.concatenate(palettes, axis=1)
    level0 = [without_patch(p[planes[0]].astype(np.uint8), spots) for p in palettes]
    masks = _mip_masks(level0[0][1], [pl.shape[::-1] for pl in planes])
    pictures = [picture.astype(np.float64) for picture, _mask in level0]
    for level, (plane, mask) in enumerate(zip(planes, masks)):
        if level:
            pictures = [(p[0::2, 0::2] + p[1::2, 0::2] + p[0::2, 1::2] + p[1::2, 1::2]) / 4 for p in pictures]
        want = np.concatenate([p[mask] for p in pictures], axis=1)
        plane[mask] = ((want[:, None] - both[None]) ** 2).sum(-1).argmin(1)
    return _packed(span, kf.write_texture(decoded, chunk, textures[0], planes))


def _clear_relief(span, chunk, decoded, texture, spots):
    from . import nfl2k5_kit_fixes_2026 as kf
    out, at, mask, picture = bytearray(decoded), chunk.system_bytes + texture["pixel"], None, None
    for w, h in kf.mip_sizes(texture):
        size = w * h * 4
        raw = np.frombuffer(kf.unswizzle_2d(decoded[at:at + size], w, h, 4), np.uint8).reshape(h, w, 4).copy()
        if mask is None:
            picture, mask = without_patch(raw, spots)
            picture = picture.astype(np.float64)
        else:
            picture = (picture[0::2, 0::2] + picture[1::2, 0::2] + picture[0::2, 1::2] + picture[1::2, 1::2]) / 4
            mask = _mip_masks(mask, [None, (w, h)])[1]
        raw[mask] = np.rint(picture[mask])
        out[at:at + size] = kf.swizzle_2d(np.ascontiguousarray(raw).tobytes(), w, h, 4)
        at += size
    return _packed(span, bytes(out))


def _packed(span: bytes, new: bytes) -> bytes:
    """The chunk with its new content in the same space (the finished uniforms' packer, which decodes it again)."""
    from . import nfl2k5_kit_fixes_2026 as kf
    from . import nfl2k5_uniform_art_2026 as art
    chunk = kf.parse_chunks(span)[0]
    raw = art.encode(new, kf.decode_chunk(span, chunk)[1], chunk, chunk.stored_size)
    hs.require(len(raw) == len(span), "a kit chunk changed its size")
    return raw


def _picture(span: bytes, name: str | None = None) -> np.ndarray:
    """The level 0 RGBA of a kit chunk (the clean picture of a pair)."""
    from . import nfl2k5_uniform_art_2026 as art
    from . import nfl2k5_kit_fixes_2026 as kf
    chunk = kf.parse_chunks(span)[0]
    decoded, _ = kf.decode_chunk(span, chunk)
    if chunk.kind == "TSET":
        return art.picture(decoded, chunk, name)
    t = kf.parse_texture(decoded, chunk)
    return np.frombuffer(bytes(kf.texture_to_rgba(decoded, chunk, t)), np.uint8).reshape(t.height, t.width, 4)


def card_without_patch(rgba: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(card, mask): the end of the sleeve in plain cloth. Only cloth left of and above the patch gives the colour."""
    from PIL import Image, ImageDraw
    image = Image.new("1", rgba.shape[1::-1])
    ImageDraw.Draw(image).polygon(CARD_OUTLINE, fill=1)
    solid = rgba[..., 3] > 200
    mask = np.asarray(image, bool) & solid
    left, top = min(x for x, _y in CARD_OUTLINE), min(y for _x, y in CARD_OUTLINE)
    yy, xx = np.mgrid[0:rgba.shape[0], 0:rgba.shape[1]]
    edge = np.array([np.flatnonzero(row).max(initial=0) for row in mask])[:, None] - xx
    cloth = solid & ~mask & (((xx < left + 12) & (yy < 90) & (xx < 231)) | (yy < top)) & ((edge > 4) | (yy >= top))
    known = (cloth & _near(mask)).astype(np.float64)
    out = rgba[..., :3].astype(np.float64)
    out[mask] = out[known > 0].mean(0)
    weight = (mask | (known > 0)).astype(np.float64)
    for _ in range(1500):
        total, count = np.zeros_like(out), np.zeros(weight.shape)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(weight, step, axis)
            total += np.roll(out, step, axis) * near[..., None]
            count += near
        out[mask] = total[mask] / np.maximum(count[mask], 1)[:, None]
    for distance, factor in enumerate(CARD_EDGE):
        out[mask & (edge == distance)] *= factor
    result = rgba.copy()
    result[mask, :3] = np.clip(np.rint(out[mask]), 0, 255)
    return result, mask


def clear_card(span: bytes) -> bytes:
    """A Team Select card slot without the patch: the palette stays, only texels inside the outline change."""
    indexes, palette, _ = hw.read_slot(span)
    want, mask = card_without_patch(_slot_rgba(span))
    planes = indexes.copy()
    planes[mask] = ((want[mask][:, None].astype(np.float64) - palette[None].astype(np.float64)) ** 2).sum(-1).argmin(1)
    tx, _fill, _pt = jax._tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(span, chunk)
    t = tx.parse_texture(decoded, chunk)
    hs.require(not chunk.compressed and t.mip_levels == 1, "a Team Select card is not a plain slot")
    at = 32 + chunk.system_bytes + t.pixel_offset
    size = t.width * t.height
    return span[:at] + tx.swizzle_2d(np.ascontiguousarray(planes, np.uint8).tobytes(), t.width, t.height, 1) + span[at + size:]


def clear_word(span: bytes) -> bytes:
    """A helmet chunk without the word on the bumper, filled with the white of the bumper."""
    from . import nfl2k5_kit_fixes_2026 as kf
    chunk = kf.parse_chunks(span)[0]
    decoded, _ = kf.decode_chunk(span, chunk)
    t = kf.parse_texture(decoded, chunk)
    texture = dict(name=t.name, pixel=t.pixel_offset, palette=t.palette_offset, width=t.width, height=t.height, mips=t.mip_levels)
    planes = kf.read_planes(decoded, chunk, texture)
    mask = np.zeros(planes[0].shape, bool)
    mask[WORD_BOX] = True
    white = np.bincount(planes[0][WORD_BOX].ravel()).argmax()
    for plane, part in zip(planes, _mip_masks(mask, [pl.shape[::-1] for pl in planes])):
        plane[part] = white
    return _packed(span, kf.write_texture(decoded, chunk, texture, planes))


def _is_commanders(roster: bytes) -> int | None:
    """Where Washington's record stands in the main roster file, when its club is named Commanders."""
    body = roster[32:]
    for at, code in hs.team_records(roster)[:32]:
        if code == "29" and hs.utf16(body, hs.rel(body, at + 0x104)).lower() == CLUB.lower():
            return 32 + at
    return None


def finish(image: Path | str) -> dict:
    """Behind the finished uniforms: the word leaves the bumper of 1993-1994, the Commanders' record lists only the
    uniforms that are theirs, and those of the classic Redskins do not list them."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    from . import nfl2k5_kit_fixes_2026 as kf
    with OuterImage(Path(image), writable=True) as archive:
        entries = {e.name_id: e for e in archive.entries}
        roster = entries[hs.ROSTER_OUTER_ID]
        raw = archive.read(roster.virtual_offset, roster.size)
        at = _is_commanders(raw)
        if at is None:
            return dict(schema=SCHEMA, state="other_club", written=[], kept_art=[])
        plan, kept = [], []
        for kit in PATCH_KITS:
            entry = entries.get(hs.name_id(kit + ".IFF"))
            if entry is None:
                continue
            package = archive.read(entry.virtual_offset, entry.size)
            chunks = kf.parse_chunks(package)
            for index, known in WORD_CHUNKS.items():
                span = package[chunks[index].offset:chunks[index].end_offset]
                box = _picture(span)[..., :3][WORD_BOX]
                if (box == box[0, 0]).all():
                    continue
                if sha(box.tobytes()) not in known:
                    kept.append(f"{kit}.IFF:helmet {index}")
                    continue
                plan.append((entry.virtual_offset + chunks[index].offset, span, clear_word(span), f"{kit}.IFF:helmet {index} without the word"))
        first = at + hs.TABLE + 4 * (OLD_STYLES[0] - 1)
        years = raw[first:first + 4 * len(OLD_STYLES)]
        if any(years):
            plan.append((roster.virtual_offset + first, years, bytes(len(years)), "the Commanders' record without styles 2 to 8"))
        for name in CLASSIC_FILES:
            entry = entries.get(hs.name_id(name))
            if entry is None:
                continue
            team = archive.read(entry.virtual_offset, entry.size)
            (start, code), = hs.team_records(team)
            hs.require(code == "29", f"{name}: not a Washington team")
            own = team[32 + start + hs.STYLE]
            if own in (0, *ALT_STYLES):                     # no uniform of its own to fall back on
                kept.append(name)
                continue
            for style in ALT_STYLES:
                first = 32 + start + hs.TABLE + 4 * (style - 1)
                if any(team[first:first + 4]):
                    plan.append((entry.virtual_offset + first, team[first:first + 4], bytes(4), f"{name} without style {style}"))
        done = []
        try:
            for where, before, after, label in plan:
                hs.require(archive.read(where, len(before)) == before, f"{label}: changed after preflight")
                done.append((where, before))
                hs.require(archive.write(where, after) == len(after) and archive.read(where, len(after)) == after, f"{label}: read-back differs")
        except BaseException:
            for where, before in reversed(done):
                archive.write(where, before)
            raise
    return dict(schema=SCHEMA, state="applied", written=[row[3] for row in plan], kept_art=kept)


# The goal post pads of Northwest Stadium: the original pictures (decoded resource, SHA-256) of a dry day, rain and snow, and
# the colour of their cloth between the wrinkles.
PADS = {
    "3bf35ae2d1": (133, 49, 56), "a569d1e22c": (133, 49, 56),
    "47d64c53ea": (127, 22, 32), "45ca1414d2": (127, 22, 32),
    "5b275abe72": (133, 49, 56), "4fb7fb401f": (133, 49, 56),
}
PAD_FILES = tuple(f"s29{time}{weather}.iff" for time in "dan" for weather in "drs")
PAD_BURGUNDY, PAD_COLLAR = (96, 20, 34), (38, 66, 108)          # measured on the photo below, a little under its brightness


def pad_picture(original: np.ndarray, cloth: tuple[int, int, int], mark: np.ndarray) -> np.ndarray:
    """The pad as it stands in the stadium: burgundy without a word, a W at mid height, the league's collar at the top
    (photo of the empty stadium on a 2025 game day, commanders.com, "best scenics from the 2025 season").
    Repainted by us over the original's shading: its folds, water and snow stay. ``mark`` is the club's W."""
    from . import nfl2k5_super_bowl_walls as walls
    a = original.astype(np.float64)
    for (x0, x1, y0, y1), step in (((95, 116, 1, 62), -21), ((46, 75, 2, 128), 29)):      # the ESPN plate; word and mark
        width, soft = x1 - x0, np.ones(x1 - x0)
        soft[:3], soft[-3:] = (0.25, 0.5, 0.75), (0.75, 0.5, 0.25)
        a[y0:y1, x0:x1, :3] += (a[y0:y1, x0 + step:x1 + step, :3] - a[y0:y1, x0:x1, :3]) * soft[None, :width, None]
    white = ((a[..., 1] - cloth[1]) / (255 - cloth[1])).clip(0, 1)[..., None]                  # snow and the shine of folds
    shade = (a[..., 0] / cloth[0]).clip(0, 1)[..., None]
    paint = np.empty((128, 128, 4), np.uint8)
    paint[...] = (*PAD_BURGUNDY, 255)
    paint[2:16] = (*PAD_COLLAR, 255)
    for picture, (row, wide, high) in ((mark, (73, 24, 14)), (walls.modern_shield(), (9, 10, 12))):
        y, x = row - high // 2, 64 - wide // 2
        box = paint[y:y + high, x:x + wide]
        paint[y:y + high, x:x + wide] = walls.over(box, walls.fit_mark(picture, wide, high, margin=0.0, budget=96))
    out = original.copy()
    out[..., :3] = (paint[..., :3] * shade * (1 - white) + 255 * white + 0.5).clip(0, 255).astype(np.uint8)
    return out


def dress_goal_posts(image: Path | str) -> dict:
    """The goal post pads of the Commanders' stadium without the word REDSKINS and the old mark. Same sizes and places; only
    the pictures this module knows. The Anniversary games have stadium files of their own and keep their pads."""
    from tools.nfl2k5_playbook_position_recode import OuterImage
    from . import nfl2k5_modern_metlife as mm, nfl2k5_modern_surfaces as surfaces
    tx = mm._tools()[0]
    written, kept, spans = {}, [], {}
    with OuterImage(Path(image), writable=True) as archive:
        entries = {e.name_id: e for e in archive.entries}
        roster, kit = entries[hs.ROSTER_OUTER_ID], entries.get(hs.name_id("29H0.IFF"))
        if kit is None or _is_commanders(archive.read(roster.virtual_offset, roster.size)) is None:
            return dict(state="other_club", written=[], kept_art=[])
        package = archive.read(kit.virtual_offset, kit.size)
        chunk = tx.parse_chunks(package, allow_trailing=True)[KIT_CHUNKS[0]]
        mark = _picture(mm.scene_span(package, chunk))
        for name in PAD_FILES:
            entry = entries.get(hs.name_id(name))
            if entry is None:
                continue
            before = archive.read(entry.virtual_offset, entry.size)
            after = bytearray(before)
            for chunk in tx.parse_chunks(before, allow_trailing=True):
                if chunk.kind != "TXTR":
                    continue
                decoded, _ = tx.decode_chunk(before, chunk)
                info = tx.parse_texture(decoded, chunk)
                if info.name not in ("pad_north", "pad_south"):
                    continue
                known, span = sha(decoded)[:10], mm.scene_span(before, chunk)
                if known not in PADS:
                    kept.append(f"{name}:{info.name}")
                    continue
                if span not in spans:
                    spans[span] = _pad_span(mm, tx, span, decoded, chunk, info, PADS[known], mark)
                after[chunk.offset:chunk.offset + len(span)] = spans[span]
            if bytes(after) != before:
                hs.require(archive.write(entry.virtual_offset, bytes(after)) == len(after)
                           and archive.read(entry.virtual_offset, entry.size) == bytes(after), f"{name}: read-back differs")
                written[name] = (before, bytes(after))
    followed = surfaces.follow_receipts(Path(image), written) if written else []
    return dict(state="applied", written=sorted(written), kept_art=kept, receipts=followed)


def _pad_span(mm, tx, span, decoded, chunk, info, cloth, mark) -> bytes:
    original = np.frombuffer(bytes(tx.texture_to_rgba(decoded, chunk, info)), np.uint8).reshape(info.height, info.width, 4)
    art = pad_picture(original, cloth, mark)
    row = {key: getattr(info, key) for key in ("width", "height", "mip_levels", "pixel_offset", "palette_offset")}
    fault = None
    for cap in mm.PALETTE_CAPS:
        edited = bytearray(decoded)
        mm.write_p8(edited, chunk.system_bytes, row, art, cap)
        try:
            rebuilt = mm.fit_span(span, bytes(edited))[0]
        except (tx.TxtrError, mm.ModernMetLifeError) as exc:
            fault = exc
            continue
        back, _ = tx.decode_chunk(rebuilt, tx.parse_chunks(rebuilt, allow_trailing=True)[0])
        hs.require(back == bytes(edited) and len(rebuilt) == len(span), f"{info.name}: the pad reads back differently")
        return rebuilt
    raise ValueError(f"{info.name}: the goal post pad does not fit its place: {fault}")


def patch_plan(kit: str, raw: bytes) -> tuple[list[tuple[int, bytes, bytes, str]], list[str]]:
    """([(offset in the package, before, after, label)], pictures left alone because they are other art). A picture that
    has lost its patch already is in neither list."""
    from . import nfl2k5_kit_fixes_2026 as kf
    chunks, plan, kept = kf.parse_chunks(raw), [], []
    for (index, name), row in PATCH.items():
        span = raw[chunks[index].offset:chunks[index].end_offset]
        now = sha(_picture(span, name).tobytes())
        if now == row["cleared"][kit]:
            continue
        if now != row["original"][kit]:
            kept.append(f"{kit}.IFF:{name}")
            continue
        plan.append((chunks[index].offset, span, clear_patch(span, name, row["spots"]), f"{kit}.IFF:{name} without the patch"))
    return ([], kept) if kept else (plan, kept)          # the three belong together


def apply_to_image(
    image: Path | str,
    *,
    keep_washington: bool = False,
    era_kits: bool = True,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """The marks of style 0 on the cards and in the kits of the club's other uniforms, and the patch off 1993-1994.
    ``era_kits`` False (Keep Washington Redskins with the modern uniforms): only style 9."""
    if keep_washington:
        return dict(schema=SCHEMA, state="skipped_keep_washington", written=0, slots=[])

    from tools.nfl2k5_playbook_position_recode import OuterImage

    tx, _fill, _pt = jax._tools()
    try:
        archive_cm = OuterImage(Path(image), writable=True)
        archive = archive_cm.__enter__()
    except (ValueError, OSError):
        return dict(schema=SCHEMA, state="other_image", written=0, slots=[])

    written_slots: list[str] = []
    kept: list[str] = []
    attempted: list[tuple[int, bytes]] = []
    try:
        plan: list[tuple[int, bytes, bytes, str]] = []

        # 1. the cards of the menus
        for agg, pattern in MENU_FAMILIES:
            try:
                _at0, span0 = jax._locate_agg(archive, agg, pattern % 0)
            except (ValueError, KeyError, hs.HistoricStylesError):
                continue
            rgba0 = _slot_rgba(span0)
            # If historic spare style 10 exists and is identical to style 0, style 0 is still retail (no Commanders art)
            try:
                _at10, span10 = jax._locate_agg(archive, agg, pattern % HISTORIC_STYLE)
                if _rgba_equal(rgba0, _slot_rgba(span10)):
                    continue
            except (ValueError, KeyError, hs.HistoricStylesError):
                pass
            for s in ALT_STYLES:
                member = pattern % s
                try:
                    at, before = jax._locate_agg(archive, agg, member)
                except (ValueError, KeyError, hs.HistoricStylesError):
                    continue
                after = _copy_slot_pixels(span0, before)
                if after != before:
                    plan.append((at, before, after, f"{agg}/{member}"))

        # 2. 29H9/29A9 (2026 Hail Raiser alternate) and the uniforms of other years: ch49/50/52 from 29H0/29A0
        entries = {e.name_id: e for e in archive.entries}
        roster = entries.get(hs.ROSTER_OUTER_ID)
        era_kits = era_kits and roster is not None and _is_commanders(archive.read(roster.virtual_offset, roster.size)) is not None
        styles = (*ERA_STYLES, 9) if era_kits else (9,)
        for side, style in ((side, style) for style in styles for side in "HA"):
            src_kit = f"29{side}0.IFF"
            dst_kit = f"29{side}{style}.IFF"
            if hs.name_id(src_kit) not in entries or hs.name_id(dst_kit) not in entries:
                continue
            es = entries[hs.name_id(src_kit)]
            ed = entries[hs.name_id(dst_kit)]
            raw_s = archive.read(es.virtual_offset, es.size)
            raw_d = archive.read(ed.virtual_offset, ed.size)
            cs = tx.parse_chunks(raw_s, allow_trailing=True)
            cd = tx.parse_chunks(raw_d, allow_trailing=True)
            for ci in KIT_CHUNKS:
                if ci >= len(cs) or ci >= len(cd) or cs[ci].kind != "TXTR" or cd[ci].kind != "TXTR":
                    continue
                sp_s = raw_s[cs[ci].offset:cs[ci].end_offset]
                sp_d = raw_d[cd[ci].offset:cd[ci].end_offset]
                c_s = tx.parse_chunks(sp_s)[0]
                c_d = tx.parse_chunks(sp_d)[0]
                dec_s, _ = tx.decode_chunk(sp_s, c_s)
                dec_d, _ = tx.decode_chunk(sp_d, c_d)
                t_s = tx.parse_texture(dec_s, c_s)
                t_d = tx.parse_texture(dec_d, c_d)
                if (t_s.width, t_s.height) != (t_d.width, t_d.height):
                    continue
                rgba_s = np.frombuffer(tx.texture_to_rgba(dec_s, c_s, t_s), np.uint8).reshape(t_s.height, t_s.width, 4)
                rgba_d = np.frombuffer(tx.texture_to_rgba(dec_d, c_d, t_d), np.uint8).reshape(t_d.height, t_d.width, 4)
                if not _rgba_equal(rgba_s, rgba_d):
                    if style in ERA_STYLES and sha(rgba_d.tobytes()) not in ERA_ART:
                        kept.append(f"{dst_kit}:{t_d.name}")       # a user's own picture
                        continue
                    after = jax.update_compressed_txtr(sp_d, rgba_s)
                    plan.append((ed.virtual_offset + cd[ci].offset, sp_d, after, f"{dst_kit}:{t_d.name}"))

        # 3. the round patch of 1993-1994
        for kit in PATCH_KITS if era_kits else ():
            entry = entries.get(hs.name_id(kit + ".IFF"))
            if entry is not None:
                rows, other = patch_plan(kit, archive.read(entry.virtual_offset, entry.size))
                plan += [(entry.virtual_offset + at, before, after, label) for at, before, after, label in rows]
                kept += other
        for card, original in CARD_ART.items() if era_kits else ():
            try:
                at, before = jax._locate_agg(archive, "logos", card)
            except (ValueError, KeyError, hs.HistoricStylesError):
                continue
            now = sha(_slot_rgba(before).tobytes())
            if now == CARD_CLEARED[card]:
                continue
            if now == original:
                plan.append((at, before, clear_card(before), f"logos/{card} without the patch"))
            else:
                kept.append(f"logos/{card}")

        try:
            total = len(plan)
            for idx_w, (at, before, after, label) in enumerate(plan, 1):
                if progress is not None and (idx_w == 1 or idx_w % 10 == 0 or idx_w == total):
                    progress(f"Washington Commanders alt logos ({idx_w}/{total}): {label}", idx_w, total)
                hs.require(archive.read(at, len(before)) == before, f"{label} changed after preflight")
                attempted.append((at, before))
                hs.require(archive.write(at, after) == len(after), f"short write for {label}")
                hs.require(archive.read(at, len(after)) == after, f"read-back mismatch for {label}")
                written_slots.append(label)
        except BaseException:
            for at, before in reversed(attempted):
                archive.write(at, before)
            raise
    finally:
        archive_cm.__exit__(None, None, None)

    return dict(
        schema=SCHEMA,
        state="applied",
        written=len(written_slots),
        slots=written_slots,
        kept_art=kept,
    )
