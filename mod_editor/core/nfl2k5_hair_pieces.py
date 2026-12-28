"""b81: hair pieces and headbands of the players as player pieces (``nfl2k5_player_parts``, owner "hair").

A style has up to three meshes: one for the distance model (lo_body) and two for close-ups (hi_body): what falls out of
the helmet, and the full hair for the bare head. The code cave of ``nfl2k5_hair_styles`` picks one. Meshes and strand
textures are our own work, made by ``tools/nfl2k5_hair_pieces_generate.py``; the headbands carry the clubs' logos.
The textures are pictures beside the document (``art/piece_*.png``): 256 colours with alpha, a pixel's palette entry is
the texture's index, the mip levels stand one under the other.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from functools import lru_cache
from typing import Any

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_player_parts as parts

SCHEMA = "nfl2k5_hair_pieces/v1"
OWNER = hair.PIECES_OWNER            # the executable owner whose cave draws the pieces: its own place in LATE_OWNERS
DATA_PATH = hair.DATA_DIR / "pieces.json"
ART_DIR = hair.DATA_DIR / "art"
KEY_OF = {"far": parts.LO_BODY, "near": parts.HI_BODY}
#: material word +0x70: alpha test on, blending on, the reference (byte 1) raised from the retail 2 of 255, so the
#: see-through edge of a strand no longer writes depth and leaves no halo or light dots (seen in the game 12/22); the test stays "greater or equal"
STATE_AT = 0x70
ALPHA_REFERENCE = 0xA0
STATE_WORD = 0x02060003 | ALPHA_REFERENCE << 8
#: hi_body has no hair material to copy: the neck roll's record with the words of lo_body's HAIR_dreads (one texture,
#: lit, blended); both scenes have the same three vertex streams
LIKE = {"far": "HAIR_dreads", "near": "NECKROLL1"}
HAIR_WORDS = {0x08: 0x80000000, 0x20: 0x3F800000, 0x24: 0x3F800000, 0x40: 0x02042000, 0x44: 0x02062000,
              0x48: 0x02062000, 0x4C: 0x02062000, 0x50: 0x111, 0x54: 0x111, 0x58: 0x111, 0x5C: 0x111,
              0x60: 0x205F0008, 0x64: 0xFFFF0003, 0x68: 0x1E000200, 0x6C: 0x1E001E00, 0x74: 0x03030302, 0x78: 0x8006}


@lru_cache(maxsize=1)
def document() -> dict[str, Any]:
    doc = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    hair.require(doc.get("schema") == SCHEMA, "the hair pieces have another schema")
    return doc


def available() -> bool:
    """True when the pieces' data file is there and readable. Without it no new hair is drawn: every style keeps the
    model of ``nfl2k5_hair_styles.PIECE_FALLBACK``, so nobody loses his hair."""
    try:
        doc = document()
        return (set(hair.FAR_PIECES + hair.NEAR_PIECES) <= set(doc["pieces"])
                and set(textures()) <= set(doc["textures"])
                and all((ART_DIR / doc["textures"][key]["picture"]).is_file() for key in textures()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def install_code(payload: bytes) -> tuple[bytes, dict[str, Any]]:
    """Switch the cave to the new models. Only for a build whose pieces really are in the player models."""
    result = hair.enable_pieces(payload)
    return result, {"owner": OWNER, "changed_bytes": sum(a != b for a, b in zip(payload, result)),
                    "styles": sorted(s.index for s in hair.PIECE_STYLES)}


def code_status(payload: bytes) -> str:
    """"applied" when the new models are switched on, "off" when the hair step is there without them."""
    try:
        return "applied" if hair.draws_pieces(payload) else "off" if hair.status(payload) == "applied" else "missing"
    except (ValueError, IndexError, KeyError, TypeError, struct.error):
        return "foreign"


def textures() -> tuple[str, ...]:
    """The pieces' textures, in the order they follow the older ones in outer 3."""
    return tuple(dict.fromkeys([s.texture for s in hair.PIECE_STYLES] + list(hair.BAND_TEXTURES)))


