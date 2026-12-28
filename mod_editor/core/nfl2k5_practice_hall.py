"""The indoor practice hall (beta 81): the inside of the practice facility's field house, for all 32 teams.

Practice alternates by lot between the outdoor field and this hall.

A full field on synthetic turf under a white gabled steel roof, after dated pictures of real halls (docs/practice_hall):
insulated wall panels on girts, open trusses at every bay, rows of LED high bays, wall padding, a band of translucent
panels high up and a translucent end wall, sectional doors, fabric ducts, a video board and two scoreboards that carry
the game's own digits. No mark of a club, the league or a sponsor, no crowd, no sky, no sun.

The hall is one bundle, ``p32dd.iff``: the game's own practice bundle with another stadium scene, field, helmet
reflection and set of introduction cameras, the same size as the original, so it loads into the same memory. It is one new
file in the archive (``nfl2k5_practice_places`` chooses it); the nine outdoor bundles are not touched.

The walls, the roof and what hangs from it stand in the bundle's cityscape scene and show only their inner side: a camera
that rises above the roof or drops behind a wall looks through them onto the field, on a calm dark ground.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from . import nfl2k5_practice_field_model as pf
from .nfl2k5_practice_places import HALL_FILE

OWNER = "nfl2k5_practice_hall"
ROOT = Path(__file__).resolve().parents[2]
ART_DIR = ROOT / "data" / "nfl2k5_practice_hall" / "art"
SOURCE_BUNDLE = "s32dd.iff"
SURFACE_LOOK = "synthetic_fieldturf"
_v = pf._v
np = pf.np      # numpy when a build first needs it: the Studio opens without

#: metres. The game needs the bench area (props to x +/-41.7) and room for its cameras behind the end zones, so the hall
#: is a little wider and longer than a real one (a field and a half); the roof clears a punt.
PARAMS = dict(
    x=50.0, z=78.0, eave=18.0, ridge=27.5, bays=16, pad=2.4, clere=(9.5, 13.5), truss=(15.6, 22.2),
    columns=(0.22, 0.42), lights=(-40.0, -24.0, -8.0, 8.0, 24.0, 40.0), light_y=17.4, ducts=(-44.0, 44.0), duct_y=15.6,
    duct_r=0.75, track=3.4, doors=(-22.0, 22.0), door=(7.5, 6.2), balcony=dict(z0=-14.625, z1=14.625, y=5.6, depth=3.2),
    fans=(-46.0, 0.0, 46.0), fan_y=17.2, far=600.0,
)


def _tri(m, mat, a, b, c, ua, ub, uc, face):
    ia, ib, ic = (m.v(_v(*p), u, face) for p, u in ((a, ua), (b, ub), (c, uc)))
    n = np.cross(_v(*b) - _v(*a), _v(*c) - _v(*a))
    m.strip(mat, [ia, ib, ic] if float((n * np.asarray(face, float)).sum()) >= 0 else [ib, ia, ic])


class PracticeHall(pf.PracticeFacility):
    def __init__(self):
        super().__init__(params=dict(
            clocks=[dict(x=-25.0, z=77.2, face=(0.0, -1.0)), dict(x=5.0, z=-77.2, face=(0.0, 1.0))],
            clock=dict(w=6.4, h=3.4, depth=0.35, bottom=6.4),
            video_board=dict(x=0.0, z=77.2, w=16.0, h=9.0, bottom=6.2, depth=0.5, face=(0.0, -1.0)),
            sleds=[dict(x=-48.0, z=24.0, pads=7), dict(x=-48.0, z=-32.0, pads=5), dict(x=47.6, z=-52.0, pads=2)],
            dummies=dict(x=-48.6, z0=-20.0, z1=-4.0, n=7), bags=dict(x=-47.4, z0=44.0, n=7, step=1.1),
            rings=[(47.8, 40.0, 4), (47.8, 42.2, 3), (-48.0, 56.0, 3)], mats=[(48.2, 50.0), (48.2, 53.4), (-48.2, 62.0)],
            cones=dict(x=46.6, z0=-40.0, n=6, step=1.2), bins=[(48.8, 33.0), (48.8, 34.0), (-48.8, 8.0), (-48.8, -44.0)],
            jugs=[(-47.0, 14.0), (47.0, -62.0)], tents=[], lifts=[dict(x=33.0, z=-72.0, h=8.5, face=(0.0, 1.0))]))
        self.h = PARAMS

    def roof(self, x):
        h = self.h
        return h["ridge"] - (h["ridge"] - h["eave"]) * abs(x) / h["x"]

    def chord(self, x):
        lo, hi = self.h["truss"]
        return hi - (hi - lo) * abs(x) / self.h["x"]

    def build(self):
        self._floor(); self._side_walls(); self._end_walls(); self._roof(); self._trusses(); self._lights(); self._ducts()
        self._balcony(); self._boards(); self._lifts(); self._gear(); self._outside()
        self.markers["jumbo"] = [self.board_centre, self.clock_frames[1]["centre"]]
        self.nosebleed = (self.h["x"] - 1.6, self.h["balcony"]["y"] + 1.7, 0.0)
        return self

    def _floor(self):
        """The rubber walkway between the turf and the walls."""
        m, h = self.mesh("ph_floor"), self.h
        X, Z, t = h["x"], h["z"], h["track"]
        for x0, x1, z0, z1 in ((-X, -X + t, -Z, Z), (X - t, X, -Z, Z), (-X + t, X - t, -Z, -Z + t), (-X + t, X - t, Z - t, Z)):
            nx, nz = max(1, round((x1 - x0) / 12)), max(1, round((z1 - z0) / 12))
            xs, zs = np.linspace(x0, x1, nx + 1), np.linspace(z0, z1, nz + 1)
            m.grid("hall_track", [[_v(x, 0.03, z) for x in xs] for z in zs], [[(x / 3, z / 3) for x in xs] for z in zs],
                   facing=lambda _p: _v(0, 1, 0))

    def _band(self, m, mat, plan, y0, y1, face, v=(1.0, 0.0), steps=1):
        """One height band of a wall over its bays (``plan``: the points along it), u once per bay."""
        ys = np.linspace(y0, y1, steps + 1)
        m.grid(mat, [[_v(x, y, z) for x, z in plan] for y in ys],
               [[(float(k), v[0] + (v[1] - v[0]) * (y - y0) / (y1 - y0)) for k in range(len(plan))] for y in ys],
               facing=lambda _p, f=face: _v(f[0], 0.0, f[1]))

    def _side_walls(self):
        m, low, h = self.mesh("ph_walls"), self.mesh("ph_pads"), self.h
        zs = np.linspace(-h["z"], h["z"], h["bays"] + 1)
        c0, c1 = h["clere"]
        for s in (-1, 1):
            plan, face = [(s * h["x"], float(z)) for z in zs], (-s, 0.0)
            inner = [(s * (h["x"] - 0.12), float(z)) for z in zs]
            self._band(m, "hall_panel", plan, h["pad"], c0, face, steps=2)
            self._band(m, "LIGHT_hall_trans", plan, c0, c1, face)
            self._band(m, "hall_panel", plan, c1, h["eave"], face, v=(0.63, 0.0))
            low.grid("hall_pad", [[_v(x, y, z) for x, z in inner] for y in (0.0, h["pad"])],
                   [[(k * 4.0, v) for k in range(len(inner))] for v in (1.0, 0.0)], facing=lambda _p, f=face: _v(f[0], 0, 0))
            self.box(low, "pf_dark", (s * (h["x"] - 0.06), h["pad"], 0.0), (0.08, 0.05, h["z"]))
            w, d = h["columns"]
            for z in zs:
                self.box(m, "hall_white", (s * (h["x"] - d), (h["pad"] + h["eave"]) / 2, float(z)),
                         (d, (h["eave"] - h["pad"]) / 2, w))
                self.box(low, "hall_pad", (s * (h["x"] - d - 0.06), h["pad"] / 2, float(z)), (d + 0.1, h["pad"] / 2, w + 0.12),
                         uvscale=0.42)
            for y in (c0, c1):                                    # the rails above and below the light band
                self.box(m, "hall_white", (s * (h["x"] - 0.14), y, 0.0), (0.14, 0.13, h["z"]))
            bay = 2 * h["z"] / h["bays"]
            for k in (2, 7, 12):                                  # cross bracing
                za, zb = -h["z"] + k * bay, -h["z"] + (k + 1) * bay
                for a, b in ((za, zb), (zb, za)):
                    self._rod(m, (s * (h["x"] - 0.5), h["pad"], a), (s * (h["x"] - 0.5), h["eave"] - 0.6, b), 0.09)

    def _rod(self, m, p, q, r):
        p, q = _v(*p), _v(*q)
        d = q - p
        length = math.np_norm(d) if hasattr(math, "np_norm") else float(np.sqrt((d * d).sum()))
        along = d / length
        side = np.cross(along, _v(1.0, 0.0, 0.0))
        side = side / float(np.sqrt((side * side).sum()))
        up = np.cross(side, along)
        self.box(m, "hall_white", tuple((p + q) / 2), (length / 2, r, r), axes=(tuple(along), tuple(side), tuple(up)))

    def _end_walls(self):
        """The +z end: padding, a panel course, then translucent panels up to the roof. The -z end: panels with the light
        band and two sectional doors toward the outdoor fields."""
        m, low, h = self.mesh("ph_ends"), self.mesh("ph_pads"), self.h
        X, Z, c0, c1 = h["x"], h["z"], *h["clere"]
        n = 10
        xs = np.linspace(-X, X, n + 1)
        for s in (1, -1):
            plan, face = [(float(x), s * Z) for x in xs], (0.0, -s)
            if s > 0:
                self._band(m, "hall_panel", plan, h["pad"], 4.6, face, v=(0.3, 0.0))
                for y0, y1 in ((4.6, 8.6), (8.6, 12.6), (12.6, h["eave"])):
                    self._band(m, "LIGHT_hall_trans", plan, y0, y1, face, v=((y1 - y0) / 4.0, 0.0))
            else:
                self._band(m, "hall_panel", plan, h["pad"], c0, face, steps=2)
                self._band(m, "LIGHT_hall_trans", plan, c0, c1, face)
                self._band(m, "hall_panel", plan, c1, h["eave"], face, v=(0.63, 0.0))
            top = "LIGHT_hall_trans" if s > 0 else "hall_panel"
            m.grid(top, [[_v(x, h["eave"], s * Z) for x in xs], [_v(x, self.roof(x), s * Z) for x in xs]],
                   [[(float(k), 0.0) for k in range(n + 1)], [(float(k), -(self.roof(x) - h["eave"]) / (4.0 if s > 0 else 7.1))
                                                               for k, x in enumerate(xs)]],
                   facing=lambda _p, f=face: _v(0, 0, f[1]))
            self.wall(low, "hall_pad", (-X * s, s * (Z - 0.12)), (X * s, s * (Z - 0.12)), 0.0, h["pad"], face, u_len=2.4)
            self.box(low, "pf_dark", (0.0, h["pad"], s * (Z - 0.06)), (X, 0.05, 0.08))
            for x in xs[1:-1]:                                    # wind columns
                self.box(m, "hall_white", (float(x), (h["pad"] + self.roof(x)) / 2, s * (Z - 0.3)),
                         (0.16, (self.roof(x) - h["pad"]) / 2, 0.3))
            for y in ((4.6, h["eave"]) if s > 0 else (c0, c1, h["eave"])):
                self.box(m, "hall_white", (0.0, y, s * (Z - 0.16)), (X, 0.14, 0.16))
        w, dh = h["door"]
        for x in h["doors"]:
            z = -Z + 0.66
            foot = h["pad"] + 0.2                                 # the part before the padding stands in the padding's scene
            for part, top in ((low, foot), (m, dh)):
                self.quad(part, "LIGHT_hall_door", (x - w / 2, 0.0, z), (x + w / 2, 0.0, z), (x + w / 2, top, z), (x - w / 2, top, z),
                          (0, 1), (1, 1), (1, 1 - top / dh), (0, 1 - top / dh), (0, 0, 1))
                for s_ in (-1, 1):
                    self.box(part, "pf_dark", (x + s_ * (w / 2 + 0.16), top / 2, z - 0.1), (0.16, top / 2, 0.24))
            self.box(m, "pf_dark", (x, dh + 0.25, z - 0.1), (w / 2 + 0.3, 0.25, 0.3))
            for s_ in (-1, 1):
                self.box(low, "pf_yellow", (x + s_ * (w / 2 + 0.18), 0.6, z + 0.12), (0.09, 0.6, 0.09))

    def _roof(self):
        m, h = self.mesh("ph_roof"), self.h
        zs = np.linspace(-h["z"], h["z"], h["bays"] + 1)
        for s in (-1, 1):
            xs = [s * h["x"] * k / 4 for k in range(5)]
            m.grid("hall_deck", [[_v(x, self.roof(x), z) for z in zs] for x in xs],
                   [[(float(k), i * 1.75) for k in range(len(zs))] for i in range(5)], facing=lambda _p: _v(0, -1, 0))

    def _outside(self):
        """What a camera above the roof or behind a wall sees round the field: one calm dark tone. A shell just outside the
        walls and the roof that faces outward, so nobody inside ever sees it, and a wide box that faces inward behind it."""
        m, h = self.mesh("ph_outside"), self.h
        X, Z, E, R, g = h["x"] + 0.3, h["z"] + 0.3, h["eave"] + 0.3, h["ridge"] + 0.3, "hall_night"
        uv = ((0, 0), (1, 0), (1, 1), (0, 1))
        for s in (-1, 1):
            self.quad(m, g, (0, R, -Z), (0, R, Z), (s * X, E, Z), (s * X, E, -Z), *uv, (0, 1, 0))
            self.quad(m, g, (s * X, 0, -Z), (s * X, 0, Z), (s * X, E, Z), (s * X, E, -Z), *uv, (s, 0, 0))
            self.quad(m, g, (-X, 0, s * Z), (X, 0, s * Z), (X, E, s * Z), (-X, E, s * Z), *uv, (0, 0, s))
            _tri(m, g, (-X, E, s * Z), (X, E, s * Z), (0, R, s * Z), *uv[:3], (0, 0, s))
        a = h["far"]
        for s in (-1, 1):
            self.quad(m, g, (-a, s * a, -a), (a, s * a, -a), (a, s * a, a), (-a, s * a, a), *uv, (0, -s, 0))
            self.quad(m, g, (s * a, -a, -a), (s * a, -a, a), (s * a, a, a), (s * a, a, -a), *uv, (-s, 0, 0))
            self.quad(m, g, (-a, -a, s * a), (a, -a, s * a), (a, a, s * a), (-a, a, s * a), *uv, (0, 0, -s))

    def _trusses(self):
        m, h = self.mesh("ph_trusses"), self.h
        zs = np.linspace(-h["z"], h["z"], h["bays"] + 1)[1:-1]
        steps = 10
        for z in zs:
            z = float(z)
            for s in (-1, 1):
                xs = [s * h["x"] * k / steps for k in range(steps + 1)]
                m.grid("hall_truss", [[_v(x, self.chord(x), z) for x in xs], [_v(x, self.roof(x) - 0.02, z) for x in xs]],
                       [[(k * 0.5, 1.0) for k in range(steps + 1)], [(k * 0.5, 0.0) for k in range(steps + 1)]],
                       facing=lambda _p: _v(0, 0, -1))
                a, b = _v(0.0, self.chord(0.0), z), _v(s * h["x"], self.chord(h["x"]), z)      # the lower chord, a real beam
                d = b - a
                length = float(np.sqrt((d * d).sum()))
                along = d / length
                up = np.cross(_v(0, 0, 1), along)
                self.box(m, "hall_white", tuple((a + b) / 2), (length / 2, 0.14, 0.16),
                         axes=(tuple(along), tuple(up), (0.0, 0.0, 1.0)), bottom=True)
        for x in (-25.0, 0.0, 25.0):                              # the struts that tie the lower chords together
            self.box(m, "hall_white", (x, self.chord(x) + 0.3, 0.0), (0.07, 0.07, h["z"]), bottom=True)

    def _lights(self):
        m, h = self.mesh("ph_lights"), self.h
        bay = 2 * h["z"] / h["bays"]
        for k in range(h["bays"]):
            z = -h["z"] + (k + 0.5) * bay
            for x in h["lights"]:
                y = max(h["light_y"], self.chord(x) + 0.1)
                self.box(m, "pf_dark", (x, y + 0.24, z), (0.20, 0.05, 0.5))
                self.box(m, "LIGHT_hall_led", (x, y + 0.09, z), (0.36, 0.10, 0.76), bottom=True)     # the lens glows all round
                for s in (-1, 1):                                 # its glare, seen along the field, and its light on the roof
                    zg = z + s * 0.8
                    self.quad(m, "LIGHT_hall_glow", (x - 1.5, y - 0.95, zg), (x + 1.5, y - 0.95, zg), (x + 1.5, y + 1.15, zg),
                              (x - 1.5, y + 1.15, zg), (0, 1), (1, 1), (1, 0), (0, 0), (0, 0, s))
                a, b = x - 4.6, x + 4.6
                self.quad(m, "LIGHT_hall_spot", (a, self.roof(a) - 0.07, z - 4.4), (b, self.roof(b) - 0.07, z - 4.4),
                          (b, self.roof(b) - 0.07, z + 4.4), (a, self.roof(a) - 0.07, z + 4.4),
                          (0, 0), (1, 0), (1, 1), (0, 1), (0, -1, 0))
        for z in (-48.0, 0.0, 48.0):
            for x in (-40.0, 40.0):
                self.light_points.append((x, h["light_y"], z))

    def _ducts(self):
        m, h = self.mesh("ph_ducts"), self.h
        r, n = h["duct_r"], 10
        zs = np.linspace(-h["z"] + 2.0, h["z"] - 2.0, 9)
        for x in h["ducts"]:
            y = h["duct_y"]
            rows = [[_v(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n), z) for z in zs]
                    for k in range(n + 1)]
            m.grid("hall_duct", rows, [[(z / 2.4, k / n) for z in zs] for k in range(n + 1)],
                   facing=lambda p, x=x, y=y: _v(p[0] - x, p[1] - y, 0.0))
        for z in h["fans"]:                                       # three large slow ceiling fans
            y = h["fan_y"]
            self.box(m, "pf_dark", (0.0, y, z), (0.35, 0.22, 0.35), bottom=True)
            self.box(m, "pf_steel", (0.0, (y + self.chord(0.0)) / 2, z), (0.06, (self.chord(0.0) - y) / 2, 0.06))
            for k in range(6):
                a = 2 * math.pi * k / 6 + 0.2
                d, sd = _v(math.cos(a), 0, math.sin(a)), _v(-math.sin(a), 0, math.cos(a))
                self.box(m, "pf_steel", tuple(_v(0, y - 0.1, z) + d * 1.95), (1.65, 0.03, 0.11),
                         axes=(tuple(d), (0.0, 1.0, 0.0), tuple(sd)), bottom=True)

    def _balcony(self):
        """The coaches' filming balcony on the +x side: a steel deck, a railing, dark glass behind it."""
        m, h = self.mesh("ph_balcony"), self.h
        b = h["balcony"]
        x1, x0 = h["x"], h["x"] - b["depth"]
        zc, hz = (b["z0"] + b["z1"]) / 2, (b["z1"] - b["z0"]) / 2
        self.box(m, "hall_white", ((x0 + x1) / 2, b["y"] - 0.2, zc), (b["depth"] / 2, 0.2, hz), uvscale=0.2, bottom=True)
        for y in (0.55, 1.1):
            self.box(m, "pf_steel", (x0 + 0.05, b["y"] + y, zc), (0.03, 0.03, hz))
        for z in np.linspace(b["z0"], b["z1"], 13):
            self.box(m, "pf_steel", (x0 + 0.05, b["y"] + 0.55, float(z)), (0.03, 0.55, 0.03))
        for z in np.linspace(b["z0"], b["z1"], 4):
            for part, top in ((self.mesh("ph_pads"), h["pad"] + 1.2), (m, b["y"] - 0.4)):      # its foot before the padding
                self.box(part, "hall_white", (x0 + 0.3, top / 2, float(z)), (0.14, top / 2, 0.14))
        zs = np.linspace(b["z0"], b["z1"], 4)
        self._band(m, "LIGHT_hall_office", [(x1 - 0.95, float(z)) for z in zs], b["y"], b["y"] + 3.0, (-1.0, 0.0))
        self.box(m, "hall_white", (x1 - 0.5, b["y"] + 3.12, zc), (0.6, 0.12, hz), bottom=True)
        for z in (b["z0"], b["z1"]):
            self.box(m, "hall_white", (x1 - 0.5, b["y"] + 1.5, z), (0.5, 1.5, 0.08))

    def _boards(self):
        """Two scoreboards on the end walls with the game's digits, and the video board with the live picture."""
        m, c = self.mesh("ph_boards"), self.p["clock"]
        up = _v(0.0, 1.0, 0.0)
        for q in self.p["clocks"]:
            face = _v(q["face"][0], 0.0, q["face"][1])
            right = _v(face[2], 0.0, -face[0])
            centre = _v(q["x"], c["bottom"] + c["h"] / 2, q["z"])
            self.box(m, "pf_dark", tuple(centre), (c["w"] / 2, c["h"] / 2, c["depth"] / 2),
                     axes=(tuple(right), (0.0, 1.0, 0.0), tuple(face)), uvscale=0.5, bottom=True)
            fc = centre + face * (c["depth"] / 2 + 0.02)
            for cell, du, dv, w in pf.CLOCK_LABELS:
                self.letters(m, cell, fc + right * du + up * dv, right, face, w)
            self.clock_frames.append(dict(centre=tuple(fc), face=tuple(face), right=tuple(right), w=c["w"], h=c["h"]))
        q = self.p["video_board"]
        w, h = q["w"], q["h"]
        face = _v(q["face"][0], 0.0, q["face"][1])
        right = _v(face[2], 0.0, -face[0])
        centre = _v(q["x"], q["bottom"] + h / 2, q["z"])
        self.box(m, "pf_dark", tuple(centre), (w / 2 + 0.35, h / 2 + 0.35, q["depth"] / 2),
                 axes=(tuple(right), (0.0, 1.0, 0.0), tuple(face)), uvscale=0.5, bottom=True)
        fc = centre + face * (q["depth"] / 2 + 0.03)
        u0, u1, v0, v1 = self.FEED_UV
        self.quad(m, "jumbo_tron", fc - right * w / 2 - up * h / 2, fc + right * w / 2 - up * h / 2,
                  fc + right * w / 2 + up * h / 2, fc - right * w / 2 + up * h / 2, (u0, v1), (u1, v1), (u1, v0), (u0, v0), face)
        self.board_centre = tuple(fc)


