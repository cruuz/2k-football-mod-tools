"""SoFi Stadium model (experimental): SoFi Stadium built from scratch as the stadium scene of the Rams (s23) and the
Chargers (s24) venue records, all eighteen bundles (day, afternoon, night; dry, rain, snow), and the nine bundles of
the first Super Bowl venue (s40: Super Bowl LXI is played at SoFi Stadium, main's option 1).

Job u6 (2026-09-24), after u5's MetLife model and with its builder. References (HKS drawings, the official level
maps, OpenStreetMap, satellite imagery, 118 Commons photos) and the measured frame are in the u6 report. The scene:

* the bowl sunk 30.5 m (100 ft) below grade, in SoFi's tier stack: the field wall and field-level clubs, the 100
  level, the 200 level over it, the suite levels 4 and 5 on the sidelines, the thin 300 level, the terrace suites
  (level 7) and the 400/500 level, with LED ribbons on the fascias and crowd billboards in the retail convention;
* the canopy: the ETFE roof over the OpenStreetMap ETFE outline (a shallow vault inside the compression ring, falling
  along the plaza tail), the aluminium edge band out to the canopy's outline, whose lip follows the HKS elevations
  (on the ground at the north corners, the south-west corner and the south-east point, up to about 47 m between
  them), the compression ring, the 37 primary columns, the operable panels and the two roof wordmarks;
* the Infinity Screen: the oval ring 110 x 59 m, bottom 36.6 m (120 ft) above the field, the 40 ft inner board and
  the 28 ft outer board over the speaker band, with the live feed on the ``jumbo_tron`` material the game draws into,
  team panels, the score and clock digits, and the SoFi Stadium band;
* the ring of sports lights under the roof, with the light-glow and flare markers moved onto it (indoors the flare
  markers are the player-shadow lights);
* outside: the facades under the canopy, the plaza at grade, Rivers Lake, the YouTube Theater, NFL Media, the Kia
  Forum, the SoFi Stadium lettering on the canopy edge, and a far sky backdrop (the Rams' retail dome bundles carry no
  sky texture);
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes (moved onto the screen), the markers and the materials the
  executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x plan west on the broadcast side; y up from the field; z along, +z plan north
toward azimuth 329.2 degrees) and centimetres in the game. EXPERIMENTAL and UNWITNESSED in game unless a report says
otherwise.
"""
from __future__ import annotations

from . import nfl2k5_official_marks as official

import hashlib
import json
from . import exact_math as math
import struct
from pathlib import Path

class _LazyNumpy:
    # b76 u6, as main's bb9448867 for the MetLife model: the Build panel imports this module for its caption and help
    # text, and both studios must open every page without numpy (tests/mod_editor/test_numpy_optional.py). numpy loads
    # on first use, when a model is built.
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()

from . import nfl2k5_metlife_model as mm
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_sofi_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_sofi_model"
ART_DIR = DATA_DIR / "art"
#: the private portrait panels (main, 2026-09-24): the Infinity Screen's team panels with the featured players' official
#: 2026 portraits live in this gitignored hydration folder, never in the repo or a release; when they are present and
#: are the ones the pins were recorded from, the build uses them, otherwise the committed panels (team colour, number,
#: name and club mark). tools/nfl2k5_sofi_model_art.py writes both.
PRIVATE_ART = ROOT / "mod_editor" / "assets" / "nfl2k5_sofi_model"
#: None: use the private panels when present and pinned; True or False: force (author time and tests)
USE_PORTRAITS = None
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUES = ("s23", "s24")
#: the first Super Bowl venue (the executable's season index 0, row s40): Super Bowl LXI at SoFi Stadium (main's option
#: 1): the same model in the nine s40 bundles, with the LXI mark and the NFL shield for the team marks
SUPER_BOWL = "s40"
MODEL_VENUES = VENUES + (SUPER_BOWL,)
GRADE = 30.5                         # the bowl is sunk 100 ft below grade (HKS, Walter P Moore)
_FOOTPRINT = None

Mesh, plan_loop, blend = mm.Mesh, mm.plan_loop, mm.blend
toward_field, up_toward_field, up, down = mm.toward_field, mm.up_toward_field, mm.up, mm.down


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


# ------------------------------------------------------------------------------------------------ parameters

