"""LED ribbons begin and end between two words (12/24: seen cut at SoFi in the running game, then found in five more homes).

The spans are the words and marks of each ribbon's picture, measured on the reviewed art, in repeats of the picture. SoFi's own
test stands with its model."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def points(model, material, low, high):
    """(u, x, z) of every point of ``material`` between two heights."""
    out = []
    for mesh in model.meshes.values():
        for i in sorted({i for strip in mesh.groups.get(material, ()) for i in strip}):
            x, y, z = mesh.P[i]
            if low <= y <= high:
                out.append((float(mesh.UV[i][0]), float(x), float(z)))
    return out


class RibbonEnds(unittest.TestCase):
    def clear(self, u, words, what):
        for a, b in words:
            self.assertFalse(a < u % 1.0 < b or a < u % 1.0 + 1.0 < b, f"{what}: u {u:.3f} cuts the word {a}..{b}")

    def test_atlanta_beside_the_tunnel_hoods(self):
        from mod_editor.core import nfl2k5_mercedes_benz_model as m
        words = [(.037, .240), (.351, .400), (.537, .740), (.851, .900)]
        ends = [p for p in points(m.build(), "LIGHT_mb_ribbon", 3.0, 7.0) if abs(p[2]) > 66 and 24 < abs(p[1]) < 25]
        self.assertEqual({(p[1] > 0, p[2] > 0) for p in ends}, {(a, b) for a in (True, False) for b in (True, False)})
        for u, x, z in ends:
            self.clear(u, words, f"Atlanta {x:.0f} {z:.0f}")

    def test_minnesota_beside_the_window_and_over_the_suites(self):
        from mod_editor.core import nfl2k5_usbank_model as m
        signs, ads = [(.058, .192), (.2045, .249), (.259, .545), (.580, .723), (.818, .898)], [(.014, .166), (.190, .503), (.537, .720), (.772, .855), (.908, .952)]
        model = m.build()
        for mesh, material, low, high, words in (("usb_tiers_n", "LIGHT_usb_signs", 27.0, 30.0, signs), ("usb_tiers_s", "LIGHT_usb_signs", 27.0, 30.0, signs),
                                                 ("usb_bowl_base", "LIGHT_usb_ads", 14.0, 17.0, ads)):
            mesh_ = model.meshes[mesh]
            index = {i for strip in mesh_.groups[material] for i in strip}
            us = [float(mesh_.UV[i][0]) for i in index if low < mesh_.P[i][1] < high]
            for u in (min(us), max(us)):
                self.clear(u, words, f"Minnesota {mesh}")

    def test_las_vegas_beside_the_window(self):
        from mod_editor.core import nfl2k5_allegiant_model as m
        words = [(.066, .168), (.236, .264), (.332, .410), (.485, .515), (.613, .754), (.845, .873), (.887, .995)]
        ends = [p for p in points(m.build(), "LIGHT_ag_ribbon", 24.0, 30.0) if p[2] < -80 and 41 < abs(p[1]) < 42]
        self.assertEqual({p[1] > 0 for p in ends}, {True, False})
        for u, x, z in ends:
            self.clear(u, words, f"Las Vegas {x:.0f} {z:.0f}")

    def test_arizona_under_the_boards(self):
        from mod_editor.core import nfl2k5_state_farm_model as m
        words = [(.018, .080), (.105, .471), (.518, .580), (.605, .971)]
        strips = [p for p in points(m.build(), "LIGHT_sf_ribbon", 0.0, 99.0) if abs(p[2]) > 85 and abs(p[1]) < 40]
        self.assertGreaterEqual(len(strips), 8)
        for u, x, z in strips:
            self.clear(u, words, f"Arizona {x:.0f} {z:.0f}")

    def test_indianapolis_at_the_gaps_and_the_score_strips(self):
        from mod_editor.core import nfl2k5_lucas_oil_model as m
        words = [(.018, .045), (.060, .305), (.438, .519), (.800, .825)]
        model = m.build()
        suites = sorted({(round(p[0], 6), round(p[1], 3)) for p in points(model, "LIGHT_los_ribbon", 17.0, 18.6) if p[2] > -88.0 or abs(p[1]) > 45})
        self.assertTrue(all(a[0] < b[0] for a, b in zip(suites, suites[1:])))          # the picture never runs backwards
        for u, x in (suites[0], suites[-1]):
            self.clear(u, words, f"Indianapolis, gap {x:.0f}")
        # the south score strip covers x 11.5 to -19.5 (the north one the other way round): what shows beside it is whole
        south = [p for p in sorted(points(model, "LIGHT_los_ribbon", 17.0, 18.6)) if p[2] > 96.0]
        a, b = m.PARAMS["strip"]["x"] if hasattr(m, "PARAMS") else model.p["strip"]["x"]
        for edge in (-a, -b):
            for p, q in zip(south, south[1:]):
                if min(p[1], q[1]) <= edge <= max(p[1], q[1]) and p[1] != q[1]:
                    self.clear(p[0] + (q[0] - p[0]) * (edge - p[1]) / (q[1] - p[1]), words, f"Indianapolis, south strip {edge}")
        north = [p for p in points(model, "LIGHT_los_ribbon", 17.0, 19.2) if -90 < p[2] < -88 and abs(p[1]) < 40]
        u0, u1 = min(north)[0], max(north)[0]
        for f in (0.0, (a + 39.4) / 78.8, (b + 39.4) / 78.8, 1.0):
            self.clear(u0 + (u1 - u0) * f, words, f"Indianapolis, north strip {f:.2f}")

        # the ring of honor at the two north gaps: names and horseshoes of the picture of 12/24
        names = [(.018, .141), (.153, .166), (.177, .308), (.320, .333), (.345, .479), (.490, .503), (.514, .624), (.636, .649), (.659, .775),
                 (.786, .799), (.810, .981), (.993, 1.006)]
        ring = sorted(points(model, "los_names", 20.0, 40.0))
        for u, x, z in (ring[0], ring[-1]):
            self.assertLess(z, -100.0)
            self.clear(u, names, f"Indianapolis, ring of honor {x:.0f}")
        # the painted wall over the south field suites: whole names between the tunnel hoods, seen from x -26.4 to 26.4
        wall = sorted((p[1], p[0]) for p in points(model, "los_fascia", 0.0, 9.0) if p[2] > 60.0)
        for edge in (-26.4, 26.4):
            for (xa, ua), (xb, ub) in zip(wall, wall[1:]):
                if xa <= edge <= xb and xa != xb:
                    self.clear(ua + (ub - ua) * (edge - xa) / (xb - xa), [(.128, .372), (.628, .872)], f"Indianapolis, south wall {edge}")

if __name__ == "__main__":
    unittest.main()