# ------------------------------------------------------------------------------------------------ materials and light

_OP, _AL = pf.CLASS_OPAQUE, pf.CLASS_ALPHA
MATERIALS = {k: (k, _OP) for k in ("hall_panel", "hall_deck", "LIGHT_hall_trans", "LIGHT_hall_door", "LIGHT_hall_office", "hall_pad", "hall_duct",
                                   "hall_track", "LIGHT_hall_led")}
MATERIALS.update(hall_truss=("hall_truss", _AL), LIGHT_hall_glow=("LIGHT_hall_glow", _AL), LIGHT_hall_spot=("LIGHT_hall_spot", _AL), hall_white=("pf_white", _OP), hall_night=("pf_white", _OP),
                 **{k: pf.MATERIALS[k] for k in ("pf_dark", "pf_steel", "pf_clock", "pf_red", "pf_blue", "pf_orange", "pf_pad",
                                                 "pf_yellow", "pf_white", "pf_scissor", "pf_canvas")})
#: what a surface facing the lights shows of its texture (0 to 255), and a surface facing the roof's underside
BASE = dict(hall_panel=250, hall_deck=246, hall_truss=250, hall_pad=240, hall_duct=222, hall_track=230, hall_white=252,
            pf_dark=214, pf_steel=212, pf_clock=226, pf_pad=214, pf_scissor=212)
