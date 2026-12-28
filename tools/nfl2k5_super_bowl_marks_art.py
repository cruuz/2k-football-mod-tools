#!/usr/bin/env python3
"""sb1: the wall art of the franchise Super Bowl hosts.

The Super Bowl logos come from ``data/nfl2k5_super_bowl_logos/super_bowl``; nothing here draws one. That folder's
SOURCES.txt says which files are real and which are the mod's own designs until the NFL reveals the real logo. This
tool lays those files, the NFL shield and plain panels in the host's colours out on the surfaces each host building has.

    python3 tools/nfl2k5_super_bowl_marks_art.py [--out data/nfl2k5_super_bowl_fields] [--check]

To swap in a revealed logo: replace the PNG, run this tool, then ``tools/nfl2k5_super_bowl_logo_set.py``.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import nfl2k5_super_bowl_walls_art as wa  # noqa: E402

OUT = ROOT / "data/nfl2k5_super_bowl_fields"
LOGOS = ROOT / "data/nfl2k5_super_bowl_logos/super_bowl"
WHITE = (255, 255, 255)

def rgba(size):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def gradient(size, top, bottom):
    w, h = size
    t = np.linspace(0.0, 1.0, max(2, h))[:h, None]
    rgb = np.asarray(top, float) * (1 - t) + np.asarray(bottom, float) * t
    a = np.full((h, w, 4), 255, np.uint8)
    a[..., :3] = np.rint(rgb).astype(np.uint8)[:, None, :]
    return Image.fromarray(a, "RGBA")


def bar(im, box, colour):
    im.paste(colour + (255,), tuple(int(v) for v in box))


def bbox_crop(im, pad=4):
    box = im.getchannel("A").point(lambda v: 255 * (v > 4)).getbbox()
    x0, y0, x1, y1 = box
    return im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)))


# --- franchise host dressing (the host building's club surfaces become Super Bowl surfaces) ------------------------

BANNER_BOXES = {
    ("h41", "banner_home_team"): [(4, 1, 125, 62), (4, 65, 125, 126)],
    ("h41", "banner_away_team"): [(4, 1, 125, 62), (4, 65, 125, 126)],
    ("h41", "banner_home_player"): [(4, 1, 125, 62), (132, 1, 253, 62), (4, 65, 125, 126), (132, 65, 253, 126)],
    ("h44", "banner_home_team"): [(5, 2, 123, 62), (5, 66, 123, 126)],
    ("h44", "banner_away_team"): [(5, 2, 123, 62), (5, 66, 123, 126)],
    ("h44", "banner_home_player"): [(5, 2, 123, 62), (133, 2, 252, 62), (5, 66, 123, 126), (133, 66, 251, 126)],
}
#: the hosts of LXVI to LXX hang the same cloths
LATER_CODES = ("h45", "h46", "h47", "h49", "h40")
BANNER_BOXES.update({(code, material): BANNER_BOXES[("h44", material)] for code in LATER_CODES
                     for material in ("banner_home_team", "banner_away_team", "banner_home_player")})
#: The four classic hosts (h41, h47, h49, h40) carry two lists in one: the surfaces of the 2004 building, and those of the
#: rebuilt one ("bk_": the board kit's field wall, wall corners and boards), whose old walls and banners nothing draws.
#: A layout (style, metres wide, metres high, repeats) is drawn in real proportions and then squeezed to the sheet.
HOST_SURFACES = {
    "h42": ("LXII", {"mb_wall": (256, 32, "wall"), "LIGHT_mb_ribbon": (512, 64, "rows"),
                     "LIGHT_mb_halo": (512, 256, "halo"), "LIGHT_mb_column": (64, 256, "column"),
                     "LIGHT_mb_edge": (128, 64, "plate")}),
    "h43": ("LXIII", {"ag_wall": (512, 32, "wall"), "LIGHT_ag_ribbon": (512, 32, "rows"),
                      "LIGHT_ag_mesh": (256, 64, "ribbon"), "LIGHT_ag_board_panel": (128, 128, "board"),
                      "LIGHT_ag_tunnel": (128, 64, [((0, 0, 128, 31), "plate")]),
                      "ag_lanai_signs": (256, 128, [((0, 64, 64, 128), "plate")])}),
    "h41": ("LXIV", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                                  "banner_home_player": (256, 128, "banner"), "wall05": (256, 256, "bands"),
                                  "exitbanner": (128, 128, "plate"),
                      "bk_wallart": (1024, 128, [((0, 0, 1024, 64), ("run", 50.0, 1.4, 3)), ((0, 64, 1024, 128), ("run", 66.0, 1.4, 4))]),
                      "bk_wallcorner": (16, 64, "panel"),
                      "bk_boards": (512, 256, [((0, 38, 152, 72), "letters"), ((326, 38, 510, 72), "letters"),
                                               ((168, 78, 332, 142), "plate"), ((340, 78, 419, 254), "stack"),
                                               ((424, 120, 503, 254), "stack")])}),
    "h44": ("LXV", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"), "att_wall": (256, 32, "wall"),
                    "LIGHT_att_ribbon": (512, 64, "rows"), "LIGHT_att_screen": (64, 64, "plate"),
                    "LIGHT_att_red": (512, 32, [((195, 0, 317, 32), "plate")])}),
    "h45": ("LXVI", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"),
                     "hr_wall": (512, 64, "wall"), "LIGHT_hr_ribbon": (256, 16, "words"), "hr_cover": (64, 32, "plate"),
                     "LIGHT_hr_board_panel": (64, 128, [((0, 0, 64, 21), "plain"), ((0, 61, 64, 110), "plate")])}),
    "h46": ("LXVII", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"),
                      "sf_wall": (512, 16, "words"), "sf_wall_front": (256, 16, "words"),
                      "LIGHT_sf_ribbon": (256, 16, "words"), "sf_redzone": (512, 64, [((28, 0, 484, 61), "words")]),
                      "sf_beer": (512, 32, [((0, 0, 147, 32), "wall"), ((378, 0, 512, 32), "wall")]),
                      "sf_ramp": (256, 64, "ramp"), "LIGHT_sf_north_right": (64, 64, "plate"),
                      "sf_north_wall": (256, 128, [((10, 46, 250, 72), "words")])}),
    "h47": ("LXVIII", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"), "swall3": (128, 128, "sign"),
                       "bk_wallart": (1024, 128, [((0, 0, 1024, 64), ("panels", 50.0, 2.7, 4)), ((0, 64, 1024, 128), ("panels", 72.0, 2.7, 6))]),
                       "bk_wallcorner": (16, 64, "panel"),
                       "corp_temp_adbanner01": (128, 128, [((x, y, x + 64, y + 32), "plate") for y in (0, 32, 64) for x in (0, 64)]),
                       "corp_temp_adbanner02": (128, 128, [((64, 64, 128, 96), "plate"), ((64, 96, 128, 128), "plate")]),
                       "LIGHT_vip2": (128, 128, [((68, 105, 94, 128), "plate")]),
                       "lambert48": (128, 128, [((0, 88, 128, 107), ("tags", 19.1, 1.8, 2)), ((0, 107, 128, 128), ("band", 24.7, 4.6, 2))]),
                       "lambert42": (64, 64, [((0, 42, 23, 64), "plate")]),       # the clock stands right of it
                       "new_orleans3_lambert17": (128, 128, "stack"),
                       "new_orleans3_lambert26": (128, 128, [((0, 0, 28, 24), "shield"), ((49, 0, 77, 24), "shield")]),
                       "new_orleans3_lambert39": (128, 128, [((0, 18, 128, 42), ("run", 24.2, 4.6, 1))])}),
    "h49": ("LXIX", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"), "container_top__2": (128, 128, [((0, 0, 64, 128), "stack"), ((64, 0, 128, 128), "stack")]),
                     "bk_wallart": (1024, 128, [((0, 0, 1024, 64), ("run", 50.0, 2.1, 2)), ((0, 64, 1024, 128), ("run", 64.0, 2.1, 2))]),
                     "bk_wallcorner": (16, 64, "panel"),
                     "corpwall2": (64, 64, [((0, 0, 38, 32), ("tags", 4.5, 2.3, 1)), ((0, 33, 64, 48), ("tags", 10.1, 1.7, 1))]),
                     # the upper deck's two cloth strips (their rails stay; some sections show them mirrored, so stars only), a shop sign
                     "coveshops": (256, 256, [((0, 124, 256, 147), ("stars", 14.0, 1.15, 6)), ((0, 162, 256, 183), ("stars", 14.0, 1.15, 6)),
                                              ((34, 64, 220, 109), "letters")]),
                     "lambert69": (64, 64, [((0, 22, 64, 43), ("tags", 5.3, 1.7, 1))])}),
    "h40": ("LXX", {"banner_home_team": (128, 128, "banner"), "banner_away_team": (128, 128, "banner"),
                    "banner_home_player": (256, 128, "banner"), "texanswall01": (256, 256, "stack"),
                    "bk_wallart": (1024, 128, [((0, 0, 1024, 64), ("run", 48.0, 2.4, 2)), ((0, 64, 1024, 128), ("run", 60.0, 2.4, 2))]),
                    "bk_wallcorner": (16, 64, "panel"),
                    "tunnelcover01": (128, 128, [((1, 0, 97, 128), "stack")]),
                    "texscore01": (256, 256, [((0, 0, 91, 116), "stack"), ((91, 0, 183, 116), "stack"),
                                              ((183, 0, 256, 43), "plate")]),
                    "texscore02": (256, 256, [((3, 115, 163, 144), "wall"), ((168, 73, 254, 96), ("stars", 3.2, 0.8, 3)),
                                              ((193, 175, 256, 201), "plate"), ((3, 234, 254, 254), "wall"),
                                              ((3, 204, 254, 232), ("run", 8.5, 0.8, 1)),
                                              ((168, 1, 254, 24), "letters"), ((168, 26, 254, 48), "wall"),
                                              ((168, 50, 254, 72), "letters"), ((168, 98, 254, 114), "letters"), ((168, 116, 254, 143), "wall"),
                                              ((168, 148, 254, 171), "letters")])}),
}
HOST_SCALE = 4
#: panel colours from each logo: (dark top, dark bottom), (light top, light bottom), trim
THEMES = {
    "h42": (((15, 92, 68), (6, 46, 38)), ((255, 246, 228), (255, 222, 178)), (255, 138, 60)),
    "h43": (((14, 58, 110), (7, 26, 61)), ((240, 252, 254), (176, 232, 238)), (255, 79, 147)),
    "h41": (((32, 48, 92), (14, 22, 44)), ((255, 246, 222), (253, 210, 134)), (200, 32, 47)),
    "h44": (((44, 42, 128), (16, 20, 64)), ((248, 250, 255), (196, 206, 240)), (61, 91, 255)),
    "h45": (((12, 74, 96), (6, 30, 52)), ((246, 254, 254), (186, 232, 230)), (255, 122, 89)),
    "h46": (((108, 36, 44), (46, 16, 34)), ((255, 246, 232), (250, 212, 170)), (242, 120, 46)),
    "h47": (((66, 32, 104), (28, 14, 52)), ((252, 248, 255), (222, 208, 240)), (212, 170, 60)),
    "h49": (((16, 66, 92), (8, 24, 44)), ((248, 252, 255), (196, 222, 236)), (226, 74, 58)),
    "h40": (((26, 42, 98), (10, 16, 42)), ((248, 250, 255), (198, 210, 238)), (228, 62, 74)),
}
#: dark screen boxes the host models keep (the game's digits are drawn over them: the Halo's graphics panels and the
#: Allegiant board); measured on the finished host bundles, kept near-black here
KEEP_DARK = {("h42", "LIGHT_mb_halo"): [(146, 15, 366, 78), (0, 125, 512, 131)], ("h43", "LIGHT_ag_board_panel"): [(8, 18, 120, 64)]}


def _shield_img():
    with Image.open(ROOT / "data/nfl2k5_espn25_fields/row45/center_logo.png") as im:
        return bbox_crop(im.convert("RGBA"), 0)


def event_logo(event):
    with Image.open(LOGOS / f"{event}.png") as im:
        return bbox_crop(im.convert("RGBA"), 0)


def _panel(W, H, theme, light=False):
    out = gradient((W, H), *theme[1 if light else 0])
    trim = max(2, H // 14)
    bar(out, (0, 0, W, trim), theme[2])
    bar(out, (0, H - trim, W, H), theme[2])
    return out


def _band(W, H, mark, shield, theme, light=False):
    """The logo and the shield in turn along the surface, an exact number of times so the texture wraps cleanly."""
    out = _panel(W, H, theme, light)
    logo, nfl = wa.fit(mark, W, H * 0.80), wa.fit(shield, W, H * 0.66)
    gap = H * 0.55
    n = max(1, int(W // (logo.width + nfl.width + 2 * gap)))
    step = W / n
    for k in range(n):
        wa.paste_c(out, logo, step * (k + 0.30), H / 2)
        wa.paste_c(out, nfl, step * (k + 0.79), H / 2)
    return out


def _words(W, H, mark, shield, theme, event, light=False):
    """A ribbon: the logo, SUPER BOWL and the numerals in large letters, the shield, a whole number of times."""
    out = _panel(W, H, theme, light)
    ink = theme[0][1] if light else WHITE
    logo, nfl = wa.fit(mark, W, H * 0.80), wa.fit(shield, W, H * 0.66)
    lettering = wa.solid(wa.text_mask(f"SUPER BOWL {event}", 200, wa.COND, 0.05), ink)
    room = 1.2 * H                                                    # the three gaps
    text = wa.fit(lettering, W - logo.width - nfl.width - room, H * 0.54)   # a short sign takes smaller letters
    n = max(1, int(W // (logo.width + text.width + nfl.width + room)))
    step = W / n
    gap = (step - logo.width - text.width - nfl.width) / 3
    for k in range(n):
        x = k * step + gap / 2
        for part in (logo, text, nfl):
            wa.paste_c(out, part, x + part.width / 2, H / 2)
            x += part.width + gap
    return out


def _draw_plate(W, H, mark, theme):
    out = _panel(W, H, theme)
    wa.paste_c(out, wa.fit(mark, W * 0.90, H * 0.74), W / 2, H / 2)
    return out


def _run(W, H, mark, shield, theme, event, n):
    """The rebuilt stadiums' long field wall: the logo, SUPER BOWL and the numerals in tall wide letters, the shield,
    ``n`` times. Letters are 60 percent of the wall's height, as on the real walls."""
    out = _panel(W, H, theme)
    logo, nfl = wa.fit(mark, W, H * 0.80), wa.fit(shield, W, H * 0.68)
    lettering = wa.solid(wa.text_mask(f"SUPER BOWL {event}", 200, wa.BLACK, 0.06), WHITE)
    step = W / n
    text = wa.fit(lettering, step - logo.width - nfl.width - 1.4 * H, H * 0.60)
    gap = (step - logo.width - text.width - nfl.width) / 3
    for k in range(n):
        x = k * step + gap / 2
        for part in (logo, text, nfl):
            wa.paste_c(out, part, x + part.width / 2, H / 2)
            x += part.width + gap
    return out


