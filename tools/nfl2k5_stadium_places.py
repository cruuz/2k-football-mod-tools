#!/usr/bin/env python3
"""Do the people beside the field stand free of the walls, and do the hung cloths hang in front of them?

    python3 tools/nfl2k5_stadium_places.py check DISC [s01 ...]            every stadium by day, afternoon and night, one line each
    python3 tools/nfl2k5_stadium_places.py plan DISC RETAIL [s01 ...]      write data/nfl2k5_stadium_places.json
    python3 tools/nfl2k5_stadium_places.py light DISC [s11 ...]            keep the stored light for the moved cloths

The stored light belongs to the exact shape of a stadium. A cloth keeps its points and their order, so its light still fits;
``light`` gives it the new shape's key, and only where the disc's own stadium is the one the light was made for.
DISC is a finished disc from before the places were moved.

A person is STUCK when a drawn face passes through him (0.25 m round, 0.2 to 1.7 m up) and HIDDEN when his head cannot be
seen from the field; what the original disc shows in the same way is no fault of ours. A cloth is IN a wall when a face
lies less than 0.8 m in front of one of its points, unless the building hides the whole cloth (Indianapolis' tunnel portals). Movable things and railings beside the field count like walls when a
new place is looked for, but only the building counts as a fault: the original leans people on its own carts and tables.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_modern_metlife as ml  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402
from mod_editor.core import nfl2k5_stadium_places as places  # noqa: E402

PEOPLE = ("media", "security", "VIP", "cheerleader", "ball_guy", "home_coach", "away_coach", "home_player", "away_player")
FIELD_X, FIELD_Z = 24.4, 54.9                            # the field's edge
#: no nearer to the field than this: outside the white border (1.8 m wide), and as far as the original's own people
OFF_X, OFF_Z = 28.5, 57.5
CLEAR, APART, POST_X = 0.45, 1.1, 4.5                    # from a face; from another person; from the goal and its net
CLOTH_OFF = 0.08                                         # a cloth in front of its wall
#: guests behind Las Vegas' low black wall, in front of the black tunnel: only their heads could be seen
ALSO = {"s20": ("VIP11Shape", "VIP12Shape", "VIP13Shape")}
TRIANGLES, QUAD_STRIP, LINES = 5, 8, (1, 2, 3, 4)
OF_THE_GAME = ("sideline_", "banner")
#: club marks nobody new should stand in front of: wall material, and where in half a picture's width the mark is
MARKS = {"s01": ("mb_wall", 0.19, 0.31)}
#: cloths hung on a free piece of wall instead, off the club's painted words and off a tunnel's mouth: both lower corners
FREE_WALL = {"s25": {("banners_fan01", 0): ((-27.66, 68.36), (-25.14, 69.80)),
                     ("banners_fan01", 8): ((33.09, 65.22), (35.23, 63.26)),
                     ("banners_fan01", 12): ((-11.65, 70.0), (-8.75, 70.0)),
                     ("banners_fan01", 24): ((3.70, 70.0), (6.60, 70.0))}}


def is_person(name):
    return name.startswith(PEOPLE)


def triangles(scene, low=0.12, high=8.0):
    """(n, 3, 3) metres and the n shape/material names of every face near the field."""
    out, names = [np.zeros((0, 3, 3))], []
    for s in scene.shapes:
        if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32:
            continue
        points = np.array(sb.shape_positions(s), float) / 100.0
        for sub in s.submeshes:
            faces = []
            for mode, ix in sb.decode_words(sub.words):
                if mode in (sb.TRIANGLE_STRIP, QUAD_STRIP):                # the same faces, two by two
                    faces += [ix[i:i + 3] for i in range(len(ix) - 2)]
                elif mode == TRIANGLES:
                    faces += [ix[i:i + 3] for i in range(0, len(ix) - 2, 3)]
                else:
                    sb.require(mode in LINES, f"{s.name}: primitive {mode} is not read here")
            faces = [f for f in faces if len(set(f)) == 3]
            if not faces:
                continue
            t = points[np.array(faces)]
            area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
            keep = ((area > 1e-6) & (t[:, :, 1].max(1) > low) & (t[:, :, 1].min(1) < high)
                    & (np.abs(t[:, :, 0]).min(1) < 60) & (np.abs(t[:, :, 2]).min(1) < 85))
            out.append(t[keep])
            names += [f"{s.name}/{scene.materials[sub.material].name}"] * int(keep.sum())
    return np.concatenate(out), np.array(names, object)


def hits(t, start, way):
    """where the stretch start..start+way meets each face (0..1), nan where it does not."""
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    h = np.cross(way, e2)
    d = (e1 * h).sum(1)
    ok = np.abs(d) > 1e-12
    f = np.where(ok, 1 / np.where(ok, d, 1), 0)
    s = start - t[:, 0]
    u, q = f * (s * h).sum(1), np.cross(s, e1)
    v, w = f * (q * way).sum(1), f * (e2 * q).sum(1)
    return np.where(ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (w >= 0) & (w <= 1), w, np.nan)


def distance(t, at):
    """from the point to the nearest face"""
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    n = np.cross(b - a, c - a)
    nn = np.maximum((n * n).sum(1), 1e-18)
    p = at - a
    w, v = (np.cross(b - a, p) * n).sum(1) / nn, (np.cross(p, c - a) * n).sum(1) / nn
    best = np.where((v >= 0) & (w >= 0) & (v + w <= 1), np.abs((p * n).sum(1)) / np.sqrt(nn), 99.0)
    for s, e in ((a, b), (b, c), (c, a)):
        k = np.clip(((at - s) * (e - s)).sum(1) / np.maximum(((e - s) ** 2).sum(1), 1e-12), 0, 1)
        best = np.minimum(best, np.linalg.norm(at - (s + (e - s) * k[:, None]), axis=1))
    return float(best.min()) if len(best) else 99.0


def nearest_field(x, z):
    return np.array([np.clip(x, -FIELD_X, FIELD_X), 0.0, np.clip(z, -FIELD_Z, FIELD_Z)])


def covered(t, at, height):
    """the faces between this height of the person and someone 1.7 m tall, 3 m inside the field"""
    foot = np.array([at[0], 0.0, at[2]])
    edge = nearest_field(at[0], at[2])
    way = edge - foot
    way = way / max(float(np.linalg.norm(way)), 0.1)
    eye = edge + way * 3 + [0, 1.7, 0]
    to = np.array(at, float) + [0, height, 0] + way * 0.2
    return ~np.isnan(hits(t, eye, to - eye))


def through(t, at):
    out = np.zeros(len(t), bool)
    for h in (0.2, 0.6, 1.0, 1.4, 1.7):
        for k in range(4):
            way = np.array([np.cos(k * np.pi / 4), 0, np.sin(k * np.pi / 4)]) * 0.5
            out |= ~np.isnan(hits(t, np.array(at) + [0, h, 0] - way / 2, way))
    return out


def building(names):
    return np.array([not n.startswith(OF_THE_GAME) and "/crowd" not in n for n in names], bool)


def people(scene):
    return {m.name: places.marker_place(m) for m in scene.markers if is_person(m.name)}


def faults(scene):
    """{person: 'stuck' or 'hidden'} against the building's own faces."""
    t, names = triangles(scene, high=2.6)
    t = t[building(names)]
    out = {}
    for name, at in people(scene).items():
        if covered(t, at, 1.6).any():
            out[name] = "hidden"
        elif through(t, at).any():
            out[name] = "stuck"
    return out


