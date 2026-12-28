"""Player equipment the game cannot draw by itself (beta 81): sleeves on one arm, sleeves that cover part of an arm, and
plain white gloves. It also makes the clear visor clear.

The game has one mesh for both bare arms (``SKIN_arm``) and one sleeve choice per player, so a sleeve is always on both
arms. This module adds four pieces to each body model: the upper and the lower half of the left and of the right arm.
They are cut from the arm mesh of the disc that is being built, so they bend with the arm and no game geometry is kept
here. A player with a sleeve of his own is drawn with the four pieces instead of the game's two bare arms: the covered
ones in cloth, the others in the skin the game had just given his arms. There is never cloth on top of skin, so nothing
shows through, and wrist bands, pads and gloves lie on a sleeve as they lie on the bare arm. They use the white and the team colour sleeve textures of the uniform that is on the field, and plain black,
gold and orange ones that this module brings (T.J. Watt's gold sleeve, the Bears' orange ones: no uniform has that colour).

A player's choice is in roster record byte +0x0E, which the game never reads:

* bits 0-1 left arm, bits 2-3 right arm: 0 = as the old "sleeves" field says, 1 = full, 2 = forearm, 3 = upper arm
* bits 4-6 colour (``COLOURS``)
* bit 7 white gloves: the gloves he wears (Type 1-4, Team 1-4) are drawn plain white. None of the eight pairs of the game
  is white all over; the texture is its own Type 1 without the black finger tips and the grey palm.

0 is the old look. When a piece or a texture is missing, nothing is shown.

The game draws a clear visor as a white film of 50 percent over the face. ``CLEAR_VISOR`` leaves 8 percent of it, so the
face keeps its contrast and a faint shine stays. The dark visor has its own colour in the same table and is unchanged.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Any, Sequence

from . import nfl2k5_hair_styles as hair
from . import nfl2k5_models as models
from . import nfl2k5_player_parts as parts

OWNER = "nfl2k5_equipment_pieces"
CODE_SIZE = 1152
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
#: most bytes the pieces and their textures take in a running game: the two body models, and the three copies the game
#: keeps of each (10 bytes per point, 128 per material; hair helper's measurement of 12/22)
PIECE_MEMORY, RESOURCE_MEMORY = 56 * 1024, 72 * 1024
GAME_COPIES = 3

RECORD_OFFSET = 0x0E
ARMS = ("As the Sleeves field", "Full sleeve", "Forearm sleeve", "Upper arm sleeve")
COLOURS = ("White with a white jersey, team colour with a coloured one", "White", "Black", "Team colour",
           "White with a white jersey, black with a coloured one",
           "White upper arm; forearm in team colour with a white jersey, bare with a coloured one",
           "Gold", "Orange")

ARM = "SKIN_arm"
UPPER_LEFT, LOWER_LEFT, UPPER_RIGHT, LOWER_RIGHT = NAMES = ("EQ_sleeve_ul", "EQ_sleeve_ll", "EQ_sleeve_ur", "EQ_sleeve_lr")
ELBOW = 46.5              # cm from the middle of the body, along the arm: where upper and lower arm meet

HOOK_VA, HOOK_RETAIL, RESUME_VA = 0x8F641, bytes.fromhex("8b4318c1e805"), 0x8F647
VISOR_COLOURS = 0x4EF3C8       # one colour (alpha, red, green, blue) for no visor, the clear and the dark one
CLEAR_VISOR_VA, CLEAR_VISOR_RETAIL, CLEAR_VISOR = VISOR_COLOURS + 4, 0x80FFFFFF, 0x14FFFFFF
SHOW_TEXTURE, SHOW_LIGHT = 0x8E3F0, 0x8E4B0
ARM_NUMBERS, MODEL_ROW = 0xB65344, 0x3E        # number of the bare arms' material in each model; bytes per model
BARE_LIGHT, OLD_SLEEVE_LIGHT = 0x4EF5B0, 0x4EF5C0      # how the game lights the arm: by skin colour, by its sleeves field
TEAM_TEXTURES, WHITE_COLUMN, CLOTH = 0xB65428, 0x23, 0x0B       # longsleeve01 (white), 02, 03 (team colour)
JERSEY_COLUMN = 7
WHITE_PLACES = 36         # of 64: in all 178 uniforms coloured jerseys have 0 to 21 bright places, white ones 57 to 64
BLACK_TEXTURE = "eq_sleeve_black"      # longsleeve02 is the team colour in most uniforms, not black
#: the plain cloths this module brings: name, and the colours of ground, knit and the smaller sizes
CLOTHS = ((BLACK_TEXTURE, ((22, 22, 24), (29, 29, 32), (24, 24, 26))),
          ("eq_sleeve_gold", ((254, 194, 28), (240, 180, 16), (250, 190, 24))),
          ("eq_sleeve_orng", ((236, 72, 12), (222, 62, 6), (232, 69, 10))))
FIND_RESOURCE, TXTR = 0x449E0, 0x52545854
NAMES_SIZE = 240
WHITE_GLOVES = 0x80        # of record byte +0x0E
GLOVE_TEXTURE = "eq_glove_white"
GLOVE_COLUMN, GLOVES = 0x1B, 8         # the eight glove textures of a uniform (table 0x4EF450) stand side by side


class EquipmentPiecesError(ValueError):
    """Unsupported, foreign or incomplete installation."""


def require(condition: Any, message: str) -> None:
    if not condition:
        raise EquipmentPiecesError(message)


def available() -> bool:
    """On since 12/22: seen in the game on Mahomes (one full sleeve, one to the elbow), Prescott and Dart."""
    return True


# ------------------------------------------------------------------------------------------------ meshes

def _runs(strip: Sequence[int], keep) -> list[int]:
    """One strip with only the triangles ``keep`` wants, none turned over."""
    out: list[int] = []
    run: list[int] = []

    def close() -> None:
        if len(run) < 3:
            return
        if out:
            out.extend((out[-1], run[0]))
            if len(out) % 2:
                out.append(run[0])
        out.extend(run)

    for k in range(len(strip) - 2):
        triangle = strip[k:k + 3]
        if len(set(triangle)) == 3 and keep(triangle):
            if not run:
                run = [triangle[0], *triangle] if k % 2 else list(triangle)
            else:
                run.append(triangle[2])
        elif run:
            close()
            run = []
    close()
    return out


def triangles(strip: Sequence[int]) -> set[tuple[int, int, int]]:
    """The drawn triangles, each starting at its lowest number, turning side kept."""
    out = set()
    for k in range(len(strip) - 2):
        a, b, c = strip[k:k + 3]
        if len({a, b, c}) == 3:
            t = (a, b, c) if k % 2 == 0 else (b, a, c)
            low = t.index(min(t))
            out.add(t[low:] + t[:low])
    return out


def _arm(key: str, decoded: bytes):
    """(layout, strip, positions) of the arm mesh."""
    lay = hair.layout(key, decoded)
    rows = [r for r in lay.submesh_rows if r["name"] == ARM]
    require(len(rows) == 1, f"{key}: the arm is not one mesh")
    batches = hair._tool("nfl_scne_gltf").decode_batches(decoded, rows[0]["command"], rows[0]["words"])
    require(len(batches) == 1 and batches[0][0] == 6, f"{key}: the arm is not one triangle strip")
    strip = list(batches[0][1])
    scale = struct.unpack_from("<f", decoded, lay.shape + 0x10)[0]
    offset = struct.unpack_from("<3f", decoded, lay.shape + 0x20)
    at, stride = lay.streams[0]
    require(stride == 10 and scale > 0, f"{key}: the arm's vertices have another form")
    position = {}
    for v in set(strip):
        q = struct.unpack_from("<3h", decoded, at + v * stride)
        position[v] = tuple(models.normshort(q[a]) * scale + offset[a] for a in range(3))
    return lay, strip, position


def sleeve_meshes(key: str, decoded: bytes) -> dict[str, tuple[bytes, tuple[int, ...]]]:
    """{piece name: (vertex records, strip)} cut from this model's own arms."""
    d = bytes(decoded)
    lay, strip, position = _arm(key, d)

    def wants(left: bool, upper: bool):
        def keep(t) -> bool:
            x = sum(position[v][0] for v in t) / 3
            return (x > 0) == left and (abs(x) < ELBOW) == upper
        return keep

    out = {}
    for name, left, upper in ((UPPER_LEFT, True, True), (LOWER_LEFT, True, False),
                              (UPPER_RIGHT, False, True), (LOWER_RIGHT, False, False)):
        cut = _runs(strip, wants(left, upper))
        require(len(cut) >= 3, f"{key}: no triangles for {name}")
        used = sorted(set(cut))
        number = {v: i for i, v in enumerate(used)}
        records = b"".join(d[o + v * s:o + (v + 1) * s] for v in used for o, s in lay.streams)
        out[name] = records, tuple(number[v] for v in cut)
    return out


