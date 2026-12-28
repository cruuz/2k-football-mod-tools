#!/usr/bin/env python3
"""Bake the stadium light of any stadium bundle (offline; needs numba and scipy). See LIGHT_USAGE.md of the job.

    python3 tools/nfl2k5_stadium_light_bake.py s10 --disc DISC.iso --out DIR          bake s10's nine bundles
    python3 tools/nfl2k5_stadium_light_bake.py s10 --bundles FOLDER --out DIR         the same from sNNtw.iff files
    python3 tools/nfl2k5_stadium_light_bake.py --pack DIR                             DIR's lights -> data/.../sNN.png + sNN.json

Method. Every lit triangle gets sample points by area; each point gathers the sky and the light bounced off everything
it sees (cosine-weighted rays through a BVH; trusses, netting and clear roofs let their share through), the sun over
a small cone and every floodlight with its own shadow. The colours stored at the vertices are then the least-squares
fit of those samples over the triangles, welded where a surface is smooth, so an edge of shade crosses a big triangle
without banding and a vertex that happens to sit inside a wall does not go black.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import numpy as np  # noqa: E402

import nfl2k5_stadium_light_trace as tr  # noqa: E402
from mod_editor.core import nfl2k5_modern_metlife as ml  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402
from mod_editor.core import nfl2k5_stadium_light as sl  # noqa: E402
from mod_editor.core import nfl2k5_stadium_shadow as shadow  # noqa: E402

CODES = ("dd", "dr", "ds", "ad", "ar", "as", "nd", "nr", "ns")
RAYS, FAR = 96, 230.0
PROP_SHAPE = re.compile(r"^(sideline|pyG|yard|banners_|Bench)", re.I)
PROP_MATERIAL = re.compile(r"^(sideline_(?!wall|fence)|Bench|Fan$|Heater|Ice_bag|Snow$|towels|pylon|yardfront|yardside|gatorade|duffle|telex|"
                           r"trash|trunk|CART|CAMERA|foldChair|communications|table1|tarp|replayArea|props|camera_stand)", re.I)
SKIP_MATERIAL = re.compile(r"^(env_|LIGHT_|digit|jumbo|lite|light|flag)|_sky$|sky$|skyline|_tw_|flare", re.I)
NO_CAST = re.compile(r"^(env_|crowd|flag|digit|LIGHT_.*(lite|light)|lite|light)|_sky$|sky$|skyline|_tw_|flare|rail", re.I)
LAMP_MATERIAL = re.compile(r"(^|_)(lite|light|lights|lamp)s?\w{0,3}$", re.I)
SEAT = re.compile(r"seat|crowd|^chair", re.I)
#: a stadium built by our own models carries no painted dirt worth keeping
MODEL_MATERIAL = re.compile(r"^[a-z]{2,3}_(seat_(back|front|mid)|concrete|roof_under)$")
#: what gives light of its own (boards, lit signs, windows): never falls into shade
GLOW = re.compile(r"sign|(^|_)ad[_s]?_?(bb)?\d|adb|adbanner|score(?!rail)|board(?!_back)|suite|window|glass|screen|ribbon|_led|bigwallbanner", re.I)


# --- the scene ------------------------------------------------------------------------------------------------------

def triangles(words, primary):
    out = []
    try:
        prims = sb.decode_words(words[:4 * primary])
    except Exception:  # noqa: BLE001
        return np.zeros((0, 3), np.int32)
    for mode, ix in prims:
        if mode == 6:
            out += [(ix[k + 1], ix[k], ix[k + 2]) if k % 2 else (ix[k], ix[k + 1], ix[k + 2]) for k in range(len(ix) - 2)]
        elif mode == 5:
            out += [tuple(ix[k:k + 3]) for k in range(0, len(ix) - 2, 3)]
        elif mode == 7:
            out += [(ix[0], ix[k], ix[k + 1]) for k in range(1, len(ix) - 1)]
        elif mode == 8:
            for k in range(0, len(ix) - 3, 4):
                out += [(ix[k], ix[k + 1], ix[k + 2]), (ix[k], ix[k + 2], ix[k + 3])]
        elif mode == 9:
            for k in range(0, len(ix) - 3, 2):
                out += [(ix[k], ix[k + 1], ix[k + 3]), (ix[k], ix[k + 3], ix[k + 2])]
    a = np.asarray([t for t in out if len(set(t)) == 3], np.int32).reshape(-1, 3)
    return a


class Part:
    """One submesh: global vertex rows, material, mean texture colour (linear) and cover."""
    __slots__ = ("scene", "shape", "material", "tris", "albedo", "cover", "prop", "vrange", "uv", "mask")


def load(data):
    """{scene: (rec, decoded, positions in metres (n, 3), colours (n, 4) BGRA, [Part])}, lamp markers."""
    tx = ml._tools()[0]
    out, lamps = {}, []
    for name, chunk in ml.bundle_scenes(data).items():
        if name not in sl.SCENES:
            continue
        rec, decoded = ml._scene(data, chunk)
        sc = sb.parse(decoded, chunk.system_bytes, secondary=True)
        slots = sl.colour_slots(rec)
        base, P, k = {}, [], 0
        for (sname, n, (at, stride), _c), shape in zip(slots, sc.shapes):
            sl.require(shape.name == sname and shape.vertex_count == n, "shape order")
            P.append(np.frombuffer(bytes(shape.streams[0]), "<f4").reshape(n, -1)[:, :3] / 100.0)
            base[id(shape)] = (k, n)
            k += n
        looks, holes = {}, {}
        for i, t in enumerate(sc.textures):
            w, h = t.width, t.height
            pal = np.frombuffer(t.palette, np.uint8).reshape(256, 4)
            use = np.bincount(np.frombuffer(bytes(t.pixels[:w * h]), np.uint8), minlength=256)
            a = pal[:, 3] / 255.0
            lin = (pal[:, 2::-1] / 255.0) ** 2.2
            wa = use * a
            if a.min() < .5:                                               # see-through: its holes, for the field's shadows
                holes[i] = a[np.frombuffer(tx.unswizzle_2d(bytes(t.pixels[:w * h]), w, h, 1), np.uint8).reshape(h, w)].astype(np.float32)
            looks[i] = ((lin * wa[:, None]).sum(0) / max(wa.sum(), 1e-9), float(wa.sum() / use.sum()))
        parts = []
        for shape in sc.shapes:
            k0, n = base[id(shape)]
            uv = None
            if holes and shape.stride(1) == 10:
                raw = np.frombuffer(bytes(shape.streams[1]), np.dtype([("c", "u1", 4), ("uv", "<i2", 2), ("s", "<i2")]))
                su, sv, ou, ov = struct.unpack_from("<4f", shape.record, 0x30)
                uv = raw["uv"] / 32767.0 * (su, sv) + (ou, ov)
            for sub in shape.submeshes:
                t = triangles(sub.words, struct_u16(sub.record, 0x7C))
                if not len(t):
                    continue
                p = Part()
                m = sc.materials[sub.material]
                p.scene, p.shape, p.material, p.tris, p.vrange = name, shape.name, m.name or "", t + k0, (k0, k0 + n)
                p.albedo, p.cover = looks.get(m.texture, (np.array([.3, .3, .3]), 1.0))
                p.prop = False
                p.mask = holes.get(m.texture) if uv is not None else None
                p.uv = None if p.mask is None else uv * struct.unpack_from("<2f", m.record, 0x20) + struct.unpack_from("<2f", m.record, 0x28)
                parts.append(p)
        out[name] = (rec, decoded, np.concatenate(P).astype(np.float64), sl.read_colours(rec, decoded), parts)
        if name == "stadium":
            lamps = [np.array(np.frombuffer(bytes(m.record[0x10:0x1C]), "<f4")) / 100.0 for m in sc.markers if "light" in m.name.lower()]
    P = out["stadium"][2]
    for p in out["stadium"][4]:
        box = P[p.vrange[0]:p.vrange[1]]
        flat = np.abs(box).max(0)
        p.prop = bool(PROP_SHAPE.match(p.shape) or PROP_MATERIAL.match(p.material) or
                      (box[:, 1].max() < 4.2 and flat[0] < 44 and flat[2] < 66 and p.material != "crowd"))
    return out, lamps


def struct_u16(record, at):
    return int.from_bytes(record[at:at + 2], "little")


# --- the sun, the sky and the lamps -----------------------------------------------------------------------------------

def sun_world(lat, lon, utc, month, day, hour):
    """(elevation, compass azimuth) in degrees at local standard clock time ``hour`` (NOAA's short formulas)."""
    doy = (30.6 * ((month + 9) % 12) + 59 + day) % 365
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
    eqt = 229.18 * (.000075 + .001868 * math.cos(g) - .032077 * math.sin(g) - .014615 * math.cos(2 * g) - .040849 * math.sin(2 * g))
    dec = (.006918 - .399912 * math.cos(g) + .070257 * math.sin(g) - .006758 * math.cos(2 * g) + .000907 * math.sin(2 * g)
           - .002697 * math.cos(3 * g) + .00148 * math.sin(3 * g))
    ha = math.radians((hour * 60 + eqt + 4 * lon - 60 * utc) / 4 - 180)
    la = math.radians(lat)
    se = math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)
    el = math.asin(se)
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(ha))
    return math.degrees(el), math.degrees(az) % 360