#: neutral white light, a touch cool like the high bays
TINT = (0.985, 1.0, 1.0)


#: the calm dark tone round the field when a camera looks at the hall from outside
NIGHT = (22, 25, 28, 255)


def light(mat, P, N, tod, weather, poles=()):
    """Even light from the rows of high bays: brightest on the floor and the walls' middle, falling off above the lights
    and into the corners. Panes, doors and lamps show their own picture at full brightness."""
    n = len(P)
    if mat == "jumbo_tron" or mat.startswith("LIGHT_"):
        return np.full((n, 4), 255, np.uint8)
    if mat == "hall_night":
        return np.full((n, 4), NIGHT, np.uint8)
    h = PARAMS
    x, y, z = np.abs(P[:, 0]), P[:, 1], np.abs(P[:, 2])
    down = np.clip(N[:, 1], -1.0, 1.0)
    f = 0.90 + 0.10 * down                                        # up-facing full, walls 0.9, undersides 0.8
    f = f - 0.08 * np.clip((y - h["light_y"]) / 10.0, 0, 1)       # above the lamps only what the floor throws back
    f = f - 0.10 * np.clip(1.0 - y / 4.0, 0, 1) * (np.abs(down) < 0.5)          # the foot of the walls
    near = np.minimum(h["x"] - x, h["z"] - z)
    corner = np.maximum(h["x"] - x, h["z"] - z)
    f = f - 0.12 * np.clip(1.0 - corner / 9.0, 0, 1) * (near < 3.0)
    out = np.full((n, 4), 255, np.uint8)
    for k in range(3):
        out[:, k] = np.clip(BASE.get(mat, 214) * f * TINT[k], 0, 255)
    return out