def _panels(W, H, mark, shield, theme, event, n):
    """The Superdome's wall is cut by doors into panels of ten metres: lettering and logo with shields in turn."""
    out = _panel(W, H, theme)
    step = W / n
    text = wa.fit(wa.solid(wa.text_mask(f"SUPER BOWL {event}", 200, wa.COND, 0.03), WHITE), step * 0.76, H * 0.62)
    logo, nfl = wa.fit(mark, W, H * 0.80), wa.fit(shield, W, H * 0.62)
    for k in range(n):
        x = step * (k + 0.5)
        if k % 2:
            wa.paste_c(out, text, x, H / 2)
        else:
            wa.paste_c(out, logo, x, H / 2)
            for side in (-1, 1):
                wa.paste_c(out, nfl, x + side * step * 0.30, H / 2)
    return out


def _tags(W, H, shield, theme, event, n):
    """Small strips: the numerals and the shield, all that a sheet of 64 pixels can carry."""
    out = _panel(W, H, theme)
    step = W / n
    text = wa.fit(wa.solid(wa.text_mask(event, 200, wa.BLACK, 0.05), WHITE), step * 0.62, H * 0.62)
    nfl = wa.fit(shield, W, H * 0.72)
    gap = (step - text.width - nfl.width) / 3
    for k in range(n):
        wa.paste_c(out, text, k * step + gap + text.width / 2, H / 2)
        wa.paste_c(out, nfl, (k + 1) * step - gap - nfl.width / 2, H / 2)
    return out


