"""The board kit's building parts (beta 81, job classics, 2026-12-22): what the kit needs to bring a retail stadium to
its 2026 shape beyond boards: new textures from real artwork, upper stands with their crowd, wall wraps, signs, towers.

Every part is written from a venue's data file (``nfl2k5_board_kit.spec``) in the order below, after the kit's own
``replace``, ``drop``, ``cut`` and ``move`` steps and before its boards:

* ``radial``: retail shapes moved outward and up or down between measured rings round the field centre (``at`` bearings in
  degrees from +z toward +x; ``knots`` [{from, to, dy}], one radius and height change a bearing): a bowl of the right
  sections but the wrong depth or rake takes its real plan; past the last knot everything keeps that knot's shift;
* ``bowl``: seats and walls between two such rings (``lines`` {name: {r, y}}), with aisles at given bearings;
* ``art``: a new material (``name``) that draws a PNG of the kit's art folder, cloned from a retail material (``like``);
* ``repaint``: the picture of a retail ``material`` with the opaque parts of a PNG of the same size laid over it (the 2004
  sponsor signs of a sheet), after the 2026 venue art; the clear parts of the PNG leave the sheet as it is;
* ``recolour``: the retail vertex colours of the named materials multiplied (``mul``), inside an optional box;
* ``turn``: signs that read backwards: on the named ``shape`` the faces of ``materials`` (inside an optional ``box``)
  get their picture turned round left to right, each connected piece about its own middle; the picture stays as it is,
  because other faces may show it the right way round;
* ``wrap``: the triangles of the named materials inside a box redrawn with an art material: u runs round the stadium
  along the wall (``u_m`` metres a repeat, ``turns`` whole repeats round, or only the middle ``middle_m`` metres), v from the wall's foot to its top; the
  retail baked light of each vertex stays. ``facing`` [x, z]: the picture lies flat along that side instead, left to right
  for someone on the field, in whole pictures; with ``runs`` [[a, b, u0, u1], ..] only those metres of the side show
  a part of the picture and the rest takes the ``plain`` material, so no word is cut at a tunnel, door or corner;
  ``own_top`` [{box, top}]: a lower wall inside the box shows the whole height of the picture up to its own upper edge;
* ``stands``: raked seating behind a plan path (tiers of rows with crowd, fascia, back wall, soffit, end walls, roof);
* ``shells``: walls, floors and boxes along a path or free: the plain parts of a building;
* ``tubes``: a round tower (rings of radius and height);
* ``signs``: one art rectangle on a flat or curved face;
* ``digits``: the game's own clock and score digits of one end set at new places (``at`` {material: [x, y]}, ``z``).

``shrink`` runs last: a texture that no drawn material uses any more becomes an 8 x 8 stub, which pays for the new art.
``reduce`` clears the parts of pictures nothing shows and stores pictures seen only from far away smaller.
``compact`` comes last of all: rounded positions, colours and texture coordinates pack smaller on the disc.

Metres here (x across, y up, z along the field), centimetres in the game. A path is ordered as given; its outside is
the side away from the field centre. EXPERIMENTAL / UNWITNESSED in game unless a report says otherwise.
"""
from __future__ import annotations

import struct

from . import exact_math as math
from . import nfl2k5_metlife_model as mm
from . import nfl2k5_scne_builder as sb

np = mm.np

#: the spec keys this module reads
KEYS = ("radial", "art", "repaint", "recolour", "turn", "bowl", "wrap", "stands", "shells", "tubes", "signs", "digits", "shrink", "reduce", "compact")
#: materials whose picture or coordinates the game changes while it plays (clock and score digits, the video board)
LIVE = ("digit_", "jumbo", "LIGHT_digit", "LIGHT_jumbo", "crowd")
CROWD_QUARTERS = (0.0, 0.5, 0.25, 0.75)


class Parts:
    """A mesh with a colour a vertex, written as one static shape."""

    def __init__(self, name):
        self.name, self.P, self.UV, self.C, self.groups = name, [], [], [], {}

    def grid(self, material, pts, uvs, colour, facing, two_sided=False):
        """``pts[r][c]`` points, ``uvs`` the same; ``colour`` one rgba or one a row; drawn toward ``facing(point)``."""
        P = np.asarray(pts, float)
        R, C = P.shape[0] - 1, P.shape[1] - 1
        votes = 0.0
        for r in range(R):
            for c in range(C):
                for a, b, d in ((P[r, c], P[r + 1, c], P[r, c + 1]), (P[r + 1, c + 1], P[r, c + 1], P[r + 1, c])):
                    n = np.cross(b - a, d - a)
                    votes += float(math.np_dot(n, facing((a + b + d) / 3.0)))
        for flip in ((votes < 0, votes >= 0) if two_sided else (votes < 0,)):
            idx = []
            for r in range(R + 1):
                col = colour[r] if isinstance(colour[0], (tuple, list)) else colour
                row = []
                for c in range(C + 1):
                    row.append(len(self.P))
                    self.P.append(tuple(float(v) for v in P[r, c]))
                    self.UV.append((float(uvs[r][c][0]), float(uvs[r][c][1])))
                    self.C.append(tuple(int(max(0, min(255, round(v)))) for v in col))
                idx.append(row)
            for r in range(R):
                strip = []
                for c in (range(C, -1, -1) if flip else range(C + 1)):
                    strip += [idx[r][c], idx[r + 1][c]]
                self.groups.setdefault(material, []).append(strip)

    def poly(self, material, pts, uvs, colour, toward):
        """A flat polygon, star-shaped from its first point, facing the direction ``toward``."""
        base = len(self.P)
        for p, uv in zip(pts, uvs):
            self.P.append(tuple(float(v) for v in p))
            self.UV.append((float(uv[0]), float(uv[1])))
            self.C.append(tuple(int(max(0, min(255, round(v)))) for v in colour))
        Q = np.asarray(pts, float)
        for i in range(1, len(pts) - 1):
            n = np.cross(Q[i] - Q[0], Q[i + 1] - Q[0])
            ok = float(math.np_dot(n, toward)) > 0
            self.groups.setdefault(material, []).append([base, base + i, base + i + 1] if ok else [base, base + i + 1, base + i])

    def shape(self, sc, template):
        subs = [(sc.material_index(m), sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(s)))
                for m, s in self.groups.items()]
        return sb.static_shape(template, self.name, [tuple(v * 100.0 for v in p) for p in self.P], self.C, self.UV, subs)