def textures():
    out = {}
    for key, _cls in MATERIALS.values():
        path = ART_DIR / f"{key}.png"
        out[key] = pf._rgba(path if path.is_file() else pf.ART_DIR / f"{key}.png")
    return out


#: The stadium scene is drawn from both sides (its loader, 0x9989C, clears the culling bits of every material), so a camera
#: above the roof saw the roof. The loader leaves the cityscape scene's bits alone (0x998EB sets only its render state), and
#: the game draws that scene in every view, roofed places included: whatever closes the hall lives there, one-sided.
APART = ("ph_walls", "ph_ends", "ph_roof", "ph_trusses", "ph_lights", "ph_ducts", "ph_balcony", "ph_outside")
#: the cityscape's own render state, for opaque pictures and (its trees) for pictures with clear parts
CITY = {_OP: (0xD30E3557, True, 0x01), _AL: (0xD30E3557, True, 0x03)}


def cityscape(retail_bundle):
    """The cityscape scene of the hall's bundle: the walls, the roof and what hangs from it instead of the city."""
    ml, sb, sm = pf.sm._ml(), pf.sb, pf.sm
    chunk = ml.bundle_scenes(retail_bundle)["cityscape"]
    sc = sb.parse(ml._scene(retail_bundle, chunk)[1], chunk.system_bytes)
    shape, node = sm._template_shape(sc)
    records = {cls: bytes(sm._template_material(sc, city).record) for cls, city in CITY.items()}
    blank, pictures, meshes = sc.textures[0], textures(), build().meshes
    sc.shapes, sc.nodes, sc.materials, sc.textures = [], [], [], []
    at, held = {}, {}
    for name in APART:
        mesh = meshes[name]
        P, N, C, subs = np.array(mesh.P), np.array(mesh.N), np.zeros((len(mesh.P), 4), np.uint8), []
        for mat, strips in mesh.groups.items():
            if mat not in at:
                key, cls = MATERIALS[mat]
                if key not in held:
                    held[key] = len(sc.textures)
                    sc.textures.append(sb.p8_texture(blank, pictures[key]))
                at[mat] = len(sc.materials)
                sc.materials.append(sb.Material(bytearray(records[cls]), mat, held[key], None))
            used = sorted({i for strip in strips for i in strip})
            C[used] = light(mat, P[used], N[used], "d", "d")
            subs.append((at[mat], sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(strips))))
        sc.shapes.append(sb.static_shape(shape, name, [tuple(p * 100.0) for p in P], [tuple(c) for c in C],
                                         [tuple(u) for u in mesh.UV], subs))
        sc.nodes.append(sb.node_for(node, name, name))
    return sc