def scene_sun(row, table, tod):
    """Unit vector to the sun in the scene's frame. The date is the table's (late October); 4 pm kickoffs are lit at 5."""
    month, day = table["date"]
    hour = table["kickoff_hours"][tod][str(row["utc"])]
    el, az = sun_world(*row["latlon"], row["utc"] + (0 if row.get("no_dst") else 1), month, day, hour)      # daylight time in October
    el = max(el, 11.0)
    a = math.radians(row["field_bearing"] - az)                               # +x points to field_bearing - 90
    e = math.radians(el)
    return np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)]), el, az


#: per lighting: sun colour at normal incidence, sky irradiance on an open flat surface, sky kind, lamp level (field
#: irradiance), exposure. Irradiance 1 at exposure 1 is a vertex colour of 255.
LOOK = {
    "dd": dict(sun=(1.02, .92, .76), sky=(.095, .125, .175), kind="clear", lamp=0.0, expose=1.22),
    "ad": dict(sun=(1.05, .84, .56), sky=(.115, .13, .17), kind="clear", lamp=.10, expose=1.36),
    "dr": dict(sun=None, sky=(.56, .60, .66), kind="cloud", lamp=.16, expose=1.05),
    "ar": dict(sun=None, sky=(.40, .44, .50), kind="cloud", lamp=.28, expose=1.10),
    "ds": dict(sun=None, sky=(.62, .66, .72), kind="cloud", lamp=.14, expose=1.05),
    "as": dict(sun=None, sky=(.46, .50, .56), kind="cloud", lamp=.26, expose=1.10),
    "nd": dict(sun=None, sky=(.006, .008, .016), kind="cloud", lamp=1.0, expose=1.0),
    "nr": dict(sun=None, sky=(.012, .014, .022), kind="cloud", lamp=1.0, expose=1.0),
    "ns": dict(sun=None, sky=(.016, .018, .026), kind="cloud", lamp=1.0, expose=1.0),
}
LAMP_RGB = np.array([.97, .99, 1.03])
TURF, SNOW_TURF = np.array([.10, .17, .055]), np.array([.62, .64, .68])


def sky_table(codes, suns):
    """(32, 64, 3 * channels) radiance by direction (elevation over the full sphere, azimuth)."""
    e = ((np.arange(32) + .5) / 32 - .5) * 2
    a = ((np.arange(64) + .5) / 64 - .5) * 2 * np.pi
    ce = np.sqrt(1 - e * e)
    D = np.stack([ce[:, None] * np.sin(a)[None], np.repeat(e[:, None], 64, 1), ce[:, None] * np.cos(a)[None]], -1)
    up = np.maximum(D[..., 1], 0)
    out = np.zeros((32, 64, 3 * len(codes)))
    for k, code in enumerate(codes):
        look = LOOK[code]
        if look["kind"] == "clear":
            w = .75 + .55 * (1 - up) ** 2 + 1.1 * np.maximum(D @ suns[code[0]], 0) ** 6
        else:
            w = (1 + 2 * up) / 3
        w = np.where(e[:, None] > 0, w, .12)
        flat = (w * up).sum() / up.sum()
        out[..., 3 * k:3 * k + 3] = (w / flat)[..., None] * np.array(look["sky"])
    return out


def lamp_set(P, parts, markers, roofed):
    """(positions, aims, source): the stadium's own lamps (flare markers, else its lamp geometry), else a rim of them."""
    pts, source = [], "markers"
    if len(markers) >= 6:
        pts = np.asarray(markers)
    else:
        source = "geometry"
        got = [P[p.tris].mean(1) for p in parts if not p.prop and LAMP_MATERIAL.search(p.material)]
        pts = np.concatenate(got) if got else np.zeros((0, 3))
        pts = pts[(pts[:, 1] > 22) & (np.abs(pts[:, 0]) < 130) & (np.abs(pts[:, 2]) < 170)]
    if len(pts) < 6:
        source = "rim"
        crowd = np.concatenate([P[p.tris].reshape(-1, 3) for p in parts if p.material == "crowd"])
        top, hx, hz = np.percentile(crowd[:, 1], 99) + 14, np.percentile(np.abs(crowd[:, 0]), 97), np.percentile(np.abs(crowd[:, 2]), 97)
        pts = np.array([(sx * hx, top, z * hz) for sx in (-1, 1) for z in np.linspace(-.8, .8, 9)])
    if len(pts) > 28:                                  # farthest-point thinning keeps the spread
        keep = [int(np.argmax(pts[:, 1]))]
        d = np.linalg.norm(pts - pts[keep[0]], axis=1)
        while len(keep) < 28:
            keep.append(int(np.argmax(d)))
            d = np.minimum(d, np.linalg.norm(pts - pts[keep[-1]], axis=1))
        pts = pts[sorted(keep)]
    # the lamp hangs a little inside and below the housing it is drawn on
    inward = -pts * np.array([1, 0, 1]) / np.maximum(np.linalg.norm(pts[:, [0, 2]], axis=1), 1)[:, None]
    pts = pts + inward * 1.2 - np.array([0, .8, 0])
    aim = np.stack([-.25 * pts[:, 0], np.zeros(len(pts)), np.clip(pts[:, 2], -60, 60) * .55], 1) - pts
    aim /= np.linalg.norm(aim, axis=1)[:, None]
    return pts, aim, source


# --- the bake --------------------------------------------------------------------------------------------------------

def hammersley(n):
    i = np.arange(n)
    r, f, k = np.zeros(n), .5, i.copy()
    while k.any():
        r += f * (k & 1)
        k >>= 1
        f /= 2
    return np.stack([(i + .5) / n, r], 1)


def sample(T, per_m2, lo, hi):
    """(triangle index, barycentric (n, 3)) sample points by area on a fixed low-discrepancy sequence."""
    area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    n = np.clip(np.ceil(area * per_m2), lo, hi).astype(int)
    owner = np.repeat(np.arange(len(T)), n)
    j = np.arange(len(owner)) - np.repeat(np.cumsum(n) - n, n) + 1
    u, v = (j * .7548776662466927) % 1, (j * .5698402909980532) % 1
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return owner, np.stack([1 - u - v, u, v], 1), area, n


def clear_share(row, material):
    for pattern, share in (row.get("clear") or {}).items():
        if re.search(pattern, material):
            return share
    return None


