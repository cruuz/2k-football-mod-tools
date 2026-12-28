"""Allegiant Stadium model (experimental): the Las Vegas Raiders' Allegiant Stadium (Paradise, NV, opened 2020; MANICA and
HNTB) built from scratch as the stadium scene of venue record s20 (retail Network Associates Coliseum, Oakland), all
nine bundles (day, afternoon, night; dry, rain, snow).

Job st2 (2026-09-25), on u5's builder, u6's SoFi methods and st's Highmark, AT&T and Levi's models. References (the
Wikipedia article, OpenStreetMap, the Commons photos 2019 to 2024, the 2024 board facts from Sports Video Group) are cited
in the st2 report. The scene:

* the charcoal bowl in four stacks: both sidelines the 100 level, the club tier, the suites and the upper deck; the
  south end the same, shorter, under the main board; the north end the 100 level and a short club tier in front of the
  lanai; crowd billboards in the retail convention, cut at every aisle (u6's method); the ribbons on the fascias;
* the fixed ETFE roof over the whole building (bright panels on a white steel grid from below, a silver skin from
  above), the floodlights hung under it;
* the lanai at the north end: the tall glass wall facing the Strip (the Strip's towers stand beyond it), its black
  frame and the plain-type name over it, and the Al Davis memorial torch in front of it;
* the boards on the ``jumbo_tron`` material the game draws its live feed into (a crop of the feed at the picture's own
  aspect, never stretched): the south end's primary board between its stat panels (the game's digits on them) with the
  name over it, and the two north boards either side of the lanai;
* the black glass drum on the OpenStreetMap outline with its white light lines, the LED mesh on the east face toward
  I-15 and the plain-type name on the north and south faces;
* outside: the plazas, lots and roads (I-15, Russell Road), the neighbours, the Strip's towers from OpenStreetMap (the
  Luxor's pyramid, the Mandalay Bay) and the ranges round the valley on the horizon;
* kept from retail because the engine reads them: the sideline props (one flat piece of the away bench area nudged in
  from x 51.0, see ``nudge_props``), pylons, yard markers, the field-level banners (projected onto the new wall), the
  digit shapes (moved onto the south board's stat panels), the markers and the materials the executable looks up by
  name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x plan east-south-east; y up from the field; z along, +z the south end zone
toward azimuth 205 degrees: Levi's frame, so the Raiders' bench and the press box are on -x, where every retail stadium
keeps the home sideline props and s20 its press box) and centimetres in the game. The row's indoor word becomes 1 (the
roof is fixed), so the helmet shells take the stadium's reflection cube at full weight, as in every dome: the nine
bundles carry SoFi's interior cube in place of the retail Oakland sky (see ``REFLECTION``; b81, the pink helmets).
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

OWNER = "nfl2k5_allegiant_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_allegiant_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s20"
VENUES = (VENUE,)
#: the plazas and the concourse gates sit above the field, which lies below the surrounding grade (DESIGN from the
#: exterior photos: the black drum rises about 60 m over the field, the roof about 76 m)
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

#: pass 2: the heights are measured on two solved photo poses (PROVED OFFLINE): the 2021 north-end photo (a00) puts the
#: lower bowl's ribbon at 17.2 m at the south end, the upper deck's front at 25.5 m under the board and its top rows at
#: 56 to 60 m in the corners; the 2022 Las Vegas Bowl photo (a02, 2.4 px rms) puts the north ribbon at 16.2 m and the
#: north club tier's top at 25.6 m, where the lanai's glass starts. The row counts and rises are DESIGN to reach them.
#: The south end's upper section is shallow: the 2022 photographer (a02) stood at 35.8 m, 111 m south of midfield with
#: a clear view north, and the 2021 south-west corner photographer (a01, the painted-line fit) sat at 37.9 m, 100 m
#: south; both sit just over a section rising 0.24 m a row from its front at 25.5 m (PROVED OFFLINE positions; the
#: rise is DESIGN to fit them).
#: DESIGN, pass 1. The wall line clears the retail s20 sideline props (they reach x -40.6 and z -68.7 on the home side;
#: on the away side one flat piece reaches x 51.0 and is nudged in to 46.4, see ``nudge_props``); the stacks follow the
#: 2021 to 2024 photos (Commons: the Vegas Kickoff Classic interiors, the 2022 Las Vegas Bowl, the torch): both
#: sidelines the 100 level, the club tier with the suites over it and the upper deck; the south end the same, shorter,
#: under the main board; the north end the 100 level and a short club tier in front of the lanai's glass (no upper deck
#: there: the corners' upper deck stops at the lanai's sides).
PARAMS = dict(
    loop=dict(xe=47.5, xw=41.8, zs=62.0, zn=69.5, R=20.0, step=7.0, corner_steps=9),
    wall=dict(height=1.25),
    sides=dict(
        W=dict(low_d0=3.0, low_y0=1.5, low_rows=28, low_tread=0.84, low_rise0=0.34, low_rise1=0.74,
               t2_over=3.0, t2_rows=10, t2_rise=0.60, band_h=7.0,
               up_d=37.0, up_y=33.5, up_rows=31, up_tread=0.84, up_rise=0.70, back_wall=2.4),
        E=dict(low_d0=2.5, low_y0=1.4, low_rows=28, low_tread=0.84, low_rise0=0.34, low_rise1=0.74,
               t2_over=3.0, t2_rows=10, t2_rise=0.60, band_h=5.0,
               up_d=35.0, up_y=31.5, up_rows=33, up_tread=0.84, up_rise=0.70, back_wall=2.4),
        N=dict(low_d0=3.0, low_y0=1.5, low_rows=24, low_tread=0.84, low_rise0=0.40, low_rise1=0.80,
               t2_over=3.0, t2_rows=9, t2_rise=0.72, band_h=0.0,
               up_d=33.0, up_y=28.0, up_rows=0, up_tread=0.84, up_rise=0.70, back_wall=2.4),
        S=dict(low_d0=3.0, low_y0=1.5, low_rows=26, low_tread=0.84, low_rise0=0.38, low_rise1=0.78,
               t2_over=3.0, t2_rows=7, t2_rise=0.60, band_h=2.5,
               up_d=32.0, up_y=25.0, up_rows=34, up_tread=0.84, up_rise=0.24, back_wall=0.9),
    ),
    tier=dict(tread=0.84, fascia_h=1.25, gap=0.45),
    rim=dict(back_wall=2.4, walk=4.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    sections=dict(straight_m=14.0, corner=3),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the fixed roof (Wikipedia: a translucent ETFE roof; OSM: 69 m tall, the dome 7 m of it): the dark steel ring round
    #: the outline, its underside 60 m at the outline rising to 66 m at 0.82 of the way out (the a00 and a02 poses: the
    #: ETFE starts at 65 to 69 m over both ends, the ring's dark underside is right over the lanai's header), then the ETFE
    #: dome to its crown; the top of the ring (the drum's top) and of the dome sit ``depth`` over them
    roof=dict(eave=60.0, ring_top=66.0, ring_rho=0.82, crown=72.0, power=0.55, rings=6, points=72, depth=3.0),
    #: the black glass drum (the exterior photos): its height over the plaza and the white light lines round it
    facade=dict(base=8.0, lines=(16.0, 29.0, 42.0, 52.0)),
    #: ALG pass 3 (DESIGN, the I-15 and exterior photos: the drum rounds over into the roof): the black glass leaves the
    #: outline this far under the drum's top and meets the roof's skin this fraction of the way in
    shoulder=dict(drop=12.0, inset=0.06),
    roof_name=dict(w=138.0, outer=0.075, inner=0.300, v=(0.15, 0.95)),   # on the rim, east and west (2024 and 2026 aerials)
    greeting=dict(angle=133.0, w=34.0, y=6.2, h=2.1),                               # over the south-west doors
    #: the lanai at the north end: the tall glass wall over the club tier facing the Strip, and the Al Davis torch (85 ft,
    #: Wikipedia) in front of it
    #: pass 2: the glass is the drum's north face (the North Entry photo: the curved glass in the black drum), along the
    #: outline's north curve; the 2022 Las Vegas Bowl photo, scaled by the end zone at that end, gives about 100 m by
    #: 24 m; the black header with the name over it
    #: a02's pose: the glass's top 46.1 m (45.8 to 47.1 across the curve), the header's top 54.7 m (it meets the ring's
    #: dark underside), the name's lowercase type from 48.4 m to 53 m and about 33 m wide (PROVED OFFLINE)
    lanai=dict(half_w=46.0, glass_w=100.0, glass_top=46.1, name_bottom=46.2, name_w=36.0, name_h=9.0),
    #: the torch's top 39.6 m on the field axis, 123 m north of midfield (a02's pose, where the ray through its top
    #: crosses x = 0; PROVED OFFLINE for the height, the depth rests on the torch standing on the axis)
    torch=dict(top=39.6, z=-123.0, radius=3.2, flame=3.5, sides=10),
    #: the boards (Sports Video Group, 2024-01-24: the south end's 12,250 sq ft primary board, the north end's two 5,978
    #: sq ft boards): the south board lies on the rays of the 2021 north-end photo's solved pose (a00; the painted-line
    #: fit agrees with the point fit within 1 m); at 12,250 sq ft it would stand at z 105, in front of the 2022 photo's
    #: camera (a02, z 111 in the south stand, with a clear view north), so it stands 116 m south on the same rays: 79.1 x
    #: 16 m, bottom 34 m, the name over it to 54.8 m (INFERRED depth; its outline in the a00 photo PROVED OFFLINE); the
    #: north pair triangulated on the 2022 photo's pose as mirror images: 38 x 14.6 m (555 m2, the
    #: published 5,978 sq ft), bottoms 37.0 m, centres x +-63.5 and z -97.6 over the corner seats, each turned 42
    #: degrees in toward the field (PROVED OFFLINE)
    boards=dict(south_w=79.1, south_h=16.0, south_z=116.0, south_bottom=34.0, north_w=38.0, north_h=14.6, feed=0.62,
                depth=3.0, sign_w=40.0, sign_h=4.2, south_wing=10.0, north_x=63.5, north_z=-97.6, north_bottom=37.0, north_yaw=42.0),
    #: the LED mesh on the east face toward I-15 (27,600 sq ft, 345 x 80 ft: Sports Video Group, Wikipedia)
    mesh=dict(w=105.0, h=24.0, y=16.0),
    #: ALG pass 3 (DESIGN, the 2022 torch photo and the 2024 I-15 photo): the two small feed boards on the lanai deck
    #: either side of the torch, the two panels at the header's ends, the light lines' swoop round the drum (metres up
    #: and down, turns per lap), the LED wall's lens (its top and bottom at the ends, fractions of its height) and the
    #: speaker clusters hung under the trusses
    deck_boards=dict(x=39.0, w=12.0, h=6.6, lift=0.4, inset=4.0), header_panels=dict(x=43.0, w=6.4, h=6.4, lift=1.4),
    swoop=dict(amp=(5.0, 8.0, 6.0, 3.0), turns=(1, 1, 2, 1), phase=(0.15, 0.55, 0.3, 0.8)),
    mesh_lens=dict(top=0.6, bottom=0.04), name_east=dict(w=40.0, h=6.6, gap=2.0),
    speakers=dict(at=((-42.0, -54.0), (42.0, -54.0), (-42.0, -18.0), (42.0, -18.0), (-42.0, 18.0), (42.0, 18.0),
                      (-42.0, 54.0), (42.0, 54.0)), w=2.6, h=7.0, gap=0.6),
    lights=dict(every=2, w=4.4, h=2.2, drop=2.0),
    hills=dict(radius=3600.0, points=48),
    #: ALG pass 1 (DESIGN after the 2022 photo looking north): the white trusses under the ETFE, 3.2 m deep, along the
    #: field every 12 m across it and across it every 36 m, sampled every 10 m, stopping short of the dark ring
    truss=dict(depth=3.2, bay_m=12.8, along_x=(-66.0, -54.0, -42.0, -30.0, -18.0, -6.0, 6.0, 18.0, 30.0, 42.0, 54.0, 66.0),
               across_z=(-90.0, -54.0, -18.0, 18.0, 54.0, 90.0), reach=200.0, step=10.0, inset=0.02),
)
#: ALG pass 1: one repeat of the ETFE's plan texture (the steel grid) in metres
ROOF_GRID_M = 24.0
#: ALG pass 3: the share of the lanai's glass height the skyline's towers fill (lit at night; the sky above dims)
SKYLINE_LIT = 0.6
#: ALG pass 2: the torch's profile, (height fraction, radius over PARAMS torch radius) from the plinth up (DESIGN, the
#: 2022 torch photo)
TORCH_PROFILE = ((0.0, 0.62), (0.1, 0.42), (0.42, 0.32), (0.6, 0.55), (0.78, 0.86), (0.9, 0.92), (0.97, 0.7), (1.0, 0.3))


def _side_blend(lp, key, p):
    return sum(lp.w[s] * p["sides"][s][key] for s in "WENS")


# ------------------------------------------------------------------------------------------------ the model

class Allegiant(sm.SoFi):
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

    def lanai_zone(self, lp):
        """True on the north end straight in front of the lanai's glass."""
        return lp.w["N"] > 0.6 and abs(lp.x) < self.p["lanai"]["half_w"]

    def board_specs(self):
        """The three boards' footprints: centre (x, z), the unit vector along each board's width (x, z), its width, bottom
        and depth, and the unit vector its picture faces."""
        q = self.p["boards"]
        a = math.radians(q["north_yaw"])
        # the south board's housing runs on past its picture into the grey wings either side (the a00 photo), so the seats
        # stay low under the wings too
        out = [dict(c=(0.0, q["south_z"]), along=(1.0, 0.0), face=(0.0, -1.0), w=q["south_w"], bottom=q["south_bottom"],
                    depth=q["depth"], margin=q["south_wing"])]
        for s_ in (-1, 1):
            face = (-s_ * math.sin(a), math.cos(a))
            out.append(dict(c=(s_ * q["north_x"], q["north_z"]), along=(face[1], -face[0]), face=face, w=q["north_w"],
                            bottom=q["north_bottom"], depth=q["depth"], margin=1.0))
        return out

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

    def lanai_glass(self, lp):
        """True where the lanai's glass stands behind the club tier (the wall up to the roof stops there)."""
        return lp.w["N"] > 0.6 and abs(lp.x) < self.p["lanai"]["glass_w"] / 2 - 1.0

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
        hits = self.board_hits(lp) if lp is not None else []
        if lp is not None:
            room = self.facade_depth(lp) - 1.0 - p["rim"]["walk"] * 0.5 - 0.7 - (du + 0.4)
            rowsu = max(0, min(rowsu, int(room / g("up_tread"))))
            if self.lanai_zone(lp):
                rowsu = 0
            # under a board the seats stop a metre below it (the photos: the corner seats run up to the north boards'
            # bottoms, the south upper deck's front rows sit under the primary board)
            for _t, b in hits:
                rowsu = min(rowsu, max(0, int((b["bottom"] - 1.0 - (yu + fh + gap)) / g("up_rise"))))
        if rowsu < 2:
            # no upper deck (the lanai end): the club tier's back wall and a walk behind it, where the glass stands
            y = t2[-1][1]
            dback = t2[-1][0] + 0.3
            walk_end = dback + p["rim"]["walk"]
            if lp is not None:
                for t, b in hits:
                    walk_end = max(walk_end, t + b["depth"] + 0.5)
                walk_end = min(walk_end, self.facade_depth(lp) - 1.0)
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
            # the wall from the top walk up to the roof stands behind any board over these seats
            for t, b in hits:
                walk_end = max(walk_end, t + b["depth"] + 0.5)
            walk_end = min(walk_end, self.facade_depth(lp) - 1.0)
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
    CUTAWAY = (49.0, 7.5, 0.00)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        self.light_points = []
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"ag_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "ag"
        self._roof()
        self._trusses()
        self._speakers()
        self._lights()
        self._lanai(loop, secs)
        self._torch(loop, secs)
        self._boards(loop, secs)
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    def mesh(self, name):
        if name.startswith("ag_bowl_"):
            name = getattr(self, "prefix", "ag_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    # -- the seats: charcoal and black on every level, lighter grey scattered toward the back ------------------------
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
        for mat, i0, i1 in (("ag_seat_front", 0, a), ("ag_seat_mid", a, b), ("ag_seat_back", b, len(ks) - 1)):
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
            self._rows_surface(m, "ag_seat", lps, prof, 2)
            self._crowd(m, lps, prof)

    # -- the bowl -----------------------------------------------------------------------------------------------
    def _bowl(self, loop, secs):
        p = self.p
        m = self.mesh("ag_bowl_a")
        wall = p["wall"]["height"]
        m.grid("ag_wall", [[(lp.x, 0.0, lp.z) for lp in loop], [(lp.x, wall, lp.z) for lp in loop]],
               [[(lp.s / (8 * wall), 1.0) for lp in loop], [(lp.s / (8 * wall), 0.0) for lp in loop]], facing=toward_field)
        first = [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]
        wall_top = [(lp.x, wall, lp.z) for lp in loop]
        m.grid("ag_concrete", [wall_top, first], [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.15) for lp in loop]],
               facing=up_toward_field)
        lower = [sec["lower"] for sec in secs]
        self._rows_surface(m, "ag_seat", loop, lower, 2)
        self._crowd(m, loop, lower, ceiling=self.soffit_ceiling(secs))
        self._portals(m, loop, secs, "lower", p["portals"]["lower_row"])
        self._band(m, "LIGHT_ag_concourse", loop, secs, "lower_back", 0.0, 1.0, u_per_m=1 / 8.0)
        m2 = self.mesh("ag_bowl_b")
        self._ledge(m2, "ag_concrete", loop, secs, "soffit2", down)
        self._band(m2, "LIGHT_ag_ribbon", loop, secs, "ribbon", 0.0, 0.5, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m2, loop, secs, "t2")
        self._band(m2, "LIGHT_ag_glass", loop, secs, "band", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m2, "ag_concrete", loop, secs, "band_floor", up)
        m4 = self.mesh("ag_bowl_d")
        self._band(m4, "LIGHT_ag_concourse", loop, secs, "back3", 0.0, 1.0, u_per_m=1 / 8.0)
        for run in self._runs(secs, "up_soffit_slope"):
            lps = [loop[i] for i in run]
            ss = [secs[i]["up_soffit_slope"] for i in run]
            m4.grid("ag_concrete", [[self.at(lp, *a) for lp, (a, b) in zip(lps, ss)],
                                    [self.at(lp, *b) for lp, (a, b) in zip(lps, ss)]],
                    [[(lp.s / 8.0, 0.0) for lp in lps], [(lp.s / 8.0, 0.4) for lp in lps]], facing=down)
        self._band(m4, "LIGHT_ag_ribbon", loop, secs, "up_fascia", 0.5, 1.0, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m4, loop, secs, "upper")
        for run in self._runs(secs, "upper", lambda sec: len(sec["upper"]) > p["portals"]["upper_row"] + 1):
            self._portals(m4, [loop[i] for i in run], [secs[i] for i in run], "upper", p["portals"]["upper_row"])
        # the rim: the top concourse's back wall and its walk, and behind them the concourse levels up to the roof
        # (the building is enclosed: from inside, a dark concourse band closes the gap under the roof)
        for run in self._runs(secs, "rim"):
            lps = [loop[i] for i in run]
            rims = [secs[i]["rim"] for i in run]
            m4.grid("LIGHT_ag_concourse", [[self.at(lp, r[0], r[1]) for lp, r in zip(lps, rims)],
                                           [self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 1.0) for lp in lps], [(lp.s / 8, 0.0) for lp in lps]], facing=toward_field)
            m4.grid("ag_concrete", [[self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)],
                                    [self.at(lp, r[3], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 0) for lp in lps], [(lp.s / 8, 0.4) for lp in lps]], facing=up)
            # the wall from the walk up to the roof, everywhere but where the lanai's glass stands
            sub = []
            for lp, r in list(zip(lps, rims)) + [(None, None)]:
                if lp is not None and not self.lanai_glass(lp):
                    sub.append((lp, r))
                    continue
                if len(sub) >= 2:
                    tops = [self.roof_height(*self.at(q_, r_[3], 0.0)[::2]) - 0.3 for q_, r_ in sub]
                    m4.grid("ag_dark", [[self.at(q_, r_[3], r_[2]) for q_, r_ in sub],
                                        [self.at(q_, r_[3], t) for (q_, r_), t in zip(sub, tops)]],
                            [[(q_.s / 8, 1.0) for q_, _r in sub], [(q_.s / 8, 0.0) for q_, _r in sub]], facing=toward_field)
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
            m.quad("ag_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, n=n: -n)

    # -- the roof -------------------------------------------------------------------------------------------------
    def facade_ring(self, n):
        """(points (x, z), normalised arc position) of the OSM facade outline resampled to n points, counter-clockwise."""
        P = sm._ccw(np.array(footprint()["facade"], float))
        return sm._ring_polyline(P, n)

    def _roof_rho(self, x, z):
        ring = self.__dict__.get("_eave_polar")
        if ring is None:
            pts, _pos = self.facade_ring(360)
            P = np.array(pts)
            ang = math.np_arctan2(P[:, 1], P[:, 0])
            order = np.argsort(ang)
            ring = (ang[order], math.np_hypot(P[:, 0], P[:, 1])[order])
            self._eave_polar = ring
        a, r = ring
        th = math.atan2(z, x)
        R = float(np.interp(th, a, r, period=2 * math.pi))
        return math.hypot(x, z) / R

    def roof_height(self, x, z):
        """The roof's underside over (x, z): the dark ring from the eave at the outline up to ``ring_top`` at ``ring_rho``,
        then the ETFE as a shallow dome to the crown."""
        q = self.p["roof"]
        rho = min(1.0, self._roof_rho(x, z))
        rr = q["ring_rho"]
        if rho >= rr:
            return q["eave"] + (q["ring_top"] - q["eave"]) * (1.0 - rho) / (1.0 - rr)
        dome = math.pow(max(0.0, 1.0 - math.pow(rho / rr, 2)), q["power"])
        return q["ring_top"] + (q["crown"] - q["ring_top"]) * dome

    def roof_top(self, x, z):
        """The roof's top over (x, z): flat over the ring (the drum's top), then ``depth`` over the ETFE."""
        q = self.p["roof"]
        if min(1.0, self._roof_rho(x, z)) >= q["ring_rho"]:
            return q["ring_top"] + q["depth"]
        return self.roof_height(x, z) + q["depth"]

    def _roof(self):
        """The fixed roof: from below, the ETFE's bright panels on the white steel grid (the 2021 and 2022 interiors); from
        above, the silver-white skin; its eave on the outline at the drum's top."""
        q = self.p["roof"]
        N, K = q["points"], q["rings"]
        ring, _pos = self.facade_ring(N)
        E = list(ring) + [ring[0]]
        rr = q["ring_rho"]
        # rows by the fraction of the way in: two bands across the ring, then K over the ETFE
        fs = [0.0, (1.0 - rr) / 2, 1.0 - rr] + [(1.0 - rr) + rr * k / K for k in range(1, K + 1)]
        rows_u, rows_t, uvs = [], [], []
        for f in fs:
            ring_u, ring_t, uv = [], [], []
            for x, z in E:
                px, pz = x * (1 - f), z * (1 - f * 0.985)
                if f >= 1.0 - 1e-9:
                    # One apex for the fan. Retaining the eccentricity at
                    # radius zero folded the last triangles over each other.
                    px, pz = 0., 0.
                y = self.roof_height(px, pz)
                ring_u.append((px, y, pz))
                ring_t.append((px, self.roof_top(px, pz), pz))
                uv.append((math.atan2(z, x) * 7.0, f * 3.0))
            rows_u.append(ring_u); rows_t.append(ring_t); uvs.append(uv)
        # the skin starts where the drum's rounded shoulder meets it (ALG pass 3), not on the outline
        fi = self.p["shoulder"]["inset"]
        rows_t[0] = [(x * (1 - fi), self.roof_top(x * (1 - fi), z * (1 - fi * 0.985)), z * (1 - fi * 0.985)) for x, z in E]
        self.roof_rows = rows_u
        self.ring_row = 2
        und = self.meshes.setdefault("ag_roof_under", Mesh("ag_roof_under"))
        # the ring is the dark steel structure with its rigs over the stands (the 2021 and 2022 photos: a black ring
        # round the bright ETFE, right over the lanai's header and the south board's name)
        und.grid("ag_roof_rim", rows_u[:3], uvs[:3], facing=down)
        # the ETFE takes its texture on the plan (ALG pass 1): the steel grid runs along the field and across it, as the
        # 2022 photo looking north shows, where the angle-and-ring mapping drew concentric rings
        plan = [[(px / ROOF_GRID_M, pz / ROOF_GRID_M) for px, _y, pz in row] for row in rows_u[2:]]
        und.grid("ag_roof_under", rows_u[2:], plan, facing=down)
        top = self.meshes.setdefault("ag_roof_top", Mesh("ag_roof_top"))
        ks = [0, 2, 3, 6, len(fs) - 1]
        self.rim_f, self.rim_y = fs[3], (rows_t[2][0][1], rows_t[3][0][1])
        self._roof_edge = rows_t[0][::2]
        # from above (the October 2026 aerial): a wide grey rim, and the ETFE inside it, blue grey under the sky
        for mat, band in (("ag_roof_edge", ks[:3]), ("ag_roof_top", ks[2:])):
            js = list(range(0, len(E), 2)) + ([] if (len(E) - 1) % 2 == 0 else [len(E) - 1])
            grid = [[rows_t[i][j] for j in js] for i in band]
            # the cushions run across the field in even rows, eight to the picture; the rim's sheets run round it
            top.grid(mat, grid, [[(p_[0] / 48.0, p_[2] / 26.0) for p_ in r] for r in grid] if mat == "ag_roof_top" else
                     [[uvs[i][j] for j in js] for i in band], facing=up)

    def _trusses(self):
        """ALG pass 1: the white roof trusses hanging under the ETFE (the 2022 Las Vegas Bowl photo: deep white trusses run
        along the field toward the lanai, a few heavy ones across it). Each is a lattice web on the alpha ``ag_truss``,
        one-sided, facing the field's centre line (every game camera sees it from that side)."""
        q = self.p["truss"]
        m = self.meshes.setdefault("ag_trusses", Mesh("ag_trusses"))
        rr = self.p["roof"]["ring_rho"] - q["inset"]

        def web(points, along, face):
            top = [(x, self.roof_height(x, z) - 0.15, z) for x, z in points]
            bot = [(x, y - q["depth"], z) for x, y, z in top]
            u = [s / q["bay_m"] for s in along]
            m.grid("ag_truss", [bot, top], [[(uu, 1.0) for uu in u], [(uu, 0.0) for uu in u]],
                   facing=lambda p_, f=face: np.array(f, float))

        span = np.arange(-q["reach"], q["reach"] + 0.01, q["step"])
        for x in q["along_x"]:
            zs = [float(z) for z in span if self._roof_rho(x, z) < rr]
            if len(zs) >= 2:
                web([(x, z) for z in zs], zs, (-math.copysign(1.0, x), 0.0, 0.0))
        for z in q["across_z"]:
            xs = [float(x) for x in span if self._roof_rho(x, z) < rr]
            if len(xs) >= 2:
                web([(x, z) for x in xs], xs, (0.0, 0.0, -math.copysign(1.0, z)))

    def _speakers(self):
        """ALG pass 3 (the 2022 photos): the grey speaker clusters hung from the trusses over the field's edges, a gap
        under the trusses' bottom chord."""
        q = self.p["speakers"]
        m = self.meshes.setdefault("ag_speakers", Mesh("ag_speakers"))
        bottom = self.p["truss"]["depth"] + 0.15 + q["gap"]
        for x, z in q["at"]:
            top = self.roof_height(x, z) - bottom
            m.box("ag_concrete", np.array([x, top - q["h"] / 2, z]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
                  (q["w"] / 2, q["h"] / 2, q["w"] / 2), uvscale=0.25, bottom=True)

    def _lights(self):
        """Floodlights hung under the roof in a ring over the stands' front (the 2021 interiors: rows of lamps under the
        roof's inner rim); each lamp's centre joins ``light_points``."""
        q = self.p["lights"]
        m = self.meshes.setdefault("ag_lights", Mesh("ag_lights"))
        ring = self.roof_rows[self.ring_row]
        for k in range(0, len(ring) - 1, q["every"]):
            x, y, z = ring[k]
            n = np.array([x, 0.0, z]); n /= max(1e-9, math.np_norm(n))
            ctr = np.array([x, y - q["drop"], z])
            along = np.array([-n[2], 0.0, n[0]])
            normal = -n * math.cos(math.radians(55)) + np.array([0.0, -1.0, 0.0]) * math.sin(math.radians(55))
            upv = np.cross(along, normal); upv = upv / math.np_norm(upv) * (1.0 if upv[1] > 0 else -1.0)
            hw, hh = along * (q["w"] / 2), upv * (q["h"] / 2)
            m.quad("LIGHT_ag_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh, (0, 1), (1, 1), (1, 0),
                   (0, 0), facing=lambda p_, nn=normal: nn)
            self.light_points.append(tuple(ctr))

    # -- the lanai and the torch ------------------------------------------------------------------------------------
    def lanai_arc(self, n=15):
        """[(x, z)] of the lanai's glass along the outline's north curve (OSM), |x| up to half the glass width, 0.5 m
        inside the outline; the glass doors are the building's north face (the North Entry photo: the curved glass wall in
        the black drum)."""
        half = self.p["lanai"]["glass_w"] / 2
        ring, _pos = self.facade_ring(720)
        P = np.array([p_ for p_ in ring if p_[1] < -60.0 and abs(p_[0]) <= half + 8.0], float)
        P = P[np.argsort(P[:, 0])]
        xs = np.linspace(-half, half, n)
        zs = np.interp(xs, P[:, 0], P[:, 1]) + 0.5
        return [(float(x), float(z)) for x, z in zip(xs, zs)]

    def _lanai(self, loop, secs):
        """The lanai at the north end (Wikipedia: large retractable curtain-like windows facing the Strip; the torch and
        North Entry photos): the curved glass wall in the drum's north face, from the lanai deck behind the north club
        tier up to the black header with the name (plain type; the sunburst mark is never drawn), the header up to the
        roof's dark ring; inside the glass is clear (the Strip beyond it), outside it reads dark blue-grey; the deck from
        the club tier's top walk to the glass and dark side walls up to the roof."""
        q = self.p["lanai"]
        m = self.meshes.setdefault("ag_lanai", Mesh("ag_lanai"))
        mid = min(range(len(loop) - 1), key=lambda i: math.pow(loop[i].nz + 1, 2) + math.pow(loop[i].x / 30.0, 2))
        y0 = secs[mid]["rim"][2]
        y1 = q["glass_top"]
        arc = self.lanai_arc()
        x0, x1 = arc[0][0], arc[-1][0]
        hy = [self.roof_height(x, z) - 0.2 for x, z in arc]
        inward = lambda p_: np.array([-p_[0], 0.0, -p_[2]])  # noqa: E731
        outward = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        u = [(x - x0) / 10.0 for x, _z in arc]
        m.grid("LIGHT_ag_lanai", [[(x, y0, z) for x, z in arc], [(x, y1, z) for x, z in arc]],
               [[(uu, 1.0) for uu in u], [(uu, 0.0) for uu in u]], facing=inward)
        # ALG pass 3: the Strip painted once across the glass, just behind it (the 3D towers are too far and small to
        # read through the glass from the game cameras); a middle row lets the night light dim only the sky
        su = [(x - x0) / (x1 - x0) for x, _z in arc]
        ym = y0 + SKYLINE_LIT * (y1 - y0)
        m.grid("LIGHT_ag_skyline", [[(x, y, z - 0.08) for x, z in arc] for y in (y0, ym, y1)],
               [[(uu, v) for uu in su] for v in (1.0, 1.0 - SKYLINE_LIT, 0.0)], facing=inward)
        m.grid("LIGHT_ag_glass_out", [[(x, y0, z - 0.15) for x, z in arc], [(x, y1, z - 0.15) for x, z in arc]],
               [[(uu, 1.0) for uu in u], [(uu, 0.0) for uu in u]], facing=outward)
        m.grid("ag_black", [[(x, y1, z + 0.05) for x, z in arc], [(x, h, z + 0.05) for (x, z), h in zip(arc, hy)]],
               [[(uu, 1.0) for uu in u], [(uu, 0.0) for uu in u]], facing=inward)
        # the name on the header, inside, following the glass's curve
        zc = float(np.interp(0.0, [a for a, _b in arc], [b for _a, b in arc]))
        nw, nh, nb = q["name_w"], q["name_h"], q["name_bottom"]
        xs = np.linspace(-nw / 2, nw / 2, 9)
        zs = [float(np.interp(x, [a for a, _b in arc], [b for _a, b in arc])) + 0.35 for x in xs]
        m.grid("ag_letters", [[(x, nb, z) for x, z in zip(xs, zs)], [(x, nb + nh, z) for x, z in zip(xs, zs)]],
               [[(k / 8, 1.0) for k in range(9)], [(k / 8, 0.0) for k in range(9)]], facing=inward)
        # the deck from the club tier's top walk to the glass, and the side walls from it to the roof
        rim_pts = sorted((loop[i].x + loop[i].nx * secs[i]["rim"][3], loop[i].z + loop[i].nz * secs[i]["rim"][3])
                         for i in range(len(loop) - 1) if loop[i].z < 0 and loop[i].w["N"] > 0.3 and "rim" in secs[i])
        RX = np.array([p_[0] for p_ in rim_pts]); RZ = np.array([p_[1] for p_ in rim_pts])
        inner = [(x, y0 - 0.2, float(np.interp(x, RX, RZ))) for x, _z in arc]
        outer = [(x, y0 - 0.2, z + 0.2) for x, z in arc]
        m.grid("ag_concrete", [inner, outer], [[(x / 8.0, 0.0) for x, _z in arc], [(x / 8.0, 1.0) for x, _z in arc]], facing=up)
        for (xe, ze), (xi, _yi, zi), sgn in ((arc[0], inner[0], 1.0), (arc[-1], inner[-1], -1.0)):
            ytop = self.roof_height(xe, ze) - 0.3
            m.quad("ag_dark", (xe, y0 - 0.2, ze), (xi, y0 - 0.2, zi), (xi, ytop, zi), (xe, ytop, ze), (0, 1), (1, 1), (1, 0),
                   (0, 0), facing=lambda p_, s_=sgn: np.array([s_, 0.0, 0.0]))
        self.lanai = dict(x0=x0, x1=x1, z=zc, y0=y0, y1=y1, header=min(hy), roof=self.roof_height(0.0, zc) - 0.4, arc=arc)

    def _torch(self, loop, secs):
        """The Al Davis memorial torch (85 ft, Wikipedia) on the lanai deck in front of the glass: black with its silver
        lines, a slim stem rising from a plinth to the chalice that holds the flame (ALG pass 2, the 2022 torch photo: the
        widest part high up, rounding in at the top)."""
        if not getattr(self, "lanai", None):
            return
        q = self.p["torch"]
        m = self.meshes.setdefault("ag_torch", Mesh("ag_torch"))
        la = self.lanai
        c = np.array([0.0, la["y0"], q["z"]])
        height = q["top"] - la["y0"]
        n = q["sides"]
        rows = []
        prof = TORCH_PROFILE
        for h, f in prof:
            r = q["radius"] * f
            rows.append([(c[0] + r * math.cos(2 * math.pi * j / n), c[1] + h * height, c[2] + r * math.sin(2 * math.pi * j / n))
                         for j in range(n + 1)])
        uv = [[(j / n, 1.0 - h) for j in range(n + 1)] for h, _f in prof]
        m.grid("ag_torch", rows, uv, facing=lambda p_, c=c: np.array([p_[0] - c[0], 0.0, p_[2] - c[2]]))
        top = c[1] + height
        for a in (0.0, math.pi / 2):
            d = np.array([math.cos(a), 0.0, math.sin(a)]) * (q["radius"] * 0.7)
            m.quad("LIGHT_ag_flame", c + [0, top - c[1], 0] - d, c + [0, top - c[1], 0] + d,
                   c + [0, top - c[1] + q["flame"], 0] + d * 0.4, c + [0, top - c[1] + q["flame"], 0] - d * 0.4,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, 1.0]))
            m.quad("LIGHT_ag_flame", c + [0, top - c[1], 0] + d, c + [0, top - c[1], 0] - d,
                   c + [0, top - c[1] + q["flame"], 0] - d * 0.4, c + [0, top - c[1] + q["flame"], 0] + d * 0.4,
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        self.torch_top = top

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

    def _board(self, m, c, face, W, H, feed=None, frames=None, marker=True):
        """One board: the black housing, the live picture (over ``feed`` of its width between two stat panels, or all of
        it), facing ``face``; ``marker`` False leaves the retail jumbo markers to the main boards."""
        q = self.p["boards"]
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        hv = np.array([0.0, H, 0.0])
        m.box("ag_black", c + hv / 2, (right, (0, 1, 0), face), (W / 2 + 0.6, H / 2 + 0.6, q["depth"] / 2), uvscale=0.1,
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
                m.quad("LIGHT_ag_board_panel", pc - ph, pc + ph, pc + ph + hv, pc - ph + hv, (0, 1), (1, 1), (1, 0),
                       (0, 0), facing=lambda p_, f=face: f)
                panels.append(pc)
        if marker:
            self.markers["jumbo"].append(tuple(fc + hv / 2))
        if frames is not None:
            frames.append(dict(centre=c, right=right, face=face, width=W, height=H, panels=panels,
                               panel_w=W * (1.0 - feed) / 2 if feed else 0.0))

    def _boards(self, loop, secs):
        """The south end's primary board over its upper deck (the stat panels either side of the picture, the game's
        digits on the left one, the plain-type name over it) and the two north boards either side of the lanai."""
        q = self.p["boards"]
        m = self.meshes.setdefault("ag_boards", Mesh("ag_boards"))
        self.markers["jumbo"] = []
        self.board_frames = []
        zc = q["south_z"]
        H = q["south_h"]
        y0 = q["south_bottom"]
        face = np.array([0.0, 0.0, -1.0])
        self._board(m, np.array([0.0, y0, zc]), face, q["south_w"], H, feed=q["feed"], frames=self.board_frames)
        sw, sh = q["sign_w"], q["sign_h"]
        sy = y0 + H + 1.0
        m.box("ag_black", np.array([0.0, sy + sh / 2, zc]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (sw / 2 + 1.0, sh / 2 + 0.4, 0.6),
              uvscale=0.1)
        m.quad("ag_letters", (sw / 2, sy, zc - 0.7), (-sw / 2, sy, zc - 0.7), (-sw / 2, sy + sh, zc - 0.7), (sw / 2, sy + sh, zc - 0.7),
               (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        for b in self.board_specs()[1:]:
            (cx, cz), (fx, fz) = b["c"], b["face"]
            face = np.array([fx, 0.0, fz])
            # the picture's plane through the measured centre; the housing's centre half its depth behind it
            c = np.array([cx, q["north_bottom"], cz]) - face * (q["depth"] / 2 + 0.05)
            self._board(m, c, face, q["north_w"], q["north_h"])
        self._lanai_boards(m)

    def _lanai_boards(self, m):
        """ALG pass 3 (the 2022 torch photo): the two small feed boards standing on the lanai deck either side of the
        torch, facing the field, and the two lit panels at the ends of the header over the glass."""
        la = getattr(self, "lanai", None)
        if not la:
            return
        q, hp = self.p["deck_boards"], self.p["header_panels"]
        ax, az = [a for a, _b in la["arc"]], [b for _a, b in la["arc"]]
        face = np.array([0.0, 0.0, 1.0])
        for s_ in (-1.0, 1.0):
            x = s_ * q["x"]
            c = np.array([x, la["y0"] + q["lift"], float(np.interp(x, ax, az)) + q["inset"]])
            self._board(m, c, face, q["w"], q["h"], marker=False)
            x = s_ * hp["x"]
            z = float(np.interp(x, ax, az)) + 0.3
            y = la["y1"] + hp["lift"]
            hw = hp["w"] / 2
            m.quad("LIGHT_ag_board_panel", (x - hw, y, z), (x + hw, y, z), (x + hw, y + hp["h"], z), (x - hw, y + hp["h"], z),
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, 1.0]))

    # -- the facade ---------------------------------------------------------------------------------------------------
    def _facade(self):
        """The black glass drum on the outline (the exterior photos): dark glass from the plaza to the roof's eave with
        white light lines round it, the LED mesh on the east face toward I-15, and the plain-type name on the north and
        south faces."""
        q = self.p["facade"]
        top_y = self.p["roof"]["ring_top"] + self.p["roof"]["depth"]
        ring, _pos = self.facade_ring(160)
        R = list(ring) + [ring[0]]
        L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(R[:-1], R[1:])])])
        m = self.meshes.setdefault("ag_facade", Mesh("ag_facade"))
        outward = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        # the drum opens where the lanai's glass is its face (the glass doors are the building's north face toward the
        # Strip): between the deck and the glass's top the glass is the wall; below and above it the drum runs on
        la = getattr(self, "lanai", None)
        opening = lambda x, z: la is not None and z < 0 and la["x0"] - 0.5 <= x <= la["x1"] + 0.5  # noqa: E731
        vt = lambda y: 0.85 * (1.0 - (y - GRADE - q["base"]) / (top_y - GRADE - q["base"]))  # noqa: E731
        runs, run, kinds = [], [], []
        for j, (x, z) in enumerate(R):
            k_ = bool(opening(x, z))
            if run and k_ != kinds[-1]:
                runs.append((run + [j], kinds[-1]))
                run = []
            if not run:
                kinds.append(k_)
            run.append(j)
        if len(run) >= 2:
            runs.append((run, kinds[-1]))
        sh = self.p["shoulder"]
        y_sh = top_y - sh["drop"]
        for run, is_open in runs:
            if is_open:
                bands = [(GRADE - 0.5, GRADE + q["base"], la["y0"]), (la["y1"], y_sh)]
            else:
                bands = [(GRADE - 0.5, GRADE + q["base"], y_sh)]
            for ys in bands:
                m.grid("ag_facade", [[(R[j][0], y, R[j][1]) for j in run] for y in ys],
                       [[(L[j] / 16.0, 1.0 if y < GRADE else vt(y)) for j in run] for y in ys], facing=outward)
        # the rounded shoulder: from the outline up and in to the roof's skin, a middle row bowed out (ALG pass 3)
        fi = sh["inset"] + 0.003

        def shoulder_row(t):
            k = fi * (1.0 - math.cos(t * math.pi / 2))
            out = []
            for x, z in R:
                px, pz = x * (1 - k), z * (1 - k * 0.985)
                y_end = self.roof_top(x * (1 - fi), z * (1 - fi * 0.985)) + 0.1
                out.append((px, y_sh + (y_end - y_sh) * math.sin(t * math.pi / 2), pz))
            return out
        rows = [shoulder_row(t) for t in (0.0, 0.5, 1.0)]
        m.grid("ag_facade", rows, [[(L[j] / 16.0, vt(min(y, top_y))) for j, (_x, y, _z) in enumerate(r)] for r in rows],
               facing=outward)
        self.facade_opening = opening
        # the white light lines swoop up and down round the drum (ALG pass 3, the I-15 and exterior photos: long curves,
        # not level bands)
        sw = self.p["swoop"]
        for run, is_open in runs:
            J = run[::2] + ([run[-1]] if (len(run) - 1) % 2 else [])
            R2 = [R[j] for j in J]
            L2 = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(R2[:-1], R2[1:])])])
            for k, h in enumerate(q["lines"]):
                ys = [GRADE + h + sw["amp"][k] * math.sin(2 * math.pi * (sw["turns"][k] * L[j] / L[-1] + sw["phase"][k]))
                      for j in J]
                if is_open and min(ys) <= la["y1"] and max(ys) + 0.6 >= la["y0"] - 0.6:
                    continue
                m.grid("LIGHT_ag_lines", [[(x * 1.002, y, z * 1.002) for (x, z), y in zip(R2, ys)],
                                          [(x * 1.002, y + 0.6, z * 1.002) for (x, z), y in zip(R2, ys)]],
                       [[(s / 8.0, 1.0) for s in L2], [(s / 8.0, 0.0) for s in L2]], facing=outward)
        # the LED mesh on the east face (toward I-15), a lit band following the outline
        me = self.p["mesh"]
        run = [(x, z) for x, z in R if x > 0 and abs(z) < me["w"] / 2]
        if len(run) >= 2:
            run.sort(key=lambda p_: p_[1])
            Lr = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(run[:-1], run[1:])])])
            y0 = GRADE + me["y"]
            # u runs from the south end of the band to its north end, as a reader on I-15 (east of it) sees it; ALG pass
            # 3: a lens, full height in the middle and narrowing to the ends (the 2024 I-15 photo)
            ln = self.p["mesh_lens"]
            bulge = [math.sqrt(math.sin(math.pi * s / Lr[-1])) for s in Lr]
            lo = [y0 + me["h"] * ln["bottom"] * (1.0 - b) for b in bulge]
            hi = [y0 + me["h"] * (ln["top"] + (1.0 - ln["top"]) * b) for b in bulge]
            m.grid("LIGHT_ag_mesh", [[(x * 1.004, y, z) for (x, z), y in zip(run, lo)],
                                     [(x * 1.004, y, z) for (x, z), y in zip(run, hi)]],
                   [[(1.0 - s / Lr[-1], 1.0) for s in Lr], [(1.0 - s / Lr[-1], 0.0) for s in Lr]], facing=outward)
            self.mesh_top = max(hi)
        sg = self.meshes.setdefault("ag_signs", Mesh("ag_signs"))
        w, h = 56.0, 9.3
        # the name on the south face of the drum, and on the north over the lanai's glass (the header's outer face)
        i = int(np.argmax([z - abs(x) * 0.2 for x, z in ring]))
        x, z = ring[i]
        c = np.array([0.0, GRADE + q["lines"][-1] - h - 1.5, z]) + np.array([0.0, 0.0, 0.6])
        face = np.array([0.0, 0.0, 1.0])
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        sg.quad("ag_letters", c - right * w / 2, c + right * w / 2, c + right * w / 2 + [0, h, 0], c - right * w / 2 + [0, h, 0],
                (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=face: f)
        if getattr(self, "mesh_top", None) is not None:
            # ALG pass 3: the name over the LED wall on the east face (the 2024 I-15 photo), on the outline 0.8 m out
            ne = self.p["name_east"]
            P_ = np.array([p_ for p_ in ring if p_[0] > 0 and abs(p_[1]) < 60.0]); P_ = P_[np.argsort(P_[:, 1])]
            zs = np.linspace(ne["w"] / 2, -ne["w"] / 2, 9)
            xs = [float(np.interp(z, P_[:, 1], P_[:, 0])) + 0.8 for z in zs]
            yb = self.mesh_top + ne["gap"]
            east = lambda p_: np.array([1.0, 0.0, 0.0])  # noqa: E731
            sg.grid("ag_letters", [[(x, yb, z) for x, z in zip(xs, zs)], [(x, yb + ne["h"], z) for x, z in zip(xs, zs)]],
                    [[(k / 8, 1.0) for k in range(9)], [(k / 8, 0.0) for k in range(9)]], facing=east)
        if la:
            # the name on the drum over the lanai's glass, following the outline's curve 0.6 m out
            P_ = np.array([p_ for p_ in ring if p_[1] < 0 and abs(p_[0]) < 40.0]); P_ = P_[np.argsort(P_[:, 0])]
            ww, hh = w * 0.7, h * 0.7
            yb = la["y1"] + (la["header"] - la["y1"] - hh) / 2
            xs = np.linspace(ww / 2, -ww / 2, 9)
            zs = [float(np.interp(x, P_[:, 0], P_[:, 1])) - 0.6 for x in xs]
            out = lambda p_: np.array([0.0, 0.0, -1.0])  # noqa: E731
            sg.grid("ag_letters", [[(x, yb, z_) for x, z_ in zip(xs, zs)], [(x, yb + hh, z_) for x, z_ in zip(xs, zs)]],
                    [[(k / 8, 1.0) for k in range(9)], [(k / 8, 0.0) for k in range(9)]], facing=out)

    # -- outside -----------------------------------------------------------------------------------------------------
    def _exterior(self):
        fp = footprint()
        ring, _pos = self.facade_ring(72)
        R = list(ring) + [ring[0]]
        cx, cz = np.mean(ring, axis=0)
        m = self.meshes.setdefault("ag_plaza", Mesh("ag_plaza"))

        def grow(k):
            out = []
            for x, z in R:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, GRADE, z + v[1] * k))
            return out
        rings = [grow(0.0), grow(12.0), grow(36.0)]
        uv = lambda P: [(x / 20.0, z / 20.0) for x, _y, z in P]  # noqa: E731
        m.grid("ag_plaza", rings[::2], [uv(r) for r in rings[::2]], facing=up)
        # beyond the plaza, the shared environment kit (st3, 2026-09-28): the lots with their cars, the roads, grass,
        # trees and blocks from OpenStreetMap, the far ground to the haze and the horizon band (the Spring Mountains and
        # the ranges round the valley at their true elevation angles, which _hills drew by hand before); the Strip's
        # towers stay this model's own
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        strip = {b.get("way") for b in fp.get("strip", [])}
        self.env_counts = env.dress(self, VENUE, grade=GRADE, keep_out=[plaza], inner=plaza, exclude_ways=strip,
                                    block_max_height=60.0, eyes=env.shot_eyes(allegiant_shots()))
        self._strip()

    def _strip(self):
        """The Las Vegas Strip's towers beyond the lanai (OSM heights, 60 m and taller within 3.5 km): lit glass boxes,
        the Luxor's pyramid and the Mandalay Bay's gold (the view through the lanai, the torch photo)."""
        m = self.meshes.setdefault("ag_strip", Mesh("ag_strip"))
        caps = []
        for b in footprint().get("strip", []):
            P = [tuple(p) for p in b["points"]]
            if len(P) < 3:
                continue
            A = np.array(P, float)
            if float(np.max(np.abs(A[:, 0]))) < 130.0 and float(np.max(np.abs(A[:, 1]))) < 150.0:
                continue
            # Only the second exterior pan sees Strip towers. Keep whole footprints
            # with a margin beyond both ends of that pan. The lanai uses its own skyline.
            if all(x < -295. and z < -460. for x, z in P):
                continue
            name = (b.get("name") or "").lower()
            h = float(b["height"])
            if "luxor" in name:
                c = A.mean(axis=0)
                half = math.sqrt(max(1.0, 0.5 * abs(float(math.np_dot(A[:, 0], np.roll(A[:, 1], 1)) - math.np_dot(A[:, 1], np.roll(A[:, 0], 1)))))) / 2
                apex = (c[0], GRADE + h, c[1])
                base = [(c[0] - half, GRADE, c[1] - half), (c[0] + half, GRADE, c[1] - half), (c[0] + half, GRADE, c[1] + half),
                        (c[0] - half, GRADE, c[1] + half)]
                for a_, b_ in zip(base, base[1:] + base[:1]):
                    m.quad("ag_pyramid", a_, b_, apex, apex, (0, 1), (1, 1), (0.5, 0), (0.5, 0),
                           facing=lambda p_, cc=(c[0], c[1]): np.array([p_[0] - cc[0], 0.2, p_[2] - cc[1]]))
                continue
            rect = _min_rect(A)
            # Rectangular approximations to adjoining hotel wings can
            # overlap. Keep their roof finishes on distinct planes.
            lo, hi = np.min(rect,axis=0), np.max(rect,axis=0)
            while any(abs(h-y)<.03 and (lo<b1).all() and (hi>b0).all() for b0,b1,y in caps):
                h -= .06
            caps.append((lo,hi,h))
            self._extrude(m, rect, GRADE, GRADE + h, "LIGHT_ag_strip", "ag_concrete", uscale=1 / 30.0)

    def _hills(self):
        """The ranges round the valley on the horizon: the Spring Mountains to the west (highest), the McCullough Range
        to the south, the Frenchman and Sunrise mountains to the east (DESIGN, at their angular heights)."""
        q = self.p["hills"]
        m = self.meshes.setdefault("ag_hills", Mesh("ag_hills"))
        N = q["points"]
        ridge = np.random.default_rng(20)
        bot, top, uvb, uvt = [], [], [], []
        for k in range(N + 1):
            a = 2 * math.pi * (k % N) / N                 # game angle (atan2(z, x)); bearing = angle + 115 degrees
            bearing = (math.degrees(a) + 115.0) % 360.0

            def bump(c, w):
                return math.exp(-math.pow(((bearing - c + 180) % 360 - 180) / w, 2))
            h = 230.0 * bump(270.0, 45.0) + 130.0 * bump(90.0, 40.0) + 120.0 * bump(180.0, 35.0) + 90.0 * bump(0.0, 30.0) + 15.0
            h *= 0.85 + 0.3 * float(ridge.random())
            x, z = q["radius"] * math.cos(a), q["radius"] * math.sin(a)
            bot.append((x, GRADE - 2.0, z))
            top.append((x * 1.02, GRADE + h, z * 1.02))
            uvb.append((k / 4.0, 1.0))
            uvt.append((k / 4.0, 0.0))
        m.grid("ag_hills", [bot, top], [uvb, uvt], facing=lambda p_: -np.array([p_[0], 0.0, p_[2]]))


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