def cloth_quads(scene):
    for s in scene.shapes:
        if not s.name.startswith("banners_"):
            continue
        used = {i for sub in s.submeshes for _m, ix in sb.decode_words(sub.words) for i in ix}
        points = np.array(sb.shape_positions(s), float) / 100.0
        for first in range(0, len(points) - 3, 4):
            if used & set(range(first, first + 4)) and np.ptp(points[first:first + 4], axis=0).max() > 0.1:   # Buffalo's are points
                yield s.name, first, points[first:first + 4]


def above(quad):
    """which lower corner (0 or 1) each of the four lies on or over: the game's cloths come in two orders"""
    flat = quad[:, [0, 2]]
    out = [int(np.hypot(*(p - flat[1])) < np.hypot(*(p - flat[0]))) for p in flat]
    sb.require(sorted(out) == [0, 0, 1, 1], "a cloth of another shape")
    return out


def height(quad):
    return quad[above(quad)[2:].index(0) + 2] - quad[0]


def cloth_points(quad):
    a, b, up = quad[0], quad[1], height(quad)
    return [a + (b - a) * u + up * v for u in (0.02, 0.25, 0.5, 0.75, 0.98) for v in (0.05, 0.5, 0.95)]


def cloth_in_wall(t, quad):
    """the share of the cloth inside a wall; 0 when the building covers it: nobody sees that one"""
    out, inside, behind = cloth_way(quad[0], quad[1]), 0, 0
    for at in cloth_points(quad):
        front = 6 - hits(t, at - out * 6, out * 5.98) * 5.98
        inside += bool((front < 0.8).any())
        behind += bool((front < 3.0).any())
    return 0 if behind >= 14 else inside / 15


def on_a_wall(t, quad, deep=0.8):
    """a wall close behind every part of it, so it does not hang in the air"""
    out = cloth_way(quad[0], quad[1])
    return all((~np.isnan(hits(t, at, out * deep))).any() for at in cloth_points(quad))