PARAMS = dict(
    loop=dict(W=40.0, L=67.5, R=22.0, step=7.0, corner_steps=9),
    wall=dict(height=1.6),
    field_club=dict(height=2.4, setback=1.8, half_length=34.0, ramp=6.0, rows_lost=2),
    lower=dict(rows_side=39, rows_end=35, tread=0.86, rise0=0.30, rise1=0.58, d0=1.2, y0=1.35),
    mid=dict(front_side=21.0, front_end=19.5, fascia_y0=20.3, fascia_h=2.0, rows_side=11, rows_end=16, tread=0.90,
             rise=0.68),
    suites=dict(each=3.3, gap=0.3, recess=1.4),
    up3=dict(front_side=37.0, front_end=35.0, gap=0.3, fascia_h=1.3, rows_side=4, rows_end=11, tread=0.85,
             rise=0.62),
    terrace=dict(height=3.2, recess=0.6),
    up4=dict(front_side=41.5, front_end=46.5, fascia_h=1.3, rows_side=17, rows_end=8, tread=0.88, rise=0.62),
    rim=dict(back_wall=2.2, walk=5.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    #: the seating sections between the aisles (c082: an aisle every 26 to 36 seats): three to a corner, about 15 m
    #: along the straights, symmetric about each straight's middle
    sections=dict(straight_m=15.0, corner=3),
    portals=dict(every_m=26.0, lower_row=11, upper_row=6, width=2.4, height=2.2),
    ring=dict(a=119.0, b=155.0, depth=5.0, width=3.5),       # compression ring half-axes (x, z), construction image
    roof=dict(ring_above_grade=48.0, crown=4.0, tail_start=-180.0, tail_end=-374.0, tail_low=4.0, etfe_rings=9,
              etfe_points=64),
    screen=dict(a=29.5, b=55.0, exponent=2.6, bottom=36.6, inner=12.2, outer=8.5, depth=3.5, segments=64),
    lights=dict(y=66.0, height=0.9, out=1.5),
    columns=dict(count=37, r0=2.55, r1=2.18, sides=10),
)

#: canopy lip heights above grade at points of the outline (x, z, h): the HKS elevations (west, east, north, south)
LIP_ANCHORS = (
    (95.0, 196.0, 0.0),        # north-west wing on the ground
    (97.0, 178.0, 36.0),       # north lip near the north-west corner (north elevation)
    (6.0, 176.0, 33.0),
    (-104.0, 162.0, 16.0),
    (-152.0, 150.0, 0.0),      # north-east wing on the ground
    (-140.0, 110.0, 18.0),
    (-120.0, 76.0, 40.0),      # east lip over the colonnade (east elevation)
    (-116.0, -30.0, 38.0),
    (-110.0, -172.0, 33.0),
    (-106.0, -278.0, 12.0),
    (-105.0, -374.0, 0.0),     # south-east point on the ground
    (40.0, -250.0, 20.0),
    (75.0, -178.0, 44.0),      # the high south-west opening (west elevation; under the roof top)
    (128.0, -128.0, 0.0),      # south-west corner on the ground
    (143.0, 20.0, 29.0),       # west lip over the west stands
    (122.0, 153.0, 11.0),
)


# ------------------------------------------------------------------------------------------------ helpers

def _ring_polyline(points, n):
    """Resample a closed polyline to n points by arc length; returns (points, normalised arc position)."""
    P = np.asarray(points, float)
    if np.allclose(P[0], P[-1]):
        P = P[:-1]
    C = np.vstack([P, P[:1]])
    seg = math.np_norm(np.diff(C, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    out, pos = [], []
    for k in range(n):
        u = total * k / n
        i = min(int(np.searchsorted(cum, u, side="right") - 1), len(seg) - 1)
        t = (u - cum[i]) / max(seg[i], 1e-9)
        out.append(C[i] * (1 - t) + C[i + 1] * t)
        pos.append(u / total)
    return np.array(out), np.array(pos)


def _ccw(P):
    """Order a closed polyline counter-clockwise seen from above (+y), with +x plan west and +z plan north."""
    P = np.asarray(P, float)
    area = 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])
    return P if area > 0 else P[::-1]


def _point_in_poly(x, z, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, z1 = poly[i]
        x2, z2 = poly[(i + 1) % n]
        if (z1 > z) != (z2 > z):
            t = (z - z1) / (z2 - z1)
            if x < x1 + t * (x2 - x1):
                inside = not inside
    return inside


def _triangulate(poly):
    """Ear clipping of a simple polygon (list of (x, z)); returns index triples."""
    P = [tuple(p) for p in poly]
    idx = list(range(len(P)))
    area = sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
    if area < 0:
        idx.reverse()
    tris = []

    def is_ear(i0, i1, i2):
        (ax, az), (bx, bz), (cx, cz) = P[i0], P[i1], P[i2]
        if (bx - ax) * (cz - az) - (bz - az) * (cx - ax) <= 1e-9:
            return False
        for j in idx:
            if j in (i0, i1, i2):
                continue
            px, pz = P[j]
            d1 = (bx - ax) * (pz - az) - (bz - az) * (px - ax)
            d2 = (cx - bx) * (pz - bz) - (cz - bz) * (px - bx)
            d3 = (ax - cx) * (pz - cz) - (az - cz) * (px - cx)
            if d1 >= 0 and d2 >= 0 and d3 >= 0:
                return False
        return True

    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if is_ear(i0, i1, i2):
                tris.append((i0, i1, i2))
                del idx[k]
                break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def superellipse(a, b, e, n, phase=0.0):
    """Points of |x/a|^e + |z/b|^e = 1, counter-clockwise from +x."""
    out = []
    for k in range(n):
        t = phase + 2 * math.pi * k / n
        c, s = math.cos(t), math.sin(t)
        out.append((a * math.copysign(math.pow(abs(c), 2 / e), c), b * math.copysign(math.pow(abs(s), 2 / e), s)))
    return out


# ------------------------------------------------------------------------------------------------ the model

class SoFi(mm.MetLife):
    SECTORS = 12

    def __init__(self, params=None, venue="s23"):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        size = art_manifest().get(f"LIGHT_sf_screen_{venue}", {}).get("size") or [256, 64]
        self.panel_aspect = size[0] / size[1]                  # the screen panels tile at their own aspect: no stretch
        q = p["loop"]
        self.loop = plan_loop(q["W"], q["L"], q["R"], q["step"], q["corner_steps"])
        self.aisles = self._aisle_positions()
        self.meshes = {}
        self.markers = {}

    # -- the aisles (after lab 4 and c082: the bowl read as one unbroken smear of crowd) ------------------------
    def _aisle_positions(self):
        """Wall-line arc lengths (m) of the aisles: the ends of every straight and corner, three sections to a corner
        and sections of about ``straight_m`` along the straights, symmetric about each straight's middle. An aisle
        within 0.4 of a loop step of a loop point sits on it (the crowd then only moves that point's column)."""
        loop, q = self.loop, self.p["sections"]
        n = len(loop) - 1

        def flat(t):                                   # the segment from point t to t + 1 is on a straight
            return abs(loop[t].nx - loop[t + 1].nx) + abs(loop[t].nz - loop[t + 1].nz) < 1e-9

        pieces, i = [], 0
        while i < n:
            straight = flat(i)
            j = i + 1
            while j < n and flat(j) == straight:
                j += 1
            pieces.append((i, j, straight))
            i = j
        out = set()
        for a, b, straight in pieces:
            s0, s1 = loop[a].s, loop[b].s
            count = max(1, int(round((s1 - s0) / q["straight_m"]))) if straight else q["corner"]
            for k in range(count + 1):
                x = s0 + (s1 - s0) * k / count
                near = min(range(a, b + 1), key=lambda t: abs(loop[t].s - x))
                step = (s1 - s0) / max(1, b - a)
                out.add(round(loop[near].s if abs(loop[near].s - x) <= 0.4 * step else x, 6))
        total = loop[n].s
        out = sorted({0.0 if abs(x - total) < 1e-6 else x for x in out})
        return out + [total] if out[0] == 0.0 else out

    def aisle_u(self, s):
        """The seat texture's u at wall-line arc length ``s``: one repeat per section, 0 at every aisle (the texture's
        steps are centred on u = 0)."""
        A = self.aisles if self.aisles[0] == 0.0 else [self.aisles[-1] - self.loop[-1].s] + self.aisles
        return float(np.interp(s, A, np.arange(len(A), dtype=float)))

    def _aisle_cuts(self, loop):
        """[(segment index, fraction)] of the aisles on one run of the loop (the run's own segments)."""
        out = []
        for a in self.aisles:
            for i in range(len(loop) - 1):
                s0, s1 = loop[i].s, loop[i + 1].s
                if s0 - 1e-6 <= a <= s1 + 1e-6:
                    out.append((i, float(np.clip((a - s0) / max(s1 - s0, 1e-9), 0.0, 1.0))))
                    break
        return out

    @staticmethod
    def soffit_ceiling(secs, key="soffit2"):
        """Per loop point, the overhang over a tier's last rows as (depth where it starts, its height), or None: the
        ``soffit2`` ledge under the next tier's fascia in the stacked models."""
        out = []
        for sec in secs:
            item = sec.get(key)
            out.append(None if item is None or abs(item[1] - item[0]) < 0.02 else (min(item[0], item[1]), item[2]))
        return out

    #: b778 sd2: a billboard under an overhang stops this far below it; one left shorter than CEILING_MIN_H is folded
    #: flat (zero height) instead of showing a strip of legs
    CEILING_GAP, CEILING_MIN_H = 0.08, 0.7

    #: True: billboards keep 12 cm more from an aisle's rail and end on the last tread. Set by the stadiums whose shapes were
    #: made with it; the others that share this method keep the strips their pinned shapes have.
    CLEAR_AISLES = False

    def _crowd(self, m, loop, profiles, *, standing=False, ceiling=None, landing=None):
        """u5's crowd billboards, cut at every aisle: each band stops half an aisle short of it and starts again half an
        aisle past it, measured along the band itself, so the seat texture's steps show between the sections.

        b778 sd2: ``ceiling`` (per loop point None or (depth, height), see :meth:`soffit_ceiling`) keeps every billboard
        whose top reaches under an overhang below it (the top rows' fans stood through the next tier's ledge in every
        stacked model)."""
        q = dict(self.p["crowd"])
        if standing:
            # A deck is a floor, not a tall pair of seating rows. Put a
            # person-height billboard on each floor without spanning its riser.
            q.update(rows_per_band=1, lean=0.0)
        # Leave 12 cm of shoulder clearance on each side of the rail aisle.
        half = q["aisle"] / 2.0 + (0.12 if self.CLEAR_AISLES else 0.0)
        R = max(len(pr) for pr in profiles) - 1
        cuts = self._aisle_cuts(loop)
        ceiling = ceiling or [None] * len(loop)
        for b, k in enumerate(range(0, R, q["rows_per_band"])):
            quarter = [0.0, 0.5, 0.25, 0.75][b % 4]
            bot, top = [], []
            for lp, pr, ceil in zip(loop, profiles, ceiling):
                last = len(pr) - 1
                d0, y0 = pr[min(k, last)]
                d1, y1 = pr[min(k + q["rows_per_band"], last)]
                # a profile without this band collapses the billboard to zero height at its last row
                h = 0.0 if k >= last else (1.8 if standing else min((y1 - y0) + q["extra"], 2.8))
                # At a taper the last strip ends on the last tread, never
                # beyond its outer edge. Omit wholly collapsed strips below.
                foot = d0 + (0.15 if k < last or not self.CLEAR_AISLES else -0.05)
                dt = foot + q["lean"] * (d1 - d0)
                if ceil is not None and h > 0.0 and dt >= ceil[0] - 0.3:
                    h = min(h, ceil[1] - self.CEILING_GAP - (y0 + q["lift"]))
                    if h < self.CEILING_MIN_H:
                        h = 0.0
                bot.append(self.at(lp, foot, y0 + q["lift"]))
                top.append(self.at(lp, dt, y0 + q["lift"] + h))
            bot, top = np.array(bot), np.array(top)
            L = np.concatenate([[0.0], np.cumsum(math.np_norm(np.diff(bot, axis=0), axis=1))])
            # The upper rows and corners are longer than the field-wall line.
            # Using lp.s there stretched the fan atlas several times wider.
            # A bowl built in sector slices continues each band's phase from the slice before, so the fans run
            # unbroken across the sector joins (restarting at the wall line's arc cut them mid-body at every join).
            # b77 cr1: V at a fixed 9.14 m a unit and U squeezing a whole person into any billboard height drew fans
            # squashed on the short and tapering bands and stretched on the tall ones. Each column now keeps the retail
            # proportion (mm.crowd_u, mm.crowd_band_v), the band's V phase still carried across the sector joins.
            phases = self.__dict__.setdefault("_band_phase", {})
            v0 = phases.get((standing, tuple(np.round(bot[0], 4))), loop[0].s * q["v_per_m"])
            vs = np.array(mm.crowd_band_v(bot, top, v0))
            phases[(standing, tuple(np.round(bot[-1], 4)))] = float(vs[-1])
            aisles = [L[i] + t * (L[i + 1] - L[i]) for i, t in cuts]
            edges = [0.0] + [e for a in aisles for e in (a - half, a + half)] + [L[-1]]

            def at(x, P):
                j = int(np.clip(np.searchsorted(L, x, side="right") - 1, 0, len(L) - 2))
                t = (x - L[j]) / max(L[j + 1] - L[j], 1e-9)
                return P[j] + (P[j + 1] - P[j]) * t

            for e0, e1 in zip(edges[0::2], edges[1::2]):
                e0, e1 = max(e0, 0.0), min(e1, L[-1])
                if landing and k >= landing[0] and e0 < half + 0.01:
                    e0 = landing[1] * L[-1] + 0.12
                if e1 - e0 < 0.3:
                    continue
                cols = [e0] + [x for x in L if e0 + 1e-6 < x < e1 - 1e-6] + [e1]
                pb, pt = [tuple(at(x, bot)) for x in cols], [tuple(at(x, top)) for x in cols]
                if self.CLEAR_AISLES and all(math.dist(p, t) < 1e-6 for p, t in zip(pb, pt)):
                    continue
                vv = [float(at(x, vs)) for x in cols]
                us = [mm.crowd_u(quarter, b_, t_) for b_, t_ in zip(pb, pt)]
                m.grid("crowd", [pb, pt], [[(u[0], v) for u, v in zip(us, vv)], [(u[1], v) for u, v in zip(us, vv)]],
                       facing=toward_field)

    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0):
        """u5's seating surface every ``seats.rows_per_grid`` rows (the crowd hides the rest; the vertices saved pay
        for the aisles), with u one texture repeat per section so the texture's steps lie under every aisle."""
        rows = self.p["seats"]["rows_per_grid"]
        R = max(len(pr) for pr in profiles) - 1
        ks = list(range(0, R + 1, rows))
        if ks[-1] != R:
            ks.append(R)
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), vstart + min(k, len(pr) - 1) / self.p["seats"]["rows_per_v"])
                for lp, pr in zip(loop, profiles)] for k in ks]
        m.grid(material, pts, uvs, facing=up_toward_field)

    def mesh(self, name):
        if name.startswith("sf_bowl_"):
            name = getattr(self, "prefix", "sf_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    # -- the section: SoFi's tier stack, blended from sideline to end -----------------------------------------
    def section(self, lp):
        p = self.p
        side = lp.side
        out = {}
        # field wall and the field-level clubs on the sidelines (Pechanga Founders Club west, SoFi Social Club east)
        q = p["lower"]
        rows = int(round(blend(side, q["rows_side"], q["rows_end"])))
        d, y = q["d0"], q["y0"]
        fc = p["field_club"]
        club = side * float(np.clip((fc["half_length"] - abs(lp.z)) / fc["ramp"], 0.0, 1.0))
        if club > 0.0:
            out["field_club"] = (0.35, p["wall"]["height"], p["wall"]["height"] + fc["height"] * club)
            d += fc["setback"] * club
            y += fc["height"] * club
            rows = max(1, rows - int(round(fc["rows_lost"] * club)))
        lower = [(d, y)]
        for i in range(rows):
            t = i / max(1, rows - 1)
            d += q["tread"]
            y += q["rise0"] + (q["rise1"] - q["rise0"]) * t * t
            lower.append((d, y))
        out["lower"] = lower
        # the 200 level hangs over the back of the 100 level
        q2 = p["mid"]
        mfront = blend(side, q2["front_side"], q2["front_end"])
        fy0 = q2["fascia_y0"]
        out["mid_fascia"] = (mfront, fy0, fy0 + q2["fascia_h"])
        dback = lower[-1][0] + 0.6
        out["lower_back"] = (dback, lower[-1][1], fy0 - 0.02)
        out["mid_soffit"] = (mfront + 0.02, dback, fy0)
        mrows = int(round(blend(side, q2["rows_side"], q2["rows_end"])))
        d, y = mfront + 0.4, fy0 + q2["fascia_h"] + 0.35
        mid = [(d, y)]
        for _i in range(mrows):
            d += q2["tread"]
            y += q2["rise"]
            mid.append((d, y))
        out["mid"] = mid
        # suite levels 4 and 5 on the sidelines (and into the corners as the perch and beach house suites)
        s = p["suites"]
        dsu = mid[-1][0] + s["recess"]
        y = mid[-1][1] + 0.3
        h = s["each"] * side
        if h > 0.05:
            out["suite4"] = (dsu, y, y + h)
            out["suite5"] = (dsu + 0.4, y + h + s["gap"], y + 2 * h + s["gap"])
            out["suites_floor"] = (mid[-1][0], dsu, mid[-1][1])
        ytop = y + 2 * h + s["gap"] * side
        # the 300 level
        q3 = p["up3"]
        f3 = max(blend(side, q3["front_side"], q3["front_end"]), mid[-1][0] + 0.8)
        f3y = max(ytop + q3["gap"], mid[-1][1] + 0.6)
        out["mid_back"] = (mid[-1][0] + 0.5, mid[-1][1], f3y)
        if h > 0.05:
            out["suites_top"] = (out["suite5"][0], out["suite5"][2], f3y)
        out["up3_fascia"] = (f3, f3y, f3y + q3["fascia_h"])
        r3 = int(round(blend(side, q3["rows_side"], q3["rows_end"])))
        d, y = f3 + 0.3, f3y + q3["fascia_h"] + 0.2
        up3 = [(d, y)]
        for _i in range(r3):
            d += q3["tread"]
            y += q3["rise"]
            up3.append((d, y))
        out["up3"] = up3
        out["up3_soffit"] = (f3 + 0.02, max(mid[-1][0] + 0.5, f3 + 0.1), f3y)
        # the terrace suites (level 7) on the sidelines, then the 400/500 level
        t = p["terrace"]
        th = t["height"] * side
        yt = up3[-1][1] + 0.25
        dt = up3[-1][0] + t["recess"]
        if th > 0.05:
            out["terrace"] = (dt, yt, yt + th)
            out["terrace_floor"] = (up3[-1][0], dt, up3[-1][1])
        q4 = p["up4"]
        f4 = max(blend(side, q4["front_side"], q4["front_end"]), up3[-1][0] + 0.8)
        f4y = yt + th + 0.2 if th > 0.05 else up3[-1][1] + 0.5
        out["up3_back"] = (up3[-1][0] + 0.4, up3[-1][1], f4y)
        out["up4_fascia"] = (f4, f4y, f4y + q4["fascia_h"])
        r4 = int(round(blend(side, q4["rows_side"], q4["rows_end"])))
        d, y = f4 + 0.3, f4y + q4["fascia_h"] + 0.2
        up4 = [(d, y)]
        for _i in range(r4):
            d += q4["tread"]
            y += q4["rise"]
            up4.append((d, y))
        out["up4"] = up4
        out["up4_soffit"] = (f4 + 0.02, max(up3[-1][0] + 0.4, f4 + 0.1), f4y)
        rim = p["rim"]
        out["rim"] = (d + 0.3, y, y + rim["back_wall"], d + 0.3 + rim["walk"])
        # outside face of the bowl under the canopy, from grade to the rim walk
        out["facade"] = (d + 0.3 + rim["walk"], GRADE, y + rim["back_wall"])
        return out

    # -- build ---------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (chosen by the sd2 search, 0.5 m
    #: over the lowest clear point; held by test_b778_crowd_cutaway). It stood on an upper-deck row: the fans stood in
    #: the seats (seen 2026-10-21 at Lucas Oil Stadium).
    CUTAWAY = (49.0, 12.0, 22.75)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"sf_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "sf"
        self._canopy()
        self._columns()
        self._screen()
        self._lights(loop, secs)
        self._end_signs(loop, secs)
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._exterior(loop, secs)
        self._surroundings()
        self._sky()
        self._signs()
        for name in ("sf_etfe_under", "sf_etfe_top", "sf_band"):
            self._split_by_angle(name, 6)
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    # -- the bowl ------------------------------------------------------------------------------------------
    def _bowl(self, loop, secs):
        p = self.p
        m = self.mesh("sf_bowl_a")
        wall = p["wall"]["height"]
        m.grid("LIGHT_sf_ribbon", [[(lp.x, 0.0, lp.z) for lp in loop], [(lp.x, wall, lp.z) for lp in loop]],
               [[(lp.s / (8 * wall), 1.0) for lp in loop], [(lp.s / (8 * wall), 0.5) for lp in loop]], facing=toward_field)
        m.grid("sf_concrete", [[(lp.x, wall, lp.z) for lp in loop],
                               [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]],
               [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.15) for lp in loop]], facing=up_toward_field)
        self._band(m, "LIGHT_sf_glass", loop, secs, "field_club", 0.0, 1.0, u_per_m=1 / 8.0)
        lower = [sec["lower"] for sec in secs]
        self._rows_surface(m, "sf_seat", loop, lower, 2)
        self._crowd(m, loop, lower)
        self._portals(m, loop, secs, "lower", p["portals"]["lower_row"])
        self._band(m, "LIGHT_sf_concourse", loop, secs, "lower_back", 0.0, 1.0, u_per_m=1 / 8.0)
        # the 200 level
        m2 = self.mesh("sf_bowl_b")
        self._ledge(m2, "sf_concrete", loop, secs, "mid_soffit", down)
        self._band(m2, "LIGHT_sf_ribbon", loop, secs, "mid_fascia", 0.0, 0.5, u_per_m=1 / (8 * p["mid"]["fascia_h"]))
        mid = [sec["mid"] for sec in secs]
        self._rows_surface(m2, "sf_seat", loop, mid, 2)
        self._crowd(m2, loop, mid)
        self._band(m2, "LIGHT_sf_concourse", loop, secs, "mid_back", 0.0, 1.0, u_per_m=1 / 8.0)
        self._band(m2, "LIGHT_sf_glass", loop, secs, "suite4", 0.0, 1.0, u_per_m=1 / 8.0)
        self._band(m2, "LIGHT_sf_glass", loop, secs, "suite5", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m2, "sf_concrete", loop, secs, "suites_floor", up)
        self._band(m2, "sf_concrete", loop, secs, "suites_top", 0.0, 0.5, u_per_m=1 / 8.0)
        # the 300 level, the terrace suites and the 400/500 level
        m3 = self.mesh("sf_bowl_c")
        self._ledge(m3, "sf_concrete", loop, secs, "up3_soffit", down)
        self._band(m3, "LIGHT_sf_ribbon", loop, secs, "up3_fascia", 0.0, 0.5, u_per_m=1 / (8 * p["up3"]["fascia_h"]))
        up3 = [sec["up3"] for sec in secs]
        self._rows_surface(m3, "sf_seat", loop, up3, 2)
        self._crowd(m3, loop, up3)
        self._band(m3, "LIGHT_sf_concourse", loop, secs, "up3_back", 0.0, 1.0, u_per_m=1 / 8.0)
        self._band(m3, "LIGHT_sf_glass", loop, secs, "terrace", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m3, "sf_concrete", loop, secs, "terrace_floor", up)
        self._ledge(m3, "sf_concrete", loop, secs, "up4_soffit", down)
        self._band(m3, "LIGHT_sf_ribbon", loop, secs, "up4_fascia", 0.5, 1.0, u_per_m=1 / (8 * p["up4"]["fascia_h"]))
        up4 = [sec["up4"] for sec in secs]
        self._rows_surface(m3, "sf_seat", loop, up4, 2)
        self._crowd(m3, loop, up4)
        self._portals(m3, loop, secs, "up4", p["portals"]["upper_row"])
        m4 = self.mesh("sf_bowl_d")
        # the rim's back wall: the top concourse behind its glass rail, under the canopy (c082)
        m4.grid("LIGHT_sf_concourse", [[self.at(lp, sec["rim"][0], sec["rim"][1]) for lp, sec in zip(loop, secs)],
                                       [self.at(lp, sec["rim"][0], sec["rim"][2]) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 8, 1.0) for lp in loop], [(lp.s / 8, 0.0) for lp in loop]], facing=toward_field)
        m4.grid("sf_concrete", [[self.at(lp, sec["rim"][0], sec["rim"][2]) for lp, sec in zip(loop, secs)],
                                [self.at(lp, sec["rim"][3], sec["rim"][2]) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.4) for lp in loop]], facing=up)
        # the outside face of the bowl, from grade to the rim walk (glass and white bands, lit at night)
        m4.grid("LIGHT_sf_facade", [[self.at(lp, sec["facade"][0], sec["facade"][1]) for lp, sec in zip(loop, secs)],
                                    [self.at(lp, sec["facade"][0], sec["facade"][2]) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 16, 1.0) for lp in loop], [(lp.s / 16, 0.0) for lp in loop]],
                facing=lambda p: -toward_field(p))

    def _portals(self, m, loop, secs, key, row):
        q = self.p["portals"]
        if not q.get("draw", False):
            # b778 sd1: the flat dark opening read as a black square in the crowd (seen 2026-10-21 at
            # EverBank, also Gillette, AT&T and MetLife), so no model draws it; "draw": True brings it back
            return
        every = q["every_m"]
        for a, b, sa, sb_ in zip(loop[:-1], loop[1:], secs[:-1], secs[1:]):
            k0, k1 = math.floor(a.s / every), math.floor(b.s / every)
            if k1 == k0:
                continue
            t = (k1 * every - a.s) / max(b.s - a.s, 1e-9)
            pa, pb = sa[key], sb_[key]
            if row >= len(pa) - 1 or row >= len(pb) - 1:
                continue
            d = pa[row][0] * (1 - t) + pb[row][0] * t
            y = pa[row][1] * (1 - t) + pb[row][1] * t
            x0, z0 = a.x * (1 - t) + b.x * t, a.z * (1 - t) + b.z * t
            nx, nz = a.nx * (1 - t) + b.nx * t, a.nz * (1 - t) + b.nz * t
            nn = math.hypot(nx, nz)
            nx, nz = nx / nn, nz / nn
            c = np.array([x0 + nx * (d - 0.05), y, z0 + nz * (d - 0.05)])
            tv = np.array([-nz, 0.0, nx]) * (q["width"] / 2)
            h = np.array([0.0, q["height"], 0.0])
            n = np.array([nx, 0.0, nz])
            m.quad("sf_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p, n=n: -n)

    # -- the canopy ------------------------------------------------------------------------------------------
    def roof_height(self, x, z):
        """Top of the ETFE roof above the field: a shallow vault inside the compression ring, level over the plaza,
        falling along the tail to the south-east point (the HKS east and west elevations)."""
        q, r = self.p["ring"], self.p["roof"]
        re = math.hypot(x / q["a"], z / q["b"])
        if re <= 1.0:
            return GRADE + r["ring_above_grade"] + r["crown"] * (1.0 - re * re)
        y = r["ring_above_grade"]
        if z < r["tail_start"]:
            t = min(1.0, (r["tail_start"] - z) / (r["tail_start"] - r["tail_end"]))
            y = y + (r["tail_low"] - y) * t
        return GRADE + y

    def lip_heights(self, pts):
        """Canopy lip height above grade at each outline point: the HKS elevation anchors, interpolated along the
        outline between the anchors nearest to each point."""
        P = np.asarray(pts, float)
        n = len(P)
        seg = math.np_norm(np.diff(np.vstack([P, P[:1]]), axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])[:-1]
        total = seg.sum()
        anchors = []
        for ax, az, h in LIP_ANCHORS:
            i = int(np.argmin(np.square(P[:, 0] - ax) + np.square(P[:, 1] - az)))
            anchors.append((cum[i], h))
        anchors.sort()
        s_a = [a for a, _ in anchors]
        h_a = [h for _, h in anchors]
        s_ext = [s_a[-1] - total] + s_a + [s_a[0] + total]
        h_ext = [h_a[-1]] + h_a + [h_a[0]]
        # smooth arches between the anchors (the elevations' lips curve; linear steps made sharp V's)
        out = np.empty(len(cum))
        for k, sv in enumerate(cum):
            j = int(np.searchsorted(s_ext, sv, side="right")) - 1
            j = min(max(j, 0), len(s_ext) - 2)
            t = (sv - s_ext[j]) / max(s_ext[j + 1] - s_ext[j], 1e-9)
            w = 0.5 - 0.5 * math.cos(math.pi * t)
            out[k] = h_ext[j] + (h_ext[j + 1] - h_ext[j]) * w
        return out

    def _canopy(self):
        fp = footprint()
        r = self.p["roof"]
        etfe = _ccw(np.array(fp["etfe"], float))
        outer = _ccw(np.array(fp["canopy_outer"], float))
        N, K = r["etfe_points"], r["etfe_rings"]
        # ETFE boundary sampled by angle from the field centre (the zone is star-shaped from there)
        angs = np.linspace(0, 2 * math.pi, N, endpoint=False)
        boundary = []
        for a in angs:
            d = np.array([math.cos(a), math.sin(a)])
            best = None
            for i in range(len(etfe)):
                p0, p1 = etfe[i], etfe[(i + 1) % len(etfe)]
                e = p1 - p0
                den = d[0] * (-e[1]) - d[1] * (-e[0])
                if abs(den) < 1e-12:
                    continue
                t = (p0[0] * (-e[1]) - p0[1] * (-e[0])) / den
                u = (d[0] * p0[1] - d[1] * p0[0]) / den
                if t > 0 and 0 <= u <= 1 and (best is None or t < best):
                    best = t
            boundary.append(d * (best if best is not None else 100.0))
        boundary = np.array(boundary)
        self.etfe_boundary = boundary
        grid = [[(bx * k / K, bz * k / K) for bx, bz in list(boundary) + [boundary[0]]] for k in range(K + 1)]
        under = [[(x, self.roof_height(x, z) - 0.6, z) for x, z in row] for row in grid]
        top = [[(x, self.roof_height(x, z), z) for x, z in row] for row in grid]
        uv = [[(x / 24.0, z / 24.0) for x, z in row] for row in grid]
        self.meshes.setdefault("sf_etfe_under", Mesh("sf_etfe_under")).grid("LIGHT_sf_cushion", under, uv, facing=down)
        self.meshes.setdefault("sf_etfe_top", Mesh("sf_etfe_top")).grid("sf_etfe_top", top, uv, facing=up)
        # the aluminium band: from the ETFE boundary out and down to the canopy lip (the HKS elevations)
        O, _pos = _ring_polyline(outer, 104)
        lip = self.lip_heights(O)
        band = self.meshes.setdefault("sf_band", Mesh("sf_band"))
        inner = []
        for ox, oz in O:
            j = int(np.argmin(np.square(boundary[:, 0] - ox) + np.square(boundary[:, 1] - oz)))
            # project onto the ETFE boundary polyline near j
            best, bp = None, None
            for jj in (j - 1, j):
                p0, p1 = boundary[jj % N], boundary[(jj + 1) % N]
                e = p1 - p0
                t = float(np.clip(math.np_dot([ox, oz] - p0, e) / max(math.np_dot(e, e), 1e-9), 0, 1))
                q_ = p0 + e * t
                dd = math.pow(q_[0] - ox, 2) + math.pow(q_[1] - oz, 2)
                if best is None or dd < best:
                    best, bp = dd, q_
            inner.append(bp)
        inner = np.array(inner)
        rows_top, rows_under, uvs = [], [], []
        for f in (0.0, 0.2, 0.4, 0.6, 0.8, 0.92, 1.0):
            rt, ru, uu = [], [], []
            for (ix, iz), (ox, oz), h in zip(list(inner) + [inner[0]], list(O) + [O[0]], list(lip) + [lip[0]]):
                x, z = ix + (ox - ix) * f, iz + (oz - iz) * f
                y0 = self.roof_height(ix, iz)
                y1 = GRADE + h
                # the shell: level off the roof, then a steep curl down to the lip (the aerials)
                y = y0 + (y1 - y0) * math.pow(f, 3.0)
                rt.append((x, y, z))
                ru.append((x, y - 0.8 * min(1.0, 4.0 * (1 - f)), z))
                uu.append((x / 18.0, z / 18.0))
            rows_top.append(rt)
            rows_under.append(ru)
            uvs.append(uu)
        # the inner skin takes the outer one's triangles, turned over by a doubled first index: a second grid would split every
        # cell along the other diagonal, and the two skins would cut through each other in patches with hard edges
        first, had = len(band.P), len(band.groups.get("sf_alu", []))
        band.grid("sf_alu", rows_top, uvs, facing=up)
        size = len(band.P) - first
        outer_skin = band.groups["sf_alu"][had:]
        for k, p in enumerate([p for row in rows_under for p in row]):
            # the shell's inner side: the same pale panels, bright by day (its perforated aluminium lets the light through)
            band.v(p, (p[0] / 18.0, p[2] / 18.0), tuple(-x for x in band.N[first + k]))
        for run in outer_skin:
            band.strip("LIGHT_sf_shell", [run[0] + size] + [i + size for i in run])
        self.lip = (O, lip)

    def _columns(self):
        q, c = self.p["ring"], self.p["columns"]
        m = self.meshes.setdefault("sf_columns", Mesh("sf_columns"))
        # the compression ring (a box truss) and the 37 primary columns on it
        # Put a ring node exactly over every bearing. On the east the lip
        # turns down inside the ideal ellipse. Follow the inner edge of the
        # curl there and rake only the crowns of those columns.
        pts = superellipse(q["a"], q["b"], 2.0, 2 * c["count"])
        for i, (x, z) in enumerate(pts):
            limit = np.interp(z, [-110, -84, -56, -28, 0, 28, 54],
                              [92, 93, 96, 99, 104, 110, 119])
            pts[i] = (max(x, -float(limit)), z)
        self.bearings = pts
        # Allow for the shell's 0.8 m skin and the fall across the
        # outer flange, including at the ends of the east return.
        ring_top = [(x, self.roof_height(x, z) - 1.15, z) for x, z in pts]
        outer = [(x * 1.015, y, z * 1.015) for x, y, z in ring_top]
        inner = [(x * 0.985, y, z * 0.985) for x, y, z in ring_top]
        low = lambda P: [(x, y - q["depth"], z) for x, y, z in P]  # noqa: E731
        close = lambda P: P + [P[0]]  # noqa: E731
        uv = lambda P: [(i / 4.0, 0.0) for i in range(len(P))]  # noqa: E731
        m.grid("sf_white", [close(low(outer)), close(outer)], [uv(close(outer)), [(u, 1.0) for u, _ in uv(close(outer))]],
               facing=lambda p: -toward_field(p))
        m.grid("sf_white", [close(low(inner)), close(inner)], [uv(close(inner)), [(u, 1.0) for u, _ in uv(close(inner))]],
               facing=toward_field)
        m.grid("sf_white", [close(low(inner)), close(low(outer))], [uv(close(inner)), [(u, 1.0) for u, _ in uv(close(inner))]],
               facing=down)
        cols = superellipse(q["a"] * 1.0, q["b"] * 1.0, 2.0, c["count"], phase=math.pi / c["count"])
        self.column_points = cols
        for i, (x, z) in enumerate(cols):
            tx, _, tz = ring_top[2 * i + 1]
            ytop = ring_top[2 * i + 1][1] - q["depth"] + 0.12
            ring0 = [(x + c["r0"] * math.cos(2 * math.pi * k / c["sides"]), GRADE, z + c["r0"] * math.sin(2 * math.pi * k / c["sides"]))
                     for k in range(c["sides"] + 1)]
            ring1 = [(tx + c["r1"] * math.cos(2 * math.pi * k / c["sides"]), ytop, tz + c["r1"] * math.sin(2 * math.pi * k / c["sides"]))
                     for k in range(c["sides"] + 1)]
            rings = [ring0]
            if abs(tx - x) > 0.01:
                rings.append([(x + (u - x) * 0.92, 53.0, z + (v - z) * 0.92) for u, _, v in ring0])
            rings.append(ring1)
            m.grid("sf_white", rings, [[(k / c["sides"], 1.0 - j / (len(rings) - 1))
                   for k in range(c["sides"] + 1)] for j in range(len(rings))],
                   facing=lambda p, x=x, z=z: np.array([p[0] - x, 0.0, p[2] - z]))

    # -- the Infinity Screen -----------------------------------------------------------------------------------
    #: the live feed fills u 0 to 0.625, v 0 to 0.875 of the jumbo_tron render target (a 640 x 448 picture shown at
    #: about 4:3; PROVED OFFLINE from the retail s23 and s24 screens). The windows show its 16:9 crop, never stretched.
    FEED_U = (0.0, 0.625)
    FEED_V = (0.109, 0.766)
    #: the flanking windows show the same live picture 1.5x closer (a 16:9 crop of the crop, centred a little low,
    #: where the play is): the game-day photos (c018, c105) show the ring as several video windows side by side
    ZOOM_U = (0.3125 - 0.3125 / 1.5, 0.3125 + 0.3125 / 1.5)
    ZOOM_V = (0.46 - 0.3285 / 1.5, 0.46 + 0.3285 / 1.5)
    WINDOW_GAP = 1.0                             # metres of black between two windows
    FEED_ASPECT = 16.0 / 9.0

    def _screen(self):
        q = self.p["screen"]
        n = q["segments"]
        y0, y_sp, y1 = q["bottom"], q["bottom"] + (q["inner"] - q["outer"]), q["bottom"] + q["inner"]
        m = self.meshes.setdefault("sf_screen", Mesh("sf_screen"))
        self.screen_panels = []
        faces = (("outer", q["a"], q["b"], y_sp, y1, 1.0), ("inner", q["a"] - q["depth"], q["b"] - q["depth"], y0, y1, -1.0))
        rims = {}
        for face, a, b, fy0, fy1, outward in faces:
            loop = np.array(superellipse(a, b, q["exponent"], 720))
            seg = math.np_norm(np.diff(np.vstack([loop, loop[:1]]), axis=0), axis=1)
            cum = np.concatenate([[0], np.cumsum(seg)])
            per = cum[-1]
            h = fy1 - fy0
            W = h * self.FEED_ASPECT
            # live windows on each long side (the west side's middle is s = 0, the east side's per / 2): the full
            # picture in the middle and the closer picture either side, each 16:9 along the curve; on the outer board
            # the score and clock strip (``adjust_digits``, the game's own live digits) takes the place of the
            # window after the middle one, as the game-day photos show a score panel beside the video
            windows = []
            for s_c in (0.0, per / 2):
                windows.append((s_c, self.FEED_U, self.FEED_V))
                for side in ((-1.0,) if face == "outer" else (-1.0, 1.0)):
                    windows.append(((s_c + side * (W + self.WINDOW_GAP)) % per, self.ZOOM_U, self.ZOOM_V))

            def signed(sv, c, per=per):
                return ((sv - c + per / 2) % per) - per / 2

            cuts = sorted(set([per * k / n for k in range(n)]
                              + [(c + e) % per for c, _u, _v in windows for e in (-W / 2, W / 2)]))

            def at(sv, loop=loop, cum=cum, per=per):
                sv = sv % per
                i = min(int(np.searchsorted(cum, sv, side="right") - 1), len(loop) - 1)
                t = (sv - cum[i]) / max(cum[i + 1] - cum[i], 1e-9)
                return loop[i] * (1 - t) + loop[(i + 1) % len(loop)] * t

            rims[face] = (at, per)
            for k, sa in enumerate(cuts):
                sb_ = cuts[(k + 1) % len(cuts)] + (per if k == len(cuts) - 1 else 0.0)
                smid = 0.5 * (sa + sb_)
                pa, pb = at(sa), at(sb_)
                A0, B0 = np.array([pa[0], fy0, pa[1]]), np.array([pb[0], fy0, pb[1]])
                A1, B1 = np.array([pa[0], fy1, pa[1]]), np.array([pb[0], fy1, pb[1]])
                c_out = np.array([(pa[0] + pb[0]) / 2, 0.0, (pa[1] + pb[1]) / 2]) * outward
                win = next(((c, U, V) for c, U, V in windows if abs(signed(smid, c)) <= W / 2 + 1e-6), None)
                if win is not None:
                    c, U, V = win
                    da = signed(smid, c) - (smid - sa)
                    db = da + (sb_ - sa)
                    # u runs to the viewer's right: against the loop outside, with it inside
                    fa, fb = (da + W / 2) / W, (db + W / 2) / W
                    if outward > 0:
                        fa, fb = 1 - fa, 1 - fb
                    ua, ub = U[0] + (U[1] - U[0]) * fa, U[0] + (U[1] - U[0]) * fb
                    v0, v1 = V
                    m.quad("jumbo_tron", A0, B0, B1, A1, (ua, v1), (ub, v1), (ub, v0), (ua, v0), facing=lambda p, c=c_out: c)
                    self.screen_panels.append((A0, B0, B1, A1))
                else:
                    ua, ub = sa / (self.panel_aspect * h), sb_ / (self.panel_aspect * h)
                    if outward > 0:
                        ua, ub = -ua, -ub
                    m.quad("LIGHT_sf_screen", A0, B0, B1, A1, (ua, 1), (ub, 1), (ub, 0), (ua, 0), facing=lambda p, c=c_out: c)
        # the speaker band under the outer board, the underside, the top and the SoFi Stadium band
        at_o, per_o = rims["outer"]
        at_i, per_i = rims["inner"]
        for k in range(n):
            pa, pb = at_o(per_o * k / n), at_o(per_o * (k + 1) / n)
            ia, ib = at_i(per_i * k / n), at_i(per_i * (k + 1) / n)
            c_out = np.array([(pa[0] + pb[0]) / 2, 0.0, (pa[1] + pb[1]) / 2])
            S0, T0 = np.array([pa[0], y0, pa[1]]), np.array([pb[0], y0, pb[1]])
            S1, T1 = np.array([pa[0], y_sp, pa[1]]), np.array([pb[0], y_sp, pb[1]])
            I0, J0 = np.array([ia[0], y0, ia[1]]), np.array([ib[0], y0, ib[1]])
            U1, V1 = np.array([pa[0], y1, pa[1]]), np.array([pb[0], y1, pb[1]])
            K1, L1 = np.array([ia[0], y1, ia[1]]), np.array([ib[0], y1, ib[1]])
            m.quad("sf_dark", S0, T0, T1, S1, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p, c=c_out: c)
            m.quad("sf_dark", S0, T0, J0, I0, (0, 0), (1, 0), (1, 1), (0, 1), facing=down)
            m.quad("sf_dark", U1, V1, L1, K1, (0, 0), (1, 0), (1, 1), (0, 1), facing=up)
        self.screen_rim = rims
        self.markers["jumbo"] = [(0.0, (y0 + y1) / 2, q["b"] * 0.6), (0.0, (y0 + y1) / 2, -q["b"] * 0.6)]
        # the SoFi Stadium band on the speaker band of each long side (the CFP press-box photo), at its 8:1 aspect
        hb = (y_sp - y0) * 0.72
        for s_c in (0.0, per_o / 2):
            p = at_o(s_c)
            t = at_o(s_c + 0.5) - at_o(s_c - 0.5)
            t = t / math.np_norm(t)
            nrm = np.array([t[1], 0.0, -t[0]])
            if math.np_dot(nrm, [p[0], 0.0, p[1]]) < 0:
                nrm = -nrm
            right = np.cross(-nrm, (0.0, 1.0, 0.0))
            right = right / math.np_norm(right) * (hb * 4.0)
            c = np.array([p[0], y0 + (y_sp - y0) * 0.5 - hb / 2, p[1]]) + nrm * 0.12
            hv = np.array([0.0, hb, 0.0])
            m.quad("sf_letters_screen", c - right, c + right, c + right + hv, c - right + hv, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, f=nrm: f)

    def screen_point(self, face, z_sign, dist):
        """(point on the face at mid-height, outward normal, tangent to the viewer's right) at ``dist`` metres from the
        centre of the long side ``z_sign`` (+1 west side's north half... used for the score strips)."""
        at, per = self.screen_rim[face]
        q = self.p["screen"]
        s_c = 0.0 if z_sign > 0 else per / 2
        p = at(s_c + dist)
        t = at(s_c + dist + 0.5) - at(s_c + dist - 0.5)
        t = t / math.np_norm(t)
        nrm = np.array([t[1], 0.0, -t[0]])
        if math.np_dot(nrm, [p[0], 0.0, p[1]]) < 0:
            nrm = -nrm
        right = np.cross(-nrm, (0.0, 1.0, 0.0))
        y_sp = q["bottom"] + (q["inner"] - q["outer"])
        return np.array([p[0], y_sp + q["outer"] * 0.5, p[1]]), nrm, right / math.np_norm(right)

    # -- the ring of sports lights under the roof ----------------------------------------------------------------
    #: the light banks under the canopy's rim (the owner's reference and the game-day photos: bright banks above the upper
    #: deck, all the way round): panels of BANK_W x BANK_H metres every second loop point, tilted BANK_TILT degrees
    #: down toward the field, lit (the LIGHT class: full white at night and bright by day, the lights are on for games)
    BANK_W, BANK_H, BANK_TILT = 10.0, 3.0, 32.0

    def _lights(self, loop, secs):
        q = self.p["lights"]
        m = self.meshes.setdefault("sf_lights", Mesh("sf_lights"))
        pts = [self.at(lp, sec["rim"][0] + q["out"], q["y"]) for lp, sec in zip(loop, secs)]
        t = math.radians(self.BANK_TILT)
        for k in range(0, len(loop) - 1, 2):
            lp, c = loop[k], np.array(pts[k], float)
            inward = np.array([-lp.nx, 0.0, -lp.nz])
            along = np.array([-lp.nz, 0.0, lp.nx])                          # the loop's tangent
            normal = inward * math.cos(t) + np.array([0.0, -1.0, 0.0]) * math.sin(t)   # faces the field, down
            up = np.cross(along, normal)
            up = up / math.np_norm(up) * (1.0 if up[1] > 0 else -1.0)
            hw, hh = along * (self.BANK_W / 2), up * (self.BANK_H / 2)
            u1 = self.BANK_W / (self.BANK_H * 2.0)                          # the texture is 2:1: no stretch
            m.quad("LIGHT_sf_lights", c - hw - hh, c + hw - hh, c + hw + hh, c - hw + hh, (0, 1), (u1, 1), (u1, 0), (0, 0),
                   facing=lambda p_, n=normal: n)
        self.light_points = [tuple(np.array(p) + [0, 0.5, 0]) for p in pts[:-1]]

    # -- the SoFi Stadium sign at each end ---------------------------------------------------------------------
    def _end_signs(self, loop, secs):
        """SoFi Stadium on the wall behind the top of the lower bowl at each end, facing the field (the owner's reference
        shows the name at the end-zone level; the letters are the official logo, teal SoFi and white Stadium, 8:1)."""
        m = self.meshes.setdefault("sf_signs_end", Mesh("sf_signs_end"))
        for end in (1, -1):
            k = max(range(len(loop) - 1), key=lambda i: end * loop[i].z - abs(loop[i].x) * 0.01)
            lp, sec = loop[k], secs[k]
            d, y0, y1 = sec["lower_back"]
            h = min(4.0, (y1 - y0) * 0.8)
            w = h * 8.0
            c = np.array([0.0, (y0 + y1) / 2, lp.z + lp.nz * (d - 0.15)])
            face = np.array([0.0, 0.0, -float(end)])
            right = np.cross(-face, (0.0, 1.0, 0.0))
            right = right / math.np_norm(right) * (w / 2)
            hv = np.array([0.0, h / 2, 0.0])
            m.quad("sf_letters_screen", c - right - hv, c + right - hv, c + right + hv, c - right + hv,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=face: f)

    # -- outside -------------------------------------------------------------------------------------------------
    def _exterior(self, loop, secs):
        m = self.meshes.setdefault("sf_plaza", Mesh("sf_plaza"))
        # the plaza and the ground at grade: rings from the bowl's outside face out to the site edge
        base = [self.at(lp, sec["facade"][0], GRADE) for lp, sec in zip(loop, secs)]
        rings = [base]
        for grow in (18.0, 60.0, 160.0, 420.0, 900.0):
            rings.append([(x + lp.nx * grow, GRADE, z + lp.nz * grow) for (x, _y, z), lp in zip(base, loop)])
        uv = lambda R: [(x / 20.0, z / 20.0) for x, _y, z in R]  # noqa: E731
        m.grid("sf_plaza", rings[:3], [uv(r) for r in rings[:3]], facing=up)
        # Rivers Lake (the water a few centimetres above the plaza so it never fights it)
        fp = footprint()
        lake = [tuple(p) for p in fp["lake"]]
        wm = self.meshes.setdefault("sf_lake", Mesh("sf_lake"))
        tris = _triangulate(lake)
        for i0, i1, i2 in tris:
            a, b, c = ((lake[i][0], GRADE + 0.25, lake[i][1]) for i in (i0, i1, i2))
            ia = wm.v(a, (a[0] / 30.0, a[2] / 30.0), (0, 1, 0))
            ib = wm.v(b, (b[0] / 30.0, b[2] / 30.0), (0, 1, 0))
            ic = wm.v(c, (c[0] / 30.0, c[2] / 30.0), (0, 1, 0))
            n = np.cross(np.array(b) - np.array(a), np.array(c) - np.array(a))
            wm.strip("sf_water", [ia, ib, ic] if n[1] > 0 else [ia, ic, ib])
        # beyond the plaza (60 m out), the shared environment kit (st3, 2026-09-28): the lots with their cars, the
        # roads, Hollywood Park's grass and trees, Inglewood's blocks from OpenStreetMap, the far ground to the haze and
        # the horizon band with Los Angeles' towers; it leaves Rivers Lake and the neighbours drawn here to this model
        plaza = [(x, z) for x, _y, z in rings[2][:-1]] if rings[2][0] == rings[2][-1] else [(x, z) for x, _y, z in rings[2]]
        lk = np.array(lake, float)
        lc = lk.mean(axis=0)
        lake_keep = [tuple(lc + (q - lc) * (1.0 + 8.0 / max(1.0, float(math.np_norm(q - lc))))) for q in lk]
        self.env_counts = env.dress(self, self.venue, grade=GRADE, keep_out=[plaza, lake_keep], inner=plaza,
                                    eyes=env.shot_eyes(sofi_shots(self.venue)))

    def _extrude(self, mesh, poly, y0, y1, material, top_material=None, uscale=1 / 12.0):
        P = [tuple(p) for p in poly]
        if not _point_in_poly(*np.mean(P, axis=0), P):
            pass
        n = len(P)
        cx, cz = np.mean(P, axis=0)
        s = 0.0
        for i in range(n):
            a, b = P[i], P[(i + 1) % n]
            L = math.dist(a, b)
            A0, B0 = (a[0], y0, a[1]), (b[0], y0, b[1])
            A1, B1 = (a[0], y1, a[1]), (b[0], y1, b[1])
            mid = np.array([(a[0] + b[0]) / 2 - cx, 0.0, (a[1] + b[1]) / 2 - cz])
            mesh.quad(material, A0, B0, B1, A1, (s * uscale, 1), ((s + L) * uscale, 1), ((s + L) * uscale, 0),
                      (s * uscale, 0), facing=lambda p, c=mid: c)
            s += L
        for i0, i1, i2 in _triangulate(P):
            tri = [(P[i][0], y1, P[i][1]) for i in (i0, i1, i2)]
            ids = [mesh.v(t, (t[0] / 20.0, t[2] / 20.0), (0, 1, 0)) for t in tri]
            nrm = np.cross(np.array(tri[1]) - np.array(tri[0]), np.array(tri[2]) - np.array(tri[0]))
            mesh.strip(top_material or material, ids if nrm[1] > 0 else [ids[0], ids[2], ids[1]])

    def _surroundings(self):
        fp = footprint()
        m = self.meshes.setdefault("sf_town", Mesh("sf_town"))
        self._extrude(m, fp["nfl_media"], GRADE, GRADE + 30.0, "LIGHT_sf_facade", "sf_white")
        self._extrude(m, fp["forum"], GRADE, GRADE + 19.3, "sf_white", "sf_white")
        th = self.meshes.setdefault("sf_theater", Mesh("sf_theater"))
        # the theater under the canopy's long point: white walls with one strip of windows toward the lake (aerial pictures)
        self._extrude(th, fp["theater"], GRADE, GRADE + 16.0, "sf_pale", "sf_white", uscale=1 / 9.0)
        P = [tuple(q) for q in fp["theater"]]
        cx, cz = np.mean(P, axis=0)
        for a, b in zip(P, P[1:] + P[:1]):
            n = np.array([(a[0] + b[0]) / 2 - cx, 0.0, (a[1] + b[1]) / 2 - cz])
            n = n / math.np_norm(n)
            if math.dist(a, b) > 24.0:
                w0, w1 = ([a[k] + (b[k] - a[k]) * f_ for k in (0, 1)] for f_ in (0.10, 0.62))
                q = [np.array([e[0], y, e[1]]) + n * 0.25 for e, y in ((w0, GRADE + 7.5), (w1, GRADE + 7.5), (w1, GRADE + 11.0), (w0, GRADE + 11.0))]
                th.quad("LIGHT_sf_glass", *q, (0, 1), (3, 1), (3, 0), (0, 0), facing=lambda p, n=n: n)
            if math.dist(a, b) > 8.0:                            # the bright roof edge, a little proud of the walls
                e_ = [np.array([e[0], y, e[1]]) + n * 0.5 for e, y in ((a, GRADE + 14.9), (b, GRADE + 14.9), (b, GRADE + 16.6), (a, GRADE + 16.6))]
                th.quad("sf_white", *e_, (0, 1), (4, 1), (4, 0), (0, 0), facing=lambda p, n=n: n)

    def _sky(self):
        m = self.meshes.setdefault("sf_sky", Mesh("sf_sky"))
        R, n = 1900.0, 48
        bot = [(R * math.cos(2 * math.pi * k / n), GRADE - 30.0, R * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]
        top = [(x, GRADE + 760.0, z) for x, _y, z in bot]
        m.grid("LIGHT_sf_daylight", [bot, top], [[(k / 12.0, 1.0) for k in range(n + 1)], [(k / 12.0, 0.014) for k in range(n + 1)]],
               facing=lambda p: -np.array([p[0], 0.0, p[2]]))
        # a shallow lid in the colour of the ring's top row: pregame camera 5 looks over the ring's edge
        lid = [(0.0, GRADE + 1250.0, 0.0) for x, _y, z in top]
        m.grid("LIGHT_sf_daylight", [top, lid], [[(k / 12.0, 0.014) for k in range(n + 1)], [(k / 12.0, 0.014) for k in range(n + 1)]],
               facing=lambda p: np.array([0.0, -1.0, 0.0]))

    def _signs(self):
        """SoFi Stadium on the canopy edge (east, over the colonnade; south-west, toward the lake) and the two roof
        wordmarks (the satellite roof)."""
        m = self.meshes.setdefault("sf_signs", Mesh("sf_signs"))
        # the name on the canopy's white edge over the east colonnade (two photographs of 18 March 2021): pale letters about half
        # the edge's height with a dark side
        a, b = np.array([-118.2, 0.0, -32.0]), np.array([-120.65, 0.0, -8.2])
        d = (b - a) / math.np_norm(b - a)
        n = np.array([-d[2], 0.0, d[0]])
        n = n if float(n[0]) < 0 else -n                         # outward: east, the model's -x
        hv = np.array([0.0, 3.1, 0.0])
        for mat, off, dy in (("sf_letters_back", 0.7, 73.65), ("sf_letters", 0.9, 73.85)):
            p, q = (e + n * off + np.array([0.0, dy, 0.0]) for e in (a, b))
            right = np.cross(-n, (0.0, 1.0, 0.0))
            p, q = (p, q) if float(math.np_dot(q - p, right)) > 0 else (q, p)
            m.quad(mat, p, q, q + hv, p + hv, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=n: f)
        # the free standing letters on the stadium's shore of the lake, read across the water (aerial pictures of 2021 and 2022);
        # the edge on that side carries no name on any of them
        # they stand on the bank next to the point where the weir meets the shore, 4 m from the water
        t = np.array([41.0, 0.0, 18.0]) / math.np_norm(np.array([41.0, 0.0, 18.0]))
        face = np.array([t[2], 0.0, -t[0]])
        c, w, h = np.array([121.0, GRADE + 1.5, -272.2]), 36.0, 4.5
        m.box("sf_concrete", (121.0, GRADE + 0.4, -272.2), (tuple(t), (0.0, 1.0, 0.0), tuple(face)), (w / 2 + 0.8, 1.1, 0.9), uvscale=0.1)
        A, B, up_ = c + t * (w / 2), c - t * (w / 2), np.array([0.0, h, 0.0])
        m.quad("sf_letters_screen", A, B, B + up_, A + up_, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p: face)
        # the roof wordmarks: on the north-east of the ETFE and over the south end (reading with plan north up)
        for (cx, cz, w, rot) in ((-104.0, 104.0, 60.0, math.pi), (2.5, -156.0, 64.0, 0.0)):
            h = w / 8.0
            dx = np.array([-math.cos(rot), 0.0, -math.sin(rot)]) * (w / 2)   # reading direction toward plan east
            dz = np.array([-math.sin(rot), 0.0, math.cos(rot)]) * (h / 2)
            c = np.array([cx, 0.0, cz])
            pts = [c - dx - dz, c + dx - dz, c + dx + dz, c - dx + dz]
            pts = [np.array([p[0], self.roof_height(p[0], p[2]) + 0.45, p[2]]) for p in pts]
            m.quad("sf_roofmark", pts[0], pts[1], pts[2], pts[3], (0, 1), (1, 1), (1, 0), (0, 0), facing=up)


#: plan curves of one quarter (x, z), measured from three photographs with solved cameras (January 2023 and June 2026): the front of
#: the lower rows' back wall, the four ribbons' lines and the back of the 200 level
SOFI_PLAN = {
    "back": ((59.0, 0.0), (59.4, 20.0), (58.4, 35.0), (55.0, 50.0), (47.0, 63.0), (37.0, 72.0), (25.0, 80.0), (12.0, 84.5), (0.0, 86.0)),
    "a": ((62.8, 0.0), (62.3, 15.0), (60.8, 30.0), (57.5, 46.0), (51.5, 58.0), (44.0, 68.0), (32.0, 80.0), (15.0, 87.0), (0.0, 88.5)),
    "b": ((78.5, 0.0), (78.0, 20.0), (76.0, 40.0), (73.0, 55.0), (66.0, 73.0), (55.0, 89.0), (39.0, 101.5), (20.0, 108.0), (0.0, 110.0)),
    "d": ((85.0, 0.0), (84.5, 20.0), (82.5, 40.0), (78.5, 54.0), (71.0, 68.0), (59.5, 82.0), (40.0, 94.0), (20.0, 99.0), (0.0, 100.5)),
    "e": ((89.0, 0.0), (88.5, 20.0), (86.5, 40.0), (82.5, 56.0), (75.0, 71.0), (62.0, 85.0), (42.0, 97.5), (21.0, 102.5), (0.0, 104.0)),
    "out": ((112.0, 0.0), (111.0, 25.0), (108.0, 45.0), (102.0, 64.0), (92.0, 82.0), (76.0, 98.0), (54.0, 110.0), (28.0, 117.0), (0.0, 119.0))}
SOFI_HOUSE = dict(
    ledge=(1.95, 2.85), a=(10.5, 11.6), b=(20.0, 21.0), c=(23.4, 24.8), d=(27.2, 28.1), e=(36.4, 37.2),        # LED bands (foot, top)
    lower=dict(y0=2.95, y1=6.8, tread=0.87), back_wall=8.4, tier2=dict(tread=0.80, rise=0.335), tier3=dict(rows=7, tread=0.9, rise=0.47),
    tier4=dict(side=3, end=6, tread=0.88, rise=0.55), upper=dict(front=0.9, foot=39.8, base=40.7, rows=14, tread=0.86, rise=0.62),
    side_z=49.0,                                                                                            # the suites and the upper deck end here
    screen=dict(a=36.2, b=57.0, n=2.1, top=51.0, foot=41.7, bottom=36.0, end_top=49.7, end_foot=46.2, end_bottom=41.6, wave=(35.0, 50.0), depth=1.6),
    ring=dict(a=100.0, b=104.0, y=51.0, h=1.9), sign=dict(y0=24.3, h=2.35), pepsi=dict(y0=35.0, h=1.05, w=18.0), banner=dict(y0=42.2, h=8.4, w=16.4))


class SoFiStadium(SoFi):
    """SoFi Stadium's bowl as it is (b81): 40 wall points, the 100 and 200 levels all round, two floors of suites on the sides, open
    levels with bare trusses at both ends, the short 300 and 400 levels, the 500 level on the sides only, and the wavy double-sided
    screen under the catwalk ring. :class:`SoFi` keeps the roof, the columns and the outside."""
    CLEAR_AISLES = True
    Q = SOFI_HOUSE
    QUARTER = ((40.0, 5.0), (40.0, 15.0), (39.5, 25.0), (38.4, 35.0), (36.2, 44.5), (32.8, 52.5), (28.0, 58.3), (21.5, 62.5), (13.5, 65.2), (4.6, 66.4))

    def __init__(self, params=None, venue="s23"):
        super().__init__(params, venue)
        q = self.Q["screen"]
        self.p["screen"].update(a=q["a"], b=q["b"], exponent=q["n"], bottom=q["bottom"], inner=q["top"] - q["bottom"], outer=q["top"] - q["foot"], depth=q["depth"])
        self.p["seats"]["rows_per_grid"] = 7
        self.p["seats"]["rows_per_v"] = 16.0
        if not params or "aisle" not in params.get("crowd", {}):
            self.p["crowd"]["aisle"] = 1.68
        self.p["loop"].update(W=40.0, L=66.5)
        self.loop, self.aisles = self._field_wall()

    def _field_wall(self):
        Q = self.QUARTER
        pts = []
        for sx, sz, back in ((1, 1, False), (-1, 1, True), (-1, -1, False), (1, -1, True)):
            row = [(x * sx, z * sz) for x, z in Q]
            pts += row[::-1] if back else row
        n = len(pts)
        loop, aisles, s = [], [], 0.0
        for i in range(n + 1):
            x, z = pts[i % n]
            (x0, z0), (x1, z1) = pts[(i - 1) % n], pts[(i + 1) % n]
            tx, tz = x1 - x0, z1 - z0
            k = math.hypot(tx, tz)
            nx, nz = tz / k, -tx / k
            if nx * x + nz * z < 0:
                nx, nz = -nx, -nz
            if i:
                s += math.dist((x, z), pts[i - 1])
            loop.append(mm.LoopPoint(x, z, nx, nz, s, abs(nx), abs(nz)))
            aisles.append(round(s, 6))
        return loop, aisles

    def reach(self, lp, name):
        """Distance along a wall point's outward normal to a measured plan curve."""
        key = (name, round(lp.x, 3), round(lp.z, 3))
        cache = self.__dict__.setdefault("_reach", {})
        if key not in cache:
            sx, sz = (1.0 if lp.nx >= 0 else -1.0), (1.0 if lp.nz >= 0 else -1.0)
            x, z, nx, nz = lp.x * sx, lp.z * sz, abs(lp.nx), abs(lp.nz)
            C = SOFI_PLAN[name]
            P = [(C[0][0], -200.0)] + list(C) + [(-200.0, C[-1][1])]
            best = None
            for a, b in zip(P[:-1], P[1:]):
                ex, ez = b[0] - a[0], b[1] - a[1]
                den = nx * ez - nz * ex
                if abs(den) < 1e-9:
                    continue
                t = ((a[0] - x) * ez - (a[1] - z) * ex) / den
                u = ((a[0] - x) * nz - (a[1] - z) * nx) / den
                if t > 0 and -1e-6 <= u <= 1 + 1e-6 and (best is None or t < best):
                    best = t
            cache[key] = best
        return cache[key]

    def section(self, lp):
        q = self.Q
        side = abs(lp.z) <= q["side_z"]
        R = {k: self.reach(lp, k) for k in SOFI_PLAN}
        out = {"side": side, "reach": R}
        w = q["lower"]
        d0 = 1.1
        rows = int(round((R["back"] - d0) / w["tread"]))
        t, a = (R["back"] - d0) / rows, (w["y1"] - w["y0"]) / rows
        out["lower"] = [(d0 + t * i, w["y0"] + a * i * (0.8 + 0.2 * i / rows)) for i in range(rows + 1)]
        out["back"] = (R["back"] + 0.05, w["y1"], q["back_wall"])
        # Keep the rail line and the fascia. The back half is the
        # recessed lounge's short bank of seats behind the circulation path.
        out["walk"] = (R["back"], (R["back"] + R["a"] + 0.85) * 0.5, q["back_wall"])
        out["lounge"] = (R["a"] + 0.85, q["back_wall"] + 0.53, q["a"][0])
        out["a"] = (R["a"], *q["a"])
        out["soffit2"] = (R["a"], R["a"] + 0.85, q["a"][0])
        k = q["tier2"]
        d0 = R["a"] + 0.5
        rows = max(4, int(round((R["b"] - 0.6 - d0) / k["tread"])))
        out["tier2"] = [(d0 + k["tread"] * i, q["a"][1] + 0.1 + k["rise"] * i * (0.85 + 0.15 * i / rows)) for i in range(rows + 1)]
        d, y = out["tier2"][-1]
        out["top2"] = (d, y)
        k = q["tier3"]
        d0 = R["d"] + 0.5
        out["tier3"] = [(d0 + k["tread"] * i, q["d"][1] + 0.1 + k["rise"] * i) for i in range(k["rows"] + 1)]
        out["top3"] = out["tier3"][-1]
        k = q["tier4"]
        d0 = R["e"] + 0.5
        # The upper seating wraps beyond the suite ends on both sides.
        out["high_side"] = abs(lp.z) <= (65.3 if lp.x > 0 and lp.z > 0 else 58.4)
        n = k["side"] if out["high_side"] else k["end"]
        out["tier4"] = [(d0 + k["tread"] * i, q["e"][1] + 0.1 + k["rise"] * i) for i in range(n + 1)]
        out["top4"] = out["tier4"][-1]
        top = out["top4"]
        if out["high_side"]:
            u = q["upper"]
            d0 = R["e"] + u["front"] + 0.5
            out["upper"] = [(d0 + u["tread"] * i, u["base"] + 0.1 + u["rise"] * i) for i in range(u["rows"] + 1)]
            top = out["upper"][-1]
        out["rim"] = (top[0], top[1], top[1] + 1.1, top[0] + 1.4)
        out["facade"] = (max(R["out"], top[0] + 1.6), GRADE, top[1] + 1.1)
        return out

    # -- build ----------------------------------------------------------------------------------------------------------------
    def build(self):
        loop = self.loop
        self.secs = secs = [self.section(lp) for lp in loop]
        n, per = len(loop) - 1, 5
        for k, a in enumerate(range(0, n, per)):
            self._house(k, loop, secs, list(range(a, min(a + per, n) + 1)))
        self.prefix = "sf"
        self._tunnels(loop)
        self._canopy()
        self._columns()
        self._screen()
        self._lights(loop, secs)
        self._end_signs(loop, secs)
        self._end_brackets()
        self.nosebleed = self.CUTAWAY
        self._exterior(loop, secs)
        self._surroundings()
        self._sky()
        self._signs()
        for name in ("sf_etfe_under", "sf_etfe_top", "sf_band"):
            self._split_by_angle(name, 6)
        # Angle splitting copies strip boundaries. Reuse only identical vertices
        # within the same mesh, preserving normals, UV seams and strip order.
        for name, mesh in self.meshes.items():
            if name.startswith(("sf_etfe_", "sf_band")):
                shared = {}
                ids = [shared.setdefault(key, i) for i, key in enumerate(zip(mesh.P, mesh.N, mesh.UV))]
                for strips in mesh.groups.values():
                    for st in strips:
                        st[:] = [ids[i] for i in st]
                mm.compact_mesh(mesh)
        self._clear_crowd()
        return self

    def _stretch(self, m, mat, loop, secs, run, lo, hi, facing, u=1 / 8.0, v=(1.0, 0.0)):
        """One band between two (depth, height) per wall point over a run of indices; ``u`` repeats a metre along the band itself."""
        A = [self.at(loop[i], *lo(secs[i])) for i in run]
        B = [self.at(loop[i], *hi(secs[i])) for i in run]
        L = [0.0]
        for a, b in zip(A[:-1], A[1:]):
            L.append(L[-1] + math.dist(a, b))
        k = max(1, round(L[-1] * u)) / max(L[-1], 1e-6)
        us = [x * k for x in L]
        m.grid(mat, [A, B], [[(t, v[0]) for t in us], [(t, v[1]) for t in us]], facing=facing)

    #: an LED band's repeat along the building (m): one strip of the texture, 512 by 16 at the band's height
    LED_REPEAT = 32.0

    @staticmethod
    def _tunnel_segments(loop):
        """The loop's four corner segments, each filled by a tunnel's hood."""
        return [i for i in range(len(loop) - 1) if {round(abs(loop[i].x), 1), round(abs(loop[i + 1].x), 1)} == {32.8, 28.0}]

    def _between_tunnels(self, loop, acc, repeat):
        """The lowest band's picture, whole strips from one corner tunnel to the next (every club's strip is free of type at its
        joint): a hood never cuts a word, and the little that shows beside it stays plain (12/24, the running game)."""
        cuts, total, pieces, u = self._tunnel_segments(loop), acc[-1], [], 0
        for c, d in zip(cuts, cuts[1:] + cuts[:1]):
            start, end = acc[c + 1], acc[d] + (total if d <= c else 0.0)
            n = max(1, round((end - start) / repeat))
            pieces.append((start, u, n / (end - start)))
            u += n
        out = []
        for a in acc:           # the loop begins inside the last piece: its first points stand one turn (whole strips) earlier
            behind = [q for q in pieces if q[0] <= a + 1e-6]
            start, u0, k = behind[-1] if behind else pieces[-1]
            out.append(u0 + k * (a - start) if behind else u0 - u + k * (a + total - start))
        low = math.floor(min(out))
        return [x - low for x in out]

    def _led(self, m, loop, secs, run, key, row):
        L = self.__dict__.setdefault("_ledline", {})
        depth = (lambda s: 0.0) if key == "ledge" else (lambda s: s["reach"]["b"] + 0.3 if key == "c" else s["reach"][key])
        y0, y1 = self.Q[key]
        if key not in L:
            acc = [0.0]
            for i in range(1, len(loop)):
                acc.append(acc[-1] + math.dist(self.at(loop[i - 1], depth(secs[i - 1]), y0), self.at(loop[i], depth(secs[i]), y0)))
            rep = self.LED_REPEAT * (y1 - y0)
            if key == "ledge":
                L[key] = self._between_tunnels(loop, acc, rep)
            else:
                k = max(1, round(acc[-1] / rep)) / acc[-1]
                L[key] = [a * k for a in acc]
        us = [L[key][i] for i in run]
        a, b = (0.02, 0.48) if row == 0 else (0.52, 0.98)
        m.grid("LIGHT_sf_ribbon", [[self.at(loop[i], depth(secs[i]), y0) for i in run], [self.at(loop[i], depth(secs[i]), y1) for i in run]],
               [[(u, b) for u in us], [(u, a) for u in us]], facing=toward_field)

    def _lower_bays(self, m, run):
        """Cut a short stair and recessed entry into alternate rear aisle landings."""
        for i in run[:-1]:
            lps = self.loop[i:i + 2]
            secs = self.secs[i:i + 2]
            profiles = [s["lower"] for s in secs]
            back = [np.array(self.at(lp, *pr[-1])) for lp, pr in zip(lps, profiles)]
            width = math.dist(*back)
            rise = self.Q["back_wall"] - back[0][1]
            vertical = np.array([0.0, 1.0, 0.0])

            def strip(mat, a, b, c, d, face, repeat=1.0, v=(1.0, 0.0)):
                m.quad(mat, a, b, c, d, (0, v[0]), (repeat, v[0]), (repeat, v[1]), (0, v[1]), facing=face)

            fraction = 0.0
            if i % 2 == 0:
                fraction = 2.1 / width
                start = 2 * ((min(map(len, profiles)) - 5) // 2)
                self._rows_surface(m, "sf_seat", lps, [pr[:start + 1] for pr in profiles], 2)
                self._crowd(m, lps, profiles, landing=(start, fraction))
                front = [np.array(self.at(lp, *pr[start])) for lp, pr in zip(lps, profiles)]
                a, b = front[0], front[0] + fraction * (front[1] - front[0])
                d, c = back[0], back[0] + fraction * (back[1] - back[0])
                # Keep the last rows and their UV phase to the right of the landing.
                u = self.aisle_u(lps[0].s)
                rows = self.p["seats"]["rows_per_v"]
                v = start / rows
                m.quad("sf_seat", b, front[1], back[1], c, (u + fraction, v), (u + 1, v),
                       (u + 1, (len(profiles[1]) - 1) / rows), (u + fraction, (len(profiles[0]) - 1) / rows),
                       facing=up_toward_field)
                # The side cheeks follow the slope. The recessed landing is level.
                delta = (d[1] - a[1]) * vertical
                e, f = d - delta, c - delta
                strip("sf_walk", a, b, f, e, up)
                for p, q, end in ((a, e, d), (b, f, c)):
                    strip("sf_concrete", p, q, end + 0.24 * vertical, p + 0.24 * vertical,
                          lambda pt: b - a if p is a else a - b)
                    strip("sf_frame", p + 0.24 * vertical, end + 0.24 * vertical,
                          end + 1.04 * vertical, p + 1.04 * vertical, toward_field, v=(0.242, 0.006))
                strip("sf_entry", e, f, c + rise * vertical, d + rise * vertical, toward_field)
            else:
                self._rows_surface(m, "sf_seat", lps, profiles, 2)
                self._crowd(m, lps, profiles)
            a = back[0] + fraction * (back[1] - back[0])
            b = back[1]
            h = rise * vertical
            strip("LIGHT_sf_suite", a, b, b + h, a + h, toward_field, 2, (0.975, 0.755))
            strip("sf_frame", a + h, b + h, b + h + 0.91 * vertical, a + h + 0.91 * vertical,
                  toward_field, 3, (0.242, 0.006))

    def _gallery(self, mesh, run, edge, floor, ceiling, above):
        """Stepped spectator apron, recessed glazing and soffit of a suite level."""
        def band(mat, a, b, facing, v=(1.0, 0.0)):
            pitch = 0.07 if floor < 23.0 else (0.059 if floor < 30.0 else 0.082)
            self._stretch(mesh, mat, self.loop, self.secs, run, a, b, facing, u=pitch, v=v)
        def at(d, y):
            return lambda s: (edge(s) + d, floor + y)
        band("sf_pale", at(0, 0), at(0, 0.17), toward_field)
        band("LIGHT_sf_suite", at(0, 0.17), at(1.55, 0.82), up_toward_field, (0.97, 0.51))
        # The club frontage spans the middle three bays. Give the boxes
        # different recesses on each floor and leave open aprons between them.
        def recess(i):
            if abs(self.loop[i].z) <= 15:
                return 3.95 if floor < 24 else 3.4
            return 2.6 if abs(self.loop[i].z) > 44 else 2.4 + 0.35 * ((i + int(floor)) % 3)

        def sill(i, height):
            s = self.secs[i]
            return self.at(self.loop[i], edge(s) + recess(i), height)

        apron = [self.at(self.loop[i], edge(self.secs[i]) + 1.55, floor + 0.82) for i in run]
        glass = [sill(i, floor + 0.82) for i in run]
        head = [sill(i, ceiling) for i in run]
        uv = [[(j, v) for j in range(len(run))] for v in (1, 0)]
        mesh.grid("sf_concrete", [apron, glass], uv, facing=up)
        band("sf_frame", at(0.0, 0.17), at(0.0, 0.94), toward_field, (0.24, 0.006))
        for j, i in enumerate(run[:-1]):
            mid = abs(self.loop[i].z + self.loop[i + 1].z) / 2
            club = mid <= (10.0 if floor < 24 else 0.01)
            style = 1 if club else (2 if (i + int(floor)) % 2 else 0)
            v = (style * 21 + 1) / 128
            u = (i % 2) * 0.5 if club else (0.38 if i % 2 else 0.0)
            end = u + (0.5 if club else (0.67 if floor > 30 else 1.0))
            mesh.quad("LIGHT_sf_suite", glass[j], glass[j + 1], head[j + 1], head[j],
                      (u, v + 0.14), (end, v + 0.14), (end, v), (u, v), facing=toward_field)
        soffit = [self.at(self.loop[i], above(self.secs[i]), ceiling) for i in run]
        terrace = above(self.secs[run[0]]) > edge(self.secs[run[0]]) + recess(run[0])
        mesh.grid("sf_concrete" if terrace else "sf_dark", [head, soffit], uv, facing=up if terrace else down)
        if terrace:
            lip = [self.at(self.loop[i], edge(self.secs[i]) + 2.2, ceiling) for i in run]
            mesh.grid("sf_concrete", [lip, head], uv, facing=down)
        # Vertical mullions at the major divisions, set onto the front ledge.
        for i in run[:-1]:
            lp, s = self.loop[i], self.secs[i]
            # From the seat riser to the underside of the slab above.
            if abs(lp.z) <= 5.0:
                continue  # uninterrupted central glazing
            depth = min(recess(i) - 0.16, max(0.4, above(s) - edge(s) + 0.1))
            bottom = floor + 0.17 + min(1.0, depth / 1.55) * 0.65
            centre = np.array(self.at(lp, edge(s) + depth, (bottom + ceiling) / 2))
            tangent = np.array([lp.nz, 0.0, -lp.nx]) * 0.19
            dy = np.array([0, (ceiling - bottom) / 2, 0])
            mesh.quad("sf_white", centre - tangent - dy, centre + tangent - dy,
                      centre + tangent + dy, centre - tangent + dy,
                      (0, 1), (1, 1), (1, 0), (0, 0), facing=toward_field)

    def _press_stair(self, m, i):
        """Two returning flights at the north end of the east suites (so16)."""
        lp, sec = self.loop[i], self.secs[i]
        vertical = np.array([0., 1., 0.])
        across = np.array([lp.nz, 0., -lp.nx])
        outward = np.array([lp.nx, 0., lp.nz])
        centre = np.array(self.at(lp, sec["reach"]["b"] + 1.2, 0.0))

        def point(u, y, setback):
            return centre + across * u + vertical * y + outward * setback

        def slab(p, q, rear_p, rear_q):
            m.quad("sf_concrete", p, q, rear_q, rear_p,
                   (0, 0), (1, 0), (1, 1), (0, 1), facing=up)
            m.quad("sf_pale", p - vertical * 0.15, q - vertical * 0.15, q, p,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=toward_field)
            m.quad("sf_frame", p, q, q + vertical * 0.94, p + vertical * 0.94,
                   (0, 0.24), (1, 0.24), (1, 0.006), (0, 0.006), facing=toward_field)

        # Snap the landings to the actual fascia segments. Both flights fit
        # below the existing upper ribbon, clear of the board and the seats.
        def landing(y, offset, front):
            adjacent = self.loop[i + 1]
            end = np.array(self.at(adjacent, self.secs[i + 1]["reach"]["b"] + 1.2 + offset, y))
            base = point(0, y, offset)
            axis = end - base
            edge = axis / math.np_dot(axis, across)
            slab(point(-1.45, y, front), point(-2.65, y, front),
                 base - edge * 1.45, base - edge * 2.65)
        landing(22.0, 0.0, -2.95)
        landing(24.6, 0.65, -1.7)
        slab(point(1.45, 23.3, -2.95), point(2.65, 23.3, -2.95),
             point(1.45, 23.3, -0.45), point(2.65, 23.3, -0.45))
        for sign, y, d in ((1, 22.0, -2.95), (-1, 23.3, -1.7)):
            slab(point(-1.45 * sign, y, d), point(1.45 * sign, y + 1.3, d),
                 point(-1.45 * sign, y, d + 1.25), point(1.45 * sign, y + 1.3, d + 1.25))

    def _house(self, k, loop, secs, idx):
        q = self.Q
        a, b, c = (self.meshes.setdefault(f"sf_bowl{k:02d}_{x}", Mesh(f"sf_bowl{k:02d}_{x}")) for x in "abc")
        S = self._stretch
        out_ = lambda p: -toward_field(p)  # noqa: E731

        def runs(test):
            res, cur = [], []
            for i in idx[:-1]:
                if test(i, i + 1):
                    cur = cur or [i]
                    cur.append(i + 1)
                elif cur:
                    res.append(cur)
                    cur = []
            return res + ([cur] if cur else [])

        def seats(m, key, run, ceiling=None):
            lps, prof = [loop[i] for i in run], [secs[i][key] for i in run]
            ledge = {"tier2": "a", "tier3": "d", "tier4": "e"}.get(key)
            if ledge:
                S(m, "sf_concrete", loop, secs, run, lambda s: (s["reach"][ledge], q[ledge][1]),
                  lambda s: s[key][0], up)
            self._rows_surface(m, "sf_seat", lps, prof, 2)
            self._crowd(m, lps, prof, ceiling=ceiling)
        # the field wall under its LED ledge, the 100 level, the pale wall behind it and the lounge under the 200 level
        S(a, "LIGHT_sf_wall", loop, secs, idx, lambda s: (0.0, 0.0), lambda s: (0.0, q["ledge"][0]), toward_field, u=1 / 16.0)
        self._led(a, loop, secs, idx, "ledge", 0)
        S(a, "sf_concrete", loop, secs, idx, lambda s: (0.0, q["ledge"][1]), lambda s: s["lower"][0], up_toward_field, v=(0.0, 0.15))
        self._lower_bays(a, idx)
        # Front safety rail follows the ledge, interrupted by the four tunnel hoods.
        for run in runs(lambda i, j: {abs(loop[i].x), abs(loop[j].x)} != {32.8, 28.0}):
            S(a, "sf_frame", loop, secs, run, lambda s: (0.0, q["ledge"][1]),
              lambda s: (0.0, q["ledge"][1] + 0.8), toward_field, u=0.22, v=(0.24, 0.006))
        # Aisle centre rails share the slope changes of the seating surface.
        for i in idx[:-1]:
            for mesh, key in ((a, "lower"), (b, "tier2"), (c, "upper")):
                if key == "upper" and not (secs[i - 1]["high_side"] and secs[i + 1]["high_side"]):
                    continue  # solid end cheek occupies this line
                if key not in secs[i]:
                    continue
                pr = secs[i][key]
                last = len(pr) - 1
                if key == "lower" and i % 2 == 0:
                    last = 2 * ((min(len(pr), len(secs[i + 1][key])) - 5) // 2)
                ks = list(range(0, last, self.p["seats"]["rows_per_grid"])) + [last]
                pts = [[self.at(loop[i], pr[k][0], pr[k][1] + h) for k in ks] for h in (0.0, 0.86)]
                uv = [[(pr[k][0] / 5.0, v) for k in ks] for v in (0.24, 0.006)]
                mesh.grid("sf_frame", pts, uv)
        pavement = [[self.at(loop[i], secs[i]["walk"][j], q["back_wall"]) for i in idx] for j in (0, 1)]
        a.grid("sf_entry", pavement, [[(0.34, 0.48)] * len(idx)] * 2, facing=up)
        S(a, "LIGHT_sf_suite", loop, secs, idx, lambda s: s["walk"][1:], lambda s: s["lounge"][:2],
          up_toward_field, u=0.10, v=(0.735, 0.51))
        S(a, "LIGHT_sf_suite", loop, secs, idx, lambda s: s["lounge"][:2], lambda s: s["lounge"][::2], toward_field, u=0.065, v=(0.147, 0.012))
        S(a, "sf_dark", loop, secs, idx, lambda s: s["soffit2"][::2], lambda s: s["soffit2"][1:], down)
        self._led(b, loop, secs, idx, "a", 0)
        side = runs(lambda i, j: secs[i]["side"] and secs[j]["side"])
        ends = runs(lambda i, j: not (secs[i]["side"] and secs[j]["side"]))
        for run in side:
            seats(b, "tier2", run, ceiling=[(secs[i]["reach"]["b"], q["b"][0]) for i in run])
        for run in ends:
            seats(b, "tier2", run)
        rb = lambda s: s["reach"]["b"]  # noqa: E731
        for run in side:                                     # the two floors of suites hang over the back of the 200 level
            S(b, "LIGHT_sf_concourse", loop, secs, run, lambda s: (rb(s) + 3.0, s["top2"][1]), lambda s: (rb(s) + 3.0, q["b"][0]), toward_field)
            S(b, "sf_concrete", loop, secs, run, lambda s: s["top2"], lambda s: (rb(s) + 3.0, s["top2"][1]), up)
            S(b, "sf_dark", loop, secs, run, lambda s: (rb(s) + 0.02, q["b"][0]), lambda s: (rb(s) + 3.0, q["b"][0]), down)
            self._led(b, loop, secs, run, "b", 1)
            self._led(b, loop, secs, run, "c", 0)
            for offset, floor, ceiling, next_edge in (
                    (0.0, q["b"][1], q["c"][0], lambda s: rb(s) + 0.3),
                    (0.3, q["c"][1], q["d"][0], lambda s: s["reach"]["d"])):
                self._gallery(b, run, lambda s: rb(s) + offset, floor, ceiling, next_edge)
        # Stepped corner returns. The east press side extends farther north.
        def gallery_end(i):
            lp = loop[i]
            return abs(lp.z) <= (58.4 if lp.x < 0 and lp.z > 0 else 52.6)
        wings = runs(lambda i, j: gallery_end(i) and gallery_end(j) and not (secs[i]["side"] and secs[j]["side"]))
        if 14 in idx[:-1]:
            self._press_stair(b, 14)
        for run in wings:
            edge = lambda s: rb(s) + 1.2
            S(b, "LIGHT_sf_concourse", loop, secs, run, lambda s: (edge(s), s["top2"][1] + 0.9),
              lambda s: (edge(s), 22.0), toward_field)
            for floor, ceiling, step in ((22.0, 24.6, 0.0), (24.6, q["d"][0], 0.65)):
                self._gallery(b, run, lambda s: edge(s) + step, floor, ceiling,
                              lambda s: edge(s) + 0.65 if not step else s["reach"]["d"])
        far = lambda s: s["facade"][0]  # noqa: E731
        for run in ends:                                     # the open level behind the 200 level: walk, trusses, the planted slope outside
            S(b, "sf_dark", loop, secs, run, lambda s: s["top2"], lambda s: (s["top2"][0], s["top2"][1] + 0.9), toward_field)
            S(b, "sf_concrete", loop, secs, run, lambda s: (s["top2"][0], s["top2"][1] + 0.9), lambda s: (far(s), s["top2"][1] + 0.9), up)
            S(b, "sf_frame", loop, secs, run, lambda s: (s["top2"][0], s["top2"][1] + 0.9),
              lambda s: (s["top2"][0], s["top2"][1] + 1.85), toward_field, u=0.19, v=(0.24, 0.006))
            S(b, "sf_canyon", loop, secs, run, lambda s: (far(s), s["top2"][1] + 0.4), lambda s: (far(s), GRADE), toward_field, u=1 / 68.0)
        for run in runs(lambda i, j: not (gallery_end(i) and gallery_end(j))):
            S(b, "sf_truss", loop, secs, run, lambda s: (s["reach"]["d"] + 9.0, s["top2"][1] + 0.9), lambda s: (s["reach"]["d"] + 9.0, q["d"][0]), toward_field, u=1 / 24.0)
            S(b, "sf_dark", loop, secs, run, lambda s: (s["reach"]["d"], q["d"][0]), lambda s: (s["reach"]["d"] + 9.5, q["d"][0]), down)
        # the 300 level and the short 400 level behind their LED bands
        self._led(c, loop, secs, idx, "d", 1)
        seats(c, "tier3", idx)
        t3, t4 = (lambda s: s["top3"]), (lambda s: s["top4"])
        side = runs(lambda i, j: secs[i]["high_side"] and secs[j]["high_side"])
        ends = runs(lambda i, j: not (secs[i]["high_side"] and secs[j]["high_side"]))
        for run in side:
            S(c, "LIGHT_sf_concourse", loop, secs, run, t3, lambda s: (t3(s)[0], 33.0), toward_field)
            S(c, "sf_dark", loop, secs, run, lambda s: (s["reach"]["e"] - 1.0, 33.0), lambda s: (t3(s)[0], 33.0), down)
            S(c, "sf_pale", loop, secs, run, lambda s: (s["reach"]["e"] - 1.0, 33.0), lambda s: (s["reach"]["e"] - 1.0, 33.9), toward_field)
            self._gallery(c, run, lambda s: s["reach"]["e"] - 1.0, 33.9, q["e"][0],
                          lambda s: s["reach"]["e"])
        for run in ends:
            S(c, "sf_dark", loop, secs, run, t3, lambda s: (t3(s)[0], t3(s)[1] + 1.0), toward_field)
            S(c, "sf_concrete", loop, secs, run, lambda s: (t3(s)[0], t3(s)[1] + 1.0), lambda s: (t3(s)[0] + 2.0, t3(s)[1] + 1.0), up)
            S(c, "LIGHT_sf_concourse", loop, secs, run, lambda s: (t3(s)[0] + 2.0, q["d"][0]), lambda s: (t3(s)[0] + 2.0, t3(s)[1] + 1.0), out_)   # lit terraces from outside (2020 and 2021 photographs)
            S(c, "sf_frame", loop, secs, run, lambda s: (t3(s)[0], t3(s)[1] + 1.0),
              lambda s: (t3(s)[0], t3(s)[1] + 1.96), toward_field, u=0.19, v=(0.24, 0.006))
            S(c, "sf_truss", loop, secs, run, lambda s: (t3(s)[0] + 1.0, t3(s)[1] + 1.0), lambda s: (t3(s)[0] + 1.0, q["e"][0]), toward_field, u=1 / 24.0)
            S(c, "sf_dark", loop, secs, run, lambda s: (s["reach"]["e"] + 0.02, q["e"][0]), lambda s: (t4(s)[0] + 1.4, q["e"][0]), down)
            S(c, "sf_pale", loop, secs, run, t4, lambda s: (t4(s)[0], t4(s)[1] + 1.0), toward_field)
            S(c, "sf_concrete", loop, secs, run, lambda s: (t4(s)[0], t4(s)[1] + 1.0), lambda s: (t4(s)[0] + 1.4, t4(s)[1] + 1.0), up)
            S(c, "sf_frame", loop, secs, run, lambda s: (t4(s)[0] + 1.4, t4(s)[1] + 1.0),
              lambda s: (t4(s)[0] + 1.4, t4(s)[1] + 1.92), toward_field, u=0.21, v=(0.24, 0.006))
            S(c, "LIGHT_sf_concourse", loop, secs, run, lambda s: (t4(s)[0] + 1.4, q["e"][0]), lambda s: (t4(s)[0] + 1.4, t4(s)[1] + 1.0), out_)
        self._led(c, loop, secs, idx, "e", 1)
        seats(c, "tier4", idx)
        # the 500 level, on the sides only
        u = q["upper"]
        f = lambda s: s["reach"]["e"] + u["front"]  # noqa: E731
        for run in side:
            S(c, "LIGHT_sf_concourse", loop, secs, run, t4, lambda s: (t4(s)[0], u["foot"]), toward_field)
            S(c, "sf_dark", loop, secs, run, lambda s: (f(s), u["foot"]), lambda s: (t4(s)[0], u["foot"]), down)
            S(c, "LIGHT_sf_concourse", loop, secs, run, lambda s: (f(s), u["foot"]), lambda s: (f(s), u["base"]), toward_field, u=0.075)
            S(c, "sf_concrete", loop, secs, run, lambda s: (f(s), u["base"]), lambda s: s["upper"][0], up)
            S(c, "sf_frame", loop, secs, run, lambda s: (f(s), u["base"]),
              lambda s: (f(s), u["base"] + 0.85), toward_field, u=0.18, v=(0.24, 0.006))
            seats(c, "upper", run)
            S(c, "sf_concrete", loop, secs, run, lambda s: s["rim"][:2], lambda s: s["rim"][::2], toward_field)
            S(c, "sf_concrete", loop, secs, run, lambda s: s["rim"][::2], lambda s: (far(s), s["rim"][2]), up)
            S(c, "sf_back", loop, secs, run, lambda s: (far(s), GRADE), lambda s: (far(s), s["rim"][2]), out_, u=1 / 16.0)
        for i in idx[:-1]:                                   # the cut ends of the suites and of the 500 level beside the open ends
            if gallery_end(i) != gallery_end(i + 1):
                j, o = (i, i + 1) if gallery_end(i) else (i + 1, i)
                s, lp = secs[j], loop[j]
                normal = np.array([loop[o].x - lp.x, 0, loop[o].z - lp.z])
                pts = [self.at(lp, x, y) for x, y in ((rb(s) + 1.2, s["top2"][1] + 0.9),
                       (rb(s) + 4.45, s["top2"][1] + 0.9), (rb(s) + 4.45, 27.2), (rb(s) + 1.2, 27.2))]
                b.quad("sf_back", *pts, (0, 0.5), (0.25, 0.5), (0.25, 0), (0, 0), facing=lambda p: normal)
            if secs[i]["side"] != secs[i + 1]["side"]:
                j, o = (i, i + 1) if secs[i]["side"] else (i + 1, i)
                lp, s = loop[j], secs[j]
                w = np.array([loop[o].x - lp.x, 0.0, loop[o].z - lp.z])
                pts = [self.at(lp, d, y) for d, y in ((rb(s), 20.0), (far(s), 20.0), (far(s), 27.2), (rb(s), 27.2))]
                b.quad("sf_back", *pts, (0, 0.5), (2, 0.5), (2, 0), (0, 0), facing=lambda p: w)
            if secs[i]["high_side"] != secs[i + 1]["high_side"]:
                j, o = (i, i + 1) if secs[i]["high_side"] else (i + 1, i)
                lp, s = loop[j], secs[j]
                w = np.array([loop[o].x - lp.x, 0.0, loop[o].z - lp.z])
                # Close each return against the exact last aisle, from the
                # concourse to the parapet. Keep the floors horizontal as the
                # stair climbs and expose a light stringer along its edge.
                def cheek(material, points, uv):
                    b.quad(material, *(self.at(lp, d, y) for d, y in points),
                           *uv, facing=lambda p: w)

                def return_wall(front, rear, lo, hi):
                    points = [front, (rear, lo), (rear, hi), (front[0], hi)]
                    cheek("sf_back", points, [((d - rear) / 16, (hi - y) / 12) for d, y in points])

                rear = far(s)
                return_wall((s["reach"]["e"] - 1.0, GRADE), rear, GRADE, u["foot"])
                toe, head = s["upper"][0], s["upper"][-1]
                edge = [(f(s), u["foot"]), (rear, u["foot"]),
                        (rear, head[1] - 0.42), (head[0], head[1] - 0.42)]
                cheek("sf_back", edge, [((d - rear) / 16, (u["foot"] - y) / 12) for d, y in edge])
                cheek("sf_concrete", [(f(s), u["foot"]), edge[-1], head, toe],
                      [(0, 1), (2, 1), (2, 0), (0, 0)])
                cheek("sf_concrete", [(f(s), u["foot"]), toe, (f(s), u["base"]), (f(s), u["foot"])],
                      [(0, 1), (1, 0), (0, 0), (0, 1)])
                return_wall(edge[-1], rear, head[1] - 0.42, s["rim"][2])
                cheek("sf_frame", [toe, head, (head[0], head[1] + 1.1), (toe[0], toe[1] + 1.1)],
                      [(0, 0.24), (4, 0.24), (4, 0.006), (0, 0.006)])
                cheek("sf_frame", [(head[0], s["rim"][2]), (rear, s["rim"][2]),
                       (rear, s["rim"][2] + 1), (head[0], s["rim"][2] + 1)],
                      [(0, 0.24), (1, 0.24), (1, 0.006), (0, 0.006)])

    def _tunnels(self, loop):
        """Recessed, lit entries beneath the four sloping corner hoods."""
        m = self.meshes.setdefault("sf_tunnels", Mesh("sf_tunnels"))
        cuts = self._tunnel_segments(loop)
        mid = {"s23": 0.0, "s40": 0.14}.get(self.venue, 0.105)          # the board over a mouth: RAMS RAMS, the game's mark, the bolt, whole
        u0, u1 = mid - 0.085, mid + 0.085
        for i in range(len(loop) - 1):
            a, b = loop[i], loop[i + 1]
            if i not in cuts:
                continue
            c = np.array([(a.x + b.x) / 2, 0.0, (a.z + b.z) / 2])
            n = np.array([-(a.nx + b.nx), 0.0, -(a.nz + b.nz)])
            n = n / math.np_norm(n)
            r = np.array([n[2], 0.0, -n[0]])
            # 2026 pictures: a mouth 3 m high, over it the sloped hood in the club's wall colour with the building's name, the board on top
            h, e = r * 3.0, np.array([0.0, 1.0, 0.0])
            front, back = c + n * 0.45, c - n * 0.35
            out = lambda p_, n=n: n  # noqa: E731
            # Keep the wall continuous behind the recessed mouth. Jambs and
            # soffit close the space up to the existing sloping board.
            sill = c + n * 0.20
            m.quad("sf_portal", sill - h, sill + h, sill + h + e * 2.9, sill - h + e * 2.9,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=out)
            # Radiused jambs, returned right to the wall. Use the slate
            # and brushed edge swatches from the portal at a constant UV.
            slate, edge = (0.34, 0.48), (0.5, 0.48)
            def trim(p, q, u, v, normal, uv=slate):
                m.quad("sf_entry", p, q, u, v, uv, uv, uv, uv, facing=lambda pt: normal)

            arch = [(-2.86, 0), (-2.86, 1.93), (-2.75, 2.35), (-2.47, 2.64), (-2.02, 2.76)]
            arch += [(-x, y) for x, y in reversed(arch)]
            rim = [(-3, 0), (-3, 1.93), (-3, 2.9), (-2.47, 2.9), (-2.02, 2.9)]
            rim += [(-x, y) for x, y in reversed(rim)]
            def line(base, path):
                return [base + r * x + e * y for x, y in path]
            m.grid("sf_portal", [line(front, rim), line(front, arch), line(sill, arch)],
                   [[uv] * len(arch) for uv in (slate, slate, slate)], facing=out)
            for sign in (-1, 1):
                g = sign * h
                trim(c + g, front + g, front + g + e * 2.9, c + g + e * 2.85, sign * r)
            m.quad("LIGHT_sf_end", front - h + e * 2.9, front + h + e * 2.9, back + h + e * 4.5, back - h + e * 4.5, (0.975, 0.06), (0.995, 0.06), (0.995, 0.02), (0.975, 0.02), facing=out)
            t = n * 0.06 + e * 0.03
            p0, p1 = front * 0.62 + back * 0.38 + e * 3.51 + t, front * 0.30 + back * 0.70 + e * 4.02 + t
            m.quad("sf_letters_screen", p0 - r * 2.0, p0 + r * 2.0, p1 + r * 2.0, p1 - r * 2.0, (0, 1), (1, 1), (1, 0), (0, 0), facing=out)
            o = back + n * 0.02
            # A narrow cap behind the fixed ribbon slopes directly down
            # to the first tread. No box or crowd inside the hood.
            row = [np.array(self.at(lp, *self.secs[j]["lower"][0]))
                   for j, lp in ((i, a), (i + 1, b))]
            def foot(sign):
                return row[0] + (row[1] - row[0]) * ((sign * 3.0 - math.np_dot(row[0] - c, r))
                                                    / math.np_dot(row[1] - row[0], r))
            peak = o + e * 5.4
            ridge = peak - n * 0.19
            fold = c - n * 0.57 + e * 4.44
            trim(peak - h, peak + h, ridge + h, ridge - h, e, edge)
            trim(ridge - h, ridge + h, fold + h, fold - h, -n)
            trim(fold - h, fold + h, foot(1), foot(-1), -n)
            join = back + e * 4.5
            trim(join - h, join + h, join + h + n * 0.02, join - h + n * 0.02, -e)
            for sign in (-1, 1):
                g = h * sign
                top, root = join + g, front + g + e * 2.9
                # The tiny step under the board makes this a concave
                # polygon. Triangulate the whole cheek, sharing each edge.
                outline = [root, top, top + n * 0.02, peak + g, ridge + g,
                           fold + g, foot(sign), c + g + e * 2.85]
                ids = [m.v(p, slate, r * sign) for p in outline]
                for tri in _triangulate([(math.np_dot(n, p - c), p[1]) for p in outline]):
                    # n cross vertical points towards -r.
                    m.strip("sf_entry", [ids[j] for j in (tri if sign < 0 else tri[::-1])])
            m.quad("LIGHT_sf_ribbon", o - h + e * 4.5, o + h + e * 4.5, o + h + e * 5.4, o - h + e * 5.4, (u0, 0.48), (u1, 0.48), (u1, 0.02), (u0, 0.02), facing=out)
        self._corner_panels(m, loop)
        # the play clocks: a black board on the wall between the corner tunnel and the goal, left of it as the field sees it (2026 pictures)
        self.clock_spots = {}
        for zs in (1, -1):
            x, z, nx, nz = _wall_point(self, 12.0 * zs, zs * 70.0)
            n, r = np.array([-nx, 0.0, -nz]), np.array([-nz, 0.0, nx])
            c = np.array([x, 1.15, z]) + n * 0.2
            r = r if r[0] * -zs > 0 else -r
            m.box("sf_dark", c, (tuple(r), (0.0, 1.0, 0.0), tuple(n)), (1.6, 0.85, 0.2), uvscale=0.1)
            self.clock_spots[zs] = (c + n * 0.24, r)

    def _corner_panels(self, m, loop, length=13.0):
        """The home club's lettering on the wall between each corner tunnel and the sideline (2026 pictures: RAMS HOUSE; the bolt)."""
        L = loop[:-1]
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                P = sorted((lp for lp in L if lp.x * sx >= 32.7 and lp.z * sz > 0), key=lambda lp: abs(lp.x) - abs(lp.z))
                run, d = [P[0]], 0.0
                for q in P[1:]:
                    d += math.dist((q.x, q.z), (run[-1].x, run[-1].z))
                    run.append(q)
                    if d >= length:
                        break
                a, b, n = run[0], run[-1], run[len(run) // 2]
                if (b.x - a.x) * -n.nz + (b.z - a.z) * n.nx < 0:          # left to right as the field sees it
                    run = run[::-1]
                us = [0.0]
                for q0, q1 in zip(run[:-1], run[1:]):
                    us.append(us[-1] + math.dist((q0.x, q0.z), (q1.x, q1.z)))
                us = [u / us[-1] for u in us]
                rows = [[(q.x - q.nx * 0.15, y, q.z - q.nz * 0.15) for q in run] for y in (0.05, 1.95)]
                m.grid("LIGHT_sf_end", rows, [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=toward_field)

    # -- the Infinity Screen --------------------------------------------------------------------------------------------------
    def wave(self, z):
        q = self.Q["screen"]
        t = min(max((abs(z) - q["wave"][0]) / (q["wave"][1] - q["wave"][0]), 0.0), 1.0)
        return t * t * (3.0 - 2.0 * t)

    def screen_heights(self, z):
        """(black band's foot, picture's foot, top) of the ring at a distance ``z`` from midfield: deep along the sides, short at the ends."""
        q, t = self.Q["screen"], self.wave(z)
        return tuple(q[a] + (q[b] - q[a]) * t for a, b in (("bottom", "end_bottom"), ("foot", "end_foot"), ("top", "end_top")))

    #: the score panel's half width on the outer face (m): plain black behind the live digits (nothing else may show through them)
    SCORE_HALF = 9.6

    def _screen(self):
        q = self.p["screen"]
        m = self.meshes.setdefault("sf_screen", Mesh("sf_screen"))
        self.screen_panels = []
        rims = {}
        y0, yf, y1 = self.screen_heights(0.0)
        for face, a, b, outward in (("outer", q["a"], q["b"], 1.0), ("inner", q["a"] - q["depth"], q["b"] - q["depth"], -1.0)):
            loop = np.array(superellipse(a, b, q["exponent"], 720))
            seg = math.np_norm(np.diff(np.vstack([loop, loop[:1]]), axis=0), axis=1)
            cum = np.concatenate([[0], np.cumsum(seg)])
            per = cum[-1]
            foot = yf if face == "outer" else y0 + 0.5
            h = y1 - 0.45 - foot
            W = h * self.FEED_ASPECT
            zones = []                                      # (centre, half width, kind)
            if face == "outer":
                self.score_at = W / 2 + 0.5 + self.SCORE_HALF
            for s_c in (0.0, per / 2):
                zones.append((s_c, W / 2, "feed"))
                if face == "outer":
                    zones.append(((s_c + W / 2 + 0.5 + self.SCORE_HALF) % per, self.SCORE_HALF, "score"))

            def signed(sv, c, per=per):
                return ((sv - c + per / 2) % per) - per / 2

            def at(sv, loop=loop, cum=cum, per=per):
                sv = sv % per
                i = min(int(np.searchsorted(cum, sv, side="right") - 1), len(loop) - 1)
                t = (sv - cum[i]) / max(cum[i + 1] - cum[i], 1e-9)
                return loop[i] * (1 - t) + loop[(i + 1) % len(loop)] * t

            rims[face] = (at, per)
            edges = sorted({(c + e) % per for c, w, _k in zones for e in (-w, w)})
            base = [per * k / q["segments"] for k in range(q["segments"])]
            base = [s for s in base if all(abs(signed(s, e)) > 0.9 for e in edges)]
            cuts = sorted(edges + base)
            # whole pictures only: each arc between two windows holds a whole number of them, cut by no window
            arcs, E = [], sorted(((c - w) % per, (c + w) % per) for c, w, _k in zones)
            for i_, (_a, e0) in enumerate(E):
                L = (E[(i_ + 1) % len(E)][0] - e0) % per
                if L > 5.0:                              # the ring is lower at the ends: a picture's share of the arc follows the height there
                    step = [(k_ + 0.5) * L / 96 for k_ in range(96)]
                    tall = [self.screen_heights(at(e0 + v_)[1]) for v_ in step]
                    turn = np.concatenate([[0], np.cumsum([L / 96 / ((t_[2] - 0.45 - (t_[1] if face == "outer" else t_[0] + 0.5)) * self.panel_aspect) for t_ in tall])])
                    arcs.append((e0, L, turn * max(1, round(float(turn[-1]))) / turn[-1]))
            for k, sa in enumerate(cuts):
                sb_ = cuts[(k + 1) % len(cuts)] + (per if k == len(cuts) - 1 else 0.0)
                smid = 0.5 * (sa + sb_)
                pa, pb = at(sa), at(sb_)
                ha, hb = self.screen_heights(pa[1]), self.screen_heights(pb[1])
                lo = (lambda s: s[1]) if face == "outer" else (lambda s: s[0] + 0.5)
                V = lambda p, y: np.array([p[0], y, p[1]])  # noqa: E731
                A0, B0, A1, B1 = V(pa, lo(ha)), V(pb, lo(hb)), V(pa, ha[2] - 0.45), V(pb, hb[2] - 0.45)
                c_out = np.array([(pa[0] + pb[0]) / 2, 0.0, (pa[1] + pb[1]) / 2]) * outward
                fc = lambda p, c=c_out: c  # noqa: E731
                kind = next(((c, w, t) for c, w, t in zones if abs(signed(smid, c)) <= w + 1e-6), None)
                if kind and kind[2] == "feed":
                    c, w, _t = kind
                    fa, fb = (signed(sa, c) + w) / (2 * w), (signed(sb_, c) + w) / (2 * w)
                    if outward > 0:
                        fa, fb = 1 - fa, 1 - fb
                    U, (v0, v1) = self.FEED_U, self.FEED_V
                    ua, ub = U[0] + (U[1] - U[0]) * fa, U[0] + (U[1] - U[0]) * fb
                    m.quad("jumbo_tron", A0, B0, B1, A1, (ua, v1), (ub, v1), (ub, v0), (ua, v0), facing=fc)
                    self.screen_panels.append((A0, B0, B1, A1))
                elif kind or not any((smid - t[0]) % per < t[1] for t in arcs):
                    m.quad("sf_dark", A0, B0, B1, A1, (0, 1), (1, 1), (1, 0), (0, 0), facing=fc)
                else:
                    e0, L, tiles = next(t for t in arcs if (smid - t[0]) % per < t[1])
                    va = (sa - e0 + 1.0) % per - 1.0
                    ua, ub = (float(np.interp(v_, [k_ * L / 96 for k_ in range(97)], tiles)) for v_ in (va, va + sb_ - sa))
                    if outward > 0:
                        ua, ub = -ua, -ub
                    m.quad("LIGHT_sf_screen", A0, B0, B1, A1, (ua, 1), (ub, 1), (ub, 0), (ua, 0), facing=fc)
                bands = [(ha[2] - 0.45, hb[2] - 0.45, ha[2], hb[2])] + ([(ha[0], hb[0], ha[1], hb[1])] if face == "outer" else [(ha[0], hb[0], ha[0] + 0.5, hb[0] + 0.5)])
                for l0, l1, t0, t1 in bands:
                    m.quad("sf_dark", V(pa, l0), V(pb, l1), V(pb, t1), V(pa, t0), (0, 1), (1, 1), (1, 0), (0, 0), facing=fc)
        n = q["segments"]
        (at_o, per_o), (at_i, per_i) = rims["outer"], rims["inner"]
        for k in range(n):
            pa, pb, ia, ib = at_o(per_o * k / n), at_o(per_o * (k + 1) / n), at_i(per_i * k / n), at_i(per_i * (k + 1) / n)
            ha, hb = self.screen_heights(pa[1]), self.screen_heights(pb[1])
            for j, f in ((0, down), (2, up)):
                m.quad("sf_dark", (pa[0], ha[j], pa[1]), (pb[0], hb[j], pb[1]), (ib[0], hb[j], ib[1]), (ia[0], ha[j], ia[1]), (0, 0), (1, 0), (1, 1), (0, 1), facing=f)
        self.screen_rim = rims
        self.markers["jumbo"] = [(0.0, 45.0, q["b"] * 0.6), (0.0, 45.0, -q["b"] * 0.6)]
        for s_c in (0.0, per_o / 2):                         # SoFi Stadium on the black band of each long side
            p, t = at_o(s_c), at_o(s_c + 0.5) - at_o(s_c - 0.5)
            t = t / math.np_norm(t)
            nrm = np.array([t[1], 0.0, -t[0]])
            nrm = nrm if math.np_dot(nrm, [p[0], 0.0, p[1]]) > 0 else -nrm
            right = np.cross(-nrm, (0.0, 1.0, 0.0))
            right = right / math.np_norm(right) * 9.6
            c, hv = np.array([p[0], y0 + 1.6, p[1]]) + nrm * 0.45, np.array([0.0, 2.4, 0.0])
            m.quad("sf_letters_screen", c - right, c + right, c + right + hv, c - right + hv, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=nrm: f)
        self._suspension(m, at_o, at_i, per_o, per_i)

    def _suspension(self, m, outer, inner, perimeter, inside):
        """Cross-field trusses anchored inside the compression ring. Use the actual
        chords of the board cap for the feet, and the lower truss chords for the heads."""
        count = self.p["screen"]["segments"]
        cap = [(outer(perimeter * i / count) + inner(inside * i / count)) * 0.5
               for i in range(count + 1)]
        heights = [self.screen_heights(outer(perimeter * i / count)[1])[2] for i in range(count + 1)]

        def hanger(x, z, foot, head, width, top_x=None):
            # Diagonal webs keep both faces out of the plane of the roof truss.
            for dx, dz in ((width, width), (-width, width)):
                p, q = (x - dx, foot, z - dz), (x + dx, foot, z + dz)
                tx = x if top_x is None else top_x
                r, s = (tx + dx, head, z + dz), (tx - dx, head, z - dz)
                v = (head - foot) / (width * 10.0)
                m.quad("LIGHT_sf_web", p, q, r, s, (0, 0.76), (0, 0.995), (v, 0.995), (v, 0.76))

        def span(axis, coordinate):
            # Intersect the actual polygon, including its eastern return.
            hits = []
            for i, p in enumerate(self.bearings):
                q = self.bearings[i - 1]
                if min(p[axis], q[axis]) <= coordinate < max(p[axis], q[axis]):
                    t = (coordinate - p[axis]) / (q[axis] - p[axis])
                    hits.append(p[1 - axis] + t * (q[1 - axis] - p[1 - axis]))
            return min(hits), max(hits)

        for z in range(-140, 141, 14):
            start, end = span(1, z)
            xs = [start + (end - start) * j / 10 for j in range(11)]
            ys = [self.roof_height(x, z) - 3.85 for x in xs]
            uv = [(x / 11.0, 0.729) for x in xs]
            m.grid("LIGHT_sf_web", [[(x, y + h, z) for x, y in zip(xs, ys)] for h in (0, 1.75)],
                   [uv, [(u, 0.258) for u, _ in uv]])
            m.grid("LIGHT_sf_web", [[(x, y, z + d) for x, y in zip(xs, ys)] for d in (-0.18, 0.18)],
                   [uv, [(u, 0.695) for u, _ in uv]], facing=down)
            if abs(z) <= 42:
                for j, (p, q) in enumerate(zip(cap, cap[1:])):
                    if not min(p[1], q[1]) <= z < max(p[1], q[1]):
                        continue
                    t = (z - p[1]) / (q[1] - p[1])
                    x = p[0] + t * (q[0] - p[0])
                    y = heights[j] + t * (heights[j + 1] - heights[j])
                    hanger(x, z, y, float(np.interp(x, xs, ys)), 0.47)
            if z % 28 == 0 and abs(z) <= 84:
                cat = self.Q["ring"]
                x = cat["a"] * math.sqrt(1.0 - (z / cat["b"]) * (z / cat["b"]))
                for side in (-1, 1):
                    tx = max(start, side * x)
                    hanger(side * x, z, cat["y"], float(np.interp(tx, xs, ys)), 0.16, tx)
        for x in range(-90, 109, 12):
            start, end = span(0, x)
            zs = [start + (end - start) * j / 10 for j in range(11)]
            if x == -90:
                m.grid("LIGHT_sf_web", [[(x, self.roof_height(x, z) - h, z) for z in zs] for h in (3.85, 2.10)],
                       [[(z / 11.0, v) for z in zs] for v in (0.729, 0.258)])
            m.grid("LIGHT_sf_web", [[(x + d, self.roof_height(x, z) - 3.35, z) for z in zs]
                                for d in (-0.15, 0.15)],
                   [[(z / 12.0, v) for z in zs] for v in (0.267, 0.28)], facing=down)

    # -- the catwalk ring with its floodlights --------------------------------------------------------------------------------
    def _lights(self, loop, secs):
        q = self.Q["ring"]
        m = self.meshes.setdefault("sf_lights", Mesh("sf_lights"))
        N = 48
        P = superellipse(q["a"], q["b"], 2.0, N)
        P = list(P) + [P[0]]
        us = [k * 0.5 for k in range(N + 1)]
        lo, hi = [(x, q["y"], z) for x, z in P], [(x, q["y"] + q["h"], z) for x, z in P]
        out = [(x * 1.022, q["y"], z * 1.022) for x, z in P]
        m.grid("sf_catwalk", [lo, hi], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=toward_field)

        m.grid("sf_white", [lo, out], [[(u, 0.0) for u in us], [(u, 0.3) for u in us]], facing=down)
        self.light_points = []
        t = math.radians(self.BANK_TILT)
        for k in range(N):
            c = np.array([P[k][0] * 0.991, q["y"] + 0.78, P[k][1] * 0.991])
            inward = np.array([-c[0], 0.0, -c[2]]) / math.hypot(c[0], c[2])
            along = np.array([-inward[2], 0.0, inward[0]])
            normal = inward * math.cos(t) + np.array([0.0, -1.0, 0.0]) * math.sin(t)
            up_ = np.cross(along, normal)
            up_ = up_ / math.np_norm(up_) * (1.0 if up_[1] > 0 else -1.0)
            hw, hh = along * 3.25, up_ * 0.86
            # The bracket follows both edges of the faceted catwalk at a
            # corner. A straight back edge would stick through its handrail.
            seat = np.array([P[k][0], q["y"] + 1.12, P[k][1]])
            def anchor(j):
                delta = np.array([P[j][0] - P[k][0], 0.0, P[j][1] - P[k][1]])
                return seat + delta * (3.25 / math.np_norm(delta))
            rail = sorted([anchor((k - 1) % N), seat, anchor(k + 1)], key=lambda p: math.np_dot(p, along))
            m.grid("sf_dark", [[c - hw + hh, c + hh, c + hw + hh], rail],
                   [[(0, v), (0.5, v), (1, v)] for v in (0, 1)], facing=up)
            m.quad("LIGHT_sf_lights", c - hw - hh, c + hw - hh, c + hw + hh, c - hw + hh, (0, 1), (2, 1), (2, 0), (0, 0), facing=lambda p_, n=normal: n)
            self.light_points.append(tuple(c + np.array([0.0, 0.5, 0.0])))

    def _end_brackets(self):
        """Pairs of short hangers from the soffits and catwalk to the existing top edges."""
        q = self.Q
        m = self.meshes["sf_lights"]
        attachments = [(q["sign"], SOFI_PLAN["d"][-1][1] + 0.6, q["d"][0]),
                       (q["pepsi"], SOFI_PLAN["e"][-1][1] + 0.6, q["e"][0])]
        if self.venue == "s23":
            attachments.append((q["banner"], SOFI_PLAN["e"][-1][1] - 3, q["ring"]["y"]))
        for spec, z, ceiling in attachments:
            y = spec["y0"] + spec["h"]
            for end in (-1, 1):
                for x in (-6.0, 6.0):
                    tip = z if spec is not q["banner"] else q["ring"]["b"] + 0.45
                    m.quad("sf_white", (x - 0.09, y, end * z), (x + 0.09, y, end * z),
                           (x + 0.09, ceiling, end * tip), (x - 0.09, ceiling, end * tip),
                           (0, 1), (1, 1), (1, 0), (0, 0), facing=toward_field)

    def _end_signs(self, loop, secs):
        """What hangs at the ends: SoFi Stadium under the 300 level, Pepsi under the 400 level, and the Rams' two title banners."""
        m = self.meshes.setdefault("sf_signs_end", Mesh("sf_signs_end"))
        q = self.Q
        for end in (1, -1):
            face = np.array([0.0, 0.0, -float(end)])
            r = np.array([float(end), 0.0, 0.0]) * -1.0

            def sign(mat, x, y0, w, h, z, uv=(0.0, 1.0, 0.0, 1.0)):
                c, e, hv = np.array([0.0, y0, z * end]) + r * x, r * w / 2, np.array([0.0, h, 0.0])
                m.quad(mat, c - e, c + e, c + e + hv, c - e + hv, (uv[0], uv[3]), (uv[1], uv[3]), (uv[1], uv[2]), (uv[0], uv[2]), facing=lambda p_: face)
            zd, ze = SOFI_PLAN["d"][-1][1], SOFI_PLAN["e"][-1][1]
            sign("sf_letters_screen", 0.0, q["sign"]["y0"], q["sign"]["h"] * 8.0, q["sign"]["h"], zd + 0.6)
            p = q["pepsi"]
            sign("sf_hung", 0.0, p["y0"], p["w"], p["h"], ze + 0.6, (0.0, 1.0, 0.0, 0.125))
            if self.venue == "s23":
                b = q["banner"]
                sign("sf_hung", 0.0, b["y0"], b["w"], b["h"], ze - 3.0, (0.0, 1.0, 0.1406, 1.0))


def build(venue="s23", params=None):
    return SoFiStadium(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

#: retail shapes kept whole (read by the engine or needed for play): sideline props, pylons, field-level banners
KEEP_PREFIXES = ("sideline_", "pyG")        # b81: the 2004 boxes on the wall (Riddell, Wilson, NFL Network) go; no 2026 picture has them
#: retail submeshes kept (extracted into new shapes): the yard markers and the digits the executable writes
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}

#: material render classes (PROVED OFFLINE on s23 and s24): +0x04 state hash, +0x60 culling bit, +0x70 alpha byte
CLASS_OPAQUE = (0xD30E3557, True, 0x01)
CLASS_ALPHA = (0xBF4740BD, True, 0x03)
CLASS_ALPHA_2SIDED = (0xBF4740BD, False, 0x03)

#: new materials: texture name (a per-bundle choice is resolved in ``_textures``), render class
MATERIALS = {
    "LIGHT_sf_cushion": ("sf_etfe_under", CLASS_OPAQUE),
    "LIGHT_sf_web": ("sf_frame", CLASS_ALPHA_2SIDED),
    "sf_frame": ("sf_frame", CLASS_ALPHA_2SIDED),
    "LIGHT_sf_suite": ("LIGHT_sf_suite", CLASS_OPAQUE),
    "sf_seat": ("sf_seat", CLASS_OPAQUE), "sf_concrete": ("sf_concrete", CLASS_OPAQUE),
    "LIGHT_sf_ribbon": ("LIGHT_sf_ribbon", CLASS_OPAQUE), "LIGHT_sf_glass": ("LIGHT_sf_glass", CLASS_OPAQUE),
    "LIGHT_sf_facade": ("LIGHT_sf_facade", CLASS_OPAQUE), "sf_back": ("sf_back", CLASS_OPAQUE), "sf_portal": ("sf_portal", CLASS_OPAQUE),
    "sf_entry": ("sf_portal", CLASS_OPAQUE),                 # lit entrances up in the stands, floors and hoods
    "LIGHT_sf_concourse": ("LIGHT_sf_concourse", CLASS_OPAQUE),
    "sf_etfe_under": ("sf_etfe_under", CLASS_OPAQUE), "sf_etfe_top": ("sf_etfe_top", CLASS_OPAQUE),
    "sf_alu": ("sf_alu", CLASS_OPAQUE),
    "LIGHT_sf_wall": ("LIGHT_sf_wall", CLASS_OPAQUE), "LIGHT_sf_end": ("LIGHT_sf_end", CLASS_OPAQUE), "sf_walk": ("sf_concrete", CLASS_OPAQUE), "sf_pale": ("sf_pale", CLASS_OPAQUE), "sf_canyon": ("sf_canyon", CLASS_OPAQUE),
    "sf_truss": ("sf_truss", CLASS_ALPHA_2SIDED), "sf_catwalk": ("sf_catwalk", CLASS_ALPHA_2SIDED), "sf_hung": ("sf_hung", CLASS_ALPHA_2SIDED),
    "sf_white": ("sf_white", CLASS_OPAQUE), "LIGHT_sf_lights": ("LIGHT_sf_lights", CLASS_OPAQUE),
    "LIGHT_sf_screen": ("LIGHT_sf_screen", CLASS_OPAQUE), "sf_dark": ("sf_dark", CLASS_OPAQUE),
    "sf_letters": ("sf_letters", CLASS_ALPHA), "sf_letters_back": ("sf_letters", CLASS_ALPHA),
    "sf_roofmark": ("sf_letters", CLASS_ALPHA), "sf_letters_screen": ("sf_letters_screen", CLASS_ALPHA),
    "sf_plaza": ("sf_plaza", CLASS_OPAQUE), "sf_ground": ("sf_ground", CLASS_OPAQUE),
    "sf_water": ("sf_water", CLASS_OPAQUE), "sf_sky": ("sf_sky_d", CLASS_OPAQUE),
    "LIGHT_sf_daylight": ("sf_sky_d", CLASS_OPAQUE), "LIGHT_sf_shell": ("sf_alu", CLASS_OPAQUE),
    **env.materials("s23"),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "sf_frame": (248, 232, 220),
    "LIGHT_sf_suite": (240, 224, 255),
    "LIGHT_sf_wall": (255, 255, 255), "LIGHT_sf_end": (255, 255, 255), "sf_walk": (112, 104, 104), "sf_pale": (232, 214, 214), "sf_canyon": (255, 236, 74), "sf_truss": (235, 215, 190),
    "sf_catwalk": (240, 222, 214), "sf_hung": (244, 232, 240),
    "sf_seat": (214, 196, 196), "crowd": (224, 204, 206), "sf_concrete": (206, 188, 178),
    "LIGHT_sf_ribbon": (255, 255, 255), "LIGHT_sf_glass": (190, 176, 255), "LIGHT_sf_facade": (190, 176, 250),
    "LIGHT_sf_concourse": (220, 200, 255),
    "sf_portal": (230, 222, 214), "sf_entry": (230, 222, 214), "sf_etfe_under": (255, 225, 150), "sf_etfe_top": (250, 226, 150),
    "sf_etfe_panel": (150, 136, 110), "sf_alu": (236, 218, 120), "sf_white": (232, 214, 232),
    "LIGHT_sf_lights": (255, 255, 255), "LIGHT_sf_screen": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    "sf_back": (235, 220, 150), "sf_dark": (200, 190, 150), "sf_letters": (250, 240, 255), "sf_letters_back": (34, 32, 28),
    "sf_roofmark": (250, 236, 255), "sf_letters_screen": (255, 255, 255), "sf_plaza": (226, 206, 178),
    "sf_ground": (220, 196, 82), "sf_water": (220, 196, 90), "sf_sky": (255, 255, 255),
}
SUN = {"d": (0.25, 0.9, 0.35), "a": (-0.55, 0.55, 0.62), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.93, 0.86), "n": (0.97, 0.99, 1.03)}
OVERCAST = (0.80, 0.83, 0.88)                  # rain and snow bundles: the outside under cloud (the bowl stays dry)
OUTSIDE = {"sf_etfe_top", "sf_alu", "sf_plaza", "sf_ground", "sf_water", "sf_sky", "sf_roofmark"}
#: the canopy's soffit is lit in team colour at night (the east plaza photo c103; Walter P Moore: "SoFi Stadium lights
#: up Los Angeles"): Rams royal, Chargers powder blue
SOFFIT_NIGHT = {"s23": (0, 53, 148), "s24": (0, 128, 198), "s40": (52, 168, 156)}      # s40: the LXI wave's teal


def light(mat, P, N, tod, weather, outside=False, venue=None):
    """Baked vertex colour. Under the canopy the light is diffuse (the ETFE spreads the sun); outside the sun
    shapes it; at night the bowl is lit by the sports lights and self-lit materials glow; rain and snow bundles
    grey the outside only (indoors the game resets the weather: PROVED OFFLINE, step 2)."""
    # Diffuse light transmitted through the cushions. Retain the
    # original night light and picture, including the steel's falloff.
    if mat == "LIGHT_sf_cushion":
        mat = "sf_etfe_under"
    if mat == "LIGHT_sf_web":
        mat = "sf_frame"
    if mat == "LIGHT_sf_shell":
        out = np.full((len(P), 4), 255, np.uint8)
        out[:, :3] = {"d": (250, 252, 255), "a": (240, 226, 208), "n": (66, 68, 76)}[tod] if weather not in "rs" or tod == "n" else (206, 210, 216)
        return out
    if mat == "LIGHT_sf_daylight":
        return np.full((len(P), 4), 255, np.uint8)  # sky picture already selected by hour and weather
    if mat.startswith("env_"):
        out = env.light(mat, P, N, tod, weather, venue or "s23")
        if mat == "env_block_b" and tod != "n":         # Inglewood builds in pale stucco, not the kit's red brick
            pale = env.light("env_block", P, N, tod, weather, venue or "s23")[:, :3].astype(float)
            out[:, :3] = np.clip(pale * np.array([1.0, 0.95, 0.86]), 0, 255).astype(np.uint8)
        if mat == "env_far" and weather != "s":         # Inglewood: grey blocks and dry grass, not the kit's meadow green
            g = out[:, :3].astype(float).mean(axis=1)[:, None]
            out[:, :3] = np.clip(0.2 * out[:, :3] + 0.8 * g * np.array([1.06, 1.0, 0.92]), 0, 255).astype(np.uint8)
        return out
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat == "sf_sky":                             # ring and lid alike: lit by the bearing only, so no edge shows between them
        N = -np.stack([P[:, 0], np.zeros(n), P[:, 2]], axis=1)
        N = N / np.maximum(math.np_norm(N, axis=1, keepdims=True), 1e-6)
    if mat.startswith("LIGHT_") and tod == "n":
        f = np.full(n, 1.0)
        base = 255
    elif tod == "n":
        f = np.full(n, 1.0)
    elif outside:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        nd = np.clip(math.np_matmul(N, s), 0, 1)
        f = (0.72 + 0.28 * nd) if tod == "d" else (0.62 + 0.45 * nd)
    else:
        f = 0.90 + 0.10 * np.clip(N[:, 1], 0, 1)
    if mat == "sf_alu" and tod != "n":
        f = np.where(N[:, 1] < -0.2, 0.50 + 0.15 * (1.0 + N[:, 1]), f)
    if mat == "sf_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.55, f)          # the soffits under the overhangs sit in shade
    if mat == "sf_white":
        # the columns and the ring read round and tapered (main, after lab 5): shaded across each face by its normal,
        # from the sun by day and from the plaza's floodlights (outward and low) at night
        if tod == "n":
            L = np.stack([P[:, 0], np.full(n, 0.0), P[:, 2]], axis=1)
            L = L / np.maximum(math.np_norm(L, axis=1, keepdims=True), 1e-6)
            L[:, 1] = -0.35
            L = L / math.np_norm(L, axis=1, keepdims=True)
            f = 0.52 + 0.48 * np.clip(np.sum(N * L, axis=1), 0, 1)
        else:
            sun = np.array(SUN[tod])
            f = 0.78 + 0.22 * np.clip(math.np_matmul(N, sun / math.np_norm(sun)), 0, 1)
    if mat == "sf_alu" and tod == "n" and venue in SOFFIT_NIGHT:
        # at night: a soft wash of the club's colour on the canopy's inner skin, strongest high over the bowl and fading toward the
        # ground (night photographs of 2020), a warm-white lip, a dark roof. The outer skin's normals are averaged per point:
        # every facet used to decide for itself, which drew ragged edges
        inner = N[:, 1] < 0
        _u, at = np.unique(np.column_stack([np.round(P * 20.0).astype(np.int64), inner]), axis=0, return_inverse=True)
        at = at.reshape(-1)
        mean = np.stack([np.bincount(at, weights=N[:, k]) for k in range(3)], axis=1)
        mean = mean / np.maximum(math.np_norm(mean, axis=1, keepdims=True), 1e-6)

        def ramp(x, lo, hi):
            t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
            return (t * t * (3.0 - 2.0 * t))[:, None]
        glow = (np.array(SOFFIT_NIGHT[venue], float) * 0.95 + 30.0) * 0.5
        lip = np.array((156.0, 152.0, 146.0))           # under the SoFi Stadium letters (250): they still read
        dim = np.array((64.0, 68.0, 76.0))
        shade = np.array((40.0, 42.0, 48.0))
        high = ramp(P[:, 1], GRADE + 4.0, GRADE + 40.0)
        top = ramp(mean[at][:, 1], 0.2, 0.7)
        side = lip * (0.45 + 0.55 * high)
        out = np.zeros((n, 4), np.uint8)
        out[:, :3] = np.clip(np.where(inner[:, None], glow * high + shade * (1.0 - high), top * dim + (1.0 - top) * side), 0, 255)
        out[:, 3] = 255
        return out
    tint = TINT[tod]
    if weather in "rs" and outside and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    return out


def _rgba(path):
    return official.rgba(path)


def portrait_panel(venue):
    """The private portrait panel for ``venue`` when it should be used (see USE_PORTRAITS), else None."""
    if USE_PORTRAITS is False or venue not in VENUES:
        return None
    try:
        doc = json.loads((PRIVATE_ART / "private.json").read_text(encoding="utf-8"))
        row = doc["panels"][venue]
        path = PRIVATE_ART / row["file"]
        digest = sha(path.read_bytes())
    except (OSError, ValueError, KeyError):
        sb.require(USE_PORTRAITS is not True, f"{venue}: the private portrait panels are not present")
        return None
    if digest != row["sha256"]:
        sb.require(USE_PORTRAITS is not True, f"{venue}: the private portrait panel differs from its manifest")
        return None
    if USE_PORTRAITS is None:
        pinned = (model_pins().get("portrait_art") or {}).get(venue) if PINS_PATH.is_file() else None
        if pinned != digest:
            return None
    return path


def _textures(venue, tod, weather):
    """{texture key: RGBA} for one bundle: the per-venue dressing, the day or night roof, the sky of the hour."""
    art = ART_DIR
    sky = "o" if weather in "rs" and tod != "n" else tod
    return {
        "LIGHT_sf_suite": _rgba(art / "LIGHT_sf_suite.png"),
        "sf_frame": _rgba(art / "sf_frame.png"),
        "sf_seat": _rgba(art / "sf_seat.png"), "sf_concrete": _rgba(art / "sf_concrete.png"),
        "LIGHT_sf_ribbon": _rgba(art / f"LIGHT_sf_ribbon_{venue}.png"), "LIGHT_sf_glass": _rgba(art / "LIGHT_sf_glass.png"),
        "LIGHT_sf_facade": _rgba(art / "LIGHT_sf_facade.png"), "sf_portal": _rgba(art / "sf_portal.png"),
        "LIGHT_sf_concourse": _rgba(art / "LIGHT_sf_concourse.png"),
        "sf_etfe_under": _rgba(art / f"sf_etfe_under_{'n' if tod == 'n' else 'd'}.png"),
        "sf_etfe_top": _rgba(art / f"sf_etfe_top_{'n' if tod == 'n' else 'd'}.png"),
        "sf_alu": _rgba(art / "sf_alu.png"), "sf_white": _rgba(art / "sf_white.png"),
        "LIGHT_sf_lights": _rgba(art / "LIGHT_sf_lights.png"), "LIGHT_sf_screen": _rgba(portrait_panel(venue) or art / f"LIGHT_sf_screen_{venue}.png"),
        "sf_back": _rgba(art / "sf_back.png"), "sf_dark": _rgba(art / "sf_dark.png"), "sf_letters": _rgba(art / "sf_letters.png"),
        "sf_letters_screen": _rgba(art / "sf_letters_screen.png"), "LIGHT_sf_wall": _rgba(art / f"LIGHT_sf_wall_{venue}.png"), "LIGHT_sf_end": _rgba(art / f"LIGHT_sf_end_{venue}.png"),
        "sf_pale": _rgba(art / "sf_pale.png"), "sf_canyon": _rgba(art / "sf_canyon.png"), "sf_truss": _rgba(art / "sf_truss.png"),
        "sf_catwalk": _rgba(art / "sf_catwalk.png"), "sf_hung": _rgba(art / "sf_hung.png"),
        "sf_plaza": _rgba(art / "sf_plaza.png"), "sf_ground": _rgba(art / "sf_ground.png"),
        "sf_water": _rgba(art / "sf_water.png"), "sf_sky_d": _rgba(art / f"sf_sky_{sky}.png"),
        **env.textures(venue, tod, weather),
    }


def _class_of(material):
    rec = material.record
    return (struct.unpack_from("<I", rec, 0x04)[0], bool(struct.unpack_from("<I", rec, 0x60)[0] & 0x04000000),
            rec[0x70])


def _template_material(sc, cls):
    """A retail material with a texture and the wanted render class (the classes are the same in s23 and s24)."""
    for m in sc.materials:
        if m.texture is not None and m.next_pass is None and _class_of(m) == cls and not m.name.startswith("digit"):
            return m
    if not cls[1]:                                   # the Super Bowl bundles hold no two-sided one: the same record with the one-sided bit off
        from types import SimpleNamespace
        rec = bytearray(_template_material(sc, (cls[0], True, cls[2])).record)
        struct.pack_into("<I", rec, 0x60, struct.unpack_from("<I", rec, 0x60)[0] & ~0x04000000)
        return SimpleNamespace(record=rec)
    raise sb.ScneBuildError(f"no template material of class {cls}")


def _template_shape(sc):
    for s in sc.shapes:
        regs = struct.unpack_from("<16I", s.record, 0x84)
        if (regs[0] == 0x32 and regs[1] == 0x00080115 and regs[3] == 0x140 and regs[6] == 0x00040121
                and s.stride(0) == 12 and s.stride(1) == 10 and s.transforms is not None):
            node = next((n for n in sc.nodes if n.shape_name == s.name), None)
            if node is not None:
                return s, node
    raise sb.ScneBuildError("no static template shape")


def _vertices(shape):
    """(positions m, colours rgba, uvs) of a static shape with the template declaration."""
    n = shape.vertex_count
    P = np.frombuffer(shape.streams[0], dtype="<f4").reshape(n, 3).astype(float) / 100.0
    su, sv, ou, ov = struct.unpack_from("<4f", shape.record, 0x30)
    C, UV = [], []
    for i in range(n):
        b, g, r, a, qu, qv, _z = struct.unpack_from("<4B2hh", shape.streams[1], 10 * i)
        C.append((r, g, b, a))
        UV.append((qu / 32767.0 * su + ou, qv / 32767.0 * sv + ov))
    return P, C, UV


def extract(sc, shapes, keep, name, tmpl_shape):
    """A new static shape made of the submeshes of ``shapes`` whose material name passes ``keep``: the vertices they
    use (positions, retail colours, UVs re-fitted to the new shape's constant) and their push words re-indexed."""
    P_out, C_out, UV_out, subs = [], [], [], []
    for s in shapes:
        P, C, UV = _vertices(s)
        for sm in s.submeshes:
            mname = sc.materials[sm.material].name
            if not keep(mname):
                continue
            prims = sb.decode_words(sm.words)
            remap = {}
            strips = []
            for mode, ix in prims:
                new = []
                for i in ix:
                    if i not in remap:
                        remap[i] = len(P_out)
                        P_out.append(tuple(P[i] * 100.0)); C_out.append(C[i]); UV_out.append(UV[i])
                    new.append(remap[i])
                strips.append((mode, new))
            for mode, new in strips:
                subs.append((sm.material, mode, new))
    if not P_out:
        return None
    words = {}
    for material, mode, ix in subs:
        words.setdefault((material, mode), []).append(ix)
    sub_words = []
    for (material, mode), lists in words.items():
        if mode == sb.QUADS:
            flat = [i for ix in lists for i in ix]
            sub_words.append((material, sb.encode_words(sb.QUADS, flat)))
        else:
            sub_words.append((material, sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(lists))))
    return sb.static_shape(tmpl_shape, name, P_out, C_out, UV_out, sub_words)


def _ml():
    from . import nfl2k5_modern_metlife as ml
    return ml


#: digit slots along the score strip (u5's layout): away score, gap, home score, gap, the clock with its colon
DIGIT_SLOTS = {"digit_away_score_L": 0, "digit_away_score_R": 1, "digit_home_score_L": 3, "digit_home_score_R": 4,
               "digit_clock_1": 6, "digit_clock_2": 7, "digit_colen": 8, "digit_clock_3": 9, "digit_clock_4": 10}


def _place_quad(P, UV, quad, centre, right, upv, hw, hh):
    """Move the four corners of ``quad`` to a rectangle at ``centre`` keeping the texture's orientation (the corner
    with the larger U goes right, the smaller V goes up)."""
    us = [UV[i][0] for i in quad]
    vs = [UV[i][1] for i in quad]
    mu, mv = sum(us) / 4, sum(vs) / 4
    for i in quad:
        su = 1.0 if UV[i][0] > mu else -1.0
        sv = 1.0 if UV[i][1] < mv else -1.0
        P[i] = centre + right * su * hw + upv * sv * hh


#: the flare markers' height above the field. The game draws a lens flare at every flare marker in view, and xemu
#: draws it through the canopy (lab 2 and lab 3: two to four flares over the exterior shots); the markers also place
#: the night and indoor player shadows. High above the light ring's diagonals they stay out of every flyover and game
#: camera, and the shadows fall almost straight down, as under SoFi's canopy lights. DESIGN, UNWITNESSED in game.
FLARE_HEIGHT = 300.0


def flare_points(model):
    """The four flare markers: over the light ring at its 45, 135, 225 and 315 degree points, FLARE_HEIGHT up."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], FLARE_HEIGHT, best[2]))
    return out


def adjust_digits(shape, sc, model):
    """The score and clock digits onto the Infinity Screen's outer board, one strip on each long side beside the feed
    window (the 2025 game-day photo shows the score panel next to the team panel); the play clocks onto the end
    walls."""
    q = model.p["screen"]
    P, _C, UV = _vertices(shape)
    P = P.copy()
    feed = q["outer"] * SoFi.FEED_ASPECT / 2
    strips = []
    for z_sign in (1, -1):
        c, nrm, right = model.screen_point("outer", z_sign, getattr(model, "score_at", feed + 11.0))
        strips.append(dict(centre=c + nrm * 0.25, right=right))
    counters = {}
    for sm in shape.submeshes:
        mname = sc.materials[sm.material].name
        idx = sorted({i for _m, ix in sb.decode_words(sm.words) for i in ix})
        quads = [idx[k:k + 4] for k in range(0, len(idx) - 3, 4)]
        for quad in quads:
            n = counters.get(mname, 0)
            counters[mname] = n + 1
            if mname.startswith("digit_playclock"):
                zs = 1 if n % 2 == 0 else -1
                side = -1 if mname.endswith("_L") else 1
                # L is the native tens material. Place its centre left along
                # the same viewer-right vector used for the glyph corners.
                spot = getattr(model, "clock_spots", {}).get(zs)
                if spot is not None:                                    # the measured bowl: on the wall left of the goal
                    _place_quad(P, UV, quad, spot[0] + spot[1] * (side * 0.62), spot[1], np.array([0.0, 1.0, 0.0]), 0.42, 0.62)
                    continue
                centre = np.array([-side * 0.9 * zs, 2.7, zs * (model.p["loop"]["L"] - 0.08)])
                _place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.75, 1.1)
            else:
                s_ = strips[n % 2]
                slot = DIGIT_SLOTS.get(mname, 5)
                centre = s_["centre"] + s_["right"] * ((-7.5 + slot * 1.5) if hasattr(model, "score_at") else (-8.2 + slot * 1.65))
                _place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), 0.7, 1.05)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def _wall_point(model, x, z):
    """Nearest point of the field-wall line, its outward normal and tangent (u5's helper, kept here: the MetLife model
    dropped it in its fidelity pass, 5836bf0f6, and SoFi's field-level banners still stand on it)."""
    best = None
    loop = model.loop
    for a, b in zip(loop[:-1], loop[1:]):
        ax, az, bx, bz = a.x, a.z, b.x, b.z
        dx, dz = bx - ax, bz - az
        L2 = dx * dx + dz * dz
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / L2))
        px, pz = ax + dx * t, az + dz * t
        d = math.pow(px - x, 2) + math.pow(pz - z, 2)
        if best is None or d < best[0]:
            nx, nz = a.nx * (1 - t) + b.nx * t, a.nz * (1 - t) + b.nz * t
            n = math.hypot(nx, nz)
            best = (d, px, pz, nx / n, nz / n)
    return best[1:]


def adjust_banners(shape, model):
    """The field-level banners onto the new wall face, 8 cm in front of it (u5's rule)."""
    P = np.frombuffer(shape.streams[0], dtype="<f4").reshape(shape.vertex_count, 3).astype(float) / 100.0
    out = P.copy()
    for q in range(0, len(P) - 3, 4):
        quad = P[q:q + 4]
        cx, cz = quad[:, 0].mean(), quad[:, 2].mean()
        wx, wz, nx, nz = _wall_point(model, cx, cz)
        tx_, tz_ = -nz, nx
        for i, p in enumerate(quad):
            along = (p[0] - cx) * tx_ + (p[2] - cz) * tz_
            out[q + i] = (wx + tx_ * along - nx * 0.08, p[1], wz + tz_ * along - nz * 0.08)
    sb.set_positions(shape, [tuple(v * 100) for v in out])


#: the field-level sponsor cloths (st's method for Highmark, 2026-09-25): job u4's reviewed 2026 league sheet
#: (``nfl2k5_modern_venues_2026.LEAGUE_ART``: the eight defunct 2004 cloths as 2026 league type; Riddell, Gatorade and
#: NFL.com kept) over the kept banner_corp texture, carried to rain and snow from the dry bundle of the same time of day
#: as u4 carries it. The SoFi option cedes s23, s24 and s40 from the 2026 venue art, so without this the kept banners
#: showed the 2004 SEGA cloth behind the bench (lab 6, the Packers at SoFi by day, fly-058; PROVED IN GAME).
LEAGUE_BANNER = "banner_corp"


def dry_of(name):
    """The dry bundle of the same time of day (s24nr.iff -> s24nd.iff)."""
    return name[:4] + "d.iff"


def league_banner(retail_bundle, filename, dry_bundle=None):
    """(retail texture index, RGBA) of the stadium scene's banner_corp with the 2026 league cloths, or None when the
    scene or the build lacks it. ``dry_bundle`` is the dry bundle of the same time of day (rain and snow need it)."""
    from . import nfl2k5_modern_venues_2026 as mv
    entry = next((e for e in mv.LEAGUE_ART if e["key"] == LEAGUE_BANNER), None)
    path = mv.DATA_DIR / entry["art"] if entry else None
    if path is None or not path.is_file():
        return None
    weather = filename[4]
    if weather != "d" and dry_bundle is None:
        return None
    ml = _ml()

    def banner(bundle):
        c = ml.bundle_scenes(bundle)["stadium"]
        rec, dec = ml._scene(bundle, c)
        row = ml.texture_rows(rec).get(LEAGUE_BANNER)
        return (None, None) if row is None else (int(row["index"]), ml.read_p8(dec, c.system_bytes, row)[0])
    index, current = banner(retail_bundle)
    if index is None:
        return None
    base = current if weather == "d" else banner(dry_bundle)[1]
    sb.require(base is not None and base.shape == current.shape, f"{filename}: the dry banner_corp differs in size")
    art = _rgba(path)
    h, w = current.shape[:2]
    if art.shape[:2] != (h, w):
        art = _resample(art, w, h)
    out = current.copy()
    sx, sy = w / art.shape[1], h / art.shape[0]
    for x0, y0, x1, y1 in entry["rects"]:
        x0, x1, y0, y1 = int(round(x0 * sx)), int(round(x1 * sx)), int(round(y0 * sy)), int(round(y1 * sy))
        piece, _fits = mm_modern().weather_transfer(base, current, art, region=(y0, y1, x0, x1), snow=weather == "s")
        out[y0:y1, x0:x1] = piece[y0:y1, x0:x1]
    return index, out


def mm_modern():
    from . import nfl2k5_modern_metlife as mmod
    return mmod


#: the sideline's coloured cloths and cases in the club's colours (project rule, 2026-12-22: the retail Atlanta tables are teal, the
#: retail Oakland tarps green, its hampers yellow, its trunks blue, the retail St. Louis hampers purple); neutral pieces stay
SIDELINE_COLOURS = {"s01": {"tableGreen": (40, 40, 44)},
                    "s20": {"sideline_tarp": (44, 44, 48), "sideline_hamper": (150, 156, 160), "sideline_trunk": (42, 42, 46)},
                    "s23": {"hamper4_lambert6": (24, 66, 160)}}


def club_sideline(sc, venue):
    """Repaint the strongly coloured palette entries of the venue's sideline pictures; the drawing, its shading and the size stay."""
    wanted = SIDELINE_COLOURS.get(venue, {})
    for name in sorted({m.name for m in sc.materials} & set(wanted)):
        mat = next(m for m in sc.materials if m.name == name)
        sb.require(mat.texture is not None, f"{name}: no picture to repaint")
        tex = sc.textures[mat.texture]
        pal = np.frombuffer(bytes(tex.palette), np.uint8).reshape(-1, 4).astype(float).copy()
        rgb = pal[:, 2::-1]
        hot = (rgb.max(axis=1) - rgb.min(axis=1)) > 0.30 * np.maximum(rgb.max(axis=1), 40.0)
        if not hot.any():
            continue
        lum = rgb[:, 0] * 0.299 + rgb[:, 1] * 0.587 + rgb[:, 2] * 0.114
        new = np.array(wanted[name], float)[None, :] * (lum / max(1.0, float(lum[hot].mean())))[:, None]
        rgb = np.where(hot[:, None], new, rgb)
        pal[:, 2::-1] = np.clip(np.floor(rgb + 0.5), 0, 255)
        tex.palette = pal.astype(np.uint8).tobytes()


def settle_sideline(sc, model):
    """The sideline objects that reach the measured wall stand before it (U.S. Bank's method on this building's wall)."""
    from types import SimpleNamespace
    from . import nfl2k5_usbank_model as um
    ring = [(lp.x, lp.z) for lp in model.loop]
    return um.USBankStadium.settle_sideline(SimpleNamespace(Q={"wall": ring}, SIDELINE_GAP=um.USBankStadium.SIDELINE_GAP, SIDELINE_CLEAR=um.USBankStadium.SIDELINE_CLEAR), sc)


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The SoFi stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = _ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = _template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    # 1. the kept pieces: whole props, and the yard markers and digits extracted from wherever retail put them
    yard = extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "sf_yard", tmpl_shape)
    digits = extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "sf_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    settle_sideline(sc, model)
    club_sideline(sc, filename[:3])
    names = {s.name for s in sc.shapes}
    sc.nodes = [n for n in sc.nodes if n.shape_name in names]
    for shp in (yard, digits):
        if shp is not None:
            sc.shapes.append(shp)
            sc.nodes.append(sb.node_for(tmpl_node, shp.name, shp.name))
    # 2. new textures and materials (cloned from retail templates of the right render class)
    tex = _textures(venue, tod, weather)
    tex_index = {}
    for key, rgba in tex.items():
        sc.textures.append(sb.p8_texture(tex_tmpl, rgba))
        tex_index[key] = len(sc.textures) - 1
    for name, (key, cls) in MATERIALS.items():
        tmpl = _template_material(sc, cls)
        mat = sb.Material(bytearray(tmpl.record), name, tex_index[key], None)
        sc.materials.append(mat)
    mat_ix = {m.name: i for i, m in enumerate(sc.materials)}
    # 3. shapes from the model meshes
    for mesh in model.meshes.values():
        if not mesh.P:
            continue
        P = np.array(mesh.P) * 100.0
        N = np.array(mesh.N)
        UV = np.array(mesh.UV)
        C = np.zeros((len(P), 4), np.uint8)
        subs = []
        for mat, strips in mesh.groups.items():
            if mat not in mat_ix:
                raise KeyError(f"{filename}: material {mat} missing")
            idxs = sorted({i for st in strips for i in st})
            C[idxs] = light(mat, P[idxs] / 100.0, N[idxs], tod, weather, outside=mat in OUTSIDE, venue=venue)
            subs.append((mat_ix[mat], sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(strips))))
        shape = sb.static_shape(tmpl_shape, mesh.name, [tuple(p) for p in P], [tuple(x) for x in C],
                                [tuple(u) for u in UV], subs)
        sc.shapes.append(shape)
        sc.nodes.append(sb.node_for(tmpl_node, mesh.name, mesh.name))
    # 4. retail pieces that move: the banners onto the wall, the digits onto the screen
    for s in sc.shapes:
        if s.name.startswith("banners_"):
            adjust_banners(s, model)
    if digits is not None:
        adjust_digits(digits, sc, model)
    # 5. markers: the glows and flares on the light ring, the jumbotron markers on the screen
    lights = model.light_points
    glows = [m for m in sc.markers if m.name.startswith("marker_light")]
    for i, m in enumerate(glows):
        p = lights[int(round(i * len(lights) / max(1, len(glows)))) % len(lights)]
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
        # 0x7F210 registers a light glow at every marker whose name holds "light"; under a roof the glow sprites draw
        # through the canopy (lab 1), so these markers keep their records and positions but not the word
        m.name = m.name.replace("marker_light", "marker_lamp")
    flares = [m for m in sc.markers if "flare" in m.name]
    for m, p in zip(flares, flare_points(model)):
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
    for m, p in zip([m for m in sc.markers if m.name.startswith("jumboMarker")], model.markers["jumbo"]):
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
    for m in sc.markers:
        if m.name.startswith("nosebleed"):
            mm.place_cutaway(m.record, model.nosebleed)         # b778 sd2: the crowd cutaway's point and yaw
    # 6. drop the materials and textures nothing draws (keeping the ones the executable looks up by name)
    used = {sm.material for s in sc.shapes for sm in s.submeshes}
    keep_m = [i for i, m in enumerate(sc.materials) if i in used or m.name in KEEP_MATERIALS_BY_CODE
              or m.name.startswith("digit_")]
    remap_m = {old: new for new, old in enumerate(keep_m)}
    keep_t = sorted({sc.materials[i].texture for i in keep_m if sc.materials[i].texture is not None})
    remap_t = {old: new for new, old in enumerate(keep_t)}
    mats = []
    for i in keep_m:
        m = sc.materials[i]
        m.texture = remap_t.get(m.texture) if m.texture is not None else None
        m.next_pass = remap_m.get(m.next_pass) if m.next_pass is not None else None
        mats.append(m)
    sc.materials = mats
    sc.textures = [sc.textures[i] for i in keep_t]
    banner = league_banner(retail_bundle, filename, dry_bundle)
    if banner is not None and banner[0] in remap_t:
        sc.textures[remap_t[banner[0]]] = sb.p8_texture(sc.textures[remap_t[banner[0]]], banner[1])
    # the score, clock and play-clock segments light as LED bars, not the retail light bulbs (lab 2's Rams frames)
    for i in sorted({m.texture for m in sc.materials if m.name.startswith("digit_") and m.texture is not None}):
        sc.textures[i] = sb.p8_texture(sc.textures[i], colon_cell(colon_part(retail_bundle)))
    for s in sc.shapes:
        for sm in s.submeshes:
            struct.pack_into("<H", sm.record, 0, remap_m[sm.material])
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def led_segment(size=32):
    """The digit cell texture: a modern fine-pitch LED panel. The whole cell is lit (warm white) with a 4-texel dot
    grid, so neighbouring cells of the game's digit matrix merge into continuous strokes; there is no dark border and
    no 2 x 2 light bulb. The grid is periodic across the cell edge (32 is a multiple of 4), so tiled cells line up."""
    y, x = np.mgrid[0:size, 0:size].astype(int)
    dot = (((x % 4) == 1) | ((x % 4) == 2)) & (((y % 4) == 1) | ((y % 4) == 2))
    base = np.array([224.0, 220.0, 208.0])
    bright = np.array([255.0, 251.0, 240.0])
    rgb = np.where(dot[..., None], bright, base)
    return np.dstack([rgb, np.full((size, size), 255.0)]).astype(np.uint8)


def colon_part(retail_bundle):
    """(u0, v0, u1, v1): the part of the digit picture that this stadium's clock colon shows. The 2004 scenes cut it
    differently (Indianapolis 0.60 to 0.89 across, 0.25 to 0.84 down; Dallas 0.50 to 0.67, 0.12 to 0.50; most 0.50 to 0.85,
    the full height), so it is read from the stadium's own file."""
    ml = _ml()
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    sc = sb.parse(ml._tools()[0].decode_chunk(retail_bundle, c)[0], c.system_bytes)
    parts = []
    for s in sc.shapes:
        for sub in s.submeshes:
            if sc.materials[sub.material].name != "digit_colen":
                continue
            raw = np.frombuffer(bytes(s.streams[1]), dtype=np.dtype([("c", "u1", 4), ("uv", "<i2", 2), ("s", "<i2")]))
            su, sv, ou, ov = struct.unpack_from("<4f", s.record, 0x30)
            uv = raw["uv"][sorted({k for _mode, ix in sb.decode_words(sub.words) for k in ix})] / 32767.0
            parts.append((uv[:, 0].min() * su + ou, uv[:, 1].min() * sv + ov, uv[:, 0].max() * su + ou, uv[:, 1].max() * sv + ov))
    if not parts:
        return None
    a = np.array(parts)
    return (max(0.0, float(a[:, 0].min())), max(0.0, float(a[:, 1].min())),
            min(1.0, float(a[:, 2].max())), min(1.0, float(a[:, 3].max())))


def colon_cell(part, size=32):
    """The picture of the clock's colon. While a stadium loads, the game puts its own number font on the ten score and
    clock digits, but ``digit_colen`` keeps the scene's digit picture and shows one ``part`` of it (:func:`colon_part`;
    retail: pairs of light bulbs). With :func:`led_segment` alone there the colon was one solid block (seen in the running
    game at Lucas Oil Stadium). Two dots of the lit cell in the middle of that part, the rest clear and black; a
    stadium without a colon keeps the lit cell."""
    lit = led_segment(size)
    if part is None:
        return lit
    out = np.zeros_like(lit)
    u0, v0, u1, v1 = (x * size for x in part)
    half_w, half_h = max(1.0, (u1 - u0) * 0.165), max(1.0, (v1 - v0) * 0.105)
    middle = (u0 + u1) / 2
    columns = slice(round(middle - half_w), round(middle + half_w))
    for down in (0.26, 0.74):
        at = v0 + (v1 - v0) * down
        rows = slice(round(at - half_h), round(at + half_h))
        out[rows, columns] = lit[rows, columns]
    return out


def cityscape_scene(retail_bundle):
    """The retail cityscape (s24 only) collapsed: its shape keeps its name, node and materials, its vertices meet at one
    point under the plaza and its textures shrink to 8 x 8. The surroundings live in the stadium scene, so both venue
    records show the same building; the freed bytes go to the stadium chunk."""
    ml = _ml()
    c = ml.bundle_scenes(retail_bundle)["cityscape"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    for s in sc.shapes:
        sb.set_positions(s, [(0.0, -5000.0, 0.0)] * s.vertex_count)
    grey = np.full((8, 8, 4), (90, 90, 90, 255), np.uint8)
    sc.textures = [sb.p8_texture(t, grey) for t in sc.textures]
    return sc, c


def _chunk_span(bundle, chunk):
    return bytes(bundle[chunk.offset:chunk.offset + 32 + chunk.stored_size])


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None, interior=None):
    """(bundle bytes, info): the retail bundle with its stadium scene replaced by the SoFi model, its intro cameras
    rewritten when ``cameras`` gives the shots, and (s24) its cityscape collapsed. The stretch from the first
    replaced chunk to the end of the cameras keeps its length, so the bundle keeps its size; inside it the chunks
    trade bytes (the stadium chunk takes what the cityscape frees). With ``interior`` (``interior_reflection``'s
    decoded cube; the build passes it for REFLECTION_VENUES) the helmet reflection becomes that cube too, in the
    reflection chunk's own span."""
    ml = _ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    cam_chunk, cam_dec = mm._cameras_chunk(retail_bundle)
    sb.require(cam_chunk.offset == st.offset + 32 + st.stored_size, "intro cameras do not follow the stadium chunk")
    parts = []
    start = st.offset
    city_info = None
    if "cityscape" in scenes:
        city = scenes["cityscape"]
        sb.require(city.offset + 32 + city.stored_size == st.offset, "the cityscape does not precede the stadium chunk")
        csc, _c = cityscape_scene(retail_bundle)
        cdec, csys, cvid = sb.serialize(csc)
        c_out, city_info = sb.compressed_chunk("SCNE", cdec, csys, cvid, stream_tag=struct.unpack_from(
            "<I", _chunk_span(retail_bundle, city), 36)[0], offset_bits=_chunk_span(retail_bundle, city)[40])
        parts.append(c_out)
        start = city.offset
    end = cam_chunk.offset + 32 + cam_chunk.stored_size
    cam_span = _chunk_span(retail_bundle, cam_chunk)
    if cameras is not None:
        new_cam = write_cameras(cam_dec, cameras)
        extra = 0
        while True:
            try:
                cam_out, cam_info = sb.fixed_span_chunk("SCNE", new_cam, cam_chunk.system_bytes, cam_chunk.video_bytes,
                                                        cam_span, stored=cam_chunk.stored_size + extra)
                break
            except sb.ScneBuildError:
                sb.require(extra < 4096, "intro cameras do not fit even with borrowed bytes")
                extra += 64
    else:
        cam_out, cam_info, new_cam = cam_span, dict(borrowed=0), cam_dec
    room = end - start - sum(len(p) for p in parts) - len(cam_out) - 32
    room -= room % 16
    # The stream says itself how it splits its match codes, and the retail stadiums use both splits (175 scenes 13 bits
    # of distance, 158 scenes 12). Twelve stores this model about 50,000 bytes shorter, so every bundle takes it.
    st_span = bytearray(_chunk_span(retail_bundle, st))
    st_span[40] = 12
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, st_span, stored=room)
    stretch = b"".join(parts) + chunk + cam_out
    sb.require(len(stretch) == end - start, f"{filename}: the stretch changed length ({len(stretch)} != {end - start})")
    out = bytes(retail_bundle[:start]) + stretch + bytes(retail_bundle[end:])
    sb.require(len(out) == len(retail_bundle), "model bundle changed size")
    chunks = tx.parse_chunks(out, allow_trailing=True)
    sb.require([c.kind for c in chunks] == [c.kind for c in tx.parse_chunks(retail_bundle, allow_trailing=True)],
               "model bundle chunk list differs")
    back, _ = tx.decode_chunk(out, chunks[st.index])
    sb.require(back == decoded, "model chunk read-back differs")
    back_cam, _ = tx.decode_chunk(out, chunks[cam_chunk.index])
    sb.require(back_cam == new_cam, "intro cameras read-back differs")
    reflection = None
    if interior is not None:
        r_at, r_span, reflection = reflection_span(out, interior)
        out = out[:r_at] + r_span + out[r_at + len(r_span):]
        sb.require(len(out) == len(retail_bundle), "the reflection changed the bundle's size")
    return out, dict(info, shapes=len(sc.shapes), materials=len(sc.materials), textures=len(sc.textures),
                     markers=len(sc.markers), stretch=[start, end], cityscape=city_info,
                     retail_system=st.system_bytes, retail_video=st.video_bytes, reflection=reflection)


