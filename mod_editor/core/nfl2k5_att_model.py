"""AT&T Stadium model (experimental): the Dallas Cowboys' AT&T Stadium (Arlington, opened 2009; HKS) built from scratch as
the stadium scene of venue record s07 (retail Texas Stadium), all nine bundles (day, afternoon, night; dry, rain, snow).

Job st2 (2026-09-25), on u5's builder, u6's SoFi methods and st's Highmark Stadium model. References (the Wikipedia
article, OpenStreetMap, the Commons photos and the Cowboys' 2026 galleries) are cited in the st2 report. The scene:

* the bowl in its sideline and end stacks: along the sidelines the lower bowl, the club level under its ribbon, the suite
  levels behind glass, the 300 level and the tall upper deck; at the ends the lower end-zone seats and the six stepped
  Party Pass decks in front of the glass end walls (Wikipedia); charcoal seats and u6's crowd billboards;
* the dome on the leaning glass facade (the OSM outline pushed out by the facade's tilt), dark steel from below, its
  operable panels closed between the arches as the bright translucent corridor the photos show; the two box arches
  along the field over it, from their feet outside the end walls, hanging below the panels inside;
* the centre-hung board over midfield: two sideline screens (about 160 x 72 ft) and two end screens (about 51 x 29 ft) on
  the ``jumbo_tron`` material the game draws its live feed into (a crop of the feed at each screen's own aspect), a black
  housing with the LED ring under it and four cables to the roof; the game's score and clock digits under the end screens;
* the glass curtain wall on the OpenStreetMap outline (way 47086748), the glass end walls, the plaza, the parking lots,
  roads and neighbouring buildings from OpenStreetMap;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes, the markers and the materials the executable looks up by name
  (``crowd``, ``jumbo_tron``, ``digit_*``). The retail light rays through Texas Stadium's roof hole are dropped.

The record stays indoor (retail s07's word): the roof is modelled closed, so rain and snow bundles show a dry bowl.
Geometry is in metres here (x across; y up from the field; z along, +z the east end zone toward azimuth 68.75 degrees)
and centimetres in the game. EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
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
from .nfl2k5_highmark_model import compact
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_att_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_att_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s07"
VENUES = (VENUE,)
#: the field sits below the plaza (DESIGN, the photos: the lower bowl's back concourse opens toward the plazas)
GRADE = 16.5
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
    return dict(W=math.pow(max(nx, 0.0), 2), E=math.pow(max(-nx, 0.0), 2), N=math.pow(max(nz, 0.0), 2),
                S=math.pow(max(-nz, 0.0), 2))


def plan_loop4(xw, xe, zn, zs, R, step=7.0, corner_steps=9):
    """The field-wall line: a rounded rectangle with its four straights at x = +xw (west), x = -xe (east), z = +zn (north)
    and z = -zs (south), corner radius R, counter-clockwise from above (+y), starting on the west straight level with
    the field centre. Each point carries its outward normal, its arc length and the four side weights."""
    segs = []

    def line(p0, p1, n):
        k = max(1, int(round(math.dist(p0, p1) / step)))
        for i in range(k):
            t = i / k
            segs.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, n[0], n[1]))

    def arc(cx, cz, a0, a1):
        for i in range(corner_steps):
            a = a0 + (a1 - a0) * i / corner_steps
            segs.append((cx + R * math.cos(a), cz + R * math.sin(a), math.cos(a), math.sin(a)))

    line((xw, 0.0), (xw, zn - R), (1, 0))
    arc(xw - R, zn - R, 0.0, math.pi / 2)
    line((xw - R, zn), (-xe + R, zn), (0, 1))
    arc(-xe + R, zn - R, math.pi / 2, math.pi)
    line((-xe, zn - R), (-xe, -zs + R), (-1, 0))
    arc(-xe + R, -zs + R, math.pi, 1.5 * math.pi)
    line((-xe + R, -zs), (xw - R, -zs), (0, -1))
    arc(xw - R, -zs + R, 1.5 * math.pi, 2 * math.pi)
    line((xw, -zs + R), (xw, 0.0), (1, 0))
    pts, s, prev = [], 0.0, None

    def w(v):
        v = abs(v)
        return 1.0 if v > 0.999 else math.pow(float(np.clip((v - 0.55) / 0.4, 0, 1)), 2)

    for x, z, nx, nz in segs + [segs[0]]:
        if prev is not None:
            s += math.dist(prev, (x, z))
        prev = (x, z)
        lp = LoopPoint(x, z, nx, nz, s, w(nx), w(nz))
        lp.w = side_weights(nx, nz)
        pts.append(lp)
    return pts


# ------------------------------------------------------------------------------------------------ parameters

#: b81 (2026-12-22): the bowl, the ends, the roof, the arches and the board measured in two solved photos (Commons "AT&T
#: Stadium Inside (Dec 2025)" and a 2026 game video frame from the end stand), metres over the field: the field lies
#: 16.5 m below the plaza. ``d`` is the distance behind the field wall (x = 39.5 on the sides, z = 69.5 at the ends).
#: The plan: the OpenStreetMap outline (way 47086748, 242 x 319 m; its flat ends are the glass end walls). The field wall
#: is clear of the retail sideline props (they reach x 37.8 m and z 68.2 m).
PARAMS = dict(
    loop=dict(xw=39.5, xe=39.5, zn=69.5, zs=69.5, R=22.0, step=7.0, corner_steps=9),
    wall=dict(height=1.3),
    #: the two tiers that run round the whole field: the lower bowl over the field-level suites, and the 200 level
    sides={k: dict(low_d0=3.4, low_rows=19, low_tread=0.875, low_rise0=0.21, low_rise1=0.29, rib_d=25.5,
                   t2_rows=9, t2_tread=0.86, t2_rise=0.43) for k in "WE"}
    | {k: dict(low_d0=8.0, low_rows=11, low_tread=0.875, low_rise0=0.38, low_rise1=0.46, rib_d=18.6,
               t2_rows=27, t2_tread=0.86, t2_rise=0.43) for k in "NS"},
    suites=dict(band_d=2.0, band_y0=2.2, band_y1=3.0, back_d=4.6),
    #: over the 200 level the sides carry the club, the suites and the upper deck; the ends are open to the glass
    open_end=0.934,
    side=dict(club_d=36.5, club_y=17.0, mezz_rows=10, mezz_tread=0.86, mezz_rise=0.75, up_d=46.0, up_y=38.4, up_rows=30,
              up_tread=0.87, up_rise=0.585, window_y=63.5),
    end=dict(red_d=42.5, red_y=(22.4, 23.7), red_back=54.0, top_d=48.5, top_y=(35.9, 37.3), top_back=60.0),
    tier=dict(tread=0.86, fascia_h=1.2, gap=0.4),
    rim=dict(back_wall=3.0, walk=6.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=5),
    sections=dict(straight_m=12.0, corner=4),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the roof: its opening between the arches is 410 x 256 ft (closed here: the record stays indoor), the skin falls
    #: from the arches to the eave on the facade ring
    #: the roof's edge, solved from the June 2020 photo from the park (Commons): 68 m over the field at the middle of the
    #: sides, falling in one sweep to a point of 54 m beside each end wall and arching up to 64 m over the glass
    roof=dict(eave=68.0, corner=53.7, corner_x=52.0, end_z=160.0, end=63.8, depth=3.0, crown=5.0, block=7.5, setback=9.0, open_x=37.5, open_z=62.5, stations=22),
    #: the two box arches along the field: 292 ft over the field at the crown (Wikipedia), 1,225 ft long, about 35 ft deep
    arches=dict(x=41.0, feet_z=195.0, peak=90.0, foot_y=12.0, power=3.3, depth=10.7, width=7.0, samples=30),
    #: the centre-hung board: two sideline screens 160 x 72 ft on a black housing and an end cube with its own 51 x 29 ft
    #: screen at each end, the housing's bottom about 90 ft over the field
    board=dict(side_w=48.8, side_h=21.9, end_w=15.5, end_h=8.8, depth=11.0, bottom=27.4, cube=4.6, cable=0.3),
    lights=dict(step=11.0, z_max=84.0, w=5.0, h=1.4),
    facade=dict(lean=14.0, height=33.5, base=4.0, mullion_every=3.0, end_wall_w=100.0, beam=55.0),
)


def _side_blend(lp, key, p):
    return sum(lp.w[s] * p["sides"][s][key] for s in "WENS")


# ------------------------------------------------------------------------------------------------ the model

class ATT(sm.SoFi):
    SECTORS = 12
    CROSS_ROW = 8

    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            if k == "sides":
                for s, vv in v.items():
                    p["sides"][s].update(vv)
            else:
                p[k].update(v)
        self.p, self.venue = p, venue
        q = p["loop"]
        self.loop = plan_loop4(q["xw"], q["xe"], q["zn"], q["zs"], q["R"], q["step"], q["corner_steps"])
        self.aisles = self._aisle_positions()
        self.meshes = {}
        self.markers = {}

    # -- the section: the two tiers round the field, then the side stack or the open end ----------------------------
    def section(self, lp):
        p = self.p
        g = lambda key: _side_blend(lp, key, p)  # noqa: E731
        q, u = p["suites"], p["side"]
        out = {}
        d, y = g("low_d0"), q["band_y1"] + 0.1
        rows = int(round(g("low_rows")))
        lower = [(d, y)]
        for i in range(rows):
            d += g("low_tread")
            y += g("low_rise0") + (g("low_rise1") - g("low_rise0")) * i / max(1, rows - 1)
            lower.append((d, y))
        out["lower"] = lower
        rib = max(g("rib_d"), d + 1.0)
        out["low_wall"] = (d + 0.15, y, 8.8)                       # the pale concrete wall behind the last row
        out["low_floor"] = (d + 0.15, rib + 0.9, 8.8)
        out["low_back"] = (rib + 0.9, 8.8, 9.5)
        out["ribbon"] = (rib, 9.5, 10.7)
        d, y = rib + 0.4, 11.1
        t2 = [(d, y)]
        # its last row stays at one height under the side stacks and climbs behind the ends only, clear of the club's front
        n2 = int(round(g("t2_rows")))
        t = min(1.0, max(0.0, (abs(lp.nz) - p["open_end"]) / (0.995 - p["open_end"])))
        rise2 = (3.9 + 2.0 * t * t * (3 - 2 * t)) / n2
        for _i in range(n2):
            d += g("t2_tread")
            y += rise2
            t2.append((d, y))
        out["t2"] = t2
        out["club_wall"] = (d + 0.2, y, y + 0.9)
        #: the club's front: over the last row of the 200 level on the sides, its height the same all round
        cd = max(u["club_d"], d + 1.0)
        out["club_back"] = (cd + 1.2, y + 0.9, u["club_y"] - 0.9)
        out["club"] = (cd, u["club_y"] - 0.9, u["club_y"] + 0.25)
        d, y = cd + 0.4, u["club_y"] + 0.3
        mezz = [(d, y)]
        for _i in range(u["mezz_rows"]):
            d += u["mezz_tread"]
            y += u["mezz_rise"]
            mezz.append((d, y))
        out["mezz"] = mezz
        b = d - 45.9                                                # how far the corners push the stack back
        # (material, depth, bottom, top) of the stack over the mezzanine: walls, suites behind glass, the two LED lines
        # with the ring of honour between them
        out["stack"] = [("att_concrete", 46.1 + b, y, 26.3), ("LIGHT_att_suite", 49.4 + b, 26.3, 27.7), ("LIGHT_att_ribbon", 47.5 + b, 27.7, 29.2),
                        ("LIGHT_att_suite", 50.5 + b, 29.2, 31.3), ("att_honor", 47.5 + b, 31.3, 32.5), ("LIGHT_att_suite", 50.5 + b, 32.5, 35.1),
                        ("LIGHT_att_ribbon", 46.0 + b, 35.1, 36.6), ("LIGHT_att_suite", 48.6 + b, 36.6, 38.0), ("att_dark", 46.0 + b, 38.0, 38.6)]
        d, y = 46.4 + b, 38.6
        room = self.facade_depth(lp) - 6.0 - d
        rowsu = max(0, min(u["up_rows"], int(room / u["up_tread"])))
        upd = [(d, y)]
        for _i in range(rowsu):
            d += u["up_tread"]
            y += u["up_rise"]
            upd.append((d, y))
        out["upper"] = upd
        x, _y, z = self.at(lp, d + 0.4, y)
        wy = max(y + 0.5, min(u["window_y"], self.roof_height(x, z) - 0.3))      # never through the roof beside the open ends
        out["window"] = (d + 0.4, y, wy)
        out["rim"] = (d + 0.4, y, wy, self.facade_depth(lp) - 1.0)
        return out

    def facade_depth(self, lp):
        """Distance from a wall-line point along its outward normal to the facade outline (OSM)."""
        cache = self.__dict__.setdefault("_facade_depth", {})
        key = (round(lp.x, 4), round(lp.z, 4), round(lp.nx, 4), round(lp.nz, 4))
        if key not in cache:
            ring = np.array(footprint()["facade"], float)
            p_ = np.array([lp.x, lp.z]); d_ = np.array([lp.nx, lp.nz])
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
            cache[key] = best
        return cache[key]

    # -- build --------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (chosen by the sd2 search, 0.5 m
    #: over the lowest clear point; held by test_b778_crowd_cutaway). It stood on an upper-deck row: the fans stood in
    #: the seats (seen 2026-10-21 at Lucas Oil Stadium).
    CUTAWAY = (43.0, 8.0, 0.00)

    def _fewer_points(self, span=36.0, tol=0.05, tol_uv=0.02):
        """Points nobody sees: a column of a strip that lies on the straight line between its neighbours (place within
        5 cm, picture and facing alike), and the second copy of a point two seat bands share. The scene stays under
        30,000 points with the roof steel, the suites and the rails drawn."""
        def between(m, i, j, h):
            a, b, p = (np.array(m.P[k]) for k in (i, j, h))
            d = b - a
            q = float((d * d).sum())
            if q > span * span or q < 1e-6:
                return False
            t = float(((p - a) * d).sum()) / q
            uv = [np.array(m.UV[k]) for k in (i, j, h)]
            return (0.0 <= t <= 1.0 and abs(a + t * d - p).max() <= tol
                    and abs(uv[0] + t * (uv[1] - uv[0]) - uv[2]).max() <= tol_uv
                    and abs(np.array(m.N[h]) - np.array(m.N[i])).max() <= 0.02)

        for m in self.meshes.values():
            seats = {}
            for mat, strips in m.groups.items():
                if mat == "crowd" or mat.startswith("env_"):
                    continue
                seat = mat.startswith("att_seat_")
                seen = seats if seat else {}
                for k, st in enumerate(strips):
                    if len(st) >= 6 and len(st) % 2 == 0:
                        cols = list(zip(st[::2], st[1::2]))
                        keep, i = [cols[0]], 0
                        while i < len(cols) - 1:
                            j = i + 1
                            while j + 1 < len(cols) and all(between(m, cols[i][c], cols[j + 1][c], cols[h][c])
                                                            for c in (0, 1) for h in range(i + 1, j + 1)):
                                j += 1
                            keep.append(cols[j])
                            i = j
                        st = [v for col in keep for v in col]
                    strips[k] = [seen.setdefault(tuple(round(v, 6) for v in (*m.P[i], *m.UV[i], *(() if seat else m.N[i]))), i)
                                 for i in st]
            mm.compact_mesh(m)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        self._concourse = []
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"att_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "att"
        ends = [sec for lp, sec in zip(loop, secs) if abs(lp.nz) > 0.999 and abs(lp.x) < 10.0]
        self.end_floor = max(sec["club_wall"][2] for sec in ends)
        self._suite_stairs()
        self._roof()
        self._arches()
        self._lights()
        self._end_frames()
        self._board()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        self._fewer_points()
        self._late_cover()                # last, so that every earlier shape and the light baked for it stay as they are
        return self

    #: the glass wall's top at the four corners (x, z), from the end wall round to the long side: it stands up to 6 m outside
    #: the straight edge of the roof's lower disc, and the wedge between them was open
    CORNER_LEDGES = (((52.57, 157.30), (54.20, 163.53), (57.29, 165.76), (62.68, 161.70), (68.06, 157.63), (73.11, 153.16)),
                     ((-53.33, 156.74), (-55.16, 162.92), (-58.41, 165.19), (-63.89, 161.26), (-69.13, 157.00), (-74.13, 152.49)),
                     ((53.41, -155.75), (55.74, -163.96), (59.25, -165.35), (64.72, -161.40), (70.01, -157.21), (75.17, -152.87)),
                     ((-51.58, -156.77), (-53.30, -162.98), (-56.13, -166.14), (-61.56, -162.14), (-66.92, -158.05), (-71.98, -153.59)))

    def _late_cover(self):
        """The ledge over the corners, 2 cm under the disc and on under its edge: the opening shots looked down through the
        wedge past the end glass to the sky."""
        m = Mesh("late_sign_cover")
        self.meshes[m.name] = m
        y = GRADE + self.p["facade"]["height"] - 0.02
        for edge in self.CORNER_LEDGES:
            back = []
            for k, (x, z) in enumerate(edge):
                ax, az = abs(x), abs(z)
                ax, az = (ax + 0.6, az) if k == 0 else (ax, 159.2) if ax < 63.0 else (ax - 1.6, az - 1.9)
                back.append((math.copysign(ax, x), math.copysign(az, z)))
            rows = [[(x, y, z) for x, z in row] for row in (edge, back)]
            m.grid("att_roof_top", rows, [[(z / 14.0, x / 14.0) for x, _y, z in row] for row in rows], facing=up)

    def mesh(self, name):
        if name.startswith("att_bowl_"):
            name = getattr(self, "prefix", "att_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    # -- the seats: charcoal with silver edges --------------------------------------------
    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0, deck=None):
        """u6's seating surface every ``seats.rows_per_grid`` rows (u one repeat per section, the steps under every aisle),
        in three bands by depth in the tier (the photos: charcoal and silver seats). Where ``deck`` is over 0.5 the rows
        are the Party Pass decks' floors."""
        rows = self.p["seats"]["rows_per_grid"]
        if profiles[0][0][1] > 30.0:
            rows = 10  # upper tier is straight in section
        R = max(len(pr) for pr in profiles) - 1
        if R < 1:
            return
        ks = list(range(0, R + 1, rows if not deck else 1))
        if ks[-1] != R:
            ks.append(R)
        # On straight runs omit columns only where both profile and aisle UV
        # interpolate exactly. Crowd and rails keep every original station.
        keep = set(self._corners(loop, profiles))
        us = [self.aisle_u(lp.s) for lp in loop]
        keep.update(j for j in range(1, len(loop) - 1)
                    if abs(us[j-1] + us[j+1] - 2. * us[j]) > 1e-6)
        loop, profiles = zip(*[(loop[j], profiles[j]) for j in sorted(keep)])
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), vstart + min(k, len(pr) - 1) / self.p["seats"]["rows_per_v"])
                for lp, pr in zip(loop, profiles)] for k in ks]
        if deck:
            m.grid("att_deck", pts, uvs, facing=up_toward_field)
            return
        a = min(range(len(ks)), key=lambda i: abs(ks[i] - 0.35 * R))
        b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - 0.68 * R)))
        for mat, i0, i1 in (("att_seat_front", 0, a), ("att_seat_mid", a, b), ("att_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    # -- the bowl -----------------------------------------------------------------------------------------------
    #: b778 sd2: the Party Pass decks' glass rails stand this far in front of each deck's edge (see ``_bowl``)
    RAIL_AHEAD = 0.1

    @staticmethod
    def _corners(loop, spans):
        """Skip redundant columns along a straight, constant-profile slab. Keep all deck and crowd stations."""
        return [i for i, lp in enumerate(loop) if i == 0 or i == len(loop) - 1
                or not (spans[i - 1] == spans[i] == spans[i + 1]
                        and abs(loop[i - 1].nx - loop[i + 1].nx) + abs(loop[i - 1].nz - loop[i + 1].nz) < 1e-8)]

    def _own_run(self, depth, u_per_m):
        """The picture's place at each point of the loop along a strip that stands ``depth(section)`` outside the wall
        line, by the strip's own length and a whole number of sheets round the house. By the wall's length the bends
        stretch a strip far outside it (the upper ribbons ran 77 m a sheet there against 24 m on the sides)."""
        path = [(lp.s, self.at(lp, depth(sec), 0.0)) for lp, sec in zip(self.loop, self.secs)]
        run, length = {path[0][0]: 0.0}, 0.0
        for (_, p), (s, q) in zip(path, path[1:]):
            length += math.hypot(q[0] - p[0], q[2] - p[2])
            run[s] = length
        scale = round(length * u_per_m) / length
        return {s: x * scale for s, x in run.items()}

    #: the ring of honour: the pieces of the two sides (loop stations) that share one row of the sheet, in reading order; a
    #: piece holds whole names, so no name crosses from one row into the next (tools/nfl2k5_att_model_art.py: honor)
    HONOR = (((25, 31),), ((23, 25), (31, 37)), ((43, 49),), ((37, 43), (49, 51)),
             ((62, 68),), ((60, 62), (68, 74)), ((6, 12),), ((0, 6), (12, 14)))

    def _honor_place(self, loop):
        """({s: u}, v0, v1) of one piece of the ring of honour: its part of its row, along the band's own length."""
        names = [st[0] for st in self.secs[0]["stack"]].index("att_honor")
        path = [self.at(lp, sec["stack"][names][1], 0.0) for lp, sec in zip(self.loop, self.secs)]
        length = [0.0]
        for p, q in zip(path, path[1:]):
            length.append(length[-1] + math.hypot(q[0] - p[0], q[2] - p[2]))
        a, b = (next(i for i, lp in enumerate(self.loop) if lp.s == end.s) for end in (loop[0], loop[-1]))
        row, before, total = next((k, sum(length[j] - length[i] for i, j in pieces[:pieces.index((a, b))]),
                                   sum(length[j] - length[i] for i, j in pieces))
                                  for k, pieces in enumerate(self.HONOR) if (a, b) in pieces)
        return ({self.loop[i].s: (before + length[i] - length[a]) / total for i in range(a, b + 1)},
                row / len(self.HONOR), (row + 1) / len(self.HONOR))

    def _strip(self, m, material, loop, bands, v0=0.0, v1=1.0, u_per_m=1 / 8.0, facing=None, own=None):
        """A wall round part of the loop: (depth, bottom, top) per point. ``own`` (the depth from a section) lays the
        picture along the strip's own length; a dictionary gives the picture's place by the station's ``s`` itself."""
        keep = self._corners(loop, bands)
        loop, bands = [loop[i] for i in keep], [bands[i] for i in keep]
        run = own if isinstance(own, dict) else self._own_run(own, u_per_m) if own else None
        L = [run[lp.s] if own else lp.s * u_per_m for lp in loop]
        m.grid(material, [[self.at(lp, d, y0) for lp, (d, y0, _y1) in zip(loop, bands)], [self.at(lp, d, y1) for lp, (d, _y0, y1) in zip(loop, bands)]],
               [[(x, v1) for x in L], [(x, v0) for x in L]], facing=facing or toward_field)

    def _floor(self, m, material, loop, spans, facing):
        """A level strip round part of the loop: (depth from, depth to, height) per point."""
        keep = self._corners(loop, spans)
        loop, spans = [loop[i] for i in keep], [spans[i] for i in keep]
        L = [lp.s / 8.0 for lp in loop]
        m.grid(material, [[self.at(lp, a, y) for lp, (a, _b, y) in zip(loop, spans)], [self.at(lp, b, y) for lp, (_a, b, y) in zip(loop, spans)]],
               [[(x, 0.0) for x in L], [(x, 0.4) for x in L]], facing=facing)

    def _runs(self, loop):
        """[(is the open end, indices)]: the loop cut where the side stacks stop beside the glass end walls; the point on
        the cut belongs to both."""
        out, cut = [], self.p["open_end"]
        for i in range(len(loop) - 1):
            end = abs(loop[i].nz) >= cut and abs(loop[i + 1].nz) >= cut
            if out and out[-1][0] == end:
                out[-1][1].append(i + 1)
            else:
                out.append((end, [i, i + 1]))
        return out

    def _bowl(self, loop, secs):
        p = self.p
        q = p["suites"]
        wall = p["wall"]["height"]
        m = self.mesh("att_bowl_a")
        col = lambda key: [sec[key] for sec in secs]  # noqa: E731
        # the field wall, the field-level suites in its shade, the star band over them and their roof
        self._strip(m, "att_wall", loop, [(0.0, 0.0, wall)] * len(loop), u_per_m=1 / (8 * wall))
        self._floor(m, "att_concrete", loop, [(0.0, q["back_d"], wall)] * len(loop), up)
        self._strip(m, "LIGHT_att_suite", loop, [(q["back_d"], wall, q["band_y0"])] * len(loop))
        self._floor(m, "att_dark", loop, [(q["band_d"], q["back_d"], q["band_y0"])] * len(loop), down)
        self._strip(m, "att_wall", loop, [(q["band_d"], q["band_y0"], q["band_y1"])] * len(loop), u_per_m=1 / (10 * (q["band_y1"] - q["band_y0"])))
        self._floor(m, "att_canopy", loop, [(q["band_d"], sec["lower"][0][0], q["band_y1"]) for sec in secs], up)
        self._strip(m, "att_concrete", loop, [(sec["lower"][0][0], q["band_y1"], sec["lower"][0][1]) for sec in secs])
        self._strip(m, "att_rail", loop, [(0.07, wall, wall + 0.91)] * len(loop), u_per_m=0.18)
        self._strip(m, "att_rail", loop, [(sec["lower"][0][0] - 0.12, q["band_y1"], q["band_y1"] + 1.0) for sec in secs], u_per_m=0.18)
        self._rows_surface(m, "att_seat", loop, col("lower"), 2)
        self._crowd(m, loop, col("lower"))
        self._floor(m, "att_concrete", loop, [(d - 0.15, d, y0) for d, y0, _ in col("low_wall")], up)
        self._strip(m, "att_concrete", loop, col("low_wall"))
        self._landings(m, loop, secs, "low_wall")
        self._floor(m, "att_concrete", loop, col("low_floor"), up)
        self._strip(m, "LIGHT_att_suite", loop, col("low_back"), own=lambda sec: sec["low_back"][0])
        # the 200 level over its LED line
        m2 = self.mesh("att_bowl_b")
        self._floor(m2, "att_dark", loop, [(d, d + 0.9, y0) for d, y0, _y1 in col("ribbon")], down)
        self._strip(m2, "LIGHT_att_ribbon", loop, col("ribbon"), 0.0, 0.5, u_per_m=1 / 19.2, own=lambda sec: sec["ribbon"][0])
        self._floor(m2, "att_concrete", loop, [(d, d + 0.4, y1) for d, _y0, y1 in col("ribbon")], up)
        self._strip(m2, "att_concrete", loop, [(d + 0.4, y1, 11.1) for d, _y0, y1 in col("ribbon")])
        self._rows_surface(m2, "att_seat", loop, col("t2"), 2)
        self._crowd(m2, loop, col("t2"))
        self._floor(m2, "att_concrete", loop, [(d - 0.2, d, y0) for d, y0, _ in col("club_wall")], up)
        self._strip(m2, "att_concrete", loop, col("club_wall"))
        for is_end, idx in self._runs(loop):
            lps, ses = [loop[i] for i in idx], [secs[i] for i in idx]
            (self._end_part if is_end else self._side_part)(lps, ses)

    def _suite_stairs(self):
        """Stairs parallel to the end wall, from the field suite terrace onto its canopy."""
        m = self.mesh("att_bowl00")
        h0, h1 = self.p["wall"]["height"], self.p["suites"]["band_y1"]
        for sz in (-1., 1.):
            z = self.p["loop"]["zn" if sz > 0 else "zs"]
            for sx in (-1., 1.):
                def pt(x, y, d):
                    return (sx * x, y, sz * (z + d))

                edge = [(12.9, h0)]
                for j in range(10):
                    y = h0 + (h1 - h0) * (j + 1) / 10
                    edge.extend([(12.9 + j * 0.32, y), (12.9 + (j + 1) * 0.32, y)])
                edge.append((17.5, h1))
                # Stringers and treads share a stepped outline.
                m.grid("att_concrete", [[pt(x, y, d) for x, y in edge] for d in (0.45, 1.92)],
                       [[((x + y) / 3., v) for x, y in edge] for v in (0., 0.5)], facing=up)
                m.grid("att_concrete", [[pt(x, h1, d) for x in (16.1, 17.5)] for d in (1.92, 2.0)],
                       [[(0, 0), (1, 0)], [(0, 0.06), (1, 0.06)]], facing=up)
                for d, face in ((0.45, -sz), (1.92, sz)):
                    normal = (0., 0., face)
                    root = m.v(pt(17.5, h0, d), (1., 1.), normal)
                    ids = [m.v(pt(x, y, d), ((x - 12.9) / 4.6, (h1 - y) / 1.7), normal) for x, y in edge]
                    for a, b in zip(ids, ids[1:]):
                        m.strip("att_concrete", [root, a, b] if face * sx < 0 else [root, b, a])
                m.grid("att_concrete", [[pt(17.5, y, d) for d in (0.45, 1.92)] for y in (h0, h1)],
                       [[(0, 1), (1, 1)], [(0, 0), (1, 0)]], facing=lambda p_, f=sx: np.array([f, 0., 0.]))
                m.grid("att_rail", [[pt(x, y + dy, 0.45) for x, y in (edge[1], edge[-3], edge[-1])] for dy in (0., 0.95)],
                       [[(0, v), (0.75, v), (1., v)] for v in (1., 0.)], facing=toward_field)

    def _side_part(self, loop, secs):
        col = lambda key: [sec[key] for sec in secs]  # noqa: E731
        m = self.mesh("att_bowl_c")
        self._floor(m, "att_concrete", loop, [(a[0], b[0], a[2]) for a, b in zip(col("club_wall"), col("club_back"))], up)
        # The front of the club concourse stands above the last 200-level
        # row. Keep the recessed suite faces behind its pale parapet.
        self._strip(m, "att_concrete", loop, [(d, y, y + .58) for d, _, y in col("club_wall")])
        self._strip(m, "att_rail", loop, [(d, y + .58, y + 1.08) for d, _, y in col("club_wall")], u_per_m=.23)
        self._strip(m, "LIGHT_att_suite", loop, col("club_back"), own=lambda sec: sec["club_back"][0])
        self._floor(m, "att_dark", loop, [(a[0], b[0], a[1]) for a, b in zip(col("club"), col("club_back"))], down)
        self._strip(m, "LIGHT_att_suite", loop, col("club"), u_per_m=1 / 12.0, own=lambda sec: sec["club"][0])
        self._floor(m, "att_concrete", loop, [(d, d + 0.4, y1) for d, _, y1 in col("club")], up)
        self._strip(m, "att_concrete", loop, [(d + 0.4, y1, y1 + 0.05) for d, _, y1 in col("club")])
        # The glass club lobbies occupy the first radial bay at either end of a sideline.
        start = 0
        for i in range(len(loop)):
            if i + 1 < len(loop) and not (min(abs(loop[i].nz), abs(loop[i + 1].nz)) < 0.01
                                         and max(abs(loop[i].nz), abs(loop[i + 1].nz)) > 0.1):
                continue
            if i > start:
                run, profiles = loop[start:i + 1], col("mezz")[start:i + 1]
                self._rows_surface(m, "att_seat", run, profiles, 2)
                self._crowd(m, run, profiles)
            start = i + 1
            if start < len(loop):
                self._lobby(m, loop[i:i + 2], col("mezz")[i:i + 2])
        stacks = col("stack")
        self._floor(m, "att_concrete", loop, [(sec["mezz"][-1][0], sec["stack"][0][1], sec["mezz"][-1][1]) for sec in secs], up)
        for k in range(len(stacks[0])):
            mat = stacks[0][k][0]
            rows = [st[k][1:] for st in stacks]
            own = lambda sec, k=k: sec["stack"][k][1]  # noqa: E731
            if mat == "LIGHT_att_ribbon":
                self._strip(m, mat, loop, rows, 0.5, 1.0, u_per_m=1 / 24.0, own=own)
            elif mat == "att_honor":
                place, v0, v1 = self._honor_place(loop)
                self._strip(m, mat, loop, rows, v0, v1, own=place)
            elif mat == "LIGHT_att_suite":
                self._strip(m, mat, loop, rows, u_per_m=1 / 14.0, own=own)
                # Balcony nosing and seat backs between the columns, in front of the recessed glass.
                self._floor(m, "att_concrete", loop, [(st[k - 1][1], st[k][1], st[k][2]) for st in stacks], up)
                self._strip(m, "LIGHT_att_suite", loop, [(st[k - 1][1] + 0.35, st[k][2], st[k][2] + 0.54)
                                                       for st in stacks], 0.68, 1.0, u_per_m=1 / 8.0,
                            own=lambda sec, k=k: sec["stack"][k - 1][1] + 0.35)
            else:
                self._strip(m, mat, loop, rows)
            if k and rows[0][0] < stacks[0][k - 1][1]:             # it stands out over the wall under it: its underside
                self._floor(m, "att_dark", loop, [(st[k][1], st[k - 1][1], st[k][2]) for st in stacks], down)
        m4 = self.mesh("att_bowl_d")
        self._floor(m4, "att_dark", loop, [(sec["stack"][-1][1], sec["upper"][0][0], sec["upper"][0][1]) for sec in secs], up)
        # The two treads above row eight form the cross aisle. Its front
        # riser and parapet meet the lower bank and its floor meets the
        # upper bank. All seated rows retain their surveyed coordinates.
        split = self.CROSS_ROW
        upper = col("upper")
        for profiles in ([pr[:split + 1] for pr in upper], [pr[split + 2:] for pr in upper]):
            self._rows_surface(m4, "att_seat", loop, profiles, 2)
            self._crowd(m4, loop, profiles)
        self._cross_aisle(m4, loop, upper)
        # the windows over the last row, up to the roof
        # Continuous dark spandrel closes the stair wells and the tapering
        # last bands where the perimeter loses a row or two in the turns.
        sill = self.p["side"]["up_y"] + .2 + self.p["side"]["up_rows"] * self.p["side"]["up_rise"] + 1.38
        self._strip(m4, "att_dark", loop, [(d, y, sill) for d, y, _ in col("window")])
        self._strip(m4, "LIGHT_att_window", loop, [(d, sill, h) for d, _, h in col("window")], u_per_m=1 / 14.0,
                    own=lambda sec: sec["window"][0])
        top = []
        for lp, (d, _y0, y1) in zip(loop, col("window")):
            x, _y, z = self.at(lp, d, y1)
            top.append((d, y1, max(y1 + 0.5, self.roof_height(x, z))))
        self._strip(m4, "att_duct", loop, top, u_per_m=1 / 14.)
        self._floor(m4, "att_dark", loop, [(d - 0.4, d, y) for d, y, _ in col("window")], up)

        # the stack's end walls beside the open ends (the photos: plain pale walls)
        for i, j in ((0, 1), (len(loop) - 1, len(loop) - 2)):
            lp, sec = loop[i], secs[i]
            if abs(lp.nz) < self.p["open_end"] or abs(loop[j].nz) > abs(lp.nz):
                continue
            front = [(sec["club_back"][0], sec["club_wall"][2]), (sec["club_back"][0], sec["club"][1]), (sec["club"][0], sec["club"][1]), (sec["club"][0], sec["club"][2])]
            front += [sec["mezz"][0], sec["mezz"][-1]]
            for _mat, d, y0, y1 in sec["stack"]:
                front += [(d, y0), (d, y1)]
            d, y = sec["upper"][self.CROSS_ROW]
            front += [sec["upper"][0], (d, y), (d, sec["upper"][split + 2][1]), sec["upper"][split + 2], sec["upper"][-1],
                      (sec["window"][0], sec["window"][1]), (sec["window"][0], sec["window"][2])]
            back = self.facade_depth(lp) - 1.0
            side = 1.0 if self.at(lp, 0, 0)[0] > 0 else -1.0
            # The slab returns are horizontal. Consecutive returns at the
            # same elevation share one back vertex on the hidden edge.
            normal = (-side * abs(lp.nz), 0., math.copysign(abs(lp.nx), lp.nz))
            rear = {}
            strip = []
            for d, h in front:
                if h not in rear:
                    rear[h] = m4.v(self.at(lp, back, h), (back / 8., h / 8.), normal)
                front_id = m4.v(self.at(lp, d, h), (d / 8., h / 8.), normal)
                strip.extend((front_id, rear[h]) if side * lp.nz > 0 else (rear[h], front_id))
            m4.strip("att_concrete", strip)

    def _cross_aisle(self, m, loop, upper):
        """Break the gallery floor and its guard at the radial stairs.
        Each short flight fits between two solid cheeks under the landing."""
        k = self.CROSS_ROW
        rim = np.array([[self.at(lp, *pr[j]) for lp, pr in zip(loop, upper)] for j in (k, k + 2)])
        length = np.concatenate([[0.], np.cumsum(math.np_norm(np.diff(rim[0], axis=0), axis=1))])
        half = self.p["crowd"]["aisle"] / 2
        cuts = [length[i] + t * (length[i+1] - length[i]) for i, t in self._aisle_cuts(loop)]
        breaks = sorted({0., length[-1]} | {x for c in cuts for x in (c - half, c + half) if 0. < x < length[-1]})
        keep = self._corners(loop, [pr[k] for pr in upper])

        def point(x):
            i = min(len(loop) - 2, max(0, int(np.searchsorted(length, x)) - 1))
            t = (x - length[i]) / (length[i+1] - length[i])
            return rim[:, i] * (1. - t) + rim[:, i+1] * t

        for a, b in zip(breaks, breaks[1:]):
            c = next((v for v in cuts if abs((a+b)/2 - v) < half), None)
            xx = [a] + [length[i] for i in keep if a + 1e-6 < length[i] < b - 1e-6] + [b]
            front, back = np.array([point(x) for x in xx]).transpose(1, 0, 2)
            level = front.copy()
            level[:, 1] = back[:, 1]
            if c is None:
                cap = level + (0., .95, 0.)
                uv = [[(x / 5., v) for x in xx] for v in (1., 0.)]
                m.grid("att_concrete", [front, cap], uv, facing=toward_field)
                m.grid("att_rail", [cap, cap + (0., .35, 0.)], uv, facing=toward_field)
                m.grid("att_concrete", [level, back], uv, facing=up)
            else:
                m.grid("att_seat_front", [front, back],
                       [[((x - c) / 14., v) for x in xx] for v in (0., 2. / self.p["seats"]["rows_per_v"])],
                       facing=up_toward_field)
                for i, x in ((0, a), (-1, b)):
                    if abs(x - c) < half - 1e-6:
                        continue
                    normal = front[-1] - front[0]
                    normal *= (1. if i == 0 else -1.) / math.np_norm(normal)
                    ids = [m.v(p, uv, normal) for p, uv in zip((front[i], level[i], back[i]), ((0., 1.), (0., 0.), (1., 0.)))]
                    n = np.cross(level[i] - front[i], back[i] - front[i])
                    m.strip("att_concrete", ids if math.np_dot(normal, n) > 0. else ids[::-1])

    def _end_part(self, loop, secs):
        """The open end: two standing decks (the red LED line and the top one) in front of the glass wall."""
        q = self.p["end"]
        m = self.mesh("att_bowl_c")
        n = len(loop)
        fd = [self.facade_depth(lp) - 1.5 for lp in loop]
        first = len(m.groups.get("att_concrete", ()))
        self._floor(m, "att_concrete", loop, [(sec["club_wall"][0], d, sec["club_wall"][2]) for sec, d in zip(secs, fd)], up)
        # Save the actual triangulation of the sloping concourse for the
        # column bases. The left and right recesses differ in plan.
        for strip in m.groups["att_concrete"][first:]:
            for i in range(len(strip) - 2):
                self._concourse.append([m.P[j] for j in strip[i:i+3]])
        for key, mat, v0, v1, u in (("red", "LIGHT_att_red", 0.0, 1.0, 1 / 20.8), ("top", "LIGHT_att_ribbon", 0.5, 1.0, 1 / 24.0)):
            d, (y0, y1), back = q[key + "_d"], q[key + "_y"], q[key + "_back"]
            self._strip(m, mat, loop, [(d, y0, y1)] * n, v0, v1, u_per_m=u, own=lambda _sec, d=d: d)
            self._floor(m, "att_dark", loop, [(d, back, y0)] * n, down)
            self._strip(m, "att_rail", loop, [(d + 0.1, y1 - 0.2, y1 + 1.0)] * n, u_per_m=0.22)
            # Three standing rows, with a level tread under each crowd strip.
            h = y1 - 0.2
            steps = [(d, h), (d + 2.6, h), (d + 2.6, h + 0.45), (d + 5.2, h + 0.45),
                     (d + 5.2, h + 0.9), (back, h + 0.9), (back, y0)]
            keep = self._corners(loop, [steps] * n)
            m.grid("att_concrete", [[self.at(loop[j], depth, y) for j in keep] for depth, y in steps],
                   [[(loop[j].s / 8., (depth + y) / 6.) for j in keep] for depth, y in steps], facing=up)
            prof = [(d + 1.2 + 2.6 * k, y1 - 0.2 + 0.45 * k) for k in range(4)]
            if key == "red":
                # Limit only the front row under the two end displays. The next treads are clear behind them.
                ceiling = [(d, 24.85) if abs(lp.x) > 17.6 else None for lp in loop]
                self._crowd(m, loop, [prof[:2]] * n, standing=True, ceiling=ceiling)
                prof = prof[1:]
            self._crowd(m, loop, [prof] * n, standing=True)

    def _concourse_y(self, x, z):
        for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in self._concourse:
            u, v = bx - ax, bz - az
            w, t = cx - ax, cz - az
            det = u*t - v*w
            if abs(det) < 1e-8:
                continue
            b = ((x - ax)*t - (z - az)*w) / det
            c = ((z - az)*u - (x - ax)*v) / det
            if min(b, c, 1. - b - c) >= -1e-7:
                return ay + b*(by - ay) + c*(cy - ay)
        return self.end_floor

    def _end_frames(self):
        """Door headers and columns behind the two Party Pass balconies."""
        m = self.mesh("att_facade")
        for sz in (1., -1.):
            def face(mat, x0, x1, y0, y1, z, repeat=1.):
                m.grid(mat, [[(x, y, sz * z) for x in (x0, x1)] for y in (y0, y1)],
                       [[(0., v), (repeat, v)] for v in (1., 0.)], facing=toward_field)

            face("att_truss", -44.5, 44.5, 52., 55., 137.6, 10.)
            for sx in (-1., 1.):
                # Return the header to the arch shoe and brace the corner
                # mullions down to the concourse beside the Party Pass decks.
                ends = (sx * 37.5, sx * 44.5)
                m.grid("att_dark", [[(x, 55., sz * z) for x in ends] for z in (137.6, 138.)],
                       [[(0., v), (1., v)] for v in (0., 1.)], facing=down)
                m.grid("att_truss", [[(x, self._concourse_y(x, sz * 137.6), sz * 137.6) for x in ends],
                                     [(x, 52., sz * 137.6) for x in ends]],
                       [[(u, 0.), (u, 1.)] for u in (0., 3.)], facing=toward_field)
            # Leave the alpha-cut signs open to the windows. Suspend from
            # the ribbon edges with small brackets in the top margin.
            for x in (-10., 10.):
                face("att_dark", x - .08, x + .08, 22.025, 22.4, 111.9)
                m.grid("att_dark", [[(x + dx, 22.4, sz * z) for dx in (-.08, .08)] for z in (111.9, 112.)],
                       [[(0., v), (1., v)] for v in (0., 1.)], facing=down)
            for x in (-3., 3.):
                m.grid("att_dark", [[(x + dx, y, sz * z) for dx in (-.09, .09)]
                                    for y, z in ((35.35, 117.), (35.9, 118.))],
                       [[(0., v), (1., v)] for v in (0., 1.)], facing=toward_field)
            for sx in (-1., 1.):
                face("att_truss", sx * 7.85, sx * 30., 34.4, 35.9, 120., 4.)
            for x in (-24., -16., -9., 9., 16., 24.):
                face("att_dark", x - 0.45, x + 0.45, 24.4, 35.9, 122.75)
            for x in (-24., -16., 16., 24.):
                ends = (x - .55, x + .55)
                m.grid("att_dark", [[(u, self._concourse_y(u, sz * 116.), sz * 116.) for u in ends],
                                    [(u, 22.4, sz * 116.) for u in ends]],
                       [[(0., v), (1., v)] for v in (1., 0.)], facing=toward_field)
            for sx in (1., -1.):
                x = sx * 33.5
                face("att_black", x - 5.2, x + 5.2, 24.85, 36.75, 111.12)
                # A cantilever back to the upper deck carries each video tower.
                m.grid("att_truss", [[(x, y, sz * z) for z in (111.12, 115.922)] for y in (36., 36.7)],
                       [[(0., 1.), (2., 1.)], [(0., 0.), (2., 0.)]], facing=toward_field)
                # Suspend the round sponsor from the transom behind it.
                x = sx * 0.8
                m.grid("att_truss", [[(x, y, sz * 117.), (x, y + 4.3, sz * 137.6)] for y in (49., 50.5)],
                       [[(0., 1.), (1., 1.)], [(0., 0.), (1., 0.)]], facing=toward_field)

    def _landings(self, m, loop, secs, key):
        """Framed access at the top of each lower aisle, no higher than the parapet it opens (SOURCED: the photo of December 2025
        shows the ribbon clear over it). It stands 5 m in front of the ribbon: up to the ribbon's edge it cut the lettering for
        every camera on the field."""
        for i, t in self._aisle_cuts(loop):
            if i == len(loop) - 2 and t > 0.99999:
                continue
            a, b = loop[i:i + 2]
            d0, y0, top0 = secs[i][key]
            d1, y1, top1 = secs[i + 1][key]
            start = np.array(self.at(a, d0 - 0.10, y0))
            end = np.array(self.at(b, d1 - 0.10, y1))
            c = start * (1. - t) + end * t
            side = np.array([-(a.nz * (1. - t) + b.nz * t), 0., a.nx * (1. - t) + b.nx * t]) * 0.50
            h = np.array([0., top0 * (1. - t) + top1 * t - c[1], 0.])
            v0 = 1. - 0.56 * h[1] / (9.50 - c[1])                # the picture keeps its size, its upper part goes
            if abs(a.nz) < 0.01 and abs(b.nz) < 0.01:
                run = np.array([-a.nx * 1.3, -0.42, 0.])
                for sign in (-1., 1.):
                    corner = c + side * sign
                    m.quad("att_concrete", corner, corner + run, corner + run + h, corner + h,
                           (0., 1.), (0.5, 1.), (0.5, 0.), (0., 0.), facing=lambda p_, v=side, k=sign: v * k)
            m.quad("att_lobby", c - side, c + side, c + side + h, c - side + h,
                   (0.32, 1.), (0.68, 1.), (0.68, v0), (0.32, v0), facing=toward_field)

    def _lobby(self, m, loop, profiles):
        """Level landing, framed glass and triangular cheek walls up to the suite floor."""
        y0, y1 = profiles[0][0][1], profiles[0][-1][1]
        back = [pr[-1][0] for pr in profiles]
        self._floor(m, "att_concrete", loop, [(pr[0][0], d, y0) for pr, d in zip(profiles, back)], up)
        m.grid("att_lobby", [[self.at(lp, d, y) for lp, d in zip(loop, back)] for y in (y0, y1)],
               [[(0, 1), (1, 1)], [(0, 0), (1, 0)]], facing=toward_field)
        self._strip(m, "att_rail", loop, [(pr[0][0], y0, y0 + 1.05) for pr in profiles], u_per_m=0.32)
        for lp, pr, sign in zip(loop, profiles, (1, -1)):
            # The last fan in a band reaches above the sloping seating
            # surface. Follow that envelope on both sides, returning the
            # coping across the landing side so no crowd ends are exposed.
            face = np.array([-lp.nz * sign, 0., lp.nx * sign])
            line = [(pr[0][0], y0 + 2.16), (pr[-2][0], y1 + 1.41), (pr[-1][0], y1 + 1.5)]
            edge = np.array([self.at(lp, d, y) for d, y in line])
            base = np.array([self.at(lp, d, y0) for d, y in line])
            # Batter the seat-side face toward the opening. Its foot
            # follows the seat slope, leaving the billboard ends clear.
            ramp = np.array([self.at(lp, *pr[k]) for k in (0, -2, -1)])
            edge += face * 0.09
            lip = edge + face * 0.18
            uv = [[(k, v) for k in (0., 1., 1.1)] for v in (0., 1.)]
            m.grid("att_concrete", [ramp, edge], uv, facing=lambda p_: -face)
            m.grid("att_concrete", [edge, lip], uv, facing=up)
            m.grid("att_concrete", [lip, base + face * 0.27], uv, facing=lambda p_: face)
            m.grid("att_concrete", [[ramp[-1], ramp[-1] + face * 0.27], [edge[-1], lip[-1]]],
                   [[(0., v), (0.1, v)] for v in (1., 0.)], facing=toward_field)
            m.grid("att_concrete", [[base[0], base[0] + face * 0.27], [edge[0], lip[0]]],
                   [[(0., v), (0.1, v)] for v in (1., 0.)], facing=toward_field)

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
            m.quad("att_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, n=n: -n)

    # -- the dome -------------------------------------------------------------------------------------------------
    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        return sm._ring_polyline(P, n)

    def eave_ring(self, n):
        """The dome's eave: the facade outline pushed out by the facade's lean at its top, at the eave height."""
        q, f = self.p["roof"], self.p["facade"]
        ring, _pos = self.facade_ring(n)
        ring = np.array(ring, float)
        c = ring.mean(axis=0)
        out = []
        push = f["height"] * math.tan(math.radians(f["lean"]))
        for x, z in ring:
            v = np.array([x, z]) - c
            v /= math.np_norm(v)
            ex, ez = x + v[0] * push, z + v[1] * push
            if abs(z) > 120.0 and (abs(ez) > q["end_z"] or abs(x) < q["corner_x"] + 4.0):
                ez = math.copysign(q["end_z"], z)                   # straight between the wing tips, over the recessed glass
            out.append((ex, ez))
        return out, q["eave"]

    def arch_y(self, z):
        """The arches' top chord."""
        q = self.p["arches"]
        t = min(1.0, abs(z) / q["feet_z"])
        return q["foot_y"] + (q["peak"] - q["foot_y"]) * (1.0 - math.pow(t, q["power"]))

    def edge_y(self, x, z):
        """The roof edge's height at a point of the eave ring."""
        q = self.p["roof"]
        if abs(x) <= q["corner_x"] and abs(z) > 120.0:
            return q["corner"] + (q["end"] - q["corner"]) * (1.0 - math.pow(abs(x) / q["corner_x"], 8.0))
        return q["eave"] - (q["eave"] - q["corner"]) * math.pow(min(1.0, abs(z) / q["end_z"]), 2.0)

    def ridge_y(self, z):
        """The roof along the arches: just under their top chords, down to the edge over the end walls."""
        a = self.p["arches"]
        return max(self.arch_y(z) - 2.0, self.edge_y(a["x"] + a["width"] / 2, 160.0))

    def skin(self, x, z):
        """The roof's thickness: its truss depth, most at the crown (the photo from the park shows the skin that high)."""
        a, b = min(1.0, abs(x) / 129.0), min(1.0, abs(z) / 160.0)
        return self.p["roof"]["depth"] + self.p["roof"]["crown"] * (1.0 - a * a) * (1.0 - b * b)

    def bow(self, x, z):
        """How far the end roofs stand over the arch lines between them (most at the middle of the edge)."""
        q, inner = self.p["roof"], self.p["arches"]["x"] + self.p["arches"]["width"] / 2
        if abs(x) >= inner:
            return 0.0
        t = min(1.0, max(0.0, (abs(z) - q["open_z"]) / 97.0))
        return (q["end"] - self.edge_y(inner, 160.0)) * (1.0 - math.pow(x / inner, 2.0)) * t * t

    def eave_x(self, z):
        """Half the width of the eave ring at a station along the field, 0 beyond its ends."""
        ring = self.__dict__.get("_eave_pts")
        if ring is None:
            pts, _y = self.eave_ring(240)
            ring = self._eave_pts = np.array(list(pts) + [pts[0]])
        best = 0.0
        for a, b in zip(ring[:-1], ring[1:]):
            if (a[1] - z) * (b[1] - z) <= 0 and abs(b[1] - a[1]) > 1e-9:
                t = (z - a[1]) / (b[1] - a[1])
                best = max(best, abs(a[0] + (b[0] - a[0]) * t))
        return best

    def roof_height(self, x, z):
        """The roof's underside: level between the arches, then falling to the eave."""
        q, a = self.p["roof"], self.p["arches"]
        inner = a["x"] + a["width"] / 2
        top = self.ridge_y(z)
        out = self.eave_x(z)
        if abs(x) <= inner or out <= inner + 1.0:
            return top
        f = min(1.0, (abs(x) - inner) / (out - inner))
        edge = min(self.edge_y(out, z), top)
        return edge + (top - edge) * math.pow(max(0.0, 1.0 - math.pow(f, 2.0)), 1.1)

    def _roof(self):
        """The dark steel roof with the bright closed panels between the arches; its white top seen from outside."""
        q, a = self.p["roof"], self.p["arches"]
        und = self.meshes.setdefault("att_roof_under", Mesh("att_roof_under"))
        top = self.meshes.setdefault("att_roof_top", Mesh("att_roof_top"))
        inner = a["x"] + a["width"] / 2
        zend = q["end_z"]
        lips = []                                                  # the skin's own outer edge, piece by piece: the fascia hangs on it
        zc = zend - 8.0                                            # the corners slope from here down to the end edge
        while self.eave_x(zc) < q["corner_x"] + 1.5:
            zc -= 1.0
        # The membrane, side shells and steel share the same stations at their seams.
        oz = q["open_z"]
        stations = [oz * k / 3 for k in range(4)] + [80., 97., 113., 126., 138., 144., 149., zc]
        zs = [-z for z in reversed(stations[1:])] + stations
        self._roof_z = zs
        fs = (0.0, 0.3, 0.55, 0.75, 0.88, 1.0)
        for sx in (1.0, -1.0):
            rows = []
            for f in fs:
                rows.append([(sx * (inner + (self.eave_x(z) - inner) * f), z) for z in zs])
            pts = [[(x, self.roof_height(x, z), z) for x, z in r] for r in rows]
            lips.append((pts[-1], (sx, 0.0, 0.0)))
            uv = [[(z / 14.0, f * 6.0) for z in zs] for f in fs]
            ribs = [[(z / 15.6, f * 5.0) for z in zs] for f in fs[:-1]]
            und.grid("att_roof_under", pts[:-1], ribs, facing=down)
            und.grid("att_canopy", pts[-2:], uv[-2:], facing=down)                    # the pale underside of the lip, past the glass
            top.grid("att_roof_top", [[(x, y + self.skin(x, z), z) for x, y, z in r] for r in pts], uv, facing=up)
        # the corners between the side skins' last station and the end walls
        ring = np.array(list(self.eave_ring(240)[0]))
        for sz in (1.0, -1.0):
            half = ring[ring[:, 1] * sz > 0]
            half = half[np.argsort(np.abs(half[:, 0]))]
            wide = max(self.eave_x(zc), q["corner_x"] + 2.0)
            xs = np.array([inner, (inner + q["corner_x"]) / 2, q["corner_x"], *np.linspace(q["corner_x"], wide, 4)[1:]])
            ze = np.maximum(np.interp(xs, np.abs(half[:, 0]), np.abs(half[:, 1])), zc)
            for sx in (1.0, -1.0):
                rows = [[(sx * x, self.roof_height(sx * x, zc), sz * zc) for x in xs], [(sx * x, self.edge_y(x, z) if x > inner else self.ridge_y(z), sz * z) for x, z in zip(xs, ze)]]
                uv = [[(zc / 14.0, x / 14.0) for x in xs], [(z / 14.0, x / 14.0) for x, z in zip(xs, ze)]]
                und.grid("att_canopy", rows, uv, facing=down)
                lips.append((rows[1], (0.0, 0.0, sz)))
                top.grid("att_roof_top", [[(x, y + self.skin(x, z), z) for x, y, z in row] for row in rows], uv, facing=up)
        ox, oz = q["open_x"], q["open_z"]
        for z0, z1, mat in ((-zend, -oz, "att_roof_under"), (-oz, oz, "att_panels"), (oz, zend, "att_roof_under")):
            zz = [z for z in [-zend] + zs + [zend] if z0 <= z <= z1]
            xs = (-inner, -ox / 2, ox / 2, inner) if mat == "att_panels" else [inner * k for k in (-1.0, -0.8, -0.5, 0.0, 0.5, 0.8, 1.0)]
            pts = [[(x, self.ridge_y(z) + self.bow(x, z), z) for z in zz] for x in xs]
            pitch = 20.0 if mat == "att_panels" else 15.6
            und.grid(mat, pts, [[(z / pitch, x / pitch) for z in zz] for x in xs], facing=down)
            if mat != "att_panels":
                k = 0 if z0 < -oz else -1
                lips.append(([row[k] for row in pts], (0.0, 0.0, -1.0 if k == 0 else 1.0)))
            top.grid("att_roof_top", [[(x, y + self.skin(x, z), z) for x, y, z in r] for r in ((pts[0], pts[-1]) if mat == "att_panels" else pts)], [[(z / 14.0, x / 14.0) for z in zz] for x in ((xs[0], xs[-1]) if mat == "att_panels" else xs)], facing=up)
        # Box girders span between the inner arch faces. The hoists pick up the two inner spans.
        for z in (-oz, -oz / 3, oz / 3, oz):
            y = self.ridge_y(z)
            base = y - (8.6 if abs(z) == oz else 4.2)
            ends = (-ox, ox)
            across = [(x / 16.0, 1.0) for x in ends]
            for face in (1.0, -1.0):
                dz = z + face * 1.45
                cap = float(np.interp(dz, zs, [self.ridge_y(v) for v in zs]))
                und.grid("att_truss", [[(x, h, dz) for x in ends] for h in (base, cap)],
                         [across, [(x / 16.0, 0.0) for x in ends]], facing=lambda p_, f=face: np.array([0.0, 0.0, f]))
            und.grid("att_truss", [[(x, base, dz) for x in ends] for dz in (z - 1.45, z + 1.45)],
                     [across, [(x / 16.0, 0.0) for x in ends]], facing=down)
        # the closed roof panels stand over the opening as one low block, and each arch shows as a dark seam on the skin
        zz, h = [-oz - 4, -oz / 2, 0.0, oz / 2, oz + 4], q["block"]
        T = {x: [(x, self.ridge_y(z) + self.skin(0.0, z) + h + (1.6 if x == 0 else 0.0), z) for z in zz] for x in (-inner, 0.0, inner)}
        top.grid("att_roof_top", [T[-inner], T[0.0], T[inner]], [[(z / 14.0, k * 3.0) for z in zz] for k in range(3)], facing=up)
        for x in (-inner, inner):
            top.grid("att_roof_top", [[(x, y - q["block"] - 0.5, z) for x, y, z in T[x]], T[x]], [[(z / 14.0, 1.0) for z in zz], [(z / 14.0, 0.0) for z in zz]],
                     facing=lambda p_, f=x: np.array([f, 0.0, 0.0]))
        for k in (0, -1):
            row = [T[x][k] for x in (-inner, 0.0, inner)]
            top.grid("att_roof_top", [[(x, self.ridge_y(z) + self.skin(0.0, z) - 0.5, z) for x, _y, z in row], row],
                     [[(k_, 1.0) for k_ in range(3)], [(k_, 0.0) for k_ in range(3)]], facing=lambda p_, f=zz[k]: np.array([0.0, 0.0, f]))
        for sx in (1.0, -1.0):
            zz = zs
            top.grid("att_truss", [[(sx * (inner + dx), self.roof_height(sx * (inner + dx), z) + self.skin(inner, z) + 0.25, z) for z in zz] for dx in (-4.0, 0.5)],
                     [[(z / 7.0, k) for z in zz] for k in (0.0, 1.0)], facing=up)
        # the oval vents, one on each slope of the skin
        for cx, cz, wx, wz in ((0.0, 104.0, 14.5, 9.0), (0.0, -104.0, 14.5, 9.0), (92.0, 0.0, 9.0, 14.5), (-92.0, 0.0, 9.0, 14.5)):
            g = [[(cx + wx * a, self.roof_height(cx + wx * a, cz + wz * b) + self.bow(cx + wx * a, cz + wz * b) + self.skin(cx + wx * a, cz + wz * b) + 0.4, cz + wz * b) for b in (-1.0, 0.0, 1.0)] for a in (-1.0, 0.0, 1.0)]
            uv = [[((a if wx > wz else b) / 2 + 0.5, (b if wx > wz else a) / 2 + 0.5) for b in (-1.0, 0.0, 1.0)] for a in (-1.0, 0.0, 1.0)]
            top.grid("att_vent", g, uv, facing=up)
        # the eave: a white fascia, and set back under it the clear glass band standing on the leaning facade's top
        eave, _y = self.eave_ring(q["stations"] * 4)
        E = np.array(list(eave) + [eave[0]])
        self.roof_rows = [[(x, q["eave"], z) for x, z in E]]
        L = np.concatenate([[0.0], np.cumsum([math.dist(a_, b_) for a_, b_ in zip(E[:-1], E[1:])])])
        out_ = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        edge = [self.ridge_y(z) + self.bow(x, z) if abs(x) < inner else self.edge_y(x, z) for x, z in E]
        ft = GRADE + self.p["facade"]["height"]
        inn = [(x * (1 - q["setback"] / math.hypot(x, z)), z * (1 - q["setback"] / math.hypot(x, z))) for x, z in E]
        for row, n_ in lips:
            t = np.concatenate([[0.0], np.cumsum([math.dist(a_, b_) for a_, b_ in zip(row[:-1], row[1:])])]) / 12.0
            top.grid("att_roof_top", [[(x, y - 0.4, z) for x, y, z in row], [(x, y + self.skin(x, z), z) for x, y, z in row]],
                     [[(k, 1.0) for k in t], [(k, 0.0) for k in t]], facing=lambda p_, f=n_: np.array(f))
        # the light soffit between the end glass and the roof's edge
        for sz in (1.0, -1.0):
            # Terminate the soffit at the two inner arch faces.
            lip = sorted([(x, y, z) for (x, z), y in zip(E[:-1], edge) if z * sz > 120 and abs(x) < ox])
            for x in (-ox, ox):
                lip.append((x, self.ridge_y(zend) + self.bow(x, zend), sz * zend))
            lip.sort()
            zg = 141.0
            top.grid("att_roof_top", [[(x, y - 0.45, z) for x, y, z in lip], [(x, y - 0.45, sz * zg) for x, y, z in lip]],
                     [[(x / 14.0, 0.0) for x, _y, _z in lip], [(x / 14.0, 1.0) for x, _y, _z in lip]], facing=down)
        side = [k for k in range(len(E) - 1) if not (abs(E[k][0] + E[k + 1][0]) / 2 < self.p["facade"]["end_wall_w"] / 2 and abs(E[k][1]) > 120)]
        for k in side:
            if k - 1 in side:
                continue
            j = [k]
            while j[-1] in side:
                j.append(j[-1] + 1)
            top.grid("att_roof_top", [[(E[n][0], ft, E[n][1]) for n in j], [(inn[n][0], ft, inn[n][1]) for n in j]],
                     [[(L[n] / 12.0, 1.0) for n in j], [(L[n] / 12.0, 0.0) for n in j]], facing=up)
            top.grid("att_clerestory", [[(inn[n][0], ft, inn[n][1]) for n in j], [(inn[n][0], edge[n] + 1.0, inn[n][1]) for n in j]],
                     [[(L[n] / 12.0, 0.36) for n in j], [(L[n] / 12.0, 0.325) for n in j]], facing=out_)

    # -- the arches -------------------------------------------------------------------------------------------------
    def _arches(self):
        """The two box arches (pale lattice steel) along the field, from their feet outside the end walls."""
        q = self.p["arches"]
        m = self.meshes.setdefault("att_arches", Mesh("att_arches"))
        hw = q["width"] / 2
        inside = [z for z in self._roof_z if abs(z) <= 138.0]
        # Both chords share the transom station. Carry the lower chord on
        # the header across the thickness of the wall, then deepen the leg.
        bearing = self.p["facade"]["beam"]
        foot = q["feet_z"] * math.pow((q["peak"] - GRADE) / (q["peak"] - q["foot_y"]), 1.0 / q["power"])
        leg = [inside[-1]] + list(np.linspace(143., foot, 7))
        for sx in (1.0, -1.0):
            xs = (sx * q["x"] - hw, sx * q["x"] + hw)
            for mat, zs in (("att_truss", inside), ("att_leg", leg), ("att_leg", [-z for z in leg])):
                interior = mat == "att_truss"
                top = [self.ridge_y(z) if interior else min(self.ridge_y(z), self.arch_y(z)) for z in zs]
                # Beyond the moving panels the top of the arch sits inside the roof skin.
                bot = [max(GRADE, h - q["depth"] + (2.7 * min(1., max(0., (abs(z) - self.p["roof"]["open_z"]) / 34.)) if interior else 0.))
                       for h, z in zip(top, zs)]
                if interior:
                    bot[0] = bot[-1] = bearing
                else:
                    bot[:2] = [bearing, bearing]
                    # Clear the soffit over the outside doors.
                    top[1] = self.ridge_y(143.) - 0.65
                u = [z / (16.0 if interior else q["depth"]) for z in zs]
                if interior:
                    # End the diagonal pattern at a complete vertical chord.
                    u[0], u[-1] = -9., 9.
                uv = [[(t, v) for t in u] for v in (1.0, 0.0)]
                for x, face in zip(xs, (-1.0, 1.0)):
                    m.grid(mat, [[(x, h, z) for h, z in zip(row, zs)] for row in (bot, top)], uv,
                           facing=lambda p_, f=face: np.array([f, 0.0, 0.0]))
                for row, face in ((bot, down), (top, up)):
                    if interior and face is up:
                        continue
                    # The paved plaza closes the foot once the lower chord reaches grade.
                    count = len(zs)
                    if not interior and face is down:
                        count = next((k + 1 for k, h in enumerate(row) if h <= GRADE), count)
                    m.grid(mat, [[(x, h, z) for h, z in zip(row[:count], zs)] for x in xs],
                           [coords[:count] for coords in uv], facing=face)

    # -- the lights: a row of lamps on the catwalk over the windows of each side ----------------------------------------
    def _lights(self):
        q = self.p["lights"]
        m = self.meshes.setdefault("att_lights", Mesh("att_lights"))
        pts = []
        for end, idx in self._runs(self.loop):
            if end:
                continue
            rim = [self.loop[j] for j in idx]
            windows = [self.secs[j]["window"] for j in idx]
            # Two metre catwalk projecting from the solid spandrel above the glass.
            self._floor(m, "att_dark", rim, [(d - 2., d, h) for d, _, h in windows], down)
            heights = [0.65 if abs(lp.nz) > 0.8 else 1.8 for lp in rim]
            self._strip(m, "att_truss", rim, [(d - 2., h, h + dh) for (d, _, h), dh in zip(windows, heights)], u_per_m=0.16)
            for j, (a, b) in enumerate(zip(rim, rim[1:])):
                if abs(a.nz) > 0.8 or abs(b.nz) > 0.8:
                    continue
                edge = [np.array(self.at(lp, d - 2., h + 1.8)) for lp, (d, _, h) in zip((a, b), windows[j:j + 2])]
                count = max(1, round(math.dist(*edge) / q["step"]))
                for k in range(count):
                    t = (k + 0.5) / count
                    c = edge[0] * (1. - t) + edge[1] * t
                    half = (edge[1] - edge[0]) * min(0.45 / count, q["w"] / (2. * math.dist(*edge)))
                    drop = np.array([(a.nx + b.nx) * 0.26, -0.84, (a.nz + b.nz) * 0.26]) * q["h"]
                    m.quad("LIGHT_att_lights", c - half + drop, c + half + drop, c + half, c - half,
                           (0, 1), (1, 1), (1, 0), (0, 0), facing=toward_field)
                    pts.append(tuple(float(v) for v in c + drop / 2.))
        self.light_points = pts

    # -- the centre-hung board ---------------------------------------------------------------------------------------
    #: the live feed fills u 0 to 0.625, v 0 to 0.875 of the jumbo_tron render target (PROVED OFFLINE by u5 and u6); each
    #: screen shows the band of it at the screen's own aspect (the middle rows, where the play is)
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

    def _board(self):
        """The board over midfield: a black housing, the two sideline screens (they face the stands along the field) and
        the two end screens, all on the live feed at their own aspect, the LED ring under it and the four cables up to the
        roof."""
        q = self.p["board"]
        m = self.meshes.setdefault("att_board", Mesh("att_board"))
        self.markers["jumbo"] = []
        self.board_frames = []
        W, H, Dp, C = q["side_w"], q["side_h"], q["depth"], q["cube"]
        y0 = q["bottom"]
        axes = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        c = np.array([0.0, y0 + H / 2, 0.0])
        m.box("att_black", c, axes, (Dp / 2, H / 2 + 0.4, W / 2 + 0.6), uvscale=0.1)
        zb = [-W / 2 - 0.6, 0.0, W / 2 + 0.6]
        m.grid("att_board_under", [[(-Dp / 2, y0 - 0.4, z) for z in zb], [(Dp / 2, y0 - 0.4, z) for z in zb]],
               [[(z / (W + 1.2) + 0.5, 0.0) for z in zb], [(z / (W + 1.2) + 0.5, 1.0) for z in zb]], facing=down)
        (U0, U1), (V0, V1) = self.board_crop(W / H)

        def flat(mat, centre, face, w, h, uvs):
            """An upright picture that reads left to right for whoever looks at its face."""
            face = np.asarray(face, float)
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            hw, hv = right * (w / 2), np.array([0.0, h / 2, 0.0])
            (a0, a1), (b0, b1) = uvs
            m.quad(mat, centre - hw - hv, centre + hw - hv, centre + hw + hv, centre - hw + hv, (a0, b1), (a1, b1), (a1, b0), (a0, b0), facing=lambda p_, f=face: f)
            return right
        full = ((0.0, 1.0), (0.0, 1.0))
        for sx in (1.0, -1.0):
            fc = c + np.array([sx * (Dp / 2 + 0.05), 0.0, 0.0])
            right = flat("jumbo_tron", fc, (sx, 0.0, 0.0), W, H, ((U0, U1), (V0, V1)))
            flat("LIGHT_att_stadium", fc + np.array([-sx * 0.6, H / 2 + 1.5, 0.0]), (sx, 0.0, 0.0), 16.0, 2.0, full)
            self.markers["jumbo"].append(tuple(fc))
            self.board_frames.append(dict(centre=fc - [0.0, H / 2, 0.0], right=right, face=np.array([sx, 0.0, 0.0]), width=W, height=H))
        crop = self.board_crop(q["end_w"] / q["end_h"])
        for sz in (1.0, -1.0):
            # the end cube, its screen, the dark panel over it for the score and the clock, and the globe on the housing
            ch = q["end_h"] + 4.2
            front = W / 2 + 0.6 + C
            base = y0 - 1.0
            # Keep the top sill below the runtime digit strip.
            lo = y0 + 0.8
            hi = lo + q["end_h"]
            half = q["end_w"] / 2
            rows = [(base, front - 1.6), (lo, front - 1.6), (hi, front), (base + ch, front)]
            body = [[(x, y, sz * z) for x in (-half - 0.3, half + 0.3)] for y, z in rows]
            m.grid("att_black", body, [[(0., v), (1., v)] for v in (1., 0.8, 0.2, 0.)],
                   facing=lambda p_, f=sz: np.array([0., 0., f]))
            for side, k in ((-1., 0), (1., 1)):
                m.grid("att_black", [[(r[k][0], r[k][1], sz * (front - C)) for r in body], [r[k] for r in body]],
                       [[(u, v) for v in (1., 0.8, 0.2, 0.)] for u in (0., 1.)],
                       facing=lambda p_, f=side: np.array([f, 0., 0.]))
            for k, normal in ((0, down), (-1, up)):
                m.grid("att_black", [body[k], [(x, y, sz * (front - C)) for x, y, z in body[k]]],
                       [[(0., 1.), (1., 1.)], [(0., 0.), (1., 0.)]], facing=normal)
            # Back returns close the parts extending beyond the spine without doubling its end face.
            for x0, x1, y in ((-half - 0.3, -Dp / 2, base + ch), (Dp / 2, half + 0.3, base + ch),
                              (-Dp / 2, Dp / 2, y0 - 0.4)):
                m.grid("att_black", [[(x, h, sz * (front - C)) for x in (x0, x1)] for h in (base, y)],
                       [[(0., 1.), (1., 1.)], [(0., 0.), (1., 0.)]], facing=toward_field)
            (u0, u1), (v0, v1) = crop
            m.grid("jumbo_tron", [[(sz * x, h, sz * (z + 0.06)) for x in (-half, half)] for h, z in rows[1:3]],
                   [[(u0, v1), (u1, v1)], [(u0, v0), (u1, v0)]], facing=lambda p_, f=sz: np.array([0., 0., f]))
            flat("LIGHT_att_globe", np.array([0.0, y0 - 1.0 + ch + 4.4, sz * (W / 2 + 0.65)]), (0.0, 0.0, sz), 7.6, 7.6, full)
        # Hoists meet the bottom chords of the two inner transverse girders.
        station = self.p["roof"]["open_z"] / 3
        for sx in (1., -1.):
            m.grid("att_black", [[(sx * (Dp / 2 - 0.68), y, z) for z in (-8.15, 8.15)]
                                 for y in (y0 + H + 0.4, y0 + H + 2.55)],
                   [[(0., 1.), (1., 1.)], [(0., 0.), (1., 0.)]], facing=lambda p_, f=sx: np.array([f, 0., 0.]))
            for sz in (1., -1.):
                x, z = sx * Dp * 0.35, sz * (station - 1.45)
                r = q["cable"] * 0.55
                ring = [(-r, -r), (-r, r), (r, r), (r, -r), (-r, -r)]
                m.grid("att_dark", [[(x + dx, y, z + dz) for dx, dz in ring]
                                    for y in (y0 + H + 0.4, self.ridge_y(station) - 4.2)],
                       [[(u, v) for u in range(5)] for v in (1., 0.)],
                       facing=lambda p_, cx=x, cz=z: np.array([p_[0] - cx, 0., p_[2] - cz]))
        # the signs in the open ends: the screens beside the opening, the round sign and the partner's sign on the glass
        e = self.p["end"]
        for sz, round_sign, wide in ((-1.0, "LIGHT_att_pepsi", "LIGHT_att_lite"), (1.0, "LIGHT_att_drpepper", "LIGHT_att_ford")):
            zz = self.p["loop"]["zn"]
            flat("LIGHT_att_stadium", np.array([0.0, 20.4, sz * (zz + e["red_d"] - 0.1)]), (0.0, 0.0, -sz), 26.0, 3.25, full)
            # tinted panes of the glass wall close behind the letters, from screen to screen: white letters on white panes don't read
            m.grid("att_glassband", [[(x, y, sz * (zz + e["red_d"] + 0.35)) for x in (-27., 0., 27.)] for y in (18.3, 22.5)],
                   [[(x / 12., v) for x in (-27., 0., 27.)] for v in (1., 0.)], facing=lambda p_, f=-sz: np.array([0., 0., f]))
            for sx in (1.0, -1.0):
                flat("LIGHT_att_screen", np.array([sx * 33.5, 30.8, sz * (zz + 41.5)]), (0.0, 0.0, -sz), 10.0, 11.6, full)
            flat(round_sign, np.array([0.0, 49.0, sz * (zz + e["top_d"] - 1.0)]), (0.0, 0.0, -sz), 6.6, 6.6, full)
            flat(wide, np.array([0.0, 32.6, sz * (zz + e["top_d"] - 1.0)]), (0.0, 0.0, -sz), 11.0, 5.5, full)
            # the play clock's black box on the front of the field suites (the game's two digits stand 8 cm in front of it)
            m.box("att_black", (0.0, 2.6, sz * (zz + self.p["suites"]["band_d"])), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (1.08, 0.80, 0.20),
                  uvscale=0.1, bottom=True)

    # -- the facade and the glass end walls -----------------------------------------------------------------------
    def _facade(self):
        """The curtain wall on the OSM outline, leaning outward (Wikipedia, HKS: the glass walls tilt out), dark blue glass
        with its mullions over a stone base; the flat ends of the outline are the glass end walls (the end-zone doors)."""
        f = self.p["facade"]
        ring, _pos = self.facade_ring(160)
        R = list(ring) + [ring[0]]
        c = np.mean(ring, axis=0)
        push = f["height"] * math.tan(math.radians(f["lean"]))
        L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(R[:-1], R[1:])])])
        m = self.meshes.setdefault("att_facade", Mesh("att_facade"))
        bot = [(x, GRADE - 0.5, z) for x, z in R]
        mid = [(x, GRADE + f["base"], z) for x, z in R]
        topv = []
        for x, z in R:
            v = np.array([x, z]) - c
            v /= math.np_norm(v)
            topv.append((x + v[0] * push, GRADE + f["height"], z + v[1] * push))
        end_w = f["end_wall_w"] / 2

        def is_end(x, z, w=end_w):
            return abs(x) < w and 120.0 < abs(z) < 142.8

        def runs(pred):
            """Runs of ring points, segment by segment, so two neighbouring runs share their point and leave no gap."""
            out = []
            for i in range(len(R) - 1):
                if pred((R[i][0] + R[i + 1][0]) / 2, (R[i][1] + R[i + 1][1]) / 2):
                    if out and out[-1][-1] == i:
                        out[-1].append(i + 1)
                    else:
                        out.append([i, i + 1])
            return out
        outward = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        m.grid("att_stone", [bot, mid], [[(s / 10.0, 1.0) for s in L], [(s / 10.0, 0.0) for s in L]], facing=outward)
        wing = lambda x, z: not is_end(x, z) and abs(x) < 54.5 and abs(z) > 120.0  # noqa: E731  the wings' inner walls beside the recess
        for pred, face in ((lambda x, z: not is_end(x, z) and not wing(x, z), outward), (wing, lambda p_: np.array([-p_[0], 0.0, 0.0]))):
            for run in runs(pred):
                m.grid("att_facade", [[mid[j] for j in run], [topv[j] for j in run]],
                       [[(L[j] / (4 * f["mullion_every"]), 1.0) for j in run], [(L[j] / (4 * f["mullion_every"]), 0.0) for j in run]], facing=face)
        # the end walls (the end-zone doors, 120 ft of glass): outside, glass from the plaza to the roof's edge; inside,
        # the glass seen over the top Party Pass deck from the field (bright by day behind the decks: the 2010 full view)
        beam = f["beam"]
        for run in runs(is_end):
            zs_ = 1.0 if R[run[0]][1] > 0 else -1.0
            hi = [(R[j][0], beam, R[j][1]) for j in run]
            m.grid("att_endglass_out", [[mid[j] for j in run], hi], [[(R[j][0] / 28.0, 1.0) for j in run], [(R[j][0] / 28.0, 0.0) for j in run]], facing=outward)
            # over the beam a dark band in the roof's shade up to its edge, with the stadium's name
            x0, x1 = min(p_[0] for p_ in hi), max(p_[0] for p_ in hi)
            zb = max(abs(p_[2]) for p_ in hi) * zs_
            # Glazed infill at the inside face. Leave the two truss bays
            # clear through the outer fascia, with jambs at the chord lines.
            a = self.p["arches"]
            inner, outer = a["x"] - a["width"] / 2, a["x"] + a["width"] / 2
            for z, cols in ((zs_ * 138., [x0, -outer, -inner, 0., inner, outer, x1]),
                            (zb, [x0, -outer]), (zb, [-inner, 0., inner]), (zb, [outer, x1])):
                band = [[(x, beam, z) for x in cols],
                        [(x, self.ridge_y(z) + self.bow(x, z), z) for x in cols]]
                m.grid("att_glassband", band, [[(x / 12., v) for x in cols] for v in (1., 0.)],
                       facing=toward_field if abs(z) == 138. else outward)
            # Close the reveal over the recessed doors. The pale trim
            # returns at the arch jambs instead of passing through the legs.
            glass = sorted((x, z) for x, _, z in hi)
            gx, gz = zip(*glass)
            for left, right in ((x0, -outer), (-inner, inner), (outer, x1)):
                columns = [left] + [x for x in gx if left < x < right] + [right]
                m.grid("att_dark", [[(x, beam, np.interp(x, gx, gz)) for x in columns],
                                    [(x, beam, zb) for x in columns]],
                       [[(x / 12., v) for x in columns] for v in (0., 1.)], facing=down)
                m.grid("att_roof_top", [[(x, y, zb + zs_ * .4) for x in (left, right)] for y in (beam - 1., beam + .2)],
                       [[(left / 12., v), (right / 12., v)] for v in (1., 0.)],
                       facing=lambda p_, f_=zs_: np.array([0., 0., f_]))
            zo = zb + zs_ * 0.8
            m.quad("LIGHT_att_stadium", (zs_ * -17.0, beam + 0.9, zo), (zs_ * 17.0, beam + 0.9, zo), (zs_ * 17.0, beam + 5.15, zo), (zs_ * -17.0, beam + 5.15, zo),
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f_=zs_: np.array([0.0, 0.0, f_]))
        # inside, the glass fills the whole opening between the side stacks (December 2025 photo)
        for run in runs(is_end):
            xs = (min(R[j][0] for j in run), max(R[j][0] for j in run))
            z = math.copysign(138., R[run[0]][1])
            cols = (xs[0], -46., -37.5, -25., -17.5, 17.5, 25., 37.5, 46., xs[1])
            m.grid("LIGHT_att_endglass", [[(x, beam, z) for x in cols],
                                          [(x, self._concourse_y(x, z), z) for x in cols]],
                   [[(x / 22.0 + 0.25, v) for x in cols] for v in (0., 1.)], facing=toward_field)

    # -- outside --------------------------------------------------------------------------------------------------
    def _exterior(self):
        ring, _pos = self.facade_ring(72)
        cx, cz = np.mean(ring, axis=0)
        m = self.meshes.setdefault("att_plaza", Mesh("att_plaza"))

        def grow(k):
            out = []
            for x, z in R:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, GRADE, z + v[1] * k))
            return out
        # The re-entrant corners of the two door recesses reverse the radial order.
        # Sort the rays and inset the inner pavement edge under the facade.
        R = sorted(ring, key=lambda pt: math.atan2(pt[1] - cz, pt[0] - cx))
        R.append(R[0])
        # Smooth the outer paving line across the two recessed entrance bays.
        apron = grow(34.0)[:-1]
        outer = []
        for j, (x, y, z) in enumerate(apron):
            span = [apron[k % len(apron)] for k in range(j - 2, j + 3)]
            radius = sum(math.hypot(u - cx, v - cz) for u, _, v in span) / len(span)
            if abs(z) > 160.0 and abs(x) < 70.0:
                radius = max(radius, 201.0)
            scale = radius / math.hypot(x - cx, z - cz)
            outer.append((cx + (x - cx) * scale, y, cz + (z - cz) * scale))
        rings = [grow(-10.0), outer + [outer[0]]]
        uv = lambda P: [(x / 20.0, z / 20.0) for x, _y, z in P]  # noqa: E731
        m.grid("att_plaza", rings, [uv(r) for r in rings], facing=up)
        # beyond the plaza, the shared environment kit (st3, 2026-09-28: the lots with their cars, the roads, grass,
        # trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band); its eyes: the flyover's
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        self.env_counts = env.dress(self, VENUE, grade=GRADE, keep_out=[plaza], inner=plaza,
                                    eyes=env.shot_eyes(att_shots()))


