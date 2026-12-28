"""Modern MetLife model (experimental): MetLife Stadium rebuilt as a new stadium scene for the Giants (s18) and
Jets (s19) venue records, all eighteen bundles (day, afternoon, night; dry, rain, snow).

Job u5 (2026-09-23/24). The skin (``nfl2k5_modern_metlife``) repainted Giants Stadium; this option replaces the
stadium scene itself with a model built from scratch to MetLife's real plan and section:

* the seating bowl: the 100 level, the 360 degree ribbon, Suite Level 3, the club fascia, the 200 level, Suite Levels 5
  and 6 on the sidelines, the board band at the ends, the 300 level, soffits and the rim, with crowd billboards in
  the retail convention (the runtime crowd atlas: U picks a quarter strip, V runs along the row at 9.14 m a unit);
* the four corner video boards (35 x 9.1 m) on the ``jumbo_tron`` material the game feeds live, with the score and
  clock digits moved onto them;
* the Solar Ring (47 frames on the rim) with its LED strip (team colour at night) and the light-glow and flare
  markers moved onto it;
* the facade on the real footprint (OpenStreetMap), limestone base, aluminium louvres (glass lit in team colour at
  night) and the concourse roof;
* kept from retail because the engine or gameplay uses them: the field scene, the sideline props, pylons and yard
  markers, the field-level banners (projected onto the new wall), the 190 markers, and every material the executable
  looks up by name (``crowd``, ``jumbo_tron``, ``digit_*``).

The scene is written from scratch by ``nfl2k5_scne_builder`` and fitted into the retail stored span of each bundle's
stadium chunk (a literal fill up to the stored size, scratch word at the exact in-place minimum), so every bundle
and archive entry keeps its size and nothing else on the disc moves. The decoded scene is smaller than retail.
Geometry is in metres here (x across, +x west on the broadcast side; y up; z along, +z north) and centimetres in the
game. EXPERIMENTAL and UNWITNESSED in game unless a report says otherwise.
"""
from __future__ import annotations

from . import nfl2k5_official_marks as official

import hashlib
import json
from . import exact_math as math
import struct
from pathlib import Path

class _LazyNumpy:
    # b76 main: the Build panel imports this module for its caption and help text, and both studios must open every
    # page without numpy (tests/mod_editor/test_numpy_optional.py). numpy loads on first use, when a model is built.
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()
from PIL import Image

from . import nfl2k5_modern_metlife as ml
from . import nfl2k5_scne_builder as sb
from . import nfl2k5_stadium_environment as env
from . import nfl2k5_stadium_places as stadium_places
from . import nfl2k5_stadium_shadow as shadow

OWNER = "nfl2k5_metlife_model"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_metlife_model"
ART_DIR = DATA_DIR / "art"
FOOTPRINT_PATH = DATA_DIR / "footprint.json"
_FOOTPRINT = None


def footprint():
    global _FOOTPRINT
    if _FOOTPRINT is None:
        _FOOTPRINT = json.loads(FOOTPRINT_PATH.read_text(encoding="utf-8"))
    return _FOOTPRINT


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


# ------------------------------------------------------------------------------------------------ mesh builder

class Mesh:
    def __init__(self, name):
        self.name = name
        self.P, self.UV, self.C, self.N = [], [], [], []
        self.groups = {}

    def v(self, p, uv, n=(0.0, 1.0, 0.0)):
        self.P.append(tuple(float(x) for x in p))
        self.UV.append((float(uv[0]), float(uv[1])))
        self.N.append(tuple(float(x) for x in n))
        return len(self.P) - 1

    def strip(self, material, indices):
        if len(indices) >= 3:
            self.groups.setdefault(material, []).append(list(indices))

    def grid(self, material, pts, uvs, facing=None):
        """pts[r][c]; one strip per row pair; columns reversed when the grid faces away from ``facing``."""
        R, Cc = len(pts) - 1, len(pts[0]) - 1
        if R < 1 or Cc < 1:
            return
        P = np.asarray(pts, dtype=float)
        # per-vertex normals from the grid
        du = np.gradient(P, axis=1)
        dv = np.gradient(P, axis=0)
        nrm = np.cross(dv, du)
        ln = math.np_norm(nrm, axis=2, keepdims=True)
        nrm = np.where(ln > 1e-9, nrm / np.maximum(ln, 1e-9), np.array([0, 1.0, 0]))
        flip = False
        if facing is not None:
            votes = 0.0
            for r in range(R):
                for c in range(Cc):
                    a, b, d = P[r, c], P[r + 1, c], P[r, c + 1]
                    n = np.cross(b - a, d - a)
                    if math.np_norm(n) > 1e-6:
                        votes += np.sign(math.np_dot(n, facing((a + b + d) / 3)))
            flip = votes < 0
        sign = -1.0 if flip else 1.0
        idx = [[self.v(P[r, c], uvs[r][c], sign * nrm[r, c]) for c in range(Cc + 1)] for r in range(R + 1)]
        for r in range(R):
            cols = range(Cc, -1, -1) if flip else range(Cc + 1)
            row = []
            for c in cols:
                row += [idx[r][c], idx[r + 1][c]]
            self.strip(material, row)

    def quad(self, material, a, b, c, d, uva, uvb, uvc, uvd, facing=None):
        self.grid(material, [[a, d], [b, c]], [[uva, uvd], [uvb, uvc]], facing)

    def box(self, material, centre, axes, half, uvscale=0.2, bottom=False):
        """Oriented box: centre, three unit axes (u, up, w), half sizes; five or six faces facing out."""
        c = np.asarray(centre, float)
        U, V, Wd = (np.asarray(a, float) for a in axes)
        hu, hv, hw = half
        corners = {}
        for su in (-1, 1):
            for sv in (-1, 1):
                for sw in (-1, 1):
                    corners[(su, sv, sw)] = c + su * hu * U + sv * hv * V + sw * hw * Wd
        faces = [((1, -1, -1), (1, -1, 1), (1, 1, 1), (1, 1, -1)), ((-1, -1, 1), (-1, -1, -1), (-1, 1, -1), (-1, 1, 1)),
                 ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), ((1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)),
                 ((-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1))]
        if bottom:
            faces.append(((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)))
        for f in faces:
            a, b, cc, d = (corners[k] for k in f)
            w, h = math.np_norm(b - a), math.np_norm(d - a)
            self.quad(material, a, b, cc, d, (0, h * uvscale), (w * uvscale, h * uvscale), (w * uvscale, 0), (0, 0),
                      facing=lambda p, c=c: p - c)

    def count(self):
        return len(self.P)


# ------------------------------------------------------------------------------------------------ plan loop

class LoopPoint:
    __slots__ = ("x", "z", "nx", "nz", "s", "side", "end", "corner")

    def __init__(self, x, z, nx, nz, s, side, end):
        self.x, self.z, self.nx, self.nz, self.s, self.side, self.end = x, z, nx, nz, s, side, end
        self.corner = 1.0 - max(side, end)


def plan_loop(W, L, R, step=6.0, corner_steps=10):
    """Rounded rectangle (half-width W across x, half-length L along z, corner radius R), counter-clockwise from
    above (+y), starting at the +x sideline centre. ``side``/``end`` weights: 1 on the straights, blended in the
    corners by the normal's direction."""
    segs = []
    sx, ez = L - R, W - R

    def line(p0, p1, n):
        k = max(1, int(round(math.dist(p0, p1) / step)))
        for i in range(k):
            t = i / k
            segs.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, n[0], n[1]))

    def arc(cx, cz, a0, a1):
        for i in range(corner_steps):
            a = a0 + (a1 - a0) * i / corner_steps
            segs.append((cx + R * math.cos(a), cz + R * math.sin(a), math.cos(a), math.sin(a)))

    line((W, 0.0), (W, sx), (1, 0))
    arc(W - R, sx, 0.0, math.pi / 2)
    line((ez, L), (-ez, L), (0, 1))
    arc(-(W - R), sx, math.pi / 2, math.pi)
    line((-W, sx), (-W, -sx), (-1, 0))
    arc(-(W - R), -sx, math.pi, 1.5 * math.pi)
    line((-ez, -L), (ez, -L), (0, -1))
    arc(W - R, -sx, 1.5 * math.pi, 2 * math.pi)
    line((W, -sx), (W, 0.0), (1, 0))
    pts, s, prev = [], 0.0, None

    def w(v):
        v = abs(v)
        return 1.0 if v > 0.999 else math.pow(float(np.clip((v - 0.55) / 0.4, 0, 1)), 2)
    for x, z, nx, nz in segs + [segs[0]]:
        if prev is not None:
            s += math.dist(prev, (x, z))
        prev = (x, z)
        pts.append(LoopPoint(x, z, nx, nz, s, w(nx), w(nz)))
    return pts


def toward_field(p):
    v = np.array([-p[0], 0.0, -p[2]])
    n = math.np_norm(v)
    return v / n if n else v


def up_toward_field(p):
    return toward_field(p) * 0.6 + np.array([0, 1.0, 0])


def up(p):
    return np.array([0, 1.0, 0])


def down(p):
    return np.array([0, -1.0, 0])


# ------------------------------------------------------------------------------------------------ crowd proportion

#: b77 cr1 (2026-10-12): the crowd people keep the retail proportion. The runtime crowd atlas is square; U runs a
#: person's height (one person strip is a quarter of U, heads at its low-U edge) and V runs along the row. Measured
#: over every retail venue's crowd triangles (tools/b77/cr1_crowd_measure.py; 137,510 triangles, 41 distinct retail
#: stadium scenes): one atlas texel is drawn 1.081 times as wide along the row as it is tall (median), and a whole
#: person strip stands 1.872 to 3.404 m tall in the world (median 2.203 m). A billboard keeps that aspect at every
#: column: its people are the retail median size, larger only when the billboard is taller than such a person (up to
#: the retail maximum), and a billboard shorter than one shows the top of a person (heads kept, the strip cropped from
#: below), never a squeezed one. V follows each column's person size, accumulated along the band, so a band built in
#: sector slices still runs unbroken across the joins.
CROWD_ASPECT = 1.081
CROWD_PERSON_M = (2.203, 3.404)
CROWD_STRIP = 0.25
CROWD_MARGIN = 0.0075


def crowd_person_m(length, person=CROWD_PERSON_M):
    """World height (m) of one whole person strip on a billboard column ``length`` metres tall."""
    shown = (CROWD_STRIP - 2 * CROWD_MARGIN) / CROWD_STRIP
    return min(max(length / shown, person[0]), person[1])


def crowd_u(quarter, bottom, top, person=CROWD_PERSON_M):
    """(u at the billboard bottom, u at its top) of one column: heads at the top, the strip cropped from below on a
    billboard shorter than a person, and the whole strip on one as tall or taller (stretched only past the retail
    maximum)."""
    length = math.dist(tuple(bottom), tuple(top))
    span = min(CROWD_STRIP * length / crowd_person_m(length, person), CROWD_STRIP - 2 * CROWD_MARGIN)
    return quarter + CROWD_MARGIN + span, quarter + CROWD_MARGIN


def _strip_triangles(strip):
    """The triangles (i, j, k) of one triangle strip, degenerate ones left out."""
    out = []
    for k in range(len(strip) - 2):
        a, b, c = strip[k], strip[k + 1], strip[k + 2]
        if a != b and b != c and a != c:
            out.append((a, b, c) if k % 2 == 0 else (b, a, c))
    return out


def _cross(a, b):
    """Elementwise cross product of (..., 3) arrays (plain IEEE products, the same on every platform)."""
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1], a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2],
                     a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], -1)


def _dot(a, b):
    return a[..., 0] * b[..., 0] + a[..., 1] * b[..., 1] + a[..., 2] * b[..., 2]


def _interval(T, d, L, eps):
    """Per pair, the [lo, hi] a triangle covers on the line L where it crosses the other plane (d: its vertices' signed
    distances to that plane); NaN where it does not reach the plane."""
    p = _dot(T, L[:, None, :])
    lo = np.full(len(T), np.inf)
    hi = np.full(len(T), -np.inf)
    for i in range(3):
        on = np.abs(d[:, i]) <= eps
        lo = np.where(on, np.minimum(lo, p[:, i]), lo)
        hi = np.where(on, np.maximum(hi, p[:, i]), hi)
        j = (i + 1) % 3
        cross = ((d[:, i] > eps) & (d[:, j] < -eps)) | ((d[:, i] < -eps) & (d[:, j] > eps))
        den = np.where(cross, d[:, i] - d[:, j], 1.0)
        t = p[:, i] + (p[:, j] - p[:, i]) * (d[:, i] / den)
        lo = np.where(cross, np.minimum(lo, t), lo)
        hi = np.where(cross, np.maximum(hi, t), hi)
    return lo, hi


def triangle_cuts(A, B, eps=1e-6):
    """Per pair of triangles (A[k], B[k]) (arrays (n, 3, 3) in metres) the length of the segment where they cross (0 where
    they do not, and for parallel or coplanar pairs)."""
    nA = _cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
    nB = _cross(B[:, 1] - B[:, 0], B[:, 2] - B[:, 0])
    nA = nA / np.maximum(np.sqrt(_dot(nA, nA)), 1e-12)[:, None]
    nB = nB / np.maximum(np.sqrt(_dot(nB, nB)), 1e-12)[:, None]
    dA = _dot(A - B[:, None, 0], nB[:, None, :])
    dB = _dot(B - A[:, None, 0], nA[:, None, :])
    L = _cross(nA, nB)
    ln = np.sqrt(_dot(L, L))
    ok = (ln > 1e-6) & ~((dA > eps).all(1) | (dA < -eps).all(1)) & ~((dB > eps).all(1) | (dB < -eps).all(1))
    L = L / np.maximum(ln, 1e-12)[:, None]
    a0, a1 = _interval(A, dA, L, eps)
    b0, b1 = _interval(B, dB, L, eps)
    seg = np.minimum(a1, b1) - np.maximum(a0, b0)
    return np.where(ok & np.isfinite(seg), np.maximum(seg, 0.0), 0.0)


#: b778 sd2: the crowd-reaction cutaway. The executable (0x817b0, its anchor routine 0x803c0) stands one of the close-up
#: crowd cutscenes (outers 2532 to 2615 and on: ``crowda`` .. ``crowdn``, the superfans) on the stadium scene's marker
#: linked ``nosebleed``: the marker's position (+0x10) and its yaw (+0x24, a 32-bit angle, 65536 to the turn) place the
#: cutscene's own frame, whose fans stand on y = 0 (some on risers up to 3 m) from 11 m behind to 4.4 m in front of it
#: and 11 m either side, with its cameras in front (+z, toward the field). Retail stands it in free air in front of an
#: upper deck; the models had put it on an upper-deck row, so the fans stood inside the seats (a game of 2026-10-21
#: at Lucas Oil Stadium), and four kept the retail yaw of another side. The models now give a point where every fan
#: of the 180 retail crowd cutscenes stands clear (the sd2 report and test_b778_crowd_cutaway) and this yaw, which
#: turns the cutscene to face the field from the +x stands (retail's 0xFFFFC001 on that side).
CUTAWAY_YAW = -16383


def place_cutaway(record, anchor, yaw=CUTAWAY_YAW):
    """Write the ``nosebleed`` marker record's position (``anchor`` in metres) and yaw."""
    struct.pack_into("<3f", record, 0x10, *(float(v) * 100 for v in anchor))
    struct.pack_into("<i", record, 0x24, int(yaw))


#: b778 sd2: a crowd billboard segment crossing other geometry for longer than this is taken out
CROWD_CUT_MIN = 0.05


def clear_crowd(meshes, crowd="crowd", spare=lambda name: False, min_cut=CROWD_CUT_MIN):
    """b778 sd2: take out every crowd billboard strip (one band between two aisles: one section's row of fans) that
    cuts through the stadium's other geometry (a board, a ledge, a facade, the seats), and the vertices only it used.

    ``meshes`` is a model's {name: Mesh}; ``spare(material)`` names materials a billboard may cross. Billboards never
    clip each other out. Returns [(mesh name, strip's first point)] of the strips taken out."""
    tris = []
    for mesh in meshes.values():
        if not mesh.P:
            continue
        P = np.asarray(mesh.P, float)
        for mat, strips in mesh.groups.items():
            if mat == crowd or spare(mat):
                continue
            for st in strips:
                t = _strip_triangles(st)
                if t:
                    tris.append(P[np.array(t)])
    if not tris:
        return []
    S = np.concatenate(tris)
    s_lo, s_hi = S.min(1), S.max(1)
    gone = []
    for name in sorted(meshes):
        mesh = meshes[name]
        strips = mesh.groups.get(crowd)
        if not strips:
            continue
        P = np.asarray(mesh.P, float)
        keep = []
        for st in strips:
            t = _strip_triangles(st)
            if not t:
                keep.append(st)
                continue
            A = P[np.array(t)]
            lo, hi = A.min((0, 1)) - 0.01, A.max((0, 1)) + 0.01
            near = np.nonzero((s_hi >= lo).all(1) & (s_lo <= hi).all(1))[0]
            hit = False
            if len(near):
                a_lo, a_hi = A.min(1), A.max(1)
                ia, ib = np.nonzero((a_hi[:, None, :] >= s_lo[near][None, :, :]).all(2)
                                    & (a_lo[:, None, :] <= s_hi[near][None, :, :]).all(2))
                if len(ia):
                    hit = bool((triangle_cuts(A[ia], S[near][ib]) > min_cut).any())
            if hit:
                gone.append((name, tuple(round(float(v), 2) for v in P[st[0]])))
            else:
                keep.append(st)
        if len(keep) != len(strips):
            mesh.groups[crowd] = keep
            compact_mesh(mesh)
    return gone


def compact_mesh(mesh):
    """Drop the vertices no strip of ``mesh`` uses (order of the rest kept)."""
    used = sorted({i for strips in mesh.groups.values() for st in strips for i in st})
    remap = {old: new for new, old in enumerate(used)}
    mesh.P = [mesh.P[i] for i in used]
    mesh.UV = [mesh.UV[i] for i in used]
    mesh.N = [mesh.N[i] for i in used]
    if getattr(mesh, "C", None):
        mesh.C = [mesh.C[i] for i in used]
    mesh.groups = {mat: [[remap[i] for i in st] for st in strips] for mat, strips in mesh.groups.items()}


def crowd_band_v(bot, top, v0, aspect=CROWD_ASPECT, person=CROWD_PERSON_M):
    """V at each column of one band: ``v0`` at the first, then each step along the bottom line at the mean of its two
    columns' row densities (metres per V unit = ``aspect`` x the column's person strip height / ``CROWD_STRIP``)."""
    dens = [aspect * crowd_person_m(math.dist(tuple(b), tuple(t)), person) / CROWD_STRIP for b, t in zip(bot, top)]
    vs = [float(v0)]
    for i in range(1, len(dens)):
        step = math.dist(tuple(bot[i - 1]), tuple(bot[i]))
        vs.append(vs[-1] + step * 2.0 / (dens[i - 1] + dens[i]))
    return vs


# ------------------------------------------------------------------------------------------------ parameters

PARAMS = dict(
    loop=dict(W=39.0, L=66.5, R=21.0, step=6.5, corner_steps=10),
    wall=dict(height=1.8),
    lower=dict(rows_side=33, rows_end=36, tread=0.86, rise0=0.24, rise1=0.42, d0=1.3, y0=1.45),
    ribbon=dict(height=1.05),
    suite3=dict(height=3.4, recess=1.0),
    club_fascia=dict(height=1.5),
    mid=dict(rows_side=15, rows_end=9, tread=0.90, rise=0.55, setback=0.9),
    suites56=dict(each=3.5, gap=0.5, recess=1.6),
    upper=dict(front_depth=40.5, front_y=36.4, rows=26, tread=0.80, rise=0.64, fascia=1.6),
    rim=dict(back_wall=2.3, walk=4.0),
    crowd=dict(rows_per_band=2, lift=0.20, extra=1.0, v_per_m=1 / 9.14, lean=0.35),
    field_club=dict(height=1.9, setback=1.6, half_length=38.0, ramp=6.0, rows_lost=2),
    portals=dict(every_m=26.0, lower_row=8, upper_row=9, width=2.4, height=2.2),
    letters=dict(ring_width=44.0, ring_height=5.0, facade_width=52.0, facade_height=6.2),
    logos=dict(end_width=22.0, end_height=5.5, end_y=30.5, facade_width=34.0, facade_height=8.5),
    seats=dict(u_per_m=1 / 13.0, rows_per_v=21.0),
    boards=dict(width=35.0, height=9.1, centre_x=31.0, bottom_y=24.5, header=2.0),
    ring=dict(frames=47, depth=8.5, rise=3.0, post=5.5, gap=1.2),
    facade=dict(base=6.5, louvre_top=50.5, band_top=56.0, roof_y=56.0),
)


def blend(w, a, b):
    return a * w + b * (1 - w)


# ------------------------------------------------------------------------------------------------ the model