class Bake:
    def __init__(self, data, row, table, codes, *, rays=RAYS, say=print):
        self.scenes, markers = load(data)
        self.codes, self.row, self.table, self.say = codes, row, table, say
        rec, _dec, P, _C, parts = self.scenes["stadium"]
        self.suns = {t: scene_sun(row, table, t)[0] for t in "da"}
        roofed = row["roof"] != "open"
        K = len(codes)
        # what casts: everything solid inside the building, the field, and see-through materials by their cover
        T, alb, tau, glow, thin = [], [], [], [], []
        self.lattice = []                                 # see-through parts, cast strut by strut on the field
        for p in parts:
            if p.prop or NO_CAST.search(p.material):
                continue
            t = P[p.tris]
            here = (np.abs(t[:, :, 0]).max(1) < FAR) & (np.abs(t[:, :, 2]).max(1) < FAR) & (t[:, :, 1].max(1) > .2)
            t = t[here]
            if not len(t):
                continue
            share = clear_share(row, p.material)
            fine = share is None and p.cover <= .93 and p.mask is not None
            if fine:
                self.lattice.append((t, p.uv[p.tris[here] - p.vrange[0]], p.mask))
            thin.append(np.full(len(t), fine))
            T.append(t)
            alb.append(np.repeat(np.clip(p.albedo, .02, .75)[None], len(t), 0))
            tau.append(np.full(len(t), share if share is not None else (0.0 if p.cover > .93 else 1 - p.cover)))
            glow.append(np.full(len(t), 1.0 if share is not None else 0.0))
        gx, gz = np.linspace(-46, 46, 8), np.linspace(-76, 76, 12)
        q = [((gx[i], 0, gz[j]), (gx[i + 1], 0, gz[j]), (gx[i + 1], 0, gz[j + 1]), (gx[i], 0, gz[j + 1])) for i in range(7) for j in range(11)]
        turf = np.array([tri for a, b, c, d in q for tri in ((a, b, c), (a, c, d))], float)
        out = 400.0
        ground = np.array([[(-out, -.3, -out), (out, -.3, -out), (out, -.3, out)], [(-out, -.3, -out), (out, -.3, out), (-out, -.3, out)]])
        n_solid = sum(map(len, T))
        T = np.concatenate(T + [turf, ground])
        alb = np.concatenate(alb + [np.repeat(TURF[None], len(turf), 0), np.full((2, 3), .16)])
        tau = np.concatenate(tau + [np.zeros(len(turf) + 2)])
        glow = np.concatenate(glow + [np.zeros(len(turf) + 2)])
        order, self.bounds, self.links = tr.build(T)
        T, alb, tau, glow = T[order], alb[order], tau[order], glow[order]
        self.tau_field = np.where(np.concatenate(thin + [np.zeros(len(turf) + 2, bool)])[order], 1.0, tau).astype(float)
        is_turf = (order >= n_solid) & (order < n_solid + len(turf))
        self.A, self.E1, self.E2, self.tau = T[:, 0].copy(), (T[:, 1] - T[:, 0]).copy(), (T[:, 2] - T[:, 0]).copy(), tau.astype(float)
        self.sky = sky_table(codes, self.suns)
        self.H = hammersley(rays)
        self.L, self.aim, source = lamp_set(P, parts, markers, roofed)
        self.power = np.ones(len(self.L))
        # lamp power: the field's mean irradiance is 1
        X, Z = np.meshgrid(np.linspace(-22, 22, 7), np.linspace(-50, 50, 11))
        FO = np.stack([X.ravel(), np.full(X.size, .1), Z.ravel()], 1)
        up = np.tile([0., 1., 0.], (len(FO), 1))
        e = self.lamp_light(FO, up, np.zeros(len(FO)))
        self.power = np.full(len(self.L), 1 / e.mean())
        say(f"  lamps {len(self.L)} from {source}, field evenness {e.min() / e.mean():.2f}..{e.max() / e.mean():.2f}; occluders {len(T)}")
        # two bounces between the triangles
        c = T.mean(1)
        n = np.cross(self.E1, self.E2)
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        s = np.sign((n * (np.array([0, 14., 0]) - c)).sum(1))
        n *= np.where(s == 0, 1, s)[:, None]
        n[np.abs(c[:, 1]) < .5] = (0, 1, 0)
        albk = np.repeat(alb[:, None, :], K, 1)
        for k, code in enumerate(codes):
            if code[1] == "s":
                albk[is_turf, k] = SNOW_TURF
        self.rad = np.zeros((len(T), 3 * K))
        direct = self.direct(c + n * .08, n, np.zeros(len(T)))
        # a clear or translucent roof passes the day on as a glow of its own, both ways
        sky_flat = np.stack([np.array(LOOK[code]["sky"]) + (np.array(LOOK[code]["sun"]) * self.suns[code[0]][1] * .75 if LOOK[code]["sun"] else 0) for code in codes])
        glow_rad = glow[:, None] * (sky_flat * float(row.get("glow", .22))).reshape(1, -1)
        for _ in range(2):
            g, _near = self.hemisphere(c + n * .08, n, self.H[::3].copy())
            self.rad = (albk.reshape(len(T), -1) * (g + direct)) + glow_rad

    def hemisphere(self, O, N, H):
        out, near = np.zeros((len(O), 3 * len(self.codes))), np.zeros(len(O))
        rot = (np.arange(len(O)) * .6180339887498949) % 1
        tr.gather(O.copy(), N.copy(), H, rot, self.A, self.E1, self.E2, self.tau, self.bounds, self.links, self.rad, self.sky, out, near)
        return out, near

    def sun_share(self, O, tod, spread=.012, tau=None):
        s = self.suns[tod]
        a = np.cross(s, [0., 1., .3])
        a /= np.linalg.norm(a)
        b = np.cross(s, a)
        D = np.stack([s + spread * r * (a * math.cos(w) + b * math.sin(w)) for r, w in ((0, 0), (.8, .5), (.8, 2.6), (.8, 4.7))])
        D /= np.linalg.norm(D, axis=1)[:, None]
        out = np.zeros(len(O))
        tr.shadow(O.copy(), D, self.A, self.E1, self.E2, self.tau if tau is None else tau, self.bounds, self.links, out)
        return out

    def lamp_light(self, O, N, wrap):
        out = np.zeros(len(O))
        spill = float(self.row.get("spill", .09 if self.row["roof"] == "open" else .22))
        tr.lamps(O.copy(), N.copy(), wrap, self.L, self.aim, self.power, spill, self.A, self.E1, self.E2, self.tau, self.bounds, self.links, out)
        return out

    def direct(self, O, N, wrap, sun=True):
        """(n, 3 * channels) sun plus lamps."""
        out = np.zeros((len(O), 3 * len(self.codes)))
        lamp = self.lamp_light(O, N, wrap)
        share = {t: self.sun_share(O, t) * np.maximum((N @ self.suns[t] + wrap) / (1 + wrap), 0)
                 for t in {c[0] for c in self.codes if LOOK[c]["sun"] and sun}}
        for k, code in enumerate(self.codes):
            look = LOOK[code]
            # under a closed roof the lamps carry the day; under a clear one the sun does and the lamps only fill
            level = look["lamp"] if self.row["roof"] == "open" else max(look["lamp"], .8 if self.row["roof"] == "fixed" else .14)
            e = lamp[:, None] * LAMP_RGB * level
            if look["sun"] and sun:
                e = e + share[code[0]][:, None] * np.array(look["sun"])
            out[:, 3 * k:3 * k + 3] = e
        return out

    def light(self, O, N, wrap):
        g, near = self.hemisphere(O, N, self.H)
        return g + self.direct(O, N, wrap), near

    # -- one scene's vertices

    def fit(self, scene):
        """(irradiance per vertex (n, channels, 3), use mask, kind per vertex)."""
        from scipy.sparse import coo_matrix, diags
        from scipy.sparse.linalg import splu
        _rec, _dec, P, _C, parts = self.scenes[scene]
        K3 = 3 * len(self.codes)
        rows = [p for p in parts if scene == "field" or not (p.prop or SKIP_MATERIAL.search(p.material))]
        T = np.concatenate([p.tris for p in rows])
        seat = np.concatenate([np.full(len(p.tris), bool(SEAT.search(p.material))) for p in rows])
        crowd = np.concatenate([np.full(len(p.tris), p.material == "crowd") for p in rows])
        shine = np.concatenate([np.full(len(p.tris), bool(GLOW.search(p.material))) for p in rows])
        clear = np.concatenate([np.full(len(p.tris), clear_share(self.row, p.material) is not None) for p in rows])
        inside = (np.abs(P[T][:, :, 0]).max(1) < FAR) & (np.abs(P[T][:, :, 2]).max(1) < FAR)
        T, seat, crowd, shine, clear = T[inside], seat[inside], crowd[inside], shine[inside], clear[inside]
        X = P[T]
        n = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
        size = np.linalg.norm(n, axis=1)
        good = size > 1e-6
        T, seat, crowd, shine, clear, X, n = T[good], seat[good], crowd[good], shine[good], clear[good], X[good], n[good] / size[good][:, None]
        c = X.mean(1)
        if scene == "field":
            n = np.tile([0., 1., 0.], (len(T), 1))
        else:
            n *= self.winding                             # the drawn side
            people = np.array([0, 5., 0]) - c
            people[:, 1] = 0
            people /= np.maximum(np.linalg.norm(people, axis=1), 1e-9)[:, None]
            soft = np.array([0, 1., 0]) + .6 * people
            soft /= np.linalg.norm(soft, axis=1)[:, None]
            n = np.where(seat[:, None], soft, n)
        owner, bary, area, count = sample(X, .12 if scene != "field" else .5, 3, 40 if scene != "field" else 24)
        N = n[owner]
        O = (X[owner] * bary[..., None]).sum(1) + N * .06
        O[:, 1] += np.where(crowd[owner], .55, np.where(seat[owner], .25, 0))
        if scene == "field":
            O[:, 1] = .12
        E, near = self.light(O, N, np.where(seat[owner], .35, 0.0))
        E = np.maximum(E, 1e-5) ** (1 / 2.2)                # fit what the eye sees
        # weld: the same place, a like direction and the same sort of surface share one unknown
        corner = T.reshape(-1)
        nc = np.repeat(n, 3, 0)
        q = np.round(P[corner] / .02).astype(np.int64)
        d = np.round(nc * 1.45).astype(np.int64)
        key = np.concatenate([q, d, np.repeat(seat, 3)[:, None].astype(np.int64) + 2 * np.repeat(crowd, 3)[:, None]], 1)
        _u, unk = np.unique(key, axis=0, return_inverse=True)
        unk = unk.reshape(-1, 3)
        m = int(unk.max()) + 1
        w = (area[owner] / count[owner]) * np.where(near > .55, .01, 1.0)
        if scene == "field":                              # the ground runs on under the stands: what nobody sees must not set it
            S = (X[owner] * bary[..., None]).sum(1)
            w *= np.where(np.maximum(np.abs(S[:, 0]) - 26.3, np.abs(S[:, 2]) - 56.8) < 10, 1.0, .02)
        B = coo_matrix(((bary * np.sqrt(w)[:, None]).ravel(), (np.repeat(np.arange(len(owner)), 3), unk[owner].ravel())), (len(owner), m)).tocsr()
        a, b = unk[:, [0, 1, 2]].ravel(), unk[:, [1, 2, 0]].ravel()
        ew = np.repeat(area, 3) * .05 + 1e-5
        G = coo_matrix((np.concatenate([ew, ew, -ew, -ew]), (np.concatenate([a, b, a, b]), np.concatenate([a, b, b, a]))), (m, m)).tocsr()
        x = splu((B.T @ B + G + diags(np.full(m, 1e-7))).tocsc()).solve(B.T @ (E * np.sqrt(w)[:, None]))
        # no ringing past what the triangles round the vertex saw
        lo, hi = np.full((m, K3), 9.0), np.zeros((m, K3))
        ok = near <= .55
        for j in range(3):
            np.minimum.at(lo, unk[owner[ok], j], E[ok])
            np.maximum.at(hi, unk[owner[ok], j], E[ok])
        seen = hi[:, 0] > 0
        x[seen] = np.clip(x[seen], lo[seen], hi[seen])
        V = np.zeros((len(P), K3))
        cnt = np.zeros(len(P))
        np.add.at(V, corner, x[unk.ravel()])
        np.add.at(cnt, corner, 1)
        use = cnt > 0
        V[use] /= cnt[use][:, None]
        kind = np.zeros(len(P), np.int8)
        kind[corner[np.repeat(seat, 3)]] = 1
        kind[corner[np.repeat(crowd, 3)]] = 2
        kind[corner[np.repeat(shine, 3)]] = 3
        kind[corner[np.repeat(clear, 3)]] = 4
        self.say(f"  {scene}: {int(use.sum())} vertices, {len(owner)} samples, {m} unknowns, {int((~ok).sum())} buried samples")
        return V.reshape(len(P), -1, 3) ** 2.2, use, kind

    def field_sun(self, tod, sub):
        """(rows, columns) share of the sun on the field's texels. Solid things are traced; trusses, nets and other cut-out
        textures are laid on the grass along the sun, strut by strut, with the blur their distance gives."""
        from scipy.ndimage import gaussian_filter
        nz, nx, s, pad = sl.TURF_ROWS, sl.TURF_COLUMNS, self.suns[tod], 4 * sub
        step = shadow.TEXEL_M / sub
        x, z = (np.arange(nx * sub) + .5 - nx * sub / 2) * step, (np.arange(nz * sub) + .5 - nz * sub / 2) * step
        X, Z = np.meshgrid(x, z)
        O = np.stack([X.ravel(), np.full(X.size, .1), Z.ravel()], 1)
        out = self.sun_share(O, tod, spread=SUN_RADIUS, tau=self.tau_field).reshape(X.shape)
        layers = {}
        rows, cols = nz * sub + 2 * pad, nx * sub + 2 * pad
        for T, UV, mask in self.lattice:
            mh, mw = mask.shape
            far = T[:, :, 1] / s[1]                                              # way along the ray to the grass
            G = np.stack([(T[:, :, 0] - far * s[0]) / step + nx * sub / 2 - .5 + pad, (T[:, :, 2] - far * s[2]) / step + nz * sub / 2 - .5 + pad], -1)
            for g, uv, d in zip(G, UV, far.mean(1)):
                if d <= 0:
                    continue
                c0, r0 = np.maximum(np.ceil(g.min(0)), 0).astype(int)
                c1, r1 = np.minimum(np.floor(g.max(0)), (cols - 1, rows - 1)).astype(int)
                a, b = g[1] - g[0], g[2] - g[0]
                det = a[0] * b[1] - a[1] * b[0]
                if c1 < c0 or r1 < r0 or abs(det) < 1e-9:
                    continue
                U, V = np.meshgrid(np.arange(c0, c1 + 1) - g[0, 0], np.arange(r0, r1 + 1) - g[0, 1])
                p, q = (U * b[1] - V * b[0]) / det, (V * a[0] - U * a[1]) / det
                on = (p >= 0) & (q >= 0) & (p + q <= 1)
                if not on.any():
                    continue
                w = uv[0] + p[on][:, None] * (uv[1] - uv[0]) + q[on][:, None] * (uv[2] - uv[0])
                hole = mask[np.floor(w[:, 1] * mh).astype(int) % mh, np.floor(w[:, 0] * mw).astype(int) % mw]
                layer = layers.setdefault(int(d // 15), np.ones((rows, cols), np.float32))
                view = layer[r0:r1 + 1, c0:c1 + 1]
                view[on] = np.minimum(view[on], 1 - hole)                        # the two sides of one truss are one shade
        for k, layer in layers.items():
            layer = gaussian_filter(layer, max((k + .5) * 15 * SUN_RADIUS / 2 / step, .3), mode="nearest")
            out *= layer[pad:-pad, pad:-pad]
        return out.reshape(nz, sub, nx, sub).mean((1, 3))

    def turf(self, sub=4):
        """(rows, columns, channels, 3) light on the field at the texels of the game's shadow window."""
        nz, nx = sl.TURF_ROWS, sl.TURF_COLUMNS
        z = (np.arange(nz * sub) + .5) / sub - nz / 2
        x = (np.arange(nx * sub) + .5) / sub - nx / 2
        X, Z = np.meshgrid(x * shadow.TEXEL_M, z * shadow.TEXEL_M)
        O = np.stack([X.ravel(), np.full(X.size, .1), Z.ravel()], 1)
        N = np.tile([0., 1., 0.], (len(O), 1))
        E = self.direct(O, N, np.zeros(len(O)), sun=False).reshape(nz, sub, nx, sub, -1).mean((1, 3))
        for tod in {c[0] for c in self.codes if LOOK[c]["sun"]}:
            share = self.field_sun(tod, sub) * self.suns[tod][1]
            for k, code in enumerate(self.codes):
                if code[0] == tod and LOOK[code]["sun"]:
                    E[:, :, 3 * k:3 * k + 3] += share[:, :, None] * np.array(LOOK[code]["sun"])
        # the sky and the bounce change slowly: every fourth texel, then straight lines between
        from scipy.ndimage import zoom
        cz, cx = nz // 4, nx // 4
        X, Z = np.meshgrid(((np.arange(cx) + .5) * 4 - nx / 2) * shadow.TEXEL_M, ((np.arange(cz) + .5) * 4 - nz / 2) * shadow.TEXEL_M)
        O = np.stack([X.ravel(), np.full(X.size, .1), Z.ravel()], 1)
        g, _near = self.hemisphere(O, np.tile([0., 1., 0.], (len(O), 1)), self.H)
        g = zoom(g.reshape(cz, cx, -1), (4, 4, 1), order=1, mode="nearest", grid_mode=True)
        return (E + g).reshape(nz, nx, len(self.codes), 3)

    def find_winding(self):
        """+1 or -1: which way the game's front faces wind, told by the seats, stairs and floors (they face up)."""
        _r, _d, P, _C, parts = self.scenes["stadium"]
        up = 0.0
        for p in parts:
            if SEAT.search(p.material) and p.material != "crowd":
                X = P[p.tris]
                up += np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])[:, 1].sum()
        self.winding = 1.0 if up >= 0 else -1.0
        return up