def _stars(W, H, theme, n):
    """Strips that some sections of a stadium show mirrored: stars read the same both ways, letters and logos do not.
    The first star stands 34/256 in, so that no section of Tampa's strip begins or ends inside a star."""
    out = _panel(W, H, theme)
    step, big = W / n, H * 0.27
    d = ImageDraw.Draw(out)
    for k in range(n):
        x, y = (k + 0.5) * step if n < 6 else (34 / 256 * W + k * step) % W, H * 0.52
        d.polygon([(x + math.sin(math.pi * q / 5) * (big if q % 2 == 0 else big * 0.42),
                    y - math.cos(math.pi * q / 5) * (big if q % 2 == 0 else big * 0.42)) for q in range(10)], fill=WHITE)
    return out


def _cloth(w, h, k, mark, shield, theme):
    out = gradient((w, h), *theme[1 if k % 2 else 0])
    out = wa.apply_shade(out, wa.cloth_shade(w, h, seed=k, folds=3))
    if k % 4 == 2:
        wa.paste_c(out, wa.fit(shield, w * 0.60, h * 0.76), w / 2, h / 2)
    else:
        wa.paste_c(out, wa.fit(mark, w * 0.88, h * 0.86), w / 2, h / 2)
    return out


def host_surface(code, material, mark, shield):
    """(picture, alpha mode). A list of (box, layout) paints only those boxes ("boxes": clear pixels keep the
    stadium's own bytes, such as sponsors, clocks and names of honour)."""
    w, h, layout = HOST_SURFACES[code][1][material]
    if isinstance(layout, list):
        out = rgba((w, h))
        for (x0, y0, x1, y1), one in layout:
            assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, (code, material)
            out.paste(_draw(code, material, x1 - x0, y1 - y0, one, mark, shield)[0], (x0, y0))
        return out, "boxes"
    return _draw(code, material, w, h, layout, mark, shield)