def _out(path):
    """(points, unit outward mitre directions) of a plan path: the outside is away from the field centre."""
    P = np.asarray(path, float)
    N = []
    for i in range(len(P)):
        dirs = []
        for a, b in ((i - 1, i), (i, i + 1)):
            if a < 0 or b >= len(P):
                continue
            t = (P[b] - P[a]) / max(1e-9, float(math.np_norm(P[b] - P[a])))
            n = np.array([t[1], -t[0]])
            if float(math.np_dot(n, (P[a] + P[b]) / 2.0)) < 0:
                n = -n
            dirs.append(n)
        n = sum(dirs) / len(dirs)
        k = float(math.np_dot(n, n))
        N.append(n / max(0.25, k))                                 # the mitre: a constant offset from both sides
    return P, np.array(N)


def _resample(path, cuts):
    """The path with extra points at the arc lengths ``cuts``; (points, arc length of each)."""
    P = np.asarray(path, float)
    s = np.concatenate([[0.0], np.cumsum(math.np_norm(np.diff(P, axis=0), axis=1))])
    out = {round(float(v), 4): tuple(p) for v, p in zip(s, P)}
    for t in cuts:
        k = int(np.clip(np.searchsorted(s, t) - 1, 0, len(P) - 2))
        f = (t - s[k]) / max(1e-9, s[k + 1] - s[k])
        out.setdefault(round(float(t), 4), tuple(P[k] + (P[k + 1] - P[k]) * f))
    keys = sorted(out)
    return [out[k] for k in keys], keys


def path_of(entry):
    """A part's plan path: ``path`` as given, or ``arc``: an ellipse piece {rx, rz, z0, from, to, n} (degrees from the
    +z axis toward +x), so a curved front needs six numbers."""
    if "path" in entry:
        return [tuple(float(v) for v in p) for p in entry["path"]]
    a = entry["arc"]
    out = []
    for i in range(int(a["n"]) + 1):
        t = math.radians(a["from"] + (a["to"] - a["from"]) * i / int(a["n"]))
        out.append((float(a.get("x0", 0.0)) + a["rx"] * math.sin(t), float(a.get("z0", 0.0)) + a["rz"] * math.cos(t)))
    return out


def _rgba(c, k=1.0):
    c = tuple(c) + (255,) * (4 - len(c))
    return tuple(max(0.0, min(255.0, v * k)) for v in c[:3]) + (c[3],)