# --- light to colours ------------------------------------------------------------------------------------------------

def display(E, expose):
    """Linear irradiance -> 0..1 with a soft shoulder, so sunlit concrete does not clip flat."""
    x = np.maximum(E, 0) * expose
    x = np.where(x > .8, .8 + .32 * (1 - np.exp(-(x - .8) / .32)), x)
    return np.clip(x, 0, 1) ** (1 / 2.2)


#: floors by kind of surface (other, seat, crowd, boards and windows, a clear roof seen from below): nothing on screen goes black, day or night
#: Seats and crowd: the darkest tenth of the crowd in six of the game's own open stadiums is at 150 of 255 by day, 106 late,
#: 64 at night. Buffalo by day in the running game (12/22): .69 reads 34..41 on screen in the shaded decks and a full 1.0
#: about 60, and the October 2026 photo has its shaded decks at three quarters of the lit ones, which is .82 (45 on screen).
#: Late likewise. Night: see CROWD_NIGHT. Concrete and roofs stay lower, so the shadow's edge stays sharp on the building.
FLOOR = {"d": (.38, .74, .82, .74, .98), "a": (.33, .70, .78, .74, .86), "n": (.30, .62, .68, .82, .17)}
#: open stadiums at night: the 2026 broadcasts from Baltimore, Green Bay and Seattle show the lower stands at 0.61..0.72 of the
#: grass, the upper rows at 0.28..0.67. The game's crowd pictures are far darker than real people, so seats and crowd get more
#: of the lamps' light than concrete does; in full light Buffalo's crowd still reaches only about half of the grass.
CROWD_NIGHT = 1.3
#: under a roof (seat, crowd): Minnesota's look, accepted on 12/22; at night evenly lit halls
HALL = {"d": (.62, .69), "a": (.60, .66), "n": (.26, .31)}
#: the stands sit below the field at night, as on a broadcast exposed for the players
STANDS = {"nd": .80, "nr": .80, "ns": .84}
#: late afternoon in the open: the game's own stadiums (six originals, vertex colours of the crowd by area) keep the sunlit
#: crowd at 209..223 of 255 where full noon light gives 253, so ours is dimmed to sit beside them
LATE_STANDS = .88
#: under a roof the same lamps light the stands far more: at U.S. Bank Stadium (Monday night game, October 2026) the
#: sideline crowd has 0.63..0.72 of the turf's brightness, the far end 0.43
ROOFED_STANDS = .84
CHROMA = .75


