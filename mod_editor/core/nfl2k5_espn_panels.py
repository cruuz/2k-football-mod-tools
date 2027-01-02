"""ESPN 2026 pop-ups: the game's own overlay scenes, restyled in place.

OVERLAY.CDF (outer 3104) holds the pop-up scenes in slots of 116,096 bytes, GAMEDATA.IFF (outer 346) the coin toss,
wipe.cdf (outer 3114) the wipes and outers 1193, 1196 and 1197 the title and the halftime show, all raw and uncompressed.
Every byte count stays as it was, the wrapper (scratch word 0 included) is untouched and there is no new code space.

* CARD: the coin toss scene, also shown for every penalty, laid out again as one card.
* WHOLE: scenes built anew on that card's skeleton: the player and team lines, two teammates, two opponents, the split
  screen, the end of a quarter, the title and the halftime show.
* TINTS: scenes that only change colour.
* PACKED: the row of buttons under a replay, with and without rewind: a near-black bar with ESPN's red line.
* SIGNS: the two signs in the opening film of the halftime and end-of-game shows, gold and violet in 2004.
* PROGRAM: the functions and constants behind them, in place.

The look, the scenes and most of the program are in nfl2k5_espn_cards.  The game colours a material whose name, without its
first letter, starts with ``team1primary`` in the club's primary colour (0x1C0DE0) and gives ``team1logo`` the club's mark
(0x1C0F20).

The game draws its sentences (type 3) and stat tables (type 1) before the scene's own corners' glow, on plates in its 2004
club colours; those plates turn near-black like the panel under them.
"""

from __future__ import annotations

import hashlib
import struct

from . import build_choices
from . import nfl2k5_espn_cards as _cards
from . import nfl2k5_espn_cards_b811 as _b811

OUTER = 3104
SLOT_SIZE = 0x1C580


class EspnPanelError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise EspnPanelError(message)


# every penalty and the coin toss
CARD = "coin toss"
PANELS = {CARD: dict(outer=346, at=0x56050, scene="coin_toss")}


def _spec(name):
    return PANELS.get(name) or TINTS.get(name) or SIGNS.get(name) or PACKED.get(name) or WHOLE[name]


def _place(name):
    """(outer file, offset) of a panel."""
    spec = _spec(name)
    return spec["outer"], spec["at"]


def _scene(span, outer=OUTER):
    from . import nfl2k5_presentation_scenes as scenes
    try:
        return scenes.open_resource(bytes(span), outer_index=outer, chunk_index=0)
    except scenes.PresentationSceneError as exc:
        raise EspnPanelError(str(exc)) from exc


def compile_card(span, wide=True):
    """The coin toss scene as the card. Same length, same wrapper."""
    require(_scene(span, PANELS[CARD]["outer"]).scene["name"] == PANELS[CARD]["scene"], "not the retail coin toss")
    result = _cards.card_scene(span, span, lambda data: _scene(data, PANELS[CARD]["outer"]), wide)
    _scene(result, PANELS[CARD]["outer"])
    return result


def _hot_red(entry):
    """An orange or yellow palette entry (B, G, R, A) in ESPN red: the bright, yellowish ones become white-hot."""
    blue, green, red, alpha = entry
    top = max(entry[:3])
    white = max(0.0, min(1.0, ((green / top if top else 0) - .72) / .28)) ** 2
    return bytes(min(255, round(top * (share + (1 - share) * white))) for share in (.11, .07, .86)) + bytes((alpha,))


# Scenes that only change colour.  materials: +24 colour word; palettes: embedded textures sent through _hot_red;
# texts: record -> RGB; wider: shapes that reach the edges of 4:3 and shall reach those of a wide picture; vertices: {(first material word, shape): (old, new)} corner colours (B, G, R)
TINTS = {
    "name wipe": dict(outer=3114, at=5 * 124_160, scene="fullscreen_WipeRedName", palettes=(1, 4),
                      materials={"red1": 0xFF5A060C, "color2": 0x66FF5A5F, "color9": 0x25FFFFFF}, texts={3: 200.0},
                      wider=("a_background1", "a_background2", "b_mask1")),        # its plates ended at the edges of 4:3
}


def _sister(slot, scene, texts, *, red="red", shadow="hshadow_corner2"):
    """The rarer pop-ups in the 2004 grey, orange and maroon: dark plates, ESPN red lines, black text turned light."""
    dark, line = 0x15191F, 0xC8102E
    return dict(outer=OUTER, at=slot * SLOT_SIZE, scene=scene, materials={}, texts={i: 225.0 for i in texts},
                rgb={"gray": dark, "ccurve_white": dark, shadow: 0x090B0F, "yellow": line, red: line})


TINTS.update({
    "team table": _sister(9, "1-t_many-stats", (0,), shadow="sshadow_corner2"),
})

# The passing and the running chart on the field: white and ESPN red; yellow belongs to the ball
TINTS.update({
    "pass chart": dict(outer=346, at=0x59B10, scene="fullscreen_PassChart",
                       materials={f"black{index}": 0x38000000 for index in range(1, 5)},       # fields nobody threw to: a faint frame
                       rgb={f"yellow_line{index}": 0xFFFFFF for index in range(1, 7)}),
    "run chart": dict(outer=346, at=0x67030, scene="fullscreen_RunChart", materials={},
                      rgb={"red1": 0xC8102E, **{f"yellow{index}": 0xFFFFFF for index in range(1, 5)}}),
})

# The halftime show: the same scenes stand in two files, at different places.
for _name, _outer in (("halftime", 1196), ("halftime 2", 1197)):
    TINTS.update({
        f"{_name} opening": dict(outer=_outer, at=0, scene="halftime_studio_intro", materials={},
                                 rgb={"orange1": 0xC8102E, "blue1": 0x14171C, "blue2": 0x14171C, "blue3": 0x14171C,
                                      "blue4": 0x7A0C16, "yellow1": 0xFF5A5F, "yellow2": 0xFF5A5F}),
    })


def compile_tint(name, span):
    """One scene with other colours; geometry, text, animation and size stay as they are."""
    spec = TINTS[name]
    resource = _scene(span, spec["outer"])
    require(resource.raw and resource.scene["name"] == spec["scene"], f"{name}: not the retail scene")
    scene, out = resource.scene, bytearray(span)
    data = memoryview(out)[32:]
    materials = {row["name"]: row["record_offset"] for row in scene["materials"]}
    for material, colour in spec["materials"].items():
        struct.pack_into("<I", data, materials[material] + 24, colour)
    for material, colour in spec.get("rgb", {}).items():      # its opacity stays
        data[materials[material] + 24:materials[material] + 27] = struct.pack("<I", colour)[:3]
    for index in spec.get("palettes", ()):
        at = resource.system_bytes + scene["embedded_textures"][index]["palette_offset"]
        for entry in range(at, at + 1024, 4):
            data[entry:entry + 4] = _hot_red(bytes(data[entry:entry + 4]))
    for shape in scene["shapes"]:
        if shape["name"] not in spec.get("wider", ()):
            continue
        reach, = struct.unpack_from("<f", data, shape["record_offset"] + 16)          # the game takes the first for all three
        more, stream = _cards.FULL_X / 320.0, shape["vertex_streams"][0]
        require(abs(reach - 321.0) < 1.5 and shape["vertex_count"] == 4, f"{name}: {shape['name']} is not the retail plate")
        struct.pack_into("<3f", data, shape["record_offset"] + 16, *(reach * more,) * 3)
        radius, = struct.unpack_from("<f", data, shape["record_offset"] + 72)
        struct.pack_into("<f", data, shape["record_offset"] + 72, radius * more)
        for corner in range(4):
            at = stream["offset"] + stream["stride"] * corner + 2
            struct.pack_into("<2h", data, at, *(round(v / more) for v in struct.unpack_from("<2h", data, at)))
    count, first = struct.unpack_from("<2I", data, 36)
    for index, grey in spec.get("texts", {}).items():
        require(index < count, f"{name}: no text {index}")
        struct.pack_into("<3f", data, 40 + first - 1 + 144 * index + 96, *(grey if isinstance(grey, tuple) else (grey,) * 3))
    del data
    result = bytes(out)
    require(len(result) == len(span) and result[:32] == bytes(span[:32]), f"{name}: the wrapper changed")
    _scene(result, spec["outer"])
    return result