def cloth_way(a, b):
    """level, straight away from the field"""
    n = np.array([-(b - a)[2], 0.0, (b - a)[0]])
    n = n / np.linalg.norm(n)
    mid = (a + b) / 2
    return n if n @ (mid - nearest_field(mid[0], mid[2])) > 0 else -n


def cloth_faults(scene):
    t, names = triangles(scene)
    t = t[building(names)]
    return {(name, first): share for name, first, quad in cloth_quads(scene) if (share := cloth_in_wall(t, quad))}


def new_cloth(t, quad, spot=None):
    """x, z of the four corners in front of the wall"""
    if spot:
        quad = quad.copy()
        quad[:, [0, 2]] = [spot[k] for k in above(quad)]
    a, b, up = quad[0], quad[1], height(quad)
    out, ends = cloth_way(a, b), []
    for at in (a, b):
        deep = [k * 9 - 6 for v in (0.05, 0.35, 0.65, 0.95) for k in hits(t, at + up * v - out * 6, out * 9) if not np.isnan(k)]
        ends.append(at + out * (min(deep) - CLOTH_OFF) if deep else at)
    for _ in range(40):
        q = np.array([ends[0], ends[1], ends[0] + up, ends[1] + up])
        if not cloth_in_wall(t, q):
            sb.require(on_a_wall(t, np.array([ends[k] + (up if n > 1 else 0) for n, k in enumerate(above(quad))])),
                       "a cloth would hang in the air")
            return [[round(float(ends[k][0]), 2), round(float(ends[k][2]), 2)] for k in above(quad)]
        ends = [e - out * 0.05 for e in ends]
    raise SystemExit("no room for a cloth")


def marked_wall(scene, venue):
    """x, z of the wall's foot every few centimetres where a club mark is painted"""
    material, low, high = MARKS.get(venue, ("", 0, 0))
    out = [np.zeros((0, 2))]
    for s in scene.shapes if material else ():
        used = {i for sub in s.submeshes if scene.materials[sub.material].name == material for _m, ix in sb.decode_words(sub.words) for i in ix}
        points = np.array(sb.shape_positions(s), float) / 100.0
        scale, offset = struct.unpack_from("<2f", s.record, 0x30)[0], struct.unpack_from("<4f", s.record, 0x30)[2]
        foot = sorted((struct.unpack_from("<h", s.streams[1], i * s.stride(1) + 4)[0] / 32767 * scale + offset, *points[i][[0, 2]])
                      for i in used if points[i][1] < 0.1)
        for (u0, *a), (u1, *b) in zip(foot, foot[1:]):
            k = np.linspace(0, 1, 100)
            on = (u0 + (u1 - u0) * k) % 0.5
            out.append((np.array(a) + (np.array(b) - a) * k[:, None])[(on > low) & (on < high)])
    return np.concatenate(out)


def new_places(scene, bad, venue=""):
    """{name: [x, 0, z]}: the nearest free place, the people nearest to the field first."""
    t, _names = triangles(scene, low=0.15, high=2.2)
    here = people(scene)
    marked = marked_wall(scene, venue)
    taken, out = [here[n] for n in here if n not in bad], {}
    for name in sorted(bad, key=lambda n: abs(here[n][0]) + abs(here[n][2])):
        x0, _y, z0 = here[name]
        step = np.arange(-22, 22.01, 0.25)
        x, z = np.meshgrid(np.round((x0 + step) * 4) / 4, np.round((z0 + step) * 4) / 4)
        spots = np.stack([x.ravel(), z.ravel()], 1)
        ax, az = np.abs(spots[:, 0]), np.abs(spots[:, 1])
        spots = spots[((ax >= OFF_X) | (az >= OFF_Z)) & ~((ax < POST_X) & (az > 54))]
        far = np.hypot(spots[:, 0] - x0, spots[:, 1] - z0)
        for i in np.lexsort((spots[:, 1], spots[:, 0], np.round(far, 6))):
            x, z = spots[i]
            if len(marked) and np.hypot(*(marked - spots[i]).T).min() < 0.9:
                continue
            if min(np.hypot(p[0] - x, p[2] - z) for p in taken) < APART:
                continue
            near = t[(t[:, :, 0].min(1) < x + 1) & (t[:, :, 0].max(1) > x - 1) & (t[:, :, 2].min(1) < z + 1) & (t[:, :, 2].max(1) > z - 1)]
            at = np.array([x, 0.0, z])
            if min(distance(near, at + [0, h, 0]) for h in (.3, .7, 1.1, 1.5)) < CLEAR or any(covered(t, at, h).any() for h in (.4, 1., 1.6)):
                continue
            out[name] = [float(x) + 0.0, 0.0, float(z) + 0.0]
            taken.append(out[name])
            break
        else:
            raise SystemExit(f"no free place for {name}")
    return out


