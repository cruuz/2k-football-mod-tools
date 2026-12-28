"""EverBank Stadium model (experimental): the Jacksonville Jaguars' EverBank Stadium (opened 1995; the 2014 boards and
north end pools, the 2016 to 2017 clubs and Daily's Place) built as the stadium scene of venue record s12 (the retail 2004
ALLTEL Stadium), all nine bundles (day, afternoon, night; dry, rain, snow), with the 2026 season's construction as a
sub-option.

Job st2 (2026-09-28, tier 1 of the renovations plan), on u5's builder, u6's SoFi methods and st's models (the Lambeau model's
layout and per-end field). References (Wikipedia; jaguars.com, 2026-02-25; NFL.com, August 2026; OpenStreetMap; the retail
s12 scene; the Commons photos; the Esri orthophoto of the 2025 site, reference only) are cited in the st2 report. The
scene:

* the bowl measured from the retail s12 scene (the same concrete still stands) and checked against three solved 2026
  broadcast pictures: the lower stand's crescent, the club rows and glass, the 400 level over the sidelines only, the
  open corners; crowd billboards in the retail convention, cut at every aisle; the ribbons on the fascias; the black
  field wall with its white names;
* the two 2014 end zone boards (SOURCED, Wikipedia: 362 ft long, the largest HD LED boards of their kind) on the
  ``jumbo_tron`` material the game draws its live feed into (a crop of the feed at the picture's own aspect, never
  stretched, at the loop gain of about 1) between stat panels, the game's digits on the south board's; the north end's
  platform with its two pools (2014); the light banks over the sideline upper decks;
* outside: the building on the OpenStreetMap outline, Daily's Place's amphitheatre under its white fabric roof south of
  the stadium; outside the plaza, the shared environment kit (nfl2k5_stadium_environment, st3): the lots with their
  cars, the roads, parks, the St. Johns River, trees and blocks from OpenStreetMap, the far ground to the haze and the
  horizon band;
* the 2026 construction (``construction``, on by default: the season as it stands, SOURCED from jaguars.com, NFL.com and
  the 2026 game pictures): the 400 level stripped to bare risers under big dark cloths (22,005 of its seats offline), the
  first white steel of the canopy over both side stands, three tower cranes just outside the stadium, the light banks
  lowered, the north end's pool deck closed behind site fencing. Off, the model is the 2025 stadium;
* kept from retail because the engine reads them: the sideline props, pylons, yard markers, the fans' own
  banners (projected onto the new wall), the digit shapes (moved onto the south board's stat panels), the markers and the
  materials the executable looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

Geometry is in metres here (x across, +x the east sideline toward bearing 101 degrees, the visitors', and -x the west
sideline, the Jaguars' (SOURCED: the visitors' bench faces sections 134-139 on the east side), where every retail stadium
keeps the home sideline props; y up from the field; z along, +z the south end zone toward bearing 191 degrees:
OpenStreetMap's pitch) and centimetres in the game. The row takes u4's name and the season's capacity (42,507 with the
construction, 67,814 without) and keeps its open-air and grass words. EXPERIMENTAL and UNWITNESSED in game unless a
report says otherwise.
"""
from __future__ import annotations

import copy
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

from . import nfl2k5_highmark_model as hm
from . import nfl2k5_metlife_model as mm
from . import nfl2k5_official_marks as official
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_sofi_model as sm
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places

OWNER = "nfl2k5_everbank_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_everbank_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
VENUE = "s12"
VENUES = (VENUE,)
#: the plazas and the concourse gates sit above the field, which lies below the surrounding grade (DESIGN from the
#: the plazas round the bowl (DESIGN: the concourses a little over the field level, as the 2025 orthophoto reads)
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


#: The plan (pass 3, 2026-12-22): the stands are two long crescents, not a rounded rectangle. MEASURED on the game's own 2004
#: scene of this stadium (the same concrete stands there today) and checked against three solved 2026 game pictures: the
#: field wall within half a metre, the last lower row at 21 m, the upper fascia and the south end's two ribbons within about
#: a metre. One quarter, from the sideline's middle to the end zone's middle: every aisle as its field wall point and the
#: point under the last row of the lower stand, (x, z, x, z).
SIDE_AISLES = ((43.3, 0.0, 93.0, 0.0), (43.2, 11.0, 92.5, 13.5), (42.5, 22.0, 91.0, 27.0), (41.3, 30.0, 89.0, 37.0),
               (39.0, 40.0, 85.0, 49.0), (36.2, 47.0, 80.5, 61.0), (33.3, 52.5, 76.0, 71.0), (30.0, 57.6, 70.0, 81.0),
               (26.8, 60.8, 64.0, 93.0), (22.4, 62.4, 57.0, 106.0))
SOUTH_AISLES = ((21.6, 62.6, 28.5, 88.5), (11.0, 62.8, 14.0, 88.8), (0.0, 62.8, 0.0, 88.8))
NORTH_AISLES = ((21.6, 62.4, 38.0, 115.5), (10.5, 62.5, 14.0, 118.0), (0.0, 62.5, 0.0, 118.0))
#: the last aisle of the sideline crescents that still carries the upper deck (it ends there, open to the sky)
UPPER_LAST = 7


class RayPoint(LoopPoint):
    """A field wall point with its section's own direction: ``k`` its place in the quarter (an aisle on every whole number),
    ``zone`` side, corner or end, ``end`` N or S half, ``back`` how far the lower stand reaches."""
    __slots__ = ("k", "zone", "half", "back")


def plan_rays():
    """The whole ring, counter-clockwise from above, from the east sideline's middle: one point on every aisle and one
    between."""
    def quarter(end):
        rows = SIDE_AISLES + end
        out = []
        for i, a in enumerate(rows):
            out.append((float(i), a))
            if i + 1 < len(rows):
                out.append((i + 0.5, tuple((u + v) / 2 for u, v in zip(a, rows[i + 1]))))
        return out
    south, north = quarter(SOUTH_AISLES), quarter(NORTH_AISLES)
    turn = [(k, r, 1, 1) for k, r in south] + [(k, r, -1, 1) for k, r in south[-2::-1]] \
        + [(k, r, -1, -1) for k, r in north[1:]] + [(k, r, 1, -1) for k, r in north[-2::-1]]
    pts, s, prev = [], 0.0, None
    for k, (x0, z0, x1, z1), sx, sz in turn:
        x, z = sx * x0, sz * z0
        d = math.hypot(x1 - x0, z1 - z0)
        nx, nz = sx * (x1 - x0) / d, sz * (z1 - z0) / d
        if prev is not None:
            s += math.dist(prev, (x, z))
        prev = (x, z)
        side = 1.0 if k <= 8.0 else 0.0
        lp = RayPoint(x, z, nx, nz, s, side, 1.0 - side)
        lp.k, lp.half, lp.back = k, ("S" if sz > 0 else "N"), d
        lp.zone = "side" if k <= 9.0 else "end"
        lp.w = dict(E=float(sx > 0) * side, W=float(sx < 0) * side, S=float(sz > 0) * (1 - side), N=float(sz < 0) * (1 - side))
        pts.append(lp)
    return pts


# ------------------------------------------------------------------------------------------------ parameters

PARAMS = dict(
    loop=dict(xe=43.3, xw=43.3, zs=62.8, zn=62.5),
    wall=dict(height=2.4),
    #: the stands' section (SOURCED: the 2004 scene's rows and the 2026 pictures): the front stand to ``mid`` of the depth and
    #: its height there, the rows behind it to the last one; the shelf in front of the middle sections
    stand=dict(d0=1.0, y0=2.9, shelf=3.7, shelf_to=4.0, mid=0.52, mid_y=11.2, top_y=19.6, rows_front=28, rows_back=26,
               south_y=11.2),
    #: the club windows between the lower stand and the upper fascia, the fascia with its ribbon, the upper deck's rows
    upper=dict(glass_over=2.6, front=2.0, y0=24.6, y1=26.9, first=27.7, rows=30, tread=0.88, rise=0.40, back_wall=1.2),
    tier=dict(tread=0.84, fascia_h=1.25, gap=0.45),
    rim=dict(back_wall=2.4, walk=4.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35, aisle=1.2),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0, rows_per_grid=4),
    sections=dict(straight_m=14.0, corner=3),
    portals=dict(every_m=24.0, lower_row=12, upper_row=6, width=2.4, height=2.2),
    #: the two 2014 end zone boards (SOURCED, Wikipedia: "two end zone video scoreboards 362-foot (110 m) long"; 60 ft
    #: high, the Jaguars' 2014 figures): 110.3 x 18.3 m each over the end stands, a feed over their middle between stat
    #: panels, a dark housing behind; their bottoms and places DESIGN on the orthophoto (the north one over the north
    #: 400 level, the south one on the south end building)
    #: pass 3 (SOURCED: the solved 2026 pictures): both stand on open steel legs, the picture about four tenths of the width
    #: between two stat panels, a partner panel at either end, the venue's name in letters on the top edge
    boards=dict(w=110.3, h=18.288, north_bottom=33.0, north_z=-127.0, south_bottom=32.4, south_z=124.0, feed=0.40, stat=0.19,
                depth=3.0, sign_w=40.0, sign_h=3.4, back_sign_w=40.0, back_sign_h=5.0),
    #: the south end's club terrace (SOURCED: the solved 2026 pictures): two ribbons, a few rows between them, a thin roof
    #: over the upper level, the two concrete towers in the open corners and the narrow bridges to the side stands
    terrace=dict(x0=47.0, z0=91.6, y0=12.2, y1=14.2, rows=6, x1=55.0, z1=99.0, y2=17.7, y3=19.2, roof_y=23.4, roof_x=50.0,
                 roof_z0=103.0, roof_z1=116.0, tower_x=54.0, tower_z=103.0, tower_y=31.5, bridge_y=21.6),
    #: the canopy's first steel, standing on the side stands in the 2026 season (MEASURED on the solved picture): the front
    #: beam, the back chord and the chord between, each as its points (x, z) in one quarter and its height
    frame=dict(beam=((91.0, 0.0), (90.3, 14.5), (88.7, 29.0), (86.7, 43.0), (82.8, 57.0), (78.7, 71.5), (73.0, 84.0),
                     (63.0, 96.0), (48.0, 105.0)),
               middle=((111.0, 0.0), (110.5, 14.0), (108.0, 29.0), (103.0, 44.0), (97.5, 58.0), (89.0, 72.0), (79.5, 83.0),
                       (64.5, 94.5), (49.0, 103.0)),
               low=((124.0, 0.0), (123.5, 15.0), (121.0, 31.0), (116.0, 45.0), (108.5, 58.0), (98.0, 71.5), (84.0, 82.0),
                    (67.0, 91.0), (50.0, 100.0)),
               y=(56.0, 52.0, 45.8), tube=0.38, beam_w=1.0, beam_h=0.6),
    #: the end structures under the boards (DESIGN): the north one behind the 400 level, the south end building
    north=dict(x=60.0, z0=-121.0, z1=-132.0, top=24.0),
    south=dict(x=57.0, z0=99.2, z1=126.0, top=19.1),
    #: the building on the OpenStreetMap outline (way 27258894; DESIGN heights)
    facade=dict(top=11.0, names=(-52.0, 0.0, 52.0), name_w=15.0),
    #: the north end's platform (2014, SOURCED: two wading pools; DESIGN place and size on the orthophoto)
    pools=dict(x0=20.0, x1=56.0, z0=-131.0, z1=-121.5, y=24.2, pools=((29.0, -126.5, 6.0, 3.0), (46.0, -126.5, 6.0, 3.0))),
    #: Daily's Place (2017): the amphitheatre south of the stadium on its OpenStreetMap outline (way 628324216), its white
    #: fabric roof (DESIGN height)
    daily=dict(top=24.0),
    #: the light banks over the sideline upper decks (DESIGN on the retail lamps and the photos); in 2026 lowered into the
    #: upper section (SOURCED, NFL.com: "secured in the upper section")
    #: pass 2 (the 2010 to 2020 exteriors on Commons): the 2025 stadium's lights stand on great white lattice towers
    #: over the sideline decks' backs, leaning in over the stands, three a side (``towers``: z, and the lean at the top)
    lights=dict(z=(-87.0, -43.0, 43.0, 87.0), w=14.0, h=4.0, y=60.0, x=124.0, mast_y0=48.0, low_y=42.6, low_d=27.0,
                towers=(-48.0, 0.0, 48.0), tower_base=(128.0, 46.0), tower_top=(116.0, 78.0), tower_w=12.0,
                tower_d=3.0, tower_bank_w=24.0, tower_bank_h=7.0),
    #: the 2026 construction (SOURCED: jaguars.com 2026-02-25, NFL.com August 2026 and the 2026 game pictures; the cranes'
    #: places DESIGN on the pictures): three tower cranes just outside the stadium, site fencing round the closed north pool
    #: deck; the canopy's steel is ``frame`` above
    construction=dict(cranes=((-152.0, 40.0, 30.0), (92.0, -176.0, 120.0), (160.0, 97.0, 200.0)), crane_top=72.0,
                      mast_w=2.2, jib=55.0, counter=18.0, fence_h=2.0),
)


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

