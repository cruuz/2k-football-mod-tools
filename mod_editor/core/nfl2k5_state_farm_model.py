"""State Farm Stadium model (experimental): the Arizona Cardinals' State Farm Stadium (Glendale, opened 2006; Eisenman
Architects with Populous; the roof by Walter P Moore and Birdair) built from scratch as the stadium scene of venue
record s00 (retail Arizona Stadium), all nine bundles (day, afternoon, night; dry, rain, snow).

Job st3 (2026-09-27), on the U.S. Bank Stadium model's parts (u5's builder, u6's SoFi methods, st's Allegiant stack) and
the Levi's model's collapsed cityscape. References (Wikipedia, Walter P Moore, Daktronics, RateYourSeats' chart,
OpenStreetMap, the Esri orthophoto, 78 Commons photos 2006 to 2023) are cited in the st3 report. The scene:

* the red bowl: the 100 level, the 200 level, the loft suites and the 400 level on the sides, lower at both ends (the
  tray's end, the south-south-east, +z, like the north); crowd billboards in the retail convention, cut at every aisle;
* the roof drawn OPEN in every bundle (main, 2026-09-27: the row stays open air as retail, so rain and snow fall through
  the opening onto the grass): the translucent fabric roof on its trusses curving down from the crown (the rails'
  tangent point 206 ft over grade, Walter P Moore) to the drum, the opening over the field between the two Brunel
  trusses, and the two retractable panels (about 258 x 275 ft each) parked over the ends on their rails;
* the two end boards (the north one 30 x 117 ft, Daktronics 2022; the south one DESIGN) on the live feed;
* the silver "barrel cactus" drum on the OpenStreetMap outline (relation 7370103), its glass slots and gates, the
  wordmark on the drum and on the roof (the Commons public-domain file, never redrawn);
* outside: the plazas, the lots, the roads and blocks of Westgate, the desert and the White Tank Mountains; the retail
  cityscape is collapsed (the surroundings live in the stadium scene, as at Levi's); the sky is the engine's own (s00 is
  an open-air row, like Levi's);
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (with u4's 2026 league cloths), the digit shapes (moved onto the boards' wings), the markers and the materials the
  executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x the east-north-east sideline: the visitors' bench; -x the west-south-west
sideline: the Cardinals' bench, where every retail stadium keeps the home sideline props; y up from the field; z along,
-z the north-north-west end, +z the south-south-east end where the grass tray rolls out) and centimetres in the game.
The field axis (+z) points to bearing 151 degrees (the tray's axis on the orthophoto, INFERRED); the field's centre is
the outline's centroid (INFERRED). The field is at grade (the tray rolls out at ground level). The row keeps its
indoor word 0 and the Tempe climate (open air). EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
"""
from __future__ import annotations

from . import nfl2k5_official_marks as official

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

OWNER = "nfl2k5_state_farm_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_state_farm_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s00"
VENUES = (VENUE,)
#: height of the plaza round the building over the field, metres: the bowl is sunk into the ground
GRADE = 13.5                                    # the plaza over the field (SOURCED: the drum's solve, see DRUM)
TOWER_AREA = 1200.0
TOWER_MIN_H, TOWN_RADIUS = 60.0, 420.0

Mesh = mm.Mesh
LOW_END = 15                                    # the slot where the low outer shell round the north end stops


def np_len(v):
    return float(math.np_norm(np.asarray(v, float)))


toward_field, up_toward_field, up, down = mm.toward_field, mm.up_toward_field, mm.up, mm.down
sha = um.sha
_FOOTPRINT = None


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


#: b81: the bowl measured on four solved pictures (Commons, 2019-12-28 from the south stand, 2021-10-28 from the north-west corner,
#: 2024-12-31 from the north stand; the December 2026 Jets game from the field): the goal posts and field lines land within 1 to 2
#: px, points seen on two pictures agree within 0.1 to 0.6 m. A ray is (front x, front z, back x, back z, aisle), east half; the
#: west half mirrors it. South is the tray's end: the side stands stop at a red wall 37 m off the middle, and only a low stand
#: closes that end.
LOWER_E = ((37.2, 57.8, 37.2, 103.0, 1), (39.4, 56.2, 48.5, 91.0, 1), (41.6, 52.6, 58.5, 77.0, 1), (43.0, 46.0, 67.5, 60.5, 1),
           (43.1, 35.0, 71.8, 40.0, 1), (43.1, 21.0, 72.4, 22.5, 1), (43.1, 7.0, 72.6, 7.5, 1),
           (43.1, -7.0, 72.6, -7.5, 1), (43.1, -21.0, 72.4, -22.5, 1), (43.1, -35.0, 71.8, -40.0, 1), (43.0, -46.0, 67.5, -60.5, 1),
           (40.6, -53.5, 58.5, -77.0, 1), (36.5, -59.0, 47.5, -88.0, 1), (30.0, -62.6, 36.0, -93.5, 1), (21.8, -62.9, 25.5, -94.0, 1),
           (13.0, -62.9, 15.0, -94.0, 1), (4.4, -62.9, 5.1, -94.0, 1))
SOUTH = ((-35.6, 59.4, -35.6, 70.0, 0), (-26.0, 60.6, -26.0, 71.0, 1), (-13.0, 60.6, -13.0, 71.0, 1), (0.0, 60.6, 0.0, 71.0, 1),
         (13.0, 60.6, 13.0, 71.0, 1), (26.0, 60.6, 26.0, 71.0, 1), (35.6, 59.4, 35.6, 70.0, 0))
#: the 200 level's front and back edge, midfield to the end columns
CLUB_E = ((74.4, 0.0, 80.3, 0.0, 0), (74.4, 7.4, 80.3, 7.6, 1), (74.3, 21.0, 80.2, 21.8, 1), (73.7, 33.5, 79.5, 35.6, 1), (71.6, 46.0, 77.0, 49.0, 1),
          (67.5, 57.5, 72.5, 61.2, 1), (61.5, 69.0, 66.0, 73.6, 1), (54.0, 79.0, 57.4, 84.0, 1), (46.0, 87.0, 48.2, 92.4, 1), (39.0, 92.0, 40.2, 97.6, 1))
#: the upper deck: the red names' edge, and the drum side of a full-depth section
UPPER_E = ((82.6, 0.0, 104.0, 0.0, 0), (82.6, 8.0, 104.0, 8.4, 1), (82.4, 22.0, 103.9, 23.6, 1), (81.6, 37.0, 102.4, 41.4, 1), (78.4, 53.0, 97.6, 60.6, 1),
           (73.4, 65.0, 90.8, 75.4, 1), (66.4, 76.0, 81.0, 89.6, 1), (57.5, 86.0, 68.4, 102.0, 1), (47.6, 93.5, 54.6, 111.0, 1), (42.4, 96.4, 46.6, 114.6, 1))
#: the deck gets shallower toward its ends in steps (first ray, last ray, rows, share of the full depth)
UPPER_STEPS = ((0, 5, 22, 1.0), (5, 7, 17, 0.78), (7, 9, 12, 0.56))
#: the walk with the floodlights round the bowl, under the roof
CATWALK_E = ((101.0, 0.0), (100.4, 25.0), (97.0, 46.0), (90.0, 63.0), (80.0, 81.0), (68.0, 94.5), (56.0, 102.0), (42.4, 104.6))

#: the drum (SOURCED: solved together from the overhead photo, the February 2023 air photo and the 2022 lot photo; 21 dark slots
#: between the silver shells): each slot's place on the roof's edge, how far the shell's foot stands out from it there, how much of
#: the low outer shell round the north end has begun there, the slot's width. Counter-clockwise from the east side's north slot.
DRUM = ((105.5, -51.4, 16.5, 0.85, 5.5), (105.6, -14.6, 16.5, 0.38, 5.5), (106.0, 15.3, 16.5, 0.0, 5.5), (105.2, 45.2, 16.5, 0.0, 5.5), (97.2, 81.6, 15.0, 0.0, 5.0),
        (75.6, 106.1, 14.0, 0.0, 4.5), (31.0, 123.7, 10.0, 0.0, 9.0), (-33.9, 122.8, 10.0, 0.0, 9.0), (-63.0, 113.8, 12.0, 0.0, 4.5), (-92.2, 87.0, 14.0, 0.0, 4.5),
        (-104.9, 45.0, 16.0, 0.0, 5.0), (-106.4, 14.8, 16.0, 0.0, 5.0), (-106.4, -14.4, 16.0, 0.0, 5.0), (-104.8, -49.8, 16.0, 0.0, 5.0), (-94.4, -87.5, 15.0, 0.0, 4.5),
        (-73.6, -114.1, 14.0, 0.0, 4.5), (-34.8, -127.1, 30.0, 1.0, 4.5), (0.6, -129.0, 31.0, 1.0, 4.5), (31.9, -128.1, 28.5, 1.0, 4.5), (62.9, -119.9, 18.5, 1.0, 5.0),
        (95.0, -92.0, 16.5, 1.0, 5.0))
#: the shell's outline from the foot up: share of the height, share of the foot's distance (the lot photo's silhouettes)
SHELL = ((0.0, 0.93), (0.22, 1.0), (0.42, 1.0), (0.60, 1.0), (0.72, 0.95), (0.82, 0.81), (0.91, 0.55), (1.0, 0.0))
#: where the low outer shell stands in front: share of the height, share of the foot's distance, the rest in metres
SHELL_LOW = ((0.0, 0.97, 0.0), (0.25, 1.0, 0.0), (0.42, 0.93, 0.0), (0.54, 0.55, 5.4), (0.60, 0.0, 11.8), (0.80, 0.0, 11.0), (0.92, 0.0, 7.0), (1.0, 0.0, 0.0))
#: OpenStreetMap's frame (x, z) of the site seen from the field's own: the field's middle and the turn (same solve)
SITE = (4.2, 29.8, 2.5)

