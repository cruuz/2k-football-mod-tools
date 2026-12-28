"""Modern 2026 NFL Playoffs sideline and conference championship field art across all 32 home venues (I34).

Retail ESPN NFL 2K5 ships 2004-era ``playoff_logo`` (maroon NFL Playoffs sideline strip) and 2004-era
``AFC_shield`` / ``NFC_shield`` (25-star NFL shield + old conference crests) inside every home stadium's
``field`` SCNE (``s00..s30``, ``s37``, nine time/weather bundles each). Franchise playoff games
(``[0xE5FF80] == 6``) unhide those materials at runtime (0x9C6C4..0x9C7CD).

This module paints modern 128 x 128 RGBA field art from ``data/nfl2k5_playoff_field_art/`` into those
three P8 slots in place, preserving every bundle's wrapper, chunk count, and exact file size.
"""
from __future__ import annotations

import hashlib
import math
import struct
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from . import nfl2k5_modern_metlife as mm

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_playoff_field_art"
VENUES = tuple(f"s{i:02d}" for i in range(31)) + ("s37",)
#: Stadiums without a club of their own: the ones a created team picks, the event field s31/s39 and the classic teams' s48. They
#: hold the same three 2004 pictures on the same places; they take the same three 2026 pictures and nothing else changes there.
CREATED_VENUES = ("s31", "s36", "s39", "s48") + tuple(f"s{i}" for i in range(50, 60))
VARIANTS = tuple(f"{v}{t}{w}.iff" for v in VENUES for t in "dan" for w in "drs")
MATERIALS = ("playoff_logo", "AFC_shield", "NFC_shield")
PALETTE_CAPS = (64, 48, 32, 24, 16)
SCHEMA = "nfl2k5_playoff_field_art/v1"


# b81: a real field carries the NFL shield either on both 25 yard lines or in the end zones; the retail fields have none. A stadium only ever
# hosts its own conference's title game, so the other conference's shield (material, 128 x 128 picture and two quads) is
# loaded at every home and never drawn. It becomes the 25 yard shield: renamed to a name the executable never looks up
# (it hides AFC_shield and NFC_shield outside a title week, see nfl2k5_super_bowl_fields), painted with the official
# shield and moved. No byte is added to the scene.
FIELD_SHIELD = "nfl_shield"
NFC_VENUES = frozenset(("s00", "s01", "s04", "s05", "s07", "s09", "s10", "s15", "s17", "s18", "s21", "s23", "s25", "s26", "s27", "s29"))
#: yards, from 2026 game pictures straightened on the hash marks and the sideline (Jacksonville, Miami, New England): on the
#: 25, centred 5.5 yards from the sideline, 1.95 yards tall across the field. From the TV side one is near on the left and
#: one far on the right, and both read upright from there.
SHIELD_FROM_MID_YD, SHIELD_FROM_SIDELINE_YD, SHIELD_ACROSS_YD = 25.0, 5.5, 1.95
#: These homes paint the shield in the end zone and leave the 25s bare (2026 game pictures of the 25 out to the sideline):
#: Buffalo, Chicago, Indianapolis, Pittsburgh, San Francisco, Seattle, Tampa Bay. The spare conference shield stays as it
#: is there, loaded and never drawn.
SHIELD_IN_END_ZONE = frozenset(("s03", "s05", "s11", "s22", "s25", "s26", "s27"))
HALF_WIDTH_YD = 160.0 / 6.0


def spare_shield(prefix: str) -> str:
    """The conference shield a home can never show."""
    return "AFC_shield" if prefix in NFC_VENUES else "NFC_shield"


def shield_mark() -> np.ndarray:
    from . import nfl2k5_super_bowl_fields as sbf
    from . import nfl2k5_super_bowl_walls as walls
    return sbf.trim(walls.modern_shield())