def build(venue=VENUE, params=None):
    return ATT(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_fan")   # the 2004 boxes on the wall (Riddell, NFL.com) go: no 2026 picture has them
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "att_seat_front": ("att_seat_front", CLASS_OPAQUE), "att_seat_mid": ("att_seat_mid", CLASS_OPAQUE),
    "att_seat_back": ("att_seat_back", CLASS_OPAQUE), "att_honor": ("att_honor", CLASS_OPAQUE),
    "att_concrete": ("att_concrete", CLASS_OPAQUE), "att_wall": ("att_wall", CLASS_OPAQUE),
    "att_canopy": ("att_canopy", CLASS_OPAQUE), "att_board_under": ("att_board_under", CLASS_OPAQUE),
    **{k: (k, CLASS_OPAQUE) for k in ("LIGHT_att_ribbon", "LIGHT_att_red", "LIGHT_att_suite", "LIGHT_att_window", "LIGHT_att_globe", "LIGHT_att_screen")},
    **{k: (k, CLASS_ALPHA) for k in ("LIGHT_att_stadium", "LIGHT_att_pepsi", "LIGHT_att_drpepper", "LIGHT_att_lite", "LIGHT_att_ford")},
    "att_dark": ("att_dark", CLASS_OPAQUE), "att_black": ("att_black", CLASS_OPAQUE),
    "att_roof_under": ("att_roof_under", CLASS_OPAQUE), "att_panels": ("att_panels", CLASS_OPAQUE),
    "att_roof_top": ("att_roof_top", CLASS_OPAQUE),
    "att_duct": ("att_duct", CLASS_OPAQUE), "att_lobby": ("att_lobby", CLASS_OPAQUE), "att_rail": ("att_rail", CLASS_ALPHA), "att_truss": ("att_truss", CLASS_ALPHA), "att_leg": ("att_leg", CLASS_ALPHA), "att_endglass_out": ("att_endglass_out", CLASS_OPAQUE), "att_vent": ("att_vent", CLASS_ALPHA), "att_glassband": ("att_glassband", CLASS_OPAQUE),
    "LIGHT_att_lights": ("LIGHT_att_lights", CLASS_OPAQUE),
    "att_clerestory": ("LIGHT_att_endglass", CLASS_OPAQUE),
    "att_facade": ("att_facade", CLASS_OPAQUE), "LIGHT_att_endglass": ("LIGHT_att_endglass", CLASS_OPAQUE),
    "att_stone": ("att_stone", CLASS_OPAQUE),
    "att_plaza": ("att_plaza", CLASS_OPAQUE), "att_ground": ("att_ground", CLASS_OPAQUE),
    "att_asphalt": ("att_asphalt", CLASS_OPAQUE), "att_road": ("att_road", CLASS_OPAQUE),
    "att_building": ("att_building", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night. Under the closed roof the bowl is lit the same in
#: every time of day (the record stays indoor: the game's indoor rig lights the players at any hour), a little warmer
#: in the afternoon; outside, the sun by day and the lit glass at night.
BASE = {
    "att_seat_front": (208, 204, 196), "att_seat_mid": (208, 204, 196), "att_seat_back": (208, 204, 196),
    "crowd": (222, 216, 210), "att_concrete": (206, 200, 192), "att_wall": (230, 224, 220),
    "att_honor": (214, 208, 200), "att_canopy": (206, 200, 192), "att_board_under": (200, 196, 190),
    "LIGHT_att_ribbon": (255, 255, 255), "LIGHT_att_red": (255, 255, 255), "LIGHT_att_suite": (224, 218, 255),
    "LIGHT_att_window": (240, 226, 255), "LIGHT_att_globe": (255, 255, 255), "LIGHT_att_screen": (255, 255, 255),
    "LIGHT_att_stadium": (255, 255, 255), "LIGHT_att_pepsi": (255, 255, 255), "LIGHT_att_drpepper": (255, 255, 255), "LIGHT_att_lite": (255, 255, 255), "LIGHT_att_ford": (255, 255, 255),
    "att_dark": (190, 184, 176), "att_black": (170, 166, 160),
    "att_roof_under": (212, 206, 120), "att_panels": (236, 230, 110), "att_roof_top": (232, 222, 90),
    "att_truss": (200, 194, 120), "att_leg": (222, 214, 120), "att_endglass_out": (206, 200, 150), "att_vent": (222, 212, 100), "att_glassband": (190, 186, 120),
    "LIGHT_att_lights": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    "att_clerestory": (201, 190, 110),
    "att_facade": (214, 200, 110), "LIGHT_att_endglass": (236, 228, 255), "att_stone": (220, 206, 110),
    "att_plaza": (226, 210, 110), "att_ground": (220, 200, 70), "att_asphalt": (220, 204, 90), "att_road": (220, 204, 90),
    "att_building": (220, 204, 100),
}
SUN = {"d": (0.30, 0.85, 0.40), "a": (-0.60, 0.50, 0.62), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
#: rain and snow grey only what is outside: under the closed roof every weather looks dry (as SoFi's s23)
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"att_clerestory", "att_roof_top", "att_facade", "att_stone", "att_plaza", "att_ground", "att_asphalt",
           "att_road", "att_building", "att_truss", "att_vent", "att_leg", "att_endglass_out", "att_glassband"}
INSIDE_LIGHT = 0.96


#: the live feed's vertex colour, the same in every light. The game copies its own previous frame (640 x 448) into the
#: jumbo_tron texture, and the screen draws that copy modulated by twice its vertex colour: in st2 lab 2 (2026-09-27,
#: PROVED IN GAME) the copy of the stands inside the AT&T board drew 2.0 to 2.3 times the stands themselves under the
#: bowl's vertex colour (245), so a screen that saw itself brightened on every pass and went solid white once it
#: filled the flyover's view (fly-029 to fly-034). At 116 the loop gain is about 1 (0.9 to 1.1 on that measurement):
#: the screen draws the picture as bright as the frame, and a screen in view of itself shows a steady nest of copies
#: instead of flooding white (retail's own screens: 204, 229, 255 under much smaller boards).
FEED_VERTEX = 116


def light(mat, P, N, tod, weather, outside=False, occlusion=None):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    if mat == "jumbo_tron":
        out = np.zeros((len(P), 4), np.uint8)
        out[:, :3] = FEED_VERTEX
        out[:, 3] = 255
        return out
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    out_side = mat in OUTSIDE
    if mat.startswith("LIGHT_") and tod == "n":
        f = np.full(n, 1.0)
        base = 255
    elif not out_side:
        f = np.full(n, INSIDE_LIGHT)                    # the bowl under the roof: the stadium's own light
    elif tod == "n":
        f = np.full(n, 1.0)
    else:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        nd = np.clip(math.np_matmul(N, s), 0, 1)
        f = (0.76 + 0.26 * nd) if tod == "d" else (0.64 + 0.45 * nd)
    tint = TINT[tod] if out_side or tod != "n" else (1.0, 1.0, 1.0)
    if weather in OVERCAST and out_side:
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat in ("att_roof_under", "att_panels") and tod == "n":
        # the membrane at night: no daylight through it, lit from below by the bowl (the night photos: a pale grey
        # underside over the lit bowl)
        out[:, 0] = 118; out[:, 1] = 122; out[:, 2] = 132
    if mat == "att_facade" and tod == "n":
        # the glass at night: lit from within, warm at the concourses (the 2009 night photo on Commons)
        k = np.clip((P[:, 1] - GRADE) / 30.0, 0, 1)
        out[:, 0] = np.clip(236 - 70 * k, 0, 255); out[:, 1] = np.clip(226 - 70 * k, 0, 255); out[:, 2] = np.clip(206 - 50 * k, 0, 255)
    if mat in ("LIGHT_att_endglass", "LIGHT_att_window") and tod == "n":
        out[:, 0] = 70; out[:, 1] = 84; out[:, 2] = 120            # the glass ends dark by night (outside is dark)
    return out


def _rgba(path):
    path = official.resolve_path(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGBA"))


def _textures(venue, tod, weather):
    art = ART_DIR
    keys = list(dict.fromkeys(k for k, _c in MATERIALS.values() if not k.startswith("env_")))   # deterministic order
    out = {key: _rgba(art / f"{key}.png") for key in keys}
    out.update(env.textures(venue, tod, weather))
    return out


def adjust_digits(shape, sc, model):
    """The score and clock digits over each end screen of the board, on the housing's black end panel (the game's own
    digits: two strips, one per end); the play clocks onto the end walls."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    q = model.p["board"]
    strips = []
    for sz in (1.0, -1.0):
        face = np.array([0.0, 0.0, sz])
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        centre = np.array([0.0, q["bottom"] + q["end_h"] + 1.5, sz * (q["side_w"] / 2 + 0.6 + q["cube"] + 0.08)])
        strips.append(dict(centre=centre, right=right))
    counters = {}
    for sm_ in shape.submeshes:
        mname = sc.materials[sm_.material].name
        idx = sorted({i for _m, ix in sb.decode_words(sm_.words) for i in ix})
        quads = [idx[k:k + 4] for k in range(0, len(idx) - 3, 4)]
        for quad in quads:
            n = counters.get(mname, 0)
            counters[mname] = n + 1
            if mname.startswith("digit_playclock"):
                zs = 1 if n % 2 == 0 else -1
                side = -1 if mname.endswith("_L") else 1
                wall_z = model.p["loop"]["zn"] if zs > 0 else model.p["loop"]["zs"]
                centre = np.array([-side * 0.48 * zs, 2.6, zs * (wall_z + model.p["suites"]["band_d"] - 0.28)])
                sm._place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.42, 0.62)
            else:
                s_ = strips[n % 2]
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                centre = s_["centre"] + s_["right"] * (-6.5 + slot * 1.3)
                sm._place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), 0.62, 0.95)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def flare_points(model):
    """The four flare markers: over the light ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT (300 m)
    up. The game draws a lens flare at every flare marker in view and xemu draws it through the canopy; the markers
    also place the night player shadows. u6's lab 5 (2026-09-24, PROVED IN GAME at SoFi): 300 m up, no flare discs in
    the flyover and short night shadows under the feet. Out of every AT&T Stadium shot too (test: Cameras)."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], sm.FLARE_HEIGHT, best[2]))
    return out


#: the field-level sponsor cloths: job u4's reviewed 2026 league sheet (``nfl2k5_modern_venues_2026.LEAGUE_ART``: the
#: eight defunct 2004 cloths as 2026 league type; Riddell, Gatorade and NFL.com kept) over the retail texture, carried
#: to each bundle's weather from the dry bundle as u4 carries it. The 2026 venue art cedes s07 to AT&T Stadium, so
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


#: How many colours a texture keeps. The stadium packs with matches only (no entropy coding), so a flat surface with few
#: tones costs a fraction of the same picture with grain, at the same size in memory.
TEXTURE_COLOURS = {"att_wall": 16, "att_concrete": 12, "att_plaza": 12, "att_stone": 12, "att_facade": 16, "att_roof_top": 8,
                   "att_roof_under": 16, "att_panels": 8, "att_seat_front": 12, "att_seat_mid": 12, "att_seat_back": 12, "att_honor": 12,
                   "att_dark": 8, "att_black": 8, "att_canopy": 8, "att_truss": 8, "att_leg": 8, "att_endglass_out": 12, "att_vent": 6, "att_glassband": 8, "att_board_under": 12,
                   "LIGHT_att_suite": 24, "LIGHT_att_window": 12, "LIGHT_att_endglass": 16, "LIGHT_att_screen": 16, "LIGHT_att_globe": 16,
                   "LIGHT_att_stadium": 8, "LIGHT_att_ford": 16, "LIGHT_att_pepsi": 24, "LIGHT_att_ribbon": 48, "LIGHT_att_red": 32}


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The AT&T Stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "att_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "att_digits", tmpl_shape)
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
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its stadium scene replaced by the AT&T Stadium model and its intro
    cameras rewritten when ``cameras`` gives the shots (s07 has no cityscape, as SoFi's s23). The stretch from the
    stadium chunk to the end of the cameras keeps its length, so the bundle keeps its size."""
    ml = sm._ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    sb.require("cityscape" not in scenes, f"{filename}: s07 carries no cityscape; this bundle does")
    cam_chunk, cam_dec = mm._cameras_chunk(retail_bundle)
    sb.require(cam_chunk.offset == st.offset + 32 + st.stored_size, "intro cameras do not follow the stadium chunk")
    start = st.offset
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
    room = end - start - len(cam_out) - 32
    room -= room % 16
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, sm._chunk_span(retail_bundle, st), stored=room)
    stretch = chunk + cam_out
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
                     markers=len(sc.markers), stretch=[start, end], retail_system=st.system_bytes,
                     retail_video=st.video_bytes, vertices=sum(s.vertex_count for s in sc.shapes))


# ------------------------------------------------------------------------------------------------ the field

#: The field (Hellas Matrix turf, Wikipedia "AT&T Stadium"): the retail s07 field is turf, one flat colour quad between
#: the goal lines. The model paints the turf's light and dark 5-yard bands (u runs along the field once the quad's UVs
#: are remapped, in place), the turf outside the field of play, clears the retail TEXAS STADIUM marks, and lays the
#: Cowboys' 2026 end zones and midfield from the league project's art (u4's DAL folder: blue end zones with the silver
#: COWBOYS wordmark, the navy star at midfield), composited over clean turf. The surface word stays turf.
FIELD_ART = ART_DIR / "field"
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
STADIUM_LOGO = "Stadium_logo"
ENDZONE_TEXTURES = ("endzone_N_L", "endzone_N_M", "endzone_N_R")
#: the art root's keys: the north end's panels (endzone_N_*), the south end's (endzone_S_*, optional: the league project's
#: 2026 end-line stencils differ by end, k2 from the week 2 photos: IT TAKES ALL OF US north (photo 025), CHOOSE LOVE
#: south (photo 019)) and the midfield mark. The art keys name the real ends (north is +z here), not the retail
#: materials: the retail field lays its endzone_N_* panels at the south end (-z) and its endzone_S_* panels at the
#: north, both on the same three textures (PROVED OFFLINE from the nine retail fields), so ``paint_field`` places each
#: end's art by the panels' positions.
SOUTH_ENDZONE = ("endzone_S_L", "endzone_S_M", "endzone_S_R")
TEAM_FIELD = ("endzone_N_L", "endzone_N_M", "endzone_N_R", "center_logo", "numbers") + SOUTH_ENDZONE


def _weather_look(rgba, weather):
    """The picture as it is, in every weather: AT&T Stadium's roof is closed on game day, so neither rain nor snow reaches
    the field (b81; the rain and snow files used to tint it)."""
    return np.clip(rgba.astype(np.float32), 0, 255).astype(np.uint8)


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
    """{material: RGBA} of the Cowboys' field art in a league art root (``<root>/<team dir>/venue`` for prefix s07), or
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
    """The AT&T Stadium field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "att_grass.png")
    outside = _rgba(FIELD_ART / "att_grass_outside.png")
    for mat, art in ((GRASS_MATERIAL, grass), (OUTSIDE_MATERIAL, outside)):
        row = rows[mat]
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, _weather_look(a, weather), maximum=cap)
    clean = np.array(np.median(grass.reshape(-1, 4), axis=0), np.float32)

    def over_grass(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    # the retail field's TEXAS STADIUM marks by the sidelines at midfield: the 2026 field has none (the Dec 2025 and 2026
    # photos), so their texture is cleared (transparent: the overlay draws nothing)
    if STADIUM_LOGO in rows:
        row = rows[STADIUM_LOGO]
        ml.write_p8(out, system, row, np.zeros((int(row["height"]), int(row["width"]), 4), np.uint8), maximum=cap)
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

#: The components each retail s07 intro camera's channel carries (PROVED OFFLINE from the retail s07dd and s07ns intro
#: cameras, the same pattern as SoFi's s23): cameras 1, 3 and 5 carry every component; camera 2 only y, z and pitch (it
#: plays on x = 0 looking along -z); camera 4 all but x (it plays on x = 0). A component a channel lacks plays as 0.
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"y", "z", "pitch"}, {"x", "y", "z", "pitch", "yaw"},
                             {"y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the AT&T Stadium flyover, one shot per retail camera, each wanting 0 wherever its camera carries
#: nothing. 1: the exterior from the south-east plaza, the east glass wall under the arch; 2 (on the axis, looking west):
#: a crane rising in the east end zone toward the board; 3: the board from over the west end, panning; 4 (on the
#: axis): the approach from the east over the arches onto the dome; 5: field level in the west end zone, turning onto the
#: east end's glass wall, the Party Pass decks and the board.
_EXTERIOR = dict(eye=(170.0, 62.0, 250.0), target=(0.0, 40.0, 70.0), fov=36.0, rates=dict(x=-2.0, yaw=0.6))
_CRANE = dict(eye=(0.0, 22.0, 104.0), target=(0.0, 36.0, -20.0), fov=48.0, rates=dict(y=1.0, pitch=0.3))
#: 3 (st2 lab 2 fix, 2026-09-27): pass 1's sweep past the sideline screen filled 57 to 65 percent of the picture with
#: the live feed, which draws the game's own frame, so the screen fed on itself (fly-029 to fly-034 solid white). The
#: shot now pans slowly across the board from over the west end at its top's height (the feed about 21 percent of the
#: picture, test: Cameras), the dome's roof over it.
_BOARD = dict(eye=(-52.0, 45.0, -78.0), target=(6.0, 34.0, 12.0), fov=48.0, rates=dict(yaw=-1.5))
_APPROACH = dict(eye=(0.0, 150.0, 430.0), target=(0.0, 60.0, 0.0), fov=38.0, rates=dict(y=-3.0, z=-14.0, pitch=-0.8))
_FIELD_EAST = dict(eye=(10.0, 3.0, -50.0), target=(0.0, 30.0, 140.0), fov=44.0, rates=dict(yaw=2.5))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
ATT_MOVES = [
    dict(at=4, x=5, y=5, z=5, pitch=-2, yaw=-2),
    dict(at=4, pitch=2.8),
    dict(at=4, yaw=4),
    dict(at=4, yaw=-5),
    dict(at=4, yaw=4),
]
ATT_SHOTS = mm.with_moves([_EXTERIOR, _CRANE, _BOARD, _APPROACH, _FIELD_EAST], ATT_MOVES)


def att_shots():
    out = []
    for s, present in zip(ATT_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=att_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s07 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s07 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the AT&T Stadium stretch: from the stadium chunk to the end of the intro cameras."""
    ml = sm._ml()
    scenes = ml.bundle_scenes(bundle)
    cam, _dec = mm._cameras_chunk(bundle)
    return scenes["stadium"].offset, cam.offset + 32 + cam.stored_size


def build_all(source, *, workers=None, progress=None, names=None):
    """{name: (retail bundle, model bundle, info)} for the nine bundles (or ``names``), compiled in parallel."""
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)]) for n in (names or VARIANTS)],
                                         workers=workers,
                                         progress=progress, label="AT&T Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field span