# ------------------------------------------------------------------------------------------------ the helmet reflection

#: The helmet shells' reflection (b81, the pink helmets). Every stadium bundle carries a TXTR named ``reflection``: a
#: 128-pixel P8 cube map (six faces of five mips, one palette) of the stadium round the field, which the executable binds
#: by name for the helmet shells (the player texture table at 0x4EEAF8, entry 6, a global lookup). The shell reflection
#: takes full weight indoors and at night (0x8E880 returns 1.0 when the row's indoor word is set) and the time of day's
#: smaller weight outdoors by day. Every retail dome carries one dark interior cube in all nine bundles; a model that turns
#: an open-air row indoor gives its bundles the same cube, or the shells take the old stadium's sky at full weight (red
#: shells read pink, burgundy mauve; PROVED IN GAME, the bound palette read at runtime). The cube is SoFi Stadium's
#: (retail s23, the Edward Jones Dome, which no option rewrites), with its palette, its mips and its texture header kept
#: byte for byte and only each face's 128-pixel level reduced to REFLECTION_TARGETS' entries so it fits the smallest span
#: it goes into (s20nr.iff, 30,464 bytes). The face means stay within 0.3 of SoFi's; the mips, which a helmet's size on
#: screen samples, are SoFi's own. Here it goes into the Chargers' row s24 (retail QUALCOMM Stadium's open-sky cubes;
#: this option makes the row indoor); s23 keeps its own cube and s40's retail cubes are a neutral grey already.
REFLECTION = "reflection"
INTERIOR_VENUE, INTERIOR_BUNDLE = "s23", "s23dd.iff"
REFLECTION_VENUES = ("s24",)
#: brightness targets (0 to 255) for level 0: a 1.6 power curve over 16 steps, as integers so the choice is exact; each
#: target takes the most used of the three palette entries nearest it (by the sum of R, G and B against 3 x the target)
REFLECTION_TARGETS = (0, 3, 10, 19, 31, 44, 59, 75, 93, 113, 133, 155, 178, 203, 228, 255)
#: the cube's layout: six faces of 128, 64, 32, 16 and 8 pixels, each face padded to 21,888 bytes, then the palette
CUBE_FACES, CUBE_EDGE, CUBE_FACE_STRIDE = 6, 128, 21888