def paint_field_shields(edited: bytearray, rec: dict, decoded: bytes, prefix: str) -> dict:
    """Name and place the spare conference shield as the NFL shield on both 25s (its picture is painted by the caller)."""
    from . import nfl2k5_midfield_centre as centre
    from . import nfl2k5_super_bowl_fields as sbf
    spare = spare_shield(prefix)
    shape = next(x for x in rec["shapes"] if x["name"] == sbf.OVERLAY_SHAPE)
    st0, st1 = sbf._stream(shape, 0), sbf._stream(shape, 1)
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
    height, width = shield_mark().shape[:2]
    scale = sbf.TEXTURE / (sbf.TEXTURE - 2 * sbf.MARGIN) * sbf.YARD_M * 100.0
    across, along = SHIELD_ACROSS_YD * scale, SHIELD_ACROSS_YD * width / height * scale
    turn = float(-centre.MIDFIELD_TOP)     # upright from the same side as the midfield logo
    yard = sbf.YARD_M * 100.0
    ranges, seen = [], set()
    for quad in sbf._quads(rec, decoded, shape, spare):
        z = sum(struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i)[2] for i in quad) / 4
        require(abs(z) > 100, f"{spare}: a quad sits on midfield")
        side = 1.0 if z > 0 else -1.0
        seen.add(side)
        for i in quad:
            at = st0["offset"] + st0["stride"] * i
            _x, y, _z = struct.unpack_from("<3f", decoded, at)
            qu, qv = struct.unpack_from("<2h", decoded, st1["offset"] + st1["stride"] * i + 4)
            u, v = round(qu / 32767.0 * su + ou), round(qv / 32767.0 * sv + ov)
            require(u in (0, 1) and v in (0, 1), f"{spare}: overlay quad UVs are not a unit square")
            struct.pack_into("<3f", edited, at,
                             side * (HALF_WIDTH_YD - SHIELD_FROM_SIDELINE_YD) * yard + turn * (v - 0.5) * across, y,
                             side * SHIELD_FROM_MID_YD * yard - turn * (u - 0.5) * along)
            ranges.append((at, 12))
    require(seen == {1.0, -1.0}, f"{spare}: quads are not one per side")
    ranges += sbf.rename(edited, rec, [spare], {spare: FIELD_SHIELD})
    return dict(material=spare, along_yd=round(SHIELD_ACROSS_YD * width / height, 2), across_yd=SHIELD_ACROSS_YD)


#: The yard number picture holds a left half 0, and the mesh mirrors it. Two homes paint a 0 whose halves differ (Houston's
#: cut corners, Tennessee's spur), so their picture has the whole 0 in the clear space of the same cell, and the 0's three
#: vertex columns read it left to right. Raw u values of the mesh: (left and right edge, middle) and (left, middle, right).
HALF_ZERO_U, WHOLE_ZERO_U = (-0.872, -0.592), (-0.95, -0.67, -0.39)
ZERO_ROW_V = (-0.08, -0.916)


def has_whole_zero(atlas: np.ndarray, prefix: str) -> bool:
    """True when ``atlas`` is this home's own number picture and that picture is listed with a whole 0.

    The paint alone cannot tell: many half 0 pictures, the retail ones too, run on past the half's cut edge.
    """
    from . import nfl2k5_modern_venues_2026 as mv
    require(atlas.shape == (256, 256, 4), "the yard number picture is not 256 x 256")
    own = mv.whole_zero_numbers(prefix)
    return own is not None and float(np.abs(atlas[..., 3].astype(float) - own[..., 3]).mean()) < 8.0


