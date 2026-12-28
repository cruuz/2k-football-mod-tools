"""The anchor's studio of the weekly SportsCenter as it looks on air today (beta 82, 12/24).

Scene ``bermanintro`` of the show (file 20, first chunk, stored raw).  Eleven of its pictures are replaced at their own size:
graphite for wood and steel, shelves lit red, dark screens, a glossy desk.  Two surfaces take their picture whole instead of a
corner of it: the wall screen (with its image in the floor) and the top of the desk.  The anchor, his hands and face, the desk,
the camera, the movements and the words are untouched, and so is every length.

The release holds only what was drawn for it: four whole pictures and the drawn parts of three more.  Everything that starts from
a picture of the game (seven of the studio's, the two men and the stand of a trophy) is computed here from the user's own disc, in
whole numbers, so that every system writes the same bytes.
"""
from __future__ import annotations

import dataclasses
import struct
import tempfile
from pathlib import Path

from PIL import Image

from . import nfl2k5_models as models, nfl2k5_presentation_scenes as scenes


class _LazyNumpy:
    # the Build panel imports this module for its caption and help text; both studios must open without numpy
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()

OUTER, SIZE = 20, 1046688
FOLDER = Path(__file__).resolve().parents[2] / "data/nfl2k5_sportscenter_studio"
PICTURES = {0: "back_wall", 1: "screen_ground", 10: "desk_top", 11: "small_screen"}                                      # drawn whole
DRAWN_PARTS = {3: "right_wall_shelves", 6: "left_wall_shelves", 9: "desk_screen"}                                        # drawn over the game's picture
RECOLOURED = {2: 62, 3: 62, 4: 62, 5: 62, 6: 62, 7: 42, 9: 62}                                                           # the game's picture: strength in percent
SCREEN = 0xFFB2B2B2                                          # the wall screen's light; it was 0x505050 over a blue picture
# SHA-256 of the scene: the original, the new one
PINS = ("bc7235d702d9154bf5b8135c4369ef8854c2853b87cc90f8db02d078bd4b4d50",
        "94a4f4b57a8155ccfe616ee7c0f818406b2c498aa1ca33c20a36fa4192c7af1b")


