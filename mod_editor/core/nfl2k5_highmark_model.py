"""Highmark Stadium model (experimental): the Buffalo Bills' new Highmark Stadium (Orchard Park, opened 2026) built from
scratch as the stadium scene of venue record s03 (retail Ralph Wilson Stadium), all nine bundles (day, afternoon, night;
dry, rain, snow).

Job st (2026-09-25), on u5's builder and u6's SoFi methods. References (the Wikipedia article, the Populous and Dezeen
texts, OpenStreetMap, the ticketing seat map, the Commons photos and the Bills' 2026 galleries) are cited in the st
report. The scene:

* the open-air bowl in its four different stacks: west (the Bills' and press side), the 100 level, two suite levels,
  the VIP boxes, the 300 and the 400 level; east, the 100 level, the LED ribbon, the two 200-level club tiers with the
  loge band between them and the steep 400 level; north, the field-level club, the GA+ concourse 12 ft above the field,
  sections 121 to 125 and the 22-row 300 level under the video board; south, 38 rows, the 200 level and the 400 level;
  crowd billboards in the retail convention, cut at every aisle (u6's method), on a red and royal seat mosaic;
* the 360-degree canopy over the stands, rising from its inner edge to the facade and higher along the sidelines than
  at the ends, with the blue LED line and the floodlights under its inner edge and the light-glow and flare markers on
  it; the field stays open to the sky, the rain and the snow;
* the two end-zone video boards on the ``jumbo_tron`` material the game draws its live feed into (a crop of the feed at
  the board's own aspect, never stretched), their partner panels, and the Highmark Stadium sign over each;
* the facade on the OpenStreetMap outline: the dark iron-spot brick base, the colonnade of fins with grey perforated
  panels up to the canopy, the glass entrances at the north end and the corners, and the Highmark Stadium wordmark on
  each of its four aspects;
* outside: the plaza, the lawns, the parking lots and roads from OpenStreetMap, Abbott Road, and the old stadium's
  cleared site across it;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes (moved onto the boards), the markers and the materials the executable
  looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x plan west on the Bills' and press side; y up from the field; z along, +z the
north end zone toward azimuth 347 degrees) and centimetres in the game. EXPERIMENTAL and UNWITNESSED in game unless a
report says otherwise.
"""
from __future__ import annotations

from . import nfl2k5_official_marks as official

import hashlib
import json
from . import exact_math as math
import struct
from pathlib import Path


class _LazyNumpy:
    # the Build panel imports this module for its caption and help text; both studios must open without numpy
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()

from . import nfl2k5_metlife_model as mm
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env

OWNER = "nfl2k5_highmark_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_highmark_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s03"
VENUES = (VENUE,)
#: the field sits below the surrounding grade ("The Pit"); the concourses open at grade (DESIGN from the 2026 photos)
GRADE = 7.5
_FOOTPRINT = None

Mesh, blend = mm.Mesh, mm.blend
toward_field, up_toward_field, up, down = mm.toward_field, mm.up_toward_field, mm.up, mm.down


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


# ------------------------------------------------------------------------------------------------ the measured plan

#: b81 second pass (2026-12-22). Every plan line, aisle and height below was measured from six pictures whose cameras were
#: solved together from the painted field and shared points of the building (two Commons photos: HighmarkDay, 2026-10-04,
#: from the east 400 level, and HighmarkFieldLevel, 2026-08-08, from the north end; four frames of a 2026 drone tour of the
#: empty stadium). x is west, z is north, y is up, in metres. The sidelines are bowed, as built.
#: the field wall's foot, west side from south to north (the east side mirrors it to within a metre)
WALL_SIDE = [(32.0, -61.8), (33.4, -54.0), (36.0, -44.0), (38.4, -34.0), (39.9, -28.0), (41.2, -16.2), (42.0, -7.0), (42.0, 6.7),
             (40.8, 19.5), (40.0, 24.9), (38.6, 34.0), (36.2, 44.0), (33.2, 55.0), (31.0, 62.5)]
#: the turf's edge on the west half, north to south (the same straightened photo); the east half mirrors it
TURF_EDGE = ((0.0, 60.8), (26.0, 60.8), (28.6, 59.6), (29.8, 57.0), (30.5, 52.0), (33.0, 40.0), (35.5, 25.0), (37.2, 15.0), (37.6, 0.0), (37.4, -12.0),
             (36.0, -25.0), (34.0, -35.0), (30.5, -50.0), (29.6, -57.0), (28.4, -59.8), (26.0, -60.8), (0.0, -60.8))
ZN, ZS, XN, XS = 64.0, 65.4, 21.0, 27.0          # the end walls: distance from the centre, half width
#: the ribbon's front edge (every deck over the lower bowl but the 400 level starts on it), south to north
RIBBON_SIDE = [(42.4, -84.0), (47.0, -81.0), (52.7, -75.0), (57.5, -65.0), (60.3, -55.0), (62.2, -45.0), (63.4, -35.0),
               (64.2, -25.0), (64.8, -15.0), (65.0, -5.0), (65.0, 5.0), (64.7, 15.0), (63.9, 25.0), (62.2, 35.0), (60.2, 45.0),
               (57.8, 55.0), (55.2, 65.0), (53.1, 71.5)]
#: the 400 level: (front x, z), (back x, y, z) of every aisle, from the north board's west side round by west, south and east
UPPER_Y = 30.3
UPPER = [((22.4, 98.0), (23.9, 38.3, 108.5)), ((29.2, 95.4), (30.8, 38.5, 107.4)), ((38.4, 90.8), (43.2, 38.9, 101.8)),
         ((45.0, 86.6), (53.0, 40.0, 97.4)), ((52.4, 80.0), (63.4, 40.6, 90.7)), ((57.9, 74.8), (69.6, 40.2, 83.4)),
         ((63.3, 69.8), (76.2, 39.3, 76.1)), ((67.1, 58.6), (80.0, 39.3, 62.6)), ((70.2, 46.5), (82.8, 39.3, 49.4)),
         ((72.0, 34.7), (84.4, 39.3, 36.6)), ((73.2, 22.3), (86.2, 39.3, 24.0)), ((74.4, 11.0), (87.6, 39.3, 11.8)),
         ((75.0, -0.5), (88.2, 39.3, -0.9)), ((75.0, -11.6), (88.2, 39.3, -12.4)), ((74.0, -24.7), (87.0, 39.3, -26.1)),
         ((72.4, -37.3), (85.6, 39.3, -39.2)), ((71.4, -48.8), (84.6, 39.3, -51.1)), ((70.4, -60.4), (83.2, 39.3, -63.4)),
         ((66.3, -73.0), (78.0, 39.3, -78.6)), ((60.3, -82.0), (70.6, 39.8, -91.0)), ((52.0, -88.0), (59.4, 40.0, -100.0)),
         ((42.4, -96.5), (46.9, 39.8, -108.6)), ((30.8, -99.5), (32.7, 39.4, -112.6)), ((18.0, -101.4), (18.6, 39.2, -114.4)),
         ((5.9, -101.8), (6.4, 39.2, -115.0)), ((-6.8, -101.8), (-6.7, 39.2, -115.0)), ((-19.7, -101.2), (-19.8, 39.2, -114.4)),
         ((-29.8, -99.8), (-32.0, 39.4, -112.4)), ((-42.5, -95.8), (-48.6, 40.4, -108.8)), ((-52.5, -88.4), (-61.6, 41.8, -101.0)),
         ((-60.3, -75.8), (-77.0, 43.3, -87.2)), ((-65.0, -60.1), (-88.0, 44.7, -66.3)), ((-67.7, -48.6), (-92.0, 44.8, -53.7)),
         ((-69.6, -37.1), (-94.0, 44.8, -40.6)), ((-71.0, -25.1), (-95.8, 44.8, -27.5)), ((-72.0, -13.1), (-97.1, 44.8, -14.2)),
         ((-72.0, -1.0), (-97.1, 44.8, -1.0)), ((-71.8, 10.8), (-96.9, 44.8, 12.2)), ((-70.5, 22.8), (-95.5, 44.7, 24.8)),
         ((-68.7, 34.7), (-93.4, 44.7, 37.8)), ((-66.5, 46.3), (-90.1, 44.3, 50.3)), ((-63.0, 58.5), (-85.4, 44.0, 63.1)),
         ((-58.6, 68.7), (-77.0, 42.8, 74.1)), ((-55.0, 74.6), (-69.0, 41.4, 83.6)), ((-51.1, 79.9), (-62.4, 40.8, 91.0)),
         ((-44.1, 86.8), (-52.4, 39.8, 97.3)), ((-37.5, 91.2), (-43.0, 39.2, 102.6)), ((-28.2, 95.8), (-30.2, 38.5, 107.6)),
         ((-22.4, 98.0), (-23.9, 38.3, 108.5))]
#: the field wall's buffalo boards rise over the rest of it (day photo: 35 to 30)
BISON_H = 2.75
#: the 400 level's south block stands forward of the ring over the board, two rows lower: half width and front (y, z), its aisles
SOUTH_UP = (24.7, 28.1, -97.8)
SOUTH_UP_AISLES = [((18.2, 18.6, -114.4)), ((6.9, 6.8, -115.0)), ((-6.8, -6.7, -115.0)), ((-18.6, -18.9, -114.5))]
#: the west 300 level's slab, south of the straight: round the corner to the partner panels
SLAB_SW = [(31.9, -88.2), (37.6, -86.2), (42.0, -83.2), (46.0, -80.4)]
#: the lower bowl's aisles on a sideline: (z at the wall, x and z under the ribbon), from the tunnel at the south end north to
#: the walkway; the ones north of it are cut by the walkway (z at the wall, walkway front x y z, walkway back x y z, top x z)
LOW_TOP = 12.2
LOW_SIDE = [(-61.5, 57.6, -73.6), (-53.3, 61.0, -60.0), (-43.2, 63.9, -48.6), (-32.6, 65.8, -36.6), (-20.0, 67.0, -23.0),
            (-7.0, 67.5, -8.0), (6.0, 67.5, 5.6), (19.5, 66.8, 20.5)]
LOW_NORTH = [(32.8, (45.7, 5.2, 34.4), (47.9, 6.1, 34.6), (64.7, 35.0)), (43.3, (47.6, 6.2, 45.8), (49.8, 7.1, 46.0), (62.5, 46.3)),
             (54.5, (48.4, 6.3, 58.0), (50.6, 7.2, 57.8), (59.6, 58.1))]
#: the canopy's inner edge, south round by the west to the north and back by the east: solved from ten pictures at once, the
#: six inside ones and the four sides of the September 15, 2026 drone flight (the flight's overhead frame alone fixes the plan:
#: its camera follows from sixteen points of the painted field to 0.4 px). The corners reach further out than the inside showed.
CANOPY_RING = [(-1.29, 50.18, -90.82), (12.1, 49.92, -90.05), (23.44, 49.81, -89.06), (33.0, 50.42, -87.63),
    (41.66, 51.84, -84.29), (49.23, 53.33, -78.54), (55.29, 54.65, -70.56), (59.85, 55.98, -60.54), (62.89, 57.14, -48.95),
    (64.94, 58.09, -36.25), (66.67, 58.86, -22.92), (67.98, 59.29, -9.37), (68.55, 59.47, 4.13), (68.27, 59.39, 17.42),
    (67.39, 59.09, 30.62), (65.8, 58.58, 44.09), (63.25, 57.64, 57.75), (59.21, 56.27, 70.15), (52.32, 54.63, 79.36),
    (42.71, 52.81, 85.24), (31.55, 51.14, 88.75), (19.42, 50.05, 90.36), (6.99, 49.6, 90.74), (-5.35, 49.62, 90.89),
    (-17.32, 49.86, 90.78), (-28.39, 50.57, 89.48), (-38.27, 52.02, 86.47), (-47.24, 53.75, 81.86), (-55.5, 55.28, 76.36),
    (-61.55, 56.41, 69.23), (-65.0, 57.42, 59.36), (-67.59, 58.44, 47.62), (-69.6, 59.19, 34.97), (-70.78, 59.65, 21.61),
    (-71.41, 59.88, 7.75), (-71.42, 59.85, -6.36), (-70.81, 59.55, -20.4), (-69.71, 59.07, -33.98), (-67.97, 58.48, -46.6),
    (-65.45, 57.69, -57.81), (-62.28, 56.65, -67.45), (-57.9, 55.46, -75.6), (-51.65, 54.17, -82.63), (-42.72, 52.73, -88.0),
    (-30.48, 51.35, -90.63), (-15.99, 50.53, -91.1)]
#: the facade's outline is OpenStreetMap's, moved onto the measured field and opening (x west, z north)
SITE_SHIFT = (1.65, 3.0)
#: the facade's fins in plan, where the same pictures show them
FINS = [(37.71, 129.69), (-35.02, 128.2), (-43.35, 126.26), (-53.18, 123.97), (-62.55, 118.82), (-72.25, 111.78),
    (-100.07, 74.97), (-102.03, 66.53), (-103.97, 58.23), (-105.39, 51.39), (-106.05, 45.04), (-106.72, 38.59),
    (-107.39, 32.22), (-108.04, 25.95), (-108.68, 19.8), (-109.34, 13.21), (-109.95, 6.75), (-110.4, -0.06),
    (-110.74, -6.23), (-110.65, -12.71), (-110.37, -19.09), (-110.01, -24.93), (-109.54, -31.2), (-109.06, -37.45),
    (-107.79, -43.64), (-106.49, -49.88), (-105.19, -56.13), (-103.74, -62.44), (-101.9, -70.26), (-100.27, -77.19),
    (-96.46, -84.63), (-91.94, -91.51), (-86.05, -100.47), (-32.62, -130.68), (-24.11, -131.37), (-13.68, -131.19),
    (-2.29, -130.58), (8.72, -129.99), (20.29, -129.37), (29.52, -128.66), (38.27, -127.33), (46.78, -126.04),
    (56.03, -121.09), (65.95, -115.16), (74.69, -109.25), (94.05, -79.93), (98.89, -70.14), (100.64, -62.19),
    (102.15, -53.94), (103.31, -47.32), (104.18, -40.9), (105.08, -34.27), (105.97, -27.75), (106.74, -21.07),
    (107.25, -14.64), (107.78, -8.0), (107.99, -1.33), (107.87, 5.29), (107.76, 11.39), (107.64, 17.74), (106.4, 24.18),
    (105.14, 30.69), (103.86, 37.29), (102.52, 44.22), (101.29, 50.58), (100.08, 56.87), (98.88, 63.08), (97.46, 70.37),
    (94.08, 78.65), (90.47, 86.47), (86.21, 94.48), (79.04, 103.97), (67.33, 114.92), (57.5, 121.79), (46.44, 126.85)]
#: heights round the drum by the angle from the end line's middle (0) to the side's middle (90): the white line under the roof's
#: rounded edge, and the foot of the metal panels
WALL_TOP = ((0, 15.3, 23.9, 29.3, 35, 43.5, 51.8, 59.5, 66.8, 76.7, 90), (39.3, 39.4, 40.0, 40.9, 42.5, 44.8, 46.6, 48.4, 49.2, 50.1, 50.9))
WALL_FOOT = ((0, 18, 23, 29, 36, 43, 50, 57, 61, 64, 68, 75, 90), (25.7, 25.7, 25.9, 24.8, 23.3, 20.6, 19.7, 19.0, 18.0, 16.9, 16.0, 15.1, 15.1))
#: the side entrances (z from, to; west and east), their glass up to the panels, the south mesh (x from, to) and the north portal
ENTRANCES = {1: (-29.5, 36.5), -1: (-37.5, 26.5)}
ENTRANCE_TOP, SOUTH_MESH, PORTAL_X = 25.3, (-24.5, 29.5), (-35.3, 37.5)
#: the ground picture's half size round the field, metres
GROUND_HALF = 256.0


def outline(n=132, soft=5.0):
    """The facade's plan, rounded: the map's 39 corners walked in even steps and each point averaged with its neighbours
    (``soft`` metres), because the wall is one smooth curve in every picture."""
    P = np.array([(x + SITE_SHIFT[0], z + SITE_SHIFT[1]) for x, z in footprint()["facade"]], float)
    Q = np.vstack([P, P[:1]])
    L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(Q[:-1], Q[1:])])])
    s = np.linspace(0.0, L[-1], n, endpoint=False)
    E = np.stack([np.interp(s, L, Q[:, k]) for k in (0, 1)], axis=1)
    step = float(L[-1]) / n
    w = [math.exp(-0.5 * (k * step / soft) * (k * step / soft)) for k in range(-6, 7)]
    out = sum(c * np.roll(E, k, axis=0) for c, k in zip(w, range(-6, 7))) / sum(w)
    return [(float(x), float(z)) for x, z in out]


def drum_angle(x, z):
    return math.degrees(math.atan2(abs(x + 1.4) / 109.5, abs(z) / 131.5))


#: the lamp clusters (their lowest lamp), west side south to north
LAMPS_HALF = [(49.8, 43.9, -97.7), (60.3, 45.7, -88.4), (68.6, 47.8, -78.4), (72.7, 49.2, -68.4), (77.6, 50.3, -56.0), (78.8, 50.7, -43.9),
              (79.8, 50.8, -31.8), (80.7, 50.9, -19.4), (81.2, 50.8, -7.0), (81.0, 50.8, 5.3), (80.1, 50.6, 17.4), (78.7, 50.3, 29.4),
              (77.1, 50.1, 41.4), (75.0, 49.7, 53.5), (72.0, 49.0, 67.0), (67.5, 47.6, 78.9), (57.9, 45.8, 88.4), (47.9, 43.9, 96.7)]
#: the east side hangs its own 19 further out (each fixed by two or three photos), north to south
LAMPS_EAST = [(-35.9, 43.5, 105.6), (-47.2, 43.9, 100.6), (-58.0, 45.6, 92.2), (-69.2, 47.5, 82.6), (-75.8, 49.5, 71.6), (-81.0, 50.6, 56.9), (-84.0,
              51.2, 44.4), (-86.1, 51.4, 31.8), (-87.5, 51.6, 18.4), (-88.0, 51.6, 5.7), (-88.2, 51.5, -7.1), (-88.2, 51.4, -20.2), (-87.9, 51.1,
              -33.2), (-87.1, 51.4, -46.4), (-85.6, 51.1, -59.8), (-81.6, 50.8, -75.5), (-76.3, 48.9, -87.6), (-64.0, 47.0, -97.3), (-52.3, 44.9,
              -105.9)]


class LoopPoint(mm.LoopPoint):
    """A plan point: x, z, outward normal, arc length."""
    __slots__ = ("w",)


def _normals(P, closed=False):
    """Outward unit normals of a plan polyline, averaged at its corners."""
    P = np.asarray(P, float)
    n = len(P)
    out = []
    for i in range(n):
        a = P[i - 1] if i or closed else P[i]
        b = P[(i + 1) % n] if i + 1 < n or closed else P[i]
        t = b - a
        v = np.array([t[1], -t[0]]) / max(1e-9, math.hypot(float(t[0]), float(t[1])))
        c = P[i]
        out.append(v if v[0] * c[0] + v[1] * c[1] >= 0 else -v)
    return out


def _loop(P):
    """A closed counter-clockwise ring of LoopPoints (the first point again at the end)."""
    N = _normals(P, True)
    out, s = [], 0.0
    for i in range(len(P) + 1):
        x, z = P[i % len(P)]
        if i:
            s += math.dist(P[i - 1], (x, z))
        nx, nz = float(N[i % len(P)][0]), float(N[i % len(P)][1])
        lp = LoopPoint(x, z, nx, nz, s, abs(nx), abs(nz))
        lp.w = None
        out.append(lp)
    return out


def _mirror(P):
    return [(-p[0],) + tuple(p[1:]) for p in P]


PARAMS = dict(
    loop=dict(zn=ZN, zs=ZS),
    wall=dict(height=2.15),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, lean=0.35, aisle=1.5),
    seats=dict(rows_per_v=21.0, rows_per_grid=4),
    #: slab bottoms and tops of the decks over the lower bowl (metres over the field)
    west=dict(ribbon=(12.8, 14.1), loge=(17.6, 18.1), mid=(21.45, 22.0)),
    east=dict(ribbon=(12.4, 13.8), loge=(18.4, 18.9), mid=(24.9, 25.5)),
    south=dict(ribbon=(12.8, 14.2)), north=dict(ribbon=(12.7, 15.6)),
    press=dict(south=-70.5, north=77.0, setback=8.4, y=(39.6, 48.9)),
    canopy=dict(outer_y_side=49.0, outer_y_end=39.6, depth=1.0, fall=0.55, bay=13.0),
    boards=dict(north=dict(width=38.2, height=11.1, y=30.2, z=104.6), south=dict(width=48.8, height=8.1, y=19.2, z=-97.5),
                strip=1.5, feed=17.6, sign_w=25.0, sign_h=6.6),
    lights=dict(l=4.5, w=1.05, tilt=28.5),
    facade=dict(base=10.0, fin_every=6.2, panel_h=12.5, portal_w=64.0, portal_h=30.0),
)


# ------------------------------------------------------------------------------------------------ the model

class Line:
    """One line up a deck, from its front row to its back row (three or more points where the deck's edge bends), read by
    height. ``aisle``: the fans leave a stair here."""

    def __init__(self, *pts, aisle=True):
        self.P = np.asarray(pts, float)
        self.aisle = aisle

    def at(self, y):
        Y = self.P[:, 1]
        return np.array([float(np.interp(y, Y, self.P[:, 0])), float(np.clip(y, Y[0], Y[-1])), float(np.interp(y, Y, self.P[:, 2]))])


