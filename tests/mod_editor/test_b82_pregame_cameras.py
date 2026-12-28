"""The pregame cameras of our stadiums move over their whole 8 s, as the 2004 ones do (b82: SoFi's first shot
stood still under the matchup card)."""
import importlib
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mod_editor.core import nfl2k5_metlife_model as mm  # noqa: E402
from mod_editor.core import nfl2k5_sofi_model as sm  # noqa: E402
from mod_editor.core import nfl2k5_usbank_model as um  # noqa: E402

EXTRACTED = ROOT / "extracted" / "ESPN NFL 2K5 (USA)"
#: venue: (model module, the function that gives its shots, the module whose camera writer it uses)
VENUES = {
    "s00": ("state_farm", "state_farm_shots", um), "s01": ("mercedes_benz", "mb_shots", sm),
    "s03": ("highmark", "highmark_shots", sm), "s07": ("att", "att_shots", sm),
    "s11": ("lucas_oil", "lucas_oil_shots", um), "s12": ("everbank", "everbank_shots", sm),
    "s14": ("hard_rock", "hard_rock_shots", sm), "s15": ("usbank", "usbank_shots", um),
    "s18": ("metlife", "metlife_shots", mm), "s19": ("metlife", "metlife_shots", mm),
    "s20": ("allegiant", "allegiant_shots", sm), "s23": ("sofi", None, sm), "s24": ("sofi", None, sm),
    "s25": ("levis", "levis_shots", sm), "s32": ("practice_field", "practice_shots", sm), "s40": ("sofi", None, sm),
}
SECONDS = 8.0


def module(venue):
    return importlib.import_module(f"mod_editor.core.nfl2k5_{VENUES[venue][0]}_model")


def shots(venue):
    fn = VENUES[venue][1]
    return getattr(module(venue), fn)() if fn else sm.sofi_shots(venue)


def curve(decoded, comp, tick):
    """The value the game plays at ``tick``: the segment's cubic, its own clock from 0."""
    times = [struct.unpack_from("<H", decoded, comp["times"] + 2 * i)[0] for i in range(comp["count"] + 1)]
    seg = max(i for i in range(comp["count"]) if times[i] <= tick)
    a, b, c, d = struct.unpack_from("<4f", decoded, comp["segs"] + 16 * seg)
    t = tick - times[seg]
    return ((a * t + b) * t + c) * t + d


def in_picture(d, yaw, pitch, fov):
    """The direction ``d`` lies in the game's 16:9 picture (``fov`` is its width), with 3 degrees of margin."""
    f = np.array([-np.sin(yaw) * np.cos(pitch), np.sin(pitch), -np.cos(yaw) * np.cos(pitch)])
    right = np.array([np.cos(yaw), 0.0, -np.sin(yaw)])
    x, y, z = d @ right, d @ np.cross(right, f), d @ f
    half = np.radians(fov) / 2
    tall = np.arctan(np.tan(half) * 9 / 16)
    return z > 0 and abs(np.arctan2(x, z)) <= half + 0.05 and abs(np.arctan2(y, z)) <= tall + 0.05


class Curve(unittest.TestCase):
    def comp(self, times):
        out = bytearray(16 * (len(times) - 1) + 2 * len(times))
        comp = dict(count=len(times) - 1, segs=0, times=16 * (len(times) - 1))
        for i, tick in enumerate(times):
            struct.pack_into("<H", out, comp["times"] + 2 * i, tick)
        return out, comp

    def test_a_move_is_one_steady_movement_over_every_segment_and_meets_the_pose(self):
        out, comp = self.comp([0, 700, 1500, 2400])
        mm.write_curve(out, comp, dict(move=dict(at=4, z=2.5)), "z", 1000.0)
        for second, want in ((0, 0.0), (2, 500.0), (4, 1000.0), (6, 1500.0), (8, 2000.0)):
            self.assertAlmostEqual(curve(out, comp, second * 300), want, places=1)
        mm.write_curve(out, comp, dict(move=dict(at=4, z=2.5)), "yaw", 1000.0)          # this move does not turn
        self.assertAlmostEqual(curve(out, comp, 1700), 1000.0, places=3)

    def test_without_a_move_the_older_rule_stays(self):
        out, comp = self.comp([0, 2400])
        mm.write_curve(out, comp, dict(rates=dict(x=1.0)), "x", 50.0)
        self.assertAlmostEqual(curve(out, comp, 2400), 850.0, places=1)
        out, comp = self.comp([0, 1200, 2400])
        mm.write_curve(out, comp, dict(rates=dict(x=1.0)), "x", 50.0)
        self.assertAlmostEqual(curve(out, comp, 2400), 50.0, places=3)


class Paths(unittest.TestCase):
    def test_no_camera_runs_into_the_building_or_shows_a_lens_flare_marker(self):
        """At least 0.9 m from every point of the model on the way (the field shots stand 1 m over the grass)."""
        for venue in VENUES:
            model = module(venue).build(venue=venue)
            flares = getattr(module(venue), "flare_points", lambda _model: ())(model)
            points = np.concatenate([np.array(m.P, float) for m in model.meshes.values() if m.P])
            for k, shot in enumerate(shots(venue)):
                move = shot.get("move")
                if not move:
                    continue
                self.assertTrue(0 <= move["at"] <= SECONDS)
                speed = np.array([move.get(c, 0.0) for c in "xyz"])
                for t in np.linspace(0, SECONDS, 33):
                    eye = np.array(shot["eye"], float) + speed * (t - move["at"])
                    self.assertGreater(np.min(np.linalg.norm(points - eye, axis=1)), 0.9, (venue, k + 1, t))
                    yaw, pitch = (np.radians(shot[c] + move.get(c, 0.0) * (t - move["at"])) for c in ("yaw", "pitch"))
                    for p in flares:
                        self.assertFalse(in_picture(np.array(p, float) - eye, yaw, pitch, shot["fov"]), (venue, k + 1, t, "flare"))

    @unittest.skipUnless(EXTRACTED.is_dir(), "needs the hydrated retail archive")
    def test_every_camera_moves_in_every_file(self):
        """Written into each 2004 scene, no part of a move is lost in a constant, and no camera stands."""
        for venue, (_name, _fn, writer) in VENUES.items():
            read = getattr(module(venue), "read_retail", None) or module(venue)._read_retail
            for name, bundle in read(EXTRACTED).items():
                if name[:3] != venue:
                    continue
                _chunk, retail = mm._cameras_chunk(bundle)
                info = mm.parse_cameras(retail)
                out = writer.write_cameras(retail, shots(venue))
                self.assertEqual(len(out), len(retail))
                for k, shot in enumerate(shots(venue)):
                    gone = {}
                    for ch in info["channels"]:
                        if ch["camera"] != k or ch["field"] != 0x10:
                            continue
                        for comp in ch["comps"]:
                            label = mm.CAMERA_COMPONENTS[comp["bit"]]
                            unit = 100.0 if label in "xyz" else mm.BAM
                            gone[label] = 0.0 if "const" in comp else (curve(out, comp, 2399) - curve(out, comp, 0)) / unit
                    self.assertGreater(max(abs(v) for v in gone.values()), 1.0, (name, k + 1, gone))
                    for label, speed in shot.get("move", {}).items():
                        if label != "at":
                            self.assertAlmostEqual(gone.get(label, 0.0), speed * 2399 / 300, delta=0.05, msg=(name, k + 1, label))


if __name__ == "__main__":
    unittest.main()