def kit():
    return dict(materials=MATERIALS, textures=textures(), light=light, apart=APART, cityscape=cityscape)


@lru_cache(maxsize=1)
def build():
    return PracticeHall().build()


#: the introduction cameras, inside the hall (camera 3 plays on z = 0, 4 and 5 play level: ``pf.practice_shots``)
SHOTS = [dict(eye=(-38.0, 13.0, -66.0), target=(8.0, 5.0, 30.0), fov=52.0, rates=dict(x=2.0, z=2.0)),
         dict(eye=(6.0, 2.4, -66.0), target=(0.0, 9.0, 70.0), fov=52.0, rates=dict(z=2.5, yaw=0.6)),
         dict(eye=(-44.0, 7.0, 0.0), target=(40.0, 4.0, 16.0), fov=52.0, rates=dict(yaw=-2.5)),
         dict(eye=(40.0, 5.5, 60.0), target=(-40.0, 5.5, -60.0), fov=50.0, rates=dict(x=-3.0)),
         dict(eye=(-30.0, 3.0, -70.0), target=(-10.0, 3.0, 60.0), fov=48.0, rates=dict(z=3.5))]


def shots():
    keep = pf.PF_SHOTS
    try:
        pf.PF_SHOTS = SHOTS
        return pf.practice_shots()
    finally:
        pf.PF_SHOTS = keep