class MetLife:
    def _clear_crowd(self):
        """b778 sd2: the last build step of every model: no crowd billboard strip cuts through other geometry
        (:func:`clear_crowd`); what it took out is kept in ``crowd_cleared``."""
        self.crowd_cleared = clear_crowd(self.meshes)
        return self.crowd_cleared

    def __init__(self, params=None, venue="s18"):
        p = json.loads(json.dumps(PARAMS))
        for k, v in (params or {}).items():
            p[k].update(v)
        self.p, self.venue = p, venue
        q = p["loop"]
        self.loop = plan_loop(q["W"], q["L"], q["R"], q["step"], q["corner_steps"])
        self.meshes = {}
        self.markers = {}
        # the home team's Ring of Honor (data/nfl2k5_metlife_model/ring_of_honor.json, the atlas order)
        roh = json.loads((DATA_DIR / "ring_of_honor.json").read_text(encoding="utf-8"))
        self.roh_count = len(roh["giants" if venue == "s18" else "jets"])

    def at(self, lp, d, y):
        return (lp.x + lp.nx * d, y, lp.z + lp.nz * d)

    # -- sections --------------------------------------------------------------------------------------
    def section(self, lp):
        """Profile of one loop point: dict of named elements (depth d from the wall line, height y)."""
        p = self.p
        q = p["lower"]
        out = {}
        rows = int(round(blend(lp.side, q["rows_side"], q["rows_end"])))
        d, y = q["d0"], q["y0"]
        fc = p["field_club"]
        club = lp.side * float(np.clip((fc["half_length"] - abs(lp.z)) / fc["ramp"], 0.0, 1.0))
        if club > 0.0:
            out["field_club"] = (0.35, p["wall"]["height"], p["wall"]["height"] + fc["height"] * club)
            d += fc["setback"] * club
            y += fc["height"] * club
            rows = max(1, rows - int(round(fc["rows_lost"] * club)))
        lower = [(d, y)]
        for i in range(rows):
            t = i / max(1, rows - 1)
            d += q["tread"]
            y += q["rise0"] + (q["rise1"] - q["rise0"]) * t
            lower.append((d, y))
        out["lower"] = lower
        d_top, y = lower[-1]
        dwall = d_top + 0.5
        out["ribbon"] = (dwall, y, y + p["ribbon"]["height"])
        y += p["ribbon"]["height"]
        s3 = p["suite3"]["height"] * lp.side
        out["suite3"] = (dwall + p["suite3"]["recess"], y, y + s3)
        y += s3
        out["club_fascia"] = (dwall, y, y + p["club_fascia"]["height"])
        y += p["club_fascia"]["height"]
        q2 = p["mid"]
        mrows = int(round(blend(lp.side, q2["rows_side"], q2["rows_end"])))
        d = dwall + q2["setback"]
        mid = [(d, y)]
        for i in range(mrows):
            d += q2["tread"]
            y += q2["rise"]
            mid.append((d, y))
        out["mid"] = mid
        q3 = p["upper"]
        fy = q3["front_y"]
        dmb = mid[-1][0] + 0.6
        out["mid_back"] = (dmb, mid[-1][1], fy)
        if lp.side > 0.02:
            s = p["suites56"]
            h = s["each"] * lp.side
            y5 = mid[-1][1] + 0.3
            out["suite5"] = (dmb + s["recess"], y5, y5 + h)
            out["suite6"] = (dmb + s["recess"] + 0.5, y5 + h + s["gap"] * lp.side, y5 + 2 * h + s["gap"] * lp.side)
        # closures, so nothing recessed can be seen through: suite level 3's floor and ceiling, the floor from the
        # 200 level's last row to the suites, and the wall from the top of suite level 6 to the soffit
        s3d, s3y0, s3y1 = out["suite3"]
        if s3y1 - s3y0 > 0.05:
            out["suite3_floor"] = (dwall, s3d, s3y0)
            out["suite3_ceiling"] = (dwall, s3d, s3y1)
        if "suite5" in out:
            out["suites_floor"] = (mid[-1][0], out["suite5"][0], mid[-1][1])
            out["suites_top"] = (out["suite6"][0], out["suite6"][2], fy)
        dfront = q3["front_depth"]
        out["upper_fascia"] = (dfront, fy, fy + q3["fascia"])
        d, y = dfront + 0.3, fy + q3["fascia"]
        upper = [(d, y)]
        for i in range(q3["rows"]):
            d += q3["tread"]
            y += q3["rise"]
            upper.append((d, y))
        out["upper"] = upper
        out["soffit"] = (dfront, dmb + 2.2, fy)
        rim = p["rim"]
        out["rim"] = (d + 0.3, y, y + rim["back_wall"], d + 0.3 + rim["walk"])
        return out

    # -- build -----------------------------------------------------------------------------------------
    SECTORS = 12

    def build(self):
        loop = self.loop
        secs = [self.section(lp) for lp in loop]
        self.secs = secs
        n = len(loop) - 1                      # the last point repeats the first
        cuts = [round(k * n / self.SECTORS) for k in range(self.SECTORS + 1)]
        for k in range(self.SECTORS):
            a, b = cuts[k], cuts[k + 1]
            self.prefix = f"ml_bowl{k:02d}"
            self._bowl(loop[a:b + 1], secs[a:b + 1])
        self._signage(loop, secs, cuts)
        self._wall(loop, cuts)
        self.prefix = "ml"
        self._boards(loop, secs)
        self._ring(loop, secs)
        self._facade(loop, secs)
        self._signs(loop, secs)
        self._gates()
        self._split_by_angle("ml_ring", 8)
        self._environment()
        self._clear_crowd()               # b778 sd2: no crowd billboard through other geometry
        return self

    def _environment(self):
        """Round the stadium, which stood on nothing before: the shared environment kit (st3, 2026-09-28): a concrete
        plaza 30 m wide round the OpenStreetMap outline, then the Meadowlands' lots with their cars, the roads and the
        Turnpike, the marsh, water and trees from OpenStreetMap, the far ground to the haze and the horizon band with
        Manhattan's towers at their true elevation angles. The gate pavilions stay this model's own (kept out)."""
        fp = footprint()
        outline = [(float(ac), float(al)) for al, ac in fp["outline"]]
        gates = [[(float(ac), float(al)) for al, ac in g] for g in fp.get("gates", {}).values()]
        self.env_counts = env.dress(self, self.venue, grade=0.0, keep_out=[outline] + gates, inner=outline,
                                    plaza=30.0, eyes=env.shot_eyes(metlife_shots()))

    def mesh(self, name):
        if name.startswith("ml_bowl_") or name == "ml_rim":
            name = getattr(self, "prefix", "ml_bowl")
        return self.meshes.setdefault(name, Mesh(name))

    def _split_by_angle(self, name, parts):
        m = self.meshes.pop(name, None)
        if m is None:
            return
        P = np.array(m.P)
        out = {}
        for mat, strips in m.groups.items():
            for st in strips:
                c = P[st].mean(0)
                a = (math.atan2(c[2], c[0]) + 2 * math.pi) % (2 * math.pi)
                k = int(a / (2 * math.pi) * parts) % parts
                mm = out.setdefault(k, Mesh(f"{name}{k:02d}"))
                remap = {}
                new = []
                for i in st:
                    if i not in remap:
                        remap[i] = mm.v(m.P[i], m.UV[i], m.N[i])
                    new.append(remap[i])
                mm.strip(mat, new)
        for k, mm in sorted(out.items()):
            self.meshes[mm.name] = mm

    def _rows_surface(self, m, material, loop, profiles, rows_per_band, vstart=0.0):
        """The seating surface; where the row count changes along the loop (sideline to end) each point keeps its
        own rows and a shorter profile repeats its last row (zero-area quads), so the surface has no hole."""
        R = max(len(pr) for pr in profiles) - 1
        ks = list(range(0, R + 1, rows_per_band))
        if ks[-1] != R:
            ks.append(R)
        su = self.p["seats"]["u_per_m"]
        pts = [[self.at(lp, *pr[min(k, len(pr) - 1)]) for lp, pr in zip(loop, profiles)] for k in ks]
        uvs = [[(lp.s * su, vstart + min(k, len(pr) - 1) / self.p["seats"]["rows_per_v"])
                for lp, pr in zip(loop, profiles)] for k in ks]
        m.grid(material, pts, uvs, facing=up_toward_field)

    def _crowd(self, m, loop, profiles):
        q = self.p["crowd"]
        R = max(len(pr) for pr in profiles) - 1
        for b, k in enumerate(range(0, R, q["rows_per_band"])):
            quarter = [0.0, 0.5, 0.25, 0.75][b % 4]
            bot, top = [], []
            for lp, pr in zip(loop, profiles):
                last = len(pr) - 1
                d0, y0 = pr[min(k, last)]
                d1, y1 = pr[min(k + q["rows_per_band"], last)]
                # a profile without this band collapses the billboard to zero height at its last row
                h = 0.0 if k >= last else (y1 - y0) + q["extra"]
                bot.append(self.at(lp, d0 + 0.15, y0 + q["lift"]))
                top.append(self.at(lp, d0 + 0.15 + q["lean"] * (d1 - d0), y0 + q["lift"] + h))
            # b77 cr1: V ran with the field wall's arc (lp.s), so the upper rows, three times longer, drew every fan up
            # to 3.6 times too wide, and U squeezed a whole person into any billboard height. Each column now keeps the
            # retail proportion (crowd_u, crowd_band_v), the phase carried across the sector joins.
            phases = self.__dict__.setdefault("_band_phase", {})
            vs = crowd_band_v(bot, top, phases.get(tuple(np.round(bot[0], 4)), loop[0].s * q["v_per_m"]))
            phases[tuple(np.round(bot[-1], 4))] = vs[-1]
            us = [crowd_u(quarter, pb, pt) for pb, pt in zip(bot, top)]
            m.grid("crowd", [bot, top], [[(u[0], v) for u, v in zip(us, vs)], [(u[1], v) for u, v in zip(us, vs)]],
                   facing=toward_field)

    # -- signage decals (b76-u5b): every sign and Ring of Honor plate is its own strip of geometry at the cell's
    #    own aspect on the dark fascia, following the fascia's curve; no texture is stretched along a band.
    #: the signage atlas (tools art: 256x512; Ring of Honor cells 128x12 from row 0, sign cells 128x16 from row
    #: 304, two columns): sign names in atlas order
    SIGNS = ["metlife_white", "metlife_dark", "team_wordmark", "team_logo", "slogan", "metlife_stadium", "verizon",
             "bud_light", "pepsi", "hcltech", "team_city", "team_extra"]
    #: the 360 ribbon runs the home team's content end to end (the 2025 Giants photos: royal blue, white type; the
    #: 2026 Jets White Out photos: "JETS", "NEW YORK JETS" in white on black), the club fascia above it MetLife's
    #: ("MetLife" and "METLIFE STADIUM" in white on black, the same 2026 photo)
    RIBBON_SIGNS = {"s18": ["team_wordmark", "team_logo", "slogan", "team_wordmark", "team_city", "team_extra"],
                    "s19": ["team_wordmark", "team_city", "team_logo"]}
    CLUB_SIGNS = ["metlife_dark", "metlife_stadium"]
    ROH_PLATE = (0.9, 128.0 / 12.0)             # plate height (m) and aspect (the atlas cell)

    @classmethod
    def sign_cell(cls, name):
        j = cls.SIGNS.index(name)
        u0, v0 = (j % 2) * 0.5, (304 + (j // 2) * 16) / 512.0
        return u0, v0, u0 + 0.5, v0 + 16 / 512.0

    @staticmethod
    def roh_cell(i):
        u0, v0 = (i % 2) * 0.5, (i // 2) * 12 / 512.0
        return u0, v0, u0 + 0.5, v0 + 12 / 512.0

    #: the fascia bands that carry signs: (band key, sign list, sign height m); the 8:1 cells run end to end, a few
    #: centimetres apart, inside the dark band (1.05 m ribbon, 1.5 m club fascia)
    SIGN_BANDS = (("ribbon", "RIBBON_SIGNS", 0.95), ("club_fascia", "CLUB_SIGNS", 1.35))

    def _band_runs(self, loop, secs, key, min_h=0.05):
        """Runs of consecutive loop indices where the band exists (a run through the loop's seam is joined)."""
        runs, run = [], []
        for i, sec in enumerate(secs):
            item = sec.get(key)
            if item is None or item[2] - item[1] < min_h:
                if len(run) >= 2:
                    runs.append(run)
                run = []
                continue
            run.append(i)
        if len(run) >= 2:
            runs.append(run)
        n = len(loop) - 1                       # the last point repeats the first
        if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == n:
            runs = [runs[-1] + runs[0][1:]] + runs[1:-1]
        return runs

    def _band_path(self, loop, secs, key, run):
        """The band's bottom and top points along one run and their arc length (metres, along the band's middle)."""
        bot = np.array([self.at(loop[i], secs[i][key][0], secs[i][key][1]) for i in run])
        top = np.array([self.at(loop[i], secs[i][key][0], secs[i][key][2]) for i in run])
        mid = (bot + top) / 2
        s = np.concatenate([[0.0], np.cumsum(math.np_norm(np.diff(mid, axis=0), axis=1))])
        return bot, top, s

    def _sector_mesh(self, index, cuts):
        """The bowl sector mesh that holds loop point ``index``."""
        k = max(j for j in range(self.SECTORS) if cuts[j] <= min(index, cuts[-1] - 1))
        return self.meshes.setdefault(f"ml_bowl{k:02d}", Mesh(f"ml_bowl{k:02d}"))

    def _decals(self, loop, secs, cuts, key, run, placements, height):
        """Signs on one run of a fascia band: placements are (start m, width m, atlas cell). Each sign is a strip
        through the band's own vertices, so it lies on the band's facets, 3 cm in front, centred on the band, and
        goes into the sector mesh that holds its centre."""
        bot, top, s = self._band_path(loop, secs, key, run)
        total = s[-1]
        for s0, width, (u0, v0, u1, v1) in placements:
            s1 = s0 + width
            if s0 < 0 or s1 > total:
                continue
            knots = [s0] + [x for x in s if s0 + 0.05 < x < s1 - 0.05] + [s1]
            rows_b, rows_t, uv_b, uv_t = [], [], [], []
            for x in knots:
                k = min(int(np.searchsorted(s, x, side="right") - 1), len(s) - 2)
                f = (x - s[k]) / max(s[k + 1] - s[k], 1e-9)
                pb = bot[k] * (1 - f) + bot[k + 1] * f
                pt = top[k] * (1 - f) + top[k + 1] * f
                mid, half = (pb + pt) / 2, (pt - pb) / math.np_norm(pt - pb) * height / 2
                off = toward_field(mid) * 0.03
                rows_b.append(mid - half + off)
                rows_t.append(mid + half + off)
                u = u0 + (u1 - u0) * (x - s0) / width
                uv_b.append((u, v1)); uv_t.append((u, v0))
            centre = run[min(int(np.searchsorted(s, s0 + width / 2, side="right") - 1), len(run) - 1)]
            self._sector_mesh(centre, cuts).grid("ml_signs", [rows_b, rows_t], [uv_b, uv_t], facing=toward_field)

    def sign_placements(self, loop, secs):
        """[(band key, run, start m, width m, height m, atlas cell)]: the team's content on the ribbon and MetLife's
        on the club fascia (8:1 cells end to end around the whole band, in the list's order), and the home team's
        Ring of Honor on the 300-level fascia: every member on a white plate at the atlas cell's 10.67:1 aspect, a
        third of a plate apart, in the list's order read left to right from the field, the run centred on the far
        (-x) sideline (the Giants' fifty go all the way round)."""
        out = []
        for key, names, height in self.SIGN_BANDS:
            names = getattr(self, names)
            names = names[self.venue] if isinstance(names, dict) else names
            for run in self._band_runs(loop, secs, key):
                total = self._band_path(loop, secs, key, run)[2][-1]
                width = height * 8.0
                count = max(1, int(total // width))
                step = total / count
                out += [(key, run, step / 2 - width / 2 + i * step, width, height,
                         self.sign_cell(names[i % len(names)])) for i in range(count)]
        h, aspect = self.ROH_PLATE
        count = self.roh_count
        runs = self._band_runs(loop, secs, "upper_fascia")
        if count > 0 and runs:
            run = max(runs, key=len)
            total = self._band_path(loop, secs, "upper_fascia", run)[2][-1]
            width = h * aspect
            step = min(total / count, width * 1.3)      # the plates stand about a third of a plate apart (2026 photo)
            first = total / 2 - count * step / 2        # a short list is centred on the far (-x) sideline
            out += [("upper_fascia", run, first + i * step + (step - width) / 2, width, h, self.roh_cell(i))
                    for i in range(count)]
        return out

    def _signage(self, loop, secs, cuts):
        groups = {}
        for key, run, s0, width, height, cell in self.sign_placements(loop, secs):
            groups.setdefault((key, tuple(run), height), []).append((s0, width, cell))
        for (key, run, height), placements in groups.items():
            self._decals(loop, secs, cuts, key, list(run), placements, height)

    # -- the field wall (b76-u5b): panels of the venue's wall atlas (data/nfl2k5_metlife_model/wall.json), every
    #    panel at its cell's own aspect, laid left to right (as seen from the field) region by region
    def wall_spec(self):
        spec = json.loads((DATA_DIR / "wall.json").read_text(encoding="utf-8"))
        return spec, spec["venues"][self.venue]

    def wall_regions(self):
        """[(kind, start s, length, sideline index)] of the wall loop: the sidelines, the ends and the four corner
        arcs (the loop's own chords), starting with the +x sideline centred on s = 0."""
        q = self.p["loop"]
        side, end = 2 * (q["L"] - q["R"]), 2 * (q["W"] - q["R"])
        arc = q["corner_steps"] * 2 * q["R"] * math.sin(math.pi / (4 * q["corner_steps"]))
        out, s = [("sideline", -side / 2, side, 0)], side / 2
        for kind, length, k in (("corner", arc, None), ("end", end, None), ("corner", arc, None), ("sideline", side, 1),
                                ("corner", arc, None), ("end", end, None), ("corner", arc, None)):
            out.append((kind, s, length, k))
            s += length
        return out

    def wall_panels(self):
        """[(s0, width, cell)] around the wall; 'fill' shares out what the fixed panels leave, in base cells."""
        spec, v = self.wall_spec()
        H, cells = spec["height_m"], v["cells"]

        def width(name):
            if name.startswith("num_"):
                return v["number_panel_m"]
            x0, y0, x1, y1 = cells[name]
            return H * (x1 - x0) / (y1 - y0)
        out = []
        for kind, start, length, k in self.wall_regions():
            items = v["layout"][kind]
            numbers = list(v["numbers"][k]) if k is not None else []
            names = []
            for it in items:
                if it == "num":
                    names.append(f"num_{numbers.pop(0)}")
                else:
                    names.append(it)
            fixed = sum(width(n) for n in names if n != "fill")
            fills = sum(1 for n in names if n == "fill")
            f = (length - fixed) / fills if fills else 0.0
            if f < -1e-6 or (not fills and abs(length - fixed) > 1e-6):
                raise ValueError(f"wall layout {self.venue}/{kind} does not fit its {length:.2f} m")
            s = start
            for n in names:
                if n == "fill":
                    base = width("base")
                    parts = max(1, math.ceil(f / base - 1e-9))
                    for _ in range(parts):
                        out.append((s, f / parts, "base"))
                        s += f / parts
                else:
                    out.append((s, width(n), n))
                    s += width(n)
        return out

    def _wall(self, loop, cuts):
        spec, v = self.wall_spec()
        H = spec["height_m"]
        aw, ah = spec["atlas"]
        total = loop[-1].s
        S = np.array([lp.s for lp in loop])
        P = np.array([(lp.x, lp.z) for lp in loop])

        def at(x):
            x %= total
            k = min(int(np.searchsorted(S, x, side="right") - 1), len(S) - 2)
            f = (x - S[k]) / max(S[k + 1] - S[k], 1e-9)
            return P[k] * (1 - f) + P[k + 1] * f, k
        decals = v.get("number_decals")
        for s0, w, name in self.wall_panels():
            number = name if name.startswith("num_") else None
            x0, y0, x1, y1 = v["cells"]["base" if number else name]
            u0, u1, vt, vb = x0 / aw, x0 / aw + (x1 - x0) / aw * min(1.0, w / (H * (x1 - x0) / (y1 - y0))), y0 / ah, y1 / ah
            s1 = s0 + w
            if number:                      # the retired number's box over the middle of a base panel, 3 cm out
                (cx, cz), _k = at(s0 + w / 2)
                (ax, az), _k = at(s0 + w / 2 - 0.5)
                (bx, bz), _k = at(s0 + w / 2 + 0.5)
                t = np.array([bx - ax, 0.0, bz - az]); t /= math.np_norm(t)
                c = np.array([cx, 0.0, cz]) + toward_field(np.array([cx, 0.0, cz])) * 0.03
                bw, bh = decals["size_m"]
                bx0, by0, bx1, by1 = decals["cells"][number]
                sw_, sh_ = 256.0, 512.0     # the signage atlas
                lo, hi = np.array([0.0, 0.91 - bh / 2, 0.0]), np.array([0.0, 0.91 + bh / 2, 0.0])
                (_c, kk) = at(s0 + w / 2)
                self._sector_mesh(kk, cuts).quad(
                    "ml_wall_signs", c - t * bw / 2 + lo, c + t * bw / 2 + lo, c + t * bw / 2 + hi, c - t * bw / 2 + hi,
                    (bx0 / sw_, by1 / sh_), (bx1 / sw_, by1 / sh_), (bx1 / sw_, by0 / sh_), (bx0 / sw_, by0 / sh_),
                    facing=toward_field)
            knots = [s0] + [x + t * total for t in (-1, 0, 1) for x in S[:-1] if s0 + 0.05 < x + t * total < s1 - 0.05] + [s1]
            knots.sort()
            bot, top, ub, ut = [], [], [], []
            for x in knots:
                (px, pz), _k = at(x)
                bot.append((px, 0.0, pz)); top.append((px, H, pz))
                u = u0 + (u1 - u0) * (x - s0) / w
                ub.append((u, vb)); ut.append((u, vt))
            _c, k = at(s0 + w / 2)
            self._sector_mesh(k, cuts).grid("ml_wall", [bot, top], [ub, ut], facing=toward_field)

    def _band(self, m, material, loop, secs, key, v0, v1, u_per_m=1 / 12.0, facing=toward_field, min_h=0.05):
        run = []
        def flush():
            if len(run) >= 2:
                bot = [self.at(lp, d, a) for lp, (d, a, b) in run]
                top = [self.at(lp, d, b) for lp, (d, a, b) in run]
                ub = [(lp.s * u_per_m, v1) for lp, _ in run]
                ut = [(lp.s * u_per_m, v0) for lp, _ in run]
                m.grid(material, [bot, top], [ub, ut], facing=facing)
        for lp, sec in zip(loop, secs):
            item = sec.get(key)
            if item is None or item[2] - item[1] < min_h:
                flush()
                run = []
                continue
            run.append((lp, item))
        flush()

    def _ledge(self, m, material, loop, secs, key, facing):
        """Horizontal strips (per loop point (d0, d1, y)); consecutive points with the key form one grid."""
        run = []
        def flush():
            if len(run) >= 2:
                inner = [self.at(lp, d0, y) for lp, (d0, d1, y) in run]
                outer = [self.at(lp, d1, y) for lp, (d0, d1, y) in run]
                ui = [(lp.s / 8.0, 0.0) for lp, _ in run]
                uo = [(lp.s / 8.0, 0.3) for lp, _ in run]
                m.grid(material, [inner, outer], [ui, uo], facing=facing)
        for lp, sec in zip(loop, secs):
            item = sec.get(key)
            if item is None or abs(item[1] - item[0]) < 0.02:
                flush()
                run = []
                continue
            run.append((lp, item))
        flush()

    def _bowl(self, loop, secs):
        p = self.p
        m = self.mesh("ml_bowl_lower")
        # the field wall itself is laid by _wall (panels of the venue's wall atlas)
        wall = p["wall"]["height"]
        # ledge from the wall top to the first row
        m.grid("cement01", [[(lp.x, wall, lp.z) for lp in loop],
                            [self.at(lp, *sec["lower"][0]) for lp, sec in zip(loop, secs)]],
               [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.15) for lp in loop]], facing=up_toward_field)
        lower = [sec["lower"] for sec in secs]
        self._band(m, "LIGHT_suite01", loop, secs, "field_club", 0.30, 0.62)
        self._rows_surface(m, "seat01", loop, lower, 2)
        self._crowd(m, loop, lower)
        self._portals(m, loop, secs, "lower", self.p["portals"]["lower_row"])
        # back of the lower bowl up to the ribbon (a short concrete wall) and the 360 ribbon
        m2 = self.mesh("ml_bowl_mid")
        self._band(m2, "wall03", loop, secs, "ribbon", 0.0, 1.0, u_per_m=1 / 4.0)
        self._band(m2, "LIGHT_suite01", loop, secs, "suite3", 0.08, 0.62)
        self._band(m2, "wall03", loop, secs, "club_fascia", 0.0, 1.0, u_per_m=1 / 4.0)
        self._ledge(m2, "cement01", loop, secs, "suite3_floor", up)
        self._ledge(m2, "roof01", loop, secs, "suite3_ceiling", down)
        mid = [sec["mid"] for sec in secs]
        self._rows_surface(m2, "seat02", loop, mid, 2)
        self._crowd(m2, loop, mid)
        # the walls between the 200 level and the 300 level front: suites on the sidelines, a dark club band
        # behind the boards at the ends
        m3 = self.mesh("ml_bowl_upper")
        self._band(m3, "LIGHT_suite01", loop, secs, "suite5", 0.05, 0.36)
        self._band(m3, "LIGHT_suite01", loop, secs, "suite6", 0.36, 0.66)
        self._ledge(m3, "cement01", loop, secs, "suites_floor", up)
        self._band(m3, "roof01", loop, secs, "suites_top", 0.55, 0.75, u_per_m=1 / 10.0)
        self._band(m3, "suite03", loop, secs, "mid_back", 0.0, 0.42, u_per_m=1 / 16.0)
        self._band(m3, "wall03", loop, secs, "upper_fascia", 0.0, 1.0, u_per_m=1 / 4.0)
        # soffit under the 300 level
        m3.grid("roof01", [[self.at(lp, sec["soffit"][0], sec["soffit"][2] - 0.02) for lp, sec in zip(loop, secs)],
                           [self.at(lp, sec["soffit"][1], sec["soffit"][2] - 0.02) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 10, 0.0) for lp in loop], [(lp.s / 10, 0.5) for lp in loop]], facing=down)
        upper = [sec["upper"] for sec in secs]
        self._rows_surface(m3, "seat01", loop, upper, 2)
        self._crowd(m3, loop, upper)
        self._portals(m3, loop, secs, "upper", self.p["portals"]["upper_row"])
        # rim: back wall above the top row and the walkway behind it
        m4 = self.mesh("ml_rim")
        m4.grid("suite01", [[self.at(lp, sec["rim"][0], sec["rim"][1]) for lp, sec in zip(loop, secs)],
                            [self.at(lp, sec["rim"][0], sec["rim"][2]) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 12, 0.97) for lp in loop], [(lp.s / 12, 0.84) for lp in loop]], facing=toward_field)
        m4.grid("cement01", [[self.at(lp, sec["rim"][0], sec["rim"][2]) for lp, sec in zip(loop, secs)],
                             [self.at(lp, sec["rim"][3], sec["rim"][2]) for lp, sec in zip(loop, secs)]],
                [[(lp.s / 8, 0) for lp in loop], [(lp.s / 8, 0.4) for lp in loop]], facing=up)

    def _portals(self, m, loop, secs, key, row):
        """Vomitory openings at every other aisle (aisles fall every 13 m of the row, where the seat texture has
        its stairs): a dark opening standing at the front of ``row`` with a concrete lintel above it."""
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
            s_at = k1 * every
            t = (s_at - a.s) / max(b.s - a.s, 1e-9)
            pa, pb = sa[key], sb_[key]
            if row >= len(pa) - 1 or row >= len(pb) - 1:
                continue
            d = pa[row][0] * (1 - t) + pb[row][0] * t
            y = pa[row][1] * (1 - t) + pb[row][1] * t
            x0 = a.x * (1 - t) + b.x * t
            z0 = a.z * (1 - t) + b.z * t
            nx, nz = a.nx * (1 - t) + b.nx * t, a.nz * (1 - t) + b.nz * t
            nn = math.hypot(nx, nz)
            nx, nz = nx / nn, nz / nn
            c = np.array([x0 + nx * (d - 0.05), y, z0 + nz * (d - 0.05)])
            tv = np.array([-nz, 0.0, nx]) * (q["width"] / 2)
            h = np.array([0.0, q["height"], 0.0])
            n = np.array([nx, 0.0, nz])
            m.quad("ml_portal", c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
                   facing=lambda p, n=n: -n)

    def _signs(self, loop, secs):
        """METLIFE STADIUM on the east ring (facing the field) and on the facade tops (outward), the MetLife mark
        at each end of the board band (facing the field) and on the north and south facades (outward)."""
        m = self.meshes.setdefault("ml_signs", Mesh("ml_signs"))
        L = self.p["letters"]
        G = self.p["logos"]
        # ring letters: the rim point on the east sideline centre (normal -x)
        east = min(range(len(loop)), key=lambda i: math.pow(loop[i].nx + 1, 2) + math.pow(loop[i].z, 2))
        lp, sec = loop[east], secs[east]
        ring = self.p["ring"]
        d_in = sec["rim"][0] + 1.0 - ring["depth"] * 0.55
        y0 = sec["rim"][2] + ring["post"] - 1.2          # hung on the truss, as the Jets2 photo shows them
        self._sign_quad(m, "ml_letters", lp, d_in, y0, L["ring_width"], L["ring_height"], toward=True)
        # the MetLife mark between the boards at each end
        for zs in (1, -1):
            i = min(range(len(loop)), key=lambda i: math.pow(loop[i].nz - zs, 2) + math.pow(loop[i].x, 2))
            lp, sec = loop[i], secs[i]
            d = self.p["upper"]["front_depth"] - 1.1
            self._sign_quad(m, "ml_logo", lp, d, G["end_y"] - G["end_height"], G["end_width"], G["end_height"],
                            toward=True)
        # facade tops: letters west and east (outward), the mark north and south
        top = self.p["facade"]["band_top"]
        for i_side, (px, pz, mat, w, hgt) in enumerate(((1, 0, "ml_letters", L["facade_width"], L["facade_height"]),
                                                        (-1, 0, "ml_letters", L["facade_width"], L["facade_height"]),
                                                        (0, 1, "ml_logo", G["facade_width"], G["facade_height"]),
                                                        (0, -1, "ml_logo", G["facade_width"], G["facade_height"]))):
            p, n = self._facade_point(px, pz)
            c = np.array([p[0] - n[0] * 1.5, top, p[1] - n[1] * 1.5])
            nn = np.array([n[0], 0.0, n[1]])
            tv = np.array([n[1], 0.0, -n[0]]) * (w / 2)       # the viewer's right, seen from outside
            h = np.array([0.0, hgt, 0.0])
            m.quad(mat, c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda q, nn=nn: nn)
            if mat == "ml_letters":
                self._letters_back(m, c - tv, c + tv, c + tv + h, c - tv + h, nn)
            if mat == "ml_logo":
                # the sign box's back, so the bowl does not see the mark mirrored through the ring (the letters
                # stay open: the Jets2 photo shows them reversed from inside)
                b = -nn * 0.35
                m.quad("wall03", c - tv + b, c + tv + b, c + tv + h + b, c - tv + h + b, (0, 1), (1, 1), (1, 0), (0, 0),
                       facing=lambda q, nn=nn: -nn)

    #: gate canopy sign cells in the skin's banner04 atlas (u0, v0, u1, v1): MetLife, verizon, Bud Light, METLIFE
    #: STADIUM (the atlas holds these in both venues)
    GATE_SIGN_NAMES = {"MetLifeGate": "metlife_white", "VerizonGate": "verizon", "BudLightGate": "bud_light",
                       "PepsiGate": "pepsi", "HCLTechGate": "hcltech"}

    def _gates(self):
        """The five entrance canopies of the plaza (OpenStreetMap gate buildings): a dark block 6 m tall along
        each footprint's long axis, its sponsor sign on the side facing away from the stadium."""
        gates = footprint().get("gates", {})
        m = self.meshes.setdefault("ml_gates", Mesh("ml_gates"))
        for name, poly in gates.items():
            pts = np.array([[c, a] for a, c in poly], float)          # (x, z)
            c = pts.mean(0)
            u, sv, vt = np.linalg.svd(pts - c)
            axis = vt[0] / math.np_norm(vt[0])
            perp = np.array([-axis[1], axis[0]])
            if math.np_dot(perp, c) < 0:
                perp = -perp                                            # the side away from the stadium
            along = math.np_matmul(pts - c, axis)
            across = math.np_matmul(pts - c, perp)
            hl, hw = (along.max() - along.min()) / 2, max((across.max() - across.min()) / 2, 3.0)
            mid = c + axis * (along.max() + along.min()) / 2 + perp * (across.max() + across.min()) / 2
            h = 6.0
            U = np.array([axis[0], 0.0, axis[1]]); Wv = np.array([perp[0], 0.0, perp[1]])
            m.box("wall03", (mid[0], h / 2, mid[1]), (U, (0, 1, 0), Wv), (hl, h / 2, hw))
            u0, v0, u1, v1 = self.sign_cell(self.GATE_SIGN_NAMES.get(name, "metlife_white"))
            face = np.array([mid[0], 0.0, mid[1]]) + Wv * (hw + 0.08)
            sy0, sy1 = h - 3.2, h - 0.4
            sw = min(hl * 0.9, (sy1 - sy0) * 4.0)                      # half width: the 8:1 cell, never stretched
            right = np.cross(-Wv, (0.0, 1.0, 0.0))                         # the viewer's right, seen from outside
            a = face - right * sw + np.array([0, sy0, 0]); b = face + right * sw + np.array([0, sy0, 0])
            cc = face + right * sw + np.array([0, sy1, 0]); d = face - right * sw + np.array([0, sy1, 0])
            m.quad("ml_signs", a, b, cc, d, (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda p, w=Wv: w)
            # two entry pylons flank each gate (ten in all, 54 x 20 ft: 16.5 x 6.1 m; Wikipedia), dark LED columns
            # with the team mark, the club slogan and the MetLife mark down the outer face
            for side in (-1.0, 1.0):
                pc = mid + axis * side * (hl + 5.0) + perp * 2.0
                base = np.array([pc[0], 0.2, pc[1]])
                m.box("wall03", base + np.array([0, 8.25, 0]), (U, (0, 1, 0), Wv), (3.05, 8.25, 0.6))
                face = base + Wv * 0.62
                for k, (cu0, cv0, cu1, cv1) in enumerate(self.sign_cell(n) for n in ("team_logo", "slogan", "metlife_white")):
                    y1 = 15.6 - k * 2.1; y0 = y1 - 5.8 / 8.0                 # 5.8 m wide: the 8:1 cell
                    a = face - right * 2.9 + np.array([0, y0, 0]); b = face + right * 2.9 + np.array([0, y0, 0])
                    cc = face + right * 2.9 + np.array([0, y1, 0]); d = face - right * 2.9 + np.array([0, y1, 0])
                    m.quad("ml_signs", a, b, cc, d, (cu0, cv1), (cu1, cv1), (cu1, cv0), (cu0, cv0),
                           facing=lambda p, w=Wv: w)

    def _sign_quad(self, m, material, lp, d, y0, width, height, toward=True):
        c = np.array([lp.x + lp.nx * d, y0, lp.z + lp.nz * d])
        n = np.array([lp.nx, 0.0, lp.nz])
        tv = np.array([-lp.nz, 0.0, lp.nx]) * (width / 2)
        h = np.array([0.0, height, 0.0])
        face = -n if toward else n
        m.quad(material, c - tv, c + tv, c + tv + h, c - tv + h, (0, 1), (1, 1), (1, 0), (0, 0),
               facing=lambda q, f=face: f)
        if material == "ml_letters":
            self._letters_back(m, c - tv, c + tv, c + tv + h, c - tv + h, face)

    def _letters_back(self, m, a, b, cc, d, face):
        """Channel letters: the engine draws the alpha-tested sign material from both sides, so seen from behind the
        face would read mirrored. A copy 15 cm behind, same texture and silhouette but lit dark, is what the back
        shows (the Jets2 photo: the reversed shapes of the outward letters, dark, seen from inside the bowl); from
        the front it sits exactly behind the lit letters."""
        o = -np.asarray(face, float) * 0.15
        m.quad("ml_letters_back", a + o, b + o, cc + o, d + o, (0, 1), (1, 1), (1, 0), (0, 0),
               facing=lambda q, f=face: -np.asarray(f, float))

    def _facade_point(self, px, pz):
        """Point of the facade outline in the direction (px, pz) and its outward normal (2D)."""
        ring = self.facade_ring
        a = math.atan2(pz, px)
        pts = np.array([p for p, u in ring])
        ang = math.np_arctan2(pts[:, 1], pts[:, 0])
        i = int(np.argmin(np.abs(((ang - a + math.pi) % (2 * math.pi)) - math.pi)))
        j = (i + 1) % len(pts)
        t = pts[j] - pts[i]
        n = np.array([t[1], -t[0]])
        n = n / math.np_norm(n)
        if math.np_dot(n, pts[i]) < 0:
            n = -n
        return pts[i], n

    # -- corner boards (two per end, between the 200 level and the 300 level) --------------------------------
    #: the live feed's window in the jumbo_tron render target (640x448 of 1024x512; PROVED OFFLINE from the retail
    #: s18 screens, u 0-0.625 and v 0.2022-0.6732, and u6's s23/s24 screens): u 0 to 0.625, v 0 to 0.875
    FEED_U, FEED_V = 0.625, 0.875
    PANEL_W = 11.5                      # the game-information panel on the board's inner side (tools art PANEL_M)
    #: the sponsor headers over the boards, from the signage atlas, by board (zs, xs): pepsi and BUD LIGHT at the
    #: north end, HCLTech and verizon at the south end (the 2022-2024 photos)
    HEADER_SIGN = {(1, 1): "pepsi", (1, -1): "bud_light", (-1, -1): "hcltech", (-1, 1): "verizon"}

    def _boards(self, loop, secs):
        """The four corner boards, 35 x 9.1 m, as they look on game day: an 11.5 m game-information panel on the
        inner side (the game's own score, clock and play-clock digits sit on its slots) and a 23.5 m live-video
        window. The window shows the game's jumbo_tron feed cropped to the window's own aspect: all 640 columns of
        the feed and the middle rows that fit, so the feed fills the whole window and nothing is stretched."""
        q = self.p["boards"]
        m = self.mesh("ml_boards")
        wall_d = self.p["upper"]["front_depth"] - 1.2      # board face a little behind the 300 level front
        L = self.p["loop"]["L"]
        self.board_quads = []
        self.board_frames = []
        for zs in (1, -1):
            for xs in (1, -1):
                cx = xs * q["centre_x"]
                # the board face follows the plan at its centre: find the loop normal there
                best = min(loop, key=lambda lp: math.pow(lp.x - cx, 2) + math.pow((lp.z - zs * L) * 0.3, 2)
                           + (0 if lp.nz * zs > 0 else 1e9))
                nx, nz = best.nx, best.nz
                cxp, czp = best.x + nx * wall_d, best.z + nz * wall_d
                t = np.array([-nz, 0.0, nx])            # along the face, left to right as seen from the field
                n = np.array([nx, 0.0, nz])             # outward (away from the field)
                y0, y1 = q["bottom_y"], q["bottom_y"] + q["height"]
                c = np.array([cxp, 0.0, czp])
                hw = q["width"] / 2
                face = -n * 0.25
                up = np.array([0.0, 1.0, 0.0])
                left, right = c - t * hw, c + t * hw
                panel_left = abs(left[0]) < abs(right[0])       # the panel on the inner side (toward x = 0)
                if panel_left:
                    p0, p1, v0, v1 = left, left + t * self.PANEL_W, left + t * self.PANEL_W, right
                else:
                    v0, v1, p0, p1 = left, right - t * self.PANEL_W, right - t * self.PANEL_W, right
                vw = float(math.np_norm(v1 - v0))
                rows = 640.0 * q["height"] / vw                 # feed rows that fit the window's aspect
                vt = (448.0 - rows) / 2.0 / 512.0
                vb = vt + rows / 512.0
                quad = lambda a0, a1, h0, h1: (a0 + up * h0 + face, a1 + up * h0 + face, a1 + up * h1 + face, a0 + up * h1 + face)
                va, vb_, vc, vd = quad(v0, v1, y0, y1)
                m.quad("jumbo_tron", va, vb_, vc, vd, (0, vb), (self.FEED_U, vb), (self.FEED_U, vt), (0, vt),
                       facing=lambda p, n=n: -n)
                pa, pb, pc, pd = quad(p0, p1, y0, y1)
                m.quad("LIGHT_ml_board_panel", pa, pb, pc, pd, (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p, n=n: -n)
                m.box("wall03", c + np.array([0, (y0 + y1) / 2, 0]) + n * 0.6, (t, (0, 1, 0), n), (hw + 0.6, q["height"] / 2 + 0.6, 0.6))
                hy0, hy1 = y1 + 0.6, y1 + 0.6 + q["header"]
                hh = q["header"] * 8.0 / 2.0                    # the header cell is 8:1
                u0, hv0, u1, hv1 = self.sign_cell(self.HEADER_SIGN[(zs, xs)])
                m.quad("ml_signs", c - t * hh + up * hy0 - n * 0.3, c + t * hh + up * hy0 - n * 0.3,
                       c + t * hh + up * hy1 - n * 0.3, c - t * hh + up * hy1 - n * 0.3,
                       (u0, hv1), (u1, hv1), (u1, hv0), (u0, hv0), facing=lambda p, n=n: -n)
                m.box("wall03", c + up * (hy0 + hy1) / 2 + n * 0.05, (t, (0, 1, 0), n), (hh + 0.3, q["header"] / 2 + 0.3, 0.3))
                self.board_quads.append((va, vb_, vc, vd))
                # the panel's top-left corner on the face, for the digit slots
                self.board_frames.append(dict(centre=c, t=t, n=n, y0=y0, xs=xs, zs=zs,
                                              panel_top_left=p0 + up * y1 + face))
                self.markers.setdefault("jumbo", []).append(tuple(c + np.array([0, (y0 + y1) / 2, 0]) - n * 0.5))

    # -- Solar Ring (47 frames on the rim, cantilevered over the top rows) -----------------------------------
    def _ring(self, loop, secs):
        q = self.p["ring"]
        m = self.mesh("ml_ring")
        # rim polyline: the walkway line behind the top row
        rim = [(np.array(self.at(lp, sec["rim"][0] + 1.0, sec["rim"][2])), lp) for lp, sec in zip(loop, secs)]
        S = loop[-1].s
        pts = np.array([r[0] for r in rim])
        seg = math.np_norm(np.diff(pts, axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        total = cum[-1]
        def sample(u):
            u = u % total
            i = int(np.searchsorted(cum, u, side="right") - 1)
            i = min(i, len(seg) - 1)
            t = (u - cum[i]) / max(seg[i], 1e-9)
            p = pts[i] * (1 - t) + pts[i + 1] * t
            tang = (pts[i + 1] - pts[i]) / max(seg[i], 1e-9)
            return p, tang
        n = q["frames"]
        length = total / n
        self.ring_lights = []
        for k in range(n):
            u0, u1 = k * length + q["gap"] / 2, (k + 1) * length - q["gap"] / 2
            p0, t0 = sample(u0)
            p1, t1 = sample(u1)
            pm, tm = sample((u0 + u1) / 2)
            inward = np.cross(np.array([0, 1.0, 0]), tm)    # left of the travel direction (counter-clockwise loop) = toward the field
            inward = inward / math.np_norm(inward)
            if math.np_dot(inward, -np.array([pm[0], 0, pm[2]])) < 0:
                inward = -inward
            base_y = pm[1]
            post = q["post"]
            # panel: from the outer edge (over the walkway, at base+post) to the inner edge (over the seats, higher)
            o0 = p0 + np.array([0, post, 0]); o1 = p1 + np.array([0, post, 0])
            i0 = o0 + inward * q["depth"] + np.array([0, q["rise"], 0])
            i1 = o1 + inward * q["depth"] + np.array([0, q["rise"], 0])
            m.quad("ml_ring_panel", o0, o1, i1, i0, (0, 1), (2, 1), (2, 0), (0, 0), facing=up)
            m.quad("ml_ring_panel", o0, i0, i1, o1, (0, 0), (2, 0), (2, 1), (0, 1), facing=down)
            # the steel: two posts and the front beam (thin boxes)
            for pp, tt in ((p0, t0), (p1, t1)):
                c = pp + np.array([0, post / 2, 0])
                m.box("cement01", c, (tt, (0, 1, 0), np.cross(tt, (0, 1, 0))), (0.35, post / 2, 0.35))
            beam_c = (i0 + i1) / 2 - np.array([0, 0.35, 0])
            m.box("cement01", beam_c, (tm, (0, 1, 0), inward), (math.np_norm(i1 - i0) / 2, 0.35, 0.3))
            # LED strip along the inner edge (lit in team colour at night)
            m.quad("LIGHT_ml_ringled", i0 - np.array([0, 0.7, 0]) + inward * 0.32, i1 - np.array([0, 0.7, 0]) + inward * 0.32,
                   i1 + inward * 0.32, i0 + inward * 0.32, (0, 1), (4, 1), (4, 0), (0, 0), facing=lambda p, w=inward: w)
            self.ring_lights.append(tuple((i0 + i1) / 2 + np.array([0, 1.5, 0])))

    # -- facade on the OpenStreetMap outline ---------------------------------------------------------------
    def facade_outline(self, step=4.0):
        q = self.p["facade"]
        poly = np.array(footprint()["outline"])               # (along, across) = (z, x) in game terms
        pts = np.stack([poly[:, 1], poly[:, 0]], axis=1)     # (x, z)
        if np.allclose(pts[0], pts[-1]):
            pts = pts[:-1]
        # order counter-clockwise by angle, starting at the +x axis like the plan loop
        ang = math.np_arctan2(pts[:, 1], pts[:, 0])
        start = int(np.argmin(np.abs(ang)))
        pts = np.roll(pts, -start, axis=0)
        if (math.atan2(pts[1][1], pts[1][0]) - math.atan2(pts[0][1], pts[0][0])) % (2 * math.pi) > math.pi:
            pts = np.vstack([pts[:1], pts[1:][::-1]])
        closed = np.vstack([pts, pts[:1]])
        seg = math.np_norm(np.diff(closed, axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        total = cum[-1]
        N = int(total / step)
        ring = []
        for k in range(N + 1):
            u = total * k / N
            i = min(int(np.searchsorted(cum, u, side="right") - 1), len(seg) - 1)
            t = (u - cum[i]) / seg[i]
            ring.append((closed[i] * (1 - t) + closed[i + 1] * t, u))
        return ring

    def _facade(self, loop, secs, parts=8):
        q = self.p["facade"]
        ring = self.facade_outline()
        self.facade_ring = ring
        rim = np.array([self.at(lp, sec["rim"][3], sec["rim"][2]) for lp, sec in zip(loop, secs)])
        rim_ang = math.np_arctan2(rim[:, 2], rim[:, 0])
        out = lambda p: -toward_field(p)
        rows = [(0.0, "ml_limestone", q["base"], 1 / 6.0, 1 / 6.0),
                (q["base"], "ml_louvre", q["louvre_top"], 1 / 8.0, 1 / 8.0),
                (q["louvre_top"], "cement01", q["band_top"], 1 / 8.0, 1 / 8.0)]
        angs = [(math.atan2(p[1], p[0]) + 2 * math.pi) % (2 * math.pi) for p, u in ring]
        for k in range(parts):
            lo, hi = 2 * math.pi * k / parts, 2 * math.pi * (k + 1) / parts
            idx = [i for i, a in enumerate(angs) if lo <= a < hi]
            if not idx:
                continue
            idx = idx + [(idx[-1] + 1) % len(ring)]
            chunk = [ring[i] for i in idx]
            m = self.meshes.setdefault(f"ml_facade{k:02d}", Mesh(f"ml_facade{k:02d}"))
            for y0, mat, y1, uu, vv in rows:
                m.grid(mat, [[(p[0], y0, p[1]) for p, u in chunk], [(p[0], y1, p[1]) for p, u in chunk]],
                       [[(u * uu, y1 * vv) for p, u in chunk], [(u * uu, y0 * vv) for p, u in chunk]], facing=out)
            outer, inner, uo, ui = [], [], [], []
            for p, u in chunk:
                a = math.atan2(p[1], p[0])
                j = int(np.argmin(np.abs(((rim_ang - a + math.pi) % (2 * math.pi)) - math.pi)))
                outer.append((p[0], q["band_top"], p[1]))
                inner.append(tuple(rim[j]))
                uo.append((u / 8, 0)); ui.append((u / 8, 0.6))
            m.grid("cement01", [outer, inner], [uo, ui], facing=up)
            # the plaza: concrete from the facade out past the gate line (58 m on the MetLife Gate side, 32 m on
            # the east), 0.2 m above the retail lot so the parked cars stop at its edge
            base, edge, ub, ue = [], [], [], []
            for p, u in chunk:
                rr = math.hypot(p[0], p[1])
                d = 32.0 + 26.0 * max(0.0, p[0] / rr)
                base.append((p[0], 0.2, p[1])); edge.append((p[0] * (rr + d) / rr, 0.2, p[1] * (rr + d) / rr))
                ub.append((u / 8, 0.0)); ue.append((u / 8, d / 8))
            m.grid("cement01", [base, edge], [ub, ue], facing=up)


# ------------------------------------------------------------------------------------------------ the stadium as surveyed
#
# Beta 81 (2026-12-22): MetLife is to match its photos more closely, inside and outside. Everything here was
# measured on frames whose cameras were solved on the field markings: six frames of one drone flight round the empty bowl
# (one shared lens, field error 0.18 to 0.60 px), a plan view over the south end (0.12 px), a sideline aerial (0.41 px)
# and a December 2026 broadcast exterior (3.4 px). Metres: x across (+x the MetLife Gate side), y up from the turf, z along
# the field (+z the north end). The bowl is mirror symmetric in both axes to about half a metre; the 100 level's stairs are
# not, so each side carries its own.

#: a deck station: (front x, front z, front y, back x, back z, back y, share of the rows where its stair starts, or None
#: where only the plan line bends)
def _side_arc(x0, radius, z):
    """x of a sideline arc that bows out by its sagitta at midfield."""
    return x0 - (radius - math.sqrt(radius * radius - z * z))


def _end_arc(radius, x, centre=-3.1):
    """z of an end arc (the +z end; its centre lies 3.1 m across midfield)."""
    return centre + math.sqrt(radius * radius - x * x)


SURVEY = {
    "rows": {"low": 32, "mid": 13, "end": 9, "block": 8, "up": 24},
    #: the 100 level's stairs, foot and top (x, z), by side; the centre ones start behind the field club's recess
    "low_plus": [(33.7, 50.6, 61.2, 57.3), (36.6, 37.4, 64.6, 41.4), (38.4, 21.3, 63.6, 24.3)],
    "low_plus_mid": [(43.7, 8.95, 64.5, 8.25)],
    "low_minus": [(33.4, 52.0, 61.2, 59.1), (35.9, 39.6, 64.6, 45.4), (36.9, 29.9, 64.8, 34.5)],
    "low_minus_mid": [(43.8, 15.9, 64.5, 17.9), (43.8, 7.7, 64.5, 8.15)],
    "low_corner": [(31.9, 57.8, 1.6, 57.2, 72.4, 10.6, 0.24), (30.6, 58.4, 1.6, 54.6, 79.4, 11.6, None)],
    "low_end": [(28.6, 59.6, 1.6, 43.6, 88.4, 12.2), (17.8, 62.6, 1.6, 27.1, 94.8, 12.4), (6.1, 63.7, 1.6, 8.9, 98.0, 12.5)],
    "notch": 20.3, "club_x": 43.7, "club_y": 3.0, "barrier": {1: 38.6, -1: 40.4},
    "mid": {"x": 69.8, "R": 259.0, "y": 16.7, "depth": 12.0, "y1": 22.3, "z": (7.75, 21.1, 34.4, 47.55, 60.7, 73.6), "corner": (58.4, 75.6)},
    "end": {"r": 98.8, "y": 16.7, "depth": 8.8, "y1": 21.2, "x": (0.0, 11.8, 23.4, 34.7, 45.3, 55.3)},
    "walk": 111.4, "block": {"r": 111.5, "y": 23.0, "depth": 11.0, "y1": 29.8, "x": (6.9, 20.3, 33.6)},
    "up": {"x": 82.1, "R": 288.0, "y": 32.6, "depth": 18.7, "y1": 48.0, "z": (0.0, 13.95, 27.9, 41.75, 55.6, 69.4, 80.3),
           "corner": (69.2, 87.6), "r": 114.7, "ends": (5.2, 19.0, 32.5, 46.3, 59.0)},
    "parapet": 33.7,
    "wall": [(38.5, 0.0), (38.5, 20.3), (36.8, 29.0), (35.3, 38.0), (33.7, 49.4), (31.9, 57.8), (26.0, 61.0), (21.6, 62.4), (12.0, 63.3), (0.0, 64.1)],
    "wall_y": 1.75, "rail_y": 1.15,
    #: the canopy: 11 bays a side and an end between these seams, then an open bay and the mitred corner frame
    "seam_side": (7.45, 22.4, 37.0, 51.2, 65.2, 78.6), "seam_end": (7.45, 22.6, 37.2, 51.4, 65.2, 76.6),
    "canopy": {"in_y": 56.0, "out_y": 54.9, "in_x": 97.0, "in_R": 290.0, "out_x": 104.1, "out_R": 268.0, "in_r": 122.6, "out_r": 130.2,
               "tip": (88.6, 90.5), "tip_out": (95.4, 98.4)},
    "back": {"x": 103.4, "R": 268.0, "r": 129.4, "corner": (92.6, 95.6), "y0": 43.4, "y1": 49.4},
    "facade": {"top": 44.8, "louvre": 10.0, "ground": 5.5},
    "board": {"out": (67.55, 87.6), "in": (34.3, 104.1), "y": 24.1, "w": 36.6},
}


class MetLifeStadium(MetLife):
    """MetLife Stadium as the game draws it. :class:`MetLife` stays as it was for the stadium modules built on its methods."""
    GRADE = 5.5
    PANEL_W = 11.5
    AISLE, CROWD_LIFT = 1.3, 0.20

    def __init__(self, params=None, venue="s18"):
        super().__init__(params, venue)
        self.S = SURVEY
        self.decks = {}
        self.wall_line = self._ring_line(self.S["wall"])
        k = next(i for i, p in enumerate(self.wall_line) if abs(p[0] + 38.5) < 1e-6 and abs(p[1]) < 1e-6)
        n, x = self.S["notch"], -self.S["barrier"][-1]              # the far side's rail stands back along the recess
        self.wall_line[k - 1:k + 2] = [(-38.4, n), (x, n - 1.2), (x, 0.0), (x, -n + 1.2), (-38.4, -n)]
        self.loop = self._loop_points(self.wall_line)

    # -- plan helpers --------------------------------------------------------------------------------------------------
    @staticmethod
    def _ring_line(quarter):
        """The closed plan line of one quarter (+x, +z; from the sideline's middle to the end's middle), mirrored round,
        counter-clockwise from above and starting at the +x sideline."""
        q = [tuple(p) for p in quarter]
        out = q + [(-x, z) for x, z in q[::-1]] + [(-x, -z) for x, z in q] + [(x, -z) for x, z in q[::-1]]
        ring = [out[0]]
        for p in out[1:]:
            if math.dist(p, ring[-1]) > 0.05:
                ring.append(p)
        if math.dist(ring[0], ring[-1]) > 0.05:
            ring.append(ring[0])
        else:
            ring[-1] = ring[0]
        return ring

    @staticmethod
    def _loop_points(line):
        pts, s = [], 0.0
        for i, (x, z) in enumerate(line):
            a = line[i - 1] if i else line[-2]
            b = line[i + 1] if i + 1 < len(line) else line[1]
            t = (b[0] - a[0], b[1] - a[1])
            n = math.hypot(*t)
            nx, nz = t[1] / n, -t[0] / n
            if i:
                s += math.dist(line[i - 1], (x, z))
            pts.append(LoopPoint(x, z, nx, nz, s, 1.0 if abs(nx) > 0.8 else 0.0, 1.0 if abs(nz) > 0.8 else 0.0))
        return pts

    @staticmethod
    def _round(quarter):
        """A quarter's stations (+x, +z, from the sideline to the end) carried round all four quarters."""
        def mirror(st, sx, sz):
            return (st[0] * sx, st[1] * sz, st[2], st[3] * sx, st[4] * sz, st[5], st[6])
        q = list(quarter)
        out = q + [mirror(s, -1, 1) for s in q[::-1]] + [mirror(s, -1, -1) for s in q] + [mirror(s, 1, -1) for s in q[::-1]]
        ring = []
        for s in out:
            if not ring or math.dist(s[:2], ring[-1][:2]) > 0.05:
                ring.append(s)
        if math.dist(ring[0][:2], ring[-1][:2]) > 0.05:
            ring.append(ring[0])
        return ring

    # -- drawing helpers -------------------------------------------------------------------------------------------------
    @staticmethod
    def _run(P):
        return [0.0] + [float(v) for v in np.cumsum([math.dist(a, b) for a, b in zip(P[:-1], P[1:])])]

    def _band_wall(self, m, mat, line, y0, y1, *, per_m=1 / 8.0, v=(1.0, 0.0), facing=toward_field, u0=0.0, tone=None):
        """An upright band along a plan line; heights are numbers or one a point. ``tone`` paints it one plain colour."""
        n = len(line)
        lo = list(y0) if isinstance(y0, (list, tuple)) else [y0] * n
        hi = list(y1) if isinstance(y1, (list, tuple)) else [y1] * n
        if tone is not None:
            mat, uv = "ml_tones", self.tone(tone)
            uvs = [[uv] * n, [uv] * n]
        else:
            us = [u0 + s * per_m for s in self._run(line)]
            uvs = [[(u, v[0]) for u in us], [(u, v[1]) for u in us]]
        m.grid(mat, [[(p[0], y, p[1]) for p, y in zip(line, lo)], [(p[0], y, p[1]) for p, y in zip(line, hi)]], uvs, facing=facing)

    def _ledge2(self, m, mat, a, b, ya, yb, facing=up, *, per_m=1 / 8.0, tone=None):
        """A floor, roof or soffit between two plan lines of the same number of points."""
        n = len(a)
        ya = list(ya) if isinstance(ya, (list, tuple)) else [ya] * n
        yb = list(yb) if isinstance(yb, (list, tuple)) else [yb] * n
        if tone is not None:
            mat, uv = "ml_tones", self.tone(tone)
            uvs = [[uv] * n, [uv] * n]
        else:
            s = self._run(a)
            uvs = [[(x * per_m, 0.05) for x in s], [(x * per_m, 0.45) for x in s]]
        m.grid(mat, [[(p[0], y, p[1]) for p, y in zip(a, ya)], [(p[0], y, p[1]) for p, y in zip(b, yb)]], uvs, facing=facing)

    TONES = ("white", "beige", "concrete", "roof", "steel", "black", "dark", "grey", "team", "team2", "led", "turf", "glass", "stone", "tent", "ledge")

    @classmethod
    def tone(cls, name):
        k = cls.TONES.index(name)
        return (k % 4 + 0.5) / 4.0, (k // 4 + 0.5) / 4.0

    def _box(self, m, tone, centre, axes, half, bottom=False):
        """A plain box in one tone."""
        n0 = len(m.P)
        m.box("ml_tones", centre, axes, half, bottom=bottom)
        uv = self.tone(tone)
        for i in range(n0, len(m.P)):
            m.UV[i] = uv

    def _tube(self, m, pts, r, tone="steel"):
        """A square bar along points, four sides, no ends."""
        P = [np.array(p, float) for p in pts]
        uv, rings = self.tone(tone), []
        for i, p in enumerate(P):
            d = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
            d = d / math.np_norm(d)
            side = np.cross(d, (0.0, 1.0, 0.0))
            ln = math.np_norm(side)
            side = side / ln if ln > 1e-3 else np.array([1.0, 0.0, 0.0])
            upv = np.cross(side, d)
            rings.append([p + side * sx * r + upv * sy * r for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        ids = [[m.v(tuple(q), uv, tuple((q - p) / (r * 1.41421356))) for q in ring] for ring, p in zip(rings, P)]
        for k in range(len(P) - 1):
            for order in ((0, 1, 2, 3, 0), (0, 3, 2, 1, 0)):
                strip = []
                for c in order:
                    strip += [ids[k][c], ids[k + 1][c]]
                p0, p1, p2 = (np.array(m.P[j]) for j in strip[:3])
                nrm = np.cross(p1 - p0, p2 - p0)
                if float(math.np_dot(nrm, (p0 + p1 + p2) / 3 - (P[k] + P[k + 1]) / 2)) > 0:
                    m.strip("ml_tones", strip)
                    break

    def _sign(self, m, mat, c, right, w, h, cell, *, lean=0.0, back="dark", off=0.05, upv=None):
        """A flat sign ``w`` x ``h`` m centred on ``c`` (its viewer's right is ``right``) with its own plain back."""
        r = np.asarray(right, float) / math.np_norm(np.asarray(right, float))
        u = np.array([0.0, 1.0, 0.0]) if upv is None else np.asarray(upv, float) / math.np_norm(np.asarray(upv, float))
        n = np.cross(r, u)                                     # toward the viewer
        c = np.asarray(c, float)
        a, b, cc, d = c - r * w / 2 - u * h / 2, c + r * w / 2 - u * h / 2, c + r * w / 2 + u * h / 2, c - r * w / 2 + u * h / 2
        u0, v0, u1, v1 = cell
        m.quad(mat, a, b, cc, d, (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda p, n=n: n)
        if back:
            o, uv = -n * off, self.tone(back)
            m.quad("ml_tones", a + o, b + o, cc + o, d + o, uv, uv, uv, uv, facing=lambda p, n=n: -n)
        return n

    # -- decks ---------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _row(st, t):
        """The row line a share ``t`` up a deck."""
        return [(s[0] + (s[3] - s[0]) * t, s[2] + (s[5] - s[2]) * t, s[1] + (s[4] - s[1]) * t) for s in st]

    def _deck(self, key, st, rows, *, holes=None, blank=None, walks=(), seat="ml_seat", mesh="ml_bowl", crowd=True):
        """One stand: the seats, one picture repeat a section with its stairs on the section edges, and on every second row
        one crowd billboard a section that stops short of the stairs. ``holes`` {station: (from, to)} are the stair openings;
        ``blank(i, t)`` gives the shares (a, b) of section ``i`` that have no seats at a share ``t`` of the rows."""
        self.decks[key] = st
        m = self.meshes.setdefault(mesh, Mesh(mesh))
        holes = holes or {}
        edges = [i for i, s in enumerate(st) if s[6] is not None]
        if edges[0] != 0:
            edges = [0] + edges
        if edges[-1] != len(st) - 1:
            edges.append(len(st) - 1)
        us = []
        for i in range(len(st)):
            if i in edges:
                us.append(float(edges.index(i)))
                continue
            lo, hi = max(e for e in edges if e < i), min(e for e in edges if e > i)
            run = self._run([(s[3], s[4]) for s in st[lo:hi + 1]])
            us.append(edges.index(lo) + run[i - lo] / run[-1])
        ks = [0.0, 0.25, 0.5, 0.75, 1.0] if key == "up" else [0.0, 0.5, 1.0] if rows > 14 else [0.0, 1.0]     # the corners twist
        for t0, t1 in zip(ks[:-1], ks[1:]):
            m.grid(seat, [self._row(st, t0), self._row(st, t1)],
                   [[(u, t * rows / 16.0) for u in us] for t in (t0, t1)], facing=up_toward_field)
        for t0, t1 in walks:                                               # a cross aisle: concrete over the rows it replaces
            lift = lambda row: [(p[0], p[1] + 0.12, p[2]) for p in row]           # noqa: E731
            uv = self.tone("ledge")
            m.grid("ml_tones", [lift(self._row(st, t0)), lift(self._row(st, t1))], [[uv] * len(st)] * 2, facing=up_toward_field)
        for i, (t0, t1) in holes.items():
            self._opening(m, st, i, t0, t1)
        if not crowd:
            return
        phase = 0.37 * len(self.decks)
        for band, k in enumerate(range(0, rows - 1, 2)):
            lo, hi = np.array(self._row(st, k / rows)), np.array(self._row(st, min(k + 2, rows) / rows))
            t = (k + 1.0) / rows
            if any(t0 - 0.5 / rows < t < t1 + 0.5 / rows for t0, t1 in walks):
                continue

            def gap(i):
                w = st[i][6]
                if w is None or t < w:
                    return 0.0
                h = holes.get(i)
                return 1.65 if h and h[0] - 0.03 <= t <= h[1] + 0.03 else self.AISLE / 2.0

            for i in range(len(st) - 1):
                L = math.dist(tuple(lo[i]), tuple(lo[i + 1]))
                spans, cut = [(gap(i) / L, 1.0 - gap(i + 1) / L)], blank(i, t) if blank else None
                if cut:
                    spans = [(spans[0][0], cut[0]), (cut[1], spans[0][1])]
                for a, b in spans:
                    if (b - a) * L < 1.2:
                        continue
                    bot, top = [], []
                    # the corners' rows twist: the people stand a little higher there, clear of the folded seat rows
                    twist = 0.45 if key == "up" and abs(lo[i][0] + lo[i + 1][0]) > 110.0 and abs(lo[i][2] + lo[i + 1][2]) > 168.0 else 0.0
                    for x in (a, b):
                        p0, p1 = lo[i] + (lo[i + 1] - lo[i]) * x, hi[i] + (hi[i + 1] - hi[i]) * x
                        d = p1 - p0
                        run = math.hypot(d[0], d[2])
                        h = min(d[1] + 1.0, 2.8)
                        foot = p0 + np.array([d[0] / run * 0.15, self.CROWD_LIFT + twist, d[2] / run * 0.15])
                        bot.append(tuple(foot))
                        top.append(tuple(foot + np.array([d[0] * 0.35, h, d[2] * 0.35])))
                    quarter = (0.0, 0.5, 0.25, 0.75)[(band + i) % 4]
                    vs = crowd_band_v(bot, top, phase + 1.7 * i + 0.61 * band + a)
                    uu = [crowd_u(quarter, b_, t_) for b_, t_ in zip(bot, top)]
                    m.grid("crowd", [bot, top], [[(u_[0], v) for u_, v in zip(uu, vs)], [(u_[1], v) for u_, v in zip(uu, vs)]],
                           facing=toward_field)

    def _opening(self, m, st, i, t0, t1, w=1.3):
        """A stair opening in an aisle: the dark doorway across the aisle, its flat concrete lid running back into the rows
        and the two cheeks beside it."""
        j = i + 1 if i + 1 < len(st) else i - 1
        al = np.array([st[j][0] - st[i][0], 0.0, st[j][1] - st[i][1]])
        al = al / math.np_norm(al) * (1.0 if j > i else -1.0)
        H = (t1 - t0) * (st[i][5] - st[i][2])

        def P(t, dx, dy):
            return tuple(np.array(self._row([st[i]], t)[0]) + al * dx + np.array([0.0, dy, 0.0]))
        black, conc = self.tone("black"), self.tone("concrete")
        m.quad("ml_tones", P(t0, -w, 0.0), P(t0, w, 0.0), P(t0, w, H), P(t0, -w, H), black, black, black, black, facing=toward_field)
        m.quad("ml_tones", P(t0, -w - 0.2, H), P(t0, w + 0.2, H), P(t1, w + 0.2, 0.1), P(t1, -w - 0.2, 0.1), conc, conc, conc, conc, facing=up)
        for sx in (-1.0, 1.0):
            m.quad("ml_tones", P(t0, sx * w, 0.0), P(t1, sx * w, 0.0), P(t1, sx * w, 0.1), P(t0, sx * w, H), conc, conc, conc, conc,
                   facing=lambda p, v=al * sx: v)

    # -- the 100 level ---------------------------------------------------------------------------------------------------------
    def _lower_stations(self):
        """(the ring of stations from one side's notch round the end to the other side's, for each end; the two centre
        stands behind the field club's recess)."""
        S = self.S
        n, cx, cy = S["notch"], S["club_x"], S["club_y"]
        out = []
        slope = lambda x, z: 1.6 if x < 40 else cy                                  # noqa: E731

        def stair(x, z, bx, bz, sx, sz):
            by = 9.05 + max(0.0, (abs(bz) - 24.0)) * 0.05 if abs(bz) > 20 else 9.0
            return (x * sx, z * sz, slope(x, z), bx * sx, bz * sz, min(by, 10.4), 0.0)
        for sz in (1, -1):
            quarter = {}
            for sx, key in ((1, "low_plus"), (-1, "low_minus")):
                side = [stair(*p, sx, sz) for p in S[key]][::-1]                   # from the notch to the corner
                edge = (38.4 * sx, n * sz, 1.6, 64.0 * sx, (n + 1.2) * sz, 9.05, None)
                corner = [(a * sx, b * sz, c, d * sx, e * sz, f, g) for a, b, c, d, e, f, g in S["low_corner"]]
                ends = [(a * sx, b * sz, c, d * sx, e * sz, f, 0.0) for a, b, c, d, e, f in S["low_end"]]
                quarter[sx] = [edge] + side + corner + ends
            run = quarter[1] + quarter[-1][::-1] if sz > 0 else quarter[-1] + quarter[1][::-1]
            out.append(run)
        mids = []
        for sx, key in ((1, "low_plus_mid"), (-1, "low_minus_mid")):
            half = [(x * sx, z, cy, bx * sx, bz, 9.0, 0.0) for x, z, bx, bz in S[key]]
            run = [(a, -b, c, d, -e, f, g) for a, b, c, d, e, f, g in half] + half[::-1]
            lo = (cx * sx, -n, cy, 64.0 * sx, -(n + 1.2), 9.05, None)
            hi = (cx * sx, n, cy, 64.0 * sx, n + 1.2, 9.05, None)
            run = [lo] + run + [hi]
            mids.append(run if sx > 0 else run[::-1])
        return out, mids

    def _lower(self):
        S, rows = self.S, self.S["rows"]["low"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        ends, mids = self._lower_stations()
        for k, st in enumerate(ends):
            stairs = [i for i, s in enumerate(st) if s[6] is not None]
            holes = {}
            for i in stairs:
                s = st[i]
                if s[6] == 0.0 and abs(s[0]) > 33 and abs(s[1]) < 53:
                    holes[i] = (0.20, 0.42)                                        # the side stairs' openings, a quarter up
                elif abs(s[1]) > 59 and abs(s[0]) < 30:
                    holes[i] = (0.84, 0.99)                                        # the end stairs open onto the concourse at the top

            def blank(i, t, st=st):
                a, b = st[i], st[i + 1]
                xs = sorted((abs(a[0]), abs(b[0])))
                if min(abs(a[1]), abs(b[1])) < 59.0 or not (17.0 < xs[0] and xs[1] < 29.5) or t > 0.215:
                    return None
                lo, hi = 20.6, 27.6                                                # the tunnel between the first two end stairs
                f = sorted(((abs(v) - abs(a[0])) / (abs(b[0]) - abs(a[0]))) for v in (lo, hi))
                return max(0.0, f[0]), min(1.0, f[1])
            self._deck(f"low_end{k}", st, rows, holes=holes, blank=blank)
        for k, st in enumerate(mids):
            mid_holes = {i: (0.02, 0.26) for i, s in enumerate(st) if s[6] is not None}
            self._deck(f"low_mid{k}", st, int(round(rows * 0.8)), holes=mid_holes)
            # the notch: the side walls where the outer sections run on past the recess
            sx = 1 if k == 0 else -1
            for sz in (1, -1):
                z = S["notch"] * sz
                a, b = (38.4 * sx, z), (S["club_x"] * sx, z)
                uv = self.tone("concrete")
                m.quad("ml_tones", (a[0], 0.0, z), (b[0], 0.0, z), (b[0], 3.5, z), (a[0], 2.0, z), uv, uv, uv, uv,
                       facing=lambda p, sz=sz: np.array([0.0, 0.0, -sz]))
                # the white platform at each end of the club's front (behind the outer sections' first rows)
                self._box(m, "white", (40.6 * sx, 1.2, z + 1.0 * sz), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (1.9, 1.2, 1.1))
            # the field club behind the low rail: glass doors under the first row, and the +x side's two white awnings
            front = [(S["club_x"] * sx, -S["notch"]), (S["club_x"] * sx, S["notch"])]
            front = front if sx > 0 else front[::-1]
            self._band_wall(m, "LIGHT_ml_suites", front, 0.0, 1.95, per_m=1 / 16.0, v=(0.98, 0.52))
            led = [(p[0] - 0.25 * sx, p[1]) for p in front]                      # the club's own LED ribbon under the first row
            n_led = [(0.0, 0.97), (1.0, 0.97), (0.0, 0.03), (1.0, 0.03)]
            m.grid("LIGHT_ml_ribbon", [[(p[0], 1.95, p[1]) for p in led], [(p[0], 3.35, p[1]) for p in led]], [n_led[:2], n_led[2:]], facing=toward_field)
            self._band_wall(m, None, front, 3.35, S["club_y"] + 0.75, tone="concrete")
            self._ledge2(m, None, led, front, 3.35, 3.35, up, tone="concrete")
            rail = [(S["barrier"][sx] * sx, p[1]) for p in front]
            self._ledge2(m, None, rail, front, 0.03, 0.03, tone="turf" if sx < 0 else "concrete")
            if sx > 0:
                for z0 in (-19.0, 9.0):
                    a, b = [(39.4, z0), (39.4, z0 + 10.0)], [(43.2, z0), (43.2, z0 + 10.0)]
                    self._ledge2(m, None, a, b, 2.75, 3.25, tone="tent")
                    self._ledge2(m, None, a, b, 2.70, 3.20, down, tone="grey")

    def _field_wall(self):
        """The padded wall: plain club colour all round, the clubs' lettering where the 2026 broadcasts show it."""
        spec = self.wall_layout()
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        H = self.S["wall_y"]
        aw, ah = 512.0, 256.0
        line = self.wall_line
        S = [lp.s for lp in self.loop]
        total = S[-1]
        self.wall_path = (line, S)

        def at(s):
            s %= total
            k = min(max(int(np.searchsorted(S, s, side="right")) - 1, 0), len(S) - 2)
            f = (s - S[k]) / max(S[k + 1] - S[k], 1e-9)
            a, b = line[k], line[k + 1]
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f

        def path_s(x, z):
            best = None
            for k in range(len(line) - 1):
                a, b = np.array(line[k]), np.array(line[k + 1])
                e = b - a
                f = float(np.clip(((x - a[0]) * e[0] + (z - a[1]) * e[1]) / float(e[0] * e[0] + e[1] * e[1]), 0, 1))
                p = a + e * f
                d = math.hypot(p[0] - x, p[1] - z)
                if best is None or d < best[0]:
                    best = (d, S[k] + (S[k + 1] - S[k]) * f)
            return best[1]

        rail_z = spec.get("rail_z", self.S["notch"])                           # how far the low rail before the club reaches

        def height(x, z):
            return self.S["rail_y"] if abs(x) > 38.0 and abs(z) < rail_z - 0.1 else self.S["wall_y"]

        def gap(s0, s1):
            """The wall between two signs: the base cell, or the side cell along the sidelines' middle where a venue has one."""
            turns = [path_s(self.S["barrier"][sx] * sx, rail_z * sz) + t * total for sx in (1, -1) for sz in (1, -1) for t in (0, 1)]
            ks = [s0] + sorted(k for k in turns if "rail_z" in spec and s0 + 0.03 < k < s1 - 0.03) + [s1]
            for a, b in zip(ks, ks[1:]):
                z = abs(at((a + b) / 2)[1])
                panel(a, b, spec["cells"]["side" if "side" in spec["cells"] and rail_z < z < 36.0 else "base"], plain=True)

        def panel(s0, s1, box, mat="ml_wall", plain=False):
            ks = [s0] + sorted(x + t * total for t in (-1, 0, 1) for x in S[:-1] if s0 + 0.03 < x + t * total < s1 - 0.03) + [s1]
            x0, y0, x1, y1 = box
            pts = [at(s) for s in ks]
            mx, mz = at((s0 + s1) / 2)
            H = height(mx, mz)
            us = [((x0 + x1) / 2 if plain else x0 + (x1 - x0) * (s - s0) / (s1 - s0)) / aw for s in ks]
            # the loop runs counter-clockwise from above, so a viewer on the field reads it left to right
            m.grid(mat, [[(p[0], 0.0, p[1]) for p in pts], [(p[0], H, p[1]) for p in pts]],
                   [[(u, y1 / ah) for u in us], [(u, y0 / ah) for u in us]], facing=toward_field)

        items = []
        for cell, (x, z) in spec["signs"]:
            box = spec["cells"][cell]
            c = path_s(x, z)
            w = height(*at(c)) * (box[2] - box[0]) / (box[3] - box[1])
            items.append((c - w / 2, c + w / 2, box, False))
        for x0, x1 in ((20.5, 25.6),):                                        # the tunnels: no wall across their mouths
            for sx in (1, -1):
                for sz in (1, -1):
                    c = sorted((path_s(x0 * sx, 62.7 * sz), path_s(x1 * sx, 61.1 * sz)))
                    items.append((c[0], c[1], None, False))
        items.sort(key=lambda t: t[0])
        self.wall_items = items
        s = items[0][0]
        end = s + total
        for a, b, box, _p in items + [(end, end, None, False)]:
            if a - s > 0.02:
                gap(s, a)
            if box is not None:
                panel(a, b, box)
            s = max(s, b)
        # the play clocks in their white-framed boxes beside the middle sign, on the right as the field sees it
        self.play_clocks = []
        for sz in (1, -1):
            px, pz = at(path_s(-10.2 * sz, 63.45 * sz))
            n = np.array([0.08 * sz, 0.0, -1.0 * sz])
            n = n / math.np_norm(n)
            right = np.cross((0.0, 1.0, 0.0), n)
            c = np.array([px, 1.35, pz]) + n * 0.12
            self._sign(m, "ml_tones", c, right, 2.9, 1.95, self.tone("white") * 2, back="dark", off=0.1)
            self._sign(m, "ml_tones", c + n * 0.03, right, 2.7, 1.75, self.tone("black") * 2, back=None)
            self.play_clocks.append((c, right, n))
        # the coping behind it, up to the first row (the recess has its floor instead)
        low = []
        for k, st in enumerate(self._lower_stations()[0]):
            q = [s_ for s_ in st]
            wall = [at(path_s(s_[0], s_[1])) for s_ in q]
            self._ledge2(m, None, wall, [(s_[0] + (s_[3] - s_[0]) * 0.02, s_[1] + (s_[4] - s_[1]) * 0.02) for s_ in q], H, 1.85, up_toward_field, tone="concrete")
            low.append(q)

    def wall_layout(self):
        spec = json.loads((DATA_DIR / "wall.json").read_text(encoding="utf-8"))
        return spec["stadium"][self.venue]

    def _tunnels(self):
        """The four team and service tunnels in the end stands, each under its black game-day hood."""
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        black, dark = self.tone("black"), self.tone("dark")
        for sx in (1, -1):
            for sz in (1, -1):
                a, b = np.array([20.5 * sx, 0.0, 62.75 * sz]), np.array([25.6 * sx, 0.0, 61.15 * sz])
                back = np.array([2.6 * sx, 0.0, 6.6 * sz])
                h, hb = np.array([0, 3.35, 0]), np.array([0, 3.95, 0])
                n = np.array([-sx * 0.3, 0.0, -sz * 1.0])
                deep = back * 0.45
                m.quad("ml_tones", a + deep, b + deep, b + deep + h, a + deep + h, black, black, black, black, facing=lambda p, n=n: n)
                m.quad("ml_tones", a + h - np.array([0, 0.75, 0]), b + h - np.array([0, 0.75, 0]), b + h, a + h, dark, dark, dark, dark, facing=lambda p, n=n: n)
                m.quad("ml_tones", a + h, b + h, b + back + hb, a + back + hb, black, black, black, black, facing=up)
                for p, other in ((a, b), (b, a)):
                    v = p - other
                    m.quad("ml_tones", p, p + back, p + back + hb, p + h, dark, dark, dark, dark, facing=lambda q, v=v: v)
                    m.quad("ml_tones", p, p + deep, p + deep + h, p + h, dark, dark, dark, dark, facing=lambda q, v=v: -v)

    # -- between the 100 and the 200 level ---------------------------------------------------------------------------------------
    def _side_x(self, key, z, d=0.0):
        q = self.S[key]
        return _side_arc(q["x"], q["R"], z) + d

    def _front_mid(self):
        """The 200 level's front line round the bowl, station by station (one quarter)."""
        S, q, e = self.S, self.S["mid"], self.S["end"]
        out = [(_side_arc(q["x"], q["R"], z), z) for z in (0.0,) + q["z"]] + [q["corner"]]
        out += [(x, _end_arc(e["r"], x)) for x in e["x"][::-1]]
        return out

    def _under_mid(self):
        """What stands behind the 100 level's last row: on the sidelines the loge boxes behind their white wall, under a grey
        roof with MetLife's sheets; round them the open concourse, dark, under the 200 level."""
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        ends, mids = self._lower_stations()
        q = self._front_mid()
        front = self._ring_line(q)
        # the 200 level's underside and the dark concourse behind the rail
        def grow(line, d):
            return [(x * (1 + d / math.hypot(x, z)), z * (1 + d / math.hypot(x, z))) for x, z in line]
        deep = grow(front, 5.0)
        self._ledge2(m, None, front, deep, 15.15, 14.9, down, tone="dark")
        self._band_wall(m, "LIGHT_ml_suites", deep, 9.0, 15.0, per_m=1 / 16.0, v=(0.49, 0.02))
        # the walk behind the last row, and its floor to the dark wall
        for st in ends:
            back = [(s[3], s[4]) for s in st]
            y = [s[5] for s in st]
            self._ledge2(m, None, back, grow(back, 9.5), [v + 0.05 for v in y], [v + 0.05 for v in y], up, tone="dark")
            self._band_wall(m, None, grow(back, 0.35), [v - 0.1 for v in y], [v + 0.85 for v in y], tone="concrete")
        for sx, st in ((1, mids[0]), (-1, mids[1])):
            zs = np.linspace(-19.7, 19.7, 4)
            line = [(float(_side_arc(65.0, 420.0, abs(z))) * sx, float(z)) for z in zs]
            line = line if sx > 0 else line[::-1]
            self._band_wall(m, None, line, 8.6, 10.85, tone="white")
            deepl = [(p[0] + 3.4 * sx, p[1]) for p in line]
            self._ledge2(m, None, line, deepl, 10.85, 10.85, up, tone="dark")
            self._band_wall(m, "LIGHT_ml_suites", deepl, 10.85, 12.4, per_m=1 / 16.0, v=(0.98, 0.52))
            a, b = [(p[0] + 1.2 * sx, p[1]) for p in line], [(p[0] + 7.6 * sx, p[1]) for p in line]
            self._ledge2(m, None, a, b, 12.75, 13.15, up, tone="grey")
            self._ledge2(m, None, a, b, 12.35, 12.6, down, tone="dark")
            self._band_wall(m, None, a, 12.35, 12.75, tone="white")
            for sz in (1, -1):                                                 # the walk beside the boxes, and their end wall
                uv, end_ = self.tone("dark"), self.tone("concrete")
                m.quad("ml_tones", *[(x * sx, 9.0, z * sz) for x, z in ((63.9, 18.6), (76.0, 18.6), (76.0, 26.0), (63.9, 23.0))], uv, uv, uv, uv, facing=up)
                x0, x1, z_ = abs(line[0][0]), abs(line[0][0]) + 8.0, 19.72 * sz
                m.quad("ml_tones", (x0 * sx, 8.9, z_), (x1 * sx, 8.9, z_), (x1 * sx, 12.95, z_), (x0 * sx, 12.6, z_), end_, end_, end_, end_,
                       facing=lambda p, sz=sz: np.array([0.0, 0.0, float(sz)]))
            # the slab of the club boxes behind the ribbon: its beige edge runs the sideline's length, dark over it
            zz = [-74.0, -60.0, -45.0, -30.0, -15.0, 0.0, 15.0, 30.0, 45.0, 60.0, 74.0]
            slab = [(self._side_x("mid", abs(z), 0.4) * sx, z) for z in zz]
            slab = slab if sx > 0 else slab[::-1]
            self._band_wall(m, None, slab, 12.45, 13.75, tone="ledge")
            self._ledge2(m, None, slab, [(p[0] + 4.4 * sx, p[1]) for p in slab], 13.75, 13.75, up, tone="dark")
            self._ledge2(m, None, slab, [(p[0] + 4.4 * sx, p[1]) for p in slab], 12.45, 12.45, down, tone="dark")
            for z in (52.0, -52.0):
                x = self._side_x("mid", 52.0, 0.4) - 0.09
                nz = z / self.S["mid"]["R"]
                self._sign(m, "ml_letters", (x * sx, 13.1, z), (nz * -1.0, 0.0, float(sx)), 4.4, 1.1, self.LETTERS["mark"], back=None)
            # the sheets on the roof read from midfield's side
            for z, cell, w in ((-14.6, "mark", 5.6), (0.0, "stadium", 10.5), (14.6, "mark", 5.6)):
                c = np.array([_side_arc(65.0, 420.0, abs(z)) * sx + 4.4 * sx, 13.05, z])
                self._sign(m, "ml_letters", c, (0.0, 0.0, 1.0 * sx), w, 4.4, self.LETTERS[cell], upv=(sx, 0.0625, 0.0), back=None)

    # -- the 200 level -------------------------------------------------------------------------------------------------------------
    def _mid(self):
        S, q, e = self.S, self.S["mid"], self.S["end"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        d = q["depth"]
        out = []
        for z in (0.0,) + q["z"]:
            x = _side_arc(q["x"], q["R"], z)
            a = math.atan2(z, q["R"])
            out.append((x, z, q["y"], x + d * math.cos(a), z + d * math.sin(a), q["y1"], None if z == 0.0 else 0.0))
        cx, cz = q["corner"]
        back_mitre = (67.6, 82.4)
        side = out + [(cx, cz, q["y"], *back_mitre, 21.9, None)]
        end = [(cx, cz, e["y"], 63.7, 82.9, e["y1"], None)]
        for x in e["x"][::-1]:
            a = math.atan2(x, _end_arc(e["r"], x) + 3.1)
            end.append((x, _end_arc(e["r"], x), e["y"], x + e["depth"] * math.sin(a), _end_arc(e["r"], x) + e["depth"] * math.cos(a), e["y1"], 0.0))
        R = S["rows"]
        for sx in (1, -1):
            run = [(a * sx, b, c, dd * sx, ee, f, g) for a, b, c, dd, ee, f, g in side]
            full = [(a, -b, c, dd, -ee, f, g) for a, b, c, dd, ee, f, g in run[::-1][:-1]] + run
            self._deck(f"mid_side{sx}", full if sx > 0 else full[::-1], R["mid"])
        for sz in (1, -1):
            run = [(a, b * sz, c, dd, ee * sz, f, g) for a, b, c, dd, ee, f, g in end]
            full = run + [(-a, b, c, -dd, ee, f, g) for a, b, c, dd, ee, f, g in run[::-1][1:]]
            self._deck(f"mid_end{sz}", full if sz > 0 else full[::-1], R["end"])
        # the front: the 360 degree LED ribbon under a plain rail
        front = self._ring_line(self._front_mid())
        inner = [(x * (1 - 0.25 / math.hypot(x, z)), z * (1 - 0.25 / math.hypot(x, z))) for x, z in front]
        s = self._run(inner)
        tiles = max(1, round(s[-1] / 40.0))
        us = [x / s[-1] * tiles for x in s]
        m.grid("LIGHT_ml_ribbon", [[(p[0], 15.45, p[1]) for p in inner], [(p[0], 16.7, p[1]) for p in inner]],
               [[(u, 0.98) for u in us], [(u, 0.02) for u in us]], facing=toward_field)
        self._band_wall(m, None, inner, 16.7, 17.35, tone="grey")
        self._band_wall(m, None, inner, 15.1, 15.45, tone="dark")
        self._ledge2(m, None, inner, front, 17.35, 17.35, up, tone="grey")

    def _suites(self):
        """The two rows of suites over the sidelines' 200 level, each behind its own ledge of seats, under the 300 level."""
        q, u = self.S["mid"], self.S["up"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        zs = [-79.0, -66.0, -50.0, -33.0, -16.5, 0.0, 16.5, 33.0, 50.0, 66.0, 79.0]
        for sx in (1, -1):
            def line(d, zz=zs):
                out = [(_side_arc(q["x"], q["R"], abs(z)) * sx + d * sx, z) for z in zz]
                return out if sx > 0 else out[::-1]
            # over the last row an open glazed walk, then two slabs with beige edges: seats and people on the lower one, the
            # mullioned glass of the upper row close behind its edge (heights off a 2022 sideline photo, solved to 4 px)
            self._band_wall(m, "LIGHT_ml_suites", line(13.0), 22.0, 25.0, per_m=1 / 16.0, v=(0.98, 0.52))
            self._band_wall(m, None, line(12.0), 25.0, 25.75, tone="ledge")
            self._ledge2(m, None, line(12.0), line(13.0), 25.0, 25.0, down, tone="dark")
            self._ledge2(m, None, line(12.0), line(15.8), 25.75, 26.4, up, tone="dark")
            self._band_wall(m, "LIGHT_ml_suites", line(15.8), 26.2, 29.2, per_m=1 / 16.0, v=(0.98, 0.52))
            self._band_wall(m, None, line(12.5), 29.1, 29.7, tone="ledge")
            self._ledge2(m, None, line(12.5), line(15.8), 29.1, 29.1, down, tone="dark")
            self._ledge2(m, None, line(12.5), line(13.6), 29.7, 29.7, up, tone="grey")
            self._band_wall(m, "LIGHT_ml_suites", line(13.6), 29.7, 32.4, per_m=1 / 16.0, v=(0.98, 0.52))
            for k in range(len(zs) - 1):                                      # people in the lower row
                a, b = line(12.5)[k], line(12.5)[k + 1]
                e = np.array([b[0] - a[0], b[1] - a[1]]) * 0.03
                a, b = (a[0] + e[0], a[1] + e[1]), (b[0] - e[0], b[1] - e[1])
                bot, top = [(p[0], 25.85, p[1]) for p in (a, b)], [(p[0] + 0.5 * sx, 27.4, p[1]) for p in (a, b)]
                quarter = (0.25, 0.75, 0.0, 0.5)[k % 4]
                vs = crowd_band_v(bot, top, 0.83 * k + sx)
                uu = [crowd_u(quarter, b_, t_) for b_, t_ in zip(bot, top)]
                m.grid("crowd", [bot, top], [[(u_[0], v) for u_, v in zip(uu, vs)], [(u_[1], v) for u_, v in zip(uu, vs)]], facing=toward_field)
            # the plain wall that closes the suites' ends behind the boards
            for z in (1, -1):
                L = [(68.2 * sx, 78.6 * z), (73.9 * sx, 79.0 * z), (73.0 * sx, 86.5 * z), (69.0 * sx, 92.0 * z)]
                self._band_wall(m, None, L, 21.8, 32.6, tone="grey")

    def _end_block(self):
        """The end stands' second part: the walk behind the 200 level's rows, the wall with its two openings and the five
        sections between the boards, in the shade of the 300 level."""
        S, e, b = self.S, self.S["end"], self.S["block"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        for sz in (1, -1):
            xs = [55.0, 45.3, 34.7, 23.4, 11.8, 0.0, -11.8, -23.4, -34.7, -45.3, -55.0]
            polar = lambda r, x, ref: (r * x / ref, (-3.1 + r * math.sqrt(max(0.0, 1 - (x / ref) * (x / ref)))) * sz)   # noqa: E731
            r0, r1 = e["r"] + e["depth"], b["r"]
            A, B, C = [polar(r0, x, e["r"]) for x in xs], [polar(r1, x, e["r"]) for x in xs], [polar(r1 + 12.6, x, e["r"]) for x in xs]
            if sz < 0:
                A, B, C = A[::-1], B[::-1], C[::-1]
            self._ledge2(m, None, A, B, e["y1"], e["y1"], up, tone="concrete")
            self._band_wall(m, None, A, e["y1"] - 0.1, e["y1"] + 0.95, tone="concrete")
            self._band_wall(m, None, B, e["y1"], b["y"] + 0.9, tone="concrete")
            self._band_wall(m, "LIGHT_ml_suites", C, e["y1"], 33.0, per_m=1 / 16.0, v=(0.49, 0.02))
            self._ledge2(m, None, B, C, b["y"], b["y"], up, tone="dark")
            st = []
            for x in b["x"][::-1] + tuple(-v for v in b["x"]):
                a = math.asin(x / b["r"])
                rb = b["r"] + b["depth"]
                st.append((b["r"] * math.sin(a), (-3.1 + b["r"] * math.cos(a)) * sz, b["y"], rb * math.sin(a), (-3.1 + rb * math.cos(a)) * sz, b["y1"], 0.0))
            self._deck(f"block{sz}", st if sz > 0 else st[::-1], S["rows"]["block"])
            black = self.tone("black")
            for x in (13.4, -13.4):                                       # the two openings in the wall under it
                c = np.array([x, e["y1"] + 1.15, _end_arc(b["r"], x) * sz - 0.08 * sz])
                t = np.array([1.7, 0.0, 0.0])
                h = np.array([0.0, 1.1, 0.0])
                m.quad("ml_tones", c - t - h, c + t - h, c + t + h, c - t + h, black, black, black, black, facing=toward_field)

    # -- the 300 level --------------------------------------------------------------------------------------------------------------
    def _upper_quarter(self):
        u = self.S["up"]
        out = []
        for z in u["z"]:
            x = _side_arc(u["x"], u["R"], z)
            a = math.atan2(z, u["R"])
            out.append((x, z, u["y"], x + u["depth"] * math.cos(a), z + u["depth"] * math.sin(a), u["y1"], 0.0))
        cx, cz = u["corner"]
        out.append((cx, cz, u["y"], 88.4, 94.6, u["y1"], 0.0))
        for x in u["ends"][::-1]:
            a = math.asin(x / u["r"])
            rb = u["r"] + u["depth"]
            out.append((x, _end_arc(u["r"], x), u["y"], rb * math.sin(a), -3.1 + rb * math.cos(a), u["y1"], 0.0))
        return out

    def _upper(self):
        S, u = self.S, self.S["up"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        ring = self._round(self._upper_quarter())
        wall = self.back_line()
        for i, s in enumerate(ring):                                             # the last row stands against the back wall, all round
            d = np.array([s[3] - s[0], s[4] - s[1]])
            hit = []
            for a, b in zip(wall[:-1], wall[1:]):
                e = np.array(b) - np.array(a)
                den = d[1] * e[0] - d[0] * e[1]
                if abs(den) < 1e-9:
                    continue
                v = np.array(a) - np.array(s[:2])
                t, f = (v[1] * e[0] - v[0] * e[1]) / den, (d[0] * v[1] - d[1] * v[0]) / den
                if t > 0 and -1e-6 <= f <= 1 + 1e-6:
                    hit.append(t)
            q_ = np.array(s[:2]) + d * (min(hit) - 0.8 / math.hypot(*d))
            ring[i] = (*s[:3], float(q_[0]), float(q_[1]), u["y1"], s[6])
        flat = []                                                                # the twisted corner sections in narrower pieces
        for s0, s1 in zip(ring[:-1], ring[1:]):
            flat.append(s0)
            wide = math.dist(s0[3:5], s1[3:5]) / math.dist(s0[:2], s1[:2])
            n = 3 if wide > 1.8 else 1
            flat += [(*[p + (q_ - p) * k / n for p, q_ in zip(s0[:6], s1[:6])], None) for k in range(1, n)]
        ring = flat + [ring[-1]]
        holes = {}
        for i, s in enumerate(ring[:-1]):
            if abs(s[0]) > 70.0 and abs(s[1]) < 78.0:
                holes[i] = (0.325, 0.48)                                    # sidelines: five rows up, off the cross walk
            elif abs(s[0]) < 60.0:
                holes[i] = (0.05, 0.20)                                    # ends: straight behind the parapet
        self._deck("up", ring, S["rows"]["up"], holes=holes, walks=[(0.285, 0.325)])
        front = [(s[0], s[1]) for s in ring]
        inner = [(x * (1 - 0.3 / math.hypot(x, z)), z * (1 - 0.3 / math.hypot(x, z))) for x, z in front]
        self._band_wall(m, None, inner, 31.7, S["parapet"], tone="ledge")
        self._ledge2(m, None, inner, front, S["parapet"], S["parapet"], up, tone="ledge")
        self._band_wall(m, None, front, u["y"], S["parapet"], facing=lambda p: -toward_field(p), tone="grey")
        deep = [(x * (1 + 9.5 / math.hypot(x, z)), z * (1 + 9.5 / math.hypot(x, z))) for x, z in front]
        self._ledge2(m, None, inner, deep, 31.7, 32.4, down, tone="dark")
        # the parapet over the last row, the walk behind it and the beige wall that carries the canopy
        back = [(s[3], s[4]) for s in ring]
        foot = []                                                                # the walk's outer edge, at each station
        for s in ring:
            k = 0.85 / math.hypot(s[3] - s[0], s[4] - s[1])
            foot.append((s[3] + (s[3] - s[0]) * k, s[4] + (s[4] - s[1]) * k))
        self._ledge2(m, None, back, foot, u["y1"] - 0.1, u["y1"] - 0.1, up, tone="concrete")
        b = S["back"]
        self._band_wall(m, None, wall, u["y1"] - 0.1, b["y1"], tone="beige")
        outer = [(x * (1 + 0.5 / math.hypot(x, z)), z * (1 + 0.5 / math.hypot(x, z))) for x, z in wall]
        self._ledge2(m, None, wall, outer, b["y1"], b["y1"], up, tone="beige")
        self._band_wall(m, None, outer, b["y0"], b["y1"], facing=lambda p: -toward_field(p), tone="beige")

    def back_line(self):
        """The beige back wall's plan line, one point for each of the 300 level's stations."""
        b, u = self.S["back"], self.S["up"]
        q = [(_side_arc(b["x"], b["R"], z), z * 1.02) for z in u["z"]] + [b["corner"]]
        for x in u["ends"][::-1]:
            a = math.asin(x / u["r"])
            q.append((b["r"] * math.sin(a), -3.1 + (b["r"] + 1.2) * math.cos(a)))
        return self._ring_line(q)

    # -- fascia signs -----------------------------------------------------------------------------------------------------------------
    #: the strips over the boards by (end, side)
    HEADERS = {(1, 1): "moodys", (1, -1): "amex", (-1, 1): "verizon", (-1, -1): "hcltech"}

    def plate_cell(self, i):
        """The cell of ``ml_signs`` (256 x 256): 128 x 16 texels a plate for the Jets, 64 x 19 for the Giants."""
        cols, rows = (2, 16) if self.venue == "s19" else (4, 19)
        u0, v0 = (i % cols) / cols, (i // cols) * rows
        return u0, (v0 + 0.3) / 256.0, u0 + 1.0 / cols, (v0 + rows - 0.3) / 256.0

    def _plates(self):
        """The home club's Ring of Honor on the sidelines' 300 level fascia, plates at their cell's own aspect: the Jets' white
        ones by section, the Giants' blue ones evenly along the whole side (the broadcast of week 11, 2026)."""
        u = self.S["up"]
        m = self.meshes.setdefault("ml_bowl", Mesh("ml_bowl"))
        n = self.roh_count
        aspect = 8.0 if self.venue == "s19" else 64 / 19
        far = n - n // 2
        zs = [-z for z in u["z"][:0:-1]] + list(u["z"])                      # the stairs along a sideline: twelve sections
        for sx, first, count in ((-1, 0, far), (1, far, n - far)):
            each, spare = divmod(count, len(zs) - 1)                              # plates a section, the spare ones round midfield
            extra = sorted(range(len(zs) - 1), key=lambda j: abs(j - (len(zs) - 2) / 2))[:spare]
            slots = []
            for j, (z0, z1) in enumerate(zip(zs[:-1], zs[1:])):
                a, b = (np.array([(_side_arc(u["x"], u["R"], abs(z)) - 0.38) * sx, 32.78, z]) for z in (z0, z1))
                parts = max(1, each) + (each > 0 and j in extra)
                slots += [(a + (b - a) * i / parts, a + (b - a) * (i + 1) / parts) for i in range(parts)]
            if self.venue == "s18":
                ends = [zs[0] + (zs[-1] - zs[0]) * i / count for i in range(count + 1)]
                wall = [_side_arc(u["x"], u["R"], abs(z)) for z in zs]       # the fascia runs straight from stairs to stairs
                at = [np.array([(np.interp(z, zs, wall) - 0.38) * sx, 32.78, z]) for z in ends]
                slots = list(zip(at[:-1], at[1:]))
            slots.sort(key=lambda ab: (ab[0][2] + ab[1][2]) * sx)                # read left to right from the field
            skip = max(0, (len(slots) - count) // 2)
            for k, (a, b) in enumerate(slots[skip:skip + count]):
                L = math.dist(tuple(a), tuple(b))
                h = min(1.72, L * 0.93 / aspect)
                right = (b - a) * sx / L
                self._sign(m, "ml_signs", (a + b) / 2, right, h * aspect, h, self.plate_cell(first + k), back=None)

    def _boards(self, loop=None, secs=None):
        """The four boards in the gaps between the end blocks and the corners: the live picture on the inner side, the game's
        own score and clocks on the outer side as the 2026 broadcasts show them."""
        q = self.S["board"]
        m = self.meshes.setdefault("ml_boards", Mesh("ml_boards"))
        self.board_quads, self.board_frames = [], []
        upv = np.array([0.0, 1.0, 0.0])
        H, W = 9.1, q["w"]
        for zs in (1, -1):
            for xs in (1, -1):
                o, i = np.array([q["out"][0] * xs, 0.0, q["out"][1] * zs]), np.array([q["in"][0] * xs, 0.0, q["in"][1] * zs])
                c = (o + i) / 2
                left, right = (o, i) if xs * zs > 0 else (i, o)            # as seen from the field
                t = (right - left) / math.np_norm(right - left)
                n = np.cross(upv, t)
                if math.np_dot(n, c) < 0:
                    n = -n
                y0, y1 = q["y"], q["y"] + H
                left, right = c - t * W / 2, c + t * W / 2
                panel_left = abs(left[0]) > abs(right[0])
                if panel_left:
                    p0, p1, v0, v1 = left, left + t * self.PANEL_W, left + t * self.PANEL_W, right
                else:
                    v0, v1, p0, p1 = left, right - t * self.PANEL_W, right - t * self.PANEL_W, right
                rows = 640.0 * H / float(math.np_norm(v1 - v0))
                vt = (448.0 - rows) / 2.0 / 512.0
                vb = vt + rows / 512.0
                face = -n * 0.1
                quad = lambda a0, a1: (a0 + upv * y0 + face, a1 + upv * y0 + face, a1 + upv * y1 + face, a0 + upv * y1 + face)   # noqa: E731
                va, vb_, vc, vd = quad(v0, v1)
                m.quad("jumbo_tron", va, vb_, vc, vd, (0, vb), (self.FEED_U, vb), (self.FEED_U, vt), (0, vt), facing=lambda p, n=n: -n)
                m.quad("LIGHT_ml_board_panel", *quad(p0, p1), (0, 1), (1, 1), (1, 0), (0, 0), facing=lambda p, n=n: -n)
                self._box(m, "black", c + upv * (y0 + y1) / 2 + n * 0.7, (t, (0, 1, 0), n), (W / 2 + 0.35, H / 2 + 0.35, 0.7))
                # the sponsor strip on the 300 level's parapet over it: the partner's colour the board's whole length
                hc = c + upv * (y1 + 1.25) - n * 0.15
                cell = self.HEADERS[(zs, xs)]
                self._sign(m, "ml_sponsors", hc, t, W, 1.7, self.sponsor_plain(cell), back="grey", off=0.6)
                self._sign(m, "ml_sponsors", hc - n * 0.05, t, 13.6, 1.7, self.sponsor_cell(cell), back=None)
                # the corner's concrete wall runs on under the board's outer end, up to the end block
                e_out, tin = (left, t) if panel_left else (right, -t)
                a, b = e_out - tin * 2.2 + n * 1.45, e_out + tin * 6.5 + n * 1.45
                uv = self.tone("concrete")
                m.quad("ml_tones", a + upv * 17.5, b + upv * 17.5, b + upv * 24.6, a + upv * 24.6, uv, uv, uv, uv, facing=lambda p, n=n: -n)
                self.board_quads.append((va, vb_, vc, vd))
                self.board_frames.append(dict(centre=c, t=t, n=n, y0=y0, xs=xs, zs=zs, panel_top_left=p0 + upv * y1 + face))
                self.markers.setdefault("jumbo", []).append(tuple(c + upv * (y0 + y1) / 2 - n * 0.5))

    #: the partners' cells of the ``ml_sponsors`` picture (256 x 256, each 256 x 32)
    SPONSORS = ("moodys", "amex", "verizon", "hcltech", "metlife", "budlight", "spare_a", "spare_b")

    @classmethod
    def sponsor_cell(cls, name):
        k = cls.SPONSORS.index(name)
        return 0.0, (k * 32 + 0.5) / 256.0, 1.0, (k * 32 + 31.5) / 256.0

    @classmethod
    def sponsor_plain(cls, name):
        """The cell's own ground colour, from its left edge."""
        k = cls.SPONSORS.index(name)
        return 1.5 / 256, (k * 32 + 14) / 256.0, 2.5 / 256, (k * 32 + 18) / 256.0

    # -- the canopy --------------------------------------------------------------------------------------------------------------------
    def _seams(self):
        """[(inner point, outer point, wall point)] of a quarter's canopy seams: the sideline's, then the end's from the corner."""
        S, c = self.S, self.S["canopy"]
        side = []
        for z in S["seam_side"]:
            xi, xo = _side_arc(c["in_x"], c["in_R"], z), _side_arc(c["out_x"], c["out_R"], z * 1.03)
            side.append(((xi, z), (xo, z * 1.03)))
        end = []
        for x in S["seam_end"][::-1]:
            zi = math.sqrt(c["in_r"] * c["in_r"] - x * x) if x else c["in_r"]
            xo = x * 1.045
            end.append(((x, zi - 0.6), (xo, math.sqrt(c["out_r"] * c["out_r"] - xo * xo) - 0.6)))
        return side, end

    def _canopy(self):
        """The ring of solar panels over the 300 level's last rows: 11 framed bays a side, an open bay and a big mitred steel
        frame in every corner, raking outriggers at every seam, the lighting along the inner edge."""
        c = self.S["canopy"]
        m = self.meshes.setdefault("ml_ring", Mesh("ml_ring"))
        side, end = self._seams()
        yi, yo = c["in_y"], c["out_y"]
        self.ring_lights = []
        P3 = lambda p, y: np.array([p[0], y, p[1]], float)                     # noqa: E731
        corner_in, corner_out = c["tip"], c["tip_out"]
        for sx in (1, -1):
            for sz in (1, -1):
                f = lambda p: (p[0] * sx, p[1] * sz)                            # noqa: E731
                line_in = [f(a) for a, _ in side] + [f(corner_in)] + [f(a) for a, _ in end]
                line_out = [f(b) for _, b in side] + [f(corner_out)] + [f(b) for _, b in end]
                k0 = len(side)
                bays = [(k, k + 1) for k in range(k0 - 1)] + [(k, k + 1) for k in range(k0 + 1, len(line_in) - 1)]
                if sz > 0:                                                       # the bay across the sideline's middle
                    bays.append((0, None))
                if sx > 0:                                                       # and across the end's
                    bays.append((len(line_in) - 1, None))
                for a, b in bays:
                    i0, o0 = line_in[a], line_out[a]
                    if b is None:
                        i1, o1 = ((i0[0], -i0[1]), (o0[0], -o0[1])) if a == 0 else ((-i0[0], i0[1]), (-o0[0], o0[1]))
                    else:
                        i1, o1 = line_in[b], line_out[b]
                    e = np.array([i1[0] - i0[0], i1[1] - i0[1]])
                    e = e / math.hypot(*e) * 0.45                                   # the gap at the seams
                    A, B = P3((i0[0] + e[0], i0[1] + e[1]), yi), P3((i1[0] - e[0], i1[1] - e[1]), yi)
                    C, D = P3((o1[0] - e[0], o1[1] - e[1]), yo), P3((o0[0] + e[0], o0[1] + e[1]), yo)
                    m.quad("ml_ring_panel", D, C, B, A, (0, 1), (1, 1), (1, 0), (0, 0), facing=up)
                    drop = np.array([0.0, 0.35, 0.0])
                    m.quad("ml_ring_under", D - drop, C - drop, B - drop, A - drop, (0, 1), (1, 1), (1, 0), (0, 0), facing=down)
                    mid = (A + B) / 2
                    inward = -np.array([mid[0], 0, mid[2]]) / math.hypot(mid[0], mid[2])
                    # the lighting under the inner edge and the coloured line above it
                    lo = np.array([0.0, 0.55, 0.0])
                    m.quad("LIGHT_ml_ringled", A - lo, B - lo, B, A, (0, 1), (4, 1), (4, 0), (0, 0), facing=lambda p, w=inward: w)
                    h0, h1 = np.array([0.0, 4.6, 0.0]) - inward * 0.1, np.array([0.0, 0.5, 0.0]) - inward * 0.1
                    flip = (B[0] - A[0]) * inward[2] - (B[2] - A[2]) * inward[0] < 0            # the lamps read either way round
                    L0, L1 = (A, B) if flip else (B, A)
                    m.quad("LIGHT_ml_lights", L0 - h0, L1 - h0, L1 - h1, L0 - h1, (0, 0.98), (1, 0.98), (1, 0.02), (0, 0.02), facing=lambda p, w=inward: w)
                    self.ring_lights.append(tuple(mid - np.array([0.0, 1.0, 0.0]) + inward * 0.3))
                # the steel: the inner and outer rims (they run on through the corner's frame) and the seams' outriggers
                self._tube(m, [P3(p, yi - 0.25) for p in line_in], 0.32)
                self._tube(m, [P3(p, yo - 0.3) for p in line_out], 0.3)
                for k, (i, o) in enumerate(zip(line_in, line_out)):
                    r = math.hypot(*o)
                    foot = P3((o[0] * (1 - 0.6 / r), o[1] * (1 - 0.6 / r)), 47.4)
                    self._tube(m, [foot, P3(o, yo - 0.2)], 0.38)
                    self._tube(m, [foot + np.array([0, 1.2, 0]), P3(i, yi - 0.4)], 0.3)
                    if k == k0:
                        self._tube(m, [P3(i, yi - 0.3), P3(o, yo - 0.3)], 0.36)
                # the outer legs down to the roof deck
                for o in line_out:
                    r = math.hypot(*o)
                    a = P3((o[0] * (1 + 4.6 / r), o[1] * (1 + 4.6 / r)), 44.2)
                    self._tube(m, [a, P3(o, 51.6)], 0.26)

    # -- lettering -----------------------------------------------------------------------------------------------------------------------
    #: cells of ``ml_letters`` (512 x 128): the outside wordmark, MetLife's name alone and the mark with its name
    LETTERS = {"stadium": (0.0, 0.0, 1.0, 0.5), "metlife": (0.0, 0.5, 0.5, 1.0), "mark": (0.5, 0.5, 1.0, 1.0)}

    def _letters(self, m, cell, c, right, w, h):
        """Open channel letters that only their front shows. The game draws every stadium surface from both sides (its
        loader, 0x9989c, clears the culling bits), so a card that draws no colour but fills the depth buffer stands half
        a metre behind each set: whoever looks from behind sees the sky where the reversed letters would be."""
        r = np.asarray(right, float)
        u = np.array([0.0, 1.0, 0.0])
        n = np.cross(r, u)
        c = np.asarray(c, float)

        def quad(mat, w, h, o, uv, move=0.0, light=None):
            since = len(m.P)
            q = [c + n * o + r * (i * w / 2 + move) + u * (j * h / 2 - move) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            u0, v0, u1, v1 = uv
            m.quad(mat, *q, (u0, v1), (u1, v1), (u1, v0), (u0, v0), facing=lambda p, n=n: n)
            if light is not None:
                for k in range(since, len(m.P)):
                    self.shade_of(m)[k] = light
        quad("ml_letters_mask", w + 2.4, h + 1.2, -0.5, (0.0, 0.0, 1.0, 1.0))
        if cell == "metlife":                    # white letters over the white tents: their deep sides show dark in the photos
            self._late.append(lambda: quad("ml_letters", w, h, -0.3, self.LETTERS[cell], 0.28, 0.38))
        self._late.append(lambda: quad("ml_letters", w, h, 0.0, self.LETTERS[cell]))

    def _signs(self, loop=None, secs=None):
        m = self.meshes.setdefault("ml_signs", Mesh("ml_signs"))
        self._late = []                                          # the letters draw after every mask
        for sx in (1, -1):
            # over the sidelines, facing the field, and on the canopy's outer edge, facing the lots
            self._letters(m, "stadium", (94.6 * sx, 53.3, 0.0), (0.0, 0.0, float(sx)), 32.0, 4.0)
            self._letters(m, "stadium", (104.6 * sx, 52.4, 0.0), (0.0, 0.0, -float(sx)), 46.0, 46.0 / 8.0)
        for sz in (1, -1):
            self._letters(m, "metlife", (0.0, 50.8, 131.6 * sz), (float(sz), 0.0, 0.0), 32.0, 8.0)
        for f in self._late:
            f()
        for sz in (1, -1):
            # MetLife's mark hung under the 300 level between the boards (December 2026 broadcast)
            z = _end_arc(self.S["up"]["r"] - 1.3, 9.0) * sz
            self._sign(m, "ml_letters", (0.0, 31.6, z), (-float(sz), 0.0, 0.0), 20.8, 5.2, self.LETTERS["mark"], back=None)

    # -- outside ---------------------------------------------------------------------------------------------------------------------------
    #: the openings in the louvres: (side, from, to, top); the end ones by |x|, the sideline ones by |z|
    PORTAL_SIDE, PORTAL_END = 21.6, (43.5, 87.0)

    def _outline(self):
        """The OpenStreetMap outline from the +x axis counter-clockwise, with a point at every opening's edge."""
        poly = np.array(footprint()["outline"])
        pts = [(float(c), float(a)) for a, c in poly]
        if math.dist(pts[0], pts[-1]) < 0.05:
            pts = pts[:-1]
        pts.sort(key=lambda p: math.atan2(p[1], p[0]) % (2 * math.pi))
        # drop points closer than two metres to the last
        keep = [pts[0]]
        for p in pts[1:]:
            if math.dist(p, keep[-1]) > 2.5:
                keep.append(p)
        pts = keep + [keep[0]]
        out = []
        cuts = [("z", v, None) for v in (self.PORTAL_SIDE, -self.PORTAL_SIDE)] + [("x", v, None) for x in self.PORTAL_END for v in (x, -x)]
        cuts += [("t", v, None) for v in (38.0, -38.0)]
        for a, b in zip(pts[:-1], pts[1:]):
            out.append(a)
            hits = []
            for kind, v, _ in cuts:
                k = 1 if kind == "z" else 0
                if kind == "z" and abs(a[0]) < 100 or kind != "z" and min(abs(a[1]), abs(b[1])) < 98:
                    continue
                if (a[k] - v) * (b[k] - v) < 0:
                    f = (v - a[k]) / (b[k] - a[k])
                    hits.append((f, (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)))
            out += [p for f, p in sorted(hits) if 0.02 < f < 0.98]
        out.append(out[0])
        return out

    @staticmethod
    def shade_of(m):
        """The mesh's own light: {vertex: factor}, on top of the material's (build_scene multiplies it in)."""
        if not hasattr(m, "shade"):
            m.shade = {}
        return m.shade

    def _split_by_angle(self, name, parts):
        """As the base class does, with the vertices' own light carried along."""
        shade = getattr(self.meshes.get(name), "shade", {})
        by = {}
        if shade:
            src = self.meshes[name]
            by = {(src.P[i], src.UV[i]): f for i, f in shade.items()}
        super()._split_by_angle(name, parts)
        if by:
            for m in self.meshes.values():
                if m.name.startswith(name):
                    hit = {i: by[k] for i, k in enumerate(zip(m.P, m.UV)) if k in by}
                    if hit:
                        m.shade = hit

    def _facade(self, loop=None, secs=None, parts=8):
        q = self.S["facade"]
        m = self.meshes.setdefault("ml_facade", Mesh("ml_facade"))
        ring = self._outline()
        s = self._run(ring)
        self.facade_ring = list(zip([np.array(p) for p in ring], s))
        out = lambda p: -toward_field(p)                                        # noqa: E731

        def shade(m, mat, f, since):
            for i in {i for st in m.groups.get(mat, ()) for i in st if i >= since}:
                self.shade_of(m)[i] = f(m.P[i])
        g, top = q["ground"], q["top"]
        per, tall = 1 / 32.0, top - q["louvre"]

        def inset(p, d):
            r = math.hypot(*p)
            return p[0] * (1 - d / r), p[1] * (1 - d / r)

        def portal(a, b):
            mx, mz = abs(a[0] + b[0]) / 2, abs(a[1] + b[1]) / 2
            if mz < self.PORTAL_SIDE and mx > 100:
                return 23.5
            if self.PORTAL_END[0] < mx < self.PORTAL_END[1] and mz > 98:
                return 19.8
            return None
        runs = []                                                               # consecutive pieces with the same foot
        for k in range(len(ring) - 1):
            p = portal(ring[k], ring[k + 1])
            if runs and runs[-1][0] == p:
                runs[-1][1].append(k + 1)
            else:
                runs.append((p, [k, k + 1]))
        for p, ids in runs:
            line, us = [ring[i] for i in ids], [s[i] * per for i in ids]
            since = len(m.P)
            foot = p or q["louvre"]
            m.grid("ml_louvre", [[(x, foot, z) for x, z in line], [(x, top, z) for x, z in line]],
                   [[(u, (top - foot) / tall) for u in us], [(u, 0.0) for u in us]], facing=out)
            if p:                                                               # deeper shade over the openings
                shade(m, "ml_louvre", lambda P, foot=foot: 0.86 if P[1] < foot + 0.1 else 1.0, since)
            deep = [inset(x, 7.0 if p else 2.2) for x in line]
            self._ledge2(m, None, line, deep, foot, foot, down, tone="dark")
            if not p:
                m.grid("ml_base", [[(x, g, z) for x, z in deep], [(x, foot, z) for x, z in deep]],
                       [[(s[i] / 12.0, 1.0) for i in ids], [(s[i] / 12.0, 0.0) for i in ids]], facing=out)
                continue
            # an opening: the glass wall behind it, the lit floor edge across it and its limestone side walls
            m.grid("LIGHT_ml_glass", [[(x, g, z) for x, z in deep], [(x, foot, z) for x, z in deep]],
                   [[(s[i] / 16.0, 1.0) for i in ids], [(s[i] / 16.0, 0.0) for i in ids]], facing=out)
            beam = [inset(x, 1.6) for x in line]
            y = 20.0 if p > 22 else 11.6
            self._band_wall(m, None, beam, y - 0.55, y + 0.55, facing=out, tone="white")
            self._ledge2(m, None, beam, deep, y + 0.55, y + 0.55, up, tone="concrete")
            self._ledge2(m, None, beam, deep, y - 0.55, y - 0.55, down, tone="grey")
            for i, j in ((0, 1), (-1, -2)):
                a, b = line[i], deep[i]
                v = np.array([line[j][0] - line[i][0], 0.0, line[j][1] - line[i][1]])
                uv = self.tone("stone")
                m.quad("ml_tones", (a[0], g, a[1]), (b[0], g, b[1]), (b[0], foot, b[1]), (a[0], foot, a[1]), uv, uv, uv, uv, facing=lambda p_, v=v: v)
        # the long shadow gaps in the louvres over the end openings, and the glazed strips over the gate openings
        for p, ids in runs:
            if not p:
                continue
            line = [ring[i] for i in ids]
            r = [(x * (1 + 0.12 / math.hypot(x, z)), z * (1 + 0.12 / math.hypot(x, z))) for x, z in line]
            for y0, y1, tone in (((25.2, 28.4, "glass"),) if p > 22 else ((22.2, 22.65, "dark"), (26.2, 26.65, "dark"), (32.6, 33.05, "dark"))):
                self._band_wall(m, None, r, y0, y1, facing=out, tone=tone)
        self._roof_deck(m, ring, s)

    def _roof_deck(self, m, ring, s):
        """The dark roof between the beige wall and the louvres with its white plant, and the white tents over the ends."""
        q, b = self.S["facade"], self.S["back"]
        wall = self.back_line()
        w = np.array(wall)
        ang = math.np_arctan2(w[:, 1], w[:, 0])

        def at(p):
            """The back wall's point in the direction of ``p``."""
            a = math.atan2(p[1], p[0])
            i = int(np.argmin(np.abs(((ang - a + math.pi) % (2 * math.pi)) - math.pi)))
            for j in (i, i - 1):
                j %= len(wall) - 1
                p0, p1 = w[j], w[j + 1]
                d = np.array([math.cos(a), math.sin(a)])
                e = p1 - p0
                den = d[0] * -e[1] + d[1] * e[0]
                if abs(den) < 1e-9:
                    continue
                r = (p0[1] * e[0] - p0[0] * e[1]) / den
                f = (d[0] * p0[1] - d[1] * p0[0]) / den
                if -0.01 <= f <= 1.01:
                    return float(d[0] * r), float(d[1] * r)
            return tuple(float(v) for v in w[i])
        inner = [at(p) for p in ring]
        rim = [(x * (1 - 0.7 / math.hypot(x, z)), z * (1 - 0.7 / math.hypot(x, z))) for x, z in ring]
        y = q["top"] - 0.9
        self._ledge2(m, None, inner, rim, y - 0.3, y, up, tone="roof")
        self._band_wall(m, None, rim, y, q["top"], tone="grey")
        self._ledge2(m, None, rim, ring, q["top"], q["top"], up, tone="steel")
        # the plant on it (2022 and 2026 drone frames): rows of small silver units with fan tops, two each side of every
        # corner and short ones along the sides; ``ml_plant`` shows 16 m of such a row, its front over its top
        rnd = [0.13, 0.71, 0.42, 0.88, 0.27, 0.59, 0.95, 0.34, 0.66, 0.08]

        def plant(a, share, half, u0):
            d = np.array([math.cos(a), math.sin(a)])
            ro = min(math.hypot(*x) for x in ring if abs(((math.atan2(x[1], x[0]) - a + math.pi) % (2 * math.pi)) - math.pi) < 0.12)
            r0 = math.hypot(*at(d))
            if ro - r0 < 7.0:
                return
            c = d * (r0 + 2.2 + (ro - r0 - 4.2) * share)
            C, T, D = np.array([c[0], y, c[1]]), np.array([-d[1], 0.0, d[0]]) * half[0], np.array([d[0], 0.0, d[1]]) * half[2]
            up_, u1 = np.array([0.0, 2 * half[1], 0.0]), u0 + half[0] / 8.0
            for w in (1, -1):
                p0, p1 = C + D * w - T, C + D * w + T
                m.quad("ml_plant", p0, p1, p1 + up_, p0 + up_, (u0, 0.48), (u1, 0.48), (u1, 0.02), (u0, 0.02), facing=lambda p, w=w: D * w)
                p0, p1 = C + T * w - D, C + T * w + D
                m.quad("ml_plant", p0, p1, p1 + up_, p0 + up_, (0.02, 0.48), (0.09, 0.48), (0.09, 0.02), (0.02, 0.02), facing=lambda p, w=w: T * w)
            m.quad("ml_plant", C - T - D + up_, C + T - D + up_, C + T + D + up_, C - T + D + up_, (u0, 0.52), (u1, 0.52), (u1, 0.98), (u0, 0.98),
                   facing=up)
        for q_, (cx, cz) in enumerate(((96.0, 103.5), (-99.2, 98.0), (-99.0, -103.4), (99.5, -97.6))):
            a0 = math.atan2(cz, cx)
            for j, (da, share, long_) in enumerate(((0.075, 0.95, 7.0), (0.085, 0.45, 4.5), (-0.07, 0.95, 5.5), (-0.09, 0.5, 7.0), (0.185, 0.8, 3.0))):
                plant(a0 + da * (1 if q_ % 2 else -1), share, (long_, 0.75 + 0.1 * (j % 3), 0.85), 0.25 * ((q_ + j) % 4))
        for k in range(16):
            a = 2 * math.pi * (k + 0.5 * rnd[k % 10]) / 16
            if abs(math.cos(a)) * 125 > 48 or abs(math.sin(a)) < 0.7:                                 # not where the tents stand
                plant(a, 0.3 + 0.7 * rnd[(k * 3) % 10], (1.6 + 2.4 * rnd[(k * 7) % 10], 0.7, 0.8), 0.25 * (k % 4))
        # the tents
        for sz in (1, -1):
            xs = [38.0, 25.3, 12.7, 0.0, -12.7, -25.3, -38.0]
            A, B = [], []
            for x in xs:
                za = _end_arc(self.S["back"]["r"] + 1.6, x) * sz
                # the louvres' line at this x
                zo = max(abs(p[1]) for p in ring if abs(p[0] - x) < 7.5)
                A.append((x, za)); B.append((x, (zo - 2.2) * sz))
            if sz < 0:
                A, B = A[::-1], B[::-1]
            self._ledge2(m, None, A, B, 48.6, 45.6, up, tone="tent")
            self._band_wall(m, None, B, 44.4, 45.6, facing=out_, tone="roof")

    #: the gates' roofs (OpenStreetMap plans): the partner's colour and its name on top
    GATE_CELLS = {"MetLifeGate": "metlife", "VerizonGate": "verizon", "BudLightGate": "budlight", "PepsiGate": "moodys", "HCLTechGate": "hcltech"}

    def _gates(self):
        """The five gates on the plaza's edge: a long curved roof in the partner's colours on posts, between two LED pylons."""
        g = self.GRADE
        m = self.meshes.setdefault("ml_gates", Mesh("ml_gates"))
        for name, poly in footprint().get("gates", {}).items():
            P = np.array([[c, a] for a, c in poly], float)
            r = math.np_hypot(P[:, 0], P[:, 1])
            ang = math.np_arctan2(P[:, 1], P[:, 0])
            mean = math.atan2(float(P[:, 1].mean()), float(P[:, 0].mean()))
            rel = ((ang - mean + math.pi) % (2 * math.pi)) - math.pi
            a0, a1 = float(rel.min()), float(rel.max())
            order = np.argsort(rel)
            rin = [float(r[i]) for i in order]
            ts = np.linspace(a0, a1, 6)
            inner, outer = [], []
            for t in ts:
                near = [i for i in range(len(P)) if abs(rel[i] - t) <= (a1 - a0) / 6.5]
                lo, hi = min(r[i] for i in near), max(r[i] for i in near)
                mid = (lo + hi) / 2
                d = (math.cos(mean + t), math.sin(mean + t))
                inner.append((d[0] * (mid - 3.4), d[1] * (mid - 3.4))); outer.append((d[0] * (mid + 3.4), d[1] * (mid + 3.4)))
            y0, y1 = g + 3.6, g + 4.7
            cell = self.sponsor_cell(self.GATE_CELLS[name])
            sv = self._run(outer)
            L = sv[-1]
            width = 6.8
            logo = min(L - 1.0, 44.0)                                              # the 8:1 cell across the roof
            # the roof: plain colour at both ends, the name between, read from the lots with its foot toward them
            u0, v0, u1, v1 = cell
            cuts = [0.0, (L - logo) / 2, L / 2, (L + logo) / 2, L]
            def pt(line, x):
                k = min(max(int(np.searchsorted(sv, x, side="right")) - 1, 0), len(sv) - 2)
                f = (x - sv[k]) / (sv[k + 1] - sv[k])
                return line[k][0] + (line[k + 1][0] - line[k][0]) * f, line[k][1] + (line[k + 1][1] - line[k][1]) * f
            for x0, x1, plain in ((cuts[0], cuts[1], True), (cuts[1], cuts[3], False), (cuts[3], cuts[4], True)):
                xs = [x0] + [x for x in sv if x0 + 0.5 < x < x1 - 0.5] + [x1]
                # counter-clockwise from above is right to left for someone outside looking in
                us = [(u0 + 1.5 / 256) if plain else u1 - (u1 - u0) * (x - x0) / (x1 - x0) for x in xs]
                lo, hi = [pt(outer, x) for x in xs], [pt(inner, x) for x in xs]
                vm = (v0 + v1) / 2
                m.grid("ml_sponsors", [[(p[0], y1, p[1]) for p in lo], [(p[0], y1 + 0.5, p[1]) for p in hi]],
                       [[(u, vm if plain else v1) for u in us], [(u, vm if plain else v0) for u in us]], facing=up)
            uv = ((u0 + 1.5 / 256), (v0 + v1) / 2)
            m.grid("ml_sponsors", [[(p[0], y0, p[1]) for p in outer], [(p[0], y1, p[1]) for p in outer]], [[uv] * len(outer), [uv] * len(outer)],
                   facing=lambda p: -toward_field(p))
            self._ledge2(m, None, inner, outer, y0, y0, down, tone="dark")
            self._band_wall(m, None, inner, y0, y1 + 0.5, tone="grey")
            for k in (1, 2, 3, 4):                                                     # the posts
                c = (np.array(inner[k]) + np.array(outer[k])) / 2
                self._box(m, "dark", (c[0], (g + y0) / 2, c[1]), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.35, (y0 - g) / 2, 0.35))
            # the pylons: a stone foot, LED faces along the walk, the partner's panel on the ends
            for k, sgn in ((0, -1.0), (-1, 1.0)):
                rad = np.array([math.cos(mean + ts[k]), math.sin(mean + ts[k])])
                tan = np.array([-rad[1], rad[0]])
                c = (np.array(inner[k]) + np.array(outer[k])) / 2 + tan * sgn * 2.6
                U, W = np.array([tan[0], 0, tan[1]]), np.array([rad[0], 0, rad[1]])
                self._box(m, "grey", (c[0], g + 2.0, c[1]), (U, (0, 1, 0), W), (1.6, 2.0, 3.2))
                h0, h1 = g + 4.0, 27.0
                self._box(m, "black", (c[0], (h0 + h1) / 2, c[1]), (U, (0, 1, 0), W), (1.55, (h1 - h0) / 2, 3.15))
                C = np.array([c[0], (h0 + h1) / 2, c[1]])
                for v, w, cell_ in ((U, 5.9, "led"), (-U, 5.9, "led"), (W, 2.9, "end")):
                    n = np.asarray(v, float)
                    right = np.cross((0.0, 1.0, 0.0), n)
                    u0_, v0_, u1_, v1_ = self.PYLON[cell_]
                    self._sign(m, "LIGHT_ml_pylon", C + n * ((1.55 if w > 4 else 3.15) + 0.06), right, w, h1 - h0 - 0.7, (u0_, v0_, u1_, v1_), back=None)

    #: cells of ``LIGHT_ml_pylon`` (128 x 256): the LED face (64 of the width) and the narrow end panel
    PYLON = {"led": (0.0, 0.0, 0.625, 1.0), "end": (0.65, 0.0, 0.96, 1.0)}

    def _portal_signs(self):
        """What hangs in the louvres' openings: the home club's banner over the MetLife Gate, the partners' in the end ones."""
        m = self.meshes.setdefault("ml_gates", Mesh("ml_gates"))
        ring = [p for p, _s in self.facade_ring]

        def spot(x, z, d):
            best = min(range(len(ring) - 1), key=lambda k: math.dist(tuple((ring[k] + ring[k + 1]) / 2), (x, z)))
            t = ring[best + 1] - ring[best]
            t = t / math.hypot(*t)
            n = np.array([t[1], -t[0]])
            a = ring[best]
            f = float(math.np_dot(np.array([x, z]) - a, t))
            p = a + t * f - n * d
            return p, t, n
        for x, z, y, w, cell, mat in ((114.0, 0.0, 14.6, 39.0, "banner", "ml_sponsors"), (-116.0, 0.0, 14.6, 39.0, "banner", "ml_sponsors"),
                                      (64.0, 124.5, 15.4, 22.0, "moodys", "ml_sponsors"), (-64.0, 126.0, 15.4, 22.0, "amex", "ml_sponsors"),
                                      (66.0, -125.0, 15.4, 22.0, "verizon", "ml_sponsors"), (-64.0, -127.0, 15.4, 22.0, "hcltech", "ml_sponsors")):
            p, t, n = spot(x, z, 1.2)
            right = np.array([-t[0], 0.0, -t[1]])                              # the ring runs right to left seen from outside
            if cell == "banner":
                h = 9.6
                self._sign(m, "ml_sponsors", (p[0], y, p[1]), right, w, h, (0.002, 0.752, 0.998, 0.998), back="dark")
            else:
                self._sign(m, mat, (p[0], y, p[1]), right, w, w / 8.0, self.sponsor_cell(cell), back="dark")

    def plaza_edge(self):
        """The plaza's curb, a circle of 173 m through the gates, cut short by the rail station on the -x side."""
        out = []
        for k in range(48):
            a = 2 * math.pi * k / 48
            r = 173.0
            c = math.cos(a)
            if c * r < -147.0:
                r = 147.0 / -c
            out.append((r * c, r * math.sin(a)))
        return out

    def _plaza(self):
        """The concrete plaza from the louvres to the curb, its two turf fields and planted strips, and the ring road."""
        g = self.GRADE
        m = self.meshes.setdefault("env_plaza", Mesh("env_plaza"))
        ring = self._outline()
        edge = self.plaza_edge()
        n = len(edge)
        poly = np.array(ring)
        ang = math.np_arctan2(poly[:, 1], poly[:, 0])
        rr = math.np_hypot(poly[:, 0], poly[:, 1])
        inner = []
        for x, z in edge:                                                       # just inside the louvres' foot
            a = math.atan2(z, x)
            near = [float(rr[i]) for i in range(len(ring)) if abs(((ang[i] - a + math.pi) % (2 * math.pi)) - math.pi) < 0.12]
            r = min(near) - 6.0 if near else 100.0
            inner.append((r * math.cos(a), r * math.sin(a)))
        walk = [(a[0] + (b[0] - a[0]) * 0.8, a[1] + (b[1] - a[1]) * 0.8) for a, b in zip(inner, edge)]
        rows = [[(p[0], g, p[1]) for p in line + [line[0]]] for line in (inner, walk, edge)]
        since = len(m.P)
        m.grid("env_plaza", rows, [[(x / 20.0, z / 20.0) for x, _y, z in row] for row in rows], facing=up)
        for i in range(since, len(m.P)):                                         # worn and shaded toward the curb
            self.shade_of(m)[i] = (1.0, 0.96, 0.80)[(i - since) // (n + 1)]
        # the ring road outside the curb, everywhere but along the rail station
        road = self.meshes.setdefault("env_roads", Mesh("env_roads"))
        ends = [(x * self.ASPHALT / math.hypot(x, z), z * self.ASPHALT / math.hypot(x, z)) for x, z in edge]       # asphalt round it, under OSM's lots
        apron = [[(x + (X - x) * k, g - 0.03, z + (Z - z) * k) for (x, z), (X, Z) in zip(edge + [edge[0]], ends + [ends[0]])]
                 for k in (-0.01, 0.30, 0.64, 1.0)]
        since = len(road.P)
        road.grid("env_road", apron, [[(0.5, 0.25)] * (n + 1)] * 4, facing=up)
        for i in range(since, len(road.P)):                                     # old and new asphalt, in broad patches
            self.shade_of(road)[i] = 1.0 + 0.10 * math.sin((i - since) % (n + 1) * 2 * math.pi / n * 5 + (i - since) // (n + 1) * 2.1)
        arc = [p for p in edge[n - 21:] + edge[:22]]
        lines = [[(x * (1 + d / math.hypot(x, z)), g + 0.03, z * (1 + d / math.hypot(x, z))) for x, z in arc] for d in (1.0, 16.0)]
        s = [0.0] + [float(v) for v in np.cumsum([math.dist(a, b) for a, b in zip(arc[:-1], arc[1:])])]
        road.grid("env_road", lines, [[(u, v / 12.0) for v in s] for u in (0.0, 4.0)], facing=up)
        m = self.meshes.setdefault("ml_gates", Mesh("ml_gates"))
        turf, white = self.tone("turf"), self.tone("white")

        def patch(x0, x1, z0, z1, uv, y=0.05):
            m.quad("ml_tones", (x0, g + y, z0), (x0, g + y, z1), (x1, g + y, z1), (x1, g + y, z0), uv, uv, uv, uv, facing=up)
        # the painted strip from the MetLife Gate's opening and the small field beside it; the Bud Light side's strip
        fields = [(119.0, 151.0, -6.5, 6.5), (122.0, 146.0, 34.0, 58.0), (-134.0, -119.0, -6.5, 6.5)]
        for x0, x1, z0, z1 in fields:
            patch(x0 - 0.5, x1 + 0.5, z0 - 0.5, z1 + 0.5, white, 0.05)
            patch(x0, x1, z0, z1, turf, 0.10)
        for k in range(1, 6):
            x = 119.0 + 32.0 * k / 6
            patch(x - 0.15, x + 0.15, -6.5, 6.5, white, 0.15)
            z = 34.0 + 24.0 * k / 6
            patch(122.0, 146.0, z - 0.15, z + 0.15, white, 0.15)
        # the planted strips between the gates, and their young trees
        gates = []
        for poly_ in footprint().get("gates", {}).values():
            a = [math.atan2(p[0], p[1]) for p in poly_]
            c = math.atan2(sum(math.sin(v) for v in a), sum(math.cos(v) for v in a))
            gates.append(c)
        trees = self.meshes.setdefault("env_trees", Mesh("env_trees"))
        for k in range(72):
            a0, a1 = 2 * math.pi * k / 72, 2 * math.pi * (k + 1) / 72
            am = (a0 + a1) / 2
            if any(abs(((am - c + math.pi) % (2 * math.pi)) - math.pi) < 0.245 for c in gates) or math.cos(am) < -0.72:
                continue
            P = [(r * math.cos(a), r * math.sin(a)) for a in (a0, a1) for r in (163.0, 165.6)]
            uv = self.tone("turf")
            m.quad("ml_tones", *[(p[0], g + 0.9, p[1]) for p in (P[0], P[1], P[3], P[2])], uv, uv, uv, uv, facing=up)
            m.quad("ml_tones", (P[1][0], g, P[1][1]), (P[3][0], g, P[3][1]), (P[3][0], g + 0.9, P[3][1]), (P[1][0], g + 0.9, P[1][1]), uv, uv, uv, uv,
                   facing=out_)
            self._tree(trees, 159.5 * math.cos(am), g, 159.5 * math.sin(am), 7.6 + 0.9 * math.sin(k * 1.7))
            if k % 2 == 0:                                                             # and the rows behind it, four trees a card
                a2 = a1 + a1 - a0
                for r_, h, off in ((166.5, 7.2, 0.0), (152.5, 6.6, 0.02)):
                    b0, b1 = (np.array([r_ * math.cos(a + off), g, r_ * math.sin(a + off)]) for a in (a0, a2))
                    top_ = np.array([0.0, h + 0.8 * math.sin(k * 2.3), 0.0])
                    trees.quad("ml_tree", b0, b1, b1 + top_, b0 + top_, (0.0, 1.0), (4.0, 1.0), (4.0, 0.02), (0.0, 0.02), facing=out_)

    #: asphalt out to this radius (the lots, access roads and ramps of c06), then the marsh
    ASPHALT = 432.0

    @staticmethod
    def _tree(m, x, g, z, h):
        """A street tree: its picture on two crossed cards."""
        a = (x * 0.37 + z * 0.61) % math.pi
        for t in (a, a + math.pi / 2):
            dx, dz = math.cos(t) * h * 0.42, math.sin(t) * h * 0.42
            m.quad("ml_tree", (x - dx, g, z - dz), (x + dx, g, z + dz), (x + dx, g + h, z + dz), (x - dx, g + h, z - dz),
                   (0, 0.99), (1, 0.99), (1, 0.01), (0, 0.01), facing=up)

    def _lots_and_trees(self):
        """The kit's lots with this venue's own lot picture (four rows of sixteen stalls, each lot starting elsewhere in
        it, one in seven empty) and its trees as pictures."""
        lots = self.meshes.get("env_lots")
        if lots:
            groups = []
            for st in lots.groups.pop("env_lot", []):
                hit = [g for g in groups if g[0] & set(st)]
                for g in hit:
                    groups.remove(g)
                groups.append((set(st).union(*(g[0] for g in hit)), sum((g[1] for g in hit), []) + [st]))
            for k, (ids, strips) in enumerate(groups):
                empty = k % 7 == 3
                du, dv = (k * 5 % 16) / 16.0, (k * 3 % 4) / 4.0
                for i in ids:
                    u, v = lots.UV[i]
                    lots.UV[i] = (0.5, 0.25) if empty else (u * env.LOT_U / 43.2 + du, v * env.LOT_V / 38.0 + (dv if k % 2 else 0.0))
                    self.shade_of(lots)[i] = 0.92 + 0.13 * (k * 7 % 5) / 4.0
                for st in strips:
                    lots.strip("env_road" if empty else "env_lot", st)
        old = self.meshes.pop("env_trees", None)
        new = self.meshes["env_trees"] = Mesh("env_trees")
        if old:
            for mat, strips in old.groups.items():
                if mat == "ml_tree":
                    for st in strips:
                        new.strip(mat, [new.v(old.P[i], old.UV[i], old.N[i]) for i in st])
            crowns = sorted({i for mat, strips in old.groups.items() if mat != "ml_tree" for st in strips for i in st})
            for k in range(0, len(crowns), env.ROUND_TREE):
                P = np.array([old.P[i] for i in crowns[k:k + env.ROUND_TREE]])
                self._tree(new, float(P[:, 0].mean()), self.GRADE, float(P[:, 2].mean()), 8.4 + (k % 5) * 0.4)

    def _environment(self):
        edge = self.plaza_edge()
        curb = [(x * 1.004, z * 1.004) for x, z in edge]
        self.env_counts = env.dress(self, self.venue, grade=self.GRADE, keep_out=[curb], inner=[(449.0 * math.cos(2 * math.pi * k / 28), 449.0 * math.sin(2 * math.pi * k / 28)) for k in range(28)], eyes=env.shot_eyes(metlife_shots()))

    def section_counts(self):
        """Seating sections a deck, between stairs (what the photos are counted against)."""
        out = {}
        for k, st in self.decks.items():
            n = [i for i, s in enumerate(st) if s[6] is not None]
            closed = math.dist(st[0][:2], st[-1][:2]) < 0.05
            out[k] = len(n) - 1 if closed else len(n) + 1
        return out

    def build(self):
        self._lower()
        self._field_wall()
        self._tunnels()
        self._under_mid()
        self._mid()
        self._suites()
        self._end_block()
        self._upper()
        self._plates()
        self._boards()
        self._canopy()
        self._facade()
        self._signs()
        self._gates()
        self._portal_signs()
        self._plaza()
        for name, parts in (("ml_bowl", 12), ("ml_ring", 8), ("ml_facade", 8), ("ml_gates", 5)):
            self._split_by_angle(name, parts)
        self._environment()
        self._lots_and_trees()
        self.meshes["ml_signs"] = self.meshes.pop("ml_signs")                   # drawn last: its masks hide only what is drawn after them
        self._clear_crowd()
        return self


def out_(p):
    return -toward_field(p)


def build(venue="s18", params=None):
    return MetLifeStadium(params, venue).build()




# ------------------------------------------------------------------------------------------------ assembly

KEEP = {'sideline_home_north', 'sideline_home_south', 'sideline_away_north', 'sideline_away_south',
        'pyG001', 'pyG002', 'pyG003', 'pyG004', 'group8', 'group9', 'group11', 'group111', 'digits'}
KEEP_MATERIALS_BY_CODE = {'crowd', 'jumbo_tron'}     # looked up by name in the executable

# baked vertex light (grey level) per material: day, afternoon, night (retail medians, PROVED OFFLINE stats)
BASE = {
    'seat01': (168, 142, 132), 'seat02': (182, 150, 126), 'crowd': (212, 158, 129),
    'LIGHT_suite01': (200, 165, 255), 'LIGHT_suite03': (170, 150, 255), 'suite03': (173, 150, 130),
    'banner01': (242, 212, 200), 'banner02': (250, 219, 205), 'banner04': (242, 212, 200),
    'roof01': (120, 100, 70), 'cement01': (185, 140, 95), 'suite01': (201, 161, 110),
    'wall01': (209, 184, 188), 'wall03': (185, 165, 150), 'jumbo_tron': (255, 255, 255),
    'ml_louvre': (252, 206, 110), 'ml_limestone': (205, 170, 120), 'ml_ring_panel': (215, 180, 110),
    'LIGHT_ml_ringled': (170, 150, 255), 'LIGHT_ml_louvre': (205, 170, 255),
    'ml_letters': (235, 205, 230), 'ml_logo': (240, 215, 250), 'ml_portal': (160, 135, 120),
    'ml_signs': (238, 215, 250), 'ml_letters_back': (46, 40, 30), 'ml_wall': (209, 184, 188),
    'ml_wall_signs': (209, 184, 188),
    'LIGHT_ml_board_panel': (238, 222, 255),
    'ml_seat': (178, 148, 130), 'ml_tones': (205, 170, 112), 'ml_ring_under': (150, 128, 96), 'ml_base': (190, 160, 200),
    'ml_sponsors': (238, 215, 250), 'ml_plain_lit': (238, 215, 250), 'LIGHT_ml_suites': (175, 160, 255), 'LIGHT_ml_glass': (190, 165, 255),
    'LIGHT_ml_ribbon': (238, 222, 255), 'LIGHT_ml_pylon': (235, 218, 255), 'LIGHT_ml_lights': (225, 215, 255),
    'ml_tree': (225, 190, 70), 'ml_plant': (205, 170, 112), 'ml_letters_mask': (255, 255, 255),
}
SUN = {'d': (0.25, 0.9, 0.35), 'a': (-0.55, 0.55, 0.62), 'n': None}
TINT = {'d': (1.0, 1.0, 1.0), 'a': (1.0, 0.93, 0.86), 'n': (0.97, 0.99, 1.03)}
TEAM = {'s18': (1, 60, 255), 's19': (18, 170, 90)}      # Giants blue, Jets green (LED)


def overhang_occlusion(P, params=PARAMS):
    """Sky visibility under the 300 level's overhang (1 in the open, down to about 0.45 deep under it).

    The 300 level's front edge runs at a constant depth and height around the bowl (upper.front_depth, front_y);
    a point behind and below it sees the sky only above the angle to that edge. Depth is the signed distance to
    the field-wall line (a rounded rectangle), so the rule holds on the straights and in the corners alike.
    """
    q = params["loop"]
    u = params["upper"]
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    qx = np.abs(x) - (q["W"] - q["R"])
    qz = np.abs(z) - (q["L"] - q["R"])
    d = math.np_hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - q["R"]
    df, fy = u["front_depth"], u["front_y"]
    under = (d > df - 0.5) & (y < fy - 0.05)
    theta = np.degrees(math.np_arctan2(np.maximum(fy - y, 0.0), np.maximum(d - df, 1e-3)))
    vis = np.where(under, 0.45 + 0.55 * np.clip(theta / 90.0, 0.0, 1.0), 1.0)
    return vis


def light(mat, P, N, tod, occlusion=None):
    base = BASE.get(mat, (180, 150, 120))[{'d': 0, 'a': 1, 'n': 2}[tod]]
    out = np.zeros((len(P), 4), np.uint8)
    if tod == 'n' or mat.startswith('LIGHT_') and tod == 'n':
        f = np.full(len(P), 1.0)
    else:
        sun = np.array(SUN[tod])
        s = sun / math.np_norm(sun)
        nd = np.clip(math.np_matmul(N, s), 0, 1)
        f = (0.82 + 0.22 * nd) if tod == 'd' else (0.70 + 0.45 * nd)
    if occlusion is not None and not (mat.startswith('LIGHT_') and tod == 'n'):
        f = f * occlusion
    if (mat.startswith('LIGHT_') or mat in ('ml_louvre', 'ml_ring_panel', 'ml_ring_under')) and tod == 'n':
        f = np.full(len(P), 1.0)              # self-lit at night (the facade glass glows in team colour)
        base = 255
    t = TINT[tod]
    for k in range(3):
        out[:, k] = np.clip(base * f * t[k], 0, 255)
    out[:, 3] = 255
    return out


def team_led(venue, tod):
    if tod != 'n':
        return np.full((8, 32, 4), (205, 210, 220, 255), np.uint8)
    c = TEAM[venue]
    a = np.zeros((8, 32, 4), np.uint8); a[..., :3] = c; a[..., 3] = 255
    return a


def ring_night(venue, picture, name):
    """The ring of solar panels at night: dark, its outer edge (the picture's last rows) a line in the home club's
    colour; from below its glass takes that light too. Self-lit, so these are the colours on screen."""
    a = picture.astype(float)
    c, h = np.array(TEAM[venue], float), a.shape[0]
    under = name == 'ml_ring_under'
    a[..., :3] = a[..., :3] * (0.20 if under else 0.24) + (c * 0.20 if under else 0.0)
    a[h - (3 if under else 5):, :, :3] = c + (255.0 - c) * 0.12
    return np.clip(a, 0, 255).astype(np.uint8)


def night_edges(mesh, venue, N, UV, C):
    """At night (the Jets' own photo, September 2026): the top deck's outer back is almost black, and the steel beam along
    the roof ring's outer edge is the line in the home club's colour that shows all round from the ground."""
    beige, steel, white = (MetLifeStadium.tone(t) for t in ("beige", "steel", "white"))
    for i in {i for strip in mesh.groups["ml_tones"] for i in strip}:
        x, y, z = mesh.P[i]
        if (N[i][0] * x + N[i][2] * z) <= 0.5 * math.hypot(x, z):          # only what faces away from the field
            continue
        if mesh.name.startswith("ml_bowl") and y > 43.0 and tuple(UV[i]) == beige:
            C[i, :3] = (C[i, :3] * 0.24).astype(np.uint8)
        elif mesh.name.startswith("ml_ring") and (abs(y - 54.3) < 0.1 or abs(y - 54.9) < 0.1) and math.hypot(x, z) > 98.0 and tuple(UV[i]) == steel:
            UV[i], C[i, :3] = white, TEAM[venue]


def colon_picture():
    """The clock's colon as the board's lamps draw it: two warm white squares on black (32 x 64)."""
    a = np.zeros((64, 32, 4), np.uint8)
    a[..., 3] = 255
    for y in (16, 38):
        a[y:y + 10, 9:23, :3] = (255, 248, 232)
    return a


#: sideline furniture that Giants Stadium's wider sidelines held and MetLife's wall cuts: (shape, x range, z range) in
#: metres and how far it moves in toward the field
TUCK = (('sideline_away_north', (36.0, 39.0), (-29.4, -27.1), -1.6), ('sideline_away_north', (35.0, 37.2), (-37.0, -34.2), -1.8),
        ('sideline_home_north', (-39.6, -37.2), (-27.8, -23.1), 2.2), ('sideline_home_north', (-36.5, -33.3), (-42.0, -37.8), 1.6),
        ('sideline_home_north', (-36.5, -33.3), (-49.2, -47.0), 1.5))


def adjust_kept(sc, model, mat_ix):
    # (b76-u5b) the retail field-level banners (fan and corporate banners hung on the wall) are gone: MetLife's wall
    # carries the teams' own wraps, which the model lays as wall panels
    # digits (b76-u5b): the game's own score, clock and play-clock digit quads on every board's panel slots (four
    # boards; the retail shape had two scoreboards), plus the two play clocks on the end walls. The shape is rebuilt
    # with the same name, node, vertex format and digit materials (the executable finds the materials by name and
    # draws each digit into its own 32x32 texture; the quads' UVs stay 0..1).
    from mod_editor.core import nfl2k5_scne_builder as _sb
    shp = sc.shape('digits')
    slots = [("digit_home_score_L", 7.70, 0.70, 8.80, 2.40), ("digit_home_score_R", 8.95, 0.70, 10.05, 2.40),
             ("digit_away_score_L", 7.70, 2.90, 8.80, 4.60), ("digit_away_score_R", 8.95, 2.90, 10.05, 4.60),
             ("digit_clock_1", 5.95, 5.10, 7.05, 6.80), ("digit_clock_2", 7.15, 5.10, 8.25, 6.80),
             ("digit_clock_3", 8.65, 5.10, 9.75, 6.80), ("digit_clock_4", 9.85, 5.10, 10.95, 6.80),
             ("digit_colen", 8.25, 5.10, 8.65, 6.80),
             ("digit_playclock_L", 7.70, 7.30, 8.80, 9.00), ("digit_playclock_R", 8.95, 7.30, 10.05, 9.00)]
    quads = {}
    up = np.array([0.0, 1.0, 0.0])
    for b in model.board_frames:
        tl, tvec, nvec = b['panel_top_left'], b['t'], b['n']
        for name, x0, y0, x1, y1 in slots:
            o = -nvec * 0.06
            bl = tl + tvec * x0 - up * y1 + o
            br = tl + tvec * x1 - up * y1 + o
            tr = tl + tvec * x1 - up * y0 + o
            tl_ = tl + tvec * x0 - up * y0 + o
            quads.setdefault(name, []).append((bl, br, tr, tl_))
    for c, right, n in model.play_clocks:                  # the play clocks in their boxes on the end walls
        for name, side in (('digit_playclock_L', -1), ('digit_playclock_R', 1)):
            q = c + right * side * 0.62 + n * 0.07
            bl, br = q - right * 0.55 - up * 0.8, q + right * 0.55 - up * 0.8
            quads.setdefault(name, []).append((bl, br, br + up * 1.6, bl + up * 1.6))
    positions, colours, uvs, subs = [], [], [], []
    order = [sub.material for sub in shp.submeshes if sc.materials[sub.material].name in quads]
    order += [sc.material_index('digit_colen')] if sc.material_index('digit_colen') not in order else []
    for material in order:
        name = sc.materials[material].name
        strips = []
        for bl, br, tr, tl_ in quads[name]:
            k = len(positions)
            for p, uv in ((bl, (0.0, 1.0)), (tl_, (0.0, 0.0)), (br, (1.0, 1.0)), (tr, (1.0, 0.0))):
                positions.append(tuple(float(v) * 100.0 for v in p))
                colours.append((255, 255, 255, 255))
                uvs.append(uv)
            strips.append([k, k + 1, k + 2, k + 3])
        subs.append((material, _sb.encode_words(_sb.TRIANGLE_STRIP, _sb.strips_to_indices(strips))))
    new = _sb.static_shape(shp, 'digits', positions, colours, uvs, subs, uv_constant=(0.5, 0.5, 0.5, 0.5))
    sc.shapes[sc.shapes.index(shp)] = new


def tuck_props(sc):
    """The sideline pieces that stood where MetLife's wall is, moved in to the field's side of it."""
    for name, (x0, x1), (z0, z1), dx in TUCK:
        shp = sc.shape(name)
        P = np.frombuffer(shp.streams[0], dtype='<f4').reshape(shp.vertex_count, 3).copy()
        at = (P[:, 0] > x0 * 100) & (P[:, 0] < x1 * 100) & (P[:, 2] > z0 * 100) & (P[:, 2] < z1 * 100)
        P[at, 0] += np.float32(dx * 100)
        shp.streams[0] = P.astype('<f4').tobytes()


def _rgba(path):
    path = official.resolve_path(path)
    return np.asarray(Image.open(path).convert('RGBA'))


def build_scene(skin_bundle, filename, model):
    venue, tod, weather = filename[:3], filename[3], filename[4]
    c = ml.bundle_scenes(skin_bundle)['stadium']
    rec, dec = ml._scene(skin_bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    tmpl_shape = sc.shape('group62')
    tmpl_node = next(n for n in sc.nodes if n.shape_name == 'group62')
    tex_tmpl = sc.textures[sc.materials[sc.material_index('cement01')].texture]
    # 1. drop every retail shape the model replaces
    for s in [s.name for s in sc.shapes]:
        if s not in KEEP:
            sc.remove_shape(s)
    # 2. new textures and materials
    night = '_n' if tod == 'n' else ''
    art = {'ml_seat': 'ml_seat', 'ml_tones': f'ml_tones_{venue}', 'LIGHT_ml_suites': f'LIGHT_ml_suites{night}',
           'ml_louvre': f'ml_louvre_n_{venue}' if night else 'ml_louvre', 'ml_base': f'ml_base{night}',
           'LIGHT_ml_glass': f'LIGHT_ml_glass{night}', 'ml_ring_panel': 'ml_ring_panel', 'ml_ring_under': 'ml_ring_under',
           'LIGHT_ml_lights': 'LIGHT_ml_lights', 'ml_letters': 'ml_letters', 'ml_sponsors': f'ml_sponsors_{venue}',
           'LIGHT_ml_ribbon': f'LIGHT_ml_ribbon_{venue}', 'LIGHT_ml_pylon': f'LIGHT_ml_pylon_{venue}', 'ml_signs': f'ml_signs_{venue}',
           'LIGHT_ml_board_panel': f'ml_board_panel_{venue}', 'ml_wall': f'ml_wall_{venue}', 'ml_tree': 'ml_tree', 'ml_plant': 'ml_plant'}
    newtex = {name: _rgba(ART_DIR / f'{file}.png') for name, file in art.items()}
    newtex['LIGHT_ml_ringled'] = team_led(venue, tod)
    if night:
        for name in ('ml_ring_panel', 'ml_ring_under'):
            newtex[name] = ring_night(venue, newtex[name], name)
    # alpha-tested signs clone suite05 (render state hash 0xBF4740BD, alpha flags); others clone opaque retail ones
    templates = {'ml_letters': 'suite05', 'ml_tree': 'suite05', 'LIGHT_ml_lights': 'suite05', 'ml_wall': 'wall01'}
    for name, arr in newtex.items():
        sc.textures.append(sb.p8_texture(tex_tmpl, arr))
        template = templates.get(name) or ('LIGHT_suite01' if name.startswith('LIGHT_') else 'cement01')
        sc.materials.append(sb.clone_material(sc, template, name, len(sc.textures) - 1))
    # the environment kit's textures and materials (one texture per key; the alpha band clones suite05's state)
    env_tex = env.textures(venue, tod, weather)
    # MetLife's own lot picture, and its roads and lots in the photos' mid grey asphalt
    env_tex['env_lot'] = env._weathered('env_lot', _rgba(ART_DIR / 'ml_lot.png'), weather)
    env_tex['env_plaza'] = env._weathered('env_lot', _rgba(ART_DIR / 'ml_plaza.png'), weather)
    for key in [k for k in env_tex if k.startswith('env_far_')]:          # the Meadowlands' lots, verges and marsh, not woods
        far = env_tex[key].astype(float)
        far[..., :3] = far[..., :3] * 0.32 + far[..., :3].mean(2, keepdims=True) * 0.20 + np.array((104.0, 102.0, 90.0))
        env_tex[key] = np.clip(far, 0, 255).astype(np.uint8)
    road = env_tex['env_road'].astype(float)
    k = 106.0 / max(1.0, float(np.median(road[..., :3])))
    road[..., :3] = np.clip(road[..., :3] * k, 0, 214) * (0.8 if weather == 'r' else 1.0)
    env_tex['env_road'] = road.astype(np.uint8)
    env_ix = {}
    for key, arr in env_tex.items():
        sc.textures.append(sb.p8_texture(tex_tmpl, arr))
        env_ix[key] = len(sc.textures) - 1
    for name, (key, cls) in {**env.materials(venue), 'env_plaza': ('env_plaza', env.CLASS_OPAQUE)}.items():
        template = 'suite05' if cls == env.CLASS_ALPHA else 'cement01'
        sc.materials.append(sb.clone_material(sc, template, name, env_ix[key]))
    # behind the open letters: a card that draws no colour and only fills the depth buffer (colour mask 0, depth write
    # on, alpha test off), so nobody reads them from the back
    mask = sb.clone_material(sc, 'suite05', 'ml_letters_mask', sc.materials[sc.material_index('ml_letters')].texture)
    mask.record[0x62] = (mask.record[0x62] & 0xF0) | 0x10
    mask.record[0x70] &= 0xFE
    sc.materials.append(mask)
    # the game clock's colon: Giants Stadium's boards never had one, so 5:00 read 05 00
    if all(m.name != 'digit_colen' for m in sc.materials):
        sc.textures.append(sb.p8_texture(tex_tmpl, colon_picture()))
        sc.materials.append(sb.clone_material(sc, 'digit_clock_1', 'digit_colen', len(sc.textures) - 1))
    mat_ix = {m.name: i for i, m in enumerate(sc.materials)}
    # 3. shapes from the model meshes
    for mesh in model.meshes.values():
        if not mesh.P:
            continue
        P = np.array(mesh.P) * 100.0
        N = np.array(mesh.N)
        UV = np.array(mesh.UV)
        C = np.zeros((len(P), 4), np.uint8)
        subs = []
        for mat, strips in mesh.groups.items():
            name = mat
            if name not in mat_ix:
                raise KeyError(f'{filename}: material {name} missing')
            idxs = sorted({i for st in strips for i in st})
            if mat.startswith('env_'):
                C[idxs] = env.light(mat, P[idxs] / 100, N[idxs], tod, weather, venue)
            else:
                C[idxs] = light(mat, P[idxs] / 100, N[idxs], tod)
            if mat == 'ml_letters_mask':
                C[idxs, 3] = 0
            words = sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(strips))
            subs.append((mat_ix[name], words))
        for i, f in getattr(mesh, 'shade', {}).items():
            C[i, :3] = np.clip(C[i, :3] * f, 0, 255)
        if tod == 'n' and 'ml_tones' in mesh.groups:
            night_edges(mesh, venue, N, UV, C)
        shape = sb.static_shape(tmpl_shape, mesh.name, [tuple(p) for p in P], [tuple(c) for c in C],
                                [tuple(u) for u in UV], subs)
        sc.shapes.append(shape)
        sc.nodes.append(sb.node_for(tmpl_node, mesh.name, mesh.name))
    # 3b. retail pieces that stay but move: field banners onto the new wall, digits onto the boards
    adjust_kept(sc, model, mat_ix)
    tuck_props(sc)
    # 4. markers: light glows and flares on the ring, jumbotron markers on the boards
    lights = model.ring_lights
    glows = [m for m in sc.markers if m.name.startswith('marker_light')]
    flares = [m for m in sc.markers if 'flare' in m.name]
    for i, m in enumerate(glows):
        p = lights[int(round(i * len(lights) / len(glows))) % len(lights)]
        struct.pack_into('<3f', m.record, 0x10, *(v * 100 for v in p))
    corner_frames = []
    for m, ang in zip(flares, (45, 135, 225, 315)):
        a = math.radians(ang)
        best = min(lights, key=lambda p: (math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi) - math.pi if False else abs(((math.atan2(p[2], p[0]) - a + math.pi) % (2 * math.pi)) - math.pi))
        struct.pack_into('<3f', m.record, 0x10, *(v * 100 for v in best))
    jumbo = [m for m in sc.markers if m.name.startswith('jumboMarker')]
    for m, p in zip(jumbo, model.markers['jumbo']):
        struct.pack_into('<3f', m.record, 0x10, *(v * 100 for v in p))
    # 5. drop materials and textures nothing draws (keeping the ones the executable looks up by name)
    used = {sm.material for s in sc.shapes for sm in s.submeshes}
    keep_m = [i for i, m in enumerate(sc.materials) if i in used or m.name in KEEP_MATERIALS_BY_CODE
              or m.name.startswith('digit_')]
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
    for s in sc.shapes:
        for sm in s.submeshes:
            struct.pack_into('<H', sm.record, 0, remap_m[sm.material])
    stadium_places.place(sc, filename)                          # people and cloths clear of these walls
    return sc




# ------------------------------------------------------------------------------------------------ bundles

def stadium_span(bundle):
    """(offset, span bytes) of the stadium scene chunk of one bundle."""
    c = ml.bundle_scenes(bundle)["stadium"]
    return c.offset, bytes(bundle[c.offset:c.offset + 32 + c.stored_size])


def _cameras_chunk(bundle):
    """(chunk, decoded) of the bundle's intro_cameras scene (the chunk right after the stadium in every variant)."""
    tx = ml._tools()[0]
    for c in tx.parse_chunks(bundle, allow_trailing=True):
        if c.kind != "SCNE":
            continue
        rec, dec = ml._scene(bundle, c)
        if rec.get("name") == "intro_cameras":
            return c, dec
    raise sb.ScneBuildError("bundle has no intro_cameras scene")


#: the 2004 backdrop's `hill` picture: the skyline's top and foot rows, the hills' own, the radius the front skyline
#: panel stands inside (cm) and the hills' height across the gap it leaves (cm over x)
SKYLINE_ROWS, HILL_ROWS, SKYLINE_FRONT = (-641, 103), (173, 594), 330000.0
SKYLINE_HILLS = ((37600.0, 173600.0, 250300.0), (14600.0, 12800.0, 10900.0))


def clear_backdrop(bundle):
    """(bundle bytes, (offset, length) or None): two things in Giants Stadium's 2004 city backdrop that no 2022 or 2026
    drone photo shows. An office tower 520 m from midfield: its twelve vertices go to one point under the ground. A
    Manhattan 578 m high (9.5 degrees; the real one stands at about 2) at the wrong bearing, behind the environment
    kit's own at its true height: the front panel goes under the ground too, the two that close the ring of hills
    become hills (their neighbours' height, the hill row of the same picture). Only the backdrop's own chunk changes,
    in its own span; whatever colours its pictures and points carry stay."""
    c = ml.bundle_scenes(bundle).get("cityscape")
    if c is None:
        return bundle, None
    _rec, dec = ml._scene(bundle, c)
    sc = sb.parse(dec, c.system_bytes)
    moved, new = 0, bytes(dec)
    for shape in sc.shapes:
        P = np.frombuffer(shape.streams[0], dtype="<f4").reshape(shape.vertex_count, 3).copy()
        layer = next((i for i, x in enumerate(shape.streams) if i and x and len(x) == 10 * shape.vertex_count), None)
        for sub in shape.submeshes:
            kind = sc.materials[sub.material].name
            ids = np.array(sorted({i for _, strip in sb.decode_words(sub.words) for i in strip}))
            if kind == "building" and float(P[ids, 1].max()) > 0.0:
                P[ids] = (float(P[ids, 0].mean()), -500.0, float(P[ids, 2].mean()))
                moved += len(ids)
            if kind == "hill" and layer is not None:
                Q = np.frombuffer(shape.streams[layer], dtype="<i2").reshape(shape.vertex_count, 5).copy()
                top = ids[Q[ids, 3] == SKYLINE_ROWS[0]]
                if not len(top):
                    continue
                low, high = ids[Q[ids, 3] == SKYLINE_ROWS[1]], float(P[ids, 1].max())
                sb.require(len(top) == len(low) == 6 and high > 50000.0, "the backdrop's skyline is not the 2004 one")
                sky = np.concatenate([top, low])
                front = sky[math.np_hypot(P[sky, 0], P[sky, 2]) < SKYLINE_FRONT]
                sb.require(len(front) == 4, "the backdrop's front skyline panel is not the 2004 one")
                for i in top:
                    P[i, 1] = np.interp(P[i, 0], *SKYLINE_HILLS)
                P[front] = (float(P[front, 0].mean()), -50000.0, float(P[front, 2].mean()))
                Q[top, 3], Q[low, 3] = HILL_ROWS
                moved += len(sky)
                old = bytes(shape.streams[layer])
                sb.require(new.count(old) == 1, "the backdrop's picture points are not in one place")
                new = new.replace(old, Q.astype("<i2").tobytes())
        old, moved_to = bytes(shape.streams[0]), P.astype("<f4").tobytes()
        if moved_to != old:
            sb.require(new.count(old) == 1, "the backdrop's points are not in one place")
            new = new.replace(old, moved_to)
    if not moved:
        return bundle, None
    end = c.offset + 32 + c.stored_size
    span, _info = sb.fixed_span_chunk("SCNE", new, c.system_bytes, c.video_bytes, bytes(bundle[c.offset:end]), stored=c.stored_size)
    out = bytes(bundle[:c.offset]) + span + bytes(bundle[end:])
    sb.require(len(out) == len(bundle), "the city backdrop left its span")
    return out, (c.offset, end - c.offset)


def model_bundle(skin_bundle, filename, model=None, *, cameras=True):
    """(bundle bytes, info): the skin bundle with its stadium scene replaced by the model and its intro cameras
    rewritten (same layout); the bundle keeps its size. The cameras chunk follows the stadium chunk directly, so
    when the new camera stream needs more room than its retail span the stadium chunk gives up the bytes."""
    tx = ml._tools()[0]
    model = model or build(venue=filename[:3])
    sc = build_scene(skin_bundle, filename, model)
    decoded, system_bytes, video_bytes = sb.serialize(sc)
    offset, span = stadium_span(skin_bundle)
    cam_chunk, cam_dec = _cameras_chunk(skin_bundle)
    cam_span = bytes(skin_bundle[cam_chunk.offset:cam_chunk.offset + 32 + cam_chunk.stored_size])
    sb.require(cam_chunk.offset == offset + len(span), "intro cameras do not follow the stadium chunk")
    extra = 0
    if cameras:
        new_cam = write_cameras(cam_dec, metlife_shots())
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
    head = ml._tools()[3].unpack_from(span, 0)
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system_bytes, video_bytes, span, stored=head[1] - extra)
    sb.require(len(chunk) + len(cam_out) == len(span) + len(cam_span), "model chunks escaped their spans")
    out = bytes(skin_bundle[:offset]) + chunk + cam_out + bytes(skin_bundle[cam_chunk.offset + len(cam_span):])
    sb.require(len(out) == len(skin_bundle), "model bundle changed size")
    chunks = tx.parse_chunks(out, allow_trailing=True)
    sb.require([c.kind for c in chunks] == [c.kind for c in tx.parse_chunks(skin_bundle, allow_trailing=True)],
               "model bundle chunk list differs")
    idx = ml.bundle_scenes(skin_bundle)["stadium"].index
    back, _ = tx.decode_chunk(out, chunks[idx])
    sb.require(back == decoded, "model chunk read-back differs")
    back_cam, _ = tx.decode_chunk(out, chunks[cam_chunk.index])
    sb.require(back_cam == new_cam, "intro cameras read-back differs")
    # b77 st1: the afternoon bundles' field shadow is cast from this model under Giants Stadium's retail sun (the
    # retail texture was the old stadium's shadow); a bundle without a shadow texture is left as it is
    out, shadow_receipt = shadow.bundle_shadow(out, filename[:3])
    out, _city = clear_backdrop(out)
    sb.require(len(out) == len(skin_bundle), "model bundle changed size")
    return out, dict(info, shapes=len(sc.shapes), materials=len(sc.materials), textures=len(sc.textures),
                     markers=len(sc.markers), cameras_borrowed=extra, cameras_scratch=cam_info.get("scratch"),
                     shadow=shadow_receipt)


def skin_bundle(retail, filename, retail_dry):
    """The modern_metlife skin applied to one retail bundle (the model's input)."""
    applied, _edits = ml.modern_bundle(retail, filename, retail_dry)
    return applied


def _read_retail(source):
    """{filename: retail bytes} of the eighteen bundles from a retail disc image or extracted folder."""
    out = {}
    with ml._outer_image()(str(source)) as archive:
        entries = ml.metlife_entries(archive)
        sb.require(set(entries) == set(ml.VARIANTS), "MetLife bundles missing from the source")
        for name in ml.VARIANTS:
            e = entries[name]
            out[name] = archive.read(e.virtual_offset, e.size)
    return out


def _one(job):
    name, retail, dry = job
    skin = skin_bundle(retail, name, dry)
    model, info = model_bundle(skin, name)
    return name, skin, model, info


def build_all(source, *, workers=None, progress=None):
    """{filename: (skin bundle, model bundle, info)} for all eighteen variants, compiled in parallel."""
    retail = _read_retail(source)
    jobs = [(n, retail[n], retail[ml.dry_name(n)]) for n in ml.VARIANTS]
    out = {}
    for name, skin, model, info in ml.run_jobs(_one, jobs, workers=workers, progress=progress, label="MetLife model"):
        out[name] = (skin, model, info)
    return out


def apply_lab_disc(disc, source, *, progress=None):
    """Lab: on a disc that carries the skin, write the model's stadium and intro cameras chunks into all eighteen
    bundles.

    Each disc bundle's stadium and cameras chunks must equal the skin's (compiled here from the retail ``source``);
    the model's two chunks occupy exactly the same stretch of the bundle, so only those eighteen stretches change.
    Returns a receipt.
    """
    built = build_all(source, progress=progress)
    receipt = dict(label=LABEL, bundles=[])
    with ml._outer_image()(str(disc), writable=True) as archive:
        entries = ml.metlife_entries(archive)
        sb.require(set(entries) == set(ml.VARIANTS), "MetLife bundles missing on the disc")
        for name in ml.VARIANTS:
            skin, model, info = built[name]
            e = entries[name]
            disc_bundle = archive.read(e.virtual_offset, e.size)
            off, disc_span = stadium_span(disc_bundle)
            skin_off, skin_span = stadium_span(skin)
            sb.require(off == skin_off and disc_span == skin_span, f"{name}: the disc stadium chunk is not the skin's")
            cam_c, _cd = _cameras_chunk(skin)
            stretch_end = cam_c.offset + 32 + cam_c.stored_size
            sb.require(disc_bundle[off:stretch_end] == skin[off:stretch_end], f"{name}: the disc cameras are not retail")
            m_span = bytes(model[off:stretch_end])
            sb.require(len(m_span) == stretch_end - off, f"{name}: model stretch size differs")
            archive.write(e.virtual_offset + off, m_span)
            sb.require(archive.read(e.virtual_offset + off, len(m_span)) == m_span, f"{name}: read-back differs")
            receipt["bundles"].append(dict(name=name, outer=e.index, offset=off, size=len(m_span),
                                           before_sha256=sha(disc_span), after_sha256=sha(m_span),
                                           system=info["system"], video=info["video"], scratch=info["scratch"]))
    from . import nfl2k5_metlife_crowd as crowd
    receipt["crowd"] = crowd.apply_lab_disc(disc)
    return receipt


# ------------------------------------------------------------------------------------------------ build option

PINS_PATH = DATA_DIR / "pins.json"
PINS_SCHEMA = "nfl2k5_metlife_model_pins/v1"
BUILD_CAPTION = "Modern MetLife model (experimental)"
HELP_TEXT = (
    "MetLife Stadium as a new model for Giants and Jets home games (every time of day and weather): the real "
    "bowl with its suite levels, the four corner video boards, the Solar Ring, the louvre facade with the "
    "METLIFE STADIUM lettering, a new pregame flyover with an exterior shot, and 2026 superfans in the crowd. "
    "Needs Modern MetLife Stadium (the skin) in the same build. Off in every preset; appearance in game is "
    "unwitnessed."
)
_PINS = None


def _stretch(bundle):
    """(offset, bytes) of the stadium chunk plus the intro cameras chunk that follows it."""
    off, _span = stadium_span(bundle)
    cam, _dec = _cameras_chunk(bundle)
    end = cam.offset + 32 + cam.stored_size
    return off, bytes(bundle[off:end])


def _shadow_span(bundle):
    """(offset, bytes) of the afternoon bundles' shadow texture span (b77 st1), or None."""
    found = shadow.shadow_chunk(bundle)
    if found is None:
        return None
    chunk = found[0]
    return chunk.offset, bytes(bundle[chunk.offset:chunk.offset + 32 + chunk.stored_size])


def _sites(pin):
    """[(offset, length, skin sha, model sha)] a pin owns: the stretch, and the shadow span when the bundle has one."""
    out = [(pin["offset"], pin["length"], pin["skin_sha256"], pin["model_sha256"])]
    if "shadow" in pin:
        sp = pin["shadow"]
        out.append((sp["offset"], sp["length"], sp["skin_sha256"], sp["model_sha256"]))
    return out


def model_pins():
    global _PINS
    if _PINS is None:
        sb.require(PINS_PATH.is_file(), "MetLife model pins are missing from this build")
        _PINS = json.loads(PINS_PATH.read_text(encoding="utf-8"))
        sb.require(_PINS.get("schema") == PINS_SCHEMA, "unsupported MetLife model pins schema")
    return _PINS


def record_pins(source, out_path=PINS_PATH, *, progress=None):
    """Author-time: compile all eighteen bundles and the four crowd outers from a retail source and pin them."""
    from . import nfl2k5_metlife_crowd as crowd
    built = build_all(source, progress=progress)
    bundles = []
    with ml._outer_image()(str(source)) as archive:
        entries = ml.metlife_entries(archive)
        for name in ml.VARIANTS:
            skin, model, info = built[name]
            off, skin_stretch = _stretch(skin)
            m_off, model_stretch = _stretch(model)
            sb.require(m_off == off and len(model_stretch) == len(skin_stretch), f"{name}: stretch differs")
            e = entries[name]
            row = dict(name=name, outer=e.index, name_id=e.name_id, size=e.size, offset=off,
                       length=len(skin_stretch), skin_sha256=sha(skin_stretch),
                       model_sha256=sha(model_stretch), system=info["system"], video=info["video"],
                       scratch=info["scratch"], shapes=info["shapes"])
            skin_shadow, model_shadow = _shadow_span(skin), _shadow_span(model)
            sb.require((skin_shadow is None) == (model_shadow is None), f"{name}: shadow texture presence differs")
            if skin_shadow is not None:
                sb.require(skin_shadow[0] == model_shadow[0] and len(skin_shadow[1]) == len(model_shadow[1]),
                           f"{name}: shadow span moved")
                row["shadow"] = dict(offset=skin_shadow[0], length=len(skin_shadow[1]),
                                     skin_sha256=sha(skin_shadow[1]), model_sha256=sha(model_shadow[1]),
                                     sun=info["shadow"]["sun"])
            bundles.append(row)
        crowds = []
        for outer in crowd.TARGETS:
            e = archive.entries[outer]
            data = archive.read(e.virtual_offset, e.size)
            new, rec = crowd.crowd_resource(data, outer)
            crowds.append(dict(outer=outer, name_id=e.name_id, size=e.size, offset=rec["offset"], length=rec["size"],
                               retail_sha256=rec["before_sha256"], applied_sha256=rec["after_sha256"]))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, bundles=bundles, crowd=crowds,
               source_note="compiled from the retail archive through the modern_metlife skin")
    Path(out_path).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return doc


def image_status(source):
    """retail / skin / applied / mixed / foreign: the eighteen stretches and the four crowd scenes of an image."""
    from . import nfl2k5_model_fan_art as fans
    pins, finished = model_pins(), fans.finished_sites(source, "modern_metlife_model")
    states = set()
    with ml._outer_image()(str(source)) as archive:
        for pin in pins["bundles"]:
            if pin["outer"] >= len(archive.entries):
                return "foreign"
            e = archive.entries[pin["outer"]]
            if e.name_id != pin["name_id"] or e.size != pin["size"]:
                return "foreign"
            own = finished.get(pin.get("name")) or []
            for i, (at, length, skin_sha, model_sha) in enumerate(_sites(pin)):
                have = sha(archive.read(e.virtual_offset + at, length))
                states.add("applied" if have == model_sha or own[i:i + 1] == [have] else "skin" if have == skin_sha else "other")
        crowd_states = set()
        for pin in pins["crowd"]:
            e = archive.entries[pin["outer"]]
            if e.name_id != pin["name_id"] or e.size != pin["size"]:
                return "foreign"
            have = sha(archive.read(e.virtual_offset + pin["offset"], pin["length"]))
            crowd_states.add("applied" if have == pin["applied_sha256"] else
                             "retail" if have == pin["retail_sha256"] else "other")
    if states == {"applied"} and crowd_states == {"applied"}:
        return "applied"
    if states == {"skin"} and crowd_states == {"retail"}:
        return "skin"
    if "other" in states:
        # a bundle that is neither the skin nor the model: retail when the skin has not run, else foreign
        # ml.image_status() asks THIS function when the skin reads foreign or mixed and the roster is applied, so calling it
        # here looped without end on any disc whose bundles are neither the skin nor the model (every disc that carries
        # Modern colour over the skin, the SOFTDRINK pack included): each turn re-read the disc until RecursionError, and
        # Build never finished reading the options. It only ever returns "retail" when the skin itself reads retail, so
        # ask for that directly.
        return "retail" if ml._skin_status(source) == "retail" and crowd_states == {"retail"} else "foreign"
    return "mixed"


status = image_status


def verify(source, *, enabled=True):
    state = image_status(source)
    sb.require(state == ("applied" if enabled else "skin"), f"MetLife model state is {state}")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False,
                bundles=len(model_pins()["bundles"]), crowd=len(model_pins()["crowd"]))


def repin_colour_rows(colour_receipt, written):
    """Modern colour's image receipt after the model's writes (b76-u5b; u6 found the gap): ``written`` is {bundle
    name: bundle bytes after}. Each written bundle's row is re-pinned (its whole-bundle hash and every site's applied
    hash, as the skin's combined step and the 2026 venues do), so the colour read-back and a rebuild from the output
    disc see the bundles as the grade's own; rows the model did not write stay as they were."""
    from copy import deepcopy
    out = deepcopy(colour_receipt)
    rows = out.get("bundle_pins") or {}
    for name, after in written.items():
        row = rows.get(name)
        if row is None:
            continue
        rows[name] = dict(row, applied_sha256=sha(after), sites=[
            dict(site, applied=sha(after[site["offset"]:site["offset"] + site["size"]])) for site in row.get("sites", [])])
    out["metlife_model"] = dict(label=LABEL, bundles=sorted(written))
    return out


@official.requires_pack("modern_metlife_model")
def apply_to_image(target, *, retail_source, progress=None):
    """Build step (after modern_metlife): write the model stretch into the eighteen bundles and the 2026 superfans
    into the four crowd scenes of the disposable output image. Each bundle must carry the skin (alone or composed
    with Modern colour, which leaves the stadium and camera chunks to the skin); every write is a same-size span.
    With Modern colour on the image, its receipt's eighteen rows are re-pinned to the written bundles."""
    from . import nfl2k5_metlife_crowd as crowd
    from . import nfl2k5_modern_color as colour
    pins = model_pins()
    say = progress or (lambda message, done, total: None)
    state = image_status(target)
    if state == "applied":
        return dict(label=LABEL, state="already_applied", **verify(target))
    sb.require(state == "skin", f"MetLife model needs the MetLife skin on the image (found {state})")
    colour_receipt = colour.read_image_receipt(target)
    if colour_receipt is not None:
        sb.require(colour.image_status(target, receipt=colour_receipt) == colour_receipt["state"],
                   "Colour bytes differ from their receipt; rebuild from the original retail disc")
    built = build_all(retail_source, progress=say)
    receipt = dict(label=LABEL, runtime_witnessed=False, bundles=[], crowd=[])
    by_name = {p["name"]: p for p in pins["bundles"]}
    written = {}
    with ml._outer_image()(str(target), writable=True) as archive:
        for name in ml.VARIANTS:
            pin = by_name[name]
            skin, model, info = built[name]
            e = archive.entries[pin["outer"]]
            for at, length, skin_sha, model_sha in _sites(pin):
                span = bytes(model[at:at + length])
                sb.require(sha(span) == model_sha, f"{name}: the compiled model differs from its pin")
                sb.require(sha(archive.read(e.virtual_offset + at, length)) == skin_sha, f"{name}: not the skin")
                archive.write(e.virtual_offset + at, span)
                sb.require(archive.read(e.virtual_offset + at, length) == span, f"{name}: write-back differs")
                receipt["bundles"].append(dict(name=name, outer=pin["outer"], offset=at, size=length))
            # the backdrop may carry Modern colour's own pictures, so it is edited where it stands, not copied
            data, city = clear_backdrop(archive.read(e.virtual_offset, e.size))
            if city:
                at, length = city
                archive.write(e.virtual_offset + at, data[at:at + length])
                sb.require(archive.read(e.virtual_offset, e.size) == data, f"{name}: the backdrop's write-back differs")
                receipt["bundles"].append(dict(name=name, outer=pin["outer"], offset=at, size=length))
            written[name] = archive.read(e.virtual_offset, e.size)
        for pin in pins["crowd"]:
            e = archive.entries[pin["outer"]]
            data = archive.read(e.virtual_offset, e.size)
            new, rec = crowd.crowd_resource(data, pin["outer"])
            sb.require(rec["after_sha256"] == pin["applied_sha256"], f"crowd outer {pin['outer']}: differs from its pin")
            archive.write(e.virtual_offset, new)
            sb.require(archive.read(e.virtual_offset, e.size) == new, f"crowd outer {pin['outer']}: write-back differs")
            receipt["crowd"].append(dict(outer=pin["outer"], offset=rec["offset"], size=rec["size"]))
    if colour_receipt is not None:
        repinned = repin_colour_rows(colour_receipt, written)
        sb.require(colour.image_status(target, receipt=repinned) == repinned["state"], "Combined colour read-back failed")
        colour._save_image_receipt(target, repinned)
        receipt["colour_rows_repinned"] = sorted(written)
    say("MetLife model: done", 1, 1)
    receipt.update(verify(target))
    return receipt


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_metlife_model")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build-bundles", help="write the eighteen model bundles (and their skins) to a folder")
    b.add_argument("source"); b.add_argument("out")
    a = sub.add_parser("apply-lab", help="lab only: write the model chunks into a disc that carries the skin")
    a.add_argument("disc"); a.add_argument("--source", required=True)
    st = sub.add_parser("status"); st.add_argument("source")
    rp = sub.add_parser("record-pins"); rp.add_argument("source"); rp.add_argument("--out", default=str(PINS_PATH))
    args = parser.parse_args(argv)
    if args.command == "status":
        print(image_status(args.source))
        return 0
    if args.command == "record-pins":
        doc = record_pins(args.source, args.out, progress=lambda m, d, t: print(f"  {m}", flush=True))
        print("PINS_OK", len(doc["bundles"]), len(doc["crowd"]))
        return 0
    say = lambda m, d, t: print(f"  {m}", flush=True)  # noqa: E731
    if args.command == "build-bundles":
        out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
        info = {}
        for name, (skin, model, i) in build_all(args.source, progress=say).items():
            (out / name).write_bytes(model)
            info[name] = i
        (out / "build.json").write_text(json.dumps(info, indent=1) + "\n", newline="\n")
        print("MODEL_BUNDLES_OK", len(info))
        return 0
    receipt = apply_lab_disc(args.disc, args.source, progress=say)
    Path(str(args.disc) + ".u5-model.json").write_text(json.dumps(receipt, indent=1) + "\n", newline="\n")
    print("U5_MODEL_APPLIED", len(receipt["bundles"]))
    return 0



# ------------------------------------------------------------------------------------------------ intro cameras

#: The intro_cameras SCNE (PROVED OFFLINE, retail s18/s19 bundles): five camera records in the aux60 table (0x60 each:
#: +0x00 name, +0x10 a 4x4 rest matrix whose rows are right, up and back (forward = -row 2) and the position in
#: centimetres, +0x50 the field of view in degrees) and ten channels in the aux14 table, two per camera: a constant
#: channel on the field of view and a matrix channel. A matrix channel's +0x08 word lists its components (bits 0-2 the
#: translation, 6-8 the rotation about x (pitch), y (yaw) and z (roll)) and which of them are constant (bits 12-23);
#: its data holds a float per constant component and a (count, time pointer, segment pointer) entry per animated one.
#: A segment is a cubic a t^3 + b t^2 + c t + d; the time words are ticks of 1/300 s (0x253C0 scales them by
#: 0.0033333); rotations are binary angles (65536 a turn): retail camera 1 rests at yaw 27045.5 = 148.6 degrees and
#: pitch -2548.8 = -14.0 degrees, exactly the angles its rest matrix encodes.
CAMERA_COMPONENTS = {0: "x", 1: "y", 2: "z", 6: "pitch", 7: "yaw", 8: "roll"}
BAM = 65536.0 / 360.0


def camera_matrix(x, y, z, yaw_deg, pitch_deg):
    """Rest matrix rows (right, up, back, position) of a camera at (x, y, z) cm with yaw and pitch in degrees."""
    Y, P = math.radians(yaw_deg), math.radians(pitch_deg)
    right = (math.cos(Y), 0.0, -math.sin(Y), 0.0)
    upv = (math.sin(Y) * math.sin(P), math.cos(P), math.cos(Y) * math.sin(P), 0.0)
    back = (math.sin(Y) * math.cos(P), -math.sin(P), math.cos(Y) * math.cos(P), 0.0)
    return right, upv, back, (x, y, z, 1.0)


def look_angles(eye, target):
    """(yaw, pitch) in degrees for a camera at ``eye`` looking at ``target`` (forward = -back)."""
    f = np.asarray(target, float) - np.asarray(eye, float)
    f /= math.np_norm(f)
    return math.degrees(math.atan2(-f[0], -f[2])), math.degrees(math.asin(f[1]))


def parse_cameras(decoded):
    """{'cameras': [(offset, name)], 'channels': [dict]} of a retail intro_cameras scene."""
    buf = bytes(decoded)
    rel = sb._rel
    desc = rel(buf, 0x14)
    n14, p14 = struct.unpack_from("<I", buf, desc + 0x0C)[0], rel(buf, desc + 0x10)
    n60, p60 = struct.unpack_from("<I", buf, desc + 0x3C)[0], rel(buf, desc + 0x40)
    cams = [(p60 + i * 0x60, sb._utf16z(buf, rel(buf, p60 + i * 0x60))) for i in range(n60)]
    channels = []
    for i in range(n14):
        o = p14 + i * 0x14
        h, _w4, w8 = struct.unpack_from("<III", buf, o)
        target, data = rel(buf, o + 0x0C), rel(buf, o + 0x10)
        cam = next(k for k, (co, _n) in enumerate(cams) if co <= target < co + 0x60)
        present, const = w8 & 0xFFF, (w8 >> 12) & 0xFFF
        at = data
        comps = []
        for bit in range(12):
            m = 1 << bit
            if not present & m:
                continue
            if const & m:
                comps.append(dict(bit=bit, const=at))
                at += 4
            else:
                count = struct.unpack_from("<I", buf, at)[0]
                comps.append(dict(bit=bit, count=count, times=rel(buf, at + 4), segs=rel(buf, at + 8)))
                at += 12
        channels.append(dict(index=i, hash=h, camera=cam, field=target - cams[cam][0], comps=comps))
    return dict(cameras=cams, channels=channels)


def write_curve(out, comp, shot, label, start):
    """One animated component of an intro camera as a steady movement over its whole 8 s, in place.

    A shot's ``move`` is what the game plays: ``at`` (the second at which the camera stands exactly in the designed
    ``eye``/``target`` pose) and one speed per animated component (m/s for x, y, z; degrees/s for pitch, yaw). Every
    segment of the curve gets the same speed and starts where the one before it ends (READ IN CODE, 0x24F90: ``times``
    holds count + 1 borders in 1/300 s, the segment's own clock starts at 0, past the last border the value holds).
    Without ``move`` the older rule stays: ``rates`` from the start pose, and a curve of several segments stands still.
    ``rates`` is also the path the environment kit keeps clear, so ``move`` never changes a model's geometry."""
    unit = 100.0 if label in ("x", "y", "z") else BAM
    move = shot.get("move")
    if move is None:
        speed, first = (shot.get("rates", {}).get(label, 0.0) if comp["count"] == 1 else 0.0), float(start)
    else:
        speed = move.get(label, 0.0)
        first = float(start) - speed * unit * move["at"]
    for seg in range(comp["count"]):
        tick = struct.unpack_from("<H", out, comp["times"] + 2 * seg)[0]
        struct.pack_into("<4f", out, comp["segs"] + 16 * seg, 0.0, 0.0, float(speed / 300.0 * unit),
                         float(first + speed * unit * tick / 300.0))


def with_moves(shots, moves):
    """The shots with their ``move`` (None: the shot keeps its ``rates``)."""
    sb.require(len(shots) == len(moves), "one move per shot")
    return [dict(shot, move=move) if move else shot for shot, move in zip(shots, moves)]


def write_cameras(decoded, shots):
    """Same-layout rewrite of an intro_cameras scene: every camera keeps its record, channel structure and time words;
    only the rest matrices, the fields of view, the constant components and the segment coefficients change.

    ``shots`` is a list of five dicts: eye (m), yaw, pitch, fov (degrees), and per animated component a rate
    (x/y/z in m per second, pitch/yaw/roll in degrees per second). A component the retail channel keeps constant
    takes its start value; a component the channel lacks follows the rest matrix.
    """
    info = parse_cameras(decoded)
    out = bytearray(decoded)
    for k, ((co, name), shot) in enumerate(zip(info["cameras"], shots)):
        ex, ey, ez = (v * 100.0 for v in shot["eye"])
        rows = camera_matrix(ex, ey, ez, shot["yaw"], shot["pitch"])
        for r, row in enumerate(rows):
            struct.pack_into("<4f", out, co + 0x10 + 16 * r, *row)
        struct.pack_into("<f", out, co + 0x50, float(shot["fov"]))
        start = dict(x=ex, y=ey, z=ez, pitch=shot["pitch"] * BAM, yaw=shot["yaw"] * BAM, roll=0.0)
        for ch in (c for c in info["channels"] if c["camera"] == k):
            if ch["field"] == 0x50:
                for comp in ch["comps"]:
                    sb.require("const" in comp, f"{name}: animated field of view")
                    struct.pack_into("<f", out, comp["const"], float(shot["fov"]))
                continue
            sb.require(ch["field"] == 0x10, f"{name}: channel on an unknown field")
            for comp in ch["comps"]:
                label = CAMERA_COMPONENTS[comp["bit"]]
                if "const" in comp:
                    struct.pack_into("<f", out, comp["const"], float(start[label]))
                    continue
                sb.require("move" in shot or comp["count"] == 1, f"{name}: a curve of several segments needs a move")
                write_curve(out, comp, shot, label, start[label])
    return bytes(out)


#: DESIGN: the MetLife flyover. Retail speeds for scale: camera 1 drifts at 7.8 m/s and pans 5 degrees a second.
#: Every eye is checked against the model's geometry in the offline previews.
METLIFE_SHOTS = [
    # 1: exterior, south-west, 95 m up: the south facade with the MetLife mark, the west letters and the Solar Ring
    dict(eye=(130.0, 95.0, -235.0), target=(-5.0, 30.0, 10.0), fov=30.0,
         rates=dict(x=-3.0, y=-1.2, z=5.5, pitch=-0.6, yaw=1.6)),
    # 2: the west 200-level front, a dolly north looking across at the east stack and the ring letters
    dict(eye=(66.0, 27.0, -38.0), target=(-80.0, 30.0, -20.0), fov=25.0, rates=dict(z=6.5, pitch=0.3, yaw=-1.5)),
    # 3: a crane up over the south end: the north boards, the MetLife mark and the ring
    dict(eye=(0.0, 22.0, -96.0), target=(0.0, 24.0, 60.0), fov=25.0, rates=dict(y=6.5, pitch=-1.2, yaw=0.0)),
    # 4: field level at the north-west corner, a pan across the east stands
    dict(eye=(30.0, 3.5, 58.0), target=(-60.0, 18.0, 20.0), fov=25.0, rates=dict(yaw=-4.0)),
    # 5: high over the south-east upper deck, in toward midfield: the bowl below with the north end's stands
    dict(eye=(-62.0, 92.0, -98.0), target=(20.0, 5.0, 25.0), fov=25.0,
         rates=dict(x=5.0, y=0.0, z=0.0, pitch=0.3, yaw=0.6, roll=0.0)),
]
#: what the game plays over each shot's 8 s (``write_curve``): the 2004 cameras' kind of speed; None keeps ``rates``
METLIFE_MOVES = [
    dict(at=4, y=5, z=2.5, yaw=-2.48),
    None,
    dict(at=4, yaw=-2.8),
    None,
    None,
]
METLIFE_SHOTS = with_moves(METLIFE_SHOTS, METLIFE_MOVES)


def metlife_shots():
    out = []
    for s in METLIFE_SHOTS:
        yaw, pitch = look_angles(s["eye"], s["target"])
        out.append(dict(s, yaw=yaw, pitch=pitch))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