# The sign that the opening film turns toward the viewer: a compressed 256 x 256 picture with 256 colours, twice in both files.
SIGNS = {}
for _name, _outer, _at in (("halftime", 1196, 0x6C620), ("halftime 2", 1197, 0x6CF20)):
    SIGNS.update({f"{_name} sign": dict(outer=_outer, at=_at, scene="halftimeShow1"),
                  f"{_name} postgame sign": dict(outer=_outer, at=_at + 0x6A00, scene="postgameShow1")})
SIGN_SIDE, SIGN_BAND = 256, (88, 168)                        # the rows of its middle band


def _sign_colours(points, palette):
    """The gold band and lines in ESPN red, the violet word on the band and the grey ones white.  Every palette entry becomes the
    colour most of its points want; the few points that want another one take the nearest entry."""
    import numpy as np
    red, white = np.array((206.0, 4.0, 20.0)), np.array((238.0,) * 3)
    old = palette[points].astype(float)
    r, g, b = old[..., 0], old[..., 1], old[..., 2]
    y, x = np.mgrid[:SIGN_SIDE, :SIGN_SIDE]
    band = (y >= SIGN_BAND[0]) & (y <= SIGN_BAND[1])
    face = (band & (x >= 18) & (x <= 240)) | ((y >= SIGN_BAND[0] - 4) & (y <= SIGN_BAND[1] + 4) & (b > r + 3))      # band and word
    gold = np.clip((g - b) / np.maximum(.68 * r, 1), 0, 1)                          # elsewhere: how much of a point is gold
    new = gold[..., None] * red * (r / 250)[..., None] + (1 - gold[..., None]) * old * np.where((g > .8 * r) & ~band, 238 / 198, 1.0)[..., None]
    share = np.clip((r - .6 * b) / 236, 0, 1)[..., None]
    new[face] = (share * red + (1 - share) * white)[face]
    flat, want = points.ravel(), new.round().clip(0, 255).astype(int).reshape(-1, 3)
    colours = palette.astype(int)
    for entry in range(256):
        rows, counts = np.unique(want[flat == entry], axis=0, return_counts=True)
        if len(rows):
            colours[entry] = rows[np.argmax(counts)]
    off = np.abs(colours[flat] - want).sum(1) > 30
    out = flat.copy()
    out[off] = np.argmin(((want[off][:, None, :] - colours[None]) ** 2).sum(2), axis=1)
    return out.reshape(points.shape).astype(np.uint8), colours.astype(np.uint8)


def compile_sign(name, span):
    """The picture in its new colours, packed into the old length; the wrapper with its scratch word stays."""
    import numpy as np
    _tools()
    import nfl_txtr as txtr
    import nfl_vc_lz_fill as fill
    chunk = txtr.parse_chunks(bytes(span), allow_trailing=True)[0]
    data = bytearray(txtr.decode_chunk(bytes(span), chunk)[0])
    texture = txtr.parse_texture(bytes(data), chunk)
    require((texture.name, texture.format_name, texture.width, texture.height) == (SIGNS[name]["scene"], "P8", SIGN_SIDE, SIGN_SIDE),
            f"{name}: not the retail sign")
    pixels, colours = (chunk.system_bytes + at for at in (texture.pixel_offset, texture.palette_offset))
    size = SIGN_SIDE * SIGN_SIDE
    points = np.frombuffer(txtr.unswizzle_2d(bytes(data[pixels:pixels + size]), SIGN_SIDE, SIGN_SIDE, 1), np.uint8).reshape(SIGN_SIDE, SIGN_SIDE)
    palette = np.frombuffer(bytes(data[colours:colours + 1024]), np.uint8).reshape(256, 4).copy()                  # B, G, R, A
    points, rgb = _sign_colours(points, palette[:, [2, 1, 0]])
    palette[:, [2, 1, 0]] = rgb
    data[pixels:pixels + size] = txtr.swizzle_2d(points.tobytes(), SIGN_SIDE, SIGN_SIDE, 1)
    data[colours:colours + 1024] = palette.tobytes()
    result = bytes(fill.rebuild_fixed_span_filled(bytes(span), bytes(data))[0])
    require(len(result) == len(span) and result[:32] == bytes(span[:32]), f"{name}: the wrapper changed")
    return result


# The buttons under a replay (outer 346): one closed bar of near-black glass with a thin rim and ESPN's red line, the mark, a
# hairline, and the buttons in even steps.  The original's corners and materials are placed anew; nothing is added.
# middle: what stands in the middle of the picture (measured in the running game, 2026-12-24)
PACKED = {"replay": dict(outer=346, at=0x828C0, scene="replayOverlay", middle=19.8),
          "replay without rewind": dict(outer=346, at=0x833A0, scene="replayOverlay2", middle=-1.8),
          "replay icons": dict(outer=346, at=0x35C00, scene="replayicons")}
REPLAY_STEP, REPLAY_MARK, REPLAY_ROWS, REPLAY_CUT = 35.0, 66.0, (34.0, 97.0), 3.0


def _replay_bar(data, shape, parts, middle):
    """Every corner of the bar: its place, and the colour of the plain areas."""
    record, (points, looks) = shape["record_offset"], shape["vertex_streams"][:2]
    place = list(struct.unpack_from("<8f", data, record))
    reach = 320.0                                            # the new bar is wider than the original's number range
    for corner in range(shape["vertex_count"]):
        at = points["offset"] + 6 * corner
        struct.pack_into("<3h", data, at, *(round(v * old / reach) for v, old in zip(struct.unpack_from("<3h", data, at), place[4:7])))
    place[4:7] = [reach] * 3
    struct.pack_into("<3f", data, record + 16, *place[4:7])
    struct.pack_into("<f", data, record + 72, max(reach, struct.unpack_from("<f", data, record + 72)[0]))

    def where(corner):
        return [place[k] + v * place[4 + k] / 32767 for k, v in enumerate(struct.unpack_from("<3h", data, points["offset"] + 6 * corner))]

    def put(corner, x, y, z=None, colour=None):
        old = where(corner)
        want = (x, y, old[2] if z is None else z)
        struct.pack_into("<3h", data, points["offset"] + 6 * corner, *(round((v - place[k]) / place[4 + k] * 32767) for k, v in enumerate(want)))
        if colour is not None:
            r, g, b, alpha = colour
            struct.pack_into("<4B", data, looks["offset"] + 10 * corner, b, g, r, alpha)

    def quads(material):
        corners = sorted(set(parts[material]))
        return [corners[at:at + 4] for at in range(0, len(corners), 4)]

    buttons, icons = quads("f_buttons2"), quads("g_buttons1")
    order = sorted(range(len(buttons)), key=lambda at: where(buttons[at][0])[0])
    plain = quads("a_white1")
    wide = REPLAY_MARK + REPLAY_STEP * len(buttons) + 8.0
    x0, x1, (y0, y1) = middle - wide / 2, middle + wide / 2, REPLAY_ROWS

    def box(quad, left, low, right, high, z, top, bottom=None, in_top=0.0, in_low=0.0):
        """A plain area; ``in_top`` and ``in_low`` draw its upper and lower ends in, for cut corners."""
        ends = ((right - in_low, low, bottom or top), (left + in_low, low, bottom or top), (right - in_top, high, top), (left + in_top, high, top))
        for corner, (x, y, colour) in zip(quad, ends):
            put(corner, x, y, z, colour)

    rim, foot, black, deep = (202, 204, 210, 255), (88, 90, 94, 255), (26, 27, 30, 255), (3, 3, 4, 255)
    rows = []
    for edge, cut, z, light, dark in ((0.0, REPLAY_CUT, -1.6, rim, foot), (.75, REPLAY_CUT - .3, -1.2, black, deep)):
        left, right, low, high = x0 + edge, x1 - edge, y0 + edge, y1 - edge
        tone = lambda y: tuple(round(d + (l - d) * (y - low) / (high - low)) for l, d in zip(light, dark))
        rows += [(left, high - cut, right, high, z, light, tone(high - cut), cut, 0.0),
                 (left, low + cut, right, high - cut, z, tone(high - cut), tone(low + cut)),
                 (left, low, right, low + cut, z, tone(low + cut), dark, 0.0, cut)]
    rows += [(x0 + .75, y1 - 3.0, x1 - .75, y1 - .75, -.6, (206, 4, 20, 255), None, REPLAY_CUT - .3, REPLAY_CUT - 2.55),
             (x0 + REPLAY_MARK - 1, y0 + 9, x0 + REPLAY_MARK - .4, y1 - 11, -.6, (150, 153, 158, 255))]
    for quad, row in zip(plain, rows):
        box(quad, *row)
    unused = [corner for quad in plain[len(rows):] + quads("e_whiteCorners1") + quads("h_shadow2") for corner in quad]
    for corner in unused:
        put(corner, x0 + 8, y0 + 8, -1.6)
    icon = {round(where(quad[0])[0] + where(quad[2])[0]): quad for quad in icons}
    for column, at in enumerate(order):
        x, quad = x0 + REPLAY_MARK + 3.0 + REPLAY_STEP * (column + .5), buttons[at]
        was = (where(quad[0])[0] + where(quad[1])[0]) / 2
        above = icon.pop(min(icon, key=lambda twice: abs(twice / 2 - was)))
        for group, centre, y in ((quad, was, 52.2), (above, None, 78.8)):
            now = [where(corner) for corner in group]
            cx, cy = (sum((min(axis), max(axis))) / 2 for axis in ([v[0] for v in now], [v[1] for v in now]))
            for corner, (px, py, _pz) in zip(group, now):
                put(corner, x + px - cx, y + py - cy)
    # HIDE reaches into the next word of its picture
    size, shift = struct.unpack_from("<f", data, record + 48)[0], struct.unpack_from("<f", data, record + 56)[0]
    for corner in (corner for quad in icons for corner in quad):
        at = looks["offset"] + 10 * corner + 4
        if abs(struct.unpack_from("<h", data, at)[0] / 32767 * size + shift - .38) < .002:
            struct.pack_into("<h", data, at, round((.368 - shift) / size * 32767))
    # the mark: two triangles of one picture, 76.5 by 18.4 units in the middle of a much larger empty field
    mark = sorted(set(parts["i_espn_logo_shader1"]))
    shadow, letters = mark[:6], mark[6:]
    for corner in shadow:
        put(corner, x0 + 8, y0 + 8, -1.6)
    spots = [where(corner) for corner in letters]
    left = min(v[0] for v in spots)
    for corner, (px, py, _pz) in zip(letters, spots):
        put(corner, x0 + REPLAY_MARK / 2 - 1 + (px - left - REPLAY_LOGO[0]) * REPLAY_LOGO[2], (y0 + y1) / 2 - 1 + (py - REPLAY_LOGO[1]) * REPLAY_LOGO[2])