def place_whole_zero(edited: bytearray, rec: dict, decoded: bytes) -> list:
    """Point every yard number 0 at the whole 0 of its picture. Only the u of existing vertices is written."""
    from . import nfl2k5_scne_builder as sb
    from . import nfl2k5_super_bowl_fields as sbf
    shape = next(x for x in rec["shapes"] if x["name"] == sbf.OVERLAY_SHAPE)
    st0, st1 = sbf._stream(shape, 0), sbf._stream(shape, 1)
    used = set()
    for sm in rec["submeshes"]:
        if sm["shape_index"] == shape["index"] and sm["material_name"] == "numbers":
            start = sm["command_offset"]
            for _mode, idx in sb.decode_words(bytes(decoded[start:start + 4 * sm["primary_command_word_count"]])):
                used |= set(idx)
    outer, middle = [], []
    for i in sorted(used):
        at = st1["offset"] + st1["stride"] * i + 4
        u, v = (q / 32767.0 for q in struct.unpack_from("<2h", decoded, at))
        if min(abs(v - w) for w in ZERO_ROW_V) > 0.01 or min(abs(u - w) for w in HALF_ZERO_U) > 0.01:
            continue
        x, _y, z = struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i)
        (outer if abs(u - HALF_ZERO_U[0]) < 0.01 else middle).append((at, x, z))
    require(len(outer) == 2 * len(middle) == 72, f"yard numbers: expected 18 zeros, found {len(outer)}/{len(middle)} vertices")
    ranges = []
    for at, x, z in outer + middle:
        if (at, x, z) in middle:
            u = WHOLE_ZERO_U[1]
        else:
            near = min(middle, key=lambda m: abs(m[1] - x) + abs(m[2] - z))
            # read from the near sideline: left is +z on the +x side and -z on the -x side
            u = WHOLE_ZERO_U[0] if (z > near[2]) == (x > 0) else WHOLE_ZERO_U[2]
        struct.pack_into("<h", edited, at, round(u * 32767))
        ranges.append((at, 2))
    return ranges


#: along x across in yards and the centre's distance from the middle line. The logos are the league's own files; no 2026
#: playoff field was measured, so the size is a judgement: clear of the numbers and of the 25 yard shield, on the retail
#: yard line (the 30s, or the 50 at the homes that had it there; five homes have it along one sideline only).
PLAYOFF_BOX_YD, PLAYOFF_FROM_MIDDLE_YD, TITLE_BOX_YD = (6.4, 4.44), 21.6, (8.0, 4.82)


def place_postseason(edited: bytearray, rec: dict, decoded: bytes, prefix: str) -> list:
    """Give the playoffs mark and the home's own title game mark the shape of the official logos. The playoffs picture was cut
    in two rows for a long strip (which split the word); each side's two quads now carry the left and right half of one
    whole logo. Positions and UVs of existing vertices only."""
    from . import nfl2k5_midfield_centre as centre
    from . import nfl2k5_scne_builder as sb
    from . import nfl2k5_super_bowl_fields as sbf
    shape = next(x for x in rec["shapes"] if x["name"] == sbf.OVERLAY_SHAPE)
    st0, st1 = sbf._stream(shape, 0), sbf._stream(shape, 1)
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
    scale = sbf.TEXTURE / (sbf.TEXTURE - 2 * sbf.MARGIN) * sbf.YARD_M * 100.0
    yard, turn = sbf.YARD_M * 100.0, float(-centre.MIDFIELD_TOP)
    ranges = []

    def vertex(i):
        p = struct.unpack_from("<3f", decoded, st0["offset"] + st0["stride"] * i)
        qu, qv = struct.unpack_from("<2h", decoded, st1["offset"] + st1["stride"] * i + 4)
        return p, qu / 32767.0 * su + ou, qv / 32767.0 * sv + ov

    def write(i, cx, cz, u, v, box, uv=False):
        at = st0["offset"] + st0["stride"] * i
        y = struct.unpack_from("<f", decoded, at + 4)[0]
        struct.pack_into("<3f", edited, at, cx + turn * (v - 0.5) * box[1] * scale, y, cz - turn * (u - 0.5) * box[0] * scale)
        ranges.append((at, 12))
        if uv:
            at = st1["offset"] + st1["stride"] * i + 4
            quantized = [max(-32767, min(32767, round((x - o) / k * 32767.0))) for x, o, k in ((u, ou, su), (v, ov, sv))]
            struct.pack_into("<2h", edited, at, *quantized)
            ranges.append((at, 4))

    # a created team can play in either conference, so its stadium needs both title marks
    own = ("AFC_shield", "NFC_shield") if prefix in CREATED_VENUES else ("NFC_shield",) if prefix in NFC_VENUES else ("AFC_shield",)
    for quad in (q for m in own for q in sbf._quads(rec, decoded, shape, m)):
        z = sum(vertex(i)[0][2] for i in quad) / 4
        for i in quad:
            _p, u, v = vertex(i)
            write(i, 0.0, z, round(u), round(v), TITLE_BOX_YD)
    idx = set()
    for sm in rec["submeshes"]:
        if sm["shape_index"] == shape["index"] and sm["material_name"] == "playoff_logo":
            words = bytes(decoded[sm["command_offset"]:sm["command_offset"] + 4 * sm["primary_command_word_count"]])
            for _mode, ix in sb.decode_words(words):
                idx.update(ix)
    idx = sorted(idx)
    if not idx and prefix in CREATED_VENUES:
        return ranges                       # s31, s39 and s48 have no playoffs mark
    require(len(idx) in (8, 16), f"playoff_logo: expected two or four quads, found {len(idx)} vertices")
    for quad in (idx[k:k + 4] for k in range(0, len(idx), 4)):
        points = [vertex(i) for i in quad]
        if max(v for _p, _u, v in points) - min(v for _p, _u, v in points) > 0.75:
            continue                        # holds its half of the whole logo already (a disc that is built again)
        side = 1.0 if sum(p[0] for p, _u, _v in points) > 0 else -1.0
        along = sum(p[2] for p, _u, _v in points) / 4
        mark_z = 0.0 if abs(along) < 10 * yard else math.copysign(20.0, along) * yard
        right = min(v for _p, _u, v in points) > 0.25     # the picture's lower row was the word's second half
        middle = sum(v for _p, _u, v in points) / 4
        for i, (_p, u, v) in zip(quad, points):
            write(i, side * PLAYOFF_FROM_MIDDLE_YD * yard, mark_z, (round(u) + right) / 2.0,
                  1.0 if v > middle else 0.0, PLAYOFF_BOX_YD, uv=True)
    return ranges


