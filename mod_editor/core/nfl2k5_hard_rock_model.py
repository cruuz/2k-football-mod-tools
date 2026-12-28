"""Hard Rock Stadium model (experimental): the Miami Dolphins' Hard Rock Stadium (Miami Gardens, opened 1987 as Joe
Robbie Stadium; the 2015 to 2016 modernization by HOK with Thornton Tomasetti, the shade canopy on its four spires) built
as the stadium scene of venue record s14 (retail Pro Player Stadium), all nine bundles (day, afternoon, night; dry, rain,
snow).

Job st2 (2026-09-28, tier 1 of the renovations plan), on u5's builder, u6's SoFi methods and st's Highmark, AT&T, Levi's,
Allegiant and Mercedes-Benz models. References (the Wikipedia article, the Dolphins' 2016 modernization sheet, Structure
magazine, OpenStreetMap, the retail s14 scene, the Commons photos 2016 to 2026) are cited in the st2 report. The scene:

* the aqua bowl measured on three solved pictures of January 2026 (b81): the 100 level from the field wall, the 200 level's
  five rows over it, the suites' dark band with the LED ring, and the 300 level's four straight decks with the honor roll on
  their front, low corners between them and open sky under the canopy; crowd billboards in the retail convention, cut at
  every aisle (u6's method); the corner tunnels; the club's word mark and dolphin on the wall;
* the shade canopy over the seats: the white TPO roof on its white steel, the translucent ETFE ring round the opening
  over the field, the opening's edge truss with the lamps under it and the arches over its long sides, the four white
  spires 357 ft over the ground with their sixty-four cables, and the eight super columns under the corners;
* the four corner boards (112 x 50 ft each) on the ``jumbo_tron`` material the game draws its live feed into (a crop of
  the feed at the picture's own aspect, never stretched, at the loop gain of about 1), each between two stat panels, the
  game's digits on the south-west board's, AutoNation's or Heineken's strip under each;
* the white concrete building under the canopy with its spiral ramps at the corners, the round Hard Rock Stadium sign over both
  ends of the opening and on the four sides outside;
* outside the plaza, the shared environment kit (nfl2k5_stadium_environment, st3): the lots with their cars, the
  roads, parks, water, trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes (moved onto the corner board's stat panels), the markers and the
  materials the executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x the north sideline toward bearing 31.4 degrees and -x the south sideline, the
Dolphins', where every retail stadium keeps the home sideline props; y up from the field; z along, +z the east end zone
toward bearing 121.4 degrees: OpenStreetMap's pitch) and centimetres in the game. The row keeps its open-air word (the
canopy leaves the field open). EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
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

OWNER = "nfl2k5_hard_rock_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_hard_rock_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s14"
VENUES = (VENUE,)
#: the plazas and the concourse gates sit above the field, which lies below the surrounding grade (DESIGN from the
#: the plazas over the field (DESIGN: the 2020 aerials show the building on a podium a little over the lots)
GRADE = 3.0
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


def plan_loop4(xe, xw, zs, zn, R, step=7.0, corner_steps=9):
    """The field-wall line: a rounded rectangle with its four straights at x = +xe (east), x = -xw (west), z = +zs (south)
    and z = -zn (north), corner radius R, counter-clockwise from above (+y), starting on the east straight level with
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

    line((xe, 0.0), (xe, zs - R), (1, 0))
    arc(xe - R, zs - R, 0.0, math.pi / 2)
    line((xe - R, zs), (-xw + R, zs), (0, 1))
    arc(-xw + R, zs - R, math.pi / 2, math.pi)
    line((-xw, zs - R), (-xw, -zn + R), (-1, 0))
    arc(-xw + R, -zn + R, math.pi, 1.5 * math.pi)
    line((-xw + R, -zn), (xe - R, -zn), (0, -1))
    arc(xe - R, -zn + R, 1.5 * math.pi, 2 * math.pi)
    line((xe, -zn + R), (xe, 0.0), (1, 0))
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


def _ring_points(rows):
    """LoopPoints along (x, z, nx, nz) rows, with their arc length and side weights."""
    pts, s, prev = [], 0.0, None

    def w(v):
        v = abs(v)
        return 1.0 if v > 0.999 else math.pow(float(np.clip((v - 0.55) / 0.4, 0, 1)), 2)

    for x, z, nx, nz in rows:
        s += 0.0 if prev is None else math.dist(prev, (x, z))
        prev = (x, z)
        lp = LoopPoint(x, z, nx, nz, s, w(nx), w(nz))
        lp.w = side_weights(nx, nz)
        pts.append(lp)
    return pts


def bowl_rays(hx, hz, R):
    """(the field-wall loop, the aisles' arc lengths): one point at every measured aisle, the rays between them in the corners,
    counter-clockwise from the middle of the +x side."""
    quarter = [(hx, z, 1.0, 0.0, z in SIDE_AISLES) for z in (0.0,) + SIDE_AISLES[:4]] + [(hx, COVER_Z, 1.0, 0.0, True), (hx, hz - R, 1.0, 0.0, False)]
    for a in CORNER_RAYS:
        c, d = math.cos(math.radians(a)), math.sin(math.radians(a))
        quarter.append((hx - R + R * c, hz - R + R * d, c, d, a in CORNER_AISLES))
    quarter += [(hx - R, hz, 0.0, 1.0, False)] + [(x, hz, 0.0, 1.0, True) for x in reversed(END_AISLES[:3])]
    half = quarter + [(-x, z, -nx, nz, f) for x, z, nx, nz, f in reversed(quarter)]
    full = half[:-1] + [(x, -z, nx, -nz, f) for x, z, nx, nz, f in reversed(half)]
    pts = _ring_points([row[:4] for row in full])
    return pts, [lp.s for lp, row in zip(pts, full) if row[4]]


# ------------------------------------------------------------------------------------------------ parameters