def pieces_for(payload: bytes) -> dict[str, list[parts.Piece]]:
    """The pieces for outer 3. The close-up model draws an arm three times (cloth, then two light layers)."""
    out = {}
    for key in (parts.LO_BODY, parts.HI_BODY):
        decoded = parts.scene(payload, key)
        rows = []
        for name, (records, strip) in sleeve_meshes(key, decoded).items():
            light = key == parts.HI_BODY
            rows.append(parts.Piece(owner="equipment", material=name, like=ARM, records=records, strips=(strip,),
                                    link=name + "_1" if light else None))
            if light:
                rows.append(parts.Piece(owner="equipment", material=name + "_1", like=ARM + "#1", link=name + "_2"))
                rows.append(parts.Piece(owner="equipment", material=name + "_2", like=ARM + "#2"))
        out[key] = rows
    return out


def cloth_texture(texture: str, colours: Sequence[tuple[int, int, int]]) -> bytes:
    """A plain cloth, 64 x 64 with 256 colours and four sizes: a fine knit, no folds (the game lights the arm)."""
    size, levels = 64, 4
    shade = lambda x, y: 1 if (x + 2 * (y // 2)) % 4 == 0 else 0          # noqa: E731
    pixels = [bytes(shade(x, y) if level == 0 else 2 for y in range(size >> level) for x in range(size >> level))
              for level in range(levels)]
    return _texture(texture, size, size, pixels, colours)


# The plain white glove is drawn here, seam by seam (x, y of a 256 x 128 sheet; how much darker, half the width in quarters of a
# texel). The places follow from where the hand model takes its palm, back, thumb and fingers from the sheet.
GLOVE_SEAMS = (
    (24, 3, (116, 20), (146, 23), (208, 23)), (24, 2, (118, 33), (210, 33)),                         # wrist folds
    (24, 3, (124, 60), (214, 60)), (28, 2, (125, 64), (215, 64)),                                    # knuckles
    (26, 4, (154, 72), (155, 90)), (26, 4, (172, 75), (174, 94)), (26, 4, (193, 75), (199, 98)),     # between the fingers
    (12, 2, (134, 74), (135, 98)), (12, 2, (148, 74), (148, 98)), (12, 2, (159, 74), (160, 108)), (12, 2, (168, 74), (168, 108)),
    (12, 2, (179, 74), (180, 112)), (12, 2, (189, 74), (190, 112)), (12, 2, (199, 76), (206, 104)), (12, 2, (209, 76), (214, 104)),
    (16, 3, (46, 68), (44, 112)), (16, 3, (63, 71), (54, 88), (50, 112)), (16, 3, (65, 72), (68, 120)), (16, 3, (80, 74), (75, 120)),
    (16, 3, (83, 73), (90, 88), (89, 114)), (16, 3, (99, 73), (96, 114)), (16, 3, (102, 73), (107, 90), (107, 104)),   # palm
    (20, 2, (8, 60), (20, 55), (34, 53)), (16, 2, (38, 21), (34, 38), (26, 47)),                     # thumb
    (16, 2, (216, 28), (222, 44), (234, 49)), (20, 2, (227, 54), (244, 60)))
GLOVE_KNUCKLES = ((144, 55), (163, 55), (181, 55), (200, 54))


def _glove_shades() -> list[bytearray]:
    """256 x 128 shades of white, whole numbers only: the same on every computer."""
    rows = [bytearray(236 - (1 if (x + y) % 4 == 0 else 0) for x in range(256)) for y in range(128)]
    for kx, ky in GLOVE_KNUCKLES:
        for y in range(ky - 4, ky + 5):
            for x in range(kx - 6, kx + 7):
                rows[y][x] += max(0, 10 - ((x - kx) ** 2 * 4 + (y - ky) ** 2 * 9) // 14)
    for depth, half, *points in GLOVE_SEAMS:
        drawn: dict[tuple[int, int], int] = {}
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            dx, dy = x1 - x0, y1 - y0
            length = dx * dx + dy * dy
            for y in range(min(y0, y1) - 2, max(y0, y1) + 3):
                for x in range(min(x0, x1) - 2, max(x0, x1) + 3):
                    along = min(length, max(0, (x - x0) * dx + (y - y0) * dy))
                    ex, ey = (x - x0) * length - along * dx, (y - y0) * length - along * dy
                    quarters = math.isqrt(16 * (ex * ex + ey * ey) // (length * length))
                    dark = depth if quarters <= half - 2 else depth * max(0, half + 3 - quarters) // 5
                    drawn[x, y] = max(drawn.get((x, y), 0), dark)
        for (x, y), dark in drawn.items():
            rows[y][x] = max(150, rows[y][x] - dark)
    for y in range(1, 15):                                      # the cuff with its strap
        for x in range(20, 219):
            edge = y == 1 or x in (20, 218)
            strap = 98 <= x <= 176 and 3 <= y <= 12
            rows[y][x] = 172 if edge else (196 if x in (98, 176) or y in (3, 12) else 226) if strap else 216
    return rows


def glove_texture() -> bytes:
    """The white glove, 256 x 128 like the game's own, with four sizes. Drawn by this file: nothing comes from the game's gloves."""
    rows, pixels = _glove_shades(), []
    for level in range(4):
        pixels.append(b"".join(bytes(row) for row in rows))
        rows = [bytearray((rows[y][x] + rows[y][x + 1] + rows[y + 1][x] + rows[y + 1][x + 1] + 2) // 4
                          for x in range(0, len(rows[0]), 2)) for y in range(0, len(rows), 2)]
    return _texture(GLOVE_TEXTURE, 256, 128, pixels, [(max(0, v - 1), v, min(255, v + 2)) for v in range(256)])


def _texture(texture: str, width: int, height: int, pixels: Sequence[bytes], colours: Sequence[tuple[int, int, int]]) -> bytes:
    tx, levels = hair._tool("nfl_txtr"), len(pixels)
    video = b"".join(tx.swizzle_2d(p, width >> i, height >> i, 1) for i, p in enumerate(pixels))
    video = video.ljust((len(video) + 127) & ~127, b"\0")
    palette_at = len(video)
    video += b"".join(bytes((b, g, r, 255)) for r, g, b in colours).ljust(1024, b"\0")
    system = bytearray(128)
    system[0x0C:0x10] = b"TXTR"
    name = (texture + "\0").encode("utf-16le")
    system[32:32 + len(name)] = name
    descriptor = (32 + len(name) + 3) & ~3
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, descriptor - 0x14 + 1)
    # size, level count and P8 in the form the game's own uniform textures use
    word = 0x0B29 | levels << 16 | width.bit_length() - 1 << 20 | height.bit_length() - 1 << 24
    struct.pack_into("<5I", system, descriptor, 0, 0, palette_at, word, 0)
    body = bytes(system) + video
    span = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    chunk = tx.parse_chunks(span)[0]
    info = tx.parse_texture(tx.decode_chunk(span, chunk)[0], chunk)
    require((info.name, info.format_name, info.width, info.height, info.mip_levels) == (texture, "P8", width, height, levels),
            f"the texture {texture} does not read back")
    return span


def resources(payload: bytes) -> list[bytes]:
    return [*(cloth_texture(*cloth) for cloth in CLOTHS), glove_texture()]


# ------------------------------------------------------------------------------------------------ executable

def _emit_jersey(a) -> None:
    """A small routine: carry set = the jersey of this player's side ([ebp-0x14]: 0 home, 1 away) is white. Looks at 64 places of its clean texture
    (256 colours, as every uniform has); any other form counts as coloured. Changes ecx, edx and ebx; the caller holds
    ebx's value on the stack."""
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()          # noqa: E731
    a.label("jersey")
    a.b("50" "56" "57" "53")                                    # push eax, esi, edi, ebx
    a.b("8b45ec" "8d0440" "c1e007")                             # eax = side * 3 * 128 (a row is 96 textures)
    a.b("8b80" + word(TEAM_TEXTURES + 4 * JERSEY_COLUMN))
    a.b("85c0"); a.j8("74", "coloured")
    a.b("8b500c" "80fe0b"); a.j8("75", "coloured")              # edx = format; dh = 0x0B: 256 colours
    a.b("8b7004" "8b7808")                                      # esi = pixels, edi = colours
    a.b("89d0" "c1e814" "240f" "c1ea18" "80e20f" "00c2")        # dl = log2 of the width + log2 of the height
    a.b("88d1" "ba01000000" "d3e2")                             # edx = number of pixels
    a.b("c1ea06"); a.j8("74", "coloured")                       # edx = step, 64 places
    a.b("89d0" "d1e8" "01c6")                                   # start in the middle of the first step
    a.b("31c0" "b940000000")                                    # eax = white places, ecx = 64
    a.label("place")
    a.b("0fb61e" "8b1c9f" "81e380808000" "81fb80808000")        # all three colours at least half bright?
    a.j8("75", "dark"); a.b("40"); a.label("dark")
    a.b("01d6" "49"); a.j8("75", "place")
    a.b(f"83f8{WHITE_PLACES:02x}" "f5"); a.j8("eb", "told")     # cmp eax, limit; cmc
    a.label("coloured"); a.b("f8")
    a.label("told")
    a.b("5b" "5f" "5e" "58" "c3")


def code_for(code_va: int) -> bytes:
    """After the game's own sleeve: ebx = roster record, edi = the instance being built, esi and [ebp-0x14] = the
    side (0 home, 1 away), [ebp+0x10] = bit 28 of record +0x18, the skin variant (rows 2 and 3 repeat the uniforms), [ebp+8] = model row (0 = lo_body)."""
    from .nfl2k5_draft_ai import _Asm
    word = lambda v: struct.pack("<I", v & 0xFFFFFFFF).hex()          # noqa: E731
    names, blob = [], bytearray()
    for name in (*NAMES, *(cloth[0] for cloth in CLOTHS), GLOVE_TEXTURE):
        names.append(code_va + CODE_SIZE - NAMES_SIZE + len(blob))
        blob += (name + "\0").encode("utf-16le")
        blob += bytes(-len(blob) % 4)
    require(len(blob) <= NAMES_SIZE, "the equipment names are too long")
    a = _Asm(code_va)
    a.b("9c60fc")                                               # pushfd; pushad; cld
    a.b(f"f643{RECORD_OFFSET:02x}{WHITE_GLOVES:02x}"); a.j8("74", "sleeves")
    a.b("68" + word(names[7])); a.b("31c9" + "ba" + word(TXTR)); a.call(FIND_RESOURCE)
    a.b("85c0"); a.j8("74", "sleeves")                          # not there: his gloves stay as they are
    a.b("60")
    # ebx = the eight gloves of the uniform on the field; edx, ecx = the materials of this model
    a.b("8b5d10" "8d1c5e" "8d1c5b" "c1e307" "81c3" + word(TEAM_TEXTURES + 4 * GLOVE_COLUMN))
    a.b("8b4f1c" "8b5720"); a.b("85c9"); a.j8("74", "gloved")
    a.label("material"); a.b("8b7a30" "85ff"); a.j8("74", "next")      # edi = its texture
    a.b(f"be{word(GLOVES - 1)}")
    a.label("pair"); a.b("3b3cb3"); a.j8("74", "white_glove"); a.b("4e"); a.j8("79", "pair"); a.j8("eb", "next")
    a.label("white_glove"); a.b("894230")
    a.label("next"); a.b("83ea80" "49"); a.j8("75", "material")
    a.label("gloved"); a.b("61")
    a.label("sleeves")
    a.b(f"f643{RECORD_OFFSET:02x}0f"); a.j32("0f84", "done")    # no sleeve choice for either arm
    # the uniform's row of textures: eax = TEAM_TEXTURES + (([ebp+0x10] * 2 + esi) * 96) * 4
    a.b("8b4510" "8d0446" "8d0440" "c1e007" "05" + word(TEAM_TEXTURES))
    a.b("0fb64b" f"{RECORD_OFFSET:02x}" "c1e904" "83e107")      # ecx = colour
    a.b("83f905"); a.j8("74", "two")
    a.b("83f901"); a.j8("74", "white")
    a.b("83f902"); a.j8("74", "black")
    a.b("83f903"); a.j8("74", "team")
    a.b("83f906"); a.j8("74", "gold")
    a.b("83f907"); a.j8("74", "orange")
    a.b("51"); a.j32("e8", "jersey"); a.b("59")                 # carry: the jersey is white (eax kept)
    a.j8("72", "white")
    a.b("83f904"); a.j8("74", "black")
    a.label("team"); a.b("8b80" + word(4 * (WHITE_COLUMN + 2))); a.j8("eb", "picked")
    a.label("gold"); a.b("68" + word(names[5])); a.j8("eb", "find")
    a.label("orange"); a.b("68" + word(names[6])); a.j8("eb", "find")
    a.label("black"); a.b("68" + word(names[4]))
    a.label("find"); a.b("31c9" + "ba" + word(TXTR)); a.call(FIND_RESOURCE); a.j8("eb", "picked")
    a.label("white"); a.b("8b80" + word(4 * WHITE_COLUMN))
    a.label("picked"); a.b("89c2"); a.j8("eb", "both")          # one texture for the whole arm
    a.label("two"); a.j32("e8", "jersey"); a.b("ba00000000")    # mov keeps the carry
    a.j8("73", "bare"); a.b("8b90" + word(4 * (WHITE_COLUMN + 2)))
    a.label("bare"); a.b("8b80" + word(4 * WHITE_COLUMN))
    a.label("both")
    a.b("85c0"); a.j32("0f84", "done")
    a.b("6b4d08" f"{MODEL_ROW:02x}" "0fb689" + word(ARM_NUMBERS))      # ecx = the bare arms in this model
    a.b("3b4f1c"); a.j32("0f83", "done")
    a.b("50" "52" "6a00")                                       # upper arm, forearm (0 = bare), pieces that are missing
    a.b("c1e107" "034f20" "51")                                 # the bare arms' material
    a.b("8b431c" "83e003"); a.j8("74", "by_skin")               # their light, as the game has just chosen it (0x8EDB0)
    a.b("ff34c5" + word(OLD_SLEEVE_LIGHT)); a.j8("eb", "lit")
    a.label("by_skin"); a.b("8b4318" "c1e80a" "83e003" "ff3485" + word(BARE_LIGHT))
    a.label("lit")
    # from here to the end: [esp] light, [esp+4] material, [esp+8] missing, [esp+0xC] forearm, [esp+0x10] upper arm
    for i, name in enumerate(names[:4]):
        upper, shift = i % 2 == 0, 0 if i < 2 else 2
        a.b("b8" + word(name)); a.j32("e8", "find_piece"); a.j8("73", f"there{i}")
        a.b("ff442408"); a.j8("eb", f"next{i}")
        a.label(f"there{i}"); a.b("50")                         # its number
        a.b("8a430e" "c0e8" f"{shift:02x}" "2403")              # al = this arm's choice: 1 = both halves, 2 = lower, 3 = upper
        a.b("3c01"); a.j8("74", f"on{i}")
        a.b("3c03" if upper else "3c02"); a.j8("75", f"skin{i}")
        a.label(f"on{i}"); a.b("8b4424" + ("14" if upper else "10") + "ba" + word(CLOTH) + "85c0"); a.j8("75", f"show{i}")
        a.label(f"skin{i}"); a.b("8b442408" "8b4030" "8b542404")
        a.label(f"show{i}"); a.j32("e8", "show_piece"); a.b("58")
        a.label(f"next{i}")
    a.b("58" "58" "59"); a.b("85c9" "5a5a"); a.j8("75", "done")  # eax = the bare arms' material; pop keeps the flags
    a.b("83480801")                                             # all four are there: the bare arms are not drawn
    a.b("837d0800"); a.j8("74", "done")
    a.b("8b401c" "83480801" "8b401c" "83480801")                # nor their two light layers in the close-up models
    a.label("done")
    a.b("619d" + HOOK_RETAIL.hex()); a.jmp_abs(RESUME_VA)
    _emit_jersey(a)
    # carry clear and eax = the number of the material whose name is at eax; changes ecx and edx
    a.label("find_piece"); a.b("5653" "89c3" "8b571c")
    a.label("find_next"); a.b("4a"); a.j8("78", "find_none")
    a.b("89d0" "c1e007" "034720" "8b00" "85c0"); a.j8("74", "find_next"); a.b("89de")
    a.label("find_char"); a.b("668b08" "663b0e"); a.j8("75", "find_next")
    a.b("83c002" "83c602" "6685c9"); a.j8("75", "find_char")
    a.b("89d0" "f8" "5b5e" "c3")
    a.label("find_none"); a.b("f9" "5b5e" "c3")
    # texture eax and light edx on the material whose number is on the caller's stack
    a.label("show_piece"); a.b("52" "50" "8b44240c" "89f9"); a.call(SHOW_TEXTURE)
    a.b("ff7508" "8b44240c" "89f2" "89f9"); a.call(SHOW_LIGHT); a.b("c3")
    code = a.assemble()
    require(len(code) <= CODE_SIZE - NAMES_SIZE, f"the equipment code is {len(code)} bytes")
    return bytes(code).ljust(CODE_SIZE - NAMES_SIZE, b"\xcc") + bytes(blob).ljust(NAMES_SIZE, b"\xcc")


def sites(code_va: int) -> list[tuple[str, int, bytes, bytes]]:
    return [("equipment after the game's own sleeve", HOOK_VA, HOOK_RETAIL,
             b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5) + b"\x90"),
            ("colour of the clear visor", CLEAR_VISOR_VA, struct.pack("<I", CLEAR_VISOR_RETAIL), struct.pack("<I", CLEAR_VISOR))]


def _space():
    from . import nfl2k5_xbe_space as space
    return space


def allocation(xbe: bytes) -> dict | None:
    space = _space()
    if space.status(xbe) != "applied":
        return None
    rows = [r for r in space.layout(xbe)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and (rows[0]["kind"], rows[0]["size"]) == ("code", CODE_SIZE), "foreign equipment allocation")
    return rows[0]


def _state(xbe: bytes) -> tuple[str, dict | None]:
    from . import nfl2k5_rdata_sites as rdata
    from .nfl2k5_cave_oracle import XbeImage
    require(_space().status(xbe) != "foreign", "foreign executable layout")
    found = allocation(xbe)
    if found is None or (code := XbeImage(xbe).read(found["va"], CODE_SIZE)) == b"\xcc" * CODE_SIZE:
        require(rdata.status(xbe, sites(0x14DA000)) == "retail", "a place this module changes is already changed")
        return "retail", found
    require(code == code_for(found["va"]), "foreign equipment code")
    require(rdata.status(xbe, sites(found["va"])) == "applied", "mixed equipment hook")
    return "applied", found


def code_status(xbe: bytes) -> str:
    try:
        return _state(xbe)[0]
    except (ValueError, IndexError, KeyError, TypeError, struct.error, OverflowError):
        return "foreign"


status = code_status


def reservations(xbe: bytes) -> list[dict]:
    found = allocation(xbe)
    rows = [r for r in _space().reservations(xbe) if r["owner"] == OWNER]
    return rows + [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                        basis="pinned live " + label + "; not a cave")
                   for label, va, before, _after in sites(found["va"] if found else 0x14DA000)]


def install_code(xbe: bytes) -> tuple[bytes, dict[str, Any]]:
    """Install the code (after the Guardian Cap) and its hook. Repeating it changes nothing."""
    from . import nfl2k5_rdata_sites as rdata
    space = _space()
    state, found = _state(xbe)
    if state == "applied":
        return xbe, {"owner": OWNER, "already_applied": True, "changed_bytes": 0}
    result = xbe
    if found is None:
        result, _ = (space.apply(result, REQUESTS, scaleout=True) if space.status(result) == "retail"
                     else space.extend_scaleout(result, REQUESTS))
        found = allocation(result)
    require(found is not None, "no room was reserved for the equipment code")
    result, installed = space.install_code(result, OWNER, code_for(found["va"]))
    result, hook = rdata.apply(result, sites(found["va"]), OWNER)
    require(code_status(result) == "applied", "the equipment code did not read back from the executable")
    return result, {"owner": OWNER, "already_applied": False, "code_va": hex(found["va"]), "code_install": installed, **hook}


apply = install_code