def restore_conference_name(edited: bytearray, rec: dict, prefix: str) -> list:
    """Give the 25 yard shield its conference name back in a decoded copy (a Super Bowl host paints its own marks), in the
    bytes and in ``rec``; returns the changed byte ranges."""
    if all(m["name"] != FIELD_SHIELD for m in rec["materials"]):
        return []
    from . import nfl2k5_super_bowl_fields as sbf
    spare = spare_shield(prefix)
    ranges = sbf.rename(edited, rec, [FIELD_SHIELD], {FIELD_SHIELD: spare})
    for m in rec["materials"]:
        if m["name"] == FIELD_SHIELD:
            m["name"] = spare
    for sm in rec["submeshes"]:
        if sm.get("material_name") == FIELD_SHIELD:
            sm["material_name"] = spare
    for t in rec["embedded_textures"]:
        t["mapped_material_names"] = [spare if n == FIELD_SHIELD else n for n in t.get("mapped_material_names") or ()]
    return ranges


class PlayoffFieldArtError(ValueError):
    pass


#: The 2004 bench mat: a brown cloth on both sidelines between the 31 yard lines, the same in every home. In the 2026 home games
#: 26 homes show plain turf there and six lay a mat (grey; Pittsburgh's grey-green); those six take its colour, measured beside
#: the grass and balanced on the white things of the same frame. This ground is drawn as 1.0812 x texture - 20.69 (no detail layer), so these are texture colours.
BENCH_MAT = "nozwrite_tarpflat"
BENCH_MATS_2026 = {"s00": (167, 164, 160), "s05": (157, 154, 148), "s08": (169, 163, 155), "s10": (129, 126, 123),
                    "s22": (103, 119, 108), "s29": (121, 126, 123)}
#: The restricted line round the bench ground has no picture, only a material colour (D3DCOLOR at +0x18), an olive (108, 121, 51)
#: that comes out darker than the grass. It is yellow in the 2026 home games of all 32 clubs; this is their median.
YELLOW_LINE, YELLOW_2026 = "yellow_line", (190, 166, 71)