REPLAY_LOGO = (91.0, 47.2, .62)                              # its middle, from the field's left edge and on the original's height; size


def compile_packed(name, span):
    """The scene or the picture anew, packed into the old length; the wrapper with its scratch word stays."""
    _tools()
    import nfl_vc_lz_fill as fill
    spec = PACKED[name]
    if name == "replay icons":                               # yellow belongs to the ball: the icons turn white
        import nfl_txtr as txtr
        chunk = txtr.parse_chunks(bytes(span), allow_trailing=True)[0]
        data = bytearray(txtr.decode_chunk(bytes(span), chunk)[0])
        texture = txtr.parse_texture(bytes(data), chunk)
        require((texture.name, texture.format_name, texture.width, texture.height) == (spec["scene"], "P8", 128, 64), "not the retail replay icons")
        at = chunk.system_bytes + texture.palette_offset
        for entry in range(at, at + 1024, 4):
            data[entry:entry + 3] = bytes([min(253, round(max(data[entry:entry + 3]) * 238 / 181))]) * 3
    else:
        resource = _scene(span, spec["outer"])
        scene, data = resource.scene, bytearray(resource.decoded)
        require(not resource.raw and scene["name"] == spec["scene"], f"{name}: not the retail scene")
        shape, = scene["shapes"]
        _replay_bar(data, shape, {part["material_name"]: struct.unpack_from(f"<{part['index_element_count']}H", data, part["command_offset"] + 12)
                                  for part in scene["submeshes"]}, spec["middle"])
    result = bytes(fill.rebuild_fixed_span_filled(bytes(span), bytes(data))[0])
    require(len(result) == len(span) and result[:32] == bytes(span[:32]), f"{name}: the wrapper changed")
    return result


def _tools():
    """The disc tools live beside the package."""
    import sys
    from . import nfl2k5_espn_wipes_boards as wipes
    if str(wipes.ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(wipes.ROOT / "tools"))


# Scenes built anew on the still skeleton of the original coin toss (nfl2k5_espn_cards); the old wrapper and length stay.
WHOLE = {
    "player": dict(outer=OUTER, at=19 * SLOT_SIZE, scene="1-p_flip-chip_stats-few", build=_cards.player_panel),
    "team": dict(outer=OUTER, at=1 * SLOT_SIZE, scene="1-t_few-stats", build=_cards.team_panel),
    "two teammates": dict(outer=OUTER, at=6 * SLOT_SIZE, scene="2-p_same-t_stats_few", build=_cards.teammates_panel),
    "two opponents": dict(outer=OUTER, at=21 * SLOT_SIZE, scene="2-p_oppo-t_stats_few", build=_cards.opponents_panel),
    "split screen": dict(outer=OUTER, at=13 * SLOT_SIZE, scene="splitscreen_intro", build=_cards.split_scene),
    "end of quarter": dict(outer=OUTER, at=14 * SLOT_SIZE, scene="endofqrt", build=_cards.quarter_scene),
    "possessions": dict(outer=OUTER, at=5 * SLOT_SIZE, scene="fullscreen_Possessions", build=_cards.possessions_scene),
    "player's plays": dict(outer=OUTER, at=15 * SLOT_SIZE, scene="1pfullsc_statsfew", build=_cards.clip_scene),
    "standings": dict(outer=OUTER, at=10 * SLOT_SIZE, scene="divStandings", build=_cards.standings_scene),
    "injuries": dict(outer=OUTER, at=16 * SLOT_SIZE, scene="fullscreen_InjuriesV1", build=_cards.injuries_scene),
    "injury list": dict(outer=OUTER, at=20 * SLOT_SIZE, scene="fullscreen_InjuriesV2", build=_cards.injury_list_scene),
    "playoff race": dict(outer=OUTER, at=8 * SLOT_SIZE, scene="playoffRace", build=_cards.race_scene),
    "duo": dict(outer=OUTER, at=2 * SLOT_SIZE, scene="fullscreen_TwoPlayerDuo", build=_cards.duo_scene),
    # room: their own 8,736 and 4,512 bytes are too few; every scene of this file has SLOT_SIZE bytes, the rest is empty
    "weather": dict(outer=OUTER, at=4 * SLOT_SIZE, scene="weather_3row", build=_cards.weather_scene, room=12000),
    "camera": dict(outer=OUTER, at=7 * SLOT_SIZE, scene="skycam", build=_cards.camera_scene, room=12000),
    "booth names": dict(outer=OUTER, at=0 * SLOT_SIZE, scene="voice_of", build=_cards.reporter_scene, room=12000),
    "photo card": dict(outer=OUTER, at=12 * SLOT_SIZE, scene="fullscreen_PlayerOfTheGame", build=_cards.photo_scene),
    "details": dict(outer=OUTER, at=18 * SLOT_SIZE, scene="1-pfullsc_details", build=_cards.details_scene),
    "chart plate": dict(outer=OUTER, at=17 * SLOT_SIZE, scene="fullscreen_PassChart_Stats", build=_cards.chart_scene),
    "title": dict(outer=1193, at=0, scene="big_team_matchup", build=_cards.title_scene("big_team_matchup")),
}
for _name, _outer, _table in (("halftime", 1196, 0x61660), ("halftime 2", 1197, 0x61F60)):
    WHOLE.update({
        f"{_name} player line": dict(outer=_outer, at=0x4E800, scene="halftime_player_ticker",
                                     build=_cards.player_scene("Halftime Hero" if _outer == 1196 else "Player of the Game")),
        f"{_name} matchup": dict(outer=_outer, at=_table - 0xD1A0, scene="halftime_team_matchup",
                                 build=_cards.title_scene("halftime_team_matchup")),
        f"{_name} board": dict(outer=_outer, at=0x46040, scene="halftime_gametrack", build=_cards.board_scene),
        f"{_name} best": dict(outer=_outer, at=0x4B6E0, scene="halftime_gametrack_ticker", build=_cards.ticker_scene),
        f"{_name} table": dict(outer=_outer, at=_table, scene="halftime_team_stats", build=_cards.table_scene),
        f"{_name} ground": dict(outer=_outer, at=0x65B00 if _outer == 1196 else 0x66400, scene="halftime_background_a",
                                build=_cards.ground_scene),
        f"{_name} player names": dict(outer=_outer, at=0x506A0 if _outer == 1196 else 0x508A0, scene="halftime_player_transition",
                                      build=_cards.hero_scene("Halftime Heroes" if _outer == 1196 else "Player of the Game")),
    })