PARAMS = dict(
    wall=dict(height=1.2, front=2.0),
    lower=dict(y0=2.3, y1=10.9, rows=32, bend=0.30, d0=0.6),
    south=dict(y0=2.2, y1=3.7, rows=9, bend=0.0, d0=0.6),
    club=dict(y0=14.4, y1=17.3, rows=6, bend=0.0, d0=0.4, fascia=(12.7, 14.0)),
    #: the suites over the 200 level: the lit rooms, the white edge with the partners, the open boxes under the red edge
    suites=dict(glass=(17.0, 19.5), white=(19.5, 20.7), boxes=(20.7, 23.6), white_z=52.0),
    upper=dict(y0=25.7, y1=40.0, rows=22, bend=0.06, d0=0.4, fascia=(23.6, 25.1), back_wall=1.2),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    #: the four great columns that carry the two Brunel trusses (SOURCED on two pictures)
    columns=dict(x=(36.4, 41.8), z=(101.8, 107.0), top=47.5),
    #: the roof (Walter P Moore: two panels about 258 x 275 ft, the rails' tangent point 206 ft over grade, two Brunel trusses of 700
    #: ft): the crown 62.8 m on the axis, falling ``c`` z^2 along and ``k``, ``k2`` across; the opening (half ``ox`` by ``oz``). The
    #: measured top chords (60 to 65 m) and the lower chord (40.4 m at midfield, 47.2 m at the columns) agree with it.
    roof=dict(crown=62.8, c=0.0008, k=0.245, edge=46.5, depth=3.0, station=9.0, ox=39.3, oz=66.0, panel=(86.0, 58.5), lift=3.4,
              rib_w=(3.0, 5.5), rail=(1.6, 1.4), chord=(40.4, 47.0, 104.4), chord_dx=(3.4, 3.0), bays=14, cross=(66.0, 84.0, 102.0), cross_h=5.0, side_every=17.5),
    #: the north board (Daktronics 2022: 30 x 117 ft) hangs in front of the suites, the south one (SOURCED: 50.8 m by 16.5 m) stands in
    #: front of the glass end
    boards=dict(north=dict(w=35.7, h=9.1, y=14.2, z=-96.0, wing=7.5), south=dict(w=50.8, h=16.4, y=18.8, z=118.0, wing=6.0), depth=1.6, strip=1.1),
    south_end=dict(ramp_z=(57.8, 103.0), banner=(37.3, 4.2, 10.4, 112.0), deck=11.0, beer=(26.0, 12.3, 16.0, 114.0), glass=(28.0, 36.4, 13.6, 47.0, 122.0)),
    north_end=dict(z=-111.0, picture=(-27.2, 28.0, 27.8, 45.9), slit=(29.3, 32.2, 27.4, 45.2), floor=25.3),
    facade=dict(cols=5, recess=2.6, bay=10.0, inner=11.0),
    logo=dict(w=21.0, h=10.5, y=26.0),
    roof_logos=dict(east=(82.0, 5.0), west=(-75.0, 0.0), w=38.0, h=19.0),
    catwalk=dict(y=(44.2, 45.7), lamp=1.7),
)


def _mirror_z(rows):
    return [(fx, -fz, bx, -bz, a) for fx, fz, bx, bz, a in rows]


def _west(rows):
    return [(-fx, fz, -bx, bz, a) for fx, fz, bx, bz, a in reversed(rows)]