def paint_bench_ground(edited: bytearray, rec: dict, prefix: str) -> dict | None:
    """Clear the brown bench mat, so the club's own turf shows, or give it the club's colour. Only its palette changes; the
    material tests and blends alpha, so a clear palette draws nothing. Points and pixels stay as they are.
    The line round it becomes yellow."""
    row = mm.texture_rows(rec).get(BENCH_MAT)
    if row is None:
        return None
    at = int(rec["system_bytes"]) + int(row["palette_offset"])
    palette = np.frombuffer(bytes(edited[at:at + 1024]), np.uint8).reshape(256, 4).copy()       # B, G, R, A
    colour = BENCH_MATS_2026.get(prefix)
    if colour is None:
        palette[:] = 0
    else:
        start = int(rec["system_bytes"]) + int(row["pixel_offset"])
        used = np.bincount(np.frombuffer(bytes(edited[start:start + int(row["width"]) * int(row["height"])]), np.uint8), minlength=256)
        mean = (palette[:, 2::-1] * used[:, None]).sum(0) / used.sum()
        palette[:, 2::-1] = np.clip(np.rint(palette[:, 2::-1] - mean + np.array(colour)), 0, 255)
        palette[:, 3] = 255
    edited[at:at + 1024] = palette.tobytes()
    line = next((m for m in rec["materials"] if m["name"] == YELLOW_LINE), None)
    if line is not None:
        struct.pack_into("<I", edited, int(line["record_offset"]) + 0x18, 0xFF000000 | int.from_bytes(bytes(YELLOW_2026), "big"))
    return dict(ground="turf" if colour is None else "mat", colour=colour, yellow_line=line is not None)


def require(ok: object, message: str) -> None:
    if not ok:
        raise PlayoffFieldArtError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def art_rgba(material: str) -> np.ndarray:
    require(material in MATERIALS, f"unknown playoff field material {material!r}")
    path = DATA_DIR / f"{material}.png"
    require(path.is_file(), f"missing playoff field art: {path.name}")
    with Image.open(path) as im:
        arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
    require(arr.shape == (128, 128, 4), f"{path.name}: expected 128x128 RGBA, got {arr.shape}")
    return arr


def _all_art() -> dict[str, np.ndarray]:
    return {m: art_rgba(m) for m in MATERIALS}


def bundle_status(data: bytes) -> str:
    """Return 'applied' when all three playoff textures match modern art, else 'retail'."""
    scenes = mm.bundle_scenes(data)
    if "field" not in scenes:
        return "foreign"
    rec, decoded = mm._scene(data, scenes["field"])
    rows = mm.texture_rows(rec)
    art = _all_art()
    matched = 0
    present = 0
    for mat in MATERIALS:
        if mat not in rows:
            continue
        present += 1
        cur, _ = mm.read_p8(decoded, int(rec["system_bytes"]), rows[mat])
        # Modern playoff_logo is navy-dominant (B > R + 20); retail is maroon-dominant (R > B + 20).
        # Compare mean RGB correlation against modern authored art.
        a = cur.astype(np.float64)
        b = art[mat].astype(np.float64)
        mask = (a[..., 3] > 128) | (b[..., 3] > 128)
        if mask.any() and float(np.abs(a[mask, :3] - b[mask, :3]).mean()) < 18.0:
            matched += 1
    if present == 0:
        return "foreign"
    return "applied" if matched == present else "retail"