def colours(E, use, kind, code, scene, expose=None, roofed=False, turf_ref=None, sunny=False, clear=False):
    """(n, 3) colour steps (0..255, more where paint will darken it) of one lighting: light only, nothing of the disc's."""
    look = LOOK[code]
    rgb = display(E, (expose or look["expose"]) * (1 if scene == "field" else (ROOFED_STANDS if roofed and code in STANDS else STANDS.get(code, 1))))
    grey = rgb @ np.array([.3, .59, .11])
    if scene == "field":                                         # the apron: the field's own curve, or the sideline shows a step
        g = turf_keep(E @ GREY, code, turf_ref, sunny, clear)
        tint = 1 + (rgb / np.maximum(grey, 1e-6)[:, None] - 1) * .35 if code == "dd" else np.ones_like(rgb)
        out = np.clip(g[:, None] * np.minimum(tint / tint.max(1, keepdims=True), 1), 0, 1)
        return out * 255
    rgb = grey[:, None] * (1 + (rgb / np.maximum(grey, 1e-6)[:, None] - 1) * CHROMA)
    rgb[:, 1] = np.minimum(rgb[:, 1], GREEN_MOST * np.maximum(rgb[:, 0], rgb[:, 2]))
    if code[0] == "n" and not roofed:
        gain = np.where((kind == 1) | (kind == 2), CROWD_NIGHT, 1.0)
        gain = np.minimum(gain, np.maximum(1 / np.maximum(rgb.max(1), 1e-6), 1))      # no colour is cut off at white
        rgb, grey = rgb * gain[:, None], grey * gain
    if code == "ad" and not roofed:
        rgb, grey = rgb * LATE_STANDS, grey * LATE_STANDS
    lo = np.array(FLOOR[code[0]])[kind]
    if roofed:
        lo = np.where(kind == 1, HALL[code[0]][0], np.where(kind == 2, HALL[code[0]][1], lo))
    g = np.maximum(grey, 1e-6)
    rgb = rgb * ((g ** 4 + lo ** 4) ** .25 / g)[:, None]          # a soft toe: only the darkest corners are lifted
    return rgb * 255


#: the lit turf's own green, thrown up at a white roof, stops here: more of it reads as a green roof
GREEN_MOST = 1.03

#: how dark this module ever lets the turf go: the ball, the numbers and dark shirts must stay clear in the shade. The
#: game's last step shows x as 1.081 x - 20.7, so .64 (0.63 after turf_keep's toe) shows shaded turf by day at 0.56 of the
#: sunlit turf's brightness: 44 percent darker, inside the 40 to 50 wanted for open stadiums.
TURF_DARKEST = {"d": .64, "a": .62, "n": .74}
#: a clear roof: broadcasts of 1 pm games show a nearly even field, sunny photos show beams; beams stay a hint of both
TURF_DARKEST_CLEAR = {"d": .75, "a": .75, "n": .80}


#: sun and shade on turf in a photograph: at U.S. Bank Stadium the shade of the roof trusses falls to 0.50..0.60 of the
#: sunlit turf (photo r1, 1.6 m patches); the traced light there falls to about 0.65, so the display exponent is
SUN_CONTRAST = 1.3


GREY = np.array([.3, .59, .11])
#: the sun's half width in the sky, radians: how soft a strut's shade is at its distance
SUN_RADIUS = .00465
#: the percentile of the field's light that counts as fully lit: under a clear roof with trusses less of it is
FULL_SUN, FULL_SUN_CLEAR = 92, 75


def turf_keep(grey, code, ref, sunny, clear=False):
    """The share of its full brightness that turf keeps in this light (1 = the field's bright parts)."""
    keep = np.clip((np.maximum(grey, 1e-6) / ref) ** (SUN_CONTRAST if sunny else 1 / 2.2), 0, 1)
    lo = (TURF_DARKEST_CLEAR if clear else TURF_DARKEST)[code[0]]
    return np.clip((keep ** 5 + lo ** 5) ** .2 / (1 + lo ** 5) ** .2, 0, 1)


#: stadium lamps are aimed so that the whole field is evenly lit: in 2026 broadcasts the turf at the goal line is as bright
#: as at midfield in Detroit, Indianapolis, Houston, Minnesota and Las Vegas, and Atlanta's field is even from end to end.
#: The traced lamps only know where they hang, so what they leave darker over a wide area is lifted to this share of the
#: bright parts. Shade of the sun is real and stays: SoFi Stadium's reads 0.64 of the sunlit turf on 2026 pictures, ours 0.70.
EVEN = .955
#: metres: wider than a truss, narrower than an end zone
EVEN_WIDTH = 4.0
#: roofs that let daylight through but no sharp sun (white film)
DIFFUSE_ROOFS = ("s20",)


def even_lamps(E, sun=None, soft=False):
    """(rows, columns) factor on the field's light ``E`` that makes its lamps even. ``sun``: the part of ``E`` that is the
    sun's own and stays; ``soft``: no sharp shade at all gets through this roof."""
    from scipy.ndimage import gaussian_filter
    grey = np.maximum(E @ GREY, 1e-6)
    direct = np.zeros_like(grey) if sun is None else np.minimum(sun @ GREY, grey)
    lamps = grey - direct
    broad = np.maximum(gaussian_filter(lamps, EVEN_WIDTH / shadow.TEXEL_M, mode="nearest"), 1e-6)
    least = EVEN ** (2.2 if sun is None else 1 / SUN_CONTRAST) * np.percentile(broad, FULL_SUN)
    return ((broad if soft else lamps) * np.maximum(1, least / broad) + direct) / grey


def on_field(factor, P):
    """The factor at the points ``P`` (metres), the nearest texel's outside the shadow's window."""
    r = np.clip(np.floor(P[:, 2] / shadow.TEXEL_M + factor.shape[0] / 2).astype(int), 0, factor.shape[0] - 1)
    c = np.clip(np.floor(P[:, 0] / shadow.TEXEL_M + factor.shape[1] / 2).astype(int), 0, factor.shape[1] - 1)
    return factor[r, c]


def turf_shadow(E, code, sunny, clear=False):
    """(rows, columns) uint8 shadow alpha: the field's own light against its bright parts, as the eye sees it."""
    grey = E @ GREY
    keep = turf_keep(grey, code, np.percentile(grey, FULL_SUN_CLEAR if clear and sunny else FULL_SUN), sunny, clear)
    return np.clip(np.round(sl.shadow_alpha(1 - sl.expose_turf(1 - keep))), 0, sl.TURF_MAX).astype(np.uint8)


def table_of(rgb, use, steps):
    """(palette with index 0 = keep, index per vertex): at most ``steps`` colours along the light's own ramp."""
    from PIL import Image
    idx = np.zeros(len(rgb), np.uint8)
    if not use.any():
        return np.zeros((2, 3), np.uint8), idx
    im = Image.fromarray(rgb[use].reshape(1, -1, 3)).quantize(steps, method=Image.Quantize.MEDIANCUT, kmeans=2, dither=0)
    pal = np.asarray(im.getpalette()[:3 * steps], np.uint8).reshape(-1, 3)
    ix = np.asarray(im).ravel()
    keep = np.unique(ix)
    pal = pal[keep]
    order = np.argsort(pal.astype(int) @ np.array([3, 6, 1]), kind="stable")
    rank = np.empty(len(order), int)
    rank[order] = np.arange(len(order))
    idx[use] = rank[np.searchsorted(keep, ix)] + 1
    return np.concatenate([np.zeros((1, 3), np.uint8), pal[order]]), idx


def fine_table(rgb, use, steps=255):
    """(table in 1/UNIT steps with index 0 = keep, index per vertex) for a light that the build step still multiplies with
    the user's own disc: as many colours as a byte can name, dark to bright."""
    v = np.clip(np.round(rgb * sl.UNIT), 0, 65535).astype(np.int64)
    idx = np.zeros(len(v), np.uint8)
    if not use.any():
        return np.zeros((2, 3), np.int64), idx
    group = sl.groups(v[use], steps)
    table = sl.means(v[use], group)
    order = np.argsort(table @ np.array([3, 6, 1]), kind="stable")
    rank = np.empty(len(order), int)
    rank[order] = np.arange(len(order))
    idx[use] = rank[group] + 1
    return np.concatenate([np.zeros((1, 3), np.int64), table[order]]), idx


