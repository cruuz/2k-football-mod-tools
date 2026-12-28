"""Club colours of the menus' glow and holder, and which club takes its second colour when two are too close.

Writes bar_colors.h.  First colours = the scorebar's own measured table (data/nfl2k5_scorebug_sprite/onair_2026.json).
The scorebar has no rule for pairs, every club always has its one colour. Neither has ESPN, as far as measured: Giants at
Rams are two blues, Commanders at 49ers two reds; only Seattle was green at home against Dallas. A club keeps its scorebar colour; this rule is
ours, for boxes that show two clubs (12/24): both ends are measured, and below the
distance NEAR the visitor takes the second colour of his own club: his next official colour, else his silver, else his white.
The home club always keeps its first colour. A second colour is always one of the club's official colours (team_accents.json), never black, and stands apart from the
other club's first colour. Run without arguments; it prints every pair that changes."""
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_scorebug_teams as t  # noqa: E402

NEAR = .115            # OKLab. Commanders and Cardinals, two reds, are .114; the first pair above it is Ravens and Cowboys
STEEL = ("PIT",)       # the steel grey of their mark, missing in team_accents.json; white is too close to the Saints
SILVER, WHITE = ("#C3CAD2", "#747B84"), ("#FFFFFF", "#787878")      # light and holder; white as the Raiders have it on the scorebar
APART = .14            # a second colour has to be clearly another one
MEASURED = {"SEA": "#30DA7E",          # seen on air
            "NO": "#B6A172"}           # the Saints have gold and white only, and white is the Raiders: their old gold, as on their holder


# Their own deep green, 400/256 as bright (band_colors.h; the walls' value, 9f9240997). The scorebar's glow of these three is
# measured on a strip 40 pixels high; as the light of a whole panel it is a pale mint, and white letters sink in it.
DEEP = {"GB": "#2E805D", "NYJ": "#1C8F67", "PHI": "#007683"}


def chroma(c):
    return math.hypot(*t.oklab(t.rgb(c))[1:])


def turn(c, d):
    """Degrees between two hues: gold and dark gold are no second colour."""
    if min(chroma(c), chroma(d)) < .025:
        return 180
    x, y = (math.atan2(*t.oklab(t.rgb(v))[:0:-1]) for v in (c, d))
    return abs((math.degrees(x - y) + 180) % 360 - 180)


def lifted(c, official):
    """A gold as bright as the blues feel: broadcast_shade makes it mustard on black glass, so the light is the club's own gold
    of the logo; an official gold that is dark itself (Ravens, 49ers) is raised in its hue. The holder keeps the dark one for its white letters."""
    hue = math.degrees(math.atan2(*t.oklab(t.rgb(c))[:0:-1]))
    if not 70 < hue < 115:
        return c
    own = min((v for v in official if chroma(v) >= .025), key=lambda v: turn(v, c))
    top = max(t.rgb(own))
    k = 1 if top >= 0xe8 else 0xe0 / top
    return "#" + "".join(f"{min(255, round(v * k)):02X}" for v in t.rgb(own))


def load():
    data = json.loads((t.DATA / "onair_2026.json").read_text())["teams"]
    record = json.loads((t.DATA / "team_accents.json").read_text())["teams"]
    transfer = t.load_display()["transfer"]
    clubs = {}
    for name, row in data.items():
        first, seconds = DEEP.get(name, row["wing"]), []
        for c in record[name]["official"][:4]:
            if chroma(c) < .025:
                continue
            shade = t.broadcast_shade(c, transfer)
            if t.oklab_distance(shade, first) >= APART and turn(shade, first) >= 40:
                seconds.append(shade)
        if name in MEASURED:
            seconds = [MEASURED[name]]
        greys = [min(t.rgb(c)) for c in record[name]["official"] if chroma(c) < .025]
        plates = [(c if name in MEASURED else lifted(c, record[name]["official"]), darker(c)) for c in seconds[:1]] or [SILVER if name in STEEL or any(0x7f < v < 0xf0 for v in greys) else WHITE]
        clubs[name] = {"code": int(record[name]["asset_code"]), "wing": first, "tab": darker(first) if name in DEEP else row.get("tab", first), "second": plates[0]}
    return clubs


def darker(c, k=.79):
    return "#" + "".join(f"{round(v * k):02X}" for v in t.rgb(c))


def changes(clubs, away, home):
    """The visitor's colour when it has to change, else None. A second colour that would not stand apart either is an error."""
    a, h = clubs[away], clubs[home]
    if t.oklab_distance(a["wing"], h["wing"]) >= NEAR:
        return None
    two = a["second"][0]
    if t.oklab_distance(two, h["wing"]) < APART:
        raise ValueError(f"{away} at {home}: the second colour {two} is too close to {h['wing']} as well")
    return two


if __name__ == "__main__":
    clubs = load()
    names = sorted(clubs)
    near = {(a, h): two for a in names for h in names if a != h and (two := changes(clubs, a, h))}
    for n in names:
        print(n, clubs[n]["wing"], "second", clubs[n]["second"][0])
    for a, h in sorted(near):
        print(f"{a} at {h} {t.oklab_distance(clubs[a]['wing'], clubs[h]['wing']):.3f} {near[a, h]}")
    print("pairs", len(names) * (len(names) - 1) // 2, "changing", len(near) // 2)
    if "--write" in sys.argv:
        o = ["// Made by pair_colors.py from data/nfl2k5_scorebug_sprite/onair_2026.json, the scorebar's own colours. Index = art code.",
             "// wing = glow at the ends, plate = holder; wing2, plate2 = the club's second colour, for a visitor too close to the home club.",
             "static const struct { unsigned wing, plate, wing2, plate2; } bar_colors[] = {"]
        w = lambda v: "0xff" + v[1:].lower()
        for n in sorted(names, key=lambda n: clubs[n]["code"]):
            c = clubs[n]
            o.append(f" [{c['code']:2d}] = {{{w(c['wing'])}, {w(c['tab'])}, {w(c['second'][0])}, {w(c['second'][1])}}}, // {n}")
        o += [" // The 34 logos for created teams (created_colors.json, from the create pages)."]
        o += [f" [{k}] = {{{a}, {b}, 0, 0}}," for k, (a, b) in json.loads((Path(__file__).parent / "created_colors.json").read_text()).items()]
        slot = lambda n: 31 if clubs[n]["code"] == 37 else clubs[n]["code"]
        words = [0] * 32
        for a, h in near:
            words[slot(a)] |= 1 << slot(h)
        o += ["};", "// Too close together: one word for each visitor, one bit for each home club (Texans, code 37, stand at 31). The visitor changes.",
              "static const unsigned bar_near[32] = {" + ", ".join(f"0x{v:08x}" for v in words) + "};"]
        (Path(__file__).parent / "bar_colors.h").write_text("\n".join(o + [""]))