def compile_scene(name, span, card=None, wide=True, seven=False):
    """``card`` is the original coin toss scene, whose skeleton the scenes in WHOLE use.  ``wide`` False: for a 4:3 disc, where
    the scorebar and all that keeps to its edges are wider.  ``seven``: the playoff race with a third wild card."""
    if name in SIGNS:
        return compile_sign(name, span)
    if name in PACKED:
        return compile_packed(name, span)
    if name not in WHOLE:
        return compile_card(span, wide) if name in PANELS else compile_tint(name, span)
    spec = WHOLE[name]
    require(card is not None and sha(card) == PINS[CARD][1], f"{name}: needs the original coin toss")
    span = bytes(span)
    require(_scene(span[:struct.unpack_from("<I", span, 4)[0] + 32], spec["outer"]).scene["name"] == spec["scene"], f"{name}: not the retail scene")
    if "room" in spec:                                       # the wrapper names the size twice
        own, = struct.unpack_from("<I", span, 4)
        require(len(span) == spec["room"] and span[4:8] == span[8:12] and not any(span[own + 32:]), f"{name}: no free room behind it")
        span = span[:4] + struct.pack("<2I", len(span) - 32, len(span) - 32) + span[12:]
    more = {"seven": True} if seven and name == RACE else {}
    return spec["build"](card, span, lambda data: _scene(data, spec["outer"]), wide, **more)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# --- images ---------------------------------------------------------------------------------------------

LABEL = "EXPERIMENTAL"
STEP = "espn_panels_2026"
# {panel: (span size, retail SHA-256, applied SHA-256)}
PINS = {
    "player": (9888, "2bfa1ded698b4f8f0441527508970afad3d5ec0814b586fc00953eebdf61d853", "3544fdd42d18255f55259b904641391e0d0ffe99010fb561a325f88cc7bc4d6e"),
    "team": (8480, "fd98e15e63d1a5dc6fa168aaa61519895a31719e644a7ef57b88db8e63b4431c", "fbe0019c417d34fbe7f8702b0f7ede498e35ff41ee2c16b3f082f3deec7a351d"),
    "coin toss": (7968, "ef8fcf84791f9f613b63b59442af99a998f48664b2070c4689e3e96456d27f59", "93e16a91d6ae4921bbf9e71e26b458f8277ea1f00313372e916a5f9ebe700749"),
    "name wipe": (122400, "1982a9efd0d057c57a9ecb1afff4c647b26b96eb2397c8eb41ad4303fa187649", "084770856e5c6f011deafafe15e1e87a883f2ba7f6e77956480ef1fd931d74f3"),
    "end of quarter": (64544, "b6c315649cd29a8bd32977df29647ce2ef7119d3070c67aff12dbbc5d40cf2fa", "9b1b917f652652e9394ac2a6f0f39f2715c9a4e245fde68b24190a7c6074cc95"),
    "team table": (8224, "2b7ce66a7f077ede4babd5fb9e0df3b06bdebd23e2fa53c78c1ecb8ea8deaa5d", "6a62f1a35303816818c68dd229de985de023e2e3a7c723551abdc17409592398"),
    "two teammates": (7712, "a077ee138149e00d0e7b7eceefebeb8c02b415637b3fecf980acd7b60fb3292b", "7f5304d21ff26208852ad7e398995e268e0c3db5a7c5a972a89b353f9db293f2"),
    "two opponents": (8608, "3503bd352d0ef4d069376b6976eab0599b1a3c103caa0707b77de04a7625f97e", "d0d3108f864a0c5fb1401f596e2c9f2440e10425c9706f7a1bac1092f0a4b161"),
    "split screen": (8224, "cc68dfa6724003a13979dfe788d1d91274c6b69bf97a33bcacd6b367d1b4047a", "8bb16237d0cfd05fc459f484c786d45e2acb07b8d1cee5c68772dcb446931358"),
    "booth names": (12000, "67bc2a308a158c3ae33ba4561a71bf44309677fdb5104b7cb886ddaee61f26f4", "eaf12accfbed2034dae1fd2ba412c3dd2e5e5eec5e980119be041fe6a7c91dcc"),
    "possessions": (72096, "ca6443be0c1fc048bf11f737f08cb255bc45837a9cf3d33dde5d2cee13a144b9", "2b979a49485b938a623279979743100db1c19296e7da5a3729debf8315910463"),
    "player's plays": (35616, "e20ef4e3e6c3f2b362f7918b10b498f16122d0bfd3591d60ec23f4f7230ef7be", "57a15542f52ca5192a7296e8ac57e2b2523e105676581a72b7be624fe5614b97"),
    "photo card": (43296, "880bdf228db58b7ef880f360be576b618ba7b56d31387c5d487a34e16b0ecb20", "f2a16d1d844f33a0f3b63e04f12199b11483b59a748b21877059fcac3cbdbf78"),
    "details": (37920, "b2c201c02ac472af09d0ed647ee5fcc6b1d0f6e31f31d1b0a23a5aea61236250", "78186e873326b4988f942bf66422bc7b492f4e3c146fc344f8f5236cdcdf009d"),
    "chart plate": (19616, "ba435e1f141ba2d4c6be3b6e301faaeaa3b281e35a9b02169529de20f3c129ae", "95e70b0dd0e54655cf675f60cbe0eed93be84e00fdc7afec89ec3b2c6291ed00"),
    "pass chart": (54560, "1b65941f390216c204cb1a87f24823d60478db6521b3eab3e1ac2504d366de34", "d91e029810889227d8ae74897d1d9e1971091d6220741b6149db1f77e0672a83"),
    "run chart": (29600, "7b85c2af29d5d1d49f9be8650d7306af625009f1eb5189b4d81c03f2b2afeebe", "654473ccc0ca3ae83dc0b4d3ff7cc5b528b82a5feadb2be907241d3a03bed587"),
    "standings": (65952, "2c04b263e5c9fb6f95d0842bd017d4a8751748a3cd219a46229cc122aac7a8db", "58ec43dbe34f4b2fe9f7dfbf0c8ab9ff8b0e2d144fac24d8008c8d1fe363fade"),
    "injuries": (68384, "b11fb36bcadecd913a009a73c88f816c668b5763eee23fff7b8b4ba6765bc148", "20f4312141c30cd82077a913803684c061f3cde255695d0c69fc8d9b9cbb6dd8"),
    "injury list": (82720, "919f37e07eb2d00bf4feb1704081eccf322b9928955d476630d03ad94d8ef302", "f2487f9c6b211ab39da5586c836ed2910b701f0cef384e80b90874710712866e"),
    "playoff race": (85792, "a2a6ff2d3e862138fa0727690143fb247796bbd2c6b60b30aca0782cbf2b58d0", "068974900dde9e857b51c87a4b10a3d782d215b4d560f785f021a9400724bfea"),
    "duo": (54176, "f1b2b9b6e40e43333727b0561551f0517d67b111540f165c591fa196bcbc6a52", "0b2d1423dd0ec3c486ba20471b1c034eb8bab49e06adc4df3a15b2e3d86b0776"),
    "weather": (12000, "ccebd85bd44316a5fb90ee1f5116f5cd70ccc098b9da79cb8086284aefee9c98", "83918b4a5b7f95b93e7c53b49e110b6542c93f83916fc86b158663fd47f44073"),
    "camera": (12000, "d35e1eca76daea54bcccbabd8bf980373007e1f0d556cbe9f292e90a1a9bf78a", "542f9f1f860f43ee74c21867587f68ab3393ed7ff92c1ef47e795236d0df8a2d"),
    "replay": (2784, "799b21daef85713e2fa402585134cdf78aa8ccee3af899b00c42ce9a5ff678d2", "6146c7fed8d3fbecd7c2e66ef318f29ff1251399b2dcc97c2f29f09370bf72f0"),
    "replay icons": (3856, "6aca65c0323378f6c7845842a9f099efea856e7a3d5da90b05b5ac6080066398", "9f617f91cbb1af9f6e585b4cbb7b440a433d63233b7c535f863c2076f223e244"),
    "replay without rewind": (2592, "ca48daea06eccf4794ff9151e35d1b5f6cb731bc8b2c2d15f913bcd3aac67a9a", "e4037dcba6f8b3d1afa17842c17492f6531660979158cbc9b1ab7c02a0831516"),
    "title": (81824, "04835dcb5edfdff0a89567644ba05ac88660f994841367f1be8a61b8843e50b7", "a77d731a3510e5cf3b6e38e9bbd6f06114bab6a365db0b0af746ef0fda535657"),
    "halftime opening": (139296, "93b6f2bfc7d26b232f4c512356b7cb80dc68c3e02a3df6da3b8dab20347bc17d", "af5630968a5ca5e7be2c1d943451280ed3cb70bf15b74dc7591dfb0c464256f5"),
    "halftime player line": (7840, "8e9d9e496ef39510cfd24606f1ec556ea5272d05f9f1c5e3cd0356a284eff5d9", "3f3a8f684b875eea315ed8737c1cdc94ded3319efe8fb03f26f4c8005beb2e31"),
    "halftime player names": (15904, "522dbb1f6dd2265251f69ea4e4290c7563996dd9005d86bad95cfccddf305c7a", "1ea4bd47cac861b4e405fd3dd5651122f8c3869b0d9a68f126e6c3e81261960e"),
    "halftime 2 opening": (139296, "93b6f2bfc7d26b232f4c512356b7cb80dc68c3e02a3df6da3b8dab20347bc17d", "af5630968a5ca5e7be2c1d943451280ed3cb70bf15b74dc7591dfb0c464256f5"),
    "halftime 2 player line": (8352, "fb7e4dba956bd4e3296cd21091f76124771d08176caeda756449ff0426b59a0b", "a3b10f50097611cf311250daa868790bb764fa2e01e7387930df2e8ede203bde"),
    "halftime 2 player names": (17696, "146454f770120d6ff72eac20d272eaf0f94315aeff357b9df0f56f06967d78c2", "f796d09e5e4283dd30a16f977002275ab56e371c3332d1a06fc8179befb65c81"),
    "halftime board": (22176, "a9eaa3852dd6a8ea7fd869b286ccc40dd74de3cacbeef8cd8638c96e94645258", "3147d455f0a2c0aa6519803f7cf1c0d0052a4329e7ad11d85e86092a9a8fe0a7"),
    "halftime best": (12576, "4a28cb7816014c3d72359ac76cec3471a0ad7f2d024b811f7554849367dd0d40", "83ffb937a32391b75f6e86b3c4e4e7f7b3f2b8855693936569a9049a86316c50"),
    "halftime table": (17568, "7a047c2afc693be9ef8e2293d04c9c7f92ea058984b0a93d9cd84083b69f4435", "019da514b6282316d745c94241a63f6730cc85a7b9c110ab111dd89143464d3e"),
    "halftime 2 board": (22176, "a9eaa3852dd6a8ea7fd869b286ccc40dd74de3cacbeef8cd8638c96e94645258", "3147d455f0a2c0aa6519803f7cf1c0d0052a4329e7ad11d85e86092a9a8fe0a7"),
    "halftime 2 best": (12576, "4a28cb7816014c3d72359ac76cec3471a0ad7f2d024b811f7554849367dd0d40", "83ffb937a32391b75f6e86b3c4e4e7f7b3f2b8855693936569a9049a86316c50"),
    "halftime 2 table": (17568, "7a047c2afc693be9ef8e2293d04c9c7f92ea058984b0a93d9cd84083b69f4435", "019da514b6282316d745c94241a63f6730cc85a7b9c110ab111dd89143464d3e"),
    "halftime ground": (27424, "e56395fcabdf84ef1addc1e9e02f2f366ad25ece1571ff6d7bdfc9619d977482", "72710279d080bca53f8301c58a6ff16eecd3d1452fdd836f139e0d476938d4e6"),
    "halftime 2 ground": (27424, "e56395fcabdf84ef1addc1e9e02f2f366ad25ece1571ff6d7bdfc9619d977482", "72710279d080bca53f8301c58a6ff16eecd3d1452fdd836f139e0d476938d4e6"),
    "halftime matchup": (53664, "0546cce0c2b64139928a06ba8e425ffb362fea1a6d8f6c1f6c327bf926a07ed1", "b1d909fb5a740bcf6f246e80e6d1eb54a6f9e602b10486cebf821a4277ceba65"),
    "halftime 2 matchup": (53664, "0546cce0c2b64139928a06ba8e425ffb362fea1a6d8f6c1f6c327bf926a07ed1", "b1d909fb5a740bcf6f246e80e6d1eb54a6f9e602b10486cebf821a4277ceba65"),
    "halftime sign": (27136, "5870d995bb5d7230d1ac2032c262582759c525799590fc63075c0307f8752975", "464eac9a5beae94f24c785b458748799160442c988afd6dedb345b53f0c96558"),
    "halftime postgame sign": (29856, "a78ce6d2909718cd8212dd00632489fed9e2b0d160856e73228c922e08887504", "7b006519c80a168853006192ff270f3eb246bc532b9a01ac3cfa456daabe8d8c"),
    "halftime 2 sign": (27136, "5870d995bb5d7230d1ac2032c262582759c525799590fc63075c0307f8752975", "464eac9a5beae94f24c785b458748799160442c988afd6dedb345b53f0c96558"),
    "halftime 2 postgame sign": (29856, "a78ce6d2909718cd8212dd00632489fed9e2b0d160856e73228c922e08887504", "7b006519c80a168853006192ff270f3eb246bc532b9a01ac3cfa456daabe8d8c"),
}