class StateFarm(lv.Levis):
    GRADE = GRADE
    TOWER_MIN_H = TOWER_MIN_H
    PARAMS = PARAMS

    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        self.meshes, self.markers, self.light_points = {}, {}, []
        side = list(LOWER_E)
        self.lower_n = 2 * len(side)                              # the side and north rays come first, the south stand's close the ring
        ring = side + _west(side) + list(SOUTH)
        self.lower_rows = ring + ring[:1]
        self.loop, self.depths, self.aisles = self.rays(self.lower_rows, closed=True)
        a, b = self.profiles(self.depths, p["lower"]), self.profiles(self.depths, p["south"])
        self.lower_profiles = [a[i] if i < self.lower_n or i == len(self.loop) - 1 else b[i] for i in range(len(self.loop))]
        self.secs = [dict(lower=pr) for pr in self.lower_profiles]

    def footprint(self):
        return footprint()

    def outline(self):
        """The roof's edge: a smooth line through the 21 slots, counter-clockwise (4 points a shell)."""
        if getattr(self, "_edge", None) is None:
            self._edge = np.array([self.drum_at(i, t)[0] for i in range(len(DRUM)) for t in (0.0, 0.25, 0.5, 0.75)], float)
        return self._edge

    @staticmethod
    def drum_at(i, t):
        """((x, z) on the roof's edge, outward (x, z), foot distance, share of the low outer shell) ``t`` of the way from slot ``i``."""
        n = len(DRUM)
        a, b, c, d = (np.array(DRUM[(i + k) % n][:2], float) for k in (-1, 0, 1, 2))
        m0, m1 = (c - a) / 2, (d - b) / 2
        h = np_len(c - b)
        m0, m1 = m0 * min(1.0, h / max(1e-6, np_len(m0))), m1 * min(1.0, h / max(1e-6, np_len(m1)))
        t2, t3 = t * t, t * t * t
        p = b * (2 * t3 - 3 * t2 + 1) + m0 * (t3 - 2 * t2 + t) + c * (3 * t2 - 2 * t3) + m1 * (t3 - t2)
        g = b * (6 * t2 - 6 * t) + m0 * (3 * t2 - 4 * t + 1) + c * (6 * t - 6 * t2) + m1 * (3 * t2 - 2 * t)
        g = g / max(1e-6, np_len(g))
        q0, q1 = DRUM[i % n], DRUM[(i + 1) % n]
        if i % n == LOW_END:                                        # the low outer shell stops at this slot
            q0 = (q0[0], q0[1], 14.0, 0.0, q0[4])
        k = t2 * (3 - 2 * t)
        return p, np.array([g[1], -g[0]]), q0[2] + (q1[2] - q0[2]) * k, q0[3] + (q1[3] - q0[3]) * k

    def shell(self, p, n, foot, low, back=0.0):
        """The shell's section at one place: points from the plaza up to the roof's edge."""
        y0, y1 = self.GRADE - 0.5, self.p["roof"]["edge"]
        out = []
        for (f, a), (fl, al, bl) in zip(SHELL, SHELL_LOW):
            d = (a * foot) * (1 - low) + (al * foot + bl) * low
            d = max(0.0, d - back)
            e = f * (1 - low) + fl * low
            out.append((float(p[0] + n[0] * d), y0 + (y1 - y0) * e, float(p[1] + n[1] * d)))
        return out

    # -- the seats ------------------------------------------------------------------------------------------------------
    def _rows_surface(self, m, loop, profiles, first=0):
        rows, R = self.p["seats"]["rows_per_grid"], len(profiles[0]) - 1
        ks = [first] + [k for k in range(0, R, rows) if k > first] + [R]
        pts = [[self.at(lp, *pr[k]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), k / self.p["seats"]["rows_per_v"]) for lp in loop] for k in ks]
        a = min(range(len(ks)), key=lambda i: abs(ks[i] - 0.35 * R))
        b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - 0.68 * R)))
        for mat, i0, i1 in (("sf_seat_front", 0, a), ("sf_seat_mid", a, b), ("sf_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    def _lower(self):
        """The red field wall, the charcoal front with the club's name behind it, the 100 level round the sides and the north end,
        the low south stand."""
        p, loop, prof = self.p, self.loop, self.lower_profiles
        wall, front, L = p["wall"]["height"], p["wall"]["front"], loop[-1].s
        k_ = round(L / 27.0) / L                              # the wall's picture, a whole number of times round the field
        n = len(loop) - 1
        cut = self.lower_n - 1                                # the segments either side of the ramps carry no seats
        groups = [list(range(i, min(i + 4, cut) + 1)) for i in range(0, cut, 4)] + [[cut, cut + 1]]
        groups += [list(range(cut + 1, n)), [n - 1, n]]
        for g, idx in enumerate(groups):
            m = self.mesh(f"sf_low{g:02d}")
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            u = [-lp.s * k_ for lp in lps]                       # the loop runs against the reading direction
            m.grid("sf_wall", [[(lp.x, 0.0, lp.z) for lp in lps], [(lp.x, wall, lp.z) for lp in lps]],
                   [[(x, 1.0) for x in u], [(x, 0.0) for x in u]], facing=toward_field)
            if idx in ([cut, cut + 1], [n - 1, n]):
                continue
            m.grid("sf_wall_front", [[self.at(lp, 0.25, wall - 0.1) for lp in lps], [self.at(lp, 0.25, front) for lp in lps]],
                   [[(x, 1.0) for x in u], [(x, 0.0) for x in u]], facing=toward_field)
            m.grid("sf_concrete", [[self.at(lp, 0.0, wall) for lp in lps], [self.at(lp, 0.25, wall) for lp in lps]],
                   [[(lp.s / 8, v) for lp in lps] for v in (0.0, 0.1)], facing=up)
            m.grid("sf_concrete", [[self.at(lp, 0.25, front) for lp in lps], [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                   [[(lp.s / 8, v) for lp in lps] for v in (0.0, 0.1)], facing=up_toward_field)
            self._rows_surface(m, lps, prs)
            self._crowd(m, lps, prs)

    def _tier(self, key, rows, q, base, name=None):
        """A tier on its measured rays: its front edge (what is on it by place), its underside, the rows and people, its end walls."""
        loop, depths, aisles = self.rays(rows)
        prof = self.profiles(depths, q)
        keep = self.loop, self.aisles
        self.loop, self.aisles = loop, aisles
        y0, y1 = q["fascia"]
        n, L = len(loop) - 1, loop[-1].s
        per = L / max(1, round(L / 48.0))
        for i in range(0, n, 4):
            idx = list(range(i, min(i + 4, n) + 1))
            lps, prs = [loop[j] for j in idx], [prof[j] for j in idx]
            m = self.mesh(f"sf_{name or key}{i:02d}")
            for a, b in zip(lps[:-1], lps[1:]):
                mid = abs(a.z + b.z) / 2
                mat = "sf_names" if key == "upper" else ("LIGHT_sf_ribbon" if mid < 42.0 or mid > 62.0 else "sf_soffit")
                v1 = 1.0
                if mat == "sf_soffit":
                    self.ribbon_gaps.append((a, b, y0, y1, per))
                m.grid(mat, [[(a.x, y0, a.z), (b.x, y0, b.z)], [(a.x, y1, a.z), (b.x, y1, b.z)]],
                       [[(-a.s / per, v1), (-b.s / per, v1)], [(-a.s / per, 0.0), (-b.s / per, 0.0)]], facing=toward_field)
            m.grid("sf_concrete", [[(lp.x, y1, lp.z) for lp in lps], [self.at(lp, *pr[0]) for lp, pr in zip(lps, prs)]],
                   [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.1) for lp in lps]], facing=up_toward_field)
            m.grid("sf_soffit", [[self.at(lp, 0.02, y0) for lp in lps], [self.at(lp, 7.0, y0 + 0.3) for lp in lps]],
                   [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.9) for lp in lps]], facing=down)
            self._rows_surface(m, lps, prs)
            self._crowd(m, lps, prs)
        m = self.mesh(f"sf_{name or key}_ends")
        for lp, pr, s_ in ((loop[0], prof[0], -1.0), (loop[-1], prof[-1], 1.0)):
            along = np.array([-lp.nz, 0.0, lp.nx]) * s_
            step = max(1, q["rows"] // 4)
            hi = [self.at(lp, d, y + 0.5) for d, y in pr[::step]]
            lo = [self.at(lp, max(0.0, d), max(base, y0 + (y - pr[0][1]) * 0.6)) for d, y in pr[::step]]
            uv = [[(k / 3.0, 1.0) for k in range(len(hi))], [(k / 3.0, 0.0) for k in range(len(hi))]]
            for f in (along, -along):
                m.grid("sf_concrete", [lo, hi], uv, facing=lambda _p, f=f: f)
        self.loop, self.aisles = keep
        return loop, prof

    def _upper(self):
        """The 400 level, shallower toward its ends in steps; the walk behind it out to the drum."""
        q = self.p["upper"]
        ring = [tuple(p_) for p_ in self.outline()]
        self.upper, full = [], []
        for sx in (1.0, -1.0):
            for k, (a, b, rows, f) in enumerate(UPPER_STEPS):
                cut = [(fx, fz, fx + (bx - fx) * f, fz + (bz - fz) * f, al) for fx, fz, bx, bz, al in UPPER_E[a:b + 1]]
                half = [[(sx * fx, sz * fz, sx * bx, sz * bz, al) for fx, fz, bx, bz, al in cut] for sz in (1.0, -1.0)]
                lists = [list(reversed(half[1][1:])) + half[0]] if k == 0 else half
                for j, rays in enumerate(lists):
                    if (rays[0][1] < rays[-1][1]) == (sx > 0):          # always round the field the same way as the wall
                        rays = list(reversed(rays))
                    d = dict(q, rows=rows, y1=q["y0"] + (q["y1"] - q["y0"]) * f)
                    t = self._tier("upper", rays, d, 23.6, name=f"up{'e' if sx > 0 else 'w'}{k}{j}")
                    self.upper.append((t, d))
        for (lps, prof), d in self.upper:
            m = self.mesh("sf_rim")
            P = [self.at(lp, pr[-1][0] + 0.4, 0.0) for lp, pr in zip(lps, prof)]
            top = d["y1"] + q["back_wall"]
            self._wall_run(m, "sf_concrete", P, d["y1"] - 0.3, top)
            self._floor_run(m, "sf_concrete", P, [self._to_ring(a, ring) for a in P], top)

    def _suites(self):
        """Between the 200 and the 400 level: the lit rooms, the partners' white edge along the sides (grey round the corners), the
        open boxes; behind the 100 level the concourse."""
        q = self.p["suites"]
        for sx in (1.0, -1.0):
            half = [(sx * fx, fz, sx * bx, bz, a) for fx, fz, bx, bz, a in CLUB_E]
            rows = list(reversed(_mirror_z(half[1:]))) + half
            loop, depths, _a = self.rays(rows if sx < 0 else list(reversed(rows)))
            m = self.mesh("sf_suites_e" if sx > 0 else "sf_suites_w")
            G = [self.at(lp, d + 1.6, 0.0) for lp, d in zip(loop, depths)]
            E = [self.at(lp, d + 0.3, 0.0) for lp, d in zip(loop, depths)]
            self._wall_run(m, "LIGHT_sf_glass", G, *q["glass"], per=16.0)
            self._floor_run(m, "sf_concrete", E, G, self.p["club"]["y1"])
            S = np.concatenate([[0.0], np.cumsum([math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(E[:-1], E[1:])])])
            side = [i for i in range(len(E)) if abs(E[i][2]) < q["white_z"]]
            s0, s1 = S[side[0]], S[side[-1]]
            y0, y1 = q["white"]
            for a in range(len(E) - 1):
                b = a + 1
                on = a >= side[0] and b <= side[-1]
                u = [((s1 - S[i]) / (s1 - s0) * 2.0) if on else S[i] / 8.0 for i in (a, b)]
                m.grid("LIGHT_sf_partners" if on else "sf_concrete", [[(E[i][0], y0, E[i][2]) for i in (a, b)], [(E[i][0], y1, E[i][2]) for i in (a, b)]],
                       [[(x, 1.0 if on else 0.12) for x in u], [(x, 0.0) for x in u]], facing=toward_field)
            self._floor_run(m, "sf_soffit", E, G, y0, facing=down)
            self._floor_run(m, "sf_concrete", E, G, y1)
            self._wall_run(m, "LIGHT_sf_boxes", G, *q["boxes"], per=12.0)
        # the concourse behind the 100 level, sides and north
        idx = range(self.lower_n)
        A = [self.at(self.loop[i], self.depths[i] + 0.3, 0.0) for i in idx]
        B = [self.at(self.loop[i], self.depths[i] + 8.0, 0.0) for i in idx]
        y = self.p["lower"]["y1"]
        for i in range(0, self.lower_n - 1, 11):
            j = min(i + 11, self.lower_n - 1)
            m = self.mesh(f"sf_conc{i:02d}")
            self._floor_run(m, "sf_concrete", A[i:j + 1], B[i:j + 1], y)
            self._wall_run(m, "LIGHT_sf_concourse", B[i:j + 1], y, 13.1)

    # -- the two ends -----------------------------------------------------------------------------------------------------
    def _flat(self, m, mat, x0, x1, y0, y1, z, sz, uv=(0.0, 1.0, 0.0, 1.0)):
        """A flat panel across the building at ``z`` that the field reads (``sz`` the end's side), picture ``uv`` u0, u1, v0, v1."""
        f = np.array([0.0, 0.0, -float(sz)])
        a, b = (x1, x0) if sz > 0 else (x0, x1)                    # looking south, east is on the left
        u0, u1, v0, v1 = uv
        m.quad(mat, (a, y0, z), (b, y0, z), (b, y1, z), (a, y1, z), (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda _p: f)

    def _columns(self):
        q = self.p["columns"]
        (x0, x1), (z0, z1) = q["x"], q["z"]
        for sz in (1.0, -1.0):
            m = self.mesh("sf_columns_s" if sz > 0 else "sf_columns_n")
            for sx in (1.0, -1.0):
                c = np.array([sx * (x0 + x1) / 2, q["top"] / 2, sz * (z0 + z1) / 2])
                m.box("sf_column", c, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((x1 - x0) / 2, q["top"] / 2, (z1 - z0) / 2), uvscale=1 / 12.0)
                xs = sorted((sx * (x0 + 1.3), sx * (x1 - 1.3)))
                self._flat(m, "sf_red", xs[0], xs[1], 26.2 if sz < 0 else 17.0, 44.5, sz * (z0 - 0.08), sz)

    def _south(self):
        """The tray's end: the red walls where the side stands stop, the REDZONE front, the beer deck, the glass wall."""
        q = self.p["south_end"]
        m = self.mesh("sf_south_end")
        z0, z1 = q["ramp_z"]
        prof = self.lower_profiles[0]
        for sx in (1.0, -1.0):
            f = lambda _p, s=sx: np.array([-s, 0.0, 0.0])  # noqa: E731
            zz = [z0] + [z0 + prof[k][0] for k in range(0, len(prof), 8)]
            yy = [2.0] + [prof[k][1] + 0.9 for k in range(0, len(prof), 8)]
            # the words read from the field and stand at the high end on both sides
            u = [((z - z0) / (z1 - z0)) if sx > 0 else 0.47 - (z - z0) / (z1 - z0) for z in zz]
            top = max(yy)
            m.grid("sf_ramp", [[(sx * 37.1, 0.0, z) for z in zz], [(sx * 37.1, y, z) for y, z in zip(yy, zz)]],
                   [[(x, 1.0) for x in u], [(x, 1.0 - y / top) for x, y in zip(u, yy)]], facing=f)
        # the floor where the tray rolls out, the dark behind the stand and under the front
        m.quad("sf_asphalt", (-37.1, 0.04, 70.0), (37.1, 0.04, 70.0), (37.1, 0.04, 121.0), (-37.1, 0.04, 121.0), (0, 0), (8, 0), (8, 6), (0, 6), facing=up)
        self._flat(m, "sf_dark", -37.1, 37.1, 0.0, 4.4, 113.0, 1)
        w, y0, y1, z = q["banner"]
        self._flat(m, "sf_redzone", -w, w, y0, y1, z, 1)
        m.quad("sf_concrete", (-w, q["deck"], z), (w, q["deck"], z), (w, q["deck"], 122.0), (-w, q["deck"], 122.0), (0, 0), (9, 0), (9, 1), (0, 1), facing=up)
        self._flat(m, "sf_rail", -w, w, y1, q["deck"] + 1.0, z + 0.2, 1, (0.0, 18.0, 0.0, 1.0))
        w, y0, y1, z = q["beer"]
        self._flat(m, "sf_beer", -w, w, y0, y1, z, 1)
        x0, x1, y0, y1, z = q["glass"]
        self._flat(m, "sf_daywall", x0, x1, y0, y1, z, 1, (0.0, 2.0, 0.0, 6.0))
        self._flat(m, "sf_daywall", -x1, -x0, y0, y1, z, 1, (0.0, 2.0, 0.0, 6.0))
        self._flat(m, "sf_endwall", -x0, x0, q["deck"], y1 + 2.0, z + 0.05, 1, (0.0, 6.0, 0.0, 4.0))
        for s in (1.0, -1.0):
            self._flat(m, "sf_endwall", *sorted((s * x1, s * 42.0)), 0.0, y1 + 2.0, z, 1, (0.0, 0.6, 0.0, 4.0))
            # the building's own side walls from the columns out to the glass
            n = lambda _p, s=s: np.array([-s, 0.0, 0.0])  # noqa: E731
            m.quad("sf_endwall", (s * 41.9, 0.0, 104.0), (s * 41.9, 0.0, 122.0), (s * 41.9, 50.0, 122.0), (s * 41.9, 50.0, 104.0),
                   (0, 4), (2, 4), (2, 0), (0, 0), facing=n)
        self._flat(m, "sf_truss", -36.4, 36.4, 40.2, 47.2, 119.6, 1, (0.0, 10.0, 0.02, 0.98))

    def _north(self):
        """The closed end over the 100 level: the suites behind the board, the red edge, the standing deck, the picture wall with the
        club's name and its pennants, the window slits."""
        q = self.p["north_end"]
        m = self.mesh("sf_north_end")
        X = 42.0
        up0, up1 = self.p["upper"]["fascia"]
        self._flat(m, "LIGHT_sf_concourse", -X, X, self.p["lower"]["y1"], 14.0, -101.0, -1, (0.0, 5.0, 0.0, 1.0))
        self._flat(m, "LIGHT_sf_boxes", -X, X, 14.0, up0, -99.5, -1, (0.0, 7.0, 0.0, 3.0))
        self._flat(m, "sf_names", -X, X, up0, up1, -97.6, -1, (0.0, 1.75, 0.0, 1.0))
        m.quad("sf_soffit", (-X, up0, -99.6), (X, up0, -99.6), (X, up0, -97.6), (-X, up0, -97.6), (0, 0), (10, 0), (10, 0.3), (0, 0.3), facing=down)
        m.quad("sf_concrete", (-X, up1, q["z"]), (X, up1, q["z"]), (X, up1, -97.6), (-X, up1, -97.6), (0, 0), (10, 0), (10, 1.6), (0, 1.6), facing=up)
        self._flat(m, "sf_rail", -X, X, up1, up1 + 1.0, -97.7, -1, (0.0, 20.0, 0.0, 1.0))
        self._flat(m, "sf_endwall", -X, X, up1, 50.0, q["z"], -1, (0.0, 7.0, 0.0, 2.2))
        x0, x1, y0, y1 = q["picture"]
        self._flat(m, "sf_north_wall", x0, x1, y0, y1, q["z"] + 0.12, -1)
        x0, x1, y0, y1 = q["slit"]
        for a, b in ((x0, x1), (-x1, -x0)):
            self._flat(m, "sf_daywall", a, b, y0, y1, q["z"] + 0.10, -1, (0.0, 1.0, 0.0, 4.0))

    # -- the boards --------------------------------------------------------------------------------------------------------
    def _boards(self):
        q = self.p["boards"]
        m = self.mesh("sf_boards")
        self.markers["jumbo"], self.board_frames = [], []
        for key, end in (("north", -1), ("south", 1)):
            b = q[key]
            W, H, wing, y0, zc = b["w"], b["h"], b["wing"], b["y"], b["z"]
            face = np.array([0.0, 0.0, -float(end)])
            right = np.cross(-face, (0.0, 1.0, 0.0))
            hood = 2.2 if end > 0 else 0.0
            full = W / 2 + wing
            c = np.array([0.0, y0 - q["strip"], zc])
            tall = H + q["strip"] + hood
            m.box("sf_black", c + [0, tall / 2, 0], (right, (0, 1, 0), face), (full + 0.25, tall / 2 + 0.2, q["depth"] / 2), uvscale=0.1, bottom=True)
            zf = zc - end * (q["depth"] / 2 + 0.05)
            (U0, U1), (V0, V1) = self.board_crop(W / H)
            self._flat(m, "jumbo_tron", -W / 2, W / 2, y0, y0 + H, zf, end, (U0, U1, V0, V1))
            self._flat(m, "LIGHT_sf_ribbon", -W / 2, W / 2, y0 - q["strip"] + 0.1, y0 - 0.05, zf, end,
                       (0.0, max(1.0, round(W / 48.0)), 0.0, 1.0))          # whole strips: the last word ends before the board does
            for s in (-1, 1):                                        # s: the viewer's left and right
                xs = sorted((right[0] * s * (W / 2 + 0.1), right[0] * s * full))
                self._flat(m, f"LIGHT_sf_{key}_{'left' if s < 0 else 'right'}", xs[0], xs[1], y0, y0 + H, zf, end)
            if end > 0:
                self._flat(m, "LIGHT_sf_board_sign", -12.7, 12.7, y0 + H + 0.15, y0 + H + 2.05, zf, end)
            self.markers["jumbo"].append((0.0, y0 + H / 2, float(zf)))
            self.board_frames.append(dict(centre=np.array([0.0, y0, zc]), right=right, face=face, width=W, height=H, wing=wing, z=zf, strip_y=y0 - q["strip"] / 2))

    # -- the roof -------------------------------------------------------------------------------------------------------
    def _share(self, x, z):
        """How far out toward the drum a place lies: 0 in the middle, 1 at the roof's edge."""
        if abs(x) + abs(z) < 1.0:
            return 0.0
        e = self._to_ring((x * 0.01, 0.0, z * 0.01), [tuple(p_) for p_ in self.outline()])
        return min(1.0, math.dist((x, z), (0.0, 0.0)) / max(1e-6, math.dist((e[0], e[2]), (0.0, 0.0))))

    def roof_top(self, x, z):
        """The roof: the crown over the axis, straight down to the sides, meeting the drum's level edge all round."""
        q = self.p["roof"]
        y = q["crown"] - q["c"] * z * z - q["k"] * max(0.0, abs(x) - q["ox"])
        k = max(0.0, (self._share(x, z) - 0.85) / 0.15)
        return y + (q["edge"] - y) * k * k * (3 - 2 * k)

    def roof_under(self, x, z):
        k = max(0.0, (self._share(x, z) - 0.60) / 0.40)
        return self.roof_top(x, z) - self.p["roof"]["depth"] * (1 - k) - 0.5 * k

    def in_opening(self, x, z):
        q = self.p["roof"]
        return abs(x) < q["ox"] and abs(z) < q["oz"]

    def _roof_stations(self):
        q = self.p["roof"]
        P = self.outline()
        z0, z1 = float(P[:, 1].min()), float(P[:, 1].max())
        out = []
        for z in sorted({float(v) for v in np.linspace(z0, z1, 23)} | {-q["oz"], q["oz"]}):
            z_ = min(max(z, z0 + 0.05), z1 - 0.05)
            xs = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                if (a[1] - z_) * (b[1] - z_) <= 0 and a[1] != b[1]:
                    xs.append(a[0] + (b[0] - a[0]) * (z_ - a[1]) / (b[1] - a[1]))
            if len(xs) >= 2:
                out.append((z_, min(xs), max(xs)))
        return out

    def _roof(self):
        """The fixed roof round the opening in four grids, top and underside, and the opening's edge."""
        q = self.p["roof"]
        st = self._roof_stations()
        top_m, und = self.mesh("sf_roof_top"), self.mesh("sf_roof_under")
        ox, oz = q["ox"], q["oz"]

        def emit(rows, side):
            rows_t = [[(x, self.roof_top(x, z), z) for x in xs] for z, xs in rows]
            rows_u = [[(x, self.roof_under(x, z), z) for x in xs] for z, xs in rows]
            uv = [[((z / 17.5, x / 17.5) if side else (x / 17.5, z / 17.5)) for x in xs] for z, xs in rows]
            top_m.grid("sf_fabric_top", rows_t, [[(x / 12.0, z / 12.0) for x in xs] for z, xs in rows], facing=up)
            und.grid("sf_fabric_under", rows_u, uv, facing=down)
        emit([(z, list(np.linspace(xa, -ox, 5))[:-1] + list(np.linspace(-ox, ox, 5)) + list(np.linspace(ox, xb, 5))[1:] if xa < -ox and xb > ox else list(np.linspace(xa, xb, 13))) for z, xa, xb in st if z <= -oz + 1e-6], False)
        emit([(z, list(np.linspace(xa, -ox, 5))[:-1] + list(np.linspace(-ox, ox, 5)) + list(np.linspace(ox, xb, 5))[1:] if xa < -ox and xb > ox else list(np.linspace(xa, xb, 13))) for z, xa, xb in st if z >= oz - 1e-6], False)
        emit([(z, list(np.linspace(xa, -ox, 5))) for z, xa, xb in st if -oz - 1e-6 <= z <= oz + 1e-6], True)
        emit([(z, list(np.linspace(ox, xb, 5))) for z, xa, xb in st if -oz - 1e-6 <= z <= oz + 1e-6], True)
        # the rim all round, on the drum's own edge points: the grids' straight ends leave slivers of sky along it
        ring = [tuple(p_) for p_ in self.outline()]
        ring = ring + ring[:1]
        for m, mat, fn, dy, fc in ((top_m, "sf_fabric_top", self.roof_top, 0.12, up), (und, "sf_fabric_under", self.roof_under, -0.12, down)):
            m.grid(mat, [[(x * k, fn(x * k, z * k) + dy, z * k) for x, z in ring] for k in (0.92, 1.0)], [[(x * k / 12.0, z * k / 12.0) for x, z in ring] for k in (0.92, 1.0)], facing=fc)
        edge = self.mesh("sf_roof_edge")
        for a, b, n in (((-ox, -oz), (ox, -oz), (0.0, 1.0)), ((ox, -oz), (ox, oz), (-1.0, 0.0)), ((ox, oz), (-ox, oz), (0.0, -1.0)), ((-ox, oz), (-ox, -oz), (1.0, 0.0))):
            ts = np.linspace(0, 1, 9)
            pts = [np.array(a) + (np.array(b) - np.array(a)) * t for t in ts]
            lo = [(float(p[0]), self.roof_under(float(p[0]), float(p[1])), float(p[1])) for p in pts]
            hi = [(float(p[0]), self.roof_top(float(p[0]), float(p[1])) + 1.0, float(p[1])) for p in pts]
            edge.grid("sf_steel", [lo, hi], [[(t * 16, 1.0) for t in ts], [(t * 16, 0.0) for t in ts]], facing=lambda p_, n=n: np.array([n[0], 0.0, n[1]]))

    def _tube(self, m, pts, w, h, mat="sf_steel"):
        """A square steel chord through ``pts``."""
        P = [np.array(p, float) for p in pts]
        L = np.concatenate([[0.0], np.cumsum([math.np_norm(b - a) for a, b in zip(P[:-1], P[1:])])])
        d = P[-1] - P[0]; d[1] = 0.0; d /= math.np_norm(d)
        s = np.array([-d[2], 0.0, d[0]])
        off = [(-s * w / 2 + [0, -h / 2, 0], s * w / 2 + [0, -h / 2, 0], (0.0, -1.0, 0.0)), (s * w / 2 + [0, -h / 2, 0], s * w / 2 + [0, h / 2, 0], s),
               (-s * w / 2 + [0, -h / 2, 0], -s * w / 2 + [0, h / 2, 0], -s)]
        for a, b, n in off:
            m.grid(mat, [[tuple(p + a) for p in P], [tuple(p + b) for p in P]], [[(l / 6.0, 0.0) for l in L], [(l / 6.0, 0.5) for l in L]], facing=lambda _p, n=np.array(n): n)

    def _truss(self):
        """The two Brunel trusses (700 ft each): one heavy lower chord sagging to 40 m over midfield, two top chords along the opening's
        edge, the V struts between them; the lattice trusses across the closed ends and out over the stands (all SOURCED)."""
        q = self.p["roof"]
        y0, y1, zt = q["chord"]
        inn, out = q["chord_dx"]
        zs = np.linspace(-zt, zt, q["bays"] + 1)
        low = lambda z: y0 + (y1 - y0) * (z / zt) * (z / zt)  # noqa: E731
        for side in (-1, 1):
            m = self.mesh("sf_truss_e" if side > 0 else "sf_truss_w")
            X = side * (q["ox"] - 0.3)
            pinch = lambda z: 1.0 if abs(z) < 88.0 else max(0.15, 1.0 - (abs(z) - 88.0) / 19.0)  # noqa: E731
            top = lambda x, z: max(low(z) + 0.6, self.roof_top(X, z) - 0.9 - 1.6 * max(0.0, abs(z) - 60.0) / 44.0)  # noqa: E731
            self._tube(m, [(X, low(z), z) for z in zs], 1.0, 1.0)
            for dx in (-inn, out):
                line = [(X + side * dx * pinch(z), top(X, z), z) for z in zs]
                self._tube(m, line, 0.7, 0.7)
                for f in (1.0, -1.0):
                    m.grid("sf_brunel", [[(X, low(z), z) for z in zs], line], [[(k, 1.0) for k in range(len(zs))], [(k, 0.0) for k in range(len(zs))]],
                           facing=lambda _p, f=f: np.array([f, 0.0, 0.0]))
        m = self.mesh("sf_cross")
        for sz in (1.0, -1.0):
            for zc in q["cross"]:
                xs = np.linspace(-q["ox"] + 2.0, q["ox"] - 2.0, 5)
                z = sz * zc
                hi = [(float(x), self.roof_under(float(x), z) + 0.1, z) for x in xs]
                lo = [(x, y - q["cross_h"], z) for x, y, z in hi]
                for f in (1.0, -1.0):
                    m.grid("sf_truss", [lo, hi], [[(x / 7.5, 0.98) for x in xs], [(x / 7.5, 0.02) for x in xs]], facing=lambda _p, f=f: np.array([0.0, 0.0, f]))
        # out over the stands
        ring = [tuple(p_) for p_ in self.outline()]
        for side in (-1, 1):
            for z in np.arange(-5, 6) * q["side_every"]:
                z = float(z)
                xo = abs(self._to_ring((side * 1.0, 0.0, z / 60.0), ring)[0]) if abs(z) > 1e-6 else 112.0
                xs = [side * x for x in np.linspace(q["ox"] + 3.0, min(103.0, 112.0 - 0.0022 * z * z), 4)]
                hi = [(x, self.roof_under(x, z) + 0.1, z) for x in xs]
                lo = [(x, y - 4.6, z) for x, y, z in hi]
                for f in (1.0, -1.0):
                    m.grid("sf_truss", [lo, hi], [[(abs(x) / 7.5, 0.98) for x in xs], [(abs(x) / 7.5, 0.02) for x in xs]], facing=lambda _p, f=f: np.array([0.0, 0.0, f]))

    def _catwalk(self):
        """The white walk round the bowl under the roof, its floodlights in groups."""
        q = self.p["catwalk"]
        y0, y1 = q["y"]
        m, lm = self.mesh("sf_catwalk"), self.mesh("sf_lights")
        for sx in (1.0, -1.0):
            half = [(sx * x, z) for x, z in CATWALK_E]
            P = [np.array([x, 0.0, z]) for x, z in list(reversed([(x, -z) for x, z in half[1:]])) + half]
            S = np.concatenate([[0.0], np.cumsum([math.np_norm(b - a) for a, b in zip(P[:-1], P[1:])])])
            m.grid("sf_truss", [[(p[0], y0, p[2]) for p in P], [(p[0], y1, p[2]) for p in P]], [[(s / 2.5, 0.98) for s in S], [(s / 2.5, 0.02) for s in S]], facing=toward_field)
            for t in np.arange(9.0, S[-1] - 6.0, 18.5):
                A, B = [np.array([float(np.interp(v, S, [p[k] for p in P])) for k in (0, 1, 2)]) for v in (t - 5.2, t + 5.2)]
                n = -(A + B); n /= math.np_norm(n)
                nn = n * 0.8 + np.array([0.0, -0.6, 0.0])
                a, b = (A, B) if float(np.sum(np.cross(-n, (0.0, 1.0, 0.0)) * (B - A))) > 0 else (B, A)
                a, b, h = a + n * 0.5 + [0, y0 - 0.9, 0], b + n * 0.5 + [0, y0 - 0.9, 0], np.array([0.0, q["lamp"], 0.0]) - n * 0.7
                lm.quad("LIGHT_sf_lights", a, b, b + h, a + h, (0, 1), (2, 1), (2, 0), (0, 0), facing=lambda _p, nn=nn: nn)
                self.light_points.append(tuple(float(v) for v in (a + b) / 2 + [0, 0.9, 0]))
        for sz in (1.0, -1.0):
            for f in (1.0, -1.0):
                m.quad("sf_truss", (-42.4, y0, sz * 104.6), (42.4, y0, sz * 104.6), (42.4, y1, sz * 104.6), (-42.4, y1, sz * 104.6), (0, 0.98), (34, 0.98), (34, 0.02), (0, 0.02),
                       facing=lambda _p, f=f: np.array([0.0, 0.0, f]))

    def _panels(self):
        """The two retractable panels parked open over the ends (Walter P Moore: about 258 x 275 ft each), on the trusses' rails."""
        q = self.p["roof"]
        pw, pl = q["panel"]
        m = self.mesh("sf_panels")
        P = self.outline()
        zmax = float(min(abs(P[:, 1].min()), P[:, 1].max()))
        for zs_ in (-1, 1):
            z0, z1 = zs_ * q["oz"], zs_ * min(q["oz"] + pl, zmax - 4.0)
            zz, xs = np.linspace(z0, z1, 9), np.linspace(-pw / 2, pw / 2, 7)
            top = [[(float(x), self.roof_top(0.0, float(z)) + q["lift"] * (1.0 - 0.35 * math.pow(abs(x) / (pw / 2), 2)), float(z)) for x in xs] for z in zz]
            m.grid("sf_panel_top", top, [[((x + pw / 2) / pw, (z - z0) / (z1 - z0) * 2.0) for x in xs] for z in zz], facing=up)
            for rowk, n in ((0, (0.0, -float(zs_))), (-1, (0.0, float(zs_)))):
                row = top[rowk]
                lo = [(x, self.roof_top(0.0, z) - 0.4, z) for x, _y, z in row]
                m.grid("sf_panel_top", [lo, row], [[(k * 2, 1.0) for k in range(len(row))], [(k * 2, 0.0) for k in range(len(row))]], facing=lambda p_, n=n: np.array([n[0], 0.0, n[1]]))
            for colk, n in ((0, (-1.0, 0.0)), (-1, (1.0, 0.0))):
                col = [r[colk] for r in top]
                lo = [(x, self.roof_top(0.0, z) - 0.4, z) for x, _y, z in col]
                m.grid("sf_panel_top", [lo, col], [[(k * 2, 1.0) for k in range(len(col))], [(k * 2, 0.0) for k in range(len(col))]], facing=lambda p_, n=n: np.array([n[0], 0.0, n[1]]))

    def _rails(self):
        """The panels' tracks along the opening."""
        q = self.p["roof"]
        w, h = q["rail"]
        m = self.mesh("sf_panels")
        zs = np.linspace(-q["oz"], q["oz"], 13)
        for side in (-1, 1):
            xr = side * (q["ox"] + 1.6)
            for face in (-1, 1):
                x = xr + face * w / 2
                m.grid("sf_panel_edge", [[(x, self.roof_top(x, z) - 0.2, z) for z in zs], [(x, self.roof_top(xr, z) + h, z) for z in zs]],
                       [[(z / 8.0, 1.0) for z in zs], [(z / 8.0, 0.0) for z in zs]], facing=lambda p_, f=face: np.array([float(f), 0.0, 0.0]))
            m.grid("sf_panel_edge", [[(xr - w / 2, self.roof_top(xr, z) + h, z) for z in zs], [(xr + w / 2, self.roof_top(xr, z) + h, z) for z in zs]],
                   [[(z / 8.0, 0.0) for z in zs], [(z / 8.0, 0.3) for z in zs]], facing=up)

    def _ribs(self):
        """The wide white strips of the fixed roof (SOURCED: the overhead and the air photo): one from every slot of the drum to the
        opening's corner or side, widening outward; four thin masts at the opening's corners."""
        q = self.p["roof"]
        m = self.mesh("sf_ribs")
        ox, oz = q["ox"] + 1.4, q["oz"]
        for x, z, _f, _l, wide in DRUM:
            sx, sz = (1.0 if x > 0 else -1.0), (1.0 if z > 0 else -1.0)
            a = np.array([x if abs(x) < 45.0 else sx * ox, sz * oz if abs(x) < 45.0 else max(-oz + 2, min(oz - 2, z * 0.72))])
            b = np.array([x, z])
            w0, w1 = q["rib_w"][0] / 2, (max(q["rib_w"][1], wide) if wide < 6 else 7.0) / 2
            if abs(x) < 45.0:
                w0 = w1
            d = (b - a) / np_len(b - a)
            nrm = np.array([-d[1], d[0]])
            ts = np.linspace(0.0, 0.995, 7)
            rows = [[], []]
            for t in ts:
                p, w = a + (b - a) * t, w0 + (w1 - w0) * t
                for k, sg in enumerate((-1.0, 1.0)):
                    e = p + nrm * w * sg
                    rows[k].append((float(e[0]), self.roof_top(float(p[0]), float(p[1])) + 0.35, float(e[1])))
            m.grid("sf_rib", rows, [[(t * 4, 0.0) for t in ts], [(t * 4, 1.0) for t in ts]], facing=up)
        for sx in (1.0, -1.0):
            for sz in (1.0, -1.0):
                x, z = sx * (q["ox"] + 5.0), sz * 57.0
                y = self.roof_top(x, z)
                for f in ((1.0, 0.0), (0.0, 1.0)):
                    m.quad("sf_panel_edge", (x - f[1] * 0.2, y, z - f[0] * 0.2), (x + f[1] * 0.2, y, z + f[0] * 0.2), (x + f[1] * 0.2, y + 15.0, z + f[0] * 0.2),
                           (x - f[1] * 0.2, y + 15.0, z - f[0] * 0.2), (0, 1), (0.1, 1), (0.1, 0), (0, 0), facing=lambda _p, f=f: np.array([f[0], 0.0, f[1]]))

    def _roof_letters(self):
        """The stadium's mark on the roof's two sides (SOURCED: the overhead photo): it reads from the middle of the opposite side's
        end, its emblem at the drum's edge."""
        q = self.p["roof_logos"]
        m = self.mesh("sf_roof_letters")
        hw, hh = q["w"] / 2, q["h"] / 2
        for side, key in ((1.0, "east"), (-1.0, "west")):
            x0, z0 = q[key]
            # right runs toward the axis, up toward +z on the east side and -z on the west side
            corner = lambda u, v, s=side, x0=x0, z0=z0: (x0 - s * u * hw, z0 + s * v * hh)  # noqa: E731
            us, vs = np.linspace(-1.0, 1.0, 7), (-1.0, 0.0, 1.0)
            C = [[corner(float(u), v) for u in us] for v in vs]
            m.grid("sf_logo", [[(x, self.roof_top(x, z) + 0.8, z) for x, z in row] for row in C],
                   [[((float(u) + 1) / 2, (1 - v) / 2) for u in us] for v in vs], facing=up)

    def _facade(self):
        """The drum: 21 silver shells, upright below and curving in to the roof's edge, a dark glass slot between each two; round the
        north end the low outer shell in front; inside, the grey sheet over the stands; the stadium's mark on both long sides."""
        q = self.p["facade"]
        g = self.mesh("sf_glass")
        n, top = len(DRUM), self.p["roof"]["edge"]
        s = 0.0
        vs = [1.0 - f for f, _a in SHELL]
        for i in range(n):
            m = self.mesh(f"sf_facade{i // 6}")
            L = math.dist(DRUM[i][:2], DRUM[(i + 1) % n][:2])
            t0, t1 = DRUM[i][4] / 2 / L, 1.0 - DRUM[(i + 1) % n][4] / 2 / L
            ts = np.linspace(t0, t1, q["cols"])
            at = [self.drum_at(i, float(t)) for t in ts]
            secs = [self.shell(*a) for a in at]
            mid = at[len(at) // 2][1]
            out = lambda _p, e=mid: np.array([e[0], 0.25, e[1]])  # noqa: E731
            per = L / max(1, round(L / q["bay"]))
            m.grid("sf_drum", [[sec[k] for sec in secs] for k in range(len(SHELL))], [[(float(t) * L / per, v) for t in ts] for v in vs], facing=out)
            # the slot before this shell: its glass set back, the shells' own edges beside it
            here = self.drum_at(i, float(t0))
            prev = self.drum_at((i - 1) % n, 1.0 - DRUM[i][4] / 2 / math.dist(DRUM[i][:2], DRUM[(i - 1) % n][:2]))
            a, b = self.shell(*prev, back=q["recess"]), self.shell(*here, back=q["recess"])
            e = prev[1] + here[1]
            e = e / np_len(e)
            g.grid("LIGHT_sf_facade_glass", [[x, y] for x, y in zip(a, b)], [[(0.0, v), (1.0, v)] for v in vs], facing=lambda _p, e=e: np.array([e[0], 0.1, e[1]]))
            along = np.array([b[0][0] - a[0][0], 0.0, b[0][2] - a[0][2]])
            along = along / np_len(along)
            for full, deep, f in ((self.shell(*prev), a, along), (self.shell(*here), b, -along)):
                g.grid("sf_panel_edge", [[x, y] for x, y in zip(full, deep)], [[(0.0, v * 6), (0.4, v * 6)] for v in vs], facing=lambda _p, f=f: f)
            # inside
            xs = [abs(a_[0][0]) for a_ in at]
            if max(xs) > 42.0:
                keep = [a_[0] for a_ in at if abs(a_[0][0]) > 40.0]
                if len(keep) > 1:
                    U = [s + L * k / (len(keep) - 1) for k in range(len(keep))]
                    m.grid("sf_inner", [[(p[0] * 0.996, q["inner"], p[1] * 0.996) for p in keep], [(p[0] * 0.996, top, p[1] * 0.996) for p in keep]],
                           [[(u / 25.0, 1.0) for u in U], [(u / 25.0, 0.0) for u in U]], facing=toward_field)
            s += L
        # the mark on the shells over the west and the east side's middle
        lq = self.p["logo"]
        for i in (1, 11):
            sec = [self.drum_at(i, t) for t in (0.14, 0.5, 0.86)]
            out = sec[1][1]
            far = max(float((p[0] - sec[1][0][0]) * out[0] + (p[1] - sec[1][0][1]) * out[1]) + f for p, _n, f, _l in sec) + 0.4
            f_ = np.array([float(out[0]), 0.0, float(out[1])])
            c_ = np.array([sec[1][0][0], lq["y"], sec[1][0][1]]) + f_ * far
            r_ = np.cross(-f_, (0.0, 1.0, 0.0)) * (lq["w"] / 2)
            h_ = np.array([0.0, lq["h"] / 2, 0.0])
            self.mesh("sf_facade_logo").quad("sf_logo", c_ - r_ - h_, c_ + r_ - h_, c_ + r_ + h_, c_ - r_ + h_, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, f=f_: f)

    def _ground(self):
        """The dark paved ways between the grass tray and the side walls (SOURCED: the 2019 and 2021 pictures)."""
        m = self.mesh("sf_ground")
        for s in (1.0, -1.0):
            zz = (-50.0, 0.0, 56.0)
            a, b = [(s * 38.2, 0.04, z) for z in zz], [(s * (43.1 if abs(z) < 46 else 41.2), 0.04, z) for z in zz]
            m.grid("sf_asphalt", [a, b], [[(z / 8.0, 0.0) for z in zz], [(z / 8.0, 0.6) for z in zz]], facing=up)

    def _exterior(self):
        """The plaza round the drum's foot and the shared surroundings (lots, roads, blocks, horizon), which come in the site's own
        frame and are turned and moved to the field's."""
        cx, cz, deg = SITE
        c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        ours = lambda x, z: ((x - cx) * c - (z - cz) * s_, (x - cx) * s_ + (z - cz) * c)  # noqa: E731
        site = lambda x, z: (x * c + z * s_ + cx, -x * s_ + z * c + cz)  # noqa: E731
        foot = [self.drum_at(i, t) for i in range(len(DRUM)) for t in (0.0, 0.5)]
        foot = foot + [foot[0]]

        def grow(k):
            return [(float(p[0] + n[0] * (f + k)), self.GRADE, float(p[1] + n[1] * (f + k))) for p, n, f, _l in foot]
        rings = [grow(-4.0), grow(14.0), grow(34.0)]
        self.mesh("sf_plaza").grid("sf_plaza", rings, [[(x / 20.0, z / 20.0) for x, _y, z in r_] for r_ in rings], facing=up)
        plaza = [site(x, z) for x, _y, z in rings[-1][:-1]]

        class Site:
            meshes = {}
        env_ = Site()
        env_.meshes = {}
        eyes = [(site(e[0], e[2])[0], e[1], site(e[0], e[2])[1]) for e in self.camera_eyes()]
        self.env_counts = env.dress(env_, self.venue, grade=self.GRADE, keep_out=[plaza], inner=plaza, exclude_ways=set(), block_max_height=self.TOWER_MIN_H, eyes=eyes)
        for name, m in env_.meshes.items():
            m.P = [(ours(x, z)[0], y, ours(x, z)[1]) for x, y, z in m.P]
            self.meshes[name] = m

    # -- build ----------------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl (held by test_b778_crowd_cutaway)
    CUTAWAY = (43.0, 7.0, 0.00)

    def build(self):
        self.ribbon_gaps = []
        self._lower()
        club = lambda s: [(s * fx, fz, s * bx, bz, a) for fx, fz, bx, bz, a in CLUB_E]  # noqa: E731
        for s, name in ((1.0, "clube"), (-1.0, "clubw")):
            rows = list(reversed(_mirror_z(club(s)[1:]))) + club(s)
            self._tier("club", rows if s < 0 else list(reversed(rows)), self.p["club"], 10.9, name=name)
        self._upper()
        self._suites()
        self._columns()
        self._south()
        self._north()
        self._boards()
        self._roof()
        self._truss()
        self._catwalk()
        self._panels()
        self._rails()
        self._ribs()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._roof_letters()
        self._ground()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        self._late_floor()                # last, so that every earlier shape and the light baked for it stay as they are
        self._late_ribbon()
        return self

    def _late_floor(self):
        """The concourse floor behind the 100 level and round the south end's terrace: no camera looks down between the decks to
        the lawn."""
        m = Mesh("late_sign_floor")
        self.meshes[m.name] = m
        parts, cur = [], []
        for lp, prof in zip(self.loop, self.lower_profiles):
            if prof[-1][1] > 9.0:
                cur.append((lp, prof[-1][0], prof[-1][1]))
            elif cur:
                parts.append(cur)
                cur = []
        for run in parts + ([cur] if cur else []):
            if len(run) > 1:
                m.grid("sf_soffit", [[self.at(lp, d + e, y - 0.12) for lp, d, y in run] for e in (-0.1, 24.0)],
                       [[(k / 2.0, v) for k in range(len(run))] for v in (0.0, 6.0)], facing=up)
        for x0, x1, y, z0, z1 in ((-45.0, 45.0, 9.9, 112.05, 126.0), (-50.0, -35.6, 0.3, 103.0, 126.0), (35.6, 50.0, 0.3, 103.0, 126.0)):
            m.quad("sf_soffit", (x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), (0, 0), ((x1 - x0) / 4, 0), ((x1 - x0) / 4, 4), (0, 4),
                   facing=up)

    def _late_ribbon(self):
        """The club level's LED line runs through to its ends (SOURCED: the Fiesta Bowl of December 2024, both sides; photos up to
        2021 still show 20 m of bare edge there, which the shapes above carry). Hung 10 cm before that edge, the picture going on
        where the neighbours leave it. A shape of its own behind all others: their baked light stays valid."""
        m = Mesh("late_sign_ribbon")
        self.meshes[m.name] = m
        for a, b, y0, y1, per in self.ribbon_gaps:
            m.grid("LIGHT_sf_ribbon", [[self.at(lp, -0.1, y) for lp in (a, b)] for y in (y0, y1)],
                   [[(-lp.s / per, v) for lp in (a, b)] for v in (1.0, 0.0)], facing=toward_field)

    def camera_eyes(self):
        return um.shot_eyes(state_farm_shots())


def build(venue=VENUE, params=None):
    return StateFarm(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = lv.KEEP_PREFIXES
KEEP_YARD = lv.KEEP_YARD
KEEP_MATERIALS_BY_CODE = lv.KEEP_MATERIALS_BY_CODE
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

_OPAQUE = ("sf_seat_front", "sf_seat_mid", "sf_seat_back", "sf_concrete", "sf_soffit", "sf_wall", "sf_wall_front", "LIGHT_sf_ribbon", "LIGHT_sf_glass",
           "LIGHT_sf_boxes", "LIGHT_sf_concourse", "LIGHT_sf_partners", "sf_names", "sf_dark", "sf_black", "sf_red", "sf_column", "sf_steel", "sf_ramp",
           "sf_redzone", "sf_beer", "sf_daywall", "sf_endwall", "sf_north_wall", "LIGHT_sf_north_left", "LIGHT_sf_north_right", "LIGHT_sf_south_left",
           "LIGHT_sf_south_right", "LIGHT_sf_board_sign", "sf_fabric_under", "sf_fabric_top", "sf_panel_top", "sf_panel_edge", "sf_rib", "sf_inner",
           "LIGHT_sf_lights", "sf_drum", "LIGHT_sf_facade_glass", "sf_plaza", "sf_asphalt")
_ALPHA = ("sf_truss", "sf_brunel", "sf_rail", "sf_logo")
MATERIALS = {**{k: (k, CLASS_OPAQUE) for k in _OPAQUE}, **{k: (k, CLASS_ALPHA) for k in _ALPHA}, **env.materials(VENUE)}

BASE = {
    "sf_seat_front": (220, 212, 200), "sf_seat_mid": (220, 212, 200), "sf_seat_back": (214, 206, 196),
    "crowd": (226, 218, 208), "sf_concrete": (200, 192, 180), "sf_soffit": (150, 144, 134), "sf_wall": (236, 228, 220), "sf_wall_front": (236, 228, 220),
    "LIGHT_sf_ribbon": (255, 255, 255), "LIGHT_sf_glass": (196, 190, 255), "LIGHT_sf_boxes": (200, 194, 255), "LIGHT_sf_concourse": (216, 208, 255),
    "LIGHT_sf_partners": (240, 236, 255), "sf_names": (226, 218, 208), "sf_dark": (190, 186, 180), "sf_black": (200, 196, 190),
    "sf_red": (220, 212, 200), "sf_column": (196, 188, 170), "sf_steel": (232, 226, 190), "sf_brunel": (240, 234, 196), "sf_ramp": (226, 218, 208),
    "sf_redzone": (232, 224, 214), "sf_beer": (244, 238, 232), "sf_daywall": (255, 238, 26), "sf_endwall": (170, 164, 140), "sf_north_wall": (255, 248, 236),
    "LIGHT_sf_north_left": (255, 255, 255), "LIGHT_sf_north_right": (255, 255, 255), "LIGHT_sf_south_left": (255, 255, 255),
    "LIGHT_sf_south_right": (255, 255, 255), "LIGHT_sf_board_sign": (255, 255, 255), "sf_rail": (210, 204, 196),
    "sf_fabric_under": (176, 170, 120), "sf_fabric_top": (222, 208, 110), "sf_panel_top": (240, 228, 120),
    "sf_panel_edge": (220, 206, 130), "sf_rib": (244, 230, 120), "sf_inner": (176, 170, 130), "sf_truss": (190, 184, 150),
    "LIGHT_sf_lights": (255, 255, 255), "sf_drum": (252, 236, 140), "LIGHT_sf_facade_glass": (228, 212, 255), "sf_logo": (255, 255, 255),
    "jumbo_tron": (255, 255, 255), "sf_plaza": (230, 210, 120), "sf_asphalt": (200, 192, 176),
}
#: the sun over Glendale (DESIGN): by day high in the south (bearing 180: x = -0.48, z = 0.87 in this frame), in the
#: afternoon low in the south-west (bearing 240: x = -0.99, z = 0.14)
SUN = {"d": (-0.30, 0.82, 0.49), "a": (-0.82, 0.52, 0.12), "n": None}
TINT = um.TINT
OUTSIDE = {"sf_fabric_top", "sf_panel_top", "sf_panel_edge", "sf_rib", "sf_drum", "LIGHT_sf_facade_glass", "sf_plaza", "sf_logo"}
#: the bowl under the open roof: the stands in the fabric's shade, one level (DESIGN)
INSIDE_LIGHT = um.INSIDE_LIGHT
WEATHER_TINT = {"d": (1.0, 1.0, 1.0), "r": (0.82, 0.84, 0.88), "s": (0.92, 0.94, 0.98)}


def light(mat, P, N, tod, weather, outside=False):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat.startswith("LIGHT_") and tod == "n":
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
        if mat == "sf_drum":                                       # polished metal: bright where it leans to the sky, dark under the bulge
            f = np.clip((0.70 if tod == "d" else 0.58) + 0.42 * nd + 0.34 * N[:, 1], 0.42, 1.12)
    if mat == "sf_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    wt = WEATHER_TINT.get(weather, (1.0, 1.0, 1.0)) if not mat.startswith("LIGHT_") else (1.0, 1.0, 1.0)
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k] * wt[k], 0, 255)
    out[:, 3] = 255
    if mat in ("sf_fabric_top", "sf_panel_top", "sf_panel_edge", "sf_rib", "sf_drum") and tod == "n":
        out[:, 0] = 86; out[:, 1] = 88; out[:, 2] = 96
    return out


def _textures(venue, tod, weather):
    out = {key: um._rgba(ART_DIR / f"{key}.png") for key in dict.fromkeys(k for k, _c in MATERIALS.values())
           if not key.startswith("env_")}
    out.update(env.textures(venue, tod, weather))
    return out


flare_points = lv.flare_points
#: the clocks on each board's lower strip under its side panels (SOURCED: the game clock on the left, the play clock on the right),
#: the scores on the strip's middle: figure half width and height, metres
CLOCK_SLOTS = {"digit_clock_1": -1.05, "digit_clock_2": -0.42, "digit_colen": 0.0, "digit_clock_3": 0.42, "digit_clock_4": 1.05}
CLOCK_HW, CLOCK_HH = 0.28, 0.43


def adjust_digits(shape, sc, model):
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
            b = model.board_frames[n % 2]
            r = b["right"]
            c = np.array([0.0, b["strip_y"], b["z"]]) + b["face"] * 0.10
            side = b["width"] / 2 + b["wing"] / 2
            if mname.startswith("digit_playclock"):
                c = c + r * (side + (-0.33 if mname.endswith("_L") else 0.33))
            elif mname in CLOCK_SLOTS:
                c = c + r * (CLOCK_SLOTS[mname] - side)
            else:
                c = c + r * ((sm.DIGIT_SLOTS.get(mname, 2) - 2) * 0.75)
            sm._place_quad(P, UV, quad, c, r, up_, CLOCK_HW, CLOCK_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


dry_of = ag.dry_of
league_banner = ag.league_banner


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The State Farm stadium scene for one bundle, built on the retail scene's records the engine reads (the U.S. Bank
    model's assembly with this model's materials)."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "sf_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "sf_digits", tmpl_shape)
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
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its cityscape collapsed (the surroundings live in the stadium scene),
    its stadium scene replaced by the State Farm model and its intro cameras rewritten when ``cameras`` gives the shots.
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
    room = end - start - len(c_out) - len(cam_out) - 32
    room -= room % 16
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, sm._chunk_span(retail_bundle, st), stored=room)
    stretch_ = c_out + chunk + cam_out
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
                     markers=len(sc.markers), stretch=[start, end], cityscape=city_info,
                     retail_system=st.system_bytes, retail_video=st.video_bytes,
                     vertices=sum(s.vertex_count for s in sc.shapes))