def graphite(rgba, strength):
    """Tan, wood and steel become graphite, blue and purple light becomes red, lamps stay white (one picture, height x width x 4)."""
    c = rgba.astype(np.int64)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    high, low = c[..., :3].max(-1), c[..., :3].min(-1)
    grey_of = np.array([round(65280 * min(1.0, k * strength / 2550000) ** 1.12) for k in range(25501)], np.int64)       # 256 = one step of a colour
    red_of = np.array([round(65280 * (k * .95 / 255) ** 1.25) for k in range(256)], np.int64)
    blue = np.clip((100 * b - np.maximum(92 * g, 80 * r)) * 20480 // 25500, 0, 4096)
    blue = blue * np.clip(22 * (high - low) * 4096 // (10 * np.maximum(high, 1)), 0, 4096) >> 12
    lamp = np.clip((100 * low - 18360) * 20480 // 25500, 0, 4096)
    grey, red = grey_of[30 * r + 59 * g + 11 * b], red_of[high]
    out = c.copy()
    for k, (part, share) in enumerate(((96, 100), (98, 10), (105, 10))):
        tone = (grey * part // 100 * (4096 - blue) + red * share // 100 * blue) >> 12
        out[..., k] = np.clip(((tone * (4096 - lamp) + 256 * c[..., k] * lamp >> 12) + 128) >> 8, 0, 255)
    return out


def _over(under, above):
    """One picture over another, both with straight strengths."""
    a, u = above.astype(np.int64), under.astype(np.int64)
    sa, su = a[..., 3:], u[..., 3:]
    whole = 255 * sa + su * (255 - sa)
    rgb = (a[..., :3] * sa * 255 + u[..., :3] * su * (255 - sa) + whole // 2) // np.maximum(whole, 1)
    return np.concatenate([rgb, (whole + 127) // 255], -1)


def _drawn(name):
    with Image.open(FOLDER / f"{name}.png") as picture:
        return np.asarray(picture.convert("L" if name.endswith("keep") else "RGBA"))


def pictures_of(resource):
    """index -> the studio's new picture, from the disc's own ones and the drawn parts."""
    new = {index: _drawn(f"{index:02d}_{name}").astype(np.int64) for index, name in PICTURES.items()}
    for index, strength in RECOLOURED.items():
        wide, high, rgba = scenes.texture_rgba(resource, index)
        old = np.frombuffer(rgba, np.uint8).reshape(high, wide, 4)
        new[index] = graphite(old, strength)
        if index in DRAWN_PARTS:
            new[index] = _over(new[index], _drawn(f"{index:02d}_{DRAWN_PARTS[index]}"))
        if index == 7:                                        # the red lines of the floor
            new[index][old[..., 0].astype(int) - old[..., 1] > 70] = 150, 16, 20, 255
    new[2][18:216, 24:240, :3] = 22, 23, 26                   # the wall screen's glass, seen at the rim only
    new[3][8:176, 186:192, :3] = new[3][8:176, 186:192, :3] * 2 // 5
    new[4][64:68, :, :3] = 196, 22, 28                        # a thin red light under the rail's mesh
    new[4][84:120, :, :3] = np.minimum(new[4][84:120, :, :3] * 23 // 20, 255)
    return new


def wall(x, y, _z):
    """The wall screen, 259 wide and 244 high; its image in the floor hangs below 0."""
    return (x + 513) / 259, 1 - abs(y) / 244


def desk_top(x, _y, z):
    return (x + 75) / 302, (z + 20) / 166


SURFACES = {"a_backdropreflect": ("monitorbg", wall), "d_monitorbackdrop": ("monitorbg", wall), "h_desk_platform": ("desktop", desk_top)}


def _corners(decoded, scene, shape, material):
    """The vertices a material of a shape draws."""
    import sys
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from nfl_scne_gltf import decode_batches
    drawn = {}
    for part in scene["submeshes"]:
        if part["shape_index"] == shape["index"]:
            name = scene["materials"][part["material_index"]]["name"]
            for _mode, indices in decode_batches(decoded, part["command_offset"], part["word_count"]):
                drawn.setdefault(name, set()).update(indices)
    mine = drawn.pop(material)
    if any(mine & other for other in drawn.values()):
        raise ValueError(f"{shape['name']}: {material} shares its corners")
    return sorted(mine), not drawn


def compile_studio(span):
    """The new scene, as long as the old one."""
    resource = scenes.open_resource(span, outer_index=OUTER, chunk_index=0)
    scene, decoded = resource.scene, bytearray(resource.decoded)
    for shape in scene["shapes"]:
        if shape["name"] not in SURFACES:
            continue
        material, picture = SURFACES[shape["name"]]
        lanes = models._shape_lanes(scene, shape, bytes(decoded))
        points = models.read_positions(bytes(decoded), shape, lanes)
        mine, alone = _corners(bytes(decoded), scene, shape, material)
        scale, offset = lanes.uv_scale, lanes.uv_offset
        if alone:                                             # its picture constant was a small corner: the whole picture
            scale = offset = (0.5, 0.5)
            struct.pack_into("<4f", decoded, lanes.record_offset + 0x30, *scale, *offset)
        start = models._stream_base(scene, shape, lanes.texcoord[0]) + lanes.texcoord[1]
        for corner in mine:
            u, v = (min(0.996, max(0.004, value)) for value in picture(*points[corner]))
            if not (models.uv_in_range(u, scale[0], offset[0]) and models.uv_in_range(v, scale[1], offset[1])):
                raise ValueError(f"{shape['name']}: the picture does not fit its coordinates")
            struct.pack_into("<2h", decoded, start + corner * lanes.texcoord[2], *models.uv_from_gltf(u, v, scale, offset))
    for material in scene["materials"]:
        if material["name"] == "monitorbg":
            struct.pack_into("<I", decoded, material["record_offset"] + 24, SCREEN)
    with tempfile.TemporaryDirectory(prefix="studio_") as folder:
        pictures = []
        for index, pixels in sorted(pictures_of(resource).items()):
            pictures.append((index, Path(folder) / f"{index:02d}.png"))
            Image.fromarray(pixels.astype(np.uint8), "RGBA").save(pictures[-1][1])
        result, _report = scenes.compile_resource(dataclasses.replace(resource, decoded=bytes(decoded)), pictures)
    if len(result) != len(span):
        raise ValueError("the studio changed its length")
    return result


# The opening before the studio (file 20, third chunk, compressed): the tower of discs, the SC ball and its rings.  The movements and shapes stay,
# only the colours of 2004 (orange walls, blue glass) become those of the show: dark steel, the red ball, silver rings.
OPENING_AT, OPENING_SIZE = 1134528, 205088
OPENING_PINS = ("bf18b09250cb4a2de98610115629e9791000b91059f709f87f805ea7344b9e14",
                "61e678ef7207eb71644edad8173275732db6368b005ba482a066d63a3a575711")
OPENING_COLOURS = {
    "rust2": 0x3A3D44, "rust3": 0x1D1F24, "b_sc_disc_tower_a1": 0xD0141C, "a_sc_disc_tower_a2": 0x5C0A10, "b_sc_disc_tower_b1": 0x5C0A10,
    "a_sc_logo_abbr1": 0x9AA0A8, "b_sc_logo_abbr1": 0x3A3D44, "a_sc_logo_disc1": 0x5C0A10, "b_sc_logo_disc1": 0xD0141C,
    "a_sc_logo_disc2": 0x5C0A10, "b_sc_logo_disc2": 0xD0141C}
RING = 0x8A919C
# What shines on the discs, the letters and the rings: two pictures of six sides each (64 x 64, 256 colours), blue all round in one,
# navy with orange in the other.  Only their palettes change: steel for the blues, the show's red for the orange, the white lights stay.
OPENING_LIGHTS = {4: ((0x24272D, 0x4A4F58, 0x8D949E), None), 5: ((0x24272D,) * 3, 0xA80C14)}


def light(entry, steel, red):
    """One palette entry (blue, green, red, alpha) of the reflections in the new colours."""
    b, g, r, alpha = entry
    parts = lambda c: (c & 255, c >> 8 & 255, c >> 16 & 255)
    if red is not None and r > b + 12:                                            # orange, or its edge towards the navy
        share = min(1.0, r / 122)
        return (*(round(v * share) for v in parts(red)), alpha)
    white = min(b, g, r) / 255                                                    # the blues have no red of their own
    tone = min(max((b - 255 * white) / max(1 - white, .01), 0), 255)              # 160, 208 and 255 stand for the sides
    dark, middle, bright = map(parts, steel)
    k, (low, high) = ((tone - 160) / 48, (dark, middle)) if tone < 208 else ((tone - 208) / 47, (middle, bright))
    k = min(max(k, 0), 1)
    return (*(round((x + (y - x) * k) * (1 - white) + 255 * white) for x, y in zip(low, high)), alpha)


def compile_opening(span):
    """The new opening, as long as the old one; every colour keeps its own strength."""
    resource = scenes.open_resource(span, outer_index=OUTER, chunk_index=2)
    decoded = bytearray(resource.decoded)
    for material in resource.scene["materials"]:
        colour = OPENING_COLOURS.get(material["name"], RING if material["name"].startswith("ring") else None)
        if colour is not None:
            at = material["record_offset"] + 24
            struct.pack_into("<I", decoded, at, struct.unpack_from("<I", decoded, at)[0] & 0xFF000000 | colour)
    for number, (steel, red) in OPENING_LIGHTS.items():
        at = resource.system_bytes + resource.scene["embedded_textures"][number]["palette_offset"]
        for entry in range(at, at + 1024, 4):
            if any(decoded[entry:entry + 4]):
                decoded[entry:entry + 4] = bytes(light(decoded[entry:entry + 4], steel, red))
    # Packed as the scenes with new pictures are (nfl2k5_presentation_scenes), to the length the old stream had.
    head, cap, stored = span[:scenes.HEADER.size], resource.consumed, resource.record.stored_size
    _size, tag = struct.unpack_from("<II", span, len(head))
    stream = scenes.compress_optimal(bytes(decoded), stream_tag=tag, offset_bits=span[len(head) + 8])
    if len(stream) > cap:
        raise ValueError("the opening does not fit its place")
    encoded, _expanded = scenes.fill_stream(stream, bytes(decoded), cap, slack=0)
    result = head + encoded + bytes(cap - len(encoded)) + resource.opaque_tail
    scenes.check_vc_lz_native(result[len(head):], stored, resource.scratch, bytes(decoded))
    if len(result) != len(span) or scenes.decode_resource(result, resource.record)[0] != bytes(decoded):
        raise ValueError("the opening does not read back")
    return result


# The rushing title's trophy (the show's pictures of trophies, the fifth) lies on its side in the game's own picture and lay so on the page of
# 2004.  The new one stands: the same two men, from the awards page's own scene (file 17), on the stand of the football trophy (the third of
# the same seven).  Both come from the user's disc; only the stand's upper face, where the football stood, is drawn.
TROPHY_OUTER, TROPHY_AT, TROPHY_SIZE, TROPHY_HEAD = 3115, 4 * 34048, 34048, 160
STAND_AT = 2 * TROPHY_SIZE
MEN_OUTER, MEN_AT, MEN_SIZE, MEN_PICTURE = 17, 0x5F20, 615488 - 0x5F20, 3
TROPHY_PINS = ("8e86222617d157cc90a31f4731d0aa7f99efa0d3afa54bfacafb1741564f18a6",
               "6f23d504e7991d57e544766662c8e92c02f282f01d42f356f37b6f7281b201c7")
STAND_PIN = "e93e4c18cc00e2aeeb9756db3be3b0bcec863e8cb57d2a89d2548e82a232a12a"
MEN_PIN = "e9d8030c77a0201c626b5e766ce64a497b86f4ec8bae92c3bf67ca0c00217ece"


def _smaller(rgba, wide, high):
    """Every new pixel is the exact mean of the area it covers."""
    p = rgba.astype(np.int64)
    p = np.concatenate([p[..., :3] * p[..., 3:], p[..., 3:]], -1)
    for axis, size in ((0, high), (1, wide)):
        old = p.shape[axis]
        shares = np.array([[max(0, min((n + 1) * old, (k + 1) * size) - max(n * old, k * size)) for k in range(old)] for n in range(size)], np.int64)
        p = np.moveaxis(np.tensordot(shares, p, (1, axis)), 0, axis)
    whole = rgba.shape[0] * rgba.shape[1]
    strength = p[..., 3:]
    return np.concatenate([(p[..., :3] + strength // 2) // np.maximum(strength, 1), (strength + whole // 2) // whole], -1)


def trophy_picture(stand, men):
    """The standing trophy, 256 x 128 x 4, from the football trophy's bytes and the awards scene."""
    from nfl_txtr import unswizzle_2d
    body = stand[TROPHY_HEAD:]
    index = np.frombuffer(unswizzle_2d(body[:32768], 128, 256, 1), np.uint8).reshape(256, 128)
    under = np.frombuffer(body[32768:33792], np.uint8).reshape(256, 4)[index][..., [2, 1, 0, 3]].astype(np.int64)
    under[..., 3] = under[..., 3] * _drawn("trophy1_stand_keep") // 255
    picture = _over(under, _drawn("trophy1_stand_top"))
    wide, high, rgba = scenes.texture_rgba(scenes.open_resource(men, outer_index=MEN_OUTER), MEN_PICTURE)
    figure = _smaller(np.frombuffer(rgba, np.uint8).reshape(high, wide, 4)[7:236], 90, 81)
    picture[61:142, 20:110] = _over(picture[61:142, 20:110], figure)
    picture[picture[..., 3] < 6] = 0
    return picture.astype(np.uint8)


def compile_trophy(span, stand, men):
    """The picture (128 x 256, 256 colours) in the place of the old one; its head and its length stay."""
    from nfl_txtr import swizzle_2d
    if "trophy1".encode("utf-16le") not in span[:TROPHY_HEAD] or "trophy4".encode("utf-16le") not in stand[:TROPHY_HEAD]:
        raise ValueError("these are not the show's trophies")
    level = scenes.stadium._generate_dynamic_mips(trophy_picture(stand, men).tobytes(), ((128, 256),))
    colours, (pixels,), _report = scenes.quantize_levels(level)
    palette = scenes.palette_bytes(colours)
    end = TROPHY_HEAD + 32768 + len(palette)
    return span[:TROPHY_HEAD] + swizzle_2d(pixels, 128, 256, 1) + palette + span[end:]
