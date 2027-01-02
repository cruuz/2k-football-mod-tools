"""b82 numbers: no digit loses a pixel of its border, in any number 0 to 99, of any kit, front and back, home, away and alternates.

Noah's rule through the coordinator (2027-01-02), after the first centred numbers let the chest's middle decal cut the wide digits of eleven
clubs' pairs: "no digit may lose a single pixel of its border, on any pair 0 to 99, any club, front and back, home, away and alternates ... no
pair may be worse than in v0.10.1."

How it is shown: the decals of both player bodies (chest, back and shoulders, with and without neck rolls) are read from the game's scenes with the
straight coordinates on them, every line of texels is followed across their triangles, and every digit's whole visible part, its soft edge included (SOFT), must
lie on the decals ``layout`` shows it on. ``test_b82_number_centring`` proves the game's routine does what ``layout`` says. The
digits of all 700 finished kits are in tests/fixtures/b82_digit_boxes.json (tools/b82_numbers/digit_boxes.py); their pictures' checksums are
compared with the document, so that redrawn digits need a new file. What is whole cannot be worse than in v0.10.1. The sleeves keep the
game's own decals and placing, so they are v0.10.1's."""
from __future__ import annotations

import base64
import json
import struct
import sys
import unittest
import zlib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_REPO_ROOT / "tools" / "b82_numbers"), str(_REPO_ROOT / "tools"), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

import digit_boxes  # noqa: E402
import nfl_scne_gltf as scenes  # noqa: E402
from gltf_decals import islands  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402
from mod_editor.core import nfl2k5_number_kerning as nk  # noqa: E402
from mod_editor.core import nfl2k5_player_parts as parts  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as art  # noqa: E402
from mod_editor.core import nfl2k5_uniform_slots as slots  # noqa: E402
from tests.mod_editor import test_nfl2k5_hair_styles as base  # noqa: E402

FIXTURE = _REPO_ROOT / "tests" / "fixtures" / "b82_digit_boxes.json"
ROWS = 256                                              # lines across a texture's height
CHEST = ("NUMBER", "NECKROLL4_NUMBER")
SOFT = 0.9                                              # texels beyond the outline where the softest edge has faded to a twentieth
NEAR = 0.0005                                            # a line of texels may miss a decal's rim by this much (the scene's own rounding)


def digit_sets():
    """[(family, texture width, [kits], {digit: (left, right, top, bottom) in texels})]"""
    data = json.loads(FIXTURE.read_text(encoding="utf-8")); raw = zlib.decompress(base64.b85decode(data["boxes"]))
    return [(family, width, kits.split(), digit_boxes.unpacked(raw[80 * i:80 * i + 80])) for i, (family, width, kits) in enumerate(data["sets"])]


def triangles(lay, decoded, row):
    out = []
    for mode, indices in scenes.decode_batches(decoded, row["command"], row["words"]):
        mode, ids, _how = scenes.gltf_topology(mode, indices)
        out += [ids[i:i + 3] for i in range(0, len(ids) - 2, 3)] if mode == 4 else [ids[i:i + 3] for i in range(len(ids) - 2)]
    return [t for t in out if len(set(t)) == 3]


def decals(key, decoded):
    """{(set, place): {cell: [(points' places (x from the middle line, v) in textures), ...] the triangles}} of one body, the helmets' left out"""
    lay = hair.layout(key, decoded); at, step = lay.streams[0]; uv_at, uv_step = lay.streams[1]
    points = np.ndarray((lay.vertex_count, 3), "<i2", decoded, at, (step, 2)).astype(float)
    lane = np.ndarray((lay.vertex_count, 2), "<i2", decoded, uv_at, (uv_step, 2)).astype(float)
    su, sv, ou, ov = struct.unpack_from("<4f", decoded, lay.shape + models.UV_CONSTANT_OFFSET); norm = np.where(lane >= 0, lane / 32767, lane / 32768)
    place = np.c_[4 * (norm[:, 0] * su + ou), 2 * (norm[:, 1] * sv + ov)]; out = {}
    for row in lay.submesh_rows:
        name = row["name"]
        if "NUMBER" not in name or "helmet" in name or "sleeve" in name:
            continue
        family = "arm" if "shoulder" in name else "jersey"; geo = nk.GEOMETRY[family]; middle = {"L": 0.5 + geo["D"], "M": geo["aM"], "R": 0.5 - geo["D"]}[name[-1]]
        tris = np.array(triangles(lay, decoded, row)); two = [tris[i] for i in islands(tris)]; assert len(two) == 2, name
        two.sort(key=lambda t: points[np.unique(t), 0 if family == "arm" else 2].mean())               # right arm, left arm; back, front
        for where, part in zip(("right", "left") if family == "arm" else ("back", "front"), two):
            out.setdefault((name[:-2], where), {})[name[-1]] = [place[t] - (middle, 0) for t in part]
    return out