# the same on a 4:3 disc, for the panels that keep to the scorebar's edges
PINS_4_3 = {
    "booth names": "1d8069cbb6108db32f31d16f04117cdf559eea7c5c40800067fcaf1346b31d26",
    "halftime 2 player names": "d61471af5b772c071e5f5cb8e6d3013641109c78d3d52b928c8dc385502bde2c",
    "halftime player names": "87cc9af321c8079cd290184a864ef62cf4c6069dedc9f7a1033fea7d1856c6f1",
    "coin toss": "3ebc0241e9b764dba9625f60f7562541edc19f7f5b1fc8d3083fe66b291b011e",
    "player": "10796bdc6bcb085694404d2ece17c719cb3f05b51840281cccd5e68d29c7e2d1",
    "team": "73ebde14cebabf0739f9660e67f4b1fe52aa9670895743552cd27d2160f53b3d",
    "two teammates": "cbcb58187dbc2b9c5e5c48c7624ced39cd4145644612de4d5701ff9097cca9cd",
    "two opponents": "3e5334338c2e23e6e00aeaa225a1d426f7d60fa2d156040ebe6f7f67467ababb",
    "halftime player line": "e47b2d224c27bfdf043c7b7c123371011a546be2a4f3722e8716c3f9fd27eefc",
    "halftime 2 player line": "f9896aa38455a34be0cbcdbd86e744c2343321914dcab763ea36b7e14175a89d",
}
if not build_choices.COIN_CARD_2026:                         # the coin toss card as v0.10 and v0.10.1 had it
    PINS["coin toss"] = (*PINS["coin toss"][:2], "adaeb596430811213753c1df36795ecafd48d4e264463dc4e4ba865d3b88fb5a")
    PINS_4_3["coin toss"] = "6b78ae6ab4d883972b8d37642155b2d4a94ebc19887a99003cb22257d102c1ae"

# the playoff race with seven rows, for a disc with the 14-team playoffs; the program's side of it is SEVEN
RACE, PIN_SEVEN = "playoff race", "1293ec9f067122eb93f9da0dad636e9384e3bcd9d6a62d106569debac5cce0dc"


def _outer_image():
    from . import nfl2k5_espn_wipes_boards as wipes
    return wipes._outer_image()


