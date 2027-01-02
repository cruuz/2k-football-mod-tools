"""The field pictures of all 32 homes, read back from the finished disc.

The steps after the field art (stadium models, playing surfaces, greens, lights, snow) write the same files again. A step that
starts from the original disc and leaves a picture out loses it without a word: up to 12/23 six homes had the 2004 yard
numbers that way, although the right pictures were in the tree. This reads the disc itself, whatever the order of the steps.
"""
from __future__ import annotations

import os
import struct
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from mod_editor.core import nfl2k5_espn25_fields as fields
from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_modern_venues_2026 as mv
from mod_editor.core import nfl2k5_playoff_field_art as pfa
from mod_editor.core import nfl2k5_scne_builder as sb
from mod_editor.core import nfl2k5_super_bowl_hosts as hosts

DISC, RETAIL = os.environ.get("NFL2K5_B81_REVIEWED_TEST_DISC"), os.environ.get("NFL2K5_RETAIL_XISO")
TIMES = tuple(t + w for t in "dan" for w in "drs")
#: mean difference of a picture from the one it must be, 0 to 255: the palette alone gives up to 0.2; the least visible loss
#: (Miami's white numbers against the 2004 ones) gives 19
SAME = 1.0
#: club paint of 2026 against the picture of the original disc in the same file: a picture left alone gives 0. The least one is
#: the horseshoe of Indianapolis with 1.9, the same mark as in 2004 in today's blue
REPAINTED = 1.0
#: SoFi Stadium has one turf: the Chargers play on the Rams' yard numbers (nfl2k5_sofi_model.TURF_MATERIALS)
ONE_TURF = {"s24": "s23"}
CLUB_PICTURES = ("center_logo",) + tuple(f"endzone_{e}_{p}" for e in "NS" for p in "LMR")


def off(a, b):
    """Mean difference of two pictures, colour counted by how much of it is painted."""
    if a is None or b is None or a.shape != b.shape:
        return 255.0
    a, b = (np.dstack([v[..., :3] * (v[..., 3:] / 255.0), v[..., 3:]]) for v in (a.astype(float), b.astype(float)))
    return float(np.abs(a - b).mean())


def pictures(data, names):
    rec, decoded = mm._scene(data, mm.bundle_scenes(data)["field"])
    rows, system = mm.texture_rows(rec), int(rec["system_bytes"])
    return {n: mm.read_p8(decoded, system, rows[n])[0] if n in rows else None for n in names}


def compare(home, new, old, turf=None):
    """(yard numbers off from what they must be, {club picture: difference from the original disc}) of one field file.
    turf: the original file whose yard numbers this home uses, when that is another home's."""
    listed = mv.default_numbers(home)
    a, b = (pictures(d, ("numbers",) + CLUB_PICTURES) for d in (new, old))
    wanted = listed[0]["rgba"] if listed else pictures(turf, ("numbers",))["numbers"] if turf else b["numbers"]
    return off(a["numbers"], wanted), {n: off(a[n], b[n]) for n in CLUB_PICTURES if a[n] is not None and b[n] is not None}


def _read(path, name):
    with mm._outer_image()(path) as archive:
        entry = next((e for e in archive.entries if e.name_id == mm.name_id(name)), None)
        return None if entry is None else archive.read(entry.virtual_offset, entry.size)


def _job(job):
    disc, retail, code, home, time = job
    new = _read(disc, code + time + ".iff")
    if new is None:
        return code, home, time, None
    turf = _read(retail, ONE_TURF[code] + time + ".iff") if code in ONE_TURF else None
    return code, home, time, compare(home, new, _read(retail, home + time + ".iff"), turf)


#: the places the game itself fills with the two clubs' end zone pictures: its own Super Bowl stadiums and ours
NEUTRAL = ("s40", "s41", "s42", "s43", "s44", "s45", "s49") + tuple(h["code"] for h in hosts.HOSTS + hosts.LATER_HOSTS)
PANELS = tuple(f"endzone_{e}_{p}" for e in "NS" for p in "LMR")


def panel_heights(data):
    """{panel: (top, bottom)} of the part of its picture each end zone panel of a field file shows, 0 and 1 for all of it."""
    _chunk, rec, decoded = fields._field_chunk(data)
    return heights(rec, decoded)


def heights(rec, decoded):
    found = {}
    for sm in rec["submeshes"]:
        if sm["material_name"] in PANELS:
            shape = next(s for s in rec["shapes"] if s["index"] == sm["shape_index"])
            stream = next(v for v in shape["vertex_streams"] if v["stream_index"] == 1)
            words = bytes(decoded[sm["command_offset"]:sm["command_offset"] + 4 * sm["primary_command_word_count"]])
            _su, scale, _ou, offset = struct.unpack_from("<4f", decoded, shape["record_offset"] + 0x30)
            v = [struct.unpack_from("<h", decoded, stream["offset"] + stream["stride"] * i + 6)[0] / 32767 * scale + offset
                 for _mode, ix in sb.decode_words(words) for i in ix]
            found[sm["material_name"]] = (round(min(v), 2) + 0.0, round(max(v), 2) + 0.0)
    return found


def _panels_job(job):
    data = _read(*job)
    return job[1], None if data is None else panel_heights(data)