# ------------------------------------------------------------------------------------------------ the bundle

#: the turf: a synthetic indoor field in the green of the Bears' hall (95, 127, 47 in the brightest footage), a little
#: deeper; ``rgb`` is the colour on the game's screen. The blades are the finest of the measured 2026 synthetic fields.
TURF_PICTURE = "s18"
TURF_ROW = dict(prefix=TURF_PICTURE, team="PRACTICE HALL", broadcasts=0, rgb=[79.0, 115.0, 43.0], exposure=1.0, half=1,
                indoor=True, source="practice hall")
#: the ground of the bench areas, a brown tarp outdoors: dark rubber matting
BENCH_GROUND = "nozwrite_tarpflat"


def paint_field(decoded, rec, system, name="s32dd", *, cap=256):
    """The hall's field before the turf goes on: the practice field without any mark, turf in the end zones."""
    ml = pf.sm._ml()
    out = bytearray(pf.paint_field(decoded, rec, system, name, cap=cap))
    turf = pf._rgba(pf.ART_DIR / "pf_endzone_turf.png")
    rows, done = ml.texture_rows(rec), set()
    for mat in pf.ENDZONE_TEXTURES:
        row = rows.get(mat)
        if row is not None and int(row["index"]) not in done:
            done.add(int(row["index"]))
            ml.write_p8(out, system, row, pf.sm._resample(turf, row["width"], row["height"]), maximum=cap)
    row = rows[BENCH_GROUND]
    ml.write_p8(out, system, row, pf.sm._resample(pf._rgba(ART_DIR / "hall_mat.png"), row["width"], row["height"]), maximum=32)
    return bytes(out)