class Highmark(sm.SoFi):
    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        west = [q for q in WALL_SIDE]
        ring = [(x, z) for x, z in west] + [(XN, ZN), (-XN, ZN)] + [(-x, z) for x, z in reversed(west)] + [(-XS, -ZS), (XS, -ZS)]
        self.loop = _loop(ring)
        self.meshes, self.markers = {}, {}
        self.decks = {}
        self.counts = {}

    # -- build ----------------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (held by test_b778_crowd_cutaway).
    CUTAWAY = (52.0, 13.0, 0.00)

    def build(self):
        self._canopy()
        self._lower()
        self._side_decks()
        self._north()
        self._south()
        self._upper()
        self._walls()
        self._lights()
        self._boards()
        self.nosebleed = self.CUTAWAY
        self._facade()
        self._exterior()
        self._trim_crowd()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        self._late_floor()                # last, so that every earlier shape and the light baked for it stay as they are
        return self

    def _late_floor(self):
        """The walk behind the north stand's first rows: no camera looks down under the ribbon to the lawn."""
        m = Mesh("late_sign_floor")
        self.meshes[m.name] = m
        m.quad("hm_dark", (-24.0, 12.0, 82.6), (24.0, 12.0, 82.6), (24.0, 12.0, 86.0), (-24.0, 12.0, 86.0), (0, 0), (12, 0), (12, 1), (0, 1),
               facing=up)
        for x in (-6.1, 6.1):                         # the joints beside its middle section
            m.quad("hm_concrete", (x - 0.5, 9.9, 76.3), (x + 0.5, 9.9, 76.3), (x + 0.5, 11.55, 81.7), (x - 0.5, 11.55, 81.7), (0, 0), (0.2, 0), (0.2, 1),
                   (0, 1), facing=up_toward_field)
        for x0, x1 in ((-66.0, -47.0), (47.0, 66.0)):      # and under the first rows in its two corners
            m.quad("hm_dark", (x0, 1.2, 56.0), (x1, 1.2, 56.0), (x1, 1.2, 76.0), (x0, 1.2, 76.0), (0, 0), (4, 0), (4, 4), (0, 4), facing=up)
        # dark walls deep under the four stands, behind the suites, the stairs and the tunnels
        for a, b in (((-46.0, -95.0), (46.0, -95.0)), ((-46.0, 92.0), (46.0, 92.0)), ((-64.0, -62.0), (-64.0, 72.0)), ((64.0, -62.0), (64.0, 72.0))):
            m.quad("hm_dark", (a[0], -0.4, a[1]), (b[0], -0.4, b[1]), (b[0], 7.0, b[1]), (a[0], 7.0, a[1]), (0, 1), (20, 1), (20, 0), (0, 0),
                   facing=toward_field)

    def mesh(self, name):
        return self.meshes.setdefault(name, Mesh(name))

    # -- the deck builder ------------------------------------------------------------------------------------------------
    def _deck(self, name, mesh, lines, rise, *, holes=(), ceiling=None, crowd=True, fade=(0.35, 0.68), seats=True, band=None):
        """One seating deck over measured lines: the rows follow heights, so a deck's edge may climb along a tunnel or a
        walkway. ``holes``: (section, from, to across it, lowest y, highest y) left open for stairs and openings.
        The seats run red at the front rows, mixed, royal at the back (every 2026 photo)."""
        m = self.mesh(mesh)
        y0, y1 = min(l.P[0, 1] for l in lines), max(l.P[-1, 1] for l in lines)
        R = max(1, int(round((y1 - y0) / rise)))
        ys = [y0 + (y1 - y0) * k / R for k in range(R + 1)]
        self.decks[name] = dict(lines=lines, ys=ys)
        self.counts[name] = sum(1 for _ in lines) - 1
        step = self.p["seats"]["rows_per_grid"]
        if any(len(l.P) > 2 for l in lines):                    # a bent edge: finer rows, one at each bend
            step = 1 if R > 9 else 2
        bends = {int(round((float(p[1]) - y0) / (y1 - y0) * R)) for l in lines for p in l.P[1:-1]}
        ks = sorted(set(list(range(0, R + 1, step)) + [R]) | {k for k in bends if 0 < k < R})
        u, us = 0.0, []
        for i, l in enumerate(lines):
            if i and (l.aisle or lines[i - 1].aisle):
                u = float(round(u)) + 1.0 if l.aisle else u + 0.5
            elif i:
                u += 0.5
            us.append(u)
        if seats:
            a = min(range(len(ks)), key=lambda i: abs(ks[i] - fade[0] * R))
            b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - fade[1] * R)))
            pts = [[tuple(l.at(ys[k])) for l in lines] for k in ks]
            uvs = [[(x, k / self.p["seats"]["rows_per_v"]) for x in us] for k in ks]
            for mat, i0, i1 in (("hm_seat_front", 0, a), ("hm_seat_mid", a, b), ("hm_seat_back", b, len(ks) - 1)):
                if i1 > i0:
                    m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)
        if crowd:
            self._fans(m, lines, ys, holes, ceiling, band)

    def _fans(self, m, lines, ys, holes, ceiling, band=None):
        q = self.p["crowd"]
        n_ = band or q["rows_per_band"]
        R = len(ys) - 1
        half = q["aisle"] / 2.0
        for b, k in enumerate(range(0, R, n_)):
            quarter = [0.0, 0.5, 0.25, 0.75][b % 4]
            ya, yb = ys[k], ys[min(k + n_, R)]
            h = min((yb - ya) + (q["extra"] if n_ > 1 else 0.8), 2.4)
            v0 = b * 0.37
            for i in range(len(lines) - 1):
                l0, l1 = lines[i], lines[i + 1]
                if (l0.P[0, 1] >= yb - 1e-6 and l1.P[0, 1] >= yb - 1e-6) or (l0.P[-1, 1] <= ya + 1e-6 and l1.P[-1, 1] <= ya + 1e-6):
                    continue
                p0, p1, q0, q1 = l0.at(ya), l1.at(ya), l0.at(yb), l1.at(yb)
                L = math.dist(p0, p1)
                e0, e1 = (half if l.aisle else 0.15 if len(l.P) < 3 else 0.35 for l in (l0, l1))
                a0, a1 = e0 / max(L, 1e-6), 1.0 - e1 / max(L, 1e-6)
                spans = [(a0, a1)]
                for s, f0, f1, lo, hi in holes:
                    if s == i and ya < hi and yb > lo:
                        spans = [w for x, y in spans for w in ((x, min(y, f0)), (max(x, f1), y)) if w[1] > w[0]]
                for x, y in spans:
                    if (y - x) * L < 0.9:
                        continue
                    bot, top = [], []
                    row = (p1 - p0) / max(L, 1e-6)
                    last = yb >= min(l0.P[-1, 1], l1.P[-1, 1]) - 1e-6
                    for f, l in ((x, l0), (y, l1)):
                        base = p0 + (p1 - p0) * f
                        back = q0 + (q1 - q0) * f
                        out = back - base
                        side = row * float(math.np_dot(out, row))           # along the row: the deck's slanting edge or aisle
                        ln = max(1e-6, math.hypot(float(out[0]), float(out[2])))
                        off = np.array([out[0] / ln, 0.0, out[2] / ln]) * 0.15
                        yb_ = base[1] + q["lift"]
                        hh = h
                        if ceiling is not None:
                            hh = min(hh, ceiling - self.CEILING_GAP - yb_)
                        climb = max(1e-6, float(back[1] - base[1]))
                        lean = (out - side) * (0.05 if last else q["lean"]) + side * (min(hh / climb, 1.0) if l.aisle or len(l.P) > 2 else 0.05 if last else q["lean"])
                        bot.append(tuple(np.array([base[0], yb_, base[2]]) + off))
                        top.append(tuple(np.array([base[0] + lean[0], yb_ + max(hh, 0.0), base[2] + lean[2]]) + off))
                    if min(t[1] - w[1] for t, w in zip(top, bot)) < self.CEILING_MIN_H:
                        continue
                    vs = mm.crowd_band_v(bot, top, v0)
                    v0 = float(vs[-1]) + 0.13
                    uu = [mm.crowd_u(quarter, w, t) for w, t in zip(bot, top)]
                    m.grid("crowd", [bot, top], [[(c[0], v) for c, v in zip(uu, vs)], [(c[1], v) for c, v in zip(uu, vs)]],
                           facing=toward_field)

    def _trim_crowd(self):
        """A row of fans that cuts through a wall, a stair or a ledge is shortened (from either end, or lower) until it
        stands clear, so its section does not show a bare stripe of seats; what no cut saves, ``_clear_crowd`` takes out."""
        S = []
        for mesh in self.meshes.values():
            P = np.asarray(mesh.P, float)
            S += [P[np.array(t)] for mat, strips in mesh.groups.items() if mat != "crowd" for t in map(mm._strip_triangles, strips) if t]
        S = np.concatenate(S)
        s_lo, s_hi = S.min(1), S.max(1)

        def cut(Q):
            T = np.array([[Q[0], Q[1], Q[2]], [Q[1], Q[3], Q[2]]])
            lo, hi = T.min((0, 1)) - 0.01, T.max((0, 1)) + 0.01
            near = S[(s_hi >= lo).all(1) & (s_lo <= hi).all(1)]
            return any(len(near) and bool((mm.triangle_cuts(np.repeat(t[None], len(near), 0), near) > mm.CROWD_CUT_MIN).any()) for t in T)

        tries = sorted(((b - a) * h - dy * 0.4, a, b, h, dy) for dy in (0.0, 0.3, 0.55) for h in (1.0, 0.72) for a in (0.0, 0.12, 0.25, 0.4, 0.55, 0.7) for b in (1.0, 0.88, 0.75, 0.6, 0.45, 0.3) if b - a > 0.25)[::-1]
        for name in sorted(self.meshes):
            mesh = self.meshes[name]
            for st in mesh.groups.get("crowd", ()):
                ix = sorted(set(st))
                if len(ix) != 4:
                    continue
                Q, U = np.array([mesh.P[i] for i in ix], float), np.array([mesh.UV[i] for i in ix], float)
                if not cut(Q):
                    continue
                for _w, a, b, h, dy in tries:
                    if a == 0.0 and b == 1.0 and h == 1.0 and dy == 0.0:
                        continue
                    R, V = [], []
                    for src, out in ((Q, R), (U, V)):
                        lo0, lo1 = src[0] + (src[1] - src[0]) * a, src[0] + (src[1] - src[0]) * b
                        hi0, hi1 = src[2] + (src[3] - src[2]) * a, src[2] + (src[3] - src[2]) * b
                        out += [lo0, lo1, lo0 + (hi0 - lo0) * h, lo1 + (hi1 - lo1) * h]
                    R = [r + (0.0, dy, 0.0) for r in R]
                    if math.dist(R[0], R[1]) >= 0.9 and not cut(np.array(R)):
                        for i, p_, w in zip(ix, R, V):
                            mesh.P[i], mesh.UV[i] = tuple(float(v) for v in p_), tuple(float(v) for v in w)
                        break

    # -- small helpers -------------------------------------------------------------------------------------------------
    @staticmethod
    def _out(ring, d):
        """The plan polyline moved ``d`` metres outward."""
        return [(p[0] + n[0] * d, p[1] + n[1] * d) for p, n in zip(ring, _normals(ring))]

    @staticmethod
    def _on(ring, z, along=1):
        """The point of a side ring at z."""
        P = sorted(ring, key=lambda p: p[1])
        return float(np.interp(z, [p[1] for p in P], [p[0] for p in P])), z

    def _strip(self, m, mat, ring, y0, y1, u_per_m=0.1, v=(1.0, 0.0), facing=toward_field, u0=0.0, whole=False):
        """A vertical band along a plan polyline; ``y0``, ``y1`` numbers or one per point."""
        n = len(ring)
        y0 = [y0] * n if not hasattr(y0, "__len__") else y0
        y1 = [y1] * n if not hasattr(y1, "__len__") else y1
        s = [0.0]
        for a, b in zip(ring[:-1], ring[1:]):
            s.append(s[-1] + math.dist(a, b))
        if whole:
            u_per_m = max(1, round(s[-1] * u_per_m)) / s[-1]
        # u runs left to right for a viewer on the field
        a, b = np.array(ring[0]), np.array(ring[-1])
        mid = np.array(ring[n // 2])
        t = b - a
        flip = (t[0] * -mid[1] + t[1] * mid[0]) < 0
        if facing is not toward_field:
            flip = not flip
        U = [u0 + (s[-1] - x if flip else x) * u_per_m for x in s]
        m.grid(mat, [[(x, c, z) for (x, z), c in zip(ring, y0)], [(x, c, z) for (x, z), c in zip(ring, y1)]],
               [[(q, v[0]) for q in U], [(q, v[1]) for q in U]], facing=facing)

    def _floor(self, m, mat, ring0, ring1, y0, y1=None, facing=up, scale=8.0):
        y1 = y0 if y1 is None else y1
        s = [0.0]
        for a, b in zip(ring0[:-1], ring0[1:]):
            s.append(s[-1] + math.dist(a, b))
        w = math.dist(ring0[0], ring1[0])
        m.grid(mat, [[(x, y0, z) for x, z in ring0], [(x, y1, z) for x, z in ring1]],
               [[(q / scale, 0.0) for q in s], [(q / scale, max(0.3, w / scale)) for q in s]], facing=facing)

    def _panel(self, m, mat, pts, y0=0.0, both=True):
        """A free-standing wall: ``pts`` (x, z, bottom y, top y) along its foot, seen from both sides."""
        s = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            s.append(s[-1] + math.dist(a[:2], b[:2]))
        bot, top = [(x, a, z) for x, z, a, _b in pts], [(x, b, z) for x, z, _a, b in pts]
        t = np.array([pts[-1][0] - pts[0][0], 0.0, pts[-1][1] - pts[0][1]])
        n = np.array([t[2], 0.0, -t[0]])
        uv = [[(q / 8.0, -p[1] / 8.0) for q, p in zip(s, row)] for row in (bot, top)]
        for sg in ((1.0, -1.0) if both else (1.0,)):
            m.grid(mat, [bot, top], uv, facing=lambda p_, v=n * sg: v)

    def _face(self, m, mat, c, right, up_, w, h, uv=(0.0, 0.0, 1.0, 1.0), normal=None):
        """A picture ``w`` by ``h`` with its bottom centre at ``c``; ``uv`` = (left, top, right, bottom)."""
        c, r, v = np.asarray(c, float), np.asarray(right, float) * (w / 2.0), np.asarray(up_, float) * h
        nrm = np.cross(np.asarray(right, float), np.asarray(up_, float)) if normal is None else normal
        m.quad(mat, c - r, c + r, c + r + v, c - r + v, (uv[0], uv[3]), (uv[2], uv[3]), (uv[2], uv[1]), (uv[0], uv[1]),
               facing=lambda p_, n=nrm: n)

    # -- the lower bowl --------------------------------------------------------------------------------------------------
    def _lower(self):
        """The 100 level: 12 aisles a sideline, the stepped walkway across the north corners, the raised seats over the
        west field club, the corner balconies over the south tunnels, the south end's six aisles."""
        for sg, side in ((1.0, "w"), (-1.0, "e")):
            m = self.mesh(f"hm_bowl_low_{side}")
            roof = PARAMS["west" if side == "w" else "east"]["ribbon"][0]            # the ribbon's soffit over the last rows
            ring = [(sg * x, z) for x, z in WALL_SIDE]
            foot = lambda z, y=2.6, d=0.9: (self._on(ring, z)[0] + sg * d, y, z)  # noqa: E731,B023
            top = lambda x, z: (sg * x, LOW_TOP, z)  # noqa: E731,B023
            A = {z: (x, zt) for z, x, zt in LOW_SIDE}
            corner = (sg * 40.2, 5.95, -74.3)
            south = [Line((sg * 32.5, 2.6, -62.3), corner, (sg * 50.6, LOW_TOP, -88.6), aisle=False)] + \
                    [Line(foot(z), top(*A[z])) for z in (-61.5, -53.3, -43.2, -32.6, -20.0)]
            if side == "w":
                cut = lambda z, y: Line((sg * 43.4, y, z), top(67.3, z * 1.12), aisle=False)  # noqa: E731,B023
                self._deck("low_w_south", m.name, south + [Line(foot(-16.2), top(67.3, -18.1), aisle=False)], 0.35, ceiling=roof)
                self._deck("low_w_club", m.name, [cut(-16.2, 4.3), Line((43.6, 4.3, -7.0), top(67.5, -8.0)), Line((43.6, 4.3, 6.0), top(67.5, 5.6)),
                                                  Line((43.6, 4.3, 6.7), top(67.5, 6.4), aisle=False)], 0.35, ceiling=roof,
                           holes=((0, 0.80, 1.0, 4.0, 6.4), (1, 0.0, 0.10, 4.0, 6.4), (1, 0.88, 1.0, 4.0, 6.4)))
                mid = [Line(foot(6.7), top(67.5, 6.4), aisle=False), Line(foot(19.5), top(66.8, 20.5)),
                       Line((sg * 42.6, 3.2, 24.7), top(66.2, 25.6), aisle=False)]
                self._deck("low_w_mid", m.name, mid, 0.35, ceiling=roof)
                self.counts["low_w"] = 12
                for z, z_, xb in ((-16.2, -18.1, 67.3), (6.55, 6.4, 67.5)):
                    x0 = foot(z)[0]
                    self._panel(m, "hm_pale", [(x0 + 1.0, z, 3.0, 3.8), (43.5, z, 3.0, 5.4), (xb, z_, LOW_TOP - 0.6, LOW_TOP + 0.1)])
            else:
                self._deck("low_e_south", m.name, south + [Line(foot(z), top(*A[z])) for z in (-7.0, 6.0, 19.5)] +
                           [Line((sg * 42.6, 3.2, 24.7), top(66.2, 25.6), aisle=False)], 0.35, ceiling=roof)
            # under and over the walkway
            walk_f = [(sg * 42.9, 3.2, 25.2)] + [(sg * a[0], a[1], a[2]) for _z, a, _b, _t in LOW_NORTH] + [(sg * 48.6, 6.3, 70.0)]
            walk_b = [(sg * 44.6, 3.9, 24.6)] + [(sg * b[0], b[1], b[2]) for _z, _a, b, _t in LOW_NORTH] + [(sg * 51.0, 7.2, 70.6)]
            self._deck(f"low_{side}_front", m.name, [Line(foot(25.4), (sg * 43.2, 3.21, 25.8), aisle=False)] +
                       [Line(foot(z), walk_f[i + 1]) for i, (z, *_r) in enumerate(LOW_NORTH)], 0.35, fade=(0.8, 1.0), band=1)
            # the last section before the tunnel: its front corner is cut away for the camera and wheelchair bay
            last = Line(foot(LOW_NORTH[-1][0]), walk_f[len(LOW_NORTH)])
            end = Line((sg * 31.9, 2.6, 62.4), (sg * 41.0, 4.6, 66.2), (sg * 47.4, 6.2, 68.6), aisle=False)
            cy = 3.95
            mix = lambda y, f: tuple(float(v) for v in last.at(y) * (1 - f) + end.at(y) * f)  # noqa: E731,B023
            f_ = 0.42
            split = Line(mix(2.6, f_), mix(cy, f_), mix(4.6, f_), mix(min(last.P[-1, 1], 6.2), f_), aisle=False)
            self._deck(f"low_{side}_bay_a", m.name, [last, split], 0.35, fade=(0.8, 1.0), band=1)
            self._deck(f"low_{side}_bay_b", m.name, [Line(mix(cy, f_), mix(4.6, f_), mix(min(last.P[-1, 1], 6.2), f_), aisle=False),
                                                     Line(tuple(end.at(cy)), (sg * 41.0, 4.6, 66.2), (sg * 47.4, 6.2, 68.6), aisle=False)], 0.35, fade=(0.8, 1.0), band=1)
            self.counts[f"low_{side}_front"] += 1
            for k in ("a", "b"):
                del self.counts[f"low_{side}_bay_{k}"]
            p0, p1, p2, p3 = mix(2.6, f_), mix(cy, f_), tuple(float(v) for v in end.at(cy)), tuple(float(v) for v in end.at(2.6))
            m.quad("hm_concrete", (p0[0], 1.5, p0[2]), (p1[0], 1.5, p1[2]), (p2[0], 1.5, p2[2]), (p3[0], 1.5, p3[2]), (0, 0), (0.6, 0), (0.6, 0.6), (0, 0.6), facing=up)
            for a_, b_ in ((p0, p1), (p1, p2)):
                self._panel(m, "hm_portal", [(a_[0], a_[2], 1.5, a_[1] - 0.1), (b_[0], b_[2], 1.5, b_[1] - 0.1)])
                self._panel(m, "hm_pale", [(a_[0], a_[2], a_[1] - 0.1, a_[1] + 0.95), (b_[0], b_[2], b_[1] - 0.1, b_[1] + 0.95)])
            self._deck(f"low_{side}_back", m.name, [Line(walk_b[0], top(66.2, 25.6), aisle=False)] +
                       [Line(walk_b[i + 1], top(*t)) for i, (_z, _a, _b, t) in enumerate(LOW_NORTH)] +
                       [Line((sg * 51.0, 7.2, 67.0), top(56.7, 68.1)), Line(walk_b[-1], top(55.8, 71.8), aisle=False)], 0.35, ceiling=roof, fade=(0.05, 0.35))
            # the walkway: its floor and its two parapets
            m.grid("hm_concrete", [[(x, y + 0.1, z) for x, y, z in walk_f], [(x, y + 0.1, z) for x, y, z in walk_b]],
                   [[(z / 8, 0.0) for _x, _y, z in walk_f], [(z / 8, 0.25) for _x, _y, z in walk_b]], facing=up)
            # the parapets stand on the walkway's own edges, clear of the rows
            for path, other in ((walk_f, walk_b), (walk_b, walk_f)):
                self._panel(m, "hm_pale", [(x + (ox - x) * 0.2, z + (oz - z) * 0.2, y - 0.4, y + 1.0) for (x, y, z), (ox, _oy, oz) in zip(path, other)])
            # the corner balcony over the south tunnel
            self._deck(f"low_{side}_corner", m.name, [Line(corner, (sg * 50.6, LOW_TOP, -88.6)), Line((sg * 35.6, 5.95, -76.8), (sg * 40.8, LOW_TOP, -95.4), aisle=False)],
                       0.35, ceiling=roof, fade=(0.3, 0.6))
            # the open concourse behind the last row, under the ribbon
            back = self._out([(sg * x, z) for x, z in RIBBON_SIDE], 6.2)
            y = PARAMS["west" if side == "w" else "east"]["ribbon"][0]
            self._strip(m, "LIGHT_hm_concourse", back, LOW_TOP - 0.4, y + 0.6, 1 / 8.0, whole=True)
            self._floor(m, "hm_soffit", [(sg * x, z) for x, z in RIBBON_SIDE], back, y, facing=down)
            self._floor(m, "hm_concrete", self._out([(sg * x, z) for x, z in RIBBON_SIDE], 3.2), back, LOW_TOP - 0.05)
        m = self.mesh("hm_bowl_low_s")
        lines = [Line((XS, 2.6, -66.4), (35.6, 5.95, -76.8), (40.8, LOW_TOP, -95.4), aisle=False), Line((25.6, 5.2, -69.6), (33.4, LOW_TOP, -95.6)),
                 Line((18.0, 5.2, -69.6), (18.5, LOW_TOP, -97.6)), Line((17.4, 2.6, -66.4), (18.4, LOW_TOP, -97.7), aisle=False),
                 Line((6.6, 2.6, -66.4), (6.6, LOW_TOP, -98.6)), Line((-6.4, 2.6, -66.4), (-6.8, LOW_TOP, -98.6)),
                 Line((-17.4, 2.6, -66.4), (-18.4, LOW_TOP, -97.8), aisle=False), Line((-18.0, 5.2, -69.6), (-18.5, LOW_TOP, -97.7)),
                 Line((-25.6, 5.2, -69.6), (-33.4, LOW_TOP, -96.0)), Line((-XS, 2.6, -66.4), (-35.6, 5.95, -76.8), (-40.8, LOW_TOP, -95.4), aisle=False)]
        self._deck("low_s", m.name, lines[1:-1], 0.35, ceiling=12.8)
        self._deck("low_s_w", m.name, [Line((26.9, 5.2, -69.8), (35.6, 5.95, -76.8), (40.8, LOW_TOP, -95.4), aisle=False), lines[1]], 0.35, ceiling=12.8)
        self._deck("low_s_e", m.name, [lines[-2], Line((-26.9, 5.2, -69.8), (-35.6, 5.95, -76.8), (-40.8, LOW_TOP, -95.4), aisle=False)], 0.35, ceiling=12.8)
        ring = [(-46.0, -97.5), (-33.0, -100.8), (-17.0, -102.4), (0.0, -102.8), (17.0, -102.4), (33.0, -100.8), (46.0, -94.0)]
        front = [(-44.6, -92.0), (-33.3, -94.0), (-17.0, -96.0), (0.0, -96.6), (17.0, -95.4), (33.7, -92.0), (42.4, -84.0)]
        self._strip(m, "LIGHT_hm_concourse", ring, LOW_TOP - 0.4, 13.6, 1 / 8.0, whole=True)
        self._floor(m, "hm_soffit", front, ring, 12.8, facing=down)
        self._floor(m, "hm_concrete", self._out(front, 1.6), ring, LOW_TOP - 0.05)

    # -- the decks over the sidelines ------------------------------------------------------------------------------------
    def _side_decks(self):
        """West: the ribbon and loge suites, the second loge row, the 300 level with the recessed club between its two concrete
        stair blocks. East: the ribbon loge, the second loge, the drink-rail concourse under the 400 level."""
        for sg, side in ((1.0, "w"), (-1.0, "e")):
            m = self.mesh(f"hm_bowl_mid_{side}")
            q = self.p["west" if side == "w" else "east"]
            ring = [(sg * x, z) for x, z in RIBBON_SIDE]
            long_ = SLAB_SW + ring[2:] if side == "w" else [(sg * 33.5, -96.8), (sg * 39.0, -92.0)] + ring[1:]
            pick = lambda R, d, y: [(x, y, z) for x, z in self._out(R, d)]  # noqa: E731
            self._strip(m, "LIGHT_hm_ribbon", ring, *q["ribbon"], u_per_m=1 / 49.6, whole=True)
            self._strip(m, "hm_pale", ring, q["ribbon"][1], q["ribbon"][1] + 0.35, 1 / 8.0)
            rows, tread, rise = (3, 0.95, 0.30) if side == "w" else (5, 0.95, 0.34)
            levels = [("loge0", ring, q["ribbon"][1], q["loge"][0], rows, tread, rise)]
            levels.append(("loge1", long_ if side == "e" else ring, q["loge"][1], q["mid"][0], rows if side == "w" else 7, tread, rise if side == "w" else 0.40))
            for name, R, y, ceil, n_, tr, ri in levels:
                P = self._refine(R, 7.0 if side == "w" else 11.5)
                f, b = pick(P, 0.7, y + 0.15), pick(P, 0.7 + n_ * tr, y + 0.15 + n_ * ri)
                self._deck(f"{name}_{side}", m.name, [Line(a_, b_) for a_, b_ in zip(f, b)], ri, ceiling=ceil - 0.45, fade=(0.99, 1.0))
                wall = self._out(P, 0.7 + n_ * tr + 1.4)
                self._strip(m, "LIGHT_hm_glass", wall, y + n_ * ri - 0.2, ceil + 0.02, 1 / 12.0, whole=True)
                self._floor(m, "hm_soffit", P, wall, ceil, facing=down)
                self._floor(m, "hm_soffit", R, self._out(R, 1.4), y + 0.02)      # in the shade of the deck above: only the rail itself reads pale
            self._strip(m, "hm_pale", levels[1][1], *q["loge"], u_per_m=1 / 8.0)
            slab = long_
            self._strip(m, "hm_pale", slab, *q["mid"], u_per_m=1 / 8.0)
            up_front = [((x, z)) for (x, z), _b in UPPER if x * sg > 30.0 and -97.0 < z < 73.0]
            up_front.sort(key=lambda p: p[1])
            if side == "e":
                # the drink-rail concourse: a floor with one row of standing fans, a dark back with its lights
                wall = self._out(up_front, 3.6)
                self._floor(m, "hm_soffit", slab, self._out(slab, 9.0), q["mid"][1])
                P = self._refine(slab, 12.0)
                self._deck("rail_e", m.name, [Line(a_, b_) for a_, b_ in zip(pick(P, 0.8, 25.7), pick(P, 2.4, 26.3))], 0.3, ceiling=29.0, fade=(0.0, 0.0))
                self._strip(m, "LIGHT_hm_concourse", wall, 25.4, 29.3, 1 / 8.0, whole=True)
            else:
                self._west_300(m, q)
                self._floor(m, "hm_soffit", slab, self._out(slab, 1.4), q["mid"][1])
                self._strip(m, "hm_pale", self._out(slab, 0.62), q["mid"][1] - 0.02, q["mid"][1] + 0.32, 1 / 8.0)
            # the stairs up to the 400 level's aisles, in pairs under its front edge
            for a_, e in self._stairs(sg):
                m.quad("hm_pale", a_ + [0, 29.0, 0], e + [0, 26.0, 0], e + [0, 27.2, 0], a_ + [0, 30.4, 0], (0, 0.4), (0.7, 0.4), (0.7, 0.0), (0, 0.0),
                       facing=toward_field)

    @staticmethod
    def _stairs(sg):
        """The stairs under the 400 level's front edge: (head, foot) of every one on a sideline, pairs coming down towards each other."""
        R = sorted((f for f, _b in UPPER if f[0] * sg > 29.0 and -100.5 < f[1] < 60.0), key=lambda p: p[1])
        out = []
        for i, (x, z) in enumerate(R):
            other = R[i + 1] if i % 2 == 0 and i + 1 < len(R) else R[i - 1]
            d = np.array([other[0] - x, 0.0, other[1] - z]); d /= math.np_norm(d)
            a = np.array([x - sg * (0.7 if sg > 0 else 0.35), 0.0, z])
            out.append((a, a + d * 5.2))
        return out

    @staticmethod
    def _refine(P, step):
        """The polyline cut into even pieces of about ``step`` metres (its own corners not kept)."""
        P = np.asarray(P, float)
        s = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(P[:-1], P[1:])])])
        n = max(1, int(round(s[-1] / step)))
        t = np.linspace(0.0, s[-1], n + 1)
        return [(float(x), float(z)) for x, z in zip(np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1]))]

    #: the west 300 level's aisles (front z, back z): south group, north group; the club between z -41.5 and 39.5
    W300_S = [(-68.8, -71.6), (-57.7, -59.5), (-46.5, -48.1), (-41.5, -38.6)]
    W300_N = [(39.5, 36.4), (45.6, 47.0), (57.2, 60.5), (67.1, 71.5)]

    def _west_300(self, m, q):
        y0, y1 = q["mid"][1] + 0.3, 28.0
        ring = SLAB_SW + RIBBON_SIDE[2:]
        front = lambda z: self._on(ring, z)  # noqa: E731
        bz = [(34.6, -97.0), (41.8, -92.6), (51.4, -87.6), (62.5, -78.6), (68.8, -68.0), (71.9, -55.0), (73.3, -44.0), (74.4, -30.0), (75.8, -12.0), (76.0, 0.0), (75.2, 12.0),
              (74.2, 24.0), (72.8, 36.0), (70.8, 47.0), (68.0, 60.0), (64.6, 70.6), (62.4, 76.0), (60.0, 81.0)]
        lines = lambda pairs: [Line((front(a)[0] + 0.6, y0, a), (self._on(bz, b)[0], y1, b), aisle=k not in (0, len(pairs) - 1))  # noqa: E731
                               for k, (a, b) in enumerate(pairs)]
        S_, N_ = lines(self.W300_S), lines(self.W300_N)
        S_[0].aisle = True
        S_ = [Line((32.6, y0, -88.6), (34.6, y1, -97.0), aisle=False), Line((38.3, y0, -86.6), (41.8, y1, -92.6)), Line((45.4, y0, -80.6), (51.4, y1, -87.6))] + S_
        N_[-1].aisle = True                                      # the last section runs on behind the north end's wall
        end = Line((front(72.4)[0] + 0.6, y0, 72.4), (57.9, 24.2, 77.4), (54.6, y1, 84.0), aisle=False)
        # a line halfway, so the rows follow the bend instead of cutting through the seats
        N_.append(Line(*(tuple(float(v) for v in (N_[-1].at(y) + end.at(y)) / 2) for y in (y0, 24.2, y1)), aisle=False))
        N_.append(end)
        for name, L in (("w300_south", S_), ("w300_north", N_)):
            holes = []
            for i, (l0, l1) in enumerate(zip(L[:-1], L[1:])):
                za, zb = l0.at(27.4)[2], l1.at(27.4)[2]
                for a, e in self._stairs(1.0):
                    u, v = sorted(((a[2] - za) / (zb - za), (e[2] - za) / (zb - za)))
                    if v > 0.0 and u < 1.0:
                        holes.append((i, max(0.0, u - 0.04), min(1.0, v + 0.04), 27.0, 40.0))
            self._deck(name, m.name, L, 0.42, ceiling=29.0, fade=(0.3, 0.6), holes=tuple(holes))
        # the club: seven short sections of red seats in a recess under a pale concrete roof edge
        zs = [-28.8, -24.6, -15.9, -6.9, 3.9, 12.8, 23.4, 27.6]
        self._deck("w300_club", m.name, [Line((front(z)[0] + 0.6, y0, z), (front(z)[0] + 5.4, y0 + 1.9, z), aisle=0 < k < 7) for k, z in enumerate(zs)],
                   0.38, ceiling=25.6, fade=(0.6, 0.99))
        rz = [-30.4, -20.0, -10.0, 0.0, 10.0, 20.0, 29.4]
        club = [(front(z)[0] + 2.6, z) for z in rz]
        back = [(front(z)[0] + 7.4, z) for z in rz]
        self._strip(m, "LIGHT_hm_glass", back, y0 + 1.5, 25.7, 1 / 12.0, whole=True)
        self._floor(m, "hm_soffit", club, back, 25.6, facing=down)
        self._strip(m, "hm_pale", club, 26.1, 26.7, 1 / 8.0)
        self._floor(m, "hm_concrete", club, [(self._on(bz, z)[0], z) for z in rz], 26.7)
        P = self._refine(club, 9.0)
        self._deck("w300_terrace", m.name, [Line((x + 0.9, 26.8, z), (x + 2.6, 27.4, z)) for x, z in P], 0.3, ceiling=29.0, fade=(0.0, 0.0))
        # the club's score strip (the day photo: 21 to 17, first and ten)
        # the two concrete stair blocks
        for z0, z1, zs_ in ((-41.5, -29.6, -36.0), (39.5, 28.6, 34.5)):
            x0, x1 = front(z0)[0] + 0.6, front(z1)[0] + 0.6
            m.quad("hm_shade", (x0, y0 - 0.1, z0), (x1, y0 - 0.1, z1), (x1 + 8.4, y0 - 0.1, z1), (x0 + 8.4, y0 - 0.1, z0), (0, 0), (1.4, 0), (1.4, 0.8), (0, 0.8), facing=up)
            self._panel(m, "hm_pale", [(x0 + 7.4, z0 - (1.0 if z0 < 0 else -1.0), y0 - 0.2, 27.5), (x1 + 7.6, z1, y0 - 0.2, 27.5)])
            z_ = z0 - (1.0 if z0 < 0 else -1.0)
            zt = sorted((z_, z1))
            self._floor(m, "hm_concrete", [(self._on(ring, z)[0] + 8.0, z) for z in zt], [(self._on(bz, z)[0] + 3.0, z) for z in zt], 26.75)
            self._deck(f"w300_over_{'s' if z0 < 0 else 'n'}", m.name, [Line((self._on(ring, z)[0] + 8.7, 26.8, z), (self._on(ring, z)[0] + 10.7, 27.6, z), aisle=False) for z in zt], 0.4,
                       ceiling=29.0, seats=False, band=1)
            ze = sorted((zs_, z1))
            self._deck(f"w300_stand_{'s' if z0 < 0 else 'n'}", m.name, [Line((self._on(ring, z)[0] + 4.4, y0, z), (self._on(ring, z)[0] + 5.2, y0 + 0.2, z), aisle=False) for z in ze], 0.2, seats=False)
            self._deck(f"w300_ledge_{'s' if z0 < 0 else 'n'}", m.name, [Line((self._on(ring, z)[0] + 6.9, 26.75, z), (self._on(ring, z)[0] + 7.6, 26.95, z), aisle=False) for z in ze], 0.2,
                       ceiling=29.0, seats=False)
            fr = sorted((z0 * 0.985, zs_ * 0.99))
            self._deck(f"w300_block_{'s' if z0 < 0 else 'n'}", m.name, [Line((front(z)[0] + 0.9, y0, z), (front(z)[0] + 1.9, y0 + 0.4, z), aisle=False) for z in fr], 0.4, seats=False)
            self._panel(m, "hm_pale", [(x0 + 6.0, zs_, y0 - 0.2, 26.7), (x1 + 6.2, z1, y0 - 0.2, 26.7)])
            self._panel(m, "hm_pale", [(x0, z0, y0 - 0.2, y0 + 0.9), (self._on(bz, -38.6 if z0 < 0 else 36.4)[0], -38.6 if z0 < 0 else 36.4, y1 - 0.4, y1 + 0.8)])
            self._panel(m, "hm_pale", [(x1 + 2.0, z1, y0 - 0.2, 26.7), (x1 + 8.0, z1, y0 - 0.2, 26.7)])
            m.quad("hm_concrete", (x0 + 6.0, 26.7, zs_), (x1 + 6.2, 26.7, z1), (x1 + 8.0, 26.7, z1), (x0 + 8.0, 26.7, zs_), (0, 0), (1, 0), (1, 0.8), (0, 0.8), facing=up)
        # the 300 level's ends: pale parapets down to the slab
        self._panel(m, "hm_pale", [(32.1, -88.4, q["mid"][0], y0 + 1.0), (34.2, -97.3, y1 - 5.0, y1 + 1.0)])
        # the score strips: on the club's roof edge here, over the drink rail opposite, at the north east and the two south corners
        s = self.mesh("hm_boards")
        for pts, y in (([(front(z)[0] + 2.45, z) for z in (-7.5, 4.5)], (25.6, 26.8)), ([(-front(z)[0] + 0.12, z) for z in (-6.5, 6.0)], (24.2, 25.5)),
                       ([(-22.9, 97.2), (-31.0, 93.9)], (29.0, 30.2)), ([(31.8, -88.4), (37.5, -86.4), (41.6, -83.7)], (20.9, 22.2)), ([(-51.0, -86.0), (-44.0, -91.6)], (20.9, 22.2))):
            self._strip(s, "LIGHT_hm_strip", pts, *y, u_per_m=0.5 / sum(math.dist(a, b) for a, b in zip(pts[:-1], pts[1:])), v=(0.5, 0.0))
        # the open concourse behind the last row, under the 400 level
        wall = self._out(bz, 3.0)
        self._strip(m, "LIGHT_hm_concourse", wall, y1 - 1.4, 29.4, 1 / 8.0, whole=True)
        self._floor(m, "hm_concrete", bz, wall, y1 - 0.05)

    # -- the north end ---------------------------------------------------------------------------------------------------
    def _north(self):
        """The 300 block over the ribbon (ten aisles, four of them with stair openings), the corner blocks over the tunnels with
        the Highmark strip, the upper 100 level round the covered bar, the stepped seats behind the red GO BILLS wall."""
        m = self.mesh("hm_bowl_north")
        rb = self.p["north"]["ribbon"]
        half = [(5.7, 83.8, 5.7, 97.1), (17.1, 83.4, 16.6, 96.6), (26.2, 82.3, 27.0, 95.4), (32.6, 80.1, 37.6, 93.5), (39.2, 76.6, 47.7, 88.1)]
        end = lambda sg: Line((sg * 44.6, rb[1] + 0.1, 70.6), (sg * 57.0, 20.9, 76.2), (sg * 52.4, 27.9, 84.0), aisle=False)  # noqa: E731
        L = [end(1.0)] + [Line((a, rb[1] + 0.1, b + 0.5), (c, 27.9, d)) for a, b, c, d in reversed(half)] + \
            [Line((-a, rb[1] + 0.1, b + 0.5), (-c, 27.9, d)) for a, b, c, d in half] + [end(-1.0)]
        # the stair openings of the four middle aisles, a third of the way up
        holes = []
        for i in (4, 5, 6, 7):
            holes += [(i - 1, 0.84, 1.0, 19.4, 23.8), (i, 0.0, 0.16, 19.4, 23.8)]
        self._deck("n300", m.name, L, 0.46, holes=tuple(holes), ceiling=29.0, fade=(0.22, 0.45))
        for i in (4, 5, 6, 7):
            self._opening(m, L[i], 19.8, 22.6, 2.2)
        front = [(l.P[0, 0], l.P[0, 2] - 0.5) for l in L]
        led = [(43.5, 75.0)] + front[1:-1] + [(-43.5, 75.0)]
        self._strip(m, "LIGHT_hm_ribbon", led, *rb, u_per_m=1 / 49.6, whole=True)
        for sg in (1.0, -1.0):
            # the wing: a pale parapet from the ribbon's end round the bend and up to the back row
            e = end(sg)
            pts = [(sg * 43.6, 74.8, 12.4, 16.6), (sg * 44.8, 70.2, 12.4, 16.7), (sg * 57.6, 76.0, 18.6, 22.2), (sg * 52.8, 84.2, 26.0, 29.2)]
            self._panel(m, "hm_pale", pts[:2])
            self._panel(m, "hm_pale", pts[1:3])
            self._panel(m, "hm_pale", pts[2:])
            # its underside back to the corner
            m.grid("hm_soffit", [[(sg * 43.6, 12.5, 74.8), (sg * 44.8, 12.5, 70.2), (sg * 57.6, 18.7, 76.0)], [(sg * 46.0, 12.5, 90.0), (sg * 52.0, 13.5, 86.0), (sg * 60.0, 19.5, 82.0)]],
                   [[(0, 0), (0.5, 0), (2, 0)], [(0, 2), (0.5, 2), (2, 2)]], facing=down)
        back = [(l.P[-1, 0], l.P[-1, 2]) for l in L]
        self._floor(m, "hm_concrete", back, self._out(back, 6.0), 27.95)
        P = self._refine(self._out(back, 1.2), 11.0)
        self._deck("n300_rail", m.name, [Line((x, 28.0, z), (x * 1.01, 28.5, z + 1.4)) for x, z in P], 0.25, ceiling=30.0, seats=False)
        self._strip(m, "LIGHT_hm_concourse", self._out(back, 6.0), 27.9, 30.4, 1 / 8.0, whole=True)
        # the concourse under the block
        cb = [(56.0, 84.0), (44.0, 90.5), (30.0, 93.0), (0.0, 94.0), (-30.0, 93.0), (-44.0, 90.5), (-56.0, 84.0)]
        self._strip(m, "LIGHT_hm_concourse", cb, LOW_TOP - 0.8, 13.4, 1 / 8.0, whole=True)
        self._floor(m, "hm_soffit", led[::2] + ([led[-1]] if len(led) % 2 == 0 else []), self._match(cb, len(led[::2]) + (1 if len(led) % 2 == 0 else 0)), 12.75, facing=down)
        top = lambda x, z: (x, LOW_TOP, z)  # noqa: E731
        for sg in (1.0, -1.0):
            # the corner block: seats from the Highmark strip up to the concourse, its parapet to the ramp
            X = lambda *t: tuple((sg * p[0],) + tuple(p[1:]) for p in t)  # noqa: E731,B023
            Ls = [Line(*X((21.2, 4.8, 63.8), (23.6, LOW_TOP, 82.0)), aisle=False), Line(*X((25.6, 4.8, 63.8), (33.9, LOW_TOP, 82.0)), aisle=True),
                  Line(*X((30.8, 4.8, 63.8), (33.2, 7.2, 69.8), (43.6, LOW_TOP, 79.4)), aisle=False)]
            wing = [Ls[-1], Line(*X((33.2, 7.2, 69.8), (47.0, 9.2, 74.0), (49.0, LOW_TOP, 78.0)), aisle=False)]
            self._deck(f"n_corner_{'w' if sg > 0 else 'e'}", m.name, Ls, 0.36, ceiling=12.7, fade=(0.8, 1.0), holes=((1, 0.42, 1.0, 7.0, 9.4),))
            self._deck(f"n_wing_{'w' if sg > 0 else 'e'}", m.name, wing, 0.36, ceiling=12.7, fade=(0.6, 1.0))
            box = np.array([sg * 33.0, 0.0, 70.4])
            self._door(m, box, np.array([-sg * 0.35, 0.0, -0.94]), 2.6, 7.2, 9.6)
            edge = [(sg * 20.6, 62.9, 3.9, 5.9), (sg * 31.4, 63.0, 2.5, 5.6)]
            self._panel(m, "hm_pale", [(a, b, y1 - 1.0, y1) for a, b, _y0, y1 in edge])
            m.quad("LIGHT_hm_highmark", (31.4 * sg if sg > 0 else 20.6 * sg, 2.5 if sg > 0 else 3.7, 62.9), (20.6 * sg if sg > 0 else 31.4 * sg, 3.7 if sg > 0 else 2.5, 62.9),
                   (20.6 * sg if sg > 0 else 31.4 * sg, 4.9 if sg > 0 else 4.0, 62.9), (31.4 * sg if sg > 0 else 20.6 * sg, 4.0 if sg > 0 else 4.9, 62.9),
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, -1.0]))
            self._panel(m, "hm_pale", [(sg * 31.4, 63.0, 2.5, 5.6), (sg * 33.6, 69.4, 5.2, 8.2), (sg * 47.4, 73.6, 7.2, 10.2), (sg * 62.0, 74.8, 8.6, 11.4)])
            self._panel(m, "hm_pale", [(sg * 20.6, 62.9, 3.6, 5.8), (sg * 23.0, 81.0, 7.0, 12.6)])
            # the ramp behind it to the sideline concourse, and the dark tunnel below
            m.grid("hm_shade", [[(sg * 47.4, 6.3, 69.0), (sg * 51.0, 7.0, 71.4), (sg * 58.0, 9.6, 74.0)], [(sg * 46.2, 6.5, 73.4), (sg * 50.6, 8.0, 75.0), (sg * 61.0, 9.8, 76.6)]],
                   [[(0, 0), (1, 0), (2, 0)], [(0, 1), (1, 1), (2, 1)]], facing=up)
            self._panel(m, "hm_dark", [(sg * 47.4, 69.0, 0.05, 6.3), (sg * 46.2, 73.4, 0.05, 6.5)])   # the ramp's end over the black tunnel
            self._strip(m, "hm_dark", [(sg * 62.0, 70.0), (sg * 58.0, 85.0), (sg * 40.0, 88.0), (sg * 22.0, 86.0)], 0.0, 12.4, 1 / 8.0)
            self._panel(m, "hm_pale", [(sg * 31.0, 62.6, 0.0, 3.4), (sg * 41.0, 66.2, 0.0, 5.6), (sg * 47.4, 68.8, 0.0, 7.2), (sg * 53.6, 71.6, 6.4, 8.4)])
            self._strip(m, "hm_shade", [(sg * 53.0, 72.0), (sg * 60.0, 76.0), (sg * 56.0, 84.0)], LOW_TOP - 2.6, 18.0, 1 / 8.0, whole=True)
        # the upper 100 level: two sections either side of the bar's roof, one over it
        f = lambda x: Line((x, 8.2, 71.6), top(x * 1.04, 83.0))  # noqa: E731
        for sg in (1.0, -1.0):
            Ls = [Line((sg * 21.4, 8.2, 71.6), top(sg * 23.4, 83.0), aisle=False), f(sg * 16.4), Line((sg * 9.4, 8.2, 71.6), (sg * 6.2, 10.1, 76.6), top(sg * 6.2, 83.0))]
            self._deck(f"n_mid_{'w' if sg > 0 else 'e'}", m.name, Ls, 0.40, ceiling=12.7, fade=(0.8, 1.0))
        self._deck("n_mid_c", m.name, [Line((5.9, 10.2, 76.9), top(6.2, 83.0)), Line((-5.9, 10.2, 76.9), top(-6.2, 83.0))], 0.40, ceiling=12.7, fade=(0.3, 1.0))
        rim = [(22.6, 71.2, 6.9, 8.6), (9.4, 71.2, 6.9, 8.6), (6.0, 76.5, 9.3, 10.6), (-6.0, 76.5, 9.3, 10.6), (-9.4, 71.2, 6.9, 8.6), (-22.6, 71.2, 6.9, 8.6)]
        self._panel(m, "hm_pale", rim[:2]); self._panel(m, "hm_pale", rim[1:3]); self._panel(m, "hm_dark", rim[2:4]); self._panel(m, "hm_pale", rim[3:5])
        self._panel(m, "hm_pale", rim[4:])
        face = np.array([0.0, 0.0, -1.0])
        for x0, x1 in ((22.6, 6.0), (-6.0, -22.6)):
            m.quad("hm_soffit", (x0, 6.95, 71.2), (x1, 6.95, 71.2), (x1, 6.95, 79.5), (x0, 6.95, 79.5), (0, 0), (2, 0), (2, 1), (0, 1), facing=down)
            m.quad("LIGHT_hm_concourse", (x0, 3.8, 79.5), (x1, 3.8, 79.5), (x1, 6.95, 79.5), (x0, 6.95, 79.5), (0, 1), (2, 1), (2, 0), (0, 0), facing=lambda p_: face)
        # the covered bar: black roof edge, the screen under it, the red awning, the white counter with its black ramp front
        m.quad("LIGHT_hm_club", (6.0, 3.8, 79.4), (-6.0, 3.8, 79.4), (-6.0, 9.4, 79.4), (6.0, 9.4, 79.4), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        for x in (6.0, -6.0):
            self._panel(m, "hm_dark", [(x, 76.5, 3.8, 9.4), (x, 79.4, 3.8, 9.4)])
        m.quad("hm_dark", (6.0, 9.35, 76.5), (-6.0, 9.35, 76.5), (-6.0, 9.35, 79.4), (6.0, 9.35, 79.4), (0, 0), (1, 0), (1, 1), (0, 1), facing=down)
        self._floor(m, "hm_concrete", [(22.6, 68.6), (-22.6, 68.6)], [(22.6, 79.5), (-22.6, 79.5)], 3.8)
        self._panel(m, "hm_pale", [(7.8, 71.2, 3.8, 5.0), (-7.6, 74.4, 3.8, 6.2)])
        self._panel(m, "hm_pale", [(5.4, 71.6, 3.8, 3.9), (-7.7, 74.1, 3.8, 5.6)])
        # people standing on the terrace either side of the bar's counter
        for sg in (1.0, -1.0):
            self._deck(f"n_terrace_{'w' if sg > 0 else 'e'}", m.name, [Line((sg * x, 3.8, 70.2), (sg * x, 3.9, 70.9), aisle=False) for x in (21.0, 9.0)], 0.1, seats=False)
        self._deck("n_terrace_c", m.name, [Line((x, 3.8, z), (x, 3.9, z + 0.7), aisle=False) for x, z in ((8.0, 70.2), (-9.0, 73.0))], 0.1, seats=False)
        # the stepped field seats
        for i, (x0, x1, y_, z_) in enumerate(((20.4, 16.4, 2.4, 64.9), (15.2, 7.9, 2.4, 64.9), (5.8, -5.8, 2.4, 64.9), (-7.6, -15.2, 2.4, 64.9), (-16.2, -20.4, 2.4, 64.9))):
            n_ = 2 if i in (0, 4) else 4
            self._deck(f"n_field_{i}", m.name, [Line((x0, y_, z_), (x0, y_ + 0.42 * n_, z_ + 0.95 * n_), aisle=False),
                                                Line((x1, y_, z_), (x1, y_ + 0.42 * n_, z_ + 0.95 * n_), aisle=False)], 0.42, fade=(1.0, 1.0))
        m.grid("hm_concrete", [[(20.9, 1.95, 64.1), (-20.9, 1.95, 64.1)], [(20.9, 3.8, 68.7), (-20.9, 3.8, 68.7)]], [[(0, 0), (5, 0)], [(0, 0.6), (5, 0.6)]], facing=up)

    @staticmethod
    def _at_x(P, x):
        """The z of a polyline where it passes ``x``."""
        Q = sorted(P)
        return float(np.interp(x, [p[0] for p in Q], [p[1] for p in Q]))

    @staticmethod
    def _match(P, n):
        P = np.asarray(P, float)
        s = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(P[:-1], P[1:])])])
        t = np.linspace(0.0, s[-1], n)
        return [(float(x), float(z)) for x, z in zip(np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1]))]

    def _opening(self, m, line, ya, yb, w=1.5):
        """A stair opening in a deck at an aisle: the dark door with its pale side walls standing out of the rows."""
        a, b = line.at(ya), line.at(yb)
        out = b - a
        n = np.array([out[0], 0.0, out[2]]); n /= math.np_norm(n)
        self._door(m, np.array([b[0], 0.0, b[2]]) - n * 0.6, -n, w, ya, yb + 0.6, depth=float(math.np_norm(np.array([out[0], 0.0, out[2]]))))

    def _door(self, m, c, face, w, y0, y1, depth=2.4):
        """A dark doorway ``w`` wide facing ``face`` at ``c``, between two pale wing walls ``depth`` long, a pale lintel."""
        c, face = np.asarray(c, float), np.asarray(face, float) / math.np_norm(np.asarray(face, float))
        r = np.cross(face, (0.0, 1.0, 0.0)) * -1.0
        a, b = c - r * w / 2, c + r * w / 2
        up_ = lambda p, y: (p[0], y, p[2])  # noqa: E731
        fc = lambda p_, f=face: f  # noqa: E731
        m.quad("hm_dark", up_(a, y0), up_(b, y0), up_(b, y1 - 0.35), up_(a, y1 - 0.35), (0, 1), (1, 1), (1, 0), (0, 0), facing=fc)
        m.quad("hm_pale", up_(a, y1 - 0.35), up_(b, y1 - 0.35), up_(b, y1 + 0.35), up_(a, y1 + 0.35), (0, 0.2), (0.3, 0.2), (0.3, 0), (0, 0), facing=fc)
        for e in (a, b):
            o = e + face * depth
            self._panel(m, "hm_pale", [(e[0], e[2], y0, y1 + 0.35), (o[0], o[2], y0 - 0.6, y0 + 0.9)])

    # -- the south end ---------------------------------------------------------------------------------------------------
    def _south(self):
        """The ribbon with one loge row over it, dark club glass behind, and the closed corners with the partner panels."""
        m = self.mesh("hm_bowl_south")
        rb = self.p["south"]["ribbon"]
        ring = [(33.7, -92.0), (17.0, -94.3), (0.0, -94.8), (-17.0, -94.7), (-33.3, -93.8)]
        self._strip(m, "LIGHT_hm_ribbon", ring, *rb, u_per_m=1 / 49.6, whole=True)
        P = [ring[0]] + [(x, self._at_x(ring, x)) for x in (29.9, 19.1, 7.2, -4.8, -17.0, -28.8)] + [ring[-1]]
        self._deck("s_loge", m.name, [Line((x, rb[1] + 0.2, z - 0.6), (x, rb[1] + 1.1, z - 3.0), aisle=0 < i < len(P) - 1) for i, (x, z) in enumerate(P)],
                   0.3, ceiling=18.2, fade=(0.0, 0.0))
        self._floor(m, "hm_concrete", P, self._out(P, 1.0), rb[1])
        wall = self._out(P, 4.6)
        self._strip(m, "LIGHT_hm_glass", wall, 15.0, 19.3, 1 / 12.0, whole=True)
        self._floor(m, "hm_soffit", self._out(P, 0.5), wall, 18.4, facing=down)

    # -- the 400 level ---------------------------------------------------------------------------------------------------
    def _upper(self):
        """48 sections in one ring, open only at the north board; the west's upper rows give way to the press level, every other
        side runs up to the open lattice under the canopy."""
        n = len(UPPER)
        L = [Line((x, UPPER_Y, z), b, aisle=0 < i < n - 1) for i, ((x, z), b) in enumerate(UPPER)]
        sx, sy, sz = SOUTH_UP
        end = lambda sg: Line((sg * 25.1, UPPER_Y, -100.6), (sg * 26.4, 39.25, -113.5), aisle=False)  # noqa: E731
        edge = lambda sg: Line((sg * sx, sy, sz), (sg * 26.0, 39.25, -113.5))  # noqa: E731
        south = [edge(1.0)] + [Line((x, sy, sz), (u, 39.2, w)) for x, u, w in SOUTH_UP_AISLES] + [edge(-1.0)]
        se, ne = 26, n - 1                                        # UPPER[26] is the first aisle east of the south block
        parts = [(L[0:7], range(1, 6)), (L[6:13], ()), (L[12:19], ()), (L[18:23] + [end(1.0)], ()), (south, range(1, 5)), ([end(-1.0)] + L[se + 1:32], ()),
                 (L[31:38], ()), (L[37:43], ()), (L[42:], range(1, 6))]
        for k, (part, corner) in enumerate(parts):
            m = self.mesh(f"hm_bowl_up{k}")
            holes = []
            wide = lambda i: 1.35 / math.dist(part[i].at(31.5), part[i + 1].at(31.5))  # noqa: E731,B023
            for i in corner:
                if i:
                    holes.append((i - 1, 1.0 - wide(i - 1), 1.0, 28.0, 33.6 if k != 4 else 31.4))
                if i < len(part) - 1:
                    holes.append((i, 0.0, wide(i), 28.0, 33.6 if k != 4 else 31.4))
            self._deck(f"up{k}", m.name, part, 0.56, holes=tuple(holes), ceiling=39.6 if k in (1, 2) else None)
            low = float(part[len(part) // 2].P[0, 1])
            for i in corner:
                self._opening(m, part[i], low + 0.1, low + 2.3, 2.0)
            front = [(l.P[0, 0], l.P[0, 2]) for l in part]
            edge = self._out(front, -0.35)
            self._strip(m, "hm_pale", edge, low - 1.3, low - 0.1, 1 / 8.0)
            self._strip(m, "hm_rail", edge, low - 0.1, low + 0.9, 1 / 2.0)
            self._floor(m, "hm_soffit", edge, self._out(front, 6.5), low - 1.3, facing=down)
            # the back: a pale wall, then the open lattice up to the canopy
            back = [(l.P[-1, 0], l.P[-1, 2]) for l in part]
            ys = [l.P[-1, 1] for l in part]
            keep = [i for i, p in enumerate(back) if k not in (1, 2) or p[1] > self.p["press"]["north"] - 9.0 or p[1] < self.p["press"]["south"] + 9.0]
            if len(keep) > 1:
                back, ys = [back[i] for i in keep], [ys[i] for i in keep]
                self._strip(m, "hm_pale", back, [y - 0.2 for y in ys], [y + 1.2 for y in ys], 1 / 8.0)
                far = self._out(back, 2.4)
                m.grid("hm_concrete", [[(x, y + 1.2, z) for (x, z), y in zip(back, ys)], [(x, y + 1.2, z) for (x, z), y in zip(far, ys)]],
                       [[(i, 0.0) for i in range(len(back))], [(i, 0.3) for i in range(len(back))]], facing=up)
                self._strip(m, "LIGHT_hm_lattice", far, [y + 1.1 for y in ys], [self.under(x, z) - 0.05 for x, z in far], 1 / 12.0)
        # the dark concourse wall behind every deck: nothing outside shows between them
        m = self.mesh("hm_curtain")
        P = [((f[0] + (b[0] - f[0]) * 0.62), (f[1] + (b[2] - f[1]) * 0.62)) for f, b in UPPER]
        self._strip(m, "hm_dark", P[:n // 2 + 1], 0.0, 29.6, 1 / 8.0)
        self._strip(m, "hm_dark", P[n // 2:], 0.0, 29.6, 1 / 8.0)
        self._strip(m, "hm_dark", [(24.0, 106.0), (-24.0, 106.0)], 0.0, 30.0, 1 / 8.0)
        for i, sg in ((0, 1.0), (n - 1, -1.0)):
            l = L[i]
            self._panel(self.mesh("hm_bowl_up0" if i == 0 else f"hm_bowl_up{len(parts) - 1}"), "hm_pale",
                        [(l.P[0, 0] - sg * 0.3, l.P[0, 2], 29.0, 31.2), (l.P[-1, 0] - sg * 0.3, l.P[-1, 2], 36.4, 40.0)])
        for sg in (1.0, -1.0):                                    # the south block's side walls
            self._panel(self.mesh("hm_bowl_up4"), "hm_pale", [(sg * (sx + 0.2), sz - 0.3, sy - 1.3, sy + 1.2), (sg * (sx + 0.4), -101.0, sy + 0.2, sy + 3.2), (sg * 26.3, -113.5, 38.0, 40.2)])
        # the press level: one long box over the west rows (the Wall of Fame's names, the glass, the dark equipment level)
        q = self.p["press"]
        m = self.mesh("hm_press")
        R = [(x, z) for (x, z), _b in reversed(UPPER[5:20]) if q["south"] - 14.0 < z < 78.0]
        line = sorted(self._out(R, q["setback"]), key=lambda p: p[1])
        zs = [z for _x, z in line]
        ring = [(float(np.interp(z, zs, [x for x, _z in line])), float(z)) for z in np.linspace(q["south"], q["north"], 14)][::-1]
        # the face carries the photographed level: four rows of the texture, south to north, each cut in the names' band, the glass and
        # the dark top (the art tool's ``press``)
        run = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(ring[:-1], ring[1:])])])
        order = 1.0 if ring[0][1] < ring[-1][1] else -1.0
        for k in range(4):
            t0, t1 = run[-1] * k / 4, run[-1] * (k + 1) / 4
            ts = [t0] + [float(t) for t in run if t0 + 0.5 < t < t1 - 0.5] + [t1]
            at = lambda t: (float(np.interp(t if order > 0 else run[-1] - t, run, [p[0] for p in ring])),  # noqa: E731
                            float(np.interp(t if order > 0 else run[-1] - t, run, [p[1] for p in ring])))
            P = [at(t) for t in ts]
            for (y0, y1), (v0, v1) in (((40.15, 41.55), (1.0, 0.62)), ((42.3, 45.6), (0.62, 0.18)), ((45.6, 48.9), (0.18, 0.0))):
                V = [(k + v) / 4 + (0.004 if v == 0.0 else -0.004 if v == 1.0 else 0.0) for v in (v0, v1)]
                m.grid("LIGHT_hm_press", [[(x, y0, z) for x, z in P], [(x, y1, z) for x, z in P]],
                       [[((t - t0) / (t1 - t0), V[0]) for t in ts], [((t - t0) / (t1 - t0), V[1]) for t in ts]], facing=toward_field)
        self._strip(m, "hm_dark", ring, q["y"][0], 40.15, 1 / 8.0)
        self._strip(m, "hm_dark", ring, 41.55, 42.3, 1 / 8.0)
        back = self._out(ring, 9.0)
        self._floor(m, "hm_dark", ring, back, q["y"][0], facing=down)
        self._floor(m, "hm_dark", ring, back, q["y"][1])
        for i in (0, -1):
            self._panel(m, "hm_dark", [(*ring[i], *q["y"]), (*back[i], *q["y"])])
        far = self._out(ring, 9.5)
        self._strip(m, "LIGHT_hm_lattice", far, q["y"][1] - 0.1, [self.under(x, z) - 0.05 for x, z in far], 1 / 12.0)

    # -- the field wall ---------------------------------------------------------------------------------------------------
    #: cells of the hm_wall atlas (u0, v0, u1, v1)
    WALL_CELLS = {"bison": (0.0, 0.0, 0.5, 0.25), "welcome": (0.5, 0.0, 1.0, 0.25), "home": (0.0, 0.25, 0.5, 0.5), "bills": (0.5, 0.25, 1.0, 0.5),
                  "south": (0.0, 0.5, 1.0, 0.75), "plain": (0.02, 0.80, 0.48, 0.98), "doors": (0.52, 0.76, 0.98, 0.99)}

    def _walls(self):
        """The royal field wall with its signs where the building has them, the west field club behind the bench, the corner
        tunnels, the red GO BILLS wall and the small field suites under their screens."""
        m = self.mesh("hm_walls")
        h = self.p["wall"]["height"]
        # (z from, z to, cell), south to north; u runs left to right for a viewer on the field
        W = [(-61.8, -60.4, "plain"), (-60.4, -53.4, "bison"), (-53.4, -39.3, "plain"), (-39.3, -32.3, "welcome"), (-32.3, -16.2, "doors"),
             (6.7, 13.0, "plain"), (13.0, 32.5, "doors"), (32.5, 39.5, "home"), (39.5, 52.6, "plain"), (52.6, 59.6, "bison"), (59.6, 62.5, "plain")]
        E = [(-61.8, -60.0, "plain"), (-60.0, -53.0, "bison"), (-53.0, -40.2, "plain"), (-40.2, -33.2, "home"), (-33.2, -23.4, "doors"), (-23.4, -21.0, "gap"),
             (-21.0, -3.2, "plain"), (-3.2, 3.8, "bison"), (3.8, 21.0, "plain"), (21.0, 29.0, "doors"), (30.4, 37.4, "welcome"), (29.0, 30.4, "plain"),
             (37.4, 54.0, "plain"), (54.0, 61.0, "bison"), (61.0, 62.5, "plain")]
        for sg, segs in ((1.0, W), (-1.0, E)):
            ring = [(sg * x, z) for x, z in WALL_SIDE]
            for z0, z1, cell in segs:
                if cell == "gap":
                    a, b = self._on(ring, z0), self._on(ring, z1)
                    self._door(m, ((a[0] + b[0]) / 2 + sg * 2.0, 0.0, (z0 + z1) / 2), (-sg, 0.0, 0.0), 2.4, 0.0, 2.2, depth=2.0)
                    continue
                n = 1 if z1 - z0 < 7.5 else max(1, int(round((z1 - z0) / 7.0)))
                zs = [z0 + (z1 - z0) * i / n for i in range(n + 1)]
                u0, v0, u1, v1 = self.WALL_CELLS[cell]
                for a, b in zip(zs[:-1], zs[1:]):
                    # a viewer on the field sees north to the right on the west side, to the left on the east side
                    l, r = (a, b) if sg > 0 else (b, a)
                    pl, pr = self._on(ring, l), self._on(ring, r)
                    hc = BISON_H if cell == "bison" else h
                    m.quad("hm_wall", (pl[0], 0, l), (pr[0], 0, r), (pr[0], hc, r), (pl[0], hc, l), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=toward_field)
                    m.quad("hm_pale", (pl[0], h, l), (pr[0], h, r), (pr[0] + sg * 0.95, 2.6, r), (pl[0] + sg * 0.95, 2.6, l), (0, 0), (0.8, 0), (0.8, 0.15), (0, 0.15), facing=up_toward_field)
        # the paved way between the turf's edge and the walls, all round (SOURCED: HighmarkDay straightened on its solved camera,
        # the October 2026 broadcast frame of the south end)
        for sg in (1.0, -1.0):
            ring = [(sg * x, z) for x, z in WALL_SIDE]
            turf = [(sg * x, z) for x, z in TURF_EDGE]
            wall = [(sg * x, z) for x, z in ((0.0, ZN + 0.2), (24.0, ZN + 0.2), (33.0, 64.0))] + [(self._on(ring, z)[0] + sg * 0.2, z) for _x, z in TURF_EDGE[3:-3]] + \
                   [(sg * x, z) for x, z in ((33.5, -65.0), (27.0, -ZS - 0.2), (0.0, -ZS - 0.2))]
            self._floor(m, "hm_concrete", turf, wall, 0.035)
        south = lambda p_: np.array([0.0, 0.0, 1.0])  # noqa: E731
        # the south wall: BILLS under the screens, the shield, buffalo and conference mark behind the posts
        S = [(XS, 20.4, "plain", 0), (20.4, 13.4, "bills", 0), (13.4, 7.0, "doors", 0), (7.0, -7.0, "south", 0), (-7.0, -8.6, "plain", 0), (-11.8, -13.4, "plain", 0),
             (-13.4, -16.2, "plain", 0), (-16.2, -23.2, "bills", 0), (-23.2, -XS, "plain", 0)]
        for x0, x1, cell, _k in S:                                    # the viewer looks south: +x is on the right
            u0, v0, u1, v1 = self.WALL_CELLS[cell]
            m.quad("hm_wall", (x1, 0, -ZS), (x0, 0, -ZS), (x0, h, -ZS), (x1, h, -ZS), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=south)
            if abs(x0) <= 17.5 and abs(x1) <= 17.5:
                m.quad("hm_pale", (x1, h, -ZS), (x0, h, -ZS), (x0, 2.6, -66.4), (x1, 2.6, -66.4), (0, 0), (0.8, 0), (0.8, 0.15), (0, 0.15), facing=up)
        self._door(m, (-10.2, 0.0, -67.4), (0.0, 0.0, 1.0), 3.0, 0.0, 2.3, depth=2.0)
        for sg in (1.0, -1.0):
            # the field suite: patrons in the shade under a screen
            a, b = (17.6, XS) if sg > 0 else (-XS, -17.6)
            k0, k1 = (0.0, 0.5) if sg > 0 else (0.5, 1.0)
            m.quad("LIGHT_hm_strip", (a, 3.7, -67.6), (b, 3.7, -67.6), (b, 5.3, -67.6), (a, 5.3, -67.6), (0, k1), (0.5, k1), (0.5, k0), (0, k0), facing=south)
            m.quad("hm_pale", (a, 5.3, -67.6), (b, 5.3, -67.6), (b, 5.25, -69.8), (a, 5.25, -69.8), (0, 0), (1, 0), (1, 0.3), (0, 0.3), facing=up)
            m.quad("hm_portal", (a, 0.0, -70.4), (b, 0.0, -70.4), (b, 3.7, -70.4), (a, 3.7, -70.4), (0, 1), (1, 1), (1, 0), (0, 0), facing=south)
            m.quad("hm_soffit", (a, 3.7, -67.6), (b, 3.7, -67.6), (b, 3.7, -70.4), (a, 3.7, -70.4), (0, 0), (1, 0), (1, 0.3), (0, 0.3), facing=down)
            self._fans(m, [Line((a, 0.9, -67.6), (a, 1.7, -69.4), aisle=False), Line((b, 0.9, -67.6), (b, 1.7, -69.4), aisle=False)], [0.9, 1.3, 1.7], (), 3.7)
            # the tunnel mouth: its two walls, the dark inside, the red Wegmans sign on the lintel
            L_, R_ = np.array([sg * 40.2, 0, -74.3]), np.array([sg * 35.6, 0, -76.8])
            self._panel(m, "hm_pale", [(sg * 32.0, -61.8, 0.0, 2.7), (L_[0], L_[2], 0.0, 6.6)])
            self._panel(m, "hm_pale", [(sg * XS, -ZS, 0.0, 2.7), (R_[0], R_[2], 0.0, 6.6)])
            face = np.array([-sg * 0.55, 0.0, 0.84])
            fc = lambda p_, f=face: f  # noqa: E731
            left, right = (np.array([-40.2, 0, -74.3]), np.array([-35.6, 0, -76.8])) if sg < 0 else (np.array([35.6, 0, -76.8]), np.array([40.2, 0, -74.3]))
            m.quad("hm_portal", left - face * 1.5, right - face * 1.5, right - face * 1.5 + [0, 3.6, 0], left - face * 1.5 + [0, 3.6, 0], (0, 1), (1, 1), (1, 0), (0, 0), facing=fc)
            m.quad("LIGHT_hm_strip", left + [0, 3.6, 0], right + [0, 3.6, 0], right + [0, 6.0, 0], left + [0, 6.0, 0], (0.5, 0.5), (1.0, 0.5), (1.0, 0), (0.5, 0), facing=fc)
        # the floor under the stands, so no turf shows through a stair or a tunnel, and the dark deck behind the south board
        for sg in (1.0, -1.0):
            ring = [(sg * x, z) for x, z in WALL_SIDE]
            self._floor(m, "hm_shade", self._out(ring, 0.25), self._out(ring, 16.0), 0.14)
        self._floor(m, "hm_shade", [(sg_x, -ZS - 0.2) for sg_x in (36.0, 0.0, -36.0)], [(sg_x, -96.0) for sg_x in (50.0, 0.0, -50.0)], 0.14)
        s_ = [(52.0, -82.0), (40.0, -91.0), (20.0, -97.5), (-20.0, -97.5), (-40.0, -92.0), (-52.0, -84.0)]
        self._floor(m, "hm_black", s_, [(60.0, -90.0), (44.0, -101.0), (20.0, -106.0), (-20.0, -106.0), (-44.0, -101.0), (-60.0, -88.0)], 9.0)
        # the north wall: blue ends, white swooshes, the red GO BILLS middle; the viewer looks north: +x is on the left
        north = lambda p_: np.array([0.0, 0.0, -1.0])  # noqa: E731
        m.quad("hm_gobills", (XN, 0, ZN), (-XN, 0, ZN), (-XN, h + 0.15, ZN), (XN, h + 0.15, ZN), (0, 1), (1, 1), (1, 0), (0, 0), facing=north)
        for sg in (1.0, -1.0):
            self._panel(m, "hm_pale", [(sg * XN, ZN, 0.0, 2.0), (sg * XN, 69.0, 0.0, 4.4)])
            u0, v0, u1, v1 = self.WALL_CELLS["plain"]
            m.quad("hm_wall", (sg * 27.4, 0, 65.2), (sg * 24.6, 0, 65.8), (sg * 24.6, 1.5, 65.8), (sg * 27.4, 1.5, 65.2), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=north)
        for sg in (1.0, -1.0):
            self._floor(m, "hm_concrete", [(sg * 26.0, -64.8), (sg * 31.6, -61.2)], [(sg * 40.0, -88.0), (sg * 52.0, -78.0)], 0.05)
            self._floor(m, "hm_concrete", [(sg * 20.6, 63.8), (sg * 31.0, 62.0), (sg * 47.0, 65.0), (sg * 62.0, 66.0)], [(sg * 22.0, 86.0), (sg * 36.0, 88.0), (sg * 48.0, 87.0), (sg * 64.0, 86.0)], 0.05)
        # the west field club: a long shaded recess behind the bench, its screen over it, a low white wall in front
        zs = [-16.2, -8.6, -1.0, 6.7]
        ring = WALL_SIDE
        f = [(self._on(ring, z)[0] + 1.2, z) for z in zs]
        b = [(x + 4.6, z) for x, z in f]
        self._strip(m, "LIGHT_hm_highmark", f, 2.95, 4.15, 1 / 11.45)
        self._strip(m, "hm_portal", b, 0.0, 3.0, 1 / 8.0)
        self._floor(m, "hm_soffit", f, b, 2.96, facing=down)
        self._floor(m, "hm_pale", f, [(x + 1.6, z) for x, z in f], 4.15)
        self._floor(m, "hm_concrete", [(x - 1.6, z) for x, z in f], b, 0.06)
        self._strip(m, "hm_pale", [(x - 1.4, z) for x, z in f], 0.0, 1.05, 1 / 8.0)
        self._deck("field_club", m.name, [Line((x - 0.4, 0.5, z), (x + 2.4, 1.3, z), aisle=0 < i < 3) for i, (x, z) in enumerate(f)], 0.4, ceiling=2.9, fade=(1.0, 1.0))
        for i in (0, -1):
            self._panel(m, "hm_pale", [(f[i][0] - 1.4, f[i][1], 0.0, 2.7), (b[i][0], b[i][1], 0.0, 4.2)])

    # -- the canopy ------------------------------------------------------------------------------------------------------
    def facade_depth(self, x, z, nx, nz):
        """Distance from a plan point along its outward normal to the facade outline (OSM)."""
        ring = np.array(outline(), float)
        p_ = np.array([x, z]); d_ = np.array([nx, nz])
        best = 1e9
        for i in range(len(ring)):
            a, b = ring[i], ring[(i + 1) % len(ring)]
            e = b - a
            den = d_[0] * (-e[1]) - d_[1] * (-e[0])
            if abs(den) < 1e-12:
                continue
            w = a - p_
            t = (w[0] * (-e[1]) - w[1] * (-e[0])) / den
            u = (d_[0] * w[1] - d_[1] * w[0]) / den
            if t > 0 and 0 <= u <= 1:
                best = min(best, t)
        return best

    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(outline(), float))
        return sm._ring_polyline(P, n)

    def _canopy(self):
        """The 360-degree canopy as the photos show it: its inner edge as measured, falling fast then flat to the facade; a thin
        pale edge, the steel deck under it, and a strut truss at every lamp cluster."""
        q = self.p["canopy"]
        ring = list(CANOPY_RING)
        self.can = ring
        n = len(ring)
        N = _normals([(x, z) for x, _y, z in ring], True)
        self.can_n = N
        self.can_out = [self.facade_depth(x, z, float(v[0]), float(v[1])) + 0.6 for (x, _y, z), v in zip(ring, N)]
        self.can_yo = [q["outer_y_end"] * (1 - v[0] * v[0]) + q["outer_y_side"] * v[0] * v[0] for v in N]

        fall = [q["fall"]] * n

        def pt(i, f, dy=0.0):
            x, y, z = ring[i]
            d = self.can_out[i] * f
            return (x + N[i][0] * d, y - (y - self.can_yo[i]) * math.pow(f, fall[i]) + dy, z + N[i][1] * d)
        self.can_pt = pt
        # every lamp hangs clear under the steel: where the photos put one higher, the deck falls later there
        a_ = math.radians(self.p["lights"]["tilt"])
        reach = self.p["lights"]["l"]
        need = {}
        for lamp in LAMPS_HALF + LAMPS_EAST:
            j, u = self._bay_at(np.array(lamp))
            for i in (j, (j + 1) % n):
                x, y, z = ring[i]
                off = math.hypot(lamp[0] - (x * (1 - u) + ring[(j + 1) % n][0] * u if i == j else ring[j][0] * (1 - u) + x * u),
                                 lamp[2] - (z * (1 - u) + ring[(j + 1) % n][2] * u if i == j else ring[j][2] * (1 - u) + z * u))
                f = min(0.9, off / self.can_out[i])
                y_ = lamp[1] + reach * math.sin(a_) + 0.5 + q["depth"]
                f_ = max(0.02, f - reach * math.cos(a_) / self.can_out[i])
                for g, h_ in ((f, lamp[1] + 1.5 + q["depth"]), (f_, y_)):
                    w = min(0.97, max(0.0, (y - h_) / (y - self.can_yo[i])))
                    need[i] = max(need.get(i, 0.0), min(1.6, math.log(max(w, 1e-3)) / math.log(g)))
        for i, v in need.items():
            fall[i] = max(fall[i], v)
        fall[:] = [max(fall[i], (fall[i - 1] + fall[(i + 1) % n]) / 2) for i in range(n)]
        I = list(range(n)) + [0]
        self.canopy_edge = [pt(i, 0.0) for i in range(n)]
        self.canopy_bottom = [pt(i, 0.0, -q["depth"]) for i in range(n)]
        # a dense sample of the underside for whatever stands under it
        S = []
        for a, b in zip(I[:-1], I[1:]):
            for t in np.linspace(0.0, 1.0, 5)[:-1]:
                for f in np.linspace(0.0, 1.0, 13):
                    S.append(np.array(pt(a, f, -q["depth"])) * (1 - t) + np.array(pt(b, f, -q["depth"])) * t)
        self.can_samples = np.array(S)
        arc = np.concatenate([[0.0], np.cumsum([math.dist(pt(a, 0.0), pt(b, 0.0)) for a, b in zip(I[:-1], I[1:])])])
        self.bays = int(round(arc[-1] / q["bay"]))
        U = arc / arc[-1] * self.bays
        fs = (0.0, 0.08, 0.2, 0.4, 0.7, 1.0)
        # the top runs from the edge to the shoulder of the rounded rim (_roof_rim), a little proud of a straight line
        def top(i, f):
            x, _y, z = pt(i, 1.0)
            d = self.can_out[i]
            shoulder = float(np.interp(drum_angle(x, z), *WALL_TOP)) + 5.7
            ex, ey, ez = ring[i]
            g = f * (1 - 3.4 / d)
            return (ex + N[i][0] * d * g, ey + 0.05 + (shoulder - ey) * f + 1.1 * math.sin(math.pi * f), ez + N[i][1] * d * g)
        self.roof_rows = [[top(i, f) for i in I] for f in (0.0, 0.33, 0.7, 1.0)]
        self.mesh("hm_roof_top").grid("hm_roof_top", self.roof_rows, [[(u * 3, f * 6) for u in U] for f in (0.0, 0.33, 0.7, 1.0)], facing=up)
        self.mesh("hm_roof_under").grid("hm_roof_under", [[pt(i, f, -q["depth"]) for i in I] for f in fs], [[(u, f) for u in U] for f in fs], facing=down)
        self.mesh("hm_fascia").grid("hm_edge", [[pt(i, 0.0, -q["depth"]) for i in I], [pt(i, 0.0, 0.05) for i in I]],
                                    [[(u, 1.0) for u in U], [(u, 0.0) for u in U]], facing=toward_field)
        self.truss = []
        tr = self.mesh("hm_trusses")
        lamps = [np.array(p, float) for p in LAMPS_HALF] + [np.array(p, float) for p in LAMPS_EAST]
        plain = [np.array([x, 44.0, z]) for x, z in ((33.0, 99.0), (-33.0, 99.0), (20.0, 101.0), (-20.0, 101.0), (0.0, 101.0), (33.0, -104.0), (-33.0, -104.0),
                                                     (20.0, -105.0), (-20.0, -105.0), (0.0, -105.0))]
        for lamp, lit in [(p, True) for p in lamps] + [(p, False) for p in plain]:
            j, t = self._bay_at(lamp)
            a, b = j, (j + 1) % n
            mixp = lambda f, dy=0.0, a=a, b=b, t=t: np.array(pt(a, f, dy)) * (1 - t) + np.array(pt(b, f, dy)) * t  # noqa: E731
            e, o = mixp(0.0), mixp(1.0)
            f = math.dist((e[0], e[2]), (lamp[0], lamp[2])) / math.dist((e[0], e[2]), (o[0], o[2]))
            fs_ = (0.0, f * 0.5, f, min(0.95, f + 0.28))
            topv = [mixp(g, -q["depth"] + 0.1) for g in fs_]
            y_l = lamp[1] + 2.6
            botv = [mixp(0.0, -q["depth"] - 0.5), None, np.array([topv[2][0], min(y_l, topv[2][1] - 1.0), topv[2][2]]), topv[3] - [0.0, 1.6, 0.0]]
            botv[1] = (botv[0] + botv[2]) / 2
            run = [0.0] + list(np.cumsum([math.dist(a_, b_) for a_, b_ in zip(topv[:-1], topv[1:])]))
            v = np.array([o[2] - e[2], 0.0, e[0] - o[0]]); v /= math.np_norm(v)
            for sg in (1.0, -1.0):
                tr.grid("hm_truss", [botv, topv], [[(r / 6.8, 1.0) for r in run], [(r / 6.8, 0.0) for r in run]], facing=lambda p_, v=v * sg: v)
            if lit:
                out = np.array([o[0] - e[0], 0.0, o[2] - e[2]]); out /= math.np_norm(out)
                self.truss.append(dict(lamp=lamp, out=out, along=v))

    def _bay_at(self, p):
        """(segment, fraction) of the canopy ring whose radial line passes nearest a plan point."""
        best = (1e9, 0, 0.0)
        n = len(self.can)
        for j in range(n):
            for t in np.linspace(0.0, 1.0, 9):
                a = np.array(self.can_pt(j, 0.0)) * (1 - t) + np.array(self.can_pt((j + 1) % n, 0.0)) * t
                b = np.array(self.can_pt(j, 1.0)) * (1 - t) + np.array(self.can_pt((j + 1) % n, 1.0)) * t
                ab = np.array([b[0] - a[0], b[2] - a[2]])
                ap = np.array([p[0] - a[0], p[2] - a[2]])
                s = float(np.clip((ap[0] * ab[0] + ap[1] * ab[1]) / (ab[0] * ab[0] + ab[1] * ab[1]), 0.0, 1.0))
                d = math.hypot(float(ap[0] - ab[0] * s), float(ap[1] - ab[1] * s))
                if d < best[0] - 1e-9:
                    best = (d, j, float(t))
        return best[1], best[2]

    def under(self, x, z):
        """The canopy underside's height over a plan point."""
        S = self.can_samples
        d = np.square(S[:, 0] - x) + np.square(S[:, 2] - z)
        k = np.argsort(d, kind="stable")[:3]
        w = 1.0 / (d[k] + 0.05)
        return float((S[k, 1] * w).sum() / w.sum())

    # -- the floodlights under the inner edge ----------------------------------------------------------------------
    def _lights(self):
        """The lamp clusters at their measured places: two rows of five, the long way running down and outward."""
        q = self.p["lights"]
        m = self.mesh("hm_lights")
        pts = []
        a = math.radians(q["tilt"])
        for tr in self.truss:
            out = tr["out"]
            along = -out * math.cos(a) + np.array([0.0, 1.0, 0.0]) * math.sin(a)
            normal = -out * math.sin(a) - np.array([0.0, 1.0, 0.0]) * math.cos(a)
            c = tr["lamp"] + along * (q["l"] / 2) + normal * 0.3
            hw, hh = along * (q["l"] / 2 + 0.4), tr["along"] * (q["w"] / 2 + 0.4)       # disc centres to the discs' rims
            m.quad("LIGHT_hm_lights", c - hw - hh, c + hw - hh, c + hw + hh, c - hw + hh, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, nn=normal: nn)
            pts.append(tuple(float(v) for v in c))
        self.light_points = pts

    # -- the video boards --------------------------------------------------------------------------------------------
    #: the live feed fills u 0 to 0.625, v 0 to 0.875 of the jumbo_tron render target (PROVED OFFLINE by u5 and u6); a
    #: board shows the band of it at the board's own aspect (the middle rows of the picture, where the play is)
    FEED_U = (0.0, 0.625)
    FEED_V = (0.0, 0.875)

    def board_crop(self, aspect):
        u0, u1 = self.FEED_U
        v0, v1 = self.FEED_V
        w_px, h_px = 640.0, 448.0
        if aspect >= w_px / h_px:
            hh = w_px / aspect / 512.0
            vc = (v0 + v1) / 2
            return (u0, u1), (vc - hh / 2, vc + hh / 2)
        ww = h_px * aspect / 1024.0
        uc = (u0 + u1) / 2
        return (uc - ww / 2, uc + ww / 2), (v0, v1)

    def _boards(self):
        """The two boards as built: the north one in the 400 level's gap under the sign, the flags on its posts; the south one
        lower, 48 m wide, the live picture between its LED panels, the four partner panels closing the corners."""
        q = self.p["boards"]
        m = self.mesh("hm_boards")
        self.markers["jumbo"] = []
        self.board_frames = []
        for end, key in ((1, "north"), (-1, "south")):
            b = q[key]
            H, y0, zc = b["height"], b["y"], b["z"]
            W = b["width"] if end > 0 else q["feed"]
            face = np.array([0.0, 0.0, -float(end)])
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            facing = lambda p_, f=face: f  # noqa: E731
            c = np.array([0.0, y0, zc])

            def panel(mat, x0, x1, ya, yb, uv, out=0.05):
                a_, b_ = c + right * x0 + face * out, c + right * x1 + face * out
                m.quad(mat, a_ + [0, ya, 0], b_ + [0, ya, 0], b_ + [0, yb, 0], a_ + [0, yb, 0], (uv[0], uv[3]), (uv[2], uv[3]),
                       (uv[2], uv[1]), (uv[0], uv[1]), facing=facing)
            st = q["strip"]
            m.box("hm_dark", c + [0, (H - st) / 2, 0] - face * 0.8, (right, (0, 1, 0), face), (b["width"] / 2 + 0.3, (H + st) / 2 + 0.2, 0.8), uvscale=0.1)
            (U0, U1), (V0, V1) = self.board_crop(W / H)
            panel("jumbo_tron", -W / 2, W / 2, 0.0, H, (U0, V0, U1, V1))
            if end > 0:
                for x0, x1, u in ((-23.4, -20.0, 0.0), (20.0, 23.4, 0.5)):
                    panel("LIGHT_hm_flags", x0, x1, 3.3, 8.3, (u, 0.0, u + 0.5, 1.0))
                    panel("hm_dark", x0 - 0.5, x1 + 0.3, -1.2, 14.6, (0, 0, 1, 1), out=-0.3)
                zb = zc + 4.0
                m.quad("hm_dark", (24.0, 28.0, zb), (-24.0, 28.0, zb), (-24.0, 46.0, zb), (24.0, 46.0, zb), (0, 1), (1, 1), (1, 0), (0, 0), facing=facing)
            else:
                w2 = b["width"] / 2
                panel("LIGHT_hm_ledpanel", -w2, -W / 2 - 0.05, 0.0, H, (0.0, 0.0, 0.5, 1.0))
                panel("LIGHT_hm_ledpanel", W / 2 + 0.05, w2, 0.0, H, (0.5, 0.0, 1.0, 1.0))
                # M&T Bank over Toyota (left of the board from the field), Pepsi over Seneca (right)
                P = lambda x, z: np.array([x, 0.0, z])  # noqa: E731
                for l, r, u in ((P(-33.8, -96.9), P(-24.7, -97.6), 0.0), (P(24.7, -97.6), P(33.9, -97.3), 0.5)):
                    n_ = np.cross(r - l, (0.0, 1.0, 0.0))
                    n_ /= math.np_norm(n_)
                    fc = lambda p_, n_=n_: n_  # noqa: E731
                    m.quad("LIGHT_hm_partners", l + [0, 17.0, 0], r + [0, 17.0, 0], r + [0, 26.4, 0], l + [0, 26.4, 0], (u, 1), (u + 0.5, 1), (u + 0.5, 0), (u, 0), facing=fc)
                    m.quad("hm_pale", l + [0, 26.4, 0] + n_ * 0.1, r + [0, 26.4, 0] + n_ * 0.1, r + [0, 28.8, 0] + n_ * 0.1, l + [0, 28.8, 0] + n_ * 0.1, (0, 0.4), (1, 0.4), (1, 0), (0, 0), facing=fc)
                    m.quad("hm_rail", l + [0, 28.8, 0] + n_ * 0.1, r + [0, 28.8, 0] + n_ * 0.1, r + [0, 29.8, 0] + n_ * 0.1, l + [0, 29.8, 0] + n_ * 0.1, (0, 1), (4, 1), (4, 0), (0, 0), facing=fc)
                    m.quad("hm_dark", l + [0, 14.4, 0] - n_ * 4.0, r + [0, 14.4, 0] - n_ * 4.0, r + [0, 17.0, 0] - n_ * 4.0,
                           l + [0, 17.0, 0] - n_ * 4.0, (0, 1), (1, 1), (1, 0), (0, 0), facing=fc)
                    # the concourse floor behind the wall, from the panels back under the 400 level
                    m.quad("hm_concrete", l + [0, 28.0, 0], r + [0, 28.0, 0], r + [0, 28.0, -8.0], l + [0, 28.0, -8.0], (0, 0), (1, 0), (1, 1), (0, 1), facing=up)
                # ticketmaster and Verizon between the ribbons
                for l, r, v in ((P(-44.2, -92.6), P(-33.7, -94.0), 0.0), (P(34.6, -96.9), P(43.0, -91.9), 0.5)):
                    n_ = np.cross(r - l, (0.0, 1.0, 0.0))
                    fc = lambda p_, n_=n_: n_  # noqa: E731
                    m.quad("LIGHT_hm_names", l + [0, 12.9, 0], r + [0, 12.9, 0], r + [0, 16.2, 0], l + [0, 16.2, 0], (0, v + 0.5), (1, v + 0.5), (1, v), (0, v), facing=fc)
            for name in ("game", "play"):
                pc, hw, hh = CLOCKS[f"{name}_{'n' if end > 0 else 's'}"]
                pc = np.array(pc)
                m.box("hm_dark", pc - face * 0.12, (right, (0, 1, 0), face), (hw, hh, 0.12), uvscale=0.1)
            # the sign on the canopy's steel
            sw, sh = q["sign_w"], q["sign_h"]
            sz = 89.4 if end > 0 else -90.6
            sc = np.array([1.65 if end > 0 else -1.4, 41.8 if end > 0 else 42.2, sz])
            sr, svh = right * (sw / 2), np.array([0.0, sh, 0.0])
            m.quad("hm_letters", sc - sr, sc + sr, sc + sr + svh, sc - sr + svh, (0, 1), (1, 1), (1, 0), (0, 0), facing=facing)
            b_ = sc - face * 0.12                                 # the letters' own dark backs: nothing reads backwards from behind the sign
            m.quad("hm_letters_back", b_ - sr, b_ + sr, b_ + sr + svh, b_ - sr + svh, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=-face: f)
            self.markers["jumbo"].append((0.0, y0 + H / 2, zc))
            self.board_frames.append(dict(centre=c, right=right, face=face, width=W, height=H))

    # -- the facade ---------------------------------------------------------------------------------------------------
    def _facade(self):
        """The drum as the September 2026 flight shows it from all four sides: tall metal panels between black fins, every
        other one kicked out at its foot; dark cladding and brown brick under them; the black glass entrances in the middle of
        both long sides, the mesh wall over the south docks, the open north portal; the white line, the ribbed rounded rim
        and the shoulder of the roof above; and the signs where they hang."""
        P0 = sm._ccw(np.array(outline(), float))
        P = np.vstack([P0, P0[:1]])
        L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(P[:-1], P[1:])])])
        total = float(L[-1])

        def at(s):
            s = s % total
            return np.array([float(np.interp(s, L, P[:, 0])), float(np.interp(s, L, P[:, 1]))])

        def normal(s):
            t_ = at(s + 5.0) - at(s - 5.0)
            n_ = np.array([t_[1], -t_[0]]) / math.np_norm(t_)
            return n_ if math.np_matmul(n_, at(s)) > 0 else -n_
        grid_s = np.linspace(0.0, total, 1500, endpoint=False)
        grid_p = np.array([at(s) for s in grid_s])

        def arc_of(x, z):
            return float(grid_s[int(np.argmin(np.square(grid_p[:, 0] - x) + np.square(grid_p[:, 1] - z)))])
        S = sorted(arc_of(x, z) for x, z in FINS)
        full = []
        for a_, b_ in zip(S, S[1:] + [S[0] + total]):
            mid = at((a_ + b_) / 2)
            k = 1 if (mid[1] > 100 and PORTAL_X[0] < mid[0] < PORTAL_X[1]) else max(1, int(round((b_ - a_) / 9.2))) if b_ - a_ > 12 else 1
            full += [a_ + (b_ - a_) * i / k for i in range(k)]
        S = full
        self.fin_arcs = S

        def wall(s, y, out=0.0):
            p_, n_ = at(s), normal(s)
            phi = drum_angle(*p_)
            top = float(np.interp(phi, *WALL_TOP))
            t_ = max(0.0, (top - y) / (top - GRADE) - 0.35) / 0.65
            inset = (2.0 + 5.0 * math.pow(math.sin(math.radians(phi)), 2)) * math.pow(t_, 1.3)
            q_ = p_ - n_ * (inset - out)
            return (float(q_[0]), float(y), float(q_[1]))
        self.wall_at = wall
        m = self.mesh("hm_facade")
        lit = self.mesh("hm_finlines")
        facing = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        low = GRADE - 0.4
        info = []
        for k, (a_, b_) in enumerate(zip(S, S[1:] + [S[0] + total])):
            mx, mz = at((a_ + b_) / 2)
            phi = drum_angle(mx, mz)
            foot = float(np.interp(phi, *WALL_FOOT))
            side = 1 if mx > 0 else -1
            kind = "wall"
            if mz > 100 and PORTAL_X[0] < mx < PORTAL_X[1]:
                kind = "portal"
            elif abs(mx) > 90 and ENTRANCES[side][0] < mz < ENTRANCES[side][1]:
                kind, foot = "entrance", ENTRANCE_TOP
            elif mz < -100 and SOUTH_MESH[0] < mx < SOUTH_MESH[1]:
                kind, foot = "mesh", GRADE + 3.2
            info.append((kind, foot))
            if kind == "portal":
                self._portal(at, a_, b_)
                continue
            tops = [float(np.interp(drum_angle(*at(s)), *WALL_TOP)) for s in (a_, b_)]
            kick = 0.9 if (kind == "wall" and k % 2) else 0.0
            rows, vs = [], []
            for f, dy, out in ((0.0, 0.0, 0.0), (0.5, 0.0, 0.0), (1.0, 2.2, kick * 0.6), (1.0, 0.0, kick)):
                rows.append([wall(s, t_ + (foot - t_) * f + dy, out) for s, t_ in zip((a_, b_), tops)])
                vs.append((rows[-1][0][1], rows[-1][1][1]))
            u0 = 0.5 * (k % 2) if kind == "wall" else 0.0
            uv = [[(u0 + 0.004 + i * 0.492, 0.01 + 0.98 * (t_ - y[i]) / (t_ - foot)) for i, t_ in enumerate(tops)] for y in vs]
            m.grid("hm_facade", rows, uv, facing=facing)
            if kind == "wall":
                brick = GRADE + 0.53 * (foot - GRADE)
                base = [[wall(s, y, -0.1) for s in (a_, b_)] for y in (foot + 0.8, brick, low)]
                m.grid("LIGHT_hm_base", base, [[((k % 4 + i) / 4.0, v) for i in (0, 1)] for v in (0.0, 0.47, 1.0)], facing=facing)
            else:
                v0 = 0.0 if kind == "entrance" else 0.82
                rec = -1.4 if kind == "entrance" else -0.3
                gl = [[wall(s, y, rec) for s in (a_, b_)] for y in (foot + 0.8, low)]
                m.grid("LIGHT_hm_entry", gl, [[(i, v0) for i in (0, 1)], [(i, 1.0) for i in (0, 1)]], facing=facing)
        n = len(S)
        for k, s in enumerate(S):
            here = {info[k][0], info[k - 1][0]}
            foot = min(info[k][1], info[k - 1][1])
            top = float(np.interp(drum_angle(*at(s)), *WALL_TOP))
            cols = ((-0.42, 0.05), (0.0, 0.95), (0.42, 0.05))
            hs = (top, foot + 0.5 * (top - foot), foot, low)
            m.grid("hm_black", [[wall(s + ds, y, o) for ds, o in cols] for y in hs], [[(0.5 + ds, i / 3.0) for ds, _o in cols] for i in range(4)], facing=facing)
            if "portal" in here or here == {"mesh"}:
                continue
            if k % 2:                                    # the lit line down every other fin, from the rim to the waist (the week 1 aerial)
                lit.grid("LIGHT_hm_finline", [[wall(s + d_, y, o) for d_ in (0.42, wd)] for y, o, wd in
                                              ((top - 1.0, 0.5, 0.80), (foot + 0.5 * (top - foot), 0.7, 0.90), (foot + 0.6, 1.1, 1.35))],
                         [[(0, v), (1, v)] for v in (0.0, 0.5, 1.0)], facing=facing)
        self._roof_rim(at, normal, total)
        self._outside_signs(arc_of, at, normal)

    def _roof_rim(self, at, normal, total):
        """The white line, the ribbed metal rim and its shoulder, meeting the roof's top."""
        m = self.mesh("hm_rim")
        n = 84
        ss = [total * i / n for i in range(n + 1)]
        rows = []
        for out, dy in ((0.25, -0.5), (0.6, 0.55), (0.9, 0.6), (1.25, 2.4), (0.2, 4.5), (-3.8, 5.75), (-7.5, 5.2)):    # the last row tucks under the roof
            row = []
            for s in ss:
                p_, n_ = at(s), normal(s)
                y = float(np.interp(drum_angle(*p_), *WALL_TOP))
                q_ = p_ + n_ * out
                row.append((float(q_[0]), y + dy, float(q_[1])))
            rows.append(row)
        side = lambda p_: np.array([p_[0], 40.0, p_[2]])  # noqa: E731
        m.grid("hm_band", rows[:2], [[(s / 10.0, v) for s in ss] for v in (0.24, 0.16)], facing=side)
        m.grid("hm_band", rows[2:], [[(s / 10.0, v) for s in ss] for v in (1.0, 0.7, 0.32, 0.03, 0.0)], facing=side)

    def _portal(self, at, a_, b_):
        """The north entrance: the black frame, the open upper window with the sign, the band, and the deep glass lobby."""
        m = self.mesh("hm_facade")
        A, B = at(a_), at(b_)
        w, e = (A, B) if A[0] > B[0] else (B, A)                         # west and east jamb
        z = float(min(w[1], e[1])) + 0.2
        north = lambda p_: np.array([0.0, 0.0, 1.0])  # noqa: E731
        down_ = lambda p_: np.array([0.0, -1.0, 0.0])  # noqa: E731
        x0, x1, low, top = float(e[0]), float(w[0]), GRADE - 0.4, 40.0

        def face(mat, xa, xb, ya, yb, zz, u=(0.0, 1.0), v=(1.0, 0.0)):   # seen from the north the east jamb is on the left
            m.quad(mat, (xa, ya, zz), (xb, ya, zz), (xb, yb, zz), (xa, yb, zz), (u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1]), facing=north)
        face("hm_black", x0, x1, 38.4, top, z, (0, 9), (1, 0.8))
        face("hm_black", x0, x1, 23.0, 28.2, z + 0.5, (0, 9), (1, 0.4))
        for xa, xb in ((x0, x0 + 2.6), (x1 - 2.6, x1)):
            face("hm_black", xa, xb, low, 38.4, z, (0, 0.4), (4, 0))
        face("LIGHT_hm_gate", x0 + 2.6, x1 - 2.6, 28.2, 38.4, z - 1.2, v=(0.49, 0.01))
        back = z - 9.0
        face("hm_black", x0 + 2.6, x1 - 2.6, 15.6, 23.0, back, (0, 9), (1, 0))
        face("LIGHT_hm_gate", -23.0, 25.0, GRADE, 15.6, back + 0.1, v=(0.99, 0.51))
        face("hm_black", x0 + 2.6, -23.0, low, 15.6, back, (0, 2), (1, 0))
        face("hm_black", 25.0, x1 - 2.6, low, 15.6, back, (0, 2), (1, 0))
        m.quad("hm_black", (x0, 23.0, back), (x1, 23.0, back), (x1, 23.0, z + 0.5), (x0, 23.0, z + 0.5), (0, 0), (9, 0), (9, 1), (0, 1), facing=down_)
        for x, s in ((x0 + 2.6, 1.0), (x1 - 2.6, -1.0)):
            m.quad("hm_black", (x, low, back), (x, low, z), (x, 23.0, z), (x, 23.0, back), (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, s=s: np.array([s, 0.0, 0.0]))
        m.quad("hm_concrete", (x0 + 2.6, GRADE + 0.06, back), (x1 - 2.6, GRADE + 0.06, back), (x1 - 1.0, GRADE + 0.06, z + 5.0),
               (x0 + 1.0, GRADE + 0.06, z + 5.0), (0, 0), (9, 0), (9, 2), (0, 2), facing=up)
        self.mesh("hm_signs").quad("hm_letters_white", (-15.8, 28.1, z - 0.6), (15.4, 28.1, z - 0.6), (15.4, 35.9, z - 0.6), (-15.8, 35.9, z - 0.6),
                                   (0, 1), (1, 1), (1, 0), (0, 0), facing=north)

    def _outside_signs(self, arc_of, at, normal):
        """The wordmarks on the other three sides and the charging buffalo under the two long ones, at their measured places."""
        sg = self.mesh("hm_signs")
        for mat, x, z, w, h, y0 in (("hm_letters_out", 108.0, 5.9, 35.6, 8.9, 39.9), ("hm_logo", 108.0, 4.5, 17.8, 8.9, 30.2),
                                    ("hm_letters_out", -110.0, -6.8, 35.6, 8.9, 39.1), ("hm_logo", -110.0, -5.1, 17.8, 8.9, 29.7),
                                    ("hm_letters_out", 2.6, -130.0, 33.0, 8.25, 27.7)):
            s = arc_of(x, z)
            n_ = normal(s)
            face = np.array([n_[0], 0.0, n_[1]])
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            p_ = at(s) + n_ * 1.5
            c = np.array([p_[0], y0, p_[1]])
            sg.quad(mat, c - right * w / 2, c + right * w / 2, c + right * w / 2 + [0, h, 0], c - right * w / 2 + [0, h, 0],
                    (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda q_, f=face: f)

    # -- outside -----------------------------------------------------------------------------------------------------
    def _exterior(self):
        """The ground round the building is the flight's own pictures laid flat (hm_ground), out to GROUND_HALF; the small field
        before the north entrance has its own sharper cut; beyond it the shared environment kit."""
        fp = footprint()
        H = GROUND_HALF - 1.0
        m = self.mesh("hm_plaza")
        P0 = sm._ccw(np.array(outline(), float))
        angles = sorted([2 * math.pi * i / 40 for i in range(40)] + [math.pi * (0.25 + 0.5 * i) for i in range(4)])
        rows = [[], [], []]
        for a in angles + angles[:1]:
            d = np.array([math.cos(a), math.sin(a)])
            best = 0.0
            for p_, q_ in zip(P0, np.roll(P0, -1, axis=0)):
                e = q_ - p_
                den = d[0] * -e[1] + d[1] * e[0]
                if abs(den) < 1e-9:
                    continue
                t_, s_ = (p_[0] * -e[1] + p_[1] * e[0]) / den, (d[0] * p_[1] - d[1] * p_[0]) / den
                if t_ > 0 and -1e-9 <= s_ <= 1 + 1e-9:
                    best = max(best, t_)
            edge = H / max(abs(d[0]), abs(d[1]))
            for row, r in zip(rows, (best - 11.0, best + 14.0, edge)):
                row.append((float(d[0] * r), GRADE, float(d[1] * r)))
        g2 = 2 * GROUND_HALF
        m.grid("hm_ground", rows, [[((x + GROUND_HALF) / g2, (GROUND_HALF - z) / g2) for x, _y, z in r] for r in rows], facing=up)
        x0, x1, z0, z1, y = -19.0, 20.7, 147.7, 167.7, GRADE + 0.07
        m.quad("hm_minifield", (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), (0, 0), (1, 0), (1, 1), (0, 1), facing=up)
        plaza = [(-H, -H), (H, -H), (H, H), (-H, H)]
        keep = [plaza]
        rd = self.meshes.setdefault("hm_roads", Mesh("hm_roads"))
        old_ = fp.get("old_site")
        if old_:
            (ox, oz), (a_, b_) = old_["centre"], old_["half_axes"]
            keep.append([(ox + (a_ + 12.0) * math.cos(2 * math.pi * i / 24), oz + (b_ + 12.0) * math.sin(2 * math.pi * i / 24))
                         for i in range(24)])
        self.env_counts = env.dress(self, VENUE, grade=GRADE, keep_out=keep, inner=plaza,
                                    eyes=env.shot_eyes(highmark_shots()))
        # the old stadium's cleared site across Abbott Road
        old = fp.get("old_site")
        if old:
            (ox, oz), (a, b) = old["centre"], old["half_axes"]
            k = 40
            ring_o = [(ox + a * math.cos(2 * math.pi * i / k), GRADE + 0.08, oz + b * math.sin(2 * math.pi * i / k))
                      for i in range(k + 1)]
            ctr = [(ox, GRADE + 0.08, oz)] * (k + 1)
            rd.grid("hm_dirt", [ctr, ring_o], [[(ox / 30.0, oz / 30.0)] * (k + 1), [(x / 30.0, z / 30.0) for x, _y, z in ring_o]],
                    facing=up)


def build(venue=VENUE, params=None):
    return Highmark(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_")
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "hm_seat_front": ("hm_seat_front", CLASS_OPAQUE), "hm_seat_mid": ("hm_seat_mid", CLASS_OPAQUE),
    "hm_seat_back": ("hm_seat_back", CLASS_OPAQUE), "hm_concrete": ("hm_concrete", CLASS_OPAQUE), "hm_wall": ("hm_wall", CLASS_OPAQUE),
    "hm_black": ("hm_black", CLASS_OPAQUE), "LIGHT_hm_base": ("LIGHT_hm_base", CLASS_OPAQUE), "hm_logo": ("hm_logo", CLASS_ALPHA),
    "LIGHT_hm_ribbon": ("LIGHT_hm_ribbon", CLASS_OPAQUE), "LIGHT_hm_glass": ("LIGHT_hm_glass", CLASS_OPAQUE),
    "LIGHT_hm_concourse": ("LIGHT_hm_concourse", CLASS_OPAQUE), "hm_portal": ("hm_portal", CLASS_OPAQUE),
    "hm_dark": ("hm_dark", CLASS_OPAQUE), "hm_roof_top": ("hm_roof_top", CLASS_OPAQUE),
    "hm_roof_under": ("hm_roof_under", CLASS_OPAQUE),
    "hm_letters_back": ("hm_letters", CLASS_ALPHA), "hm_soffit": ("hm_soffit", CLASS_OPAQUE), "hm_shade": ("hm_shade", CLASS_OPAQUE), "hm_gobills": ("hm_gobills", CLASS_OPAQUE),
    "LIGHT_hm_press": ("LIGHT_hm_press", CLASS_OPAQUE), "LIGHT_hm_lattice": ("LIGHT_hm_lattice", CLASS_OPAQUE),
    "LIGHT_hm_club": ("LIGHT_hm_club", CLASS_OPAQUE),
    "LIGHT_hm_ledpanel": ("LIGHT_hm_ledpanel", CLASS_OPAQUE), "LIGHT_hm_partners": ("LIGHT_hm_partners", CLASS_OPAQUE),
    "LIGHT_hm_names": ("LIGHT_hm_names", CLASS_OPAQUE), "LIGHT_hm_flags": ("LIGHT_hm_flags", CLASS_OPAQUE),
    "LIGHT_hm_strip": ("LIGHT_hm_strip", CLASS_OPAQUE), "LIGHT_hm_highmark": ("LIGHT_hm_highmark", CLASS_OPAQUE),
    "hm_pale": ("hm_pale", CLASS_OPAQUE), "hm_rail": ("hm_rail", CLASS_ALPHA),
    "hm_truss": ("hm_truss", CLASS_ALPHA), "hm_edge": ("hm_edge", CLASS_OPAQUE),
    "LIGHT_hm_lights": ("LIGHT_hm_lights", CLASS_ALPHA), "hm_facade": ("hm_facade", CLASS_OPAQUE),
    "LIGHT_hm_finline": ("LIGHT_hm_finline", CLASS_OPAQUE),
    "LIGHT_hm_entry": ("LIGHT_hm_entry", CLASS_OPAQUE),
    "hm_letters": ("hm_letters", CLASS_ALPHA), "hm_letters_out": ("hm_letters_out", CLASS_ALPHA),
    "hm_ground": ("hm_ground", CLASS_OPAQUE), "hm_minifield": ("hm_minifield", CLASS_OPAQUE), "hm_band": ("hm_band", CLASS_OPAQUE),
    "LIGHT_hm_gate": ("LIGHT_hm_gate", CLASS_OPAQUE), "hm_letters_white": ("hm_letters_white", CLASS_ALPHA),
    "hm_dirt": ("hm_dirt", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "hm_seat_front": (212, 194, 190), "hm_seat_mid": (212, 194, 190), "hm_seat_back": (212, 194, 190),
    "crowd": (224, 204, 206), "hm_black": (200, 184, 150), "LIGHT_hm_base": (200, 184, 255), "hm_logo": (250, 236, 220), "hm_concrete": (206, 188, 176), "hm_wall": (230, 212, 214),
    "LIGHT_hm_ribbon": (255, 255, 255), "LIGHT_hm_glass": (190, 176, 255), "LIGHT_hm_concourse": (214, 196, 255),
    "hm_letters_back": (10, 10, 11), "hm_soffit": (200, 184, 170), "hm_shade": (214, 198, 176), "hm_pale": (226, 208, 184), "hm_rail": (226, 208, 184), "LIGHT_hm_names": (240, 240, 255),
    "LIGHT_hm_flags": (225, 210, 235), "LIGHT_hm_strip": (245, 245, 255), "LIGHT_hm_highmark": (245, 245, 255), "hm_gobills": (235, 216, 214), "LIGHT_hm_press": (225, 208, 255),
    "LIGHT_hm_lattice": (225, 205, 110), "hm_tunnel": (230, 212, 214), "LIGHT_hm_club": (215, 200, 255), "LIGHT_hm_ledpanel": (255, 255, 255),
    "LIGHT_hm_partners": (240, 240, 255), "hm_truss": (215, 200, 170), "hm_edge": (230, 214, 150),
    "hm_portal": (160, 150, 120), "hm_dark": (190, 176, 150), "hm_roof_top": (244, 222, 124),
    "hm_roof_under": (196, 178, 150), "LIGHT_hm_lights": (255, 255, 255),
    "jumbo_tron": (255, 255, 255), "hm_facade": (214, 196, 118),
    "LIGHT_hm_finline": (150, 140, 255),
    "LIGHT_hm_entry": (210, 190, 255), "hm_letters": (255, 255, 255), "hm_letters_out": (250, 236, 255),
    "LIGHT_hm_board_panel": (255, 255, 255), "hm_ground": (236, 212, 150), "hm_minifield": (240, 218, 112), "hm_band": (236, 216, 104), "LIGHT_hm_gate": (232, 212, 255),
    "hm_letters_white": (255, 255, 255),
    "hm_dirt": (220, 198, 90),
}
SUN = {"d": (0.30, 0.85, 0.40), "a": (-0.60, 0.50, 0.62), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.93, 0.86), "n": (0.97, 0.99, 1.03)}
#: open air: rain and snow bundles grey everything under the cloud (the field and the bowl included)
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"hm_roof_top", "hm_facade", "hm_ground", "hm_minifield", "hm_band", "hm_letters_white", "hm_dirt", "hm_letters_out", "hm_black", "hm_logo"}
#: the canopy's LED line and the fins' lighting at night: Bills royal
NIGHT_BLUE = (30, 90, 255)


def canopy_occlusion(P, model):
    """Sky light under the canopy: a point under the roof (inside its inner edge ring in plan, below its underside)
    sees less sky the deeper it sits behind the inner edge. 1 in the open, down to 0.55."""
    q = model.p["canopy"]
    edge = np.array([(x, z) for x, _y, z in model.canopy_edge])
    r_edge = math.np_hypot(edge[:, 0], edge[:, 1])
    a_edge = math.np_arctan2(edge[:, 1], edge[:, 0])
    a = math.np_arctan2(P[:, 2], P[:, 0])
    r = math.np_hypot(P[:, 0], P[:, 2])
    idx = np.argmin(np.abs(((a[:, None] - a_edge[None, :] + math.pi) % (2 * math.pi)) - math.pi), axis=1)
    beyond = r - r_edge[idx]
    y_edge = np.array([y for _x, y, _z in model.canopy_edge])[idx]
    under = (beyond > 0) & (P[:, 1] < y_edge)
    depth = np.clip(beyond / 30.0, 0, 1)
    return np.where(under, 1.0 - 0.45 * depth, 1.0)


def light(mat, P, N, tod, weather, outside=False, occlusion=None):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat.startswith("LIGHT_") and tod == "n":
        f = np.full(n, 1.0)
        base = 255
    elif tod == "n":
        f = np.full(n, 1.0)
    else:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        nd = np.clip(math.np_matmul(N, s), 0, 1)
        f = (0.76 + 0.26 * nd) if tod == "d" else (0.64 + 0.45 * nd)
    if occlusion is not None and not (mat.startswith("LIGHT_") and tod == "n"):
        f = f * occlusion
    if mat == "hm_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.55, f)
    tint = TINT[tod]
    if weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat == "hm_roof_under" and tod == "n":
        # the underside washed in Bills blue by its LED lines at night (the home-opener photos, 2026-09-17), a darker
        # navy since pass 5; b81: the washes are in the texture beside each truss, the steel between them stays dark grey
        out[:, 0] = 132; out[:, 1] = 138; out[:, 2] = 196
    if mat == "hm_facade" and tod == "n":
        # the panels at night: lit from the plaza, fading up the drum, with a cool cast (the Family Circle night photo,
        # 2026-08-08: grey panels over the lit concourse glass)
        # and the week 2 night photo (2026-09-17): the drum reads dark between the lit fin edges
        k = np.clip((P[:, 1] - GRADE) / 50.0, 0, 1)
        out[:, 0] = np.clip(62 - 30 * k, 0, 255); out[:, 1] = np.clip(57 - 28 * k, 0, 255); out[:, 2] = np.clip(54 - 24 * k, 0, 255)
    if mat == "LIGHT_hm_finline" and tod == "n":
        out[:, 0] = 255; out[:, 1] = 216; out[:, 2] = 166             # warm white, as the week 1 aerial shows them
    if mat in ("hm_roof_top", "hm_band") and tod == "n":              # the roof carries no light of its own
        out[:, 0] = 34; out[:, 1] = 38; out[:, 2] = 54
    if mat == "hm_ground" and tod == "n":                             # the lamps are in its night picture
        out[:, :3] = 150
    return out


def _rgba(path):
    path = official.resolve_path(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGBA"))


def _textures(venue, tod, weather):
    art = ART_DIR
    keys = list(dict.fromkeys(k for k, _c in MATERIALS.values() if not k.startswith("env_")))   # deterministic order
    out = {key: _rgba(art / f"{key}.png") for key in keys}
    if tod == "n":                    # at night the ribbon runs the partners' white boards and the canopy's steel is washed in blue
        for key in ("LIGHT_hm_ribbon", "hm_roof_under", "LIGHT_hm_base", "LIGHT_hm_entry", "LIGHT_hm_gate", "hm_ground"):
            out[key] = _rgba(art / f"{key}_night.png")
        out["hm_letters_out"] = out["hm_letters_white"]                 # the dark letters are lit white after dark
    out.update(env.textures(venue, tod, weather))
    return out


def fold_banners(shape):
    """b81: the building's wall is painted end to end and carries no sponsor cloths and no bedsheets (every 2026 photo), so
    each 2004 cloth is folded onto its own first corner: the shape and its material stay for the game, nothing is drawn."""
    P = np.frombuffer(shape.streams[0], dtype="<f4").reshape(shape.vertex_count, 3)
    sb.set_positions(shape, [tuple(float(v) for v in P[i - i % 4]) for i in range(len(P))])


#: the clocks where the building has them (measured from the day photo, the 2026-08-08 field photo and the drone flight): the north
#: game clock on the west parapet beside the club and the play clock on the east one, the south pair just under
#: the board, in front of the club row's ceiling (its edge at z -95.2 cut the digits in the running game, 12/24).
#: (centre, half width, half height) of each dark panel
CLOCKS = {"game_n": ((14.34, 7.25, 71.10), 1.75, 0.68), "play_n": ((-15.06, 7.35, 71.10), 0.95, 0.72),
          "game_s": ((-14.61, 17.70, -95.02), 1.75, 0.66), "play_s": ((16.26, 17.64, -94.42), 0.95, 0.72)}
#: game clock: offsets of the digits and the colon along the viewer's right, half sizes (a digit is 0.64 as wide as tall)
CLOCK_SLOTS = {"digit_clock_1": -1.30, "digit_clock_2": -0.55, "digit_colen": 0.0, "digit_clock_3": 0.55, "digit_clock_4": 1.30}


def adjust_digits(shape, sc, model, end=None):
    """The score and clock digits onto the building's own clocks. ``end``: 1 (north) or -1 (south) for a shape that carries one clock;
    the play clocks have a quad for each end already."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    up_ = np.array([0.0, 1.0, 0.0])
    counters = {}
    for sm_ in shape.submeshes:
        mname = sc.materials[sm_.material].name
        idx = sorted({i for _m, ix in sb.decode_words(sm_.words) for i in ix})
        for quad in [idx[k:k + 4] for k in range(0, len(idx) - 3, 4)]:
            n = counters.get(mname, 0)
            counters[mname] = n + 1
            if mname.startswith("digit_playclock"):
                zs = 1 if n % 2 == 0 else -1
                c, _w, _h = CLOCKS["play_n" if zs > 0 else "play_s"]
                offset, hw, hh = (-0.40 if mname.endswith("_L") else 0.40), 0.35, 0.55
            else:
                zs = end if end is not None else 1
                if mname in CLOCK_SLOTS:
                    c = CLOCKS["game_n" if zs > 0 else "game_s"][0]
                    offset, hw, hh = CLOCK_SLOTS[mname], 0.34, 0.53
                else:                                          # the score on the strip under the north board: away left, home right
                    b = model.board_frames[0]
                    c = b["centre"] + b["face"] * 0.12 - up_ * (0.10 + model.p["boards"]["strip"] / 2)
                    zs = 1
                    offset, hw, hh = {"digit_away_score_L": -9.0, "digit_away_score_R": -8.1, "digit_home_score_L": -3.4, "digit_home_score_R": -2.5}.get(mname, 0.0), 0.40, 0.62
            right = np.array([-float(zs), 0.0, 0.0])
            centre = np.array(c, float) + right * offset + np.array([0.0, 0.0, -0.06 * zs])
            sm._place_quad(P, UV, quad, centre, right, up_, hw, hh)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def flare_points(model):
    """The four flare markers: over the light ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT (300 m)
    up. The game draws a lens flare at every flare marker in view and xemu draws it through the canopy; the markers
    also place the night player shadows. u6's lab 5 (2026-09-24, PROVED IN GAME at SoFi): 300 m up, no flare discs in
    the flyover and short night shadows under the feet. Out of every Highmark shot too (test: Cameras)."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], sm.FLARE_HEIGHT, best[2]))
    return out


#: the field-level sponsor cloths: job u4's reviewed 2026 league sheet (``nfl2k5_modern_venues_2026.LEAGUE_ART``: the
#: eight defunct 2004 cloths as 2026 league type; Riddell, Gatorade and NFL.com kept) over the retail texture, carried
#: to each bundle's weather from the dry bundle as u4 carries it. The 2026 venue art cedes s03 to Highmark Stadium, so
#: without this the model's kept banners showed the 2004 SEGA cloth (lab 1 at night, 2026-09-25, PROVED IN GAME).
LEAGUE_BANNER = "banner_corp"


def dry_of(name):
    """The dry bundle of the same time of day (s03nr.iff -> s03nd.iff)."""
    return name[:4] + "d.iff"


def league_banner(retail_bundle, filename, dry_bundle=None):
    """(retail texture index, RGBA) of the stadium scene's banner_corp with the 2026 league cloths, or None when the
    scene or the build lacks it. ``dry_bundle`` is the dry bundle of the same time of day (rain and snow need it)."""
    from . import nfl2k5_modern_venues_2026 as mv
    from . import nfl2k5_modern_metlife as mmod
    entry = next((e for e in mv.LEAGUE_ART if e["key"] == LEAGUE_BANNER), None)
    path = mv.DATA_DIR / entry["art"] if entry else None
    if path is None or not path.is_file():
        return None
    weather = filename[4]
    if weather != "d" and dry_bundle is None:
        return None
    ml = sm._ml()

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
        art = sm._resample(art, w, h)
    out = current.copy()
    sx, sy = w / art.shape[1], h / art.shape[0]
    for x0, y0, x1, y1 in entry["rects"]:
        x0, x1, y0, y1 = int(round(x0 * sx)), int(round(x1 * sx)), int(round(y0 * sy)), int(round(y1 * sy))
        piece, _fits = mmod.weather_transfer(base, current, art, region=(y0, y1, x0, x1), snow=weather == "s")
        out[y0:y1, x0:x1] = piece[y0:y1, x0:x1]
    return index, out


#: colours per texture: the game's packer has no entropy coding, so photo grain costs its full size on the disc; flat art with
#: few colours costs next to nothing (b81: the first full build of the 2026 outside packed to 1,415,803 bytes of 972,048)
TEXTURE_COLOURS = {"hm_ground": 24, "hm_ground_night": 24, "hm_concrete": 12, "hm_shade": 8, "hm_pale": 8, "hm_soffit": 12, "hm_dirt": 8,
                   "hm_seat_front": 6, "hm_seat_mid": 6, "hm_seat_back": 6, "hm_facade": 16, "LIGHT_hm_base": 24, "LIGHT_hm_entry": 24,
                   "hm_roof_top": 8, "hm_band": 16, "hm_letters": 16, "hm_letters_out": 12, "hm_letters_white": 12, "LIGHT_hm_highmark": 16,
                   "LIGHT_hm_press": 20, "LIGHT_hm_lattice": 24, "LIGHT_hm_club": 32, "LIGHT_hm_gate": 32, "hm_minifield": 24, "hm_wall": 20,
                   "hm_portal": 8, "hm_dark": 8, "hm_black": 8, "LIGHT_hm_concourse": 24, "LIGHT_hm_glass": 24}
#: the last step before packing: positions to this many centimetres, vertex colours and texture coordinates to these steps
COMPACT = dict(grid_cm=1.0, colour=8, uv=8)


def gear_colours(sc, wanted):
    """Repaint the strongly coloured palette entries of the kept 2004 bench gear, {material: (r, g, b)}; the drawing, its shading
    and its size stay (the rule of the SoFi and Mercedes-Benz models)."""
    for m in sc.materials:
        if m.name not in wanted or m.texture is None:
            continue
        tex = sc.textures[m.texture]
        pal = np.frombuffer(bytes(tex.palette), np.uint8).reshape(-1, 4).astype(float).copy()
        rgb = pal[:, 2::-1]
        top = rgb.max(axis=1)
        hot = (top - rgb.min(axis=1)) > 0.30 * np.maximum(top, 40.0)
        if not hot.any():
            continue
        lum = rgb[:, 0] * 0.299 + rgb[:, 1] * 0.587 + rgb[:, 2] * 0.114
        new = np.array(wanted[m.name], float)[None, :] * (lum / max(1.0, float(lum[hot].mean())))[:, None]
        pal[:, 2::-1] = np.clip(np.floor(np.where(hot[:, None], new, rgb) + 0.5), 0, 255)
        tex.palette = pal.astype(np.uint8).tobytes()


def compact(sc, grid_cm=COMPACT["grid_cm"], colour=COMPACT["colour"], uv=COMPACT["uv"]):
    """Round the stored numbers of every static shape so the scene packs smaller; nothing is removed and the size in memory stays.
    A texture coordinate never moves by more than a quarter of a texel (the original buildings' helper wrote the method,
    nfl2k5_board_kit_parts.py)."""
    n = 0
    for s in sc.shapes:
        if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32 or s.stride(0) != 12 or s.stride(1) != 10:
            continue
        p = np.frombuffer(s.streams[0], "<f4").astype(np.float64)
        s.streams[0] = (np.round(p / grid_cm) * grid_cm + 0.0).astype("<f4").tobytes()
        a = np.frombuffer(s.streams[1], np.uint8).reshape(-1, 10).copy()
        c = a[:, :3].astype(np.int64)
        a[:, :3] = np.minimum((c + colour // 2) // colour * colour, 255)
        su, sv = (abs(x) for x in struct.unpack_from("<2f", s.record, 0x30))
        side = [sc.textures[t] for t in {sc.materials[x.material].texture for x in s.submeshes} - {None}]
        wide, high = max((t.width for t in side), default=8), max((t.height for t in side), default=8)
        w = a[:, 4:8].copy().view("<i2").astype(np.int64)
        for k, texels in ((0, su * wide), (1, sv * high)):
            q = uv
            while q > 1 and texels * q / 32767.0 > 0.5:              # rounding moves a point by half a step at most
                q //= 2
            w[:, k] = np.clip(np.round(w[:, k] / q) * q, -32767, 32767)
        a[:, 4:8] = w.astype("<i2").view(np.uint8).reshape(-1, 4)
        s.streams[1] = a.tobytes()
        n += 1
    return n


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The Highmark stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "hm_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "hm_digits", tmpl_shape)
    digits2 = sm.extract(sc, sc.shapes, lambda n: n in CLOCK_SLOTS, "hm_digits2", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    names = {s.name for s in sc.shapes}
    sc.nodes = [n for n in sc.nodes if n.shape_name in names]
    for shp in (yard, digits, digits2):
        if shp is not None:
            sc.shapes.append(shp)
            sc.nodes.append(sb.node_for(tmpl_node, shp.name, shp.name))
    tex = _textures(venue, tod, weather)
    tex_index = {}
    for key, rgba in tex.items():
        sc.textures.append(sb.p8_texture(tex_tmpl, rgba, palette_cap=TEXTURE_COLOURS.get(key, 256 if key.startswith("env_") else 48)))
        tex_index[key] = len(sc.textures) - 1
    for name, (key, cls) in MATERIALS.items():
        tmpl = sm._template_material(sc, cls)
        sc.materials.append(sb.Material(bytearray(tmpl.record), name, tex_index[key], None))
    mat_ix = {m.name: i for i, m in enumerate(sc.materials)}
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
            occ = canopy_occlusion(P[idxs] / 100.0, model) if mesh.name.startswith("hm_bowl") else None
            C[idxs] = light(mat, P[idxs] / 100.0, N[idxs], tod, weather, outside=mat in OUTSIDE, occlusion=occ)
            subs.append((mat_ix[mat], sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(strips))))
        shape = sb.static_shape(tmpl_shape, mesh.name, [tuple(p) for p in P], [tuple(x) for x in C],
                                [tuple(u) for u in UV], subs)
        sc.shapes.append(shape)
        sc.nodes.append(sb.node_for(tmpl_node, mesh.name, mesh.name))
    for s in sc.shapes:
        if s.name.startswith("banners_"):
            sm.adjust_banners(s, model)
            fold_banners(s)
    if digits is not None:
        adjust_digits(digits, sc, model, 1)
    if digits2 is not None:
        adjust_digits(digits2, sc, model, -1)
    lights = model.light_points
    glows = [m for m in sc.markers if m.name.startswith("marker_light")]
    for i, m in enumerate(glows):
        p = lights[int(round(i * len(lights) / max(1, len(glows)))) % len(lights)]
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
        # 0x7F210 registers a light glow at every marker whose name holds "light", and the glow sprites draw through
        # the canopy: lab 1 (2026-09-25, PROVED IN GAME) showed a ring of them over the roof in the exterior shots, as
        # u6's lab 1 did at SoFi. The markers keep their records and positions but not the word (u6's fix).
        m.name = m.name.replace("marker_light", "marker_lamp")
    flares = [m for m in sc.markers if "flare" in m.name]
    for m, p in zip(flares, flare_points(model)):
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
    for m, p in zip([m for m in sc.markers if m.name.startswith("jumboMarker")], model.markers["jumbo"]):
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
    for m in sc.markers:
        if m.name.startswith("nosebleed"):
            mm.place_cutaway(m.record, model.nosebleed)         # b778 sd2: the crowd cutaway's point and yaw
    used = {sm_.material for s in sc.shapes for sm_ in s.submeshes}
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
    for i in sorted({m.texture for m in sc.materials if m.name.startswith("digit_") and m.texture is not None}):
        sc.textures[i] = sb.p8_texture(sc.textures[i], sm.colon_cell(sm.colon_part(retail_bundle)))
    for s in sc.shapes:
        for sm_ in s.submeshes:
            struct.pack_into("<H", sm_.record, 0, remap_m[sm_.material])
    compact(sc)
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its cityscape collapsed (the surroundings live in the stadium scene),
    its stadium scene replaced by the Highmark model and its intro cameras rewritten when ``cameras`` gives the shots.
    The stretch from the cityscape to the end of the cameras keeps its length, so the bundle keeps its size."""
    ml = sm._ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    cam_chunk, cam_dec = mm._cameras_chunk(retail_bundle)
    sb.require(cam_chunk.offset == st.offset + 32 + st.stored_size, "intro cameras do not follow the stadium chunk")
    city = scenes["cityscape"]
    sb.require(city.offset + 32 + city.stored_size == st.offset, "the cityscape does not precede the stadium chunk")
    csc, _c = sm.cityscape_scene(retail_bundle)
    cdec, csys, cvid = sb.serialize(csc)
    cspan = sm._chunk_span(retail_bundle, city)
    c_out, city_info = sb.compressed_chunk("SCNE", cdec, csys, cvid, stream_tag=struct.unpack_from("<I", cspan, 36)[0],
                                           offset_bits=cspan[40])
    start = city.offset
    end = cam_chunk.offset + 32 + cam_chunk.stored_size
    cam_span = sm._chunk_span(retail_bundle, cam_chunk)
    if cameras is not None:
        new_cam = sm.write_cameras(cam_dec, cameras)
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
    room = end - start - len(c_out) - len(cam_out) - 32
    room -= room % 16
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, sm._chunk_span(retail_bundle, st), stored=room)
    stretch = c_out + chunk + cam_out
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
    return out, dict(info, shapes=len(sc.shapes), materials=len(sc.materials), textures=len(sc.textures),
                     markers=len(sc.markers), stretch=[start, end], cityscape=city_info,
                     retail_system=st.system_bytes, retail_video=st.video_bytes,
                     vertices=sum(s.vertex_count for s in sc.shapes))


# ------------------------------------------------------------------------------------------------ the field

#: The field (natural grass: Kentucky bluegrass on a heated base, Wikipedia "Highmark Stadium"): the retail s03 field is
#: turf, one flat colour quad between the goal lines. The model paints the bluegrass mown in 5-yard bands (u runs along
#: the field once the quad's UVs are remapped, in place), the grass outside the field of play, and the Bills' 2026 end
#: zones and midfield from the league project's art (the u1 BUF venue folder: red end zones with the white BILLS wordmark,
#: the AFC and NFL marks; the charging buffalo at midfield), composited over clean grass. The surface word stays turf
#: (main, 2026-09-25: the grass word needs the divots chunk; proposed separately).
FIELD_ART = ART_DIR / "field"
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
ENDZONE_TEXTURES = ("endzone_N_L", "endzone_N_M", "endzone_N_R")
#: the art root's keys: the north end's panels (endzone_N_*), the south end's (endzone_S_*, optional: the league project's
#: 2026 end-line stencils differ by end, k2 from the week 2 photos: IT TAKES ALL OF US north (photo 025), CHOOSE LOVE
#: south (photo 019)) and the midfield mark. The art keys name the real ends (north is +z here), not the retail
#: materials: the retail s03 field lays its endzone_N_* panels at the south end (-z) and its endzone_S_* panels at the
#: north, both on the same three textures (PROVED OFFLINE from the nine retail fields), so ``paint_field`` places each
#: end's art by the panels' positions.
SOUTH_ENDZONE = ("endzone_S_L", "endzone_S_M", "endzone_S_R")
TEAM_FIELD = ("endzone_N_L", "endzone_N_M", "endzone_N_R", "center_logo", "numbers") + SOUTH_ENDZONE


def _weather_look(rgba, weather):
    """Rain darkens and cools the grass; snow lays a thin white cover (DESIGN; the retail snow fields whiten the same
    way)."""
    a = rgba.astype(np.float32)
    if weather == "r":
        a[..., :3] = a[..., :3] * np.array([0.84, 0.88, 0.94])
    elif weather == "s":
        a[..., :3] = a[..., :3] * 0.55 + np.array([214.0, 220.0, 226.0]) * 0.45
    return np.clip(a, 0, 255).astype(np.uint8)


def remap_grass_uv(out, rec):
    """The turf quad between the goal lines: u from 0 at the north goal line to 1 at the south (retail: 0.5 to 1), in
    place, inside the shape's own UV constant; returns the vertices changed."""
    g = sm._field_shape(rec, "A_grass_color")
    st0, st1 = sm._stream(g, 0), sm._stream(g, 1)
    su, sv, ou, ov = struct.unpack_from("<4f", out, g["record_offset"] + 0x30)
    changed = 0
    for i in sm._submesh_vertices(rec, out, g, GRASS_MATERIAL):
        _x, _y, z = struct.unpack_from("<3f", out, st0["offset"] + st0["stride"] * i)
        u = min(1.0, max(0.0, (45.72 - z / 100.0) / 91.44))
        q = int(round((u - ou) / su * 32767.0))
        sb.require(-32767 <= q <= 32767, "the grass UV constant cannot hold the remap")
        struct.pack_into("<h", out, st1["offset"] + st1["stride"] * i + 4, q)
        changed += 1
    return changed


def team_field_art(art_root):
    """{material: RGBA} of the Bills' field art in a league art root (``<root>/<team dir>/venue`` for prefix s03), or
    {} when the root has none."""
    if not art_root:
        return {}
    from . import nfl2k5_modern_venues_2026 as mv
    art = mv.load_art(art_root)
    venue = art["venues"].get(VENUE)
    if venue is None:
        return {}
    return {item["key"]: np.asarray(item["rgba"]) for item in venue["items"]
            if item.get("scene") == "field" and item.get("key") in TEAM_FIELD}


def paint_field(decoded, rec, system, weather, *, team=None, cap=256, half=False):
    """The Highmark field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "hm_grass.png")
    outside = _rgba(FIELD_ART / "hm_grass_outside.png")
    for mat, art in ((GRASS_MATERIAL, grass), (OUTSIDE_MATERIAL, outside)):
        row = rows[mat]
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, _weather_look(a, weather), maximum=cap)
    clean = np.array(np.median(grass.reshape(-1, 4), axis=0), np.float32)

    def over_grass(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    team = dict(team or {})
    split = any(k in team for k in SOUTH_ENDZONE)
    detail = sm._half_detail if half else (lambda a: a)
    for mat, art in team.items():
        if mat in SOUTH_ENDZONE or (split and mat in ENDZONE_TEXTURES):
            continue
        row = rows[mat]
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        if mat in ENDZONE_TEXTURES:
            a = over_grass(a)
        ml.write_p8(out, system, row, a if mat == "numbers" else detail(
            _weather_look(a, weather) if mat in ENDZONE_TEXTURES else a), maximum=cap)
    if split:
        split_endzones(out, rec, system, team, over_grass, weather, cap, detail=detail)
    remap_grass_uv(out, rec)
    if "center_logo" in team:
        from . import nfl2k5_midfield_centre as midfield_centre
        midfield_centre.place(out, rec, VENUE)      # b81: the measured 2026 size
    return bytes(out)


def split_endzones(out, rec, system, team, over_grass, weather, cap, detail=lambda a: a):
    """Each end its own art on the retail panels' shared textures (u6's method at SoFi): every panel texture carries
    one end's art in its top half and the other end's in its bottom half, each panel's V (0 at the end line, 1 at the
    goal line) is squeezed into its half, half a texel in from the seam. The north art (endzone_N_*) goes on the panels
    that lie at +z, the south art (endzone_S_*, the north art where a part is missing) on those at -z."""
    ml = sm._ml()
    rows = ml.texture_rows(rec)
    g = sm._field_shape(rec, "A_grass_color")
    st0, st1 = sm._stream(g, 0), sm._stream(g, 1)
    _su, sv, _ou, ov = struct.unpack_from("<4f", out, g["record_offset"] + 0x30)
    for part in "LMR":
        mats = (f"endzone_N_{part}", f"endzone_S_{part}")
        north_art = team.get(f"endzone_N_{part}")
        south_art = team.get(f"endzone_S_{part}", north_art)
        if north_art is None:
            north_art = south_art
        sb.require(north_art is not None, f"the {part} end-zone panels have no art")
        row = rows[mats[0]]
        sb.require(rows[mats[1]]["index"] == row["index"], "the two ends' panels no longer share a texture")
        width, height = int(row["width"]), int(row["height"])
        half = height // 2
        ends = []
        for mat in mats:
            idx = sm._submesh_vertices(rec, out, g, mat)
            z = float(np.mean([struct.unpack_from("<3f", out, st0["offset"] + st0["stride"] * i)[2] for i in idx]))
            ends.append((mat, idx, north_art if z > 0 else south_art))
        sb.require(len({art is north_art for _m, _i, art in ends}) == 2 or north_art is south_art,
                   "the two ends' panels do not lie at the two ends")
        halves = []
        for _mat, _idx, art in ends:
            a = sm._resample(art, width, half) if art.shape[:2] != (half, width) else art
            halves.append(detail(_weather_look(over_grass(a), weather)))
        ml.write_p8(out, system, row, np.vstack(halves), maximum=cap)
        pad = 0.5 / height
        for k, (_mat, idx, _art) in enumerate(ends):
            v0, v1 = k * 0.5 + pad, (k + 1) * 0.5 - pad
            for i in idx:
                at = st1["offset"] + st1["stride"] * i + 6
                v = min(1.0, max(0.0, round(struct.unpack_from("<h", out, at)[0] / 32767.0 * sv + ov, 3)))
                q = int(round((v0 + (v1 - v0) * v - ov) / sv * 32767.0))
                sb.require(-32767 <= q <= 32767, "the end-zone UV constant cannot hold the split")
                struct.pack_into("<h", out, at, q)


# ------------------------------------------------------------------------------------------------ intro cameras

#: The components each retail s03 intro camera's channel carries (PROVED OFFLINE from the nine retail intro_cameras
#: scenes, identical in all nine): camera 1 animates x, z and pitch in three segments and y and yaw in two (so, in
#: u6's writer, it holds its start); camera 2 has no pitch (it plays level); camera 3 has no z (it plays on z = 0);
#: camera 5 moves only its yaw. A component a channel lacks plays as 0 (u6, labs 2 and 3).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"}, {"x", "y", "pitch", "yaw"},
                             {"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the Highmark flyover, one shot per retail camera, each wanting 0 wherever its camera carries nothing.
#: 1 (a still: its channels have several segments): the exterior from the south-west, over the plaza, the west facade's
#: wordmark and the canopy; 2 (level: no pitch): a pan across the east stands from in front of the west 300 level;
#: 3 (on z = 0): the bowl from above the west side at midfield, turning from the east stands to the north board;
#: 4 (every component): the approach from the south, over the parking and the facade, onto the roof and into the bowl;
#: 5 (yaw only): field level in the south end zone, turning across the north end and its board.
_EXTERIOR = dict(eye=(190.0, 90.0, -250.0), target=(0.0, 28.0, 5.0), fov=34.0, rates={})
_PAN_EAST = dict(eye=(71.0, 33.0, 20.0), target=(-60.0, 26.0, 0.0), fov=40.0, rates=dict(z=-2.0, yaw=2.5))
_BOWL_ABOVE = dict(eye=(60.0, 72.0, 0.0), target=(-30.0, 0.0, -20.0), fov=44.0, rates=dict(pitch=1.5, yaw=4.0))
_APPROACH = dict(eye=(20.0, 120.0, -360.0), target=(0.0, 25.0, 0.0), fov=36.0, rates=dict(y=-3.0, z=14.0, pitch=-1.0))
_FIELD_NORTH = dict(eye=(15.0, 3.0, -48.0), target=(8.0, 26.0, 110.0), fov=44.0, rates=dict(yaw=-3.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
HM_MOVES = [
    dict(at=4, x=2.5, y=2.5, yaw=2),
    dict(at=4, yaw=4),
    dict(at=4, pitch=1.4, yaw=-5.21),
    dict(at=4, x=5, y=5, z=5, yaw=2.19),
    dict(at=4, yaw=4),
]
HM_SHOTS = mm.with_moves([_EXTERIOR, _PAN_EAST, _BOWL_ABOVE, _APPROACH, _FIELD_NORTH], HM_MOVES)


def highmark_shots():
    out = []
    for s, present in zip(HM_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=highmark_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s03 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s03 bundles, each checked against its pinned SHA-256."""
    ml = sm._ml()
    out = {}
    with ml._outer_image()(str(source)) as archive:
        for name, pin in _venue_pins().items():
            e = _entry(archive, pin)
            data = archive.read(e.virtual_offset, e.size)
            sb.require(sha(data) == pin["retail_sha256"], f"{name}: the source bundle is not retail")
            out[name] = data
    return out


def stretch(bundle):
    """(start, end) of the Highmark stretch: from the cityscape chunk to the end of the intro cameras."""
    ml = sm._ml()
    scenes = ml.bundle_scenes(bundle)
    cam, _dec = mm._cameras_chunk(bundle)
    return scenes["cityscape"].offset, cam.offset + 32 + cam.stored_size


def build_all(source, *, workers=None, progress=None, names=None):
    """{name: (retail bundle, model bundle, info)} for the nine bundles (or ``names``), compiled in parallel."""
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)]) for n in (names or VARIANTS)],
                                         workers=workers,
                                         progress=progress, label="Highmark Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field span