def _try_greedy_fit(span: bytes, decoded: bytes) -> tuple[bytes, dict] | None:
    """Fast greedy VC-LZ refit with full trailing fill + native in-place decode verification."""
    import sys
    tx, _inv, _rec, HEADER, _stw = mm._tools()
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import nfl_vc_lz_fill as fill  # noqa: E402
    fields = HEADER.unpack_from(span)
    stored, scratch = fields[1], fields[5]
    prefix = span[HEADER.size:HEADER.size + 9]
    declared, tag = struct.unpack_from("<II", prefix)
    bits = prefix[8]
    if declared != len(decoded):
        return None
    try:
        encoded = tx.compress_vc_lz(
            decoded, stream_tag=tag, offset_bits=bits, max_encoded_size=stored, verify_roundtrip=False
        )[0]
    except tx.TxtrError:
        return None
    if len(encoded) > stored:
        return None
    filled = fill.fill_stream(encoded, decoded, stored, slack=0)[0] if len(encoded) < stored else encoded
    padding = stored - len(filled)
    alias = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
    if padding <= scratch and alias <= scratch:
        rebuilt = span[:HEADER.size] + filled + bytes(padding)
        try:
            tx.check_vc_lz_native(rebuilt[HEADER.size:], stored, scratch, bytes(decoded))
        except tx.TxtrError:
            return None
        back, info = tx.decompress_vc_lz(rebuilt[HEADER.size:], len(decoded))
        if back == decoded and info.consumed_bytes == len(filled):
            return rebuilt, dict(encoder="greedy", fill="trailing-full", padding_bytes=padding,
                                 alias_scratch=alias, scratch_bytes=scratch)
    return None



FAR_STRENGTH = 1.0
FIRST_FAR_LEVEL = 2


def far_pictures(big, dims):
    """The smaller stored pictures of one painted texture, which the game shows from the kickoff camera.

    Plain halving mixes letters, outlines and bare grass, so end zone words looked paler in the game than on TV from the
    same distance. Each small picture is the plain average moved away from its own surroundings, and held between the
    lowest and highest paint that stands in the same spot of the full picture, so no new colour and no halo can appear.
    ``big`` is (height, width, 4) uint8; the first returned picture is ``big`` unchanged.
    """
    import numpy as np
    alpha = big[..., 3:].astype(np.float64)
    full = np.concatenate([big[..., :3] * (alpha / 255.0), alpha], axis=-1)
    height, width = big.shape[:2]
    out, plain = [np.ascontiguousarray(big, dtype=np.uint8)], full
    for w, h in dims[1:]:
        fy, fx = plain.shape[0] // h, plain.shape[1] // w
        plain = plain.reshape(h, fy, w, fx, 4).mean(axis=(1, 3))
        cells = full.reshape(h, height // h, w, width // w, 4)
        low, high = cells.min(axis=(1, 3)), cells.max(axis=(1, 3))
        soft = np.pad(plain, ((1, 1), (1, 1), (0, 0)), mode="edge")
        soft = (soft[:-2] + 2.0 * soft[1:-1] + soft[2:]) / 4.0
        soft = (soft[:, :-2] + 2.0 * soft[:, 1:-1] + soft[:, 2:]) / 4.0
        sharp = np.clip(plain + FAR_STRENGTH * 1.25 * (plain - soft), low, high)
        a = sharp[..., 3:]
        painted = cells[..., 3:] > 0
        straight = cells[..., :3] * 255.0 / np.maximum(cells[..., 3:], 1.0)
        least = np.where(painted, straight, 255.0).min(axis=(1, 3))
        most = np.where(painted, straight, 0.0).max(axis=(1, 3))
        rgb = np.where(a >= 1.0, np.clip(sharp[..., :3] * 255.0 / np.maximum(a, 1.0), np.minimum(least, most), most), 0.0)
        a = np.where(a >= 1.0, a, 0.0)
        out.append(np.clip(np.rint(np.concatenate([rgb, a], axis=-1)), 0, 255).astype(np.uint8))
    return out


def strengthen_far_pictures(decoded, rec, first=FIRST_FAR_LEVEL):
    """Redraw only the smaller pictures of the end zones and the midfield logo, with :func:`far_pictures`, in the palette
    each one already has. The full picture, the ones above level ``first`` and the palette keep every byte (the kickoff
    camera shows levels 2 and 3, and level 1 alone would cost most of the room). Returns the names of the textures."""
    import numpy as np
    _tx, _inv, _record, _header, stw = mm._tools()
    system, done = int(rec["system_bytes"]), []
    seen = set()
    for name, row in mm.texture_rows(rec).items():
        if not (name.startswith("endzone_") or name == "center_logo") or int(row["pixel_offset"]) in seen:
            continue
        seen.add(int(row["pixel_offset"]))
        big, raw = mm.read_p8(decoded, system, row)
        dims = stw._mip_dimensions(int(row["width"]), int(row["height"]), int(row["mip_levels"]))
        palette = np.frombuffer(raw, dtype=np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]].astype(np.float64)
        weigh = lambda c: np.concatenate([c[..., :3] * (c[..., 3:] / 255.0), c[..., 3:]], axis=-1)
        shades = weigh(palette)
        at = system + int(row["pixel_offset"]) + dims[0][0] * dims[0][1]
        for level, ((w, h), picture) in enumerate(zip(dims[1:], far_pictures(big, dims)[1:]), 1):
            if level < first:
                at += w * h
                continue
            wanted, back = np.unique(picture.reshape(-1, 4), axis=0, return_inverse=True)
            near = ((shades ** 2).sum(-1) - 2.0 * weigh(wanted.astype(np.float64)) @ shades.T).argmin(-1).astype(np.uint8)
            linear = near[np.asarray(back).reshape(-1)].tobytes()
            decoded[at:at + w * h] = stw.swizzle_2d(linear, w, h, 1)
            at += w * h
        done.append(name)
    return done