# --- a venue ------------------------------------------------------------------------------------------------------------

def physics_key():
    """Fingerprint of everything in this file that traces light (all above the tone section)."""
    return hashlib.sha1(Path(__file__).read_text(encoding="utf-8").split("# --- light to colours")[0].encode()).hexdigest()


def traced(cache, parts, make):
    """``make()``'s arrays, from ``cache`` when the same geometry was traced by the same code: a new tone costs no new bake."""
    if cache is None:
        return make()
    f = Path(cache) / (hashlib.sha1(repr(parts).encode() + physics_key().encode()).hexdigest() + ".npz")
    if f.is_file():
        with np.load(f) as z:
            got = [z[k] for k in sorted(z.files)]
        return got[0] if len(got) == 1 else tuple(got)
    got = make()
    f.parent.mkdir(parents=True, exist_ok=True)
    part = f.with_suffix(".part.npz")
    np.savez(part, **{f"a{i}": x for i, x in enumerate(got if isinstance(got, tuple) else (got,))})
    part.replace(f)
    return got


def round_field(scene):
    """Vertices of the ground and the white border round the field, its inner edge included: the detail layer, which
    carries the field's shadow, stops there."""
    out = np.zeros(len(scene[2]), bool)
    for p in scene[4]:
        if p.material.startswith("grass_outside") or p.material == "border":
            out[np.asarray(p.tris).reshape(-1)] = True
    return out


#: name letters and club marks up on the building (names only builders of new parts use): lit from inside at sunset and
#: at night, and under a roof by day too, as the real ones are. Not the names painted on a wall or roof (the ring of honour, Lucas
#: Oil's and U.S. Bank's roofs) and not a letter's back or dark edge.
SIGN_LETTERS = re.compile(r"^(?!.*roof_letters|.*_(mask|back)$).*(letters|_logo|roofmark|^gb_panels|^gb_signs|^bk_(\w+_)?name$)", re.I)
SIGN_LIGHT = 232
#: letters that shine in another colour at night than by day: {(venue, material): light}. New England: the name over the
#: boards is lit blue, (105, 152, 247) on screen in the broadcast of a 2026 night game. The other two are signs the rule
#: above does not name: Atlanta's outside name shines white (2026 night game), and Minnesota's name over the west board is
#: lit softly, (146, 152, 182) on screen in 2026, less than the board under it.
SIGN_AT_NIGHT = {("s16", "ne_letters"): (116, 160, 248), ("s01", "mb_sign"): (232, 232, 232), ("s15", "usb_header"): (150, 153, 166)}


#: parts whose own paint is darker than the real thing, so the traced light alone leaves them nearly black: {venue: rows of
#: (material, from this height in metres, share of full light by day, late, at night)}. Miami: the roof's fabric and its steel
#: read 65..75 (median) of 255 from below on two photos of 2025 and 2026, 18 on screen with the traced light alone. Arizona:
#: the south wall with the club's name, players and banners has a mean of 36 on a photo, 8 with the traced light.
LIFT = {
    "s14": ((re.compile(r"^hr_(roof_under|etfe)$"), 0, (.95, .88, .72)),
            (re.compile(r"^hr_(truss|web|raker|soffit)$"), 0, (.78, .72, .56)),
            (re.compile(r"^hr_white$"), 36, (.78, .72, .56))),
    "s00": ((re.compile(r"^sf_north_wall$"), 0, (.88, .84, .80)),),
}
#: how much of the traced light's own unevenness and of its tint a lifted part keeps: the photos show Miami's roof in a
#: neutral grey, (103, 102, 94), and the turf's green light, once lifted, reads as mint
LIFT_KEEPS, LIFT_TINT = .4, .2


def lifted(scene, rgb, venue, code):
    """``rgb`` of a scene with the parts of LIFT brought up to their share of full light; nothing gets darker."""
    rgb = np.array(rgb, float)
    for name, height, share in LIFT.get(venue, ()):
        at = [np.asarray(p.tris).reshape(-1) for p in scene[4] if name.search(p.material)]
        at = np.unique(np.concatenate(at)) if at else np.zeros(0, int)
        at = at[scene[2][at, 1] >= height]
        if len(at):
            grey = np.maximum(rgb[at].max(1), 1)
            want = 255 * share["dan".index(code[0])] * (grey / np.median(grey)) ** LIFT_KEEPS
            tint = 1 + (rgb[at] / grey[:, None] - 1) * LIFT_TINT
            rgb[at] = np.maximum(np.minimum(want, 250), grey)[:, None] * tint
    return rgb


#: where the game is watched from, metres: over the field at a player's and at the play camera's height, the high side line and the
#: high end line. The side of a wall most of them see is the side whose light counts.
EYES = np.array([(x, y, z) for z in (-45, 0, 45) for x in (-20, 0, 20) for y in (2, 10)] + [(-50, 22, 0), (50, 22, 0), (0, 22, -70), (0, 22, 70)], float)


#: how far the two diagonals of a wall panel may be apart, in colour steps, before its corners are evened out
DIAGONALS = 8.0


def even_panels(rgb, P, seen, hidden, N, M, most=DIAGONALS, rounds=60):
    """The front and the back of a panel are often cut along different diagonals: with the same four corners they still differ
    inside, by half of what the two diagonals are apart. ``rgb`` with the corners of such panels moved, as little as
    possible and with the panel's mean kept, until the diagonals agree to within ``most``; mask of the points moved."""
    where = np.unique(np.round(P / .004).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)
    edges, here = {}, {}
    for f, t in enumerate(seen):
        w = where[t].tolist()
        for k in range(3):
            edges.setdefault(tuple(sorted((w[k], w[k - 1]))), []).append((w[k - 2], f))
            here.setdefault(w[k], []).append((int(t[k]), f))
    across = {}
    for (p, q), ends in edges.items():
        for i, (r, f) in enumerate(ends):
            for s, g in ends[:i]:
                if r != s and N[f] @ N[g] > .9995:
                    across.setdefault(tuple(sorted((r, s))), []).append((p, q, f))
    panels = {}
    for t, m in zip(hidden, M):
        w = where[t].tolist()
        for k in range(3):
            for p, q, f in across.get(tuple(sorted((w[k], w[k - 1]))), ()):
                if N[f] @ m < -.9995:
                    panels[p, q, *sorted((w[k], w[k - 1]))] = f
    rgb, moved = rgb.copy(), np.zeros(len(rgb), bool)
    corners = [[np.array(sorted({k for k, g in here[c] if N[g] @ N[f] > .9})) for c in key] for key, f in sorted(panels.items())]
    for _ in range(rounds):
        worst = 0.0
        for four in corners:
            p, q, r, s = (rgb[k].mean(0) for k in four)
            gap = p + q - r - s
            over = gap - np.clip(gap, -most, most)
            if np.abs(over).max() > .5:
                worst = max(worst, float(np.abs(over).max()))
                for k, sign in zip(four, (-1, -1, 1, 1)):
                    rgb[k] = np.clip(rgb[k] + sign * over / 4, 0, 255)
                    moved[k] = True
        if not worst:
            break
    return rgb, moved


def whole_walls(T, n, votes):
    """``votes`` of each face, summed over the wall it belongs to: faces that share a point and bend by less than 60 degrees.
    So a wall that turns a corner does not change sides on the way."""
    up = list(range(len(T)))

    def root(k):
        while up[k] != k:
            up[k] = up[up[k]]
            k = up[k]
        return k
    at = {}
    for f, t in enumerate(T.tolist()):
        for k in t:
            at.setdefault(k, []).append(f)
    for faces in at.values():
        for i, f in enumerate(faces):
            for g in faces[:i]:
                if n[f] @ n[g] > .5:
                    up[root(f)] = root(g)
    wall = np.array([root(f) for f in range(len(T))], int)
    return np.bincount(wall, votes, len(T))[wall]