# ------------------------------------------------------------------------------------------------ the measured building

#: b81: the inside measured on three solved photographs (2021 from both ends, 2022 from the south; 2 to 3 px) by triangulation:
#: plan curves of one quarter, metres from the field's centre (x across, z along), the same at all four corners. ``ribbon``: the
#: lower LED ribbon's face, ``upper``: the upper deck's front
PLAN = {"ribbon": ((62.6, 0.0), (62.6, 25.0), (62.0, 40.0), (60.8, 54.0), (58.6, 62.0), (54.0, 69.0), (48.0, 73.5), (38.7, 77.5), (24.0, 80.5), (12.0, 81.7), (0.0, 82.0)),
        "upper": ((70.8, 0.0), (70.8, 25.0), (70.3, 40.0), (67.8, 53.0), (63.3, 60.5), (56.0, 70.0), (48.0, 79.5), (37.2, 89.9), (20.0, 94.5), (0.0, 96.0))}
HOUSE = dict(
    ribbon_y=(15.5, 16.75), upper_y=(25.6, 26.85), club_z=58.5, upper_x=37.4,           # LED bands; where suites end; where the lanai starts
    wall=dict(E=2.4, W=2.4, N=2.3, S=3.0), rows=dict(E=28, W=28, N=18, S=22), lower_top=13.7,
    lounge=dict(half=27.2, depth=6.0, soffit=4.8, front=5.4), patio=dict(half=8.6, depth=8.6, floor=1.1),
    club=dict(rows=18, tread=1.05, rise=0.28), deck_y=23.4,
    #: the upper deck: the depth of the concrete band with its portals behind the front, the rows above it, by the distance along
    #: the field of the deck's front (triangulated from two photographs: the band's foot at 34.1 m, the last rows at 41.2 to 48 m)
    upper=dict(foot=34.1, tread=0.86, band=1.9, walk=1.0, tread2=0.75, rise2=0.62, at=(0.0, 20.0, 37.0, 52.0, 63.0, 80.0, 96.0),
               depth=(16.5, 16.5, 16.6, 18.6, 21.7, 20.6, 19.0), rows2=(20, 19, 16, 12, 9, 8, 8)),
    glass=dict(x=47.6, top=45.6, z=-125.8), name=dict(x0=-15.6, x1=16.2, y=44.7, h=6.8, z=-114.6),
    flags=((-24.9, "us"), (24.8, "nv")), wing=dict(foot=23.0, knee=29.2, end=46.0, top=31.6, z=-111.6),
    small=dict(x=34.2, w=9.9, y=25.4, h=5.6, z=-110.6), side_panel=dict(x=46.4, y=36.0, w=4.2, h=6.4, z=-105.5),
    north=dict(x=62.3, z=-96.4, yaw=44.0, w=38.6, h=14.3, bottom=36.2),
    torch=dict(z=-122.0, base=23.4, top=39.4, stem=2.1, head=3.3),
    #: groups of floodlight racks on the dark ring, (x, z) of each rack's centre in one quarter, 58 m up
    racks=((89., 56.), (84., 65.), (79., 73.), (68., 89.), (61., 95.)), rack_y=57.6,
    arrays=((20., 96.), (38., 84.), (34., 36.), (10., 36.), (38., 12.), (66., 12.), (66., 48.)), array_y=57.0)