def apply_bundle(data: bytes, *, art: dict[str, np.ndarray] | None = None, prefix: str | None = None) -> tuple[bytes, dict]:
    """Paint modern playoff_logo, AFC_shield, and NFC_shield into one stadium bundle's field scene in place. With a home
    ``prefix`` the conference shield that home can never show becomes the NFL shield on both 25 yard lines (not at the homes
    that paint it in the end zone), the program's coloured yard lines of 2004 go, and the homes that paint them in 2026 get
    theirs. A stadium of ``CREATED_VENUES`` takes only the three pictures, at the size of the official marks."""
    scenes = mm.bundle_scenes(data)
    require("field" in scenes, "stadium bundle has no field scene")
    chunk = scenes["field"]
    rec, decoded = mm._scene(data, chunk)
    rows = mm.texture_rows(rec)
    art = _all_art() if art is None else art
    present = [m for m in MATERIALS if m in rows]
    require(bool(present), "field scene has none of playoff_logo, AFC_shield, NFC_shield")
    span = mm.scene_span(data, chunk)
    system = int(rec["system_bytes"])
    shields = bench = None
    old_lines, far = 0, []
    if prefix in CREATED_VENUES:
        moved = bytearray(decoded)
        place_postseason(moved, rec, bytes(decoded), prefix)
        decoded, prefix = bytes(moved), None
    if prefix is not None:
        from . import nfl2k5_field_line_stripes as line_stripes
        moved = bytearray(decoded)
        bench = paint_bench_ground(moved, rec, prefix)
        old_lines = line_stripes.clear_2004_lines(moved)
        far = strengthen_far_pictures(moved, rec)
        decoded = bytes(moved)
    if prefix is not None and {"AFC_shield", "NFC_shield"} <= set(rows):
        from . import nfl2k5_super_bowl_fields as sbf
        moved = bytearray(decoded)
        if prefix not in SHIELD_IN_END_ZONE:
            shields = paint_field_shields(moved, rec, bytes(decoded), prefix)
        if "playoff_logo" in rows:
            place_postseason(moved, rec, bytes(decoded), prefix)
        if "numbers" in rows and has_whole_zero(mm.read_p8(decoded, system, rows["numbers"])[0], prefix):
            place_whole_zero(moved, rec, bytes(decoded))
        decoded = bytes(moved)
        if shields is not None:
            art = dict(art, **{spare_shield(prefix): sbf.texture(shield_mark())})
    # Try fast greedy recompression across palette caps first; fall back to mm.fit_span (optimal) only if needed.
    new_span = None
    fit: dict = {}
    palettes: dict = {}
    used_cap = PALETTE_CAPS[-1]
    for cap in PALETTE_CAPS:
        edited = bytearray(decoded)
        palettes = {}
        for mat in present:
            palettes[mat] = mm.write_p8(edited, system, rows[mat], art[mat], maximum=cap)
        res = _try_greedy_fit(span, bytes(edited))
        if res is not None:
            new_span, fit = res
            used_cap = cap
            break
    if new_span is None:
        edited = bytearray(decoded)
        palettes = {}
        for mat in present:
            palettes[mat] = mm.write_p8(edited, system, rows[mat], art[mat], maximum=PALETTE_CAPS[-1])
        new_span, fit = mm.fit_span(span, bytes(edited))
        used_cap = PALETTE_CAPS[-1]
    out = bytearray(data)
    out[chunk.offset:chunk.end_offset] = new_span
    result = bytes(out)
    stripes = None
    if prefix is not None:
        result, stripes = line_stripes.apply_bundle(result, prefix)
    require(len(result) == len(data), "playoff field art changed bundle size")
    return result, dict(
        materials=present,
        field_shields=shields,
        line_stripes=stripes,
        lines_2004_removed=old_lines,
        far_pictures=far,
        bench_ground=bench,
        palette_cap=used_cap,
        palettes=palettes,
        encoder=fit.get("encoder"),
        padding_bytes=fit.get("padding_bytes", 0),
        before_sha256=sha(data),
        after_sha256=sha(result),
    )