def spans(tris):
    """(ROWS, 2) the first and the last place across on every line of texels; the decal must be in one piece on each"""
    out = np.full((ROWS, 2), np.nan)
    for i, v in enumerate((np.arange(ROWS) + 0.5) / ROWS):
        cuts = []
        for t in tris:
            xs = [a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1]) for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])) if (a[1] <= v) != (b[1] <= v)]
            if xs:
                cuts.append((min(xs), max(xs)))
        if cuts:
            cuts.sort(); lo, hi = cuts[0]
            for a, b in cuts[1:]:
                assert a <= hi + NEAR, "a decal with a hole"
                hi = max(hi, b)
            out[i] = lo, hi
    return out


class Fixture(unittest.TestCase):
    def test_it_is_about_the_digits_the_kits_wear_now(self):
        data = json.loads(FIXTURE.read_text(encoding="utf-8")); rows = art.document()["kits"]
        self.assertEqual(set(data["art"]), set(rows))
        self.assertEqual([k for k in rows if data["art"][k] != digit_boxes.art_of(rows[k])], [], "redrawn digits: run tools/b82_numbers/digit_boxes.py on a finished disc")
        self.assertEqual(sorted(k for f, _w, kits, _b in digit_sets() if f == "jersey" for k in kits), sorted(rows))

    def test_narrower_digits_only_where_a_pair_does_not_fit(self):
        """this season's 32 clubs: nobody on chest and back, the Titans nowhere; the Falcons' shoulders by 14 %, others' by up to 9 % because the
        measured gap needs the room on the small patches (v0.10.1 narrowed every club's by 9 to 15 %)"""
        got = {}
        for family, width, kits, boxes in digit_sets():
            for kit in kits:
                if kit[2:] in ("H0", "A0") and kit[:2] in slots.FRANCHISES:
                    got[family, kit] = nk.u_scale(nk.fields_from_boxes(boxes, width, family, nk.gap_of(kit))) / 4
        self.assertEqual({k: v for k, v in got.items() if v != 1 and (k[0] == "jersey" or k[1][:2] == "28")}, {})
        self.assertEqual(sorted(k[1] for k, v in got.items() if v > 1.10), ["01A0", "01H0"]); self.assertLess(max(got.values()), 1.16)