# ------------------------------------------------------------------------------------------------ intro cameras

#: The components each retail s00 intro camera's channel carries (PROVED OFFLINE from the retail s00dd scene): camera 1
#: all five (only y is a single-segment curve: it rises; the others hold); camera 2 pitch, y and z (x and yaw play as 0:
#: it looks north along the axis; pitch and y move); camera 3 all five (all move); camera 4 all five and roll (all move);
#: camera 5 all five (all move).
CAMERA_COMPONENTS_PRESENT = ({"pitch", "x", "y", "yaw", "z"}, {"pitch", "y", "z"}, {"pitch", "x", "y", "yaw", "z"},
                            {"pitch", "roll", "x", "y", "yaw", "z"}, {"pitch", "x", "y", "yaw", "z"})

#: DESIGN, pass 1: the State Farm flyover, one shot per retail camera.
#: 1: outside at the west gate, rising along the silver drum;
#: 2 (on the axis, looking north): a crane over midfield rising to the open roof and the north board;
#: 3: from the east upper deck, panning across the bowl under the open roof to the Cardinals' side;
#: 4: an aerial from the south-west over the open roof and the parked panels, the desert and the mountains beyond;
#: 5: field level behind the south end zone, pushing north toward the north board.
_GATE = dict(eye=(-200.0, 19.0, 40.0), target=(-110.0, 32.0, 6.0), fov=46.0, rates=dict(y=4.0))
_CRANE = dict(eye=(0.0, 8.0, 0.0), target=(0.0, 30.0, -112.0), fov=46.0, rates=dict(y=2.5, pitch=0.8))
_PAN = dict(eye=(78.0, 46.0, -20.0), target=(-40.0, 30.0, 40.0), fov=44.0, rates=dict(yaw=-2.5))
_AERIAL = dict(eye=(-330.0, 230.0, 260.0), target=(0.0, 40.0, 0.0), fov=40.0, rates=dict(x=4.0, z=-3.0))
_SOUTH = dict(eye=(6.0, 2.5, 60.0), target=(0.0, 20.0, -112.0), fov=44.0, rates=dict(z=-3.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
SF_MOVES = [
    None,
    None,
    dict(at=6, yaw=4),
    dict(at=4, x=5, z=5, yaw=-4),
    dict(at=4, yaw=-4),
]
SF_SHOTS = mm.with_moves([_GATE, _CRANE, _PAN, _AERIAL, _SOUTH], SF_MOVES)


def state_farm_shots():
    out = []
    for s, present in zip(SF_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=state_farm_shots(), dry_bundle=dry)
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
    ml = sm._ml()
    out = {}
    with ml._outer_image()(str(source)) as archive:
        for name, pin in _venue_pins().items():
            e = _entry(archive, pin)
            data = archive.read(e.virtual_offset, e.size)
            sb.require(sha(data) == pin["retail_sha256"], f"{name}: the source bundle is not retail")
            out[name] = data
    return out


stretch = lv.stretch


def build_all(source, *, workers=None, progress=None, names=None):
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)]) for n in (names or VARIANTS)],
                                         workers=workers, progress=progress, label="State Farm Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field