#: the field's palette ladder (the Bills' red end zones and the charging buffalo compress worse than the retail turf)
#: the field's fitting ladder (u6's): the marks at full detail down to 64 colours, then at half detail from 256 colours
#: down, then full detail at the fewest colours. The snow fields have the smallest spans (s03ds: 91,968 bytes), and the
#: two ends' own end-line stencils (k2, 2026-09-25) cost a little more than one shared end zone.
FIELD_LADDER = ([(False, c) for c in (256, 128, 96, 64)] + [(True, c) for c in (256, 128, 96, 64, 48, 32)]
                + [(False, c) for c in (48, 32)])
#: the first pass tries only rungs estimated under 0.93 of the span (measured 2026-09-25: s03dd's full 256 at 0.947
#: missed, its 128 at 0.888 fit; s03ds's full 128 at 1.014 came out 1.095, its half-detail 64 at 0.888 fit)
FIELD_SKIP_FIRST = 0.93


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle: the Highmark field, graded by Modern colour when
    its settings are given (painted before the grade and compressed once, as SoFi, MetLife and the 2026 venue art do),
    stepping the written textures down a palette ladder when the span misses."""
    ml = sm._ml()
    tx = ml._tools()[0]
    chunk = ml.bundle_scenes(bundle)["field"]
    span = ml.scene_span(bundle, chunk)
    weather = name[4]
    attempts = []
    base_rec, base_dec = ml._scene(bundle, chunk)
    import zlib
    estimates = {}
    for half, cap in FIELD_LADDER:
        if half and not team:
            continue                    # half detail only redraws the team marks
        painted = paint_field(base_dec, base_rec, chunk.system_bytes, weather, team=team, cap=cap, half=half)
        estimates[(half, cap)] = int(len(zlib.compress(painted, 9)) * sm.FIELD_ZLIB_RATIO)
    # two passes: first the rungs the estimate gives a real chance (the Highmark fields' VC-LZ streams run 6 to 10 percent
    # over u6's estimate: each failed try costs the optimal encoder a minute or two), then u6's wider margin
    order = [(r, FIELD_SKIP_FIRST) for r in estimates] + [(r, sm.FIELD_SKIP_OVER) for r in estimates]
    tried = set()
    for (half, cap), margin in order:
        rung = f"{cap} colours{' (half detail)' if half else ''}"
        if (half, cap) in tried:
            continue
        estimate = estimates[(half, cap)]
        if estimate > chunk.stored_size * margin:
            if margin == sm.FIELD_SKIP_OVER:
                attempts.append(f"{rung}: skipped, estimated {estimate} bytes")
            continue
        tried.add((half, cap))
        try:
            if colour_settings is not None:
                from . import nfl2k5_modern_color as colour

                def painter(sp, ch, cap=cap, half=half):
                    rec, dec = ml._scene(sp, ch)
                    return paint_field(dec, rec, ch.system_bytes, weather, team=team, cap=cap, half=half), {}
                after, detail = colour.modern_field_scene(span, outer_index=outer_index, settings=colour_settings,
                                                          painter=painter)
            else:
                rec, dec = ml._scene(bundle, chunk)
                after, detail = ml.fit_span(span, paint_field(dec, rec, chunk.system_bytes, weather, team=team, cap=cap,
                                                              half=half))
            sb.require(len(after) == len(span), f"{name}: the field escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               team_art=sorted(team or {}),
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{rung}: {exc}")
    raise sb.ScneBuildError(f"{name}: the Highmark field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_highmark_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_highmark_receipt/v1"
BUILD_CAPTION = "Highmark Stadium for the Bills (experimental)"
HELP_TEXT = (
    "The Buffalo Bills' new Highmark Stadium (opened 2026), built as a new model for Bills home games in every time "
    "of day and weather: the steep stacked bowl measured section by section from the opening season's photos, the canopy over the stands with its "
    "floodlights and blue LED lines, the two end-zone video boards with the live feed and the Highmark Stadium signs, "
    "the silver facade with the north portal, the parking and the old stadium's cleared site, and a new pregame flyover "
    "with exterior passes. The field is bluegrass mown in 5-yard bands with the 2026 venue art's Bills end zones (each end "
    "its own when the art carries a south set) and "
    "midfield when that option is on. The row reads Highmark Stadium, Orchard Park, NY; the field stays open to rain "
    "and snow. The 2026 venue art leaves the Bills' packages to it. Off in every preset; appearance in game is "
    "unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Highmark Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Highmark Stadium pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile the nine stretches from a retail source and pin them (the field depends on the art root
    and the Modern colour settings, so the receipt records it instead)."""
    built = build_all(source, progress=progress)
    bundles = []
    for name in VARIANTS:
        retail, model, info = built[name]
        start, end = stretch(retail)
        bundles.append(dict(name=name, size=len(retail), offset=start, length=end - start,
                            retail_sha256=sha(retail[start:end]), model_sha256=sha(model[start:end]),
                            system=info["system"], video=info["video"], scratch=info["scratch"], shapes=info["shapes"],
                            vertices=info["vertices"]))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, bundles=bundles, source_note="compiled from the retail archive")
    Path(out_path).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return doc