def todays_gear(bundle):
    """The benches' drinks and towels with today's marks (nfl2k5_shield_everywhere): that step runs before this file is on
    the disc, so the hall takes the pictures of the outdoor field it is made from. Same size, same chunk list."""
    from . import nfl2k5_historic_styles as styles, nfl2k5_shield_everywhere as everywhere
    document, out = everywhere.table(), bytearray(bundle)
    planes, found = everywhere.art(document), everywhere.chunks(bundle)
    painted = []
    for index, keys in document["files"][str(styles.name_id(SOURCE_BUNDLE))].items():
        start, end = found[int(index)]
        gear = [(k, document["pictures"][k], *planes[k]) for k in keys if k.startswith("gear_")]
        if gear:
            _name, new, reason = everywhere.compile_span((SOURCE_BUNDLE, bytes(out[start:end]), gear))
            pf.sb.require(new is not None and len(new) == end - start, "the hall's gear does not fit: " + reason)
            out[start:end] = new
            painted.append((int(index), [k for k, *_rest in gear]))
    states = [s for _start, _end, seen in everywhere._look(bytes(out), painted, document) for s in seen.values()]
    pf.sb.require(states and set(states) == {"applied"}, "the hall keeps old gear at its benches")
    return bytes(out), sorted(k for _index, keys in painted for k in keys)