class AllegiantStadium(Allegiant):
    """Allegiant Stadium as the game draws it (b81). :class:`Allegiant` stays as it was for the domes built on its methods."""
    Q = HOUSE

    def __init__(self, params=None, venue=VENUE):
        super().__init__(params, venue)
        q, n = self.Q, self.Q["north"]
        self.p["boards"].update(north_w=n["w"], north_h=n["h"], north_x=n["x"], north_z=n["z"], north_yaw=n["yaw"], north_bottom=n["bottom"])
        self.p["lanai"].update(glass_w=2 * q["glass"]["x"], glass_top=q["glass"]["top"])
        self.p["seats"]["rows_per_grid"] = 6
        self.loop, self.aisles = self._field_wall()

    # -- the field wall: straight pads bowed out at midfield, a short curve at each corner --------------------------
    def _field_wall(self):
        side = (8.6, 19.5, 30.0, 41.0, 51.0)
        ends = {1: 61.7, -1: -60.6}
        out = []

        def xe(z):
            return 38.7 - 3.2 * z * z / 2601.0

        def quarter(sx, sz):
            """The side's points from midfield to the corner, the corner and the end's points to the middle, for one quarter."""
            pts = []
            for z in side:
                t = 6.4 * z / 2601.0
                k = math.hypot(1.0, t)
                pts.append((xe(z), z, 1.0 / k, t / k, z < 50.0))
            ze = abs(ends[sz])
            a, b = (xe(51.0), 51.0), (27.2, ze)
            c = (a[0] - 6.4 * 51.0 / 2601.0 * (ze - 51.0), ze)
            for i in range(1, 4):
                t = i / 4.0
                x = (1 - t) * (1 - t) * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0]
                z = (1 - t) * (1 - t) * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]
                dx = 2 * (1 - t) * (c[0] - a[0]) + 2 * t * (b[0] - c[0])
                dz = 2 * (1 - t) * (c[1] - a[1]) + 2 * t * (b[1] - c[1])
                k = math.hypot(dx, dz)
                pts.append((x, z, dz / k, -dx / k, True))
            pts += [(27.2, ze, 0.0, 1.0, True), (17.5, ze, 0.0, 1.0, True), (5.8, ze, 0.0, 1.0, True)]
            return [(x * sx, z * sz, nx * sx, nz * sz, cut) for x, z, nx, nz, cut in pts]
        for sx, sz, back in ((1, 1, False), (-1, 1, True), (-1, -1, False), (1, -1, True)):
            q_ = quarter(sx, sz)
            out += q_[::-1] if back else q_
        out.append(out[0])
        loop, aisles, s = [], [], 0.0
        for i, (x, z, nx, nz, cut) in enumerate(out):
            if i:
                s += math.dist((x, z), out[i - 1][:2])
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

    def zone(self, lp):
        """What stands at a wall point: the north lounge, a sideline patio; suites or club tier over the bowl; an upper deck."""
        q = self.Q
        dr, du = self.reach(lp, "ribbon"), self.reach(lp, "upper")
        rz, ux = abs(lp.z + lp.nz * dr), lp.x + lp.nx * du
        north = lp.nz < 0
        return dict(lounge=north and abs(lp.x) <= q["lounge"]["half"] + 0.05 and lp.z < -58, patio=abs(lp.z) <= q["patio"]["half"] + 0.05 and abs(lp.nx) > 0.9,
                    ends=rz >= q["club_z"] - 1e-6, upper=not (north and abs(ux) < q["upper_x"]), dr=dr, du=du)

    def lanai_glass(self, lp):
        return not self.zone(lp)["upper"]

    def section(self, lp):
        q, z = self.Q, self.zone(lp)
        out = {"zone": z}
        dr, du = z["dr"], z["du"]
        wall = sum(lp.w[s] * q["wall"][s] for s in "EWNS")
        out["wall"] = wall
        d0, y0 = (q["lounge"]["depth"], q["lounge"]["front"]) if z["lounge"] else (0.95, wall + 0.25)
        rows = int(round(sum(lp.w[s] * q["rows"][s] for s in "EWNS")))
        tread = (dr + 0.9 - d0) / rows
        a = (q["lower_top"] - y0) / rows
        out["lower"] = [(d0 + tread * i, y0 + a * i * (0.82 + 0.18 * i / rows) + 0.0) for i in range(rows + 1)]
        y1 = out["lower"][-1][1]
        ry0, ry1 = q["ribbon_y"]
        out["ribbon"] = (dr, ry0, ry1)
        out["soffit2"] = (dr, dr + 3.4, ry0)
        out["lower_back"] = (dr + 3.4, y1, ry0)
        out["lower_walk"] = (dr + 0.9, dr + 3.4, y1)
        uy0, uy1 = q["upper_y"]
        # the end tier of light grey club seats, or the two levels of suites along the sides
        c = q["club"]
        club = [(dr + 0.5 + c["tread"] * i, ry1 + 0.25 + c["rise"] * i) for i in range(c["rows"] + 1)]
        out["club"] = club
        out["club_back"] = (club[-1][0], club[-1][1], uy0 if z["upper"] else q["deck_y"])
        d = dr + 0.5
        out["suite_a"] = [(d + 0.85 * i, ry1 + 0.2 + 0.45 * i) for i in range(5)]
        out["glass_a"] = (*out["suite_a"][-1], 20.7)
        out["ledge_a"] = (d + 1.2, out["glass_a"][0], 20.7)
        out["slab"] = (d + 1.2, 20.7, 21.9)
        out["walk_b"] = (d + 1.2, d + 3.6, 21.9)
        out["suite_b"] = [(d + 3.6 + 0.85 * i, 22.0 + 0.45 * i) for i in range(4)]
        out["glass_b"] = (*out["suite_b"][-1], uy0)
        if not z["upper"]:
            out["rim"] = (club[-1][0] + 0.2, club[-1][1], q["deck_y"], club[-1][0] + 6.0)
            return out
        u = q["upper"]
        out["up_fascia"] = (du, uy0, uy1)
        back = max(club[-1][0] + 0.25 if z["ends"] else d + 6.45, du + 0.4)
        out["up_soffit"] = (du, back, uy0)
        hits = self.board_hits(lp)
        uz = abs(lp.z + lp.nz * du)
        deep = float(np.interp(uz, u["at"], u["depth"]))
        full = rows = int(round((deep - 0.5) / u["tread"]))
        rise = (u["foot"] - uy1 - 0.2) / full
        for _t, b in hits:
            rows = min(rows, max(2, int((b["bottom"] - 0.8 - uy1 - 0.2) / rise)))
        up = [(du + 0.5 + (deep - 0.5) * i / full, uy1 + 0.2 + rise * i) for i in range(rows + 1)]
        out["upper"] = up
        d, y = up[-1]
        limit = self.facade_depth(lp) - 5.0
        if hits:
            out["rim"] = (d + 0.3, y, y + 1.0, min(limit, max(t + b["depth"] + (4.0 if lp.z > 0 else 0.5) for t, b in hits)))
            return out
        out["portal_wall"] = (d + 0.32, y, y + u["band"])
        out["portal_walk"] = (d + 0.32, d + u["walk"], y + u["band"])
        d, y = d + u["walk"], y + u["band"]
        rows2 = int(round(float(np.interp(uz, u["at"], u["rows2"]))))
        rows2 = max(3, min(rows2, int((limit - d) / u["tread2"])))
        up2 = [(d + u["tread2"] * i, y + u["rise2"] * i) for i in range(rows2 + 1)]
        out["upper2"] = up2
        d, y = up2[-1]
        out["rim"] = (d + 0.3, y, y + 1.1, min(limit, d + 2.6))
        return out

    # -- pieces -------------------------------------------------------------------------------------------------------
    def _stretch(self, m, mat, loop, secs, run, lo, hi, facing, u=1 / 8.0, v=(1.0, 0.0)):
        """One band between two (depth, height) per wall point, over a run of indices."""
        A = [self.at(loop[i], *lo(secs[i])) for i in run]
        B = [self.at(loop[i], *hi(secs[i])) for i in run]
        L = [0.0]
        for a, b in zip(A[:-1], A[1:]):
            L.append(L[-1] + math.dist(a, b))
        base = loop[run[0]].s * u
        k = max(1, round(L[-1] * u * 2)) / 2 / max(L[-1], 1e-6) if u > 0 else 0.0
        us = [base * 0 + x * k for x in L]
        m.grid(mat, [A, B], [[(t, v[0]) for t in us], [(t, v[1]) for t in us]], facing=facing)

    def _rear_wall(self, m, loop, secs, run, tier):
        """Close the last tread, rear parapet and panelled wall as one section."""
        rows = [[], [], [], [], []]
        for i in run:
            d, y, h, back = secs[i]["rim"]
            profile = (secs[i][tier][-1], (d,y), (d,h), (back,h), (back,secs[i]["_top"]))
            for row, pt in zip(rows, profile):
                row.append(self.at(loop[i], *pt))
        m.grid("ag_dark", rows[:4], [[(i,t) for i in run] for t in (1.,.8,.4,0.)],
               facing=up_toward_field)
        # Glazing visible on al0's right return and the east side in al1/al2.
        # Sample only the panelled part of the atlas everywhere else.
        for j,i in enumerate(run[:-1]):
            glazed = i in (14,15,39,41,42)
            u0,u1,v0 = (.17,.73,.94) if glazed else (0.,.5,.66)
            m.grid("ag_back_wall", [r[j:j+2] for r in rows[3:]],
                   [[(u0,t),(u1,t)] for t in (v0,.01)], facing=toward_field)

    def _seats(self, m, loop, secs, key, run, mats=None, ceiling=None, crowd=True):
        lps, prof = [loop[i] for i in run], [secs[i][key] for i in run]
        keep = self._seat_mats
        aisles = self.aisles
        if key in ("upper", "upper2", "club"):
            # The upper corners fan out over the straight lower sections.
            self.aisles = sorted(set(aisles + [round(lp.s, 6) for lp in loop if abs(lp.z) == 51.]))
        if mats:
            self._seat_mats = mats
        if key == "lower" and all(lp.z > 61. for lp in lps):
            for j in range(len(lps)-1):
                self._rows_surface(m, "ag_seat", lps[j:j+2], prof[j:j+2], 2)
        else:
            self._rows_surface(m, "ag_seat", lps, prof, 2)
        self._seat_mats = keep
        if crowd:
            # Jamb clearance is independent of the stair count.
            if key == "lower":
                self.aisles = sorted(set(self.aisles + [round(lp.s,6) for lp in lps
                                                        if 27. <= abs(lp.x) < 31.]))
            self._crowd(m, lps, prof, ceiling=ceiling)
        self.aisles = aisles

    _seat_mats = ("ag_seat_front", "ag_seat_mid", "ag_seat_back")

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
        # Expose another two texels of concrete at each stair edge.
        # Keep the same texture centres and the cut faces of the landings.
        if len(loop) == 2 and self.p["crowd"]["aisle"] > 1.5:
            for row in uvs:
                for i,(u,v) in enumerate(row):
                    if abs(u-round(u)) < 1e-5:
                        row[i] = (u + (.019 if i else -.019),v)
        A = self._seat_mats
        cut = [0] + ([len(ks) // 2] if len(set(A)) > 1 and len(ks) > 2 else []) + [len(ks) - 1]
        for n, (i0, i1) in enumerate(zip(cut[:-1], cut[1:])):
            m.grid(A[0 if n == 0 else 1], pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        for lp, sec in zip(loop, secs):
            sec["_top"] = self.roof_height(*self.at(lp, sec["rim"][3], 0.0)[::2]) - 0.3
            sec["_out"] = max(sec["lower_back"][0] + 1.0, min(self.facade_depth(lp) - 1.5, sec["rim"][3] + 3.0))
        self.secs, self.light_points = secs, []
        n = len(loop) - 1
        per = 6
        for k, a in enumerate(range(0, n, per)):
            self._house(k, loop, secs, list(range(a, min(a + per, n) + 1)))
        self._corner_tunnels(loop)
        self._side_tunnels(loop, secs)
        self.prefix = "ag"
        self._roof()
        self._trusses()
        self._edge_truss()
        self._arrays()
        self._racks()
        self._lanai(loop, secs)
        self._torch(loop, secs)
        self._boards(loop, secs)
        self.nosebleed = (45.0, 12.5, 0.0)            # clear of the measured decks (test_b778_crowd_cutaway)
        self._facade()
        self._exterior()
        ring, _pos = self.facade_ring(72)
        foot = [[(x * k, GRADE, z * k) for x, z in list(ring) + [ring[0]]] for k in (0.90, 1.0)]
        self.meshes["ag_plaza"].grid("ag_plaza", foot, [[(x / 20.0, z / 20.0) for x, _y, z in row] for row in foot], facing=up)
        self._clear_crowd()
        # Share identical strip endpoints within a material. Keep UV seams,
        # independent normals and all the game's crowd strips intact.
        for mesh in self.meshes.values():
            for mat, strips in mesh.groups.items():
                if mat == "crowd":
                    continue
                seen = {}
                for st in strips:
                    for j, i in enumerate(st):
                        st[j] = seen.setdefault((mesh.P[i], mesh.UV[i], mesh.N[i]), i)
            mm.compact_mesh(mesh)
        return self

    def _rail(self, m, path, height=0.92, face=toward_field):
        base = np.asarray(path)
        top = base + [0., height, 0.]
        us = [0.]
        for a, b in zip(base, base[1:]):
            us.append(us[-1] + max(1, round(math.dist(a, b) / 3.6)))
        m.grid("ag_rail", [base, top], [[(u, v) for u in us] for v in (0.96, 0.04)], facing=face)

    def _stair_rails(self, m, loop, secs, run, key):
        for i in run[:-1]:
            lp = loop[i]
            if round(lp.s, 6) not in self.aisles and (key == "lower" or abs(lp.z) != 51.):
                continue
            # No freestanding balustrade inside a solid deck return.
            if key in ("club","upper"):
                zone = "ends" if key == "club" else "upper"
                if any(not secs[j]["zone"][zone] for j in ((i-1) % (len(loop)-1), i+1)):
                    continue
            rows = secs[i][key]
            # Club and upper flights have constant rise and tread.
            stops = list(range(0,len(rows)-1,6)) + [len(rows)-1] if key == "lower" else [0,len(rows)-1]
            side = np.array([lp.nz, 0., -lp.nx])
            if lp.z * lp.nx > lp.x * lp.nz:
                side = -side
            self._rail(m, [self.at(lp, *rows[k]) for k in stops], 1.14, face=lambda p, n=side: n)

    def _sideline(self, m, loop, secs, i, patio):
        """Keep the raked rows continuous except for the bench patio and stair landings."""
        pair = loop[i:i+2]
        profiles = [s["lower"] for s in secs[i:i+2]]
        first = 9 if patio else 0
        portal = lambda p: abs(p.z) in (19.5, 41.)
        def block(lps, rows, start, end):
            part = [pr[start:end+1] for pr in rows]
            self._rows_surface(m, "ag_seat", lps, part, 2, start / self.p["seats"]["rows_per_v"])
            save = self.aisles
            if start == 12:
                self.aisles = sorted(set(save + [round(lp.s,6) for lp in lps]))
            self._crowd(m, lps, part)
            self.aisles = save

        if any(map(portal, pair)):
            # Split both neighbours of a stair. Its landing is six rows deep.
            block(pair, profiles, first, 12)
            j = 0 if portal(pair[0]) else 1
            cut, pr = self._jamb(loop, secs, i+j, i+1-j)
            lps, rows = list(pair), list(profiles)
            lps[j], rows[j] = cut, pr
            block(lps, rows, 12, 18)
            block(pair, profiles, 18, 28)
            if j == 0:
                self._landing(m, loop, secs, i)
        else:
            block(pair, profiles, first, 28)

        lp = pair[0]
        if round(lp.s, 6) in self.aisles:
            side = np.array([lp.nz, 0., -lp.nx]) * (-1 if lp.z*lp.nx>0 else 1)
            start = 9 if abs(lp.z)<9 else 0
            spans = [(start,12), (18,28)] if portal(lp) else [(start,28)]
            for a,b in spans:
                stops = list(range(a,b,6)) + [b]
                self._rail(m, [self.at(lp, *profiles[0][k]) for k in stops], 1.13, face=lambda p: side)

    def _jamb(self, loop, secs, i, j):
        a, b = loop[i], loop[j]
        t = 1.12 / abs(a.s-b.s)
        lp = LoopPoint(*[(1-t)*getattr(a,k)+t*getattr(b,k) for k in ("x","z","nx","nz","s","side","end")])
        pr = [tuple((1-t)*x+t*y for x,y in zip(r,s)) for r,s in zip(secs[i]["lower"],secs[j]["lower"])]
        return lp, pr

    def _landing(self, m, loop, secs, i):
        """A level approach, concrete parapets and a covered passage under the upper rows."""
        edges = []
        for j in (i-1, i+1):
            lp, pr = self._jamb(loop, secs, i, j)
            start, lip, back = (np.array(self.at(lp, *pr[k])) for k in (12,18,23))
            n = np.array([lp.nz,0.,-lp.nx]) * (j-i)
            toe = lip.copy()
            toe[1] = start[1]
            foot = back.copy()
            foot[1] = start[1] - .32
            lintel = lip - [0.,.19,0.]
            soffit = foot + (lintel-toe)
            rise = np.array([0.,.61,0.])
            inset = n*.16
            rows = [[start,lip], [start+rise,lip+rise], [start+rise+inset,lip+rise+inset],
                    [start+inset,lip+inset]]
            m.grid("ag_concrete", rows, [[(0,v),(1,v)] for v in (.9,.65,.55,.3)], facing=up)
            self._rail(m,rows[2],.68,face=lambda p: n)
            m.quad("ag_concrete", start+inset, toe+inset, lip+inset, start+inset,
                   (0,1),(1,1),(1,0),(0,1),facing=lambda p: n)
            m.quad("ag_dark",toe+inset,foot+inset,soffit+inset,lintel+inset,
                   (0,1),(1,1),(1,0),(0,0),facing=lambda p: n)
            m.quad("ag_concrete",lip,lip+rise,lip+rise+inset,lip+inset,
                   (0,1),(0,.7),(.1,.7),(.1,1),facing=lambda p:-toward_field(p))
            m.quad("ag_concrete",start,start+inset,start+rise+inset,start+rise,
                   (0,1),(.1,1),(.1,.7),(0,.7),facing=toward_field)
            edges.append([start+inset,toe+inset,foot+inset,soffit+inset,lintel+inset,lip+inset,lip+inset+rise])
        A,B,C,D,E,F,G = list(zip(*edges))
        m.grid("ag_concrete",[A,B],[[(0,0),(1,0)],[(0,1),(1,1)]],facing=up)
        m.grid("ag_black",[B,C,D,E],[[(0,v),(1,v)] for v in (0,.3,.7,1)],facing=toward_field)
        m.grid("ag_concrete",[E,F,G],[[(0,v),(1,v)] for v in (.4,.3,0)],facing=toward_field)
        # A thin coping folds down before the first pair of seat billboards.
        offset = [.018*(b-a) for a,b in zip(A,B)]
        m.grid("ag_dark",[G,G+np.array(offset),F+np.array(offset)],
               [[(0,v),(1,v)] for v in (0,.2,1)],facing=up)
        self._rail(m,G,.68)

    def _house(self, k, loop, secs, idx):
        q = self.Q
        a = self.meshes.setdefault(f"ag_bowl{k:02d}_a", Mesh(f"ag_bowl{k:02d}_a"))
        b = self.meshes.setdefault(f"ag_bowl{k:02d}_b", Mesh(f"ag_bowl{k:02d}_b"))
        c = self.meshes.setdefault(f"ag_bowl{k:02d}_c", Mesh(f"ag_bowl{k:02d}_c"))

        def runs(test):
            """Runs of cells (pairs of neighbours) that pass a test on both ends."""
            out, cur = [], []
            for i in idx[:-1]:
                if test(i, i + 1):
                    cur = cur or [i]
                    cur.append(i + 1)
                elif cur:
                    out.append(cur)
                    cur = []
            return out + ([cur] if cur else [])
        Z = [s["zone"] for s in secs]
        patio = lambda i, j: Z[i]["patio"] and Z[j]["patio"]  # noqa: E731
        lounge = lambda i, j: Z[i]["lounge"] and Z[j]["lounge"]  # noqa: E731
        lps = [loop[i] for i in idx]
        # the concourse floor behind the lower stand, out to the facade: no camera looks down past the decks to the lawn
        for run in runs(lambda i, j: Z[i]["upper"] and Z[j]["upper"]):
            self._stretch(a, "ag_dark", loop, secs, run, lambda s: (s["lower_back"][0] - 0.1, s["lower_back"][1] - 0.15),
                          lambda s: (s["_out"], s["lower_back"][1] - 0.15), up)
        def tunnel(i,j):
            return (abs(loop[i].x) <= 27.21) != (abs(loop[j].x) <= 27.21)

        # the field wall
        for run in runs(lambda i, j: True):
            low = q["patio"]["floor"]
            for sub in runs(lambda i, j: not patio(i, j) and not tunnel(i,j)) + runs(patio):
                h = [low if patio(sub[0], sub[1]) else secs[i]["wall"] for i in sub]
                wu = round(loop[-1].s / 38.4) / loop[-1].s
                us = [loop[i].s * wu if not patio(sub[0], sub[1]) else 0.55 + (loop[i].s - loop[sub[0]].s) / 45.0 for i in sub]
                a.grid("ag_wall", [[(loop[i].x, 0.0, loop[i].z) for i in sub], [(loop[i].x, y, loop[i].z) for i, y in zip(sub, h)]],
                       [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=toward_field)
                if not patio(sub[0], sub[1]):
                    pts = [i for i in sub]
                    top = [(loop[i].x, y, loop[i].z) for i, y in zip(pts, h)]
                    to = [self.at(loop[i], 0.95, secs[i]["wall"] + 0.25) for i in pts]
                    self._rail(a, top, 1.03)
                    a.grid("ag_concrete", [top, to], [[(loop[i].s / 8, 0) for i in pts], [(loop[i].s / 8, 0.15) for i in pts]], facing=up_toward_field)
            break
        # the lower bowl: full, over the north lounge, and behind the sideline patios
        ceil = lambda run: [(secs[i]["ribbon"][0], secs[i]["ribbon"][1]) for i in run]  # noqa: E731
        side = lambda i, j: max(abs(loop[i].z), abs(loop[j].z)) <= 51.
        # Wider stair gaps only on the lower rake. At the south end
        # the two tunnel jambs are not additional flights of stairs.
        original = self.aisles
        width = self.p["crowd"]["aisle"]
        self.p["crowd"]["aisle"] = 1.58
        self.aisles = [round(lp.s,6) for lp in loop if round(lp.s,6) in original
                       and not (lp.z > 60. and abs(lp.x) < 31. and abs(lp.x) > 25.)]
        for i in idx[:-1]:
            if side(i, i+1):
                self._sideline(a, loop, secs, i, patio(i, i+1))
        for run in runs(lambda i, j: not side(i,j) and not tunnel(i,j)):
            self._seats(a, loop, secs, "lower", run, ceiling=ceil(run))
            if all(loop[i].z > 61. for i in run):
                self._rail(a, [self.at(loop[i], *secs[i]["lower"][-1]) for i in run])
            self._stair_rails(a, loop, secs, run, "lower")
        for run in runs(tunnel):
            keep = [secs[i]["lower"] for i in run]
            for i in run:
                pr = secs[i]["lower"]
                if not Z[i]["lounge"]:
                    m_ = [p_ for p_ in pr if p_[1] >= q["lounge"]["front"]]
                    secs[i] = dict(secs[i], lower=m_)
            self._seats(a, loop, secs, "lower", run, ceiling=ceil(run))
            self._rail(a, [self.at(loop[i], *secs[i]["lower"][0]) for i in run])
            for i, pr in zip(run, keep):
                secs[i] = dict(secs[i], lower=pr)
        self.aisles = original
        self.p["crowd"]["aisle"] = width
        for run in runs(lounge):
            lo = q["lounge"]
            self._stretch(a, "LIGHT_ag_concourse", loop, secs, run, lambda s: (lo["depth"] + 3.0, 1.2), lambda s: (lo["depth"] + 3.0, lo["soffit"]), toward_field, u=1 / 14.)
            self._stretch(a, "ag_concrete", loop, secs, run, lambda s: (0.1, 1.2), lambda s: (lo["depth"] + 3.0, 1.2), up)
            self._stretch(a, "ag_concrete", loop, secs, run, lambda s: (lo["depth"], lo["soffit"]), lambda s: (lo["depth"], lo["front"] + 0.35), toward_field, v=(0.1, 0.0))
            self._stretch(a, "ag_dark", loop, secs, run, lambda s: (lo["depth"], lo["soffit"]), lambda s: (lo["depth"] + 3.0, lo["soffit"]), down)
            for i in (run[0], run[-1]):               # the end walls: nothing of the lawn shows past the back wall
                P, R = self.at(loop[i], 0.1, 1.2), self.at(loop[i], lo["depth"] + 3.1, 1.2)
                a.quad("ag_dark", P, R, (R[0], lo["soffit"], R[2]), (P[0], lo["soffit"], P[2]), (0, 1), (1, 1), (1, 0), (0, 0),
                       facing=lambda p, x=P[0]: (-math.copysign(1.0, x), 0.0, 0.0))
            # the Wynn Field Club (CBS, December 2026): a few low rows of fans behind the wall under the ledge, and its name on
            # the back wall at the west end
            for i in run:
                secs[i] = dict(secs[i], field_club=[(1.2 + 1.2 * k, 1.25 + 0.25 * k) for k in range(5)])
            self._seats(a, loop, secs, "field_club", run)
            self._rail(a, [self.at(loop[i], lo["depth"], lo["front"]+0.35) for i in run])
            for i in run[:-1]:
                x, y, z = self.at(loop[i], lo["depth"]+0.2, lo["soffit"])
                a.quad("ag_dark", (x-.14,1.2,z), (x+.14,1.2,z), (x+.14,y,z), (x-.14,y,z),
                       (0,1),(1,1),(1,0),(0,0),facing=toward_field)
            x0, x1 = -25.6, -17.2
            z_ = [float(np.interp(x, *zip(*sorted((p_[0], p_[2]) for p_ in (self.at(loop[i], lo["depth"] + 2.85, 0.0) for i in run))))) for x in (x0, x1)]
            a.quad("LIGHT_ag_tunnel", (x0, 2.62, z_[0]), (x1, 2.62, z_[1]), (x1, 4.72, z_[1]), (x0, 4.72, z_[0]), (0, 0.99), (1, 0.99), (1, 0.51), (0, 0.51), facing=toward_field)
        full = [idx]
        for run in full:
            self._stretch(b, "ag_concrete", loop, secs, run, lambda s: s["lower_walk"][::2], lambda s: s["lower_walk"][1:], up)
            self._stretch(b, "LIGHT_ag_concourse", loop, secs, run, lambda s: s["lower_back"][:2], lambda s: s["lower_back"][::2], toward_field, u=1 / 14.)
            self._stretch(b, "ag_dark", loop, secs, run, lambda s: s["soffit2"][::2], lambda s: s["soffit2"][1:], down)
            self._ribbon(b, loop, secs, run, "ribbon", 0)
            self._stretch(b, "ag_dark", loop, secs, run, lambda s: s["ribbon"][::2],
                          lambda s: s["club" if s["zone"]["ends"] else "suite_a"][0],up_toward_field)
        # the club tier at the ends, the suites along the sides
        white = ("ag_seat_club",) * 3
        for run in runs(lambda i, j: Z[i]["ends"] and Z[j]["ends"]):
            self._seats(b, loop, secs, "club", run, mats=white)
            self._stair_rails(b, loop, secs, run, "club")
            self._stretch(b, "LIGHT_ag_glass", loop, secs, run, lambda s: s["club_back"][:2], lambda s: s["club_back"][::2], toward_field, u=1 / 14.)
        for run in runs(lambda i, j: not (Z[i]["ends"] and Z[j]["ends"])):
            self._seats(b, loop, secs, "suite_a", run, mats=white, crowd=False)
            self._crowd(b, [loop[i] for i in run], [secs[i]["suite_a"][:3] for i in run])
            self._stretch(b, "LIGHT_ag_glass", loop, secs, run, lambda s: s["glass_a"][:2], lambda s: s["glass_a"][::2], toward_field, u=1 / 14.)
            self._stretch(b, "ag_dark", loop, secs, run, lambda s: s["ledge_a"][::2], lambda s: s["ledge_a"][1:], down)
            self._stretch(b, "ag_concrete", loop, secs, run, lambda s: s["slab"][:2], lambda s: s["slab"][::2], toward_field, v=(0.5, 0.0))
            self._stretch(b, "ag_concrete", loop, secs, run, lambda s: s["walk_b"][::2], lambda s: s["walk_b"][1:], up)
            self._seats(b, loop, secs, "suite_b", run, mats=white)
            self._rail(b, [self.at(loop[i], *secs[i]["walk_b"][::2]) for i in run], 0.86)
            self._stretch(b, "LIGHT_ag_glass", loop, secs, run, lambda s: s["glass_b"][:2], lambda s: s["glass_b"][::2], toward_field, u=1 / 14.)
        for i in idx[:-1]:                          # the black wedge where the suites end against the club tier
            if Z[i]["ends"] != Z[i + 1]["ends"]:
                j = i if Z[i]["ends"] else i + 1
                lp, s = loop[j], secs[j]
                other = loop[i + 1 if j == i else i]
                d0, d1 = s["zone"]["dr"] - 0.05, s["glass_b"][0]
                quad = [self.at(lp, d0, 15.5), self.at(lp, d1, 15.5), self.at(lp, d1, 25.6), self.at(lp, d0, 17.6)]
                w = np.array([lp.x - other.x, 0.0, lp.z - other.z])
                b.quad("ag_black", *quad, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, w=w: -w)
                b.quad("ag_black", *[tuple(np.array(v_) + 0.06 * w / math.np_norm(w)) for v_ in quad], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, w=w: w)
        # the upper deck
        has = lambda key: (lambda i, j: key in secs[i] and key in secs[j])  # noqa: E731
        for run in runs(has("up_fascia")):
            self._ribbon(c, loop, secs, run, "up_fascia", 1)
            self._stretch(c, "ag_dark", loop, secs, run, lambda s: s["up_fascia"][::2],
                          lambda s: s["upper"][0],up_toward_field)
            self._stretch(c, "ag_dark", loop, secs, run, lambda s: s["up_soffit"][::2], lambda s: s["up_soffit"][1:], down)
            self._seats(c, loop, secs, "upper", run)
            self._stair_rails(c, loop, secs, run, "upper")
        for run in runs(has("upper2")):
            self._stretch(c, "ag_concrete", loop, secs, run, lambda s: s["upper"][-1], lambda s: s["portal_wall"][:2], up)
            self._stretch(c, "ag_portal_band", loop, secs, run, lambda s: s["portal_wall"][:2], lambda s: s["portal_wall"][::2], toward_field, u=1 / 42.0)
            self._stretch(c, "ag_concrete", loop, secs, run, lambda s: s["portal_walk"][::2], lambda s: s["portal_walk"][1:], up)
            self._seats(c, loop, secs, "upper2", run)
        # Keep the shelf below each display level all the way to the side stand.
        # The tall rear fascia returns along the end of the stair instead of
        # stretching diagonally across the LED face.
        for i in idx[:-1]:
            j = i + 1
            if "upper" not in secs[i] or "upper" not in secs[j]:
                continue
            if ("upper2" in secs[i]) == ("upper2" in secs[j]):
                continue
            tall, low = (i, j) if "upper2" in secs[i] else (j, i)
            lp, s = loop[tall], secs[tall]
            d, y = s["upper"][-1]
            p, v = s["upper2"][-1]
            far = s["rim"][3]
            high = s["rim"][2]
            path = [(d, y), (d+.32, y+1.9), s["upper2"][0], (p, v), (p+0.3, high), (far, high)]
            n = np.array([loop[low].x-lp.x, 0., loop[low].z-lp.z])
            c.grid("ag_dark", [[self.at(lp, a, y) for a,b in path], [self.at(lp, a, b) for a,b in path]],
                   [[(k*0.3, t) for k in range(len(path))] for t in (1.,0.)], facing=lambda p_: n)
            local = list(secs)
            local[tall] = dict(s, rim=(d, y, y+0.1, far))
            run = [i,j]
            self._rear_wall(c, loop, local, run, "upper")
        for run in runs(lambda i, j: "upper" in secs[i] and "upper" in secs[j] and ("upper2" in secs[i]) == ("upper2" in secs[j])):
            tier = "upper2" if "upper2" in secs[run[0]] else "upper"
            self._rear_wall(c, loop, secs, run, tier)
        for i in idx[:-1]:                          # where the upper deck stops beside the lanai: its cut end
            if ("upper" in secs[i]) != ("upper" in secs[i + 1]):
                j, o = (i, i + 1) if "upper" in secs[i] else (i + 1, i)
                lp, s = loop[j], secs[j]
                w = np.array([loop[o].x - lp.x, 0.0, loop[o].z - lp.z])
                far = s["rim"][3]
                c.quad("ag_dark", self.at(lp, s["up_fascia"][0], 25.6), self.at(lp, far, 25.6), self.at(lp, far, s["rim"][2]), self.at(lp, s["up_fascia"][0], 27.1),
                       (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, w=w: w)

    #: where a ribbon starts, in repeats: the upper one ends at the north window's two sides, between two words (12/24)
    RIBBON_START = {"up_fascia": 0.05}

    def _ribbon(self, m, loop, secs, run, key, row):
        """An LED ribbon: one repeat of the strip (512 x 16) is 32 band heights long, cut from the building's own running length."""
        L = self.__dict__.setdefault("_rib", {})
        if key not in L:
            s, acc = 0.0, {0: 0.0}
            for i in range(1, len(loop)):
                a, b = (self.at(loop[k], self.reach(loop[k], "ribbon" if row == 0 else "upper"), 0.0) for k in (i - 1, i))
                s += math.dist(a, b)
                acc[i] = s
            k = max(1, round(s / 40.0)) / s
            L[key] = {i: v * k + self.RIBBON_START.get(key, 0.0) for i, v in acc.items()}
        us = [L[key][i] for i in run]
        a, b = (0.0, 0.5) if row == 0 else (0.5, 1.0)
        m.grid("LIGHT_ag_ribbon", [[self.at(loop[i], secs[i][key][0], secs[i][key][1]) for i in run], [self.at(loop[i], secs[i][key][0], secs[i][key][2]) for i in run]],
               [[(u, b - 0.01) for u in us], [(u, a + 0.01) for u in us]], facing=toward_field)

    def _opening(self, m, base, right, inward, w, h, depth=5.0, screen=1.0):
        """A tunnel mouth: a dark recess ``w`` x ``h`` whose foot is at ``base``, with its lit screen over it."""
        base, r, n = np.array(base, float), np.array(right, float), np.array(inward, float)
        A, B, up_ = base - r * w / 2, base + r * w / 2, np.array([0.0, h, 0.0])
        far = [p - n*depth for p in (A,B)]
        near = [A,B]
        for j in (0,1):
            a,b = near[j],far[j]
            m.quad("ag_dark",a,b,b+up_,a+up_,(0,1),(1,1),(1,0),(0,0),facing=lambda p:r*(1-2*j))
        m.grid("ag_black",[near,far,far+up_,near+up_],
               [[(0,v),(1,v)] for v in (0,1,2,3)],facing=lambda p:n)
        if screen:
            o = n * 0.37
            m.quad("LIGHT_ag_tunnel", A + up_ + o, B + up_ + o, B + up_ + o + [0, screen, 0], A + up_ + o + [0, screen, 0], (0, 0.49), (1, 0.49), (1, 0), (0, 0),
                   facing=lambda p_: n)

    def _corner_tunnels(self, loop):
        """The four corner tunnels between the sideline bowls and the end wall, the lounge's end walls, the play clocks' boxes."""
        m = self.meshes.setdefault("ag_tunnels", Mesh("ag_tunnels"))
        self.play_clocks = {}
        for sz, z, y in ((1, 61.9, 4.0), (-1, -60.9, 3.3)):
            c = np.array([0.0, y, z])
            m.box("ag_black", c, ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)), (1.25, 0.95, 0.25), uvscale=0.1)
            self.play_clocks[sz] = c
            m.quad("ag_dark",(-1.25,y-.95,z),(1.25,y-.95,z),(1.25,y-1.25,z),(-1.25,y-1.25,z),
                   (0,0),(1,0),(1,1),(0,1),facing=toward_field)
        for sx in (1, -1):
            for sz, ze in ((1, 61.7), (-1, 60.6)):
                n = np.array([-.35*sx, 0., -.94*sz])
                r = np.array([-n[2], 0., n[0]])
                front = np.array([29.4*sx, 4.3, (ze-.55)*sz]) + n*.25
                ends, sills = [], []
                for sign in (-1, 1):
                    a = front + r*sign*1.95
                    inner = sx*sz*sign < 0
                    target = 27.2 if inner else 30.35
                    i = min(range(len(loop)), key=lambda k: abs(loop[k].x-sx*target)+abs(loop[k].z-sz*ze))
                    lp, sec = loop[i], self.secs[i]
                    # Follow the actual seat cut on both sides, including the
                    # step up to the lounge at the north end.
                    rows = sec["lower"]
                    k = next(j for j,t in enumerate(rows) if t[1] >= self.Q["lounge"]["front"])
                    edge = [(lp.x,sec["wall"],lp.z),self.at(lp,.95,sec["wall"]+.25)]
                    edge.append(self.at(lp,*rows[k]))
                    b = np.array(edge[-1])
                    inset = -r * sign * .14
                    sill = np.array([lp.x, 0., lp.z])
                    sills.append(sill)
                    jamb = sill + inset - n*.32 + [0.,.06,0.]
                    toe = np.array([b[0], .06, b[2]]) + inset
                    rear = toe - n*4.6
                    ceiling = np.array([0.,4.24,0.])
                    m.grid("ag_dark",[[jamb,toe,rear],[jamb+ceiling,toe+ceiling,rear+ceiling]],
                           [[(u,v) for u in (0,1,2)] for v in (1,0)], facing=lambda p: -r*sign)
                    # Close the cheek along the underside of the sign. The
                    # roof and front reveal share this same three-edge seam.
                    cap = a+[0.,1.,0.]
                    m.quad("ag_concrete",edge[0],edge[1],b,cap,
                           (0,1),(.2,.9),(1,0),(0,0),facing=lambda p: r*sign)
                    m.quad("ag_concrete",sill,jamb,jamb+ceiling,edge[0],
                           (0,1),(.1,1),(.1,0),(0,0),facing=toward_field)
                    m.quad("ag_concrete",edge[0],jamb+ceiling,a,cap,
                           (0,1),(.1,.5),(.2,.5),(.2,0),facing=toward_field)
                    if inner and sz < 0:
                        m.quad("ag_dark",edge[1],b,(b[0],1.2,b[2]),(lp.x,1.2,lp.z),
                               (0,0),(1,0),(1,1),(0,1),facing=lambda p: r*sign)
                    ends.append((jamb,toe,rear,rear+ceiling,toe+ceiling,jamb+ceiling,a,b))
                A,B,C,D,E,F,G,H = list(zip(*ends))
                m.grid("ag_dark",[sills,A,B,C],[[(0,v),(1,v)] for v in (-.1,0,1,2)],facing=up)
                m.grid("ag_black",[C,D],[[(0,v),(1,v)] for v in (1,0)],facing=toward_field)
                m.grid("ag_dark",[D,E,F,G],[[(0,v),(1,v)] for v in (0,1,2,2.1)],facing=down)
                cap = [p+[0.,1.,0.] for p in G]
                m.grid("LIGHT_ag_tunnel",[G,cap],[[(1,v),(0,v)] for v in (.49,0)],facing=toward_field)
                m.grid("ag_concrete",[cap,H],[[(0,v),(1,v)] for v in (0,1)],facing=up)

    def _side_tunnels(self, loop, secs):
        """The patios beside each bench area: a low front, dark concrete underfoot, black side and back walls and the lit tunnel mouth."""
        q = self.Q["patio"]
        m = self.meshes["ag_tunnels"]
        for sx in (1, -1):
            ids = sorted((i for i in range(len(loop) - 1) if secs[i]["zone"]["patio"] and loop[i].nx * sx > 0), key=lambda i: loop[i].z)
            i, j = ids[0], ids[-1]
            a, b = loop[i], loop[j]
            y1 = secs[i]["lower"][9][1]
            d = secs[i]["lower"][9][0]
            fa, fb = self.at(a, 0.0, q["floor"]), self.at(b, 0.0, q["floor"])
            ba, bb = self.at(a, d, q["floor"]), self.at(b, d, q["floor"])
            m.quad("ag_dark", fa, fb, bb, ba, (0, 0), (2, 0), (2, 1), (0, 1), facing=up)
            hi = np.array([0.0, y1 - q["floor"], 0.0])
            n = np.array([-sx, 0.0, 0.0])
            c = (np.array(ba) + np.array(bb)) / 2 + np.array([0., 0., 3.4*sx])
            left,right = c-[0.,0.,3.6], c+[0.,0.,3.6]
            for u,v,h in ((ba,left,0.), (right,bb,0.), (left,right,3.1)):
                u,v = np.array(u),np.array(v)
                m.quad("ag_dark",u+[0.,h,0.],v+[0.,h,0.],v+hi,u+hi,
                       (0,1),(1,1),(1,0),(0,0),facing=lambda p:n)
            for lp, f_, b_, s_, sec in ((a, fa, ba, 1.0, secs[i]), (b, fb, bb, -1.0, secs[j])):
                rows = sec["lower"][:10]
                low = [self.at(lp, p_[0], q["floor"]) for p_ in rows]
                top = [self.at(lp, *p_) for p_ in rows]
                m.grid("ag_black", [[f_]+low[::3], [(lp.x,sec["wall"],lp.z)]+top[::3]], [[(k, 1.0) for k in range(5)], [(k, 0.0) for k in range(5)]], facing=lambda p_, s_=s_: np.array([0.0, 0.0, s_]))
            self._opening(m,c,np.array([0.,0.,sx]),n,7.2,3.1,screen=.9)
            m.grid("ag_dark",[[p+n*d+[0.,3.1,0.] for p in (left,right)] for d in (0.,.37)],
                   [[(0,v),(1,v)] for v in (0,.1)],facing=down)
            m.grid("ag_dark",[[p+n*d+[0.,4.,0.] for p in (left,right)] for d in (0.,.37)],
                   [[(0,v),(1,v)] for v in (0,.1)],facing=up)
            for end,p in enumerate((left,right)):
                m.grid("ag_dark",[[p+n*d+[0.,h,0.] for d in (0.,.37)] for h in (3.1,4.)],
                       [[(0,v),(1,v)] for v in (0,1)],facing=lambda x:np.array([0.,0.,2*end-1.]))
            self._rail(m, [np.array(ba)+hi,np.array(bb)+hi])
            for k in (i,j):
                face = np.array([0.,0.,1. if k == i else -1.])
                self._rail(m, [self.at(loop[k], *row) for row in secs[k]["lower"][:10:3]], face=lambda p: face)

    # -- hung from the roof -------------------------------------------------------------------------------------------
    def _racks(self):
        """The floodlight racks on the dark ring: five long racks in a row at each corner."""
        m = self.meshes.setdefault("ag_lights", Mesh("ag_lights"))
        for sx in (1, -1):
            for sz in (1, -1):
                for x, z in self.Q["racks"]:
                    joint = min(self.roof_rows[self.ring_row], key=lambda p: math.hypot(p[0]-x*sx, p[2]-z*sz))
                    c = np.array([joint[0], self.Q["rack_y"], joint[2]])
                    n = np.array([-c[0], 0.0, -c[2]])
                    n = n / math.np_norm(n)
                    r = np.array([-n[2], 0.0, n[0]])
                    f = n * 0.8 + np.array([0.0, -0.6, 0.0])
                    u_ = n * 0.6 + np.array([0.0, 0.8, 0.0])
                    w, h = r * 4.25, u_ * 1.25
                    m.quad("LIGHT_ag_lights", c - w - h, c + w - h, c + w + h, c - w + h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=f: f)
                    anchor = c+h
                    top = np.array([joint[0], self._net_y, joint[2]])
                    bar = r*.26
                    m.quad("ag_truss", anchor-bar,anchor+bar,top+bar,top-bar,*((.75,.5),)*4,facing=toward_field)
                    self.light_points.append(tuple(c))

    def _roof(self):
        super()._roof()
        # Transmitted daylight on the membrane follows the upward side of the skin.
        skin = self.meshes["ag_roof_under"]
        facets = []
        for strip in skin.groups["ag_roof_under"]:
            for i in strip:
                x, y, z = skin.N[i]
                skin.N[i] = (x, abs(y), z)
            for i in range(len(strip) - 2):
                facets.append([skin.P[j] for j in strip[i:i + 3]])
        self._skin_faces = np.asarray(facets)

    def _ceiling(self, x, z):
        """Terminate each suspension rod on a triangle of the built roof."""
        a, b, c = self._skin_faces.transpose(1, 0, 2)
        u, v = b - a, c - a
        d = u[:, 0] * v[:, 2] - u[:, 2] * v[:, 0]
        dx, dz = x - a[:, 0], z - a[:, 2]
        den = np.where(abs(d) > 1e-8, d, 1.0)
        f = (dx * v[:, 2] - dz * v[:, 0]) / den
        g = (dz * u[:, 0] - dx * u[:, 2]) / den
        i = int(np.flatnonzero((abs(d) > 1e-8) & (f >= -1e-7) & (g >= -1e-7) & (f + g <= 1.0000001))[0])
        return a[i, 1] + f[i] * u[i, 1] + g[i] * v[i, 1]

    _net_y = 59.8

    def _trusses(self):
        """Parallel tension cables fixed to the perimeter chord. Posts rise from their crossings."""
        m = self.meshes.setdefault("ag_trusses", Mesh("ag_trusses"))
        edge = self.roof_rows[self.ring_row]
        xs = self.p["truss"]["along_x"] + [-78., 78., -90., 90.]
        zs = list(range(-108, 109, 12))
        y = self._net_y
        self._cross_spans = {}
        for axis, lines in ((0, xs), (2, zs)):
            for k in lines:
                ends = []
                for a, b in zip(edge, edge[1:]):
                    if min(a[axis], b[axis]) <= k < max(a[axis], b[axis]):
                        f = (k - a[axis]) / (b[axis] - a[axis])
                        ends.append(a[2-axis] + f * (b[2-axis] - a[2-axis]))
                lo, hi = sorted(ends)
                if axis == 2:
                    self._cross_spans[k] = (lo, hi)
                # The run ends just inside the dark ring, whichever way the ring's edge slants there.
                at = (lambda t, o: (k + o, t)) if axis == 0 else (lambda t, o: (t, k + o))
                for step in (.1,) * 15:
                    lo += step if any(self._roof_rho(*at(lo, o)) >= self.p["roof"]["ring_rho"] - 1e-4 for o in (-.11, .11)) else 0.
                    hi -= step if any(self._roof_rho(*at(hi, o)) >= self.p["roof"]["ring_rho"] - 1e-4 for o in (-.11, .11)) else 0.
                # A shallow diagonal section shows both from below and across the bowl.
                a, b = ((k, y, t) if axis == 0 else (t, y, k) for t in (lo, hi))
                h = np.array([0.105 if axis == 0 else 0, 0.085, 0.105 if axis == 2 else 0])
                m.quad("ag_truss", a-h, b-h, b+h, a+h, *((0.5, 0.5),)*4, facing=down)
                if axis == 0:
                    for z in zs:
                        if lo < z < hi:
                            p = np.array([k, y, z])
                            r = np.array([z, 0., -k]) * (0.155 / math.hypot(k, z))
                            ends = [(x, self._ceiling(x, a), a) for x, _, a in (p+r, p-r)]
                            m.quad("ag_truss", p-r, p+r, *ends, *((0.25, 0.5),)*4, facing=toward_field)

    def _edge_truss(self):
        m = self.meshes.setdefault("ag_edge", Mesh("ag_edge"))
        top = self.roof_rows[self.ring_row]
        u = [float(i) for i in range(len(top))]
        m.grid("ag_edge_truss", [[(x, self._net_y - 0.12, z) for x, y, z in top], top],
               [[(t, v) for t in u] for v in (.99, .025)], facing=toward_field)

    def _arrays(self):
        """J-shaped cabinets. The upper clevis hangs directly on a transverse cable."""
        m = self.meshes.setdefault("ag_speakers", Mesh("ag_speakers"))
        for sx in (1., -1.):
            for sz in (1., -1.):
                for x, z in self.Q["arrays"]:
                    c = np.array([x*sx, self.Q["array_y"], z*sz])
                    n = np.array([-sx, 0., 0.]) if x >= 30 else np.array([0., 0., -sz])
                    if z >= 90.:
                        n = np.array([0.,0.,-sz])
                    r = np.array([-n[2], 0., n[0]])
                    # Shared corners join the grille, cheeks and rear of each cabinet.
                    rings = []
                    for j, t in enumerate((0., .32, .70, 1.12, 1.54)):
                        row = []
                        for u, (a, rad) in enumerate(((-1.,3.), (1.,3.), (1.,4.15), (-1.,4.15), (-1.,3.))):
                            p = c + n*(3.55-rad*math.cos(t)) + r*a - [0.,rad*math.sin(t),0.]
                            normal = (n*math.cos(t)+[0.,math.sin(t),0.]) * (1. if rad < 4. else -1.)
                            row.append(m.v(p, (u*.25,j*.25), (normal+r*a)/math.sqrt(2.)))
                        rings.append(row)
                    for a,b in zip(rings,rings[1:]):
                        m.strip("ag_array", [i for pair in zip(b,a) for i in pair])
                    m.strip("ag_array", [rings[0][i] for i in (0,3,1,2)])
                    m.strip("ag_array", [rings[-1][i] for i in (0,1,3,2)])
                    lo, hi = self._cross_spans[c[2]]
                    if not lo < c[0] < hi:
                        raise ValueError("Speaker outside the cable span")
                    head = np.array([c[0], self._net_y, c[2]])
                    # Splayed hanger seated on the top plate, clamped to
                    # the horizontal run. The entire clamp lies on the cable.
                    bar = np.array([.17,0.,0.])
                    shoe = np.array([.48,0.,-.38*sx*sz])
                    m.quad("ag_truss", c-shoe,c+shoe,head+bar,head-bar,*((.25,.5),)*4,facing=toward_field)

    # -- the lanai ----------------------------------------------------------------------------------------------------
    def _lanai(self, loop, secs):
        q, m = self.Q, self.meshes.setdefault("ag_lanai", Mesh("ag_lanai"))
        g, deck = q["glass"], q["deck_y"]
        arc = [(float(x), g["z"] - 1.5 * (1.0 - (x / g["x"]) * (x / g["x"]))) for x in np.linspace(-g["x"], g["x"], 9)]
        inward = lambda p_: np.array([0.0, 0.0, 1.0])  # noqa: E731
        outward = lambda p_: np.array([0.0, 0.0, -1.0])  # noqa: E731
        u = [(x + g["x"]) / (2 * g["x"]) for x, _z in arc]
        ym = deck + SKYLINE_LIT * (g["top"] - deck)
        m.grid("LIGHT_ag_skyline", [[(x, y, z) for x, z in arc] for y in (deck, ym, g["top"])],
               [[(t, v) for t in u] for v in (1.0, 1.0 - SKYLINE_LIT, 0.0)], facing=inward)
        out = self.lanai_arc(9)
        m.grid("LIGHT_ag_glass_out", [[(x, deck - 2.0, z - 0.3) for x, z in out], [(x, g["top"] + 2.0, z - 0.3) for x, z in out]],
               [[(t * 10, 1.0) for t in u], [(t * 10, 0.0) for t in u]], facing=outward)
        # the black header over the glass, up to the ring, and the black jambs beside it out to the big boards
        top = 57.5
        m.grid("ag_dark", [[(x, g["top"], z + 0.3) for x, z in arc], [(x, top, z + 6.0) for x, z in arc]], [[(t * 8, 1.0) for t in u], [(t * 8, 0.0) for t in u]], facing=inward)
        # the deck
        front = [(x, deck, -100.5 + 11.0 * (x / 47.6) * (x / 47.6)) for x, _z in arc]
        m.grid("ag_concrete", [front, [(x, deck, z) for x, z in arc]], [[(t * 10, 0.0) for t in u], [(t * 10, 3.0) for t in u]], facing=up)
        # each side: the louvred wing with its sloped inner edge, the jamb beside the glass, the sponsor panel
        w = q["wing"]
        for s in (-1.0, 1.0):
            z = w["z"] - 1.0
            pts = [(s * w["foot"], deck, z), (s * w["knee"], w["top"], z), (s * w["end"], w["top"], z), (s * w["end"], deck, z)]
            m.quad("ag_louver", *pts, (0.0, 2.0), (0.8, 0.0), (3.2, 0.0), (3.2, 2.0), facing=inward)
            for (ax, ay), (bx, by) in (((w["foot"] - 1.2, deck), (w["knee"] - 0.6, w["top"] + 0.7)), ((w["knee"] - 0.6, w["top"] + 0.7), (w["end"], w["top"] + 0.7))):
                m.quad("ag_black", (s * ax, ay, z + 0.15), (s * bx, by, z + 0.15), (s * (bx + (1.2 if ay < by else 0.0)), by - 0.7, z + 0.15), (s * (ax + 1.2), ay - (0.0 if ay < by else 0.7), z + 0.15),
                       (0, 0), (1, 0), (1, 1), (0, 1), facing=inward)
            # Curved reveal between the high glazing and the angled video walls.
            jx0 = q["north"]["x"] - 13.4
            outline = [(48.9, 33.), (47., 39.), (45.6, 42.), (43., 44.4), (39., 45.6)]
            m.grid("ag_dark", [[(s*x, y, -114.) for x, y in outline],
                               [(s*jx0, y, -114.) for x, y in outline]],
                   [[(u, j/4.) for j in range(5)] for u in (0.,1.)], facing=inward)
            m.quad("ag_dark", (s*39.,45.6,-114.), (s*jx0,45.6,-114.), (s*jx0,53.,-114.), (s*39.,53.,-114.),
                   (0,1),(1,1),(1,0),(0,0),facing=inward)
            m.quad("ag_dark", (s*47.6,deck,g["z"]), (s*jx0,deck,g["z"]), (s*jx0,top,g["z"]), (s*47.6,top,g["z"]),
                   (0,1),(1,1),(1,0),(0,0),facing=inward)
            m.quad("ag_dark", (s * jx0, deck, -110.6), (s * jx0, deck, g["z"]), (s * jx0, 57.0, g["z"]), (s * jx0, 57.0, -110.6), (0, 1), (2, 1), (2, 0), (0, 0),
                   facing=lambda p_, s=s: np.array([-s, 0.0, 0.0]))
            m.quad("ag_dark", (s * jx0, deck, -110.6), (s * 79.0, deck, -84.0), (s * 79.0, 57.0, -84.0), (s * jx0, 57.0, -110.6), (0, 1), (2, 1), (2, 0), (0, 0),
                   facing=lambda p_, s=s: np.array([-s * 0.65, 0.0, 0.75]))
            b = q["side_panel"]
            x0, x1 = (b["x"] - b["w"] / 2) * s, (b["x"] + b["w"] / 2) * s
            x0, x1 = min(x0, x1), max(x0, x1)
            v0, v1 = (0.0, 0.5) if s < 0 else (0.5, 1.0)
            m.quad("ag_lanai_signs", (x0, b["y"], -111.0), (x1, b["y"], -111.0), (x1, b["y"] + b["h"], -111.0), (x0, b["y"] + b["h"], -111.0), (0.0, v1), (0.25, v1), (0.25, v0), (0.0, v0), facing=inward)
            c = q["small"]
            sx0, sx1 = c["x"] * s - 5.2, c["x"] * s + 5.2
            m.quad("ag_lanai_signs", (sx0, w["top"] + 0.7, c["z"]), (sx1, w["top"] + 0.7, c["z"]), (sx1, w["top"] + 5.4, c["z"]), (sx0, w["top"] + 5.4, c["z"]), (0.25, v1), (0.75, v1), (0.75, v0), (0.25, v0), facing=inward)
        # the name with its sun, in front of the header, and the two flags
        n = q["name"]
        m.quad("ag_letters", (n["x0"], n["y"], n["z"]), (n["x1"], n["y"], n["z"]), (n["x1"], n["y"] + n["h"], n["z"]), (n["x0"], n["y"] + n["h"], n["z"]), (0, 1), (1, 1), (1, 0), (0, 0), facing=inward)
        for (x, key), v0 in zip(q["flags"], (0.0, 0.5)):
            m.quad("ag_lanai_signs", (x - 2.0, 44.7, -113.8), (x + 2.0, 44.7, -113.8), (x + 2.0, 52.2, -113.8), (x - 2.0, 52.2, -113.8), (0.75, v0 + 0.5), (1.0, v0 + 0.5), (1.0, v0), (0.75, v0), facing=inward)
        # the raised stage at the deck's front with the club's shield
        m.box("ag_black", np.array([4.0, deck - 1.0, -101.6]), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)), (13.0, 1.2, 1.0), uvscale=0.1)
        m.quad("ag_lanai_signs", (6.2, deck - 2.1, -100.5), (8.4, deck - 2.1, -100.5), (8.4, deck + 0.1, -100.5), (6.2, deck + 0.1, -100.5), (0.03, 0.93), (0.22, 0.93), (0.22, 0.56), (0.03, 0.56), facing=inward)
        self._rail(m, front)
        self.lanai = dict(x0=-g["x"], x1=g["x"], z=g["z"], y0=deck, y1=g["top"], header=top, roof=top, arc=arc)

    def _torch(self, loop, secs):
        """The Al Davis memorial torch: a dark metal stem that widens into a head cut off at a slant, its oval mouth toward the field."""
        t, m = self.Q["torch"], self.meshes.setdefault("ag_torch", Mesh("ag_torch"))
        cz, n = t["z"], 12
        rows = []
        for f, r, slant in ((0.0, t["stem"] * 1.06, 0.0), (0.42, t["stem"], 0.0), (0.56, t["stem"] * 1.18, 0.0), (0.72, t["head"], 0.0), (1.0, t["head"] * 0.86, 1.0)):
            ring = []
            for j in range(n + 1):
                a = 2 * math.pi * j / n
                y = t["base"] + f * (t["top"] - t["base"])
                if slant:
                    y -= (1.0 + math.sin(a)) / 2.0 * 8.6           # low toward the field, high at the back
                    y = max(y, t["base"] + 0.47 * (t["top"] - t["base"]))
                elif f > 0.5:
                    y = min(y, t["top"] - (1.0 + math.sin(a)) / 2.0 * 8.6 - 0.4) if math.sin(a) > -0.2 else y
                ring.append((r * math.cos(a), y, cz + r * math.sin(a)))
            rows.append(ring)
        uv = [[(j / n * 2.0, v) for j in range(n + 1)] for v in (1.0, 0.6, 0.45, 0.3, 0.0)]
        m.grid("ag_torch", rows, uv, facing=lambda p_: np.array([p_[0], 0.0, p_[2] - cz]))
        lip = rows[-1][:-1]
        mid = np.mean(np.array(lip), axis=0) + np.array([0.0, -1.3, -0.5])
        c0 = m.v(tuple(mid), (0.5, 0.5), (0.0, 0.4, 0.9))
        ys = [p_[1] for p_ in lip]
        ids = [m.v(p_, (0.5 + 0.5 * p_[0] / (t["head"] * 0.86), 1.0 - (p_[1] - min(ys)) / (max(ys) - min(ys))), (0.0, 0.4, 0.9)) for p_ in lip]
        for i in range(n):
            m.strip("LIGHT_ag_flame", [c0, ids[(i + 1) % n], ids[i]])
        # Circular counter and a rolled metal edge around the oblique mouth.
        base = t["base"]
        angles = [math.pi*2*j/n for j in range(n+1)]
        m.grid("ag_torch", [[(r*math.cos(a), base+h, cz+r*math.sin(a)) for a in angles]
                            for r,h in ((4.5,0.), (4.5,1.), (2.15,1.))],
               [[(j/3.,v) for j in range(n+1)] for v in (1.,.7,.55)], facing=lambda p: np.array([p[0],1.,p[2]-cz]))
        m.grid("ag_torch", [rows[-1], [(x*.91, y, cz+(z-cz)*.91) for x,y,z in rows[-1]]],
               [[(j/3.,v) for j in range(n+1)] for v in (.1,.3)], facing=lambda p: np.array([0.,1.,1.]))
        self.torch_top = t["top"]

    # -- the boards ---------------------------------------------------------------------------------------------------
    def _boards(self, loop, secs):
        q = self.p["boards"]
        m = self.meshes.setdefault("ag_boards", Mesh("ag_boards"))
        self.markers["jumbo"], self.board_frames = [], []
        zc, H, y0 = q["south_z"], q["south_h"], q["south_bottom"]
        face = np.array([0.0, 0.0, -1.0])
        self._board(m, np.array([0.0, y0, zc]), face, q["south_w"], H, feed=q["feed"], frames=self.board_frames)
        z = zc - 0.7
        w, h = 32.0, 6.8
        m.quad("ag_letters", (w / 2, y0 + H + 0.2, z), (-w / 2, y0 + H + 0.2, z), (-w / 2, y0 + H + 0.2 + h, z), (w / 2, y0 + H + 0.2 + h, z), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: face)
        W = q["south_w"] / 2 + 0.6
        for s in (-1., 1.):
            self._cheek(m, np.array([s*W, y0, zc-1.3]), np.array([s,0.,0.]), face, H, 10.)
        for b in self.board_specs()[1:]:
            (cx, cz), (fx, fz) = b["c"], b["face"]
            f = np.array([fx, 0.0, fz])
            c = np.array([cx, q["north_bottom"], cz]) - f * (q["depth"] / 2 + 0.05)
            self._board(m, c, f, q["north_w"], q["north_h"])
            r = np.cross(-f, (0.0, 1.0, 0.0)); r = r / math.np_norm(r)
            e, hh = q["north_w"] / 2 + 0.6, q["north_h"]
            for s in (-1.0, 1.0):
                A = c + r * s * e
                self._cheek(m, A + f*1.3, r*s, f, hh, 5.5)
        self._lanai_boards(m)

    def _cheek(self, m, root, side, face, h, width):
        # The fluted grille flares into a rolled black surround at its upper end.
        curve = [(0.,0.1), (0.12,0.28), (0.51,0.46), (0.74,0.63), (0.86,0.8), (0.94,1.)]
        lines = []
        for j in range(3):
            row = []
            for t, k in curve:
                a = (0., k*width, k*width+1.15)[j]
                slope = 0.50 if width > 8. else -0.17
                row.append(root + side*a + [0., h*t, 0.] + face*a*slope)
            lines.append(row)
        for j, mat in enumerate(("ag_cheek", "ag_black")):
            m.grid(mat, lines[j:j+2], [[(u, 3.0*t) for t,k in curve] for u in (0.,1.)], facing=lambda p: face)

    def _lanai_boards(self, m):
        c = self.Q["small"]
        for s in (-1.0, 1.0):
            self._board(m, np.array([c["x"] * s, c["y"], c["z"] - 1.5]), np.array([0.0, 0.0, 1.0]), c["w"], c["h"], marker=False)

    # -- outside --------------------------------------------------------------------------------------------------------
    #: how the black shell leans: (height over the plaza, share of the roof outline); from the photographs from I-15 and the north
    LEAN = ((0.0, 0.915), (9.0, 0.925), (10.0, 0.945), (28.0, 0.968), (44.0, 0.99), (54.0, 1.0), (60.0, 0.985), (63.5, 0.95))

    def shell(self, x, z, h):
        k = float(np.interp(h, [a for a, _b in self.LEAN], [b for _a, b in self.LEAN]))
        return (x * k, GRADE + h, z * k)

    def _facade(self):
        """The black shell: a glass foot, walls that lean out to a rounded shoulder; the white light line that swings between a high run
        over each face and a low one between them; the video wall on the I-15 side; the glass of the lanai to the north."""
        ring, _pos = self.facade_ring(72)
        R = list(ring) + [ring[0]]
        L = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(R[:-1], R[1:])])])
        m = self.meshes.setdefault("ag_facade", Mesh("ag_facade"))
        out = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        hs = (10.0, 28.0, 46.0, 54.0, 60.0, 63.5)
        us = [round(L[-1] / 24.0) * s / L[-1] for s in L]
        glass = lambda j: R[j][1] < 0 and abs(R[j][0]) <= self.Q["glass"]["x"] * 1.05  # noqa: E731
        m.grid("LIGHT_ag_foot", [[self.shell(x, z, h) for x, z in R] for h in (-0.5, 9.0)], [[(u * 3, v) for u in us] for v in (1.0, 0.0)], facing=out)
        m.grid("ag_facade", [[self.shell(x, z, 9.0) for x, z in R], [self.shell(x, z, 10.0) for x, z in R]], [[(u, 1.0) for u in us], [(u, 0.95) for u in us]], facing=lambda p_: np.array([p_[0], -40.0, p_[2]]))
        # Join the curved shoulder to the coarser exterior roof polygon.
        wall = [[self.shell(x, z, h) for x, z in R] for h in hs]
        tex = [[(u, 1.0 - h / 64.0) for u in us] for h in hs]
        edge = np.asarray(self._roof_edge)
        span = np.linspace(0.,len(edge)-1,len(R))
        wall.append(np.stack([np.interp(span,np.arange(len(edge)),col) for col in edge.T],axis=1))
        tex.append([(u,0.) for u in us])
        m.grid("ag_facade",wall,tex,facing=out)
        la = self.lanai
        idx = [j for j in range(len(R)) if glass(j)]
        run = sorted((R[j] for j in idx), key=lambda p_: p_[0])
        run = [(x, z) for k, (x, z) in enumerate(run) if k == 0 or x - run[k - 1][0] > 0.01]
        self.meshes["ag_lanai"].groups.pop("LIGHT_ag_glass_out", None)
        gh = (17.0, 40.0)
        m.grid("LIGHT_ag_glass_out", [[tuple(np.array(self.shell(x, z, h)) + [0, 0, -0.5]) for x, z in run] for h in gh], [[((run[-1][0] - x) / (run[-1][0] - run[0][0]), v) for x, _z in run] for v in (1.0, 0.0)],
               facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        # the light line
        N = 144
        ring2, _p = self.facade_ring(N)
        lit = [[], [], []]
        for j in range(N + 1):
            x, z = ring2[j % N]
            a = abs(math.degrees(math.atan2(z, x)))                           # 0 toward I-15, 90 at the ends, 180 west
            a = min(max((min(a, abs(a - 90.0), abs(a - 180.0)) - 20.0) / 18.0, 0.0), 1.0)
            h = 50.0 - 37.5 * a * a * (3.0 - 2.0 * a)
            for row, dh in zip(lit, (0.0, 0.75, 7.4)):
                p_ = np.array(self.shell(x, z, min(h + dh, 54.)))
                row.append(tuple(p_ + np.array([x, 0.0, z]) / math.hypot(x, z) * 0.48))
        S = [i / 2.0 for i in range(N + 1)]
        m.grid("LIGHT_ag_lines", lit[:2], [[(s, 1.0) for s in S], [(s, 0.0) for s in S]], facing=out)
        m.grid("ag_facade", lit[1:], [[(s, v) for s in S] for v in (0.14, 0.02)], facing=out)
        low = [[tuple(np.array(self.shell(x, z, h)) + np.array([x, 0.0, z]) / math.hypot(x, z) * 0.3) for x, z in R] for h in (10.2, 10.9)]
        m.grid("LIGHT_ag_lines", low, [[(u * 4, v) for u in us] for v in (1.0, 0.0)], facing=out)
        # the shorter lines: a straight one over each low run, and north of the building the one that waves under the big window
        def line(pts, d=0.4):
            rows = [[tuple(np.array(self.shell(x, z, h + dh)) + np.array([x, 0.0, z]) / math.hypot(x, z) * d) for x, z, h in pts] for dh in (0.0, 0.7)]
            us_ = [float(k) for k in range(len(pts))]
            m.grid("LIGHT_ag_lines", rows, [[(u, 1.0) for u in us_], [(u, 0.0) for u in us_]], facing=out)
        for c in (45.0, 135.0, 225.0, 315.0):
            line([(x, z, 55.5) for x, z in ring2 if abs((math.degrees(math.atan2(z, x)) - c + 180.0) % 360.0 - 180.0) < 13.0])
        north = sorted((p_ for p_ in ring2 if p_[1] < 0 and abs(p_[0]) < 64.0), key=lambda p_: -p_[0])
        line([(x, z, float(np.interp(-x, (-64.0, -52.0, -36.0, -20.0, -8.0, 44.0, 62.0), (11.2, 12.0, 19.0, 18.4, 15.6, 15.6, 11.2)))) for x, z in north], 1.1)
        # the video wall, and the names
        sg = self.meshes.setdefault("ag_signs", Mesh("ag_signs"))
        E = sorted((p_ for p_ in ring2 if p_[0] > 0 and abs(p_[1]) < 62.0), key=lambda p_: -p_[1])
        zs = [z for _x, z in E]
        lens = [math.sqrt(max(0.0, 1.0 - math.pow(z / 62.5, 4))) for z in zs]
        off = lambda q_, d=0.6: (q_[0] + d, q_[1], q_[2])  # noqa: E731
        t = [(zs[0] - z) / (zs[0] - zs[-1]) for z in zs]
        sg.grid("LIGHT_ag_mesh", [[off(self.shell(x, z, 13.0)) for x, z in E], [off(self.shell(x, z, 13.0 + 23.0 * k)) for (x, z), k in zip(E, lens)]],
                [[(v, 1.0) for v in t], [(v, 0.0) for v in t]], facing=lambda p_: np.array([1.0, 0.0, 0.0]))
        line([(x, z, 15.0 + 23.0 * k) for (x, z), k in zip(E, lens)])                      # the line that arches over it

        def name(axis, sgn, w, h0, h1, at=0.0):
            side = 1 if axis == 0 else 0
            P_ = sorted((p_ for p_ in ring2 if p_[axis] * sgn > 0 and abs(p_[side]) < 75.0), key=lambda p_: p_[side])
            ks = np.linspace(-0.5, 0.5, 5)
            rows = [[], []]
            for k in ks:
                s_ = at + k * w * (-sgn if axis == 0 else sgn)
                o = float(np.interp(s_, [p_[side] for p_ in P_], [p_[axis] for p_ in P_]))
                x, z = (o, s_) if axis == 0 else (s_, o)
                for row, h in zip(rows, (h0, h1)):
                    q_ = np.array(self.shell(x, z, h))
                    q_[0 if axis == 0 else 2] += 1.1 * sgn
                    row.append(tuple(q_))
            f = np.array([sgn, 0.0, 0.0]) if axis == 0 else np.array([0.0, 0.0, sgn])
            sg.grid("ag_letters", rows, [[(k + 0.5, 1.0) for k in ks], [(k + 0.5, 0.0) for k in ks]], facing=lambda p_, f=f: f)
        name(0, 1.0, 46.0, 37.0, 47.0)
        name(1, 1.0, 46.0, 35.0, 45.0)
        name(1, -1.0, 30.0, 11.2, 17.4, 27.0)

        def along(angle, w, n):
            """``n`` outline points over ``w`` metres centred on ``angle`` (degrees), left to right as read from outside."""
            ang = [math.degrees(math.atan2(z, x)) % 360.0 for x, z in ring2]
            mid = min(range(N), key=lambda j: abs((ang[j] - angle + 180.0) % 360.0 - 180.0))
            pts = [ring2[(mid + j) % N] for j in range(-30, 31)]
            if (math.degrees(math.atan2(pts[-1][1], pts[-1][0])) - angle + 180.0) % 360.0 - 180.0 > 0:
                pts = pts[::-1]
            run_ = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(pts[:-1], pts[1:])])])
            at_ = run_[30] + np.linspace(-0.5, 0.5, n) * w
            return list(zip(np.interp(at_, run_, [p_[0] for p_ in pts]), np.interp(at_, run_, [p_[1] for p_ in pts])))
        # the aerials of 2024 and October 2026: the name with its sun lies on the grey rim twice, along the east and the west
        # side, read from outside; the small white greeting stands over the south-west doors
        rl, q = self.p["roof_name"], self.p["roof"]
        split = 1.0 - q["ring_rho"]
        for angle in (0.0, 180.0):
            rim, rows, vs = along(angle, rl["w"], 9), [], []
            for f in (rl["outer"], split, rl["inner"]):
                k = max(0.0, (f - split) / (self.rim_f - split))       # the rim's own facets: flat, then rising to the ETFE
                rows.append([(x * (1 - f), self.rim_y[0] + (self.rim_y[1] - self.rim_y[0]) * k + 0.35, z * (1 - f * 0.985)) for x, z in rim])
                vs.append(rl["v"][1] + (rl["v"][0] - rl["v"][1]) * (f - rl["outer"]) / (rl["inner"] - rl["outer"]))
            sg.grid("ag_rim_letters", rows, [[(c / 8.0, v) for c in range(9)] for v in vs], facing=up)
        gr = self.p["greeting"]
        door = along(gr["angle"], gr["w"], 3)
        sg.grid("ag_door_letters", [[tuple(np.array(self.shell(x, z, h)) + np.array([x, 0.0, z]) / math.hypot(x, z) * 0.9) for x, z in door]
                                    for h in (gr["y"], gr["y"] + gr["h"])],
                [[(k / 2.0, v) for k in range(3)] for v in (1.0, 0.0)], facing=out)


