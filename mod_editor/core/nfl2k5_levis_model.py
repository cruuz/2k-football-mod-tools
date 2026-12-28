"""Levi's Stadium model (experimental): the San Francisco 49ers' Levi's Stadium (Santa Clara, opened 2014; the 2025
renovation's 4K video boards) built from scratch as the stadium scene of venue record s25 (retail San Francisco Park),
all nine bundles (day, afternoon, night; dry, rain, snow).

Job st2 (2026-09-25), on u5's builder, u6's SoFi methods and st's Highmark Stadium model. References (the Wikipedia
article, OpenStreetMap, the Commons photos 2014 to 2026, the 2025 board facts from ANC and the trade press, the seating
guides for the benches) are cited in the st2 report. The scene:

* the open-air bowl in its four different stacks: west, the 100 level and the 200 level in front of the suite tower;
  east, the 100 level, the LED ribbon, the 200 level with the loge glass over it and the steep upper deck with the
  light truss on its rim; the two ends, the 100 and 200 levels and a short upper tier; crowd billboards in the retail
  convention, cut at every aisle (u6's method), on 49ers-red seats;
* the suite tower along the west sideline: the club level's glass, four suite levels with their balconies, the teal
  press level leaning out, the roof with its solar panels and green roof, and the light truss along its front edge;
* the two end-zone video boards (the 2025 4K boards: 9,120 x 2,400 pixels at the north end, 39 million pixels for the
  pair, so the south board is narrower) on the ``jumbo_tron`` material the game draws its live feed into (a crop of the
  feed at the picture's own aspect, never stretched) between their stat panels, standing on steel legs over the end
  stands with the LEVI'S STADIUM sign (plain type) on top;
* the facade on the OpenStreetMap outline: the tower's grey precast west face with its windows and the LEVI'S STADIUM
  name, and round the east side and the ends the concourse base under the open white steel frame;
* outside: the plaza, the parking lots, Tasman Drive, the light rail and the San Tomas Aquino Creek from OpenStreetMap,
  the neighbours, and the dry brown hills of the Diablo Range on the horizon;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes (moved onto the boards' stat panels), the markers and the materials the
  executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x plan east; y up from the field; z along, +z the south end zone toward azimuth
151.85 degrees: Highmark's handedness turned 180 degrees, so the suite tower, the press box and the 49ers' bench are on
-x, where every retail stadium keeps the home sideline props and s25 its press box) and centimetres in the game.
EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
"""
from __future__ import annotations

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
from . import nfl2k5_official_marks as official
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_levis_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_levis_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s25"
VENUES = (VENUE,)
#: the plazas and the concourse gates sit a little above the field (DESIGN from the 2014 exterior photos)
GRADE = 2.0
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


# ------------------------------------------------------------------------------------------------ the plan loop

class LoopPoint(mm.LoopPoint):
    """mm.LoopPoint plus the four side weights (west, east, north, south; they sum to 1)."""
    __slots__ = ("w",)


def side_weights(nx, nz):
    """The four sides in this frame: east +x, west -x, south +z, north -z."""
    return dict(E=math.pow(max(nx, 0.0), 2), W=math.pow(max(-nx, 0.0), 2), S=math.pow(max(nz, 0.0), 2),
                N=math.pow(max(-nz, 0.0), 2))


# ------------------------------------------------------------------------------------------------ the measured rays

#: b81: the bowl measured on four solved pictures of the empty stadium (Commons, dllu, 2020-10-03: from the south stand, the
#: south-east, the east and the west side; the field's lines land within 0.5 to 3 px at 2,400 px, points seen on two pictures
#: agree within 0.2 to 2 m). Every ray is (front x, front z, back x, back z, aisle): a tier's first and last row in plan, for the
#: half with z >= 0; the other half mirrors it. The real side walls stand 39.4 m (east) and 41 m (west) off the middle; the
#: game's east props need 45.6 m, so the east 100 level gives up its first metres and everything behind it stands where it is.
LOWER_E = ((45.6, 5.1, 67.1, 5.7, 1), (45.6, 12.0, 66.8, 12.2, 1), (45.6, 19.0, 66.5, 18.0, 0), (45.6, 27.2, 66.0, 26.4, 1),
           (45.4, 35.7, 65.2, 37.2, 1), (43.6, 43.5, 63.0, 50.5, 1), (39.8, 54.5, 60.2, 59.0, 1), (36.6, 62.0, 57.6, 75.6, 1))
LOWER_W = ((-41.8, 4.6, -67.5, 5.0, 1), (-41.8, 12.2, -67.3, 12.2, 1), (-41.8, 22.4, -66.7, 22.4, 1), (-41.8, 32.1, -66.0, 35.2, 1),
           (-40.6, 39.3, -64.5, 46.2, 1), (-37.6, 50.2, -61.5, 56.0, 1), (-34.8, 59.5, -60.0, 73.8, 1))
#: the ends, east to west, z from the end wall (the row before the first and after the last is the corner's)
LOWER_END = ((30.5, -2.4, 46.0, 21.0, 1), (25.3, 0.0, 32.4, 28.0, 1), (18.9, 0.0, 19.0, 29.6, 1), (6.5, 0.0, 6.6, 29.8, 1),
             (-6.5, 0.0, -6.6, 29.8, 1), (-18.9, 0.0, -19.0, 29.6, 1), (-24.8, 0.0, -31.6, 28.0, 1), (-29.0, -2.4, -46.2, 18.6, 1))
#: the 200 level round the east side and the ends, from midfield to its open end beside the suite tower
CLUB_E = ((66.6, 0.0, 87.0, 0.0, 0), (66.6, 4.8, 87.0, 5.0, 1), (66.5, 13.6, 87.0, 14.7, 1), (66.2, 21.6, 87.0, 24.0, 1),
          (65.6, 30.0, 86.8, 33.5, 1), (65.0, 37.7, 86.3, 41.4, 1), (62.6, 49.0, 81.4, 53.7, 1), (58.4, 62.5, 77.0, 68.1, 1),
          (53.4, 73.0, 69.7, 79.6, 1), (45.0, 81.8, 58.5, 93.0, 1), (34.0, 90.0, 43.5, 104.0, 1), (18.6, 91.0, 21.7, 108.5, 1),
          (6.4, 91.2, 6.8, 109.0, 1), (-6.4, 91.4, -7.4, 109.6, 1), (-19.0, 91.8, -22.4, 110.6, 1), (-34.1, 92.6, -40.9, 111.6, 1))
#: the loge rows over the suites' glass, the same way round
LOGE_E = ((85.0, 0.0, 91.5, 0.0, 1), (85.0, 13.3, 91.5, 13.8, 1), (85.0, 27.0, 91.5, 28.0, 1), (84.5, 41.0, 90.8, 43.2, 1),
          (79.6, 53.0, 86.0, 55.6, 1), (75.2, 67.4, 81.2, 70.6, 1), (68.2, 78.4, 73.4, 82.8, 1), (57.0, 91.4, 61.4, 97.0, 1),
          (42.5, 102.2, 45.2, 108.6, 1), (21.6, 106.6, 22.6, 113.4, 1), (0.0, 107.0, 0.0, 113.8, 1), (-19.8, 107.2, -21.0, 114.0, 1),
          (-39.0, 107.4, -41.2, 114.2, 1))
#: the 300 level: the east side and its two returns, ending over the ends' corners
UPPER_E = ((87.0, 0.0, 109.5, 0.0, 1), (87.0, 12.2, 109.4, 12.6, 1), (86.9, 26.1, 109.3, 27.2, 1),
           (86.6, 38.1, 109.0, 42.4, 1), (84.8, 51.4, 107.5, 58.3, 1), (81.2, 63.6, 103.4, 70.1, 1), (77.6, 77.6, 99.0, 84.7, 1),
           (72.6, 89.0, 91.6, 102.0, 1), (66.7, 95.1, 84.2, 106.4, 1), (56.4, 104.0, 70.1, 117.7, 1), (46.8, 110.0, 57.0, 125.6, 1), (40.3, 114.0, 47.9, 131.8, 1))
#: the west 200 level in front of the suite tower
CLUB_W = ((-66.2, 0.0, -76.0, 0.0, 0), (-66.2, 5.4, -76.0, 5.6, 1), (-66.0, 16.4, -75.8, 17.4, 1), (-65.0, 26.6, -75.0, 28.4, 1),
          (-63.8, 34.8, -73.8, 37.2, 1), (-62.2, 43.6, -72.0, 46.6, 1), (-59.8, 54.0, -69.4, 57.6, 1), (-58.0, 63.4, -67.6, 67.6, 1),
          (-56.3, 74.0, -65.8, 78.2, 1))


# ------------------------------------------------------------------------------------------------ parameters

PARAMS = dict(
    loop=dict(xe=45.6, xw=41.8, zs=70.0, zn=65.8),
    wall=dict(height=1.9, parapet=2.6),
    #: heights of every tier's first and last row over the field, its rows, how much of the rise the front rows lose (the
    #: 100 level is a shallow bowl) and the gap between its front and its first row
    lower=dict(y0=2.9, y1=11.4, rows=28, bend=0.35, d0=0.7),
    club=dict(y0=15.7, y1=24.0, rows=22, bend=0.10, d0=0.5, fascia=(14.1, 15.25)),
    club_w=dict(y0=15.6, y1=20.2, rows=10, bend=0.0, d0=0.5, fascia=(14.0, 15.15)),
    loge=dict(y0=29.4, y1=33.0, rows=8, bend=0.0, d0=0.4, fascia=(28.0, 29.0)),
    upper=dict(y0=35.8, y1=50.0, rows=28, bend=0.08, d0=0.4, fascia=(34.4, 35.4), back_wall=1.3),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    #: the suite tower on the same pictures: its face 65 m off the middle at the lowest suite, a metre further in at the top,
    #: 160 m long; three suite levels, the thin red band, the press glass, the tall red band; the lamps on its edge and the
    #: solar canopy over the roof garden behind them
    tower=dict(z=80.0, x0=-66.0, x1=-64.8, under=24.2, suites=(24.2, 27.6, 31.1), band2=(34.8, 36.5), press=36.5, band1=(40.0, 43.4),
               top=43.6, lamps=45.4, balcony=1.6, rail_h=1.0, canopy=(48.4, 49.0, -76.0, -90.0, 70.0), glass_x=-77.4),
    #: the light trusses (the 2020 pictures): over the 300 level's rim 5 m of white lattice on posts, 98 m either way of midfield,
    #: with the partners' panel under its middle; lamps on the tower's edge
    rails=dict(h=4.0, w=5.0, lamp_h=1.6, y0=54.6, half=97.0, panel=42.0, panel_y=(52.4, 54.6)),
    #: the 2025 boards (ANC: the largest outdoor 4K boards in the NFL, 9,120 x 2,400 pixels, 19.2 m tall at 8 mm). The 2020 board
    #: stood 128.5 m north of midfield, 18.7 m west of the middle, 37.4 m over the field (SOURCED on two solved pictures); the new
    #: ones stand on the same frames (the 2026 World Cup picture); the south one is narrower
    boards=dict(north_w=73.0, south_w=68.0, h=19.2, feed=0.61, offset_x=-17.5, bottom=37.0, z=128.5, depth=2.4, sign_w=30.0,
                sign_h=7.5, leg=1.1, deck_y=36.0),
    #: the west face as fractions of its length from the north (measured on the 2023 picture square to it): stairs, louvred panels,
    #: the glass; the sign's and the banners' middles; the open floors' top round the stands
    #: the open steel (the 2026 pictures): the posts' lean, the floors' heights, the end towers' x, feet, tops and height, the wall
    #: behind the ends' floors, where the name stands on the east rim
    frame=dict(lean=9.0, floors=(19.6, 27.8, 36.0), end_x=(-50.0, -36.0, -22.0, -8.0, 5.0, 17.0, 34.0), end_foot=143.0, end_top=133.0,
               end_y=56.6, end_wall=121.0, sign_z=62.0),
    facade=dict(base=9.4, glass_top=35.0,
                bays=((0.0, 0.06, "stair"), (0.06, 0.30, "panel"), (0.30, 0.355, "stair"), (0.355, 0.65, "glass"), (0.65, 0.705, "stair"),
                      (0.705, 0.94, "panel"), (0.94, 1.0, "stair")), sign_f=0.505, sign_y=35.6, banners=(0.177, 0.825)),
)

#: the players' ways onto the field: the two north corners, one through the south wall, one in the middle of each side
TUNNEL_ROWS = 10


# ------------------------------------------------------------------------------------------------ the model

def _rows_half(rows):
    """The mirrored half of a ray list (z < 0), in the list's own order."""
    return [(fx, -fz, bx, -bz, a) for fx, fz, bx, bz, a in rows]