def one_wall(scene, rgb):
    """(``rgb`` with one light on both sides of every wall without thickness, mask of the points that took it). The game draws a
    face from both sides, so the front and the back of such a wall lie in the same depth and show through each other in dots
    wherever their light differs. The side the field and the usual cameras see (EYES) keeps its light (but see
    even_panels); each point of a face of the same material that lies in the same plane, looks the other way and is
    covered by the seen side gets the light the seen side has there."""
    rgb = np.array(rgb, float)
    P, parts = scene[2], {}
    for p in scene[4]:
        parts.setdefault(p.material, []).append(np.asarray(p.tris).reshape(-1, 3))
    parts = {m: np.concatenate(t) for m, t in parts.items()}
    cross = lambda t: np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]])  # noqa: E731
    rises = sum(cross(t)[:, 1].sum() for m, t in parts.items() if SEAT.search(m) and m != "crowd")
    total, count, moved = np.zeros_like(rgb), np.zeros(len(rgb)), np.zeros(len(rgb), bool)
    for T in parts.values():
        n = cross(T) * (1.0 if rises >= 0 else -1.0)            # as in Bake.find_winding: seats face up
        long = np.linalg.norm(n, axis=1)
        T, n, long = T[long > 1e-4], (n / np.maximum(long, 1e-12)[:, None])[long > 1e-4], long[long > 1e-4]
        votes = np.sign((EYES[None] - P[T].mean(1)[:, None]) @ n[:, :, None])[:, :, 0].sum(1)
        votes = whole_walls(T, n, votes * long)
        seen = (votes > 0) | ((votes == 0) & (np.take_along_axis(n, np.abs(n).argmax(1)[:, None], 1)[:, 0] > 0))
        S, N = T[seen], n[seen]
        if not len(S) or seen.all():
            continue
        rgb, some = even_panels(rgb, P, S, T[~seen], N, n[~seen])
        moved |= some
        A, e0, e1 = P[S[:, 0]], P[S[:, 1]] - P[S[:, 0]], P[S[:, 2]] - P[S[:, 0]]
        a, b, c = (e0 * e0).sum(1), (e0 * e1).sum(1), (e1 * e1).sum(1)
        low, high = P[S].min(1) - .01, P[S].max(1) + .01
        for t, m in zip(T[~seen], n[~seen]):                    # each hidden face against the seen ones around it
            box = P[t]
            near = np.nonzero((N @ m < -.9995) & (low <= box.max(0)).all(1) & (high >= box.min(0)).all(1))[0]
            new = []
            for k in t if len(near) else ():
                r = P[k] - A[near]
                x, y = (r * e0[near]).sum(1), (r * e1[near]).sum(1)
                d = a[near] * c[near] - b[near] ** 2
                u, v = (c[near] * x - b[near] * y) / d, (a[near] * y - b[near] * x) / d
                on = near[(np.abs((r * N[near]).sum(1)) < .005) & (u > -1e-3) & (v > -1e-3) & (u + v < 1.001)]
                if not len(on):
                    break                                       # it reaches past the seen side: no double wall, but a joint
                w = np.stack([1 - u - v, u, v], 1)[np.isin(near, on)]
                new.append((k, None if (S[on] == k).any() else (w[:, :, None] * rgb[S[on]]).sum(1).mean(0)))
            if len(new) == 3:
                for k, light in new:
                    if light is not None:
                        total[k] += light
                        count[k] += 1
    took = count > 0
    rgb[took] = total[took] / count[took, None]
    return rgb, took | moved


def nearest(rgb, took, pal, ix, unit):
    """``ix`` with the points ``took`` on the colour of ``pal`` (index 0 is none) nearest to ``rgb``: nothing else moves."""
    ix, took = ix.copy(), took & (ix != sl.KEEP)
    if took.any():
        ix[took] = 1 + ((rgb[took][:, None] * unit - pal[None, 1:].astype(float)) ** 2).sum(2).argmin(1)
    return ix


def lit_letters(scene, rgb, night_of=None):
    """``rgb`` of a scene with its signs switched on: full light in the tint their builder gave them; ``night_of``: the
    venue, when it is night there."""
    rgb = np.array(rgb, float)
    own = sl.read_colours(*scene[:2])[:, 2::-1].astype(float)
    for p in scene[4]:
        if SIGN_LETTERS.search(p.material) or (night_of, p.material) in SIGN_AT_NIGHT:
            at = np.unique(np.asarray(p.tris).reshape(-1))
            if len(at) and scene[2][at, 1].max() > 12:
                rgb[at] = SIGN_AT_NIGHT.get((night_of, p.material), SIGN_LIGHT * own[at] / np.maximum(own[at].max(1, keepdims=True), 1))
    return rgb


#: parts whose builder already painted their night: (material, start of the shape's name, lowest and highest metre, own
#: brightness at most). MetLife: the lit louvres and roof ring, the ring's outer beam and the black band under the roof.
OWN_AT_NIGHT = {venue: (("ml_louvre", "", 0, 99, 255), ("ml_ring_panel", "", 0, 99, 255), ("ml_ring_under", "", 0, 99, 255),
                        ("ml_tones", "ml_ring", 54.2, 55.0, 255), ("ml_tones", "ml_bowl", 43.3, 49.5, 45)) for venue in ("s18", "s19")}
#: SoFi Stadium: the canopy's skin carries the soft club colour of its lights.
OWN_AT_NIGHT.update({venue: (("sf_alu", "sf_band", 0, 99, 255),) for venue in ("s23", "s24", "s40")})


#: a building of the game itself: what glows there at night (score boards, banners, club signs, lit boxes) is at 185 to 255 of
#: 255 in its own night file, the building round it at 80 to 150. These parts keep that light;
#: parts our own builders added have rules of their own.
GLOWS_AT, GLOWS_OVER = 185, 1.5
NO_GLOW = re.compile(r"^(ml|gb|hm|sf|bk(?!_led))_|crowd|people|rail|tunnel|concrete|floor|step|stair|^seat|^wall|cement", re.I)


def glows(scene):
    """Mask of the parts of a building of the game that glow in its own night file."""
    out = np.zeros(len(scene[2]), bool)
    own = sl.read_colours(*scene[:2])[:, 2::-1] @ GREY
    up = scene[2][:, 1] > 5
    if not up.any() or any(MODEL_MATERIAL.search(p.material) for p in scene[4]):
        return out
    least = max(GLOWS_AT, GLOWS_OVER * np.median(own[up]))
    for p in scene[4]:
        at = np.unique(np.asarray(p.tris).reshape(-1))
        if len(at) and scene[2][at, 1].min() > 5 and own[at].min() >= least and not (NO_GLOW.search(p.material) or SIGN_LETTERS.search(p.material)):
            out[at] = True
    return out


def own_at_night(scene, venue):
    """Mask of the points that keep their builder's colour at night."""
    out = np.zeros(len(scene[2]), bool)
    own = sl.read_colours(*scene[:2])[:, :3].max(1)
    for material, shape, low, high, most in OWN_AT_NIGHT.get(venue, ()):
        for p in scene[4]:
            if p.material == material and p.shape.startswith(shape):
                at = np.unique(np.asarray(p.tris).reshape(-1)); y = scene[2][at, 1]
                out[at[(y >= low) & (y <= high) & (own[at] <= most)]] = True
    return out


def store(path, head, body):
    """One layer on its own, the way it lies between bake and pack: a line of JSON and the bytes."""
    path.write_bytes(json.dumps(dict(head, schema=sl.SCHEMA), sort_keys=True).encode() + b"\n" + body)


