"""Lucas Oil Stadium model (experimental): the Indianapolis Colts' Lucas Oil Stadium (Indianapolis, opened 2008; HKS with
Walter P Moore) built from scratch as the stadium scene of venue record s11 (retail RCA Dome), all nine bundles (day,
afternoon, night; dry, rain, snow).

Job st3 (2026-09-27), on the U.S. Bank Stadium model's parts (u5's builder, u6's SoFi methods, st's Allegiant stack).
References (Wikipedia, the stadium's own fast facts, Uni-Systems, RateYourSeats' 2026 chart, OpenStreetMap, the Esri
orthophoto, 149 Commons photos 2008 to 2024) are cited in the st3 report. The scene:

* the bowl, measured in job b81 (2026-12-22) from solved photographs of the inside (press box, both end zones, the
  sideline) and checked against 2026 game pictures: the 100 level with its corner covers over the tunnels, the 200 level
  over it, the 300 level, the suites and the upper deck on both sides; the north end's rows, the open walk with the
  arched windows and the field suites, the terrace with the horseshoe under the window; the south end's four levels;
  the names round the bowl, the ribbons, the wall with FOR THE SHOE at the ends; crowd billboards cut at every aisle;
* the gabled roof on the field's axis, drawn closed as the Colts play most games (main, 2026-09-27): the dark underside,
  the two great trusses on four columns, the arches, the daylight strip beside the moving halves, the rows of lamps;
* both end walls in ribbed grey panels with their arched windows, the one in the north with downtown in it, the wordmark over
  each and the Colts' banners;
* the two slanted main boards in opposite corners with a small board on each shoulder and the stadium's name between;
* the brick and limestone fieldhouse on the OpenStreetMap outline with its tall arched windows, the corner towers and
  the wordmark on the facades; the lots, the streets, the rail and downtown;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (with u4's 2026 league cloths), the digit shapes (moved onto the boards' wings), the markers and the materials the
  executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x the east sideline: the visitors' bench; -x the west sideline: the Colts' bench,
where every retail stadium keeps the home sideline props; y up from the field; z along, -z the north end (the window),
+z the south end) and centimetres in the game. The field axis (+z) points to bearing 205.8 degrees (the outline's walls,
INFERRED); the field centre sits 12 m north of the building's centre (the solved photo l137, INFERRED). The row keeps its
indoor word 1 (the roof drawn closed). EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
"""
from __future__ import annotations

from . import nfl2k5_official_marks as official

import hashlib
import json
from . import exact_math as math
import struct
from pathlib import Path

from . import nfl2k5_allegiant_model as ag
from . import nfl2k5_levis_model as lv
from . import nfl2k5_metlife_model as mm
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places
from . import nfl2k5_usbank_model as um

np = um.np

OWNER = "nfl2k5_lucas_oil_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_lucas_oil_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s11"
VENUES = (VENUE,)
#: the street over the field: 25 ft (the stadium's own facts: "Field ... sits 25' below Street Level")
GRADE = 7.62
#: downtown's towers as boxes no larger than this (m2) and no lower than TOWER_MIN_H; the blocks within TOWN_RADIUS
TOWER_AREA = 1200.0
TOWER_MIN_H, TOWN_RADIUS = 60.0, 420.0

Mesh = mm.Mesh
toward_field, up_toward_field, up, down = mm.toward_field, mm.up_toward_field, mm.up, mm.down
sha = um.sha
plan_loop = um.plan_loop
_FOOTPRINT = None


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


# ------------------------------------------------------------------------------------------------ parameters

#: b81: the stands measured on three solved pictures of the empty stadium (Commons, 2022-01-10: the press box, the north and the south
#: goal line; the field's lines land within 5 px at 1,920 px) and the straight overhead photo of 2025-09-06 (the field wall and the
#: aisles, 10.7 px a metre). A ray is (front x, front z, back x, back z, aisle), east half; the west half mirrors it. North (-z) is
#: the window's end; the field suites stand at the south end.
#: the 100 level from the south-east corner round to the middle of the north end
LOWER_E = ((31.4, 61.0, 42.0, 80.0, 0), (34.2, 57.0, 52.0, 70.0, 1), (35.0, 50.6, 56.6, 56.0, 1), (36.7, 39.5, 58.0, 42.5, 1), (38.2, 25.9, 58.8, 28.0, 1),
           (38.2, 18.7, 58.8, 19.6, 1), (38.2, 5.9, 58.8, 6.4, 1), (38.2, -5.9, 58.8, -6.4, 1), (38.2, -18.7, 58.8, -19.6, 1),
           (38.2, -25.9, 58.8, -28.0, 1), (36.7, -39.5, 58.0, -42.5, 1), (35.0, -50.6, 56.6, -56.0, 1), (34.2, -55.4, 52.0, -70.0, 1),
           (31.4, -58.8, 44.0, -86.0, 0))
NORTH = ((26.5, -60.8, 38.0, -91.5, 0), (25.6, -60.8, 27.4, -92.0, 1), (12.9, -60.8, 13.2, -92.0, 1), (0.0, -60.8, 0.0, -92.0, 1))
SOUTH = ((-26.4, 66.7, -36.4, 80.7, 0), (-24.6, 66.7, -24.6, 80.7, 1), (-11.0, 66.7, -11.0, 80.7, 1), (0.0, 66.7, 0.0, 80.7, 1),
         (11.0, 66.7, 11.0, 80.7, 1), (24.6, 66.7, 24.6, 80.7, 1), (26.4, 66.7, 36.4, 80.7, 0))
#: the 200 level, the suites' and the 300 level's front, the club level, from the middle of the south end round to the north-east column
CLUB_E = ((0.0, 83.2, 0.0, 95.6, 0), (7.6, 83.2, 7.6, 95.6, 1), (22.3, 83.2, 23.0, 95.6, 1), (39.6, 83.0, 44.0, 95.2, 1), (50.0, 74.6, 60.6, 85.6, 1),
          (57.2, 64.0, 69.6, 70.0, 1), (59.3, 55.2, 70.0, 57.5, 1), (59.3, 41.7, 70.0, 43.0, 1), (59.3, 27.6, 70.0, 28.4, 1), (59.3, 18.7, 70.0, 19.2, 1),
          (59.3, 5.8, 70.0, 6.0, 1), (59.3, -5.8, 70.0, -6.0, 1), (59.3, -18.7, 70.0, -19.2, 1), (59.3, -27.6, 70.0, -28.4, 1), (59.3, -41.7, 70.0, -43.0, 1),
          (59.3, -55.2, 70.0, -57.5, 1), (57.0, -65.0, 69.0, -70.5, 1), (50.6, -77.0, 60.6, -85.6, 1), (45.6, -88.0, 50.6, -98.0, 1))
UPPER1_E = ((0.0, 100.7, 0.0, 107.0, 0), (6.4, 100.7, 6.4, 107.0, 1), (19.4, 100.7, 19.6, 107.0, 1), (32.4, 100.7, 33.0, 107.0, 1), (47.6, 100.4, 50.6, 107.6, 1),
            (58.6, 93.0, 65.0, 99.6, 1), (68.8, 82.0, 76.6, 88.4, 1), (74.8, 70.6, 83.2, 74.0, 1), (75.7, 58.1, 84.4, 59.4, 1), (75.7, 45.2, 84.4, 46.0, 1),
            (75.7, 32.3, 84.4, 32.8, 1), (75.7, 19.4, 84.4, 19.7, 1), (75.7, 6.5, 84.4, 6.6, 1), (75.7, -6.5, 84.4, -6.6, 1), (75.7, -19.4, 84.4, -19.7, 1),
            (75.7, -32.3, 84.4, -32.8, 1), (75.7, -45.2, 84.4, -46.0, 1), (75.7, -58.1, 84.4, -59.4, 1), (74.8, -70.6, 83.2, -74.0, 1),
            (67.6, -83.0, 75.0, -89.4, 1), (57.6, -94.6, 63.4, -101.0, 1), (50.4, -102.0, 54.6, -109.0, 1))
#: the 400 and 500 level on the sides, the deck under each arched window
# Fit the tier to the narrowest part of the side wall before generating
# billboards. Clipping its last rows individually broke the rake at the rim.
UPPER_E = tuple((82.6, z, 101.55, z, 1) for z in (82.0, 71.0, 58.1, 45.2, 32.3, 19.4, 6.5, -6.5, -19.4, -32.3, -45.2, -58.1, -71.0, -82.0))
DECK_S = tuple((x, 97.5, x * 0.97, 117.4, 1) for x in (-38.4, -25.0, -12.5, 0.0, 12.5, 25.0, 38.4))
DECK_N = tuple((x, -89.3, x * 0.97, -112.2, 1) for x in (38.2, 33.0, 20.5, 6.8, -6.8, -20.5, -33.0, -38.2))

PARAMS = dict(
    wall=dict(height=1.6, z_s=62.3),
    lower=dict(y0=2.3, y1=8.0, rows=24, bend=0.25, d0=0.5),
    north=dict(y0=2.3, y1=10.3, rows=34, bend=0.20, d0=0.5),
    south=dict(y0=4.0, y1=7.8, rows=16, bend=0.10, d0=0.5, fascia=(3.0, 3.8)),
    club=dict(y0=9.4, y1=13.0, rows=12, bend=0.0, d0=0.4, fascia=(7.5, 9.45)),
    #: over the 200 level: the white edge, the lit suites, the ribbon, the white wall under the 300 level
    suites=dict(edge=(12.7, 13.7), glass=(13.7, 17.1), ribbon=(17.1, 18.5), back=2.4, out=0.9),
    upper1=dict(y0=20.7, y1=26.2, rows=10, bend=0.0, d0=0.4, fascia=(18.5, 20.5)),
    #: the club level over the 300 level: the edge with the ring of honor, two lit floors, the 500 level's white edge
    clubs=dict(d=4.4, edge=(28.4, 29.6), low=(26.2, 28.4), high=(29.6, 33.3)),
    upper=dict(y0=34.9, y1=50.2, rows=26, bend=0.06, d0=0.4, fascia=(33.3, 34.6), back_wall=1.2),
    deck_s=dict(y0=31.8, y1=45.4, rows=23, bend=0.0, d0=0.4, fascia=(30.0, 31.5)),
    deck_n=dict(y0=20.0, y1=30.4, rows=26, bend=0.0, d0=0.4, fascia=(17.4, 19.7)),
    shoe=dict(x=5.6, rows=(5, 17)),
    bar=dict(z=-100.4, y=(10.4, 17.4), x=40.6),
    strip=dict(x=(-11.5, 19.5), north=(17.45, 18.95, -89.36), south=(17.1, 18.5, 96.48)),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=4.0, rows_per_grid=4),
    #: the four steel columns, the two great trusses that carry the roof's halves, the arches across the opening (the drone picture:
    #: the middle one at midfield, the outer ones 64 m from it), the lamps, the daylight between the moving and the fixed roof
    columns=dict(x=45.4, z=(-104.0, 111.0), w=5.6, foot=16.0, top=52.0),
    big=dict(x=46.8, y=(52.0, 75.4), bay=21.6),
    arches=dict(z=(-64.0, 0.0, 64.0), depth=7.5, small=(-103.0, -90.0, -77.0, -51.0, -38.5, -25.5, -12.8, 12.8, 25.5, 38.5, 51.0, 77.0, 90.0, 103.0), small_depth=3.6),
    lights=dict(x=71.0, y=57.6, z=(6.0, 62.0), step=7.0, w=6.0, h=2.6),
    clerestory=dict(x=49.4, y=(62.8, 66.5), z=62.0),
    inside=dict(ridge=83.6, fall=0.170, x=48.8, fixed=62.0, fixed_fall=0.150),
    #: the gabled roof (Uni-Systems; the stadium's facts: two panels 160 ft east to west by 600 ft north to south): the
    #: ridge on the axis 82 m over the street (270 ft overall, American Football Wiki, INFERRED), the panels falling
    #: ``p1`` to their outer edges, the fixed roof ``p2`` beyond them to the eaves (DESIGN, pass 1).
    roof=dict(ridge=89.9, panel_w=48.8, p1=0.18, p2=0.40, depth=6.0, station=9.0, ridge_x=0.0,
              ridge_z_w=-112.0, ridge_z_e=136.0, truss_depth=9.0, truss_w=4.0),
    #: the north window (Uni-Systems: 214 ft wide; sill, springing and crown measured on the solved picture from the south goal line)
    window=dict(w=66.0, h=32.0, sill=31.0, arch=6.6, cols=6),
    #: the south facade's fixed arched window over the south gate (l056, l059); inside it stands behind the south deck
    south_window=dict(w=66.0, h=38.0, sill=16.0, arch=7.0),
    south_inside=dict(z=118.0, w=67.0, sill=45.6, h=17.8, arch=5.6),
    #: the two main boards in the south-east and north-west corners, on the same pictures: a picture leaning like a parallelogram between
    #: two dark wedges, a small board over each end of it, the stadium's name between them, a ribbon below
    boards=dict(c=(70.6, 97.4), screen=(-2.5, 21.9), lean=7.0, y=(34.7, 46.4), frame=(-9.8, 23.1), top=50.8, aux=(8.4, 3.6), name=(0.2, 13.4), ribbon=(31.9, 33.7), rib=(-12.0, 28.0)),
    signs=dict(w=15.4, h=7.4, y=66.8),
    facade=dict(base=7.0, clerestory=9.0, arch_band=(0.18, 0.86)),
    #: the corner towers (the orthophotos and l048: square limestone-capped towers at the four corners)
    towers=dict(size=22.0, extra=6.0),
    #: the wordmark on the facades (the Commons file's aspect, 2000 x 618)
    logo=dict(w=30.0, h=9.3),
    roof_letters=dict(x=(8.0, 40.0), z=(90.0, -60.0)),
    #: the trusses standing on the fixed roof (l056, l059: six a side, about 4 m high at the panels rising to 9 m at the
    #: eaves; DESIGN)
    outer_trusses=dict(count=6, z=(-92.0, 118.0), w=1.2, h=(4.0, 9.0)),
    #: the titles hang under the two outer arches, six a side (the drone picture)
    banners=dict(w=4.4, h=7.6, x=(-33.0, -21.0, -9.4, 9.4, 21.0, 33.0)),
    flag=dict(at=(-60.0, -24.0), size=(6.0, 10.5)),
    sky=dict(radius=1900.0, points=48, height=800.0),
)


#: the underside of the fixed roof: (half width, from z, to z, rows), the outline's steps on both sides less half a metre
CEILING_STEPS = ((49.3, -117.0, -110.0, 2), (83.9, -110.0, -107.3, 2), (87.0, -107.3, -103.9, 2), (90.6, -103.9, -82.8, 2),
                 (101.8, -82.8, 106.0, 7), (90.4, 106.0, 127.6, 2), (88.0, 127.6, 131.6, 2), (84.7, 131.6, 134.2, 2), (60.6, 134.2, 140.8, 2))
#: meshes that belong to the outside: everything else has to stay inside the walls
OUTER = ("env_", "los_plaza", "los_facade", "los_glass", "los_roof", "los_towers", "los_sky", "los_trusses_out", "los_window_out", "los_flag", "usb_")