def reflection_chunk(bundle):
    """(chunk, decoded, texture) of a bundle's ``reflection`` TXTR."""
    tx = _ml()._tools()[0]
    found = []
    for chunk in tx.parse_chunks(bundle, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(bundle, chunk)
        texture = tx.parse_texture(decoded, chunk)
        if texture.name == REFLECTION:
            found.append((chunk, decoded, texture))
    sb.require(len(found) == 1, f"the bundle carries {len(found)} reflection textures")
    chunk, decoded, texture = found[0]
    sb.require((texture.format_name, texture.width, texture.height, texture.mip_levels) == ("P8", CUBE_EDGE, CUBE_EDGE, 5)
               and texture.pixel_offset == 0 and texture.palette_offset == CUBE_FACE_STRIDE * CUBE_FACES - 64
               and chunk.video_bytes == texture.palette_offset + 1024,
               "the reflection is not the 128-pixel P8 cube")
    return chunk, decoded, texture


def interior_reflection(interior_bundle):
    """The decoded interior cube (system + video bytes) from SoFi's retail s23 bundle: its reflection with each face's
    level 0 reduced to the entries REFLECTION_TARGETS picks; the header, the mips, the padding and the palette stay."""
    tx = _ml()._tools()[0]
    chunk, decoded, texture = reflection_chunk(interior_bundle)
    vid = chunk.system_bytes
    pal = np.frombuffer(decoded[vid + texture.palette_offset:vid + texture.palette_offset + 1024],
                        np.uint8).reshape(256, 4).astype(np.int64)
    n = CUBE_EDGE * CUBE_EDGE
    faces = [np.frombuffer(tx.unswizzle_2d(decoded[vid + f * CUBE_FACE_STRIDE:vid + f * CUBE_FACE_STRIDE + n], CUBE_EDGE,
                                           CUBE_EDGE, 1), np.uint8).reshape(CUBE_EDGE, CUBE_EDGE) for f in range(CUBE_FACES)]
    used = np.bincount(np.concatenate([face.ravel() for face in faces]), minlength=256)
    ids = np.nonzero(used)[0]
    rgb = pal[:, :3].sum(1)
    keep = set()
    for target in REFLECTION_TARGETS:
        nearest = ids[np.argsort(np.abs(rgb[ids] - 3 * target), kind="stable")[:3]]
        keep.add(int(nearest[np.argmax(used[nearest])]))
    keep = np.array(sorted(keep))
    gap = pal[:, None, :] - pal[None, keep, :]
    lut = keep[(gap * gap).sum(-1).argmin(1)].astype(np.uint8)          # integers throughout: exact on every CPU
    out = bytearray(decoded)
    for f, face in enumerate(faces):
        at = vid + f * CUBE_FACE_STRIDE
        out[at:at + n] = tx.swizzle_2d(lut[face].tobytes(), CUBE_EDGE, CUBE_EDGE, 1)
    return bytes(out)


def reflection_span(bundle, interior):
    """(offset, chunk bytes, info): the interior cube written into a bundle's own reflection span (same stored size and
    texture header, so nothing else moves), read back equal."""
    tx = _ml()._tools()[0]
    chunk, decoded, _texture = reflection_chunk(bundle)
    sb.require(len(interior) == len(decoded) and interior[:chunk.system_bytes] == decoded[:chunk.system_bytes],
               "the interior cube's header differs from the bundle's")
    span = bytes(bundle[chunk.offset:chunk.end_offset])
    out, info = sb.fixed_span_chunk("TXTR", interior, chunk.system_bytes, chunk.video_bytes, span)
    sb.require(len(out) == len(span), "the reflection span changed length")
    back, _ = tx.decode_chunk(out, tx.parse_chunks(out, allow_trailing=True)[0])
    sb.require(back == interior, "reflection read-back differs")
    return chunk.offset, out, dict(info, offset=chunk.offset, length=len(span))


def read_interior(source):
    """The interior cube from SoFi's retail bundle in ``source`` (checked against the venue table's retail SHA-256)."""
    ml = _ml()
    pin = _venue_pins()[INTERIOR_BUNDLE]
    with ml._outer_image()(str(source)) as archive:
        e = _entry(archive, pin)
        data = archive.read(e.virtual_offset, e.size)
    sb.require(sha(data) == pin["retail_sha256"], f"{INTERIOR_BUNDLE}: the source bundle is not retail")
    return interior_reflection(data)


# ------------------------------------------------------------------------------------------------ intro cameras

def write_cameras(decoded, shots):
    """Same-layout rewrite of an intro_cameras scene (u5's writer, extended): every camera keeps its record, channel
    structure and time words; the rest matrices, fields of view, constants and segment coefficients change. The
    retail s23 and s24 scenes carry multi-segment curves (camera 1's pitch and yaw at the Rams' dome, its height at
    the Chargers'); ``mm.write_curve`` writes one steady movement over however many segments a curve has."""
    info = mm.parse_cameras(decoded)
    out = bytearray(decoded)
    for k, ((co, name), shot) in enumerate(zip(info["cameras"], shots)):
        ex, ey, ez = (v * 100.0 for v in shot["eye"])
        rows = mm.camera_matrix(ex, ey, ez, shot["yaw"], shot["pitch"])
        for r, row in enumerate(rows):
            struct.pack_into("<4f", out, co + 0x10 + 16 * r, *row)
        struct.pack_into("<f", out, co + 0x50, float(shot["fov"]))
        start = dict(x=ex, y=ey, z=ez, pitch=shot["pitch"] * mm.BAM, yaw=shot["yaw"] * mm.BAM, roll=0.0)
        for ch in (c for c in info["channels"] if c["camera"] == k):
            if ch["field"] == 0x50:
                for comp in ch["comps"]:
                    sb.require("const" in comp, f"{name}: animated field of view")
                    struct.pack_into("<f", out, comp["const"], float(shot["fov"]))
                continue
            sb.require(ch["field"] == 0x10, f"{name}: channel on an unknown field")
            for comp in ch["comps"]:
                label = mm.CAMERA_COMPONENTS[comp["bit"]]
                if "const" in comp:
                    struct.pack_into("<f", out, comp["const"], float(start[label]))
                    continue
                mm.write_curve(out, comp, shot, label, start[label])
    return bytes(out)


def camera_components(decoded):
    """[set of components each camera's channel carries (constant or animated)] of a retail intro_cameras scene."""
    info = mm.parse_cameras(decoded)
    out = [set() for _ in info["cameras"]]
    for ch in info["channels"]:
        if ch["field"] != 0x10:
            continue
        for comp in ch["comps"]:
            out[ch["camera"]].add(mm.CAMERA_COMPONENTS[comp["bit"]])
    return out


def camera_channels(decoded):
    """{camera index: set of animated components with one segment} of a retail intro_cameras scene."""
    info = mm.parse_cameras(decoded)
    out = {k: set() for k in range(len(info["cameras"]))}
    for ch in info["channels"]:
        for comp in ch["comps"]:
            if "const" not in comp and comp["count"] == 1:
                out[ch["camera"]].add(mm.CAMERA_COMPONENTS[comp["bit"]])
    return out


#: The components each retail intro camera's channel carries (constant or animated; PROVED OFFLINE from the retail
#: s23 and s24 intro_cameras scenes, ``camera_components``). A component the channel does not carry plays as 0 in
#: the game (PROVED IN GAME, labs 2 and 3: the press-box eye set at x = 90 m flew at x = 0, over the field), so the
#: shot for that camera must want 0 there. Multi-segment components hold their start value (``write_cameras``).
CAMERA_COMPONENTS_PRESENT = {
    "s23": ({"x", "y", "z", "pitch", "yaw"}, {"y", "z", "pitch"}, {"x", "y", "z", "pitch", "yaw"},
            {"y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw"}),
    "s24": ({"x", "y", "z", "pitch", "yaw"}, {"y", "z", "pitch"}, {"x", "y", "z", "pitch", "yaw"},
            {"y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"}),
    "s40": ({"x", "y", "z", "pitch", "yaw", "roll"},),
}

#: DESIGN: the SoFi flyover (v4). The pregame intro plays three consecutive cameras from a varying start (lab 2 played
#: s24's 3, 4 and 5; lab 3 played s23's 4, 5 and 1), with a vertical field of view on a 16:9 picture. The order below
#: puts the whole Infinity Screen and an exterior pass in every three in a row; each shot wants 0 wherever its camera
#: carries no component; every eye keeps at least 3 m from the model along its 8 s path; the screen shots
#: (``screen``) see the whole screen (tests: Cameras). Retail speeds for scale: 5 to 8 m/s, a few degrees a second.
_PRESSBOX = dict(eye=(90.0, 62.0, -10.0), target=(0.0, 36.0, 0.0), fov=47.0, screen=True,
                 rates=dict(yaw=0.8))                          # above the west 400 level: the screen as c002 shows it
_CRANE = dict(eye=(0.0, 3.0, 63.0), target=(0.0, 22.0, -20.0), fov=44.0,
              rates=dict(y=2.0, pitch=1.6))                    # a field-level crane in the north end zone, facing south
_EXTERIOR = dict(eye=(236.0, 96.0, -400.0), target=(-20.0, 44.0, -80.0), fov=32.0,
                 rates=dict(x=-3.5, y=-1.0, z=6.0, yaw=1.2))                  # over Rivers Lake: the canopy's sail
_ENDZONE = dict(eye=(0.0, 46.0, -97.0), target=(0.0, 36.0, 10.0), fov=47.0, screen=True,
                rates=dict(z=2.0, yaw=0.8))                    # the whole ring from the south upper deck
_PLAZA = dict(eye=(-250.0, 38.0, -135.0), target=(-112.0, 38.0, -30.0), fov=40.0,
              rates=dict(x=3.0, y=0.8, z=2.0, yaw=0.8))        # the east colonnade and the canopy edge, level
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
SOFI_MOVES = {
    "s23": [
        dict(at=4, pitch=2.8, yaw=-5.37),
        dict(at=4, pitch=2.8),
        dict(at=4, z=5, yaw=-4.72),
        dict(at=4, yaw=-4),
        dict(at=4, x=2.5, z=2.5, yaw=4),
    ],
    "s24": [
        dict(at=4, y=2.5, z=3.5, yaw=2),
        None,
        dict(at=4, x=5, y=5, z=5, yaw=-4),
        dict(at=4, yaw=4),
        dict(at=4, yaw=-4.77),
    ],
    #: the Super Bowl camera only travels along the end line: its angles stay 0 (see _SUPER_BOWL)
    "s40": [dict(at=4, x=5)],
}
SOFI_SHOTS = {venue: mm.with_moves([_PRESSBOX, _CRANE, _EXTERIOR, _ENDZONE, _PLAZA], SOFI_MOVES[venue])
              for venue in ("s23", "s24")}
#: the Super Bowl bundles carry one intro camera whose channel carries every component, pitch, yaw and roll each a
#: multi-segment curve. PROVED IN GAME (labs 4 and 5, 2026-09-24): that camera does not take the angles the s23/s24
#: cameras take: the lake aerial (yaw 141, pitch -7) showed only night sky, and the press-box shot (yaw 96, pitch -16)
#: looked almost straight up at the roof's lattice from 18 m below it, as if the yaw value drove the pitch. Until its
#: angle channels are decoded, the Super Bowl shot wants every angle 0, which reads the same whatever channel carries
#: which angle and in either sign: a level, still camera in the north upper deck at the screen's own height, looking
#: south down the field's axis at the whole lit Infinity Screen (a night game; zero angles look along -z in every
#: retail camera the model writes). PROVED IN GAME (lab 6, 2026-09-25): with every angle 0 the s40 camera looks down
#: about 24 degrees at the field's centre from the eye, with a horizontal field of about 40 degrees: the whole LXI field
#: from above the north end (both neutral end zones, the midfield mark, the 25-yard marks), the screen just above the
#: frame. The s40 angle channels still play unlike s23/s24's, so the shot stays at zero angles.
_SUPER_BOWL = dict(eye=(0.0, 44.0, 100.0), target=(0.0, 44.0, -10.0), fov=44.0, screen=True)
SOFI_SHOTS["s40"] = mm.with_moves([_SUPER_BOWL], SOFI_MOVES["s40"])


def effective_shot(shot, present):
    """The shot as the game plays it on a camera whose channel carries ``present``: every other component 0."""
    out = dict(shot, rates={k: v for k, v in shot.get("rates", {}).items() if k in present})
    eye = list(shot["eye"])
    for i, axis in enumerate("xyz"):
        if axis not in present:
            eye[i] = 0.0
    out["eye"] = tuple(eye)
    if "yaw" not in present:
        out["yaw"] = 0.0
    if "pitch" not in present:
        out["pitch"] = 0.0
    return out


def sofi_shots(venue):
    out = []
    for s in SOFI_SHOTS[venue]:
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(dict(s, yaw=yaw, pitch=pitch))
    return out


# ------------------------------------------------------------------------------------------------ bundles and lab

VARIANTS = tuple(f"{v}{t}{w}.iff" for v in MODEL_VENUES for t in "dan" for w in "drs")


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256)}: the team bundles from the 2026 venue table, the
    Super Bowl bundles from Modern colour's pins (the venue table holds home venues only)."""
    from . import nfl2k5_modern_venues_2026 as mv
    from . import nfl2k5_modern_color as colour
    pins = {pin["name"]: pin for v in VENUES for pin in mv.venues()[v]["bundles"]}
    for pin in colour._pins()["bundles"]:
        if pin["name"][:3] == SUPER_BOWL:
            pins[pin["name"]] = {k: pin[k] for k in ("name", "name_id", "outer", "size", "retail_sha256")}
    return pins


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the twenty-seven SoFi bundles, each checked against its pinned SHA-256."""
    ml = _ml()
    out = {}
    with ml._outer_image()(str(source)) as archive:
        for name, pin in _venue_pins().items():
            e = _entry(archive, pin)
            data = archive.read(e.virtual_offset, e.size)
            sb.require(sha(data) == pin["retail_sha256"], f"{name}: the source bundle is not retail")
            out[name] = data
    return out


def stretch(bundle):
    """(start, end) of the SoFi stretch: from the cityscape (s24) or stadium (s23) chunk to the end of the intro
    cameras."""
    ml = _ml()
    scenes = ml.bundle_scenes(bundle)
    start = scenes["cityscape"].offset if "cityscape" in scenes else scenes["stadium"].offset
    cam, _dec = mm._cameras_chunk(bundle)
    return start, cam.offset + 32 + cam.stored_size


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle[, the interior cube or None])."""
    name, data, dry, *rest = job
    interior = rest[0] if rest else None
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=sofi_shots(name[:3]), dry_bundle=dry,
                             interior=interior)
    return name, out, info