def stadium_scene(bundle):
    chunk = ml.bundle_scenes(bundle)["stadium"]
    _rec, decoded = ml._scene(bundle, chunk)
    return sb.parse(decoded, chunk.system_bytes, secondary=True)


def entries():
    """{file name: its archive entry} of every stadium, MetLife's two from their own table"""
    from mod_editor.core import nfl2k5_metlife_model as mm
    from mod_editor.core import nfl2k5_modern_venues_2026 as mv
    rows = [pin for v in mv.venues().values() for pin in v["bundles"]] + mm.model_pins()["bundles"]
    return {pin["name"]: pin for pin in rows}


def read(disc, names):
    rows = entries()
    with ml._outer_image()(str(disc)) as archive:
        for name in names:
            e = next(x for x in archive.entries if x.index == rows[name]["outer"])
            yield name, stadium_scene(archive.read(e.virtual_offset, e.size))


def shape_key(light, scene, points):
    """the light's key of a parsed scene; signs put up after the light was made, behind its ``points``, are not part of it"""
    _tx, inv, record, _header, _stw = ml._tools()
    decoded, system, video = sb.serialize(scene)
    rec = inv.parse_scene(0, record(outer_index=0, outer_id="", outer_size=len(decoded), chunk_index=0, chunk_offset=0, kind="SCNE",
                                    stored_size=len(decoded), word_08=system, word_0c=video, word_10=0, word_14=0), decoded, {})[0]
    total = np.cumsum([row[1] for row in light.colour_slots(rec)]).tolist()
    sb.require(points in total, "the light has another number of points")
    return light.geometry_key(rec, decoded, total.index(points) + 1)


def keep_light(disc, venues):
    from mod_editor.core import nfl2k5_stadium_light as light
    names = [f"{row}{w}.iff" for row, r in sorted(places.table().items()) if "cloths" in r and (not venues or row[:3] in venues)
             for w in "drs"]
    docs, lights = {}, light.Lights()
    for name, scene in read(disc, names):
        path = light.DATA_DIR / f"{name[:3]}.json"
        doc = docs.setdefault(path, json.loads(path.read_text(encoding="utf-8")))
        keys = []
        for moved in (False, True):
            if moved:
                places.place(scene, name)
            keys.append(shape_key(light, scene, len(lights.get(name, "stadium")[2])))
        row = doc["layers"][f"{name[:5]}.stadium"]
        sb.require(row["key"] in keys, f"{name}: this disc has another stadium than the stored light")
        row["key"] = keys[1]
        print(name, "light kept", keys[1][:8], flush=True)
    for path, doc in docs.items():
        path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("check", "plan", "light"))
    ap.add_argument("discs", nargs="+")
    a = ap.parse_args(argv)
    if a.command == "light":
        keep_light(a.discs[0], a.discs[1:])
        return 0
    n = 2 if a.command == "plan" else 1
    discs, wanted = a.discs[:n], a.discs[n:]
    names = sorted(n for n in entries() if n[4:] == "d.iff" and (not wanted or n[:3] in wanted))
    before = {name: (faults(s), cloth_faults(s)) for name, s in read(discs[-1], names)} if a.command == "plan" else {}
    doc, wrong = dict(places.table()) if wanted and a.command == "plan" else {}, 0
    for name, scene in read(discs[0], names):
        men, cloths = faults(scene), cloth_faults(scene)
        if a.command == "check":
            wrong += len(men) + len(cloths)
            print(name, "free" if not men and not cloths else f"{men} {cloths}", flush=True)
            continue
        men = [k for k in men if k not in before[name][0]] + [k for k in ALSO.get(name[:3], ()) if k not in men]
        here, new = people(scene), new_places(scene, men, name[:3])
        row = {"people": {k: {"was": [round(v, 3) for v in here[k]], "now": new[k]} for k in sorted(new)}}
        t, names_ = triangles(scene)
        t = t[building(names_)]
        if all(share <= before[name][1].get(k, 0) for k, share in cloths.items()):
            cloths = {}                                  # no deeper than on the original disc
        free = FREE_WALL.get(name[:3], {})
        for shape, first, quad in cloth_quads(scene):
            if (shape, first) in cloths or (shape, first) in free:
                row.setdefault("cloths", {}).setdefault(shape, {})[str(first)] = {
                    "was": [[round(float(p[0]), 3), round(float(p[2]), 3)] for p in quad],
                    "now": new_cloth(t, quad, free.get((shape, first)))}
        row = {k: v for k, v in row.items() if v}
        print(name, {k: len(v) if k == "people" else sum(map(len, v.values())) for k, v in row.items()}, flush=True)
        doc.pop(name[:4], None)
        if row:
            doc[name[:4]] = row
    if a.command == "plan":
        places.DATA_PATH.write_text(json.dumps(dict(schema=places.SCHEMA, stadiums=doc), indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