def _inside(P, x, z):
    """Is (x, z) inside the closed polygon P?"""
    a, b = P, np.roll(P, -1, axis=0)
    cut = (a[:, 1] > z) != (b[:, 1] > z)
    a, b = a[cut], b[cut]
    return bool(np.count_nonzero(x < a[:, 0] + (z - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])) % 2)


def _reach(P, z, east):
    """How far from the axis the outline P stands at z, on the east or the west side."""
    a, b = P, np.roll(P, -1, axis=0)
    cut = (a[:, 1] > z) != (b[:, 1] > z)
    a, b = a[cut], b[cut]
    x = a[:, 0] + (z - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return float(x.max()) if east else float(-x.min())


def _west(rows):
    return [(-fx, fz, -bx, bz, a) for fx, fz, bx, bz, a in reversed(rows)]


class LucasOil(um.USBank):
    GRADE = GRADE
    TOWER_AREA = TOWER_AREA
    TOWER_MIN_H, TOWN_RADIUS = TOWER_MIN_H, TOWN_RADIUS
    PARAMS = PARAMS

    def footprint(self):
        return footprint()

    rays = staticmethod(lv.Levis.rays)
    profiles = staticmethod(lv.Levis.profiles)
    aisle_u = lv.Levis.aisle_u
    _wall_run = lv.Levis._wall_run
    _floor_run = lv.Levis._floor_run
    board_crop = lv.Levis.board_crop
    FEED_U, FEED_V = lv.Levis.FEED_U, lv.Levis.FEED_V

    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        self.meshes, self.markers, self.light_points = {}, {}, []
        half = list(LOWER_E) + list(NORTH)
        self.lower_rows = half + _west(half[:-1])
        self.north_i = range(len(LOWER_E) - 1, len(LOWER_E) + 2 * len(NORTH))
        self.loop, self.depths, self.aisles = self.rays(self.lower_rows)
        a, b = self.profiles(self.depths, p["lower"]), self.profiles(self.depths, dict(p["north"], rows=p["lower"]["rows"]))
        self.lower_profiles = [b[i] if i in self.north_i else a[i] for i in range(len(self.loop))]
        self.secs = [dict(lower=pr) for pr in self.lower_profiles]

    def mesh(self, name):
        return self.meshes.setdefault(name, Mesh(name))

    def section(self, lp):
        return self.secs[min(range(len(self.loop)), key=lambda i: abs(self.loop[i].s - lp.s))]

    # -- the gabled roof --------------------------------------------------------------------------------------------
    def roof_top(self, x, z):
        """The roof's top over (x, z): level along the axis, falling ``p1`` across the retractable panels and ``p2``
        across the fixed roof beyond them."""
        q = self.p["roof"]
        ax = abs(x - q["ridge_x"])
        if ax <= q["panel_w"]:
            return q["ridge"] - q["p1"] * ax
        return q["ridge"] - q["p1"] * q["panel_w"] - q["p2"] * (ax - q["panel_w"])

    def _roof(self):
        """The roof's top over the whole outline, in four grids across the building: the fixed roof west, the two panels on the
        ridge, the fixed roof east (the panels' standing seams, the fixed membrane). Its underside is ``_ceiling``'s."""
        q = self.p["roof"]
        st = self._roof_stations()
        cuts = [-q["panel_w"], 0.0, q["panel_w"]]
        top_m = self.meshes.setdefault("usb_roof_top", Mesh("usb_roof_top"))
        parts = [(-1e9, cuts[0], "los_fixed_top"), (cuts[0], cuts[1], "los_panel_top"), (cuts[1], cuts[2], "los_panel_top"),
                 (cuts[2], 1e9, "los_fixed_top")]
        for lo, hi, mat in parts:
            rows_t, rows_uv = [], []
            for z, xa, xb in st:
                a, b = max(xa, lo), min(xb, hi)
                if b - a < 0.5:
                    if len(rows_t) >= 2:
                        top_m.grid(mat, rows_t, rows_uv, facing=up)
                    rows_t, rows_uv = [], []
                    continue
                xs = list(np.linspace(a, b, 4))
                rows_t.append([(x, self.roof_top(x, z), z) for x in xs])
                rows_uv.append([(x / 12.0, z / 12.0) for x in xs])
            if len(rows_t) >= 2:
                top_m.grid(mat, rows_t, rows_uv, facing=up)

    # -- the stands (b81) -------------------------------------------------------------------------------------------------
    def _entries(self, key, loop):
        """Aisles with access from the concourse, indexed by distance round this tier."""
        doors = {}
        for lp in loop[1:-1]:
            x, z = abs(lp.x), abs(lp.z)
            if key == "low" and x >= 35 and z in (50.6, 25.9, 5.9):
                doors[lp.s] = (16, 24)
            elif key == "decks" and x < 38:
                doors[lp.s] = (0, 4)
            elif key == "upa" and (z in (58.1, 32.3, 6.5, 82.0) or (lp.z > 99 and x in (6.4, 32.4))):
                doors[lp.s] = (0, 4)
            elif key in ("upbe", "upbw") and z in (71.0, 45.2, 19.4):
                doors[lp.s] = (0, 4)
            elif key == "club" and lp.z >= 83 and x in (7.6, 22.3, 39.6):
                doors[lp.s] = (0, 6)
        return doors

    def _seating(self, m, loop, profiles, doors, all_profiles):
        """Keep the original row profiles and crowd bands. Clip both edges of a stair
        opening to its cheeks, including openings shared by two sector meshes."""
        self._crowd(m, loop, profiles)
        cuts = {j: doors[lp.s] for j, lp in enumerate(loop) if lp.s in doors}
        if not cuts:
            self._rows_surface(m, loop, profiles)
            return
        first, last = next(iter(cuts.values()))
        R = len(profiles[0]) - 1
        width = 1.32
        def point(j, k):
            return np.array(self.at(loop[j], *profiles[j][k]))
        def edge(j, k, direction):
            a = point(j, k)
            b = point(j + direction, k)
            return a + (b - a) * (width / math.dist(a, b))

        # Move just the endpoint pair of each affected fan strip along that strip.
        for st in m.groups.get("crowd", []):
            for j in cuts:
                lp = loop[j]
                for i, other in ((0, 2), (-2, -4)):
                    base = np.array(m.P[st[i]])
                    if not (profiles[j][first][1] <= base[1] - self.p["crowd"]["lift"] + 0.01 < profiles[j][last][1]):
                        continue
                    if abs((base[0]-lp.x)*lp.nz - (base[2]-lp.z)*lp.nx) > 0.8:
                        continue
                    t = (width + 0.13 - self.p["crowd"]["aisle"]/2) / math.dist(base, m.P[st[other]])
                    for values in (m.P, m.UV):
                        for r in (0, 1):
                            a, b = st[i+r], st[other+r]
                            values[a] = tuple((1-t)*np.array(values[a]) + t*np.array(values[b]))

        step = self.p["seats"]["rows_per_grid"]
        ks = sorted(set(range(0, R, step)) | {first, last, R})
        # Straight rakes need only the ends of each material and entrance.
        if all(abs(pr[0][1]+pr[-1][1]-2*pr[R//2][1]) < 1.e-6 for pr in profiles):
            ks = sorted({0, first, last, R} | {k for k in ks if k and
                         any(k-step < R*r <= k for r in (.34,.68))})
        for a, b in zip(ks, ks[1:]):
            mat = "los_seat_" + ("front" if a < R*0.34 else "mid" if a < R*0.68 else "back")
            breaks = sorted({0, len(loop)-1} | (set(cuts) if first <= a < last else set()))
            for u, v in zip(breaks, breaks[1:]):
                pts, uv = [], []
                for k in (a,b):
                    pp, tt = [], []
                    for j in range(u,v+1):
                        p, t = point(j,k), self.aisle_u(loop[j].s)
                        if j in cuts and first <= a < last:
                            direction = 1 if j == u else -1
                            p = edge(j,k,direction)
                            t += direction * width/math.dist(point(j,k), point(j+direction,k))
                        pp.append(p)
                        tt.append((t,k/self.p["seats"]["rows_per_v"]))
                    pts.append(pp)
                    uv.append(tt)
                m.grid(mat, pts, uv, facing=up_toward_field)

        # Build each stair once, using both adjacent rays even at a mesh seam.
        for j in cuts:
            if j == len(loop)-1:
                continue
            lp = loop[j]
            y, h = profiles[j][first][1], profiles[j][last][1]
            A, B = point(j, first), point(j, last)
            # The walls and floor share the precise cut edges on the raked corners.
            idx = next(i for i,p in enumerate(self.loop) if p.s == lp.s)
            left, right = [], []
            for side, pair in ((-1,left),(1,right)):
                for k, centre in ((first,A),(last,B)):
                    other = self.loop[idx+side]
                    target = self.at(other, *all_profiles[idx+side][k])
                    pair.append(centre + (target-centre) * (width/math.dist(centre,target)))
            V = np.array([0.,1.,0.])
            H = h-y
            sill = 0.78 if last < R else 0.46
            for a, b in (left, right):
                m.quad("los_precast", a,b-H*V,b+sill*V,a+sill*V,
                       (0,1),(1,1),(1,0),(0,0),facing=lambda p: A-p)
            a,b = left
            c,d = right
            m.quad("los_concrete",a,c,d-H*V,b-H*V,(0,0),(1,0),(1,1),(0,1),facing=up)
            m.quad("LIGHT_los_concourse", b-H*V,d-H*V,d,b,(0,1),(0.43,1),(0.43,0),(0,0),facing=toward_field)
            m.quad("los_precast", b,d,d+sill*V,b+sill*V,(0,1),(0.5,1),(0.5,0),(0,0),facing=toward_field)

    def _rows_surface(self, m, loop, profiles):
        """The seats every ``seats.rows_per_grid`` rows in three bands by depth, u one repeat per section, the steps under every
        aisle."""
        rows, R = self.p["seats"]["rows_per_grid"], len(profiles[0]) - 1
        ks = list(range(0, R, rows)) + [R]
        pts = [[self.at(lp, *pr[k]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), k / self.p["seats"]["rows_per_v"]) for lp in loop] for k in ks]
        a = min(range(len(ks)), key=lambda i: abs(ks[i] - 0.35 * R))
        b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - 0.68 * R)))
        for mat, i0, i1 in (("los_seat_front", 0, a), ("los_seat_mid", a, b), ("los_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    def _tier(self, key, rows, q, front=None, base=0.0, per=44.0, u0=0.0, closed_ends=True):
        """A tier on its measured rays: its front wall (``front`` the material, one picture every ``per`` metres, its middle at arc
        length ``u0`` from the middle of the ray list), the ledge, the seats and people, its end walls."""
        loop, depths, aisles = self.rays(rows)
        prof = self.profiles(depths, q)
        doors = self._entries(key, loop)
        keep = self.loop, self.aisles
        self.loop, self.aisles = loop, aisles
        n, half = len(loop) - 1, loop[-1].s / 2 + u0
        for i in range(0, n, 5):
            idx = list(range(i, min(i + 5, n) + 1))
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            m = self.mesh(f"los_{key}{i:02d}")
            if front:
                y0, y1 = q["fascia"]
                k = len(rows) // 2                                  # does the ray list run with the reader's right hand?
                way = (rows[k][0] - rows[k - 1][0]) * (rows[k][1] - rows[k][3]) + (rows[k][1] - rows[k - 1][1]) * (rows[k][2] - rows[k][0])
                way = 1.0 if way > 0 else -1.0
                us = [0.5 + way * (lp.s - half) / per for lp in lps]
                m.grid(front, [[(lp.x, y0, lp.z) for lp in lps], [(lp.x, y1, lp.z) for lp in lps]], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]],
                       facing=toward_field)
                m.grid("los_precast", [[(lp.x, y1, lp.z) for lp in lps], [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                       [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.1) for lp in lps]], facing=up_toward_field)
            if key in ("club", "upbe", "upbw", "upa", "decks"):
                # A pale coping above the fascia, set back to the leading edge of the seats.
                P = [self.at(lp, pr[0][0], pr[0][1]) for lp,pr in zip(lps,prs)]
                for j,(a,b) in enumerate(zip(P,P[1:])):
                    axis = (np.array(b)-a)/math.dist(a,b)
                    a = a + axis * (1.32 if lps[j].s in doors else 0.)
                    b = b - axis * (1.32 if lps[j+1].s in doors else 0.)
                    h = np.array([0.,0.64,0.])
                    m.quad("los_precast",a,b,b+h,a+h,(0,1),(2,1),(2,0),(0,0),facing=toward_field)
            self._seating(m, lps, prs, doors, prof)
        if key in ("upbe", "upbw"):
            # The last two rows along the press windows have seats for the press,
            # with no fan billboards across the front of the glazing.
            for i in range(0, n, 5):
                deck = self.mesh(f"los_{key}{i:02d}")
                def press_row(st):
                    pts = [deck.P[j] for j in st]
                    return max(abs(p[2]) for p in pts)<58.1 and min(p[1] for p in pts)>prof[0][-3][1]
                deck.groups["crowd"] = [st for st in deck.groups["crowd"] if not press_row(st)]
        if closed_ends:
            m = self.mesh(f"los_{key}_ends")
            for lp, pr, s_ in ((loop[0], prof[0], -1.0), (loop[-1], prof[-1], 1.0)):
                along = np.array([-lp.nz, 0.0, lp.nx]) * s_
                step = max(1, q["rows"] // 4)
                hi = [self.at(lp, d, y + 0.5) for d, y in pr[:-1:step]+[pr[-1]]]
                lo = [self.at(lp, max(0.0, d), max(base, q.get("fascia", (0.0,))[0] + (y - pr[0][1]) * 0.6)) for d, y in pr[:-1:step]+[pr[-1]]]
                uv = [[(k / 3.0, 1.0) for k in range(len(hi))], [(k / 3.0, 0.0) for k in range(len(hi))]]
                self._two(m, "los_concrete", lo, hi, uv[0], uv[1], along)
        self.loop, self.aisles = keep
        return loop, prof

    def _flat(self, m, mat, x0, x1, y0, y1, z, sz, uv=(0.0, 1.0, 0.0, 1.0)):
        """A flat panel across the building at ``z`` that the field reads (``sz`` the end's side), picture ``uv`` u0, u1, v0, v1."""
        f = np.array([0.0, 0.0, -float(sz)])
        a, b = (x1, x0) if sz > 0 else (x0, x1)                    # looking south, east is on the left
        u0, u1, v0, v1 = uv
        m.quad(mat, (a, y0, z), (b, y0, z), (b, y1, z), (a, y1, z), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda _p: f)

    def _wall(self):
        """The blue field wall: the club's name along both sides, FOR THE SHOE at both ends, the dark ways out in the four corners
        under their covers."""
        q = self.p["wall"]
        h, m = q["height"], self.mesh("los_wall")
        side = [(35.0, 50.6), (36.7, 39.5), (38.2, 25.9), (38.2, 5.9), (38.2, -5.9), (38.2, -25.9), (36.7, -39.5), (35.0, -50.6), (34.2, -55.4)]
        for sx in (1.0, -1.0):
            P = [(sx * x, z) for x, z in [(34.2, 57.0)] + side]
            us = [0.5 + sx * z / 118.0 for _x, z in P]
            m.grid("los_wall", [[(x, 0.0, z) for x, z in P], [(x, h, z) for x, z in P]], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=toward_field)
        for sz, z, x in ((-1.0, -60.8, 26.5), (1.0, q["z_s"], 26.4)):
            self._flat(m, "los_wall_end", -x, x, 0.0, h, z, sz)
        # the corners: the way out between the end wall and the side wall, its cover over the first rows
        for sz, a, b in ((1.0, (34.2, 57.0), (26.4, 62.3)), (-1.0, (34.2, -55.4), (26.5, -60.8))):
            for sx in (1.0, -1.0):
                pa, pb = np.array([sx * a[0], 0.0, a[1]]), np.array([sx * b[0], 0.0, b[1]])
                e = pb - pa
                L = float(math.np_norm(e))
                e = e / L
                n = np.array([-e[2], 0.0, e[0]])
                n = n if math.np_dot(n, pa) > 0 else -n             # out of the field
                r = np.cross(n, (0.0, 1.0, 0.0))                     # the reader's right, looking out
                c = (pa + pb) / 2
                f = lambda _p, n=n: -n  # noqa: E731
                w = 2.7
                for s_, t in ((-1.0, L / 2), (1.0, L / 2)):          # blue wall either side of the opening
                    A, B = c + r * s_ * w, c + r * s_ * t
                    A, B = (A, B) if s_ > 0 else (B, A)
                    up_ = np.array([0.0, h, 0.0])
                    m.quad("los_wall", A, B, B + up_, A + up_, (0.27, 1.0), (0.29, 1.0), (0.29, 0.0), (0.27, 0.0), facing=f)
                top = np.array([0.0, 3.0, 0.0])
                m.quad("los_portal", c - r * w + n * 0.1, c + r * w + n * 0.1, c + r * w + n * 0.1 + top, c - r * w + n * 0.1 + top, (0, .24), (.5, .24), (.5, .01), (0, .01), facing=f)
                y0, y1, dp = np.array([0.0, 3.0, 0.0]), np.array([0.0, 5.6, 0.0]), 8.0
                fl, fr, bl, br = c - r * (w + 0.4) + y0, c + r * (w + 0.4) + y0, c - r * (w + 0.4) + n * dp + y1, c + r * (w + 0.4) + n * dp + y1
                m.quad("los_cover", fl, fr, br, bl, (0, 1), (1, 1), (1, 0), (0, 0), facing=up)
                # Radiused mouth below the printed canopy. Keep the entire sign
                # plane fixed, with the spring points on the field-wall coping.
                V = np.array([0.,1.,0.])
                offsets = (-3.1,-2.7,-2.48,-2.,-1.3,0.,1.3,2.,2.48,2.7,3.1)
                rise = (1.6,1.6,2.09,2.48,2.72,2.85,2.72,2.48,2.09,1.6,1.6)
                rim = [c+r*x+V*y for x,y in zip(offsets,rise)]
                m.grid("los_concrete", [[c+r*x+y0 for x in offsets],rim],
                       [[(x/2.,v) for x in offsets] for v in (0.,1.)], facing=f)
                m.grid("los_precast", [rim[1:-1],[a+n*.1 for a in rim[1:-1]]],
                       [[(x,v) for x in offsets[1:-1]] for v in (.2,.7)], facing=down)
                for edge,rear,direction in ((fl,bl,-1.),(fr,br,1.)):
                    base = edge-y0
                    radius = .57
                    arc = [(0.,0.),(.5,.134),(.866,.5),(1.,1.)]
                    shoulder = [radius*(direction*r*x - V*y) for x,y in arc]
                    m.grid("los_concrete",[[a+d for a in (edge,rear)] for d in shoulder],
                           [[(0,i/6.),(2,i/6.)] for i in range(4)],facing=up)
                    m.grid("los_concrete",[[edge+d for d in shoulder],
                                          [base+up_+r*(direction*radius*x) for x,y in arc]],
                           [[(x,v) for x,y in arc] for v in (0,1)],facing=f)
                    inside = c+r*w*direction
                    m.quad("los_concrete",inside,inside+n*.1,inside+n*.1+up_,inside+up_,
                           (0,1),(.1,1),(.1,0),(0,0),facing=lambda p: -direction*r)
                    D = direction*r*radius
                    self._two(m,"los_dark",[base+up_+D,rear-3.*V+D],[edge+shoulder[-1],rear+shoulder[-1]],
                              [(0,1),(1,1)],[(0,0),(1,0)],r*direction)
                m.quad("los_dark", fl-.12*V, fr-.12*V, br-.12*V, bl-.12*V,
                       (0,1),(1,1),(1,0),(0,0),facing=down)

    def _stands(self):
        """The 100 level round the sides and the north end, the south end's rows over the field suites, the 200 and the 300 level, the
        500 level on the sides, the deck under each arched window."""
        p = self.p
        # the 100 level on its two profiles
        loop, prof = self.loop, self.lower_profiles
        doors = self._entries("low", loop)
        n = len(loop) - 1
        for i in range(0, n, 5):
            idx = list(range(i, min(i + 5, n) + 1))
            m = self.mesh(f"los_low{i:02d}")
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            m.grid("los_concrete", [[(lp.x, p["wall"]["height"], lp.z) for lp in lps], [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                   [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.1) for lp in lps]], facing=up_toward_field)
            self._seating(m, lps, prs, doors, prof)
            for lp, pr in zip(lps[:-1],prs[:-1]):
                if lp.s not in self.aisles or (abs(lp.z)>50.6 and abs(lp.x)>14):
                    continue
                rows = [2,8,14] if lp.s in doors else [2,12,22]
                vertical = np.array([0.,1.,0.])
                mid = [np.array(self.at(lp,*pr[k])) for k in rows]
                m.grid("los_precast", [[pt+vertical*h for pt in mid] for h in (0.82,0.94)],
                       [[(u,v) for u in (0.,1.,2.)] for v in (0.6,0.23)],facing=toward_field)
                for pt in mid:
                    delta = np.array([-lp.nz,0.,lp.nx])*0.055
                    m.quad("los_precast",pt-delta,pt+delta,pt+delta+vertical*0.82,pt-delta+vertical*0.82,
                           (0.1,1),(0.2,1),(0.2,0),(0.1,0),facing=toward_field)
        self._tier("south", list(reversed(SOUTH)), p["south"], "los_fascia", per=36.0, u0=9.0)      # three whole names between the tunnel hoods
        # the field suites under it
        m = self.mesh("los_field_suites")
        y0, y1 = p["wall"]["height"] - 0.08, p["south"]["fascia"][0]
        z0, z1 = p["wall"]["z_s"], 68.6
        self._flat(m, "LIGHT_los_glass", -26.4, 26.4, y0, y1, z1, 1.0, (0.0, 3.0, 0.0, 1.0))
        for x in np.linspace(-26.4, 26.4, 9)[1:-1]:
            m.quad("los_precast", (x,y0,z0),(x,y0,z1),(x,y1,z1),(x,y1,66.7),
                   (0,1),(1,1),(1,0),(0.7,0),facing=toward_field)
        for x in (-26.45, 26.45):                          # the two end walls: nothing of the lawn shows past the glass
            m.quad("los_dark", (x,y0-0.4,z0), (x,y0-0.4,z1+0.1), (x,y1,z1+0.1), (x,y1,z0), (0,1),(1,1),(1,0),(0,0),
                   facing=lambda p, x=x: (-math.copysign(1.0, x), 0.0, 0.0))
        for a, b in ((63.0,64.2),(64.65,65.85)):
            m.quad("LIGHT_los_glass",(-26.4,y0+0.29,a),(26.4,y0+0.29,a),(26.4,y0+0.29,b),(-26.4,y0+0.29,b),
                   (0,1),(4,1),(4,0.53),(0,0.53),facing=up)
            self._flat(m,"los_concrete",-26.4,26.4,y0,y0+0.29,a,1,(0,10,0,0.1))
        self._flat(m,"los_precast",-26.4,26.4,y0,1.75,66.6,1,(0,10,0,1))
        m.quad("los_concrete", (-26.4, y0, z0), (26.4, y0, z0), (26.4, y0, z1), (-26.4, y0, z1), (0, 0), (7, 0), (7, 0.8), (0, 0.8), facing=up)
        m.quad("los_dark", (-26.4, y1, 66.7), (26.4, y1, 66.7), (26.4, y1, z1), (-26.4, y1, z1), (0, 0), (7, 0), (7, 0.8), (0, 0.8), facing=down)
        for sx in (1.0, -1.0):
            m.quad("los_concrete", (sx * 26.4, 0.0, z0), (sx * 26.4, 0.0, 66.7), (sx * 26.4, y1, 66.7), (sx * 26.4, y1, z0), (0, 1), (0.6, 1), (0.6, 0), (0, 0),
                   facing=lambda _p, s=sx: np.array([-s, 0.0, 0.0]))
        club = _west(CLUB_E[1:]) + list(CLUB_E)
        loop, prof = self._tier("club", club, p["club"], "los_club_wall", base=7.0, per=44.0)
        self._floor(loop, [pr[-1][0] for pr in prof], 0.0, 2.4, p["club"]["y1"])
        # the walk between the south end's rows and the 200 wall
        m = self.mesh("los_walks")
        m.quad("los_entry", (-36.4, 7.6, 80.7), (36.4, 7.6, 80.7), (39.6, 7.6, 83.), (-39.6, 7.6, 83.),
               (0,.28),(6,.28),(6,.71),(0,.71),facing=up)
        m.grid("los_concrete",[[(x,7.6,t) for x in (-39.6,-22.3,-7.6,7.6,22.3,39.6)]
                               for t in (83.,83.2)],
               [[(i,v) for i in range(6)] for v in (0,.1)],facing=up)
        self._flat(m, "los_web", -36.4, 36.4, 7.8, 8.78, 80.7, 1, (0,22,0,1))
        self._flat(m, "los_concrete", -36.4, 36.4, 7.6, 7.8, 80.7, 1)
        # Keep the stairs clear, with the accessible bays between them.
        for a,b in ((-35.,-24.),(-21.,-9.),(-6.,6.),(9.,21.),(24.,35.)):
            self._flat(m,"los_entry",a,b,7.6,8.46,81.57,1,(0,1,.77,.99))
        # the walk behind the 100 level's last row round the sides and the corners, the corners beside the south end's rows
        ring = [(r_[0], r_[1]) for r_ in club]
        half_ = [self.at(lp, pr[-1][0], 0.0) for lp, pr in zip(self.loop[:len(LOWER_E)], self.lower_profiles)]
        for s in (1.0, -1.0):
            A = [(s * x, 0.0, z) for x, _y, z in half_]
            B = [lv.Levis._to_ring(a_, ring) for a_ in A]
            self._floor_run(m, "los_concrete", A, B, 7.9)
            m.grid("los_precast", [[(x+s*0.14,y,z) for x,_,z in A[:13]] for y in (7.9,8.5)],
                   [[(j*2,v) for j in range(13)] for v in (1,0)], facing=toward_field)
            corner, lengths, cuts = self.rays([(s*31.4,61.,s*42.,80.,1),
                                                (s*26.4,66.7,s*36.4,80.7,1)])
            outer = self.profiles(lengths, dict(p["lower"],rows=p["south"]["rows"]))[0]
            inner = self.profiles(lengths,p["south"])[1]
            original = self.loop,self.aisles
            self.loop,self.aisles = corner,cuts
            self._rows_surface(m,corner,[outer,inner])
            self._crowd(m,corner,[outer,inner])
            self.loop,self.aisles = original
            m.quad("los_concrete",(s*31.4,1.6,61.),(s*26.4,1.6,62.3),
                   self.at(corner[1],*inner[0]),self.at(corner[0],*outer[0]),
                   (0,0),(1,0),(1,0.5),(0,0.5),facing=up_toward_field)
            m.quad("los_concrete", (s * 36.4, 7.7, 80.7), (s * 42.0, 7.9, 80.0), (s * 45.4, 7.7, 79.0), (s * 39.8, 7.7, 83.2), (0, 0), (0.7, 0), (1, 0.3), (0.4, 0.4), facing=up)
            m.quad("los_concrete", (s * 37.8, 10.3, -91.4), (s * 45.8, 10.3, -87.8), (s * 51.0, 10.3, -98.4), (s * 40.4, 10.3, -101.0), (0, 0), (1, 0), (1, 1.4), (0, 1.4), facing=up)
        up1 = _west(UPPER1_E[1:]) + list(UPPER1_E)
        self.up1 = self._tier("upa", up1, p["upper1"], "los_precast", base=18.5, per=8.0)
        for sx in (1.0, -1.0):
            rows = [(sx * a, b, sx * c, d, e) for a, b, c, d, e in UPPER_E]
            rows = rows if sx > 0 else list(reversed(rows))
            lp_, pr_ = self._tier("upbe" if sx > 0 else "upbw", rows, p["upper"], "los_club_wall", base=33.0, per=44.0, closed_ends=False)
            m = self.mesh("los_rim")
            y = p["upper"]["y1"]
            # Close the press box from the last row to the actual underside.
            xx = sx*UPPER_E[0][2]
            top = self.roof_under(xx,0.)
            f = lambda p: np.array([-sx,0.,0.])
            for a,b,on in ((-82.,-58.1,False),(-58.1,58.1,True),(58.1,82.,False)):
                m.grid("LIGHT_los_glass" if on else "los_endwall",
                       [[(xx,h,t) for t in (a,b)] for h in (y+.55,y+2.8)],
                       [[(t/16.,v) for t in (a,b)] for v in (1,0)],facing=f)
            for mat,base,cap in (("los_precast",y,y+.55),("los_roof_under",y+2.8,top)):
                m.grid(mat,[[(xx,h,t) for t in (-82.,82.)] for h in (base,cap)],
                       [[(0,v),(16,v)] for v in (1,0)],facing=f)
            # the pale sheet that closes each end of the side
            for sz in (1.0, -1.0):
                if sx*sz > 0:
                    # Fold the screen-side cheek round the back of the casing.
                    # Its first edge meets the upper tier and the far end meets the shell.
                    corners = [(82.6,82.,36.),(85.6,85.4,47.),(81.,91.,48.),
                               (78.9,91.8,48.),(78.9,109.6,48.)]
                else:
                    # Two more seating sections under the lights in the opposite corners.
                    rows_ = [(sx*x,sz*t,sx*u,sz*v,1) for x,t,u,v in
                             ((82.6,82.,89.6,90.),(71.,90.,78.,98.),(59.,97.,66.,105.))]
                    rake = dict(p["upper"], rows=12, y1=pr_[0][12][1], fascia=(33.86,34.6))
                    self._tier("return" + ("e" if sx>0 else "w"), rows_, rake, "los_precast",
                               per=6.,closed_ends=False)
                    corners = [(59.,97.,46.),(66.,105.,49.5),(71.,109.6,49.5)]
                m.grid("los_concrete", [[(sx*x,y,sz*t) for x,t,y in corners],
                                       [(sx*x,33.86,sz*t) for x,t,y in corners]],
                       [[(i,v) for i in range(len(corners))] for v in (0.19,0.89)], facing=toward_field)
                if sx*sz>0:
                    m.quad("los_concrete",(sx*82.6,33.3,sz*82.),(sx*79.55,33.3,sz*89.37),
                           (sx*79.55,33.9,sz*89.37),(sx*82.6,33.86,sz*82.),
                           (0,1),(2,1),(2,0),(0,0),facing=toward_field)
                # Close the exposed rake along the side deck. Turn its last
                # edge into the rear wall of the corner seating.
                end = [(82.6,82.,34.9),(90.,82.,40.8)]
                if sx*sz < 0:
                    end += [(89.6,90.,rake["y1"]),(78.,98.,rake["y1"]),(66.,105.,rake["y1"])]
                    # One triangle between the two rakes.
                    A,B,C = [np.array([sx*x,h,sz*z]) for x,z,h in end[:3]]
                    tri = (A,B,C)
                    m.strip("los_concrete",[m.v(u,(u[0]/4.,u[2]/4.)) for u in tri])
                    end = end[1:]
                else:
                    end += [(89.,85.,47.),(85.6,85.4,47.)]
                m.grid("los_concrete", [[(sx*x,yy if high else 33.86,sz*t) for x,t,yy in end]
                                        for high in (False,True)],
                       [[(i,v) for i in range(len(end))] for v in (1,0)],facing=toward_field)
        self._tier("decks", list(reversed(DECK_S)), p["deck_s"], "los_precast", base=28.0, per=8.0)
        m = self.mesh("los_rim")
        m.quad("los_roof_under",(-38.4,30.,97.5),(38.4,30.,97.5),
               (38.,33.3,108.7),(-38.,33.3,108.7),(0,0),(8,0),(8,1),(0,1),facing=down)
        self.terrace = self._tier("deckn", list(DECK_N), p["deck_n"], None, base=17.0)

    def _floor(self, loop, depths, d0, d1, y, mat="los_concrete", facing=up):
        n = len(loop) - 1
        for i in range(0, n, 10):
            idx = range(i, min(i + 10, n) + 1)
            edges = [[self.at(loop[j], depths[j]+d, y) for j in idx] for d in (d0,d1)]
            # No intermediate vertices under a straight run of suite flooring.
            keep = [k for k in range(len(idx)) if k in (0,len(idx)-1) or any(
                abs(math.dist(a[k-1],a[k])+math.dist(a[k],a[k+1])-math.dist(a[k-1],a[k+1])) > 1.e-6
                for a in edges)]
            edges = [[a[k] for k in keep] for a in edges]
            self._floor_run(self.mesh(f"los_walks{i:02d}"), mat, *edges, y, facing=facing)

    def _bay_floor(self,m,sx,x0,x1,y):
        # The wheelchair pad, its two curbs and the returns at each end.
        cross = ((x0,0.,.25),(x0,.07,.28),(x1,.07,.71),(x1,0.,.74))
        first = len(m.P)
        m.grid("los_entry",[[(sx*x,y+h,z) for z in (-54.,54.)] for x,h,v in cross],
               [[(0,v),(9,v)] for x,h,v in cross],facing=up)
        for side in (0,1):
            order = (0,1,3,2) if (sx>0)==bool(side) else (2,3,1,0)
            m.strip("los_entry",[first+2*i+side for i in order])

    def _suites(self):
        """Between the 200 and the 300 level the suites with the ribbon over them; over the 300 level the club level's edge with the
        ring of honor and its lit floors."""
        q = self.p["suites"]
        club = _west(CLUB_E[1:]) + list(CLUB_E)
        loop, depths, _a = self.rays(club)

        def band(name, mat, d, y0, y1, per, v=(1.0, 0.0), lp_=loop, dp=depths, middle=True, sides=(0.0, 0.0)):
            N, H = len(lp_) - 1, lp_[-1].s / 2
            P = [self.at(lp, dd + d, 0.0) for lp, dd in zip(lp_, dp)]
            S = np.concatenate([[0.0], np.cumsum([math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(P[:-1], P[1:])])])
            for i in range(0, N, 10):
                idx = list(range(i, min(i + 10, N) + 1))
                us = [(0.5 if middle else 0.0) - (S[j] - S[-1] / 2) / per + (sides[0] if 2 * j < N else sides[1] if 2 * j > N else sum(sides) / 2)
                      for j in idx]
                self.mesh(f"los_{name}{i:02d}").grid(mat, [[(P[j][0], y0, P[j][2]) for j in idx], [(P[j][0], y1, P[j][2]) for j in idx]],
                                                    [[(u, v[0]) for u in us], [(u, v[1]) for u in us]], facing=toward_field)
        band("suites", "los_precast", 0.05, *q["edge"], 8.0)
        band("suites", "LIGHT_los_glass", q["back"], *q["glass"], 16.0)
        # The west and the east half begin and end between two words: at the gap beside the north terrace and at the south score strip,
        # which hides the step between them (12/24: "S COLTS" stood at the gap).
        band("suites", "LIGHT_los_ribbon", q["out"], *q["ribbon"], 60.0, sides=(0.170, -0.3415))
        # The walk from the last row to the suites, and under the decks the concourse floor from the 100 level to the outer walls:
        # no camera looks down behind a stand to the lawn.
        self._floor(loop, depths, -0.05, q["back"] + 0.1, q["glass"][0] - 0.05)
        self._floor(self.loop, self.depths, -0.05, 25.5, 7.6, "los_dark")
        path = ((38.0, -116.0), (60.0, -116.0), (60.0, -109.4), (83.6, -109.4), (83.6, -106.7), (86.6, -106.7))
        for sx in (-1.0, 1.0):                             # and the foot of the north wall behind the corner towers
            for (x0, z0), (x1, z1) in zip(path[:-1], path[1:]):
                n = (0.0, 0.0, 1.0) if z0 == z1 else (-sx, 0.0, 0.0)
                self.mesh("los_landings").quad("los_dark", (sx * x0, 5.0, z0), (sx * x1, 5.0, z1), (sx * x1, 10.6, z1), (sx * x0, 10.6, z0),
                                               (0, 1), (3, 1), (3, 0), (0, 0), facing=lambda p, n=n: n)
        self._floor(loop, depths, q["out"], q["back"], q["ribbon"][0], "los_dark", down)
        self._floor(loop, depths, q["out"], 6.4, q["ribbon"][1], "los_roof_under")
        band("suites", "los_precast", q["out"], 18.5, 19.0, 6.0)
        band("suites", "los_precast", 3.5, 18.5, 19.18, 6.0)

        c = self.p["clubs"]
        loop1, depths1, _a = self.rays(_west(UPPER1_E[1:]) + list(UPPER1_E))
        zero = [0.0] * len(loop1)
        # The ring of honor begins and ends between a horseshoe and a name (12/24: "03-16" and "TED MARCHIBR" stood at the north gaps).
        band("clubs", "los_names", c["d"], *c["edge"], 116.25, lp_=loop1, dp=zero, sides=(0.067, 0.067))
        band("clubs", "LIGHT_los_glass", 0.6, *c["low"], 16.0, lp_=loop1, dp=depths1)
        self._floor(loop1, zero, c["d"], 9.4, c["edge"][0], "los_dark", down)
        # Behind the corner ribbons the high suites step back to the display line.
        inset = [max(0., (170.-abs(lp.x)-abs(lp.z))/(abs(lp.nx)+abs(lp.nz))-8.)
                 if abs(lp.x)>47. and abs(lp.z)>77. else 0. for lp in loop1]
        self._floor_run(self.mesh("los_landings"), "los_roof_under",
                        [self.at(lp,c["d"],0.) for lp in loop1],
                        [self.at(lp,d+8.,0.) for lp,d in zip(loop1,inset)],c["edge"][1])
        band("clubs", "LIGHT_los_glass", 8.0, *c["high"], 16.0, lp_=loop1, dp=inset)
        # Companion chairs and wheelchair spaces on the straight landings.
        # Continuous handrails outside the bays leave a clear passage behind.
        m = self.mesh("los_landings")
        for sx in (-1.,1.):
            face = lambda p: np.array([-sx,0.,0.])
            for x,y in ((71.,18.5),(80.1,29.6)):
                for offset,mat,h,v0,v1,repeat in (
                        (.06,"los_web",1.02,1.,0.,30), (1.1,"los_entry",.86,.99,.77,9)):
                    m.grid(mat,[[(sx*(x+offset),yy,z) for z in (-54.,54.)] for yy in (y+(.07 if offset>1. else 0.),y+h)],
                           [[(0,v),(repeat,v)] for v in (v0,v1)],facing=face)
                self._bay_floor(m,sx,x+.13,x+2.1,y)
            self._bay_floor(m,sx,73.56,75.64,18.5)
            m.grid("los_web",[[(sx*73.5,h,z) for z in (-54.,54.)] for h in (19.18,19.75)],
                   [[(0,v),(34,v)] for v in (1,0)],facing=face)
            # Door reveals at the aisle heads. Stay inside the existing fascia.
            for z in (-32.3,-6.5,6.5,32.3):
                jamb = ((75.3,-1.2),(75.6,-1.2),(75.6,1.2),(75.3,1.2))
                m.grid("los_entry",[[(sx*x,h,z+dz) for x,dz in jamb] for h in (18.57,20.47)],
                       [[(u,v) for u in (.02,.06,.44,.48)] for v in (.24,.01)],facing=face)
            for z in (-39.,-13.,13.,39.):
                # Recessed pairs of doors between the glass suite fronts.
                m.quad("los_entry",(sx*83.56,29.6,z-1.35),(sx*83.56,29.6,z+1.35),
                       (sx*83.56,32.25,z+1.35),(sx*83.56,32.25,z-1.35),
                       (.04,.24),(.46,.24),(.46,.01),(.04,.01),facing=face)
        # A return at each suite divider catches the light in front of the glass.
        for rays, dist, recess, face, limits in (
                (loop, depths, q["back"], q["out"], q["glass"]),
                (loop1, depths1, 0.6, -0.6, c["low"]),
                (loop1, inset, 8.0, 6.9, c["high"])):
            bottom, top = limits
            for i, (lp, depth) in enumerate(zip(rays, dist)):
                if i in (0,len(rays)-1) and limits == c["low"]:
                    continue
                m = self.mesh(f"los_piers{i//10:02d}")
                a, b = depth+face, depth+recess
                m.quad("los_precast", self.at(lp,a,bottom), self.at(lp,b,bottom),
                       self.at(lp,b,top), self.at(lp,a,top), (0,1),(0.22,1),(0.22,0),(0,0),
                       facing=toward_field)
        # the ceiling over the club level: under the 500 level's front on the sides, under the south deck
        self._floor(loop1, inset, 6.4, 8.4, c["high"][1], "los_dark", down)

    def _north(self):
        """Under the north terrace: its edge with the score strip, the open bar with its arched windows, the horseshoe of white seats."""
        m = self.mesh("los_north")
        q, d = self.p["bar"], self.p["deck_n"]
        y0, y1 = d["fascia"]
        X = 39.4
        z = DECK_N[0][1]
        self._flat(m, "los_concrete", -X, X, y1 - 0.7, y1, z, -1.0, (0.0, 10.0, 0.0, 0.1))
        self._flat(m, "LIGHT_los_ribbon", -X, X, y0, y1 - 0.7, z, -1.0, (0.332, 0.332 + 2 * X / 60.0, 0.0, 1.0))      # a whole panel on each side of the score strip
        m.quad("los_concrete", (-X, y1, z), (X, y1, z), (X, y1 + 0.3, z - 0.5), (-X, y1 + 0.3, z - 0.5), (0, 0), (10, 0), (10, 0.1), (0, 0.1), facing=up)
        m.quad("los_dark", (-X, y0, z), (X, y0, z), (X, y0, q["z"]), (-X, y0, q["z"]), (0, 0), (10, 0), (10, 1.4), (0, 1.4), facing=down)
        self._flat(m, "LIGHT_los_bar", -q["x"], q["x"], *q["y"], q["z"], -1.0)
        m.quad("los_concrete", (-q["x"], q["y"][0], q["z"]), (q["x"], q["y"][0], q["z"]), (38.0, q["y"][0], -91.8), (-38.0, q["y"][0], -91.8), (0, 0), (10, 0), (10, 1), (0, 1), facing=up)
        for sx in (1.0, -1.0):
            f = lambda _p, s=sx: np.array([-s, 0.0, 0.0])  # noqa: E731
            m.quad("los_dark", (sx * X, q["y"][0], z), (sx * X, q["y"][0], q["z"]), (sx * X, y0, q["z"]), (sx * X, y0, z), (0, 1), (1, 1), (1, 0), (0, 0), facing=f)
        # Front rail and the open bar's recessed arcade. Use the existing lit
        # back wall behind the reveals, with the five bays centred on its windows.
        self._flat(m,"los_precast",-X,X,y1+0.30,y1+0.92,z-0.5,-1,(0,14,0,1))
        self._flat(m,"los_web",-37.9,37.9,10.4,11.38,-92.1,-1,(0.,24.,0.,1.))
        self._flat(m,"los_web",-X,X,16.55,17.4,z-0.42,-1,(0.,20.,0.,1.))
        for x in (-37.,-24.,24.,37.):
            self._flat(m,"los_precast",x-0.32,x+0.32,10.4,17.4,-93.5,-1,(0,0.12,0,1))
        for x in (-18.,-9.,0.,9.,18.):
            curve = [math.pi*i/8 for i in range(9)]
            m.grid("los_concrete", [[(x+4.38*math.cos(t),10.4+4.8*math.sin(t),zz) for t in curve]
                                   for zz in (q["z"],q["z"]+1.12)],
                   [[(i/4,v) for i in range(9)] for v in (0.,0.28)], facing=down)
        lps, prof = self.terrace
        pr, x = prof[len(prof) // 2], self.p["shoe"]["x"]
        a, b = self.p["shoe"]["rows"]
        P = [[(s * x, pr[k][1] + 0.34, DECK_N[0][1] - pr[k][0] + 0.2) for s in (-1.0, 1.0)] for k in (a, b)]
        for name, deck in self.meshes.items():
            if not name.startswith("los_deckn") or "crowd" not in deck.groups:
                continue
            def masks_shoe(st):
                points = [deck.P[i] for i in st]
                return (max(abs(p[0]) for p in points) < 6.8
                        and min(p[1] for p in points) < pr[b][1]
                        and max(p[1] for p in points) > pr[a][1])
            deck.groups["crowd"] = [st for st in deck.groups["crowd"] if not masks_shoe(st)]
        self.mesh("los_shoe").grid("los_shoe", P, [[(0.0, 1.0), (1.0, 1.0)], [(0.0, 0.0), (1.0, 0.0)]], facing=up_toward_field)
        # the score strips over the ribbons at both ends
        (x0, x1), m = self.p["strip"]["x"], self.mesh("los_strips")
        self.board_frames = []
        for sz, key in ((-1.0, "north"), (1.0, "south")):
            y0, y1, z = self.p["strip"][key]
            a, b = (x0, x1) if sz < 0 else (-x1, -x0)
            self._flat(m, "LIGHT_los_score", a, b, y0, y1, z - sz * 0.12, sz)
            self.board_frames.append(dict(centre=np.array([0.0, (y0 + y1) / 2, z - sz * 0.2]), right=np.array([-sz, 0.0, 0.0]), face=np.array([0.0, 0.0, -sz])))

    # -- the roof seen from inside -------------------------------------------------------------------------------------------
    def roof_under(self, x, z):
        q = self.p["inside"]
        ax = abs(x)
        return q["ridge"] - q["fall"] * ax if ax <= q["x"] else q["fixed"] - q["fixed_fall"] * (ax - q["x"])

    def _ceiling(self):
        """The dark sheet under the moving halves and the fixed roof, the wall between them with its daylight."""
        q, c = self.p["inside"], self.p["clerestory"]
        m = self.mesh("los_ceiling")
        zs = np.linspace(self.north_wall_z(), self.p["south_inside"]["z"], 19)
        # The two halves share the ridge. Map a daylight strip per transverse bay,
        # from the dim horseshoe end to the brighter end over the field suites.
        xx = (-q["x"], 0., q["x"])
        for a,b,band in ((0,5,0),(5,7,1),(7,10,2),(10,18,3)):
            m.grid("LIGHT_los_deck", [[(x,self.roof_under(x,z),z) for x in xx] for z in zs[a:b+1]],
                   [[(x/10.4,(band+(.984 if j%2 else .016))/4.) for x in xx] for j in range(a,b+1)], facing=down)
        bands = []
        for X, z0, z1, n in CEILING_STEPS:                       # the fixed roof's underside follows the outline's steps, half a metre inside
            z0, z1 = max(z0,zs[0]), min(z1,zs[-1])
            if z0 < z1:
                bands += [(-X, -q["x"], (z0,z1)), (q["x"], X, (z0,z1))]
        for x0, x1, zz_ in bands:
            m.grid("los_roof_under", [[(x,q["fixed"]-q["fixed_fall"]*(abs(x)-q["x"]),z)
                                      for x in (x0,x1)] for z in zz_], [[(x / 9.36, z / 12.8) for x in (x0, x1)] for z in zz_], facing=down)
        for s in (1.0, -1.0):
            f = lambda _p, s=s: np.array([-s, 0.0, 0.0])  # noqa: E731
            X = s*q["x"]
            zz = [zs[0], -c["z"], c["z"], zs[-1]]
            top = self.roof_under(q["x"], 0.0)
            for y0, y1 in ((q["fixed"], c["y"][0]), (c["y"][1], top)):
                m.grid("los_roof_under", [[(X, y0, z) for z in zz], [(X, y1, z) for z in zz]], [[(z / 13.0, y0 / 13.0) for z in zz], [(z / 13.0, y1 / 13.0) for z in zz]], facing=f)
            for a, b in ((zz[0], zz[1]), (zz[2], zz[3])):
                m.quad("los_roof_under", (X, c["y"][0], a), (X, c["y"][0], b), (X, c["y"][1], b), (X, c["y"][1], a), (a / 13.0, 0.3), (b / 13.0, 0.3), (b / 13.0, 0), (a / 13.0, 0), facing=f)
            m.quad("LIGHT_los_clerestory", (X, c["y"][0], zz[1]), (X, c["y"][0], zz[2]), (X, c["y"][1], zz[2]), (X, c["y"][1], zz[1]), (0, 0.80), (12, 0.80), (12, 0.14), (0, 0.14), facing=f)

    def _tuck(self):
        """Every point of the inside stays half a metre behind the outer walls and under the roof."""
        P = self.outline()
        self.tucked = 0
        for name, m in self.meshes.items():
            if name.startswith(OUTER):
                continue
            for i, p in enumerate(m.P):
                x, y, z = (float(v) for v in p)
                if y < -3.0:
                    continue
                z = max(-116.9, min(140.6, z))
                if not (_inside(P, x + (0.4 if x > 0 else -0.4), z) and _inside(P, x, z)):
                    for k in range(1, 60):
                        if _inside(P, x - (1 if x > 0 else -1) * (0.25 * k - 0.4), z):
                            x -= (1 if x > 0 else -1) * 0.25 * k
                            break
                if y > 28.0 and name.startswith(("los_up", "los_steel")):    # nothing shows where the outline steps in between two of these points
                    reach = min(
                        _reach(P, z + dz, x > 0) for dz in (-4.0, 0.0, 4.0)) - 0.4 if -80.0 < z < 84.0 else 110.0
                    x = max(-reach, min(reach, x))
                y = min(y, self.roof_top(x, z) - 0.4)
                if (x, y, z) != tuple(float(v) for v in p):
                    m.P[i] = type(p)((x, y, z)) if isinstance(p, (tuple, list)) else np.array([x, y, z])
                    self.tucked += 1

    def _two(self, m, mat, lower, upper, uvl, uvu, n):
        """One lattice seen from both sides."""
        m.grid(mat, [lower, upper], [uvl, uvu], facing=lambda _p: n)
        strip = m.groups[mat][-1]
        # One degenerate triangle reverses winding without changing the diagonal.
        m.strip(mat, [strip[0]] + strip)

    def _steel(self):
        """The two great trusses, the three arches with their lighter neighbours, the four columns with their struts."""
        b, a, c = self.p["big"], self.p["arches"], self.p["columns"]
        m = self.mesh("los_steel")
        zs = [self.north_wall_z(), -75.6, -32.4, 0.0, 32.4, 75.6, self.p["south_inside"]["z"]]
        for s in (1.0, -1.0):
            X = s * b["x"]
            # Deeper end bays over the bearings, shallower web across midfield.
            chords = [b["y"][0] + rise for rise in (0.,0.,7.,7.6,7.,0.,0.)]
            self._two(m, "los_bigtruss", [(X, h, z) for h,z in zip(chords,zs)], [(X, self.roof_under(X,z), z) for z in zs], [(z / b["bay"] / 2, 1.0) for z in zs], [(z / b["bay"] / 2, 0.0) for z in zs], (1, 0, 0))
        xs = [-b["x"], 0.0, b["x"]]
        for z in a["z"] + a["small"]:
            big = z in a["z"]
            d, per = (a["depth"], 6.1) if big else (a["small_depth"], 3.8)
            y = [self.roof_under(x, z) for x in xs]
            if big:
                m.grid("los_web", [[(x,h-d,z+t) for x,h in zip(xs,y)] for t in (-1.6,1.6)],
                       [[(x/5.,v) for x in xs] for v in (0,1)], facing=down)
                if z:
                    for x in self.p["banners"]["x"]:
                        ends = (x-2.2,x+2.2)
                        h = self.roof_under(x,z)-d-.4
                        self._two(m,"los_concrete",[(u,h,z) for u in ends],
                                  [(u,self.roof_under(u,z)-d,z) for u in ends],
                                  [(0,1),(1,1)],[(0,0),(1,0)],(0,0,1))
            for off in ((-1.6, 1.6) if big else (0.0,)):
                self._two(m, "los_web", [(x, h - d, z + off) for x, h in zip(xs, y)], [(x, h, z + off) for x, h in zip(xs, y)], [(x / per, 1.0) for x in xs], [(x / per, 0.0) for x in xs], (0, 0, 1))
        for z in (-97.25,-90.,-74.5,-60.5,-39.5,-11.5,11.5,39.5,60.5,74.5,90.,97.25):       # under the fixed roof
            for s in (1.0, -1.0):
                # The lamp bridge is carried by the shallow webs between fixtures.
                xx = [s*48.8, s*(86.15 if abs(z)>90 else 90.3 if abs(z)>82 else 101.55)]
                if abs(z)<90:
                    xx.insert(1,s*(self.p["lights"]["x"]-.78))
                y = [62.-.15*(abs(x)-48.8) for x in xx]
                self._two(m, "los_web", [(x, h - (0.9 if abs(z) < 90 else 2.6), z) for x, h in zip(xx, y)], [(x, h, z) for x, h in zip(xx, y)], [(x / 4.0, 1.0) for x in xx], [(x / 4.0, 0.0) for x in xx], (0, 0, 1))
        w = c["w"] / 2
        for zc in c["z"]:
            for s in (1.0, -1.0):
                xc = s * c["x"]
                m2 = self.mesh("los_columns")
                foot = self.p["bar"]["y"][0] if zc < 0 else 33.6
                H = c["top"] - foot
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    p0 = np.array([xc + dx * w, 0.0, zc + dz * w])
                    e = np.array([abs(dz) * w, 0.0, abs(dx) * w])
                    lo, hi = np.array([0, foot, 0]), np.array([0, c["top"], 0])
                    self._two(m2, "los_column", [p0 - e + lo, p0 + e + lo], [p0 - e + hi, p0 + e + hi], [(0, H / 17.6), (1, H / 17.6)], [(0, 0), (1, 0)], (dx, 0, dz))
                # Closed bearing from the suite slab or foundation to the four legs.
                ring = [(xc+u*w,zc+v*w) for u,v in ((1,1),(1,-1),(-1,-1),(-1,1),(1,1))]
                # Orient each ribbed face left to right as seen from the field.
                sz = math.copysign(1.,zc)
                us = (0.,-s,sz-s,sz,0.)
                base = 0. if zc < 0 else 33.3
                m2.grid("los_endwall", [[(x,y,z) for x,z in ring] for y in (base,foot)],
                        [[(u,v) for u in us] for v in ((foot-base)/8.,0.)],
                        facing=lambda p: p-np.array([xc,p[1],zc]))
                m2.quad("los_concrete",*((x,foot,z) for x,z in ring[:4]),
                        (0,1),(1,1),(1,0),(0,0),facing=up)
                if zc>0:
                    m2.quad("los_concrete",(xc-w,foot,zc+w),(xc+w,foot,zc+w),
                            (xc+w,foot,118.),(xc-w,foot,118.),(0,0),(1,0),(1,1),(0,1),facing=down)
                # the struts from the column's shoulder to the great truss and out under the fixed roof
                inward = -1.0 if zc > 0 else 1.0
                for (x1, y1, z1) in ((s * 46.8, 53.1, zc + inward * (4.0 if s*zc > 0 else 17.0)), (s * 54.0, self.roof_under(54.,zc)-1.3, zc), (s * 46.8, 53.1, zc - inward * 6.0)):
                    if z1 == zc and s*zc > 0:
                        continue
                    p0 = np.array([xc+s*w if z1 == zc else xc, 40., zc+inward*1.0 if z1 == zc else zc+math.copysign(w,z1-zc)])
                    p1 = np.array([x1, y1, z1 if z1 != zc else math.copysign(97.25,zc)])
                    e = np.array([0.0, 1.1, 0.0])
                    n = np.cross(p1 - p0, e)
                    self._two(m2, "los_column", [p0 - e, p1 - e], [p0 + e, p1 + e], [(0.0, 0.0), (0.0, 1.0)], [(1.0, 0.0), (1.0, 1.0)], n / math.np_norm(n))

    def _lights(self):
        """The rows of lamps along both sides under the fixed roof (one gap at midfield)."""
        q = self.p["lights"]
        m = self.mesh("los_lights")
        for s in (1.0, -1.0):
            for sz in (1.0, -1.0):
                # Continuous lighting bridge just above the tilted lamps.
                x = s*(q["x"]-0.78)
                self._two(m, "los_web", [(x,58.64,sz*z) for z in (5.,90.)],
                          [(x,self.roof_under(x,0.),sz*z) for z in (5.,90.)],
                          [(0,1),(18,1)],[(0,0),(18,0)],(1,0,0))
                for z in np.arange(q["z"][0] + 2.0, 88.0, q["step"]):
                    ctr = np.array([s * q["x"], q["y"], sz * float(z)])
                    n = np.array([-s * 0.80, -0.60, 0.0])
                    up_, along = np.array([-s * 0.60, 0.80, 0.0]), np.array([0.0, 0.0, 1.0])
                    a, h = along * q["w"] / 2, up_ * q["h"] / 2
                    m.quad("LIGHT_los_lights", ctr - a - h, ctr + a - h, ctr + a + h, ctr - a + h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, n=n: n)
                    if z < q["z"][1]:
                        self.light_points.append(tuple(float(v) for v in ctr))

    def _roof_letters(self):
        """LUCAS OIL STADIUM painted along the east panel (the orthophotos), read from the east, 0.3 m over the roof."""
        q = self.p["roof_letters"]
        m = self.meshes.setdefault("usb_roof_letters", Mesh("usb_roof_letters"))
        x0, x1 = q["x"]
        z0, z1 = q["z"]
        corners = [(x1, z0), (x1, z1), (x0, z1), (x0, z0)]
        P = [(x, self.roof_top(x, z) + 0.3, z) for x, z in corners]
        m.quad("los_roof_letters", P[0], P[1], P[2], P[3], (0, 1), (1, 1), (1, 0), (0, 0), facing=up)

    # -- the ends ----------------------------------------------------------------------------------------------------------
    def north_wall_z(self):
        """z of the north wall's inner face on the axis (the outline's north edge less 1.4 m)."""
        P = self.outline()
        return float(min(P[:, 1])) + 1.4

    def window_top(self, x, q=None):
        q = q or self.p["window"]
        t = min(1.0, abs(x) / (q["w"] / 2))
        return q["sill"] + q["h"] - q["arch"] * t * t

    def _end_wall(self, z, sz, q, floor):
        """An end's inner wall round its arched window, up to the roof; the stadium's name over the window."""
        m = self.mesh("los_end_n" if sz < 0 else "los_end_s")
        X, w = 48.8, q["w"] / 2
        f = np.array([0.0, 0.0, -float(sz)])
        xs = list(np.linspace(-w, w, 13))

        def strip(xx, lo, hi):
            m.grid("los_endwall" if sz > 0 else "los_roof_under", [[(x, y, z) for x, y in zip(xx, lo)], [(x, y, z) for x, y in zip(xx, hi)]],
                   [[(x / 11.0, -y / 11.0) for x, y in zip(xx, lo)], [(x / 11.0, -y / 11.0) for x, y in zip(xx, hi)]], facing=lambda _p: f)
        roof = lambda x: self.roof_under(x, z)  # noqa: E731
        for a, b in ((-X, -w), (w, X)):
            strip([a, b], [floor] * 2, [roof(a), roof(b)])
        strip([-w, w], [floor] * 2, [q["sill"]] * 2)
        strip(xs, [self.window_top(x, q) for x in xs], [roof(x) for x in xs])
        us = [(x + w) / (2 * w) for x in xs]
        us = us if sz < 0 else [1 - u for u in us]             # each end reads left to right from the field
        vt = [(q["sill"] + q["h"] - self.window_top(x, q)) / q["h"] for x in xs]
        mat = "LIGHT_los_window" if sz < 0 else "LIGHT_los_sglass"
        m.grid(mat, [[(x, q["sill"], z) for x in xs], [(x, self.window_top(x, q), z) for x in xs]], [[(u, 1.0) for u in us], [(u, v) for u, v in zip(us, vt)]], facing=lambda _p: f)
        lq = self.p["signs"]
        self._flat(m, "los_black", -lq["w"] / 2, lq["w"] / 2, lq["y"], lq["y"] + lq["h"], z - sz * 1.0, sz)
        self._flat(m, "los_logo", -lq["w"] / 2, lq["w"] / 2, lq["y"] + 0.2, lq["y"] + lq["h"] - 0.2, z - sz * 1.1, sz)
        for x in (-6.,6.):
            m.quad("los_concrete",(x,68.,z),(x,68.,z-sz),(x,73.,z-sz),(x,73.,z),
                   (0,1),(1,1),(1,0),(0,0),facing=toward_field)
        # Return the window head into the jambs without a second perimeter frame.
        rail = q["sill"] + q["h"] * (0.74 if sz < 0 else 0.49)
        self._flat(m, "los_web", -46.8, 46.8, rail-0.72, rail+0.72, z-sz*0.18, sz, (0,18,0,1))
        # the pale sheets beside the deck, the dark corner out to the side stands
        for s in (1.0, -1.0):
            g = lambda _p, s=s: np.array([-s, 0.0, 0.0])  # noqa: E731
            zf = DECK_S[0][1] if sz > 0 else DECK_N[0][1]
            y0, y1 = (31.0, 34.0) if sz > 0 else (19.0, 23.0)
            top = q["sill"] + 3.0
            m.quad("los_precast", (s * 38.9, y0 - 1.5, zf + sz * 1.0), (s * 38.0, floor, z), (s * 38.0, top + 3.0, z), (s * 38.9, y1, zf + sz * 1.0), (0, 1), (2.6, 1), (2.6, 0), (0, 0.6), facing=g)
            back = [(X,abs(z)), (60.7,abs(z)), (60.7,109.6),(83.6,109.6),
                    (86.15,103.6),(86.15,95.),(90.3,95.),(90.3,82.4),(101.55,82.)]
            shell = [(s*x,sz*t) for x,t in back]
            lo = 26. if sz>0 else 9.
            m.grid("los_roof_under", [[(x,lo,t) for x,t in shell],
                   [(x,62.-0.15*(abs(x)-X),t) for x,t in shell]],
                   [[(i,v) for i in (0,0.6,1.,2.2,2.6,3.1,3.45,4.15,4.75)] for v in (1.5,0.)],facing=toward_field)
            if sz < 0:
                m.quad("los_roof_under",(s*49.3,self.roof_under(49.3,z),z),
                       (s*60.7,self.roof_under(60.7,z),z),(s*60.7,self.roof_under(60.7,z),-110.),
                       (s*49.3,self.roof_under(49.3,z),-110.),(0,0),(1,0),(1,0.5),(0,0.5),facing=down)
            # Edge truss returns at the clerestory and the last fixed-roof beam.
            path = [(48.8,abs(z)-.2),(60.5,abs(z)-.2),(60.5,109.4),
                    (83.4,109.4),(85.95,103.6),(85.95,97.25)]
            m.grid("los_web", [[(s*x,62.-.15*(x-X)-h,sz*t) for x,t in path]
                               for h in (2.4,0.)],
                   [[(u,v) for u in (0.,2.,3.,7.,8.,9.)] for v in (1.,0.)],facing=toward_field)

    def _window(self):
        """The two ends: the north wall round the moving glass with downtown in it, reflective outside; the south wall round
        its fixed glass."""
        q, z = self.p["window"], self.north_wall_z()
        self._end_wall(z, -1.0, q, self.p["bar"]["y"][0])
        self._end_wall(self.p["south_inside"]["z"], 1.0, self.p["south_inside"], 28.0)
        # The masonry opening exceeds the reflective glazing by 1.6 m.
        # Back the reveal from inside so the daylight panels cannot show at the eaves.
        m = self.mesh("los_end_n")
        for side in (-1., 1.):
            xs = (0., side*48.8)
            for depth, base in ((z-0.12,30.), (self.p["south_inside"]["z"]+0.16,15.)):
                m.grid("los_roof_under", [[(x,base,depth) for x in xs],
                       [(x,self.roof_top(x,depth)-0.4,depth) for x in xs]],
                       [[(0.025,0.16)]*2 for _ in range(2)],
                       facing=lambda p: np.array([0.,0.,math.copysign(1.,depth)]))
        m = self.mesh("los_window_out")
        xs = np.linspace(-q["w"] / 2, q["w"] / 2, 13)
        us = [(x + q["w"] / 2) / q["w"] * 2 for x in xs]
        m.grid("LIGHT_los_facade_glass", [[(x, q["sill"], z - 0.6) for x in xs], [(x, self.window_top(x), z - 0.6) for x in xs]],
               [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=lambda p_: np.array([0.0, 0.0, -1.0]))

    # -- the boards -------------------------------------------------------------------------------------------------
    def _boards(self):
        """The two main boards in the south-east and north-west corners, the ribbon under them and in the other two corners."""
        q = self.p["boards"]
        m = self.mesh("los_boards")
        self.markers["jumbo"] = []
        (y0, y1), lean, (a, b) = q["y"], q["lean"], q["screen"]
        for sx, sz in ((1.0, 1.0), (-1.0, -1.0), (-1.0, 1.0), (1.0, -1.0)):
            c = np.array([sx * q["c"][0], 0.0, sz * q["c"][1]])
            d = np.array([sx, 0.0, sz]) / math.sqrt(2.0)
            r, f = np.cross(d, (0.0, 1.0, 0.0)), -d
            P = lambda w, y, k=0.0: c + r * w + f * k + np.array([0.0, y, 0.0])  # noqa: E731

            def sign(mat, a, b, ya, yb, k, uv=(0.0, 1.0, 0.0, 1.0), skew=0.0):
                u0, u1, v0, v1 = uv
                m.quad(mat, P(a - skew, ya, k), P(b - skew, ya, k), P(b, yb, k), P(a, yb, k), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda _p: f)
            Y0, Y1 = q["ribbon"]
            R0, R1 = q["rib"] if sx * sz > 0 else (-q["rib"][1], -q["rib"][0])
            sign("los_black", R0, R1, Y0 - 0.2, Y1 + 0.2, 0.0)
            u0 = 0.0 if sx * sz > 0 else -0.125               # a roof column stands before the first metres of the other two: the name begins after it
            sign("LIGHT_los_ribbon", R0, R1, Y0, Y1, 0.1, (u0, u0 + (R1 - R0) / 60.0, 0.0, 1.0))
            # Short trussed lintel shared by the rim and the video housing.
            m.quad("los_dark",P(R0,Y1+0.2),P(R1,Y1+0.2),P(R1,Y1+0.2,-0.65),P(R0,Y1+0.2,-0.65),
                   (0,1),(1,1),(1,0),(0,0),facing=up)
            if sx*sz > 0:
                sign("los_web", q["frame"][0], q["frame"][1], Y1+0.2, 34.4, -0.35, (0,14,0,1))
            if sx * sz < 0:
                # Cantilever soffit to the edge of the two corner sections.
                front = [(sx*x,33.86,sz*z) for x,z in ((82.6,82.),(71.,90.),(59.,97.))]
                rear = [P(t,Y1+0.2,-0.65) for t in (R1,0.,-21.)]
                m.grid("los_concrete",[front,rear],[[(0,0),(2,0),(4,0)],[(0,1),(2,1),(4,1)]],facing=down)
                # Light banks suspended from the fixed roof behind the returns.
                for u in (-14.,-8.):
                    low = [P(u+t,54.,5.) for t in (-2.,2.)]
                    high = [(x,self.roof_under(x,z),z) for x,_,z in low]
                    self._two(m,"los_web",low,high,[(0,1),(1,1)],[(0,0),(1,0)],f)
                    sign("LIGHT_los_lights",u-2.,u+2.,52.,54.,5.)
                continue
            for u in (-7., 5., 17.):
                lower = [P(u+t,q["top"],-1.1) for t in (-1.45,1.45)]
                upper = [(x,self.roof_under(x,z),z) for x,_,z in lower]
                self._two(m,"los_column",lower,upper,[(0,1),(1,1)],[(0,0),(1,0)],f)
            sign("los_web", q["frame"][0],q["frame"][1],q["top"],q["top"]+1.6,-0.6,(0,9,0,1))

            f0, f1 = q["frame"]
            m.box("los_black", c + r * (f0 + f1) / 2 - f * 0.9 + np.array([0.0, (y0 - 0.3 + q["top"]) / 2, 0.0]), (r, (0, 1, 0), f), ((f1 - f0) / 2, (q["top"] - y0 + 0.3) / 2, 0.9), uvscale=0.1, bottom=True)
            full = (b - a) + lean
            (U0, U1), (V0, V1) = self.board_crop(full / (y1 - y0))
            u = lambda w: U0 + (U1 - U0) * (w - (a - lean)) / full  # noqa: E731
            m.quad("jumbo_tron", P(a - lean, y0, 0.12), P(b - lean, y0, 0.12), P(b, y1, 0.12), P(a, y1, 0.12), (u(a - lean), V1), (u(b - lean), V1), (u(b), V0), (u(a), V0), facing=lambda _p: f)
            aw, ah = q["aux"]
            sign("LIGHT_los_aux", f0 + 0.2, f0 + 0.2 + aw, y1 + 0.3, y1 + 0.3 + ah, 0.16, (0.0, 1.0, 0.0, 1.0))
            sign("LIGHT_los_aux", f1 - 0.2 - aw, f1 - 0.2, y1 + 0.3, y1 + 0.3 + ah, 0.16, (0.0, 1.0, 0.0, 1.0))
            n0, n1 = q["name"]
            sign("los_logo", (n0 + n1) / 2 - 4.6, (n0 + n1) / 2 + 4.6, y1 + 0.1, y1 + 4.3, 0.16)
            self.markers["jumbo"].append(tuple(float(v) for v in P((a + b - lean) / 2, (y0 + y1) / 2, 0.12)))
        self.markers["jumbo"] = self.markers["jumbo"][:2]

    # -- the banners --------------------------------------------------------------------------------------------------
    def _banners(self):
        """The Colts' titles hung under the two outer arches (the overhead photo of 2025), six at each end, read from both sides."""
        q = self.p["banners"]
        m = self.mesh("los_banners")
        for z in (self.p["arches"]["z"][0], self.p["arches"]["z"][-1]):
            for k, x in enumerate(q["x"]):
                top = self.roof_under(x, z) - self.p["arches"]["depth"] - 0.4
                self._hang(m, (x, top, z), (0.0, 0.0, 1.0), q["w"], q["h"], (k % 4) / 4.0)

    def _hang(self, m, top, face, w, h, u0):
        face = np.array(face, float)
        right = -np.cross(face, (0.0, 1.0, 0.0))
        right /= math.np_norm(right)
        t = np.array(top, float)
        A, B = t - right * w / 2, t + right * w / 2
        dn = np.array([0.0, h, 0.0])
        m.quad("los_banners", A - dn, B - dn, B, A, (u0, 1), (u0 + 0.25, 1), (u0 + 0.25, 0), (u0, 0),
               facing=lambda p_, f=face: f)
        k = face * 0.05
        # printed on both sides: the back reads left to right too
        m.quad("los_banners", B - dn - k, A - dn - k, A - k, B - k, (u0, 1), (u0 + 0.25, 1), (u0 + 0.25, 0), (u0, 0),
               facing=lambda p_, f=face: -f)

    # -- the facade ---------------------------------------------------------------------------------------------------
    def _facade(self):
        """The outline's walls from below the plaza to the roof's edge: a glass base (the gates and the concourses), then
        the brick fieldhouse with its tall arched windows in a limestone surround (l035 to l049); on the north wall the
        window's opening is left for the window. Inside, the dark inner face."""
        q = self.p["facade"]
        wq = self.p["window"]
        m = self.meshes.setdefault("usb_facade", Mesh("usb_facade"))
        g = self.meshes.setdefault("usb_glass", Mesh("usb_glass"))
        P = self.outline()
        s = 0.0
        zn = float(min(P[:, 1]))
        zs_ = float(max(P[:, 1]))
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            e = b - a
            L = float(math.np_hypot(*e))
            if L < 0.05:
                continue
            n = np.array([e[1], -e[0]]) / L
            k = max(1, int(math.ceil(L / 10.0)))
            ts = np.linspace(0, 1, k + 1)
            pts = [a + (b - a) * t for t in ts]
            tops = [self.roof_top(float(p[0]), float(p[1])) for p in pts]
            outward = lambda p_, n=n: np.array([n[0], 0.0, n[1]])  # noqa: E731
            inward = lambda p_, n=n: -np.array([n[0], 0.0, n[1]])  # noqa: E731
            us = [s + L * t / 16.0 for t in ts]
            bot = [(float(p[0]), self.GRADE - 0.5, float(p[1])) for p in pts]
            base_ = [(float(p[0]), self.GRADE + q["base"], float(p[1])) for p in pts]
            top = [(float(p[0]), y, float(p[1])) for p, y in zip(pts, tops)]
            g.grid("LIGHT_los_facade_glass", [bot, base_], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=outward)
            north = n[1] < -0.9 and max(abs(a[1] - zn), abs(b[1] - zn)) < 1.5
            south = n[1] > 0.9 and max(abs(a[1] - zs_), abs(b[1] - zs_)) < 3.0
            if north:
                self._north_wall(m, a, b, n, s, L)
            elif south:
                self._north_wall(m, a, b, n, s, L, inner_mat="usb_dark", window=self.p["south_window"])
            else:
                lo, hi = q["arch_band"]
                mid = [(x, self.GRADE + q["base"] + (yt - self.GRADE - q["base"]) * hi, z) for (x, _y, z), yt in zip(base_, tops)]
                m.grid("los_arch_windows", [base_, mid], [[(u * 1.6, 1.0) for u in us], [(u * 1.6, lo) for u in us]],
                       facing=outward)
                m.grid("los_brick", [mid, top], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=outward)
                inner = lambda Q, n=n: [(x - n[0] * 0.4, y, z - n[1] * 0.4) for x, y, z in Q]  # noqa: E731
                m.grid("usb_dark", [inner(base_), inner(top)], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=inward)
            s += L
        self._signs_outside()

    def _north_wall(self, m, a, b, n, s, L, inner_mat="usb_roof_under", window=None):
        """An end wall's brick round its arched window: full height outside the opening, below the sill and over the arch
        inside it. The north wall's inner face is the light steel structure round the window (l096: pale deck and steel,
        not a dark wall); the south wall's (``window`` the fixed arched glass, l056 and l059) is hidden by the stands."""
        wq = dict(self.p["window"], **(window or {}))
        wx = wq["w"] / 2 + 1.6
        outward = lambda p_, n=n: np.array([n[0], 0.0, n[1]])  # noqa: E731
        inward = lambda p_, n=n: -np.array([n[0], 0.0, n[1]])  # noqa: E731
        xa, xb = float(a[0]), float(b[0])
        lo_x, hi_x = min(xa, xb), max(xa, xb)

        def point(x):
            t_ = (x - xa) / (xb - xa)
            return a + (b - a) * t_

        def strip(x0, x1, ybot, ytop, mat, inner=False):
            if x1 - x0 < 0.2:
                return
            xs = np.linspace(x0, x1, max(2, int(math.ceil((x1 - x0) / 4.0)) + 1))
            ps = [point(x) for x in xs]
            lo_row = [(float(p[0]), ybot(float(p[0])), float(p[1])) for p in ps]
            hi_row = [(float(p[0]), ytop(float(p[0]), float(p[1])), float(p[1])) for p in ps]
            us = [s + abs(x - xa) / 16.0 for x in xs]
            m.grid(mat, [lo_row, hi_row], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=outward)
            if inner:
                m.grid(inner_mat, [[(x - n[0] * 0.4, y, z - n[1] * 0.4) for x, y, z in lo_row],
                                    [(x - n[0] * 0.4, y, z - n[1] * 0.4) for x, y, z in hi_row]],
                       [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=inward)
        base = lambda x: self.GRADE + self.p["facade"]["base"]  # noqa: E731
        roof = lambda x, z: self.roof_top(x, z)  # noqa: E731
        strip(lo_x, max(lo_x, -wx), base, roof, "los_brick")
        strip(min(hi_x, wx), hi_x, base, roof, "los_brick")
        a0, a1 = max(lo_x, -wx), min(hi_x, wx)
        strip(a0, a1, base, lambda x, z: wq["sill"], "los_brick")
        arch = lambda x: min(self.window_top(x, wq) + 1.6, self.roof_top(x, a[1]) - 0.5)  # noqa: E731
        strip(a0, a1, arch, roof, "los_brick")
        if window is not None:
            # the south facade's fixed arched window: reflective glass in the opening, facing out
            strip(a0, a1, lambda x: wq["sill"], lambda x, z: arch(x) - 1.6, "LIGHT_los_facade_glass")

    def _signs_outside(self):
        """The wordmark on the north and south facades over the gates (l040, l041), facing out."""
        lq = self.p["logo"]
        m = self.meshes.setdefault("usb_facade", Mesh("usb_facade"))
        P = self.outline()
        for zs in (-1, 1):
            z = (float(min(P[:, 1])) - 0.5) if zs < 0 else (float(max(P[:, 1])) + 0.5)
            face = (0.0, 0.0, float(zs))
            # over the window's arch on the north facade, and as high on the south one (l056, l059)
            y = self.p["window"]["sill"] + self.p["window"]["h"] + 2.0
            self._panel(m, "los_logo", (0.0, y, z), face, lq["w"], lq["h"], (0.0, 1.0), back=False)   # flush on the brick

    def _corner_towers(self):
        """The four corner towers (the orthophotos, l048): square brick shafts with limestone caps rising a little over the
        roof's edge at the outline's corners."""
        q = self.p["towers"]
        m = self.meshes.setdefault("usb_facade", Mesh("usb_facade"))
        P = self.outline()
        x0, x1 = float(min(P[:, 0])), float(max(P[:, 0]))
        z0, z1 = float(min(P[:, 1])), float(max(P[:, 1]))
        h = q["size"] / 2
        for cx, cz in ((x0 + h, z0 + h), (x1 - h, z0 + h), (x0 + h, z1 - h), (x1 - h, z1 - h)):
            top = self.roof_top(cx, cz) + q["extra"]
            box = [(cx - h, cz - h), (cx + h, cz - h), (cx + h, cz + h), (cx - h, cz + h)]
            self._extrude(m, box, self.GRADE, top, "los_brick", "los_tower_cap", uscale=1 / 16.0)

    def _outer_trusses(self):
        """The transverse trusses standing on the fixed roof either side of the panels (l056, l059: dark steel lattices
        rising over the roof from the panels' edges to the eaves), ``count`` a side, facing along the field."""
        q = self.p["outer_trusses"]
        rq = self.p["roof"]
        m = self.meshes.setdefault("usb_trusses_out", Mesh("usb_trusses_out"))
        P = self.outline()
        x_eave = float(max(P[:, 0])) - 2.0
        for z in np.linspace(q["z"][0], q["z"][1], q["count"]):
            for side in (-1, 1):
                xs = np.linspace(rq["panel_w"], x_eave, 8) * side
                base = [(float(x), self.roof_top(float(x), float(z)) + 0.2, float(z)) for x in xs]
                h0, h1 = q["h"]
                top = [(x, y + h0 + (h1 - h0) * k / (len(xs) - 1), zz) for k, (x, y, zz) in enumerate(base)]
                us = [abs(x) / 7.0 for x in xs]
                for face in (-1, 1):
                    off = np.array([0.0, 0.0, face * q["w"] / 2])
                    m.grid("usb_truss", [[tuple(np.array(p) + off) for p in base], [tuple(np.array(p) + off) for p in top]],
                           [[(u, 1.0) for u in us], [(u, 0.0) for u in us]],
                           facing=lambda p_, f=face: np.array([0.0, 0.0, float(f)]))

    def _flag(self):
        """The United States flag hung vertically from the roof over the west side's north stands (l092, l137)."""
        um.USBank._flag(self)
        m = self.mesh("los_steel")
        flag = self.meshes["usb_flag"]
        for x,y,z in flag.P[:4]:
            if y > self.roof_under(x,z)-1.:
                self._two(m,"los_concrete",[(x+u,y,z) for u in (-.08,.08)],
                          [(x+u,self.roof_under(x+u,z),z) for u in (-.08,.08)],
                          [(0,1),(1,1)],[(0,0),(1,0)],(0,0,1))

    # -- build --------------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (chosen by the sd2 search, 0.5 m
    #: over the lowest clear point; held by test_b778_crowd_cutaway). It stood on an upper-deck row: the fans stood in
    #: the seats (seen 2026-10-21 at Lucas Oil Stadium).
    CUTAWAY = (37.0, 6.5, 0.00)

    def build(self):
        self._wall()
        self._stands()
        self._suites()
        self._north()
        self._ceiling()
        self._steel()
        self._lights()
        self._roof()
        self._window()
        self._boards()
        self._banners()
        for mesh in self.meshes.values():
            shared = {}
            for mat, strips in mesh.groups.items():
                if mat.startswith("los_seat_"):
                    for strip in strips:
                        for i, index in enumerate(strip):
                            strip[i] = shared.setdefault((mesh.P[index], mesh.UV[index]), index)
            if shared:
                mm.compact_mesh(mesh)
        self._tuck()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._corner_towers()
        self._roof_letters()
        self._outer_trusses()
        self._flag()
        self._exterior()
        self._sky()
        self._rename()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    def camera_eyes(self):
        return um.shot_eyes(lucas_oil_shots())

    def _rename(self):
        """The shared parts draw with the U.S. Bank model's material and mesh names: this model's own are ``los_``."""
        def r(name):
            return name.replace("LIGHT_usb_", "LIGHT_los_").replace("usb_", "los_")
        meshes = {}
        for mesh in self.meshes.values():
            mesh.name = r(mesh.name)
            mesh.groups = {r(k): v for k, v in mesh.groups.items()}
            meshes[mesh.name] = mesh
        self.meshes = meshes


def build(venue=VENUE, params=None):
    return LucasOil(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = um.KEEP_PREFIXES
KEEP_YARD = um.KEEP_YARD
KEEP_MATERIALS_BY_CODE = um.KEEP_MATERIALS_BY_CODE
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "los_precast": ("los_precast", CLASS_OPAQUE),
    "LIGHT_los_deck": ("LIGHT_los_deck", CLASS_OPAQUE), "los_web": ("los_web", CLASS_ALPHA),
    "los_seat_front": ("los_seat_front", CLASS_OPAQUE), "los_seat_mid": ("los_seat_mid", CLASS_OPAQUE),
    "los_seat_back": ("los_seat_back", CLASS_OPAQUE), "los_concrete": ("los_concrete", CLASS_OPAQUE),
    "los_wall": ("los_wall", CLASS_OPAQUE), "los_wall_end": ("los_wall_end", CLASS_OPAQUE), "los_club_wall": ("los_club_wall", CLASS_OPAQUE),
    "los_fascia": ("los_fascia", CLASS_OPAQUE), "los_names": ("los_names", CLASS_OPAQUE), "los_cover": ("los_cover", CLASS_OPAQUE),
    "los_shoe": ("los_shoe", CLASS_ALPHA), "LIGHT_los_score": ("LIGHT_los_score", CLASS_OPAQUE), "LIGHT_los_aux": ("LIGHT_los_aux", CLASS_OPAQUE),
    "LIGHT_los_bar": ("LIGHT_los_bar", CLASS_OPAQUE), "LIGHT_los_sglass": ("LIGHT_los_sglass", CLASS_OPAQUE), "los_endwall": ("los_endwall", CLASS_OPAQUE),
    "los_bigtruss": ("los_bigtruss", CLASS_ALPHA), "los_column": ("los_column", CLASS_ALPHA),
    "LIGHT_los_ribbon": ("LIGHT_los_ribbon", CLASS_OPAQUE),
    "LIGHT_los_glass": ("LIGHT_los_glass", CLASS_OPAQUE), "LIGHT_los_concourse": ("LIGHT_los_concourse", CLASS_OPAQUE),
    "los_portal": ("los_portal", CLASS_OPAQUE), "los_entry": ("los_portal", CLASS_OPAQUE), "los_dark": ("los_dark", CLASS_OPAQUE), "los_black": ("los_black", CLASS_OPAQUE),
    "los_roof_under": ("los_roof_under", CLASS_OPAQUE), "los_truss": ("los_truss", CLASS_ALPHA),
    "los_panel_top": ("los_panel_top", CLASS_OPAQUE), "los_fixed_top": ("los_fixed_top", CLASS_OPAQUE),
    "los_roof_letters": ("los_roof_letters", CLASS_ALPHA), "LIGHT_los_lights": ("LIGHT_los_lights", CLASS_OPAQUE),
    "LIGHT_los_window": ("LIGHT_los_window", CLASS_OPAQUE), 
    "LIGHT_los_facade_glass": ("LIGHT_los_facade_glass", CLASS_OPAQUE),
    "los_brick": ("los_brick", CLASS_OPAQUE), "los_arch_windows": ("los_arch_windows", CLASS_OPAQUE),
    "los_tower_cap": ("los_tower_cap", CLASS_OPAQUE), "los_logo": ("los_logo", CLASS_ALPHA),
    "los_banners": ("los_banners", CLASS_OPAQUE), "LIGHT_los_clerestory": ("LIGHT_los_clerestory", CLASS_OPAQUE),
    "los_flag": ("los_flag", CLASS_OPAQUE),
    "los_plaza": ("los_plaza", CLASS_OPAQUE), "los_lawn": ("los_lawn", CLASS_OPAQUE), "los_asphalt": ("los_asphalt", CLASS_OPAQUE),
    "los_road": ("los_road", CLASS_OPAQUE), "los_building": ("los_building", CLASS_OPAQUE),
    "LIGHT_los_towers": ("LIGHT_los_towers", CLASS_OPAQUE), "los_sky": ("los_sky", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "los_precast": (222, 216, 201),
    "LIGHT_los_deck": (232, 205, 128), "los_web": (210, 205, 182),
    "los_seat_front": (214, 208, 200), "los_seat_mid": (214, 208, 200), "los_seat_back": (214, 208, 200),
    "crowd": (222, 216, 210), "los_concrete": (206, 200, 192), "los_wall": (232, 226, 222),
    "los_wall_end": (232, 226, 222), "los_club_wall": (224, 218, 214), "los_fascia": (232, 226, 222), "los_names": (224, 218, 214), "los_cover": (228, 222, 218),
    "los_shoe": (224, 218, 212), "LIGHT_los_score": (255, 255, 255), "LIGHT_los_aux": (255, 255, 255), "LIGHT_los_bar": (232, 226, 255), "LIGHT_los_sglass": (255, 240, 255),
    "los_endwall": (206, 200, 170), "los_bigtruss": (190, 184, 168), "los_column": (200, 194, 176),
    "LIGHT_los_ribbon": (255, 255, 255), "LIGHT_los_glass": (190, 186, 255), "LIGHT_los_concourse": (214, 208, 255),
    "los_portal": (160, 156, 150), "los_entry": (190, 186, 180), "los_dark": (190, 186, 180), "los_black": (200, 196, 190),
    "los_roof_under": (216, 210, 176), "los_truss": (210, 204, 180), "los_panel_top": (200, 184, 110),
    "los_fixed_top": (190, 176, 100), "los_roof_letters": (236, 220, 120), "LIGHT_los_lights": (255, 255, 255),
    "LIGHT_los_window": (244, 234, 255), "LIGHT_los_facade_glass": (228, 212, 255),
    "los_brick": (220, 204, 150), "los_arch_windows": (220, 204, 150), "los_tower_cap": (224, 208, 150),
    "los_logo": (255, 255, 255), 
    "jumbo_tron": (255, 255, 255), "los_banners": (228, 222, 214), "LIGHT_los_clerestory": (236, 230, 255),
    "los_flag": (220, 214, 200),
    "los_plaza": (226, 206, 120), "los_lawn": (224, 204, 80), "los_asphalt": (220, 200, 90), "los_road": (220, 200, 90),
    "los_building": (220, 200, 110), "LIGHT_los_towers": (214, 200, 255), "los_sky": (255, 255, 255),
}
#: the sun over Indianapolis (DESIGN): by day high in the south (bearing 180: x 0.435, z 0.900 in this frame), in the
#: afternoon low in the south-west (bearing 240)
SUN = {"d": (0.26, 0.80, 0.54), "a": (-0.48, 0.52, 0.71), "n": None}
TINT = um.TINT
OUTSIDE = {"los_panel_top", "los_fixed_top", "los_roof_letters", "LIGHT_los_facade_glass", "los_brick", "los_arch_windows",
           "los_tower_cap", "los_plaza", "los_lawn", "los_asphalt", "los_road", "los_building", "LIGHT_los_towers",
           "los_sky"}
#: inside, one light level for every surface (the roof closed: main, 2026-09-27)
INSIDE_LIGHT = um.INSIDE_LIGHT
#: textures with their own night drawing (downtown's towers, the clerestory and the north window)
NIGHT_TEXTURES = ("LIGHT_los_towers", "LIGHT_los_clerestory", "LIGHT_los_window", "LIGHT_los_sglass", "LIGHT_los_bar")


def light(mat, P, N, tod, weather, outside=False):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat == "los_sky":
        return np.full((n, 4), 255, np.uint8)
    if mat == "LIGHT_los_deck" and tod == "n":
        f = np.full(n, 1.0)
    elif mat.startswith("LIGHT_") and tod == "n":
        f = np.full(n, 1.0)
        base = 255
    elif not outside:
        f = np.full(n, INSIDE_LIGHT)
    elif tod == "n":
        f = np.full(n, 1.0)
    else:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        nd = np.clip(math.np_matmul(N, s), 0, 1)
        f = (0.76 + 0.26 * nd) if tod == "d" else (0.64 + 0.45 * nd)
    if mat == "los_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat in ("los_panel_top", "los_fixed_top", "los_brick", "los_arch_windows", "los_tower_cap") and tod == "n":
        out[:, 0] = 70; out[:, 1] = 70; out[:, 2] = 78
    return out


def _textures(venue, tod, weather):
    out = {}
    for key in dict.fromkeys(k for k, _c in MATERIALS.values()):   # MATERIALS order: deterministic across processes
        if key.startswith("env_"):
            continue
        name = f"los_sky_{tod}" if key == "los_sky" else f"{key}_n" if key in NIGHT_TEXTURES and tod == "n" else key
        out[key] = um._rgba(ART_DIR / f"{name}.png")
    out.update(env.textures(venue, tod, weather))
    return out


flare_points = um.flare_points
#: the score strips' slots, metres right of the middle (the 2026 game's strip: the Colts' score beside the horseshoe, the visitors', the
#: clock, at the right end the play clock); the digits' half size and pitch
STRIP_SLOTS = {"digit_home_score_L": -8.0, "digit_home_score_R": -7.1, "digit_away_score_L": -3.4, "digit_away_score_R": -2.5,
               "digit_clock_1": 0.75, "digit_clock_2": 1.65, "digit_colen": 2.3, "digit_clock_3": 2.95, "digit_clock_4": 3.85,
               "digit_playclock_L": 17.4, "digit_playclock_R": 18.3}
STRIP_HW, STRIP_HH = 0.37, 0.56


def adjust_digits(shape, sc, model):
    """The score, the clock and the play clock onto the score strips over the two ends."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    counters = {}
    for sm_ in shape.submeshes:
        mname = sc.materials[sm_.material].name
        idx = sorted({i for _m, ix in sb.decode_words(sm_.words) for i in ix})
        for quad in [idx[k:k + 4] for k in range(0, len(idx) - 3, 4)]:
            n = counters.get(mname, 0)
            counters[mname] = n + 1
            b = model.board_frames[n % 2]
            sb.require(mname in STRIP_SLOTS, f"{mname}: no place on the score strip")
            sm._place_quad(P, UV, quad, b["centre"] + b["right"] * STRIP_SLOTS[mname], b["right"], np.array([0.0, 1.0, 0.0]), STRIP_HW, STRIP_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


dry_of = ag.dry_of
league_banner = ag.league_banner


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The Lucas Oil stadium scene for one bundle, built on the retail scene's records the engine reads (the U.S. Bank
    model's assembly with this model's materials)."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "los_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "los_digits", tmpl_shape)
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
    from .nfl2k5_highmark_model import compact
    compact(sc)                       # b81: rounded to one centimetre and a quarter texel, so the scene packs smaller
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its stadium scene replaced by the Lucas Oil model and its intro cameras
    rewritten when ``cameras`` gives the shots. s11 has no cityscape: the stretch from the stadium chunk to the end of the
    cameras keeps its length, so the bundle keeps its size."""
    ml = sm._ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    sb.require("cityscape" not in scenes, "s11 carries no cityscape chunk")
    cam_chunk, cam_dec = mm._cameras_chunk(retail_bundle)
    sb.require(cam_chunk.offset == st.offset + 32 + st.stored_size, "intro cameras do not follow the stadium chunk")
    start = st.offset
    end = cam_chunk.offset + 32 + cam_chunk.stored_size
    cam_span = sm._chunk_span(retail_bundle, cam_chunk)
    if cameras is not None:
        new_cam = um.write_cameras(cam_dec, cameras)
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
    room = end - start - len(cam_out) - 32
    room -= room % 16
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, sm._chunk_span(retail_bundle, st), stored=room)
    stretch_ = chunk + cam_out
    sb.require(len(stretch_) == end - start, f"{filename}: the stretch changed length ({len(stretch_)} != {end - start})")
    out = bytes(retail_bundle[:start]) + stretch_ + bytes(retail_bundle[end:])
    sb.require(len(out) == len(retail_bundle), "model bundle changed size")
    chunks = tx.parse_chunks(out, allow_trailing=True)
    sb.require([c.kind for c in chunks] == [c.kind for c in tx.parse_chunks(retail_bundle, allow_trailing=True)],
               "model bundle chunk list differs")
    back, _ = tx.decode_chunk(out, chunks[st.index])
    sb.require(back == decoded, "model chunk read-back differs")
    back_cam, _ = tx.decode_chunk(out, chunks[cam_chunk.index])
    sb.require(back_cam == new_cam, "intro cameras read-back differs")
    return out, dict(info, shapes=len(sc.shapes), materials=len(sc.materials), textures=len(sc.textures),
                     markers=len(sc.markers), stretch=[start, end], retail_system=st.system_bytes,
                     retail_video=st.video_bytes, vertices=sum(s.vertex_count for s in sc.shapes))


# ------------------------------------------------------------------------------------------------ intro cameras

#: The components each retail s11 intro camera's channel carries (PROVED OFFLINE from the retail s11 scenes): camera 1
#: pitch, y and z (pitch and y move; x and yaw play as 0: it looks north along the axis); camera 2 x, y, yaw and z (no
#: pitch: level; x, yaw and z move); camera 3 pitch, x, y and yaw (no z: at midfield; yaw moves); camera 4 all five
#: (multi-segment: held still); camera 5 all five (all move).
CAMERA_COMPONENTS_PRESENT = ({"pitch", "y", "z"}, {"x", "y", "yaw", "z"}, {"pitch", "x", "y", "yaw"},
                             {"pitch", "x", "y", "yaw", "z"}, {"pitch", "x", "y", "yaw", "z"})

#: DESIGN, pass 1: the Lucas Oil flyover, one shot per retail camera.
#: 1: a crane on the axis rising toward the north window and downtown in it;
#: 2 (level): a pass along the west side's upper level toward the north end;
#: 3 (at midfield): from the east upper deck, panning across the bowl to the north-west board and the window;
#: 4 (still): outside at the north-east, the window wall and the wordmark from the street;
#: 5: an aerial push over the gabled roof from the south-east with downtown beyond it.
_CRANE = dict(eye=(0.0, 8.0, 30.0), target=(0.0, 40.0, -117.0), fov=46.0, rates=dict(y=2.4, pitch=0.5))
_PASS = dict(eye=(-72.0, 44.0, 60.0), target=(-10.0, 44.0, -70.0), fov=44.0, rates=dict(z=-4.0, yaw=-1.0))
_PAN = dict(eye=(70.0, 46.0, 0.0), target=(-40.0, 32.0, -100.0), fov=44.0, rates=dict(yaw=2.5))
_NORTH = dict(eye=(150.0, 22.0, -330.0), target=(0.0, 45.0, -118.0), fov=40.0, rates=dict())
_AERIAL = dict(eye=(240.0, 170.0, 330.0), target=(0.0, 60.0, 10.0), fov=40.0, rates=dict(x=-4.0, z=-5.0, y=-1.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
LOS_MOVES = [
    dict(at=4, pitch=2.8),
    dict(at=4, x=3.5, z=5.22, yaw=-1.4),
    dict(at=4, yaw=5),
    dict(at=4, x=2.5, y=-2.5, z=5.84, yaw=-4),
    dict(at=4, x=-2.5, z=-2.5, yaw=5.63),
]
LOS_SHOTS = mm.with_moves([_CRANE, _PASS, _PAN, _NORTH, _AERIAL], LOS_MOVES)


def lucas_oil_shots():
    out = []
    for s, present in zip(LOS_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=lucas_oil_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s11 bundles, each checked against its pinned SHA-256."""
    ml = sm._ml()
    out = {}
    with ml._outer_image()(str(source)) as archive:
        for name, pin in _venue_pins().items():
            e = _entry(archive, pin)
            data = archive.read(e.virtual_offset, e.size)
            sb.require(sha(data) == pin["retail_sha256"], f"{name}: the source bundle is not retail")
            out[name] = data
    return out


stretch = um.stretch


def build_all(source, *, workers=None, progress=None, names=None):
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)]) for n in (names or VARIANTS)],
                                         workers=workers, progress=progress, label="Lucas Oil Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field

#: The field (Hellas Matrix Turf, synthetic, 2024; Wikipedia): the retail s11 field is a turf venue with one colour quad
#: between the goal lines, its own north and south end-zone textures and its own midfield logo. The model puts the
#: Colts' 2026 end zones and midfield horseshoe from the league project's art (the u4 IND venue folder) in place, over
#: the retail turf's own colour, and then the turf and the apron take the Modern playing surfaces palette for s11 through
#: that option's own painter (main, 2026-09-27: the field's colours on tf's palette, never tuned here).
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
ENDZONE_TEXTURES = ag.ENDZONE_TEXTURES
TEAM_FIELD = ENDZONE_TEXTURES + ("center_logo", "numbers")
FIELD_LADDER = ag.FIELD_LADDER
FIELD_SKIP_FIRST = ag.FIELD_SKIP_FIRST


def team_field_art(art_root):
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
    """The Lucas Oil field for one bundle (decoded, the retail layout kept): the Colts' end zones over the retail turf's own
    colour and the midfield horseshoe in the retail midfield texture. The turf and the apron are tf's (surface_span)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    turf, _pal = ml.read_p8(out, system, rows[GRASS_MATERIAL])
    clean = np.array(np.median(turf.reshape(-1, 4), axis=0), np.float32)

    def over_turf(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    team = {k: v for k, v in dict(team or {}).items() if k in TEAM_FIELD}
    if team and not any(k.startswith("endzone_S_") for k in team):
        team.update({k.replace("_N_", "_S_"): v for k, v in list(team.items()) if k.startswith("endzone_N_")})
    detail = sm._half_detail if half else (lambda a: a)
    for mat, art in team.items():
        row = rows.get(mat)
        if row is None:
            continue
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        if mat in ENDZONE_TEXTURES:
            a = over_turf(a)
        ml.write_p8(out, system, row, a if mat == "numbers" else detail(a), maximum=cap)
    if "center_logo" in team:
        from . import nfl2k5_midfield_centre as midfield_centre
        midfield_centre.place(out, rec, VENUE)      # b81: the measured 2026 size
    return bytes(out)


def surface_span(span, bundle, name, colour_settings=None):
    """(field span, tf's receipt): the playing surface and the apron on tf's palette for s11 (the synthetic look, the 2026
    broadcast measured at Lucas Oil Stadium, the dome light), through tf's own painter and fit, after the end-zone art."""
    from . import nfl2k5_modern_surfaces as ms
    look = ms.venue_look(VENUE)
    cls = ms.light_class(name, True)
    rig = ms.rig_name(cls, name[3])
    return ms.field_span(span, look=look, cls=cls, rig=rig, colour_settings=colour_settings, tint=ms.field_tint(bundle),
                         target=ms.venue_target(VENUE, look, cls))


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle (Allegiant's ladder and colour path, then tf's
    surface). Without team art the field is the retail field: one rung, no estimate."""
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
            continue
        painted = paint_field(base_dec, base_rec, chunk.system_bytes, weather, team=team, cap=cap, half=half)
        if painted == base_dec:
            # No team art reaches the field (the 2026 venue art off): every rung paints the retail field, which the
            # retail stream already holds in this span, so there is one rung to try and nothing to estimate. The zlib
            # estimate overstates this field (the RCA Dome field's VC-LZ stream is 1.19 times its zlib size, not
            # FIELD_ZLIB_RATIO's 1.30) past FIELD_SKIP_OVER on all nine bundles, which skipped every rung untried and
            # refused the build (b763, 2026-10-02). The palette cap only steps the team art down.
            estimates = {(half, cap): 0}
            break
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
            after, surf = surface_span(after, bundle, name, colour_settings)
            sb.require(len(after) == len(span), f"{name}: the surface escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               team_art=sorted(team or {}),
                               surface={k: surf.get(k) for k in ("look", "light", "rig", "layout", "target", "map_mean",
                                                                  "outside_mean", "palette_cap", "refit")},
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{rung}: {exc}")
    raise sb.ScneBuildError(f"{name}: the Lucas Oil field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_lucas_oil_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_lucas_oil_receipt/v1"
BUILD_CAPTION = "Lucas Oil Stadium for the Colts (experimental)"
HELP_TEXT = (
    "The Indianapolis Colts' Lucas Oil Stadium, built as a new model for Colts home games in every time of day: the "
    "seating measured from photographs level by level, the dark gabled roof drawn closed on its two great trusses, both "
    "arched end windows with downtown in the north one, the horseshoe in the north seats, the slanted corner video boards "
    "with the live feed, the names round the bowl, the "
    "Colts' banners, the brick and limestone fieldhouse with its corner towers and the wordmark, and a new pregame "
    "flyover with exterior passes. The field is the 2026 turf on the Modern surfaces palette with the 2026 venue art's "
    "Colts end zones and midfield horseshoe when that option is on. The row reads Lucas Oil Stadium, Indianapolis, IN; the "
    "roof is drawn closed, so no rain or snow falls. The 2026 venue art leaves the Colts' packages to it. Off in every "
    "preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Lucas Oil Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Lucas Oil Stadium pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile the nine stretches from a retail source and pin them (the field depends on the art root, the
    Modern colour settings and the Modern surfaces palette, so the receipt records it instead)."""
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
    """retail / applied / foreign for the Lucas Oil stretch of one of the nine bundles."""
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
    return Path(str(source) + ".lucas_oil.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Lucas Oil Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s11 row."""
    from . import nfl2k5_lucas_oil_venue as uv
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
        entry = archive.entries[uv.ROST_OUTER_INDEX]
        row = uv.rost_state(archive.read(entry.virtual_offset, entry.size))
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
    sb.require(state == ("applied" if enabled else "retail"), f"Lucas Oil Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_lucas_oil")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Lucas Oil)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Colts stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=lucas_oil_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_lucas_oil")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s11 to it; before Modern surfaces, the last
    stadium writer, which keeps this field's paint): the Lucas Oil field, stadium and cameras of the nine bundles, and the
    s11 row. The retail bundles come from ``retail_source``; the image's own bundles keep every other chunk. With Modern
    colour on, the field is composed before the colour grade and the colour receipt is updated so Modern colour still
    recognizes its bytes; the turf and apron then take the Modern surfaces palette for s11 through that option's own
    painter. ``art_root`` is the 2026 venue art folder: its Colts end zones and midfield horseshoe go onto the new field
    (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_lucas_oil_venue as uv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Lucas Oil Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Lucas Oil Stadium needs retail Colts packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Lucas Oil Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Lucas Oil bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = uv.apply_rost(archive)
    if new_colour is not None:
        new_colour["lucas_oil"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Lucas Oil Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Lucas Oil Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Lucas Oil Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_lucas_oil_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Lucas Oil stretches, fields and row into a built disc")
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
            info[name] = dict(i, field=finfo)
            print(name, "decoded", i["system"] + i["video"], "retail", i["retail_system"] + i["retail_video"],
                  "stored", i["stored"], "vertices", i["vertices"], "field cap", finfo["palette_cap"], flush=True)
        (out / "build.json").write_text(json.dumps(info, indent=1, default=str) + "\n", newline="\n")
        return 0
    receipt = apply_lab_disc(args.disc, args.source, art_root=args.art_root, progress=say)
    Path(str(args.disc) + ".st3-lucas-oil.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST3_LUCAS_OIL_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