def build_all(source, *, workers=None, progress=None, names=None):
    """{name: (retail bundle, model bundle, info)} for the twenty-seven bundles (or ``names``), compiled in parallel."""
    ml = _ml()
    retail = read_retail(source)
    interior = interior_reflection(retail[INTERIOR_BUNDLE])
    out = {}
    jobs = [(n, retail[n], retail[dry_of(n)], interior if n[:3] in REFLECTION_VENUES else None)
            for n in (names or VARIANTS)]
    for name, model, info in ml.run_jobs(_compile, jobs, workers=workers, progress=progress, label="SoFi Stadium"):
        out[name] = (retail[name], model, info)
    return out


def apply_lab_disc(disc, source, *, progress=None):
    """Lab only: the Build step on an already built disc (the field, the stadium stretch, the rows and the crowd)."""
    return apply_to_image(disc, retail_source=source, progress=progress)


# ------------------------------------------------------------------------------------------------ the field

#: The field art (tools/nfl2k5_sofi_model_art.py; photos cited there): each end-zone panel texture carries the south
#: end (the team) in its top half and the north end (LOS ANGELES) in its bottom half. The retail panels named N sit at
#: the south end (-z) and those named S at the north; V runs from the end line (0) to the goal line (1) on both.
FIELD_ART = ART_DIR / "field"
ENDZONE_V = {"N": (0.0, 0.5), "S": (0.5, 1.0)}