def _states(archive):
    rows = {}
    for name, (size, retail, applied) in PINS.items():
        outer, at = _place(name)
        entry = archive.entries[outer] if outer < len(archive.entries) else None
        if entry is None or entry.size < at + size:
            rows[name] = ("foreign", 0, b"")
            continue
        span = archive.read(entry.virtual_offset + at, size)
        digest = sha(span)
        rows[name] = ("retail" if digest == retail else "applied" if digest in (applied, PINS_4_3.get(name), PIN_SEVEN if name == RACE else None)
                      else "previous" if name == CARD and digest in _b811.SCENES else "foreign",
                      entry.virtual_offset + at, span)
    return rows


def _replay_name():
    """``0x54AC0`` in place: a replay that names no wipe also asks who carried the ball.

    Retail starts such a replay with the logo coin and leaves the coin's name at whoever an earlier replay named (a
    guard, after a fumble returned by the other side). The rewrite asks role 0, the last ball carrier of the replayed
    play, exactly as the replay scripts do. A play without a carrier keeps the old name. Same span, no new code.
    """
    base, out, labels, fixups = 0x54AC0, bytearray(), {}, []

    def code(text):
        out.extend(bytes.fromhex(text))

    def call(target):
        out.extend(b"\xe8" + struct.pack("<i", target - (base + len(out) + 5)))

    def branch(opcode, label):
        out.extend((opcode, 0))
        fixups.append((len(out), label))
    code("833d105eb20000")                        # a scripted camera has its own wipe
    branch(0x74, "plain")
    code("85c9 b9580ee600")
    branch(0x75, "start")
    code("c705e45db200cdcc4c3e c705e85db2000000803f c705d05db200d45db200")
    call(0x8B340)
    code("a1d05db200 c3")
    labels["plain"] = len(out)
    code("8b0d205eb200 85c9")                     # the wipe a script asked for
    branch(0x75, "clear")
    call(0x67970)                                 # the replayed play
    code("31d2 89c1")
    call(0xA89F0)                                 # role 0: its last ball carrier
    code("85c0")
    branch(0x74, "coin")
    code("a3245eb200")
    labels["coin"] = len(out)
    code("b9780ee600")
    labels["clear"] = len(out)
    code("31c0 a3205eb200")
    labels["start"] = len(out)
    call(0x8B3B0)
    code("a3d05db200 c7051c5eb20001000000 c3")
    for at, label in fixups:
        out[at - 1] = labels[label] - at
    require(len(out) <= 128 and all(0 <= labels[label] - at < 128 for at, label in fixups), "replay name code does not fit")
    return bytes(out.ljust(128, b"\x90"))


def _sentence_plate():
    """``0x1BD8C0`` in place: one near-black plate for every club, then, in the bytes that frees, the text's top edge.

    The second routine answers for the float-to-int call at 0x1BDADF (EBX is the overlay, its text at +0x230): 1 unit
    lower for two lines, 13 for a text that fits on one (the field takes about 44 characters).
    """
    out = bytearray(bytes.fromhex("b8 0f0b09f0 c3 9090"))
    require(len(out) == SENTENCE_TOP_VA - 0x1BD8C0, "sentence plate layout")

    def call(target):
        out.extend(b"\xe8" + struct.pack("<i", target - (0x1BD8C0 + len(out) + 5)))
    out += bytes.fromhex("ff742404")
    call(0x1BD680)
    out += bytes.fromhex("50 8d8b30020000")
    call(0x30A60)                                 # its length
    out += bytes.fromhex("83f82a 58 7703 83e80c 48 c20400")
    require(0x1BD8C0 + len(out) == _cards.MARK_AT, "the mark follows here")
    out += _cards._mark_code()[0]
    require(len(out) <= 96, "sentence plate code does not fit")
    return bytes(out.ljust(96, b"\x90"))



def _chart_box():
    """The charts' number, and in the rest of that function the lines of the two players' card."""
    at = _cards.LINE_VA - 0x112F00
    end = at + len(_cards.LINE_CODE)
    require(set(CHART_BOX[at:]) == {0xCC} and end <= len(CHART_BOX), "the two players' lines do not fit behind the charts' number")
    return CHART_BOX[:at] + _cards.LINE_CODE + CHART_BOX[end:]

SENTENCE_TOP_VA = 0x1BD8C8
# Stat tables (0x1BF210, every pop-up with rows of numbers): the light grey header row and the plates in club colours turn
# near-black, the black header text light grey, the numbers white.  0x1BEE90 answers for a row's plate, for every row alike.
TABLE_PLATE = bytes.fromhex("85c0 b80f0b09f0 c3 9090909090909090")
TABLE_HEADER_TEXT = bytes.fromhex("0fb6d0 c1e218 81cacec8c200 8d8c24a0000000 e8") + struct.pack("<i", 0x46B50 - 0x1BF43F) + \
    bytes.fromhex("33d2 90 e8") + struct.pack("<i", 0x46B60 - 0x1BF447)
