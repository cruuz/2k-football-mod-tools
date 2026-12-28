"""Mercedes-Benz Stadium model (experimental): the Atlanta Falcons' Mercedes-Benz Stadium (Atlanta, opened 2017; HOK)
built from scratch as the stadium scene of venue record s01 (retail Georgia Dome), all nine bundles (day, afternoon,
night; dry, rain, snow).

Job st2 (2026-09-27), on u5's builder, u6's SoFi methods and st's Highmark, AT&T, Levi's and Allegiant models. References
(the Wikipedia article, OpenStreetMap, the Commons photos 2016 to 2025, the Falcons' 2025 bird's-eye galleries) are cited
in the st2 report. The scene:

* the red bowl in four stacks: both sidelines and the west end the 100 level, the 200 level with the suites behind
  glass over it and the tall 300 level; the east end the 100 and 200 levels under the window to the city; crowd
  billboards in the retail convention, cut at every aisle (u6's method); the LED ribbons on the fascias;
* the roof: the fixed roof's dark steel round the opening and the eight triangular panels of the pinwheel, closed (the
  record stays indoor), the floodlights round the opening's edge;
* the Halo (58 x 1,100 ft, Wikipedia) hung under the opening: the live picture on every other panel (the ``jumbo_tron``
  material the game draws its feed into, at the picture's own aspect) and the club graphics between them, the game's
  digits on the two graphics panels over the sidelines;
* the window to the city at the east end with downtown's towers beyond it, the tall column board at its side and the
  Mercedes-Benz star on its black panel under the glass;
* the facade on the OpenStreetMap outline (way 536744534): the glass band over the plaza and the leaning petals, metal
  and glass in turn, the star (the official vector) and the venue's sign (the wordmark of its own logo) on the petals
  where the building shows them; the plaza, downtown and Midtown's towers from OpenStreetMap; outside the plaza, the
  shared environment kit (nfl2k5_stadium_environment, st3): the lots with their cars, the roads, parks, water, trees
  and blocks from OpenStreetMap, the far ground to the haze and the horizon band inside the sky backdrop;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall), the digit shapes (moved onto the Halo), the markers and the materials the executable
  looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

The record stays indoor (retail s01's word, the roof modelled closed) and turf (FieldTurf). Geometry is in metres here
(x across, +x the north sideline toward azimuth 349.5 degrees and -x the Falcons' south sideline, where every retail
stadium keeps the home props; y up from the field; z along, +z the east end zone under the window toward azimuth 79.5
degrees) and centimetres in the game. EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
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
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_mercedes_benz_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_mercedes_benz_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s01"
VENUES = (VENUE,)
#: the field sits below the plazas (DESIGN, the photos: the 100 level's back concourse opens toward the plazas)
GRADE = 6.0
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


# ------------------------------------------------------------------------------------------------ parameters

# ------------------------------------------------------------------------------------------------ parameters

#: pass 2: heights measured on two solved photo poses (PROVED OFFLINE): the 2018 Peach Bowl from the north side's 300
#: level (m72: 20 yard-line and sideline crossings, 3.0 px rms) sits at 36.8 m, 42 m behind the north wall line, and puts
#: the south side's lower bowl top at 13 m, its ribbon at 17 m, the club glass up to 20.5 m and the 300 level's first
#: rows at 22 to 27 m; the 2018 Peach Bowl from the west end's 300 level on the axis (m69: goalposts and far corners, 2.9
#: px, then the painted-line fit; the posts' 30 ft uprights) sits at 36.5 m, 42 m behind the west wall line, and puts
#: the east end's stands' top at 21.7 m under the bridge. Rows and rises are DESIGN to reach them and to leave both
#: photographers standing just over their rows.
#: DESIGN, pass 1 (the photos: the 2018 and 2019 Peach Bowls, the 2025 CFP final from the press box, the 2024 interiors,
#: the Falcons' 2025 bird's-eye galleries). Sides in this frame: W is -x (the south sideline, the Falcons'), E is +x (the
#: north sideline), N is -z (the west end), S is +z (the east end under the window to the city). The wall line clears the
#: retail s01 sideline props (x -38.9 to 40.6, z -61.9 to 32.9) and the field-level banners (x +-42.5, z +-66.7, projected
#: onto the new wall). Both sidelines: the 100 level, the 200 level with the suites behind glass over it, the tall 300
#: level; the west end the same; the east end the 100 and 200 levels and, over its middle, the window to the city instead
#: of the 300 level (the 2018 photo: the upper deck runs round the corners to the window's sides).
PARAMS = dict(
    loop=dict(xe=44.0, xw=43.5, zs=66.0, zn=66.0, R=20.0, step=7.0, corner_steps=9),
    wall=dict(height=1.25),
    sides=dict(
        W=dict(low_d0=3.0, low_y0=1.5, low_rows=32, low_tread=0.84, low_rise0=0.30, low_rise1=0.52,
               t2_over=3.0, t2_rows=2, t2_rise=0.60, band_h=3.0,
               up_d=33.0, up_y=24.0, up_rows=36, up_tread=0.84, up_rise=0.80, back_wall=2.4),
        E=dict(low_d0=3.0, low_y0=1.5, low_rows=32, low_tread=0.84, low_rise0=0.30, low_rise1=0.52,
               t2_over=3.0, t2_rows=2, t2_rise=0.60, band_h=3.0,
               up_d=33.0, up_y=24.0, up_rows=36, up_tread=0.84, up_rise=0.80, back_wall=2.4),
        N=dict(low_d0=3.0, low_y0=1.5, low_rows=30, low_tread=0.84, low_rise0=0.30, low_rise1=0.52,
               t2_over=3.0, t2_rows=2, t2_rise=0.60, band_h=3.0,
               up_d=33.0, up_y=24.0, up_rows=34, up_tread=0.84, up_rise=0.80, back_wall=2.4),
        S=dict(low_d0=3.0, low_y0=1.5, low_rows=30, low_tread=0.84, low_rise0=0.30, low_rise1=0.52,
               t2_over=3.0, t2_rows=9, t2_rise=0.60, band_h=0.0,
               up_d=34.0, up_y=24.0, up_rows=30, up_tread=0.84, up_rise=0.80, back_wall=1.2),
    ),
    tier=dict(tread=0.84, fascia_h=1.25, gap=0.45),
    rim=dict(back_wall=2.4, walk=4.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    sections=dict(straight_m=14.0, corner=3),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the roof (Wikipedia: a retractable roof, a "pinwheel" of eight translucent triangular panels round a circular
    #: opening; closed here, the record stays indoor): the fixed roof from the outline in to the opening, its dark steel
    #: underside rising from ``eave`` at the outline to ``rim`` at the opening's edge (radius ``oculus_r``); the eight
    #: panels closed over the opening as a shallow pinwheel cone to ``apex``; the tops ``depth`` over them. Pass 2: the
    #: facade's petals rise to their top edge (``top_ring``, ``overhang`` out past the outline) and turn over the roofline,
    #: sloping in as facets up to a narrow ring (``ring_y``, ``ring_w`` wide) round the opening, the pinwheel's top rising
    #: out of it to ``apex_top`` (OSM: 93 m over the plaza); the opening's edge just over the Halo (DESIGN on the measured
    #: Halo, main's pass-2 note on the aerials)
    #: pass 3 (main's notes on the pair lab and the Super Bowl LIII aerials): the facets meet the ring lower
    #: (``ring_y``) and the ring stands proud of the petals, its outer wall up to ``ring_top`` (white in the aerials), the
    #: pinwheel's panels rising from its top to ``apex_top``; the underside's outer edge stays ``eave_inset`` inside the
    #: facade (the pair lab's exterior frames and the pass-3 renders: the old edge on the outline cut through the petals'
    #: chords as dark streaks)
    roof=dict(eave=60.5, rim=76.5, oculus_r=58.0, apex=91.0, twist=14.0, depth=3.0, points=96, rings=4, top_ring=78.0,
              overhang=4.0, ring_y=88.0, ring_w=3.5, ring_top=93.5, apex_top=97.0, eave_inset=0.8),
    #: the Halo (Wikipedia: a 58 x 1,100 ft ring-shaped video board round the roof's opening, 62,350 sq ft): a ring
    #: 17.7 m tall and 107 m across hung under the opening's edge, twelve panels round it, the live picture on every other
    #: one and the club graphics between them (the game's digits on the two facing the sidelines)
    #: pass 2: its bottom 57.7 m (m69's pose, the far side of the ring over the east end, PROVED OFFLINE)
    halo=dict(r=53.36, h=17.68, bottom=57.7, panels=12, sub=4, frame=0.5),
    #: the window to the city (the east end: the 2018 Peach Bowl photos and the Centennial Olympic Park Drive view): glass
    #: from the east stands' top walk up to the roof over the end's middle; m69's pose (PROVED OFFLINE): about 86 m wide
    #: between two dark towers (x +46 and -44), its top about 58 m; the bridge across it with the venue's name, its fascia
    #: at 31.6 m; the tall column board at x +30 from 28.6 m to 66 m
    window=dict(half_w=46.0, glass_w=122.0, column_x=30.0, column_z=128.0, column_w=11.0, flag_x=-28.5, flag_w=9.0, column_y0=28.6, column_h=37.4,
                towers=(46.0, -44.0), tower_w=8.0, tower_y1=54.0, bridge_y=30.5, bridge_h=2.6, bridge_z=118.0),
    #: the facade (the 2019 exteriors and the Super Bowl LIII aerials): a band of tall glass round the concourses over the
    #: plaza, then the leaning petals, metal and glass in turn, up to the roof's edge; ``lean`` is how far the petals'
    #: tops sit inside the outline
    #: pass 3 (main's notes: "irregular petals (sizes, pitches, heights; not a regular octagon)", the big south-west
    #: petal carries the star; the Super Bowl LIII aerials and the 2018 to 2024 exteriors): the sixteen points round the
    #: outline move off the even spacing by ``shifts`` (fractions of a sixteenth; even indices the units' corners, odd
    #: ones their tips), so the south-west and north-east units are the widest and the south one the narrowest; each
    #: corner has its own height (``corner_y``, field metres: the roofline rises and falls) and lean (``corner_out``, metres
    #: out past the outline), each metal petal's tip its own height over the plaza (``tip_y``). DESIGN.
    facade=dict(base=14.0, lean=6.0, star_d=14.0, star_big_d=22.0, star_y=44.0, sign_w=34.0, sign_h=17.0, sign_y=36.0,
                shifts=(-0.35, -0.15, 0.0, 0.0, 0.0, 0.2, 0.25, -0.1, -0.35, -0.05, 0.3, 0.2, 0.1, -0.2, -0.15, -0.2),
                corner_y=(84.0, 78.0, 78.0, 72.0, 76.0, 86.0, 74.0, 80.0),
                corner_out=(6.0, 4.0, 4.0, 3.0, 5.0, 7.0, 3.0, 5.0),
                tip_y=(12.0, 14.0, 16.0, 18.0, 10.0, 15.0, 17.0, 13.0),
                band_u_m=36.0),
    lights=dict(every=2, w=4.4, h=2.2, drop=2.0),
    #: downtown's towers past ``far`` are pulled in along their bearings to it (their heights scaled the same way),
    #: in front of the environment kit's horizon band at 1,800 m
    skyline=dict(far=1700.0),
    #: pass 3: a far sky backdrop (the pair lab, PROVED IN GAME: black above the building in the exterior shots,
    #: fly-024 to fly-030; the Georgia Dome's retail bundles carry no sky chunk, u6's finding for the Rams' dome and his
    #: SoFi fix, whose sky he saw in his lab 4)
    sky=dict(radius=1900.0, bottom=-30.0, top=1000.0, points=48),
)


#: the Halo's graphics texture holds two layouts, half a texel in from the seam: the top half with the digits' dark
#: window (the two panels over the sidelines, where adjust_digits lays the game's digits), the bottom half the club
#: layout without it (the pair lab, 2026-09-28: the four other panels showed the window empty and black)
HALO_DIGIT_V = (0.5 / 128, 0.5 - 0.5 / 128)
HALO_CLUB_V = (0.5 + 0.5 / 128, 1.0 - 0.5 / 128)


def _side_blend(lp, key, p):
    return sum(lp.w[s] * p["sides"][s][key] for s in "WENS")


# ------------------------------------------------------------------------------------------------ the model

class MercedesBenz(sm.SoFi):
    CLEAR_AISLES = True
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
        self.loop = plan_loop4(q["xe"], q["xw"], q["zs"], q["zn"], q["R"], q["step"], q["corner_steps"])
        self.aisles = self._aisle_positions()
        self.meshes = {}
        self.markers = {}

    def window_zone(self, lp):
        """True on the east end in front of the window to the city (no 300 level there)."""
        return lp.w["S"] > 0.6 and abs(lp.x) < self.p["window"]["half_w"]

    def window_glass(self, lp):
        """True where the window's glass stands behind the east 200 level (the wall up to the roof stops there)."""
        return lp.w["S"] > 0.6 and abs(lp.x) < self.p["window"]["glass_w"] / 2 - 1.0

    # -- the section: four stacks, blended round the corners ------------------------------------------------------
    def section(self, lp):
        p = self.p
        return self._stack(lambda key: _side_blend(lp, key, p), lp)

    def _stack(self, g, lp):
        p = self.p
        out = {}
        rows = int(round(g("low_rows")))
        d, y = g("low_d0"), g("low_y0")
        lower = [(d, y)]
        r0, r1, tread = g("low_rise0"), g("low_rise1"), g("low_tread")
        for i in range(rows):
            t = i / max(1, rows - 1)
            d += tread
            y += r0 + (r1 - r0) * t * t
            lower.append((d, y))
        out["lower"] = lower
        fh, gap = p["tier"]["fascia_h"], p["tier"]["gap"]
        d2 = lower[-1][0] - g("t2_over")
        y2 = lower[-1][1] + 1.1
        out["ribbon"] = (d2, y2, y2 + fh)
        out["lower_back"] = (lower[-1][0] + 0.6, lower[-1][1], y2 - 0.02)
        out["soffit2"] = (d2 + 0.02, lower[-1][0] + 0.6, y2)
        rows2 = int(round(g("t2_rows")))
        d, y = d2 + 0.4, y2 + fh + gap
        t2 = [(d, y)]
        for _i in range(rows2):
            d += p["tier"]["tread"]
            y += g("t2_rise")
            t2.append((d, y))
        out["t2"] = t2
        bh = g("band_h")
        yb = t2[-1][1] + 0.3
        db = t2[-1][0] + 1.0
        if bh > 0.2:
            out["band"] = (db, yb, yb + bh)
            out["band_floor"] = (t2[-1][0], db, t2[-1][1])
        prev = t2
        du = g("up_d")
        yu = max(g("up_y"), (yb + bh if bh > 0.2 else prev[-1][1]) + 2.5
                 - max(0.0, prev[-1][0] - du) * g("up_rise") / g("up_tread"))
        rowsu = int(round(g("up_rows")))
        if lp is not None:
            # the rows, their walk and the wall behind them up to the roof keep inside the shell (b81 stream-stadium)
            ytop = yu + fh + gap + rowsu * g("up_rise")
            reach = min(self.facade_depth(lp) - 1.0, self.shell_depth(lp, [yu] + self.rim_heights(ytop)))
            room = reach - p["rim"]["walk"] * 0.5 - 0.7 - (du + 0.4)
            rowsu = max(0, min(rowsu, int(room / g("up_tread"))))
            if self.window_zone(lp):
                rowsu = 0
        if rowsu < 2:
            # no 300 level (the window's end): the 200 level's back wall and a walk behind it, where the glass stands
            y = (yb + bh) if bh > 0.2 else t2[-1][1]
            dback = (db if bh > 0.2 else t2[-1][0]) + 0.3
            walk_end = dback + p["rim"]["walk"]
            if lp is not None:
                walk_end = min(walk_end, self.facade_depth(lp) - 1.0, self.shell_depth(lp, self.rim_heights(y)))
            out["rim"] = (dback, y, y + g("back_wall"), max(dback + 0.3, walk_end))
            return out
        out["up_fascia"] = (du, yu, yu + fh)
        slope = g("up_rise") / g("up_tread")
        dback = max(prev[-1][0] + 0.5, du + 0.5)
        yback = yu + (dback - du) * slope - 1.4 * (1.0 if dback > du + 2.0 else 0.0)
        yback = max(yback, prev[-1][1] + 2.2)
        out["back3"] = (dback, prev[-1][1], yback - 0.02)
        out["up_soffit_slope"] = ((du + 0.02, yu), (dback, yback))
        d, y = du + 0.4, yu + fh + gap
        upd = [(d, y)]
        for _i in range(rowsu):
            d += g("up_tread")
            y += g("up_rise")
            upd.append((d, y))
        out["upper"] = upd
        rim = p["rim"]
        walk_end = d + 0.3 + rim["walk"]
        if lp is not None:
            walk_end = min(walk_end, self.facade_depth(lp) - 1.0, self.shell_depth(lp, self.rim_heights(y)))
        out["rim"] = (d + 0.3, y, y + g("back_wall"), max(d + 0.6, walk_end))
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
    #: b81 stream-stadium: searched again for the bowl built from photographs (its lower rows start closer to the field).
    CUTAWAY = (44.0, 12.0, 0.00)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        self.light_points = []
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"mb_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "mb"
        self._roof()
        self._lights()
        self._halo()
        self._window(loop, secs)
        self._column()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    def mesh(self, name):
        if name.startswith("mb_bowl_"):
            name = getattr(self, "prefix", "mb_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    # -- the seats: red on every level -------------------------------------------------------------------------------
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
        for mat, i0, i1 in (("mb_seat_front", 0, a), ("mb_seat_mid", a, b), ("mb_seat_back", b, len(ks) - 1)):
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
            self._rows_surface(m, "mb_seat", lps, prof, 2)
            self._crowd(m, lps, prof)

    # -- the bowl -----------------------------------------------------------------------------------------------
    def _bowl(self, loop, secs):
        p = self.p
        m = self.mesh("mb_bowl_a")
        wall = p["wall"]["height"]
        m.grid("mb_wall", [[(lp.x, 0.0, lp.z) for lp in loop], [(lp.x, wall, lp.z) for lp in loop]],
               [[(lp.s / (8 * wall), 1.0) for lp in loop], [(lp.s / (8 * wall), 0.0) for lp in loop]], facing=toward_field)
        first = [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]
        wall_top = [(lp.x, wall, lp.z) for lp in loop]
        m.grid("mb_concrete", [wall_top, first], [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.15) for lp in loop]],
               facing=up_toward_field)
        lower = [sec["lower"] for sec in secs]
        self._rows_surface(m, "mb_seat", loop, lower, 2)
        self._crowd(m, loop, lower, ceiling=self.soffit_ceiling(secs))
        self._portals(m, loop, secs, "lower", p["portals"]["lower_row"])
        self._band(m, "LIGHT_mb_concourse", loop, secs, "lower_back", 0.0, 1.0, u_per_m=1 / 8.0)
        m2 = self.mesh("mb_bowl_b")
        self._ledge(m2, "mb_concrete", loop, secs, "soffit2", down)
        self._band(m2, "LIGHT_mb_ribbon", loop, secs, "ribbon", 0.0, 0.5, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m2, loop, secs, "t2")
        self._band(m2, "LIGHT_mb_glass", loop, secs, "band", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m2, "mb_concrete", loop, secs, "band_floor", up)
        m4 = self.mesh("mb_bowl_d")
        self._band(m4, "LIGHT_mb_concourse", loop, secs, "back3", 0.0, 1.0, u_per_m=1 / 8.0)
        for run in self._runs(secs, "up_soffit_slope"):
            lps = [loop[i] for i in run]
            ss = [secs[i]["up_soffit_slope"] for i in run]
            m4.grid("mb_concrete", [[self.at(lp, *a) for lp, (a, b) in zip(lps, ss)],
                                    [self.at(lp, *b) for lp, (a, b) in zip(lps, ss)]],
                    [[(lp.s / 8.0, 0.0) for lp in lps], [(lp.s / 8.0, 0.4) for lp in lps]], facing=down)
        self._band(m4, "LIGHT_mb_ribbon", loop, secs, "up_fascia", 0.5, 1.0, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m4, loop, secs, "upper")
        for run in self._runs(secs, "upper", lambda sec: len(sec["upper"]) > p["portals"]["upper_row"] + 1):
            self._portals(m4, [loop[i] for i in run], [secs[i] for i in run], "upper", p["portals"]["upper_row"])
        # the rim: the top concourse's back wall and its walk, and behind them the dark structure up to the roof
        for run in self._runs(secs, "rim"):
            lps = [loop[i] for i in run]
            rims = [secs[i]["rim"] for i in run]
            m4.grid("LIGHT_mb_concourse", [[self.at(lp, r[0], r[1]) for lp, r in zip(lps, rims)],
                                           [self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 1.0) for lp in lps], [(lp.s / 8, 0.0) for lp in lps]], facing=toward_field)
            m4.grid("mb_concrete", [[self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)],
                                    [self.at(lp, r[3], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 0) for lp in lps], [(lp.s / 8, 0.4) for lp in lps]], facing=up)
            sub = []
            for lp, r in list(zip(lps, rims)) + [(None, None)]:
                if lp is not None and not self.window_glass(lp):
                    sub.append((lp, r))
                    continue
                if len(sub) >= 2:
                    tops = [self.roof_height(*self.at(q_, r_[3], 0.0)[::2]) - 0.3 for q_, r_ in sub]
                    # b81 stream-stadium: the roof edge's translucent panels on their steel (the 2024 interiors: a
                    # pale band over the 300 level's back rows), 8 m a repeat each way; the black wall here read as
                    # a hole round the top of the bowl on the stream (0:28:50)
                    m4.grid("mb_skylight", [[self.at(q_, r_[3], r_[2]) for q_, r_ in sub],
                                            [self.at(q_, r_[3], t) for (q_, r_), t in zip(sub, tops)]],
                            [[(q_.s / 8, (t - r_[2]) / 8.0) for (q_, r_), t in zip(sub, tops)],
                             [(q_.s / 8, 0.0) for q_, _r in sub]], facing=toward_field)
                sub = []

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
            m.quad("mb_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, n=n: -n)

    # -- the roof -------------------------------------------------------------------------------------------------
    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        return sm._ring_polyline(P, n)

    def roof_height(self, x, z):
        """The roof's underside over (x, z): the fixed roof's dark steel from the eave at the outline up to the rim of the
        opening, then the closed panels' cone to the apex."""
        q = self.p["roof"]
        r = math.hypot(x, z)
        R0 = q["oculus_r"]
        if r <= R0:
            return q["rim"] + (q["apex"] - q["rim"]) * (1.0 - r / R0)
        ring = self.__dict__.get("_eave_polar")
        if ring is None:
            pts, _pos = self.facade_ring(360)
            P = np.array(pts)
            ang = math.np_arctan2(P[:, 1], P[:, 0])
            order = np.argsort(ang)
            ring = (ang[order], math.np_hypot(P[:, 0], P[:, 1])[order])
            self._eave_polar = ring
        a, rr = ring
        Ro = float(np.interp(math.atan2(z, x), a, rr, period=2 * math.pi))
        f = min(1.0, max(0.0, (r - R0) / max(1e-6, Ro - R0)))
        return q["rim"] + (q["eave"] - q["rim"]) * f

    def _outline_at(self, frac):
        """(x, z) on the OSM facade outline at a normalised arc position (the same start and direction as
        ``facade_ring``)."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        if np.allclose(P[0], P[-1]):
            P = P[:-1]
        C = np.vstack([P, P[:1]])
        seg = math.np_norm(np.diff(C, axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        u = (frac % 1.0) * cum[-1]
        i = min(int(np.searchsorted(cum, u, side="right") - 1), len(seg) - 1)
        t = (u - cum[i]) / max(seg[i], 1e-9)
        p = C[i] * (1 - t) + C[i + 1] * t
        return float(p[0]), float(p[1])

    def petal_layout(self):
        """The facade's eight units, irregular (pass 3; see ``PARAMS["facade"]``): unit k runs from corner k through tip
        k to corner k + 1. Returns dict(corners=[dict(base=(x, z), top=(x, y, z))], tips=[(x, y, z)], centre=(x, z)):
        a corner's base is its point on the outline, its top that point pushed out by its lean at its height; a tip is
        its point on the outline at its height over the plaza."""
        lay = self.__dict__.get("_petal_layout")
        if lay is not None:
            return lay
        q = self.p["facade"]
        pts = [self._outline_at((i + q["shifts"][i]) / 16.0) for i in range(16)]
        cx, cz = (float(v) for v in np.mean(pts, axis=0))
        corners, tips = [], []
        for k in range(8):
            x, z = pts[2 * k]
            v = np.array([x - cx, z - cz]); v /= max(1e-9, math.np_norm(v))
            o = q["corner_out"][k]
            corners.append(dict(base=(x, z), top=(float(x + v[0] * o), q["corner_y"][k], float(z + v[1] * o))))
            tx, tz = pts[2 * k + 1]
            tips.append((tx, GRADE + q["tip_y"][k], tz))
        lay = dict(corners=corners, tips=tips, centre=(cx, cz))
        self._petal_layout = lay
        return lay

    def petal_triangles(self):
        """[(unit, kind, [3 points])]: each unit's metal petal (tip-down from its two top corners to its tip) and the
        glass either side of it (tip-up from the band's top to a top corner), before the east face turns them over."""
        lay = self.petal_layout()
        C, T = lay["corners"], lay["tips"]
        yb = GRADE + self.p["facade"]["base"]
        out = []
        for k in range(8):
            a, c = C[k], C[(k + 1) % 8]
            b = T[k]
            ta, tc = a["top"], c["top"]
            out.append((k, "petal", [ta, tc, b]))
            out.append((k, "glass_l", [(a["base"][0], yb, a["base"][1]), b, ta]))
            out.append((k, "glass_r", [b, (c["base"][0], yb, c["base"][1]), tc]))
        return out

    def _section_segments(self, y):
        """The facade's triangles cut at height y: [((x0, z0), (x1, z1))] (cached by height)."""
        cache = self.__dict__.setdefault("_section_cache", {})
        key = round(float(y), 3)
        if key in cache:
            return cache[key]
        segs = []
        for _k, _kind, tri in self.petal_triangles():
            pts = [np.array(p_, float) for p_ in tri]
            cut = []
            for i in range(3):
                p0, p1 = pts[i], pts[(i + 1) % 3]
                if (p0[1] - y) * (p1[1] - y) < 0:
                    t = (y - p0[1]) / (p1[1] - p0[1])
                    q_ = p0 + (p1 - p0) * t
                    cut.append((float(q_[0]), float(q_[2])))
            if len(cut) == 2:
                segs.append(cut)
        cache[key] = segs
        return segs

    def facade_section_radius(self, y, angles):
        """The facade's radius from the layout's centre at height y along each angle (radians, game plan angle
        atan2(z, x)): the nearest crossing of that bearing with the facade's triangles cut at y."""
        segs = self._section_segments(y)
        cx, cz = self.petal_layout()["centre"]
        out = []
        for a in angles:
            d = np.array([math.cos(a), math.sin(a)])
            best = None
            for (x0, z0), (x1, z1) in segs:
                e = np.array([x1 - x0, z1 - z0])
                M = np.array([[d[0], -e[0]], [d[1], -e[1]]])
                det = float(math.np_det(M))
                if abs(det) < 1e-9:
                    continue
                t, u = math.np_solve(M, np.array([x0 - cx, z0 - cz]))
                if t > 0 and -1e-6 <= u <= 1 + 1e-6 and (best is None or t < best):
                    best = float(t)
            out.append(best if best is not None else float("inf"))
        return out

    def petal_tops(self):
        """[(x, z)] of the eight corners' tops (where the petals turn over the roofline)."""
        return [(c["top"][0], c["top"][2]) for c in self.petal_layout()["corners"]]

    # -- the shell: nothing inside may show through the facade ----------------------------------------------------
    #: b81 stream-stadium: the top
    #: concourse's dark back wall stood on the OSM outline, but the petals lean in and their chords cut inside it, so
    #: the wall came through the metal as black slits and blobs in the flyover. Every surface inside now keeps
    #: ``SHELL_MARGIN`` metres inside the facade's own section at its height.
    SHELL_MARGIN = 0.8

    def shell_radius(self, x, z, y):
        """(radius of (x, z) from the layout's centre, the facade's radius along that bearing at height y). Below the
        glass band's top the shell is the OSM outline (``facade_depth`` keeps the bowl inside it)."""
        cx, cz = self.petal_layout()["centre"]
        r = math.hypot(x - cx, z - cz)
        if y <= GRADE + self.p["facade"]["base"] + 0.5:
            return r, float("inf")
        return r, self.facade_section_radius(float(y), [math.atan2(z - cz, x - cx)])[0]

    def pull_inside(self, x, z, y, margin=None):
        """(x, z) moved toward the layout's centre just far enough to lie ``margin`` inside the shell at height y."""
        margin = self.SHELL_MARGIN if margin is None else margin
        r, R = self.shell_radius(x, z, y)
        if not math.isfinite(R) or r <= R - margin or r < 1e-6:
            return float(x), float(z)
        cx, cz = self.petal_layout()["centre"]
        f = max(0.0, R - margin) / r
        return float(cx + (x - cx) * f), float(cz + (z - cz) * f)

    def shell_depth(self, lp, ys, margin=None):
        """How far out along a wall-line point's normal a surface may stand while it keeps ``margin`` inside the shell
        at every height in ys (at most the OSM outline's ``facade_depth``)."""
        margin = self.SHELL_MARGIN if margin is None else margin
        top = self.facade_depth(lp)

        def ok(d):
            x, z = lp.x + lp.nx * d, lp.z + lp.nz * d
            for y in ys:
                r, R = self.shell_radius(x, z, y)
                if r > R - margin:
                    return False
            return True
        if ok(top):
            return top
        lo, hi = 0.0, top
        for _i in range(28):
            mid = (lo + hi) / 2
            if ok(mid):
                lo = mid
            else:
                hi = mid
        return lo

    def rim_heights(self, y):
        """The heights a rim at floor height y must clear: its walk, its back wall and the dark wall behind it up to
        the roof's underside (which meets the facade at the eave)."""
        top = max(y + 3.0, self.p["roof"]["eave"] + 1.5)
        return [float(v) for v in np.linspace(y, top, 7)]

    def _roof(self):
        """The roof. From below: the fixed roof's dark steel from the eave at the outline up to the opening's edge, and
        the eight closed panels of the pinwheel over the opening (the Commons roof photos, closed: a web of steel over the
        translucent panels), the ring truss's inner face between them. From above (main's pass-2 note on the aerials): the
        silver petals ARE the roofline, sloping in from the facade's top edge in facets up to a narrow white ring round the
        opening, and the pinwheel's eight dark panels on their steel in the middle, up to the apex. Pass 3: each facet
        starts at its corner's own height, the ring stands proud of them (its outer wall to ``ring_top``), and the
        underside's outer edge keeps inside the facade (``eave_inset`` in from the petals' section at the eave)."""
        q = self.p["roof"]
        N = q["points"]
        ring, _pos = self.facade_ring(N)
        R0 = q["oculus_r"]
        cx0, cz0 = self.petal_layout()["centre"]
        sec = self.facade_section_radius(q["eave"], [math.atan2(z - cz0, x - cx0) for x, z in ring])
        und = self.meshes.setdefault("mb_roof_under", Mesh("mb_roof_under"))
        top = self.meshes.setdefault("mb_roof_top", Mesh("mb_roof_top"))
        rows_u, uvs = [], []
        K = q["rings"]
        for k in range(K + 1):
            f = k / K
            ru, uv = [], []
            for j, (x, z) in enumerate(list(ring) + [ring[0]]):
                a = math.atan2(z, x)
                Ro = math.hypot(x, z)
                # the outer edge on the outline, or inside the facade where the petals' chords cut in (pass 3)
                ao = math.atan2(z - cz0, x - cx0)
                so = sec[j % len(sec)]
                edge = np.array([cx0 + (so - q["eave_inset"]) * math.cos(ao), cz0 + (so - q["eave_inset"]) * math.sin(ao)])
                Re = min(Ro, float(math.np_hypot(*edge))) if math.isfinite(so) else Ro
                r = Re + (R0 - Re) * f
                px, pz = r * math.cos(a), r * math.sin(a)
                ru.append((px, self.roof_height(px, pz) if (f > 0 or Re < Ro - 1e-6) else q["eave"], pz))
                uv.append((j * .25, f * 4.0))
            rows_u.append(ru); uvs.append(uv)
        und.grid("mb_ring", rows_u, uvs, facing=down)
        self.rim_ring = rows_u[-1]
        circ = [(R0 * math.cos(2 * math.pi * j / 64), R0 * math.sin(2 * math.pi * j / 64)) for j in range(65)]
        # the ring truss's inner face round the opening, from the pinwheel's underside up to the ring (seen from inside)
        und.grid("mb_ring", [[(x, q["rim"], z) for x, z in circ], [(x, q["ring_top"], z) for x, z in circ]],
                 [[(j / 8.0, 1.0) for j in range(65)], [(j / 8.0, 0.0) for j in range(65)]],
                 facing=lambda p_: np.array([-p_[0], 0.0, -p_[2]]))
        # the petals over the top: facets from the eight petal tops at the facade's edge in to eight points on the ring
        # (each petal a triangle to the ring point at its middle, the triangles between them to two ring points)
        T3 = [c["top"] for c in self.petal_layout()["corners"]]
        T = [(p_[0], p_[2]) for p_ in T3]
        n8 = len(T)
        # the ring points' octagon circumscribes the ring: its edges pass ``ring_w`` outside the opening's circle
        Rr = (R0 + q["ring_w"]) / math.cos(math.pi / 8)
        Ipts = []
        for k in range(n8):
            ax, az = T[k]; bx, bz = T[(k + 1) % n8]
            ang = math.atan2((az + bz) / 2, (ax + bx) / 2)
            Ipts.append((Rr * math.cos(ang), Rr * math.sin(ang)))
        ry, rt = q["ring_y"], q["ring_top"]

        def facet(mat, P3):
            p0, p1, p2 = (np.array(v_, float) for v_ in P3)
            n_ = np.cross(p1 - p0, p2 - p0)
            if n_[1] < 0:
                n_ = -n_
                p1, p2 = p2, p1
            n_ = n_ / max(1e-9, math.np_norm(n_))
            pl = lambda v_: (float(v_[0]) / 30.0, float(v_[2]) / 30.0)  # noqa: E731
            top.strip(mat, [top.v(tuple(v_), pl(v_), tuple(n_)) for v_ in (p0, p1, p2)])
        for k in range(n8):
            a3, b3 = T3[k], T3[(k + 1) % n8]
            i0_, i1_ = Ipts[k], Ipts[(k + 1) % n8]
            facet("mb_panel_top", [a3, b3, (i0_[0], ry, i0_[1])])
            # between two petals the dark ribbed walls of the 2017 aerial (Commons), not more of the same light metal
            facet("mb_wedge", [b3, (i1_[0], ry, i1_[1]), (i0_[0], ry, i0_[1])])
            # the ring's outer wall over this edge of the octagon, up from where the facets meet it (pass 3: proud)
            o_ = np.array([(i0_[0] + i1_[0]) / 2, 0.0, (i0_[1] + i1_[1]) / 2])
            top.quad("mb_wedge", (i0_[0], ry, i0_[1]), (i1_[0], ry, i1_[1]), (i1_[0], rt, i1_[1]), (i0_[0], rt, i0_[1]),
                     (0, 1), (1, 1), (1, 0.8), (0, 0.8), facing=lambda p_, o_=o_: o_)
        # the narrow ring: from the ring points in to the opening's circle, flat, and its outer lip
        ringp = [None]*65
        slots = [round(math.atan2(z,x)*32/math.pi) % 64 for x,z in Ipts]
        for i, start in enumerate(slots):
            stop = slots[(i+1) % n8]
            length = (stop-start) % 64
            A, B = np.array(Ipts[i]), np.array(Ipts[(i+1) % n8])
            for j in range(length):
                ringp[(start+j) % 64] = tuple(A + (B-A)*(j/length))
        ringp[-1] = ringp[0]
        top.grid("mb_roof_top", [[(x, rt, z) for x, z in ringp], [(x, rt, z) for x, z in circ]],
                 [[(j / 8.0, 0.0) for j in range(65)], [(j / 8.0, 0.2) for j in range(65)]], facing=up)
        top.grid("mb_roof_top", [[(x, rt, z) for x, z in circ], [(x, rt + 0.4, z) for x, z in circ]],
                 [[(j / 8.0, 0.0) for j in range(65)], [(j / 8.0, 0.1) for j in range(65)]],
                 facing=lambda p_: np.array([-p_[0], 0.0, -p_[2]]))
        # the eight panels, closed: from below each a fan over its eighth of the opening from the circle to the apex (it
        # follows the circle, so no gap opens against the fixed roof), a dark steel blade along its leading edge turned
        # ``twist`` degrees round (the pinwheel); from above the same panels from the ring up to the apex's top, dark
        # translucent on their steel
        P8, F = 8, 8                    # 64 steps round the circle, as the ring's lip and inner face, so no sliver opens
        apex_u = np.array([0.0, q["apex"], 0.0])
        apex_t = np.array([0.0, q["apex_top"], 0.0])
        for k in range(P8):
            a0 = 2 * math.pi * k / P8
            angs = [a0 + (2 * math.pi / P8) * j / F for j in range(F + 1)]
            arc = [np.array([R0 * math.cos(a), q["rim"], R0 * math.sin(a)]) for a in angs]
            arc_t = [np.array([R0 * math.cos(a), rt + 0.4, R0 * math.sin(a)]) for a in angs]
            for j in range(F):
                A, B = arc[j], arc[j + 1]
                # planar UVs: the steel web reads as one lattice across the panels (u6's roof rule: no rings)
                pl = lambda v_: (float(v_[0]) / 22.0, float(v_[2]) / 22.0)  # noqa: E731
                i_ = [und.v(tuple(A), pl(A), (0.0, -1.0, 0.0)), und.v(tuple(B), pl(B), (0.0, -1.0, 0.0)),
                      und.v(tuple(apex_u), pl(apex_u), (0.0, -1.0, 0.0))]
                n_ = np.cross(B - A, apex_u - A)
                und.strip("mb_roof_under", i_ if n_[1] < 0 else [i_[0], i_[2], i_[1]])
                At, Bt = arc_t[j], arc_t[j + 1]
                n_t = np.cross(Bt - At, apex_t - At)
                n_t = n_t if n_t[1] > 0 else -n_t
                n_t = n_t / math.np_norm(n_t)
                t_ = [top.v(tuple(At), pl(At), tuple(n_t)), top.v(tuple(Bt), pl(Bt), tuple(n_t)),
                      top.v(tuple(apex_t), pl(apex_t), tuple(n_t))]
                top.strip("mb_pinwheel", t_ if np.cross(Bt - At, apex_t - At)[1] > 0 else [t_[0], t_[2], t_[1]])
            # One deep girder on the common seam of each petal pair.
            e0 = arc[0]
            e1 = apex_u
            und.quad("mb_truss", e0-[0,.15,0], e1-[0,3.2,0], e1, e0,
                     (0,.99), (6,.99), (6,.51), (0,.51), facing=down)
            # Fold the outside seam down to the membrane at both ends.
            start = arc_t[0]
            ridge = (start + apex_t)*.5 + [0.,.44,0.]
            for neighbor in (arc_t[1], np.array([R0*math.cos(a0-math.pi/32),rt+.4,R0*math.sin(a0-math.pi/32)])):
                base = start*.86 + neighbor*.14
                folded = [top.v(tuple(p), uv) for p, uv in zip(
                    (start, base, ridge, apex_t), ((0.,0.), (1.,0.), (0.,.5), (.5,1.)))]
                for indices in (folded[:3], [folded[2], folded[1], folded[3]]):
                    top.strip("mb_roof_top", indices[::-1] if neighbor is arc_t[1] else indices)

    def _lights(self):
        """Eight banks on the inner catwalk. The ends of the radial
        trusses bear on the actual rim wall, not the exterior outline."""
        m = self.meshes.setdefault("mb_lights", Mesh("mb_lights"))
        halo = self.p["halo"]
        r, y = halo["r"], halo["bottom"]
        crown = y + halo["h"] + .6
        count = halo["panels"] * halo["sub"]
        angles = [2 * math.pi * i / count for i in range(count)] + [0.]
        ring = lambda R, Y: [np.array([R*math.cos(a), Y, R*math.sin(a)]) for a in angles]
        inward = lambda p: np.array([-p[0],0.,-p[2]])

        def course(mat, A, B, repeats, facing, v=(.49,.01)):
            m.grid(mat, [A,B], [[(j * repeats / count, t) for j in range(count+1)] for t in v], facing=facing)

        # The thin structural ring is visible through the oculus, above
        # the screen. A separate maintenance walk runs under its back.
        course("mb_truss", ring(r,crown), ring(r,self.roof_height(r,0)), 40, inward, (.99,.51))
        course("mb_black", ring(r,crown), ring(r+1.2,crown), 48, up)
        course("mb_truss", ring(r+1.2,y-.5), ring(58.,y-.5), 48, down)
        course("mb_truss", ring(58.,y-.5), ring(58.,y+1.15), 48, inward)
        for j in range(0,count,2):
            a = angles[j]
            v = np.array([math.cos(a),0.,math.sin(a)])
            p = v*(r+1.2) + [0,y+3.5,0]
            b = v*58 + [0,y+1.15,0]
            m.quad("mb_frame",p,b,b+[0,.25,0],p+[0,.25,0],(0,0),(1,0),(1,1),(0,1),facing=down)

        # Two continuous chords join the radial webs, with the light
        # banks attached at the outside edge of the access deck.
        bot, top = ring(82.,57.), ring(82.,66.)
        course("mb_truss",bot,top,32,inward)
        course("mb_ring",ring(80.6,57.),bot,32,down)
        course("mb_rail",ring(80.6,57.),ring(80.6,57.95),64,inward,(1.,0.))
        inner_lo, inner_hi = ring(r+1.2,68.), ring(r+1.2,crown)
        for j in range(0,count,2):
            m.quad("mb_truss",inner_lo[j],bot[j],top[j],inner_hi[j],
                   (0,.49),(1.5,.49),(1.5,.01),(0,.01),facing=down)
        for lp, sec in zip(self.loop[:-1],self.secs[:-1]):
            if "upper" not in sec:
                continue
            x, h, z = self.at(lp,sec["rim"][3],sec["_top"])
            j = round(math.atan2(z,x)*count/(2*math.pi)) % count
            A = np.array([x,h-5.,z])
            B = bot[j]
            length = math.dist(A,B)
            span = max(2,round(length/11.))
            m.quad("mb_truss",A,B,top[j],A+[0,5.,0],
                   (0,.49),(span,.49),(span,.01),(0,.01),facing=toward_field)
            # A narrow flange along the lower edge of the web.
            tip = B + (bot[j+1] - B)*.055
            points = [m.v(tuple(p), uv, (0.,-1.,0.)) for p, uv in
                      zip((A,B,tip), ((0.,0.),(span,0.),(span,.12)))]
            m.strip("mb_ring", points if np.cross(B-A,tip-A)[1] < 0. else points[::-1])
        for j in range(count):
            if j % 6 not in (0,1,4,5):
                continue
            A, B = bot[j], bot[j+1]
            # Each housing shares its upper mounting edge with the rail.
            p, q = A*.92+B*.08, A*.08+B*.92
            L = (A+B)*.01 - [0,2.05,0]
            m.quad("LIGHT_mb_lights",p+L,q+L,q,p,(0,1),(1,1),(1,0),(0,0),facing=down)
            self.light_points.append(tuple((p+q+L)*.5))

    # -- the Halo --------------------------------------------------------------------------------------------------
    #: the live feed fills u 0 to 0.625, v 0 to 0.875 of the jumbo_tron render target (PROVED OFFLINE by u5 and u6); a
    #: panel shows the band of it at the picture's own aspect (the middle rows of the picture, where the play is)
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

    def halo_angle(self, k):
        """The centre angle (game angle, atan2(z, x)) of the Halo's panel k: panel 0 faces the south stands from +x."""
        return 2 * math.pi * k / self.p["halo"]["panels"]

    def _halo(self):
        """The Halo: a ring round the opening, its inside the live picture (every odd panel, at the picture's aspect) and
        the club graphics (every even panel: the ones at +x and -x carry the game's digits); black outside, black
        frames top and bottom; the jumbo markers on the two feed panels over the ends."""
        q = self.p["halo"]
        m = self.meshes.setdefault("mb_halo", Mesh("mb_halo"))
        self.markers["jumbo"] = []
        r, h, y0, K, S = q["r"], q["h"], q["bottom"], q["panels"], q["sub"]
        y1 = y0 + h
        arc = 2 * math.pi * r / K
        (U0, U1), (V0, V1) = self.board_crop(arc / h)
        self.halo_frames = []
        for k in range(K):
            ac = self.halo_angle(k)
            a0, a1 = ac - math.pi / K, ac + math.pi / K
            angs = [a0 + (a1 - a0) * j / S for j in range(S + 1)]
            inner = [(r * math.cos(a), r * math.sin(a)) for a in angs]
            outer = [((r + 1.2) * math.cos(a), (r + 1.2) * math.sin(a)) for a in angs]
            inward = lambda p_: np.array([-p_[0], 0.0, -p_[2]])  # noqa: E731
            outward = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
            # u runs WITH the angle: seen from inside, the game's screen right is cross(view, up), the direction of
            # increasing angle (PROVED IN GAME, the pair lab's fly-016: the digits laid along it read left to right,
            # while pass 1's panels, u against the angle, read mirrored and the feed showed the frame mirrored)
            us = [j / S for j in range(S + 1)]
            if k % 2 == 1:
                m.grid("jumbo_tron", [[(x, y0, z) for x, z in inner], [(x, y1, z) for x, z in inner]],
                       [[(U0 + (U1 - U0) * u, V1) for u in us], [(U0 + (U1 - U0) * u, V0) for u in us]], facing=inward)
            else:
                # the two panels over the sidelines carry the game's digits in their dark window (the texture's top
                # half); the other four the club layout without a window (its bottom half)
                hv0, hv1 = HALO_DIGIT_V if abs(math.sin(ac)) <= 0.5 else HALO_CLUB_V
                m.grid("LIGHT_mb_halo", [[(x, y0, z) for x, z in inner], [(x, y1, z) for x, z in inner]],
                       [[(u, hv1) for u in us], [(u, hv0) for u in us]], facing=inward)
            # the ring's outer side is open steelwork (the 2018 photo from the seats under the window), not a plain black band
            m.grid("mb_ring", [[(x, y0 - q["frame"], z) for x, z in outer], [(x, y1 + 0.6, z) for x, z in outer]],
                   [[(1.5 * j / S, 1.0) for j in range(S + 1)], [(1.5 * j / S, 0.) for j in range(S + 1)]], facing=outward)
            m.grid("mb_black", [[(x, y0 - q["frame"], z) for x, z in inner], [(x, y0 - q["frame"], z) for x, z in outer]],
                   [[(j / S, 0.0) for j in range(S + 1)], [(j / S, 0.2) for j in range(S + 1)]], facing=down)
            m.grid("mb_black", [[(x, y0 - q["frame"], z) for x, z in inner], [(x, y0, z) for x, z in inner]],
                   [[(j / S, 0.0) for j in range(S + 1)], [(j / S, 0.1) for j in range(S + 1)]], facing=inward)
            m.grid("mb_black", [[(x, y1, z) for x, z in inner], [(x, y1 + 0.6, z) for x, z in inner]],
                   [[(j / S, 0.0) for j in range(S + 1)], [(j / S, 0.1) for j in range(S + 1)]], facing=inward)
            c = np.array([r * math.cos(ac), y0 + h / 2, r * math.sin(ac)])
            face = -np.array([math.cos(ac), 0.0, math.sin(ac)])
            right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
            self.halo_frames.append(dict(centre=c, face=face, right=right, feed=k % 2 == 1, angle=ac))
        for k in (K // 4, 3 * K // 4):
            kk = k if k % 2 == 1 else k + 1
            self.markers["jumbo"].append(tuple(self.halo_frames[kk % K]["centre"]))
        # four hangers from the opening's rim to the Halo's top at the panel seams
        st = self.meshes.setdefault("mb_halo_hangers", Mesh("mb_halo_hangers"))
        for k in range(0, K, 3):
            a = self.halo_angle(k) - math.pi / K
            p0 = np.array([(r + 0.6) * math.cos(a), y1 + 0.6, (r + 0.6) * math.sin(a)])
            p1 = np.array([(r + 0.6) * math.cos(a), self.roof_height((r + .6) * math.cos(a), (r + .6) * math.sin(a)), (r + 0.6) * math.sin(a)])
            t = np.array([-math.sin(a), 0.0, math.cos(a)]) * 0.5
            st.quad("mb_black", p0 - t, p0 + t, p1 + t, p1 - t, (0, 1), (1, 1), (1, 0), (0, 0),
                    facing=lambda p_: np.array([-p_[0], 0.0, -p_[2]]))

    # -- the window to the city ---------------------------------------------------------------------------------------
    def window_arc(self, n=15):
        """[(x, z)] of the window's glass along the outline's east curve (OSM), |x| up to half the glass width, 0.5 m inside
        the outline."""
        half = self.p["window"]["glass_w"] / 2
        ring, _pos = self.facade_ring(720)
        P = np.array([p_ for p_ in ring if p_[1] > 60.0 and abs(p_[0]) <= half + 8.0], float)
        P = P[np.argsort(P[:, 0])]
        xs = np.linspace(-half, half, n)
        zs = np.interp(xs, P[:, 0], P[:, 1]) - 0.5
        return [(float(x), float(z)) for x, z in zip(xs, zs)]

    def _window(self, loop, secs):
        """The window to the city (the east end: the 2018 photo, the Centennial Olympic Park Drive view): the glass on the
        outline's east face from the 200 level's top walk up to the roof, downtown's towers beyond it; the walk out to it
        and the side walls; the star on its black panel under the glass, over the end's middle (the 2018 photo)."""
        m = self.meshes.setdefault("mb_window", Mesh("mb_window"))
        mid = min(range(len(loop) - 1), key=lambda i: math.pow(loop[i].nz - 1, 2) + math.pow(loop[i].x / 30.0, 2))
        y0 = secs[mid]["rim"][2]
        arc = self.window_arc()
        x0, x1 = arc[0][0], arc[-1][0]
        inward = lambda p_: np.array([-p_[0], 0.0, -p_[2]])  # noqa: E731
        u = [(x - x0) / 22.0 for x, _z in arc]
        # b81 stream-stadium: the glass follows the east unit's glass as it leans in (it stood upright on the outline,
        # and its mullions came through the facade in the flyover); rows up to the roof's underside, each inside the
        # shell at its height
        K = 6
        rows, uvs = [], []
        for k in range(K + 1):
            f = k / K
            row = []
            for x, z in arc:
                top = self.roof_height(*self.pull_inside(x, z, y0)) - 0.2
                y = y0 + (top - y0) * f
                px, pz = self.pull_inside(x, z, y)
                if k == K:
                    y = self.roof_height(px, pz) - 0.2
                row.append((px, y, pz))
            rows.append(row)
            uvs.append([(uu, 1.0 - 1.65*f) for uu in u])
        m.grid("LIGHT_mb_window", rows, uvs, facing=inward)
        rim_pts = sorted((loop[i].x + loop[i].nx * secs[i]["rim"][3], loop[i].z + loop[i].nz * secs[i]["rim"][3])
                         for i in range(len(loop) - 1) if loop[i].z > 0 and loop[i].w["S"] > 0.3 and "rim" in secs[i])
        RX = np.array([p_[0] for p_ in rim_pts]); RZ = np.array([p_[1] for p_ in rim_pts])
        inner = [(x, y0 - 0.2, float(np.interp(x, RX, RZ))) for x, _z in arc]
        outer = [(px, y0 - 0.2, pz) for px, pz in (self.pull_inside(x, z - 0.2, y0 - 0.2) for x, z in arc)]
        m.grid("mb_concrete", [inner, outer], [[(x / 8.0, 0.0) for x, _z in arc], [(x / 8.0, 1.0) for x, _z in arc]], facing=up)
        # the side walls at the glass's ends, from the walk up to the roof, their outer edge inside the shell at every
        # height; light steel framing (the 2019 Peach Bowl photos), no longer a black slab
        for (xi, _yi, zi), (xo, _yo, zo), sgn in ((inner[0], outer[0], 1.0), (inner[-1], outer[-1], -1.0)):
            ytop = self.roof_height(xo, zo) - 0.3
            pts = []
            for k in range(K + 1):
                y = y0 - 0.2 + (ytop - (y0 - 0.2)) * k / K
                ex, ez = self.pull_inside(xo, zo, y)
                if k == K:
                    y = min(self.roof_height(ex, ez), self.roof_height(xi, zi)) - 0.3
                pts.append(((ex, y, ez), (xi, y, zi)))
            m.grid("mb_frame", [[a, b] for a, b in pts], [[(0.0, 1.0 - k / K), (1.0, 1.0 - k / K)] for k in range(K + 1)],
                   facing=lambda p_, s_=sgn: np.array([s_, 0.0, 0.0]))
        # the star on its black panel over the east 200 level's suites, over the end's middle, facing the field (the 2018
        # photo: a black square with the star under the window)
        q = self.p["facade"]
        d = q["star_d"] * 0.5
        sec = secs[mid]
        band = sec.get("band") or (sec["rim"][0], sec["rim"][1] - 3.0, sec["rim"][1])
        yb = band[1] + 0.6
        zc = loop[mid].z + band[0] - 0.35
        zc2 = zc - 0.05
        facing_w = lambda p_: np.array([0.0, 0.0, -1.0])  # noqa: E731
        m.quad("mb_black", (d * 0.62, yb - 0.4, zc), (-d * 0.62, yb - 0.4, zc), (-d * 0.62, yb + d + 0.4, zc),
               (d * 0.62, yb + d + 0.4, zc), (0, 1), (1, 1), (1, 0), (0, 0), facing=facing_w)
        m.quad("mb_star", (d / 2, yb, zc2), (-d / 2, yb, zc2), (-d / 2, yb + d, zc2), (d / 2, yb + d, zc2),
               (0, 1), (1, 1), (1, 0), (0, 0), facing=facing_w)
        self.window = dict(x0=x0, x1=x1, y0=y0, arc=arc, z=float(np.interp(0.0, [a for a, _b in arc], [b for _a, b in arc])))

    def _column(self):
        """The tall board by the window (the 2018 and 2019 photos: a vertical LED column at the window's north side)."""
        q = self.p["window"]
        w = getattr(self, "window", None)
        if not w:
            return
        m = self.meshes.setdefault("mb_column", Mesh("mb_column"))
        x = q["column_x"]
        z = q["column_z"]
        c = np.array([x, q["column_y0"], z])
        face = np.array([0.0, 0.0, -1.0])
        right = np.array([-1.0, 0.0, 0.0])
        hv = np.array([0.0, q["column_h"], 0.0])
        m.box("mb_black", c + hv / 2, (right, (0, 1, 0), face), (q["column_w"] / 2 + 0.3, q["column_h"] / 2 + 0.4, 0.8),
              uvscale=0.1, bottom=True)
        fc = c + face * 0.85
        A, B = fc - right * q["column_w"] / 2, fc + right * q["column_w"] / 2
        m.quad("LIGHT_mb_column", A, B, B + hv, A + hv, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        # the board's column goes on to the roof, and the grey column with the flag stands right of the middle (interior pictures)
        top = min(self.roof_height(x + e, z) for e in (-6.0, 6.0)) - 0.4
        y1c = q["column_y0"] + q["column_h"] + 0.4
        if top > y1c + 0.5:
            m.box("mb_black", np.array([x, (y1c + top) / 2, z]), (right, (0, 1, 0), face), (q["column_w"] / 2 - 0.4, (top - y1c) / 2, 0.7), uvscale=0.1)
        fx, fw = q["flag_x"], q["flag_w"]
        ftop = min(self.roof_height(fx + e, z) for e in (-5.0, 5.0)) - 0.4
        fy = q["column_y0"] - 1.0
        m.box("mb_concrete", np.array([fx, (fy + ftop) / 2, z]), (right, (0, 1, 0), face), (fw / 2, (ftop - fy) / 2, 0.8), uvscale=0.1, bottom=True)
        fh = fw * 0.86 / 0.508
        fA, fB = np.array([fx, ftop - 6.0 - fh, z - 0.9]) - right * fw * 0.43, np.array([fx, ftop - 6.0 - fh, z - 0.9]) + right * fw * 0.43
        up_ = np.array([0.0, fh, 0.0])
        m.quad("mb_flag", fA, fB, fB + up_, fA + up_, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        # the two towers either side of the glass and the bridge across it with the venue's name (m69); b81
        # stream-stadium: light steel framing (the photos), and their back corners inside the shell at every height
        tw = q["tower_w"]
        for tx in q["towers"]:
            zt = float(np.interp(tx, [a for a, _b in w["arc"]], [b for _a, b in w["arc"]], left=w["arc"][0][1],
                                 right=w["arc"][-1][1])) - tw / 2 - 1.0
            y0t = w["y0"] - 4.0
            ys = [float(v) for v in np.linspace(y0t, q["tower_y1"], 7)]
            for _i in range(80):
                corners = [(tx + sx * tw / 2, zt + tw / 2) for sx in (-1.0, 1.0)]
                if all(self.pull_inside(x, z, y) == (x, z) for x, z in corners for y in ys):
                    break
                zt -= 0.25
            m.box("mb_frame", np.array([tx, (y0t + q["tower_y1"]) / 2, zt]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
                  (tw / 2, (q["tower_y1"] - y0t) / 2, tw / 2), uvscale=0.1, bottom=True)
        xa, xb = min(q["towers"]) + tw / 2, max(q["towers"]) - tw / 2
        zb, yb_, hb = q["bridge_z"], q["bridge_y"], q["bridge_h"]
        m.box("mb_concrete", np.array([(xa + xb) / 2, yb_ - 0.3, zb + 2.0]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
              ((xb - xa) / 2, 0.3, 2.0), uvscale=0.1, bottom=True)
        m.quad("mb_black", (xb, yb_ - 0.6, zb), (xa, yb_ - 0.6, zb), (xa, yb_ + hb, zb), (xb, yb_ + hb, zb),
               (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        sw, sh = 24.0, 3.0
        m.quad("mb_name", (sw / 2, yb_ - 0.3, zb - 0.1), (-sw / 2, yb_ - 0.3, zb - 0.1), (-sw / 2, yb_ - 0.3 + sh, zb - 0.1),
               (sw / 2, yb_ - 0.3 + sh, zb - 0.1), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, -1.0]))

    # -- the facade ---------------------------------------------------------------------------------------------------
    def _facade(self):
        """The facade (the 2019 exteriors and the aerials; pass 3 on main's notes): the tall glass band round the
        concourses over the plaza on the units' chords (main: "fewer, larger glass facets": its own texture, two rows
        of big panes split on their diagonals, one repeat of four panes every ``band_u_m``), then
        the eight irregular units (``petal_layout``): each a metal petal hanging tip-down from its two top corners, glass
        rising tip-up either side of it. The window to the city is the east face's glass: that unit turns over (the
        window the tip-down glass, the two tip-up triangles either side of it metal). The star on the big south-west
        petal and on the south-east one, the venue's sign on the north-east and north-west ones (DESIGN places; the 2024
        south-west view shows the star on the big petal)."""
        q = self.p["facade"]
        lay = self.petal_layout()
        C, Tp = lay["corners"], lay["tips"]
        cx, cz = lay["centre"]
        m = self.meshes.setdefault("mb_facade", Mesh("mb_facade"))
        outward = lambda p_: np.array([p_[0] - cx, 0.0, p_[2] - cz])  # noqa: E731
        yb = GRADE + q["base"]
        # the band: on the sixteen points' chords, three steps each, its top at the band's height at the corners and at
        # each tip's own height
        stops = []
        for k in range(8):
            stops.append((C[k]["base"][0], yb, C[k]["base"][1]))
            stops.append((Tp[k][0], Tp[k][1], Tp[k][2]))
        stops.append(stops[0])
        band = []
        for i in range(16):
            p0, p1 = np.array(stops[i], float), np.array(stops[i + 1], float)
            for t in (0.0, 1 / 3, 2 / 3):
                band.append(p0 + (p1 - p0) * t)
        band.append(np.array(stops[0], float))
        L = np.concatenate([[0.0], np.cumsum([math.dist((a[0], a[2]), (b[0], b[2])) for a, b in zip(band[:-1], band[1:])])])
        m.grid("mb_glass_base", [[(float(p_[0]), GRADE - 0.5, float(p_[2])) for p_ in band],
                                [(float(p_[0]), float(p_[1]), float(p_[2])) for p_ in band]],
               [[(s_ / q["band_u_m"], 1.0) for s_ in L], [(s_ / q["band_u_m"], 0.0) for s_ in L]], facing=outward)
        win = getattr(self, "window", None)
        metal_tris = []
        for k, kind, tri in self.petal_triangles():
            b = Tp[k]
            east = win is not None and b[2] > 100.0 and abs(b[0]) < win["x1"] + 10.0
            mat = ("mb_glass_window" if kind == "petal" else "mb_panel") if east else \
                ("mb_panel" if kind == "petal" else "mb_glass_out")
            p0, p1, p2 = (np.array(v_, float) for v_ in tri)
            n_ = np.cross(p1 - p0, p2 - p0)
            o = outward(p0)
            if float(math.np_matmul(n_, o)) < 0:
                n_ = -n_
                p1, p2 = p2, p1
            n_ = n_ / max(1e-9, math.np_norm(n_))
            # A triangle may have had its winding reversed above.
            # Keep the UV at the tip attached to its vertex.
            tip_down = kind == "petal"
            left, right, tip = (np.array(v, float) for v in tri)
            if tip_down:
                uvs_ = [(0.,0.),(1.,0.),(.5,1.)]
            else:
                uvs_ = [(0.,1.),(1.,1.),(.5,0.)]
            if math.dist(p1, tip) < .001:
                uvs_[1], uvs_[2] = uvs_[2], uvs_[1]
            if tip_down:
                # Folded silver edge trim on the inverted triangles.
                outer = [left, tip, right, left]
                centre = (left + tip + right) / 3
                ridge = [v + n_*.36 for v in outer]
                inner = [v + (centre-v)*.034 + n_*.36 for v in outer]
                m.grid("mb_panel", [outer, ridge, inner],
                       [[(i,t) for i in range(4)] for t in (0.,.025,.08)], facing=outward)
            ids = [m.v(tuple(p0), uvs_[0], tuple(n_)), m.v(tuple(p1), uvs_[1], tuple(n_)), m.v(tuple(p2), uvs_[2], tuple(n_))]
            m.strip(mat, ids)
            if mat == "mb_panel":
                metal_tris.append((np.array(tri, float), n_, k, kind))
        # the star and the sign on the metal petals facing south-west (the big one) and south-east (the star) and
        # north-east and north-west (the sign): each at its triangle's incentre, upright in the triangle's plane, sized to
        # its incircle, a little proud of it. Game plan angle = compass bearing - 349.5 degrees (+x north-north-west).
        sg = self.meshes.setdefault("mb_signs", Mesh("mb_signs"))
        places = [(math.radians(220.0 - 349.5), "mb_star", q["star_big_d"]),
                  (math.radians(126.0 - 349.5), "mb_star", q["star_d"]),
                  (math.radians(40.0 - 349.5), "mb_sign", None), (math.radians(306.0 - 349.5), "mb_sign", None)]
        used = set()
        self.sign_places = []
        for ang, what, dia in places:
            def off(k):
                c_ = metal_tris[k][0].mean(axis=0)
                return abs(((math.atan2(c_[2], c_[0]) - ang + math.pi) % (2 * math.pi)) - math.pi)
            k = min((k for k in range(len(metal_tris)) if k not in used and metal_tris[k][3] == "petal"), key=off)
            used.add(k)
            T, nrm, unit, _kind = metal_tris[k]
            A_, B_, C_ = T
            la, lb, lc = math.np_norm(B_ - C_), math.np_norm(C_ - A_), math.np_norm(A_ - B_)
            inc = (la * A_ + lb * B_ + lc * C_) / (la + lb + lc)
            area = 0.5 * math.np_norm(np.cross(B_ - A_, C_ - A_))
            rin = 2 * area / (la + lb + lc)
            upv = np.array([0.0, 1.0, 0.0]) - nrm * nrm[1]
            upv /= math.np_norm(upv)
            right = np.cross(upv, nrm)
            if what == "mb_star":
                w = h = min(dia, 1.3 * rin) / 2
            else:
                f_ = min(1.0, 1.3 * rin / math.hypot(q["sign_w"], q["sign_h"]))
                w, h = q["sign_w"] * f_ / 2, q["sign_h"] * f_ / 2
            c = inc + nrm * 0.5
            sg.quad(what, c - right * w - upv * h, c + right * w - upv * h, c + right * w + upv * h, c - right * w + upv * h,
                    (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, nn=nrm: nn)
            self.sign_places.append(dict(what=what, unit=unit, centre=tuple(float(v_) for v_ in c), size=2 * w))
        self.metal_tris = [(t_, n_) for t_, n_, _u, _k in metal_tris]

    # -- outside -----------------------------------------------------------------------------------------------------
    def _exterior(self):
        ring, _pos = self.facade_ring(72)
        R = list(ring) + [ring[0]]
        cx, cz = np.mean(ring, axis=0)
        m = self.meshes.setdefault("mb_plaza", Mesh("mb_plaza"))

        def grow(k):
            out = []
            for x, z in R:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, GRADE, z + v[1] * k))
            return out
        rings = [grow(0.0), grow(12.0), grow(36.0)]
        uv = lambda P: [(x / 20.0, z / 20.0) for x, _y, z in P]  # noqa: E731
        m.grid("mb_plaza", rings, [uv(r) for r in rings], facing=up)
        # the environment kit (st3, nfl2k5_stadium_environment): outside the plaza, the lots with their cars, the
        # roads, parks, water, trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band
        # at 1,800 m inside the sky; the kit leaves downtown's towers (60 m and taller, and the skyline's own ways)
        # to ``_skyline``
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        towers = {b.get("way") for b in footprint().get("skyline", [])}
        self.env_counts = env.dress(self, self.venue, grade=GRADE, keep_out=[plaza], inner=plaza,
                                    exclude_ways=towers, block_max_height=SKYLINE_MIN_H,
                                    eyes=env.shot_eyes(mb_shots()))
        self._skyline()
        self._sky()

    def _skyline(self):
        """Downtown and Midtown's towers (OSM heights, 60 m and taller within 3.8 km, plus the landmark parts OSM keeps
        as building parts: ``SKYLINE_PARTS``), each on its own OSM outline (simplified to at most a dozen corners), in
        one of five facades drawn to scale (16 m a repeat each way, so the floors and windows read at their size; by
        night their lit windows), with a plant room on the roofs of the taller ones and the landmarks' own tops
        (``SKYLINE_LANDMARKS``: the Bank of America Plaza's gold pyramid and spire, the Westin's drum, Truist Plaza's
        stepped crown, 191 Peachtree's two pavilions, One Atlantic Center's pyramid, Georgia-Pacific's steps). b81
        stream-stadium: they were plain boxes, one window texture stretched over their whole height."""
        m = self.meshes.setdefault("mb_skyline", Mesh("mb_skyline"))
        far = self.p["skyline"]["far"]
        self.skyline_towers = []
        items = [dict(b, base=0.0) for b in footprint().get("skyline", [])] + [dict(b) for b in SKYLINE_PARTS]
        for b in items:
            P = [tuple(p) for p in b["points"]]
            if len(P) < 3:
                continue
            A = np.array(P, float)
            if float(np.max(np.abs(A[:, 0]))) < 140.0 and float(np.max(np.abs(A[:, 1]))) < 170.0:
                continue
            height, base = float(b["height"]), float(b.get("base", 0.0))
            d = float(np.max(math.np_hypot(A[:, 0], A[:, 1])))
            k = 1.0
            if d > far:
                # pass 3: inside the sky backdrop, along its bearing, the same size seen from the stadium
                k = far / d
            A = A * k
            # Keep extra corners at close range and on the round towers.
            most = 16 if b.get("way") in SKYLINE_ROUND else 10 if d < 900 else 5
            poly = _simplify_ring([tuple(p) for p in A], tol=max(0.6, 1.2 * k), most=most)
            if len(poly) < 3:
                continue
            spec = SKYLINE_LANDMARKS.get(b.get("way"), {})
            style = spec.get("style") or _skyline_style(b)
            self._tower(m, poly, GRADE + base * k, GRADE + height * k, style, spec, k)
            self.skyline_towers.append(dict(way=b.get("way"), name=b.get("name"), style=style, height=height * k,
                                            corners=len(poly), crown=spec.get("crown")))

    def _tower(self, m, poly, y0, y1, style, spec, k):
        """One tower: its walls (``style``'s facade, UVs in metres from its top so its windows line up), its roof,
        and its top (``spec["crown"]``: none, a plant room, or a landmark's own)."""
        crown = spec.get("crown", "plant" if y1 - y0 > 115.0 and k == 1.0 else None)
        H = y1 - y0
        body = y1
        if crown == "bofa":
            body = y0 + H * 0.80
        elif crown in ("truist", "pyramid"):
            body = y0 + H * (0.82 if crown == "truist" else 0.86)
        elif crown == "pavilions":
            body = y0 + H * 0.90
        elif crown == "drum":
            body = y0 + H * 0.94
        _prism(m, poly, y0, body, style, "mb_tw_roof", vtop=y1)
        if crown == "plant":
            _prism(m, _scale_ring(poly, 0.55), body, body + min(7.0, 0.06 * H), style, "mb_tw_roof", vtop=y1)
        elif crown == "drum":
            # the Westin's revolving restaurant: a drum a little wider than the shaft, its glass by night
            _prism(m, _scale_ring(poly, 1.07), body, y1, style, "mb_tw_roof", vtop=y1)
        elif crown == "pavilions":
            # 191 Peachtree: two open pavilions on the roof's ends, each under its own little pyramid
            c = np.mean(np.array(poly), axis=0)
            far_pt = max(poly, key=lambda p_: math.hypot(p_[0] - c[0], p_[1] - c[1]))
            axis = np.array(far_pt) - c
            axis /= max(1e-9, math.np_norm(axis))
            span = max(abs(float(math.np_dot(np.array(p_) - c, axis))) for p_ in poly)
            w = 0.18 * span
            for sgn in (-1.0, 1.0):
                cc = c + axis * span * 0.55 * sgn
                sq = [tuple(cc + np.array(v_) * w) for v_ in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
                _prism(m, sq, body, body + 0.06 * H, style, None, vtop=y1)
                _pyramid(m, sq, body + 0.06 * H, y1, "LIGHT_mb_tw_gold")
        elif crown == "truist":
            # Truist Plaza: four setbacks narrowing to the lit lantern and its spire
            ring, y = poly, body
            step = (y1 - body) * 0.85 / 4
            for _i in range(4):
                ring = _scale_ring(ring, 0.84)
                _prism(m, ring, y, y + step, style, "mb_tw_roof", vtop=y1)
                y += step
            _pyramid(m, _scale_ring(ring, 0.6), y, y1, "LIGHT_mb_tw_gold")
        elif crown == "pyramid":
            # One Atlantic Center: the steep pyramid roof with its finial
            _pyramid(m, poly, body, y1, "LIGHT_mb_tw_gold")
        elif crown == "bofa":
            # the Bank of America Plaza: three short setbacks, the open gold pyramid, then the gold spire
            ring, y = poly, body
            for _i in range(3):
                ring = _scale_ring(ring, 0.86)
                _prism(m, ring, y, y + H * 0.025, style, "mb_tw_roof", vtop=y1)
                y += H * 0.025
            apex = y0 + H * 0.93
            _pyramid(m, ring, y, apex, "LIGHT_mb_tw_gold")
            c = np.mean(np.array(ring), axis=0)
            r = 0.05 * max(math.hypot(p_[0] - c[0], p_[1] - c[1]) for p_ in ring) + 0.4 * k
            sq = [(float(c[0] + r * a), float(c[1] + r * b_)) for a, b_ in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
            _pyramid(m, sq, apex - 4.0 * k, y1, "LIGHT_mb_tw_gold")

    def _sky(self):
        """The sky backdrop (pass 3; ``PARAMS["sky"]``): a cylinder round everything, facing in, its texture the sky of
        the bundle's hour (overcast in the rain and snow bundles by day), drawn at its own colour."""
        q = self.p["sky"]
        m = self.meshes.setdefault("mb_sky", Mesh("mb_sky"))
        R, n = q["radius"], q["points"]
        bot = [(R * math.cos(2 * math.pi * k / n), GRADE + q["bottom"], R * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]
        top = [(x, GRADE + q["top"], z) for x, _y, z in bot]
        m.grid("mb_sky", [bot, top], [[(k / 12.0, 1.0) for k in range(n + 1)], [(k / 12.0, 0.0) for k in range(n + 1)]],
               facing=lambda p_: -np.array([p_[0], 0.0, p_[2]]))


def _min_rect(A):
    """The minimum-area rectangle round a footprint (four corners, counter-clockwise): the towers drawn as boxes."""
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


#: downtown's towers (the footprint's skyline: OSM heights of 60 m and more) are ``_skyline``'s towers; the environment
#: kit draws the lower blocks
SKYLINE_MIN_H = 60.0

#: b81 stream-stadium: the towers' five facades (material = texture key; each 64 x 64, 16 m a repeat, a day and a
#: night drawing): blue-green curtain glass, bronze mirror glass (the Westin, the Equitable), light stone with punched
#: windows (the federal and state buildings, the Marriott Marquis' white concrete), red-brown granite piers (the Bank
#: of America Plaza, Truist Plaza, 191 Peachtree, Georgia-Pacific's marble) and the apartment towers' balcony bands
SKYLINE_STYLES = ("LIGHT_mb_tw_glass", "LIGHT_mb_tw_bronze", "LIGHT_mb_tw_stone", "LIGHT_mb_tw_granite",
                  "LIGHT_mb_tw_resi")
#: the metres of facade one repeat of a tower texture covers, each way
SKYLINE_REPEAT_M = 16.0
#: the landmarks by OSM way (the Commons skyline photos and the buildings' own articles): facade and top
SKYLINE_LANDMARKS = {
    39449840: dict(style="LIGHT_mb_tw_granite", crown="bofa"),          # Bank of America Plaza, 311.8 m
    192939493: dict(style="LIGHT_mb_tw_bronze", crown="drum"),          # The Westin Peachtree Plaza (its part), 220 m
    41390676: dict(style="LIGHT_mb_tw_granite", crown="truist"),        # Truist Plaza, 265 m
    261043963: dict(style="LIGHT_mb_tw_granite", crown="pavilions"),    # 191 Peachtree Tower, 234.7 m
    39450314: dict(style="LIGHT_mb_tw_granite", crown="pyramid"),       # One Atlantic Center, 250 m
    479134202: dict(style="LIGHT_mb_tw_granite", crown=None),           # Georgia-Pacific Tower's three steps
    479134203: dict(style="LIGHT_mb_tw_granite", crown=None),
    479134204: dict(style="LIGHT_mb_tw_granite", crown=None),
    536787107: dict(style="LIGHT_mb_tw_stone", crown="plant"),          # Atlanta Marriott Marquis (its tower part)
    262879645: dict(style="LIGHT_mb_tw_glass"),                         # Centennial Tower
    345615605: dict(style="LIGHT_mb_tw_stone"),                         # State of Georgia Building
    1389861153: dict(style="LIGHT_mb_tw_bronze"),                       # Equitable Building
    39447200: dict(style="LIGHT_mb_tw_stone"),                          # Richard B. Russell Federal Building
    884917712: dict(style="LIGHT_mb_tw_stone"),                         # Sam Nunn Atlanta Federal Center
    1458151700: dict(style="LIGHT_mb_tw_resi"),                         # The Mitchell (Centennial Yards)
    1458151701: dict(style="LIGHT_mb_tw_resi"),                         # its neighbour (19 levels, Centennial Yards)
}
#: round towers keep more corners
SKYLINE_ROUND = {192939493, 536787107}
#: the landmarks OpenStreetMap keeps only as building parts (way, name, height and base in metres, outline in this
#: frame; OSM ways 192939493, 479134202 to 479134204 and 536787107, fetched 2026-12-03, ODbL 1.0): the Westin's
#: cylinder, Georgia-Pacific's three steps and the Marriott Marquis' tower, which the 60 m skyline query missed
SKYLINE_PARTS = (
    dict(way=192939493, name="The Westin Peachtree Plaza", height=220.4, base=0.0,
         points=[[243.8, 1214.5], [247.3, 1211.3], [250.6, 1206.0], [252.1, 1199.1], [251.6, 1192.3], [248.3, 1186.2],
                 [243.2, 1181.6], [236.7, 1179.0], [229.8, 1178.8], [223.2, 1180.9], [217.8, 1185.2], [214.1, 1191.1],
                 [212.7, 1197.9], [213.6, 1204.8], [217.0, 1210.4], [222.2, 1215.0], [228.3, 1217.3], [235.5, 1217.7]]),
    dict(way=479134202, name="Georgia-Pacific Tower", height=150.0, base=0.0,
         points=[[12.4, 1275.9], [-20.4, 1249.5], [-28.0, 1289.7], [-29.7, 1298.2], [-17.7, 1300.5], [-19.3, 1309.1],
                 [-7.6, 1311.5], [-9.3, 1320.7], [3.5, 1323.1], [5.2, 1314.0], [7.0, 1305.0], [9.1, 1293.5]]),
    dict(way=479134203, name="Georgia-Pacific Tower", height=200.0, base=150.0,
         points=[[12.4, 1275.9], [-20.4, 1249.5], [-28.0, 1289.7], [-16.0, 1292.1], [-17.7, 1300.5], [-6.0, 1302.6],
                 [-7.6, 1311.5], [5.2, 1314.0], [7.0, 1305.0], [9.1, 1293.5]]),
    dict(way=479134204, name="Georgia-Pacific Tower", height=212.0, base=200.0,
         points=[[12.4, 1275.9], [-20.4, 1249.5], [-26.3, 1280.5], [-14.2, 1282.9], [-16.0, 1292.1], [-4.4, 1294.4],
                 [-6.0, 1302.6], [7.0, 1305.0], [9.1, 1293.5]]),
    dict(way=536787107, name="Atlanta Marriott Marquis", height=168.9, base=0.0,
         points=[[383.3, 1619.5], [414.4, 1625.9], [428.1, 1615.6], [438.0, 1600.2], [442.5, 1584.3], [442.0, 1566.3],
                 [436.6, 1552.4], [429.6, 1543.4], [398.5, 1537.1], [385.9, 1547.2], [375.9, 1562.5], [371.2, 1578.7],
                 [371.6, 1595.7], [378.3, 1613.9]]),
)


def _skyline_style(b):
    """A tower's facade where no landmark entry names one: apartments and hotels the balcony bands, the rest by its
    way (a stable choice, so every build draws the same city)."""
    name = (b.get("name") or "").lower()
    if any(w in name for w in ("apartment", "condo", "loft", "residence", "house", "tower i", "lilli", "luxe", "azure",
                               "altitude", "metropolis", "skyhouse", "registry", "viewpoint", "the m ", "modera",
                               "alexan", "vireo", "rambler", "standard", "sora", "nine15", "piedmont", "crest",
                               "windsor", "renaissance lofts", "city heights", "the mix", "bethel", "maa ")):
        return "LIGHT_mb_tw_resi"
    return ("LIGHT_mb_tw_glass", "LIGHT_mb_tw_stone", "LIGHT_mb_tw_glass", "LIGHT_mb_tw_bronze",
            "LIGHT_mb_tw_resi")[int(b.get("way") or 0) % 5]


def _ring_area(P):
    return 0.5 * sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))


def _simplify_ring(P, tol=0.6, most=12):
    """A closed outline with its near-collinear corners dropped (Douglas-Peucker, widened until at most ``most``
    corners stay), counter-clockwise in (x, z), without repeated points."""
    P = [tuple(float(v) for v in p) for p in P]
    if len(P) > 1 and math.dist(P[0], P[-1]) < 1e-6:
        P = P[:-1]
    if len(P) < 3:
        return P

    def seg_dist(p, a, b):
        ax, az, bx, bz, px, pz = a[0], a[1], b[0], b[1], p[0], p[1]
        L2 = (bx - ax) * (bx - ax) + (bz - az) * (bz - az)
        if L2 < 1e-12:
            return math.dist(p, a)
        t = max(0.0, min(1.0, ((px - ax) * (bx - ax) + (pz - az) * (bz - az)) / L2))
        return math.dist(p, (ax + (bx - ax) * t, az + (bz - az) * t))

    def dp(pts, eps):
        if len(pts) < 3:
            return list(pts)
        i, dmax = 0, -1.0
        for k in range(1, len(pts) - 1):
            dd = seg_dist(pts[k], pts[0], pts[-1])
            if dd > dmax:
                i, dmax = k, dd
        if dmax <= eps:
            return [pts[0], pts[-1]]
        return dp(pts[:i + 1], eps)[:-1] + dp(pts[i:], eps)

    # split the ring at its two farthest-apart points so both halves simplify as open chains
    a = 0
    b = max(range(len(P)), key=lambda k: math.dist(P[0], P[k]))
    eps = tol
    for _i in range(24):
        h1 = dp(P[a:b + 1], eps)
        h2 = dp(P[b:] + [P[0]], eps)
        out = h1[:-1] + h2[:-1]
        if len(out) <= most:
            break
        eps *= 1.4
    if len(out) < 3:
        out = _min_rect(P)
    if _ring_area(out) < 0:
        out = out[::-1]
    return [(float(x), float(z)) for x, z in out]


def _scale_ring(P, f):
    c = np.mean(np.array(P, float), axis=0)
    return [(float(c[0] + (x - c[0]) * f), float(c[1] + (z - c[1]) * f)) for x, z in P]


def _prism(m, P, y0, y1, material, top=None, vtop=None):
    """Walls round a counter-clockwise outline from y0 to y1, facing out, UVs in metres (``SKYLINE_REPEAT_M`` a repeat;
    v from ``vtop`` down, so stacked parts keep one window grid), and a flat roof of ``top`` when given."""
    vtop = y1 if vtop is None else vtop
    n = len(P)
    s = 0.0
    rep = SKYLINE_REPEAT_M
    ccw = _ring_area(P) > 0
    # Share the columns on distant, low-detail tower walls. Retain
    # the texture seam and keep hard corners on nearby buildings.
    if min(math.hypot(x,z) for x,z in P) > 425:
        ring = list(P) + [P[0]]
        dist = [0.]
        for a, b in zip(ring[:-1],ring[1:]):
            dist.append(dist[-1]+math.dist(a,b))
        cx, cz = np.mean(P,axis=0)
        m.grid(material, [[(x,h,z) for x,z in ring] for h in (y0,y1)],
               [[(u/rep,(vtop-h)/rep) for u in dist] for h in (y0,y1)],
               facing=lambda p: np.array([p[0]-cx,0.,p[2]-cz]))
    else:
        for i in range(n):
            a, b = P[i], P[(i + 1) % n]
            L = math.dist(a, b)
            if L < 1e-6:
                continue
            ex, ez = b[0] - a[0], b[1] - a[1]
            out = np.array([ez, 0.0, -ex]) if ccw else np.array([-ez, 0.0, ex])
            m.quad(material, (a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]),
                   (s / rep, (vtop - y0) / rep), ((s + L) / rep, (vtop - y0) / rep), ((s + L) / rep, (vtop - y1) / rep),
                   (s / rep, (vtop - y1) / rep), facing=lambda p_, o_=out: o_)
            s += L
    if top:
        # the roof's corners once, its triangles sharing them
        ids = [m.v((x, y1, z), (x / 20.0, z / 20.0), (0, 1, 0)) for x, z in P]
        for i0, i1, i2 in sm._triangulate(P):
            a, b, c = (np.array((P[i][0], y1, P[i][1])) for i in (i0, i1, i2))
            nrm = np.cross(b - a, c - a)
            m.strip(top, [ids[i0], ids[i1], ids[i2]] if nrm[1] > 0 else [ids[i0], ids[i2], ids[i1]])


def _pyramid(m, P, y0, apex_y, material):
    """A pyramid from an outline at y0 to a point over its centre at ``apex_y``, each face its own normal."""
    c = np.mean(np.array(P, float), axis=0)
    apex = np.array([c[0], apex_y, c[1]])
    n = len(P)
    for i in range(n):
        a = np.array([P[i][0], y0, P[i][1]])
        b = np.array([P[(i + 1) % n][0], y0, P[(i + 1) % n][1]])
        nrm = np.cross(b - a, apex - a)
        mid = (a + b) / 2 - np.array([c[0], y0, c[1]])
        if float(math.np_dot(nrm, mid)) < 0:
            a, b = b, a
            nrm = -nrm
        nrm = nrm / max(1e-9, math.np_norm(nrm))
        L = math.dist((a[0], a[2]), (b[0], b[2]))
        ids = [m.v(tuple(a), (0.0, 1.0), tuple(nrm)), m.v(tuple(b), (L / 8.0, 1.0), tuple(nrm)),
               m.v(tuple(apex), (L / 16.0, 0.0), tuple(nrm))]
        m.strip(material, ids)


# ------------------------------------------------------------------------------------------------ the measured building

#: b81: the inside measured by triangulation between two solved photographs (the 2018 Peach Bowl from the north club level and the
#: 2026 SEC Championship from the north-west upper deck; matched points agree to 0.05 to 0.3 m), the closed west end from the Falcons'
#: 2018 open practice and the window's end from a third seat behind the west goal. Plan curves of one quarter, metres from the
#: field's centre (x across, z along). ``low``: the lower stand's last row, ``strip``: the LED ribbon over it, ``mid``: the middle
#: deck's front, ``foot``: the steel edge under the upper suites, ``upper``: the upper deck's front
PLAN = {"low": ((65.2, 0.0), (64.8, 20.0), (62.9, 40.0), (61.2, 60.0), (60.6, 76.0), (57.5, 85.0), (51.5, 90.5), (44.0, 93.3), (24.0, 94.6), (0.0, 94.8)),
        "strip": ((72.0, 0.0), (71.8, 20.0), (71.0, 37.0), (69.2, 46.0), (64.2, 64.0), (59.6, 78.0), (55.5, 88.0), (48.0, 95.0), (36.0, 98.0), (0.0, 98.0)),
        "mid": ((73.9, 0.0), (74.0, 20.0), (73.2, 37.0), (70.5, 51.0), (67.1, 66.0), (61.2, 80.0), (54.2, 92.5), (47.8, 99.8), (37.0, 102.5), (20.0, 101.0), (0.0, 100.0)),
        "foot": ((75.6, 0.0), (76.4, 20.0), (76.3, 42.0), (71.6, 63.0), (65.3, 76.0), (59.8, 90.0), (52.1, 101.3), (43.0, 106.4), (20.0, 110.6), (0.0, 111.5)),
        "upper": ((77.4, 0.0), (77.7, 20.0), (77.9, 39.0), (74.1, 53.0), (70.2, 65.0), (64.9, 81.0), (58.9, 95.0), (50.4, 104.6), (41.0, 107.8), (20.0, 110.9), (0.0, 111.8))}
HOUSE = dict(
    wall=2.4, end=60.5, side=40.3, patio=30.2, led=(2.2, 3.67), patio_d=4.6, end_d=6.5, end_led=(3.75, 4.6),
    low_side=(28, 15.0), low_end=(33, 16.6), strip=(16.0, 17.25), strip_z=78.5, mid=(20.1, 21.4), foot=(28.3, 29.5), upper=(32.1, 33.45),
    closed_x=45.0, closed_y=(30.3, 31.6), window_x=34.0, mid_rows=11,
    #: the upper deck's depth by the distance of its front along the field, and its rake (the last rows at 47 m along the sides)
    deck=dict(at=(0.0, 40.0, 80.0, 100.0, 112.0), depth=(17.6, 17.6, 16.6, 15.6, 17.4), rake=0.80),
    #: the east stand that climbs without a break to the walk under the bridge, between its two edges at the wall line
    tall=dict(x0=-22.5, x1=6.0, z=112.5, y=24.5), walk=25.4, bridge=dict(z=120.5, y0=32.2, y1=34.9, depth=6.0),
    picture=dict(x=32.6, w=7.5, z=117.4, y0=17.8, y1=49.0, top=55.0), flag=dict(x=-25.9, w=7.2, z=117.6, y0=26.4, top=54.6),
    edge=((16.6, 25.4, 117.0), (13.6, 23.6, 108.0), (11.0, 19.9, 101.0), (9.6, 15.6, 96.8), (15.9, 16.4, 119.0)),
    #: the wall points whose stairs run between glass rails up to the walk
    rails=(-6.0, -14.0))


class AtlantaStadium(MercedesBenz):
    """Mercedes-Benz Stadium as the game draws it (b81). The roof, the Halo, the shell and the city stay :class:`MercedesBenz`'s."""
    Q = HOUSE

    def __init__(self, params=None, venue=VENUE):
        super().__init__(params, venue)
        q = self.Q
        self.p["loop"].update(xe=q["side"], xw=q["side"], zs=q["end"], zn=q["end"])
        self.p["seats"]["rows_per_grid"] = 6
        self.loop, self.aisles = self._field_wall()

    # -- the field wall: the open suites' front along midfield, straight walls that close in behind them, the ends ------
    def _field_wall(self):
        q = self.Q
        P = [(q["side"], z, 1.0, 0.0, True) for z in (0.0, 10.0, 20.0, q["patio"])]
        P += [(35.7, 31.4, 0.95, 0.30, True), (31.9, 40.0, 0.93, 0.36, True), (29.0, 48.6, 0.90, 0.43, True), (28.0, 55.0, 0.82, 0.57, True), (27.5, 57.8, 0.70, 0.71, True),
              (26.6, 60.2, 0.55, 0.835, True), (22.5, q["end"], 0.29, 0.957, True), (14.0, q["end"], 0.13, 0.9915, True), (6.0, q["end"], 0.05, 0.99875, True), (0.0, q["end"], 0.0, 1.0, False)]

        def quarter(sx, sz):
            return [(x * sx, z * sz, nx * sx, nz * sz, cut) for x, z, nx, nz, cut in P]
        out = []
        for sx, sz, back in ((1, 1, False), (-1, 1, True), (-1, -1, False), (1, -1, True)):
            part = quarter(sx, sz)
            part = part[::-1] if back else part
            out += part[1:] if out else part
        loop, aisles, s = [], [], 0.0
        for i, (x, z, nx, nz, cut) in enumerate(out):
            if i:
                s += math.dist((x, z), out[i - 1][:2])
            k = math.hypot(nx, nz)
            nx, nz = nx / k, nz / k
            lp = LoopPoint(x, z, nx, nz, s, abs(nx), abs(nz))
            lp.w = side_weights(nx, nz)
            loop.append(lp)
            if cut:
                aisles.append(round(s, 6))
        return loop, aisles

    def reach(self, lp, name):
        """Distance along a wall point's outward normal to a measured plan curve."""
        key = (name, round(lp.x, 3), round(lp.z, 3))
        cache = self.__dict__.setdefault("_reach", {})
        if key not in cache:
            sx, sz = (1.0 if lp.nx >= 0 else -1.0), (1.0 if lp.nz >= 0 else -1.0)
            x, z, nx, nz = lp.x * sx, lp.z * sz, abs(lp.nx), abs(lp.nz)
            P = [(PLAN[name][0][0], -200.0)] + list(PLAN[name]) + [(-200.0, PLAN[name][-1][1])]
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

    def spot(self, lp, name):
        d = self.reach(lp, name)
        return lp.x + lp.nx * d, lp.z + lp.nz * d

    def window_glass(self, lp):
        return lp.nz > 0.5 and abs(self.spot(lp, "upper")[0]) < self.Q["window_x"] + 2.5

    window_zone = window_glass

    def section(self, lp):
        q = self.Q
        out = {}
        end = abs(lp.z) > q["end"] - 0.05 and abs(lp.x) < 22.6
        patio = abs(lp.z) <= q["patio"] + 1e-6 and abs(lp.nx) > 0.99
        window = self.window_glass(lp)
        ux, uz = self.spot(lp, "upper")
        closed = lp.nz < -0.5 and abs(ux) < q["closed_x"]
        lx, lz = self.spot(lp, "low")
        out["zone"] = dict(end=end, patio=patio, window=window, closed=closed, side=abs(self.spot(lp, "strip")[1]) <= q["strip_z"],
                           tall=end and lp.z > 0 and q["tall"]["x0"] - 0.05 <= lp.x <= q["tall"]["x1"] + 0.05)
        # the lower stand
        dl = self.reach(lp, "low")
        if patio:
            d0, y0 = 0.35, q["led"][1] + 0.2
        elif end:
            d0, y0 = q["end_d"] + 0.3, q["end_led"][1] + 0.2
        else:
            d0, y0 = 0.8, q["wall"] + 0.25
        k = float(np.interp(abs(lz), (60.0, 88.0), (0.0, 1.0)))
        yt = q["low_side"][1] + (q["low_end"][1] - q["low_side"][1]) * k
        rows = 30
        out["lower"] = [(d0 + (dl - d0) * i / rows, y0 + (yt - y0) * (i / rows) * (0.86 + 0.14 * i / rows)) for i in range(rows + 1)]
        if out["zone"]["tall"]:
            dt = (q["tall"]["z"] - lp.z) / lp.nz
            n = 20
            out["tall"] = [(dl + (dt - dl) * i / n, yt + (q["tall"]["y"] - yt) * i / n) for i in range(n + 1)]
        # over it: the ribbon and its club terrace along the sides, the club's windows round the ends
        dm, df, du = self.reach(lp, "mid"), self.reach(lp, "foot"), self.reach(lp, "upper")
        ds = self.reach(lp, "strip")
        out["low_rail"] = (dl, yt, yt + 0.8)
        out["ribbon"] = (ds, *q["strip"])
        out["club"] = [(ds + 0.3 + 0.95 * i, q["strip"][1] + 0.15 + 0.32 * i) for i in range(5)]
        out["club_back"] = (ds + 4.6, q["strip"][1] + 0.6, q["mid"][0])
        out["end_floor"] = (dl, dm + 3.6, yt + 0.8)
        out["end_back"] = (dm + 3.6, yt + 0.8, q["mid"][0])
        if window:
            y = yt
            out["rim"] = (dl + 0.4, y, y + 1.0, dl + 6.0)
            return out
        out["mid_front"] = (dm, *q["mid"])
        out["mid_soffit"] = (dm + 0.02, max(ds + 4.6, dm + 3.6), q["mid"][0])
        n = q["mid_rows"]
        out["mid_seats"] = [(dm + 0.4 + 0.86 * i, q["mid"][1] + 0.25 + 0.47 * i) for i in range(n + 1)]
        back = max(out["mid_seats"][-1][0] + 0.3, du + 2.0)
        top = q["closed_y"][0] if closed else q["foot"][0]
        out["mid_back"] = (back, out["mid_seats"][-1][1], top)
        fy = q["closed_y"] if closed else q["upper"]
        if not closed:
            out["foot"] = (df, *q["foot"])
            out["foot_soffit"] = (df + 0.02, back, q["foot"][0])
            out["foot_floor"] = (df, du + 5.6, q["foot"][1])
            out["suite"] = [(df + 0.4 + 0.95 * i, q["foot"][1] + 0.1 + 0.36 * i) for i in range(4)]
            out["suite_back"] = (du + 5.6, q["foot"][1], q["upper"][0])
            out["up_soffit"] = (du, du + 5.6, q["upper"][0])
        else:
            out["up_soffit"] = (du, back, fy[0])
        out["up_fascia"] = (du, *fy)
        D = q["deck"]
        deep = float(np.interp(abs(uz), D["at"], D["depth"]))
        limit = min(self.facade_depth(lp) - 1.0, self.shell_depth(lp, [fy[1]] + self.rim_heights(fy[1] + deep * D["rake"])))
        room = min(deep, max(4.0, limit - 1.6 - du))
        yb = q["upper"][1] + 0.25 + room * D["rake"] - (1.6 if closed else 0.0)
        y0, n = fy[1] + 0.25, 20
        out["upper"] = [(du + 0.4 + (room - 0.4) * i / n, y0 + (yb - y0) * i / n) for i in range(n + 1)]
        d, y = out["upper"][-1]
        out["rim"] = (d, y, y + 1.1, max(d + 0.6, min(limit, d + 2.2)))
        return out

    # -- pieces -------------------------------------------------------------------------------------------------------
    def _stretch(self, m, mat, loop, secs, run, lo, hi, facing, u=1 / 8.0, v=(1.0, 0.0)):
        """One band between two (depth, height) per wall point, over a run of indices."""
        A = [self.at(loop[i], *lo(secs[i])) for i in run]
        B = [self.at(loop[i], *hi(secs[i])) for i in run]
        L = [0.0]
        for a, b in zip(A[:-1], A[1:]):
            L.append(L[-1] + math.dist(a, b))
        k = max(1, round(L[-1] * u * 2)) / 2 / max(L[-1], 1e-6)
        us = [x * k for x in L]
        m.grid(mat, [A, B], [[(t, v[0]) for t in us], [(t, v[1]) for t in us]], facing=facing)

    _seat_mats = ("mb_seat_front", "mb_seat_mid", "mb_seat_back")

    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0):
        rows = self.p["seats"]["rows_per_grid"]
        R = max(len(pr) for pr in profiles) - 1
        if R < 1:
            return
        ks = list(range(0, R + 1, rows))
        if ks[-1] != R:
            ks.append(R)
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(self.aisle_u(lp.s), vstart + min(k, len(pr) - 1) / self.p["seats"]["rows_per_v"]) for lp, pr in zip(loop, profiles)] for k in ks]
        A = self._seat_mats
        cut = [0] + ([len(ks) // 2] if len(set(A)) > 1 and len(ks) > 2 else []) + [len(ks) - 1]
        for n, (i0, i1) in enumerate(zip(cut[:-1], cut[1:])):
            m.grid(A[0 if n == 0 else 1], pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    def _aisle_cuts(self, loop):
        # This bowl has a column at every aisle. Do not interpolate the
        # rounded wall distances back onto a longer radius: a tiny residual
        # creates an extra vertex inside the landing when the strip is inset.
        return [(max(i-1,0), float(i>0)) for i,lp in enumerate(loop)
                if round(lp.s,6) in self.aisles]

    def aisle_u(self, s):
        if self.aisles[0] < 0.:
            return float(np.interp(s, self.aisles, np.arange(len(self.aisles))))
        return super().aisle_u(s)

    def _seats(self, m, loop, secs, key, run, mats=None, ceiling=None):
        lps, prof = [loop[i] for i in run], [secs[i][key] for i in run]
        keep, aisles = self._seat_mats, self.aisles
        if mats:
            self._seat_mats = mats
        # Five bays between the ends of the patio in both sideline views.
        # Retain the centre sample of the row, but continue seats across it.
        if key == "lower":
            mid = {round(lp.s, 6) for lp in loop if lp.z == 0.0}
            self.aisles = [s for s in aisles if round(s, 6) not in mid]
            # Continue the centre bay through the UV seam at the home sideline.
            self.aisles = [self.aisles[-1]-loop[-1].s] + self.aisles + [self.aisles[0]+loop[-1].s]
            for j, lp in enumerate(lps):
                if abs(lp.z) in (10.0, 20.0):
                    z = math.copysign(6.0 if abs(lp.z) == 10.0 else 18.0, lp.z)
                    lps[j] = LoopPoint(lp.x, z, lp.nx, lp.nz, lp.s, lp.side, lp.end)
        low = key == "lower"
        if low and {abs(lp.x) for lp in lps} == {22.5,26.6}:
            # The four hoods occupy the first six rows between the end
            # suite and the corner. Start this short bay above the hood.
            self._stretch(m,"mb_concrete",loop,secs,run,
                          lambda s:s["lower"][0],lambda s:s["lower"][6],up_toward_field)
            prof = [pr[6:] for pr in prof]
        # Keep the end of a deck solid at the window. Pair the halves at
        # all other aisles, even where the house meshes meet.
        doors = [((abs(lp.z) in (6.,18.,30.2) and abs(lp.x)>39.) or
                  abs(lp.x) in (14.,6.)) if low else
                 key == "upper" and lp.z != 0. and
                 (abs(lp.x) >= 27.5 or (lp.z < 0. and abs(lp.x) in (6.,14.,22.5)))
                 for lp in lps]
        cut = (6,10) if low else (2,6)
        # Use the same cut positions as the seat map. Start with the full
        # strips so the two ends can be inset independently on a taper.
        first = len(m.groups.get("crowd", ()))
        saved = self.p["crowd"]["aisle"]
        self.p["crowd"]["aisle"] = 0.
        self._crowd(m, lps, prof, ceiling=ceiling)
        self.p["crowd"]["aisle"] = saved
        cuts = [round(lp.s,6) in self.aisles for lp in lps]
        edges = [0] + [i for i in range(1,len(lps)-1) if cuts[i]] + [len(lps)-1]
        bays = list(zip(edges,edges[1:]))
        for index, st in enumerate(m.groups["crowd"][first:]):
            band, bay = divmod(index,len(bays))
            k = band * self.p["crowd"]["rows_per_band"]
            i,j = bays[bay]
            # Mesh.grid stores the bottom row first, before winding.
            ids = sorted(st)
            n = len(ids)//2
            original = {v:(m.P[v],m.UV[v]) for v in ids}
            for end, col, step in ((i,0,1),(j,n-1,-1)):
                if not cuts[end]:
                    continue
                span = math.dist(original[ids[col]][0], original[ids[col+step]][0])
                du = abs(self.aisle_u(lps[end].s)-self.aisle_u(lps[end+step].s))
                inset = .039 / max(.1,du)
                if doors[end] and cut[0] <= k < cut[1]:
                    inset = (1.83 if abs(lps[end].x) in (28.,29.,31.9,35.7) else 1.62) / span
                elif doors[end] and k < cut[0]:
                    inset = max(inset,1.48*(k+1)/cut[0]/span)
                # Leave the concrete cheek of each field tunnel clear.
                if low and abs(lps[end].x)==26.6 and abs(lps[end+step].x)==27.5 and k<6:
                    p0,p1 = original[ids[col]][0],original[ids[col+step]][0]
                    off = lambda p: .917*(abs(p[0])-25.2)-.4*(abs(p[2])-60.)
                    inset = max(inset,(2.83-off(p0))/(off(p1)-off(p0)))
                for row in (0,n):
                    p,r = ids[col+row],ids[col+row+step]
                    for t,data in enumerate((m.P,m.UV)):
                        data[p] = tuple(a + inset*(b-a) for a,b in zip(original[p][t],original[r][t]))
        if any(doors):
            self._entrances(m, lps, prof, doors, low, cut)
        else:
            self._rows_surface(m, "mb_seat", lps, prof, 2)
        self._seat_mats, self.aisles = keep, aisles

    def _entrances(self, m, lps, prof, doors, low, cut):
        """A level landing cut into the rake, with a solid parapet on
        each side. All coordinates are shared with the cut row edges."""
        a,b = cut
        rows = [0,a,b,16,22,30] if low else [0,a,b,14,20]
        U = [self.aisle_u(p.s) for p in lps]
        V = self.p["seats"]["rows_per_v"]
        P = {k: [np.array(self.at(lp,*pr[k])) for lp,pr in zip(lps,prof)] for k in rows}

        def lip(i,j,k):
            t = 1.55 / math.dist(P[k][i],P[k][j]) if doors[i] else 0.
            return P[k][i] + (P[k][j]-P[k][i])*t, (U[i]+(U[j]-U[i])*t,k/V)

        m.grid(self._seat_mats[1],[P[k] for k in rows[2:]],
               [[(u,k/V) for u in U] for k in rows[2:]],facing=up_toward_field)
        for i in range(len(lps)-1):
            pairs = [(i,i+1),(i+1,i)]
            # Each pair of returns rests on a flared concrete threshold.
            band = [[lip(u,v,k) for u,v in pairs] for k in (a,b)]
            m.grid(self._seat_mats[0], [[P[0][u] for u,v in pairs]] +
                   [[p for p,uv in r] for r in band], [[(U[u],0.) for u,v in pairs]] +
                   [[uv for p,uv in r] for r in band],facing=up_toward_field)
            for u,v in pairs:
                if not doors[u]:
                    continue
                A,B = P[a][u],P[b][u]
                C,D = lip(u,v,a)[0],lip(u,v,b)[0]
                E,F = B.copy(),D.copy()
                E[1],F[1] = A[1],C[1]
                rise = np.array([0.,.62,0.])
                # Match the rake down to the row below the landing.
                # The corner at the aisle is common to both halves.
                x = m.v(P[0][u],(.2,.9))
                z = m.v(A,(.2,.2))
                # Inner and outer faces share the coping, nose and heel.
                I,J = C+.22*(A-C),D+.22*(B-D)
                K = F+.22*(E-F)
                # Eight shared corners close the parapet, including the
                # exposed front and the return at the head of the stairs.
                pts = [I,K,J+rise,I+rise,C,D,D+rise,C+rise]
                ids = [m.v(p, (.2 + .3*(i in (1,2,5,6)), .1 + .3*(i in (2,3,6,7))),
                           up_toward_field(p)) for i,p in enumerate(pts)]
                m.strip("mb_frame",[x,z,ids[4]] if np.cross(A-P[0][u],C-P[0][u])[1]>0 else [x,ids[4],z])
                for strip,normal in (((0,1,3,2),A-C), ((4,7,5,6),C-A),
                                     ((3,2,7,6),rise), ((0,3,4,7),A-B),
                                     ((1,5,2,6),B-A), ((0,4,1,5),-rise)):
                    ia,ib,ic,id_ = strip
                    if math.np_dot(np.cross(pts[ib]-pts[ia],pts[ic]-pts[ia]),normal)<0:
                        strip = (ia,ic,ib,id_)
                    m.strip("mb_concrete",[ids[k] for k in strip])
                k0,e0 = m.v(K,(.45,.9)),m.v(E,(.2,.9))
                m.strip("mb_frame",[z,ids[0],e0,k0] if np.cross(I-A,E-A)[1]>0 else [z,e0,ids[0],k0])
                l = .02 if u>v else .98
                # A projecting concrete head sits on both returns.
                H = J + rise
                G = B + rise
                m.grid("mb_entry", [[K,E],[H+.12*(I-J),G+.12*(A-B)],[H,G]],
                       [[(l,t),(.5,t)] for t in (.96,.095,.02)], facing=toward_field)

    #: where a strip starts, in repeats: the ends of the two short sides stand beside the tunnels' hoods, on a plain joint there
    #: no hood leaves a rest of FALCONS (12/24, the model files after SoFi's cut words)
    STRIP_START = {"end_led": 0.0455}

    def _strip(self, m, loop, secs, run, key, v0, v1, name):
        """An LED ribbon: one repeat of the strip is 32 band heights long, cut from the ribbon's own running length."""
        L = self.__dict__.setdefault("_rib", {})
        if key not in L:
            s, acc = 0.0, {0: 0.0}
            for i in range(1, len(loop)):
                a, b = (self.at(loop[k], self.reach(loop[k], name) if name else 0.0, 0.0) for k in (i - 1, i))
                s += math.dist(a, b)
                acc[i] = s
            k = max(1, round(s / 40.0)) / s
            L[key] = {i: v * k + self.STRIP_START.get(key, 0.0) for i, v in acc.items()}
        us = [L[key][i] for i in run]
        m.grid("LIGHT_mb_ribbon", [[self.at(loop[i], secs[i][key][0], secs[i][key][1]) for i in run], [self.at(loop[i], secs[i][key][0], secs[i][key][2]) for i in run]],
               [[(u, v1 - 0.01) for u in us], [(u, v0 + 0.01) for u in us]], facing=toward_field)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        for lp, sec in zip(loop, secs):
            sec["_top"] = self.roof_height(*self.at(lp, sec["rim"][3], 0.0)[::2]) - 0.3
            sec["_out"] = max(sec["low_rail"][0] + 1.0, min(self.facade_depth(lp) - 1.5, sec["rim"][3] + 3.0))
        self.secs, self.light_points = secs, []
        n, per = len(loop) - 1, 6
        for k, a in enumerate(range(0, n, per)):
            self._house(k, loop, secs, list(range(a, min(a + per, n) + 1)))
        self.prefix = "mb"
        self._clocks()
        self._tunnels()
        self._roof()
        self._lights()
        self._halo()
        self._window(loop, secs)
        self._wings(loop, secs)
        self._column()
        self._ends(loop, secs)
        self.nosebleed = self.CUTAWAY
        self._facade()
        self._exterior()
        self._clear_crowd()
        # The underside fan is planar mapped. Share its apex and the
        # vertices at panel joins, preserving every UV and normal.
        roof = self.meshes["mb_roof_under"]
        seen = {}
        for st in roof.groups["mb_roof_under"]:
            for j,v in enumerate(st):
                st[j] = seen.setdefault((roof.P[v],roof.UV[v]),v)
        mm.compact_mesh(roof)
        return self

    def _house(self, k, loop, secs, idx):
        q = self.Q
        a, b, c = (self.meshes.setdefault(f"mb_house{k:02d}_{t}", Mesh(f"mb_house{k:02d}_{t}")) for t in "abc")
        Z = [s["zone"] for s in secs]

        def runs(test):
            out, cur = [], []
            for i in idx[:-1]:
                if test(i, i + 1):
                    cur = cur or [i]
                    cur.append(i + 1)
                elif cur:
                    out.append(cur)
                    cur = []
            return out + ([cur] if cur else [])
        both = lambda key: (lambda i, j: Z[i][key] and Z[j][key])  # noqa: E731
        has = lambda key: (lambda i, j: key in secs[i] and key in secs[j])  # noqa: E731
        S = lambda m, mat, run, lo, hi, face, **kw: self._stretch(m, mat, loop, secs, run, lo, hi, face, **kw)  # noqa: E731
        total = loop[-1].s
        wu = round(total / 19.2) / total
        W = q["wall"]
        # the concourse floor behind the lower stand, out to the shell: no camera looks down past the decks to the lawn
        S(a, "mb_black", idx, lambda s: (s["low_rail"][0] - 0.1, s["low_rail"][1] - 0.35), lambda s: (s["_out"], s["low_rail"][1] - 0.35), up)
        # the field wall, the open suites along midfield under their LED band, the low suites behind the end walls
        for run in runs(lambda i, j: not (Z[i]["patio"] and Z[j]["patio"])):
            a.grid("mb_wall", [[(loop[i].x, 0.0, loop[i].z) for i in run], [(loop[i].x, W, loop[i].z) for i in run]],
                   [[(loop[i].s * wu, 1.0) for i in run], [(loop[i].s * wu, 0.0) for i in run]], facing=toward_field)
        for run in runs(lambda i, j: not (Z[i]["patio"] and Z[j]["patio"]) and not (Z[i]["end"] and Z[j]["end"])):
            S(a, "mb_concrete", run, lambda s: (0.0, W), lambda s: s["lower"][0], up_toward_field, v=(0.0, 0.15))
        for run in runs(both("patio")):
            pd = q["patio_d"]
            S(a, "mb_rail", run, lambda s: (0.0, 0.0), lambda s: (0.0, 1.1), toward_field, u=1 / 4.0)
            S(a, "mb_concrete", run, lambda s: (0.05, 0.3), lambda s: (pd, 0.3), up)
            S(a, "LIGHT_mb_concourse", run, lambda s: (pd, 0.3), lambda s: (pd, q["led"][0]), toward_field)
            S(a, "mb_black", run, lambda s: (0.02, q["led"][0]), lambda s: (pd, q["led"][0]), down)
            for i in (run[0], run[-1]):               # the suites' end walls: nothing of the lawn shows past the glass
                if not (Z[max(i - 1, 0)]["patio"] and Z[min(i + 1, len(Z) - 1)]["patio"]):
                    self._end_wall(a, loop[i], pd + 0.1, 0.0, q["led"][0])
            for i in run:
                secs[i]["patio_led"] = (0.0, *q["led"])
            self._strip(a, loop, secs, run, "patio_led", 0.0, 0.5, None)
            S(a, "mb_concrete", run, lambda s: (0.0, q["led"][1]), lambda s: s["lower"][0], up, v=(0.0, 0.15))
        for run in runs(both("end")):
            e, (l0, l1) = q["end_d"], q["end_led"]
            S(a, "mb_black", run, lambda s: (0.0, W), lambda s: (0.25, W), up)
            S(a, "mb_concrete", run, lambda s: (0.25, 1.5), lambda s: (e + 3.0, 1.5), up)
            S(a, "mb_seat_club", run, lambda s: (.4,1.54), lambda s: (5.85,2.91),
              up_toward_field, u=.094, v=(0.,6/21.))
            S(a, "mb_frame", run, lambda s: (5.85,1.5), lambda s: (5.85,2.91), toward_field)
            S(a, "mb_rail", run, lambda s: (.18,W), lambda s: (.18,W+.22), toward_field, u=.26)
            S(a, "LIGHT_mb_concourse", run, lambda s: (e + 3.0, 1.5), lambda s: (e + 3.0, l0), toward_field)
            S(a, "mb_black", run, lambda s: (e, l0), lambda s: (e + 3.0, l0), down)
            for i in (run[0], run[-1]):
                if not (Z[max(i - 1, 0)]["end"] and Z[min(i + 1, len(Z) - 1)]["end"]):
                    self._end_wall(a, loop[i], e + 3.1, 1.5, l0)
            for i in run:
                secs[i]["end_led"] = (e, l0, l1)
            self._strip(a, loop, secs, run, "end_led", 0.0, 0.5, None)
            S(a, "mb_concrete", run, lambda s: (e, l1), lambda s: s["lower"][0], up, v=(0.0, 0.1))
        # the lower stand; along the sides its last rows run under the club terrace
        for run in runs(lambda i, j: Z[i]["end"] == Z[j]["end"] and Z[i]["patio"] == Z[j]["patio"]):
            self._seats(a, loop, secs, "lower", run)
        for run in runs(lambda i, j: Z[i]["end"] != Z[j]["end"] or Z[i]["patio"] != Z[j]["patio"]):
            self._seats(a, loop, secs, "lower", run)
        for run in runs(both("tall")):
            self._seats(b, loop, secs, "tall", run)
        side = both("side")
        for run in runs(side):
            S(b, "mb_rail", run, lambda s: s["low_rail"][:2], lambda s: s["low_rail"][::2], toward_field)
            # Raked club apron, with the glazed front tucked under the
            # ribbon. Close the narrow return where it overhangs the bend.
            lip = lambda s: (s["ribbon"][0], q["strip"][0])
            sill = lambda s: (s["ribbon"][0],min(15.9,s["low_rail"][1]+.55))
            S(b,"mb_seat_club",run,lambda s: s["lower"][-1],sill,
              up_toward_field,u=.09,v=(0.,7./21.))
            S(b,"LIGHT_mb_glass",run,sill,lip,toward_field,u=.12,v=(.87,.17))
            # Two bands on the apron where it is deep enough. Use the
            # same band builder and interpolate on the actual slope.
            for bay in runs(lambda i,j: i in run and j in run and
                            min(secs[t]["ribbon"][0]-secs[t]["low_rail"][0] for t in (i,j))>2.):
                profiles = []
                for t in bay:
                    start = np.array(secs[t]["lower"][-1])
                    delta = np.array(sill(secs[t]))-start
                    profiles.append([start+delta*f for f in (.15,.31,.47,.63,.79)])
                self._crowd(b,[loop[t] for t in bay],profiles)
            self._strip(b, loop, secs, run, "ribbon", 0.0, 0.5, "strip")
            S(b, "mb_black", run, lambda s: (s["ribbon"][0]+.17, q["mid"][0]),
              lambda s: s["mid_soffit"][::2], down)
            S(b, "LIGHT_mb_suite", run, lambda s: (s["ribbon"][0] + .17, q["strip"][1]),
              lambda s: (s["ribbon"][0] + .17, q["mid"][0]), toward_field, u=1 / 13.0)
            self._seats(b, loop, secs, "club", run, mats=("mb_seat_club",) * 3)
            S(b, "LIGHT_mb_glass", run, lambda s: s["club_back"][:2], lambda s: s["club_back"][::2], toward_field)
        for run in runs(lambda i, j: not side(i, j) and not (Z[i]["tall"] and Z[j]["tall"])):
            S(b, "mb_concrete", run, lambda s: s["low_rail"][:2], lambda s: s["low_rail"][::2], toward_field, v=(0.6, 0.2))
            if all(not Z[i]["window"] for i in run):
                S(b, "mb_concrete", run, lambda s: s["end_floor"][::2], lambda s: s["end_floor"][1:], up)
                S(b, "LIGHT_mb_glass", run, lambda s: s["end_back"][:2], lambda s: s["end_back"][::2], toward_field)
        for i in idx[:-1]:                          # where the ribbon stops: the black end of the club terrace
            if Z[i]["side"] != Z[i + 1]["side"]:
                j, o = (i, i + 1) if Z[i]["side"] else (i + 1, i)
                s, lp = secs[j], loop[j]
                w = np.array([loop[o].x - lp.x, 0.0, loop[o].z - lp.z])
                d0, d1 = s["ribbon"][0], s["ribbon"][0] + 4.6
                b.quad("mb_black", self.at(lp, d0, 14.8), self.at(lp, d1, 14.8), self.at(lp, d1, q["mid"][0]), self.at(lp, d0, q["mid"][0]), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, w=w: w)
        # the middle deck of dark club seats, the upper suites on their steel edge, the upper deck
        for run in runs(has("mid_front")):
            S(c, "mb_fascia", run, lambda s: s["mid_front"][:2], lambda s: s["mid_front"][::2], toward_field, u=1 / 20.0)
            S(c, "mb_black", run, lambda s: s["mid_soffit"][::2], lambda s: s["mid_soffit"][1:], down)
            # Tinted safety glass and slender cap return to the first row.
            S(c,"LIGHT_mb_glass",run,lambda s:s["mid_front"][::2],
              lambda s:(s["mid_front"][0],q["mid"][1]+.78),toward_field,u=.085,v=(.96,.56))
            S(c,"mb_rail",run,lambda s:(s["mid_front"][0],q["mid"][1]+.78),
              lambda s:(s["mid_front"][0],q["mid"][1]+.98),toward_field,u=.19)
            S(c,"mb_frame",run,lambda s:s["mid_front"][::2],lambda s:s["mid_seats"][0],up)
            self._seats(c, loop, secs, "mid_seats", run, mats=("mb_seat_club",) * 3, ceiling=[(secs[i]["foot"][0], secs[i]["foot"][1]) if "foot" in secs[i] else None for i in run])
        for run in runs(lambda i, j: has("mid_back")(i, j) and Z[i]["closed"] == Z[j]["closed"]):
            S(c, "LIGHT_mb_glass", run, lambda s: s["mid_seats"][-1], lambda s: s["mid_back"][::2], toward_field, u=1 / 12.0)
        for run in runs(lambda i, j: has("mid_back")(i, j) and Z[i]["closed"] != Z[j]["closed"]):
            S(c, "LIGHT_mb_glass", run, lambda s: s["mid_seats"][-1], lambda s: s["mid_back"][::2], toward_field)
        for run in runs(has("foot")):
            S(c, "mb_fascia", run, lambda s: s["foot"][:2], lambda s: s["foot"][::2], toward_field, u=1 / 20.0)
            S(c, "mb_concrete", run, lambda s: s["foot_soffit"][::2], lambda s: s["foot_soffit"][1:], down)
            S(c, "mb_concrete", run, lambda s: s["foot_floor"][::2], lambda s: s["foot_floor"][1:], up)
            S(c, "mb_black", run, lambda s: (min(s["foot"][0]+.2,s["up_fascia"][0]-.07), q["upper"][0]),
              lambda s: s["up_soffit"][::2], down)
            S(c, "LIGHT_mb_suite", run, lambda s: (s["foot"][0] + .2, q["foot"][1]),
              lambda s: (min(s["foot"][0]+.2,s["up_fascia"][0]-.07), q["upper"][0]), toward_field, u=1 / 11.0)
            self._seats(c, loop, secs, "suite", run, mats=("mb_seat_club",) * 3, ceiling=[(secs[i]["up_fascia"][0], secs[i]["up_fascia"][1]) for i in run])
            S(c, "LIGHT_mb_glass", run, lambda s: s["suite_back"][:2], lambda s: s["suite_back"][::2], toward_field)
        for run in runs(lambda i,j: has("upper")(i,j) and Z[i]["closed"] != Z[j]["closed"]):
            # Front and soffit follow the change in level at the west end.
            j,o = run if Z[run[0]]["closed"] else run[::-1]
            tri = [np.array(self.at(loop[i],*point)) for i,point in
                   ((j,secs[j]["mid_back"][::2]),(o,secs[o]["mid_back"][::2]),(o,secs[o]["up_soffit"][1:]))]
            ids = [c.v(p,uv,toward_field(p)) for p,uv in zip(tri,((0.,1.),(1.,1.),(1.,0.)))]
            n = np.cross(tri[1]-tri[0],tri[2]-tri[0])
            c.strip("LIGHT_mb_glass",ids if math.np_dot(n,toward_field(tri[0]))>0 else ids[::-1])
        for run in runs(has("up_fascia")):
            S(c, "mb_concrete", run, lambda s: s["up_soffit"][::2], lambda s: s["up_soffit"][1:], down)
            S(c, "mb_rail", run, lambda s: s["up_fascia"][::2],
              lambda s: (s["up_fascia"][0], s["up_fascia"][2] + .94), toward_field, u=.21)
            S(c,"mb_frame",run,lambda s:s["up_fascia"][::2],lambda s:s["upper"][0],up)
            self._seats(c, loop, secs, "upper", run, mats=("mb_seat_mid", "mb_seat_back", "mb_seat_back"))
            S(c, "mb_concrete", run, lambda s: s["rim"][:2], lambda s: s["rim"][::2], toward_field, v=(0.4, 0.2))
            S(c, "mb_concrete", run, lambda s: s["rim"][::2], lambda s: (s["rim"][3], s["rim"][2]), up)
            S(c, "mb_skylight", run, lambda s: (s["rim"][3], s["rim"][2]), lambda s: (s["rim"][3], s["_top"]), toward_field, u=1/14., v=(.99, .01))
        for run in runs(lambda i, j: has("up_fascia")(i, j) and not (Z[i]["closed"] and Z[j]["closed"])):
            self._strip(c, loop, secs, run, "up_fascia", 0.5, 1.0, "upper")
        for run in runs(both("closed")):
            S(c, "mb_fascia", run, lambda s: s["up_fascia"][:2], lambda s: s["up_fascia"][::2], toward_field, u=1 / 20.0)

    def _end_wall(self, m, lp, depth, y0, y1):
        """A black wall square to the field that closes one end of a row of suites, seen from the row's middle."""
        P, R = self.at(lp, 0.05, y0), self.at(lp, depth, y0)
        side = (0.0, 0.0, -math.copysign(1.0, lp.z)) if abs(lp.nx) > 0.5 else (-math.copysign(1.0, lp.x), 0.0, 0.0)
        m.quad("mb_black", P, R, (R[0], y1, R[2]), (P[0], y1, P[2]), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p: side)

    def _box(self, m, mat, x0, x1, y0, y1, z0, z1, uv=0.1):
        m.box(mat, np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)), (abs(x1 - x0) / 2, abs(y1 - y0) / 2, abs(z1 - z0) / 2), uvscale=uv, bottom=True)

    def _post(self, m, mat, x0, x1, y0, y1, z0, z1):
        plan = [(x0,z0), (x1,z0), (x1,z1), (x0,z1), (x0,z0)]
        m.grid(mat, [[(x,y,z) for x,z in plan] for y in (y0,y1)],
               [[(u*.2,v) for u in range(5)] for v in (1.,0.)],
               facing=lambda p: np.array([p[0]-(x0+x1)/2, 0., p[2]-(z0+z1)/2]))

    def _clocks(self):
        """The play clocks' black boxes over the middle of the low LED band behind each end wall."""
        q, m = self.Q, self.meshes.setdefault("mb_tunnels", Mesh("mb_tunnels"))
        z, y = q["end"] + q["end_d"] - 0.55, 4.45
        for s in (1.0, -1.0):
            m.box("mb_black", np.array([0.0, y, s * (z + 0.25)]), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)), (2.1, 1.4, 0.25), uvscale=0.1, bottom=True)
            for x in (-20.,-13.,-6.5,6.5,13.,20.):
                self._post(m, "mb_frame", x-.23, x+.23, 1.5, q["end_led"][0],
                          s*(z+1.12), s*(z+1.58))
        self.play_clock = (0.0, y, z)

    def _tunnels(self):
        """The four corner tunnels: a dark mouth between light cheeks under a black canopy that rises to the stand, the star on it."""
        m = self.meshes.setdefault("mb_tunnels", Mesh("mb_tunnels"))
        for sx in (1, -1):
            for sz in (1, -1):
                n = np.array([-0.40 * sx, 0.0, -0.917 * sz])
                r = np.array([n[2], 0.0, -n[0]])
                if r[0] < 0:
                    r = -r
                c = np.array([25.2 * sx, 0.0, 60.0 * sz])
                w, h, L = 2.3, 3.3, 9.0
                up_ = np.array([0.0, 1.0, 0.0])
                A, B = c - r * w, c + r * w
                m.quad("mb_black", A - n * 0.6, B - n * 0.6, B - n * 0.6 + up_ * h, A - n * 0.6 + up_ * h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, n=n: n)
                T0, T1 = A - r * 0.35 + up_ * h, B + r * 0.35 + up_ * h
                back = -n * L + up_ * 2.5
                m.quad("mb_black", T0, T1, T1 + back, T0 + back, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, n=n: n * 0.4 + np.array([0.0, 1.0, 0.0]))
                # Folded edge of the hood and the dark reveal between the cheeks.
                drop = up_ * .24
                m.quad("mb_frame", T0-drop, T1-drop, T1, T0, (0,1),(1,1),(1,0),(0,0), facing=lambda p_, n=n: n)
                for edge, side in ((T0,-r),(T1,r)):
                    m.quad("mb_black",edge,edge+back,edge+back+side*.08,edge+side*.08,
                           (0,1),(1,1),(1,0),(0,0),facing=up)
                    edge = edge + side*.08
                    m.quad("mb_black", edge-drop, edge+back-drop, edge+back, edge,
                           (0,1),(1,1),(1,0),(0,0),facing=lambda p_, side=side: side)
                s0, s1 = 0.12, 0.62
                C0, C1 = c - r * 1.35 + up_ * (h + 0.05), c + r * 1.35 + up_ * (h + 0.05)
                u0, u1 = (1, 0) if sz > 0 else (0, 1)
                m.quad("mb_star", C0 + back * s0, C1 + back * s0, C1 + back * s1 * 0.75, C0 + back * s1 * 0.75, (u0, 1), (u1, 1), (u1, 0), (u0, 0), facing=lambda p_, n=n: n * 0.4 + np.array([0.0, 1.0, 0.0]))
                for e, o in ((A - r * 0.35, -r), (B + r * 0.35, r)):
                    for f in (o, -o):
                        g = e + f * 0.03
                        m.quad("mb_concrete", g, g - n * L, g - n * L + up_ * (h + 2.5), g + up_ * h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=f: f)

    # -- the window's end -----------------------------------------------------------------------------------------------
    def _window(self, loop, secs):
        """The window to the city: the glass on the outline from the ground floor up to the roof, the walk behind the last rows and
        the bridge over it with the building's name, their posts, the big diagonal braces and the floor beside the tall stand."""
        q, m = self.Q, self.meshes.setdefault("mb_window", Mesh("mb_window"))
        arc = self.window_arc()
        x0, x1, y0, K = arc[0][0], arc[-1][0], 15.6, 6
        inward = lambda p_: np.array([-p_[0], 0.0, -p_[2]])  # noqa: E731
        u = [(x - x0) / 22.0 for x, _z in arc]
        rows, uvs = [], []
        for k in range(K + 1):
            f, row = (0.0, 0.12, 0.26, 0.44, 0.62, 0.81, 1.0)[k], []
            for x, z in arc:
                top = self.roof_height(*self.pull_inside(x, z, 25.0)) - 0.2
                y = y0 + (top - y0) * f
                # the shell folds in at the glass band's top: the lowest rows already stand where it leaves room
                px, pz = min((self.pull_inside(x, z, max(y, low), 1.3) for low in (0.0, 20.6, 22.5)), key=lambda p_: p_[1])
                if k == K:
                    y = self.roof_height(px, pz) - 0.2
                row.append((px, y, pz))
            rows.append(row)
            uvs.append([(uu, 1.0 - 1.65*f) for uu in u])
        m.grid("LIGHT_mb_window", rows, uvs, facing=inward)
        lim = lambda x, y: float(np.interp(x, [p_[0] for p_ in rows[0]], [self.pull_inside(p_[0], a_[1], y)[1] for p_, a_ in zip(rows[0], arc)])) - 0.4  # noqa: E731
        xs = [float(v) for v in np.linspace(-41.0, 41.0, 9)]
        T, w, B = q["tall"], q["walk"], q["bridge"]
        # the ground floor from the lower stand's last rows out to the glass, the walk over it
        m.grid("mb_concrete", [[(x, 15.9, 94.9 if x > 10.0 else 101.0) for x in xs], [(x, 15.9, lim(x, 15.9)) for x in xs]], [[(x / 8, 0.0) for x in xs], [(x / 8, 4.0) for x in xs]], facing=up)
        for y, z, h in ((w, T["z"] + 0.2, 1.0), (B["y1"], B["z"], B["y1"] - B["y0"])):
            front = [(x, max(z, 119.6) if x > 20.0 else z) for x in xs]     # beside the tall stand the walk keeps behind the picture
            back = [(x, max(z_ + 2.0, min(z + (10.9 if y == w else 7.), lim(x, y)))) for x, z_ in front]
            U = [[(x / 8, v) for x in xs] for v in (1.0, 0.0)]
            m.grid("mb_concrete", [[(x, y, z_) for x, z_ in front], [(x, y, z_) for x, z_ in back]], U, facing=up)
            m.grid("mb_concrete", [[(x, y - h, z_) for x, z_ in front], [(x, y - h, z_) for x, z_ in back]], U, facing=down)
            m.grid("mb_rail", [[(x, y+dh, z_) for x,z_ in front] for dh in (0.,1.15)],
                   [[(x/4,v) for x in xs] for v in (1.,0.)], facing=toward_field)
            m.grid("mb_frame", [[(x, y - h, z_) for x, z_ in front], [(x, y, z_) for x, z_ in front]], U, facing=toward_field)
        face = np.array([0.0, 0.0, -1.0])
        m.quad("mb_black", (41.0, B["y0"], B["z"] - 0.05), (-41.0, B["y0"], B["z"] - 0.05), (-41.0, B["y1"], B["z"] - 0.05), (41.0, B["y1"], B["z"] - 0.05), (0, 1), (6, 1), (6, 0), (0, 0), facing=lambda p_: face)
        m.quad("mb_name", (12.3, B["y0"] + 0.1, B["z"] - 0.12), (-9.0, B["y0"] + 0.1, B["z"] - 0.12), (-9.0, B["y1"] - 0.1, B["z"] - 0.12), (12.3, B["y1"] - 0.1, B["z"] - 0.12), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        for x in (-40., -16., -8., 3., 12., 21., 26., 40.):
            self._post(m, "mb_frame", x - 0.55, x + 0.55, w, B["y0"], B["z"] + .5, B["z"] + 1.5)
            if x > 12:
                self._post(m, "mb_frame", x-.55, x+.55, 15.9, w-1., B["z"]+.5, B["z"]+1.5)
        for s, xa, xb in ((1.0, 28.55, 10.5), (-1.0, -22.3, -8.0)):       # the braces from the columns' heads down to the bridge
            a0, a1 = np.array([xa, 52.0, 118.35]), np.array([xb, B["y1"], B["z"] + 1.2])
            end = np.array([0., .62, 0.])
            foot = np.array([s*.58, 0., 0.])
            m.quad("mb_frame", a0 - end, a0 + end, a1 - foot, a1 + foot, (0, 0), (0.15, 0), (0.15, 3), (0, 3), facing=lambda p_: face)
        # the side walls beside the glass, inside the shell
        ends = {}
        for lp, sec in zip(loop, secs):
            if lp.nz > 0.5 and "upper" in sec:
                p_ = self.at(lp, sec["rim"][3], 0.0)
                if abs(p_[0]) < abs(ends.get(p_[0] > 0, (999.0, 0.0))[0]):
                    ends[p_[0] > 0] = (p_[0], p_[2] - 1.0)
        zg = lambda x: float(np.interp(x, [a_[0] for a_ in arc], [a_[1] for a_ in arc]))  # noqa: E731
        for right, s in ((False, 1.0), (True, -1.0)):
            xi, zi = ends[right]
            xo, zo = xi, zg(xi)
            ytop = self.roof_height(*self.pull_inside(xo, zo, 50.0)) - 0.3
            pts = []
            for k in range(K + 1):
                y = 15.6 + (ytop - 15.6) * k / K
                ex, ez = self.pull_inside(xo, zo, max(y, 20.6), 1.5)
                if k == K:
                    y = min(self.roof_height(ex, ez), self.roof_height(xi, zi)) - 0.3
                pts.append(((ex, y, ez), (xi, y, zi)))
            m.grid("mb_frame", [[a_, b_] for a_, b_ in pts], [[(0.0, 1.0 - k / K), (1.0, 1.0 - k / K)] for k in range(K + 1)], facing=lambda p_, s=s: np.array([s, 0.0, 0.0]))
        self.window = dict(x0=x0, x1=x1, y0=y0, arc=arc, z=float(np.interp(0.0, [a_ for a_, _b in arc], [b_ for _a, b_ in arc])))

    #: The glass triangles between the shell's wings, over the upper deck's last row: (first, last, apex, share of the wall's
    #: height, pier's first, pier's last) in points of the field wall's loop. MEASURED on four photos with solved cameras (mb000,
    #: mb072, mb083, mb096n for the -x side and the window's shoulders, mb049 for -x and the end across from the window). The two
    #: of the +x side follow from the shell's half turn (DESIGN: mb049 shows only the edge of one).
    WINGS = ((20.9, 22.5, 22.0, 0.74, 22.4, 23.1), (27.9, 29.1, 28.6, 0.74, 28.9, 29.7), (34.7, 36.2, 36.0, 0.74, 36.1, 37.0),
             (41.3, 42.5, 42.2, 0.74, 42.4, 43.1), (46.9, 48.5, 48.0, 0.74, 48.4, 49.1), (1.9, 3.1, 2.6, 0.74, 3.0, 3.7),
             (8.7, 10.0, 10.0, 0.96, None, None), (16.0, 17.1, 16.0, 0.96, 16.6, 17.3))

    def _wings(self, loop, secs):
        m = self.meshes.setdefault("mb_wings", Mesh("mb_wings"))

        def at(t, off, share=None, up=0.0):
            """A point ``off`` metres before the wall behind the last row, at a share of its height or ``up`` metres over its foot."""
            i = min(int(t), len(loop) - 2)
            P = []
            for j in (i, i + 1):
                d, y, top = secs[j]["rim"][3] - off, secs[j]["rim"][2], secs[j]["_top"]
                P.append(np.array(self.at(loop[j], d, y + (up if share is None else (top - y) * share)), float))
            return tuple(P[0] + (P[1] - P[0]) * (t - i))
        # Narrow slatted galleries above the last row, against the
        # solid wall between the triangular lights.
        for ts in ((23.25,24,25,26,27,27.8), (37.25,38,39,40,41.1), (49.25,50,51,52,1,1.8)):
            m.grid("mb_louvers", [[at(t,.14,up=y) for t in ts] for y in (0.,3.65)],
                   [[(float(j),v) for j in range(len(ts))] for v in (.99,.01)], facing=toward_field)
        for a, b, apex, share, p0, p1 in self.WINGS:
            ts = sorted({a, b, apex} | {float(k) for k in range(int(a) + 1, int(b) + 1) if a < k < b})
            h = lambda t: share * max(0.01, min(1.0, (t - a) / (apex - a) if t < apex else (b - t) / (b - apex) if b > apex else 1.0))  # noqa: E731
            low, high = [at(t, 0.35, 0.0) for t in ts], [at(t, 0.35, h(t)) for t in ts]
            us = [0.0]
            for q0, q1 in zip(low[:-1], low[1:]):
                us.append(us[-1] + math.dist(q0, q1) / 12.0)
            m.grid("LIGHT_mb_window", [low, high], [[(u, 1.0) for u in us], [(u, 1.0 - (t[1] - q[1]) / 12.0) for u, q, t in zip(us, low, high)]], facing=toward_field)
            for u, v in zip(ts[:-1],ts[1:]):
                if v-u < .01:
                    continue
                p, r = np.array(at(u,.41,h(u))), np.array(at(v,.41,h(v)))
                m.quad("mb_frame", p, r, r+[0,.45,0], p+[0,.45,0],
                       (0,0),(2,0),(2,.15),(0,.15),facing=toward_field)
            if p0 is None:
                continue
            c = (np.array(at(p0, 0.0, 0.0)) + np.array(at(p1, 0.0, 0.0))) / 2
            out = lambda p_, c=c: np.array([p_[0] - c[0], 0.0, p_[2] - c[2]])  # noqa: E731
            height = 7.2 if a in (34.7,41.3) else 4.8
            plan = ((p0, 0.0), (p0, 1.6), (p1, 1.6), (p1, 0.0))
            m.grid("mb_frame", [[at(t, o, up=0.0) for t, o in plan], [at(t, o, up=height) for t, o in plan]], [[(u, 1.0) for u in (0.0, 0.2, 1.0, 1.2)], [(u, 0.4) for u in (0.0, 0.2, 1.0, 1.2)]], facing=out)
            m.quad("mb_frame", at(p0, 1.6, up=height), at(p1, 1.6, up=height), at(p1, 0.0, up=height), at(p0, 0.0, up=height), (0, 0), (1, 0), (1, 0.2), (0, 0.2), facing=up)

    def _column(self):
        """The two hanging columns before the glass: the tall picture on the left one, the flag on the right one."""
        q, m = self.Q, self.meshes.setdefault("mb_column", Mesh("mb_column"))
        face = np.array([0.0, 0.0, -1.0])
        p, f = q["picture"], q["flag"]
        self._box(m, "mb_black", p["x"] - p["w"] / 2 - 0.3, p["x"] + p["w"] / 2 + 0.3, p["y0"] - 0.4, p["top"], p["z"], p["z"] + 1.8)
        x0, x1, z = p["x"] + p["w"] / 2, p["x"] - p["w"] / 2, p["z"] - 0.06
        m.quad("LIGHT_mb_column", (x0, p["y0"], z), (x1, p["y0"], z), (x1, p["y1"], z), (x0, p["y1"], z), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        self._box(m, "mb_concrete", f["x"] - f["w"] / 2, f["x"] + f["w"] / 2, f["y0"], f["top"], f["z"], f["z"] + 1.8)
        self._post(m, "mb_frame", f["x"] - 3.45, f["x"] + 3.45, q["walk"], f["y0"], f["z"] + .1, f["z"] + 1.7)
        fw = f["w"] * 0.90
        fh = fw / 0.508
        a, b, z = f["x"] + fw / 2, f["x"] - fw / 2, f["z"] - 0.06
        m.quad("mb_flag", (a, f["top"] - 0.3 - fh, z), (b, f["top"] - 0.3 - fh, z), (b, f["top"] - 0.3, z), (a, f["top"] - 0.3, z), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        for x, z in ((p["x"], p["z"] + 0.9), (f["x"], f["z"] + 0.9)):     # hung from the roof
            top = self.roof_height(x, z)
            y = p["top"] if x > 0 else f["top"]
            if top > y + 0.3:
                for depth in (z-.53,z+.53):
                    xl, xr = x-2.25, x+2.25
                    m.quad("mb_truss",(xl,y,depth),(xr,y,depth),
                           (xr,self.roof_height(xr,depth),depth),(xl,self.roof_height(xl,depth),depth),
                           (0,.49),(1,.49),(1,.01),(0,.01),facing=lambda p: face)

    def _ends(self, loop, secs):
        """What closes the decks beside the window, the picture on the tall stand's edge, its glass stair rails, the star and the
        windows and square columns round the top of the bowl."""
        q, m = self.Q, self.meshes.setdefault("mb_ends", Mesh("mb_ends"))
        n = len(loop) - 1
        for i in range(n):
            if ("upper" in secs[i]) == ("upper" in secs[i + 1]):
                continue
            j, o = (i, i + 1) if "upper" in secs[i] else (i + 1, i)
            lp, s = loop[j], secs[j]
            w = np.array([loop[o].x - lp.x, 0.0, loop[o].z - lp.z])
            for (d0, a0, a1), (d1, b0, b1) in (((s["up_fascia"][0] - 0.3, 31.9, 34.4), (s["upper"][-1][0] + 0.6, 31.9, s["upper"][-1][1] + 1.1)),
                                               ((s["mid_front"][0] - 0.3, 19.9, 22.4), (s["mid_back"][0], 19.9, s["mid_back"][1] + 1.1)),
                                               ((s["foot"][0] - 0.3, 28.1, 31.9), (s["suite_back"][0], 28.1, 31.9))):
                m.quad("mb_frame", self.at(lp, d0, a0), self.at(lp, d1, b0), self.at(lp, d1, b1), self.at(lp, d0, a1), (0, 1), (2, 1), (2, 0), (0, 0), facing=lambda p_, w=w: w)
            d = s["rim"][3]
            m.quad("mb_skylight", self.at(lp, s["upper"][-1][0], s["rim"][2]), self.at(lp, d, s["rim"][2]), self.at(lp, d, s["_top"]), self.at(lp, s["upper"][-1][0], s["_top"]), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, w=w: w)
        # the wall under the middle deck beside the window: the star on black to the left, the bar's glass to the right
        for sx in (1.0, -1.0):
            P_ = ((61.0 * sx, 85.8), (51.2 * sx, 92.6), (38.4 * sx, 103.6) if sx > 0 else (-42.5, 100.1))
            for k, mat in enumerate(("mb_black", "LIGHT_mb_glass") if sx > 0 else ("LIGHT_mb_concourse", "LIGHT_mb_glass")):
                (ax, az), (bx, bz) = P_[k], P_[k + 1]
                f = np.array([-sx * 0.6, 0.0, -0.8])
                m.quad(mat, (ax, 16.0, az), (bx, 16.0, bz), (bx, 20.1, bz), (ax, 20.1, az), (0, 1), (1.5, 1), (1.5, 0), (0, 0), facing=lambda p_, f=f: f)
        c, r, f = np.array([56.3, 18.3, 89.1]), np.array([-0.82, 0.0, 0.57]), np.array([-0.57, 0.0, -0.82])
        h = np.array([0.0, 1.5, 0.0])
        A, B_ = c - r * 1.5 + f * 0.1, c + r * 1.5 + f * 0.1
        m.quad("mb_star", A - h, B_ - h, B_ + h, A + h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: f)
        # the picture on the tall stand's edge: a triangle with a curved long side
        tl, m1, m2, tip, bl = (np.array(p_) for p_ in q["edge"])
        nrm = np.array([0.93, 0.0, -0.37])
        poly = [bl, tip, m2, m1, tl]
        lo, hi = float(tip[2]), float(bl[2])
        for P0, mat, off in ((poly, "LIGHT_mb_edge", 0.0),):
            ids = [m.v(tuple(p_ + nrm * off), ((hi - p_[2]) / (hi - lo), 1.0 - (p_[1] - 15.6) / 9.8), tuple(nrm)) for p_ in P0]
            for a_, b_ in ((1, 2), (2, 3), (3, 4)):
                tri_ = [ids[0], ids[a_], ids[b_]]
                pa, pb, pc = P0[0], P0[a_], P0[b_]
                m.strip(mat, tri_ if float(math.np_dot(np.cross(pb - pa, pc - pa), nrm)) > 0 else [tri_[0], tri_[2], tri_[1]])
        T = q["tall"]
        for a_, b_ in zip((tip, m2, m1), (m2, m1, tl)):               # the dark cap over its curve, back to the stand's edge
            m.quad("mb_black", a_, b_, b_ + [-1.4, 0.4, 0.0], a_ + [-1.4, 0.4, 0.0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.3, 1.0, -0.4]))
        apron = [self.at(loop[12],*secs[12]["tall"][k]) for k in (0,6,14,20)]
        m.grid("mb_frame",[apron,[p+[-1.4,.4,0.] for p in (tip,m2,m1,tl)]],
               [[(i,v) for i in range(4)] for v in (0.,1.)],facing=up)
        for i,(lp, sec) in enumerate(zip(loop, secs)):
            if lp.z > 48 and abs(lp.x) in (26.6,27.5,28.0,22.5):
                # Follow the edge of this particular fan of rows. An
                # offset along the tangent clips the crowd on narrow bays.
                for other in (i-1,i+1):
                    r = []
                    for k in (6,12,18,24,30):
                        a = np.array(self.at(lp,*sec["lower"][k]))
                        b = np.array(self.at(loop[other],*secs[other]["lower"][k]))
                        r.append(a+.024*(b-a))
                    m.grid("mb_frame",[r,[p+[0,.85,0] for p in r]],
                           [[(j,v) for j in range(5)] for v in (1.,0.)],facing=toward_field)
                    m.grid("mb_rail",[[p+[0,.85,0] for p in r],[p+[0,1.22,0] for p in r]],
                           [[(j,v) for j in range(5)] for v in (1.,0.)],facing=toward_field)
            if "tall" not in sec or lp.x not in q["rails"]:
                continue
            for other in (i-1,i+1):
                line = []
                for k in (0,20):
                    a = np.array(self.at(lp,*sec["tall"][k]))
                    b = np.array(self.at(loop[other],*secs[other]["tall"][k]))
                    line.append(a+.027*(b-a))
                p0,p1 = line
                m.quad("mb_frame",p0,p1,p1+[0,1.1,0],p0+[0,1.1,0],
                       (0,1),(4,1),(4,0),(0,0),facing=toward_field)
        # Walk beside the flag. The landing follows the splayed end of
        # the upper tier out to the bridge, supported on the walk below.
        face_in = lambda p: np.array([0.,0.,-1.])
        yb,yt = q["walk"],q["bridge"]["y1"]
        edge = loop[16]
        side = lambda z: edge.x + (z-edge.z)*edge.nx/edge.nz
        x0,x1 = -20.5,-35.1

        def landing(x,z0,z1,y):
            left = [(side(z),y,z) for z in (z0,z1)]
            right = [(x,y,z) for z in (z0,z1)]
            for h,face in ((0.,up),(-.58,down)):
                m.grid("mb_concrete",np.array([left,right])+[0,h,0],
                       [[(0,0),(0,1)],[(1,0),(1,1)]],facing=face)
            a,b = np.array(left[0]),np.array(right[0])
            m.quad("mb_concrete",a-[0,.58,0],b-[0,.58,0],b,a,
                   (0,1),(1,1),(1,.8),(0,.8),facing=face_in)
            m.quad("mb_rail",a,b,b+[0,1.1,0],a+[0,1.1,0],
                   (0,1),(1,1),(1,0),(0,0),facing=face_in)
            m.quad("mb_frame",b-[0,.58,0],np.array(right[1])-[0,.58,0],right[1],b,
                   (0,1),(1,1),(1,0),(0,0),facing=lambda p:np.array([1.,0.,0.]))

        def flight(start,stop,lo,hi,z0,z1,n):
            # Exposed treads, solid stringers, dark balusters and light cap.
            for z in (z0,z1):
                ends = [(start,lo,z),(stop,hi,z)]
                for mat,h0,h1 in (("mb_concrete",-.58,.27),("mb_rail",.27,1.08)):
                    m.grid(mat,[np.array(ends)+[0,h,0] for h in (h0,h1)],
                           [[(0,v),(abs(stop-start)/3.5,v)] for v in (1.,0.)],facing=face_in)
            m.quad("mb_frame",(start,lo-.58,z0),(stop,hi-.58,z0),
                   (stop,hi-.58,z1),(start,lo-.58,z1),(0,0),(4,0),(4,1),(0,1),facing=down)
            stair = []
            for j in range(n):
                for k in (j,j+1):
                    x,y = start+(stop-start)*j/n,lo+(hi-lo)*k/n
                    stair.append([(x,y,z0),(x,y,z1)])
            stair.append([(stop,hi,z0),(stop,hi,z1)])
            m.grid("mb_concrete",stair,[[(0,j*.08),(1,j*.08)] for j in range(len(stair))],
                   facing=lambda p:np.array([1.,1.,0.]))

        landing(x1,109.1,q["bridge"]["z"],yt)
        for lo,hi in ((yb,q["foot"][1]-.58),(q["foot"][1],yt-.58)):
            self._post(m,"mb_frame",-36.6,-35.55,lo,hi,113.3,114.5)
        flight(x0,x1,yb,yt,112.8,117.1,40)
        # The shorter return ends on the suite floor at the end wall.
        landing(x1,107.95,114.7,q["foot"][1])
        flight(-29.,x1,yb,q["foot"][1],111.95,114.7,18)
        # The lower flight bears on the end walk. Its nose projects
        # beyond the rail and is supported by the walk's concrete edge.
        m.quad("mb_concrete",(-29.,yb,111.95),(-26.,yb,111.95),(-26.,yb,112.7),(-29.,yb,112.7),
               (0,0),(1,0),(1,1),(0,1),facing=up)
        m.quad("mb_concrete",(-29.,yb-.58,111.95),(-26.,yb-.58,111.95),(-26.,yb,111.95),(-29.,yb,111.95),
               (0,.3),(1,.3),(1,0),(0,0),facing=face_in)

    def _back_z(self, loop, secs, x, sz):
        """The z of the bowl's back wall at x on one end."""
        P = sorted((self.at(lp, s["rim"][3], 0.0)[0], self.at(lp, s["rim"][3], 0.0)[2]) for lp, s in zip(loop[:-1], secs) if lp.nz * sz > 0.2 and "upper" in s)
        zs = [b for _a, b in P]
        v = float(np.interp(x, [a for a, _b in P], zs))
        near = [float(np.interp(x + e, [a for a, _b in P], zs)) for e in range(-9, 10)]
        return max([v] + near) if sz < 0 else min([v] + near)


def build(venue=VENUE, params=None):
    return AtlantaStadium(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG")                    # the 2004 sponsor boxes at the wall are gone
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "mb_seat_front": ("mb_seat_front", CLASS_OPAQUE), "mb_seat_mid": ("mb_seat_mid", CLASS_OPAQUE),
    "mb_seat_back": ("mb_seat_back", CLASS_OPAQUE), "mb_concrete": ("mb_concrete", CLASS_OPAQUE),
    "mb_seat_club": ("mb_seat_club", CLASS_OPAQUE), "mb_fascia": ("mb_fascia", CLASS_OPAQUE), "mb_rail": ("mb_rail", CLASS_OPAQUE), "LIGHT_mb_edge": ("LIGHT_mb_edge", CLASS_OPAQUE),
    "mb_wall": ("mb_wall", CLASS_OPAQUE), "LIGHT_mb_ribbon": ("LIGHT_mb_ribbon", CLASS_OPAQUE),
    "LIGHT_mb_glass": ("LIGHT_mb_glass", CLASS_OPAQUE), "LIGHT_mb_concourse": ("LIGHT_mb_concourse", CLASS_OPAQUE),
    "mb_portal": ("mb_portal", CLASS_OPAQUE), "mb_entry": ("mb_portal", CLASS_OPAQUE), "mb_skylight": ("mb_skylight", CLASS_OPAQUE),
    "mb_frame": ("mb_frame", CLASS_OPAQUE), "mb_black": ("mb_black", CLASS_OPAQUE),
    "LIGHT_mb_suite": ("LIGHT_mb_suite", CLASS_ALPHA),
    "mb_louvers": ("mb_louvers", CLASS_OPAQUE),
    "mb_truss": ("mb_truss", CLASS_ALPHA),
    "mb_roof_under": ("mb_roof_under", CLASS_OPAQUE), "mb_ring": ("mb_ring", CLASS_OPAQUE),
    "mb_roof_top": ("mb_roof_top", CLASS_OPAQUE), "LIGHT_mb_lights": ("LIGHT_mb_lights", CLASS_OPAQUE),
    "LIGHT_mb_halo": ("LIGHT_mb_halo", CLASS_OPAQUE), "LIGHT_mb_window": ("LIGHT_mb_window", CLASS_ALPHA),
    "mb_panel": ("mb_panel", CLASS_OPAQUE), "mb_glass_out": ("mb_glass_out", CLASS_OPAQUE),
    "mb_glass_window": ("mb_glass_window", CLASS_OPAQUE), "mb_wedge": ("mb_skylight", CLASS_OPAQUE),
    "mb_panel_top": ("mb_panel", CLASS_OPAQUE), "mb_pinwheel": ("mb_pinwheel", CLASS_OPAQUE),
    "mb_star": ("mb_star", CLASS_ALPHA), "mb_sign": ("mb_sign", CLASS_ALPHA), "mb_name": ("mb_name", CLASS_OPAQUE),
    "mb_flag": ("mb_flag", CLASS_OPAQUE),
    "LIGHT_mb_column": ("LIGHT_mb_column", CLASS_OPAQUE),
    "mb_plaza": ("mb_plaza", CLASS_OPAQUE),
    **{k: (k, CLASS_OPAQUE) for k in SKYLINE_STYLES}, "LIGHT_mb_tw_gold": ("LIGHT_mb_tw_gold", CLASS_OPAQUE),
    "mb_tw_roof": ("mb_concrete", CLASS_OPAQUE),
    "mb_sky": ("mb_sky", CLASS_OPAQUE), "mb_glass_base": ("mb_glass_base", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night. Under the closed roof the bowl is lit the same in
#: every time of day (the record stays indoor), a little warmer in the afternoon; outside, the sun by day and the lit
#: glass at night.
BASE = {
    "mb_seat_front": (212, 206, 198), "mb_seat_mid": (212, 206, 198), "mb_seat_back": (212, 206, 198),
    "crowd": (222, 216, 210), "mb_seat_club": (212, 206, 198), "mb_fascia": (212, 206, 196), "mb_rail": (220, 214, 200), "LIGHT_mb_edge": (255, 255, 255),
    "mb_concrete": (206, 200, 192), "mb_wall": (230, 224, 220),
    "LIGHT_mb_ribbon": (255, 255, 255), "LIGHT_mb_glass": (196, 190, 255), "LIGHT_mb_concourse": (214, 208, 255),
    "mb_portal": (160, 156, 150), "mb_entry": (160, 156, 150), "mb_skylight": (196, 194, 190), "mb_frame": (196, 192, 186), "mb_black": (200, 196, 190),
    "mb_roof_under": (230, 222, 150), "mb_ring": (200, 194, 150), "mb_roof_top": (236, 226, 110),
    "LIGHT_mb_lights": (255, 255, 255), "LIGHT_mb_halo": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    # pass 3 (main: "silver-grey metal, not white"): the petals at about their texture's own grey by day (the game draws
    # a texture modulated by twice its vertex colour: 226 had them near white); their facets over the roofline a little
    # lighter, facing the sky
    "LIGHT_mb_window": (240, 232, 255), "mb_panel": (216, 204, 122), "mb_glass_out": (236, 220, 110), "mb_glass_window": (236, 220, 110), "mb_wedge": (206, 194, 110),
    "mb_panel_top": (176, 166, 110), "mb_pinwheel": (226, 214, 120), "mb_glass_base": (236, 220, 110),
    "mb_star": (240, 232, 150), "mb_sign": (236, 226, 140), "mb_name": (236, 230, 220), "LIGHT_mb_column": (255, 255, 255), "mb_flag": (250, 240, 200),
    "mb_plaza": (226, 210, 120),
    # the towers by day and in the afternoon at their facades' own tones under the sun (LIGHT_: by night each draws its
    # night drawing at full strength, the lit windows); the landmarks' gold tops a little brighter
    **{k: (214, 204, 255) for k in SKYLINE_STYLES}, "LIGHT_mb_tw_gold": (236, 224, 255), "mb_tw_roof": (200, 186, 70),
}
#: the textures with a night drawing of their own (``<key>_n.png``): the towers' lit windows
NIGHT_ART = frozenset(SKYLINE_STYLES) | {"mb_sign"}
#: the sun over Atlanta (DESIGN): by day high in the south (bearing 180: game angle about -100 degrees, -x a little -z,
#: high), in the afternoon low in the west (bearing 250: -z, a little -x)
SUN = {"d": (-0.40, 0.86, -0.07), "a": (-0.22, 0.48, -0.85), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
#: rain and snow grey only what is outside: under the closed roof every weather looks dry
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"mb_roof_top", "mb_panel", "mb_panel_top", "mb_pinwheel", "mb_glass_out", "mb_glass_window", "mb_wedge", "mb_glass_base", "mb_star",
           "mb_sign", "mb_plaza", *SKYLINE_STYLES, "LIGHT_mb_tw_gold", "mb_tw_roof"}
#: inside the roof the light is the stadium's own: one level for every surface, whatever the sun outside (AT&T's rule)
INSIDE_LIGHT = 0.96


#: the live feed's vertex colour, the same in every light. The game copies its own previous frame (640 x 448) into the
#: jumbo_tron texture, and the screen draws that copy modulated by twice its vertex colour: in st2 lab 2 (2026-09-27,
#: PROVED IN GAME) the copy of the stands inside the AT&T board drew 2.0 to 2.3 times the stands themselves under the
#: bowl's vertex colour (245), so a screen that saw itself brightened on every pass and went solid white once it
#: filled the flyover's view (fly-029 to fly-034). At 116 the loop gain is about 1 (0.9 to 1.1 on that measurement):
#: the screen draws the picture as bright as the frame, and a screen in view of itself shows a steady nest of copies
#: instead of flooding white (retail's own screens: 204, 229, 255 under much smaller boards).
FEED_VERTEX = 116
#: the sky backdrop draws at its texture's own colour (twice 128)
SKY_VERTEX = 128


def light(mat, P, N, tod, weather, outside=False, occlusion=None):
    if mat.startswith("env_"):
        out = env.light(mat, P, N, tod, weather, VENUE)
        if mat == "env_far" and weather != "s":         # downtown's west side: streets, lots and rail yards, trees only in between
            g = out[:, :3].astype(float).mean(axis=1)[:, None]
            out[:, :3] = np.clip(0.35 * out[:, :3] + 0.65 * g * np.array([1.03, 1.0, 0.95]), 0, 255).astype(np.uint8)
        return out
    if mat == "jumbo_tron":
        out = np.zeros((len(P), 4), np.uint8)
        out[:, :3] = FEED_VERTEX
        out[:, 3] = 255
        return out
    if mat == "mb_sky":
        out = np.zeros((len(P), 4), np.uint8)
        out[:, :3] = SKY_VERTEX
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
    if mat == "mb_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    if outside and weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat == "mb_roof_under" and tod == "n":
        # the panels at night: the black sky through them, the steel web lit from below (DESIGN)
        out[:, 0] = 96; out[:, 1] = 98; out[:, 2] = 108
    if mat in ("mb_glass_out", "mb_glass_window", "mb_glass_base") and tod == "n":
        # the glass at night: lit from within, warm at the concourses (the 2019 night view on Commons)
        k = np.clip((P[:, 1] - GRADE) / 50.0, 0, 1)
        out[:, 0] = np.clip(220 - 120 * k, 0, 255); out[:, 1] = np.clip(206 - 110 * k, 0, 255)
        out[:, 2] = np.clip(190 - 90 * k, 0, 255)
    if mat == "mb_glass_window" and tod == "n":
        # this pane's picture is a day sky: by night it is darkened to the other panes' mean colour
        out[:, :3] = np.clip(out[:, :3] * np.array([0.74, 0.64, 0.60]) * 0.8, 0, 255)
    if mat in ("mb_panel", "mb_panel_top", "mb_wedge", "mb_star", "mb_sign") and tod == "n":
        # the petals at night: grey in the plaza lights and the city's glow
        out[:, 0] = 92; out[:, 1] = 94; out[:, 2] = 104
    if mat in ("mb_star", "mb_sign") and tod == "n":
        out[:, :3] = (250, 250, 252)                                 # the star and the name are lit (the 2019 night view on Commons)
    if mat == "LIGHT_mb_window" and tod == "n":
        out[:, 0] = 46; out[:, 1] = 50; out[:, 2] = 64               # the window by night: the city's lights beyond
    return out


def _rgba(path):
    return official.rgba(path)


def sky_kind(tod, weather):
    """The sky backdrop's texture for one bundle: the hour's, or overcast in the rain and snow bundles by day."""
    return "o" if weather in "rs" and tod != "n" else tod


def _textures(venue, tod, weather):
    art = ART_DIR
    # MATERIALS order (deterministic across processes); the environment kit draws its own
    keys = [k for k in dict.fromkeys(k for k, _c in MATERIALS.values()) if not k.startswith("env_")]
    def name(key):
        if key == "mb_sky":
            return f"mb_sky_{sky_kind(tod, weather)}.png"
        return f"{key}_n.png" if tod == "n" and key in NIGHT_ART else f"{key}.png"
    out = {key: _rgba(art / name(key)) for key in keys}
    out.update(env.textures(venue, tod, weather))
    return out


#: the game's digits on the Halo's two graphics panels that face the sidelines (slot spacing, half width, half height,
#: metres) and their height on the panel (a fraction of the Halo's height: the digits' window in the panel's upper half)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 1.0, 0.46, 0.84, 0.63


def adjust_digits(shape, sc, model):
    """The score and clock digits onto the Halo's two graphics panels over the sidelines (the game's own digits: two
    strips, one per panel, in each panel's dark window, a little inside the ring); the play clocks onto the end walls."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    q = model.p["halo"]
    strips = []
    for fr in model.halo_frames:
        if fr["feed"] or abs(math.sin(fr["angle"])) > 0.5:
            continue
        centre = fr["centre"] + fr["face"] * 0.8 + np.array([0.0, q["h"] * (DIGIT_Y - 0.5), 0.0])
        strips.append(dict(centre=centre, right=fr["right"]))
    sb.require(len(strips) == 2, "the Halo has no two sideline graphics panels for the digits")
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
                centre = np.array([-side * 0.9 * zs, model.play_clock[1], zs * (model.play_clock[2] - 0.10)])
                sm._place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.75, 1.1)
            else:
                s_ = strips[n % 2]
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                centre = s_["centre"] + s_["right"] * ((slot - 5) * DIGIT_SLOT)
                sm._place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def flare_points(model):
    """The four flare markers: over the light ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT (300 m)
    up (u6's lab 5, PROVED IN GAME at SoFi: no flare discs in the flyover and short night shadows). Out of every
    Mercedes-Benz Stadium shot too (test: Cameras)."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], sm.FLARE_HEIGHT, best[2]))
    return out


#: the field-level sponsor cloths: job u4's reviewed 2026 league sheet (``nfl2k5_modern_venues_2026.LEAGUE_ART``: the
#: eight defunct 2004 cloths as 2026 league type; Riddell, Gatorade and NFL.com kept) over the retail texture, carried
#: to each bundle's weather from the dry bundle as u4 carries it. The 2026 venue art cedes s01 to this model, so without
#: this the kept banners would show the 2004 cloths (AT&T's lab 1 at night, 2026-09-25, PROVED IN GAME at s07).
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


def settle_sideline(sc, model):
    """The sideline objects before the measured wall (SoFi's step). The corners leave no room for the old dome's crowd barriers:
    a piece the step could only settle on the playing field is folded away under the turf instead."""
    shapes = [s for s in sc.shapes if s.name.startswith("sideline_")]
    before = [np.array(sb.shape_positions(s), float) for s in shapes]
    sm.settle_sideline(sc, model)
    for s, old in zip(shapes, before):
        new = np.array(sb.shape_positions(s), float)
        moved = {}
        for i, d in enumerate(np.round((new - old) / 100.0, 2)):
            if max(abs(d[0]), abs(d[2])) > 0.05:
                moved.setdefault((float(d[0]), float(d[2])), []).append(i)
        fold = [ids for ids in moved.values() if float(np.abs(new[ids][:, 0]).min()) < 2730.0 and float(np.abs(new[ids][:, 2]).min()) < 5600.0]
        for ids in fold:
            new[ids] = (3000.0 * (1 if new[ids][0, 0] > 0 else -1), -50.0, float(new[ids][:, 2].mean()))
        if fold:
            sb.set_positions(s, [tuple(v) for v in new])


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The Mercedes-Benz Stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "mb_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "mb_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    settle_sideline(sc, model)
    sm.club_sideline(sc, venue)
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
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its stadium scene replaced by the Mercedes-Benz Stadium model and its
    intro cameras rewritten when ``cameras`` gives the shots (s01 has no cityscape, as AT&T's s07). The stretch from the
    stadium chunk to the end of the cameras keeps its length, so the bundle keeps its size."""
    ml = sm._ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    sb.require("cityscape" not in scenes, f"{filename}: s01 carries no cityscape; this bundle does")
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

#: The field (FieldTurf CORE, job u8's surfaces table: data/nfl2k5_modern_surfaces/venues.json): the retail s01 field is
#: turf, one flat colour quad between the goal lines, as s07's. The model paints the turf's light and dark 5-yard bands
#: (u runs along the field once the quad's UVs are remapped, in place), the turf outside the field of play, and lays the
#: Falcons' 2026 end zones and midfield from the league project's art (u4's ATL folder), composited over clean turf. The
#: surface word stays turf. s01's field has no Stadium_logo texture (PROVED OFFLINE); the code clears one only if present.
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
    """Under the closed roof every weather looks dry, like the retail dome's own rain and snow fields. (Up to b80 the rain and
    snow files tinted the end zones only, so the black ATL letters were grey on dry grass.)"""
    return rgba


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


class TeamFieldArt(dict):
    """Native field pixels plus explicit, optional placement from a reviewed manifest."""
    midfield_scale = 1.0


def scale_midfield(out, rec, scale):
    """Scale only the four private midfield overlay positions about the field centre.

    The quad's original dimensions are pinned; UVs, draw commands, yard marks,
    shape bounds and every other vertex remain unchanged. Calling on a field with
    unrelated or already moved positions refuses, rather than multiplying again.
    """
    if scale == 1.0:
        return []
    sb.require(0.5 <= scale <= 2.0, "midfield scale is outside the reviewed range")
    g = sm._field_shape(rec, "D_graphic_overlays")
    ids = sm._submesh_vertices(rec, out, g, "center_logo")
    sb.require(len(ids) == 4, "midfield overlay must use exactly four vertices")
    for sub in rec["submeshes"]:
        if sub["shape_index"] == g["index"] and sub["material_name"] != "center_logo":
            words = bytes(out[sub["command_offset"]:sub["command_offset"] + 4*sub["primary_command_word_count"]])
            others={i for _mode,indices in sb.decode_words(words) for i in indices}
            sb.require(not others.intersection(ids), "midfield vertices are shared with another field draw")
    st0 = sm._stream(g, 0)
    sites=[];positions=[]
    for i in sorted(ids):
        at=st0["offset"]+st0["stride"]*i
        x,y,z=struct.unpack_from("<3f",out,at)
        sb.require(abs(abs(x)-423.2652893066406)<0.01 and abs(abs(z)-457.5841064453125)<0.01
                   and abs(y)<0.01, "the midfield quad differs from the supported s01 placement")
        positions.append((at,x,z))
        sites.extend([(at,at+4),(at+8,at+12)])
    for at,x,z in positions:
        struct.pack_into("<f",out,at,x*scale)
        struct.pack_into("<f",out,at+8,z*scale)
    return sites


def team_field_art(art_root):
    """{material: RGBA} of the Falcons' field art in a league art root (``<root>/<team dir>/venue`` for prefix s01), or
    {} when the root has none."""
    if not art_root:
        return {}
    from . import nfl2k5_modern_venues_2026 as mv
    art = mv.load_art(art_root)
    venue = art["venues"].get(VENUE)
    if venue is None:
        return {}
    result = TeamFieldArt({item["key"]: np.asarray(mv._art_at(item, *item["size"])) for item in venue["items"]
                          if item.get("scene") == "field" and item.get("key") in TEAM_FIELD})
    result.midfield_scale = venue.get("mercedes_midfield_scale", 1.0)
    return result


def paint_field(decoded, rec, system, weather, *, team=None, cap=256, half=False):
    """The Mercedes-Benz Stadium field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at
    half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "mb_grass.png")
    outside = _rgba(FIELD_ART / "mb_grass_outside.png")
    for mat, art in ((GRASS_MATERIAL, grass), (OUTSIDE_MATERIAL, outside)):
        row = rows[mat]
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, _weather_look(a, weather), maximum=cap)
    clean = np.array(np.median(grass.reshape(-1, 4), axis=0), np.float32)

    def over_grass(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    # a retail field's stadium marks by the sidelines at midfield (s07's TEXAS STADIUM; s01 has none): cleared where
    # present (transparent: the overlay draws nothing)
    if STADIUM_LOGO in rows:
        row = rows[STADIUM_LOGO]
        ml.write_p8(out, system, row, np.zeros((int(row["height"]), int(row["width"]), 4), np.uint8), maximum=cap)
    midfield_scale = getattr(team, "midfield_scale", 1.0)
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
    scale_midfield(out, rec, midfield_scale)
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

#: The components each retail s01 intro camera's channel carries (PROVED OFFLINE from the retail s01dd, s01nd, s01ad and
#: s01ns intro cameras): camera 1 all five; camera 2 all five and roll; cameras 3 and 4 no pitch (they play level);
#: camera 5 no x (it plays on x = 0). A component a channel lacks plays as 0 (u6).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw", "roll"},
                             {"x", "y", "z", "yaw"}, {"x", "y", "z", "yaw"}, {"y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the Mercedes-Benz Stadium flyover, one shot per retail camera, each wanting 0 wherever its camera
#: carries nothing.
#: 1: outside from the north-east (Centennial Olympic Park's side), sliding across the east and north-east faces, the
#:    sign on the north-east petal, downtown behind the camera;
#: 2: a crane rising in the west end zone toward the Halo and the closed pinwheel;
#: 3 (level): the Halo close, gliding along it at its height;
#: 4 (level): outside from the south-west at the petals' mid-height, gliding east along the metal and glass;
#: 5 (on the axis): field level in the west end zone, looking east down the field to the window, drifting forward.
#: b81 stream-stadium: camera 1 stands on Centennial Olympic Park's side (bearing about 55 degrees, the 2018 view from
#: Centennial Olympic Park Drive); it stood south of east, in the Gulch, where Centennial Yards' two 19-storey towers
#: (The Mitchell and its neighbour, OSM ways 1458151700 and 1458151701) filled half its frame (the 2026-12-02
#: stream, 0:23:23)
_OUTSIDE = dict(eye=(170.0, 45.0, 400.0), target=(0.0, 38.0, 110.0), fov=38.0, rates=dict(x=-6.0, z=3.0))
_CRANE = dict(eye=(6.0, 8.0, -58.0), target=(0.0, 62.0, 40.0), fov=46.0, rates=dict(y=2.4, pitch=0.6))
_HALO = dict(eye=(30.0, 62.0, -20.0), target=(-60.0, 62.0, 40.0), fov=44.0, rates=dict(x=-2.0, z=3.0, yaw=-2.5))
_PASS = dict(eye=(-300.0, 40.0, -260.0), target=(0.0, 40.0, -20.0), fov=40.0, rates=dict(x=8.0, z=5.0, yaw=0.6))
_FIELD_WEST = dict(eye=(0.0, 2.8, -55.0), target=(0.0, 30.0, 160.0), fov=44.0, rates=dict(z=3.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
MB_MOVES = [
    dict(at=4, y=5, z=-5, yaw=-2.74),
    dict(at=4, x=5, yaw=4),
    dict(at=4, x=2.5, y=-2.5, z=2.5, yaw=4.05),
    dict(at=4, x=5, z=4.48, yaw=2.8),
    dict(at=4, yaw=-5.25),
]
MB_SHOTS = mm.with_moves([_OUTSIDE, _CRANE, _HALO, _PASS, _FIELD_WEST], MB_MOVES)


def mb_shots():
    out = []
    for s, present in zip(MB_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=mb_shots(), dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s01 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s01 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the Mercedes-Benz Stadium stretch: from the stadium chunk to the end of the intro cameras."""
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
                                         progress=progress, label="Mercedes-Benz Stadium"):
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
    """(field span of the same size, receipt) for one retail bundle: the Mercedes-Benz Stadium field, graded by Modern colour when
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
    raise sb.ScneBuildError(f"{name}: the Mercedes-Benz Stadium field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_mercedes_benz_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_mercedes_benz_receipt/v1"
BUILD_CAPTION = "Mercedes-Benz Stadium for the Falcons (experimental)"
HELP_TEXT = (
    "The Atlanta Falcons' Mercedes-Benz Stadium (opened 2017), built as a new model for Falcons home games in every time of "
    "day: the red bowl with its 200 level, suites and tall 300 level, the Halo board round the roof's opening with the "
    "live feed and the score, the eight-panel pinwheel roof closed over the field, the window to the city at the east end "
    "with downtown beyond it, the metal and glass petals of the facade with the Mercedes-Benz star and the venue's sign "
    "where the building shows them, the site with downtown's towers on their real outlines (the Bank of America Plaza's "
    "gold top, the Westin, Truist Plaza), and a new pregame flyover with exterior passes. The field is turf in 5-yard "
    "bands with the 2026 venue art's Falcons end zones and midfield when that option is on. The row reads Mercedes-Benz "
    "Stadium, Atlanta, GA; the roof stays closed (no rain or snow falls, as retail). The 2026 venue art leaves the "
    "Falcons' packages to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Mercedes-Benz Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Mercedes-Benz Stadium pins schema")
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
    """retail / applied / foreign for the Mercedes-Benz Stadium stretch of one of the nine bundles."""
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
    return Path(str(source) + ".mercedes-benz.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Mercedes-Benz Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s01 row."""
    from . import nfl2k5_mercedes_benz_venue as hv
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
    sb.require(state == ("applied" if enabled else "retail"), f"Mercedes-Benz Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_mercedes_benz")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Mercedes-Benz Stadium)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Falcons stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=mb_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_mercedes_benz")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s01 to it): the Mercedes-Benz Stadium field, stadium
    and cameras of the nine bundles, and the s01 row. The retail bundles come from ``retail_source``; the image's own
    bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the field is
    composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour still
    recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Falcons end zones and midfield go onto the new
    field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_mercedes_benz_venue as hv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Mercedes-Benz Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Mercedes-Benz Stadium needs retail Falcons packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Mercedes-Benz Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Mercedes-Benz Stadium bundle changed size")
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
        new_colour["mercedes_benz"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Mercedes-Benz Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Mercedes-Benz Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Mercedes-Benz Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_mercedes_benz_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Mercedes-Benz Stadium stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st2-mercedes-benz.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST2_MERCEDES_BENZ_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