#: the field's palette ladder (the team's end zones and midfield mark compress worse than the retail turf)
#: the field's fitting ladder (u6's): the marks at full detail down to 64 colours, then at half detail from 256 colours
#: down, then full detail at the fewest colours. The snow fields have the smallest spans (s03ds: 91,968 bytes), and the
#: two ends' own end-line stencils (k2, 2026-09-25) cost a little more than one shared end zone.
FIELD_LADDER = ([(False, c) for c in (256, 128, 96, 64)] + [(True, c) for c in (256, 128, 96, 64, 48, 32)]
                + [(False, c) for c in (48, 32)])
#: the first pass tries only rungs estimated under 0.93 of the span (measured 2026-09-25: s03dd's full 256 at 0.947
#: missed, its 128 at 0.888 fit; s03ds's full 128 at 1.014 came out 1.095, its half-detail 64 at 0.888 fit)
FIELD_SKIP_FIRST = 0.93


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle: the AT&T Stadium field, graded by Modern colour when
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
    # two passes: first the rungs the estimate gives a real chance (st's Highmark fields' VC-LZ streams ran 6 to 10 percent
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
    raise sb.ScneBuildError(f"{name}: the AT&T Stadium field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_att_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_att_receipt/v1"
BUILD_CAPTION = "AT&T Stadium for the Cowboys (experimental)"
HELP_TEXT = (
    "The Dallas Cowboys' AT&T Stadium (opened 2009), built as a new model for Cowboys home games in every time of day: the "
    "bowl with its club and suite levels and the tall upper deck, the Party Pass decks and the glass end walls, the "
    "centre-hung board over midfield with the live feed on its four screens, the dome closed over the field with its "
    "two arches, the glass facade and the site, and a new pregame flyover with exterior passes. The field is turf in "
    "5-yard bands with the 2026 venue art's Cowboys end zones and midfield when that option is on. The row reads AT&T "
    "Stadium, Arlington, TX; the roof stays closed (no rain or snow falls, as retail). The 2026 venue art leaves the "
    "Cowboys' packages to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "AT&T Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported AT&T Stadium pins schema")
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
    """retail / applied / foreign for the AT&T Stadium stretch of one of the nine bundles."""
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
    return Path(str(source) + ".att.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported AT&T Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s07 row."""
    from . import nfl2k5_att_venue as hv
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
    sb.require(state == ("applied" if enabled else "retail"), f"AT&T Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_att")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already AT&T Stadium)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Cowboys stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=att_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_att")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s07 to it): the AT&T Stadium field, stadium
    and cameras of the nine bundles, and the s07 row. The retail bundles come from ``retail_source``; the image's own
    bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the field is
    composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour still
    recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Cowboys end zones and midfield go onto the new
    field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_att_venue as hv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries AT&T Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"AT&T Stadium needs retail Cowboys packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="AT&T Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the AT&T Stadium bundle changed size")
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
        new_colour["att"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after AT&T Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"AT&T Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("AT&T Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_att_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the AT&T Stadium stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st2-att.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST_HIGHMARK_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