class EverBank(sm.SoFi):
    SECTORS = 12

    def __init__(self, params=None, venue=VENUE, construction=True):
        p = json.loads(json.dumps(PARAMS))
        self.construction = bool(construction)
        for k, v in (params or {}).items():
            if k == "sides":
                for s, vv in v.items():
                    p["sides"][s].update(vv)
            else:
                p[k].update(v)
        self.p, self.venue = p, venue
        self.loop = plan_rays()
        self.aisles = self._aisle_positions()
        self.meshes = {}
        self.markers = {}

    def lanai_zone(self, lp):
        return False

    def lanai_glass(self, lp):
        return False










    # -- Allegiant's generic methods (copied; EverBank's own) ---------------------------------------------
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

    def _aisle_positions(self):
        """The aisles as measured: one on every whole step of the plan."""
        return [lp.s for lp in self.loop if abs(lp.k - round(lp.k)) < 1e-6]

    def section(self, lp):
        """One section of the stands: the front rows and the rows behind them, the club windows and the upper deck on the
        two sides, the walk behind the last row where the stand is open to the sky."""
        q, u = self.p["stand"], self.p["upper"]
        out = {}
        south = lp.zone == "end" and lp.half == "S"
        full = lp.back - 0.4
        dm = full if south else q["mid"] * lp.back
        ym = q["south_y"] if south else q["mid_y"]
        # the middle sections start on a shelf over the benches
        t = float(np.clip((q["shelf_to"] + 0.5 - lp.k) / 0.5, 0.0, 1.0)) if lp.zone == "side" else 0.0
        y0 = q["y0"] + (q["shelf"] - q["y0"]) * t
        n = q["rows_front"]
        lower = [(q["d0"] + (dm - q["d0"]) * i / n, y0 + (ym - y0) * i / n) for i in range(n + 1)]
        out["lower"] = lower
        if south:
            out["rim"] = (dm + 0.1, ym, ym + 1.0, dm + 1.5)
            return out
        n = q["rows_back"]
        out["rail"] = (dm, ym, ym + 0.75)
        back = [(dm + 0.3 + (full - dm - 0.3) * i / n, ym + 0.75 + (q["top_y"] - ym - 0.75) * i / n) for i in range(n + 1)]
        out["t2"] = back
        d, y = back[-1]
        if lp.zone == "end" or lp.k > UPPER_LAST + 1e-6:
            out["rim"] = (d + 0.3, y, y + (3.4 if lp.zone == "end" else 1.2), d + 3.0)
            return out
        out["band_floor"] = (d, d + u["glass_over"], y)
        out["band"] = (d + u["glass_over"], y, u["y0"] + 0.02)
        du = d + u["front"]
        out["up_fascia"] = (du, u["y0"], u["y1"])
        out["up_ledge"] = (du, du + 0.8, u["y1"])
        out["up_soffit_slope"] = ((du + 0.02, u["y0"]), (du + 1.4, u["y0"]))
        d, y = du + 0.8, u["first"]
        out["up_front"] = (d, u["y1"], y)
        upd = [(d, y)]
        # the mapped outline is the limit: near the open corners the rows are a little shallower
        tread = min(u["tread"], (self.facade_depth(lp) - 2.0 - d) / u["rows"])
        for _i in range(u["rows"]):
            d += tread
            y += u["rise"]
            upd.append((d, y))
        out["upper"] = upd
        out["rim"] = (d + 0.2, y, y + u["back_wall"], d + 1.6)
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

    def mesh(self, name):
        if name.startswith("jx_bowl_"):
            name = getattr(self, "prefix", "jx_bowl")
        return self.meshes.setdefault(name, Mesh(name))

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
        for mat, i0, i1 in (("jx_seat_front", 0, a), ("jx_seat_mid", a, b), ("jx_seat_back", b, len(ks) - 1)):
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
            if key == "upper" and self.construction:
                # 2026: the 400 level stripped to bare risers, no crowd (22,005 of its seats offline)
                self._bare_rows(m, lps, prof)
                continue
            self._rows_surface(m, "jx_seat", lps, prof, 2)
            self._crowd(m, lps, prof)

    def _bare_rows(self, m, loop, profiles):
        """The stripped 400 level (the 2026 construction): the rows' surface as bare concrete risers, every
        ``seats.rows_per_grid`` rows as the seats' own surface is drawn."""
        rows = self.p["seats"]["rows_per_grid"]
        R = max(len(pr) for pr in profiles) - 1
        if R < 1:
            return
        ks = list(range(0, R + 1, rows))
        if ks[-1] != R:
            ks.append(R)
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(lp.s / 6.0, min(k, len(pr) - 1) / 4.0) for lp, pr in zip(loop, profiles)] for k in ks]
        m.grid("jx_riser", pts, uvs, facing=up_toward_field)
        self.stripped.append((loop, profiles))

    def _bowl(self, loop, secs):
        """One sector of the stands."""
        m = self.mesh("jx_bowl_a")
        wall = self.p["wall"]["height"]
        first = [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]
        for a, b, fa, fb in zip(loop[:-1], loop[1:], first[:-1], first[1:]):
            end = min(a.k, b.k) >= 8.9
            if self._in_tunnel(a, b) != "gap":
                self._wall_part(m, a, b, wall, end)
            if not self._in_tunnel(a, b):
                m.grid("jx_concrete", [[(a.x, wall, a.z), (b.x, wall, b.z)], [fa, fb]],
                       [[(a.s / 8, 0.0), (b.s / 8, 0.0)], [(a.s / 8, 0.2), (b.s / 8, 0.2)]], facing=up_toward_field)
        # the stand is cut open over the players' tunnels: there its rows begin behind the recess
        i = 0
        while i < len(loop) - 1:
            j, cut = i + 1, bool(self._in_tunnel(loop[i], loop[i + 1]))
            while j < len(loop) - 1 and bool(self._in_tunnel(loop[j], loop[j + 1])) == cut:
                j += 1
            part, lower = loop[i:j + 1], [sec["lower"][self.TUNNEL_ROWS if cut else 0:] for sec in secs[i:j + 1]]
            self._rows_surface(m, "jx_seat", part, lower, 2)
            self._crowd(m, part, lower)
            i = j
        m2 = self.mesh("jx_bowl_b")
        self._band(m2, "jx_concrete", loop, secs, "rail", 0.0, 0.1, u_per_m=1 / 8.0)
        self._rows_runs(m2, loop, secs, "t2")
        self._ledge(m2, "jx_concrete", loop, secs, "band_floor", up)
        for i, (a, b) in enumerate(zip(loop[:-1], loop[1:])):
            if "band" in secs[i] and "band" in secs[i + 1]:
                # the west side carries the press level: two storeys of windows; the east side one row of openings
                v0, v1 = (0.0, 0.5) if a.x + b.x < 0 else (0.5, 1.0)
                pa, pb = secs[i]["band"], secs[i + 1]["band"]
                L = math.dist(self.at(a, pa[0], 0.0), self.at(b, pb[0], 0.0))
                u0 = round(a.k * 2)
                m2.quad("LIGHT_jx_glass", self.at(a, pa[0], pa[1]), self.at(b, pb[0], pb[1]), self.at(b, pb[0], pb[2]),
                        self.at(a, pa[0], pa[2]), (u0, v1), (u0 + max(1, round(L / 8.0)), v1),
                        (u0 + max(1, round(L / 8.0)), v0), (u0, v0), facing=toward_field)
        m4 = self.mesh("jx_bowl_d")
        for run in self._runs(secs, "up_soffit_slope"):
            lps = [loop[i] for i in run]
            ss = [secs[i]["up_soffit_slope"] for i in run]
            m4.grid("jx_concrete", [[self.at(lp, *a) for lp, (a, b) in zip(lps, ss)],
                                    [self.at(lp, *b) for lp, (a, b) in zip(lps, ss)]],
                    [[(lp.s / 8.0, 0.0) for lp in lps], [(lp.s / 8.0, 0.1) for lp in lps]], facing=down)
            self._ribbon_run(m4, lps, [secs[i]["up_fascia"] for i in run])
        self._ledge(m4, "jx_concrete", loop, secs, "up_ledge", up)
        self._band(m4, "jx_concrete", loop, secs, "up_front", 0.0, 0.1, u_per_m=1 / 8.0)
        self._rows_runs(m4, loop, secs, "upper")
        for run in self._runs(secs, "rim"):
            lps = [loop[i] for i in run]
            rims = [secs[i]["rim"] for i in run]
            m4.grid("jx_concrete", [[self.at(lp, r[0], r[1]) for lp, r in zip(lps, rims)],
                                    [self.at(lp, r[0], r[2]) for lp, r in zip(lps, rims)],
                                    [self.at(lp, r[3], r[2]) for lp, r in zip(lps, rims)]],
                    [[(lp.s / 8, 0.0) for lp in lps], [(lp.s / 8, 0.25) for lp in lps], [(lp.s / 8, 0.5) for lp in lps]],
                    facing=up_toward_field)

    def _wall_part(self, m, a, b, wall, end):
        """The field wall between two plan points: teal cloth behind the end zones, black along the sides. The names sit on
        it at their measured places (see ``_wall_names``)."""
        L = math.dist((a.x, a.z), (b.x, b.z))
        v0, v1 = (0.5, 1.0) if end else (0.0, 0.5)
        m.quad("jx_wall", (a.x, 0.0, a.z), (b.x, 0.0, b.z), (b.x, wall, b.z), (a.x, wall, a.z),
               (0.0, v1), (L / 8.0, v1), (L / 8.0, v0), (0.0, v0), facing=toward_field)

    def _flat(self, m, mat, a, b, y0, y1, box):
        """A sign on a standing surface between two ground points, read from the field: ``box`` its part of the picture."""
        u0, v0, u1, v1 = box
        P, Q = np.array([a[0], 0.0, a[1]]), np.array([b[0], 0.0, b[1]])
        mid = (P + Q) / 2
        # the reader stands on the field side: his right hand must meet the picture's right edge
        n = np.cross(Q - P, (0.0, 1.0, 0.0))
        if float(math.np_dot(n, -mid)) < 0:
            P, Q = Q, P
        m.quad(mat, P + [0, y0, 0], Q + [0, y0, 0], Q + [0, y1, 0], P + [0, y1, 0], (u0, v1), (u1, v1), (u1, v0), (u0, v0),
               facing=lambda p_, c=mid: -np.array([c[0], 0.0, c[2]]))

    #: the names on the wall in one sideline half, SOURCED (the solved broadcast picture of the east side, 2026): part of
    #: the picture (u0, v0, u1, v1), its middle along the wall (z on the straight side) and its length in metres
    WALL_NAMES = (("duuuval", (0.0, 0.0, 0.5, 0.25), 50.5, 5.6), ("head", (0.5, 0.0, 0.75, 0.25), 27.7, 4.0),
                  ("stripes", (0.75, 0.0, 0.875, 0.25), 17.3, 1.1), ("jacksonville", (0.0, 0.25, 0.75, 0.5), -10.6, 6.6),
                  ("jaguars", (0.0, 0.5, 0.5, 0.75), 9.6, 4.2))

    def _wall_names(self):
        """The painted names and marks on the sideline walls and the gold and white stripes at the end cloths' corners."""
        m = self.meshes.setdefault("jx_wall_names", Mesh("jx_wall_names"))
        h = self.p["wall"]["height"]
        W = [(lp.x, lp.z) for lp in self.loop[:-1]]
        for sx in (1, -1):
            side = sorted((z, x) for x, z in W if x * sx > 22.0)
            zs, xs = [z for z, _x in side], [x for _z, x in side]
            for name, box, z, w in self.WALL_NAMES:
                for sz in ((-1, 1) if name in ("duuuval", "head", "stripes") else (sx,)):
                    zc = z * sz
                    x = lambda v: float(np.interp(v, zs, xs)) - sx * 0.06  # noqa: E731
                    slope = (x(zc + 0.5) - x(zc - 0.5))
                    dz = w / 2 / math.hypot(1.0, slope)
                    y0, y1 = (0.45, h - 0.35) if name != "head" else (0.25, h - 0.15)
                    self._flat(m, "jx_wall_names", (x(zc - dz), zc - dz), (x(zc + dz), zc + dz), y0, y1, box)
        for z in (self.p["loop"]["zs"], -self.p["loop"]["zn"]):
            for sx in (1, -1):
                zz = z - math.copysign(0.08, z)
                self._flat(m, "jx_wall_names", (sx * 19.6, zz), (sx * 20.9, zz), 0.02, h, (0.875, 0.0, 1.0, 0.25))

    def _play_clocks(self):
        m = self.meshes.setdefault("jx_play_clocks", Mesh("jx_play_clocks"))
        q = PLAY_CLOCK
        for zs in (1, -1):
            zw = zs * ((self.p["loop"]["zs"] if zs > 0 else self.p["loop"]["zn"]) - q["out"] / 2 + 0.2)
            m.box("jx_black", np.array([-zs * q["x"], q["y"], zw]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
                  (q["hw"], q["hh"], q["out"] / 2 + 0.2), uvscale=0.1, bottom=True)

    def _corner_screens(self):
        """The two small screens on the concrete behind the last row in the north corners (SOURCED: a 2026 game picture)."""
        m = self.meshes.setdefault("jx_corner_screens", Mesh("jx_corner_screens"))
        P = {(p_.k, p_.x > 0): (p_, sec["rim"]) for p_, sec in zip(self.loop[:-1], self.secs) if p_.half == "N"}
        for east in (True, False):
            for k0, k1, box in ((9.5, 10.0, (0.5, 0.1667, 1.0, 0.5)), (10.0, 10.5, (0.5, 0.75, 1.0, 1.0))):
                (a, ra), (b, rb) = P[(k0, east)], P[(k1, east)]
                A, B = np.array(self.at(a, ra[0] - 0.12, 0.0)), np.array(self.at(b, rb[0] - 0.12, 0.0))
                c, d = (A + B) / 2, (B - A) / math.np_norm(B - A) * 3.4
                self._flat(m, "LIGHT_jx_board_panel", (c - d)[[0, 2]], (c + d)[[0, 2]], ra[1] + 0.4, ra[2] - 0.2, box)

    #: the players' tunnels (SOURCED: the solved broadcast picture, z -28 to -38 there; here on the nearest plan points): the
    #: stand's first rows are cut away over 9 m, the ramp comes up through the wall's gap in the part farther from midfield
    TUNNEL_K, TUNNEL_ROWS = (2.5, 3.0, 3.5), 6

    def _in_tunnel(self, a, b):
        """"gap" where the wall between two plan points opens for the ramp, "recess" beside it, else None."""
        k0, k1, k2 = self.TUNNEL_K
        if a.half != "N" or b.half != "N":
            return None
        lo, hi = min(a.k, b.k), max(a.k, b.k)
        return "gap" if lo >= k1 - 1e-6 and hi <= k2 + 1e-6 else "recess" if lo >= k0 - 1e-6 and hi <= k1 + 1e-6 else None

    def _tunnels(self):
        """The players' tunnels in the two north corners (SOURCED: the solved broadcast picture): a black recess cut into the
        stand, the ramp through the gap in the wall, a low wall beside it, the bank's sign on the beam over the opening."""
        m = self.meshes.setdefault("jx_tunnels", Mesh("jx_tunnels"))
        wall = self.p["wall"]["height"]
        for sx in (1, -1):
            lps = [next(p_ for p_ in self.loop if p_.half == "N" and p_.k == k and p_.x * sx > 0) for k in self.TUNNEL_K]
            rows = [self.section(lp)["lower"][self.TUNNEL_ROWS] for lp in lps]
            at = lambda i, d, y: np.array(self.at(lps[i], d, y))  # noqa: E731
            back = [r_[0] for r_ in rows]
            beam, y0, y1 = 1.5, 3.35, 4.95
            # the back wall, the sides, the floor
            m.grid("jx_black", [[at(i, back[i], 0.0) for i in range(3)], [at(i, back[i], rows[i][1]) for i in range(3)]],
                   [[(i * 0.5, 1.0) for i in range(3)], [(i * 0.5, 0.0) for i in range(3)]], facing=toward_field)
            m.grid("jx_dark", [[at(i, 0.0, 0.03) for i in range(3)], [at(i, back[i], 0.03) for i in range(3)]],
                   [[(i * 0.5, 0.0) for i in range(3)], [(i * 0.5, 1.0) for i in range(3)]], facing=up)
            for i, o in ((0, 2), (2, 0)):
                low = self.section(lps[i])["lower"][:self.TUNNEL_ROWS + 1]
                line = [(0.0, wall)] + [tuple(low[k]) for k in (0, self.TUNNEL_ROWS)]
                inward = at(o, 0.0, 0.0) - at(i, 0.0, 0.0)
                m.grid("jx_black", [[at(i, d, 0.0) for d, _y in line], [at(i, d, y) for d, y in line]],
                       [[(d / 5, 1.0) for d, _y in line], [(d / 5, 0.0) for d, _y in line]], facing=lambda p_, v=inward: v)
            along = at(2, 0.0, 0.0) - at(1, 0.0, 0.0)
            for f in (1.0, -1.0):
                m.quad("jx_black", at(1, 0.0, 0.0), at(1, back[1], 0.0), at(1, back[1], wall), at(1, 0.0, wall), (0, 1), (1, 1), (1, 0), (0, 0),
                       facing=lambda p_, v=along * f: v)
            m.quad("jx_portal", at(1, back[1] - 0.05, 0.0), at(2, back[2] - 0.05, 0.0), at(2, back[2] - 0.05, 3.2), at(1, back[1] - 0.05, 3.2),
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=toward_field)
            # the beam with the sign, its underside and its top
            front = [b_ - beam for b_ in back]
            m.grid("jx_black", [[at(i, back[i], y0) for i in range(3)], [at(i, front[i], y0) for i in range(3)]],
                   [[(i * 0.5, 1.0) for i in range(3)], [(i * 0.5, 0.0) for i in range(3)]], facing=down)
            m.grid("jx_black", [[at(i, front[i], y0) for i in range(3)], [at(i, front[i], y1) for i in range(3)]],
                   [[(i * 0.5, 1.0) for i in range(3)], [(i * 0.5, 0.0) for i in range(3)]], facing=toward_field)
            m.grid("jx_concrete", [[at(i, front[i], y1) for i in range(3)], [at(i, back[i], rows[i][1]) for i in range(3)]],
                   [[(i * 0.5, 0.0) for i in range(3)], [(i * 0.5, 0.2) for i in range(3)]], facing=up_toward_field)
            a, b = at(0, front[0] - 0.08, 0.0), at(2, front[2] - 0.08, 0.0)
            c, d = (a + b) / 2, (b - a) / math.np_norm(b - a) * 3.3
            mid = at(1, front[1], 0.0) - (a + b) / 2                      # the beam bends a little at its middle
            n = np.array([-lps[1].nx, 0.0, -lps[1].nz])
            c = c + n * max(0.0, float(math.np_dot(mid, n)) + 0.06)
            self._flat(m, "jx_wall_names", (c - d)[[0, 2]], (c + d)[[0, 2]], y0 + 0.25, y1 - 0.25, (0.5, 0.5, 1.0, 0.75))

    def _ribbon_run(self, m, lps, bands):
        """The LED ribbon along one run of the upper fascia: the picture reads left to right from the field, one repeat
        about every 40 m, never mirrored."""
        P = [self.at(lp, d, 0.0) for lp, (d, _a, _b) in zip(lps, bands)]
        s = [0.0]
        for a, b in zip(P[:-1], P[1:]):
            s.append(s[-1] + math.dist(a, b))
        sign = 1.0                       # the ring runs counter-clockwise from above: seen from inside, to the left
        # each sideline's band comes in four runs: the picture goes through them without a break, counted from midfield (k = 0)
        k0, k1 = lps[0].k, lps[-1].k
        if k0 == 0:
            base, self.ribbon_half = 0.0, s[-1]
        else:
            base = s[-1] / 40.0 if k1 == 0 else (s[-1] + self.ribbon_half) / 40.0 if k0 > k1 else -self.ribbon_half / 40.0
        U = [base - sign * v / 40.0 for v in s]
        m.grid("LIGHT_jx_ribbon", [[self.at(lp, d, a) for lp, (d, a, b) in zip(lps, bands)],
                                   [self.at(lp, d, b) for lp, (d, a, b) in zip(lps, bands)]],
               [[(-u, 1.0) for u in U], [(-u, 0.0) for u in U]], facing=toward_field)

    def _deck_ends(self):
        """The upper decks and the side stands end in the open corners: their cut faces and the last rows' sides."""
        m = self.meshes.setdefault("jx_deck_ends", Mesh("jx_deck_ends"))
        for lp, sec in zip(self.loop[:-1], self.secs):
            if "upper" in sec and abs(lp.k - UPPER_LAST) < 1e-6:
                up_ = sec["upper"]
                du, y0, y1 = sec["up_fascia"]
                line = [(du, y0, y1), (up_[0][0], y0, up_[0][1])] + [(d, y0 + 0.0 * d, y) for d, y in up_[6::6]]
                last = sec["rim"]
                line.append((last[3], y0, last[2]))
            elif lp.half == "S" and abs(lp.k - 9.0) < 1e-6:
                r = [(d, GRADE, y) for d, y in sec["t2"][::6]]
                line = [(sec["lower"][-1][0], GRADE, sec["lower"][-1][1])] + r + [(sec["rim"][3], GRADE, sec["rim"][2])]
            else:
                continue
            bot = [self.at(lp, d, a) for d, a, _b in line]
            topl = [self.at(lp, d, b) for d, _a, b in line]
            uvb = [(d / 8.0, a / 8.0) for d, a, _b in line]
            uvt = [(d / 8.0, b / 8.0) for d, _a, b in line]
            m.grid("jx_concrete", [bot, topl], [uvb, uvt], facing=None)
            m.grid("jx_concrete", [bot[::-1], topl[::-1]], [uvb[::-1], uvt[::-1]], facing=None)

    #: the big cloths over the stripped upper decks (SOURCED: every 2026 picture shows them on both sides): the first and last
    #: place on the plan, one quarter
    CLOTHS = ((1.0, 2.0), (4.0, 6.5))

    def _cloths(self):
        m = self.meshes.setdefault("jx_cloths", Mesh("jx_cloths"))
        pts = [(lp, sec) for lp, sec in zip(self.loop[:-1], self.secs) if "upper" in sec]
        for k0, k1 in self.CLOTHS:
            for sx in (1, -1):
                for sz in (1, -1):
                    run = [(lp, sec) for lp, sec in pts if k0 - 1e-6 <= lp.k <= k1 + 1e-6 and lp.x * sx > 0
                           and (lp.half == "S") == (sz > 0) and abs(lp.z) > 1.0]
                    if len(run) < 2:
                        continue
                    rows = []
                    for i in (4, 27):
                        rows.append([self.at(lp, sec["upper"][i][0], sec["upper"][i][1] + 0.45) for lp, sec in run])
                    n = len(run) - 1
                    m.grid("jx_cloth", rows, [[(i / n, 1.0) for i in range(n + 1)], [(i / n, 0.0) for i in range(n + 1)]],
                           facing=up_toward_field)

    def _terrace(self):
        """The south end's club terrace: the two ribbons with the rows between them, the open upper level under its thin
        roof, the two concrete towers in the corners and the bridges to the side stands."""
        q = self.p["terrace"]
        m = self.meshes.setdefault("jx_terrace", Mesh("jx_terrace"))
        ax = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        to_field = lambda p_: np.array([0.0, 0.0, -1.0])  # noqa: E731

        def ribbon(x, z, y0, y1):
            u = x / 20.0
            # seen from the field (looking to +z) the picture's left edge is at +x
            m.quad("LIGHT_jx_ribbon", (x, y0, z), (-x, y0, z), (-x, y1, z), (x, y1, z), (0, 1.0), (2 * u, 1.0), (2 * u, 0.0),
                   (0, 0.0), facing=to_field)
        x0, x1 = q["x0"], q["x1"]
        ribbon(x0, q["z0"], q["y0"], q["y1"])
        m.quad("jx_concrete", (x0, q["y0"], q["z0"]), (-x0, q["y0"], q["z0"]), (-x0, q["y0"], q["z0"] + 2.5),
               (x0, q["y0"], q["z0"] + 2.5), (0, 0), (12, 0), (12, 0.3), (0, 0.3), facing=down)
        m.quad("LIGHT_jx_glass", (x0, 9.5, q["z0"] + 2.4), (-x0, 9.5, q["z0"] + 2.4), (-x0, q["y0"], q["z0"] + 2.4),
               (x0, q["y0"], q["z0"] + 2.4), (0, 1.0), (12, 1.0), (12, 0.5), (0, 0.5), facing=to_field)
        # the rows between the ribbons: a flat loop of their own
        rows = q["rows"]
        dz = (q["z1"] - 0.6 - q["z0"] - 0.4) / rows
        prof = [(0.4 + dz * i, q["y1"] + 0.3 + 0.42 * i) for i in range(rows + 1)]
        xs = [x0 - 2 * x0 * i / 8 for i in range(9)]
        lps, s = [], 0.0
        for i, x in enumerate(xs):
            lp = RayPoint(x, q["z0"], 0.0, 1.0, self.aisles[0] + s, 0.0, 1.0)
            lps.append(lp)
            s += 2 * x0 / 8
        keep = self.aisles
        self.aisles = [lp.s for lp in lps]
        base = self.loop
        self.loop = lps
        self._rows_surface(m, "jx_seat", lps, [prof] * 9, 2)
        self._crowd(m, lps, [prof] * 9)
        self.aisles, self.loop = keep, base
        zb = q["z0"] + prof[-1][0]
        m.quad("jx_dark", (x1, prof[-1][1], zb), (-x1, prof[-1][1], zb), (-x1, q["y2"], zb), (x1, q["y2"], zb),
               (0, 1), (14, 1), (14, 0), (0, 0), facing=to_field)
        ribbon(x1, q["z1"], q["y2"], q["y3"])
        for sx in (1, -1):               # the terrace's ends
            m.box("jx_concrete", (sx * (x0 + 0.4), (GRADE + q["y1"]) / 2 + 1.3, (q["z0"] + q["z1"]) / 2), ax,
                  (0.4, (q["y1"] - GRADE) / 2 + 1.3, (q["z1"] - q["z0"]) / 2 + 0.2), uvscale=1 / 8.0)
        # the upper level: its dark back wall, the columns and the thin roof
        rz0, rz1, ry = q["roof_z0"], q["roof_z1"], q["roof_y"]
        m.quad("LIGHT_jx_concourse", (q["roof_x"], q["y3"] - 0.1, rz0 + 6), (-q["roof_x"], q["y3"] - 0.1, rz0 + 6),
               (-q["roof_x"], ry, rz0 + 6), (q["roof_x"], ry, rz0 + 6), (0, 1), (12, 1), (12, 0), (0, 0), facing=to_field)
        m.box("jx_roof_edge", (0.0, ry + 0.35, (rz0 + rz1) / 2), ax, (q["roof_x"], 0.35, (rz1 - rz0) / 2), uvscale=1 / 8.0,
              bottom=True)
        for sx in (1, -1):
            tx, tz = sx * q["tower_x"], q["tower_z"]
            m.box("jx_concrete", (tx, (q["tower_y"] + GRADE) / 2, tz), ax, (2.3, (q["tower_y"] - GRADE) / 2, 3.2), uvscale=1 / 8.0)
            # the stair's landings at the tower's side
            for k in range(3):
                y = 20.0 + 3.6 * k
                m.box("jx_steel", (tx + sx * 3.6, y, tz), ax, (1.4, 0.25, 2.6), uvscale=0.2, bottom=True)
            # the bridge to the side stand's last row
            lp = [p_ for p_ in self.loop if p_.half == "S" and p_.k == 9.0 and p_.x * sx > 0][0]
            ex, _y, ez = self.at(lp, lp.back + 1.2, 0.0)
            a, b = np.array([tx, q["bridge_y"], tz]), np.array([ex, q["bridge_y"], ez])
            d = b - a
            L = float(math.np_norm(d))
            if L > 5.0:
                d = d / L
                m.box("jx_steel", (a + b) / 2, (d, (0, 1, 0), np.cross(d, (0.0, 1.0, 0.0))), (L / 2, 0.45, 1.2), uvscale=0.2,
                      bottom=True)

    def _tube(self, m, a, b, r, mat="jx_pipe"):
        """A round steel tube drawn as a three-sided prism."""
        a, b = np.array(a, float), np.array(b, float)
        d = b - a
        L = float(math.np_norm(d))
        if L < 0.05:
            return
        d = d / L
        u = np.cross(d, (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0)); u = u / math.np_norm(u)
        v = np.cross(d, u)
        ring = [u * (r * math.cos(t)) + v * (r * math.sin(t)) for t in (math.pi / 2, math.pi * 7 / 6, math.pi * 11 / 6)]
        ring.append(ring[0])
        us = [0.0, 1.0, 2.0, 3.0]                                      # the sides share their edges: 8 points a tube, not 12
        m.grid(mat, [[tuple(a + o) for o in ring], [tuple(b + o) for o in ring]], [[(u_, 0.0) for u_ in us], [(u_, 1.0) for u_ in us]],
               facing=lambda p_: (np.array(p_, float) - a) - d * float(math.np_dot(np.array(p_, float) - a, d)))

    def frame_nodes(self):
        """The canopy frame's nodes on the east side from the north end to the south end: [(beam, middle, low)]."""
        q = self.p["frame"]
        out = []
        for sz, rng_ in ((-1, range(len(q["beam"]) - 1, 0, -1)), (1, range(len(q["beam"])))):
            for i in rng_:
                drop = 3.0 if i == len(q["beam"]) - 1 else 0.0
                out.append(tuple(np.array([q[key][i][0], y - drop * f, sz * q[key][i][1]])
                                 for key, y, f in zip(("beam", "middle", "low"), q["y"], (1.0, 0.4, 0.0))))
        return out

    def leg_foot(self, sx, node):
        """Where a leg of the frame stands: on the ground 1.6 m outside the wall (MEASURED on the August 2026 street photo:
        the white legs run down in front of the concourses)."""
        x, z = abs(float(node[0])), float(node[2])
        if x <= 90.0:
            return (sx * x, GRADE, z)
        P = np.array(self.facade_ring(192)[0], float)
        a, b = P, np.roll(P, -1, axis=0)
        walls = [x]
        for zz in (z - 14.0, z - 7.0, z, z + 7.0, z + 14.0):          # in front of the wall's bulges between two legs as well
            cut = (a[:, 1] > zz) != (b[:, 1] > zz)
            p, q = a[cut], b[cut]
            if len(p):
                walls.append(float(((p[:, 0] + (zz - p[:, 1]) * (q[:, 0] - p[:, 0]) / (q[:, 1] - p[:, 1])) * sx).max()))
        return (sx * (max(walls) + 1.6), GRADE, z)

    def _frame(self):
        """The canopy's first steel (SOURCED: the 2026 game pictures; MEASURED on the solved one): on each side a long curved
        space frame on posts along the upper deck's back, its front beam high over the stand; past the deck's ends it
        stands on tall legs beside the end boards."""
        q = self.p["frame"]
        r = q["tube"]
        N = self.frame_nodes()
        for sx in (1, -1):
            m = self.meshes.setdefault("jx_frame_e" if sx > 0 else "jx_frame_w", Mesh("jx_frame_e" if sx > 0 else "jx_frame_w"))
            S = np.array([sx, 1.0, 1.0])
            nodes = [tuple(p_ * S for p_ in n) for n in N]
            for i, (b, c, l) in enumerate(nodes):
                self._tube(m, l, b, r)
                self._tube(m, l, c, r * 0.7)
                self._tube(m, c, b, r * 0.7)
                # the posts: on the deck's back, or down to the ground past its ends
                j = abs(i - (len(q["beam"]) - 1))
                foot = self.leg_foot(sx, l)
                head = (foot[0], l[1], l[2])
                self._tube(m, head, foot, r)
                if abs(foot[0] - l[0]) > 0.5:
                    self._tube(m, l, head, r * 0.8)
                if j >= 6:
                    self._tube(m, (b[0], b[1], b[2]) if j == 8 else c, (l[0] - sx * 1.5, GRADE, l[2] + math.copysign(3.0, l[2])), r * 0.8)
                if i + 1 == len(nodes):
                    break
                b2, c2, l2 = nodes[i + 1]
                if i % 2 == 0 and 4 <= i <= 12:                    # the long braces outside the wall, two outside legs in a pair
                    f2 = self.leg_foot(sx, l2)
                    self._tube(m, head, f2, r * 0.8)
                    self._tube(m, (f2[0], l2[1], l2[2]), foot, r * 0.8)
                d = b2 - b
                L = float(math.np_norm(d)); d = d / L
                side = np.cross(d, (0.0, 1.0, 0.0)); side = side / math.np_norm(side)
                m.box("jx_beam", (b + b2) / 2, (d, np.cross(side, d), side), (L / 2 + 0.2, q["beam_h"], q["beam_w"]), uvscale=0.2,
                      bottom=True)
                self._tube(m, c, c2, r * 0.7)
                self._tube(m, l, l2, r * 0.8)
                cm = (c + c2) / 2
                self._tube(m, b, cm, r * 0.55); self._tube(m, b2, cm, r * 0.55)
                self._tube(m, l, cm, r * 0.55); self._tube(m, l2, cm, r * 0.55)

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
            m.quad("jx_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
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

    def _board(self, m, c, face, W, H, feed=None, frames=None):
        """One board: the black housing, the live picture (over ``feed`` of its width between two stat panels, or all of
        it), facing ``face``."""
        q = self.p["boards"]
        right = np.cross(-face, (0.0, 1.0, 0.0)); right /= math.np_norm(right)
        hv = np.array([0.0, H, 0.0])
        m.box("jx_black", c + hv / 2, (right, (0, 1, 0), face), (W / 2 + 0.6, H / 2 + 0.6, q["depth"] / 2), uvscale=0.1,
              bottom=True)
        fc = c + face * (q["depth"] / 2 + 0.05)
        fw = W * (feed if feed else 1.0) / 2
        (U0, U1), (V0, V1) = self.board_crop(2 * fw / H)
        A, B = fc - right * fw, fc + right * fw
        m.quad("jumbo_tron", A, B, B + hv, A + hv, (U0, V1), (U1, V1), (U1, V0), (U0, V0), facing=lambda p_, f=face: f)
        panels = []
        if feed:
            pw = W * q["stat"]
            ew = (W * (1.0 - feed) - 2 * pw) / 2
            for s_ in (-1, 1):
                pc = fc + right * s_ * (fw + pw / 2)
                ec = fc + right * s_ * (fw + pw + ew / 2)
                for ctr, half, u0 in ((pc, pw / 2 - 0.12, 0.0), (ec, ew / 2 - 0.12, 0.5)):
                    ph = right * half
                    v0 = 0.0 if s_ < 0 else 0.5
                    m.quad("LIGHT_jx_board_panel", ctr - ph, ctr + ph, ctr + ph + hv, ctr - ph + hv, (u0, v0 + 0.5),
                           (u0 + 0.5, v0 + 0.5), (u0 + 0.5, v0), (u0, v0), facing=lambda p_, f=face: f)
                panels.append(pc)
            sh, sw = q["sign_h"] / 2, right * (q["sign_w"] / 2)
            tc = fc + hv - face * 0.6 + np.array([0.0, sh + 0.7, 0.0])
            m.quad("jx_letters", tc - sw - [0, sh, 0], tc + sw - [0, sh, 0], tc + sw + [0, sh, 0], tc - sw + [0, sh, 0],
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, f=face: f)
            # from behind a dark board covers the sign, so it never reads backwards (one-sided: from the field the sky shows)
            bc = tc - face * 0.3
            m.quad("jx_board_back", bc - sw - [0, sh, 0], bc + sw - [0, sh, 0], bc + sw + [0, sh, 0], bc - sw + [0, sh, 0],
                   (0, 1), (5, 1), (5, 0), (0, 0), facing=lambda p_, f=face: -f)
        self.markers["jumbo"].append(tuple(fc + hv / 2))
        if frames is not None:
            frames.append(dict(centre=c, right=right, face=face, width=W, height=H, panels=panels,
                               panel_w=W * q["stat"] if feed else 0.0))

    def _exterior(self):
        ring, _pos = self.facade_ring(72)
        R = list(ring) + [ring[0]]
        cx, cz = np.mean(ring, axis=0)
        m = self.meshes.setdefault("jx_plaza", Mesh("jx_plaza"))

        def grow(k):
            out = []
            for x, z in R:
                v = np.array([x - cx, z - cz]); v /= math.np_norm(v)
                out.append((x + v[0] * k, GRADE, z + v[1] * k))
            return out
        rings = [grow(0.0), grow(12.0), grow(36.0)]
        uv = lambda P: [(x / 20.0, z / 20.0) for x, _y, z in P]  # noqa: E731
        m.grid("jx_plaza", rings, [uv(r) for r in rings], facing=up)
        # the environment kit (st3, nfl2k5_stadium_environment): outside the plaza, Daily's Place (south of the plaza)
        # and, with the construction, the three cranes' bases, the lots with their cars, the roads, parks, water, trees
        # and blocks from OpenStreetMap, the far ground to the haze and the horizon band at 1,800 m
        plaza = [(x, z) for x, _y, z in rings[-1][:-1]]
        keep = [plaza, self.daily_keep_out()]
        if self.construction:
            w = 6.0                                    # the cranes' bases (their masts are 2.2 m)
            keep += [[(x - w, z - w), (x + w, z - w), (x + w, z + w), (x - w, z + w)]
                     for x, z, _h in self.p["construction"]["cranes"]]
        self.env_counts = env.dress(self, self.venue, grade=GRADE, keep_out=keep, inner=plaza,
                                    eyes=env.shot_eyes(everbank_shots()))

    def board_specs(self):
        """The two boards' footprints (for the seats under them)."""
        q = self.p["boards"]
        return [dict(c=(0.0, q["north_z"]), along=(1.0, 0.0), face=(0.0, 1.0), w=q["w"], bottom=q["north_bottom"],
                     depth=q["depth"], margin=1.0),
                dict(c=(0.0, q["south_z"]), along=(1.0, 0.0), face=(0.0, -1.0), w=q["w"], bottom=q["south_bottom"],
                     depth=q["depth"], margin=1.0)]

    def roof_height(self, x, z):
        """No roof: the rim's wall stops at its own top (``_bowl`` draws no wall above the walk)."""
        return -1.0

    def _end_board(self, end):
        """One 2014 end zone board over its end stands facing the field: the feed over its middle between two stat
        panels, the dark housing behind it with the name as plain type on its back (facing out), and the end structure
        under it."""
        q = self.p["boards"]
        zc = q["north_z"] if end == "north" else q["south_z"]
        bottom = q["north_bottom"] if end == "north" else q["south_bottom"]
        face = np.array([0.0, 0.0, 1.0 if end == "north" else -1.0])
        m = self.meshes.setdefault("jx_boards", Mesh("jx_boards"))
        c = np.array([0.0, bottom, zc])
        self._board(m, c, face, q["w"], q["h"], feed=q["feed"], frames=self.board_frames)
        d = q["depth"]
        back_c = c - face * (d / 2 + 0.3) + np.array([0.0, q["h"] / 2, 0.0])
        m.box("jx_board_back", back_c, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (q["w"] / 2 + 0.6, q["h"] / 2 + 1.0, d / 2),
              uvscale=1 / 8.0)
        zb = zc - face[2] * (d + 0.6 + 0.05)
        sw, sh = q["back_sign_w"], q["back_sign_h"]
        sy = bottom + q["h"] - sh - 1.5
        out = -face
        right = np.cross(face, np.array([0.0, 1.0, 0.0]))
        a = np.array([0.0, sy, zb]) - right * (sw / 2)
        b = np.array([0.0, sy, zb]) + right * (sw / 2)
        m.quad("jx_letters", a, b, b + np.array([0.0, sh, 0.0]), a + np.array([0.0, sh, 0.0]),
               (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p_, o=out: o)
        qs = self.p["north" if end == "north" else "south"]
        st = self.meshes.setdefault("jx_ends", Mesh("jx_ends"))
        cz = (qs["z0"] + qs["z1"]) / 2
        st.box("jx_concrete", np.array([0.0, (qs["top"] + GRADE) / 2, cz]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
               (qs["x"], (qs["top"] - GRADE) / 2 + 0.01, abs(qs["z0"] - qs["z1"]) / 2), uvscale=1 / 12.0)
        # the open lattice legs between the building and the board
        for x in (-46.0, -28.0, -10.0, 10.0, 28.0, 46.0):
            self._lattice_column(st, x, zc - face[2] * 0.5, qs["top"], bottom, 1.1, "jx_truss")

    def _lights(self):
        """The lights, facing the field; each lamp joins ``light_points``. The 2025 stadium: the great white lattice towers
        over the sideline decks' backs, leaning in over the stands, a lamp bank at each top (the 2010 to 2020 exteriors).
        The 2026 construction: the banks lowered into the upper section on temporary frames (SOURCED, NFL.com)."""
        q = self.p["lights"]
        m = self.meshes.setdefault("jx_lights", Mesh("jx_lights"))
        self.light_points = []

        def bank(ctr, sx, w, h, along):
            n = np.array([-sx, 0.0, 0.0])
            normal = n * math.cos(math.radians(28)) + np.array([0.0, -1.0, 0.0]) * math.sin(math.radians(28))
            upv = np.cross(along, normal); upv = upv / math.np_norm(upv) * (1.0 if upv[1] > 0 else -1.0)
            hw, hh = along * (w / 2), upv * (h / 2)
            m.quad("LIGHT_jx_lights", ctr - hw - hh, ctr + hw - hh, ctr + hw + hh, ctr - hw + hh, (0, 1), (1, 1),
                   (1, 0), (0, 0), facing=lambda p_, nn=normal: nn)
            for k in range(-2, 3):
                self.light_points.append(tuple(ctr + along * (k * w / 5)))
        along = np.array([0.0, 0.0, 1.0])
        if self.construction:
            y = q["low_y"]
            for sx in (1, -1):
                for zc in q["z"]:
                    x = float(np.interp(abs(zc), (0.0, 43.0, 87.0), (121.0, 114.5, 98.0)))
                    bank(np.array([sx * x, y, zc]), sx, q["w"], q["h"], along)
                    # the lowered banks stand on temporary frames on the stripped risers
                    m.box("jx_truss", np.array([sx * (x + 1.0), (y - q["h"] / 2 + 36.0) / 2, zc]),
                          ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.6, max(0.3, (y - q["h"] / 2 - 36.0) / 2), q["w"] * 0.4),
                          uvscale=1 / 3.0)
                    m.quad("jx_dark", np.array([sx * (x + 0.4), y - 2.4, zc - 7.0]), np.array([sx * (x + 0.4), y - 2.4, zc + 7.0]),
                           np.array([sx * (x + 0.4), y + 2.0, zc + 7.0]), np.array([sx * (x + 0.4), y + 2.0, zc - 7.0]),
                           (0, 1), (2, 1), (2, 0), (0, 0), facing=lambda p_, sx_=sx: np.array([sx_, 0.0, 0.0]))
            return
        (bx, by), (tx, ty) = q["tower_base"], q["tower_top"]
        for sx in (1, -1):
            for zc in q["towers"]:
                base = np.array([sx * bx, by, zc])
                top = np.array([sx * tx, ty, zc])
                self._leaning_lattice(m, base, top, q["tower_d"] / 2, "jx_truss", width=q["tower_w"] / 2)
                ctr = top + np.array([-sx * 1.5, q["tower_bank_h"] / 2 - 1.0, 0.0])
                bank(ctr, sx, q["tower_bank_w"], q["tower_bank_h"], along)
                # the bank's back, seen from outside: its dark frame
                hw = along * (q["tower_bank_w"] / 2)
                up_ = np.array([0.0, q["tower_bank_h"] / 2, 0.0])
                back = ctr + np.array([sx * 0.6, 0.0, 0.0])
                m.quad("jx_steel", back - hw - up_, back + hw - up_, back + hw + up_, back - hw + up_, (0, 1), (1, 1), (1, 0),
                       (0, 0), facing=lambda p_, sx_=sx: np.array([sx_, 0.0, 0.0]))

    def _leaning_lattice(self, m, base, top, w, mat, width=None):
        """A lattice column from ``base`` to ``top`` (leaning in the x-y plane): ``w`` half its depth across the lean,
        ``width`` half its width along z (square when omitted); four faces of the see-through lattice and a cap."""
        d = top - base
        side = np.cross(d, np.array([0.0, 0.0, 1.0]))
        side = side / max(1e-9, math.np_norm(side)) * w
        depth = np.array([0.0, 0.0, width if width is not None else w])
        corners = [side + depth, -side + depth, -side - depth, side - depth]
        H = float(math.np_norm(d)) / (2 * w)
        mid = (base + top) / 2
        for a, b in zip(corners, corners[1:] + corners[:1]):
            p0, p1, p2, p3 = base + a, base + b, top + b, top + a
            m.quad(mat, p0, p1, p2, p3, (0, H), (1, H), (1, 0), (0, 0),
                   facing=lambda p_, c=mid: np.array([p_[0] - c[0], 0.0, p_[2] - c[2]]) + (p_ - c) * 0.0)
        m.quad("jx_steel", top + corners[0], top + corners[1], top + corners[2], top + corners[3], (0, 1), (1, 1), (1, 0), (0, 0),
               facing=up)

    def _pools(self):
        """The north end's platform with its two pools (2014); closed behind site fencing in 2026 (SOURCED: the north end
        zone spa deck offline), the pools drained."""
        q = self.p["pools"]
        m = self.meshes.setdefault("jx_pools", Mesh("jx_pools"))
        y = q["y"]
        m.quad("jx_deck", (q["x0"], y, q["z1"]), (q["x1"], y, q["z1"]), (q["x1"], y, q["z0"]), (q["x0"], y, q["z0"]),
               (0, 4), (8, 4), (8, 0), (0, 0), facing=up)
        for px, pz, hx, hz in q["pools"]:
            mat = "jx_drained" if self.construction else "jx_water"
            m.quad(mat, (px - hx, y + 0.05, pz + hz), (px + hx, y + 0.05, pz + hz), (px + hx, y + 0.05, pz - hz),
                   (px - hx, y + 0.05, pz - hz), (0, 1), (1, 1), (1, 0), (0, 0), facing=up)
        if self.construction:
            h = self.p["construction"]["fence_h"]
            ring = [(q["x0"], q["z0"]), (q["x1"], q["z0"]), (q["x1"], q["z1"]), (q["x0"], q["z1"]), (q["x0"], q["z0"])]
            for (x0, z0), (x1, z1) in zip(ring[:-1], ring[1:]):
                L = math.hypot(x1 - x0, z1 - z0)
                self._quad2(m, "jx_fence", (x0, y, z0), (x1, y, z1), (x1, y + h, z1), (x0, y + h, z0),
                            ((0, 1), (L / 4.0, 1), (L / 4.0, 0), (0, 0)))

    def wall_top(self, x, z):
        """The outer wall's top over (x, z): the upper decks' backs rise to the rim of the stands behind them (the
        sidelines' 400 level), never lower than the concourses' ``facade.top`` (DESIGN: the photos show the building's
        back as tall as its upper decks)."""
        cache = self.__dict__.get("_rim_polar")
        if cache is None:
            angs, tops = [], []
            for lp in self.loop:
                r = self.section(lp)["rim"]
                x, _y, z = self.at(lp, r[3], 0.0)              # where the stand's back is, not its front row
                angs.append(math.atan2(z, x))
                tops.append(r[2])
            order = np.argsort(angs)
            cache = (np.array(angs)[order], np.array(tops)[order])
            self._rim_polar = cache
        a, t = cache
        return max(self.p["facade"]["top"], float(np.interp(math.atan2(z, x), a, t, period=2 * math.pi)) + 0.5)

    def _facade(self):
        """The building on its OpenStreetMap outline (way 27258894): concrete and the teal panels of the 2016 renovation
        over the concourses, the walls up to the stands' rims behind them (DESIGN heights)."""
        ring, _pos = self.facade_ring(96)
        R = list(ring) + [ring[0]]
        L = [0.0]
        for a, b in zip(R[:-1], R[1:]):
            L.append(L[-1] + math.dist(a, b))
        tops = [self.wall_top(x, z) for x, z in R]
        m = self.meshes.setdefault("jx_facade", Mesh("jx_facade"))
        # the picture runs once from the ground to the highest rim (41.4 m) and 77 m along: the open concourses, the glass, the
        # stands' underside on its raker beams, the dark band at the top (the August 2026 street photo)
        H = max(tops) - GRADE + 0.5
        m.grid("jx_facade", [[(x, GRADE - 0.5, z) for x, z in R], [(x, t, z) for (x, z), t in zip(R, tops)]],
               [[(s / 77.0, 1.0) for s in L], [(s / 77.0, 1.0 - (t - GRADE + 0.5) / H) for s, t in zip(L, tops)]],
               facing=lambda p_: np.array([p_[0], 0.0, p_[2]]))
        inner = [(x * 0.992, z * 0.992) for x, z in R]
        m.grid("jx_concrete", [[(x, t, z) for (x, z), t in zip(R, tops)], [(x, t, z) for (x, z), t in zip(inner, tops)]],
               [[(s / 24.0, 0.0) for s in L], [(s / 24.0, 0.1) for s in L]], facing=up)
        # EverBank Stadium on the dark band, three times on each side
        q = self.p["facade"]
        for i, ((ax, az), (bx, bz)) in enumerate(zip(R[:-1], R[1:])):
            mid = np.array([(ax + bx) / 2, 0.0, (az + bz) / 2])
            if not (tops[i] > 41.0 and tops[(i + 1) % len(tops)] > 41.0) or min(abs(mid[2] - z) for z in q["names"]) > 2.6:
                continue
            d = np.array([bx - ax, 0.0, bz - az])
            d = d / math.np_norm(d)
            n = np.array([d[2], 0.0, -d[0]])
            n = n if n[0] * mid[0] + n[2] * mid[2] > 0 else -n
            r = np.cross((0.0, 1.0, 0.0), n)                 # the reader's right, standing outside
            c = mid + n * 0.35 + np.array([0.0, max(tops) - H * 0.085, 0.0])
            w, h = q["name_w"] / 2, q["name_w"] / 16
            m.quad("jx_letters", c - r * w - [0, h, 0], c + r * w - [0, h, 0], c + r * w + [0, h, 0], c - r * w + [0, h, 0],
                   (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda _p, n=n: n)

    def _decks(self):
        """The building's roofs between the bowl's back and the outer walls (DESIGN; the 2025 orthophoto's pale roofs):
        from the club glass's top on the sidelines and the south end, or from the top walk's end elsewhere, out to the
        facade's top."""
        m = self.meshes.setdefault("jx_decks", Mesh("jx_decks"))
        inner, outer, uv_in, uv_out = [], [], [], []
        for lp in self.loop:
            sec = self.section(lp)
            r = sec["rim"]
            d_in, y_in = r[3], r[2]
            d_out = self.facade_depth(lp) - 0.4
            d_in = min(d_in, d_out - 0.5)
            inner.append(self.at(lp, d_in, y_in))
            xo, _yo, zo = self.at(lp, d_out, 0.0)
            outer.append(self.at(lp, d_out, self.wall_top(xo, zo)))
            uv_in.append((lp.s / 20.0, 0.0))
            uv_out.append((lp.s / 20.0, (d_out - d_in) / 20.0))
        m.grid("jx_roof", [inner, outer], [uv_in, uv_out], facing=up)

    def daily_keep_out(self):
        """Daily's Place's outline grown 6 m about its centre (the environment kit keeps its lots, roads, trees
        and blocks off it)."""
        P = np.array(footprint()["daily"], float)
        V = P - P.mean(axis=0)
        V /= np.maximum(math.np_norm(V, axis=1, keepdims=True), 1e-9)
        return [tuple(map(float, p)) for p in P + V * 6.0]

    def _daily_place(self):
        """Daily's Place (2017): the amphitheatre south of the stadium on its OpenStreetMap outline, its walls and its white
        fabric roof (DESIGN height)."""
        fp = footprint()
        pts = fp.get("daily")
        if not pts:
            return
        m = self.meshes.setdefault("jx_daily", Mesh("jx_daily"))
        top = GRADE + self.p["daily"]["top"]
        self._extrude(m, pts, GRADE, top - 4.0, "jx_concrete", "jx_fabric")
        c = np.mean(np.array(pts, float), axis=0)
        ring = [tuple(p) for p in pts]
        for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1]):
            tri = [(x0, top - 4.0, z0), (x1, top - 4.0, z1), (float(c[0]), top, float(c[1]))]
            p0, p1, p2 = (np.array(v_, float) for v_ in tri)
            n_ = np.cross(p1 - p0, p2 - p0)
            if n_[1] < 0:
                p1, p2 = p2, p1
                n_ = -n_
            n_ = n_ / max(1e-9, math.np_norm(n_))
            ids = [m.v(tuple(v_), (float(v_[0]) / 20.0, float(v_[2]) / 20.0), tuple(n_)) for v_ in (p0, p1, p2)]
            m.strip("jx_fabric", ids)

    def _construction(self):
        """The 2026 construction's cranes (SOURCED: jaguars.com 2026-02-25, NFL.com August 2026, the 2026 game pictures;
        DESIGN geometry): three tower cranes just outside the stadium (lattice masts, jibs, counter-jibs with their
        weights, cabs). The canopy's first steel is ``_frame``, the cloths over the stripped rows ``_cloths``."""
        q = self.p["construction"]
        m = self.meshes.setdefault("jx_site", Mesh("jx_site"))
        self._frame()
        self._cloths()
        for x, z, heading in q["cranes"]:
            self._crane(m, x, z, math.radians(heading))
    @staticmethod
    def _quad2(m, mat, a, b, c, d, uv):
        """A thin part seen from both sides (the game culls back faces): the quad and its mirror winding."""
        m.quad(mat, a, b, c, d, *uv, facing=None)
        m.quad(mat, b, a, d, c, uv[1], uv[0], uv[3], uv[2], facing=None)

    def _lattice_column(self, m, x, z, y0, y1, w, mat):
        """A square lattice column: four faces of the see-through lattice texture and a cap."""
        c = [(x - w, z - w), (x + w, z - w), (x + w, z + w), (x - w, z + w)]
        H = (y1 - y0) / (2 * w)
        for (ax, az), (bx, bz) in zip(c, c[1:] + c[:1]):
            m.quad(mat, (ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az), (0, H), (1, H), (1, 0), (0, 0),
                   facing=lambda p_, x_=x, z_=z: np.array([p_[0] - x_, 0.0, p_[2] - z_]))
        m.quad("jx_steel", (c[0][0], y1, c[0][1]), (c[1][0], y1, c[1][1]), (c[2][0], y1, c[2][1]), (c[3][0], y1, c[3][1]),
               (0, 1), (1, 1), (1, 0), (0, 0), facing=up)

    def _crane(self, m, x, z, heading):
        """A tower crane: the lattice mast, the jib and counter-jib at the top (turned to ``heading``), the counterweight,
        the cab and the hook's line."""
        q = self.p["construction"]
        w = q["mast_w"] / 2
        top = GRADE + q["crane_top"]
        self._lattice_column(m, x, z, GRADE, top, w, "jx_crane")
        d = np.array([math.cos(heading), 0.0, math.sin(heading)])
        s_ = np.array([-d[2], 0.0, d[0]]) * w
        base = np.array([x, top, z])
        for length, sign, h in ((q["jib"], 1.0, 2.2), (q["counter"], -1.0, 2.8)):
            tip = base + d * sign * length
            for off in (-s_, s_):
                self._quad2(m, "jx_crane", base + off, tip + off, tip + off + [0, h, 0], base + off + [0, h, 0],
                            ((0, 1), (length / 2.5, 1), (length / 2.5, 0), (0, 0)))
            self._quad2(m, "jx_crane", base - s_, tip - s_, tip + s_, base + s_,
                        ((0, 1), (length / 2.5, 1), (length / 2.5, 0), (0, 0)))
        cw = base - d * (q["counter"] - 3.0) + np.array([0.0, -1.2, 0.0])
        m.box("jx_steel", cw, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (2.2, 1.6, 2.2), uvscale=0.3)
        m.box("jx_cab", base + d * 2.5 + np.array([0.0, -1.6, 0.0]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (1.2, 1.2, 1.2),
              uvscale=0.5)
        # the apex over the mast and the hook's line down from the trolley
        self._quad2(m, "jx_crane", base - s_, base + s_, base + s_ + [0, 7.0, 0], base - s_ + [0, 7.0, 0],
                    ((0, 1), (1, 1), (1, 0), (0, 0)))
        trolley = base + d * (q["jib"] * 0.6)
        m.box("jx_steel", trolley - np.array([0.0, 14.0, 0.0]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.08, 14.0, 0.08),
              uvscale=0.2)

    #: b778 sd2: the crowd-reaction cutaway's point (the scene's ``nosebleed`` marker, written with its yaw by
    #: ``mm.place_cutaway``): in free air over the front of the +x lower bowl, where every fan of the 180 retail crowd
    #: cutscenes stands clear of the stands and every cutscene camera clear of the model (chosen by the sd2 search, 0.5 m
    #: over the lowest clear point; held by test_b778_crowd_cutaway). It stood on an upper-deck row: the fans stood in
    #: the seats (seen 2026-10-21 at Lucas Oil Stadium).
    CUTAWAY = (52.0, 11.5, 0.00)

    def build(self):
        loop = self.loop
        self.stripped = []
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"jx_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self.prefix = "jx"
        self.markers["jumbo"] = []
        self.board_frames = []
        self._deck_ends()
        self._terrace()
        self._wall_names()
        self._tunnels()
        self._corner_screens()
        self._play_clocks()
        self._end_board("south")
        self._end_board("north")
        self._lights()
        self._pools()
        self.nosebleed = self.CUTAWAY                 # b778 sd2: the crowd cutaway in free air (see CUTAWAY)
        self._facade()
        self._decks()
        self._daily_place()
        if self.construction:
            self._construction()
        self._exterior()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        self._late_floor()                # last, so that every earlier shape and the light baked for it stay as they are
        return self

    def _late_floor(self):
        """The walk between the first and the second stand: no camera looks down through the step to the lawn."""
        m = Mesh("late_sign_floor")
        self.meshes[m.name] = m
        # the yard in the four corners between the decks and the ramps, out to 4 m before the outer wall (a square reached 20 m
        # past it and lay black on the plaza in the pregame's outside shot)
        ring = [tuple(float(c) for c in p) for p in self.facade_ring(192)[0]]
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                rays = []
                for k in range(19):
                    a = math.radians(90.0 * k / 18)
                    dx, dz, reach = math.cos(a) * sx, math.sin(a) * sz, 64.0 / max(math.cos(a), math.sin(a))
                    for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1]):
                        ex, ez = x1 - x0, z1 - z0
                        det = ex * dz - ez * dx
                        if abs(det) > 1e-9:
                            r = (ex * (z0 - 62.0 * sz) - ez * (x0 - 62.0 * sx)) / det
                            t = (dx * (z0 - 62.0 * sz) - dz * (x0 - 62.0 * sx)) / det
                            if r > 0.0 and 0.0 <= t <= 1.0:
                                reach = min(reach, r - 4.0)
                    rays.append((dx, dz, reach))
                lim = [r for _dx, _dz, r in rays]             # no points into the stair towers
                for k in list(range(1, 19)) + list(range(17, -1, -1)) + list(range(1, 19)):
                    lim[k] = min(lim[k], min(lim[max(k - 1, 0)], lim[min(k + 1, 18)]) + 3.0)
                edge = [(62.0 * sx + dx * r, 3.05, 62.0 * sz + dz * r) for (dx, dz, _r), r in zip(rays, lim)]
                m.grid("jx_dark", [[(62.0 * sx, 3.05, 62.0 * sz)] * 19, edge],
                       [[(0.0, 0.0)] * 19, [(abs(x) / 4.0 - 15.5, abs(z) / 4.0 - 15.5) for x, _y, z in edge]], facing=up)
        for z0, z1 in ((86.5, 124.0), (-124.0, -86.5)):     # under the walk behind the end stands
            m.quad("jx_dark", (-46.0, 8.6, z0), (46.0, 8.6, z0), (46.0, 8.6, z1), (-46.0, 8.6, z1), (0, 0), (23, 0), (23, 10), (0, 10), facing=up)
        parts, cur = [], []
        for lp, sec in zip(self.loop, self.secs):
            if "rail" in sec:
                cur.append((lp, sec["rail"][0], sec["rail"][1]))
            elif cur:
                parts.append(cur)
                cur = []
        for run in parts + ([cur] if cur else []):
            if len(run) > 1:
                m.grid("jx_dark", [[self.at(lp, d + e, y - 0.05) for lp, d, y in run] for e in (-0.1, 7.0)],
                       [[(k / 2.0, v) for k in range(len(run))] for v in (0.0, 0.5)], facing=up)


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


def build(venue=VENUE, params=None, construction=True):
    return EverBank(params, venue, construction=construction).build()


# ------------------------------------------------------------------------------------------------ assembly

KEEP_PREFIXES = ("sideline_", "pyG", "banners_fan")   # the 2004 boxes on the wall (Riddell, NFL.com) go: no 2026 picture has them
KEEP_YARD = {"yardfront", "yardside"}
KEEP_MATERIALS_BY_CODE = {"crowd", "jumbo_tron"}
CLASS_OPAQUE, CLASS_ALPHA = sm.CLASS_OPAQUE, sm.CLASS_ALPHA

#: new materials: texture key, render class
MATERIALS = {
    "jx_seat_front": ("jx_seat_front", CLASS_OPAQUE), "jx_seat_mid": ("jx_seat_mid", CLASS_OPAQUE),
    "jx_seat_back": ("jx_seat_back", CLASS_OPAQUE), "jx_concrete": ("jx_concrete", CLASS_OPAQUE),
    "jx_wall": ("jx_wall", CLASS_OPAQUE), "LIGHT_jx_ribbon": ("LIGHT_jx_ribbon", CLASS_OPAQUE),
    "LIGHT_jx_glass": ("LIGHT_jx_glass", CLASS_OPAQUE), "LIGHT_jx_concourse": ("LIGHT_jx_concourse", CLASS_OPAQUE),
    "jx_portal": ("jx_portal", CLASS_OPAQUE), "jx_dark": ("jx_dark", CLASS_OPAQUE), "jx_black": ("jx_black", CLASS_OPAQUE),
    "jx_steel": ("jx_steel", CLASS_OPAQUE), "LIGHT_jx_lights": ("LIGHT_jx_lights", CLASS_OPAQUE),
    "LIGHT_jx_board_panel": ("LIGHT_jx_board_panel", CLASS_OPAQUE), "jx_letters": ("jx_letters", CLASS_ALPHA),
    "jx_facade": ("jx_facade", CLASS_OPAQUE), "jx_board_back": ("jx_board_back", CLASS_OPAQUE),
    "jx_roof": ("jx_roof", CLASS_OPAQUE), "jx_riser": ("jx_riser", CLASS_OPAQUE),
    "jx_deck": ("jx_deck", CLASS_OPAQUE), "jx_water": ("jx_water", CLASS_OPAQUE), "jx_drained": ("jx_drained", CLASS_OPAQUE),
    "jx_fence": ("jx_fence", CLASS_ALPHA), "jx_fabric": ("jx_fabric", CLASS_OPAQUE),
    "jx_truss": ("jx_truss", CLASS_ALPHA), "jx_crane": ("jx_crane", CLASS_ALPHA), "jx_cab": ("jx_cab", CLASS_OPAQUE),
    "jx_wall_names": ("jx_wall_names", CLASS_ALPHA), "jx_cloth": ("jx_cloth", CLASS_OPAQUE), "jx_pipe": ("jx_pipe", CLASS_OPAQUE),
    "jx_beam": ("jx_beam", CLASS_OPAQUE), "jx_roof_edge": ("jx_roof_edge", CLASS_OPAQUE),
    "jx_plaza": ("jx_plaza", CLASS_OPAQUE),
    **env.materials(VENUE),
}

#: baked vertex light (grey level) per material: day, afternoon, night (an open bowl: the sun on the outside surfaces, the
#: stands under a flat stadium light)
BASE = {
    "jx_seat_front": (214, 208, 198), "jx_seat_mid": (214, 208, 198), "jx_seat_back": (214, 208, 198),
    "crowd": (222, 216, 210), "jx_concrete": (208, 202, 194), "jx_wall": (230, 224, 220),
    "LIGHT_jx_ribbon": (255, 255, 255), "LIGHT_jx_glass": (190, 186, 255), "LIGHT_jx_concourse": (214, 208, 255),
    "jx_portal": (160, 156, 150), "jx_dark": (190, 186, 180), "jx_black": (200, 196, 190), "jx_steel": (214, 206, 150),
    "LIGHT_jx_lights": (255, 255, 255), "LIGHT_jx_board_panel": (255, 255, 255), "jumbo_tron": (255, 255, 255),
    "jx_letters": (255, 255, 255), "jx_facade": (226, 212, 120), "jx_board_back": (220, 208, 110),
    "jx_roof": (226, 214, 110), "jx_riser": (212, 204, 160), "jx_deck": (220, 210, 150), "jx_water": (232, 224, 200),
    "jx_drained": (210, 202, 150), "jx_fence": (220, 210, 150), "jx_fabric": (234, 224, 130),
    "jx_truss": (220, 210, 140), "jx_crane": (232, 222, 150), "jx_cab": (220, 210, 140), "jx_wall_names": (240, 234, 230), "jx_cloth": (214, 206, 190),
    "jx_pipe": (236, 226, 190), "jx_beam": (224, 214, 180), "jx_roof_edge": (214, 206, 170),
    "jx_plaza": (226, 210, 120),
}
#: the sun over Jacksonville (DESIGN): by day high in the south (bearing 180: +z, high), in the afternoon low in the
#: west-south-west (bearing 250: -x, a little +z)
SUN = {"d": (0.03, 0.84, 0.54), "a": (-0.76, 0.52, 0.28), "n": None}
TINT = {"d": (1.0, 1.0, 1.0), "a": (1.0, 0.95, 0.88), "n": (0.97, 0.99, 1.03)}
#: rain and snow grey what is outside
OVERCAST = {"r": (0.80, 0.83, 0.88), "s": (0.90, 0.92, 0.96)}
OUTSIDE = {"jx_steel", "jx_pipe", "jx_beam", "jx_letters", "jx_facade", "jx_board_back", "jx_roof", "jx_fabric", "jx_truss", "jx_crane",
           "jx_cab", "jx_fence", "jx_plaza"}
#: the bowl: one level for every surface there (the stands are lit evenly in the retail scenes too)
INSIDE_LIGHT = 0.94


#: the live feed's vertex colour, the same in every light (st2 lab 2's rule, 2026-09-27: the screen draws the game's
#: previous frame at twice its vertex colour, so 116 keeps the loop gain about 1 and a screen that sees itself cannot
#: flood white)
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
    if mat == "jx_concrete":
        f = np.where(N[:, 1] < -0.5, f * 0.6, f)
    tint = TINT[tod] if outside else (1.0, 1.0, 1.0)
    if (outside or not mat.startswith("LIGHT_")) and weather in OVERCAST and not mat.startswith("LIGHT_"):
        tint = tuple(a * b for a, b in zip(tint, OVERCAST[weather]))
    out = np.zeros((n, 4), np.uint8)
    for k in range(3):
        out[:, k] = np.clip(base * f * tint[k], 0, 255)
    out[:, 3] = 255
    if mat in ("jx_facade", "jx_board_back", "jx_steel", "jx_truss", "jx_fabric") and outside and tod == "n":
        k = np.clip((P[:, 1] - GRADE) / 60.0, 0, 1)
        out[:, 0] = np.clip(140 - 60 * k, 0, 255); out[:, 1] = np.clip(138 - 60 * k, 0, 255); out[:, 2] = np.clip(136 - 50 * k, 0, 255)
    return out


def _rgba(path):
    path = official.resolve_path(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGBA"))


def _textures(venue, tod, weather):
    art = ART_DIR
    # MATERIALS order (deterministic across processes); the environment kit draws its own
    keys = [k for k in dict.fromkeys(k for k, _c in MATERIALS.values()) if not k.startswith("env_")]
    out = {key: _rgba(art / f"{key}.png") for key in keys}
    out.update(env.textures(venue, tod, weather))
    return out


#: the game's digits on both boards' two stat panels (slot spacing, half width, half height, metres) and their height
#: on the panel (a fraction of the board's height)
#: the play clocks' black boxes over the end walls, right of the goal post as the offense looks at them (their middle's height,
#: half size, and how far they stand before the wall; DESIGN places)
PLAY_CLOCK = dict(x=7.5, y=3.7, hw=1.5, hh=1.12, out=0.25)
DIGIT_SLOT, DIGIT_HW, DIGIT_HH, DIGIT_Y = 1.6, 0.66, 1.05, 0.66


def adjust_digits(shape, sc, model):
    """The score and clock digits onto the two stat panels of both boards (the game's own digits: a strip in each panel's dark
    window); the play clocks onto the end walls."""
    P, _C, UV = sm._vertices(shape)
    P = P.copy()
    strips = [dict(centre=pc + b["face"] * 0.12 + np.array([0.0, b["height"] * DIGIT_Y, 0.0]), right=b["right"])
              for b in model.board_frames[:2] for pc in b["panels"]]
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
                right = np.array([-zs, 0.0, 0.0])
                centre = np.array([0.0, PLAY_CLOCK["y"], zs * (wall_z - PLAY_CLOCK["out"] - 0.03)]) + right * (PLAY_CLOCK["x"] + side * 0.68)
                sm._place_quad(P, UV, quad, centre, right, np.array([0.0, 1.0, 0.0]), 0.54, 0.84)
            else:
                s_ = strips[n % len(strips)]
                slot = sm.DIGIT_SLOTS.get(mname, 5)
                centre = s_["centre"] + s_["right"] * ((slot - 5) * DIGIT_SLOT)
                sm._place_quad(P, UV, quad, centre, s_["right"], np.array([0.0, 1.0, 0.0]), DIGIT_HW, DIGIT_HH)
    sb.set_positions(shape, [tuple(v * 100.0) for v in P])


def nudge_props(shape, limit_x, ring=None):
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
        # a piece that reaches the field wall steps in toward the field until all of it stands before the wall
        for _step in range(12):
            if ring is None or all(sm._point_in_poly(P[i][0], P[i][2], ring) for i in idx):
                break
            side = 1.0 if sum(P[i][0] for i in idx) > 0 else -1.0
            for i in idx:
                P[i] = P[i] - np.array([0.25 * side, 0.0, 0.0])
            moved += _step == 0
    if moved:
        sb.set_positions(shape, [tuple(p * 100.0) for p in P])
    return moved


#: the away bench area's pieces end here (metres, +x): the retail s12 props reach x 44.0 (PROVED OFFLINE), so none moves
PROP_LIMIT_X = 44.5


def flare_points(model):
    """The four flare markers: over the roof's floodlight ring at its 45, 135, 225 and 315 degree points, u6's FLARE_HEIGHT
    (300 m) up (u6's lab 5, PROVED IN GAME at SoFi: no flare discs in the flyover, short night shadows under the feet).
    Out of every EverBank Stadium shot too (test: Cameras)."""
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
    """The dry bundle of the same time of day (s12nr.iff -> s12nd.iff)."""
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
    """The EverBank Stadium scene for one bundle, built on the retail scene's records the engine reads."""
    ml = sm._ml()
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(retail_bundle)["stadium"]
    _rec, dec = ml._scene(retail_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape, tmpl_node = sm._template_shape(sc)
    tex_tmpl = next(t for t in sc.textures)
    yard = sm.extract(sc, sc.shapes, lambda n: n in KEEP_YARD, "jx_yard", tmpl_shape)
    # the score once more for the other board (2004 has two faces of each score digit and six of each clock digit): the game
    # changes a digit's material, so every face with it shows the same number
    again = []
    for shp in sc.shapes:
        faces = [f for f in shp.submeshes if "_score_" in sc.materials[f.material].name]
        if faces:
            again.append(copy.copy(shp))
            again[-1].submeshes = faces
    digits = sm.extract(sc, list(sc.shapes) + again, lambda n: n.startswith("digit_"), "jx_digits", tmpl_shape)
    sc.shapes = [s for s in sc.shapes if s.name.startswith(KEEP_PREFIXES)]
    ring = [(lp.x, lp.z) for lp in model.loop[:-1]]
    for s in sc.shapes:
        if s.name.startswith("sideline_"):
            s.submeshes = [q for q in s.submeshes if sc.materials[q.material].name != "Snow"]    # 2004 heaps of snow: this is Florida
            s.record = bytearray(s.record)
            struct.pack_into("<H", s.record, 0x54, len(s.submeshes))
            nudge_props(s, PROP_LIMIT_X if s.name.startswith("sideline_away") else 1e9, ring)
    hm.gear_colours(sc, {"lambert1_new": (44, 44, 48), "lambert3": (44, 44, 48)})   # the green rolled cover in charcoal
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
    its stadium scene replaced by the EverBank Stadium model and its intro cameras rewritten when ``cameras`` gives the shots.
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

#: The field (the retail s12 field is grass, one flat colour quad between the goal lines; the grass word stays retail and
#: Modern playing surfaces lays the 2026 turf): the model paints it mown in 5-yard bands (u runs along the field once the
#: quad's UVs are remapped, in place), the grass outside the field of play, and lays the Jaguars' 2026 end zones and
#: midfield from the league project's art (u4's NE folder), composited over clean grass. The retail s12 field lays its
#: endzone_N_* panels at -z (the north end here) and its endzone_S_* panels at +z, both on the same three textures
#: (PROVED OFFLINE, test: Field), so each end's art goes in its own half of the shared textures (u6's split at SoFi).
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
    """{material: RGBA} of the Jaguars' field art in a league art root (``<root>/<team dir>/venue`` for prefix s12), or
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
    """The EverBank Stadium field for one bundle (decoded, the retail layout kept); ``half`` draws the team marks at half detail
    (u6's ``_half_detail``: each texel doubled, for the small snow spans)."""
    ml = sm._ml()
    out = bytearray(decoded)
    rows = ml.texture_rows(rec)
    grass = _rgba(FIELD_ART / "jx_grass.png")
    outside = _rgba(FIELD_ART / "jx_grass_outside.png")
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

#: The components each retail s12 intro camera's channel carries (PROVED OFFLINE from the retail s12dd and s12ns intro
#: cameras): camera 1 all five; camera 2 all but pitch; camera 3 only y, z and pitch (it plays on x = 0 looking north);
#: camera 4 all but x (it plays on x = 0); camera 5 all five. A component a channel lacks plays as 0 (u6).
CAMERA_COMPONENTS_PRESENT = ({"x", "y", "z", "pitch", "yaw"}, {"x", "y", "z", "yaw"}, {"y", "z", "pitch"},
                             {"y", "z", "pitch", "yaw"}, {"x", "y", "z", "pitch", "yaw"})

#: DESIGN, pass 1: the EverBank Stadium flyover, one shot per retail camera, each wanting 0 wherever its camera carries
#: nothing.
#: 1: outside from the west over the lots, the cranes and the canopy's white steel over the west side, drifting north;
#: 2 (level): over the south end building looking north down the bowl to the north board and the stripped 400 level;
#: 3 (on the axis, looking north): a crane in the south end zone rising toward the north board;
#: 4 (on the axis): outside from the south over Daily's Place's roof toward the south board's back, turning;
#: 5: field level in the north end zone looking south to the south board.
_OUTSIDE = dict(eye=(-320.0, 70.0, 120.0), target=(-60.0, 30.0, -10.0), fov=38.0, rates=dict(z=-6.0, x=2.0))
_SOUTH = dict(eye=(-20.0, 34.0, 96.0), target=(10.0, 34.0, -130.0), fov=46.0, rates=dict(z=-3.0, yaw=1.0))
_CRANE = dict(eye=(0.0, 6.0, 54.0), target=(0.0, 32.0, -140.0), fov=46.0, rates=dict(y=2.2, pitch=0.3))
_DAILY = dict(eye=(0.0, 80.0, 360.0), target=(0.0, 30.0, 100.0), fov=40.0, rates=dict(z=-8.0, yaw=0.8))
_FIELD_NORTH = dict(eye=(0.0, 2.5, -54.0), target=(0.0, 30.0, 150.0), fov=44.0, rates=dict(z=3.0))
#: what the game plays over each shot's 8 s (``mm.write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
JX_MOVES = [
    dict(at=4, x=-2.5, y=-5, z=5, yaw=-3.5),
    dict(at=4, x=-5, yaw=2.8),
    dict(at=0, y=5),
    dict(at=4, yaw=4),
    dict(at=4, x=3.5, yaw=1.4),
]
JX_SHOTS = mm.with_moves([_OUTSIDE, _SOUTH, _CRANE, _DAILY, _FIELD_NORTH], JX_MOVES)


def everbank_shots():
    out = []
    for s, present in zip(JX_SHOTS, CAMERA_COMPONENTS_PRESENT):
        yaw, pitch = mm.look_angles(s["eye"], s["target"])
        out.append(sm.effective_shot(dict(s, yaw=yaw, pitch=pitch), present))
    return out


# ------------------------------------------------------------------------------------------------ bundles

VARIANTS = tuple(f"{VENUE}{t}{w}.iff" for t in "dan" for w in "drs")


def _compile(job):
    """Worker: (name, retail bundle, the dry retail bundle of the same time of day, construction)."""
    name, data, dry, construction = job
    out, info = model_bundle(data, name, build(venue=name[:3], construction=construction), cameras=everbank_shots(),
                             dry_bundle=dry)
    return name, out, info


def _venue_pins():
    """{bundle name: pin (name, name_id, outer, size, retail_sha256, sites)} of the nine s12 bundles (u4's venue
    table)."""
    from . import nfl2k5_modern_venues_2026 as mv
    return {pin["name"]: pin for pin in mv.venues()[VENUE]["bundles"]}


def _entry(archive, pin):
    from . import nfl2k5_modern_venues_2026 as mv
    entry = mv._entry(archive, pin)
    sb.require(entry is not None, f"{pin['name']}: the archive entry differs from the venue table")
    return entry


def read_retail(source):
    """{bundle name: retail bytes} of the nine s12 bundles, each checked against its pinned SHA-256."""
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
    """(start, end) of the EverBank Stadium stretch: from the cityscape chunk to the end of the intro cameras."""
    ml = sm._ml()
    scenes = ml.bundle_scenes(bundle)
    cam, _dec = mm._cameras_chunk(bundle)
    return scenes["cityscape"].offset, cam.offset + 32 + cam.stored_size


def build_all(source, *, workers=None, progress=None, names=None, construction=True):
    """{name: (retail bundle, model bundle, info)} for the nine bundles (or ``names``), compiled in parallel."""
    ml = sm._ml()
    retail = read_retail(source)
    out = {}
    for name, model, info in ml.run_jobs(_compile, [(n, retail[n], retail[dry_of(n)], construction)
                                                    for n in (names or VARIANTS)],
                                         workers=workers, progress=progress, label="EverBank Stadium"):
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
    """(field span of the same size, receipt) for one retail bundle: the EverBank Stadium field, graded by Modern colour when its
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
    raise sb.ScneBuildError(f"{name}: the EverBank Stadium field does not fit its span: " + " | ".join(attempts))


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_everbank_model_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_everbank_receipt/v1"
BUILD_CAPTION = "EverBank Stadium for the Jaguars (experimental)"
HELP_TEXT = (
    "The Jacksonville Jaguars' EverBank Stadium, built as a new model for Jaguars home games: the bowl with its club "
    "levels and upper decks, the two 2014 end zone boards (362 ft long) with the live feed and the score, the north "
    "end's pool deck, the light banks, the building, Daily's Place, the lots, roads and river round it, and a new "
    "pregame flyover with exterior passes. The 2026 construction (its own switch, on by default) strips the 400 level "
    "to bare risers and adds the canopy's white steel on its legs outside the walls, three tower cranes, the lowered lights and the big cloths; "
    "off, it is the 2025 stadium. The field is grass mown in 5-yard bands with the 2026 venue art's Jaguars end zones "
    "and midfield when that option is on. The row reads EverBank Stadium, Jacksonville, FL, with the season's capacity. "
    "The 2026 venue art leaves the Jaguars' packages to it. Off in every preset; appearance in game is unwitnessed."
)
CONSTRUCTION_CAPTION = "EverBank Stadium: the 2026 construction (on: the season as it stands; off: the 2025 stadium)"
CONSTRUCTION_HELP = (
    "With EverBank Stadium on: the 2026 season's construction (the 400 level stripped to bare risers, the canopy's white "
    "steel over the side stands, three tower cranes, the lights lowered, big cloths over the empty rows, the north "
    "pool deck closed) and the season's capacity (42,507). Off gives the 2025 stadium and its 67,814 seats. On by "
    "default with the stadium; appearance in game is unwitnessed."
)
_PINS = None


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "EverBank Stadium pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported EverBank Stadium pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile the nine stretches from a retail source and pin them (the field depends on the art root
    and the Modern colour settings, so the receipt records it instead)."""
    built = build_all(source, progress=progress)
    classic = build_all(source, progress=progress, construction=False)
    bundles = []
    for name in VARIANTS:
        retail, model, info = built[name]
        start, end = stretch(retail)
        bundles.append(dict(name=name, size=len(retail), offset=start, length=end - start,
                            retail_sha256=sha(retail[start:end]), model_sha256=sha(model[start:end]),
                            classic_sha256=sha(classic[name][1][start:end]),
                            system=info["system"], video=info["video"], scratch=info["scratch"], shapes=info["shapes"],
                            vertices=info["vertices"]))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, bundles=bundles, source_note="compiled from the retail archive")
    Path(out_path).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return doc


def _pin(name):
    return next(p for p in model_pins()["bundles"] if p["name"] == name)


def bundle_state(archive, name, *, fan_receipt=None):
    """retail / applied / foreign for the EverBank Stadium stretch of one of the nine bundles."""
    pin = _pin(name)
    e = _entry(archive, _venue_pins()[name])
    if e.size != pin["size"]:
        return "foreign"
    have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
    from . import nfl2k5_model_fan_art as fans
    if fans.applied(have, pin, fan_receipt):
        return "applied"
    if have in (pin["model_sha256"], pin["classic_sha256"]):
        return "applied"
    return "retail" if have == pin["retail_sha256"] else "foreign"


def receipt_path(source):
    return Path(str(source) + ".everbank.json")


def read_receipt(source):
    path = receipt_path(source)
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    sb.require(doc.get("schema") == RECEIPT_SCHEMA, "unsupported EverBank Stadium receipt")
    return doc


def image_status(source):
    """retail / applied / mixed / foreign across the nine stretches and the s12 row."""
    from . import nfl2k5_everbank_venue as agv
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


def construction_status(source):
    """The 2026 construction sub-option's state in an image: "retail" (a retail source: the option can still choose),
    "on" or "off" (EverBank Stadium applied with or without the construction), else "mixed" or "foreign"."""
    state = image_status(source)
    if state != "applied":
        return state
    ml = sm._ml()
    seen = set()
    from . import nfl2k5_model_fan_art as fans
    fan_rows = fans.receipt_rows(source, read_receipt(source))
    with ml._outer_image()(str(source)) as archive:
        for name in VARIANTS:
            pin = _pin(name)
            e = _entry(archive, _venue_pins()[name])
            have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
            fan = fan_rows.get(name, {}).get("fan_art")
            if fans.applied(have, pin, fan):
                have = fan["before_sha256"]
            if have == pin["model_sha256"]:
                seen.add("on")
            elif have == pin["classic_sha256"]:
                seen.add("off")
            else:
                return "foreign"
    return seen.pop() if len(seen) == 1 else "mixed"


def verify(source, *, enabled=True):
    state = image_status(source)
    sb.require(state == ("applied" if enabled else "retail"), f"EverBank Stadium state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False, bundles=len(VARIANTS))


@official.requires_pack("modern_everbank")
def check_request(source):
    """The build's quick check before any copy: the stretches and the row are retail (or already EverBank Stadium)."""
    state = image_status(source)
    sb.require(state in ("retail", "applied"), f"the Jaguars stadium packages are {state}; build from a supported retail "
               "source")
    return dict(state=state)


def _compose(job):
    """Worker: (name, retail bundle, current image bundle, colour settings or None, outer, team art or None, the dry
    retail bundle of the same time of day)."""
    name, retail, current, settings, outer, team, dry, construction = job
    model, info = model_bundle(retail, name, build(venue=name[:3], construction=construction), cameras=everbank_shots(),
                               dry_bundle=dry)
    field, finfo = field_span(retail, name, team=team, colour_settings=settings, outer_index=outer)
    ml = sm._ml()
    chunk = ml.bundle_scenes(retail)["field"]
    start, end = stretch(retail)
    out = bytearray(current)
    out[chunk.offset:chunk.offset + len(field)] = field
    out[start:end] = model[start:end]
    return name, bytes(out), dict(info, field=finfo)


@official.requires_pack("modern_everbank")
def apply_to_image(target, *, retail_source, art_root=None, progress=None, workers=None, construction=True):
    """Build step (after Modern colour and the 2026 venue art, which leaves s12 to it): the EverBank Stadium field, stadium,
    cameras and collapsed cityscape of the nine bundles, and the s12 row. The retail bundles come from ``retail_source``;
    the image's own bundles keep every other chunk (Modern colour's normal map and tint word). With Modern colour on, the
    field is composed before the colour grade and compressed once, and the colour receipt is updated so Modern colour
    still recognizes its bytes. ``art_root`` is the 2026 venue art folder: its Jaguars end zones and midfield go onto the
    new field (without it the field keeps the retail end zones). ``construction`` (on by default) builds the 2026
    season's construction into the stadium and the row's 2026 capacity; off, the 2025 stadium and capacity.
    Retained fan banners use this same art root through nfl2k5_model_fan_art;
    the composed model stretch is recorded and verified in the build receipt.
    """
    from copy import deepcopy
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_everbank_venue as agv
    ml = sm._ml()
    say = progress or (lambda message, done, total: None)
    sb.require(read_receipt(target) is None, "the output already carries EverBank Stadium")
    state = image_status(target)
    if state == "applied":
        return dict(state="already_applied", **verify(target))
    sb.require(state == "retail", f"EverBank Stadium needs retail Jaguars packages (found {state})")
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
    jobs = [(n, retail[n], current[n], settings, pins[n]["outer"], team or None, retail[dry_of(n)], bool(construction))
            for n in VARIANTS]
    receipt = dict(schema=RECEIPT_SCHEMA, label=LABEL, runtime_witnessed=False, colour=settings is not None, bundles={},
                   team_art=sorted(team), art_root=str(art_root) if art_root else None, construction=bool(construction))
    new_colour = deepcopy(colour_receipt) if colour_receipt else None
    results = ml.run_jobs(_compose, jobs, workers=workers, progress=say, label="EverBank Stadium")
    from . import nfl2k5_model_fan_art as fans
    results = fans.paint_results(results, retail, art_root, model_pins())
    with ml._outer_image()(str(target), writable=True) as archive:
        for name, after, info in results:
            e = _entry(archive, pins[name])
            before = archive.read(e.virtual_offset, e.size)
            sb.require(before == current[name], f"{name}: the bundle changed during the build")
            sb.require(len(after) == len(before), f"{name}: the EverBank Stadium bundle changed size")
            archive.write(e.virtual_offset, after)
            sb.require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["bundles"][name] = dict(outer=pins[name]["outer"], applied_sha256=sha(after),
                                            field=info.get("field"), system=info["system"], video=info["video"],
                                            fan_art=info.get("fan_art"))
            if new_colour is not None and name in new_colour.get("bundle_pins", {}):
                row = new_colour["bundle_pins"][name]
                new_colour["bundle_pins"][name] = dict(row, applied_sha256=sha(after), sites=[
                    dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row["sites"]])
        receipt["rost"] = agv.apply_rost(archive, construction=construction)
    if new_colour is not None:
        new_colour["everbank"] = dict(bundles=sorted(receipt["bundles"]))
        colour_after = sm._colour_states(target, new_colour)
        mine = set(receipt["bundles"])
        wrong = sorted(n for n in mine if colour_after[n] != new_colour["state"])
        sb.require(not wrong, f"the colour read-back failed after EverBank Stadium: {', '.join(wrong)}")
        moved = sorted(n for n in colour_after if n not in mine and colour_after[n] != colour_before[n])
        sb.require(not moved, f"EverBank Stadium changed the colour state of other bundles: {', '.join(moved)}")
        colour._save_image_receipt(target, new_colour)
    receipt_path(target).write_text(json.dumps(receipt, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    fans.preserve_receipts(target, receipt)
    say("EverBank Stadium: done", 1, 1)
    return dict(verify(target), bundles_written=len(results), colour=settings is not None, team_art=sorted(team),
                construction=bool(construction))


def apply_lab_disc(disc, source, *, art_root=None, progress=None, construction=True):
    """Lab only: the Build step on an already built disc."""
    return apply_to_image(disc, retail_source=source, art_root=art_root, progress=progress, construction=construction)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_everbank_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-dir", help="compile the model into retail bundles read from a folder (author time)")
    b.add_argument("retail_dir"); b.add_argument("out"); b.add_argument("--names", nargs="*")
    b.add_argument("--art-root", default=None)
    a = sub.add_parser("apply-lab", help="lab only: write the EverBank Stadium stretches, fields and row into a built disc")
    a.add_argument("disc"); a.add_argument("--source", required=True); a.add_argument("--art-root", default=None)
    a.add_argument("--classic", action="store_true", help="the 2025 stadium, without the 2026 construction")
    b.add_argument("--classic", action="store_true")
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
            _n, model, i = _compile((name, data, (Path(args.retail_dir) / dry_of(name)).read_bytes(), not args.classic))
            field, finfo = field_span(data, name, team=team)
            chunk = sm._ml().bundle_scenes(data)["field"]
            model = model[:chunk.offset] + field + model[chunk.offset + len(field):]
            (out / name).write_bytes(model)
            info[name] = dict({k: v for k, v in i.items() if k != "cityscape"}, field=finfo)
            print(name, "decoded", i["system"] + i["video"], "retail", i["retail_system"] + i["retail_video"],
                  "stored", i["stored"], "vertices", i["vertices"], "field cap", finfo["palette_cap"], flush=True)
        (out / "build.json").write_text(json.dumps(info, indent=1, default=str) + "\n", newline="\n")
        return 0
    receipt = apply_lab_disc(args.disc, args.source, art_root=args.art_root, progress=say, construction=not args.classic)
    Path(str(args.disc) + ".st2-everbank.json").write_text(json.dumps(receipt, indent=1, default=str) + "\n", newline="\n")
    print("ST2_EVERBANK_APPLIED", receipt.get("bundles_written"), receipt.get("state"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