def art_manifest():
    return json.loads((ART_DIR / "art.json").read_text(encoding="utf-8"))["art"]


def _field_shape(rec, name):
    return next(s for s in rec["shapes"] if s["name"] == name)


def _stream(shape, index):
    return next(v for v in shape["vertex_streams"] if v["stream_index"] == index)


def _submesh_vertices(rec, decoded, shape, material):
    idx = set()
    for sm in rec["submeshes"]:
        if sm["shape_index"] != shape["index"] or sm["material_name"] != material:
            continue
        words = bytes(decoded[sm["command_offset"]:sm["command_offset"] + 4 * sm["primary_command_word_count"]])
        for _mode, ix in sb.decode_words(words):
            idx.update(ix)
    sb.require(idx, f"the field has no {material} vertices")
    return sorted(idx)


def _resample(rgba, width, height):
    from PIL import Image
    return np.asarray(Image.fromarray(np.ascontiguousarray(rgba)).resize((width, height), Image.LANCZOS))


def _key_colours(rgba, share=0.02):
    """The art's flat fills: every opaque colour covering at least ``share`` of the opaque pixels (the official
    paint: the Rams' royal and sol, the Chargers' powder blue, gold and white)."""
    px = rgba.reshape(-1, 4)
    px = px[px[:, 3] == 255][:, :3]
    if not len(px):
        return []
    values, counts = np.unique(px, axis=0, return_counts=True)
    return [tuple(int(x) for x in v) for v, c in zip(values, counts) if c >= share * len(px)]