_WORKER_ART: dict = {}


def _use_art(art: dict[str, np.ndarray]) -> None:
    _WORKER_ART.clear()
    _WORKER_ART.update(art)


def _paint_bundle(job: tuple[str, bytes]) -> tuple[str, bytes | None, dict]:
    """Worker: (name, the painted bundle or None when nothing changed, receipt) of one stadium bundle."""
    name, raw = job
    after, rec = apply_bundle(raw, art=dict(_WORKER_ART), prefix=name[:3])
    return name, None if after == raw else after, rec


def apply_image(
    target: Path,
    *,
    venues: tuple[str, ...] = VENUES + CREATED_VENUES,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Apply modern playoff field art across all 32 home venues and the created teams' stadiums on an extracted folder or XISO disc image."""
    target = Path(target)
    art = _all_art()
    names = tuple(f"{v}{t}{w}.iff" for v in venues for t in "dan" for w in "drs")
    updated = 0
    cleared: dict[str, int] = {}
    total = len(names)
    from . import nfl2k5_late_steps as late
    with mm._outer_image()(target, writable=True) as archive:
        entries = {e.name_id: e for e in archive.entries}
        found = [name for name in names if mm.name_id(name) in entries]
        skipped = len(names) - len(found)

        def jobs():
            for name in found:
                entry = entries[mm.name_id(name)]
                yield name, archive.read(entry.virtual_offset, entry.size)

        # Every bundle is painted from its own bytes alone, so the helpers only change the time, never a byte.
        results = late.stream_map(_paint_bundle, jobs(), late.worker_count(len(found), per_worker_mb=700),
                                  initializer=_use_art, initargs=(art,))
        for idx, name in enumerate(names, 1):
            if progress is not None and (idx == 1 or idx % 18 == 0 or idx == total):
                progress(f"Modern playoff field logos ({idx}/{total}): {name}", idx, total)
            entry = entries.get(mm.name_id(name))
            if entry is None:
                continue
            painted, after, rec = next(results)
            require(painted == name, "playoff field art came back in the wrong order")
            if rec["lines_2004_removed"]:
                cleared[name[:3]] = cleared.get(name[:3], 0) + 1
            if after is not None:
                archive.write(entry.virtual_offset, after)
                updated += 1
    from .nfl2k5_field_line_stripes import HOMES_WITH_2004_LINES
    homes = [HOMES_WITH_2004_LINES.get(v, v) for v in sorted(cleared)]
    if progress is not None and homes:
        progress("Coloured yard lines of 2004 removed: " + ", ".join(homes), total, total)
    return dict(schema=SCHEMA, status="applied", venues=len(venues), updated=updated, skipped=skipped,
                materials=list(MATERIALS), lines_2004_removed=dict(homes=homes, files=sum(cleared.values())))