@unittest.skipUnless(base.PACK0.is_file() and base.INVENTORY.is_file(), "private USA pack 0 required")
class Whole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = {}
        for key in (nk.LO_BODY, nk.HI_BODY):
            scene = nk.straight_decals(key, parts.scene(base.retail_outer3(), key)); assert nk.decal_state(key, scene) == "straight"
            for (group, where), cells in decals(key, scene).items():
                cls.places[key, group, where] = {c: spans(t) for c, t in cells.items()}

    def cut(self, family, width, boxes, gap):
        """[(textures missing, decals, number, digit)] of everything not wholly shown"""
        fields = nk.fields_from_boxes(boxes, width, family, gap); geo = nk.GEOMETRY[family]; middle = {"L": 0.5 + geo["D"], "M": geo["aM"], "R": 0.5 - geo["D"]}
        scale = nk.u_scale(fields) / 4; out = []; sides = {}
        for number in range(100):
            shown = [{"M": None}] if number < 10 else nk.layout(fields, number)
            for digit, cells in zip((number,) if number < 10 else divmod(number, 10), shown):
                left, right, _t, _b = boxes[digit]; at = []
                for cell, offset in cells.items():
                    s, o = (1.0, 0.0) if offset is None else (scale, offset)
                    at.append(((left - SOFT) / width - o) / s - middle[cell]); at.append(((right + SOFT) / width - o) / s - middle[cell])
                self.assertLess(max(abs(a - b) for a, b in zip(at, at[:2] * 2)), 1e-5)
                key = digit, "".join(sorted(cells)); lo, hi = sides.get(key, (9.0, -9.0))
                # the furthest left and the furthest right any number puts this digit on these decals, and the numbers that do
                sides[key] = min((at[0], number), lo) if isinstance(lo, tuple) else (at[0], number), max((at[1], number), hi) if isinstance(hi, tuple) else (at[1], number)
        for name, cells in self.places.items():
            if (family == "arm") != ("shoulder" in name[1]):
                continue
            for (digit, on), ((lo, n_lo), (hi, n_hi)) in sides.items():
                top, bottom = boxes[digit][2:]; lines = slice(max(0, int((top - SOFT) / width * ROWS)), min(ROWS, int(np.ceil((bottom + SOFT) / width * ROWS))))
                part = [cells[c][lines] for c in on]; self.assertFalse(np.isnan(part).any(), name)
                if len(part) == 2:
                    self.assertTrue((np.maximum(part[0][:, 0], part[1][:, 0]) <= np.minimum(part[0][:, 1], part[1][:, 1])).all(), name)        # no slit between them
                missing = max(float(np.min([p[:, 0] for p in part], axis=0).max() - lo), 0), max(float(hi - np.max([p[:, 1] for p in part], axis=0).min()), 0)
                out += [(round(m, 4), name, n, digit) for m, n in zip(missing, (n_lo, n_hi)) if m > NEAR]
        return sorted(out, key=lambda r: -r[0])

    def test_there_are_all_the_decals(self):
        places = {(k, g, w) for k in (nk.LO_BODY, nk.HI_BODY) for g in CHEST for w in ("front", "back")} | {
            (k, f"{roll}NUMBER_shoulder_{s}", w) for k in (nk.LO_BODY, nk.HI_BODY) for roll in ("", "NECKROLL4_", "NECKROLL123_") for s in "AB" for w in ("left", "right")}
        self.assertEqual(set(self.places), places); self.assertTrue(all(set(c) == set("LMR") for c in self.places.values()))

    def test_every_patch_reaches_as_far_as_fit_says(self):
        for name, cells in self.places.items():
            fit = nk.FIT["arm" if "shoulder" in name[1] else "jersey"]; lines = slice(4, ROWS - 4)
            self.assertGreaterEqual(-cells["L"][lines, 0].max(), fit - 0.001, name); self.assertGreaterEqual(cells["R"][lines, 1].min(), fit - 0.001, name)
            self.assertLess(np.abs(cells["L"][lines, 1]).max(), 0.004, name); self.assertLess(np.abs(cells["R"][lines, 0]).max(), 0.004, name)

    def test_no_digit_of_any_kit_is_cut_in_any_number(self):
        cut = []; kits = {"jersey": 0, "arm": 0}
        for family, width, names, boxes in digit_sets():
            for gap in {nk.gap_of(k) for k in names}:
                cut += [(names[0], *c) for c in self.cut(family, width, boxes, gap)[:3]]
            kits[family] += len(names)
        self.assertEqual(cut[:10], [], f"{len(cut)} sets of digits")
        self.assertEqual(kits["jersey"], 700); self.assertGreater(kits["arm"], 600)

    def test_it_would_notice(self):
        """the same digits a tenth wider than the patches allow are reported"""
        family, width, _kits, boxes = next(s for s in digit_sets() if "28H0" in s[2] and s[0] == "jersey")
        wide = {d: (width / 2 - 24, width / 2 + 24, 1.0, 63.0) for d in boxes}; self.assertEqual(self.cut(family, width, boxes, 0.071), [])
        fit = dict(nk.FIT); nk.FIT["jersey"] = 0.80
        try:
            self.assertTrue(self.cut(family, width, wide, 0.071))
        finally:
            nk.FIT.update(fit)


if __name__ == "__main__":
    unittest.main()