#: The field (Tifway 419 hybrid Bermuda on the roll-out tray; Wikipedia): the retail s00 field is a grass venue with its
#: own north and south end-zone textures and no midfield submesh (like s15). The Cardinals' 2026 end zones from the
#: league project's art (the u4 ARI venue folder) go onto the retail textures over the grass's own colour (with the rain
#: and snow looks in those bundles), the turf and the apron take the Modern playing surfaces palette for s00 through that
#: option's own painter, and the midfield head is a new quad in the field scene (the U.S. Bank model's method).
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


def _weather_look(rgba, weather):
    """Rain darkens and cools the grass; snow lays a thin white cover (DESIGN; the retail snow fields whiten the same
    way)."""
    a = rgba.astype(np.float32)
    if weather == "r":
        a[..., :3] = a[..., :3] * np.array([0.84, 0.88, 0.94])
    elif weather == "s":
        a[..., :3] = a[..., :3] * 0.55 + np.array([214.0, 220.0, 226.0]) * 0.45
    return np.clip(a, 0, 255).astype(np.uint8)


def paint_field(decoded, rec, system, weather, *, team=None, cap=256, half=False):
    """The State Farm field for one bundle (decoded, the retail layout kept): the Cardinals' end zones over the retail
    grass's own colour, in the bundle's weather look. The grass and the apron are tf's (surface_span)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass, _pal = ml.read_p8(out, system, rows[GRASS_MATERIAL])
    clean = np.array(np.median(grass.reshape(-1, 4), axis=0), np.float32)

    def over_grass(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    team = {k: v for k, v in dict(team or {}).items() if k in ENDZONE_TEXTURES + ("numbers",)}
    if team and not any(k.startswith("endzone_S_") for k in team):
        team.update({k.replace("_N_", "_S_"): v for k, v in list(team.items()) if k.startswith("endzone_N_")})
    detail = sm._half_detail if half else (lambda a: a)
    for mat, art in team.items():
        row = rows.get(mat)
        if row is None:
            continue
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, a if mat == "numbers" else detail(_weather_look(over_grass(a), weather)),
                    maximum=cap)
    return bytes(out)


def surface_span(span, bundle, name, colour_settings=None):
    """(field span, tf's receipt): the grass and the apron on tf's palette for s00 (the Bermuda look, the bundle's own
    light class: s00 is open air), through tf's own painter and fit, after the end-zone art."""
    from . import nfl2k5_modern_surfaces as ms
    look = ms.venue_look(VENUE)
    cls = ms.light_class(name, False)
    rig = ms.rig_name(cls, name[3])
    return ms.field_span(span, look=look, cls=cls, rig=rig, colour_settings=colour_settings, tint=ms.field_tint(bundle),
                         target=ms.venue_target(VENUE, look, cls))


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle (Allegiant's ladder and colour path, tf's surface,
    then the midfield quad)."""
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
            mid = None
            if team and "center_logo" in team:
                after, mid = um.midfield_span(after, name, team["center_logo"])
                sb.require(len(after) == len(span), f"{name}: the field escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               team_art=sorted(team or {}), midfield=mid,
                               surface={k: surf.get(k) for k in ("look", "light", "rig", "layout", "target", "map_mean",
                                                                  "outside_mean", "palette_cap", "refit")},
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{rung}: {exc}")
    raise sb.ScneBuildError(f"{name}: the State Farm field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_state_farm_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_state_farm_receipt/v1"
BUILD_CAPTION = "State Farm Stadium for the Cardinals (experimental)"
HELP_TEXT = (
    "The Arizona Cardinals' State Farm Stadium, built as a new model for Cardinals home games in every time of day and "
    "weather: the red bowl measured from photographs, under the fabric roof drawn open (the dome with its radial ribs, the two retractable panels "
    "parked over the ends on their tracks, the Brunel trusses), the two end video boards with the live feed, the silver "
    "barrel-cactus drum with its slots and the wordmark, the lots, the desert and the White Tank Mountains, and a new "
    "pregame flyover with exterior passes. The field is the 2026 natural grass on the Modern surfaces palette with the "
    "2026 venue art's Cardinals end zones and midfield when that option is on. The row reads State Farm Stadium, "
    "Glendale, AZ; the roof is open, so rain and snow fall onto the grass as the retail row lets them. The 2026 venue "
    "art leaves the Cardinals' packages to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "State Farm Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported State Farm Stadium pins schema")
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
    """retail / applied / foreign for the State Farm stretch of one of the nine bundles."""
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
    return Path(str(source) + ".state_farm.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported State Farm Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s00 row."""
    from . import nfl2k5_state_farm_venue as uv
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
    sb.require(state == ("applied" if enabled else "retail"), f"State Farm Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_state_farm")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already State Farm)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Cardinals stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=state_farm_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_state_farm")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s00 to it; before Modern surfaces, the last
    stadium writer, which keeps this field's paint): the State Farm field, the collapsed cityscape, the stadium and the
    cameras of the nine bundles, and the s00 row. The retail bundles come from ``retail_source``; the image's own bundles
    keep every other chunk. With Modern colour on, the field is composed before the colour grade and the colour receipt
    is updated so Modern colour still recognizes its bytes; the grass and apron then take the Modern surfaces palette
    for s00 through that option's own painter. ``art_root`` is the 2026 venue art folder: its Cardinals end zones and
    midfield go onto the new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_state_farm_venue as uv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries State Farm Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"State Farm Stadium needs retail Cardinals packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="State Farm Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the State Farm bundle changed size")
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
        new_colour["state_farm"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after State Farm Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"State Farm Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("State Farm Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_state_farm_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the State Farm stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st3-state-farm.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST3_STATE_FARM_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