def _pin(name):
    return next(p for p in model_pins()["bundles"] if p["name"] == name)


def bundle_state(archive, name, *, fan_receipt=None):
    """retail / applied / foreign for the Highmark stretch of one of the nine bundles."""
    pin = _pin(name)
    e = _entry(archive, _venue_pins()[name])
    if e.size != pin["size"]:
        from . import nfl2k5_stadium_room as room    # b81: the last stadium step's full-size scene
        return room.bundle_state(archive, e, name, fan_receipt=fan_receipt) or "foreign"
    have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
    from . import nfl2k5_model_fan_art as fans
    if fans.applied(have, pin, fan_receipt):
        return "applied"
    if have == pin["model_sha256"]:
        return "applied"
    return "retail" if have == pin["retail_sha256"] else "foreign"


def receipt_path(source):
    return Path(str(source) + ".highmark.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Highmark Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s03 row."""
    from . import nfl2k5_highmark_venue as hv
    ml = sm._ml()
    states = set()
    from . import nfl2k5_model_fan_art as fans
    fan_rows = fans.receipt_rows(source, read_receipt(source))
    with ml._outer_image()(str(source)) as archive:
        for name in VARIANTS:
            try:
                states.add(bundle_state(archive, name, fan_receipt=fan_rows.get(name, {}).get("fan_art")))
            except (sb.ScneBuildError, ValueError):
                return "foreign"
        entry = archive.entries[hv.ROST_OUTER_INDEX]
        row = hv.rost_state(archive.read(entry.virtual_offset, entry.size))
    if "foreign" in states or row == "foreign":
        return "foreign"
    if states == {"applied"} and row == "applied":
        return "applied"
    if states == {"retail"} and row == "retail":
        return "retail"
    return "mixed"


status = image_status


def verify(source, *, enabled=True):
    state = image_status(source)
    sb.require(state == ("applied" if enabled else "retail"), f"Highmark Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_highmark")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Highmark)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Bills stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=highmark_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_highmark")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s03 to it): the Highmark field, stadium,
    cameras and collapsed cityscape of the nine bundles, and the s03 row. The retail bundles come from
    ``retail_source``; the image's own bundles keep every other chunk (Modern colour's normal map and tint word). With
    Modern colour on, the field is composed before the colour grade and compressed once, and the colour receipt is
    updated so Modern colour still recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Bills end zones
    and midfield go onto the new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_highmark_venue as hv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Highmark Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Highmark Stadium needs retail Bills packages (found {state})")
    try:
        colour_receipt = colour.read_image_receipt(target)
    except (OSError, ValueError):
        colour_receipt = None
    settings = colour_receipt.get("settings") if colour_receipt else None
    colour_before = sm._colour_states(target, colour_receipt) if colour_receipt else None
    retail = read_retail(retail_source)
    pins = _venue_pins()
    team = team_field_art(art_root) if art_root else {}
    current = {}
    with ml._outer_image()(str(target)) as archive:
        for name in VARIANTS:
            e = _entry(archive, pins[name])
            data = archive.read(e.virtual_offset, e.size)
            chunk = ml.bundle_scenes(retail[name])["field"]
            have = sha(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
            graded = ((colour_receipt or {}).get("bundle_pins", {}).get(name, {}).get("sites") or [])
            ok = have == sha(ml.scene_span(retail[name], chunk)) or any(
                s_.get("kind") == "field" and s_.get("applied") == have for s_ in graded)
            sb.require(ok, f"{name}: the field is neither retail nor Modern colour's; another option wrote it")
            current[name] = data
    jobs = [(n, retail[n], current[n], settings, pins[n]["outer"], team or None, retail[dry_of(n)]) for n in VARIANTS]
    receipt = dict(schema=RECEIPT_SCHEMA, label=LABEL, runtime_witnessed=False, colour=settings is not None, bundles={},
                   team_art=sorted(team), art_root=str(art_root) if art_root else None)
    new_colour = deepcopy(colour_receipt) if colour_receipt else None
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Highmark Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Highmark bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = hv.apply_rost(archive)
    if new_colour is not None:
        new_colour["highmark"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Highmark Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Highmark Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Highmark Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_highmark_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Highmark stretches, fields and row into a built disc")
    a.add_argument("disc"); a.add_argument("--source", required=True); a.add_argument("--art-root", default=None)
    st_ = sub.add_parser("status"); st_.add_argument("source")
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
    if args.command == "build-dir":
        out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
        team = team_field_art(args.art_root) if args.art_root else None
        info = {}
        for name in args.names or VARIANTS:
            data = (Path(args.retail_dir) / name).read_bytes()
            _n, model, i = _compile((name, data, (Path(args.retail_dir) / dry_of(name)).read_bytes()))
            field, finfo = field_span(data, name, team=team)
            chunk = sm._ml().bundle_scenes(data)["field"]
            model = model[:chunk.offset] + field + model[chunk.offset + len(field):]
            (out / name).write_bytes(model)
            info[name] = dict({k: v for k, v in i.items() if k != "cityscape"}, field=finfo)
            print(name, "decoded", i["system"] + i["video"], "retail", i["retail_system"] + i["retail_video"],
                  "stored", i["stored"], "vertices", i["vertices"], "field cap", finfo["palette_cap"], flush=True)
        (out / "build.json").write_text(json.dumps(info, indent=1, default=str) + "\n", newline="\n")
        return 0
    receipt = apply_lab_disc(args.disc, args.source, art_root=args.art_root, progress=say)
    Path(str(args.disc) + ".st-highmark.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST_HIGHMARK_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