# The number on a field of a chart: dark glass, a thin rim, bold white. Generated by tools/chart_box/build.py
CHART_BOX = bytes.fromhex(
    "8d4c240483e4f0ff71fc31d25589e557569653bb202411005181ecf80000008b018b790489f1898504ffffff8d8528ffffffffd38d8d08ffffffba40"
    "8d4f008d8528ffffffbbf0161100ffd38d8518ffffffb9e07aa90050b840ab02008d9508ffffff8d9d68ffffffffd0ddd8ba201c110096ffd289d9c1"
    "e81896b820690400ffd0b850f80e006a0759ffd089d992b8b0690400ffd066833f00743868180ca000d90569311100d8851cffffff5650d91c24ffb5"
    "18ffffff5753e85800000083c418d90569311100d8ad1cffffffd99d1cffffff681713100056ffb51cffffffffb518ffffffffb504ffffff53e82500"
    "000083c4188d65f0595b5e5f5d8d61fcc2080055b8901c0f0089e56a008b550c8b4d08ffd0c9c38d4c240483e4f0ff71fc5589e55756535183ec68d9"
    "41088b4104d95da08b19d9410c8b71108945a48b7914d95d9c5053e8b7ffffff89f0d1e8c1e0180de2dcd8008945948d0476d80d6d311100c1e802c1"
    "e01809f831ffd80d71311100894590d95d9858d9ee5aeb02ddd8d9459883ff01d80575311100d8e1d9c9d80d79311100d82d7d3111007510d9c9d825"
    "81311100d9c9d805853111008b4d9485ffd9c0b8e0bb0600d8c10f454d9083ec1431d247d9c2d8c3d9cad86d9cd9cbd86da0d9c9d95c2410d9c9d95c"
    "240cd9e8d95c2408d9c9d95c2404d91c24ffd083ff03d90589311100d9e87580ddd96a0c31c0598d55a8d955e489d7f3abd955d089d9d945a0c1e618"
    "b8701c0f0089536081ceffffff008b55a4897320d95dd8c745a846b6b33ed9459cd8258d311100c745bc9a99193fc743640300000083631400d95ddc"
    "d95de0ffd08d65f0595b5e5f5d8d61fcc30000484146b6b33e0000003f0000d040713daa3f000038416666663f9a99993fcdcc0c3f34332341cccccc"
    "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
    "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
)
# The messages of a challenge and of an injury (tools/message_cards) on the penalty's bar: the club's mark, which the game only
# enters for a penalty, or the league's shield for the booth; a tag, one large line, one under it.  In the place of the game's own
# three functions and three sentences, which nothing else reads.
MESSAGES = {
    "challenge_message": bytes.fromhex(
        "5356575589cfbdb073110085d274078b2c95d07ea900be681ee70085ff741bffb70401000089e0bea05dba0050ba8073110089f1"
        "e8b730f3ff58680000c04068f072110068985dba00e8050000005d5f5e5bc3bb784eba00b8a81ee70085ff0f8521010000b8d873"
        "1100e917010000902500730020006300680061006c006c0065006e006700650020007400680065002000720075006c0069006e00"
        "67000000520075006c0069006e00670020006f006e00200074006800650020006600690065006c00640000005200650076006900"
        "65007700000090909090909090909090887eafbeb28de38bafaddca3c0ccc583af8ad6caa0b7a7b1bbbbbba2a2c3cb8080808080"
        "80899090909090909090"),
    "ruling_message": bytes.fromhex(
        "5356575581ec0001000089cfbdc01ee700b8501fe70085d2750abd101fe700b85c1fe700bee41ee70085ff741a89e650ffb70401"
        "000089e050ba601fe70089f1e88b2ff3ff5858680000c0406800731100689c5dba00e8d8feffff81c4000100005d5f5e5bc350e8"
        "542ff7ff8b442408c7000100000089d9e8c32df7ff6a035885ff740c89fa89d9e8232ef7ff6a01588983180f00005a8b44240c89"
        "43086a408d4b4ce80896f1ff6a4089ea8d8bcc000000e8f995f1ff6a4089f28d8b3c020000e8ea95f1ffc743480e0000008b5424"
        "0889d9e82837f7ff89d9e8e137f7ffc20c00608db258f1ffff31dbb38085c0741d8b800c0100008a50028a3092662d3030d50a3c"
        "267307988a98f0731100c1e3046a0c5f0fbf060fbf561201d0d1f801d86689461289f529fd6689451229d829d86689066689043e"
        "464683ef0675d561c39090909090909090909090909090"),
    "injury_message": bytes.fromhex(
        "5357558b46388b781c8b463c0fb640358b348518274f006a20909090909090909090bbc46dba008d6b609089f289e9e87c92f1ff"
        "89d840406683382375f88d5002484848486683382075f8668320008db3a000000052555389e050bac878110089f1e8692bf3ff83"
        "c40cbdc46eba00bba05eba006800000041687077110068c06dba00b8e4781100e8d9fbffff5d5f5b5e81c40c020000c325007300"
        "2000250073002c0020004e006f002e00200025007300000049006e006a0075007200790000009090909090909090909090909090"),
}
# name: (address, SHA-256 of the retail bytes, replacement)
PROGRAM = {
    "replay_name": (0x54AC0, "7e1d26f187dda3d53c9d2ab49129a12ef746016923637ef9a52ad4f1607ed880", _replay_name()),
    "sentence_plate": (0x1BD8C0, "4457cfd8810e0451050115133cc65d6f4354c775b491b9f184e23aaaad386599", _sentence_plate()),
    "sentence_white": (0x1BDAA5, "e730af81f211343b9cc98711c306565a814b743627228dda86e1dbf25e7b7ac1", bytes.fromhex("81caffffff00")),
    "sentence_top": (0x1BDADF, "fa74f8f7ef0f87bf5c4de57ac5cef4141470ec552668880494b1ec5b431953a3",
                     b"\xe8" + struct.pack("<i", SENTENCE_TOP_VA - 0x1BDADF - 5)),
    "table_plate": (0x1BEE90, "70d07e9ffef689a0affb5c659ccceab4f7494f9eba19c2b9e37f54644eefbea6", TABLE_PLATE),
    "table_header_text": (0x1BF427, "fdf5b4d14f98acbec4a68d8bce3d6e6b7d131b2cee8345fdb2c1e140b16ebf18", TABLE_HEADER_TEXT),
    "table_text": (0x1BF459, "e730af81f211343b9cc98711c306565a814b743627228dda86e1dbf25e7b7ac1", bytes.fromhex("81caffffff00")),
    "chart_box": (0x112F00, "df27d10ca6f6156e409dec1bafab8bcd900714dab28761ec13dc18430fb4868d", _chart_box()),
    "challenge_message": (0x117310, "a0a22f9386f48a55455545d2f5d3e3d5262a9dbec47f34396c06389003dd994b", MESSAGES["challenge_message"]),
    "ruling_message": (0x117430, "7f18115f64fcabbc17a1c116fd7c0841404b222fa67de1821467dcdab2477dde", MESSAGES["ruling_message"]),
    "injury_message": (0x117830, "8ae4dcc05cbe83e372b71ee0dd1626623fd5883867b03593be5c2fc1b17739bc", MESSAGES["injury_message"]),
    "message_overturned": (0xE71EC0, "b245af35a8b498a7cc413a447914c78cc522410e7dd2a258a0566db47f8f1365",
                           _cards._utf16("Ruling overturned", 36) + _cards._utf16("After replay review", 44)),
    "message_stands": (0xE71F10, "720eb30885254840ed5028b5ae2d1cf5a9b274cf04dc8191afcbcee6bb604bb0", _cards._utf16("Ruling stands", 64)),
    # the game's table of pictures asks for "nflshield1"; the picture is called "nflShield1", and capitals count
    "shield_name": (0xE8600C, "d592ca00978f51efeef85f2ff03e6b26a3737d0a1aad25bc4be5b0e8845ab9de", _cards._utf16("nflShield1", 24)),
    "message_charged": (0xE71F60, "3ad9544dab279949d26749c982667ca228a7184f00bc6645489b2375d2e9aba5", _cards._utf16("%s are %scharged a timeout", 56)),
    **_cards.program(),
}
# Only with the 14-team playoffs: the playoff race lists seven clubs.  Without them these places keep the original's bytes.
SEVEN = {name: (va, sha(old), new) for name, (va, old, new) in _cards.RACE_SEVEN.items()}


class _Program:
    """The edits in the disc's own executable, with the digest of each section they touch."""

    def __init__(self, stream):
        import os
        from . import nfl2k5_scorebug_ingame as ingame, platform_compat as io
        self.fd, self.io = stream.fileno(), io
        entries, _ = ingame.layout.xc.parse_xdvdfs(self.fd, os.fstat(self.fd).st_size)
        start = entries["default.xbe"].byte_offset
        header = io.pread(self.fd, 0x1000, start)
        require(header[:4] == b"XBEH", "the disc has no readable default.xbe")
        base, count, table = (struct.unpack_from("<I", header, at)[0] for at in (0x104, 0x11C, 0x120))
        headers = io.pread(self.fd, 0x38 * count, start + table - base)
        self.parts, sections = {}, {}
        for name, (want, _retail, new) in (PROGRAM | SEVEN).items():
            for index in range(count):
                _flags, va, _virtual, raw, length = struct.unpack_from("<5I", headers, 0x38 * index)
                if va <= want and want + len(new) <= va + length:
                    if index not in sections:
                        at = start + table - base + 0x38 * index + 0x24
                        sections[index] = dict(at=start + raw, body=bytearray(io.pread(self.fd, length, start + raw)),
                                               digest_at=at, digest=io.pread(self.fd, 20, at))
                    self.parts[name] = (sections[index], want - va, len(new))
                    break
            else:
                raise EspnPanelError(f"{name}: not in the executable's data")
        from . import nfl2k5_playoffs14 as playoffs
        body, at, _size = self.parts["race_seeds"]                      # the same section as the seeding
        self.seeding = body, at + playoffs.SEED_FN_VA - SEVEN["race_seeds"][0], playoffs.SEED_FN_SIZE

    @staticmethod
    def _shared_call(name):
        """(offset, the plain call, the same call by way of modern numbers) in the cell both restyle, else None.
        Modern jersey numbers (12/23) writes number 00 through its own page, which passes every other text on to the same
        routine.  Only that one call from its fixed page counts as the plain one."""
        if name != "position_number":
            return None
        from . import nfl2k5_modern_numbers as numbers, nfl2k5_xbe_space as space
        va = PROGRAM[name][0]
        return next((site - va, plain, theirs) for _name, site, plain, theirs in numbers.list_sites(space.MODERN_NUMBERS_VA)
                    if va <= site < va + len(PROGRAM[name][2]))

    def _raw(self, name):
        section, at, size = self.parts[name]
        return bytes(section["body"][at:at + size])

    def bytes_of(self, name):
        now, shared = self._raw(name), self._shared_call(name)
        if shared and now[shared[0]:shared[0] + 5] == shared[2]:
            now = now[:shared[0]] + shared[1] + now[shared[0] + 5:]
        return now

    @staticmethod
    def _hashed(section):
        return hashlib.sha1(struct.pack("<I", len(section["body"])) + section["body"]).digest()

    def states(self):
        good = {id(part[0]): self._hashed(part[0]) == part[0]["digest"] for part in self.parts.values()}
        found = []
        for name, (_va, retail, new) in PROGRAM.items():
            now = self.bytes_of(name)
            state = "applied" if now == new else "retail" if sha(now) == retail else "previous" if _b811.PROGRAM.get(name) == sha(now) else "foreign"
            found.append(state if good[id(self.parts[name][0])] else "foreign")
        return found

    def race(self):
        """How many clubs the program puts on the playoff race: 6 (the original), 7, or None for anything else."""
        kinds = {6 if sha(self.bytes_of(name)) == retail else 7 if self.bytes_of(name) == new else None
                 for name, (_va, retail, new) in SEVEN.items()}
        return kinds.pop() if len(kinds) == 1 else None

    def fourteen_teams(self):
        """Whether the disc plays the 14-team playoffs (nfl2k5_playoffs14: its seeding knows the seventh place)."""
        from . import nfl2k5_playoffs14 as playoffs
        section, at, size = self.seeding
        return bytes(section["body"][at:at + size]) == playoffs.seed_fn_bytes()

    def write(self, name, data):
        section, at, size = self.parts[name]
        require(len(data) == size, f"{name}: wrong size")
        shared = self._shared_call(name)
        if shared and self._raw(name)[shared[0]:shared[0] + 5] == shared[2] and data[shared[0]:shared[0] + 5] == shared[1]:
            data = data[:shared[0]] + shared[2] + data[shared[0] + 5:]        # modern numbers stays installed
        section["body"][at:at + size] = data
        section["digest"] = self._hashed(section)
        for value, where in ((data, section["at"] + at), (section["digest"], section["digest_at"])):
            require(self.io.pwrite(self.fd, value, where) == len(value) and self.io.pread(self.fd, len(value), where) == value,
                    f"{name}: did not read back")