def resource_memory(doc: dict[str, Any] | None = None) -> int:
    """Bytes of the pieces' textures while they are loaded (header, all mip levels, palette)."""
    doc = document() if doc is None else doc
    return sum(128 + (sum(w * h for w, h in doc["textures"][k]["levels"]) + 127) // 128 * 128 + 1024 for k in textures())


def _blob(lines) -> bytes:
    return base64.b64decode("".join(lines), validate=True)


def split_strip(strip: tuple[int, ...], limit: int = 4094) -> tuple[tuple[int, ...], ...]:
    """The same triangles in strips of at most ``limit`` indices (one draw call takes no more). Each further strip
    repeats the last two indices and starts at an even one, so that every triangle keeps its side."""
    step = (limit - 2) & ~1
    return tuple(strip[at:at + step + 2] for at in range(0, max(len(strip) - 2, 1), step))


def pieces(doc: dict[str, Any] | None = None) -> dict[str, list[parts.Piece]]:
    """{scene key: [Piece]} in the order the cave's table counts on."""
    doc = document() if doc is None else doc
    out = {}
    for group, order in (("far", hair.FAR_PIECES), ("near", hair.NEAR_PIECES)):
        rows = []
        for name in order:
            item = doc["pieces"][name]
            raw = _blob(item["strip"])
            rows.append(parts.Piece(
                owner="hair", material=name, like=LIKE[group], records=_blob(item["records"]),
                strips=split_strip(struct.unpack(f"<{len(raw) // 2}H", raw)),
                palette=tuple((s, e, tuple(map(tuple, w))) for s, e, w in item["palette"]),
                words={**(HAIR_WORDS if group == "near" else {}), STATE_AT: STATE_WORD}))
        out[KEY_OF[group]] = rows
    return out


def picture_digest(indexes: bytes, palette: bytes) -> str:
    """SHA-256 of what the game gets from a picture: every level's palette entries, then the 256 RGBA colours."""
    return hashlib.sha256(indexes + palette).hexdigest()


def write_picture(path, levels, indexes: bytes, palette: bytes) -> None:
    """The mip levels one under the other as a palette PNG; the free area beside the small levels is entry 0."""
    from PIL import Image

    sheet, at, top = Image.new("P", (levels[0][0], sum(h for _w, h in levels))), 0, 0
    for w, h in levels:
        sheet.paste(Image.frombytes("P", (w, h), indexes[at:at + w * h]), (0, top))
        at, top = at + w * h, top + h
    hair.require(at == len(indexes) and len(palette) == 1024, f"{path}: the texture data has another size")
    sheet.putpalette(b"".join(palette[i:i + 3] for i in range(0, 1024, 4)))
    sheet.save(path, transparency=palette[3::4], optimize=True)


def read_picture(item: dict[str, Any], art_dir=None) -> tuple[list[tuple[int, int, bytes]], bytes]:
    """([(width, height, palette entries)] from the largest level down, 256 RGBA colours) of one texture's picture."""
    from PIL import Image

    name, sizes = item["picture"], [tuple(size) for size in item["levels"]]
    with Image.open((ART_DIR if art_dir is None else art_dir) / name) as image:
        hair.require(image.mode == "P" and image.size == (sizes[0][0], sum(h for _w, h in sizes)),
                     f"{name}: the picture has another form")
        colours, alpha = bytes(image.getpalette("RGB")), image.info.get("transparency", b"")
        sheet = image.copy()
    if isinstance(alpha, int):          # Pillow's short form: this one entry is clear, all others solid
        alpha = bytes(0 if i == alpha else 255 for i in range(256))
    alpha = bytes(alpha).ljust(256, b"\xff")
    hair.require(len(colours) == 768 and len(alpha) == 256, f"{name}: a palette has 256 colours")
    palette = b"".join(colours[3 * i:3 * i + 3] + alpha[i:i + 1] for i in range(256))
    levels, top = [], 0
    for w, h in sizes:
        levels.append((w, h, sheet.crop((0, top, w, top + h)).tobytes()))
        top += h
    hair.require(picture_digest(b"".join(data for _w, _h, data in levels), palette) == item["picture_sha256"],
                 f"{name}: the picture changed")
    return levels, palette


def compile_texture(name: str, template_span: bytes, levels, palette: bytes) -> bytes:
    """A raw P8 TXTR called ``name``. ``levels``: [(width, height, linear index bytes)] from the largest down;
    ``palette``: 256 RGBA colours. The header is retail ``dread``'s with its own size, mip count and offsets."""
    tx = hair._tool("nfl_txtr")
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(template_span), chunk)
    old = tx.parse_texture(decoded, chunk)
    hair.require(old.name == "dread" and old.format_name == "P8", "the dread texture changed")
    width, height = levels[0][:2]
    log = {1 << i: i for i in range(12)}
    for i, (w, h, data) in enumerate(levels):
        hair.require((w, h) == (width >> i, height >> i) and w >= 1 and h >= 1 and len(data) == w * h,
                     f"{name}: mip level {i} has the wrong size")
    pixels = b"".join(tx.swizzle_2d(data, w, h, 1) for w, h, data in levels)
    pixels += bytes(-len(pixels) % 128)
    system = bytearray(decoded[:128])
    raw_name = (name + "\0").encode("utf-16le")
    at = (32 + len(raw_name) + 3) & ~3
    hair.require(at + 24 <= 128, f"{name}: the name is too long for the texture header")
    head = bytes(decoded[old.descriptor_offset:old.descriptor_offset + 4])
    packed = old.packed_format & ~0x0FFF0000 | len(levels) << 16 | log[width] << 20 | log[height] << 24
    system[32:128] = bytes(96)
    system[32:32 + len(raw_name)] = raw_name
    system[at:at + 24] = head + struct.pack("<5I", 0, len(pixels), packed, 0, old.descriptor_flags)
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, at - 0x14 + 1)
    hair.require(len(palette) == 1024, f"{name}: a palette has 256 colours")
    bgra = b"".join(bytes((palette[i + 2], palette[i + 1], palette[i], palette[i + 3])) for i in range(0, 1024, 4))
    body = bytes(system) + pixels + bgra
    raw = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    check = tx.parse_chunks(raw)[0]
    out, _ = tx.decode_chunk(raw, check)
    info = tx.parse_texture(out, check)
    top = levels[0][2]
    hair.require(info.name == name and (info.width, info.height, info.mip_levels) == (width, height, len(levels))
                 and tx.texture_to_rgba(out, check, info) == b"".join(palette[4 * i:4 * i + 4] for i in top),
                 f"{name}: the texture does not read back")
    return raw


def resources(payload: bytes, doc: dict[str, Any] | None = None) -> list[bytes]:
    """The style textures for outer 3 ``payload``, one per piece style texture, in style order."""
    doc = document() if doc is None else doc
    template = hair._chunk_span(payload, hair._chunks(payload)[hair.DREAD_CHUNK])
    out = []
    for key in textures():
        levels, palette = read_picture(doc["textures"][key])
        out.append(compile_texture(hair.texture_name(key), template, levels, palette))
    return out