#: b81: measured on three solved pictures of 2026-01-19 (Commons, the College Football Playoff final; the press box, the end
#: zone, the sideline; PROVED OFFLINE, most points within 1 m on two of them). E is the +x side (the north sideline), W the -x
#: side (the Dolphins'), S the +z end (east), N the -z end (west). The wall line still clears the retail s14 sideline props
#: (x +-45.4, z +-61.7). The aisles stand 12.35 m apart, straight out from the field: +-6.2, 18.5, 30.9 and 43.2 m.
#: where the corner tunnels' covers begin: the rows before it stay full
COVER_Z = 52.7
SIDE_AISLES = (6.2, 18.5, 30.9, 43.2, 55.6)
END_AISLES = (6.2, 18.45, 30.85, 43.2)
#: the corners' rays (degrees from the sideline's outward line) and the ones that are aisles
CORNER_RAYS, CORNER_AISLES = (18.0, 31.5, 45.0, 58.5, 72.0), (18.0, 45.0, 72.0)
PARAMS = dict(
    loop=dict(xe=46.5, xw=46.5, zs=62.8, zn=62.8, R=7.0),
    wall=dict(height=1.9),
    #: the 100 level (its last rows run under the 200 level), the 200 level's five rows
    sides=dict({k: dict(low_d0=d0, low_y0=1.95, low_rows=31, low_tread=tr, low_rise0=0.18, low_rise1=0.38, t2_over=3.0,
                        t2_rows=5, t2_rise=0.405) for k, d0, tr in (("W", 0.6, 0.862), ("E", 0.6, 0.862), ("N", 0.5, 0.765), ("S", 0.5, 0.765))}),
    #: behind the 200 level: the suites' glass, the LED ring round the whole bowl, the dark soffit under the 300 level
    band=dict(glass=17.15, led0=17.2, led1=18.48, top=20.65),
    #: the 300 level: four straight decks (the front line's distance from the middle, half length, rows) and between them the low
    #: corners, open to the sky over a standing terrace
    upper=dict(side_x=76.0, side_half=67.9, end_z=88.0, end_half=55.6, y0=20.6, y1=21.6, first=22.05, tread=0.84,
               side_rows=25, side_rise=0.51, end_rows=23, end_rise=0.55, back_wall=1.55, corner_rows=8, corner_rise=0.50,
               corner=((75.2, 75.0), (71.0, 82.0), (63.0, 86.9))),
    tier=dict(tread=0.84, fascia_h=1.0, gap=0.40),
    rim=dict(back_wall=2.4, walk=4.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    sections=dict(straight_m=14.0, corner=3),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the shade canopy (the Dolphins' 2016 modernization sheet, SOURCED: about 626,000 sq ft, 530,000 of white TPO
    #: membrane and 94,000 of translucent ETFE "immediately adjacent to the ocular over the field"; the four spires "rise
    #: an additional 200 feet above the roof surface achieving a total height of 357 feet from the ground"). Pass 2: the
    #: plan from the Esri World Imagery orthophoto (reference only; roof features centred on their own centre to remove
    #: the relief displacement, INFERRED +-3 m): the outline 219 x 281 m, the ETFE ring's outer edge 109 x 165 m, the
    #: opening 88 x 126 m, the spires at x +-80, z +-96. The heights on the solved 2026 press-box pose (PROVED OFFLINE,
    #: 1.3 px on eight field-line points) with that plan: the lamps under the opening's edge truss at 36.5 to 38.2 m, the
    #: truss's top 46.9 m, the arches over it to about 57 m, their feet 45 m either side of the long sides' middle; the
    #: roof's surface 157 ft over the ground (SOURCED, the ground taken as the field); the underside rising from the
    #: truss to the outline (DESIGN between the measured truss and the upper deck's top rows). Heights over the field.
    #: Photo fit. Separate the outer soffit, film and lower chords. The end overhang
    #: and the film boundary are estimates from the three interior sight lines.
    canopy=dict(hx=110.0, hz=135.0, r=1.0, ex=55.0, ez=72.0, er=1.5, ox=41.0, oz=68.2, orr=1.0, n=1,
                top=47.9, top_etfe=50.5, truss_top=51.1, under_out=47.55, under_etfe=49.65, truss_bottom=46.3,
                arch=9.35, arch_depth=0.46, arch_long=45.0, arch_short=30.0, rise_t=1.0),
    #: the four spires (SOURCED: 357 ft over the ground) at the orthophoto's mast circles (INFERRED; the press-box pose's
    #: ray through the north-east tip at that height lands 7 m further out), each on its
    #: transfer truss over a corner; the 64 cables (Structure magazine: "sixty-four locked coil steel cables, up to 300
    #: feet in length"), sixteen per spire; the eight super columns (SOURCED count) in pairs outside each corner (DESIGN
    #: places)
    masts=dict(x=84.0, z=96.0, top=108.8, r0=2.35, r1=0.29, sides=8, cables=16, col=((104.5, 67.5), (54.5, 114.5)),
               col_w=3.6),
    #: the four corner boards (the modernization sheet: "four 1,472-inch screens in each corner of the stadium for a total
    #: of 22,400 sq. ft.": 5,600 sq ft and a 122.7 ft diagonal each, so about 112 x 50 ft), hung from the canopy over the
    #: bowl's corners: pass 2 fits two of them on the solved press-box pose as mirror images (PROVED OFFLINE, 2.9 px on
    #: eight corners): centres at x +-65.6, z +-77.9, 28.3 to 43.5 m, turned 6.8 degrees off the field's centre (the
    #: bottom set 0.3 m lower so the tops clear the canopy's underside)
    boards=dict(x=65.6, z=77.9, w=34.1, h=15.2, bottom=28.55, depth=2.0, feed=0.66, yaw=-6.8),
    #: the building's walls under the canopy and the spiral ramps at its corners (the 2020 aerials, DESIGN sizes)
    #: b81 (SOURCED: Commons 2020-01-27, 2020-02-02 and 2026-01-19, the outside from the air and the ground): behind every deck its
    #: raked underside, the open concourses under it, a slab and the long box with fins in the middle of the side; open
    #: corners with the round ramps; the sign on a hanging chord between the piers
    facade=dict(rake=13.0, rake_y=21.0, slab_y=14.0, slab_out=5.0, box_y=6.6, box=0.62, ramp_r=15.0, ramp_h=12.5, ramp=(97.0, 106.0),
                chord_y=44.0, chord_sag=33.4, sign_y=36.9),
    lights=dict(every=10, w=7.1, h=1.58, drop=2.85),
)


def _side_blend(lp, key, p):
    return sum(lp.w[s] * p["sides"][s][key] for s in "WENS")


def rounded_rect(hx, hz, r, n):
    """[(x, z)] counter-clockwise round a rectangle of half sides ``hx``, ``hz`` with corners of radius ``r``, ``n`` + 1
    points per corner (the straight sides run between them), the corners in the order +x+z, -x+z, -x-z, +x-z."""
    pts = []
    for sx, sz, a0 in ((1, 1, 0.0), (-1, 1, 90.0), (-1, -1, 180.0), (1, -1, 270.0)):
        cx, cz = sx * (hx - r), sz * (hz - r)
        for k in range(n + 1):
            a = math.radians(a0 + 90.0 * k / n)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


# ------------------------------------------------------------------------------------------------ the model

class HardRock(sm.SoFi):
    SECTORS = 12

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
        self.loop, self.aisles = bowl_rays(q["xe"], q["zs"], q["R"])
        self._fans = self._corner_fans()
        self.meshes = {}
        self.markers = {}

    # The first runs of the corner stairs splay out from the tunnel.
    # (base shift x/z, initial angle, raised first row). Fade the offset
    # before the overhang so the field wall and upper levels stay put.
    _FAN = {
        18.0: (0., 0.25, 10., 1.06),
        31.5: (-0.16, 0.32, 14., 1.56),
        45.0: (-0.40, 0.48, 18., 1.84),
        58.5: (-0.69, 0.40, 42., 1.87),
        72.0: (-1.04, 0.38, 67., 1.81),
    }

    def _corner_fans(self):
        fans = {}
        for lp in self.loop:
            if abs(lp.x) == self.p["loop"]["xe"] - self.p["loop"]["R"] and lp.nx == 0.:
                fans[lp] = (0., 0., 0., 0., 1.50)
            if not (lp.nx and lp.nz):
                continue
            angle = round(math.degrees(math.atan2(abs(lp.nz), abs(lp.nx))), 1)
            dx, dz, direction, lift = self._FAN[angle]
            a = math.radians(direction)
            fans[lp] = (dx, dz, math.cos(a) - abs(lp.nx), math.sin(a) - abs(lp.nz), lift)
        return fans

    def at(self, lp, d, y):
        x, y, z = super().at(lp, d, y)
        if lp in self._fans and 0. < d < 20.:
            dx, dz, tx, tz, _ = self._fans[lp]
            # Ease back into the radial aisles above the first flight.
            bend = min(4., max(0., d - 4.5))
            run = min(d, 4.5) + bend * (1. - bend / 8.)
            t = (20. - d) / (20. - run)
            x += math.copysign(t, lp.x) * (dx + run * tx)
            z += math.copysign(t, lp.z) * (dz + run * tz)
        return x, y, z

    def lanai_zone(self, lp):
        return False

    def lanai_glass(self, lp):
        return False

    def board_specs(self):
        """The four corner boards: centre (x, z), the unit vector along each board's width, its width, bottom and depth,
        and the unit vector its picture faces (toward the field's centre). Board 0 (the south-west corner) carries the
        game's digits."""
        q = self.p["boards"]
        out = []
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            c = (sx * q["x"], sz * q["z"])
            ang = math.atan2(-c[1], -c[0]) + math.radians(q.get("yaw", 0.0) * (1 if sx * sz > 0 else -1))
            f = np.array([math.cos(ang), math.sin(ang)])
            out.append(dict(c=c, along=(float(f[1]), float(-f[0])), face=(float(f[0]), float(f[1])), w=q["w"],
                            bottom=q["bottom"], depth=q["depth"], margin=1.0))
        return out

    # -- the canopy ---------------------------------------------------------------------------------------------------
    def canopy_ring(self, which):
        """The canopy's outline ("outer"), the ETFE ring's outer edge ("etfe") or the opening ("hole"), as
        rounded_rect points (the same count each, so rings join point for point)."""
        q = self.p["canopy"]
        hx, hz, r = {"outer": (q["hx"], q["hz"], q["r"]), "etfe": (q["ex"], q["ez"], q["er"]),
                     "hole": (q["ox"], q["oz"], q["orr"])}[which]
        return rounded_rect(hx, hz, r, q["n"])

    def _canopy_t(self, x, z):
        """How far (x, z) lies from the ETFE ring's edge (0) out to the outline (1), by the rectangles' sides."""
        q = self.p["canopy"]
        return min(1.0, max(0.0, (abs(x) - q["ex"]) / (q["hx"] - q["ex"]), (abs(z) - q["ez"]) / (q["hz"] - q["ez"])))

    def roof_height(self, x, z):
        """The canopy's underside over (x, z): rising from the opening's edge truss over the ETFE ring and on up to the
        outline."""
        q = self.p["canopy"]
        if abs(x) <= q["ex"] and abs(z) <= q["ez"]:
            return q["under_etfe"]
        return q["under_etfe"] + (q["under_out"] - q["under_etfe"]) * min(1.0, self._canopy_t(x, z) / q["rise_t"])

    def _reverse_faces(self, m, materials):
        """Reverse winding with a leading degenerate triangle. Both sides
        share the same vertices, diagonals and texture interpolation."""
        for mat in materials:
            for strip in list(m.groups[mat]):
                m.strip(mat, strip[:1] + strip)

    def _canopy(self):
        """The canopy: the white TPO roof on its white steel from the outline in to the ETFE ring, the translucent ETFE
        ring down to the opening's edge truss, the outer fascia, the lamps under the edge truss and the arches over the
        opening's four sides (the 2026 press-box and end zone views, the 2020 aerials, the orthophoto)."""
        q = self.p["canopy"]
        outer, etfe, hole = self.canopy_ring("outer"), self.canopy_ring("etfe"), self.canopy_ring("hole")
        close = lambda P: list(P) + [P[0]]  # noqa: E731
        O, E, H = close(outer), close(etfe), close(hole)
        pl = lambda x, z, s=24.0: (x / s, z / s)  # noqa: E731
        und = self.meshes.setdefault("hr_canopy_under", Mesh("hr_canopy_under"))
        # Local UVs run parallel to the purlins on each of the four roof faces.
        # The film is above the exposed structure, including on the camera side.
        for j, (a, b) in enumerate(zip(E, E[1:])):
            side = abs(a[0] - b[0]) < abs(a[1] - b[1])
            def uv(p, scale):
                x, z = p
                return (z / scale, x / scale) if side else (x / scale, z / scale)
            for mat, outer_ring, inner_ring, yo, yi, scale in (
                    ("hr_roof_under", O, E, q["under_out"], q["under_etfe"], 18.0),
                    ("hr_etfe", E, H, q["under_etfe"], q["truss_top"] - 0.45, 21.0)):
                # Keep clipped triangles local to their bay, even at grazing
                # angles looking up the long side of the stadium.
                segments = max(1, math.ceil(math.dist(a, b) / 20.0))
                corners = [np.linspace(r[j], r[j + 1], segments + 1) for r in (outer_ring, inner_ring)]
                first = len(und.P)
                und.grid(mat, [[(x, y, z) for x, z in pair] for pair, y in zip(corners, (yo, yi))],
                         [[uv(p, scale) for p in pair] for pair in corners], facing=down)
                if mat == "hr_etfe":
                    # Daylight transmitted through the film comes from above.
                    for k in range(first, len(und.N)):
                        und.N[k] = (0., 1., 0.)
        top = self.meshes.setdefault("hr_canopy_top", Mesh("hr_canopy_top"))
        top.grid("hr_roof_top", [[(x, q["top"], z) for x, z in O], [(x, q["top_etfe"], z) for x, z in E]],
                 [[pl(x, z, 18.0) for x, z in O], [pl(x, z, 18.0) for x, z in E]], facing=up)
        top.grid("hr_etfe", [[(x, q["top_etfe"], z) for x, z in E], [(x, q["truss_top"], z) for x, z in H]],
                 [[pl(x, z, 16.0) for x, z in E], [pl(x, z, 16.0) for x, z in H]], facing=up)
        # the outer fascia
        # Short fascia spans stay stable when clipped against the near plane.
        rim = [O[0]]
        for a, b in zip(O, O[1:]):
            n = max(1, math.ceil(math.dist(a, b) / 34.0))
            rim.extend(tuple(x + (y - x) * k / n for x, y in zip(a, b)) for k in range(1, n + 1))
        O = rim
        L = [0.0]
        for a, b in zip(O[:-1], O[1:]):
            L.append(L[-1] + math.dist(a, b))
        top.grid("hr_roof_edge", [[(x, q["under_out"], z) for x, z in O], [(x, q["top"], z) for x, z in O]],
                 [[(s / 12.0, 1.0) for s in L], [(s / 12.0, 0.0) for s in L]], facing=lambda p_: np.array([p_[0], 0.0, p_[2]]))
        tr = self.meshes.setdefault("hr_canopy_truss", Mesh("hr_canopy_truss"))
        def girder(a, b, low, high, material, repeat):
            # One sheet of open steel, with opposite winding for the reverse view.
            pts = [[(x, h, z) for (x, z), h in zip((a, b), pair)] for pair in (low, high)]
            u = math.dist(a, b) / repeat
            tr.grid(material, pts, [[(0, 1), (u, 1)], [(0, 0), (u, 0)]])
            strip = tr.groups[material][-1]
            tr.strip(material, strip[:1] + strip)

        bot, cap = q["truss_bottom"], q["truss_top"]
        for a, b in zip(H, H[1:]):
            lip = cap - 0.96 if abs(a[0] - b[0]) < 0.01 else bot
            girder(a, b, (lip, lip), (cap, cap), "hr_truss" if lip == bot else "hr_white", 27.0)
        for a, b in zip(E, E[1:]):
            long_side = abs(a[0] - b[0]) < 0.01
            girder(a, b, (bot - 0.6 if long_side else bot, ) * 2,
                   (q["top_etfe"],) * 2, "hr_truss" if long_side else "hr_web", 26.0)
        # Cantilevers below the translucent bays and the deep radial frames behind.
        for side in (True, False):
            front, edge, back = (q["ox"], q["ex"], q["hx"]) if side else (q["oz"], q["ez"], q["hz"])
            for sg in (-1, 1):
                def plan(d, t):
                    return (sg * d, t) if side else (t, sg * d)
                for t in range(-60 if side else -40, 61 if side else 41, 10):
                    girder(plan(front, t), plan(edge, t), (cap - 0.75 if side else bot, bot - 0.6),
                           (cap - 0.38, q["under_etfe"] + 0.1), "hr_truss", 18.0)
                    girder(plan(edge, t), plan(back, t), (43.1, 46.6), (q["under_etfe"] + 0.1, q["under_out"]), "hr_web", 28.0)
                for d, low in ((edge + 4, 42.1), (back - 22, 45.75)):
                    reach = 68 if side else 57
                    girder(plan(d, -reach), plan(d, reach), (low, low),
                           (43.45 if d == edge + 4 else self.roof_height(*plan(d, 0)),) * 2, "hr_web", 32.0)
        # The broad shaded outer soffit is deepest along the sidelines.
        for sg in (-1, 1):
            x = sg * q["hx"]
            span = q["hz"] - q["r"]
            cross = ((x, q["under_out"]), (x, 44.85), (sg * 89., 46.8), (sg * 89., 48.6))
            cuts = np.linspace(-span, span, 11)
            und.grid("hr_roof_under", [[(d, h, z) for z in cuts] for d, h in cross],
                     [[(z / 18., v) for z in cuts] for v in (0., 0.18, 1.35, 1.5)], facing=down)
            for z in (-span, span):
                und.quad("hr_soffit", (x, q["under_out"], z), (x, 44.85, z), (sg * 89., 46.8, z),
                         (sg * 89., q["under_out"], z), (0, 0), (0, 1), (2, 1), (2, 0))
        # the arches over the opening's four sides (bow-string lattices on the edge truss: the 2026 end zone and press-box
        # views show them over the ends and the sidelines)
        ar = self.meshes.setdefault("hr_canopy_arches", Mesh("hr_canopy_arches"))
        for axis, half, other, rise in (("z", q["arch_long"], q["ex"], q["arch"]), ("x", q["arch_short"], q["oz"], q["arch"] * 0.68)):
            ts = np.linspace(-half, half, 17 if axis == "z" else 11)
            for s_ in (1, -1):
                def pt(t, y):
                    return (s_ * other, y, float(t)) if axis == "z" else (float(t), y, s_ * other)
                spring = q["top_etfe"] if axis == "z" else q["truss_top"]
                lo = [pt(t, spring + rise * (1 - math.pow(t / half, 2))) for t in ts]
                hi = [(x, y + q["arch_depth"], z) for x, y, z in lo]
                base_ = [pt(t, spring) for t in ts]
                u = [(float(t) / 13.0, 1.0) for t in ts]
                u2 = [(float(t) / 13.0, 0.0) for t in ts]
                nrm = np.array([1.0, 0.0, 0.0]) if axis == "z" else np.array([0.0, 0.0, 1.0])
                ar.grid("hr_mast", [lo, hi], [[(0.5, 0.5)] * len(ts)] * 2, facing=lambda p_, f=nrm: f)
                ar.grid("hr_arch", [base_, lo], [u, u2], facing=lambda p_, f=nrm: f)
        self._reverse_faces(ar, ("hr_mast", "hr_arch"))
        self.light_points = []
        lm = self.meshes.setdefault("hr_lights", Mesh("hr_lights"))
        lamps = self.p["lights"]
        for side in (True, False):
            d = (q["ex"] if side else q["ez"]) + 4
            for sg in (-1, 1):
                along = np.array([0., 0., 1.]) if side else np.array([1., 0., 0.])
                out = np.array([sg, 0., 0.]) if side else np.array([0., 0., sg])
                for t in (range(-40, 41, int(lamps["every"])) if side else (-38, 38)):
                    ctr = out * d + along * t + np.array([0., 42.1 - lamps["drop"], 0.])
                    hw = along * (0.5 * lamps["w"])
                    hh = (np.array([0., 1., 0.]) - out * 0.46) * (0.5 * lamps["h"])
                    lm.quad("LIGHT_hr_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh,
                            (0, 1), (1.5, 1), (1.5, 0), (0, 0), facing=lambda p_: -out)
                    # Bottom visor and housing screen the emitters from behind.
                    lip = ctr - hh - out * 1.28
                    lm.quad("hr_roof_under", ctr - hh - hw, ctr - hh + hw, lip + hw, lip - hw,
                            (0, 1), (1, 1), (1, 0), (0, 0), facing=down)
                    head = ctr + np.array([0., lamps["drop"], 0.])
                    lm.quad("hr_web", ctr - hw, ctr + hw, head + hw, head - hw,
                            (0, 1), (0.6, 1), (0.6, 0), (0, 0), facing=lambda p_: -out)
                    self.light_points.append(tuple(ctr))

    def _masts(self):
        """The four spires from the canopy's top to 357 ft over the ground, the eight super columns under the canopy's
        corners and the sixteen cables from each spire's head to the canopy."""
        q, c = self.p["masts"], self.p["canopy"]
        G = GRADE
        m = self.meshes.setdefault("hr_masts", Mesh("hr_masts"))
        S = q["sides"]
        heads = []
        for sx in (1, -1):
            for sz in (1, -1):
                cx, cz = sx * q["x"], sz * q["z"]
                y0, y1 = self.roof_height(cx, cz) + 0.4, q["top"]
                ring = lambda y, r: [(cx + r * math.cos(2 * math.pi * k / S), y, cz + r * math.sin(2 * math.pi * k / S))  # noqa: E731
                                     for k in range(S + 1)]
                m.grid("hr_mast", [ring(y0, q["r0"]), ring(y1, q["r1"])],
                       [[(k / S, 1.0) for k in range(S + 1)], [(k / S, 0.0) for k in range(S + 1)]],
                       facing=lambda p_, cx=cx, cz=cz: np.array([p_[0] - cx, 0.0, p_[2] - cz]))
                heads.append((cx, cz))
        col = self.meshes.setdefault("hr_columns", Mesh("hr_columns"))
        hw = q["col_w"] / 2
        for (px, pz) in q["col"]:
            for sx in (1, -1):
                for sz in (1, -1):
                    cap = self.roof_height(px, pz) + 0.25
                    ctr = np.array([sx * px, (G + cap) / 2, sz * pz])
                    col.box("hr_column", ctr, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (hw, (cap - G) / 2, hw), uvscale=0.15)
        # the cables: from the head (the top 8 m of the spire) out to anchors on the canopy's top, half on the outline and
        # half on the ETFE ring's edge, the eight each side of the corner nearest the spire
        cb = self.meshes.setdefault("hr_cables", Mesh("hr_cables"))
        steps = np.linspace(4.0, 46.0, q["cables"] // 4)
        for (cx, cz) in heads:
            sx, sz = math.copysign(1.0, cx), math.copysign(1.0, cz)
            for hx, hz, lift in ((c["hx"] - 1.0, c["hz"] - 1.0, 0.0), (c["ex"], c["ez"], c["top_etfe"] - c["top"])):
                picks = [(sx * hx, sz * (hz - t)) for t in steps] + [(sx * (hx - t), sz * hz) for t in steps]
                for j, (ax, az) in enumerate(picks):
                    head = np.array([cx, q["top"] - 7.5 - 1.8 * (j % len(steps)) / max(1, len(steps) - 1), cz])
                    foot = np.array([ax, c["top"] + lift - 0.36, az])
                    v = foot - head
                    side = np.cross(v, (0.0, 1.0, 0.0)); side = side / max(1e-9, math.np_norm(side)) * 0.086
                    upv = np.cross(side, v); upv = upv / max(1e-9, math.np_norm(upv)) * 0.086
                    # Three shared edges give a closed, narrow cable from all angles.
                    ids = []
                    for off in (side, -0.5 * side + 0.866 * upv, -0.5 * side - 0.866 * upv):
                        n = off / math.np_norm(off)
                        ids.extend([cb.v(head + off, (0, 0), n), cb.v(foot + off, (0, 1), n)])
                    cb.strip("hr_cable", ids + ids[:2])

    def _boards(self, loop, secs):
        """The four corner boards under the canopy (board 0 with the game's digits on its left panel)."""
        q = self.p["boards"]
        m = self.meshes.setdefault("hr_boards", Mesh("hr_boards"))
        self.markers["jumbo"] = []
        self.board_frames = []
        for k, b in enumerate(self.board_specs()):
            (cx, cz), (fx, fz) = b["c"], b["face"]
            face = np.array([fx, 0.0, fz])
            c = np.array([cx, q["bottom"], cz]) - face * (q["depth"] / 2 + 0.05)
            self._board(m, c, face, q["w"], q["h"], feed=q["feed"], frames=self.board_frames, digits=k in (0, 2))
            # the sponsor's strip hung under the board (SOURCED: the 2026 Bears game, AutoNation and Heineken)
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            f0, half, v = c + face * (q["depth"] / 2 + 0.05), right * 11.7, (k % 2) * 0.5
            y1, y0 = np.array([0.0, -0.75, 0.0]), np.array([0.0, -3.85, 0.0])
            m.quad("LIGHT_hr_partners", f0 - half + y0, f0 + half + y0, f0 + half + y1, f0 - half + y1, (0, v + 0.5), (1, v + 0.5), (1, v), (0, v),
                   facing=lambda _p, f=face: f)
            rear = c - face * (q["depth"] / 2 + 0.05)
            wide, tall = right * (q["w"] / 2), np.array([0.0, q["h"], 0.0])
            m.quad("hr_soffit", rear + wide, rear - wide, rear - wide + tall, rear + wide + tall, (0, 1), (4, 1), (4, 0), (0, 0), facing=lambda _p, f=face: -f)
            # Black transfer truss and the narrow stair landing behind the screen.
            high = c + tall + np.array([0., 0.28, 0.])
            cap = high + np.array([0., 5.7, 0.])
            m.quad("hr_web", high - wide, high + wide, cap + wide, cap - wide,
                   (0, 1), (1.65, 1), (1.65, 0), (0, 0), facing=lambda _p: face)
            # Hangers continue into both the black case and the sponsor trim.
            for post in (-0.78, 0.78):
                hanger = f0 + half * post - face * 0.13
                arm = right * 0.16
                m.quad("hr_black", hanger - arm + y1 * 1.15, hanger + arm + y1 * 1.15, hanger + arm, hanger - arm,
                       (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _: face)
            back = f0 - face * 0.25
            m.quad("hr_black", back - half + y0, back + half + y0, back + half + y1, back - half + y1, (0, 1), (3, 1), (3, 0), (0, 0),
                   facing=lambda _p, f=face: -f)

    def _facade(self):
        """The outside under the canopy (SOURCED: the 2020 and 2026 pictures; the depths DESIGN): each deck's raked underside,
        the open concourses, the slab with the long finned box under it, the corners' back walls and their round ramps, the
        hanging chord that carries the sign on every side."""
        q, u, G = self.p["facade"], self.p["upper"], GRADE
        m = self.meshes.setdefault("hr_facade", Mesh("hr_facade"))
        Y = lambda y: np.array([0.0, y, 0.0])  # noqa: E731
        ends = {}
        for axis, dist, half, rows, rise in (("x", u["side_x"], u["side_half"], u["side_rows"], u["side_rise"]),
                                             ("z", u["end_z"], u["end_half"], u["end_rows"], u["end_rise"])):
            D, yt = dist + 0.4 + u["tread"] * rows + 1.3, u["first"] + rise * rows + u["back_wall"]
            for s_ in (1, -1):
                o = np.array([s_, 0.0, 0.0]) if axis == "x" else np.array([0.0, 0.0, s_])
                a = np.array([0.0, 0.0, 1.0]) if axis == "x" else np.array([1.0, 0.0, 0.0])
                P = lambda d, t, y: tuple(o * d + a * t + Y(y))  # noqa: E731
                out = lambda _p, o=o: o  # noqa: E731
                ts = (-half, half)
                U = [float(t) / 15.0 for t in ts]
                m.grid("hr_raker", [[P(D - q["rake"], t, q["rake_y"]) for t in ts],
                                    [P(D, t, yt - u["back_wall"]) for t in ts], [P(D, t, yt) for t in ts]],
                       [[(v, h) for v in U] for h in (1.0, 0.19, 0.0)],
                       facing=lambda _p, o=o: o - Y(0.8))
                m.grid("hr_facade", [[P(D - q["rake"], t, G - 0.5) for t in ts], [P(D - q["rake"], t, q["rake_y"]) for t in ts]],
                       [[(v, 1.0) for v in U], [(v, 0.0) for v in U]], facing=out)
                e, ys = D + q["slab_out"], q["slab_y"]
                m.grid("hr_concrete", [[P(D - q["rake"], t, ys) for t in ts], [P(e, t, ys) for t in ts]], [[(v, 0.0) for v in U], [(v, 1.0) for v in U]], facing=up)
                m.grid("hr_dark", [[P(D - q["rake"], t, ys - 1.0) for t in ts], [P(e, t, ys - 1.0) for t in ts]], [[(v, 0.0) for v in U], [(v, 1.0) for v in U]],
                       facing=down)
                m.grid("hr_white", [[P(e, t, ys - 1.0) for t in ts], [P(e, t, ys) for t in ts]], [[(v, 1.0) for v in U], [(v, 0.0) for v in U]], facing=out)
                h = half * q["box"]
                bx = (o * (e - 2.0) + Y((q["box_y"] + ys + 0.6) / 2), (a, (0, 1, 0), o), (h, (ys + 0.6 - q["box_y"]) / 2, 2.4))
                m.box("hr_white", *bx, uvscale=0.1, bottom=True)
                m.quad("LIGHT_hr_fins", P(e + 0.45, -h, q["box_y"] + 0.5), P(e + 0.45, h, q["box_y"] + 0.5), P(e + 0.45, h, ys + 0.1), P(e + 0.45, -h, ys + 0.1),
                       (0, 1), (round(h / 6.0), 1), (round(h / 6.0), 0), (0, 0), facing=out)
                for t in np.linspace(-half + 3.0, half - 3.0, 8):
                    m.box("hr_column", o * (e - 2.0) + a * float(t) + Y((G + ys - 0.8) / 2), (a, (0, 1, 0), o), (0.6, (ys - 0.8 - G) / 2, 0.6), uvscale=0.15)
                if axis == "x" and s_ < 0:
                    # Fountain elevation. Glazed lower bays below a curved metal
                    # screen, with the large display centred over the doors.
                    span = half * 0.79
                    for material, section, vs in (
                            ("hr_suite", ((0.65, 7.0), (0.65, 14.45)), (0.8, 0.)),
                            ("hr_white", ((0.65, 14.45), (1.1, 16.3), (1.1, 20.6), (-0.4, 23.4)),
                             (1., 0.8, 0.25, 0.))):
                        m.grid(material, [[P(e + d, t, y) for t in (-span, span)] for d, y in section],
                               [[(0, v), (14, v)] for v in vs], facing=out)
                        for side in (-span, span):
                            m.grid("hr_concrete", [[P(e + depth, side, y) for depth in (-5., d)] for d, y in section],
                                   [[(0, v), (1, v)] for v in vs], facing=lambda p_: a * side)
                    m.box("hr_dark", o * (e - 2.7) + Y(23.29), (a, (0, 1, 0), o), (span - 0.07, 0.11, 2.3))
                    m.box("hr_column", o * (e + 1.55) + Y(14.95), (a, (0, 1, 0), o), (15.9, 7.35, 0.84), bottom=True)
                    ctr = o * (e + 2.48) + Y(14.95)
                    hdir = np.cross(-o, Y(1.)) * 15.4
                    vdir = Y(6.85)
                    m.quad("hr_cover", ctr - hdir - vdir, ctr + hdir - vdir, ctr + hdir + vdir, ctr - hdir + vdir,
                           (0, 1), (1, 1), (1, 0), (0, 0), facing=out)
                    for t in (-48., -32., -16., 16., 32., 48.):
                        m.box("hr_column", o * (e - 3.9) + a * t + Y((G + 23.) / 2), (a, (0, 1, 0), o),
                              (0.37, (23. - G) / 2, 0.4))
                # the hanging chord with its posts and the sign
                reach = (self.p["masts"]["col"][0][1] if axis == "x" else self.p["masts"]["col"][1][0]) - 1.5
                cs = np.linspace(-reach, reach, 11)
                y_ = [q["chord_sag"] + (q["chord_y"] - q["chord_sag"]) * (t / reach) * (t / reach) for t in cs]
                roof = self.roof_height(*(o * (e + 1.0))[[0, 2]])
                m.grid("hr_mast", [[P(e + 1.0, t, y - 0.22) for t, y in zip(cs, y_)], [P(e + 1.0, t, y + 0.22) for t, y in zip(cs, y_)]], [[(0.5, 0.5)] * 11] * 2,
                       facing=lambda _p, f=o: f)
                m.grid("hr_arch", [[P(e + 1.0, t, y + 0.22) for t, y in zip(cs, y_)], [P(e + 1.0, t, roof) for t in cs]],
                       [[(float(t) / 12.8, 1.0) for t in cs], [(float(t) / 12.8, 0.0) for t in cs]], facing=lambda _p, f=o: f)
                for t in (-half, half):
                    ends[(axis, s_, 1 if t > 0 else -1)] = (P(D - q["rake"], t, 0.0), P(D, t, 0.0))
        self._reverse_faces(m, ("hr_mast", "hr_arch"))
        # the corners: the wall behind the low rows, joined to the sides' back walls; the round ramps before them
        back = 0.4 + u["tread"] * u["corner_rows"] + 1.3
        for sx in (1, -1):
            for sz in (1, -1):
                line, tops = [ends[("x", sx, sz)][0]], [q["rake_y"]]
                n = len(u["corner"]) + 1
                for i, (x, z) in enumerate(u["corner"]):
                    an = math.radians(90.0 * (i + 1) / n)
                    line.append((sx * (x + back * math.cos(an)), 0.0, sz * (z + back * math.sin(an))))
                    tops.append(u["first"] + u["corner_rise"] * u["corner_rows"] + 1.35)
                line.append(ends[("z", sz, sx)][0]); tops.append(q["rake_y"])
                L = [0.0]
                for a_, b_ in zip(line[:-1], line[1:]):
                    L.append(L[-1] + math.dist(a_, b_) / 15.0)
                m.grid("hr_facade", [[(x, G - 0.5, z) for x, _y, z in line], [(x, t, z) for (x, _y, z), t in zip(line, tops)]],
                       [[(v, 1.0) for v in L], [(v, 0.0) for v in L]], facing=lambda p_: np.array([p_[0], 0.0, p_[2]]))
        rp = self.meshes.setdefault("hr_ramps", Mesh("hr_ramps"))
        S = 16
        for sx in (1, -1):
            for sz in (1, -1):
                c0 = (sx * q["ramp"][0], sz * q["ramp"][1])
                ringp = lambda y: [(c0[0] + q["ramp_r"] * math.cos(2 * math.pi * j / S), y,  # noqa: E731
                                    c0[1] + q["ramp_r"] * math.sin(2 * math.pi * j / S)) for j in range(S + 1)]
                rp.grid("hr_ramp", [ringp(G - 0.5), ringp(G + q["ramp_h"])],
                        [[(j / 4.0, 1.0) for j in range(S + 1)], [(j / 4.0, 0.0) for j in range(S + 1)]],
                        facing=lambda p_, c0=c0: np.array([p_[0] - c0[0], 0.0, p_[2] - c0[1]]))
                rp.grid("hr_concrete", [ringp(G + q["ramp_h"]), [(c0[0], G + q["ramp_h"], c0[1])] * (S + 1)],
                        [[(0.0, 0.0)] * (S + 1), [(0.5, 0.5)] * (S + 1)], facing=up)

    # -- Allegiant's generic methods (copied; Hard Rock's own) ----------------------------------------------
    def board_hits(self, lp):
        """[(distance along the wall-line point's outward normal to a board's picture, that board)] for the boards the
        normal passes under: their seats must stay below them and the wall behind the top walk must stand behind them."""
        out = []
        for b in self.board_specs():
            (cx, cz), (ax, az) = b["c"], b["along"]
            den = lp.nx * (-az) - lp.nz * (-ax)
            if abs(den) < 1e-9:
                continue
            wx, wz = cx - lp.x, cz - lp.z
            t = (wx * (-az) - wz * (-ax)) / den
            u = (lp.nx * wz - lp.nz * wx) / den
            if t > 0 and abs(u) <= b["w"] / 2 + b["margin"]:
                out.append((t, b))
        return out

    def section(self, lp):
        p = self.p
        return self._stack(lambda key: _side_blend(lp, key, p), lp)

    def _stack(self, g, lp):
        """One ray's profile up to the 300 level: the 100 level, the 200 level over its last rows, the band behind them."""
        p, out = self.p, {}
        rows = int(round(g("low_rows")))
        d, y = g("low_d0"), g("low_y0")
        lower = [(d, y)]
        r0, r1 = g("low_rise0"), g("low_rise1")
        for i in range(rows):
            t = i / max(1, rows - 1)
            d += g("low_tread")
            y += r0 + (r1 - r0) * t * t
            lower.append((d, y))
        if lp in self._fans:
            lift = self._fans[lp][-1]
            lower = [(depth, h + lift * max(0., 1. - math.pow(i / 20., 1.6)))
                     for i, (depth, h) in enumerate(lower)]
        out["lower"] = lower
        fh, gap = p["tier"]["fascia_h"], p["tier"]["gap"]
        d2, y2 = lower[-1][0] - g("t2_over"), lower[-1][1] + 1.1
        out["ribbon"] = (d2, y2, y2 + fh)
        out["lower_back"] = (lower[-1][0], lower[-1][1], y2)
        out["soffit2"] = (d2, lower[-1][0], y2)
        d, y = d2 + 0.4, y2 + fh + gap
        t2 = [(d, y)]
        for _i in range(int(round(g("t2_rows")))):
            d += p["tier"]["tread"]
            y += g("t2_rise")
            t2.append((d, y))
        out["t2"] = t2
        q, db = p["band"], t2[-1][0] + 0.7
        out["band_floor"] = (t2[-1][0], db, t2[-1][1])
        out["band"] = (db, t2[-1][1], q["glass"])
        out["led"] = (db - 0.5, q["led0"], q["led1"])
        out["dark"] = (db, q["glass"], q["top"])
        return out

    # -- the 300 level ------------------------------------------------------------------------------------------------
    def upper_rays(self):
        """(the 300 level's front line as LoopPoints, its aisles, each point's rows as [(depth, y)] and whether it stands on one
        of the four straight decks): every point where a deck ends is there twice, once for the deck, once for the low corner."""
        q = self.p["upper"]
        A, B, Z, E = q["side_x"], q["side_half"], q["end_z"], q["end_half"]
        half = [(A, z, 1.0, 0.0, True, z != 0.0) for z in (0.0,) + SIDE_AISLES] + [(A, B, 1.0, 0.0, True, True)]
        cs = [(A, B)] + [tuple(c) for c in q["corner"]] + [(E, Z)]
        for i, (x, z) in enumerate(cs):
            a = math.radians(90.0 * i / (len(cs) - 1))
            half.append((x, z, math.cos(a), math.sin(a), False, i in (1, len(cs) - 2)))
        half += [(E, Z, 0.0, 1.0, True, True)] + [(x, Z, 0.0, 1.0, True, True) for x in reversed(END_AISLES)]
        full = half + [(-x, z, -nx, nz, d, a) for x, z, nx, nz, d, a in reversed(half)]
        full = full[:-1] + [(x, -z, nx, -nz, d, a) for x, z, nx, nz, d, a in reversed(full)]
        k = next(i for i, row in enumerate(full) if not row[4])          # the ring begins at a deck's end, not inside a section
        # The straight deck already ends at the first corner's coordinates.
        # Give both sides of this seam the same aisle clearance as the other three.
        full = full[k:-1] + full[:k]
        full[0] = full[0][:5] + (True,)
        pts = _ring_points([row[:4] for row in full])
        prof = []
        for _x, _z, nx, _nz, deck, _a in full:
            n, rise = ((q["side_rows"], q["side_rise"]) if abs(nx) > 0.5 else (q["end_rows"], q["end_rise"])) if deck else (
                q["corner_rows"], q["corner_rise"])
            prof.append([(0.4 + q["tread"] * k, q["first"] + rise * k) for k in range(n + 1)])
        return pts, [lp.s for lp, row in zip(pts, full) if row[5]], prof, [row[4] for row in full]

    def _upper(self):
        """The 300 level: the honor roll on its front, the four decks, their end walls, the low corners with the terrace under
        each board, the wall and walk behind the last row, and the end control booths."""
        q = self.p["upper"]
        pts, aisles, prof, deck = self.upper_rays()
        self.upper_points, self.upper_profiles = pts, prof
        keep = self.aisles, self.loop
        self.aisles, self.loop = aisles, pts
        n = len(pts)
        m = self.meshes.setdefault("hr_upper_front", Mesh("hr_upper_front"))
        m.grid("hr_dark", [[self.at(lp, 0.02, q["y0"]) for lp in pts], [self.at(lp, 6.0, q["y0"] - 0.1) for lp in pts]],
               [[(lp.s / 8.0, 0.0) for lp in pts], [(lp.s / 8.0, 0.7) for lp in pts]], facing=down)
        m.grid("hr_concrete", [[self.at(lp, 0.0, q["y1"]) for lp in pts], [self.at(lp, 0.4, q["first"]) for lp in pts]],
               [[(lp.s / 8.0, 0.0) for lp in pts], [(lp.s / 8.0, 0.1) for lp in pts]], facing=up_toward_field)
        i = 0
        runs = []
        while i < n - 1:
            j = i
            while j + 1 < n and deck[j + 1] == deck[i]:
                j += 1
            runs.append((i, j))
            i = j + 1
        for a, b in runs:
            lps, pr = pts[a:b + 1], prof[a:b + 1]
            v = 0.5 if deck[a] and abs(lps[0].nz) > 0.5 else 0.0            # the ends carry the second row of names
            s0, ls = lps[0].s, max(1e-6, lps[-1].s - lps[0].s)
            k = max(1, round(ls / 12.0)) / 4.0                             # whole names on every front, about 12 m each
            f = self.meshes["hr_upper_front"]
            f.grid("hr_honor", [[self.at(lp, 0.0, q["y0"]) for lp in lps], [self.at(lp, 0.0, q["y1"]) for lp in lps]],
                   [[((lp.s - s0) * k / ls, v + 0.5) for lp in lps], [((lp.s - s0) * k / ls, v) for lp in lps]], facing=toward_field)
            m = self.meshes.setdefault(f"hr_upper{a:02d}", Mesh(f"hr_upper{a:02d}"))
            if deck[a]:
                self._rows_surface(m, "hr_seat", lps, pr, 2)
                self._crowd(m, lps, [r[:5] for r in pr])
                crowd = self.p["crowd"]
                old = crowd["aisle"]
                crowd["aisle"] = max(2.85, old)
                try:
                    self._crowd(m, lps, [r[4:7] for r in pr])
                finally:
                    crowd["aisle"] = old
                self._crowd(m, lps, [r[6:] for r in pr])
                self._deck_ends(m, lps, pr)
            else:
                # the outer two of the corner's four parts are seats, the middle two the standing terrace under the board
                for lo, hi in ((0, 1), (len(lps) - 2, len(lps) - 1)):
                    self._rows_surface(m, "hr_seat", lps[lo:hi + 1], pr[lo:hi + 1], 2)
                    self._crowd(m, lps[lo:hi + 1], pr[lo:hi + 1])
                self._terrace(m, lps[1:-1], pr[1:-1])
            top = [x[-1] for x in pr]
            if not deck[a]:
                # Close the short landing behind the corner seats.
                for lo in (0, len(lps) - 2):
                    m.grid("hr_concrete", [[self.at(lp, d + extra, y)
                           for lp, (d, y) in zip(lps[lo:lo+2], top[lo:lo+2])] for extra in (0., 0.3)],
                           [[(0, 0), (1, 0)], [(0, 0.08), (1, 0.08)]], facing=up)
            wall = [(d + 0.3, y, y + (q["back_wall"] if deck[a] else 1.35)) for d, y in top]
            m.grid("hr_white", [[self.at(lp, d - (0.3 if deck[a] else 0.), y0) for lp, (d, y0, _y1) in zip(lps, wall)], [self.at(lp, d, y1) for lp, (d, _y0, y1) in zip(lps, wall)]],
                   [[(lp.s / 8, 0.3) for lp in lps], [(lp.s / 8, 0.0) for lp in lps]], facing=toward_field)
            m.grid("hr_concrete", [[self.at(lp, d, y1) for lp, (d, _y0, y1) in zip(lps, wall)],
                                   [self.at(lp, d + 1.0, y1) for lp, (d, _y0, y1) in zip(lps, wall)]],
                   [[(lp.s / 8, 0) for lp in lps], [(lp.s / 8, 1.0) for lp in lps]], facing=up)
        self.aisles, self.loop = keep
        self._struts()
        self._aisle_details(pts, prof, aisles, deck)

    def _aisle_details(self, pts, profiles, aisles, decks=None):
        """A recessed door at each straight aisle and guardrails on the radial stairs."""
        upper = decks is not None
        m = self.mesh("hr_upper_front" if upper else "hr_tunnels")
        for i, (lp, rows) in enumerate(zip(pts[:-1], profiles)):
            if lp.s not in aisles:
                continue
            normal = np.array([lp.nx, 0., lp.nz])
            along = np.array([-lp.nz, 0., lp.nx])
            if upper:
                if not decks[i] or i == 0 or not decks[i-1] or not decks[i+1]:
                    continue
            else:
                # The stair railing follows the same breakpoints as the risers.
                if abs(lp.z) >= 52.7 or (lp.x < 0 and abs(lp.z) >= 18.5):
                    start = 14 if abs(lp.z) == 52.7 else 0
                    stop = 18 if lp.x < 0 and 18.5 <= abs(lp.z) <= 52.7 else 22
                    if lp in self._fans:
                        # Low solid stair cheeks and tubular rails. Follow
                        # the seat-grid breaks through the changing slope.
                        ks = [0, 4, 8, 12, 16, 20, 24]
                        def edge(h):
                            return [self.at(lp, rows[k][0], rows[k][1] + h) for k in ks]
                        # Solid 14 cm wide cheek with a light coping.
                        offset = along * 0.07
                        foot, cap = np.array(edge(-0.10)), np.array(edge(0.32))
                        first = len(m.P)
                        m.grid("hr_concrete", [foot-offset, cap-offset, cap+offset, foot+offset],
                               [[(k / 6., v) for k in ks] for v in (0.72, 0.29, 0.21, 0.72)], facing=up)
                        for end in (0, len(ks)-1):
                            ids = [first + end + j * len(ks) for j in (0, 1, 3, 2)]
                            m.strip("hr_concrete", ids if end else [ids[1], ids[0], ids[3], ids[2]])
                        m.grid("hr_detail", [edge(0.32), edge(0.97)],
                               [[(k / 6., v) for k in ks] for v in (0.747, 0.505)])
                        strip = m.groups["hr_detail"][-1]
                        m.strip("hr_detail", strip[:1] + strip)
                    else:
                        ks = [start] + [k for k in (8, 16, stop) if k > start]
                        span = [[self.at(lp, rows[k][0], rows[k][1] + h) for k in ks] for h in (-0.06, 0.89)]
                        m.grid("hr_detail", span, [[(k / 7, v) for k in ks] for v in (0.747, 0.505)])
                if abs(lp.z) == 52.7 or (abs(lp.nx) > 0.01 and abs(lp.nz) > 0.01):
                    continue
                if lp.x < 0 and abs(lp.z) <= 18.5:
                    continue
            k = 5 if upper else 27
            d, h = rows[k]
            centre = np.array(self.at(lp, d + 0.29, h))
            width = 1.34 if upper else 1.24
            head = centre + np.array([0., 2.1 if upper else 2.38, 0.])
            m.quad("hr_detail", centre - along * width, centre + along * width, head + along * width, head - along * width,
                   (0, 0.48), (1, 0.48), (1, 0.005), (0, 0.005), facing=lambda p_: -normal)
            if upper:
                for sg in (-1, 1):
                    edge = along * width * sg
                    foot = np.array(self.at(lp, *rows[k-2])) + along * sg * 0.54
                    m.quad("hr_concrete", foot, centre + edge, head + edge, foot + np.array([0., 0.55, 0.]),
                           (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: -along * sg)


    def _deck_ends(self, m, lps, pr):
        """The two concrete walls at a deck's ends, from the low corner's level up to its rows."""
        base = self.p["upper"]["y0"]
        for lp, rows, s_ in ((lps[0], pr[0], -1.0), (lps[-1], pr[-1], 1.0)):
            along = np.array([-lp.nz, 0.0, lp.nx]) * s_
            hi = [self.at(lp, d, y + 0.35) for d, y in (rows[0], rows[-1])]
            hi.append(self.at(lp, rows[-1][0] + 0.3, rows[-1][1] + self.p["upper"]["back_wall"]))
            lo = [(x, base, z) for x, _y, z in hi]
            uv = [[(k / 3.0, 1.0) for k in range(len(hi))], [(k / 3.0, 0.0) for k in range(len(hi))]]
            m.grid("hr_concrete", [lo, hi], uv, facing=lambda _p: along)
            strip = m.groups["hr_concrete"][-1]
            m.strip("hr_concrete", strip[:1] + strip)

    def _terrace(self, m, lps, pr):
        """The standing terrace under a corner board: its floor, two rows of people at the rail, the dark bar wall behind it."""
        q = self.p["upper"]
        y, d1 = q["first"], pr[0][-1][0] + 0.3
        m.grid("hr_concrete", [[self.at(lp, 0.4, y) for lp in lps], [self.at(lp, d1, y) for lp in lps]],
               [[(lp.s / 8, 0) for lp in lps], [(lp.s / 8, 0.8) for lp in lps]], facing=up)
        m.grid("LIGHT_hr_concourse", [[self.at(lp, d1, y) for lp in lps], [self.at(lp, d1, pr[0][-1][1]) for lp in lps]],
               [[(lp.s / 8, 1.0) for lp in lps], [(lp.s / 8, 0.0) for lp in lps]], facing=toward_field)
        m.grid("hr_detail", [[self.at(lp, 0.41, h) for lp in lps] for h in (y, y + 1.03)],
               [[(lp.s / 5., v) for lp in lps] for v in (0.747, 0.505)], facing=toward_field)
        # Side walls close the triangular space between the flat
        # standing terrace and the adjacent raked sections.
        for lp, rows in ((lps[0], pr[0]), (lps[-1], pr[-1])):
            top = rows[-1][1]
            m.quad("hr_concrete", self.at(lp, 0.4, y), self.at(lp, d1, y),
                   self.at(lp, d1, top), self.at(lp, rows[-1][0], top),
                   (0, 1), (1, 1), (1, 0), (0.94, 0))
            strip = m.groups["hr_concrete"][-1]
            m.strip("hr_concrete", strip[:1] + strip)
        self._crowd(m, lps, [[(0.6, y), (1.6, y), (2.6, y)]] * len(lps), standing=True)

    def _struts(self):
        """End control booths. The vertical posts are part of the facade chord."""
        q = self.p["upper"]
        m = self.mesh("hr_struts")
        y = q["first"] + q["end_rise"] * q["end_rows"] + q["back_wall"]
        dist = q["end_z"] + 0.4 + q["tread"] * q["end_rows"] + 1.0
        along = np.array([1., 0., 0.])
        for sg in (-1, 1):
            out = np.array([0., 0., float(sg)])
            m.box("hr_white", out * (dist - 0.6) + np.array([0., y - 0.25, 0.]),
                  (along, (0, 1, 0), out), (6.1, 1.65, 1.65), bottom=True)
            centre = out * (dist - 2.32) + np.array([0., y + 0.13, 0.])
            dx, dy = along * 5.55, np.array([0., 0.82, 0.])
            m.quad("LIGHT_hr_glass", centre - dx - dy, centre + dx - dy, centre + dx + dy, centre - dx + dy,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p: -out)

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

    def mesh(self, name):
        if name.startswith("hr_bowl_"):
            name = getattr(self, "prefix", "hr_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    def aisle_u(self, s):
        """The seat texture's u: one repeat per section, 0 at every aisle, also in the section that closes the ring (the shared
        method stops at the last aisle and would smear the rows between it and the ring's start)."""
        A, L = self.aisles, self.loop[-1].s
        if A[0] > 0.0:
            A = [A[-1] - L] + A + [A[0] + L]
        return float(np.interp(s, A, np.arange(len(A), dtype=float)))

    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0):
        """u6's seating surface every ``seats.rows_per_grid`` rows (u one repeat per section, the steps under every aisle),
        laid in three bands by depth in the tier (front, middle and back rows)."""
        rows = self.p["seats"]["rows_per_grid"]
        R = max(len(pr) for pr in profiles) - 1
        if R < 1:
            return
        ks = list(range(0, R + 1, rows))
        if ks[-1] != R:
            ks.append(R)
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), vstart + min(k, len(pr) - 1) / self.p["seats"]["rows_per_v"])
                for lp, pr in zip(loop, profiles)] for k in ks]
        a = min(range(len(ks)), key=lambda i: abs(ks[i] - 0.35 * R))
        b = max(a, min(range(len(ks)), key=lambda i: abs(ks[i] - 0.68 * R)))
        for mat, i0, i1 in (("hr_seat_front", 0, a), ("hr_seat_mid", a, b), ("hr_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    @staticmethod
    def _runs(secs, key, extra=None):
        """Runs of consecutive indices whose sections carry ``key`` (and pass ``extra``), at least two long."""
        out, run = [], []
        for i, sec in enumerate(secs):
            if key in sec and (extra is None or extra(sec)):
                run.append(i)
            else:
                if len(run) >= 2:
                    out.append(run)
                run = []
        if len(run) >= 2:
            out.append(run)
        return out

    def _rows_runs(self, m, loop, secs, key):
        for run in self._runs(secs, key, lambda sec: len(sec[key]) > 1):
            lps = [loop[i] for i in run]
            prof = [secs[i][key] for i in run]
            self._rows_surface(m, "hr_seat", lps, prof, 2)
            self._crowd(m, lps, prof)

    def _club(self, m, run, pr):
        """Home sideline seating, cross aisle and stepped dining terraces."""
        rows = pr[0]
        def line(k, lift=0.0):
            d, y = rows[k]
            return [self.at(lp, d, y + lift) for lp in run]
        def panel(mat, a, b, v0=1., v1=0., width=6.15, face=toward_field):
            m.grid(mat, [a, b], [[(lp.z / width, v) for lp in run] for v in (v0, v1)], facing=face)

        # The press view shows two rows of short upholstered groups separated
        # by pale counters. Leave a level cross aisle behind the public rows.
        front = [r[:19] for r in pr]
        self._rows_surface(m, "hr_seat", run, front, 2)
        self._crowd(m, run, front)
        walk = [(x, rows[18][1], z) for x, _, z in line(20)]
        panel("hr_concrete", line(18), walk, face=up)
        deck = [line(k, 0.88) for k in (20, 22, 24)]
        panel("hr_suite", walk, deck[0], 0.99, 0.83)
        panel("hr_white", deck[0], line(20, 1.30))
        for a, b in zip(deck, deck[1:]):
            tread = [(x, a[0][1], z) for x, _, z in b]
            panel("hr_dark", a, tread, face=up)
            panel("hr_suite", tread, b, 0.60, 0.44)
        # Extrude the chair and counter profiles. Use the existing atlas
        # for the stitching and share the perimeter vertices with the caps.
        def block(mat, profile, centre, half, u):
            ends = (centre - half, centre + half)
            first = len(m.P)
            m.grid(mat, [[(x, y, z) for z in ends] for x, y, v in profile],
                   [[(0., v), (u, v)] for x, y, v in profile], facing=up_toward_field)
            for side in (0, 1):
                edge = list(range(first + side, len(m.P), 2))
                # The bottom edge meets the floor. Cap the plinth and back.
                for face in ([[0, 1, 5, 2], [5, 2, 4, 3]] if len(edge) == 6 else [[0, 1, 3, 2]]):
                    ids = [edge[i] for i in face]
                    m.strip("hr_dark", ids if side else [ids[1], ids[0], ids[3], ids[2]])

        # One half of the club per sector, four groups in each half.
        for z in np.linspace(run[0].z, run[-1].z, 9)[1::2]:
            for row in deck[:2]:
                x, y, _ = row[0]
                block("hr_club", [(x - a, y + h, v) for a, h, v in
                      ((0.42, 0., 0.81), (0.42, 0.42, 0.76), (1.02, 0.42, 0.70),
                       (1.13, 1.10, 0.535), (1.32, 1.10, 0.57), (1.32, 0., 0.83))], z, 1.71, 0.75)
            x, y, _ = deck[0][0]
            block("hr_concrete", [(x - a, y + h, v) for a, h, v in
                  ((1.40, 0., 1.), (1.40, 1.22, 0.6), (1.91, 1.22, 0.4),
                   (1.91, deck[1][0][1] - y, 0.1))], z, 1.52, 1.)
        # Recessed bays behind the second row, with a divider between
        # adjacent groups beneath the overhang.
        rear = line(28, 0.72)
        panel("hr_suite", deck[2], rear, 0.56, 0.41, face=up)
        for z in np.linspace(run[0].z, run[-1].z, 5)[:-1]:
            if abs(z) == 18.5:
                continue
            a, b = [(row[0][0], row[0][1], z) for row in (deck[2], rear)]
            m.grid("hr_concrete", [[(x, y+h, t) for x,y,t in (a,b)] for h in (0., 0.93)],
                   [[(0, 1), (1, 1)], [(0, 0), (1, 0)]])
            edge = m.groups["hr_concrete"][-1]
            m.strip("hr_concrete", edge[:1] + edge)
        panel("LIGHT_hr_glass", line(28, 0.72), line(28, 1.95))
        panel("hr_white", line(28, 1.95), line(31, 0.97), face=up)
        for lp in run:
            if abs(lp.z) != 18.5:
                continue
            ks = (18, 20, 24, 28, 31)
            levels = (0.3, 1.30, 1.38, 1.98, 1.05)
            lower, upper = [[self.at(lp, rows[k][0], rows[k][1] + h) for k, h in zip(ks, heights)]
                            for heights in ((-0.8,) * len(ks), levels)]
            m.grid("hr_concrete", [lower, upper], [[(k / 4., v) for k in ks] for v in (1, 0)])

    def _bowl(self, loop, secs):
        """One sector of the bowl below the 300 level."""
        p = self.p
        m = self.mesh("hr_bowl_a")
        wall, L = p["wall"]["height"], self.loop[-1].s
        k = round(L / 15.2) / L                       # the wall's names, a whole number of times round the field
        # Front graphics and a plain back beneath the seats. Keep every
        # bend but share a single span between collinear wall sections.
        rim = [lp for i, lp in enumerate(loop)
               if i in (0, len(loop)-1) or
               (loop[i-1].nx, loop[i-1].nz) != (loop[i+1].nx, loop[i+1].nz)]
        m.grid("hr_wall", [[(lp.x, h, lp.z) for lp in rim] for h in (0., wall)],
               [[(lp.s * k, v) for lp in rim] for v in (1., 0.)], facing=toward_field)
        m.grid("hr_concrete", [[(lp.x + lp.nx * 0.14, h, lp.z + lp.nz * 0.14) for lp in rim]
                               for h in (0., wall + 0.014)],
               [[(lp.s / 6., v) for lp in rim] for v in (1., 0.)], facing=lambda pt: -toward_field(pt))
        first = [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]
        wall_top = [(lp.x, wall, lp.z) for lp in loop]
        # Continuous sill even where a sector boundary meets a raised
        # corner. Only the sections above the sill need a second face.
        sill = [(x, _side_blend(lp, "low_y0", p), z) for (x, _, z), lp in zip(first, loop)]
        m.grid("hr_concrete", [wall_top, sill], [[(lp.s / 8, v) for lp in loop] for v in (0., 0.15)],
               facing=up_toward_field)
        raised = [j for j, lp in enumerate(loop) if lp in self._fans]
        if raised:
            span = slice(max(0, raised[0] - 1), raised[-1] + 2)
            m.grid("hr_suite", [sill[span], first[span]],
                   [[(lp.s / 8, v) for lp in loop[span]] for v in (0.98, 0.82)], facing=toward_field)
        lower = [sec["lower"] for sec in secs]
        # Split at the two existing midfield aisles. Keep the same row profiles
        # and billboard placement on both sides of each unoccupied walkway.
        cuts = [0] + [i for i, lp in enumerate(loop[1:-1], 1) if lp.x < 0 and abs(lp.z) in (18.5, 52.7)] + [len(loop) - 1]
        for i, j in zip(cuts, cuts[1:]):
            run, pr = loop[i:j+1], lower[i:j+1]
            if all(lp.x < 0 and abs(lp.z) <= 18.5 for lp in run):
                self._club(m, run, pr)
            elif all(lp.x < 0 and 18.5 <= abs(lp.z) <= 52.7 for lp in run):
                for start, end in ((0, 18), (20, 31)):
                    part = [r[start:end+1] for r in pr]
                    self._rows_surface(m, "hr_seat", run, part, 2, start / p["seats"]["rows_per_v"])
                    self._crowd(m, run, part, ceiling=self.soffit_ceiling(secs[i:j+1]))
                floor = [self.at(lp, *r[18]) for lp, r in zip(run, pr)]
                back = [self.at(lp, r[20][0], r[18][1]) for lp, r in zip(run, pr)]
                edge = [self.at(lp, *r[20]) for lp, r in zip(run, pr)]
                m.grid("hr_concrete", [floor, back, edge],
                       [[(lp.s / 6., v) for lp in run] for v in (0., 0.5, 0.8)], facing=up_toward_field)
                for lp, r, pt in zip(run, pr, back):
                    if abs(lp.z) == 52.7:
                        m.quad("hr_concrete", self.at(lp, *r[18]), pt, self.at(lp, r[20][0], r[20][1]+0.4),
                               self.at(lp, r[18][0], r[18][1]+0.4), (0, 1), (1, 1), (1, 0), (0, 0))
            else:
                self._rows_surface(m, "hr_seat", run, pr, 2)
                self._crowd(m, run, pr, ceiling=self.soffit_ceiling(secs[i:j+1]))
        # Knee wall and handrail along the first row, with breaks at the covers.
        for j, (a, b) in enumerate(zip(loop, loop[1:])):
            if min(abs(a.z), abs(b.z)) >= COVER_Z and max(abs(a.x), abs(b.x)) > 46.4:
                continue
            m.grid("hr_detail", [[(x, y + h, z) for x, y, z in first[j:j+2]] for h in (0., 0.81)],
                   [[(lp.s / 6.0, v) for lp in (a, b)] for v in (0.747, 0.505)], facing=toward_field)
        self._own_band(m, "LIGHT_hr_concourse", loop, secs, "lower_back", 0.0, 1.0, 8.0)
        m2 = self.mesh("hr_bowl_b")
        self._ledge(m2, "hr_dark", loop, secs, "soffit2", down)
        self._own_band(m2, "hr_suite", loop, secs, "ribbon", 0.825, 0.99, 8.0)
        # Cap the gap from the fascia to the front row. A straight run only
        # needs its endpoints, while each bend follows the seating rays.
        edges = [(lp, sec) for i, (lp, sec) in enumerate(zip(loop, secs))
                 if i == 0 or i == len(loop) - 1 or
                 (loop[i-1].nx, loop[i-1].nz) != (loop[i+1].nx, loop[i+1].nz)]
        m2.grid("hr_concrete", [[self.at(lp, sec["ribbon"][0], sec["ribbon"][2]) for lp, sec in edges],
                                [self.at(lp, *sec["t2"][0]) for lp, sec in edges]],
                [[(lp.s / 8, v) for lp, sec in edges] for v in (0., 0.1)], facing=up_toward_field)
        self._rows_runs(m2, loop, secs, "t2")
        m2.grid("hr_detail", [[self.at(lp, sec["ribbon"][0], sec["ribbon"][2] + h)
                               for lp, sec in zip(loop, secs)] for h in (0., 0.72)],
                [[(lp.s / 7, v) for lp in loop] for v in (0.747, 0.505)], facing=toward_field)
        self._ledge(m2, "hr_concrete", loop, secs, "band_floor", up)
        self._own_band(m2, "LIGHT_hr_glass", loop, secs, "band", 0.0, 1.0, 8.0)
        self._own_band(m2, "hr_suite", loop, secs, "dark", 0.0, 0.80, 8.0)
        self._own_band(m2, "LIGHT_hr_ribbon", loop, secs, "led", 0.0, 1.0, 40.0)

    def _own_band(self, m, material, loop, secs, key, v0, v1, sheet):
        """A band well outside the wall line: its picture runs along the band's own length, a whole number of times round
        the whole house, ``sheet`` metres each in the bends as on the sides (by the wall's length a 40 m sheet of the LED
        ribbon took 190 m in the corners)."""
        run = self._own_run(key)
        ring = [mm.LoopPoint(lp.x, lp.z, lp.nx, lp.nz, run[lp.s], lp.side, lp.end) for lp in loop]
        total = run[self.loop[-1].s]
        self._band(m, material, ring, secs, key, v0, v1, u_per_m=round(total / sheet) / total)

    def _own_run(self, key):
        """A band's own length (m) up to each point of the loop, by the point's place along the wall."""
        runs = self.__dict__.setdefault("own_runs", {})
        if key not in runs:
            path = [(lp.s, self.at(lp, *sec[key][:2])) for lp, sec in zip(self.loop, self.secs)]
            run, length = {path[0][0]: 0.0}, 0.0
            for (_, p), (s, q) in zip(path, path[1:]):
                length += math.hypot(q[0] - p[0], q[2] - p[2])
                run[s] = length
            runs[key] = run
        return runs[key]

    def _tunnels(self):
        """The four covered ways onto the field, in the bends of the corners (SOURCED: the solved press-box picture and a Dolphins
        home game's): the dark mouth in the wall and the club's aqua cover with the dolphin, lying just over the first rows,
        closed down to the seats on every side."""
        m = self.meshes.setdefault("hr_tunnels", Mesh("hr_tunnels"))
        hx, wall = self.p["loop"]["xe"], self.p["wall"]["height"]
        seat = lambda x: wall + max(0.0, x - hx - 0.6) * 0.232  # noqa: E731     the 100 level's first rows
        plan = ((hx - 0.12, 52.9), (hx - 0.62, 58.2), (54.1, 59.65), (58.8, 53.25))
        for sx in (1, -1):
            for sz in (1, -1):
                # A planar cover keeps the reverse cloth below both triangles.
                P = [np.array([sx * x, 3.24 + 0.185 * (x - hx), sz * z]) for x, z in plan]
                fl, fr, br, bl = P
                low = [np.array([p[0], y, p[2]]) for p, y in zip(P, (wall + 0.35, wall + 0.35, seat(54.1) - 0.4, seat(58.8) - 0.4))]
                mid = sum(P) / 4
                # Retaining cheek extends from the first rail to the
                # landing at the back of the cover, along the sideline aisle.
                ray = next(lp for lp in self.loop if lp.z == sz * COVER_Z and lp.x * sx > 0.)
                rows = self.section(ray)["lower"]
                base = [self.at(ray, *rows[k]) for k in (0, 8, 14)]
                coping = [(x, 3.48 + 0.185 * (abs(x) - hx), z) for x, y, z in base]
                m.grid("hr_concrete", [base, coping], [[(k, v) for k in (0., 1., 1.75)] for v in (1., 0.)])
                strip = m.groups["hr_concrete"][-1]
                m.strip("hr_concrete", strip[:1] + strip)
                for a, b in ((bl, fl), (fr, br)):
                    lift = np.array([0., 0.36, 0.])
                    m.quad("hr_detail", a, b, b + lift, a + lift,
                           (0, 0.747), (2, 0.747), (2, 0.505), (0, 0.505))
                # Project the original 2:1 cloth artwork in the plane of
                # the cover. The taper should not shear the dolphin.
                def cloth(p):
                    return (0.5 + sx * sz * (abs(p[0]) - 51.5) / 11.4,          # reads right from above, on all four
                            0.5 + (abs(p[2]) - 56.2) / 5.8)
                m.quad("hr_cover", bl, br, fr, fl, *(cloth(p) for p in (bl, br, fr, fl)), facing=up)
                # its plain underside: from the field nobody reads the dolphin mirrored through the cloth
                m.quad("hr_dark", *[q - np.array([0.0, 0.06, 0.0]) for q in (bl, br, fr, fl)], (0, 0), (0, 1), (1, 1), (1, 0), facing=down)
                # the front edge hangs down with the sponsor's name, read from the field (SOURCED: a December 2026 game's picture)
                fn = np.array([-float(sx), 0.0, 0.0])
                a, b, la, lb = (fr, fl, low[1], low[0]) if sx * sz < 0 else (fl, fr, low[0], low[1])
                m.quad("hr_valance", la, lb, b, a, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, n=fn: n)
                # Close the short returns below the valance down to grade.
                drop = np.array([0., wall + 0.35, 0.])
                for a, b, la, lb in ((fr, br, low[1] - drop, low[2]), (br, bl, low[2], low[3]), (bl, fl, low[3], low[0] - drop)):
                    n = np.array([(a + b)[0] / 2 - mid[0], 0.0, (a + b)[2] / 2 - mid[2]])
                    m.quad("hr_cover", la, lb, b, a, *((0.06, 0.06),) * 4, facing=lambda _p, n=n: n)
                f0, f1 = np.array([fl[0], 0.0, fl[2]]), np.array([fr[0], 0.0, fr[2]])
                m.quad("hr_dark", f0, f1, low[1], low[0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, s_=sx: np.array([-float(s_), 0.0, 0.0]))

    def _signs(self):
        """The round Hard Rock Stadium sign on the opening's edge truss over each end (SOURCED: centre 45.2 m up at z 67.5, 9 m
        high, on two solved pictures); the same sign outside on every side's rim, its back a dark half disc from the field."""
        m = self.meshes.setdefault("hr_signs", Mesh("hr_signs"))
        c, w, h = self.p["canopy"], 15.6, 9.04

        def sign(centre, n, w=w, h=h, clearance=None):
            right = np.cross(-n, (0.0, 1.0, 0.0))
            a, b, up_ = centre - right * w / 2, centre + right * w / 2, np.array([0.0, h / 2, 0.0])
            face = "LIGHT_hr_logo" if clearance is not None else "hr_logo"
            m.quad(face, a - up_, b - up_, b + up_, a + up_, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, n=n: n)
            # Centre bracket runs from the plain back to the truss or chord.
            root = centre - n * 0.25
            depth = clearance if clearance is not None else (1.9 if n[0] else 1.38)
            tail = centre - n * depth + np.array([0., c["truss_bottom"] + 0.08 - centre[1] if clearance is not None else -3.5, 0.])
            m.quad("hr_dark", root - right, root + right, tail + right, tail - right,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=down)
            k = n * -0.25                                    # its back is a dark outline: it never reads backwards
            m.quad("hr_logo_back", a - up_ + k, b - up_ + k, b + up_ + k, a + up_ + k, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, n=n: -n)
        # Clearance is measured to the face. The plain back is 25 cm behind it.
        gap = 1.05
        for sz in (1, -1):
            sign(np.array([0.0, 45.25, sz * (c["oz"] - gap)]), np.array([0.0, 0.0, -float(sz)]), clearance=gap)
        for n in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            v = np.array([float(n[0]), 0.0, float(n[1])])
            ctr = v * (106.6 if n[0] else 116.4) + np.array([0.0, self.p["facade"]["sign_y"], 0.0])
            sign(ctr, v, 17.2, 10.0)

    def _end_panels(self):
        """Preserve the mesh slot without the freestanding aisle ads.
        The attached tunnel valances are part of _tunnels."""
        self.mesh("hr_end_panels")

    def _play_clocks(self):
        """The play clocks: white-framed black boxes on the end walls, right of the goal post as the offense looks at them
        (SOURCED: the 2026 field goal pictures)."""
        m = self.meshes.setdefault("hr_play_clocks", Mesh("hr_play_clocks"))
        q, ax = PLAY_CLOCK, ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        for zs in (1, -1):
            zw = zs * self.p["loop"]["zs"]
            m.box("hr_dark", np.array([-zs * q["x"], 2.44, zw + zs * 0.21]), ax,
                  (0.82, 0.61, 0.15), uvscale=0.15)
            m.box("hr_white", np.array([-zs * q["x"], q["y"], zw + zs * 0.1]), ax, (q["hw"] + 0.14, q["hh"] + 0.14, 0.16), uvscale=0.1, bottom=True)
            m.box("hr_black", np.array([-zs * q["x"], q["y"], zw - zs * 0.02]), ax, (q["hw"], q["hh"], 0.10), uvscale=0.1, bottom=True)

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
            pa, pb = sa.get(key), sb_.get(key)
            if pa is None or pb is None or row >= len(pa) - 1 or row >= len(pb) - 1:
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
            m.quad("hr_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, n=n: -n)

    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        return sm._ring_polyline(P, n)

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

    def _board(self, m, c, face, W, H, feed=None, frames=None, digits=False):
        """One board: the black housing, the live picture (over ``feed`` of its width between two stat panels, or all of
        it), facing ``face``."""
        q = self.p["boards"]
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        hv = np.array([0.0, H, 0.0])
        m.box("hr_black", c + hv / 2, (right, (0, 1, 0), face), (W / 2 + 0.32, H / 2 + 0.32, q["depth"] / 2), uvscale=0.1,
              bottom=True)
        fc = c + face * (q["depth"] / 2 + 0.05)
        fw = W * (feed if feed else 1.0) / 2
        (U0, U1), (V0, V1) = self.board_crop(2 * fw / H)
        A, B = fc - right * fw, fc + right * fw
        m.quad("jumbo_tron", A, B, B + hv, A + hv, (U0, V1), (U1, V1), (U1, V0), (U0, V0), facing=lambda p_, f=face: f)
        panels = []
        if feed:
            pw = W * (1.0 - feed) / 2
            for s_ in (-1, 1):
                pc = fc + right * s_ * (fw + pw / 2)
                ph = right * (pw / 2 - 0.2)
                # the window for the score and the clock is on one panel of two boards; the others show the dolphin twice
                for y0, y1, v0, v1 in (((0.0, 1.0, 0.0, 1.0),) if digits and s_ < 0 else ((0.0, 0.5, 0.5, 1.0), (0.5, 1.0, 0.5, 1.0))):
                    m.quad("LIGHT_hr_board_panel", pc - ph + hv * y0, pc + ph + hv * y0, pc + ph + hv * y1, pc - ph + hv * y1, (0, v1),
                           (1, v1), (1, v0), (0, v0), facing=lambda p_, f=face: f)
                panels.append(pc)
        self.markers["jumbo"].append(tuple(fc + hv / 2))
        if frames is not None:
            frames.append(dict(centre=c, right=right, face=face, width=W, height=H, panels=panels,
                               panel_w=W * (1.0 - feed) / 2 if feed else 0.0))

    def _exterior(self):
        ring, _pos = self.facade_ring(72)
        R = list(ring) + [ring[0]]
        cx, cz = np.mean(ring, axis=0)
        m = self.meshes.setdefault("hr_plaza", Mesh("hr_plaza"))

        def grow(k):
            out = []
            for x, z in R:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, GRADE, z + v[1] * k))
            return out
        rings = [grow(-25.0), grow(36.0)]
        uv = lambda P: [(x / 20.0, z / 20.0) for x, _y, z in P]  # noqa: E731
        m.grid("hr_plaza", rings, [uv(r) for r in rings], facing=up)
        # the environment kit (st3, nfl2k5_stadium_environment): outside the plaza, the lots with their cars, the
        # roads, parks, water, trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band
        # at 1,800 m
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        self.env_counts = env.dress(self, self.venue, grade=GRADE, keep_out=[plaza], inner=plaza,
                                    eyes=env.shot_eyes(hard_rock_shots()))

    # -- build --------------------------------------------------------------------------------------------------
    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (chosen by the sd2 search, 0.5 m
    #: over the lowest clear point; held by test_b778_crowd_cutaway). It stood on an upper-deck row: the fans stood in
    #: the seats (seen 2026-10-21 at Lucas Oil Stadium).
    CUTAWAY = (47.0, 7.0, 0.00)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"hr_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "hr"
        self._canopy()
        self._masts()
        self._boards(loop, secs)
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._upper()
        self._tunnels()
        self._aisle_details(loop, [sec["lower"] for sec in secs], self.aisles)
        self._signs()
        self._play_clocks()
        self._end_panels()
        self._facade()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self


def _min_rect(A):
    """The minimum-area rectangle round a footprint (four corners, counter-clockwise): the Strip's towers drawn as boxes."""
    A = np.asarray(A, float)
    c = A.mean(axis=0)
    best = None
    for deg in range(0, 90, 2):
        a = math.radians(deg)
        u = np.array([math.cos(a), math.sin(a)]); v = np.array([-u[1], u[0]])
        pu, pv = math.np_matmul(A - c, u), math.np_matmul(A - c, v)
        area = np.ptp(pu) * np.ptp(pv)
        if best is None or area < best[0]:
            best = (area, u, v, pu.min(), pu.max(), pv.min(), pv.max())
    _a, u, v, u0, u1, v0, v1 = best
    return [tuple(c + u * a + v * b) for a, b in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]


def build(venue=VENUE, params=None):
    return HardRock(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_fan")   # the 2004 boxes on the wall go: no 2026 picture has them
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "hr_seat_front": ("hr_seat_front", CLASS_OPAQUE), "hr_seat_mid": ("hr_seat_mid", CLASS_OPAQUE),
    "hr_seat_back": ("hr_seat_back", CLASS_OPAQUE), "hr_concrete": ("hr_concrete", CLASS_OPAQUE),
    "hr_wall": ("hr_wall", CLASS_OPAQUE), "LIGHT_hr_ribbon": ("LIGHT_hr_ribbon", CLASS_OPAQUE),
    "LIGHT_hr_glass": ("LIGHT_hr_glass", CLASS_OPAQUE), "LIGHT_hr_concourse": ("LIGHT_hr_concourse", CLASS_OPAQUE),
    "hr_honor": ("hr_honor", CLASS_OPAQUE), "hr_cover": ("hr_cover", CLASS_OPAQUE), "hr_valance": ("hr_valance", CLASS_OPAQUE), "LIGHT_hr_end_panel": ("LIGHT_hr_end_panel", CLASS_OPAQUE), "hr_white": ("hr_white", CLASS_OPAQUE), "hr_soffit": ("hr_soffit", CLASS_OPAQUE),
    "hr_raker": ("hr_raker", CLASS_OPAQUE), "LIGHT_hr_fins": ("LIGHT_hr_fins", CLASS_OPAQUE),
    "LIGHT_hr_partners": ("LIGHT_hr_partners", CLASS_OPAQUE), "hr_logo": ("hr_logo", CLASS_ALPHA),
    "LIGHT_hr_logo": ("hr_logo", CLASS_ALPHA),
    "hr_logo_back": ("hr_logo_back", CLASS_ALPHA), "hr_dark": ("hr_dark", CLASS_OPAQUE), "hr_black": ("hr_black", CLASS_OPAQUE),
    "hr_roof_under": ("hr_roof_under", CLASS_OPAQUE), "hr_roof_top": ("hr_roof_top", CLASS_OPAQUE),
    "hr_roof_edge": ("hr_roof_edge", CLASS_OPAQUE), "hr_etfe": ("hr_etfe", CLASS_ALPHA),
    "hr_suite": ("hr_suite", CLASS_OPAQUE), "hr_club": ("hr_club", CLASS_OPAQUE), "hr_detail": ("hr_detail", CLASS_ALPHA),
    "hr_web": ("hr_web", CLASS_ALPHA), "hr_truss": ("hr_truss", CLASS_ALPHA), "hr_arch": ("hr_arch", CLASS_ALPHA),
    "hr_mast": ("hr_mast", CLASS_OPAQUE), "hr_cable": ("hr_cable", CLASS_OPAQUE),
    "LIGHT_hr_lights": ("LIGHT_hr_lights", CLASS_OPAQUE), "LIGHT_hr_board_panel": ("LIGHT_hr_board_panel", CLASS_OPAQUE),
    "hr_facade": ("hr_facade", CLASS_OPAQUE), "hr_ramp": ("hr_ramp", CLASS_OPAQUE),
    "hr_column": ("hr_column", CLASS_OPAQUE),
    "hr_plaza": ("hr_plaza", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night. Under the canopy the bowl sits in its shade by
#: day (the sheet: 92 percent of the fans in the shade), lit by the lamps at night; outside, the sun by day
BASE = {
    "hr_seat_front": (206, 204, 196), "hr_seat_mid": (206, 204, 196), "hr_seat_back": (206, 204, 196),
    "crowd": (218, 214, 208), "hr_concrete": (206, 202, 194), "hr_wall": (230, 226, 220),
    "LIGHT_hr_ribbon": (255, 255, 255), "LIGHT_hr_glass": (190, 186, 255), "LIGHT_hr_concourse": (214, 208, 255),
    "hr_honor": (236, 230, 222), "hr_cover": (230, 226, 220), "hr_valance": (230, 226, 220), "LIGHT_hr_end_panel": (255, 255, 255), "hr_white": (212, 206, 196), "hr_soffit": (212, 208, 200), "hr_raker": (206, 200, 190), "LIGHT_hr_fins": (255, 255, 255), "LIGHT_hr_partners": (255, 255, 255), "hr_logo": (255, 255, 255), "hr_logo_back": (200, 198, 194),
    "hr_dark": (190, 186, 180), "hr_black": (200, 196, 190),
    "hr_roof_under": (214, 206, 170), "hr_roof_top": (236, 226, 130), "hr_roof_edge": (232, 222, 140),
    "hr_web": (204, 194, 158), "hr_etfe": (240, 234, 200), "hr_truss": (238, 232, 190), "hr_arch": (240, 232, 150),
    "hr_mast": (242, 232, 140), "hr_cable": (220, 214, 170),
    "LIGHT_hr_lights": (255, 255, 255), "LIGHT_hr_board_panel": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    "hr_facade": (224, 212, 120), "hr_ramp": (224, 212, 120), "hr_column": (224, 212, 120),
    "hr_plaza": (226, 210, 120),
}
#: the sun over Miami Gardens (DESIGN): by day high in the south (bearing 180: -x and a little +z, high), in the
#: afternoon low in the west-south-west (bearing 250: -x and -z)
SUN = {"d": (-0.43, 0.87, 0.26), "a": (-0.68, 0.50, -0.54), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
#: rain and snow grey what is outside (the canopy and the building); the bowl under the canopy keeps its light
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"hr_raker", "hr_roof_top", "hr_roof_edge", "hr_etfe", "hr_arch", "hr_mast", "hr_cable", "hr_facade",
           "hr_ramp", "hr_column", "hr_plaza"}
#: under the canopy the light is its shade's: one level for every surface there, whatever the sun outside
INSIDE_LIGHT = 0.88


#: the live feed's vertex colour, the same in every light (st2 lab 2's rule, 2026-09-27: the screen draws the game's
#: previous frame at twice its vertex colour, so 116 keeps the loop gain about 1 and a screen that sees itself cannot
#: flood white)
FEED_VERTEX = 116


def light(mat, P, N, tod, weather, outside=False, occlusion=None):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    if mat == "LIGHT_hr_logo":
        return np.full((len(P), 4), 255, np.uint8)
    if mat == "jumbo_tron":
        out = np.zeros((len(P), 4), np.uint8)
        out[:, :3] = FEED_VERTEX
        out[:, 3] = 255
        return out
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
    if mat == "hr_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    if outside and weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat in ("hr_roof_top", "hr_roof_edge", "hr_mast", "hr_cable", "hr_arch", "hr_etfe") and tod == "n":
        # the canopy and the spires at night: grey in the glow of the lamps under the canopy and the lots
        out[:, 0] = 104; out[:, 1] = 106; out[:, 2] = 116
    if mat in ("hr_facade", "hr_ramp", "hr_column") and tod == "n":
        k = np.clip((P[:, 1] - GRADE) / 45.0, 0, 1)
        out[:, 0] = np.clip(150 - 70 * k, 0, 255); out[:, 1] = np.clip(146 - 70 * k, 0, 255); out[:, 2] = np.clip(140 - 60 * k, 0, 255)
    return out


def _rgba(path):
    from PIL import Image
    path = official.resolve_path(path)
    return np.asarray(Image.open(path).convert("RGBA"))


def _textures(venue, tod, weather):
    art = ART_DIR
    # MATERIALS order (deterministic across processes); the environment kit draws its own
    keys = [k for k in dict.fromkeys(k for k, _c in MATERIALS.values()) if not k.startswith("env_")]
    out = {key: _rgba(art / f"{key}.png") for key in keys}
    out.update(env.textures(venue, tod, weather))
    return out


#: the game's digits on the south board's two stat panels (slot spacing, half width, half height, metres) and their height
#: on the panel (a fraction of the board's height)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 0.98, 0.40, 0.64, (0.755, 0.605)
#: the play clocks' boxes over the end walls (the middle's height, half size; SOURCED: 4.6 m right of the post)
PLAY_CLOCK = dict(x=4.6, y=3.72, hw=0.86, hh=0.62)


def adjust_digits(shape, sc, model):
    """The score (upper row) and the clock (lower row) into the black windows of two boards, one at either end; the play clocks
    into their boxes on the end walls."""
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
                right = np.array([-float(zs), 0.0, 0.0])
                centre = np.array([0.0, PLAY_CLOCK["y"], zs * (model.p["loop"]["zs"] - 0.14)]) + right * (
                    PLAY_CLOCK["x"] + (-0.40 if mname.endswith("_L") else 0.40))
                sm._place_quad(P, UV, quad, centre, right, up_, 0.32, 0.50)
            else:
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                row, slot = (0, slot - 2) if slot < 5 else (1, slot - 8)
                b = model.board_frames[0 if n % 2 == 0 else 2]              # one set on a board at either end of the field
                centre = b["panels"][0] + b["face"] * 0.12 + up_ * (b["height"] * DIGIT_Y[row]) + b["right"] * (slot * DIGIT_SLOT)
                sm._place_quad(P, UV, quad, centre, b["right"], up_, DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def nudge_props(shape, limit_x):
    """Move each connected piece of a retail sideline prop whose far edge passes ``limit_x`` (in metres, on the +x side)
    back in along x until it ends there (Allegiant's rule, kept: an apron narrower than the retail props would need it; the
    bench area reached x 51.0). Returns the pieces moved."""
    P = [np.array(p, float) / 100.0 for p in sb.shape_positions(shape)]
    parent = list(range(len(P)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for sm_ in shape.submeshes:
        for _mode, ix in sb.decode_words(sm_.words):
            for a, b in zip(ix[:-1], ix[1:]):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb
    comps = {}
    for i in range(len(P)):
        comps.setdefault(find(i), []).append(i)
    moved = 0
    for idx in comps.values():
        far = max(P[i][0] for i in idx)
        if far > limit_x:
            for i in idx:
                P[i] = P[i] - np.array([far - limit_x, 0.0, 0.0])
            moved += 1
    if moved:
        sb.set_positions(shape, [tuple(p * 100.0) for p in P])
    return moved


#: the away bench area's pieces end here (metres, +x): the retail s14 props reach x 45.4 (PROVED OFFLINE), so none moves
PROP_LIMIT_X = 46.4


def flare_points(model):
    """The four flare markers: over the roof's floodlight ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT
    (300 m) up (u6's lab 5, PROVED IN GAME at SoFi: no flare discs in the flyover, short night shadows under the feet).
    Out of every Hard Rock Stadium shot too (test: Cameras)."""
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
    """The dry bundle of the same time of day (s14nr.iff -> s14nd.iff)."""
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
    """The Hard Rock Stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "hr_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "hr_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    for s in sc.shapes:
        if s.name.startswith("sideline_"):
            s.submeshes = [q for q in s.submeshes if sc.materials[q.material].name != "Snow"]    # 2004 heaps of snow: this is Florida
            s.record = bytearray(s.record)
            struct.pack_into("<H", s.record, 0x54, len(s.submeshes))
        if s.name.startswith("sideline_away"):
            nudge_props(s, PROP_LIMIT_X)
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
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its cityscape collapsed (the surroundings live in the stadium scene),
    its stadium scene replaced by the Hard Rock Stadium model and its intro cameras rewritten when ``cameras`` gives the shots.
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

#: The field (Platinum TE Paspalum, the Dolphins' 2016 modernization sheet): the retail s14 field is grass, one flat colour
#: quad between the goal lines. The model paints it mown in 5-yard bands (u runs along the field once the quad's UVs are
#: remapped, in place), the grass outside the field of play, and the Dolphins' 2026 end zones and midfield from the
#: league project's art (the u4 MIA venue folder), composited over clean grass. The retail s14 field gives each end its
#: own three textures (endzone_N_* at -z, the west end here, endzone_S_* at +z; PROVED OFFLINE, test: Field), so each
#: end's art goes straight onto its own panels.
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
    """{material: RGBA} of the Dolphins' field art in a league art root (``<root>/<team dir>/venue`` for prefix s14), or
    {} when the root has none."""
    if not art_root:
        return {}
    from . import nfl2k5_modern_venues_2026 as mv
    art = mv.load_art(art_root)
    venue = art["venues"].get(VENUE)
    if venue is None:
        return {}
    from . import nfl2k5_midfield_art as midfield_art
    result = midfield_art.TeamField({item["key"]: np.asarray(item["rgba"]) for item in venue["items"]
                                   if item.get("scene") == "field" and item.get("key") in TEAM_FIELD})
    result.add_missing_midfield = venue.get("add_missing_midfield", False)
    return result


def paint_field(decoded, rec, system, weather, *, team=None, cap=256, half=False):
    """The Hard Rock Stadium field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "hr_grass.png")
    outside = _rgba(FIELD_ART / "hr_grass_outside.png")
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

#: The components each retail s14 intro camera's channel carries (PROVED OFFLINE from the retail s14dd, s14ad, s14nd
#: and s14ns intro cameras): camera 1 all five; camera 2 all but x, with roll (it plays on x = 0); camera 3 all but x;
#: camera 4 no pitch (it plays level); camera 5 all five. A component a channel lacks plays as 0 (u6).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"y", "z", "pitch", "yaw", "roll"}, {"y", "z", "pitch", "yaw"},
                             {"x", "y", "z", "yaw"}, {"x", "y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the Hard Rock Stadium flyover, one shot per retail camera, each wanting 0 wherever its camera carries
#: nothing.
#: 1: outside from the south-west over the lots, the canopy on its four spires and the ramps, drifting north-east;
#: 2 (on the axis): a crane rising in the west end zone toward the east end, the canopy's opening and two corner boards;
#: 3 (on the axis): high over the west half, panning across the east end's corner boards under the canopy;
#: 4 (level): outside to the north at the spires' mid-height, gliding east along the canopy's edge;
#: 5: field level in the east end zone, looking west down the field under the canopy.
_OUTSIDE = dict(eye=(-300.0, 80.0, -320.0), target=(0.0, 30.0, 0.0), fov=38.0, rates=dict(x=6.0, z=5.0))
_CRANE = dict(eye=(0.0, 6.0, -58.0), target=(0.0, 30.0, 60.0), fov=46.0, rates=dict(y=2.2, pitch=0.8))
_EAST = dict(eye=(0.0, 36.0, -30.0), target=(40.0, 34.0, 90.0), fov=44.0, rates=dict(z=2.0, yaw=-5.0))
_ALONG = dict(eye=(340.0, 76.0, -170.0), target=(0.0, 76.0, 0.0), fov=40.0, rates=dict(z=10.0))
_FIELD_EAST = dict(eye=(6.0, 2.5, 58.0), target=(0.0, 28.0, -140.0), fov=44.0, rates=dict(z=-3.0, yaw=1.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
HR_MOVES = [
    dict(at=4, x=2.5, z=-5, pitch=-2, yaw=2),
    dict(at=4, yaw=5),
    dict(at=4, y=5),
    dict(at=4, z=-2.46, yaw=2.8),
    dict(at=4, x=-2.5, yaw=4),
]
HR_SHOTS = mm.with_moves([_OUTSIDE, _CRANE, _EAST, _ALONG, _FIELD_EAST], HR_MOVES)


def hard_rock_shots():
    out = []
    for s, present in zip(HR_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=hard_rock_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s14 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s14 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the Hard Rock Stadium stretch: from the cityscape chunk to the end of the intro cameras."""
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
                                         workers=workers, progress=progress, label="Hard Rock Stadium"):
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
    """(field span of the same size, receipt) for one retail bundle: the Hard Rock Stadium field, graded by Modern colour when its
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
            midfield = None
            if getattr(team, "add_missing_midfield", False):
                from . import nfl2k5_midfield_art as midfield_art
                after, midfield = midfield_art.append_span(after, name, team["center_logo"])
            sb.require(len(after) == len(span), f"{name}: the field escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               team_art=sorted(team or {}), midfield=midfield,
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{rung}: {exc}")
    raise sb.ScneBuildError(f"{name}: the Hard Rock Stadium field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_hard_rock_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_hard_rock_receipt/v1"
BUILD_CAPTION = "Hard Rock Stadium for the Dolphins (experimental)"
HELP_TEXT = (
    "The Miami Dolphins' Hard Rock Stadium as it stands since its 2016 modernization, built as a new model for Dolphins "
    "home games: the aqua bowl measured on January 2026 pictures with its three levels, the honor roll, the open corners "
    "and the club's marks on the field wall, the white shade canopy over the seats with the translucent ring round the open field, the four white "
    "spires and their cables, the four corner boards with the live feed, the score and the sponsors' strips, the round Hard Rock Stadium signs, the building with its spiral "
    "ramps, the lots, roads, trees and blocks round it to the horizon, and a new pregame flyover with exterior passes. "
    "The field is grass mown in 5-yard bands with the 2026 venue art's Dolphins end zones and midfield when that option "
    "is on. The row reads Hard Rock Stadium, Miami Gardens, FL; rain still falls on the open field. The 2026 venue art "
    "leaves the Dolphins' packages to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Hard Rock Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Hard Rock Stadium pins schema")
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
    """retail / applied / foreign for the Hard Rock Stadium stretch of one of the nine bundles."""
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
    return Path(str(source) + ".hard-rock.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Hard Rock Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s14 row."""
    from . import nfl2k5_hard_rock_venue as agv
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
        entry = archive.entries[agv.ROST_OUTER_INDEX]
        row = agv.rost_state(archive.read(entry.virtual_offset, entry.size))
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
    sb.require(state == ("applied" if enabled else "retail"), f"Hard Rock Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_hard_rock")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Hard Rock Stadium)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Dolphins stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=hard_rock_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_hard_rock")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s14 to it): the Hard Rock Stadium field, stadium,
    cameras and collapsed cityscape of the nine bundles, and the s14 row. The retail bundles come from ``retail_source``;
    the image's own bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the
    field is composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour
    still recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Dolphins end zones and midfield go onto the
    new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_hard_rock_venue as agv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Hard Rock Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Hard Rock Stadium needs retail Dolphins packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Hard Rock Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Hard Rock Stadium bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = agv.apply_rost(archive)
    if new_colour is not None:
        new_colour["hard_rock"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Hard Rock Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Hard Rock Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Hard Rock Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_hard_rock_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Hard Rock Stadium stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st2-hard-rock.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST2_HARD_ROCK_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