def _overall(values):
    """One word for all of them; "previous", a part as v0.10 and v0.10.1 had it, makes a disc "mixed": it is brought up to date."""
    values = {"mixed" if value == "previous" else value for value in values}
    return "foreign" if "foreign" in values else values.pop() if len(values) == 1 else "mixed"


def program_status(payload):
    """The pop-ups' part of an executable: retail, applied, previous (v0.10 and v0.10.1), mixed or foreign (image_status reads
    the disc with the scenes)."""
    from .nfl2k5_cave_oracle import XbeImage
    image, found = XbeImage(payload), []
    for name, (va, retail, new) in PROGRAM.items():
        now, shared = image.read(va, len(new)), _Program._shared_call(name)
        if shared and now[shared[0]:shared[0] + 5] == shared[2]:
            now = now[:shared[0]] + shared[1] + now[shared[0] + 5:]
        found.append("applied" if now == new else "retail" if sha(now) == retail else "previous" if _b811.PROGRAM.get(name) == sha(now) else "foreign")
    return "previous" if set(found) == {"applied", "previous"} else _overall(found)


def image_status(path):
    """retail / applied / mixed / foreign over both scenes and the program edits."""
    with _outer_image()(path) as archive:
        scenes = _states(archive)
    with open(path, "rb") as stream:
        program = _Program(stream)
    states = [row[0] for row in scenes.values()] + program.states()
    if program.race() is None:
        states.append("foreign")
    elif program.race() == 7:                                # its drawing belongs to it
        states.append("applied" if _rows(scenes) == 7 else "mixed")
    elif _rows(scenes) == 7:
        states.append("mixed")
    return "mixed" if {"mixed", "previous"} & set(states) and "foreign" not in states else _overall(states)


def _rows(scenes):
    """How many clubs the disc's drawing of the playoff race has room for."""
    return 7 if sha(scenes[RACE][2]) == PIN_SEVEN else 6


def _change(path, wanted, spans, program_bytes, progress, wants):
    """Bring both scenes and the program to ``wanted``; anything unexpected refuses before the first byte is written."""
    say = progress or (lambda message, done, total: None)
    other = "retail" if wanted == "applied" else "applied"
    rows, written = [], []
    with open(path, "r+b") as stream, _outer_image()(path, writable=True) as archive:
        program, states = _Program(stream), _states(archive)
        found = {name: row[0] for name, row in states.items()}
        require("foreign" not in (*program.states(), *found.values()) and program.race() is not None,
                "the player panel and team line are neither the original nor this restyle; rebuild from a supported source")
        plan = [(name, at, before, spans(name, before, states)) for name, (state, at, before) in states.items() if state in (other, "previous")]
        for name, _at, before, after in plan:
            want = _b811.SCENES[sha(before)][0] if wanted == "applied" and states[name][0] == "previous" else wants[name]
            require(len(after) == len(before) and sha(after) == want,
                    f"{name}: the new scene differs from its pin")
        old = {name: program.bytes_of(name) for name in program.parts}
        if wanted == "applied":                              # as many clubs as the drawing that is there, or comes now, has room for
            coming = {name: after for name, _at, _before, after in plan}.get(RACE, states[RACE][2])
            program_bytes = program_bytes | {name: new if sha(coming) == PIN_SEVEN else _cards.RACE_SEVEN[name][1]
                                             for name, (_va, _retail, new) in SEVEN.items()}
        try:
            for index, (name, at, before, after) in enumerate(plan):
                say(f"ESPN 2026 {name} panel", index, len(plan))
                written.append((at, before))
                require(archive.write(at, after) == len(after) and archive.read(at, len(after)) == after, f"{name}: read-back differs")
                rows.append(dict(panel=name, scene=_spec(name)["scene"], outer=_place(name)[0], offset=_place(name)[1], size=len(after),
                                 changed_bytes=sum(a != b for a, b in zip(before, after))))
            for name, data in program_bytes.items():
                if data != old[name]:
                    program.write(name, data)
        except BaseException:
            for at, before in reversed(written):
                archive.write(at, before)
            for name, data in old.items():
                if program.bytes_of(name) != data:
                    program.write(name, data)
            raise
    state = image_status(path)
    require(state == wanted, "the ESPN 2026 panels failed their read-back")
    return dict(label=LABEL, state=state, panels=rows,
                program_edits=[dict(name=name, va=hex(va), changed=program_bytes[name] != old[name]) for name, (va, _retail, _new) in (PROGRAM | SEVEN).items()],
                playoff_race_clubs=_race_clubs(path), new_code_bytes=0, archive_growth=0, memory_growth=0)


def _race_clubs(path):
    with open(path, "rb") as stream:
        return _Program(stream).race()


def is_widescreen(path):
    """Whether the disc's own program already draws for 16:9, whatever this build was asked to change."""
    import os
    from . import nfl2k5_scorebug_ingame as ingame, nfl2k5_widescreen as widescreen, platform_compat as io
    with open(path, "rb") as stream:
        entries, _ = ingame.layout.xc.parse_xdvdfs(stream.fileno(), os.fstat(stream.fileno()).st_size)
        entry = entries["default.xbe"]
        return widescreen.applied_aspect(io.pread(stream.fileno(), entry.size, entry.byte_offset)) is not None


def apply_to_image(target, *, progress=None, widescreen=True):
    """Build only: ``target`` is the caller's own output copy.  ``widescreen``: whether it is a 16:9 disc.  The playoff race
    lists seven clubs on a disc with the 14-team playoffs (the season's step comes before this one), else the original's six."""
    with open(target, "rb") as stream:
        seven = _Program(stream).fourteen_teams()

    def spans(name, before, states):
        if states[name][0] == "previous":                    # the coin toss of v0.10 and v0.10.1, brought up to date in place
            return _b811.renewed(before)                     # for the shape of picture it was drawn for
        if name not in WHOLE:
            return compile_scene(name, before, wide=widescreen)
        return compile_scene(name, before, states["coin toss"][2], widescreen, seven)
    return _change(target, "applied", spans,
                   {name: new for name, (_va, _retail, new) in PROGRAM.items()}, progress,
                   {name: row[2] if widescreen else PINS_4_3.get(name, row[2]) for name, row in PINS.items()} | ({RACE: PIN_SEVEN} if seven else {}))


def revert_image(target, retail_source, *, progress=None):
    """Exact restore from a retail source."""
    with _outer_image()(retail_source) as archive, open(retail_source, "rb") as stream:
        retail, source = _states(archive), _Program(stream)
    require(set(source.states()) == {"retail"}, "the source does not hold the original program")
    require(all(row[0] == "retail" for row in retail.values()), "the source does not hold the original panels")
    return _change(target, "retail", lambda name, _before, _states: retail[name][2],
                   {name: source.bytes_of(name) for name in source.parts}, progress,
                   {name: row[1] for name, row in PINS.items()})
