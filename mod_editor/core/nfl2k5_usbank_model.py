"""U.S. Bank Stadium model (experimental): the Minnesota Vikings' U.S. Bank Stadium (Minneapolis, opened 2016; HKS) built
from scratch as the stadium scene of venue record s15 (retail H. H. H. Metrodome), all nine bundles (day, afternoon,
night; dry, rain, snow).

Job st3 (2026-09-27), on u5's builder, u6's SoFi methods and st's Highmark, AT&T, Levi's and Allegiant models. References
(Wikipedia, the stadium's own fact guide, vikings.com 2016 and 2026, Daktronics, Thornton Tomasetti, Kawneer, the
official stadium maps, TickPick's rows, OpenStreetMap, the Minnesota county orthophotos, 62 Commons photos 2015 to 2026
and the Vikings' 2026 week 1 galleries) are cited in the st3 report. The scene:

* the purple bowl: on both sidelines the 100 level, the suite band, the 200 level (the clubs), the Loft suites and the
  300 level; the east end the same, with the 51 x 88 ft board in its upper level; the west end the lower bowl only, its
  main concourse open to the Legacy Gate's glass wall; crowd billboards in the retail convention, cut at every aisle
  (u6's method); the ribbons on the fascias;
* the fixed roof on its single ridge truss down the length of the field: the ETFE south of the ridge (bright panels on a
  white steel grid from below), the opaque roof north of it (dark steel), 205 ft at the east rising to 272 ft at the tip
  of the prow on the west (vikings.com 2016-07-22), the floodlights under it;
* the west end: the glass wall from the concourse to the roof with downtown's towers beyond it, and the 68 x 120 ft
  board with its two 43 x 15 ft wings and the usbankstadium header in front of it (Daktronics; the board's bottom about
  10 ft over the main concourse, vikings.com 2016-01-20);
* the facade on the OpenStreetMap outline: dark zinc-coloured panels over a glass base, the reflective glass of the
  west walls, the prow leaning out over Medtronic Plaza with the two-line wordmark and its 49 x 76 ft display;
* outside: Medtronic Plaza, the Commons park, the light rail, the streets, the blocks round the site from OpenStreetMap,
  downtown's towers and a sky backdrop (s15's bundles carry no sky texture);
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the field-level banners
  (projected onto the new wall, with u4's 2026 league cloths), the digit shapes (moved onto the board wings), the
  markers and the materials the executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x the north sideline: the visitors' bench; -x the south sideline: the Vikings'
bench, where every retail stadium keeps the home sideline props; y up from the field; z along, +z the east end, -z the
west end) and centimetres in the game. The field axis (+z) points to bearing 126 degrees (INFERRED from two interior
photos sighting the Capella Tower). The row keeps its indoor word 1 (the roof is fixed). EXPERIMENTAL and UNWITNESSED in
game unless a report says otherwise.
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

from . import nfl2k5_allegiant_model as ag
from . import nfl2k5_metlife_model as mm
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_usbank_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_usbank_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s15"
VENUES = (VENUE,)
#: the plaza and the main concourse over the field (INFERRED: the west board's bottom solves to 20.4 m over the field in
#: the 2023 end-zone photo, and the boards hang about 10 ft over the main concourse, vikings.com 2016-01-20)
GRADE = 17.0
#: the largest plan a downtown tower's box keeps (m2): the shafts read about 35 m wide from the stadium (INFERRED: the
#: Capella Tower spans about 2 degrees at 909 m in the 2023 end-zone photo u014; its OSM box is 45 m square)
TOWER_AREA = 1200.0
#: the budget: downtown's towers of 90 m and more; the blocks round the site within 420 m as boxes
TOWER_MIN_H, TOWN_RADIUS = 90.0, 420.0
#: downtown through the west glass (st2, 2026-10-14: windows like those of the existing Ford Field, with the city
#: behind them): one panorama drawn from SKYLINE_EYE over the field, on a panel just
#: inside the glass. Azimuth in degrees from -z toward +x, SKYLINE_AZ[0] to SKYLINE_AZ[2], split at SKYLINE_AZ[1] between
#: the texture's top half and its bottom half (twice the width a single 256 texel row gives); down each half the tangent
#: of the elevation from SKYLINE_TAN[1] to SKYLINE_TAN[0]
SKYLINE_EYE, SKYLINE_AZ, SKYLINE_TAN = (0.0, 24.0, 0.0), (-50.0, -10.0, 30.0), (-0.05, 0.27)
_FOOTPRINT = None

Mesh = mm.Mesh
toward_field, up_toward_field, up, down = mm.toward_field, mm.up_toward_field, mm.up, mm.down


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def skyline_angles(x, y, z):
    """(azimuth in degrees, tangent of the elevation) of a point seen from SKYLINE_EYE."""
    ex, ey, ez = SKYLINE_EYE
    return math.degrees(math.atan2(x - ex, -(z - ez))), (y - ey) / math.hypot(x - ex, z - ez)


def skyline_uv(az, tan, half):
    """The panorama's (u, v) of a direction in the texture's top (``half`` 0) or bottom half (1); each half keeps a
    texel clear of the other."""
    a0, a_s, a1 = SKYLINE_AZ
    t0, t1 = SKYLINE_TAN
    v = 0.004 + 0.492 * min(max((t1 - tan) / (t1 - t0), 0.0), 1.0)
    if half == 0:
        return (az - a0) / (a_s - a0), v
    return (az - a_s) / (a1 - a_s), 0.5 + v


# ------------------------------------------------------------------------------------------------ the plan loop

def plan_loop(xn, xs, ze, zw, R, step=7.0, corner_steps=9):
    """The field-wall line (Allegiant's rounded rectangle) with the side weights renamed to this frame: N +x (north), S -x
    (south), E +z (east), W -z (west)."""
    pts = ag.plan_loop4(xn, xs, ze, zw, R, step, corner_steps)
    for lp in pts:
        w = lp.w
        lp.w = dict(N=w["E"], S=w["W"], E=w["S"], W=w["N"])
    return pts


# ------------------------------------------------------------------------------------------------ parameters

#: DESIGN, pass 1. The wall line clears the retail s15 sideline props (x -41.5 to 41.4; one away piece reaches z 63.3 at
#: the east end). Rows from TickPick's USBANK_NFL2 map (100 level about 37 rows on the sidelines, 40 to 44 at the ends;
#: 200 level 15; 300 level 5 balcony rows plus 18 to 25) and the photos; heights from the 2023 end-zone photo's solve.
PARAMS = dict(
    loop=dict(xn=43.5, xs=43.5, ze=65.0, zw=66.0, R=20.0, step=7.0, corner_steps=9),
    wall=dict(height=1.3),
    sides=dict(
        N=dict(low_d0=2.5, low_y0=1.4, low_rows=36, low_tread=0.86, low_rise0=0.30, low_rise1=0.52,
               t2_over=4.0, t2_rows=15, t2_rise=0.56, band_h=4.0,
               up_d=40.0, up_y=34.0, up_rows=26, up_tread=0.82, up_rise=0.64),
        S=dict(low_d0=2.5, low_y0=1.4, low_rows=33, low_tread=0.86, low_rise0=0.30, low_rise1=0.54,
               t2_over=4.0, t2_rows=15, t2_rise=0.56, band_h=4.0,
               up_d=40.0, up_y=34.0, up_rows=24, up_tread=0.82, up_rise=0.64),
        E=dict(low_d0=2.5, low_y0=1.4, low_rows=40, low_tread=0.86, low_rise0=0.30, low_rise1=0.50,
               t2_over=4.0, t2_rows=15, t2_rise=0.56, band_h=3.0,
               up_d=38.0, up_y=28.0, up_rows=20, up_tread=0.82, up_rise=0.64),
        W=dict(low_d0=2.5, low_y0=1.4, low_rows=40, low_tread=0.86, low_rise0=0.30, low_rise1=0.50,
               t2_over=4.0, t2_rows=0, t2_rise=0.56, band_h=0.0,
               up_d=41.0, up_y=37.0, up_rows=0, up_tread=0.82, up_rise=0.64),
    ),
    tier=dict(tread=0.88, fascia_h=1.25, gap=0.45),
    rim=dict(back_wall=2.6, walk=5.0, dark=3.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.05),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    sections=dict(straight_m=14.0, corner=3),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the fixed roof (vikings.com 2016-07-22: 205 ft at the east rising to 272 ft at the tip of the prow; the roof
    #: pitches steeply from the single ridge truss to the gutters; Thornton Tomasetti: the ridge truss runs down the length
    #: of the field, 36 ft deep and 16 ft wide; the ETFE south of it). Heights over the field (the street is GRADE over
    #: it). The ridge sits over the field's axis (INFERRED: the ETFE's edge in the 2022 Hennepin orthophoto); the pitches
    #: are DESIGN, pass 1.
    #: Pass 2: the south slope falls to a level gutter ``eave_s`` over the field at x ``eave_x`` (the aerials u053 and
    #: u054, and u047: the Legacy Gate glass is about two thirds as tall at its south corner as at the prow; DESIGN).
    #: Pass 3: the ridge 10 m north of the field's axis (INFERRED, +-8 m: the ETFE's edge over the stands in the solved
    #: 2023 end-zone photo u014 and in u003; the ETFE's 60 percent share of the roof puts it near 20; the Esri
    #: orthophoto's edge, corrected for the roof's lean, near 0), both slopes falling to level gutters (the opaque
    #: north plane steeper: u054, u055).
    roof=dict(ridge_x=10.0, ridge_e=79.5, ridge_w=93.0, ridge_z_e=130.0, ridge_z_w=-125.0, tip=99.9,
              pitch_s=0.19, pitch_n=0.17, eave_s=61.0, eave_x=-115.0, eave_n=62.0, eave_xn=116.0, depth=6.0, station=9.0,
              truss_depth=11.0, truss_w=4.9),
    #: the Legacy Gate's glass (the west faces of the outline) and the five pivoting doors, 75 to 95 ft high and 55 ft
    #: wide (the stadium's fact guide)
    glass=dict(face_nz=0.45, north_x=6.0, door_w=16.8, door_h=(22.9, 29.0)),
    #: the boards (Daktronics 2016): the west board 68 x 120 ft with two 43 x 15 ft wings, the east board 51 x 88 ft with
    #: two 25 x 15 ft wings; the west board's bottom 20.4 m over the field and its middle about 2 m south of the axis in
    #: the 2023 end-zone photo's solve (DESIGN: centred on the axis)
    boards=dict(w_w=36.6, w_h=20.7, w_y=20.4, w_z=-118.0, w_wing=(4.6, 13.1),
                e_w=26.8, e_h=15.5, e_y=17.5, e_z=96.5, e_wing=(4.6, 7.6),
                depth=2.4, header=(0.70, 4.6), feed=1.0, blue_sign=(30.0, 6.0, 2.5)),
    #: the walls: the glass base's height over the plaza, the prow's north-west glass (its dark band under the roof at
    #: the tip, its height over the plaza at the face's far end) and the clerestory band inside under the roof (u017)
    facade=dict(base=7.0, nw_band=4.0, nw_low=14.0, clerestory=9.0),
    prow=dict(display=(23.2, 14.9), letters=(34.0, 17.0), gap=2.5),
    #: the wordmark on the north slope (u055; the orthophotos: about 140 m long) and the transverse trusses along the
    #: rafters (bearing 26.6 degrees: x 0.987, z -0.163 in this frame)
    roof_letters=dict(x=(34.0, 56.0), z=(72.0, -72.0)),
    trusses=dict(count=11, z=(-108.0, 108.0), dir=(0.987, -0.163), w=1.4, depth=7.5),
    #: the flag hung vertically (u003, u019: about 27 x 51 ft) between the 3M panel and the banner
    flag=dict(at=(23.0, 118.0), size=(8.2, 15.5)),
    #: the east end (u003, u019; sizes against the 88 ft board, DESIGN): the banner (width, slope height, its bottom
    #: edge's height and z, lean back in degrees); the 3M panel along the top concourse's back (from x, to x, height,
    #: bottom, offset toward the field); the Land O'Lakes panel over the north upper deck's west end, facing the field
    #: (its ends' x and z, height, bottom: the south end triangulated from u014 and u044, 2.5 m apart; the north end on
    #: u014's ray, within 20 px of the photo in both; its right end stands on u039's ray, clear of the curved window row
    #: behind it, which used to cut off the last letters)
    east=dict(banner=(38.0, 14.0, 47.0, 119.5, 20.0), panel_3m=(27.5, 53.0, 8.2, 47.0, 0.6),
              panel_lol=(57.5, -110.0, 83.4, -87.7, 8.5, 48.0)),
    lights=dict(every=2, w=4.4, h=2.2, drop=1.5, x=64.0, z=(-88.0, 92.0), step=9.0),
    sky=dict(radius=1900.0, points=48, height=800.0),
)


def _side_blend(lp, key, p):
    return sum(lp.w[s] * p["sides"][s][key] for s in "NSEW")


# ------------------------------------------------------------------------------------------------ the model

class USBank(sm.SoFi):
    SECTORS = 12
    #: the building's constants, as class attributes so a sibling model (Lucas Oil) can reuse the methods
    GRADE = GRADE
    TOWER_AREA = TOWER_AREA
    TOWER_MIN_H, TOWN_RADIUS = TOWER_MIN_H, TOWN_RADIUS
    PARAMS = PARAMS

    def footprint(self):
        return footprint()

    def __init__(self, params=None, venue=VENUE):
        p = json.loads(json.dumps(self.PARAMS))
        for k, v in (params or {}).items():
            if k == "sides":
                for s, vv in v.items():
                    p["sides"][s].update(vv)
            else:
                p[k].update(v)
        self.p, self.venue = p, venue
        q = p["loop"]
        self.loop = plan_loop(q["xn"], q["xs"], q["ze"], q["zw"], q["R"], q["step"], q["corner_steps"])
        self.aisles = self._aisle_positions()
        self.meshes = {}
        self.markers = {}

    def west_zone(self, lp):
        """True on the west end straight, where the lower bowl alone stands before the glass wall."""
        return lp.w["W"] > 0.6

    # -- the section: four stacks, blended round the corners ------------------------------------------------------
    def section(self, lp):
        p = self.p
        return self._allegiant_stack_pass1(lambda key: _side_blend(lp, key, p), lp)

    # ig (integration, 2026-09-28): Allegiant pass 2 (b76-st2 72ec9716) gave Allegiant._stack board clearances
    # (self.board_hits) and a per-side back wall. U.S. Bank, Lucas Oil and State Farm were built and pinned against
    # pass 1's section (the stack st3 was rebased on), so they keep that exact code: a verbatim copy of
    # Allegiant._stack at eb11b3d7. It reads only self.p, self.facade_depth and self.lanai_zone, all U.S. Bank's own.
    def _allegiant_stack_pass1(self, g, lp):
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
                room = self.facade_depth(lp) - 1.0 - p["rim"]["walk"] * 0.5 - 0.7 - (du + 0.4)
                rowsu = max(0, min(rowsu, int(room / g("up_tread"))))
                if self.lanai_zone(lp):
                    rowsu = 0
            if rowsu < 2:
                # no upper deck (the lanai end): the club tier's back wall and a walk behind it, where the glass stands
                y = t2[-1][1]
                dback = t2[-1][0] + 0.3
                walk_end = dback + p["rim"]["walk"]
                if lp is not None:
                    walk_end = min(walk_end, self.facade_depth(lp) - 1.0)
                out["rim"] = (dback, y, y + p["rim"]["back_wall"], max(dback + 0.3, walk_end))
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
                walk_end = min(walk_end, self.facade_depth(lp) - 1.0)
            out["rim"] = (d + 0.3, y, y + rim["back_wall"], max(d + 0.6, walk_end))
            return out

    def lanai_zone(self, lp):                   # Allegiant's _stack asks: no upper deck at the west end
        return self.west_zone(lp)

    def facade_depth(self, lp):
        """Distance from a wall-line point along its outward normal to the building's outline (OSM)."""
        cache = self.__dict__.setdefault("_facade_depth", {})
        key = (round(lp.x, 4), round(lp.z, 4), round(lp.nx, 4), round(lp.nz, 4))
        if key not in cache:
            ring = np.array(self.footprint()["facade"], float)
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
    CUTAWAY = (47.0, 7.5, 0.00)

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        self.light_points = []
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"usb_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "usb"
        self._concourse_west(loop, secs)
        self._roof()
        self._truss()
        self._lights()
        self._boards()
        self._east_wall()
        self._signs(loop, secs)
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._skyline()
        self._prow()
        self._roof_letters()
        self._queen_trusses()
        self._flag()
        self._exterior()
        self._sky()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    def mesh(self, name):
        if name.startswith("usb_bowl_"):
            name = getattr(self, "prefix", "usb_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    # -- the seats ------------------------------------------------------------------------------------------------
    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0):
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
        for mat, i0, i1 in (("usb_seat_front", 0, a), ("usb_seat_mid", a, b), ("usb_seat_back", b, len(ks) - 1)):
            if i1 > i0:
                m.grid(mat, pts[i0:i1 + 1], uvs[i0:i1 + 1], facing=up_toward_field)

    _runs = staticmethod(ag.Allegiant._runs)

    def _rows_runs(self, m, loop, secs, key):
        for run in self._runs(secs, key, lambda sec: len(sec[key]) > 1):
            lps = [loop[i] for i in run]
            prof = [secs[i][key] for i in run]
            self._rows_surface(m, "usb_seat", lps, prof, 2)
            self._crowd(m, lps, prof)

    # -- the bowl -----------------------------------------------------------------------------------------------
    def _bowl(self, loop, secs):
        p = self.p
        m = self.mesh("usb_bowl_a")
        wall = p["wall"]["height"]
        m.grid("usb_wall", [[(lp.x, 0.0, lp.z) for lp in loop], [(lp.x, wall, lp.z) for lp in loop]],
               [[(lp.s / (8 * wall), 1.0) for lp in loop], [(lp.s / (8 * wall), 0.0) for lp in loop]], facing=toward_field)
        first = [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]
        wall_top = [(lp.x, wall, lp.z) for lp in loop]
        m.grid("usb_concrete", [wall_top, first], [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.15) for lp in loop]],
               facing=up_toward_field)
        lower = [sec["lower"] for sec in secs]
        self._rows_surface(m, "usb_seat", loop, lower, 2)
        self._crowd(m, loop, lower, ceiling=self.soffit_ceiling(secs))
        self._portals(m, loop, secs, "lower", p["portals"]["lower_row"])
        m2 = self.mesh("usb_bowl_b")
        # the fascia over the lower bowl, the concourse behind it and the 200 level (not at the west end)
        self._band(m2, "LIGHT_usb_concourse", loop, secs, "lower_back", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m2, "usb_concrete", loop, secs, "soffit2", down)
        self._band(m2, "LIGHT_usb_ribbon", loop, secs, "ribbon", 0.0, 0.5, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m2, loop, secs, "t2")
        self._band(m2, "LIGHT_usb_glass", loop, secs, "band", 0.0, 1.0, u_per_m=1 / 8.0)
        self._ledge(m2, "usb_concrete", loop, secs, "band_floor", up)
        m4 = self.mesh("usb_bowl_d")
        self._band(m4, "LIGHT_usb_concourse", loop, secs, "back3", 0.0, 1.0, u_per_m=1 / 8.0)
        for run in self._runs(secs, "up_soffit_slope"):
            lps = [loop[i] for i in run]
            ss = [secs[i]["up_soffit_slope"] for i in run]
            m4.grid("usb_concrete", [[self.at(lp, *a) for lp, (a, b) in zip(lps, ss)],
                                     [self.at(lp, *b) for lp, (a, b) in zip(lps, ss)]],
                    [[(lp.s / 8.0, 0.0) for lp in lps], [(lp.s / 8.0, 0.4) for lp in lps]], facing=down)
        self._band(m4, "LIGHT_usb_ribbon", loop, secs, "up_fascia", 0.5, 1.0, u_per_m=1 / (8 * p["tier"]["fascia_h"]))
        self._rows_runs(m4, loop, secs, "upper")
        for run in self._runs(secs, "upper", lambda sec: len(sec["upper"]) > p["portals"]["upper_row"] + 1):
            self._portals(m4, [loop[i] for i in run], [secs[i] for i in run], "upper", p["portals"]["upper_row"])
        # the rim: the top concourse's back wall, its walk and the dark wall up to the roof (enclosed building); at the
        # west end the concourse opens to the glass wall instead (``_concourse_west``)
        for run in self._runs(secs, "rim"):
            lps = [loop[i] for i in run]
            rims = [secs[i]["rim"] for i in run]
            keep = [not self.west_zone(lp) for lp in lps]
            if not any(keep):
                continue
            m4.grid("LIGHT_usb_concourse", [[self.at(lp, r[0], r[1]) for lp, r in zip(lps, rims)],
                                            [self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 1.0) for lp in lps], [(lp.s / 8, 0.0) for lp in lps]], facing=toward_field)
            m4.grid("usb_concrete", [[self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)],
                                     [self.at(lp, r[3], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 0) for lp in lps], [(lp.s / 8, 0.4) for lp in lps]], facing=up)
            sub = []
            for (lp, r), k in list(zip(zip(lps, rims), keep)) + [((None, None), False)]:
                if lp is not None and k:
                    sub.append((lp, r))
                    continue
                if len(sub) >= 2:
                    # the top concourse's dark back, and over it the clerestory windows up to the roof (u003, u017,
                    # u019: a band of glass right under the roof all round), tiled every ``clerestory`` metres
                    tops = [self.roof_under(*self.at(q_, r_[3], 0.0)[::2]) - 0.3 for q_, r_ in sub]
                    mids = [min(r_[2] + p["rim"]["dark"], t) for (q_, r_), t in zip(sub, tops)]
                    m4.grid("usb_dark", [[self.at(q_, r_[3], r_[2]) for q_, r_ in sub],
                                         [self.at(q_, r_[3], y) for (q_, r_), y in zip(sub, mids)]],
                            [[(q_.s / 8, 1.0) for q_, _r in sub], [(q_.s / 8, 0.0) for q_, _r in sub]], facing=toward_field)
                    ch = p["facade"]["clerestory"]
                    m4.grid("LIGHT_usb_clerestory", [[self.at(q_, r_[3], y) for (q_, r_), y in zip(sub, mids)],
                                                     [self.at(q_, r_[3], y) for (q_, r_), y in zip(sub, tops)]],
                            [[(q_.s / 10.7, (t - y) / ch) for (q_, _r), y, t in zip(sub, mids, tops)],
                             [(q_.s / 10.7, 0.0) for q_, _r in sub]], facing=toward_field)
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
            m.quad("usb_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, n=n: -n)

    def _concourse_west(self, loop, secs):
        """The west end's main concourse: from the lower bowl's back to the glass wall at the street's level (the Legacy
        Gate opens onto it; u001 and u014 show the lower bowl alone under the glass), with a rail along its edge."""
        m = self.meshes.setdefault("usb_west", Mesh("usb_west"))
        run = [i for i, lp in enumerate(loop[:-1]) if self.west_zone(lp) and "rim" in secs[i]]
        if len(run) < 2:
            return
        lps = [loop[i] for i in run]
        rims = [secs[i]["rim"] for i in run]
        y = max(r[1] for r in rims)
        inner = [self.at(lp, r[0], r[1]) for lp, r in zip(lps, rims)]
        far = [self.at(lp, self.facade_depth(lp) - 0.5, y) for lp in lps]
        mid = [tuple(np.array(a) * 0.5 + np.array(b) * 0.5) for a, b in zip(inner, far)]
        m.grid("usb_concrete", [inner, mid, far], [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.5) for lp in lps],
                                                  [(lp.s / 8, 1.0) for lp in lps]], facing=up)
        rail = [self.at(lp, r[0] + 0.2, r[1] + 1.1) for lp, r in zip(lps, rims)]
        m.grid("usb_black", [inner, rail], [[(lp.s / 4, 1.0) for lp in lps], [(lp.s / 4, 0.0) for lp in lps]],
               facing=toward_field)

    # -- the roof -------------------------------------------------------------------------------------------------
    def outline(self):
        """The OSM outline in this frame, counter-clockwise."""
        return sm._ccw(np.array(self.footprint()["facade"], float))

    def _ridge_polyline(self):
        q = self.p["roof"]
        tip = self.prow_tip()
        return [((q["ridge_x"], q["ridge_z_e"]), q["ridge_e"]),
                ((q["ridge_x"], -75.0), q["ridge_e"] + 5.3),
                ((q["ridge_x"], q["ridge_z_w"]), q["ridge_w"] - 2.8),
                ((tip[0], tip[1]), q["tip"])]

    def prow_tip(self):
        """The outline point farthest to the west (the prow's tip)."""
        P = self.outline()
        return tuple(P[int(np.argmin(P[:, 1]))])

    def roof_top(self, x, z):
        """The roof's top over (x, z): each side falls from the ridge (and from the prow's rising edge) at its own pitch."""
        q = self.p["roof"]
        best = None
        pl = self._ridge_polyline()
        for ((ax, az), ha), ((bx, bz), hb) in zip(pl[:-1], pl[1:]):
            dx, dz = bx - ax, bz - az
            L2 = dx * dx + dz * dz
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / L2))
            px, pz = ax + dx * t, az + dz * t
            d = math.hypot(x - px, z - pz)
            h = ha + (hb - ha) * t
            if best is None or d < best[0]:
                best = (d, h, px)
        d, h, px = best
        if x < px and q.get("eave_s") is not None:
            # the ETFE side: a ruled slope from the ridge down to a level south gutter (u053, u054: the south eave runs
            # level while the ridge rises toward the prow), so the slope steepens toward the west
            pitch = (h - q["eave_s"]) / (q["ridge_x"] - q["eave_x"])
        elif x >= px and q.get("eave_n") is not None:
            # the opaque side the same way down to a level north gutter (u055: the dark plane falls from the ridge to
            # a level eave over short north walls)
            pitch = (h - q["eave_n"]) / (q["eave_xn"] - q["ridge_x"])
        else:
            pitch = q["pitch_s"] if x < px else q["pitch_n"]
        return h - pitch * d

    def roof_under(self, x, z):
        return self.roof_top(x, z) - self.p["roof"]["depth"]

    def _roof_stations_v1(self):
        """The cross-sections the roof used before st2 (rc1, 2026-10-16): every ``station`` metres and at every outline
        vertex. Lucas Oil Stadium and State Farm Stadium subclass this builder and call ``_roof_stations``; st2's
        U.S. Bank roof stations (below) changed their roof grids (1,168 roof vertices to 396 at Lucas Oil), which their
        pins and v0.6.1 do not have. They keep this version (add, don't replace)."""
        q = self.p["roof"]
        P = self.outline()
        zs = set(np.round(P[:, 1], 3))
        z0, z1 = P[:, 1].min(), P[:, 1].max()
        for z in np.arange(math.ceil(z0 / q["station"]) * q["station"], z1, q["station"]):
            zs.add(round(float(z), 3))
        out = []
        for z in sorted(zs):
            z_ = min(max(z, z0 + 0.05), z1 - 0.05)
            xs = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                if (a[1] - z_) * (b[1] - z_) <= 0 and a[1] != b[1]:
                    t = (z_ - a[1]) / (b[1] - a[1])
                    xs.append(a[0] + (b[0] - a[0]) * t)
            if len(xs) >= 2:
                out.append((z_, min(xs), max(xs)))
        return out

    def _roof_stations(self):
        """(z, x_south, x_north) cross-sections of the outline at key vertices and every ``station`` metres, filtered so
        near-duplicate east/south outline vertices do not create sliver rows. U.S. Bank Stadium only: the stations
        are tied to its own outline (the must-keep z values), so the models that reuse this builder keep v1."""
        if not isinstance(self, USBankStadium):
            return self._roof_stations_v1()
        q = self.p["roof"]
        P = self.outline()
        z0, z1 = float(P[:, 1].min()), float(P[:, 1].max())
        raw = sorted({round(float(z), 3) for z in P[:, 1]} |
                     {round(float(z), 3) for z in np.arange(math.ceil(z0 / 12.0) * 12.0, z1, 12.0)} |
                     {-125.0, -109.0, -75.0, 108.0})
        must = {round(z0, 3), round(z1, 3), -157.3, -140.1, -129.5, -125.0, -109.9, -86.0, 91.9, 108.0, 114.2, 126.5}
        zs = []
        for z in raw:
            if not zs or z in must or z - zs[-1] >= 4.8:
                if zs and z in must and z - zs[-1] < 2.2 and zs[-1] not in must:
                    zs[-1] = z
                else:
                    zs.append(z)
        out = []
        for z in zs:
            z_ = min(max(z, z0 + 0.05), z1 - 0.05)
            xs = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                if (a[1] - z_) * (b[1] - z_) <= 0 and a[1] != b[1]:
                    t = (z_ - a[1]) / (b[1] - a[1])
                    xs.append(a[0] + (b[0] - a[0]) * t)
            if len(xs) >= 2:
                out.append((z_, min(xs), max(xs)))
        return out

    def _roof(self):
        """The roof over the whole outline: its top (the clear ETFE skylight south of the ridge framed by a dark zinc
        perimeter apron and prow deck, the dark opaque membrane north of the ridge, and the raised ridge spine box) and
        its underside (the ETFE's bright panels on the white grid; the dark steel of the opaque roof)."""
        q = self.p["roof"]
        st = self._roof_stations()
        xr = q["ridge_x"]
        cols = 8
        rows_top, rows_under, uvs = [], [], []
        for z, xa, xb in st:
            xs = list(np.linspace(xa, xb, cols + 1))
            if xa < xr < xb:
                k = int(np.argmin([abs(x - xr) for x in xs[1:-1]])) + 1
                xs[k] = xr
            rows_top.append([(x, self.roof_top(x, z), z) for x in xs])
            rows_under.append([(x, self.roof_under(x, z), z) for x in xs])
            uvs.append([(x / 12.0, z / 12.0) for x in xs])
        self.roof_rows = rows_under
        top_s = self.meshes.setdefault("usb_roof_top", Mesh("usb_roof_top"))
        und = self.meshes.setdefault("usb_roof_under", Mesh("usb_roof_under"))
        # underside: one grid per side of the ridge
        for south in (True, False):
            rows_t, rows_u, rows_uv = [], [], []
            for rt, ru, uv in zip(rows_top, rows_under, uvs):
                cols_ = [c for c in range(len(rt)) if (rt[c][0] <= xr + 1e-6 if south else rt[c][0] >= xr - 1e-6)]
                if len(cols_) < 2:
                    if len(rows_t) >= 2:
                        self._roof_grid(top_s, und, rows_t, rows_u, rows_uv, south)
                    rows_t, rows_u, rows_uv = [], [], []
                    continue
                xs_side = [rt[c][0] for c in cols_]
                x0, x1 = min(xs_side), max(xs_side)
                z = rt[0][2]
                if south:
                    # 5 columns on the south slope so column 0..1 is the 13 m south dark zinc perimeter apron,
                    # columns 1..3 the clear ETFE field, and 3..4 the ridge curb
                    b0 = min(x0 + 13.5, x0 + 0.22 * (x1 - x0))
                    b1 = max(b0 + 1.0, x1 - 2.4)
                    xs = [x0, b0, 0.5 * (b0 + b1), b1, x1]
                else:
                    xs = list(np.linspace(x0, x1, 4))
                rows_t.append([(x, self.roof_top(x, z), z) for x in xs])
                rows_u.append([(x, self.roof_under(x, z), z) for x in xs])
                rows_uv.append([(x / 12.0, z / 12.0) for x in xs])
            if len(rows_t) >= 2:
                self._roof_grid(top_s, und, rows_t, rows_u, rows_uv, south)
        # raised ridge box / spine along the main ridge truss (z from 132.0 to -129.5), tapering into the prow blade
        pl = self._ridge_polyline()[:-1]
        r_pts = []
        for ((ax, az), _ha), ((bx, bz), _hb) in zip(pl[:-1], pl[1:]):
            for t in np.linspace(0.0, 1.0, 5, endpoint=False):
                r_pts.append((ax + (bx - ax) * t, az + (bz - az) * t))
        r_pts.append(pl[-1][0])
        hw, hh = 2.6, 3.0
        l_bot, l_top, r_top, r_bot, r_uv = [], [], [], [], []
        for idx, (rx, rz) in enumerate(r_pts):
            t_end = 0.0 if idx == len(r_pts) - 1 else (0.5 if idx == len(r_pts) - 2 else 1.0)
            y0 = self.roof_top(rx, rz) - 0.3
            y1 = self.roof_top(rx, rz) + hh * t_end
            w_ = hw * (0.3 + 0.7 * t_end)
            l_bot.append((rx - w_, y0, rz)); l_top.append((rx - w_ * 0.75, y1, rz))
            r_top.append((rx + w_ * 0.75, y1, rz)); r_bot.append((rx + w_, y0, rz))
            r_uv.append(idx * 1.2)
        top_s.grid("usb_zinc_top", [l_bot, l_top], [[(u, 0.8) for u in r_uv], [(u, 0.2) for u in r_uv]],
                   facing=lambda p_: np.array([-0.85, 0.52, 0.0]))
        top_s.grid("usb_zinc_top", [r_top, r_bot], [[(u, 0.2) for u in r_uv], [(u, 0.8) for u in r_uv]],
                   facing=lambda p_: np.array([0.85, 0.52, 0.0]))
        top_s.grid("usb_etfe_top", [l_top, r_top], [[(u, 0.2) for u in r_uv], [(u, 0.8) for u in r_uv]], facing=up)

    @staticmethod
    def _roof_grid(top_s, und, rows_t, rows_u, rows_uv, south):
        und.grid("usb_etfe_under" if south else "usb_roof_under", rows_u, rows_uv, facing=down)
        if not south:
            top_s.grid("usb_zinc_top", rows_t, rows_uv, facing=up)
            return
        # south slope: dark zinc apron along the south eave (cols 0..1), ridge curb (cols 3..4), west prow nose
        # (z < -110) and east gable border (z > 108); translucent ETFE (cols 1..3) over the main bowl
        top_s.grid("usb_zinc_top", [r[:2] for r in rows_t], [u[:2] for u in rows_uv], facing=up)
        top_s.grid("usb_zinc_top", [r[3:] for r in rows_t], [u[3:] for u in rows_uv], facing=up)
        w_rows = [i for i, r in enumerate(rows_t) if r[0][2] <= -108.0 + 1e-3]
        m_rows = [i for i, r in enumerate(rows_t) if -110.0 - 1e-3 <= r[0][2] <= 109.0 + 1e-3]
        e_rows = [i for i, r in enumerate(rows_t) if r[0][2] >= 107.0 - 1e-3]
        if len(w_rows) >= 2:
            top_s.grid("usb_zinc_top", [rows_t[i][1:4] for i in w_rows], [rows_uv[i][1:4] for i in w_rows], facing=up)
        if len(m_rows) >= 2:
            top_s.grid("usb_etfe_top", [rows_t[i][1:4] for i in m_rows], [rows_uv[i][1:4] for i in m_rows], facing=up)
        if len(e_rows) >= 2:
            top_s.grid("usb_zinc_top", [rows_t[i][1:4] for i in e_rows], [rows_uv[i][1:4] for i in e_rows], facing=up)

    def _truss(self):
        """The ridge truss (36 ft deep, 16 ft wide; Thornton Tomasetti) under the roof along the ridge: the dark wedge
        the 2023 end-zone photo shows over the north stands."""
        q = self.p["roof"]
        m = self.meshes.setdefault("usb_truss", Mesh("usb_truss"))
        xr = q["ridge_x"]
        zs = np.linspace(q["ridge_z_w"] + 4.0, q["ridge_z_e"] - 6.0, 16)
        top = [(xr, self.roof_under(xr, z), z) for z in zs]
        for side in (-1, 1):
            x = xr + side * q["truss_w"] / 2
            upper = [(x, y, z) for (_x, y, z) in top]
            lower = [(x, y - q["truss_depth"], z) for (_x, y, z) in top]
            m.grid("usb_truss", [lower, upper], [[(z / 9.0, 1.0) for z in zs], [(z / 9.0, 0.0) for z in zs]],
                   facing=lambda p_, s=side: np.array([s, 0.0, 0.0]))
        bottom_a = [(xr - q["truss_w"] / 2, y - q["truss_depth"], z) for (_x, y, z) in top]
        bottom_b = [(xr + q["truss_w"] / 2, y - q["truss_depth"], z) for (_x, y, z) in top]
        m.grid("usb_truss", [bottom_a, bottom_b], [[(z / 9.0, 0.004) for z in zs], [(z / 9.0, 0.02) for z in zs]], facing=down)

    def _lights(self):
        """Rows of floodlights under the roof over both upper decks' fronts (u014: a lit row along the north roof); each
        lamp's centre joins ``light_points``."""
        q = self.p["lights"]
        m = self.meshes.setdefault("usb_lights", Mesh("usb_lights"))
        for side in (-1, 1):
            x = side * q["x"]
            for z in np.arange(q["z"][0], q["z"][1] + 0.1, q["step"]):
                y = self.roof_under(x, z) - q["drop"]
                n = np.array([-side, 0.0, 0.0])
                ctr = np.array([x, y, z])
                along = np.array([0.0, 0.0, 1.0])
                normal = n * math.cos(math.radians(55)) + np.array([0.0, -1.0, 0.0]) * math.sin(math.radians(55))
                upv = np.cross(along, normal)
                upv = upv / math.np_norm(upv) * (1.0 if upv[1] > 0 else -1.0)
                hw, hh = along * (q["w"] / 2), upv * (q["h"] / 2)
                m.quad("LIGHT_usb_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh, (0, 1), (1, 1),
                       (1, 0), (0, 0), facing=lambda p_, nn=normal: nn)
                self.light_points.append(tuple(ctr))
        for zside in (-1, 1):
            z = zside * 96.0
            for x in np.arange(-54.0, 54.1, q["step"]):
                y = self.roof_under(x, z) - q["drop"]
                n = np.array([0.0, 0.0, -zside])
                ctr = np.array([x, y, z])
                along = np.array([1.0, 0.0, 0.0])
                normal = n * math.cos(math.radians(55)) + np.array([0.0, -1.0, 0.0]) * math.sin(math.radians(55))
                upv = np.cross(along, normal)
                upv = upv / math.np_norm(upv) * (1.0 if upv[1] > 0 else -1.0)
                hw, hh = along * (q["w"] / 2), upv * (q["h"] / 2)
                m.quad("LIGHT_usb_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh, (0, 1), (1, 1),
                       (1, 0), (0, 0), facing=lambda p_, nn=normal: nn)
                self.light_points.append(tuple(ctr))

    def _roof_letters(self):
        """The venue's wordmark across the opaque north slope (u055, the 2016 to 2025 orthophotos: white lowercase letters
        about 140 m long, their baseline along the north side, read from the north), lying 0.3 m over the roof."""
        q = self.p["roof_letters"]
        m = self.meshes.setdefault("usb_roof_letters", Mesh("usb_roof_letters"))
        x0, x1 = q["x"]
        z0, z1 = q["z"]
        corners = [(x1, z0), (x1, z1), (x0, z1), (x0, z0)]       # baseline at the north (x1), read from east (z0) to west (z1)
        P = [(x, self.roof_top(x, z) + 0.3, z) for x, z in corners]
        m.quad("usb_roof_letters", P[0], P[1], P[2], P[3], (0, 1), (1, 1), (1, 0), (0, 0), facing=up)

    def _queen_trusses(self):
        """The roof's transverse trusses under the roof (u001, u014, u019: deep steel trusses across the building at even
        spacing; vikings.com: the ridge truss and 11 queen's post trusses), run along the roof's rafters (26.6 degrees in
        five orthophotos: about 9 degrees off square to the field)."""
        q = self.p["trusses"]
        m = self.meshes.setdefault("usb_trusses", Mesh("usb_trusses"))
        d = np.array(q["dir"], float); d /= math.np_norm(d)
        P = self.outline()
        for zc in np.linspace(q["z"][0], q["z"][1], q["count"]):
            # the truss's line through (x_r, zc) along d, clipped to the outline inset by 3 m
            xr = self.p["roof"]["ridge_x"]
            ts = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                e = b - a
                den = d[0] * (-e[1]) - d[1] * (-e[0])
                if abs(den) < 1e-12:
                    continue
                w = a - np.array([xr, zc])
                t = (w[0] * (-e[1]) - w[1] * (-e[0])) / den
                u = (d[0] * w[1] - d[1] * w[0]) / den
                if 0 <= u <= 1:
                    ts.append(t)
            if len(ts) < 2:
                continue
            t0, t1 = min(ts) + 3.0, max(ts) - 3.0
            ts_ = np.linspace(t0, t1, 12)
            pts = [(xr + d[0] * t, zc + d[1] * t) for t in ts_]
            tops = [(x, self.roof_under(x, z) - 0.2, z) for x, z in pts]
            nrm = np.array([-d[1], 0.0, d[0]])
            for side in (-1, 1):
                off = nrm * side * q["w"] / 2
                upper = [tuple(np.array(p) + off) for p in tops]
                lower = [tuple(np.array(p) + off - np.array([0.0, q["depth"], 0.0])) for p in tops]
                m.grid("usb_truss", [lower, upper], [[(t / 7.0, 1.0) for t in ts_], [(t / 7.0, 0.0) for t in ts_]],
                       facing=lambda p_, s_=side, n_=nrm: n_ * s_)
            bot_a = [tuple(np.array(p) - nrm * q["w"] / 2 - np.array([0.0, q["depth"], 0.0])) for p in tops]
            bot_b = [tuple(np.array(p) + nrm * q["w"] / 2 - np.array([0.0, q["depth"], 0.0])) for p in tops]
            m.grid("usb_truss", [bot_a, bot_b], [[(t / 7.0, 0.004) for t in ts_], [(t / 7.0, 0.02) for t in ts_]], facing=down)

    def _flag(self):
        """The United States flag hanging vertically from the roof between the 3M panel and the banner, over the east
        upper deck's back (u003, u019: the stripes run down and the union is at the top left, seen from the field)."""
        q = self.p["flag"]
        m = self.meshes.setdefault("usb_flag", Mesh("usb_flag"))
        x, z = q["at"]
        top = self.flag_top(x, z)
        w, h = q["size"]
        face = -np.array([x, 0.0, z]); face /= math.np_norm(face)
        right = np.cross(face, (0.0, 1.0, 0.0)); right /= -math.np_norm(right)
        c = np.array([x, top, z])
        A, B = c - right * w / 2, c + right * w / 2
        dn = np.array([0.0, h, 0.0])
        # the texture is the flag flying (the union at its top left): hung, the fly runs down and the hoist across
        uv = {"tl": (0, 0), "tr": (0, 1), "bl": (1, 0), "br": (1, 1)}
        m.quad("usb_flag", A - dn, B - dn, B, A, uv["bl"], uv["br"], uv["tr"], uv["tl"], facing=lambda p_, f=face: f)
        k = face * 0.05
        m.quad("usb_flag", B - dn - k, A - dn - k, A - k, B - k, uv["br"], uv["bl"], uv["tl"], uv["tr"],
               facing=lambda p_, f=face: -f)

    def flag_top(self, x, z):
        return self.roof_under(x, z) - 0.5

    # -- the video boards --------------------------------------------------------------------------------------------
    FEED_U = ag.Allegiant.FEED_U
    FEED_V = ag.Allegiant.FEED_V
    board_crop = ag.Allegiant.board_crop

    def _board(self, m, c, face, W, H, wing, frames, header=True):
        """One board: the black housing, the live picture over its whole face (cropped at the board's own aspect, never
        stretched), a wing display either side (the game's digits go on them) and, on the west board, the usbankstadium
        header over it (the east board has none: u003, u019)."""
        q = self.p["boards"]
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        hv = np.array([0.0, H, 0.0])
        ww, wh = wing
        total = W + 2 * ww + 1.0
        m.box("usb_black", c + hv / 2, (right, (0, 1, 0), face), (total / 2 + 0.6, H / 2 + 0.6, q["depth"] / 2), uvscale=0.1,
              bottom=True)
        fc = c + face * (q["depth"] / 2 + 0.05)
        (U0, U1), (V0, V1) = self.board_crop(W / H)
        A, B = fc - right * W / 2, fc + right * W / 2
        m.quad("jumbo_tron", A, B, B + hv, A + hv, (U0, V1), (U1, V1), (U1, V0), (U0, V0), facing=lambda p_, f=face: f)
        panels = []
        for s_ in (-1, 1):
            pc = fc + right * s_ * (W / 2 + 0.5 + ww / 2) + np.array([0.0, (H - wh) / 2, 0.0])
            ph = right * (ww / 2)
            pv = np.array([0.0, wh, 0.0])
            m.quad("LIGHT_usb_board_wing", pc - ph, pc + ph, pc + ph + pv, pc - ph + pv, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, f=face: f)
            panels.append(pc)
        if header:
            hw_, hh_ = W * q["header"][0] / 2, q["header"][1]
            hc = c + np.array([0.0, H + 0.9, 0.0])
            m.box("usb_black", hc + np.array([0.0, hh_ / 2, 0.0]), (right, (0, 1, 0), face), (hw_ + 0.6, hh_ / 2 + 0.3, 0.6),
                  uvscale=0.1)
            hf = hc + face * 0.65
            m.quad("usb_header", hf - right * hw_, hf + right * hw_, hf + right * hw_ + [0, hh_, 0],
                   hf - right * hw_ + [0, hh_, 0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=face: f)
        self.markers["jumbo"].append(tuple(fc + hv / 2))
        frames.append(dict(centre=c, right=right, face=face, width=W, height=H, panels=panels, wing=wing))

    def _boards(self):
        q = self.p["boards"]
        m = self.meshes.setdefault("usb_boards", Mesh("usb_boards"))
        self.markers["jumbo"] = []
        self.board_frames = []
        self._board(m, np.array([0.0, q["w_y"], q["w_z"]]), np.array([0.0, 0.0, 1.0]), q["w_w"], q["w_h"], q["w_wing"],
                    self.board_frames)
        self._board(m, np.array([0.0, q["e_y"], q["e_z"]]), np.array([0.0, 0.0, -1.0]), q["e_w"], q["e_h"], q["e_wing"],
                    self.board_frames, header=False)

    def _panel(self, m, mat, centre, face, w, h, v, tilt=0.0, hang_to=None, back=True):
        """A flat sign ``w`` x ``h`` facing ``face`` (horizontal), its bottom edge's middle at ``centre``, leaning back by
        ``tilt`` degrees, showing rows ``v`` of its texture; a black back and, with ``hang_to`` (a height), two straps
        up to the roof."""
        face = np.array(face, float); face /= math.np_norm(face)
        right = np.cross(face, (0.0, 1.0, 0.0)); right /= -math.np_norm(right)   # a viewer facing it has this on the right
        up = np.array([0.0, math.cos(math.radians(tilt)), 0.0]) - face * math.sin(math.radians(tilt))
        c = np.array(centre, float)
        A, B = c - right * w / 2, c + right * w / 2
        v0, v1 = v
        m.quad(mat, A, B, B + up * h, A + up * h, (0, v1), (1, v1), (1, v0), (0, v0), facing=lambda p_, f=face: f)
        back_off = -face * 0.25
        if back:
            m.quad("usb_black", B + back_off, A + back_off, A + back_off + up * h, B + back_off + up * h, (0, 1), (1, 1),
                   (1, 0), (0, 0), facing=lambda p_, f=face: -f)
        if hang_to is not None:
            for s_ in (-0.35, 0.35):
                p0 = c + right * (w * s_) + up * h + back_off / 2
                top = np.array([p0[0], hang_to, p0[2]])
                m.box("usb_black", (p0 + top) / 2, (right, (0, 1, 0), face), (0.2, (hang_to - p0[1]) / 2, 0.2), uvscale=0.1)

    def rim_back(self, x, east=True):
        """(z, height) of the top concourse's back wall at plan ``x`` over the east (or west) half of the bowl."""
        pts = []
        for lp, sec in zip(self.loop, self.secs):
            if "rim" not in sec or (lp.z > 0) != east or self.west_zone(lp):
                continue
            b = self.at(lp, sec["rim"][3], sec["rim"][2])
            pts.append((b[0], b[2], b[1]))
        pts.sort()
        xs = [p_[0] for p_ in pts]
        return float(np.interp(x, xs, [p_[1] for p_ in pts])), float(np.interp(x, xs, [p_[2] for p_ in pts]))

    def _east_wall(self):
        """The east end over the east upper deck (u003, u019): the usbankstadium banner (the two-line lockup on blue,
        leaning back) over the deck's middle and the 3M panel to its north along the top concourse's back, both under
        the roof; the Land O'Lakes panel at the north-west, over the north stands' west end (u014, u017, u044: its south
        end triangulated from two solved photos, 2.5 m apart)."""
        q = self.p["east"]
        m = self.meshes.setdefault("usb_east", Mesh("usb_east"))
        w, h, y, z, tilt = q["banner"]
        self._panel(m, "LIGHT_usb_blue_sign", (0.0, y, z), (0.0, 0.0, -1.0), w, h, (0.0, 1.0), tilt=tilt)
        x0, x1, h, y, off = q["panel_3m"]
        (z0, _y0), (z1, _y1) = self.rim_back(x0), self.rim_back(x1)
        a, b = np.array([x0, z0]), np.array([x1, z1])
        d = (b - a) / math.np_norm(b - a)
        n = np.array([-d[1], d[0]])
        n = n if n[1] < 0 else -n                               # toward the field (west)
        c = (a + b) / 2 + n * off
        self._panel(m, "LIGHT_usb_panels", (c[0], y, c[1]), (n[0], 0.0, n[1]), float(math.np_norm(b - a)), h, (0.0, 0.5))
        x0, z0, x1, z1, h, y = q["panel_lol"]
        a, b = np.array([x0, z0]), np.array([x1, z1])
        d = (b - a) / math.np_norm(b - a)
        n = np.array([-d[1], d[0]])
        n = n if float(math.np_matmul(n, -((a + b) / 2))) > 0 else -n            # toward the field
        c = (a + b) / 2
        self._panel(m, "LIGHT_usb_panels", (c[0], y, c[1]), (n[0], 0.0, n[1]), float(math.np_norm(b - a)), h, (0.5, 1.0),
                    hang_to=self.roof_under(float(c[0]), float(c[1])) - 0.2)

    def _signs(self, loop, secs):
        """The club's plain-type bands: SKOL VIKINGS and MINNESOTA VIKINGS on the north side's top fascia (DESIGN, after
        the 2023 and 2026 photos), HOME OF THE MINNESOTA VIKINGS on the south side's suite fascia toward the east (u017),
        and the white wordmark on the north suites' fascia (u094)."""
        m = self.meshes.setdefault("usb_signs", Mesh("usb_signs"))
        for side, sgn in (("N", 1.0), ("S", -1.0)):
            pts = [(lp, sec) for lp, sec in zip(loop, secs) if lp.w[side] > 0.99 and "rim" in sec]
            if len(pts) < 2:
                continue
            lp0 = min(pts, key=lambda t_: abs(t_[0].z))[0]
            sec0 = self.section(lp0)
            face = np.array([-sgn, 0.0, 0.0])
            if side == "N":
                r = sec0["rim"]
                y = r[2] + 0.4
                x = lp0.x + sgn * (r[0] - 0.1)
                for z0, band in ((-48.0, 1), (-8.0, 2), (32.0, 3)):
                    w = 34.0
                    h = w / 8.0
                    v0, v1 = band / 4.0, (band + 1) / 4.0
                    # seen from the field (looking north, +z on the right), the band's left end is its -z end
                    m.quad("LIGHT_usb_signs", (x, y, z0 - w / 2), (x, y, z0 + w / 2), (x, y + h, z0 + w / 2),
                           (x, y + h, z0 - w / 2), (0, v1), (1, v1), (1, v0), (0, v0), facing=lambda p_, f=face: f)
                if "band" in sec0:
                    d, a, b = sec0["band"]
                    x = lp0.x + d - 0.1
                    h = min(30.0 / 4.0, b - a)
                    w = h * 4.0
                    yb = a + (b - a - h) / 2
                    m.quad("usb_letters", (x, yb, -w / 2), (x, yb, w / 2), (x, yb + h, w / 2), (x, yb + h, -w / 2),
                           (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=face: f)
            elif "band" in sec0:
                d, a, b = sec0["band"]
                x = lp0.x - d + 0.1
                h = min(4.0, b - a)
                w = h * 8.0
                yb = a + (b - a - h) / 2
                z0 = 40.0
                # seen from the field (looking south, -z on the right), the band's left end is its +z end
                m.quad("LIGHT_usb_signs", (x, yb, z0 + w / 2), (x, yb, z0 - w / 2), (x, yb + h, z0 - w / 2),
                       (x, yb + h, z0 + w / 2), (0, 0.25), (1, 0.25), (1, 0.0), (0, 0.0), facing=lambda p_, f=face: f)

    # -- the facade --------------------------------------------------------------------------------------------------
    def _edges(self):
        """[(a, b, outward normal, west)] of the outline's edges; ``west`` marks the Legacy Gate's glass faces: facing west
        (-z) and south of the prow's base (u047: the prow's faces and the north-west face are dark panels)."""
        P = self.outline()
        out = []
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            e = b - a
            L = float(math.np_hypot(*e))
            if L < 0.05:
                continue
            n = np.array([e[1], -e[0]]) / L          # counter-clockwise ring: the right-hand normal points outward
            west = n[1] < -self.p["glass"]["face_nz"] and max(a[0], b[0]) <= self.p["glass"]["north_x"]
            out.append((a, b, n, west))
        return out

    def _prow_edges(self):
        """The prow's faces (u036, u047): ``blade``, the edge that ends at the tip (the dark blade facing the plaza), and
        ``nw``, the edges that leave the tip in one direction (its north-west face)."""
        tip = np.array(self.prow_tip())
        edges = self._edges()
        blade, nw = None, []
        for i, (a, b, n, _w) in enumerate(edges):
            if np.allclose(b, tip):
                blade = i
            if np.allclose(a, tip):
                k = i
                while k < len(edges) and float(math.np_dot(edges[k][2], edges[i][2])) > math.cos(math.radians(5.0)):
                    nw.append(k)
                    k += 1
        return blade, nw

    def blade_edge(self, s):
        """The blade's lower edge ``s`` metres from the glass wall's north end: the blade is the triangle between the
        tip, the glass wall's top and the glass wall's foot (u047), so this line runs from the foot up to the tip."""
        blade, _nw = self._prow_edges()
        a, b, _n, _w = self._edges()[blade]
        L = float(math.np_norm(b - a))
        top = self.roof_top(*self.prow_tip())
        return self.GRADE + (top - self.GRADE) * min(max(s / L, 0.0), 1.0)

    def _facade(self):
        """The outline's angular faceted walls from the plaza to the roof:
        - West Legacy Gate: reflective/clear glass wall capped by a roof fascia beam, framed on the south by a sloped
          dark zinc pier, with the five 75-to-95-ft pivoting glass doors at the plaza level;
        - West Prow Blade: overhanging dark zinc V-wedge rising from the plaza foot to the 272-ft tip (no outward glass
          beneath its overhanging spine);
        - Northwest Prow: recessed inclined glass curtain wall behind the prow spine, crossed by the projecting diagonal
          dark zinc facet, upper triangular glass window and roof rake;
        - East, Southeast, South and North: 3D angular folded dark zinc facets with outward-cantilevering knuckles,
          white architectural accent trim bands, the East Gable recessed triangular glass wall, and exterior signs."""
        q = self.p["facade"]
        m = self.meshes.setdefault("usb_facade", Mesh("usb_facade"))
        g = self.meshes.setdefault("usb_glass", Mesh("usb_glass"))
        edges = self._edges()
        blade, nw = self._prow_edges()
        self.glass_faces = []
        tip_top = self.roof_top(*self.prow_tip())
        nw_len = sum(float(math.np_hypot(*(edges[k][1] - edges[k][0]))) for k in nw)
        nw_run = 0.0
        s = 0.0

        def _facet_out(x, z):
            """Continuous outward knuckle projection (m) and height (m) for the folded zinc perimeter walls."""
            if z > 125.0 and -22.0 <= x <= 30.0:
                # Smoothly close the projecting East wings into the recessed East Gable central glass window
                d_win = max(-15.5 - x, x - 23.0, 0.0)
                t_w = min(d_win / 6.0, 1.0)
                return 3.8 * t_w, 33.5 + 3.0 * t_w
            if z > 95.0 and x < -45.0:
                # Southeast angular prow fold (juts out up to 7.8 m near (-71, 114))
                w = max(0.0, 1.0 - math.hypot(x - (-72.0), z - 114.0) / 36.0)
                return 3.8 + 4.0 * w, 31.5 + 5.5 * w
            if z > 110.0:
                return 3.8, 33.5 + 3.5 * max(0.0, 1.0 - abs(x - 10.0) / 55.0)
            if x < -95.0:
                # South sideline angular facets
                bay = 0.5 + 0.5 * math.sin((z + 20.0) * math.pi / 48.0)
                return 3.4 + 1.8 * bay, 28.5 + 3.0 * bay
            if z < -45.0 and x > 45.0:
                # Smoothly ramp knuckle projection from 0 at the NW prow corner (58.4, -140.1) to 2.4 m at (116.5, -53.2)
                t_ = min(max((z - (-140.1)) / 86.9, 0.0), 1.0)
                y_nw0 = self.GRADE + q["base"] + 2.2
                return 2.4 * t_, y_nw0 + (29.0 - y_nw0) * t_
            return 2.4, 29.0

        n_edges = len(edges)
        for i, (a, b, n, west) in enumerate(edges):
            n_prev = edges[(i - 1) % n_edges][2]
            n_next = edges[(i + 1) % n_edges][2]
            m_a = (n_prev + n) / max(0.55, 1.0 + float(math.np_dot(n_prev, n)))
            m_b = (n + n_next) / max(0.55, 1.0 + float(math.np_dot(n, n_next)))
            L = float(math.np_hypot(*(b - a)))
            step_m = 16.0 if L > 32.0 else 18.0
            k = max(1, int(math.ceil(L / step_m)))
            ts = np.linspace(0, 1, k + 1)
            pts = [a + (b - a) * t for t in ts]
            miters = [m_a * (1.0 - t) + m_b * t for t in ts]
            tops = [self.roof_top(float(p[0]), float(p[1])) for p in pts]
            outward = lambda p_, n=n: np.array([n[0], 0.0, n[1]])  # noqa: E731
            inward = lambda p_, n=n: -np.array([n[0], 0.0, n[1]])  # noqa: E731
            us = [s + L * t / 16.0 for t in ts]
            bot = [(float(p[0]), self.GRADE - 0.5, float(p[1])) for p in pts]
            top = [(float(p[0]), y, float(p[1])) for p, y in zip(pts, tops)]
            if west:
                split = tops
            elif i == blade:
                split = [self.blade_edge(L * t) for t in ts]
            elif i in nw:
                low = self.GRADE + q["nw_low"]
                split = [tip_top - q["nw_band"] - (tip_top - q["nw_band"] - low) * (nw_run + L * t) / nw_len for t in ts]
                split[0] = min(split[0], tops[0])
                nw_run += L
            else:
                split = [self.GRADE + q["base"]] * len(pts)
            split = [min(y, yt) for y, yt in zip(split, tops)]
            mid = [(float(p[0]), y, float(p[1])) for p, y in zip(pts, split)]
            if west or i == blade or i in nw:
                self.glass_faces.append((a, b, n, west, [float(t) for t in ts], split))
                mull = [[(u * 2, (yb - self.GRADE) / 18.0) for u, (_x, yb, _z) in zip(us, bot)],
                        [(u * 2, (y - self.GRADE) / 18.0) for u, y in zip(us, split)]]
                off = lambda Q, k_, n=n: [(x + n[0] * k_, y, z + n[1] * k_) for x, y, z in Q]  # noqa: E731
                g.grid("LIGHT_usb_glasswall", [off(bot, -0.3), off(mid, -0.3)], mull, facing=inward)
                if i == blade or i in nw:
                    fg_uv = [[(u, 0.84) for u in us],
                             [(u, max(0.04, 0.84 - 0.80 * (y - self.GRADE) / 84.0)) for u, y in zip(us, split)]]
                    g.grid("LIGHT_usb_facade_glass", [bot, mid], fg_uv, facing=outward)
                if west:
                    g.grid("LIGHT_usb_glasswall", [off(bot, 0.3), off(mid, 0.3)], mull, facing=outward)
                    # Top dark zinc roof fascia beam with silver lower trim over the Legacy Gate glass
                    f_top = [(x + n[0] * 0.65, y, z + n[1] * 0.65) for x, y, z in top]
                    f_mid = [(x + n[0] * 0.65, y - 2.4, z + n[1] * 0.65) for x, y, z in top]
                    f_trm = [(x + n[0] * 0.65, y - 3.0, z + n[1] * 0.65) for x, y, z in top]
                    m.grid("usb_zinc", [f_mid, f_top], [[(u, 0.80) for u in us], [(u, 0.06) for u in us]], facing=outward)
                    m.grid("usb_zinc", [f_trm, f_mid], [[(u, 0.98) for u in us], [(u, 0.91) for u in us]], facing=outward)
                    s += L
                    continue
                # Clean straight-edged dark zinc prow blade and northwest prow rake above split
                m.grid("usb_zinc", [mid, top], [[(u, 0.82) for u in us], [(u, 0.04) for u in us]], facing=outward)
                inner = lambda Q, n=n: [(x - n[0] * 0.4, y, z - n[1] * 0.4) for x, y, z in Q]  # noqa: E731
                cl = [(x, max(ys, yt - q["clerestory"]), z) for (x, ys, z), yt in zip(mid, tops)]
                m.grid("usb_dark", [inner(mid), inner(cl)], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=inward)
                m.grid("LIGHT_usb_clerestory", [inner(cl), inner(top)],
                       [[(u * 1.5, 1.0) for u in us], [(u * 1.5, 0.0) for u in us]], facing=inward)
                s += L
                continue

            # East Gable central triangular glass window (recessed under the East Ridge Peak at x ~ -15.6..23.1, z > 125)
            if float(min(a[1], b[1])) > 125.0 and -16.0 <= 0.5 * float(a[0] + b[0]) <= 26.0:
                g_bot = [(float(p[0]), self.GRADE - 0.5, float(p[1])) for p in pts]
                g_top = [(float(p[0]), y - 2.6, float(p[1])) for p, y in zip(pts, tops)]
                g.grid("LIGHT_usb_facade_glass", [g_bot, g_top],
                       [[(u * 1.5, 1.0) for u in us], [(u * 1.5, 0.0) for u in us]], facing=outward)
                # White diagonal structural cross-brace & roof cap on the East Gable glass (u054, Sep 2015 SE photo)
                br_lo = [(float(p[0]) + n[0] * 0.4, 28.0 + 0.18 * (float(p[0]) + 15.0), float(p[1]) + n[1] * 0.4) for p in pts]
                br_hi = [(x, y + 2.2, z) for x, y, z in br_lo]
                m.grid("usb_zinc", [br_lo, br_hi], [[(u, 0.98) for u in us], [(u, 0.91) for u in us]], facing=outward)
                m.grid("usb_zinc", [g_top, top], [[(u, 0.80) for u in us], [(u, 0.10) for u in us]], facing=outward)
                s += L
                continue

            # 3D faceted dark zinc walls with mitered corner knuckles (watertight across edges) and white accent trim
            f_info = [_facet_out(float(p[0]), float(p[1])) for p in pts]
            g_top_y = [max(self.GRADE + 9.5, ky - 2.2) for _ko, ky in f_info]
            g_mid = [(float(p[0]), y, float(p[1])) for p, y in zip(pts, g_top_y)]
            g.grid("LIGHT_usb_facade_glass", [bot, g_mid],
                   [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=outward)
            kn_lo = [(float(p[0] + mv[0] * ko), ky - 1.3, float(p[1] + mv[1] * ko))
                     for p, mv, (ko, ky) in zip(pts, miters, f_info)]
            kn_hi = [(float(p[0] + mv[0] * ko), ky, float(p[1] + mv[1] * ko))
                     for p, mv, (ko, ky) in zip(pts, miters, f_info)]
            top_out = top
            # Dark undercut soffit from recessed glass top out to the projecting knuckle
            m.grid("usb_zinc", [g_mid, kn_lo], [[(u, 0.82) for u in us], [(u, 0.55) for u in us]],
                   facing=lambda p_, n=n: np.array([0.55 * n[0], -0.83, 0.55 * n[1]]))
            # Crisp white architectural accent trim band along the knuckle crease
            m.grid("usb_zinc", [kn_lo, kn_hi], [[(u, 0.98) for u in us], [(u, 0.91) for u in us]],
                   facing=outward)
            # Upper tilted zinc facet (leans inward from the knuckle to the roof edge, catching sky light)
            up_n = np.array([0.92 * n[0], 0.38, 0.92 * n[1]])
            up_n /= math.np_norm(up_n)
            m.grid("usb_zinc", [kn_hi, top_out], [[(u, 0.82) for u in us], [(u, 0.04) for u in us]],
                   facing=lambda p_, un=up_n: un)
            # Only emit inner facade wall near the open west end (the bowl's own rim wall closes the rest)
            if float(min(a[1], b[1])) < -45.0:
                inner = lambda Q, n=n: [(x - n[0] * 0.4, y, z - n[1] * 0.4) for x, y, z in Q]  # noqa: E731
                cl = [(x, max(ys, yt - q["clerestory"]), z) for (x, ys, z), yt in zip(mid, tops)]
                m.grid("usb_dark", [inner(mid), inner(cl)], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=inward)
                m.grid("LIGHT_usb_clerestory", [inner(cl), inner(top)],
                       [[(u * 1.5, 1.0) for u in us], [(u * 1.5, 0.0) for u in us]], facing=inward)
            s += L

        self._facade_prow_and_doors(m, g, edges, blade, nw, tip_top)

    def _facade_prow_and_doors(self, m, g, edges, blade, nw, tip_top):
        """Build the prow V-wing, the south corner angular pier, the five flush Legacy Gate pivoting glass doors,
        and the East/South exterior wordmarks."""
        a_bl, b_bl, n_bl, _w = edges[blade]
        # 1. V-taper right wing of the dark zinc prow blade overlapping the north edge of the Legacy Gate glass wall
        a_w2, b_w2, n_w2, _ww = edges[blade - 1]
        d_w2 = (a_w2 - b_w2) / float(math.np_hypot(*(a_w2 - b_w2)))
        top_a = self.roof_top(float(a_bl[0]), float(a_bl[1]))
        wing_w = 13.5
        p_wing_top = b_w2 + d_w2 * wing_w
        y_wing_top = self.roof_top(float(p_wing_top[0]), float(p_wing_top[1]))
        off_w = n_w2 * 0.55
        P_foot = (float(b_w2[0] + off_w[0]), self.GRADE - 0.5, float(b_w2[1] + off_w[1]))
        P_tl = (float(b_w2[0] + off_w[0]), top_a, float(b_w2[1] + off_w[1]))
        P_tr = (float(p_wing_top[0] + off_w[0]), y_wing_top, float(p_wing_top[1] + off_w[1]))
        P_mid = (float(b_w2[0] + d_w2[0] * (wing_w * 0.48) + off_w[0]),
                 0.5 * (self.GRADE + y_wing_top), float(b_w2[1] + d_w2[1] * (wing_w * 0.48) + off_w[1]))
        m.grid("usb_zinc", [[P_foot, P_mid], [P_tl, P_tr]], [[(0.0, 0.82), (0.8, 0.45)], [(0.0, 0.04), (0.8, 0.04)]],
               facing=lambda p_, nn=n_w2: np.array([nn[0], 0.0, nn[1]]))
        P_foot_i = (float(b_w2[0] - off_w[0]), self.GRADE - 0.5, float(b_w2[1] - off_w[1]))
        P_tl_i = (float(b_w2[0] - off_w[0]), top_a, float(b_w2[1] - off_w[1]))
        P_tr_i = (float(p_wing_top[0] - off_w[0]), y_wing_top, float(p_wing_top[1] - off_w[1]))
        P_mid_i = (float(b_w2[0] + d_w2[0] * (wing_w * 0.48) - off_w[0]),
                   0.5 * (self.GRADE + y_wing_top), float(b_w2[1] + d_w2[1] * (wing_w * 0.48) - off_w[1]))
        m.grid("usb_dark", [[P_foot_i, P_mid_i], [P_tl_i, P_tr_i]], [[(0, 1), (1, 1)], [(0, 0), (1, 0)]],
               facing=lambda p_, nn=n_w2: -np.array([nn[0], 0.0, nn[1]]))

        # 2. South Corner sloped angular dark zinc pier framing the right side of the Legacy Gate glass wall
        a_s1, _b_s1, n_s1, _ws1 = edges[1]
        d_s1 = (edges[1][1] - edges[1][0]) / float(math.np_hypot(*(edges[1][1] - edges[1][0])))
        y_s1 = self.roof_top(float(a_s1[0]), float(a_s1[1]))
        s_bot_out = (float(a_s1[0] - d_s1[0] * 2.5 + n_s1[0] * 5.2), self.GRADE - 0.5,
                     float(a_s1[1] - d_s1[1] * 2.5 + n_s1[1] * 5.2))
        s_bot_in = (float(a_s1[0] + d_s1[0] * 5.5 + n_s1[0] * 0.6), self.GRADE - 0.5,
                    float(a_s1[1] + d_s1[1] * 5.5 + n_s1[1] * 0.6))
        s_top_out = (float(a_s1[0] + n_s1[0] * 0.8), y_s1, float(a_s1[1] + n_s1[1] * 0.8))
        s_top_in = (float(a_s1[0] + d_s1[0] * 3.2 + n_s1[0] * 0.6), y_s1, float(a_s1[1] + d_s1[1] * 3.2 + n_s1[1] * 0.6))
        m.grid("usb_zinc", [[s_bot_out, s_bot_in], [s_top_out, s_top_in]],
               [[(0.0, 0.82), (0.5, 0.82)], [(0.0, 0.04), (0.5, 0.04)]],
               facing=lambda p_, nn=n_s1: np.array([nn[0], 0.18, nn[1]]))
        # Side return of the South Corner pier facing south-west
        s_back = (float(a_s1[0] - d_s1[0] * 4.0), self.GRADE - 0.5, float(a_s1[1] - d_s1[1] * 4.0))
        s_back_t = (float(a_s1[0] - d_s1[0] * 2.0), y_s1, float(a_s1[1] - d_s1[1] * 2.0))
        m.grid("usb_zinc", [[s_back, s_bot_out], [s_back_t, s_top_out]],
               [[(0.0, 0.82), (0.4, 0.82)], [(0.0, 0.04), (0.4, 0.04)]],
               facing=lambda p_: np.array([-0.94, 0.15, -0.30]))

        # 3. Five tall pivoting glass doors set flush into the bottom of the West Legacy Gate glass wall
        p_start = b_w2 + d_w2 * 8.0
        p_end = a_s1 - d_s1 * 5.5
        door_vec = p_end - p_start
        door_total = float(math.np_hypot(*door_vec))
        door_dir = door_vec / door_total
        door_n = n_w2
        bay_w = door_total / 5.0
        door_hs = (29.0, 27.5, 26.0, 24.4, 22.9)
        out_d = lambda p_, nn=door_n: np.array([nn[0], 0.0, nn[1]])  # noqa: E731
        for k_d, dh in enumerate(door_hs):
            b0 = p_start + door_dir * (k_d * bay_w)
            b1 = p_start + door_dir * ((k_d + 1) * bay_w)
            bc = 0.5 * (b0 + b1)
            yt = self.GRADE + dh
            # Thin dark flush top transom (0.40 m tall) and vertical frame stiles (0.28 m wide) in the glass wall plane
            ha = b0 + door_n * 0.34
            hb = b1 + door_n * 0.34
            m.grid("usb_black", [[(float(ha[0]), yt - 0.40, float(ha[1])), (float(hb[0]), yt - 0.40, float(hb[1]))],
                                 [(float(ha[0]), yt, float(ha[1])), (float(hb[0]), yt, float(hb[1]))]],
                   [[(0, 1), (1, 1)], [(0, 0), (1, 0)]], facing=out_d)
            for bx, hw_s in [(b0, 0.16), (bc, 0.10)] + ([(b1, 0.16)] if k_d == 4 else []):
                pa = bx + door_dir * hw_s + door_n * 0.34
                pb = bx - door_dir * hw_s + door_n * 0.34
                m.grid("usb_black", [[(float(pb[0]), self.GRADE, float(pb[1])), (float(pa[0]), self.GRADE, float(pa[1]))],
                                     [(float(pb[0]), yt, float(pb[1])), (float(pa[0]), yt, float(pa[1]))]],
                       [[(0, 1), (1, 1)], [(0, 0), (1, 0)]], facing=out_d)

        # 5. Exterior wordmarks on the East-Southeast gable wing and the South-Southeast fascia (interstate & SE photos)
        ms = self.meshes.setdefault("usb_prow", Mesh("usb_prow"))
        # East-Southeast two-line wordmark (usb_prow_letters), facing east-southeast (+z, slightly -x)
        n_ese = np.array([-0.14, 0.0, 0.99]); n_ese /= math.np_norm(n_ese)
        r_ese = -np.cross(n_ese, (0.0, 1.0, 0.0)); r_ese /= math.np_norm(r_ese)
        c_ese = np.array([-26.0, 52.0, 133.2])
        w_e, h_e = 21.0, 10.5
        l_e, rt_e = c_ese - r_ese * (w_e / 2), c_ese + r_ese * (w_e / 2)
        ms.quad("usb_prow_letters", l_e, rt_e, rt_e + [0, h_e, 0], l_e + [0, h_e, 0],
                (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, nn=n_ese: nn)
        # South-Southeast one-line wordmark (usb_letters), facing south (-x)
        n_ss = np.array([-0.99, 0.0, 0.08]); n_ss /= math.np_norm(n_ss)
        r_ss = -np.cross(n_ss, (0.0, 1.0, 0.0)); r_ss /= math.np_norm(r_ss)
        c_ss = np.array([-108.2, 50.0, 66.0])
        w_s, h_s = 28.0, 7.0
        l_s, rt_s = c_ss - r_ss * (w_s / 2), c_ss + r_ss * (w_s / 2)
        ms.quad("usb_letters", l_s, rt_s, rt_s + [0, h_s, 0], l_s + [0, h_s, 0],
                (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, nn=n_ss: nn)

    def _skyline(self):
        """Downtown through the glass (SKYLINE_EYE): inside, an opaque panel 0.15 m behind the glass wall's mullions
        carrying the panorama, from the plaza to the glass's top (the sky's top row over SKYLINE_TAN[1]); outside, on
        the Legacy Gate's faces, the same panel facing out: seen from the plaza it is the panorama mirrored, as the glass
        reflects downtown (u036, u047). Columns at every face's ends, at the panorama's split and every 2.5 degrees, so
        each quad stays in one half and the azimuth runs nearly linear across it."""
        ex, ey, ez = SKYLINE_EYE
        a0, a_s, a1 = SKYLINE_AZ
        t1 = SKYLINE_TAN[1]
        m = self.meshes.setdefault("usb_skyline", Mesh("usb_skyline"))
        marks = [a_s] + [a0 + 2.5 * k for k in range(int((a1 - a0) / 2.5) + 1)]
        for a, b, n, west, ts, split in self.glass_faces:
            e = b - a
            az_a, _t = skyline_angles(float(a[0]), ey, float(a[1]))
            az_b, _t = skyline_angles(float(b[0]), ey, float(b[1]))
            lo, hi = min(az_a, az_b), max(az_a, az_b)
            cols = [0.0, 1.0]
            for az in marks:
                if lo + 0.05 < az < hi - 0.05:
                    d0, d1 = math.sin(math.radians(az)), -math.cos(math.radians(az))
                    det = e[0] * d1 - d0 * e[1]
                    cols.append(float((d0 * (a[1] - ez) - d1 * (a[0] - ex)) / det))
            cols.sort()
            runs = ([], [])                      # the columns in each half of the panorama; the split's column in both
            for t in cols:
                p = a + e * t
                az, _t = skyline_angles(float(p[0]), ey, float(p[1]))
                if az <= a_s + 0.06:
                    runs[0].append(t)
                if az >= a_s - 0.06:
                    runs[1].append(t)
            for half, run in enumerate(runs):
                if len(run) < 2:
                    continue
                for side, k, facing in ((0, -0.15, -n), (1, 0.06, n)):
                    if side and not west:
                        continue
                    rows = [[], [], []]
                    uvs = [[], [], []]
                    for t in run:
                        p = a + e * t + n * k
                        q = a + e * t - n * 0.15
                        top = float(np.interp(t, ts, split))
                        d = math.hypot(float(q[0]) - ex, float(q[1]) - ez)
                        for r, y in enumerate((self.GRADE - 0.5, min(top, ey + d * t1), top)):
                            az, tan = skyline_angles(float(q[0]), y, float(q[1]))
                            rows[r].append((float(p[0]), y, float(p[1])))
                            uvs[r].append(skyline_uv(min(max(az, a0), a1), tan, half))
                    m.grid("LIGHT_usb_reflect" if side else "LIGHT_usb_skyline", rows, uvs,
                           facing=lambda p_, f=(float(facing[0]), float(facing[1])): np.array([f[0], 0.0, f[1]]))

    def _prow(self):
        """The blade's wordmark and the 49 x 76 ft display under it, each centred in the blade's width at its own height
        (u036, u047: the two-line wordmark high on the blade, the display below it), facing the plaza."""
        q = self.p["prow"]
        blade, _nw = self._prow_edges()
        if blade is None:
            return
        a, b, n, _w = self._edges()[blade]
        L = float(math.np_norm(b - a))
        d = np.array([(b - a)[0], 0.0, (b - a)[1]]) / L        # from the glass wall's north end toward the tip
        m = self.meshes.setdefault("usb_prow", Mesh("usb_prow"))
        out = np.array([n[0], 0.0, n[1]]) * 0.35
        top_t = self.roof_top(*self.prow_tip())
        width_at = lambda y: L * (y - self.GRADE) / (top_t - self.GRADE)  # noqa: E731  (the blade's width at height y)
        lw, lh = q["letters"]
        dw, dh = q["display"]
        ly = self.GRADE + (top_t - self.GRADE) * (lw + 2.0) / L
        dy = ly - q["gap"] - dh
        self.prow_boxes = []
        for mat, w, h, y in (("usb_prow_letters", lw, lh, ly), ("LIGHT_usb_prow_display", dw, dh, dy)):
            sc = width_at(y) / 2.0
            c = np.array([a[0], 0.0, a[1]]) + d * sc + out
            left, right = c + d * (w / 2), c - d * (w / 2)       # a viewer facing the blade has the tip on the left
            m.quad(mat, left + [0, y, 0], right + [0, y, 0], right + [0, y + h, 0], left + [0, y + h, 0],
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, nn=n: np.array([nn[0], 0.0, nn[1]]))
            self.prow_boxes.append((mat, sc - w / 2, sc + w / 2, y, y + h))

    # -- outside -----------------------------------------------------------------------------------------------------
    _extrude = sm.SoFi._extrude

    def _exterior(self):
        """The plaza round the building, then the shared environment kit (nfl2k5_stadium_environment: the lots with their
        cars, the roads, parks, water, trees and blocks from OpenStreetMap, the far ground to the haze and the horizon
        band), then downtown's towers (this model's own boxes: the kit leaves every building of TOWER_MIN_H and more, and
        the towers' own ways, to them)."""
        P = self.outline()
        ring = list(P) + [P[0]]
        cx, cz = np.mean(P, axis=0)
        m = self.meshes.setdefault("usb_plaza", Mesh("usb_plaza"))

        def grow(k):
            out = []
            for x, z in ring:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, self.GRADE, z + v[1] * k))
            return out
        rings = [grow(0.0), grow(14.0), grow(40.0)]
        uv = lambda Q: [(x / 20.0, z / 20.0) for x, _y, z in Q]  # noqa: E731
        m.grid("usb_plaza", rings, [uv(r) for r in rings], facing=up)
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        towers = {t.get("way") for t in self.footprint().get("towers", []) if float(t["height"]) >= self.TOWER_MIN_H}
        self.env_counts = env.dress(self, self.venue, grade=self.GRADE, keep_out=[plaza], inner=plaza,
                                    exclude_ways=towers, block_max_height=self.TOWER_MIN_H, eyes=self.camera_eyes())
        tw = self.meshes.setdefault("usb_towers", Mesh("usb_towers"))
        for t in self.tower_boxes():
            self._extrude(tw, t["rect"], self.GRADE + t["h0"], self.GRADE + t["h1"], "LIGHT_usb_towers", "usb_concrete", uscale=1 / 30.0)

    def camera_eyes(self):
        """The intro cameras' eye points (every second of each shot), which the environment kit keeps clear."""
        return shot_eyes(usbank_shots())

    def tower_boxes(self):
        """Downtown's towers as boxes: each outline's minimum rectangle, shrunk about its centre to at most TOWER_AREA
        square metres (a height-tagged way can be a whole block with its podium; the shafts the photos show are narrower,
        u014 and u001); a tower inside a taller one's box is dropped (OSM draws parts and their building)."""
        out = []
        for t in sorted(self.footprint().get("towers", []), key=lambda t: -float(t["height"])):
            Q = np.array(t["points"], float)
            if len(Q) < 3:
                continue
            R = np.array(ag._min_rect(Q), float)
            c = R.mean(axis=0)
            area = float(math.np_norm(R[1] - R[0]) * math.np_norm(R[2] - R[1]))
            if area > self.TOWER_AREA:
                R = c + (R - c) * math.sqrt(self.TOWER_AREA / area)
            if float(t["height"]) < self.TOWER_MIN_H or any(sm._point_in_poly(c[0], c[1], [tuple(p) for p in o["rect"]]) for o in out):
                continue
            out.append(dict(rect=[tuple(p) for p in R], h0=float(t.get("min_height") or 0.0), h1=float(t["height"]),
                            name=t.get("name")))
        return out

    def _sky(self):
        """The sky backdrop: a cylinder round the site and a cap over it (the retail s15 bundles carry no sky texture;
        the ETFE and the west glass show the sky)."""
        q = self.p["sky"]
        m = self.meshes.setdefault("usb_sky", Mesh("usb_sky"))
        N = q["points"]
        bot, top, uvb, uvt = [], [], [], []
        for k in range(N + 1):
            a = 2 * math.pi * (k % N) / N
            x, z = q["radius"] * math.cos(a), q["radius"] * math.sin(a)
            bot.append((x, self.GRADE - 20.0, z))
            top.append((x, q["height"], z))
            uvb.append((k / 8.0, 0.999))
            uvt.append((k / 8.0, 0.02))
        m.grid("usb_sky", [bot, top], [uvb, uvt], facing=lambda p_: -np.array([p_[0], 0.0, p_[2]]))
        cap = [(q["radius"] * math.cos(2 * math.pi * k / N), q["height"], q["radius"] * math.sin(2 * math.pi * k / N))
               for k in range(N + 1)]
        centre = [(0.0, q["height"] * 1.3, 0.0)] * (N + 1)
        m.grid("usb_sky", [cap, centre], [[(k / 8.0, 0.02) for k in range(N + 1)], [(k / 8.0, 0.0) for k in range(N + 1)]],
               facing=down)


# ------------------------------------------------------------------------------------------------ the 2026 rebuild

#: b81 (2026-12-22): the inside rebuilt from solved photos. Three cameras were solved from the field's own lines (the 2016
#: opening-day photo from the east concourse, 0.43 px rms; a 2019 photo from the east upper deck, 3.3 px; a 2024 walk-round
#: video frame from the west, 0.5 px) and a fourth, a 2018 photo from the west stands, from points shared with them (about
#: 2 px). Points seen by two of them are triangulated (heights within about 0.5 m, plan within 1 to 4 m). Metres, x north,
#: y over the field, z east. The game's sideline props need the wall 4.5 m farther out than the real one at midfield, so
#: the lower bowl starts there and reaches the real decks over it.
INTERIOR = dict(
    #: the field wall's corners, counter-clockwise from the north side (2024 camera solves: 14.6 m off each sideline, 6 m off
    #: each end line)
    wall=((39.2, 18.0), (36.6, 36.0), (34.6, 47.5), (30.0, 57.5), (23.5, 60.8), (-23.5, 60.8), (-30.0, 57.5), (-34.4, 47.5),
          (-36.8, 33.0), (-38.6, 18.0), (-38.6, -18.0), (-36.8, -33.0), (-34.4, -47.5), (-30.0, -57.5), (-23.5, -60.2), (23.5, -60.2),
          (30.0, -57.5), (34.6, -47.5), (36.6, -36.0), (39.2, -18.0)),
    #: Every stand's stair lines, triangulated between solved photos from opposite ends of the empty bowl (2024 and 2018; the
    #: rays meet within 0.3 m): (front x, front z, back x, back z, the share of the rows where the stair starts; None is only
    #: a bend of the plan line). The club and upper levels give their fronts; ``depth`` carries them back. Counter-clockwise
    #: from the north for the east end, clockwise for the west, left to right as seen from the field.
    low_e=dict(st=((34.2, 56.6, 64.6, 52.6, 0), (32.8, 58.6, 61.4, 68.0, 0.4), (29.4, 60.6, 52.2, 79.6, 0), (26.0, 62.0, 39.8, 87.0, 0.4),
                   (22.6, 62.0, 27.0, 87.4, 0), (11.6, 62.0, 14.0, 87.4, 0), (0.8, 62.0, 1.6, 87.4, 0), (-9.5, 62.0, -10.6, 87.4, 0),
                   (-20.0, 62.0, -24.2, 87.4, 0), (-25.6, 62.0, -37.0, 87.0, 0.4), (-29.6, 60.6, -50.6, 79.6, 0),
                   (-32.8, 58.6, -60.4, 68.0, 0.4), (-34.2, 56.6, -64.0, 52.6, 0)), y0=3.3, y1=16.9, rows=31, curve=0.20),
    low_w=dict(st=((-34.0, -57.4, -64.0, -52.4, 0), (-32.6, -59.4, -60.5, -71.8, 0.4), (-30.6, -61.6, -51.2, -82.0, 0),
                   (-27.0, -62.8, -40.0, -96.6, 0.4), (-22.0, -62.8, -27.0, -97.2, 0), (-11.0, -62.8, -12.6, -97.2, 0),
                   (-0.3, -62.8, -0.3, -97.2, 0), (10.6, -62.8, 12.2, -97.2, 0), (21.8, -62.8, 26.6, -97.2, 0),
                   (27.0, -62.8, 40.0, -96.6, 0.4), (30.6, -61.6, 51.4, -82.0, 0), (32.8, -59.4, 61.0, -71.8, 0.4),
                   (34.2, -57.4, 64.6, -52.4, 0)), y0=2.0, y1=16.2, rows=38, curve=0.22),
    low_n=dict(st=((34.2, -57.4, 64.6, -52.4, 0), (36.2, -43.2, 65.2, -44.6, 0), (38.2, -30.8, 66.4, -31.2, 0), (39.4, -18.6, 67.0, -18.6, 0),
                   (39.6, -6.0, 67.4, -6.0, 0), (39.6, 6.6, 67.4, 6.6, 0), (39.4, 18.6, 67.0, 18.6, 0), (38.2, 31.0, 66.4, 31.4, 0),
                   (36.2, 43.2, 65.2, 44.6, 0), (34.2, 56.6, 64.6, 52.6, 0)), y0=2.1, y1=11.7, rows=32, curve=0.0),
    low_s1=dict(st=((-39.2, 29.2, -53.6, 29.4, 0), (-40.3, 19.7, -53.8, 20.2, 0), (-40.6, 7.0, -54.2, 7.8, 0), (-40.5, -8.0, -54.2, -8.4, 0),
                    (-40.1, -19.8, -53.8, -20.6, 0), (-39.1, -30.7, -53.6, -31.6, 0)), y0=2.9, y1=6.8, rows=15, curve=0.0),
    low_se=dict(st=((-34.4, 56.6, -56.0, 53.6, 0), (-37.4, 43.6, -56.4, 42.2, 0), (-39.2, 29.2, -56.6, 29.4, 0)), y0=2.9, y1=7.9, rows=19, curve=0.0),
    low_sw=dict(st=((-39.1, -30.7, -56.6, -31.6, 0), (-37.4, -44.6, -56.4, -43.6, 0), (-34.2, -57.4, -56.0, -53.6, 0)), y0=2.9, y1=7.9, rows=19, curve=0.0),
    low_s2=dict(st=((-53.6, 53.9, -62.9, 53.0, 0), (-54.3, 48.4, -63.3, 50.2, 0), (-55.6, 36.8, -65.8, 38.4, 0), (-56.2, 29.8, -67.0, 30.4, 0),
                    (-57.0, 19.6, -67.8, 20.6, 0), (-57.7, 7.6, -68.4, 7.6, 0), (-57.8, -8.4, -68.4, -8.8, 0), (-57.2, -20.9, -67.8, -22.0, 0),
                    (-56.2, -31.3, -67.0, -31.9, 0), (-55.6, -38.1, -65.8, -39.6, 0), (-54.2, -50.0, -63.3, -51.8, 0),
                    (-53.8, -53.9, -62.9, -53.0, 0)), y0=10.4, y1=14.8, rows=13, curve=0.0),
    #: the 200 level (club): the south side's corner past the 40s mirrors the north's; the north has the terraces and runs on
    #: behind the east end to the video board
    mid_s=dict(st=((-40.0, 83.4, 0), (-45.0, 80.4, 0), (-53.0, 73.6, 0), (-58.6, 66.2, 0), (-63.4, 58.2, 0), (-66.6, 50.0, 0), (-68.4, 38.2, 0),
                   (-69.0, 31.3, 0), (-70.0, 20.0, 0), (-70.6, 7.0, 0), (-70.6, -8.9, 0), (-70.0, -21.7, 0), (-68.8, -32.7, 0), (-68.0, -39.8, 0),
                   (-66.0, -52.0, 0), (-63.0, -60.6, 0), (-58.8, -68.4, 0), (-52.4, -76.8, 0), (-47.8, -80.6, 0)),
               walls=(7, 12), depth=11.8, y0=19.95, y1=26.2, rows=14),
    mid_n=dict(st=((30.0, -92.0, 0), (36.4, -88.6, 0), (44.6, -83.0, 0), (52.4, -76.8, 0), (58.8, -68.4, 0), (63.0, -60.6, 0), (66.0, -52.6, 0), (68.0, -40.6, 0),
                   (68.8, -33.4, 0), (70.0, -21.7, 0), (70.6, -8.9, 0), (70.6, 7.0, 0), (70.0, 20.0, 0), (69.0, 31.3, 0), (68.4, 38.2, 0),
                   (66.6, 50.0, 0), (63.4, 58.2, 0), (58.6, 66.2, 0), (53.6, 71.8, 0), (46.6, 77.4, 0), (37.8, 83.4, 0), (24.9, 86.2, 0), (13.0, 86.4, 0),
                   (1.0, 86.4, 0), (-3.6, 86.4, 0)),
               walls=(8, 13), depth=11.8, y0=19.95, y1=26.2, rows=14),
    #: the 300 level, with the four loft rows and the lit concourse under it; one curve, mirrored
    up_s=dict(st=((1.2, 99.4, 0), (-8.6, 99.4, 0), (-20.6, 99.4, 0), (-30.0, 98.8, 0), (-39.4, 96.0, 0), (-47.6, 92.4, 0), (-55.0, 87.2, 0),
                  (-62.1, 80.8, 0), (-68.9, 72.2, 0), (-74.6, 59.4, 0), (-78.2, 48.2, 0), (-79.6, 35.0, 0), (-80.6, 21.4, 0), (-81.1, 8.0, 0),
                  (-81.0, -8.7, 0), (-80.4, -22.8, 0), (-79.2, -36.4, 0), (-77.6, -49.8, 0), (-74.6, -59.0, 0), (-71.2, -66.8, 0),
                  (-66.8, -74.8, 0), (-62.4, -80.6, 0), (-57.4, -85.4, 0)), depth=20.4, y0=36.3, y1=49.0, rows=24),
    up_n=dict(st=((28.6, -98.6, 0), (33.4, -98.0, 0), (41.4, -95.4, 0), (48.4, -91.8, 0), (55.2, -87.0, 0), (61.6, -81.4, 0), (66.8, -74.8, 0),
                  (71.6, -66.0, 0), (75.4, -56.6, 0), (78.2, -46.4, 0), (79.5, -33.2, 0), (80.5, -20.7, 0), (81.0, -8.0, 0), (81.0, 7.0, 0),
                  (80.4, 20.7, 0), (79.5, 33.2, 0), (78.2, 46.4, 0), (75.4, 56.6, 0), (72.0, 65.0, 0), (67.8, 73.0, 0), (62.4, 80.4, 0),
                  (56.0, 86.0, 0), (49.0, 90.8, 0), (41.6, 95.0, 0), (33.6, 98.4, 0), (25.6, 99.4, 0), (14.0, 99.4, 0)),
              depth=20.4, y0=36.3, y1=49.0, rows=24),
    loft=dict(inset=0.9, depth=3.2, y0=32.2, y1=33.9, rows=4, recess=7.5),
    walk=1.8,
    #: the ceiling under the roof: the ridge's line in plan (z, x), its height at two stations, and each side's fall per
    #: metre there (the east end's ceiling hangs well under the outside roof)
    ceiling=dict(ridge=((130.0, 5.6), (-115.0, 28.0), (-175.8, 35.4)), y=((112.0, 68.5), (-115.0, 91.0)),
                 south=((112.0, 0.155), (70.0, 0.20), (0.0, 0.235), (-60.0, 0.235), (-115.0, 0.18)),
                 north=((112.0, 0.205), (60.0, 0.265), (0.0, 0.30), (-115.0, 0.30)), under=0.9),
    truss=dict(count=11, z=(-100.0, 106.0), w=1.7, depth=2.3, chord=0.62, drop=6.4, inset=12.0),
    purlin=dict(at=(0.2, 0.42, 0.64, 0.86), w=2.2, depth=3.0),
    #: the stair openings: low in the outer sections, high between the two concrete side walls
    openings=dict(low=(0.06, 0.36), mid=(0.24, 0.56), high=(0.70, 0.96)),
    #: the 300 level's last rows are missing where the back wall's columns and booths stand; the west end has them all
    reach=dict(share=0.83, up_n=(0, 5), up_s=(18, 22)),
    ridge_truss=dict(w=5.0, depth=11.0, z=(-118.0, 116.0)),
    #: the ridge truss's end masts, each leaning in from the end wall: foot and head (x, y, z)
    masts=(((7.0, 28.1, 98.6), (10.5, 62.2, 73.0)), ((25.6, 31.2, -87.0), (22.0, 74.0, -50.0))),
    lights=dict(h=1.7, w=1.5, every=9.0, path=((-62.0, 50.0, -85.0), (-71.0, 50.0, -69.0), (-79.0, 49.8, -45.0), (-82.0, 48.8, -10.0),
                                              (-81.4, 48.5, 20.0), (-79.0, 48.1, 48.0), (-69.5, 47.3, 74.5), (-60.0, 46.6, 84.5),
                                              (-50.5, 46.5, 91.5), (-40.0, 46.5, 96.5)),
                # the north one climbs to the west (2018 solve: 57.5 m over the Land O'Lakes wall)
                north=((52.5, 58.4, -98.5), (62.0, 57.4, -85.0), (71.0, 56.2, -69.0), (79.0, 54.4, -45.0), (82.0, 52.6, -10.0),
                       (81.4, 51.2, 20.0), (79.0, 49.3, 48.0), (69.5, 48.0, 74.5), (60.0, 47.2, 84.5), (50.5, 46.8, 91.5), (40.0, 46.5, 96.5))),
    column=dict(every=11.0, w=1.3, d=1.1),
    #: the signs over the east upper deck, each (x, y) a corner seen from the field, clockwise from the top left
    sign_3m=dict(z=109.0, tl=(49.7, 56.7), tr=(14.3, 65.0), br=(14.8, 50.0), bl=(50.6, 51.6)),
    sign_usb=dict(z=104.0, tl=(-0.2, 63.6), tr=(-41.3, 55.9), br=(-41.1, 49.9), bl=(-5.5, 49.3)),
    strip_usb=dict(z=104.4, tl=(-9.6, 49.5), tr=(-41.1, 50.0), br=(-41.0, 47.1), bl=(-10.9, 46.1)),
    flag=dict(at=(10.6, 70.0), top=66.4, size=(8.8, 15.4)),
)


def _mitred(line, d):
    """The open plan line moved ``d`` metres away from the field's side, corners mitred."""
    P = np.asarray(line, float)
    e = P[1:] - P[:-1]
    n = np.stack([e[:, 1], -e[:, 0]], 1) / math.np_norm(e, axis=1, keepdims=True)
    mid = 0.5 * (P[1:] + P[:-1])
    if float(np.sum(n * mid)) < 0:
        n = -n
    out = [P[0] + n[0] * d]
    for a, b, p in zip(n[:-1], n[1:], P[1:-1]):
        m = a + b
        out.append(p + m * (2.0 * d / float(np.sum(m * m))))
    out.append(P[-1] + n[-1] * d)
    return [tuple(float(v) for v in p) for p in out]


def _run_lengths(P):
    return [0.0] + [float(v) for v in np.cumsum([math.dist(a, b) for a, b in zip(P[:-1], P[1:])])]


class USBankStadium(USBank):
    """U.S. Bank Stadium as the game draws it. :class:`USBank` stays as it was for Lucas Oil Stadium and State Farm Stadium,
    which are built and pinned on its methods; everything inside the building here is this class's own."""
    Q = INTERIOR
    #: the crowd cutaway in free air of the measured, closer stands (the lowest clear point is y 9.5; half a metre over it)
    CUTAWAY = (45.0, 10.0, 0.00)
    SECTION_M = 13.5
    #: the boards where the solved photos put them: the west one in front of the glass at 101 m, the east one right of the
    #: axis (seen from the west) under the usbankstadium banner; and the flag
    PARAMS = {**PARAMS, "boards": {**PARAMS["boards"], "w_x": -1.0, "w_y": 19.8, "w_z": -101.5, "e_x": -21.6, "e_y": 19.7, "e_z": 95.6,
                                   "header": (0.80, 4.4)},
              "flag": {"at": INTERIOR["flag"]["at"], "size": INTERIOR["flag"]["size"]}}

    def __init__(self, params=None, venue=VENUE):
        super().__init__(params, venue)
        self.Q = {k: (dict(v) if isinstance(v, dict) else v) for k, v in self.Q.items()}
        self.st = {}
        self._survey()
        self.loop = self._wall_loop()

    # -- the seating plan -----------------------------------------------------------------------------------------------
    def _survey(self):
        """Every deck's stations from its measured stair lines: ``self.st[deck]`` holds (front point, back point, the share of
        the rows where a stair starts there, or None where only the plan line bends)."""
        for key, q in self.Q.items():
            if not isinstance(q, dict) or "st" not in q:
                continue
            front = [tuple(x[:2]) for x in q["st"]]
            back = [tuple(x[2:4]) for x in q["st"]] if len(q["st"][0]) == 5 else _mitred(front, q["depth"])
            self.st[key] = [(f, b, None if x[-1] is None else float(x[-1])) for f, b, x in zip(front, back, q["st"])]
            q["front"] = tuple(front)
            if "depth" not in q:
                q["back"] = tuple(back)

    def section_counts(self):
        """Seating sections a deck, between aisles (what the photos are counted against)."""
        return {k: sum(1 for x in st if x[2] is not None) - 1 for k, st in self.st.items()}

    # -- plan and ceiling ---------------------------------------------------------------------------------------------
    def _wall_loop(self, step=7.0):
        W = [np.array(p) for p in self.Q["wall"]]
        corners = W + [W[0]]
        pts, s, prev = [], 0.0, None
        for a, b in zip(corners[:-1], corners[1:]):
            e = b - a
            L = math.hypot(*e)
            n = (float(e[1] / L), float(-e[0] / L))
            k = max(1, int(round(L / step)))
            for i in range(k):
                pts.append((*(a + e * (i / k)), *n))
        out = []
        for x, z, nx, nz in pts + [pts[0]]:
            if prev is not None:
                s += math.dist(prev, (x, z))
            prev = (x, z)
            lp = ag.LoopPoint(float(x), float(z), nx, nz, s, abs(nx), abs(nz))
            w = ag.side_weights(nx, nz)
            lp.w = dict(N=w["E"], S=w["W"], E=w["S"], W=w["N"])
            out.append(lp)
        return out

    def ridge_x(self, z):
        r = sorted(self.Q["ceiling"]["ridge"])
        return float(np.interp(z, [p[0] for p in r], [p[1] for p in r]))

    def _between(self, key, z):
        r = sorted(self.Q["ceiling"][key])
        if key == "y":                                      # one straight line, carried past both stations
            (z0, v0), (z1, v1) = r
            return v0 + (v1 - v0) * (z - z0) / (z1 - z0)
        return float(np.interp(z, [p[0] for p in r], [p[1] for p in r]))

    def roof_under(self, x, z):
        """The ceiling's height: down from the ridge at each side's own fall, never through the roof over it."""
        d = x - self.ridge_x(z)
        y = self._between("y", z) - (self._between("north", z) * d if d > 0 else -self._between("south", z) * d)
        return min(y, self.roof_top(x, z) - self.Q["ceiling"]["under"])

    # -- the decks ----------------------------------------------------------------------------------------------------
    def _stations(self, front, back):
        """(front, back) points of the deck's section edges: each corner of the plan line, and every SECTION_M between."""
        out = []
        for (f0, f1), (b0, b1) in zip(zip(front[:-1], front[1:]), zip(back[:-1], back[1:])):
            L = 0.5 * (math.dist(f0, f1) + math.dist(b0, b1))
            k = max(1, int(round(L / self.SECTION_M)))
            for i in range(k):
                t = i / k
                out.append((tuple(a + (b - a) * t for a, b in zip(f0, f1)), tuple(a + (b - a) * t for a, b in zip(b0, b1))))
        return out + [(tuple(front[-1]), tuple(back[-1]))]

    @staticmethod
    def _row(st, q, k):
        """One row line of a deck: its point at every station after ``k`` rows."""
        t = k / q["rows"]
        c = q.get("curve", 0.0)
        y = q["y0"] + (q["y1"] - q["y0"]) * (t * (1.0 - c) + c * t * t)
        return [(x[0][0] + (x[1][0] - x[0][0]) * t, y, x[0][1] + (x[1][1] - x[0][1]) * t) for x in st]

    def _deck(self, name, q, *, key=None, crowd=True, ceiling=None, skip=()):
        """One stand: the seats (one texture repeat a section, so its steps lie on the section edges) and, on every second
        row, one crowd billboard a section that stops short of the steps. ``key`` takes the measured stations; ``ceiling``
        (row fraction, height) lowers the billboards under an overhang; ``skip`` are the sections left empty."""
        if key is None:
            st = [(f, b, 0.0) for f, b in self._stations(q["front"], q.get("back") or _mitred(q["front"], q["depth"]))]
        else:
            st = self.st[key]
        m = self.meshes.setdefault(name, Mesh(name))
        full = self.Q["reach"].get(key)
        if full is None:
            self._stand(m, q, st, crowd, ceiling, skip)
            return st
        # runs of sections with all their rows, or with the last ones left out
        share = self.Q["reach"]["share"]
        flag = [full[0] <= a < full[1] for a in range(len(st) - 1)]
        i = 0
        while i < len(flag):
            j = i
            while j < len(flag) and flag[j] == flag[i]:
                j += 1
            run = st[i:j + 1]
            if flag[i]:
                self._stand(m, q, run, crowd, ceiling, ())
            else:
                rows = int(round(q["rows"] * share))
                g = rows / q["rows"]
                part = dict(q, rows=rows, y1=q["y0"] + (q["y1"] - q["y0"]) * g)
                cut = [(f, (f[0] + (b[0] - f[0]) * g, f[1] + (b[1] - f[1]) * g), w) for f, b, w in run]
                self._stand(m, part, cut, crowd, ceiling, ())
                # the grey wall behind the last row, and the walk on it
                line, back = [x[1] for x in cut], [x[1] for x in run]
                self._wall(m, "usb_panel_in", line, part["y1"], q["y1"] + 0.6, per_m=1 / 9.0, v=(1.0, 0.7))
                self._ledge2(m, "usb_concrete", line, back, q["y1"] + 0.6, q["y1"], up)
                for x, other in ((0, 1), (-1, -2)):
                    f, b = cut[x][1], run[x][1]
                    n = np.array([cut[x][0][0] - cut[other][0][0], 0.0, cut[x][0][1] - cut[other][0][1]])
                    m.quad("usb_concrete", (f[0], part["y1"], f[1]), (b[0], q["y1"], b[1]), (b[0], q["y1"] + 0.6, b[1]),
                           (f[0], q["y1"] + 0.6, f[1]), (0, 0.9), (0.4, 0.9), (0.4, 0.6), (0, 0.1), facing=lambda p_, n_=n: n_)
            i = j
        return st

    def _stand(self, m, q, st, crowd, ceiling, skip):
        R, per_v = q["rows"], self.p["seats"]["rows_per_v"]
        a, b = max(1, int(round(0.35 * R))), max(2, int(round(0.68 * R)))
        # the seat picture repeats once a section; the plan line's bends lie inside one
        u, edges = [], [i for i, x in enumerate(st) if x[2] is not None]
        for i in range(len(st)):
            if i in edges:
                u.append(float(edges.index(i)))
                continue
            lo, hi = max(e for e in edges if e < i), min(e for e in edges if e > i)
            run = _run_lengths([x[0] for x in st[lo:hi + 1]])
            u.append(edges.index(lo) + run[i - lo] / run[-1])
        for mat, k0, k1 in (("usb_seat_front", 0, a), ("usb_seat_mid", a, b), ("usb_seat_back", b, R)):
            # a warped or dished stand needs its row lines close together, or its flat pieces stand over the rows' feet
            n = max(1, int(round((k1 - k0) / 4.0))) if q.get("curve") else 1
            ks = [k0 + (k1 - k0) * i / n for i in range(n + 1)]
            m.grid(mat, [self._row(st, q, k) for k in ks], [[(x, k / per_v) for x in u] for k in ks], facing=up_toward_field)
        holes = {i: h for i, h in self._holes(q, st).items()}
        for i, (t0, t1) in holes.items():
            self._opening(m, q, st, i, t0, t1)
        if not crowd:
            return
        c = self.p["crowd"]
        phase = 0.37 * len(self.meshes)
        for band, k in enumerate(range(0, R - 1, 2)):
            lo, hi = np.array(self._row(st, q, k)), np.array(self._row(st, q, k + 2))
            t = (k + 1.0) / R

            def gap(i):
                w = st[i][2]
                if w is None or t < w:
                    return 0.0
                h = holes.get(i)
                return 1.38 if h and h[0] - 0.04 <= t <= h[1] + 0.04 else c["aisle"] / 2.0

            for i in range(len(st) - 1):
                if i in skip:
                    continue
                L = math.dist(lo[i], lo[i + 1])
                g0, g1 = gap(i), gap(i + 1)
                if L - g0 - g1 < 1.2:
                    continue
                bot, top = [], []
                for x in (g0 / L, 1.0 - g1 / L):
                    p0, p1 = lo[i] + (lo[i + 1] - lo[i]) * x, hi[i] + (hi[i + 1] - hi[i]) * x
                    d = p1 - p0
                    run = math.hypot(d[0], d[2])
                    h = min(d[1] + c["extra"], 2.8)
                    foot = p0 + np.array([d[0] / run * 0.15, c["lift"], d[2] / run * 0.15])
                    if ceiling is not None and t >= ceiling[0]:
                        h = min(h, ceiling[1] - self.CEILING_GAP - foot[1])
                    if h < self.CEILING_MIN_H:
                        continue
                    bot.append(tuple(foot))
                    top.append(tuple(foot + np.array([d[0] * c["lean"], h, d[2] * c["lean"]])))
                if len(bot) < 2:
                    continue
                quarter = (0.0, 0.5, 0.25, 0.75)[(band + i) % 4]
                vs = mm.crowd_band_v(bot, top, phase + 1.7 * i + 0.61 * band)
                us = [mm.crowd_u(quarter, b_, t_) for b_, t_ in zip(bot, top)]
                m.grid("crowd", [bot, top], [[(u_[0], v) for u_, v in zip(us, vs)], [(u_[1], v) for u_, v in zip(us, vs)]],
                       facing=toward_field)

    def _holes(self, q, st):
        """{station: (from, to)}: which of a deck's stairs open onto a vomitory, and over which share of the rows."""
        O = self.Q["openings"]
        key = next((k for k in ("mid_n", "mid_s", "low_s1", "low_s2") if self.st.get(k) is st), None)
        if key is None:
            return {}
        if key == "low_s1":
            return {i: O["low"] for i in range(1, len(st) - 1)}
        w0, w1 = q.get("walls", (3, 8))
        out = {}
        for i in range(1, len(st) - 1):
            if key == "mid_n" and i < 3:                                            # the table terraces
                continue
            out[i] = O["high"] if w0 <= i <= w1 else (O["mid"] if w0 - 3 <= i <= w1 + 3 else O["low"])
        return out

    def _opening(self, m, q, st, i, t0, t1):
        """A stair opening in an aisle: the dark way down between two concrete side walls, its concrete head above it."""
        R = q["rows"]
        f, b, _w = st[i]
        j = i + 1
        al = np.array([st[j][0][0] - f[0], 0.0, st[j][0][1] - f[1]])
        al /= math.np_norm(al)
        P = lambda t, dx, dy: tuple(np.array(self._row([st[i]], q, t * R)[0]) + al * dx + np.array([0.0, dy, 0.0]))  # noqa: E731
        w, tm = 1.25, t0 + (t1 - t0) * 0.62
        m.quad("usb_portal", P(t0, -w, 0.12), P(t0, w, 0.12), P(tm, w, 0.12), P(tm, -w, 0.12), (0, 1), (1, 1), (1, 0), (0, 0),
               facing=up_toward_field)
        m.quad("usb_concrete", P(tm, -w, 0.12), P(tm, w, 0.12), P(t1, w, 0.95), P(t1, -w, 0.95), (0, 0.6), (0.3, 0.6), (0.3, 0.1), (0, 0.1),
               facing=up_toward_field)
        for sx in (-1.0, 1.0):
            m.quad("usb_concrete", P(t0, sx * w, 0.05), P(t1, sx * w, 0.05), P(t1, sx * w, 0.95), P(t0, sx * w, 0.95),
                   (0, 0.6), (0.5, 0.6), (0.5, 0.2), (0, 0.2), facing=lambda p_, v=al * sx: -v)

    def _rail_wall(self, m, q, x, high=0.9):
        """A low concrete wall up the rows at one station (the club level and the south stands have two each)."""
        lo = [self._row([x], q, q["rows"] * t)[0] for t in (0.0, 1.0)]
        nx = np.array([x[1][1] - x[0][1], 0.0, x[0][0] - x[1][0]])
        m.quad("usb_concrete", lo[0], lo[1], (lo[1][0], lo[1][1] + high, lo[1][2]), (lo[0][0], lo[0][1] + high, lo[0][2]),
               (0, 0.5), (1.2, 0.5), (1.2, 0.1), (0, 0.1), facing=lambda p_: nx)

    # -- walls, ledges, tubes and trusses --------------------------------------------------------------------------------
    @staticmethod
    def _wall(m, mat, line, y0, y1, *, per_m=1 / 8.0, v=(1.0, 0.0), facing=toward_field, u0=0.0, top_line=None):
        """An upright band along a plan line; the heights are numbers or one a point. u runs to the viewer's right."""
        n = len(line)
        lo = list(y0) if isinstance(y0, (list, tuple)) else [y0] * n
        hi = list(y1) if isinstance(y1, (list, tuple)) else [y1] * n
        s = _run_lengths(line)
        up_ = top_line or line
        # every line here runs counter-clockwise seen from above, so a viewer on the field has its end on the right
        us = [u0 + x * per_m for x in s]
        m.grid(mat, [[(p[0], y, p[1]) for p, y in zip(line, lo)], [(p[0], y, p[1]) for p, y in zip(up_, hi)]],
               [[(u, v[0]) for u in us], [(u, v[1]) for u in us]], facing=facing)

    #: the upper banners begin and end between two words: at the window the south one lost the S of VIKINGS (running game, 12/24)
    BANNER_START = {"n": -0.046, "s": 0.032}

    def _banner(self, m, line, y, lift, top, *, per_m, v, u0=0.0):
        """A club banner behind a stand's last row: plain purple up to the standing crowd's heads, the lettering over them."""
        self._wall(m, "usb_wall", line, y, y + lift, per_m=0.0, u0=self.WALL_PLAIN[0], v=self.WALL_PLAIN[1:])
        self._wall(m, "LIGHT_usb_signs", line, y + lift, y + top, per_m=per_m, v=v, u0=u0)

    @staticmethod
    def _ledge2(m, mat, a, b, ya, yb, facing, per_m=1 / 8.0):
        s = _run_lengths(a)
        m.grid(mat, [[(p[0], ya, p[1]) for p in a], [(p[0], yb, p[1]) for p in b]],
               [[(x * per_m, 0.05) for x in s], [(x * per_m, 0.45) for x in s]], facing=facing)

    @staticmethod
    def _tube(m, mat, pts, r, uv=(0.01, 0.01)):
        """A square bar along points, four sides, no ends."""
        P = [np.array(p, float) for p in pts]
        rings = []
        for i, p in enumerate(P):
            d = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
            d /= math.np_norm(d)
            side = np.cross(d, (0.0, 1.0, 0.0))
            ln = math.np_norm(side)
            side = side / ln if ln > 1e-3 else np.array([1.0, 0.0, 0.0])
            upv = np.cross(side, d)
            rings.append([p + side * sx * r + upv * sy * r for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        ids = [[m.v(tuple(q_), uv) for q_ in ring] for ring in rings]
        centre = P
        for k in range(len(P) - 1):
            strip = []
            for c in (0, 1, 2, 3, 0):
                strip += [ids[k][c], ids[k + 1][c]]
            # the strip faces out of the bar
            p0, p1, p2 = (np.array(m.P[j]) for j in strip[:3])
            nrm = np.cross(p1 - p0, p2 - p0)
            if float(math.np_dot(nrm, (p0 + p1 + p2) / 3 - (centre[k] + centre[k + 1]) / 2)) < 0:
                strip = []
                for c in (0, 3, 2, 1, 0):
                    strip += [ids[k][c], ids[k + 1][c]]
            m.strip(mat, strip)

    @staticmethod
    def _box_truss(m, line, w, depth, *, tile=None, side=None):
        """A box truss hanging under a line of points: two latticed sides and a latticed bottom."""
        P = [np.array(p, float) for p in line]
        s = [0.0] + list(np.cumsum([math.np_norm(b - a) for a, b in zip(P[:-1], P[1:])]))
        tile = tile or depth * 2.0
        # whole lattice bays between the ends
        bays = max(1, round(s[-1] / tile))
        us = [x / s[-1] * bays for x in s]
        d = P[-1] - P[0]
        n = np.array([-d[2], 0.0, d[0]]) if side is None else np.array(side, float)
        n /= math.np_norm(n)
        dn = np.array([0.0, depth, 0.0])
        for sgn in (-1, 1):
            hi = [tuple(p + n * sgn * w / 2) for p in P]
            lo = [tuple(p + n * sgn * w / 2 - dn) for p in P]
            m.grid("usb_truss", [lo, hi], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]],
                   facing=lambda p_, n_=n * sgn: n_)
        a = [tuple(p - n * w / 2 - dn) for p in P]
        b = [tuple(p + n * w / 2 - dn) for p in P]
        m.grid("usb_truss", [a, b], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]], facing=down)

    # -- the bowl ------------------------------------------------------------------------------------------------------
    def _bowl_all(self):
        Q = self.Q
        base = self.meshes.setdefault("usb_bowl_base", Mesh("usb_bowl_base"))
        h = 1.5
        self._field_wall(base, h)
        # behind the wall: the field suites' dark fronts under the south and east rows, a plain wall under the rest
        for key, y, mat in (("low_e", 3.0, "LIGHT_usb_glass"), ("low_s1", 3.1, "LIGHT_usb_glass"), ("low_se", 3.1, "LIGHT_usb_glass"),
                            ("low_sw", 3.1, "LIGHT_usb_glass"), ("low_w", 2.6, "usb_wall"),
                            ("low_n", 2.6, "usb_wall")):
            f = Q[key]["front"]
            wall = _mitred(f, -1.2)
            self._ledge2(base, "usb_concrete", wall, f, h, h, up)
            if mat == "usb_wall":
                self._wall(base, mat, f, h - 0.3, Q[key]["y0"], per_m=0.0, u0=self.WALL_PLAIN[0], v=self.WALL_PLAIN[1:])      # plain purple
            else:
                self._wall(base, mat, f, h, y, v=(0.85, 0.2))
                self._wall(base, "usb_concrete", f, y, Q[key]["y0"])
        self._deck("usb_low_e", Q["low_e"], key="low_e", ceiling=(0.78, 17.9))
        self._deck("usb_low_w", Q["low_w"], key="low_w")
        self._deck("usb_low_n", Q["low_n"], key="low_n", ceiling=(0.93, 17.9))
        self._deck("usb_low_s1", Q["low_s1"], key="low_s1", ceiling=(0.86, 9.6))
        for k in ("low_se", "low_sw"):
            self._deck("usb_low_s1", Q[k], key=k, ceiling=(0.70, 9.6))
            self._wall(base, "usb_black", Q[k]["back"], Q[k]["y1"], 9.9)
        for x in (self.st["low_se"][-1], self.st["low_sw"][0]):
            self._rail_wall(base, Q["low_se"], x)
        self._deck("usb_low_s2", Q["low_s2"], key="low_s2", ceiling=(0.86, 17.9))
        for i in (3, 8):
            self._rail_wall(base, Q["low_s2"], self.st["low_s2"][i])
        self._parapets(base)
        # the south stands' purple back walls, the suites in the recess over them and the black fascia between the stands
        s1, s2 = Q["low_s1"], Q["low_s2"]
        self._banner(base, s1["back"], s1["y1"], 0.8, 2.2, per_m=1 / 22.4, v=(0.49, 0.01))
        rec = _mitred(s1["back"], 2.6)
        self._ledge2(base, "usb_concrete", s1["back"], rec, s1["y1"] + 2.2, s1["y1"] + 2.2, up)
        self._wall(base, "LIGHT_usb_glass", rec, s1["y1"] + 2.2, 9.9, v=(0.6, 0.4))
        fas = _mitred(s2["front"], -0.35)
        self._ledge2(base, "usb_concrete", fas, _mitred(s2["front"], 5.0), 9.7, 9.7, down)
        self._wall(base, "usb_concrete", fas, 9.7, s2["y0"] + 0.1, v=(0.5, 0.35))
        for k, (za, zb) in enumerate(((-8.7, -15.7), (-21.2, -28.3), (-33.5, -40.5), (-45.4, -52.3))):
            zs, xs = [p_[1] for p_ in fas][::-1], [p_[0] for p_ in fas][::-1]
            A, B = ((float(np.interp(z_, zs, xs)) + 0.12, z_) for z_ in (zb, za))          # the viewer's left is west here
            u0, v0 = 0.5 * (k % 2), 0.5 + 0.25 * (k // 2)
            P = [(A[0], 9.15, A[1]), (B[0], 9.15, B[1]), (B[0], 10.5, B[1]), (A[0], 10.5, A[1])]
            m_ = np.array([1.0, 0.0, 0.0])
            base.quad("LIGHT_usb_tiles", *(P[1], P[0], P[3], P[2]), (u0 + 0.004, v0 + 0.245), (u0 + 0.496, v0 + 0.245), (u0 + 0.496, v0 + 0.005),
                      (u0 + 0.004, v0 + 0.005), facing=lambda p_: m_)
        self._ledge2(base, "usb_concrete", fas, s2["front"], s2["y0"] + 0.1, s2["y0"], up)
        # the lower bowl's back: purple band, suites behind glass, under the 200 level
        for key, purple in (("low_s2", 1.8), ("low_n", 0.0), ("low_e", 0.0)):
            q = Q[key]
            back = list(q["back"])
            y = q["y1"]
            if purple:
                self._banner(base, back, y, 0.4, purple, per_m=1 / 22.4, v=(0.49, 0.01))
            rec = _mitred(back, 4.0)
            self._ledge2(base, "usb_concrete", back, rec, y + purple, y + purple, up)
            self._wall(base, "LIGHT_usb_glass", rec, y + purple, 18.2, v=(0.95, 0.1))
            if key == "low_n":
                # the north suites' lit fascia over the concourse: the venue's wordmark and the partners (2026 broadcast)
                fas = _mitred(back, 0.6)
                self._wall(base, "LIGHT_usb_ads", fas, 14.2, 16.3, per_m=1 / 33.6, v=(0.49, 0.01), u0=0.74)      # both ends between two words
                self._ledge2(base, "usb_concrete", fas, rec, 16.3, 16.3, up)
                self._ledge2(base, "usb_concrete", fas, rec, 14.2, 14.2, down)

    #: the field wall's signs in the ``usb_wall`` picture: (u from, u to, v bottom, v top), and the plain vinyl beside them
    WALL_ART = {"skol": (0.004, 0.996, 0.245, 0.005), "horns": (0.004, 0.496, 0.495, 0.255), "clock": (0.506, 0.690, 0.495, 0.255),
                "play": (0.700, 0.816, 0.495, 0.255)}
    WALL_PLAIN = (0.92, 0.49, 0.26)
    #: where the wall carries them (2026 broadcast, the camera solved on the goal posts and the yard numbers): kind, the
    #: middle in plan, the length and the height. The west end is the east end turned round (2018 and 2024 frames); the
    #: sidelines' lettering stands clear of the benches.
    WALL_SIGNS = (("skol", (0.2, 60.8), 7.6, 1.5), ("horns", (14.5, 60.8), 7.0, 1.5), ("clock", (9.0, 60.8), 3.4, 2.0),
                  ("play", (-10.45, 60.8), 2.1, 2.0), ("gap", (-14.75, 60.8), 6.1, 0.0), ("horns", (-21.5, 60.8), 3.6, 1.5),
                  ("skol", (0.0, -60.2), 7.6, 1.5), ("horns", (-14.5, -60.2), 7.0, 1.5), ("clock", (-9.0, -60.2), 3.4, 2.0),
                  ("play", (10.45, -60.2), 2.1, 2.0), ("horns", (18.6, -60.2), 7.0, 1.5),
                  ("skol", (37.9, 27.0), 7.6, 1.5), ("skol", (37.9, -27.0), 7.6, 1.5), ("horns", (35.6, 41.7), 7.0, 1.5), ("horns", (35.6, -41.7), 7.0, 1.5),
                  ("skol", (-37.7, 25.5), 7.6, 1.5), ("skol", (-37.7, -25.5), 7.6, 1.5), ("horns", (-35.6, 40.2), 7.0, 1.5), ("horns", (-35.6, -40.2), 7.0, 1.5))

    def _field_wall(self, m, h):
        """The padded purple wall round the field with its lettering, the clubs' white panels, the game clock and the play
        clock at either end; a plain cap and back, so no lettering reads reversed from the front rows."""
        W = [np.array(p, float) for p in self.Q["wall"]]
        W.append(W[0])
        signs = {}
        for kind, at, length, high in self.WALL_SIGNS:
            best = None
            for i, (a, b) in enumerate(zip(W[:-1], W[1:])):
                L = math.dist(a, b)
                d = (b - a) / L
                t = min(max(float(math.np_dot(np.array(at) - a, d)), length / 2), L - length / 2)
                gap = math.dist(a + d * t, at)
                if best is None or gap < best[0]:
                    best = (gap, i, t)
            signs.setdefault(best[1], []).append((best[2] - length / 2, best[2] + length / 2, kind, high))
        pu, pb, pt = self.WALL_PLAIN
        inner = _mitred(W, 0.3)
        inner[-1] = inner[0] = tuple((a_ + b_) / 2.0 for a_, b_ in zip(inner[0], inner[-1]))
        self.wall_clocks = {}
        for i, (a, b) in enumerate(zip(W[:-1], W[1:])):
            L = math.dist(a, b)
            d = (b - a) / L
            ia, ib = np.array(inner[i]), np.array(inner[i + 1])
            cuts, at = [], 0.0
            for t0, t1, kind, high in sorted(signs.get(i, ())):
                if t0 - at > 0.05:
                    cuts.append((at, t0, None, h))
                cuts.append((t0, t1, kind, high))
                at = t1
            if L - at > 0.05:
                cuts.append((at, L, None, h))
            for t0, t1, kind, high in cuts:
                if kind == "gap":
                    continue
                p, q = a + d * t0, a + d * t1
                ip, iq = ia + (ib - ia) * (t0 / L), ia + (ib - ia) * (t1 / L)
                u0, u1, vb, vt = self.WALL_ART[kind] if kind else (pu, pu, pb, pt)
                m.quad("usb_wall", (p[0], 0.0, p[1]), (q[0], 0.0, q[1]), (q[0], high, q[1]), (p[0], high, p[1]),
                       (u0, vb), (u1, vb), (u1, vt), (u0, vt), facing=toward_field)
                m.grid("usb_wall", [[(p[0], high, p[1]), (q[0], high, q[1])], [(ip[0], high, ip[1]), (iq[0], high, iq[1])],
                                    [(ip[0], 0.0, ip[1]), (iq[0], 0.0, iq[1])]], [[(pu, pb)] * 2, [(pu, pt)] * 2, [(pu, pb)] * 2],
                       facing=lambda p_: np.array([p_[0] * 0.01, 1.0, p_[2] * 0.01]))
                if high > h:                                                      # the clock boxes' cheeks over the wall
                    for e, g, sg in ((p, ip, -1.0), (q, iq, 1.0)):
                        m.quad("usb_wall", (e[0], h, e[1]), (g[0], h, g[1]), (g[0], high, g[1]), (e[0], high, e[1]),
                               (pu, pb), (pu, pb), (pu, pt), (pu, pt), facing=lambda p_, v=np.array([d[0] * sg, 0.0, d[1] * sg]): v)
                if kind in ("clock", "play"):
                    out = np.array([d[1], 0.0, -d[0]])
                    c = (p + q) / 2
                    out = out if out[0] * c[0] + out[2] * c[1] < 0 else -out
                    self.wall_clocks[(kind, 1 if c[1] > 0 else -1)] = dict(
                        centre=np.array([c[0], high / 2, c[1]]) + out * 0.06, right=np.array([d[0], 0.0, d[1]]))

    def _parapets(self, m):
        """The four sloping side walls where an end's deep stand rises past a sideline's lower rows."""
        Q = self.Q
        for key, end in (("low_e", 0), ("low_e", -1), ("low_w", 0), ("low_w", -1)):
            q = Q[key]
            f, b = np.array(q["front"][end]), np.array(q["back"][end])
            rows = [0.0, 0.5, 1.0]
            line, lo, hi = [], [], []
            c = q["curve"]
            for t in rows:
                p = f + (b - f) * t
                y = q["y0"] + (q["y1"] - q["y0"]) * (t * (1 - c) + c * t * t)
                line.append(tuple(p)); hi.append(y + 1.6); lo.append(max(0.0, y - 5.2))
            s = _run_lengths(line)
            us = [x / s[-1] for x in s]
            zdir = -1.0 if q["front"][end][1] > 0 else 1.0           # toward midfield
            left_is_front = (f[0] > 0) == (zdir > 0)
            uf = us if left_is_front else [1.0 - u for u in us]
            for sgn, mat in ((1.0, "LIGHT_usb_mural"), (-1.0, "usb_concrete")):
                off = sgn * zdir * 0.12
                pts = [[(x, y, z + off) for (x, z), y in zip(line, ys)] for ys in (lo, [y - 2.8 for y in hi], hi)]
                if sgn > 0:
                    m.grid("usb_concrete", pts[:2], [[(u, 0.9) for u in us], [(u, 0.5) for u in us]],
                           facing=lambda p_, d=zdir: np.array([0.0, 0.0, d]))
                    v1, v0 = (0.49, 0.01) if f[0] > 0 else (0.99, 0.51)
                    m.grid(mat, pts[1:], [[(u, v1) for u in uf], [(u, v0) for u in uf]],
                           facing=lambda p_, d=zdir: np.array([0.0, 0.0, d]))
                else:
                    m.grid(mat, [pts[0], pts[2]], [[(u, 0.9) for u in us], [(u, 0.1) for u in us]],
                           facing=lambda p_, d=zdir: np.array([0.0, 0.0, -d]))

    def _upper_levels(self):
        """The 200 level, the suites over it, the loft rows, the lit concourse and the 300 level, north and south."""
        Q = self.Q
        for side in ("n", "s"):
            m = self.meshes.setdefault(f"usb_tiers_{side}", Mesh(f"usb_tiers_{side}"))
            mid, upq, loft = Q[f"mid_{side}"], Q[f"up_{side}"], Q["loft"]
            f2 = list(mid["front"])
            b2 = _mitred(f2, mid["depth"])
            edge2 = _mitred(f2, -0.4)
            skip = (0, 1, 2) if side == "n" else ()                                  # the table terraces
            st = self._deck(f"usb_mid_{side}", mid, key=f"mid_{side}", ceiling=(0.80, 30.5), skip=skip)
            for i in mid["walls"]:
                self._rail_wall(m, mid, st[i])
            self._wall(m, "LIGHT_usb_ads", edge2, 18.0, 19.6, per_m=1 / 25.6, v=(0.99, 0.51))
            self._ledge2(m, "usb_concrete", edge2, f2, 19.6, mid["y0"], up)
            self._ledge2(m, "usb_concrete", edge2, _mitred(f2, 9.0), 18.0, 18.0, down)
            if side == "n":
                self._terraces(m, st[:len(skip) + 1], mid)
            y = mid["y1"]
            self._banner(m, b2, y, 1.1, 2.9, per_m=1 / 27.0, v=(0.49, 0.01), u0=self.BANNER_START[side])
            rec = _mitred(f2, mid["depth"] + 2.6)
            self._ledge2(m, "usb_concrete", b2, rec, y + 2.9, y + 2.9, up)
            self._wall(m, "LIGHT_usb_glass", rec, y + 2.9, 31.0, v=(0.70, 0.12))
            # the loft: ribbon, four rows, the concourse behind them
            f3 = list(upq["front"])
            lf = _mitred(f3, loft["inset"])
            q = dict(front=lf, depth=loft["depth"], y0=loft["y0"], y1=loft["y1"], rows=loft["rows"])
            le = _mitred(f3, loft["inset"] - 0.4)
            self._wall(m, "LIGHT_usb_ads", le, 30.7, 32.3, per_m=1 / 25.6, v=(0.99, 0.51), u0=0.4)
            self._ledge2(m, "usb_concrete", le, lf, 32.3, loft["y0"], up)
            self._ledge2(m, "usb_concrete", le, _mitred(f3, loft["recess"] + 2.0), 30.7, 30.7, down)
            self._deck(f"usb_loft_{side}", q, ceiling=(0.0, 35.0))
            lb = _mitred(f3, loft["inset"] + loft["depth"])
            rc = _mitred(f3, loft["recess"])
            self._ledge2(m, "usb_concrete", lb, rc, loft["y1"], loft["y1"], up)
            self._wall(m, "LIGHT_usb_concourse", rc, loft["y1"], 35.3, v=(0.95, 0.35))
            # the 300 level: the white edge, its underside, the seats
            e3 = _mitred(f3, -0.4)
            self._wall(m, "usb_concrete", e3, 35.2, 36.5, v=(0.4, 0.1))
            self._ledge2(m, "usb_concrete", e3, f3, 36.5, upq["y0"], up)
            self._honor_plates(m, side, self.st[f"up_{side}"])
            self._ledge2(m, "usb_concrete", e3, rc, 35.2, 35.2, down)
            self._deck(f"usb_up_{side}", upq, key=f"up_{side}")
            self._deck_ends(m, mid, 18.0)
            self._deck_ends(m, upq, 35.2, rail=1.0)
            self._deck_ends(m, dict(q, y1=loft["y1"]), 30.7)
            self._top_wall(m, upq)
            self._light_truss(side)

    def _deck_ends(self, m, q, floor, rail=0.6):
        """The side wall that closes a stand at each of its ends, down to ``floor`` or to its underside's slope."""
        front, back = q["front"], q.get("back") or _mitred(q["front"], q["depth"])
        for i, j in ((0, 1), (-1, -2)):
            f, b = front[i], back[i]
            inside = np.array([front[j][0] - f[0], 0.0, front[j][1] - f[1]])
            y0, y1 = q["y0"], q["y1"]
            lo = [(f[0], floor, f[1]), (b[0], max(floor, y1 - 3.2), b[1])]
            hi = [(f[0], y0 + rail, f[1]), (b[0], y1 + rail, b[1])]
            uv = [[(0.0, 0.9), (1.4, 0.9)], [(0.0, 0.1), (1.4, 0.1)]]
            m.grid("usb_concrete", [lo, hi], uv, facing=lambda p_, v=inside: v)

    def _terraces(self, m, st, q):
        """The white table terraces at the club level's north-west corner: six steps in place of the seats."""
        n = 6
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            row = lambda t, dy: [(f[0] + (b[0] - f[0]) * t, q["y0"] + (q["y1"] - q["y0"]) * t + dy, f[1] + (b[1] - f[1]) * t)  # noqa: E731
                                 for f, b in (x[:2] for x in st)]
            lo, hi, bk = row(t0, 0.55), row(t0, 1.05), row(t1, 0.40)
            u = [i * 1.0 for i in range(len(st))]
            m.grid("usb_white", [lo, hi], [[(x, 0.9) for x in u], [(x, 0.1) for x in u]], facing=toward_field)
            m.grid("usb_dark", [[(x, y - 0.35, z) for x, y, z in hi], bk], [[(x, 0.9) for x in u], [(x, 0.1) for x in u]],
                   facing=up_toward_field)

    def _top_wall(self, m, q):
        """Behind the 300 level: the walk, the back wall, and the windows between concrete columns up to the ceiling."""
        Q = self.Q
        b = _mitred(q["front"], q["depth"])
        w = _mitred(q["front"], q["depth"] + Q["walk"])
        y = q["y1"]
        self._ledge2(m, "usb_concrete", b, w, y, y, up)
        # more points along the line, so its top follows the ceiling
        line = []
        for p0, p1 in zip(w[:-1], w[1:]):
            k = max(1, int(round(math.dist(p0, p1) / 14.0)))
            line += [tuple(a + (c - a) * i / k for a, c in zip(p0, p1)) for i in range(k)]
        line.append(w[-1])
        tops = [self.roof_under(*p) + 0.3 for p in line]
        sill = [min(y + 2.0, t) for t in tops]
        self._wall(m, "usb_panel_in", line, y, sill)
        s = _run_lengths(line)
        lo = [(p[0], a, p[1]) for p, a in zip(line, sill)]
        hi = [(p[0], a, p[1]) for p, a in zip(line, tops)]
        m.grid("LIGHT_usb_clerestory", [lo, hi], [[(x / 9.0, (t - a) / 9.0) for x, t, a in zip(s, tops, sill)],
                                                 [(x / 9.0, 0.0) for x in s]], facing=toward_field)
        c = Q["column"]
        n = max(2, int(round(s[-1] / c["every"])))
        for k in range(n + 1):
            x = s[-1] * k / n
            px, pz = np.interp(x, s, [p[0] for p in line]), np.interp(x, s, [p[1] for p in line])
            x1 = min(x + 0.5, s[-1])
            x0 = x1 - 0.5
            tx = np.array([np.interp(x1, s, [p[0] for p in line]) - np.interp(x0, s, [p[0] for p in line]),
                           np.interp(x1, s, [p[1] for p in line]) - np.interp(x0, s, [p[1] for p in line])])
            tx /= math.np_norm(tx)
            nin = np.array([-tx[1], tx[0]])
            if float(nin[0] * px + nin[1] * pz) > 0:
                nin = -nin
            o = np.array([px, pz])
            ring = [o - tx * c["w"] / 2, o - tx * c["w"] / 2 + nin * c["d"], o + tx * c["w"] / 2 + nin * c["d"], o + tx * c["w"] / 2]
            top = self.roof_under(float(px), float(pz))
            m.grid("usb_concrete", [[(p[0], y, p[1]) for p in ring], [(p[0], top, p[1]) for p in ring]],
                   [[(0.05 + 0.1 * i, 0.9) for i in range(4)], [(0.05 + 0.1 * i, 0.1) for i in range(4)]],
                   facing=lambda p_, n_=nin: np.array([n_[0], 0.0, n_[1]]))

    def _light_truss(self, side):
        """The catwalk truss over the front of the top deck with its unbroken row of floodlights: from past the deck's west end
        round to the east signs, rising to the west with the roof (2016, 2018 and 2024 camera solves)."""
        q = self.Q["lights"]
        path = q["path"] if side == "s" else q["north"]
        line, ys = [(p[0], p[2]) for p in path], [p[1] for p in path]
        m = self.meshes.setdefault("usb_lights", Mesh("usb_lights"))
        P = [(x, y + q["h"], z) for x, y, z in path]
        for a, b in zip(P[:-1], P[1:]):
            self._box_truss(m, [a, b], q["w"], q["h"], tile=3.4)
        inner, up_ = _mitred(line, -q["w"] / 2 - 0.15), _mitred(line, -q["w"] / 2 - 0.75)
        s = _run_lengths(inner)
        lo = [(p[0], y - 0.25, p[1]) for p, y in zip(inner, ys)]
        hi = [(p[0], y + 0.75, p[1]) for p, y in zip(up_, ys)]
        m.grid("LIGHT_usb_lights", [lo, hi], [[(x / 6.0, 1.0) for x in s], [(x / 6.0, 0.0) for x in s]], facing=toward_field)
        n = max(2, int(round(s[-1] / q["every"])))
        for k in range(n):
            x = s[-1] * (k + 0.5) / n
            self.light_points.append((float(np.interp(x, s, [p[0] for p in inner])), float(np.interp(x, s, ys)),
                                      float(np.interp(x, s, [p[1] for p in inner]))))

    # -- the two ends ----------------------------------------------------------------------------------------------------
    #: the Ring of Honor's plates under the 300 level's stair feet, east to west (2026 and 2024 frames for the south side):
    #: the stations that carry one, and the first row of the ``usb_honor`` picture for the side
    HONOR = dict(s=tuple(range(10, 21)), n=tuple(range(18, 7, -1)))

    def _honor_plates(self, m, side, st):
        for k, i in enumerate(self.HONOR[side]):
            (fx, fz), (bx, bz) = st[i][0], st[i][1]
            o = np.array([fx - bx, fz - bz])
            o /= math.np_norm(o)
            r_ = np.array([-o[1], o[0]])
            c = np.array([fx, fz]) + o * 0.62
            centre = np.array([c[0], 0.0, c[1]])
            if float(math.np_dot(np.cross(-np.array([o[0], 0.0, o[1]]), (0.0, 1.0, 0.0)), np.array([r_[0], 0.0, r_[1]]))) < 0:
                r_ = -r_
            e = np.array([r_[0], 0.0, r_[1]]) * 1.75
            k += 0 if side == "s" else 11
            u0, v0 = k % 6 / 6.0, k // 6 / 4.0
            lo, hi = centre + [0.0, 35.75, 0.0], centre + [0.0, 36.75, 0.0]
            m.quad("usb_honor", lo - e, lo + e, hi + e, hi - e, (u0 + 0.002, v0 + 0.24), (u0 + 0.164, v0 + 0.24), (u0 + 0.164, v0 + 0.01),
                   (u0 + 0.002, v0 + 0.01), facing=lambda p_, f=np.array([o[0], 0.0, o[1]]): f)
        # the wide title plate, "Minnesota Vikings Ring of Honor", between two of them
        (ax, az), (bx, bz) = st[13][0], st[14][0]
        if side == "s":
            a, b = np.array([ax + 0.62, 0.0, az]), np.array([bx + 0.62, 0.0, bz])
            a, b = a + (b - a) * 0.20, a + (b - a) * 0.76
            m.quad("usb_wall", b + [0, 35.4, 0], a + [0, 35.4, 0], a + [0, 36.3, 0], b + [0, 36.3, 0], (0.996, 0.62), (0.504, 0.62), (0.504, 0.505),
                   (0.996, 0.505), facing=lambda p_: np.array([1.0, 0.0, 0.0]))

    def _east_slot(self):
        """The east end's middle: the tall window between the two halves of the upper decks, the concourses behind the
        video board, and the tunnel."""
        Q = self.Q
        m = self.meshes.setdefault("usb_east", Mesh("usb_east"))
        un, us = Q["up_n"], Q["up_s"]
        xn, xs = un["front"][-1][0], us["front"][0][0]
        z = 126.0
        cols = [xn + 6.0, 0.5 * (xn + xs), xs - 6.0]
        m.grid("LIGHT_usb_clerestory", [[(x, 16.0, z) for x in cols], [(x, self.roof_under(x, z), z) for x in cols]],
               [[(k * 1.4, 4.0) for k in range(3)], [(k * 1.4, 0.0) for k in range(3)]], facing=toward_field)
        for x, d in ((xn + 0.05, -1.0), (xs - 0.05, 1.0)):
            za, zb = 100.0 + un["depth"], z
            m.grid("usb_panel_in", [[(x, 18.0, za), (x, 18.0, zb)], [(x, self.roof_under(x, za), za), (x, self.roof_under(x, zb), zb)]],
                   [[(0.0, 4.0), (1.0, 4.0)], [(0.0, 0.0), (1.0, 0.0)]], facing=lambda p_, d_=d: np.array([d_, 0.0, 0.0]))
        # behind the board: two dark floors of concourse from the lower stand's back to the top deck's underside
        x0, x1 = Q["mid_n"]["front"][-1][0], Q["mid_s"]["front"][0][0]
        for ya, yb in ((16.0, 25.5), (25.5, 35.2)):
            m.grid("LIGHT_usb_concourse", [[(x0, ya, 107.0), (x1, ya, 107.0)], [(x0, yb, 107.0), (x1, yb, 107.0)]],
                   [[(0.0, 1.0), (4.0, 1.0)], [(0.0, 0.0), (4.0, 0.0)]], facing=toward_field)
        m.grid("usb_concrete", [[(x0, 25.5, 99.5), (x1, 25.5, 99.5)], [(x0, 25.5, 107.0), (x1, 25.5, 107.0)]],
               [[(0, 0), (4, 0)], [(0, 0.5), (4, 0.5)]], facing=down)
        m.grid("usb_concrete", [[(x0, 24.6, 99.5), (x1, 24.6, 99.5)], [(x0, 25.6, 99.5), (x1, 25.6, 99.5)]],
               [[(0, 0.4), (4, 0.4)], [(0, 0.1), (4, 0.1)]], facing=toward_field)
        # the tunnel under its purple canopy, right of the uprights as seen from the west
        # its place and the low corner tunnel's from the solved 2026 broadcast frame
        for a, b, zt, y0, y1, zb in ((-11.9, -17.6, 61.0, 3.05, 5.4, 63.0), (31.6, 26.0, 60.4, 2.6, 3.7, 62.0)):
            m.quad("usb_portal", (a, 0.0, zt + 0.6), (b, 0.0, zt + 0.6), (b, y0, zt + 0.6), (a, y0, zt + 0.6), (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=toward_field)
            m.quad("usb_wall", (a, y0, zt), (b, y0, zt), (b, y1, zb), (a, y1, zb), (0.004, 0.995), (0.496, 0.995), (0.496, 0.505), (0.004, 0.505),
                   facing=toward_field)
            m.quad("usb_dark", (a, y0 - 0.05, zt), (b, y0 - 0.05, zt), (b, y1 - 0.05, zb + 0.1), (a, y1 - 0.05, zb + 0.1), (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=down)
            for x, d in ((a, 1.0), (b, -1.0)):
                m.grid("usb_concrete", [[(x, 0.0, zt), (x, 0.0, zt + 4.0)], [(x, y0, zt), (x, y1, zt + 4.0)]],
                       [[(0, 1), (0.6, 1)], [(0, 0), (0.6, 0)]], facing=lambda p_, d_=d: np.array([d_, 0.0, 0.0]))

    def _west_end(self):
        """The main concourse from the west stand's back to the glass, its rail, and the frame that carries the Polaris
        sign and a ribbon board beside the video board."""
        Q = self.Q
        m = self.meshes.setdefault("usb_west", Mesh("usb_west"))
        back = list(Q["low_w"]["back"])
        y = Q["low_w"]["y1"]
        far = [(-112.0, -49.5), (-91.0, -109.4), (-37.6, -120.4), (-16.0, -124.8), (4.7, -129.0), (36.0, -174.8), (104.6, -96.0), (115.5, -86.0)]
        # one point of the glass side for every point of the stand's back
        g, h = _run_lengths(far), _run_lengths(back)
        far = [(float(np.interp(v / h[-1] * g[-1], g, [p[0] for p in far])), float(np.interp(v / h[-1] * g[-1], g, [p[1] for p in far])))
               for v in h]
        m.grid("usb_concrete", [[(p[0], y, p[1]) for p in back], [(p[0], y + 0.4, p[1]) for p in far]],
               [[(p[0] / 8, p[1] / 8) for p in back], [(p[0] / 8, p[1] / 8) for p in far]], facing=up)
        self._wall(m, "usb_black", back, y, y + 1.0)
        S = {"usb_truss": (0.01, 0.01)}
        a, b = np.array([-48.0, -84.0]), np.array([-25.5, -101.0])
        d = (b - a) / math.np_norm(b - a)
        n = np.array([-d[1], d[0]])
        n = n if float(math.np_dot(n, a)) < 0 else -n
        for t in (0.02, 0.36, 0.70, 1.0):
            p = a + (b - a) * t
            self._tube(m, "usb_truss", [(p[0], y, p[1]), (p[0], 41.0, p[1])], 0.28, S["usb_truss"])
        for h in (24.0, 34.0, 41.0):
            self._tube(m, "usb_truss", [(a[0], h, a[1]), (b[0], h, b[1])], 0.25, S["usb_truss"])
        line = [tuple(a + n * 0.5), tuple(b + n * 0.5)]
        self._wall(m, "LIGHT_usb_ads", line, 29.6, 32.2, per_m=1 / 41.6, v=(0.99, 0.51), u0=0.06)
        s0, s1 = b + (a - b) * 0.36, b + (a - b) * 0.70
        self._wall(m, "LIGHT_usb_polaris", [tuple(s1 + n * 0.45), tuple(s0 + n * 0.45)], 36.0, 38.4, per_m=1 / math.dist(s0, s1), v=(0.49, 0.01))
        # north of the board: two walkways from the ridge mast to the table terraces, a dark wall between them, HYUNDAI on it (2026)
        A, B = np.array([22.9, -101.0]), np.array([31.8, -95.2])
        for y0 in (20.6, 26.0):
            self._wall(m, "usb_concrete", [tuple(A), tuple(B)], y0, y0 + 0.9)
            m.quad("usb_concrete", (A[0], y0 + 0.9, A[1]), (B[0], y0 + 0.9, B[1]), (B[0] + 1.2, y0 + 0.9, B[1] - 1.8), (A[0] + 1.2, y0 + 0.9, A[1] - 1.8),
                   (0, 0), (1.3, 0), (1.3, 0.25), (0, 0.25), facing=up)
        side = np.array([0.55, -0.84]) * 0.3
        self._wall(m, "usb_black", [tuple(A + (B - A) * 0.33 + side), tuple(B + side)], 21.5, 26.0)
        S0, S1 = A + (B - A) * 0.40 + side * 0.4, A + (B - A) * 0.97 + side * 0.4
        self._wall(m, "LIGHT_usb_polaris", [tuple(S0), tuple(S1)], 21.8, 23.3, per_m=1 / math.dist(S0, S1), v=(0.99, 0.51))
        self._wall(m, "usb_black", [tuple(a - n * 0.2), tuple(b - n * 0.2)], 29.6, 32.2, facing=lambda p_: np.array([-n[0], 0.0, -n[1]]))
        self._wall(m, "usb_black", [tuple(s1 - n * 0.2), tuple(s0 - n * 0.2)], 36.0, 38.4, facing=lambda p_: np.array([-n[0], 0.0, -n[1]]))

    # -- the roof's inside ------------------------------------------------------------------------------------------------
    def _roof(self):
        """The outside as before; the inside is its own ceiling (see ``roof_under``) on the ridge's measured line."""
        super()._roof()
        # the top as the 2018 aerials show it: the clear ETFE from a slim gutter at the south and west edges to the ridge, and
        # the metal deck from the ridge north and out over the prow
        top_s = self.meshes["usb_roof_top"] = Mesh("usb_roof_top")
        uv = lambda row: [(x / 12.0, z / 12.0) for x, _y, z in row]  # noqa: E731
        clear, metal, gutter = [], [], []
        for z, xa, xb in self._roof_stations():
            xr = 8.0 - 3.3 * min(max((130.0 - z) / 259.5, 0.0), 1.0)                          # the ETFE's upper edge: the gable's peak to A
            xt = self._ridge_at(z)[0]
            at = lambda x, z=z: (x, self.roof_top(x, z), z)  # noqa: E731
            if z > 128.0:                                                                     # the east edge itself, point for point
                east = sorted((float(p_[0]), float(p_[1])) for p_ in self.outline() if p_[1] > 126.0)
                edge = lambda q_: (q_[0], self.roof_top(q_[0], q_[2]), max(q_[2], float(np.interp(q_[0], [e[0] for e in east], [e[1] for e in east]))))  # noqa: E731
                for rows in (gutter, clear, metal):
                    rows.append([edge(q_) for q_ in rows[-1]])
                continue
            if abs(z + 129.5) < 0.2:                                                          # the glass's top corner A, where both begin
                gutter.append([at(xr - 0.30), at(xr - 0.28)])
                clear.append([at(xr - 0.28 + 0.14 * t) for t in (0.0, 1.0, 2.0)])
            elif z >= -129.6 and xa < xr - 0.3:
                g_ = min(1.8, 0.5 * (xr - xa))
                gutter.append([at(xa), at(xa + g_)])
                clear.append([at(xa + g_ + (xr - xa - g_) * t) for t in (0.0, 0.5, 1.0)])
            x0 = max(xa, xr) if z >= -129.6 else xa
            xt = min(max(xt, x0), xb)
            metal.append([at(x0), at(xt), at((xt + xb) / 2), at(xb)])
        for mat, rows in (("usb_zinc_top", gutter), ("usb_etfe_top", clear), ("usb_zinc_top", metal)):
            top_s.grid(mat, rows, [uv(r) for r in rows], facing=up)
        und = self.meshes["usb_roof_under"] = Mesh("usb_roof_under")
        for south in (True, False):
            rows, uvs = [], []
            for z, xa, xb in self._roof_stations():
                xr = self.ridge_x(z)
                # the ceiling ends at the walls' tops; past them the roof overhangs outside
                xa = max(xa, float(np.interp(z, (-110.0, -23.0, 107.0, 128.5), (-91.5, -111.0, -97.5, 1.5))) + 1.4)
                xb = min(xb, float(np.interp(z, (-93.0, -88.0, 61.0, 128.0, 128.6), (112.0, 112.5, 104.2, 60.0, 9.0))) - 1.4) if z > -93.0 else xb
                x0, x1 = (xa, min(xr, xb)) if south else (max(xr, xa), xb)
                if x1 - x0 < 0.5:
                    if len(rows) >= 2:
                        und.grid("usb_etfe_under" if south else "usb_roof_under", rows, uvs, facing=down)
                    rows, uvs = [], []
                    continue
                xs = [x0, x0 + 0.5 * (x1 - x0), x1]
                rows.append([(x, self.roof_under(x, z), z) for x in xs])
                uvs.append([(x / 12.0, z / 12.0) for x in xs])
            if len(rows) >= 2:
                und.grid("usb_etfe_under" if south else "usb_roof_under", rows, uvs, facing=down)

    def _truss(self):
        """The ridge truss, open and deep, and the leaning mast that carries each of its ends."""
        q = self.Q["ridge_truss"]
        m = self.meshes.setdefault("usb_truss", Mesh("usb_truss"))
        zs = np.linspace(q["z"][0], q["z"][1], 9)
        top = [(self.ridge_x(z), self.roof_under(self.ridge_x(z), z) - 0.2, float(z)) for z in zs]
        self._box_truss(m, top, q["w"], q["depth"], tile=14.0)
        for sx in (-1, 1):
            self._tube(m, "usb_truss", [(x + sx * q["w"] / 2, y - q["depth"], z) for x, y, z in top[::2]], 0.55)
        for foot, head in self.Q["masts"]:
            F, H = np.array(foot), np.array(head)
            hf, hh = 1.0, q["w"] / 2                        # narrow at the foot, the truss's own width at the head
            d = (H - F) / math.np_norm(H - F)
            w_ = np.array([1.0, 0.0, 0.0])
            v_ = np.cross(w_, d)
            ring = lambda c, h: [c + w_ * sx * h + v_ * sy * h for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]  # noqa: E731
            A, B = ring(F, hf), ring(H, hh)
            bays = max(2, round(math.dist(foot, head) / 6.0))
            for i in range(4):
                j = (i + 1) % 4
                out = (A[i] + A[j]) / 2 - F
                m.quad("usb_truss", A[i], A[j], B[j], B[i], (0, 0), (0, 1), (bays, 1), (bays, 0), facing=lambda p_, o=out: o)
                self._tube(m, "usb_truss", [A[i], B[i]], 0.22)

    def _queen_trusses(self):
        """The transverse trusses either side of the ridge: a box truss close under the roof and, hung under it, the slim
        lower chord of the queen's post in a shallow V on raking posts; and the lighter trusses along the building."""
        q = self.Q["truss"]
        m = self.meshes.setdefault("usb_trusses", Mesh("usb_trusses"))
        d = np.array(self.p["trusses"]["dir"], float)
        d /= math.np_norm(d)
        P = self.outline()
        depth_r = self.Q["ridge_truss"]["depth"]
        for zc in np.linspace(q["z"][0], q["z"][1], q["count"]):
            o = np.array([self.ridge_x(zc), zc])
            hits = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                e = b - a
                den = d[0] * (-e[1]) - d[1] * (-e[0])
                if abs(den) < 1e-12:
                    continue
                w = a - o
                t = (w[0] * (-e[1]) - w[1] * (-e[0])) / den
                u = (d[0] * w[1] - d[1] * w[0]) / den
                if 0 <= u <= 1:
                    hits.append(t)
            for far in (min(hits) + q["inset"], max(hits) - q["inset"]):
                if abs(far) < 25.0:
                    continue
                at = lambda t, dy=0.0: (float(o[0] + d[0] * far * t), self.roof_under(float(o[0] + d[0] * far * t), float(o[1] + d[1] * far * t)) - 0.25 - dy,  # noqa: E731,B023
                                        float(o[1] + d[1] * far * t))
                self._box_truss(m, [at(0.0), at(0.5), at(1.0)], q["w"], q["depth"], tile=5.6)
                low = q["depth"] + q["drop"]
                chord = [at(0.03, depth_r - 1.0), at(0.34, low), at(0.66, low), at(0.97, q["depth"] - 0.2)]
                self._tube(m, "usb_truss", chord, q["chord"] / 2)
                for t, lean in ((0.34, (-0.05, 0.05)), (0.66, (-0.05, 0.05))):
                    for k in lean:
                        self._tube(m, "usb_truss", [at(t, low), at(t + k, q["depth"] - 0.2)], 0.17)
        pq = self.Q["purlin"]
        zs = [-108.0, -40.0, 34.0, 106.0]
        for south in (True, False):
            for f in pq["at"]:
                line = []
                for z in zs:
                    xr = self.ridge_x(z)
                    x = xr + (-92.0 - xr) * f if south else xr + (92.0 - xr) * f
                    line.append((x, self.roof_under(x, z) - 0.25, z))
                self._box_truss(m, line, pq["w"], pq["depth"], tile=7.0, side=(1.0, 0.0, 0.0))

    # -- signs ------------------------------------------------------------------------------------------------------------
    def _board_sign(self, m, mat, q, box=None, v=(0.0, 1.0), back=True):
        """A flat sign of any four corners in an upright plane z = const, seen from the field (west): the texture covers the
        corners' bounding box (or ``box``: left x, right x, bottom, top), so its lettering keeps its shape."""
        c = [q[k] for k in ("tl", "tr", "br", "bl")]
        xs, ys = [p[0] for p in c], [p[1] for p in c]
        xl, xr, yb, yt = box or (max(xs), min(xs), min(ys), max(ys))
        uv = [((x - xl) / (xr - xl), v[0] + (v[1] - v[0]) * (yt - y) / (yt - yb)) for x, y in c]
        P = [(x, y, q["z"]) for x, y in c]
        m.quad(mat, P[3], P[2], P[1], P[0], uv[3], uv[2], uv[1], uv[0], facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        if back:
            B = [(x, y, q["z"] + 0.35) for x, y in c]
            m.quad("usb_black", B[3], B[2], B[1], B[0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: np.array([0.0, 0.0, 1.0]))

    def _east_signs(self):
        Q = self.Q
        m = self.meshes.setdefault("usb_east", Mesh("usb_east"))
        self._board_sign(m, "LIGHT_usb_panels", Q["sign_3m"], v=(0.004, 0.652), box=(50.6, 14.3, 49.8, 65.2))
        self._board_sign(m, "LIGHT_usb_blue_sign", Q["sign_usb"], box=(-0.2, -41.3, 47.0, 63.6))
        self._board_sign(m, "usb_navy", Q["strip_usb"])
        # the south club level's wordmark box on the ribbon's line (triangulated 2024, still there in 2026)
        for x0_, z0_, x1_, z1_ in ((-69.35, -5.5, -69.35, 4.6),):
            y0_, y1_ = 17.8, 20.0
            m.quad("LIGHT_usb_ads", (x0_, y0_, z1_), (x1_, y0_, z0_), (x1_, y1_, z0_), (x0_, y1_, z1_), (0.184, 0.49), (0.508, 0.49), (0.508, 0.01),
                   (0.184, 0.01), facing=lambda p_: np.array([1.0, 0.0, 0.0]))
            for z_, d_ in ((z0_, -1.0), (z1_, 1.0)):
                m.quad("usb_concrete", (x0_, y0_, z_), (x0_ - 1.2, y0_, z_), (x0_ - 1.2, y1_, z_), (x0_, y1_, z_), (0, 1), (1, 1), (1, 0), (0, 0),
                       facing=lambda p_, v=np.array([0.0, 0.0, d_]): v)
            m.quad("usb_concrete", (x0_, y1_, z0_), (x0_, y1_, z1_), (x0_ - 1.2, y1_, z1_), (x0_ - 1.2, y1_, z0_), (0, 1), (1, 1), (1, 0), (0, 0), facing=up)
        # the wordmark on the club ribbon left of the board
        z, y = Q["mid_n"]["front"][-1][1] - 0.55, 17.9
        m.quad("LIGHT_usb_ads", (12.9, y, z), (2.7, y, z), (2.7, y + 2.0, z), (12.9, y + 2.0, z), (0.184, 0.49), (0.508, 0.49), (0.508, 0.01),
               (0.184, 0.01), facing=toward_field)
        x0, z0, x1, z1, h, yl = self.p["east"]["panel_lol"]
        a, b = np.array([x0, z0]), np.array([x1, z1])
        d = (b - a) / math.np_norm(b - a)
        n = np.array([-d[1], d[0]])
        c = (a + b) / 2
        n = n if float(math.np_matmul(n, -c)) > 0 else -n
        self._panel(m, "LIGHT_usb_panels", (c[0], yl, c[1]), (n[0], 0.0, n[1]), math.dist(a, b), h, (0.665, 0.995))

    def flag_top(self, x, z):
        return self.Q["flag"]["top"]

    # -- the outside, measured ----------------------------------------------------------------------------------------------
    #: The shell's folds (metres; stadiums/STATUS_domes.md): seven outside photographs, 2017 to 2025, solved together with the
    #: outline's corners and the published heights (rms 0.3 to 6 px). A, C, T: the great glass's top corners and the prow's tip;
    #: Cb, F: the glass's feet; M, R, Q: the grey facet of the north-west front; KT, KB, Z: the south front's first fold;
    #: W1, F2, F3: the south-east fold; OT, OB, OL: the glazed opening under the south front; EL, ER, GL, GR: the east gable's
    #: glass. E2, N1, F4, F5, NT, NB: the
    #: north-east corner's two folds and the opening under the north front.
    SHELL = dict(T=(36.0, 99.5, -175.8), A=(4.7, 88.5, -129.5), C=(-91.5, 65.8, -109.9), Cb=(-90.0, 16.5, -110.2), F=(20.0, 16.5, -134.0),
                 P1=(34.0, 90.0, -171.4), M=(31.3, 77.8, -166.0), L=(107.6, 65.0, -93.0), R=(112.5, 61.5, -88.0), Q=(108.0, 16.5, -113.0),
                 Qi=(98.0, 16.5, -105.0), KT=(-111.0, 50.1, -23.0), KB=(-118.0, 16.5, -41.5), Z=(-112.6, 16.5, -48.0),
                 W1=(-97.5, 49.7, 107.0), F2=(-102.3, 16.5, 92.2), F3=(-61.4, 16.5, 123.8), OT=(-98.3, 43.0, 99.0), OB=(-105.0, 16.5, 64.5),
                 OL=(-111.6, 18.6, -8.0), EL=(1.5, 70.9, 128.5), ER=(9.2, 71.0, 128.5), GL=(-18.8, 16.5, 135.0), GR=(21.2, 16.5, 129.6),
                 N1=(104.2, 52.4, 61.0), E2=(60.0, 57.5, 128.0), F4=(63.0, 16.5, 129.6), F5=(105.5, 16.5, 85.0), NT=(104.8, 44.0, 54.0), NB=(108.6, 16.5, 16.0),
                 NL=(109.5, 18.6, -84.0), NQ=(112.0, 16.5, -96.0))
    #: how far the roof's edge beam hangs below the roof at the outline's points nearest these corners
    BEAM = ((-91.5, -109.9, 0.0), (-115.2, -42.3, 4.8), (-97.5, 105.7, 4.8), (-52.5, 124.5, 5.6), (-7.8, 129.3, 3.8), (57.1, 126.5, 4.6),
            (103.0, 65.8, 4.6), (108.4, -93.5, 5.5))

    def _pane(self, m, mat, pts, out, su=1 / 18.0, v=(0.04, 0.34), y=None, push=0.0):
        """A flat facet of three or four corners in order round its edge, facing ``out``; the picture runs level along it, ``v``
        from ``y``'s top to its bottom."""
        P = np.array(pts, float)
        n = np.cross(P[1] - P[0], P[2] - P[0])
        n = n / math.np_norm(n)
        turn = float(math.np_dot(n, np.array(out, float))) < 0
        if turn:
            P, n = P[::-1], -n
        P = P + n * push
        h = np.array([-n[2], 0.0, n[0]])
        h = h / max(float(math.np_norm(h)), 1e-6)
        if mat in ("usb_zinc", "LIGHT_usb_facade_glass") and abs(float(n[1])) < 0.6:
            self.__dict__.setdefault("shell_panes", []).append((P, n))
        y1, y0 = y or (float(P[:, 1].max()), float(P[:, 1].min()))
        ids = [m.v(q, (float(math.np_dot(q, h)) * su, v[0] + (v[1] - v[0]) * (y1 - q[1]) / max(y1 - y0, 0.01)), n) for q in P]
        # a twisted facet splits along the same diagonal from both sides, or its back shows through its front
        m.strip(mat, ids if len(ids) == 3 else [ids[k] for k in ((1, 2, 0, 3) if turn else (0, 1, 3, 2))])
        return n

    def _inner_pane(self, mat, pts, out):
        """The same facet from the seats: charcoal panels, or the glass with downtown behind it."""
        g = self.meshes.setdefault("usb_glass", Mesh("usb_glass"))
        inw = -np.array(out, float)
        c = np.mean([np.array(q, float) for q in pts], axis=0)
        pts = [c + (np.array(q, float) - c) * 0.965 for q in pts]                    # clear of the neighbouring facets' edges
        if mat == "glass":
            self._pane(g, "LIGHT_usb_glasswall", pts, inw, 1 / 9.0, (0.0, 4.0), (89.0, 17.0), 0.9)
            sky = self.meshes.setdefault("usb_skyline", Mesh("usb_skyline"))
            at = len(sky.P)
            self._pane(sky, "LIGHT_usb_skyline", pts, inw, push=0.7)
            a0, _s, a1 = SKYLINE_AZ
            for i in range(at, len(sky.P)):
                az, tan = skyline_angles(*sky.P[i])
                sky.UV[i] = skyline_uv(min(max(az, SKYLINE_AZ[1]), a1), tan, 1)
        else:
            self._pane(self.meshes["usb_facade"], "usb_panel_in", pts, inw, 1 / 9.0, (0.0, 6.0), (100.0, 17.0), 0.35)

    def _facade(self):
        S = {k: np.array(v, float) for k, v in self.SHELL.items()}
        m = self.meshes.setdefault("usb_facade", Mesh("usb_facade"))
        g = self.meshes.setdefault("usb_glass", Mesh("usb_glass"))
        self.glass_faces = []
        glass = dict(su=1 / 20.0, v=(0.02, 0.80), y=(76.0, 16.5))
        west, nw, south, east, north = (0, 0, -1), (0.6, 0, -0.8), (-1, 0, 0), (0, 0, 1), (1, 0, 0)
        # the great glass wall: its flat faces as before (downtown inside and mirrored outside), and the sliver under the prow
        s = 0.0
        for a, b, n, w in self._edges():
            if not w:
                continue
            L = math.dist(a, b)
            k = int(math.ceil(L / 16.0))
            ts = [i / k for i in range(k + 1)]
            pts = [a + (b - a) * t for t in ts]
            tops = [self.roof_top(float(q[0]), float(q[1])) for q in pts]
            self.glass_faces.append((a, b, n, True, ts, tops))
            us = [(s + L * t) / 8.0 for t in ts]
            for off, face, mat in ((-0.3, -n, "LIGHT_usb_glasswall"), (0.3, n, "LIGHT_usb_mullions")):
                g.grid(mat, [[(q[0] + n[0] * off, self.GRADE - 0.5, q[1] + n[1] * off) for q in pts],
                                               [(q[0] + n[0] * off, y, q[1] + n[1] * off) for q, y in zip(pts, tops)]],
                       [[(u, 0.0) for u in us], [(u, (y - self.GRADE) / 18.0) for u, y in zip(us, tops)]],
                       facing=lambda p_, f=face: np.array([f[0], 0.0, f[1]]))
            for y0, y1, v0, v1 in ((-1.6, 0.1, 0.98, 0.91), (-2.0, -1.6, 0.30, 0.26)):       # the pale gutter over the glass
                m.grid("usb_zinc", [[(q[0] + n[0] * 0.7, y + y0, q[1] + n[1] * 0.7) for q, y in zip(pts, tops)],
                                    [(q[0] + n[0] * 0.7, y + y1, q[1] + n[1] * 0.7) for q, y in zip(pts, tops)]],
                       [[(u, v0) for u in us], [(u, v1) for u in us]], facing=lambda p_, f=n: np.array([f[0], 0.0, f[1]]))
            s += L
        foot = (S["A"][0], 16.5, S["A"][2])
        self._pane(g, "LIGHT_usb_facade_glass", [S["A"], foot, S["F"]], west, **glass)
        self._inner_pane("glass", [S["A"], foot, S["F"]], west)
        # the five pivoting doors' frames, read off the 2019 plaza photograph on the glass's plane
        d = (S["C"] - S["A"]) * [1, 0, 1]
        d = d / math.np_norm(d)
        n = np.array([d[2], 0.0, -d[0]])
        n = n if n[2] < 0 else -n
        P0 = S["A"] * [1, 0, 1] + d * -1.5 + n * 0.75
        top = lambda t: 45.1 - 6.6 * t / 83.7  # noqa: E731
        for k in range(6):
            q = P0 + d * (83.7 * k / 5)
            m.quad("usb_white", q - d * 0.22 + [0, 17, 0], q + d * 0.22 + [0, 17, 0], q + d * 0.22 + [0, top(83.7 * k / 5), 0], q - d * 0.22 + [0, top(83.7 * k / 5), 0],
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: n)
        a, b = P0, P0 + d * 83.7
        m.quad("usb_white", a + [0, top(0) - 0.45, 0], b + [0, top(83.7) - 0.45, 0], b + [0, top(83.7), 0], a + [0, top(0), 0], (0, 1), (1, 1), (1, 0), (0, 0),
               facing=lambda p_: n)
        for k in range(5):                                                                   # the white gate signs over the entrances
            q = P0 + d * (83.7 * (k + 0.5) / 5)
            m.quad("usb_white", q - d * 5.4 + [0, 20.2, 0], q + d * 5.4 + [0, 20.2, 0], q + d * 5.4 + [0, 21.4, 0], q - d * 5.4 + [0, 21.4, 0],
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_: n)
        # the gutter along the blade's top, which also covers the ceiling's edge over the leaning wall
        q = np.array([-0.83, 0.0, -0.56]) * 0.9
        self._pane(m, "usb_zinc", [S["T"] + q + [0, 0.5, 0], S["A"] + q + [0, 0.5, 0], S["A"] + q - [0, 1.7, 0], S["T"] + q - [0, 1.7, 0]], q, v=(0.93, 0.98))
        self._pane(m, "usb_zinc", [S["T"] + q - [0, 1.7, 0], S["A"] + q - [0, 1.7, 0], S["A"] - [0, 1.7, 0], S["T"] - [0, 1.7, 0]], (0, -1, 0), v=(0.3, 0.34))
        # the prow: the blade leaning out over the plaza, and the folded north-west front
        blade = (-0.83, 0, -0.56)
        self._pane(m, "usb_zinc", [S["T"], S["A"], S["F"]], blade)
        self._inner_pane("panel", [S["T"], S["A"], S["F"]], blade)
        K = np.array([108.4, self.roof_top(108.4, -93.5), -93.5])
        self._pane(m, "usb_zinc", [S["T"], K, S["L"], S["P1"]], nw)
        self._inner_pane("panel", [S["T"], K, S["L"], S["P1"]], nw)
        self._pane(g, "LIGHT_usb_facade_glass", [S["P1"], S["L"], S["M"]], nw, **glass)
        self._inner_pane("glass", [S["P1"], S["L"], S["M"]], nw)
        self._pane(m, "usb_zinc", [S["L"], S["R"], S["M"]], (0.4, 0.8, -0.4))
        self._pane(m, "usb_zinc", [S["M"], S["R"], S["Q"]], nw)
        self._pane(m, "usb_zinc", [S["M"], S["Q"], S["Qi"]], (-0.4, -0.8, -0.3), v=(0.3, 0.34))
        self._pane(g, "LIGHT_usb_facade_glass", [S["M"], S["Qi"], S["F"]], nw, **glass)
        self._inner_pane("glass", [S["M"], S["Qi"], S["F"]], nw)
        # the low glazed lobby under it, its terrace on top
        lob = [np.array(q, float) for q in ((27.0, 25.0, -133.0), (62.0, 25.0, -133.5), (96.0, 25.0, -106.5))]
        low = [np.array(q, float) for q in ((23.0, 16.5, -138.5), (57.0, 16.5, -142.5), (98.0, 16.5, -110.0))]
        for i in (0, 1):
            self._pane(g, "LIGHT_usb_facade_glass", [low[i], low[i + 1], lob[i + 1], lob[i]], nw if i else (0, 0, -1), su=1 / 20.0, v=(0.5, 0.82), y=(25.0, 16.5))
        self._pane(m, "usb_concrete", [lob[0], lob[1], lob[2], np.array([60.0, 25.0, -112.0])], (0, 1, 0), su=0.1, v=(0, 1))
        # the south front: the first fold with the glass triangle at the corner, the long wall over its glazed opening, the fold
        # at the south-east corner; the same again on the north side
        edge = 0.9
        c = S["Cb"] - S["C"]
        self._pane(g, "LIGHT_usb_facade_glass", [S["C"], S["Cb"], S["Z"]], (-0.94, 0, -0.33), **glass)
        self._pane(m, "usb_zinc", [S["C"], S["Z"], S["KB"], S["KT"]], (-0.94, 0, -0.33))
        self._inner_pane("panel", [S["C"], S["Cb"], S["Z"]], (-0.94, 0, -0.33))
        self._inner_pane("panel", [S["C"], S["Z"], S["KB"], S["KT"]], (-0.94, 0, -0.33))
        m.quad("usb_white", S["C"] + [-edge, 0, -0.9], S["Cb"] + [-edge, 0, -0.9], S["Cb"] + [edge, 0, -1.1], S["C"] + [edge, 0, -1.1], (0, 0), (0, 1), (1, 1), (1, 0),
               facing=lambda p_: np.array([0.0, 0.0, -1.0]))
        m.quad("usb_white", S["C"] + [-edge, 0, -0.9], S["Cb"] + [-edge, 0, -0.9], S["Cb"] + [-edge - 0.4, 0, 1.0], S["C"] + [-edge - 0.4, 0, 1.0], (0, 0), (0, 1), (1, 1), (1, 0),
               facing=lambda p_: np.array([-1.0, 0.0, 0.0]))
        trim = []
        for out, KT, KB, W1, OT, OB, OL, F2, x in ((south, "KT", "KB", "W1", "OT", "OB", "OL", "F2", 1.0), (north, "R", "NQ", "N1", "NT", "NB", "NL", "F5", -1.0)):
            kt, kb, w1, ot, ob, ol, f2 = (S[k] for k in (KT, KB, W1, OT, OB, OL, F2))
            self._pane(m, "usb_zinc", [kt, kb, ol, ot], out)
            self._pane(m, "usb_zinc", [kt, ot, w1], out)
            self._pane(m, "usb_zinc", [w1, ot, ob, f2], out)
            r = np.array([2.2 * x, 0.0, 0.0])                                                 # the opening's reveal and its glass
            self._pane(m, "usb_zinc", [ot, ol, ol + r, ot + r], (0, -1, 0), v=(0.3, 0.34))
            self._pane(m, "usb_zinc", [ot, ob, ob + r, ot + r], (0, 0.3, -1), v=(0.3, 0.34))
            ob2, ol2 = ob + r, np.array([ol[0], 16.5, ol[2]]) + r
            self._pane(g, "LIGHT_usb_facade_glass", [ot + r, ol + r, ol2, ob2], out, **glass)
            ow = ot + (ob - ot) * 0.555
            trim.append([ol + [-0.3 * x, 0.0, 0.0], ow + [-0.35 * x, 0.0, 0.0], f2 + (w1 - f2) * 0.41 + [-0.35 * x, 0.0, 0.0]])
        # the south-east and north-east folds and the east gable with its glass
        self._pane(m, "usb_zinc", [S["W1"], S["F2"], S["F3"]], (-0.6, 0, 0.8))
        self._pane(m, "usb_zinc", [S["E2"], S["F4"], S["F5"], S["N1"]], (0.7, 0, 0.7))
        self._pane(m, "usb_zinc", [S["W1"], S["F3"], S["GL"], S["EL"]], east)
        self._pane(m, "usb_zinc", [S["ER"], S["GR"], S["F4"], S["E2"]], east)
        self._pane(g, "LIGHT_usb_facade_glass", [S["EL"], S["GL"], S["GR"], S["ER"]], east, **glass)
        on = lambda a, b, y: S[a] + (S[b] - S[a]) * ((y - S[a][1]) / (S[b][1] - S[a][1]))  # noqa: E731
        trim[0] += [on("W1", "F3", 32.0) + [-0.3, 0, 0.35], on("EL", "GL", 33.4) + [0, 0, 0.35]]
        trim[1] += [on("E2", "F4", 40.0) + [0.3, 0, 0.35], on("ER", "GR", 29.0) + [0, 0, 0.35]]
        for line in trim:
            for a, b in zip(line[:-1], line[1:]):
                f = np.array([(b - a)[2], 0.0, -(b - a)[0]])
                f = f if float(math.np_dot(f, a * [1, 0, 1])) > 0 else -f
                m.quad("usb_white", a - [0, 0.65, 0], b - [0, 0.65, 0], b + [0, 0.65, 0], a + [0, 0.65, 0], (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=f: f)
        self._eaves(m, g, S)
        self._outer_signs(S)

    def _eaves(self, m, g, S):
        """Between the walls and the roof: the roof's edge beam, its soffit, the band of clerestory glass set back under it and the
        dark ledge on the walls' tops (2017 aerials)."""
        P = self.outline()
        near = lambda x, z: int(np.argmin([math.hypot(a - x, b - z) for a, b in P]))  # noqa: E731
        i0, i1 = near(-91.5, -109.9), near(108.4, -93.5)
        ring = [P[(i0 - k) % len(P)] for k in range((i0 - i1) % len(P) + 1)]                 # from the south-west corner round by the east
        # a point of the eave over every fold of the walls, so the ledge follows their corners
        for x, z in ((-111.0, -23.0), (1.5, 129.0), (9.2, 128.9), (104.0, 61.0)):
            hits = []
            for i, (a, b) in enumerate(zip(ring[:-1], ring[1:])):
                e = b - a
                t = float(math.np_dot(np.array([x, z]) - a, e)) / float(math.np_dot(e, e))
                if 0.02 < t < 0.98:
                    hits.append((math.dist(a + e * t, (x, z)), i, a + e * t))
            _d, i, q = min(hits, key=lambda h_: h_[0])
            ring.insert(i + 1, q)
        run = np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(ring[:-1], ring[1:])])])
        at = [run[int(np.argmin([math.hypot(a - x, b - z) for a, b in ring]))] for x, z, _d in self.BEAM]
        beam = np.interp(run, at, [q[2] for q in self.BEAM])
        wall = [S[k] for k in ("C", "KT", "W1", "EL", "ER", "E2", "N1", "R", "L")]
        rows = [[], [], [], [], []]
        mid = np.mean(P, axis=0)
        for q, d_ in zip(ring, beam):
            best = None
            for a, b in zip(wall[:-1], wall[1:]):
                e = (b - a)[[0, 2]]
                t = min(max(float(math.np_dot(q - a[[0, 2]], e)) / max(float(math.np_dot(e, e)), 1e-9), 0.0), 1.0)
                w_ = a + (b - a) * t
                k_ = math.hypot(q[0] - w_[0], q[1] - w_[2])
                if best is None or k_ < best[0]:
                    best = (k_, w_)
            w_ = best[1]
            y = self.roof_top(float(q[0]), float(q[1]))
            c = np.array([mid[0] - w_[0], 0.0, mid[1] - w_[2]])
            c = c / math.np_norm(c) * min(0.7, d_ * 0.5)
            yb = max(y - d_, w_[1])
            rows[0].append((q[0], y, q[1]))
            rows[1].append((q[0], yb, q[1]))
            rows[2].append((w_[0] + c[0], yb, w_[2] + c[2]))
            rows[3].append((w_[0] + c[0], w_[1], w_[2] + c[2]))
            rows[4].append((w_[0], w_[1], w_[2]))
        out = lambda p_: np.array([p_[0], 0.0, p_[2]])  # noqa: E731
        us = [r / 16.0 for r in run]
        band = lambda v: [(u, v) for u in us]  # noqa: E731
        m.grid("usb_zinc", [rows[1], rows[0]], [band(0.2), band(0.04)], facing=out)
        m.grid("usb_zinc", [rows[2], rows[1]], [band(0.34), band(0.3)], facing=down)
        g.grid("LIGHT_usb_facade_glass", [rows[3], rows[2]], [[(u * 1.6, 0.30) for u in us], [(u * 1.6, 0.02) for u in us]], facing=out)
        m.grid("usb_zinc", [rows[4], rows[3]], [band(0.34), band(0.3)], facing=up)
        for i in range(len(ring) - 1):
            q = np.array([rows[4][i], rows[4][i + 1], np.array(rows[2][i + 1]) + [0, 12, 0], np.array(rows[2][i]) + [0, 12, 0]], float)
            f = np.array([-(q[1] - q[0])[2], 0.0, (q[1] - q[0])[0]])
            if float(math.np_norm(f)) > 0.05:
                f = f / math.np_norm(f)
                self.shell_panes.append((q, f if float(math.np_dot(f, q[0] * [1, 0, 1])) > 0 else -f))
        # from the seats the band shows only at the open west corners
        for ids in ([i for i, r in enumerate(ring) if r[1] < -20.0 and r[0] < 0], [i for i, r in enumerate(ring) if r[1] < -20.0 and r[0] > 0]):
            if len(ids) > 1:
                k = lambda r: [(p_[0] * 0.995, p_[1], p_[2] * 0.995) for p_ in (rows[r][i] for i in ids)]  # noqa: E731
                g.grid("LIGHT_usb_clerestory", [k(3), k(2)], [[(us[i] * 1.5, 1.0) for i in ids], [(us[i] * 1.5, 0.0) for i in ids]],
                       facing=lambda p_: -np.array([p_[0], 0.0, p_[2]]))

    def _tuck_in(self):
        """The bowl's rim behind the measured walls: any point of the decks, their rims and the roof's steel that lies past a
        wall's plane moves in to 0.5 m behind it."""
        self.tucked = 0
        for name, m in self.meshes.items():
            if not name.startswith(("usb_tiers", "usb_up", "usb_low", "usb_mid", "usb_truss", "usb_west", "usb_bowl")) or not len(m.P):
                continue
            P = np.array(m.P, float)
            for _again in (0, 1):
                for q, n in self.shell_panes:
                    h = np.array([-n[2], 0.0, n[0]])
                    h = h / math.np_norm(h)
                    near = (P[:, 1] > q[:, 1].min()) & (P[:, 1] < q[:, 1].max() + 0.3)
                    if not near.any():
                        continue
                    c = np.stack([math.np_matmul(q, h), q[:, 1]], 1)
                    o = np.stack([math.np_matmul(P, h), P[:, 1]], 1)
                    d = math.np_matmul(P - q[0], n)
                    pos, neg = np.ones(len(P), bool), np.ones(len(P), bool)
                    for a, b in zip(c, np.roll(c, -1, 0)):
                        e = b - a
                        k = e[0] * (o[:, 1] - a[1]) - e[1] * (o[:, 0] - a[0])
                        L = max(math.hypot(float(e[0]), float(e[1])), 1e-6) * 0.4
                        pos &= k > -L
                        neg &= k < L
                    hit = near & (pos | neg) & (d > -0.5) & (d < 20.0)
                    if hit.any():
                        w = np.array([n[0], 0.0, n[2]]) / (n[0] * n[0] + n[2] * n[2])
                        P[hit] -= np.outer(d[hit] + 0.5, w)
                        self.tucked += int(hit.sum())
            m.P = [tuple(float(v) for v in q) for q in P]

    def _outer_signs(self, S):
        """The wordmarks and the prow's display on the facets that carry them, at the corners read from two photographs each."""
        m = self.meshes.setdefault("usb_prow", Mesh("usb_prow"))
        self.prow_boxes = []

        def sign(mat, fold, left, right, y0, y1, out, box=(0.0, 1.0, 0.0, 1.0), slant=None):
            """``left``/``right``: plan points (x, z) of the lettering's ends as read by a viewer; set 0.5 m off the facet."""
            A_, B_, C_ = (S[k] for k in fold)
            n = np.cross(B_ - A_, C_ - A_)
            n = n / math.np_norm(n)
            n = n if float(math.np_dot(n, np.array(out, float))) > 0 else -n
            up_ = np.array([0.0, 1.0, 0.0]) - n * n[1]
            up_ = up_ / up_[1]
            r_ = np.array([right[0] - left[0], 0.0, right[1] - left[1]])
            w_ = float(math.np_norm(r_))
            r_ = np.array([n[2], 0.0, -n[0]]) / math.hypot(n[0], n[2])
            r_ = r_ if r_[0] * (right[0] - left[0]) + r_[2] * (right[1] - left[1]) > 0 else -r_
            c = np.array([(left[0] + right[0]) / 2, 0.0, (left[1] + right[1]) / 2])
            c = c + n * (float(math.np_dot(A_ - c, n)))                                      # onto the facet at height 0, then along it
            c = c - up_ * c[1] + n * 0.5
            corners = [(-w_ / 2, y0), (w_ / 2, y0), (w_ / 2, y1), (-w_ / 2, y1)] if slant is None else [(w_ * a, b) for a, b in slant]
            u0, u1, v0, v1 = box
            P = [c + r_ * a + up_ * y for a, y in corners]
            uv = [(u0 + (u1 - u0) * (a / w_ + 0.5), v1 - (v1 - v0) * (y - y0) / (y1 - y0)) for a, y in corners]
            m.quad(mat, *P, *uv, facing=lambda p_: n)
            self.prow_boxes.append((mat, P))
        two = (4 / 128, 124 / 128, 3 / 64, 42 / 64)
        one = (2 / 256, 254 / 256, 13 / 64, 49 / 64)
        blade = (-0.83, 0, -0.56)
        sign("usb_prow_letters", "TAF", (26.4, -164.7), (9.4, -137.4), 78.6, 89.0, blade, two)
        sign("LIGHT_usb_prow_display", "TAF", (23.4, -153.6), (11.3, -135.4), 48.4, 62.6, blade,
             slant=((-0.40, 49.4), (0.35, 48.0), (0.5, 62.8), (-0.5, 61.8)))
        sign("usb_letters", ("KT", "KB", "W1"), (-109.9, -22.7), (-105.8, 13.8), 42.3, 47.3, (-1, 0, 0), one)
        sign("usb_prow_letters", ("W1", "F3", "EL"), (-40.1, 119.0), (-15.4, 127.9), 53.4, 62.0, (0, 0, 1), two)

    def _prow(self):
        """Drawn with the outside (``_outer_signs``)."""

    def _prow_inside(self):
        """The prow's inside faces are the backs of its measured facets (``_inner_pane``)."""

    #: the roof's lines off the solved photographs: the ridge from the east gable's peak straight to the prow's tip; the south
    #: slope's edge (z, x, height); the north slope's even pitch (all three solved north corners lie on it within 1 m)
    RIDGE = ((8.0, 79.5, 130.0), (36.0, 99.9, -175.8))
    SOUTH_EDGE = ((-175.8, 36.0, 99.9), (-129.5, 4.7, 88.5), (-109.9, -91.5, 65.8), (-42.3, -115.2, 59.2), (105.7, -97.5, 58.3), (114.2, -70.7, 63.9),
                  (124.5, -52.5, 67.4), (129.9, -27.4, 72.6), (130.0, -23.0, 73.5))
    NORTH_PITCH = 0.286

    def _ridge_at(self, z):
        (x0, y0, z0), (x1, y1, z1) = self.RIDGE
        t = min(max((z0 - z) / (z0 - z1), 0.0), 1.0)
        return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t

    def roof_top(self, x, z):
        xr, yr = self._ridge_at(z)
        if x >= xr:
            return yr - self.NORTH_PITCH * (x - xr)
        zs = [q[0] for q in self.SOUTH_EDGE]
        xe, ye = (float(np.interp(z, zs, [q[k] for q in self.SOUTH_EDGE])) for k in (1, 2))
        return yr - (yr - ye) * (xr - x) / max(xr - xe, 0.5) if xr - xe > 0.5 else yr

    def _exterior(self):
        """As the parent's, on a plaza whose edge runs smoothly round the building and whose floor reaches the walls' feet under
        the leaning prow."""
        S = self.SHELL
        foot = [S[k][::2] for k in ("Cb", "F", "Q", "NQ", "F5", "F4", "GR", "GL", "F3", "F2", "KB", "Z")]
        hull = [tuple(q) for q in self.outline()] + [tuple(q) for q in foot]

        def reach(poly, d_):
            best = 0.0
            for (ax, az), (bx, bz) in zip(poly, poly[1:] + poly[:1]):
                ex, ez = bx - ax, bz - az
                den = d_[0] * ez - d_[1] * ex
                if abs(den) < 1e-9:
                    continue
                t, u = (ax * ez - az * ex) / den, (ax * d_[1] - az * d_[0]) / den
                if t > 0 and -1e-9 <= u <= 1 + 1e-9:
                    best = max(best, t)
            return best
        rings = [[], [], []]
        n = 48
        for i in range(n + 1):
            a = 2 * math.pi * (i % n) / n
            d_ = (math.cos(a), math.sin(a))
            r0 = reach([tuple(q) for q in foot], d_)
            far = max((q[0] * d_[0] + q[1] * d_[1]) for q in hull)                           # the support line: a smooth, convex edge
            r2 = max(far * 0.97, reach([tuple(q) for q in self.outline()], d_)) + (44.0 if d_[1] < -0.5 else 20.0)
            for ring, r_ in zip(rings, (r0 - 1.2, r0 + 0.45 * (r2 - r0), r2)):
                ring.append((d_[0] * r_, self.GRADE, d_[1] * r_))
        m = self.meshes.setdefault("usb_plaza", Mesh("usb_plaza"))
        m.grid("usb_plaza", rings, [[(x / 20.0, z / 20.0) for x, _y, z in q] for q in rings], facing=up)
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        square = self._station_square(m)
        self._plaza_pieces(m)
        towers = {t.get("way") for t in self.footprint().get("towers", []) if float(t["height"]) >= self.TOWER_MIN_H}
        self.env_counts = env.dress(self, self.venue, grade=self.GRADE, keep_out=[plaza, square], inner=plaza, exclude_ways=towers,
                                    block_max_height=self.TOWER_MIN_H, eyes=self.camera_eyes())
        tw = self.meshes.setdefault("usb_towers", Mesh("usb_towers"))
        for t in self.tower_boxes():
            self._extrude(tw, t["rect"], self.GRADE + t["h0"], self.GRADE + t["h1"], "LIGHT_usb_towers", "usb_concrete", uscale=1 / 30.0)

    def _station_square(self, m):
        """West of the plaza (the 2024 drone photograph, solved): the paved square with the tan arcade beside the light rail stop,
        the stop's low building and the footbridge from the plaza."""
        g = self.GRADE
        sq = [(-78.0, -214.0), (34.0, -214.0), (34.0, -292.0), (-78.0, -292.0)]
        pave = [(-84.0, -158.0), (40.0, -158.0), (34.0, -292.0), (-78.0, -292.0)]             # on under the street to the plaza's own edge
        m.quad("usb_plaza", *[(x, g - 0.04, z) for x, z in pave], *[(x / 20.0, z / 20.0) for x, z in pave], facing=up)
        # the arcade: seven arches on a slow curve, its top 9 m over the square
        line = [(21.6, -240.0), (10.4, -250.5), (0.0, -258.2), (-9.5, -264.0), (-19.0, -268.6), (-28.5, -272.2), (-38.5, -274.6), (-46.5, -275.6)]
        for off, face in ((0.0, -1.0), (2.6, 1.0)):
            pts = [(x + 0.35 * off, z + 0.94 * off) for x, z in line]
            m.grid("usb_arcade", [[(x, g, z) for x, z in pts], [(x, g + 9.0, z) for x, z in pts]],
                   [[(i, 1.0) for i in range(8)], [(i, 0.0) for i in range(8)]], facing=lambda p_, f=face: np.array([0.35 * f, 0.0, 0.94 * f]))
        m.grid("usb_concrete", [[(x, g + 9.0, z) for x, z in line], [(x + 0.9, g + 9.0, z + 2.45) for x, z in line]],
               [[(i, 0.0) for i in range(8)], [(i, 0.3) for i in range(8)]], facing=up)
        m.box("usb_zinc", (-25.0, g + 2.1, -231.0), ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (18.0, 2.1, 6.0), uvscale=0.05)
        # the footbridge
        path = [(18.0, -188.0, 17.2), (41.0, -203.0, 23.0), (48.0, -232.0, 23.0), (52.0, -256.0, 21.5), (54.5, -272.0, 17.0)]
        left, right = [], []
        for i, (x, z, y) in enumerate(path):
            a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
            d = np.array([b[0] - a[0], b[1] - a[1]])
            d = d / math.np_norm(d) * 2.6
            left.append((x - d[1], y, z + d[0]))
            right.append((x + d[1], y, z - d[0]))
        us = [0.0, 1.4, 3.2, 4.8, 5.8]
        m.grid("usb_plaza", [left, right], [[(u, 0.0) for u in us], [(u, 0.3) for u in us]], facing=up)
        for row in (left, right):
            for y0, y1, mat in ((-0.9, 0.0, "usb_concrete"), (0.0, 1.3, "usb_truss")):
                m.grid(mat, [[(x, y + y0, z) for x, y, z in row], [(x, y + y1, z) for x, y, z in row]], [[(u, 1.0) for u in us], [(u, 0.0) for u in us]],
                       facing=lambda p_, s_=1.0 if row is left else -1.0: np.array([-s_, 0.0, 0.0]))
        return sq

    #: the plaza's lamp posts, the cedar row and the trees by the lots: their feet in the 2024 drone photograph, solved
    LAMPS = ((-35.5, -212.1), (-42.9, -187.2), (-59.3, -185.2), (-70.5, -152.5), (-82.0, -136.8), (-85.7, -156.9), (-98.2, -133.7),
             (-91.4, -183.6), (-74.5, -197.7), (-66.8, -218.8), (-51.1, -222.3), (-55.3, -239.0), (-70.8, -235.7), (-59.2, -255.7),
             (-47.0, -256.3), (-75.7, -253.2), (-88.7, -210.3), (-105.4, -146.0), (-86.7, -230.4), (-90.4, -248.1), (36.6, -154.6),
             (16.1, -154.9), (-7.6, -181.3), (-23.7, -175.8))
    CEDARS = tuple((-91.7 - 0.19 * k * 3.2, -216.3 - k * 3.2) for k in range(11))
    TREES = ((-101.2, -170.2), (-103.4, -176.3), (-108.4, -170.8), (-112.0, -175.1), (-119.7, -175.5), (-118.7, -164.3), (-128.6, -169.5),
             (-111.7, -213.3), (-117.6, -214.1), (-110.7, -206.6), (-121.2, -209.6))
    #: the ship sculpture's white deck on the plaza (its corners agree in two photographs taken from different sides)
    SHIP = ((-25.7, -151.5), (-50.3, -140.9), (-54.3, -155.3), (-32.2, -166.2))

    def _plaza_pieces(self, m):
        """On the plaza: the ship sculpture (gold and black ribs that shrink toward its tail, on a low white deck), the lamp posts, the
        cedar row beside the drive and the trees."""
        g = self.GRADE
        q = self.SHIP
        m.quad("usb_white", *[(x, g + 0.9, z) for x, z in q], (0, 0), (1, 0), (1, 1), (0, 1), facing=up)
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            mid = ((a[0] + b[0]) / 2 + 40.6, (a[1] + b[1]) / 2 + 153.5)
            m.quad("usb_white", (a[0], g, a[1]), (b[0], g, b[1]), (b[0], g + 0.9, b[1]), (a[0], g + 0.9, a[1]), (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p_, d=mid: np.array([d[0], 0.0, d[1]]))
        bow, tail = np.array([-29.5, -158.6]), np.array([-52.0, -148.6])
        along = (tail - bow) / math.np_norm(tail - bow)
        across = np.array([-along[1], along[0]])
        for k, (at, high, gold) in enumerate(((0.02, 8.6, 1), (0.16, 8.2, 0), (0.30, 9.0, 1), (0.43, 7.6, 1), (0.55, 7.8, 0), (0.67, 6.4, 0),
                                              (0.79, 4.8, 0), (0.91, 3.0, 0))):
            c = bow + along * at * 24.6
            rows, uvs = [[], []], [[], []]
            for j in range(9):
                t = math.radians(-62.0 + 35.5 * j)                  # an open hoop, leaning back toward the tail
                r_ = high / 2
                y = g + 0.9 + r_ + r_ * math.sin(t)
                off = r_ * 0.86 * math.cos(t) * (1 if k % 2 else -1)
                lean = (y - g) * 0.22
                for i, w in enumerate((-0.55, 0.55)):
                    x, z = c + across * off + along * (lean + w * (1.0 - 0.06 * j))
                    rows[i].append((float(x), y, float(z)))
                    uvs[i].append(((0.25 if gold else 0.75) + 0.2 * w, j / 8.0))
            m.grid("usb_ship", rows, uvs, facing=up)
        for x, z in self.LAMPS:
            tri = [(x + 0.17 * math.cos(a), z + 0.17 * math.sin(a)) for a in (0.5, 2.6, 4.7, 0.5)]
            m.grid("usb_black", [[(a, g, b) for a, b in tri], [(a, g + 10.0, b) for a, b in tri]], [[(i / 3.0, 1.0) for i in range(4)], [(i / 3.0, 0.0) for i in range(4)]],
                   facing=lambda p_, x0=x, z0=z: np.array([p_[0] - x0, 0.0, p_[2] - z0]))
        for x, z in self.CEDARS:
            tip = m.v((x, g + 4.6, z), (0.5, 0.0), (0.0, 1.0, 0.0))
            ring = [m.v((x + 0.95 * math.cos(a), g + 0.2, z + 0.95 * math.sin(a)), (a / 3.2, 0.9), (math.cos(a), 0.3, math.sin(a)))
                    for a in (0.4, 1.66, 2.92, 4.17, 5.43)]
            for i in range(5):
                m.strip("env_tree", [tip, ring[(i + 1) % 5], ring[i]])
        for x, z in self.TREES:
            env._round_tree(m, x, g, z)

    #: how far the sideline's objects keep from the field wall's face, and from each other
    SIDELINE_CLEAR, SIDELINE_GAP = 0.25, 0.10

    def settle_sideline(self, sc):
        """The retail sideline's coolers, carts, bins, nets and cameras stand up to 41.5 m from the field's axis, but this building's
        wall is at 36.6 m: every object that reaches the wall moves straight in to stand before it, and along it to the first free
        place where another object already stands. Objects are the triangle-connected pieces; the pieces keep their shape."""
        shapes = [s for s in sc.shapes if s.name.startswith("sideline_")]
        if not shapes:
            return 0
        P = [np.array(sb.shape_positions(s), float) / 100.0 for s in shapes]
        first = np.cumsum([0] + [len(p) for p in P])
        A = np.concatenate(P)
        up = list(range(len(A)))

        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i

        for k, s in enumerate(shapes):
            for sub in s.submeshes:
                for _op, ix in sb.decode_words(sub.words):
                    ix = [int(first[k]) + i for i in ix]
                    # a run of strips or a list: vertices that share a triangle belong together
                    for t in zip(ix[:-2], ix[1:-1], ix[2:]):
                        if len({tuple(np.round(A[i], 3)) for i in t}) == 3 and max(math.dist(A[t[0]], A[t[1]]), math.dist(A[t[1]], A[t[2]])) < 4.5:
                            for j in t[1:]:
                                up[root(j)] = root(t[0])
        near = {}
        for i, p in enumerate(A):                                   # touching pieces are one object
            near.setdefault(tuple(np.floor(p[[0, 2]] / 0.3).astype(int)), []).append(i)
        for (a, b), ids in near.items():
            for da in (0, 1):
                for db in (-1, 0, 1):
                    for j in near.get((a + da, b + db), ())[:1]:
                        up[root(j)] = root(ids[0])
            for j in ids[1:]:
                up[root(j)] = root(ids[0])
        parts = {}
        for i in range(len(A)):
            parts.setdefault(root(i), []).append(i)
        W = [np.array(p, float) for p in self.Q["wall"]]
        if math.dist(W[0], W[-1]) > 0.01:
            W.append(W[0])
        segs = []
        for a, b in zip(W[:-1], W[1:]):
            d = b - a
            if math.np_norm(d) < 0.05:
                continue
            d = d / math.np_norm(d)
            n = np.array([-d[1], d[0]])
            segs.append((a, d, n if float(math.np_dot(n, a)) < 0 else -n))

        def inside(xz):
            """(least distance the points keep inside the wall, that wall's inward normal, its direction)."""
            best = None
            for a, d, n in segs:                                    # the wall ring is convex
                k = float(math.np_matmul(xz - a, n).min())
                if best is None or k < best[0]:
                    best = (k, n, d)
            return best

        box = lambda xz: (xz[:, 0].min(), xz[:, 0].max(), xz[:, 1].min(), xz[:, 1].max())  # noqa: E731
        g = self.SIDELINE_GAP
        hits = lambda a, b: a[0] < b[1] + g and b[0] < a[1] + g and a[2] < b[3] + g and b[2] < a[3] + g  # noqa: E731
        todo, placed = [], []
        for ids in parts.values():
            xz = A[ids][:, [0, 2]]
            (todo if inside(xz)[0] < self.SIDELINE_CLEAR else placed).append(ids)
        placed = [box(A[ids][:, [0, 2]]) for ids in placed]
        moved = 0
        for ids in sorted(todo, key=lambda i_: -len(i_)):
            xz = A[ids][:, [0, 2]]
            for _again in range(4):
                k, n, d = inside(xz)
                if k >= self.SIDELINE_CLEAR - 1e-6:
                    break
                xz = xz + n * (self.SIDELINE_CLEAR - k)
            for t in sorted((0.25 * i for i in range(-48, 49)), key=abs):
                q = xz + d * t
                if inside(q)[0] >= self.SIDELINE_CLEAR - 1e-3 and not any(hits(box(q), b) for b in placed):
                    xz = q
                    break
            placed.append(box(xz))
            A[ids, 0], A[ids, 2] = xz[:, 0], xz[:, 1]
            moved += 1
        for k, s in enumerate(shapes):
            sb.set_positions(s, [tuple(v * 100.0) for v in A[first[k]:first[k + 1]]])
        return moved

    def _wing_uv(self, m, start):
        """The wings' picture holds the visitors' panel (left half) and the Vikings' (right half)."""
        for ids in m.groups["LIGHT_usb_board_wing"][start:]:
            pts = sorted(set(ids))
            half = getattr(self, "_wing_n", 0) % 2
            self._wing_n = getattr(self, "_wing_n", 0) + 1
            for i in pts:
                u, v = m.UV[i]
                m.UV[i] = (0.5 * half + 0.01 + 0.48 * u, v)

    def _boards(self):
        q = self.p["boards"]
        m = self.meshes.setdefault("usb_boards", Mesh("usb_boards"))
        self.markers["jumbo"] = []
        self.board_frames = []
        self._board(m, np.array([q["w_x"], q["w_y"], q["w_z"]]), np.array([0.0, 0.0, 1.0]), q["w_w"], q["w_h"], q["w_wing"],
                    self.board_frames, header=False)
        self._board(m, np.array([q["e_x"], q["e_y"], q["e_z"]]), np.array([0.0, 0.0, -1.0]), q["e_w"], q["e_h"], q["e_wing"],
                    self.board_frames, header=False)
        self._wing_uv(m, 0)
        # the wordmark over the west board, open letters on a light frame; the partners' tiles at the boards' corners
        w, h = 28.8, 7.2
        c = np.array([q["w_x"], q["w_y"] + q["w_h"] - 0.2, q["w_z"] + 0.6])
        r_ = np.array([w / 2, 0.0, 0.0])
        m.quad("usb_header", c - r_, c + r_, c + r_ + [0, h, 0], c - r_ + [0, h, 0], (0, 1), (1, 1), (1, 0), (0, 0),
               facing=lambda p_: np.array([0.0, 0.0, 1.0]))
        for x in (-15.6, -5.2, 5.2, 15.6):
            self._tube(m, "usb_black", [c + [x, 0.4, -0.5], c + [x, 6.2, -0.5]], 0.14)
        self._tube(m, "usb_black", [c + [-15.6, 6.2, -0.5], c + [15.6, 6.2, -0.5]], 0.14)
        for b, row in zip(self.board_frames, (0.0, 0.25)):
            fc = b["centre"] + b["face"] * (q["depth"] / 2 + 0.09)
            ww, th = b["wing"][0], 0.5 * b["wing"][0] * 1.24
            for k, (sx, top) in enumerate(((-1, True), (1, True), (-1, False), (1, False))):
                o = fc + b["right"] * sx * (b["width"] / 2 + 0.5 + ww / 2) + np.array([0.0, b["height"] - th if top else 0.0, 0.0])
                e = b["right"] * (ww / 2)
                u0, u1 = k / 4.0 + 0.008, (k + 1) / 4.0 - 0.008
                m.quad("LIGHT_usb_tiles", o - e, o + e, o + e + [0, th, 0], o - e + [0, th, 0], (u0, row + 0.24), (u1, row + 0.24),
                       (u1, row + 0.01), (u0, row + 0.01), facing=lambda p_, f=b["face"]: f)
        # either side of a board, a quarter of the way up: the game clock's box on the viewer's left, the play clock's on the right
        self.board_clocks = {}
        for b, end in zip(self.board_frames, (-1, 1)):
            for kind, sx, half in (("clock", -1, 1.95), ("play", 1, 1.10)):
                c = (b["centre"] + b["right"] * sx * (b["width"] / 2 + 0.5 + b["wing"][0] + 0.15 + half)
                     + np.array([0.0, 0.24 * b["height"], 0.0]) + b["face"] * 0.25)
                m.box("usb_black", tuple(c), (tuple(b["right"]), (0.0, 1.0, 0.0), tuple(b["face"])), (half, 0.85, 0.25))
                self.board_clocks[(kind, end)] = dict(centre=c + b["face"] * 0.33, right=b["right"])

    def build(self):
        self.light_points = []
        self.secs = []
        self._bowl_all()
        self._upper_levels()
        self._east_slot()
        self._west_end()
        self._roof()
        self._truss()
        self._boards()
        self._east_signs()
        self.nosebleed = self.CUTAWAY
        self._facade()
        self._prow_inside()
        self._skyline()
        self._prow()
        self._roof_letters()
        self._queen_trusses()
        self._tuck_in()
        self._flag()
        self._exterior()
        self._sky()
        self._clear_crowd()
        self._late_cover()
        self._late_terrace()              # last, so that every earlier shape and the light baked for it stay as they are
        return self

    #: the plaza's edge along the slanted west wall and that wall's foot (x, z), from south to north; the wall's first part
    #: stands up to 2 m over the ground, so the floor goes on under it
    WALL_FOOT = (((-115.1, -35.5), (-110.0, -35.5)), ((-115.8, -30.0), (-108.0, -30.0)), ((-115.2, -25.0), (-106.5, -25.0)),
                 ((-114.0, -14.97), (-105.5, -14.97)), ((-112.23, 0.0), (-107.0, 0.0)), ((-110.51, 14.51), (-106.9, 14.51)),
                 ((-108.82, 29.08), (-105.5, 29.08)), ((-107.07, 44.23), (-104.2, 44.23)), ((-105.2, 60.57), (-102.7, 60.57)),
                 ((-103.12, 78.9), (-101.4, 78.9)))

    def _late_cover(self):
        """The strip of plaza at the foot of the west wall: the last opening shot looked through it to the sky."""
        m = Mesh("late_sign_cover")
        self.meshes[m.name] = m
        rows = [[(x, self.GRADE - 0.03, z) for x, z in edge] for edge in zip(*self.WALL_FOOT)]
        m.grid("usb_plaza", rows, [[(x / 20.0, z / 20.0) for x, _y, z in row] for row in rows], facing=up)

    def _late_terrace(self):
        """The fans at the club level's table terraces (us047, us048, us054: every row full on game day): three blocks
        behind six white counters, two stairs between them. The heads stay low enough that the counters show."""
        m = Mesh("late_sign_terrace")
        self.meshes[m.name] = m
        q, st = self.Q["mid_n"], self.st["mid_n"][:4]
        n, aisle = 6, self.p["crowd"]["aisle"] / 2.0

        def at(i, x, t, dy):
            (f0, b0), (f1, b1) = st[i][:2], st[i + 1][:2]
            a, b = np.array(f0) + (np.array(b0) - f0) * t, np.array(f1) + (np.array(b1) - f1) * t
            p = a + (b - a) * x
            return (float(p[0]), q["y0"] + (q["y1"] - q["y0"]) * t + dy, float(p[1]))

        for i in range(3):
            length = math.dist(st[i][0], st[i + 1][0])
            for k in range(n):
                ends = (0.4 if i == 0 else aisle) / length, 1.0 - (1.38 if i == 2 else aisle) / length    # beside the next opening
                bot = [at(i, x, (k + 0.20) / n, 0.72) for x in ends]
                top = [at(i, x, (k + 0.38) / n, 1.98) for x in ends]
                quarter = (0.0, 0.5, 0.25, 0.75)[(k + i) % 4]
                vs = mm.crowd_band_v(bot, top, 0.23 + 1.7 * i + 0.61 * k)
                us = [mm.crowd_u(quarter, b_, t_) for b_, t_ in zip(bot, top)]
                m.grid("crowd", [bot, top], [[(u_[0], v) for u_, v in zip(us, vs)], [(u_[1], v) for u_, v in zip(us, vs)]],
                       facing=toward_field)
        for i in (0, 1):                                  # the stairs, as wide as every other aisle, level with the counters
            length, wide = math.dist(st[i][0], st[i + 1][0]), math.dist(st[i + 1][0], st[i + 2][0])
            rows = [[at(i, 1.0 - aisle / length, t, dy), at(i + 1, aisle / wide, t, dy)] for t, dy in ((0.0, 0.0), (0.0, 1.08), (1.0, 1.08))]
            m.grid("usb_concrete", rows[:2], [[(0, 0.9), (0.2, 0.9)], [(0, 0.7), (0.2, 0.7)]], facing=toward_field)
            m.grid("usb_concrete", rows[1:], [[(0, 0.9), (0.2, 0.9)], [(0, 0.1), (0.2, 0.1)]], facing=up_toward_field)


def build(venue=VENUE, params=None):
    return USBankStadium(params, venue).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_")
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "usb_seat_front": ("usb_seat_front", CLASS_OPAQUE), "usb_seat_mid": ("usb_seat_mid", CLASS_OPAQUE),
    "usb_seat_back": ("usb_seat_back", CLASS_OPAQUE), "usb_concrete": ("usb_concrete", CLASS_OPAQUE),
    "usb_wall": ("usb_wall", CLASS_OPAQUE), "usb_honor": ("usb_honor", CLASS_OPAQUE), "LIGHT_usb_ribbon": ("LIGHT_usb_ribbon", CLASS_OPAQUE),
    "LIGHT_usb_glass": ("LIGHT_usb_glass", CLASS_OPAQUE), "LIGHT_usb_concourse": ("LIGHT_usb_concourse", CLASS_OPAQUE),
    "usb_portal": ("usb_portal", CLASS_OPAQUE), "usb_dark": ("usb_dark", CLASS_OPAQUE), "usb_black": ("usb_black", CLASS_OPAQUE),
    "usb_etfe_under": ("usb_etfe_under", CLASS_OPAQUE), "usb_roof_under": ("usb_roof_under", CLASS_OPAQUE),
    "usb_truss": ("usb_truss", CLASS_ALPHA), "usb_etfe_top": ("usb_etfe_top", CLASS_OPAQUE),
    "usb_panel_in": ("usb_panel_in", CLASS_OPAQUE), "usb_white": ("usb_white", CLASS_OPAQUE), "usb_navy": ("usb_navy", CLASS_OPAQUE),
    "usb_zinc_top": ("usb_zinc_top", CLASS_OPAQUE), "LIGHT_usb_lights": ("LIGHT_usb_lights", CLASS_OPAQUE),
    "LIGHT_usb_glasswall": ("LIGHT_usb_glasswall", CLASS_ALPHA), "LIGHT_usb_mullions": ("LIGHT_usb_mullions", CLASS_ALPHA), "usb_arcade": ("usb_arcade", CLASS_ALPHA), "usb_ship": ("usb_ship", CLASS_ALPHA), "usb_zinc": ("usb_zinc", CLASS_OPAQUE),
    "LIGHT_usb_facade_glass": ("LIGHT_usb_facade_glass", CLASS_OPAQUE),
    "LIGHT_usb_prow_display": ("LIGHT_usb_prow_display", CLASS_OPAQUE),
    "LIGHT_usb_board_wing": ("LIGHT_usb_board_wing", CLASS_OPAQUE), "usb_header": ("usb_header", CLASS_ALPHA),
    "LIGHT_usb_ads": ("LIGHT_usb_ads", CLASS_OPAQUE), "LIGHT_usb_mural": ("LIGHT_usb_mural", CLASS_OPAQUE),
    "LIGHT_usb_tiles": ("LIGHT_usb_tiles", CLASS_OPAQUE), "LIGHT_usb_polaris": ("LIGHT_usb_polaris", CLASS_OPAQUE),
    "usb_letters": ("usb_letters", CLASS_ALPHA), "usb_prow_letters": ("usb_prow_letters", CLASS_ALPHA),
    "LIGHT_usb_signs": ("LIGHT_usb_signs", CLASS_OPAQUE), "usb_roof_letters": ("usb_letters", CLASS_ALPHA),
    "usb_flag": ("usb_flag", CLASS_OPAQUE), "LIGHT_usb_blue_sign": ("LIGHT_usb_blue_sign", CLASS_OPAQUE),
    "LIGHT_usb_panels": ("LIGHT_usb_panels", CLASS_OPAQUE), "LIGHT_usb_clerestory": ("LIGHT_usb_clerestory", CLASS_OPAQUE),
    "usb_plaza": ("usb_plaza", CLASS_OPAQUE), "usb_lawn": ("usb_lawn", CLASS_OPAQUE), "usb_asphalt": ("usb_asphalt", CLASS_OPAQUE),
    "usb_road": ("usb_road", CLASS_OPAQUE), "usb_building": ("usb_building", CLASS_OPAQUE),
    "LIGHT_usb_towers": ("LIGHT_usb_towers", CLASS_OPAQUE), "usb_sky": ("usb_sky", CLASS_OPAQUE),
    "LIGHT_usb_skyline": ("LIGHT_usb_skyline", CLASS_OPAQUE), "LIGHT_usb_reflect": ("LIGHT_usb_skyline", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night
BASE = {
    "usb_seat_front": (214, 208, 200), "usb_seat_mid": (214, 208, 200), "usb_seat_back": (214, 208, 200),
    "crowd": (222, 216, 210), "usb_concrete": (206, 200, 192), "usb_wall": (232, 226, 222), "usb_honor": (232, 226, 222),
    "LIGHT_usb_ribbon": (255, 255, 255), "LIGHT_usb_glass": (190, 186, 255), "LIGHT_usb_concourse": (214, 208, 255),
    "usb_portal": (160, 156, 150), "usb_dark": (190, 186, 180), "usb_black": (200, 196, 190),
    "usb_etfe_under": (244, 236, 160), "usb_roof_under": (210, 204, 170), "usb_truss": (210, 204, 180),
    "usb_etfe_top": (240, 224, 128), "usb_zinc_top": (250, 226, 110), "LIGHT_usb_lights": (255, 255, 255),
    "usb_roof_letters": (236, 220, 120), "usb_flag": (220, 214, 200), "LIGHT_usb_blue_sign": (255, 255, 255),
    "LIGHT_usb_panels": (240, 236, 255), "LIGHT_usb_clerestory": (236, 230, 255),
    "LIGHT_usb_glasswall": (244, 234, 255), "LIGHT_usb_mullions": (244, 234, 150), "usb_arcade": (236, 226, 120), "usb_ship": (240, 226, 150), "usb_zinc": (234, 218, 162), "LIGHT_usb_facade_glass": (236, 220, 255),
    "LIGHT_usb_prow_display": (255, 255, 255), "LIGHT_usb_board_wing": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    "usb_panel_in": (214, 206, 176), "usb_white": (238, 232, 224), "usb_navy": (236, 230, 226),
    "LIGHT_usb_ads": (255, 255, 255), "LIGHT_usb_mural": (236, 232, 240), "LIGHT_usb_tiles": (255, 255, 255),
    "LIGHT_usb_polaris": (255, 255, 255), "usb_header": (255, 255, 255), "usb_letters": (255, 255, 255), "usb_prow_letters": (255, 255, 255),
    "LIGHT_usb_signs": (255, 255, 255),
    "usb_plaza": (226, 206, 120), "usb_lawn": (224, 204, 80), "usb_asphalt": (220, 200, 90), "usb_road": (220, 200, 90),
    "usb_building": (220, 200, 110), "LIGHT_usb_towers": (214, 200, 255), "usb_sky": (255, 255, 255),
    "LIGHT_usb_skyline": (255, 255, 255),
}
#: the Legacy Gate's glass reflecting downtown (u036, u047): the panorama dimmed and blued by the glass (DESIGN)
REFLECT = {"d": (232, 206, 180), "a": (138, 126, 124), "n": (132, 138, 166)}
#: the sun over Minneapolis (DESIGN): by day high in the south (bearing 180: game angle -36 degrees from +x toward -z... the
#: plan vector (sin 180, cos 180) = (0, -1) in east/north is x = -0.81, z = +0.59 in this frame), in the afternoon low in
#: the south-west (bearing 240: x = -0.99, z = -0.14)
SUN = {"d": (-0.46, 0.80, 0.34), "a": (-0.84, 0.52, -0.12), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
OUTSIDE = {"usb_arcade", "usb_ship", "usb_etfe_top", "usb_zinc_top", "usb_roof_letters", "usb_zinc", "LIGHT_usb_facade_glass", "usb_plaza", "usb_lawn", "usb_asphalt",
           "usb_road", "usb_building", "LIGHT_usb_towers", "usb_prow_letters", "LIGHT_usb_prow_display", "usb_sky"}
#: inside, the light is the stadium's own by day through the ETFE and the glass, one level for every surface (the rain
#: and snow bundles look the same: main, 2026-09-27, no weather shown through the roof)
INSIDE_LIGHT = 0.96


#: the table terraces' fans and stairs come after the baked light (nfl2k5_stadium_light's late shapes keep their own colours):
#: the mean baked light of the crowd and the stairs of the sections beside them, day, afternoon, night
TERRACE_LIGHT = {"crowd": ((220, 219, 218), (235, 229, 217), (153, 155, 157)),
                 "usb_concrete": ((148, 148, 147), (172, 165, 155), (110, 111, 113))}


def light(mat, P, N, tod, weather, outside=False):
    if mat.startswith("env_"):
        return env.light(mat, P, N, tod, weather, VENUE)
    base = BASE.get(mat, (200, 190, 150))[{"d": 0, "a": 1, "n": 2}[tod]]
    n = len(P)
    if mat == "usb_sky":
        out = np.full((n, 4), 255, np.uint8)
        return out
    if mat == "LIGHT_usb_reflect":
        out = np.full((n, 4), 255, np.uint8)
        out[:, :3] = REFLECT[tod]
        return out
    if mat.startswith("LIGHT_") and tod == "n":
        f = np.full(n, 1.0)
        base = 255
    elif not outside:
        f = np.full(n, INSIDE_LIGHT)
    elif tod == "n":
        f = np.full(n, 1.0)
        if mat == "usb_zinc":
            f = np.clip(0.75 + 0.9 * N[:, 1], 0.45, 1.15)
    else:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        if mat == "usb_zinc":
            # the metal facets by the photographs' own tones: a facet leaning up takes the sky, one leaning out goes dark
            nd = np.clip(math.np_matmul(N, s), 0, 1)
            f = np.clip((0.56 if tod == "d" else 0.50) + 1.3 * N[:, 1] + (0.12 if tod == "d" else 0.45) * nd, 0.40, 1.20)
        elif mat == "LIGHT_usb_facade_glass":
            f = np.clip(0.84 + 0.7 * N[:, 1], 0.45, 1.0) + np.where(N[:, 2] > 0.9, 0.35, 0.0)
        else:
            nd = np.clip(math.np_matmul(N, s), 0, 1)
            f = (0.76 + 0.26 * nd) if tod == "d" else (0.64 + 0.45 * nd)
    if mat == "usb_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    if mat == "usb_panel_in":
        # the prow's charcoal panels: the faces turned to the great glass wall catch its light, the others stay dark
        f = f * np.clip(0.80 - 0.55 * N[:, 0], 0.45, 1.25)
    if mat == "usb_truss" and tod != "n":
        f = f * 0.78
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat == "usb_etfe_under" and tod == "n":
        # the ETFE at night: the dark sky through it, the white steel grid lit from below (DESIGN)
        out[:, 0] = 96; out[:, 1] = 98; out[:, 2] = 108
    if mat in ("usb_zinc", "usb_etfe_top", "usb_zinc_top") and tod == "n":
        for k, c in enumerate((62, 65, 76)):
            out[:, k] = np.clip(c * (f if mat == "usb_zinc" else 0.8), 0, 255)
    return out


def _rgba(path):
    path = official.resolve_path(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGBA"))


#: textures with their own night drawing (downtown's towers: dark, lit windows; the clerestory: the night sky; the
#: glass wall: dark and nearly clear, so the full-bright night light leaves no white veil over the view, u044)
NIGHT_TEXTURES = ("LIGHT_usb_towers", "LIGHT_usb_clerestory", "LIGHT_usb_glasswall")
#: textures with a drawing per time of day (the sky; downtown's panorama under it)
TOD_TEXTURES = ("usb_sky", "LIGHT_usb_skyline")


def texture_name(key, tod):
    """The art file (without .png) of texture ``key`` in a bundle of time of day ``tod``."""
    if key in TOD_TEXTURES:
        return f"{key}_{tod}"
    return f"{key}_n" if key in NIGHT_TEXTURES and tod == "n" else key


def _textures(venue, tod, weather):
    art = ART_DIR
    out = {}
    for key in dict.fromkeys(k for k, _c in MATERIALS.values()):   # MATERIALS order: deterministic across processes
        if key.startswith("env_"):
            continue
        name = texture_name(key, tod)
        out[key] = _rgba(art / f"{name}.png")
    out.update(env.textures(venue, tod, weather))
    return out


#: the game's digits on the west board's two wings (slot spacing, half width, half height, metres) and their height on
#: the wing (a fraction of the wing's height)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 0.78, 0.34, 0.62, 0.72


def _place_wall_digit(P, UV, quad, mname, n, model, boards=False):
    """U.S. Bank's clocks: the play clock and the game clock in their boxes on either end wall (2026 broadcast), the
    visitors' score on each board's left wing and the Vikings' on its right."""
    end = 1 if n % 2 == 0 else -1
    upv = np.array([0.0, 1.0, 0.0])
    if n >= 2 and mname.startswith("digit_clock") or n >= 2 and mname == "digit_colen":   # the retail scene's second copies
        b = model.board_clocks[("clock", end)]
        at = {6: -1.36, 7: -0.56, 8: 0.0, 9: 0.56, 10: 1.36}.get(sm.DIGIT_SLOTS.get(mname, 5), 0.0)
        sm._place_quad(P, UV, quad, b["centre"] + b["right"] * at, b["right"], upv, 0.17 if mname == "digit_colen" else 0.39, 0.62)
        return
    if mname.startswith("digit_playclock"):
        b = model.wall_clocks[("play", end)] if not boards else model.board_clocks[("play", end)]
        sm._place_quad(P, UV, quad, b["centre"] + b["right"] * (-0.44 if mname.endswith("_L") else 0.44), b["right"], upv, 0.42, 0.66)
        return
    slot = sm.DIGIT_SLOTS.get(mname, 5)
    if slot >= 5:
        b = model.wall_clocks[("clock", end)]
        at = {6: -1.23, 7: -0.51, 8: 0.0, 9: 0.51, 10: 1.23}.get(slot, 0.0)
        sm._place_quad(P, UV, quad, b["centre"] + b["right"] * at, b["right"], upv, 0.15 if slot == 8 else 0.35, 0.56)
        return
    b = model.board_frames[0 if end < 0 else 1]
    wing = 0 if slot < 2 else 1
    ww, wh = b["wing"]
    centre = b["panels"][wing] + b["face"] * 0.12 + upv * wh * 0.42 + b["right"] * (-0.72 if slot in (0, 3) else 0.72)
    sm._place_quad(P, UV, quad, centre, b["right"], upv, 0.68, 1.1)


def adjust_digits(shape, sc, model, boards=False):
    """The score and clock digits onto the west board's two wings (the game's own digits: one strip per wing, in the
    wing's dark window); the play clocks onto the end walls."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    b = model.board_frames[0]
    wh = b["wing"][1]
    strips = [dict(centre=pc + b["face"] * 0.12 + np.array([0.0, wh * DIGIT_Y, 0.0]), right=b["right"])
              for pc in b["panels"]]
    counters = {}
    for sm_ in shape.submeshes:
        mname = sc.materials[sm_.material].name
        idx = sorted({i for _m, ix in sb.decode_words(sm_.words) for i in ix})
        quads = [idx[k:k + 4] for k in range(0, len(idx) - 3, 4)]
        for quad in quads:
            n = counters.get(mname, 0)
            counters[mname] = n + 1
            if getattr(model, "wall_clocks", None):
                _place_wall_digit(P, UV, quad, mname, n, model, boards)
                continue
            if mname.startswith("digit_playclock"):
                zs = 1 if n % 2 == 0 else -1
                side = -1 if mname.endswith("_L") else 1
                wall_z = model.p["loop"]["ze"] if zs > 0 else model.p["loop"]["zw"]
                centre = np.array([-side * 0.9 * zs, 2.7, zs * (wall_z - 0.08)])
                sm._place_quad(P, UV, quad, centre, np.array([-zs, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), 0.75, 1.1)
            else:
                s_ = strips[n % 2]
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                # a wing is narrow: the strip's eleven slots fold into two rows (score over clock)
                row, col = (0, slot) if slot < 5 else (1, slot - 6)
                centre = s_["centre"] + s_["right"] * ((col - 2) * DIGIT_SLOT) - np.array([0.0, row * 1.6, 0.0])
                sm._place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def flare_points(model):
    """The four flare markers over the floodlights' diagonals, u6's FLARE_HEIGHT (300 m) up (u6's lab 5, PROVED IN GAME at
    SoFi: no flare discs in the flyover, short night shadows under the feet)."""
    out = []
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        best = min(model.light_points, key=lambda p: abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        out.append((best[0], sm.FLARE_HEIGHT, best[2]))
    return out


LEAGUE_BANNER = ag.LEAGUE_BANNER
dry_of = ag.dry_of
league_banner = ag.league_banner


TWO_SIDED = ("usb_concrete",)


def build_scene(retail_bundle, filename, model, dry_bundle=None):
    """The U.S. Bank stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "usb_yard", tmpl_shape)
    digits = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_"), "usb_digits", tmpl_shape)
    digits2 = None                                              # a second pair of play clocks for the boxes beside the boards
    if getattr(model, "board_clocks", None):
        digits2 = sm.extract(sc, sc.shapes, lambda n: n.startswith("digit_playclock"), "usb_digits2", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES) and not s.name.startswith("banners_")]
    # (no field-level ad cloths or fan cloths: the real wall has none, 2026 broadcast)
    names = {s.name for s in sc.shapes}
    sc.nodes = [n for n in sc.nodes if n.shape_name in names]
    for shp in (yard, digits, digits2):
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
        rec = bytearray(tmpl.record)
        if name in TWO_SIDED:
            rec[0x63] &= 0xF0                                   # thin side walls and stair boxes: one face, drawn from both sides
        sc.materials.append(sb.Material(rec, name, tex_index[key], None))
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
            if mesh.name == "late_sign_terrace":
                C[idxs, :3] = TERRACE_LIGHT[mat][{"d": 0, "a": 1, "n": 2}[tod]]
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
    if digits2 is not None:
        adjust_digits(digits2, sc, model, boards=True)
    if hasattr(model, "settle_sideline"):
        model.settle_sideline(sc)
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
        sc.textures[i] = sb.p8_texture(sc.textures[i], sm.colon_cell(sm.colon_part(retail_bundle)))      # only the clock's colon shows it
    for s in sc.shapes:
        for sm_ in s.submeshes:
            struct.pack_into("<H", sm_.record, 0, remap_m[sm_.material])
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc


def model_bundle(retail_bundle, filename, model=None, *, cameras=None, dry_bundle=None):
    """(bundle bytes, info): the retail bundle with its stadium scene replaced by the U.S. Bank model and its intro
    cameras rewritten when ``cameras`` gives the shots. s15 has no cityscape: the stretch from the stadium chunk to the
    end of the cameras keeps its length, so the bundle keeps its size."""
    ml = sm._ml()
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(retail_bundle, filename, model, dry_bundle=dry_bundle)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    scenes = ml.bundle_scenes(retail_bundle)
    st = scenes["stadium"]
    sb.require("cityscape" not in scenes, "s15 carries no cityscape chunk")
    cam_chunk, cam_dec = mm._cameras_chunk(retail_bundle)
    sb.require(cam_chunk.offset == st.offset + 32 + st.stored_size, "intro cameras do not follow the stadium chunk")
    start = st.offset
    end = cam_chunk.offset + 32 + cam_chunk.stored_size
    cam_span = sm._chunk_span(retail_bundle, cam_chunk)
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


# ------------------------------------------------------------------------------------------------ intro cameras

#: The components each retail s15 intro camera's channel carries (PROVED OFFLINE from the nine retail intro_cameras
#: scenes): camera 1 x, y, z, pitch and yaw (multi-segment curves: held still); camera 2 y and pitch only (it plays at
#: midfield looking west, -z; both animate); cameras 3 and 4 all five (3 yaws, 4 yaws and moves along z); camera 5 x,
#: y, z and yaw (no pitch: level; multi-segment: held still). A component a channel lacks plays as 0 (u6).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"y", "pitch"}, {"x", "y", "z", "pitch", "yaw"},
                             {"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"})

#: DESIGN, pass 1: the U.S. Bank flyover, one shot per retail camera.
#: 1: outside over Medtronic Plaza, the prow and the Legacy Gate's glass (still);
#: 2 (midfield, looking west): a crane rising toward the west board, the glass wall and downtown beyond it;
#: 3: from the north upper deck, panning across the bowl under the ETFE to the west glass;
#: 4: a dolly along the south club level, looking at the north stands under the dark roof;
#: 5 (level): outside from the south-east, pushing in over the blocks (a sight line clear of every town box, pass 3):
#: the pale ETFE beside the dark opaque plane and the prow beyond them (u054).
_PLAZA = dict(eye=(-70.0, 58.0, -330.0), target=(10.0, 62.0, -140.0), fov=42.0, rates=dict())
_CRANE = dict(eye=(0.0, 6.0, 0.0), target=(0.0, 34.0, -118.0), fov=46.0, rates=dict(y=2.2, pitch=0.6))
_PAN = dict(eye=(78.0, 50.0, 30.0), target=(-20.0, 40.0, -110.0), fov=44.0, rates=dict(yaw=2.0))
_DOLLY = dict(eye=(-66.0, 28.0, 45.0), target=(40.0, 34.0, 0.0), fov=44.0, rates=dict(z=-4.0, yaw=-0.8))
_SOUTHEAST = dict(eye=(-160.0, 75.0, 277.0), target=(0.0, 75.0, 0.0), fov=40.0, rates=dict(x=3.0, z=-4.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
USB_MOVES = [
    dict(at=4, yaw=2.8),
    dict(at=4, pitch=2.8),
    dict(at=4, yaw=4),
    dict(at=4, yaw=4.17),
    dict(at=4, x=-2.5, y=-2.5, z=-5, yaw=2),
]
USB_SHOTS = mm.with_moves([_PLAZA, _CRANE, _PAN, _DOLLY, _SOUTHEAST], USB_MOVES)


def write_cameras(decoded, shots):
    """u6's same-layout camera writer (``sm.write_cameras``) for s15, whose camera 1 animates its field of view (PROVED
    OFFLINE: a multi-segment channel on +0x50 in all nine retail scenes): every field-of-view segment holds the shot's
    field of view (rate 0); the other curves are ``mm.write_curve``'s."""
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
                    if "const" in comp:
                        struct.pack_into("<f", out, comp["const"], float(shot["fov"]))
                        continue
                    for seg in range(comp["count"]):
                        struct.pack_into("<4f", out, comp["segs"] + 16 * seg, 0.0, 0.0, 0.0, float(shot["fov"]))
                continue
            sb.require(ch["field"] == 0x10, f"{name}: channel on an unknown field")
            for comp in ch["comps"]:
                label = mm.CAMERA_COMPONENTS[comp["bit"]]
                if "const" in comp:
                    struct.pack_into("<f", out, comp["const"], float(start[label]))
                    continue
                mm.write_curve(out, comp, shot, label, start[label])
    return bytes(out)


#: The feed screens show the game's own frame (640 x 448), so a flyover shot whose view the screens fill feeds back on
#: itself and saturates to white (st, PROVED IN GAME at AT&T Stadium, 2026-09-27). A shot keeps every feed screen under
#: FEED_COVERAGE_LIMIT of the frame at every moment of its 8 s path (occlusion ignored: the bound is conservative).
FEED_ASPECT = 640.0 / 448.0
FEED_COVERAGE_LIMIT = 0.25


def _clip_poly(poly, keep):
    """Sutherland-Hodgman against one half-space: ``keep(p)`` gives the signed distance (inside when >= 0)."""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        da, db = keep(a), keep(b)
        if da >= 0:
            out.append(a)
        if (da >= 0) != (db >= 0):
            t_ = da / (da - db)
            out.append(tuple(pa + (pb - pa) * t_ for pa, pb in zip(a, b)))
    return out


def feed_coverage(model, shot, *, seconds=8.0, step=0.25, aspect=FEED_ASPECT):
    """The largest share of the frame the model's feed screens (the ``jumbo_tron`` quads) cover over the shot's path:
    [(t, share)] and the maximum. The shot's ``fov`` is the vertical field of view; rates are per second."""
    quads = [[np.array(mesh.P[i], float) for i in strip] for mesh in model.meshes.values()
             for strip in mesh.groups.get("jumbo_tron", ())]
    r = shot.get("rates", {})
    vf = math.radians(shot["fov"])
    th, tv = math.tan(vf / 2) * aspect, math.tan(vf / 2)
    worst, trace = 0.0, []
    for t_ in np.arange(0.0, seconds + 1e-9, step):
        eye = np.array(shot["eye"], float) + np.array([r.get("x", 0.0), r.get("y", 0.0), r.get("z", 0.0)]) * t_
        yaw = math.radians(shot["yaw"] + r.get("yaw", 0.0) * t_)
        pitch = math.radians(shot["pitch"] + r.get("pitch", 0.0) * t_)
        f = np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
        right = np.cross(f, (0.0, 1.0, 0.0))
        right /= math.np_norm(right)
        upv = np.cross(right, f)
        share = 0.0
        for q in quads:
            cam = [(math.np_matmul(p - eye, right), math.np_matmul(p - eye, upv), math.np_matmul(p - eye, f)) for p in q]
            cam = [cam[0], cam[1], cam[3], cam[2]] if len(cam) == 4 else cam     # strip order to a ring
            poly = _clip_poly(cam, lambda c: c[2] - 0.3)
            if len(poly) < 3:
                continue
            pts = [(c[0] / (c[2] * th), c[1] / (c[2] * tv)) for c in poly]
            for keep in (lambda s: 1 - s[0], lambda s: s[0] + 1, lambda s: 1 - s[1], lambda s: s[1] + 1):
                pts = _clip_poly(pts, keep)
                if len(pts) < 3:
                    break
            if len(pts) < 3:
                continue
            area = 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                                 for i in range(len(pts))))
            share += area / 4.0
        trace.append((float(t_), share))
        worst = max(worst, share)
    return worst, trace


#: the intro cameras' eye points (the environment kit's helper)
shot_eyes = env.shot_eyes


def usbank_shots():
    out = []
    for s, present in zip(USB_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day)."""
    name, data, dry = job
    out, info = model_bundle(data, name, build(venue=name[:3]), cameras=usbank_shots(), dry_bundle=dry)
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
    """{bundle name: retail bytes} of the nine s15 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the U.S. Bank stretch: from the stadium chunk to the end of the intro cameras."""
    ml = sm._ml()
    scenes = ml.bundle_scenes(bundle)
    cam, _dec = mm._cameras_chunk(bundle)
    return scenes["stadium"].offset, cam.offset + 32 + cam.stored_size


def build_all(source, *, workers=None, progress=None, names=None):
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)]) for n in (names or VARIANTS)],
                                         workers=workers, progress=progress, label="U.S. Bank Stadium"):
        out[name] = (retail[name], model, info)
    return out


# ------------------------------------------------------------------------------------------------ the field

#: The field (Act Global Xtreme Turf DX, synthetic; ESPN 2023-12-21): the retail s15 field is a turf venue, one colour
#: quad between the goal lines. The model paints it in 5-yard bands (u runs along the field once the quad's UVs are
#: remapped, in place), the turf outside the field of play, and the Vikings' 2026 end zones from the league project's
#: art (the u4 MIN venue folder: purple, white VIKINGS; the retail s15 field shares each end-zone texture between the
#: two ends, so both ends take it).
FIELD_ART = ART_DIR / "field"
GRASS_MATERIAL, OUTSIDE_MATERIAL = "color_premipped", "grass_outside_premipped"
ENDZONE_TEXTURES = ag.ENDZONE_TEXTURES
TEAM_FIELD = ENDZONE_TEXTURES + ("center_logo", "numbers")
remap_grass_uv = ag.remap_grass_uv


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
    """The U.S. Bank field for one bundle (decoded, the retail layout kept). The rain and snow bundles keep the dry look
    (the roof is fixed)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    turf = _rgba(FIELD_ART / "usb_turf.png")
    outside = _rgba(FIELD_ART / "usb_turf_outside.png")
    for mat, art in ((GRASS_MATERIAL, turf), (OUTSIDE_MATERIAL, outside)):
        row = rows[mat]
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, a, maximum=cap)
    clean = np.array(np.median(turf.reshape(-1, 4), axis=0), np.float32)

    def over_turf(a):
        al = a[..., 3:4].astype(np.float32) / 255.0
        comp = a[..., :3].astype(np.float32) * al + clean[:3] * (1 - al)
        return np.dstack([np.clip(comp, 0, 255).astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    team = {k: v for k, v in dict(team or {}).items() if k in ENDZONE_TEXTURES + ("numbers",)}
    detail = sm._half_detail if half else (lambda a: a)
    for mat, art in team.items():
        row = rows.get(mat)
        if row is None:
            continue
        a = art if art.shape[:2] == (row["height"], row["width"]) else sm._resample(art, row["width"], row["height"])
        ml.write_p8(out, system, row, a if mat == "numbers" else detail(over_turf(a)), maximum=cap)
    remap_grass_uv(out, rec)
    return bytes(out)


#: The Vikings' 2026 midfield head (the Norseman, main's go on 2026-09-27): s15's field has no midfield submesh (u4), so
#: the model adds one to the field scene: a 15.2 m square quad (the retail midfield quads are 7.59 x 7.68 m half
#: extents; the head measures about 14 m tip to tip on the solved 2023 photo u044) at the centre spot, with the mark's
#: top toward the north sideline (+x) and its face toward the east end (+z), as u044 shows it; painted from the league
#: project's art (the u4 MIN venue folder's ``center_logo``, 256 x 256). Material: the retail center_logo record (an
#: alpha overlay drawn after the numbers), cloned from s15's own ``numbers`` with the one word that differs.
MIDFIELD_HALF = 7.6
MIDFIELD_MATERIAL = "center_logo"
#: +0x40 of every retail center_logo material (s02, s09, s11: 0x02042000; the other overlays carry 0x02062000)
MIDFIELD_WORD_40 = 0x02042000


def add_midfield(decoded, system_bytes, logo, *, cap=256, half=False, half_extents=None):
    """(decoded, system, video): the field scene with the midfield quad, its material and its texture added (the scene is
    laid out anew; the other records keep their bytes). ``logo`` is the mark's RGBA (256 x 256, alpha kept);
    ``half_extents`` the quad's half size in metres across (x) and along (z) the field, MIDFIELD_HALF square by default."""
    sc = sb.parse(decoded, system_bytes, secondary=True)
    sb.require(all(m.name != MIDFIELD_MATERIAL for m in sc.materials), "the field already has a midfield mark")
    ov = sc.shape("D_graphic_overlays")
    tmpl_m = sc.materials[sc.material_index("numbers")]
    tmpl_t = sc.textures[tmpl_m.texture]
    art = np.asarray(logo, np.uint8)
    if art.shape[:2] != (256, 256):
        art = sm._resample(art, 256, 256)
    if half:
        art = sm._half_detail(art)
    sc.textures.append(sb.p8_texture(tmpl_t, art, palette_cap=cap))
    rec = bytearray(tmpl_m.record)
    struct.pack_into("<I", rec, 0x40, MIDFIELD_WORD_40)
    sc.materials.append(sb.Material(rec, MIDFIELD_MATERIAL, len(sc.textures) - 1, None))
    mat = len(sc.materials) - 1
    # four vertices: the mark's top lies on the midfield centre module's side (-x: upright from the game camera at +x),
    # like every other home's logo; u runs to the mark's right, v down the mark
    from .nfl2k5_midfield_centre import MIDFIELD_TOP
    hx, hz = (MIDFIELD_TOP * half for half in (half_extents or (MIDFIELD_HALF, MIDFIELD_HALF)))
    corners = [((+hx, -hz), (0.0, 0.0)), ((+hx, +hz), (1.0, 0.0)), ((-hx, -hz), (0.0, 1.0)), ((-hx, +hz), (1.0, 1.0))]
    su, sv, ou, ov_ = struct.unpack_from("<4f", ov.record, 0x30)
    n0 = ov.vertex_count
    s0, s1 = bytearray(ov.streams[0]), bytearray(ov.streams[1])
    for (x, z), (u, v) in corners:
        s0 += struct.pack("<3f", x * 100.0, 0.0, z * 100.0)
        qu = int(round((u - ou) / su * 32767.0)); qv = int(round((v - ov_) / sv * 32767.0))
        sb.require(-32767 <= qu <= 32767 and -32767 <= qv <= 32767, "the overlay UV constant cannot hold the midfield quad")
        s1 += struct.pack("<4B2hh", 255, 255, 255, 255, qu, qv, 0)
    ov.streams[0], ov.streams[1] = bytes(s0), bytes(s1)
    struct.pack_into("<H", ov.record, 0x4C, n0 + 4)
    srec = bytearray(next(sm_ for sm_ in ov.submeshes if sc.materials[sm_.material].name == "numbers").record)
    words = sb.encode_words(sb.TRIANGLE_STRIP, [n0, n0 + 1, n0 + 2, n0 + 3])
    struct.pack_into("<H", srec, 0x00, mat)
    struct.pack_into("<HH", srec, 0x7C, len(words) // 4, 0)
    ov.submeshes.append(sb.Submesh(srec, words))
    struct.pack_into("<H", ov.record, 0x54, len(ov.submeshes))
    sb.set_sphere(ov, sb.shape_positions(ov))
    return sb.serialize(sc)


def fit_keep_scratch(decoded, system_bytes, video_bytes, span):
    """(chunk, info): a scene of a new decoded size in a field span's stored size, the wrapper's scratch word kept at its
    retail value (the 2026-09-03 hard rule: a refit that raises +0x14 hangs the loader at the field load). The system
    and video words describe the new scene; the stream is encoded greedy then optimal, each with the trailing and the
    front literal fill (Modern colour's fitter), and a candidate is taken only when its padding and its in-place alias
    both stay within the retail scratch."""
    ml = sm._ml()
    tx = ml._tools()[0]
    import nfl_vc_lz_fill as fill  # noqa: E402  (on sys.path through ml._tools())
    from . import nfl2k5_modern_color as colour
    head = tx.HEADER.unpack_from(span, 0)
    kind, stored, magic, scratch = head[0], head[1], head[4], head[5]
    sb.require(magic == 0xFEEDBEEF and len(span) == tx.HEADER.size + stored, "not a compressed fixed span")
    sb.require(len(decoded) == system_bytes + video_bytes, "decoded size differs from its parts")
    tag = struct.unpack_from("<I", span, tx.HEADER.size + 4)[0]
    bits = span[tx.HEADER.size + 8]
    attempts = []
    encoders = (("greedy", lambda: tx.compress_vc_lz(bytes(decoded), stream_tag=tag, offset_bits=bits, max_encoded_size=stored,
                                                       verify_roundtrip=False)[0]),
                ("optimal", lambda: fill.compress_optimal(bytes(decoded), stream_tag=tag, offset_bits=bits)))
    for ename, encode in encoders:
        try:
            encoded = encode()
        except tx.TxtrError as exc:
            attempts.append(f"{ename}: {exc}")
            continue
        if len(encoded) > stored:
            attempts.append(f"{ename}: {len(encoded)} > {stored}")
            continue
        for fname, filler in (("trailing", lambda e: fill.fill_stream(e, bytes(decoded), stored, slack=min(scratch, 16))[0]),
                              ("front", lambda e: colour._early_fill(e, bytes(decoded), stored))):
            try:
                filled = filler(encoded) if stored - len(encoded) > scratch else encoded
            except tx.TxtrError as exc:
                attempts.append(f"{ename}/{fname}: {exc}")
                continue
            padding = stored - len(filled)
            alias = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
            if padding <= scratch and alias <= scratch:
                body = filled + bytes(padding)
                try:
                    tx.check_vc_lz_native(body, stored, scratch, bytes(decoded))
                except tx.TxtrError as exc:   # b791: a refusal is named, never an empty list after the colon
                    attempts.append(f"{ename}/{fname}: padding {padding}, alias {alias}, retail scratch {scratch}, "
                                    f"refused by the decoder check: {exc}")
                    continue
                back, info = tx.decompress_vc_lz(body, len(decoded))
                sb.require(back == bytes(decoded) and info.consumed_bytes == len(filled), "refit field failed its decode check")
                chunk = tx.HEADER.pack(kind, stored, system_bytes, video_bytes, 0xFEEDBEEF, scratch, head[6], head[7]) + body
                return chunk, dict(encoder=ename, fill=fname, encoded=len(encoded), padding=padding, alias_scratch=alias,
                                   scratch=scratch)
            attempts.append(f"{ename}/{fname}: padding {padding}, alias {alias}, retail scratch {scratch}")
    raise sb.ScneBuildError("the field does not fit with the retail scratch word: "
                            + ("; ".join(attempts) or "no encoder produced a stream"))


def midfield_span(span, name, logo, *, caps=(256, 128, 64)):
    """(span of the same stored size, info): a painted field span with the midfield added, the logo stepped down its own
    palette ladder and then to half detail when the scene misses the span."""
    ml = sm._ml()
    tx = ml._tools()[0]
    chunks = tx.parse_chunks(span, allow_trailing=True)
    sb.require(len(chunks) == 1 and chunks[0].kind == "SCNE", f"{name}: not a single field span")
    decoded, _ = tx.decode_chunk(span, chunks[0])
    from . import nfl2k5_midfield_centre as midfield_centre
    extents = midfield_centre.half_extents_m(name[:3], (MIDFIELD_HALF, MIDFIELD_HALF))
    attempts = []
    for half in (False, True):
        for cap in caps:
            try:
                dec, system, video = add_midfield(decoded, chunks[0].system_bytes, logo, cap=cap, half=half,
                                                  half_extents=extents)
                out, info = fit_keep_scratch(dec, system, video, span)
                return out, dict(midfield_cap=cap, midfield_half=half, system=system, video=video, **info)
            except sb.ScneBuildError as exc:
                attempts.append(f"{cap}{' half' if half else ''}: {exc}")
    raise sb.ScneBuildError(f"{name}: the midfield does not fit: " + " | ".join(attempts))


FIELD_LADDER = ag.FIELD_LADDER
FIELD_SKIP_FIRST = ag.FIELD_SKIP_FIRST


def surface_span(span, bundle, name, colour_settings=None):
    """(field span, tf's receipt): the playing surface and the apron on tf's palette (modern_surfaces, tf-v2: s15's look,
    the 2026 broadcast measured at U.S. Bank Stadium, the game's measured response; main, 2026-09-27: keep the field's
    colours on tf's palette, never tuned here), through tf's own painter and fit, after the end-zone art. The fixed roof
    puts every s15 bundle under the dome light. Modern surfaces, run later as the last stadium writer, leaves this
    field's paint as it is (its painter is idempotent) and adds its detail normal."""
    from . import nfl2k5_modern_surfaces as ms
    look = ms.venue_look(VENUE)
    cls = ms.light_class(name, True)
    rig = ms.rig_name(cls, name[3])
    return ms.field_span(span, look=look, cls=cls, rig=rig, colour_settings=colour_settings, tint=ms.field_tint(bundle),
                         target=ms.venue_target(VENUE, look, cls))


def field_span(bundle, name, *, team=None, colour_settings=None, outer_index=0):
    """(field span of the same size, receipt) for one retail bundle (Allegiant's ladder and colour path)."""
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
            if team and MIDFIELD_MATERIAL in team:
                after, mid = midfield_span(after, name, team[MIDFIELD_MATERIAL])
                sb.require(len(after) == len(span), f"{name}: the field escaped its span")
            return after, dict(palette_cap=cap, half_detail=half, fit_attempts=attempts, colour=colour_settings is not None,
                               team_art=sorted(team or {}), midfield=mid,
                               surface={k: surf.get(k) for k in ("look", "light", "rig", "layout", "target", "map_mean",
                                                                  "outside_mean", "palette_cap", "refit")},
                               **{k: v for k, v in (detail or {}).items() if k in ("encoder", "fill", "padding_bytes")})
        except (tx.TxtrError, ValueError) as exc:
            attempts.append(f"{rung}: {exc}")
    raise sb.ScneBuildError(f"{name}: the U.S. Bank field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_usbank_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_usbank_receipt/v1"
BUILD_CAPTION = "U.S. Bank Stadium for the Vikings (experimental)"
HELP_TEXT = (
    "The Minnesota Vikings' U.S. Bank Stadium, built as a new model for Vikings home games in every time of day: the "
    "purple bowl under the fixed roof (the pale ETFE south of the ridge truss, the dark opaque half north of it, the "
    "open trusses), the Legacy Gate glass wall and the prow with its wordmark and display, the two end-zone video "
    "boards with the live feed, the east end's banner, flag and partner panels, downtown's towers through the glass, "
    "and a new pregame flyover with exterior passes. The field is the 2026 turf on the Modern surfaces palette with "
    "the 2026 venue art's Vikings end zones and the midfield head when that option is on. The row reads U.S. Bank "
    "Stadium, Minneapolis, MN; the roof is fixed, so no rain or snow falls. The 2026 venue art leaves the Vikings' "
    "packages to it. Off in every preset; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "U.S. Bank Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported U.S. Bank Stadium pins schema")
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
    """retail / applied / foreign for the U.S. Bank stretch of one of the nine bundles."""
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
    return Path(str(source) + ".usbank.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported U.S. Bank Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s15 row."""
    from . import nfl2k5_usbank_venue as uv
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
    sb.require(state == ("applied" if enabled else "retail"), f"U.S. Bank Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_usbank")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already U.S. Bank)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Vikings stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry = job
    model, info = model_bundle(retail, name, build(venue=name[:3]), cameras=usbank_shots(), dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_usbank")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None):
    """Build step (after Modern colour and the 2026 venue art, which leaves s15 to it; before Modern surfaces, the last
    stadium writer, which keeps this field's paint): the U.S. Bank field, stadium and cameras of the nine bundles, and
    the s15 row. The retail bundles come from ``retail_source``; the image's own bundles keep every other chunk (Modern
    colour's normal map and tint word). With Modern colour on, the field is composed before the colour grade and the
    colour receipt is updated so Modern colour still recognizes its bytes; the turf and apron then take the Modern
    surfaces palette for s15 through that option's own painter. ``art_root`` is the 2026 venue art folder: its Vikings
    end zones and midfield head go onto the new field (without it the field keeps the retail end zones).
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_usbank_venue as uv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries U.S. Bank Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"U.S. Bank Stadium needs retail Vikings packages (found {state})")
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
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="U.S. Bank Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the U.S. Bank bundle changed size")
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
        new_colour["usbank"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after U.S. Bank Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"U.S. Bank Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("U.S. Bank Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team))


def apply_lab_disc(disc, source, *, art_root=None, progress=None):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_usbank_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the U.S. Bank stretches, fields and row into a built disc")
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
    Path(str(args.disc) + ".st3-usbank.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST3_USBANK_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
