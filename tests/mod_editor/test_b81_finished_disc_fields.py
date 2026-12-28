"""The field pictures of all 32 homes, read back from the finished disc.

The steps after the field art (stadium models, playing surfaces, greens, lights, snow) write the same files again. A step that
starts from the original disc and leaves a picture out loses it without a word: up to 12/23 six homes had the 2004 yard
numbers that way, although the right pictures were in the tree. This reads the disc itself, whatever the order of the steps.
"""
from __future__ import annotations

import os
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_modern_venues_2026 as mv
from mod_editor.core import nfl2k5_playoff_field_art as pfa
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