class Levis(sm.SoFi):
    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        self.meshes, self.markers, self.light_points = {}, {}, []
        zs, zn = p["loop"]["zs"], p["loop"]["zn"]
        end = lambda ze: [(fx, ze + fz, bx, ze + bz, a) for fx, fz, bx, bz, a in LOWER_END]  # noqa: E731
        ring = list(LOWER_E) + end(zs) + list(reversed(LOWER_W)) + _rows_half(LOWER_W) + list(reversed(_rows_half(end(zn)))) + \
            list(reversed(_rows_half(LOWER_E)))
        self.lower_rows = ring + ring[:1]
        self.loop, self.depths, self.aisles = self.rays(self.lower_rows, closed=True)
        q = p["lower"]
        self.lower_profiles = self.profiles(self.depths, q)
        self.secs = [dict(lower=pr) for pr in self.lower_profiles]
        ring = np.array(footprint()["facade"], float)
        self.tower_back = float(ring[:, 0].min())
        self.tower_x, self.tower_y, self.tower_top = p["tower"]["x0"], p["tower"]["under"], p["tower"]["top"]

    # -- rays ---------------------------------------------------------------------------------------------------------
    @staticmethod
    def rays(rows, closed=False):
        """(LoopPoints at the rays' fronts, each looking along its ray; the rays' lengths; the aisles' arc lengths). An open
        tier's two ends count as aisles, so its first and last sections carry a whole seat pattern."""
        pts, depths, s, prev = [], [], 0.0, None
        for fx, fz, bx, bz, _a in rows:
            d = math.dist((fx, fz), (bx, bz))
            nx, nz = (bx - fx) / d, (bz - fz) / d
            s += 0.0 if prev is None else math.dist(prev, (fx, fz))
            prev = (fx, fz)
            lp = LoopPoint(fx, fz, nx, nz, s, nx * nx, nz * nz)
            lp.w = side_weights(nx, nz)
            pts.append(lp)
            depths.append(d)
        aisles = [lp.s for k, (lp, row) in enumerate(zip(pts, rows)) if row[4] or (not closed and k in (0, len(rows) - 1))]
        return pts, depths, aisles

    @staticmethod
    def profiles(depths, q):
        n, out = q["rows"], []
        for d in depths:
            out.append([(q["d0"] + (d - q["d0"]) * k / n,
                         q["y0"] + (q["y1"] - q["y0"]) * ((1 - q["bend"]) * k / n + q["bend"] * k * k / (n * n))) for k in range(n + 1)])
        return out

    def mirrored(self, rows):
        """A whole tier from its half: from the north end round to the south end."""
        half = list(rows)
        return list(reversed(_rows_half(half[1:]))) + half

    def section(self, lp):
        return self.secs[min(range(len(self.loop)), key=lambda i: abs(self.loop[i].s - lp.s))]

    # -- build --------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (held by test_b778_crowd_cutaway)
    CUTAWAY = (45.0, 8.5, 0.00)

    def build(self):
        self._lower()
        self.club = self._tier("club", self.mirrored(CLUB_E), self.p["club"], base=11.4)
        self.club_w = self._tier("clubw", self.mirrored(CLUB_W), self.p["club_w"], base=11.4)
        self.loge = self._tier("loge", self.mirrored(LOGE_E), self.p["loge"], base=24.0)
        self.upper = self._tier("upper", self.mirrored(UPPER_E), self.p["upper"], base=33.0)
        self._between()
        self._tunnels()
        self._end_signs()
        self._tower()
        self._rails()
        self._boards()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._frame()
        self._facade()
        self._exterior()
        self._share_edges()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        self._late_cover()                # last, so that every earlier shape and the light baked for it stay as they are
        return self

    #: the ground in the recess under the north-west corner, between the plaza's edge and the base walls (x, z)
    CORNER_PLAZA = ((-95.4, 92.4), (-91.9, 92.4), (-85.4, 99.0), (-91.6, 105.4), (-95.4, 105.4))

    def _late_cover(self):
        """The plaza's missing corner: the first opening shot looked through it to the sky under the ground."""
        m = Mesh("late_sign_cover")
        self.meshes[m.name] = m
        a, b, c, d, e = ((x, GRADE - 0.04, z) for x, z in self.CORNER_PLAZA)
        for quad in ((a, b, c, d), (a, d, e, e)):
            m.quad("lv_plaza", *quad, *[(p[0] / 20.0, p[2] / 20.0) for p in quad], facing=up)

    def _share_edges(self):
        """Keep a single copy of matching vertices along adjoining grids.
        The three seat bands share lighting and continuous UVs. Other
        materials retain their individual normals and lighting."""
        for m in self.meshes.values():
            seats = {}
            for mat, strips in m.groups.items():
                if mat == "crowd":
                    continue
                seat = mat.startswith("lv_seat_")
                seen = seats if seat else {}
                for strip in strips:
                    for k, i in enumerate(strip):
                        key = tuple(round(v, 6) for v in (*m.P[i], *m.UV[i], *(() if seat else m.N[i])))
                        strip[k] = seen.setdefault(key, i)
            mm.compact_mesh(m)

    def mesh(self, name):
        return self.meshes.setdefault(name, Mesh(name))

    def aisle_u(self, s):
        """The seat texture's u: one repeat per section, 0 at every aisle; a closed ring's last section runs on to its first aisle."""
        A, L = self.aisles, self.loop[-1].s
        if A[0] > 0.0:
            A = [A[-1] - L] + A + [A[0] + L]
        return float(np.interp(s, A, np.arange(len(A), dtype=float)))

    # -- the seats: red on every level, a few faded seats toward the back --------------------------------------------
    def _rows_surface(self, m, loop, profiles, first=0):
        """The seating surface every ``seats.rows_per_grid`` rows (u one repeat per section, the steps under every aisle),
        laid in three bands by depth in the tier (front, middle and back rows: the same red with more faded seats
        toward the back)."""
        rows, R = self.p["seats"]["rows_per_grid"], len(profiles[0]) - 1
        ks = [first] + [k for k in range(0, R, rows) if k > first] + [R]
        pts = [[self.at(lp, *pr[k]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), k / self.p["seats"]["rows_per_v"]) for lp in loop] for k in ks]
        a = min(range(len(ks)), key=lambda i: abs(ks[i] - 0.35 * R))
        b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - 0.68 * R)))
        for mat, i0, i1 in (("lv_seat_front", 0, a), ("lv_seat_mid", a, b), ("lv_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    def _tunnel_segment(self, k):
        """The two north corner tunnels and the south tunnel between aisles."""
        a, b = self.loop[k], self.loop[k + 1]
        return (a.z < -55.0 and b.z < -55.0 and abs(a.z - b.z) > 1.0 and 31.0 < (abs(a.x) + abs(b.x)) / 2 < 36.0
                or a.z == b.z == self.p["loop"]["zs"] and a.x > 20.0 and 18.0 < b.x < 19.0)

    # -- the 100 level ------------------------------------------------------------------------------------------------
    def _lower(self):
        """The field wall, the concrete parapet over it and the 100 level, a mesh to every four sections."""
        p, loop, prof = self.p, self.loop, self.lower_profiles
        wall, par, L = p["wall"]["height"], p["wall"]["parapet"], loop[-1].s
        n = len(loop) - 1
        k_ = round(L / 30.4) / L                              # the wall's words, a whole number of times round the field
        for i in range(0, n, 4):
            idx = list(range(i, min(i + 4, n) + 1))
            m = self.mesh(f"lv_low{i:02d}")
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            m.grid("lv_wall", [[(lp.x, 0.0, lp.z) for lp in lps], [(lp.x, wall, lp.z) for lp in lps]],
                   [[(lp.s * k_, 1.0) for lp in lps], [(lp.s * k_, 0.0) for lp in lps]], facing=toward_field)
            m.grid("lv_concrete", [[self.at(lp, 0.05, wall) for lp in lps], [self.at(lp, 0.05, par) for lp in lps],
                                   [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                   [[(lp.s / 8, v) for lp in lps] for v in (0.0, 0.1, 0.2)], facing=up_toward_field)
            runs, run = [], []
            for a in range(len(idx) - 1):
                if self._tunnel_segment(idx[a]):
                    if run:
                        runs.append((run + [run[-1] + 1], 0))
                    runs.append(([a, a + 1], TUNNEL_ROWS if lps[a].z < 0 else 5))
                    run = []
                else:
                    run.append(a)
                    if not (lps[a].z * lps[a + 1].z < 0 and abs(lps[a].x) > 40):
                        edge = [self.at(lp, .12, 0.) for lp in lps[a:a + 2]]
                        self._wall_run(m, "lv_balcony", edge, par, par + .92, per=6.)
            if run:
                runs.append((run + [run[-1] + 1], 0))
            for r, first in runs:
                a, b = [lps[j] for j in r], [prs[j] for j in r]
                self._rows_surface(m, a, b, first)
                self._crowd(m, a, [pr[first:] for pr in b])

    # -- the other tiers ------------------------------------------------------------------------------------------------
    def _tier(self, key, rows, q, base):
        """A tier on its measured rays: the band on its front, its soffit back to the wall behind the tier below, the rows and
        their people, the walls at its open ends. Returns its points and profiles."""
        loop, depths, aisles = self.rays(rows)
        prof = self.profiles(depths, q)
        keep = self.loop, self.aisles
        self.loop, self.aisles = loop, aisles
        y0, y1 = q["fascia"]
        n = len(loop) - 1
        L = loop[-1].s
        per = L / max(1, round(L / 40.0)) * (-1.0 if key == "clubw" else 1.0)      # the words run to the viewer's right
        for i in range(0, n, 4):
            idx = list(range(i, min(i + 4, n) + 1))
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            m = self.mesh(f"lv_{key}{i:02d}")
            mat = "lv_upper_band" if key == "upper" else "LIGHT_lv_ribbon"
            m.grid(mat, [[(lp.x, y0, lp.z) for lp in lps], [(lp.x, y1, lp.z) for lp in lps]],
                   [[(lp.s / per, 1.0) for lp in lps], [(lp.s / per, 0.0) for lp in lps]], facing=toward_field)
            m.grid("lv_concrete", [[(lp.x, y1, lp.z) for lp in lps], [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                   [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.1) for lp in lps]], facing=up_toward_field)
            start = i if key == "upper" else max(i, 4)
            stop = idx[-1] if key == "upper" else min(idx[-1], n - 4)
            soffit = loop[start:stop + 1]
            if len(soffit) > 1:
                m.grid("lv_soffit", [[self.at(lp, 0., y0) for lp in soffit], [self.at(lp, 12. if key in ("club", "clubw") else 7., y0 + .4) for lp in soffit]],
                       [[(lp.s / 8, v) for lp in soffit] for v in (0., .9)], facing=down)
            if key == "club":
                self._wall_run(m, "lv_soffit", [self.at(lp, .10, 0.) for lp in lps],
                               y0 + .01, y1, facing=lambda p: -toward_field(p))
            if key in ("upper", "club"):
                # p4: paired banks of seven across the straight upper stand.
                # Two banks of glazed rooms interrupt the middle stair pattern.
                centre = n // 2
                offsets = (1, 2, 3, 4, 5, 6, 7, 9) if key == "upper" else (1, 5, 6, 7, 8, 9, 10, 12, 14)
                doors = {centre + side * d for d in offsets for side in (-1, 1)}
                cut = 4 if key == "upper" else 6
                self._rows_surface(m, lps, prs, cut)
                for j in idx[:-1]:
                    if key == "club" and abs(j + .5 - centre) in (2.5, 3.5):
                        self._booth(m, *loop[j:j + 2], *prof[j:j + 2])
                    else:
                        self._fore_rows(m, loop, prof, j, cut, doors)
                    if j in doors:
                        self._entry(m, loop, prof, j, cut)
                self._crowd(m, lps, [pr[cut:] for pr in prs])
            elif key == "loge":
                self._rows_surface(m, lps, prs)
                for j in idx[:-1]:
                    # Alternate shorter seating blocks and full-height blocks
                    # along the east walkway. The rear rows become a landing.
                    k = abs(j + .5 - n / 2)
                    if k in (.5, 2.5, 4.5, 5.5):
                        self._crowd(m, loop[j:j + 2], [pr[:7] for pr in prof[j:j + 2]])
                        edge = [self.at(loop[h], prof[h][6][0], 0.) for h in (j, j + 1)]
                        back = [self.at(loop[h], prof[h][-1][0], 0.) for h in (j, j + 1)]
                        self._wall_run(m, "lv_white", edge, prof[j][6][1], q["y1"])
                        self._floor_run(m, "lv_concrete", edge, back, q["y1"])
                        self._wall_run(m, "lv_balcony", edge, q["y1"], q["y1"] + .85, per=5.)
                    else:
                        self._crowd(m, loop[j:j + 2], prof[j:j + 2])
            else:
                self._rows_surface(m, lps, prs)
                self._crowd(m, lps, prs)
        m = self.mesh(f"lv_{key}_ends")
        if key in ("club", "loge", "clubw"):
            # Close the exposed rake at either end, from the projecting
            # fascia's soffit to the landing. The lower edge of the concrete
            # return follows this same profile.
            for indexes in (range(5), range(n - 4, n + 1)):
                deck = [[self.at(loop[i], prof[i][k][0], prof[i][k][1] - 1.45) for i in indexes]
                        for k in (0, len(prof[0]) // 2, -1)]
                deck[0] = [self.at(loop[i], 0., y0) for i in indexes]
                m.grid("lv_soffit", deck, [[(j, v) for j in range(5)] for v in (0., 1., 2.)], facing=down)
                rear_top = q["y1"] - (.6 if key == "club" else 0.)
                self._wall_run(m, "lv_concrete", deck[-1], q["y1"] - 1.45, rear_top, facing=lambda p: -toward_field(p))
                if key == "club":
                    self._wall_run(m, "lv_frame", deck[-1], base, q["y1"] - 1.45,
                                   per=13., facing=lambda p: -toward_field(p))
        for lp, pr, s_ in ((loop[0], prof[0], -1.0), (loop[-1], prof[-1], 1.0)):
            along = np.array([-lp.nz, 0.0, lp.nx]) * (-s_ if key == "clubw" else s_)
            # A solid, capped parapet at each exposed stair, with its
            # underside landing on the concourse behind the deck below.
            ticks = sorted({0, len(pr) // 2, len(pr) - 1})
            if key != "upper":
                ticks = list(range(0, len(pr)-1, 2)) + [len(pr)-1]
            hi = [np.array(self.at(lp, pr[k][0], pr[k][1] + 1.05)) for k in ticks]
            hi[0] = np.array(self.at(lp, 0., y1 + .95))
            lo = [np.array(self.at(lp, pr[k][0], pr[k][1] - 1.45)) for k in ticks]
            lo[0] = np.array(self.at(lp, 0., y0))
            if key != "upper":
                # Break the cap at two-row intervals. The main slope
                # follows the rake with a small riser at each panel joint.
                for i in range(len(hi)-1, 0, -1):
                    pre = hi[i].copy()
                    pre += .04 * (hi[i-1] - hi[i])
                    pre[1] -= .30
                    hi.insert(i, pre)
                    lo.insert(i, lo[i] + .04 * (lo[i-1] - lo[i]))
            lip = [a + along * .32 for a in hi]
            foot = [a + along * .32 for a in lo]
            m.grid("lv_white", [row if s_ > 0 else row[::-1] for row in (lo, hi, lip, foot, lo)],
                   [[(k, v) for k in range(len(hi))] for v in (0., .4, .5, .9, 1.)])
            for k in (0, -1):
                m.quad("lv_white", lo[k], hi[k], lip[k], foot[k], (0,0), (0,1), (.1,1), (.1,0),
                       facing=toward_field if not k else lambda p: -toward_field(p))
            if key in ("clubw", "club"):
                # Narrow pier under the return, clear of the open plaza.
                x, y, z = lo[-1]
                self._post(m, "lv_white", (x, base, z), (x, y, z), .28)
        self.loop, self.aisles = keep
        return loop, prof

    def _booth(self, m, a, b, pa, pb):
        """Glazed rooms inset between the 200-level stairs either side of midfield."""
        ends = ((a, pa), (b, pb))
        edge = [self.at(lp, pr[0][0], 0.) for lp, pr in ends]
        front = [self.at(lp, pr[4][0] - .36, 0.) for lp, pr in ends]
        rear = [self.at(lp, pr[4][0], 0.) for lp, pr in ends]
        y, lintel = pa[0][1], pa[4][1] + .15
        self._floor_run(m, "lv_soffit", edge, front, y)
        self._wall_run(m, "lv_balcony", edge, y, y + .77, per=4.)
        self._wall_run(m, "LIGHT_lv_press", front, y, lintel - .18, per=9.)
        self._wall_run(m, "lv_white", front, lintel - .18, lintel)
        self._floor_run(m, "lv_white", front, rear, lintel)
        self._wall_run(m, "lv_concrete", rear, pa[4][1], lintel)
        for i, (lp, pr) in enumerate(ends):
            if abs(lp.z) != 21.6:
                self._wall_run(m, "lv_concrete", [front[i], rear[i]], y, lintel)
                rise = np.array(self.at(lp, pr[4][0] - .36, pr[4][1] - .13))
                m.strip("lv_concrete", [m.v(point, uv) for point, uv in (
                    (self.at(lp, *pr[0]), (0.,1.)), (rise, (.5,.8)),
                    ((rise[0], y, rise[2]), (.5,1.)))])
        self._rows_surface(m, [a,b], [pr[:7] for _,pr in ends], first=4)
        self._crowd(m, [a,b], [pr[4:7] for _,pr in ends])

    def _slot(self, loop, prof, j, other, k):
        """The edge of a cut lies on the cross-row segment, even on a corner."""
        p = np.array(self.at(loop[j], *prof[j][k]))
        tangent = np.array(self.at(loop[other], *prof[other][k])) - p
        return p, tangent / math.np_norm(tangent)

    def _fore_rows(self, m, loop, prof, j, cut, doors):
        """Build only the seats outside the stair wells. Trim both edges of
        each affected crowd strip along the same rays, retaining atlas phase."""
        pair = loop[j:j + 2]
        pts, uv = [], []
        for k in (0, cut):
            a, b = [np.array(self.at(loop[h], *prof[h][k])) for h in (j, j + 1)]
            d = math.dist(a, b)
            t = [1.10 / d if j in doors else 0., 1. - (1.10 / d if j + 1 in doors else 0.)]
            u, v = [self.aisle_u(lp.s) for lp in pair]
            pts.append([a + (b - a) * f for f in t])
            uv.append([(u + (v - u) * f, k / self.p["seats"]["rows_per_v"]) for f in t])
        m.grid("lv_seat_front", pts, uv, facing=up_toward_field)
        start = len(m.P)
        self._crowd(m, pair, [pr[:cut + 1] for pr in prof[j:j + 2]])
        # Mesh.grid stores bottom then top, two endpoints per line. Never
        # change the depth, height or lean selected by the crowd generator.
        for h in range(start, len(m.P), 2):
            a, b = np.array(m.P[h:h + 2])
            u, v = np.array(m.UV[h:h + 2])
            trim = .60 / math.dist(a, b)
            for i, factor in enumerate((trim, 1. - trim)):
                if j + i in doors:
                    m.P[h+i] = tuple(a + (b - a) * factor)
                    m.UV[h+i] = tuple(u + (v - u) * factor)

    def _entry(self, m, loop, prof, j, cut):
        """An open stair well. The landing stays level while the two 30 cm
        cheeks rise with the adjacent seats. The face behind it ends at the rake and
        shows a lit concourse, never a black square in the crowd."""
        y = prof[j][0][1]
        banks = []
        for k in (0, cut):
            row = []
            for other in (j - 1, j + 1):
                p, along = self._slot(loop, prof, j, other, k)
                edge, inside = p + along * 1.10, p + along * .80
                row.append((edge, edge + [0,.23,0], inside + [0,.23,0], inside + [0,y-p[1],0]))
            banks.append(row)
        for side in (0, 1):
            cheek = [row[side] for row in banks]
            m.grid("lv_white", [r if side else r[::-1] for r in cheek],
                   [[(u/4., v) for u in range(4)] for v in (0., 1.)])
            # Close the two little returns with the existing corner vertices.
            first = len(m.P) - 8
            ends = [first + i for i in ((0, 1, 3, 2) if side else (3, 2, 0, 1))]
            m.strip("lv_white", ends if side else [ends[2], ends[3], ends[0], ends[1]])
            a, b, _, d = [i + 4 for i in ends]
            inner = m.v(cheek[1][2] - [0,.23,0], (.5,.95), m.N[a])
            m.strip("lv_white", [inner, d, a, b] if side else [a, b, inner, d])
        deck = [[r[3] for r in row] for row in banks]
        self._floor_run(m, "lv_soffit", *deck, y)
        top = prof[j][cut][1] + .23
        a, b = deck[-1]
        lift = np.array([0., top - y, 0.])
        m.quad("lv_entry", a, b, b + lift, a + lift, (.23,.95), (.77,.95), (.77,.21), (.23,.21), facing=toward_field)
        self._wall_run(m, "lv_balcony", [r[1] for r in banks[-1]], top, top + .73, per=2.2)

    def _behind(self, tier, extra):
        """(points ``extra`` metres behind a tier's last row, its top height) for the walls between the tiers."""
        loop, prof = tier
        return [self.at(lp, pr[-1][0] + extra, 0.0) for lp, pr in zip(loop, prof)], prof[0][-1][1]

    def _wall_run(self, m, mat, P, y0, y1, per=8.0, facing=toward_field, v=(1.0, 0.0)):
        P = [np.array(q, float) for q in P]
        S = np.concatenate([[0.0], np.cumsum([math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(P[:-1], P[1:])])])
        m.grid(mat, [[(q[0], y0, q[2]) for q in P], [(q[0], y1, q[2]) for q in P]],
               [[(s / per, v[0]) for s in S], [(s / per, v[1]) for s in S]], facing=facing)

    def _floor_run(self, m, mat, A, B, y, facing=up):
        S = np.concatenate([[0.0], np.cumsum([math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(A[:-1], A[1:])])])
        W = [math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(A, B)]
        m.grid(mat, [[(a[0], y, a[2]) for a in A], [(b[0], y, b[2]) for b in B]],
               [[(s / 8.0, 0.0) for s in S], [(s / 8.0, w / 8.0) for s, w in zip(S, W)]], facing=facing)

    def _pier(self, m, a, b, floor, ceiling, inset):
        a, b = np.array(a), np.array(b)
        mid = (a + b) * .5
        mid -= inset * mid / math.np_norm(mid)
        half = .235 * (b - a) / math.np_norm(b - a)
        # At the corners a raked soffit replaces the flat one. Intersect
        # both edges of the post with the actual underside, skipping open bays.
        a0, a1 = mid - half, mid + half
        heights = []
        for x, _, z in (a0, a1):
            hits = []
            for x0, z0, dx, dz, ex, ez, det, y0, dy, ey in self._soffits:
                u = ((x-x0)*ez - (z-z0)*ex) / det
                v = ((z-z0)*dx - (x-x0)*dz) / det
                if min(u, v, 1.-u-v) >= -1.e-6:
                    h = y0 + u*dy + v*ey
                    if h > floor + .5:
                        hits.append(h)
            if not hits or min(hits) > ceiling + 2.5:
                return
            heights.append(min(hits))
        m.grid("lv_white", [[a0 + [0,floor,0], a1 + [0,floor,0]],
                            [a0 + [0,heights[0],0], a1 + [0,heights[1],0]]],
               [[(0., v), (.1, v)] for v in (1., 0.)], facing=toward_field)

    def _between(self):
        """What stands between the tiers: the main concourse behind the 100 level with its lights, the suites' glass over the 200
        level, the red wall behind the loge rows, the wall and walk behind the 300 level, the raked underside and the deck
        that carries each board."""
        p = self.p
        self._soffits = []
        for mesh in self.meshes.values():
            for st in mesh.groups.get("lv_soffit", []):
                if all(mesh.P[j][1] == mesh.P[st[0]][1] for j in st):
                    continue  # level entrance landings
                for i in range(len(st) - 2):
                    a, b, c = [np.array(mesh.P[j]) for j in st[i:i + 3]]
                    dx, dy, dz = b - a
                    ex, ey, ez = c - a
                    det = dx * ez - dz * ex
                    if abs(det) > .001:
                        self._soffits.append((a[0], a[2], dx, dz, ex, ez, det, a[1], dy, ey))
        low = [self.at(lp, d, 0.0) for lp, d in zip(self.loop, self.depths)]
        back = [self.at(lp, d + 9.0, 0.0) for lp, d in zip(self.loop, self.depths)]
        n = len(low) - 1
        y = p["lower"]["y1"]
        for i in range(0, n, 11):
            j = min(i + 11, n)
            m = self.mesh(f"lv_conc{i:02d}")
            self._floor_run(m, "lv_soffit", low[i:j + 1], back[i:j + 1], y)
            run = []
            for q in list(range(i, j + 1)) + [None]:             # no wall where the bowl lies open beside the suite tower
                if q is not None and not (back[q][0] < -34.0 and abs(back[q][2]) > 82.0):
                    run.append(back[q])
                    continue
                if len(run) > 1:
                    self._wall_run(m, "LIGHT_lv_glass" if run[0][0] > 50 else "LIGHT_lv_concourse", run, y, 14.6, per=15., v=(.91, .02))
                    # The columns stand behind the last band of spectators.
                    for a, b in zip(run, run[1:]):
                        self._pier(m, a, b, y, 14.3, 4.6)
                run = []
        m = self.mesh("lv_glass")
        # the suites over the 200 level: a grey parapet, the dark opening with its lit ceiling
        P, top = self._behind(self.club, 0.)
        G, _ = self._behind(self.club, 3.3)
        self._wall_run(m, "lv_concrete", P, top - 0.6, top + 1.1)
        self._floor_run(m, "lv_soffit", P, G, top + 1.1)
        self._wall_run(m, "LIGHT_lv_glass", G, top + 1.1, p["loge"]["fascia"][0] + 0.4)
        for a, b in zip(G, G[1:]):
            self._pier(m, a, b, top + 1.1, 28.25, 2.1)
        # the red wall behind the loge rows, up to the 300 level's underside or the boards' deck
        P, top = self._behind(self.loge, 0.5)
        self._wall_run(self.mesh("lv_redwall"), "lv_red", P, top - 0.3, p["boards"]["deck_y"], per=16.0)
        self._floor_run(m, "lv_concrete", self._behind(self.loge, 0.)[0], P, top)
        # The loge walkway is open under the upper fascia. The columns
        # bear on the back landing, behind the last pair of occupied rows.
        for a in P:
            if a[0] < 63.0:
                continue
            self._pier(m, np.array(a) - [0, 0, .28], np.array(a) + [0, 0, .28], top, 34.7, .22)
        # behind the 300 level: the wall and the walk; its raked underside out to the open frame
        lps, prof = self.upper
        q = p["upper"]
        m = self.mesh("lv_rim")
        P, top = self._behind(self.upper, 0.)
        self._wall_run(m, "lv_concrete", P, top - 0.3, top + q["back_wall"])
        self._wall_run(m, "lv_balcony", P, top + q["back_wall"], top + q["back_wall"] + 1.4, per=12.)
        out = [self.at(lp, pr[-1][0] + 1.6, 0.0) for lp, pr in zip(lps, prof)]
        self._floor_run(m, "lv_concrete", P, out, top + q["back_wall"])
        away = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        inner = [self.at(lp, pr[-1][0] * 0.42, 0.0) for lp, pr in zip(lps, prof)]
        m.grid("lv_soffit", [[(a[0], top + q["back_wall"], a[2]) for a in out], [(a[0], 33.0, a[2]) for a in inner]],
               [[(lp.s / 8.0, 0.0) for lp in lps], [(lp.s / 8.0, 3.0) for lp in lps]], facing=lambda p_: away(p_) + np.array([0.0, -40.0, 0.0]))
        self._wall_run(m, "LIGHT_lv_concourse", inner, 11.4, 33.0, per=12.0, facing=away, v=(3.0, 0.0))
        # the decks under the boards, over the ends' loge rows
        lps, prof = self.loge
        yd = p["boards"]["deck_y"]
        for sz in (1, -1):
            idx = [i for i, lp in enumerate(lps) if lp.z * sz > 100.0]
            A = [self.at(lps[i], -1.0, 0.0) for i in idx]
            # Stop the platform before the first stair on the upper return.
            A = [(min(x, 39.6), y_, z) for x, y_, z in A]
            B = [(a[0], 0.0, sz * (p["boards"]["z"] + 6.0)) for a in A]
            m = self.mesh("lv_board_deck")
            self._wall_run(m, "lv_white", A, yd - 0.5, yd + 0.25)
            self._floor_run(m, "lv_white", A, B, yd + 0.25)
            self._floor_run(m, "lv_soffit", A, B, yd - 0.5, facing=down)
            self._wall_run(m, "lv_white", [A[0], B[0], B[-1]] if sz > 0 else [A[-1], B[-1], B[0]], yd - .5, yd + .25,
                           facing=lambda p: np.array([1., 0., sz]))
        # Shelf at the west abutment under each scoreboard. Its cut end
        # and piers are visible through the open gap to the suite tower.
        for sz in (-1., 1.):
            x = p["frame"]["end_x"][0]
            west_edge = min(self.at(lp, -1., 0.)[0] for lp in lps if lp.z * sz > 100.)
            a = [(x - 1.6, 0., sz * 121.), (west_edge, 0., sz * 121.)]
            b = [(v[0], 0., sz * 134.5) for v in a]
            self._wall_run(m, "lv_white", a, yd - .5, yd + .25)
            self._floor_run(m, "lv_white", a, b, yd + .25)
            self._floor_run(m, "lv_soffit", a, b, yd - .5, facing=down)
            for u in (x, -42.):
                self._post(m, "lv_white", (u, y, sz * 120.65), (u, yd - .5, sz * 120.65), .38)
            self._wall_run(m, "lv_white", [a[0], b[0], b[1]], yd - .5, yd + .25,
                           facing=lambda p: np.array([-1., 0., sz]))
            self._wall_run(m, "lv_white", [(west_edge, 0., sz * 106.4), a[1]], yd - .5, yd + .25)
            m.strip("lv_concrete", [m.v((x, p["club_w"]["y1"], sz*z), (x/8.,z/8.))
                                    for x,z in [(-65.8,78.2), (-77.4,80.), (-65.8,80.)][::int(sz)]])
            for u in (-66.9, -75.7):
                self._post(m, "lv_white", (u, 20.2, sz * 79.6), (u, 23.75, sz * 79.6), .19)
        # the plaza level behind the 100 level where the bowl is open, beside and behind the suite tower
        ring, _pos = self.facade_ring(200)
        W = [i for i, lp in enumerate(self.loop) if back[i][0] < 6.0]
        A = [back[i] for i in W]
        B = [self._to_ring(a, ring) for a in A]
        self._floor_run(self.mesh("lv_west_deck"), "lv_concrete", A, B, y)

    @staticmethod
    def _to_ring(a, ring):
        """The outline's point straight out from the field's centre through ``a``."""
        best = None
        for (x0, z0), (x1, z1) in zip(ring, list(ring[1:]) + [ring[0]]):
            ex, ez = x1 - x0, z1 - z0
            den = a[0] * ez - a[2] * ex
            if abs(den) < 1e-9:
                continue
            t = (x0 * ez - z0 * ex) / den
            u = (x0 * a[2] - z0 * a[0]) / den
            if t > 1.0 and -1e-6 <= u <= 1.0 + 1e-6 and (best is None or t < best):
                best = t
        t = best or 1.0
        return (a[0] * t, 0.0, a[2] * t)

    # -- the players' ways and the ends' signs ----------------------------------------------------------------------------
    def _tunnels(self):
        """The covered ways onto the field: in both north corners between two aisles, their red roofs with the Levi's sign over the
        first ten rows; through the south wall; and the dark openings in the middle of both sides."""
        m = self.mesh("lv_tunnels")
        q = self.p["wall"]
        for k in range(len(self.loop) - 1):
            if not self._tunnel_segment(k):
                continue
            a, b = self.loop[k], self.loop[k + 1]
            ra, rb = self.lower_profiles[k], self.lower_profiles[k + 1]
            if a.z < 0:
                self._cover(m, a, b, ra[TUNNEL_ROWS], rb[TUNNEL_ROWS])
        # the south way, on the field's side of the wall line it reads as a red box between two sections (the television pictures)
        zs = self.p["loop"]["zs"]
        k = next(i for i in range(len(self.loop) - 1) if self.loop[i].z > zs - 0.1 and self.loop[i].x > 18.0 and self.loop[i + 1].x < 18.95)
        a, b = self.loop[k], self.loop[k + 1]
        self._cover(m, a, b, self.lower_profiles[k][5], self.lower_profiles[k + 1][5], raised=True)
        # midfield: the openings behind the benches, the gold band over them
        for x, s_ in ((self.p["loop"]["xe"], 1.0), (-self.p["loop"]["xw"], -1.0)):
            f = lambda _p, s=s_: np.array([-s, 0.0, 0.0])  # noqa: E731
            X = x - 0.06 * s_
            m.quad("lv_dark", (X, 0.0, -4.0), (X, 0.0, 4.0), (X, q["parapet"], 4.0), (X, q["parapet"], -4.0), (.30, .98), (.70, .98), (.70, .17), (.30, .17), facing=f)
            z0, z1 = (-4.4, 4.4) if s_ > 0 else (4.4, -4.4)
            X = x - 0.10 * s_
            y0, y1 = q["parapet"], q["parapet"] + 0.8
            m.quad("lv_gold", (X, y0, z0), (X, y0, z1), (X, y1, z1), (X, y1, z0), (0, 1), (1, 1), (1, 0), (0, 0), facing=f)

    def _cover(self, m, a, b, ra, rb, raised=False):
        """One covered way between two rays: dark mouth, red side walls, the red roof up the rows with the sign, a wall behind."""
        P = lambda lp, d, y: np.array(self.at(lp, d, y))  # noqa: E731
        h0, h1 = 3.6, max(ra[1], rb[1]) + 1.5
        mid = -np.array([a.nx + b.nx, 0.0, a.nz + b.nz])
        mid = mid / math.np_norm(mid)
        A0, B0 = P(a, -0.08, 0.0), P(b, -0.08, 0.0)
        m.quad("lv_dark", A0, B0, B0 + [0, h0, 0], A0 + [0, h0, 0], (.30, .98), (.70, .98), (.70, .17), (.30, .17), facing=lambda _p: mid)
        A1, B1 = P(a, -0.3, h0), P(b, -0.3, h0)
        A2, B2 = P(a, ra[0], h1), P(b, rb[0], h1)
        # the sign reads from the field: its left is the viewer's left
        right = np.cross(-mid, (0.0, 1.0, 0.0))
        L_, R_ = ((A1, A2), (B1, B2)) if float(math.np_dot(B1 - A1, right)) > 0 else ((B1, B2), (A1, A2))
        m.quad("lv_tunnel_sign", L_[0], R_[0], R_[1], L_[1], (0, 0.75), (1, 0.75), (1, 0), (0, 0), facing=up)
        m.quad("lv_tunnel_sign", L_[0] - [0, 1.0, 0], R_[0] - [0, 1.0, 0], R_[0], L_[0], (0, 1), (1, 1), (1, 0.75), (0, 0.75), facing=lambda _p: mid)
        for lp, r, near, far, o in ((a, ra, A1, A2, b), (b, rb, B1, B2, a)):
            side = np.array([lp.x - o.x, 0.0, lp.z - o.z])
            lo0, lo1 = P(lp, 0.0, self.p["wall"]["parapet"]), P(lp, r[0], r[1])
            m.quad("lv_red", lo0, lo1, far, near, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, s=side: s)
            rail = np.array([0., .78, 0.])
            m.quad("lv_balcony", near, far, far + rail, near + rail, (0,1), (1.4,1), (1.4,0), (0,0),
                   facing=lambda p, s=side: s)
        lo_a, lo_b = P(a, ra[0], ra[1]), P(b, rb[0], rb[1])
        m.quad("lv_red", lo_a, lo_b, B2, A2, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p: -mid)

    def end_sign_place(self, sz):
        """(middle, the viewer's right, toward the field) of the sign strip under an end's lower ribbon."""
        lps, _prof = self.club
        lp = min((q for q in lps if q.z * sz > 80.0), key=lambda q: abs(q.x))
        face = np.array([0.0, 0.0, -float(sz)])
        return np.array([0.0, 13.45, lp.z + 0.25 * sz]), np.cross(-face, (0.0, 1.0, 0.0)), face

    def _end_signs(self):
        """Under the lower ribbon behind both goals (SOURCED, the 2026 field goal pictures): the game clock, Delta Dental and
        Verizon left of the posts, the play clock, U.S. Bank and NetApp right of them, white on black."""
        m = self.mesh("lv_end_signs")
        for sz in (1, -1):
            c, r, f = self.end_sign_place(sz)
            up_ = np.array([0.0, 0.55, 0.0])
            for x0, x1, v in ((-12.4, -5.6, 0.0), (5.2, 12.0, 0.5)):
                a, b = c + r * x0, c + r * x1
                m.quad("LIGHT_lv_end_signs", a - up_, b - up_, b + up_, a + up_, (0, v + 0.5), (1, v + 0.5), (1, v), (0, v), facing=lambda _p, f=f: f)
                # Opaque rear housing up to the soffit, visible from the
                # seats above the end-zone clock.
                left = a - f * .09 - r * .04
                right = b - f * .09 + r * .04
                cap = up_ + [0., .1, 0.]
                m.quad("lv_black", left - up_, right - up_, right + cap, left + cap,
                       (0,1), (1,1), (1,0), (0,0), facing=lambda p: -f)
            for x, w in ((-14.0, 1.35), (4.1, 0.95)):
                m.box("lv_black", c + r * x - f * 0.05, (r, (0, 1, 0), f), (w, 0.68, 0.12), uvscale=0.1, bottom=True)

    # -- the suite tower ---------------------------------------------------------------------------------------------
    def tower_levels(self):
        """[(material, y0, y1)] of the tower's field face from the first suites up to its top."""
        t = self.p["tower"]
        s = list(t["suites"]) + [t["band2"][0]]
        return [("LIGHT_lv_suites", a, b) for a, b in zip(s[:-1], s[1:])] + [
            ("lv_band2", *t["band2"]), ("LIGHT_lv_press", t["press"], t["band1"][0]), ("lv_band1", *t["band1"])]

    def face_x(self, y):
        t = self.p["tower"]
        return t["x0"] + (t["x1"] - t["x0"]) * (y - t["under"]) / (t["top"] - t["under"])

    @staticmethod
    def _post(m, mat, a, b, radius):
        """One strip around a square shaft between two bearing surfaces."""
        x, y, z = a
        start = len(m.P)
        offsets = [(-1,-1), (1,-1), (1,1), (-1,1), (-1,-1)]
        rows = [[(p[0] + u * radius, p[1], p[2] + v * radius) for u, v in offsets] for p in (a, b)]
        m.grid(mat, rows, [[(i / 4, v) for i in range(5)] for v in (1., 0.)],
               facing=lambda p: p - np.array([x, p[1], z]) - (p[1] - y) / (b[1] - y) * np.array([b[0] - x, 0., b[2] - z]))

        # Plain painted shafts wrap back to the first corner.
        if mat in ("lv_white", "lv_outer_white") and m.name not in ("lv_tower", "lv_rails", "lv_boards"):
            st = m.groups[mat][-1]
            for k, v in enumerate(st):
                if v in (start + 4, start + 9):
                    st[k] = v - 4

    def _tower(self):
        """The suite tower along the west sideline: the club's glass behind the 200 level, three suite levels with their white
        slabs and rails, the two red bands with the champions' years, the retired numbers and HOME OF THE FAITHFUL, the press
        glass between them; the lamps on the edge, the roof garden and the solar canopy behind them."""
        t = self.p["tower"]
        m = self.mesh("lv_tower")
        Z = t["z"]
        zs = [-Z + 2 * Z * k / 4 for k in range(5)]
        face = lambda p_: np.array([1.0, 0.0, 0.0])  # noqa: E731

        def strip(mat, x0, y0, x1, y1, per=8.0, facing=face, v=(1.0, 0.0), whole=False):
            u = (lambda z: (Z - z) / (2 * Z)) if whole else (lambda z: -z / per)
            m.grid(mat, [[(x0, y0, z) for z in zs], [(x1, y1, z) for z in zs]], [[(u(z), v[0]) for z in zs], [(u(z), v[1]) for z in zs]], facing=facing)
        for mat, y0, y1 in self.tower_levels():
            back = 1.6 if mat in ("LIGHT_lv_suites", "LIGHT_lv_press") else 0.0
            x0, x1 = self.face_x(y0), self.face_x(y1)
            strip(mat, x0 - back, y0, x1 - back, y1, per=16.0, whole=mat in ("lv_band1", "lv_band2"))
            if back:
                strip("lv_white", x0 - back, y0, x0, y0, v=(0.0, 0.3), facing=up)
                if mat == "LIGHT_lv_suites":
                    strip("lv_concrete", x0, y0 - 0.45, x0, y0)
                    # Close the soffit all the way back to the recessed glazing.
                    if y0 > t["under"]:
                        strip("lv_soffit", x0, y0 - .45, self.face_x(y0 - .45) - back, y0 - .45, facing=down)
                else:
                    strip("lv_soffit", self.face_x(y1) - back, y1, self.face_x(y1), y1, facing=down)
                strip("lv_balcony", x0, y0, x0, y0 + t["rail_h"], per=4.0)
        band = t["band2"][0]
        strip("lv_soffit", self.face_x(band) - t["balcony"], band, self.face_x(band), band, facing=down)
        strip("lv_white", self.face_x(t["band1"][1]), t["band1"][1], t["x1"], t["top"])
        # the underside over the 200 level, the club's glass wall behind it
        gx, yu = t["glass_x"], t["under"] - 0.45
        strip("lv_roof_under", t["x0"], yu, gx, yu, per=6.0, v=(0.0, 1.8), facing=down)
        for a, b, mat in ((-Z, -60, "lv_red"), (-60, -53, "lv_dark"), (-53, -46, "lv_white"),
                          (-46, -5, "LIGHT_lv_club"), (-5, 5, "lv_concrete"), (5, 46, "LIGHT_lv_club"),
                          (46, 53, "lv_white"), (53, 60, "lv_dark"), (60, Z, "lv_red")):
            self._wall_run(m, mat, [(gx, 0, a), (gx, 0, b)], self.p["club_w"]["y1"], yu, per=16., facing=face)
        lps, prof = self.club_w
        self._floor_run(m, "lv_concrete", [self.at(lp, pr[-1][0], 0.0) for lp, pr in zip(lps, prof)],
                        [(gx, 0.0, max(-Z, min(Z, lp.z * 1.08))) for lp in lps], self.p["club_w"]["y1"])
        # the roof: the lamps' walk, the garden, the back part; the solar canopy on its white frame
        top, xb = t["top"], self.tower_back
        for mat, a_, b_, per in (("lv_roof_under", t["x1"], -73.0, 6.0), ("lv_green", -73.0, -99.0, 12.0), ("lv_roof_under", -99.0, xb, 6.0)):
            strip(mat, a_, top, b_, top, per=per, v=(0.0, (a_ - b_) / per), facing=up)
        y0, y1, xa, xc, zc = t["canopy"]
        # Discrete solar tables, with daylight between the purlins. Each
        # spans both longitudinal girders and cantilevers over the front one.
        for i in range(40):
            z = -Z + 2 + i * 4
            start = xa if abs(z) <= zc else xc
            a = [(start, 0., z - 1.48), (start, 0., z + 1.48)]
            b = [(xb + .2, 0., q[2]) for q in a]
            self._floor_run(m, "lv_solar", a, b, y1)
            self._floor_run(m, "lv_white", a, b, y0, facing=down)
            self._wall_run(m, "lv_white", [b[0], a[0], a[1], b[1]], y0, y1,
                           facing=lambda p, z=z: np.array([1., 0., p[2] - z]))
        for x, length in ((xa - 1.5, zc), (xc - 2., Z)):
            # Fold the girder around the bearings, leaving the table's
            # underside to close the points of contact.
            beam = [(x - .36, y0), (x - .36, y0 - .5), (x + .36, y0 - .5), (x + .36, y0)]
            m.grid("lv_white", [[(u, v, z) for z in (-length, length)] for u, v in beam],
                   [[(0., j / 4.), (8., j / 4.)] for j in range(4)], facing=down)
            for z in range(-int(length) + (2 if length == zc else 4), int(length), 4):
                gap = [(x - .36, 0., z - .52), (x + .36, 0., z - .52)]
                self._floor_run(m, "lv_white", gap, [(u, v, z + .52) for u,v,w in gap], y0)
            for z in np.linspace(-length + 2, length - 2, 11):
                self._post(m, "lv_white", (x, top, z), (x, y0 - .5, z), .24)
        for z in (-40., 0., 40.):
            m.box("lv_concrete", (-81., (top + y0 - .5) / 2, z), ((1,0,0),(0,1,0),(0,0,1)),
                  (3., (y0 - top - .5) / 2, 3.4 if z else 4.6))
        # the ends: precast over the western part, dark glass towards the field (the 2014 picture from the south)
        xm = -97.0
        for zc_, sgn in ((-Z, -1.0), (Z, 1.0)):
            f = lambda p_, s=sgn: np.array([0.0, 0.0, s])  # noqa: E731
            for mat, xl, xt, xr, yb, per in (("lv_endglass", t["x0"], t["x1"], gx, yu, 6.0), ("lv_endglass", gx, gx, xm + 3.0, 11.4, 6.0),
                                             ("lv_red", xm + 3.0, xm + 3.0, xm, 11.4, 16.0)):
                m.quad(mat, (xl, yb, zc_), (xr, yb, zc_), (xr, top, zc_), (xt, top, zc_), (xl / per, 1.0), (xr / per, 1.0), (xr / per, 0.0), (xt / per, 0.0), facing=f)
            m.quad("lv_facade", (xm, GRADE + self.p["facade"]["base"], zc_), (xb, GRADE + self.p["facade"]["base"], zc_), (xb, top, zc_), (xm, top, zc_),
                   (0.02, 1.0), (0.26, 1.0), (0.26, 0.0), (0.02, 0.0), facing=f)
            m.box("lv_outer_white", np.array([(xa + xb) / 2 - 6.0, y1, zc_]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((xa - xb) / 2 - 6.16, 0.6, 0.44), uvscale=0.1)
        # the lamps on the edge
        self._truss_line(m, [(t["x1"] - 0.6, top, float(z)) for z in np.linspace(-Z + 6, Z - 6, 13)], np.array([1.0, 0.0, 0.0]), 1.9, 1.3)

    # -- the light trusses ----------------------------------------------------------------------------------------
    def _truss_line(self, m, base_pts, toward, h, lamp_h):
        """A white lattice truss standing on ``base_pts`` (a polyline), its floodlights on the field side tilted down; each lamp's
        centre joins ``light_points``."""
        P = [np.array(b, float) for b in base_pts]
        L = np.concatenate([[0.0], np.cumsum([math.np_norm(b - a) for a, b in zip(P[:-1], P[1:])])])
        facing = (lambda p_: -np.array([p_[0], 0.0, p_[2]])) if toward is None else (lambda p_, t=np.asarray(toward, float): t)
        uv = [[(s / (2 * h), 1.0) for s in L], [(s / (2 * h), 0.0) for s in L]]
        rows = [[tuple(b) for b in P], [tuple(b + [0.0, h, 0.0]) for b in P]]
        m.grid("lv_truss", rows, uv, facing=facing)
        lm = self.mesh("lv_lights")
        for a, b in zip(P[:-1], P[1:]):
            along = b - a
            along[1] = 0.0
            along /= max(1e-9, math.np_norm(along))
            n = toward if toward is not None else np.array([-a[0], 0.0, -a[2]])
            n = np.asarray(n, float) / max(1e-9, math.np_norm(n))
            normal = n * math.cos(math.radians(35)) + np.array([0.0, -1.0, 0.0]) * math.sin(math.radians(35))
            upv = np.cross(along, normal)
            upv = upv / math.np_norm(upv) * (1.0 if upv[1] > 0 else -1.0)
            hw, hh = along * (math.np_norm(b - a) * 0.475), upv * (lamp_h / 2)
            ctr = (a + b) / 2 + hh + np.array([0., .28 * h, 0.])
            lm.quad("LIGHT_lv_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh, (0, 1), (1, 1), (1, 0),
                    (0, 0), facing=lambda p_, nn=normal: nn)
            self.light_points.append(tuple(ctr))

    def _rails(self):
        """The east side's light truss on its posts over the 300 level's rim, and the partners' panel under its middle."""
        q = self.p["rails"]
        lps, prof = self.upper
        rim = [np.array(self.at(lp, pr[-1][0] + 1.0, 0.0)) for lp, pr in zip(lps, prof)]
        Z = [float(r[2]) for r in rim]
        zs = [z for z in np.linspace(-q["half"], q["half"], 15)]
        P = [(float(np.interp(z, Z, [r[0] for r in rim])), q["y0"], float(z)) for z in zs]
        m = self.mesh("lv_rails")
        self._truss_line(m, P, None, q["h"], q["lamp_h"])
        rows = [[(x + 0.3, y, z) for x, y, z in P], [(x + 0.3, y + q["h"], z) for x, y, z in P]]
        m.grid("lv_truss", rows, [[(z / 9.6, 1.0) for _x, _y, z in P], [(z / 9.6, 0.0) for _x, _y, z in P]], facing=lambda p_: np.array([p_[0], 0.0, p_[2]]))
        top = self.p["upper"]["y1"]
        for x, y, z in P:
            self._post(m, "lv_white", (x + .2, top + self.p["upper"]["back_wall"], z), (x + .2, y, z), .3)
        zp = [-q["panel"], 0.0, q["panel"]]
        X = [float(np.interp(z, Z, [r[0] for r in rim])) - 0.2 for z in zp]
        y0, y1 = q["panel_y"]
        m.grid("lv_partners", [[(x, y0, z) for x, z in zip(X, zp)], [(x, y1, z) for x, z in zip(X, zp)]],
               [[(0.0, 1.0), (0.5, 1.0), (1.0, 1.0)], [(0.0, 0.0), (0.5, 0.0), (1.0, 0.0)]], facing=lambda p_: np.array([-1.0, 0.0, 0.0]))
        # its plain steel back, so the names do not show from the lots
        m.grid("lv_white", [[(x + 0.12, y0, z) for x, z in zip(X, zp)], [(x + 0.12, y1, z) for x, z in zip(X, zp)]],
               [[(0.0, 0.2), (6.0, 0.2), (12.0, 0.2)], [(0.0, 0.0), (6.0, 0.0), (12.0, 0.0)]], facing=lambda p_: np.array([1.0, 0.0, 0.0]))

    # -- the video boards --------------------------------------------------------------------------------------------
    #: the live feed fills u 0 to 0.625, v 0 to 0.875 of the jumbo_tron render target (PROVED OFFLINE by u5 and u6); a
    #: board shows the band of it at the picture's own aspect (the middle rows of the picture, where the play is)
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
        """A board over each end stand, west of the field axis by ``offset_x``: the black housing on its white frame, the live
        picture over the middle ``feed`` of it between two stat panels, the Levi's Stadium sign on top; beside the north
        one the round sign on its own frame."""
        q = self.p["boards"]
        m = self.mesh("lv_boards")
        self.markers["jumbo"] = []
        self.board_frames = []
        H, Dp, ox = q["h"], q["depth"], q["offset_x"]
        for end, W in ((-1, q["north_w"]), (1, q["south_w"])):
            (U0, U1), (V0, V1) = self.board_crop(W * q["feed"] / H)
            y0, zc = q["bottom"], end * q["z"]
            face = np.array([0.0, 0.0, -float(end)])
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            c = np.array([ox, y0, zc])
            hv = np.array([0.0, H, 0.0])
            m.box("lv_black", c + hv / 2, (right, (0, 1, 0), face), (W / 2 + 0.5, H / 2 + 0.5, Dp / 2), uvscale=0.1,
                  bottom=True)
            # Tall masts at the ends of the two rear crossbars. Four
            # brackets seat the housing against the bars.
            for x in (ox - W * .46, ox + W * .46):
                self._post(m, "lv_white", (x, q["deck_y"] + .25, zc - face[2] * 1.72),
                           (x, y0 + H + 4.8, zc - face[2] * 1.72), .32)
            # Seat the top sign on a sill behind its bottom edge.
            m.box("lv_steel", (ox, y0 + H + .61, zc), (right, (0, 1, 0), face),
                  (q["sign_w"] / 2, .11, .21))
            # the tubes behind it; the lattice towers of _frame carry it
            for y in (y0 + 2.0, y0 + H - 2.0):
                for dx in (-.3 * W, .3 * W):
                    # Upper and lower crossbars meet the rear of the cabinet.
                    self._post(m, "lv_steel", (ox + dx, y - .24, zc - face[2] * 1.23),
                               (ox + dx, y + .24, zc - face[2] * 1.23), .10)
                m.box("lv_white", c + np.array([0.0, y - y0, 0.0]) - face * (Dp / 2 + 0.4), (right, (0, 1, 0), face), (W * 0.46, 0.35, 0.35), uvscale=0.1, bottom=True)
            fc = c + face * (Dp / 2 + 0.05)
            fw = W * q["feed"] / 2
            A, B = fc - right * fw, fc + right * fw
            m.quad("jumbo_tron", A, B, B + hv, A + hv, (U0, V1), (U1, V1), (U1, V0), (U0, V0), facing=lambda p_, f=face: f)
            pw = W * (1.0 - q["feed"]) / 2
            panels = []
            for s_ in (-1, 1):
                pc = fc + right * s_ * (fw + pw / 2)
                ph = right * (pw / 2 - 0.2)
                m.quad("LIGHT_lv_board_panel", pc - ph, pc + ph, pc + ph + hv, pc - ph + hv, (0, 1), (1, 1), (1, 0),
                       (0, 0), facing=lambda p_, f=face: f)
                panels.append(pc)
            # the sign on top; from outside its back is a plain grey outline
            sw, sh = q["sign_w"], q["sign_h"]
            for mat, k in (("LIGHT_lv_sign", 0.15), ("lv_sign_back", -0.15)):
                sc = np.array([ox, y0 + H + 0.7, zc]) + face * k
                n = face if k > 0 else -face
                m.quad(mat, sc - right * sw / 2, sc + right * sw / 2, sc + right * sw / 2 + [0, sh, 0],
                       sc - right * sw / 2 + [0, sh, 0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=n: f)
            self.markers["jumbo"].append((ox, y0 + H / 2, float(fc[2])))
            self.board_frames.append(dict(centre=c, right=right, face=face, width=W, height=H, panels=panels,
                                          panel_w=pw))
        # the round sign beside the north board (SOURCED: 9.2 m across, its middle 41.6 m up, 28 m east of the middle)
        z, r_ = -(q["z"] - 1.0), 4.9
        for mat, n, k in (("LIGHT_lv_round", 1.0, 0.0), ("lv_round_back", -1.0, -0.2)):
            c = np.array([28.0, 41.6, z + k])
            rr = np.array([r_, 0.0, 0.0])
            m.quad(mat, c - rr - [0, r_, 0], c + rr - [0, r_, 0], c + rr + [0, r_, 0], c - rr + [0, r_, 0], (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda _p, n=n: np.array([0.0, 0.0, n]))
        for dx in (-6.2, 6.2):
            self._post(m, "lv_white", (28. + dx, 36.25, z - .8), (28. + dx, 44., z - .8), .14)
        for y in (39., 44.):
            m.box("lv_white", (28., y, z - .43), ((1,0,0), (0,1,0), (0,0,1)), (6.27, .12, .27), bottom=True)
        self._wall_run(m, "lv_truss", [(21.8, 0., z - .8), (34.2, 0., z - .8)], 36.25, 39., per=12.4)

    # -- the facade ---------------------------------------------------------------------------------------------------
    def rim_height_at(self, x, z):
        """The bowl's top height by direction from the field centre: the 300 level's rim, the boards' decks, the tower."""
        lps, prof = self.upper
        if x > 40.0 and abs(z) < 134.0:
            return prof[0][-1][1] + self.p["upper"]["back_wall"]
        return self.p["boards"]["deck_y"] if x > -46.0 else 11.4

    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        return sm._ring_polyline(P, n)

    def _outer_path(self):
        """The open steel round the end and east stands (SOURCED: the June 2026 pictures from the east and from Gate A), from the north
        end's west corner round to the south end's: per post its foot on the podium, its top, how high that is, and the wall
        behind the open floors. The posts lean in: 9 m over their height."""
        lps, prof = self.upper
        q = self.p["frame"]
        rim = self.p["upper"]["y1"] + self.p["upper"]["back_wall"]
        east = []
        for lp, pr in zip(lps, prof):
            o, i, f = (self.at(lp, pr[-1][0] + d, 0.0) for d in (1.8, 1.8 + q["lean"], pr[-1][0] * -0.58))
            east.append(((i[0], i[2]), (o[0], o[2]), rim, (f[0], f[2])))
        W = self.p["boards"]
        reach = W["offset_x"] + W["south_w"] / 2 + 1.0                 # past the board the posts end at the deck
        end = lambda s: [((x, s * q["end_foot"]), (x, s * (q["end_top"] if x < reach else q["end_foot"] - 5.0)), q["end_y"] if x < reach else q["floors"][-1] + 1.2,  # noqa: E731
                          (x, s * q["end_wall"])) for x in q["end_x"]]
        return end(-1.0), east, end(1.0)

    def _frame(self):
        """The posts, the open floors between them with the dark concourse behind, the white band along the rim with the name on
        it, and the lattice towers that carry the boards."""
        q, y0 = self.p["frame"], GRADE + self.p["facade"]["base"]
        north, east, south = self._outer_path()
        path = north + east + list(reversed(south))
        away = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        m = self.meshes.setdefault("lv_frame", Mesh("lv_frame"))
        S = np.concatenate([[0.0], np.cumsum([math.dist(a[0], b[0]) for a, b in zip(path[:-1], path[1:])])])

        def edge(e, y):
            t = (y - y0) / (e[2] - y0)
            return tuple(a + (b - a) * t for a, b in zip(e[0], e[1]))
        n = len(path)
        for y in q["floors"]:
            E, I = [edge(e, y) for e in path], [e[3] for e in path]
            m.grid("lv_outer_white", [[(x, y - 0.3, z) for x, z in E], [(x, y + 1.0, z) for x, z in E]], [[(s / 8, 1.0) for s in S], [(s / 8, 0.0) for s in S]], facing=away)
            # The board platforms already cover the two ends at this level.
            if y == q["floors"][-1]:
                I = [(x, (134.5 if z > 0 else -134.5)) if e in north or e in south else (x,z)
                     for (x, z), e in zip(I, path)]
            m.grid("lv_soffit", [[(x, y - 0.3, z) for x, z in I], [(x, y - 0.3, z) for x, z in E]], [[(s / 8, 0.0) for s in S], [(s / 8, 1.5) for s in S]], facing=down)
        for rows in (north, south):                             # behind the ends' floors; the east side has its own wall
            W = [(e[3][0], 0.0, e[3][1]) for e in rows]
            self._wall_run(m, "LIGHT_lv_concourse", W[1:], y0, q["floors"][-1], per=12.0, facing=away, v=(3.0, 0.0))
            self._wall_run(m, "lv_frame", [(x, y, z + (.14 if z > 0 else -.14)) for x,y,z in W[:2]], y0, q["floors"][-1], per=14., facing=away, v=(3., 0.))
        # the thin braces and tubes between the posts
        m.grid("lv_frame", [[(e[0][0], y0, e[0][1]) for e in path], [(*edge(e, q["floors"][-1])[:1], q["floors"][-1], edge(e, q["floors"][-1])[1]) for e in path]],
               [[(k * 0.5, 3.0) for k in range(n)], [(k * 0.5, 0.0) for k in range(n)]], facing=away)
        for e in path:
            a, b = np.array([e[0][0], y0, e[0][1]]), np.array([e[1][0], e[2], e[1][1]])
            a[1] -= .05
            self._post(m, "lv_outer_white", a, b, .55)
        # the white band along the rim, the name on it (its place from the picture)
        T = [(e[1][0], 0.0, e[1][1]) for e in east]
        rim = east[0][2]
        self._wall_run(m, "lv_outer_white", T, rim - 3.4, rim + 0.4, per=8.0, facing=away)
        z = q["sign_z"]
        x = float(np.interp(z, [t[2] for t in T], [t[0] for t in T]))
        i = min(range(len(T) - 1), key=lambda k: abs((T[k][2] + T[k + 1][2]) / 2 - z))
        d = np.array([T[i + 1][0] - T[i][0], 0.0, T[i + 1][2] - T[i][2]]); d /= math.np_norm(d)
        nrm = np.array([d[2], 0.0, -d[0]]); nrm = nrm if nrm[0] > 0 else -nrm
        right = np.cross(-nrm, (0.0, 1.0, 0.0))
        c, hw, h = np.array([x, rim - 5.0, z]) + nrm * 2.2, right * 12.0, np.array([0.0, 6.0, 0.0])
        self.meshes.setdefault("lv_signs", Mesh("lv_signs")).quad("LIGHT_lv_sign", c - hw, c + hw, c + hw + h, c - hw + h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p: nrm)
        # Stand-offs attach the existing name to the white rim from behind.
        for sign_end in (c - hw * .6, c + hw * .6):
            anchor = sign_end + h * .52
            abutment = []
            for a in (anchor - right * .21, anchor + right * .21):
                xx = float(np.interp(a[2], [p[2] for p in T], [p[0] for p in T]))
                abutment.append(np.array([xx, a[1], a[2]]))
            front = [anchor - right * .21, anchor + right * .21]
            for i in (0, 1):
                a, b = front[i], abutment[i]
                v = np.array([0., .18, 0.])
                m.quad("lv_steel", a-v, a+v, b+v, b-v, (0,1), (0,0), (1,0), (1,1),
                       facing=lambda p: right * (2 * i - 1))
        # the boards' lattice towers above the plaza
        for rows, s in ((north, -1.0), (south, 1.0)):
            zb = s * (self.p["boards"]["z"] + 1.9)
            for e in rows:
                if e[2] < q["end_y"]:
                    continue
                xx = e[0][0]
                # Split at the concourse slab. The lower lattice belongs
                # outside the back wall and the upper one bears on the slab.
                for low, high in zip((y0, 20.6, 28.8, 36.25), (19.3, 27.5, 35.5, e[2])):
                    z0, z1 = edge(e, low)[1], edge(e, high)[1]
                    if low == y0:
                        self._post(m, "lv_white", (xx, y0 - .05, zb), (xx, 35.5, zb), .18)
                    elif low > 36:
                        self._post(m, "lv_white", (xx, low, zb), (xx, high, zb), .18)
                    m.quad("lv_truss", (xx, low, zb), (xx, low, z0), (xx, high, z1), (xx, high, zb),
                           (0, 1), (0, 0), (2 if low > 36 else 1, 0), (2 if low > 36 else 1, 1),
                           facing=lambda p_: np.array([1., 0., 0.]))
        # the end stands' open west sides over the plaza
        for s in (-1.0, 1.0):
            zz = [s * q["end_wall"], s * (q["end_foot"] - 4.5)]
            w = lambda _p: np.array([-1.0, 0.0, 0.0])  # noqa: E731
            m.grid("lv_frame", [[(q["end_x"][0] + 0.5, y0, z) for z in zz], [(q["end_x"][0] + 0.5, q["floors"][-1], z) for z in zz]],
                   [[(abs(z) / 16.0, 1.5) for z in zz], [(abs(z) / 16.0, 0.0) for z in zz]], facing=w)

    def _facade(self):
        """The outside (the 2014, 2019 and 2023 pictures from the west lots, the 2014 ones from the south and from the air). West:
        the suite tower's white frame with, from the north, a stair, louvred panels with a club banner, a stair, the glass under
        the LEVI'S STADIUM sign, a stair, the second panels and banner, a stair; the pergola over it. Its ends: precast to the
        west, dark glass to the field. Elsewhere the gates along the ground, over them the stands' open floors and, over the
        300 level's floors, the white masts up to the rim."""
        q, t = self.p["facade"], self.p["tower"]
        ring = sm._ccw(np.array(footprint()["facade"], float))
        R = list(ring) + [ring[0]]
        L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(R[:-1], R[1:])])])
        m = self.meshes.setdefault("lv_facade", Mesh("lv_facade"))
        outward = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        base_top = GRADE + q["base"]
        m.grid("LIGHT_lv_base", [[(x, y, z) for x, z in R] for y in (GRADE - .5, base_top)],
               [[(s / 26., v) for s in L] for v in (1., 0.)], facing=outward)
        # Triangulate the re-entrant corners instead of scaling each
        # vertex toward midfield, which folded the podium over itself.
        for side in (-1., 1.):
            count = sum(side * z > 0 for x, z in ring)
            # Follow each continuous arc from one midfield cut to the other.
            start = next(i for i, (_, z) in enumerate(ring) if side * z > 0 and side * ring[i - 1][1] < 0)
            half = [tuple(ring[(start + j) % len(ring)]) for j in range(count)]
            if half[0][0] > 0:
                half.reverse()
            half = [(self.tower_back, 0.)] + half + [(121.65, 0.)]
            inset = [(90., 0.), (90., side * 104.), (-78., side * 104.), (-78., 0.)]
            env._flat(m, "lv_concrete", half + inset, base_top - .05, lambda x,z: (x / 8., z / 8.))
        # The arched spans stop at the far bank. Continue the approaches
        # to the actual, slightly skewed edge of the three parking aprons.
        for z in (-87., 0., 87.):
            offsets = (-4.2, 4.2) if z else (-5., 5.)
            a = np.array([(self.tower_back, base_top, z + d) for d in offsets])
            b = np.array([(-162., 6.2, z + d) for d in offsets])
            if z < 0:
                c = np.array([(-193.9 + 7. * (z+d+82.) / 81.5, 2.26623, z+d) for d in offsets])
            else:
                c = np.array([(-193.3 + 13.7 * (z+d+74.5) / 199.5, 2.28656, z+d) for d in offsets])
            m.grid("lv_concrete", [a, b, c], [[(0., v), (1., v)] for v in (0., 6., 9.)], facing=up)
            for i in (0, 1):
                l, r = a[i], b[i]
                h = np.array([0., 6.35, 0.])
                side = np.array([0., 0., 2. * i - 1.])
                m.quad("lv_bridge", l, r, r + h, l + h, (.005,.99), (.995,.99), (.995,.02), (.005,.02), facing=lambda p: side)
                m.quad("lv_balcony", r, c[i], c[i]+[0,1.,0], r+[0,1.,0],
                       (0,1), (5,1), (5,0), (0,0), facing=lambda p: side)
                edge = np.array([l, r, c[i]])
                m.grid("lv_white", [edge, edge - [0,.55,0]], [[(u,v) for u in (0.,5.,8.)] for v in (0.,1.)],
                       facing=lambda p: side)
            # Solar shade across the crest, in three separated tables (air).
            for t0, t1 in ((.338,.435), (.452,.548), (.565,.662)):
                span = []
                for f in (t0, t1):
                    # Follow the opaque top chord of the 32-texel arch.
                    rise = 5.84 - 30. * (f-.5) * (f-.5)
                    span.append(a + f * (b-a) + [0,rise,0])
                m.grid("lv_solar", span, [[(0.,v),(1.,v)] for v in (0.,1.)], facing=up)
            for d in (-3., 3.):
                self._post(m, "lv_white", (-162., GRADE - .08, z+d), (-162., 6.2, z+d), .27)
        # the tower's west face, bay by bay
        xb, Z, top, roof = self.tower_back, t["z"], t["top"], t["canopy"][1]
        out = lambda p_: np.array([-1.0, 0.0, 0.0])  # noqa: E731
        zf = lambda f: -Z + 2 * Z * f  # noqa: E731
        sg = self.meshes.setdefault("lv_signs", Mesh("lv_signs"))

        def cell(mesh, mat, a, b, y0, y1, u, v=(1.0, 0.0), dx=0.0):
            mesh.quad(mat, (xb + dx, y0, a), (xb + dx, y0, b), (xb + dx, y1, b), (xb + dx, y1, a), (u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1]), facing=out)
        for a, b, kind in q["bays"]:
            if kind == "glass":
                cell(m, "LIGHT_lv_curtain", zf(a), zf(b), base_top, q["glass_top"], (0.0, 2.0), (1.0, 0.0))
                cell(m, "lv_facade", zf(a), zf(b), q["glass_top"], top, (0.0, 0.40), (0.25, 0.0))
            elif kind == "stair":
                # Seven flights, with recessed landings behind the outer fins.
                x = .75
                cell(m, "lv_facade", zf(a), zf(b), base_top, top, (.51, .74), (.875, 0.), dx=x)
                for f in (a,b):
                    if f in (0., 1.):
                        continue
                    self._wall_run(m, "lv_white", [(xb,0,zf(f)), (xb+x,0,zf(f))], base_top, top,
                                   facing=lambda p: np.array([0.,0.,1. if f == a else -1.]))
            else:
                cell(m, "lv_facade", zf(a), zf(b), base_top, top, (0., .5))
        for f in sorted({v for a, b, _k in q["bays"] for v in (a, b)}):
            self._post(m, "lv_outer_white", (xb - .5, base_top, zf(f)), (xb - .5, roof - .8, zf(f)), .6)
        m.box("lv_outer_white", np.array([xb - 0.5, roof, 0.0]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.7, 0.8, Z + 0.6), uvscale=0.1, bottom=True)
        # Narrow dividing fins on the louvres. Keep the banner bays clear.
        for f in (.113, .240, .756, .887):
            self._post(m, "lv_outer_white", (xb - .24, base_top, zf(f)), (xb - .24, roof - .8, zf(f)), .31)
        # the name on the louvres over the glass, the two banners on the panels
        sw, sh = 26.0, 6.5
        zc = zf(q["sign_f"])
        cell(sg, "LIGHT_lv_sign", zc - sw / 2, zc + sw / 2, q["sign_y"], q["sign_y"] + sh, (0.0, 1.0), dx=-0.35)
        for k, f in enumerate(q["banners"]):
            cell(sg, "lv_banner", zf(f) - 9.0, zf(f) + 9.0, 12.8, 34.8, (0.5 * k, 0.5 * k + 0.5), dx=-0.35)

    # -- outside -----------------------------------------------------------------------------------------------------
    def _exterior(self):
        m = self.mesh("lv_plaza")
        # One simple polygon on each side of the field, beneath the gates.
        plaza = [(-141., -112.), (-92., -170.), (65., -178.), (149., -109.),
                 (149., 109.), (70., 193.), (-92., 177.), (-141., 112.)]
        for side, arc in ((-1., plaza[:4]), (1., plaza[:3:-1])):
            inner = [(100., 0.), (100., 105. * side), (-95., 105. * side), (-95., 0.)]
            env._flat(m, "lv_plaza", [(-141., 0.)] + arc + [(149., 0.)] + inner, GRADE, lambda x,z: (x / 20., z / 20.))
        # beyond the plaza, the shared environment kit (st3, 2026-09-28): the lots with their cars, the roads, the creek,
        # grass, trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band (the Diablo Range
        # and the Santa Cruz Mountains at their true elevation angles, which _hills drew by hand before)
        self.env_counts = env.dress(self, VENUE, grade=GRADE, keep_out=[plaza], inner=plaza,
                                    eyes=env.shot_eyes(levis_shots()))
        # Keep road ribbons in the full sweep of the west approach and
        # the high pan. Elsewhere the bowl hides the ground outside it.
        roads = self.meshes["env_roads"]
        def road_visible(i):
            x, _, z = roads.P[i]
            return (x > -331. and -1.95 * (x + 331.) < z - 116. and z - 141. < .20 * (x + 331.)
                    or z < 161. and -.63 * (161. - z) < x + 70. < 1.96 * (161. - z))
        for mat, strips in roads.groups.items():
            roads.groups[mat] = [st for st in strips if any(road_visible(i) for i in st)]
        # Distant city blocks are opaque boxes. Retain roofs and all walls
        # facing any part of the stadium or either outside camera path.
        blocks = self.meshes["env_blocks"]
        views = [(-330., 140.), (-260., 116.), (-70., 160.)]
        views.extend((x, z) for x in (-125., 125.) for z in (-150., 150.))
        for mat, strips in blocks.groups.items():
            if not mat.startswith("env_block"):
                continue
            visible = []
            for strip in strips:
                for i in range(0, len(strip) - 2, 2):
                    face = strip[i:i + 4]
                    a, b, c = (np.array(blocks.P[j]) for j in face[:3])
                    nx, _, nz = np.cross(b - a, c - a)
                    if any(nx * (x - a[0]) + nz * (z - a[2]) >= 0. for x, z in views):
                        visible.append(face)
            blocks.groups[mat] = visible
        # Carry the sampled ridge in the silhouette itself: filtering an
        # alpha edge over the whole sky left a straight grey stripe at distance.
        skyline = self.meshes["env_band"]
        samples = (27,26,28,26,22,20,20,22,22,22,23,22,22,24,23,25,26,28,29,29,28,26,25,24,
                   27,26,24,23,23,23,24,22,22,25,26,27,27,27,29,29,30,30,30,30,30,29,29,28)
        for i, ((x, y, z), (u, v)) in enumerate(zip(skyline.P, skyline.UV)):
            if y > GRADE + env.BAND_MID + 1.:
                r = samples[round(u * len(samples)) % len(samples)]
                # Put the crest beyond the haze ring so that it also
                # reaches the horizon from the elevated opening shots.
                skyline.P[i] = (x * 2.5, GRADE + 98. + max(0., (28 - r) * 9.), z * 2.5)
            # Distant terrain receives diffuse skylight on every bearing.
            skyline.N[i] = (0., 1., 0.)
        # A belt of low buildings and tree crowns beyond the parking areas.
        belt = [(655. * math.cos(math.pi * i / 24.), 0., 655. * math.sin(math.pi * i / 24.)) for i in range(49)]
        self._wall_run(self.mesh("lv_plaza"), "lv_skyline", belt, GRADE - .08, 40., per=212., v=(.95, .08))



def build(venue=VENUE, params=None):
    return Levis(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_fan")   # the 2004 boxes on the wall go: no picture has them
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "lv_skyline": ("lv_skyline", CLASS_ALPHA), "lv_bridge": ("lv_bridge", CLASS_ALPHA),
    "lv_seat_front": ("lv_seat_front", CLASS_OPAQUE), "lv_seat_mid": ("lv_seat_mid", CLASS_OPAQUE),
    "lv_seat_back": ("lv_seat_back", CLASS_OPAQUE), "lv_concrete": ("lv_concrete", CLASS_OPAQUE),
    "lv_wall": ("lv_wall", CLASS_OPAQUE), "LIGHT_lv_ribbon": ("LIGHT_lv_ribbon", CLASS_OPAQUE),
    "LIGHT_lv_glass": ("LIGHT_lv_glass", CLASS_OPAQUE), "LIGHT_lv_concourse": ("LIGHT_lv_concourse", CLASS_OPAQUE),
    "lv_entry": ("lv_portal", CLASS_OPAQUE), "lv_dark": ("lv_dark", CLASS_OPAQUE), "lv_black": ("lv_black", CLASS_OPAQUE),
    "LIGHT_lv_suites": ("LIGHT_lv_suites", CLASS_OPAQUE), "LIGHT_lv_press": ("LIGHT_lv_press", CLASS_OPAQUE),
    "lv_balcony": ("lv_balcony", CLASS_ALPHA), "lv_white": ("lv_white", CLASS_OPAQUE), "lv_outer_white": ("lv_white", CLASS_OPAQUE),
    "lv_solar": ("lv_solar", CLASS_OPAQUE), "lv_green": ("lv_green", CLASS_OPAQUE),
    "lv_roof_under": ("lv_roof_under", CLASS_OPAQUE), "lv_truss": ("lv_truss", CLASS_ALPHA),
    "lv_frame": ("lv_frame", CLASS_ALPHA), "lv_steel": ("lv_steel", CLASS_OPAQUE),
    "LIGHT_lv_lights": ("LIGHT_lv_lights", CLASS_OPAQUE), "LIGHT_lv_board_panel": ("LIGHT_lv_board_panel", CLASS_OPAQUE),
    "LIGHT_lv_sign": ("LIGHT_lv_sign", CLASS_ALPHA),
    "lv_sign_back": ("lv_sign_back", CLASS_ALPHA), "lv_band1": ("lv_band1", CLASS_OPAQUE), "lv_band2": ("lv_band2", CLASS_OPAQUE),
    "lv_tunnel_sign": ("lv_tunnel_sign", CLASS_OPAQUE), "LIGHT_lv_end_signs": ("LIGHT_lv_end_signs", CLASS_OPAQUE),
    "lv_partners": ("lv_partners", CLASS_ALPHA), "LIGHT_lv_club": ("LIGHT_lv_club", CLASS_OPAQUE),
    "LIGHT_lv_round": ("LIGHT_lv_round", CLASS_ALPHA), "lv_round_back": ("lv_round_back", CLASS_ALPHA),
    "lv_red": ("lv_red", CLASS_OPAQUE), "lv_gold": ("lv_gold", CLASS_OPAQUE), "lv_soffit": ("lv_soffit", CLASS_OPAQUE),
    "lv_upper_band": ("lv_red", CLASS_OPAQUE), "lv_facade": ("lv_facade", CLASS_OPAQUE), "lv_endglass": ("lv_endglass", CLASS_OPAQUE),
    "LIGHT_lv_curtain": ("LIGHT_lv_curtain", CLASS_OPAQUE), "lv_banner": ("lv_banner", CLASS_OPAQUE),
    "LIGHT_lv_base": ("LIGHT_lv_base", CLASS_OPAQUE), "LIGHT_lv_floors": ("LIGHT_lv_floors", CLASS_OPAQUE),
    "lv_plaza": ("lv_plaza", CLASS_OPAQUE), "lv_ground": ("lv_ground", CLASS_OPAQUE),
    "lv_asphalt": ("lv_asphalt", CLASS_OPAQUE), "lv_road": ("lv_road", CLASS_OPAQUE),
    "lv_building": ("lv_building", CLASS_OPAQUE), "lv_water": ("lv_water", CLASS_OPAQUE),
    **env.materials(VENUE),
    # At stadium scale the creek is screened by its planted banks.
    "env_water": ("env_green", CLASS_OPAQUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "lv_seat_front": (214, 196, 188), "lv_seat_mid": (214, 196, 188), "lv_seat_back": (214, 196, 188),
    "crowd": (224, 204, 206), "lv_concrete": (206, 188, 176), "lv_wall": (230, 212, 214),
    "LIGHT_lv_ribbon": (255, 255, 255), "LIGHT_lv_glass": (190, 176, 255), "LIGHT_lv_concourse": (214, 196, 255),
    "lv_entry": (160, 150, 120), "lv_dark": (190, 176, 150), "lv_black": (200, 190, 170),
    "LIGHT_lv_suites": (200, 186, 255), "LIGHT_lv_press": (210, 196, 240), "lv_balcony": (230, 214, 200),
    "lv_white": (226, 208, 184), "lv_outer_white": (255, 250, 176), "lv_solar": (214, 196, 110), "lv_green": (214, 196, 100),
    "lv_roof_under": (200, 182, 170), "lv_truss": (236, 220, 200), "lv_frame": (230, 212, 150),
    "lv_steel": (214, 196, 150), "LIGHT_lv_lights": (255, 255, 255), "LIGHT_lv_board_panel": (255, 255, 255),
    "jumbo_tron": (255, 255, 255), "LIGHT_lv_sign": (255, 255, 255), "lv_sign_back": (200, 188, 90),
    "lv_band1": (216, 206, 236), "lv_band2": (216, 206, 236), "lv_tunnel_sign": (236, 220, 236), "LIGHT_lv_end_signs": (240, 230, 255),
    "lv_partners": (240, 224, 190), "LIGHT_lv_club": (190, 180, 255), "LIGHT_lv_round": (255, 255, 255), "lv_round_back": (200, 188, 90),
    "lv_red": (214, 198, 190), "lv_gold": (226, 212, 214), "lv_soffit": (190, 176, 150), "lv_upper_band": (232, 216, 216), "lv_facade": (255, 238, 120), "lv_endglass": (240, 226, 130),
    "LIGHT_lv_curtain": (214, 196, 255), "lv_banner": (226, 208, 150),
    "LIGHT_lv_base": (206, 190, 255), "lv_plaza": (226, 206, 120), "lv_ground": (222, 200, 70),
    "lv_asphalt": (220, 200, 90), "lv_road": (220, 200, 90), "lv_building": (220, 200, 100),
    "lv_water": (210, 190, 70),
}
#: the sun at Santa Clara (DESIGN): by day high in the south (-x, +z in this frame), in the afternoon low in the
#: west-south-west, behind the suite tower
SUN = {"d": (-0.23, 0.87, 0.44), "a": (-0.85, 0.50, 0.05), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.93, 0.85), "n": (0.97, 0.99, 1.03)}
#: open air: rain and snow bundles grey everything under the cloud (the field and the bowl included)
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"lv_endglass", "lv_facade", "lv_outer_white", "lv_banner", "lv_frame", "lv_solar", "lv_green", "lv_plaza", "lv_ground", "lv_asphalt", "lv_road",
           "lv_building", "lv_water", "lv_steel", "lv_sign_back"}


DRY_GRASS = (1.10, 0.94, 0.74)


def light(mat, P, N, tod, weather, outside=False, occlusion=None):
    if mat.startswith("env_"):
        out = env.light("env_grass" if mat == "env_water" else mat, P, N, tod, weather, VENUE)
        if mat == "env_grass" and weather != "s":           # the creek's banks and the lots' verges are dry (the 2014 and 2023 pictures)
            for k, f in enumerate(DRY_GRASS):
                out[:, k] = np.clip(out[:, k] * f, 0, 255)
        return out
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
    if mat == "lv_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.55, f)
    tint = TINT[tod]
    if weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat == "lv_facade" and tod == "n":
        # the tower's precast face at night: lit from the lots below, fading up (DESIGN)
        k = np.clip((P[:, 1] - GRADE) / 50.0, 0, 1)
        out[:, 0] = np.clip(120 - 70 * k, 0, 255); out[:, 1] = np.clip(118 - 70 * k, 0, 255); out[:, 2] = np.clip(126 - 70 * k, 0, 255)
    return out


def _rgba(path):
    return official.rgba(path)


def _textures(venue, tod, weather):
    art = ART_DIR
    keys = list(dict.fromkeys(k for k, _c in MATERIALS.values() if not k.startswith("env_")))   # deterministic order
    out = {key: _rgba(art / f"{key}.png") for key in keys}
    out.update(env.textures(venue, tod, weather))
    return out


#: the game's digits on the boards' stat panels (slot spacing, half width, half height, metres) and their height on the
#: panel (a fraction of the board's height)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 1.75, 0.72, 1.15, 0.75
#: the game clock's figures in the box under each end's ribbon: their places from its middle (metres), half width and height
CLOCK_SLOTS = {"digit_clock_1": -0.98, "digit_clock_2": -0.41, "digit_colen": 0.0, "digit_clock_3": 0.41, "digit_clock_4": 0.98}
CLOCK_HW, CLOCK_HH = 0.25, 0.40


def adjust_digits(shape, sc, model):
    """The score onto each board's left panel; the game clock and the play clock into their black boxes under the ribbon behind
    each goal (SOURCED: the 2026 field goal pictures)."""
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
            middle, right, face = model.end_sign_place(1 if n % 2 == 0 else -1)
            middle = middle + face * 0.11
            if mname.startswith("digit_playclock"):
                sm._place_quad(P, UV, quad, middle + right * (4.1 + (-0.33 if mname.endswith("_L") else 0.33)), right, up_, CLOCK_HW, CLOCK_HH)
            elif mname in CLOCK_SLOTS:
                sm._place_quad(P, UV, quad, middle + right * (CLOCK_SLOTS[mname] - 14.0), right, up_, CLOCK_HW, CLOCK_HH)
            else:
                b = model.board_frames[n % 2]
                centre = b["panels"][0] + b["face"] * 0.12 + up_ * (b["height"] * DIGIT_Y) + b["right"] * ((sm.DIGIT_SLOTS.get(mname, 2) - 2) * DIGIT_SLOT)
                sm._place_quad(P, UV, quad, centre, b["right"], up_, DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def flare_points(model):
    """The four flare markers: over the light trusses at their 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT
    (300 m) up (u6's lab 5, PROVED IN GAME at SoFi: no flare discs in the flyover, short night shadows under the feet).
    Out of every Levi's shot too (test: Cameras)."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], sm.FLARE_HEIGHT, best[2]))
    return out


#: the field-level sponsor cloths: job u4's reviewed 2026 league sheet (``nfl2k5_modern_venues_2026.LEAGUE_ART``) over the
#: retail texture, carried to each bundle's weather from the dry bundle as u4 carries it (Highmark's method: the 2026
#: venue art cedes the venue to this model, so without it the kept banners would show the 2004 cloths).
LEAGUE_BANNER = "banner_corp"


def dry_of(name):
    """The dry bundle of the same time of day (s25nr.iff -> s25nd.iff)."""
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


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The Levi's stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "lv_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "lv_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    names = {s.name for s in sc.shapes}
    sc.nodes = [n for n in sc.nodes if n.shape_name in names]
    for shp in (yard, digits):
        if shp is not None:
            sc.shapes.append(shp)
            sc.nodes.append(sb.node_for(tmpl_node, shp.name, shp.name))
    tex = _textures(venue, tod, weather)
    tex_index = {}
    for key, rgba in tex.items():
        sc.textures.append(sb.p8_texture(tex_tmpl, rgba))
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
            C[idxs] = light(mat, P[idxs] / 100.0, N[idxs], tod, weather, outside=mat in OUTSIDE)
            subs.append((mat_ix[mat], sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(strips))))
        shape = sb.static_shape(tmpl_shape, mesh.name, [tuple(p) for p in P], [tuple(x) for x in C],
                                [tuple(u) for u in UV], subs)
        sc.shapes.append(shape)
        sc.nodes.append(sb.node_for(tmpl_node, mesh.name, mesh.name))
    for s in sc.shapes:
        if s.name.startswith("banners_"):
            sm.adjust_banners(s, model)
    if digits is not None:
        adjust_digits(digits, sc, model)
    lights = model.light_points
    glows = [m for m in sc.markers if m.name.startswith("marker_light")]
    for i, m in enumerate(glows):
        p = lights[int(round(i * len(lights) / max(1, len(glows)))) % len(lights)]
        struct.pack_into("<3f", m.record, 0x10, *(v * 100 for v in p))
        # 0x7F210 registers a light glow at every marker whose name holds "light"; u6 and st (labs at SoFi and
        # Highmark, PROVED IN GAME) keep the records and positions but not the word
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
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its cityscape collapsed (the surroundings live in the stadium scene),
    its stadium scene replaced by the Levi's model and its intro cameras rewritten when ``cameras`` gives the shots.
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

#: The field (natural grass: Bermuda and rye, Wikipedia; OSM: West Coast Turf's Ready Play Grass): the retail s25 field is
#: grass already, one flat colour quad between the goal lines. The model paints it mown in 5-yard bands (u runs along
#: the field once the quad's UVs are remapped, in place), the grass outside the field of play, and the 49ers' 2026 end
#: zones and midfield from the league project's art (the u4 SF venue folder), composited over clean grass. Unlike s03,
#: the retail s25 field gives each end its own three textures (endzone_N_* at -z, the north end here, endzone_S_* at +z;
#: PROVED OFFLINE from the nine retail fields), so each end's art goes straight onto its own panels.
FIELD_ART = ART_DIR / "field"
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
ENDZONE_TEXTURES = ("endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")
TEAM_FIELD = ENDZONE_TEXTURES + ("center_logo", "numbers")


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
    """The grass quad between the goal lines: u from 0 at the -z goal line to 1 at the +z one (retail: 0.5 to 1), in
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
    """{material: RGBA} of the 49ers' field art in a league art root (``<root>/<team dir>/venue`` for prefix s25), or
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
    """The Levi's field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "lv_grass.png")
    outside = _rgba(FIELD_ART / "lv_grass_outside.png")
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
    if team and not any(k.startswith("endzone_S_") for k in team):
        # a root with one end's art only: the same art at both ends
        team.update({k.replace("_N_", "_S_"): v for k, v in list(team.items()) if k.startswith("endzone_N_")})
    detail = sm._half_detail if half else (lambda a: a)
    for mat, art in team.items():
        row = rows.get(mat)
        if row is None:
            continue
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        if mat in ENDZONE_TEXTURES:
            a = _weather_look(over_grass(a), weather)
        ml.write_p8(out, system, row, a if mat == "numbers" else detail(a), maximum=cap)
    remap_grass_uv(out, rec)
    if "center_logo" in team:
        from . import nfl2k5_midfield_centre as midfield_centre
        midfield_centre.place(out, rec, VENUE)      # b81: the measured 2026 size
    return bytes(out)


# ------------------------------------------------------------------------------------------------ intro cameras

#: The components each retail s25 intro camera's channel carries (PROVED OFFLINE from the nine retail intro_cameras
#: scenes, identical in all nine): camera 1 moves x, z, pitch and yaw (y constant); camera 2 has no x (it plays on
#: x = 0) and moves y, pitch and yaw; camera 3 has no pitch (it plays level) and moves x, z and yaw; camera 4 only pans
#: (yaw); camera 5 moves x, y, pitch and yaw (z constant). A component a channel lacks plays as 0 (u6, labs 2 and 3).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"},
                             {"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the Levi's flyover, one shot per retail camera.
#: 1: the approach from the west lots toward the suite tower's face and the LEVI'S STADIUM name, gliding in;
#: 2 (on x = 0): a crane rising from behind the south end zone, looking up the field at the north board;
#: 3 (level): a slow pass along the east upper deck's rim level, looking west across the bowl at the suite tower;
#: 4 (a pan from a still eye): over the south-west corner, turning across the bowl and the east stands;
#: 5 (z constant): field level in the north end zone, turning and rising toward the south board.
_APPROACH = dict(eye=(-330.0, 70.0, 140.0), target=(-100.0, 34.0, 0.0), fov=36.0, rates=dict(x=9.0, z=-3.0, yaw=0.6))
_CRANE = dict(eye=(0.0, 8.0, 62.0), target=(0.0, 40.0, -110.0), fov=44.0, rates=dict(y=2.2, pitch=0.9))
_RIM = dict(eye=(78.0, 42.0, -40.0), target=(-80.0, 30.0, 10.0), fov=42.0, rates=dict(z=5.0, yaw=-1.0))
_PAN = dict(eye=(-70.0, 95.0, 160.0), target=(10.0, 20.0, 0.0), fov=42.0, rates=dict(yaw=2.6))
_FIELD_NORTH = dict(eye=(8.0, 3.0, -52.0), target=(0.0, 30.0, 140.0), fov=44.0, rates=dict(yaw=-2.5, y=0.6))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
LV_MOVES = [
    dict(at=4, x=-5, z=-5, yaw=-4.26),
    dict(at=4, yaw=4),
    dict(at=4, x=1.75, yaw=-4),
    dict(at=4, yaw=4),
    dict(at=4, x=-4.84, yaw=-3.13),
]
LV_SHOTS = mm.with_moves([_APPROACH, _CRANE, _RIM, _PAN, _FIELD_NORTH], LV_MOVES)


def levis_shots():
    out = []
    for s, present in zip(LV_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=levis_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s25 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s25 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the Levi's stretch: from the cityscape chunk to the end of the intro cameras."""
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
                                         workers=workers, progress=progress, label="Levi's Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field span

#: the field's fitting ladder (u6's): the marks at full detail down to 64 colours, then at half detail from 256 colours
#: down, then full detail at the fewest colours
FIELD_LADDER = ([(False, c) for c in (256, 128, 96, 64)] + [(True, c) for c in (256, 128, 96, 64, 48, 32)]
                + [(False, c) for c in (48, 32)])
#: the first pass tries only rungs estimated under 0.93 of the span (st's Highmark measurements: the VC-LZ streams run
#: 6 to 10 percent over u6's estimate)
FIELD_SKIP_FIRST = 0.93


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle: the Levi's field, graded by Modern colour when its
    settings are given (painted before the grade and compressed once, as SoFi, MetLife and the 2026 venue art do),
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
    raise sb.ScneBuildError(f"{name}: the Levi's field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_levis_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_levis_receipt/v1"
BUILD_CAPTION = "Levi's Stadium for the 49ers (experimental)"
HELP_TEXT = (
    "The San Francisco 49ers' Levi's Stadium, built as a new model for 49ers home games in every time of day and "
    "weather: the red bowl with the suite tower along the west sideline (club, suites, press level, the solar roof and "
    "its light truss), the steep east upper deck with its lights, the two end-zone 4K video boards with the live feed "
    "and the LEVI'S STADIUM signs, the precast west face and the open steel frame round the other sides, the lots, "
    "Tasman Drive and the hills, and a new pregame flyover with exterior passes. The field is natural grass mown in "
    "5-yard bands with the 2026 venue art's 49ers end zones and midfield when that option is on. The row reads Levi's "
    "Stadium, Santa Clara, CA; the field stays open to rain. The 2026 venue art leaves the 49ers' packages to it. Off "
    "in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Levi's Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Levi's Stadium pins schema")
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
    """retail / applied / foreign for the Levi's stretch of one of the nine bundles."""
    pin = _pin(name)
    e = _entry(archive, _venue_pins()[name])
    if e.size != pin["size"]:
        return "foreign"
    have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
    from . import nfl2k5_model_fan_art as fans
    if fans.applied(have, pin, fan_receipt):
        return "applied"
    if have == pin["model_sha256"]:
        return "applied"
    return "retail" if have == pin["retail_sha256"] else "foreign"


def receipt_path(source):
    return Path(str(source) + ".levis.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Levi's Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s25 row."""
    from . import nfl2k5_levis_venue as lvv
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
        entry = archive.entries[lvv.ROST_OUTER_INDEX]
        row = lvv.rost_state(archive.read(entry.virtual_offset, entry.size))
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
    sb.require(state == ("applied" if enabled else "retail"), f"Levi's Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_levis")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Levi's)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the 49ers stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=levis_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_levis")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s25 to it): the Levi's field, stadium, cameras
    and collapsed cityscape of the nine bundles, and the s25 row. The retail bundles come from ``retail_source``; the
    image's own bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the
    field is composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour
    still recognizes its bytes. ``art_root`` is the 2026 venue art folder: its 49ers end zones and midfield go onto the
    new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_levis_venue as lvv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Levi's Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Levi's Stadium needs retail 49ers packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Levi's Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Levi's bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = lvv.apply_rost(archive)
    if new_colour is not None:
        new_colour["levis"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Levi's Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Levi's Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Levi's Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_levis_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Levi's stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st2-levis.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST2_LEVIS_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