def _snap_palette(out, system, row, keys, tol=8):
    """Palette entries the quantizer left within ``tol`` of a flat fill take the fill's exact colour (the P8 quantizer
    averages a fill with its anti-aliased edge: sol came out as (252, 210, 2)). Returns the entries snapped."""
    at = system + int(row["palette_offset"])
    snapped = 0
    for i in range(256):
        b, g, r = out[at + 4 * i:at + 4 * i + 3]
        for kr, kg, kb in keys:
            if (r, g, b) != (kr, kg, kb) and max(abs(r - kr), abs(g - kg), abs(b - kb)) <= tol:
                out[at + 4 * i:at + 4 * i + 3] = bytes((kb, kg, kr))
                snapped += 1
                break
    return snapped


def _half_detail(rgba):
    """The art at half resolution, each texel doubled: the same picture with LZ-friendly pairs (the light field)."""
    h, w = rgba.shape[:2]
    small = rgba.reshape(h // 2, 2, w // 2, 2, 4).astype(np.float32).mean(axis=(1, 3))
    return np.repeat(np.repeat(np.round(small).astype(np.uint8), 2, axis=0), 2, axis=1)


def paint_field(decoded, rec, system, venue, *, dry=None, turf=None, cap=256, half=False):
    """The SoFi field for one bundle (decoded, the retail layout kept): under the roof every weather looks dry (a rain
    field of the dry layout becomes the dry field; a snow field takes the dry textures resampled); both records lay
    the one SoFi turf (``turf``: the decoded s23 field, whose turf colour, surround and crisp white numbers the Chargers'
    grass field takes); then the end-zone panels and the midfield mark are written, the panels' V is split between the
    two ends, and the midfield quad takes the mark's measured size (its UVs stay)."""
    ml = _ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    if dry is not None:
        d_dec, d_rec, d_system = dry
        same = (d_system == system and len(d_dec) == len(decoded)
                and [(r["width"], r["height"], r["pixel_offset"], r["palette_offset"]) for r in d_rec["embedded_textures"]]
                == [(r["width"], r["height"], r["pixel_offset"], r["palette_offset"]) for r in rec["embedded_textures"]]
                and [s["vertex_streams"] for s in d_rec["shapes"]] == [s["vertex_streams"] for s in rec["shapes"]])
        if same:
            out = bytearray(d_dec)
        else:
            d_rows = ml.texture_rows(d_rec)
            done = set()
            for mat, row in rows.items():
                if row["index"] in done or mat not in d_rows:
                    continue
                done.add(row["index"])
                rgba, _pal = ml.read_p8(d_dec, d_system, d_rows[mat])
                if rgba.shape[:2] != (row["height"], row["width"]):
                    rgba = _resample(rgba, row["width"], row["height"])
                ml.write_p8(out, system, row, rgba, maximum=cap)
    if turf is not None:
        t_dec, t_rec, t_system = turf
        t_rows = ml.texture_rows(t_rec)
        done = set()
        for mat in TURF_MATERIALS:
            row = rows.get(mat)
            if row is None or mat not in t_rows or row["index"] in done:
                continue
            done.add(row["index"])
            t_row = t_rows[mat]
            shape = lambda r: (int(r["width"]), int(r["height"]), int(r["mip_levels"]),
                               int(r["palette_offset"]) - int(r["pixel_offset"]))
            if shape(t_row) == shape(row):
                # the same allocation (every mip level, then the palette): the dome's own bytes, exactly
                src, length = t_system + int(t_row["pixel_offset"]), shape(row)[3] + 1024
                dst = system + int(row["pixel_offset"])
                out[dst:dst + length] = t_dec[src:src + length]
                continue
            rgba, _pal = ml.read_p8(t_dec, t_system, t_row)
            if rgba.shape[:2] != (row["height"], row["width"]):
                rgba = _resample(rgba, row["width"], row["height"])
            ml.write_p8(out, system, row, rgba, maximum=cap)
    for material, art_name in FIELD_MARKS[venue]:
        art = _rgba(FIELD_ART / f"{art_name}.png")
        if half:
            art = _half_detail(art)
        ml.write_p8(out, system, rows[material], art, maximum=cap)
        _snap_palette(out, system, rows[material], _key_colours(art))
    if venue in VENUES:
        grass = _field_shape(rec, "A_grass_color")
        st1 = _stream(grass, 1)
        su, sv, ou, ov = struct.unpack_from("<4f", out, grass["record_offset"] + 0x30)
        for end, (v0, v1) in ENDZONE_V.items():
            for part in "LMR":
                for i in _submesh_vertices(rec, out, grass, f"endzone_{end}_{part}"):
                    at = st1["offset"] + st1["stride"] * i + 6
                    v = struct.unpack_from("<h", out, at)[0] / 32767.0 * sv + ov
                    v = min(1.0, max(0.0, round(v, 3)))
                    struct.pack_into("<h", out, at, int(round((v0 + (v1 - v0) * v - ov) / sv * 32767.0)))
    overlays = _field_shape(rec, "D_graphic_overlays")
    st0, st1 = _stream(overlays, 0), _stream(overlays, 1)
    su, sv, ou, ov = struct.unpack_from("<4f", out, overlays["record_offset"] + 0x30)
    for material, art_name, centre_along, *size in FIELD_QUADS[venue]:
        across, along = size[0] if size else art_manifest()[f"field/{art_name}"]["quad_m"]
        idx = _submesh_vertices(rec, out, overlays, material)
        for quad in [idx[k:k + 4] for k in range(0, len(idx), 4)]:
            centre = np.mean([struct.unpack_from("<3f", out, st0["offset"] + st0["stride"] * i) for i in quad], axis=0)
            if centre_along is not None:
                centre[2] = math.copysign(centre_along * 100.0, centre[2])
            for i in quad:
                qu, qv = struct.unpack_from("<2h", out, st1["offset"] + st1["stride"] * i + 4)
                u = round(qu / 32767.0 * su + ou)
                v = round(qv / 32767.0 * sv + ov)
                _x, y, _z = struct.unpack_from("<3f", out, st0["offset"] + st0["stride"] * i)
                struct.pack_into("<3f", out, st0["offset"] + st0["stride"] * i, centre[0] + (v - 0.5) * across * 100.0,
                                 y, centre[2] - (u - 0.5) * along * 100.0)
    return bytes(out)


#: SoFi has one turf: the s23 (dome) field's turf colour map, its surround and its crisp white numbers go into the
#: Chargers' (s24) grass field too, with the dome's detail normal map (lab 1: the two records' fields differed)
TURF_SOURCE = "s23dd.iff"
TURF_MATERIALS = ("color_premipped", "grass_outside_premipped", "numbers")
#: the field textures SoFi paints in full, and their art: the three end-zone panels (both ends share them) and the
#: midfield mark for the teams; for the Super Bowl the NFL shield at midfield and the LXI mark on both 25s, the layout
#: of every Super Bowl field since XXXVIII (sb1, 2026-10-17: LX at Levi's Stadium and LVIII at Allegiant were painted
#: this way; the retail s40 field has no end-zone textures, only these two logo textures)
FIELD_MARKS = {venue: [(f"endzone_N_{part}", f"{venue}_endzone_{part}") for part in "LMR"]
               + [("center_logo", f"{venue}_midfield")] for venue in VENUES}
FIELD_MARKS["s40"] = [("center_logo", "s40_shield"), ("logo", "s40_midfield")]
#: the overlay quads sized to their art's true proportions, each around its own centre or, where a third value is given,
#: moved along the field to that many metres from midfield (the Super Bowl marks to the 25-yard lines: the retail
#: s40 logos sat on the 30s). A fourth value sets the quad's (across, along) metres at the art's own aspect: the
#: midfield shield of a modern Super Bowl is about 12 yards across (measured on the LVIII and LX field diagrams).
FIELD_QUADS = {venue: [("center_logo", f"{venue}_midfield", None)] for venue in VENUES}
SUPER_BOWL_SHIELD_M = (11.0, 11.0 * 4.9508 / 6.8129)
FIELD_QUADS["s40"] = [("center_logo", "s40_shield", None, SUPER_BOWL_SHIELD_M), ("logo", "s40_midfield", 25 * 0.9144)]


def mark_materials(venue):
    return tuple(material for material, _art in FIELD_MARKS[venue])


def keep_mark_palettes(span, graded, marks):
    """(span, entries restored): the painted marks keep their authored palettes after the Modern colour grade.

    The grade's end-zone pass is for retail end zones drawn on grass: it pulls every palette entry of hue 45 to 150
    degrees toward the graded turf. SoFi's end zones and midfield are painted in full in official colours, and that
    pass would move the Rams' sol #FFD100 to (254, 232, 0) and tint the letters' anti-aliased edges, so the marks'
    palettes go back to the authored ones (pixel indices are untouched by the grade) and the span is refit once more.
    Official marks are exact."""
    ml = _ml()
    tx = ml._tools()[0]
    chunk = tx.parse_chunks(graded, allow_trailing=True)[0]
    _rec, decoded = ml._scene(graded, chunk)
    out = bytearray(decoded)
    restored = 0
    for at, palette in marks.items():
        restored += sum(1 for i in range(0, 1024, 4) if out[at:at + 1024][i:i + 4] != palette[i:i + 4])
        out[at:at + 1024] = palette
    if not restored:
        return graded, 0
    rebuilt, _info = ml.fit_span(span, bytes(out))
    back, _ = tx.decode_chunk(rebuilt, tx.parse_chunks(rebuilt, allow_trailing=True)[0])
    sb.require(back == bytes(out), "the field refit read-back differs")
    return rebuilt, restored


#: the field's fitting ladder: the marks at full detail down to 64 colours, then at half detail (each texel doubled) from
#: 256 colours down, then full detail at the fewest colours. Half detail keeps a gradient-rich mark truer than 48 or
#: 32 colours would. Only a field whose span is small needs the lower rungs: the s40 snow fields (85,408 bytes against
#: 112,432 dry: the retail snow textures compress to little, and the NFL's LXI raster does not).
FIELD_LADDER = ([(False, c) for c in (256, 128, 96, 64)] + [(True, c) for c in (256, 128, 96, 64, 48, 32)]
                + [(False, c) for c in (48, 32)])
#: the VC-LZ stream of a field is about 1.30 times its zlib size (measured on the retail s40 snow field, 85,408 against
#: 65,913, and on the SoFi s40ds field, 117,038 against 90,206); the estimate runs low by up to 7 percent at few colours
FIELD_ZLIB_RATIO = 1.30
FIELD_SKIP_OVER = 1.08


def _estimated_size(decoded):
    import zlib
    return int(len(zlib.compress(bytes(decoded), 9)) * FIELD_ZLIB_RATIO)


def field_span(bundle, name, *, dry_bundle=None, turf_bundle=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle: the SoFi field, graded by Modern colour when its
    settings are given (the colour grade runs on the composed art and the span is compressed once, as Arrowhead,
    MetLife and the 2026 venue art do), stepping the authored textures down a palette ladder when the span misses."""
    ml = _ml()
    tx = ml._tools()[0]
    venue = name[:3]
    chunk = ml.bundle_scenes(bundle)["field"]
    span = ml.scene_span(bundle, chunk)
    dry = None
    if dry_bundle is not None and dry_bundle is not bundle:
        dchunk = ml.bundle_scenes(dry_bundle)["field"]
        d_rec, d_dec = ml._scene(dry_bundle, dchunk)
        dry = (d_dec, d_rec, dchunk.system_bytes)
    turf = None
    if turf_bundle is not None and turf_bundle is not bundle:
        tchunk = ml.bundle_scenes(turf_bundle)["field"]
        t_rec, t_dec = ml._scene(turf_bundle, tchunk)
        turf = (t_dec, t_rec, tchunk.system_bytes)
    attempts = []
    base_rec, base_dec = ml._scene(bundle, chunk)
    for half, cap in FIELD_LADDER:
        # a rung the cheap estimate says cannot fit is skipped (the encoder's optimal pass costs about a minute a try)
        estimate = _estimated_size(paint_field(base_dec, base_rec, chunk.system_bytes, venue, dry=dry, turf=turf,
                                               cap=cap, half=half))
        if estimate > chunk.stored_size * FIELD_SKIP_OVER:
            attempts.append(f"{cap} colours{' (half detail)' if half else ''}: skipped, estimated {estimate} bytes")
            continue
        try:
            if colour_settings is not None:
                from . import nfl2k5_modern_color as colour
                marks = {}

                def painter(sp, ch, cap=cap):
                    rec, dec = ml._scene(sp, ch)
                    painted = paint_field(dec, rec, ch.system_bytes, venue, dry=dry, turf=turf, cap=cap, half=half)
                    rows = ml.texture_rows(rec)
                    for material in mark_materials(venue):
                        at = ch.system_bytes + int(rows[material]["palette_offset"])
                        marks[at] = painted[at:at + 1024]
                    return painted, {}
                after, detail = colour.modern_field_scene(span, outer_index=outer_index, settings=colour_settings,
                                                          painter=painter)
                after, restored = keep_mark_palettes(span, after, marks)
                detail = dict(detail or {}, mark_palettes_restored=restored)
            else:
                rec, dec = ml._scene(bundle, chunk)
                painted = paint_field(dec, rec, chunk.system_bytes, venue, dry=dry, turf=turf, cap=cap, half=half)
                after, detail = ml.fit_span(span, painted)
            sb.require(len(after) == len(span), f"{name}: the field escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes", "mark_palettes_restored")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{cap} colours{' (half detail)' if half else ''}: {exc}")
    raise sb.ScneBuildError(f"{name}: the SoFi field does not fit its span: " + " | ".join(attempts))

# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_sofi_model_pins/v2"
RECEIPT_SCHEMA = "nfl2k5_sofi_receipt/v1"
BUILD_CAPTION = "SoFi Stadium for the Rams and Chargers (experimental)"
HELP_TEXT = (
    "SoFi Stadium, built as a new model, for Rams and Chargers home games in every time of day and weather: the bowl "
    "sunk below grade, the translucent canopy on its 37 columns, the Infinity Screen with the live feed, the plaza, "
    "Rivers Lake and a new pregame flyover with an exterior pass; both teams' 2026 end zones and midfield; the venue "
    "named SoFi Stadium, Inglewood, CA, roofed (no rain or snow on the field) and on turf. A franchise's first Super "
    "Bowl (Super Bowl LXI) is played there too, with the NFL shield at midfield and the LXI mark on the 25s. Helmets "
    "reflect the dark domed interior in Chargers games too, not San Diego's open sky. The 2026 venue art leaves these two "
    "venues to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "SoFi Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported SoFi Stadium pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile the twenty-seven stretches from a retail source and pin them (the field depends on the art
    and the Modern colour settings, so the receipt records it instead). The stretches are pinned with the committed
    screen panels (model_sha256) and, when the private portrait panels are present, with those too
    (model_portrait_sha256, and portrait_art: the private panels' SHA-256)."""
    global USE_PORTRAITS
    saved = USE_PORTRAITS
    try:
        USE_PORTRAITS = False
        built = build_all(source, progress=progress)
        portrait, portrait_art = {}, {}
        if all(_private_panel_ok(v) for v in VENUES):
            USE_PORTRAITS = True
            portrait_art = {v: sha(portrait_panel(v).read_bytes()) for v in VENUES}
            portrait = build_all(source, progress=progress, names=[n for n in VARIANTS if n[:3] in VENUES])
    finally:
        USE_PORTRAITS = saved
    bundles = []
    for name in VARIANTS:
        retail, model, info = built[name]
        start, end = stretch(retail)
        row = dict(name=name, size=len(retail), offset=start, length=end - start,
                   retail_sha256=sha(retail[start:end]), model_sha256=sha(model[start:end]),
                   system=info["system"], video=info["video"], scratch=info["scratch"], shapes=info["shapes"])
        if name in portrait:
            row["model_portrait_sha256"] = sha(portrait[name][1][start:end])
        if info.get("reflection"):
            r_start = info["reflection"]["offset"]
            r_end = r_start + info["reflection"]["length"]
            sb.require(r_start >= end, f"{name}: the reflection is inside the stretch")
            row["reflection"] = dict(offset=r_start, length=r_end - r_start, retail_sha256=sha(retail[r_start:r_end]),
                                     model_sha256=sha(model[r_start:r_end]))
        bundles.append(row)
    from . import nfl2k5_sofi_crowd as crowd
    ml = _ml()
    crowds = []
    with ml._outer_image()(str(source)) as archive:
        for outer in crowd.TARGETS:
            e = archive.entries[outer]
            data = archive.read(e.virtual_offset, e.size)
            _new, rec = crowd.crowd_resource(data, outer)
            crowds.append(dict(outer=outer, name_id=e.name_id, size=e.size, offset=rec["offset"], length=rec["size"],
                               retail_sha256=rec["before_sha256"], applied_sha256=rec["after_sha256"]))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, bundles=bundles, crowd=crowds, portrait_art=portrait_art,
               source_note="compiled from the retail archive")
    Path(out_path).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return doc


def _pin(name):
    return next(p for p in model_pins()["bundles"] if p["name"] == name)


def bundle_state(archive, name, *, fan_receipt=None):
    """retail / applied / mixed / foreign for one of the twenty-seven bundles: the stadium stretch and, for the
    REFLECTION_VENUES bundles (their pins carry it), the helmet reflection (mixed when one is the model's and the other
    retail, as on a disc built before the reflection was added)."""
    pin = _pin(name)
    e = _entry(archive, _venue_pins()[name])
    if e.size != pin["size"]:
        return "foreign"
    have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
    from . import nfl2k5_model_fan_art as fans
    if fans.applied(have, pin, fan_receipt) or have in (pin["model_sha256"], pin.get("model_portrait_sha256")):
        state = "applied"
    else:
        state = "retail" if have == pin["retail_sha256"] else "foreign"
    r = pin.get("reflection")
    if r is None:
        return state
    have = sha(archive.read(e.virtual_offset + r["offset"], r["length"]))
    reflection = ("applied" if have == r["model_sha256"] else "retail" if have == r["retail_sha256"] else "foreign")
    if "foreign" in (state, reflection):
        return "foreign"
    return state if state == reflection else "mixed"


def _private_panel_ok(venue):
    """The private portrait panel is present and matches its own manifest."""
    try:
        doc = json.loads((PRIVATE_ART / "private.json").read_text(encoding="utf-8"))
        row = doc["panels"][venue]
        return sha((PRIVATE_ART / row["file"]).read_bytes()) == row["sha256"]
    except (OSError, ValueError, KeyError):
        return False


def screen_panels_used():
    """{venue: 'portraits' or 'committed'}: which Infinity Screen panels a build writes now."""
    return {v: "portraits" if portrait_panel(v) is not None else "committed" for v in VENUES}


def receipt_path(source):
    return Path(str(source) + ".sofi.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported SoFi Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the twenty-seven stretches and the three stadium rows."""
    from . import nfl2k5_sofi_venue as sv
    ml = _ml()
    states = set()
    from . import nfl2k5_model_fan_art as fans
    fan_rows = fans.receipt_rows(source, read_receipt(source))
    with ml._outer_image()(str(source)) as archive:
        for name in VARIANTS:
            try:
                states.add(bundle_state(archive, name, fan_receipt=fan_rows.get(name, {}).get("fan_art")))
            except (sb.ScneBuildError, ValueError):
                return "foreign"
        entry = archive.entries[sv.ROST_OUTER_INDEX]
        rows = sv.rost_state(archive.read(entry.virtual_offset, entry.size))
        for pin in model_pins().get("crowd", ()):
            e = archive.entries[pin["outer"]]
            if e.name_id != pin["name_id"] or e.size != pin["size"]:
                return "foreign"
            have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
            states.add("applied" if have == pin["applied_sha256"] else "retail" if have == pin["retail_sha256"]
                       else "foreign")
    if "foreign" in states or rows == "foreign":
        return "foreign"
    if states == {"applied"} and rows == "applied":
        return "applied"
    if states == {"retail"} and rows == "retail":
        return "retail"
    return "mixed"


status = image_status


def verify(source, *, enabled=True):
    state = image_status(source)
    sb.require(state == ("applied" if enabled else "retail"), f"SoFi Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_sofi")
def check_request(source):
    """The build's quick check before any copy: the stretches and the rows are retail (or already SoFi)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Rams and Chargers packages are {state}; build from a supported "
               "retail source")
    return dict(state=state)


def normal_span(bundle):
    """(offset, span) of a bundle's detail normal map: its first TXTR chunk (after the field and the detail layer)."""
    ml = _ml()
    tx = ml._tools()[0]
    chunk = next(c for c in tx.parse_chunks(bundle, allow_trailing=True) if c.kind == "TXTR")
    return chunk.offset, bytes(bundle[chunk.offset:chunk.offset + 32 + chunk.stored_size])


def _compose(job):
    """Worker: (name, retail bundle, dry retail bundle, current image bundle, colour settings or None, outer, the retail
    turf bundle or None, the image's turf normal-map span or None, the interior cube or None)."""
    name, retail, dry, current, settings, outer, turf, normal, interior = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=sofi_shots(name[:3]), dry_bundle=dry,
                               interior=interior)
    field, finfo = field_span(retail, name, dry_bundle=dry, turf_bundle=turf, colour_settings=settings,
                              outer_index=outer)
    ml = _ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    if normal is not None:
        at, span = normal_span(current)
        sb.require(len(span) == len(normal) and span[4:16] == normal[4:16],
                   f"{name}: the detail normal map's layout differs from the turf's")
        out[at:at + len(normal)] = normal
        finfo = dict(finfo, normal_from=TURF_SOURCE)
    out[start:end] = model[start:end]
    if info.get("reflection"):
        r_start, r_end = info["reflection"]["offset"], info["reflection"]["offset"] + info["reflection"]["length"]
        sb.require(current[r_start:r_end] == retail[r_start:r_end], f"{name}: another option wrote the reflection")
        out[r_start:r_end] = model[r_start:r_end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_sofi")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s23 and s24 to it): the SoFi field, stadium,
    cameras and (s24, s40) collapsed cityscape of the twenty-seven bundles, s24's helmet reflection (SoFi's interior
    cube; the row turns indoor), and the three stadium rows. The retail bundles come
    from ``retail_source``; the image's own bundles keep every other chunk (Modern colour's normal map, divots and
    tint word). With Modern colour on, the field art is composed before the colour grade and compressed once, and the
    colour receipt is updated so Modern colour still recognizes its bytes.
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_sofi_venue as sv
    ml = _ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries SoFi Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"SoFi Stadium needs retail Rams and Chargers packages (found {state})")
    try:
        colour_receipt = colour.read_image_receipt(target)
    except (OSError, ValueError):
        colour_receipt = None
    settings = colour_receipt.get("settings") if colour_receipt else None
    colour_before = _colour_states(target, colour_receipt) if colour_receipt else None
    retail = read_retail(retail_source)
    pins = _venue_pins()
    current = {}
    with ml._outer_image()(str(target)) as archive:
        for name in VARIANTS:
            e = _entry(archive, pins[name])
            data = archive.read(e.virtual_offset, e.size)
            chunk = ml.bundle_scenes(retail[name])["field"]
            have = sha(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
            graded = ((colour_receipt or {}).get("bundle_pins", {}).get(name, {}).get("sites") or [])
            ok = have == sha(ml.scene_span(retail[name], chunk)) or any(
                s.get("kind") == "field" and s.get("applied") == have for s in graded)
            sb.require(ok, f"{name}: the field is neither retail nor Modern colour's; another option wrote it")
            current[name] = data
    turf_normal = normal_span(current[TURF_SOURCE])[1]
    interior = interior_reflection(retail[INTERIOR_BUNDLE])
    jobs = [(n, retail[n], retail[f"{n[:4]}d.iff"] if n[4] != "d" else None, current[n], settings, pins[n]["outer"],
             retail[TURF_SOURCE] if n[:3] != TURF_SOURCE[:3] else None,
             turf_normal if n[:3] != TURF_SOURCE[:3] else None,
             interior if n[:3] in REFLECTION_VENUES else None)
            for n in VARIANTS]
    receipt = dict(schema=RECEIPT_SCHEMA, label=LABEL, runtime_witnessed=False, colour=settings is not None, bundles={},
                   screen_panels=screen_panels_used())
    new_colour = deepcopy(colour_receipt) if colour_receipt else None
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="SoFi Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the SoFi bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"), reflection=info.get("reflection"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = sv.apply_rost(archive)
        receipt["crowd"] = _apply_crowd(archive)
    if new_colour is not None:
        new_colour["sofi"] = dict(bundles=sorted(receipt["bundles"]))
        # Read back bundle by bundle: the SoFi bundles must be Modern colour's under the updated receipt, and
        # every other bundle must keep the state it had before this step. (A whole-image check would also judge
        # bundles another step wrote after Modern colour without re-pinning its receipt: lab 2, 2026-09-24, failed
        # on the MetLife model's s18/s19 stretches. Those keep their state and are named in the receipt.)
        colour_after = _colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after SoFi Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"SoFi Stadium changed the colour state of other bundles: {', '.join(moved)}")
        receipt["colour_other_bundles"] = {state: sorted(n for n in colour_after if n not in mine
                                                         and colour_after[n] == state)
                                           for state in sorted({colour_after[n] for n in colour_after if n not in mine})
                                           if state != new_colour["state"]}
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("SoFi Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None,
                colour_other_bundles=receipt.get("colour_other_bundles"))