def bake_venue(venue, read, out_dir, *, codes=CODES, rays=RAYS, steps=96, ending="", say=print, cache=None):
    """Bake every bundle ``read(name)`` returns for the venue; bundles that share a geometry share one bake."""
    import time
    table = sl.venues()
    row = dict(table["venues"][venue])
    if "late_hour" in row:                                 # a stadium with a late kickoff light of its own
        hours = table["kickoff_hours"]
        table = {**table, "kickoff_hours": {**hours, "a": {**hours["a"], str(row["utc"]): row.pop("late_hour")}}}
    groups, data = {}, {}
    for code in codes:
        blob = read(f"{venue}{code}.iff")
        if blob is None:
            continue
        data[code] = blob
        rec, dec = ml._scene(blob, ml.bundle_scenes(blob)["stadium"])
        groups.setdefault(sl.geometry_key(rec, dec), []).append(code)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, members in groups.items():
        t0 = time.time()
        say(f"{venue} {' '.join(members)}: roof {row['roof']}, geometry {key[:8]}")
        scenes = load(data[members[0]])[0]
        suns = {t: scene_sun(row, table, t)[0] for t in "da"}
        made = []

        def B():                                           # the tracer itself, only when a result is not in the cache
            if not made:
                made.append(Bake(data[members[0]], row, table, tuple(members), rays=rays, say=say))
                made[0].find_winding()
            return made[0]

        def fit(scene, here):
            B().scenes[scene] = here
            return B().fit(scene)
        # whether a stadium's light ships, and why not, says nothing about its rays (stored rays know the row with the switch off)
        told = {**{k: v for k, v in row.items() if k not in ("why", "light")}, **({} if venue in ("s13", "s15") else {"light": False})}
        whole = (venue, tuple(members), rays, json.dumps(told, sort_keys=True), json.dumps(table["kickoff_hours"], sort_keys=True),
                 hashlib.sha1(data[members[0]]).hexdigest())
        own = {code: scenes if code == members[0] else load(data[code])[0] for code in members}
        rebuilt = row.get("model", any(MODEL_MATERIAL.search(p.material) for p in scenes["stadium"][4]))
        G = traced(cache, whole + ("turf",), lambda: B().turf()).copy()
        even = {}
        bright = np.percentile(G @ np.array([.3, .59, .11]), 85, axis=(0, 1))
        sunny = {c: bool(LOOK[c]["sun"]) and row["roof"] != "fixed" for c in members}      # no sun gets into a closed dome
        # the lamps made even (the stands' exposure above stays that of the traced light); a clear roof lets the sun's own shade through
        for k, c in enumerate(members):
            if row["roof"] == "open" and c[0] != "n":
                continue
            soft = row["roof"] == "fixed" or venue in DIFFUSE_ROOFS
            direct = None
            if sunny[c] and not soft:
                share = traced(cache, whole + ("field sun", c[0]), lambda: B().field_sun(c[0], 4))
                direct = share[:, :, None] * suns[c[0]][1] * np.array(LOOK[c]["sun"])
            even[c] = even_lamps(G[:, :, k], direct, soft)
            G[:, :, k] *= even[c][:, :, None]
        turf_ref = {c: float(np.percentile(G[:, :, k] @ GREY, FULL_SUN_CLEAR if row["roof"] == "clear" and sunny[c] else FULL_SUN)) for k, c in enumerate(members)}
        expose = {c: float(np.clip(.95 / bright[k], .8, 3.2)) if row["roof"] != "open" else None for k, c in enumerate(members)}
        for scene in sl.SCENES:
            fits = {}                                      # a snow field has more triangles than a dry one
            for k, code in enumerate(members):
                here = own[code][scene]
                key2 = sl.geometry_key(*here[:2])
                if key2 not in fits:
                    fits[key2] = traced(cache, whole + (scene, key2), lambda: fit(scene, here))
                E, use, kind = fits[key2]
                times = "colour" if scene == "field" else None if rebuilt else "marks"
                light = E[:, k] * on_field(even[code], here[2])[:, None] if scene == "field" and code in even else E[:, k]
                rgb = colours(light, use, kind, code, scene, expose[code], row["roof"] != "open", turf_ref[code], sunny[code],
                              row["roof"] == "clear")
                on = use & (round_field(here) | (np.abs(here[2][:, 0]) > 26.3) | (np.abs(here[2][:, 2]) > 56.8)) if scene == "field" else use
                if scene == "stadium" and venue in LIFT:
                    rgb = lifted(here, rgb, venue, code)
                if scene == "stadium" and (code[0] in "an" or row["roof"] != "open"):     # at sunset, at night, under a roof all day
                    rgb = lit_letters(here, rgb, venue if code[0] == "n" else None)
                if scene == "stadium" and code[0] == "n":
                    on = on & ~own_at_night(here, venue) & ~glows(here)
                pal, ix = fine_table(rgb, on) if times else table_of(np.round(np.clip(rgb, 0, 255)).astype(np.uint8), on, steps)
                if scene == "stadium":
                    ix = nearest(*one_wall(here, rgb), pal, ix, sl.UNIT if times else 1)
                sun = [round(float(v), 4) for v in suns[code[0]]] if LOOK[code]["sun"] else None
                note = dict(sun=sun, **(dict(unit=sl.UNIT, times=times) if times else {}))
                if scene == "field":                       # only the points field art never touches are stored
                    mask, key3 = sl.field_points(*here[:2])
                    sl.require(not (ix[~mask] != sl.KEEP).any(), f"{venue}{code}: light on turf or paint")
                    ix = ix[mask]
                store(out_dir / f"{venue}{code}{ending}.{scene}", *sl.pack(ix, pal, key3 if scene == "field" else key2, note))
        for k, code in enumerate(members):
            alpha = turf_shadow(G[:, :, k], code, sunny[code], row["roof"] == "clear")
            sun = [round(float(v), 4) for v in suns[code[0]]] if LOOK[code]["sun"] else None
            store(out_dir / f"{venue}{code}{ending}.turf", dict(sun=sun), alpha.tobytes())
            say(f"  turf {code}: shade 10/50/90 percent {np.percentile(alpha, [10, 50, 90]).round().tolist()} of 254")
        say(f"  {time.time() - t0:.0f} s")
    return groups


def reader(disc=None, folder=None):
    if folder:
        return lambda name: (Path(folder) / name).read_bytes() if (Path(folder) / name).is_file() else None
    image = ml._outer_image()(str(disc))
    archive = image.__enter__()
    ids = {e.name_id: e for e in archive.entries}

    def read(name):
        e = ids.get(ml.name_id(name))
        return archive.read(e.virtual_offset, e.size) if e else None
    return read


def pack_folder(folder, out=sl.DATA_DIR, venues=None):
    """Each stadium's layers in one sheet (grey PNG, one byte per vertex) and its list (JSON). The same input gives the same
    list and the same bytes in the sheet; the PNG's own packing is this machine's zlib. Returns the files written."""
    from PIL import Image
    groups, made = {}, []
    for f in sorted(Path(folder).iterdir()):
        m = re.fullmatch(r"(s\d\d)[dan][drs](\+full)?\.(stadium|field|turf)", f.name)
        if m and (venues is None or m[1] in venues):
            groups.setdefault(m[1] + ("_full" if m[2] else ""), []).append(f)
    Path(out).mkdir(parents=True, exist_ok=True)
    for stem, files in groups.items():
        layers, sheet = {}, bytearray()
        for f in files:
            head, _, body = f.read_bytes().partition(b"\n")
            head = json.loads(head)
            sl.require(head.pop("schema", None) == sl.SCHEMA, f"{f.name}: an older form; bake the stadium again")
            layers[f.name] = dict(head, at=len(sheet), size=len(body))
            sheet += body
        rows = -(-len(sheet) // sl.SHEET_WIDTH)
        png = Path(out) / f"{stem}.png"
        Image.frombytes("L", (sl.SHEET_WIDTH, rows), bytes(sheet.ljust(rows * sl.SHEET_WIDTH, b"\0"))).save(png, optimize=True)
        doc = dict(schema=sl.SCHEMA, stadium=stem, sheet=png.name, sheet_sha256=hashlib.sha256(png.read_bytes()).hexdigest(),
                   note="Calculated light only (tools/nfl2k5_stadium_light_bake.py): the sheet is no picture but one table index per "
                        "vertex and the field's shade; nothing in either file is copied or measured from the game's colours.", layers=layers)
        png.with_suffix(".json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        made += [png, png.with_suffix(".json")]
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("venues", nargs="*")
    ap.add_argument("--disc")
    ap.add_argument("--bundles", help="folder of sNNtw.iff files instead of a disc")
    ap.add_argument("--out", help="folder for the baked lights")
    ap.add_argument("--codes", default=",".join(CODES))
    ap.add_argument("--rays", type=int, default=RAYS)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--cache", help="folder that keeps the traced light, so a changed tone needs no new trace")
    ap.add_argument("--full", action="store_true", help="the bundles carry the full-size scene (nfl2k5_stadium_room): a second light")
    ap.add_argument("--retail", help="the retail disc, needed with --write: the original paint marks are read off it")
    ap.add_argument("--write", help="also write the lit bundles to this folder")
    ap.add_argument("--pack", help="write data/nfl2k5_stadium_light/sNN.png and .json from this folder of lights")
    a = ap.parse_args(argv)
    from numba import set_num_threads
    set_num_threads(a.threads)
    if a.venues:
        read = reader(a.disc, a.bundles)
        for venue in a.venues:
            bake_venue(venue, read, a.out, codes=tuple(a.codes.split(",")), rays=a.rays, cache=a.cache, ending=sl.FULL if a.full else "",
                       say=lambda m: print(m, flush=True))
            if a.write:
                write_bundles(venue, read, a.out, a.write, reader(a.retail), a.codes.split(","))
    if a.pack:
        print(*pack_folder(a.pack, venues=a.venues or None), sep="\n")


class FolderLights(sl.Lights):
    """A folder of single layers (``store``) read like the packed files."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def layer(self, name):
        f = self.folder / name
        if not f.is_file():
            return None
        head, _, body = f.read_bytes().partition(b"\n")
        head = json.loads(head)
        sl.require(head.pop("schema", None) == sl.SCHEMA, f"{name}: an older form; bake the stadium again")
        return head, body


def write_bundles(venue, read, lights, out, retail, codes=CODES):
    Path(out).mkdir(parents=True, exist_ok=True)
    for code in codes:
        blob = read(f"{venue}{code}.iff")
        if blob is None:
            continue
        lit, receipt = sl.light_bundle(blob, f"{venue}{code}.iff", FolderLights(lights), retail(f"{venue}{code}.iff"))
        (Path(out) / f"{venue}{code}.iff").write_bytes(lit)
        print(receipt["bundle"], [(r["scene"], r["state"], r.get("steps"), r.get("misses", "")) for r in receipt["scenes"]], receipt.get("shadow", ""), flush=True)


if __name__ == "__main__":
    main()