def _draw(code, material, w, h, layout, mark, shield):
    theme = THEMES[code]
    S = HOST_SCALE
    W, H = w * S, h * S
    event = HOST_SURFACES[code][0]
    if isinstance(layout, tuple):
        style, wide, high, n = layout
        W = round(H * wide / high)
        out = {"run": lambda: _run(W, H, mark, shield, theme, event, n),
               "panels": lambda: _panels(W, H, mark, shield, theme, event, n),
               "stars": lambda: _stars(W, H, theme, n),
               "tags": lambda: _tags(W, H, shield, theme, event, n),
               "band": lambda: _band(W, H, mark, shield, theme)}[style]()
    elif layout == "banner":
        out = rgba((W, H))
        for k, (x0, y0, x1, y1) in enumerate(BANNER_BOXES[(code, material)]):
            piece = _cloth((x1 - x0) * S, (y1 - y0) * S, k + (1 if material == "banner_away_team" else 0), mark, shield,
                           theme)
            out.alpha_composite(piece, (x0 * S, y0 * S))
    elif layout == "words":
        out = _words(W, H, mark, shield, theme, HOST_SURFACES[code][0])
    elif layout in ("wall", "ribbon"):
        out = _band(W, H, mark, shield, theme)
    elif layout == "halo":
        out = rgba((W, H))
        top = _panel(W, H // 2, theme)
        # the digits' dark box sits in the middle (KEEP_DARK): a logo on each side of it
        for x in (0.143, 0.857):
            wa.paste_c(top, wa.fit(mark, W * 0.25, H * 0.40), W * x, H * 0.25)
        out.alpha_composite(top, (0, 0))
        out.alpha_composite(_band(W, H // 2, mark, shield, theme, light=True), (0, H // 2))
    elif layout == "bands":
        out = rgba((W, H))
        for k in range(4):
            out.alpha_composite(_band(W, H // 4, mark, shield, theme, light=bool(k % 2)), (0, k * H // 4))
    elif layout == "rows":
        out = rgba((W, H))
        for k in range(2):
            out.alpha_composite(_words(W, H // 2, mark, shield, theme, HOST_SURFACES[code][0], light=bool(k)), (0, k * H // 2))
    elif layout == "column":      # its lower third stands behind the crowd
        out = gradient((W, H), *theme[0])
        wa.paste_c(out, wa.fit(mark, W * 0.92, H * 0.30), W / 2, H * 0.17)
        words = wa.solid(wa.text_mask("SUPER BOWL", 200, wa.COND, 0.05), WHITE).rotate(90, expand=True)
        wa.paste_c(out, wa.fit(words, W * 0.46, H * 0.40), W / 2, H * 0.52)
        wa.paste_c(out, wa.fit(shield, W * 0.62, H * 0.18), W / 2, H * 0.84)
    elif layout == "board":
        out = gradient((W, H), (30, 32, 38), (10, 10, 14))
        out.alpha_composite(gradient((W, H - int(H * 0.54)), *theme[1]), (0, int(H * 0.54)))
        wa.paste_c(out, wa.fit(mark, W * 0.62, H * 0.42), W * 0.36, H * 0.77)
        wa.paste_c(out, wa.fit(shield, W * 0.26, H * 0.34), W * 0.84, H * 0.77)
    elif layout == "plain":
        out = gradient((W, H), *theme[0])
    elif layout == "ramp":        # State Farm's slopes show the sheet's right half; spectators hide the foot of a tall logo
        out = gradient((W, H), *theme[0])
        numerals = wa.solid(wa.text_mask(HOST_SURFACES[code][0], 200, wa.COND, 0.05), WHITE)
        wa.paste_c(out, wa.fit(numerals, W * 0.36, H * 0.46), W * 0.69, H * 0.55)
    elif layout == "plate":
        out = _draw_plate(W, H, mark, theme)
    elif layout == "panel":
        out = _panel(W, H, theme)
    elif layout == "letters":
        out = _panel(W, H, theme)
        wa.paste_c(out, wa.fit(wa.solid(wa.text_mask(f"SUPER BOWL {event}", 200, wa.COND, 0.04), WHITE), W * 0.90, H * 0.60), W / 2, H / 2)
    elif layout == "shield":
        out = gradient((W, H), *theme[0])
        wa.paste_c(out, wa.fit(shield, W * 0.84, H * 0.84), W / 2, H / 2)
    elif layout == "sign":       # the Superdome's wall sign, its strip and the two emblems under it
        out = Image.new("RGBA", (W, H), (10, 10, 12, 255))
        out.alpha_composite(_panel(W, int(H * 0.48), theme), (0, 0))
        wa.paste_c(out, wa.fit(mark, W * 0.86, H * 0.38), W / 2, H * 0.24)
        for x in (0.25, 0.75):
            wa.paste_c(out, wa.fit(shield, W * 0.40, H * 0.36), W * x, H * 0.81)
    elif layout == "stack":
        out = _panel(W, H, theme)
        wa.paste_c(out, wa.fit(mark, W * 0.80, H * 0.40), W / 2, H * 0.31)
        wa.paste_c(out, wa.fit(shield, W * 0.50, H * 0.32), W / 2, H * 0.73)
    else:
        raise ValueError(layout)
    for x0, y0, x1, y1 in KEEP_DARK.get((code, material), ()):
        bar(out, (x0 * S, y0 * S, x1 * S, y1 * S), (12, 12, 14))
    out = out.resize((w, h), Image.LANCZOS)
    if layout != "banner":
        a = np.asarray(out).copy()
        a[..., 3] = 255
        out = Image.fromarray(a, "RGBA")
    return out, ("source" if layout == "banner" else "opaque")


# --- output --------------------------------------------------------------------------------------------------------

def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def build(out=OUT):
    """{relative file: PNG bytes} and the manifest. The Anniversary rows and their marks are measured data and finished
    cuts of real logo files: they pass through as they are, only the host surfaces are drawn here."""
    files = {}
    old = json.loads((out / "manifest.json").read_text())
    doc = {k: old[k] for k in ("schema", "note", "rows", "marks", "moments") if k in old}
    shield = _shield_img()
    hosts = {}
    for code, (event, surfaces) in HOST_SURFACES.items():
        mark = event_logo(event)
        hosts[code] = {}
        for material in surfaces:
            im, alpha = host_surface(code, material, mark, shield)
            rel = f"hosts/{code}/{material}.png"
            files[rel] = png_bytes(im)
            hosts[code][material] = dict(file=rel, size=list(im.size), alpha=alpha,
                                         sha256=hashlib.sha256(files[rel]).hexdigest())
    doc["host_dressing"] = hosts
    moments = doc.pop("moments", None)
    doc["host_logos"] = {code: dict(event=event, sha256=hashlib.sha256((LOGOS / f"{event}.png").read_bytes()).hexdigest())
                         for code, (event, _s) in HOST_SURFACES.items()}
    if moments is not None:
        doc["moments"] = moments
    return files, doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="fail when the shipped files differ from a fresh render")
    args = ap.parse_args(argv)
    files, doc = build(args.out)
    manifest = (json.dumps(doc, indent=1) + "\n").encode()
    if args.check:
        bad = [rel for rel, raw in files.items() if not (args.out / rel).is_file()
               or (args.out / rel).read_bytes() != raw]
        if (args.out / "manifest.json").read_bytes() != manifest:
            bad.append("manifest.json")
        print(json.dumps(dict(check="differs" if bad else "same", files=bad)))
        return 1 if bad else 0
    for rel, raw in files.items():
        p = args.out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    (args.out / "manifest.json").write_bytes(manifest)
    print(json.dumps(dict(written=len(files), out=str(args.out))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
