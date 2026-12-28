"""The picture the helmets mirror ("reflection", one in every stadium file) must fit the stadium it is mirrored in.

The game mirrors it at full strength in every stadium whose row says "indoor" and in every night game (0x8E880 returns 1.0),
and at 0.35 outdoors by day. An open blue sky at full strength colours the whole top of a shell: red reads pink,
burgundy mauve, and at 0.35 it still tints pewter and navy. So no file that is mirrored at full strength may hold a sky. The original keeps that rule in all of its
own files; a home we turn from open air into a hall must bring a dark interior.

The finished disc is read when NFL2K5_B81_BUILT_DISC names one; the original when NFL2K5_RETAIL_XISO does.
"""
from __future__ import annotations

import colorsys
import json
import os
import struct
import unittest
from pathlib import Path

import numpy as np

from mod_editor.core import nfl2k5_helmet_mirror as mirror
from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_sofi_model as so

ROOT = Path(__file__).resolve().parents[2]
UP = 2                              # the cube's third face looks straight up
TINT = 12.0                         # mean blue minus red of the upward face, either way (day skies +53, dusk -33, halls 0)
FLAT = 40.0                         # a lit sky fills the face, even its darkest tenth is 65 to 94; in every hall at most 15


def upward(bundle):
    """(tint, darkest tenth, mean, grey of a sky or None) of the picture's upward face, at the 64-pixel size a helmet mostly shows."""
    chunk, decoded, texture = so.reflection_chunk(bundle)
    base = chunk.system_bytes
    at = base + texture.palette_offset
    colours = np.frombuffer(decoded[at:at + 1024], np.uint8).reshape(256, 4)[:, 2::-1].astype(float)
    at = base + UP * so.CUBE_FACE_STRIDE + so.CUBE_EDGE ** 2
    face = colours[np.frombuffer(decoded[at:at + (so.CUBE_EDGE // 2) ** 2], np.uint8)]
    grey = face.mean(1)
    return float((face[:, 2] - face[:, 0]).mean()), float(np.percentile(grey, 10)), float(grey.mean()), mirror.sky_grey(grey)


def full_strength(indoor, name):
    """True when the game mirrors this file's picture at full strength: any hall, any night game."""
    return bool(indoor) or name[3] == "n"


def wrong(indoor, name, look):
    tint, darkest, _mean, sky = look
    return full_strength(indoor, name) and (abs(tint) > TINT or darkest > FLAT or sky is not None)


def survey(disc):
    """[(file, indoor, look)] of every stadium file on a disc whose row the game can load."""
    out = []
    with mm._outer_image()(str(disc)) as archive:
        entry = archive.entries[5]
        body = bytes(archive.read(entry.virtual_offset, entry.size)[rr.RESOURCE_HEADER_SIZE:])
        ids = {e.name_id: e for e in archive.entries}
        rows = {}
        for offset, fields in mm._stadium_records(body):
            code = fields["asset_code"][1]
            rows[code] = max(rows.get(code, 0), struct.unpack_from("<I", body, offset + 0x18)[0])
        for code, indoor in sorted(rows.items()):
            for time in "dan":
                for weather in "drs":
                    name = f"{code}{time}{weather}.iff"
                    e = ids.get(mm.name_id(name))
                    if e is not None:
                        out.append((name, indoor, upward(archive.read(e.virtual_offset, e.size))))
    return out


def disc_from(*names):
    for name in names:
        value = os.environ.get(name)
        if value and Path(value).is_file():
            return value
    return None


class HelmetMirror(unittest.TestCase):
    def check(self, disc):
        rows = survey(disc)
        self.assertGreater(len(rows), 300, "too few stadium files were found")
        faults = [f"{n} ({'hall' if i else 'open air'}): tint {l[0]:.0f}, darkest tenth {l[1]:.0f}, mean {l[2]:.0f}"
                  for n, i, l in rows if wrong(i, n, l)]
        self.assertEqual(faults, [], "a sky is mirrored at full strength on the helmets")
        return rows

    @unittest.skipUnless(disc_from("NFL2K5_B81_BUILT_DISC"), "set NFL2K5_B81_BUILT_DISC to a finished disc")
    def test_the_finished_disc_mirrors_no_sky_at_full_strength(self):
        self.check(disc_from("NFL2K5_B81_BUILT_DISC"))

    @unittest.skipUnless(disc_from("NFL2K5_RETAIL_XISO"), "set NFL2K5_RETAIL_XISO to the original disc")
    def test_the_original_keeps_the_rule_and_an_open_home_as_a_hall_breaks_it(self):
        rows = {n: l for n, _i, l in self.check(disc_from("NFL2K5_RETAIL_XISO"))}
        for name in ("s20dd.iff", "s20ad.iff", "s24dd.iff", "s24ad.iff"):
            self.assertFalse(wrong(0, name, rows[name]), name)
            self.assertTrue(wrong(1, name, rows[name]), name)

    @unittest.skipUnless(disc_from("NFL2K5_B81_BUILT_DISC"), "set NFL2K5_B81_BUILT_DISC to a finished disc")
    def test_the_finished_disc_has_a_neutral_picture_by_day_too(self):
        rows = [(n, l) for n, _i, l in survey(disc_from("NFL2K5_B81_BUILT_DISC")) if n[3] != "n"]
        self.assertEqual([n for n, l in rows if abs(l[0]) > TINT or l[3] is not None], [], "still a lit sky on the helmets")

    def picture(self, sky, stands=(30, 30, 30), light=(250, 250, 250)):
        out = np.zeros(mirror.PALETTE_AT + 1024, np.uint8)
        for k, c in enumerate((sky, stands, light)):
            out[mirror.PALETTE_AT + 4 * k:mirror.PALETTE_AT + 4 * k + 4] = (*c[::-1], 255)
        for face in range(mirror.FACES):
            out[face * mirror.STRIDE:(face + 1) * mirror.STRIDE - 64] = 0 if face == mirror.UP else 1
            out[face * mirror.STRIDE] = 2
        return out.tobytes()

    def test_a_day_sky_becomes_neutral_with_one_small_sun(self):
        new = np.frombuffer(mirror.neutral(self.picture((68, 88, 120)), 0), np.uint8)
        colours = new[mirror.PALETTE_AT:].reshape(256, 4)[:, :3].astype(int)
        self.assertTrue((colours.max(1) == colours.min(1)).all())
        for start, edge in mirror._levels():
            face = colours[new[mirror.UP * mirror.STRIDE + start:][:edge * edge], 0]
            self.assertEqual(int(np.median(face)), mirror.SKY)
            self.assertEqual(int(face.max()), 255)                                      # the sun is there at every size
            self.assertLess((face > 64).mean(), .04, edge)                               # and small
        self.assertIsNone(mirror.neutral(new.tobytes(), 0))                              # a second pass has nothing to do

    def test_nights_and_halls_stay_as_they_are(self):
        for sky in ((0, 0, 0), (9, 9, 9), (15, 15, 15)):
            self.assertIsNone(mirror.neutral(self.picture(sky), 0))

    def upward_face(self, face):
        """A picture whose upward face holds these greys (64 x 64 values, repeated for every size)."""
        out = np.frombuffer(self.picture((0, 0, 0)), np.uint8).copy()
        out[mirror.PALETTE_AT:].reshape(256, 4)[:] = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 4, 1)
        for start, edge in mirror._levels():
            at = mirror.UP * mirror.STRIDE + start
            out[at:at + edge * edge] = np.resize(face, edge * edge)
        return out.tobytes()

    def test_a_sky_between_dark_roof_edges_is_a_sky_and_rows_of_lamps_are_not(self):
        """Seattle's afternoon: 63 % flat sky, the rest roof. Dallas and SoFi: as bright on average, but only lamps' glow."""
        face = np.full(4096, 25, np.uint8)
        face[:2580] = 68
        new = mirror.neutral(self.upward_face(face), 0)
        self.assertIsNotNone(new)
        self.assertIsNone(mirror.neutral(new, 0))
        glow = np.linspace(0, 1, 4096) ** 2 * 255
        self.assertGreater(glow.mean(), 80)
        self.assertIsNone(mirror.neutral(self.upward_face(glow.astype(np.uint8)), 0))

    def test_every_club_keeps_its_colour_by_day(self):
        """Hue within 8 degrees and at least 80 % of the saturation on the crown; the screen formula and the shells were
        measured in the running game and in the helmet pictures of the 2026 kits."""
        shells = dict(KC=(204, 36, 42), TB=(75, 70, 65), WAS=(91, 15, 18), DEN=(8, 30, 57), CLE=(255, 61, 0),
                      DET=(176, 183, 188), HOU=(17, 27, 48), NYG=(11, 34, 101), PHI=(0, 72, 81), GB=(255, 182, 18))

        def look(c, added):
            r, g, b = np.clip(1.081 * (np.array(c, float) + added) - 20.7, 0, 255) / 255
            return colorsys.rgb_to_hsv(r, g, b)
        for club, c in shells.items():
            plain, now = look(c, 0), look(c, .35 * mirror.SKY)
            self.assertLessEqual(abs((now[0] - plain[0] + .5) % 1 - .5) * 360, 8, club)
            self.assertGreaterEqual(now[1], .8 * plain[1], club)

    def test_both_homes_turned_into_halls_carry_the_swap(self):
        for module, code in (("allegiant", "s20"), ("sofi", "s24")):
            pins = json.loads((ROOT / f"data/nfl2k5_{module}_model/pins.json").read_text())["bundles"]
            files = [b for b in pins if b["name"].startswith(code)]
            self.assertEqual(len(files), 9, code)
            for b in files:
                self.assertNotEqual(b["reflection"]["model_sha256"], b["reflection"]["retail_sha256"], b["name"])


if __name__ == "__main__":
    unittest.main()