def build(venue=VENUE, params=None):
    return AllegiantStadium(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_")
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "ag_rail": ("ag_rail", CLASS_ALPHA), "ag_array": ("ag_array", CLASS_OPAQUE),
    "ag_seat_front": ("ag_seat_front", CLASS_OPAQUE), "ag_seat_mid": ("ag_seat_mid", CLASS_OPAQUE),
    "ag_seat_back": ("ag_seat_back", CLASS_OPAQUE), "ag_concrete": ("ag_concrete", CLASS_OPAQUE),
    "ag_wall": ("ag_wall", CLASS_OPAQUE), "LIGHT_ag_ribbon": ("LIGHT_ag_ribbon", CLASS_OPAQUE),
    "LIGHT_ag_glass": ("LIGHT_ag_glass", CLASS_OPAQUE), "LIGHT_ag_concourse": ("LIGHT_ag_concourse", CLASS_OPAQUE),
    "ag_seat_club": ("ag_seat_club", CLASS_OPAQUE), "ag_portal_band": ("ag_portal_band", CLASS_OPAQUE),
    "ag_back_wall": ("ag_back_wall", CLASS_OPAQUE), "ag_louver": ("ag_louver", CLASS_OPAQUE), "ag_cheek": ("ag_louver", CLASS_OPAQUE),
    "ag_lanai_signs": ("ag_lanai_signs", CLASS_ALPHA), "LIGHT_ag_tunnel": ("LIGHT_ag_tunnel", CLASS_OPAQUE),
    "ag_green": ("ag_green", CLASS_OPAQUE), "LIGHT_ag_foot": ("LIGHT_ag_foot", CLASS_OPAQUE),
    "ag_dark": ("ag_dark", CLASS_OPAQUE), "ag_black": ("ag_black", CLASS_OPAQUE),
    "ag_roof_under": ("ag_roof_under", CLASS_OPAQUE), "ag_roof_top": ("ag_roof_top", CLASS_OPAQUE),
    "ag_roof_edge": ("ag_roof_edge", CLASS_OPAQUE), "ag_rim_letters": ("ag_letters", CLASS_ALPHA),
    "ag_door_letters": ("ag_door_letters", CLASS_ALPHA),
    "ag_roof_rim": ("ag_roof_rim", CLASS_OPAQUE), "ag_truss": ("ag_truss", CLASS_ALPHA),
    "LIGHT_ag_lights": ("LIGHT_ag_lights", CLASS_OPAQUE), "LIGHT_ag_lanai": ("LIGHT_ag_lanai", CLASS_ALPHA),
    "LIGHT_ag_skyline": ("LIGHT_ag_skyline", CLASS_OPAQUE),
    "LIGHT_ag_glass_out": ("LIGHT_ag_glass_out", CLASS_OPAQUE),
    "ag_torch": ("ag_torch", CLASS_OPAQUE), "LIGHT_ag_flame": ("LIGHT_ag_flame", CLASS_ALPHA),
    "LIGHT_ag_board_panel": ("LIGHT_ag_board_panel", CLASS_OPAQUE), "ag_letters": ("ag_letters", CLASS_ALPHA),
    "ag_facade": ("ag_facade", CLASS_OPAQUE), "LIGHT_ag_lines": ("LIGHT_ag_lines", CLASS_OPAQUE),
    "LIGHT_ag_mesh": ("LIGHT_ag_mesh", CLASS_OPAQUE),
    "ag_edge_truss": ("ag_edge", CLASS_ALPHA),
    "ag_plaza": ("ag_plaza", CLASS_OPAQUE), "ag_ground": ("ag_ground", CLASS_OPAQUE),
    "ag_asphalt": ("ag_asphalt", CLASS_OPAQUE), "ag_road": ("ag_road", CLASS_OPAQUE),
    "ag_building": ("ag_building", CLASS_OPAQUE), "LIGHT_ag_strip": ("LIGHT_ag_strip", CLASS_OPAQUE),
    "ag_pyramid": ("ag_pyramid", CLASS_OPAQUE), "ag_hills": ("ag_hills", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "ag_seat_front": (212, 206, 196), "ag_seat_mid": (212, 206, 196), "ag_seat_back": (212, 206, 196),
    "crowd": (222, 216, 210), "ag_concrete": (206, 200, 192), "ag_wall": (230, 224, 220),
    "LIGHT_ag_ribbon": (255, 255, 255), "LIGHT_ag_glass": (190, 186, 255), "LIGHT_ag_concourse": (214, 208, 255),
    "ag_seat_club": (212, 206, 196), "ag_portal_band": (212, 206, 196), "ag_back_wall": (206, 200, 190),
    "ag_louver": (150, 146, 137), "ag_cheek": (255, 250, 240), "ag_lanai_signs": (255, 255, 255), "LIGHT_ag_tunnel": (255, 255, 255),
    "ag_green": (214, 206, 196), "LIGHT_ag_foot": (214, 200, 255), "ag_dark": (190, 186, 180), "ag_black": (200, 196, 190),
    "ag_roof_under": (238, 226, 150), "ag_roof_top": (226, 208, 48),
    "ag_roof_edge": (226, 208, 64), "ag_rim_letters": (206, 190, 255), "ag_door_letters": (255, 255, 255), "LIGHT_ag_lights": (255, 255, 255),
    "ag_roof_rim": (200, 196, 150), "ag_truss": (232, 220, 170),
    "LIGHT_ag_lanai": (240, 226, 255), "LIGHT_ag_skyline": (232, 214, 255), "ag_torch": (216, 210, 200), "LIGHT_ag_flame": (255, 255, 255),
    "LIGHT_ag_glass_out": (235, 215, 255),
    "LIGHT_ag_board_panel": (255, 255, 255), "jumbo_tron": (255, 255, 255), "ag_letters": (255, 255, 255),
    "ag_facade": (200, 186, 110), "LIGHT_ag_lines": (240, 230, 255), "LIGHT_ag_mesh": (255, 255, 255),
    "ag_edge_truss": (255, 250, 215),
    "ag_plaza": (226, 206, 120), "ag_ground": (224, 204, 70), "ag_asphalt": (220, 200, 90), "ag_road": (220, 200, 90),
    "ag_building": (220, 200, 100), "LIGHT_ag_strip": (214, 200, 255), "ag_pyramid": (190, 176, 60),
    "ag_hills": (236, 214, 40),
}
#: the sun over Paradise, NV (DESIGN): by day high in the south (bearing 180: game angle 65 degrees, +x and +z), in the
#: afternoon low in the west-south-west (bearing 250: game angle 135 degrees)
SUN = {"d": (0.21, 0.87, 0.45), "a": (-0.62, 0.50, 0.62), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
#: the rain and snow bundles only tint the outside (indoors under the fixed roof; the row's indoor word is 1)
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"LIGHT_ag_foot", "ag_roof_top", "ag_roof_edge", "ag_rim_letters", "ag_facade", "LIGHT_ag_glass_out", "LIGHT_ag_lines", "LIGHT_ag_mesh", "ag_plaza", "ag_ground", "ag_asphalt", "ag_road",
           "ag_building", "LIGHT_ag_strip", "ag_pyramid", "ag_hills"}
#: inside the dome the light is the stadium's own: one level for every surface, whatever the sun outside (AT&T's rule)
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
        out = env.light(mat, P, N, tod, weather, VENUE)
        if mat == "env_far" and weather != "s":         # desert ground: the kit's land use would tint it like a meadow
            g = out[:, :3].astype(float).mean(axis=1)[:, None]
            out[:, :3] = np.clip(0.2 * out[:, :3] + 0.8 * g * np.array([1.05, 0.99, 0.90]), 0, 255).astype(np.uint8)
        return out
    if mat == "jumbo_tron":
        out = np.zeros((len(P), 4), np.uint8)
        out[:, :3] = FEED_VERTEX
        out[:, 3] = 255
        return out
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat == "LIGHT_ag_skyline" and tod == "n":
        # the towers lit, the sky over them dark: the panel's top row (at the glass's top) dims, its lower rows stay lit
        f = np.where(P[:, 1] >= HOUSE["glass"]["top"] - 1e-6, 0.18, 1.0)
        base = 255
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
    if mat == "ag_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    if outside and weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat == "ag_roof_under" and tod == "n":
        # the ETFE at night: the black sky through it, the white steel grid lit from below (DESIGN)
        out[:, 0] = 92; out[:, 1] = 94; out[:, 2] = 104
    if mat == "ag_facade" and tod == "n":
        # the black glass at night: a faint glow from the concourses behind it
        k = np.clip((P[:, 1] - GRADE) / 60.0, 0, 1)
        out[:, 0] = np.clip(58 - 30 * k, 0, 255); out[:, 1] = np.clip(60 - 30 * k, 0, 255); out[:, 2] = np.clip(70 - 30 * k, 0, 255)
    if mat in ("ag_hills", "ag_pyramid") and tod == "n":
        out[:, 0] = 18; out[:, 1] = 20; out[:, 2] = 30
    return out


def _rgba(path):
    return official.rgba(path)


#: textures with their own night drawing: the Strip through the lanai's glass, dark with its windows and signs lit
NIGHT_TEXTURES = ("LIGHT_ag_skyline", "LIGHT_ag_glass_out")


def texture_name(key, tod):
    return key + "_n" if tod == "n" and key in NIGHT_TEXTURES else key


def _textures(venue, tod, weather):
    art = ART_DIR
    keys = list(dict.fromkeys(k for k, _c in MATERIALS.values() if not k.startswith("env_")))   # deterministic order
    out = {key: _rgba(art / f"{texture_name(key, tod)}.png") for key in keys}
    out.update(env.textures(venue, tod, weather))
    out["env_far_dry"] = env._weathered("env_far_dry", np.asarray(_rgba(ART_DIR / "ag_far.png")), weather)     # sand, lots and roofs west of the Strip
    return out


#: the game's digits on the south board's two stat panels (slot spacing, half width, half height, metres) and their height
#: on the panel (a fraction of the board's height)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 0.8, 0.36, 0.64, 0.66


def adjust_digits(shape, sc, model):
    """The score and clock digits onto the south board's two stat panels (the game's own digits: two strips, one per
    panel, in each panel's dark window); the play clocks onto the end walls."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    b = model.board_frames[0]
    strips = [dict(centre=pc + b["face"] * 0.12 + np.array([0.0, b["height"] * DIGIT_Y, 0.0]), right=b["right"])
              for pc in b["panels"]]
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
                wall_z = model.p["loop"]["zs"] if zs > 0 else model.p["loop"]["zn"]
                centre = np.array([-side * 0.9 * zs, 2.7, zs * (wall_z - 0.08)])
                if hasattr(model, "play_clocks"):
                    c = model.play_clocks[zs]
                    centre = c + np.array([-side * 0.52 * zs, 0.0, -0.32 * zs])
                    sm._place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.42, 0.64)
                    continue
                sm._place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.75, 1.1)
            else:
                s_ = strips[n % 2]
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                centre = s_["centre"] + s_["right"] * ((slot - 5) * DIGIT_SLOT)
                sm._place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def nudge_props(shape, limit_x):
    """Move each connected piece of a retail sideline prop whose far edge passes ``limit_x`` (in metres, on the +x side)
    back in along x until it ends there (Allegiant's east apron is narrower than Oakland's: one flat piece of the away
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


def settle_sideline(sc, model):
    """The sideline objects that reach the measured wall stand before it (U.S. Bank's method on this building's wall)."""
    from types import SimpleNamespace
    from . import nfl2k5_usbank_model as um
    ring = [(lp.x, lp.z) for lp in model.loop]
    return um.USBankStadium.settle_sideline(SimpleNamespace(Q={"wall": ring}, SIDELINE_GAP=um.USBankStadium.SIDELINE_GAP, SIDELINE_CLEAR=um.USBankStadium.SIDELINE_CLEAR), sc)


#: the away bench area's pieces end here (metres, +x): one flat piece reached x 51.0 in Oakland (PROVED OFFLINE)
PROP_LIMIT_X = 46.4


def flare_points(model):
    """The four flare markers: over the roof's floodlight ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT
    (300 m) up (u6's lab 5, PROVED IN GAME at SoFi: no flare discs in the flyover, short night shadows under the feet).
    Out of every Allegiant shot too (test: Cameras)."""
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
    """The dry bundle of the same time of day (s20nr.iff -> s20nd.iff)."""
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
    """The Allegiant stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "ag_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "ag_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES) and not s.name.startswith("banners_")]
    for s in sc.shapes:
        if s.name.startswith("sideline_away"):
            nudge_props(s, PROP_LIMIT_X)
    settle_sideline(sc, model)
    sm.club_sideline(sc, filename[:3])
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


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None, interior=None):
    """(bundle bytes, info): the retail bundle with its cityscape collapsed (the surroundings live in the stadium scene),
    its stadium scene replaced by the Allegiant model and its intro cameras rewritten when ``cameras`` gives the shots.
    The stretch from the cityscape to the end of the cameras keeps its length, so the bundle keeps its size. With
    ``interior`` (``interior_reflection``'s decoded cube) the bundle's helmet reflection becomes that cube too, in the
    reflection chunk's own span."""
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
    reflection = None
    if interior is not None:
        r_at, r_span, reflection = reflection_span(out, interior)
        out = out[:r_at] + r_span + out[r_at + len(r_span):]
        sb.require(len(out) == len(retail_bundle), "the reflection changed the bundle's size")
    return out, dict(info, shapes=len(sc.shapes), materials=len(sc.materials), textures=len(sc.textures),
                     markers=len(sc.markers), stretch=[start, end], cityscape=city_info,
                     retail_system=st.system_bytes, retail_video=st.video_bytes,
                     vertices=sum(s.vertex_count for s in sc.shapes), reflection=reflection)


# ------------------------------------------------------------------------------------------------ the helmet reflection

#: The helmet shells' reflection (b81, the pink helmets at Allegiant; the helpers live in nfl2k5_sofi_model, see its
#: REFLECTION notes). Retail s20 is the open-air Oakland Coliseum: its day cubes are a blue-sky panorama and its
#: afternoon cubes a brown sky, which Allegiant's indoor word put on every shell at full weight (red shells read pink,
#: WAS mauve; PROVED IN GAME, and the bound palette read at runtime was s20dd's sky). The nine s20 bundles take SoFi's
#: interior cube, as every retail dome carries one dark interior cube in all nine bundles.
REFLECTION = sm.REFLECTION
INTERIOR_VENUE, INTERIOR_BUNDLE = sm.INTERIOR_VENUE, sm.INTERIOR_BUNDLE
REFLECTION_TARGETS = sm.REFLECTION_TARGETS
CUBE_FACES, CUBE_EDGE, CUBE_FACE_STRIDE = sm.CUBE_FACES, sm.CUBE_EDGE, sm.CUBE_FACE_STRIDE
reflection_chunk = sm.reflection_chunk
interior_reflection = sm.interior_reflection
reflection_span = sm.reflection_span
read_interior = sm.read_interior


# ------------------------------------------------------------------------------------------------ the field

#: The field (natural Bermuda grass on the tray that rolls in for Raiders games, Wikipedia): the retail s20 field is grass
#: already, one flat colour quad between the goal lines. The model paints it mown in 5-yard bands (u runs along the field
#: once the quad's UVs are remapped, in place), the grass outside the field of play, and the Raiders' 2026 end zones and
#: midfield from the league project's art (the u4 LV venue folder), composited over clean grass. The retail s20 field,
#: like s25's, gives each end its own three textures (endzone_N_* at -z, the north end here, endzone_S_* at +z; PROVED
#: OFFLINE from the nine retail fields), so each end's art goes straight onto its own panels.
FIELD_ART = ART_DIR / "field"
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
ENDZONE_TEXTURES = ("endzone_N_L", "endzone_N_M", "endzone_N_R", "endzone_S_L", "endzone_S_M", "endzone_S_R")
TEAM_FIELD = ENDZONE_TEXTURES + ("center_logo", "numbers")


def _weather_look(rgba, weather):
    """Under the closed roof every weather looks dry, like the other domes. (Up to b80 the snow files whitened the end zones.)"""
    return rgba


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
    """{material: RGBA} of the Raiders' field art in a league art root (``<root>/<team dir>/venue`` for prefix s20), or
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
    """The Allegiant field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "ag_grass.png")
    outside = _rgba(FIELD_ART / "ag_grass_outside.png")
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

#: The components each retail s20 intro camera's channel carries (PROVED OFFLINE from the nine retail intro_cameras
#: scenes): camera 1 all five (x and z move); camera 2 no pitch (it plays level; x, z and yaw move); camera 3 no z (it
#: plays on z = 0; yaw moves); camera 4 no x and no z (it rises at midfield: y, pitch and yaw move; it also carries
#: roll); camera 5 all five and roll (x, z, y, yaw and roll move). A component a channel lacks plays as 0 (u6).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"}, {"x", "y", "pitch", "yaw"},
                             {"y", "pitch", "yaw", "roll"}, {"x", "y", "z", "pitch", "yaw", "roll"})

#: DESIGN, pass 1: the Allegiant flyover, one shot per retail camera.
#: 1: outside from the north-east, sliding past the black drum and the lanai with the Strip behind the camera;
#: 2 (level): outside from the south-west at the drum's mid-height, gliding east along the black glass and its lines;
#: 3 (on z = 0): from the east side at midfield, panning from the south board round to the lanai and the torch;
#: 4 (at midfield, rising): a crane over the centre of the field looking north at the lanai and the Strip through it;
#: 5: field level behind the south end zone, drifting north toward the torch and the lanai.
_OUTSIDE = dict(eye=(170.0, 60.0, -380.0), target=(0.0, 30.0, -40.0), fov=36.0, rates=dict(x=-7.0, z=6.0))
_PASS = dict(eye=(-250.0, 34.0, 280.0), target=(0.0, 34.0, 20.0), fov=40.0, rates=dict(x=9.0, z=-3.0, yaw=-0.8))
_PAN = dict(eye=(58.0, 46.0, 0.0), target=(-40.0, 34.0, 110.0), fov=44.0, rates=dict(yaw=-15.0))
_CRANE = dict(eye=(0.0, 10.0, 0.0), target=(0.0, 22.0, -100.0), fov=46.0, rates=dict(y=3.0, pitch=0.8, yaw=1.5))
_FIELD_SOUTH = dict(eye=(8.0, 2.5, 57.5), target=(0.0, 24.0, -120.0), fov=44.0, rates=dict(z=-3.0, yaw=1.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
AG_MOVES = [
    dict(at=4, x=2.5, y=-5, z=5, yaw=2),
    dict(at=4, x=3.5, z=-3.5, yaw=-4),
    None,
    dict(at=4, y=-1.75, yaw=-4),
    dict(at=4, x=-2.5, yaw=4.77),
]
AG_SHOTS = mm.with_moves([_OUTSIDE, _PASS, _PAN, _CRANE, _FIELD_SOUTH], AG_MOVES)


def allegiant_shots():
    out = []
    for s, present in zip(AG_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day[, the interior cube]); the b77
    stretch repair (tools/b77/alg_repair.py) passes the first three and reads only the stretch."""
    name, data, dry, *rest = job
    interior = rest[0] if rest else None
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=allegiant_shots(), dry_bundle=dry,
                             interior=interior)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s20 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s20 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the Allegiant stretch: from the cityscape chunk to the end of the intro cameras."""
    ml = sm._ml()
    scenes = ml.bundle_scenes(bundle)
    cam, _dec = mm._cameras_chunk(bundle)
    return scenes["cityscape"].offset, cam.offset + 32 + cam.stored_size


def build_all(source, *, workers=None, progress=None, names=None):
    """{name: (retail bundle, model bundle, info)} for the nine bundles (or ``names``), compiled in parallel."""
    ml = sm._ml()
    retail = read_retail(source)
    interior = read_interior(source)
    out = {}
    jobs = [(n, retail[n], retail[dry_of(n)], interior) for n in (names or VARIANTS)]
    for name, model, info in ml.run_jobs(_compile, jobs, workers=workers, progress=progress, label="Allegiant Stadium"):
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
    """(field span of the same size, receipt) for one retail bundle: the Allegiant field, graded by Modern colour when its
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
    raise sb.ScneBuildError(f"{name}: the Allegiant field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_allegiant_model_pins/v2"
RECEIPT_SCHEMA = "nfl2k5_allegiant_receipt/v1"
BUILD_CAPTION = "Allegiant Stadium for the Raiders (experimental)"
HELP_TEXT = (
    "The Las Vegas Raiders' Allegiant Stadium, built as a new model for Raiders home games: the charcoal bowl under the "
    "fixed ETFE roof, the lanai's glass wall at the north end with the Strip beyond it and the Al Davis torch in front, "
    "the south end's primary board and the two north boards with the live feed, the black glass drum with its light lines "
    "and the LED mesh toward I-15, the lots, the Strip's towers and the ranges round the valley, and a new pregame flyover "
    "with exterior passes. The field is natural grass mown in 5-yard bands with the 2026 venue art's Raiders end zones and "
    "midfield when that option is on. The row reads Allegiant Stadium, Las Vegas, NV and turns indoor (the roof is fixed: "
    "no rain or snow falls), and helmets reflect a dark domed interior as at SoFi Stadium instead of Oakland's open sky. "
    "The 2026 venue art leaves the Raiders' packages to it. Off in every preset; appearance in "
    "game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "Allegiant Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported Allegiant Stadium pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile the nine stretches from a retail source and pin them (the field depends on the art root
    and the Modern colour settings, so the receipt records it instead)."""
    built = build_all(source, progress=progress)
    bundles = []
    for name in VARIANTS:
        retail, model, info = built[name]
        start, end = stretch(retail)
        r = info["reflection"]
        r_start, r_end = r["offset"], r["offset"] + r["length"]
        sb.require(r_start >= end, f"{name}: the reflection is inside the stretch")
        bundles.append(dict(name=name, size=len(retail), offset=start, length=end - start,
                            retail_sha256=sha(retail[start:end]), model_sha256=sha(model[start:end]),
                            system=info["system"], video=info["video"], scratch=info["scratch"], shapes=info["shapes"],
                            vertices=info["vertices"],
                            reflection=dict(offset=r_start, length=r_end - r_start,
                                            retail_sha256=sha(retail[r_start:r_end]),
                                            model_sha256=sha(model[r_start:r_end]))))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, bundles=bundles, source_note="compiled from the retail archive")
    Path(out_path).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return doc


def _pin(name):
    return next(p for p in model_pins()["bundles"] if p["name"] == name)


def bundle_state(archive, name, *, fan_receipt=None):
    """retail / applied / mixed / foreign for one of the nine bundles: the Allegiant stretch and the helmet
    reflection (mixed when one is the model's and the other retail, as on a disc built before the reflection was
    added)."""
    pin = _pin(name)
    e = _entry(archive, _venue_pins()[name])
    if e.size != pin["size"]:
        return "foreign"
    have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
    from . import nfl2k5_model_fan_art as fans
    if fans.applied(have, pin, fan_receipt) or have == pin["model_sha256"]:
        state = "applied"
    else:
        state = "retail" if have == pin["retail_sha256"] else "foreign"
    r = pin["reflection"]
    have = sha(archive.read(e.virtual_offset + r["offset"], r["length"]))
    reflection = ("applied" if have == r["model_sha256"] else "retail" if have == r["retail_sha256"] else "foreign")
    if "foreign" in (state, reflection):
        return "foreign"
    return state if state == reflection else "mixed"


def receipt_path(source):
    return Path(str(source) + ".allegiant.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported Allegiant Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s20 row."""
    from . import nfl2k5_allegiant_venue as agv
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
    sb.require(state == ("applied" if enabled else "retail"), f"Allegiant Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already Allegiant)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Raiders stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day, the interior cube)."""
    name, retail, current, settings, outer, team, dry, interior = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=allegiant_shots(), dry_bundle=dry,
                               interior=interior)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    r_start, r_end = info["reflection"]["offset"], info["reflection"]["offset"] + info["reflection"]["length"]
    sb.require(current[r_start:r_end] == retail[r_start:r_end], f"{name}: another option wrote the reflection")
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    out[r_start:r_end] = model[r_start:r_end]
    return name, bytes(out), dict(info, field=finfo)


def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s20 to it): the Allegiant field, stadium,
    cameras, collapsed cityscape and helmet reflection (SoFi's interior cube, read from the retail source's s23) of the
    nine bundles, and the s20 row. The retail bundles come from ``retail_source``;
    the image's own bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the
    field is composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour
    still recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Raiders end zones and midfield go onto the
    new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_allegiant_venue as agv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries Allegiant Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"Allegiant Stadium needs retail Raiders packages (found {state})")
    try:
        colour_receipt = colour.read_image_receipt(target)
    except (OSError, ValueError):
        colour_receipt = None
    settings = colour_receipt.get("settings") if colour_receipt else None
    colour_before = sm._colour_states(target, colour_receipt) if colour_receipt else None
    retail = read_retail(retail_source)
    interior = read_interior(retail_source)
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
    jobs = [(n, retail[n], current[n], settings, pins[n]["outer"], team or None, retail[dry_of(n)], interior)
            for n in VARIANTS]
    receipt = dict(schema=RECEIPT_SCHEMA, label=LABEL, runtime_witnessed=False, colour=settings is not None, bundles={},
                   team_art=sorted(team), art_root=str(art_root) if art_root else None)
    new_colour = deepcopy(colour_receipt) if colour_receipt else None
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="Allegiant Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the Allegiant bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"), reflection=info.get("reflection"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = agv.apply_rost(archive)
    if new_colour is not None:
        new_colour["allegiant"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after Allegiant Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"Allegiant Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("Allegiant Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_allegiant_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the Allegiant stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st2-allegiant.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST2_ALLEGIANT_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