def _colour_states(target, colour_receipt):
    """{bundle name: Modern colour state under ``colour_receipt``} for every bundle Modern colour pins."""
    from . import nfl2k5_modern_color as colour
    with colour._outer_image()(str(target)) as archive:
        return {pin["name"]: colour._receipt_bundle_state(archive, pin, colour_receipt)
                for pin in colour._pins()["bundles"]}


def _apply_crowd(archive):
    """The four crowd outers (2026 superfans), each checked against its pin and written back."""
    from . import nfl2k5_sofi_crowd as crowd
    out = []
    for pin in model_pins()["crowd"]:
        e = archive.entries[pin["outer"]]
        data = archive.read(e.virtual_offset, e.size)
        have = sha(data[pin["offset"]:pin["offset"] + pin["length"]])
        if have == pin["applied_sha256"]:
            out.append(dict(outer=pin["outer"], state="already_applied"))
            continue
        sb.require(have == pin["retail_sha256"], f"crowd outer {pin['outer']} is not retail")
        new, rec = crowd.crowd_resource(data, pin["outer"])
        sb.require(rec["after_sha256"] == pin["applied_sha256"], f"crowd outer {pin['outer']} differs from its pin")
        archive.write(e.virtual_offset, new)
        sb.require(archive.read(e.virtual_offset, e.size) == new, f"crowd outer {pin['outer']}: write-back differs")
        out.append(dict(outer=pin["outer"], state="applied", offset=rec["offset"], size=rec["size"]))
    return out


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_sofi_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-bundles", help="write the twenty-seven SoFi bundles (stadium stretch and field) to a folder")
    b.add_argument("source"); b.add_argument("out")
    a = sub.add_parser("apply-lab", help="lab only: write the SoFi stretches and rows into a built disc")
    a.add_argument("disc"); a.add_argument("--source", required=True)
    st = sub.add_parser("status"); st.add_argument("source")
    rp = sub.add_parser("record-pins"); rp.add_argument("source"); rp.add_argument("--out", default=str(PINS_PATH))
    args = parser.parse_args(argv)
    say = lambda m, d, t: print(f"  {m}", flush=True)  # noqa: E731
    if args.command == "status":
        print(image_status(args.source))
        return 0
    if args.command == "record-pins":
        doc = record_pins(args.source, args.out, progress=say)
        print("PINS_OK", len(doc["bundles"]))
        return 0
    if args.command == "build-bundles":
        out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
        info = {}
        retail = read_retail(args.source)
        for name, (_r, model, i) in build_all(args.source, progress=say).items():
            field, finfo = field_span(retail[name], name, dry_bundle=retail[f"{name[:4]}d.iff"])
            chunk = _ml().bundle_scenes(retail[name])["field"]
            model = model[:chunk.offset] + field + model[chunk.offset + len(field):]
            (out / name).write_bytes(model)
            info[name] = dict(i, field=finfo)
        (out / "build.json").write_text(json.dumps(info, indent=1, default=str) + "\n", newline="\n")
        print("SOFI_BUNDLES_OK", len(info))
        return 0
    receipt = apply_lab_disc(args.disc, args.source, progress=say)
    Path(str(args.disc) + ".u6-sofi.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("U6_SOFI_APPLIED", len(receipt["bundles"]), receipt["rost"].get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