class Kit:
    """The parts of one venue on one parsed scene."""

    def __init__(self, sc, spec, material_colour, art):
        self.sc, self.spec, self.art = sc, spec, art
        self._mc = material_colour
        self.cache = {}

    def colour(self, item, key="colour"):
        """An rgba: ``colour`` as given, or the scene's own light on a retail material (``light``) times ``tint``: the same
        part is then day, dusk or night coloured with the building round it."""
        v = item.get(key)
        if v is not None:
            return _rgba(v)
        name = item.get("light") or self.spec.get("light")
        sb.require(name, f"a part needs a colour or a light: {sorted(item)}")
        if name not in self.cache:
            got = self._mc(self.sc, name)
            sb.require(got is not None, f"no retail material {name} to read the light from")
            self.cache[name] = got
        base = self.cache[name]
        t = tuple(item.get("tint", (1.0, 1.0, 1.0)))
        return tuple(max(0.0, min(255.0, b * k)) for b, k in zip(base, t)) + (255,)

    def read_lights(self):
        """The light materials' means, read before anything is cut."""
        names = {self.spec.get("light")}
        for key in KEYS:
            for e in (self.spec.get(key) or ()) if key not in ("shrink", "reduce", "compact", "art", "repaint", "digits", "radial", "bowl", "turn") else ():
                names |= {x.get("light") for x in [e] + list(e.get("tiers", ())) + list(e.get("parts", ())) if isinstance(x, dict)}
                for x in e.get("materials", {}).values() if isinstance(e.get("materials"), dict) else ():
                    names.add(x.get("light"))
        names |= {x.get("light") for e in self.spec.get("bowl") or () for x in e["parts"]}
        for n in sorted(x for x in names if x):
            self.colour({"light": n})

    # -- textures ------------------------------------------------------------------------------------------------
    def add_art(self):
        for e in self.spec.get("art", ()):
            like = self.sc.materials[self.sc.material_index(e["like"])]
            tex = sb.p8_texture(self.sc.textures[like.texture], self.art(e["png"]),
                                palette_cap=int(e.get("colours", 256)))
            self.sc.textures.append(tex)
            mat = sb.clone_material(self.sc, e["like"], e["name"], len(self.sc.textures) - 1)
            self.sc.materials.append(mat)

    def repaint(self):
        for e in self.spec.get("repaint", ()):
            names = [m.name for m in self.sc.materials]
            name = next((n for n in (e["material"], "LIGHT_" + e["material"]) if n in names), None)
            sb.require(name, f"repaint: no material {e['material']}")
            k = self.sc.materials[self.sc.material_index(name)].texture
            sb.require(k is not None, f"repaint: {name} has no picture")
            new, now = self.art(e["png"]), self._picture(k).copy()
            sb.require(new.shape == now.shape, f"repaint: {e['png']} is not the size of {name}")
            solid = new[..., 3] > 127
            sb.require(solid.any(), f"repaint: {e['png']} is empty")
            if e.get("snow"):                                          # snow in the game's own picture (bright, no colour) stays
                c = now[..., :3].astype(float)
                w = (np.clip((c.min(-1) / np.maximum(c.max(-1), 1.0) - 0.72) / 0.2, 0, 1) * np.clip((c.max(-1) - 90) / 50, 0, 1))[..., None]
                new = np.dstack([np.round(new[..., :3] * (1 - w) + c * w).astype(np.uint8), new[..., 3]])
            now[solid] = new[solid]
            now[solid, 3] = 255
            self.sc.textures[k] = sb.p8_texture(self.sc.textures[k], now)

    def shrink(self, before):
        """Every texture that something drew before the renovation and nothing draws now becomes an 8 x 8 stub."""
        now = {self.sc.materials[x.material].texture for s in self.sc.shapes for x in s.submeshes}
        n = 0
        for k in sorted(before - now - {None}):
            old = self.sc.textures[k]
            if len(old.pixels) > 64:
                self.sc.textures[k] = sb.p8_texture(old, np.zeros((8, 8, 4), np.uint8) + np.array([64, 64, 64, 255], np.uint8))
                n += 1
        return n

    def _picture(self, k):
        """Texture ``k`` as RGBA (its largest level)."""
        from . import nfl2k5_stadium_texture_writer as stw
        t = self.sc.textures[k]
        idx = np.frombuffer(stw.unswizzle_2d(t.pixels[:t.width * t.height], t.width, t.height, 1), np.uint8)
        return np.frombuffer(t.palette, np.uint8).reshape(256, 4)[:, [2, 1, 0, 3]][idx].reshape(t.height, t.width, 4)

    def drawn_part(self, k, margin=None):
        """The pixels of texture ``k`` that some triangle of this very bundle can show, repeats included, ``margin``
        pixels wider. None when that
        cannot be known here: a shape that is not a plain static one draws it, or the game changes it while it plays."""
        from PIL import Image, ImageDraw, ImageFilter
        tex = self.sc.textures[k]
        w, h = tex.width, tex.height
        margin = 2 if margin is None else margin
        if any(m.texture == k and m.name.startswith(LIVE) for m in self.sc.materials):
            return None
        im = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(im)
        for s in self.sc.shapes:
            subs = [x for x in s.submeshes if self.sc.materials[x.material].texture == k]
            if not subs:
                continue
            if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32 or s.stride(1) != 10:
                return None
            su, sv, ou, ov = struct.unpack_from("<4f", s.record, 0x30)
            raw = np.frombuffer(s.streams[1], np.uint8).reshape(-1, 10)[:, 4:8].copy().view("<i2") / 32767.0
            uv = (raw * [su, sv] + [ou, ov]) * [w, h]
            for x in subs:
                for _m, ix in sb.decode_words(x.words):
                    for j in range(len(ix) - 2):
                        t = uv[list(ix[j:j + 3])]
                        lo, hi = np.floor(t.min(0) / [w, h]).astype(int), np.floor(t.max(0) / [w, h]).astype(int)
                        if (hi - lo).max() > 3:
                            return np.ones((h, w), bool)
                        for i in range(lo[0], hi[0] + 1):
                            for n in range(lo[1], hi[1] + 1):
                                d.polygon([(float(p[0] - i * w), float(p[1] - n * h)) for p in t], fill=255, outline=255)
        wide = Image.new("L", (3 * w, 3 * h))
        for i in range(3):
            for n in range(3):
                wide.paste(im, (i * w, n * h))
        wide = wide.filter(ImageFilter.MaxFilter(2 * margin + 1))
        return np.asarray(wide)[h:2 * h, w:2 * w] > 0

    def _cleared(self, tex, used):
        """``tex`` with every pixel nothing shows set to one value, level by level: a level keeps what is used on it and
        one pixel all round (what the graphics chip reads between two pixels), so what is shown stays the same bytes."""
        from dataclasses import replace
        from . import nfl2k5_stadium_texture_writer as stw
        out, at = [], 0
        keep = used
        for level in range(tex.mips):
            w, h = max(tex.width >> level, 1), max(tex.height >> level, 1)
            idx = np.frombuffer(stw.unswizzle_2d(tex.pixels[at:at + w * h], w, h, 1), np.uint8).reshape(h, w).copy()
            at += w * h
            if level:                                              # a pixel here covers up to four of the level above
                fy, fx = keep.shape[0] // h, keep.shape[1] // w
                keep = keep.reshape(h, fy, w, fx).any(axis=(1, 3))
            rim = keep.copy()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    rim |= np.roll(np.roll(keep, dy, 0), dx, 1)
            if not rim.all():
                idx[~rim] = np.bincount(idx[rim], minlength=256).argmax()
            out.append(stw.swizzle_2d(idx.tobytes(), w, h, 1))
        return replace(tex, pixels=b"".join(bytes(x) for x in out))

    def reduce(self):
        """``clear_unused``: the parts of a picture that nothing shows become one flat colour (the 2004 signs left on
        the building's sheets). ``pictures``: the named textures at 1/``by`` of their size and at most ``colours``."""
        from PIL import Image
        rule, n = self.spec["reduce"], 0
        named = {self.sc.materials[self.sc.material_index(e["material"])].texture: e for e in rule.get("pictures", ())}
        every = {self.sc.materials[x.material].texture for s in self.sc.shapes for x in s.submeshes} - {None}
        for k in sorted(set(named) | (every if rule.get("clear_unused") else set())):
            old, e = self.sc.textures[k], named.get(k, {})
            by, cap = int(e.get("by", 1)), int(e.get("colours", 256))
            sb.require(by in (1, 2, 4) and 8 <= cap <= 256, "reduce: out of range")
            used = self.drawn_part(k) if rule.get("clear_unused") and old.width * old.height > 1024 else None
            if not e and (used is None or used.mean() > 0.9):
                continue
            if used is not None and used.any() and not used.all():
                old = self.sc.textures[k] = self._cleared(old, used)
                if not e:
                    n += 1
                    continue
            rgba = self._picture(k)
            if by > 1:
                rgba = np.asarray(Image.fromarray(rgba).resize((old.width // by, old.height // by), Image.BOX))
            self.sc.textures[k] = sb.p8_texture(old, rgba, palette_cap=cap)
            n += 1
        return n

    def compact(self, rule):
        """Rounds the stored numbers of every static shape so that the scene packs smaller: positions to ``grid_cm``,
        vertex colours to ``colour`` steps, texture coordinates to at most ``uv`` steps and never more than a quarter
        of a texel. Nothing is removed; what the game keeps in memory stays the same size."""
        grid, step, most = float(rule["grid_cm"]), int(rule["colour"]), int(rule["uv"])
        sb.require(0 < grid <= 1.0 and 1 <= step <= 8 and 1 <= most <= 16, "compact: out of range")
        n = 0
        for s in self.sc.shapes:
            if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32 or s.stride(0) != 12 or s.stride(1) != 10:
                continue
            p = np.frombuffer(s.streams[0], "<f4").astype(np.float64)
            s.streams[0] = (np.round(p / grid) * grid + 0.0).astype("<f4").tobytes()
            a = np.frombuffer(s.streams[1], np.uint8).reshape(-1, 10).copy()
            c = a[:, :3].astype(np.int64)
            a[:, :3] = np.minimum((c + step // 2) // step * step, 255)
            su, sv = (abs(x) for x in struct.unpack_from("<2f", s.record, 0x30))
            side = [self.sc.textures[t] for t in {self.sc.materials[x.material].texture for x in s.submeshes} - {None}]
            wide, high = max((t.width for t in side), default=8), max((t.height for t in side), default=8)
            uv = a[:, 4:8].copy().view("<i2").astype(np.int64)
            for k, texels in ((0, su * wide), (1, sv * high)):
                q = most
                while q > 1 and texels * q / 32767.0 > 0.5:              # rounding moves a point by half a step at most
                    q //= 2
                uv[:, k] = np.clip(np.round(uv[:, k] / q) * q, -32767, 32767)
            a[:, 4:8] = uv.astype("<i2").view(np.uint8).reshape(-1, 4)
            s.streams[1] = a.tobytes()
            n += 1
        return n

    # -- the retail scene ----------------------------------------------------------------------------------------
    def recolour(self, in_box):
        for e in self.spec.get("recolour", ()):
            names, mul, n = set(e["materials"]), e["mul"], 0
            for s in self.sc.shapes:
                if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32 or s.stride(1) != 10:
                    continue
                ids = {i for x in s.submeshes if self.sc.materials[x.material].name in names
                       for _m, ix in sb.decode_words(x.words) for i in ix}
                if not ids:
                    continue
                P = sb.shape_positions(s)
                buf = bytearray(s.streams[1])
                for i in ids:
                    if "box" in e and not in_box([v / 100.0 for v in P[i]], e["box"]):
                        continue
                    b, g, r = buf[10 * i:10 * i + 3]
                    buf[10 * i:10 * i + 3] = bytes(int(max(0, min(255, round(v * k)))) for v, k in zip((b, g, r), mul[::-1]))
                    n += 1
                s.streams[1] = bytes(buf)
            sb.require(n, f"recolour: nothing drawn by {sorted(names)} there")

    def turn(self, in_box, triangles):
        for e in self.spec.get("turn", ()):
            s, names = self.sc.shape(e["shape"]), set(e["materials"])
            sb.require(s.stride(1) == 10, f"turn: {e['shape']} is no plain shape")
            P = sb.shape_positions(s)
            mine, rest = [], set()
            for x in s.submeshes:
                for t in triangles(x.words):
                    if self.sc.materials[x.material].name in names and (
                            "box" not in e or all(in_box([v / 100.0 for v in P[i]], e["box"]) for i in t)):
                        mine.append(set(t))
                    else:
                        rest |= set(t)
            sb.require(mine, f"turn: nothing drawn by {sorted(names)} on {e['shape']}")
            pieces = []                                              # triangles that share a corner turn together
            for t in mine:
                touching = [q for q in pieces if q & t]
                pieces = [q for q in pieces if not q & t] + [t.union(*touching)]
            buf = bytearray(s.streams[1])
            for q in pieces:
                sb.require(not q & rest, f"turn: {e['shape']} shares corners with other faces")
                u = {i: struct.unpack_from("<h", buf, 10 * i + 4)[0] for i in q}
                both = min(u.values()) + max(u.values())
                for i, v in u.items():
                    struct.pack_into("<h", buf, 10 * i + 4, both - v)
            s.streams[1] = bytes(buf)

    def wrap(self, e, in_box, triangles, vertices):
        names, box = set(e["from"]), e.get("box", {})
        tris = []                                                  # (three points, three colours)
        for s in self.sc.shapes:
            if struct.unpack_from("<I", s.record, 0x84)[0] != 0x32 or s.stride(1) != 10:
                continue
            subs, data = [], None
            for x in s.submeshes:
                if self.sc.materials[x.material].name not in names:
                    subs.append(x)
                    continue
                data = data or vertices(s)
                P, C, _UV = data
                keep = []
                for t in triangles(x.words):
                    Q = [np.array(P[i], float) for i in t]
                    n = np.cross(Q[1] - Q[0], Q[2] - Q[0])
                    ln = float(math.np_norm(n))
                    if all(in_box(q, box) for q in Q) and ln > 1e-9 and abs(n[1]) / ln < float(e.get("upright", 0.5)):
                        tris.append((Q, [C[i] for i in t]))
                    else:
                        keep.append(list(t))
                if keep:
                    words = sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(keep))
                    rec = bytearray(x.record)
                    struct.pack_into("<2H", rec, 0x7C, len(words) // 4, 0)
                    subs.append(sb.Submesh(rec, words))
            if len(subs) != len(s.submeshes) or any(a is not b for a, b in zip(subs, s.submeshes)):
                s.submeshes = subs
                struct.pack_into("<H", s.record, 0x54, len(subs))
        sb.require(tris, f"{e['name']}: nothing to wrap")
        # arc length round the stadium against the bearing from the field centre
        pts = sorted({(round(math.atan2(q[0], q[2]), 3), round(float(q[0]), 2), round(float(q[2]), 2)) for Q, _c in tris for q in Q})
        ang, s_, last, acc = [], [], None, 0.0
        for a, x, z in pts:
            if last is not None and a - last[0] < 0.004:
                continue
            if last is not None:
                acc += math.hypot(x - last[1], z - last[2])
            ang.append(a)
            s_.append(acc)
            last = (a, x, z)
        total = acc + math.hypot(pts[0][1] - last[1], pts[0][2] - last[2])
        ang, s_ = np.array(ang + [ang[0] + 2 * math.pi]), np.array(s_ + [total])
        u_m = float(e["u_m"]) if "u_m" in e else total / float(e.get("turns", 1))
        turns = max(1, round(total / u_m))
        u_m = total / turns                                          # whole repeats: no broken seam
        shift = float(e.get("shift_m", 0.0))
        y0, y1 = (float(v) for v in e["y"])
        v0, v1 = (float(v) for v in e.get("v", (0.0, 1.0)))
        mul = e.get("mul", (1.0, 1.0, 1.0))
        # "facing": the picture lies flat along one side ([x, z] of the way out from the field), left to right for someone
        # on the field looking that way; ``whole`` pictures fill the side from end to end, so no word is cut at a corner
        facing = e.get("facing")
        if facing:
            along = [float(q[2]) * facing[0] - float(q[0]) * facing[1] for Q, _c in tris for q in Q]
            low, long_ = min(along), max(along) - min(along)
            sb.require(long_ > 1.0, f"{e['name']}: the wall is not on that side")
            turns = int(e.get("whole") or max(1, round(long_ / float(e["u_m"]))))
            u_m = long_ / turns
        # "middle_m": the picture (``whole`` times) fills only this many metres in the middle of the side and its edge
        # column runs on to both ends; both limits must be points of the wall, so no triangle is cut and none is added
        middle = e.get("middle_m")
        if middle:
            sb.require(facing and not e.get("runs"), f"{e['name']}: middle_m needs facing and no runs")
            turns, spots = int(e.get("whole", 1)), sorted(set(along))
            ends = [min(spots, key=lambda p: abs(p - low - (long_ + k * float(middle)) / 2.0)) for k in (-1, 1)]
            sb.require(abs(ends[1] - ends[0] - float(middle)) < 0.2, f"{e['name']}: no points at the ends of middle_m")
            for Q, _c in tris:
                w = [float(q[2]) * facing[0] - float(q[0]) * facing[1] for q in Q]
                sb.require(all(max(w) < p + 1e-3 or min(w) > p - 1e-3 for p in ends), f"{e['name']}: a face crosses middle_m")
            u_m = (ends[1] - ends[0]) / turns
        P, C, UV, idx, seen = [], [], [], [], {}
        # "runs": [[a, b, u0, u1], ..]: only these parts of the side (metres from its left end) show a part of the picture,
        # the rest takes the ``plain`` material; so a word can stand where no tunnel, door or corner cuts it
        runs, blank = e.get("runs"), []
        if runs:
            sb.require(facing and e.get("plain"), f"{e['name']}: runs need facing and plain")
            tris = self.sliced(tris, facing, [low + float(x) for r in runs for x in r[:2]])
        for Q, cols in tris:
            c = sum(Q) / 3.0
            run = None
            if runs:
                mid = float(c[2]) * facing[0] - float(c[0]) * facing[1] - low
                run = next((r for r in runs if r[0] <= mid <= r[1]), ())
            ac = math.atan2(c[0], c[2])
            row = []
            for q, col in zip(Q, cols):
                a = math.atan2(q[0], q[2])
                a -= 2 * math.pi * round((a - ac) / (2 * math.pi))
                base = math.floor((a - ang[0]) / (2 * math.pi))
                s = float(np.interp(a - 2 * math.pi * base, ang, s_)) + base * total
                # seen from the field the picture reads left to right: the bearing falls from left to right there
                u = -(s + shift) / u_m * float(e.get("flip", 1.0))
                if facing:
                    u = (float(q[2]) * facing[0] - float(q[0]) * facing[1] - low) / u_m
                if middle:
                    u = max(0.0, min(float(turns), u + (low - ends[0]) / u_m))
                top = next((o["top"] for o in e.get("own_top", ()) if all(in_box(p, o["box"]) for p in Q)), y1)
                v = v1 + (v0 - v1) * (float(q[1]) - y0) / (top - y0)
                if run:
                    u = run[2] + (u * u_m - run[0]) / (run[1] - run[0]) * (run[3] - run[2])
                elif runs:
                    u, v = u * u_m / 4.0, max(0.0, min(1.0, 1.0 - (float(q[1]) - y0) / (top - y0)))
                key = (tuple(round(float(k), 3) for k in q), round(u, 4), tuple(col), run == ())
                if key not in seen:
                    seen[key] = len(P)
                    P.append(tuple(float(k) * 100.0 for k in q))
                    UV.append((u, v if run == () else max(min(v, max(v0, v1)), min(v0, v1))))
                    grey = sum(col[:3]) / 3.0 if e.get("grey", True) else None
                    if "foot" in e:                                # one even fall of light, whichever old board a face came from
                        k = max(0.0, min(1.0, (float(q[1]) - y0) / (y1 - y0)))
                        grey = float(e["foot"]) + (255.0 - float(e["foot"])) * k
                    C.append(tuple(int(max(0, min(255, round((grey if grey is not None else k) * m)))) for k, m in zip(col, mul)) + (255,))
                row.append(seen[key])
            (blank if run == () else idx).append(row)
        parts = [(self.sc.material_index(m), sb.encode_words(sb.TRIANGLE_STRIP, sb.strips_to_indices(t)))
                 for m, t in ((e["material"], idx), (e.get("plain"), blank)) if t]
        return sb.static_shape(self.template, e["name"], P, C, UV, parts), dict(
            triangles=len(tris), length=round(total, 1), repeat_m=round(u_m, 2), turns=turns)

    @staticmethod
    def sliced(tris, facing, cuts):
        """the triangles (points, colours) cut along upright planes across one side of the field"""
        for c in sorted(set(cuts)):
            out = []
            for Q, cols in tris:
                w = [float(q[2]) * facing[0] - float(q[0]) * facing[1] - c for q in Q]
                if min(w) > -1e-6 or max(w) < 1e-6:
                    out.append((Q, cols))
                    continue
                for sign in (1.0, -1.0):
                    poly = []
                    for i in range(3):
                        j = (i + 1) % 3
                        a, b = w[i] * sign, w[j] * sign
                        if a >= 0:
                            poly.append((Q[i], cols[i]))
                        if a * b < 0:
                            k = a / (a - b)
                            poly.append((Q[i] + (Q[j] - Q[i]) * k, tuple(int(round(x + (y - x) * k)) for x, y in zip(cols[i], cols[j]))))
                    out += [([poly[0][0], poly[i][0], poly[i + 1][0]], [poly[0][1], poly[i][1], poly[i + 1][1]]) for i in range(1, len(poly) - 1)]
            tris = out
        return tris

    def digits(self):
        for e in self.spec.get("digits", ()):
            s, sign, k = self.sc.shape(e["shape"]), math.copysign(1.0, e["z"]), float(e.get("scale", 1.0))
            P = [list(p) for p in sb.shape_positions(s)]
            for name, (x, y) in sorted(e["at"].items()):
                ids = sorted({i for sub in s.submeshes if self.sc.materials[sub.material].name == name
                              for _m, ix in sb.decode_words(sub.words) for i in ix if P[i][2] * sign > 0})
                sb.require(ids, f"{e['shape']}: no {name} at that end")
                Q = np.array([P[i] for i in ids]) / 100.0
                c = (Q.min(axis=0) + Q.max(axis=0)) / 2.0
                for i, q in zip(ids, Q):
                    P[i] = [(x + (q[0] - c[0]) * k) * 100.0, (y + (q[1] - c[1]) * k) * 100.0, float(e["z"]) * 100.0]
            sb.set_positions(s, [tuple(float(v) for v in p) for p in P])

    def radial(self):
        for e in self.spec.get("radial", ()):
            at, n = [float(v) for v in e["at"]], 0
            K = [[np.array(k[key], float) for key in ("from", "to", "dy")] for k in e["knots"]]
            for s in self.sc.shapes:
                if not any(s.name == w or (w.endswith("*") and s.name.startswith(w[:-1])) for w in e["shapes"]) or struct.unpack_from("<I", s.record, 0x84)[0] != 0x32:
                    continue
                P = np.array(sb.shape_positions(s), float) / 100.0
                b = np.array([math.degrees(math.atan2(float(p[0]), float(p[2]))) for p in P])
                r = np.array([math.hypot(float(p[0]), float(p[2])) for p in P])
                F, T, Y = (np.array([np.interp(b, at, k[i], period=360.0) for k in K]) for i in range(3))
                for i in range(len(P)):
                    if r[i] <= F[0, i] or r[i] < 1e-6:
                        k = (float(T[0, i] - F[0, i]), float(Y[0, i])) if e.get("inside") else (0.0, 0.0)
                    else:
                        k = (float(np.interp(r[i], F[:, i], T[:, i] - F[:, i])), float(np.interp(r[i], F[:, i], Y[:, i])))
                    q = (r[i] + k[0]) / r[i] if r[i] > 1e-6 else 1.0
                    P[i] = (P[i, 0] * q, P[i, 1] + k[1], P[i, 2] * q)
                sb.set_positions(s, [tuple(float(v) * 100.0 for v in p) for p in P])
                n += 1
            sb.require(n, f"radial: no shape {e['shapes']}")

    def bowl(self, e, add):
        """Seats and walls between the measured rings of ``e``, in ``pieces`` round the field (each its own shape)."""
        at = [float(v) for v in e["at"]]
        line = lambda ref, b: (np.interp(b, at, e["lines"][ref[0]]["r"], period=360.0) + float(ref[1]),   # noqa: E731
                               np.interp(b, at, e["lines"][ref[0]]["y"], period=360.0) + float(ref[2]))
        n = int(e.get("pieces", 8))
        for k in range(n):
            b0, b1 = -180.0 + 360.0 * k / n, -180.0 + 360.0 * (k + 1) / n
            m = Parts(f"{e.get('name', 'bk_bowl')}{k}")
            for t, q in enumerate(e["parts"]):
                f0, f1 = q.get("range", (-180.0, 180.0))
                c0, c1 = max(b0, float(f0)), min(b1, float(f1))
                if c1 - c0 < 0.5:
                    continue
                mid = line(q["a"], np.array(at))[0].mean()
                half = math.degrees(float(q.get("aisle_w", 1.2)) / 2.0 / mid)
                spans = [(max(c0, a - half), min(c1, a + half)) for a in q.get("aisles", ()) if a + half > c0 and a - half < c1]
                step = float(q.get("step", 6.0))
                g = [c0 + (c1 - c0) * i / max(1, round((c1 - c0) / step)) for i in range(max(1, round((c1 - c0) / step)) + 1)]
                cuts = [v for ab in spans for v in ab]
                B = np.array(sorted({round(v, 4) for v in cuts} | {round(v, 4) for v in g if all(abs(v - c) > 0.6 for c in cuts)
                                                                  or v in (c0, c1)}))
                (ra, ya), (rb, yb) = line(q["a"], B), line(q["b"], B)
                S, C = np.array([math.sin(math.radians(float(v))) for v in B]), np.array([math.cos(math.radians(float(v))) for v in B])
                I = range(len(B))
                pt = lambda i, u: (S[i] * (ra[i] + (rb[i] - ra[i]) * u), ya[i] + (yb[i] - ya[i]) * u, C[i] * (ra[i] + (rb[i] - ra[i]) * u))   # noqa: E731
                A = np.array([pt(i, 0.0) for i in I])
                arc = np.concatenate([[0.0], np.cumsum(math.np_norm(np.diff(A, axis=0), axis=1))]) + math.radians(c0) * mid
                fac = {"in": lambda p: np.array([-p[0], 0.0, -p[2]]), "out": lambda p: np.array([p[0], 0.0, p[2]]),
                       "up": lambda p: np.array([0.0, 1.0, 0.0]), "down": lambda p: np.array([0.0, -1.0, 0.0])}[q["facing"]]
                col, u_m, (v0, v1) = self.colour(q), float(q.get("u_m", 8.0)), q.get("v", (1.0, 0.0))
                m.grid(q["material"], [[pt(i, 0.0) for i in I], [pt(i, 1.0) for i in I]],
                       [[(-arc[i] / u_m, v0) for i in I], [(-arc[i] / u_m, v1) for i in I]], col, fac, bool(q.get("two_sided")))
                rows = int(q.get("rows", 0))
                if not rows:
                    continue
                w = q.get("aisle")
                for a, b in spans if w else ():
                    ia, ib = (int(np.argmin(np.abs(B - v))) for v in (a, b))
                    lift = lambda i, u: tuple(np.array(pt(i, u)) + (0.0, 0.1, 0.0))   # noqa: E731
                    m.grid(w["material"], [[lift(ia, 0.0), lift(ib, 0.0)], [lift(ia, 1.0), lift(ib, 1.0)]],
                           [[(0.0, rows / 2.0), (float(w.get("u", 1.0)), rows / 2.0)], [(0.0, 0.0), (float(w.get("u", 1.0)), 0.0)]],
                           self.colour(w), fac)
                tread, rise = float((rb - ra).mean()) / rows, float((yb - ya).mean()) / rows

                def seat(i, d, y):
                    base = pt(i, d / (rows * tread))
                    return (base[0], base[1] + y - rise * d / tread, base[2])
                self.crowd(m, seat, [round(float(v), 4) for v in B], [(round(a, 4), round(b, 4)) for a, b in spans], 0.0, 0.0,
                           rows, tread, rise, t, float(q.get("crowd_shade", 1.0)))
            if m.P:
                add(m)

    # -- the new building ----------------------------------------------------------------------------------------
    def stand(self, m, st):
        path = path_of(st)
        mats = st["materials"]
        P0 = np.asarray(path, float)
        length = float(math.np_norm(np.diff(P0, axis=0), axis=1).sum())
        w_a, places = float(st.get("aisle_w", 1.2)), st.get("aisles", 0)
        if not isinstance(places, (list, tuple)):                  # a count: evenly spaced; a list: shares of the length
            places = [(i + 0.5) / int(places) for i in range(int(places))]
        n_a = len(places)
        mid = [min(max(float(v) * length, w_a / 2 + 0.05), length - w_a / 2 - 0.05) for v in places]
        spans = [(v - w_a / 2, v + w_a / 2) for v in mid]
        pts, s = _resample(path, [t for ab in spans for t in ab])
        P, N = _out(pts)

        def at(i, d, y):
            return (P[i, 0] + N[i, 0] * d, y, P[i, 1] + N[i, 1] * d)
        inward = lambda p: np.array([-p[0], 0.0, -p[2]])                  # noqa: E731
        up = lambda p: np.array([0.0, 1.0, 0.0])                          # noqa: E731
        down = lambda p: np.array([0.0, -1.0, 0.0])                       # noqa: E731
        outward = lambda p: np.array([p[0], 0.0, p[2]])                   # noqa: E731
        I = range(len(pts))

        def band(mat, d0, y0, d1, y1, facing, shade=1.0, shade1=None, two_sided=False):
            """The strip from (d0, y0) to (d1, y1) along the path in a named material of the stand."""
            q = mats[mat]
            u_m, (v0, v1) = float(q.get("u_m", 8.0)), q.get("v", (1.0, 0.0))
            if "v_m" in q:
                v0, v1 = 0.0, math.hypot(d1 - d0, y1 - y0) / float(q["v_m"])
            c = self.colour(q)
            cols = [tuple(k * shade for k in c[:3]) + (255,), tuple(k * (shade1 if shade1 is not None else shade) for k in c[:3]) + (255,)]
            m.grid(q["material"], [[at(i, d0, y0) for i in I], [at(i, d1, y1) for i in I]],
                   [[(s[i] / u_m, v0) for i in I], [(s[i] / u_m, v1) for i in I]], cols, facing, two_sided)
        profile = []
        for k, t in enumerate(st["tiers"]):
            d, y, rows = float(t["d"]), float(t["y"]), int(t["rows"])
            tread, rise, fh, lip = float(t.get("tread", 0.84)), float(t["rise"]), float(t.get("fascia", 1.2)), float(t.get("lip", 0.9))
            shade = float(t.get("shade", 1.0))
            d1, y1 = d + rows * tread, y + rows * rise
            band(t.get("fascia_material", "fascia"), d - 0.12, y - fh + lip, d - 0.12, y + lip, inward)
            band("fascia", d - 0.12, y + lip, d + 0.05, y + lip, up)
            back = float(t.get("back", 0.0))
            depth = float(t.get("depth", rows * tread + 1.5))
            if "soffit" in mats:
                band("soffit", d - 0.12, y - fh + lip, d + depth, y - fh + lip, down)
            band("seat", d, y, d1, y1, up, shade, shade * float(t.get("shade_back", 1.0)))
            if back > 0:
                band(t.get("back_material", "back"), d1 + 0.05, y1, d1 + 0.05, y1 + back, inward, float(t.get("back_shade", 1.0)))
            if n_a and "aisle" in mats:
                q = mats["aisle"]
                c = self.colour(q)
                for a, b in spans:
                    ia, ib = s.index(round(a, 4)), s.index(round(b, 4))
                    m.grid(q["material"], [[at(ia, d, y + 0.10), at(ib, d, y + 0.10)], [at(ia, d1, y1 + 0.10), at(ib, d1, y1 + 0.10)]],
                           [[(0.0, rows / 2.0), (float(q.get("u", 1.0)), rows / 2.0)], [(0.0, 0.0), (float(q.get("u", 1.0)), 0.0)]],
                           _rgba(c, shade), up)
            self.crowd(m, at, s, spans, d, y, rows, tread, rise, k, shade * float(t.get("crowd_shade", 1.0)))
            profile.append((d, y, d1, y1, back, fh, lip, depth))
        # the end walls, tier by tier, and the back of the building
        q = mats["side"]
        c = self.colour(q)
        top = max(p[3] + p[4] for p in profile)
        dmax = float(st.get("depth", max(p[0] + p[7] for p in profile)))
        for i, sgn in ((0, -1.0), (len(pts) - 1, 1.0)):
            j = 1 if i == 0 else len(pts) - 2
            t3 = np.array([P[i, 0] - P[j, 0], 0.0, P[i, 1] - P[j, 1]])
            for d, y, d1, y1, back, fh, lip, depth in profile:
                loop = [(d1, y - fh + lip), (d - 0.12, y - fh + lip), (d - 0.12, y + lip), (d1, y1 + 0.9)]
                m.poly(q["material"], [at(i, *a) for a in loop], [(a[0] / 6.0, -a[1] / 6.0) for a in loop], c, t3)
            for a, b in zip(st.get("ends", {}).get("boxes", ()), [None] * 99):
                d0, dd1, yy0, yy1 = a
                loop = [(d0, yy0), (dd1, yy0), (dd1, yy1), (d0, yy1)]
                m.poly(q["material"], [at(i, *a_) for a_ in loop], [(a_[0] / 6.0, -a_[1] / 6.0) for a_ in loop], c, t3)
        if "rear" in mats:
            band("rear", dmax, float(st.get("ground", 0.0)), dmax, float(st.get("top", top)), outward)
        for r in st.get("bands", ()):
            fac = {"in": inward, "out": outward, "up": up, "down": down}[r["facing"]]
            band(r["material"], *(float(v) for v in r["at"]), fac, float(r.get("shade", 1.0)), None, bool(r.get("two_sided")))

    def crowd(self, m, at, s, spans, d, y, rows, tread, rise, tier, shade):
        """Crowd billboards two rows a band, in the retail proportion (``mm.crowd_u``, ``mm.crowd_band_v``), cut at the
        aisles."""
        c = self.colour({"light": "crowd"})
        c = tuple(k * shade for k in c[:3]) + (255,)
        cuts = {round(v, 4) for ab in spans for v in ab}
        runs, run = [], []
        gap = False
        for i, v in enumerate(s):
            if v in cuts:
                if gap:
                    run, gap = [i], False
                else:
                    runs.append(run + [i])
                    run, gap = [], True
            elif not gap:
                run.append(i)
        runs.append(run)
        for b, k in enumerate(range(0, rows, 2)):
            n = min(2, rows - k)
            d0, y0 = d + k * tread, y + k * rise
            h = n * rise + 1.0
            for run in runs:
                if len(run) < 2:
                    continue
                bot = [at(i, d0 + 0.15, y0 + 0.2) for i in run]
                top = [at(i, d0 + 0.15 + 0.35 * n * tread, y0 + 0.2 + h) for i in run]
                vs = mm.crowd_band_v(bot, top, (run[0] * 0.37 + tier * 0.21 + b * 0.13) % 1.0)
                us = [mm.crowd_u(CROWD_QUARTERS[(b + tier) % 4], p, q) for p, q in zip(bot, top)]
                m.grid("crowd", [bot, top], [[(u[0], v) for u, v in zip(us, vs)], [(u[1], v) for u, v in zip(us, vs)]], c,
                       lambda p: np.array([-p[0], 0.0, -p[2]]))

    def shell(self, m, e):
        """``wall``: along a path between two heights; ``floor``: between two offsets of a path; ``box``: centre, size, yaw."""
        mat, c = e["material"], self.colour(e)
        uv = e.get("uv")
        if e["kind"] == "box":
            (cx, cy, cz), (w, h, dd) = e["centre"], e["size"]
            yaw = math.radians(float(e.get("yaw", 0.0)))
            U, V, W = np.array([math.cos(yaw), 0.0, -math.sin(yaw)]), np.array([0.0, 1.0, 0.0]), np.array([math.sin(yaw), 0.0, math.cos(yaw)])
            o = np.array([cx, cy, cz], float)
            k = float(e.get("uv_m", 4.0))
            for A, B, n, a, b in ((U, V, W, w, h), (U, V, -W, w, h), (W, V, U, dd, h), (W, V, -U, dd, h), (U, W, V, w, dd), (U, W, -V, w, dd)):
                depth = {id(W): dd, id(U): w, id(V): h}.get(id(n)) or (dd if abs(float(math.np_dot(n, W))) > 0.5 else w if abs(float(math.np_dot(n, U))) > 0.5 else h)
                f = o + n * depth / 2
                q = [[f - A * a / 2 + B * b / 2, f + A * a / 2 + B * b / 2], [f - A * a / 2 - B * b / 2, f + A * a / 2 - B * b / 2]]
                shade = 1.0 if n[1] >= 0 else 0.6
                m.grid(mat, q, [[(0, 0), (a / k, 0)], [(0, b / k), (a / k, b / k)]], _rgba(c, shade), lambda p, n=n: n)
            return
        P, N = _out(path_of(e))
        s = np.concatenate([[0.0], np.cumsum(math.np_norm(np.diff(P, axis=0), axis=1))])
        u_m = float(e.get("u_m", 8.0))
        (d0, y0), (d1, y1) = e["from"], e["to"]
        v0, v1 = e.get("v", (1.0, 0.0))
        if uv:
            u0, v0, u1, v1 = uv
            us = [u0 + (u1 - u0) * t / s[-1] for t in s]
        else:
            us = [t / u_m for t in s]
        A = [(P[i, 0] + N[i, 0] * d0, y0, P[i, 1] + N[i, 1] * d0) for i in range(len(P))]
        B = [(P[i, 0] + N[i, 0] * d1, y1, P[i, 1] + N[i, 1] * d1) for i in range(len(P))]
        fac = {"in": lambda p: np.array([-p[0], 0.0, -p[2]]), "out": lambda p: np.array([p[0], 0.0, p[2]]),
               "up": lambda p: np.array([0.0, 1.0, 0.0]), "down": lambda p: np.array([0.0, -1.0, 0.0])}[e["facing"]]
        # u runs left to right for a viewer on the side the face looks at
        right = np.cross(np.asarray(fac(A[0]), float), (0.0, 1.0, 0.0)) * -1.0
        if e["facing"] in ("in", "out") and float(math.np_dot(np.array(A[-1]) - np.array(A[0]), right)) < 0:
            us = [us[0] + us[-1] - u for u in us]
        m.grid(mat, [A, B], [[(u, v0) for u in us], [(u, v1) for u in us]], c, fac, bool(e.get("two_sided")))

    def tube(self, m, e):
        """A round (or many-sided) tower: ``rings`` [(height, radius)], each step in its own material and v range."""
        cx, cz = e["centre"]
        n = int(e.get("sides", 12))
        T = [2 * math.pi * i / n for i in range(n + 1)]
        for part in e["parts"]:
            (y0, r0), (y1, r1) = part["from"], part["to"]
            v0, v1 = part.get("v", (1.0, 0.0))
            u = float(part.get("u", 4.0))
            row = lambda y, r: [(cx + r * math.sin(t), y, cz + r * math.cos(t)) for t in T]   # noqa: E731
            flat = abs(y1 - y0) < 1e-6
            m.grid(part["material"], [row(y0, r0), row(y1, r1)], [[(u * i / n, v0) for i in range(n + 1)], [(u * i / n, v1) for i in range(n + 1)]],
                   self.colour(part), (lambda p, s=part.get("facing", "up"): np.array([0.0, 1.0 if s == "up" else -1.0, 0.0])) if flat else
                   (lambda p: np.array([p[0] - cx, 0.0, p[2] - cz])))

    def sign(self, m, e):
        """One art rectangle: ``centre``, ``size`` (w, h), ``yaw`` (0 faces -z, 180 faces +z, 90 faces -x), ``lean`` degrees
        (the top toward the viewer), ``uv`` [u0, v0, u1, v1] of the art."""
        yaw, lean = math.radians(float(e.get("yaw", 0.0))), math.radians(float(e.get("lean", 0.0)))
        f = np.array([-math.sin(yaw), 0.0, -math.cos(yaw)])
        right = np.cross((0.0, 1.0, 0.0), f)
        upv = np.array([0.0, math.cos(lean), 0.0]) + f * math.sin(lean)
        c = np.array(e["centre"], float)
        w, h = e["size"]
        u0, v0, u1, v1 = e.get("uv", (0.0, 0.0, 1.0, 1.0))
        # a viewer in front of the sign looks along -f: the viewer's right is up x f
        q = [[c - right * w / 2 + upv * h / 2, c + right * w / 2 + upv * h / 2], [c - right * w / 2 - upv * h / 2, c + right * w / 2 - upv * h / 2]]
        m.grid(e["material"], q, [[(u0, v0), (u1, v0)], [(u0, v1), (u1, v1)]], self.colour(e), lambda p: f, bool(e.get("two_sided")))


def before_cuts(sc, spec, material_colour, art):
    """The kit object of a venue with its lights read and the drawn textures noted, or None when it uses no part."""
    if not any(spec.get(k) for k in KEYS):
        return None
    k = Kit(sc, spec, material_colour, art)
    k.drawn = {sc.materials[x.material].texture for s in sc.shapes for x in s.submeshes}
    k.read_lights()
    return k


def build(k, template, node, *, in_box, triangles, vertices):
    """Every part of the venue as new shapes in the scene; returns what was made."""
    sc, spec = k.sc, k.spec
    k.template = template
    info = dict(parts=[], wraps=[])
    k.radial()
    k.add_art()
    k.repaint()
    k.recolour(in_box)
    k.turn(in_box, triangles)
    k.digits()

    def add(shape):
        sc.shapes.append(shape)
        sc.nodes.append(sb.node_for(node, shape.name, shape.name))
        info["parts"].append(shape.name)
    for e in spec.get("wrap", ()):
        shape, got = k.wrap(e, in_box, triangles, vertices)
        add(shape)
        info["wraps"].append(dict(name=e["name"], **got))
    for e in spec.get("bowl", ()):
        k.bowl(e, lambda m: add(m.shape(sc, template)))
    groups = {}
    for key, fn in (("stands", k.stand), ("shells", k.shell), ("tubes", k.tube), ("signs", k.sign)):
        for e in spec.get(key, ()):
            fn(groups.setdefault(e.get("group", f"bk_{key}"), Parts(e.get("group", f"bk_{key}"))), e)
    for m in groups.values():
        add(m.shape(sc, template))
    return info


def made_shapes(spec):
    out = {e["name"] for e in spec.get("wrap", ())}
    for e in spec.get("bowl", ()):
        out |= {f"{e.get('name', 'bk_bowl')}{k}" for k in range(int(e.get("pieces", 8)))}
    for key in ("stands", "shells", "tubes", "signs"):
        out |= {e.get("group", f"bk_{key}") for e in spec.get(key, ())}
    return out