class WholeEndZones(unittest.TestCase):
    """01/02, jimbo39_: the end zone graphics of the Super Bowl stadiums were cut in half. Atlanta and Dallas keep both ends in
    one picture, and their Super Bowl copies kept that, although the game puts the two clubs' whole pictures there."""

    @staticmethod
    def field(split):
        """A field with the six panels, each four points (u, v as the game stores them), in one picture per pair if split."""
        out, rec = bytearray(0x100), dict(shapes=[dict(index=0, record_offset=0, vertex_streams=[dict(stream_index=1, offset=0x100, stride=8)])], submeshes=[])
        struct.pack_into("<4f", out, 0x30, 0.5, 0.5, 0.5, 0.5)
        for n, name in enumerate(PANELS):
            low, high = (0.0, 1.0) if not split else (0.504, 0.996) if "_S_" in name else (0.004, 0.496)
            for u, v in ((0, low), (1, low), (1, high), (0, high)):
                out += struct.pack("<4h", 0, 0, round((u - 0.5) * 2 * 32767), round((v - 0.5) * 2 * 32767))
        for n, name in enumerate(PANELS):
            words = sb.encode_words(8, [4 * n, 4 * n + 1, 4 * n + 2, 4 * n + 3])
            rec["submeshes"].append(dict(material_name=name, shape_index=0, command_offset=len(out), primary_command_word_count=len(words) // 4))
            out += words
        return rec, out

    def test_a_split_field_gets_whole_panels_the_right_way_up(self):
        rec, out = self.field(True)
        before = bytes(out)
        self.assertEqual(heights(rec, out)["endzone_S_M"], (0.5, 1.0))
        ranges = fields._whole_end_zones(out, rec)
        self.assertEqual(heights(rec, out), {n: (0.0, 1.0) for n in PANELS})
        self.assertEqual(bytes(out), bytes(self.field(False)[1]))             # same corner at the top, nothing else touched
        self.assertEqual(len(ranges), 24)
        restored = bytearray(out)
        for at, size in ranges:
            restored[at:at + size] = before[at:at + size]
        self.assertEqual(bytes(restored), before)

    def test_a_whole_field_stays_as_it_is(self):
        rec, out = self.field(False)
        before = bytes(out)
        self.assertEqual(fields._whole_end_zones(out, rec), [])
        self.assertEqual(bytes(out), before)

    @unittest.skipUnless(DISC, "needs the finished disc")
    def test_every_super_bowl_stadium_of_the_disc_shows_whole_pictures(self):
        with ProcessPoolExecutor(int(os.environ.get("NFL2K5_TEST_WORKERS", "4"))) as pool:
            seen = dict(pool.map(_panels_job, [(DISC, c + t + ".iff") for c in NEUTRAL for t in TIMES], chunksize=4))
        self.assertEqual([n for n, panels in seen.items() if panels is None and n[:3] in ("s40", "s45", "h41", "h42", "h43", "h44")], [])
        self.assertEqual({n: p for n, p in seen.items() if p is not None and p != {k: (0.0, 1.0) for k in PANELS}}, {})

    @unittest.skipUnless(DISC, "needs the finished disc")
    def test_every_host_is_made_with_whole_end_zones_and_its_home_keeps_its_own(self):
        from mod_editor.core import nfl2k5_super_bowl_walls as walls
        marks = walls.Marks(None, None)
        for host in hosts.HOSTS + hosts.LATER_HOSTS:
            with self.subTest(host["event"]):
                home = _read(DISC, host["source"] + "nd.iff")
                own = panel_heights(home)
                copy, _receipt = hosts.super_bowl_field(home, host, marks)
                self.assertEqual(panel_heights(copy), {n: (0.0, 1.0) for n in PANELS})
                self.assertEqual(panel_heights(home), own)


@unittest.skipUnless(DISC and RETAIL, "needs the finished disc and the original one")
class FinishedDiscFields(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        jobs = [(DISC, RETAIL, v, v, t) for v in pfa.VENUES for t in TIMES]
        jobs += [(DISC, RETAIL, h["code"], h["source"], t) for h in hosts.HOSTS + hosts.LATER_HOSTS for t in TIMES]
        with ProcessPoolExecutor(int(os.environ.get("NFL2K5_TEST_WORKERS", "4"))) as pool:
            cls.seen = list(pool.map(_job, jobs, chunksize=4))

    def test_all_homes_are_there_in_every_time_of_day_and_weather(self):
        self.assertEqual(len(pfa.VENUES), 32)
        self.assertEqual([c + t for c, h, t, r in self.seen if c == h and r is None], [])

    def test_yard_numbers_of_every_home_and_every_later_super_bowl(self):
        """The 2026 picture where data/nfl2k5_modern_venues_2026/numbers lists the home, the original one everywhere else."""
        wrong = {}
        for code, home, time, result in self.seen:
            if result and result[0] > SAME:
                wrong.setdefault(f"{code} from {home}" if code != home else home, []).append(f"{time} {result[0]:.0f}")
        self.assertEqual(wrong, {}, "wrong yard numbers in these fields (time and weather, how far off)")

    def test_no_home_shows_an_end_zone_or_midfield_of_2004(self):
        left = {f"{c}{t} {n}": round(d, 1) for c, h, t, r in self.seen if c == h and r for n, d in r[1].items() if d < REPAINTED}
        self.assertEqual(left, {}, "pictures of the original disc in these fields")


if __name__ == "__main__":
    unittest.main()