def compose(retail, interior):
    """(bundle, receipt): the hall from the retail practice bundle and the retail interior reflection cube
    (``nfl2k5_sofi_model.read_interior``). Same size, same chunk list."""
    from . import nfl2k5_modern_surfaces as ms, nfl2k5_real_surfaces as rs, nfl2k5_sofi_model as sofi
    ml, sb = pf.sm._ml(), pf.sb
    tx = ml._tools()[0]
    out, info = pf.model_bundle(retail, SOURCE_BUNDLE, build(), cameras=shots(), kit=kit())
    out = bytearray(out)
    chunk = ml.bundle_scenes(retail)["field"]
    span = ml.scene_span(retail, chunk)
    misses, field = [], None
    for detail, cap in pf.FIELD_LADDER:
        try:
            rec, dec = ml._scene(retail, chunk)
            painted = paint_field(dec, rec, chunk.system_bytes, cap=cap)
            looked, look = ms.paint_field(painted, rec, chunk.system_bytes, look=SURFACE_LOOK, cls="dome",
                                          rig=ms.rig_name("dome", "d"), colour_settings=None, tint=ms.field_tint(retail),
                                          cap=cap, detail=detail)
            field, _fit = ml.fit_span(span, looked)
            break
        except (tx.TxtrError, ValueError) as exc:
            misses.append(str(exc)[:120])
    sb.require(field is not None, "the hall's field does not fit: " + " | ".join(misses))
    out[chunk.offset:chunk.offset + len(field)] = field
    sites = ms.bundle_sites(bytes(out))
    at, size = sites["normal"]
    out[at:at + size] = ms.normal_span(bytes(out[at:at + size]), ms.LOOKS[SURFACE_LOOK]["detail"])[0]
    at, size = sites["divots"]
    out[at:at + size] = ms.divots_span(bytes(out[at:at + size]), "synthetic")
    done, turf = rs.surface_bundle(bytes(out), TURF_PICTURE + "dd.iff", indoor=True, row=dict(TURF_ROW))
    out = bytearray(done)
    at, cube, _info = sofi.reflection_span(bytes(out), interior)
    out[at:at + len(cube)] = cube
    out, gear = todays_gear(bytes(out))
    sb.require(len(out) == len(retail), "the hall changed the bundle's size")
    return out, dict(gear=gear, model={k: info[k] for k in ("shapes", "materials", "textures", "vertices", "system", "video")},
                            retail=[info["retail_system"], info["retail_video"]], turf=turf, detail=detail, cap=cap)


# ------------------------------------------------------------------------------------------------ the disc

BUILD_KEY = "practice_places"
BUILD_CAPTION = "Practice outdoors or in an indoor hall (experimental)"
HELP_TEXT = ("Practice changes places: about half the time outdoors, half the time in a new indoor hall with a full turf field, "
             "never one place more than twice in a row. Both are neutral, without any team's marks. Outdoor practice sometimes "
             "has rain, which affects play like in a game: passes, catches and footing get harder. Basic Training always runs "
             "outdoors in dry weather, and games are not changed. Needs a full disc and the 128 MB memory option.")
#: the archive's last file must end on a sector and the hall does not, so this one follows it
FILLER_FILE = "practice_hall_end.bin"
FILLER = bytes(2048)


def _files(path):
    from . import nfl2k5_historic_styles as styles, nfl2k5_music_archive as archive
    names = {styles.name_id(n): n for n in (HALL_FILE, FILLER_FILE)}
    with archive.Disc(path, descriptors=()) as disc:
        return {names[e.name_id]: disc.read_entry_range(e, 0, e.size) for e in disc.archive_entries if e.name_id in names}


def _executable(path):
    from . import nfl2k5_music_archive as archive, nfl2k5_music_banks as banks
    with archive.Disc(path, descriptors=()) as disc:
        return banks._xbe(disc)


def image_status(path, executable=None):
    """'retail' (neither the code nor the files), 'applied' (the code with the hall, and a whole hall file) or
    'foreign'."""
    from . import nfl2k5_practice_places as places
    executable = _executable(path) if executable is None else executable
    code = places.status(executable)
    if code == "applied" and not places.has_hall(executable):
        return "foreign"                                # outdoors only: the hall's files alone are not the hall
    files = _files(path)
    if code == "retail" and not files:
        return "retail"
    if code != "applied" or set(files) != {HALL_FILE, FILLER_FILE} or files[FILLER_FILE] != FILLER:
        return "foreign"
    try:
        scenes = pf.sm._ml().bundle_scenes(files[HALL_FILE])
    except (ValueError, KeyError, IndexError):
        return "foreign"
    return "applied" if {"field", "stadium"} <= set(scenes) else "foreign"


def verify(path, executable=None):
    pf.sb.require(image_status(path, executable) == "applied", "the practice places are not whole on the finished disc")


def apply_to_image(path, *, retail_source, executable, progress=None):
    """Build step: the hall's file appended to the archive. The patched executable comes back under ``executable``; the
    caller writes it. Everything that can be refused is refused before the first byte is written."""
    from . import nfl2k5_historic_styles as styles, nfl2k5_practice_places as places, nfl2k5_sofi_model as sofi
    state = image_status(path, executable)
    if state == "applied":
        return dict(state="applied", already_applied=True)
    pf.sb.require(state == "retail", "the disc carries part of another practice hall")
    patched, receipt = places.apply(executable)
    if progress:
        progress("Practice places: the indoor hall", 0, 0)
    hall, info = compose(pf.read_retail(retail_source)[SOURCE_BUNDLE], sofi.read_interior(retail_source))
    wanted = {HALL_FILE: hall, FILLER_FILE: FILLER}
    archive = styles.rewrite_archive(path, {}, list(wanted.items()))
    pf.sb.require(_files(path) == wanted, "the practice hall does not read back from the disc")
    return dict(receipt, state="applied", hall=dict(info, bytes=len(hall), sha256=pf.sha(hall)), archive=archive,
                executable=patched)


__all__ = ["HALL_FILE", "compose", "PARAMS", "PracticeHall", "build", "kit", "light", "shots", "textures"]
